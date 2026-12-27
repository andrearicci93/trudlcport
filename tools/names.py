import zlib

_REV = bytes(int('{:08b}'.format(i)[::-1], 2) for i in range(256))


def _crc_bits(s):
    """the definition: CRC-32 with polynomial 0x04c11db7, not reflected, of the lower-case name"""
    h = 0xffffffff
    for c in s.lower():
        h ^= ord(c) << 24
        for _ in range(8):
            h = ((h << 1) ^ 0x4c11db7) & 0xffffffff if h & 0x80000000 else (h << 1) & 0xffffffff
    return ~h & 0xffffffff


def crc(s):
    """name hash of a bigfile entry: _crc_bits through zlib.crc32, the same polynomial bit-reflected"""
    try:
        b = s.lower().encode('latin-1')
    except UnicodeEncodeError:
        return _crc_bits(s)
    return int('{:032b}'.format(zlib.crc32(b.translate(_REV)))[::-1], 2)


def load(path):
    d = {}
    for l in open(path, encoding='utf8', errors='ignore'):
        l = l.rstrip('\r\n')
        if l: d[crc(l)] = l
    return d
L = '/path/to/trudlcport/ref/yura-release/FileLists/'
