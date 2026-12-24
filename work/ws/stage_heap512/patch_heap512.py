#!/usr/bin/env python3
"""patch_heap512.py IN.exe OUT.exe  -- stage 53 `heap512` (number provisional): the main game heap may grow to 512 MB
instead of 256 MB. IN = stage 52 `veincam` (patch_veincam.py), md5 c2b13f5faef10b10eae89ae202085c47. Two constants in
`.text`, nothing else: no code, no section, no header change, no mask bit (a constant cannot be switched without code).

What goes wrong on the PC (ENGINE 4.5 "Main game heap" / "Out of memory in DLC 2"): the constructor of the heap state
0x59a050 (its only caller 0x59a1ae) reserves one region of 0x10000000 bytes = 256 MB and the heap can never leave it.
Every unit change frees and allocates blocks of all sizes, so the free space falls into pieces. The terrain sections of
two DLC 2 stream groups need one piece of 18.6 MB (26684, machine room) and 18.2 MB (25113, goo room); after several
unit changes there is none left: "ERROR: Out of memory requesting 18576752 bytes", with more than 1 GB of address space
of the process still free.

  0x59a092  push 0x10000000                     -> push 0x20000000                     VirtualAlloc(0, size, MEM_RESERVE,
                                                                                       PAGE_NOACCESS)
  0x59a09f  mov dword ptr [esi+0x438], 0x10000000 -> mov dword ptr [esi+0x438], 0x20000000   size kept in the heap state
In both only the last byte of the constant changes (0x10 -> 0x20).
Readers of the size (all through [heap+0x438]): the growth limit 0x597fae (break <= base + size), the text of a failed
reserve 0x59a0bf, the getter 0x5972c0 (the "total free" of the out-of-memory text; the budget of the small heap). No
other 0x10000000 in the heap code 0x596000 .. 0x59b000 (asserted).
Reserved is not used: pages are still committed only when the heap grows (0x597ffe MEM_COMMIT), so a session that stays
below 256 MB uses the same memory as before. A PC that cannot reserve 512 MB in one piece gets the game's own message
"Unable to reserve 512MB of address space." and a clean exit. Needs LARGE_ADDRESS_AWARE (chain step `laa`; asserted).
Gates: check_heap512.py (static), emu_heap512.py (unicorn: constructor and growth on stage 52 and 53).
"""
import sys, struct, hashlib, json, os
src, dst = sys.argv[1], sys.argv[2]
IN_MD5 = 'c2b13f5faef10b10eae89ae202085c47'
OUT_MD5 = '7f81a6290b3a95c52a8390261ccac922'
IB = 0x400000
OLD, NEW = 0x10000000, 0x20000000
SITES = {0x59a093: 'push: size of the VirtualAlloc reserve', 0x59a0a5: 'mov: size in the heap state +0x438'}
HEAP_CODE = (0x596000, 0x59b000)
d = bytearray(open(src, 'rb').read())
assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()
orig = bytes(d)

pe = struct.unpack_from('<I', d, 0x3c)[0]
nsec, optsz, chars = (struct.unpack_from('<H', d, pe + o)[0] for o in (6, 20, 22))
assert chars & 0x20, 'LARGE_ADDRESS_AWARE not set: %#x' % chars
sect0 = pe + 24 + optsz
vs, rva, rs, rp = struct.unpack_from('<IIII', d, sect0 + 8)
assert d[sect0:sect0 + 5] == b'.text'
def off(va):
    assert IB + rva <= va < IB + rva + rs, hex(va)
    return rp + va - IB - rva
def rd(va, n): o = off(va); return bytes(d[o:o + n])

facts = {
    0x59a08d: '6800200000' '6800000010' '6a00' 'c7068c198500' 'c7863804000000000010' 'ff15cce18300',   # reserve
    0x59a0af: '85c0' '898634040000' '898630040000' '7538' '8b9638040000' 'c1ea14',        # base, break; the failed reserve
    0x597fae: '8bae38040000' '03ae34040000',                                              # growth limit = base + size
    0x597ffe: 'ff15cce18300',                                                             # MEM_COMMIT only on growth
    0x59a1ae: 'e89dfeffff',                                                               # the only call of the constructor
}
for va, hx in facts.items():
    assert rd(va, len(hx) // 2).hex() == hx, (hex(va), rd(va, len(hx) // 2).hex())
code = rd(HEAP_CODE[0], HEAP_CODE[1] - HEAP_CODE[0])
found = [HEAP_CODE[0] + i for i in range(len(code) - 3) if code[i:i + 4] == struct.pack('<I', OLD)]
assert found == sorted(SITES), 'other 0x10000000 in the heap code: ' + ', '.join(map(hex, found))

for va in SITES:
    struct.pack_into('<I', d, off(va), NEW)
changed = [i for i in range(len(d)) if d[i] != orig[i]]
assert changed == [off(va) + 3 for va in sorted(SITES)], 'bytes outside the two constants'
md5 = hashlib.md5(d).hexdigest()
assert md5 == OUT_MD5, 'unexpected OUT ' + md5
open(dst, 'wb').write(d)
man = dict(input=os.path.basename(src), input_md5=IN_MD5, output=os.path.basename(dst), md5=md5,
           sites=[[hex(va), 4, struct.pack('<I', OLD).hex(), struct.pack('<I', NEW).hex()] for va in sorted(SITES)],
           what={hex(va): t for va, t in SITES.items()}, file_offsets=[hex(off(va)) for va in sorted(SITES)],
           changed_bytes=len(changed))
json.dump(man, open(os.path.splitext(dst)[0] + '.json', 'w'), indent=1)
print('ok', dst, md5, '%d bytes changed at %s' % (len(changed), ', '.join(hex(i) for i in changed)))
