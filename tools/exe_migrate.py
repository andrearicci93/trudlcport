#!/usr/bin/env python3
"""exe_migrate.py - migration steps for tru.exe: from the exe a player has (any chain stage, found by md5) to a target md5.

Every exe the chain ever made is a row of docs/data/exe_hash_list.tsv (md5, stage, ..., input_md5, script). The column
input_md5 links the rows into a graph: one edge per row, input_md5 -> md5, made by the row's script. A migration is a
path in that graph from the md5 of the player's exe to the target md5 (the kit exe, or a stage of the list). The version
is the md5 (content addressed), not the stage number: stage 46 has two md5, stage 45 two rows with the same output.
There is no step back: an exe newer than the target, or on another branch, has no path (the installer then starts
from the original exe, as before).

Each step runs the stage script of the repository as it is (python -I -B <script> IN OUT [args]) on a COPY in a work
folder; after every step the md5 of its output must be the edge's md5, else the run stops there. An edge is usable only
when its script is in this checkout, needs no /path/to/... placeholder (those are run by work/ws/exe_chain/tools/
rebuild.py) and does not pin another input md5 than the edge's (a script that was renumbered later). Scripts that
assemble code (work/ws/dlc2_tuport/exe_build/asmx.py) need clang: --clang DIR, else CLANG_DIR, else clang on PATH,
else <ProgramFiles>/LLVM/bin.

Commands (from the repository root):
  python -I tools/exe_migrate.py plan (--exe FILE | --from MD5) (--to MD5 | --stage STAGE | --kit DIR) [--json]
      the path, without writing anything; exit 0 = a path that can run here, 1 = no path / not runnable, 2 = usage.
  python -I tools/exe_migrate.py run --exe FILE (--to MD5 | --stage STAGE | --kit DIR) --work DIR [--out FILE]
                                     [--clang DIR] [--json REPORT]
      runs the path on a copy in DIR (one file per step, NN_<stage>.exe + the stage script's .json); --out gets the
      final exe only when every step gave its md5. --out must not be the input file. Exit 0 = target reached.
  python -I tools/exe_migrate.py --selftest     fake chains (linear, branched, no path, wrong input md5, a step that
                                                 gives a wrong md5, a placeholder script, plan writes nothing)
STAGE: "52" or "52 veincam" (an error when it names more than one md5). Library: load_graph(), plan(), run_plan().
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
HASH_LIST = os.path.join(REPO, 'docs', 'data', 'exe_hash_list.tsv')
STEP_TIMEOUT_S = 900
MD5_RE = re.compile(r'^[0-9a-f]{32}$')
HEX32_RE = re.compile(r"""['"]([0-9a-f]{32})['"]""")
IN_MD5_RE = re.compile(r"""^IN_MD5\s*=\s*['"]([0-9a-f]{32})['"]""", re.MULTILINE)


def md5_file(path):
    """hex md5 of a file, read in blocks"""
    h = hashlib.md5()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


class Edge(object):
    """one row of the hash list: input md5 -> md5 by a script"""

    def __init__(self, src, dst, stage, script, args, date, commit):
        self.src, self.dst, self.stage, self.script, self.args = src, dst, stage, script, args
        self.date, self.commit = date, commit
        self.status, self.why, self.clang = 'unchecked', '', False

    def as_dict(self):
        """JSON view"""
        return dict(stage=self.stage, input=self.src, output=self.dst, script=self.script, args=self.args,
                    status=self.status, why=self.why, needs_clang=self.clang)


class Graph(object):
    """nodes (md5 -> stage labels) and edges of the hash list"""

    def __init__(self):
        self.edges, self.labels = [], {}

    def label(self, md5):
        """stage label(s) of an md5, '' when unknown"""
        return ' / '.join(self.labels.get(md5, []))

    def known(self, md5):
        """md5 is in the list (any row)"""
        return md5 in self.labels


def load_graph(path=HASH_LIST, repo=REPO):
    """edges of the hash list, each checked against the scripts of this checkout (status / why / clang)"""
    graph = Graph()
    with open(path, encoding='utf-8') as fh:
        lines = fh.read().splitlines()
    for line in lines[1:]:
        cols = line.split('\t')
        if len(cols) < 7 or not MD5_RE.match(cols[0]):
            continue
        md5, stage, commit, date, src, script = cols[0], cols[1], cols[3], cols[4], cols[5], cols[6]
        labels = graph.labels.setdefault(md5, [])
        tag = 'mask variant' if stage == 'mask' else stage
        if tag not in labels:
            labels.append(tag)
        if stage in ('input', 'mask') or not MD5_RE.match(src):
            continue
        parts = script.split()
        edge = Edge(src, md5, stage, parts[0] if parts else '', parts[1:], date, commit)
        check_edge(edge, repo)
        graph.edges.append(edge)
    return graph


def check_edge(edge, repo):
    """usable / not usable here, by the script file of this checkout"""
    if edge.script == 'builtin' and edge.args == ['laa']:
        edge.status = 'ok'
        return
    path = os.path.join(repo, edge.script)
    if not edge.script.endswith('.py') or not os.path.isfile(path):
        edge.status, edge.why = 'missing', 'script not in this checkout: %s' % edge.script
        return
    with open(path, encoding='utf-8', errors='replace') as fh:
        text = fh.read()
    if '/path/to/' in text:
        edge.status, edge.why = 'placeholder', 'script needs the /path/to/ placeholders of rebuild.py'
        return
    pinned = IN_MD5_RE.findall(text) or [h for h in HEX32_RE.findall(text) if h == edge.src]
    if pinned and edge.src not in pinned:
        edge.status, edge.why = 'input', 'script now expects input %s, the row says %s' % (pinned[0][:8], edge.src[:8])
        return
    edge.clang = 'import asmx' in text
    edge.status = 'ok'


def find_clang(given=None):
    """folder with clang(.exe) or None"""
    exe = 'clang.exe' if os.name == 'nt' else 'clang'
    folders = [given, os.environ.get('CLANG_DIR')]
    on_path = shutil.which('clang')
    if on_path:
        folders.append(os.path.dirname(on_path))
    if os.environ.get('ProgramFiles'):
        folders.append(os.path.join(os.environ['ProgramFiles'], 'LLVM', 'bin'))
    for folder in folders:
        if folder and os.path.isfile(os.path.join(folder, exe)):
            return folder
    return None


def resolve_target(graph, to=None, stage=None, kit=None):
    """target md5 from --to / --stage / --kit; raises ValueError with the reason"""
    if to:
        to = to.lower()
        if not MD5_RE.match(to):
            raise ValueError('--to is not an md5: %s' % to)
        return to
    if kit:
        with open(os.path.join(kit, 'manifest.json'), encoding='utf-8') as fh:
            exe = (json.load(fh).get('exe') or {}).get('md5')
        if not exe:
            raise ValueError('the kit manifest names no exe md5: %s' % kit)
        return exe.lower()
    if stage:
        want = stage.strip().lower()
        hits = sorted({e.dst for e in graph.edges if e.stage.lower() == want or e.stage.split()[0] == want})
        if len(hits) == 1:
            return hits[0]
        if not hits:
            raise ValueError('no stage %s in the list' % stage)
        raise ValueError('stage %s has %d md5 (%s): give --to' % (stage, len(hits), ', '.join(h[:8] for h in hits)))
    raise ValueError('no target: --to, --stage or --kit')


def _order(edges):
    """parallel edges: newest row first (the script of this checkout makes the newest row's bytes)"""
    return sorted(edges, key=lambda e: e.date, reverse=True)


def find_path(graph, src, dst, usable_only=True):
    """shortest list of edges src -> dst (breadth first), None when there is none"""
    if src == dst:
        return []
    out = {}
    for edge in graph.edges:
        if usable_only and edge.status != 'ok':
            continue
        out.setdefault(edge.src, []).append(edge)
    prev, todo = {src: None}, [src]
    while todo:
        nxt = []
        for node in todo:
            for edge in _order(out.get(node, [])):
                if edge.dst in prev:
                    continue
                prev[edge.dst] = edge
                if edge.dst == dst:
                    path = []
                    while edge is not None:
                        path.append(edge)
                        edge = prev[edge.src]
                    return path[::-1]
                nxt.append(edge.dst)
        todo = nxt
    return None


def plan(graph, src, dst, clang_dir=None):
    """the migration plan as a dict: ready (can run here), steps, reason, needs_clang, clang"""
    res = dict(schema='exe_migrate/1', input=src, input_label=graph.label(src), target=dst,
               target_label=graph.label(dst), steps=[], ready=False, reason='', needs_clang=False, clang=None)
    if not graph.known(src):
        res['reason'] = 'the input md5 %s is not in the hash list' % src
        return res
    if src == dst:
        res.update(ready=True, reason='the input is already the target')
        return res
    path = find_path(graph, src, dst)
    if path is None:
        blocked = find_path(graph, src, dst, usable_only=False)
        if blocked:
            bad = [e for e in blocked if e.status != 'ok']
            res['steps'] = [e.as_dict() for e in blocked]
            res['reason'] = 'a path exists, but %d step(s) cannot run from this checkout: %s' % (
                len(bad), '; '.join('%s: %s' % (e.stage, e.why) for e in bad[:3]))
        else:
            res['reason'] = 'no path from %s (%s) to %s (%s): newer, on another branch, or not linked by input_md5' % (
                src[:8], graph.label(src) or '?', dst[:8], graph.label(dst) or '?')
        return res
    res['steps'] = [e.as_dict() for e in path]
    res['needs_clang'] = any(e.clang for e in path)
    res['clang'] = find_clang(clang_dir) if res['needs_clang'] else None
    if res['needs_clang'] and not res['clang']:
        res['reason'] = 'clang is needed (stages %s) and was not found: --clang DIR or CLANG_DIR' % ', '.join(
            e.stage for e in path if e.clang)
        return res
    res['ready'] = True
    return res


def _set_laa(src, dst):
    """builtin laa: the large-address-aware flag in the PE header (as work/ws/exe_chain/tools/rebuild.py)"""
    with open(src, 'rb') as fh:
        data = bytearray(fh.read())
    pe = struct.unpack_from('<I', data, 0x3c)[0]
    flags = struct.unpack_from('<H', data, pe + 0x16)[0]
    struct.pack_into('<H', data, pe + 0x16, flags | 0x20)
    with open(dst, 'wb') as fh:
        fh.write(data)


def _run_step(step, inp, out, work, repo, python, clang, log):
    """one step; returns (rc, last line of its output)"""
    if step['script'] == 'builtin':
        _set_laa(inp, out)
        return 0, 'builtin laa'
    env = dict(os.environ)
    if clang:
        env['PATH'] = clang + os.pathsep + env.get('PATH', '')
    cmd = [python, '-I', '-B', os.path.join(repo, step['script']), inp, out] + list(step['args'])
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=work, timeout=STEP_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        log.append(dict(cmd=cmd, rc=None, out='timeout after %d s' % STEP_TIMEOUT_S))
        return 124, 'timeout after %d s' % STEP_TIMEOUT_S
    text = (r.stdout + r.stderr).strip()
    log.append(dict(cmd=cmd, rc=r.returncode, out=text[-3000:]))
    return r.returncode, text.splitlines()[-1] if text else ''


def run_plan(graph, pl, exe, work, out=None, repo=REPO, python=None, say=print):
    """runs a ready plan on a copy of exe in work; returns the report dict (ok, steps with md5, final)"""
    python = python or sys.executable
    work, exe = os.path.abspath(work), os.path.abspath(exe)        # the scripts run with the work folder as cwd
    rep = dict(pl, ok=False, results=[], final=None, log=[])
    if not pl['ready']:
        rep['reason'] = rep['reason'] or 'plan not ready'
        return rep
    if out and os.path.exists(out) and os.path.exists(exe) and os.path.samefile(out, exe):
        rep['reason'] = '--out is the input file: the input is never changed'
        return rep
    got = md5_file(exe)
    if got != pl['input']:
        rep['reason'] = 'the input exe changed: md5 %s, the plan is for %s' % (got, pl['input'])
        return rep
    os.makedirs(work, exist_ok=True)
    cur = os.path.join(work, '00_input.exe')
    shutil.copyfile(exe, cur)
    if md5_file(cur) != pl['input']:
        rep['reason'] = 'the copy in the work folder differs from the input (disk / antivirus?)'
        return rep
    for n, step in enumerate(pl['steps'], 1):
        nxt = os.path.join(work, '%02d_%s.exe' % (n, re.sub(r'[^0-9A-Za-z]+', '_', step['stage']).strip('_')))
        t0 = time.time()
        rc, last = _run_step(step, cur, nxt, work, repo, python, pl.get('clang'), rep['log'])
        md5 = md5_file(nxt) if rc == 0 and os.path.isfile(nxt) else None
        ok = md5 == step['output']
        rep['results'].append(dict(stage=step['stage'], rc=rc, md5=md5, expected=step['output'], ok=ok,
                                   seconds=round(time.time() - t0, 1), last=last[:200]))
        say('  step %d/%d %-14s rc %s  md5 %s  expected %s  %s' % (n, len(pl['steps']), step['stage'], rc,
            (md5 or '-')[:8], step['output'][:8], 'ok' if ok else 'STOP'))
        if not ok:
            what = graph.label(md5) if md5 else ''
            rep['reason'] = 'step %d (%s) gave %s%s instead of %s: %s' % (
                n, step['stage'], md5 or 'no output (rc %s)' % rc, ' (= %s)' % what if what else '', step['output'],
                last[:200])
            return rep
        cur = nxt
    rep['final'] = cur
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        shutil.copyfile(cur, out)
        if md5_file(out) != pl['target']:
            rep['reason'] = 'the copy at --out differs from the result (disk / antivirus?)'
            return rep
    rep['ok'] = True
    rep['reason'] = 'target reached in %d step(s)' % len(pl['steps'])
    return rep


def describe(pl):
    """human lines of a plan"""
    lines = ['input  %s %s' % (pl['input'], pl['input_label'] or '(not in the list)'),
             'target %s %s' % (pl['target'], pl['target_label'] or '(not in the list)')]
    for n, s in enumerate(pl['steps'], 1):
        lines.append('  %d. %-14s %s -> %s  %s%s%s' % (n, s['stage'], s['input'][:8], s['output'][:8],
                     ' '.join([s['script']] + list(s['args'])), ' [clang]' if s['needs_clang'] else '',
                     '' if s['status'] == 'ok' else ' [%s: %s]' % (s['status'], s['why'])))
    lines.append(('READY: ' if pl['ready'] else 'NOT READY: ') + (pl['reason'] or '%d step(s)' % len(pl['steps'])))
    return lines


# ------------------------------------------------------------------ selftest
class _Checks(object):
    def __init__(self):
        self.n, self.bad = 0, []

    def ok(self, cond, what):
        self.n += 1
        if not cond:
            self.bad.append(what)
        print('  %s %s' % ('ok  ' if cond else 'FAIL', what))


def _fake_script(folder, name, in_md5, tail, wrong=False, placeholder=False):
    """a stage script like the real ones: asserts IN_MD5, appends bytes, writes OUT and OUT.json"""
    lines = ['import sys, hashlib, json, os',
             'src, dst = sys.argv[1], sys.argv[2]',
             "IN_MD5 = '%s'" % in_md5,
             "d = open(src, 'rb').read()",
             "assert hashlib.md5(d).hexdigest() == IN_MD5, 'unexpected IN ' + hashlib.md5(d).hexdigest()",
             'd += %r' % (tail + (b'!' if wrong else b'')),
             "open(dst, 'wb').write(d)",
             "json.dump(dict(md5=hashlib.md5(d).hexdigest()), open(os.path.splitext(dst)[0] + '.json', 'w'))",
             "print('ok', dst, hashlib.md5(d).hexdigest())"]
    if placeholder:
        lines.insert(1, "ROOT = '/path/to/trudlcport'")
    path = os.path.join(folder, name)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join(lines) + '\n')
    return 'work/ws/fake/' + name


def _h(b):
    return hashlib.md5(b).hexdigest()


def selftest():
    c = _Checks()
    root = tempfile.mkdtemp(prefix='exe_migrate_selftest_')
    try:
        repo = os.path.join(root, 'repo')
        sdir = os.path.join(repo, 'work', 'ws', 'fake')
        os.makedirs(sdir)
        A = b'MZ' + b'\0' * 0x3a + struct.pack('<I', 0x40) + b'PE\0\0' + b'\0' * 64   # a PE header for the laa builtin
        B, C = A + b'b', A + b'bc'
        D, E = A + b'd', A + b'de'
        F, G = A + b'bcf', A + b'bcg'
        X = A + b'x'                                               # stage whose script expects another input
        rows = [('input', A, None, 'input')]
        rows.append(('1 b', B, A, _fake_script(sdir, 's_b.py', _h(A), b'b')))
        rows.append(('2 c', C, B, _fake_script(sdir, 's_c.py', _h(B), b'c')))
        rows.append(('1 d', D, A, _fake_script(sdir, 's_d.py', _h(A), b'd')))
        rows.append(('2 e', E, D, _fake_script(sdir, 's_e.py', _h(D), b'e')))
        rows.append(('3 f', F, C, _fake_script(sdir, 's_f.py', _h(C), b'f', wrong=True)))   # gives the wrong md5
        rows.append(('3 g', G, C, _fake_script(sdir, 's_g.py', _h(C), b'g', placeholder=True)))
        rows.append(('2 x', X, B, _fake_script(sdir, 's_x.py', _h(D), b'x')))                # pins D, row says B
        laa = bytearray(A)
        struct.pack_into('<H', laa, 0x40 + 0x16, 0x20)
        rows.append(('1 laa', bytes(laa), A, 'builtin laa'))
        tsv = os.path.join(repo, 'list.tsv')
        with open(tsv, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('md5\tstage\tchain_or_branch\tcommit\tdate\tinput_md5\tscript\tnote\n')
            for n, (stage, data, src, script) in enumerate(rows):
                fh.write('\t'.join([_h(data), stage, 'test', 'c%d' % n, '2026-12-%02d' % (n + 1),
                                    _h(src) if src else '-', script, 'fake']) + '\n')
        g = load_graph(tsv, repo)
        st = {e.stage: e.status for e in g.edges}
        c.ok(st['1 b'] == 'ok' and st['2 e'] == 'ok', 'scripts with the right IN_MD5 are usable')
        c.ok(st['3 g'] == 'placeholder', 'a /path/to/ script is not usable (%s)' % st['3 g'])
        c.ok(st['2 x'] == 'input', 'a script that pins another input is not usable (%s)' % st['2 x'])
        inp = os.path.join(root, 'game', 'tru.exe')
        os.makedirs(os.path.dirname(inp))
        with open(inp, 'wb') as fh:
            fh.write(A)
        # linear
        p = plan(g, _h(A), _h(C))
        c.ok(p['ready'] and [s['stage'] for s in p['steps']] == ['1 b', '2 c'], 'linear: A -> B -> C planned')
        work = os.path.join(root, 'w1')
        r = run_plan(g, p, inp, work, os.path.join(root, 'out', 'tru.exe'), repo=repo, say=lambda s: None)
        c.ok(r['ok'] and md5_file(os.path.join(root, 'out', 'tru.exe')) == _h(C), 'linear: run reaches C, --out = C')
        c.ok(md5_file(inp) == _h(A), 'the input file is unchanged')
        c.ok(os.path.isfile(os.path.join(work, '02_2_c.json')), 'the stage script wrote its .json in the work folder')
        # branched
        p = plan(g, _h(A), _h(E))
        c.ok(p['ready'] and [s['stage'] for s in p['steps']] == ['1 d', '2 e'], 'branched: A -> D -> E')
        p = plan(g, _h(B), _h(E))
        c.ok(not p['ready'] and 'no path' in p['reason'], 'other branch: B -> E has no path')
        # no path back
        p = plan(g, _h(C), _h(A))
        c.ok(not p['ready'] and 'no path' in p['reason'], 'no step back: C -> A has no path')
        # same
        p = plan(g, _h(C), _h(C))
        c.ok(p['ready'] and p['steps'] == [], 'input = target: ready, 0 steps')
        # unknown / wrong input md5
        p = plan(g, _h(b'other exe'), _h(C))
        c.ok(not p['ready'] and 'not in the hash list' in p['reason'], 'unknown input md5: not ready')
        p = plan(g, _h(A), _h(C))
        with open(inp, 'wb') as fh:
            fh.write(A + b'changed')
        r = run_plan(g, p, inp, os.path.join(root, 'w2'), repo=repo, say=lambda s: None)
        c.ok(not r['ok'] and 'input exe changed' in r['reason'], 'input changed after the plan: refused')
        with open(inp, 'wb') as fh:
            fh.write(A)
        # placeholder / pinned input on the only path
        p = plan(g, _h(C), _h(G))
        c.ok(not p['ready'] and 'cannot run' in p['reason'], 'path only through a placeholder script: not ready')
        p = plan(g, _h(B), _h(X))
        c.ok(not p['ready'] and 'cannot run' in p['reason'], 'path only through a script that pins another input')
        # a step with the wrong md5
        p = plan(g, _h(A), _h(F))
        out_f = os.path.join(root, 'out', 'f.exe')
        r = run_plan(g, p, inp, os.path.join(root, 'w3'), out_f, repo=repo, say=lambda s: None)
        c.ok(not r['ok'] and 'step 3' in r['reason'] and not os.path.exists(out_f),
             'step 3 gives a wrong md5: stopped, nothing at --out')
        c.ok([x['ok'] for x in r['results']] == [True, True, False], 'results: 2 ok steps, the third stops')
        # builtin laa
        p = plan(g, _h(A), _h(bytes(laa)))
        r = run_plan(g, p, inp, os.path.join(root, 'w4'), repo=repo, say=lambda s: None)
        c.ok(r['ok'], 'builtin laa step')
        # --out = input refused
        p = plan(g, _h(A), _h(C))
        r = run_plan(g, p, inp, os.path.join(root, 'w5'), inp, repo=repo, say=lambda s: None)
        c.ok(not r['ok'] and md5_file(inp) == _h(A), '--out = input: refused, input unchanged')
        # targets
        c.ok(resolve_target(g, stage='2 e') == _h(E), '--stage "2 e" resolves')
        try:
            resolve_target(g, stage='2')
            c.ok(False, '--stage 2 (three md5) is refused')
        except ValueError as e:
            c.ok('give --to' in str(e), '--stage 2 (three md5) is refused')
        # plan writes nothing
        before = sorted(os.listdir(root))
        rc = main(['plan', '--exe', inp, '--to', _h(C), '--list', tsv, '--repo', repo])
        c.ok(rc == 0 and sorted(os.listdir(root)) == before, 'plan command: exit 0, nothing written')
        rc = main(['plan', '--exe', inp, '--to', _h(G), '--list', tsv, '--repo', repo])
        c.ok(rc == 1, 'plan command without a runnable path: exit 1')
        # the real list of this checkout parses (no game data needed)
        if os.path.isfile(HASH_LIST):
            real = load_graph()
            c.ok(len(real.edges) > 40, 'real hash list: %d edges' % len(real.edges))
            p = plan(real, '817b2ddc362bb9adc85177b892589704', 'c2b13f5faef10b10eae89ae202085c47', clang_dir=None)
            c.ok([s['stage'] for s in p['steps']] == ['50 continue', '51 threadcap', '52 veincam'],
                 'real list: stage 49 -> 52 = 50 continue, 51 threadcap, 52 veincam')
            p = plan(real, 'c2b13f5faef10b10eae89ae202085c47', '817b2ddc362bb9adc85177b892589704')
            c.ok(not p['ready'], 'real list: 52 -> 49 has no path')
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print('exe_migrate selftest: %d checks, %d failed -> %s' % (c.n, len(c.bad), 'FAIL' if c.bad else 'pass'))
    return 1 if c.bad else 0


# ------------------------------------------------------------------ command line
def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv == ['--selftest']:
        return selftest()
    ap = argparse.ArgumentParser(prog='exe_migrate.py', description=__doc__.split('\n')[0])
    ap.add_argument('command', choices=('plan', 'run'))
    ap.add_argument('--exe', help='the exe to start from (only read)')
    ap.add_argument('--from', dest='src', help='md5 to start from (plan only)')
    ap.add_argument('--to', help='target md5')
    ap.add_argument('--stage', help='target stage, e.g. "52" or "52 veincam"')
    ap.add_argument('--kit', help='kit folder: the target is the exe md5 of its manifest.json')
    ap.add_argument('--work', help='work folder for the copies (run)')
    ap.add_argument('--out', help='where the final exe goes (run; never the input)')
    ap.add_argument('--clang', help='folder with clang(.exe)')
    ap.add_argument('--json', nargs='?', const='-', help='plan: print JSON; run: also write the report here')
    ap.add_argument('--list', default=HASH_LIST, help=argparse.SUPPRESS)
    ap.add_argument('--repo', default=REPO, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    graph = load_graph(a.list, a.repo)
    try:
        dst = resolve_target(graph, a.to, a.stage, a.kit)
    except (ValueError, OSError) as e:
        print('exe_migrate: %s' % e)
        return 2
    if a.exe:
        if not os.path.isfile(a.exe):
            print('exe_migrate: not a file: %s' % a.exe)
            return 2
        src = md5_file(a.exe)
    elif a.src and a.command == 'plan':
        src = a.src.lower()
    else:
        print('exe_migrate: --exe is needed (--from only for plan)')
        return 2
    pl = plan(graph, src, dst, a.clang)
    if a.command == 'plan':
        if a.json:
            print(json.dumps(pl, indent=1))
        else:
            print('\n'.join(describe(pl)))
        return 0 if pl['ready'] else 1
    if not a.work:
        print('exe_migrate: run needs --work')
        return 2
    print('\n'.join(describe(pl)))
    if not pl['ready']:
        return 1
    rep = run_plan(graph, pl, a.exe, a.work, a.out, a.repo)
    print(('DONE: ' if rep['ok'] else 'STOPPED: ') + rep['reason'])
    if a.json and a.json != '-':
        with open(a.json, 'w', encoding='utf-8') as fh:
            json.dump(rep, fh, indent=1)
    return 0 if rep['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
