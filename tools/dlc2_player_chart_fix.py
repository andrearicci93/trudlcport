"""DLC 2 player chart (doppelganger_casual): words of the converted object chart DTP that differ from the Xbox original
where the base game keeps them. Each rule re-derives its truth from base-game Xbox / PC pairs at run time (`proof`,
pinned counts), changes only the u16 words it plans, and proves every write (decoded DRM differs only in the planned
bytes, file / section headers and relocations identical, re-plan 0).

Rules (applied in this order by `fix`):
  ids        object child id list: the object's root DTP (type-11 section +0 = DTP id) points at +0x48 to a
             0-terminated u16 list of the objects loaded with it. PC id = the Xbox id remapped by name (base objects:
             Xbox name -> id in the PC object list; an id whose name is not in the PC list keeps its value, so the DLC
             objects >= 822 keep their Xbox id, as tools/objlists.py merges the lists). Every DRM of the tree that has
             such a list at the same offset on both sides. The PC object list is the tree's own tr8/pc-w/objectlist.txt
             (a later tree wins), else pc_objectlist.txt of objlists.LISTS; the Xbox list is dlc_pack11_objectlist.txt
             (Xbox ids 1..821 as in the base game, DLC objects 822 and up).
             Proof: every base object DRM (Xbox ids 1..821) with a list on both sides gives PC = remapped Xbox.
  translist  state records of a state chart (0x28 B: +0x00 u16 id, +0x0e u16 transition count, pointers at +0x14 /
             +0x18 / +0x1c = +0x20, +0x10 / +0x24 zero) and their u16 transition-index lists at [+0x1c]. An index
             points into the chart's transition pointer array (the longest run of pointers to transition blocks
             {u16 target, u16 kinds, u16 conditions, u16, ptr kinds, ptr conditions, u32}); the engine checks a record's
             own transitions in list order and takes the first that holds, so the order is data. PC list = the Xbox
             list, every u16 swapped on its own, when the PC DTP has the Xbox size and its transition array points to
             the same blocks slot by slot (else the DTP is skipped). Only the DTPs in TRANSLIST. The 16 record header
             bytes are only reported (kept), never written.
             Proof: base lara.drm chart (Xbox DTP 12647 / PC DTP 850): the PC inserts one transition and renumbers
             the later slots, but every list resolved through its own array keeps its order (0 lists with the same
             transitions in another order) and no PC index is out of range.
  conditions (only with --rules conditions, so step B284 stays as it was) the conditions of the transitions, in the
             player files in LARA. The Xbox and the PC transition are paired through the lists of the state records
             (same record, same place). A condition is {u16 key, u16 id, u16 value, u8 flags (bit 0 = NOT), u8}, and the
             PC record has the values of the Xbox record.
             Proof: the ten Lara files of the base game, no condition with another value.

Inputs (all produced by the repository's own tools):
  base archives     tools/locals.py SRC 'xbase' / 'xbase2' (Xbox), 'pcbig' / 'pcpatch' (PC), read with
                    chunkdoll_record_fix.load_named
  DLC packs         tools/convert_dlc.py raw_dlc (R, PACKS)
  object lists      objlists.LISTS (pc_objectlist.txt, dlc_pack11_objectlist.txt) and the tree's tr8/pc-w/objectlist.txt

Modes (from the repository root; read-only except `fix`):
  python -I tools/dlc2_player_chart_fix.py proof [--rules a,b] [--report R.json]
        base proof of every rule: exit 1 when a pinned count differs or a base pair contradicts a rule
  python -I tools/dlc2_player_chart_fix.py scan TREE[,TREE2] [--rules a,b] [--names a.drm,b.drm] [--report R.json]
        per DRM / rule the words a fix would change (nothing written); exit 1 when any, 2 when no DRM found its Xbox
        original (check the pack paths); several trees joined with ',' (a later relative name wins)
  python -I tools/dlc2_player_chart_fix.py fix TREE OUT_DIR [--rules a,b] [--names a.drm,b.drm]
        the rules one after another on every DRM; changed files go to OUT_DIR/<relative path> (each write proven as
        in fix_drm), then the written files are re-scanned with the same rules; exit 1 when a re-scan still finds words
        or a write failed its proof
Library: fix_drm(rule, XD, raw, rel, po) -> (new raw or None, changes [(section index, offset, old, new, section id,
  tag)], info dict(rows, kept, notes)); proven(rule) -> (ok, lines) once per process.
"""
import sys, os, struct, collections, json, io, contextlib, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_reloc as R, drm_write as DW
import objlists as OL

RULES = ('ids', 'translist')                # the default; 'conditions' only when asked for
EXTRA = ('conditions',)
PC_LIST = 'pc_objectlist.txt'
XBOX_LIST = 'dlc_pack11_objectlist.txt'    # Xbox ids 1..821 = the base game's, DLC objects from 822
XBOX_BASE_MAX = 821
TREE_LIST = os.path.join('tr8', 'pc-w', 'objectlist.txt')
CHILD_LIST = 0x48                           # root DTP: pointer to the child id list
TRANSLIST = {'doppelganger_casual.drm': 20212}
BASE_CHART = ('lara', 12647, 850)           # base pair of the translist proof: name, Xbox DTP, PC DTP
LARA = tuple(n + '.drm' for n in ('dlc_costume_b', 'dlc_costume_c', 'dlc_costume_e', 'dlc_costume_f', 'dlc_costume_j', 'dlc_costume_o',
                                  'lara_doppelganger', 'doppelganger_casual'))
BASE_LARA = ('lara', 'lara_casual', 'lara_bikini', 'lara_jungle_a', 'lara_jungle_b', 'lara_jungle_heavy', 'lara_snow_heavy',
             'lara_snow_light', 'lara_wetsuit_cold', 'lara_wetsuit_warm')
PROOF_EXPECT = {
    # base object DRMs (Xbox ids 1..821): 794 pairs with a child list pointer (96 lists not empty), 27 not on both sides;
    # every base child id differs between Xbox and PC, so a plain copy of the Xbox ids would be wrong in all 178
    'ids': {'contra': 0, 'missing': 27, 'pairs': 794, 'lists with ids': 96, 'ids': 178, 'ids renumbered': 178},
    # lara: the PC array has one slot more (an inserted transition), 183 lists keep the same indices, 1 013 the same
    # transitions in the same order after renumbering, 2 hold other transitions (PC content changes), 0 reordered
    'translist': {'contra': 0, 'records': 1418, 'slots Xbox': 2373, 'slots PC': 2374, 'PC index out of range': 0,
                  'lists': 1015, 'entries': 4212, 'index list equal': 183, 'order kept': 1013, 'other transitions': 2},
    # the ten Lara files: 2 064 of the 2 373 transitions are reached over the lists; one per file has another head on the PC
    'conditions': {'contra': 0, 'files': 10, 'transitions': 20640, 'other head': 10, 'conditions': 56470},
}


# ------------------------------------------------------------------------------------------------ shared inputs
def objlist(name):
    return OL.read_objectlist(open(os.path.join(OL.LISTS, name), 'rb').read())


def pc_objectlist(tree):
    """(PC object list, path): the tree's own tr8/pc-w/objectlist.txt (a later tree wins), else objlists.LISTS"""
    for t in reversed(tree.split(',')):
        p = os.path.join(os.path.abspath(t), TREE_LIST)
        if os.path.exists(p): return OL.read_objectlist(open(p, 'rb').read()), p
    p = os.path.join(OL.LISTS, PC_LIST)
    return OL.read_objectlist(open(p, 'rb').read()), p


def load_base(name, xbox):
    import chunkdoll_record_fix as CR
    if xbox: return CR.load_named(name, ('xbase2', 'xbase'), 'be')
    return CR.load_named(name, ('pcpatch', 'pcbig'), 'le')


def sec7(D, sid):
    """(index, section) of DTP sid or (None, None)"""
    for k, s in enumerate(D.sections):
        if s.type == 7 and s.id == sid: return k, s
    return None, None


# ------------------------------------------------------------------------------------------------ ids
def child_list(D, f):
    head = next(x for x in D.sections if x.type == 11)
    root = struct.unpack_from(f + 'I', head.data, 0)[0]
    s = next(x for x in D.sections if x.type == 7 and x.id == root)
    r = R.parse(bytes(s.reloc), 'be' if f == '>' else 'le')
    it = dict(r.internal)
    if 0x48 not in it:
        return s, None, []
    a = it[0x48]; ids = []
    while True:
        v = struct.unpack_from(f + 'H', s.data, a + 2 * len(ids))[0]
        if v == 0:
            break
        ids.append(v)
    return s, a, ids


def child_lists(XD, PD):
    """(PC section, Xbox list offset, Xbox ids, PC list offset, PC ids) or None (no object head / root DTP / list)"""
    try:
        xs, xa, xids = child_list(XD, '>')
        ps, pa, pids = child_list(PD, '<')
    except (StopIteration, struct.error):
        return None
    if xa is None and pa is None: return None
    return ps, xa, xids, pa, pids


def remap(xids, xo, po):
    byname = {v: k for k, v in po.items()}
    return [byname.get(xo.get(i), i) for i in xids]


def plan_ids(XD, PD, po):
    rows, kept, notes = [], [], []
    cl = child_lists(XD, PD)
    if cl is None: return rows, kept, notes
    ps, xa, xids, pa, pids = cl
    if xa != pa or len(xids) != len(pids):
        notes.append('DTP %d: child list position / length differ (Xbox +%s %d, PC +%s %d) - skipped' % (
            ps.id, '%x' % xa if xa is not None else '-', len(xids), '%x' % pa if pa is not None else '-', len(pids)))
        return rows, kept, notes
    want = remap(xids, objlist(XBOX_LIST), po)
    k = PD.sections.index(ps)
    for j, (h, w) in enumerate(zip(pids, want)):
        if h != w:
            rows.append((k, pa + 2 * j, struct.pack('<H', h), struct.pack('<H', w),
                         'ids DTP %d child %d: %d %s -> %d %s' % (ps.id, j, h, po.get(h, '?'), w, po.get(w, '?'))))
    return rows, kept, notes


# ------------------------------------------------------------------------------------------------ translist
def state_records(s, e):
    """[(offset, id, count, list_offset)] - 0x28-byte records with pointers at +0x14 / +0x18 / +0x1c / +0x20,
    +0x1c and +0x20 to the same target, +0x10 / +0x24 not pointers and zero"""
    f = '>' if e == 'be' else '<'
    d = bytes(s.data)
    it = dict(R.parse(bytes(s.reloc), e).internal)
    out = []
    for o in sorted(it):
        r = o - 0x1c
        if r < 0 or r % 4: continue
        if not all((r + k) in it for k in (0x14, 0x18, 0x1c, 0x20)): continue
        if it[r + 0x1c] != it[r + 0x20] or (r + 0x10) in it or (r + 0x24) in it: continue
        if struct.unpack_from(f + 'I', d, r + 0x10)[0] or struct.unpack_from(f + 'I', d, r + 0x24)[0]: continue
        sid, cnt = struct.unpack_from(f + 'H', d, r)[0], struct.unpack_from(f + 'H', d, r + 0xe)[0]
        out.append((r, sid, cnt, it[r + 0x1c]))
    return out


def lists(s, e, recs):
    f = '>' if e == 'be' else '<'
    d = bytes(s.data)
    return {r: list(struct.unpack_from(f + '%dH' % cnt, d, lo)) for r, sid, cnt, lo in recs if lo + 2 * cnt <= len(d)}


def transition_array(s, e):
    """(offset, slot count, internal pointers) of the chart's transition pointer array: the longest run of consecutive
    pointers whose targets carry pointers at +8 and +0xc (transition blocks); the first one on a tie"""
    it = dict(R.parse(bytes(s.reloc), e).internal)
    best, start, prev = (None, 0), None, None
    for o in sorted(it):
        ok = (it[o] + 8) in it and (it[o] + 0xc) in it
        if ok and start is not None and o == prev + 4:
            prev = o; continue
        if start is not None and (prev - start) // 4 + 1 > best[1]: best = (start, (prev - start) // 4 + 1)
        start = o if ok else None; prev = o
    if start is not None and (prev - start) // 4 + 1 > best[1]: best = (start, (prev - start) // 4 + 1)
    return best[0], best[1], it


def transition(s, e, arr, n, it, idx):
    """content of the transition at index idx: (target, kind count, condition count, word 3, kinds, conditions
    (key, id, value, NOT bit)) or None (index outside the array)"""
    if arr is None or idx >= n: return None
    a = it.get(arr + 4 * idx)
    if a is None: return None
    f = '>' if e == 'be' else '<'
    d = bytes(s.data)
    tgt, nk, nc, w3 = struct.unpack_from(f + '4H', d, a)
    kp, cp = it.get(a + 8), it.get(a + 0xc)
    kinds = tuple(struct.unpack_from(f + 'H', d, kp + 2 * j)[0] for j in range(nk)) if kp is not None and nk < 64 else ()
    conds = []
    if cp is not None:
        for j in range(min(nc, 32)):
            k, i, v = struct.unpack_from(f + '3H', d, cp + 8 * j)
            conds.append((k, i, v, d[cp + 8 * j + 6] & 1))
    return tgt, nk, nc, w3, kinds, tuple(conds)


def plan_translist(XD, PD, rel):
    rows, kept, notes = [], [], []
    sid = TRANSLIST.get(os.path.basename(rel).lower())
    if sid is None: return rows, kept, notes
    _, xs = sec7(XD, sid)
    k, ps = sec7(PD, sid)
    if xs is None or ps is None:
        notes.append('DTP %d: not on both sides - skipped' % sid); return rows, kept, notes
    if len(xs.data) != len(ps.data):
        notes.append('DTP %d: Xbox %d B / PC %d B (other layout) - skipped' % (sid, len(xs.data), len(ps.data)))
        return rows, kept, notes
    xa, xn, xit = transition_array(xs, 'be')
    pa, pn, pit = transition_array(ps, 'le')
    if xa is None or (xa, xn) != (pa, pn) or any(xit.get(xa + 4 * i) != pit.get(pa + 4 * i) for i in range(xn)):
        notes.append('DTP %d: transition array differs from the Xbox (Xbox +%s x %d, PC +%s x %d) - skipped' % (
            sid, '%x' % xa if xa is not None else '-', xn, '%x' % pa if pa is not None else '-', pn))
        return rows, kept, notes
    xr = state_records(xs, 'be')
    xl = lists(xs, 'be', xr)
    xd, pd = bytes(xs.data), bytes(ps.data)
    seen = {}
    for r, rid, cnt, lo in xr:
        if r not in xl: continue
        got = struct.unpack_from('<%dH' % cnt, pd, lo)
        for j, (h, w) in enumerate(zip(got, xl[r])):
            o = lo + 2 * j
            if h == w or o in seen: continue
            seen[o] = w
            rows.append((k, o, struct.pack('<H', h), struct.pack('<H', w),
                         'translist DTP %d state %d record +0x%05x entry %d' % (sid, rid, r, j)))
        hdr_want = struct.pack('<8H', *struct.unpack_from('>8H', xd, r))
        if pd[r:r + 16] != hdr_want:
            kept.append((k, r, pd[r:r + 16], hdr_want, 'translist DTP %d state %d record +0x%05x header' % (sid, rid, r)))
    return rows, kept, notes


# ------------------------------------------------------------------------------------------------ conditions
def paired_conditions(xs, ps):
    """([(transition on the PC, place, offset, PC bytes, wanted bytes)], transitions paired, transitions with another head) of
    two charts, or None when their state records are not the same"""
    xr, pr = state_records(xs, 'be'), state_records(ps, 'le')
    if not xr or [r[1] for r in xr] != [r[1] for r in pr]: return None
    xl, pl = lists(xs, 'be', xr), lists(ps, 'le', pr)
    xa, xn, xit = transition_array(xs, 'be')
    pa, pn, pit = transition_array(ps, 'le')
    pairs = {(i, j) for a, b in zip(xr, pr) for i, j in zip(xl.get(a[0], ()), pl.get(b[0], ())) if i < xn and j < pn}
    xd, pd = bytes(xs.data), bytes(ps.data)
    rows, other = [], 0
    for i, j in sorted(pairs, key=lambda q: q[1]):
        a, b = xit[xa + 4 * i], pit[pa + 4 * j]
        n = struct.unpack_from('>H', xd, a + 4)[0]
        if struct.unpack_from('>4H', xd, a) != struct.unpack_from('<4H', pd, b): other += 1; continue
        x, p = xit[a + 0xc], pit[b + 0xc]
        rows += [(j, k, p + 8 * k, pd[p + 8 * k:p + 8 * k + 8], struct.pack('<3H2B', *struct.unpack_from('>3H2B', xd, x + 8 * k))) for k in range(n)]
    return rows, len(pairs), other


def plan_conditions(XD, PD, rel):
    rows, kept, notes = [], [], []
    if os.path.basename(rel).lower() not in LARA: return rows, kept, notes
    try:
        xs, ps = child_list(XD, '>')[0], child_list(PD, '<')[0]
    except (StopIteration, struct.error):
        return rows, kept, ['no chart named by the object']
    got = paired_conditions(xs, ps)
    if got is None: return rows, kept, ['DTP %d: other state records than on the Xbox - skipped' % ps.id]
    k, seen = PD.sections.index(ps), set()
    for j, c, o, have, want in got[0]:
        if have == want or o in seen: continue
        seen.add(o)
        rows.append((k, o, have, want, 'conditions DTP %d transition %d condition %d' % (ps.id, j, c)))
    if got[2]: notes.append('%d of %d transitions have another head than on the Xbox' % (got[2], got[1]))
    return rows, kept, notes


# ------------------------------------------------------------------------------------------------ proof
def proof_counts(rule):
    """base-pair counts of one rule; 'contra' = base cases against the rule (must be 0)"""
    got = collections.Counter(contra=0)
    if rule == 'ids':
        xo, po = objlist(XBOX_LIST), objlist(PC_LIST)
        for xid in sorted(i for i in xo if i <= XBOX_BASE_MAX):
            XD, _ = load_base(xo[xid], True)
            PD, _ = load_base(xo[xid], False)
            if XD is None or PD is None: got['missing'] += 1; continue
            cl = child_lists(XD, PD)
            if cl is None: got['no list'] += 1; continue
            ps, xa, xids, pa, pids = cl
            got['pairs'] += 1
            if xa != pa or len(xids) != len(pids): got['contra'] += 1; continue
            want = remap(xids, xo, po)
            got['lists with ids'] += 1 if xids else 0
            got['ids'] += len(xids)
            got['ids renumbered'] += sum(1 for i, w in zip(xids, want) if i != w)
            if want != pids: got['contra'] += 1
        return dict(got)
    if rule == 'translist':
        name, xsid, psid = BASE_CHART
        XD, _ = load_base(name, True)
        PD, _ = load_base(name, False)
        xs = sec7(XD, xsid)[1] if XD is not None else None
        ps = sec7(PD, psid)[1] if PD is not None else None
        if xs is None or ps is None: got['missing'] += 1; got['contra'] += 1; return dict(got)
        xr, pr = state_records(xs, 'be'), state_records(ps, 'le')
        xl, pl = lists(xs, 'be', xr), lists(ps, 'le', pr)
        xa, xn, xit = transition_array(xs, 'be')
        pa, pn, pit = transition_array(ps, 'le')
        got['records'] = len(xr); got['slots Xbox'] = xn; got['slots PC'] = pn
        if [r[1] for r in xr] != [r[1] for r in pr]: got['contra'] += 1; return dict(got)
        got['PC index out of range'] = sum(1 for v in pl.values() for i in v if i >= pn)
        got['contra'] += got['PC index out of range']
        for (xo_, rid, cnt, lo), (po_, _, _, _) in zip(xr, pr):
            a, b = xl.get(xo_, []), pl.get(po_, [])
            if not a and not b: continue
            got['lists'] += 1; got['entries'] += len(a)
            sa = [transition(xs, 'be', xa, xn, xit, i) for i in a]
            sb = [transition(ps, 'le', pa, pn, pit, i) for i in b]
            if a == b: got['index list equal'] += 1
            if sa == sb: got['order kept'] += 1
            elif sorted(map(repr, sa)) == sorted(map(repr, sb)): got['reordered'] += 1; got['contra'] += 1
            else: got['other transitions'] += 1
        return dict(got)
    if rule == 'conditions':
        for name in BASE_LARA:
            XD, _ = load_base(name, True)
            PD, _ = load_base(name, False)
            pair = paired_conditions(child_list(XD, '>')[0], child_list(PD, '<')[0]) if XD is not None and PD is not None else None
            if pair is None: got['missing'] += 1; got['contra'] += 1; continue
            got['files'] += 1; got['transitions'] += pair[1]; got['other head'] += pair[2]; got['conditions'] += len(pair[0])
            got['contra'] += sum(have != want for _, _, _, have, want in pair[0])
        return dict(got)
    raise SystemExit('rule? %s' % rule)


def proof(rules=None, strict=True, report=None):
    res = {}; ok = True
    for r in rules or RULES:
        got = proof_counts(r)
        exp = (PROOF_EXPECT or {}).get(r)
        good = got.get('contra', 0) == 0 and (exp is None or got == exp)
        ok = ok and good and exp is not None
        res[r] = dict(got=got, expect=exp, ok=good)
        print('%-10s %s  %s%s' % (r, 'PROVEN' if good and exp is not None else ('CALIBRATE' if exp is None else 'FAILED'),
                                  got, '' if exp is None or got == exp else ' (expected %s)' % exp), flush=True)
    print('proof: %s' % ('every rule holds on the base pairs' if ok else 'FAILED'))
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


# ------------------------------------------------------------------------------------------------ plan / fix one DRM
def plan(rule, XD, PD, rel='', po=None):
    """-> dict(rows=[(PC section index, offset, PC word, wanted word, tag)], kept=[...], notes=[...])"""
    if rule == 'ids': rows, kept, notes = plan_ids(XD, PD, po if po is not None else objlist(PC_LIST))
    elif rule == 'translist': rows, kept, notes = plan_translist(XD, PD, rel)
    elif rule == 'conditions': rows, kept, notes = plan_conditions(XD, PD, rel)
    else: raise SystemExit('rule? %s' % rule)
    return dict(rows=rows, kept=kept, notes=notes)


def fix_drm(rule, XD, raw, rel='', po=None):
    """-> (new raw or None, changes [(k, offset, old, new, section id, tag)], info). The base proof of the rule must hold
    (SystemExit otherwise). Proven write: decoded bytes differ only in the planned bytes, headers / relocations / names
    identical, re-plan 0 rows - AssertionError otherwise (the caller keeps its DRM)."""
    ok, lines = proven(rule)
    if not ok: raise SystemExit('%s: base proof FAILED - %s' % (rule, ' / '.join(lines[-2:])))
    PD = DW.read(raw, 'le')
    info = plan(rule, XD, PD, rel, po)
    if not info['rows']: return None, [], info
    changes = []
    for k, o, pw, want, tag in info['rows']:
        s = PD.sections[k]; d = bytearray(s.data)
        assert bytes(d[o:o + len(pw)]) == pw
        d[o:o + len(want)] = want; s.data = bytes(d)
        changes.append((k, o, pw, want, s.id, tag))
    out = PD.write('le')
    if raw[:4] == b'CDRM': out = DW.cdrm_encode(out, 'le')
    dec0, dec1 = DW.cdrm_decode(raw, 'le'), DW.cdrm_decode(out, 'le')
    D0, D1 = DW.read(raw, 'le'), DW.read(out, 'le')
    assert D0.write('le') == bytes(dec0), 'writer not lossless'
    assert len(dec0) == len(dec1) and len(D0.sections) == len(D1.sections), 'size / section count changed'
    assert (D0.names, D0.pad, D0.ver, D0.u0, D0.u1) == (D1.names, D1.pad, D1.ver, D1.u0, D1.u1), 'file header changed'
    base = 24 + 20 * len(D0.sections) + len(D0.names) + len(D0.pad); bases = []
    for a, b in zip(D0.sections, D1.sections):
        assert (a.type, a.id, a.flags, a.ver, a.spec, a.pad, a.reloc, len(a.data)) == \
               (b.type, b.id, b.flags, b.ver, b.spec, b.pad, b.reloc, len(b.data)), 'section header / relocation changed'
        bases.append(base + len(a.reloc)); base += len(a.reloc) + len(a.data)
    planned = {bases[k] + o + j for k, o, a, b, sid, tag in changes for j in range(len(a)) if a[j] != b[j]}
    diff = {i for i in range(len(dec0)) if dec0[i] != dec1[i]}
    assert diff == planned, 'byte diff %d != planned %d' % (len(diff), len(planned))
    again = plan(rule, XD, D1, rel, po)
    assert not again['rows'], 're-plan %d rows' % len(again['rows'])
    return out, changes, info


# ------------------------------------------------------------------------------------------------ CLI
def _xbox_source(rel):
    """decoded Xbox Drm of a converted DRM by its relative name (sub folder kept first, then the bare name), or None
    (also when the packs cannot be read: the message names the error)"""
    from convert_dlc import raw_dlc
    from drm import cdrm_decode
    try:
        xr, src = raw_dlc(rel.replace('/', '\\'))
        if xr is None: xr, src = raw_dlc(os.path.basename(rel))
    except (OSError, ValueError, struct.error) as ex:
        print('%s: DLC packs not readable (%s)' % (rel, ex)); return None
    if xr is None: return None
    return DW.read(cdrm_decode(xr, 'be'), 'be')


def _tree_files(tree, names=None):
    """{relative path: file} of every .drm below the trees joined with ',' (a later tree wins)"""
    import dtp_audit as DA
    return sorted(DA.overlay([os.path.abspath(t) for t in tree.split(',')], names).items())


def _fix_one(XD, raw, rel, rules, po):
    """the rules one after another on one DRM -> (final raw or None, [(rule, changes)])"""
    cur, done = raw, []
    for r in rules:
        new, ch, info = fix_drm(r, XD, cur, rel, po)
        if ch:
            cur = new
            done.append((r, ch))
    return (cur if done else None), done


def scan(tree, rules, names=None, report=None):
    """per DRM / rule the words a fix would change -> exit code (0 none, 1 words, 2 no DRM found its Xbox original)"""
    po, pop = pc_objectlist(tree)
    print('PC object list: %s (%d ids)' % (pop, len(po)))
    tot = collections.Counter(); drms = collections.Counter(); kept = collections.Counter(); out = []
    files = found = 0
    for rel, path in _tree_files(tree, names):
        files += 1
        XD = _xbox_source(rel)
        if XD is None: print('%s: no Xbox original' % rel); continue
        found += 1
        raw = open(path, 'rb').read()
        for r in rules:
            new, ch, info = fix_drm(r, XD, raw, rel, po)
            tot[r] += len(ch); drms[r] += 1 if ch else 0; kept[r] += len(info['kept'])
            if not (ch or info['kept'] or info['notes']): continue
            print('%-10s %-55s %d words, %d kept%s' % (
                r, rel, len(ch), len(info['kept']), ('; ' + '; '.join(info['notes'])) if info['notes'] else ''), flush=True)
            for c in ch: print('    %s +%#x %s -> %s' % (c[5], c[1], c[2].hex(), c[3].hex()))
            out.append(dict(rule=r, rel=rel, words=len(ch), kept=len(info['kept']), notes=info['notes'],
                            changes=['%d +%#x %s -> %s' % (c[4], c[1], c[2].hex(), c[3].hex()) for c in ch]))
    for r in rules: print('rule %-10s %d words in %d DRMs, %d kept' % (r, tot[r], drms[r], kept[r]))
    print('scan: %d DRMs, %d with an Xbox original, %d words to fix' % (files, found, sum(tot.values())))
    if report: json.dump(out, open(report, 'w', encoding='utf-8'), indent=1)
    if not found:
        print('scan: no DRM found its Xbox original - check the pack paths in tools/convert_dlc.py (R, PACKS)')
        return 2
    return 1 if sum(tot.values()) else 0


def fix_tree(tree, out_dir, rules, names=None):
    """write every DRM of TREE that a rule changes to OUT_DIR/<rel> (each write proven by fix_drm), then re-scan the
    written files with all rules: exit 0 = every written file plans 0 words, 1 = a re-scan found words or a proof
    failed"""
    po, pop = pc_objectlist(tree)
    print('PC object list: %s (%d ids)' % (pop, len(po)))
    tot = collections.Counter(); written = []; failed = 0
    for rel, path in _tree_files(tree, names):
        XD = _xbox_source(rel)
        if XD is None: continue
        raw = open(path, 'rb').read()
        try:
            new, done = _fix_one(XD, raw, rel, rules, po)
        except AssertionError as ex:
            print('%s: proof failed (%s) - not written' % (rel, ex)); failed += 1; continue
        if new is None: continue
        dst = os.path.join(out_dir, rel)
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        open(dst, 'wb').write(new)
        written.append((rel, dst))
        for r, ch in done: tot[r] += len(ch)
        print('%-55s %s, md5 %s (before %s)' % (rel, ', '.join('%s %d' % (r, len(ch)) for r, ch in done),
                                               hashlib.md5(new).hexdigest(), hashlib.md5(raw).hexdigest()), flush=True)
    left = 0
    for rel, dst in written:
        again, done = _fix_one(_xbox_source(rel), open(dst, 'rb').read(), rel, rules, po)
        if not done: continue
        left += sum(len(ch) for r, ch in done)
        print('RE-SCAN %s: %s' % (rel, ', '.join('%s %d' % (r, len(ch)) for r, ch in done)), flush=True)
    print('fix: %d file(s) written to %s, words %s, re-scan %d word(s) left, proof failed %d' % (
        len(written), out_dir, dict(tot), left, failed))
    return 1 if left or failed else 0


def opt(a, key):
    if key not in a: return None
    k = a.index(key); v = a[k + 1]; del a[k:k + 2]
    return v


def main(argv):
    a = list(argv)
    rules = (opt(a, '--rules') or ','.join(RULES)).split(',')
    rep = opt(a, '--report')
    names = opt(a, '--names')
    names = set(names.split(',')) if names else None
    if any(r not in RULES + EXTRA for r in rules): print(__doc__); return 2
    if a == ['proof']:
        try:
            return proof(rules, True, rep)
        except OSError as ex:
            print('proof: an input is not readable (%s) - see "Inputs" in the module help' % ex); return 1
    if len(a) == 3 and a[0] == 'fix' and \
            os.path.abspath(a[2]) in [os.path.abspath(p) for p in a[1].split(',')]:
        print('OUT_DIR must not be the input tree'); return 2
    try:
        if len(a) == 2 and a[0] == 'scan': return scan(a[1], rules, names, rep)
        if len(a) == 3 and a[0] == 'fix': return fix_tree(a[1], a[2], rules, names)
    except OSError as ex:
        print('%s: an input is not readable (%s) - see "Inputs" in the module help' % (a[0], ex)); return 2
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
