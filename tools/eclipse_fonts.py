"""Builds Eclipse's fonts from the variable Archivo and Inter (Google Fonts, SIL OFL 1.1).

    python3 tools/eclipse_fonts.py <Archivo[wdth,wght].ttf> <Inter[opsz,wght].ttf> <out dir>

Kodi reads static fonts only (a variable font shows its default instance), and its labels have
no letter-spacing or text-transform. So the look of the titles is baked into the fonts:

- EclipseDisplay-ExtraBold.ttf: Archivo, width 112, weight 800, every lower-case letter drawn
  with its capital (the cmap points lower case at the capital's glyph, so a label shows in
  capitals whatever its text) and 2 % of the em added to every advance (tracking).
- EclipseCaps-SemiBold.ttf: Inter, weight 600, the same capitals and 8 % tracking, for
  section headings and small captions.
- Inter-{Light,Regular,Medium,SemiBold,Bold}.ttf: plain static instances (optical size 18).

Needs fontTools (pip install fonttools).
"""
import sys
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer


def set_names(font, family, style, ps):
    name = font['name']
    full = f'{family} {style}' if style not in ('Regular',) else family
    for rec in list(name.names):
        if rec.nameID in (1, 2, 3, 4, 6, 16, 17, 21, 22, 25):
            name.removeNames(nameID=rec.nameID)
    for pid, eid, lid in ((3, 1, 0x409), (1, 0, 0)):
        name.setName(family, 1, pid, eid, lid)
        name.setName(style if style in ('Regular', 'Bold') else 'Regular', 2, pid, eid, lid)
        name.setName(f'{ps};Eclipse', 3, pid, eid, lid)
        name.setName(full, 4, pid, eid, lid)
        name.setName(ps, 6, pid, eid, lid)
        if style not in ('Regular', 'Bold'):
            name.setName(family, 16, pid, eid, lid)
            name.setName(style, 17, pid, eid, lid)


def capitals(font):
    """Lower-case (and other cased) letters show their capital: cmap entries point at its glyph."""
    best = font.getBestCmap()
    remap = {}
    for cp, glyph in best.items():
        ch = chr(cp)
        up = ch.upper()
        if up == ch:
            continue
        if len(up) != 1:
            up = '\u1E9E' if ch == '\u00DF' else None  # ß -> capital sharp s
        if up and ord(up) in best:
            remap[cp] = best[ord(up)]
    for table in font['cmap'].tables:
        if table.isUnicode():
            for cp, glyph in remap.items():
                if cp in table.cmap:
                    table.cmap[cp] = glyph


def track(font, share):
    add = round(font['head'].unitsPerEm * share)
    hmtx = font['hmtx']
    for g, (adv, lsb) in list(hmtx.metrics.items()):
        if adv:
            hmtx.metrics[g] = (adv + add, lsb + add // 2)
    # glyph outlines move with the lsb: shift them by half the tracking so the text stays centred
    if 'glyf' in font:
        glyf = font['glyf']
        for g in glyf.keys():
            gl = glyf[g]
            # composites follow their (already shifted) components
            if gl.numberOfContours > 0 and hmtx.metrics[g][0]:
                gl.coordinates.translate((add // 2, 0))
                gl.recalcBounds(glyf)


def instance(path, axes):
    return instancer.instantiateVariableFont(TTFont(path), axes, inplace=False)


def main(archivo, inter, out):
    f = instance(archivo, {'wdth': 112, 'wght': 800})
    capitals(f)
    track(f, 0.02)
    set_names(f, 'Eclipse Display', 'ExtraBold', 'EclipseDisplay-ExtraBold')
    f.save(f'{out}/EclipseDisplay-ExtraBold.ttf')

    f = instance(inter, {'opsz': 18, 'wght': 600})
    capitals(f)
    track(f, 0.08)
    set_names(f, 'Eclipse Caps', 'SemiBold', 'EclipseCaps-SemiBold')
    f.save(f'{out}/EclipseCaps-SemiBold.ttf')

    for style, w in (('Light', 300), ('Regular', 400), ('Medium', 500), ('SemiBold', 600), ('Bold', 700)):
        f = instance(inter, {'opsz': 18, 'wght': w})
        set_names(f, 'Inter', style, f'Inter-{style}')
        f.save(f'{out}/Inter-{style}.ttf')


if __name__ == '__main__':
    main(*sys.argv[1:4])
