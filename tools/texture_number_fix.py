"""DLC textures that are a base-game texture and got a number of their own: give them the PC game's number and content.

What is wrong in the data: Xbox texture 997 is PC texture 259 and Xbox 2078 is PC 2224 (the base game's files
pair them that way, section by section: 25 files for 259, the materials of co_doppelganger for 2224), but the port gave them free numbers (7915 and 7916, a rebuild with
its own numbering 7908 and 7909). Materials that are the PC game's own section
(2392 of nine costume files, 7078 of the two doppelgangers) still name 259 and 2224. The engine keeps one texture per number and frees it
when the last DRM that CONTAINS it is unloaded; naming it in a material holds nothing. So these materials borrow the texture of
another DRM, and when that one goes at a change of room the game ends with "R6025 - pure virtual function call" (0x5076ff). Seen in
game: dlc_costume_j worn, dlc_water_wheel -> dlc_pillory.

Per row of NUMBERS, in every DRM of the tree that holds the wrong number: the texture section gets the PC number and the content
of the PC game's section, every reference to the wrong number is changed with it. A file that holds the PC texture too (the port appended a copy
to six costumes) keeps both sections, only the references change. Read-back: nothing else changed, and no texture number
twice in a file.

Usage (from the repository root):
  python -I tools/texture_number_fix.py scan TREE            (exit 1: a wrong number is left)
  python -I tools/texture_number_fix.py fix TREE OUT_DIR [--pc GAME]      writes only the changed DRMs into OUT_DIR
  python -I tools/texture_number_fix.py apply TREE [--pc GAME]            the same in place
  python -I tools/texture_number_fix.py lent TREE            (exit 1: a file names a texture it does not hold, but for LENT)
TREE: mods folder of converted PC DRMs; GAME: folder with bigfile.000, else game_dir of the settings (tools/settings.py).
"""
import sys, os, struct, hashlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_reloc as R, drm_write as DW, settings
from archive import Archive
from names import crc
TEXTURE = 5
NUMBERS = (dict(xbox=997, wrong=(7908, 7915), pc=259, src='pc-w\\alister.drm', code='d5ac2fee8c5056286a6d55bfa0a99cfd'),
           dict(xbox=2078, wrong=(7909, 7916), pc=2224, src='pc-w\\co_doppelganger.drm', code='587e509349ffaa38da2894b9463b51d2'))
# code: md5 of the converted Xbox texture. The number alone does not tell: 7916 is another, right texture in a rebuilt dlc_costume_l
LENT = (2, 121)           # not in these files on the Xbox either: 2 in 108 files, 121 in the DLC 2 rooms (Lara's own files hold it)


class Fail(Exception): pass


def game_folder(value):
    path, why = settings.lookup('game_dir', value)
    if path is None: raise SystemExit(settings.missing_message('game_dir', '--pc', why=why))
    return path


def pc_texture(game, row):
    """the PC game's own section of that texture"""
    a = Archive(os.path.join(game, 'bigfile.000'), 'le')
    for hit in a.find(crc(row['src'])):
        for s in DW.read(a.read(hit), 'le').sections:
            if (s.type, s.id) == (TEXTURE, row['pc']): return s
    raise Fail('texture %d not found in %s of the PC game' % (row['pc'], row['src']))


def places(s):
    """[(offset, texture number)] of the texture references of a section"""
    return [(o, struct.unpack_from('<I', s.data, o)[0]) for t, o in R.parse(s.reloc, 'le').idref if t == TEXTURE] if s.reloc else []


def wrong_in(sections):
    """{wrong number: row} of the textures the file holds under it"""
    return {s.id: row for s in sections if s.type == TEXTURE for row in NUMBERS if s.id in row['wrong'] and hashlib.md5(s.data).hexdigest() == row['code']}


def moving(sections, wrong):
    """the texture sections that get the PC number: not when the file holds the PC texture as well"""
    held = {s.id for s in sections if s.type == TEXTURE}
    return [s for s in sections if s.type == TEXTURE and s.id in wrong and wrong[s.id]['pc'] not in held]


def users(sections, wrong): return [s for s in sections if any(n in wrong for _, n in places(s))]


def renumber(sections, twins):
    wrong = wrong_in(sections); move, use = moving(sections, wrong), users(sections, wrong)
    for s in use:
        d = bytearray(s.data)
        for o, n in places(s):
            if n in wrong: struct.pack_into('<I', d, o, wrong[n]['pc'])
        s.data = bytes(d)
    for s in move:
        t = twins[wrong[s.id]['pc']]; s.id, s.data, s.reloc = t.id, t.data, t.reloc      # the version stays: it is the Xbox section's in every copy
    return len(move), len(use)


def check(before, after):
    """nothing but the texture, its number and the references may differ"""
    if len(before) != len(after): raise Fail('read-back: other number of sections')
    wrong = wrong_in(before); moved = {id(s) for s in moving(before, wrong)}
    for x, y in zip(before, after):
        if id(x) in moved: continue
        a, b = bytearray(x.data), bytearray(y.data)
        for o, n in places(x):
            if n in wrong: a[o:o + 4] = b[o:o + 4] = bytes(4)
        if (x.type, x.id, bytes(a), x.reloc) != (y.type, y.id, bytes(b), y.reloc): raise Fail('read-back: section %d/%d changed' % (x.type, x.id))
    held = [s.id for s in after if s.type == TEXTURE]
    if len(held) != len(set(held)): raise Fail('read-back: a texture number stands twice')
    left = wrong_in(after)
    if moving(after, left) or users(after, left): raise Fail('read-back: a wrong number is left')


def lent(sections):
    """texture numbers a file names in a section without holding them"""
    held = {s.id for s in sections if s.type == TEXTURE}
    return sorted({n for s in sections for _, n in places(s)} - held - set(LENT))


def lent_all(tree):
    bad = 0
    for p in files(tree):
        with open(p, 'rb') as fh: n = lent(DW.read(fh.read(), 'le').sections)
        if n: bad += 1; print('%s: names texture %s of another file' % (os.path.relpath(p, tree).replace(os.sep, '/'), ', '.join(map(str, n))))
    print('%d files borrow a texture' % bad)
    return 1 if bad else 0


def files(tree):
    return sorted(os.path.join(d, f) for d, _, fs in os.walk(tree) for f in fs if f.lower().endswith('.drm'))


def main(a):
    a = list(a); game = None
    if '--pc' in a: i = a.index('--pc'); game = a[i + 1]; del a[i:i + 2]
    if not a or a[0] not in ('scan', 'fix', 'apply', 'lent') or len(a) != (3 if a[0] == 'fix' else 2): print(__doc__); return 2
    if a[0] in ('fix', 'apply'): game = game_folder(game)
    out = a[2] if a[0] == 'fix' else a[1]
    if a[0] == 'lent': return lent_all(a[1])
    twins = {row['pc']: pc_texture(game, row) for row in NUMBERS} if game else {}
    found = 0
    for p in files(a[1]):
        with open(p, 'rb') as fh: raw = fh.read()
        D = DW.read(raw, 'le'); wrong = wrong_in(D.sections); move, use = moving(D.sections, wrong), users(D.sections, wrong)
        if not move and not use: continue
        found += 1; name = os.path.relpath(p, a[1]).replace(os.sep, '/')
        print('%s: texture %s, %d sections name it' % (name, ', '.join('%d (PC %d)' % (n, row['pc']) for n, row in wrong.items()) + ('' if move else ', the PC texture is there too'), len(use)))
        if a[0] == 'scan': continue
        renumber(D.sections, twins); o = D.write('le')
        if raw[:4] in (b'CDRM', b'MRDC'): o = DW.cdrm_encode(o, 'le')
        check(DW.read(raw, 'le').sections, DW.read(o, 'le').sections)
        dst = os.path.join(out, *name.split('/')); os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, 'wb') as fh: fh.write(o)
        print('  written, md5 %s (before %s)' % (hashlib.md5(o).hexdigest(), hashlib.md5(raw).hexdigest()))
    print('%d files, %s' % (found, 'nothing to do' if not found else 'to fix' if a[0] == 'scan' else 'fixed'))
    return 1 if found and a[0] == 'scan' else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
