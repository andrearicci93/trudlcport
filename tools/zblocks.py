"""zblocks.py - zlib blocks of the game files on a few threads: a DRM container is a row of 256 KB zlib streams that do not
depend on each other, and both zlib and the native library work without the GIL.

  inflate(src, size)              zlib.decompress(src), the decoded size being known
  inflate_blocks(src, blocks)     the blocks [(offset, length, decoded size or None for a stored block)] of src, joined
  compress_blocks(blocks, level)  [zlib.compress(b, level) for b in blocks]: zlib itself, so the same bytes

Decoding uses libdeflate when tools/trufast.py (issue #180, the native installer) is there with its library, else zlib.
TRU_THREADS: number of threads (default: one per CPU).
"""
import importlib.util, os, threading, zlib
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
THREADS = max(1, int(os.environ.get('TRU_THREADS') or os.cpu_count() or 1))
_POOL, _LOCK, _FAST = None, threading.Lock(), []


def _fast():
    """trufast.inflate_into when its library is loaded, else None"""
    if not _FAST:
        p = os.path.join(HERE, 'trufast.py'); f = None
        if os.path.isfile(p) and not os.environ.get('TRU_NO_NATIVE'):
            s = importlib.util.spec_from_file_location('trufast', p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
            if getattr(m, 'lib', None) is not None and hasattr(m, 'inflate_into'): f = m.inflate_into
        _FAST.append(f)
    return _FAST[0]


def _map(f, items):
    """list(map(f, items)), on the threads when there is more than one item"""
    global _POOL
    if THREADS < 2 or len(items) < 2: return list(map(f, items))
    with _LOCK:
        if _POOL is None:
            from concurrent.futures import ThreadPoolExecutor
            _POOL = ThreadPoolExecutor(THREADS)
    return list(_POOL.map(f, items))


def inflate(src, size):
    f = _fast()
    if f and size > 0:
        out = np.empty(size, dtype=np.uint8)
        if f(np.frombuffer(src, dtype=np.uint8), 0, len(src), out, 0, size): return out.tobytes()
    return zlib.decompress(src)


def inflate_blocks(src, blocks):
    def slow(b): return src[b[0]:b[0] + b[1]] if b[2] is None else zlib.decompress(src[b[0]:b[0] + b[1]])
    f = _fast(); size = sum(n if u is None else u for _, n, u in blocks)
    if not f or not size: return b''.join(_map(slow, blocks))
    out = np.empty(size, dtype=np.uint8); buf = np.frombuffer(src, dtype=np.uint8); jobs = []; at = 0
    for o, n, u in blocks:
        if u is None: out[at:at + n] = buf[o:o + n]; at += n
        else: jobs.append((o, n, at, u)); at += u
    if all(_map(lambda j: f(buf, j[0], j[1], out, j[2], j[3]), jobs)): return out.tobytes()
    return b''.join(_map(slow, blocks))              # a block the library refuses, or of another size than stated


def compress_blocks(blocks, level): return _map(lambda b: zlib.compress(b, level), blocks)
