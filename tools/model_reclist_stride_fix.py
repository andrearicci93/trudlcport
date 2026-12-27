"""Data step "reclist" (2026-12-11): record lists of DTPs (head +0x34 u16 count, +0x38 pointer) that still have the
Xbox record length 0x24, re-spaced to the PC length 0x28 by widening the section.

Why: the list {+0x34 u16 count, +0x36 u16 0, +0x38 internal pointer -> count records} holds records of 0x24 bytes on
the Xbox and 0x28 bytes on the PC (one u32 0 appended). Where the converter kept the Xbox length, the PC engine reads
record k four bytes times k further on, and the last records run into the next block. B278 (work/ws/b278_relayout)
re-spaced six such lists in place, where the padding after the list had room; it left out `dlc_fx_bloom` DTP 26699
(4 records at +0xa0, next block +0x130): 4 x 0x28 = 0xa0 bytes do not fit before +0x130, the section has to grow.

Record layout (the B278 rule, proven on the base again by `proof`): PC record = {+0x00 u16 u16, +0x04 u32, +0x08 u8 u8
u16, +0x0c u16 u16, +0x10 u16 u16, +0x14 u32 DTP id through the id map, +0x18..+0x23 0, +0x24 u32 0}, for records
whose Xbox bytes +0x18..+0x23 are 0 (base model lists with a second id at +0x1c follow other rules; a list with such a
record is left alone). The step widens the section: the list becomes count x 0x28 bytes, the next block starts at the
next 16-byte boundary after it (as in the base pairs), every later byte moves by the same amount, and every pointer
into or out of the moved part follows it (internal pointer slots / targets, id reference slots, external pointer slots
of this section and external pointers of other sections into it). Nothing before the list changes.

A list is only touched where the Xbox section of the same id (converter id map) has the same count and list start, the
Xbox record length 0x24, PC data of the Xbox length (= not widened yet), zero padding after the list on both sides
and no relocation inside the list. Lists that already have the PC length are counted, not written.

Usage (from the repository root; read-only except fix / apply):
  python -I tools/model_reclist_stride_fix.py proof [--report R.json]
        base pairs of the generic store (Xbox / PC DTPs through the base id map): every list with Xbox length 0x24 must
        have the PC length 0x28 and PC record = rule (word by word); exit 1 on a break
  python -I tools/model_reclist_stride_fix.py scan TREE [--pack P] [--report R.json]
        the lists the step would re-space (nothing written); exit 1 when any
  python -I tools/model_reclist_stride_fix.py fix TREE OUT_DIR [--pack P] [--report R.json]
        changed files go to OUT_DIR/<relative path> (each written file re-read and compared: other sections byte-equal
        but for moved external pointers into the widened one, the widened one = the planned bytes), then the written
        files are scanned again; the input tree is never written. Exit 1 on a write that does not prove or a re-scan
        that still plans a list
  python -I tools/model_reclist_stride_fix.py apply TREE [--pack P] [--report R.json]
        the same, written in place
TREE: a mods folder of converted PC DRMs. The Xbox source of a name is found the way tools/convert_dlc.py finds it;
--pack P moves pack P to the front (TRUDLC_PACK_FIRST).
"""
import sys, os, struct, collections, json, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_write as DW, drm_reloc as R
from settings import shown

XS, PS = 0x24, 0x28
LAY = {0x00: (1, 0, 3, 2), 0x04: (3, 2, 1, 0), 0x08: (0, 1, 3, 2), 0x0c: (1, 0, 3, 2), 0x10: (1, 0, 3, 2)}
ID = 0x14
_IDS = None


def ids():
    global _IDS
    if _IDS is None:
        import dlc_generic as DG
        _IDS = DG.DlcIds()
    return _IDS


def a16(v): return (v + 15) & ~15


def model_list(data, reloc, e):
    """(start, count, next block start) of the +0x34 / +0x38 list, or None"""
    if len(data) < 0x40: return None
    f = '>' if e == 'be' else '<'
    tg = dict(R.parse(bytes(reloc or b''), e).internal)
    if 0x38 not in tg: return None
    n = struct.unpack_from(f + 'H', data, 0x34)[0]
    if not 0 < n < 0x1000 or struct.unpack_from(f + 'H', data, 0x36)[0]: return None
    L = tg[0x38]
    later = sorted(t for t in tg.values() if t > L)
    return L, n, (later[0] if later else len(data))


def stride(L, n, nxt):
    for st in (PS, XS):
        if L + n * st <= nxt < a16(L + n * st) + 16: return st
    return None


def rule_record(xrec, idmap):
    """the PC record (0x28 bytes) for an Xbox record (0x24 bytes), or None when +0x18..+0x23 is not 0"""
    rec = bytearray(PS)
    for w, pm in LAY.items(): rec[w:w + 4] = bytes(xrec[w + i] for i in pm)
    v = struct.unpack_from('>I', xrec, ID)[0]
    struct.pack_into('<I', rec, ID, idmap(v) if v else 0)
    rec[0x18:XS] = xrec[0x18:XS]
    return bytes(rec)


# ---------------------------------------------------------------- base proof
def proof(report):
    import dtpid_sweep as DS
    st0, I = DS.ctx()
    base7 = I.base.get(7, {})
    st, bad, lists = collections.Counter(), [], []
    for (t, x), xb in sorted(st0['xb_store'].items()):
        if t != 7: continue
        a = model_list(xb['data'], xb['reloc'], 'be')
        if a is None or stride(*a) != XS: continue
        st['Xbox lists with length 0x24'] += 1
        p = base7.get(x); pc = st0['pc_store'].get((7, p)) if p is not None else None
        if pc is None: st['lists without a PC base section (not compared)'] += 1; continue
        b = model_list(pc['data'], pc['reloc'], 'le')
        if b is None or b[:2] != a[:2]: st['lists whose PC count / start differs (not compared)'] += 1; continue
        sp = stride(*b)
        st['PC length %s' % (hex(sp) if sp else 'other')] += 1
        if sp != PS: bad.append('Xbox DTP %d / PC DTP %d: PC length %s' % (x, p, sp)); continue
        L, n = a[0], a[1]
        ok = 0
        for k in range(n):
            xr = xb['data'][L + k * XS:L + (k + 1) * XS]; pr = pc['data'][L + k * PS:L + (k + 1) * PS]
            st['base records'] += 1
            if xr[0x18:XS] != bytes(XS - 0x18):
                st['base records with Xbox +0x18..+0x23 not 0 (outside the rule; the step refuses such a list)'] += 1
                continue
            want = rule_record(xr, lambda v: base7.get(v, v))
            if want == bytes(pr): ok += 1; st['base records = rule'] += 1; continue
            diff = [w for w in range(0, PS, 4) if want[w:w + 4] != pr[w:w + 4]]
            bad.append('Xbox DTP %d / PC DTP %d record %d: words %s differ (rule %s PC %s)' % (
                x, p, k, ' '.join('+0x%x' % w for w in diff), want.hex(), bytes(pr).hex()))
        lists.append(dict(xbox=x, pc=p, count=n, start=L, records_rule=ok))
    for k in sorted(st): print('  %-60s %d' % (k, st[k]))
    for b in bad[:40]: print('RULE BREAK: %s' % b)
    print('proof: %d base list(s), %d record(s), %d = rule, %d break(s)' % (
        len(lists), st['base records'], st['base records = rule'], len(bad)))
    if report: json.dump(dict(stats=dict(st), breaks=bad, lists=lists), open(report, 'w'), indent=1)
    return 1 if bad or not lists else 0


# ---------------------------------------------------------------- one DRM
def plan_pair(XD, PD, st):
    """[(section index, DTP id, start, count, next block, [new records], [old records])]"""
    I = ids()
    out = []
    for si, s in enumerate(PD.sections):
        if s.type != 7 or not s.data: continue
        m = model_list(s.data, s.reloc, 'le')
        if m is None: continue
        sp = stride(*m)
        if sp == PS: st['lists with length 0x28 (right)'] += 1; continue
        if sp != XS: continue
        st['lists with length 0x24'] += 1
        xs = [x for x in XD.sections if x.type == 7 and x.data and I(7, x.id) == s.id]
        if len(xs) != 1: st['lists without one Xbox section (kept)'] += 1; continue
        x = xs[0]
        a = model_list(x.data, x.reloc, 'be')
        L, n, nxt = m
        if a is None or a[:2] != (L, n) or stride(*a) != XS or len(x.data) != len(s.data):
            st['lists whose Xbox layout differs (kept)'] += 1; continue
        end = L + n * XS
        if s.data[end:nxt] != bytes(nxt - end) or x.data[end:nxt] != bytes(nxt - end):
            st['lists without zero padding after them (kept)'] += 1; continue
        rel = R.parse(bytes(s.reloc), 'le')
        if any(L <= o < end for o in rel.pointer_offsets()) or any(L <= o < end for o in rel.id_offsets()):
            st['lists with a relocation inside (kept)'] += 1; continue
        if any(x.data[L + k * XS + 0x18:L + (k + 1) * XS] != bytes(XS - 0x18) for k in range(n)):
            st['lists with Xbox record bytes +0x18..+0x23 not 0 (outside the rule, kept)'] += 1; continue
        new, old = [], []
        for k in range(n):
            xr = x.data[L + k * XS:L + (k + 1) * XS]
            new.append(rule_record(xr, lambda v: I(7, v)))
            old.append(bytes(s.data[L + k * XS:L + (k + 1) * XS]))
            if new[-1][:XS] != old[-1]: st['records whose words differ from the rule (besides the length)'] += 1
        out.append((si, s.id, L, n, nxt, new, old))
    return out


def widen(PD, si, L, n, nxt, new):
    """re-space one list in PD (in place); returns the size change"""
    s = PD.sections[si]
    d = s.data
    endx = L + n * XS
    nxt2 = a16(L + n * PS); delta = nxt2 - nxt

    def mv(o):
        if o < L: return o
        if o < endx: k, r = divmod(o - L, XS); return L + k * PS + r
        return o + delta

    nd = bytearray(d[:L])
    for rec in new: nd += rec
    nd += bytes(nxt2 - len(nd)) + d[nxt:]
    r = R.parse(bytes(s.reloc), 'le')
    r.internal = [(mv(o), mv(t)) for o, t in r.internal]
    r.idref_a = [(t, mv(o)) for t, o in r.idref_a]
    r.idref = [(t, mv(o)) for t, o in r.idref]
    r.external = [(xi, mv(so), (mv(do) if xi == si else do)) for xi, so, do in r.external]
    s.reloc = R.write(r, 'le')
    for j, x in enumerate(PD.sections):
        if j == si or not x.reloc: continue
        xr = R.parse(bytes(x.reloc), 'le')
        if any(xi == si for xi, _, _ in xr.external):
            xr.external = [(xi, so, (mv(do) if xi == si else do)) for xi, so, do in xr.external]
            x.reloc = R.write(xr, 'le')
    s.data = bytes(nd)
    return delta, mv


def proves(before, E, si, L, n, nxt, new, mv):
    """the written DRM E = before with exactly the planned list re-spaced"""
    if len(E.sections) != len(before.sections): return False
    for j, (a, b) in enumerate(zip(before.sections, E.sections)):
        if (a.type, a.id) != (b.type, b.id): return False
        if j != si:
            if bytes(a.data or b'') != bytes(b.data or b''): return False
            ra, rb = R.parse(bytes(a.reloc or b''), 'le'), R.parse(bytes(b.reloc or b''), 'le')
            ra.external = [(xi, so, (mv(do) if xi == si else do)) for xi, so, do in ra.external]
            if ra != rb: return False
            continue
        nxt2 = a16(L + n * PS)
        exp = bytes(a.data[:L]) + b''.join(new) + bytes(nxt2 - L - n * PS) + bytes(a.data[nxt:])
        if bytes(b.data) != exp: return False
        rb = R.parse(bytes(b.reloc), 'le')
        if R.check(rb, len(b.data)): return False
        m = model_list(b.data, b.reloc, 'le')
        if m is None or m[:2] != (L, n) or stride(*m) != PS: return False
    return True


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


def has_short_list(PD):
    for s in PD.sections:
        if s.type == 7 and s.data:
            m = model_list(s.data, s.reloc, 'le')
            if m is not None and stride(*m) == XS: return True
    return False


def run_tree(tree, write, report, out_dir=None):
    st, rows, bad, written = collections.Counter(), [], 0, []
    for p in drms(tree):
        rel = os.path.relpath(p, tree)
        try:
            raw = open(p, 'rb').read()
            PD = DW.read(raw, 'le')
            for s in PD.sections:
                if s.type == 7 and s.data and model_list(s.data, s.reloc, 'le') is not None: st['lists seen'] += 1
            if not has_short_list(PD): continue
            XD = xbox(p, tree)
            if XD is None: st['DRMs with a 0x24 list but no Xbox source (kept)'] += 1; continue
            plan = plan_pair(XD, PD, st)
        except Exception as ex:
            st['DRMs not read'] += 1; print('%s: not read (%s)' % (p, ex)); continue
        if not plan: continue
        st['DRMs with changes'] += 1; st['lists re-spaced'] += len(plan)
        for si, sid, L, n, nxt, new, old in plan:
            st['records re-spaced'] += n
            rows.append(dict(drm=rel.replace('\\', '/'), section=si, dtp=sid, start=L, count=n, next_block=nxt,
                             next_block_new=a16(L + n * PS), size_old=len(PD.sections[si].data),
                             size_new=len(PD.sections[si].data) + a16(L + n * PS) - nxt,
                             records_old=[o.hex() for o in old], records_new=[w.hex() for w in new]))
            print('  %s DTP %d: %d records at +0x%x, length 0x24 -> 0x28, next block +0x%x -> +0x%x, size %d -> %d' % (
                os.path.basename(p), sid, n, L, nxt, a16(L + n * PS), len(PD.sections[si].data),
                len(PD.sections[si].data) + a16(L + n * PS) - nxt))
            for k in range(n): print('    record %d: %s -> %s' % (k, old[k].hex(), new[k].hex()))
        if not write: continue
        before = DW.read(raw, 'le')
        ok = True
        for si, sid, L, n, nxt, new, old in plan:
            mid = DW.read(PD.write('le'), 'le')
            _, mv = widen(PD, si, L, n, nxt, new)
            if not proves(mid, DW.read(PD.write('le'), 'le'), si, L, n, nxt, new, mv): ok = False
        out = PD.write('le')
        if raw[:4] == b'CDRM': out = DW.cdrm_encode(out, 'le')
        E = DW.read(out, 'le')
        if not ok or len(E.sections) != len(before.sections):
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
                       rows=rows), open(report, 'w'), indent=1)
    return st, bad, written


def rescan(written, tree):
    """lists still planned in the written files (0 = the step is idempotent on its own output)"""
    left = 0
    for rel, dst in written:
        PD = DW.read(open(dst, 'rb').read(), 'le')
        n = plan_pair(xbox(os.path.join(tree, rel), tree), PD, collections.Counter()) if has_short_list(PD) else []
        if n: print('RE-SCAN %s: %d list(s) left' % (rel, len(n)))
        left += len(n)
    print('re-scan: %d file(s), %d list(s) left' % (len(written), left))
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
        return 1 if st.get('lists re-spaced') or st.get('DRMs not read') else 0
    if (argv[0] == 'apply' and len(argv) == 2) or (argv[0] == 'fix' and len(argv) == 3):
        st, bad, written = run_tree(argv[1], True, rep, argv[2] if argv[0] == 'fix' else None)
        left = rescan(written, argv[1])
        print('%s: %d file(s) written, %d list(s), %d refused, %d not read, re-scan %d left'
              % (argv[0], len(written), st.get('lists re-spaced', 0), bad, st.get('DRMs not read', 0), left))
        return 1 if bad or left or st.get('DRMs not read') else 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
