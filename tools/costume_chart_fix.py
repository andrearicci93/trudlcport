"""The player's state chart in the converted costume packs (dlc_costume_a / h / k / l / m / p) against the base game's own chart.

Why: the chart (the table the object names at +0, 1 252 760 bytes) decides which move Lara makes next. No PC copy of it exists in this size, so the
generic converter guesses the byte order of every word, about 28 400 of them wrong. With a chart that is wrong the game stops when the outfit
is put on.

What the chart is: the chart of the Xbox base game (lara.drm, Xbox table 12647) word for word, built with names. Records have one more pointer
to a text ("default", "ground", "RunningJump"), where the base game holds 0. Behind it lies a list of memory blocks no pointer of the chart leads to.
The PC game has the same chart, too (table 850). So no byte order has to be guessed: the blocks are matched over the pointers, costume ->
Xbox base -> PC base, only blocks with the same content count, and each word gets the PC form the base game has at the same place.

Rules (what the PC base word is to the Xbox base word):
  place    another byte order of the same value -> the PC word
  index    number of a transition: the PC game has one transition more and counts the later ones up by one. The costume keeps the order of the
           Xbox, so the word keeps its value and only gets the byte order
  number   number of a data table -> the number the same table has in this file (a table the file does not hold: the PC base word)
  object   number of an object (list at +0x48) -> the PC number
  layout   the PC game changed the value itself: the 16-bit fields of state records and transitions (docs/ENGINE.md, section 12)
  name     the texts keep their bytes
A word without an answer stays as it is and is counted ("open"). The list of memory blocks is not judged and stays, too.

  python -I tools/costume_chart_fix.py proof [--xbox-base DIR] [--pc DIR]
        the rules on the ten Lara files of the base game, each with the pair of another file; exit 1 when a word is not the PC word
  python -I tools/costume_chart_fix.py scan TREE [--dlc DIR] [--xbox-base DIR] [--pc DIR] [--names a.drm,b.drm]
        nothing is written; exit 1 when a word is wrong
  python -I tools/costume_chart_fix.py fix TREE OUT [the same options]
        changed files go to OUT/<name>, each read back and scanned again; TREE is never written
  python -I tools/costume_chart_fix.py selftest        made-up tables, no game file
DIR: --dlc holds the packs (searched below it), --xbox-base layer1.000 / layer2.000, --pc bigfile.000 / patch.000; without an option the
folders of the settings file (tools/settings.py: xbox_dlc_dir, xbox_game_dir, game_dir). A chart that already has the PC form (another size than on the
Xbox: dlc_costume_b / c / e / f / j / o) is left alone.
"""
import bisect
import collections
import difflib
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_reloc as R
import drm_write as DW
import state_actlist_fix as SA
from xbox_pc_pairs import Files, paired

COSTUMES = tuple('dlc_costume_%s.drm' % c for c in 'ahklmp')
LARA = ('lara', 'lara_casual', 'lara_bikini', 'lara_jungle_a', 'lara_jungle_b', 'lara_jungle_heavy', 'lara_snow_heavy', 'lara_snow_light',
        'lara_wetsuit_cold', 'lara_wetsuit_warm')
SWAP32, SWAP16 = (3, 2, 1, 0), (1, 0, 3, 2)
ORDERS = (SWAP32, SWAP16, (0, 1, 2, 3), (0, 1, 3, 2), (1, 0, 2, 3))
OBJECTS = 0x48                         # start of the chart: pointer to the numbers of the objects that are loaded with it


def turn(x, order): return bytes(x[i] for i in order)


class Chart:
    """a table with its pointers; a block = from the target of a pointer to the next target"""
    def __init__(self, sid, data, reloc, endian):
        rel = R.parse(reloc, endian)
        self.id, self.data, self.reloc = sid, bytes(data), bytes(reloc)
        self.ptr, self.ids = dict(rel.internal), set(rel.id_offsets())
        starts = sorted({0} | {t for t in self.ptr.values() if t < len(data)})
        self.end = dict(zip(starts, starts[1:] + [len(data)]))
        self.slots = sorted(self.ptr)

    def pointers(self, a): return self.slots[bisect.bisect_left(self.slots, a):bisect.bisect_left(self.slots, self.end[a])]

    def kind(self, o): return 'pointer' if o in self.ptr else 'id' if o in self.ids else None

    def text(self, a):
        end = self.data.find(b'\0', a, a + 200)
        return end - a >= 2 and all(32 <= c < 127 for c in self.data[a:end])


# ---------------------------------------------------------------- matching
def walk(A, B, same, targets):
    """{block of A: block of B}: from the start over the pointers at the same places, as far as same(a, b) holds"""
    out, seen, todo = {}, {(0, 0)}, collections.deque([(0, 0)])
    while todo:
        a, b = todo.popleft()
        if a and not same(a, b): continue
        out.setdefault(a, b)
        for q in targets(a, b):
            if q not in seen and q[0] in A.end and q[1] in B.end: seen.add(q); todo.append(q)
    return out


def same_blocks(C, X):
    """blocks of the costume chart C -> blocks of the Xbox base chart X with the same words. C may have more pointers, to names"""
    def same(a, b):
        n = min(C.end[a] - a, X.end[b] - b)
        for i in range(0, n - 3, 4):
            s, t = a + i, b + i
            x, y = C.data[s:s + 4], X.data[t:t + 4]
            if C.kind(s) != X.kind(t):
                if s not in C.ptr or any(y) or not C.text(C.ptr[s]): return False
            elif C.kind(s) is None and x != y and (x, y) != (struct.pack('>I', C.id), struct.pack('>I', X.id)): return False
        if n % 4 and C.data[a + n - n % 4:a + n] != X.data[b + n - n % 4:b + n]: return False
        return not any(C.data[a + n:C.end[a]]) and not any(X.data[b + n:X.end[b]])
    return walk(C, X, same, lambda a, b: [(C.ptr[a + t - b], X.ptr[t]) for t in X.pointers(b) if a + t - b in C.ptr])


def pc_blocks(X, P):
    """blocks of the Xbox base chart -> blocks of the PC base chart, and {number of a transition on the Xbox: on the PC}"""
    moved = {}

    def look(T, a): return tuple('P' if T.kind(o) else bytes(sorted(T.data[o:o + 4])) for o in range(a, T.end[a] - 3, 4))

    def same(a, b):                                        # a null pointer or the end of a list on one side is allowed
        return not any(X.kind(a + i) != P.kind(b + i) and (any(X.data[a + i:a + i + 4]) if P.kind(b + i) else any(P.data[b + i:b + i + 4]))
                       for i in range(0, min(X.end[a] - a, P.end[b] - b) - 3, 4))

    def targets(a, b):
        u, v = X.pointers(a), P.pointers(b)
        if len(u) == len(v) or len(u) < 50 or 4 * len(u) + 16 < X.end[a] - a: return [(X.ptr[s], P.ptr[s - a + b]) for s in u if s - a + b in P.ptr]
        out = []                                           # the list of the transitions: one more on the PC
        for tag, i, j, k, l in difflib.SequenceMatcher(None, [look(X, X.ptr[s]) for s in u], [look(P, P.ptr[s]) for s in v], False).get_opcodes():
            if j - i == l - k: moved.update(zip(range(i, j), range(k, l)))
        out += [(X.ptr[u[i]], P.ptr[v[k]]) for i, k in moved.items()]
        moved[len(u)] = len(v)                             # the record of the list holds the number of transitions
        return out
    return walk(X, P, same, targets), moved


# ---------------------------------------------------------------- the wanted words
def renumbered(x, w, numbers, order):
    """does the PC word w, read in this order, hold the numbers of the Xbox word x as `numbers` renames them?"""
    form = 'I' if order == SWAP32 else '2H'
    a, b = struct.unpack('>' + form, x), struct.unpack('<' + form, w)
    return a != b and all(p == q or numbers.get(p) == q for p, q in zip(a, b))


class Base:
    """one Xbox / PC pair of the base game's chart. numbers: {table on the Xbox: table on the PC} in that file"""
    def __init__(self, X, P, numbers):
        self.X, self.P, self.numbers = X, P, numbers
        self.pc, self.moved = pc_blocks(X, P)
        a = X.ptr.get(OBJECTS); b = self.pc.get(a)
        n = 0 if b is None else min(X.end[a] - a, P.end[b] - b) // 2
        self.objects = {} if not n else dict(zip(struct.unpack_from('>%dH' % n, X.data, a), struct.unpack_from('<%dH' % n, P.data, b)))

    def word(self, y, x, w, numbers):
        """(PC word, rule) for the costume word y, or None; x, w: Xbox and PC word of the base game at the same place"""
        if y != x:                                         # the number of the chart itself (same_blocks); else a word of the start block
            return (numbers[y], 'number') if x == struct.pack('>I', self.X.id) and y in numbers else None
        if any(turn(x, q) == w for q in ORDERS): return w, 'place'
        keep = {turn(x, q) for q in (SWAP32, SWAP16) if renumbered(x, w, self.moved, q)}
        if len(keep) == 1: return keep.pop(), 'index'
        if self.numbers.get(x) == w: return numbers.get(x, w), 'number'
        if renumbered(x, w, self.objects, SWAP16): return w, 'object'
        return None


def fields(C):
    """(words of two 16-bit fields: head, lists and activities (number, type) of the state records, head of the transitions; values of the
    activities that name a data table: type 3 and 5, tools/chart_idvalue_fix.py)"""
    out, tables = set(), set()
    for r, _, head, p14, p18, p1c, p20 in SA.records(C, 'be'):
        out.update(range(r, r + 20, 4), range(p14, p14 + 8 * head[5], 8))
        tables.update(o + 4 for o in range(p14, p14 + 8 * head[5], 8) if struct.unpack_from('>H', C.data, o + 2)[0] in (3, 5))
        for p, n in ((p18, head[6]), (p1c, head[7]), (p20, head[8])): out.update(range(p, p + 2 * n, 4))
    for a, e in C.end.items():
        if e - a == 20 and a + 8 in C.ptr and a + 12 in C.ptr and C.data[a + 6:a + 8] == b'\0\0': out.update((a, a + 4))
    return out, tables


def wanted(C, base, numbers):
    """({offset: (PC bytes, rule)}, offsets without an answer, matched blocks) of the Xbox chart C. numbers: {table on the Xbox: on the PC},
    4 bytes each, of the file C is from"""
    X, P = base.X, base.P
    blocks, out, left, names = same_blocks(C, X), {}, [], set()
    short, tables = fields(C)
    for a, b in blocks.items():
        if b not in base.pc: continue
        p, n = base.pc[b], min(C.end[a] - a, X.end[b] - b)
        if a % 4: half = range(0, n - 1, 2)
        else: half = range(n - n % 4, n - 1, 2)
        for i in half:
            x, w = X.data[b + i:b + i + 2], P.data[p + i:p + i + 2]
            num = base.objects.get(struct.unpack('>H', x)[0]) if a == C.ptr.get(OBJECTS) else None
            if x == w[::-1]: out[a + i] = w, 'place'
            elif num is not None and w == struct.pack('<H', num): out[a + i] = w, 'object'
            else: left.append(a + i)
        for i in range(0, n - 3, 4) if a % 4 == 0 else ():
            s, y = a + i, C.data[a + i:a + i + 4]
            if s in C.ptr and b + i not in X.ptr: names.add(C.ptr[s])
            if C.kind(s): continue
            x, w = X.data[b + i:b + i + 4], P.data[p + i:p + i + 4]
            hit = base.word(y, x, w, numbers) if p + i + 4 <= P.end[p] else None
            if hit is None and s in tables and x == y: hit = w, 'number'                    # a table this file does not hold
            if hit is None and turn(y, SWAP32) == turn(y, SWAP16): hit = turn(y, SWAP32), 'layout'      # 0
            if hit is None and s in short: hit = turn(y, SWAP16), 'layout'
            if hit: out[s] = hit
            else: left.append(s)
    for a in names:
        e = C.end[a]
        out.update({s: (C.data[s:min(s + 4, e)], 'name') for s in range(a, e, 4)})
    return out, left, blocks


# ---------------------------------------------------------------- files
def chart_of(XD, PD, name):
    """(index in PD, Xbox section, PC section) of the player's chart = the table the object section names at +0; {number: number} of the tables"""
    rows = paired(XD, PD, name)
    head = next((s for s in XD.sections if s.type == 11), None)
    sid = struct.unpack_from('>I', head.data, 0)[0] if head else None
    numbers = {struct.pack('>I', x.id): struct.pack('<I', p.id) for k, x, p in rows if x.type == 7}
    return next(((k, x, p) for k, x, p in rows if x.type == 7 and x.id == sid), None), numbers


def base_pair(files, name):
    XD, PD = files.base_xbox(name + '.drm'), files.base_pc(name + '.drm')
    if XD is None or PD is None: raise SystemExit('%s.drm: not in the base files given' % name)
    (_, x, p), numbers = chart_of(XD, PD, name)
    return Base(Chart(x.id, x.data, x.reloc, 'be'), Chart(p.id, p.data, p.reloc, 'le'), numbers)


def plan(name, XD, PD, base):
    """(index of the chart in PD, [(offset, old, new, rule)], words judged by rule, open words, note) or None: nothing to judge"""
    row, numbers = chart_of(XD, PD, name)
    if row is None: return None
    k, x, p = row
    if len(x.data) != len(p.data): return None
    C = Chart(x.id, x.data, x.reloc, 'be')
    want, left, blocks = wanted(C, base, numbers)
    changes = [(o, p.data[o:o + len(v)], v, rule) for o, (v, rule) in sorted(want.items()) if p.data[o:o + len(v)] != v]
    return k, changes, collections.Counter(r for _, r in want.values()), left, '%d of %d blocks of the base chart' % (len(set(blocks.values())), len(base.X.end))


def run(tree, out, names, files):
    """scan (out None) or fix; returns the number of files with something wrong left (scan) or of unproven files (fix)"""
    names = [n for n in names if os.path.isfile(os.path.join(tree, n))]
    if not names: raise SystemExit('%s: none of the files is there, nothing was checked' % tree)
    base, bad = base_pair(files, 'lara'), 0
    for name in names:
        with open(os.path.join(tree, name), 'rb') as fh: raw = fh.read()
        XD, PD = files.dlc_xbox(name), DW.read(raw, 'le')
        if XD is None: print('%s: no Xbox file in the packs' % name); bad += 1; continue
        got = plan(name, XD, PD, base)
        if got is None: print('%s: the chart has the form of the PC game, nothing to do' % name); continue
        k, changes, judged, left, note = got
        print('%s: table %d, %d words wrong %s; judged %d %s, open %d, %s' % (name, PD.sections[k].id, len(changes), dict(collections.Counter(c[3] for c in changes)),
                                                                             sum(judged.values()), dict(judged), len(left), note))
        if out is None: bad += bool(changes); continue
        if not changes: continue
        before = [(s.type, s.id, s.data, s.reloc) for s in PD.sections]
        data = bytearray(PD.sections[k].data)
        for o, old, new, rule in changes: data[o:o + len(new)] = new
        PD.sections[k].data = bytes(data)
        new = PD.write('le')
        dst = os.path.join(out, name); os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
        with open(dst, 'wb') as fh: fh.write(DW.cdrm_encode(new, 'le') if raw[:4] == b'CDRM' else new)
        with open(dst, 'rb') as fh: ND = DW.read(fh.read(), 'le')
        same = len(ND.sections) == len(before) and all((s.type, s.id, s.data, s.reloc) == b for i, (s, b) in enumerate(zip(ND.sections, before)) if i != k)
        again = plan(name, XD, ND, base)[1]
        print('    written, read back: other sections %s, words left %d: %s' % ('equal' if same else 'CHANGED', len(again), 'ok' if same and not again else 'FAILED'))
        bad += not same or bool(again)
    return bad


# ---------------------------------------------------------------- proof and self-test
def proof(files):
    """the rules on the Xbox chart of every base file, with the pair of another file, against its own PC chart"""
    pairs = {n: base_pair(files, n) for n in LARA}
    bad, total = 0, collections.Counter()
    for n in LARA:
        own, other = pairs[n], pairs['lara_casual' if n == 'lara' else 'lara']
        want, left, _ = wanted(own.X, other, own.numbers)
        back = sorted(own.pc)
        st = collections.Counter(open=len(left), WRONG=0)
        for o, (v, rule) in want.items():
            a = back[bisect.bisect_right(back, o) - 1]
            at = own.pc[a] + o - a
            w = own.P.data[at:at + len(v)]
            if rule == 'index': ok = any(renumbered(own.X.data[o:o + 4], w, own.moved, q) and turn(own.X.data[o:o + 4], q) == v for q in (SWAP32, SWAP16))
            elif rule == 'layout' and w != v: st['changed on the PC'] += 1; continue
            else: ok = w == v
            st[rule] += 1; st['WRONG'] += not ok
        print(n, dict(st)); total.update(st); bad += st['WRONG']
    print('proof: %s -> %s' % (dict(total), 'FAILED' if bad else 'every judged word is the PC word'))
    return 1 if bad else 0


def selftest():
    ok = []

    def check(what, cond): ok.append(bool(cond)); print('%-4s %s' % ('ok' if cond else 'FAIL', what))

    def chart(sid, words, ptr, e):
        """words: numbers (4 bytes) or bytes"""
        data = b''.join(w if isinstance(w, bytes) else struct.pack(e + 'I', w) for w in words)
        return Chart(sid, data, R.write(R.Reloc(list(ptr), [], [], [], []), 'be' if e == '>' else 'le'), 'be' if e == '>' else 'le')
    n = 60                                                                   # start, list of n transitions, the transitions, a list of numbers

    def words(e, more, name, sid, objects):
        h = lambda *v: struct.pack(e + '%dH' % len(v), *v)
        count = n + bool(more)
        head = [7, count, 0, sid, 0, 0, 12 if e == '>' else 13]
        lst, tr = 0x60, 0x60 + 4 * count
        low = tr + 20 * count
        ptr = [(8, lst), (0x10, low), (0x14, low + 8), (OBJECTS, low + 24)] + [(lst + 4 * i, tr + 20 * i) for i in range(count)]
        body = [w for i in range(count) for w in (h(i if not more or i < 30 else 5000 if i == 30 else i - 1, 0), h(1, 0), 0, 0, 0)]
        ptr += [(tr + 20 * i + f, low) for i in range(count) for f in (8, 12)]
        up = bool(more)
        tail = [h(10, 40 + up), bytes((1, 2)) + h(9), 3, 77 if e == '>' else 66, 0, 40 + up, h(*objects), 0]
        if name: ptr.append((tr + 16, low + 32)); tail += [b'to_ground\0\0\0']
        out = head + [0] * (0x60 // 4 - 7) + [0] * count + body + tail
        return out, ptr, low
    xw, xp, _ = words('>', 0, 0, 100, (5, 6)); pw, pp, _ = words('<', 1, 0, 9, (3, 4)); cw, cp, low = words('>', 0, 1, 200, (5, 6))
    X, P, C = chart(100, xw, xp, '>'), chart(9, pw, pp, '<'), chart(200, cw, cp, '>')
    num = lambda *p: {struct.pack('>I', a): struct.pack('<I', b) for a, b in p}
    base = Base(X, P, num((100, 9), (77, 66)))
    check('a transition more on the PC: the later ones are found one place on', base.moved.get(29) == 29 and base.moved.get(30) == 31 and base.moved.get(n) == n + 1)
    want, left, blocks = wanted(C, base, num((200, 201), (77, 88)))
    get = lambda o: want.get(o)
    check('every block of the base chart is found in the chart with names', len(set(blocks.values())) == len(X.end))
    check('two 16-bit numbers; the number of a transition keeps its value', get(low) == (struct.pack('<2H', 10, 40), 'index'))
    check('two bytes and a 16-bit number', get(low + 4) == (bytes((1, 2)) + struct.pack('<H', 9), 'place'))
    check('a 32-bit number', get(low + 8) == (struct.pack('<I', 3), 'place') and get(low + 20) == (struct.pack('<I', 40), 'index'))
    check('the number of a table is the one of this file', get(low + 12) == (struct.pack('<I', 88), 'number') and get(12) == (struct.pack('<I', 201), 'number'))
    check('the numbers of the objects are the ones of the PC', get(low + 24) == (struct.pack('<2H', 3, 4), 'object'))
    check('a text keeps its bytes', get(low + 32) == (b'to_g', 'name'))
    check('the count of the transitions keeps its value', get(4) == (struct.pack('<I', n), 'index'))
    check('a value the PC game changed is left open', left == [24] and get(24) is None)
    check('pointers are no wanted words', 8 not in want and 0x60 not in want)
    other = bytearray(C.data); other[low + 3] = 41
    check('a block with another word is not judged', low not in wanted(Chart(200, other, C.reloc, 'be'), base, {})[0])
    try: stopped = run(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'no_such_folder'), None, COSTUMES, None) and False
    except SystemExit: stopped = True
    check('a folder without a costume is no "ok"', stopped)
    print('selftest: %d of %d ok' % (sum(ok), len(ok)))
    return 0 if all(ok) else 1


def main(a):
    import argparse
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('mode', choices=('proof', 'scan', 'fix', 'selftest')); p.add_argument('tree', nargs='?'); p.add_argument('out', nargs='?')
    p.add_argument('--dlc'); p.add_argument('--xbox-base'); p.add_argument('--pc'); p.add_argument('--names')
    a = p.parse_args(a)
    if a.mode == 'selftest': return selftest()
    files = Files(a.dlc, a.xbox_base, a.pc)
    if a.mode == 'proof': return proof(files)
    if not a.tree or (a.mode == 'fix' and not a.out): p.error('scan needs TREE, fix needs TREE and OUT')
    if a.mode == 'fix' and os.path.abspath(a.out) == os.path.abspath(a.tree): p.error('OUT must be another folder')
    left = run(a.tree, a.out if a.mode == 'fix' else None, a.names.split(',') if a.names else COSTUMES, files)
    print('%s: %s' % (a.mode, 'ok' if not left else '%d file(s) %s' % (left, 'to fix' if a.mode == 'scan' else 'not proven')))
    return 1 if left else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
