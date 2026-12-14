"""check_bloom.py - read-only report of the dlc_fx_bloom DTP 26699 record list.

Usage:
  python -I work/ws/punch_switch/check_bloom.py DRM [DRM ...]

For every file it finds DTP 26699 and prints the list at +0x34/+0x38: count, start, next block,
whether the records are still 0x24 bytes (the pre-B306 state, B278/B306 family) or 0x28, and the
+0x1c word of every record exactly as the PC reads it.  On the pre-B306 file record 3 reads 1, the
value of the DLC 2 punch-switch crash (work/ws/punch_switch/REPORT.md).

Exit 0 when every file was read (whatever its state), 1 on a read error or when DTP 26699 is missing.
No game data is written.
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import drm                    # noqa: E402
import drm_reloc              # noqa: E402
import model_reclist_stride_fix as M   # noqa: E402

DTP = 26699


def check(path):
    data = open(path, 'rb').read()
    d = drm.cdrm_decode(data, 'le')
    _, secs = drm.sections_with_data(d, 'le')
    s = None
    for x in secs:
        if x['type'] == 7 and x['id'] == DTP:
            s = x
            break
    if s is None:
        print('%s: no DTP %d' % (path, DTP))
        return False
    b = s['data']
    m = M.model_list(b, s['reloc'], 'le')
    print('%s: md5 %s, %d bytes' % (path, hashlib.md5(data).hexdigest(), len(data)))
    if m is None:
        print('  DTP %d: no +0x34/+0x38 record list' % DTP)
        return True
    start, count, nxt = m
    st = M.stride(start, count, nxt)
    print('  DTP %d: list %#x, count %d, next %#x, stride %s'
          % (DTP, start, count, nxt, ('%#x' % st) if st else 'other'))
    if st == 0x24:
        print('  state: 0x24 (Xbox length, B278/B306 family; the PC reads 0x28 per record)')
    elif st == 0x28:
        print('  state: 0x28 (PC length, re-spaced)')
    for k in range(count):
        o = start + k * 0x28
        if o + 0x28 > len(b):
            print('  record %d: past the section' % k)
            break
        v = struct.unpack_from('<I', b, o + 0x1c)[0]
        tail = b[o + 0x18:o + 0x24].hex()
        print('  record %d at %#x: +0x18..+0x23 %s, +0x1c %#x%s'
              % (k, o, tail, v, '  <-- the crash value' if v == 1 else ''))
    return True


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    return 0 if all([check(p) for p in argv]) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
