#!/usr/bin/env python3
"""patch_padshadow.py IN.exe OUT.exe  -- stage 47 `padshadow`: the DLC 2 shadow power is also held with the pad (RB or
LB), as in the title update; Left Shift keeps working. Supersedes the draft stage 37 of PR #47 (same idea, rebuilt on
stage 46, code moved, no focus test on the pad path).
IN = stage 46 `climb` (work/ws/stage_climb/patch_climb.py), md5 ff579bbe84db3413b6e8e6a8b2b8bb48. OUT md5 asserted below.

Xbox TU: the shadow update (S_Update 0x823d7a10) tests, at 0x823d7b6c..0x823d7b98, the controller-0 input record table
[[[0x8286dd90]+0x18]] (stride 0x30): record 141 (+0x1a70) bit 4 (held), else record 145 (+0x1b30) bit 4. No focus
test, no input-enabled test, no null test. TU generalbank DTP 48 binds 141 <- pad source 32 (pad code 7) and 145 <- pad
source 33 (pad code 6); the pad decoder (PC 0x484b70, tables 0x844e40 / 0x844e78, the same tables in the TU image)
maps XInput 0x0200 RIGHT_SHOULDER -> code 7 and 0x0100 LEFT_SHOULDER -> code 6. So the TU power = RB or LB held.
PC: the same sources 32 / 33 (same descriptors) feed the set-1 actions 22 / 21 (PC DTP 47) = records 22 (RB, +0x420)
and 21 (LB, +0x3f0) of [[[0xa02b68]+0x18]]; stage `loge` already copies them into 141 / 145 for the chart (table
0x1240f60 = 22,12,11,0,21,11,12). The PC reads the pad in 0x484b70 through XInputGetState ([0xa02b8c]) without any
focus test; GetForegroundWindow is not even imported (only the shadow module's `sh_held` resolves it).

PC before this stage: shadow_update (.tuext) asks `sh_held` (0x123dc2d) whether the power button is held. `sh_held`
reads only GetAsyncKeyState(VK_SHIFT), behind [0x8ab4e6] != 0 (input enabled) and "the foreground window belongs to this
process" (GetAsyncKeyState is system wide). A pad cannot reach it.

Change:
  - call site 0x123df5c in shadow_update: `call sh_held` -> `call ps_held` (5 B, rel32 only; `movzx ebx, al` kept)
  - ps_held (.tufin 0x1242f80, after the stage 39 fin1008 code that ends at 0x1242f75):
      eax = sh_held(); 1 -> return 1                       (Shift: unchanged, with its focus test)
      [0x8ab4e6] == 0 -> return 0                          (input enabled: the PC's player-control readers of the
                                                            record table test it too, e.g. 0x6f288c, 0x718d4c)
      table = [[[0xa02b68]+0x18]], each level null-tested -> 0 when null
      return (rec22 & 4) || (rec21 & 4)                    (RB, then LB, as the TU tests 141 then 145)
    no focus test on the pad path (point 3 of the review of #47): the TU has none and the pad is read through XInput.
  Registers: eax = 0 / 1; flags; ecx / edx as `sh_held` leaves them (the pad path itself writes only eax).
  `sh_held` is not changed, so stage `loge` (which ORs `sh_held` into record 141 at 0x1240f25) keeps its behaviour.
  No run-time switch (the fin mask 0x1242020 stays 0x7f), same file size, no header change.

Free space: only the block this stage writes, 0x1242f80 .. 0x1242f80 + len(code), is asserted zero, with no absolute
reference and no rel32 call / jmp / jcc into it anywhere in the input (point 2 of the review of #47: the old draft checked
the whole .tufin run and overlapped fin1008). CATENA.md lists 0x1242f76..0x1243000 as the free tail of .tufin since
stage 39; 0x1242d0a..0x1242d60 stays reserved for b269_crash/patch_aa_mask.py.
Gates: check_padshadow.py IN46.exe NEW.exe [NEW.json] (static), emu_padshadow.py IN46.exe NEW.exe (unicorn).
"""
import sys, struct, hashlib, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx

IN_MD5 = 'ff579bbe84db3413b6e8e6a8b2b8bb48'
OUT_MD5 = '7c2b414cb52a98e2d877d8efebc1b4e0'
IB = 0x400000
SH_HELD = 0x123dc2d          # stage s2 label sh_held
CALL_SITE = 0x123df5c        # shadow_update: call sh_held ; movzx ebx, al
API = 0x123d820              # sh_held API block: +0 GetAsyncKeyState, +4 GetForegroundWindow, +8 GetWindowThreadProcessId,
                             # +0xc state (1 = resolved, 2 = failed), +0x14 pid out (read only by sh_held; not used here)
INPUT_ON = 0x8ab4e6          # byte, input enabled (Xbox 0x8275422a)
CTRL0 = 0xa02b68             # controller 0 (Xbox 0x8286dd90); [[[CTRL0]+0x18]] = input record table, stride 0x30
REC_RB, REC_LB = 22, 21      # PC set-1 actions on pad sources 32 (code 7 = RB) / 33 (code 6 = LB) = TU 141 / 145
STRIDE, HELD = 0x30, 4
BTNMAP_TBL = 0x1240f60       # stage loge: source record per TU button 141..147
TUFIN = 0x1242000
CODE = 0x1242f80             # own block (16-aligned, after fin1008's last byte 0x1242f75)
FIN1008_END = 0x1242f76


def main(src, dst):
    d = bytearray(open(src, 'rb').read())
    got = hashlib.md5(d).hexdigest()
    assert got == IN_MD5, 'IN is not chain stage 46 climb (md5 %s)' % got
    old = bytes(d)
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

    def va_of(o):
        for nm, a, vs, rs, rp, ch in secs:
            if rp <= o < rp + rs: return a + o - rp
        return None

    def rd(va, n): o = off(va); return bytes(d[o:o + n])
    def wr(va, b): o = off(va); d[o:o + len(b)] = b
    u32 = lambda v: struct.pack('<I', v)

    tufin = [s for s in secs if s[0] == b'.tufin']
    assert len(tufin) == 1 and tufin[0][1] == TUFIN and tufin[0][3] == 0x1000 and tufin[0][5] & 0xe0000000 == 0xe0000000, \
        'no RWX .tufin at 0x1242000'

    # ---- context: sh_held as built by s2..s8, the call site, loge's record map, the game's record-table access form
    ctx = [
        (SH_HELD, '53803d' + u32(INPUT_ON).hex() + '00'),                       # push ebx; cmp byte [0x8ab4e6], 0
        (0x123dc3b, 'a1' + u32(API + 0xc).hex() + '83f801'),                    # mov eax, [state]; cmp eax, 1
        (0x123dcac, 'ff15' + u32(API + 4).hex() + '85c0'),                      # call [GetForegroundWindow]; test eax, eax
        (0x123dcd0, '6a10ff15' + u32(API).hex() + '0fb7c0c1e80f83e0015bc3'),   # GetAsyncKeyState(VK_SHIFT) .. pop ebx; ret
        (CALL_SITE, 'e8' + struct.pack('<i', SH_HELD - (CALL_SITE + 5)).hex() + '0fb6d8'),   # call sh_held; movzx ebx, al
        (0x1240f25, 'b8' + u32(SH_HELD).hex() + 'ffd0'),                        # loge: mov eax, sh_held; call eax (kept)
        (BTNMAP_TBL, bytes([REC_RB, 12, 11, 0, REC_LB, 11, 12]).hex()),         # loge: 141 <- rec 22, 145 <- rec 21
        (0x484b82, 'ff15' + u32(0xa02b8c).hex()),                               # pad decoder: call [XInputGetState]
        (TUFIN + 0x20, '7f'),                                                   # fin mask (stage 39 value, untouched)
    ]
    for va, hx in ctx:
        assert rd(va, len(hx) // 2).hex() == hx, ('context', hex(va), rd(va, len(hx) // 2).hex(), hx)
    assert rd(FIN1008_END - 1, 1) != b'\0', 'fin1008 code does not end at 0x1242f75'
    pat_tab = bytes.fromhex('a1' + u32(CTRL0).hex() + '8b48188b11')         # mov eax,[0xa02b68]; mov ecx,[eax+0x18]; mov edx,[ecx]
    assert d.count(pat_tab) >= 3, 'record table access pattern'

    ASM = r'''
.globl ps_held
ps_held:                            # al = 1 when Shift (sh_held) or pad RB / LB is held
  call sh_held                      # Shift: input enabled, own window in front, GetAsyncKeyState(VK_SHIFT)
  test al, al
  jne .Lone
  cmp byte ptr [INPUT_ON], 0        # input enabled (no focus test on the pad path: TU 0x823d7b6c has none)
  je .Lzero
  mov eax, dword ptr [CTRL0]        # controller 0
  test eax, eax
  je .Lzero
  mov eax, dword ptr [eax+0x18]
  test eax, eax
  je .Lzero
  mov eax, dword ptr [eax]          # input record table (stride 0x30, state word at +0)
  test eax, eax
  je .Lzero
  test byte ptr [eax+OFF_RB], HELD  # record 22 = pad RB (source 32) = TU 141 (+0x1a70)
  jne .Lone
  test byte ptr [eax+OFF_LB], HELD  # record 21 = pad LB (source 33) = TU 145 (+0x1b30)
  je .Lzero
.Lone:
  mov eax, 1
  ret
.Lzero:
  xor eax, eax
  ret
'''
    for k, v in dict(INPUT_ON=INPUT_ON, CTRL0=CTRL0, OFF_RB=REC_RB * STRIDE, OFF_LB=REC_LB * STRIDE, HELD=HELD).items():
        ASM = ASM.replace(k, '%#x' % v)
    code, labels = asmx.assemble(ASM, CODE, dict(sh_held=SH_HELD))
    assert labels['ps_held'] == CODE
    lo, hi = CODE, CODE + len(code)
    assert hi <= TUFIN + 0x1000, len(code)

    # ---- free space: ONLY the own block [lo, hi)
    assert rd(lo, hi - lo) == bytes(hi - lo), 'own block %#x..%#x not zero' % (lo, hi)
    for z in range(lo, hi):
        assert u32(z) not in old, 'absolute reference into the own block: %#x' % z
    for o in range(len(old) - 6):          # rel32 call / jmp / jcc (byte scan of every section)
        b = old[o]
        if b in (0xe8, 0xe9):
            n, at = 5, o + 1
        elif b == 0x0f and 0x80 <= old[o + 1] <= 0x8f:
            n, at = 6, o + 2
        else:
            continue
        src_va = va_of(o)
        if src_va is None: continue
        t = (src_va + n + struct.unpack_from('<i', old, at)[0]) & 0xffffffff
        assert not (lo <= t < hi), 'rel32 branch into the own block from %#x' % src_va
    wr(CODE, code)

    sites = []
    def pat(va, old_b, new_b, what):
        assert rd(va, len(old_b)) == old_b, (what, hex(va), rd(va, len(old_b)).hex(), old_b.hex())
        assert len(old_b) == len(new_b)
        wr(va, new_b); sites.append(dict(va=hex(va), file_offset=hex(off(va)), len=len(old_b), old=old_b.hex(), new=new_b.hex(), what=what))
    rel = lambda nxt, to: struct.pack('<i', to - nxt)
    pat(CALL_SITE, b'\xe8' + rel(CALL_SITE + 5, SH_HELD), b'\xe8' + rel(CALL_SITE + 5, labels['ps_held']),
        'shadow_update: call sh_held -> call ps_held (movzx ebx, al kept)')

    changed = [i for i in range(len(d)) if d[i] != old[i]]
    allowed = set(range(off(CALL_SITE) + 1, off(CALL_SITE) + 5)) | set(range(off(lo), off(hi)))
    assert len(d) == len(old) and set(changed) <= allowed, [hex(x) for x in changed if x not in allowed][:8]
    md5 = hashlib.md5(d).hexdigest()
    assert OUT_MD5 is None or md5 == OUT_MD5, 'unexpected OUT ' + md5
    open(dst, 'wb').write(d)
    man = dict(stage='padshadow', input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
               size=len(d), sites=sites,
               code=dict(va=hex(CODE), file_offset=hex(off(CODE)), len=len(code), end=hex(hi), hex=code.hex(), section='.tufin'),
               labels={k: hex(v) for k, v in labels.items()},
               reads=dict(input_enabled=hex(INPUT_ON), controller0=hex(CTRL0),
                          record_rb='%d (+%#x)' % (REC_RB, REC_RB * STRIDE), record_lb='%d (+%#x)' % (REC_LB, REC_LB * STRIDE),
                          held_bit=HELD),
               unchanged=['sh_held 0x123dc2d (Shift path, focus test kept)', 'loge cave 0x1240ec0 (still ORs Shift only into 141)',
                          'fin mask 0x1242020 = 0x7f', 'fin1008 code 0x1242d70..0x1242f75'],
               tu=dict(shadow_update='0x823d7a10', test='0x823d7b6c..0x823d7b98', records='141 (+0x1a70) / 145 (+0x1b30), bit 4',
                       table='[[[0x8286dd90]+0x18]]'))
    json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
    print('ok', dst, md5, 'code %d B at %#x..%#x, call site %#x' % (len(code), lo, hi, CALL_SITE))


if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
