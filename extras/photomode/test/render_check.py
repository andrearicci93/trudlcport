"""render_check.py OUTDIR - checks the PNG files render_check.exe left (see render_check.cmd): the screenshot the
plugin wrote during a frame that had the UI on screen must be the scene alone, pixel for pixel; as a harness check the
screen of a UI frame (ui_keyboard.png) must differ from the scene in the panel. Exit 0 = PASS.

    python -I extras/photomode/test/render_check.py OUTDIR"""
import glob
import os
import sys

from PIL import Image


def load(path):
    with Image.open(path) as im:
        return im.convert('RGB').tobytes(), im.size


def main():
    out = sys.argv[1]
    scene, size = load(os.path.join(out, 'scene.png'))
    shots = glob.glob(os.path.join(out, 'shots', '*.png'))
    fails = 0
    if len(shots) != 1:
        print('FAIL expected one screenshot in shots, found %d' % len(shots))
        return 1
    shot, shot_size = load(shots[0])
    ok = shot_size == size and shot == scene
    print('%s screenshot %s is the scene without the UI (%dx%d)' % ('PASS' if ok else 'FAIL', os.path.basename(shots[0]),
                                                                    shot_size[0], shot_size[1]))
    fails += not ok
    ui, ui_size = load(os.path.join(out, 'ui_keyboard.png'))
    differ = sum(1 for i in range(0, len(ui), 3) if ui[i:i + 3] != scene[i:i + 3]) if ui_size == size else -1
    ok = differ > 10000
    print('%s harness check: the UI frame differs from the scene in %d pixels' % ('PASS' if ok else 'FAIL', differ))
    fails += not ok
    print('PASS' if not fails else 'FAIL')
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(main())
