"""Particle and light bytes: byte fields of two record kinds in converted DLC DRMs that the converter swapped as 32-bit
words. Each rule re-derives its truth from base-game Xbox / PC pairs at run time (`proof`, pinned counts), changes only
the words it plans, and proves every write (decoded DRM differs only in the planned bytes, file / section headers and
relocations identical, re-plan 0).

Rules (applied in this order by `fix`):
  objrec     particle records of an object data DTP. The object data DTP is the DTP an object section (type 11) names
             at +8 (id reference to type 7); it holds u16 [D+0x0c] records of 0x17c bytes at the internal pointer
             [D+0x10]. The emitter set-up reads byte / u16 fields of a record one by one, so a field swapped as a u32
             is read wrong (record +0x148 {u8 anim, u8, u16 spawn bits}: anim 0x41 instead of 0xff crashed the game).
             Per record word offset (0 .. 0x178, step 4) the byte class - the permutation that turns the Xbox bytes
             into the PC bytes: s32, s16, u16u8u8, u8u8u16 or raw - is calibrated on the base objects (PC object list
             ids 1..821, Xbox layer1 / layer2 against PC bigfile, first object data DTP, first copy). An offset is
             ruled when it is no relocated slot on either side and >= MIN_N informative samples (exactly one class
             fits) all give the same class. A DLC word at a ruled offset is set to class(Xbox bytes) when its PC bytes
             are another order of the same bytes; a word with other bytes is kept and counted, relocated slots are
             never touched. Every copy of the DTP in the DRM is fixed (the engine loads the first copy), paired in
             order with the Xbox copies, or all with the one Xbox copy.
  unitlight  unit light records: Level (section 0) +0x74 -> unit DTP {+0 count, +4 pointer list, +8 first record},
             records of 0xe0 bytes in a row (GetLight 0x5c03c0 = [[[unit+8]+0x74]+4][i]; the light build 0x5c6530
             takes one record). The build reads the words at FIELDS only as single bytes (movzx / cmp / test byte),
             so PC = the Xbox bytes in place. A PC word that is another order of the Xbox bytes is rewritten (WRONG);
             the colour word +0x50 also when it is no permutation (VALUE: the converter ran its first u16 through an
             id map); any other word of another value is left and counted (UNEXPECTED, scan exit 1). Records are
             paired by index, only when both sides list the same number (else NOT PAIRED, scan exit 1).

Inputs (all read with the repository's own loaders):
  base archives     tools/locals.py SRC - objrec: 'xbase' / 'xbase2' (Xbox), 'pcbig' (PC); unitlight: 'tu' /
                    'xbase' / 'xbase2' (Xbox), 'pcpatch' / 'pcbig' (PC) - read with chunkdoll_record_fix.load_named
  base names        objrec: pc_objectlist.txt of objlists.LISTS; unitlight: the Xbox file list of names.L
  DLC packs         tools/convert_dlc.py raw_dlc (R, PACKS)

Modes (from the repository root; read-only except `fix`):
  python -I tools/particle_light_bytes_fix.py proof [--rules a,b] [--report R.json]
        base proof of every rule: exit 1 when a pinned count differs or a base pair contradicts a rule
  python -I tools/particle_light_bytes_fix.py scan TREE[,TREE2] [--rules a,b] [--names a.drm,b.drm] [--report R.json]
        per DRM / rule the words a fix would change (nothing written); exit 1 when any (or an unexplained unitlight
        word), 2 when no DRM found its Xbox original (check the pack paths); several trees joined with ',' (a later
        relative name wins)
  python -I tools/particle_light_bytes_fix.py fix TREE OUT_DIR [--rules a,b] [--names a.drm,b.drm]
        the rules one after another on every DRM; changed files go to OUT_DIR/<relative path> (each write proven as
        in fix_drm), then the written files are re-scanned with the same rules; exit 1 when a re-scan still finds
        words or a write failed its proof
Library: fix_drm(rule, XD, raw) -> (new raw or None, changes [(section index, offset, old, new, section id, tag)],
  info dict(rows, kept, faults, notes)); proven(rule) -> (ok, lines) once per process.
"""
import sys, os, struct, collections, json, io, contextlib, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_reloc as R, drm_write as DW
import objlists as OL

RULES = ('objrec', 'unitlight')
PC_LIST = 'pc_objectlist.txt'
BASE_MAX = 821                              # base objects: PC object list ids 1..821
XBOX_FILES = 'Tomb Raider Underworld (Xenon).txt'
BS = chr(92)

# objrec
PERMS = {'s32': (3, 2, 1, 0), 's16': (1, 0, 3, 2), 'u16u8u8': (1, 0, 2, 3), 'u8u8u16': (0, 1, 3, 2), 'raw': (0, 1, 2, 3)}
REC = 0x17c
MIN_N = 20

# unitlight
ULREC = 0xe0
FIELDS = (0x50, 0x54, 0x5c, 0x6c, 0x88, 0x8c, 0x94, 0x98, 0x9c, 0xa0, 0xa4, 0xa8, 0xac, 0xb0, 0xb4, 0xd4)
VALUE_FIELDS = (0x50,)       # written even when no byte permutation (colour word, the converter's id map)

PROOF_EXPECT = {
    # 471 base objects with paired particle records (11 032 records), 27 not on both sides; 66 of the 95 record word
    # offsets ruled (52 s32, 6 s16, 3 u8u8u16, 5 raw), 328 877 informative samples, none against its offset's class
    'objrec': {'contra': 0, 'objects paired': 471, 'records': 11032, 'missing': 27, 'ruled offsets': 66,
               'ruled s32': 52, 'ruled s16': 6, 'ruled u16u8u8': 0, 'ruled u8u8u16': 3, 'ruled raw': 5,
               'informative samples': 328877},
    # 79 base units, 573 paired records, 9 168 field words: 9 167 the Xbox bytes (3 238 of them informative), 0 byte
    # permutations, 1 word of another value (re-authored on the PC: l3_caverns_start record 9 +0xd4 Xbox 01, PC 00);
    # 2 units with another record count (l1 / l6_ship_engine_hall: 7 / 6 records)
    'unitlight': {'contra': 0, 'units': 79, 'records': 573, 'field words': 9168, 'ok': 9167, 'informative': 3238,
                  'units not paired': 2, 'UNEXPECTED': 1},
}


# ------------------------------------------------------------------------------------------------ shared inputs
def objlist(name):
    return OL.read_objectlist(open(os.path.join(OL.LISTS, name), 'rb').read())


def load_base(name, xbox, rule):
    import chunkdoll_record_fix as CR
    if rule == 'objrec':
        if xbox: return CR.load_named(name, ('xbase', 'xbase2'), 'be')
        return CR.load_named(name, ('pcbig',), 'le')
    if xbox: return CR.load_named(name, ('tu', 'xbase', 'xbase2'), 'be')
    return CR.load_named(name, ('pcpatch', 'pcbig'), 'le')


# ------------------------------------------------------------------------------------------------ objrec
def perm(b, p):
    return bytes(b[i] for i in p)


def slots(reloc, e):
    r = R.parse(reloc, e) if reloc else R.Reloc()
    s = set(o for o, _ in r.internal) | set(o for _, o in r.idref) | set(o for _, o in r.idref_a)
    s |= set(src for _, src, _ in r.external)
    return s, dict(r.internal)


def objdata_dtps(secs, e, get):
    """[(dtp_id)] named at object section +8"""
    out = []
    for s in secs:
        t, d, rel, sid = get(s)
        if t != 11 or len(d) < 12:
            continue
        r = R.parse(rel, e) if rel else R.Reloc()
        if dict((o, ty) for ty, o in r.idref).get(8) == 7:
            out.append(struct.unpack_from(('>' if e == 'be' else '<') + 'I', d, 8)[0])
    return out


def records(d, e, reloc):
    sl, it = slots(reloc, e)
    if len(d) < 0x14 or 0x10 not in it:
        return None, sl
    n = struct.unpack_from(('>' if e == 'be' else '<') + 'H', d, 0x0c)[0]
    b = it[0x10]
    if b + n * REC > len(d):
        return None, sl
    return [b + k * REC for k in range(n)], sl


def od_ids(D, e):
    return objdata_dtps(D.sections, e, lambda s: (s.type, bytes(s.data), bytes(s.reloc), s.id))


def copies(D, did):
    return [s for s in D.sections if s.type == 7 and s.id == did]


def pair_copies(xc, pc):
    if not xc or not pc:
        return None
    if len(xc) == len(pc):
        return list(zip(xc, pc))
    if len(xc) == 1:
        return [(xc[0], p) for p in pc]
    return None


def rec_plan(xs, ps, rules):
    xr, xsl = records(bytes(xs.data), 'be', xs.reloc)
    pr, psl = records(bytes(ps.data), 'le', ps.reloc)
    st = collections.Counter()
    if not xr and not pr:
        return [], st
    if not xr or not pr or len(xr) != len(pr):
        return None, 'record lists differ (Xbox %s, PC %s)' % (None if xr is None else len(xr), None if pr is None else len(pr))
    xd, pd = bytes(xs.data), bytes(ps.data)
    out = []
    for k, (bx, bp) in enumerate(zip(xr, pr)):
        st['records'] += 1
        for o, (cls, n, _) in sorted(rules.items()):
            if (bx + o) in xsl or (bp + o) in psl:
                st['slot'] += 1
                continue
            xb, pb = xd[bx + o:bx + o + 4], pd[bp + o:bp + o + 4]
            want = perm(xb, PERMS[cls])
            st['words'] += 1
            if pb == want:
                continue
            if sorted(pb) != sorted(xb):
                st['kept_other'] += 1
                continue
            how = [c for c in PERMS if perm(xb, PERMS[c]) == pb]
            st['wrote_' + (how[0] if how else 'other')] += 1
            out.append((bp + o, pb, want, 'rec %d +0x%03x %s (Xbox %s, converter %s)' % (
                k, o, cls, xb.hex(), how[0] if how else 'other')))
    return out, st


def objrec_calibrate():
    """(rules {offset: (class, informative samples, samples no class fits)}, counts) from the base object pairs"""
    stat = collections.defaultdict(collections.Counter)
    got = collections.Counter(contra=0)
    po = objlist(PC_LIST)
    for pid in sorted(i for i in po if i <= BASE_MAX):
        try:
            XD, _ = load_base(po[pid], True, 'objrec')
            PD, _ = load_base(po[pid], False, 'objrec')
        except Exception:
            got['not readable'] += 1
            continue
        if XD is None or PD is None:
            got['missing'] += 1
            continue
        xi, pi = od_ids(XD, 'be'), od_ids(PD, 'le')
        if not xi or not pi:
            continue
        xc, pc = copies(XD, xi[0]), copies(PD, pi[0])
        if not xc or not pc:
            continue
        xd, pd = bytes(xc[0].data), bytes(pc[0].data)
        xr, xsl = records(xd, 'be', bytes(xc[0].reloc))
        pr, psl = records(pd, 'le', bytes(pc[0].reloc))
        if not xr or not pr or len(xr) != len(pr):
            continue
        got['objects paired'] += 1
        got['records'] += len(xr)
        for bx, bp in zip(xr, pr):
            for o in range(0, REC - 3, 4):
                if (bx + o) in xsl or (bp + o) in psl:
                    stat[o]['ptr'] += 1
                    continue
                xb, pb = xd[bx + o:bx + o + 4], pd[bp + o:bp + o + 4]
                fit = [k for k, p in PERMS.items() if perm(xb, p) == pb]
                stat[o][fit[0] if len(fit) == 1 else ('amb' if fit else 'none')] += 1
    rules = {}
    for o in sorted(stat):
        c = stat[o]
        inf = {k: v for k, v in c.items() if k in PERMS}
        tot = sum(inf.values())
        best = max(inf, key=inf.get) if inf else None
        if best and tot >= MIN_N and inf[best] == tot and c['ptr'] == 0:
            rules[o] = (best, tot, c['none'])
    got['ruled offsets'] = len(rules)
    for cls in PERMS:
        got['ruled ' + cls] = sum(1 for v in rules.values() if v[0] == cls)
    got['informative samples'] = sum(v[1] for v in rules.values())
    return rules, dict(got)


_OBJREC = None


def objrec_rules():
    global _OBJREC
    if _OBJREC is None: _OBJREC = objrec_calibrate()
    return _OBJREC[0]


def plan_objrec(XD, PD):
    rows, notes = [], []
    kept = 0
    rules = objrec_rules()
    idx = {id(s): k for k, s in enumerate(PD.sections)}
    for did in sorted(set(od_ids(PD, 'le')) & set(od_ids(XD, 'be'))):
        pairs = pair_copies(copies(XD, did), copies(PD, did))
        if pairs is None:
            notes.append('DTP %d: copies Xbox %d / PC %d cannot be paired - skipped' % (
                did, len(copies(XD, did)), len(copies(PD, did))))
            continue
        for c, (xs, ps) in enumerate(pairs):
            k = idx[id(ps)]
            plan, st = rec_plan(xs, ps, rules)
            if plan is None:
                notes.append('DTP %d copy %d (section %d): %s' % (did, c, k, st))
                continue
            kept += st['kept_other']
            for off, old, new, note in plan:
                rows.append((k, off, old, new, 'objrec DTP %d copy %d %s' % (did, c, note)))
    return rows, kept, 0, notes


# ------------------------------------------------------------------------------------------------ unitlight
def _rels(D, e):
    out = []
    for s in D.sections:
        r = R.parse(bytes(s.reloc), e)
        out.append((dict(r.internal), {o: (xi, t) for xi, o, t in r.external}))
    return out


def records_of(D, e):
    """[(k, section index, record offset)] of the unit light records, None when the DRM has no such list"""
    f = '>' if e == 'be' else '<'
    if not D.sections or len(D.sections[0].data) < 0x78: return None
    rel = _rels(D, e)
    t = rel[0][1].get(0x74)
    if t is None and 0x74 in rel[0][0]: t = (0, rel[0][0][0x74])
    if t is None or t[0] >= len(D.sections): return None
    si, d0 = t
    dd = bytes(D.sections[si].data); it = rel[si][0]
    if d0 + 0xc > len(dd): return None
    n = struct.unpack_from(f + 'I', dd, d0)[0]
    L = it.get(d0 + 4); first = it.get(d0 + 8)
    if not n or n > 20000 or L is None or first is None: return None
    recs = [it.get(L + 4 * k) for k in range(n)]
    if not all(r == first + ULREC * k for k, r in enumerate(recs)) or first + ULREC * n > len(dd): return None
    return [(k, si, r) for k, r in enumerate(recs)]


def _perm(a, b):
    return sorted(a) == sorted(b)


def light_rows(XD, PD):
    """(rows [(k, pc section, word offset, field, xbox bytes, pc bytes, verdict)], note); verdict ok / WRONG (byte
    permutation) / VALUE (colour word +0x50, no permutation, written) / UNEXPECTED (left)"""
    xr = records_of(XD, 'be'); pr = records_of(PD, 'le')
    if pr is None: return [], None
    if xr is None or len(xr) != len(pr):
        return [], 'NOT PAIRED (records Xbox %s, PC %d)' % (None if xr is None else len(xr), len(pr))
    rows = []
    for (k, xs, xo), (_, ps, po) in zip(xr, pr):
        xd = XD.sections[xs].data; pd = PD.sections[ps].data
        for fo in FIELDS:
            xw = bytes(xd[xo + fo:xo + fo + 4]); pw = bytes(pd[po + fo:po + fo + 4])
            if pw == xw: v = 'ok'
            elif _perm(pw, xw): v = 'WRONG'
            elif fo in VALUE_FIELDS: v = 'VALUE'
            else: v = 'UNEXPECTED'
            rows.append((k, ps, po + fo, fo, xw, pw, v))
    return rows, None


def plan_unitlight(XD, PD):
    rows, notes = [], []
    lr, note = light_rows(XD, PD)
    if note: notes.append(note)
    bad = [r for r in lr if r[6] == 'UNEXPECTED']
    for k, si, o, fo, xw, pw, v in lr:
        if v in ('WRONG', 'VALUE'):
            rows.append((si, o, pw, xw, 'unitlight record %d field +0x%02x %s' % (k, fo, v)))
    for k, si, o, fo, xw, pw, v in bad:
        notes.append('UNEXPECTED record %d field +0x%02x: PC %s, Xbox %s (left)' % (k, fo, pw.hex(), xw.hex()))
    return rows, len(bad), len(bad) + (1 if note else 0), notes


def _informative(w):
    """a word proves the byte order only when it differs from its u32- and u16-pair-swapped forms"""
    return w != w[::-1] and w != bytes(w[i] for i in (1, 0, 3, 2))


def unitlight_counts():
    """base proof counts: every paired base unit record field = the Xbox bytes"""
    import names as NM
    xn = NM.load(NM.L + XBOX_FILES)
    names = sorted(set(v[len('xenon-w' + BS):] for v in xn.values()
                       if v.lower().startswith('xenon-w' + BS) and v.lower().endswith('.drm')))
    got = collections.Counter(contra=0)
    for nm in names:
        try:
            XD, _ = load_base(nm, True, 'unitlight')
            if XD is None: continue
            PD, _ = load_base(nm, False, 'unitlight')
            if PD is None: continue
        except Exception:
            continue
        rows, note = light_rows(XD, PD)
        if note: got['units not paired'] += 1; continue
        if not rows: continue
        got['units'] += 1; got['records'] += len(set(r[0] for r in rows))
        for k, si, o, fo, xw, pw, v in rows:
            got['field words'] += 1
            got[v] += 1
            if _informative(xw): got['informative'] += 1
    # the rule: no byte permutation and no colour word of another value on the PC side (contra); words of another
    # value in the other fields are re-authored content (pinned, never written)
    got['contra'] = got['WRONG'] + got['VALUE']
    return dict(got)


# ------------------------------------------------------------------------------------------------ proof
def proof_counts(rule):
    if rule == 'objrec': return objrec_calibrate()[1]
    if rule == 'unitlight': return unitlight_counts()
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
def plan(rule, XD, PD):
    """-> dict(rows=[(PC section index, offset, PC word, wanted word, tag)], kept=words left with other bytes,
    faults=unexplained cases (unitlight UNEXPECTED / NOT PAIRED), notes=[...])"""
    if rule == 'objrec': rows, kept, faults, notes = plan_objrec(XD, PD)
    elif rule == 'unitlight': rows, kept, faults, notes = plan_unitlight(XD, PD)
    else: raise SystemExit('rule? %s' % rule)
    return dict(rows=rows, kept=kept, faults=faults, notes=notes)


def fix_drm(rule, XD, raw):
    """-> (new raw or None, changes [(k, offset, old, new, section id, tag)], info). The base proof of the rule must hold
    (SystemExit otherwise). Proven write: decoded bytes differ only in the planned bytes, headers / relocations / names
    identical, re-plan 0 rows - AssertionError otherwise (the caller keeps its DRM)."""
    ok, lines = proven(rule)
    if not ok: raise SystemExit('%s: base proof FAILED - %s' % (rule, ' / '.join(lines[-2:])))
    PD = DW.read(raw, 'le')
    info = plan(rule, XD, PD)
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
    again = plan(rule, XD, D1)
    assert not again['rows'], 're-plan %d rows' % len(again['rows'])
    return out, changes, info


# ------------------------------------------------------------------------------------------------ CLI
def _xbox_source(rel):
    """decoded Xbox Drm of a converted DRM by its relative name (sub folder kept first, then the bare name), or None
    (also when the packs cannot be read: the message names the error)"""
    from convert_dlc import raw_dlc
    from drm import cdrm_decode
    try:
        xr, src = raw_dlc(rel.replace('/', BS))
        if xr is None: xr, src = raw_dlc(os.path.basename(rel))
    except (OSError, ValueError, struct.error) as ex:
        print('%s: DLC packs not readable (%s)' % (rel, ex)); return None
    if xr is None: return None
    return DW.read(cdrm_decode(xr, 'be'), 'be')


def _tree_files(tree, names=None):
    """{relative path: file} of every .drm below the trees joined with ',' (a later tree wins)"""
    import dtp_audit as DA
    return sorted(DA.overlay([os.path.abspath(t) for t in tree.split(',')], names).items())


def _fix_one(XD, raw, rules):
    """the rules one after another on one DRM -> (final raw or None, [(rule, changes)])"""
    cur, done = raw, []
    for r in rules:
        new, ch, info = fix_drm(r, XD, cur)
        if ch:
            cur = new
            done.append((r, ch))
    return (cur if done else None), done


def scan(tree, rules, names=None, report=None):
    """per DRM / rule the words a fix would change -> exit code (0 none, 1 words or unexplained words, 2 no DRM found its
    Xbox original)"""
    tot = collections.Counter(); drms = collections.Counter(); kept = collections.Counter()
    faults = collections.Counter(); out = []
    files = found = 0
    for rel, path in _tree_files(tree, names):
        files += 1
        XD = _xbox_source(rel)
        if XD is None: print('%s: no Xbox original' % rel); continue
        found += 1
        raw = open(path, 'rb').read()
        for r in rules:
            new, ch, info = fix_drm(r, XD, raw)
            tot[r] += len(ch); drms[r] += 1 if ch else 0; kept[r] += info['kept']; faults[r] += info['faults']
            if not (ch or info['kept'] or info['notes']): continue
            print('%-10s %-55s %d words, %d kept%s' % (
                r, rel, len(ch), info['kept'], ('; ' + '; '.join(info['notes'])) if info['notes'] else ''), flush=True)
            for c in ch: print('    %s +%#x %s -> %s' % (c[5], c[1], c[2].hex(), c[3].hex()))
            out.append(dict(rule=r, rel=rel, words=len(ch), kept=info['kept'], faults=info['faults'], notes=info['notes'],
                            changes=['%d +%#x %s -> %s' % (c[4], c[1], c[2].hex(), c[3].hex()) for c in ch]))
    for r in rules:
        print('rule %-10s %d words in %d DRMs, %d kept, %d unexplained' % (r, tot[r], drms[r], kept[r], faults[r]))
    print('scan: %d DRMs, %d with an Xbox original, %d words to fix, %d unexplained' % (
        files, found, sum(tot.values()), sum(faults.values())))
    if report: json.dump(out, open(report, 'w', encoding='utf-8'), indent=1)
    if not found:
        print('scan: no DRM found its Xbox original - check the pack paths in tools/convert_dlc.py (R, PACKS)')
        return 2
    return 1 if sum(tot.values()) or sum(faults.values()) else 0


def fix_tree(tree, out_dir, rules, names=None):
    """write every DRM of TREE that a rule changes to OUT_DIR/<rel> (each write proven by fix_drm), then re-scan the
    written files with all rules: exit 0 = every written file plans 0 words, 1 = a re-scan found words or a proof
    failed"""
    tot = collections.Counter(); written = []; failed = 0
    for rel, path in _tree_files(tree, names):
        XD = _xbox_source(rel)
        if XD is None: continue
        raw = open(path, 'rb').read()
        try:
            new, done = _fix_one(XD, raw, rules)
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
        again, done = _fix_one(_xbox_source(rel), open(dst, 'rb').read(), rules)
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
        if len(a) == 2 and a[0] == 'scan': return scan(a[1], rules, names, rep)
        if len(a) == 3 and a[0] == 'fix': return fix_tree(a[1], a[2], rules, names)
    except OSError as ex:
        print('%s: an input is not readable (%s) - see "Inputs" in the module help' % (a[0], ex)); return 2
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
