"""ppcdis.py - PPC32 BE listing of the Xbox TU / retail image (file offset = VA - 0x82000000).
Opcodes 4/5/6 go first through vmx128.decode (Xenon VMX128, unknown to capstone); the rest through capstone.
usage: ppcdis.py IMAGE START_VA END_VA"""
import sys, struct, capstone, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vmx128
img = open(sys.argv[1], 'rb').read()
a, b = int(sys.argv[2], 16), int(sys.argv[3], 16)
md = capstone.Cs(capstone.CS_ARCH_PPC, capstone.CS_MODE_32 | capstone.CS_MODE_BIG_ENDIAN)
for va in range(a, b, 4):
    raw = img[va - 0x82000000: va - 0x82000000 + 4]; w = struct.unpack('>I', raw)[0]
    t = vmx128.decode(w) if (w >> 26) in (4, 5, 6) else None
    if t: print('%08x  %s  %s   ; vmx128' % (va, raw.hex(), t)); continue
    ins = list(md.disasm(raw, va))
    print('%08x  %s  %s' % (va, raw.hex(), ('%-8s %s' % (ins[0].mnemonic, ins[0].op_str)) if ins else '.long 0x' + raw.hex() + '   ; NOT DECODED'))
