#!/usr/bin/env python3
"""patch_notify.py IN.exe OUT.exe  -- stage 62 `notify` (number provisional): Lara's chart also sends the notification 0,
and each number once, as the title update. IN = stage 61 `nodiag` (patch_nodiag.py), md5
318e5595aa0bcb578ffb219e033621ca. New code goes behind the stage 58 vectors in .tucmb, two diagnostics cells in front of the
stage 58 cells (no new section, the PE header is not touched); outside it four .text sites. The stage 38 .. 61 code, sites
and cells stay byte-equal.

A state record of Lara's chart can name a notification (activity 916 = 0x394, type 0x20) for the unit scripts. A record
without its own takes the one of its nearest parent, at the end the root record's, and that is 0 = "nothing special now".
The handler of the activity:
  retail Xbox 0x8246e238 = PC 0x768a20: number <= 0 -> nothing, else PlayNotification(number)
  title update 0x82473928:             number < 0 -> only remembered; equal to the last one (chart machine +0x4f0) ->
                                       nothing; else PlayNotification(number), and the number is remembered
The title update sets machine +0x4f0 to 0 in the constructor (0x82482744, PC 0x7873c0) and in the reset (0x824828a0, PC
0x7874d0). So on the Xbox a script hears when a move ends. On the PC it hears only the next move that has a number.
What it does in the game: in the DLC 2 machine room the records 446 / 447 (climbing along the cobra with the shadow power)
send 24 / 23 = the corkscrew turns; the script of the room stops it at any other number. When Lara stops, the next record
has no number of its own: the title update sends 0 and the corkscrew stops, the PC sends nothing and it runs to its end.

NOTIFY   bit 29
  0x768a20 (`mov eax, [esp+8]; cmp word ptr [eax+2], 0x20`, 9 B) -> `jmp nt62_handler`; 4 x nop: the title update's rules.
  The PC machine has no free word, so it grows by one at its end: 0x6eff83 `push 0x540` -> `push 0x544` (its only
  allocation), +0x540 = the last number. 0x78748f in the constructor and 0x78754a in the reset, both
  `mov [esi+0x514], ebx` with ebx = 0 (6 B) -> `call nt62_zero; nop`: the same store and +0x540 = 0. These three do not depend
  on the bit; with the bit clear nothing reads the word.
Mask dword .tucmb+0x0 = 0x1243000, default 0x1ffffffc -> 0x3ffffffc; bit 29 tested in byte 0x1243003 (0x20).
Diagnostics (run time only, nothing in the exe reads them; 0 in the file): 0x1243fd8 count of numbers sent by the new
handler, 0x1243fdc the last one sent.
Assembled with clang (work/ws/dlc2_tuport/exe_build/asmx.py); check_notify.py decodes it, emu_notify.py runs it.
"""
import hashlib
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'dlc2_tuport', 'exe_build'))
import asmx   # noqa: E402

IN_MD5 = '318e5595aa0bcb578ffb219e033621ca'
OUT_MD5 = '074981bd0556ba1fc59d1fbfc68cb049'
IB = 0x400000
SEC_VA, SEC_RAW, SEC_SIZE = 0x1243000, 0x62d000, 0x1000
MASK_IN, MASK_DEFAULT = 0x1ffffffc, 0x3ffffffc
DATA58_END = 0x1243f70
CODE = 0x1243f70                                                             # stage 62 code, behind the stage 58 vectors
CELLS = 0x1243fd8                                                            # 2 diagnostics cells, before those of 58
CELLS58 = 0x1243fe0
BIT_NOTIFY = 0x20                                                            # bit 29, in byte 0x1243003
MASK_BITS = {'0x20000000': "activity 916 of Lara's chart sends the notification 0 too and each number once, as the TU "
                           '0x82473928 (stage 62)'}
SIZE_SITE, SIZE_OLD, SIZE_NEW = 0x6eff83, bytes.fromhex('6840050000'), bytes.fromhex('6844050000')
ZERO_SITES, ZERO_OLD = (0x78748f, 0x78754a), bytes.fromhex('899e14050000')   # mov dword ptr [esi + 0x514], ebx
HANDLER, HANDLER_OLD, HANDLER_BACK = 0x768a20, bytes.fromhex('8b4424086683780220'), 0x768a2b
FACTS = {
    0x6eff74: 'a1ac9ccd00' '8b4848' '8b11' '8b4234' '6a00' '6840050000' 'ffd0' '85c0' '7413' '8b8b1c100000' '03cf' '51' '55'
              '8bc8' 'e821740900',                                           # allocate, construct
    0x7873d0: '33db' '889ef0040000',                                         # constructor: ebx = 0, esi = the machine
    0x787489: '898610050000' '899e14050000' '899e18050000' 'e8d0cc0800',
    0x7874da: '33db',                                                       # reset: ebx = 0
    0x78753f: 'e82ce9ffff' '899e10050000' '899e14050000' '899e18050000' '889e00050000',
    0x768a20: '8b442408' '6683780220' '7513' '8b4004' '85c0' '7e0c' '8b0d80e8fa00' '50' 'e8021b0100' 'c3',
    0x77a540: '56' '57' '8b7c240c' 'be08acdb00',                             # PlayNotification(number), ret 4
    0x785de1: '56' '8bcf' 'e887e7ffff' '55' '53' 'ffd0' '83c408',             # handler(machine, activity), cdecl
}
ASM = r'''
.globl nt62_zero
nt62_zero:                         # from the constructor and the reset: esi = the machine, ebx = 0
  mov dword ptr [esi+0x514], ebx   # the replaced instruction
  mov dword ptr [esi+0x540], ebx   # TU: stw 0, 0x4f0(machine)
  ret
.globl nt62_handler
nt62_handler:                      # jmp from 0x768a20: cdecl (machine, activity {u16 id, u16 type, s32 number})
  mov eax, dword ptr [esp+8]       # the replaced instructions
  cmp word ptr [eax+2], 0x20
  jne .Ln_ret
  test byte ptr [MB3], %(BIT)#x    # bit 29 clear: stage 61
  je HANDLER_BACK
  mov eax, dword ptr [eax+4]
  mov ecx, dword ptr [esp+4]
  test eax, eax                    # TU 0x82473954 blt: not sent, only remembered
  js .Ln_store
  cmp dword ptr [ecx+0x540], eax   # TU 0x82473960: the same number again
  je .Ln_ret
  inc dword ptr [CNT]
  mov dword ptr [LAST], eax
  push eax
  push ecx
  push eax
  mov ecx, dword ptr [0xfae880]
  call PLAY                        # PlayNotification, ret 4
  pop ecx
  pop eax
.Ln_store:
  mov dword ptr [ecx+0x540], eax
.Ln_ret:
  ret
''' % dict(BIT=BIT_NOTIFY)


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
    assert struct.unpack('<8f', image.rd(DATA58_END - 32, 32)) == (0, 0, 0, 0, 1, 0, 0, 0), 'stage 58 vectors'
    assert not any(image.rd(DATA58_END, SEC_VA + SEC_SIZE - DATA58_END)), 'behind the stage 58 vectors not free'
    for va, text in FACTS.items():
        assert image.rd(va, len(text) // 2).hex() == text, (hex(va), image.rd(va, len(text) // 2).hex(), text)
    assert callers(image, 0x7873c0) == [0x6eff9a], 'the machine is constructed at another place too'


def callers(image, target):
    """places in .text that call or jump to an address"""
    start, size, raw = image.secs[0]
    text = bytes(image.d[raw:raw + size])
    return [start + k for k in range(len(text) - 5) if text[k] in (0xe8, 0xe9)
            and start + k + 5 + struct.unpack_from('<i', text, k + 1)[0] == target]


def main():
    src, dst = sys.argv[1], sys.argv[2]
    original = open(src, 'rb').read()
    assert hashlib.md5(original).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(original).hexdigest()
    image = Image(original)
    check_input(image)
    symbols = dict(MB3=SEC_VA + 3, HANDLER_BACK=HANDLER_BACK, PLAY=0x77a540, CNT=CELLS, LAST=CELLS + 4)
    code, labels = asmx.assemble(ASM, CODE, symbols)
    assert CODE + len(code) <= CELLS, len(code)
    image.wr(CODE, code)
    image.wr(SEC_VA, struct.pack('<I', MASK_DEFAULT))
    sites = [[hex(SIZE_SITE), 5, SIZE_OLD.hex(), SIZE_NEW.hex()]]
    for va in ZERO_SITES:
        sites.append([hex(va), 6, ZERO_OLD.hex(), (b'\xe8' + rel32(va, labels['nt62_zero']) + b'\x90').hex()])
    jump = b'\xe9' + rel32(HANDLER, labels['nt62_handler']) + b'\x90' * 4
    sites.append([hex(HANDLER), 9, HANDLER_OLD.hex(), jump.hex()])
    for va, _, old, new in sites:
        assert image.rd(int(va, 16), len(old) // 2).hex() == old, va
        image.wr(int(va, 16), bytes.fromhex(new))
    declared = [(int(va, 16), n) for va, n, _, _ in sites] + [(SEC_VA, 4), (CODE, len(code))]
    ranges = [(image.off(va), image.off(va) + n) for va, n in declared]
    changed = [i for i in range(len(original)) if image.d[i] != original[i]]
    stray = [i for i in changed if not any(low <= i < high for low, high in ranges)]
    assert not stray, 'bytes outside the declared ranges: ' + ', '.join(hex(i) for i in stray[:8])
    assert not any(image.rd(CELLS, SEC_VA + SEC_SIZE - CELLS)), 'diagnostics cells not 0'
    md5 = hashlib.md5(image.d).hexdigest()
    assert md5 == OUT_MD5, 'unexpected OUT ' + md5
    open(dst, 'wb').write(image.d)
    section = dict(name='.tucmb', va=hex(SEC_VA), raw=hex(SEC_RAW), size=hex(SEC_SIZE),
                   md5=hashlib.md5(image.d[SEC_RAW:SEC_RAW + SEC_SIZE]).hexdigest(), stage58=['0x1243ec0', hex(DATA58_END)])
    manifest = dict(
        input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5, section=section, sites=sites,
        labels={k: hex(v) for k, v in labels.items()},
        data=dict(mask=hex(SEC_VA), mask_file_offset=hex(image.off(SEC_VA)), mask_default=hex(MASK_DEFAULT),
                  mask_bits=MASK_BITS, bits_byte=hex(SEC_VA + 3), bits=dict(NOTIFY=hex(BIT_NOTIFY)),
                  counters=dict(SENT=hex(CELLS), LAST=hex(CELLS + 4))),
        entries=dict(nt62_zero=dict(va=hex(labels['nt62_zero']), parts=[], bits=[]),
                     nt62_handler=dict(va=hex(labels['nt62_handler']), parts=['NOTIFY'], bits=['0x20000000'])),
        changed_bytes=len(changed), code=hex(CODE), code_len=len(code), code_hex=code.hex(),
        free_code=[[hex(CODE + len(code)), hex(CELLS)]])
    json.dump(manifest, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
    print('ok', dst, md5, 'code %d B at %#x, free code %d B behind it, %d bytes changed' % (
        len(code), CODE, CELLS - CODE - len(code), len(changed)))


main()
