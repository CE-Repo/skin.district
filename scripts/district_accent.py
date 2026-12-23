"""Accent colour (Skin settings > Colours > Accent colour): turquoise or one colour of your choice.

With Interface colour: Fixed colour it is the accent always; with Film colour it is only the default, shown until a
cover gives a colour (and for colourless covers; district_filmcolour.py blends it in there).

RunScript(special://skin/scripts/district_accent.py,<pick|input|reset|refresh|RRGGBB>)

The script runs only when a colour is chosen (and once at start-up after PALETTE_VERSION changed). District keeps its
black, white and grey palette whatever the colour: only the accent tokens are stored, as
Skin.String(district.fix.d.<accent|accenttext|onaccent|halo>) and district.fix.d.accent.rgb (for the see-through
focus ring). The accent is the chosen colour, lightened only where it would be hard to read on the page;
onaccent is black or white, whichever reads better on it. Includes_District.xml picks them up while
$EXP[DS_FixPalette] is true. Turquoise (the skin's own colour) stores nothing.
"""
import colorsys
import re
import sys

import xbmc
import xbmcgui

DEFAULT = '2fe0c0'
# bump when the derivation changes: Startup.xml then derives a stored colour again
PALETTE_VERSION = '7'
COLOUR = 'district.fix.colour'
NAME = 'district.fix.name'
VERSION = 'district.fix.version'
PREFIX = 'district.fix.d.'
TOKENS = ('accent', 'accenttext', 'btntext', 'onaccent', 'halo')
BACKS = ('100e0c', '1a1815', '25221e')   # ground, surface, raised (colors/defaults.xml); see backs()
INK = 'ffffff'
NEED = 3.0          # contrast of the accent against those backgrounds
HALO_ALPHA = '59'

# picker tiles: (name, hue in degrees, HLS saturation); each in SHADES lightnesses
FAMILIES = [
    (31278, 0, 0.85),     # red
    (31279, 345, 0.75),   # crimson
    (31280, 10, 0.88),    # coral
    (31281, 24, 0.92),    # orange
    (31282, 44, 0.80),    # gold
    (31283, 54, 0.92),    # yellow
    (31284, 80, 0.65),    # lime
    (31285, 95, 0.25),    # sage
    (31286, 120, 0.45),   # green
    (31287, 145, 0.62),   # emerald
    (31288, 160, 0.55),   # mint
    (31289, 176, 0.60),   # teal
    (31290, 188, 0.80),   # cyan
    (31291, 200, 0.85),   # sky blue
    (31292, 215, 0.80),   # blue
    (31293, 235, 0.55),   # indigo
    (31294, 258, 0.70),   # violet
    (31295, 280, 0.60),   # purple
    (31296, 300, 0.70),   # magenta
    (31297, 330, 0.80),   # pink
    (31298, 350, 0.42),   # rose
    (31299, 25, 0.38),    # brown
    (31333, 38, 0.30),    # sand
    (31334, 30, 0.06),    # grey
]
SHADES = [(31188, 0.86), (31186, 0.75), (None, 0.64), (31189, 0.53), (31187, 0.42)]
HEX_TILE_EMPTY = '00000000'


def loc(num):
    return xbmc.getLocalizedString(num)


def builtin(cmd):
    xbmc.executebuiltin(cmd, True)


def _linear(c):
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def luminance(rgb):
    r, g, b = (int(rgb[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _linear(r) + 0.7152 * _linear(g) + 0.0722 * _linear(b)


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def hls_hex(h, l, s):
    return '%02x%02x%02x' % tuple(int(round(c * 255)) for c in colorsys.hls_to_rgb(h, l, s))


def backs():
    """ground, surface, raised: the global background colour's (district_ground.py) while one is set"""
    if not xbmc.getInfoLabel('Skin.String(district.bg.colour)'):
        return BACKS
    stored = tuple(xbmc.getInfoLabel('Skin.String(district.bg.%s)' % name)[-6:].lower()
                   for name in ('ground', 'surface', 'raised'))
    return stored if all(re.match(r'^[0-9a-f]{6}$', c) for c in stored) else BACKS


def readable(rgb, grounds=BACKS):
    """rgb lightened (HLS lightness, hue and saturation kept) until it reads on every background."""
    h, l, s = colorsys.rgb_to_hls(*(int(rgb[i:i + 2], 16) / 255.0 for i in (0, 2, 4)))
    best = rgb
    while not all(contrast(best, bg) >= NEED for bg in grounds) and l < 1.0:
        l = min(1.0, l + 0.01)
        best = hls_hex(h, l, s)
    return best


def button_text(rgb, white=0.45):
    """The text on a focused glass button ($VAR[DS_BtnText]): the accent mixed with white (as district_filmcolour.button_text)."""
    return 'ff' + ''.join('%02x' % int(round(v + (255 - v) * white)) for v in bytes.fromhex(rgb))


def palette(accent):
    grounds = backs()
    rgb = readable(accent, grounds)
    dark = grounds[0]
    on = dark if contrast(rgb, dark) >= contrast(rgb, INK) else INK
    return {'accent': 'ff' + rgb, 'accenttext': 'ff' + rgb, 'btntext': button_text(rgb), 'onaccent': 'ff' + on,
            'halo': HALO_ALPHA + rgb}


def recheck():
    """the film colour (district_filmcolour.py in the host loop) takes the new default at once"""
    xbmcgui.Window(10000).setProperty('district.art.recheck', '1')


def reset():
    for key in (COLOUR, NAME, VERSION):
        builtin('Skin.Reset(%s)' % key)
    for name in TOKENS:
        builtin('Skin.Reset(%s%s)' % (PREFIX, name))
    builtin('Skin.Reset(%saccent.rgb)' % PREFIX)
    recheck()


def apply(accent, label=''):
    accent = accent.lower()
    if accent == DEFAULT:
        reset()
        return
    # the colour key last: the skin uses the palette only once it is set (DS_FixPalette)
    builtin('Skin.Reset(%s)' % COLOUR)
    colours = palette(accent)
    for name, value in colours.items():
        builtin('Skin.SetString(%s%s,%s)' % (PREFIX, name, value))
    builtin('Skin.SetString(%saccent.rgb,%s)' % (PREFIX, colours['accent'][2:]))
    builtin('Skin.SetString(%s,%s)' % (VERSION, PALETTE_VERSION))
    if label:
        builtin('Skin.SetString(%s,"%s")' % (NAME, label.replace('"', '')))
    else:
        builtin('Skin.Reset(%s)' % NAME)
    builtin('Skin.SetString(%s,%s)' % (COLOUR, accent))
    recheck()


def clean(text):
    text = (text or '').strip().lstrip('#').strip()
    if text.lower().startswith('0x'):
        text = text[2:]
    return text.lower() if re.match(r'^[0-9a-fA-F]{6}$', text) else None


def current():
    return clean(xbmc.getInfoLabel('Skin.String(%s)' % COLOUR)) or DEFAULT


def palette_tiles():
    """(name, rrggbb) in picker order: turquoise first, then each family pastel to dark."""
    tiles = [('%s %s' % (loc(31335), loc(31185)), DEFAULT)]
    seen = {DEFAULT}
    for family, hue, sat in FAMILIES:
        name = loc(family)
        for shade, light in SHADES:
            rgb = hls_hex(hue / 360.0, light, sat)
            if rgb in seen:
                continue
            seen.add(rgb)
            tiles.append(((name + ' ' + loc(shade)).strip() if shade else name, rgb))
    return tiles


def ask():
    heading = loc(31177)
    value = current()
    while True:
        value = xbmcgui.Dialog().input(heading, value.upper())
        if not value:
            return
        accent = clean(value)
        if accent:
            apply(accent)
            return
        xbmcgui.Dialog().ok(heading, loc(31190))


def pick():
    """Kodi's colour picker with the tiles; the first tile types a HEX colour."""
    dialog = xbmcgui.Dialog()
    if not hasattr(dialog, 'colorpicker'):
        ask()
        return
    colour = current()
    tiles = palette_tiles()
    known = {rgb: name for name, rgb in tiles}
    hex_tile = ('ff' + colour) if colour not in known else HEX_TILE_EMPTY
    items = [xbmcgui.ListItem(loc(31184), hex_tile, offscreen=True)]
    items += [xbmcgui.ListItem(name, 'ff' + rgb, offscreen=True) for name, rgb in tiles]
    selected = ('ff' + colour) if colour in known else hex_tile
    chosen = dialog.colorpicker(loc(31177), selected, colorlist=items)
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
    accent = clean(xbmc.getInfoLabel('Skin.String(%s)' % COLOUR))
    if not accent or xbmc.getInfoLabel('Skin.String(%s)' % VERSION) == PALETTE_VERSION:
        return
    apply(accent, xbmc.getInfoLabel('Skin.String(%s)' % NAME))


def main(args):
    arg = args[0] if args else 'pick'
    if arg == 'pick':
        pick()
    elif arg == 'input':
        ask()
    elif arg == 'reset':
        reset()
    elif arg == 'refresh':
        refresh()
    else:
        accent = clean(arg)
        if accent:
            apply(accent)


if __name__ == '__main__':
    main(sys.argv[1:])
