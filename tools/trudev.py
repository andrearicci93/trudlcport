#!/usr/bin/env python3
"""trudev.py - native kernels of the developer tools (tools/native/trudev.c, built by tools/native/build_dev.cmd).

  diff(old, new)    the bytes of bsdiff4.diff(old, new), several times faster and with a quarter of the memory (5 bytes per
                    byte of old instead of 16, and 128 MB); without the library: bsdiff4.diff itself

  python -I tools/trudev.py selftest [OLD NEW]...     random pairs (and files) against bsdiff4, byte by byte
"""
import ctypes, os, sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); ABI = 1


def _load():
    try: d = ctypes.CDLL(os.path.join(HERE, 'native', 'trudev.dll' if os.name == 'nt' else 'libtrudev.so'))
    except OSError: return None
    d.td_abi.restype = ctypes.c_int32
    if d.td_abi() != ABI: return None
    P, N = ctypes.c_void_p, ctypes.c_int64
    d.td_bsdiff.argtypes = [ctypes.c_char_p, N, ctypes.c_char_p, N, P, P, ctypes.POINTER(ctypes.POINTER(N)), N * 3]
    d.td_bsdiff.restype, d.td_free.argtypes, d.td_free.restype = ctypes.c_int32, [P], None
    return d


lib = None if os.environ.get('TRU_NO_NATIVE') else _load()


def blocks(old, new):
    """(control, diff, extra) as bsdiff4.core.diff gives them, or None (no library, or old is too large for it)"""
    old, new = bytes(old), bytes(new)
    if lib is None or len(old) > 0x7ffffff0: return None
    d, e = ctypes.create_string_buffer(len(new) + 1), ctypes.create_string_buffer(len(new) + 1)
    c, n = ctypes.POINTER(ctypes.c_int64)(), (ctypes.c_int64 * 3)()
    rc = lib.td_bsdiff(old, len(old), new, len(new), d, e, ctypes.byref(c), n)
    if rc == -1: raise MemoryError('trudev: diff of %d and %d bytes' % (len(old), len(new)))
    if rc: raise RuntimeError('trudev: td_bsdiff gave %d' % rc)
    try: ctl = b''.join((abs(v) | (1 << 63 if v < 0 else 0)).to_bytes(8, 'little') for v in c[:3 * n[0]])
    finally: lib.td_free(c)
    return ctl, ctypes.string_at(d, n[1]), ctypes.string_at(e, n[2])


def diff(old, new):
    import bz2, bsdiff4
    from bsdiff4.format import pack_header
    b = blocks(old, new)
    if b is None: return bsdiff4.diff(old, new)
    with ThreadPoolExecutor(3) as ex: c, d, e = ex.map(bz2.compress, b)
    return pack_header(len(c), len(d), len(b[1]) + len(b[2])) + c + d + e


def selftest(files):
    import random, bsdiff4
    if lib is None: print('FAIL the library is not there (tools/native/build_dev.cmd)'); return 1
    R = random.Random(5); bad = n = 0
    def blob(k, al): return bytes(R.choices(al, k=k))
    for _ in range(1500):
        al = R.choice([b'a', b'ab', b'\0\1\2', b'\0\xff', bytes(range(256))]); a = blob(R.choice([0, 1, 2, 3, 4, 5, 9, 40, 300]), al); b = bytearray(a)
        if R.random() < .3: b = bytearray(blob(R.choice([0, 1, 2, 3, 7, 60, 300]), al))
        for _ in range(R.randrange(6)):
            i, q = R.randrange(len(b) + 1), R.random()
            if q < .3: b[i:i] = blob(R.randrange(12), al)
            elif q < .6: del b[i:i + R.randrange(12)]
            elif q < .8 and a: j = R.randrange(len(a)); b[i:i] = a[j:j + R.randrange(60)]
            elif i < len(b): b[i] = R.choice(al)
        n += 1; bad += diff(a, bytes(b)) != bsdiff4.diff(a, bytes(b))
    print('%-4s %d random pairs, %d differ from bsdiff4' % ('FAIL' if bad else 'ok', n, bad))
    for o, w in zip(files[::2], files[1::2]):
        with open(o, 'rb') as f, open(w, 'rb') as g: a, b = f.read(), g.read()
        same = diff(a, b) == bsdiff4.diff(a, b); bad += not same; print('%-4s %s -> %s' % ('ok' if same else 'FAIL', o, w))
    return 1 if bad else 0


if __name__ == '__main__':
    if sys.argv[1:2] == ['selftest']: sys.exit(selftest(sys.argv[2:]))
    print(__doc__); sys.exit(2)
