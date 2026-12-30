"""Colours of one's own for each kind of element, from Kodi's colour picker or typed as HEX: for the interface (Skin settings > Colours) and,
apart from it, for the Video OSD, the music OSD and the seek bar (on their pages beside it).

RunScript(special://skin/scripts/district_owncolour.py,<key>[,<osd|mosd|seek>])
RunScript(special://skin/scripts/district_owncolour.py,split)

key: one of KEYS. Stored as Skin.String(<PREFIXES><key>) (rrggbb) with its name (.name, empty for a HEX colour); without it the
colour is Automatic, the default: that of the film, the background or the OSD (district_filmcolour.py). Includes_District.xml has
it first in the variables of its kind. The colour is taken as it is; its opacity is that of the
element or the one chosen for its kind (clearness).
Derived from it: .text, the text on a button with the focus (unless btntext is set) or a highlighted badge, and .on, what stands on a mark or an accent, black or white.
split (Home.xml, once): the OSDs start with the colours of the interface, which were theirs as well before.
"""
import os
import sys

import xbmcgui

SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
from district_accent import button_text, clean, contrast, hls_hex  # noqa: E402
from district_common import PICK_DEFAULT, builtin, loc, pick_colour, skin_string  # noqa: E402
from district_filmcolour import ACCENT_L, cusp, from_lch, lab, lab_hex, lch, max_chroma  # noqa: E402
from district_ground import AUTO_TILE, FAMILIES, HEX_TILE_EMPTY, MUTED  # noqa: E402

KEYS = {'btn': 31639, 'btntext': 31852, 'btnoff': 31640, 'icon': 31876, 'badge': 31819, 'ring': 31641, 'mark': 31642,
        'bar': 31643, 'nav': 31700, 'accent': 31701, 'text': 31028, 'rate': 31886}
CLEAR = ('btn', 'btnoff', 'icon', 'badge', 'ring', 'mark', 'nav')  # those with a transparency of their own
PREFIXES = {'own': 'district.own.', 'osd': 'district.osdown.', 'mosd': 'district.mosdown.', 'seek': 'district.seekown.'}
GROUPS = {'osd': 31146, 'mosd': 31235, 'seek': 31189}
# own: also those the page no longer shows (btntext, icon, badge, bar, accent, text, rate): a colour chosen before still applies until it is reset
# the colours each of them offers: what there is in it (SkinSettings.xml, Includes_District.xml DS_OwnSet_<key>)
OFFERED = {'own': tuple(KEYS), 'osd': tuple(key for key in KEYS if key != 'nav'),
           'mosd': ('btn', 'btntext', 'btnoff', 'icon', 'badge', 'bar', 'accent', 'text'), 'seek': ('icon', 'badge', 'bar', 'text')}
SPLIT = 'district.defaults8'
PARTS = ('', '.name', '.text', '.on')
STRONG = 0.85        # the tiles: share of the most chroma sRGB has for the hue ...
LIGHT = (0.88, 0.08)    # ... and the lightness and chroma of the light ones
DARK, WHITE = '0e0e0e', 'ffffff'
GREYS = [(31783, WHITE), (31334, 'b0b0b0'), (31635, '000000')]


def names(base):
    """The skin settings of a colour; base: its prefix and key."""
    return [base + part for part in PARTS]


def clearness(group, key):
    """The skin settings of its transparency (DialogColorPicker.xml, Dlg_PickClear): apart from the colour, Automatic keeps them."""
    return [PREFIXES[group] + key + part for part in ('.alpha', '.clear')] if key in CLEAR else []


def settings(group):
    """All skin settings of a set of colours (district_reset.py)."""
    return [name for key in OFFERED[group] for name in names(PREFIXES[group] + key) + clearness(group, key)]


def title(group, key):
    return '%s: %s' % (loc(GROUPS[group]), loc(KEYS[key])) if group in GROUPS else loc(KEYS[key])


def split():
    for group in GROUPS:
        for key in OFFERED[group]:
            pairs = [(names(PREFIXES['own'] + key), names(PREFIXES[group] + key)), (clearness('own', key), clearness(group, key))]
            for old, new in pairs:
                if any(skin_string(name) for name in new):  # it has its own already
                    continue
                for source, target in reversed(list(zip(old, new))):  # the colour itself last, as in store
                    if skin_string(source):
                        builtin('Skin.SetString(%s,"%s")' % (target, skin_string(source)))
    builtin('Skin.SetBool(%s)' % SPLIT)


def clear(base):
    for name in names(base):
        if skin_string(name):
            builtin('Skin.Reset(%s)' % name)


def store(base, colour, label=''):
    values = {'.name': label.replace('"', ''), '.text': button_text(colour),
              '.on': 'ff' + (DARK if contrast(colour, DARK) >= contrast(colour, WHITE) else WHITE)}
    for part, value in values.items():
        builtin('Skin.SetString(%s%s,"%s")' % (base, part, value) if value else 'Skin.Reset(%s%s)' % (base, part))
    builtin('Skin.SetString(%s,%s)' % (base, colour))  # last: the skin looks at this one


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


def ask(base, heading):
    value = skin_string(base)
    while True:
        value = xbmcgui.Dialog().input(heading, value.upper())
        if not value:
            return
        colour = clean(value)
        if colour:
            store(base, colour)
            return
        xbmcgui.Dialog().ok(heading, loc(31190))


def tile(name, value, colour=''):
    """An item of the picker and what its preview needs (Includes_Settings.xml, Dlg_PickPreview); without a colour: Automatic."""
    item = xbmcgui.ListItem(name, value, offscreen=True)
    if colour:
        item.setProperties({'rgb': colour, 'text': button_text(colour)})
    return item


def pick(key, group='own'):
    base, heading = PREFIXES[group] + key, title(group, key)
    chosen = skin_string(base + '.clear') if key == 'btn' else ''
    if chosen.isdigit() and int(chosen) < 50:  # from before its slider began at 50 % (Dlg_PickClear50)
        builtin('Skin.SetString(%s.clear,50)' % base)
        builtin('Skin.SetString(%s.alpha,80)' % base)
    if key in CLEAR and skin_string(base + '.alpha') == '00':  # from before 100 % was 01 (Dlg_PickClear): black was drawn white with it
        builtin('Skin.SetString(%s.alpha,01)' % base)
    if not hasattr(xbmcgui.Dialog, 'colorpicker'):
        ask(base, heading)
        return
    colour = clean(skin_string(base))
    choices = tiles()
    known = {rgb: name for name, rgb in choices}
    hex_tile = 'ff' + colour if colour and colour not in known else HEX_TILE_EMPTY
    items = [tile('%s %s' % (loc(31972), loc(31185)), AUTO_TILE), tile(loc(31184), hex_tile, colour)]
    items += [tile(name, 'ff' + rgb, rgb) for name, rgb in choices]
    chosen = pick_colour(base, heading, 'ff' + colour if colour else AUTO_TILE, colorlist=items).lower()
    if not chosen:
        return
    if chosen == PICK_DEFAULT:
        clear(base)
        for name in clearness(group, key):
            if skin_string(name):
                builtin('Skin.Reset(%s)' % name)
    elif chosen == AUTO_TILE:
        clear(base)
    elif chosen == hex_tile:
        ask(base, heading)
    elif chosen[-6:] in known:
        store(base, chosen[-6:], known[chosen[-6:]])


if __name__ == '__main__':
    what, where = (sys.argv[1:] + ['', ''])[:2]
    if what == 'split':
        split()
    elif what in OFFERED.get(where or 'own', ()):
        pick(what, where or 'own')
