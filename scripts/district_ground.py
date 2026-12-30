"""Background colour (Skin settings > Colours), from Kodi's colour picker: the colour of every window and, with it, the accent.

RunScript(special://skin/scripts/district_ground.py,<pick|reset|refresh>[,<osd|mosd|seek>])

Default: DISTRICT, stored like every colour (Home.xml: refresh). The grey of the OSD (GREY) stores no colour, only the
version, which tells it from "nothing chosen yet": colors/defaults.xml holds what derive() and accent_of() give for it.
The colour is the glow of a soft gradient (DS_GroundImage in Includes_Common.xml): a dark ground of it (GROUND), over that
the glow and a second one of a neighbouring hue (HUE_STEP), each through a mask (media/district/ground_glow*.png).
The panels, cards and lines are derived from it as well (PANELS, OFFSETS); stored as Skin.String(district.bg.<token>)
(AARRGGBB) and district.bg.<ground|surface|raised>.rgb. Includes_District.xml picks them up while $EXP[DS_BgPalette] is true
(district.bg.colour set, last).
The accent is the same hue, light and soft (accent_of), stored by district_accent.py.
With osd, mosd, seek: the background of the Video OSD, the music OSD and the seek bar (beside Interface, on pages of their own), a setting of its own each with the same tiles
(Skin.String(district.<osdbg|mosdbg|seekbg>.<token>), $EXP[DS_OsdNow]).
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
from district_common import PICK_DEFAULT, batch, builtin, loc, pick_colour, skin_string  # noqa: E402
from district_filmcolour import from_lch, lab, lab_hex, lch  # noqa: E402

# bump when the derivation changes: Startup.xml then derives a stored global colour again
PALETTE_VERSION = '12'
WARM = '100e0c'       # a warm black
GREY = '1f1f1f'       # the grey of the OSD's card; its page is drawn as that card (DS_GroundImage). Its accent is a light grey
PETROL = '071d1f'     # nearly black, a dark petrol
DISTRICT = '091b34'   # the default: a dark blue that goes with the logo's
TONE = DISTRICT       # the other colours of the picker are as light and colourful as this one
BLACK = '000000'
NEED = 12.0         # contrast of white text on the ground (District's own ground: about 19)
HEX_TILE_EMPTY = '00000000'
AUTO = 'auto'               # the OSD's colour: that of the playing video's clearlogo (district_filmcolour.py)
AUTO_TILE = '01000000'      # its tile, drawn as a word (DialogColorPicker.xml)

BG_PREFIX = 'district.bg.'
# the colours of the OSDs, chosen in the same way; their default is BLACK, always stored (Home.xml: refresh)
OSD_PREFIX = 'district.osdbg.'
MOSD_PREFIX = 'district.mosdbg.'
SEEK_PREFIX = 'district.seekbg.'
TARGETS = {'osd': OSD_PREFIX, 'mosd': MOSD_PREFIX, 'seek': SEEK_PREFIX}
AUTOMATIC = (OSD_PREFIX, SEEK_PREFIX)   # these can be AUTO: music has no clearlogo
TITLES = {BG_PREFIX: 31615, OSD_PREFIX: 31970, MOSD_PREFIX: 31420, SEEK_PREFIX: 31421}
# the chosen colour's share in the page's ground and in what the panels, cards and lines are stepped from
GROUND = 0.45
PANELS = 0.85
GLOW = 1.25         # the glow is a little lighter than the chosen colour
HUE_STEP = -15 / 360.0   # the second glow's hue against the first one's; PETROL has none, it would turn green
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
# the OSD in the chosen colour (Includes_OSD_District.xml, DSOSD_CardBlur), see osd_tokens(): the card (under 85 % black),
# the light of its gradient, the card as one sees it, solid
OSD = ('osdcard', 'osdglow', 'osdsolid')
OSD_GREY = 1.69     # the share of the gradient's light in GREY: as the default page, which is drawn like the card
OSD_CARD = 0.14     # the card's own share, under the black
OSD_COVER = 0.465    # how much the gradient (osd_gradient.png) covers on average, and in the corners
OSD_CORNER = 0.58
OSD_DARK = 0x10     # a colour with no part above this: buttons and badges of the OSD get a stronger glass (DS_OsdDark)
# the shares of the ground, the glow and the second glow in the page (ground_glow*.png), on average
PAGE_SHARES = (0.381, 0.345, 0.274)
TOKENS = tuple(OFFSETS) + tuple(GROUNDS) + ('dimdialog', 'glow', 'glow2')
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
    tokens['glow2'] = 'ff' + scale(colour if colour in (GREY, PETROL) else turn(colour, HUE_STEP), GLOW)
    return tokens


def accent_of(colour):
    """The accent of a background colour: its hue, light and soft; the less colourful the background is
    (against TONE), the closer it is to a light grey. That of GREY is a light grey, that of PETROL a mint."""
    if colour == GREY:
        return district_accent.DEFAULT
    if colour == PETROL:
        return district_accent.MINT
    _, chroma, hue = lch(lab(colour))
    share = min(1.0, chroma / lch(lab(TONE))[1])
    if share < 0.15:  # a grey, black: no hue to speak of
        share = 0.0
    return lab_hex(from_lch(GREY_L + (ACCENT_L - GREY_L) * share, share * ACCENT_C, hue))


def current(prefix=BG_PREFIX):
    return clean(skin_string(prefix + 'colour')) or (GREY if prefix == BG_PREFIX else BLACK)


def clear(prefix):
    for name in ('colour', 'name', 'version', 'accent', 'dark') + TOKENS + OSD:
        builtin('Skin.Reset(%s%s)' % (prefix, name))
    for name in RGB_TOKENS:
        builtin('Skin.Reset(%s%s.rgb)' % (prefix, name))


def reset(prefix=BG_PREFIX):
    if prefix == BG_PREFIX:
        apply(DISTRICT, loc(31637), prefix)
    else:
        apply(BLACK, loc(31635), prefix)


@batch()
def automatic(prefix):
    """The colour of the playing video's clearlogo, made by the host; stored is black, for what has none."""
    clear(prefix)
    store(BLACK, prefix)
    builtin('Skin.SetString(%sversion,%s)' % (prefix, PALETTE_VERSION))
    builtin('Skin.SetString(%scolour,%s)' % (prefix, AUTO))
    district_accent.recheck()


def osd_glow(colour):
    """The share of the colour in the OSD's light with which the OSD is as light to the eye as the page in that colour."""
    if colour == GREY:
        return OSD_GREY
    tokens = derive(colour)
    parts = [tokens[name][2:] for name in ('ground', 'glow', 'glow2')]
    page = ''.join('%02x' % int(round(sum(int(part[i:i + 2], 16) * share for part, share in zip(parts, PAGE_SHARES))))
                   for i in (0, 2, 4))
    want = lab(page)[0]
    share = OSD_GREY
    while share < 2.4 and lab(scale(colour, OSD_CARD * (1 - OSD_COVER) + share * OSD_COVER))[0] < want:
        share += 0.02
    return share


def osd_tokens(colour):
    glow = osd_glow(colour)
    return {'osdcard': 'f0' + colour, 'osdglow': 'ff' + scale(colour, glow),
            'osdsolid': 'ff' + scale(colour, OSD_CARD * (1 - OSD_CORNER) + glow * OSD_CORNER)}


def is_dark(colour):
    return max(int(colour[i:i + 2], 16) for i in (0, 2, 4)) <= OSD_DARK


def store(colour, prefix):
    """The tokens derived from the colour."""
    tokens = derive(colour)
    if prefix != BG_PREFIX:
        tokens.update(osd_tokens(colour))
        tokens['accent'] = accent_of(colour)  # district_filmcolour.py makes the OSD's accent tokens of it
        if is_dark(colour):
            tokens['dark'] = '1'
        else:
            builtin('Skin.Reset(%sdark)' % prefix)
    for name, value in tokens.items():
        builtin('Skin.SetString(%s%s,%s)' % (prefix, name, value))
    for name in RGB_TOKENS:
        builtin('Skin.SetString(%s%s.rgb,%s)' % (prefix, name, tokens[name][2:]))


@batch()
def apply(colour, label='', prefix=BG_PREFIX):
    colour = dark_enough(colour.lower())
    if colour == GREY and prefix == BG_PREFIX:  # the skin's own colours; the version: it was chosen (refresh)
        clear(prefix)
        builtin('Skin.SetString(%sversion,%s)' % (prefix, PALETTE_VERSION))
        district_accent.reset()
        return
    # the colour key last: the skin uses the stored colours only once it is set
    if colour == GREY:  # the OSD in the grey the skin's own colours are made for: no tokens
        clear(prefix)
    else:
        builtin('Skin.Reset(%scolour)' % prefix)
        store(colour, prefix)
    builtin('Skin.SetString(%sversion,%s)' % (prefix, PALETTE_VERSION))
    if label:
        builtin('Skin.SetString(%sname,"%s")' % (prefix, label.replace('"', '')))
    else:
        builtin('Skin.Reset(%sname)' % prefix)
    builtin('Skin.SetString(%scolour,%s)' % (prefix, colour))
    if prefix == BG_PREFIX:
        district_accent.apply(accent_of(colour))  # after the ground: it must read on it
    else:
        district_accent.recheck()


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
    """(name, rrggbb) in picker order: the default first, then black / warm black / grey, then the hues (the blue is the default), then EXTRA."""
    tiles = [(loc(31637), DISTRICT), (loc(31635), BLACK), (loc(31657), WARM), (loc(31334), GREY)]
    tiles += [(name, PETROL if name == loc(31289) else dark_enough(rgb)) for name, rgb in tones()
              if name not in (loc(31292), loc(31334))]
    tiles += [(loc(name), dark_enough(rgb)) for name, rgb in EXTRA]
    out, seen = [], set()
    for name, rgb in tiles:
        if rgb not in seen:
            seen.add(rgb)
            out.append((name, rgb))
    return out


def ask(prefix=BG_PREFIX):
    value = current(prefix)
    while True:
        value = xbmcgui.Dialog().input(loc(TITLES[prefix]), value.upper())
        if not value:
            return
        colour = clean(value)
        if colour:
            apply(colour, prefix=prefix)
            return
        xbmcgui.Dialog().ok(loc(TITLES[prefix]), loc(31190))


def tile(name, value, colour, prefix):
    """An item of the picker and what its preview needs (Includes_Settings.xml, Dlg_PickPreview)."""
    item = xbmcgui.ListItem(name, value, offscreen=True)
    if prefix == BG_PREFIX:
        tokens = derive(colour)
        shown = {token: tokens[token] for token in ('ground', 'glow', 'glow2')}
    else:
        shown = {'solid': osd_tokens(colour)['osdsolid']}
    item.setProperties(dict(shown, accent=accent_of(colour)))
    return item


def pick(prefix=BG_PREFIX):
    """Kodi's colour picker with the tiles; the first tile types a HEX colour."""
    if not hasattr(xbmcgui.Dialog, 'colorpicker'):
        ask(prefix)
        return
    colour = current(prefix)
    tiles = palette_tiles()
    if prefix != BG_PREFIX:  # room for Automatic (48 tiles): without the warm black, nearly the black beside it
        tiles = [(loc(31635), BLACK), (loc(31334), GREY)] + [tile for tile in tiles if tile[1] not in (BLACK, GREY, WARM)]
    known = {rgb: name for name, rgb in reversed(tiles)}
    tiles[0] = ('%s %s' % (tiles[0][0], loc(31185)), tiles[0][1])  # the default
    hex_tile = ('ff' + colour) if colour not in known else HEX_TILE_EMPTY
    items = [tile(loc(31184), hex_tile, colour, prefix)]
    items += [tile(name, 'ff' + rgb, rgb, prefix) for name, rgb in tiles]
    selected = ('ff' + colour) if colour in known else hex_tile
    if prefix in AUTOMATIC:  # after the default
        items.insert(2, tile(loc(31972), AUTO_TILE, BLACK, prefix))
        if skin_string(prefix + 'colour') == AUTO:
            selected = AUTO_TILE
    chosen = pick_colour(prefix, loc(TITLES[prefix]), selected, colorlist=items)
    if not chosen:
        return
    if chosen == PICK_DEFAULT:
        with batch():
            reset(prefix)
            for key, target in TARGETS.items():
                if target == prefix and skin_string('district.%s.clear' % key):
                    builtin('Skin.Reset(district.%s.clear)' % key)
        return
    chosen = chosen.lower()
    if chosen == AUTO_TILE:
        automatic(prefix)
        return
    if chosen == hex_tile.lower():
        ask(prefix)
        return
    rgb = chosen[-6:]
    if rgb in known:
        apply(rgb, known[rgb], prefix)


def refresh():
    """At start-up: the settings of before go (an accent colour of its own), a stored colour is derived again after an update."""
    for key in ('district.fix.name', 'district.fix.version'):
        if skin_string(key):
            builtin('Skin.Reset(%s)' % key)
    for name in OSD:  # the OSD had the background colour before it got its own
        if skin_string(BG_PREFIX + name):
            builtin('Skin.Reset(%s%s)' % (BG_PREFIX, name))
    if not clean(skin_string(BG_PREFIX + 'colour')):
        if skin_string(BG_PREFIX + 'version'):  # the grey was chosen
            district_accent.reset()
        else:
            reset()
    shared, name = skin_string(OSD_PREFIX + 'colour'), skin_string(OSD_PREFIX + 'name')
    for prefix in TARGETS.values():
        stored = skin_string(prefix + 'colour')
        # the music OSD and the seek bar had the colour of the Video OSD before they got their own
        colour = stored or shared
        if colour == AUTO and prefix in AUTOMATIC:
            if not stored or skin_string(prefix + 'version') != PALETTE_VERSION:
                automatic(prefix)
        elif not stored:
            if clean(colour):
                apply(clean(colour), name, prefix)
            else:
                reset(prefix)
    renamed = {DISTRICT: 31637, WARM: 31657}  # until version 12 "Blue" and "District"
    for prefix in TITLES:
        colour = clean(skin_string(prefix + 'colour'))
        if colour and skin_string(prefix + 'version') != PALETTE_VERSION:
            name = skin_string(prefix + 'name')
            apply(colour, loc(renamed[colour]) if name and colour in renamed else name, prefix)


def main(args):
    if args and args[0] == 'refresh':
        refresh()
        return
    prefix = TARGETS.get(args[1], BG_PREFIX) if len(args) > 1 else BG_PREFIX
    (reset if args and args[0] == 'reset' else pick)(prefix)


if __name__ == '__main__':
    main(sys.argv[1:])
