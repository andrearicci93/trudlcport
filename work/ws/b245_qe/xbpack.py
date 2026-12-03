import sys, struct
R='/path/to/trudlcport/'
sys.path.insert(0,R+'tools')
from archive import Archive
from names import crc
from drm import cdrm_decode, sections_with_data
PK='/path/to/Xenia-SteveRepack/Content/534307EC/00000002/600A12643FCDAC84003E6E0DBD0A1A8F7DAE9DD153/pack11.000'
def xb11(name):
    a=Archive(PK,'be')
    for pref in ('xenon-w\\','xenon-w\\dlc2\\','dlc2\\xenon-w\\',''):
        r=[x for x in a.find(crc(pref+name)) if x.get('spec',0xffffffff)==0xffffffff] or a.find(crc(pref+name))
        if r: return sections_with_data(cdrm_decode(a.read(r[0]),'be'),'be')[1]
if __name__=='__main__':
    s=xb11(sys.argv[1]); print([(x['type'],x['id'],hex(x['size'])) for x in s] if s else None)
