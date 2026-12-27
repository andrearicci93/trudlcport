import os, zlib
from bigfile import read_index
import zblocks
ALIGN = 0x7FF00000
_IDX = {}      # {(path, endian): (size, mtime, index, {hash: records})}: one reading of an archive's index per process


def _index(path, endian):
    st = os.stat(path); k = (os.path.abspath(path), endian); c = _IDX.get(k)
    if c is None or c[:2] != (st.st_size, st.st_mtime_ns):
        idx = read_index(path, endian); by = {}
        for r in idx: by.setdefault(r['hash'], []).append(r)
        c = _IDX[k] = (st.st_size, st.st_mtime_ns, idx, by)
    return c[2:]


class Archive:
    """a bigfile / patch / pack archive; .idx (shared by every Archive of the same file: read only) lists its entries"""
    def __init__(self, path, endian, align=ALIGN):
        self.path, self.align = path, align
        self.idx, self._by = _index(path, endian)
        self.base, ext = os.path.splitext(path)
    def read(self, r):
        pos = r['offset'] << 11
        part, off = divmod(pos, self.align) if self.path.endswith('.000') else (0, pos)
        p = f'{self.base}.{part:03d}' if self.path.endswith('.000') else self.path
        with open(p, 'rb') as f:
            f.seek(off)
            if r['clen'] > 0: return zblocks.inflate(f.read(r['clen']), r['size'])
            return f.read(r['size'])
    def find(self, h, spec=None):
        return [r for r in self._by.get(h, ()) if spec is None or r['spec'] == spec]
