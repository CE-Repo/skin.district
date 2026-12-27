"""Background colour (Skin settings > Colours), from Kodi's colour picker: the colour of every window and, with it, the accent.

RunScript(special://skin/scripts/district_ground.py,<pick|reset|refresh>)

Default: the grey of the OSD (DEFAULT, stores nothing: colors/defaults.xml holds what derive() and
accent_of() give for it).
The colour is the glow of a soft gradient (DS_GroundImage in Includes_Common.xml): a dark ground of it (GROUND), over that
the glow and a second one of a neighbouring hue (HUE_STEP), each through a mask (media/district/ground_glow*.png).
The panels, cards and lines are derived from it as well (PANELS, OFFSETS); stored as Skin.String(district.bg.<token>)
(AARRGGBB) and district.bg.<ground|surface|raised>.rgb. Includes_District.xml picks them up while $EXP[DS_BgPalette] is true
(district.bg.colour set, last).
The accent is the same hue, light and soft (accent_of), stored by district_accent.py.
A colour too light for white text is darkened (lightness only) until it reads.
"""
import colorsys
import sys

import xbmcgui
import xbmcvfs

SCRIPTS_DIR = xbmcvfs.translatePath('special://skin/scripts/')
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
import district_accent  # noqa: E402
from district_accent import clean, hls_hex, luminance  # noqa: E402
from district_common import builtin, loc, skin_string  # noqa: E402
from district_filmcolour import from_lch, lab, lab_hex, lch  # noqa: E402

# bump when the derivation changes: Startup.xml then derives a stored global colour again
PALETTE_VERSION = '6'
DISTRICT = '100e0c'
DEFAULT = '1f1f1f'    # the grey of the OSD's card; its page is drawn as that card (DS_GroundImage). Its accent is a light grey
TEAL = '071d1f'       # the default of before: nearly black, a dark petrol that goes with that mint
TONE = '091b34'       # the picker's blue: the other colours are as light and colourful as this one
BLACK = '000000'
NEED = 12.0         # contrast of white text on the ground (District's own ground: about 19)
HEX_TILE_EMPTY = '00000000'

COLOUR = 'district.bg.colour'
NAME = 'district.bg.name'
BG_PREFIX = 'district.bg.'
BG_VERSION = 'district.bg.version'
# the chosen colour's share in the page's ground and in what the panels, cards and lines are stepped from
GROUND = 0.45
PANELS = 0.85
GLOW = 1.25         # the glow is a little lighter than the chosen colour
HUE_STEP = -15 / 360.0   # the second glow's hue against the first one's; TEAL has none, it would turn green
# token: (alpha, RGB offset from the PANELS colour)
OFFSETS = {
    'surface': ('ff', (10, 10, 9)),
    'raised': ('ff', (21, 20, 18)),
    'panel': ('f5', (4, 4, 4)),
    'line': ('ff', (30, 28, 25)),
    'line2': ('ff', (51, 48, 43)),
}
# token: alpha of the ground
GROUNDS = {'ground': 'ff', 'scrimtrack': 'cc', 'shadow': 'a6'}
DIM = 0.63          # behind dialogs: the ground at 63 %
# the OSD in the chosen colour (Includes_OSD_District.xml), as light as in its default grey: token: (alpha, share of the colour).
# the card (under 85 % black), the light of its gradient, the card as one sees it, solid
OSD = {'osdcard': ('f0', 1.0), 'osdglow': ('ff', 1.69), 'osdsolid': ('ff', 1.05)}
TOKENS = tuple(OFFSETS) + tuple(GROUNDS) + ('dimdialog', 'glow', 'glow2') + tuple(OSD)
RGB_TOKENS = ('ground', 'surface', 'raised')
# the accent (OKLCH): soft, so that it goes with the dark ground; that of a grey background, a light grey
ACCENT_L = 0.74
ACCENT_C = 0.11
GREY_L = 0.80

# picker tiles: (name, hue in degrees, HLS saturation), see tones()
FAMILIES = [
    (31278, 0, 0.70), (31279, 345, 0.60), (31281, 24, 0.70), (31282, 44, 0.60), (31284, 80, 0.50),
    (31285, 95, 0.25), (31286, 120, 0.40), (31287, 145, 0.50), (31289, 176, 0.55), (31290, 188, 0.65),
    (31291, 200, 0.70), (31292, 215, 0.70), (31293, 235, 0.55), (31294, 258, 0.60), (31295, 280, 0.55),
    (31296, 300, 0.55), (31297, 330, 0.60), (31298, 350, 0.40), (31299, 25, 0.38), (31333, 38, 0.30),
]
MUTED = (31285, 31298, 31299, 31333)   # sage, dusty rose, brown, sand: they stay less colourful in tones()
# more tiles after those, as they are: greys and browns, then stronger and lighter tones of the hues, as light as NEED allows
# (name, rrggbb); with them the picker is full (DialogColorPicker.xml: 8 rows of 6)
EXTRA = [
    (31644, '2b2b2b'), (31646, '262c33'), (31647, '1a2b3b'), (31651, '302822'), (31652, '33211a'), (31658, '1a0f09'),
    (31661, '47101f'), (31662, '500a10'), (31663, '49200c'), (31664, '3d2a00'), (31665, '2c2e0c'), (31666, '1f3312'),
    (31667, '0b3320'), (31669, '00342b'), (31921, '00333b'), (31922, '003049'), (31923, '0c2350'), (31955, '17206a'),
    (31957, '090b22'), (31958, '2b2947'), (31959, '341a58'), (31967, '2f0f2f'), (31968, '42143f'), (31969, '4a0d33'),
]


def white_contrast(rgb):
    return 1.05 / (luminance(rgb) + 0.05)


def dark_enough(rgb):
    """rgb darkened (HLS lightness, hue and saturation kept) until white text reads on it."""
    h, l, s = colorsys.rgb_to_hls(*(int(rgb[i:i + 2], 16) / 255.0 for i in (0, 2, 4)))
    best = rgb
    while white_contrast(best) < NEED and l > 0.0:
        l = max(0.0, l - 0.01)
        best = hls_hex(h, l, s)
    return best


def shift(rgb, offset):
    return ''.join('%02x' % max(0, min(255, int(rgb[i * 2:i * 2 + 2], 16) + offset[i])) for i in range(3))


def scale(rgb, share):
    return ''.join('%02x' % min(255, int(round(int(rgb[i:i + 2], 16) * share))) for i in (0, 2, 4))


def turn(rgb, step):
    h, l, s = colorsys.rgb_to_hls(*(int(rgb[i:i + 2], 16) / 255.0 for i in (0, 2, 4)))
    return hls_hex((h + step) % 1.0, l, s)


def derive(colour):
    ground, panels = scale(colour, GROUND), scale(colour, PANELS)
    tokens = {name: alpha + shift(panels, off) for name, (alpha, off) in OFFSETS.items()}
    tokens.update((name, alpha + ground) for name, alpha in GROUNDS.items())
    tokens['dimdialog'] = 'd9' + scale(ground, DIM)
    tokens['glow'] = 'ff' + scale(colour, GLOW)
    tokens['glow2'] = 'ff' + scale(colour if colour in (DEFAULT, TEAL) else turn(colour, HUE_STEP), GLOW)
    return tokens


def accent_of(colour):
    """The accent of a background colour: its hue, light and soft; the less colourful the background is
    (against TONE), the closer it is to a light grey. That of DEFAULT is a light grey, that of TEAL the logo's mint."""
    if colour == DEFAULT:
        return district_accent.DEFAULT
    if colour == TEAL:
        return district_accent.MINT
    _, chroma, hue = lch(lab(colour))
    share = min(1.0, chroma / lch(lab(TONE))[1])
    if share < 0.15:  # a grey, black: no hue to speak of
        share = 0.0
    return lab_hex(from_lch(GREY_L + (ACCENT_L - GREY_L) * share, share * ACCENT_C, hue))


def current():
    return clean(skin_string(COLOUR)) or DEFAULT


def reset():
    for key in (COLOUR, NAME, BG_VERSION):
        builtin('Skin.Reset(%s)' % key)
    for name in TOKENS:
        builtin('Skin.Reset(%s%s)' % (BG_PREFIX, name))
    for name in RGB_TOKENS:
        builtin('Skin.Reset(%s%s.rgb)' % (BG_PREFIX, name))
    district_accent.reset()


def apply(colour, label=''):
    colour = dark_enough(colour.lower())
    if colour == DEFAULT:
        reset()
        return
    # the colour key last: the skin uses the stored colours only once it is set
    builtin('Skin.Reset(%s)' % COLOUR)
    tokens = derive(colour)
    tokens.update((name, alpha + scale(colour, share)) for name, (alpha, share) in OSD.items())
    for name, value in tokens.items():
        builtin('Skin.SetString(%s%s,%s)' % (BG_PREFIX, name, value))
    for name in RGB_TOKENS:
        builtin('Skin.SetString(%s%s.rgb,%s)' % (BG_PREFIX, name, tokens[name][2:]))
    builtin('Skin.SetString(%s,%s)' % (BG_VERSION, PALETTE_VERSION))
    if label:
        builtin('Skin.SetString(%s,"%s")' % (NAME, label.replace('"', '')))
    else:
        builtin('Skin.Reset(%s)' % NAME)
    builtin('Skin.SetString(%s,%s)' % (COLOUR, colour))
    district_accent.apply(accent_of(colour))  # after the ground: it must read on it


def tones():
    """(name, rrggbb) of a grey and each hue, all as light and, where sRGB has it, as colourful to the eye as TONE (OKLCH)."""
    light, chroma, _ = lch(lab(TONE))
    out = [(loc(31334), lab_hex(from_lch(light, 0.0, 0.0)))]
    for family, hue, sat in FAMILIES:
        turned = lch(lab(hls_hex(hue / 360.0, 0.12, sat)))[2]
        want = chroma * (sat / 0.7 if family in MUTED else 1.0)
        out.append((loc(family), lab_hex(from_lch(light, want, turned))))
    return out


def palette_tiles():
    """(name, rrggbb) in picker order: the default grey first, then black / District, then the hues, then EXTRA."""
    tiles = [('%s %s' % (loc(31334), loc(31185)), DEFAULT), (loc(31635), BLACK), (loc(31637), DISTRICT),
             (loc(31289), TEAL)]
    tiles += [(name, TONE if name == loc(31292) else dark_enough(rgb)) for name, rgb in tones()
              if name not in (loc(31289), loc(31334))]
    tiles += [(loc(name), dark_enough(rgb)) for name, rgb in EXTRA]
    out, seen = [], set()
    for name, rgb in tiles:
        if rgb not in seen:
            seen.add(rgb)
            out.append((name, rgb))
    return out


def ask():
    value = current()
    while True:
        value = xbmcgui.Dialog().input(loc(31615), value.upper())
        if not value:
            return
        colour = clean(value)
        if colour:
            apply(colour)
            return
        xbmcgui.Dialog().ok(loc(31615), loc(31190))


def pick():
    """Kodi's colour picker with the tiles; the first tile types a HEX colour."""
    dialog = xbmcgui.Dialog()
    if not hasattr(dialog, 'colorpicker'):
        ask()
        return
    colour = current()
    tiles = palette_tiles()
    known = {rgb: name for name, rgb in reversed(tiles)}
    hex_tile = ('ff' + colour) if colour not in known else HEX_TILE_EMPTY
    items = [xbmcgui.ListItem(loc(31184), hex_tile, offscreen=True)]
    items += [xbmcgui.ListItem(name, 'ff' + rgb, offscreen=True) for name, rgb in tiles]
    selected = ('ff' + colour) if colour in known else hex_tile
    chosen = dialog.colorpicker(loc(31615), selected, colorlist=items)
    if not chosen:
        return
    chosen = chosen.lower()
    if chosen == hex_tile.lower():
        ask()
        return
    rgb = chosen[-6:]
    if rgb in known:
        apply(rgb, '' if rgb == DEFAULT else known[rgb])


def refresh():
    """At start-up: the settings of before go (an accent colour of its own), a stored colour is derived again after an update."""
    for key in ('district.fix.name', 'district.fix.version'):
        if skin_string(key):
            builtin('Skin.Reset(%s)' % key)
    colour = clean(skin_string(COLOUR))
    if not colour:
        district_accent.reset()
    elif skin_string(BG_VERSION) != PALETTE_VERSION:
        apply(colour, skin_string(NAME))


def main(args):
    {'pick': pick, 'reset': reset, 'refresh': refresh}.get(args[0] if args else 'pick', pick)()


if __name__ == '__main__':
    main(sys.argv[1:])
