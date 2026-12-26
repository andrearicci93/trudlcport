"""Data step "jumpflags" (2026-12-10): the flag word +0x2c of the jump records in the player block of DLC player DRMs
from the Xbox original, byte-swapped as one u32.

Why: the player block P (the target of the player object DTP's relocated pointer +0xc8, 0x1034 bytes, air maximum
s16 +0xf8 = 4000) holds the jump table: count s32 P+0xde4, P+0xde8 -> {u32 id, X*}, each jump record X 0xfc bytes
(lookup 0x6f1950(id)). The word X+0x2c is a bit field. The jump target search reads it at 0x771c96:
  00771c8d  cmp  dword ptr [ebx + 0xc94], 0      ; Lara hangs on a ledge box?
  00771c96  test byte ptr [edi + 0x2c], 0x10      ; bit 0x10 set -> the hang box is NOT excluded
  00771ca7  test byte ptr [edi + 0x2c], 0x20      ; bit 0x20 -> the whole hang box is excluded (segment -1)
  00771cc6  call 0x780e00                         ; exclusion list {box, segment}
The converter's learned type-7 word table classed +0x2c as a DTP id in the DLC 2 player `doppelganger_casual`
(DTP 20212, 111 records) and sent it through the DTP id map: Xbox 0x00000420 (1056 = bits 0x400 | 0x20) -> PC
0x00000359 (857 = 0x200 | 0x100 | 0x40 | 0x10 | 0x8 | 0x1; the base map pairs Xbox DTP 1056 with PC DTP 857). 17 jump
kinds then lose "exclude the whole hang box" and gain "keep the hang box": at the end of a ledge piece of a round tub
the target search finds Lara's own ledge (T+0xa64 == T+0xc94), condition 610 holds and the chart leaves the shimmy
for the ledge end jump #522 / #523 (issue #68, goo room). Seven other bits change with it (gravity 0x400, 0x200, 0x100,
probe list 0x40, stick scale 0x8, 0x1).

Rule (proven on the base player pairs, `proof`): PC word X+0x2c = the Xbox word X+0x2c byte-swapped (u32). Records are
paired by their jump id; a DRM is only touched where both sides have a player block of the base length, the same
record count and the same ids. Words already right are counted, not written; no other word is touched.
dlc_doppel_costume_a.drm has no Xbox DRM (tools/doppel_costume_clone.py builds it from the converted doppelganger_casual,
only the object id differs) and carries the same 17 words; it is paired with the doppelganger_casual Xbox original
(ALIASES), so both files get the same words and the clone still equals its source but for the recipe. fix / apply
write such a clone after every other file (after its source), because the clone gate of doppel_costume_clone.py check
requires the clone to be newer than its source.

Usage (from the repository root; read-only except fix / apply):
  python -I tools/jump_flags_fix.py proof [--report R.json]
        base player pairs (Xbox layer2 / layer1, PC patch / bigfile: lara, lara_casual, lara_bikini, lara_wetsuit_cold,
        lara_snow_light): every jump record must be paired and every PC +0x2c word must be the Xbox word byte-swapped;
        exit 1 on a break or when no pair could be read
  python -I tools/jump_flags_fix.py scan TREE [--pack P] [--report R.json]
        the words the step would change (nothing written); exit 1 when any
  python -I tools/jump_flags_fix.py fix TREE OUT_DIR [--pack P] [--report R.json]
        changed files go to OUT_DIR/<relative path> (only the planned bytes; relocations, headers and every other byte
        kept, each written file re-read and compared), then the written files are scanned again; the input tree is
        never written. Exit 1 on a write that does not prove or a re-scan that still plans words
  python -I tools/jump_flags_fix.py apply TREE [--pack P] [--report R.json]
        the same, written in place
TREE: a mods folder of converted PC DRMs. The Xbox source of a name is found the way tools/convert_dlc.py finds it;
--pack P moves pack P to the front (TRUDLC_PACK_FIRST).
"""
import sys, os, struct, collections, json, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_write as DW, drm_reloc as R
from settings import shown

AIR = 4000                  # s16 P+0xf8 of every player block
BLOCK = 0x1034              # player block length of the base pairs
COUNT, TABLE = 0xde4, 0xde8 # jump table: s32 count, pointer to {u32 id, X*}
REC = 0xfc                  # jump record length
FLAGS = 0x2c                # the flag word this step sets
BASE = ('lara', 'lara_casual', 'lara_bikini', 'lara_wetsuit_cold', 'lara_snow_light')
# no Xbox DRM of its own: tools/doppel_costume_clone.py builds it from the converted doppelganger_casual (only the
# object id differs), so it carries the same jump table and is paired with that Xbox original
ALIASES = {'dlc_doppel_costume_a.drm': 'doppelganger_casual.drm'}


def block(D, e):
    """(section index, block offset) of the player block, or None"""
    f = '>' if e == 'be' else '<'
    for k, s in enumerate(D.sections):
        if s.type != 7 or not s.reloc or not s.data or len(s.data) < 0xcc: continue
        internal = R.parse(bytes(s.reloc), e).internal
        t = dict(internal).get(0xc8)
        if t is None or t + BLOCK > len(s.data): continue
        if struct.unpack_from(f + 'h', s.data, t + 0xf8)[0] != AIR: continue
        nxt = [b for _, b in internal if b > t]
        if (min(nxt) if nxt else len(s.data)) - t != BLOCK: continue
        return k, t
    return None


def jump_records(D, e):
    """(section index, [(jump id, record offset)]) in table order, or None"""
    b = block(D, e)
    if b is None: return None
    k, t = b
    s = D.sections[k]
    f = '>' if e == 'be' else '<'
    internal = dict(R.parse(bytes(s.reloc), e).internal)
    n = struct.unpack_from(f + 'i', s.data, t + COUNT)[0]
    arr = internal.get(t + TABLE)
    if arr is None or n <= 0: return k, []
    out = []
    for j in range(n):
        x = internal.get(arr + 8 * j + 4)
        if x is None or x + REC > len(s.data): return None
        out.append((struct.unpack_from(f + 'I', s.data, arr + 8 * j)[0], x))
    return k, out


def wanted(xd, xrec):
    return bytes(xd[xrec + FLAGS:xrec + FLAGS + 4])[::-1]


def plan_pair(XD, PD, st):
    """[(section index, word offset, old 4 bytes, new 4 bytes, jump id)] for one Xbox / PC pair"""
    jx, jp = jump_records(XD, 'be'), jump_records(PD, 'le')
    if jx is None and jp is None: return []
    st['DRMs with a player block'] += 1
    if jx is None or jp is None:
        st['DRMs with a player block on one side only (kept)'] += 1; return []
    (xk, xr), (pk, pr) = jx, jp
    if [i for i, _ in xr] != [i for i, _ in pr]:
        st['DRMs whose jump ids differ from the Xbox (kept)'] += 1; return []
    xd, pd = XD.sections[xk].data, PD.sections[pk].data
    out = []
    for (jid, xo), (_, po) in zip(xr, pr):
        st['jump records'] += 1
        new, old = wanted(xd, xo), bytes(pd[po + FLAGS:po + FLAGS + 4])
        if new == old: st['flag words already right'] += 1; continue
        out.append((pk, po + FLAGS, old, new, jid))
    return out


def drms(tree):
    """the DRMs of the tree; the clones of ALIASES last, so that fix / apply write a clone after its source
    (doppel_costume_clone.py check: 'source is newer than the clone')"""
    found = []
    for r, _, fs in os.walk(tree):
        for f in sorted(fs):
            if f.lower().endswith('.drm'): found.append(os.path.join(r, f))
    return sorted(found, key=lambda p: os.path.basename(p).lower() in ALIASES)


def xbox(path, tree, st=None):
    """the Xbox original of a tree file as drm_write.Drm, or None; a file with no Xbox DRM of its own that
    tools/doppel_costume_clone.py builds from another file is paired with that file's Xbox original (ALIASES)"""
    import convert_dlc as CD
    rel = os.path.relpath(path, tree).replace('/', '\\')
    raw, _ = CD.raw_dlc(rel)
    if raw is None: raw, _ = CD.raw_dlc(os.path.basename(path))
    if raw is None and os.path.basename(path).lower() in ALIASES:
        raw, _ = CD.raw_dlc(ALIASES[os.path.basename(path).lower()])
        if raw is not None and st is not None: st['player DRMs paired through ALIASES (clone source)'] += 1
    return DW.read(raw, 'be') if raw else None


def proves(before, E, want):
    """the written DRM E = before with exactly the planned words changed"""
    if len(E.sections) != len(before.sections): return False
    for si, (a, b) in enumerate(zip(before.sections, E.sections)):
        if (a.type, a.id, bytes(a.reloc or b'')) != (b.type, b.id, bytes(b.reloc or b'')): return False
        if len(a.data or b'') != len(b.data or b''): return False
        exp = bytearray(a.data or b'')
        for (wsi, off), new in want.items():
            if wsi == si: exp[off:off + 4] = new
        if bytes(b.data or b'') != bytes(exp): return False
    return True


def run_tree(tree, write, report, out_dir=None):
    st, rows, bad, written = collections.Counter(), [], 0, []
    for p in drms(tree):
        try:
            raw = open(p, 'rb').read()
            PD = DW.read(raw, 'le')
            if jump_records(PD, 'le') is None: continue
            XD = xbox(p, tree, st)
        except Exception as ex:
            st['DRMs not read'] += 1; print('%s: not read (%s)' % (p, ex)); continue
        if XD is None: st['player DRMs without an Xbox source (kept)'] += 1; continue
        plan = plan_pair(XD, PD, st)
        if not plan: continue
        rel = os.path.relpath(p, tree)
        st['DRMs with changes'] += 1; st['flag words changed'] += len(plan)
        for si, off, old, new, jid in plan:
            st['changed %s -> %s' % (old.hex(), new.hex())] += 1
            rows.append(dict(drm=rel.replace('\\', '/'), section=si, dtp=PD.sections[si].id, offset=off, jump_id=jid,
                             old=old.hex(), new=new.hex()))
            print('  %s DTP %d jump %d +0x%x: %s -> %s' % (os.path.basename(p), PD.sections[si].id, jid, off, old.hex(),
                                                          new.hex()))
        print('%s: %d flag word(s)' % (rel, len(plan)))
        if not write: continue
        before = DW.read(raw, 'le')
        for si, off, _, new, _ in plan:
            s = PD.sections[si]
            d = bytearray(s.data); d[off:off + 4] = new; s.data = bytes(d)
        out = DW.cdrm_encode(PD.write('le'), 'le')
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
                       rows=rows), open(report, 'w'), indent=1)
    return st, bad, written


def rescan(written, tree):
    """words still planned in the written files (0 = the step is idempotent on its own output)"""
    left = 0
    for rel, dst in written:
        XD = xbox(os.path.join(tree, rel), tree)
        plan = plan_pair(XD, DW.read(open(dst, 'rb').read(), 'le'), collections.Counter())
        if plan: print('RE-SCAN %s: %d word(s) left' % (rel, len(plan)))
        left += len(plan)
    print('re-scan: %d file(s), %d word(s) left' % (len(written), left))
    return left


def proof(report):
    """base player pairs: every PC flag word +0x2c = the Xbox word byte-swapped"""
    import chunkdoll_record_fix as CR
    st, bad, rows = collections.Counter(), [], []
    for nm in BASE:
        XD, xs = CR.load_named(nm, ('xbase2', 'xbase'), 'be')
        PD, ps = CR.load_named(nm, ('pcpatch', 'pcbig'), 'le')
        if XD is None or PD is None:
            st['base pairs not read'] += 1; print('base %s: Xbox %s PC %s - not read' % (nm, xs, ps)); continue
        jx, jp = jump_records(XD, 'be'), jump_records(PD, 'le')
        if jx is None or jp is None:
            bad.append('%s: no player block / jump table on one side' % nm); continue
        (xk, xr), (pk, pr) = jx, jp
        if [i for i, _ in xr] != [i for i, _ in pr]:
            bad.append('%s: jump ids differ (Xbox %d, PC %d records)' % (nm, len(xr), len(pr))); continue
        st['base pairs'] += 1
        xd, pd = XD.sections[xk].data, PD.sections[pk].data
        for (jid, xo), (_, po) in zip(xr, pr):
            st['base jump records'] += 1
            x4, p4 = bytes(xd[xo + FLAGS:xo + FLAGS + 4]), bytes(pd[po + FLAGS:po + FLAGS + 4])
            st['base Xbox flag word %s' % x4.hex()] += 1
            if p4 == x4[::-1]: st['base flag words = rule'] += 1; continue
            bad.append('%s jump %d: Xbox %s PC %s' % (nm, jid, x4.hex(), p4.hex()))
        rows.append(dict(base=nm, xbox=xs, pc=ps, records=len(xr), xbox_dtp=XD.sections[xk].id, pc_dtp=PD.sections[pk].id))
    for k in sorted(st): print('  %-60s %d' % (k, st[k]))
    for b in bad: print('RULE BREAK: %s' % b)
    if not st['base pairs']: bad.append('no base pair read')
    print('proof: %d base pair(s), %d jump record(s), %d break(s)' % (st['base pairs'], st['base jump records'], len(bad)))
    if report: json.dump(dict(stats=dict(st), breaks=bad, pairs=rows), open(report, 'w'), indent=1)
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
    if argv[0] == 'proof' and len(argv) == 1:
        return proof(rep)
    if argv[0] == 'scan' and len(argv) == 2:
        st, _, _ = run_tree(argv[1], False, rep)
        return 1 if st.get('flag words changed') or st.get('DRMs not read') else 0
    if (argv[0] == 'apply' and len(argv) == 2) or (argv[0] == 'fix' and len(argv) == 3):
        st, bad, written = run_tree(argv[1], True, rep, argv[2] if argv[0] == 'fix' else None)
        left = rescan(written, argv[1])
        print('%s: %d file(s) written, %d flag words, %d refused, %d not read, re-scan %d word(s) left'
              % (argv[0], len(written), st.get('flag words changed', 0), bad, st.get('DRMs not read', 0), left))
        return 1 if bad or left or st.get('DRMs not read') else 0
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
