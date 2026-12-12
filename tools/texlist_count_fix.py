#!/usr/bin/env python3
"""texlist_count_fix.py - the group counts of the object texture list in already converted DLC DRMs (scan / fix).

What: the object data DTP (type 7, named by the object section's +8 id reference, docs/ENGINE.md) holds at +0x64 a u16
group count and at +0x68 an internal pointer to the groups {u32 n; u32 texture id[n]}. After an object load tru.exe
0x52b360 (called from 0x54e89c) walks every group and masks each id with 0x1fff, in place. A count left in Xbox byte
order (4 -> 0x04000000) makes the walk run off the section: write AV at 0x52b4a0.

Seen: B288 (the pack11 copy of `dlc_fx_cine_thrall_death`, DTP 20369): group 4 of 7 has n = 0x04000000; the word
was padding in the pack10 copy, so the converter's learned layout had no class for it. Crash at 0x52b4a0 on entering
`dlc2_ceremony_room`, in game 2026-12-09 (with and without plugins).

Rule `texcount` (per group, from the relocations, nothing typed in): a count word is never relocated, and the ids
that follow it are kind-A id references of type 5 (texture). PC n = the number of consecutive type-5 references
right after the count word -> ok; byte-swapped n equal to that number -> fix (the word gets the swapped value);
anything else, a pointer outside the section or a walk that leaves it -> UNEXPECTED (never written, exit 1).

Modes (from the repository root; read-only except `fix`):
  python -I tools/texlist_count_fix.py scan TREE      exit 1 when a count is to fix or UNEXPECTED
  python -I tools/texlist_count_fix.py fix TREE OUT_DIR
        changed files go to OUT_DIR/<relative path> (each write proven: only the planned bytes differ, headers and
        relocations equal), then OUT_DIR is re-scanned. The input tree is never written.
"""
import sys, os, glob, struct
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_write as DW, drm_reloc as R


def bswap(w): return struct.unpack('<I', struct.pack('>I', w))[0]


def plan(PD):
    """-> rows (section index, offset, old u32, new u32 or None, state, text) for every group of every object texture list"""
    byid = {}
    for k, s in enumerate(PD.sections): byid.setdefault((s.type, s.id), k)
    rows = []
    for s in PD.sections:
        if s.type != 11 or len(s.data) < 12: continue
        r = R.parse(s.reloc, 'le')
        if r.id_offsets().get(8) != 7: continue
        k = byid.get((7, struct.unpack_from('<I', s.data, 8)[0]))
        if k is None: continue
        D = PD.sections[k]; d = D.data
        if len(d) < 0x6c: continue
        cnt = struct.unpack_from('<H', d, 0x64)[0]
        if not cnt: continue
        rd = R.parse(D.reloc, 'le'); ptrs = set(rd.pointer_offsets()) | set(rd.id_offsets())
        tex = {o for t, o in rd.idref_a if t == 5}
        p = dict(rd.internal).get(0x68)
        if p is None or p + 4 > len(d):
            rows.append((k, 0x68, None, None, 'UNEXPECTED', 'DTP %d: %d groups, no pointer at +0x68' % (D.id, cnt))); continue
        for g in range(cnt):
            if p + 4 > len(d) or p in ptrs:
                rows.append((k, p, None, None, 'UNEXPECTED', 'DTP %d group %d: count word +0x%x outside or relocated' % (D.id, g, p))); break
            n = struct.unpack_from('<I', d, p)[0]
            run = 0
            while p + 4 + 4 * run in tex: run += 1
            txt = 'DTP %d group %d/%d +0x%x n=0x%x, %d texture refs' % (D.id, g, cnt, p, n, run)
            if n == run: rows.append((k, p, n, None, 'ok', txt))
            elif bswap(n) == run: rows.append((k, p, n, run, 'fix', txt))
            else: rows.append((k, p, n, None, 'UNEXPECTED', txt)); break
            p += 4 + 4 * run
    return rows


def fix_drm(raw):
    """-> (new file bytes or None, rows); raises ValueError on UNEXPECTED, AssertionError when the write is not proven"""
    PD = DW.read(raw, 'le'); rows = plan(PD)
    bad = [r for r in rows if r[4] == 'UNEXPECTED']
    if bad: raise ValueError('; '.join(r[5] for r in bad))
    todo = [r for r in rows if r[4] == 'fix']
    if not todo: return None, rows
    secs = {}
    for k, o, old, new, st, txt in todo:
        b = secs.setdefault(k, bytearray(PD.sections[k].data))
        assert struct.unpack_from('<I', b, o)[0] == old
        struct.pack_into('<I', b, o, new)
    for k, b in secs.items(): PD.sections[k].data = bytes(b)
    out = PD.write('le')
    if raw[:4] == b'CDRM': out = DW.cdrm_encode(out, 'le')
    A, B = DW.read(raw, 'le'), DW.read(out, 'le')
    assert len(A.sections) == len(B.sections) and A.names == B.names and A.pad == B.pad, 'file layout changed'
    planned = {(k, o + j) for k, o, old, new, _, _ in todo for j in range(4) if struct.pack('<I', old)[j] != struct.pack('<I', new)[j]}
    got = set()
    for k, (a, b) in enumerate(zip(A.sections, B.sections)):
        assert (a.type, a.id, a.flags, a.ver, a.spec, a.pad, a.reloc, len(a.data)) == \
               (b.type, b.id, b.flags, b.ver, b.spec, b.pad, b.reloc, len(b.data)), 'section %d header changed' % k
        got |= {(k, i) for i in range(len(a.data)) if a.data[i] != b.data[i]}
    assert got == planned, '%d bytes differ, %d planned' % (len(got), len(planned))
    assert not [r for r in plan(B) if r[4] != 'ok'], 're-plan is not clean'
    return out, rows


def tree_files(tree):
    return sorted(os.path.relpath(p, tree).replace(os.sep, '/') for p in glob.glob(os.path.join(tree, '**', '*.drm'), recursive=True))


def scan(tree):
    n_fix = n_bad = n_ok = 0
    for rel in tree_files(tree):
        rows = plan(DW.read(open(os.path.join(tree, rel), 'rb').read(), 'le'))
        for r in rows:
            if r[4] == 'ok': n_ok += 1; continue
            print('%-10s %s  %s' % (r[4], rel, r[5]))
            n_fix += r[4] == 'fix'; n_bad += r[4] == 'UNEXPECTED'
    print('texcount: %d groups ok, %d to fix, %d UNEXPECTED' % (n_ok, n_fix, n_bad))
    return 1 if n_fix or n_bad else 0


def fix_tree(tree, out_dir):
    bad = 0; n = 0
    for rel in tree_files(tree):
        raw = open(os.path.join(tree, rel), 'rb').read()
        try: new, rows = fix_drm(raw)
        except (ValueError, AssertionError) as e: print('REFUSED', rel, e); bad = 1; continue
        if new is None: continue
        dst = os.path.join(out_dir, rel); os.makedirs(os.path.dirname(dst), exist_ok=True)
        open(dst, 'wb').write(new); n += 1
        for r in rows:
            if r[4] == 'fix': print('fixed  %s  %s -> 0x%x' % (rel, r[5], r[3]))
    print('%d file(s) written to %s' % (n, out_dir))
    return 1 if bad or (n and scan(out_dir)) else 0


def main(argv):
    if len(argv) == 2 and argv[0] == 'scan': return scan(argv[1])
    if len(argv) == 3 and argv[0] == 'fix':
        if os.path.abspath(argv[1]) == os.path.abspath(argv[2]): sys.exit('refused: OUT_DIR is the input tree')
        return fix_tree(argv[1], argv[2])
    sys.exit(__doc__)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
