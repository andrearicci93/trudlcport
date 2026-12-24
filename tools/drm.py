import struct, threading
import zblocks

_KEEP = 3              # decoded containers kept: the rules of a gate read the same file again and again
_LAST = []             # [(container, endian, decoded)], newest last
_LOCK = threading.Lock()


def cdrm_decode(d, endian='be'):
    """Return raw DRM bytes from a CDRM container; pass through if not CDRM."""
    if d[:4] not in (b'CDRM', b'MRDC'): return d
    if type(d) is bytes:
        with _LOCK:
            for k, (c, e, out) in enumerate(_LAST):
                if e == endian and (c is d or c == d):
                    _LAST.append(_LAST.pop(k)); return out
    out = _decode(d, endian)
    if type(d) is bytes:
        with _LOCK:
            _LAST.append((d, endian, out)); del _LAST[:-_KEEP]
    return out


def _decode(d, endian):
    e = '>' if endian == 'be' else '<'
    n, = struct.unpack(e + 'I', d[8:12])
    ents = [struct.unpack(e + 'II', d[16 + 8*i:24 + 8*i]) for i in range(n)]
    pos = (16 + 8*n + 15) & ~15
    blocks = []
    for u, c in ents:
        blocks.append((pos, c, u >> 8 if (u & 0xff) == 2 else None))
        pos = (pos + c + 15) & ~15
    return zblocks.inflate_blocks(d, blocks)

SECTION_TYPES = {0:'Data',2:'Animation',5:'Texture',6:'Wave',7:'DTPData',9:'Shader',1:'Empty',3:'Pushbuffer',4:'Dtp',8:'Material',10:'Material',11:'Object'}
def parse_drm(d, endian):
    e = '>' if endian == 'be' else '<'
    ver, namesz, padsz, u0, u1, n = struct.unpack(e + 'iiiiii', d[:24])
    secs = []
    p = 24
    for i in range(n):
        size, typ, pad, vid, packed, sid, spec = struct.unpack(e + 'iBBHIII', d[p:p+20]); p += 20
        secs.append(dict(i=i, size=size, type=typ, ver=vid, packed=packed, nreloc=packed >> 8, flags=packed & 0xff, id=sid, spec=spec))
    p += namesz + padsz
    # relocations first then data per section, in order
    for s in secs:
        s['reloc_off'] = p; s['reloc_bytes'] = s['nreloc']; p += s['reloc_bytes']
        s['data_off'] = p; p += s['size']
    return dict(ver=ver, namesz=namesz, padsz=padsz, u0=u0, u1=u1), secs, p

def sections_with_data(raw, endian):
    h, secs, end = parse_drm(raw, endian)
    for s in secs:
        s['reloc'] = raw[s['reloc_off']:s['reloc_off'] + s['reloc_bytes']]
        s['data'] = raw[s['data_off']:s['data_off'] + s['size']]
    return h, secs
