"""One number, one content: materials, textures and shader libraries that stand in several DRMs must name the same sections everywhere.

The engine keeps ONE section per type and number: the first DRM that brings it wins, later ones only count up. What that copy names has to
be held by every DRM that has it. If one DRM's copy names a library only that DRM holds, the library goes with it while another room still
draws the material: access violation at 0x5260eb, or the game's "problem with your graphics driver" box when the reused memory is taken
for a shader. Seen in game with another build: one of the 11 DRMs with material 23171 (water, DLC 1) named a library of its own, and
dlc_water_wheel -> dlc_pillory unloaded that DRM. Run it on a finished tree before it goes to players.

PLAYER: the player files of DLC 2. They share about 60 material numbers with thralls, costumes and the base game. The check used to leave them
out without a word, because an early conversion gave them libraries of their own (62 numbers). The files of B334 and B346 have none of these
left, so they are compared like every other file and named in the output.

Usage (from the repository root):
  python -I tools/shared_number_check.py scan TREE [--jobs N]      (exit 1: a number names different sections and is not in OPEN)
"""
import sys, os, struct, hashlib, collections
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_reloc as R, drm_write as DW
LIBRARY, MATERIAL, TYPES = 9, 10, (5, 9, 10)
PLAYER = ('doppelganger_casual.drm', 'player_tru_dlc2_extension.drm', 'dlc_doppel_costume_a.drm')

OPEN = set()                    # (type, number) that is listed, but no error yet; 21164 was one until B346_dlc1walls


def names(s):
    """the sections a section names: ((type, number), ...)"""
    return tuple(sorted({(t, struct.unpack_from('<I', s.data, o)[0]) for t, o in R.parse(s.reloc, 'le').idref})) if s.reloc else ()


def rows_of(path):
    with open(path, 'rb') as fh: D = DW.read(fh.read(), 'le')
    return [(s.type, s.id, names(s), hashlib.md5(s.data).hexdigest() if s.type == LIBRARY else '') for s in D.sections if s.type in TYPES]


def different(files):
    """[(type, number, {what it names: [files]})] of numbers that do not name the same everywhere; files = {name: rows_of}"""
    by = collections.defaultdict(lambda: collections.defaultdict(list))
    for name, rows in files.items():
        for typ, sid, refs, code in rows: by[typ, sid][refs, code].append(name)
    return [(t, i, dict(v)) for (t, i), v in sorted(by.items()) if len(v) > 1]


def player_lines(files, bad):
    """one line per player file of DLC 2: how many of its materials other files have, too, and which numbers differ"""
    out = []
    for name in PLAYER:
        path = next((f for f in files if os.path.basename(f) == name), None)
        if path is None: out.append('%s: not in this tree' % name); continue
        others = {sid for f, rows in files.items() if f != path for typ, sid, _, _ in rows if typ == MATERIAL}
        shared = {sid for typ, sid, _, _ in files[path] if typ == MATERIAL} & others
        differ = [i for _, i, v in bad if any(path in fs for fs in v.values())]
        out.append('%s: compared, %d materials also in other files, numbers that differ: %s' % (name, len(shared), differ or 'none'))
    return out


def tree_files(tree):
    return sorted(os.path.join(d, f) for d, _, fs in os.walk(tree) for f in fs if f.lower().endswith('.drm'))


def scan(tree, jobs):
    paths = tree_files(tree)
    with ProcessPoolExecutor(jobs) as ex: files = dict(zip([os.path.relpath(p, tree).replace(os.sep, '/') for p in paths], ex.map(rows_of, paths, chunksize=4)))
    bad = different(files)
    for t, i, v in bad:
        print('type %d number %d names different sections:' % (t, i))
        common = set.intersection(*(set(k[0]) for k in v))
        for (refs, _), fs in sorted(v.items(), key=lambda z: len(z[1])): print('  %d files (%s): %s' % (len(fs), ', '.join(fs[:3]), sorted(set(refs) - common) or 'other code'))
    for line in player_lines(files, bad): print(line)
    new = [(t, i) for t, i, _ in bad if (t, i) not in OPEN]
    print('%d files, %d numbers with two meanings, %d of them not on the list of open ones' % (len(paths), len(bad), len(new)))
    return 1 if new else 0


def main(a):
    a = list(a); jobs = 4
    if '--jobs' in a: i = a.index('--jobs'); jobs = int(a[i + 1]); del a[i:i + 2]
    if len(a) != 2 or a[0] != 'scan': print(__doc__); return 2
    return scan(a[1], jobs)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
