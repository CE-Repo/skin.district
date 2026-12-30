"""The accent that belongs to the background colour (district_ground.py): maths and storage,
Skin.String(district.fix.d.<token>). It shows until a title gives a colour of its own. The default's accent stores
nothing: colors/defaults.xml has it.
"""
import colorsys
import re

from district_common import builtin, skin_string

DEFAULT = 'b0b0b0'   # the light grey of the OSD's gradient
MINT = '2fe0c0'      # the accent of the petrol background
COLOUR = 'district.fix.colour'
PREFIX = 'district.fix.d.'
TOKENS = ('accent', 'accenttext', 'btntext', 'onaccent', 'halo')
BACKS = ('0e0e0e', '242423', '2f2e2c')   # ground, surface, raised (colors/defaults.xml)
INK = 'ffffff'
NEED = 3.0          # contrast against those backgrounds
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


def hls(rgb):
    return colorsys.rgb_to_hls(*(int(rgb[i:i + 2], 16) / 255.0 for i in (0, 2, 4)))


def hls_hex(h, l, s):
    return '%02x%02x%02x' % tuple(int(round(c * 255)) for c in colorsys.hls_to_rgb(h, l, s))


def backs():
    if not skin_string('district.bg.colour'):
        return BACKS
    stored = tuple(skin_string('district.bg.' + name)[-6:].lower()
                   for name in ('ground', 'surface', 'raised'))
    return stored if all(re.match(r'^[0-9a-f]{6}$', c) for c in stored) else BACKS


def readable(rgb, grounds=BACKS):
    """rgb lightened until it reads on every background."""
    h, l, s = hls(rgb)
    best = rgb
    while not all(contrast(best, bg) >= NEED for bg in grounds) and l < 1.0:
        l = min(1.0, l + 0.01)
        best = hls_hex(h, l, s)
    return best


def button_text(rgb, white=0.45):
    """The text on a focused button: the accent mixed with white."""
    return 'ff' + ''.join('%02x' % int(round(v + (255 - v) * white)) for v in bytes.fromhex(rgb))


def palette(accent):
    grounds = backs()
    rgb = readable(accent, grounds)
    dark = grounds[0]
    on = dark if contrast(rgb, dark) >= contrast(rgb, INK) else INK
    return {'accent': 'ff' + rgb, 'accenttext': 'ff' + rgb, 'btntext': button_text(rgb), 'onaccent': 'ff' + on,
            'halo': HALO_ALPHA + rgb}


def recheck():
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
    # last: the skin uses the colours only once this is set (DS_FixPalette)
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
