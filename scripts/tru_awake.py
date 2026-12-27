#!/usr/bin/env python3
"""Keep the device awake while the installer builds or copies, and say when it could fall asleep. Standard library only.

Why: the Steam client puts a Steam Machine / Steam Deck to sleep after 1 h without input on mains power (seen twice on
20.12.2026); a build or copy without a lock stops there. Windows sleeps after the power plan's standby time on AC.

  SteamOS / Linux  the run holds a systemd inhibitor lock (idle:sleep) for as long as it lasts:
                   systemd-run --user --pipe --wait --collect --quiet systemd-inhibit --what=idle:sleep --who=trudlc
                   --why=<text> cat  (in the user manager: works from an ssh session too), else plain systemd-inhibit;
                   neither there -> a warning with the cause. The lock ends when this process ends (the pipe closes).
  Windows          SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED) while it runs, ES_CONTINUOUS again at the
                   end; the power plan is only read (powercfg /query), never changed. A standby time on AC shorter than
                   the estimated run gives a warning.

  with tru_awake.KeepAwake('building the DLC', estimate_s=400) as awake:
      for line in awake.lines: print(line)
  python -I scripts/tru_awake.py status [--estimate-s N]      what this device would do (nothing is held)
  python -I scripts/tru_awake.py --selftest
TRU_KEEP_AWAKE=off turns it off (tests).
"""
from __future__ import annotations

import argparse
import ctypes
import os
import re
import shutil
import subprocess
import sys
import time
from typing import Callable

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
WHO = 'trudlc'
SLEEP_CAUSE = 'Steam puts the device to sleep after 1 h without input on mains power'
INHIBIT_START_S = 1.0        # a lock that is refused (polkit, no user manager) ends within this time


def inhibit_argv(why: str, command: list[str], user_manager: bool = True) -> list[str]:
    """command run under an idle:sleep inhibitor lock (systemd-run --user wraps it into the user manager)"""
    inhibit = ['systemd-inhibit', '--what=idle:sleep', '--who=' + WHO, '--why=' + why] + list(command)
    if not user_manager:
        return inhibit
    return ['systemd-run', '--user', '--pipe', '--wait', '--collect', '--quiet'] + inhibit


def inhibit_shell(why: str, command: str) -> str:
    """a POSIX shell line for a remote device: command under the lock when systemd-run / systemd-inhibit exist, else
    as it is with a warning line on stderr (TRUDLC_WARN ...); why must not contain a single quote"""
    if "'" in why:
        raise ValueError('why must not contain a single quote')
    locked = ' '.join(inhibit_argv("'%s'" % why, [command]))
    return ('if command -v systemd-run >/dev/null 2>&1 && command -v systemd-inhibit >/dev/null 2>&1; then %s; else '
            'echo "TRUDLC_WARN no systemd-inhibit: %s" >&2; %s; fi' % (locked, SLEEP_CAUSE, command))


def standby_ac_minutes(run: Callable[..., subprocess.CompletedProcess] = subprocess.run) -> float | None:
    """Windows: the standby time on AC of the active power plan in minutes (0 = never), None when unreadable. powercfg
    prints localized text; the last two hex values of the STANDBYIDLE query are the AC and DC seconds"""
    try:
        out = run(['powercfg', '/query', 'SCHEME_CURRENT', 'SUB_SLEEP', 'STANDBYIDLE'], capture_output=True,
                  timeout=20)         # bytes: the text is in the console code page, only the hex values matter
    except (OSError, subprocess.SubprocessError):
        return None
    text = out.stdout.decode('latin-1') if isinstance(out.stdout, bytes) else out.stdout or ''
    values = re.findall(r'0x[0-9a-fA-F]{8}', text)
    if out.returncode != 0 or len(values) < 2:
        return None
    return round(int(values[-2], 16) / 60.0, 1)


def standby_warning(standby_min: float | None, estimate_s: float | None) -> str | None:
    """a warning when the AC standby time is shorter than the estimated run (None = fine or unknown)"""
    if not standby_min or estimate_s is None or standby_min * 60 >= estimate_s:
        return None
    return ('the power plan sends this PC to standby after %g min on AC, the run takes ~%.0f min: kept awake while it '
            'runs (SetThreadExecutionState), the power plan is not changed' % (standby_min, estimate_s / 60.0))


class KeepAwake:
    """context manager: the device stays awake while the block runs; lines = what was done or why not"""

    def __init__(self, why: str, estimate_s: float | None = None, os_name: str = os.name,
                 which: Callable[[str], str | None] = shutil.which, popen: Callable[..., object] = subprocess.Popen,
                 kernel: object = None, standby: Callable[[], float | None] = standby_ac_minutes,
                 wait_s: float = INHIBIT_START_S) -> None:
        """why: shown by systemd-inhibit --list; estimate_s: for the Windows standby warning"""
        self.why, self.estimate_s, self.os_name = why.replace("'", ''), estimate_s, os_name
        self.which, self.popen, self.kernel, self.standby, self.wait_s = which, popen, kernel, standby, wait_s
        self.lines: list[str] = []
        self.held = False
        self.process = None

    def __enter__(self) -> 'KeepAwake':
        """take the lock"""
        if os.environ.get('TRU_KEEP_AWAKE', '').lower() == 'off':
            self.lines.append('keep awake: off (TRU_KEEP_AWAKE=off)')
        elif self.os_name == 'nt':
            self._enter_windows()
        else:
            self._enter_linux()
        return self

    def __exit__(self, *exc: object) -> None:
        """give the lock back"""
        if self.os_name == 'nt' and self.held:
            self._kernel().SetThreadExecutionState(ES_CONTINUOUS)
        if self.process is not None:
            self._release(self.process)
        self.held = False

    def _kernel(self) -> object:
        """kernel32 (or the test's fake)"""
        return self.kernel or ctypes.windll.kernel32

    def _enter_windows(self) -> None:
        """SetThreadExecutionState and the standby warning"""
        try:
            self.held = bool(self._kernel().SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED))
        except (OSError, AttributeError) as exc:
            self.lines.append('keep awake: SetThreadExecutionState failed (%s)' % exc)
        if self.held:
            self.lines.append('keep awake: on while this runs (SetThreadExecutionState, the power plan is not changed)')
        warning = standby_warning(self.standby(), self.estimate_s)
        if warning:
            self.lines.append('WARNING: ' + warning)

    def _enter_linux(self) -> None:
        """an inhibitor lock held by a child 'cat' that ends when our end of its pipe closes"""
        if not self.which('systemd-inhibit'):
            self.lines.append('WARNING: keep awake not possible (no systemd-inhibit): %s - touch the device now and '
                              'then or set its sleep to never while this runs' % SLEEP_CAUSE)
            return
        tries = [True, False] if self.which('systemd-run') else [False]
        for user_manager in tries:
            process = self._start(inhibit_argv(self.why, ['cat'], user_manager))
            if process is not None:
                self.process, self.held = process, True
                self.lines.append('keep awake: systemd-inhibit idle:sleep (%s) while this runs' % (
                    'user manager' if user_manager else 'this session'))
                return
        self.lines.append('WARNING: keep awake refused (systemd-inhibit): %s' % SLEEP_CAUSE)

    def _start(self, argv: list[str]) -> object | None:
        """the lock process, or None when it ended at once (refused)"""
        try:
            process = self.popen(argv, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            return None
        time.sleep(self.wait_s)
        if process.poll() is None:
            return process
        return None

    @staticmethod
    def _release(process: object) -> None:
        """close the pipe: cat ends, the lock with it (no process is ended by force)"""
        try:
            process.stdin.close()
            process.wait(timeout=30)
        except (OSError, subprocess.TimeoutExpired):
            pass


def status_lines(estimate_s: float | None = None) -> list[str]:
    """what KeepAwake would do here, without holding anything"""
    if os.name == 'nt':
        minutes = standby_ac_minutes()
        lines = ['standby on AC: %s' % ('unknown' if minutes is None else 'never' if minutes == 0 else '%g min' % minutes)]
        warning = standby_warning(minutes, estimate_s)
        return lines + (['WARNING: ' + warning] if warning else [])
    return ['systemd-inhibit: %s, systemd-run: %s' % (shutil.which('systemd-inhibit') or 'missing',
                                                      shutil.which('systemd-run') or 'missing')]


# ------------------------------------------------------------------ self test
class _FakeKernel:
    """records SetThreadExecutionState calls"""

    def __init__(self) -> None:
        """no calls yet"""
        self.calls: list[int] = []

    def SetThreadExecutionState(self, flags: int) -> int:   # noqa: N802 (the Windows name)
        """record and succeed"""
        self.calls.append(flags)
        return ES_CONTINUOUS


class _FakeProcess:
    """a lock process that runs (or ended at once)"""

    def __init__(self, argv: list[str], alive: bool) -> None:
        """argv kept for the checks"""
        self.argv, self.alive, self.closed = argv, alive, False
        self.stdin = self

    def poll(self) -> int | None:
        """None while it runs"""
        return None if self.alive else 1

    def close(self) -> None:
        """the pipe closes: cat ends"""
        self.closed, self.alive = True, False

    def wait(self, timeout: float | None = None) -> int:
        """ended"""
        return 0


def selftest() -> int:
    """fake kernel32, fake powercfg, fake systemd: no lock is really taken"""
    fails: list[str] = []
    count = 0

    def ok(condition: bool, what: str) -> None:
        nonlocal count
        count += 1
        if not condition:
            fails.append(what)
            print('  FAIL', what)

    saved = os.environ.pop('TRU_KEEP_AWAKE', None)
    try:
        kernel = _FakeKernel()
        with KeepAwake('t', estimate_s=3600, os_name='nt', kernel=kernel, standby=lambda: 30.0) as awake:
            ok(kernel.calls == [ES_CONTINUOUS | ES_SYSTEM_REQUIRED], 'Windows: continuous + system required')
            ok(any('WARNING' in line and '30 min' in line for line in awake.lines), 'standby 30 min < 60 min: warning')
        ok(kernel.calls[-1] == ES_CONTINUOUS, 'Windows: reset at the end')
        with KeepAwake('t', estimate_s=600, os_name='nt', kernel=_FakeKernel(), standby=lambda: 0.0) as awake:
            ok(not any('WARNING' in line for line in awake.lines), 'standby never: no warning')
        started: list[_FakeProcess] = []

        def popen(argv: list[str], **kw: object) -> _FakeProcess:
            started.append(_FakeProcess(argv, alive=argv[0] != 'systemd-run'))   # the user manager refuses here
            return started[-1]

        with KeepAwake("it's a build", os_name='posix', which=lambda n: '/usr/bin/' + n, popen=popen,
                       wait_s=0) as awake:
            ok(len(started) == 2 and started[0].argv[0] == 'systemd-run' and started[1].argv[0] == 'systemd-inhibit',
               'Linux: user manager first, then plain systemd-inhibit')
            ok('--what=idle:sleep' in started[1].argv and started[1].argv[-1] == 'cat' and awake.held,
               'idle:sleep lock held by cat')
            ok("--why=its a build" in started[1].argv, 'no quote in the reason')
        ok(started[1].closed, 'lock given back by closing the pipe')
        with KeepAwake('t', os_name='posix', which=lambda n: None, popen=popen, wait_s=0) as awake:
            ok(not awake.held and any('1 h without input' in line for line in awake.lines), 'no systemd: warning + cause')
        os.environ['TRU_KEEP_AWAKE'] = 'off'
        with KeepAwake('t', os_name='nt', kernel=_FakeKernel()) as awake:
            ok(not awake.held and 'off' in awake.lines[0], 'TRU_KEEP_AWAKE=off')
    finally:
        os.environ.pop('TRU_KEEP_AWAKE', None)
        if saved is not None:
            os.environ['TRU_KEEP_AWAKE'] = saved
    text = ('Power Setting GUID: 29f6c1db (Sleep after)\n    Possible Settings units: Seconds\n'
            '    Current AC Power Setting Index: 0x00000708\n    Current DC Power Setting Index: 0x00000384\n')
    ok(standby_ac_minutes(lambda *a, **k: subprocess.CompletedProcess(a, 0, text, '')) == 30.0, 'powercfg AC 0x708 = 30 min')
    ok(standby_ac_minutes(lambda *a, **k: subprocess.CompletedProcess(a, 1, '', 'x')) is None, 'powercfg error: unknown')
    ok(standby_warning(None, 100) is None and standby_warning(10, None) is None, 'unknown: no warning')
    line = inhibit_shell('copy the build', 'python3 recv.py')
    ok(line.startswith('if command -v systemd-run') and "--why='copy the build' python3 recv.py" in line and
       'TRUDLC_WARN' in line, 'remote shell line with the fallback')
    try:
        inhibit_shell("it's", 'x')
        ok(False, 'quote in a remote reason refused')
    except ValueError:
        ok(True, 'quote in a remote reason refused')
    print('tru_awake selftest: %d checks, %d failed -> %s' % (count, len(fails), 'FAIL' if fails else 'pass'))
    return 1 if fails else 0


def main(argv: list[str] | None = None) -> int:
    """command line"""
    ap = argparse.ArgumentParser(prog='tru_awake.py', description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('command', nargs='?', choices=['status'])
    ap.add_argument('--estimate-s', type=float)
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.command != 'status':
        ap.print_help()
        return 2
    print('\n'.join(status_lines(args.estimate_s)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
