#!/usr/bin/env python3
"""blur_width.py - which RadiusScale makes the PC's depth of field as wide as the Xbox 360's?

Both blur a half-resolution copy of the scene and lay it over the picture with the same palette and amount; only the blur
differs. For a scene's radius value v:
  Xbox  r = 2.0 * v, clamped to [0, 8]: a separable Gaussian whose weights are two blended rows of a table in the exe
        (title update 0x8205e2f8, 8 one-sided weights a row; 0x821c5360), 8 taps on 4 pairs (pixel shader at 0x827110a4)
  PC    r = scale * v, clamped to (0, 4]: level ceil(r) of a pyramid that halves the size at every level, blended with the
        level below by ceil(r) - r (0x519f20), each level enlarged with a linear filter
The width is the standard deviation in pixels of the half-resolution copy. The Xbox one is computed from the exe's own
table; the PC one is a model (box of 2^L pixels, then a tent of the same size for the enlargement), so the result is an
estimate, not a measurement of pictures.

  python -I extras/dof/blur_width.py XBOX_IMAGE.bin      memory image of the title-update exe (offset = VA - 0x82000000)
"""
import math
import struct
import sys

TABLE = 0x5e2f8
RADII = (0.8, 1.085, 1.278, 1.5, 1.672, 2.0, 2.4)   # radius values of scenes in the DLC


def xbox(image, value):
    r = min(8.0, max(0.0, 2.0 * value))
    row = int(r)
    f = r - row
    a = struct.unpack_from('>8f', image, TABLE + 32 * row)
    b = struct.unpack_from('>8f', image, TABLE + 32 * (row + 1))
    w = [x * (1 - f) + y * f for x, y in zip(a, b)]
    total = var = 0.0
    for i in range(4):
        s = w[2 * i] + w[2 * i + 1]
        at = 2 * i + (w[2 * i + 1] / s if s > 0 else 0)
        total += s
        var += s * at * at
    if abs(total - 0.5) > 0.01:
        raise SystemExit('the table at 0x8205e2f8 does not hold Gaussian weights (sum %.3f) - wrong image' % total)
    return math.sqrt(var / total)


def pc(value, scale):
    r = min(4.0, scale * value)
    level = math.ceil(r)
    low = level - r

    def var(k):
        return (4 ** k - 1) / 12 + 4 ** k / 6 if k else 0
    return math.sqrt((1 - low) * var(level) + low * var(level - 1))


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    with open(sys.argv[1], 'rb') as f:
        image = f.read()
    print('radius   Xbox    PC 0.75  PC 1.15  PC 2.0   (standard deviation, half-resolution pixels)')
    for v in RADII:
        print('%-7.3f  %5.2f   %5.2f    %5.2f    %5.2f' % (v, xbox(image, v), pc(v, 0.75), pc(v, 1.15), pc(v, 2.0)))

    def error(scale):
        return sum(math.log(pc(v, scale) / xbox(image, v)) ** 2 for v in RADII)
    best = min((s / 100 for s in range(50, 251)), key=error)
    print('best single scale: %.2f' % best)
    return 0


if __name__ == '__main__':
    sys.exit(main())
