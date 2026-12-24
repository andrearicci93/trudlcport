"""make_build_plan.py - one command from a finished build to the build plan docs/data/install_plan/ (docs/BUILD_PLAN.md).

Runs these steps one after the other and stops at the first that fails:
  sources   map_sources_kit.py            which file of the player every finished file comes from
  kit1      build_patches_kit.py          a kit with the rules alone
  orders, numbers, fixes                  section_<name>_build.py: the three tables docs/data/section_*.json
  kit2      build_patches_kit.py          the kit again, now with the tables
  plan      install_plan_build.py         the plan; every file is made once from it and checked by md5
The kits stay in the work folder, they are not for players. Written into the repository: the three tables and the plan.
usage: python -I tools/release/make_build_plan.py --baseline BUILD --exe-md5 MD5 [--pc DIR] [--dlc DIR] [--xbox-tu FILE] [--work DIR]
       [--from STEP] [--jobs N] | --selftest
--baseline: folder of the finished build (with mods/), or its name under work/baseline/; --exe-md5: md5 of the finished tru.exe
--pc, --dlc, --xbox-tu, --work: default from trudlc.settings.json (game_dir, xbox_dlc_dir, xbox_game_dir, out_dir)
--from STEP: go on with this step after a stop, with what the steps before left in the work folder
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, '..', '..'))
sys.path[:0] = [os.path.join(REPO, 'tools')]
import settings

STEPS = ('sources', 'kit1', 'orders', 'numbers', 'fixes', 'kit2', 'plan')
INDEXES = ('pcent_', 'pcshd_', 'pc_parts_', 'xbox_tex2_')     # indexes of the archives a kit leaves next to it: the second kit takes them over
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
        run(step, steps[step], a.work)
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
        check('every script is there', all(os.path.isfile(os.path.join(HERE, c[0])) for c in steps.values()))
        check('the tables use the first kit, the plan the second', 'kit1' in ' '.join(steps['fixes']) and 'kit2' in ' '.join(steps['plan']) and 'kit1' not in ' '.join(steps['plan']))
        first, second = os.path.join(folder, 'kit1'), os.path.join(folder, 'kit2')
        os.makedirs(os.path.join(first, 'pcshd_1'))
        for name in ('pcent_1.json', 'pcent_2.json.tmp', 'patch_cache.bin'):
            open(os.path.join(first, name), 'w').close()
        share_indexes(first, second)
        check('only the finished indexes are taken over', sorted(os.listdir(second)) == ['pcent_1.json', 'pcshd_1'])
    print('selftest: %s' % ('FAILED: ' + ', '.join(bad) if bad else 'all ok'))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    for option in ('--baseline', '--exe-md5', '--pc', '--dlc', '--xbox-tu', '--work', '--jobs'):
        ap.add_argument(option)
    ap.add_argument('--from', dest='first', choices=STEPS, default=STEPS[0])
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.baseline or not a.exe_md5:
        ap.error('--baseline and --exe-md5 are needed')
    a.pc = settings.setting('game_dir', a.pc, '--pc')
    a.dlc = settings.setting('xbox_dlc_dir', a.dlc, '--dlc')
    a.xbox_tu = a.xbox_tu or os.path.join(settings.setting('xbox_game_dir', None, '--xbox-tu'), 'TitleUpdate.000')
    a.work = os.path.abspath(a.work or os.path.join(settings.setting('out_dir'), 'build_plan'))
    if not os.path.isfile(a.xbox_tu):
        sys.exit('No title update: %s' % a.xbox_tu)
    a.baseline = baseline_folder(a.baseline)
    if a.first == STEPS[0] and os.path.isdir(a.work) and os.listdir(a.work):
        sys.exit('The work folder is not empty: %s. Name another one with --work, or go on with --from STEP' % a.work)
    os.makedirs(a.work, exist_ok=True)
    make(a)
    return 0


if __name__ == '__main__':
    sys.exit(main())
