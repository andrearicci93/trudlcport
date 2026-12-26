"""Data step "symplace" (2026-12-11): Symbol halves of DLC scripts that still hold a collision placeholder
(40000 + Xbox Symbol) where the base-game script pairs prove the PC Symbol.

Why: cdc::Symbol values in scripts (root name, state, prototype name, DataType userType, DataMember name) go through the
Symbol map. An Xbox Symbol without a map entry gets a guess; a guess that hits an existing PC Symbol becomes
40000 + Xbox (DlcIds.sym, "collision"). Such a value names no PC Symbol at all. The DLC 1 unit DRMs carry a copy of the
base script 72 of generalbank; in that copy the prototype names Xbox 2047 / 2048 (+0x6a40 / +0x6a5c) still read
42047 / 42048. In the base game the same script exists on both platforms: generalbank script 72 (Xbox title update /
PC patch) has the prototypes 3 / 4 at the same offsets with Xbox 2047 / 2048 and PC 2108 / 2109, so the PC names of
these two Xbox Symbols are known.

Rule (`proof`): RULE below, {Xbox Symbol: (placeholder, PC Symbol)}. Every generalbank base script pair (Xbox <-> PC,
paired by the name Symbol at +8 through DlcIds.sym; a script whose name finds no single PC script by its section id, so
that a Symbol map which still guesses a placeholder for a name does not drop the pair) votes: a Symbol half at the same offset with the same walker label
(root name / +0x4c, state, prototype name, DataType userType, DataMember name) that holds the Xbox Symbol on the Xbox
side votes for the PC half at that place. An entry is proven when it has at least one vote, all votes name the same PC
Symbol, that Symbol is RULE's, it is below 40000 and no other Xbox Symbol of the base map has it as its PC name; the
placeholder must be 40000 + the Xbox Symbol. Only RULE's entries are used, nothing is guessed.

The step (`scan` / `fix` / `apply`): in every DLC script (type 8) of a tree whose Xbox original holds a RULE Symbol in
a Symbol half, the PC section of the same id (converter id map, type 8) is compared half by half at the same offset
with the same walker label: a half that holds the placeholder is set to the PC Symbol; a half that already holds the PC
Symbol is counted; any other value, a PC section that is missing or not unique (NOT PAIRED) or another walker label at
that offset (LABEL) is reported and left alone. Only these u16 halves are written; relocations, headers, sizes and every
other byte are kept (each written file is re-read and compared).

Usage (from the repository root; read-only except fix / apply):
  python -I tools/symbol_placeholder_fix.py proof [--report R.json]
        the base vote on generalbank (Xbox title update first, PC patch first); exit 1 when an entry of RULE is not
        proven or a vote contradicts it
  python -I tools/symbol_placeholder_fix.py scan TREE [--pack P] [--report R.json]
        the halves the step would change (nothing written); exit 1 when any (or a half it cannot explain)
  python -I tools/symbol_placeholder_fix.py fix TREE OUT_DIR [--pack P] [--report R.json]
        changed files go to OUT_DIR/<relative path>, then the written files are scanned again; the input tree is never
        written. Exit 1 on a write that does not prove, an unexplained half or a re-scan that still plans halves
  python -I tools/symbol_placeholder_fix.py apply TREE [--pack P] [--report R.json]
        the same, written in place
TREE: a mods folder of converted PC DRMs. The Xbox source of a name is found the way tools/convert_dlc.py finds it;
--pack P moves pack P to the front (TRUDLC_PACK_FIRST).
"""
import sys, os, struct, collections, json, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_write as DW, drm_reloc as R, script_conv as SC
from settings import shown

BASE = 'generalbank'
# {Xbox Symbol: (placeholder on PC, PC Symbol proven by the generalbank base pairs)}
RULE = {2047: (42047, 2108), 2048: (42048, 2109)}
COLLISION = 40000               # DlcIds.sym: a guess that hits an existing PC Symbol -> 40000 + Xbox
_IDS = None


def ids():
    global _IDS
    if _IDS is None:
        import dlc_generic as DG
        _IDS = DG.DlcIds()
    return _IDS


def sym_halves(lab):
    """the u16 halves of a walker-labelled word that hold a cdc::Symbol"""
    k = lab[0]
    if k == 'root': return (0, 1) if lab[1] == 8 else (1,) if lab[1] == 0x4c else ()
    if k == 'state' or lab[:2] == ('proto', 8): return (0, 1)
    if k == 'dt.user': return (0,)
    if k == 'dm.off': return (1,)
    return ()


def halves(d, rl, e):
    """{offset: (label, halves, (u16, u16))} of the Symbol words of one script (relocation / id slots left out)"""
    rel = R.parse(bytes(rl or b''), e)
    W = SC.Walk(d, rel, e).run()
    skip = set(rel.pointer_offsets()) | set(rel.id_offsets()) | set(dict(rel.internal))
    E = '<' if e == 'le' else '>'
    out = {}
    for o, lab in W.lab.items():
        hs = sym_halves(lab)
        if hs and o not in skip and o + 4 <= len(d): out[o] = (lab, hs, struct.unpack_from(E + 'HH', d, o))
    return out


# ---------------------------------------------------------------- base proof
def base_pairs(I, XD, PD, st):
    """[(Xbox script, PC script)] of one base DRM: paired by the name Symbol at +8 through DlcIds.sym; a script whose
    name finds no single PC script is paired by its section id instead (the one PC script of that id that no other
    Xbox script took by name), so a Symbol map that still guesses a placeholder for a name does not drop the pair"""
    pmap, pid = collections.defaultdict(list), collections.defaultdict(list)
    for s in PD.sections:
        if s.type == 8 and s.data:
            pmap[struct.unpack_from('<HH', s.data, 8)].append(s); pid[s.id].append(s)
    xs = [x for x in XD.sections if x.type == 8 and x.data]
    by_name = {}
    for k, x in enumerate(xs):
        a, b = struct.unpack_from('>HH', x.data, 8)
        c = pmap.get((I.sym(a), I.sym(b)))
        if c and len(c) == 1: by_name[k] = c[0]
    taken = {id(p) for p in by_name.values()}
    out = []
    for k, x in enumerate(xs):
        if k in by_name:
            st['base scripts paired by name'] += 1; out.append((x, by_name[k])); continue
        st['base scripts without one PC script of the same name'] += 1
        c = [p for p in pid.get(x.id, []) if id(p) not in taken]
        if len(c) != 1: st['base scripts without a PC partner (name or section id)'] += 1; continue
        st['base scripts paired by section id instead'] += 1
        out.append((x, c[0]))
    return out


def base_votes(I, XD, PD, want):
    """{Xbox Symbol: Counter(PC Symbol)} for the Xbox Symbols in want, from the script pairs of one base DRM"""
    votes = collections.defaultdict(collections.Counter); st = collections.Counter()
    for x, p in base_pairs(I, XD, PD, st):
        try:
            hx, hp = halves(x.data, x.reloc, 'be'), halves(p.data, p.reloc, 'le')
        except Exception:
            st['base pairs not walked'] += 1; continue
        st['base script pairs'] += 1
        for o, (lab, hs, xh) in hx.items():
            q = hp.get(o)
            if q is None or q[0] != lab: continue
            for k in hs:
                if xh[k] in want:
                    votes[xh[k]][q[2][k]] += 1
                    st['votes in script %d' % x.id] += 1
    return votes, st


def proof(report):
    import chunkdoll_record_fix as CR
    import dlc_generic as DG
    I = ids()
    XD, xs = CR.load_named(BASE, ('tu', 'xbase2', 'xbase'), 'be')
    PD, ps = CR.load_named(BASE, ('pcpatch', 'pcbig'), 'le')
    if XD is None or PD is None:
        print('base %s: Xbox %s PC %s - not read' % (BASE, xs, ps)); return 1
    votes, st = base_votes(I, XD, PD, set(RULE))
    m = I.base[DG.SYM]
    bad, rows = [], []
    for x, (ph, pc) in sorted(RULE.items()):
        c = votes.get(x, collections.Counter())
        other = sorted(a for a, b in m.items() if b == pc and a != x)
        guess = I.sym(x)
        rows.append(dict(xbox=x, placeholder=ph, pc=pc, votes={str(k): v for k, v in c.items()}, base_map=m.get(x),
                         other_xbox_with_this_pc_name=other, dlcids_sym_now=guess))
        print('  Xbox %d: placeholder %d, PC %d; base votes %s; base map %s; other Xbox Symbols named %d: %s; '
              'DlcIds.sym today %d' % (x, ph, pc, dict(c), m.get(x, '-'), pc, other or 'none', guess))
        if ph != COLLISION + x: bad.append('Xbox %d: placeholder %d is not %d + Xbox' % (x, ph, COLLISION))
        if not c: bad.append('Xbox %d: no base vote' % x)
        elif set(c) != {pc}: bad.append('Xbox %d: votes %s, rule %d' % (x, dict(c), pc))
        if pc >= COLLISION: bad.append('Xbox %d: PC %d is a placeholder itself' % (x, pc))
        if other: bad.append('Xbox %d: PC %d is the base-map name of Xbox %s' % (x, pc, other))
        if x in m and m[x] != pc: bad.append('Xbox %d: the base map says %d' % (x, m[x]))
    for k in sorted(st): print('  %-60s %d' % (k, st[k]))
    for b in bad: print('RULE BREAK: %s' % b)
    print('proof: base %s (Xbox %s, PC %s), %d script pairs, %d entries, %d break(s)'
          % (BASE, xs, ps, st['base script pairs'], len(RULE), len(bad)))
    if report: json.dump(dict(stats=dict(st), breaks=bad, entries=rows), open(report, 'w'), indent=1)
    return 1 if bad else 0


# ---------------------------------------------------------------- one DRM
def plan_pair(XD, PD, st):
    """([(section index, offset, half, old, new, script id)], [(script id, offset, half, Xbox, PC, why)])"""
    I = ids()
    pool = collections.defaultdict(list)
    for si, s in enumerate(PD.sections):
        if s.type == 8 and s.data: pool[s.id].append(si)
    out, odd = [], []
    for x in XD.sections:
        xd = x.data
        if x.type != 8 or not xd: continue
        if not any(struct.unpack_from('>H', xd, o)[0] in RULE for o in range(0, len(xd) - 1, 2)): continue
        hx = {o: v for o, v in halves(xd, x.reloc, 'be').items() if any(v[2][k] in RULE for k in v[1])}
        if not hx: continue
        st['Xbox scripts with a RULE Symbol'] += 1
        ks = pool.get(I(8, x.id), [])
        if len(ks) != 1:
            for o in sorted(hx): odd.append((x.id, o, -1, 0, len(ks), 'NOT PAIRED (%d PC sections)' % len(ks)))
            continue
        si = ks[0]; s = PD.sections[si]
        hp = halves(s.data, s.reloc, 'le')
        for o, (lab, hs, xh) in sorted(hx.items()):
            q = hp.get(o)
            if q is None or q[0] != lab:
                odd.append((s.id, o, -2, 0, 0, 'LABEL (PC %s)' % (q[0] if q else '-',))); continue
            for k in hs:
                if xh[k] not in RULE: continue
                ph, want = RULE[xh[k]]
                got = q[2][k]
                st['Symbol halves with a RULE Symbol'] += 1
                if got == want: st['halves already right'] += 1; continue
                if got != ph: odd.append((s.id, o, k, xh[k], got, 'OTHER VALUE')); continue
                out.append((si, o + 2 * k, got, want, s.id))
    return out, odd


def drms(tree):
    for r, _, fs in os.walk(tree):
        for f in sorted(fs):
            if f.lower().endswith('.drm'): yield os.path.join(r, f)


def xbox(path, tree):
    import convert_dlc as CD
    rel = os.path.relpath(path, tree).replace('/', '\\')
    raw, _ = CD.raw_dlc(rel)
    if raw is None: raw, _ = CD.raw_dlc(os.path.basename(path))
    return DW.read(raw, 'be') if raw else None


def proves(before, E, want):
    """the written DRM E = before with exactly the planned u16 halves changed"""
    if len(E.sections) != len(before.sections): return False
    for si, (a, b) in enumerate(zip(before.sections, E.sections)):
        if (a.type, a.id, bytes(a.reloc or b'')) != (b.type, b.id, bytes(b.reloc or b'')): return False
        if len(a.data or b'') != len(b.data or b''): return False
        exp = bytearray(a.data or b'')
        for (wsi, off), new in want.items():
            if wsi == si: struct.pack_into('<H', exp, off, new)
        if bytes(b.data or b'') != bytes(exp): return False
    return True


def run_tree(tree, write, report, out_dir=None):
    st, rows, odd_rows, bad, written = collections.Counter(), [], [], 0, []
    for p in drms(tree):
        rel = os.path.relpath(p, tree)
        try:
            raw = open(p, 'rb').read()
            XD = xbox(p, tree)
            if XD is None: st['DRMs without an Xbox source (kept)'] += 1; continue
            PD = DW.read(raw, 'le')
            plan, odd = plan_pair(XD, PD, st)
        except Exception as ex:
            st['DRMs not read'] += 1; print('%s: not read (%s)' % (p, ex)); continue
        for sid, o, k, xv, pv, why in odd:
            st['halves not explained'] += 1
            odd_rows.append(dict(drm=rel.replace('\\', '/'), script=sid, offset=o, half=k, xbox=xv, pc=pv, why=why))
            print('  %s script %d +0x%x half %d: Xbox %d PC %d - %s' % (os.path.basename(p), sid, o, k, xv, pv, why))
        if not plan: continue
        st['DRMs with changes'] += 1; st['halves changed'] += len(plan)
        for si, off, old, new, sid in plan:
            st['changed %d -> %d' % (old, new)] += 1
            rows.append(dict(drm=rel.replace('\\', '/'), section=si, script=sid, offset=off, old=old, new=new))
            print('  %s script %d +0x%x: %d -> %d' % (os.path.basename(p), sid, off, old, new))
        print('%s: %d Symbol half(s)' % (rel, len(plan)))
        if not write: continue
        before = DW.read(raw, 'le')
        for si, off, _, new, _ in plan:
            s = PD.sections[si]
            d = bytearray(s.data); struct.pack_into('<H', d, off, new); s.data = bytes(d)
        out = PD.write('le')
        if raw[:4] == b'CDRM': out = DW.cdrm_encode(out, 'le')
        if not proves(before, DW.read(out, 'le'), {(si, off): new for si, off, _, new, _ in plan}):
            bad += 1; print('%s: write does NOT prove - file left unchanged' % p); continue
        dst = os.path.join(out_dir, rel) if out_dir else p
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        open(dst, 'wb').write(out)
        written.append((rel, dst))
        st['DRMs written'] += 1
        print('%s: written, md5 %s (before %s)' % (rel, hashlib.md5(out).hexdigest(), hashlib.md5(raw).hexdigest()))
    for k in sorted(st): print('  %-60s %d' % (k, st[k]))
    if report:
        json.dump(dict(tree=shown(tree), write=write, out=out_dir and shown(out_dir), stats=dict(st),
                       rows=rows, not_explained=odd_rows), open(report, 'w'), indent=1)
    return st, bad, written


def rescan(written, tree):
    """halves still planned in the written files (0 = the step is idempotent on its own output)"""
    left = 0
    for rel, dst in written:
        XD = xbox(os.path.join(tree, rel), tree)
        plan, _ = plan_pair(XD, DW.read(open(dst, 'rb').read(), 'le'), collections.Counter())
        if plan: print('RE-SCAN %s: %d half(s) left' % (rel, len(plan)))
        left += len(plan)
    print('re-scan: %d file(s), %d half(s) left' % (len(written), left))
    return left


def main(argv):
    if not argv:
        print(__doc__); return 2
    rep = None
    if '--report' in argv: k = argv.index('--report'); rep = argv[k + 1]; del argv[k:k + 2]
    if '--pack' in argv:
        k = argv.index('--pack'); os.environ['TRUDLC_PACK_FIRST'] = argv[k + 1]; del argv[k:k + 2]
    if argv[0] == 'fix' and len(argv) == 3 and os.path.abspath(argv[2]) == os.path.abspath(argv[1]):
        print('OUT_DIR must not be the input tree (use apply to write in place)'); return 2
    if argv[0] == 'proof' and len(argv) == 1:
        return proof(rep)
    if argv[0] == 'scan' and len(argv) == 2:
        st, _, _ = run_tree(argv[1], False, rep)
        return 1 if st.get('halves changed') or st.get('halves not explained') or st.get('DRMs not read') else 0
    if (argv[0] == 'apply' and len(argv) == 2) or (argv[0] == 'fix' and len(argv) == 3):
        st, bad, written = run_tree(argv[1], True, rep, argv[2] if argv[0] == 'fix' else None)
        left = rescan(written, argv[1])
        print('%s: %d file(s) written, %d Symbol halves, %d refused, %d not explained, %d not read, re-scan %d left'
              % (argv[0], len(written), st.get('halves changed', 0), bad, st.get('halves not explained', 0),
                 st.get('DRMs not read', 0), left))
        return 1 if bad or left or st.get('halves not explained') or st.get('DRMs not read') else 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
