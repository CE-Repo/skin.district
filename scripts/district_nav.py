"""The names in the menu bar (DS_NavPills): VISIBLE at most, and none cut off. With more entries the bar moves on by one
name with the focus.

Window(Home) properties; "38" is the button of place 8, "60003" own item 3:
district.nav.pages     number of buttons, empty: all of them show
district.nav.page      the names on show, ".31.32.33.34.35."
district.nav.first     the first names (for the search)
district.nav.move      how the bar got there (DS_NavMoves): r / l, a / b in turn, the px as powers of two
district.nav.gone      the name that went
district.nav.ready     set once this has run; until then Skin.String(district.nav.start) counts
district.nav.faded     1 once Home has loaded (NavFade)
district.nav.<p1..p17|o1..o10>.*  for each button: left / right = the names on show when the focus comes to it from
                                  the right / left, with .gone and .move; next = with these on show it comes from the
                                  right

The host loop calls update() every few seconds and rest() with every tick.
"""
import os

import xbmc
import xbmcvfs

from district_common import Labels, loc, logger, put, skin_string

log = logger('district_nav')

# as in Constants.xml: dl_nav_w, dl_nav_gap, dl_nav_search_w; the font is nav_28
WIDTH = 1220
GAP = 44
SEARCH = 40        # the magnifier and its line
FONT, SIZE = 'Inter-SemiBold.ttf', 28
SPARE = 12         # Kodi may draw text a little wider
VISIBLE = 5        # names on show at most, without the search
MOVE_MAX = 511     # px, the sum of the slides in DS_NavMoves
# the buttons in their first order and the string with their name
NAV_NAMES = {'home': 31408, 'films': 31331, 'shows': 31332, 'livetv': 31201, 'weather': 8, 'radio': 19021, 'music': 31305,
             'musicvideos': 20389, 'pictures': 1, 'games': 15016, 'programs': 10001, 'videoaddons': 1037,
             'musicaddons': 1038, 'pictureaddons': 1039, 'gameaddons': 35049, 'favourites': 10134, 'files': 744}
PLACES = len(NAV_NAMES)
OWN = 10
PREFIX = 'district.nav.'
NAMES = ('right', 'rightmove', 'rightgone', 'left', 'leftmove', 'leftgone', 'next')
# the names on show while the bar has no focus
REST_LABEL = '$VAR[DSPy_NavRest]'
# has Home loaded: '1' yes, '0' not yet, '' another window is shown
LOADED_LABEL = '$VAR[DSPy_NavLoaded]'
FADED = PREFIX + 'faded'
START = PREFIX + 'start'
PAUSE = 2.0        # seconds from the last list that loaded to the fade
LOAD_MAX = 30.0    # a list that never ends does not hold it up for longer
AWAY_MAX = 10.0    # Kodi started in another window
LABELS = Labels('DSPy_TickNav', ('$VAR[DSPy_NavSearch]',) + tuple('$VAR[DSPy_Nav%d]' % n for n in range(1, PLACES + 1)) \
    + tuple('Skin.String(district.nav.%d)' % n for n in range(1, PLACES + 1)) \
    + tuple('Skin.String(CustomMenu.%d.%s)' % (n, name) for n in range(1, OWN + 1) for name in ('Path', 'Label')))


def shown_at_once(widths, first, limit=WIDTH - SPARE):
    """How many names fit anywhere in a row, VISIBLE at most. first: what the first ones need besides (the search)."""
    for count in range(min(VISIBLE, len(widths)), 1, -1):
        if all(sum(widths[i:i + count]) + GAP * (count - 1) + (first + GAP if first and not i else 0) <= limit
               for i in range(len(widths) - count + 1)):
            return count
    return 1


class NavFade:
    """Lets the names get fainter (DS_NavFade) once Home has loaded after Kodi's start."""

    def __init__(self, home):
        self.home = home
        self.done = bool(home.getProperty(FADED))
        self.began = self.since = None

    @property
    def waiting(self):
        """True when the fade is about to come."""
        return not self.done and self.since is not None

    def update(self, loaded, now):
        """loaded: what LOADED_LABEL just read."""
        if self.done:
            return
        if self.began is None:
            self.began = now
        if loaded != '1':
            self.since = None
        elif self.since is None:
            self.since = now
        if (self.since is None or now - self.since < PAUSE) \
                and now - self.began < (LOAD_MAX if loaded else AWAY_MAX):
            return
        self.done = True
        self.home.setProperty(FADED, '1')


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
            except Exception as exc:
                log('no text widths (%s)' % exc)
                return len(text) * SIZE * 0.62  # wide letters
        return self.known[text]

    def set(self, name, value):
        name = PREFIX + name
        if self.home.getProperty(name) != value:
            put(self.home, name, value)

    def update(self):
        values = LABELS.read()
        search, on, keys, own = values[0], values[1:PLACES + 1], values[PLACES + 1:2 * PLACES + 1], values[2 * PLACES + 1:]
        if not keys[0]:  # never saved
            keys = list(NAV_NAMES)
        # 'search' was a button once: Weather stands in its place
        names = [loc(NAV_NAMES.get(key, NAV_NAMES['weather'])) if shown else '' for shown, key in zip(on, keys)]
        if (search, names, own) == self.last:
            return
        self.last = (search, names, own)
        items = [('p%d' % n, str(30 + n), name) for n, name in enumerate(names, 1) if name]
        items += [('o%d' % (n + 1), str(60001 + n), own[2 * n + 1]) for n in range(OWN) if own[2 * n]]
        widths = [self.width(name) for _key, _button, name in items]
        count = shown_at_once(widths, SEARCH if search else 0)
        last = len(items) - count   # where the last names begin
        shows = ['.%s.' % '.'.join(button for _key, button, _name in items[i:i + count]) for i in range(last + 1)]

        def move(way, start, width):
            px = min(MOVE_MAX, int(round(width + GAP)))
            return way + 'ab'[start % 2] + '.' + ''.join('%d.' % (1 << bit) for bit in range(9) if px >> bit & 1)

        self.set('pages', '')  # all of them show while the places change
        self.set('move', '')
        self.set('gone', '')
        state = {}
        if last > 0:
            for i, (key, _button, _name) in enumerate(items):
                start = max(0, i - count + 1)
                state[key + '.right'] = shows[start]
                state[key + '.rightmove'] = move('r', start, widths[start - 1]) if start else ''
                state[key + '.rightgone'] = items[start - 1][2] if start else ''
                if i < last:  # only these can be left of the names on show
                    state[key + '.left'] = shows[i]
                    state[key + '.leftmove'] = move('l', i, widths[i])
                    # not when the names would get wider than the bar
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
