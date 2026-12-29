"""DLC 2 sounds that carry the number of another sound of the base game: they get a free number.

The game keeps one table of loaded Wave sections (section type 6), indexed by number, for all DRMs together (0x1400 entries of
0x18 bytes). A section whose number is loaded already is counted once more and its data is skipped (0x5882c0); the entry is
freed when the last DRM with this number goes (0x58e4a0). So two sounds with one number are never both there: the first one
loaded stays for both.

Eight Wave sections of pack11 have a number of the base game and another content (`proof` compares all sections of the packs):

  file                      Xbox        PC          the same number in the base game
  doppelganger_casual       761 - 767   701 - 707   the seven shots of the pistols (wp_handgun)
  14 DLC 2 files            10          10          a sound of generalbank, which is always loaded. The title update takes
                                                    it out of generalbank, the PC file still has it

From DLC 2 to the base game or DLC 1 without a restart, the pistols are loaded while the doppelganger is still there: every shot
is one of her sounds, until the game is started again (seen in game, issue #276).

Rule: these sections and the Wave leaves that name them (node type 2, data +0) get 5001 - 5007 and 5008: free in the base game
(up to 4263) and in the DLCs (up to 4589), below the end of the table. No size changes, nothing else is touched.

  python -I tools/wave_number_clash_fix.py proof                needs the Xbox game and the DLC packs (settings xbox_game_dir, xbox_dlc_dir)
  python -I tools/wave_number_clash_fix.py scan MODS            exit 1 when a file of the table still has an old number
  python -I tools/wave_number_clash_fix.py fix MODS OUT         the changed DRMs only
  python -I tools/wave_number_clash_fix.py selftest             no game files needed
"""
import hashlib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_write as DW
import soundplex_wave_id_fix as WI

WAVE_SECTION, TABLE = 6, 7
LIMIT = 0x1400                                       # entries of the game's table (0x584307)
SHOTS = {n: WI.MOVED[n + 60] for n in range(701, 708)}  # old PC number -> new one
ROOM = {10: WI.MOVED[10]}
XBOX = {**{n + 60: n for n in SHOTS}, 10: 10}        # Xbox number -> PC number before this step
ROOMS = ('dlc2_ceremony_room', 'dlc2_goo_room', 'dlc2_hall_ceremony_goo', 'dlc2_hall_goo_machine', 'dlc2_hall_machine_ceremony',
         'dlc2_machine_room', 'dlc2_treasure_room_cine', 'dlc2_uo_goo_grinder', 'dlc2_uo_gooconverter',
         'dlc2_uo_treadmill_block_spawner', 'dlc_level2_start', 'dlc_yggdrasil_end', 'dlc_yggdrasil_hall01', 'dlc_yggdrasil_hall02')
FILES = {'doppelganger_casual.drm': SHOTS, **{n + '.drm': ROOM for n in ROOMS}}
NEW = set(SHOTS.values()) | set(ROOM.values())


def leaves(s):
    """[(offset, wave number)] of the Wave leaves of a table"""
    d = bytes(s.data)
    return [(o, struct.unpack_from('<I', d, o)[0]) for o in WI.wave_leaves(d, bytes(s.reloc), 'le', max_id=None, embedded=True)]


def plan(D, numbers):
    """[(section index, None = its own number or offset of a leaf, old, new)]"""
    out = []
    for k, s in enumerate(D.sections):
        if s.type == WAVE_SECTION and s.id in numbers: out.append((k, None, s.id, numbers[s.id]))
        elif s.type == TABLE: out += [(k, o, v, numbers[v]) for o, v in leaves(s) if v in numbers]
    return out


def apply(D, numbers):
    rows = plan(D, numbers)
    for k, o, old, new in rows:
        s = D.sections[k]
        if o is None: s.id = new; continue
        b = bytearray(s.data); struct.pack_into('<I', b, o, new); s.data = bytes(b)
    return rows


def problems(name, D):
    """what is wrong in one file"""
    numbers = FILES.get(name, {}); bad = []
    waves = [s.id for s in D.sections if s.type == WAVE_SECTION]
    named = {v for s in D.sections if s.type == TABLE for _, v in leaves(s)}
    for old, new in numbers.items():
        if waves.count(new) != 1: bad.append('Wave %d is there %d times, expected once' % (new, waves.count(new)))
        if new not in named: bad.append('no leaf names Wave %d' % new)
        if old in waves: bad.append('Wave %d still has the number of another sound' % old)
        if old in named: bad.append('a leaf still names Wave %d' % old)
    for v in sorted((NEW - set(numbers.values())) & (set(waves) | named)): bad.append('Wave %d belongs to another file' % v)
    return bad


def drms(mods):
    for dp, dn, fn in os.walk(mods):
        dn.sort()
        for f in sorted(fn):
            if f.lower().endswith('.drm'): yield os.path.relpath(os.path.join(dp, f), mods).replace(os.sep, '/')


def load(p):
    with open(p, 'rb') as f: raw = f.read()
    return raw, DW.read(raw, 'le')


def scan(mods):
    n = wrong = 0
    for rel in drms(mods):
        n += 1
        for b in problems(rel, load(os.path.join(mods, rel))[1]): print('WRONG %s: %s' % (rel, b)); wrong += 1
    print('files %d wrong %d -> %s' % (n, wrong, 'FAIL' if wrong else 'ok'))
    return 1 if wrong else 0


def head(D):
    return [(s.type, s.ver, s.flags, s.spec, s.pad, bytes(s.reloc), len(s.data)) for s in D.sections], D.names, D.pad


def fix(mods, out):
    todo = {}
    for name, numbers in FILES.items():               # all files first: nothing is written when one does not fit
        raw, D = load(os.path.join(mods, name)); A = DW.read(raw, 'le')
        rows = apply(D, numbers)
        if not rows: print('%s: nothing to do' % name); continue
        new = D.write('le')
        if raw[:4] == b'CDRM': new = DW.cdrm_encode(new, 'le')
        B = DW.read(new, 'le'); bad = problems(name, B)
        if bad: sys.exit('%s: %s' % (name, '; '.join(bad)))
        want = {(k, o) for k, o, _, _ in rows}
        for k, (a, b) in enumerate(zip(A.sections, B.sections)):
            if (a.id != b.id) != ((k, None) in want): sys.exit('%s: section %d: number not as planned' % (name, k))
            x, y = bytearray(a.data), bytes(b.data)
            for _, o, _, v in (r for r in rows if r[0] == k and r[1] is not None): struct.pack_into('<I', x, o, v)
            if bytes(x) != y: sys.exit('%s: section %d: other bytes changed' % (name, k))
        if head(A) != head(B): sys.exit('%s: the layout changed' % name)
        todo[name] = new
        print('%s: %d Wave sections, %d leaves' % (name, sum(r[1] is None for r in rows), sum(r[1] is not None for r in rows)))
    os.makedirs(out, exist_ok=True)
    for name, new in todo.items():
        with open(os.path.join(out, name), 'wb') as f: f.write(new)
    print('%d files written' % len(todo))
    return 0


# ---------------------------------------------------------------- Xbox side
def xbox_waves(path):
    """(name hash, Wave number, content) of every DRM of an Xbox archive; the content without the 16 bytes in front of the sound"""
    import drm
    from archive import Archive
    a = Archive(path, 'be')
    for r in a.idx:
        part, off = divmod(r['offset'] << 11, a.align)
        with open('%s.%03d' % (a.base, part), 'rb') as f: f.seek(off); magic = f.read(4)
        if magic not in (b'CDRM', b'MRDC'): continue
        raw = drm.cdrm_decode(a.read(r), 'be')
        for s in drm.parse_drm(raw, 'be')[1]:
            if s['type'] == WAVE_SECTION: yield r['hash'], s['id'], hashlib.md5(raw[s['data_off'] + 16:s['data_off'] + s['size']]).digest()


def proof():
    import settings
    import convert_dlc as C
    from names import crc
    game, dlc = settings.setting('xbox_game_dir'), settings.setting('xbox_dlc_dir')
    base, top = {}, 0
    for f in ('layer1.000', 'layer2.000'):
        for _, i, h in xbox_waves(os.path.join(game, f)):
            if base.setdefault(i, h) != h: sys.exit('Wave %d has two contents in the base game' % i)
    names = {crc('xenon-w\\' + n): n for n in FILES}
    found, compared, packs = {}, 0, 0
    for q in C.PACKS + [C.PACK20]:
        q = os.path.join(dlc, *q.split('/'))
        if not os.path.isfile(q): print('not here, left out: %s' % os.path.basename(q)); continue
        packs += 1
        for r, i, h in xbox_waves(q):
            top = max(top, i)
            if i not in base: continue
            compared += 1
            if h != base[i]: found.setdefault(names.get(r, '%08x' % r), set()).add(i)
    want = {n: {x for x, p in XBOX.items() if p in t} for n, t in FILES.items()}
    print('base game: %d Waves, up to %d; %d packs, Waves up to %d; %d sections with a number of the base game compared' % (
        len(base), max(base), packs, top, compared))
    for n in sorted(set(found) | set(want)):
        if found.get(n) != want.get(n): print('WRONG %s: other content %s, in the table %s' % (n, sorted(found.get(n, ())), sorted(want.get(n, ()))))
    ok = packs and found == want and min(NEW) > max(top, max(base)) and max(NEW) < LIMIT
    print('%d files with %d sections of other content = the table: %s' % (len(found), sum(map(len, found.values())), 'PROVEN' if ok else 'FAILED'))
    return 0 if ok else 1


def selftest():
    import types

    def table(n):                                     # root {2, pointer to +8}, leaf {number, priority}
        return types.SimpleNamespace(type=TABLE, id=1, data=struct.pack('<4I', 2, 8, n, 90), reloc=b'')
    orig = WI.wave_leaves
    WI.wave_leaves = lambda d, r, e, **k: [8]
    try:
        D = types.SimpleNamespace(sections=[types.SimpleNamespace(type=WAVE_SECTION, id=10, data=b'', reloc=b''), table(10), table(701)])
        checks = [('the old number is found', len(problems('dlc2_goo_room.drm', D)) == 4),
                  ('a file outside the table is left alone', not problems('generalbank.drm', D)),
                  ('one section and one leaf change', len(apply(D, ROOM)) == 2 and D.sections[0].id == 5008),
                  ('the other leaf stays', leaves(D.sections[2]) == [(8, 701)]),
                  ('then the file is right', not problems('dlc2_goo_room.drm', D)),
                  ('a second run changes nothing', not apply(D, ROOM)),
                  ('a new number in another file is reported', len(problems('generalbank.drm', D)) == 1)]
    finally: WI.wave_leaves = orig
    checks.append(('the new numbers are free of each other and fit the table', len(NEW) == 8 and max(NEW) < LIMIT))
    for text, ok in checks: print('%s %s' % ('pass' if ok else 'FAIL', text))
    return 0 if all(ok for _, ok in checks) else 1


def main(a):
    if a == ['proof']: return proof()
    if a == ['selftest']: return selftest()
    if len(a) == 2 and a[0] == 'scan': return scan(a[1])
    if len(a) == 3 and a[0] == 'fix': return fix(a[1], a[2])
    sys.exit(__doc__)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
