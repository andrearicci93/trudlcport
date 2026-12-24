"""capture_png.py OUTDIR - checks the PNG files capture_png.exe wrote (see capture_png.cmd): each one must decode to
the synthetic pattern, converted from its pixel format and box-filtered as the plugin promises. The pattern and the
filter are computed here independently of the plugin code. Exit 0 = PASS.

    python -I extras/photomode/test/capture_png.py OUTDIR [--selftest]

--selftest: the same comparison against a pattern with red and blue swapped must FAIL (harness check)."""
import glob
import os
import sys

from PIL import Image

W, H = 96, 64


def pattern(swap=False):
    px = {}
    for y in range(H):
        for x in range(W):
            b, g, r = (3 * x) & 255, (5 * y) & 255, (x + y) & 255
            px[x, y] = (b, g, r) if swap else (r, g, b)
    return px


def r5g6b5(p):
    r, g, b = p
    r, g, b = r >> 3, g >> 2, b >> 3
    return (r * 255 // 31, g * 255 // 63, b * 255 // 31)


def half(px):
    out = {}
    for y in range(H // 2):
        for x in range(W // 2):
            cells = [px[2 * x + dx, 2 * y + dy] for dy in (0, 1) for dx in (0, 1)]
            out[x, y] = tuple(sum(c[i] for c in cells) // 4 for i in range(3))
    return out


def compare(path, want, size):
    img = Image.open(path)
    if img.mode != 'RGB' or img.size != size:
        return 'mode %s size %s, expected RGB %s' % (img.mode, img.size, size)
    got = img.load()
    bad = [(x, y) for y in range(size[1]) for x in range(size[0]) if tuple(got[x, y]) != want[x, y]]
    return '%d pixels differ, first %s: %s != %s' % (len(bad), bad[0], got[bad[0]], want[bad[0]]) if bad else None


def main():
    out = sys.argv[1]
    swap = '--selftest' in sys.argv
    base = pattern(swap)
    cases = [
        ('x8r8g8b8', base, (W, H)),
        ('r5g6b5', {k: r5g6b5(v) for k, v in base.items()}, (W, H)),
        ('half', half(base), (W // 2, H // 2)),
    ]
    fails = 0
    for name, want, size in cases:
        files = glob.glob(os.path.join(out, name, 'TRU_*.png'))
        problem = 'expected 1 file, found %d' % len(files) if len(files) != 1 else compare(files[0], want, size)
        print('%s %s%s' % ('FAIL' if problem else 'PASS', name, ': ' + problem if problem else ''))
        fails += bool(problem)
    if swap:
        print('selftest:', 'PASS (the swapped pattern fails)' if fails == len(cases) else 'FAIL (a wrong pattern passed)')
        return 0 if fails == len(cases) else 1
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
