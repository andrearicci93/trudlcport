"""One log file per run of the installer tools: everything a tool prints also goes to
<logs>/<tool>_<YYYYmmdd_HHMMSS>.log, with the command line at the top and the exit code at the end.

The logs folder: $TRU_INSTALLER_LOGS, else $TRU_INSTALLER_HOME/logs, else the launcher's work folder
(%LOCALAPPDATA%\\trudlcport\\logs on Windows, ${XDG_DATA_HOME:-~/.local/share}/trudlcport/logs elsewhere).
TRU_RUN_LOG=off writes no log, nor does a --selftest run. A tool started by a logged run (the wizard and the
window start install_dlc.py and show its output) writes no log of its own: the parent's log already holds it.
Not in the log: output that a tool's own child processes write straight to the console (ffmpeg, workers).

  run_log.logged_main('install_dlc', main)     in a tool's  if __name__ == '__main__':  block
  run_log.note(line)                           a line the tool shows elsewhere (the window) into its log
"""
from __future__ import annotations

import os
import sys
import time
import traceback
from pathlib import Path
from typing import Callable, TextIO

ENV_DIR = 'TRU_INSTALLER_LOGS'
ENV_ACTIVE = 'TRU_RUN_LOG'
_OPEN: list[TextIO] = []


def log_dir(env: dict | None = None, os_name: str = os.name) -> Path:
    """the folder of the log files (see the module docstring)"""
    env = os.environ if env is None else env
    if env.get(ENV_DIR):
        return Path(env[ENV_DIR])
    if env.get('TRU_INSTALLER_HOME'):
        return Path(env['TRU_INSTALLER_HOME']) / 'logs'
    if os_name == 'nt':
        return Path(env.get('LOCALAPPDATA') or Path.home()) / 'trudlcport' / 'logs'
    return Path(env.get('XDG_DATA_HOME') or Path.home() / '.local' / 'share') / 'trudlcport' / 'logs'


def new_log_path(tool: str, folder: Path) -> Path:
    """<folder>/<tool>_<time>.log, with _2, _3 ... when two runs start in the same second"""
    stamp = time.strftime('%Y%m%d_%H%M%S')
    path = folder / ('%s_%s.log' % (tool, stamp))
    number = 2
    while path.exists():
        path = folder / ('%s_%s_%d.log' % (tool, stamp, number))
        number += 1
    return path


class Tee:
    """a text stream that writes to the console stream (None under pythonw) and to the log"""

    def __init__(self, stream: TextIO | None, log: TextIO) -> None:
        """stream: the console stream it stands in for; log: the open log file"""
        self.stream = stream
        self.log = log

    def write(self, text: str) -> int:
        """text into the log (flushed at once: a crash keeps it) and onto the console"""
        self.log.write(text)
        self.log.flush()
        if self.stream is not None:
            self.stream.write(text)
        return len(text)

    def flush(self) -> None:
        """flush both"""
        self.log.flush()
        if self.stream is not None:
            self.stream.flush()

    def __getattr__(self, name: str) -> object:
        """everything else (encoding, isatty, fileno ...) from the console stream"""
        return getattr(self.stream, name)


def note(line: str) -> None:
    """append one line to this process's log (no-op without one)"""
    if not _OPEN:
        return
    _OPEN[0].write(line.rstrip('\n') + '\n')
    _OPEN[0].flush()


def logged_main(tool: str, main: Callable[[], int | None]) -> int | None:
    """run main() with stdout / stderr copied into a new log file; returns main's exit code"""
    if os.environ.get(ENV_ACTIVE) or '--selftest' in sys.argv[1:]:   # 'off', a child of a logged run, a self test
        return main()
    path = _new_log(tool)
    if path is None:
        return main()
    os.environ[ENV_ACTIVE] = str(path)                # inherited by the tools this run starts
    with open(path, 'a', encoding='utf-8', errors='replace') as log:
        log.write('%s %s\n' % (time.strftime('%Y-%m-%d %H:%M:%S'), tool))
        log.write('command: %s\n' % ' '.join(sys.argv))
        log.write('python: %s (%s)\n\n' % (sys.version.split()[0], sys.executable))
        log.flush()
        return _run_logged(log, main)


def _new_log(tool: str) -> Path | None:
    """the new (empty) log file, or None with a message when the folder cannot be written"""
    try:
        folder = log_dir()
        folder.mkdir(parents=True, exist_ok=True)
        path = new_log_path(tool, folder)
        path.touch(exist_ok=False)
    except OSError as exc:
        print('(no log file for this run: %s)' % exc, file=sys.stderr)
        return None
    return path


def _run_logged(log: TextIO, main: Callable[[], int | None]) -> int | None:
    """main() with both streams teed; the exit code and an exit message or traceback end the log"""
    out, err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = Tee(out, log), Tee(err, log)
    _OPEN.append(log)
    code: object = 'exception'
    try:
        code = main()
        return code
    except SystemExit as exc:
        code = exc.code
        if isinstance(exc.code, str):                 # sys.exit('message'): Python prints it after this block
            log.write(exc.code + '\n')
        raise
    except BaseException:
        log.write(traceback.format_exc())
        raise
    finally:
        sys.stdout, sys.stderr = out, err
        _OPEN.remove(log)
        log.write('\nexit: %s\n' % ('0' if code is None else code if isinstance(code, int) else 1))
        print('Log: %s' % log.name, file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    """--selftest: a logged run into a temporary folder, its file read back"""
    argv = sys.argv[1:] if argv is None else argv
    if argv != ['--selftest']:
        print(__doc__)
        return 0
    return selftest()


def selftest() -> int:
    """checks: folder choice, file name, tee, exit message, child run without own log"""
    import tempfile
    fails: list[str] = []
    env_nt = {'LOCALAPPDATA': 'A'}
    if log_dir(env_nt, 'nt') != Path('A') / 'trudlcport' / 'logs':
        fails.append('Windows folder: %s' % log_dir(env_nt, 'nt'))
    if log_dir({'TRU_INSTALLER_HOME': 'H', 'LOCALAPPDATA': 'A'}, 'nt') != Path('H') / 'logs':
        fails.append('TRU_INSTALLER_HOME folder')
    if log_dir({'XDG_DATA_HOME': 'X'}, 'posix') != Path('X') / 'trudlcport' / 'logs':
        fails.append('XDG folder')
    saved = {k: os.environ.get(k) for k in (ENV_DIR, ENV_ACTIVE)}
    saved_argv = sys.argv
    with tempfile.TemporaryDirectory() as tmp:
        os.environ[ENV_DIR] = tmp
        os.environ.pop(ENV_ACTIVE, None)
        try:
            sys.argv = [saved_argv[0], '--with-tool-run']      # without --selftest: the test run writes its log
            _selftest_run(tmp, fails)
            sys.argv = [saved_argv[0], '--selftest']
            os.environ.pop(ENV_ACTIVE, None)                    # set by the run above
            if logged_main('skipped', lambda: 0) != 0 or list(Path(tmp).glob('skipped_*')):
                fails.append('a --selftest run wrote a log')
        finally:
            sys.argv = saved_argv
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
    print('run_log selftest: %d failed -> %s' % (len(fails), 'FAIL' if fails else 'pass'))
    for fail in fails:
        print('  FAIL', fail)
    return 1 if fails else 0


def _selftest_run(tmp: str, fails: list[str]) -> None:
    """one logged run that prints, notes and exits with a message; a nested run must not open a second log"""
    def tool() -> int:
        """prints, notes, starts a nested logged run, exits with a message"""
        print('printed line')
        note('noted line')
        logged_main('child', lambda: print('child line') or 0)
        sys.exit('exit message')
    try:
        logged_main('selftest', tool)
        fails.append('SystemExit not passed on')
    except SystemExit as exc:
        if exc.code != 'exit message':
            fails.append('exit code changed: %r' % exc.code)
    logs = sorted(Path(tmp).glob('*.log'))
    if [p.name.split('_')[0] for p in logs] != ['selftest']:
        fails.append('log files: %s' % [p.name for p in logs])
        return
    text = logs[0].read_text(encoding='utf-8')
    for want in ('command: ', 'printed line', 'noted line', 'child line', 'exit message', 'exit: 1'):
        if want not in text:
            fails.append('%r not in the log' % want)


if __name__ == '__main__':
    sys.exit(main())
