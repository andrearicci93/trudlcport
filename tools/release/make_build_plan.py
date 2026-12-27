"""make_build_plan.py - one command from a finished build to the build plan docs/data/install_plan/ (docs/BUILD_PLAN.md).

Runs these steps one after the other and stops at the first that fails:
  sources   map_sources_kit.py            which file of the player every finished file comes from
  kit1      build_patches_kit.py          a kit with the rules alone
  orders, numbers, fixes                  section_<name>_build.py: the three tables docs/data/section_*.json
  kit2      build_patches_kit.py          the kit again, now with the tables
  plan      install_plan_build.py         the plan; every file is made once from it and checked by md5
The kits stay in the work folder, they are not for players. Written into the repository: the three tables and the plan.
With --update only what changed since the plan in the repository, minutes instead of 1.5 hours:
  sources   as above; every finished file whose md5 is not the one of the plan has changed
  kit       build_patches_kit.py          a kit of the changed files and the exe, with the three tables as they are
  plan      install_plan_build.py         these files of the plan replaced, files the build no longer has taken out, all others stay as they are; then every md5 of the plan is
                                          compared with the build
It does not see a change of the tables, of the rules or of the installer: then make the whole plan.
usage: python -I tools/release/make_build_plan.py --baseline BUILD --exe-md5 MD5 [--pc DIR] [--dlc DIR] [--xbox-tu FILE] [--work DIR]
       [--index DIR] [--update] [--from STEP] [--jobs N] | --selftest
--baseline: folder of the finished build (with mods/), or its name under work/baseline/; --exe-md5: md5 of the finished tru.exe
--pc, --dlc, --xbox-tu, --work: default from trudlc.settings.json (game_dir, xbox_dlc_dir, xbox_game_dir, out_dir)
--index: folder that keeps the indexes of the game archives for the next run (default: out_dir/build_plan_index; made from game files)
--from STEP: go on with this step after a stop, with what the steps before left in the work folder
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path[:0] = [os.path.join(REPO, 'tools')]
import install_plan
import settings

STEPS = ('sources', 'kit1', 'orders', 'numbers', 'fixes', 'kit2', 'plan')
UPDATE = ('sources', 'kit', 'plan')
INDEXES = ('pcent_', 'pcshd_', 'pc_parts_', 'xbox_tex2_')     # indexes of the archives a kit leaves next to it: the next kit takes them over
KIT_LIMIT = 100 << 20                                         # a kit is about 14 MB; far more means that the sources do not fit


def baseline_folder(name):
    folder = name if os.path.isdir(name) else os.path.join(REPO, 'work', 'baseline', name)
    if not os.path.isdir(os.path.join(folder, 'mods')):
        sys.exit('No finished build with a mods folder: %s' % folder)
    drms = sorted(glob.glob(os.path.join(folder, 'mods', '*.drm')))
    if not drms:
        sys.exit('No DRM in %s' % os.path.join(folder, 'mods'))
    for path in drms:
        with open(path, 'rb') as fh:
            if fh.read(4) != b'CDRM':
                sys.exit('%s is not packed (CDRM). Give the build as the game gets it, not an unpacked working copy' % os.path.basename(path))
    return os.path.abspath(folder)


def folder_size(folder):
    return sum(os.path.getsize(os.path.join(d, f)) for d, _, names in os.walk(folder) for f in names)


def share_indexes(first, second):
    if not os.path.isdir(first):
        return
    os.makedirs(second, exist_ok=True)
    for name in os.listdir(first):
        source, target = os.path.join(first, name), os.path.join(second, name)
        if not name.startswith(INDEXES) or name.endswith('.tmp') or os.path.exists(target):
            continue
        (shutil.copytree if os.path.isdir(source) else shutil.copy2)(source, target)


def commands(a):
    """step -> script and arguments"""
    first, second, sources = (os.path.join(a.work, n) for n in ('kit1', 'kit2', 'sources.json'))
    files, jobs = ['--pc', a.pc, '--dlc', a.dlc], ['--jobs', a.jobs] if a.jobs else []

    def kit(folder):
        return ['build_patches_kit.py', '--baseline', a.baseline, '--sources', sources, '--out', os.path.join(folder, 'kit'), '--exe-md5', a.exe_md5, *files, '--xbox-tu', a.xbox_tu, *jobs]

    def table(name, *more):
        return ['section_%s_build.py' % name, '--baseline', a.baseline, *more, *files, '--index', first, *jobs]

    made = ['--kit', os.path.join(first, 'kit')]
    return dict(sources=['map_sources_kit.py', '--baseline', a.baseline, '--out', sources, *files], kit1=kit(first), orders=table('orders', '--sources', sources),
                numbers=table('numbers', '--sources', sources, *made), fixes=table('fixes', *made), kit2=kit(second),
                plan=['install_plan_build.py', '--kit', os.path.join(second, 'kit'), *files, '--xbox-tu', a.xbox_tu, '--index', second, *jobs])


def differences(rows, plan, exe_md5):
    """(changed or new files, files that are gone) of a build against the plan; rows: of sources.json. A file without a source of the
    player is no part of a plan (a list the port wrote)"""
    now = {r['rel']: r['md5'] for r in rows if r.get('source')}
    then = {e['rel']: e['md5'] for e in plan['files']}
    changed = sorted(rel for rel, md5 in now.items() if then.get(rel) != md5)
    if (plan.get('exe') or {}).get('md5') != exe_md5:
        changed.append('tru.exe')
    return changed, sorted(set(then) - set(now))


def update_commands(a, changed, gone=()):
    """step -> script and arguments of --update; the exe is always asked for, it takes no time"""
    kit, sources = os.path.join(a.work, 'kit'), os.path.join(a.work, 'sources.json')
    files, jobs = ['--pc', a.pc, '--dlc', a.dlc], ['--jobs', a.jobs] if a.jobs else []
    only = ','.join(sorted({*changed, 'tru.exe'}))
    return dict(kit=['build_patches_kit.py', '--baseline', a.baseline, '--sources', sources, '--out', kit, '--exe-md5', a.exe_md5, '--only', only, *files,
                     '--xbox-tu', a.xbox_tu, *jobs],
                plan=['install_plan_build.py', '--update', '--kit', kit, *files, '--xbox-tu', a.xbox_tu, '--index', a.work, *jobs,
                      *(['--drop', ','.join(gone)] if gone else [])])


def update(a):
    if a.first == 'sources':
        run('sources', commands(a)['sources'], a.work)

    def compare():
        with open(os.path.join(a.work, 'sources.json'), encoding='utf-8') as fh:
            return differences(json.load(fh)['rows'], install_plan.load(), a.exe_md5)
    changed, gone = compare()
    if not changed and not gone:
        print('Nothing to do: the plan makes this build already.')
        return
    print('%d changed: %s' % (len(changed), ', '.join(changed)), flush=True)
    if gone:
        print('%d leave the plan: %s' % (len(gone), ', '.join(gone)), flush=True)
    steps = update_commands(a, changed, gone)
    for step in UPDATE[max(1, UPDATE.index(a.first)):]:
        share_indexes(a.index, a.work)
        run(step, steps[step], a.work)
        share_indexes(a.work, a.index)
    changed, gone = compare()
    if changed or gone:
        sys.exit('The plan does not give this build: %s' % ', '.join(changed + gone))
    print('Done, every file of the plan has the md5 of the build. Look at the own words listed above, then docs/BUILD_PLAN.md, "Before the commit".')


def run(step, command, work):
    log, start = os.path.join(work, step + '.log'), time.time()
    print('%s %s ... (%s)' % (time.strftime('%H:%M:%S'), step, log), flush=True)
    with open(log, 'w', encoding='utf-8') as fh:
        code = subprocess.run([sys.executable, '-u', '-I', '-X', 'utf8', os.path.join(HERE, command[0]), *command[1:]], stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=REPO).returncode
    with open(log, encoding='utf-8', errors='replace') as fh:
        lines = [line.rstrip() for line in fh if line.strip()]
    for line in lines[-12 if step == 'plan' or code else -1:]:
        print('    ' + line[:300])
    print('    exit %d, %.0f s' % (code, time.time() - start), flush=True)
    if code:
        sys.exit('Stopped at %s. After the cause is gone go on with: --from %s' % (step, step))


def make(a):
    steps = commands(a)
    for step in STEPS[STEPS.index(a.first):]:
        if step == 'kit2':
            share_indexes(os.path.join(a.work, 'kit1'), os.path.join(a.work, 'kit2'))
        if step in ('kit1', 'kit2'):
            os.makedirs(os.path.join(a.work, step), exist_ok=True)
            share_indexes(a.index, os.path.join(a.work, step))
        run(step, steps[step], a.work)
        if step in ('kit1', 'kit2'):
            share_indexes(os.path.join(a.work, step), a.index)
        if step in ('kit1', 'kit2') and folder_size(os.path.join(a.work, step, 'kit')) > KIT_LIMIT:
            sys.exit('The kit is larger than %d MB: the sources do not fit this build' % (KIT_LIMIT >> 20))
    print('Done. Look at the own words listed above, then commit docs/data/install_plan/ and docs/data/section_*.json (docs/BUILD_PLAN.md).')


def selftest():
    bad = []

    def check(name, good):
        print('%s %s' % ('ok  ' if good else 'FAIL', name))
        if not good:
            bad.append(name)

    def stops(name, text):
        try:
            baseline_folder(name)
        except SystemExit as stop:
            return text in str(stop)
        return False

    rows = [dict(rel='a', md5='1', source=1), dict(rel='b', md5='2', source=1), dict(rel='c', md5='3', source=1), dict(rel='MD5.txt', md5='4', source=None)]
    plan = dict(files=[dict(rel='a', md5='1'), dict(rel='b', md5='0'), dict(rel='d', md5='5')], exe=dict(md5='x'))
    check('changed, new and missing files are found, a list the port wrote is none', differences(rows, plan, 'x') == (['b', 'c'], ['d']))
    check('a changed exe is found', differences(rows[:1], dict(plan, files=plan['files'][:1]), 'y') == (['tru.exe'], []))
    with tempfile.TemporaryDirectory() as folder:
        build = os.path.join(folder, 'build')
        os.makedirs(os.path.join(build, 'mods'))
        check('a build without a DRM stops', stops(build, 'No DRM'))
        with open(os.path.join(build, 'mods', 'a.drm'), 'wb') as fh:
            fh.write(b'CDRM1234')
        check('a packed build is taken', baseline_folder(build) == os.path.abspath(build))
        with open(os.path.join(build, 'mods', 'b.drm'), 'wb') as fh:
            fh.write(b'\x15\0\0\0')
        check('an unpacked DRM stops with its name', stops(build, 'b.drm'))
        check('a folder without mods stops', stops(folder, 'No finished build'))
        a = argparse.Namespace(baseline=build, exe_md5='0' * 32, pc='PC', dlc='DLC', xbox_tu='TU', work=folder, jobs=None, first='sources')
        steps = commands(a)
        check('every step has a command', tuple(steps) == STEPS)
        few = update_commands(a, ['b', 'c'])
        check('--update: the changed files and the exe, the plan is updated', few['kit'][few['kit'].index('--only') + 1] == 'b,c,tru.exe' and '--update' in few['plan'] and '--drop' not in few['plan'])
        check('--update: a file the build no longer has leaves the plan', update_commands(a, ['b'], ['d'])['plan'][-2:] == ['--drop', 'd'])
        check('every script is there', all(os.path.isfile(os.path.join(HERE, c[0])) for c in steps.values()))
        check('the tables use the first kit, the plan the second', 'kit1' in ' '.join(steps['fixes']) and 'kit2' in ' '.join(steps['plan']) and 'kit1' not in ' '.join(steps['plan']))
        first, second = os.path.join(folder, 'kit1'), os.path.join(folder, 'kit2')
        os.makedirs(os.path.join(first, 'pcshd_1'))
        for name in ('pcent_1.json', 'pcent_2.json.tmp', 'patch_cache.bin'):
            open(os.path.join(first, name), 'w').close()
        share_indexes(first, second)
        share_indexes(os.path.join(folder, 'none'), second)
        check('only the finished indexes are taken over, a folder that is not there is no error', sorted(os.listdir(second)) == ['pcent_1.json', 'pcshd_1'])
    print('selftest: %s' % ('FAILED: ' + ', '.join(bad) if bad else 'all ok'))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    for option in ('--baseline', '--exe-md5', '--pc', '--dlc', '--xbox-tu', '--work', '--index', '--jobs'):
        ap.add_argument(option)
    ap.add_argument('--from', dest='first', choices=list(dict.fromkeys(STEPS + UPDATE)), default=STEPS[0])
    ap.add_argument('--update', action='store_true', help='only the files that changed since the plan in the repository')
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.baseline or not a.exe_md5:
        ap.error('--baseline and --exe-md5 are needed')
    if a.first not in (UPDATE if a.update else STEPS):
        ap.error('--from %s: the steps are %s' % (a.first, ', '.join(UPDATE if a.update else STEPS)))
    a.pc = settings.setting('game_dir', a.pc, '--pc')
    a.dlc = settings.setting('xbox_dlc_dir', a.dlc, '--dlc')
    a.xbox_tu = a.xbox_tu or os.path.join(settings.setting('xbox_game_dir', None, '--xbox-tu'), 'TitleUpdate.000')
    a.work = os.path.abspath(a.work or os.path.join(settings.setting('out_dir'), 'build_plan'))
    a.index = os.path.abspath(a.index or os.path.join(settings.setting('out_dir'), 'build_plan_index'))
    if not os.path.isfile(a.xbox_tu):
        sys.exit('No title update: %s' % a.xbox_tu)
    a.baseline = baseline_folder(a.baseline)
    if a.first == STEPS[0] and os.path.isdir(a.work) and os.listdir(a.work):
        sys.exit('The work folder is not empty: %s. Name another one with --work, or go on with --from STEP' % a.work)
    os.makedirs(a.work, exist_ok=True)
    (update if a.update else make)(a)
    return 0


if __name__ == '__main__':
    sys.exit(main())
