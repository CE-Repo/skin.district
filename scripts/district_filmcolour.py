"""Film colour (Skin settings > Colours > Interface colour: Film colour): the accent follows the focused film.

It colours the accent (buttons, the active menu item, progress lines, focus ring, halo) and the dark panels of menus,
dialogs, notifications and the OSD. Backgrounds, cards and text stay as they are.

Where the colour comes from
    First the clearlogo the video info or Home's spotlight (while its buttons show) shows ($VAR[DSPy_Logo],
    logo_colour); the pictures below only without a logo or when that is white, grey or black.
    On Home ($VAR[DSPy_HomeFanart]): while the spotlight's buttons show, the fanart behind them; without buttons the
    cover, the focused card's or (menu bar) the spotlight's. Elsewhere: the focused item's artwork, poster first (SOURCE: poster, the show's poster, fanart, thumb; albums, songs and
    artists: their thumb first). On Home the item is the one of Container(TMDbHelper.WidgetContainer) (the spotlight
    or the focused row), elsewhere ListItem; while the video / music info is open (Window(Home).Property(district.art.info))
    it is the info's own item. During video playback it is the playing video's: the clearlogo the Video OSD shows
    ($VAR[DSPy_PlayerLogo]), without one or when it is white, grey or black the poster (else fanart), without any usable
    picture the chosen accent; taken once at the start of the video. A cover is decoded once (64 x 64 pixels, reduced to QUANT_COLOURS colours, the
    coloured clusters grouped by hue, the group with the largest share x colourfulness wins) and its colour is kept
    in memory and in special://profile/addon_data/skin.district/filmcolour.json.

The buttons of Home's spotlight and of the video info have a colour of their own (ButtonColour, Window(Home).Property(district.btn.*)): that
of the clearlogo shown, on Home the spotlight's or the focused card's ($VAR[DSPy_BtnLogo]), without a usable one the
fanart's ($VAR[DSPy_BtnFanart]), while the rest of Home takes the focused card's cover. Only the
focused button shows it.

The menus and dialogs (Includes_District.xml, DSPyE_Menu) have one too, panels and accent (DialogColour,
Window(Home).Property(district.dlg.*)): on Home and the video info that of the buttons, elsewhere that of the focused
item's clearlogo ($VAR[DSPy_ShownLogo]), without a usable one its artwork's, during video playback the playing video's.
It follows the page, so it is there before a dialog opens; while one is open, and on pages without a title, it stays.

How the accent is built (palette)
    In OKLCH: the film's hue at the lightness where sRGB has the most colour for it (its cusp, kept within ACCENT_L),
    with a chroma of Skin.String(district.colour.intensity) (Skin settings > Colours > Colour intensity, 0-100 %,
    empty = DEFAULT_INTENSITY) of the most sRGB allows there: 100 % is the clearest colour the screen can show, 0 %
    a pale one (LOWEST_INTENSITY of it), never a grey. How much the film's hue shows follows its colourfulness:
    a black and white or grey poster leaves the chosen accent colour (it goes with the background colour:
    district_ground.accent_of). Last, the accent is lightened where it would read below 3:1 on the backgrounds
    (also the global background colour of district_ground.py); the text on it is the page colour or white, whichever
    reads better.

The chosen accent colour is the default: it shows until the first cover gives a colour (and for colourless ones).
It also shows for a title without any usable picture (TITLE_TYPES), and on every page without fanart (PLAIN: settings,
weather, favourites ...) until an item with a colour has the focus again. Otherwise the last film's colour stays until
another cover brings a new one; it is saved in Skin.String(district.art.last) once it has stood for SAVE_AFTER seconds, so it is back at
once after a restart.

While Interface colour is Fixed (Skin.String(district.colour.mode) = fixed, $VAR[DSPy_Fixed]) no picture is read: the chosen
accent stands everywhere, at the slider's intensity.

The result: Window(Home).Property(district.art.<accent|accenttext|btntext|onaccent|halo>) and district.art.accent.rgb (the
see-through focus ring). Includes_District.xml picks them up while $EXP[DS_ArtPalette] is true. It runs in the host
loop of District's one Python instance (district_host.py), which reads FilmColour.labels() in its one info label call
per tick and hands the values to FilmColour.update().
"""
import colorsys
import math
import time

import xbmc
import xbmcvfs

from district_common import first_label, info_labels, logger, open_image, read_items, window_labels, write_items

log = logger('district_filmcolour')

PREFIX = 'district.art.'
TOKENS = ('accent', 'accenttext', 'btntext', 'onaccent', 'halo')
RGB = 'accent.rgb'
BUTTONS = 'district.btn.'  # the same tokens for the buttons of Home's spotlight (ButtonColour)
DIALOGS = 'district.dlg.'  # the same tokens and those of the panels (PANELS) for the menus and dialogs (DialogColour)
# set by the settings (and district_accent.py / district_ground.py): look at the settings at once
RECHECK = 'district.art.recheck'
LAST = 'district.art.last'
SAVE_AFTER = 3.0
# the chosen accent's default (colors/defaults.xml d_accent)
DEFAULT = '7eadf0'
# the film accent's lightness: its hue's cusp (the lightness with the most chroma in sRGB), kept within this range
# (darker would not read on black, lighter turns pastel)
ACCENT_L = (0.64, 0.86)
# colour intensity slider (0-100 %): share of the most chroma sRGB has at that lightness and hue, from LOWEST_INTENSITY
# (0 %) to all of it (100 %)
INTENSITY = 'district.colour.intensity'
DEFAULT_INTENSITY = 1.0
LOWEST_INTENSITY = 0.3
# how colourful the film's colour must be for its hue to show (OKLCH chroma): below GREY_FROM the chosen accent
# stays, above GREY_TO the film's hue shows fully, in between they are blended
GREY_FROM = 0.02
GREY_TO = 0.07
# contrast of the accent against the backgrounds (as district_accent.NEED)
NEED = 3.0
HALO_ALPHA = '59'
INK = 'ffffff'
# the dark panels of notifications and the OSD in the last film's hue: the tokens of district_ground.derive(), as
# Window(Home).Property(district.film.<token>) (AARRGGBB; <surface|raised>.rgb without the alpha), and district.film.on
# while the accent on show is a film's
PANELS = 'district.film.'
PANELS_ON = PANELS + 'on'
GROUND = '091b34'         # district_ground.DEFAULT
BACKS = ('030912', '0f1a28', '1a2431')   # ground, surface, raised (colors/defaults.xml)

# the focused item's artwork, first one set (the prefix: 'ListItem.' or 'Container(id).ListItem.')
HOME_FANART = '$VAR[DSPy_HomeFanart]'
LOGO = '$VAR[DSPy_Logo]'
SHOWN_LOGO = '$VAR[DSPy_ShownLogo]'  # in the library the focused item's (DialogColour)
# '1': a page without fanart, on the plain ground: the chosen accent; 'film': the last film's colour all the same;
# 'menu': a menu or dialog is open, nothing changes
PLAIN = '$VAR[DSPy_Plain]'
# ButtonColour: Home or the video info shows a title ('1'), its clearlogo, its fanart
BUTTON_LABELS = ('$VAR[DSPy_BtnOn]', '$VAR[DSPy_BtnLogo]', '$VAR[DSPy_BtnFanart]')
SOURCE = ('Art(poster)', 'Art(tvshow.poster)', 'Art(fanart)', 'Art(tvshow.fanart)', 'Art(thumb)')
MUSIC_SOURCE = ('Art(thumb)', 'Art(album.thumb)', 'Art(fanart)')
MUSIC_TYPES = ('album', 'song', 'artist')
# a title of these types without a logo and picture to take a colour from shows the chosen accent; anything else without
# artwork (menus, settings, a list still loading) keeps the last film's colour
TITLE_TYPES = MUSIC_TYPES + ('movie', 'tvshow', 'season', 'episode', 'set', 'musicvideo', 'video')
NEUTRAL = '808080'       # a grey: palette() gives exactly the chosen accent for it
PLAYER_ART = ('Player.Art(poster)', 'Player.Art(tvshow.poster)', 'Player.Art(fanart)',
              'Player.Art(tvshow.fanart)', 'Player.Art(thumb)')
PLAYER_LOGO = '$VAR[DSPy_PlayerLogo]'
PLAYER_ART_WAIT = 10.0   # the playing video's artwork may not be there at once: read again for this long
# the clearlogo TMDb Helper found for a video without one of its own comes later; right after the start it can still be
# the last video's, so it counts only after this long
PLAYER_CROP = 'Window(Home).Property(TMDbHelper.Player.CropImage)'
PLAYER_CROP_AFTER = 4.0
# a focused cover must stand this long before the accent follows it (one recolouring when scrolling stops); a cover
# not in the cache a little longer, so no picture is decoded for a film only passed over
SETTLE = 0.08
DECODE_SETTLE = 0.25
PLAIN_SETTLE = 0.15  # a list passes through a state without items while it changes
# the accent is eased from one colour to the next in FADE seconds, FRAME seconds per step
FADE = 0.3
FRAME = 0.075

# the settings, read every few seconds in one call: Interface colour Fixed, the chosen accent, the global background
SETTINGS_LABELS = ('$VAR[DSPy_Fixed]', 'Skin.String(%s)' % INTENSITY, 'Skin.String(district.fix.colour)', 'Skin.String(district.bg.colour)',
                   'Skin.String(district.bg.ground)', 'Skin.String(district.bg.surface)', 'Skin.String(district.bg.raised)')
# read by the host loop with every tick
TICK_LABELS = window_labels(RECHECK)

CACHE_FILE = 'special://profile/addon_data/skin.district/filmcolour.json'
CACHE_VERSION = 2
CACHE_MAX = 4000
CACHE_SAVE_AFTER = 5.0
BROKEN_AFTER = 5

ANALYSE_SIZE = 64
QUANT_COLOURS = 12
DARK_L = 0.20
LIGHT_L = 0.95
COLOURFUL_C = 0.025
HUE_GROUP = math.radians(32)
CHROMA_BIAS = 0.03
# clearlogos: only what is not see-through counts, and so much of it must be coloured (else white, grey or black)
LOGO_SIZE = 160
LOGO_COLOURED = 0.12
LOGO_GREY = 0.05         # chroma below which a logo's colour counts as grey
# a logo is dark (logo_dark) when less than LOGO_READ of it has at least this lightness
LOGO_READ_L = 0.36
LOGO_READ = 0.15
NO_COLOUR = '-'          # in the cache: a logo without colour


# ==============================================================================================
# colour maths: sRGB <-> OKLab / OKLCH (Bjoern Ottosson), WCAG contrast
# ==============================================================================================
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
    """Pull crimson / magenta hues (HLS 300-360 deg) halfway towards red: tints of them read mauve or pink, while
    the film's colour is usually a red."""
    deg = hue * 360.0
    if deg > 300.0:
        deg = 360.0 - (360.0 - deg) * 0.5
    return (deg % 360.0) / 360.0


def film_hue(rgb):
    """The film colour's OKLCH hue after warp()."""
    h, l, s = _hls(rgb)
    return lch(lab(_hex(warp(h), l, s)))[2]


def lift(rgb, backs, need=NEED):
    """rgb lightened (OKLCH lightness up, hue and chroma kept where sRGB allows) until it reads on every background."""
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
    """The OKLab lightness at which sRGB has the most chroma for hue h (in steps of 0.01, cached per degree)."""
    key = int(round(math.degrees(h))) % 360
    if key not in _CUSP:
        hue = math.radians(key)
        _CUSP[key] = max((max_chroma(L / 100.0, hue), L / 100.0) for L in range(30, 99))[1]
    return _CUSP[key]


def intensity(value):
    """The slider's value (Skin.String(district.colour.intensity)) as LOWEST_INTENSITY-1.0."""
    try:
        share = max(0.0, min(1.0, int(value) / 100.0))
    except (TypeError, ValueError):
        return DEFAULT_INTENSITY
    return LOWEST_INTENSITY + (1.0 - LOWEST_INTENSITY) * share


def button_text(rgb, white=0.45):
    """The text on a focused glass button ($VAR[DS_BtnText]): the accent mixed with white (as district_accent.button_text)."""
    return 'ff' + ''.join('%02x' % int(round(v + (255 - v) * white)) for v in bytes.fromhex(rgb))


def palette(film, fallback=DEFAULT, backs=BACKS, level=DEFAULT_INTENSITY):
    """The accent tokens for the film's colour film (rrggbb), next to the chosen accent fallback (rrggbb), on the
    backgrounds backs (ground, surface, raised), at the colour intensity level (LOWEST_INTENSITY-1.0)."""
    L, a, b = lab(fallback)
    own = L, a * level, b * level  # the slider sets how vivid this one is as well
    weight = _smoothstep(GREY_FROM, GREY_TO, lch(lab(film))[1])
    hue = film_hue(film)
    L = max(ACCENT_L[0], min(ACCENT_L[1], cusp(hue)))
    tinted = from_lch(L, level * max_chroma(L, hue), hue)
    accent = lift(lab_hex(mix_lab(own, tinted, weight)), backs)
    dark = backs[0]
    on = dark if contrast(accent, dark) >= contrast(accent, INK) else INK
    return {'accent': 'ff' + accent, 'accenttext': 'ff' + accent, 'onaccent': 'ff' + on, 'halo': HALO_ALPHA + accent}


def interface(film, look):
    """palette() at the settings look (FilmColour.look), with the text on the glass buttons ($VAR[DS_GlassText])."""
    colours = palette(film, *look[:3])
    colours['btntext'] = button_text(colours['accent'][2:])
    return colours


def film_ground(film, ground, level):
    """The film's colour as a background colour: its hue in the tone of the picker's colours; the greyer the film, the
    closer to the chosen background colour ground."""
    import district_ground  # it imports this module
    light, chroma, _ = lch(lab(district_ground.DEFAULT))
    weight = _smoothstep(GREY_FROM, GREY_TO, lch(lab(film))[1])
    tinted = from_lch(light, min(level * chroma, max_chroma(light, film_hue(film))), film_hue(film))
    return district_ground.dark_enough(lab_hex(mix_lab(lab(ground), tinted, weight)))


def panel_colours(film, look):
    """The panels' tokens in the film's hue, at the settings look (FilmColour.look)."""
    import district_ground
    _, _, level, ground = look
    colours = district_ground.derive(film_ground(film, ground, level))
    for name in ('surface', 'raised'):
        colours[name + '.rgb'] = colours[name][2:]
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


# ==============================================================================================
# the colour of a picture
# ==============================================================================================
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
    return lab_hex((best[3] / best[2], best[4] / best[2], best[5] / best[2]))


def logo_clusters(img):
    """The colours of a clearlogo (a PIL image), of what is not see-through: [(count, lab, rrggbb)]."""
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
    """Is a clearlogo (a PIL image) too dark to read on the skin's ground?"""
    clusters = logo_clusters(img)
    total = sum(c[0] for c in clusters)
    return bool(total) and sum(c[0] for c in clusters if c[1][0] >= LOGO_READ_L) < LOGO_READ * total


def logo_colour(img):
    """The main colour of a clearlogo (a PIL image) as rrggbb, NO_COLOUR when it is (nearly) all white, grey or black."""
    clusters = logo_clusters(img)
    groups = [g for g in hue_groups(clusters) if math.hypot(g[4], g[5]) / g[2] >= LOGO_GREY]
    if not groups or max(groups, key=lambda g: g[1])[2] < LOGO_COLOURED * sum(c[0] for c in clusters):
        return NO_COLOUR
    return group_colour(groups)


def main_colour(img):
    """The main colour of a PIL image as rrggbb."""
    from PIL import Image
    if img.mode in ('RGBA', 'LA', 'PA') or (img.mode == 'P' and 'transparency' in img.info):
        img = img.convert('RGBA')
        back = Image.new('RGBA', img.size, (0, 0, 0, 255))
        back.alpha_composite(img)
        img = back
    img = img.convert('RGB')
    if max(img.size) > ANALYSE_SIZE:
        img.thumbnail((ANALYSE_SIZE, ANALYSE_SIZE), getattr(Image, 'BOX', 4))
    quant = img.quantize(colors=QUANT_COLOURS, method=2)
    pal = quant.getpalette()
    clusters = []
    for count, index in quant.getcolors(256) or ():
        rgb = '%02x%02x%02x' % tuple(pal[index * 3:index * 3 + 3])
        clusters.append((count, lab(rgb), rgb))
    quant.close()
    if not clusters:
        return None
    groups = hue_groups(clusters)
    if groups:
        return group_colour(groups)
    # no colour at all (black and white): the average in linear light, a grey
    total = float(sum(c[0] for c in clusters))
    mean = [0.0, 0.0, 0.0]
    for count, _value, rgb in clusters:
        for i, c in enumerate(_linear_rgb(rgb)):
            mean[i] += c * count / total
    return lab_hex(_lab_linear(*mean))


def image_colour(path, logo=False):
    try:
        img = open_image(path)
        img.draft('RGB', (ANALYSE_SIZE, ANALYSE_SIZE))
        try:
            return logo_colour(img) if logo else main_colour(img)
        finally:
            img.close()
    except Exception as exc:  # no PIL, unreadable picture, ...
        log('no colour from %s (%s)' % (path, exc))
        return None


class ColourCache:
    """{artwork path: rrggbb} in memory and on disk; the least recently used entries are dropped first."""

    def __init__(self, path=CACHE_FILE):
        self.path = xbmcvfs.translatePath(path)
        self.data = read_items(self.path, CACHE_VERSION)
        self.dirty = False
        self.touched = 0.0
        # pictures in a row that gave no colour: from BROKEN_AFTER on PIL is taken as unusable in this interpreter (after
        # a skin update or reload it can fail until Kodi restarts) and only colours already cached are used
        self.failed = 0
        self.broken = False

    def get(self, key):
        value = self.data.pop(key, None)
        if value is not None:
            self.data[key] = value
        return value

    def known(self, logo, art):
        """The colour of a logo, else (none, or a colourless one) of the artwork art; None when not in the cache."""
        value = self.get('logo:' + logo) if logo else NO_COLOUR
        return self.get(art) if value == NO_COLOUR and art else value if value != NO_COLOUR else None

    def pick(self, logo, art):
        value = self.colour('logo:' + logo, logo) if logo else NO_COLOUR
        if value and value != NO_COLOUR:
            return value
        return self.colour(art) if art else None

    def colour(self, key, logo=''):
        """The colour of the picture key (logo: the path of a clearlogo, kept under key)."""
        value = self.get(key)
        if value is None and not self.broken:
            value = image_colour(logo or key, bool(logo))
            if not value:
                self.failed += 1
                if self.failed >= BROKEN_AFTER:
                    log('no colours from pictures in this session: cached ones only', xbmc.LOGWARNING)
                    self.broken = True
            if value:
                self.failed = 0
                self.put(key, value)
        return value

    def put(self, key, value):
        self.data[key] = value
        self.dirty = True
        self.touched = time.time()
        while len(self.data) > CACHE_MAX:
            del self.data[next(iter(self.data))]

    def save(self):
        if not self.dirty:
            return
        disk = read_items(self.path, CACHE_VERSION)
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
    """Eases the accent properties from what is shown to a new target (sine in-out)."""

    def __init__(self, home, prefix=PREFIX):
        self.home = home
        self.prefix = prefix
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
            return
        self.start = dict(self.shown)
        self.target = {k: _argb(v) for k, v in colours.items()}
        self.began = time.time()

    def step(self):
        if not self.target:
            return
        t = min(1.0, (time.time() - self.began) / FADE)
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
        self.shown, self.target = {}, {}
        for name in TOKENS:
            self.home.clearProperty(self.prefix + name)
        self.home.clearProperty(self.prefix + RGB)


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


class ButtonColour:
    """The colour of the spotlight's buttons on Home: the clearlogo's, else the fanart's, else the default."""

    PREFIX = BUTTONS

    def __init__(self, home, cache):
        self.cache = cache
        self.fader = Fader(home, self.PREFIX)
        self.fader.clear()
        self.last = ''
        self.seen, self.since, self.done = None, 0.0, False

    def clear(self):
        self.fader.clear()
        self.last, self.seen = '', None

    def update(self, values, now, look):
        """values: of BUTTON_LABELS; look: the settings (FilmColour.look). True while something moves."""
        pending = False
        if values[0]:  # else another window or dialog is in front: the last title's colour comes and stays
            value = tuple(values[1:])
            if value != self.seen:
                self.seen, self.since, self.done = value, now, False
        if self.seen and not self.done:
            known = self.cache.known(*self.seen)
            if now - self.since >= (SETTLE if known else DECODE_SETTLE):
                self.done = True
                rgb = known or self.cache.pick(*self.seen) or ('' if self.cache.broken else NEUTRAL)
                if rgb and rgb != self.last:
                    self.last = rgb
                    self.show(look)
            else:
                pending = True
        self.fader.step()
        return pending or self.fader.busy

    def show(self, look):
        if self.last:
            colours = palette(self.last, *look[:3])
            colours['accenttext'] = button_text(colours['accent'][2:])
            self.fader.go(colours)


class DialogColour(ButtonColour):
    """The colour of the menus and dialogs, panels and accent: found as the buttons' (update), or given (take). Not
    eased: none of them is open while it changes, or one has only just opened."""
    PREFIX = DIALOGS

    def __init__(self, home, cache):
        super().__init__(home, cache)
        self.panels = Panels(home, self.PREFIX)

    def clear(self):
        super().clear()
        self.panels.show({})

    def take(self, rgb, look):
        self.seen = None  # update() looks again, also at the title it had last
        if rgb and rgb != self.last:
            self.last = rgb
            self.show(look)

    def show(self, look):
        if self.last:
            self.panels.show(panel_colours(self.last, look))
            self.fader.go(interface(self.last, look), instant=True)


class FilmColour:
    """The film colour in the host loop: labels() before the tick's info label call, update() with its values."""

    def __init__(self, home):
        self.home = home
        self.cache = ColourCache()
        self.fader = Fader(home)
        self.buttons = ButtonColour(home, self.cache)
        self.dialogs = DialogColour(home, self.cache)
        self.player = xbmc.Player()
        self.panels = Panels(home, PANELS)
        self.fixed, self.level, self.fallback, self.backs, self.ground = self.read_settings()
        self.last = self.saved = clean(xbmc.getInfoLabel('Skin.String(%s)' % LAST))
        self.changed = 0.0
        self.plain, self.plain_since = False, 0.0  # the chosen accent shows, last is kept
        self.prefix = 'ListItem.'
        self.title = False  # the focused item is a film, show, album ... (art)
        # the focused cover, since when it stands, its colour, and whether it is done (nothing more read for it)
        self.seen, self.since, self.seen_rgb, self.done = None, time.time(), None, False
        self.played_file, self.played_logo, self.played_art, self.player_rgb, self.art_until = '', '', '', None, 0.0
        home.clearProperty(RECHECK)
        self.show(instant=True)  # the last film's colour at once (after a restart)
        if not self.fixed:
            self.dialogs.take(self.last, self.look())  # until the page shows a title

    def read_settings(self):
        fixed, level, colour, bg, ground, surface, raised = info_labels(*SETTINGS_LABELS)
        backs = BACKS
        if bg:
            stored = tuple(clean(c) for c in (ground, surface, raised))
            if all(stored):
                backs = stored
        return fixed == '1', intensity(level), clean(colour) or DEFAULT, backs, clean(bg) or GROUND

    def look(self):
        """The settings the colours are made with: palette()'s fallback, backs and level, and the background colour."""
        return self.fallback, self.backs, self.level, self.ground

    def show(self, instant=False):
        self.fader.go(interface(NEUTRAL if self.plain or self.fixed or not self.last else self.last, self.look()), instant)
        self.show_panels()

    def show_panels(self):
        film = self.last and not self.fixed
        self.panels.show(panel_colours(self.last, self.look()) if film else {})
        if film and not self.plain:
            self.home.setProperty(PANELS_ON, '1')
        else:
            self.home.clearProperty(PANELS_ON)

    def labels(self, widget, info_open):
        """The info labels this tick needs: the focused item's artwork and type (none while Fixed)."""
        if self.fixed:
            return ()
        self.prefix = 'Container(%s).ListItem.' % widget if widget.isdigit() and not info_open else 'ListItem.'
        # the info dialog over Home: its own item, not Home's fanart (an empty $INFO[] label stands in)
        return (PLAIN, SHOWN_LOGO, LOGO, HOME_FANART if not info_open else 'Window(Home).Property(district.none)') + tuple(
            self.prefix + part for part in SOURCE + MUSIC_SOURCE + ('DBType',)) + BUTTON_LABELS

    def settings(self, recheck=False):
        """Read the settings again (every few seconds, and at once on recheck)."""
        if recheck:
            self.home.clearProperty(RECHECK)
        fixed, *look = self.read_settings()
        if [fixed, *look] == [self.fixed, self.level, self.fallback, self.backs, self.ground]:
            return
        if fixed and not self.fixed:
            self.buttons.clear()
            self.dialogs.clear()
            self.seen, self.done = None, False
        self.fixed = fixed
        self.level, self.fallback, self.backs, self.ground = look
        self.show()
        if not fixed:
            self.buttons.show(self.look())
            if self.dialogs.last:
                self.dialogs.show(self.look())
            else:
                self.dialogs.take(self.last, self.look())

    def art(self, values):
        """(clearlogo shown or '', artwork) to take the colour from, None without any."""
        logo, fanart, values = values[0], values[1], values[2:]
        self.title = values[-1] in TITLE_TYPES
        if fanart:  # Home: the fanart it shows
            return logo, fanart
        n = len(SOURCE)
        video, music, dbtype = values[:n], values[n:n + len(MUSIC_SOURCE)], values[-1]
        for value in (music if dbtype in MUSIC_TYPES else video):
            if value:
                return logo, value
        return (logo, '') if logo or self.title else None

    def player_colour(self, now):
        """The playing video's colour (player_rgb): its clearlogo's, else its poster's or fanart's, else the default."""
        if self.played_logo:
            return
        if now >= self.art_until:
            if not self.player_rgb and not self.cache.broken:
                self.player_rgb = NEUTRAL
            return
        logo = first_label(PLAYER_LOGO)
        if logo and logo == first_label(PLAYER_CROP) and self.art_until - now > PLAYER_ART_WAIT - PLAYER_CROP_AFTER:
            logo = ''
        art = self.played_art or first_label(*PLAYER_ART)
        if logo or art != self.played_art:
            self.played_logo, self.played_art = logo, art
            self.player_rgb = self.cache.pick(logo, art)

    def update(self, values, now):
        """values: what the loop read for labels(); returns True while something moves (the loop then ticks fast)."""
        if self.fixed:
            self.fader.step()
            return self.fader.busy
        moving = False
        plain, shown_logo, titled = '', '', ''  # titled: Home or the video info shows a title
        if values:
            buttons = values[-len(BUTTON_LABELS):]
            plain, shown_logo, values = values[0], values[1], values[2:-len(BUTTON_LABELS)]
            titled = buttons[0]
            moving = self.buttons.update(buttons, now, self.look())
            if titled or plain == 'menu':
                moving = self.dialogs.update(buttons, now, self.look()) or moving
        rgb = None
        current = playing_file(self.player)
        if current:
            if current != self.played_file:
                self.played_file, self.played_logo, self.played_art, self.player_rgb = current, '', '', None
                self.art_until = now + PLAYER_ART_WAIT
            self.player_colour(now)
            rgb = self.player_rgb
        else:
            self.played_file, self.played_logo, self.played_art, self.player_rgb = '', '', '', None
        pending = False
        menu = plain == 'menu'  # a dialog over any page: it has its own colour (DialogColour), the page keeps its accent
        if menu:
            plain, values = '', ()
        if rgb:  # the playing video's colour, on every page
            plain = ''
            if not menu and not titled:
                self.dialogs.take(rgb, self.look())
        elif plain == '1':
            if not self.plain_since:
                self.plain_since = now
            pending = not self.plain and now - self.plain_since < PLAIN_SETTLE
        elif values:
            value = self.art(values)
            if value and not titled:  # the library: its clearlogo first, the page itself takes the artwork's colour
                moving = self.dialogs.update(('1', shown_logo or value[0], value[1]), now, self.look()) or moving
            if value != self.seen:
                self.seen, self.since, self.seen_rgb, self.done = value, now, None, not value
            if self.seen and not self.done:  # nothing seen yet: no item since the start (an empty library)
                known = self.cache.known(*self.seen)
                if now - self.since >= (SETTLE if known else DECODE_SETTLE):
                    self.seen_rgb, self.done = known or self.cache.pick(*self.seen), True
                    if not self.seen_rgb and self.title and not self.cache.broken:
                        self.seen_rgb = NEUTRAL
                else:
                    pending = True
            rgb = self.seen_rgb
        if plain != '1':
            self.plain_since = 0.0
        was = self.plain
        if plain == '1':
            self.plain = was or not pending
        elif rgb or plain == 'film':  # not before the new item's colour is known: no flash of the last film's
            self.plain = False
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
        return moving or pending or self.fader.busy or (current and not self.played_logo and not self.played_art and now < self.art_until)

    def close(self, quitting):
        self.cache.save()
        if quitting:
            self.fader.clear()
            self.buttons.clear()
            self.dialogs.clear()
            self.home.clearProperty(PANELS_ON)
            self.panels.show({})
