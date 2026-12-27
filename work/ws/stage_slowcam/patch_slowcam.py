#!/usr/bin/env python3
"""patch_slowcam.py IN.exe OUT.exe  -- stage 58 `slowcam` (number provisional): two parts of the title update's shadow
power that no earlier stage translates. IN = stage 57 `grenade` (patch_grenade.py), md5
c1f8684555ab4ed9efdf9a43d92fb500. New code goes behind the stage 57 code in .tucmb, two diagnostics cells in front of the
stage 57 cells (no new section, the PE header is not touched); outside it five .text sites and one site in the stage 28
code of .tufx. The stage 38 .. 57 code, sites and cells stay byte-equal.

SLOWCAM  bit 27  the cameras run on the frame time without the slow motion.
  gt = PC 0xe7f088 = TU 0x82efb458 = retail Xbox 0x82efb358; gt+0x100 = frame time * world time scale (PC 0xe7f188),
  gt+0x118 = the world time scale (PC 0xe7f1a0). Retail and PC start the cameras with gt+0x100 / 30. The title update
  divides by the scale first, at these five places (`lfs 0x100; lfs 0x118; fdivs; fmuls 1/30`), with no test of the scale
  and none of the doppelganger flag:
    PC site    PC function                              TU (fdivs)                retail Xbox (no division)
    0x5f3c79   camera manager 0x5f3c70 (vtable +0x28)   0x822ad048 (0x822ad078)   0x822affd8
    0x5fe30a   LaraCamera 0x5fe2d0                      0x822beeb8 (0x822bef08)   0x822c1678
    0x6026ca   LaraCameraRewrite 0x602690               0x822c39c8 (0x822c3a18)   0x822c6720
    0x6044aa   LaraCombatCamera 0x604470                0x822c79d0 (0x822c7a28)   0x822ca700
    0x5f339e   camera shake pool 0x5f3390               0x822af4d8 (0x822af51c)   0x822b2408
  Each site is `fld dword ptr [0xe7f188]` (6 B) -> `call sc58_frame; nop`. The `fdiv qword ptr [30.0]` behind it stays.
CINELOOK bit 28  the doppelganger's model knows that a cinematic runs.
  Behind GlobalParams[7] (stage 28) the title update sets InstanceParams[1] of the player's render model, (1, 0, 0, 0) while a
  cinematic runs and 0 otherwise (TU 0x8247498c .. 0x82474a20, no retail counterpart). Fourteen shader libraries of
  doppelganger_casual.drm multiply their rim light by 1 - InstanceParams[1].x. Site 0x1241b7e in the stage 28 code,
  `call dword ptr [eax+0x84]` (6 B) -> `jmp sc58_cine; nop`: the replaced call, then the TU's block, then back to
  0x1241b84. The path to this site already has the TU's conditions (tracker, doppelganger, tuning, renderer).
Mask dword .tucmb+0x0 = 0x1243000, default 0x7fffffc -> 0x1ffffffc; bits 27 / 28 tested in byte 0x1243003 (0x08 / 0x10).
Diagnostics (run time only, nothing in the exe reads them; 0 in the file): 0x1243fe0 count of divided reads with a scale
that is not 1, 0x1243fe4 count of InstanceParams[1] = (1, 0, 0, 0).
Assembled with clang (work/ws/dlc2_tuport/exe_build/asmx.py); check_slowcam.py decodes it, emu_slowcam.py runs it.
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx   # noqa: E402

IN_MD5 = 'c1f8684555ab4ed9efdf9a43d92fb500'
OUT_MD5 = 'ddc07aaaee3b2d6e8ed6fb301e845245'
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1243000, 0x62d000, 0x1000
MASK_IN, MASK_DEFAULT = 0x7fffffc, 0x1ffffffc
CODE57_END = 0x1243ebc
CODE = 0x1243ec0                                                             # stage 58 code, behind the stage 57 code
CELLS = 0x1243fe0                                                            # 2 diagnostics cells, before those of 57
CELLS57 = 0x1243fe8
BIT_SLOWCAM, BIT_CINELOOK = 0x08, 0x10                                       # bits 27 / 28, in byte 0x1243003
MASK_BITS = {'0x8000000': 'camera manager, LaraCamera, LaraCameraRewrite, LaraCombatCamera and the camera shake pool '
                          'divide the frame time by the world time scale, as the TU (stage 58)',
             '0x10000000': 'InstanceParams[1] of the player model = (1, 0, 0, 0) in a cinematic, else 0, as the TU '
                           '(stage 58)'}
FRAME, SCALE = 0xe7f188, 0xe7f1a0
FRAME_SITES = {0x5f3c79: 'camera manager', 0x5fe30a: 'LaraCamera', 0x6026ca: 'LaraCameraRewrite',
               0x6044aa: 'LaraCombatCamera', 0x5f339e: 'camera shake pool'}
FRAME_OLD = bytes.fromhex('d90588f1e700')                                    # fld dword ptr [0xe7f188]
CINE_SITE, CINE_OLD, CINE_BACK = 0x1241b7e, bytes.fromhex('ff9084000000'), 0x1241b84
FACTS = {
    0x5f3c70: '55' '8bec' '83e4f0' '83ec14' 'd90588f1e700' '53' 'dc35b8398400' '56' '8bf1' '807e7e00',
    0x5fe2f2: '85c0' '7514' 'e8df5ac400' 'eb0d',                              # the stage 52 fallback in front of the site
    0x5fe30a: 'd90588f1e700' '0f288300010000' 'dc35b8398400',
    0x6026ca: 'd90588f1e700' '0f288300010000' 'dc35b8398400',
    0x6044aa: 'd90588f1e700' '8d7810' 'dc35b8398400',
    0x5f3390: '51' '803d43f1e70006' '7504' 'd9ee' 'eb0c' 'd90588f1e700' 'dc35b8398400' '56' 'd95c2404',
    0x5da595: 'd91da0f1e700' 'd905a0f1e700' 'd9c0' 'd80d94f1e700' 'd91d94f1e700' 'd80d88f1e700' 'd91d88f1e700',
    0x773a79: '56' '8b7508' '85f6' '57',                                      # esi = the player instance
    0x773bea: 'e95edeac00',                                                  # -> stage 28 code 0x1241a4d
    0x1241b6d: '8d442410' '50' '6a01' '6a07' '8b0d7c40a100' '8b01' 'ff9084000000' '5f' '5e' '89ec' '5d' 'c3',
    0x5b6abd: '8b8144020000' '8b5004' '0fbe8a34020000' '8b5010' '8b0c8a',     # current render model of an instance
    0x4f4f60: '55' '8bec' '83e4f0' '83ec0c' '56' '8bf1',                      # model vtable +0x50: InstanceParams[i] = *v
    0x4f4fb2: '8b5508' '8b450c' '0f2800' 'c1e204' '03561c' '5e' '0f2902' '8be5' '5d' 'c20800',
    0x8497b4: '604f4f00',                                                    # PCRenderModelInstance vtable 0x849764 +0x50
    0x453f00: 'a1c0f1e700' '85c0' '7418' '80b8dd00000000' '740c' '83782cff' '7406',    # "a cinematic runs"
}
ASM = r'''
.globl sc58_frame
sc58_frame:                        # call from the five sites: st0 = the camera's frame time; no register changed
  fld dword ptr [FRAME]            # the replaced instruction
  test byte ptr [MB3], %(SLOW)#x   # bit 27 clear: stage 57
  je .Lf_done
  fdiv dword ptr [SCALE]           # TU: lfs 0x118; fdivs - no test of the scale
  cmp dword ptr [SCALE], 0x3f800000
  je .Lf_done
  inc dword ptr [CNT_SLOW]
.Lf_done:
  ret
.globl sc58_cine
sc58_cine:                         # jmp from 0x1241b7e: esi = the player instance, stack as for the replaced call
  call dword ptr [eax+0x84]        # the replaced call: GlobalParams[7]
  test byte ptr [MB3], %(CINE)#x   # bit 28 clear: stage 57
  je .Lc_done
  mov ecx, dword ptr [esi+0x244]   # TU 0x8247498c
  test ecx, ecx
  je .Lc_done
  mov eax, dword ptr [ecx+4]
  movsx eax, byte ptr [eax+0x234]
  mov ecx, dword ptr [ecx+0x10]
  mov ecx, dword ptr [ecx+eax*4]   # the current render model
  test ecx, ecx
  je .Lc_done
  mov eax, offset VEC_OFF
  mov edx, dword ptr [CINEMATIC]   # TU 0x824749c0: a cinematic object, its byte +0xdd set, +0x2c not -1
  test edx, edx
  je .Lc_set
  cmp byte ptr [edx+0xdd], 0
  je .Lc_set
  cmp dword ptr [edx+0x2c], -1
  je .Lc_set
  mov eax, offset VEC_ON
  inc dword ptr [CNT_CINE]
.Lc_set:
  mov edx, dword ptr [ecx]
  push eax
  push 1
  call dword ptr [edx+0x50]        # InstanceParams[1] = *eax (ret 8)
.Lc_done:
  jmp CINE_BACK
''' % dict(SLOW=BIT_SLOWCAM, CINE=BIT_CINELOOK)


class Image:
    """a PE file with access by virtual address"""

    def __init__(self, data):
        self.d = bytearray(data)
        pe = struct.unpack_from('<I', self.d, 0x3c)[0]
        self.count = struct.unpack_from('<H', self.d, pe + 6)[0]
        self.first = pe + 24 + struct.unpack_from('<H', self.d, pe + 20)[0]
        self.secs = []
        for i in range(self.count):
            size, rva, raw_size, raw = struct.unpack_from('<IIII', self.d, self.first + 40 * i + 8)
            self.secs.append((IB + rva, max(size, raw_size), raw))

    def off(self, va):
        for start, size, raw in self.secs:
            if start <= va < start + size:
                return raw + va - start
        raise ValueError(hex(va))

    def rd(self, va, n):
        o = self.off(va)
        return bytes(self.d[o:o + n])

    def wr(self, va, data):
        o = self.off(va)
        self.d[o:o + len(data)] = data


def rel32(at, to):
    return struct.pack('<i', to - (at + 5))


def check_input(image):
    head = image.first + 40 * 10
    assert image.count == 13 and image.d[head:head + 8] == b'.tucmb\0\0', image.count
    assert struct.unpack_from('<I', image.d, head + 36)[0] & 0x80000000, '.tucmb not writable (diagnostics cells)'
    assert image.rd(SEC_VA, 8) == struct.pack('<I', MASK_IN) + b'CMB1', image.rd(SEC_VA, 8).hex()
    assert image.rd(CODE57_END - 5, 5).hex() == 'e9089324ff', 'stage 57 code end'
    assert not any(image.rd(CODE57_END, SEC_VA + SEC_SIZE - CODE57_END)), 'behind the stage 57 code not free'
    for va, text in FACTS.items():
        assert image.rd(va, len(text) // 2).hex() == text, (hex(va), image.rd(va, len(text) // 2).hex(), text)
    for va in FRAME_SITES:
        assert image.rd(va, 6) == FRAME_OLD, hex(va)
    assert image.rd(CINE_SITE, 6) == CINE_OLD


def build(image):
    """the code, its labels and the two vectors behind it"""
    symbols = dict(MB3=SEC_VA + 3, FRAME=FRAME, SCALE=SCALE, CNT_SLOW=CELLS, CNT_CINE=CELLS + 4, CINEMATIC=0xe7f1c0,
                   CINE_BACK=CINE_BACK, VEC_OFF=0, VEC_ON=0)
    size = len(asmx.assemble(ASM, CODE, symbols)[0])
    data = (CODE + size + 15) & ~15                                          # movaps reads them: 16-byte aligned
    symbols.update(VEC_OFF=data, VEC_ON=data + 16)
    code, labels = asmx.assemble(ASM, CODE, symbols)
    assert len(code) == size and data + 32 <= CELLS, (len(code), hex(data))
    image.wr(CODE, code)
    image.wr(data, struct.pack('<8f', 0, 0, 0, 0, 1, 0, 0, 0))
    return code, labels, data


def main():
    src, dst = sys.argv[1], sys.argv[2]
    original = open(src, 'rb').read()
    assert hashlib.md5(original).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(original).hexdigest()
    image = Image(original)
    check_input(image)
    code, labels, data = build(image)
    image.wr(SEC_VA, struct.pack('<I', MASK_DEFAULT))
    sites = []
    for va in FRAME_SITES:
        sites.append([hex(va), 6, FRAME_OLD.hex(), (b'\xe8' + rel32(va, labels['sc58_frame']) + b'\x90').hex()])
    sites.append([hex(CINE_SITE), 6, CINE_OLD.hex(), (b'\xe9' + rel32(CINE_SITE, labels['sc58_cine']) + b'\x90').hex()])
    for va, _, _, new in sites:
        image.wr(int(va, 16), bytes.fromhex(new))
    declared = [(int(va, 16), n) for va, n, _, _ in sites] + [(SEC_VA, 4), (CODE, len(code)), (data, 32)]
    ranges = [(image.off(va), image.off(va) + n) for va, n in declared]
    changed = [i for i in range(len(original)) if image.d[i] != original[i]]
    stray = [i for i in changed if not any(low <= i < high for low, high in ranges)]
    assert not stray, 'bytes outside the declared ranges: ' + ', '.join(hex(i) for i in stray[:8])
    assert not any(image.rd(CELLS, SEC_VA + SEC_SIZE - CELLS)), 'diagnostics cells not 0'
    md5 = hashlib.md5(image.d).hexdigest()
    assert md5 == OUT_MD5, 'unexpected OUT ' + md5
    open(dst, 'wb').write(image.d)
    section = dict(name='.tucmb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE),
                   md5=hashlib.md5(image.d[SEC_RAW:SEC_RAW + SEC_SIZE]).hexdigest(), stage57_code=['0x1243e80', hex(CODE57_END)])
    manifest = dict(
        input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5, section=section, sites=sites,
        labels={k: hex(v) for k, v in labels.items()},
        data=dict(mask=hex(SEC_VA), mask_file_offset=hex(image.off(SEC_VA)), mask_default=hex(MASK_DEFAULT),
                  mask_bits=MASK_BITS, bits_byte=hex(SEC_VA + 3), bits=dict(SLOWCAM=hex(BIT_SLOWCAM), CINELOOK=hex(BIT_CINELOOK)),
                  counters=dict(SLOW_READS=hex(CELLS), CINEMATIC_SETS=hex(CELLS + 4)), vectors=[hex(data), hex(data + 16)]),
        entries=dict(sc58_frame=dict(va=hex(labels['sc58_frame']), parts=['SLOWCAM'], bits=['0x8000000']),
                     sc58_cine=dict(va=hex(labels['sc58_cine']), parts=['CINELOOK'], bits=['0x10000000'])),
        changed_bytes=len(changed), code=hex(CODE), code_len=len(code), code_hex=code.hex(),
        free_code=[[hex(data + 32), hex(CELLS)]])
    json.dump(manifest, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
    print('ok', dst, md5, 'code %d B at %#x, vectors at %#x, %d B free behind them, %d bytes changed' % (
        len(code), CODE, data, CELLS - data - 32, len(changed)))


main()
