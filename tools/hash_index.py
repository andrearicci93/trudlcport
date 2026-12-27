"""Finds one key in the compact word-class tables (work/generic/*_slim.npz, mask_best.npz: millions of sorted 64-bit key hashes).

numpy.searchsorted for a single value costs about 5 us, most of it the call itself, and a costume needs millions of them. Here the first
16 bits of the hash give the few places where the key can be, bisect does the rest.
usage: python -I tools/hash_index.py      self test: the same answers as numpy.searchsorted on made-up tables
"""
import hashlib
import sys
from bisect import bisect_left

import numpy as np


def key_hash(key):
    return int.from_bytes(hashlib.blake2b(repr(key).encode(), digest_size=8).digest(), 'little')


class HashIndex:
    """h: sorted uint64 hashes, c: the code of each one"""
    def __init__(self, h, c):
        h, c = np.ascontiguousarray(h, dtype=np.uint64), np.ascontiguousarray(c)
        self.h, self.c = memoryview(h), memoryview(c)
        self.start = np.searchsorted(h, np.arange(1 << 16, dtype=np.uint64) << np.uint64(48)).tolist() + [len(h)]

    def at(self, hv):
        """the code of the hash hv, None when it is not in the table"""
        top = hv >> 48
        end = self.start[top + 1]
        i = bisect_left(self.h, hv, self.start[top], end)
        return self.c[i] if i < end and self.h[i] == hv else None

    def code(self, key):
        return self.at(key_hash(key))


def selftest():
    rng = np.random.default_rng(1)
    edge = [0, 1, (1 << 48) - 1, 1 << 48, (1 << 64) - 1]
    for n in (0, 1, 7, 5000, 200000):
        h = np.unique(np.concatenate([rng.integers(0, 1 << 64, n, dtype=np.uint64), np.array(edge if n else [], np.uint64)]))
        c = np.arange(len(h), dtype=np.uint32)
        index = HashIndex(h, c)
        for hv in h[:: max(1, len(h) // 3000)].tolist() + rng.integers(0, 1 << 64, 3000, dtype=np.uint64).tolist() + edge:
            i = int(np.searchsorted(h, np.uint64(hv)))
            if index.at(hv) != (int(c[i]) if i < len(h) and int(h[i]) == hv else None):
                print('FAIL', n, hv)
                return 1
    print('hash_index: the same as numpy.searchsorted')
    return 0


if __name__ == '__main__':
    sys.exit(selftest())
