#!/usr/bin/env python3
"""emu_padshadow.py IN46.exe NEW47.exe  -- unicorn gate of stage 47 `padshadow` (patch_padshadow.py).

1. structure: NEW differs from IN only at the call-site rel32 (0x123df5d..0x123df60) and inside the own block at 0x1242f80;
   NEW is reproducible (patch_padshadow.py run again on IN gives the same bytes).
2. capstone listing of the call site (IN / NEW) and of ps_held.
3. unicorn: the 5-byte `call` at 0x123df5c (shadow_update -> sh_held on IN, ps_held on NEW) runs on both exes with a fake
   controller-0 record table ([[[0xa02b68]+0x18]], stride 0x30), fake Win32 stubs in the sh_held API block
   (GetAsyncKeyState, GetForegroundWindow, GetWindowThreadProcessId) and in the IAT slot of GetCurrentProcessId, each
   with a call counter. Per case the returned al is compared with the expected value for IN and NEW, the kept registers
   (ebx / esi / edi / ebp / esp) and the stop address are checked, and NEW must make exactly as many
   GetForegroundWindow / GetAsyncKeyState calls as IN (the focus test belongs to the Shift path only).
   Expected (TU 0x823d7b6c: pad held -> power, no focus test):
     pad (RB / LB) held -> 1 on NEW whatever the window in front; Shift held -> 1 only with the own window in front;
     nothing held -> 0; input disabled ([0x8ab4e6] = 0) -> 0; null table levels -> 0, no fault.
Exit 0 = all PASS."""
import sys, os, struct, hashlib, subprocess, tempfile
import capstone
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UcError
from unicorn.x86_const import (UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP,
                               UC_X86_REG_ESP, UC_X86_REG_EIP)

HERE = os.path.dirname(os.path.abspath(__file__))
IN_MD5 = 'ff579bbe84db3413b6e8e6a8b2b8bb48'
IB = 0x400000
CALL_SITE, CODE, SH_HELD = 0x123df5c, 0x1242f80, 0x123dc2d
API, INPUT_ON, CTRL0, GETPID_IAT = 0x123d820, 0x8ab4e6, 0xa02b68, 0x83e12c
STUBS, FAKE, STACK = 0x20000000, 0x21000000, 0x22000000
PID, HWND = 0x1234, 0x5678
fails, done = [], []


def check(name, ok, info=''):
    print('%-4s %s %s' % ('PASS' if ok else 'FAIL', name, info))
    done.append(name)
    if not ok: fails.append(name)


def sections(d):
    pe = struct.unpack_from('<I', d, 0x3c)[0]; ns = struct.unpack_from('<H', d, pe + 6)[0]; so = struct.unpack_from('<H', d, pe + 20)[0]
    out = []
    for i in range(ns):
        o = pe + 24 + so + 40 * i
        vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8)
        out.append((IB + rva, vs, rs, rp))
    return out


def off(secs, va):
    for a, vs, rs, rp in secs:
        if a <= va < a + max(vs, rs): return rp + va - a
    raise ValueError(hex(va))


def va_of(secs, o):
    for a, vs, rs, rp in secs:
        if rp <= o < rp + rs: return a + o - rp
    return None


def main(orig, new):
    do, dn = open(orig, 'rb').read(), open(new, 'rb').read()
    so, sn = sections(do), sections(dn)
    # ---- 1. structure
    check('input md5 = stage 46 climb', hashlib.md5(do).hexdigest() == IN_MD5, hashlib.md5(do).hexdigest())
    check('same size, same sections', len(do) == len(dn) and so == sn)
    runs, i = [], 0
    n = min(len(do), len(dn))
    while i < n:
        if do[i] != dn[i]:
            j = i
            while j < n and do[j] != dn[j]: j += 1
            runs.append((va_of(sn, i), j - i)); i = j
        else:
            i += 1
    print('changed runs:', [(hex(a) if a else None, k) for a, k in runs])
    ok = all(a is not None and ((CALL_SITE + 1 <= a and a + k <= CALL_SITE + 5) or (CODE <= a and a + k <= CODE + 0x80))
             for a, k in runs)
    check('bytes changed only at the call-site rel32 and the own block', ok and len(runs) >= 2)
    with tempfile.TemporaryDirectory() as td:
        r = subprocess.run([sys.executable, '-I', '-B', os.path.join(HERE, 'patch_padshadow.py'), orig, os.path.join(td, 'r.exe')],
                           capture_output=True, text=True)
        rep = open(os.path.join(td, 'r.exe'), 'rb').read() if r.returncode == 0 else b''
    check('NEW reproducible from IN + patch_padshadow.py', rep == dn, (r.stdout.strip() or r.stderr.strip()[-300:])[:200])

    # ---- 2. listings
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    def listing(secs, d, a, k, title):
        print('---', title)
        for x in md.disasm(d[off(secs, a):off(secs, a) + k], a): print('  %08x  %-22s %s %s' % (x.address, x.bytes.hex(), x.mnemonic, x.op_str))
    listing(so, do, CALL_SITE, 8, 'IN call site')
    listing(sn, dn, CALL_SITE, 8, 'NEW call site')
    tail = dn[off(sn, CODE):off(sn, CODE) + 0x80]
    clen = len(tail.rstrip(b'\0'))
    if clen:
        listing(sn, dn, CODE, clen, 'NEW ps_held (.tufin, %d B)' % clen)

    # ---- 3. emulation
    def make(secs, d):
        mu = Uc(UC_ARCH_X86, UC_MODE_32)
        for a, vs, rs, rp in secs:
            size = (max(vs, rs) + 0xfff) & ~0xfff
            mu.mem_map(a, size); mu.mem_write(a, d[rp:rp + rs])
        for base in (STUBS, FAKE, STACK): mu.mem_map(base, 0x10000)
        # GetAsyncKeyState(vk): inc [+0x810]; ax = word [+0x800]; ret 4
        # GetForegroundWindow(): inc [+0x814]; eax = [+0x804]; ret
        # GetWindowThreadProcessId(h, &pid): *pid = [+0x808]; eax = 0; ret 8
        # GetCurrentProcessId(): eax = PID; ret
        cnt = lambda o: bytes.fromhex('ff05') + struct.pack('<I', STUBS + o)
        stubs = {
            0x000: cnt(0x810) + b'\x0f\xb7\x05' + struct.pack('<I', STUBS + 0x800) + b'\xc2\x04\x00',
            0x040: cnt(0x814) + b'\xa1' + struct.pack('<I', STUBS + 0x804) + b'\xc3',
            0x080: bytes.fromhex('8b442408') + b'\x8b\x0d' + struct.pack('<I', STUBS + 0x808) + bytes.fromhex('8908') + b'\x31\xc0\xc2\x08\x00',
            0x0c0: b'\xb8' + struct.pack('<I', PID) + b'\xc3',
        }
        for o, b in stubs.items(): mu.mem_write(STUBS + o, b)
        mu.mem_write(GETPID_IAT, struct.pack('<I', STUBS + 0xc0))
        return mu

    REC = FAKE + 0x1000

    def run(secs, d, shift=False, rb=0, lb=0, other=0, fg=True, own=True, input_on=1, table='ok', api_state=1):
        mu = make(secs, d)
        mu.mem_write(API, struct.pack('<IIII', STUBS, STUBS + 0x40, STUBS + 0x80, api_state))
        mu.mem_write(STUBS + 0x800, struct.pack('<H', 0x8001 if shift else 0))
        mu.mem_write(STUBS + 0x804, struct.pack('<I', HWND if fg else 0))
        mu.mem_write(STUBS + 0x808, struct.pack('<I', PID if own else PID + 1))
        mu.mem_write(INPUT_ON, bytes([input_on]))
        if table == 'ok':
            mu.mem_write(CTRL0, struct.pack('<I', FAKE)); mu.mem_write(FAKE + 0x18, struct.pack('<I', FAKE + 0x100))
            mu.mem_write(FAKE + 0x100, struct.pack('<I', REC))
        elif table == 'null3':
            mu.mem_write(CTRL0, struct.pack('<I', FAKE)); mu.mem_write(FAKE + 0x18, struct.pack('<I', FAKE + 0x100))
            mu.mem_write(FAKE + 0x100, struct.pack('<I', 0))
        elif table == 'null2':
            mu.mem_write(CTRL0, struct.pack('<I', FAKE)); mu.mem_write(FAKE + 0x18, struct.pack('<I', 0))
        else:
            mu.mem_write(CTRL0, struct.pack('<I', 0))
        mu.mem_write(REC + 22 * 0x30, struct.pack('<I', rb)); mu.mem_write(REC + 21 * 0x30, struct.pack('<I', lb))
        for rec in (141, 145, 11, 12, 23, 20):
            mu.mem_write(REC + rec * 0x30, struct.pack('<I', other))
        sp = STACK + 0x8000
        regs = {UC_X86_REG_EBX: 0x11111111, UC_X86_REG_ESI: 0x22222222, UC_X86_REG_EDI: 0x33333333, UC_X86_REG_EBP: 0x44444444,
                UC_X86_REG_EAX: 0xdeadbeef}
        for r, v in regs.items(): mu.reg_write(r, v)
        mu.reg_write(UC_X86_REG_ESP, sp)
        try:
            mu.emu_start(CALL_SITE, CALL_SITE + 5, count=10000)
        except UcError as e:
            return dict(al='fault %s at %#x' % (e, mu.reg_read(UC_X86_REG_EIP)), kept=False, gaks=-1, gfw=-1)
        kept = all(mu.reg_read(r) == v for r, v in regs.items() if r != UC_X86_REG_EAX) and mu.reg_read(UC_X86_REG_ESP) == sp \
            and mu.reg_read(UC_X86_REG_EIP) == CALL_SITE + 5
        gaks, gfw = struct.unpack('<II', mu.mem_read(STUBS + 0x810, 8))
        return dict(al=mu.reg_read(UC_X86_REG_EAX) & 0xff, kept=kept, gaks=gaks, gfw=gfw)

    H, P, R = 4, 0x10, 0x20     # held, pressed (edge), released bits of the record state word
    CASES = [  # name, kwargs, expected IN al, expected NEW al
        ('RB held, own window in front', dict(rb=H), 0, 1),
        ('LB held, own window in front', dict(lb=H), 0, 1),
        ('RB + LB held (RB also pressed)', dict(rb=H | P, lb=H), 0, 1),
        ('RB held, no foreground window', dict(rb=H, fg=False), 0, 1),
        ('RB held, window of another process in front', dict(rb=H, own=False), 0, 1),
        ('LB held, window of another process in front', dict(lb=H, own=False), 0, 1),
        ('RB held, sh_held API resolution failed (state 2)', dict(rb=H, api_state=2), 0, 1),
        ('Shift held, own window in front', dict(shift=True), 1, 1),
        ('Shift + RB held, own window in front', dict(shift=True, rb=H), 1, 1),
        ('Shift held, no foreground window', dict(shift=True, fg=False), 0, 0),
        ('Shift held, window of another process in front', dict(shift=True, own=False), 0, 0),
        ('Shift + RB held, window of another process in front', dict(shift=True, rb=H, own=False), 0, 1),
        ('nothing held, own window in front', dict(), 0, 0),
        ('nothing held, window of another process in front', dict(own=False), 0, 0),
        ('RB / LB only pressed / released bits (no held bit)', dict(rb=P | R, lb=P), 0, 0),
        ('other records held (141, 145, 11, 12, 20, 23), RB / LB off', dict(other=H | P), 0, 0),
        ('RB held, input disabled [0x8ab4e6] = 0', dict(rb=H, input_on=0), 0, 0),
        ('Shift held, input disabled', dict(shift=True, input_on=0), 0, 0),
        ('RB held, controller pointer null', dict(rb=H, table='null'), 0, 0),
        ('RB held, controller +0x18 null', dict(rb=H, table='null2'), 0, 0),
        ('RB held, record table pointer null', dict(rb=H, table='null3'), 0, 0),
    ]
    for name, kw, eo, en in CASES:
        ro, rn = run(so, do, **kw), run(sn, dn, **kw)
        ok = ro['al'] == eo and rn['al'] == en and ro['kept'] and rn['kept'] and ro['gfw'] == rn['gfw'] and ro['gaks'] == rn['gaks']
        check('emu: %s' % name, ok, 'IN al=%s NEW al=%s (exp %d / %d); regs kept %s / %s; GetForegroundWindow calls %s / %s, '
              'GetAsyncKeyState calls %s / %s' % (ro['al'], rn['al'], eo, en, ro['kept'], rn['kept'], ro['gfw'], rn['gfw'],
                                                  ro['gaks'], rn['gaks']))
    total = len(done)
    print('RESULT: %d / %d PASS' % (total - len(fails), total) + ('' if not fails else ' FAIL: %s' % fails))
    return 1 if fails else 0


if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    sys.exit(main(sys.argv[1], sys.argv[2]))
