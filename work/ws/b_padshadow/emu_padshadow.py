#!/usr/bin/env python3
"""emu_padshadow.py ORIG.exe NEW.exe -- offline gate of stage padshadow (patch_padshadow.py).

1. structure: NEW differs from ORIG only at the call site 0x123df5c (rel32) and in the code run at 0x1242d10; NEW is
   reproducible (the script run again on ORIG gives the same md5).
2. capstone listing of the call site (ORIG / NEW) and of the new code.
3. unicorn: the 5-byte `call` at 0x123df5c (shadow_update -> sh_held / ps_held) is run on ORIG and NEW with a fake
   controller-0 record table ([[[0xa02b68]+0x18]], stride 0x30), fake Win32 stubs (GetAsyncKeyState, GetForegroundWindow,
   GetWindowThreadProcessId, GetCurrentProcessId) and the sh_held API block marked resolved; eax and the kept registers
   are compared with the expected value per case. Exit 0 = all PASS."""
import sys, os, struct, hashlib, subprocess, tempfile
import pefile, capstone
from unicorn import Uc, UC_ARCH_X86, UC_MODE_32, UC_HOOK_MEM_UNMAPPED, UcError
from unicorn.x86_const import *

ORIG, NEW = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
CALL_SITE, CODE, SH_HELD = 0x123df5c, 0x1242d10, 0x123dc2d
API, INPUT_ON, CTRL0, GETPID_IAT = 0x123d820, 0x8ab4e6, 0xa02b68, 0x83e12c
STUBS, FAKE, STACK = 0x20000000, 0x21000000, 0x22000000
PID, HWND = 0x1234, 0x5678
fails = []
def check(name, ok, info=''):
    print('%-4s %s %s' % ('PASS' if ok else 'FAIL', name, info))
    if not ok: fails.append(name)

def load(p):
    pe = pefile.PE(p); d = open(p, 'rb').read()
    return pe, d

po, do = load(ORIG); pn, dn = load(NEW)
IB = po.OPTIONAL_HEADER.ImageBase
def off(pe, va):
    for s in pe.sections:
        a = IB + s.VirtualAddress
        if a <= va < a + max(s.Misc_VirtualSize, s.SizeOfRawData): return s.PointerToRawData + va - a
def va_of(pe, o):
    for s in pe.sections:
        if s.PointerToRawData <= o < s.PointerToRawData + s.SizeOfRawData: return IB + s.VirtualAddress + o - s.PointerToRawData

# ---- 1. structure
check('input md5 = stage 36 tu616', hashlib.md5(do).hexdigest() == 'eee91f786b7d198a51de2b2d7c7cddab')
check('same size', len(do) == len(dn))
runs = []; i = 0
while i < len(do):
    if do[i] != dn[i]:
        j = i
        while j < len(do) and do[j] != dn[j]: j += 1
        runs.append((va_of(pn, i), j - i)); i = j
    else: i += 1
print('changed runs:', [(hex(a), n) for a, n in runs])
code_len = 0
for a, n in runs:
    if CODE <= a < CODE + 0x100: code_len = max(code_len, a + n - CODE)
ok = all((CALL_SITE + 1 <= a and a + n <= CALL_SITE + 5) or (CODE <= a and a + n <= CODE + 0x100) for a, n in runs)
check('bytes changed only at call site rel32 and .tufin code', ok and len(runs) >= 2)
with tempfile.TemporaryDirectory() as td:
    r = subprocess.run([sys.executable, '-I', '-B', os.path.join(HERE, 'patch_padshadow.py'), ORIG, os.path.join(td, 'r.exe')], capture_output=True, text=True)
    rep = open(os.path.join(td, 'r.exe'), 'rb').read() if r.returncode == 0 else b''
check('NEW reproducible from ORIG + script', rep == dn, r.stdout.strip() or r.stderr.strip()[-200:])

# ---- 2. listings
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
def listing(pe, d, a, n, title):
    print('---', title)
    for ins in md.disasm(d[off(pe, a):off(pe, a) + n], a): print('  %08x  %-22s %s %s' % (ins.address, ins.bytes.hex(), ins.mnemonic, ins.op_str))
listing(po, do, CALL_SITE, 8, 'ORIG call site')
listing(pn, dn, CALL_SITE, 8, 'NEW call site')
import json
clen = json.load(open(os.path.splitext(NEW)[0] + '.json'))['code']['len']
ins = list(md.disasm(dn[off(pn, CODE):off(pn, CODE) + clen], CODE))
listing(pn, dn, CODE, clen, 'NEW ps_held (.tufin, %d B)' % clen)
check('new code decodes completely, ends with ret', sum(x.size for x in ins) == clen and ins[-1].mnemonic == 'ret'
      and dn[off(pn, CODE) + clen:off(pn, CODE) + clen + 16] == bytes(16))

# ---- 3. emulation
def make(pe, d):
    mu = Uc(UC_ARCH_X86, UC_MODE_32)
    for s in pe.sections:
        a = IB + s.VirtualAddress; size = (max(s.Misc_VirtualSize, s.SizeOfRawData) + 0xfff) & ~0xfff
        mu.mem_map(a, size); mu.mem_write(a, d[s.PointerToRawData:s.PointerToRawData + s.SizeOfRawData])
    for base in (STUBS, FAKE, STACK): mu.mem_map(base, 0x10000)
    # stubs: GetAsyncKeyState(vk) -> word at STUBS+0x800 ; GetForegroundWindow -> dword at +0x804 ;
    #        GetWindowThreadProcessId(h, &pid) -> *pid = dword at +0x808 ; GetCurrentProcessId -> PID ; counter of calls at +0x810..
    sc = {
        0x000: bytes.fromhex('ff0510080020') + b'\x0f\xb7\x05\x00\x08\x00\x20' + b'\xc2\x04\x00',           # inc [cnt0]; movzx eax, word [vk]; ret 4
        0x040: bytes.fromhex('a104080020c3'),                                                              # mov eax,[hwnd]; ret
        0x080: bytes.fromhex('8b442408') + bytes.fromhex('8b0d08080020') + bytes.fromhex('8908') + b'\x31\xc0\xc2\x08\x00',  # mov eax,[esp+8]; mov ecx,[pid]; mov [eax],ecx; xor eax,eax; ret 8
        0x0c0: b'\xb8' + struct.pack('<I', PID) + b'\xc3',                                                 # mov eax, PID; ret
    }
    for o, b in sc.items(): mu.mem_write(STUBS + o, b)
    mu.mem_write(API, struct.pack('<IIII', STUBS, STUBS + 0x40, STUBS + 0x80, 1))
    mu.mem_write(GETPID_IAT, struct.pack('<I', STUBS + 0xc0))
    return mu

REC = FAKE + 0x1000
def run(pe, d, shift=False, rb=0, lb=0, other=0, fg=True, own=True, input_on=1, table='ok'):
    mu = make(pe, d)
    mu.mem_write(STUBS + 0x800, struct.pack('<H', 0x8001 if shift else 0))
    mu.mem_write(STUBS + 0x804, struct.pack('<I', HWND if fg else 0))
    mu.mem_write(STUBS + 0x808, struct.pack('<I', PID if own else PID + 1))
    mu.mem_write(INPUT_ON, bytes([input_on]))
    if table == 'ok':
        mu.mem_write(CTRL0, struct.pack('<I', FAKE)); mu.mem_write(FAKE + 0x18, struct.pack('<I', FAKE + 0x100))
        mu.mem_write(FAKE + 0x100, struct.pack('<I', REC))
    elif table == 'null2':
        mu.mem_write(CTRL0, struct.pack('<I', FAKE)); mu.mem_write(FAKE + 0x18, struct.pack('<I', 0))
    else:
        mu.mem_write(CTRL0, struct.pack('<I', 0))
    mu.mem_write(REC + 22 * 0x30, struct.pack('<I', rb)); mu.mem_write(REC + 21 * 0x30, struct.pack('<I', lb))
    mu.mem_write(REC + 141 * 0x30, struct.pack('<I', other)); mu.mem_write(REC + 11 * 0x30, struct.pack('<I', other))
    sp = STACK + 0x8000
    regs = {UC_X86_REG_EBX: 0x11111111, UC_X86_REG_ESI: 0x22222222, UC_X86_REG_EDI: 0x33333333, UC_X86_REG_EBP: 0x44444444, UC_X86_REG_EAX: 0xdeadbeef}
    for r, v in regs.items(): mu.reg_write(r, v)
    mu.reg_write(UC_X86_REG_ESP, sp)
    try:
        mu.emu_start(CALL_SITE, CALL_SITE + 5, count=10000)
    except UcError as e:
        return ('fault', str(e), hex(mu.reg_read(UC_X86_REG_EIP)))
    kept = all(mu.reg_read(r) == v for r, v in regs.items() if r != UC_X86_REG_EAX) and mu.reg_read(UC_X86_REG_ESP) == sp
    stopped = mu.reg_read(UC_X86_REG_EIP) == CALL_SITE + 5
    return (mu.reg_read(UC_X86_REG_EAX) & 0xff, kept and stopped, struct.unpack('<I', mu.mem_read(STUBS + 0x810, 4))[0])

H, P, R = 4, 0x10, 0x20     # held, pressed (edge), released bits of the record state word
CASES = [  # name, kwargs, expected ORIG al, expected NEW al
    ('Shift off, RB held', dict(rb=H), 0, 1),
    ('Shift off, LB held', dict(lb=H), 0, 1),
    ('Shift off, RB+LB held', dict(rb=H | P, lb=H), 0, 1),
    ('both off', dict(), 0, 0),
    ('Shift on, pad off', dict(shift=True), 1, 1),
    ('Shift on, RB held', dict(shift=True, rb=H), 1, 1),
    ('RB only pressed/released bits (no held bit)', dict(rb=P | R, lb=P), 0, 0),
    ('other records held (141, 11), RB/LB off', dict(other=H | P), 0, 0),
    ('RB held, input disabled [0x8ab4e6]=0', dict(rb=H, input_on=0), 0, 0),
    ('RB held, no foreground window', dict(rb=H, fg=False), 0, 0),
    ('RB held, foreground window of another process', dict(rb=H, own=False), 0, 0),
    ('RB held, controller pointer null', dict(rb=H, table='null'), 0, 0),
    ('RB held, record table pointer null', dict(rb=H, table='null2'), 0, 0),
    ('Shift on, input disabled', dict(shift=True, input_on=0), 0, 0),
]
for name, kw, eo, en in CASES:
    ro = run(po, do, **kw); rn = run(pn, dn, **kw)
    ok = ro[0] == eo and rn[0] == en and ro[1] is True and rn[1] is True
    check('emu: %s' % name, ok, 'ORIG al=%s NEW al=%s (exp %d/%d) regs/esp kept %s/%s, GetAsyncKeyState calls %s/%s' % (ro[0], rn[0], eo, en, ro[1], rn[1], ro[2], rn[2]))
print('RESULT', 'PASS' if not fails else 'FAIL %d: %s' % (len(fails), fails))
sys.exit(1 if fails else 0)
