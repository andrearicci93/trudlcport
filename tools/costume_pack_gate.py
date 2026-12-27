#!/usr/bin/env python3
"""costume_pack_gate.py - offline gate for converted Xbox costume DRMs (extra `costumes`: dlc_costume_a / h / k / l / m / p).

Runs the per-file and per-overlay checks of tools/dlc1_gate.py (which cannot run on Windows: fork + symlinks) on each
candidate DRM, one subprocess per tool and file, and compares them with REFERENCE costumes that already passed the
chain and were played (the DLC 1 costumes dlc_costume_b / c / e / f / j / o of a baseline). A finding kind that a
candidate has more often than the worst reference file is an EXCESS; exit 1 if any candidate has one.

Checks per file (the file is copied alone into a temporary folder, so dir-level tools see only it):
  struct            the PC DRM reads (CDRM, sections); its section count and type histogram equal the Xbox
                    original's (tools/convert_dlc.raw_dlc: pack11 > pack10 > pack2 > pack1)
  engine_walk_check --dir (findings by check / code / severity; severity 'info' is reported, not compared)
  dtp_audit         scan --set (FP / MAG / IDR / STR words)
  model_point_fix   scan --set (TOTAL words)
  dlc_fix_scan      per-kind counts
  hinfo_audit       check (VIOLATIONS)
  animinfo_check    BAD records (the tool prints at most 8)
  model_validate    words a model fix would change
  sameid            (with --tree) ShaderLib / Material sections whose id is also in the tree must have the same bytes
                    there, and every shader lib a material names (+0x28..+0x37) must be a section of the DRM
                    (the rule of work/ws/shader4/gate_stesso_id.py: same id = same bytes in every DRM)

Usage (repository root; the tools read work/generic, work/script, work/chain_aim, pc/ as dlc1_gate does):
  python -I tools/costume_pack_gate.py CAND_DIR REF_DIR [--tree MODS] [--json OUT] [--keep TMP]
Nothing is written outside a temporary folder (and OUT).
A PASS alone does not prove that an outfit works: files that passed stopped the game with a wrong state chart (#148). Run
tools/base_twin_fix.py scan and tools/costume_chart_fix.py scan too.
"""
import argparse
import ast
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def run(args, timeout=3600):
    t0 = time.time()
    r = subprocess.run([sys.executable, '-I', os.path.join(HERE, args[0])] + args[1:], capture_output=True, text=True,
                       timeout=timeout, cwd=os.path.dirname(HERE))
    return r.returncode, r.stdout, r.stderr, round(time.time() - t0, 1)


def struct_check(path):
    """(counts, notes): section type histogram of the PC file vs the Xbox original"""
    import drm_write as DW
    from convert_dlc import raw_dlc
    name = os.path.basename(path)
    pc = DW.read(open(path, 'rb').read(), 'le')
    raw, pack = raw_dlc(name)
    if raw is None:
        return {'no_xbox_source': 1}, ['no Xbox original for %s' % name]
    xb = DW.read(raw, 'be')
    hp = collections.Counter(s.type for s in pc.sections)
    hx = collections.Counter(s.type for s in xb.sections)
    out, notes = {}, ['%s: Xbox %s (%s), %d sections; PC %d sections' % (name, pack, len(raw), len(xb.sections),
                                                                         len(pc.sections))]
    if len(pc.sections) != len(xb.sections):
        out['section_count'] = 1
    diff = {t: (hx.get(t, 0), hp.get(t, 0)) for t in set(hx) | set(hp) if hx.get(t, 0) != hp.get(t, 0)}
    if diff:
        out['type_histogram'] = len(diff)
        notes.append('type histogram differs (type: xbox, pc): %s' % diff)
    return out, notes


def tree_index(tree):
    """{(type, id): {md5 of data|reloc}} for ShaderLib (9) and Material (10) sections of every DRM under tree"""
    import glob
    import hashlib
    import drm_write as DW
    world = collections.defaultdict(set)
    for p in glob.glob(os.path.join(tree, '**', '*.drm'), recursive=True):
        try:
            D = DW.read(open(p, 'rb').read(), 'le')
        except Exception:
            continue
        for s in D.sections:
            if s.type in (9, 10):
                world[(s.type, s.id)].add(hashlib.md5(s.data + b'|' + s.reloc).hexdigest())
    return world


def sameid(path, world):
    import hashlib
    import struct
    import drm_write as DW
    D = DW.read(open(path, 'rb').read(), 'le')
    have9 = {s.id for s in D.sections if s.type == 9}
    out, new = collections.Counter(), collections.Counter()
    for s in D.sections:
        if s.type not in (9, 10):
            continue
        w = world.get((s.type, s.id))
        if not w:
            new[s.type] += 1
        elif hashlib.md5(s.data + b'|' + s.reloc).hexdigest() not in w:
            out['different_bytes_%d' % s.type] += 1
        if s.type == 10:
            for v in struct.unpack_from('<4I', s.data, 0x28):
                if v and v not in have9:
                    out['lib_missing'] += 1
    return dict(out), 'new ids: %d libs, %d materials' % (new[9], new[10])


def checks(path, tmp, world=None):
    """{tool: {kind: count}}, {tool: note}"""
    name = os.path.basename(path)
    d = os.path.join(tmp, os.path.splitext(name)[0])
    os.makedirs(d, exist_ok=True)
    one = os.path.join(d, name)
    if not os.path.isfile(one):
        shutil.copyfile(path, one)
    res, notes = {}, {}

    res['struct'], n = struct_check(one)
    notes['struct'] = '; '.join(n)

    rc, out, err, sec = run(['engine_walk_check.py', '--dir', d, '--jobs', '1'])
    k = collections.Counter()
    for ln in out.splitlines():
        m = re.match(r'^\s+(\S+)\s+(\S+)\s+(\S+)\s+(\d+) in\s+\d+ files', ln)
        if m:
            k['%s/%s/%s' % m.group(1, 2, 3)] += int(m.group(4))
    res['engine_walk_check'] = dict(k) if rc == 0 else {'tool_error': 1}
    notes['engine_walk_check'] = '%ss%s' % (sec, '' if rc == 0 else ' ' + (err or out).strip()[-200:])

    rc, out, err, sec = run(['dtp_audit.py', 'scan', '--set', d])
    m = re.search(r'^findings (\{.*\}) files', out, re.M)
    res['dtp_audit'] = (ast.literal_eval(m.group(1)) if m else {'tool_error': 1})
    notes['dtp_audit'] = '%ss' % sec

    rc, out, err, sec = run(['model_point_fix.py', 'scan', '--set', d])
    m = re.search(r'TOTAL words (\d+)', out)
    res['model_point_fix'] = {'words': int(m.group(1))} if m else {'tool_error': 1}
    notes['model_point_fix'] = '%ss' % sec

    rc, out, err, sec = run(['dlc_fix_scan.py', d])
    k = {}
    for ln in out.splitlines():
        m = re.match(r'^(\S+\.drm) (\{.*\})$', ln)
        if m:
            k = ast.literal_eval(m.group(2))
    res['dlc_fix_scan'] = k if rc == 0 else {'tool_error': 1}
    notes['dlc_fix_scan'] = '%ss' % sec

    rc, out, err, sec = run(['hinfo_audit.py', 'check', one])
    m = re.search(r'VIOLATIONS (\d+)', out)
    res['hinfo_audit'] = {'violations': int(m.group(1))} if m else {'tool_error': 1}
    notes['hinfo_audit'] = '%ss' % sec

    rc, out, err, sec = run(['animinfo_check.py', one])
    m = re.search(r'dtps with animinfo (\d+) BAD (\[.*\])\s*$', out, re.S)
    if m:
        bad = ast.literal_eval(m.group(2))
        res['animinfo_check'] = dict(collections.Counter(b[1] for b in bad))
        notes['animinfo_check'] = '%ss, %s DTPs with animinfo%s' % (sec, m.group(1), ' (list truncated at 8)' if len(bad) >= 8 else '')
    else:
        res['animinfo_check'] = {'tool_error': 1} if rc else {}
        notes['animinfo_check'] = '%ss' % sec

    rc, out, err, sec = run(['model_validate.py', one])
    w = sum(int(m.group(1)) for m in re.finditer(r'^\S+ DTP \d+ words fixed (\d+)', out, re.M))
    res['model_validate'] = {'words': w} if rc == 0 else {'tool_error': 1}
    notes['model_validate'] = '%ss' % sec

    if world is not None:
        res['sameid'], notes['sameid'] = sameid(one, world)
    return res, notes


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('cand')
    ap.add_argument('ref')
    ap.add_argument('--json')
    ap.add_argument('--tree', help='mods tree of the core (e.g. a baseline): same id = same bytes for libs / materials')
    ap.add_argument('--keep', help='use this folder for the per-file copies and keep it')
    a = ap.parse_args()
    world = tree_index(a.tree) if a.tree else None
    tmp = a.keep or tempfile.mkdtemp(prefix='costume_gate_')
    try:
        files = {}
        for role, folder in (('ref', a.ref), ('cand', a.cand)):
            for n in sorted(os.listdir(folder)):
                if n.lower().endswith('.drm'):
                    print('[%s] %s ...' % (role, n), flush=True)
                    res, notes = checks(os.path.join(folder, n), os.path.join(tmp, role), world if role == 'cand' else None)
                    files[role, n] = res
                    for tool in res:
                        print('  %-18s %-40s %s' % (tool, json.dumps(res[tool], sort_keys=True)[:200], notes.get(tool, '')),
                              flush=True)
    finally:
        if not a.keep:
            shutil.rmtree(tmp, ignore_errors=True)

    worst = collections.defaultdict(int)
    for (role, n), res in files.items():
        if role == 'ref':
            for tool, kinds in res.items():
                for kind, c in kinds.items():
                    worst[tool, kind] = max(worst[tool, kind], c)
    report, fail = {}, False
    print('\n== verdict (excess = more than the worst reference file; engine_walk_check severity info not compared)')
    for (role, n), res in sorted(files.items()):
        if role != 'cand':
            continue
        excess = {}
        for tool, kinds in res.items():
            for kind, c in kinds.items():
                if tool == 'engine_walk_check' and kind.endswith('/info'):
                    continue
                if c > worst[tool, kind]:
                    excess['%s:%s' % (tool, kind)] = (c, worst[tool, kind])
        report[n] = dict(checks=res, excess=excess)
        fail |= bool(excess)
        print('%-24s %s' % (n, 'PASS' if not excess else 'EXCESS %s' % excess))
    if a.json:
        json.dump(dict(reference={n: r for (role, n), r in files.items() if role == 'ref'}, candidates=report), open(a.json, 'w'),
                  indent=1, sort_keys=True)
    return 1 if fail else 0


if __name__ == '__main__':
    sys.exit(main())
