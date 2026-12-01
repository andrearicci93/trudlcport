"""f32 words of converted DLC DRMs written as two swapped u16 halves although the same Xbox value is a u32 elsewhere in
the same section: checked / fixed against the decoded Xbox original, the rule proven on the base game (Eidos' own
Xbox -> PC conversion). Found on the DLC 2 yeti thralls; the same signature as the goo ring word of
tools/markup_poly_fix.py.

Fault: the converter (tools/dlc_generic._convert_drm route 'convert' -> generic_type0.convert_section0) types every
word of a DLC-new DTP by the learned type-7 table; where no base structure reached the offset, a coarse key answers
(shape-coarse / coarse / shape-global) and can say u16 pair (s16 / id16a) for a word that is one f32. The PC then holds
Xbox b1 b0 b3 b2 instead of b3 b2 b1 b0 (60.0 reads as 1.2e-41). Signature: the SAME Xbox 32-bit value is a u32 a few
words away in the same section (dlc2_uo_gooconverter DTP 22645 +0x928 / +0x938 454c9422).
Rule VF (proven on the base game's Xbox retail -> PC retail pairs, work/generic/pairs.pkl of tools/generic_cache.py, by
`proof`: the rule must not fire on a single base word):
  in a section of type 0 / 2 / 7 / 13, a word whose Xbox value
    - is a plausible f32 (finite, 1e-5 <= |v| <= 1e6) with a non-zero low 24 bits (not a byte flag XX000000 - the base
      holds {u16 0x4000, u16 0} / {0xc000, 0} pairs next to f32 2.0 / -2.0, 186 such words),
    - is not four printable bytes (name text) and not a byte-pair run (b0 == b1 and b2 == b3: u8 arrays),
    - and is held by the PC as the u16 pair (s16) while the same Xbox value is a u32 (s32) elsewhere in the section,
  is a u32: PC = the Xbox word byte-reversed. Words in relocation slots (pointers / ids), 0, 0xffffffff and words whose
  two orders give the same bytes are never tested. Integers (not a plausible f32) are NOT ruled here: the base holds the
  same small value as u32 and as u16 pair in one section thousands of times (structure rules own those). Mesh sections
  (type 12) have no base pairs in the cache and are not ruled.
A word is only rewritten when the PC word is the u16-pair form of the Xbox word (a byte permutation).
Sections are paired by position (same type and size), else by the single Xbox section of the same type, id and size.
Standard library only.

Xbox original and file list: the same as tools/markup_poly_fix.py (tools/convert_dlc.raw_dlc over the DLC packs,
archive name = the path below the given folder); with several candidates the copy that pairs the most sections wins,
the first on a tie.

Modes (from the repository root; read-only except `fix`):
  python -I tools/halfswap_value_fix.py scan LIST_OR_DIR [--pack PACK] [--verbose]
        every DRM in a folder / list file / single .drm (several joined with ','; later name wins): exit 1 when any
        word is wrong (the gate), 2 when a file cannot be read or no DRM found its Xbox original (check the pack paths)
  python -I tools/halfswap_value_fix.py fix LIST_OR_DIR OUTDIR [NAME ...] [--pack PACK]
        writes only the DRMs with wrong words to OUTDIR and proves each (only the planned words differ, headers /
        relocations / names identical, re-check 0); exit 1 when a written file still has a wrong word
  python -I tools/halfswap_value_fix.py proof [--verbose]
        rule VF on the REAL PC bytes of every base Xbox retail -> PC retail section pair (tools/generic_cache.load_pairs,
        built by `python -I tools/generic_cache.py`): exit 0 only when 0 words would change and at least one section
        was tested
Library: fix_drm(XD, raw) -> (new raw or None, changes); proven() -> (ok, lines) (proof once per process).
"""
import sys, os, struct, collections, hashlib, math
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_write as DW
import drm_reloc as R

TYPES = (0, 2, 7, 13)
MASK = 0xffffffff


def slots(reloc, n):
    """word indices 0 .. n-1 that hold a relocated pointer or id (Xbox relocations)"""
    r = R.parse(reloc, 'be')
    return set(o // 4 for o in list(r.pointer_offsets()) + list(r.id_offsets()) if o % 4 == 0 and 0 <= o // 4 < n)


def half_rot(x):
    return ((x << 16) | (x >> 16)) & MASK


def plan_section(xd, xreloc, pd):
    """[(offset, x4, p4, want)] of the words rule VF rewrites; the number of words the rule tested (s16 candidates)"""
    n = min(len(xd), len(pd)) // 4
    if n == 0: return [], 0
    xb = struct.unpack('>%dI' % n, xd[:4 * n])
    pc = struct.unpack('<%dI' % n, pd[:4 * n])
    slot = slots(xreloc, n)
    s32 = set(); s16 = []
    for j, (x, p) in enumerate(zip(xb, pc)):
        if x == 0 or x == MASK or j in slot: continue
        rot = half_rot(x)
        if rot == x: continue                          # both orders give the same bytes: proves nothing
        if p == x: s32.add(x)
        elif p == rot: s16.append(j)
    cand = [j for j in s16 if is_candidate(xd, xb[j], 4 * j)]
    if not cand: return [], 0
    out = []
    for j in cand:
        if xb[j] not in s32: continue
        o = 4 * j; x4 = xd[o:o + 4]
        out.append((o, x4, pd[o:o + 4], x4[::-1]))
    return out, len(cand)


def is_candidate(xd, x, o):
    """plausible f32 with a non-zero low 24 bits, not name text, not a byte-pair run"""
    if not x & 0x00ffffff: return False
    v = struct.unpack_from('>f', xd, o)[0]
    if not math.isfinite(v) or not 1e-5 <= abs(v) <= 1e6: return False
    b = xd[o:o + 4]
    if all(0x20 <= c < 0x7f for c in b): return False
    return not (b[0] == b[1] and b[2] == b[3])


def pair_sections(XS, PS):
    """[(xbox index, pc index)] by position (same type and size), else the single Xbox section of that type and id"""
    out = []
    for i, p in enumerate(PS):
        if p.type not in TYPES: continue
        if i < len(XS) and XS[i].type == p.type and len(XS[i].data) == len(p.data): out.append((i, i)); continue
        c = [j for j, x in enumerate(XS) if x.type == p.type and x.id == p.id and len(x.data) == len(p.data)]
        if len(c) == 1: out.append((c[0], i))
    return out


def check_drm(XD, PD):
    """[(sid, offset, x4, p4, want, pc section index)] of the words rule VF rewrites"""
    bad = []
    for xi, pi in pair_sections(XD.sections, PD.sections):
        xs, ps = XD.sections[xi], PD.sections[pi]
        rows, _ = plan_section(bytes(xs.data), bytes(xs.reloc), bytes(ps.data))
        bad += [(ps.id,) + r + (pi,) for r in rows]
    return bad


def fix_drm(XD, cur):
    """pipeline form: XD = drm_write.read(Xbox raw, 'be'), cur = PC raw bytes -> (new raw or None, changes).
    Proof: only the planned words differ, headers / relocations / names identical, re-check 0 (AssertionError)"""
    D = DW.read(cur, 'le')
    changes = check_drm(XD, D)
    if not changes: return None, []
    plan = collections.defaultdict(list)
    for c in changes: plan[c[5]].append((c[1], c[4]))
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
        if bytes(a.data) == bytes(b.data): continue
        for o in range(0, len(a.data) - 3, 4):
            if a.data[o:o + 4] != b.data[o:o + 4]:
                assert (i, o) in want, 'unplanned change section %d +0x%x' % (i, o); n += 1
    assert n == len(want), 'changed words %d != planned %d' % (n, len(want))
    assert not check_drm(XD, B), 're-check: words left'
    return new, changes


# ---------------------------------------------------------------- base proof
def proof(verbose=False):
    """rule VF on the REAL PC bytes of every base Xbox retail -> PC retail section pair: must rewrite 0 words"""
    import generic_cache as GC
    try:
        P = GC.load_pairs(patch=False)
    except OSError as ex:
        print('proof: base pair cache not readable (%s) - build it with  python -I tools/generic_cache.py' % ex)
        return False
    st = collections.Counter(); bad = []
    for nm, (x, p) in sorted(P.items()):
        xs, ps = x[1], p[1]
        if len(xs) != len(ps) or any(a['type'] != b['type'] for a, b in zip(xs, ps)):
            st['drm layout differs'] += 1; continue
        st['drm'] += 1
        for k, (a, b) in enumerate(zip(xs, ps)):
            if a['type'] not in TYPES or a['data'] is None or b['data'] is None or len(a['data']) != len(b['data']):
                continue
            st['sections'] += 1
            rows, tested = plan_section(a['data'], a['reloc'], b['data'])
            st['tested'] += tested
            for o, x4, p4, want in rows:
                bad.append('%s section %d id %d +0x%x Xbox %s PC %s' % (nm, k, a['id'], o, x4.hex(), p4.hex()))
    print('base pairs: %d DRMs (%d other layout), %d sections of types %s, %d f32 u16-pair words tested' % (
        st['drm'], st['drm layout differs'], st['sections'], '/'.join(map(str, TYPES)), st['tested']))
    for b in bad[:40 if not verbose else None]: print('  WOULD CHANGE %s' % b)
    print('proof on real PC bytes of the base game: %d words would change' % len(bad))
    return not bad and st['sections'] > 0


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
    """[(path, rel)] - the same as tools/markup_poly_fix.file_list"""
    import markup_poly_fix as MP
    return MP.file_list(spec)


def xbox_original(path, rel, D, pack=None):
    """-> (Xbox Drm or None, pack label): the candidate pairing the most sections, the first on a tie (Xbox lookup of
    tools/markup_poly_fix.xbox_candidates)"""
    import markup_poly_fix as MP
    best = None
    for XD, pk in MP.xbox_candidates(path, rel, pack):
        n = len(pair_sections(XD.sections, D.sections))
        if best is None or n > best[0]: best = (n, XD, pk)
    return (None, None) if best is None else (best[1], best[2])


def scan(paths, pack=None, verbose=False):
    """-> (exit code, totals)"""
    tot = collections.Counter(); sources = collections.Counter()
    for path, name in paths:
        tot['files'] += 1
        try:
            D = DW.read(open(path, 'rb').read(), 'le')
            XD, pk = xbox_original(path, name, D, pack)
        except (OSError, ValueError, struct.error) as ex:
            print('%s: cannot read (%s)' % (path, ex)); tot['unreadable'] += 1; continue
        if XD is None:
            tot['no Xbox source'] += 1
            if verbose: print('%s: no Xbox source' % name)
            continue
        tot['with an Xbox original'] += 1; sources[pk] += 1
        bad = check_drm(XD, D)
        for sid, o, x4, p4, want, _ in bad:
            print('%s DTP %d +0x%x: Xbox %s (f32 %g) PC %s -> %s WRONG' % (name, sid, o, x4.hex(),
                                                                      struct.unpack('>f', x4)[0], p4.hex(), want.hex()))
        tot['wrong words'] += len(bad); tot['DRMs with wrong words'] += 1 if bad else 0
    print('Xbox source packs: %s' % dict(sources))
    print('TOTAL %s' % dict(tot))
    if tot['unreadable'] or (tot['files'] and not tot['with an Xbox original']):
        print('scan: %d file(s) not read, %d of %d DRM(s) found their Xbox original - check the pack paths in '
              'tools/convert_dlc.py (R, PACKS)' % (tot['unreadable'], tot['with an Xbox original'], tot['files']))
        return 2, tot
    print('scan: %s' % ('FAIL' if tot['wrong words'] else 'ok'))
    return (1 if tot['wrong words'] else 0), tot


def fix(spec, outdir, names, pack=None):
    """write the DRMs with wrong words to outdir (proven by fix_drm), check each written file again -> exit code"""
    written = still = failed = 0
    for path, name in file_list(spec):
        if names and os.path.basename(name).lower() not in names: continue
        raw = open(path, 'rb').read()
        XD, _ = xbox_original(path, name, DW.read(raw, 'le'), pack)
        if XD is None: continue
        try:
            new, changes = fix_drm(XD, raw)
        except AssertionError as ex:
            print('%s: proof failed (%s) - not written' % (name, ex)); failed += 1; continue
        if new is None: continue
        for sid, o, x4, p4, want, _ in changes:
            print('%s DTP %d +0x%x: Xbox %s (f32 %g) PC %s -> %s' % (name, sid, o, x4.hex(), struct.unpack('>f', x4)[0],
                                                                     p4.hex(), want.hex()))
        q = os.path.join(outdir, name)
        os.makedirs(os.path.dirname(q), exist_ok=True)
        open(q, 'wb').write(new)
        written += 1
        left = check_drm(XD, DW.read(open(q, 'rb').read(), 'le'))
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
    pack = opt(a, '--pack')
    verbose = '--verbose' in a
    a = [x for x in a if x != '--verbose']
    if a[0] in ('proof', '--selftest') and len(a) == 1: return 0 if proof(verbose) else 1
    if a[0] == 'scan' and len(a) == 2: return scan(file_list(a[1]), pack, verbose)[0]
    if a[0] == 'fix' and len(a) >= 3:
        if os.path.abspath(a[2]) in [os.path.abspath(p) for p in a[1].split(',')]:
            print('OUTDIR must not be the input tree'); return 2
        return fix(a[1], a[2], set(n.lower() for n in a[3:]), pack)
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
