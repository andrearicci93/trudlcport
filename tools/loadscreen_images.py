"""The two DLC loading-screen backgrounds of the title-update loading screen (generalbank script 6), from the Xbox DLC
pack into the PC layout, with the German-language copy the game asks for first.

Why: the title update's loading screen (tools/generalbank_s6_port.py) shows image\\loading_bg_dlc1.raw before a DLC 1
level and image\\loading_bg_dlc2.raw before a DLC 2 level. Both exist only in the Xbox DLC packs (pack11; dlc1 also in
pack10, identical), without a name in the name lists, so the media step of the conversion never installed them
(docs/data/dlc_names_extra.txt names the two hashes). With neither file in the tree a German game froze on the DLC 2
loading screen: the main thread looped in NtCreateFile on mods\\image\\loading_bg_dlc2.raw_004 (seen in a test run with a
non-invasive process dump). The files written here (plain name and the _004 name, byte copies) are the ones the fork
has played since then; whether the plain name alone is enough was not tested, and no other language suffix was seen.

What it writes into OUT_DIR (a mods-relative layout, for tools/build_chain.py {o}):
  image/loading_bg_dlc1.raw       640 x 360   Xbox 983 168 bytes (tiled)  -> PC 921 728 bytes (linear)
  image/loading_bg_dlc2.raw      1280 x 720   Xbox 3 768 448 bytes        -> PC 3 686 528 bytes
  image/loading_bg_dlc1.raw_004, image/loading_bg_dlc2.raw_004   byte copies of the two
The conversion is tools/raw_image_convert.xbox_to_pc (header to little-endian, tiles to rows, A,R,G,B -> B,G,R,A);
every file is decoded again and must give the pixels of its Xbox source (exit 1 otherwise, nothing written).

Usage (from the repository root):
  python -I tools/loadscreen_images.py OUT_DIR [--pack11 FILE]
      --pack11  the Xbox pack11.000 (default: below the setting xbox_dlc_dir, as tools/kit_rebuild.py)
  python -I tools/loadscreen_images.py check DIR
      read only: the four files of DIR/image are there, PC layout, sizes as above, the _004 copies equal
Exit: 0 = ok, 1 = a file is missing or differs, 2 = usage.
"""
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import settings as S  # noqa: E402
from archive import Archive  # noqa: E402
from names import crc  # noqa: E402

PACK11_REL = ('600A12643FCDAC84003E6E0DBD0A1A8F7DAE9DD153', 'pack11.000')    # as tools/kit_rebuild.py
# name, Xbox hash (docs/data/dlc_names_extra.txt), Xbox size, PC size
IMAGES = [('loading_bg_dlc1.raw', 0x753ecefd, 983168, 921728),
          ('loading_bg_dlc2.raw', 0xae29666a, 3768448, 3686528)]
ALIAS = '_004'      # the name a German game asks for first (mods\image\<name>.raw_004)


def arg(argv, key):
    if key not in argv:
        return None
    k = argv.index(key)
    if k + 1 >= len(argv):
        raise SystemExit('%s needs a value' % key)
    value = argv[k + 1]
    del argv[k:k + 2]
    return value


def pack11_path(cli):
    if cli:
        return cli
    xdlc = S.setting('xbox_dlc_dir', None, '--pack11')
    return os.path.join(xdlc, *PACK11_REL)


def xbox_record(arch, name, size):
    """the one full record of xenon-w\\image\\NAME in the pack (spec 0xffffffff)"""
    h = crc('xenon-w\\image\\' + name)
    recs = [r for r in arch.find(h) if r['spec'] == 0xffffffff]
    if len(recs) != 1:
        raise SystemExit('%s: %d records of %s (hash %08x) in the pack, expected 1' % (name, len(recs), name, h))
    data = arch.read(recs[0])
    if len(data) != size:
        raise SystemExit('%s: Xbox record has %d bytes, expected %d' % (name, len(data), size))
    return data


def build(out, pack11):
    import numpy as np
    import raw_image_convert as RI
    if not os.path.isfile(pack11):
        print('pack11 not found: %s' % pack11)
        return 2
    arch = Archive(pack11, 'be')
    files = {}
    for name, h, xsize, pcsize in IMAGES:
        if crc('xenon-w\\image\\' + name) != h:
            raise SystemExit('%s: name hash %08x, expected %08x' % (name, crc('xenon-w\\image\\' + name), h))
        xb = xbox_record(arch, name, xsize)
        pc = RI.xbox_to_pc(xb)
        if len(pc) != pcsize or not np.array_equal(RI.decode_pc(pc)[1], RI.decode_xbox(xb)[1]):
            print('%s: the PC file (%d bytes) does not decode to the Xbox pixels - nothing written' % (name, len(pc)))
            return 1
        files[name] = pc
        files[name + ALIAS] = pc
    os.makedirs(os.path.join(out, 'image'), exist_ok=True)
    for name, data in files.items():
        with open(os.path.join(out, 'image', name), 'wb') as f:
            f.write(data)
        print('image/%-26s %8d bytes  md5 %s' % (name, len(data), hashlib.md5(data).hexdigest()))
    return 0


def check(d):
    import raw_image_convert as RI
    bad = 0
    for name, _, _, pcsize in IMAGES:
        got = {}
        for n in (name, name + ALIAS):
            p = os.path.join(d, 'image', n)
            got[n] = open(p, 'rb').read() if os.path.isfile(p) else None
        plain = got[name]
        ok = plain is not None and len(plain) == pcsize and got[name + ALIAS] == plain
        if ok:
            try:
                RI.decode_pc(plain)
            except ValueError:
                ok = False
        bad += not ok
        print('image/%-22s %s' % (name, ('ok, %d bytes, md5 %s, %s equal' % (pcsize, hashlib.md5(plain).hexdigest(), ALIAS))
                                    if ok else 'MISSING or DIFFERS'))
    return 1 if bad else 0


def main(argv):
    argv = list(argv)
    if not argv or '-h' in argv or '--help' in argv:
        print(__doc__)
        return 0 if argv else 2
    if argv[0] == 'check':
        if len(argv) != 2:
            print(__doc__)
            return 2
        return check(argv[1])
    pack11 = arg(argv, '--pack11')
    if len(argv) != 1:
        print('need OUT_DIR (unknown: %s)\n  see: python -I tools/loadscreen_images.py --help' % ' '.join(argv[1:]))
        return 2
    return build(argv[0], pack11_path(pack11))


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
