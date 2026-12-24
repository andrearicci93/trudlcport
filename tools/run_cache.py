#!/usr/bin/env python3
"""run_cache.py - results shared by the worker processes of one installer run (scripts/install_dlc.py).

The DLC DRMs repeat the same Xbox sections many times (17 124 Waves are 2 037 different ones, 4 787 shader libraries 545),
so a conversion result is kept under a key made of its whole input: key(kind, bytes, ...) = md5. Every process appends
to a file of its own and reads the files of the others; there are no locks. Two processes that need the same result at the
same moment both make it (same bytes). The folder belongs to one run and is removed with it: nothing outlives a run, so no
result of another version of the code can come in.
Record: key 16, length u32, crc32 of the value, value. A record that is not complete yet (or fails its crc) is read
again later. Without open_dir() get() finds nothing and put() keeps nothing.

usage: python -I tools/run_cache.py --selftest
"""
import hashlib
import os
import struct
import sys
import zlib

HEAD = struct.Struct('<16sII')
_S = dict(dir=None, out=None, own=None, where={}, seen={}, **{'in': {}})


def open_dir(path):
    """share results in this folder (created); None: no cache"""
    for f in [_S['out'], *_S['in'].values()]:
        if f: f.close()
    _S.update(dir=path, out=None, own=None, where={}, seen={}, **{'in': {}})
    if path: os.makedirs(path, exist_ok=True)


def key(kind, *parts):
    h = hashlib.md5(kind.encode())
    for p in parts:
        b = p if isinstance(p, (bytes, bytearray, memoryview)) else repr(p).encode()
        h.update(struct.pack('<Q', len(b))); h.update(b)
    return h.digest()


def _scan():
    """index the new complete records of every file"""
    for n in os.listdir(_S['dir']):
        p = os.path.join(_S['dir'], n); pos = _S['seen'].get(n, 0)
        if os.path.getsize(p) <= pos: continue
        with open(p, 'rb') as f:
            end = f.seek(0, 2)
            while pos + HEAD.size <= end:
                f.seek(pos); k, size, crc = HEAD.unpack(f.read(HEAD.size))
                if pos + HEAD.size + size > end or k == bytes(16): break
                _S['where'].setdefault(k, (p, pos + HEAD.size, size, crc)); pos += HEAD.size + size
        _S['seen'][n] = pos


def get(k):
    """the value kept under k, or None"""
    if not _S['dir']: return None
    if k not in _S['where']: _scan()
    w = _S['where'].get(k)
    if w is None: return None
    if w[0] not in _S['in']: _S['in'][w[0]] = open(w[0], 'rb')
    f = _S['in'][w[0]]; f.seek(w[1]); v = f.read(w[2])
    return v if len(v) == w[2] and zlib.crc32(v) == w[3] else None


def put(k, value):
    if not _S['dir']: return
    if _S['out'] is None:
        _S['own'] = os.path.join(_S['dir'], '%d.bin' % os.getpid()); _S['out'] = open(_S['own'], 'ab')
    _S['out'].write(HEAD.pack(k, len(value), zlib.crc32(value)) + value); _S['out'].flush()


def _child(a):
    d, i = a; open_dir(d); n = 0
    for j in range(60):
        k = key('t', j); v = get(k)
        if v is None: put(k, bytes([j]) * (j * 997)); n += 1
        elif v != bytes([j]) * (j * 997): return -1
    return n


def _selftest():
    import tempfile
    from concurrent.futures import ProcessPoolExecutor
    ok = []
    def chk(name, cond): ok.append(bool(cond)); print('%-4s %s' % ('ok' if cond else 'FAIL', name))
    chk('no folder: nothing kept', get(key('a')) is None and put(key('a'), b'x') is None and get(key('a')) is None)
    chk('keys: kind, parts and their borders count', len({key('a', b'bc'), key('ab', b'c'), key('a', b'b', b'c'), key('a', b'bc', 1)}) == 4)
    with tempfile.TemporaryDirectory() as d:
        open_dir(d); put(key('a'), b'x' * 9); put(key('b'), b'')
        chk('own results', get(key('a')) == b'x' * 9 and get(key('b')) == b'' and get(key('c')) is None)
        with open(os.path.join(d, 'other.bin'), 'wb') as f: f.write(HEAD.pack(key('c'), 5, zlib.crc32(b'hello')) + b'he')
        chk('an unfinished record is not read', get(key('c')) is None)
        with open(os.path.join(d, 'other.bin'), 'ab') as f: f.write(b'llo')
        chk('and is read once complete', get(key('c')) == b'hello')
        with open(os.path.join(d, 'bad.bin'), 'wb') as f: f.write(HEAD.pack(key('d'), 5, 1) + b'hello')
        chk('a wrong crc is not used', get(key('d')) is None)
        open_dir(None)
    with tempfile.TemporaryDirectory() as d, ProcessPoolExecutor(4) as ex:
        r = list(ex.map(_child, [(d, i) for i in range(12)]))
        chk('4 processes: right values, made %d times for 60 results' % sum(r), min(r) >= 0 and sum(r) >= 60)
    print('selftest: %d / %d ok' % (sum(ok), len(ok)))
    return all(ok)


if __name__ == '__main__':
    if '--selftest' in sys.argv: sys.exit(0 if _selftest() else 1)
    print(__doc__)
