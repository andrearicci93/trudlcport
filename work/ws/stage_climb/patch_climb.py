#!/usr/bin/env python3
"""patch_climb.py IN.exe OUT.exe  -- stage 46 `climb` (number provisional): three published title-update fixes of Lara's
climbing ("stuck on ledge corners", "jump targeting for pillar jumps", "ledge detection") in one own section .tuclb, one
mask bit per part. They act in the whole game (base game and DLCs): the TU code has no DLC test.
IN = stage 45 `melee` (work/ws/stage_combat/patch_melee.py), md5 9b92cf01635594c5a9c91c39fd57b61b. Number and input md5 follow the final merge
order (renumbering = a new IN_MD5 here and a new row in chain.py; no address depends on stage 45).

New section .tuclb (VA 0x1244000, 0x1000, RWX, raw 0x62e000 = end of file) behind .tucmb: climbing is not combat, so it
gets its own mask and marker instead of bits of the .tucmb mask (whose next free bits a later combat stage takes), as
.tufin / .tucmb did for their topics. Consequence: .tucmb is no longer the last section, so it cannot grow beyond its
0x1000 (1504 B free code left); a later combat stage that needs more goes into a further section behind .tuclb.

Layout: +0x000 mask dword (default 0x0f), +0x004 marker 'CLB1', +0x008 look-ahead result present (byte), +0x00c
look-ahead result (dword), +0x010 best-edge rule latched for the running edge check (byte), +0x014 / +0x018 / +0x01c
diagnostics counters (ledge nudges, jump-target TU cases, stick probes; wrap; nothing reads them in the exe),
+0x020.. TU constants, +0x100.. code. Every main entry starts with `test byte ptr [0x1244000], <bit>`; a clear bit = the stage 45 behaviour.
  bit0 0x01 LC  ledge corner. Ledge function PC 0x74e5a0 = retail 0x8242bc30 = TU 0x8242ecd8, player tracker [0xfadb58]
                +0xc94 / +0xc98 box / t, +0xeac / +0xeb0 partner box / t. TU block 0x8242eeac..0x8242ef40 (after the
                partner-flag tests PC 0x74e7c6..0x74e80e, before the segment fetch): dir = LookAheadDirection(arg) (TU
                0x82489d10 = PC 0x787ef0); partner box == box and floorf(partner t) == floorf(t) -> t = floorf(t) -
                0.001 when dir == 4 (TU [0x82053608]), else floorf(t) + 1.01 (TU [0x8207ddf8]); the TU reuses that one
                result at 0x8242f094 where the PC calls the lookup again (site 0x74eaed; the lookup has side effects).
                Site 0x74e814 (8 B movss xmm1, [0x841134]) -> clb_ledge (all registers / xmm kept, the moved
                instruction at the end; the flags are dead there: `sub esp, 8` at 0x74e855 sets them before any
                reader); call 0x74eaed -> clb_look (the stored result once, else the PC lookup).
  bit1 0x02 JT  jump targets on vertical segments. ParabolaVsSegment PC 0x6f9940 = retail 0x823f43d8 = TU 0x823f6b08,
                general case (vertical segment, jump with horizontal speed) PC 0x6fa83f / TU +0x96c: retail / PC
                t = min(max(t, 0), tMax), 1 target at the segment point; TU t = |t|, fsel min tMax, fsel max 0, the
                segment point closest to parabola(t), then ParabolaVsPoint(tOut, ptOut, parabola, point, 1) (PC
                0x6f96c0, 0..2 targets). Site 0x6fa855 (16 B fchs / fdiv / add esp, 8 / fstp [esp+0x18]) -> clb_jt (the
                moved instructions, then bit clear -> 0x6fa865; bit set -> the TU tail, exit 0x6fa488 with the count).
  bit2 0x04 PT  edge probe, stick part. PhysicsCheckEdgesAndWalls PC 0x5d7fa0 = retail 0x82298780 = TU 0x82294f90:
                retail / PC probe the stick direction whenever tuning +0x628 bit 0x4000 is set (i = -1) and merge it
                into the fan; TU only when the stick magnitude [[0xfadfb0]+0xb0]+0x18 > 0.1 and as its own probe,
                skipped when ((first - step - stick) / 2pi - floor) * 2pi < 0.1 (TU +0x4cc..+0x4dc, +0x5a4..+0x5f8).
                Sites 0x5d84ad (5 B mov eax, [0xfad764]) -> clb_setup (pass mode [S+0x64] = 2), 0x5d8596 (5 B cmp
                byte [esp+0x64], 0) -> clb_loop (follows the pass mode clb_setup wrote).
  bit3 0x08 BE  edge probe, best edge: best score starts at -1.0 (TU +0xc0, [0x82052664]; PC 0.0 at 0x5d80dc) and a
                candidate wins unless score < best (TU +0x14bc blt: the later of equal edges; PC: only score > best).
                clb_setup writes [S+0x13c] = -1.0 and latches the bit for the call; site 0x5d975c (9 B test ah, 5 /
                jp) -> clb_best.
Translation: the fork's run-time plugin (rock-vein plugin 0.11 / 0.12 / 0.13, played since 2026-11-13) instruction by
instruction; no logging, no counters. Assembled with clang (work/ws/dlc2_tuport/exe_build/asmx.py); check_climb.py
decodes it, emu_climb.py runs it.
"""
import sys, struct, hashlib, json, os
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx
src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = '9b92cf01635594c5a9c91c39fd57b61b'
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()
IB = 0x400000
SEC_RVA = 0xE44000; SEC_VA = IB + SEC_RVA; SEC_SIZE = 0x1000; SEC_RAW = len(d)
DATA = SEC_VA; CODE = SEC_VA + 0x100
MASK_DEFAULT = 0x0f
BITS = {'LC': 0x01, 'JT': 0x02, 'PT': 0x04, 'BE': 0x08}
MASK_BITS = {'0x1': 'ledge corner: same box + same segment as the corner partner -> t = floor - 0.001 / floor + 1.01, '
                    'TU 0x8242eeac (stage 46), default on',
             '0x2': 'jump targets on vertical segments: |t|, then ParabolaVsPoint on the segment point, TU 0x823f6b08 '
                    '+0x96c (stage 46), default on',
             '0x4': 'edge probe: stick direction only above magnitude 0.1 and as its own probe, TU 0x82294f90 '
                    '+0x4cc / +0x5a4 (stage 46), default on',
             '0x8': 'edge probe: best score from -1.0, the later of equal edges wins, TU 0x82294f90 +0xc0 / +0x14bc '
                    '(stage 46), default on'}

# ---------------- PE: new section (as patch_combat.py) ----------------
pe = struct.unpack_from('<I', d, 0x3c)[0]; nsec = struct.unpack_from('<H', d, pe + 6)[0]; optsz = struct.unpack_from('<H', d, pe + 20)[0]
opt = pe + 24; sect0 = opt + optsz
assert nsec == 11 and SEC_RAW == 0x62e000, (nsec, hex(SEC_RAW))
soi = struct.unpack_from('<I', d, opt + 56)[0]; assert soi == SEC_RVA, hex(soi)
hdr = sect0 + 40 * nsec; assert d[hdr:hdr + 40] == bytes(40) and hdr + 40 <= 0x1000
assert d[sect0 + 40 * 10:sect0 + 40 * 10 + 8] == b'.tucmb\0\0'
lastva = struct.unpack_from('<I', d, sect0 + 40 * 10 + 12)[0]; assert lastva + 0x1000 == SEC_RVA
struct.pack_into('<8sIIIIIIHHI', d, hdr, b'.tuclb\0\0', SEC_SIZE, SEC_RVA, SEC_SIZE, SEC_RAW, 0, 0, 0, 0, 0xE0000060)
struct.pack_into('<H', d, pe + 6, nsec + 1)
struct.pack_into('<I', d, opt + 56, SEC_RVA + SEC_SIZE)
d += bytes(SEC_SIZE)
secs = []
for i in range(nsec + 1):
    o = sect0 + 40 * i; vs, rva, rs, rp = struct.unpack_from('<IIII', d, o + 8); secs.append((IB + rva, max(vs, rs), rp))
def off(va):
    for a, n, rp in secs:
        if a <= va < a + n: return rp + va - a
    raise ValueError(hex(va))
def rd(va, n): o = off(va); return bytes(d[o:o + n])
def wr(va, b): o = off(va); d[o:o + len(b)] = b

# ---------------- the input as stage 45 has it (the plugin's byte checks, nothing of this is written) ----------------
facts = {
    # ledge corner: entry, argument, partner tests + hooked movss + tracker load, look-ahead call site, lookup, floor
    0x74e5a0: '55' '8bec' '83e4f0' 'a158dbfa00' 'd9ee' '8b88940c0000',
    0x74e5c4: '8b5d08',
    0x74e7c6: '83b8940c000000' '0f8452050000' '83b8ac0e000000' '0f8445050000' '8b88940c0000' '8b4928' 'f7c100000040'
              '8b90ac0e0000' '8b5228' 'c780d00e000000000000' '0f841d050000' 'f7c200000040' '0f8411050000'
              'f30f100d34118400' '8b3558dbfa00',
    0x74ea58: '53',
    0x74eace: 'a158dbfa00' 'd980980c0000' '8b80940c0000' '8b4834' 'd95c242c' '83c101' '894c2414' 'e8fe930300'
              'd944242c' '0f28442464' '83c404' '83f804',
    0x787ef0: '51' '8b4c2408' '56' '8d442404' '50' '68f3010000' '33f6' '68f3010000',
    0x813510: '833d403e0d0100' '0f844f950000' '83ec08',
    0x841134: '0000803f',
    # jump target: ParabolaVsSegment entry, point case, tail, branch flags, general case, PC clamp, position, call
    0x6f9940: '55' '8bec' '83e4f0' '81ec04010000' '8b4508' 'd9ee' '53' 'd95c2410' '8b5d10' '0f280b' '56' '57' '8b7d0c'
              '0f2807' '894c244c' '8bf2' '0f5cc8' '8d4c2460' '89442448',
    0x6f9987: '8b5518' '8b44244c' '8b4c2448' '52' '57' '56' '50' '51' 'e824fdffff' '83c414',
    0x6fa476: 'd9442418' '89780c' '8b442448' 'd918' 'b801000000' '5f' '5e' '5b' '8be5' '5d' 'c3',
    0x6fa48f: '84d2' '0f848b040000' '807c242f00' 'ddd8' 'ddd8' '0f8499030000',
    0x6fa83f: '8d8c24c0000000' 'ddd9' '51' 'ddd8' '8d542454' '52' 'e84b78d3ff' 'd9e0' 'd8b424a8000000' '83c408' 'd95c2418',
    0x6fa865: 'd9ee' 'd8542418' 'dfe0' 'f6c441' '7506' 'd95c2418' 'eb02' 'ddd8' 'd94624' '83ec08' 'd95c2404' 'd9442420'
              'd91c24' 'e8e0a8d3ff' 'd95c2420',
    0x6fa894: '53' 'd9442424' 'f30f10442424' 'dd05c0138400' '57' 'd8c9' '8d8424a0000000' '0fc6c000' '0f59442460'
              '0f58842490000000' 'dec9' '50' '8d4c2444' 'd99c24b4000000' 'f30f108c24b4000000' '0fc6c900'
              '0f598c2404010000',
    0x6fa8e3: '51' '8d9424b8000000' '0f58c1' '52' '0f298424ac000000' 'e86402d7ff' 'ddd8' '8b7c2458' '8b742450' '83c41c'
              '8b44244c' '8b4c2430' '8b542438' '8908' '897004' '895008' 'e954fbffff',
    0x6f96c0: '55' '8bec' '83e4f0' '83ec54' '8b4508' '8b4d0c' '53' '8b5d10' '0f281b',
    0x46ab60: '55' '8bec' '83e4f0' '83ec1c' '8b4518' 'd9ee' '8b5514' 'd9c0' '0f2808' '0f2812',
    # edge probe: entry, best init, stick direction, setup, fan, loop head, probe, loop end, best test
    0x5d7fa0: '55' '8bec' '83e4f0' '81ec34030000',
    0x5d80c5: 'd9ee' '89bc2430010000' 'd99424c8000000' '89bc2438010000' 'd99c243c010000',
    0x5d837b: '8b0db0dffa00' '818c24a000000000001000' '83c150' 'e8fc361100' 'd99c24ec000000' '8b15b0dffa00' 'd9ee'
              '8b82b0000000' 'd85018',
    0x5d84ad: 'a164d7fa00' '33d2' '66f780280600000040' 'c644246400' '7408' 'c644246401' '83caff' '8b4c2448',
    0x5d8563: '0fbfc0' 'd99c24e8000000' '3bd0' 'c644246300' '89542468' '0f8d0e130000',
    0x5d8596: '807c246400' 'db442468' 'd88c24a4000000' 'd88424e8000000' 'd95c2420' '0f84a9000000' '807c246300'
              '0f859e000000' 'd98424ec000000',
    0x5d8660: 'd9442420' 'e8b7ad2300',
    0x5d9839: 'ddd8' '8b1564d7fa00' '8b442468' '0fbf8a00060000' '83c001' '3bc1' '89442468' '0f8c39edffff',
    0x5d9751: 'd984243c010000' 'd8d9' 'dfe0' 'f6c405' '0f8ad4000000' '807c242700',
}
for va, hx in facts.items():
    assert rd(va, len(hx) // 2).hex() == hx, (hex(va), rd(va, len(hx) // 2).hex())
FROZEN = dict(tufin=(0x1242000, 0x1000), tuext=(0x1237000, 0xa000), tucmb=(0x1243000, 0x1000))
frozen = {name: rd(a, n) for name, (a, n) in FROZEN.items()}

# ---------------- data of the section ----------------
D_MASK, D_MAGIC, D_HAVE, D_DIR, D_BEST = DATA, DATA + 4, DATA + 8, DATA + 0xc, DATA + 0x10
N_LEDGE, N_JUMP, N_STICK = DATA + 0x14, DATA + 0x18, DATA + 0x1c   # diagnostics counters (read by the fork's plugin)
CONST = dict(C_MINUS=(DATA + 0x20, 0x3a83126f),    # 0.001f  TU [0x82053608] (f30)
             C_PLUS=(DATA + 0x24, 0x3f8147ae),     # 1.01f   TU [0x8207ddf8]
             C_PROBE=(DATA + 0x28, 0x3dcccccd),    # 0.1f    TU [0x82051c40] (f21): magnitude and angle gate
             C_INV2PI=(DATA + 0x2c, 0x3e22f983),   # 1/2pi   TU [0x8207d6d8] (f18)
             C_2PI=(DATA + 0x30, 0x40c90fdb),      # 2pi     TU [0x82052754]
             C_HALF=(DATA + 0x34, 0x3f000000),     # 0.5f    TU f29 (0.5 t^2 of the parabola position)
             C_SIGN=(DATA + 0x38, 0x80000000))     # sign bit (fneg)
wr(D_MASK, struct.pack('<I', MASK_DEFAULT)); wr(D_MAGIC, b'CLB1')
for name, (va, bits) in CONST.items(): wr(va, struct.pack('<I', bits))
BEST_START = 0xbf800000                            # -1.0f   TU [0x82052664] (f20)

SYMS = dict(MB=D_MASK, D_HAVE=D_HAVE, D_DIR=D_DIR, D_BEST=D_BEST, N_LEDGE=N_LEDGE, N_JUMP=N_JUMP, N_STICK=N_STICK, ONE=0x841134,
            TRACKER=0xfadb58, LOOKAHEAD=0x787ef0, FLOOR=0x813510, LEDGE_BACK=0x74e81c,
            JT_NEXT=0x6fa865, JT_EXIT=0x6fa488, CLOSEST=0x46ab60, PVPOINT=0x6f96c0,
            TUNING=0xfad764, FILTERED=0xfadfb0, SETUP_PC=0x5d84b2, SETUP_NEXT=0x5d84cc, LOOP_NEXT=0x5d859b,
            PROBE_ANGLE=0x5d8660, PROBE_CONTINUE=0x5d983b, BEST_ACCEPT=0x5d9765, BEST_SKIP=0x5d9839)
SYMS.update({name: va for name, (va, bits) in CONST.items()})
SAVE = '\n'.join('  movdqu xmmword ptr [esp+%#x], xmm%d' % (16 * k, k) for k in range(8))
LOAD = '\n'.join('  movdqu xmm%d, xmmword ptr [esp+%#x]' % (k, 16 * k) for k in range(8))
ASM = r'''
.globl clb_ledge
clb_ledge:                         # bit0, site 0x74e814: eax = tracker, ebx = argument, x87 empty - TU 0x8242eeac..0x8242ef40
  test byte ptr [MB], 0x01
  je .Ll_moved
  pushad
  sub esp, 0x80
SAVE
  push ebx
  call LOOKAHEAD                   # TU 0x8242eebc: dir, once per pass
  add esp, 4
  mov dword ptr [D_DIR], eax
  mov byte ptr [D_HAVE], 1
  mov esi, dword ptr [TRACKER]
  mov ecx, dword ptr [esi+0xc94]
  cmp ecx, dword ptr [esi+0xeac]   # TU 0x8242eed0: partner box == box
  jne .Ll_done
  sub esp, 0x10
  fld dword ptr [esi+0xeb0]
  fstp qword ptr [esp]
  call FLOOR
  fstp dword ptr [esp+8]           # floorf(partner t)
  fld dword ptr [esi+0xc98]
  fstp qword ptr [esp]
  call FLOOR
  fstp dword ptr [esp+0xc]         # floorf(t)
  movss xmm0, dword ptr [esp+8]
  movss xmm1, dword ptr [esp+0xc]
  add esp, 0x10
  ucomiss xmm0, xmm1               # TU 0x8242eef8 fcmpu / bne (unordered = not equal)
  jp .Ll_done
  jne .Ll_done
  cmp dword ptr [D_DIR], 4
  jne .Ll_plus
  subss xmm1, dword ptr [C_MINUS]  # TU 0x8242ef18: floor - 0.001
  jmp .Ll_store
.Ll_plus:
  addss xmm1, dword ptr [C_PLUS]   # TU 0x8242ef38: floor + 1.01
.Ll_store:
  movss dword ptr [esi+0xc98], xmm1
  inc dword ptr [N_LEDGE]          # diagnostics: nudges done (wraps)
.Ll_done:
LOAD
  add esp, 0x80
  popad
.Ll_moved:
  movss xmm1, dword ptr [ONE]      # the moved instruction of 0x74e814
  jmp LEDGE_BACK

.globl clb_look
clb_look:                          # call at 0x74eaed instead of 0x787ef0 - TU 0x8242f094 reuses r30
  cmp byte ptr [D_HAVE], 0
  je .Lk_call
  mov byte ptr [D_HAVE], 0
  mov eax, dword ptr [D_DIR]
  ret
.Lk_call:
  jmp LOOKAHEAD

.globl clb_jt
clb_jt:                            # bit1, site 0x6fa855: st0 = dot, its two arguments on the stack - TU 0x823f6b08 +0x96c
  test byte ptr [MB], 0x02
  fchs                             # the moved instructions (x87 and lea keep the flags of the test)
  fdiv dword ptr [esp+0xa8]
  lea esp, [esp+8]
  fstp dword ptr [esp+0x18]
  je JT_NEXT                       # bit clear: the PC clamp max(t, 0) / min(t, tMax)
  inc dword ptr [N_JUMP]           # diagnostics: title-update cases (wraps)
  movss xmm0, dword ptr [esp+0x18]
  xorps xmm1, xmm1
  comiss xmm0, xmm1                # TU +0x988: t >= 0 or |t|
  jae .Lj_abs
  movss xmm2, dword ptr [C_SIGN]
  xorps xmm0, xmm2
.Lj_abs:
  movss xmm2, dword ptr [esi+0x24] # tMax
  movaps xmm3, xmm2
  subss xmm3, xmm0
  comiss xmm3, xmm1                # fsel f11, tMax - t, t, tMax
  jae .Lj_min
  movaps xmm0, xmm2
.Lj_min:
  comiss xmm0, xmm1                # fsel f0, f11, f11, 0
  jae .Lj_max
  xorps xmm0, xmm0
.Lj_max:
  movss dword ptr [esp+0x18], xmm0
  movaps xmm1, xmm0
  mulss xmm1, xmm0
  mulss xmm1, dword ptr [C_HALF]   # 0.5 t^2
  shufps xmm0, xmm0, 0
  movups xmm2, xmmword ptr [esp+0x50]
  mulps xmm2, xmm0                 # t x velocity
  movups xmm3, xmmword ptr [esp+0x80]
  addps xmm2, xmm3                 # + origin
  shufps xmm1, xmm1, 0
  movups xmm3, xmmword ptr [esp+0xf0]
  mulps xmm3, xmm1                 # + 0.5 t^2 x gravity
  addps xmm2, xmm3
  movups xmmword ptr [esp+0x90], xmm2
  push ebx                         # closest point on the segment (A edi, B ebx) to parabola(t)
  push edi
  lea eax, [esp+0x98]
  push eax
  lea eax, [esp+0x3c]
  push eax
  lea eax, [esp+0xb0]
  push eax
  call CLOSEST
  add esp, 0x14
  fstp st(0)
  push 1                           # TU li r6, 1
  lea eax, [esp+0x34]
  push eax
  push esi
  push dword ptr [esp+0x58]        # ptOut
  push dword ptr [esp+0x58]        # tOut
  call PVPOINT                     # 0..2 targets
  add esp, 0x14
  jmp JT_EXIT                      # pop edi / esi / ebx, mov esp, ebp, pop ebp, ret - eax = count

.globl clb_setup
clb_setup:                         # bits 3 / 2, site 0x5d84ad: S = esp, x87 empty - TU 0x82294f90 +0xc0, +0x4c8..+0x4dc
  test byte ptr [MB], 0x08
  setne byte ptr [D_BEST]          # the best-edge rule of this call
  je .Ls_translate
  mov dword ptr [esp+0x13c], BEST_START
.Ls_translate:
  mov eax, dword ptr [TUNING]      # the moved instruction
  test byte ptr [MB], 0x04
  je SETUP_PC                      # bit clear: the PC setup 0x5d84b2..0x5d84cb
  mov byte ptr [esp+0x64], 2       # pass mode 2 = title-update pass (clb_loop)
  xor edx, edx
  test word ptr [eax+0x628], 0x4000
  je SETUP_NEXT
  mov ecx, dword ptr [FILTERED]
  test ecx, ecx
  je SETUP_NEXT
  mov ecx, dword ptr [ecx+0xb0]
  test ecx, ecx
  je SETUP_NEXT
  fld dword ptr [C_PROBE]
  fld dword ptr [ecx+0x18]         # stick magnitude
  fucomip st, st(1)
  fstp st(0)
  jp .Ls_stick                     # unordered: probe (TU ble not taken)
  jbe SETUP_NEXT                   # magnitude <= 0.1: no stick probe
.Ls_stick:
  or edx, -1                       # start at i = -1
  jmp SETUP_NEXT

.globl clb_loop
clb_loop:                          # site 0x5d8596 (loop head, x87 empty): follows the pass mode clb_setup wrote
  cmp byte ptr [esp+0x64], 2
  je .Lp_tu
  cmp byte ptr [esp+0x64], 0       # the moved instruction (PC pass)
  jmp LOOP_NEXT
.Lp_tu:
  cmp dword ptr [esp+0x68], -1
  je .Lp_stick
  cmp eax, eax                     # ZF = 1: the PC's own fan angle, no merge
  jmp LOOP_NEXT
.Lp_stick:                         # i = -1: TU +0x5a0..+0x5f8
  pushad
  sub esp, 0x80
SAVE
  sub esp, 0x10
  movss xmm0, dword ptr [esp+0x198]    # S+0xe8 first
  subss xmm0, dword ptr [esp+0x154]    # - S+0xa4 step
  subss xmm0, dword ptr [esp+0x19c]    # - S+0xec stick
  mulss xmm0, dword ptr [C_INV2PI]
  movss dword ptr [esp+8], xmm0
  cvtss2sd xmm1, xmm0
  movsd qword ptr [esp], xmm1
  call FLOOR
  fstp dword ptr [esp+0xc]
  movss xmm0, dword ptr [esp+8]
  subss xmm0, dword ptr [esp+0xc]
  mulss xmm0, dword ptr [C_2PI]
  add esp, 0x10
  ucomiss xmm0, dword ptr [C_PROBE]    # TU +0x5e4 fcmpu / blt: skip when d < 0.1
  jp .Lp_probe
  jb .Lp_skip
.Lp_probe:
  inc dword ptr [N_STICK]              # diagnostics: stick probes (wraps)
  mov eax, dword ptr [esp+0x18c]       # S+0xec stick direction
  mov dword ptr [esp+0xc0], eax        # S+0x20 probe angle
LOAD
  add esp, 0x80
  popad
  jmp PROBE_ANGLE
.Lp_skip:
LOAD
  add esp, 0x80
  popad
  fldz                             # the loop end pops one x87 value (as 0x5d988c)
  jmp PROBE_CONTINUE

.globl clb_best
clb_best:                          # site 0x5d975c: ah = status of fld best / fcomp score - TU +0x14bc blt
  cmp byte ptr [D_BEST], 0
  je .Lb_pc
  test ah, 0x45
  je BEST_SKIP                     # score < best
  jmp BEST_ACCEPT
.Lb_pc:
  test ah, 5                       # the moved instructions: only score > best
  jp BEST_SKIP
  jmp BEST_ACCEPT
'''.replace('SAVE', SAVE).replace('LOAD', LOAD).replace('BEST_START', hex(BEST_START))
code, labels = asmx.assemble(ASM, CODE, SYMS)
assert CODE + len(code) <= SEC_VA + SEC_SIZE, len(code)
assert labels['clb_ledge'] == CODE
ENTRIES = dict(clb_ledge='LC', clb_jt='JT', clb_setup='BE')
for name, part in ENTRIES.items():                                           # the marker of every main entry
    o = labels[name] - CODE
    assert code[o:o + 7] == b'\xf6\x05' + struct.pack('<I', D_MASK) + bytes([BITS[part]]), name
wr(CODE, code)
SITES = []
def pat(va, old, new):
    assert rd(va, len(old)) == old, (hex(va), rd(va, len(old)).hex(), old.hex())
    assert len(old) == len(new)
    wr(va, new); SITES.append((va, len(old), old.hex(), new.hex()))
def rel32(at, to):
    return struct.pack('<i', to - (at + 5))
pat(0x74e814, bytes.fromhex('f30f100d34118400'), b'\xe9' + rel32(0x74e814, labels['clb_ledge']) + b'\xcc' * 3)
pat(0x74eaed, bytes.fromhex('e8fe930300'), b'\xe8' + rel32(0x74eaed, labels['clb_look']))
pat(0x6fa855, bytes.fromhex('d9e0d8b424a800000083c408d95c2418'), b'\xe9' + rel32(0x6fa855, labels['clb_jt']) + b'\xcc' * 11)
pat(0x5d84ad, bytes.fromhex('a164d7fa00'), b'\xe9' + rel32(0x5d84ad, labels['clb_setup']))
pat(0x5d8596, bytes.fromhex('807c246400'), b'\xe9' + rel32(0x5d8596, labels['clb_loop']))
pat(0x5d975c, bytes.fromhex('f6c4050f8ad4000000'), b'\xe9' + rel32(0x5d975c, labels['clb_best']) + b'\xcc' * 4)
for name, (a, n) in FROZEN.items():
    assert rd(a, n) == frozen[name], name + ' changed'
open(dst, 'wb').write(d)
md5 = hashlib.md5(d).hexdigest()
sec_md5 = hashlib.md5(d[SEC_RAW:SEC_RAW + SEC_SIZE]).hexdigest()
man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
           section=dict(name='.tuclb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE), md5=sec_md5),
           header=dict(number_of_sections=nsec + 1, size_of_image=hex(SEC_RVA + SEC_SIZE), section_header=hex(IB + hdr)),
           sites=[(hex(a), n, o, nw) for a, n, o, nw in SITES], labels={k: hex(v) for k, v in labels.items()},
           data=dict(mask=hex(D_MASK), mask_file_offset=hex(off(D_MASK)), mask_default=hex(MASK_DEFAULT),
                     mask_bits=MASK_BITS, magic=hex(D_MAGIC), have=hex(D_HAVE), dir=hex(D_DIR), best=hex(D_BEST),
                     counters=dict(ledge_nudges=hex(N_LEDGE), jump_tu_cases=hex(N_JUMP), stick_probes=hex(N_STICK)),
                     constants={k: [hex(v[0]), hex(v[1])] for k, v in CONST.items()}, bits={k: hex(v) for k, v in BITS.items()}),
           entries={k: dict(va=hex(labels[k]), part=v, bit=hex(BITS[v])) for k, v in ENTRIES.items()},
           code=hex(CODE), code_len=len(code), code_hex=code.hex(),
           free_code=[hex(CODE + len(code)), hex(SEC_VA + SEC_SIZE)])
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, 'code %d B at %#x, free code %d B behind it, section md5 %s' % (
    len(code), CODE, SEC_VA + SEC_SIZE - CODE - len(code), sec_md5))
for k, v in sorted(labels.items(), key=lambda x: x[1]): print('  %-12s %#x' % (k, v))
