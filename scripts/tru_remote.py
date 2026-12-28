#!/usr/bin/env python3
"""The installer's remote functions for the player's own devices over ssh: QuickCheck (copy speed, md5, encoder speed
of the device) and the copy of a finished build PC -> device with md5 check and resume. Standard library only; the
device needs ssh, a POSIX shell and Python 3.8+ (SteamOS has all three). Only runs when the player allows ssh to the
device - without it there are no remote functions, the installer shows the manual way instead (manual_lines).

Measured 20.12.2026 (100 Mbit/s): Windows tar.exe (bsdtar) | ssh.exe 11.0 MB/s; Git Bash tar with 10 KB blocks only
4.4 MB/s; encryption and compression gain nothing (the build is 94-95 % packed already). So the sender is the system
tar.exe + ssh.exe on Windows (tar -b 2048 elsewhere); Python's tarfile only when no tar is found.

  copy        manifest (md5) of the source folder; md5 of what is already on the device; sends only missing or
              different files as one tar stream into scripts/tru_recv.py --extract (each file lands in a partial
              folder first and is renamed when complete), under a systemd inhibitor lock when the device has one
              (Steam sleeps after 1 h without input on mains power); md5 of every file on the device again; a broken
              stream (exit code, missing / different md5) -> only those files again, up to --rounds; still missing ->
              exit 1 with the list, and the same command later sends only those.
  quickcheck  ssh round trip, the device (links incl. WLAN rate, free space, Python, numpy, inhibitor lock), a test
              package made here (no download, ~40 MB: 200 x 50 KB + 2 x 15 MB) streamed without writing (network), then
              copied with md5, and the encoder speed of the device (tru_platform.py hardware --measure there, needs
              numpy: the installer's venv on the device or --remote-python); both ends of the network connection
              (tru_net.py: adapter, LAN / WLAN, speed) with a line where the copy is held up; how fast the
              drives of the work folder and of the game write and read. JSON for tru_platform.py place.

  python -I scripts/tru_remote.py copy --host USER@HOST --src FOLDER --dest REMOTE_FOLDER [--key KEY] [--rounds 3]
  python -I scripts/tru_remote.py quickcheck --host USER@HOST [--key KEY] [--remote-dir ~/trudlc_quickcheck]
                                  [--remote-python P] [--out QC.json] [--skip-measure]
  python -I scripts/tru_remote.py state --host USER@HOST [--game G] [--out STATE.json]
              the device as the installer sees it: its setup check (game, prefixes, tru.exe, record, running game)
              and the md5 of tru.exe / binkw32.dll / ModLoader.asi there (= tru_setup.py build-copy --target-state)
  python -I scripts/tru_remote.py finish --host USER@HOST --src REMOTE_EXPORT --game G
              after "copy" of a build export: the game must not run, build import (plan, then --apply: replaced
              files kept as *.before_trudlcport_build_<time>, md5 checked), the setup check there
  python -I scripts/tru_remote.py install --host USER@HOST --game G --dlc D [--kit KIT] [--dest D] [-- options]
              the device builds itself: the installer folders sent (a kit only when named), install.sh run there, the check
  python -I scripts/tru_remote.py pc-copy --host USER@HOST --pc-game G --dlc D --work W [--kit KIT] [--game DEVICE_G]
                                  [--dest FOLDER_THERE] [--keep-build] [-- options]
              this PC builds for the device in one go: state, build-copy with that state, export, copy, finish; when
              all of it worked, W/build and W/export_<time> of this run are removed again (--keep-build: they stay)
  Every remote step prints its output live (device: ...) and a line after 30 s without output.
  python -I scripts/tru_remote.py manual [--game G]        what to do by hand without ssh (paths)
  python -I scripts/tru_remote.py --selftest
Common: --ssh (ssh program, default Windows System32\\OpenSSH\\ssh.exe or ssh), --port, --stall-s (no byte for this
long = stop and report, default 60).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tru_awake  # noqa: E402
import tru_login  # noqa: E402
import tru_net  # noqa: E402
import tru_recv  # noqa: E402

SYSTEM32 = Path(os.environ.get('SystemRoot', 'C:\\Windows')) / 'System32'
RECEIVER = HERE / 'tru_recv.py'
HELPER = '.trudlc_recv'
CHUNK = 1 << 20
STALL_S = 60
PROGRESS_S = 2
REPARSE_POINT = 0x400             # FILE_ATTRIBUTE_REPARSE_POINT: symbolic links and junctions on Windows
QC_SMALL = (200, 50 * 1000)       # files, bytes each (QuickCheck 20.12.2026: the same split)
QC_LARGE = (2, 15 * 1000 * 1000)
# what the device needs for the QuickCheck (the receiver, the platform step, the encoder and what it imports)
QC_BUNDLE = ('scripts/tru_recv.py', 'scripts/tru_platform.py', 'scripts/tru_find.py', 'scripts/tru_setup.py', 'scripts/tru_tools.py',
             'scripts/tru_packages.py', 'scripts/tru_archives.py', 'scripts/tru_stfs.py', 'scripts/tru_native.py', 'docs/data/native_library.json',
             'scripts/tru_awake.py', 'scripts/lang/tru_setup.en.json', 'scripts/lang/tru_setup.de.json',
             'scripts/lang/tru_setup.it.json', 'scripts/lang/tru_setup.fr.json', 'scripts/lang/tru_setup.es.json',
             'tools/mul_audio_nch.py', 'tools/mul_audio.py', 'tools/mul_convert.py',
             'tools/wave_convert.py', 'tools/audio_parse.py', 'tools/run_cache.py', 'tools/trufast.py',
             'tools/native/trufast.so')
# the installer's venv on a Linux device (install.sh), else python3
VENV_PYTHON = 'P=python3; for c in "$HOME"/.local/share/trudlcport/venv-*/bin/python; do [ -x "$c" ] && P="$c"; done; '


@dataclass
class Target:
    """an ssh destination; ssh = the ssh program (a list, so tests can put a fake in front)"""
    host: str
    key: str | None = None
    port: int | None = None
    python: str | None = None          # Python on the device for the receiver (stdlib), default python3
    ssh: list[str] = field(default_factory=list)
    password: str | None = field(default=None, repr=False)     # for this session only (tru_login.py), None = key or agent

    def argv(self, remote: str) -> list[str]:
        """the ssh command line for one remote shell line"""
        cmd = list(self.ssh or [default_ssh()]) + tru_login.options(self.password) + ['-o', 'ConnectTimeout=10']
        if self.key and self.password is None:
            cmd += ['-i', self.key]
        if self.port:
            cmd += ['-p', str(self.port)]
        return cmd + [self.host, remote]

    def env(self) -> dict[str, str] | None:
        """the environment of its ssh (None = unchanged)"""
        return tru_login.environment(self.password)

    def py(self) -> str:
        """the receiver's Python as a shell word"""
        return rq(self.python) if self.python else 'python3'


def default_ssh() -> str:
    """Windows: the system OpenSSH (measured fast path), else ssh from PATH"""
    if os.name == 'nt' and (SYSTEM32 / 'OpenSSH' / 'ssh.exe').is_file():
        return str(SYSTEM32 / 'OpenSSH' / 'ssh.exe')
    return shutil.which('ssh') or 'ssh'


def default_tar() -> str | None:
    """Windows: System32\\tar.exe (bsdtar, 11 MB/s measured); elsewhere tar; None = Python's tarfile"""
    if os.name == 'nt':
        path = SYSTEM32 / 'tar.exe'
        return str(path) if path.is_file() else None
    return shutil.which('tar')


def rq(path: str) -> str:
    """a remote path as a POSIX shell word; a leading ~/ stays the remote home"""
    if path == '~':
        return '"$HOME"'
    if path.startswith('~/'):
        return '"$HOME"/' + shlex.quote(path[2:])
    return shlex.quote(path)


def md5_file(path: Path) -> str:
    """md5 of one file"""
    digest = hashlib.md5()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(CHUNK), b''):
            digest.update(block)
    return digest.hexdigest()


def manifest(src: Path, only: Iterable[str] | None = None) -> dict[str, str]:
    """{relative path with '/': md5} of every file below src (only = these relative paths)"""
    out = {}
    paths = sorted(p for p in Path(src).rglob('*') if p.is_file()) if only is None else [Path(src) / r for r in only]
    for path in paths:
        out[path.relative_to(src).as_posix()] = md5_file(path)
    return out


def last_json(text: str) -> dict | None:
    """the last line of text that is a JSON object"""
    for line in reversed(text.strip().splitlines()):
        if line.startswith('{'):
            try:
                return json.loads(line)
            except ValueError:
                return None
    return None


def first_json(text: str) -> dict | None:
    """a JSON object that starts at the first '{' (multi-line output of tru_platform.py hardware)"""
    start = text.find('{')
    if start < 0:
        return None
    try:
        return json.loads(text[start:])
    except ValueError:
        return None


def run_remote(target: Target, remote: str, timeout: int = 120, data: bytes | None = None) -> dict:
    """one remote shell line: rc, out, err, seconds (rc 98 = no end within timeout, the ssh process is stopped)"""
    start = time.perf_counter()
    try:
        # without data stdin is empty, never inherited: Windows ssh.exe with a console as stdin (the window started
        # from install.bat) waits on it after the remote command ended (measured 2026-12-21: 'true' ran into the limit)
        feed = dict(input=data) if data is not None else dict(stdin=subprocess.DEVNULL)
        out = subprocess.run(target.argv(remote), capture_output=True, timeout=timeout, env=target.env(), **feed)
    except subprocess.TimeoutExpired:
        return dict(rc=98, out='', err='no end after %d s' % timeout, seconds=float(timeout))
    except OSError as exc:
        return dict(rc=99, out='', err=str(exc), seconds=0.0)
    return dict(rc=out.returncode, out=out.stdout.decode('utf-8', 'replace'),
                err=out.stderr.decode('utf-8', 'replace'), seconds=round(time.perf_counter() - start, 2))


def upload_receiver(target: Target, folder: str) -> dict:
    """scripts/tru_recv.py into folder on the device (cat from stdin: no tar needed there)"""
    remote = 'mkdir -p %s && cat > %s/tru_recv.py' % (rq(folder), rq(folder))
    return run_remote(target, remote, 60, RECEIVER.read_bytes())


# ------------------------------------------------------------------ the stream with progress and watchdog
class Stream:
    """tar of some files of src -> relay (counts bytes) -> ssh into a remote line; stops when no byte moves for stall_s"""

    def __init__(self, target: Target, src: Path, rels: list[str], remote: str, tar: str | None = None,
                 stall_s: float = STALL_S, log: Callable[[str], None] = print, total: int | None = None) -> None:
        """total: bytes expected (for the progress line)"""
        self.target, self.src, self.rels, self.remote, self.tar = target, Path(src), rels, remote, tar
        self.stall_s, self.log, self.total = stall_s, log, total
        self.sent = 0
        self.error: str | None = None
        self.out: list[bytes] = []
        self.err: list[bytes] = []

    def run(self) -> dict:
        """send everything; dict(rc, seconds, bytes, out, err, stalled)"""
        start = time.perf_counter()
        with tempfile.TemporaryDirectory(prefix='trudlc_list_') as folder:
            listing = Path(folder) / 'files.txt'
            listing.write_text('\n'.join(self.rels) + '\n', encoding='utf-8')
            ssh = subprocess.Popen(self.target.argv(self.remote), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, env=self.target.env())
            readers = [self._reader(ssh.stdout, self.out), self._reader(ssh.stderr, self.err)]
            tar = self._start_tar(listing)
            relay = threading.Thread(target=self._relay, args=(tar, ssh), daemon=True)
            relay.start()
            stalled = self._watch(relay, [ssh] + ([tar] if tar else []))
            relay.join(timeout=30)
            rc = self._wait(ssh, tar)
            for reader in readers:
                reader.join(timeout=30)
        return dict(rc=rc, seconds=round(time.perf_counter() - start, 2), bytes=self.sent, stalled=stalled,
                    out=b''.join(self.out).decode('utf-8', 'replace'), relay_error=self.error,
                    err=b''.join(self.err).decode('utf-8', 'replace'))

    def _start_tar(self, listing: Path) -> subprocess.Popen | None:
        """the system tar writing to a pipe, or None (Python's tarfile in the relay thread)"""
        if not self.tar:
            return None
        cmd = [self.tar, '-c', '-f', '-', '-b', '2048', '-C', str(self.src), '-T', str(listing)]
        return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def _relay(self, tar: subprocess.Popen | None, ssh: subprocess.Popen) -> None:
        """bytes from tar (or tarfile) into ssh, counted; a write error = the connection broke"""
        try:
            if tar is None:
                with tarfile.open(fileobj=_Counter(ssh.stdin, self), mode='w|', format=tarfile.PAX_FORMAT) as out:
                    for rel in self.rels:
                        out.add(str(self.src / rel), arcname=rel, recursive=False)
            else:
                for block in iter(lambda: tar.stdout.read(CHUNK), b''):
                    ssh.stdin.write(block)
                    self.sent += len(block)
        except (OSError, ValueError) as exc:
            self.error = '%s: %s' % (type(exc).__name__, exc)
        finally:
            if tar is not None:
                tar.stdout.close()                    # else tar waits for a reader after a break, and _wait 60 s for tar
            try:
                ssh.stdin.close()
            except OSError:
                pass

    @staticmethod
    def _reader(pipe, into: list) -> threading.Thread:
        """collect a pipe in a thread"""
        thread = threading.Thread(target=lambda: into.append(pipe.read()), daemon=True)
        thread.start()
        return thread

    def _watch(self, relay: threading.Thread, processes: list) -> bool:
        """progress every PROGRESS_S (the speed since the last line, then the average); True (and our own processes stopped) when nothing moved for stall_s"""
        last_bytes, last_move, last_note = -1, time.perf_counter(), time.perf_counter()
        start, noted = last_move, 0
        while relay.is_alive():
            relay.join(timeout=1.0)
            now = time.perf_counter()
            if self.sent != last_bytes:
                last_bytes, last_move = self.sent, now
            if now - last_note >= PROGRESS_S:
                sent = self.sent
                self.log('  sent %.0f MB%s, %.1f MB/s (average %.1f)' % (
                    sent / 1e6, ' of %.0f MB' % (self.total / 1e6) if self.total else '', (sent - noted) / 1e6 / (
                        now - last_note), sent / 1e6 / max(now - start, 1e-6)))
                last_note, noted = now, sent
            if now - last_move > self.stall_s:
                self.log('  no byte moved for %d s: stopping the copy (network or device asleep?)' % self.stall_s)
                for process in processes:
                    if process.poll() is None:
                        process.terminate()           # our own tar / ssh only
                return True
        return False

    @staticmethod
    def _wait(ssh: subprocess.Popen, tar: subprocess.Popen | None) -> int:
        """exit code of the pipe: ssh's, else tar's"""
        try:
            rc = ssh.wait(timeout=600)
        except subprocess.TimeoutExpired:
            ssh.terminate()
            rc = 98
        tar_rc = 0
        if tar is not None:
            try:
                tar_rc = tar.wait(timeout=60)
            except subprocess.TimeoutExpired:
                tar.terminate()
                tar_rc = 98
        return rc or tar_rc


class _Counter:
    """a write-only file that counts bytes into the stream (Python tarfile sender)"""

    def __init__(self, raw, stream: Stream) -> None:
        self.raw, self.stream = raw, stream

    def write(self, data: bytes) -> int:
        self.raw.write(data)
        self.stream.sent += len(data)
        return len(data)

    def flush(self) -> None:
        self.raw.flush()


# ------------------------------------------------------------------ copy with md5 check and resume
def remote_md5(target: Target, dest: str, helper: str) -> dict | None:
    """{path: md5} below dest on the device, None when the call failed"""
    result = run_remote(target, '%s %s/tru_recv.py --md5 %s' % (target.py(), rq(helper), rq(dest)), 1800)
    found = last_json(result['out']) if result['rc'] == 0 else None
    return found.get('files') if found else None


def differing(source: dict, there: dict) -> list[str]:
    """files of source that are missing on the device or have another md5"""
    return [rel for rel, digest in source.items() if there.get(rel) != digest]


def copy_folder(target: Target, src: Path, dest: str, rounds: int = 3, tar: str | None | bool = True,
                stall_s: float = STALL_S, log: Callable[[str], None] = print,
                why: str = 'copying the DLC build', only: Iterable[str] | None = None) -> dict:
    """src -> dest on the device; only missing / different files; md5 of every file after each round (only = these
    relative paths of src instead of every file; the md5 on the device is compared for them only)"""
    tar_prog = default_tar() if tar is True else (tar or None)
    source = manifest(src, only)
    sizes = {rel: (Path(src) / rel).stat().st_size for rel in source}
    helper = dest.rstrip('/') + '/' + HELPER
    report = dict(src=str(src), dest=dest, files=len(source), mb=round(sum(sizes.values()) / 1e6, 1), rounds=[],
                  warnings=[], ok=False, sender='tar' if tar_prog else 'python tarfile')
    log('copy %d files (%.0f MB) -> %s:%s (%s)' % (len(source), report['mb'], target.host, dest, report['sender']))
    up = upload_receiver(target, helper)
    if up['rc'] != 0:
        report['error'] = 'ssh to %s failed (exit %d): %s' % (target.host, up['rc'], up['err'].strip()[-300:])
        log(report['error'])
        return report
    there = remote_md5(target, dest, helper) or {}
    todo = differing(source, there)
    if len(todo) < len(source):
        log('  %d of %d files already on the device with the right md5: not sent again' % (
            len(source) - len(todo), len(source)))
    for number in range(1, max(1, rounds) + 1):
        if not todo:
            break
        remote = tru_awake.inhibit_shell(why, '%s %s/tru_recv.py --extract %s' % (target.py(), rq(helper), rq(dest)))
        stream = Stream(target, Path(src), todo, remote, tar_prog, stall_s, log, sum(sizes[r] for r in todo)).run()
        recv = last_json(stream['out']) or {}
        warnings = [line.split('TRUDLC_WARN', 1)[1].strip() for line in stream['err'].splitlines()
                    if 'TRUDLC_WARN' in line]
        report['warnings'] += [w for w in warnings if w not in report['warnings']]
        there = remote_md5(target, dest, helper) or {}
        missing = differing(source, there)
        report['rounds'].append(dict(round=number, sent=len(todo), rc=stream['rc'], seconds=stream['seconds'],
                                     bytes=stream['bytes'], mb_s=recv.get('mb_s'), stalled=stream['stalled'],
                                     receiver_error=recv.get('error'), relay_error=stream['relay_error'],
                                     still_missing=len(missing)))
        log(round_line(report['rounds'][-1]))
        for warning in warnings:
            log('  WARNING: ' + warning)
        todo = missing
    report['missing'] = todo
    report['verified'] = len(source) - len(todo)
    report['ok'] = not todo
    log('md5 on the device: %d of %d files right%s' % (report['verified'], len(source), '' if report['ok'] else
        '; missing or different: %s%s. Run the same command again: only these are sent.' % (
            ', '.join(todo[:10]), ' ...' if len(todo) > 10 else '')))
    if report['ok']:
        report['cleaned'] = clean_helpers(target, dest, helper, log)
    return report


def clean_helpers(target: Target, dest: str, helper: str, log: Callable[[str], None] = print) -> list[str] | None:
    """after a copy whose md5 all matched: dest/.trudlc_partial and dest/.trudlc_recv go (only these two folders,
    tru_recv.py --cleanup); a broken copy keeps them (the partial files wait for the next run). None = the call failed"""
    result = run_remote(target, '%s %s/tru_recv.py --cleanup %s' % (target.py(), rq(helper), rq(dest)), 120)
    found = last_json(result['out']) if result['rc'] == 0 else None
    if found is None:
        log('  working folders not removed (exit %d): %s/%s, %s/%s' % (result['rc'], dest.rstrip('/'), tru_recv.PARTIAL,
                                                                     dest.rstrip('/'), HELPER))
        return None
    log('  working folders removed on the device: %s' % (', '.join(found['removed']) or 'none were there'))
    return found['removed']


def round_line(row: dict) -> str:
    """one copy round as text"""
    state = 'ok' if not row['rc'] and not row['still_missing'] else 'BROKE OFF (exit %s%s%s)' % (
        row['rc'], ', receiver: %s' % row['receiver_error'] if row['receiver_error'] else '',
        ', no progress' if row['stalled'] else '')
    return '  round %d: %d files, %.0f MB in %.0f s%s - %s; still missing / different: %d' % (
        row['round'], row['sent'], row['bytes'] / 1e6, row['seconds'],
        ' (%.1f MB/s on the device)' % row['mb_s'] if row['mb_s'] else '', state, row['still_missing'])


# ------------------------------------------------------------------ QuickCheck
def make_test_package(folder: Path) -> dict[str, str]:
    """the QuickCheck package: small/ 200 x 50 KB and large/ 2 x 15 MB of incompressible bytes (md5 chain, the same
    on every run); returns its manifest"""
    for part, (count, size) in (('small', QC_SMALL), ('large', QC_LARGE)):
        for number in range(count):
            path = Path(folder) / part / ('%s%03d.bin' % (part[0], number))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(_noise('%s%d' % (part, number), size))
    return manifest(folder)


def _noise(seed: str, size: int) -> bytes:
    """size bytes from a sha256 chain (does not compress: like the build, 94-95 % packed)"""
    out = bytearray()
    block = hashlib.sha256(seed.encode()).digest()
    while len(out) < size:
        block = hashlib.sha256(block).digest()
        out += block
    return bytes(out[:size])


def quickcheck(target: Target, remote_dir: str, tree: Path = HERE.parent, measure: bool = True,
               log: Callable[[str], None] = print, tar: str | None | bool = True,
               python_measure: str | None = None, game: str | None = None) -> dict:
    """the QuickCheck of one device (see the module text); every step's result in the JSON, nothing stops early except
    a failed ssh. free_mb = the work folder (remote_dir); game_free_mb / game_dir / game_credits = the game folder
    there (game, else the first one the device finds: tru_recv.py --places)"""
    result = dict(schema='tru_remote_quickcheck/1', host=target.host, time=time.strftime('%Y-%m-%dT%H:%M:%S'))
    first = run_remote(target, 'true', 30)
    result['ssh'] = dict(rc=first['rc'], seconds=first['seconds'], error=first['err'].strip()[-300:] if first['rc'] else '')
    log('ssh %s: exit %d in %.2f s %s' % (target.host, first['rc'], first['seconds'], result['ssh']['error']))
    if first['rc'] != 0:
        return result
    helper = remote_dir.rstrip('/') + '/' + HELPER
    upload_receiver(target, helper)
    bundle = [rel for rel in QC_BUNDLE if (tree / rel).is_file()]
    sent = _send_bundle(target, tree, bundle, remote_dir, helper, tar)
    result['bundle'] = dict(files=len(bundle), rc=sent['rc'], native_lib='tools/native/trufast.so' in bundle)
    found = run_remote(target, '%s %s/tru_recv.py --info %s' % (target.py(), rq(helper), rq(remote_dir)), 90)
    result['info'] = last_json(found['out']) or dict(error=(found['err'] or found['out']).strip()[-300:])
    log('device: %s, numpy %s, free %s MB' % (result['info'].get('os'), result['info'].get('numpy'),
                                              result['info'].get('free_mb')))
    result['same'] = same_result(tru_recv.same_probe(), result['info'].get('same'))
    log('same result as this computer: %s' % result['same']['text'])
    result.update(game_places(target, remote_dir, game, log))
    with tempfile.TemporaryDirectory(prefix='trudlc_qc_') as folder:
        package = Path(folder)
        pkg = make_test_package(package)
        rels = sorted(pkg)
        result['raw'] = _measure_stream(target, package, rels, helper, tar)
        stamp = time.strftime('%Y%m%d_%H%M%S')
        copy = copy_folder(target, package, '%s/run_%s' % (remote_dir.rstrip('/'), stamp), 1, tar,
                           log=lambda line: None, why='QuickCheck copy')
        result['copy'] = dict(ok=copy['ok'], verified=copy.get('verified'), files=copy['files'], mb=copy['mb'],
                              mb_s=(copy['rounds'][0].get('mb_s') if copy['rounds'] else None),
                              warnings=copy['warnings'])
        gone = run_remote(target, '%s %s/tru_recv.py --remove-package %s' % (
            target.py(), rq(helper), rq('%s/run_%s' % (remote_dir.rstrip('/'), stamp))), 60)
        result['copy']['removed'] = (last_json(gone['out']) or {}).get('removed')
    result['copy_mb_s'] = result['copy']['mb_s'] if result['copy']['ok'] else None
    result['free_mb'] = result['info'].get('free_mb')
    stream_mb_s = (result['raw']['recv'] or {}).get('mb_s')
    log('network %s MB/s (stream only), copy %s MB/s, md5 %s / %s' % (
        stream_mb_s, result['copy']['mb_s'], result['copy']['verified'], result['copy']['files']))
    result['drives'] = _measure_drives(target, remote_dir, helper, result['game_dir'], log)
    result['network'] = tru_net.connection(result['info'], stream_mb_s, result['copy_mb_s'], result['drives'])
    for line in tru_net.connection_lines(result['network']):
        log('network%s' % line.replace('   ', ' ').replace('  ', ' '))
    if measure:
        result['hardware'] = _measure_remote(target, remote_dir, python_measure, log)
    return result


def _measure_stream(target: Target, package: Path, rels: list[str], helper: str, tar: str | None | bool) -> dict:
    """the network alone: the few large and the many small files of the package, each streamed and dropped there; recv =
    both together (mb_s), large_mb_s and small_mb_s"""
    parts, code, sent = {}, 0, 0
    for part in ('large', 'small'):
        raw = Stream(target, package, [rel for rel in rels if rel.startswith(part + '/')],
                     '%s %s/tru_recv.py --discard' % (target.py(), rq(helper)),
                     default_tar() if tar is True else (tar or None), log=lambda line: None).run()
        code, sent = code or raw['rc'], sent + raw['bytes']
        parts[part] = last_json(raw['out']) or {}
    amount, seconds = (sum(part.get(key) or 0 for part in parts.values()) for key in ('bytes', 'seconds'))
    recv = dict(bytes=amount, seconds=round(seconds, 3), mb_s=round(amount / 1e6 / seconds, 2) if seconds > 0 else None)
    return dict(rc=code, bytes=sent, recv=recv, large_mb_s=parts['large'].get('mb_s'), small_mb_s=parts['small'].get('mb_s'))


def _measure_drives(target: Target, remote_dir: str, helper: str, game: str | None, log: Callable[[str], None]) -> list[dict]:
    """how fast the device's drives write and read (tru_recv.py --drives): the work folder's, then the game's - measured
    in the folder the game folder lies in, the game folder itself is not touched. A test folder there is removed again"""
    folders = [remote_dir] + ([game.rstrip('/').rsplit('/', 1)[0] or '/'] if game else [])
    found = run_remote(target, '%s %s/tru_recv.py --drives %s' % (target.py(), rq(helper), ' '.join(map(rq, folders))), 120)
    rows = (last_json(found['out']) or {}).get('drives') or []
    if not rows:
        log('drives: not measured (%s)' % (found['err'] or found['out']).strip()[-300:])
    for line in drive_lines(rows):
        log(line.strip())
    return rows


def drive_lines(rows: list[dict]) -> list[str]:
    """the drives of the device as text"""
    lines = []
    for row, use in zip(rows, ('work folder', 'game')):
        drive = row.get('drive') or {}
        name = {'card': 'SD card', 'usb': 'USB drive', 'internal': 'internal'}.get(drive.get('kind'), 'drive')
        speeds = 'the same drive' if row.get('same_as') else 'not measured (%s)' % row['error'] if row.get('error') else \
            'writes %s, reads %s, small files %s MB/s' % tuple(
                row.get(key) or '?' for key in ('write_mb_s', 'read_mb_s', 'small_mb_s'))
        lines.append('  drive:     %s (%s): %s' % (use, name, speeds))
    return lines


def game_places(target: Target, remote_dir: str, game: str | None, log: Callable[[str], None] = print) -> dict:
    """the game folder on the device (game, else the first one the device's tru_find finds): free space where the
    build lands and whether the end credits are there (tru_recv.py --places of the QuickCheck bundle; reads only)"""
    script = rq(remote_dir.rstrip('/') + '/tree') + '/scripts/tru_recv.py'
    found = run_remote(target, '%s %s --places%s' % (target.py(), script, ' --game %s' % rq(game) if game else ''), 120)
    answer = last_json(found['out']) or dict(places=[], error=(found['err'] or found['out']).strip()[-300:])
    first = next((p for p in answer.get('places') or [] if p.get('exists')), None)
    out = dict(places=answer, game_dir=(first or {}).get('path'), game_free_mb=(first or {}).get('free_mb'),
               game_credits=(first or {}).get('credits'))
    log('device game folder: %s, free %s MB, credits %s%s' % (
        out['game_dir'] or 'not found', out['game_free_mb'], out['game_credits'],
        ' (%s)' % answer['error'] if answer.get('error') else ''))
    return out


def same_result(here: dict, there: dict | None) -> dict:
    """does the device build the same files as this computer? here / there = tru_recv.same_probe() of both sides.
    bytes: same packed DRM bytes (same zlib); audio: same ffmpeg version; text for the QuickCheck. A device without
    ffmpeg / xma1 cannot build the audio at all (the installer asks for ffmpeg like it asks for numpy)."""
    if not there:
        return dict(bytes=None, audio=None, text='not measured (old receiver on the device?)')
    ff_there, ff_here = there.get('ffmpeg') or {}, here.get('ffmpeg') or {}
    if not ff_there.get('found') or not ff_there.get('xma1'):
        return dict(bytes=None, audio=False, text='NO ffmpeg with the xma1 decoder on the device: it cannot build the '
                                                  'audio (install ffmpeg there or let this computer build)')
    same_bytes = (there.get('zlib') or {}).get('packed_md5') == (here.get('zlib') or {}).get('packed_md5')
    same_audio = ff_there.get('version') == ff_here.get('version')
    parts = ['DRM bytes the same' if same_bytes else 'DRM: other packing (zlib %s here, %s there), same content' % (
        (here.get('zlib') or {}).get('version'), (there.get('zlib') or {}).get('version'))]
    parts.append('audio the same' if same_audio else 'audio: other ffmpeg (%s / %s), minimally other samples, not '
                 'audible (measured 20.12.2026: SNR >= 80 dB)' % (ff_here.get('version') or 'none here',
                                                                    ff_there.get('version')))
    return dict(bytes=same_bytes, audio=same_audio, text='; '.join(parts))


def _send_bundle(target: Target, tree: Path, bundle: list[str], remote_dir: str, helper: str,
                 tar: str | None | bool) -> dict:
    """the QuickCheck files of the installer tree into remote_dir/tree"""
    remote = '%s %s/tru_recv.py --extract %s' % (target.py(), rq(helper), rq(remote_dir.rstrip('/') + '/tree'))
    return Stream(target, tree, bundle, remote, default_tar() if tar is True else (tar or None),
                  log=lambda line: None).run()


def _measure_remote(target: Target, remote_dir: str, python: str | None, log: Callable[[str], None]) -> dict:
    """tru_platform.py hardware --measure on the device (under the inhibitor lock), its JSON"""
    tree = rq(remote_dir.rstrip('/') + '/tree')
    head = 'P=%s; ' % rq(python) if python else VENV_PYTHON
    command = '"$P" %s/scripts/tru_platform.py hardware --measure --tools %s/tools' % (tree, tree)
    found = run_remote(target, 'cd %s && %s%s' % (tree, head, tru_awake.inhibit_shell('QuickCheck encoder speed',
                                                                                    command)), 900)
    hw = first_json(found['out']) or dict(error=(found['err'] or found['out']).strip()[-300:])
    bench = hw.get('bench') or {}
    log('device %s (%s): encoder %s, one process %s s, %s processes at once %s s' % (
        hw.get('device'), hw.get('cpu'), bench.get('backend'), bench.get('alone_s'), bench.get('count'),
        bench.get('load_s')))
    hw['measure_log'] = found['err'].strip()[-600:]
    return hw


def link_text(info: dict, measured_mb_s: float | None = None) -> str:
    """the device's links: LAN speed, WLAN with the connection rate AND the measured speed"""
    parts = []
    for link in info.get('links') or []:
        if link.get('state') != 'up':
            continue
        wlan = link.get('wlan') or {}
        if link.get('kind') == 'wlan':
            text = 'WLAN connection %s' % (wlan.get('rx_bitrate') or '?')
            if measured_mb_s:
                text += ', measured %.1f MB/s = %.0f Mbit/s' % (measured_mb_s, measured_mb_s * 8)
        else:
            text = 'LAN %s' % ('%g Mbit/s' % link['speed'] if link.get('speed') else '?')
        parts.append(text)
    return ' / '.join(parts) or 'no link found'


def render_quickcheck(result: dict) -> list[str]:
    """the QuickCheck as text"""
    if (result.get('ssh') or {}).get('rc'):
        return ['QuickCheck %s: ssh failed (%s) - no remote functions; see "manual".' % (
            result['host'], result['ssh']['error'])]
    info, copy = result.get('info') or {}, result.get('copy') or {}
    raw = (result.get('raw') or {}).get('recv') or {}
    hw = result.get('hardware') or {}
    bench = hw.get('bench') or {}
    awake = info.get('keep_awake')
    awake_text = 'not checked (no Linux device)' if awake is None else 'inhibitor lock works' if awake.get('ok') else \
        'NO lock: %s - %s' % (awake.get('detail'), tru_awake.SLEEP_CAUSE)
    lines =['QuickCheck %s (%s)' % (result['host'], hw.get('device') or info.get('os')),
             '  network:   %s' % link_text(info, raw.get('mb_s')),
             *(tru_net.connection_lines(result['network']) if result.get('network') else []),
             '  stream:    %s MB/s (no writing; large files %s, small files %s)' % (
                 raw.get('mb_s'), (result.get('raw') or {}).get('large_mb_s'), (result.get('raw') or {}).get('small_mb_s')),
             *drive_lines(result.get('drives') or []),
             '  copy:      %s MB/s, md5 %s of %s files right' % (copy.get('mb_s'), copy.get('verified'),
                                                                copy.get('files')),
             '  free:      %s MB in the work folder, %s MB at the game folder (%s)' % (
                 info.get('free_mb'), result.get('game_free_mb'), result.get('game_dir') or 'not found'),
             '  awake:     %s' % awake_text,
             '  python:    %s, numpy %s' % (info.get('python'), info.get('numpy') or 'missing (the installer brings it)'),
             '  same:      %s' % (result.get('same') or {}).get('text', 'not measured')]
    if bench.get('backend'):
        lines.append('  encoder:   %s, one process %.2f s, %d at once %.2f s each' % (
            bench['backend'], bench.get('alone_s') or 0, bench.get('count') or 0, bench.get('load_s') or 0))
    elif hw:
        lines.append('  encoder:   not measured (%s)' % (bench.get('error') or hw.get('error')))
    return lines


# ------------------------------------------------------------------ the game on the device: state, finish, install
# the installer's own scripts the device needs for its setup check, build import and the measured game state
# (install_dlc.py + tools/exe_migrate.py + the exe catalogue and recipe: the check asks them for the exe way when it
# finds a kit there)
DEVICE_BUNDLE = ('scripts/tru_recv.py', 'scripts/tru_setup.py', 'scripts/tru_find.py', 'scripts/tru_platform.py',
                 'scripts/tru_packages.py', 'scripts/tru_archives.py', 'scripts/tru_stfs.py',
                 'scripts/tru_tools.py', 'scripts/tru_native.py', 'docs/data/native_library.json', 'scripts/tru_awake.py',
                 'scripts/run_log.py', 'scripts/install_dlc.py',
                 'scripts/tru_extras.py', 'scripts/tru_proton_reg.py', 'scripts/credits_convert.py', 'tools/exe_migrate.py',
                 'tools/exe_from_catalogue.py', 'tools/exe_patches.py', 'tools/exe_range_recipe.py',
                 'docs/data/exe_patches.json', 'docs/data/exe_range_recipe.json', 'scripts/lang/tru_setup.en.json',
                 'scripts/lang/tru_setup.de.json', 'scripts/lang/tru_setup.it.json', 'scripts/lang/tru_setup.fr.json',
                 'scripts/lang/tru_setup.es.json', 'docs/data/exe_hash_list.tsv',
                 'docs/data/exe_hash_list_known.tsv')
DEVICE_DIR = '~/trudlc_tools'                  # those scripts on the device (small; sent again before every use)
TARGET_NAMES = ('tru.exe', 'binkw32.dll', 'ModLoader.asi')   # = tru_setup.TARGET_FILES: Steam has its own versions
RAD_BINK = '2f912c88c18c4aa65b2153339482f320'  # the game's own binkw32.dll, not a loader (tru_find.modloader_state)
WATCH_S = 30                                   # a line in the log after this long without output from the device
# what the device needs to build the DLC itself (install.sh there): the installer folders, no Windows binaries.
# work/ws/shader4 and work/ws/xenos: the shader translator (install_dlc.shader_tools), needed for the kits' 'shd' / 'shdr'
INSTALLER_PARTS = ('install.sh', 'LICENSE', 'scripts', 'tools', 'extras', 'docs/data', 'work/ws/shader4', 'work/ws/xenos')
INSTALLER_SKIP = ('.dll', '.exe', '.pyc', '.log', '.pdb', '.lib', '.obj', '.ps1', '.cmd', '.bat')   # Windows only; a virus scanner may
                                                # hold a script back while it is read, and the whole copy breaks off
INSTALLER_MAX_MB = 50                          # a bigger single file in those folders is a local leftover, not sent


def json_at(text: str) -> dict | None:
    """the JSON object that starts at the first '{' of text, whatever follows it (run_log's last line)"""
    start = text.find('{')
    if start < 0:
        return None
    try:
        found, _end = json.JSONDecoder().raw_decode(text[start:])
    except ValueError:
        return None
    return found if isinstance(found, dict) else None


def send_tools(target: Target, remote_dir: str = DEVICE_DIR, tree: Path = HERE.parent,
               tar: str | None | bool = True) -> dict:
    """the receiver and DEVICE_BUNDLE into remote_dir/tree on the device: dict(rc, files, error)"""
    helper = remote_dir.rstrip('/') + '/' + HELPER
    up = upload_receiver(target, helper)
    if up['rc'] != 0:
        return dict(rc=up['rc'], files=0, error='ssh to %s failed (exit %d): %s' % (target.host, up['rc'],
                                                                                   up['err'].strip()[-300:]))
    bundle = [rel for rel in DEVICE_BUNDLE if (tree / rel).is_file()]
    sent = _send_bundle(target, tree, bundle, remote_dir, helper, tar)
    return dict(rc=sent['rc'], files=len(bundle), error=sent['err'].strip()[-300:] if sent['rc'] else '')


def remote_run(target: Target, command: str, step: str, log: Callable[[str], None] = print, limit_s: float = 900,
               quiet_s: float = WATCH_S, echo: bool = True) -> dict:
    """one shell line on the device with its output live in the log (echo; prefixed 'device: '); after quiet_s without
    output a line says what runs and for how long (no silent wait); after limit_s our own ssh is stopped (rc 98).
    dict(rc, out, seconds)"""
    start = time.perf_counter()
    try:
        ssh = subprocess.Popen(target.argv(command), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, env=target.env())
    except OSError as exc:
        log('  %s: ssh did not start: %s' % (step, exc))
        return dict(rc=99, out='', seconds=0.0)
    lines: list[str] = []
    feed: list[str] = []
    reader = threading.Thread(target=_read_lines, args=(ssh.stdout, feed), daemon=True)
    reader.start()
    last = start
    shown = 0
    while reader.is_alive() or shown < len(feed):
        reader.join(timeout=1.0)
        now = time.perf_counter()
        while shown < len(feed):
            line = feed[shown]
            shown += 1
            lines.append(line)
            last = now
            if echo:
                log('  device: ' + line)
        if now - last >= quiet_s:
            log('  %s: still running on the device, %d s without output (%d s in all)' % (step, now - last, now - start))
            last = now
        if now - start > limit_s and ssh.poll() is None:
            log('  %s: no end after %d s: stopping the ssh connection (the step on the device may go on)' % (
                step, limit_s))
            ssh.terminate()
            ssh.wait(timeout=30)
            return dict(rc=98, out='\n'.join(lines), seconds=round(now - start, 1))
    rc = ssh.wait()
    return dict(rc=rc, out='\n'.join(lines), seconds=round(time.perf_counter() - start, 1))


def _read_lines(pipe, into: list) -> None:
    """the lines of a pipe into a list (a thread)"""
    for raw in iter(pipe.readline, b''):
        into.append(raw.decode('utf-8', 'replace').rstrip('\r\n'))


def tool_line(target: Target, remote_dir: str, args: list[str]) -> str:
    """the shell line for one installer tool in remote_dir/tree: target.python, else the installer venv, else python3"""
    tree = rq(remote_dir.rstrip('/') + '/tree')
    head = 'P=%s; ' % rq(target.python) if target.python else VENV_PYTHON
    return 'cd %s && %s"$P" -I -X utf8 %s' % (tree, head, ' '.join(rq(a) for a in args))


def device_state(target: Target, game: str | None = None, remote_dir: str = DEVICE_DIR,
                 log: Callable[[str], None] = print, tar: str | None | bool = True) -> dict:
    """the device as the installer sees it, measured there: tru_setup.py check --json --quick (the game found or
    given, its Proton prefix(es), tru.exe, the install record, a running game, problems and notes) and the md5 of
    TARGET_NAMES in its game folder ("files": the input of tru_setup.py build-copy --target-state)"""
    state = dict(schema='tru_remote_state/1', host=target.host, time=time.strftime('%Y-%m-%dT%H:%M:%S'), ok=False,
                 game=None, files={}, report=None, error='')
    sent = send_tools(target, remote_dir, tar=tar)
    if sent['rc'] != 0:
        state['error'] = sent['error'] or 'the installer scripts did not reach the device (exit %d)' % sent['rc']
        log(state['error'])
        return state
    log('device %s: installer scripts sent (%d files), setup check there ...' % (target.host, sent['files']))
    args = ['scripts/tru_setup.py', 'check', '--json', '--quick', '--no-exe'] + (['--game', game] if game else [])
    found = remote_run(target, tool_line(target, remote_dir, args), 'setup check', log, 300, echo=False)
    report = json_at(found['out'])
    if report is None:
        state['error'] = 'no answer of the setup check on the device (exit %d): %s' % (found['rc'], found['out'][-300:])
        log(state['error'])
        return state
    state['report'] = report
    state['game'] = report.get('game')
    if state['game']:
        line = '%s %s/tru_recv.py --md5 %s --names %s' % (target.py(), rq(remote_dir.rstrip('/') + '/' + HELPER),
                                                          rq(state['game']), ','.join(TARGET_NAMES))
        hashed = json_at(run_remote(target, line, 120)['out']) or {}
        state['files'] = hashed.get('files') or {}
    wrong = [p for p in report.get('problems') or [] if p.get('code') in ('not_game', 'no_game')]
    state['ok'] = bool(state['game']) and not wrong
    for text in state_lines(state):
        log(text)
    if not state['ok']:
        state['error'] = 'no game on the device: %s' % (wrong[0].get('text') if wrong else 'none found')
        log('device: %s; nothing was built or changed' % state['error'])
    return state


def state_lines(state: dict) -> list[str]:
    """the device state in a few lines (English; the window shows its own texts)"""
    report = state.get('report') or {}
    if not state.get('game'):
        return ['device %s: no game folder found there%s' % (state['host'], ' (%s)' % state['error'] if state.get(
            'error') else '')]
    exe = ((report.get('stages') or {}).get('exe') or {})
    lines = ['device %s: game %s' % (state['host'], state['game']),
             '  tru.exe %s (%s), binkw32.dll %s, ModLoader.asi %s' % (
                 (state['files'].get('tru.exe') or '-')[:8], exe.get('kind') or '?',
                 (state['files'].get('binkw32.dll') or '-')[:8], (state['files'].get('ModLoader.asi') or '-')[:8])]
    lines += ['  running: PID %s %s' % (p['pid'], p['path']) for p in report.get('running') or [] if p.get('under_game')]
    installed = ((report.get('stages') or {}).get('record') or {}).get('files')
    update = {'low_space': ' for a whole build; an update of the installed DLC takes much less'} if installed else {}      # no kit there to count
    lines += ['  - ' + f['text'] + update.get(f.get('code'), '') for f in (report.get('problems') or []) + (report.get('notes') or [])
              if f.get('code') not in CHECK_NOTES]
    return lines


def finish(target: Target, src: str, game: str, remote_dir: str = DEVICE_DIR, log: Callable[[str], None] = print,
           tar: str | None | bool = True, send: bool = True, keep_note: bool = True, move: bool = False,
           partial: bool = False) -> dict:
    """the end of a PC build on the device, run from here (the player types nothing there): 1. the game must not run
    (tru_setup.py processes), 2. the import plan (tru_platform.py build import, dry run: new / replace / same),
    3. build import --apply: every replaced file is first kept as <name>.before_trudlcport_build_<time> (the backup),
    then the md5 of every file is checked, 4. tru_setup.py check there: verdict, problems, notes (the notes about
    building there left out: the device did not build). src = the build export on the device (copied with
    copy_folder), game = the game folder there. move: the import moves the files out of the export instead of copying
    them (pc_copy_run, the folder is its own and goes afterwards). partial: files the game folder has already are not in
    the export. keep_note: the line that the export stays there (pc_copy_run says
    itself what happens to it)."""
    result = dict(schema='tru_remote_finish/1', host=target.host, src=src, game=game, ok=False, steps=[], check=None)
    if send:
        sent = send_tools(target, remote_dir, tar=tar)
        if sent['rc'] != 0:
            log(sent['error'])
            result['steps'].append(dict(step='send', rc=sent['rc']))
            return result
    if not _step_not_running(target, remote_dir, game, log, result):
        return result
    known = ['--partial'] if partial else []
    for step, extra in (('import plan', known), ('import', known + ['--apply'] + (['--move'] if move else []))):
        log('device: %s (%s -> %s) ...' % (step, src, game))
        args = ['scripts/tru_platform.py', 'build', 'import', src, '--game', game] + extra
        done = remote_run(target, tool_line(target, remote_dir, args), step, log, 1800)
        result['steps'].append(dict(step=step, rc=done['rc'], seconds=done['seconds']))
        if done['rc'] != 0:
            log('device: %s stopped (exit %d)%s' % (step, done['rc'], ': the game runs there, close it' if done[
                'rc'] == 3 else ''))
            return result
    result['check'] = final_check(target, remote_dir, game, log, device_built=False)
    result['steps'].append(dict(step='check', rc=0 if result['check'].get('ready') else 1))
    result['ok'] = bool(result['check'].get('ready'))
    if keep_note:
        log('device: the build export %s stays there (delete it when the game runs)' % src)
    return result


def _step_not_running(target: Target, remote_dir: str, game: str, log: Callable[[str], None], result: dict) -> bool:
    """step 1 of finish / install: no tru.exe runs from the game folder on the device"""
    args = ['scripts/tru_setup.py', 'processes', '--game', game, '--json']
    done = remote_run(target, tool_line(target, remote_dir, args), 'game running?', log, 120, echo=False)
    found = done['out'][done['out'].find('['):] if '[' in done['out'] else ''
    try:
        procs, _end = json.JSONDecoder().raw_decode(found) if found else (None, 0)
    except ValueError:
        procs = None
    if procs is None:
        log('device: could not ask whether the game runs (exit %d): %s' % (done['rc'], done['out'][-300:]))
        result['steps'].append(dict(step='not running', rc=done['rc'] or 1))
        return False
    running = [p for p in procs if p.get('under_game')]
    result['steps'].append(dict(step='not running', rc=3 if running else 0))
    if running:
        log('device: the game runs there (PID %s): close it on the device, then start again; nothing was changed'
            % running[0]['pid'])
        return False
    log('device: the game does not run')
    return True


# problems of the setup check that concern an installed game (the others are about building: no DLC folder, ffmpeg,
# modules ... - after an import from a PC they do not matter on the device)
INSTALLED_PROBLEMS = ('not_game', 'no_game', 'running', 'steam_restored', 'record_bad')
# notes of the setup check about building on the device (numpy, ffmpeg, the native library, the window's tkinter): only
# shown when the device builds itself; after an import from this PC they would be wrong advice (player run 21.12.2026:
# "Without numpy the audio and textures cannot be converted" after "this PC builds and copies")
BUILD_NOTES = ('modules', 'ffmpeg_way_windows', 'ffmpeg_way_steamos', 'no_numpy', 'native_missing', 'no_tk')
# those of them that are only true for the check itself: it runs from the small folder DEVICE_DIR, which has no native library,
# and before the first install with the system's Python. install.sh brings the modules, the library goes over with the installer
CHECK_NOTES = ('modules', 'no_numpy', 'native_missing', 'no_tk')


def final_check(target: Target, remote_dir: str, game: str, log: Callable[[str], None],
                device_built: bool = True, title: str = 'setup check') -> dict:
    """tru_setup.py check --json on the device, after the install (title 'setup check': the window takes that line as the last
    step) or before one (installed_there); the md5 of every recorded file is checked: installed = an
    install record whose files are all there with their md5, ModLoader in place, none of INSTALLED_PROBLEMS.
    device_built False (this PC built, the device only imported): the BUILD_NOTES are left out, one line says how many;
    True: only the CHECK_NOTES"""
    args = ['scripts/tru_setup.py', 'check', '--json', '--no-exe', '--game', game]
    done = remote_run(target, tool_line(target, remote_dir, args), title, log, 900, echo=False)
    report = json_at(done['out'])
    if report is None:
        log('device: %s gave no answer (exit %d)' % (title, done['rc']))
        return dict(ready=False, error=done['out'][-300:])
    record = (report.get('stages') or {}).get('record')
    problems = [f for f in report.get('problems') or [] if f['code'] in INSTALLED_PROBLEMS]
    loader = [f for f in report.get('notes') or [] if f['code'] == 'modloader']
    notes = [f for f in report.get('notes') or [] if f['code'] != 'modloader']
    left_out = [f for f in notes if f['code'] in (CHECK_NOTES if device_built else BUILD_NOTES)]
    notes = [f for f in notes if f not in left_out]
    out = dict(ready=bool(record) and not problems and not loader, problems=[f['text'] for f in problems + loader],
               notes=[f['text'] for f in notes], notes_left_out=[f['code'] for f in left_out],
               codes=[f['code'] for f in problems + loader], findings=problems + loader,
               record_build=(record or {}).get('build'),
               record_ok=(record or {}).get('ok'), record_files=(record or {}).get('files'),
               exe=((report.get('stages') or {}).get('exe') or {}).get('md5'))
    if record is None:
        out['problems'].insert(0, 'no install record in the game folder')
    log('device: %s: %s; install record build %s, %s of %s files right' % (
        title, 'INSTALLED' if out['ready'] else 'NOT INSTALLED', out['record_build'], out['record_ok'], out['record_files']))
    for text in out['problems']:
        log('  problem: ' + text)
    for text in out['notes']:
        log('  note: ' + text)
    if left_out and not device_built:
        log('  %d note(s) about building on the device left out (%s)' % (
            len(left_out), ', '.join(out['notes_left_out'])))
    return out


def installed_there(target: Target, game: str, kit: Path | None, remote_dir: str = DEVICE_DIR,
                    log: Callable[[str], None] = print, tar: str | None | bool = True, send: bool = True,
                    device_dlc: str | None = None) -> dict:
    """what is installed in the game folder of the device (reads only): dict(game, record = the install record as written or None,
    credits = both end credits are there, stand_in = the DLC numbers whose end credits are a copy of the main game's, device_wmv =
    the .wmv for them in device_dlc, the folder of the Xbox files on the device, check = final_check, the md5 of every recorded
    file). check is None when the record is not of this kit: then an install has something to do anyway. send: the scripts go to
    remote_dir first"""
    found = dict(game=game, record=None, credits=False, stand_in=[], device_wmv=[], check=None)
    if send:
        sent = send_tools(target, remote_dir, tar=tar)
        if sent['rc'] != 0:
            log(sent['error'])
            return found
    line = tool_line(target, remote_dir, ['scripts/tru_recv.py', '--record', game])
    answer = json_at(run_remote(target, line, 120)['out']) or {}
    found.update(record=answer.get('record'), credits=bool(answer.get('credits')), stand_in=answer.get('stand_in') or [])
    if found['stand_in'] and device_dlc:
        names = ','.join(credits_wmv(number) for number in found['stand_in'])
        line = tool_line(target, remote_dir, ['scripts/tru_recv.py', '--find', device_dlc, '--names', names])
        found['device_wmv'] = sorted((json_at(run_remote(target, line, 120)['out']) or {}).get('found') or {})
    if found['record'] and same_build(found['record'], kit):
        found['check'] = final_check(target, remote_dir, game, log, device_built=False, title='what is installed')
    return found


def credits_wmv(number: str) -> str:
    """the Xbox file the end credits of this DLC are made from"""
    return 'credits_DLC%s.wmv' % number


def late_credits(found: dict, there: Callable[[str], bool] | None) -> list[str]:
    """the .wmv files that came after the install: the device (found = installed_there) still has the main game's credits in their place.
    there(name) = is it among the Xbox files of this PC; None = the Xbox files are on the device"""
    names = [credits_wmv(number) for number in found.get('stand_in') or []]
    return [name for name in names if (there(name) if there else name in (found.get('device_wmv') or []))]


def same_build(record: dict, kit: Path | None) -> bool:
    """the install record names the result of this kit by its id. A record of an older installer has none: False, the install itself
    then compares the files"""
    import install_dlc
    try:
        return bool(record.get('build_id')) and record['build_id'] == install_dlc.build_id(kit_content(kit))
    except (OSError, ValueError):
        return False


def kit_content(kit: Path | None) -> dict:
    """the kit or the build plan (None = the one the installer takes by itself); OSError or ValueError without a readable one"""
    import tru_setup
    kit = kit or tru_setup.default_kit()
    if kit is None:
        raise ValueError('no kit')
    return tru_setup.read_manifest(Path(kit))


def install_to_do(found: dict, more: list[str], kit: Path | None, dlc: Path | None) -> str:
    """what an install with the options more has to do on a device where installed_there found this; '' = nothing. The rules are those of
    install_dlc.same_install; what this PC cannot know counts as something to do. dlc = the Xbox files on this PC"""
    import install_dlc
    import tru_setup
    record, check = found.get('record'), found.get('check')
    if not record:
        return 'no install record there'
    if not same_build(record, kit):
        return 'another build is there (%s)' % install_dlc.build_text(record)
    args, rest = install_dlc.parser().parse_known_args(['--game', '-', '--dlc', str(dlc or '-'), *more])
    content = kit_content(kit)
    if rest or args.reinstall or args.rebuild_all or args.redo_credits:
        return 'the options ask for it'
    extras = [row['id'] for row in tru_setup.extras_report(None, True)['available'] if row['default'] == 'on' and not args.no_extras]
    if not install_dlc.same_choices(args, record, install_dlc.speech_languages(args, content)) or \
            sorted(record.get('extras') or {}) != sorted(extras):
        return 'it was installed with other choices'
    lacked = install_dlc.missing_inputs(args, content, record)
    if lacked and (dlc is None or any(install_dlc.optional_there(args, name) for name in lacked)):
        return 'parts of it were made without %s' % ', '.join(lacked)
    if not check or not check.get('ready'):
        return 'files are missing or changed, or the game does not load them'
    if content.get('exe') and not args.no_exe and check.get('exe') != content['exe'].get('md5'):
        return 'tru.exe there is not the one of this build'
    if not args.no_credits and not found.get('credits'):
        return 'the end credits are not there'
    wanted = [] if args.no_credits else [credits_wmv(number) for number in install_dlc.credits_numbers(args)]
    late = late_credits(found, (lambda name: install_dlc.optional_there(args, name)) if dlc else None) if wanted else []
    late = [name for name in late if name in wanted]
    if late:
        return 'the credits of the main game stand in there, and %s is among the Xbox files now' % ', '.join(late)
    return ''


def _nothing_to_do(target: Target, game: str, more: list[str], kit: Path | None, dlc: Path | None, remote_dir: str,
                   log: Callable[[str], None], result: dict, tar: str | None | bool = True, send: bool = False,
                   device_dlc: str | None = None) -> bool:
    """before a build for the device: the device has the result of this install already. Then result is that of a good run, with
    nothing=True and the check of the device; nothing is built or changed. send: the scripts are not on the device yet.
    device_dlc: the folder of the Xbox files on the device, when they are there"""
    found = installed_there(target, game, kit, remote_dir, log, tar, send, device_dlc)
    todo = install_to_do(found, more, kit, dlc)
    if todo:
        log('device: the install has something to do: %s' % todo)
        return False
    log('device: this build is already installed there, same version, every file intact: nothing to do')
    result['steps'].append(dict(step='installed already', rc=0))
    result.update(ok=True, nothing=True, check=found['check'], game=game)
    return True


def installer_files(tree: Path = HERE.parent) -> list[str]:
    """the files of the installer the device builds with (INSTALLER_PARTS, no Windows binaries, no caches, no single
    file over INSTALLER_MAX_MB), relative with '/'"""
    out: list[str] = []
    for part in INSTALLER_PARTS:
        base = tree / part
        paths = [base] if base.is_file() else sorted(p for p in base.rglob('*') if p.is_file()) if base.is_dir() else []
        for path in paths:
            rel = path.relative_to(tree).as_posix()
            if '__pycache__' in rel or path.suffix.lower() in INSTALLER_SKIP:
                continue
            if path.stat().st_size > INSTALLER_MAX_MB * 1e6:
                continue
            out.append(rel)
    return out


def is_kit(folder: Path | None) -> bool:
    """a kit was named: not the build plan, which is among the installer's own files (docs/data/install_plan)"""
    return folder is not None and not (Path(folder) / 'plan.json').is_file()


# why a build on the device could only stop (tru_run_steps.REASONS reads both lines)
LOCKED = 'the tru.exe on the device is still locked by Steam, and this PC has no unlocked one: %s'
NO_UPDATE = 'TitleUpdate.000 (the Xbox 360 title update) is neither on this PC nor among the Xbox files on the device, and this ' \
            'build makes files from it: put it into the folder of the Xbox files, or name it (window: Title Update; here: --pc-tu)'


class CannotBuild(Exception):
    """something the build on the device needs is neither there nor on this PC: said before anything big is copied. step = its
    name in the result"""

    def __init__(self, step: str, why: str) -> None:
        super().__init__(why)
        self.step = step


def exe_for_device(target: Target, remote_dir: str, game: str, pc_game: Path | None, more: list[str],
                   log: Callable[[str], None], given: Path | None = None) -> Path | None:
    """the player's own exe (Steamless output or GOG) of this PC for the game folder there, when that has none the port's
    tru.exe can be made from: Steamless is a Windows program, and a later stage of the exe starts from it. given = a file the
    player named, else the one of pc_game; a Steam tru.exe there is unlocked first (unlocked_here). None = the device needs none,
    or its install finds out itself whether another way is there; CannotBuild when it is sure that there is none. Nothing is
    written on the device"""
    import tru_setup
    import tru_tools
    accept = tru_setup.accepted_originals()
    if '--no-exe' in more or not accept:
        return None
    args = ['scripts/tru_recv.py', '--own-exe', game, '--accept', ','.join(accept)]
    there = json_at(run_remote(target, tool_line(target, remote_dir, args), 120)['out']) or {}
    if there.get('have'):
        return None
    if given and given.is_file() and md5_file(given) in accept:
        return given
    own, why = tru_setup.own_original(pc_game), ''
    if own is None:
        own, why = unlocked_here(pc_game, more, log)
    if own is not None:
        return own
    if there.get('exes') == [tru_tools.STEAM_MD5] and tru_setup.option_value(more, '--exe-source') is None:
        raise CannotBuild('own exe', LOCKED % why)
    log('device: no unlocked tru.exe in the game folder there, and none on this PC: ' + why)
    return None


def unlocked_here(pc_game: Path | None, more: list[str], log: Callable[[str], None]) -> tuple[Path | None, str]:
    """(the Steam tru.exe of this PC's game folder unlocked, '') like an install here does it (tru_tools.unlocked: a copy
    outside the game folder; Steamless is fetched when more allows it), or (None, why not)"""
    import tru_tools
    if pc_game is None:
        return None, 'no game folder of this PC is chosen'
    original = tru_tools.steam_original(pc_game)
    if original is None:
        return None, 'its game folder has no original tru.exe'
    try:                                               # 'this PC: ' keeps the window from taking a line for a step of the device
        return tru_tools.unlocked(original, '--fetch-tools' in more, '--offline' in more, lambda line: log('this PC: ' + line)), ''
    except tru_tools.Problem as exc:
        return None, str(exc)


def send_own_exe(target: Target, remote_dir: str, game: str, own: Path, log: Callable[[str], None]) -> int:
    """own (exe_for_device) as tru.exe.unpacked.exe into the game folder there, never over another file; 1 = it did not get there"""
    import tru_setup
    args = ['scripts/tru_recv.py', '--own-exe', game, '--accept', ','.join(tru_setup.accepted_originals()),
            '--name', tru_setup.OWN_EXE, '--md5sum', md5_file(own)]
    answer = json_at(run_remote(target, tool_line(target, remote_dir, args), 600, own.read_bytes())['out']) or {}
    log('device: your own exe (%s of this PC) as %s: %s' % (own.name, tru_setup.OWN_EXE, answer.get('why') or 'no answer'))
    return 0 if answer.get('have') else 1


def needs_update(kit: Path | None, more: list[str], tree: Path) -> bool:
    """an install by this build plan (None = the one in tree) with the options more makes files from the title update; a kit of an
    older release never stops without it (install_dlc.py)"""
    import install_dlc
    import tru_setup
    folder = Path(kit) if kit else tree / 'docs' / 'data' / 'install_plan'
    if not install_dlc.is_plan(str(folder)):
        return False
    try:
        files = tru_setup.read_manifest(folder).get('files') or []
    except (OSError, ValueError):
        return False
    return bool(install_dlc.made_from_update([f for f in files if '--dlc1-only' not in more or f.get('dlc') != 'dlc2']))


def update_for_device(there: bool, pc_tu: Path | None, kit: Path | None, more: list[str], tree: Path,
                      log: Callable[[str], None] = print) -> Path | None:
    """the title update of this PC (pc_tu = the file, its folder or its Xbox package, which is unpacked here) for a device that builds
    itself, when the Xbox files it gets have none (there = they have). None = nothing to send; CannotBuild when the build needs it
    and it is nowhere"""
    import tru_packages
    import tru_setup
    if there or tru_setup.option_value(more, '--xbox-tu'):
        return None
    if pc_tu and Path(pc_tu).exists():
        folder = pc_tu if Path(pc_tu).is_dir() else Path(pc_tu).parent
        try:
            tu = tru_packages.prepare(str(folder), str(pc_tu), None, [tru_setup.TITLE_UPDATE], say=lambda line: log('this PC: ' + line))[1]
        except tru_packages.Problem as exc:
            raise CannotBuild('title update', str(exc)) from exc
        if tu and os.path.isfile(tu) and os.path.basename(tu).casefold() == tru_setup.TITLE_UPDATE.casefold():
            return Path(tu)
    if needs_update(kit, more, tree):
        raise CannotBuild('title update', NO_UPDATE)
    return None


def xbox_here(pc_dlc: Path, pc_game: Path | None, more: list[str], log: Callable[[str], None]) -> tuple[Path, list[str] | None, Path | None]:
    """the Xbox files of this PC ready for a device: the ones that are only in Xbox packages are taken out here first, so the device needs
    no room for the packages too. Returns (their folder, the files of it to send, the title update when it lies elsewhere); None
    instead of the files = the whole folder, when there is no package in it. CannotBuild when a package cannot be used"""
    import tru_packages
    names = [name for name in tru_packages.REFERENCE if not ('--dlc1-only' in more and name in tru_packages.DLC2_FILES)]
    needed = [name for name in ('pack10.000', 'pack11.000') if name in names]
    try:
        folder, tu = tru_packages.prepare(str(pc_dlc), None, str(pc_game) if pc_game else None, names, needed,
                                          say=lambda line: log('this PC: ' + line))
    except tru_packages.Problem as exc:
        raise CannotBuild('send xbox files', str(exc)) from exc
    found = tru_packages.find_names(folder, names)
    only = None
    if folder != str(pc_dlc) or tru_packages.package_files(folder):
        only = [Path(path).relative_to(folder).as_posix() for path in found.values()]
    return Path(folder), only, Path(tu) if tu and tru_packages.TITLE_UPDATE not in found else None


def update_there(target: Target, remote_dir: str, dlc: str) -> bool:
    """the folder of the Xbox files on the device has the title update; True too without an answer: the install there looks itself"""
    import tru_setup
    args = ['scripts/tru_recv.py', '--find', dlc, '--names', tru_setup.TITLE_UPDATE]
    answer = json_at(run_remote(target, tool_line(target, remote_dir, args), 120)['out'])
    return answer is None or bool(answer.get('found'))


def stop_before_copy(exc: CannotBuild, log: Callable[[str], None], result: dict) -> dict:
    """the end of a run that would only stop on the device after everything was copied"""
    log('device: stopped, nothing was copied or built: %s' % exc)
    result['steps'].append(dict(step=exc.step, rc=1))
    return result


def install_on_device(target: Target, game: str, dlc: str, kit: Path | None, more: list[str], tree: Path = HERE.parent,
                      dest: str = '~/trudlc_installer', remote_dir: str = DEVICE_DIR,
                      log: Callable[[str], None] = print, tar: str | None | bool = True,
                      limit_s: float = 6 * 3600, pc_game: Path | None = None, pc_exe: Path | None = None,
                      pc_tu: Path | None = None, tu_dest: str | None = None) -> dict:
    """the device builds the DLC itself, started from here: 1. the game must not run there, 2. the player's own exe goes over
    when the device has none (exe_for_device; pc_game = the game folder of this PC, pc_exe = a file the player named), and the title
    update to tu_dest (default: a folder in dest) when the Xbox files there have none (update_for_device), 3. the installer folders
    (installer_files, the build plan among them) to dest (copy_folder: md5, resume), a kit too when one is named, 4. install.sh
    --game G --dlc D there with its output live in the log (the build keeps the device awake itself), 5. tru_setup.py check there.
    dlc = the Xbox files' folder on the device (copied there first by the caller when they are only on this PC)."""
    result = dict(schema='tru_remote_install/1', host=target.host, game=game, ok=False, steps=[], check=None)
    sent = send_tools(target, remote_dir, tree, tar)
    if sent['rc'] != 0 or not _step_not_running(target, remote_dir, game, log, result):
        if sent['rc'] != 0:
            log(sent['error'])
        return result
    try:
        own = exe_for_device(target, remote_dir, game, pc_game, more, log, pc_exe)
        update = update_for_device(update_there(target, remote_dir, dlc), pc_tu, kit, more, tree, log)
    except CannotBuild as exc:
        return stop_before_copy(exc, log, result)
    if own is not None:                                # without it the install there says itself what is missing
        result['steps'].append(dict(step='send own exe', rc=send_own_exe(target, remote_dir, game, own, log)))
    if update is not None:
        tu_dest = tu_dest or dest.rstrip('/') + '/title_update'
        log('device: the title update of this PC (%s) -> %s' % (update, tu_dest))
        copied = copy_folder(target, update.parent, tu_dest, tar=tar, log=log, why='copying the title update', only=[update.name])
        result['steps'].append(dict(step='title update', rc=0 if copied['ok'] else 1))
        if not copied['ok']:
            return result
        more = list(more) + ['--xbox-tu', tu_dest.rstrip('/') + '/' + update.name]
    files = installer_files(tree)
    log('device: the installer (%d files) -> %s' % (len(files), dest))
    copied = copy_folder(target, tree, dest, tar=tar, log=log, why='copying the installer', only=files)
    result['steps'].append(dict(step='send installer', rc=0 if copied['ok'] else 1))
    if not copied['ok']:
        return result
    args = ['--game', game, '--dlc', dlc]
    if is_kit(kit):
        copied = copy_folder(target, Path(kit), dest.rstrip('/') + '/kit', tar=tar, log=log, why='copying the kit')
        result['steps'].append(dict(step='send kit', rc=0 if copied['ok'] else 1))
        if not copied['ok']:
            return result
        args += ['--kit', dest.rstrip('/') + '/kit']
    args += list(more)
    line = 'cd %s && sh ./install.sh %s' % (rq(dest), ' '.join(rq(a) for a in args))
    log('device: install.sh %s' % ' '.join(args))
    done = remote_run(target, line, 'install on the device', log, limit_s)
    result['steps'].append(dict(step='install', rc=done['rc'], seconds=done['seconds']))
    if done['rc'] != 0:
        log('device: the install stopped (exit %d): see the lines above' % done['rc'])
        return result
    result['check'] = final_check(target, remote_dir, game, log)
    result['steps'].append(dict(step='check', rc=0 if result['check'].get('ready') else 1))
    result['ok'] = bool(result['check'].get('ready'))
    return result


def is_link(path: str) -> bool:
    """a symbolic link or a Windows junction (a hard link is a normal file)"""
    try:
        info = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(getattr(info, 'st_file_attributes', 0) & REPARSE_POINT)


def own_folder(folder: Path) -> dict[str, int] | None:
    """every file below a folder this run has just made: {relative path: bytes its removal frees, 0 for a file that
    has another name elsewhere (a hard link to the player's archives) or is a link}; None = the folder is not a plain one:
    it is missing, a link itself, or has a linked folder inside"""
    if is_link(str(folder)) or not folder.is_dir():
        return None
    found: dict[str, int] = {}
    for base, dirs, names in os.walk(folder):
        if any(is_link(os.path.join(base, name)) for name in dirs):
            return None
        for name in names:
            path = os.path.join(base, name)
            info = os.lstat(path)
            shared = info.st_nlink > 1 or is_link(path)
            found[os.path.relpath(path, folder).replace(os.sep, '/')] = 0 if shared else info.st_size
    return found


def remove_own_folder(folder: Path, made: dict[str, int] | None) -> dict:
    """remove a folder this run made: made = own_folder() right after it was finished. A folder that was there before
    the run (made = None), is no plain folder any more or got a file since stays as it is. Hard links only lose this
    name: the player's archives stay. Nothing is made writable: a file that cannot be removed ends the removal"""
    now = own_folder(folder)
    if made is None or now is None:
        return dict(removed=False, mb=0, why='not a plain folder made by this run')
    later = sorted(set(now) - set(made))
    if later:
        return dict(removed=False, mb=0, why='a file came into it later: %s' % later[0])
    try:
        shutil.rmtree(folder)
    except OSError as exc:
        return dict(removed=False, mb=0, why='not removed completely (%s)' % exc)
    return dict(removed=True, mb=round(sum(now.values()) / 1e6), why='made by this run')


def clean_pc(folders: dict[str, tuple[Path, dict[str, int] | None]], log: Callable[[str], None]) -> dict:
    """remove the build and the export of a finished run from this PC, one log line each"""
    out: dict[str, dict] = {}
    for name, (folder, made) in folders.items():
        answer = out[name] = remove_own_folder(folder, made)
        if answer['removed']:
            log('this PC: %s %s removed after the finished install (%s MB freed)' % (name, folder, answer['mb']))
        else:
            log('this PC: %s %s kept: %s' % (name, folder, answer['why']))
    return out


def pc_copy_run(target: Target, pc_game: Path, dlc: Path, kit: Path | None, more: list[str], work: Path,
                device_game: str | None = None, dest: str | None = None, log: Callable[[str], None] = print,
                build: Callable[[list[str]], int] | None = None, tar: str | None | bool = True,
                remote_dir: str = DEVICE_DIR, keep_build: bool = False) -> dict:
    """this PC builds, the device gets it, from one click: 1. the device state (game folder there, md5 of tru.exe /
    binkw32.dll / ModLoader.asi: work/device_state.json); it ends here when the device has this build already
    (install_to_do), 2. tru_setup.py build-copy into work/build with that state
    (the PC game folder is only read), 3. build export into a new work/export_<time>, 4. copy to dest on the device
    (md5, resume; default: next to the game folder there, so that the import only renames, else ~/trudlc_build:
    upload_dest), 5. finish there (not running, import with backup, setup check). build = runs one command line with
    its output in the log, returns its exit code (default: a subprocess). Every step is logged; the result names the
    step that stopped. When everything worked, work/build and work/export_<time> of this run are removed from this PC
    (clean_pc; keep_build: they stay); after a stop they stay, like the device state and the logs always do."""
    import tru_platform
    result = dict(schema='tru_remote_pc_copy/1', host=target.host, ok=False, steps=[], check=None, work=str(work))
    work.mkdir(parents=True, exist_ok=True)
    log('[1/5] device state %s ...' % target.host)
    state = device_state(target, device_game, remote_dir, log=log, tar=tar)
    (work / 'device_state.json').write_text(json.dumps(state, indent=1), encoding='utf-8')
    result['steps'].append(dict(step='state', rc=0 if state['ok'] else 1))
    if not state['ok']:
        return result
    game = state['game']
    if any(p.get('under_game') for p in (state['report'] or {}).get('running') or []):
        log('device: the game runs there: close it on the device, then start again; nothing was built or changed')
        result['steps'].append(dict(step='not running', rc=3))
        return result
    more = without_loader(list(more), state['files'], log)
    if _nothing_to_do(target, game, more, kit, dlc, remote_dir, log, result):
        return result
    out = work / 'build'
    fresh = not os.path.lexists(out)                   # a build folder of an earlier run is never removed
    command = [sys.executable, '-u', '-I', '-X', 'utf8', str(HERE / 'tru_setup.py'), 'build-copy', '--game',
               str(pc_game), '--dlc', str(dlc), *(['--kit', str(kit)] if is_kit(kit) else []), '--out', str(out),
               '--target-state', str(work / 'device_state.json'), '--'] + list(more)
    log('[2/5] build on this PC into %s (the game folder of this PC is only read) ...' % out)
    code = (build or _run_logged(log))(command)
    result['steps'].append(dict(step='build', rc=code))
    if code != 0:
        log('build stopped (exit %d): nothing was sent to the device' % code)
        return result
    built = own_folder(out) if fresh else None
    export = work / ('export_%s' % time.strftime('%Y%m%d_%H%M%S'))
    log('[3/5] build export -> %s' % export)
    code, lines = tru_platform.build_export(out, export)
    for line in lines:
        log('  ' + line)
    result['steps'].append(dict(step='export', rc=code))
    if code != 0:
        return result
    exported = own_folder(export)                      # build_export only fills a new or empty folder
    dest = dest or upload_dest(target, remote_dir, game, log)
    log('[4/5] copy to %s:%s ...' % (target.host, dest))
    result['upload'] = upload_tool(target, remote_dir, '--mark-upload', dest, log)
    changed = changed_files(target, remote_dir, export, game, log)
    copied = copy_folder(target, export, dest, tar=tar, log=log, only=changed)
    result['steps'].append(dict(step='copy', rc=0 if copied['ok'] else 1))
    if not copied['ok']:
        log('device: the upload folder %s stays there: the next run sends only what is missing' % dest)
        log('this PC: the build and the export stay in %s' % work)
        return result
    log('[5/5] finish on the device ...')
    done = finish(target, dest, game, remote_dir, log=log, tar=tar, send=False, keep_note=False,
                  move=bool(result['upload'].get('owned')), partial=changed is not None)
    result['steps'] += done['steps']
    result['check'], result['ok'], result['game'] = done['check'], done['ok'], game
    imported = any(s['step'] == 'import' and s['rc'] == 0 for s in done['steps'])
    if imported:                                       # import --apply ran and its md5 check of every file passed
        result['upload_removed'] = upload_tool(target, remote_dir, '--remove-upload', dest, log)
    else:
        log('device: the upload folder %s stays there (the import did not finish: kept for the next run)' % dest)
    if not result['ok'] or keep_build:
        log('this PC: the build and the export stay in %s' % work)
        return result
    result['pc_removed'] = clean_pc(dict(build=(out, built), export=(export, exported)), log)
    return result


def without_loader(more: list[str], files: dict, log: Callable[[str], None]) -> list[str]:
    """the build options without --modloader when the device's game folder has a ModLoader (its own version stays)"""
    if '--modloader' not in more:
        return more
    bink = files.get('binkw32.dll')
    if not bink or bink == RAD_BINK or not files.get('ModLoader.asi'):
        log('device: ModLoader is missing there, it comes with the build')
        return more
    at = more.index('--modloader')
    given = more[at + 1:at + 2]                        # --modloader FILE
    return more[:at] + more[at + (2 if given and not given[0].startswith('--') else 1):]


def changed_files(target: Target, remote_dir: str, export: Path, game: str, log: Callable[[str], None]) -> list[str] | None:
    """the files of the build export the device's game folder does not have yet with their md5, and the manifest; None =
    send everything (nothing there yet, or no answer)"""
    listed = export / tru_recv.BUILD_MANIFEST
    log('device: comparing the build with the game folder there ...')
    line = tool_line(target, remote_dir, ['scripts/tru_recv.py', '--same-files', game])
    done = run_remote(target, line, 1800, listed.read_bytes())
    answer = json_at(done['out'])
    if answer is None or 'same' not in answer:
        log('device: no answer (exit %d %s): every file is sent' % (done['rc'], done['err'].strip()[-200:]))
        return None
    rows, same = json.loads(listed.read_text(encoding='utf-8'))['files'], set(answer['same'])
    if not same:
        log('  none of the %d files is there yet (%.0f s)' % (len(rows), done['seconds']))
        return None
    log('  %d of %d files already on the device in the game folder with the right md5 (%.0f MB, checked in %.0f s): not sent' % (
        len(same), len(rows), sum(r['size'] for r in rows if r['rel'] in same) / 1e6, done['seconds']))
    return [r['rel'] for r in rows if r['rel'] not in same] + [tru_recv.BUILD_MANIFEST]


def upload_dest(target: Target, remote_dir: str, game: str, log: Callable[[str], None]) -> str:
    """the upload folder on the device: next to the game folder, else ~/trudlc_build (tru_recv.upload_place says why)"""
    done = remote_run(target, tool_line(target, remote_dir, ['scripts/tru_recv.py', '--upload-place', game]), 'upload place',
                      log, 120, echo=False)
    answer = json_at(done['out']) or {}
    dest = answer.get('dest') or tru_recv.UPLOAD_HOME
    log('device: the build goes to %s first (%s)' % (dest, answer.get('why') or 'no answer, exit %d' % done['rc']))
    return dest


def upload_tool(target: Target, remote_dir: str, mode: str, dest: str, log: Callable[[str], None]) -> dict:
    """tru_recv.py --mark-upload / --remove-upload for the upload folder on the device (the receiver of the tools
    folder: the copy's own helper is gone after a complete copy); its answer, with a log line"""
    done = remote_run(target, tool_line(target, remote_dir, ['scripts/tru_recv.py', mode, dest]), mode[2:], log, 600,
                      echo=False)
    answer = json_at(done['out']) or dict(error='no answer (exit %d): %s' % (done['rc'], done['out'][-200:]))
    if mode == '--mark-upload':
        log('device: upload folder %s %s (%s)' % (dest, 'marked as the installer\'s' if answer.get('owned') else
                                                  'NOT marked: it is not removed afterwards', answer.get('why') or
                                                  answer.get('error')))
    elif answer.get('removed'):
        log('device: upload folder %s removed after the import and its md5 check (%s MB freed)' % (dest, answer['mb']))
    else:
        log('device: upload folder %s kept: %s' % (dest, answer.get('why') or answer.get('error')))
    return answer


def _run_logged(log: Callable[[str], None]) -> Callable[[list[str]], int]:
    """a runner: one command with its output line by line in the log"""
    def run(command: list[str]) -> int:
        """the command, its exit code"""
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                   encoding='utf-8', errors='replace')
        for line in process.stdout or []:
            log('  ' + line.rstrip())
        return process.wait()
    return run


def device_run(target: Target, pc_dlc: Path | None, device_dlc: str | None, game: str | None, kit: Path | None,
               more: list[str], log: Callable[[str], None] = print, tar: str | None | bool = True,
               pc_exe: Path | None = None, pc_tu: Path | None = None,      # as in install_on_device
               dlc_dest: str = '~/trudlc_xbox', tree: Path = HERE.parent, dest: str = '~/trudlc_installer',
               remote_dir: str = DEVICE_DIR, pc_game: Path | None = None) -> dict:
    """the device builds itself, from one click: its game folder (game, else the one its setup check finds), the end when
    it has this build already (install_to_do), the Xbox files over first when they are only on this PC (pc_dlc ->
    dlc_dest, md5, resume), then install_on_device (pc_game: the game folder of this PC, for the unlocked exe)"""
    result = dict(schema='tru_remote_device/1', host=target.host, ok=False, steps=[], check=None, game=game)
    known = bool(game)
    if not known:
        state = device_state(target, None, remote_dir, log=log, tar=tar)
        result['steps'].append(dict(step='state', rc=0 if state['ok'] else 1))
        if not state['ok']:
            return result
        game = result['game'] = state['game']
    if _nothing_to_do(target, game, more, kit, None if device_dlc else pc_dlc, remote_dir, log, result, tar, send=known,
                      device_dlc=device_dlc):
        return result
    import tru_packages
    dlc = device_dlc
    if not dlc:
        if pc_dlc is None:
            log('no Xbox files: neither on this PC nor a folder on the device')
            return result
        sent = send_tools(target, remote_dir, tree, tar)
        if sent['rc'] != 0:
            log(sent['error'])
            return result
        try:                                           # before gigabytes are copied: install_on_device asks again and sends it
            exe_for_device(target, remote_dir, game, pc_game, more, log, pc_exe)
            update_for_device(tru_packages.holds(str(pc_dlc), tru_packages.TITLE_UPDATE), pc_tu, kit, more, tree, log)
            pc_dlc, only, own_tu = xbox_here(pc_dlc, pc_game, more, log)
            pc_tu = own_tu or pc_tu
        except CannotBuild as exc:
            return stop_before_copy(exc, log, result)
        log('the Xbox files of this PC -> %s:%s' % (target.host, dlc_dest))
        copied = copy_folder(target, pc_dlc, dlc_dest, tar=tar, log=log, why='copying the Xbox files', only=only)
        result['steps'].append(dict(step='send xbox files', rc=0 if copied['ok'] else 1))
        if not copied['ok']:
            return result
        dlc = dlc_dest
    done = install_on_device(target, game, dlc, kit, more, tree, dest, remote_dir, log=log, tar=tar, pc_game=pc_game, pc_exe=pc_exe,
                             pc_tu=pc_tu, tu_dest=dlc_dest)
    result['steps'] += done['steps']
    result['check'], result['ok'] = done['check'], done['ok']
    return result


# ------------------------------------------------------------------ without ssh: the manual way
def manual_lines(game: str | None = None) -> list[str]:
    """what to do by hand when the player does not allow ssh: where things go on a Steam Machine / Steam Deck"""
    game = game or '~/.local/share/Steam/steamapps/common/Tomb Raider Underworld'
    return [
        'No ssh to the device allowed: no remote copy, QuickCheck or build there. By hand:',
        '  1. Start the game once on the device (Steam), so that Proton makes its prefix, then close it.',
        '  2. Game folder on the device: %s (a library on an SD card: /run/media/<user>/<card>/steamapps/common/...).'
        % game,
        '  3. Proton prefix (registry, settings): <library>/steamapps/compatdata/8140/pfx',
        '  4. Save folder: <prefix>/drive_c/users/steamuser/Documents/Eidos/Tomb Raider - Underworld',
        '  5. Build here, then "python -I scripts/tru_platform.py build export --game <build> --out <folder>", carry the '
        'folder over (USB stick, network share) and on the device "build import <folder> --game <game folder> --apply".',
        '  6. A build or copy on the device: keep it awake (%s): touch it now and then or set sleep to never.'
        % tru_awake.SLEEP_CAUSE,
    ]


# ------------------------------------------------------------------ command line
COMMANDS = ('copy', 'quickcheck', 'state', 'finish', 'install', 'pc-copy')


def target_of(args: argparse.Namespace) -> Target:
    """the Target of the common options"""
    return Target(args.host, args.key, args.port, args.remote_python,
                  shlex.split(args.ssh, posix=False) if args.ssh else [])


def parser() -> argparse.ArgumentParser:
    """the command line"""
    ap = argparse.ArgumentParser(prog='tru_remote.py', description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--selftest', action='store_true')
    sub = ap.add_subparsers(dest='command')
    for name in COMMANDS:
        cmd = sub.add_parser(name)
        cmd.add_argument('--host', required=True, help='user@host of the device')
        cmd.add_argument('--key', help='ssh key file')
        cmd.add_argument('--port', type=int)
        cmd.add_argument('--ssh', help='ssh program (default: Windows OpenSSH, else ssh)')
        cmd.add_argument('--remote-python', help='Python on the device (default: python3; QuickCheck measure: the '
                                                 'installer venv, else python3)')
        cmd.add_argument('--stall-s', type=float, default=STALL_S)
        cmd.add_argument('--python-tar', action='store_true', help='send with Python tarfile instead of tar')
        cmd.add_argument('--json', action='store_true')
        cmd.add_argument('--out', help='write the result JSON here')
    copy = sub.choices['copy']
    copy.add_argument('--src', required=True)
    copy.add_argument('--dest', required=True, help='folder on the device (~/ = its home)')
    copy.add_argument('--rounds', type=int, default=3)
    qc = sub.choices['quickcheck']
    qc.add_argument('--remote-dir', default='~/trudlc_quickcheck')
    qc.add_argument('--skip-measure', action='store_true')
    qc.add_argument('--game', help='game folder on the device for its free space (default: the first one it finds)')
    state = sub.choices['state']
    state.add_argument('--game', help='game folder on the device (default: the one its setup check finds)')
    fin = sub.choices['finish']
    fin.add_argument('--src', required=True, help='the build export on the device (tru_platform.py build export, '
                                                  'copied there with "copy")')
    fin.add_argument('--game', required=True, help='game folder on the device')
    inst = sub.choices['install']
    inst.add_argument('--game', required=True, help='game folder on the device')
    inst.add_argument('--dlc', required=True, help='folder of the Xbox files on the device')
    inst.add_argument('--kit', type=Path, help='a kit of an older release here, copied to the device (default: the build plan of the port)')
    inst.add_argument('--pc-game', type=Path, help='the game folder of this PC (only read): its unlocked tru.exe goes over when the '
                                                   'device has none; Steam\'s is unlocked first with Steamless (downloaded '
                                                   'with -- --fetch-tools when it is missing)')
    inst.add_argument('--pc-exe', type=Path, help='an unlocked tru.exe on this PC outside --pc-game')
    inst.add_argument('--pc-tu', type=Path, help='TitleUpdate.000 (or its folder) on this PC: it goes over when --dlc on the device has none')
    inst.add_argument('--dest', default='~/trudlc_installer', help='the installer folder on the device')
    inst.add_argument('more', nargs='*', help='further install_dlc.py options after --')
    pcc = sub.choices['pc-copy']
    pcc.add_argument('--pc-game', required=True, help='the game folder of this PC (only read)')
    pcc.add_argument('--dlc', required=True, help='the Xbox files on this PC')
    pcc.add_argument('--kit', type=Path, help='a kit of an older release (default: the build plan of the port)')
    pcc.add_argument('--work', required=True, help='a folder here for the build, the export and the device state')
    pcc.add_argument('--game', help='game folder on the device (default: the one its setup check finds)')
    pcc.add_argument('--dest', help='where the build export goes on the device (default: next to the game folder there, '
                                    'else ~/trudlc_build)')
    pcc.add_argument('--keep-build', action='store_true', help='keep the build and the export here after a finished run')
    pcc.add_argument('more', nargs='*', help='further install_dlc.py options after --')
    manual = sub.add_parser('manual')
    manual.add_argument('--game')
    return ap


def main(argv: list[str] | None = None) -> int:
    """command line entry"""
    args = parser().parse_args(argv)
    if args.selftest:
        import tru_remote_selftest
        return tru_remote_selftest.run()
    if args.command == 'manual':
        print('\n'.join(manual_lines(args.game)))
        return 0
    if args.command not in COMMANDS:
        parser().print_help()
        return 2
    target = target_of(args)
    tar = None if args.python_tar else True
    if args.command in ('install', 'pc-copy') and args.kit is None:
        import tru_setup
        args.kit = tru_setup.default_kit()             # the build plan (is_kit: not sent), else a kit found near this folder
    if args.command == 'copy':
        result = copy_folder(target, Path(args.src), args.dest, args.rounds, tar, args.stall_s)
        code = 0 if result['ok'] else 1
    elif args.command == 'state':
        result = device_state(target, args.game, tar=tar)
        code = 0 if result['ok'] else 1
    elif args.command == 'finish':
        result = finish(target, args.src, args.game, tar=tar)
        code = 0 if result['ok'] else 1
    elif args.command == 'install':
        result = install_on_device(target, args.game, args.dlc, args.kit, args.more, dest=args.dest, tar=tar, pc_game=args.pc_game,
                                   pc_exe=args.pc_exe, pc_tu=args.pc_tu)
        code = 0 if result['ok'] else 1
    elif args.command == 'pc-copy':
        result = pc_copy_run(target, Path(args.pc_game), Path(args.dlc), args.kit, args.more, Path(args.work),
                             args.game, args.dest, tar=tar, keep_build=args.keep_build)
        code = 0 if result['ok'] else 1
    else:
        result = quickcheck(target, args.remote_dir, measure=not args.skip_measure, tar=tar,
                            python_measure=args.remote_python, game=args.game)
        print('\n'.join(render_quickcheck(result)))
        code = 0 if not (result.get('ssh') or {}).get('rc') and (result.get('copy') or {}).get('ok') else 1
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=1), encoding='utf-8')
    if args.json:
        print(json.dumps(result, indent=1))
    return code


if __name__ == '__main__':
    import run_log
    sys.exit(run_log.logged_main('tru_remote', main))
