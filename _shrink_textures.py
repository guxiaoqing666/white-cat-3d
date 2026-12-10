"""把 GLB 里的大贴图缩到 1024，无 alpha 的转 JPEG，然后重打包 GLB。"""
import io, json, struct, sys
from PIL import Image

Image.MAX_IMAGE_PIXELS = None


def read_glb(path):
    d = open(path, 'rb').read()
    magic, ver, length = struct.unpack('<4sII', d[:12])
    assert magic == b'glTF', 'not a glb'
    off, chunks = 12, []
    while off < length:
        clen, ctype = struct.unpack('<II', d[off:off + 8])
        chunks.append((ctype, d[off + 8:off + 8 + clen]))
        off += 8 + clen
    j = json.loads(chunks[0][1].decode('utf-8'))
    bin_data = chunks[1][1] if len(chunks) > 1 else b''
    return j, bin_data


def write_glb(path, j, bin_data):
    jb = json.dumps(j, separators=(',', ':')).encode('utf-8')
    jb += b' ' * ((4 - len(jb) % 4) % 4)
    b = bytes(bin_data) + b'\x00' * ((4 - len(bin_data) % 4) % 4)
    total = 12 + 8 + len(jb) + 8 + len(b)
    with open(path, 'wb') as f:
        f.write(struct.pack('<4sII', b'glTF', 2, total))
        f.write(struct.pack('<II', len(jb), 0x4E4F534A)); f.write(jb)
        f.write(struct.pack('<II', len(b), 0x004E4942)); f.write(b)


def has_real_alpha(img):
    if img.mode not in ('RGBA', 'LA'):
        return False
    lo, hi = img.getchannel('A').getextrema()
    return lo < 250


def main(src, dst, size=1024, quality=90):
    j, bin_data = read_glb(src)
    if bin_data[:1] != b'':
        pass
    img_map = {im['bufferView']: im for im in j.get('images', []) if 'bufferView' in im}

    new_bin = bytearray()
    pad = 4
    for idx, bv in enumerate(j['bufferViews']):
        start = bv.get('byteOffset', 0)
        data = bin_data[start:start + bv['byteLength']]
        if idx in img_map:
            im = Image.open(io.BytesIO(data))
            old = im.size
            im = im.resize((size, size), Image.LANCZOS)
            buf = io.BytesIO()
            if has_real_alpha(im):
                im.save(buf, 'PNG', optimize=True)
                img_map[idx]['mimeType'] = 'image/png'
                fmt = 'PNG'
            else:
                im.convert('RGB').save(buf, 'JPEG', quality=quality, optimize=True, subsampling=0)
                img_map[idx]['mimeType'] = 'image/jpeg'
                fmt = 'JPEG'
            data = buf.getvalue()
            print(f'  view{idx}: {old[0]}x{old[1]} -> {size}x{size} '
                  f'{len(bin_data[start:start + bv["byteLength"]]) / 1048576:.1f}MB -> '
                  f'{len(data) / 1048576:.2f}MB ({fmt})')
        # 4 字节对齐
        if len(new_bin) % pad:
            new_bin += b'\x00' * (pad - len(new_bin) % pad)
        bv['byteOffset'] = len(new_bin)
        bv['byteLength'] = len(data)
        new_bin += data

    if j.get('buffers'):
        j['buffers'][0]['byteLength'] = len(new_bin)
    write_glb(dst, j, new_bin)
    print(f'  {src} {len(bin_data) / 1048576:.1f}MB+ -> {dst} {len(new_bin) / 1048576:.1f}MB(bin)')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
