"""build_variants.py - builds every exe the exe chain can produce from the git history and lists their MD5.

The exe chain (chain.py + rebuild.py in this folder) turns the Steamless exe 56d1ce2d into the shipped exe, one stage
script after the other. Every stage script asserts its input MD5, so an exe is fixed by the script versions of a git
state. This tool answers "which build is this exe?" for any exe that came out of the chain at any commit:
  plan    collects git states (branches matching --ref-regex, explicit --ref, every commit of --main since --since,
          with --reflog also the earlier heads of the matched branches), drops those without chain.py and groups the
          rest by a key over the chain's script files (same key = same scripts = same exes); one worktree per group is
          built, --control N more members as a determinism check.
  build   one git worktree per group (detached), the Steamless exe placed as rebuild.py expects, then one worker process
          per worktree in parallel (--jobs). Each worker imports that worktree's own rebuild.py (prepare() / stage()),
          adds missing script folders to DIRS, runs the whole chain and keeps going after an MD5 that is not the
          expected one (a later stage then refuses on its input assert, which is recorded too); s1..s7 run solo on the
          tuload output. Then the cross rounds: every stage script on every other exe that came out of the stage before
          it in any group (stage 46 on each 45, 48 with and without 47, ...). Exes are kept once per MD5 in OUT/by_md5/.
  masks   the stage manifests (NEW.json: data.mask_file_offset / mask_default) give the run-time mask words; variants with
          each mask 0, one bit cleared, or (masks of up to 4 bits) every subset are hashed in memory, not written.
  list    writes the hash list TSV (one row per MD5 + stage + input + script), marks --known MD5s and --find targets.
  diff    section-wise byte diff of two exes (ranges, section names, VAs).
Every path comes from the command line. The exes are game-derived files: keep OUT outside the repository.
Git states from before 2026-12-03 have a chain.py with absolute paths of one machine; their workers fail at prepare().

usage (from the checkout root, Python 3 with requirements.txt, clang as for rebuild.py):
  python -I -B work/ws/exe_chain/tools/build_variants.py plan  --repo . --out PLAN.json [--main origin/main]
          [--since 2026-12-03] [--ref-regex REGEX] [--ref LABEL=REV ...] [--reflog] [--control 2] [--strip-prefix P]
  python -I -B work/ws/exe_chain/tools/build_variants.py build --plan PLAN.json --repo . --wt-root DIR --out DIR
          --steamless EXE --xenia DIR --xbox-base DIR --clang DIR [--jobs 12] [--rounds 2]
  python -I -B work/ws/exe_chain/tools/build_variants.py masks --out DIR
  python -I -B work/ws/exe_chain/tools/build_variants.py list  --plan PLAN.json --out DIR --tsv FILE [--known TSV]
          [--find MD5 ...] [--public] [--only-remote origin --repo .]
  python -I -B work/ws/exe_chain/tools/build_variants.py diff  A.exe B.exe
--xenia / --xbox-base / --clang are rebuild.py's TRU_XENIA / TRU_XBOX_BASE / CLANG_DIR. Worker processes are started by
build (one per worktree; each runs the chain's stage scripts one after the other).
exit: 0 ok, 1 a target of --find was not found, 2 usage or input problem
"""
import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time

STEAMLESS_MD5 = '56d1ce2dffa62f16354063da2df44d5a'
CHAIN_PY = 'work/ws/exe_chain/tools/chain.py'
REBUILD_DIR = 'work/ws/exe_chain/tools'
OWNER_PREFIXES = []   # --strip-prefix: topic-branch prefixes dropped from labels
LABELS_SHOWN = 4   # branch labels per row in the list, the rest is counted
SOLO_STAGES = ('s1', 's2', 's3', 's4', 's5', 's6', 's7')
REFERENCE_ROWS = [('b36da327a320eab8b5c8464b27685840', 'input', 'Steam tru.exe v1.1 (SteamStub), see docs/INSTALL.md'),
                  ('76b4da2fd9178299065bb83412f324ef', 'input', 'GOG tru.exe, normalised to the Steamless exe by the installer'),
                  (STEAMLESS_MD5, '0 vanilla', 'Steamless output of the Steam exe = chain input')]


def md5_bytes(data):
    return hashlib.md5(data).hexdigest()


def md5_file(path):
    digest = hashlib.md5()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def git(repo, *args):
    result = subprocess.run(['git', '-C', repo] + list(args), capture_output=True, text=True, encoding='utf-8', errors='replace')
    return result.returncode, result.stdout


def log_line(text):
    print('%s %s' % (time.strftime('%H:%M:%S'), text), flush=True)


# ---------------------------------------------------------------- plan
def public_label(ref):
    """ref name as remote:branch, without the topic-branch prefixes of --strip-prefix"""
    name = re.sub(r'^refs/(heads|remotes)/', '', ref)
    parts = name.split('/')
    if parts[0] in ('origin', 'fork'):
        remote, rest = parts[0], parts[1:]
    else:
        remote, rest = 'local', parts
    if len(rest) > 1 and rest[0] in OWNER_PREFIXES:
        rest = rest[1:]
    return '%s:%s' % (remote, '/'.join(rest))


def chain_script_dirs(chain_text):
    dirs = set()
    for match in re.finditer(r"'(work/ws/[A-Za-z0-9_./]+?)/[A-Za-z0-9_]+\.py", chain_text):
        top = '/'.join(match.group(1).split('/')[:3])
        dirs.add(top)
    dirs.add('work/ws/exe_chain')
    dirs.add('work/ws/dlc2_tuport')   # asmx.py
    return sorted(dirs)


def chain_key(repo, rev):
    code, chain_text = git(repo, 'show', '%s:%s' % (rev, CHAIN_PY))
    if code:
        return None, []
    dirs = chain_script_dirs(chain_text)
    code, listing = git(repo, 'ls-tree', '-r', rev, '--', 'tools', *dirs)
    rows = []
    for line in listing.splitlines():
        meta, path = line.split('\t', 1)
        if not path.endswith('.py'):
            continue
        if path.startswith('tools/') and path.count('/') > 1:
            continue
        rows.append('%s %s' % (meta.split()[2], path))
    return hashlib.sha1('\n'.join(sorted(rows)).encode()).hexdigest(), dirs


def commit_info(repo, rev):
    code, out = git(repo, 'log', '-1', '--format=%H %cI', rev)
    if code or not out.strip():
        return None, None
    sha, date = out.split()
    return sha, date


def collect_candidates(args):
    candidates = []
    code, refs = git(args.repo, 'for-each-ref', '--format=%(refname)', 'refs/heads', 'refs/remotes')
    for ref in refs.split():
        if ref.endswith('/HEAD'):
            continue
        if args.ref_regex and re.search(args.ref_regex, ref):
            candidates.append((public_label(ref), ref))
            if args.reflog:   # earlier heads of the branch (rewritten or force-pushed versions)
                code, older = git(args.repo, 'reflog', 'show', '--format=%H', ref)
                for number, rev in enumerate(older.split()[1:], 1):
                    candidates.append(('%s~reflog%d' % (public_label(ref), number), rev))
    for item in args.ref or []:
        label, rev = item.split('=', 1)
        candidates.append((label, rev))
    code, revs = git(args.repo, 'rev-list', '--since=%s' % args.since, args.main)
    for rev in revs.split():
        candidates.append(('%s@%s' % (public_label(args.main), rev[:8]), rev))
    return candidates


def cmd_plan(args):
    OWNER_PREFIXES.extend(args.strip_prefix or [])
    groups = {}
    skipped = []
    for label, rev in collect_candidates(args):
        sha, date = commit_info(args.repo, rev)
        if not sha:
            skipped.append(dict(label=label, rev=rev, why='unknown revision'))
            continue
        key, dirs = chain_key(args.repo, sha)
        if not key:
            skipped.append(dict(label=label, rev=sha, date=date, why='no %s' % CHAIN_PY))
            continue
        group = groups.setdefault(key, dict(key=key, dirs=dirs, members=[]))
        if not any(m['sha'] == sha and m['label'] == label for m in group['members']):
            group['members'].append(dict(label=label, sha=sha, date=date))
    builds = []
    for group in groups.values():
        group['members'].sort(key=lambda m: (m['date'], m['label']))
        named = [m for m in group['members'] if '@' not in m['label']]
        rep = (named or group['members'])[0]
        builds.append(dict(key=group['key'], sha=rep['sha'], role='build'))
    controls = [g for g in groups.values() if len({m['sha'] for m in g['members']}) > 1]
    controls.sort(key=lambda g: g['members'][-1]['date'], reverse=True)
    for group in controls[:args.control]:
        used = {b['sha'] for b in builds if b['key'] == group['key']}
        other = next(m for m in reversed(group['members']) if m['sha'] not in used)
        builds.append(dict(key=group['key'], sha=other['sha'], role='control'))
    plan = dict(made=time.strftime('%Y-%m-%d %H:%M:%S'), main=args.main, since=args.since, ref_regex=args.ref_regex,
                groups=sorted(groups.values(), key=lambda g: g['members'][0]['date']), builds=builds, skipped=skipped)
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(plan, handle, indent=1)
    members = sum(len(g['members']) for g in groups.values())
    log_line('plan: %d git states with a chain in %d groups, %d builds (%d control), %d skipped -> %s'
             % (members, len(groups), len(builds), len(builds) - len(groups), len(skipped), args.out))
    return 0


# ---------------------------------------------------------------- worker (runs inside one worktree)
def load_rebuild(worktree):
    sys.path.insert(0, os.path.join(worktree, REBUILD_DIR))
    import rebuild   # the worktree's own rebuild.py (imports its chain.py)
    need = set()
    for entry in rebuild.CHAIN:
        script = entry[3]
        if not script or not script.startswith('work/ws/') or script.startswith('work/ws/exe_chain/'):
            continue
        need.add(os.path.dirname(script.split(' ')[0]))
    added = sorted(need - set(rebuild.DIRS))
    rebuild.DIRS.extend(added)   # older rebuild.py versions miss script folders (stage_climb before bf18960d)
    os.makedirs(rebuild.BASE, exist_ok=True)
    rebuild.prepare()
    return rebuild, added


def run_stage(rebuild, entry, inp, out, log):
    name = entry[0]
    if os.path.exists(out):
        os.remove(out)
    try:
        if name in SOLO_STAGES:
            rc, last = rebuild.run([rebuild.SRC + entry[3], inp, out] + list(entry[4]), log)
            how = 'script'
        else:
            how, rc, last = rebuild.stage(name, inp, out, log)
    except Exception as error:   # a refused input assert ends up here only for builtin stages
        how, rc, last = 'exception', 1, [repr(error)]
    got = md5_file(out) if rc == 0 and os.path.exists(out) else None
    return dict(method=how, rc=rc, last=(last[0] if last else '')[:200], out_md5=got)


def stage_record(index, entry, inp_md5, result, out):
    expected = entry[1]
    return dict(index=index, name=entry[0], script=entry[3], extra=list(entry[4]), expected=expected, in_md5=inp_md5,
                out_md5=result['out_md5'], ok=bool(result['out_md5'] and result['out_md5'].startswith(expected)),
                rc=result['rc'], method=result['method'], last=result['last'], file=out if result['out_md5'] else None)


def worker_chain(rebuild, tmp, log):
    records = []
    chain = rebuild.CHAIN
    prev = rebuild.W + chain[0][2]
    prev_md5 = md5_file(prev)
    records.append(dict(index=0, name=chain[0][0], script='input', extra=[], expected=chain[0][1], in_md5=None,
                        out_md5=prev_md5, ok=prev_md5 == chain[0][1], rc=0, method='input', last='', file=None))
    tuload_out = None
    for index, entry in enumerate(chain):
        if index == 0 or entry[0] in SOLO_STAGES:
            continue
        out = os.path.join(tmp, '%02d_%s.exe' % (index, entry[0]))
        log.write('\n=== %s in %s (%s)\n' % (entry[0], prev, prev_md5))
        result = run_stage(rebuild, entry, prev, out, log)
        records.append(stage_record(index, entry, prev_md5, result, out))
        log_line('  %02d %-10s in %s out %s %s' % (index, entry[0], prev_md5[:8], (result['out_md5'] or '-')[:8],
                                                     'SI' if records[-1]['ok'] else 'NO (%s)' % records[-1]['last'][:60]))
        if not result['out_md5']:
            break
        if entry[0] == 'tuload':
            tuload_out = (out, result['out_md5'])
        prev, prev_md5 = out, result['out_md5']
    if tuload_out:
        for index, entry in enumerate(chain):
            if entry[0] not in SOLO_STAGES:
                continue
            out = os.path.join(tmp, 'solo_%s.exe' % entry[0])
            result = run_stage(rebuild, entry, tuload_out[0], out, log)
            records.append(stage_record(index, entry, tuload_out[1], result, out))
    return records


def worker_cross(rebuild, tmp, jobs, log):
    records = []
    by_name = {entry[0]: (index, entry) for index, entry in enumerate(rebuild.CHAIN)}
    for number, job in enumerate(jobs):
        index, entry = by_name[job['name']]
        out = os.path.join(tmp, 'x%04d_%02d_%s.exe' % (number, index, entry[0]))
        result = run_stage(rebuild, entry, os.path.abspath(job['input']), out, log)
        record = stage_record(index, entry, job['in_md5'], result, out)
        record['cross'] = True
        records.append(record)
    return records


def cmd_worker(args):
    rebuild, added = load_rebuild(args.wt)
    os.makedirs(args.tmp, exist_ok=True)
    with open(os.path.join(args.tmp, 'worker_%s.log' % ('cross' if args.cross else 'chain')), 'w', encoding='utf-8') as log:
        if args.cross:
            with open(args.cross, encoding='utf-8') as handle:
                records = worker_cross(rebuild, args.tmp, json.load(handle), log)
        else:
            records = worker_chain(rebuild, args.tmp, log)
    for record in records:
        keep_by_md5(record, args.store)
    with open(args.result, 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(dict(worktree=os.path.basename(args.wt), dirs_added=added, records=records), handle, indent=1)
    return 0


def keep_by_md5(record, store):
    """move a built exe (and its manifest) to STORE/<md5>.exe once; duplicates are removed (own build outputs)"""
    path = record.get('file')
    if not path or not os.path.exists(path):
        record['file'] = None
        return
    target = os.path.join(store, record['out_md5'] + '.exe')
    manifest = os.path.splitext(path)[0] + '.json'
    move_or_drop(path, target)
    if os.path.exists(manifest):
        move_or_drop(manifest, os.path.join(store, record['out_md5'] + '.json'))
    record['file'] = os.path.basename(target)


def move_or_drop(path, target):
    """the virus scanner may still hold a fresh exe: retry, and leave the temp copy when it stays locked"""
    for attempt in range(10):
        try:
            if os.path.exists(target):
                os.remove(path)
            else:
                os.replace(path, target)
            return
        except PermissionError:
            time.sleep(0.5 * (attempt + 1))
    if not os.path.exists(target):
        shutil.copyfile(path, target)


# ---------------------------------------------------------------- build
def prepare_worktree(args, build):
    worktree = os.path.join(args.wt_root, 'wt_%s' % build['sha'][:8])
    if not os.path.isdir(worktree):
        code, out = git(args.repo, 'worktree', 'add', '--detach', worktree, build['sha'])
        if code:
            return None, 'worktree add failed: %s' % out.strip()
    code, head = git(worktree, 'rev-parse', 'HEAD')
    if head.strip() != build['sha']:
        return None, 'worktree HEAD %s is not %s' % (head.strip(), build['sha'])
    if os.path.exists(os.path.join(worktree, REBUILD_DIR.replace('tools', 'rebuild'), 'src')):
        return worktree, 'kept (rebuild/src exists from an earlier run, prepare() overwrites it)'
    target = os.path.join(worktree, 'work', 'laa', 'tru_steam.exe.unpacked.exe')
    if not os.path.exists(target):
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copyfile(args.steamless, target)
    if md5_file(target) != STEAMLESS_MD5:
        return None, 'start exe in the worktree has the wrong MD5'
    return worktree, 'ready'


def worker_env(args):
    env = dict(os.environ)
    env['TRU_XENIA'] = args.xenia
    env['TRU_XBOX_BASE'] = args.xbox_base
    env['CLANG_DIR'] = args.clang
    return env


def launch_worker(args, worktree, tag, cross_file=None):
    tmp = os.path.join(args.out, 'tmp', tag)
    result = os.path.join(args.out, 'runs', '%s.json' % tag)
    command = [sys.executable, '-I', '-B', os.path.abspath(__file__), 'worker', '--wt', worktree, '--tmp', tmp,
               '--store', os.path.join(args.out, 'by_md5'), '--result', result]
    if cross_file:
        command += ['--cross', cross_file]
    started = time.time()
    with open(os.path.join(args.out, 'runs', '%s.stdout.txt' % tag), 'w', encoding='utf-8') as out:
        proc = subprocess.run(command, env=worker_env(args), stdout=out, stderr=subprocess.STDOUT, timeout=args.timeout)
    return tag, proc.returncode, time.time() - started, result


def run_pool(args, tasks):
    """tasks: list of (worktree, tag, cross_file); returns {tag: (rc, seconds, result json)}"""
    done = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(launch_worker, args, wt, tag, cross) for wt, tag, cross in tasks]
        for future in concurrent.futures.as_completed(futures):
            try:
                tag, rc, seconds, result = future.result()
            except subprocess.TimeoutExpired as error:
                log_line('worker timed out: %s' % error)
                continue
            done[tag] = (rc, seconds, result)
            log_line('worker %s rc=%d %.0f s (%d/%d)' % (tag, rc, seconds, len(done), len(tasks)))
    return done


def load_records(out_dir):
    records = []
    runs = os.path.join(out_dir, 'runs')
    for name in sorted(os.listdir(runs)):
        if not name.endswith('.json'):
            continue
        with open(os.path.join(runs, name), encoding='utf-8') as handle:
            data = json.load(handle)
        for record in data['records']:
            record['run'] = name[:-5]
            records.append(record)
    return records


def script_blob(repo, sha, script, cache):
    key = (sha, script)
    if key not in cache:
        blobs = []
        for part in script.replace(' + ', ' ').split():
            path = part if '/' in part else os.path.dirname(script.split(' ')[0]) + '/' + part
            code, out = git(repo, 'rev-parse', '%s:%s' % (sha, path))
            blobs.append(out.strip() if code == 0 else 'missing:' + path)
        cache[key] = ','.join(blobs)
    return cache[key]


def cross_jobs(args, plan, records, done_pairs, blob_cache):
    """stage script x every other exe that came out of the stage before it, deduplicated by (script blob, args, input)"""
    by_run = {}
    for record in records:
        by_run.setdefault(record['run'], []).append(record)
    outputs_by_name = {}
    outputs_by_index = {}
    for record in records:
        if record['out_md5'] and record.get('file'):
            outputs_by_name.setdefault(record['name'], {})[record['out_md5']] = record['file']
            outputs_by_index.setdefault(record['index'], {})[record['out_md5']] = record['file']
    jobs = {}
    for build in plan['builds']:
        tag = build['sha'][:8]
        chain_records = [r for r in by_run.get(tag, []) if not r.get('cross') and r['script'] != 'input']
        chain_records = [r for r in chain_records if r['name'] not in SOLO_STAGES]
        previous_name = 'vanilla'
        previous_index = 0
        for record in sorted(chain_records, key=lambda r: r['index']):
            if record['script'].startswith('BUILTIN'):
                previous_name, previous_index = record['name'], record['index']
                continue
            candidates = dict(outputs_by_name.get(previous_name, {}))
            candidates.update(outputs_by_index.get(previous_index, {}))
            blob = script_blob(args.repo, build['sha'], record['script'], blob_cache)
            for in_md5, file_name in candidates.items():
                pair = (blob, record['name'], ' '.join(record['extra']), in_md5)
                if pair in done_pairs:
                    continue
                done_pairs.add(pair)
                jobs.setdefault(tag, []).append(dict(name=record['name'], in_md5=in_md5,
                                                     input=os.path.join(args.out, 'by_md5', file_name)))
            previous_name, previous_index = record['name'], record['index']
    return jobs


def cmd_build(args):
    with open(args.plan, encoding='utf-8') as handle:
        plan = json.load(handle)
    if md5_file(args.steamless) != STEAMLESS_MD5:
        log_line('refused: --steamless is not %s' % STEAMLESS_MD5)
        return 2
    for sub in ('runs', 'tmp', 'by_md5'):
        os.makedirs(os.path.join(args.out, sub), exist_ok=True)
    started = time.time()
    tasks = []
    worktrees = {}
    for build in plan['builds']:
        worktree, state = prepare_worktree(args, build)
        log_line('worktree %s %s: %s' % (build['sha'][:8], build['role'], state))
        if worktree:
            worktrees[build['sha'][:8]] = worktree
            tasks.append((worktree, build['sha'][:8], None))
    run_pool(args, tasks)
    blob_cache = {}
    done_pairs = set()
    for record in load_records(args.out):   # the chain runs themselves are done pairs
        if record['script'] == 'input' or record['script'].startswith('BUILTIN'):
            continue
        sha = next(b['sha'] for b in plan['builds'] if b['sha'][:8] == record['run'].split('_')[0])
        done_pairs.add((script_blob(args.repo, sha, record['script'], blob_cache), record['name'], ' '.join(record['extra']),
                        record['in_md5']))
    for round_number in range(1, args.rounds + 1):
        jobs = cross_jobs(args, plan, load_records(args.out), done_pairs, blob_cache)
        count = sum(len(v) for v in jobs.values())
        log_line('cross round %d: %d jobs in %d worktrees' % (round_number, count, len(jobs)))
        if not count:
            break
        tasks = []
        for tag, job_list in jobs.items():
            cross_file = os.path.join(args.out, 'runs', '%s_cross%d.jobs' % (tag, round_number))
            with open(cross_file, 'w', encoding='utf-8', newline='\n') as handle:
                json.dump(job_list, handle, indent=1)
            tasks.append((worktrees[tag], '%s_cross%d' % (tag, round_number), cross_file))
        run_pool(args, tasks)
    log_line('build done in %.0f s' % (time.time() - started))
    return 0


# ---------------------------------------------------------------- masks
def mask_values(default):
    bits = [1 << b for b in range(32) if default & (1 << b)]
    values = {0, default}
    values.update(default & ~bit for bit in bits)
    if len(bits) <= 4:
        for subset in range(1 << len(bits)):
            values.add(sum(bit for n, bit in enumerate(bits) if subset & (1 << n)))
    return sorted(values)


def cmd_masks(args):
    store = os.path.join(args.out, 'by_md5')
    rows = []
    for name in sorted(os.listdir(store)):
        if not name.endswith('.json'):
            continue
        md5 = name[:-5]
        exe = os.path.join(store, md5 + '.exe')
        if not os.path.exists(exe):
            continue
        with open(os.path.join(store, name), encoding='utf-8') as handle:
            manifest = json.load(handle)
        data_block = manifest.get('data') or {}
        if 'mask_file_offset' not in data_block or 'mask_default' not in data_block:
            continue
        offset = int(data_block['mask_file_offset'], 16)
        default = int(data_block['mask_default'], 16)
        with open(exe, 'rb') as handle:
            body = bytearray(handle.read())
        if struct.unpack_from('<I', body, offset)[0] != default:
            continue
        for value in mask_values(default):
            if value == default:
                continue
            struct.pack_into('<I', body, offset, value)
            rows.append(dict(base=md5, offset=hex(offset), default=hex(default), value=hex(value), md5=md5_bytes(body)))
        struct.pack_into('<I', body, offset, default)
    with open(os.path.join(args.out, 'mask_variants.json'), 'w', encoding='utf-8', newline='\n') as handle:
        json.dump(rows, handle, indent=1)
    log_line('masks: %d variants from %d manifests with a mask word' % (len(rows), len({r['base'] for r in rows})))
    return 0


# ---------------------------------------------------------------- list
def read_known(path):
    known = {}
    if not path:
        return known
    with open(path, encoding='utf-8') as handle:
        for line in handle.read().splitlines()[1:]:
            parts = line.split('\t')
            if parts and re.fullmatch(r'[0-9a-fA-F]{32}', parts[0]):
                known[parts[0].lower()] = known.get(parts[0].lower(), 0) + 1
    return known


def member_index(plan):
    """build sha8 -> (group members); used for the chain / branch and commit columns"""
    by_key = {g['key']: g for g in plan['groups']}
    return {b['sha'][:8]: by_key[b['key']]['members'] for b in plan['builds']}


def published_member(member, remote):
    """a published commit keeps its label only when that label is a branch of the remote (local names are dropped)"""
    label = member['label']
    if not (label.startswith(remote + ':') and '~reflog' not in label):
        label = '-'
    return dict(member, label=label)


def cmd_list(args):
    with open(args.plan, encoding='utf-8') as handle:
        plan = json.load(handle)
    members = member_index(plan)
    if args.only_remote:   # keep only git states that are reachable from a branch of that remote (published)
        code, out = git(args.repo, 'rev-list', '--remotes=%s' % args.only_remote)
        published = set(out.split())
        members = {tag: [published_member(m, args.only_remote) for m in group if m['sha'] in published]
                   for tag, group in members.items()}
    known = read_known(args.known)
    rows = {}
    for record in load_records(args.out):
        if not record['out_md5'] or record['script'] == 'input':
            continue
        script = record['script'].split(' ')[0] if not record['script'].startswith('BUILTIN') else 'builtin laa'
        if record['extra']:
            script += ' ' + ' '.join(record['extra'])
        key = (record['out_md5'], record['index'], record['name'], record['in_md5'], script)
        row = rows.setdefault(key, dict(members=[], cross=True, expected=record['expected'], runs=set()))
        row['members'].extend(members.get(record['run'].split('_')[0], []))
        row['cross'] = row['cross'] and bool(record.get('cross'))
        row['runs'].add(record['run'].split('_')[0])
    masks = []
    mask_file = os.path.join(args.out, 'mask_variants.json')
    if os.path.exists(mask_file):
        with open(mask_file, encoding='utf-8') as handle:
            masks = json.load(handle)
    lines = []
    header = ['md5', 'stage', 'chain_or_branch', 'commit', 'date', 'input_md5', 'script', 'note']
    if not args.public:
        header.insert(7, 'known')
    for md5, stage_name, note in REFERENCE_ROWS:
        line = [md5, stage_name, '-', '-', '-', '-', 'input', note]
        if not args.public:
            line.insert(7, str(known.get(md5, 0)))
        lines.append(line)
    for (md5, index, name, in_md5, script), row in sorted(rows.items(), key=lambda kv: (kv[0][1], kv[0][2], kv[0][0])):
        seen = {}
        for member in row['members']:
            seen.setdefault((member['label'], member['sha']), member)
        if not seen and args.only_remote:
            continue
        ordered = sorted(seen.values(), key=lambda m: m['date'])
        labels = sorted({m['label'] for m in ordered if '@' not in m['label'] and m['label'] != '-'})
        commits = sorted({m['sha'][:8] for m in ordered})
        mains = [m for m in ordered if '@' in m['label']]
        parts = labels[:LABELS_SHOWN] + (['+%d more branches' % (len(labels) - LABELS_SHOWN)] if len(labels) > LABELS_SHOWN else [])
        if mains:
            parts.append('main x%d (%s .. %s)' % (len(mains), mains[0]['sha'][:8], mains[-1]['sha'][:8]))
        chain_text = ' '.join(parts) if parts else '-'
        status = 'expected md5' if md5.startswith(row['expected']) else 'differs from chain.py (%s)' % row['expected'][:8]
        if row['cross']:
            status += '; cross build (script of this state on another input)'
        note = '%s; %d commits' % (status, len(commits))
        line = ['%s' % md5, '%d %s' % (index, name), chain_text, ordered[0]['sha'][:8] if ordered else '-',
                ordered[0]['date'][:10] if ordered else '-', in_md5 or '-', script, note]
        if not args.public:
            line.insert(7, str(known.get(md5, 0)))
        lines.append(line)
    listed = {line[0] for line in lines}
    for mask in masks:
        if mask['base'] not in listed:
            continue
        line = [mask['md5'], 'mask', '-', '-', '-', mask['base'], 'mask word %s = %s (default %s)' % (mask['offset'], mask['value'],
                mask['default']), 'not a chain output: the run-time mask word changed in the file']
        if not args.public:
            line.insert(7, str(known.get(mask['md5'], 0)))
        lines.append(line)
    with open(args.tsv, 'w', encoding='utf-8', newline='\n') as handle:
        handle.write('\t'.join(header) + '\n')
        for line in lines:
            handle.write('\t'.join(line) + '\n')
    produced = {line[0] for line in lines}
    log_line('list: %d rows, %d distinct md5 (%d chain / cross, %d mask) -> %s'
             % (len(lines), len(produced), len({k[0] for k in rows}), len({m['md5'] for m in masks}), args.tsv))
    if known:
        explained = sorted(set(known) & produced)
        log_line('known: %d distinct md5, %d explained, %d not explained' % (len(known), len(explained), len(known) - len(explained)))
        for md5 in sorted(set(known) - produced):
            print('not explained\t%s\t%d file(s)' % (md5, known[md5]))
    missing = 0
    for target in args.find or []:
        hits = [line for line in lines if line[0] == target.lower()]
        log_line('find %s: %s' % (target.lower(), 'FOUND %s' % [h[1:4] for h in hits] if hits else 'not found'))
        missing += 0 if hits else 1
    return 1 if missing else 0


# ---------------------------------------------------------------- diff
def sections(body):
    pe = struct.unpack_from('<I', body, 0x3c)[0]
    count = struct.unpack_from('<H', body, pe + 6)[0]
    optional = struct.unpack_from('<H', body, pe + 20)[0]
    table = pe + 24 + optional
    result = [('headers', 0, 0x1000, 0)]
    for number in range(count):
        base = table + 40 * number
        name = body[base:base + 8].rstrip(b'\0').decode('latin-1')
        va, raw_size, raw = struct.unpack_from('<I', body, base + 12)[0], *struct.unpack_from('<II', body, base + 16)
        result.append((name, raw, raw_size, va))
    return result


def cmd_diff(args):
    with open(args.a, 'rb') as handle:
        first = handle.read()
    with open(args.b, 'rb') as handle:
        second = handle.read()
    print('A %s %d bytes, B %s %d bytes' % (md5_bytes(first), len(first), md5_bytes(second), len(second)))
    table = sections(second if len(second) >= len(first) else first)
    size = max(len(first), len(second))
    ranges = []
    start = None
    for offset in range(size):
        same = offset < len(first) and offset < len(second) and first[offset] == second[offset]
        if not same and start is None:
            start = offset
        if same and start is not None:
            ranges.append((start, offset))
            start = None
    if start is not None:
        ranges.append((start, size))
    for begin, end in ranges:
        name, va = '?', None
        for sec_name, raw, raw_size, sec_va in table:
            if raw <= begin < raw + raw_size:
                name, va = sec_name, 0x400000 + sec_va + begin - raw
        print('%08x..%08x %5d B %-8s VA %s' % (begin, end, end - begin, name, hex(va) if va is not None else '-'))
    print('%d ranges, %d bytes differ' % (len(ranges), sum(e - b for b, e in ranges)))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('plan')
    p.add_argument('--repo', required=True)
    p.add_argument('--out', required=True)
    p.add_argument('--main', default='origin/main')
    p.add_argument('--since', default='2026-12-03')
    p.add_argument('--ref-regex', default=r'stage|chain|exe-')
    p.add_argument('--ref', action='append')
    p.add_argument('--control', type=int, default=2)
    p.add_argument('--strip-prefix', action='append')
    p.add_argument('--reflog', action='store_true', help='also every earlier head in the reflog of the matched branches')
    p = sub.add_parser('build')
    for name in ('--plan', '--repo', '--wt-root', '--out', '--steamless', '--xenia', '--xbox-base', '--clang'):
        p.add_argument(name, required=True)
    p.add_argument('--jobs', type=int, default=max(1, (os.cpu_count() or 2) // 3))
    p.add_argument('--rounds', type=int, default=2)
    p.add_argument('--timeout', type=int, default=3600)
    p = sub.add_parser('worker')
    for name in ('--wt', '--tmp', '--store', '--result'):
        p.add_argument(name, required=True)
    p.add_argument('--cross')
    p = sub.add_parser('masks')
    p.add_argument('--out', required=True)
    p = sub.add_parser('list')
    p.add_argument('--plan', required=True)
    p.add_argument('--out', required=True)
    p.add_argument('--tsv', required=True)
    p.add_argument('--known')
    p.add_argument('--find', action='append')
    p.add_argument('--public', action='store_true', help='no "known" column')
    p.add_argument('--only-remote', help='keep only git states reachable from this remote (e.g. origin)')
    p.add_argument('--repo', default='.')
    p = sub.add_parser('diff')
    p.add_argument('a')
    p.add_argument('b')
    args = parser.parse_args()
    for name in ('repo', 'out', 'plan', 'wt_root', 'steamless', 'xenia', 'xbox_base', 'clang', 'wt', 'tmp', 'store', 'result',
                 'cross', 'tsv', 'known'):
        if getattr(args, name, None):   # stage scripts run with cwd = the worktree's rebuild folder
            setattr(args, name, os.path.abspath(getattr(args, name)))
    return dict(plan=cmd_plan, build=cmd_build, worker=cmd_worker, masks=cmd_masks, list=cmd_list, diff=cmd_diff)[args.command](args)


if __name__ == '__main__':
    sys.exit(main())
