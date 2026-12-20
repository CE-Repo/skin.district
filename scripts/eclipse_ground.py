"""Background colours (Skin settings > Colours): Home's and the global one, each from Kodi's colour picker.

RunScript(special://skin/scripts/eclipse_ground.py,<pick|reset|refresh>,<home|global>)

home:   the page behind Home's artwork (backdrop and its fades). Default black (stores nothing). Stored as
        Skin.String(eclipse.home.bg) (RRGGBB) and eclipse.home.bg.name.
global: every other window. Default Eclipse's #100E0C (stores nothing). The panels, cards, lines and chips are
        derived from it with the same steps the default palette has (colors/defaults.xml), so a tinted ground gets
        tinted surfaces; stored as Skin.String(eclipse.bg.<token>) (AARRGGBB) and eclipse.bg.<surface|raised>.rgb.
        Includes_Moonrise.xml picks them up while $EXP[MR_BgPalette] is true (eclipse.bg.colour set, last).
        A fixed accent colour is derived again afterwards: its readability and its dark text follow the ground.
A colour too light for white text is darkened (lightness only) until it reads.
"""
import colorsys
import re
import sys

import xbmc
import xbmcgui
import xbmcvfs

SCRIPTS_DIR = xbmcvfs.translatePath('special://skin/scripts/')
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)

# bump when the derivation changes: Startup.xml then derives a stored global colour again
PALETTE_VERSION = '1'
ECLIPSE = '100e0c'
BLACK = '000000'
NEED = 12.0         # contrast of white text on the ground (Eclipse's own ground: about 19)
HEX_TILE_EMPTY = '00000000'

MODES = {
    'home': {'colour': 'eclipse.home.bg', 'name': 'eclipse.home.bg.name', 'default': BLACK, 'default_name': 31635},
    'global': {'colour': 'eclipse.bg.colour', 'name': 'eclipse.bg.name', 'default': ECLIPSE, 'default_name': 31637},
}
BG_PREFIX = 'eclipse.bg.'
BG_VERSION = 'eclipse.bg.version'
# token: (alpha, RGB offset from the ground) - the steps of colors/defaults.xml from e_ground ff100e0c
OFFSETS = {
    'ground': ('ff', (0, 0, 0)),
    'surface': ('ff', (10, 10, 9)),       # 1a1815
    'raised': ('ff', (21, 20, 18)),       # 25221e
    'panel': ('f5', (4, 4, 4)),           # 141210
    'line': ('ff', (30, 28, 25)),         # 2e2a25
    'line2': ('ff', (51, 48, 43)),        # 433e37
    'chip': ('8c', (0, 0, 0)),
    'chipsolid': ('e6', (0, 0, 0)),
    'scrimtrack': ('cc', (0, 0, 0)),
    'shadow': ('a6', (0, 0, 0)),
}
DIM = 0.63          # e_dimdialog d90a0908: the ground at 63 %
RGB_TOKENS = ('surface', 'raised')

# picker tiles: neutral greys, then each hue as a dark and a deeper tone
GREYS = [(31334, 0.07), (31334, 0.11), (31334, 0.15)]
FAMILIES = [
    (31278, 0, 0.70), (31279, 345, 0.60), (31281, 24, 0.70), (31282, 44, 0.60), (31284, 80, 0.50),
    (31285, 95, 0.25), (31286, 120, 0.40), (31287, 145, 0.50), (31289, 176, 0.55), (31290, 188, 0.65),
    (31291, 200, 0.70), (31292, 215, 0.70), (31293, 235, 0.55), (31294, 258, 0.60), (31295, 280, 0.55),
    (31296, 300, 0.55), (31297, 330, 0.60), (31298, 350, 0.40), (31299, 25, 0.38), (31333, 38, 0.30),
]
SHADES = [(None, 0.12), (31187, 0.07)]


def loc(num):
    return xbmc.getLocalizedString(num)


def builtin(cmd):
    xbmc.executebuiltin(cmd, True)


def skin_string(key):
    return xbmc.getInfoLabel('Skin.String(%s)' % key)


def _linear(c):
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb):
    r, g, b = (int(rgb[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def white_contrast(rgb):
    return 1.05 / (luminance(rgb) + 0.05)


def hls_hex(h, l, s):
    return '%02x%02x%02x' % tuple(int(round(c * 255)) for c in colorsys.hls_to_rgb(h, l, s))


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


def derive(ground):
    tokens = dict((name, alpha + shift(ground, off)) for name, (alpha, off) in OFFSETS.items())
    tokens['dimdialog'] = 'd9' + ''.join('%02x' % int(round(int(ground[i:i + 2], 16) * DIM)) for i in (0, 2, 4))
    return tokens


def clean(text):
    text = (text or '').strip().lstrip('#').strip()
    if text.lower().startswith('0x'):
        text = text[2:]
    return text.lower() if re.match(r'^[0-9a-fA-F]{6}$', text) else None


def current(mode):
    return clean(skin_string(MODES[mode]['colour'])) or MODES[mode]['default']


def rederive_accent():
    """the fixed accent reads against the ground and uses it for its dark text: derive it again (the film colour,
    eclipse_filmcolour.py, too: at once)"""
    xbmcgui.Window(10000).setProperty('moonrise.art.recheck', '1')
    accent = clean(skin_string('moonrise.fix.colour'))
    if not accent:
        return
    import moonrise_accent
    moonrise_accent.apply(accent, skin_string('moonrise.fix.name'))


def reset(mode):
    cfg = MODES[mode]
    builtin('Skin.Reset(%s)' % cfg['colour'])
    builtin('Skin.Reset(%s)' % cfg['name'])
    if mode == 'global':
        builtin('Skin.Reset(%s)' % BG_VERSION)
        for name in list(OFFSETS) + ['dimdialog']:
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


def palette_tiles(mode):
    """(name, rrggbb) in picker order: the default first, then black / Eclipse, greys, each hue dark and deeper."""
    first = MODES[mode]['default']
    tiles = [('%s %s' % (loc(MODES[mode]['default_name']), loc(31185)), first)]
    tiles += [(loc(31635), BLACK), (loc(31637), ECLIPSE)]
    for family, light in GREYS:
        tiles.append((loc(family), hls_hex(0, light, 0)))
    for family, hue, sat in FAMILIES:
        for shade, light in SHADES:
            tiles.append(((loc(family) + ' ' + loc(shade)) if shade else loc(family), hls_hex(hue / 360.0, light, sat)))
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
    known = dict((rgb, name) for name, rgb in reversed(tiles))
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
