"""A colour of one's own for each kind of element (Skin settings > Colours), from Kodi's colour picker or typed as HEX.

RunScript(special://skin/scripts/district_owncolour.py,<key>)

key: one of KEYS. Stored as Skin.String(district.own.<key>) (rrggbb) with its name (.name, empty for a HEX colour); without it the
colour is Automatic, the default: that of the film, the background or the OSD (district_filmcolour.py). Includes_District.xml has
it first in the variables of its kind. The colour is taken as it is; its opacity is that of the
element or the one chosen for its kind (clearness).
Derived from it: .text, the text on a button with the focus or a highlighted badge, and .on, what stands on a mark or an accent, black or white.
"""
import os
import sys

import xbmcgui

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
from district_accent import button_text, clean, contrast, hls_hex  # noqa: E402
from district_common import builtin, loc, skin_string  # noqa: E402
from district_filmcolour import ACCENT_L, cusp, from_lch, lab, lab_hex, lch, max_chroma  # noqa: E402
from district_ground import AUTO_TILE, FAMILIES, HEX_TILE_EMPTY, MUTED  # noqa: E402

PREFIX = 'district.own.'
KEYS = {'btn': 31639, 'btnoff': 31640, 'badge': 31819, 'ring': 31641, 'mark': 31642,
        'bar': 31643, 'nav': 31700, 'accent': 31701}
CLEAR = ('btn', 'btnoff', 'badge', 'ring', 'mark', 'nav')  # those with a transparency of their own
PARTS = ('', '.name', '.text', '.on')
STRONG = 0.85        # the tiles: share of the most chroma sRGB has for the hue ...
LIGHT = (0.88, 0.08)    # ... and the lightness and chroma of the light ones
DARK, WHITE = '0e0e0e', 'ffffff'
GREYS = [(31783, WHITE), (31334, 'b0b0b0'), (31635, '000000')]


def names(key):
    """The skin settings of a colour."""
    return [PREFIX + key + part for part in PARTS]


def clearness(key):
    """The skin settings of its transparency (SkinSettings.xml, Dlg_SkinClear): apart from the colour, Automatic keeps them."""
    return [PREFIX + key + part for part in ('.alpha', '.clear')] if key in CLEAR else []


def clear(key):
    for name in names(key):
        if skin_string(name):
            builtin('Skin.Reset(%s)' % name)


def store(key, colour, label=''):
    values = {'.name': label.replace('"', ''), '.text': button_text(colour),
              '.on': 'ff' + (DARK if contrast(colour, DARK) >= contrast(colour, WHITE) else WHITE)}
    for part, value in values.items():
        builtin('Skin.SetString(%s%s%s,"%s")' % (PREFIX, key, part, value) if value else 'Skin.Reset(%s%s%s)' % (PREFIX, key, part))
    builtin('Skin.SetString(%s%s,%s)' % (PREFIX, key, colour))  # last: the skin looks at this one


def tiles():
    """(name, rrggbb): white, grey and black, each hue strong, then light."""
    hues = [(family, lch(lab(hls_hex(hue / 360.0, 0.5, sat)))[2], sat / 0.7 if family in MUTED else 1.0)
            for family, hue, sat in FAMILIES]
    out = [(loc(name), rgb) for name, rgb in GREYS]
    for family, hue, share in hues:
        light = max(ACCENT_L[0], min(ACCENT_L[1], cusp(hue)))
        out.append((loc(family), lab_hex(from_lch(light, STRONG * share * max_chroma(light, hue), hue))))
    for family, hue, share in hues:
        out.append(('%s (%s)' % (loc(family), loc(31782)), lab_hex(from_lch(LIGHT[0], LIGHT[1] * share, hue))))
    seen, unique = set(), []
    for name, rgb in out:
        if rgb not in seen:
            seen.add(rgb)
            unique.append((name, rgb))
    return unique


def ask(key):
    value = skin_string(PREFIX + key)
    while True:
        value = xbmcgui.Dialog().input(loc(KEYS[key]), value.upper())
        if not value:
            return
        colour = clean(value)
        if colour:
            store(key, colour)
            return
        xbmcgui.Dialog().ok(loc(KEYS[key]), loc(31190))


def pick(key):
    dialog = xbmcgui.Dialog()
    if not hasattr(dialog, 'colorpicker'):
        ask(key)
        return
    colour = clean(skin_string(PREFIX + key))
    choices = tiles()
    known = {rgb: name for name, rgb in choices}
    hex_tile = 'ff' + colour if colour and colour not in known else HEX_TILE_EMPTY
    items = [xbmcgui.ListItem('%s %s' % (loc(31972), loc(31185)), AUTO_TILE, offscreen=True),
             xbmcgui.ListItem(loc(31184), hex_tile, offscreen=True)]
    items += [xbmcgui.ListItem(name, 'ff' + rgb, offscreen=True) for name, rgb in choices]
    chosen = dialog.colorpicker(loc(KEYS[key]), 'ff' + colour if colour else AUTO_TILE, colorlist=items).lower()
    if not chosen:
        return
    if chosen == AUTO_TILE:
        clear(key)
    elif chosen == hex_tile:
        ask(key)
    elif chosen[-6:] in known:
        store(key, chosen[-6:], known[chosen[-6:]])


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] in KEYS:
        pick(sys.argv[1])
