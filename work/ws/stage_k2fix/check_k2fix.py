"""check_k2fix.py [IN42.exe] NEW.exe [--tu TU_IMAGE]  - offline static gate of stage 43 `k2fix` (patch_k2fix.py), capstone only.

Checks:
  G1  (with IN42) input md5 = stage 42 c0730dfb; NEW and IN42 have the same size and differ only in the 4 bytes of K2
      (file 0x6279b4); the manifest NEW.json, when present, names the same output md5
  G2  NEW: K2 .tuext 0x123d9b4 = 0x43ed099a = 474.075; K1 0x123d9b0 = 0x423da148 = 47.4075 (unchanged)
  G3  the S7d site 0x707fc8 is `jmp stub` + 2 x nop; capstone decodes the stub up to its first ret / jmp without gaps and
      finds exactly one read of K2, `subss xmm2, dword ptr [0x123d9b4]`, behind `cmp eax, 0x16` (markup type 22)
  G4  K2 has exactly one reference in the whole file (that subss); K1 has two (S7d / S7e)
  G5  (TU image, flat, base 0x82000000: --tu, else env TRU_TU_IMAGE, else work/xbox_exe/tru_patched.bin of the checkout,
      looked up from the script's folder upwards)
      0x823fddc4 / 8 = `lis r9, -0x7df8; lfs f0, -0x1a54(r9)`, the signed address 0x8207e5ac holds 0x43ed099a (474.075);
      0x823fde04 / 8 = `fsubs f12, f13, f0; stfs f12, 0xa8(r1)`; the unsigned misread 0x8208e5ac holds 0x40018d08
      (2.024233, the old value). Without an image G5 is reported SKIP (not PASS).
Sanity: on the stage 42 exe (NEW = IN42) G1 and G2 FAIL on K2; on the stage 43 exe all PASS.
Usage (from the repository root): python -I -B work/ws/stage_k2fix/check_k2fix.py IN42.exe NEW.exe [--tu IMAGE]
Exit 0 = all PASS (SKIP allowed), 1 = a FAIL, 2 = usage."""
import hashlib
import json
import os
import struct
import sys

import capstone

IN_MD5 = 'c0730dfb0d935923576b699aead53b61'
IB = 0x400000
K1_VA, K1_BITS = 0x123d9b0, 0x423da148
K2_VA, K2_OLD, K2_NEW, K2_OFF = 0x123d9b4, 0x40018d08, 0x43ed099a, 0x6279b4
S7D_SITE = 0x707fc8
TU_BASE = 0x82000000


def default_tu():
    """work/xbox_exe/tru_patched.bin of the first folder above this script that has one (the checkout, also from a
    rebuild/src copy)"""
    p = os.path.dirname(os.path.abspath(__file__))
    while True:
        c = os.path.join(p, 'work', 'xbox_exe', 'tru_patched.bin')
        if os.path.exists(c): return c
        q = os.path.dirname(p)
        if q == p: return None
        p = q

results = []


def rep(ok, name, detail=''):
    if ok is None:
        print('SKIP %s %s' % (name, detail)); return
    results.append(bool(ok))
    print('%s %s %s' % ('PASS' if ok else 'FAIL', name, detail))


def f32(bits): return struct.unpack('<f', struct.pack('<I', bits))[0]


class PE:
    def __init__(self, d):
        self.d = d
        pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]
        optsz = struct.unpack_from('<H', d, pe + 20)[0]; s0 = pe + 24 + optsz
        self.secs = []
        for i in range(nsec):
            o = s0 + 40 * i; vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8)
            self.secs.append((d[o:o + 8].rstrip(b'\0').decode('latin1'), IB + rva, max(vs, rs), rp, rs))

    def off(self, va):
        for _n, a, n, rp, rs in self.secs:
            if a <= va < a + n and va - a < rs: return rp + va - a
        return None

    def sec(self, va):
        for nm, a, n, _rp, _rs in self.secs:
            if a <= va < a + n: return nm
        return None

    def rd(self, va, n):
        o = self.off(va); return None if o is None else bytes(self.d[o:o + n])

    def u32(self, va):
        b = self.rd(va, 4); return None if b is None or len(b) < 4 else struct.unpack('<I', b)[0]


def refs(d, va):
    r, h = struct.pack('<I', va), []
    p = d.find(r)
    while p >= 0: h.append(p); p = d.find(r, p + 1)
    return h


def check_exe(new, pe):
    k1, k2 = pe.u32(K1_VA), pe.u32(K2_VA)
    rep(pe.sec(K2_VA) == '.tuext' and pe.off(K2_VA) == K2_OFF, 'G2 K2 location', '%s file %s' % (pe.sec(K2_VA), hex(pe.off(K2_VA) or 0)))
    rep(k2 == K2_NEW, 'G2 K2 value', '0x%08x = %.6f (want 0x%08x = 474.075%s)' % (
        k2 or 0, f32(k2 or 0), K2_NEW, ', old unsigned misread' if k2 == K2_OLD else ''))
    rep(k1 == K1_BITS, 'G2 K1 value', '0x%08x = %.6f' % (k1 or 0, f32(k1 or 0)))
    site = pe.rd(S7D_SITE, 7)
    ok = site is not None and site[0] == 0xe9 and site[5:] == b'\x90\x90'
    rep(ok, 'G3 S7d site', site.hex() if site else '-')
    if not ok: return
    stub = S7D_SITE + 5 + struct.unpack('<i', site[1:5])[0]
    rep(pe.sec(stub) == '.tuext', 'G3 S7d stub in .tuext', hex(stub))
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    body = pe.rd(stub, 0x200)
    ins, pos = [], 0
    for i in md.disasm(body, stub):
        if i.address != stub + pos: break
        ins.append(i); pos += i.size
        if i.mnemonic in ('ret', 'jmp') and i.address > stub and any(x.mnemonic == 'subss' for x in ins):
            break
    k2_reads = [i for i in ins if '0x123d9b4' in i.op_str]
    cmp22 = [i for i in ins if i.mnemonic == 'cmp' and i.op_str == 'eax, 0x16']
    rep(len(ins) > 0 and ins[-1].mnemonic in ('ret', 'jmp'), 'G3 stub decodes without gaps',
        '%d instructions 0x%x..0x%x, last %s %s' % (len(ins), stub, ins[-1].address if ins else 0,
                                                    ins[-1].mnemonic if ins else '-', ins[-1].op_str if ins else ''))
    rep(len(k2_reads) == 1 and k2_reads[0].mnemonic == 'subss' and k2_reads[0].op_str == 'xmm2, dword ptr [0x123d9b4]',
        'G3 one K2 read in the stub', '; '.join('0x%x %s %s' % (i.address, i.mnemonic, i.op_str) for i in k2_reads))
    rep(bool(cmp22) and k2_reads and cmp22[0].address < k2_reads[0].address, 'G3 type-22 test before the K2 read',
        ', '.join('0x%x' % i.address for i in cmp22))
    h2, h1 = refs(new, K2_VA), refs(new, K1_VA)
    want = [pe.off(k2_reads[0].address) + k2_reads[0].size - 4] if k2_reads else []
    rep(bool(want) and h2 == want, 'G4 K2 referenced once in the file, by that subss', ', '.join(hex(x) for x in h2))
    rep(len(h1) == 2, 'G4 K1 referenced twice (S7d / S7e)', ', '.join(hex(x) for x in h1))


def check_tu(path):
    if not path or not os.path.exists(path):
        rep(None, 'G5 TU image', 'not available (%s)' % path); return
    img = open(path, 'rb').read()
    be = lambda va: struct.unpack_from('>I', img, va - TU_BASE)[0]
    lis, lfs, fsub, stfs = be(0x823fddc4), be(0x823fddc8), be(0x823fde04), be(0x823fde08)
    rep(lis == 0x3d208208 and lfs == 0xc009e5ac, 'G5 TU 0x823fddc4 lis r9,-0x7df8 / lfs f0,-0x1a54(r9)', '%08x %08x' % (lis, lfs))
    ea = ((struct.unpack('>h', struct.pack('>H', lis & 0xffff))[0] << 16) + struct.unpack('>h', struct.pack('>H', lfs & 0xffff))[0]) & 0xffffffff
    rep(ea == 0x8207e5ac, 'G5 TU signed address', hex(ea))
    v = be(ea)
    rep(v == K2_NEW, 'G5 TU drop value', '0x%x = 0x%08x = %.4f' % (ea, v, f32(v)))
    rep(fsub == 0xed8d0028 and stfs == 0xd18100a8, 'G5 TU fsubs f12,f13,f0 / stfs f12,0xa8(r1)', '%08x %08x' % (fsub, stfs))
    w = be(0x8208e5ac)
    rep(w == K2_OLD, 'G5 TU unsigned misread 0x8208e5ac (old value)', '0x%08x = %.6f' % (w, f32(w)))


def main(argv):
    args, tu = [], None
    i = 1
    while i < len(argv):
        if argv[i] == '--tu': tu = argv[i + 1]; i += 2
        else: args.append(argv[i]); i += 1
    if len(args) not in (1, 2):
        print(__doc__); return 2
    tu = tu or os.environ.get('TRU_TU_IMAGE') or default_tu()
    new = open(args[-1], 'rb').read()
    md5 = hashlib.md5(new).hexdigest()
    print('NEW %s md5 %s' % (args[-1], md5))
    if len(args) == 2:
        old = open(args[0], 'rb').read()
        rep(hashlib.md5(old).hexdigest() == IN_MD5, 'G1 input md5 = stage 42', hashlib.md5(old).hexdigest())
        diff = [j for j in range(min(len(old), len(new))) if old[j] != new[j]] if len(old) == len(new) else None
        rep(diff == list(range(K2_OFF, K2_OFF + 4)), 'G1 changed bytes = K2 only',
            'size differs' if diff is None else '%d bytes changed%s' % (len(diff), (' at 0x%x..0x%x' % (diff[0], diff[-1])) if diff else ''))
        js = os.path.splitext(args[-1])[0] + '.json'
        if os.path.exists(js):
            rep(json.load(open(js)).get('md5') == md5, 'G1 manifest md5', js)
        else:
            rep(None, 'G1 manifest', 'no %s' % js)
    check_exe(new, PE(new))
    check_tu(tu)
    print('RESULT: %d / %d PASS' % (sum(results), len(results)))
    return 0 if all(results) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
