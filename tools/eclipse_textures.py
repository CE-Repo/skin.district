#!/usr/bin/env python3
"""Eclipse textures: sharper shapes and the skin's own pieces.

  eclipse_textures.py <Textures.xbt> <out dir>

Writes PNGs into <out dir>, under the paths they are served at:
  * every rounded shape of the Moonrise base (cards, pills, chips, masks, focus rings, the dialog panel) again, with
    6 px corners (12 px in the *_2x textures), on the same canvas, so the XML that uses them stays as it is;
  * eclipse/*: the logo mark, the menu underline, the Home backdrop fades and the hero button pieces.

Then pack and merge (tools/xbt.py):
  kodi-TexturePacker -input <out dir> -output add.xbt
  python3 tools/xbt.py merge media/Textures.xbt add.xbt media/Textures.xbt
Running it again on a merged Textures.xbt gives the same result (the shapes are already sharp and are skipped).
Needs Pillow, numpy and python-lzo.
"""
import os
import re
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xbt  # noqa: E402

RADIUS = 6          # Eclipse corner radius in skin px (buttons, chips, tiles, focus rings)
# dialogs and cards (the dialog panel, the big cards, the library's side card): rounder
PANEL_RADIUS = int(os.environ.get('ECLIPSE_PANEL_RADIUS', '20'))
SURFACE = re.compile(r'^moonrise/(card(_2x)?|mask_fade_card)\.png$')
SS = 4              # supersampling for the corners

# filled rounded shapes: re-cornered in place (fades and soft fills keep their alpha)
FILLED = re.compile(r'^(moonrise/(card(16)?(_2x)?|rr\d+_fill(_2x)?|chip_32_soft|pill_\d+(_soft)?(_[lr]cap)?(_2x)?'
                    r'|mask_(?!circle)[a-z0-9_]+)|masks/[a-z0-9_]+|music/square_round8_\d+)\.png$')
# outlines: drawn again (outer rounded rect minus the inner one)
HOLLOW = re.compile(r'^(moonrise/(ring_\d+(_2x)?|pill_\d+_(line|ring)(_2x)?|chip_\d+_line)'
                    r'|focus/outline_\d_round|common/rect_outline_1_round8_2x)\.png$')
# the box radius a focus ring was drawn around (it sits outside the box)
RING_BOX = {'moonrise/ring_14.png': 14, 'moonrise/ring_16.png': 16, 'moonrise/ring_20.png': 20,
            'moonrise/ring_28.png': 28, 'moonrise/ring_28_2x.png': 28, 'moonrise/pill_56_ring.png': 28,
            'moonrise/pill_64_ring_2x.png': 32}


def scale_of(name, w, h):
    """texture px per skin px"""
    if '_2x' in name or name.startswith(('masks/', 'music/')):
        return 2
    m = re.search(r'_(\d+)x(\d+)\.png$', name)
    if m:
        return max(1, round(w / int(m.group(1))))
    if name.startswith('moonrise/mask_'):
        return 2
    return 1


def channels(frame):
    """(luminance, alpha) as float arrays 0..1"""
    raw = xbt.decode(frame)
    w, h = frame['w'], frame['h']
    bpp = len(raw) // (w * h)
    arr = np.frombuffer(raw, np.uint8).reshape(h, w, bpp).astype(np.float64) / 255.0
    if bpp == 1:
        return np.ones((h, w)), arr[:, :, 0]
    if bpp == 2:
        return arr[:, :, 0], arr[:, :, 1]
    return arr[:, :, :3].mean(axis=2), arr[:, :, 3]


def corner_coverage(size, radius):
    """coverage of a top left corner of the given radius over a size x size box"""
    if radius <= 0:
        return np.ones((size, size))
    n = size * SS
    c = (np.arange(n) + 0.5) / SS
    xx, yy = np.meshgrid(c, c)
    inside = ((xx >= radius) | (yy >= radius) | ((xx - radius) ** 2 + (yy - radius) ** 2 <= radius ** 2))
    return inside.reshape(size, SS, size, SS).mean(axis=(1, 3))


def rrect(w, h, radius, x0=0.0, y0=0.0, x1=None, y1=None):
    """coverage of a rounded rectangle [x0, x1) x [y0, y1) on a w x h canvas"""
    x1 = w if x1 is None else x1
    y1 = h if y1 is None else y1
    cx = (np.arange(w * SS) + 0.5) / SS
    cy = (np.arange(h * SS) + 0.5) / SS
    xx, yy = np.meshgrid(cx, cy)
    r = max(0.0, min(radius, (x1 - x0) / 2, (y1 - y0) / 2))
    qx = np.clip(xx, x0 + r, x1 - r)
    qy = np.clip(yy, y0 + r, y1 - r)
    inside = (xx >= x0) & (xx < x1) & (yy >= y0) & (yy < y1) & ((xx - qx) ** 2 + (yy - qy) ** 2 <= r * r + 1e-9)
    return inside.reshape(h, SS, w, SS).mean(axis=(1, 3))


def recorner(alpha, target):
    """alpha of a filled shape with each rounded corner redrawn at radius target (texture px)"""
    h, w = alpha.shape
    out = alpha.copy()
    for flip_y in (False, True):
        for flip_x in (False, True):
            a = alpha[::-1] if flip_y else alpha
            a = a[:, ::-1] if flip_x else a
            py, px = h // 2, w // 2
            ref = a[py, px]
            if ref < 0.05:
                continue
            # the shape without its rounded corner (separable: right for flat fills and for fades along x or y)
            interior = np.outer(a[:, px], a[py, :]) / ref
            limit = min(h, w) // 2
            radius = 0.0
            for d in range(limit):
                full = interior[d, d]
                if full < 0.05:
                    radius = None
                    break
                if a[d, d] / full >= 0.5:
                    radius = (d + 0.5) / (1 - 2 ** -0.5)
                    break
            if radius is None or radius <= target + 1.5:
                continue
            zone = min(int(np.ceil(radius)) + 2, limit)
            cov = corner_coverage(zone, target)
            new = a.copy()
            new[:zone, :zone] = np.clip(interior[:zone, :zone], 0, 1) * cov
            new = new[:, ::-1] if flip_x else new
            new = new[::-1] if flip_y else new
            # only this corner's box
            ys = slice(h - zone, h) if flip_y else slice(0, zone)
            xs = slice(w - zone, w) if flip_x else slice(0, zone)
            out[ys, xs] = new[ys, xs]
    return out


def outer_radius(alpha, x0, y0):
    """radius of the outer edge at the top left corner of a box starting at x0, y0"""
    peak = alpha.max()
    for d in range(min(alpha.shape) // 2):
        if alpha[y0 + d, x0 + d] >= 0.5 * peak:
            return (d + 0.5) / (1 - 2 ** -0.5)
    return 0.0


def redraw_hollow(name, alpha, s):
    h, w = alpha.shape
    peak = alpha.max()
    mask = alpha >= 0.5 * peak
    rows = np.where(mask.any(axis=1))[0]
    cols = np.where(mask.any(axis=0))[0]
    y0, y1 = rows[0], rows[-1] + 1
    x0, x1 = cols[0], cols[-1] + 1
    mid = (y0 + y1) // 2
    stroke = alpha[mid, x0:x0 + (x1 - x0) // 2].sum() / peak
    # the left run only (up to the first gap)
    run = 0.0
    for x in range(x0, x1):
        if alpha[mid, x] < 0.05 * peak and run > 0:
            break
        run += alpha[mid, x] / peak
    stroke = min(stroke, run)
    r_out = outer_radius(alpha, x0, y0)
    box = RING_BOX.get(name, r_out / s)
    target = max(r_out - (box - RADIUS) * s, stroke + 0.5)
    if r_out <= target + 1.5:
        return None
    outer = rrect(w, h, target, x0, y0, x1, y1)
    inner = rrect(w, h, max(target - stroke, 0), x0 + stroke, y0 + stroke, x1 - stroke, y1 - stroke)
    return np.clip(outer - inner, 0, 1) * peak


def save(path, lum, alpha):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    l8 = (np.clip(lum, 0, 1) * 255 + 0.5).astype(np.uint8)
    a8 = (np.clip(alpha, 0, 1) * 255 + 0.5).astype(np.uint8)
    Image.fromarray(np.dstack([l8, l8, l8, a8]), 'RGBA').save(path)


def panel(out):
    """dialog panel (dialogs/panel_w_2x.png, 384 px, drawn at 200 % with MR_Half): white, 12 px corners at 2x, soft shadow"""
    size, inset = 384, 80
    body = rrect(size, size, PANEL_RADIUS * 2, inset, inset, size - inset, size - inset)
    shadow = Image.fromarray((rrect(size, size, PANEL_RADIUS * 2, inset, inset + 12, size - inset, size - inset + 12)
                              * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(26))
    sh = np.asarray(shadow, np.float64) / 255.0 * 0.55
    alpha = body + sh * (1 - body)
    lum = np.where(alpha > 0, (body * 1.0 + sh * (1 - body) * (63 / 255.0)) / np.maximum(alpha, 1e-6), 0)
    save(os.path.join(out, 'dialogs/panel_w_2x.png'), lum, alpha)


def own(out):
    """eclipse/*: pieces of the Eclipse look"""
    d = os.path.join(out, 'eclipse')
    os.makedirs(d, exist_ok=True)
    # logo mark: black disc, ring and soft corona in white (drawn in the accent colour). 160 px texture drawn at
    # 80 x 80: disc 30, ring 2, glow 20
    n, k = 480, 6          # work canvas, canvas px per skin px
    c, r = n / 2, 15 * k
    img = Image.new('RGBA', (n, n), (0, 0, 0, 0))
    glow = Image.new('L', (n, n), 0)
    ImageDraw.Draw(glow).ellipse((c - r - 2 * k, c - r - 2 * k, c + r + 2 * k, c + r + 2 * k), fill=255)
    glow = glow.filter(ImageFilter.GaussianBlur(10 * k))
    corona = Image.new('RGBA', (n, n), (255, 255, 255, 0))
    corona.putalpha(glow.point(lambda v: int(v * 0.53)))
    img.alpha_composite(corona)
    dr = ImageDraw.Draw(img)
    dr.ellipse((c - r - 2 * k, c - r - 2 * k, c + r + 2 * k, c + r + 2 * k), fill=(255, 255, 255, 255))
    dr.ellipse((c - r, c - r, c + r, c + r), fill=(0, 0, 0, 255))
    img.resize((160, 160), Image.LANCZOS).save(os.path.join(d, 'logo_mark.png'))
    # menu underline: 2 px at the foot of a 52 px button (text centred), drawn in the accent
    a = np.zeros((52, 8))
    a[44:46, :] = 1
    save(os.path.join(d, 'nav_line.png'), np.ones_like(a), a)
    # Home backdrop fades (drawn black over the fanart)
    x = np.linspace(0, 1, 512)
    stops = [(0, 1.0), (0.28, 0.88), (0.55, 0.35), (0.72, 0.0), (1.0, 0.0)]
    left = np.interp(x, [p for p, _ in stops], [v for _, v in stops])
    save(os.path.join(d, 'fade_left.png'), np.ones((8, 512)), np.tile(left, (8, 1)))
    y = np.linspace(0, 1, 512)
    bottom = y * y * (3 - 2 * y)
    save(os.path.join(d, 'fade_bottom.png'), np.ones((512, 8)), np.tile(bottom[:, None], (1, 8)))
    top = 0.75 * (1 - y)
    save(os.path.join(d, 'fade_top.png'), np.ones((512, 8)), np.tile(top[:, None], (1, 8)))
    # hero buttons: fill and 1.5 px outline, 6 px corners (2x: 64 px canvas, border 16)
    save(os.path.join(d, 'btn_fill_2x.png'), np.ones((64, 64)), rrect(64, 64, RADIUS * 2))
    ring = np.clip(rrect(64, 64, RADIUS * 2) - rrect(64, 64, RADIUS * 2 - 3, 3, 3, 61, 61), 0, 1)
    save(os.path.join(d, 'btn_line_2x.png'), np.ones((64, 64)), ring)
    # badge outline (4K / HDR10 / ATMOS): 1 px, 4 px corners (2x: 48 px canvas, border 12)
    ring = np.clip(rrect(48, 48, 8) - rrect(48, 48, 6, 2, 2, 46, 46), 0, 1)
    save(os.path.join(d, 'badge_line_2x.png'), np.ones((48, 48)), ring)
    # focus of the primary button: a black gap of 3 px, a 2 px accent ring, a soft glow (drawn white, tinted).
    # 1x, 192 px canvas around a 96 px button area: border 56 (48 of glow + 8 of the corner)
    n, pad = 192, 48
    ring = np.clip(rrect(n, n, RADIUS + 5, pad - 5, pad - 5, n - pad + 5, n - pad + 5)
                   - rrect(n, n, RADIUS + 3, pad - 3, pad - 3, n - pad + 3, n - pad + 3), 0, 1)
    halo = Image.fromarray((rrect(n, n, RADIUS + 5, pad - 5, pad - 5, n - pad + 5, n - pad + 5) * 255)
                           .astype(np.uint8)).filter(ImageFilter.GaussianBlur(14))
    halo = np.asarray(halo, np.float64) / 255.0 * 0.47
    hole = rrect(n, n, RADIUS + 3, pad - 3, pad - 3, n - pad + 3, n - pad + 3)
    alpha = np.maximum(ring, halo * (1 - hole))
    save(os.path.join(d, 'btn_glow.png'), np.ones((n, n)), alpha)
    # Home hero buttons (auto width, so drawn as button textures): 64 x 88 with 14 px of room around the 60 px
    # button for the focus corona; border 22. Fill (white, or 6 % for the outlined ones), 1.5 px outline, corona
    # (a black gap of 3 px, a 2 px ring, a soft glow; white, drawn in the accent)
    w, h, m = 64, 88, 14
    body = rrect(w, h, RADIUS, m, m, w - m, h - m)
    save(os.path.join(d, 'btn_fill.png'), np.ones((h, w)), body)
    line = np.clip(body - rrect(w, h, RADIUS - 1.5, m + 1.5, m + 1.5, w - m - 1.5, h - m - 1.5), 0, 1)
    save(os.path.join(d, 'btn_line.png'), np.ones((h, w)), line)
    outer = rrect(w, h, RADIUS + 5, m - 5, m - 5, w - m + 5, h - m + 5)
    gap = rrect(w, h, RADIUS + 3, m - 3, m - 3, w - m + 3, h - m + 3)
    ring = np.clip(outer - gap, 0, 1)
    halo = Image.fromarray((outer * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(4.5))
    halo = np.asarray(halo, np.float64) / 255.0 * 0.5
    save(os.path.join(d, 'btn_corona.png'), np.ones((h, w)), np.maximum(ring, halo * (1 - gap)))
    # progress line of a tile: 4 px, square
    save(os.path.join(d, 'line_4.png'), np.ones((4, 8)), np.ones((4, 8)))


def main(argv):
    if len(argv) != 3:
        raise SystemExit(__doc__)
    _, entries = xbt.read(argv[1])
    out = argv[2]
    done = []
    for e in entries:
        name = e['name']
        if len(e['frames']) != 1:
            continue
        f = e['frames'][0]
        s = scale_of(name, f['w'], f['h'])
        if FILLED.match(name):
            lum, alpha = channels(f)
            new = recorner(alpha, (PANEL_RADIUS if SURFACE.match(name) else RADIUS) * s)
            if np.abs(new - alpha).max() > 0.02:
                save(os.path.join(out, name), lum, new)
                done.append(name)
        elif HOLLOW.match(name):
            lum, alpha = channels(f)
            new = redraw_hollow(name, alpha, s)
            if new is not None:
                save(os.path.join(out, name), np.ones_like(new), new)
                done.append(name)
    panel(out)
    own(out)
    print('%d shapes redrawn' % len(done))
    for name in done:
        print('  ' + name)


if __name__ == '__main__':
    main(sys.argv)
