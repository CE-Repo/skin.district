"""Film colour: the accent follows the focused film on Home, the info and person pages, in the fullscreen video with its OSD and the
playing song on its page with the music OSD (Includes_District.xml, DSPyE_FilmPage). Every other
page (the libraries, add-ons, search, live TV ...) has the accent of the background colour, as the menus.

It colours the accent (buttons, the active menu item, progress lines, focus ring, halo) and the dark panels of the info pages
and the ground of these pages (PAGE). Text stays as it is.

Where the colour comes from
    On Home, the video info, person pages: the fanart on screen or, in the lists, of the focused
    item ($VAR[DSPy_TitleArt]; with Cycle fanart the one that is on now); without one the title's poster. $VAR[DSPy_TitleOn] says
    whether there is a title.
    The video info and person pages take their colours once per opening (FilmColour.once): what has the focus there, or artwork
    that comes later, does not change them.
    A person page has the colours of the video info it was opened from, the accent's and the clearlogo's (FilmColour.info);
    opened from elsewhere those of its picture.
    Elsewhere: the focused item's artwork, fanart first (SOURCE: fanart, the
    show's fanart, poster, thumb; albums, songs and artists: their thumb first). On Home the item is the one of
    Container(TMDbHelper.WidgetContainer) (the spotlight or the focused row), elsewhere ListItem; while the video
    info is open (Window(Home).Property(district.art.info)) it is the info's own item.
    Only the fullscreen video (with its OSD) takes the playing video's: its poster (else fanart), as it is, not
    blurred (COVER), without any usable picture the chosen accent; taken once at the start of the video.
    On the page of the playing song with the music OSD it is the cover, also where there is a fanart: its colour as it is, not blurred, the one its focus
    ring has (COVER).
    Elsewhere what counts is the picture blurred (blurred), so the accent is a colour that fills a good part of it. Pictures with see-through parts (channel logos, icons) are taken as they are.
    One more colour has a source of its own (Tint); without a colour there it is the accent:
        the clearlogo's (district.tint.logo.*): Home's buttons, the line in the menu bar, the focus ring of the cards and the marks
        on them, of the logo on screen ($VAR[DSPy_ShownLogo]); a white, grey or black one has no colour
    A picture is decoded once (small, reduced to QUANT_COLOURS colours, the coloured clusters grouped by hue, the
    group with the largest share x colourfulness wins) and its colour is kept in memory and in
    special://profile/addon_data/skin.district/filmcolour.json.

The menus and dialogs (Includes_District.xml, DSPyE_Menu) and the pages without the film colour (DS_BlueNow) always have
the accent of the background colour, also over a page with the film's: it has properties of its own
(Window(Home).Property(district.menu.*)). While one is open nothing changes.

How the accent is built (palette)
    In OKLCH: the film's hue at the lightness where sRGB has the most colour for it (its cusp, kept within ACCENT_L),
    with a chroma of Skin.String(district.colour.intensity) (Skin settings > Colours > Colour intensity, 0-100 %,
    empty = DEFAULT_INTENSITY) of the most sRGB allows there: 100 % is HIGHEST_INTENSITY of it, 0 %
    a pale one (LOWEST_INTENSITY of it), never a grey. How much the film's hue shows follows its colourfulness:
    a black and white or grey picture leaves the chosen accent colour (it goes with the background colour:
    district_ground.accent_of). Last, the accent is lightened where it would read below 3:1 on the backgrounds
    (also the global background colour of district_ground.py); the text on it is the page colour or white, whichever
    reads better.

The chosen accent colour is the default: it shows until the first title gives a colour (and for colourless ones).
It also shows for a title without any usable picture (TITLE_TYPES), and on every page without fanart (PLAIN) until an item
with a colour has the focus again. Otherwise the last film's colour stays until another title brings a new one; it is saved
in Skin.String(district.art.last) once it has stood for SAVE_AFTER seconds, so it is back at once after a restart.

The result: Window(Home).Property(district.art.<accent|accenttext|btntext|onaccent|halo>) and district.art.accent.rgb (the
see-through focus ring). Includes_District.xml picks them up while $EXP[DS_ArtPalette] is true. It runs in the host
loop of District's one Python instance (district_host.py), which reads FilmColour.labels() in its one info label call
per tick and hands the values to FilmColour.update().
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
OSDS = 'district.osdacc.'   # and for the video and music page with their OSDs: the accent of the OSD's own colour
OSD_PANELS = 'district.osdfilm.'  # its panels, while the OSD's colour is Automatic (district_ground.AUTO): the playing film's cover's
BUTTONS = 'district.tint.btn.'  # the glass buttons with the focus on Home and the info pages: the clearlogo's colour or white
PAGE = 'district.page.'         # the page's ground in the film's colour (Includes_Common.xml, DS_FilmGround)
PAGE_TOKENS = ('ground', 'glow', 'glow2')
PAGE_LIGHT = 1.22           # how much lighter than a chosen background colour it is; higher is lighter
INFO_KEPT = 4.0             # seconds after an info page in which a person page still counts as opened from it
PAGE_CHROMA = 0.5           # how colourful it is, of the most sRGB allows at its lightness (at 100 % colour intensity)
PAGE_PALE = 0.4             # the least of that, for the palest film
# beside a white or light grey edge the ground is a lighter grey: its glow at the most (the white text still reads on it)
PAGE_WHITE = '585858'
PAGE_FADE = 0.6             # it is the whole screen: eased more slowly than the accent
DIALOGS = 'district.menu.'  # the same tokens for the menus and dialogs: the chosen accent on every page
# set by the settings (and district_accent.py / district_ground.py): look at the settings at once
RECHECK = 'district.art.recheck'
LAST = 'district.art.last'
SAVE_AFTER = 3.0
# the chosen accent's default (colors/defaults.xml d_accent)
DEFAULT = 'b0b0b0'
# the film accent's lightness: its hue's cusp (the lightness with the most chroma in sRGB), kept within this range
# (darker would not read on black, lighter turns pastel)
ACCENT_L = (0.64, 0.80)
# colour intensity slider (0-100 %): share of the most chroma sRGB has at that lightness and hue, from LOWEST_INTENSITY
# (0 %) to HIGHEST_INTENSITY (100 %; all of it would be glaring)
INTENSITY = 'district.colour.intensity'
LOWEST_INTENSITY = 0.3
HIGHEST_INTENSITY = 0.85
DEFAULT_INTENSITY = HIGHEST_INTENSITY
# how colourful the film's colour must be for its hue to show (OKLCH chroma): below GREY_FROM the chosen accent
# stays, above GREY_TO the film's hue shows fully, in between they are blended
GREY_FROM = 0.02
GREY_TO = 0.07
# contrast of the accent against the backgrounds (as district_accent.NEED)
NEED = 3.0
HALO_ALPHA = '59'
INK = 'ffffff'
# the dark panels of the info pages and the OSD in the last film's hue: the tokens of district_ground.derive(), as
# Window(Home).Property(district.film.<token>) (AARRGGBB; <surface|raised>.rgb without the alpha), and district.film.on
# while the accent on show is a film's
PANELS = 'district.film.'
PANELS_ON = PANELS + 'on'
GROUND = '1f1f1f'         # district_ground.DEFAULT
BACKS = ('0e0e0e', '242423', '2f2e2c')   # ground, surface, raised (colors/defaults.xml)

# the focused item's artwork, first one set (the prefix: 'ListItem.' or 'Container(id).ListItem.')
# '1': a page without fanart, on the plain ground: the chosen accent;
# 'menu': a menu or dialog is open, or a page without the film colour: nothing changes, the skin takes DIALOGS
PLAIN = '$VAR[DSPy_Plain]'
# the title the page shows (Includes_District.xml): '1', 'info', 'person', 'player', 'song', 'wait' or '' (a page without
# one), and its fanart, or its cover for 'song'
TITLE_LABELS = ('$VAR[DSPy_TitleOn]', '$VAR[DSPy_TitleArt]')
SOURCE = ('Art(fanart)', 'Art(tvshow.fanart)', 'Art(poster)', 'Art(tvshow.poster)', 'Art(thumb)')
SHOWN_LOGO = '$VAR[DSPy_ShownLogo]'
# which opening of the video info or a person page it is, '' while none is open (DialogVideoInfo.xml)
OPENED = 'Window(Home).Property(district.info.opened)'
ONCE_WAIT = 1.0     # so long an opened page may still get its fanart, or another logo; then its colours stand
MUSIC_SOURCE = ('Art(thumb)', 'Art(album.thumb)', 'Art(fanart)')
MUSIC_TYPES = ('album', 'song', 'artist')
EDGE = 'edge:'     # the cache key's start for the colour of a fanart's left edge (edge_colour)
LOGO = 'logo:'     # the same for a clearlogo (logo_colour)
COVER = 'poster:'  # the cache key's start for the colour of a cover or poster as it is, not blurred (poster_colour)
# a title of these types without a picture to take a colour from shows the chosen accent; anything else without
# artwork (menus, settings, a list still loading) keeps the last film's colour
TITLE_TYPES = MUSIC_TYPES + ('movie', 'tvshow', 'season', 'episode', 'set', 'musicvideo', 'video')
NEUTRAL = '808080'       # a grey: palette() gives exactly the chosen accent for it
PLAYER_POSTER = ('Player.Art(poster)', 'Player.Art(tvshow.poster)')
PLAYER_ART = ('Player.Art(fanart)', 'Player.Art(tvshow.fanart)', 'Player.Art(thumb)')  # without a poster
PLAYER_ART_WAIT = 10.0   # the playing video's artwork may not be there at once: read again for this long
# a focused cover must stand this long before the accent follows it (one recolouring when scrolling stops); a cover
# not in the cache a little longer, so no picture is decoded for a film only passed over
SETTLE = 0.08
DECODE_SETTLE = 0.25
WHITE_BUTTONS = {'accent': 'ffffffff', 'btntext': 'ffffffff'}  # for a white, grey or black logo (Tint.white)
TINT_RETRY = 10.0   # a logo that could not be read is tried again after that
TINT_WAIT = 4.0     # how long a logo's or poster's colour is awaited (Tint)
PLAIN_SETTLE = 0.15  # a list passes through a state without items while it changes
# the accent is eased from one colour to the next in FADE seconds, FRAME seconds per step
FADE = 0.3
FRAME = 0.075

# the settings, read every few seconds in one call: the intensity, the chosen accent, the global background
SETTINGS_LABELS = ('Skin.String(%s)' % INTENSITY, 'Skin.String(district.fix.colour)', 'Skin.String(district.bg.colour)',
                   'Skin.String(district.bg.ground)', 'Skin.String(district.bg.surface)', 'Skin.String(district.bg.raised)',
                   'Skin.String(district.osdbg.colour)', 'Skin.String(district.osdbg.accent)', 'Skin.String(district.osdbg.ground)',
                   'Skin.String(district.osdbg.surface)', 'Skin.String(district.osdbg.raised)')
# read by the host loop with every tick
TICK_LABELS = window_labels(RECHECK)

CACHE_FILE = 'special://profile/addon_data/skin.district/filmcolour.json'
CACHE_VERSION = 7  # raise when a picture gives another colour than before
CACHE_MAX = 8000
CACHE_SAVE_AFTER = 5.0
BROKEN_AFTER = 5

ANALYSE_SIZE = 64
# how a picture is blurred for that (size, radius, how much of its average colour goes over it, its level)
BLUR_SIZE = 120
BLUR_RADIUS = 10
BLUR_LIFT = 0.5
BLUR_LEVEL = 80
BLUR_BOOST = 3.0
VIVID = 3.5  # the blur mixes the colours to greyish ones: their chroma is raised by this much, the hue stays
QUANT_COLOURS = 12
DARK_L = 0.20
LIGHT_L = 0.95
COLOURFUL_C = 0.025
HUE_GROUP = math.radians(32)
CHROMA_BIAS = 0.03
# the left edge of a fanart (edge_colour): how much of its width, and how light and colourful (of the most sRGB allows)
# it must be at least; a black or dark grey one has no colour, a white or grey one (from EDGE_GREY_L) gives a grey ground
EDGE_SHARE = 0.05
EDGE_DARK_L = 0.15
EDGE_COLOURED = 0.2
EDGE_GREY_L = 0.3
# clearlogos: only what is not see-through counts, and so much of it must be coloured (else white, grey or black)
LOGO_SIZE = 160
LOGO_COLOURED = 0.12
LOGO_GREY = 0.05         # chroma below which a logo's colour counts as grey
# a logo with only a tint (chroma from LOGO_TINT) all over (LOGO_TINTED of it) has that colour too, raised to chroma LOGO_LIFT
LOGO_TINT = 0.028
LOGO_TINTED = 0.4
LOGO_LIFT = 0.08
NO_COLOUR = '-'          # in the cache: a logo or an edge without colour
# a logo is dark (logo_dark) when less than LOGO_READ of it has at least this lightness
LOGO_READ_L = 0.36
LOGO_READ = 0.15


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
    """The slider's value (Skin.String(district.colour.intensity)) as LOWEST_INTENSITY-HIGHEST_INTENSITY."""
    try:
        share = max(0.0, min(1.0, int(value) / 100.0))
    except (TypeError, ValueError):
        return DEFAULT_INTENSITY
    return LOWEST_INTENSITY + (HIGHEST_INTENSITY - LOWEST_INTENSITY) * share


def button_text(rgb, white=0.45):
    """The text on a focused glass button ($VAR[DS_GlassText]): the accent mixed with white
    (as district_accent.button_text)."""
    return 'ff' + ''.join('%02x' % int(round(v + (255 - v) * white)) for v in bytes.fromhex(rgb))


def palette(film, fallback=DEFAULT, backs=BACKS, level=DEFAULT_INTENSITY):
    """The accent tokens for the film's colour film (rrggbb), next to the chosen accent fallback (rrggbb), on the
    backgrounds backs (ground, surface, raised), at the colour intensity level (LOWEST_INTENSITY-HIGHEST_INTENSITY)."""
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
    light, chroma, _ = lch(lab(district_ground.TONE))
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


def page_colours(film, colours, level, edge=False):
    """The page's ground (PAGE): as light as that of the panel_colours(), but in the film's own hue and as colourful as the film,
    so that the fanart goes on in it. The greyer the film, the closer to the panel_colours(); but the colour of a
    fanart's edge is taken as it is, a grey one gives a grey ground, the lighter the lighter."""
    import district_ground
    hue = film_hue(film)
    film_light, chroma, own_hue = lch(lab(film))
    weight = 1.0 if edge else _smoothstep(GREY_FROM, GREY_TO, chroma)
    share = min(1.0, chroma / max_chroma(film_light, own_hue))
    share = max(PAGE_PALE * (_smoothstep(0.1, 0.25, share) if edge else 1.0), share)  # a pale film: a pale ground
    share *= PAGE_CHROMA * level / HIGHEST_INTENSITY
    white = _smoothstep(0.45, 0.95, film_light) * (1.0 - _smoothstep(0.04, 0.1, chroma)) if edge else 0.0
    top = lab(PAGE_WHITE)[0]
    out = {}
    for name in PAGE_TOKENS:
        plain = lab(district_ground.scale(colours[name][2:], PAGE_LIGHT))
        light = plain[0]
        light += (top * (0.9 if name == 'ground' else 1.0) - light) * white
        full = from_lch(light, max_chroma(light, hue) * share, hue)
        out[name] = 'ff' + lab_hex(mix_lab(plain, full, weight))
    return out


def osd_colours(film, level):
    """The panels' tokens and those of the OSD's card in the film's hue; a grey one: the default grey."""
    import district_ground
    colours = panel_colours(film, (None, None, level, GROUND))
    colours.update(district_ground.osd_tokens(film_ground(film, GROUND, level)))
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
    return lab_hex(from_lch(*lch((best[3] / best[2], best[4] / best[2], best[5] / best[2]))))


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


def blurred(img):
    """An RGB image as the blurred background shows it, small."""
    from PIL import Image, ImageFilter, ImageStat
    img.thumbnail((BLUR_SIZE, BLUR_SIZE))
    img = img.filter(ImageFilter.GaussianBlur(BLUR_RADIUS))
    average = ImageStat.Stat(img).mean
    img = Image.blend(img, Image.new('RGB', img.size, tuple(int(round(c)) for c in average)), BLUR_LIFT)
    gain = min(BLUR_BOOST, BLUR_LEVEL / max(1.0, sum(average) / 3.0))
    return img.point(lambda value: int(round(value * gain)))


def main_colour(img, blur=True):
    """The main colour of a PIL image as rrggbb, blur: of its blurred background."""
    from PIL import Image
    vivid = 1.0
    if img.mode in ('RGBA', 'LA', 'PA') or (img.mode == 'P' and 'transparency' in img.info):
        img = img.convert('RGBA')
        back = Image.new('RGBA', img.size, (0, 0, 0, 255))
        back.alpha_composite(img)
        img = back.convert('RGB')
    elif not blur:
        img = img.convert('RGB')
    else:
        img, vivid = blurred(img.convert('RGB')), VIVID
    if max(img.size) > ANALYSE_SIZE:
        img.thumbnail((ANALYSE_SIZE, ANALYSE_SIZE), getattr(Image, 'BOX', 4))
    quant = img.quantize(colors=QUANT_COLOURS, method=2)
    pal = quant.getpalette()
    clusters = []
    for count, index in quant.getcolors(256) or ():
        rgb = '%02x%02x%02x' % tuple(pal[index * 3:index * 3 + 3])
        L, a, b = lab(rgb)
        clusters.append((count, (L, a * vivid, b * vivid), rgb))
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


def edge_colour(img):
    """The average colour of a fanart's left edge as rrggbb, there the page's ground goes on; NO_COLOUR for a black or dark
    grey one."""
    from PIL import Image
    img = img.crop((0, 0, max(1, int(round(img.width * EDGE_SHARE))), img.height)).convert('RGBA')
    back = Image.new('RGBA', img.size, (0, 0, 0, 255))
    back.alpha_composite(img)
    img = back.convert('RGB')
    img.thumbnail((ANALYSE_SIZE, ANALYSE_SIZE), getattr(Image, 'BOX', 4))
    colours = img.getcolors(ANALYSE_SIZE * ANALYSE_SIZE)
    total = float(sum(count for count, _ in colours))
    mean = [0.0, 0.0, 0.0]  # in linear light
    for count, rgb in colours:
        for i, c in enumerate(rgb):
            mean[i] += _to_linear(c / 255.0) * count / total
    L, C, h = lch(_lab_linear(*mean))
    share = C / max_chroma(L, h)
    if L < (EDGE_DARK_L if share >= EDGE_COLOURED else EDGE_GREY_L):
        return NO_COLOUR
    return lab_hex(from_lch(L, C, h))


def fanart_colour(img):
    """'<main colour>,<edge's>' (ColourCache.learn)"""
    main = main_colour(img)
    return main and '%s,%s' % (main, edge_colour(img))


def poster_colour(img):
    return main_colour(img, blur=False)


def image_colour(path, find=main_colour):
    try:
        img = open_image(path)
        img.draft('RGB', (BLUR_SIZE, BLUR_SIZE))
        try:
            return find(img)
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

    def colour(self, key):
        """The colour of the picture key."""
        value = self.get(key)
        if value is None and not self.broken:
            value = image_colour(key[len(COVER):], poster_colour) if key.startswith(COVER) \
                else image_colour(key, fanart_colour)
            value = self.learn(key, value)
        return value

    def learn(self, key, value):
        """Keep and return the colour value of the picture key, None: it gave none. fanart_colour()'s: the edge's under EDGE."""
        if value:
            self.failed = 0
            value, _, edge = value.partition(',')
            if edge:
                self.put(EDGE + key, edge)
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
            self.target = {}  # back before it had left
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
    """A colour of its own next to the accent, of the picture rest() is told, as Window(Home).Property(<prefix><token>). The
    accent's film colour stands in without a picture, or for one without a colour; the buttons (buttons, district.tint.btn.*) are
    white for that one. Read in a thread: a poster that is not on
    screen (a landscape card's) may have to be loaded first."""

    def __init__(self, home, cache, prefix, kind, find, none_settle):
        self.cache = cache
        self.kind = kind          # the cache key's start: the same picture may have another colour as the background
        self.find = find          # logo_colour
        self.none_settle = none_settle  # how long there must be no picture before the accent stands in
        self.fader = Fader(home, prefix)
        self.buttons = Fader(home, BUTTONS)
        self.seen, self.since = None, 0.0
        self.rgb = None
        self.white = False        # the picture has no colour
        self.shown = None
        self.reading = ''
        self.found = None         # (picture, colour), from the thread
        self.bad = {}             # pictures that could not be read, and when: tried again after TINT_RETRY

    def read(self, picture):
        colour = None
        try:
            colour = image_colour(picture, self.find)
        finally:
            self.found = picture, colour

    def rest(self, picture, now, coming=False):
        """The picture on show, '' for none; returns True while its colour is still to come. coming: it is being read for the
        accent already."""
        if self.found:
            (done, colour), self.found, self.reading = self.found, None, ''
            if colour:
                self.cache.put(self.kind + done, colour)
            else:
                self.bad[done] = now
        if picture != self.seen:
            self.seen, self.since = picture, now
        rested = now - self.since
        if not picture:
            if rested >= self.none_settle:
                self.rgb, self.white = None, False
            return self.rgb is not None or self.white
        colour = self.cache.get(self.kind + picture)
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
        """film: the accent's film colour."""
        target = self.rgb or film, look, self.white
        if target != self.shown:
            self.shown = target
            colours = interface(*target[:2])
            self.fader.go(colours, instant)
            self.buttons.go(WHITE_BUTTONS if self.white else {name: colours[name] for name in WHITE_BUTTONS}, instant)
        self.fader.step()
        self.buttons.step()

    @property
    def busy(self):
        return self.fader.busy or self.buttons.busy

    def clear(self):
        self.fader.clear()
        self.buttons.clear()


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
    """The film colour in the host loop: labels() before the tick's info label call, update() with its values."""

    def __init__(self, home):
        self.home = home
        self.cache = ColourCache()
        self.fader = Fader(home)
        self.dialogs = Fader(home, DIALOGS)
        self.osds = Fader(home, OSDS)
        self.osd = None  # read_settings: the OSD accent's fallback, backs and level, and whether it is the film's
        self.osd_film = None  # the playing video's or song's colour
        self.osd_panels = Panels(home, OSD_PANELS)
        self.player = xbmc.Player()
        self.panels = Panels(home, PANELS)
        self.page = Fader(home, PAGE, PAGE_FADE)
        # a new logo often comes in two steps (TMDb Helper's crop): no accent in between
        self.logo = Tint(home, self.cache, 'district.tint.logo.', LOGO, logo_colour, 0.6)
        self.level, self.fallback, self.backs, self.ground = self.read_settings()
        self.last = self.saved = clean(skin_string(LAST))
        # the colour of the fanart's left edge, for the page's ground: on show, of the title (seen), of the page; None: the film's
        self.edge = self.seen_edge = self.page_edge = None
        self.ground_on = False  # the page shows its ground: the playing song's; elsewhere it is set without easing
        self.page_rgb, self.from_player = self.last, False  # the last title's of a page; last is the playing video's
        self.changed = 0.0
        self.plain, self.plain_since = False, 0.0  # the chosen accent shows, last is kept
        self.prefix = 'ListItem.'
        self.title = False  # the page's title is a film, show, album ... (TITLE_TYPES)
        # the picture of the page's title (source), since when they stand, their colour, and whether they are done
        # (nothing more read for them)
        self.seen, self.since, self.seen_rgb, self.done = None, time.time(), None, False
        self.fanart = False  # the title's picture is a fanart (source)
        self.info, self.info_at = None, 0.0  # (accent's colour, clearlogo's, edge's, is the logo white) of the last video info, for the person pages
        # the info page's opening (OPENED), since when, its picture (source, fanart, title) and its logo: None until they stand (once)
        self.opened, self.opened_at, self.once_picture, self.once_logo = '', 0.0, None, None
        self.reading, self.found = set(), {}  # pictures read in threads, and the colours of those that are done (read)
        self.played_file, self.played_art, self.player_rgb, self.art_until = '', '', None, 0.0
        home.clearProperty(RECHECK)
        self.show(instant=True)  # the last film's colour at once (after a restart)

    def read_settings(self):
        level, colour, bg, ground, surface, raised, osd_colour, *osd = info_labels(*SETTINGS_LABELS)
        osd_accent, *osd_backs = (clean(c) for c in osd)
        self.osd = osd_accent or DEFAULT, tuple(osd_backs) if all(osd_backs) else BACKS, intensity(level), \
            osd_colour == 'auto'
        backs = BACKS
        if bg:
            stored = tuple(clean(c) for c in (ground, surface, raised))
            if all(stored):
                backs = stored
        return intensity(level), clean(colour) or DEFAULT, backs, clean(bg) or GROUND

    def look(self):
        """The settings the colours are made with: palette()'s fallback, backs and level, and the background colour."""
        return self.fallback, self.backs, self.level, self.ground

    def film(self):
        """The colour the accent shows."""
        return NEUTRAL if self.plain or not self.last else self.last

    def show_tints(self, instant=False):
        self.logo.show(self.film(), self.look(), instant)

    def tints(self, values, still, now):
        """The colour of the clearlogo; values: the last of labels(), without them nothing changes."""
        waiting = False
        if values and not still:
            shown = values[0] if self.once_logo is None else self.once_logo
            logo = LOGO + shown
            waiting = self.logo.rest(shown, now, logo in self.reading and logo not in self.found)
            # no logo: one may still come from TMDb Helper
            if self.opened and self.once_logo is None and not waiting \
                    and now - max(self.opened_at, self.logo.since) >= (ONCE_WAIT if shown else TINT_WAIT):
                self.once_logo = shown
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
            ground = self.edge or self.last
            self.page.go(page_colours(ground, panel_colours(ground, look), look[2], bool(self.edge)), instant or not self.ground_on)
        if self.last and not self.plain:
            self.home.setProperty(PANELS_ON, '1')
        else:
            self.home.clearProperty(PANELS_ON)

    def show_osd(self):
        fallback, backs, level, auto = self.osd
        film, panels = NEUTRAL, {}
        if auto and self.osd_film:
            film, panels = self.osd_film, osd_colours(self.osd_film, level)
            backs = tuple(panels[name][2:] for name in ('ground', 'surface', 'raised'))
        self.osds.go(interface(film, (fallback, backs, level)), instant=True)
        self.osd_panels.show(panels)

    def labels(self, widget, info_open):
        """The info labels this tick needs: the page's title, the focused item's artwork and type."""
        self.prefix = 'Container(%s).ListItem.' % widget if widget.isdigit() and not info_open else 'ListItem.'
        return (PLAIN,) + TITLE_LABELS + tuple(
            self.prefix + part for part in SOURCE + MUSIC_SOURCE + ('DBType',)) + (SHOWN_LOGO, OPENED)

    def settings(self, recheck=False):
        """Read the settings again (every few seconds, and at once on recheck)."""
        if recheck:
            self.home.clearProperty(RECHECK)
        osd, look = self.osd, self.read_settings()
        if osd == self.osd and look == (self.level, self.fallback, self.backs, self.ground):
            return
        self.level, self.fallback, self.backs, self.ground = look
        self.show()

    def source(self, page, values):
        """The picture to take the colour from ('' for a title without one), None without any; on the playing song's page with COVER
        before it. page: DSPy_TitleOn; values: of labels(), without PLAIN and that."""
        fanart, values, dbtype = values[0], values[1:-1], values[-1]
        n = len(SOURCE)
        cover = page == 'song'
        # the page's fanart or cover, else the item's own artwork
        music = cover or dbtype in MUSIC_TYPES
        picture = fanart or next(filter(None, values[n:] if music else values[:n]), '')
        title = dbtype in TITLE_TYPES or page == 'song'
        if not (picture or title):
            return None
        self.title = title
        self.fanart = not cover and bool(picture) and picture in (fanart,) + tuple(values[:2])
        return COVER + picture if cover and picture else picture

    def once(self, page, values, now):
        """source() for an info or person page: the first fanart of this opening, without one after ONCE_WAIT what there is
        then; it stays until the page closes."""
        if self.once_picture is None:
            picture = self.source(page, values)
            if picture is None or not self.fanart and now - self.opened_at < ONCE_WAIT:
                return None
            self.once_picture = picture, self.fanart, self.title
        picture, self.fanart, self.title = self.once_picture
        return picture

    def player_colour(self, now):
        """The playing video's colour (player_rgb): its poster's, else its fanart's, else the default."""
        if self.played_art:
            return
        if now >= self.art_until:
            if not self.player_rgb and not self.cache.broken:
                self.player_rgb = NEUTRAL
            return
        poster = first_label(*PLAYER_POSTER)
        self.played_art = COVER + poster if poster else first_label(*PLAYER_ART)
        if self.played_art:
            self.player_rgb = self.cache.colour(self.played_art)
            if not self.player_rgb and not self.cache.broken:
                self.player_rgb = NEUTRAL

    def read(self, picture):
        """Have the colour of a picture read in a thread: Kodi may take seconds to load it, and the loop must not wait. True
        until it is there (or none could be found)."""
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
            if picture.startswith(COVER):
                colour = image_colour(picture[len(COVER):], poster_colour)
            elif picture.startswith(LOGO):
                colour = image_colour(picture[len(LOGO):], logo_colour)
            else:
                colour = image_colour(picture, fanart_colour)
        finally:
            self.found[picture] = colour

    def update(self, values, now):
        """values: what the loop read for labels(); returns True while something moves (the loop then ticks fast)."""
        values, tints, opened = values[:-2], values[-2:-1], ''.join(values[-1:])
        if opened != self.opened:
            self.opened, self.opened_at, self.once_picture, self.once_logo = opened, now, None, None
        busy = self.accent(values, now)
        still = not values or values[0] == 'menu' or values[1] == 'wait'
        person = not still and values[1] == 'person' and self.info
        if person:
            self.logo.rgb, self.logo.white = self.info[1], self.info[3]
        busy = self.tints(tints, still or person, now) or busy
        if values:
            self.keep_info(values[1], still, now)
        return busy

    def keep_info(self, page, still, now):
        if page == 'info' and not still:
            self.info = (self.seen_rgb, self.logo.rgb, self.seen_edge, self.logo.white) \
                if self.done and self.seen_rgb else None
        elif page not in ('info', 'person', 'wait') and now - self.info_at > INFO_KEPT:
            self.info = None
        if page in ('info', 'person', 'wait'):
            self.info_at = now

    def edge_of(self, picture):
        colour = self.cache.get(EDGE + picture)
        return None if colour == NO_COLOUR else colour

    def accent(self, values, now):
        plain, page, value = '', '', None
        if values:
            plain, page = values[0], values[1]
        once = bool(self.opened) and page in ('info', 'person')
        kept = None
        if page == 'person':
            kept = self.info[0] if self.info and plain != 'menu' else None
            page = '1' if kept or values[2] or self.once_picture else 'wait'  # values[2]: its picture
        still = plain == 'menu' or page == 'wait'  # a dialog over any page, or a title still to come: nothing changes
        if still:
            plain = ''
        elif values and plain != '1':
            value = self.once(page, values[2:], now) if once else self.source(page, values[2:])
            if once and not kept and self.once_picture is None:  # its fanart may still come: the colour stays until then
                still = True
        rgb = edge = None
        current = playing_file(self.player)
        if current:
            if current != self.played_file:
                self.played_file, self.played_art, self.player_rgb = current, '', None
                self.art_until = now + PLAYER_ART_WAIT
            self.player_colour(now)
        else:
            self.played_file, self.played_art, self.player_rgb = '', '', None
        pending = False
        player = bool(self.player_rgb) and page == 'player' and not still  # the video is in front: its colour
        if player:
            rgb, plain, self.seen = self.player_rgb, '', None
        elif kept:
            rgb, edge, plain, self.seen, self.done = kept, self.info[2], '', None, True
        elif plain == '1':
            if not self.plain_since:
                self.plain_since = now
            pending = not self.plain and now - self.plain_since < PLAIN_SETTLE
        else:
            if value != self.seen and not still:
                self.seen, self.since, self.seen_rgb, self.done = value, now, None, value is None
            if self.seen is not None and not self.done:  # under a dialog too: that of the title focused just before it opened
                known = self.cache.get(self.seen) if self.seen else None
                rested = now - self.since
                if rested < (SETTLE if known else DECODE_SETTLE):
                    pending = True
                elif self.seen and not known and not self.cache.broken and self.read(self.seen):
                    pending = rested < TINT_WAIT  # after that it is still taken, but not looked for with every frame
                else:
                    rgb, self.done = known or (self.cache.get(self.seen) if self.seen else None), True
                    if not rgb and self.title and not self.cache.broken:
                        rgb = NEUTRAL
                    self.seen_rgb, self.seen_edge = rgb, self.edge_of(self.seen) if rgb and self.fanart else None
                    edge = self.seen_edge
            elif value is not None:
                rgb, edge = self.seen_rgb, self.seen_edge
        if player:
            self.from_player = True
        elif rgb:
            self.page_rgb, self.page_edge, self.from_player = rgb, edge, False
        elif self.from_player and not still and not pending:  # left the video for a page without a colour: the last page's again
            rgb, edge, self.from_player = self.page_rgb or NEUTRAL, self.page_edge, False
        osd_film = self.player_rgb if current else rgb if page == 'song' and rgb else self.osd_film
        if osd_film != self.osd_film:
            self.osd_film = osd_film
            self.show_osd()
        if plain != '1':
            self.plain_since = 0.0
        was = self.plain
        if plain == '1':
            self.plain = was or not pending
        elif not still and rgb:  # not before the new item's colour is known: no flash of the last film's
            self.plain = False
        if values and not still:
            self.ground_on = page in ('', 'song')
        if rgb and (rgb, edge) != (self.last, self.edge):
            self.last, self.edge, self.changed = rgb, edge, now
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
        return pending or self.fader.busy or self.page.busy or (current and not self.played_art and now < self.art_until)

    def close(self, quitting):
        self.cache.save()
        if quitting:
            self.fader.clear()
            self.dialogs.clear()
            self.osds.clear()
            self.osd_panels.show({})
            self.logo.clear()
            self.home.clearProperty(PANELS_ON)
            self.panels.show({})
            self.page.clear()
