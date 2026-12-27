"""The names the menu bar shows (DS_NavPills in Includes_Common.xml): VISIBLE at most, and none cut off at its end.

When there are more of the chosen buttons and own items, the bar moves on by one name with the focus. All in Window(Home)
properties; a button is called by its number, "38" (place 8) or "60003" (own item 3), the names on show are ".31.32.33.34.35.":
    district.nav.pages        how many buttons there are; empty: the bar shows all of them
    district.nav.page         the names on show; the buttons set it when they get the focus, rest() when the bar has lost it
    district.nav.first        the first names (for the search)
    district.nav.move         how the bar got there (DS_NavMoves): r / l, a / b in turn, the px as powers of two: "ra.128.32.4."
    district.nav.gone         the name that went
    district.nav.ready        set once this has run; until then the bar shows the names in Skin.String(district.nav.start), the first
                              ones when Kodi ran last (empty: all), so that it looks right from the first picture on
    district.nav.faded        1 .. 4 once Home has loaded: so many of the fades from the first name to the last are on (NavFade)
and for the button in place 1 .. 17 (p1 .. p17) and own item 1 .. 10 (o1 .. o10), with district.nav.<p1>. in front:
    right                     the names on show once the focus came to it from the left: it is the last one
    left                      the same from the right: it is the first one
    rightmove, rightgone, leftmove, leftgone    district.nav.move and .gone for that
    next                      the names that begin behind it: with them on show the focus comes from the right
    at2 .. at5                the names on show when it is the second .. fifth of them (DS_NavFade: fainter from the first to the last)
    pos                       its place, when the bar shows all names
Runs in the host loop (district_host.py), which calls update() every few seconds and when Home opens, rest() with every tick.
"""
import os

import xbmc
import xbmcvfs

from district_common import info_labels, loc, logger, skin_string

log = logger('district_nav')

# as in Constants.xml: dl_nav_w, dl_nav_gap; and the font nav_28 (Font.xml)
WIDTH = 1220
GAP = 44
FONT, SIZE = 'Inter-SemiBold.ttf', 28
SPARE = 12         # Kodi may draw a line of text a little wider
VISIBLE = 5        # names on show at most (the search, hidden without the focus, does not count)
MOVE_MAX = 511     # px, the sum of the slides in DS_NavMoves
# the buttons in their first order, Skin.String(district.nav.<place>), and the string with their name (DS_NavName*)
NAV_NAMES = {'home': 31408, 'films': 31331, 'shows': 31332, 'livetv': 31201, 'weather': 8, 'radio': 19021, 'music': 31305,
             'musicvideos': 20389, 'pictures': 1, 'games': 15016, 'programs': 10001, 'videoaddons': 1037,
             'musicaddons': 1038, 'pictureaddons': 1039, 'gameaddons': 35049, 'favourites': 10134, 'files': 744}
PLACES = len(NAV_NAMES)
OWN = 10
PREFIX = 'district.nav.'
NAMES = ('right', 'rightmove', 'rightgone', 'left', 'leftmove', 'leftgone', 'next', 'pos') \
    + tuple('at%d' % place for place in range(2, VISIBLE + 1))
# the names on show with the button of the window shown, while the bar has no focus
REST_LABEL = '$VAR[DSPy_NavRest]'
# has Home loaded: '1' yes, '0' not yet, '' another window is shown
LOADED_LABEL = '$VAR[DSPy_NavLoaded]'
FADED = PREFIX + 'faded'
START = PREFIX + 'start'
STEPS = 4          # the fades in DS_NavFade
STEP_EVERY = 0.4   # secs from one to the next; each takes 0.5
PAUSE = 2.0        # secs from the last list that loaded to the first fade
LOAD_MAX = 30.0    # a list that never ends (an add-on without an answer) does not hold it up for longer
AWAY_MAX = 10.0    # Kodi started in another window
LABELS = ('$VAR[DSPy_NavSearch]',) + tuple('$VAR[DSPy_Nav%d]' % n for n in range(1, PLACES + 1)) \
    + tuple('Skin.String(district.nav.%d)' % n for n in range(1, PLACES + 1)) \
    + tuple('Skin.String(CustomMenu.%d.%s)' % (n, name) for n in range(1, OWN + 1) for name in ('Path', 'Label'))


def shown_at_once(widths, first, limit=WIDTH - SPARE):
    """How many names the bar shows: VISIBLE, fewer when as many in a row are wider than limit px anywhere;
    first: what the first ones need besides (the search)."""
    for count in range(min(VISIBLE, len(widths)), 1, -1):
        if all(sum(widths[i:i + count]) + GAP * (count - 1) + (first + GAP if first and not i else 0) <= limit
               for i in range(len(widths) - count + 1)):
            return count
    return 1


class NavFade:
    """Lets the names of the menu bar get fainter (DS_NavFade) once Home has loaded after Kodi's start: district.nav.faded
    counts the fades that are on, STEPS in the end, which stays until Kodi quits."""

    def __init__(self, home):
        self.home = home
        value = home.getProperty(FADED)
        self.step = int(value) if value.isdigit() else 0
        self.began = self.since = None
        self.due = 0.0

    @property
    def waiting(self):
        """It is about to go on: the loop should not rest long."""
        return self.step < STEPS and (self.step > 0 or self.since is not None)

    def update(self, loaded, now):
        """loaded: what LOADED_LABEL just read."""
        if self.step >= STEPS:
            return
        if not self.step:
            if self.began is None:
                self.began = now
            if loaded != '1':
                self.since = None
            elif self.since is None:
                self.since = now
            if (self.since is None or now - self.since < PAUSE) \
                    and now - self.began < (LOAD_MAX if loaded else AWAY_MAX):
                return
        elif now < self.due:
            return
        self.step += 1
        self.due = now + STEP_EVERY
        self.home.setProperty(FADED, str(self.step))


class NavPages:
    def __init__(self, home):
        self.home = home
        self.last = None
        self.font = None
        self.known = {}

    def width(self, text):
        if text not in self.known:
            try:
                if self.font is None:
                    from PIL import ImageFont
                    self.font = ImageFont.truetype(os.path.join(xbmcvfs.translatePath('special://skin/fonts/'), FONT), SIZE)
                self.known[text] = self.font.getlength(text)
            except Exception as exc:  # no PIL, PIL without FreeType, ...
                log('no text widths (%s)' % exc)
                return len(text) * SIZE * 0.62  # wide letters
        return self.known[text]

    def set(self, name, value):
        name = PREFIX + name
        if self.home.getProperty(name) != value:
            self.home.setProperty(name, value) if value else self.home.clearProperty(name)

    def update(self):
        values = info_labels(*LABELS)
        search, on, keys, own = values[0], values[1:PLACES + 1], values[PLACES + 1:2 * PLACES + 1], values[2 * PLACES + 1:]
        if not keys[0]:  # never saved
            keys = list(NAV_NAMES)
        # 'search' was a button once: Weather stands in its place (DS_NavIs*_weather)
        names = [loc(NAV_NAMES.get(key, NAV_NAMES['weather'])) if shown else '' for shown, key in zip(on, keys)]
        if (search, names, own) == self.last:
            return
        self.last = (search, names, own)
        items = [('p%d' % n, str(30 + n), name) for n, name in enumerate(names, 1) if name]
        items += [('o%d' % (n + 1), str(60001 + n), own[2 * n + 1]) for n in range(OWN) if own[2 * n]]
        widths = [self.width(name) for _key, _button, name in items]
        count = shown_at_once(widths, self.width(search) if search else 0)
        last = len(items) - count   # where the last names begin
        shows = ['.%s.' % '.'.join(button for _key, button, _name in items[i:i + count]) for i in range(last + 1)]

        def move(way, start, width):
            px = min(MOVE_MAX, int(round(width + GAP)))
            return way + 'ab'[start % 2] + '.' + ''.join('%d.' % (1 << bit) for bit in range(9) if px >> bit & 1)

        self.set('pages', '')  # all of them show while the places change
        self.set('move', '')
        self.set('gone', '')
        state = {}
        if last <= 0:
            state = {key + '.pos': str(i) for i, (key, _button, _name) in enumerate(items, 1)}
        else:
            for i, (key, _button, _name) in enumerate(items):
                for place in range(1, count):
                    if 0 <= i - place <= last:
                        state['%s.at%d' % (key, place + 1)] = shows[i - place]
                start = max(0, i - count + 1)
                state[key + '.right'] = shows[start]
                state[key + '.rightmove'] = move('r', start, widths[start - 1]) if start else ''
                state[key + '.rightgone'] = items[start - 1][2] if start else ''
                if i < last:  # only these can be left of the names on show
                    state[key + '.left'] = shows[i]
                    state[key + '.leftmove'] = move('l', i, widths[i])
                    # not when it would make the names wider than the bar, which would then scroll
                    fits = sum(widths[i:i + count + 1]) + GAP * count <= WIDTH - SPARE
                    state[key + '.leftgone'] = items[i + count][2] if fits else ''
                    state[key + '.next'] = shows[i + 1]
        for key in ['p%d' % n for n in range(1, PLACES + 1)] + ['o%d' % n for n in range(1, OWN + 1)]:
            for name in NAMES:
                self.set('%s.%s' % (key, name), state.get('%s.%s' % (key, name), ''))
        self.set('first', shows[0] if last > 0 else '')
        self.keep(shows[0] if last > 0 else '', bool(items))
        if last <= 0:
            self.set('page', '')
            self.set('ready', '1' if items else '')
            return
        if self.home.getProperty(PREFIX + 'page') not in shows:
            self.set('page', shows[0])
        self.set('pages', str(len(items)))
        self.set('ready', '1')  # last: until now the bar showed the names of the last time

    @staticmethod
    def keep(first, known):
        """The first names, for the next start of Kodi. Not while the skin has no names yet (known)."""
        if known and skin_string(START) != first:
            xbmc.executebuiltin('Skin.SetString(%s,%s)' % (START, first) if first else 'Skin.Reset(%s)' % START)

    def rest(self, page):
        """page: what REST_LABEL just read."""
        if page and page != self.home.getProperty(PREFIX + 'page'):
            self.set('move', '')
            self.set('page', page)
