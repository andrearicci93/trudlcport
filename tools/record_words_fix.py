"""Words of known records in the data tables (DTPs, section type 7) of converted DLC files that still have the wrong byte order.

Why: a table without a twin in the base game goes through the generic converter, which guesses the byte order of each word. The fix tools
settle whole record families, but each of them finds its records by one way only (the table an object names, a list that starts with 0, a
record a slot points at). Records of the same kind reached another way were never looked at.

Evidence, no byte order is written down here: the base game ships every record kind for the Xbox and for the PC. A field is named by its
record kind and its place in the record (below). The byte orders that fit EVERY base word of a field are allowed; a DLC word is changed only
when they give one PC word for it, at least MIN_WORDS base words in MIN_TABLES tables say so, and the word the file holds today is the same
four bytes in another order. Anything else stays and is counted. `proof` checks every base table against the others.

Record kinds (addresses: the 2008 Steam build of tru.exe, docs/ENGINE.md):
  tune      records an enemy's tunes name (13.1): (tune field, place). The spawn record of the two DLC 2 yetis (tune +0x11c) held the
            number of the entrance animation, 95, as 24320
  melee     melee attack records (13.5): also the ones that follow a record in the same block and that no slot or link names
  particle  particle records of 0x17c bytes behind {.., u16 count +0x0c, pointer +0x10} at the start of a table (reader 0x543f70): also in
            tables a room names, not only in the ones an object names
  events    event lists (5.2) {u16 h, s16 frame, u8 type, ..}: also lists whose first word is a section number instead of 0
  flat      two kinds of tables without any relocation, known by their size (FLAT): camera shakes (seven curves of 128 single bytes, each with
            three floats) and tables of 256 single bytes
  unit      record lists of a level unit's table (UNIT_LISTS: pointers from its root, record length)
  intro     blocks the intros of a unit (root +0x10) point at, by the kind in their first word, and the lists of 0x18-byte records they name
  steps     steps of 0x38 bytes with 0x0000ffff at +0x28 and 100 at +0x2c in the tables of moving objects
  ranges    conditions {2, from, to, 1, 0, 0, 0, 0} of moving objects
  stream    the first of the two u16 streams of a model (root block of 0x6c bytes, pointer +0x24)
  nodes     data of the nodes of a sound tree (18.3): by node type; from the root at +0, an event list or the nodes with the table's number
  limits    the floats +-3.16e10 the game uses for "no limit"
  names     the first word of two kinds of small entries, only in the tables of PLACES
  waves     sound leaves inside other tables: node {2, pointer, number of its own table, 0} -> {number of a Wave section, u8 u8 u16, 0, 0}:
            the number of the same Wave section in this file (the other tools walk only tables that are one sound tree)
  ramp      not a record kind: 256 single bytes in table 25114 (RAMPS). The converter filled 240 of them with the curve of another table
            (PC 836); the file's own Xbox bytes are an even curve

  python -I tools/record_words_fix.py proof [--xbox-base DIR] [--pc DIR]
        every base table against the others; exit 1 when one judged word is not the PC word
  python -I tools/record_words_fix.py scan TREE [--dlc DIR] [--xbox-base DIR] [--pc DIR] [--names a.drm,b.drm] [--rules tune,melee] [--report R.json]
        nothing is written; exit 1 when a word is wrong
  python -I tools/record_words_fix.py fix TREE OUT [the same options]
        changed files go to OUT/<name>, each read back and scanned again (0 words left); TREE is never written
  python -I tools/record_words_fix.py selftest      made-up tables, no game file
DIR: --dlc holds the packs (searched below it), --xbox-base layer1.000 / layer2.000, --pc bigfile.000 / patch.000; without an option the
folders of the settings file (tools/settings.py: xbox_dlc_dir, xbox_game_dir, game_dir). About three minutes, one process.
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
import object_event_lists_fix as OEL
import soundplex_wave_id_fix as SW
from xbox_pc_pairs import Files, paired

ORDERS = {'u32': (3, 2, 1, 0), 'u16': (1, 0, 3, 2), 'raw': (0, 1, 2, 3), 'u8u8u16': (0, 1, 3, 2), 'u16u8u8': (1, 0, 2, 3)}
MIN_WORDS, MIN_TABLES = 4, 2             # base words of a field that tell the orders apart, and in how many different tables
MAGIC, SMALL = 0xdaf00018, 0x100
MELEE_SLOTS, MELEE_LINKS, MELEE_SIZE = range(0x80, 0xb0, 4), (0x1c0, 0x1c4, 0x1c8), 0x21c
PARTICLE = 0x17c
UNIT_ROOT = range(0x210, 0x231)          # size of the root block of a unit's table
UNIT_LISTS = (((0x6c,), 0x60), ((0x1a4,), 0x100), ((0x1e4,), 0x70), ((0x11c, 0x50), 0x60), ((0x124, 0x64), 0x50))      # pointers from the root, record length
INTRO_KINDS, INTRO_LIST = 0x1000, 0x18
STEP, RANGE = 0x38, 0x20
FLAT = (0x3e0, 0x31c0)                  # sizes of rule flat
NO_LIMIT = (0x50eb7ad4, 0xd0eb7ad4)     # +-3.16e10, the floats that stand for "no limit"
RULES = ('tune', 'melee', 'particle', 'events', 'flat', 'unit', 'intro', 'steps', 'ranges', 'limits', 'stream', 'nodes', 'names', 'waves', 'ramp')
OWN = ('waves', 'ramp')                    # rules with their own evidence, not the base game's byte orders
RAMPS = {25114: (0x100, 0x200)}            # table -> place of the single bytes
BROAD = ('stream', 'nodes')                # kinds nearly every base file holds: no reason to take a file as evidence
# rule names: the tables whose words it may set, everywhere else it only counts as evidence
PLACES = {24859: 0x388, 9114: 0x3b0}
CLONES = {'dlc_doppel_costume_a.drm': 'doppelganger_casual.drm'}          # a file the port made from another one: its Xbox original


def u32(d, o): return struct.unpack_from('>I', d, o)[0]


def u16(d, o): return struct.unpack_from('>H', d, o)[0]


def order(word, name): return bytes(word[k] for k in ORDERS[name])


def fitting(x4, p4): return frozenset(n for n in ORDERS if order(x4, n) == p4)


class Table:
    """an Xbox data table: its bytes, pointers and blocks (from one pointer target to the next)"""
    def __init__(self, number, data, reloc):
        rel = R.parse(reloc, 'be')
        self.number, self.data, self.reloc, self.ptr, self.ids = number, data, reloc, dict(rel.internal), rel.id_offsets()
        self.skip = set(rel.pointer_offsets()) | set(self.ids)
        self.starts = sorted({0} | {t for t in self.ptr.values() if t < len(data)})
        self.bare = not self.skip

    def end(self, a):
        """end of the block that holds a"""
        k = bisect.bisect_right(self.starts, a)
        return self.starts[k] if k < len(self.starts) else len(self.data)


# ---------------------------------------------------------------- record kinds: each yields (offset of a word, name of its field)
def words(start, end, name, step=0):
    for o in range(start, end - 3, 4): yield o, name + (((o - start) % step if step else o - start),)


def enemy(t):
    """offset of the enemy data of a table, or None"""
    r = t.ptr.get(0xc8)
    return r if r is not None and r + 0x24 <= len(t.data) and u32(t.data, r) == MAGIC else None


def tunes(t, r):
    arr = t.ptr.get(r + 0x1c)
    return sorted({t.ptr[arr + 4 * k] for k in range(t.data[r + 0x18]) if arr + 4 * k in t.ptr}) if arr is not None else []


def kind_tune(t):
    r = enemy(t)
    for tune in tunes(t, r) if r is not None else ():
        for f in range(0x20, 0x15c, 4):
            if f in MELEE_SLOTS or tune + f not in t.ptr: continue
            a = t.ptr[tune + f]
            yield from words(a, min(t.end(a), a + 0x160), ('tune', f))


def melee_size(d, a):
    """length of the melee record at a, 0 when the block cannot hold one"""
    if a + MELEE_SIZE > len(d): return 0
    n = u32(d, a + 0x218)
    return (MELEE_SIZE + 2 * n + 3) & ~3 if n < 64 else 0


def melee_records(t):
    """the records that slots and links name, the ones that follow them in the same block, and chains only a record of the same block names; a
    record that is found without a pointer from a tune must hold a play-anim request {1, number} at +0x78"""
    r = enemy(t)
    if r is None: return []
    def looks(a, end): return a + MELEE_SIZE <= end and u16(t.data, a + 0x78) == 1
    todo = [t.ptr[q + f] for q in tunes(t, r) for f in MELEE_SLOTS if q + f in t.ptr]
    todo += [a for s, a in t.ptr.items() if a < s < t.end(a) and looks(s - MELEE_LINKS[2], t.end(a)) and looks(a, t.end(a))]
    seen = set()
    while todo:
        a = todo.pop()
        size = melee_size(t.data, a)
        if a in seen or not size: continue
        seen.add(a)
        todo += [t.ptr[a + f] for f in MELEE_LINKS if a + f in t.ptr]
        if looks(a + size, t.end(a)): todo.append(a + size)
    return sorted(seen)


def kind_melee(t):
    for a in melee_records(t):
        yield from words(a, a + MELEE_SIZE, ('melee',))
        for o in range(a + MELEE_SIZE, a + melee_size(t.data, a) - 3, 4): yield o, ('melee', 'list')


def kind_particle(t):
    if len(t.data) < 0x14 or 0x10 not in t.ptr or u16(t.data, 4): return
    a, n = t.ptr[0x10], u16(t.data, 0xc)
    if not n or a + n * PARTICLE > len(t.data): return
    yield from words(a, a + n * PARTICLE, ('particle',), PARTICLE)


def event_walk(t):
    """([(record, h, size)], terminator) of the event list at +4, or None; the word before it is 0 or a section number"""
    if len(t.data) < 8 or (0 not in t.ids and u32(t.data, 0)): return None
    return OEL.af_walk(b'\0\0\0\0' + t.data[4:], 'be')


def kind_events(t):
    w = event_walk(t)
    if w is None: return
    for a, h, size in w[0]:
        for k in range(size // 4):
            key = OEL.key(t.data, 'be', a, h, k)
            if key == (2, 1, 2, 0):                                          # {u16 event type, 2 bytes whose form depends on it}
                yield a + 4 * k, ('events',) + key + (u16(t.data, a + 8),)
                if u16(t.data, a + 0xa): continue
                key += ('second half 0',)
            yield a + 4 * k, ('events',) + key


def kind_flat(t):
    if t.bare and len(t.data) in FLAT: yield from words(0, len(t.data), ('flat', len(t.data)))


def is_unit(t): return t.end(0) in UNIT_ROOT and 0x10 in t.ptr


def curve_records(t, a):
    """root +0x1a4: are these the records with two curves of 128 single bytes? Behind each curve stands a small number (a few units have
    another list there)"""
    return all(u32(t.data, q + 0x64) < 0x10 and u32(t.data, q + 0xb0) < 0x10 for q in range(a, t.end(a), 0x100))


def kind_unit(t):
    if not is_unit(t): return
    for slots, step in UNIT_LISTS:
        a = 0
        for s in slots: a = t.ptr.get(a + s) if a is not None else None
        if a is None or (t.end(a) - a) % step or slots == (0x1a4,) and not curve_records(t, a): continue
        yield from words(a, t.end(a), ('unit',) + slots, step)


def kind_intro(t):
    """blocks the intros point at, and the lists {count, pointer} in them"""
    if not is_unit(t): return
    a, seen = t.ptr[0x10], set()
    for s in range(a, t.end(a) - 3, 4):
        b = t.ptr.get(s)
        if b is None or b in seen or b in t.skip or b + 0x18 > t.end(b) or u32(t.data, b) >= INTRO_KINDS: continue
        seen.add(b)
        end = min(t.end(b), b + 0x30)
        yield from words(b, end, ('intro', u32(t.data, b)))
        for q in range(b + 4, end - 3, 4):
            c, n = t.ptr.get(q), 0 if q - 4 in t.skip else u32(t.data, q - 4)
            if c is None or c in seen or not n or c + n * INTRO_LIST > t.end(c): continue
            seen.add(c)
            for e in range(c, c + n * INTRO_LIST, INTRO_LIST):
                if e not in t.skip and u32(t.data, e) < SMALL: yield from words(e, e + INTRO_LIST, ('intro list', u32(t.data, e)))


def kind_steps(t):
    if is_unit(t): return
    for a in t.starts:
        n = (t.end(a) - a) // STEP
        at = [a + k * STEP for k in range(n)]
        if n and all(u32(t.data, q + 0x28) == 0xffff and u32(t.data, q + 0x2c) == 100 for q in at):
            yield from words(a, a + n * STEP, ('steps',), STEP)


def kind_ranges(t):
    """{u8 2, 0, 0, 0} {f32 from} {f32 to} {u8 1, 0, 0, 0} and four zeros, one after the other from the start of a block"""
    for a in t.starts:
        for q in range(a, t.end(a) - RANGE + 1, RANGE):
            if t.data[q:q + 4] != b'\2\0\0\0' or t.data[q + 0xc:q + RANGE] != b'\1' + bytes(RANGE - 0xd): break
            yield from words(q, q + RANGE, ('ranges',))


def kind_stream(t):
    a = t.ptr.get(0x24) if t.end(0) == 0x6c else None
    for o in range(a, t.end(a) - 3, 4) if a is not None else (): yield o, ('stream',)


def kind_limits(t):
    """the two floats of NO_LIMIT, wherever they stand"""
    for v in NO_LIMIT:
        b = struct.pack('>I', v)
        o = t.data.find(b)
        while o >= 0:
            if o % 4 == 0: yield o, ('limits',)
            o = t.data.find(b, o + 1)


def own_nodes(t):
    """{offset of a node {type, pointer, number of this table, 0}: (type, its data)}"""
    own = struct.pack('>I', t.number) + bytes(4)
    return {s - 4: (u32(t.data, s - 4), a) for s, a in t.ptr.items() if s >= 4 and s - 4 not in t.skip and t.data[s + 4:s + 12] == own
            and 1 <= u32(t.data, s - 4) <= 13 and a < len(t.data)}


def kind_nodes(t):
    nd, ptr, slots = SW.plex_nodes(t.data, t.reloc, 'be')
    todo = [0] if 0 in nd and 0 not in slots and 1 <= nd[0][0] <= 13 else list(own_nodes(t)) or SW.event_roots(t.data, 'be', nd, ptr)
    seen = set()
    while todo:
        n = todo.pop()
        if n in seen or n not in nd: continue
        seen.add(n); todo += SW._children(t.data, '>', ptr, nd, n)
        kind, a = nd[n]
        if kind not in (1, 2) and a < len(t.data): yield from words(a, min(t.end(a), a + 0x40), ('nodes', kind))


def kind_names(t):
    """first word of a block: {number, 0xffff}, .., 0, 0, pointer, count; or {1, 0} followed by a pointer and two zeros"""
    for a in t.starts:
        if a + 0x18 > len(t.data) or a in t.skip: continue
        v = u32(t.data, a)
        if v & 0xffff == 0xffff and not any(t.data[a + 8:a + 0x10]) and a + 0x10 in t.ptr: yield a, ('names', 'number')
        elif v == 0x10000 and a + 4 in t.ptr and not any(t.data[a + 8:a + 0x10]): yield a, ('names', 'first')


KINDS = {n: globals()['kind_' + n] for n in RULES if n not in OWN}


def leaves(t):
    """offsets of the sound leaves inside a table: the data of its nodes of type 2"""
    return sorted({a for kind, a in own_nodes(t).values() if kind == 2 and a + 8 <= len(t.data) and a not in t.skip})


# ---------------------------------------------------------------- what the base game says
class Evidence:
    """per field: the words that tell the orders apart, the tables they come from (by the hash of the Xbox data), and for each byte order
    the number of tables with a word it does not fit"""
    def __init__(self): self.fields = {}

    def add(self, table, pc, rules=KINDS):
        h = hashlib.md5(table.data).digest()
        for rule in rules:
            for o, name in KINDS[rule](table):
                if o in table.skip: continue
                fits = fitting(table.data[o:o + 4], pc[o:o + 4])
                if len(fits) == len(ORDERS): continue
                count, tables, against = self.fields.setdefault(name, ([0], {}, collections.Counter()))
                count[0] += 1
                row = tables.setdefault(h, [0, set()])
                row[0] += 1
                new = set(ORDERS) - fits - row[1]
                row[1] |= new; against.update(new)

    def want(self, name, x4, without=None):
        """the one PC word the base game gives this Xbox word in this field, or None; without: a table whose words do not count"""
        if name not in self.fields: return None
        count, tables, against = self.fields[name]
        n, not_mine = tables.get(without, (0, ()))
        if count[0] - n < MIN_WORDS or len(tables) - (without in tables) < MIN_TABLES: return None
        got = {order(x4, q) for q in ORDERS if against[q] == (q in not_mine)}
        return got.pop() if len(got) == 1 else None


def base_names():
    """the base files used as evidence: docs/data/record_words_base.txt (written by tools/record_words_names.py)"""
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'data', 'record_words_base.txt'), encoding='utf-8') as fh:
        return sorted({q.strip() for q in fh if q.strip() and not q.startswith('#')})


def base_tables(files, names):
    """(file, Table, PC data) of every data table with the same size on both sides, each content once"""
    seen = set()
    for n in names:
        XD, PD = files.base_xbox(n + '.drm'), files.base_pc(n + '.drm')
        if XD is None or PD is None: raise SystemExit('%s.drm: not in the base files given' % n)
        try: rows = paired(XD, PD, n)
        except ValueError: continue
        for k, x, p in rows:
            h = hashlib.md5(x.data + p.data).digest()
            if x.type != 7 or len(x.data) != len(p.data) or h in seen: continue
            seen.add(h)
            yield n, Table(x.id, x.data, x.reloc), p.data


def wave_numbers(rows): return {x.id: p.id for k, x, p in rows if x.type == 6}


# ---------------------------------------------------------------- one file
def plan(XD, PD, evidence, rules, name=''):
    """(changes [(section, offset, old, new, table, rule)], words judged per rule, words left because they are no byte order of the Xbox word)"""
    rows = paired(XD, PD, name)
    waves, todo, judged, other = wave_numbers(rows), {}, collections.Counter(), collections.Counter()
    for k, x, p in rows:
        if x.type != 7 or len(x.data) != len(p.data): continue
        t = Table(x.id, x.data, x.reloc)
        for rule in rules:
            if rule in OWN: continue
            for o, field in KINDS[rule](t):
                if o in t.skip or rule == 'names' and PLACES.get(x.id) != o: continue
                want = evidence.want(field, t.data[o:o + 4])
                if want is None: continue
                judged[rule] += 1
                old = p.data[o:o + 4]
                if old == want: continue
                if not fitting(t.data[o:o + 4], old): other[rule] += 1; continue
                todo[k, o] = old, want, p.id, rule
        for a in leaves(t) if 'waves' in rules else ():
            if u32(t.data, a) not in waves: continue
            judged['waves'] += 1
            b = t.data[a + 4:a + 8]
            for o, want in ((a, struct.pack('<I', waves[u32(t.data, a)])), (a + 4, order(b, 'u8u8u16'))):
                if p.data[o:o + 4] != want: todo[k, o] = p.data[o:o + 4], want, p.id, 'waves'
        for o in range(*RAMPS.get(x.id, (0, 0)), 4) if 'ramp' in rules else ():
            judged['ramp'] += 1
            if p.data[o:o + 4] != x.data[o:o + 4]: todo[k, o] = p.data[o:o + 4], x.data[o:o + 4], p.id, 'ramp'
    return [(k, o) + v for (k, o), v in sorted(todo.items())], judged, other


def apply(PD, changes):
    data = {k: bytearray(PD.sections[k].data) for k in {c[0] for c in changes}}
    for k, o, old, new, number, rule in changes: data[k][o:o + 4] = new
    for k, b in data.items(): PD.sections[k].data = bytes(b)


def tree_files(tree, names):
    if names: return [n for n in names if os.path.isfile(os.path.join(tree, n))]
    return sorted(os.path.relpath(os.path.join(d, f), tree).replace(os.sep, '/') for d, _, fs in os.walk(tree) for f in fs if f.lower().endswith('.drm'))


def run(tree, out, names, files, rules, report=None):
    """scan (out None) or fix; returns the number of files with something wrong left (scan) or an unproven file (fix)"""
    evidence = Evidence()
    for n, t, pc in base_tables(files, base_names()): evidence.add(t, pc)
    left, rep, total, judged, seen = 0, [], collections.Counter(), collections.Counter(), 0
    for name in tree_files(tree, names):
        XD = files.dlc_xbox(CLONES.get(name, name).replace('/', '\\'))
        if XD is None: continue
        with open(os.path.join(tree, name), 'rb') as fh: raw = fh.read()
        PD = DW.read(raw, 'le')
        try: changes, n, other = plan(XD, PD, evidence, rules, name)
        except ValueError as e: print('%s: %s, not read' % (name, e)); continue
        seen += 1; judged.update(n)
        if other: print('%s: %s words are no byte order of the Xbox word, left' % (name, dict(other)))
        if not changes: continue
        st = collections.Counter(c[5] for c in changes); total.update(st)
        print('%s: %d words in tables %s %s' % (name, len(changes), sorted({c[4] for c in changes}), dict(st)))
        rep.append(dict(file=name, words=dict(st), places=[(c[4], c[0], c[1], c[5]) for c in changes]))
        if out is None: left += 1; continue
        before = [(s.type, s.id, s.data, s.reloc) for s in PD.sections]
        apply(PD, changes)
        new = PD.write('le')
        dst = os.path.join(out, name); os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
        with open(dst, 'wb') as fh: fh.write(DW.cdrm_encode(new, 'le') if raw[:4] == b'CDRM' else new)
        with open(dst, 'rb') as fh: ND = DW.read(fh.read(), 'le')
        planned = {(c[0], c[1] + j) for c in changes for j in range(4) if c[2][j] != c[3][j]}
        got = {(k, j) for k, (s, b) in enumerate(zip(ND.sections, before)) if s.data != b[2] for j in range(len(b[2])) if s.data[j] != b[2][j]}
        same = [(s.type, s.id, len(s.data), s.reloc) for s in ND.sections] == [(b[0], b[1], len(b[2]), b[3]) for b in before]
        again = plan(XD, ND, evidence, rules, name)[0]
        ok = same and got == planned and not again
        print('    written, read back: only the planned bytes differ %s, words left %d: %s' % (same and got == planned, len(again), 'ok' if ok else 'FAILED'))
        left += not ok
    print('%d files read, words judged %s, wrong %s' % (seen, dict(judged), dict(total)))
    if report:
        with open(report, 'w', encoding='utf-8') as fh: json.dump(rep, fh, indent=1)
    return left if seen else 1


# ---------------------------------------------------------------- proof and self-test
def proof_tables(tables):
    """[(file, Table, PC data)] -> (counts, wrong words): every table against the fields of the others"""
    evidence, st, bad = Evidence(), collections.Counter(), []
    for n, t, pc in tables: evidence.add(t, pc)
    for n, t, pc in tables:
        h = hashlib.md5(t.data).digest()
        for rule, kind in KINDS.items():
            for o, field in kind(t):
                if o in t.skip: continue
                want = evidence.want(field, t.data[o:o + 4], h)
                if want is None: st[rule, 'open'] += 1; continue
                st[rule, 'judged'] += 1
                if pc[o:o + 4] != want: bad.append((n, t.number, o, rule, field, bool(fitting(t.data[o:o + 4], pc[o:o + 4]))))
    return st, bad


def proof(files):
    tables = list(base_tables(files, base_names()))
    st, bad = proof_tables(tables)
    waves = {}
    for n in base_names():
        XD, PD = files.base_xbox(n + '.drm'), files.base_pc(n + '.drm')
        try: rows = paired(XD, PD, n)
        except ValueError: continue
        w = wave_numbers(rows)
        for k, x, p in rows:
            if x.type != 7 or len(x.data) != len(p.data): continue
            for a in leaves(Table(x.id, x.data, x.reloc)):
                v = u32(x.data, a)
                if v not in w: continue
                st['waves', 'judged'] += 1
                if p.data[a:a + 8] != struct.pack('<I', w[v]) + order(x.data[a + 4:a + 8], 'u8u8u16'): bad.append((n, x.id, a, 'waves', v, False))
    for rule in RULES:
        mine = [b for b in bad if b[3] == rule]
        print('%-9s %8d base words judged, %7d open, other byte order %d, another value %d' % (rule, st[rule, 'judged'], st[rule, 'open'], sum(b[5] for b in mine), sum(not b[5] for b in mine)))
        for b in mine[:4]: print('      %s table %d +%#x %s' % (b[0], b[1], b[2], b[4]))
    wrong = [b for b in bad if b[5] or b[3] == 'waves']
    print('proof: %d base files, %d tables -> %s' % (len(base_names()), len(tables), 'FAILED, %d words' % len(wrong) if wrong else 'no judged word has another byte order'))
    return 1 if wrong else 0


def selftest():
    ok = []
    def check(what, cond): ok.append(bool(cond)); print('%-4s %s' % ('ok' if cond else 'FAIL', what))
    def table(number, size, put, ptr, ids=()):
        d = bytearray(size)
        for o, v in put.items(): d[o:o + 4] = struct.pack('>I', v)
        for o, a in ptr: d[o:o + 4] = struct.pack('>I', a)
        return Table(number, bytes(d), R.write(R.Reloc(list(ptr), [], [], [], list(ids)), 'be'))
    def enemy_table(number, extra=0, anim=0x1005f):
        """enemy data at 0x100, one tune at 0x200 with a spawn record at 0x400 and a melee record at 0x440; a second one follows it"""
        put = {0x100: MAGIC, 0x118: 0x01000000, 0x400: anim, 0x40c: 0x433da225 + extra, 0x440 + 0x78: 0x10016, 0x440 + 0x10: 0x42000000 + extra,
               0x65c + 0x78: 0x1001c, 0x65c + 0x10: 0x42100000}
        return table(number, 0x900, put, [(0xc8, 0x100), (0x11c, 0x130), (0x130, 0x200), (0x200 + 0x11c, 0x400), (0x200 + 0x80, 0x440)])
    def convert(t, orders):
        d = bytearray(b for o in range(0, len(t.data), 4) for b in t.data[o:o + 4][::-1])
        for o, n in orders.items(): d[o:o + 4] = order(t.data[o:o + 4], n)
        return bytes(d)
    right = {0x400: 'u16', 0x440 + 0x78: 'u16', 0x65c + 0x78: 'u16', 0x118: 'raw'}
    ev = Evidence()
    for k in range(5): t = enemy_table(k, k); ev.add(t, convert(t, right))
    t = enemy_table(9, 9)
    names = dict(kind_tune(t))
    check('the spawn record is found and named by its tune field', names.get(0x400) == ('tune', 0x11c, 0) and names.get(0x40c) == ('tune', 0x11c, 0xc))
    check('the base game decides the entrance animation as a u16 pair', ev.want(names[0x400], t.data[0x400:0x404]) == bytes((1, 0, 0x5f, 0)))
    check('a melee record behind another one is found without a pointer', melee_records(t) == [0x440, 0x65c])
    check('one table alone decides nothing', Evidence().want(names[0x400], b'\0\1\0\x5f') is None)
    odd = enemy_table(10, 50); ev2 = Evidence()
    for k in range(5): q = enemy_table(k, k); ev2.add(q, convert(q, right))
    ev2.add(odd, convert(odd, {}))
    check('base words that contradict each other decide nothing', ev2.want(names[0x400], t.data[0x400:0x404]) is None)
    lst = table(5, 0x30, {4: 0x20010000, 0xc: 0x3005f, 0x14: 0xffff0000}, [], [(7, 0)])
    check('an event list behind a section number is walked', dict(kind_events(lst)).get(0xc) == ('events', 1, 2, 2, 0))
    check('a list that never ends is none', event_walk(table(5, 0x20, {4: 0x20010000, 0xc: 0x3005f}, [])) is None)
    tree = table(77, 0x60, {0: 2, 8: 77, 0x20: 3309, 0x24: 0x23000000}, [(4, 0x20)])
    check('a sound leaf is known by the number of its own table', leaves(tree) == [0x20] and leaves(table(78, 0x60, {0: 2, 8: 77, 0x20: 3309}, [(4, 0x20)])) == [])
    class S:
        def __init__(self, type, id, data, reloc=b''): self.type, self.id, self.data, self.reloc = type, id, data, reloc
    class D:
        def __init__(self, *s): self.sections = list(s)
    bad = bytearray(convert(tree, {0x24: 'raw'})); bad[0x20:0x24] = struct.pack('<I', 3222)
    XD = D(S(6, 3309, b''), S(7, 77, tree.data, R.write(R.Reloc([(4, 0x20)]), 'be'))); PD = D(S(6, 4240, b''), S(7, 77, bytes(bad)))
    ch = plan(XD, PD, Evidence(), RULES)[0]
    check('its number is the one of the same Wave section in this file', [c[:4] for c in ch] == [(1, 0x20, struct.pack('<I', 3222), struct.pack('<I', 4240))])
    apply(PD, ch)
    check('after the fix nothing is left', not plan(XD, PD, Evidence(), RULES)[0])
    xt = t; wrong = bytearray(convert(t, right)); wrong[0x400:0x404] = t.data[0x400:0x404]
    rel = R.write(R.Reloc([(0xc8, 0x100), (0x11c, 0x130), (0x130, 0x200), (0x200 + 0x11c, 0x400), (0x200 + 0x80, 0x440)]), 'be')
    ch = plan(D(S(7, 9, xt.data, rel)), D(S(7, 9, bytes(wrong))), ev, RULES)[0]
    check('a word left in Xbox order is found, the right ones stay', [(c[1], c[3], c[5]) for c in ch] == [(0x400, bytes((1, 0, 0x5f, 0)), 'tune')])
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
    left = run(a.tree, a.out if a.mode == 'fix' else None, a.names.split(',') if a.names else None, files, rules, a.report)
    print('%s: %s' % (a.mode, 'ok' if not left else '%d file(s) %s' % (left, 'to fix' if a.mode == 'scan' else 'not proven')))
    return 1 if left else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
