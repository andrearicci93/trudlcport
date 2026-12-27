import struct, sys
def read_index(path, endian):
    e = '>' if endian == 'be' else '<'
    with open(path, 'rb') as f:
        n, = struct.unpack(e+'I', f.read(4))
        b = f.read(20*n)
    if len(b) != 20*n: raise struct.error('%s: index cut at %d of %d bytes' % (path, len(b), 20*n))
    hashes = struct.unpack_from(e+'%dI' % n, b)
    return [dict(hash=h, size=s, offset=o, spec=p, clen=c)
            for h, (s, o, p, c) in zip(hashes, struct.iter_unpack(e+'IIIi', memoryview(b)[4*n:]))]
if __name__ == '__main__':
    path, endian = sys.argv[1], sys.argv[2]
    idx = read_index(path, endian)
    print(path, len(idx), 'records')
    for r in idx[:12]: print({k: hex(v) if k != 'clen' else v for k, v in r.items()})
    print('offset max', hex(max(r['offset'] for r in idx)), 'size max', max(r['size'] for r in idx))
