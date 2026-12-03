"""B265: capienza SweepAndPrune come TU Xbox (FUN_8227b9f0: FUN_8211a7a0(3000,500)); PC base = 0x46d180(1000,200).
uso: patch_sap3000.py IN.exe OUT.exe
Patch: 0x5be3a7 push 0xc8 -> push 0x1f4 ; 0x5be3ac push 0x3e8 -> push 0xbb8 (box SAP 1000->3000, coppie 200->500).
0x5be3c4 mov [esi+0x20],0xc8 -> 0x1f4 (TU: param_1[9]=500). Non tocca [esi+0x18]=1000 (entry del mondo: anche il TU tiene 1000).
NB il TU cambia anche il box SAP 0x50->0x70 (campi suoi): qui NON serve, il codice SAP del PC e' coerente con 0x50."""
import sys,struct,hashlib
d=bytearray(open(sys.argv[1],'rb').read())
pe=struct.unpack_from('<I',d,0x3c)[0]; ns=struct.unpack_from('<H',d,pe+6)[0]; so=struct.unpack_from('<H',d,pe+20)[0]
ib=struct.unpack_from('<I',d,pe+0x34)[0]
def off(va):
    for i in range(ns):
        e=pe+24+so+40*i; vs,vaa,rs,ro=struct.unpack_from('<IIII',d,e+8)
        if ib+vaa<=va<ib+vaa+max(vs,rs): return ro+va-ib-vaa
P=[(0x5be3a7,'68c8000000','68f4010000'),(0x5be3ac,'68e8030000','68b80b0000'),(0x5be3c4,'c74620c8000000','c74620f4010000')]
ctx=off(0x5be3a7); assert bytes(d[ctx-7:ctx]).hex()=='5356578bf133ff', bytes(d[ctx-7:ctx]).hex()
for va,old,new in P:
    o=off(va); n=len(old)//2; assert d[o:o+n].hex()==old,(hex(va),d[o:o+n].hex()); d[o:o+n]=bytes.fromhex(new)
# chiamata al costruttore SAP subito dopo
o=off(0x5be3cb); assert d[o]==0xe8 and 0x5be3cb+5+struct.unpack_from('<i',d,o+1)[0]==0x46d180
open(sys.argv[2],'wb').write(d); print(sys.argv[2], hashlib.md5(d).hexdigest())
