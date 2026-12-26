"""The pages of the menu bar (DS_NavPills in Includes_Common.xml), so that no name is ever cut off at its end.

The bar shows whole names only: when the chosen buttons and own items are wider than its room (WIDTH), they are dealt out to
pages of about the same width, and the bar shows the page of the focused one. All in Window(Home) properties:
    district.nav.pages        how many (2 and more; empty: everything fits, the bar shows all of it)
    district.nav.page         the one on show; the buttons set it when they get the focus, rest() when the bar has lost it
    district.nav.p1 .. p17    the page of the button in that place, district.nav.o1 .. o10 that of the own item
    district.nav.first<page>  its first button: "38" (place 8) or "60003" (own item 3), for a click on the arrows
    district.nav.text<page>   its names, as wide as on screen: the arrow to the next page stands behind them
Runs in the host loop (district_host.py), which calls update() every few seconds and when Home opens, rest() with every tick.
"""
import os

import xbmcvfs

from district_common import info_labels, logger

log = logger('district_nav')

# as in Constants.xml: dl_nav_w, dl_nav_gap; and the font nav_28 (Font.xml)
WIDTH = 1220
GAP = 44
FONT, SIZE = 'Inter-SemiBold.ttf', 28
ARROW = 48         # room for the arrow to the next page
SPARE = 12         # Kodi may draw a line of text a little wider
STEP = 20          # how finely the pages are evened out
PLACES = 17
OWN = 10
MAX_PAGES = 10     # as many as DS_NavPills knows arrows for
PREFIX = 'district.nav.'
# the page with the button of the window shown, while the bar has no focus
REST_LABEL = '$VAR[DSPy_NavRest]'
LABELS = ('$VAR[DSPy_NavSearch]',) + tuple('$VAR[DSPy_Nav%d]' % n for n in range(1, PLACES + 1)) \
    + tuple('Skin.String(CustomMenu.%d.%s)' % (n, name) for n in range(1, OWN + 1) for name in ('Path', 'Label'))


def deal(widths, first, limit):
    """The indexes of widths as pages of at most limit px; first: what the first page needs besides (the search)."""
    pages, used = [[]], first
    for i, width in enumerate(widths):
        room = limit - (ARROW if i < len(widths) - 1 else 0)
        gap = GAP if used else 0
        if pages[-1] and used + gap + width > room:
            pages.append([])
            used = gap = 0
        pages[-1].append(i)
        used += gap + width
    return pages


def even_pages(widths, first, limit=WIDTH - SPARE):
    """One page when all of it fits, else as few as possible, about equally wide."""
    pages = deal(widths, first, limit)
    while len(pages) > 1 and limit > STEP:
        limit -= STEP
        closer = deal(widths, first, limit)
        if len(closer) > len(pages):
            break
        pages = closer
    return pages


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
        if values == self.last:
            return
        self.last = values
        search = values[0]
        items = [('p%d' % n, str(30 + n), name) for n, name in enumerate(values[1:PLACES + 1], 1) if name]
        own = values[PLACES + 1:]
        items += [('o%d' % (n + 1), str(60001 + n), own[2 * n + 1]) for n in range(OWN) if own[2 * n]]
        pages = even_pages([self.width(name) for _key, _button, name in items], self.width(search) if search else 0)
        if len(pages) == 1 or len(pages) > MAX_PAGES:
            pages = []
        self.set('pages', '')  # all of them show while the places change
        places = {items[i][0]: str(number) for number, page in enumerate(pages, 1) for i in page}
        for key in ['p%d' % n for n in range(1, PLACES + 1)] + ['o%d' % n for n in range(1, OWN + 1)]:
            self.set(key, places.get(key, ''))
        space = ' ' * max(1, int(round(GAP / (self.width('n n') - self.width('nn')))))
        for number in range(1, MAX_PAGES + 1):
            page = pages[number - 1] if number <= len(pages) else []
            self.set('first%d' % number, items[page[0]][1] if page else '')
            self.set('text%d' % number, space.join(items[i][2] for i in page))
        shown = self.home.getProperty(PREFIX + 'page')
        if not pages:
            self.set('page', '')
        elif not shown.isdigit() or not 1 <= int(shown) <= len(pages):
            self.set('page', '1')
        self.set('pages', str(len(pages)) if pages else '')

    def rest(self, page):
        """page: what REST_LABEL just read."""
        if page:
            self.set('page', page)
