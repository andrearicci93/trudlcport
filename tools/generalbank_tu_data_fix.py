"""Generalbank title-update data: two additions of the Xbox title update (TU) to `generalbank.drm` that the PC
generalbank lacks. generalbank.drm is a base-game file, but the port rewrites it (the DLC needs TU content in it), so
the TU values belong into the file the game loads. Both rules read their values from the player's own Xbox archives
at run time (TitleUpdate.000 minus the retail layer); nothing is typed in. Each rule is proven on the base game
(`proof`, pinned counts) and every write is proven (only the planned section changes, only in the planned way,
re-plan 0).

Rules (applied in this order by `fix`, both only on generalbank.drm):
  inputmap    input action map (Xbox DTP 48, PC DTP 47): {u32 binding count, u32 -> bindings, u32 source count,
              u32 -> sources}; a binding is 4 bytes {action, set, source A, source B (0xff = none)}, a source a
              0x18-byte record {u8, u8, u16 code, 5 x u32}. The TU's DTP 48 = the retail DTP 48 + 6 bindings, all in
              set 17 (Lara): actions 141 / 142 / 143 / 145 / 146 / 147 from sources 32 / 3 / 2 / 33 / 2 / 3. The PC
              map is PC-authored (167 bindings, 63 sources) and has none of them, so these action records never see
              the pad. Fix: the TU-only bindings (TU DTP 48 minus retail DTP 48, in TU order) are appended after the
              PC's last binding (PC binding indices stay), the source records move up, the internal pointer +0x0c
              follows, the count +0x00 grows. Refused when a source they use has another descriptor on the PC (all
              0x18 bytes, field by field), when the PC map has another layout, when only some of them are there, or
              when another section holds an external pointer into the map DTP.
  playerlist  GlobalInfo player object list (DTP 2 +0xf0 = GlobalInfo, +4 -> {u16 count; pad; +4 -> u16 ids}): the
              TU list = the retail list (28 ids, objects 8..35) + 857 doppelganger_casual (the DLC 2 player); the PC
              list = the retail list. Fix: a new id block (PC ids + TU-only ids, u16, padded to 4 bytes) at the end
              of DTP 2; the list pointer (+4, an internal relocation) moves to it and the count becomes the TU count.
              The old block stays as unused bytes, so no other pointer and no external relocation into DTP 2 changes.
              Refused when the PC list is not the retail list, the TU list does not start with it, or a TU-only id
              names another object in the PC object list (DLC ids >= 822 keep their Xbox id, tools/objlists.py).

Inputs (all produced by the repository's own tools):
  Xbox generalbank  tools/locals.py SRC 'tu' (TitleUpdate.000) and 'xbase' / 'xbase2' (retail), read with
                    chunkdoll_record_fix.load_named
  PC base           SRC 'pcpatch' / 'pcbig' (only for `proof`)
  object lists      objlists.LISTS (xboxtu_objectlist.txt, pc_objectlist.txt) and the tree's tr8/pc-w/objectlist.txt
                    (a later tree wins; without one, the list objlists.merge() builds)

Modes (from the repository root; read-only except `fix`):
  python -I tools/generalbank_tu_data_fix.py proof [--rules a,b] [--report R.json]
        base proof of every rule: exit 1 when a pinned count differs or the base contradicts a rule
  python -I tools/generalbank_tu_data_fix.py scan TREE[,TREE2] [--rules a,b] [--report R.json]
        what a fix would add to the tree's generalbank.drm (nothing written); exit 0 = nothing, 1 = something to
        add, 2 = no generalbank.drm, an input not readable or a rule refused the file
  python -I tools/generalbank_tu_data_fix.py fix TREE OUT_DIR [--rules a,b]
        the rules one after another; the changed generalbank.drm goes to OUT_DIR/<relative path> (each write proven),
        then the written file is re-scanned; exit 1 when the re-scan still finds something or a proof failed
Library: fix_drm(rule, raw, X, po) -> (new raw or None, info); xbox_inputs() -> X; proven(rule) -> (ok, lines).
"""
import sys, os, struct, collections, json, io, contextlib, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_reloc as R, drm_write as DW
import objlists as OL

RULES = ('inputmap', 'playerlist')
GB = 'generalbank.drm'
MAP_XBOX, MAP_PC = 48, 47                   # input action map DTP: Xbox / PC id
GI = 0xf0                                   # GlobalInfo in DTP 2
TU_LIST = 'xboxtu_objectlist.txt'
PC_LIST = 'pc_objectlist.txt'
TREE_LIST = os.path.join('tr8', 'pc-w', 'objectlist.txt')
PROOF_EXPECT = {
    # TU DTP 48 = retail + 6 bindings (retail order kept), all in set 17; TU and retail sources equal (34); the PC base
    # map (167 bindings, 63 sources) has none of the 6, and the 4 sources they use have the TU descriptor on the PC
    'inputmap': {'contra': 0, 'TU bindings': 145, 'retail bindings': 139, 'TU only': 6, 'TU only set 17': 6,
                 'retail order kept': 1, 'sources TU': 34, 'sources retail': 34, 'sources TU = retail': 1,
                 'PC bindings': 167, 'PC sources': 63, 'TU only on PC': 0, 'sources used': 4,
                 'sources used equal on PC': 4},
    # TU list = retail list + 857; the PC base list = the retail list; 857 is a DLC object (not in the PC base list,
    # so tools/objlists.py keeps its id)
    'playerlist': {'contra': 0, 'TU ids': 29, 'retail ids': 28, 'TU starts with retail': 1, 'TU only': 1,
                   'TU only named': 1, 'TU only kept by objlists': 1, 'PC base ids': 28, 'PC base = retail': 1},
}


class Refused(Exception):
    """the file is not the expected base: nothing is planned or written"""


# ------------------------------------------------------------------------------------------------ shared inputs
def objlist(name):
    return OL.read_objectlist(open(os.path.join(OL.LISTS, name), 'rb').read())


def pc_objectlist(tree):
    """(PC object list, where from): the tree's own tr8/pc-w/objectlist.txt (a later tree wins), else the merged list
    of objlists.merge()"""
    for t in reversed(tree.split(',')):
        p = os.path.join(os.path.abspath(t), TREE_LIST)
        if os.path.exists(p): return OL.read_objectlist(open(p, 'rb').read()), p
    return OL.merge()[0], 'objlists.merge()'


def load_generalbank(kind):
    """decoded generalbank Drm: 'tu' (TitleUpdate.000), 'retail' (layer1 / layer2) or 'pc' (patch / bigfile); or None"""
    import chunkdoll_record_fix as CR
    order, e = {'tu': (('tu',), 'be'), 'retail': (('xbase', 'xbase2'), 'be'), 'pc': (('pcpatch', 'pcbig'), 'le')}[kind]
    return CR.load_named(GB, order, e)[0]


_X = {}


def xbox_inputs():
    """the TU / retail values of both rules, read once: dict(tu_b, tu_s, rt_b, rt_s, tu_list, rt_list)"""
    if not _X:
        T, Rt = load_generalbank('tu'), load_generalbank('retail')
        if T is None or Rt is None:
            raise OSError('generalbank.drm not found in the Xbox archives (TU %s, retail %s)'
                          % ('ok' if T else 'missing', 'ok' if Rt else 'missing'))
        tu_b, tu_s = xbox_map(T)
        rt_b, rt_s = xbox_map(Rt)
        tl, e1 = player_list(T, 'be', GI)
        rl, e2 = player_list(Rt, 'be', GI)
        if e1 or e2: raise OSError('Xbox list not readable: TU %s, retail %s' % (e1, e2))
        _X.update(tu_b=tu_b, tu_s=tu_s, rt_b=rt_b, rt_s=rt_s, tu_list=tl[2], rt_list=rl[2])
    return _X


# ------------------------------------------------------------------------------------------------ inputmap
def xbox_map(D):
    """(bindings as 4-byte strings in memory order, source records) of the Xbox action map DTP 48 (big endian)"""
    s = next(s for s in D.sections if s.type == 7 and s.id == MAP_XBOX)
    d = bytes(s.data); it = dict(R.parse(bytes(s.reloc), 'be').internal)
    n, n2 = struct.unpack_from('>I', d, 0)[0], struct.unpack_from('>I', d, 8)[0]
    binds = [bytes(d[it[4] + 4 * k:it[4] + 4 * k + 4]) for k in range(n)]
    srcs = [struct.unpack_from('>BBH5I', d, it[0xc] + 0x18 * k) for k in range(n2)]
    return binds, srcs


def tu_only(tu_b, rt_b):
    """TU minus retail (as multisets), in TU order"""
    extra = list((collections.Counter(tu_b) - collections.Counter(rt_b)).elements())
    extra.sort(key=tu_b.index)
    return extra


def pc_map(D, dtp=MAP_PC):
    """the PC action map: dict(si, n, n2, b0, s0, binds, srcs, reloc) - Refused on another layout"""
    si = next((i for i, s in enumerate(D.sections) if s.type == 7 and s.id == dtp), None)
    if si is None: raise Refused('PC DTP %d not found' % dtp)
    s = D.sections[si]; d = bytes(s.data)
    r = R.parse(bytes(s.reloc), 'le'); it = dict(r.internal)
    n, n2 = struct.unpack_from('<I', d, 0)[0], struct.unpack_from('<I', d, 8)[0]
    b0, s0 = it.get(4), it.get(0xc)
    if b0 != 0x10 or s0 != 0x10 + 4 * n or s0 + 0x18 * n2 != len(d) or sorted(it) != [4, 0xc] or r.external:
        raise Refused('PC DTP %d layout not as expected (bindings +0x%x, sources +0x%s, %d / %d, size 0x%x, relocs %r)'
                      % (dtp, b0 or 0, '%x' % s0 if s0 is not None else '-', n, n2, len(d), r))
    pc_b = [bytes(d[b0 + 4 * k:b0 + 4 * k + 4]) for k in range(n)]
    pc_s = [struct.unpack_from('<BBH5I', d, s0 + 0x18 * k) for k in range(n2)]
    return dict(si=si, n=n, n2=n2, b0=b0, s0=s0, binds=pc_b, srcs=pc_s, reloc=r)


def plan_inputmap(D, X):
    """dict(status 'todo' / 'done', add [bindings], lines [report], m [pc_map]) - Refused when not translatable"""
    m = pc_map(D)
    extra = tu_only(X['tu_b'], X['rt_b'])
    lines = ['TU-only bindings (Xbox DTP 48: TU %d, retail %d): %d' % (len(X['tu_b']), len(X['rt_b']), len(extra))]
    for src in sorted(set(x for b in extra for x in b[2:4] if x != 0xff)):
        if src >= m['n2'] or src >= len(X['tu_s']) or m['srcs'][src] != X['tu_s'][src]:
            raise Refused('source %d differs: PC %r, TU %r - not translated' % (
                src, m['srcs'][src] if src < m['n2'] else None, X['tu_s'][src] if src < len(X['tu_s']) else None))
        lines.append('source %d: PC = TU (u8 %d, u8 0x%x, code %d, ...)' % (src, m['srcs'][src][0], m['srcs'][src][1],
                                                                          m['srcs'][src][2]))
    have = [b for b in extra if b in m['binds']]
    if have and len(have) == len(extra): return dict(status='done', add=[], lines=lines, m=m)
    if have: raise Refused('only %d of %d TU bindings in the PC map - not changed' % (len(have), len(extra)))
    for oi, o in enumerate(D.sections):
        if oi == m['si'] or not o.reloc: continue
        if any(t == m['si'] for t, _, _ in R.parse(bytes(o.reloc), 'le').external):
            raise Refused('section %d (type %d id %d) points into DTP %d - not changed' % (oi, o.type, o.id, MAP_PC))
    for j, b in enumerate(extra):
        lines.append('add PC binding %d: action %d set %d source %s / %s' % (
            m['n'] + j, b[0], b[1], b[2], 'none' if b[3] == 0xff else b[3]))
    return dict(status='todo', add=extra, lines=lines, m=m)


def apply_inputmap(raw, info):
    """append the planned bindings; read-back check as in the pipeline tool -> new raw"""
    D = DW.read(raw, 'le'); m = info['m']; extra = info['add']
    si, n, s0, r = m['si'], m['n'], m['s0'], m['reloc']
    s = D.sections[si]; d = bytearray(s.data)
    add = b''.join(extra)
    nd = bytearray(d[:s0]) + add + d[s0:]
    struct.pack_into('<I', nd, 0, n + len(extra))
    r.internal = [(o, t + len(add) if o == 0xc else t) for o, t in r.internal]
    D.sections[si] = DW.Section(s.type, s.id, bytes(nd), R.write(r, 'le'), s.flags, s.ver, s.spec, s.pad)
    out = D.write('le')
    if raw[:4] == b'CDRM': out = DW.cdrm_encode(out, 'le')
    D2 = DW.read(out, 'le'); s2 = next(x for x in D2.sections if x.type == 7 and x.id == MAP_PC)
    it2 = dict(R.parse(bytes(s2.reloc), 'le').internal); d2 = bytes(s2.data)
    n_new = struct.unpack_from('<I', d2, 0)[0]
    ok = (n_new == n + len(extra) and it2[0xc] == s0 + len(add) and d2[s0 + len(add):] == bytes(d[s0:])
          and d2[0x10:s0] == bytes(d[0x10:s0]) and d2[s0:s0 + len(add)] == add
          and all(a.data == b.data for a, b in zip(D.sections, D2.sections)))
    if not ok: raise AssertionError('read-back failed')
    return out


def prove_inputmap(raw, out, info):
    """only DTP 47 changed: old bindings / sources kept, the TU bindings in between, count and one pointer moved"""
    A, B = DW.read(raw, 'le'), DW.read(out, 'le')
    assert len(A.sections) == len(B.sections) and (A.names, A.pad, A.ver, A.u0, A.u1) == \
        (B.names, B.pad, B.ver, B.u0, B.u1), 'file layout changed'
    m = info['m']; k = m['si']; s0 = m['s0']; add = b''.join(info['add'])
    for j, (a, b) in enumerate(zip(A.sections, B.sections)):
        if j == k: continue
        assert (a.type, a.id, a.flags, a.ver, a.spec, a.pad, bytes(a.reloc), bytes(a.data)) == \
               (b.type, b.id, b.flags, b.ver, b.spec, b.pad, bytes(b.reloc), bytes(b.data)), 'section %d changed' % j
    a, b = A.sections[k], B.sections[k]
    assert (a.type, a.id, a.flags, a.ver, a.spec, a.pad) == (b.type, b.id, b.flags, b.ver, b.spec, b.pad), 'header'
    ad, bd = bytes(a.data), bytes(b.data)
    assert bd[4:s0] == ad[4:s0] and bd[s0:s0 + len(add)] == add and bd[s0 + len(add):] == ad[s0:], 'map bytes'
    assert struct.unpack_from('<I', bd, 0)[0] == m['n'] + len(info['add']), 'count'
    ra, rb = R.parse(bytes(a.reloc), 'le'), R.parse(bytes(b.reloc), 'le')
    assert rb.internal == [(o, t + len(add) if o == 0xc else t) for o, t in ra.internal], 'internal relocations'
    assert (ra.external, ra.idref, ra.idref_a, ra.unk3) == (rb.external, rb.idref, rb.idref_a, rb.unk3), 'relocations'
    return len(bd) - len(ad)


# ------------------------------------------------------------------------------------------------ playerlist
def player_list(D, e, gi):
    """((header offset, ids offset, ids), None) of the GlobalInfo +4 list in DTP 2, or (None, error)"""
    s = next((x for x in D.sections if x.type == 7 and x.id == 2), None)
    if s is None: return None, 'DTP 2 not found'
    d = bytes(s.data); f = '>' if e == 'be' else '<'
    it = dict(R.parse(bytes(s.reloc), e).internal)
    p = it.get(gi + 4)
    if p is None: return None, 'GlobalInfo +4 (DTP 2 +0x%x) is not a pointer' % (gi + 4)
    n = struct.unpack_from(f + 'H', d, p)[0]
    q = it.get(p + 4)
    if q is None: return None, 'list +4 (DTP 2 +0x%x) is not a pointer' % (p + 4)
    ids = [struct.unpack_from(f + 'H', d, q + 2 * k)[0] for k in range(n)]
    return (p, q, ids), None


def pc_list(D):
    """(DTP 2 section index, header offset p, ids offset q, ids) of a PC Drm"""
    k = next((i for i, s in enumerate(D.sections) if s.type == 7 and s.id == 2), None)
    if k is None: raise SystemExit('DTP 2 not found')
    s = D.sections[k]; d = bytes(s.data)
    it = dict(R.parse(bytes(s.reloc), 'le').internal)
    p = it.get(GI + 4); q = it.get(p + 4) if p is not None else None
    if p is None or q is None: raise SystemExit('GlobalInfo +4 / list +4 is not a pointer in DTP 2')
    n = struct.unpack_from('<H', d, p)[0]
    return k, p, q, [struct.unpack_from('<H', d, q + 2 * j)[0] for j in range(n)]


def plan_playerlist(D, X, po, xn):
    """dict(status, tu, retail, pc, header, ids_at, added, names, section, lines) - Refused when not translatable"""
    tu, rt = X['tu_list'], X['rt_list']
    try:
        k, p, q, ids = pc_list(D)
    except SystemExit as ex:
        raise Refused(str(ex.code))
    info = dict(tu=tu, retail=rt, pc=ids, header=p, ids_at=q, added=[], names={}, section=k,
                lines=['TU list %d ids, retail %d, PC %d' % (len(tu), len(rt), len(ids))])
    if ids == tu: info['status'] = 'done'; return info
    if tu[:len(rt)] != rt: raise Refused('TU list does not start with the retail list - not a pure append: TU %s retail %s'
                                         % (tu, rt))
    if ids != rt: raise Refused('PC list differs from the retail list (another base?): PC %s retail %s' % (ids, rt))
    added = tu[len(rt):]
    for i in added:
        if xn.get(i) != po.get(i):
            raise Refused('id %d: TU object %r, PC object list has %r - not the same object' % (i, xn.get(i), po.get(i)))
        info['names'][i] = xn.get(i)
        info['lines'].append('add id %d %s (TU name = PC name)' % (i, xn.get(i)))
    info.update(added=added, status='todo')
    return info


def apply(raw, info):
    D = DW.read(raw, 'le')
    k = info['section']; s = D.sections[k]
    d = bytearray(s.data); p = info['header']
    new_ids = info['pc'] + info['added']
    q2 = (len(d) + 3) & ~3
    blk = struct.pack('<%dH' % len(new_ids), *new_ids)
    blk += b'\0' * ((-len(blk)) % 4)
    d += b'\0' * (q2 - len(d)) + blk
    struct.pack_into('<H', d, p, len(new_ids))
    rel = R.parse(bytes(s.reloc), 'le')
    hits = [j for j, (o, t) in enumerate(rel.internal) if o == p + 4]
    assert len(hits) == 1, 'header pointer relocation not unique'
    rel.internal[hits[0]] = (p + 4, q2)
    # the pointer slot holds the target offset on disk in this format? keep the stored word in step with the relocation
    old_word = struct.unpack_from('<I', d, p + 4)[0]
    if old_word == info['ids_at']: struct.pack_into('<I', d, p + 4, q2)
    D.sections[k] = DW.Section(s.type, s.id, bytes(d), R.write(rel, 'le'), s.flags, s.ver, s.spec, s.pad)
    out = D.write('le')
    if raw[:4] == b'CDRM': out = DW.cdrm_encode(out, 'le')
    return out, q2, old_word


def prove(raw, out, info, q2):
    A, B = DW.read(raw, 'le'), DW.read(out, 'le')
    assert len(A.sections) == len(B.sections) and A.names == B.names and A.pad == B.pad, 'file layout changed'
    k = info['section']; p = info['header']
    for j, (a, b) in enumerate(zip(A.sections, B.sections)):
        if j == k: continue
        assert (a.type, a.id, a.flags, a.ver, a.spec, a.pad, bytes(a.reloc), bytes(a.data)) == \
               (b.type, b.id, b.flags, b.ver, b.spec, b.pad, bytes(b.reloc), bytes(b.data)), 'section %d changed' % j
    a, b = A.sections[k], B.sections[k]
    assert (a.type, a.id, a.flags, a.ver, a.spec, a.pad) == (b.type, b.id, b.flags, b.ver, b.spec, b.pad), 'DTP 2 header changed'
    ad, bd = bytes(a.data), bytes(b.data)
    diff = [i for i in range(len(ad)) if ad[i] != bd[i]]
    assert all(p <= i < p + 2 or p + 4 <= i < p + 8 for i in diff), 'DTP 2 bytes changed outside count / pointer: %s' % diff[:8]
    ra, rb = R.parse(bytes(a.reloc), 'le'), R.parse(bytes(b.reloc), 'le')
    ia, ib = dict(ra.internal), dict(rb.internal)
    assert set(ia) == set(ib) and all(ia[o] == ib[o] for o in ia if o != p + 4) and ib[p + 4] == q2, 'relocations changed'
    assert (ra.external, ra.idref, ra.idref_a) == (rb.external, rb.idref, rb.idref_a), 'external / id relocations changed'
    got = pc_list(B)[3]
    assert got == info['tu'], 'list read back %s != TU %s' % (got, info['tu'])
    return len(diff), len(bd) - len(ad)


# ------------------------------------------------------------------------------------------------ proof
def proof_counts(rule):
    """base counts of one rule; 'contra' = base cases against the rule (must be 0)"""
    got = collections.Counter(contra=0)
    X = xbox_inputs()
    P = load_generalbank('pc')
    if P is None: raise OSError('PC base generalbank.drm not found (SRC pcpatch / pcbig)')
    if rule == 'inputmap':
        tu_b, rt_b = X['tu_b'], X['rt_b']
        extra = tu_only(tu_b, rt_b)
        got['TU bindings'] = len(tu_b); got['retail bindings'] = len(rt_b); got['TU only'] = len(extra)
        got['TU only set 17'] = sum(1 for b in extra if b[1] == 17)
        rest = list(tu_b)
        for b in extra: rest.remove(b)
        got['retail order kept'] = int(rest == rt_b)
        if rest != rt_b: got['contra'] += 1
        got['sources TU'] = len(X['tu_s']); got['sources retail'] = len(X['rt_s'])
        got['sources TU = retail'] = int(X['tu_s'] == X['rt_s'])
        try:
            m = pc_map(P)
        except Refused:
            got['contra'] += 1; return dict(got)
        got['PC bindings'] = m['n']; got['PC sources'] = m['n2']
        got['TU only on PC'] = sum(1 for b in extra if b in m['binds'])
        used = sorted(set(x for b in extra for x in b[2:4] if x != 0xff))
        got['sources used'] = len(used)
        got['sources used equal on PC'] = sum(1 for x in used if x < m['n2'] and x < len(X['tu_s'])
                                              and m['srcs'][x] == X['tu_s'][x])
        got['contra'] += got['sources used'] - got['sources used equal on PC']
        return dict(got)
    if rule == 'playerlist':
        tu, rt = X['tu_list'], X['rt_list']
        got['TU ids'] = len(tu); got['retail ids'] = len(rt)
        got['TU starts with retail'] = int(tu[:len(rt)] == rt)
        if tu[:len(rt)] != rt: got['contra'] += 1
        added = tu[len(rt):]
        xn, pcb = objlist(TU_LIST), objlist(PC_LIST)
        base_names = set(pcb.values())
        got['TU only'] = len(added)
        got['TU only named'] = sum(1 for i in added if i in xn)
        got['TU only kept by objlists'] = sum(1 for i in added if i in xn and xn[i] not in base_names and i > max(pcb))
        try:
            ids = pc_list(P)[3]
        except SystemExit:
            got['contra'] += 1; return dict(got)
        got['PC base ids'] = len(ids); got['PC base = retail'] = int(ids == rt)
        if ids != rt: got['contra'] += 1
        return dict(got)
    raise SystemExit('rule? %s' % rule)


def proof(rules=None, strict=True, report=None):
    res = {}; ok = True
    for r in rules or RULES:
        got = proof_counts(r)
        exp = PROOF_EXPECT.get(r)
        good = got.get('contra', 0) == 0 and (exp is None or got == exp)
        ok = ok and good and exp is not None
        res[r] = dict(got=got, expect=exp, ok=good)
        print('%-10s %s  %s%s' % (r, 'PROVEN' if good and exp is not None else ('CALIBRATE' if exp is None else 'FAILED'),
                                  got, '' if exp is None or got == exp else ' (expected %s)' % exp), flush=True)
    print('proof: %s' % ('every rule holds on the base game' if ok else 'FAILED'))
    if report:
        os.makedirs(os.path.dirname(os.path.abspath(report)), exist_ok=True)
        json.dump(res, open(report, 'w', encoding='utf-8'), indent=1)
    return 0 if ok or not strict else 1


_PROVEN = {}


def proven(rule):
    """the base proof of one rule once per process (stdout kept quiet) -> (ok, lines)"""
    if rule not in _PROVEN:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = proof([rule], True)
        _PROVEN[rule] = (rc == 0, [l[:300] for l in buf.getvalue().splitlines()])
    return _PROVEN[rule]


# ------------------------------------------------------------------------------------------------ plan / fix one file
def plan(rule, D, X, po):
    if rule == 'inputmap': return plan_inputmap(D, X)
    if rule == 'playerlist': return plan_playerlist(D, X, po, objlist(TU_LIST))
    raise SystemExit('rule? %s' % rule)


def items(rule, info):
    return len(info['add']) if rule == 'inputmap' else len(info['added'])


def fix_drm(rule, raw, X, po):
    """-> (new raw or None, info). The base proof of the rule must hold (SystemExit otherwise); Refused when the file
    is not the expected base; AssertionError when a write fails its proof (the caller keeps its file)."""
    ok, lines = proven(rule)
    if not ok: raise SystemExit('%s: base proof FAILED - %s' % (rule, ' / '.join(lines[-2:])))
    info = plan(rule, DW.read(raw, 'le'), X, po)
    if info['status'] == 'done': return None, info
    if rule == 'inputmap':
        out = apply_inputmap(raw, info)
        info['grow'] = prove_inputmap(raw, out, info)
    else:
        out, q2, old_word = apply(raw, info)
        info['diff'], info['grow'] = prove(raw, out, info, q2)
    again = plan(rule, DW.read(out, 'le'), X, po)
    assert again['status'] == 'done', 're-plan not done'
    return out, info


# ------------------------------------------------------------------------------------------------ CLI
def _generalbank(tree):
    """(relative path, file) of generalbank.drm in the trees joined with ',' (a later tree wins), or (None, None)"""
    import dtp_audit as DA
    f = sorted(DA.overlay([os.path.abspath(t) for t in tree.split(',')], {GB}).items())
    return f[-1] if f else (None, None)


def scan(tree, rules, report=None):
    """what a fix would add -> exit code (0 nothing, 1 something, 2 no generalbank / refused)"""
    rel, path = _generalbank(tree)
    if rel is None: print('scan: no %s in %s' % (GB, tree)); return 2
    X = xbox_inputs()
    po, pop = pc_objectlist(tree)
    print('%s: %s; PC object list: %s (%d ids)' % (rel, path, pop, len(po)))
    raw = open(path, 'rb').read(); D = DW.read(raw, 'le')
    out = []; todo = refused = 0
    for r in rules:
        ok, lines = proven(r)
        if not ok: print('%-10s base proof FAILED - %s' % (r, ' / '.join(lines[-2:]))); refused += 1; continue
        try:
            info = plan(r, D, X, po)
        except Refused as ex:
            print('%-10s REFUSED: %s' % (r, ex)); refused += 1
            out.append(dict(rule=r, rel=rel, status='refused', why=str(ex))); continue
        n = items(r, info); todo += n
        print('%-10s %s: %s, %d to add' % (r, rel, info['status'], n), flush=True)
        for l in info['lines']: print('    ' + l)
        out.append(dict(rule=r, rel=rel, status=info['status'], add=n, lines=info['lines']))
    print('scan: %s md5 %s, %d item(s) to add, %d rule(s) refused' % (rel, hashlib.md5(raw).hexdigest(), todo, refused))
    if report: json.dump(out, open(report, 'w', encoding='utf-8'), indent=1)
    return 2 if refused else (1 if todo else 0)


def fix_tree(tree, out_dir, rules):
    """write generalbank.drm with every rule applied to OUT_DIR/<rel> (each write proven), then re-scan it"""
    rel, path = _generalbank(tree)
    if rel is None: print('fix: no %s in %s' % (GB, tree)); return 2
    X = xbox_inputs()
    po, pop = pc_objectlist(tree)
    print('%s: %s; PC object list: %s (%d ids)' % (rel, path, pop, len(po)))
    raw = cur = open(path, 'rb').read(); done = []
    try:
        for r in rules:
            new, info = fix_drm(r, cur, X, po)
            for l in info['lines']: print('    %s: %s' % (r, l))
            if new is None: print('%-10s nothing to add' % r); continue
            cur = new; done.append((r, items(r, info), info['grow']))
            print('%-10s added %d, section +%d bytes, proof ok' % (r, items(r, info), info['grow']), flush=True)
    except Refused as ex:
        print('REFUSED: %s - not written' % ex); return 2
    except AssertionError as ex:
        print('proof failed (%s) - not written' % ex); return 1
    if not done: print('fix: nothing to add, nothing written'); return 0
    dst = os.path.join(out_dir, rel)
    os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
    open(dst, 'wb').write(cur)
    assert open(dst, 'rb').read() == cur
    left = 0
    D = DW.read(open(dst, 'rb').read(), 'le')
    for r in rules:
        info = plan(r, D, X, po)
        left += items(r, info)
        if info['status'] != 'done': print('RE-SCAN %s: %s %d left' % (rel, r, items(r, info)))
    print('fix: wrote %s (%s), md5 %s (before %s), re-scan %d left' % (
        dst, ', '.join('%s %d' % (r, n) for r, n, g in done), hashlib.md5(cur).hexdigest(), hashlib.md5(raw).hexdigest(),
        left))
    return 1 if left else 0


def opt(a, key):
    if key not in a: return None
    k = a.index(key); v = a[k + 1]; del a[k:k + 2]
    return v


def main(argv):
    a = list(argv)
    rules = (opt(a, '--rules') or ','.join(RULES)).split(',')
    rep = opt(a, '--report')
    if any(r not in RULES for r in rules): print(__doc__); return 2
    if a == ['proof']:
        try:
            return proof(rules, True, rep)
        except OSError as ex:
            print('proof: an input is not readable (%s) - see "Inputs" in the module help' % ex); return 1
    if len(a) == 3 and a[0] == 'fix' and \
            os.path.abspath(a[2]) in [os.path.abspath(p) for p in a[1].split(',')]:
        print('OUT_DIR must not be the input tree'); return 2
    try:
        if len(a) == 2 and a[0] == 'scan': return scan(a[1], rules, rep)
        if len(a) == 3 and a[0] == 'fix': return fix_tree(a[1], a[2], rules)
    except OSError as ex:
        print('%s: an input is not readable (%s) - see "Inputs" in the module help' % (a[0], ex)); return 2
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
