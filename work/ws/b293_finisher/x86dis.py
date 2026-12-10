"""x86dis.py - capstone x86-32 listing of a PE (VA based, image base from the header).
usage: x86dis.py EXE START_VA END_VA   (or START_VA +COUNT for COUNT instructions; stops after ret when END is 'ret')"""
import sys, struct, capstone
d = open(sys.argv[1], 'rb').read()
pe = struct.unpack_from('<I', d, 0x3c)[0]; ns = struct.unpack_from('<H', d, pe + 6)[0]; so = struct.unpack_from('<H', d, pe + 20)[0]
ib = struct.unpack_from('<I', d, pe + 0x34)[0]
def off(va):
    for i in range(ns):
        e = pe + 24 + so + 40 * i; vs, vaa, rs, ro = struct.unpack_from('<IIII', d, e + 8)
        if ib + vaa <= va < ib + vaa + max(vs, rs): return ro + va - ib - vaa
a = int(sys.argv[2], 16); end = sys.argv[3]
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
b = a + 0x2000 if end == 'ret' else int(end, 16)
o = off(a)
for i in md.disasm(d[o:o + (b - a)], a):
    print('%08x  %-24s %s %s' % (i.address, i.bytes.hex(), i.mnemonic, i.op_str))
    if end == 'ret' and i.mnemonic in ('ret', 'retn') : break
