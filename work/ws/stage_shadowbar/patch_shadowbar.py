#!/usr/bin/env python3
"""patch_shadowbar.py IN.exe OUT.exe  -- stage 59 `shadowbar` (number provisional): the three answers the title update's HUD
script asks for before it colours the shadow meter of DLC 2. IN = stage 58 `slowcam` (patch_slowcam.py), md5
ddc07aaaee3b2d6e8ed6fb301e845245. New code and one mask cell go into the free end of the shadow power's own data block in
.tuext (0x123d9b8 .. 0x123db00, no new section, the PE header is not touched); outside it three pointers change. .tucmb with
its mask, .tufin, .tuclb and the code of every other stage stay byte-equal.

The title update added four functions to the script class `larabase`. Stage 7 `dlc2data` binds them (0x83dc80), but only
with placeholders, because the shadow power came later (stages s1 .. s8). Three of them have a caller, the HUD script:

  function          TU           answer                                                        placeholder
  f71 strike ready  0x824aa0a0   meter flag 8 and value > tuning +0x70 * 0.01 * tuning +0x10      0x83dce0: always 0
  f72 can start     0x824aa120   CanActivate 0x823d8120, which also clears flag 0x200 on a yes     0x83dcf0: always 0
  f73 delay left    0x824aa150   the refill delay, meter +0x10, never below 0.0                    0x83dd00: always 0.0

This stage answers with the shadow power of the exe: `sh_gets` 0x123db1f (the meter of this game, 0 without the doppelganger),
`sh_canact` 0x123dcf1 (= 0x823d8120, the function the power itself asks) and the tuning block 0x123d790 of stage s2. f70
0x824aa060 has no caller in the title update; its placeholder stays.

  no meter yet     the title update makes the meter together with the player tracker, with flags 0 (0x82409c9c). The exe
                   makes it in the first update of Lara. Until then f72 says what a new meter says: yes. f71 and f73 say 0.
  not DLC 2        the tuning is not loaded in the title update, so f71, f72 and f73 say 0. In the exe the byte
                   [0xfadb58]+0x1244 stands for it (written by stage 8 `tuload`).

Native functions are cdecl (instance, -, arguments, result): result at [esp+0x10], a bool is one byte, a float a dword.
Mask cell 0x123d9b8 (file offset 0x6279b8), default 1: bit 0 clear = the placeholders answer again. Marker `SHB1` behind it.
Assembled with clang (work/ws/dlc2_tuport/exe_build/asmx.py); check_shadowbar.py decodes it, emu_shadowbar.py runs it.
The HUD script that asks comes with the data step B349_shadowhud. With this exe and the older script nothing changes.
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx   # noqa: E402

IN_MD5 = 'ddc07aaaee3b2d6e8ed6fb301e845245'
OUT_MD5 = '628efba8a08a7fcea0c4522d683eb177'
IB = 0x400000
FREE = (0x123d9b8, 0x123db00)                                                # end of the data block of .tuext, behind K2
MASK, MASK_DEFAULT, MARK, CODE = 0x123d9b8, 1, b'SHB1', 0x123d9c0
GAME, FLAG = 0xfadb58, 0x1244                                                # player tracker, its doppelganger byte
SH_GETS, SH_CANACT, SPTR, GKEY = 0x123db1f, 0x123dcf1, 0x123d700, 0x123d704
TUNING, CENT = 0x123d790, 0x123d84c                                          # stage s2: parameters of the power, 0.01
PLACEHOLDER = {'f71': 0x83dce0, 'f72': 0x83dcf0, 'f73': 0x83dd00}
SITES = {'f71': 0x83dca2, 'f72': 0x83dcb0, 'f73': 0x83dcbe}                  # operand of `push function` in the binder of stage 7
LABELS = {'f71': 'sb59_strike', 'f72': 'sb59_canstart', 'f73': 'sb59_delay'}
FLOATS = {TUNING + 0x10: 1000.0, TUNING + 0x28: 150.0, TUNING + 0x70: 75.0}
FACTS = {
    0x83dc80: '8b461c' '8b4008' '8b4038' '85c0' '743e' '8378fc4a' '7238',    # a script with 74 functions, or nothing
    0x83dc93: '68d0dc8300' '6a46' '8bce' 'e84f8cd3ff',                       # bind f70 .. f73
    0x83dca1: '68e0dc8300' '6a47' '8bce' 'e8418cd3ff',
    0x83dcaf: '68f0dc8300' '6a48' '8bce' 'e8338cd3ff',
    0x83dcbd: '6800dd8300' '6a49' '8bce' 'e8258cd3ff' '5f' '5e' 'c20400',
    0x83dce0: '8b4c2410' '85c9' '7403' 'c60100' 'c3',                        # placeholders: result 0, null result = nothing
    0x83dcf0: '8b4c2410' '85c9' '7403' 'c60100' 'c3',
    0x83dd00: '8b4c2410' '85c9' '7406' 'c70100000000' 'c3',
    0x5768f0: '8b411c' '8b4808' '8b442404' '8d14c500000000' '2bd0' '8b4138' '8b4c2408' '894c9014' 'c20800',
    SH_GETS: 'a158dbfa00' '85c0' '7417' '80b84412000000' '740e' '390504d72301' '7506' 'a100d72301' 'c3' '31c0' 'c3',
    SH_CANACT: '8b4604' 'a900020000' '740e' 'f30f104608' '0f2f05b8d72301' '760e' '25fffdffff' '894604' 'b801000000' 'c3' '31c0' 'c3',
    CENT: '0ad7233c',                                                        # 0.01, the same word as TU 0x820536ec
}
ASM = r'''
.globl sb59_strike
sb59_strike:                       # f71, TU 0x824aa0a0
  test byte ptr [MASK], 1
  je OLD_F71
  call SH_GETS                     # eax = the meter, 0 = none
  test eax, eax
  je OLD_F71
  test byte ptr [eax+4], 8         # the power has filled up to 300 since it was last below
  je OLD_F71
  movss xmm0, dword ptr [TUNING+0x70]
  mulss xmm0, dword ptr [CENT]
  mulss xmm0, dword ptr [TUNING+0x10]
  movss xmm1, dword ptr [eax+8]
  comiss xmm1, xmm0
  jbe OLD_F71
.Lyes:
  mov ecx, dword ptr [esp+0x10]
  test ecx, ecx
  je .Lret
  mov byte ptr [ecx], 1
.Lret:
  ret

.globl sb59_canstart
sb59_canstart:                     # f72, TU 0x824aa120 -> 0x823d8120
  test byte ptr [MASK], 1
  je OLD_F72
  mov eax, dword ptr [GAME]
  test eax, eax
  je OLD_F72
  cmp byte ptr [eax+0x1244], 0
  je OLD_F72
  cmp dword ptr [GKEY], eax        # no meter for this tracker yet: a new one has flags 0
  jne .Lyes
  push esi
  mov esi, dword ptr [SPTR]
  call SH_CANACT                   # al; clears flag 0x200 on a yes, as the TU
  pop esi
  test al, al
  jne .Lyes
  jmp OLD_F72

.globl sb59_delay
sb59_delay:                        # f73, TU 0x824aa150
  test byte ptr [MASK], 1
  je OLD_F73
  call SH_GETS
  test eax, eax
  je OLD_F73
  movss xmm0, dword ptr [eax+0x10]
  xorps xmm1, xmm1
  comiss xmm0, xmm1
  jbe OLD_F73
  mov ecx, dword ptr [esp+0x10]
  test ecx, ecx
  je .Lret
  movss dword ptr [ecx], xmm0
  ret
'''


class Exe:
    def __init__(self, data):
        self.d = bytearray(data)
        pe = struct.unpack_from('<I', data, 0x3c)[0]
        count, table = struct.unpack_from('<H', data, pe + 6)[0], pe + 24 + struct.unpack_from('<H', data, pe + 20)[0]
        rows = [struct.unpack_from('<IIII', data, table + 40 * i + 8) for i in range(count)]
        self.sections = [(IB + rva, raw_size, raw) for _, rva, raw_size, raw in rows]

    def off(self, va):
        return next(raw + va - start for start, size, raw in self.sections if start <= va < start + size)

    def rd(self, va, n):
        return bytes(self.d[self.off(va):self.off(va) + n])

    def wr(self, va, new):
        self.d[self.off(va):self.off(va) + len(new)] = new


def md5(data):
    return hashlib.md5(data).hexdigest()


def check_input(exe):
    for va, want in FACTS.items():
        have = exe.rd(va, len(want) // 2).hex()
        assert have == want, (hex(va), have, want)
    for va, want in FLOATS.items():
        assert exe.rd(va, 4) == struct.pack('<f', want), hex(va)
    assert not any(exe.rd(FREE[0], FREE[1] - FREE[0])), 'the end of the data block is not free'


def assemble():
    symbols = dict(MASK=MASK, GAME=GAME, SH_GETS=SH_GETS, SH_CANACT=SH_CANACT, SPTR=SPTR, GKEY=GKEY, TUNING=TUNING, CENT=CENT)
    symbols.update({'OLD_' + name.upper(): va for name, va in PLACEHOLDER.items()})
    code, labels = asmx.assemble(ASM, CODE, symbols)
    assert CODE + len(code) <= FREE[1], len(code)
    return code, labels


def main(source, target):
    before = open(source, 'rb').read()
    assert md5(before) == IN_MD5, 'unexpected IN ' + md5(before)
    exe = Exe(before)
    check_input(exe)
    code, labels = assemble()
    exe.wr(MASK, struct.pack('<I', MASK_DEFAULT) + MARK)
    exe.wr(CODE, code)
    sites = []
    for name, va in SITES.items():
        old, new = struct.pack('<I', PLACEHOLDER[name]), struct.pack('<I', labels[LABELS[name]])
        assert exe.rd(va, 4) == old, name
        exe.wr(va, new)
        sites.append([hex(va), 4, old.hex(), new.hex()])
    declared = [(exe.off(va), exe.off(va) + 4) for va in SITES.values()] + [(exe.off(MASK), exe.off(CODE) + len(code))]
    changed = [i for i in range(len(before)) if exe.d[i] != before[i]]
    assert len(exe.d) == len(before) and all(any(lo <= i < hi for lo, hi in declared) for i in changed), 'stray bytes'
    result = md5(exe.d)
    assert result == OUT_MD5, 'unexpected OUT ' + result
    with open(target, 'wb') as handle:
        handle.write(exe.d)
    manifest = dict(
        input=os.path.basename(source), input_md5=md5(before), output=os.path.basename(target), md5=result, sites=sites,
        labels={k: hex(v) for k, v in labels.items()}, code=hex(CODE), code_len=len(code), code_hex=code.hex(),
        data=dict(mask=hex(MASK), mask_file_offset=hex(exe.off(MASK)), mask_default=hex(MASK_DEFAULT), marker=MARK.decode(),
                  mask_bits={'0x1': 'larabase f71 / f72 / f73 answer from the shadow power, as the TU (stage 59)'}),
        changed_bytes=len(changed), free_code=[[hex(CODE + len(code)), hex(FREE[1])]])
    with open(os.path.splitext(target)[0] + '.json', 'w') as handle:
        json.dump(manifest, handle, indent=1)
    print('ok', target, result, 'code %d B at %#x, %d bytes changed' % (len(code), CODE, len(changed)))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
