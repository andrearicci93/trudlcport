import sys, os, struct
R='/path/to/trudlcport/'
sys.path.insert(0, R+'tools')
from archive import Archive
from names import crc
from drm import cdrm_decode, sections_with_data
X='/path/to/TombRaiderUnderworld_Patched/'
_c={}
def xlara():
    if 'x' in _c: return _c['x']
    for p in ('layer1.000','layer2.000'):
        a=Archive(X+p,'be'); r=[x for x in a.find(crc('xenon-w\\lara.drm')) if x['spec']==0xffffffff]
        if r:
            _c['x']=sections_with_data(cdrm_decode(a.read(r[0]),'be'),'be')[1]; return _c['x']
def pclara():
    if 'p' in _c: return _c['p']
    a=Archive(R+'pc/bigfile.000','le'); r=[x for x in a.find(crc('pc-w\\lara.drm')) if x['spec']==0xffffffff]
    _c['p']=sections_with_data(cdrm_decode(a.read(r[0]),'le'),'le')[1]; return _c['p']
def load(path,endian):
    return sections_with_data(cdrm_decode(open(path,'rb').read(),endian),endian)[1]
def xb(name): return load(R+'work/dlc2/xbox/'+name,'be')
def b153(name): return load(R+'work/baseline/B153_doppel_cannonball/mods/'+name,'le')

import drm_reloc as RL
def dtp(secs, id_, nth=0):
    c=[s for s in secs if s['type']==7 and s['id']==id_]
    return c[nth]
def words(s, e):
    d=s['data']; return [struct.unpack_from(e+'I',d,i)[0] for i in range(0,len(d)//4*4,4)]
def annot(s, e):
    r=RL.parse(s['reloc'], 'be' if e=='>' else 'le')
    ptr={o:('P',t) for o,t in r.internal}
    for si,so,do in r.external: ptr[so]=('X%d'%si,do)
    idr={o:t for o,t in r.id_offsets().items()}
    return ptr,idr
def dump(s,e,lo=0,hi=None):
    ptr,idr=annot(s,e); w=words(s,e); out=[]
    for k,v in enumerate(w):
        o=4*k
        if o<lo or (hi and o>=hi): continue
        if o in ptr: t='->%s:%x'%ptr[o]
        elif o in idr: t='ID%d'%idr[o]
        else: t=''
        out.append('%04x %08x %s'%(o,v,t))
    return out

def members(s, e):
    """script members: list of dict(tag, user, u, off, init) from root +0x2c SArray (20B each)"""
    d=s['data']; ptr,idr=annot(s,e)
    if 0x2c not in ptr: return []
    t=ptr[0x2c][1]; n=struct.unpack_from(e+'I',d,t-4)[0]
    out=[]
    for k in range(n):
        o=t+20*k
        tag,=struct.unpack_from(e+'I',d,o)
        a,b=struct.unpack_from(e+'HH',d,o+4)
        u,=struct.unpack_from(e+'I',d,o+8)
        offs,=struct.unpack_from(e+'HH',d,o+12)[:1] if False else (struct.unpack_from(e+'HH',d,o+12)[0],)
        out.append(dict(i=k,at=o,tag=tag,sym=(a,b),u=u,uptr=ptr.get(o+8),off=struct.unpack_from(e+'HH',d,o+12),init=struct.unpack_from(e+'I',d,o+16)[0],initptr=ptr.get(o+16)))
    return out
