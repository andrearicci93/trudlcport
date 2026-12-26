"""Data step "rottarget" (2026-12-10): camera orientation records (script member type `rotationtarget`) of DLC scripts
from the Xbox original: the two flag bytes in their Xbox place, the six curve floats byte-swapped.

Why: the DLC scripts end a cutscene with "move Lara" and then the camera command gamebase f54 (PC native 0x7980a0 ->
0x7767e0, Xbox 0x824a3a70). It copies the 0x1c-byte init record of a `rotationtarget` member (PC type script 221,
"game/script/camera/camera | rotationtarget") and hands the camera manager (vf+0x4c, PC 0x5e82f0 = Xbox 0x822ad630)
  +0x00 yaw curve   {f32 target degrees, f32 rate, f32}   only when the BYTE at +0x18 is not 0
  +0x0c pitch curve {f32 target degrees, f32 rate, f32}   only when the BYTE at +0x19 is not 0
  +0x1a / +0x1b padding
(PC 0x7767e8 `mov cl,[esp+0x25]` / 0x776803 `mov cl,[esp+0x24]`; Xbox 0x824a3a70 `lbz r10,0x68(r1)` / `lbz r10,0x69(r1)`
on the copy at r1+0x50: the same bytes on both). The converter swapped the word +0x18 as one u32: Xbox `01 01 00 00`
-> PC `00 00 01 01`. The flags then sit on the padding, f54 does nothing, and the camera keeps the steep angle it has
after Lara was moved (DLC 1 intro end, DLC 2 ceremony visit 2 flashback return: about -60 degrees). In a few records the
yaw target also went through the Symbol map (Xbox 0x420c0000 = 35.0 -> PC 0x000043ec).

Rule (only what the natives prove):
  flags  PC bytes +0x18..+0x1b = the Xbox bytes +0x18..+0x1b unchanged (u8, u8, two padding bytes)
  curves PC word +0x00..+0x14  = the Xbox word byte-swapped (f32); a non-finite Xbox float is refused (kept, counted)
Words that already hold the wanted value are counted, not written. Scripts are paired with their Xbox source by
tools/dlc_script_pairs.py (id map, renumbered ids, name Symbol); scripts whose PC bytes are a PC base copy (route
pc_copy) are not touched. A record is only touched where the PC member entry, its init node and the 0x1c-byte record
sit at the same offsets in the Xbox section (same tag, same init pointer, same record pointer, Xbox type script that
maps to PC 221).

Usage (from the repository root; read-only except fix / apply):
  python -I tools/rottarget_fix.py proof TREE [--pack P] [--report R.json]
        checks the layout on the Xbox originals of TREE (every record: flag bytes +0x18 / +0x19 in {0, 1}, padding 0,
        six finite floats) and on the base pairs (generalbank Xbox <-> PC, if they hold such records: PC = rule);
        exit 1 on a record that breaks the layout or a base pair that breaks the rule
  python -I tools/rottarget_fix.py scan TREE [--pack P] [--report R.json]
        the records / words the step would change (nothing written); exit 1 when any
  python -I tools/rottarget_fix.py fix TREE OUT_DIR [--pack P] [--report R.json]
        changed files go to OUT_DIR/<relative path> (only the planned bytes; relocations, headers and every other byte
        kept, each written file re-read and compared), then the written files are scanned again; the input tree is
        never written. Exit 1 on a write that does not prove or a re-scan that still plans words
  python -I tools/rottarget_fix.py apply TREE [--pack P] [--report R.json]
        the same, written in place
TREE: a mods folder of converted PC DRMs (DLC scripts keep the Xbox offsets). The Xbox source of a name is found the
way tools/convert_dlc.py finds it (pack11 before pack10); --pack P moves pack P to the front (TRUDLC_PACK_FIRST).
"""
import sys, os, struct, collections, json, hashlib, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_write as DW, drm_reloc as R, script_conv as SC
from settings import shown

ROTATIONTARGET_PC = 221     # PC type script 'game/script/camera/camera | rotationtarget'
MEMBER_SIZE = 0x14          # script member / arg / local entry
RECORD = 0x1c               # 6 f32 + flag bytes yaw / pitch + 2 padding bytes
FLAGS = 0x18
_IDS = None


def ids():
    global _IDS
    if _IDS is None:
        import dlc_generic as DG
        _IDS = DG.DlcIds()
    return _IDS


def xbox_sections(name, cache):
    """all Xbox sections of the DRM's source (list of drm.sections_with_data dicts, [] when none)"""
    if name not in cache:
        import convert_dlc as CD
        from drm import cdrm_decode, sections_with_data
        raw, _ = CD.raw_dlc(name)
        cache[name] = sections_with_data(cdrm_decode(raw, 'be'), 'be')[1] if raw else []
    return cache[name]


def records(data, reloc, e, type_ok):
    """[(array name, entry offset, init node offset, record offset)] of every member / arg / local whose type script
    passes type_ok and whose init node points to a record"""
    rel = R.parse(reloc, e)
    internal = dict(rel.internal)
    W = SC.Walk(data, rel, e).run()
    f = '<I' if e == 'le' else '>I'
    out = []
    for arr, table, count, size in W.arrays:
        if size != MEMBER_SIZE: continue
        for k in range(count):
            a = table + k * MEMBER_SIZE
            if not type_ok(struct.unpack_from(f, data, a + 8)[0]): continue
            node = internal.get(a + 0x10)
            rec = internal.get(node) if node is not None else None
            if rec is None or rec + RECORD > len(data): continue
            out.append((arr, a, node, rec))
    return out, internal


def member_name(d, a, e):
    return struct.unpack_from('<H' if e == 'le' else '>H', d, a + (0xc if e == 'le' else 0xe))[0]


def swap(w):
    return w[::-1]


def wanted(xd, rec):
    """the PC record (28 bytes) for the Xbox record at rec, or (None, reason)"""
    out = bytearray()
    for k in range(6):
        xw = bytes(xd[rec + 4 * k:rec + 4 * k + 4])
        if not math.isfinite(struct.unpack('>f', xw)[0]): return None, 'Xbox float +0x%x not finite' % (4 * k)
        out += swap(xw)
    out += bytes(xd[rec + FLAGS:rec + RECORD])
    return bytes(out), None


def layout_ok(xd, rec):
    """Xbox record: flag bytes in {0, 1}, padding 0, six finite floats"""
    fl = xd[rec + FLAGS:rec + RECORD]
    if fl[0] > 1 or fl[1] > 1 or fl[2] or fl[3]: return False
    return all(math.isfinite(v) for v in struct.unpack_from('>6f', xd, rec))


def plan_drm(path, cache, st, raw=None):
    """(DRM, [(section index, record offset, old 28 bytes, new 28 bytes, script id, member name, Xbox 28 bytes)])"""
    import dlc_script_pairs as SP
    I = ids()
    D = DW.read(raw if raw is not None else open(path, 'rb').read(), 'le')
    out, pm = [], None
    for si, s in enumerate(D.sections):
        if s.type != 8 or not s.data: continue
        recs, _ = records(s.data, s.reloc, 'le', lambda t: t == ROTATIONTARGET_PC)
        if not recs: continue
        st['scripts with rotationtarget records'] += 1
        if pm is None:
            pm, pst = SP.pairs(xbox_sections(os.path.basename(path), cache), D, I)
            for k, v in pst.items(): st['pairing: ' + k] += v
        x, route = pm.get(si, (None, None))
        if x is None: st['records in scripts without an Xbox section (kept)'] += len(recs); continue
        if route == 'pc_copy': st['records in PC base copies (route pc_copy, kept)'] += len(recs); continue
        xd = x['data']
        xrecs, _ = records(xd, x['reloc'], 'be', lambda t: I(8, t) == ROTATIONTARGET_PC)
        xat = {(a, node, rec) for _, a, node, rec in xrecs}
        for arr, a, node, rec in recs:
            st['rotationtarget records (%s)' % arr] += 1
            if (a, node, rec) not in xat:
                st['records not at the Xbox offsets (kept)'] += 1; continue
            if struct.unpack_from('<I', s.data, a)[0] != struct.unpack_from('>I', xd, a)[0]:
                st['records whose Xbox entry has another tag (kept)'] += 1; continue
            if not layout_ok(xd, rec):
                st['records whose Xbox bytes break the layout (kept)'] += 1; continue
            new, why = wanted(xd, rec)
            if new is None: st['records refused: ' + why] += 1; continue
            old = bytes(s.data[rec:rec + RECORD])
            if new == old: st['records already right'] += 1; continue
            out.append((si, rec, old, new, s.id, member_name(s.data, a, 'le'), bytes(xd[rec:rec + RECORD])))
    return D, out


def changes(old, new):
    """names of the parts that differ: flags and the curve words"""
    parts = ['flags'] if old[FLAGS:] != new[FLAGS:] else []
    parts += ['+0x%x' % (4 * k) for k in range(6) if old[4 * k:4 * k + 4] != new[4 * k:4 * k + 4]]
    return parts


def drms(tree):
    for r, _, fs in os.walk(tree):
        for f in sorted(fs):
            if f.lower().endswith('.drm'): yield os.path.join(r, f)


def row(p, plan_item):
    si, rec, old, new, sid, nm, xw = plan_item
    yaw, yr, y3, pit, pr, p3 = struct.unpack('<6f', new[:24])
    return dict(drm=os.path.basename(p), script=sid, member=nm, record=rec, old=old.hex(), new=new.hex(), xbox=xw.hex(),
                parts=changes(old, new), yaw=[yaw, yr, y3, new[FLAGS]], pitch=[pit, pr, p3, new[FLAGS + 1]])


def proves(before, E, want):
    """the written DRM E = before with exactly the planned bytes changed"""
    if len(E.sections) != len(before.sections): return False
    for si, (a, b) in enumerate(zip(before.sections, E.sections)):
        if (a.type, a.id, a.reloc) != (b.type, b.id, b.reloc) or len(a.data) != len(b.data): return False
        exp = bytearray(a.data)
        for (wsi, rec), new in want.items():
            if wsi == si: exp[rec:rec + RECORD] = new
        if bytes(b.data) != bytes(exp): return False
    return True


def run_tree(tree, write, report, out_dir=None):
    """plan (and with write: write) every DRM of tree -> (stats, files that did not prove, [(relative path, file)])"""
    cache, st, rows, bad, written = {}, collections.Counter(), [], 0, []
    for p in drms(tree):
        try:
            D, plan = plan_drm(p, cache, st)
        except Exception as ex:
            st['DRMs not read'] += 1; print('%s: not read (%s)' % (p, ex)); continue
        if not plan: continue
        st['DRMs with changes'] += 1; st['records changed'] += len(plan)
        for item in plan:
            r = row(p, item); rows.append(r)
            st['words changed'] += len(r['parts'])
            for q in r['parts']: st['changed: %s' % ('flags word +0x18' if q == 'flags' else 'curve word ' + q)] += 1
            print('  %s script %d m+%d rec +0x%x: %s -> %s (%s)' % (r['drm'], r['script'], r['member'], r['record'],
                                                                   r['old'][48:], r['new'][48:], ', '.join(r['parts'])))
        print('%s: %d record(s) (scripts %s)' % (os.path.basename(p), len(plan),
                                                ','.join(sorted({str(x[4]) for x in plan}))))
        if not write: continue
        old_raw = open(p, 'rb').read()
        before = DW.read(old_raw, 'le')
        for si, rec, _, new, *_ in plan:
            s = D.sections[si]
            d = bytearray(s.data); d[rec:rec + RECORD] = new; s.data = bytes(d)
        raw = DW.cdrm_encode(D.write('le'), 'le')
        if not proves(before, DW.read(raw, 'le'), {(si, rec): new for si, rec, _, new, *_ in plan}):
            bad += 1; print('%s: write does NOT prove - file left unchanged' % p); continue
        rel = os.path.relpath(p, tree)
        dst = os.path.join(out_dir, rel) if out_dir else p
        os.makedirs(os.path.dirname(dst) or '.', exist_ok=True)
        open(dst, 'wb').write(raw)
        written.append((rel, dst))
        st['DRMs written'] += 1
        print('%s: written, md5 %s (before %s)' % (rel, hashlib.md5(raw).hexdigest(), hashlib.md5(old_raw).hexdigest()))
    for k in sorted(st): print('  %-60s %d' % (k, st[k]))
    if report:
        json.dump(dict(tree=shown(tree), write=write, out=out_dir and shown(out_dir), stats=dict(st),
                       rows=rows), open(report, 'w'), indent=1)
    return st, bad, written


def rescan(written):
    """records still planned in the written files (0 = the step is idempotent on its own output)"""
    st, left = collections.Counter(), 0
    for rel, dst in written:
        _, plan = plan_drm(dst, {}, st)
        if plan: print('RE-SCAN %s: %d record(s) left' % (rel, len(plan)))
        left += len(plan)
    print('re-scan: %d file(s), %d record(s) left' % (len(written), left))
    return left


def base_pairs(st, bad):
    """generalbank Xbox <-> PC: rotationtarget records of scripts with the same name Symbol; PC must equal the rule"""
    import script_func_list as FL
    I = ids()
    X, _ = FL.sections('xbox:generalbank.drm')
    P, _ = FL.sections('pc:generalbank.drm')
    st['base: Xbox scripts with rotationtarget records'] += 0      # shown as 0 when the base has none
    pmap = {}
    for t, sid, d, rl in P:
        if t == 8 and d: pmap.setdefault(struct.unpack_from('<HH', d, 8), []).append((d, rl))
    for t, sid, xd, xrl in X:
        if t != 8 or not xd: continue
        xr, _ = records(xd, xrl, 'be', lambda q: I(8, q) == ROTATIONTARGET_PC)
        if not xr: continue
        a, b = struct.unpack_from('>HH', xd, 8)
        cand = pmap.get((I.sym(a), I.sym(b)))
        st['base: Xbox scripts with rotationtarget records'] += 1
        if not cand or len(cand) > 1: st['base: no single PC script of the same name'] += 1; continue
        pd, prl = cand[0]
        pr, _ = records(pd, prl, 'le', lambda q: q == ROTATIONTARGET_PC)
        if len(pr) != len(xr): st['base: other record count on the PC (skipped)'] += 1; continue
        for (_, _, _, xo), (_, _, _, po) in zip(xr, pr):
            st['base: record pairs'] += 1
            new, _ = wanted(xd, xo)
            if new == bytes(pd[po:po + RECORD]): st['base: record pairs = rule'] += 1; continue
            bad.append('base script %d: Xbox %s PC %s' % (sid, bytes(xd[xo:xo + RECORD]).hex(), bytes(pd[po:po + RECORD]).hex()))


def proof(tree, report):
    """layout of every Xbox record behind TREE's rotationtarget members + the base pairs"""
    I = ids()
    st, bad, cache, rows = collections.Counter(), [], {}, []
    for p in drms(tree):
        name = os.path.basename(p)
        xs = xbox_sections(name, cache)
        for x in xs:
            if x['type'] != 8 or x['data'] is None: continue
            xr, _ = records(x['data'], x['reloc'], 'be', lambda q: I(8, q) == ROTATIONTARGET_PC)
            for arr, a, node, rec in xr:
                xd = x['data']
                st['Xbox records (%s)' % arr] += 1
                fl = bytes(xd[rec + FLAGS:rec + RECORD])
                st['Xbox flag bytes %s' % fl.hex(' ')] += 1
                rows.append(dict(drm=name, xbox_script=x['id'], member=member_name(xd, a, 'be'), record=rec,
                                 xbox=bytes(xd[rec:rec + RECORD]).hex()))
                if not layout_ok(xd, rec): bad.append('%s Xbox script %d rec +0x%x: %s' % (name, x['id'], rec, fl.hex()))
        cache.pop(name, None)
    try:
        base_pairs(st, bad)
    except SystemExit as ex:
        st['base pairs not read'] += 1; print('base pairs not read: %s' % ex)
    for k in sorted(st): print('  %-60s %d' % (k, st[k]))
    for b in bad: print('LAYOUT / RULE BREAK: %s' % b)
    print('proof: %d Xbox record(s), %d break(s)' % (sum(v for k, v in st.items() if k.startswith('Xbox records')),
                                                     len(bad)))
    if report: json.dump(dict(stats=dict(st), breaks=bad, rows=rows), open(report, 'w'), indent=1)
    return 1 if bad else 0


def main(argv):
    if not argv:
        print(__doc__); return 2
    rep = None
    if '--report' in argv: k = argv.index('--report'); rep = argv[k + 1]; del argv[k:k + 2]
    if '--pack' in argv:
        k = argv.index('--pack'); os.environ['TRUDLC_PACK_FIRST'] = argv[k + 1]; del argv[k:k + 2]
    if argv[0] == 'fix' and len(argv) == 3 and os.path.abspath(argv[2]) == os.path.abspath(argv[1]):
        print('OUT_DIR must not be the input tree (use apply to write in place)'); return 2
    if argv[0] == 'proof' and len(argv) == 2:
        return proof(argv[1], rep)
    if argv[0] == 'scan' and len(argv) == 2:
        st, _, _ = run_tree(argv[1], False, rep)
        return 1 if st.get('records changed') or st.get('DRMs not read') else 0
    if (argv[0] == 'apply' and len(argv) == 2) or (argv[0] == 'fix' and len(argv) == 3):
        st, bad, written = run_tree(argv[1], True, rep, argv[2] if argv[0] == 'fix' else None)
        left = rescan(written)
        print('%s: %d file(s) written, %d records, %d refused, %d not read, re-scan %d record(s) left'
              % (argv[0], len(written), st.get('records changed', 0), bad, st.get('DRMs not read', 0), left))
        return 1 if bad or left or st.get('DRMs not read') else 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
