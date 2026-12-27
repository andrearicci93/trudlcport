"""Single words of converted DLC files with a wrong byte order or a wrong number, found by comparing two conversions of the same Xbox files.

Why: two conversions of one Xbox file differ where one of them guessed. The comparison only gave the PLACES below. What belongs there is read
from the user's own base game each time, which holds the same thing for the Xbox and for the PC. Without a clear answer a word stays as it is.

Rules:
  like       words of LIKE: the base words with the same Xbox value and the most equal neighbours (of the 12 words around) must all have the
             same byte order in the PC game. Places of one line are the same field of one record list and are decided together
  place      words of PLACE: the base words behind the same pointers from the root, in tables with a root block of the same length, must all have
             the same byte order in the PC game
  player     words of PLAYER in the DLC 2 player's table 20212: the word at the same way of pointers in Lara's own table, when it holds the same
             Xbox value there
  paths      script 3581 ("skip the cutscene?", Xbox 1015): two UI paths of one u16 each, as in the PC game's own copy of this script
  types      the name of a native type in a script {0x2a, u16 Symbol, u16 0, script number}: the PC game writes one Symbol for each type
  objects    the start value of a member of the native type `animation` begins with {u16 object, u16 number of the animation in that object}. The
             PC number of the object is the one with the same name in the PC game's object list; an object only the DLC has keeps the number of
             the DLC's list. Every script is read, there is no list of places

  python -I tools/compared_words_fix.py proof [--xbox-base DIR] [--pc DIR]
        every rule on the base game itself, a table is never its own evidence; exit 1 when one judged word is not the PC word
  python -I tools/compared_words_fix.py scan TREE [--dlc DIR] [--xbox-base DIR] [--pc DIR] [--names a.drm,b.drm] [--rules like,types] [--report R.json]
        nothing is written; exit 1 when a word is wrong
  python -I tools/compared_words_fix.py fix TREE OUT [the same options]
        changed files go to OUT/<name>, each read back and scanned again (0 words left); TREE is never written
  python -I tools/compared_words_fix.py selftest      made-up tables, no game file
DIR and settings as in tools/record_words_fix.py. About three minutes, one process.
"""
import bisect
import collections
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_reloc as R
import drm_write as DW
import objlists as OL
import record_words_fix as W
from names import crc
from xbox_pc_pairs import PACKS, Files, paired

RULES = ('like', 'place', 'player', 'paths', 'types', 'objects')
AROUND = [d for d in range(-6, 7) if d]
NEAREST = ((12, 4), (11, 4), (10, 4), (9, 4), (8, 4), (7, 100), (6, 100))      # rule like: (equal neighbours, base words needed); fewer equal: many words
# rule like: Xbox number of the table -> groups of places
LIKE = {20212: ((0x2e460, 0x2e488, 0x2e4b0, 0x2e5a0, 0x2e5c8, 0x2e5f0, 0x2e618, 0x2e640, 0x2e668, 0x2e690), (0x33b30,)),
        20788: ((0x120,),), 23464: ((0x20,),), 25235: ((0x420,),), 26869: ((0x474,),)}
PLACE = {26600: (0x6c, (0xc,), 0xb4)}               # rule place: length of the root block, offsets of the pointers, offset of the word
PLAYER = {20212: (0x2e994, 0x2f254, 0x2f2d8)}
LARA = ('lara', 'lara_bikini', 'lara_casual', 'lara_jungle_a', 'lara_jungle_b', 'lara_snow_heavy', 'lara_snow_light')   # base files with a player's table
BIG, DEEP = 0x40000, 9                              # size of a player's table, and how many pointers a way may have
HEAD = 0xc8                                         # root pointer to the data of a person or an enemy
PATHS = {3581: ('l1_baldrs_sideroom.drm', (0xc88, 0xc98))}
NEAR = [d for d in range(-4, 13) if d]              # rule paths: the words around, at least MIN_NEAR of these 16 must be equal
MIN_NEAR, TYPE_MARK = 9, 0x2a
ANIMATION = 54                                      # rule objects: Xbox number of the native type `animation`
OBJECT_LISTS = {'DLC': ('xbox_dlc_dir', PACKS, 'xenon-w', 'be'), 'Xbox game': ('xbox_game_dir', ('layer2', 'layer1'), 'xenon-w', 'be'),
                'PC game': ('game_dir', ('patch', 'bigfile'), 'pc-w', 'le')}


# ---------------------------------------------------------------- rule like
def around(t, o):
    """the 12 words around a word; a pointer or a number of a section counts as 'pointer', a place outside the table as 'edge'"""
    return tuple('edge' if not 0 <= o + 4 * d <= len(t.data) - 4 else 'pointer' if o + 4 * d in t.skip else t.data[o + 4 * d:o + 4 * d + 4] for d in AROUND)


class Like:
    """for each Xbox word asked for: every base word with this value, its neighbours, the byte orders that give the PC word, and its table"""
    def __init__(self, values): self.rows = {v: [] for v in values}

    def add(self, table, pc):
        h = hashlib.md5(table.data).digest()
        for v, rows in self.rows.items():
            o = table.data.find(v)
            while o >= 0:
                if o % 4 == 0 and o not in table.skip: rows.append((around(table, o), W.fitting(v, pc[o:o + 4]), h, pc[o:o + 4]))
                o = table.data.find(v, o + 1)

    def orders(self, words, without=None):
        """[(value, neighbours)] of one group -> the byte orders every one of the nearest base words allows. The nearest: the first line of NEAREST
        with enough base words in MIN_TABLES tables"""
        found = []
        for v, near in words:
            for row in self.rows.get(v, ()):
                if row[2] != without: found.append((sum(a == b for a, b in zip(near, row[0])), row[1], row[2]))
        for least, enough in NEAREST:
            best = [q for q in found if q[0] >= least]
            if len(best) >= enough and len({q[2] for q in best}) >= W.MIN_TABLES: return frozenset.intersection(*(q[1] for q in best)), len(best), least
        return frozenset(), 0, 0

    def want(self, words, k, without=None):
        """the PC word for word k of a group, or None"""
        got = {W.order(words[k][0], n) for n in self.orders(words, without)[0]}
        return got.pop() if len(got) == 1 else None


# ---------------------------------------------------------------- rule place
def place(t, way):
    """offset of the word of PLACE in a table, or None"""
    size, pointers, last = way
    if t.end(0) != size: return None
    a = 0
    for p in pointers:
        a = t.ptr.get(a + p)
        if a is None: return None
    return a + last if a + last + 4 <= t.end(a) and a + last not in t.skip else None


class Places:
    """per place: [(byte orders that give the PC word, table)] of the base words that tell the orders apart"""
    def __init__(self): self.rows = {n: [] for n in PLACE}

    def add(self, table, pc):
        for n, way in PLACE.items():
            o = place(table, way)
            fits = W.fitting(table.data[o:o + 4], pc[o:o + 4]) if o is not None else W.ORDERS
            if len(fits) < len(W.ORDERS): self.rows[n].append((fits, hashlib.md5(table.data).digest()))

    def want(self, n, x4, without=None):
        rows = [f for f, h in self.rows[n] if h != without]
        if len(rows) < W.MIN_WORDS: return None
        got = {W.order(x4, q) for q in frozenset.intersection(*rows)}
        return got.pop() if len(got) == 1 else None


# ---------------------------------------------------------------- rule player
class Pair:
    """a table of the base game as the Xbox and as the PC version; the lengths may differ"""
    def __init__(self, name, x, p):
        self.name, self.x = name, W.Table(x.id, x.data, x.reloc)
        self.pc, self.ptr = p.data, dict(R.parse(p.reloc, 'le').internal)
        self.starts = sorted({0} | set(self.ptr.values()))

    def end(self, a):
        k = bisect.bisect_right(self.starts, a)
        return self.starts[k] if k < len(self.starts) else len(self.pc)


def same_ways(t, pair):
    """{offset in t: {(Xbox word, PC word)}} of the pair's words at the same way of pointers from the root"""
    b, out, seen, todo = pair.x, collections.defaultdict(set), set(), [(0, 0, 0, 0)]
    while todo:
        u, v, w, deep = todo.pop()
        if (u, v) in seen or deep > DEEP: continue
        seen.add((u, v))
        for d in range(0, min(t.end(u) - u, b.end(v) - v, pair.end(w) - w) - 3, 4):
            here = u + d in t.ptr, v + d in b.ptr, w + d in pair.ptr
            if all(here): todo.append((t.ptr[u + d], b.ptr[v + d], pair.ptr[w + d], deep + 1))
            elif not any(here) and u + d not in t.skip and v + d not in b.skip: out[u + d].add((b.data[v + d:v + d + 4], pair.pc[w + d:w + d + 4]))
    return out


def player_want(t, o, ways):
    """the one PC word of the base words at the same way with the same Xbox value, or None; ways: a result of same_ways for each base table"""
    got = {pc for w in ways for x4, pc in w.get(o, ()) if x4 == t.data[o:o + 4]}
    word = got.pop() if len(got) == 1 else None
    return word if word and W.fitting(t.data[o:o + 4], word) else None


def lara_pairs(files, names=LARA):
    """the data tables over BIG bytes of these files, each content once"""
    out, seen = [], set()
    for n in names:
        XD, PD = files.base_xbox(n + '.drm'), files.base_pc(n + '.drm')
        if XD is None or PD is None: raise SystemExit('%s.drm: not in the base files given' % n)
        for k, x, p in paired(XD, PD, n):
            h = hashlib.md5(x.data + p.data).digest()
            if x.type != 7 or len(x.data) <= BIG or h in seen: continue
            seen.add(h); out.append(Pair(n, x, p))
    return [q for q in out if HEAD in q.x.ptr]


# ---------------------------------------------------------------- rules paths and types
def script_words(s):
    rel = R.parse(s.reloc, 'le')
    out = [s.data[o:o + 4] for o in range(0, len(s.data) - 3, 4)]
    for o in rel.pointer_offsets(): out[o // 4] = 'pointer'
    for o in rel.id_offsets(): out[o // 4] = 'number'
    return out


def path_wants(mine, base, offsets):
    """{offset: word of the base script at the same place}: the one place where most words around are the same. The copies can differ in length
    (a virtual function more), so the offset itself is not compared"""
    a, b, out = script_words(mine), script_words(base), {}
    for o in offsets:
        i = o // 4
        near = [d for d in NEAR if 0 <= i + d < len(a)]
        score = collections.Counter({j: sum(0 <= j + d < len(b) and a[i + d] == b[j + d] for d in near) for j in range(len(b)) if isinstance(b[j], bytes)})
        best = score.most_common(2)
        if len(best) == 2 and best[0][1] >= MIN_NEAR and best[0][1] > best[1][1]: out[o] = b[best[0][0]]
    return out


def type_names(s):
    """[(offset of {u16 Symbol, u16 0}, number of the native script)]"""
    mark = struct.pack('<I', TYPE_MARK)
    return [(o - 4, struct.unpack_from('<I', s.data, o)[0]) for o, t in sorted(R.parse(s.reloc, 'le').id_offsets().items())
            if t == 8 and o >= 8 and s.data[o - 8:o - 4] == mark]


class Types:
    """number of a native script -> the words the PC game writes in front of it"""
    def __init__(self): self.names, self.seen = collections.defaultdict(collections.Counter), set()

    def add(self, D):
        for s in D.sections:
            if s.type != 8 or s.data in self.seen: continue
            self.seen.add(s.data)
            for o, n in type_names(s): self.names[n][s.data[o:o + 4]] += 1

    def want(self, n):
        v = self.names.get(n)
        return next(iter(v)) if v and len(v) == 1 and sum(v.values()) >= W.MIN_WORDS else None


# ---------------------------------------------------------------- rule objects
def object_list(files, which):
    """{number: name} of the user's own objectlist.txt"""
    key, archives, platform, endian = OBJECT_LISTS[which]
    for n in archives:
        a = files.arc(key, n, endian)
        hit = a.find(crc('\\tr8\\%s\\objectlist.txt' % platform)) if a else []
        if hit: return OL.read_objectlist(a.read(hit[0]))
    raise SystemExit('objectlist.txt: not in the files of the %s given' % which)


def object_numbers(files, which):
    """{Xbox number of an object: PC number}, by the names in the lists of the PC game and of `which`"""
    return OL.build_remap(object_list(files, 'PC game'), object_list(files, which))


def animation_values(s):
    """offsets of {u16 object, u16 animation}: the start values of the members with the native type `animation` of an Xbox script"""
    rel = R.parse(s.reloc, 'be'); ptr = dict(rel.internal)
    starts = [ptr[o + 8] for o, t in sorted(rel.id_offsets().items()) if t == 8 and o + 8 in ptr and struct.unpack_from('>I', s.data, o)[0] == ANIMATION]
    return [a + 4 for a in starts if ptr.get(a) == a + 4 and a + 8 <= len(s.data)]


def same_places(x, p):
    return len(x.data) == len(p.data) and dict(R.parse(x.reloc, 'be').internal) == dict(R.parse(p.reloc, 'le').internal)


def object_wants(x, p, numbers):
    """[(offset, PC word or None)] of the start values of an Xbox script; None: an object without a name, or a PC script with other places"""
    out = []
    for o in animation_values(x):
        thing, animation = struct.unpack_from('>2H', x.data, o)
        out.append((o, struct.pack('<2H', numbers[thing], animation) if thing in numbers and same_places(x, p) else None))
    return out


# ---------------------------------------------------------------- one file
def groups(t):
    """[(rule like: offsets, [(value, neighbours)])] of a table"""
    return [(g, [(t.data[o:o + 4], around(t, o)) for o in g]) for g in LIKE.get(t.number, ()) if g[-1] + 4 <= len(t.data) and not t.skip & set(g)]


class Base:
    """what the rules read from the user's base game"""
    def __init__(self, files, rules, values):
        self.files, self.like, self.places, self.types, self.lara, self.ways = files, Like(values), Places(), Types(), [], {}
        if {'like', 'place'} & set(rules):
            for n, t, pc in W.base_tables(files, W.base_names()):
                if 'like' in rules: self.like.add(t, pc)
                if 'place' in rules: self.places.add(t, pc)
        if 'player' in rules: self.lara = lara_pairs(files)
        if 'types' in rules:
            for n in W.base_names() + ['generalbank']:
                D = files.base_pc(n + '.drm')
                if D is not None: self.types.add(D)
        self.objects = object_numbers(files, 'DLC') if 'objects' in rules else {}

    def walked(self, t):
        h = hashlib.md5(t.data).digest()
        if h not in self.ways: self.ways[h] = [same_ways(t, q) for q in self.lara]
        return self.ways[h]


def wants(t, base, rules):
    """(offset, PC word or None, rule) of every judged word of a data table"""
    if 'like' in rules:
        for g, words in groups(t):
            for k, o in enumerate(g): yield o, base.like.want(words, k), 'like'
    if 'place' in rules and t.number in PLACE:
        o = place(t, PLACE[t.number])
        if o is not None: yield o, base.places.want(t.number, t.data[o:o + 4]), 'place'
    if 'player' in rules:
        for o in PLAYER.get(t.number, ()): yield o, player_want(t, o, base.walked(t)), 'player'


def plan(XD, PD, base, rules, name=''):
    """[(section, offset, old, new, number, rule)], words judged per rule, words left because the base game gives no answer"""
    todo, judged, left = {}, collections.Counter(), collections.Counter()
    def put(k, o, s, want, rule):
        if want is None: left[rule] += 1; return
        judged[rule] += 1
        if s.data[o:o + 4] != want: todo[k, o] = s.data[o:o + 4], want, s.id, rule
    for k, x, p in paired(XD, PD, name):
        if x.type == 8 and 'objects' in rules:
            for o, want in object_wants(x, p, base.objects): put(k, o, p, want, 'objects')
        if x.type != 7 or len(x.data) != len(p.data): continue
        t = W.Table(x.id, x.data, x.reloc)
        for o, want, rule in wants(t, base, rules):
            if want is None or W.fitting(t.data[o:o + 4], p.data[o:o + 4]): put(k, o, p, want, rule)
    for k, s in enumerate(PD.sections):
        if s.type != 8: continue
        if 'paths' in rules and s.id in PATHS:
            other, offsets = PATHS[s.id]
            twin = next(q for q in base.files.base_pc(other).sections if q.type == 8 and q.id == s.id)
            got = path_wants(s, twin, offsets)
            for o in offsets: put(k, o, s, got.get(o), 'paths')
        for o, n in type_names(s) if 'types' in rules else (): put(k, o, s, base.types.want(n), 'types')
    return [q + v for q, v in sorted(todo.items())], judged, left


def asked(files, tree, names):
    """the Xbox words rule like looks for: read from the DLC files of the tree that hold the tables of LIKE"""
    values = set()
    for name in W.tree_files(tree, names):
        XD = files.dlc_xbox(W.CLONES.get(name, name).replace('/', '\\'))
        for s in XD.sections if XD else ():
            if s.type == 7 and s.id in LIKE:
                for g, words in groups(W.Table(s.id, s.data, s.reloc)): values |= {v for v, _ in words}
    return values


def write(name, raw, PD, changes, out):
    """the changed file, read back: (the DRM, only the planned bytes differ)"""
    before = [(s.type, s.id, s.data, s.reloc) for s in PD.sections]
    W.apply(PD, changes)
    new = PD.write('le')
    dst = os.path.join(out, name); os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
    with open(dst, 'wb') as fh: fh.write(DW.cdrm_encode(new, 'le') if raw[:4] == b'CDRM' else new)
    with open(dst, 'rb') as fh: ND = DW.read(fh.read(), 'le')
    planned = {(c[0], c[1] + j) for c in changes for j in range(4) if c[2][j] != c[3][j]}
    got = {(k, j) for k, (s, b) in enumerate(zip(ND.sections, before)) if s.data != b[2] for j in range(len(b[2])) if s.data[j] != b[2][j]}
    same = [(s.type, s.id, len(s.data), s.reloc) for s in ND.sections] == [(b[0], b[1], len(b[2]), b[3]) for b in before]
    return ND, same and got == planned


def run(tree, out, names, files, rules, report=None):
    """scan (out None) or fix; returns the number of files with something wrong left (scan) or an unproven file (fix)"""
    base = Base(files, rules, asked(files, tree, names) if 'like' in rules else ())
    wrong, rep, total, judged, unknown, seen = 0, [], collections.Counter(), collections.Counter(), collections.Counter(), 0
    for name in W.tree_files(tree, names):
        XD = files.dlc_xbox(W.CLONES.get(name, name).replace('/', '\\'))
        if XD is None: continue
        with open(os.path.join(tree, name), 'rb') as fh: raw = fh.read()
        PD = DW.read(raw, 'le')
        try: changes, n, left = plan(XD, PD, base, rules, name)
        except ValueError as e: print('%s: %s, not read' % (name, e)); continue
        seen += 1; judged.update(n); unknown.update(left)
        if not changes: continue
        st = collections.Counter(c[5] for c in changes); total.update(st)
        print('%s: %s' % (name, ', '.join('%s %d +%#x' % (c[5], c[4], c[1]) for c in changes)))
        rep.append(dict(file=name, words=dict(st), places=[(c[4], c[0], c[1], c[5]) for c in changes]))
        if out is None: wrong += 1; continue
        ND, planned = write(name, raw, PD, changes, out)
        again = plan(XD, ND, base, rules, name)[0]
        print('    written, read back: only the planned bytes differ %s, words left %d: %s' % (planned, len(again), 'ok' if planned and not again else 'FAILED'))
        wrong += not planned or bool(again)
    print('%d files read, words judged %s, no answer from the base game %s, wrong %s' % (seen, dict(judged), dict(unknown), dict(total)))
    if report:
        with open(report, 'w', encoding='utf-8') as fh: json.dump(rep, fh, indent=1)
    return wrong if seen else 1


# ---------------------------------------------------------------- proof and self-test
def proof_like(tables, values, most=150):
    """base words with the values of the places, each judged by the other tables: (judged, wrong). most: words per value, spread evenly"""
    like = Like(values); judged, bad = collections.Counter(), []
    for n, t, pc in tables: like.add(t, pc)
    for v, rows in like.rows.items():
        for near, fits, h, pc in rows[::len(rows) // most + 1]:
            want = like.want([(v, near)], 0, h)
            if want is None: continue
            judged[v] += 1
            if fits and pc != want: bad.append((v.hex(), pc.hex(), want.hex()))
    return judged, bad


def proof_objects(files):
    """(start values judged, wrong ones, how many have another number on the PC) of the base scripts, each pair once"""
    numbers, seen, judged, bad, moved = object_numbers(files, 'Xbox game'), set(), 0, 0, 0
    for n in W.base_names():
        try: rows = paired(files.base_xbox(n + '.drm'), files.base_pc(n + '.drm'), n)
        except ValueError: continue
        for k, x, p in rows:
            if x.type != 8 or (x.id, p.id) in seen: continue
            seen.add((x.id, p.id))
            for o, want in object_wants(x, p, numbers):
                if want is None: continue
                judged += 1; bad += p.data[o:o + 4] != want; moved += want != W.order(x.data[o:o + 4], 'u16')
    return judged, bad, moved


def proof(files):
    tables = list(W.base_tables(files, W.base_names()))
    bad, judged, values = collections.Counter(), collections.Counter(), set()
    for n in ('dlc1_uo_water_wheel', 'dlc2_uo_goo_upcolumn', 'doppelganger_casual', 'fx_waterwheel_fsfx'):
        D = files.dlc_xbox(n + '.drm')
        for s in D.sections if D else ():
            if s.type == 7 and s.id in LIKE: values |= {v for g, words in groups(W.Table(s.id, s.data, s.reloc)) for v, _ in words}
    n, b = proof_like(tables, values)
    judged['like'], bad['like'] = sum(n.values()), len(b)
    for q in b[:6]: print('      like: Xbox %s, PC %s, the rule says %s' % q)
    places = Places()
    for n, t, pc in tables: places.add(t, pc)
    for n, t, pc in tables:
        for number, way in PLACE.items():
            o = place(t, way)
            want = places.want(number, t.data[o:o + 4], hashlib.md5(t.data).digest()) if o is not None else None
            if want is None: continue
            judged['place'] += 1; bad['place'] += pc[o:o + 4] != want and bool(W.fitting(t.data[o:o + 4], pc[o:o + 4]))
    lara = lara_pairs(files)
    for n, t, pc in tables:                                               # other persons and enemies next to Lara's table
        if HEAD not in t.ptr or n in LARA: continue
        ways = [same_ways(t, q) for q in lara]
        for o in sorted(set().union(*ways)):
            want = player_want(t, o, ways) if any(t.data[o:o + 4]) else None
            if want is None: continue
            judged['player'] += 1; bad['player'] += pc[o:o + 4] != want and bool(W.fitting(t.data[o:o + 4], pc[o:o + 4]))
    types = Types()
    for name in W.base_names() + ['generalbank']:
        D = files.base_pc(name + '.drm')
        if D is not None: types.add(D)
    judged['types'], bad['types'] = len(types.names), sum(len(v) > 1 for v in types.names.values())
    judged['objects'], bad['objects'], moved = proof_objects(files)
    for rule in RULES:
        if rule != 'paths': print('%-9s %8d judged, %d against' % (rule, judged[rule], bad[rule]))
    print('objects: %d of them have another number on the PC than on the Xbox' % moved)
    print('proof: %s' % ('FAILED' if any(bad.values()) else 'nothing in the base game speaks against the rules'))
    return 1 if any(bad.values()) else 0


class Section:
    def __init__(self, type, id, data, reloc=b''): self.type, self.id, self.data, self.reloc = type, id, data, reloc


class Drm:
    def __init__(self, *s): self.sections = list(s)


def made_table(number, size, put, ptr=(), swap=(), endian='be'):
    """(Table, PC data): every word turned as a u32 but the offsets of swap {offset: byte order}"""
    d = bytearray(size)
    for o, v in put.items(): d[o:o + 4] = struct.pack('>I', v)
    for o, a in ptr: d[o:o + 4] = struct.pack('>I', a)
    pc = b''.join(W.order(bytes(d[o:o + 4]), dict(swap).get(o, 'u32')) for o in range(0, size, 4))
    return W.Table(number, bytes(d), R.write(R.Reloc(list(ptr)), endian)), pc


def made_script(number, words, types=()):
    """types: indexes of words that are the number of a script"""
    return Section(8, number, b''.join(struct.pack('<I', q) for q in words), R.write(R.Reloc(idref=[(8, 4 * i) for i in types]), 'le'))


def test_like(check):
    v = struct.pack('>I', 0x005a0000)
    def row(number, order, last=0):
        return made_table(number, 0x40, {0x10: 0x3f800000, 0x14: 7, 0x18: 0x005a0000, 0x1c: 9, 0x20: 0x41000000, 0x3c: last}, swap={0x18: order}.items())
    t, _ = row(1, 'u16')
    near = [(v, around(t, 0x18))]
    like = Like({v})
    for k in range(3): like.add(*row(k, 'u16', k + 1))
    check('like: three base words decide nothing', like.want(near, 0) is None)
    like.add(*row(3, 'u16', 4))
    check('like: four with equal neighbours in two tables decide', like.want(near, 0) == bytes.fromhex('5a000000'))
    check('like: a table is not its own evidence', like.want(near, 0, hashlib.md5(row(3, 'u16', 4)[0].data).digest()) is None)
    like.add(*row(4, 'raw', 5))
    check('like: one of them with another byte order, and nothing is decided', like.want(near, 0) is None)


def test_place(check):
    def model(number, value, order='u16'): return made_table(number, 0x140, {0x134: value}, [(0xc, 0x80), (0x10, 0x6c)], {0x134: order}.items())
    places = Places()
    for k in range(3): places.add(*model(k, k + 1))
    x4 = struct.pack('>I', 7)
    check('place: three base words decide nothing', places.want(26600, x4) is None)
    places.add(*model(3, 9))
    check('place: four behind the same pointers decide', places.want(26600, x4) == bytes.fromhex('00000700'))
    places.add(*model(4, 9, 'u32'))
    check('place: one with another byte order, and nothing is decided', places.want(26600, x4) is None)


def test_player(check):
    base, pc = made_table(1, 0x60, {0x44: 0xb, 0x48: 0x200}, [(0x8, 0x20), (0x24, 0x40)], {0x44: 'u16', 0x48: 'raw'}.items())
    reloc = R.write(R.Reloc([(0x8, 0x20), (0x24, 0x44)]), 'le')
    pair = Pair('lara', Section(7, 1, base.data, base.reloc), Section(7, 1, pc[:0x40] + bytes(4) + pc[0x40:], reloc))
    mine, _ = made_table(2, 0x80, {0x54: 0xb, 0x58: 0x300}, [(0x8, 0x20), (0x24, 0x50)])
    ways = [same_ways(mine, pair)]
    check('player: the word at the same way of pointers, the PC table may be longer', player_want(mine, 0x54, ways) == bytes.fromhex('00000b00'))
    check('player: another Xbox value there is no evidence', player_want(mine, 0x58, ways) is None)


def test_scripts(check):
    mine, twin = made_script(1, [1, 2, 3, 4, 0x12f0000, *range(5, 25)]), made_script(1, [1, 99, 2, 3, 4, 0x12f, *range(5, 25)])
    check('paths: the word at the same place of the PC copy', path_wants(mine, twin, (16,)) == {16: struct.pack('<I', 0x12f)})
    check('paths: without equal words around it nothing is taken', path_wants(mine, made_script(1, range(50, 80)), (16,)) == {})
    types = Types()
    for k in range(4): types.add(Drm(made_script(k, [k, TYPE_MARK, 460, 95], (3,))))
    XD, PD = Drm(Section(8, 7, b'')), Drm(made_script(7, [0, TYPE_MARK, 787, 95, 5, 787, 95], (3, 6)))
    base = Base(None, (), ()); base.types = types
    ch = plan(XD, PD, base, ('types',))[0]
    check('types: only the word behind the mark is set', [(c[1], c[3]) for c in ch] == [(8, struct.pack('<I', 460))])
    W.apply(PD, ch)
    check('types: after the fix nothing is left', not plan(XD, PD, base, ('types',))[0])
    types.add(Drm(made_script(9, [9, TYPE_MARK, 461, 95], (3,))))
    check('types: two names in the PC game decide nothing', types.want(95) is None)


def test_objects(check):
    def script(endian, thing, size=0x30):
        """a member at +0 with its type number at +8, its start value at +0x20: {pointer to the next word, {object, animation}}"""
        e = '>' if endian == 'be' else '<'
        d = bytearray(size); struct.pack_into(e + 'I', d, 8, ANIMATION); struct.pack_into(e + '2H', d, 0x24, thing, 6)
        return Section(8, 7, bytes(d), R.write(R.Reloc(internal=[(0x10, 0x20), (0x20, 0x24)], idref=[(8, 8)]), endian))
    pc, dlc = {1: 'crate', 2: 'yeti'}, {1: 'yeti', 2: 'crate', 3: 'thrall'}
    base = Base(None, (), ()); base.objects = OL.build_remap(pc, dlc)
    for thing, want, what in ((1, 2, 'an object of the PC game: the number with its name'), (3, 3, 'an object only the DLC has keeps its number')):
        XD, PD = Drm(script('be', thing)), Drm(script('le', 8))
        ch = plan(XD, PD, base, ('objects',))[0]
        check('objects: ' + what, [(c[1], c[3]) for c in ch] == [(0x24, struct.pack('<2H', want, 6))])
        W.apply(PD, ch)
        check('objects: after the fix nothing is left', not plan(XD, PD, base, ('objects',))[0])
    changes, judged, left = plan(Drm(script('be', 9)), Drm(script('le', 8)), base, ('objects',))
    check('objects: a number that is in no list is left', not changes and left['objects'] == 1)
    changes, judged, left = plan(Drm(script('be', 1)), Drm(script('le', 8, 0x34)), base, ('objects',))
    check('objects: a PC script of another length is left', not changes and left['objects'] == 1)


def selftest():
    ok = []
    def check(what, cond): ok.append(bool(cond)); print('%-4s %s' % ('ok' if cond else 'FAIL', what))
    for test in (test_like, test_place, test_player, test_scripts, test_objects): test(check)
    print('selftest: %d of %d ok' % (sum(ok), len(ok)))
    return 0 if all(ok) else 1


def main(a):
    import argparse
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('mode', choices=('proof', 'scan', 'fix', 'selftest')); p.add_argument('tree', nargs='?'); p.add_argument('out', nargs='?')
    p.add_argument('--dlc'); p.add_argument('--xbox-base'); p.add_argument('--pc'); p.add_argument('--names'); p.add_argument('--report')
    p.add_argument('--rules', default=','.join(RULES))
    a = p.parse_args(a)
    if a.mode == 'selftest': return selftest()
    files = Files(a.dlc, a.xbox_base, a.pc)
    if a.mode == 'proof': return proof(files)
    if not a.tree or (a.mode == 'fix' and not a.out): p.error('scan needs TREE, fix needs TREE and OUT')
    if a.mode == 'fix' and os.path.abspath(a.out) == os.path.abspath(a.tree): p.error('OUT must be another folder')
    rules = a.rules.split(',')
    if set(rules) - set(RULES): p.error('rules: ' + ', '.join(RULES))
    wrong = run(a.tree, a.out if a.mode == 'fix' else None, a.names.split(',') if a.names else None, files, rules, a.report)
    print('%s: %s' % (a.mode, 'ok' if not wrong else '%d file(s) %s' % (wrong, 'to fix' if a.mode == 'scan' else 'not proven')))
    return 1 if wrong else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
