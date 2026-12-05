#!/usr/bin/env python3
"""patch_padshadow.py IN.exe OUT.exe -- DLC 2 shadow power also from the pad (RB / LB), not only from the Shift key.

IN  = chain stage 36 `tu616` (md5 eee91f786b7d198a51de2b2d7c7cddab).  OUT = IN + 1 call site + new code in .tufin.

Problem: the shadow module (stage s2, .tuext) asks `sh_held` (0x123dc2d) whether the power button is held. `sh_held`
only reads GetAsyncKeyState(VK_SHIFT) (with the foreground-window and input-enabled [0x8ab4e6] checks), so an Xbox
controller can never activate the power.

Xbox (TU S_Update 0x823d7a10, 0x823d7b6c..0x823d7b98):  held = (rec141 & 4) || (rec145 & 4), records of the controller-0
input record table **(*(0x8286dd90)+0x18) (+0x1a70 = 141 * 0x30, +0x1b30 = 145 * 0x30), bit 2 = held.
TU generalbank DTP 48 (TU-only bindings, set 17): 141 <- source 32, 145 <- source 33; source 32 = pad code 7, source 33 =
pad code 6. Pad decoder (PC 0x484b70, tables 0x844e40 / 0x844e78; same tables on the Xbox at 0x82056b88 / 0x82056bc0):
XInput 0x0200 RIGHT_SHOULDER -> code 7, 0x0100 LEFT_SHOULDER -> code 6. So the Xbox shadow power = RB or LB held.
PC: the same sources 32 / 33 (same descriptors) feed set-1 actions 22 / 21 (PC DTP 47), i.e. records 22 (RB) and 21 (LB);
stage `loge` already copies them into 141 / 145 (table 0x1240f60 = 22,12,11,0,21,11,12).

Fix: the call `call sh_held` in shadow_update (0x123df5c) goes to `ps_held` (.tufin 0x1242d10):
  1. eax = sh_held()  (Shift path unchanged, all its checks);  1 -> return 1
  2. same gates as sh_held: [0x8ab4e6] != 0, sh_held's API block resolved ([0x123d82c] == 1), foreground window owned by
     this process (GetForegroundWindow / GetWindowThreadProcessId / GetCurrentProcessId, the pointers sh_held resolved)
  3. table = [[[0xa02b68]+0x18]] (each level null-checked); return ((rec22 | rec21) & 4) != 0
Registers: like sh_held (eax = 0/1; ecx/edx clobbered, as sh_held's Win32 calls already do; ebx/esi/edi/ebp kept).
`sh_held` itself is not changed, so stage `loge` (which ORs sh_held into record 141 at 0x1240f26) keeps its behaviour.
No run-time switch (fin mask 0x1242020 untouched). Same file size, no new section.
Asserts: input md5, every original byte used, the free area (zeros, no absolute reference into it)."""
import sys, os, struct, hashlib, json
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.normpath(os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build')))
sys.path.insert(0, '/path/to/trudlcport/work/ws/dlc2_tuport/exe_build')   # rewritten by exe_chain/tools/rebuild.py
CLANG_DIR = os.environ.get('CLANG_DIR', 'C:/Program Files/LLVM/bin')
if os.path.isdir(CLANG_DIR) and CLANG_DIR not in os.environ.get('PATH', ''):
    os.environ['PATH'] = CLANG_DIR + os.pathsep + os.environ.get('PATH', '')
import asmx

IN_MD5 = 'eee91f786b7d198a51de2b2d7c7cddab'
IB = 0x400000
SH_HELD = 0x123dc2d          # s2 label sh_held (16_s8.exe.json)
CALL_SITE = 0x123df5c        # shadow_update: call sh_held ; movzx ebx, al
API = 0x123d820              # sh_held API block: +0 GetAsyncKeyState, +4 GetForegroundWindow, +8 GetWindowThreadProcessId,
                             # +0xc state (1 = resolved, 2 = failed), +0x14 pid out
INPUT_ON = 0x8ab4e6          # byte, input enabled (Xbox 0x8275422a)
CTRL0 = 0xa02b68             # controller 0 (Xbox 0x8286dd90); [[[CTRL0]+0x18]] = input record table, stride 0x30
GETPID = 0x83e12c            # IAT GetCurrentProcessId
REC_RB, REC_LB = 22, 21      # PC set-1 actions on pad sources 32 (code 7 = RB) / 33 (code 6 = LB)
STRIDE, HELD = 0x30, 4
BTNMAP_TBL = 0x1240f60       # stage loge: source record per TU button 141..147
FREE_LO, FREE_HI = 0x1242d0a, 0x1243000   # .tufin free run (exe_chain/freespace_2b7ee74c.txt)
CODE = 0x1242d10


def main(src, dst):
    d = bytearray(open(src, 'rb').read())
    got = hashlib.md5(d).hexdigest()
    assert got == IN_MD5, 'IN is not chain stage 36 tu616 (md5 %s)' % got
    pe = struct.unpack_from('<I', d, 0x3c)[0]; ns = struct.unpack_from('<H', d, pe + 6)[0]; so = struct.unpack_from('<H', d, pe + 20)[0]
    secs = []
    for i in range(ns):
        o = pe + 24 + so + 40 * i
        nm = bytes(d[o:o + 8]).rstrip(b'\0'); vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8)
        secs.append((nm, IB + rva, vs, rs, rp, struct.unpack_from('<I', d, o + 36)[0]))

    def off(va):
        for nm, a, vs, rs, rp, ch in secs:
            if a <= va < a + max(vs, rs):
                assert va - a < rs, hex(va)
                return rp + va - a
        raise ValueError(hex(va))

    def rd(va, n): o = off(va); return bytes(d[o:o + n])
    def wr(va, b): o = off(va); d[o:o + len(b)] = b
    u32 = lambda v: struct.pack('<I', v)

    tufin = [s for s in secs if s[0] == b'.tufin']
    assert len(tufin) == 1 and tufin[0][1] == 0x1242000 and tufin[0][5] & 0xe0000000 == 0xe0000000, 'no RWX .tufin at 0x1242000'

    # ---- context asserts: sh_held as built by s2..s8 (API block, gates), loge's record map, the call site
    ctx = [
        (SH_HELD, '53803d' + u32(INPUT_ON).hex() + '00'),                       # push ebx; cmp byte [0x8ab4e6], 0
        (0x123dc3b, 'a1' + u32(API + 0xc).hex() + '83f801'),                    # mov eax, [state]; cmp eax, 1
        (0x123dcac, 'ff15' + u32(API + 4).hex() + '85c0'),                      # call [GetForegroundWindow]; test eax, eax
        (0x123dcb6, '68' + u32(API + 0x14).hex() + '50ff15' + u32(API + 8).hex()),   # push &pid; push eax; call [GWTPId]
        (0x123dcc2, 'ff15' + u32(GETPID).hex() + '3b05' + u32(API + 0x14).hex()),    # call [GetCurrentProcessId]; cmp eax, [pid]
        (0x123dcd0, '6a10ff15' + u32(API).hex() + '0fb7c0c1e80f83e0015bc3'),         # GetAsyncKeyState(VK_SHIFT) ... pop ebx; ret
        (0x1240f25, 'b8' + u32(SH_HELD).hex() + 'ffd0'),                        # loge: mov eax, sh_held; call eax (unchanged)
        (BTNMAP_TBL, bytes([REC_RB, 12, 11, 0, REC_LB, 11, 12]).hex()),         # loge: 141 <- rec 22, 145 <- rec 21
    ]
    for va, hx in ctx:
        assert rd(va, len(hx) // 2).hex() == hx, ('context', hex(va), rd(va, len(hx) // 2).hex(), hx)
    # the game's own code reads the table the same way: mov eax,[0xa02b68]; mov ecx,[eax+0x18]; mov edx,[ecx]; test [edx+N*0x30]
    pat_tab = bytes.fromhex('a1' + u32(CTRL0).hex() + '8b48188b11')
    assert d.count(pat_tab) >= 3, 'record table access pattern'

    # ---- free area
    assert rd(FREE_LO, FREE_HI - FREE_LO) == bytes(FREE_HI - FREE_LO), '.tufin free run not zero'
    for z in range(FREE_LO & ~3, FREE_HI, 1):
        assert u32(z) not in d, 'absolute reference into free run: %#x' % z

    ASM = r'''
.globl ps_held
ps_held:                          # al = 1 when Shift (sh_held) or pad RB / LB is held; game window in front; input on
  call sh_held
  test al, al
  jne .Lone
  cmp byte ptr [INPUT_ON], 0
  je .Lzero
  cmp dword ptr [API_STATE], 1      # API pointers resolved by sh_held
  jne .Lzero
  call dword ptr [API_GFW]          # GetForegroundWindow
  test eax, eax
  je .Lzero
  push offset API_PID
  push eax
  call dword ptr [API_GWTP]         # GetWindowThreadProcessId(hwnd, &pid)
  call dword ptr [IAT_GETPID]       # GetCurrentProcessId
  cmp eax, dword ptr [API_PID]
  jne .Lzero
  mov eax, dword ptr [CTRL0]        # controller 0
  test eax, eax
  je .Lzero
  mov eax, dword ptr [eax+0x18]
  test eax, eax
  je .Lzero
  mov eax, dword ptr [eax]          # input record table (stride 0x30, state word at +0)
  test eax, eax
  je .Lzero
  mov cl, byte ptr [eax+OFF_RB]     # record 22 = pad RB (source 32, code 7) = TU 141
  or cl, byte ptr [eax+OFF_LB]      # record 21 = pad LB (source 33, code 6) = TU 145
  test cl, 4                        # bit 2 = held
  je .Lzero
.Lone:
  mov eax, 1
  ret
.Lzero:
  xor eax, eax
  ret
'''
    for k, v in dict(INPUT_ON=INPUT_ON, API_STATE=API + 0xc, API_GFW=API + 4, API_GWTP=API + 8, API_PID=API + 0x14,
                     IAT_GETPID=GETPID, CTRL0=CTRL0, OFF_RB=REC_RB * STRIDE, OFF_LB=REC_LB * STRIDE).items():
        ASM = ASM.replace(k, '%#x' % v)
    ASM = ASM.replace('push offset %#x' % (API + 0x14), 'push %#x' % (API + 0x14))
    code, labels = asmx.assemble(ASM, CODE, dict(sh_held=SH_HELD))
    assert CODE + len(code) <= FREE_HI, len(code)
    wr(CODE, code)

    sites = []
    def pat(va, old, new, what):
        assert rd(va, len(old)) == old, (what, hex(va), rd(va, len(old)).hex(), old.hex())
        assert len(old) == len(new)
        wr(va, new); sites.append(dict(va=hex(va), file_offset=hex(off(va)), len=len(old), old=old.hex(), new=new.hex(), what=what))
    rel = lambda nxt, to: struct.pack('<i', to - nxt)
    pat(CALL_SITE, b'\xe8' + rel(CALL_SITE + 5, SH_HELD) + b'\x0f\xb6\xd8',
        b'\xe8' + rel(CALL_SITE + 5, labels['ps_held']) + b'\x0f\xb6\xd8', 'shadow_update: call sh_held -> call ps_held (movzx ebx, al kept)')

    open(dst, 'wb').write(d)
    md5 = hashlib.md5(d).hexdigest()
    man = dict(stage='padshadow', input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
               size=len(d), sites=sites,
               code=dict(va=hex(CODE), file_offset=hex(off(CODE)), len=len(code), hex=code.hex(), section='.tufin'),
               labels={k: hex(v) for k, v in labels.items()},
               reads=dict(input_enabled=hex(INPUT_ON), api_block=hex(API), controller0=hex(CTRL0),
                          record_rb='%d (+%#x)' % (REC_RB, REC_RB * STRIDE), record_lb='%d (+%#x)' % (REC_LB, REC_LB * STRIDE), held_bit=HELD),
               unchanged=['sh_held 0x123dc2d', 'loge cave 0x1240ec0 (still ORs Shift only into 141)', 'fin mask 0x1242020'])
    json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
    print('ok', dst, md5, 'code %d B at %#x' % (len(code), CODE))


if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
