#!/usr/bin/env python3
"""trufast.py - optional native kernels for the installer (tools/native/trufast.c, all integer code).

lib is None when the library is missing, does not load (other CPU / system) or has another ABI, or when TRU_NO_NATIVE=1:
every caller then runs its own Python / numpy code. The kernels give the same bytes as that code (--selftest compares them
on synthetic data, no game data); only deflate() differs: the same content in other zlib bytes (libdeflate).
Library: tools/native/trufast.dll (build.cmd) or trufast.so / .dylib (build.sh), looked for in native/, on Windows also next to
this file. Not there on Linux: 'import trufast' would take a trufast.so in the same folder for the module itself and fail.

usage: python -I tools/trufast.py --selftest      exit 1 when the library is missing or a kernel differs
"""
import ctypes as C
import os
import sys
import zlib
import numpy as np

ABI = 1
HERE = os.path.dirname(os.path.abspath(__file__))
NAME = 'trufast' + {'win32': '.dll', 'darwin': '.dylib'}.get(sys.platform, '.so')
P, I32, I64 = C.c_void_p, C.c_int32, C.c_int64
SIG = dict(tf_abi=(I32,), tf_init=(None,), tf_avx2=(I32, I32), tf_decode_game=(None, P, I64, P), tf_decode_fsb=(None, P, I64, P),
           tf_encode_fsb=(None, P, I64, P), tf_encode_game=(None, P, I64, I32, P), tf_sums=(None, P, P, I64, P, P),
           tf_untile=(I32, P, I64, I64, I64, I64, I64, I64, I64, I32, I32, P), tf_dxn_to_dxt5=(None, P, I64),
           tf_inflate=(I64, P, I64, P, I64), tf_deflate_bound=(I64, I64), tf_deflate=(I64, P, I64, I32, P, I64))


def _load():
    if os.environ.get('TRU_NO_NATIVE') == '1': return None
    for p in ([os.path.join(HERE, NAME)] if os.name == 'nt' else []) + [os.path.join(HERE, 'native', NAME)]:
        if not os.path.isfile(p): continue
        try:
            L = C.CDLL(p)
            for n, (res, *args) in SIG.items():
                f = getattr(L, n); f.restype = res; f.argtypes = args
            if L.tf_abi() != ABI: continue
            L.tf_init()
            return L
        except (OSError, AttributeError):
            continue
    return None


lib = _load()


def _ptr(b):
    """address of a bytes-like object or a contiguous array (the caller keeps the object alive)"""
    return (b if isinstance(b, np.ndarray) else np.frombuffer(b, dtype=np.uint8)).ctypes.data


# ---- audio -----------------------------------------------------------------------------------------------------------
def _decode(fn, blocks):
    b = blocks if isinstance(blocks, np.ndarray) else np.frombuffer(blocks, dtype=np.uint8, count=len(blocks) // 36 * 36)
    b = np.ascontiguousarray(b, dtype=np.uint8); nb = b.size // 36
    out = np.empty(nb * 64, dtype=np.int16)
    if nb: fn(b.ctypes.data, nb, out.ctypes.data)
    return out


def decode_game(blocks): return _decode(lib.tf_decode_game, blocks)
def decode_fsb(blocks): return _decode(lib.tf_decode_fsb, blocks)


def encode_game(x):
    """x: [nb, 64] samples in the int16 range -> [nb, 36] uint8, mul_audio_nch.encode_game's blocks (K = 16)"""
    x = np.ascontiguousarray(x, dtype=np.int16); out = np.zeros((len(x), 36), dtype=np.uint8)
    if len(x): lib.tf_encode_game(x.ctypes.data, len(x), 1, out.ctypes.data)
    return out


def encode_plane(x, threads=1, part=512):
    """encode_game of a long channel, ranges of part blocks spread over threads (the library runs without the GIL)"""
    x = np.ascontiguousarray(x, dtype=np.int16).reshape(-1, 64); nb = len(x)
    if threads < 2 or nb <= part: return encode_game(x)
    from concurrent.futures import ThreadPoolExecutor
    out = np.zeros((nb, 36), dtype=np.uint8)
    def run(a): lib.tf_encode_game(x.ctypes.data + 128 * a, min(part, nb - a), a == 0, out.ctypes.data + 36 * a)
    with ThreadPoolExecutor(threads) as ex: list(ex.map(run, range(0, nb, part)))
    return out


def encode_fsb(pcm):
    """wave_convert.ima_encode_fsb: 1-D int16 samples -> (bytes, blocks)"""
    pcm = np.asarray(pcm); n = len(pcm); nb = max(1, -(-n // 64))
    x = np.empty(nb * 64, dtype=np.int16); x[:n] = pcm; x[n:] = pcm[-1] if n else 0
    out = np.zeros(nb * 36, dtype=np.uint8)
    lib.tf_encode_fsb(x.ctypes.data, nb, out.ctypes.data)
    return out.tobytes(), nb


def sums(ref, got):
    """(sum of ref^2, sum of (ref - got)^2) of two int16 arrays of the same length"""
    ref, got = np.ascontiguousarray(ref, dtype=np.int16), np.ascontiguousarray(got, dtype=np.int16)
    assert len(ref) == len(got)
    a, b = I64(), I64()
    if len(ref): lib.tf_sums(ref.ctypes.data, got.ctypes.data, len(ref), C.addressof(a), C.addressof(b))
    return a.value, b.value


# ---- textures --------------------------------------------------------------------------------------------------------
def untile(data, off, nblk, g, wb, hb, bpb, endian):
    """tex_convert.untile_level of the endian-swapped blocks: data[off:] holds nblk blocks as in the Xbox file"""
    goff, aw, ah, ox, oy = g
    if off < 0 or off + nblk * bpb > len(data): raise ValueError('texture data')
    out = np.empty((hb * wb, bpb), dtype=np.uint8)
    if lib.tf_untile(_ptr(data) + off, nblk, goff, aw, ox, oy, wb, hb, bpb, endian, out.ctypes.data):
        raise ValueError('tiled index out of range')
    return out


def dxn_to_dxt5(blk):
    out = np.array(blk, dtype=np.uint8, order='C')
    lib.tf_dxn_to_dxt5(out.ctypes.data, len(out))
    return out


# ---- zlib streams ----------------------------------------------------------------------------------------------------
def inflate_into(src, off, n, out, at, size):
    """the zlib stream src[off:off + n] into out[at:at + size] (uint8 array); True when it gives exactly size bytes"""
    if off < 0 or off + n > len(src) or at + size > len(out): return False
    return lib.tf_inflate(_ptr(src) + off, n, out.ctypes.data + at, size) == size


def deflate(b, level):
    """zlib stream of b (libdeflate, level 1 .. 12), None when it fails"""
    room = lib.tf_deflate_bound(len(b)); out = np.empty(room, dtype=np.uint8)
    n = lib.tf_deflate(_ptr(b) if len(b) else None, len(b), level, out.ctypes.data, room)
    return out[:n].tobytes() if n > 0 else None


# ---- selftest --------------------------------------------------------------------------------------------------------
def _selftest():
    sys.path[:0] = [os.path.join(HERE, '..', 'scripts'), HERE]      # scripts/tex_convert.py uses the library, tools/ has a copy without
    global lib
    if lib is None: print('FAIL library not loaded (%s)' % NAME); return False
    ok = []
    def chk(name, cond): ok.append(bool(cond)); print('%-4s %s' % ('ok' if cond else 'FAIL', name))
    import tex_convert as TC, audio_parse as AP, wave_convert as WC, mul_audio_nch as MN
    chk('texture code uses the library', getattr(TC, 'TF', None) is sys.modules['trufast'])
    rng = np.random.default_rng(11); keep = lib
    def python(f, *a):                                     # the same call without the library
        global lib
        lib = None
        try: return f(*a)
        finally: lib = keep
    t = np.arange(64 * 40)
    sig = [('sine', 9000 * np.sin(t / 5)), ('loud', 40000 * np.sin(t / 2.1)), ('noise', rng.integers(-32768, 32768, len(t))),
           ('silence', 0 * t), ('steps', np.repeat(rng.integers(-32768, 32768, 40), 64)), ('short', np.arange(70) * 300),
           ('one sample', np.array([-32768])), ('spikes', np.where(t % 97 == 0, 32767, -5))]
    sig = [(n, np.clip(np.round(s), -32768, 32767).astype(np.int32)) for n, s in sig]
    avx = lib.tf_avx2(-1)
    for name, s in sig:
        ref = python(MN.encode_game, s)
        for on in ((0, 1) if avx else (0,)):
            lib.tf_avx2(on); chk('encode_game %s, avx2 %d' % (name, on), np.array_equal(MN.encode_game(s), ref))
        chk('encode_fsb %s' % name, WC.ima_encode_fsb(s) == python(WC.ima_encode_fsb, s))
    chk('encode_fsb of many', WC.ima_encode_fsb_many([s for n, s in sig]) == python(WC.ima_encode_fsb_many, [s for n, s in sig]))
    b = rng.integers(0, 256, 36 * 300, dtype=np.uint8).tobytes()
    chk('decode_game random blocks', np.array_equal(MN.decode_game(b), python(MN.decode_game, b)))
    chk('decode_fsb random blocks', np.array_equal(AP.ima_decode_fsb(b), python(AP.ima_decode_fsb, b)))
    x, y = MN.decode_game(b), AP.ima_decode_fsb(b)
    chk('snr_db', MN.snr_db(x, y) == python(MN.snr_db, x, y) == MN.metrics(x, y)['snr_db'] and MN.snr_db(x, x) == float('inf'))
    for fmt, nm in ((0x1A200152, 'DXT1'), (0x1A200153, 'DXT3'), (0x1A200154, 'DXT5'), (0x1A200171, 'DXN'), (0x18280186, 'ARGB')):
        for w, h, mips, flags in ((256, 256, 8, 0), (128, 32, 0, 0), (64, 256, 6, 3), (20, 12, 0, 0), (32, 32, 5, 0x8003)):
            name, bdim, bpb = TC.XFMT[fmt & 63]
            n = TC.layout(w, h, mips + 1, bdim, bpb, 6 if flags & 0x8000 else 1)[1] * bpb
            raw = rng.integers(0, 256, n, dtype=np.uint8)
            if nm == 'DXN': raw[:n // 3 // 16 * 16] = np.tile(rng.integers(0, 256, 16, dtype=np.uint8), n // 3 // 16)
            d = TC.XHDR.pack(b'X360', fmt, 0, 0, w, h, 32 if nm == 'ARGB' else 0, mips, flags) + raw.tobytes()
            if TC.convert(d) != python(TC.convert, d): chk('texture %s %dx%d mips %d flags %x' % (nm, w, h, mips, flags), False)
    chk('textures: 5 formats, 5 shapes', True)
    e = []
    for f in (TC.convert, lambda q: python(TC.convert, q)):
        try: f(d[:len(d) // 2]); e.append(None)
        except ValueError as x: e.append(str(x))
    chk('a cut texture is refused with the same error', e[0] is not None and e[0] == e[1])
    raw = bytes(rng.integers(0, 9, 300000, dtype=np.uint8)); z = zlib.compress(raw, 9); o = np.zeros(300010, dtype=np.uint8)
    chk('inflate', inflate_into(b'xx' + z, 2, len(z), o, 5, 300000) and o[5:300005].tobytes() == raw and not o[:5].any() and not o[300005:].any())
    chk('inflate: wrong size and broken stream refused', not inflate_into(z, 0, len(z), o, 0, 299999)
        and not inflate_into(z, 0, len(z), o, 0, 300001) and not inflate_into(z[:200] + b'\xff' * 99 + z[299:], 0, len(z), o, 0, 300000))
    chk('deflate: zlib reads it back', all(zlib.decompress(deflate(r, lv)) == r for r in (raw, b'', b'a') for lv in (1, 6, 9)))
    print('selftest: %d / %d ok (avx2 %s)' % (sum(ok), len(ok), 'yes' if avx else 'no'))
    return all(ok)


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        sys.modules['trufast'] = sys.modules['__main__']
        sys.exit(0 if _selftest() else 1)
    print(__doc__); print('library: %s' % ('loaded' if lib else 'not found'))
