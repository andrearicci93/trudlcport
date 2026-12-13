"""Data step "modelpoint" (2026-12-12): the HInfo box / capsule / sphere words and the target point words of model DTPs
(Xbox word 0 0x04c20453) in the byte order the base game proves, on a finished tree. The rules are those of
tools/model_point_fix.py (per (kind, word offset) the one byte order that every informative base pair agrees on), fixed
here as RULES so the step needs no learned table; HB / HC arrays of more than one element are walked on their 16-byte
stride (model_point_fix.elements(strided=True)).

Why: the converter's model_point_fix walks only arrays whose elements are packed (next relocation target - array ==
count * size). HB boxes (68 bytes) and HC capsules (56 bytes) with more than one element sit 0x50 / 0x40 apart, so those
fields kept the learned type-7 table's byte order. B289 kit: 39 words in 10 DRMs, e.g. `dlc1_uo_pillory` DTP 20626
boxes 13..23 `+0x30` (11 boxes) read flags 0x0011 instead of 0x1100 - the same Xbox word as boxes 0..12 of the same
field, which are right; in game Lara walks into the pillar on the 165 degree arc of exactly these boxes, and with the
words fixed the collision holds.

Rule check (`proof`, needs the generic store of the base game): the rules learned again on the base model DTP pairs
(same size, same internal relocations) with the 16-byte stride must be RULES (same keys, same byte orders, >= MIN_N
informative samples, 0 against), and RULES applied to the real PC bytes of every base pair must change 0 words.

The step (`scan` / `fix` / `apply`): the Xbox original of every DRM of the tree; each model DTP that pairs with one PC
section of the same size (converter id map) is checked word by word; a PC word that is another byte order of the Xbox
word is set to the rule's order, a word already right is counted, a PC word that is no byte order of the Xbox word is
reported and left alone. The target point id (`TP +0x1c`) is never touched (platform enum, see model_point_fix.SKIP).
Only these words are written (each written file is re-read and compared).

Usage (from the repository root; read-only except fix / apply):
  python -I tools/model_point_words_fix.py proof [--report R.json]
  python -I tools/model_point_words_fix.py scan TREE [--pack P] [--report R.json]        exit 1 when any word is wrong
  python -I tools/model_point_words_fix.py fix TREE OUT_DIR [--pack P] [--report R.json]
        changed files go to OUT_DIR/<relative path>, then the written files are scanned again; the input tree is never
        written. Exit 1 on a write that does not prove or a re-scan that still plans words
  python -I tools/model_point_words_fix.py apply TREE [--pack P] [--report R.json]   the same, written in place
TREE: a mods folder of converted PC DRMs. The Xbox source of a name is found the way tools/convert_dlc.py finds it;
--pack P moves pack P to the front (TRUDLC_PACK_FIRST).
"""
import sys, os, collections, json, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_write as DW, drm_reloc as R
import model_point_fix as MP

# (kind, word offset in the element) -> byte order(s), base informative samples (proof, 1055 base model pairs)
# kinds: TP target point 32 B, HS sphere 36 B, HB box 68 B, HC capsule 56 B (model_point_fix docstring)
RULES = {
    ('HB', 0x00): ('s32', 1491), ('HB', 0x04): ('s32', 1491), ('HB', 0x08): ('s32', 1491), ('HB', 0x10): ('s32', 1361),
    ('HB', 0x14): ('s32', 1331), ('HB', 0x18): ('s32', 1440), ('HB', 0x20): ('s32', 230), ('HB', 0x24): ('s32', 300),
    ('HB', 0x28): ('s32', 634), ('HB', 0x2c): ('s32', 1491), ('HB', 0x30): ('s16b2', 1491), ('HB', 0x34): ('b2s16', 1491),
    ('HB', 0x38): ('raw', 383), ('HB', 0x3c): ('b2s16', 962), ('HB', 0x40): ('raw', 51),
    ('HC', 0x00): ('s32', 127), ('HC', 0x04): ('s32', 127), ('HC', 0x08): ('s32', 127), ('HC', 0x10): ('s32', 46),
    ('HC', 0x14): ('s32', 67), ('HC', 0x18): ('s32', 28), ('HC', 0x1c): ('s32', 127), ('HC', 0x20): ('s16b2', 127),
    ('HC', 0x24): ('b2s16', 127), ('HC', 0x28): ('s16', 127), ('HC', 0x2c): ('raw', 44), ('HC', 0x30): ('b2s16', 87),
    ('HS', 0x00): ('s16b2', 351), ('HS', 0x04): ('b2s16', 351), ('HS', 0x08): ('s16', 230), ('HS', 0x0c): ('s16/s16b2', 293),
    ('HS', 0x10): ('s32', 351), ('HS', 0x14): ('s16b2', 351), ('HS', 0x18): ('raw', 323),
    ('TP', 0x00): ('s16', 58), ('TP', 0x04): ('s32', 49), ('TP', 0x08): ('s32', 65), ('TP', 0x0c): ('s32', 77),
    ('TP', 0x10): ('s32', 78), ('TP', 0x18): ('s32', 79),
}
RL = {k: (tuple(v[0].split('/')), v[1], 0) for k, v in RULES.items()}
_IDS = None


def ids():
    global _IDS
    if _IDS is None:
        import dlc_generic as DG
        _IDS = DG.DlcIds()
    return _IDS


# ---------------------------------------------------------------- base proof
def proof(report):
    pairs = MP.base_pairs()
    learned = MP.make_rules(MP.stats(pairs, strided=True))
    bad = []
    for k in sorted(set(learned) | set(RL)):
        a, b = learned.get(k), RL.get(k)
        name = '%s +0x%02x' % k
        if a is None: bad.append('%s: in RULES, not learned' % name); continue
        if b is None: bad.append('%s: learned %s (%d), not in RULES' % (name, '/'.join(a[0]), a[1])); continue
        if tuple(sorted(a[0])) != tuple(sorted(b[0])) or a[1] != b[1] or a[2]:
            bad.append('%s: learned %s informative %d against %d, RULES %s %d' % (name, '/'.join(a[0]), a[1], a[2], '/'.join(b[0]), b[1]))
            continue
        print('  rule %s %-10s informative %4d against %d' % (name, '/'.join(a[0]), a[1], a[2]))
    c = collections.Counter()
    for x, src, xd, rel, pd in pairs:
        nb, log = MP.fix_section(xd, rel, pd, RL, strided=True)
        c['pairs'] += 1; c['words changed'] += len(log); c['pairs changed'] += bool(log)
        for l in log[:3]: bad.append('base Xbox DTP %d (%s) would change: %s' % (x, src, l))
    for b in bad[:60]: print('RULE BREAK: %s' % b)
    print('proof: %d base model pairs, %d rules learned, %d in RULES, RULES on the real PC bytes: %d word(s) changed, %d break(s)'
          % (c['pairs'], len(learned), len(RL), c['words changed'], len(bad)))
    if report:
        json.dump(dict(pairs=c['pairs'], learned={'%s+0x%02x' % k: ['/'.join(v[0]), v[1], v[2]] for k, v in learned.items()},
                       base_changed=c['words changed'], breaks=bad), open(report, 'w'), indent=1)
    return 1 if bad or not pairs else 0


# ---------------------------------------------------------------- one DRM
def plan_pair(XD, PD, st):
    """([(section index, offset, old, new, DTP id, kind, element, order)], [(DTP id, offset, Xbox, PC, why)])"""
    I = ids()
    pool = collections.defaultdict(list)
    for si, s in enumerate(PD.sections):
        if s.type == 7 and s.data: pool[s.id].append(si)
    out, odd = [], []
    for x in XD.sections:
        if x.type != 7 or not x.data or bytes(x.data[:4]) != MP.MAGIC: continue
        ks = pool.get(I(7, x.id), [])
        if len(ks) != 1 or len(PD.sections[ks[0]].data) != len(x.data):
            st['model DTPs not paired (kept)'] += 1; continue
        st['model DTPs'] += 1
        si = ks[0]; pd = bytes(PD.sections[si].data); xd = bytes(x.data)
        nb, log = MP.fix_section(xd, R.parse(bytes(x.reloc or b''), 'be'), pd, RL, strided=True)
        for kind, o, e, old, new, order in log:
            xw = xd[o:o + 4]; pw = pd[o:o + 4]
            if sorted(pw) != sorted(xw):
                odd.append((PD.sections[si].id, o, xw.hex(), pw.hex(), 'NO BYTE ORDER OF THE XBOX WORD (%s +0x%x)' % (kind, o - e)))
                continue
            out.append((si, o, pw, bytes.fromhex(new), PD.sections[si].id, kind, e, order))
    return out, odd


def shown(path):
    """path for the report: relative to the working directory, or absolute when it is on another drive"""
    try:
        return os.path.relpath(path)
    except ValueError:
        return os.path.abspath(path)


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


def proves(before, E, plan):
    """the written DRM E = before with exactly the planned words changed"""
    if len(E.sections) != len(before.sections): return False
    for si, (a, b) in enumerate(zip(before.sections, E.sections)):
        if (a.type, a.id, bytes(a.reloc or b'')) != (b.type, b.id, bytes(b.reloc or b'')): return False
        if len(a.data or b'') != len(b.data or b''): return False
        exp = bytearray(a.data or b'')
        for p in plan:
            if p[0] == si: exp[p[1]:p[1] + 4] = p[3]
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
        for sid, o, xw, pw, why in odd:
            st['words not explained (kept)'] += 1
            odd_rows.append(dict(drm=rel.replace('\\', '/'), dtp=sid, offset=o, xbox=xw, pc=pw, why=why))
            print('  %s DTP %d +0x%x: Xbox %s PC %s - %s' % (os.path.basename(p), sid, o, xw, pw, why))
        if not plan: continue
        st['DRMs with changes'] += 1; st['words changed'] += len(plan)
        for si, off, old, new, sid, kind, e, order in plan:
            st['words changed %s +0x%02x' % (kind, off - e)] += 1
            rows.append(dict(drm=rel.replace('\\', '/'), section=si, dtp=sid, offset=off, kind=kind, field=off - e,
                             old=old.hex(), new=new.hex(), order=order))
            print('  %s DTP %d +0x%x (%s +0x%x, %s): %s -> %s' % (os.path.basename(p), sid, off, kind, off - e, order, old.hex(), new.hex()))
        print('%s: %d word(s)' % (rel, len(plan)))
        if not write: continue
        before = DW.read(raw, 'le')
        for q in plan:
            s = PD.sections[q[0]]
            d = bytearray(s.data); d[q[1]:q[1] + 4] = q[3]; s.data = bytes(d)
        out = PD.write('le')
        if raw[:4] == b'CDRM': out = DW.cdrm_encode(out, 'le')
        if not proves(before, DW.read(out, 'le'), plan):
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
    left = 0
    for rel, dst in written:
        plan, _ = plan_pair(xbox(os.path.join(tree, rel), tree), DW.read(open(dst, 'rb').read(), 'le'), collections.Counter())
        if plan: print('RE-SCAN %s: %d word(s) left' % (rel, len(plan)))
        left += len(plan)
    print('re-scan: %d file(s), %d word(s) left' % (len(written), left))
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
        return 1 if st.get('words changed') or st.get('DRMs not read') else 0
    if (argv[0] == 'apply' and len(argv) == 2) or (argv[0] == 'fix' and len(argv) == 3):
        st, bad, written = run_tree(argv[1], True, rep, argv[2] if argv[0] == 'fix' else None)
        left = rescan(written, argv[1])
        print('%s: %d file(s) written, %d word(s), %d refused, %d not explained (kept), %d not read, re-scan %d left'
              % (argv[0], len(written), st.get('words changed', 0), bad, st.get('words not explained (kept)', 0),
                 st.get('DRMs not read', 0), left))
        return 1 if bad or left or st.get('DRMs not read') else 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
