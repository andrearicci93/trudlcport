"""Writes docs/data/record_words_base.txt: the names of the base game's files that hold at least one record of a kind that
tools/record_words_fix.py knows (its evidence; the kinds of BROAD, which nearly every file holds, do not count). Names only, no game data.

  python -I tools/record_words_names.py LIST.txt [--xbox-base DIR] [--pc DIR] [--check]          (folders: as tools/record_words_fix.py)
LIST.txt: candidates, one DRM name per line without folder "pc-w\\" (a file list of the PC game works too: other lines are skipped).
--check: compare with the file that is there, write nothing; exit 1 when it differs.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import record_words_fix as F
from xbox_pc_pairs import Files, paired

HEAD = '# base game files used as evidence by tools/record_words_fix.py, written by tools/record_words_names.py\n'


def candidates(path):
    out = set()
    with open(path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            q = line.strip().lower().replace('/', '\\')
            q = q[q.find('pc-w\\') + 5:] if 'pc-w\\' in q else q
            if q.endswith('.drm'): out.add(q[:-4])
    return sorted(out)


def useful(files, name):
    XD, PD = files.base_xbox(name + '.drm'), files.base_pc(name + '.drm')
    if XD is None or PD is None: return False
    try: rows = paired(XD, PD, name)
    except ValueError: return False
    for k, x, p in rows:
        if x.type != 7 or len(x.data) != len(p.data): continue
        t = F.Table(x.id, x.data, x.reloc)
        for rule, kind in F.KINDS.items():
            if rule not in F.BROAD and next(iter(kind(t)), None) is not None: return True
    return False


def main(a):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('list'); p.add_argument('--xbox-base'); p.add_argument('--pc'); p.add_argument('--check', action='store_true')
    a = p.parse_args(a)
    files = Files(None, a.xbox_base, a.pc)
    names = [n for n in candidates(a.list) if useful(files, n)]
    text = HEAD + ''.join(n + '\n' for n in names)
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'data', 'record_words_base.txt')
    if a.check:
        with open(out, encoding='utf-8', newline='') as fh: same = fh.read() == text
        print('%d names, %s' % (len(names), 'the file is the same' if same else 'the file DIFFERS'))
        return 0 if same else 1
    with open(out, 'w', encoding='utf-8', newline='') as fh: fh.write(text)
    print('%d names written, %d bytes' % (len(names), len(text)))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
