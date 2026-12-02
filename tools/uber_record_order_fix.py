"""Uber block records of converted DLC object DRMs: byte order per field, checked / fixed against the decoded Xbox
original, every rule proven on the base game (Eidos' own Xbox -> PC conversion). First found on the DLC 1 dragon
puzzle; rule R8 is the DLC 2 machine column (one stage of the column stays down after the third switch).

The uber block = [object DTP + 0xc8] (magic 0x8080b00b): +0x8 node-list count, +0xc node lists (0x54 bytes each:
+0x4 node count, +0x8 nodes of 28 bytes: +0xc / +0x10 transitions, +0x14 / +0x18 actions of 0x10 bytes), +0x10 / +0x14
the object command table (R8). Rules, all proven on the base-game Xbox / PC pairs (207 objects with an uber block):
  R1 joint record (argument 1 of uber action 9 / 12 / 13, record type word an integer): bytes +0xc / +0xd are two
     u8 indices that the joint builder 0x4d8000 reads with movzx (+0xc = entry of the object's model list, +0xd = a
     0x30-byte bone record of that model) - the PC keeps the Xbox bytes. Only records whose +0xc / +0xd are small
     indices (< 0x40) and +0xe / +0xf zero; type 0x0b records hold a float there.
  R2 joint-range record (argument 3 of uber action 20): word +4 is a u32 (type 0 / 2: float minimum; type 7: an
     integer) - the PC has it byte-reversed.
  R3 object-check record (argument of a condition-9 transition, engine 0x4d1360 {+4 count, +8 entries of 12 B}):
     the count is a u32 - the PC has it byte-reversed. A kept Xbox count 3 reads 50331648 on the PC: the check walks
     past the real entries into a kind-0 entry and is never true.
  R4 joint record of data type 7 (runtime type 10, map 0x4d1040): +0x5c is a u8 mask - bits 0-2 limits of axes 0-2
     on, bits 3-5 motors on (0x4d24c0 movzx byte [rec+0x5c] -> 0x4d9f50, 0x4d2550 -> 0x4da0c0); the PC keeps the
     Xbox bytes. No informative base sample; proven by the code. Only when the Xbox word holds one byte.
  R5 limit record (argument 2 of uber action 12 / 13): u8 axis mask - type 7 at +0x1c (0x4d2960 movzx [rec+0x1c]),
     type 0 / 2 at +0xc; the PC keeps the Xbox bytes.
  R6 node transition (0x38 B) +0x34: the PC keeps the Xbox bytes (all 16 conditions seen in the base game).
  R7 node transition (0x38 B) +0x10: the PC keeps the Xbox bytes (base: every transition holds Xbox 01 00 00 00 and
     the PC the same bytes). No reader of +0x10 found in the uber code - the meaning is open; the rule comes from the
     data. DLC: dlc2_uo_machine_column DTP 25548 +0x11e0 (condition 16) had 00 00 00 01 in older builds.
  R8 object command table (uber block +0x10 count, +0x14 entries of 12 B {+0 word, +4 record count, +8 records},
     records of 12 B {link index, message kind, value}; executor = vf+4 of the multibody anchor 0x4d77a0, which checks
     the entry index against +0x10, skips a record whose link index is not 0 <= link < anchor+0x70 (0x4d77e1) and
     sends the record to the link through 0x4d7680): every word is a u32 - the PC has it byte-reversed. Walked on the
     Xbox section (its counts), the PC section paired only when its relocations give the same pointer slots /
     targets. DLC (B281): dlc2_uo_machine_column DTP 25548 has 4 wrong words - entry 2 record 0 value 00 00 02 00
     (swapped as a u16 pair: command 0x20000 instead of 2, so link 0 finds no transition and stays in idle_two after
     the third switch) and entry 5 record 1 kept in Xbox order (link 0x01000000: skipped by the bounds check).
     Another conversion of the same file had the u16-pair value in record 2 of entry 2 (link 2) instead.
A word is only rewritten when the PC word is a byte permutation of the wanted word (so a remapped id or a changed
value is never touched) and the PC / Xbox sections have the same size. Relocations are never touched.

Xbox original: tools/soundplex_sequence_fix.xbox_candidates (tools/convert_dlc.raw_dlc over the DLC packs); with
several candidates the copy that pairs the most uber DTPs (same id, same size) wins, the first on a tie.

Modes (from the repository root; read-only except `fix`):
  python -I tools/uber_record_order_fix.py scan LIST_OR_DIR [--pack PACK] [--verbose]
        every DRM with an uber block in a folder / list file / single .drm (several joined with ','; later name wins):
        exit 1 when any word is wrong (the gate), 2 when a file or a pack cannot be read or no DRM found its Xbox
        original (check the pack paths)
  python -I tools/uber_record_order_fix.py fix LIST_OR_DIR OUTDIR [NAME ...] [--pack PACK]
        writes only the DRMs with wrong words to OUTDIR and proves each (only the planned words differ, headers /
        relocations / names identical, re-check 0); exit 1 when a written file still has a wrong word
  python -I tools/uber_record_order_fix.py proof [--lists DIR]
        all rules on the REAL PC bytes of the base game's uber DTPs (Xbox TU / layer1 / layer2 against PC patch /
        bigfile, tools/chunkdoll_record_fix.load_named; names from DIR/pc_objectlist.txt, default tools/objlists.LISTS):
        exit 0 only when 0 words would change and at least one pair was read
Library: fix_drm(XD, raw) -> (new raw or None, hits); proven() -> (ok, lines) (proof once per process).
"""
import sys, os, struct, collections, hashlib
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import drm_write as DW
import drm_reloc as R

UBER_MAGIC = (0x8080b00b, 0xb00b8080)
RULES = ('R1', 'R2', 'R3', 'R4', 'R5', 'R6', 'R7', 'R8')
PC_ORDER = ('pcpatch', 'pcbig')
XBOX_ORDER = ('tu', 'xbase', 'xbase2')


def uber_records(data, reloc, e):
    """[(kind, arg index, record offset)] of every action argument pointer of the uber block (DTP +0xc8)"""
    E = '>' if e == 'be' else '<'
    d = bytes(data); it = dict(R.parse(bytes(reloc), e).internal)
    u = lambda o: struct.unpack_from(E + 'I', d, o)[0] if 0 <= o <= len(d) - 4 else None
    U = it.get(0xc8)
    if U is None or u(U + 4) not in UBER_MAGIC: return []
    nd = u(U + 8) or 0; D0 = it.get(U + 0xc)
    if D0 is None: return []
    out = []
    for m in range(min(nd, 64)):
        D = D0 + 0x54 * m
        nb0 = it.get(D + 8)
        if nb0 is None: continue
        for q in range(min(u(D + 4) or 0, 64)):
            nb = nb0 + 28 * q
            ac = it.get(nb + 0x18)
            if ac is None: continue
            for j in range(min(u(nb + 0x14) or 0, 64)):
                a = ac + 0x10 * j
                kind = u(a)
                for w in range(1, 4):
                    t = it.get(a + 4 * w)
                    if t is not None: out.append((kind, w, t))
    return out


def objcheck_records(data, reloc, e):
    """[record offset] of every object-check transition (condition 9, argument pointer +0x1c)"""
    E = '>' if e == 'be' else '<'
    d = bytes(data); it = dict(R.parse(bytes(reloc), e).internal)
    u = lambda o: struct.unpack_from(E + 'I', d, o)[0] if 0 <= o <= len(d) - 4 else None
    U = it.get(0xc8)
    if U is None or u(U + 4) not in UBER_MAGIC: return []
    nd = u(U + 8) or 0; D0 = it.get(U + 0xc)
    if D0 is None: return []
    out = []
    for m in range(min(nd, 64)):
        D = D0 + 0x54 * m; nb0 = it.get(D + 8)
        if nb0 is None: continue
        for q in range(min(u(D + 4) or 0, 64)):
            nb = nb0 + 28 * q; ta = it.get(nb + 0x10)
            for j in range(min(u(nb + 0xc) or 0, 64)):
                tt = it.get(ta + 4 * j) if ta is not None else None
                if tt is None or u(tt + 0x18) != 9: continue
                rec = it.get(tt + 0x1c)
                if rec is not None and rec + 8 <= len(d): out.append(rec)
    return out


def transition_records(data, reloc, e):
    """[transition record offset] of every node transition (node +0x10 pointer array, count node +0xc), 0x38 B each"""
    E = '>' if e == 'be' else '<'
    d = bytes(data); it = dict(R.parse(bytes(reloc), e).internal)
    u = lambda o: struct.unpack_from(E + 'I', d, o)[0] if 0 <= o <= len(d) - 4 else None
    U = it.get(0xc8)
    if U is None or u(U + 4) not in UBER_MAGIC: return []
    nd = u(U + 8) or 0; D0 = it.get(U + 0xc)
    if D0 is None: return []
    out = []
    for m in range(min(nd, 64)):
        D = D0 + 0x54 * m; nb0 = it.get(D + 8)
        if nb0 is None: continue
        for q in range(min(u(D + 4) or 0, 64)):
            nb = nb0 + 28 * q; ta = it.get(nb + 0x10)
            for j in range(min(u(nb + 0xc) or 0, 64)):
                tt = it.get(ta + 4 * j) if ta is not None else None
                if tt is not None and tt + 0x38 <= len(d): out.append(tt)
    return out


def cmdtable_words(data, reloc, e):
    """R8: offsets of the u32 words of the object command table (uber block +0x10 count, +0x14 entries 12 B {+0 word,
    +4 record count, +8 records}, records 12 B {link index, message kind, value}; engine 0x4d77a0 -> 0x4d7680) and the
    pointer slots it walked ({slot: target}: uber block +0xc8, table +0x14, entry +8). Walked on the Xbox section (its
    counts are the authority); the PC section is paired when its relocations give the same slots / targets.
    ([], {}) when the DTP has no uber block or the table cannot be walked"""
    E = '>' if e == 'be' else '<'
    d = bytes(data); it = dict(R.parse(bytes(reloc), e).internal)
    u = lambda o: struct.unpack_from(E + 'I', d, o)[0] if 0 <= o <= len(d) - 4 else None
    U = it.get(0xc8)
    if U is None or u(U + 4) not in UBER_MAGIC or U + 0x18 > len(d): return [], {}
    cnt = u(U + 0x10); lst = it.get(U + 0x14)
    if not cnt or cnt > 64 or lst is None: return [], {}
    words = [U + 0x10]; ptrs = {0xc8: U, U + 0x14: lst}
    for c in range(cnt):
        eo = lst + 12 * c
        if eo + 12 > len(d): return [], {}
        rn = u(eo + 4); r = it.get(eo + 8)
        if rn > 32 or (rn and (r is None or r + 12 * rn > len(d))): return [], {}
        words += [eo, eo + 4]
        if r is not None: ptrs[eo + 8] = r
        for j in range(rn):
            words += [r + 12 * j, r + 12 * j + 4, r + 12 * j + 8]
    return words, ptrs


def _u8_word(b, o):
    """Xbox word at o holds one u8 (bytes 1..3 zero)"""
    return o + 4 <= len(b) and b[o + 1:o + 4] == b'\0\0\0'


def check_section(pc, xb, stats=None):
    """[(offset, rule, pc bytes, wanted bytes)] for one DTP pair (PC section with .data / .reloc, Xbox section dict).
    stats (optional Counter): per (rule, 'ok' | 'wrong' | 'other') every word a rule covers - ok = PC already as the
    rule says, wrong = byte permutation of the wanted word (rewritten), other = not a permutation (left alone)"""
    a = bytes(pc.data); b = bytes(xb['data'])
    if len(a) != len(b): return []
    A = uber_records(a, pc.reloc, 'le'); B = uber_records(b, xb['reloc'], 'be')
    if [x[:2] for x in A] != [x[:2] for x in B]: return []
    res = {}; cand = {}
    for (kind, w, t), (_, _, tx) in zip(A, B):
        if t != tx or t + 0x10 > len(a): continue
        typed = b[t + 1:t + 4] == b'\0\0\0'          # record type = u8 at +0, bytes 1..3 zero
        if (kind in (9, 12, 13) and w == 1 and typed and b[t] != 0x0b
                and b[t + 0xe:t + 0x10] == b'\0\0' and b[t + 0xc] < 0x40 and b[t + 0xd] < 0x40):
            # type 0x0b records carry a float at +0xc (u32-swapped in the base game) - only small u8 pairs here
            cand[t + 0xc] = ('R1', b[t + 0xc:t + 0x10])
        if kind == 20 and w == 3:
            cand[t + 4] = ('R2', b[t + 4:t + 8][::-1])
        if ((kind in (9, 12, 13) and w == 1) or (kind == 20 and w == 2)) and typed and b[t] == 7 and _u8_word(b, t + 0x5c):
            # R4: joint record of data type 7 (runtime type 10): +0x5c = u8 mask, bits 0-2 limits on, 3-5 motors on
            cand[t + 0x5c] = ('R4', b[t + 0x5c:t + 0x60])
        if kind in (12, 13) and w == 2 and typed:
            # R5: limit record: u8 axis mask, type 7 at +0x1c (code 0x4d2960), type 0 / 2 at +0xc
            o = {7: 0x1c, 0: 0xc, 2: 0xc}.get(b[t])
            if o is not None and t + o + 4 <= len(b): cand[t + o] = ('R5', b[t + o:t + o + 4])
    RA = objcheck_records(a, pc.reloc, 'le'); RB = objcheck_records(b, xb['reloc'], 'be')
    if RA == RB:
        for rec in RA: cand[rec + 4] = ('R3', b[rec + 4:rec + 8][::-1])
    TA = transition_records(a, pc.reloc, 'le'); TB = transition_records(b, xb['reloc'], 'be')
    if TA == TB:
        for tt in TA: cand.setdefault(tt + 0x34, ('R6', b[tt + 0x34:tt + 0x38]))   # R6: transition +0x34 kept
        for tt in TA: cand.setdefault(tt + 0x10, ('R7', b[tt + 0x10:tt + 0x14]))   # R7: transition +0x10 kept
    CW, CP = cmdtable_words(b, xb['reloc'], 'be')
    if CW:
        ip = dict(R.parse(bytes(pc.reloc), 'le').internal)
        if all(ip.get(slot) == tgt for slot, tgt in CP.items()):
            for o in CW: cand.setdefault(o, ('R8', b[o:o + 4][::-1]))   # R8: command table words are u32
    for o, (rule, want) in cand.items():
        have = a[o:o + 4]
        if have == want: st = 'ok'
        elif sorted(have) == sorted(want): st = 'wrong'; res[o] = (o, rule, have, want)
        else: st = 'other'
        # informative only when the wanted word differs from its u32- and u16-swapped forms (zeros prove nothing)
        if stats is not None and want != want[::-1] and want != bytes(want[i] for i in (1, 0, 3, 2)):
            stats[rule, st] += 1
    return [res[o] for o in sorted(res)]


# ---------------------------------------------------------------- pairing
def has_uber(sec, e):
    """a type-7 section whose pointer at +0xc8 leads to the uber magic"""
    if sec.type != 7 or not sec.data or not sec.reloc: return False
    d = bytes(sec.data); U = dict(R.parse(bytes(sec.reloc), e).internal).get(0xc8)
    E = '>' if e == 'be' else '<'
    return U is not None and U + 8 <= len(d) and struct.unpack_from(E + 'I', d, U + 4)[0] in UBER_MAGIC


def xbox_dtps(XD):
    """{DTP id: section dict} of an Xbox Drm (first type-7 section of each id, as the converter pairs them)"""
    xd = {}
    for s in XD.sections:
        if s.type == 7 and s.data: xd.setdefault(s.id, {'type': s.type, 'id': s.id, 'data': bytes(s.data),
                                                         'reloc': bytes(s.reloc)})
    return xd


def plan_drm(XD, D):
    """-> (hits [(section index, DTP id, offset, rule, have, want)], uber DTPs paired, uber DTPs not paired)"""
    xd = xbox_dtps(XD)
    hits = []; paired = []; unpaired = []
    for i, s in enumerate(D.sections):
        if not has_uber(s, 'le'): continue
        x = xd.get(s.id)
        if x is None or len(x['data']) != len(s.data): unpaired.append(s.id); continue
        paired.append(s.id)
        for o, rule, have, want in check_section(s, x):
            hits.append((i, s.id, o, rule, have, want))
    return hits, paired, unpaired


def check_file(path, pack=None, D=None):
    """-> (status, Xbox Drm or None, hits, paired, unpaired). status 'no uber block' / 'no Xbox source' / 'ok (pack)'"""
    import soundplex_sequence_fix as SQ
    D = D or DW.read(open(path, 'rb').read(), 'le')
    if not any(has_uber(s, 'le') for s in D.sections): return 'no uber block', None, [], [], []
    cands = SQ.xbox_candidates(path, pack)
    if not cands: return 'no Xbox source', None, [], [], []
    best = None
    for XD, pk in cands:
        hits, paired, unpaired = plan_drm(XD, D)
        if best is None or len(paired) > best[0]: best = (len(paired), XD, pk, hits, paired, unpaired)
    _, XD, pk, hits, paired, unpaired = best
    label = pk if len(cands) == 1 else '%s, best of %s' % (pk, '/'.join(c[1] for c in cands))
    return 'ok (%s)' % label, XD, hits, paired, unpaired


# ---------------------------------------------------------------- fix
def fix_drm(XD, cur):
    """XD = drm_write.read(Xbox raw, 'be'), cur = PC raw bytes -> (new raw or None, [(sid, offset, rule, have, want)]).
    Proof: the decoded DRM differs only in the planned words, headers / relocations / names identical, re-check 0
    (AssertionError otherwise - the caller leaves the DRM unchanged)."""
    D = DW.read(cur, 'le')
    plan, _, _ = plan_drm(XD, D)
    if not plan: return None, []
    fix = {}
    for i, sid, o, rule, have, want in plan: fix.setdefault(i, []).append((o, want))
    for i, lst in fix.items():
        d = bytearray(D.sections[i].data)
        for o, want in lst: d[o:o + 4] = want
        D.sections[i].data = bytes(d)
    new = D.write('le')
    if cur[:4] == b'CDRM': new = DW.cdrm_encode(new, 'le')
    A = DW.read(cur, 'le'); B = DW.read(new, 'le')
    assert len(A.sections) == len(B.sections) and A.names == B.names, 'section list / names differ'
    want = set((i, o) for i, lst in fix.items() for o, _ in lst); n = 0
    for i, (a, b) in enumerate(zip(A.sections, B.sections)):
        assert (a.type, a.id, bytes(a.reloc), len(a.data)) == (b.type, b.id, bytes(b.reloc), len(b.data)), \
            'section %d header / relocations differ' % i
        for o in range(0, len(a.data) - 3, 4):
            if a.data[o:o + 4] != b.data[o:o + 4]:
                assert (i, o) in want, 'unplanned change section %d +0x%x' % (i, o); n += 1
    assert n == len(want), 'changed words %d != planned %d' % (n, len(want))
    assert not plan_drm(XD, B)[0], 're-check: wrong words left'
    return new, [(sid, o, rule, have, want) for i, sid, o, rule, have, want in plan]


# ---------------------------------------------------------------- base proof
def base_names(lists=None):
    import objlists as OL
    path = os.path.join(lists or OL.LISTS, 'pc_objectlist.txt')
    if not os.path.isfile(path): raise SystemExit('proof: object list not found: %s (set --lists)' % path)
    return sorted(set(v for v in OL.read_objectlist(open(path, 'rb').read()).values() if v))


def first_uber(D, e):
    for s in (D.sections if D is not None else []):
        if has_uber(s, e): return s
    return None


def proof(lists=None):
    """all rules on the REAL PC bytes of the base game's uber DTPs (Xbox -> PC pairs): must rewrite 0 words"""
    import chunkdoll_record_fix as CR
    stats = collections.Counter(); objs = 0; changed = 0; no_pc = 0
    for nm in base_names(lists):
        PD, ps = CR.load_named(nm, PC_ORDER, 'le')
        if PD is None: no_pc += 1; continue
        a = first_uber(PD, 'le')
        if a is None: continue
        XD, xs = CR.load_named(nm, XBOX_ORDER, 'be')
        b = first_uber(XD, 'be')
        if b is None or len(a.data) != len(b.data): continue
        objs += 1
        hits = check_section(a, {'data': bytes(b.data), 'reloc': bytes(b.reloc)}, stats)
        for o, rule, have, want in hits:
            print('  CHANGE %s DTP %d +%#06x %s: PC %s -> %s' % (nm, a.id, o, rule, have.hex(), want.hex()))
        changed += len(hits)
    print('base names without a PC DRM: %d' % no_pc)
    print('base objects with an uber block: %d' % objs)
    for rule in RULES:
        print('  %s informative words: ok %d, would rewrite %d, not a permutation %d' % (
            rule, stats[rule, 'ok'], stats[rule, 'wrong'], stats[rule, 'other']))
    print('proof on real PC bytes of the base game: %d words would change' % changed)
    if not objs: print('proof: no base pair read - check the archive paths in tools/locals.py SRC')
    return changed == 0 and objs > 0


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
        _PROVEN = (ok, [l for l in buf.getvalue().splitlines() if l.strip()])
    return _PROVEN


# ---------------------------------------------------------------- files
def file_list(spec):
    import soundplex_sequence_fix as SQ
    return SQ.file_list(spec)


def scan(paths, pack=None, verbose=False):
    """-> (exit code, totals)"""
    tot = collections.Counter(); sources = collections.Counter(); per_rule = collections.Counter()
    for path in paths:
        name = os.path.basename(path)
        tot['files'] += 1
        try:
            st, XD, hits, paired, unpaired = check_file(path, pack)
        except (OSError, ValueError, struct.error) as ex:
            print('%s: cannot read (%s)' % (path, ex)); tot['unreadable'] += 1; continue
        if st == 'no uber block': continue
        tot['with an uber block'] += 1
        if XD is None:
            tot['no Xbox source'] += 1
            print('%s: no Xbox source' % name); continue
        tot['with an Xbox original'] += 1; sources[st[4:-1].split(',')[0]] += 1
        tot['uber DTPs paired'] += len(paired); tot['uber DTPs not paired'] += len(unpaired)
        if unpaired: print('%s: %s, uber DTP(s) without an Xbox twin of the same id / size: %s' % (
            name, st, ', '.join(str(x) for x in unpaired)))
        elif verbose: print('%s: %s, %d uber DTP(s), %d wrong word(s)' % (name, st, len(paired), len(hits)))
        for i, sid, o, rule, have, want in hits:
            print('%s DTP %d +%#06x %s: PC %s -> %s' % (name, sid, o, rule, have.hex(), want.hex()))
            per_rule[rule] += 1
        tot['wrong words'] += len(hits); tot['DRMs with wrong words'] += 1 if hits else 0
    print('Xbox source packs: %s' % dict(sources))
    print('wrong words per rule: %s' % (dict(per_rule) or '-'))
    print('TOTAL %s' % dict(tot))
    if tot['unreadable'] or (tot['with an uber block'] and not tot['with an Xbox original']):
        print('scan: %d file(s) not read, %d of %d DRM(s) with an uber block found their Xbox original - check the '
              'pack paths in tools/convert_dlc.py (R, PACKS)' % (tot['unreadable'], tot['with an Xbox original'],
                                                                 tot['with an uber block']))
        return 2, tot
    print('scan: %s' % ('FAIL' if tot['wrong words'] else 'ok'))
    return (1 if tot['wrong words'] else 0), tot


def fix(spec, outdir, names, pack=None):
    """write the DRMs with wrong words to outdir (proven by fix_drm), check each written file again -> exit code"""
    written = still = failed = 0
    for path in file_list(spec):
        name = os.path.basename(path)
        if names and name.lower() not in names: continue
        st, XD, hits, paired, unpaired = check_file(path, pack)
        if XD is None or not hits: continue
        raw = open(path, 'rb').read()
        try:
            new, done = fix_drm(XD, raw)
        except AssertionError as ex:
            print('%s: proof failed (%s) - not written' % (name, ex)); failed += 1; continue
        for sid, o, rule, have, want in done:
            print('%s DTP %d +%#06x %s: PC %s -> %s' % (name, sid, o, rule, have.hex(), want.hex()))
        os.makedirs(outdir, exist_ok=True)
        q = os.path.join(outdir, name)
        open(q, 'wb').write(new)
        written += 1
        again = plan_drm(XD, DW.read(open(q, 'rb').read(), 'le'))[0]
        still += len(again)
        print('  written %s: %d word(s), %d bytes, md5 %s (before %s), check again: %d wrong' % (
            name, len(done), len(new), hashlib.md5(new).hexdigest(), hashlib.md5(raw).hexdigest(), len(again)))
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
    if a[0] in ('proof', '--selftest') and len(a) == 1: return 0 if proof(lists) else 1
    if a[0] == 'scan' and len(a) == 2: return scan(file_list(a[1]), pack, verbose)[0]
    if a[0] == 'fix' and len(a) >= 3:
        if os.path.abspath(a[2]) in [os.path.abspath(p) for p in a[1].split(',')]:
            print('OUTDIR must not be the input tree'); return 2
        return fix(a[1], a[2], set(n.lower() for n in a[3:]), pack)
    print(__doc__); return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
