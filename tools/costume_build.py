#!/usr/bin/env python3
"""costume_build.py - the whole recipe of the Xbox costume packs (extras/costumes/README.md, section 4) in one command.

  python -I tools/costume_build.py OUT dlc_costume_k.drm [more outfits]      OUT/<name> = the finished files
  python -I tools/costume_build.py OUT dlc_costume_k.drm --keep              the folders of the steps stay in OUT/steps

Per outfit: convert_dlc -> costume_fixes fix -> engine_walk_check --fix -> costume_fixes fix -> wave_swap -> base_twin_fix fix ->
costume_chart_fix fix; then both scans, which must find nothing. work/render/ has to be there (tools/render_tables_build.py, once). Each step
is a process of its own, so its memory is free again before the next one. Exit 1 when a step fails or a scan still finds a word: then there is no
file of this outfit in OUT. The gate against the DLC 1 costumes (tools/costume_pack_gate.py) is not part of it."""
import argparse
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))


class Failed(Exception):
    pass


def tool(name, *args):
    """runs a tool and gives back what it printed; Failed with the end of it when the exit code is not 0"""
    r = subprocess.run([sys.executable, '-I', os.path.join(HERE, name)] + list(args), cwd=os.path.dirname(HERE), stdout=subprocess.PIPE,
                       stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    if r.returncode:
        raise Failed('%s: exit %d\n%s' % (name, r.returncode, r.stdout[-3000:]))
    return r.stdout


def build(name, out, steps):
    """all steps of one outfit; the seconds of each"""
    seconds, last = [], time.perf_counter()

    def folder(step):
        path = os.path.join(steps, step)
        os.makedirs(path, exist_ok=True)
        return path

    def done(step, where):
        """the step is over; its file (a tool that changes nothing may write none: then the file of the step before counts)"""
        nonlocal last, current
        now = time.perf_counter()
        seconds.append((step, now - last))
        last = now
        for path in (os.path.join(where, name), os.path.join(where, 'dir', name)):
            if os.path.isfile(path):
                current = path
        if current is None:
            raise Failed('%s wrote no %s' % (step, name))

    current = None
    tool('convert_dlc.py', folder('1'), name)
    done('convert', folder('1'))
    tool('costume_fixes.py', 'fix', current, os.path.join(folder('2'), name))
    done('fixes', folder('2'))
    tool('engine_walk_check.py', '--dir', folder('2'), '--fix', folder('3'))
    done('engine walk', folder('3'))
    tool('costume_fixes.py', 'fix', current, os.path.join(folder('4'), name), '--name', name)
    done('fixes again', folder('4'))
    tool('wave_swap.py', folder('4'), folder('5'), name)
    done('audio', folder('5'))
    tool('base_twin_fix.py', 'fix', os.path.dirname(current), folder('6'), '--names', name)
    done('data tables', folder('6'))
    tool('costume_chart_fix.py', 'fix', os.path.dirname(current), folder('7'), '--names', name)
    done('state chart', folder('7'))
    for scan in ('base_twin_fix.py', 'costume_chart_fix.py'):
        tool(scan, 'scan', os.path.dirname(current), '--names', name)
    shutil.copyfile(current, os.path.join(out, name + '.part'))
    os.replace(os.path.join(out, name + '.part'), os.path.join(out, name))
    seconds.append(('both scans', time.perf_counter() - last))
    return seconds


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('out')
    ap.add_argument('names', nargs='+')
    ap.add_argument('--keep', action='store_true')
    a = ap.parse_args()
    out, failed = os.path.abspath(a.out), 0
    os.makedirs(out, exist_ok=True)
    for name in a.names:
        steps = os.path.join(out, 'steps', name[:-4])
        if os.path.exists(steps):
            raise SystemExit('%s is there from an earlier run: move it away first' % steps)
        try:
            seconds = build(name, out, steps)
            print('%s: %.0f s (%s)' % (name, sum(s for _, s in seconds), ', '.join('%s %.0f' % row for row in seconds)), flush=True)
        except Failed as exc:
            failed += 1
            print('%s FAILED: %s' % (name, exc), flush=True)
        if not a.keep:
            shutil.rmtree(steps, ignore_errors=True)
    if not a.keep and os.path.isdir(os.path.join(out, 'steps')) and not os.listdir(os.path.join(out, 'steps')):
        os.rmdir(os.path.join(out, 'steps'))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
