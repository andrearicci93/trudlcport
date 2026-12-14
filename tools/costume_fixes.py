#!/usr/bin/env python3
"""costume_fixes.py - the structural DTP fixes the core applied to the DLC 1 costumes (b / c / e / f / j / o), as rules
that need no baseline: for a costume DRM converted by tools/convert_dlc.py (extra `costumes`: a / h / k / p).

Rules (levels as in AGENTS.md; all offline):
  u16model  (core step B175) DTP 'model' (magic 04c20453): array A (10-byte records, pointer +0x24, count +0x20) and
            array B (8-byte records, pointer +0x34, count +0x30) are u16 data. Base pairs: PC == swap16(Xbox) in all
            28 DTPs (232 689 A + 363 738 B records, 0 exceptions). The converter swaps some u16 pairs as u32; the rule
            writes swap16(Xbox) over both arrays.
  override  (core step B176) override table (word 0 = 6, size = 52 + 32 n): the count at +0x10 is n on all 139 base
            DTPs; the converter remaps the count as an id (n - 1). The rule writes n when the Xbox count is n; a count
            that equals the Xbox one is left alone (pack2 DTP 818: 9 in a 17-row table, on the Xbox as well).
  statechart  player state chart: state record headers and transition lists = swap16(Xbox) (base pair 12647 / 850,
            1418 records, proved here); only charts converted word by word (the pack costumes), see rule_statechart.
  basetex   (core step B90) texture 259: the DLC 1 costumes' materials use it, the DRM did not hold it, and the
            texture cache frees it with the DRM that does (R6025 / AV 0x5076fa, work/crash/B84_r6025). The core
            appends the PC base game's texture 259 (lara.drm, byte for byte) as the last section; the rule does the
            same for a costume whose materials use 259 and that does not hold it (dlc_costume_h).
  dtpaudit  (core steps B207 / B211, in part) the words tools/dtp_audit.py flags FP: a byte order that a rule with
            0 exceptions on the base pairs contradicts; the word gets the rule's byte order of the Xbox word (`want`).
            On the six DLC 1 costumes converted again this is exactly 1 word each (override table +0x1c), and `want`
            is the core's value. IDR findings (an id that should be remapped; held-out false-flag rate 4.8e-05) are
            written when the wanted id exists (wave section of the DRM; DTP of the DRM or of the PC base game).
  evlist / animinfo: run `tools/engine_walk_check.py --dir DIR --fix OUT` (its fixers are proved on the base pairs).
Proof (2026-12-14): the six DLC 1 costumes converted again with tools/convert_dlc.py, fixed with this tool and
engine_walk_check --fix, with tools/wave_swap.py audio, equal the core's files (baseline B320) in every section except
one word of the player chart (core step B211, oracle 12647 / 850) and the core's later shader / material fixes of f
(B83 / B133 / B271) and j (B41). Details: extras/costumes/README.md.

Usage (repository root):
  python -I tools/costume_fixes.py fix IN.drm OUT.drm [--name dlc_costume_x.drm]   Xbox original via convert_dlc.raw_dlc
  python -I tools/costume_fixes.py scan IN.drm [--name ...]                        count what the rules would change
                                                                                   (not the dtpaudit pass), write nothing
Exit 1 when a rule finds a section it cannot handle (no Xbox twin, pointers inside an array, an unexpected count).
"""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drm_reloc as RL
import drm_write as DW
from convert_dlc import raw_dlc

MAGIC_LE = bytes.fromhex('5304c204')
MAGIC_BE = bytes.fromhex('04c20453')


def swap16(b):
    return b''.join(b[i:i + 2][::-1] for i in range(0, len(b) // 2 * 2, 2))


def rule_u16model(pc, xb, log, problems):
    """pc / xb: DTP sections (type 7) of the PC file and the Xbox original, paired by position (the converter keeps
    the order of the DTPs but may renumber their ids: the pack costumes use base ids)"""
    n = 0
    for s in pc:
        if len(s.data) <= 4000 or s.data[:4] != MAGIC_LE:
            continue
        x = xb.get(id(s))
        if x is None or len(x['data']) != len(s.data) or bytes(x['data'][:4]) != MAGIC_BE:
            problems.append('u16model: DTP %d has no Xbox twin of the same size' % s.id)
            continue
        xd = bytes(x['data'])
        rl = RL.parse(x['reloc'], 'be')
        tg = dict(rl.internal)
        if 0x24 not in tg or 0x34 not in tg:
            continue
        na, nb = struct.unpack_from('>I', xd, 0x20)[0], struct.unpack_from('>I', xd, 0x30)[0]
        regs = [(tg[0x24], tg[0x24] + 10 * na), (tg[0x34], tg[0x34] + 8 * nb)]
        if any(hi > len(xd) or hi < lo for lo, hi in regs):
            problems.append('u16model: DTP %d arrays out of bounds' % s.id)
            continue
        skip = set(rl.pointer_offsets()) | set(rl.id_offsets())
        if any(lo <= o < hi for lo, hi in regs for o in skip):
            problems.append('u16model: DTP %d has pointers or ids inside an array' % s.id)
            continue
        b = bytearray(s.data)
        k = 0
        for lo, hi in regs:
            want = swap16(xd[lo:hi])
            for i in range(0, hi - lo, 2):
                if bytes(b[lo + i:lo + i + 2]) != want[i:i + 2]:
                    b[lo + i:lo + i + 2] = want[i:i + 2]
                    k += 1
        if k:
            s.data = bytes(b)
            log.append(('u16model', s.id, k))
            n += k
    return n


def rule_override(pc, xb, log, problems):
    n = 0
    for s in pc:
        if len(s.data) < 52 or (len(s.data) - 52) % 32 or struct.unpack_from('<I', s.data, 0)[0] != 6:
            continue
        want = (len(s.data) - 52) // 32
        have = struct.unpack_from('<I', s.data, 0x10)[0]
        x = xb.get(id(s))
        xc = struct.unpack_from('>I', bytes(x['data']), 0x10)[0] if x is not None and len(x['data']) == len(s.data) else None
        if have == want or have == xc:
            continue                     # right, or the Xbox data itself has another count (pack2 DTP 818: 9 of 17)
        if have != want - 1 or xc != want:
            problems.append('override: DTP %d count %d, Xbox %s, size gives %d' % (s.id, have, xc, want))
            continue
        b = bytearray(s.data)
        b[0x10:0x14] = struct.pack('<I', want)
        s.data = bytes(b)
        log.append(('override', s.id, 1))
        n += 1
    return n


def rule_statechart(pc, xb, log, problems):
    """player state chart (tools/state_translist_fix.py): every state record (0x28 bytes) has a 16-byte header of eight
    u16 fields and a list of `count` u16 transition indices. Base pair Xbox 12647 / PC 850 (1418 records each, paired
    by order): every header field and every list entry is swap16(Xbox) in byte order (9 records differ in content by
    +1 in field 5, same byte order). The converter swaps some of them as u32. Only DTPs whose Xbox and PC copies have
    the same size and the same number of state records are touched (the converted pack charts; the DLC 1 charts are
    PC templates of another size and are left alone)."""
    import types
    import state_translist_fix as ST
    n = 0
    for s in pc:
        x = xb.get(id(s))
        if x is None or len(x['data']) != len(s.data) or len(s.data) < 0x10000:
            continue
        xs = types.SimpleNamespace(data=bytes(x['data']), reloc=bytes(x['reloc']))
        xr = ST.state_records(xs, 'be')
        if len(xr) < 100:
            continue
        pr = ST.state_records(s, 'le')
        if len(pr) != len(xr):
            problems.append('statechart: DTP %d has %d Xbox and %d PC state records' % (s.id, len(xr), len(pr)))
            continue
        xd = xs.data
        b = bytearray(s.data)
        k = 0
        for (xo, _, xc, xl), (po, _, pcn, pl) in zip(xr, pr):
            if xo != po or xl != pl:
                problems.append('statechart: DTP %d record +%#x moved' % (s.id, xo))
                continue
            for lo, hi in ((xo, xo + 16), (xl, xl + 2 * xc)):
                want = swap16(xd[lo:hi])
                for i in range(0, hi - lo, 2):
                    if bytes(b[lo + i:lo + i + 2]) != want[i:i + 2]:
                        b[lo + i:lo + i + 2] = want[i:i + 2]
                        k += 1
        if k:
            s.data = bytes(b)
            log.append(('statechart', s.id, k))
            n += k
    return n


BASE_TEXTURES = {259: 'lara.drm'}     # texture id -> PC base DRM the core copies it from


def basetex(D, log, problems):
    """append BASE_TEXTURES that a material of D uses and D does not hold (after every other rule: changes the
    section list, the appended sections are last, as in the core)"""
    have = {s.id for s in D.sections if s.type == 5}
    used = set()
    for s in D.sections:
        if s.type == 10 and s.reloc:
            r = RL.parse(s.reloc, 'le')
            for t, o in r.idref + getattr(r, 'idref_a', []):
                if t == 5:
                    used.add(struct.unpack_from('<I', s.data, o)[0])
    for tid, src in sorted(BASE_TEXTURES.items()):
        if tid not in used or tid in have:
            continue
        import pairs
        p = pairs.pc_drm(src)
        sec = [x for x in (p[1] if p else []) if x['type'] == 5 and x['id'] == tid]
        if not sec:
            problems.append('basetex: texture %d not found in the PC %s' % (tid, src))
            continue
        x = sec[0]
        D.sections.append(DW.Section(5, tid, x['data'], x['reloc'], x['flags'], x['ver'], x['spec']))
        log.append(('basetex', tid, 1))


RULES = (('u16model', rule_u16model), ('override', rule_override), ('statechart', rule_statechart))


def run(path, name):
    raw = open(path, 'rb').read()
    D = DW.read(raw, 'le')
    xraw, pack = raw_dlc(name)
    if xraw is None:
        raise SystemExit('%s: no Xbox original found' % name)
    from drm import cdrm_decode, sections_with_data
    xsecs = sections_with_data(cdrm_decode(xraw, 'be'), 'be')[1]
    xl = [x for x in xsecs if x['type'] == 7]
    pc = [s for s in D.sections if s.type == 7]
    log, problems = [], []
    if len(xl) != len(pc):
        problems.append('DTP count differs: Xbox %d, PC %d' % (len(xl), len(pc)))
        return raw, D, pack, log, problems
    xb = {id(s): x for s, x in zip(pc, xl)}
    for _, rule in RULES:
        rule(pc, xb, log, problems)
    basetex(D, log, problems)
    return raw, D, pack, log, problems


def dtpaudit_pass(path, name):
    """second pass on a written file: (raw, D, log, idr) with the FP words of tools/dtp_audit.py applied"""
    import dtp_audit as DA
    raw = open(path, 'rb').read()
    _, finds = DA.audit_file(name, path, DA.rules())
    D = DW.read(raw, 'le')
    secs = {(s.type, s.id): s for s in D.sections}
    log, idr = [], []
    local = {}
    for s in D.sections:
        local.setdefault(s.type, set()).add(s.id)
    base7 = None
    for f in finds:
        if f['det'] == 'IDR':
            # id remap expected (held-out false-flag rate 4.8e-05 on the base pairs, `dtp_audit.py validate`): written
            # only when the wanted id exists - a wave section of this DRM (type 6), or a DTP of this DRM or of the PC
            # base game (type 7, base map work/generic/idmap.json); anything else is only reported
            t = int(f['rule'].split(':')[1]) if f.get('rule', '').startswith('id32:') else None
            w = struct.unpack('<I', bytes.fromhex(f['want']))[0]
            if t == 7 and base7 is None:
                import json
                g = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'work', 'generic',
                                                'idmap.json')))
                base7 = {int(v) for v in g['7'].values()}
            ok = (t == 6 and w in local.get(6, ())) or (t == 7 and (w in local.get(7, ()) or w in base7))
            if not ok:
                idr.append(f)
                continue
        elif f['det'] != 'FP':
            continue
        s = secs[(f['type'], f['id'])]
        o = f['off']
        assert s.data[o:o + 4].hex() == f['pc'], (f['id'], hex(o))
        b = bytearray(s.data)
        b[o:o + 4] = bytes.fromhex(f['want'])
        s.data = bytes(b)
        log.append(('dtpaudit' if f['det'] == 'FP' else 'idr', f['id'], 1))
    return raw, D, log, idr


def write(raw, D, out):
    o = D.write('le')
    if raw[:4] == b'CDRM':
        o = DW.cdrm_encode(o, 'le')
    D0, D2 = DW.read(raw, 'le'), DW.read(o, 'le')
    assert D0.names == D2.names and len(D0.sections) <= len(D2.sections)
    for a, c in zip(D0.sections, D2.sections):          # appended sections (basetex) are after the original ones
        assert (a.type, a.id, a.reloc, a.ver, a.flags, a.spec, len(a.data)) == \
               (c.type, c.id, c.reloc, c.ver, c.flags, c.spec, len(c.data))
    open(out, 'wb').write(o)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cmd', choices=('fix', 'scan'))
    ap.add_argument('src')
    ap.add_argument('out', nargs='?')
    ap.add_argument('--name', help='DRM name in the Xbox packs (default: the file name)')
    a = ap.parse_args()
    name = a.name or os.path.basename(a.src)
    raw, D, pack, log, problems = run(a.src, name)
    by = {}
    for r, sid, k in log:
        by.setdefault(r, []).append((sid, k))
    print('%s (Xbox %s): %s' % (name, pack, {r: (len(v), sum(k for _, k in v)) for r, v in by.items()} or 'nothing to fix'))
    for r, v in by.items():
        print('  %-9s %s' % (r, v[:12]))
    for p in problems:
        print('  PROBLEM', p)
    if a.cmd == 'fix':
        if not a.out:
            ap.error('fix needs OUT')
        write(raw, D, a.out)
        raw2, D2, log2, idr = dtpaudit_pass(a.out, name)
        if log2:
            write(raw2, D2, a.out)
        n = {}
        for _, sid, k in log2:
            n[sid] = n.get(sid, 0) + k
        nf = sum(1 for r, _, _ in log2 if r == 'dtpaudit')
        print('  dtpaudit  %d FP words, %d IDR ids in %d DTPs; IDR left (not written, wanted id unknown): %d' % (
            nf, len(log2) - nf, len(n), len(idr)))
        print('wrote', a.out)
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
