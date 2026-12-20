#!/usr/bin/env python3
"""Small helper for media/Textures.xbt (XBTF version 3, as Kodi 21+ writes it).

  xbt.py list   <xbt> [filter]           list entries: path, size, format
  xbt.py dump   <xbt> <path> <out.png>   decode one single-channel or RGBA entry to PNG (needs python-lzo)
  xbt.py merge  <base.xbt> <add.xbt> <out.xbt>
                                         copy every entry of base, then every entry of add (an entry of add
                                         replaces the one of base with the same path). The packed data is
                                         copied as it is, so nothing is re-encoded.

Build add.xbt from a folder of PNGs with Kodi's own packer, e.g.
  kodi-TexturePacker -input build/eclipse-media -output build/add.xbt
"""
import struct
import sys


def read(path):
    data = open(path, 'rb').read()
    if data[:4] != b'XBTF':
        raise SystemExit('%s: not an XBT file' % path)
    version = data[4:5]
    count = struct.unpack('<I', data[5:9])[0]
    pos = 9
    entries = []
    for _ in range(count):
        name = data[pos:pos + 256].split(b'\0')[0].decode('utf-8')
        pos += 256
        loop, nframes = struct.unpack('<II', data[pos:pos + 8])
        pos += 8
        frames = []
        for _ in range(nframes):
            w, h, fmt, packed, unpacked, duration, offset = struct.unpack('<IIIQQIQ', data[pos:pos + 40])
            pos += 40
            frames.append(dict(w=w, h=h, fmt=fmt, packed=packed, unpacked=unpacked, duration=duration,
                               blob=data[offset:offset + packed]))
        entries.append(dict(name=name, loop=loop, frames=frames))
    return version, entries


def write(path, version, entries):
    header = 9 + sum(256 + 8 + 40 * len(e['frames']) for e in entries)
    head = [b'XBTF', version, struct.pack('<I', len(entries))]
    body = []
    offset = header
    for e in entries:
        name = e['name'].encode('utf-8')
        head.append(name + b'\0' * (256 - len(name)))
        head.append(struct.pack('<II', e['loop'], len(e['frames'])))
        for f in e['frames']:
            head.append(struct.pack('<IIIQQIQ', f['w'], f['h'], f['fmt'], len(f['blob']), f['unpacked'],
                                    f['duration'], offset))
            body.append(f['blob'])
            offset += len(f['blob'])
    with open(path, 'wb') as out:
        out.write(b''.join(head))
        out.write(b''.join(body))


def decode(frame):
    blob = frame['blob']
    if frame['packed'] != frame['unpacked']:
        import lzo
        blob = lzo.decompress(blob, False, frame['unpacked'])
    return blob


def main(argv):
    if len(argv) < 3:
        raise SystemExit(__doc__)
    cmd = argv[1]
    if cmd == 'list':
        _, entries = read(argv[2])
        flt = argv[3] if len(argv) > 3 else ''
        for e in entries:
            if flt in e['name']:
                f = e['frames'][0]
                print('%-60s %5dx%-5d fmt=0x%06x' % (e['name'], f['w'], f['h'], f['fmt']))
    elif cmd == 'dump':
        from PIL import Image
        _, entries = read(argv[2])
        e = next(x for x in entries if x['name'] == argv[3])
        f = e['frames'][0]
        raw = decode(f)
        bpp = len(raw) // (f['w'] * f['h'])
        if bpp == 1:
            alpha = Image.frombytes('L', (f['w'], f['h']), raw)
            img = Image.new('RGBA', alpha.size, (255, 255, 255, 0))
            img.putalpha(alpha)
        elif bpp == 4:
            img = Image.frombytes('RGBA', (f['w'], f['h']), raw)
        else:
            raise SystemExit('%d bytes per pixel: not handled' % bpp)
        img.save(argv[4])
    elif cmd == 'merge':
        version, base = read(argv[2])
        _, add = read(argv[3])
        names = {e['name'] for e in add}
        merged = [e for e in base if e['name'] not in names] + add
        write(argv[4], version, merged)
        print('%d entries (%d new or replaced)' % (len(merged), len(add)))
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main(sys.argv)
