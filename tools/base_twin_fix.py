"""Data tables (DTPs, section type 7) of the converted costume packs against the base game's own pair of the same table.

Why: the six costume files of the Xbox costume packs (pack1: dlc_costume_k / _p, pack2: _a / _h, pack20: _l / _m) hold Lara's data tables
under their base numbers, but in an older version. No PC copy applies, so all of them go through the generic converter - and the fix
tools leave them alone: a section whose Xbox number is a base number counts as "the PC game's own section" there. The files keep what the
generic converter guessed.

Evidence used here, no byte order rule: the base game ships the same table twice, for the Xbox and for the PC. The blocks of a DLC table
and of the base table are matched from the start over the internal pointers. A word that has the same Xbox value as the base word at the
matched place must have the PC value of that base word. Every base file is checked that way against the others (`proof`).

Rules:
  waves    leaves of the sound trees (docs/ENGINE.md 18.1): +0 = the number of the same Wave section in this file, +4 = u8 u8 u16
  nodes    words of the other nodes of a sound tree (ENGINE.md 18.3): counts and repeat bytes keep the Xbox bytes, a table number = the
           number of the same table in this file
  twin     words with the same Xbox value as the base word at the matched place = the PC base word (byte orders, numbers of other
           sections, the few tables Crystal Dynamics changed for the PC)
  header   the model header (the table the object names at +8) and its copy, table 2517 (PC 848): the record list gets the PC record length 0x28
           (docs/ENGINE.md 5.3); words of the header by `twin`, words of the copy from the header
Not judged: the player's state chart (the table the object names at +0, 1 252 760 bytes): it has another size than the base game's.

  python -I tools/base_twin_fix.py proof [--xbox-base DIR] [--pc DIR]
        every Lara file of the base game against the other nine; exit 1 when one judged word is not the PC word
  python -I tools/base_twin_fix.py scan TREE [--dlc DIR] [--xbox-base DIR] [--pc DIR] [--names a.drm,b.drm] [--rules waves,twin] [--report R.json]
        nothing is written; exit 1 when a word is wrong. Files of TREE that are not one of the six are not read
  python -I tools/base_twin_fix.py fix TREE OUT [the same options]
        changed files go to OUT/<name>, each read back and scanned again (0 words left); TREE is never written
  python -I tools/base_twin_fix.py selftest      made-up tables, no game file
DIR: --dlc holds the packs (searched below it), --xbox-base layer1.000 / layer2.000, --pc bigfile.000 / patch.000; without an option the
folders of the settings file (tools/settings.py: xbox_dlc_dir, xbox_game_dir, game_dir). Run it as the last step: afterwards the two
header tables are longer than their Xbox form, and tools that compare tables of the same size skip them.
"""
import bisect
import collections
import difflib
import hashlib
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_reloc as R
import drm_write as DW
import numpy as np
from xbox_pc_pairs import Files, paired

COSTUMES = tuple('dlc_costume_%s.drm' % c for c in 'ahklmp')
LARA = ('lara', 'lara_casual', 'lara_bikini', 'lara_jungle_a', 'lara_jungle_b', 'lara_jungle_heavy', 'lara_snow_heavy', 'lara_snow_light',
        'lara_wetsuit_cold', 'lara_wetsuit_warm')
HEADER = 2517                          # Xbox number of the copy of the model header in every Lara file (PC 848)
# rule nodes (docs/ENGINE.md 18.3): node type -> offset in its data of a word that keeps the Xbox bytes (3 Stream, 6 List: its count,
# 10 Sequence: its repeat byte), and of the first table number (1 Indirect: one; 7 MaterialList, 8: every 8 bytes)
NODE_RAW = {3: 4, 6: 12, 10: 12}
NODE_NUMBERS = {1: 0, 7: 8, 8: 4}
RULES = ('waves', 'nodes', 'twin', 'header')
RUN = 4                                # shortest common run of words in blocks of another length
DIFF_MAX = 20000                       # words: longer blocks of another length are compared at their two ends only


# ---------------------------------------------------------------- longer record lists (docs/ENGINE.md 5.3)
def a16(v): return (v + 15) & ~15


def record_list(data, reloc):
    """(start, count, next block on the Xbox, next block on the PC) of the list at +0x34 / +0x38 of an Xbox table, or None"""
    ptr = dict(R.parse(reloc, 'be').internal)
    if len(data) < 0x40 or 0x38 not in ptr: return None
    count, zero = struct.unpack_from('>2H', data, 0x34)
    start = ptr[0x38]
    if not count or zero or start + 0x24 * count > len(data): return None
    return start, count, a16(start + 0x24 * count), a16(start + 0x28 * count)


def moved(at, rl):
    """offset in the PC table of an offset of the Xbox table whose list became longer"""
    if rl is None or at < rl[0]: return at
    if at < rl[0] + 0x24 * rl[1]: return at + (at - rl[0]) // 0x24 * 4
    return at + rl[3] - rl[2]


# ---------------------------------------------------------------- matching two Xbox tables
def blocks(ptr, size):
    s = sorted({0} | {t for t in ptr.values() if t < size})
    return dict(zip(s, s[1:] + [size]))


def runs_of(u, v):
    """common runs [(start in u, start in v, length)] of two blocks of words"""
    n, m = len(u), len(v)
    if n == m: return [(0, 0, n)]
    if max(n, m) <= DIFF_MAX and n * m < 4e7:
        return [tuple(r) for r in difflib.SequenceMatcher(None, u.tolist(), v.tolist(), False).get_matching_blocks() if r[2] >= RUN]
    q = min(n, m)
    d = np.flatnonzero(u[:q] != v[:q])
    head = int(d[0]) if len(d) else q
    d = np.flatnonzero(u[n - q:][::-1] != v[m - q:][::-1])
    tail = min(int(d[0]) if len(d) else q, q - head)
    return [r for r in ((0, 0, head), (n - tail, m - tail, tail)) if r[2] >= RUN]


def match(cx, cr, bx, br):
    """(words of the table cx, words of bx): the matched places where both hold the same Xbox value; cr, br: relocations"""
    cw, bw = np.frombuffer(cx, '>u4', len(cx) // 4).copy(), np.frombuffer(bx, '>u4', len(bx) // 4).copy()
    cp, bp = dict(cr.internal), dict(br.internal)
    for w, rel in ((cw, cr), (bw, br)):                    # a pointer is a pointer: its value says only where the target lies
        w[[o // 4 for o in rel.pointer_offsets() if o % 4 == 0 and o // 4 < len(w)]] = 0xffffffff
    cb, bb, slots = blocks(cp, len(cx)), blocks(bp, len(bx)), sorted(cp)
    seen, todo, ci, bi = {0}, [(0, 0)], [], []
    while todo:
        a, b = todo.pop()
        if a % 4 or b % 4: continue
        u, v = cw[a // 4:cb[a] // 4], bw[b // 4:bb[b] // 4]
        for i, j, q in runs_of(u, v):
            eq = np.flatnonzero(u[i:i + q] == v[j:j + q])
            ci.append(a // 4 + i + eq); bi.append(b // 4 + j + eq)
            lo, hi = a + 4 * i, a + 4 * (i + q)
            for s in slots[bisect.bisect_left(slots, lo):bisect.bisect_left(slots, hi)]:
                t = s - lo + b + 4 * j
                if t in bp and cp[s] in cb and bp[t] in bb and cp[s] not in seen:
                    seen.add(cp[s]); todo.append((cp[s], bp[t]))
    if not ci: return np.zeros(0, int), np.zeros(0, int)
    return np.concatenate(ci), np.concatenate(bi)


# ---------------------------------------------------------------- the base game's pairs
class Base:
    """tables of the base game's Lara files, by Xbox number and by role (object_tables); a row = (file, Xbox data, relocation, PC data,
    record list)"""
    def __init__(self, files, names=LARA):
        self.by_number, self.by_object, pairs = collections.defaultdict(dict), collections.defaultdict(dict), []
        for n in names:
            XD, PD = files.base_xbox(n + '.drm'), files.base_pc(n + '.drm')
            if XD is None or PD is None: raise SystemExit('%s.drm: not in the base files given' % n)
            pairs.append((n, XD, PD))
        count = collections.Counter(sid for _, XD, _ in pairs for sid in {s.id for s in XD.sections if s.type == 7})
        self.shared = {sid for sid, n in count.items() if n > 1}
        for p in pairs: self.add(*p)
        found = collections.defaultdict(set)
        for n, XD, PD in pairs:
            for k, x, p in paired(XD, PD, n):
                if x.type == 7: found[x.id].add(p.id)
        self.numbers = {a: min(b) for a, b in found.items() if len(b) == 1}

    def roles(self, XD): return object_tables(XD, self.shared)

    def add(self, name, XD, PD):
        heads = self.roles(XD)
        for k, x, p in paired(XD, PD, name):
            if x.type != 7: continue
            rl = record_list(x.data, x.reloc)
            if len(p.data) != len(x.data) + (rl[3] - rl[2] if rl else 0):
                if len(p.data) != len(x.data): continue
                rl = None
            q = hashlib.md5(x.data + p.data).digest()
            row = name, x.data, x.reloc, p.data, rl
            if x.id in self.shared: self.by_number[x.id].setdefault(q, row)
            if x.id in heads: self.by_object[heads[x.id]].setdefault(q, row)

    def twins(self, x, heads, without=None):
        """the base pairs of an Xbox table"""
        rows = list(self.by_number.get(x.id, {}).values()) + (list(self.by_object[heads[x.id]].values()) if x.id in heads else [])
        return [r for r in rows if r[0] != without and not (without and r[1] == x.data)]


def object_tables(XD, shared=()):
    """{number of a table: its role} for the tables that have another number in every Lara file: the place in the object section that
    names it (+0 player data, +4, +8 model header), or (first word, how many-th such table of the file) for the models and one sound
    tree. shared: the numbers more than one base file holds"""
    ob = next((s for s in XD.sections if s.type == 11), None)
    if ob is None: return {}
    out = {struct.unpack_from('>I', ob.data, o)[0]: o for o, t in R.parse(ob.reloc, 'be').id_offsets().items() if t == 7 and o <= 8}
    rank = collections.Counter()
    for s in XD.sections if shared else ():
        if s.type != 7 or s.id in out or s.id in shared: continue
        rank[s.data[:4]] += 1; out[s.id] = s.data[:4], rank[s.data[:4]]
    return out


def wanted(x, twins, want_list=False):
    """{word of the Xbox table x: PC word (4 bytes)} from its base pairs, and the words on which the pairs disagree"""
    if not twins: return {}, set()
    rel = R.parse(x.reloc, 'be')
    skip = set(rel.pointer_offsets()) | set(rel.id_offsets())
    out, odd = {}, set()
    for name, bx, br, bp, rl in twins:
        ci, bi = match(x.data, rel, bx, R.parse(br, 'be'))
        for w, b in zip(ci.tolist(), bi.tolist()):
            if 4 * w in skip: continue
            at = moved(4 * b, rl)
            v = bp[at:at + 4]
            if out.setdefault(w, v) != v: odd.add(w)
    for w in odd: del out[w]
    return out, odd


# ---------------------------------------------------------------- rules: each returns [(section, offset, new bytes, rule)]
def rule_waves(rows, ctx):
    import soundplex_wave_id_fix as SW
    right = {x.id: p.id for k, x, p in rows if x.type == 6}
    out = []
    for k, x, p in rows:
        if x.type != 7 or len(x.data) != len(p.data): continue
        for o in SW.wave_leaves(x.data, x.reloc, 'be', embedded=True):
            n = struct.unpack_from('>I', x.data, o)[0]
            if n in right: out.append((k, o, struct.pack('<I', right[n]), 'waves'))
            a, b, c, d = x.data[o + 4:o + 8]
            out.append((k, o + 4, bytes((a, b, d, c)), 'waves'))
    return out


def node_words(x):
    """[(offset, 'raw' | 'number')]: words of the sound tree nodes of an Xbox table whose form the node type tells (NODE_RAW, NODE_NUMBERS)"""
    import soundplex_wave_id_fix as SW
    nd, ptr, slots = SW.plex_nodes(x.data, x.reloc, 'be')
    if 0 in nd and 0 not in slots and 1 <= nd[0][0] <= 13: todo = [0]
    else: todo = SW.event_roots(x.data, 'be', nd, ptr)                      # trees inside an animation's event list
    starts = sorted(set(ptr.values()) | {len(x.data)})
    out, seen = [], set()
    while todo:
        n = todo.pop()
        if n in seen: continue
        seen.add(n); todo += SW._children(x.data, '>', ptr, nd, n)
        kind, at = nd[n]
        end = starts[bisect.bisect_right(starts, at)] if at < len(x.data) else at
        if kind in NODE_RAW: out.append((at + NODE_RAW[kind], 'raw'))
        if kind in NODE_NUMBERS: out += [(o, 'number') for o in range(at + NODE_NUMBERS[kind], end - 3, 8 if kind != 1 else len(x.data))]
    return [(o, what) for o, what in out if o not in slots and o + 4 <= len(x.data)]


def rule_nodes(rows, ctx):
    right = dict(ctx['base'].numbers) if 'base' in ctx else {}                # a list also names tables only another Lara file has
    right.update({x.id: p.id for k, x, p in rows if x.type == 7})
    out = []
    for k, x, p in rows:
        if x.type != 7 or len(x.data) != len(p.data) or len(x.data) < 8: continue
        for o, what in node_words(x):
            n = struct.unpack_from('>I', x.data, o)[0]
            if what == 'raw': out.append((k, o, x.data[o:o + 4], 'nodes'))
            elif n in right: out.append((k, o, struct.pack('<I', right[n]), 'nodes'))
    return out


def rule_twin(rows, ctx):
    out = []
    for k, x, p in rows:
        if x.type != 7: continue
        rl = None
        if len(x.data) != len(p.data):                                     # a header table that has the PC record length already
            rl = record_list(x.data, x.reloc)
            if rl is None or len(p.data) != len(x.data) + rl[3] - rl[2]: continue
        elif x.id == HEADER: continue                                      # header_tables makes it from the model header
        want, odd = wanted(x, ctx['base'].twins(x, ctx['heads']))
        ctx['disagree'] += len(odd)
        out += [(k, moved(4 * w, rl), v, 'twin') for w, v in want.items()]
    return out


def longer_data(x, rl, word):
    """the PC data of the Xbox table x with its record list at the PC length; word(o): the PC word for offset o of x. The word a record gains and
    the padding behind the list are 0 (`proof`: in the base game, too)"""
    new = bytearray(len(x.data) + rl[3] - rl[2])
    for o in range(0, len(x.data), 4):
        if not rl[0] + 0x24 * rl[1] <= o < rl[2]: new[moved(o, rl):moved(o, rl) + 4] = word(o)
    return bytes(new)


def longer(x, p, rl, word):
    """(data, relocation) of the PC table p, which has the length of the Xbox table x, with its record list at the PC length"""
    q = R.parse(p.reloc, 'le')
    if q.external: raise SystemExit('table %d: pointers into other sections' % p.id)
    return longer_data(x, rl, word), R.write(R.Reloc([(moved(a, rl), moved(b, rl)) for a, b in q.internal], [], [(t, moved(a, rl)) for t, a in q.idref_a],
                                       q.unk3, [(t, moved(a, rl)) for t, a in q.idref]), 'le')


def header_tables(rows, ctx):
    """[(section, PC data, PC relocation)] of the file's model header and of its copy, for the ones that still have the Xbox record length"""
    copy = [(k, x, p) for k, x, p in rows if x.type == 7 and x.id == HEADER]
    own = [(k, x, p) for k, x, p in rows if x.type == 7 and ctx['heads'].get(x.id) == 8]
    if not copy or not own: return []
    (hk, hx, hp), (k, x, p), out = own[0], copy[-1], []
    rl = record_list(hx.data, hx.reloc)
    if rl is None or record_list(x.data, x.reloc) != rl or len(hx.data) != len(x.data):
        raise SystemExit('table %d: the header of the file has another layout' % HEADER)
    head = hp.data
    if len(head) == len(hx.data):
        base, _ = wanted(hx, ctx['base'].twins(hx, ctx['heads']))
        head, rel = longer(hx, hp, rl, lambda o: base.get(o // 4, hp.data[o:o + 4]))
        out.append((hk, head, rel))
    if len(p.data) != len(x.data): return out
    base, _ = wanted(x, ctx['base'].twins(x, {}))
    xr, hr = R.parse(x.reloc, 'be'), R.parse(hx.reloc, 'be')
    ptr, ids, hptr = dict(xr.internal), xr.id_offsets(), dict(hr.internal)

    def word(o):
        if o in ptr: return x.data[o:o + 4][::-1]                          # a marker, the pointer itself stands in the relocation
        if o in ids: return p.data[o:o + 4]                                # numbers of other sections: right in the old form
        if x.data[o:o + 4] == hx.data[o:o + 4] and o not in hptr: return head[moved(o, rl):moved(o, rl) + 4]
        if o // 4 in base: return base[o // 4]
        raise SystemExit('table %d +%#x: no base word' % (HEADER, o))
    out.append((k, *longer(x, p, rl, word)))
    return out


# ---------------------------------------------------------------- one file
def plan(name, XD, PD, base, rules=RULES):
    """(changes [(section, offset, old, new, table, rule)], [(section, new data, new relocation)], notes)"""
    rows = paired(XD, PD, name)
    ctx = dict(base=base, heads=base.roles(XD), disagree=0)
    todo = {}
    for r in ('twin', 'nodes', 'waves'):                                                            # a sound leaf has the last word
        if r in rules: todo.update({(k, o): (v, q) for k, o, v, q in globals()['rule_' + r](rows, ctx)})
    whole = header_tables(rows, ctx) if 'header' in rules else []
    done = {k for k, _, _ in whole}
    changes = [(k, o, bytes(PD.sections[k].data[o:o + 4]), v, PD.sections[k].id, q) for (k, o), (v, q) in sorted(todo.items())
               if k not in done and PD.sections[k].data[o:o + 4] != v]
    return changes, whole, {'base pairs disagree': ctx['disagree']} if ctx['disagree'] else {}


def apply(PD, changes, whole):
    data = {k: bytearray(PD.sections[k].data) for k in {c[0] for c in changes}}
    for k, o, old, new, sid, rule in changes: data[k][o:o + 4] = new
    for k, b in data.items(): PD.sections[k].data = bytes(b)
    for k, b, rel in whole:
        if any(si == k for s in PD.sections for si, _, _ in R.parse(s.reloc, 'le').external):
            raise SystemExit('section %d: other sections point into the table that grows' % k)
        PD.sections[k].data, PD.sections[k].reloc = b, rel


def run(tree, out, names, files, rules, report=None):
    """scan (out None) or fix; returns the number of files with something wrong left (scan) or of unproven files (fix)"""
    names = [n for n in names if os.path.isfile(os.path.join(tree, n))]
    if not names: raise SystemExit('%s: none of the files is there, nothing was checked' % tree)
    base = Base(files)
    left, rep = 0, []
    for name in names:
        with open(os.path.join(tree, name), 'rb') as fh: raw = fh.read()
        XD, PD = files.dlc_xbox(name), DW.read(raw, 'le')
        if XD is None: print('%s: no Xbox file in the packs' % name); left += 1; continue
        changes, whole, notes = plan(name, XD, PD, base, rules)
        st = collections.Counter(c[5] for c in changes)
        tables = len({c[0] for c in changes})
        long = ', record list too short: table ' + ', '.join(str(PD.sections[w[0]].id) for w in whole) if whole else ''
        print('%s: %d words in %d tables %s%s%s' % (name, len(changes), tables, dict(st), long, ' ' + str(notes) if notes else ''))
        rep.append(dict(file=name, words=dict(st), tables=tables, longer=[PD.sections[w[0]].id for w in whole], notes=notes,
                        places=[(c[4], c[0], c[1], c[5]) for c in changes]))
        if out is None: left += bool(changes or whole); continue
        if not changes and not whole: continue
        before = [(s.type, s.id, s.data, s.reloc) for s in PD.sections]
        apply(PD, changes, whole)
        new = PD.write('le')
        dst = os.path.join(out, name); os.makedirs(os.path.dirname(os.path.abspath(dst)), exist_ok=True)
        with open(dst, 'wb') as fh: fh.write(DW.cdrm_encode(new, 'le') if raw[:4] == b'CDRM' else new)
        with open(dst, 'rb') as fh: ND = DW.read(fh.read(), 'le')
        touched = {c[0] for c in changes} | {w[0] for w in whole}
        same = all((s.type, s.id, s.data, s.reloc) == b for k, (s, b) in enumerate(zip(ND.sections, before)) if k not in touched)
        again, more, _ = plan(name, XD, ND, base, rules)
        ok = same and len(ND.sections) == len(before) and not again and not more
        print('    written, read back: other sections %s, words left %d: %s' % ('equal' if same else 'CHANGED', len(again), 'ok' if ok else 'FAILED'))
        left += not ok
    if report:
        with open(report, 'w', encoding='utf-8') as fh: json.dump(rep, fh, indent=1)
    return left


# ---------------------------------------------------------------- proof and self-test
def proof(files):
    """every base file against the pairs of the others; tables that are the same on the Xbox prove nothing and are left out"""
    base, bad, total = Base(files), 0, collections.Counter()
    for n in LARA:
        XD, PD = files.base_xbox(n + '.drm'), files.base_pc(n + '.drm')
        heads, st = base.roles(XD), collections.Counter()
        rows = paired(XD, PD, n)
        for rule in ('waves', 'nodes'):                                              # the rules on the base file itself
            for k, o, v, _ in globals()['rule_' + rule](rows, {'base': base}):
                st[rule] += 1; st['WRONG'] += PD.sections[k].data[o:o + 4] != v
        for k, x, p in rows:
            if x.type != 7: continue
            tw = base.twins(x, heads, n)
            want, odd = wanted(x, tw)
            rl = record_list(x.data, x.reloc)
            if len(p.data) == len(x.data): rl = None
            if rl and heads.get(x.id) == 8 or x.id == HEADER:                                    # the two tables rule header makes longer
                st['lists'] += 1
                st['WRONG'] += rl is None or longer_data(x, rl, lambda o: p.data[moved(o, rl):moved(o, rl) + 4]) != p.data
            st['tables'] += bool(tw); st['words judged'] += len(want); st['pairs disagree'] += len(odd)
            st['WRONG'] += sum(p.data[moved(4 * w, rl):moved(4 * w, rl) + 4] != v for w, v in want.items())
        print(n, dict(st)); total.update(st); bad += st['WRONG']
    print('proof: %s -> %s' % (dict(total), 'FAILED' if bad else 'every judged word is the PC word'))
    return 1 if bad else 0


def selftest():
    def table(words, ptr=(), ids=(), e='>'):
        rel = R.Reloc(list(ptr), [], [], [], list(ids))
        return struct.pack(e + '%dI' % len(words), *words), R.write(rel, 'be' if e == '>' else 'le')
    ok = []
    def check(what, cond): ok.append(bool(cond)); print('%-4s %s' % ('ok' if cond else 'FAIL', what))
    bx, br = table([5, 16, 7, 0, 0x10002, 9, 0x30004, 11], [(4, 16)])
    cx, cr = table([5, 20, 7, 0, 2, 0x10002, 9, 0x30004, 12], [(4, 20)])
    ci, bi = match(cx, R.parse(cr, 'be'), bx, R.parse(br, 'be'))
    got = dict(zip(ci.tolist(), bi.tolist()))
    check('the block behind a pointer is matched where it moved', got.get(5) == 4 and got.get(7) == 6)
    check('a word with another value is not matched', 8 not in got)
    bp = bytearray(struct.pack('<8I', 5, 16, 7, 0, 0, 9, 0, 11)); bp[16:20] = b'\1\0\2\0'; bp[24:28] = b'\3\0\4\0'
    class X: id, data, reloc = 1, cx, cr
    want, odd = wanted(X, [('b', bx, br, bytes(bp), None)])
    check('the wanted word is the PC word of the base pair', want[5] == b'\1\0\2\0' and want[7] == b'\3\0\4\0' and not odd)
    check('pointers are no wanted words', 1 not in want)
    other = bytearray(bp); other[16:20] = b'\2\0\1\0'
    want, odd = wanted(X, [('b', bx, br, bytes(bp), None), ('c', bx, br, bytes(other), None)])
    check('base pairs that disagree judge nothing', 5 in odd and 5 not in want)
    rl = (0x40, 3, 0xb0, 0xc0)
    check('offsets move with the longer list', [moved(v, rl) for v in (0x3c, 0x40, 0x64, 0x88, 0xb0)] == [0x3c, 0x40, 0x68, 0x90, 0xc0])
    class Y: id = 2                                                          # List node -> count byte, child: Indirect -> table 9
    Y.data, Y.reloc = table([6, 8, 1, 24, 0, 0x02000000, 1, 32, 9, 0], [(4, 8), (8, 24), (28, 32)])
    check('the count of a List keeps its bytes, an Indirect names a table', dict(node_words(Y)).get(20) == 'raw' and dict(node_words(Y)).get(32) == 'number')
    words, ptr = [0] * 13 + [3 << 16, 0x40, 0xb0] + list(range(100, 127)) + [0, 55], [(0x38, 0x40), (0x3c, 0xb0)]      # 3 records, then a block
    class Z: id = 3
    class P: id = 3
    Z.data, Z.reloc = table(words, ptr)
    P.data, P.reloc = table(words, ptr, e='<')
    new, rel = longer(Z, P, record_list(Z.data, Z.reloc), lambda o: P.data[o:o + 4])
    got = struct.unpack('<%dI' % (len(new) // 4), new)
    check('a record list at the PC length: a 0 behind each record, the next block and its pointer moved', len(new) == len(Z.data) + 16
          and got[16:47] == (*range(100, 109), 0, *range(109, 118), 0, *range(118, 127), 0, 0) and got[48] == 55
          and dict(R.parse(rel, 'le').internal) == {0x38: 0x40, 0x3c: 0xc0})
    try: stopped = run(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'no_such_folder'), None, COSTUMES, None, RULES) and False
    except SystemExit: stopped = True
    check('a folder without a costume is no "ok"', stopped)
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
    rules, names = a.rules.split(','), a.names.split(',') if a.names else COSTUMES
    if set(rules) - set(RULES): p.error('rules: ' + ', '.join(RULES))
    if set(names) - set(COSTUMES): p.error('names: ' + ', '.join(COSTUMES))
    left = run(a.tree, a.out if a.mode == 'fix' else None, names, files, rules, a.report)
    print('%s: %s' % (a.mode, 'ok' if not left else '%d file(s) %s' % (left, 'to fix' if a.mode == 'scan' else 'not proven')))
    return 1 if left else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
