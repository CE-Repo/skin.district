"""Draws Eclipse's icon.png (512) and fanart.png (1920x1080): a total eclipse on true black.

    python3 tools/eclipse_art.py <repo dir>
"""
import math, random, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageChops
REPO = sys.argv[1]
CORONA = (242, 197, 124)

def eclipse(size, cx, cy, r, glow_scale=1.0, ss=3):
    """black canvas with a corona glow, a thin bright ring and the black moon disc (RGB)."""
    W, H = size
    S = ss
    big = (W * S, H * S)
    base = Image.new('RGB', big, (0, 0, 0))
    # soft outer glow: radial falloff drawn as a grey mask, coloured afterwards
    glow = Image.new('L', (W, H), 0)
    px = glow.load()
    reach = r * 2.6 * glow_scale
    for y in range(H):
        dy = y - cy
        for x in range(W):
            d = math.hypot(x - cx, dy)
            if d < r:
                continue
            t = (d - r) / (reach - r)
            if t < 1:
                v = (1 - t) ** 2.4
                px[x, y] = int(255 * min(1, v * 0.85))
    glow = glow.resize(big, Image.BICUBIC)
    col = Image.new('RGB', big, CORONA)
    base = Image.composite(col, base, glow)
    # bright inner rim (corona edge) blurred a little
    rim = Image.new('L', big, 0)
    d = ImageDraw.Draw(rim)
    rr = r * S
    w = max(2, int(r * 0.035 * S))
    d.ellipse([cx * S - rr - w, cy * S - rr - w, cx * S + rr + w, cy * S + rr + w], fill=255)
    rim = rim.filter(ImageFilter.GaussianBlur(w * 0.9))
    white = Image.new('RGB', big, (255, 236, 200))
    base = Image.composite(white, base, rim.point(lambda v: int(v * 0.95)))
    # the moon
    moon = Image.new('L', big, 0)
    ImageDraw.Draw(moon).ellipse([cx * S - rr, cy * S - rr, cx * S + rr, cy * S + rr], fill=255)
    base = Image.composite(Image.new('RGB', big, (0, 0, 0)), base, moon)
    return base.resize((W, H), Image.LANCZOS)

def stars(img, n, seed, avoid):
    rnd = random.Random(seed)
    d = ImageDraw.Draw(img)
    W, H = img.size
    for _ in range(n):
        x, y = rnd.uniform(0, W), rnd.uniform(0, H)
        if any(math.hypot(x - ax, y - ay) < ar for ax, ay, ar in avoid):
            continue
        a = rnd.randint(40, 150)
        s = rnd.choice([0.6, 0.8, 1.0, 1.2])
        d.ellipse([x - s, y - s, x + s, y + s], fill=(a, a, a))

def tracked(draw, xy, text, font, fill, tracking):
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += draw.textlength(ch, font=font) + tracking

def tracked_width(draw, text, font, tracking):
    return sum(draw.textlength(c, font=font) for c in text) + tracking * (len(text) - 1)

# fanart
W, H = 1920, 1080
cx, cy, r = 960, 430, 230
fan = eclipse((W, H), cx, cy, r)
stars(fan, 260, 7, [(cx, cy, r * 2.3)])
d = ImageDraw.Draw(fan)
disp = ImageFont.truetype(f'{REPO}/fonts/EclipseDisplay-ExtraBold.ttf', 96)
word = 'ECLIPSE'
tw = tracked_width(d, word, disp, 18)
tracked(d, ((W - tw) / 2, 790), word, disp, (255, 255, 255), 18)
caps = ImageFont.truetype(f'{REPO}/fonts/EclipseCaps-SemiBold.ttf', 26)
tag = 'CINEMA IN BLACK  ·  THE COLOUR COMES ONLY FROM THE FILM'
tw = tracked_width(d, tag, caps, 2)
tracked(d, ((W - tw) / 2, 925), tag, caps, CORONA, 2)
fan.save(f'{REPO}/fanart.png', optimize=True)

# icon: rounded square (r 44) in black with the eclipse
N = 512
ic = eclipse((N, N), N / 2, N / 2, 128, glow_scale=0.95)
stars(ic, 40, 3, [(N / 2, N / 2, 128 * 2.2)])
S = 4
mask = Image.new('L', (N * S, N * S), 0)
ImageDraw.Draw(mask).rounded_rectangle([0, 0, N * S - 1, N * S - 1], radius=44 * S, fill=255)
mask = mask.resize((N, N), Image.LANCZOS)
out = Image.new('RGBA', (N, N), (0, 0, 0, 0))
out.paste(ic, (0, 0), mask)
out.save(f'{REPO}/icon.png', optimize=True)
print('ok')
