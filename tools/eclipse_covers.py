#!/usr/bin/env python3
"""Corner radius of the covers (posters, album covers, stills), apart from the 6 px of buttons, chips and rows.

  python3 tools/eclipse_covers.py [radius in skin px]

Draws the cover masks, the plain card behind and in place of a cover (moonrise/card_cover*.png), the outline of the
music parent tile and the covers' focus rings (moonrise/ring_14.png, ring_16.png) again in media/. A mask is stretched
to the cover it is used on, so its radius is worked out from the width it is drawn at (MASKS), not from its file name.
The card's border in the XML is 20 px, so keep the radius at 20 or less. Needs Pillow.
"""
import os
import sys

from PIL import Image, ImageChops, ImageDraw

RADIUS = 10        # skin px
SMALL_RADIUS = 8   # covers of 60 px and less
SS = 8             # supersampling
OUTLINE = 4        # line of the music parent tile, texture px (drawn at 50 %)
MEDIA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'media')

# mask: (texture size, width it is drawn at in skin px)
MASKS = {
    'masks/poster_round8.png': ((336, 504), 146),
    'masks/poster_round8_130x195.png': ((260, 390), 130),
    'masks/poster_round8_184x276.png': ((368, 552), 146),
    'masks/poster_round8_280x420.png': ((560, 840), 280),
    'masks/square_round8.png': ((438, 438), 219),
    'masks/square_round8_48.png': ((96, 96), 48),
    'masks/square_round8_60.png': ((120, 120), 60),
    'masks/square_round8_150.png': ((300, 300), 150),
    'masks/square_round8_168.png': ((336, 336), 168),
    'masks/square_round8_184.png': ((368, 368), 184),
    'masks/square_round8_340.png': ((680, 680), 340),
    'music/square_round8_560.png': ((1120, 1120), 560),
    'moonrise/mask_cover.png': ((780, 780), 390),
    'moonrise/mask_cover_48.png': ((96, 96), 48),
    'moonrise/mask_cover_76.png': ((152, 152), 76),
    'moonrise/mask_cover_136.png': ((272, 272), 136),
    'moonrise/mask_cover_200.png': ((400, 400), 200),
    'moonrise/mask_cover_332.png': ((664, 664), 332),
    'moonrise/mask_cover_l.png': ((1200, 1200), 600),
    'moonrise/mask_land_290x163.png': ((580, 326), 290),
    'moonrise/mask_land_304x171.png': ((608, 342), 304),
    'moonrise/mask_land_368x207.png': ((736, 414), 368),
    'moonrise/mask_land_576x300.png': ((1152, 600), 576),
    'moonrise/mask_poster_72x108.png': ((144, 216), 72),
    'moonrise/mask_poster_140x210.png': ((280, 420), 140),
    'moonrise/mask_poster_146x219.png': ((292, 438), 146),
    'moonrise/mask_poster_176x264.png': ((352, 528), 176),
    'moonrise/mask_poster_196x294.png': ((392, 588), 196),
    'moonrise/mask_poster_info_220x330.png': ((440, 660), 220),
    'moonrise/mask_poster_info_277x440.png': ((554, 880), 277),
    'moonrise/mask_poster_info_316x474.png': ((632, 948), 316),
    'moonrise/mask_thumb_224x126.png': ((448, 252), 188),
}


def rrect(size, radius, inset=0.0):
    """coverage of a rounded rectangle, inset from the edges of the canvas (texture px)"""
    w, h = size
    img = Image.new('L', (w * SS, h * SS), 0)
    i = round(inset * SS)
    ImageDraw.Draw(img).rounded_rectangle((i, i, w * SS - 1 - i, h * SS - 1 - i), radius * SS, fill=255)
    return img.resize(size, Image.BOX)


def save(name, alpha):
    white = Image.new('L', alpha.size, 255)
    Image.merge('RGBA', (white, white, white, alpha)).save(os.path.join(MEDIA, name), optimize=True)


def main(argv):
    r = float(argv[1]) if len(argv) > 1 else RADIUS
    for name, (size, drawn) in MASKS.items():
        save(name, rrect(size, (min(r, SMALL_RADIUS) if drawn <= 60 else r) * size[0] / drawn))
    save('moonrise/card_cover.png', rrect((64, 64), r))
    save('moonrise/card_cover_2x.png', rrect((128, 128), r * 2))
    save('common/rect_outline_1_round8_2x.png',
         ImageChops.subtract(rrect((64, 64), r * 2), rrect((64, 64), r * 2 - OUTLINE, OUTLINE)))
    # focus rings: canvas 9 px outside the cover, 3 px line from 8 to 5 px outside it
    for name, n in (('moonrise/ring_14.png', 78), ('moonrise/ring_16.png', 82)):
        save(name, ImageChops.subtract(rrect((n, n), r + 8, 1), rrect((n, n), r + 5, 4)))


if __name__ == '__main__':
    main(sys.argv)
