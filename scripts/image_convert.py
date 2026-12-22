"""Xbox 360 '!WAR' image .raw -> PC '!WAR' image .raw, run by install_dlc.py on the player's own Xbox files (issue #106 step 4).

The conversion core of tools/raw_image_convert.py (same rules, same bytes; the format notes and the base-pair self test
are there): Xbox header words big endian, pixels A,R,G,B in 32x32 tiled layout (format 3) or linear rows padded to
64 pixels (format 13); PC header words little endian, format 3, linear B,G,R,A pixels, data size word = w * h * 4.
Every other header word, the flags word [4] included, is copied as it is.
Requires numpy.
"""
import struct
import numpy as np

MAGIC = b'!WAR'


def tiled_index(w, h):
    """pixel index (in the tiled buffer) of every (y,x) of the padded w*h surface, 32bpp."""
    aw, ah = (w + 31) & ~31, (h + 31) & ~31
    y, x = np.mgrid[0:ah, 0:aw].astype(np.int64)
    macro = ((x >> 5) + (y >> 5) * (aw >> 5)) << 9
    micro = ((x & 7) + ((y & 0xE) << 2)) << 2
    off = macro + ((micro & ~0xF) << 1) + (micro & 0xF) + ((y & 1) << 4)
    byte = ((off & ~0x1FF) << 3) + ((y & 16) << 7) + ((off & 0x1C0) << 2) + (((((y & 8) >> 2) + (x >> 3)) & 3) << 6) + (off & 0x3F)
    return byte >> 2, ah, aw


def decode_xbox(b):
    """-> (header words, HxWx4 uint8 array in B,G,R,A order)"""
    if b[:4] != MAGIC: raise ValueError('bad magic %r' % b[:4])
    h = list(struct.unpack('>32I', b[:128]))
    fmt, w, ht, bpp = h[3], h[5], h[6], h[8]
    if bpp != 32 or h[1] != 128: raise ValueError('unsupported header %r' % h[:12])
    data = np.frombuffer(b, np.uint8, offset=128).reshape(-1, 4)
    if fmt == 3:
        idx, ah, aw = tiled_index(w, ht)
        if len(data) < ah * aw: raise ValueError('short data')
        px = data[idx].reshape(ah, aw, 4)[:ht, :w]
        if h[2] != ah * aw * 4: raise ValueError('data size word %d != %d' % (h[2], ah * aw * 4))
    elif fmt == 13:
        pitch = (w + 63) & ~63
        if len(data) < pitch * ht: raise ValueError('short data')
        px = data[:pitch * ht].reshape(ht, pitch, 4)[:, :w]
        if h[2] != pitch * ht * 4: raise ValueError('data size word %d != %d' % (h[2], pitch * ht * 4))
    else:
        raise ValueError('unknown format %d' % fmt)
    return h, np.ascontiguousarray(px[..., ::-1])   # A,R,G,B -> B,G,R,A


def xbox_to_pc(b):
    h, px = decode_xbox(b)
    ht, w = px.shape[:2]
    h[2] = w * ht * 4; h[3] = 3
    return MAGIC + struct.pack('<31I', *h[1:]) + px.tobytes()
