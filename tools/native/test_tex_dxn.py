#!/usr/bin/env python3
"""test_tex_dxn.py - the native DXN -> DXT5 encoder (tools/native/tex_dxn.c) gives the bytes of the numpy code.

usage:  python -I tools/native/test_tex_dxn.py [--blocks N] [--lib PATH]

  red        nine kinds of random / extreme red blocks (uniform, flat, all 0, all 255, 0/255 only, narrow around 128,
             250..255, 0..5, ramp; N uniform ones, default 20000): tex_red_blocks = tex_convert._encode_red_numpy
  dxn        random DXN blocks (both BC4 modes, a0 == a1, extreme endpoints): tex_dxn_blocks = _dxn_to_dxt5_numpy, and
             the public encode_red_color_block / dxn_to_dxt5 (the path the installer takes) = numpy
  textures   synthetic Xbox DXN texture sections (2D with mips and a packed mip tail, odd sizes, a cubemap) through
             tex_convert.convert native = numpy
  threads    4 threads native = numpy (the library has no global state)
  fallback   TEX_NATIVE=0, a missing library, a file that is no library (and with --wrong-abi-lib a build of another
             ABI version): numpy with a reason, the same bytes; runs without a library too
No game data: every input is generated here. Without a loadable library (none next to tex_convert.py or in tools/, no
--lib / TEX_NATIVE_LIB) the native cases are reported as SKIPPED and only the fallback runs. Exit 1 when any case
differs. Build the library first: python tools/native/build_tex_dxn.py
"""
import argparse
import hashlib
import os
import struct
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def md5(*arrays):
    h = hashlib.md5()
    for a in arrays:
        h.update(a if isinstance(a, bytes) else a.tobytes())
    return h.hexdigest()


class Result:
    def __init__(self):
        self.passed = self.failed = 0

    def check(self, same, text, digest=''):
        print('%s %s%s' % ('ok  ' if same else 'FAIL', text, '  md5 ' + digest if digest else ''), flush=True)
        if same:
            self.passed += 1
        else:
            self.failed += 1


def red_inputs(np, n):
    """the nine kinds of red blocks of the check, uint8 [*, 16]"""
    rng = np.random.default_rng(20261221)
    parts = [rng.integers(0, 256, (n, 16)), np.repeat(rng.integers(0, 256, (2000, 1)), 16, 1),
             np.zeros((10, 16), int), np.full((10, 16), 255), rng.choice([0, 255], (2000, 16)),
             np.clip(rng.normal(128, 3, (n, 16)), 0, 255), rng.integers(250, 256, (2000, 16)),
             rng.integers(0, 6, (2000, 16)), np.tile(np.arange(16) * 17, (10, 1))]
    return np.concatenate([p.astype(np.uint8) for p in parts])


def dxn_inputs(np, n):
    """random DXN blocks uint8 [*, 16]: uniform bytes (both BC4 modes), a0 == a1, a0 < a1, endpoints 0 / 255"""
    rng = np.random.default_rng(20261222)
    blk = rng.integers(0, 256, (n, 16)).astype(np.uint8)
    q = n // 4
    blk[:q, 1] = blk[:q, 0]                                   # a0 == a1 (6-value mode, constant palette ends)
    lo, hi = np.minimum(blk[q:2 * q, 0], blk[q:2 * q, 1]), np.maximum(blk[q:2 * q, 0], blk[q:2 * q, 1])
    blk[q:2 * q, 0], blk[q:2 * q, 1] = lo, hi                 # a0 <= a1 (6-value mode with 0 and 255)
    blk[2 * q:2 * q + 50, 0], blk[2 * q:2 * q + 50, 1] = 255, 0
    blk[2 * q + 50:2 * q + 100, 0], blk[2 * q + 50:2 * q + 100, 1] = 0, 255
    return blk


def timed(fn, *a):
    t0 = time.perf_counter()
    out = fn(*a)
    return out, time.perf_counter() - t0


def case_red(TC, r, n):
    np = TC.np
    x = red_inputs(np, n)
    a, ta = timed(TC._encode_red_numpy, x)
    b, tb = timed(TC._native_call, 0, x, 8)
    r.check(b is not None and np.array_equal(a, b), 'red %d blocks (9 kinds): native %.3f s = numpy %.2f s' % (
        len(x), tb, ta), md5(a))


def case_dxn(TC, r, n):
    np = TC.np
    x = dxn_inputs(np, n)
    a, ta = timed(TC._dxn_to_dxt5_numpy, x)
    b, tb = timed(TC._native_call, 1, x, 16)
    r.check(b is not None and np.array_equal(a, b), 'dxn %d blocks: tex_dxn_blocks %.3f s = numpy %.2f s' % (
        len(x), tb, ta), md5(a))
    c = TC.dxn_to_dxt5(x)
    red = TC.decode_bc4(x[:, :8])
    d = TC.encode_red_color_block(red)
    same = np.array_equal(a, c) and np.array_equal(d, TC._encode_red_numpy(red))
    r.check(same, 'dxn %d blocks: public dxn_to_dxt5 / encode_red_color_block (native on) = numpy' % len(x), md5(c, d))
    view = x[::2]                                             # a non-contiguous view, as untile_level never gives
    r.check(np.array_equal(TC.dxn_to_dxt5(view), TC._dxn_to_dxt5_numpy(view)), 'dxn strided view = numpy')
    empty = np.zeros((0, 16), np.uint8)
    r.check(TC.dxn_to_dxt5(empty).shape == (0, 16) and TC.encode_red_color_block(empty).shape == (0, 8),
            'empty input: shapes (0, 16) / (0, 8)')


def xbox_dxn_section(TC, np, w, h, mips, cube, seed):
    """a synthetic tiled Xbox DXN texture section (header + random GPU data of the right size)"""
    faces = 6 if cube else 1
    _, total = TC.layout(w, h, mips + 1, 4, 16, faces)
    data = np.random.default_rng(seed).integers(0, 256, total * 16).astype(np.uint8).tobytes()
    hdr = TC.XHDR.pack(b'X360', 0x1A200171, 0, 0, w, h, 0, mips, 0x8000 if cube else 0x0003)
    return hdr + data


def convert_both(TC, sec):
    TC.use_native(True)
    a = TC.convert(sec)
    TC.use_native(False)
    b = TC.convert(sec)
    TC.use_native(True)
    return a, b


def case_textures(TC, r):
    np = TC.np
    for w, h, mips, cube in ((256, 128, 8, False), (512, 512, 9, False), (100, 36, 3, False), (64, 64, 6, True),
                             (1024, 64, 0, False)):
        sec = xbox_dxn_section(TC, np, w, h, mips, cube, w * 7 + h)
        (a, b), t = timed(convert_both, TC, sec)
        fmt = struct.unpack_from('<I', a, 4)[0]
        r.check(a == b and fmt == TC.FOURCC['DXT5'], 'texture %dx%d mips %d%s: convert native = numpy (%d bytes, '
                '%.2f s both)' % (w, h, mips, ' cube' if cube else '', len(a), t), md5(a))


def case_threads(TC, r, n):
    np = TC.np
    chunks = [dxn_inputs(np, n // 4 + k) for k in range(8)]
    with ThreadPoolExecutor(max_workers=4) as ex:
        nat = list(ex.map(lambda c: TC._native_call(1, c, 16), chunks))
    ref = [TC._dxn_to_dxt5_numpy(c) for c in chunks]
    r.check(all(x is not None and np.array_equal(x, y) for x, y in zip(nat, ref)),
            'threads: 8 chunks in 4 threads native = numpy', md5(*ref))


def case_fallback(TC, r, wrong_abi=None):
    """numpy with a reason whenever the library cannot be used; the bytes stay those of numpy"""
    np = TC.np
    x = dxn_inputs(np, 500)
    ref = TC._dxn_to_dxt5_numpy(x)
    saved = {k: os.environ.get(k) for k in ('TEX_NATIVE', 'TEX_NATIVE_LIB')}
    cases = [('TEX_NATIVE=0', dict(TEX_NATIVE='0'), 'TEX_NATIVE=0'),
             ('missing library', dict(TEX_NATIVE_LIB=os.path.join(HERE, 'no_such_tex_dxn.lib')), 'no library at'),
             ('not a library', dict(TEX_NATIVE_LIB=os.path.join(HERE, 'tex_dxn.c')), 'library not loadable')]
    if wrong_abi:
        cases.append(('other ABI', dict(TEX_NATIVE_LIB=os.path.abspath(wrong_abi)), 'this file needs %d' % TC.NATIVE_ABI))
    try:
        for name, env, reason in cases:
            for k in saved:
                os.environ.pop(k, None)
            os.environ.update(env)
            on = TC.use_native(True)
            line = TC.native_line()
            same = np.array_equal(TC.dxn_to_dxt5(x), ref)
            r.check(not on and same and reason in line and line.startswith('texture encoder: numpy ('),
                    'fallback %s: %s' % (name, line))
    finally:
        for k, v in saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
        TC.use_native(True)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--blocks', type=int, default=20000)
    ap.add_argument('--lib', help='the library to test (default: TEX_NATIVE_LIB, else next to tex_convert.py)')
    ap.add_argument('--wrong-abi-lib', help='a build with another TEX_DXN_ABI (fallback case; build_tex_dxn.py --test)')
    a = ap.parse_args(argv)
    if a.lib:
        os.environ['TEX_NATIVE_LIB'] = os.path.abspath(a.lib)
    for k in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
        os.environ.setdefault(k, '1')
    import tex_convert as TC
    print('numpy %s, python %s, %s' % (TC.np.__version__, sys.version.split()[0], sys.platform), flush=True)
    print(TC.native_line(), flush=True)
    r = Result()
    if TC.native_lib() is None:
        print('SKIPPED native cases: no native library (%s); the numpy encoder is the only one here' %
              TC.native_info()['reason'], flush=True)
    else:
        case_red(TC, r, a.blocks)
        case_dxn(TC, r, a.blocks)
        case_textures(TC, r)
        case_threads(TC, r, a.blocks)
    case_fallback(TC, r, a.wrong_abi_lib)
    print('test_tex_dxn: %d passed, %d failed' % (r.passed, r.failed))
    return 1 if r.failed else 0


if __name__ == '__main__':
    sys.exit(main())
