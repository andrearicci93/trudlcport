# Self-test of the build plan (tools/install_plan.py, tools/release/install_plan_build.py) on made-up files, no game data:
#  1. written and read again it is the same, twice written the same bytes; a part that is damaged, missing or of another plan is an error;
#  2. the corrections: pieces, own words and words from the player's files give the finished file; a place outside a source is an error;
#  3. the builder: the pieces of a patch without its corrections, rows of neighbouring words, what an own word looks like; a plan from a kit
#     with MD5.txt, and none from a kit with another ready-made file, which is named;
#  4. whole installs with a plan in the place of a kit: without --kit options, a costume pack put there later, first without and then with
#     tru.exe, a stopped install of another build, input files of another version (named before anything is written),
#     a plan that needs the title update, without and with it, the Xbox files still in their packages;
#  5. the plan of the repository: complete, made with the tables that lie next to it, no own word looks like a text.
# usage: python -I tools/release/test_install_plan.py   (exit 0 = all checks passed)
import collections
import contextlib
import hashlib
import io
import json
import os
import random
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, '..', '..')
sys.path[:0] = [HERE, os.path.join(HERE, '..'), os.path.join(ROOT, 'scripts')]
import bsdiff4
import install_dlc as I
import install_plan as P
import install_plan_build as PB
import tru_extras as X

FAILS = []
ANY = 0xffffffff


def check(ok, what):
    print('%s %s' % ('ok  ' if ok else 'FAIL', what))
    if not ok: FAILS.append(what)


def refused(call):
    try: call()
    except (ValueError, KeyError) as e: return str(e) or 'yes'
    return None


def md5(b): return hashlib.md5(b).hexdigest()


def put(path, b):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f: f.write(b)


def close_archives():
    for f in I.FileSpan._open.values(): f.close()
    I.FileSpan._open.clear()


def bytes_of(folder): return {n: open(os.path.join(folder, n), 'rb').read() for n in sorted(os.listdir(folder))}


def write_plan(folder, files, fixes, exe=None, **big):
    parts = {P.FILES: files, P.FIXES: fixes}; parts.update({name: big.get(key, {}) for key, name in P.PACKED.items()})
    P.dump(folder, dict(what='made up', format=P.FORMAT, build='MADE UP', exe=exe, tables=dict(orders='1' * 32, numbers='2' * 32)), parts)


def reading(tmp):
    files = [dict(rel='a.drm', fieldtyp={}, layout=dict(take=[[1, -1]]), tables=[['fieldtyp', 'orders'], ['layout', 'numbers']]), dict(rel='b.mul')]
    fixes = {'a.drm': dict(size=8, sections=[['script 7', 0, [[0, 5]], []], ['material 9', 4, [], [[0, 'file', 4, 1, 1]]]]), 'b.mul': dict(size=3)}
    a, b = os.path.join(tmp, 'a'), os.path.join(tmp, 'b')
    for folder in (a, b): write_plan(folder, files, fixes, pcsec={'a.drm': [dict(archive='bigfile.000')]}, audio={'b.mul': dict(kind='mul')})
    m = P.load(a); one, two = m['files']
    check(one['fix'] == fixes['a.drm'] and two['fix'] == dict(size=3) and one['pcsec'][0]['archive'] == 'bigfile.000' and two['audio'] == dict(kind='mul') and
          'pcsec' not in two, 'every part comes back to its file')
    check(one['fieldtyp'] == dict(orders='1' * 32) and one['layout'] == dict(take=[[1, -1]], numbers='2' * 32), 'the tables are named for the files made with them')
    check(bytes_of(a) == bytes_of(b), 'the same plan has the same bytes')
    data = os.path.join(tmp, 'data'); put(os.path.join(data, 'section_orders.json'), b'{}')
    check(P.missing_tables(m, data) == ['section_numbers.json'], 'a table the plan needs and that was not committed with it is named')
    text = bytes_of(a)[P.FIXES].decode(); check(text.count('\n  [') == 2, 'one line per corrected section')
    put(os.path.join(a, P.FIXES), text.replace('\n', '\r\n').encode()); check(P.load(a) == m, 'other line ends (git on Windows) are no damage')
    for name, change in ((P.FIXES, lambda b: b.replace(b'[0,5]', b'[0,6]')), (P.PACKED['pcsec'], lambda b: b[:-9]), (P.FILES, lambda b: b[:40])):
        put(os.path.join(a, name), change(bytes_of(b)[name])); why = refused(lambda: P.load(a)); check(why and name in why and 'whole port' in why, 'damaged: %s' % why)
        put(os.path.join(a, name), bytes_of(b)[name])
    os.remove(os.path.join(a, P.FILES)); check(P.FILES in (refused(lambda: P.load(a)) or ''), 'a part is missing')
    put(os.path.join(b, P.HEAD), bytes_of(b)[P.HEAD].replace(b'"format": %d' % P.FORMAT, b'"format": 99')); check('99' in (refused(lambda: P.load(b)) or ''), 'a newer plan')


def correcting():
    old = bytes(range(40)); file = struct.pack('>3I', 1, 2, 0x01020304); pc = b'PCPCpcpc'
    fix = dict(size=28, copy=[[8, 8], [-1, 4], [0, 16]], sections=[['x', 4, [[0, 7, 8]], [[8, 'pc', 4, 1, 0], [12, 'file', 0, 2, 1]]]])
    want = old[8:12] + struct.pack('<2I', 7, 8) + b'pcpc' + struct.pack('<2I', 1, 2) + old[12:16]
    got = P.apply(old, fix, dict(old=old, file=file, pc=pc)); check(got == want, 'pieces, zeros, own words, words of the player in two byte orders')
    check(P.apply(old, dict(size=5), {}) == old[:5] and P.count(fix) == (2, 3) and P.count(dict(size=5)) == (0, 0), 'a file without corrections')
    check(refused(lambda: P.apply(old, dict(size=50), {})) and refused(lambda: P.apply(old, dict(size=4, sections=[['x', 0, [], [[0, 'pc', 8, 1, 0]]]]), dict(pc=pc))),
          'a place outside a source is an error')


def twinned():
    """a material the port made from one of the PC game with another number: its values are taken from there"""
    base = [0x3f000000 + 977 * k for k in range(20)]; made = list(base); made[2], made[3], made[9] = 7, 0x40a00000, 0x41200000
    parts = {1: struct.pack('<20I', *[0x3e000000 + k for k in range(20)]), 2: struct.pack('<20I', *base[:3], *made[3:]), 3: struct.pack('<20I', *base)}
    places = [('bigfile.000', n, ANY, 'd', 0, 80, 'md5 %d' % n) for n in (1, 2, 3, 3)]

    class Index:
        def near(self, part, typ, sid): return []
        def size(self, part, typ, size): return places if (part, typ, size) == ('d', 10, 80) else []

    class Archive:
        def read_hash(self, n, spec, lazy=False): return parts[n]
    src = PB.Sources.__new__(PB.Sources); src.index, src.arcs, src.xbox, src.extra, src.update = Index(), {'bigfile.000': Archive()}, {}, [], None
    src.bytes = dict(old=b'', file=b'', pc=b'', update=b''); data = struct.pack('<20I', *made); wrong = [0, 8, 12, 36]
    with mock.patch.object(I, 'LazyCdrm', lambda b: b), mock.patch.object(I, 'drm_part_spans', lambda b: (0, [((0, 0), (0, len(b)))])):
        got = PB.takes(PB.Part(0, 80, 'material 5', 10, 5, False), data, wrong, src); near = [place[1] for _, place in src.twins(PB.Part(0, 80, 'material 5', 10, 5, False), data)]
        other = PB.takes(PB.Part(0, 80, 'texture 5', 5, 5, False), data, wrong, src); table = PB.takes(PB.Part(0, 80, 'material 5, pointers', 10, 5, True), data, wrong, src)
    check(near == [2, 3], 'the PC sections with nearly the same words, the nearest first, each once: %s' % near)
    check(got == {o: ('pc', o, 0) for o in (0, 12, 36)} and [q[0][1] for q in src.extra] == [2], 'its words are taken from this place, a small number stays an own word: %s' % got)
    check(other == {} == table, 'not for a texture or a pointer table')


def building(tmp):
    r = random.Random(5); old = bytes(r.randrange(256) for _ in range(6000)); new = bytearray(old[1000:3000] + old[:900] + bytes(300) + old[4000:])
    new[50:54] = b'\1\2\3\4'; path = os.path.join(tmp, 'p.bsdiff'); put(path, bsdiff4.diff(old, bytes(new))); got, pieces = PB.patched(old, path)
    plain = b''.join(old[at:at + n] if at >= 0 else bytes(n) for at, n in pieces); wrong = [i for i in range(len(new)) if plain[i] != new[i]]
    check(got == new and len(plain) == len(new) and set(wrong) <= set(range(50, 54)) and all(at + n <= len(old) for at, n in pieces), 'the pieces of a patch, wrong only where it corrects')
    check(PB.runs([(0, 5), (4, 6), (12, 7)], PB.goes_on) == [[0, [5, 6]], [12, [7]]], 'neighbouring own words are one row')
    rows = PB.runs([(0, ('pc', 8, 0)), (4, ('pc', 12, 0)), (8, ('old', 16, 0)), (12, ('old', 20, 1))], PB.taken_on)
    check([[o, len(v)] for o, v in rows] == [[0, 2], [8, 1], [12, 1]], 'words from one place in one byte order are one row')
    f32 = lambda v: struct.unpack('<I', struct.pack('<f', v))[0]; name = 'data table 5'
    kinds = [PB.kind_of(name, v) for v in (77, 0xfffffffe, f32(0.57), struct.unpack('<I', b'Text')[0], 0x13250108)]
    check(kinds == ['number', 'number', 'decimal number', 'letters', 'pair of numbers or place'] and PB.kind_of(name + ', pointers', 5) == 'pointers', 'what own words look like: %s' % kinds)


class Made:
    """a made-up game, Xbox files and a plan"""
    def __init__(self, tmp):
        self.tmp, self.room, self.suit = tmp, struct.pack('>50I', *range(50)), b'suit xbox' * 40; self.exe = b'exe before ' * 60, b'exe after ' * 60
        self.done = struct.pack('<50I', *range(50))[:-4] + struct.pack('<I', 4711); self.plan = os.path.join(tmp, 'plan')
        fix = {'room.bin': dict(size=200, copy=[[-1, 200]], sections=[['file', 0, [[196, 4711]], [[0, 'file', 0, 49, 1]]]]), 'suit.bin': dict(size=360)}
        files = [dict(rel=rel, md5=md5(new), size=len(new), mode='plain', aux=[], dlc='dlc1', old_md5=md5(src), source=dict(kind='xbox', archive=pack, name=rel, spec=ANY, md5=md5(src)))
                 for rel, pack, src, new in (('room.bin', 'pack10.000', self.room, self.done), ('suit.bin', 'pack2.000', self.suit, self.suit))]
        write_plan(self.plan, files, fix); put(os.path.join(tmp, 'exe.bsdiff'), bsdiff4.diff(*self.exe)); self.files = files

    def game(self, name, packs, room=None):
        g, dlc = os.path.join(self.tmp, name), os.path.join(self.tmp, name + '_xbox'); os.makedirs(g); os.makedirs(dlc)
        for n in ('patch.000', 'bigfile.000'): X._bigfile(os.path.join(g, n), {}, '<')
        put(os.path.join(g, 'tru.exe'), self.exe[0])
        for p in packs: self.pack(dlc, p, room)
        return g, dlc

    def pack(self, dlc, name, room=None):
        X._bigfile(os.path.join(dlc, name), {'suit.bin': (ANY, self.suit)} if name == 'pack2.000' else {'room.bin': (ANY, room or self.room)})

    def with_exe(self):
        """a kit with one file and an exe patch: a plan holds no exe patch, and the exe catalogue does not know a made-up exe"""
        kit = os.path.join(self.tmp, 'kit'); src, new = self.exe; put(os.path.join(kit, 'patches', 'exe.bsdiff'), bsdiff4.diff(src, new))
        man = dict(format=3, build='MADE UP', files=[], exe=dict(md5=md5(new), size=len(new), source=dict(md5=md5(src)), patch='patches/exe.bsdiff'))
        put(os.path.join(kit, 'manifest.json'), json.dumps(man).encode()); return kit

    def install(self, g, dlc, *more, recipe=None):
        cmd = [sys.executable, '-I', '-X', 'utf8', os.path.join(ROOT, 'scripts', 'install_dlc.py'), '--game', g, '--dlc', dlc, '--kit', recipe or self.plan]
        p = subprocess.run(cmd + ['--jobs', '1', '--offline', '--no-extras', *more], capture_output=True, text=True, encoding='utf-8', errors='replace', env=dict(os.environ, TRU_RUN_LOG='off'))
        return p.returncode, p.stdout + p.stderr


def kitting(tmp):
    """the builder from a whole kit: MD5.txt, a list the port wrote, is left out; any other file without a source stops it with its name"""
    m = Made(tmp); g, dlc = m.game('game', ('pack10.000', 'pack11.000', 'pack2.000')); files = []; done = {'room.bin': (m.room, m.done), 'suit.bin': (m.suit, m.suit)}
    for f in m.files: files.append(dict(f, patch='patches/%s.bsdiff' % f['rel'])); put(os.path.join(tmp, 'kit', files[-1]['patch']), bsdiff4.diff(*done[f['rel']]))

    def build(name, *ready):
        man = dict(format=3, build='MADE UP', files=files + [dict(rel=q, md5=md5(b'x'), size=1, mode='plain', aux=[], dlc='shared', source=None, patch='authored/' + q) for q in ready])
        put(os.path.join(tmp, 'kit', 'manifest.json'), json.dumps(man).encode()); out = os.path.join(tmp, name)
        args = ['--kit', os.path.join(tmp, 'kit'), '--pc', g, '--dlc', dlc, '--xbox-tu', dlc, '--index', os.path.join(tmp, 'index'), '--jobs', '1', '--out', out]
        text = io.StringIO()
        with mock.patch.object(sys, 'argv', ['install_plan_build.py'] + args), mock.patch.object(PB.section_numbers, 'Numbers', lambda: None), contextlib.redirect_stdout(text):
            try: PB.main()                                 # in this process: the table of section numbers belongs to one build, these files need none
            except SystemExit as e: text.write(str(e))
        return text.getvalue(), out
    try:
        text, out = build('plan_a', 'MD5.txt')
        check('left out of the plan' in text and 'MD5.txt' in text and [f['rel'] for f in P.load(out)['files']] == ['room.bin', 'suit.bin'], 'a kit with MD5.txt: a plan of the other files')
        text, out = build('plan_b', 'MD5.txt', 'menu.raw')
        check(text.endswith('something ready made: menu.raw') and not os.path.exists(out), 'another ready-made file: no plan, the file is named')
    finally: PB.K.ARC = PB.K.PCIDX = None; os.environ.pop('TRU_KIT_XBOX_TU', None); close_archives()


def updating(tmp):
    """a smaller kit replaces its files in the plan, the others keep their lines; another table, other game files or no exe: refused"""
    m = Made(tmp); before = P.load(m.plan); parts = lambda *rows: {P.FILES: [dict(e, md5='new') for e in rows], P.FIXES: {e['rel']: dict(size=9) for e in rows}, **{n: {} for n in P.PACKED.values()}}
    head = dict(P.read_part(m.plan, P.HEAD), build='NEXT', exe=dict(md5='x')); head.pop('parts'); old = head.pop('tables'); more = dict(m.files[0], rel='zoo.bin')
    got, tables, new = PB.updated(m.plan, head, {}, parts(m.files[0], more)); out = os.path.join(tmp, 'next'); P.dump(out, dict(got, tables=tables), new); after = {e['rel']: e for e in P.load(out)['files']}
    was = {e['rel']: e for e in before['files']}
    check(sorted(after) == ['room.bin', 'suit.bin', 'zoo.bin'] and after['suit.bin'] == was['suit.bin'] and after['room.bin']['md5'] == 'new' and after['room.bin']['fix'] == dict(size=9) and tables == old,
          'an update: the files of the kit replaced or added, the others as they were')

    got, tables, new = PB.updated(m.plan, head, {}, parts(more), ['room.bin']); out = os.path.join(tmp, 'renamed'); P.dump(out, dict(got, tables=tables), new)
    check(sorted(e['rel'] for e in P.load(out)['files']) == ['suit.bin', 'zoo.bin'] and not any('room.bin' in new[n] for n in new if n != P.FILES), 'an update: a file the build no longer has leaves every part of the plan')

    def refused(head, tables, word, drop=()):
        try: PB.updated(m.plan, head, tables, parts(m.files[0]), drop)
        except ValueError as e: return word in str(e)
        return False
    with mock.patch.object(P, 'read_part', lambda folder, name, read=P.read_part: dict(read(folder, name), tables=dict(orders='a')) if name == P.HEAD else read(folder, name)):
        check(refused(head, dict(orders='b'), 'orders'), 'a kit made with another table: refused, the table is named')
    check(refused(dict(head, archives='other'), {}, 'other game files') and refused(dict(head, exe=None), {}, 'tru.exe'), 'other game files or a kit without the exe: refused')
    check(refused(head, {}, 'nothing.bin', ['nothing.bin']) and refused(head, {}, 'room.bin', ['room.bin']), 'to leave out: a file the plan does not have, or one of the kit: refused')


def installing(tmp):
    m = Made(tmp); both = 'pack10.000', 'pack11.000'; there = lambda g, rel: os.path.isfile(os.path.join(g, 'mods', rel))
    g, dlc = m.game('costume', both); rc, text = m.install(g, dlc)
    check(rc == 0 and open(os.path.join(g, 'mods', 'room.bin'), 'rb').read() == m.done and not there(g, 'suit.bin'), 'an install from a plan, one costume pack missing (exit %d)%s' % (rc, '' if rc == 0 else text[-600:]))
    check('nothing to do' in m.install(g, dlc)[1], 'again: nothing to do'); m.pack(dlc, 'pack2.000'); rc, text = m.install(g, dlc)
    check(rc == 0 and there(g, 'suit.bin') and 'pack2.000 is there now' in text and '1 built' in text, 'the costume pack put there later: only its file is built')
    check('nothing to do' in m.install(g, dlc)[1], 'again: nothing to do')
    kit = m.with_exe(); g, dlc = m.game('exe', both); m.install(g, dlc, '--no-exe', recipe=kit); rc, text = m.install(g, dlc, recipe=kit)
    check(rc == 0 and open(os.path.join(g, 'tru.exe'), 'rb').read() == m.exe[1], 'first with --no-exe, then without: tru.exe is made')
    check('nothing to do' in m.install(g, dlc, recipe=kit)[1], 'again: nothing to do')
    g, dlc = m.game('left', both); left = os.path.join(g, 'mods.new_20260101_000000'); put(os.path.join(left, 'old.bin'), b'x' * 999); put(os.path.join(left, I.JOURNAL), b'{"build": "x", "build_id": "0"}\n')
    rc, text = m.install(g, dlc); check(rc == 0 and 'NOTE: mods.new_20260101_000000' in text and os.path.isdir(left), 'the stopped install of another build is named, not deleted')
    g, dlc = m.game('other', both, m.room[:-1] + b'!'); before = bytes_of(g); rc, text = m.install(g, dlc)
    check(rc == 1 and 'pack10.000' in text and 'another version' in text and 'room.bin' in text and 'Processing' not in text and bytes_of(g) == before,
          'Xbox files of another version: named before the build, nothing written')
    rc, text = m.install(g, dlc, recipe=os.path.join(tmp, 'none')); check(rc == 1 and 'No manifest.json' in text and bytes_of(g) == before, 'a kit folder without a kit: a clear stop')


def title_update(tmp):
    """a plan that takes words from the title update: without the file a stop before the build that names it and its place, with it an install.
    Without a need in the plan, and with a kit, it stays optional"""
    m = Made(tmp); update = b'title update file!'; place = dict(archive=I.TITLE_UPDATE, name='room.bin', spec=ANY, md5=md5(update)); need = os.path.join(tmp, 'need')
    fix = {'room.bin': dict(size=200, copy=[[-1, 200]], update=place, sections=[['file', 0, [[196, 4711]], [[0, 'file', 0, 49, 1]]]]), 'suit.bin': dict(size=360)}
    write_plan(need, m.files, fix); g, dlc = m.game('without', ('pack10.000', 'pack11.000')); before = bytes_of(g)
    for more in ((), ('--check',)):
        rc, text = m.install(g, dlc, *more, recipe=need)
        check(rc == 1 and 'TitleUpdate.000' in text and dlc in text and '--xbox-tu' in text and 'room.bin' in text and 'Processing' not in text and bytes_of(g) == before,
              'no title update%s: a stop before the build, with the name of the file and its place' % (' with --check' if more else ''))
    other = os.path.join(tmp, 'else', I.TITLE_UPDATE); os.makedirs(os.path.dirname(other)); X._bigfile(other, {'room.bin': (ANY, update)})
    rc, text = m.install(g, dlc, '--xbox-tu', other, recipe=need)
    found = [q for q in text.splitlines() if q.startswith('found TitleUpdate.000')]
    check(rc == 0 and open(os.path.join(g, 'mods', 'room.bin'), 'rb').read() == m.done and len(found) == 1 and 'optional' not in found[0], 'the title update from --xbox-tu: installed (exit %d)' % rc)
    g, dlc = m.game('free', ('pack10.000', 'pack11.000')); rc, text = m.install(g, dlc); check(rc == 0 and 'TitleUpdate' not in text, 'a plan that takes nothing from it: not asked for')
    kit = os.path.join(tmp, 'old_kit'); f = dict(m.files[0], patch='patches/r.bsdiff', aux=['xdrm'], xdrm=place); put(os.path.join(kit, 'patches', 'r.bsdiff'), b'')
    put(os.path.join(kit, 'manifest.json'), json.dumps(dict(format=3, build='KIT', files=[f])).encode())
    g, dlc = m.game('by_kit', ('pack10.000', 'pack11.000')); rc, text = m.install(g, dlc, recipe=kit)
    kept = rc == 1 and 'needs the Xbox title update' in text and 'is required' not in text; check(kept, 'a kit without it: as before%s' % ('' if kept else text[-600:]))


def in_packages(tmp):
    """the Xbox files as the console has them: taken out, the same install; the made-up files are 'another version', which is said and decided by the
    parts the plan needs; a package that is cut off stops before the build"""
    from tru_packages_selftest import make_package
    m = Made(tmp); update = b'title update file!'; place = dict(archive=I.TITLE_UPDATE, name='room.bin', spec=ANY, md5=md5(update)); need = os.path.join(tmp, 'need')
    fix = {'room.bin': dict(size=200, copy=[[-1, 200]], update=place, sections=[['file', 0, [[196, 4711]], [[0, 'file', 0, 49, 1]]]]), 'suit.bin': dict(size=360)}
    write_plan(need, m.files, fix)

    def console(name, room=None):
        g, dlc = m.game(name, ('pack10.000', 'pack11.000', 'pack2.000'), room); X._bigfile(os.path.join(dlc, I.TITLE_UPDATE), {'room.bin': (ANY, update)})
        content = os.path.join(tmp, name + ' content'); where = {}
        for n in ('pack10.000', 'pack11.000', 'pack2.000', I.TITLE_UPDATE):
            folder = os.path.join(content, '0' * 16, '534307EC', '000B0000' if n == I.TITLE_UPDATE else '00000002'); os.makedirs(folder, exist_ok=True)
            where[n] = Path(folder, md5(n.encode())); make_package(where[n], [('spa.bin', b'x'), (n, open(os.path.join(dlc, n), 'rb').read())], kind=0xB0000 if n == I.TITLE_UPDATE else 2)
        return g, content, os.path.dirname(where['pack10.000']), where
    tree = lambda folder: {p.relative_to(folder).as_posix(): p.read_bytes() for p in Path(folder).rglob('*') if p.is_file()}
    g, content, dlcs, where = console('console'); before = tree(content); rc, text = m.install(g, dlcs, '--check-inputs', recipe=need)
    taken = os.path.join(content, 'trudlcport_xbox_files')
    check(rc == 0 and sorted(os.listdir(taken)) == sorted(where) and 'mods' not in os.listdir(g), 'packages: the check takes the files out, the game folder stays (exit %d)%s' % (rc, '' if rc == 0 else text[-900:]))
    check(text.count('another version') >= 4 and 'damaged' not in text and 'content id' in text, 'another version is named as one')
    rc, text = m.install(g, dlcs, recipe=need); done = lambda n: open(os.path.join(g, 'mods', n), 'rb').read()
    check(rc == 0 and done('room.bin') == m.done and done('suit.bin') == m.suit and 'Unpacking' not in text, 'the install uses them, the result is the same (exit %d)%s' % (rc, '' if rc == 0 else text[-900:]))
    check({k: v for k, v in tree(content).items() if 'trudlcport_xbox_files' not in k} == before, 'the packages stay as they are')
    for n in os.listdir(taken): os.remove(os.path.join(taken, n))
    os.rmdir(taken); rc, text = m.install(g, dlcs, recipe=need); check('nothing to do' in text and not os.path.exists(taken), 'installed already: nothing is taken out again')
    g, content, dlcs, where = console('cut'); before = bytes_of(g); os.truncate(where['pack11.000'], os.path.getsize(where['pack11.000']) - 1)
    rc, text = m.install(g, content, recipe=need)
    check(rc == 1 and 'pack11.000 not found' in text and 'is cut off' in text and 'Processing' not in text and bytes_of(g) == before, 'a package that is cut off: a clear stop%s' % ('' if rc == 1 else text[-600:]))
    g, content, dlcs, where = console('misfit', m.room[:-1] + b'!'); before = bytes_of(g); rc, text = m.install(g, content, recipe=need)
    check(rc == 1 and 'another version' in text and 'room.bin' in text and 'Processing' not in text and bytes_of(g) == before, 'another version that does not fit: named before the build')


def packages():
    new, old = dict(exe=dict(md5='1')), dict(exe=dict(md5='1', patch='patches/exe')); one, both = {'pack10.000': ''}, {'pack10.000': '', 'pack11.000': ''}
    M = I.packs_missing
    check(M(both, new) is None and M(one, old, True) is None and M(one, new, True) is None, 'the packages are there, or this install needs only DLC 1')
    check(M({}, new)[0].count('.000') == 2, 'both missing packages are named at once')
    check('--dlc1-only' in M(one, old)[1] and '--dlc1-only' not in M(one, new)[1] and 'also for DLC 1 alone' in M(one, new)[1], 'DLC 1 alone is offered only where it works')


def pc_archive(tmp):
    """a PC archive with other contents: fine as long as every part the plan names is the same"""
    path = os.path.join(tmp, 'pc'); os.makedirs(path); files = [dict(rel='x', pcsec=[dict(archive='bigfile.000', hash=I.crc('a'), spec=ANY, parts=[['s', 0, 4, md5(b'same')]])])]
    for n in ('patch.000', 'bigfile.000'): X._bigfile(os.path.join(path, n), {'a': (ANY, b'same'), 'b': (ANY, b'1')}, '<')
    known = {n: I.contents_md5(I.Archive(os.path.join(path, n), 'le')) for n in ('patch.000', 'bigfile.000')}
    check(I.input_problems(files, {}, path, known) == [], 'the PC archives the plan was made with')
    X._bigfile(os.path.join(path, 'bigfile.000'), {'a': (ANY, b'same'), 'b': (ANY, b'22')}, '<')
    check(I.contents_md5(I.Archive(os.path.join(path, 'bigfile.000'), 'le')) != known['bigfile.000'] and I.input_problems(files, {}, path, known) == [], 'another archive with the same parts is fine')
    X._bigfile(os.path.join(path, 'bigfile.000'), {'a': (ANY, b'SAME!'), 'b': (ANY, b'1')}, '<'); bad = I.input_problems(files, {}, path, known)
    check(len(bad) == 1 and bad[0].startswith('bigfile.000') and '1 of the 1' in bad[0], 'another archive with another part is named')
    close_archives()


def repository():
    if not I.is_plan(I.PLAN):
        check(I.recipe_folder('k') == 'k' and I.recipe_folder().endswith('kit'), 'no build plan in this repository: the installer uses a kit as before'); return
    m = P.load(); tables = P.read_part(P.PATH, P.HEAD)['tables']; now = {}
    for key, tool, make in (('orders', 'section_orders', 'Orders'), ('numbers', 'section_numbers', 'Numbers'), ('fixes', 'section_fixes', 'Fixes')): now[key] = getattr(I.repo_tool(tool), make)().md5
    now['formats'] = I.repo_tool('vertex_formats').load()['md5']
    check(tables == now, 'the plan was made with the tables of this repository (else: tools/release/install_plan_build.py from a kit made with them)')
    check(all(e['source'] and e['fix']['size'] and 'patch' not in e for e in m['files']) and not {k for e in m['files'] for k in e['aux']} - I.KNOWN_AUX, '%d files, each with a source and a rule this installer knows' % len(m['files']))
    kinds = collections.Counter(PB.kind_of(s[0], v) for e in m['files'] for s in e['fix'].get('sections', ()) for r in s[2] for v in r[1:])
    check(not kinds['letters'], 'own words: %s' % dict(kinds))
    glue = sum(op[0] == 'g' for e in m['files'] for l in (e.get('shdr') or {}).get('libs', ()) for s in l['entries'] for op in s['rec']['ops']); check(glue == 0, 'no stored shader instruction')
    check(I.recipe_folder() == I.PLAN and I.is_plan(I.PLAN), 'the installer uses it without --kit')


def main():
    with tempfile.TemporaryDirectory() as tmp:
        for part, name in ((reading, 'r'), (correcting, None), (twinned, None), (building, 'b'), (kitting, 'k'), (updating, 'u'), (installing, 'i'), (title_update, 't'), (in_packages, 'x'), (packages, None), (pc_archive, 'p')):
            if name: os.makedirs(os.path.join(tmp, name)); part(os.path.join(tmp, name))
            else: part()
    repository(); print('%d checks failed' % len(FAILS) if FAILS else 'all checks passed')
    return 1 if FAILS else 0


if __name__ == '__main__':
    sys.exit(main())
