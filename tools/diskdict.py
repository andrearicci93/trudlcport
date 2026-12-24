#!/usr/bin/env python3
"""diskdict.py - keep a Python object in one file so that its big dicts stay there: dump(obj, path), load(path).

Inside the object every dict with at least MIN entries that holds more than numbers and strings comes back as a DiskDict:
the same keys in the same order, each value read (unpickled) from the mapped file when it is asked for. work/generic/
store.pkl (195 MB) and pairs.pkl (1.4 GB) are read whole by tools that need a few entries, or one entry after the other;
from here they cost the memory of their keys, and processes share the mapped file. A DiskDict is read-only, and two reads
of a key give two equal objects, not the same one.

  python -I tools/diskdict.py selftest
"""
import array, collections.abc, io, mmap, os, pickle, struct, sys
MAGIC, MIN = b'DDICT1\0\0', 200


def plain(v): return v is None or isinstance(v, (str, bytes, int, float))


class DiskDict(collections.abc.Mapping):
    __slots__ = ('_m', '_i', '_o')

    def __init__(self, m, keys, offsets): self._m, self._i, self._o = m, dict(zip(keys, range(len(keys)))), offsets

    def _at(self, i): return pickle.loads(self._m[self._o[i]:self._o[i + 1]])
    def __getitem__(self, k): return self._at(self._i[k])
    def __contains__(self, k): return k in self._i
    def __iter__(self): return iter(self._i)
    def __len__(self): return len(self._i)
    def __repr__(self): return '<DiskDict, %d entries>' % len(self)

    def get(self, k, default=None):
        i = self._i.get(k)
        return default if i is None else self._at(i)


def dump(obj, path):
    """write obj to path (through path + '.tmp', so that a reader never sees half a file)"""
    with open(path + '.tmp', 'wb') as f:
        f.write(MAGIC); seen, index = {}, []
        class P(pickle.Pickler):
            def persistent_id(self, o):
                if type(o) is not dict or len(o) < MIN or all(plain(v) for v in o.values()): return None
                if id(o) not in seen:
                    off = array.array('Q', [f.tell()])
                    for v in o.values(): pickle.dump(v, f, 4); off.append(f.tell())
                    seen[id(o)] = len(index); index.append((list(o), off.tobytes()))
                return seen[id(o)]
        b = io.BytesIO(); P(b, 4).dump(obj); at = f.tell()
        pickle.dump((b.getvalue(), index), f, 4); f.write(struct.pack('<Q', at))
    os.replace(path + '.tmp', path)


class _Stream(pickle._Unpickler):
    """Unpickler of one dict of pairs of pairs {key: ((a, b), (c, d))}, where a .. d are no tuples, that hands every value to `out` as soon as it is complete and keeps in
    its place what `out` returns, so that a file of 1.4 GB is converted in the memory of its largest entry. The table of
    earlier objects, which would hold everything, keeps the place in the file of long byte strings and forgets the
    containers of the entries that are done (one used again in a later entry is an error, not a wrong result)"""
    dispatch = dict(pickle._Unpickler.dispatch)

    def __init__(self, m, out):
        super().__init__(m); self.m, self.out, self.done = m, out, 0

    def _ends(self):                                     # the file is read directly: a frame is only a length
        self.read, self.readline = self.m.read, self.m.readline

    def load_proto(self): pickle._Unpickler.load_proto(self); self._ends()
    def load_frame(self): self.read(8)

    def load_tuple2(self):
        self.stack[-2:] = [(self.stack[-2], self.stack[-1])]
        if len(self.metastack) == 1 and all(type(q) is tuple for q in self.stack[-1]):      # (a, b) of a pair of pairs
            self.stack[-1] = self.out(self.stack[-1])
            for i in range(self.done, len(self.memo)):
                v = self.memo[i]
                if isinstance(v, (dict, list)) or type(v) is tuple and not all(map(plain, v)): self.memo[i] = _Stream
            self.done = len(self.memo)

    def _bytes(self, n):                                 # its end is noted here: a frame may start before MEMOIZE
        self.stack.append(self.m.read(n)); self.end = self.m.tell()

    def load_short_binbytes(self): self._bytes(self.read(1)[0])
    def load_binbytes(self): self._bytes(int.from_bytes(self.read(4), 'little'))
    def load_binbytes8(self): self._bytes(int.from_bytes(self.read(8), 'little'))

    def load_memoize(self):
        v = self.stack[-1]
        if type(v) is bytes and len(v) >= 64: v = slice(self.end - len(v), self.end)
        self.memo[len(self.memo)] = v

    def _get(self, i):
        v = self.memo[i]
        if v is _Stream: raise ValueError('an entry shares an object with an earlier one')
        self.stack.append(self.m[v] if type(v) is slice else v)

    def load_binget(self): self._get(self.read(1)[0])
    def load_long_binget(self): self._get(int.from_bytes(self.read(4), 'little'))
    for op, fn in ((pickle.PROTO, load_proto), (pickle.FRAME, load_frame), (pickle.TUPLE2, load_tuple2), (pickle.MEMOIZE, load_memoize),
                   (pickle.SHORT_BINBYTES, load_short_binbytes), (pickle.BINBYTES, load_binbytes), (pickle.BINBYTES8, load_binbytes8),
                   (pickle.BINGET, load_binget), (pickle.LONG_BINGET, load_long_binget)): dispatch[op[0]] = fn


def convert(src, path):
    """dump(the dict of pairs of pairs pickled in src (protocol 4 or later), path) without holding it in memory"""
    with open(src, 'rb') as g, open(path + '.tmp', 'wb') as f:
        f.write(MAGIC); off = array.array('Q', [f.tell()]); m = mmap.mmap(g.fileno(), 0, access=mmap.ACCESS_READ)
        def out(v): pickle.dump(v, f, 4); off.append(f.tell()); return len(off) - 2
        d = _Stream(m, out).load(); m.close()
        if list(d.values()) != list(range(len(off) - 1)): raise ValueError('%s: not a dict of pairs of pairs' % src)
        class P(pickle.Pickler):
            def persistent_id(self, o): return 0 if o is d else None
        b = io.BytesIO(); P(b, 4).dump(d); at = f.tell()
        pickle.dump((b.getvalue(), [(list(d), off.tobytes())]), f, 4); f.write(struct.pack('<Q', at))
    os.replace(path + '.tmp', path)


def load(path):
    with open(path, 'rb') as f: m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    if m[:8] != MAGIC: raise ValueError('%s: not a file of diskdict.dump' % path)
    body, index = pickle.loads(m[struct.unpack('<Q', m[-8:])[0]:-8])
    dicts = [DiskDict(m, k, array.array('Q', o)) for k, o in index]
    class U(pickle.Unpickler):
        def persistent_load(self, n): return dicts[n]
    return U(io.BytesIO(body)).load()


def same(a, b):
    """a == b where either may hold DiskDicts"""
    if isinstance(a, (dict, DiskDict)) and isinstance(b, (dict, DiskDict)):
        return len(a) == len(b) and all(x == y and same(a[x], b[y]) for x, y in zip(a, b))
    return a == b


def selftest():
    import tempfile
    ok = []
    def chk(n, c): ok.append(bool(c)); print('%-4s %s' % ('ok' if c else 'FAIL', n))
    big = {(7, i): dict(data=bytes([i % 256]) * i, ext=[(1, i)]) for i in range(1000)}
    obj = dict(a=big, b=big, small={1: [2]}, flat={i: i for i in range(5000)})
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, 'x'); dump(obj, p); r = load(p)
        chk('equal, with the order of the keys', same(obj, r) and list(r['a']) == list(big))
        chk('only the big dict of objects stays in the file', [type(r[k]) for k in obj] == [DiskDict, DiskDict, dict, dict])
        chk('one dict used twice stays one', r['a'] is r['b'])
        chk('get, in, len, missing key', r['a'].get((7, 3)) == big[7, 3] and r['a'].get(1) is None and (7, 1000) not in r['a'] and len(r['a']) == 1000)
        try: r['a'][1]; chk('a missing key is a KeyError', False)
        except KeyError: chk('a missing key is a KeyError', True)
        big[7, 5]['ext'] = 0; chk('same() sees one changed value', not same(obj, r)); del big[7, 5]; chk('and a missing key', not same(obj, r))
        dump(big, p + '2'); q = load(p + '2'); chk('the object itself can be the dict', type(q) is DiskDict and same(big, q))
        name, blob = 'n' * 5, bytes(range(256)) * 300
        pairs = {'d%d' % i: (({'ver': i}, [dict(data=blob[:i * 40], rel=blob, t=name), (1, 2)]), ({'ver': 2}, [])) for i in range(2500)}
        with open(p + '3', 'wb') as f: pickle.dump(pairs, f, 5)
        convert(p + '3', p + '4'); w = load(p + '4'); chk('convert gives the same without loading it', type(w) is DiskDict and same(pairs, w))
        x = [1]; pairs['last'] = ((x, 1), (1, 1)); pairs['more'] = ((x, 2), (1, 1))
        with open(p + '3', 'wb') as f: pickle.dump(pairs, f, 5)
        try: convert(p + '3', p + '5'); chk('an object shared between entries is refused', False)
        except ValueError: chk('an object shared between entries is refused', True)
        for x in (r['a'], q, w): x._m.close()
    print('selftest: %d / %d ok' % (sum(ok), len(ok)))
    return 0 if all(ok) else 1


if __name__ == '__main__':
    if sys.argv[1:] == ['selftest']: sys.exit(selftest())
    print(__doc__); sys.exit(2)
