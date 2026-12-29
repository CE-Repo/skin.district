"""The accent that goes with the background colour (Skin settings > Colours > Background colour): its colour maths and storage.

It is only the default, shown until a cover gives a colour (and for colourless covers; district_filmcolour.py blends it in there).

district_ground.py makes the accent out of the background colour (accent_of) and has it stored here: only the accent tokens,
as Skin.String(district.fix.d.<accent|accenttext|btntext|onaccent|halo>) and district.fix.d.accent.rgb (for the see-through
focus ring), district.fix.colour last. It is lightened only where it would be hard to read on the page; onaccent is black or
white, whichever reads better on it. Includes_District.xml picks them up while $EXP[DS_FixPalette] is true. The accent of
the default background (DEFAULT) stores nothing: colors/defaults.xml.
"""
import colorsys
import re

import xbmcgui

from district_common import builtin, skin_string

DEFAULT = 'b0b0b0'   # a light grey, that of the OSD's gradient (DSOSD_BlurColour)
MINT = '2fe0c0'      # the mint of the District logo (icon.png), the accent of the petrol background
COLOUR = 'district.fix.colour'
PREFIX = 'district.fix.d.'
TOKENS = ('accent', 'accenttext', 'btntext', 'onaccent', 'halo')
BACKS = ('0e0e0e', '242423', '2f2e2c')   # ground, surface, raised (colors/defaults.xml); see backs()
INK = 'ffffff'
NEED = 3.0          # contrast of the accent against those backgrounds
HALO_ALPHA = '59'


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
    if not skin_string('district.bg.colour'):
        return BACKS
    stored = tuple(skin_string('district.bg.' + name)[-6:].lower()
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
    """The text on a focused glass button ($VAR[DS_GlassText]): the accent mixed with white
    (as district_filmcolour.button_text)."""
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
    builtin('SetProperty(district.art.recheck,1,home)')  # in turn with the settings before it (batch)


def reset():
    builtin('Skin.Reset(%s)' % COLOUR)
    for name in TOKENS:
        builtin('Skin.Reset(%s%s)' % (PREFIX, name))
    builtin('Skin.Reset(%saccent.rgb)' % PREFIX)
    recheck()


def apply(accent):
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
    builtin('Skin.SetString(%s,%s)' % (COLOUR, accent))
    recheck()


def clean(text):
    text = (text or '').strip().lstrip('#').strip()
    if text.lower().startswith('0x'):
        text = text[2:]
    return text.lower() if re.match(r'^[0-9a-fA-F]{6}$', text) else None
