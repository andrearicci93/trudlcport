"""check_crash.py - read-only check of the DLC 2 punch-switch crash dumps.

Usage:
  python -I work/ws/punch_switch/check_crash.py DUMP.dmp [DUMP.dmp ...]

Exit 0 when every dump shows the expected fault:
  code c0000005, eip 0x005031ee (tru.exe+0x1031ee), bytes 8b 48 04 (mov ecx,[eax+4]),
  eax == 1 (so the dereference reads address 0x00000005).
Any other result exits 1.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
sys.path.insert(0, os.path.join(ROOT, 'tools'))
from minidump_read import Minidump   # noqa: E402

EXPECT_EIP = 0x005031EE
EXPECT_BYTES = bytes.fromhex('8b4804')
EXPECT_EAX = 1


def check(path):
    d = Minidump(path)
    exc = d.exception
    if exc is None:
        print('%s: no exception record' % path)
        return False
    ok = True
    if exc['code'] != 0xC0000005:
        print('%s: code %08x (expected c0000005)' % (path, exc['code']))
        ok = False
    ctx = d.regs(exc['ctx'])
    eip = ctx['eip']
    eax = ctx['eax']
    b = d.read(eip, len(EXPECT_BYTES))
    print('%s: code %08x eip %08x eax %08x bytes %s'
          % (path, exc['code'], eip, eax, b.hex() if b else '?'))
    if eip != EXPECT_EIP:
        print('  eip mismatch (expected %08x)' % EXPECT_EIP)
        ok = False
    if b != EXPECT_BYTES:
        print('  instruction bytes mismatch (expected %s)' % EXPECT_BYTES.hex())
        ok = False
    if eax != EXPECT_EAX:
        print('  eax mismatch (expected %d)' % EXPECT_EAX)
        ok = False
    return ok


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    return 0 if all([check(p) for p in argv]) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
