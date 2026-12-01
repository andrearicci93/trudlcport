"""Object markup poly lines (ledge lines, edges, rings) of converted DLC object DRMs: every word checked / fixed
against the decoded Xbox original, the rule proven on the base game (Eidos' own Xbox -> PC conversion). First found on
the upper goo ring of the DLC 2 goo room (the ledge ended at the ring seam, the last piece slanted).

Layout: an object DTP holds its markup array at +0x54 (u32 count) / +0x58 (relocated
pointer, records of 0x5c bytes); record +0x58 = relocated pointer to its poly line {+0x00 s32 point count, +0x04 ..
+0x0c zero, +0x10 points of 16 bytes {f32 x, y, z, w}}.
Rule (proven on the base game's Xbox -> PC pairs by `proof`, 0 words may change):
  P1 every word of the poly line (count, header words, all point words) is a u32 = the Xbox word byte-reversed
The records themselves are not ruled here: their +0x2c markup id is remapped on the PC (base: 267 records with another
id). Only arrays that look like markup are walked: every record +0x28 = 0, +0x32 in {0, 1}, type char +0x33 in
1 .. 23; a poly line needs count 1 .. 4096, head words +4 .. +0xc zero and finite point floats (|v| < 1e6) on the Xbox
side (the fx particle / chunkdoll data of some object DTPs has a pointer at +0x58 too).
A word is only rewritten when the PC word is a byte permutation of the wanted word (a re-authored value is never
touched; it is logged OTHER and fails the check). Xbox / PC sections are paired by position in the DRM (the converter
keeps the section order) with the same type, size, markup array offset and poly pointers; else NOT PAIRED.

Cause: the converter (tools/dlc_generic._convert_drm route 'convert' -> generic_type0.convert_section0) types a
DLC-new object DTP word by the learned type-7 table. Poly-line words lie in a region labelled by the record +0x58 path;
where no base poly line reached that offset (f >= 0x180 = point 23 on), the label / shape keys are missing and the
coarse key ('C', root, last path component 88, f) of any +0x58-pointer region answers - at f 0x180 / 0x18c / 0x198 /
0x19c with 'id16a:2' (u16 pair). dlc2_uo_gooconverter DTP 22645 poly 0 (markup 2207, 25 points): +0x938 (point 24 z)
3273.258 -> 4c452294 = -0.0 (ring seam, the ledge ends askew).

Xbox original: tools/convert_dlc.raw_dlc over the DLC packs (the pack choice of
tools/soundplex_sequence_fix.xbox_candidates), archive name = the path below the given folder (sub folders such as
cinstream kept), then the names of soundplex_sequence_fix.rel_names; with several candidates the copy that pairs the
most type-7 sections wins, the first on a tie.

Modes (from the repository root; read-only except `fix`):
  python -I tools/markup_poly_fix.py scan LIST_OR_DIR [--pack PACK] [--verbose]
        every DRM in a folder / list file / single .drm (several joined with ','; later name wins): exit 1 when any
        word is wrong / other / not paired (the gate), 2 when a file cannot be read or no DRM found its Xbox original
        (check the pack paths)
  python -I tools/markup_poly_fix.py fix LIST_OR_DIR OUTDIR [NAME ...] [--pack PACK]
        writes only the DRMs with wrong words to OUTDIR and proves each (only the planned words differ, headers /
        relocations / names identical, re-check 0); exit 1 when a written file still has a wrong word
  python -I tools/markup_poly_fix.py proof [--lists DIR] [--verbose]
        P1 on the REAL PC bytes of every base object DTP with a markup array (Xbox TU / layer1 / layer2 against PC
        patch / bigfile, tools/chunkdoll_record_fix.load_named; names from DIR/pc_objectlist.txt, default
        tools/objlists.LISTS): exit 0 only when 0 words would change and at least one pair was read
Library: fix_drm(XD, raw) -> (new raw or None, changes, others, notes); proven() -> (ok, lines) (proof once per
process).
"""
import sys, os, struct, collections, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_write as DW
import drm_reloc as R

STRIDE = 0x5c
MAX_POINTS = 4096
MAX_RECORDS = 1000
MAX_TYPE = 23                 # markup type chars 1 .. 23 (22 / 23 = TU types)
PERMS = ((3, 2, 1, 0), (1, 0, 3, 2), (0, 1, 2, 3), (0, 1, 3, 2), (1, 0, 2, 3))
PC_ORDER = ('pcpatch', 'pcbig')
XBOX_ORDER = ('tu', 'xbase', 'xbase2')
STATS = collections.Counter()   # compared object DTPs / poly lines / words (plan_section, this process)


def informative(xw):
    """the five byte orders of the word give more than one value (zeros / palindromes prove nothing)"""
    return len({bytes(xw[i] for i in p) for p in PERMS}) > 1


def reloc_info(reloc, e):
    r = R.parse(bytes(reloc), e)
    return dict(r.internal), set(o for o, _ in r.internal) | set(o for _, o, _ in r.external) | set(r.id_offsets())


def walk(d, e, intern):
    """object markup of one section: (records offset, [(record offset, poly offset or None, count or None)]) or None"""
    E = '>' if e == 'be' else '<'
    if len(d) < 0x5c: return None
    n = struct.unpack_from(E + 'I', d, 0x54)[0]; ro = intern.get(0x58)
    if ro is None or not 1 <= n <= MAX_RECORDS or ro + n * STRIDE > len(d): return None
    if not all(struct.unpack_from(E + 'I', d, ro + k * STRIDE + 0x28)[0] == 0 for k in range(n)): return None
    if not all(1 <= d[ro + k * STRIDE + 0x33] <= MAX_TYPE and d[ro + k * STRIDE + 0x32] in (0, 1) for k in range(n)):
        return None
    out = []
    for k in range(n):
        r = ro + k * STRIDE; po = intern.get(r + 0x58); cnt = None
        if po is not None and po + 0x10 <= len(d):
            c = struct.unpack_from(E + 'i', d, po)[0]
            if 1 <= c <= MAX_POINTS and po + 0x10 + 16 * c <= len(d) and is_poly(d, E, po, c): cnt = c
        if po is not None and cnt is None and e == 'be': return None   # a pointer to something else: no markup array
        out.append((r, po, cnt))
    return ro, out


def is_poly(d, E, po, cnt):
    """poly line shape: head words +4 .. +0xc zero, every point word a finite float below 1e6 in magnitude"""
    if any(struct.unpack_from(E + 'I', d, po + h)[0] for h in (4, 8, 12)): return False
    for v in struct.unpack_from(E + '%df' % (4 * cnt), d, po + 0x10):
        if v != v or abs(v) >= 1e6: return False
    return True


def plan_section(xd, xreloc, pd, preloc):
    """compare one Xbox / PC section pair: (status, rows) - status 'ok' / 'none' (no markup) / 'NOT PAIRED: why';
    rows [(offset, what, xbox word, pc word, wanted word, verdict ok / wrong / other)]"""
    xi, xrel = reloc_info(xreloc, 'be'); pi, prel = reloc_info(preloc, 'le')
    xw = walk(xd, 'be', xi)
    if xw is None or all(po is None for _, po, _ in xw[1]): return 'none', []    # no poly line: nothing to rule
    if len(xd) != len(pd): return 'NOT PAIRED: size Xbox %d PC %d' % (len(xd), len(pd)), []
    pw = walk(pd, 'le', pi)
    if pw is None or pw[0] != xw[0] or [(r, po) for r, po, _ in pw[1]] != [(r, po) for r, po, _ in xw[1]]:
        return 'NOT PAIRED: markup array / poly pointers differ', []
    words = {}
    for k, (r, po, cnt) in enumerate(xw[1]):
        if po is None: continue
        if cnt is None: return 'NOT PAIRED: record %d poly +0x%x is no poly line' % (k, po), []
        for w in range(po, po + 0x10 + 16 * cnt, 4):
            f = w - po
            what = 'poly %d %s' % (k, 'head +0x%x' % f if f < 0x10 else 'point %d %s' % ((f - 0x10) // 16, 'xyzw'[(f % 16) // 4]))
            words.setdefault(w, (what, xd[w:w + 4][::-1]))
    STATS['dtps'] += 1; STATS['polys'] += sum(1 for _, po, _ in xw[1] if po is not None)
    STATS['words'] += sum(1 for o in words if o not in xrel and o not in prel)
    rows = []
    for o in sorted(words):
        if o in xrel or o in prel: continue
        what, want = words[o]; x4 = xd[o:o + 4]; p4 = pd[o:o + 4]
        if p4 == want: v = 'ok'
        elif sorted(p4) == sorted(want): v = 'wrong'
        else: v = 'other'
        rows.append((o, what, x4, p4, want, v))
    return 'ok', rows


def pair_sections(XS, PS):
    """[(xbox index, pc index)] by position (same type and size), else the single Xbox type-7 section of the same id"""
    out = []
    for i, p in enumerate(PS):
        if p.type != 7: continue
        if i < len(XS) and XS[i].type == 7 and len(XS[i].data) == len(p.data): out.append((i, i)); continue
        c = [j for j, x in enumerate(XS) if x.type == 7 and x.id == p.id]
        if len(c) == 1: out.append((c[0], i))
    return out


def check_drm(XD, PD):
    """[(sid, offset, what, x4, p4, want, verdict, pc section index)] of the wrong / other words, [notes] (NOT PAIRED
    sections)"""
    bad, notes = [], []
    for xi, pi in pair_sections(XD.sections, PD.sections):
        xs, ps = XD.sections[xi], PD.sections[pi]
        st, rows = plan_section(bytes(xs.data), xs.reloc, bytes(ps.data), ps.reloc)
        if st.startswith('NOT PAIRED'):
            notes.append('DTP %d: %s' % (ps.id, st)); continue
        bad += [(ps.id,) + r + (pi,) for r in rows if r[5] != 'ok']
    # a PC section with markup that found no Xbox partner at all
    paired = {pi for _, pi in pair_sections(XD.sections, PD.sections)}
    for i, ps in enumerate(PD.sections):
        if ps.type == 7 and i not in paired and walk(bytes(ps.data), 'le', reloc_info(ps.reloc, 'le')[0]) is not None:
            notes.append('DTP %d: NOT PAIRED: no Xbox section' % ps.id)
    return bad, notes


def fix_drm(XD, cur):
    """pipeline form: XD = drm_write.read(Xbox raw, 'be'), cur = PC raw bytes -> (new raw or None, changes, others,
    notes); changes / others = [(sid, offset, what, x4, p4, want, verdict, pc section index)]. Proof: only the planned
    words differ, section headers / relocations / names identical, re-check 0 wrong (AssertionError otherwise)"""
    D = DW.read(cur, 'le')
    bad, notes = check_drm(XD, D)
    changes = [b for b in bad if b[6] == 'wrong']; others = [b for b in bad if b[6] == 'other']
    if not changes: return None, [], others, notes
    plan = collections.defaultdict(list)
    for c in changes: plan[c[7]].append((c[1], c[5]))
    for i, lst in plan.items():
        d = bytearray(D.sections[i].data)
        for o, want in lst: d[o:o + 4] = want
        D.sections[i].data = bytes(d)
    new = D.write('le')
    if cur[:4] == b'CDRM': new = DW.cdrm_encode(new, 'le')
    A = DW.read(cur, 'le'); B = DW.read(new, 'le')
    assert len(A.sections) == len(B.sections) and A.names == B.names, 'section list / names differ'
    want = set((i, o) for i, lst in plan.items() for o, _ in lst); n = 0
    for i, (a, b) in enumerate(zip(A.sections, B.sections)):
        assert (a.type, a.id, bytes(a.reloc), len(a.data)) == (b.type, b.id, bytes(b.reloc), len(b.data)), \
            'section %d header / relocations differ' % i
        for o in range(0, len(a.data) - 3, 4):
            if a.data[o:o + 4] != b.data[o:o + 4]:
                assert (i, o) in want, 'unplanned change section %d +0x%x' % (i, o); n += 1
    assert n == len(want), 'changed words %d != planned %d' % (n, len(want))
    again, _ = check_drm(XD, B)
    assert not [b for b in again if b[6] == 'wrong'], 're-check: wrong words left'
    return new, changes, others, notes


# ---------------------------------------------------------------- base proof
def _xbox_partner(xsecs, pd, pi_, n, ro):
    """Xbox type-7 section of the same size whose markup array lies at the same offset with the same count"""
    c = []
    for x in xsecs:
        if x.type != 7 or not x.data or len(x.data) != len(pd): continue
        xi, _ = reloc_info(x.reloc, 'be')
        if xi.get(0x58) == ro and struct.unpack_from('>I', bytes(x.data), 0x54)[0] == n: c.append(x)
    same = [x for x in c if x.id == pi_]
    return same[0] if len(same) == 1 else (c[0] if len(c) == 1 else None)


def base_names(lists=None):
    import objlists as OL
    path = os.path.join(lists or OL.LISTS, 'pc_objectlist.txt')
    if not os.path.isfile(path): raise SystemExit('proof: object list not found: %s (set --lists)' % path)
    return sorted(set(v for v in OL.read_objectlist(open(path, 'rb').read()).values() if v))


def proof(lists=None, verbose=False):
    """P1 on the REAL PC bytes of every base object DTP with a markup array: must change 0 words, 0 other"""
    import chunkdoll_record_fix as CR
    st = collections.Counter(); objs = polys = pts = 0; unpaired = []; bad = []; no_pc = 0
    for nm in base_names(lists):
        PD, _ = CR.load_named(nm, PC_ORDER, 'le')
        if PD is None: no_pc += 1; continue
        cand = []
        for s in PD.sections:
            if s.type != 7 or not s.data: continue
            pi, _ = reloc_info(s.reloc, 'le')
            w = walk(bytes(s.data), 'le', pi)
            if w is not None: cand.append((s, w))
        if not cand: continue
        XD, _ = CR.load_named(nm, XBOX_ORDER, 'be')
        if XD is None:
            unpaired.append('%s (no Xbox DRM)' % nm); continue
        for s, w in cand:
            xs = _xbox_partner(XD.sections, s.data, s.id, len(w[1]), w[0])
            if xs is None:
                unpaired.append('%s DTP %d' % (nm, s.id)); continue
            status, rows = plan_section(bytes(xs.data), xs.reloc, bytes(s.data), s.reloc)
            if status != 'ok':
                unpaired.append('%s DTP %d %s' % (nm, s.id, status)); continue
            objs += 1
            polys += sum(1 for _, po, _ in w[1] if po is not None)
            pts += sum(c or 0 for _, _, c in w[1])
            for o, what, x4, p4, want, v in rows:
                st['all', v] += 1
                if informative(x4): st['poly', v] += 1
                elif v != 'ok': st['poly', v] += 1
                if v != 'ok':
                    bad.append('%s DTP %d +0x%x %s: Xbox %s PC %s want %s %s' % (nm, s.id, o, what, x4.hex(),
                                                                              p4.hex(), want.hex(), v))
    print('base names without a PC DRM: %d' % no_pc)
    print('base object DTPs with a markup array, paired: %d (poly lines %d, points %d); not paired: %d' % (
        objs, polys, pts, len(unpaired)))
    for u in unpaired[:20 if not verbose else None]: print('  NOT PAIRED %s' % u)
    print('  poly words: %d (informative: ok %d, would rewrite %d, other %d)' % (
        sum(v for k, v in st.items() if k[0] == 'all'), st['poly', 'ok'], st['poly', 'wrong'], st['poly', 'other']))
    for b in bad[:40]: print('  CHANGE %s' % b)
    print('proof on real PC bytes of the base game: %d words would change / differ' % len(bad))
    if not objs: print('proof: no base pair read - check the archive paths in tools/locals.py SRC')
    return not bad and objs > 0


selftest = proof
_PROVEN = None


def proven():
    """proof once per process (for a pipeline step): (ok, lines)"""
    global _PROVEN
    if _PROVEN is None:
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            ok = proof()
        lines = [l for l in buf.getvalue().splitlines() if l.strip()]
        _PROVEN = (ok, [lines[-1]] + lines[:-1])
    return _PROVEN


# ---------------------------------------------------------------- files
def file_list(spec):
    """[(path, rel)]: every .drm of a folder (rel = the path below it, sub folders such as cinstream kept), of a list
    file or a single .drm (rel = the file name); several joined with ',' (a later rel wins)"""
    by = {}
    for part in spec.split(','):
        if part.lower().endswith('.drm') and os.path.isfile(part):
            items = [(part, os.path.basename(part))]
        elif os.path.isdir(part):
            items = [(os.path.join(r, f), os.path.relpath(os.path.join(r, f), part))
                     for r, _, fs in os.walk(part) for f in fs if f.lower().endswith('.drm')]
        else:
            items = [(l.strip(), os.path.basename(l.strip())) for l in open(part, encoding='utf-8-sig')
                     if l.strip().lower().endswith('.drm')]
        for p, rel in items: by[rel.replace('\\', '/').lower()] = (p, rel.replace('\\', '/'))
    return sorted(by.values(), key=lambda t: t[1].lower())


def xbox_candidates(path, rel, pack=None):
    """[(Xbox Drm, pack label)] as soundplex_sequence_fix.xbox_candidates, the archive name tried first = rel (keeps a
    sub folder such as cinstream when the tree is not below a mods folder)"""
    import convert_dlc as CD
    import soundplex_sequence_fix as SQ
    from drm import cdrm_decode
    names = [rel.replace('/', '\\')]
    names += [n for n in SQ.rel_names(path) if n not in names]
    saved = os.environ.get('TRUDLC_PACK_FIRST')
    out, packs = [], []
    try:
        for first in ([pack] if pack else [p.split('/')[-1][:-4] for p in CD.PACKS]):
            os.environ['TRUDLC_PACK_FIRST'] = first
            raw = pk = None
            for n in names:
                raw, pk = CD.raw_dlc(n)
                if raw is not None: break
            if raw is None or pk in packs: continue
            packs.append(pk)
            out.append((DW.read(cdrm_decode(raw, 'be'), 'be'), pk.split('/')[-1]))
    finally:
        if saved is None: os.environ.pop('TRUDLC_PACK_FIRST', None)
        else: os.environ['TRUDLC_PACK_FIRST'] = saved
    return out


def xbox_original(path, rel, D, pack=None):
    """-> (Xbox Drm or None, pack label): the candidate pairing the most type-7 sections, the first on a tie"""
    best = None
    for XD, pk in xbox_candidates(path, rel, pack):
        n = len(pair_sections(XD.sections, D.sections))
        if best is None or n > best[0]: best = (n, XD, pk)
    return (None, None) if best is None else (best[1], best[2])


def scan(paths, pack=None, verbose=False):
    """-> (exit code, totals)"""
    tot = collections.Counter(); sources = collections.Counter()
    for path, name in paths:
        tot['files'] += 1
        try:
            raw = open(path, 'rb').read(); D = DW.read(raw, 'le')
            XD, pk = xbox_original(path, name, D, pack)
        except (OSError, ValueError, struct.error) as ex:
            print('%s: cannot read (%s)' % (path, ex)); tot['unreadable'] += 1; continue
        if XD is None:
            tot['no Xbox source'] += 1
            if verbose: print('%s: no Xbox source' % name)
            continue
        tot['with an Xbox original'] += 1; sources[pk] += 1
        bad, notes = check_drm(XD, D)
        for n in notes: print('%s: %s' % (name, n))
        tot['not paired'] += len(notes)
        for sid, o, what, x4, p4, want, v, _ in bad:
            print('%s DTP %d +0x%x %s: Xbox %s PC %s -> %s %s' % (name, sid, o, what, x4.hex(), p4.hex(), want.hex(),
                                                                  'WRONG' if v == 'wrong' else 'OTHER (left)'))
        w = sum(1 for b in bad if b[6] == 'wrong')
        tot['wrong words'] += w; tot['other words'] += len(bad) - w
        tot['DRMs with wrong words'] += 1 if w else 0
    print('compared: %d object DTPs, %d poly lines, %d words' % (STATS['dtps'], STATS['polys'], STATS['words']))
    print('Xbox source packs: %s' % dict(sources))
    print('TOTAL %s' % dict(tot))
    if tot['unreadable'] or (tot['files'] and not tot['with an Xbox original']):
        print('scan: %d file(s) not read, %d of %d DRM(s) found their Xbox original - check the pack paths in '
              'tools/convert_dlc.py (R, PACKS)' % (tot['unreadable'], tot['with an Xbox original'], tot['files']))
        return 2, tot
    fail = tot['wrong words'] or tot['other words'] or tot['not paired']
    print('scan: %s' % ('FAIL' if fail else 'ok'))
    return (1 if fail else 0), tot


def fix(spec, outdir, names, pack=None):
    """write the DRMs with wrong words to outdir (proven by fix_drm), check each written file again -> exit code"""
    written = still = failed = 0
    for path, name in file_list(spec):
        if names and os.path.basename(name).lower() not in names: continue
        raw = open(path, 'rb').read()
        XD, _ = xbox_original(path, name, DW.read(raw, 'le'), pack)
        if XD is None: continue
        try:
            new, changes, others, notes = fix_drm(XD, raw)
        except AssertionError as ex:
            print('%s: proof failed (%s) - not written' % (name, ex)); failed += 1; continue
        for sid, o, what, x4, p4, want, v, _ in others:
            print('%s DTP %d +0x%x %s: PC %s OTHER (left)' % (name, sid, o, what, p4.hex()))
        if new is None: continue
        for sid, o, what, x4, p4, want, v, _ in changes:
            print('%s DTP %d +0x%x %s: PC %s -> %s' % (name, sid, o, what, p4.hex(), want.hex()))
        q = os.path.join(outdir, name)
        os.makedirs(os.path.dirname(q), exist_ok=True)
        open(q, 'wb').write(new)
        written += 1
        again, _ = check_drm(XD, DW.read(open(q, 'rb').read(), 'le'))
        left = [a for a in again if a[6] == 'wrong']
        still += len(left)
        print('  written %s: %d word(s), %d bytes, md5 %s (before %s), check again: %d wrong' % (
            name, len(changes), len(new), hashlib.md5(new).hexdigest(), hashlib.md5(raw).hexdigest(), len(left)))
    print('files written: %d, still wrong: %d, proof failed: %d' % (written, still, failed))
    return 1 if still or failed else 0


def opt(a, key):
    if key in a:
        k = a.index(key); v = a[k + 1]; del a[k:k + 2]; return v
    return None


def main(a):
    a = list(a)
    if not a: print(__doc__); return 2
    pack = opt(a, '--pack'); lists = opt(a, '--lists')
    verbose = '--verbose' in a
    a = [x for x in a if x != '--verbose']
    if a[0] in ('proof', '--selftest') and len(a) == 1: return 0 if proof(lists, verbose) else 1
    if a[0] == 'scan' and len(a) == 2: return scan(file_list(a[1]), pack, verbose)[0]
    if a[0] == 'fix' and len(a) >= 3:
        if os.path.abspath(a[2]) in [os.path.abspath(p) for p in a[1].split(',')]:
            print('OUTDIR must not be the input tree'); return 2
        return fix(a[1], a[2], set(n.lower() for n in a[3:]), pack)
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
