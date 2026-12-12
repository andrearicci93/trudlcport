"""pelib.py - tiny PE helper for the fixed-base tru.exe (VA <-> file offset, section list, call/jmp rel32 scan)."""
import struct
class PE:
    def __init__(self, path=None, data=None):
        self.d = bytearray(open(path, 'rb').read()) if data is None else data
        d = self.d
        pe = struct.unpack_from('<I', d, 0x3c)[0]; ns = struct.unpack_from('<H', d, pe + 6)[0]; so = struct.unpack_from('<H', d, pe + 20)[0]
        self.ib = struct.unpack_from('<I', d, pe + 0x34)[0]
        self.secs = []
        for i in range(ns):
            e = pe + 24 + so + 40 * i
            name = bytes(d[e:e + 8]).rstrip(b'\0').decode('latin-1')
            vs, va, rs, ro = struct.unpack_from('<IIII', d, e + 8); ch = struct.unpack_from('<I', d, e + 36)[0]
            self.secs.append((name, self.ib + va, vs, rs, ro, ch))
    def off(self, va):
        for n, a, vs, rs, ro, ch in self.secs:
            if a <= va < a + max(vs, rs):
                return ro + va - a if va - a < rs else None
    def va(self, off):
        for n, a, vs, rs, ro, ch in self.secs:
            if ro <= off < ro + rs: return a + off - ro
    def sec(self, va):
        for s in self.secs:
            if s[1] <= va < s[1] + max(s[2], s[3]): return s
    def read(self, va, n): o = self.off(va); return bytes(self.d[o:o + n])
    def u32(self, va): return struct.unpack('<I', self.read(va, 4))[0]
    def rel32_refs(self, target, lo=None, hi=None):
        """call (e8) / jmp (e9) / jcc (0f 8x) rel32 sites whose target is in [target, hi) (hi default target+1), executable sections only."""
        hi = hi or target + 1; out = []
        for n, a, vs, rs, ro, ch in self.secs:
            if not ch & 0x20000000: continue
            d = self.d
            for o in range(ro, ro + rs - 5):
                b = d[o]
                if b in (0xe8, 0xe9):
                    t = a + (o - ro) + 5 + struct.unpack_from('<i', d, o + 1)[0]
                    if target <= t < hi: out.append((a + o - ro, b, t))
                elif b == 0x0f and 0x80 <= d[o + 1] <= 0x8f and o + 6 <= ro + rs:
                    t = a + (o - ro) + 6 + struct.unpack_from('<i', d, o + 2)[0]
                    if target <= t < hi: out.append((a + o - ro, d[o + 1], t))
        return out
    def abs_refs(self, lo, hi):
        """any aligned-or-not u32 in the file with value in [lo, hi)."""
        out = []; d = bytes(self.d)
        for o in range(0, len(d) - 3):
            v = struct.unpack_from('<I', d, o)[0]
            if lo <= v < hi: out.append(o)
        return out
