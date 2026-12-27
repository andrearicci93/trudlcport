"""Data step "indexword" (2026-12-11): the descending record index word {u8 index, u8 0, u16 value} of the 0x50-byte
records of object DTPs (base DTP 4589 / PC 4951, DLC 1 `dlc1_uo_water_wheel` DTP 20790), from the Xbox original in
the byte order the base pair proves (u8 u8 u16).

Why: these records carry one word whose first byte counts the records down to 1 (Xbox `27 00 00 05`, `26 00 00 05`,
... `01 00 00 05`; the low u16 is 5 or 0x0a). The base pair stores it as {u8, u8, u16}: Xbox `0c 00 00 05` -> PC
`0c 00 05 00`. In the converted water wheel the word went through the u16-pair order in the records whose index is a
multiple of 4 (index 0x14, 0x10, 0x0c, 0x08: PC `00 14 05 00` instead of `14 00 05 00`), so the index byte reads 0
there; the other 34 records of the same table are right. What reads the index is not known.

Rule (`proof`): a run = at least MIN_RUN words at one offset step RECORD (0x50) in one Xbox DTP whose bytes are
(n, 0, hi, lo) with n going down by one per record and n >= 1. In every base pair of the generic store (Xbox / PC DTP
through the base id map, same size) the PC word of every run word is the Xbox word in u8 u8 u16 order; exit 1 on a
run word that is not, or when no base run is found.

The step (`scan` / `fix` / `apply`): the same runs in the Xbox originals of a tree; the PC section of the same id
(converter id map) must have the Xbox size; a PC word that is another byte order of the Xbox word is set to u8 u8 u16,
a word already right is counted, a PC word that is no byte order of the Xbox word is reported and left alone. Only
these words are written (each written file is re-read and compared).

Usage (from the repository root; read-only except fix / apply):
  python -I tools/record_index_word_fix.py proof [--report R.json]
  python -I tools/record_index_word_fix.py scan TREE [--pack P] [--report R.json]        exit 1 when any word is wrong
  python -I tools/record_index_word_fix.py fix TREE OUT_DIR [--pack P] [--report R.json]
        changed files go to OUT_DIR/<relative path>, then the written files are scanned again; the input tree is never
        written. Exit 1 on a write that does not prove, an unexplained word or a re-scan that still plans words
  python -I tools/record_index_word_fix.py apply TREE [--pack P] [--report R.json]   the same, written in place
TREE: a mods folder of converted PC DRMs. The Xbox source of a name is found the way tools/convert_dlc.py finds it;
--pack P moves pack P to the front (TRUDLC_PACK_FIRST).
"""
import sys, os, struct, collections, json, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_write as DW, drm_reloc as R
from settings import shown

RECORD = 0x50       # record length of the run
MIN_RUN = 3         # words in a run
PERMS = {'raw': (0, 1, 2, 3), 'u32': (3, 2, 1, 0), 'u16u16': (1, 0, 3, 2), 'u8u8u16': (0, 1, 3, 2)}
RULE = PERMS['u8u8u16']
_IDS = None


def ids():
    global _IDS
    if _IDS is None:
        import dlc_generic as DG
        _IDS = DG.DlcIds()
    return _IDS


def runs(xd, reloc):
    """[offset of every run word] of one Xbox DTP (relocation / id slots left out)"""
    rel = R.parse(bytes(reloc or b''), 'be')
    skip = set(rel.pointer_offsets()) | set(rel.id_offsets())

    def ok(o):
        return 0 <= o and o + 4 <= len(xd) and o not in skip and xd[o] >= 1 and xd[o + 1] == 0

    out = set()
    for o in range(0, len(xd) - 3, 4):
        if not ok(o) or (ok(o - RECORD) and xd[o - RECORD] == xd[o] + 1): continue
        run = [o]
        while ok(run[-1] + RECORD) and xd[run[-1] + RECORD] == xd[run[-1]] - 1: run.append(run[-1] + RECORD)
        if len(run) >= MIN_RUN: out.update(run)
    return sorted(out)


def want(xw):
    return bytes(xw[i] for i in RULE)


def classes(xw, pw):
    return '+'.join(sorted(n for n, pm in PERMS.items() if bytes(xw[i] for i in pm) == pw)) or 'other'


# ---------------------------------------------------------------- base proof
def proof(report):
    import dtpid_sweep as DS
    st0, I = DS.ctx()
    base7 = I.base.get(7, {})
    st, bad, rows = collections.Counter(), [], []
    for (t, x), xb in sorted(st0['xb_store'].items()):
        if t != 7: continue
        ws = runs(xb['data'], xb['reloc'])
        if not ws: continue
        p = base7.get(x); pc = st0['pc_store'].get((7, p)) if p is not None else None
        if pc is None or len(pc['data']) != len(xb['data']):
            st['base DTPs with a run but no same-size PC DTP (not compared)'] += 1; continue
        st['base DTPs with a run'] += 1
        n = 0
        for o in ws:
            xw, pw = xb['data'][o:o + 4], pc['data'][o:o + 4]
            st['base run words'] += 1
            c = classes(xw, pw)
            st['base class %s' % c] += 1
            if pw == want(xw):
                n += 1
                if c == 'u8u8u16': st['base run words = rule and no other byte order'] += 1
                continue
            bad.append('Xbox DTP %d / PC DTP %d +0x%x: Xbox %s PC %s (%s)' % (x, p, o, xw.hex(), pw.hex(), c))
        rows.append(dict(xbox=x, pc=p, words=len(ws), rule=n, first=ws[0], last=ws[-1]))
    for k in sorted(st): print('  %-60s %d' % (k, st[k]))
    for r in rows: print('  base Xbox DTP %(xbox)d / PC DTP %(pc)d: %(words)d run words +0x%(first)x..+0x%(last)x, %(rule)d = rule' % r)
    for b in bad[:40]: print('RULE BREAK: %s' % b)
    print('proof: %d base DTP(s), %d run word(s), %d break(s)' % (len(rows), st['base run words'], len(bad)))
    if report: json.dump(dict(stats=dict(st), breaks=bad, dtps=rows), open(report, 'w'), indent=1)
    return 1 if bad or not rows else 0


# ---------------------------------------------------------------- one DRM
def plan_pair(XD, PD, st):
    """([(section index, offset, old, new, DTP id)], [(DTP id, offset, Xbox, PC, why)])"""
    I = ids()
    pool = collections.defaultdict(list)
    for si, s in enumerate(PD.sections):
        if s.type == 7 and s.data: pool[s.id].append(si)
    out, odd = [], []
    for x in XD.sections:
        if x.type != 7 or not x.data: continue
        ws = runs(x.data, x.reloc)
        if not ws: continue
        st['Xbox DTPs with a run'] += 1
        ks = pool.get(I(7, x.id), [])
        if len(ks) != 1 or len(PD.sections[ks[0]].data) != len(x.data):
            for o in ws: odd.append((x.id, o, x.data[o:o + 4].hex(), '-', 'NOT PAIRED'))
            continue
        si = ks[0]; pd = PD.sections[si].data
        for o in ws:
            xw, pw = bytes(x.data[o:o + 4]), bytes(pd[o:o + 4])
            st['run words'] += 1
            new = want(xw)
            if pw == new: st['run words already right'] += 1; continue
            if sorted(pw) != sorted(xw): odd.append((x.id, o, xw.hex(), pw.hex(), 'NO BYTE ORDER OF THE XBOX WORD')); continue
            out.append((si, o, pw, new, PD.sections[si].id))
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


def proves(before, E, plan):
    """the written DRM E = before with exactly the planned words changed"""
    if len(E.sections) != len(before.sections): return False
    for si, (a, b) in enumerate(zip(before.sections, E.sections)):
        if (a.type, a.id, bytes(a.reloc or b'')) != (b.type, b.id, bytes(b.reloc or b'')): return False
        if len(a.data or b'') != len(b.data or b''): return False
        exp = bytearray(a.data or b'')
        for wsi, off, _, new, _ in plan:
            if wsi == si: exp[off:off + 4] = new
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
            st['run words not explained'] += 1
            odd_rows.append(dict(drm=rel.replace('\\', '/'), dtp=sid, offset=o, xbox=xw, pc=pw, why=why))
            print('  %s DTP %d +0x%x: Xbox %s PC %s - %s' % (os.path.basename(p), sid, o, xw, pw, why))
        if not plan: continue
        st['DRMs with changes'] += 1; st['words changed'] += len(plan)
        for si, off, old, new, sid in plan:
            rows.append(dict(drm=rel.replace('\\', '/'), section=si, dtp=sid, offset=off, old=old.hex(), new=new.hex()))
            print('  %s DTP %d +0x%x: %s -> %s' % (os.path.basename(p), sid, off, old.hex(), new.hex()))
        print('%s: %d word(s)' % (rel, len(plan)))
        if not write: continue
        before = DW.read(raw, 'le')
        for si, off, _, new, _ in plan:
            s = PD.sections[si]
            d = bytearray(s.data); d[off:off + 4] = new; s.data = bytes(d)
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
        return 1 if st.get('words changed') or st.get('run words not explained') or st.get('DRMs not read') else 0
    if (argv[0] == 'apply' and len(argv) == 2) or (argv[0] == 'fix' and len(argv) == 3):
        st, bad, written = run_tree(argv[1], True, rep, argv[2] if argv[0] == 'fix' else None)
        left = rescan(written, argv[1])
        print('%s: %d file(s) written, %d word(s), %d refused, %d not explained, %d not read, re-scan %d left'
              % (argv[0], len(written), st.get('words changed', 0), bad, st.get('run words not explained', 0),
                 st.get('DRMs not read', 0), left))
        return 1 if bad or left or st.get('run words not explained') or st.get('DRMs not read') else 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
