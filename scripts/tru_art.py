#!/usr/bin/env python3
"""Pictures an extra needs that contain game art, built on the player's PC (`compose` in extras/<id>/extra.json).

The author ships only their own part (PNG strips, transparent where the game's picture goes) and a recipe.json; the game's
picture is read from the player's patch.000 / bigfile.000, enlarged into its place, and the strips are laid over it. First
user: TruAspect (ultrawide PDA background and binocular overlay). The result equals the author's Pillow composer
(tools/tru_aspect_art.py in their repository) byte for byte, but needs only numpy, which the installer already has.

  python -I scripts/tru_art.py --selftest                      made-up archive and pictures; with Pillow installed the
                                                               resize, overlay and PNG code is also compared with it
  python -I scripts/tru_art.py --manifest extra.json --files DIR --game GAME --out DIR
                                                               build an extra's pictures into a folder (game: read only)
"""
import hashlib, json, os, struct, sys, zlib
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PNG = b'\x89PNG\r\n\x1a\n'
MAX_SIDE = 8192


class ArtError(Exception):
    """the pictures cannot be built (a message for the player)"""


# ------------------------------------------------------------------ PNG (8-bit RGBA / RGB)
def png_write(a):
    """PNG bytes of an (h, w, 4) uint8 picture; filter 'up' on every row"""
    h, w, _ = a.shape
    up = a.copy(); up[1:] -= a[:-1]                         # uint8 arithmetic wraps, as the filter wants
    rows = np.full((h, 1 + w * 4), 2, np.uint8); rows[:, 1:] = up.reshape(h, w * 4)
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    return PNG + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(rows.tobytes(), 6)) + chunk(b'IEND', b'')


def png_read(d, name='PNG'):
    """(h, w, 4) uint8 picture of an 8-bit RGB / RGBA, non-interlaced PNG"""
    if d[:8] != PNG: raise ArtError('%s is not a PNG' % name)
    p, idat, head = 8, [], None
    while p + 12 <= len(d):
        n, t = struct.unpack('>I4s', d[p:p + 8]); body = d[p + 8:p + 8 + n]
        if len(body) != n or struct.unpack('>I', d[p + 8 + n:p + 12 + n].ljust(4, b'\0'))[0] != zlib.crc32(t + body): raise ArtError('%s is damaged' % name)
        if t == b'IHDR': head = struct.unpack('>IIBBBBB', body)
        elif t == b'IDAT': idat.append(body)
        elif t == b'IEND': break
        p += 12 + n
    if not head: raise ArtError('%s is damaged' % name)
    w, h, depth, colour, _, _, lace = head
    if depth != 8 or colour not in (2, 6) or lace or not (0 < w <= MAX_SIDE and 0 < h <= MAX_SIDE): raise ArtError('%s: only 8-bit RGB / RGBA PNGs up to %d pixels, not interlaced' % (name, MAX_SIDE))
    bpp = 4 if colour == 6 else 3; size = h * (1 + w * bpp)
    try: raw = zlib.decompressobj().decompress(b''.join(idat), size)
    except zlib.error: raw = b''
    if len(raw) != size: raise ArtError('%s is damaged' % name)
    rows = np.frombuffer(raw, np.uint8).reshape(h, 1 + w * bpp)
    kind = rows[:, 0]
    if kind.max() > 4: raise ArtError('%s is damaged' % name)
    px = _unfilter(kind, rows[:, 1:].reshape(h, w, bpp))
    if bpp == 4: return px
    out = np.full((h, w, 4), 255, np.uint8); out[..., :3] = px
    return out


def _unfilter(kind, px):
    """undo the row filters. A pixel needs its left, upper and upper left neighbour, so all pixels of one diagonal
    (row + column = d) can be done at once: rows + columns steps instead of one per byte"""
    h, w, bpp = px.shape
    out = np.zeros((h + 1, w + 1, bpp), np.int16)            # row 0 and column 0 are the zeros outside the picture
    flat = out.reshape(-1, bpp); src = px.reshape(-1, bpp).astype(np.int16)
    k = kind.astype(np.int16)[:, None]
    for d in range(h + w - 1):
        r = np.arange(max(0, d - w + 1), min(h, d + 1)); at = (r + 1) * (w + 1) + (d - r) + 1
        left, up, corner, f = flat[at - 1], flat[at - w - 1], flat[at - w - 2], k[r]
        pa, pb, pc = np.abs(up - corner), np.abs(left - corner), np.abs(left + up - 2 * corner)
        paeth = np.where((pa <= pb) & (pa <= pc), left, np.where(pb <= pc, up, corner))
        flat[at] = (src[r * w + d - r] + np.where(f == 0, 0, np.where(f == 1, left, np.where(f == 2, up, np.where(f == 3, (left + up) >> 1, paeth))))) & 255
    return out[1:, 1:].astype(np.uint8)


# ------------------------------------------------------------------ resize and overlay, the integer arithmetic of Pillow
def _bilinear(x): x = np.abs(x); return np.where(x < 1, 1 - x, 0.0)
def _bicubic(x, a=-0.5):
    x = np.abs(x)
    return np.where(x < 1, ((a + 2) * x - (a + 3)) * x * x + 1, np.where(x < 2, (((x - 5) * x + 8) * x - 4) * a, 0.0))
FILTERS = {'bilinear': (_bilinear, 1.0), 'bicubic': (_bicubic, 2.0)}


def _resize_rows(a, size, name):
    """a (n, ..., channels), 0..255, resized along its first axis"""
    fn, reach = FILTERS[name]; n = a.shape[0]; scale = n / size; fs = max(scale, 1.0); reach *= fs
    out = np.empty((size,) + a.shape[1:], np.int32)
    for i in range(size):
        c = (i + 0.5) * scale; lo = max(int(c - reach + 0.5), 0); hi = min(int(c + reach + 0.5), n)
        k = fn((np.arange(lo, hi) - c + 0.5) / fs); k = k / k.sum() * (1 << 22)
        k = np.trunc(k + np.where(k < 0, -0.5, 0.5)).astype(np.int64)
        out[i] = np.clip((np.tensordot(k, a[lo:hi], 1) + (1 << 21)) >> 22, 0, 255)
    return out


def resize(a, w, h, name):
    """(h0, w0, 4) uint8 -> (h, w, 4) uint8, colours weighted with alpha as Pillow does for RGBA"""
    p = a.astype(np.int32); al = p[..., 3:]
    t = p[..., :3] * al + 128; p[..., :3] = ((t >> 8) + t) >> 8
    p = _resize_rows(p.transpose(1, 0, 2), w, name).transpose(1, 0, 2)          # columns first, then rows
    p = _resize_rows(p, h, name); al = p[..., 3:]
    p[..., :3] = np.where((al == 0) | (al == 255), p[..., :3], np.minimum(255 * p[..., :3] // np.maximum(al, 1), 255))
    return p.astype(np.uint8)


def overlay(dst, src):
    """src over dst, both (h, w, 4) uint8"""
    d, s = dst.astype(np.int64), src.astype(np.int64); sa, da = s[..., 3:], d[..., 3:]
    full = sa * 255 + da * (255 - sa)
    c1 = sa * 255 * 255 * 128 // np.maximum(full, 1); c2 = 255 * 128 - c1
    div = lambda v: ((v >> 8) + v) >> 8
    out = np.concatenate([div(s[..., :3] * c1 + d[..., :3] * c2 + (128 << 7)) >> 7, div(full + 128)], 2)
    return np.where(sa == 0, d, out).astype(np.uint8)


# ------------------------------------------------------------------ the game's picture
def _installer():
    if HERE not in sys.path: sys.path.insert(0, HERE)
    import install_dlc
    return install_dlc


def game_file(game, name):
    """bytes of a file of the base game: patch.000 first (it replaces bigfile.000), as the game reads them"""
    I = _installer(); h = I.crc(name)
    for arc in ('patch.000', 'bigfile.000'):
        p = os.path.join(game, arc)
        if not os.path.isfile(p): continue
        a = I.Archive(p, 'le')
        if a.idx.get(h): return a.read_hash(h, a.idx[h][0]['spec'])
    raise ArtError('%s not found in patch.000 / bigfile.000 of %s' % (name, game))


def stock_picture(game, s):
    """(h, w, 4) uint8 picture described by a `stock` entry of the manifest"""
    d = game_file(game, s['file']); w, h = s['size']
    if s['format'] == 'bgra':
        head = s.get('header', 0)
        if len(d) == head + w * h * 4 and hashlib.md5(d).hexdigest() == s['md5']:
            return np.frombuffer(d, np.uint8, w * h * 4, head).reshape(h, w, 4)[..., [2, 1, 0, 3]].copy()
    else:
        I = _installer(); import tex_convert
        for typ, sid, data in I.drm_sections(I.cdrm_decode(d, 'le'), 'le'):
            if typ == 5 and sid == s['id'] and hashlib.md5(data).hexdigest() == s['md5']:
                a = tex_convert.pc_image(data)
                if a.shape == (h, w, 4): return a.astype(np.uint8)
    raise ArtError('%s in the game is not the original one (another mod?): the pictures cannot be built from it' % s['file'])


# ------------------------------------------------------------------ manifest
def names(compose):
    """author files the payload must hold for `compose`"""
    return [compose['recipe']] + sorted({p['strips'] for p in compose['pictures']})


def build(compose, files, game):
    """{path under the game folder: PNG bytes}. files = {name: bytes} of the author's part"""
    try: recipe = json.loads(files[compose['recipe']].decode('utf-8'))
    except ValueError: raise ArtError('%s is not JSON' % compose['recipe'])
    stock, out = {}, {}
    for p in compose['pictures']:
        try:
            r = recipe[p['recipe']]; (cw, ch), (w, h), x, y, how = r['canvas'], r['stock_size'], r['x'], r.get('y', 0), r['resampler']
            ok = how in FILTERS and all(isinstance(v, int) for v in (cw, ch, w, h, x, y)) and min(w, h) > 0 and min(x, y) >= 0 and x + w <= cw <= MAX_SIDE and y + h <= ch <= MAX_SIDE
        except (KeyError, TypeError, ValueError): ok = False
        if not ok: raise ArtError('%s: no usable entry %s' % (compose['recipe'], p['recipe']))
        strips = png_read(files[p['strips']], p['strips'])
        if strips.shape != (ch, cw, 4): raise ArtError('%s is not %dx%d' % (p['strips'], cw, ch))
        if p['stock'] not in stock: stock[p['stock']] = stock_picture(game, compose['stock'][p['stock']])
        canvas = np.zeros((ch, cw, 4), np.uint8); canvas[y:y + h, x:x + w] = resize(stock[p['stock']], w, h, how)
        out[p['out']] = png_write(overlay(canvas, strips))
    return out


# ------------------------------------------------------------------ self test
def selftest():
    fails = []; rng = np.random.default_rng(7)
    def check(what, ok):
        if not ok: fails.append(what)
    pic = rng.integers(0, 256, (37, 53, 4), dtype=np.uint8); pic[5:20, 5:30] = 0; pic[:, 40:, 3] = 255
    check('PNG write / read', np.array_equal(png_read(png_write(pic)), pic))
    # every row filter, made by hand
    h, w = pic.shape[:2]; p = np.zeros((h + 1, w + 1, 4), int); p[1:, 1:] = pic; rows = bytearray()
    for r in range(h):
        rows.append(r % 5)
        for c in range(w):
            for b in range(4):
                v, a, u, k = p[r + 1, c + 1, b], p[r + 1, c, b], p[r, c + 1, b], p[r, c, b]
                q = a + u - k; near = min((abs(q - a), 0, a), (abs(q - u), 1, u), (abs(q - k), 2, k))[2]
                rows.append((v - (0, a, u, (a + u) // 2, near)[r % 5]) & 255)
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    five = PNG + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(bytes(rows))) + chunk(b'IEND', b'')
    check('the five PNG row filters', np.array_equal(png_read(five), pic))
    def refused(what, fn):
        try: fn(); fails.append('must be refused: ' + what)
        except ArtError: pass
    broken = bytearray(five); broken[len(five) // 2] ^= 1
    refused('damaged PNG', lambda: png_read(bytes(broken))); refused('not a PNG', lambda: png_read(b'x' * 40))
    flat = np.full((9, 11, 4), 200, np.uint8)
    check('a flat picture stays flat', all((resize(flat, 30, 21, f)[..., 3] == 200).all() for f in FILTERS))
    clear = np.zeros_like(pic); check('a clear overlay changes nothing', np.array_equal(overlay(pic, clear), pic))
    solid = pic.copy(); solid[..., 3] = 255; check('a solid overlay replaces', np.array_equal(overlay(pic, solid), solid))
    try: from PIL import Image
    except ImportError: print('note: Pillow not installed, comparison with it skipped')
    else:
        import io
        im = lambda a: Image.fromarray(a, 'RGBA')
        for name, f in (('bilinear', Image.BILINEAR), ('bicubic', Image.BICUBIC)):
            for size in ((97, 88), (53, 80), (20, 15)):
                check('resize = Pillow %s %s' % (name, size), np.array_equal(resize(pic, *size, name), np.asarray(im(pic).resize(size, f))))
        other = rng.integers(0, 256, pic.shape, dtype=np.uint8); c = im(pic); c.alpha_composite(im(other))
        check('overlay = Pillow', np.array_equal(overlay(pic, other), np.asarray(c)))
        b = io.BytesIO(); im(pic).save(b, 'PNG', optimize=True)
        check('reads a Pillow PNG', np.array_equal(png_read(b.getvalue()), pic))
        check('Pillow reads ours', np.array_equal(np.asarray(Image.open(io.BytesIO(png_write(pic)))), pic))
    # a whole picture from a made-up archive
    import tempfile
    import tru_extras
    with tempfile.TemporaryDirectory() as g:
        compose, files, stock = demo(g)
        out = build(compose, files, g); a = png_read(out['Demo/a.png'])
        check('strip pixels at the side', (a[:, 0] == (9, 8, 7, 255)).all())
        check('the game picture in its place', np.array_equal(a[:, 4:20], resize(stock, 16, 12, 'bilinear')))
        refused('a changed game file', lambda: build(json.loads(json.dumps(compose).replace(compose['stock']['s']['md5'], '0' * 32)), files, g))
        refused('strips of another size', lambda: build(compose, dict(files, **{'a_strips.png': png_write(pic)}), g))
        refused('recipe outside the canvas', lambda: build(compose, dict(files, **{'recipe.json': files['recipe.json'].replace(b'"x": 4', b'"x": 9')}), g))
        refused('a missing game file', lambda: stock_picture(g, dict(compose['stock']['s'], file='pc-w\\image\\none.raw')))
    for f in fails: print('FAIL', f)
    print('tru_art selftest', 'FAIL' if fails else 'pass')
    return 1 if fails else 0


def demo(g):
    """a made-up game folder in g with one 8x6 picture: (compose, author files, the picture)"""
    import tru_extras
    stock = np.random.default_rng(3).integers(0, 256, (6, 8, 4), dtype=np.uint8); stock[..., 3] = 255
    raw = b'HEAD' + stock[..., [2, 1, 0, 3]].tobytes()
    tru_extras._bigfile(os.path.join(g, 'patch.000'), {}, '<')
    tru_extras._bigfile(os.path.join(g, 'bigfile.000'), {'pc-w\\image\\demo.raw': (0xffffffff, raw)}, '<')
    strips = np.zeros((12, 24, 4), np.uint8); strips[:, :4] = (9, 8, 7, 255); strips[:, 20:] = (9, 8, 7, 255)
    files = {'recipe.json': json.dumps({'a': {'canvas': [24, 12], 'stock_size': [16, 12], 'x': 4, 'resampler': 'bilinear'}}).encode(), 'a_strips.png': png_write(strips)}
    compose = {'recipe': 'recipe.json', 'stock': {'s': {'file': 'pc-w\\image\\demo.raw', 'format': 'bgra', 'header': 4, 'size': [8, 6], 'md5': hashlib.md5(raw).hexdigest()}},
               'pictures': [{'out': 'Demo/a.png', 'strips': 'a_strips.png', 'recipe': 'a', 'stock': 's'}]}
    return compose, files, stock


if __name__ == '__main__':
    if HERE not in sys.path: sys.path.insert(0, HERE)
    if '--selftest' in sys.argv: sys.exit(selftest())
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for o in ('--manifest', '--files', '--game', '--out'): ap.add_argument(o, required=True)
    a = ap.parse_args(); c = json.load(open(a.manifest, encoding='utf-8'))['compose']
    try: made = build(c, {n: open(os.path.join(a.files, n), 'rb').read() for n in names(c)}, a.game)
    except ArtError as e: sys.exit(str(e))
    for rel, data in made.items():
        p = os.path.join(a.out, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f: f.write(data)
        print('wrote %s (%d KB)' % (p, len(data) // 1024))
