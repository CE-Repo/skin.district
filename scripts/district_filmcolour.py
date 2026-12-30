"""Film colour: the accent follows the clearlogo of the title on Home, the video info and the playing video. Person
pages, the playing song and titles without a coloured logo keep the chosen accent (district_accent.py).

A logo is reduced to a few colours, grouped by hue; the group with the largest share x colourfulness wins. The accent
is that hue in OKLCH, as light as it is most colourful in sRGB, and lightened until it reads on the backgrounds.
Colours are cached in addon_data/skin.district/filmcolour.json.

Result: Window(Home).Property(district.art.<token>), district.tint.logo.* (white for a colourless logo),
district.menu.* for the menus and district.film.* for the panels. The host loop (district_host.py) reads LABELS and
calls FilmColour.update().
"""
import colorsys
import math
import threading
import time

import xbmc
import xbmcvfs

from district_common import first_label, info_labels, logger, open_image, read_items, skin_string, window_labels, write_items

log = logger('district_filmcolour')

PREFIX = 'district.art.'
TOKENS = ('accent', 'accenttext', 'btntext', 'onaccent', 'halo')
RGB = 'accent.rgb'
# the accents of the OSDs' own colours, by where these are stored (district_ground.TARGETS)
OSDS = {'district.osdbg.': 'district.osdacc.', 'district.mosdbg.': 'district.mosdacc.', 'district.seekbg.': 'district.seekacc.'}
OSD_KEYS = ('colour', 'accent', 'ground', 'surface', 'raised')
OSD_PANELS = 'district.osdfilm.'  # the OSD's panels while its colour is Automatic
PAGE = 'district.page.'         # the page's ground in the film's colour (DS_FilmGround)
PAGE_TOKENS = ('ground', 'glow', 'glow2')
PAGE_LIGHT = 1.22           # how much lighter than a chosen background colour it is
PAGE_FADE = 0.6             # the whole screen: slower than the accent
DIALOGS = 'district.menu.'  # the menus and dialogs: the chosen accent on every page
# set by the settings: read them again at once
RECHECK = 'district.art.recheck'
LAST = 'district.art.last'
SAVE_AFTER = 3.0
# the chosen accent's default (colors/defaults.xml)
DEFAULT = 'b0b0b0'
# darker would not read on black, lighter turns pastel
ACCENT_L = (0.64, 0.80)
# share of the most chroma sRGB has there; all of it would be glaring
INTENSITY = 0.85
# chroma of the film's colour: below GREY_FROM the chosen accent stays, above GREY_TO the film's hue shows fully
GREY_FROM = 0.02
GREY_TO = 0.07
# contrast against the backgrounds
NEED = 3.0
HALO_ALPHA = '59'
INK = 'ffffff'
# the panels of the info pages and the OSD in the film's hue (tokens of district_ground.derive())
PANELS = 'district.film.'
PANELS_ON = PANELS + 'on'
GROUND = '1f1f1f'         # district_ground.GREY
BACKS = ('0e0e0e', '242423', '2f2e2c')   # ground, surface, raised (colors/defaults.xml)

# 'menu': a menu, dialog or page without the film colour: nothing changes. '1': the chosen accent
PLAIN = '$VAR[DSPy_Plain]'
# '1' (Home), 'info', 'person', 'player', 'song', 'wait' or '' (none)
TITLE_ON = '$VAR[DSPy_TitleOn]'
SHOWN_LOGO = '$VAR[DSPy_ShownLogo]'
# which opening of the info page it is, '' while none is open
OPENED = 'Window(Home).Property(district.info.opened)'
ONCE_WAIT = 1.0     # an info page waits this long for its clearlogo
# read by the host loop with every tick
LABELS = (PLAIN, TITLE_ON, SHOWN_LOGO, OPENED)
LOGO = 'logo:'     # start of the cache key of a logo's colour
NEUTRAL = '808080'       # a grey: palette() gives the chosen accent for it
PLAYER_LOGO = ('Player.Art(tvshow.clearlogo)', 'Player.Art(clearlogo)')
PLAYER_CROP = '$VAR[DSPy_PlayerCrop]'  # TMDb Helper's, for a video without a logo of its own
PLAYER_CROP_AFTER = 3.0  # before that it may still be the last video's
PLAYER_LOGO_WAIT = 10.0  # the playing video's logo is awaited this long
# a logo must stand this long before the accent follows; one that is not cached a little longer
SETTLE = 0.08
DECODE_SETTLE = 0.25
NO_LOGO_SETTLE = 0.6    # no logo for this long: there is none
NO_TITLE_SETTLE = 5.0   # Home without a title for this long: there is none
WHITE = 'ffffff'    # for a colourless logo
TINT_RETRY = 10.0   # a logo that could not be read is tried again after that
TINT_WAIT = 4.0     # a logo's colour is awaited this long
PLAIN_SETTLE = 0.15  # a list has no items for a moment while it changes
# seconds from one colour to the next, and per step
FADE = 0.3
FRAME = 0.075

# read every few seconds in one call
SETTINGS_LABELS = ('Skin.String(district.fix.colour)', 'Skin.String(district.bg.colour)',
                   'Skin.String(district.bg.ground)', 'Skin.String(district.bg.surface)', 'Skin.String(district.bg.raised)',
                   *('Skin.String(%s%s)' % (prefix, key) for prefix in OSDS for key in OSD_KEYS))
# read by the host loop with every tick
TICK_LABELS = window_labels(RECHECK)

CACHE_FILE = 'special://profile/addon_data/skin.district/filmcolour.json'
CACHE_VERSION = 7  # raise when a picture gives another colour than before
CACHE_MAX = 8000
CACHE_SAVE_AFTER = 5.0
BROKEN_AFTER = 5

QUANT_COLOURS = 12
DARK_L = 0.20
LIGHT_L = 0.95
COLOURFUL_C = 0.025
HUE_GROUP = math.radians(32)
CHROMA_BIAS = 0.03
# only what is not see-through counts, and this much of it must be coloured
LOGO_SIZE = 160
LOGO_COLOURED = 0.12
LOGO_GREY = 0.05         # below this chroma a colour counts as grey
# a logo with only a tint, but all over: raised to chroma LOGO_LIFT
LOGO_TINT = 0.028
LOGO_TINTED = 0.4
LOGO_LIFT = 0.08
NO_COLOUR = '-'          # in the cache: a logo without colour
# dark: less than LOGO_READ of it has at least this lightness
LOGO_READ_L = 0.36
LOGO_READ = 0.15


# colour maths: sRGB <-> OKLab / OKLCH (Bjoern Ottosson), WCAG contrast
def _to_linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _to_srgb(c):
    return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _cbrt(x):
    return math.copysign(abs(x) ** (1.0 / 3.0), x)


def _linear_rgb(rgb):
    return tuple(_to_linear(int(rgb[i:i + 2], 16) / 255.0) for i in (0, 2, 4))


def _lab_linear(r, g, b):
    l = _cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m = _cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s = _cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def _linear_lab(value):
    L, a, b = value
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
            -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)


def lab(rgb):
    return _lab_linear(*_linear_rgb(rgb))


def lab_hex(value):
    return ''.join('%02x' % int(round(max(0.0, min(1.0, _to_srgb(max(0.0, min(1.0, c))))) * 255))
                   for c in _linear_lab(value))


def lch(value):
    L, a, b = value
    return L, math.hypot(a, b), math.atan2(b, a)


def _in_gamut(value, eps=1e-4):
    return all(-eps <= c <= 1.0 + eps for c in _linear_lab(value))


def from_lch(L, C, h):
    """(L, C, h) -> (L, a, b); chroma reduced as far as needed to stay inside sRGB."""
    L = max(0.0, min(1.0, L))
    point = (L, C * math.cos(h), C * math.sin(h))
    if _in_gamut(point):
        return point
    low, high = 0.0, C
    for _ in range(14):
        mid = (low + high) / 2.0
        if _in_gamut((L, mid * math.cos(h), mid * math.sin(h))):
            low = mid
        else:
            high = mid
    return L, low * math.cos(h), low * math.sin(h)


def max_chroma(L, h):
    return lch(from_lch(L, 0.4, h))[1] or 1e-6


def mix_lab(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def _smoothstep(edge0, edge1, x):
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


def _luminance(rgb):
    r, g, b = _linear_rgb(rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = _luminance(a), _luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _hls(rgb):
    return colorsys.rgb_to_hls(*[int(rgb[i:i + 2], 16) / 255.0 for i in (0, 2, 4)])


def _hex(h, l, s):
    return ''.join('%02x' % int(round(max(0.0, min(1.0, c)) * 255)) for c in colorsys.hls_to_rgb(h % 1.0, l, s))


def warp(hue):
    """Pulls crimson and magenta halfway towards red: tints of them read mauve or pink."""
    deg = hue * 360.0
    if deg > 300.0:
        deg = 360.0 - (360.0 - deg) * 0.5
    return (deg % 360.0) / 360.0


def film_hue(rgb):
    h, l, s = _hls(rgb)
    return lch(lab(_hex(warp(h), l, s)))[2]


def lift(rgb, backs, need=NEED):
    """rgb lightened until it reads on every background."""
    if all(contrast(rgb, bg) >= need for bg in backs):
        return rgb
    L, C, h = lch(lab(rgb))
    best = rgb
    while L < 1.0:
        L = min(1.0, L + 0.01)
        best = lab_hex(from_lch(L, C, h))
        if all(contrast(best, bg) >= need for bg in backs):
            break
    return best


_CUSP = {}


def cusp(h):
    """The lightness at which sRGB has the most chroma for hue h (cached per degree)."""
    key = int(round(math.degrees(h))) % 360
    if key not in _CUSP:
        hue = math.radians(key)
        _CUSP[key] = max((max_chroma(L / 100.0, hue), L / 100.0) for L in range(30, 99))[1]
    return _CUSP[key]


def button_text(rgb, white=0.45):
    """The text on a focused button: the accent mixed with white."""
    return 'ff' + ''.join('%02x' % int(round(v + (255 - v) * white)) for v in bytes.fromhex(rgb))


def palette(film, fallback=DEFAULT, backs=BACKS, level=INTENSITY):
    """The accent tokens for the colour film; fallback: the chosen accent, backs: ground, surface, raised."""
    L, a, b = lab(fallback)
    own = L, a * level, b * level
    weight = _smoothstep(GREY_FROM, GREY_TO, lch(lab(film))[1])
    hue = film_hue(film)
    L = max(ACCENT_L[0], min(ACCENT_L[1], cusp(hue)))
    tinted = from_lch(L, level * max_chroma(L, hue), hue)
    accent = lift(lab_hex(mix_lab(own, tinted, weight)), backs)
    dark = backs[0]
    on = dark if contrast(accent, dark) >= contrast(accent, INK) else INK
    return {'accent': 'ff' + accent, 'accenttext': 'ff' + accent, 'onaccent': 'ff' + on, 'halo': HALO_ALPHA + accent}


def interface(film, look):
    """palette() with the settings look (FilmColour.look)."""
    colours = palette(film, *look[:3])
    colours['btntext'] = button_text(colours['accent'][2:])
    return colours


def white(look):
    """The same tokens for a colourless logo."""
    return {'accent': 'ff' + WHITE, 'accenttext': 'ff' + WHITE, 'btntext': 'ff' + WHITE, 'onaccent': 'ff' + look[1][0],
            'halo': HALO_ALPHA + WHITE}


def film_ground(film, ground, level):
    """The film's colour as a background colour; the greyer the film, the closer to the chosen one."""
    import district_ground  # here, as it imports this module
    light, chroma, _ = lch(lab(district_ground.TONE))
    weight = _smoothstep(GREY_FROM, GREY_TO, lch(lab(film))[1])
    tinted = from_lch(light, min(level * chroma, max_chroma(light, film_hue(film))), film_hue(film))
    return district_ground.dark_enough(lab_hex(mix_lab(lab(ground), tinted, weight)))


def panel_colours(film, look):
    """The tokens of the panels in the film's hue."""
    import district_ground
    _, _, level, ground = look
    colours = district_ground.derive(film_ground(film, ground, level))
    for name in ('surface', 'raised'):
        colours[name + '.rgb'] = colours[name][2:]
    return colours


def page_colours(colours):
    """The page's ground: that of panel_colours(), a little lighter."""
    import district_ground
    return {name: 'ff' + district_ground.scale(colours[name][2:], PAGE_LIGHT) for name in PAGE_TOKENS}


def osd_colours(film, level):
    """The tokens of the panels and the OSD's card; {} for a grey one: the OSD's default is stored."""
    import district_ground
    colour = film_ground(film, district_ground.BLACK, level)
    if district_ground.is_dark(colour):
        return {}
    colours = panel_colours(film, (None, None, level, district_ground.BLACK))
    colours.update(district_ground.osd_tokens(colour))
    return colours


def clean(value):
    value = (value or '').strip().lower().lstrip('#')
    if len(value) == 8:
        value = value[2:]
    if len(value) != 6:
        return None
    try:
        int(value, 16)
    except ValueError:
        return None
    return value


def hue_groups(clusters):
    """The coloured ones of clusters [(count, lab, rgb)] by hue: [hue, score, count, sum L, sum a, sum b]."""
    groups = []
    for count, value, _rgb in sorted(clusters, key=lambda c: -c[0]):
        L, C, h = lch(value)
        if L < DARK_L or L > LIGHT_L or C < COLOURFUL_C:
            continue
        for group in groups:
            if abs(math.atan2(math.sin(h - group[0]), math.cos(h - group[0]))) <= HUE_GROUP:
                break
        else:
            group = [h, 0.0, 0, 0.0, 0.0, 0.0]
            groups.append(group)
        group[1] += count * (C + CHROMA_BIAS)
        group[2] += count
        group[3] += count * value[0]
        group[4] += count * value[1]
        group[5] += count * value[2]
    return groups


def group_colour(groups):
    best = max(groups, key=lambda g: g[1])
    return lab_hex(from_lch(*lch((best[3] / best[2], best[4] / best[2], best[5] / best[2]))))


def logo_clusters(img):
    """The visible colours of a clearlogo (a PIL image): [(count, lab, rrggbb)]."""
    from PIL import Image
    img = img.convert('RGBA')
    if max(img.size) > LOGO_SIZE:
        img.thumbnail((LOGO_SIZE, LOGO_SIZE), getattr(Image, 'BOX', 4))
    raw = img.tobytes()
    solid = [raw[i:i + 3] for i in range(0, len(raw), 4) if raw[i + 3] > 160]
    if not solid:
        return []
    quant = Image.frombytes('RGB', (len(solid), 1), b''.join(solid)).quantize(colors=QUANT_COLOURS, method=2)
    pal = quant.getpalette()
    clusters = []
    for count, index in quant.getcolors(256) or ():
        rgb = '%02x%02x%02x' % tuple(pal[index * 3:index * 3 + 3])
        clusters.append((count, lab(rgb), rgb))
    quant.close()
    return clusters


def logo_dark(img):
    """True for a clearlogo too dark to read on the skin's ground."""
    clusters = logo_clusters(img)
    total = sum(c[0] for c in clusters)
    return bool(total) and sum(c[0] for c in clusters if c[1][0] >= LOGO_READ_L) < LOGO_READ * total


def logo_colour(img):
    """The main colour of a clearlogo (a PIL image) as rrggbb, else NO_COLOUR."""
    clusters = logo_clusters(img)
    total = sum(c[0] for c in clusters)
    tints = hue_groups(clusters)
    groups = [g for g in tints if math.hypot(g[4], g[5]) / g[2] >= LOGO_GREY]
    if groups and max(groups, key=lambda g: g[1])[2] >= LOGO_COLOURED * total:
        return group_colour(groups)
    tints = [g for g in tints if g[2] >= LOGO_TINTED * total and math.hypot(g[4], g[5]) / g[2] >= LOGO_TINT]
    if not tints:
        return NO_COLOUR
    L, C, h = lch(lab(group_colour(tints)))
    return lab_hex(from_lch(L, max(C, LOGO_LIFT), h))


def image_colour(path):
    """logo_colour() of the logo at path, None when it cannot be read."""
    try:
        img = open_image(path)
        try:
            return logo_colour(img)
        finally:
            img.close()
    except Exception as exc:
        log('no colour from %s (%s)' % (path, exc))
        return None


class ColourCache:
    """{artwork path: rrggbb} in memory and on disk, the least recently used dropped first. kinds: the starts of the keys
    to keep, None = all."""

    def __init__(self, path=CACHE_FILE, kinds=None):
        self.path = xbmcvfs.translatePath(path)
        self.kinds = kinds
        self.dirty = False
        self.data = self.stored()
        self.touched = 0.0
        # pictures in a row without a colour: from BROKEN_AFTER on PIL counts as unusable (it can fail after a skin
        # update until Kodi restarts)
        self.failed = 0
        self.broken = False

    def stored(self):
        """The entries on disk; dirty when some of them are to go."""
        items = read_items(self.path, CACHE_VERSION)
        if self.kinds:
            kept = {key: value for key, value in items.items() if key.startswith(self.kinds)}
            self.dirty = self.dirty or len(kept) < len(items)
            return kept
        return items

    def get(self, key):
        value = self.data.pop(key, None)
        if value is not None:
            self.data[key] = value
        return value

    def learn(self, key, value):
        """Keeps and returns the colour of the picture key, None: it gave none."""
        if value:
            self.failed = 0
            self.put(key, value)
            return value
        self.failed += 1
        if self.failed >= BROKEN_AFTER and not self.broken:
            log('no colours from pictures in this session: cached ones only', xbmc.LOGWARNING)
            self.broken = True
        return None

    def put(self, key, value):
        self.data[key] = value
        self.dirty = True
        self.touched = time.time()
        while len(self.data) > CACHE_MAX:
            del self.data[next(iter(self.data))]

    def save(self):
        if not self.dirty:
            return
        disk = self.stored()
        merged = {k: v for k, v in disk.items() if k not in self.data}
        merged.update(self.data)
        while len(merged) > CACHE_MAX:
            del merged[next(iter(merged))]
        self.data = merged
        try:
            write_items(self.path, CACHE_VERSION, self.data)
            self.dirty = False
        except OSError as exc:
            log('cache not saved (%s)' % exc, xbmc.LOGWARNING)


def _argb(value):
    return [int(value[i:i + 2], 16) for i in (0, 2, 4, 6)]


def _mix(a, b, t):
    return ''.join('%02x' % int(round(x + (y - x) * t)) for x, y in zip(a, b))


class Fader:
    """Eases the accent properties to a new target."""

    def __init__(self, home, prefix=PREFIX, seconds=None):
        self.home = home
        self.prefix = prefix
        self.seconds = seconds or FADE
        self.shown = {}
        self.start = {}
        self.target = {}
        self.began = 0.0

    @property
    def busy(self):
        return bool(self.target)

    def _write(self, name, value):
        self.home.setProperty(self.prefix + name, value)
        if name == 'accent':
            self.home.setProperty(self.prefix + RGB, value[2:])

    def go(self, colours, instant=False):
        if not self.shown or instant:
            for name, value in colours.items():
                argb = _argb(value)
                if self.shown.get(name) != argb:
                    self.shown[name] = argb
                    self._write(name, value)
            self.target = {}
            return
        if all(self.shown.get(k) == _argb(v) for k, v in colours.items()):
            self.target = {}
            return
        self.start = dict(self.shown)
        self.target = {k: _argb(v) for k, v in colours.items()}
        self.began = time.time()

    def step(self):
        if not self.target:
            return
        t = min(1.0, (time.time() - self.began) / self.seconds)
        eased = 0.5 - 0.5 * math.cos(math.pi * t)
        for name, end in self.target.items():
            value = _mix(self.start.get(name, end), end, eased)
            argb = _argb(value)
            if self.shown.get(name) != argb:
                self.shown[name] = argb
                self._write(name, value)
        if t >= 1.0:
            self.target = {}

    def clear(self):
        names = set(TOKENS) | set(self.shown)
        self.shown, self.target = {}, {}
        for name in names:
            self.home.clearProperty(self.prefix + name)
        self.home.clearProperty(self.prefix + RGB)


class Tint:
    """A colour of its own next to the accent, of the picture given to rest(). Without a picture it is the accent, for a
    colourless one white."""

    def __init__(self, home, cache, prefix, none_settle):
        self.cache = cache
        self.none_settle = none_settle  # no picture for this long: the accent stands in
        self.fader = Fader(home, prefix)
        self.seen, self.since = None, 0.0
        self.rgb = None
        self.white = False
        self.shown = None
        self.reading = ''
        self.found = None         # (picture, colour), from the thread
        self.bad = {}             # pictures that could not be read, and when

    def read(self, picture):
        colour = None
        try:
            colour = image_colour(picture)
        finally:
            self.found = picture, colour

    def rest(self, picture, now, coming=False):
        """picture: the one on show, '' for none. True while its colour is still to come. coming: already being read for
        the accent."""
        if self.found:
            (done, colour), self.found, self.reading = self.found, None, ''
            if colour:
                self.cache.put(LOGO + done, colour)
            else:
                self.bad[done] = now
        if picture != self.seen:
            self.seen, self.since = picture, now
        rested = now - self.since
        if not picture:
            if rested >= self.none_settle:
                self.rgb, self.white = None, False
            return self.rgb is not None or self.white
        colour = self.cache.get(LOGO + picture)
        if colour:
            if rested >= SETTLE:
                self.white = colour == NO_COLOUR
                self.rgb = None if self.white else colour
            return rested < SETTLE
        if self.cache.broken or now - self.bad.get(picture, -TINT_RETRY) < TINT_RETRY:
            self.rgb, self.white = None, False
            return False
        if rested >= DECODE_SETTLE and not self.reading and not coming:  # also after TINT_WAIT: another one may have taken that long
            self.reading = picture
            threading.Thread(target=self.read, args=(picture,)).start()
        if rested >= TINT_WAIT:
            self.rgb, self.white = None, False
        return rested < TINT_WAIT

    def show(self, film, look, instant=False):
        target = self.rgb or film, look, self.white
        if target != self.shown:
            self.shown = target
            self.fader.go(white(look) if self.white else interface(film if self.rgb is None else self.rgb, look), instant)
        self.fader.step()

    @property
    def busy(self):
        return self.fader.busy

    def clear(self):
        self.fader.clear()


class Panels:
    """The panel_colours() on show, as properties."""

    def __init__(self, home, prefix):
        self.home = home
        self.prefix = prefix
        self.shown = {}

    def show(self, colours):
        for name in set(self.shown) - set(colours):
            self.home.clearProperty(self.prefix + name)
        for name, value in colours.items():
            if self.shown.get(name) != value:
                self.home.setProperty(self.prefix + name, value)
        self.shown = colours


def playing_file(player):
    try:
        return player.getPlayingFile() if player.isPlayingVideo() else ''
    except RuntimeError:
        return ''


class FilmColour:
    """The film colour in the host loop."""

    def __init__(self, home):
        self.home = home
        self.cache = ColourCache(kinds=(LOGO,))
        self.fader = Fader(home)
        self.dialogs = Fader(home, DIALOGS)
        self.osds = [Fader(home, prefix) for prefix in OSDS.values()]
        self.osd = None  # for each of OSDS: fallback, backs, level, and whether it is the film's
        self.osd_film = None  # the playing video's colour
        self.osd_panels = Panels(home, OSD_PANELS)
        self.player = xbmc.Player()
        self.panels = Panels(home, PANELS)
        self.page = Fader(home, PAGE, PAGE_FADE)
        self.logo = Tint(home, self.cache, 'district.tint.logo.', NO_LOGO_SETTLE)
        self.level, self.fallback, self.backs, self.ground = self.read_settings()
        self.last = self.saved = clean(skin_string(LAST))
        self.ground_on = False  # only the playing song's page shows it; elsewhere it is set without easing
        self.page_rgb, self.from_player = self.last, False  # the last title's of a page; last is the playing video's
        self.changed = 0.0
        self.plain, self.plain_since = False, 0.0  # the chosen accent shows, last is kept
        # the logo of the page's title, since when, its colour, and whether it is done
        self.seen, self.since, self.seen_rgb, self.done = None, time.time(), None, False
        # the info page's opening, since when, and its logo
        self.opened, self.opened_at, self.once_logo = '', 0.0, None
        self.reading, self.found = set(), {}  # pictures read in threads, and the colours of those that are done
        self.played_file, self.played_logo, self.player_rgb, self.played_at = '', '', None, 0.0
        home.clearProperty(RECHECK)
        self.show(instant=True)  # the last film's colour at once after a restart

    def read_settings(self):
        colour, bg, ground, surface, raised, *osd = info_labels(*SETTINGS_LABELS)
        self.osd = []
        for start in range(0, len(osd), len(OSD_KEYS)):
            accent, *own = (clean(c) for c in osd[start + 1:start + len(OSD_KEYS)])
            self.osd.append((accent or DEFAULT, tuple(own) if all(own) else BACKS, INTENSITY, osd[start] == 'auto'))
        backs = BACKS
        if bg:
            stored = tuple(clean(c) for c in (ground, surface, raised))
            if all(stored):
                backs = stored
        return INTENSITY, clean(colour) or DEFAULT, backs, clean(bg) or GROUND

    def look(self):
        """The settings the colours are made with."""
        return self.fallback, self.backs, self.level, self.ground

    def film(self):
        return NEUTRAL if self.plain or not self.last else self.last

    def show_tints(self, instant=False):
        self.logo.show(self.film(), self.look(), instant)

    def tints(self, values, still, now):
        """The colour of the clearlogo; without values nothing changes."""
        waiting = False
        if values and not still:
            shown = self.once_logo or values[0]
            logo = LOGO + shown
            waiting = self.logo.rest(shown, now, logo in self.reading and logo not in self.found)
        self.show_tints()
        return waiting or self.logo.busy

    def show(self, instant=False):
        look = self.look()
        self.fader.go(interface(self.film(), look), instant)
        self.show_tints(instant)
        self.dialogs.go(interface(NEUTRAL, look), instant=True)
        self.show_osd()
        colours = panel_colours(self.last, look) if self.last else {}
        self.panels.show(colours)
        if colours:
            self.page.go(page_colours(colours), instant or not self.ground_on)
        if self.last and not self.plain:
            self.home.setProperty(PANELS_ON, '1')
        else:
            self.home.clearProperty(PANELS_ON)

    def show_osd(self):
        panels = osd_colours(self.osd_film, self.osd[0][2]) if self.osd_film and any(osd[3] for osd in self.osd) else {}
        for fader, (fallback, backs, level, auto) in zip(self.osds, self.osd):
            film = NEUTRAL
            if auto and panels:
                film = self.osd_film
                backs = tuple(panels[name][2:] for name in ('ground', 'surface', 'raised'))
            fader.go(interface(film, (fallback, backs, level)), instant=True)
        self.osd_panels.show(panels)

    def settings(self, recheck=False):
        """Reads the settings again."""
        if recheck:
            self.home.clearProperty(RECHECK)
        osd, look = self.osd, self.read_settings()
        if osd == self.osd and look == (self.level, self.fallback, self.backs, self.ground):
            return
        self.level, self.fallback, self.backs, self.ground = look
        self.show()

    def player_colour(self, now):
        """The playing video's colour, once per video: that of its logo, else the default."""
        if self.player_rgb:
            return
        waited, colour = now - self.played_at, None
        if not self.played_logo:
            self.played_logo = first_label(*PLAYER_LOGO + ((PLAYER_CROP,) if waited >= PLAYER_CROP_AFTER else ()))
        if self.played_logo:
            logo = LOGO + self.played_logo
            colour = self.cache.get(logo)
            if not colour and (self.cache.broken or not self.read(logo)):
                colour = self.cache.get(logo) or NO_COLOUR
        if colour or waited >= PLAYER_LOGO_WAIT:
            self.player_rgb = NEUTRAL if colour in (None, NO_COLOUR) else colour

    def read(self, picture):
        """Has the colour of a logo read in a thread, as Kodi may take seconds to load it. True until it is there."""
        for done in list(self.found):
            self.cache.learn(done, self.found.pop(done))
            self.reading.discard(done)
            if done == picture:
                return False
        if picture not in self.reading and len(self.reading) < 2:
            self.reading.add(picture)
            threading.Thread(target=self.fetch, args=(picture,)).start()
        return True

    def fetch(self, picture):
        colour = None
        try:
            colour = image_colour(picture[len(LOGO):])
        finally:
            self.found[picture] = colour

    def update(self, values, now):
        """values: what the loop read for LABELS. True while something moves."""
        values, tints, opened = values[:-2], values[-2:-1], ''.join(values[-1:])
        if opened != self.opened:
            self.opened, self.opened_at, self.once_logo = opened, now, None
        still = not values or values[0] == 'menu' or values[1] == 'wait'
        logo = ''.join(tints)
        if self.opened and not still and values[1] == 'info':
            self.once_logo = self.once_logo or logo or None
            logo = self.once_logo or ''
        busy = self.accent(values, logo, now)
        return self.tints(tints, still, now) or busy

    def accent(self, values, logo, now):
        """logo: the one on screen, on the info page that of this opening."""
        plain, page, value = '', '', None
        if values:
            plain, page = values[0], values[1]
        still = plain == 'menu' or page == 'wait'
        default = False
        if still:
            plain = ''
        elif page == 'info' and logo:
            value = LOGO + logo
        elif page == 'info' and now - self.opened_at < ONCE_WAIT:
            still, plain = True, ''  # its logo may still come
        elif page in ('info', 'person', 'song'):
            default = True
        elif values and page in ('1', ''):
            value = LOGO + logo if logo else ''
        rgb = None
        current = playing_file(self.player)
        if current:
            if current != self.played_file:
                self.played_file, self.played_logo, self.player_rgb, self.played_at = current, '', None, now
            self.player_colour(now)
        else:
            self.played_file, self.played_logo, self.player_rgb = '', '', None
        pending = False
        player = bool(self.player_rgb) and page == 'player' and not still
        if player:
            rgb, plain, self.seen = self.player_rgb, '', None
        elif default:
            rgb, plain, self.seen = NEUTRAL, '', None
        elif plain == '1':
            if not self.plain_since:
                self.plain_since = now
            pending = not self.plain and now - self.plain_since < PLAIN_SETTLE
        else:
            if value != self.seen and not still:
                self.seen, self.since, self.seen_rgb, self.done = value, now, None, value is None
            if self.seen is not None and not self.done:  # under a dialog too: that of the title focused before it opened
                known = self.cache.get(self.seen) if self.seen else None
                rested = now - self.since
                if self.seen:
                    settle = SETTLE if known else DECODE_SETTLE
                else:
                    settle = NO_LOGO_SETTLE if page == '1' else NO_TITLE_SETTLE
                if rested < settle:
                    pending = True
                elif self.seen and not known and not self.cache.broken and self.read(self.seen):
                    pending = rested < TINT_WAIT  # after that it is still taken, but not waited for
                else:
                    rgb, self.done = known or (self.cache.get(self.seen) if self.seen else None), True
                    if not rgb or rgb == NO_COLOUR:
                        rgb = NEUTRAL
                    self.seen_rgb = rgb
            elif value is not None:
                rgb = self.seen_rgb
        if player:
            self.from_player = True
        elif rgb:
            self.page_rgb, self.from_player = rgb, False
        elif self.from_player and not still and not pending:  # back from the video on a page without a colour
            rgb, self.from_player = self.page_rgb or NEUTRAL, False
        osd_film = self.player_rgb if current else None if page == 'song' else self.osd_film
        if osd_film != self.osd_film:
            self.osd_film = osd_film
            self.show_osd()
        if plain != '1':
            self.plain_since = 0.0
        was = self.plain
        if plain == '1':
            self.plain = was or not pending
        elif not still and rgb:  # not before the new item's colour is known
            self.plain = False
        if values and not still:
            self.ground_on = page in ('', 'song')
        if rgb and rgb != self.last:
            self.last, self.changed = rgb, now
            self.show()
        elif self.plain != was:
            self.show()
        if self.last and self.last != self.saved and now - self.changed > SAVE_AFTER:
            self.saved = self.last
            xbmc.executebuiltin('Skin.SetString(%s,%s)' % (LAST, self.last))
        if self.cache.dirty and now - self.cache.touched > CACHE_SAVE_AFTER:
            self.cache.save()
        self.fader.step()
        self.page.step()
        return pending or self.fader.busy or self.page.busy or bool(current and not self.player_rgb)

    def close(self, quitting):
        self.cache.save()
        if quitting:
            self.fader.clear()
            self.dialogs.clear()
            for fader in self.osds:
                fader.clear()
            self.osd_panels.show({})
            self.logo.clear()
            self.home.clearProperty(PANELS_ON)
            self.panels.show({})
            self.page.clear()
