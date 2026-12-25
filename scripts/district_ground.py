"""Background colours (Skin settings > Colours): Home's and the global one, each from Kodi's colour picker.

RunScript(special://skin/scripts/district_ground.py,<pick|reset|refresh>,<home|global>)

home:   the page behind Home's artwork (backdrop and its fades). Default black (stores nothing). Stored as
        Skin.String(district.home.bg) (RRGGBB) and district.home.bg.name.
global: every other window. Default blue (DEFAULT, stores nothing: colors/defaults.xml holds what derive() gives for it).
        The colour is the glow of a soft gradient (DS_GroundImage in Includes_Common.xml): a dark ground of it (GROUND), over that
        the glow and a second one of a neighbouring hue (HUE_STEP), each through a mask (media/district/ground_glow*.png).
        The panels, cards and lines are derived from it as well (PANELS, OFFSETS); stored as Skin.String(district.bg.<token>) (AARRGGBB) and district.bg.<surface|raised>.rgb.
        Includes_District.xml picks them up while $EXP[DS_BgPalette] is true (district.bg.colour set, last).
        A fixed accent colour is derived again afterwards: its readability and its dark text follow the ground.
A colour too light for white text is darkened (lightness only) until it reads.
"""
import colorsys
import sys

import xbmc
import xbmcgui
import xbmcvfs

SCRIPTS_DIR = xbmcvfs.translatePath('special://skin/scripts/')
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
import district_accent  # noqa: E402
from district_accent import builtin, clean, hls_hex, loc, luminance  # noqa: E402
from district_filmcolour import from_lch, lab, lab_hex, lch  # noqa: E402

# bump when the derivation changes: Startup.xml then derives a stored global colour again
PALETTE_VERSION = '2'
DISTRICT = '100e0c'
DEFAULT = '091b34'    # the picker's blue
BLACK = '000000'
NEED = 12.0         # contrast of white text on the ground (District's own ground: about 19)
HEX_TILE_EMPTY = '00000000'

MODES = {
    'home': {'colour': 'district.home.bg', 'name': 'district.home.bg.name', 'default': BLACK, 'default_name': 31635},
    'global': {'colour': 'district.bg.colour', 'name': 'district.bg.name', 'default': DEFAULT, 'default_name': 31292},
}
BG_PREFIX = 'district.bg.'
BG_VERSION = 'district.bg.version'
# the chosen colour's share in the page's ground and in what the panels, cards and lines are stepped from
GROUND = 0.35
PANELS = 0.6
HUE_STEP = -15 / 360.0   # the second glow's hue against the first one's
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
TOKENS = tuple(OFFSETS) + tuple(GROUNDS) + ('dimdialog', 'glow', 'glow2')
RGB_TOKENS = ('surface', 'raised')

# picker tiles, Home: neutral greys, then each hue as a dark and a deeper tone; the global colour: tones()
GREYS = [(31334, 0.07), (31334, 0.11), (31334, 0.15)]
FAMILIES = [
    (31278, 0, 0.70), (31279, 345, 0.60), (31281, 24, 0.70), (31282, 44, 0.60), (31284, 80, 0.50),
    (31285, 95, 0.25), (31286, 120, 0.40), (31287, 145, 0.50), (31289, 176, 0.55), (31290, 188, 0.65),
    (31291, 200, 0.70), (31292, 215, 0.70), (31293, 235, 0.55), (31294, 258, 0.60), (31295, 280, 0.55),
    (31296, 300, 0.55), (31297, 330, 0.60), (31298, 350, 0.40), (31299, 25, 0.38), (31333, 38, 0.30),
]
MUTED = (31285, 31298, 31299, 31333)   # sage, dusty rose, brown, sand: they stay less colourful in tones()
SHADES = [(None, 0.12), (31187, 0.07)]


def skin_string(key):
    return xbmc.getInfoLabel('Skin.String(%s)' % key)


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
    return ''.join('%02x' % int(round(int(rgb[i:i + 2], 16) * share)) for i in (0, 2, 4))


def turn(rgb, step):
    h, l, s = colorsys.rgb_to_hls(*(int(rgb[i:i + 2], 16) / 255.0 for i in (0, 2, 4)))
    return hls_hex((h + step) % 1.0, l, s)


def derive(colour):
    ground, panels = scale(colour, GROUND), scale(colour, PANELS)
    tokens = {name: alpha + shift(panels, off) for name, (alpha, off) in OFFSETS.items()}
    tokens.update((name, alpha + ground) for name, alpha in GROUNDS.items())
    tokens['dimdialog'] = 'd9' + scale(ground, DIM)
    tokens['glow'] = 'ff' + colour
    tokens['glow2'] = 'ff' + turn(colour, HUE_STEP)
    return tokens


def current(mode):
    return clean(skin_string(MODES[mode]['colour'])) or MODES[mode]['default']


def rederive_accent():
    """the fixed accent reads against the ground and uses it for its dark text: derive it again (the film colour,
    district_filmcolour.py, too: at once)"""
    xbmcgui.Window(10000).setProperty('district.art.recheck', '1')
    accent = clean(skin_string('district.fix.colour'))
    if not accent:
        return
    district_accent.apply(accent, skin_string('district.fix.name'))


def reset(mode):
    cfg = MODES[mode]
    builtin('Skin.Reset(%s)' % cfg['colour'])
    builtin('Skin.Reset(%s)' % cfg['name'])
    if mode == 'global':
        builtin('Skin.Reset(%s)' % BG_VERSION)
        for name in TOKENS:
            builtin('Skin.Reset(%s%s)' % (BG_PREFIX, name))
        for name in RGB_TOKENS:
            builtin('Skin.Reset(%s%s.rgb)' % (BG_PREFIX, name))
        rederive_accent()


def apply(mode, colour, label=''):
    cfg = MODES[mode]
    colour = dark_enough(colour.lower())
    if colour == cfg['default']:
        reset(mode)
        return
    # the colour key last: the skin uses the stored colours only once it is set
    builtin('Skin.Reset(%s)' % cfg['colour'])
    if mode == 'global':
        tokens = derive(colour)
        for name, value in tokens.items():
            builtin('Skin.SetString(%s%s,%s)' % (BG_PREFIX, name, value))
        for name in RGB_TOKENS:
            builtin('Skin.SetString(%s%s.rgb,%s)' % (BG_PREFIX, name, tokens[name][2:]))
        builtin('Skin.SetString(%s,%s)' % (BG_VERSION, PALETTE_VERSION))
    if label:
        builtin('Skin.SetString(%s,"%s")' % (cfg['name'], label.replace('"', '')))
    else:
        builtin('Skin.Reset(%s)' % cfg['name'])
    builtin('Skin.SetString(%s,%s)' % (cfg['colour'], colour))
    if mode == 'global':
        rederive_accent()


def tones():
    """(name, rrggbb) of a grey and each hue, all as light and, where sRGB has it, as colourful to the eye as DEFAULT (OKLCH)."""
    light, chroma, _ = lch(lab(DEFAULT))
    out = [(loc(31334), lab_hex(from_lch(light, 0.0, 0.0)))]
    for family, hue, sat in FAMILIES:
        turned = lch(lab(hls_hex(hue / 360.0, 0.12, sat)))[2]
        want = chroma * (sat / 0.7 if family in MUTED else 1.0)
        out.append((loc(family), lab_hex(from_lch(light, want, turned))))
    return out


def palette_tiles(mode):
    """(name, rrggbb) in picker order: the default first, then black / District, then the greys and hues."""
    first = MODES[mode]['default']
    tiles = [('%s %s' % (loc(MODES[mode]['default_name']), loc(31185)), first)]
    tiles += [(loc(31635), BLACK), (loc(31637), DISTRICT)]
    for family, light in GREYS if mode == 'home' else ():
        tiles.append((loc(family), hls_hex(0, light, 0)))
    for family, hue, sat in FAMILIES if mode == 'home' else ():
        for shade, light in SHADES:
            tiles.append(((loc(family) + ' ' + loc(shade)) if shade else loc(family), hls_hex(hue / 360.0, light, sat)))
    if mode == 'global':
        tiles += [(name, dark_enough(rgb)) for name, rgb in tones() if name != loc(31292)]
    out, seen = [], set()
    for name, rgb in tiles:
        if rgb not in seen:
            seen.add(rgb)
            out.append((name, rgb))
    return out


def heading(mode):
    return loc(31612 if mode == 'home' else 31615)


def ask(mode):
    value = current(mode)
    while True:
        value = xbmcgui.Dialog().input(heading(mode), value.upper())
        if not value:
            return
        colour = clean(value)
        if colour:
            apply(mode, colour)
            return
        xbmcgui.Dialog().ok(heading(mode), loc(31190))


def pick(mode):
    """Kodi's colour picker with the tiles; the first tile types a HEX colour."""
    dialog = xbmcgui.Dialog()
    if not hasattr(dialog, 'colorpicker'):
        ask(mode)
        return
    colour = current(mode)
    tiles = palette_tiles(mode)
    known = {rgb: name for name, rgb in reversed(tiles)}
    hex_tile = ('ff' + colour) if colour not in known else HEX_TILE_EMPTY
    items = [xbmcgui.ListItem(loc(31184), hex_tile, offscreen=True)]
    items += [xbmcgui.ListItem(name, 'ff' + rgb, offscreen=True) for name, rgb in tiles]
    selected = ('ff' + colour) if colour in known else hex_tile
    chosen = dialog.colorpicker(heading(mode), selected, colorlist=items)
    if not chosen:
        return
    chosen = chosen.lower()
    if chosen == hex_tile.lower():
        ask(mode)
        return
    rgb = chosen[-6:]
    if rgb in known:
        apply(mode, rgb, '' if rgb == MODES[mode]['default'] else known[rgb])


def refresh():
    colour = clean(skin_string(MODES['global']['colour']))
    if not colour or skin_string(BG_VERSION) == PALETTE_VERSION:
        return
    apply('global', colour, skin_string(MODES['global']['name']))


def main(args):
    arg = args[0] if args else 'pick'
    mode = args[1] if len(args) > 1 and args[1] in MODES else 'global'
    if arg == 'pick':
        pick(mode)
    elif arg == 'reset':
        reset(mode)
    elif arg == 'refresh':
        refresh()


if __name__ == '__main__':
    main(sys.argv[1:])
