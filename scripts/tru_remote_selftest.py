#!/usr/bin/env python3
"""Self test of tru_remote.py / tru_recv.py (python -I scripts/tru_remote.py --selftest): no network, no device. A fake
ssh program runs the remote shell line locally in a POSIX shell (bash; on Windows Git Bash, never WSL) and can break
the stream off after N bytes (network break) or stop reading (device asleep). Covered: the receiver (safe paths, partial
folder, md5 listing), a full copy with the system tar and with Python's tarfile, a second run that sends nothing, a
changed and a deleted file on the device sent again, a stream broken off mid-file (no half file in place, the report
names what is missing, the next run sends only that), recovery within one call (rounds), the stall watchdog, the
QuickCheck end to end (package, stream, copy + md5, encoder speed through tru_platform.py on the "device"), the inhibitor
warning of a device without systemd, the manual text. Without a POSIX shell the remote parts report SKIPPED.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import ipaddress
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tru_find  # noqa: E402
import tru_net as N  # noqa: E402
import tru_recv as R  # noqa: E402
import tru_remote as T  # noqa: E402

FAKE_SSH = '''import os, subprocess, sys, time
args = sys.argv[1:]
i = 0
while i < len(args) and args[i].startswith('-'):
    i += 2
remote = args[i + 1]
if os.environ.get('FAKE_SSH_PROCS') and ' processes ' in remote:
    print(os.environ['FAKE_SSH_PROCS'])
    sys.exit(0)
extract = '--extract' in remote
if extract and os.environ.get('FAKE_SSH_HANG'):
    time.sleep(120)
    sys.exit(255)
cut = int(os.environ.get('FAKE_SSH_CUT') or 0) if extract else 0
once = os.environ.get('FAKE_SSH_CUT_ONCE')
if cut and once and os.path.exists(once):
    cut = 0
child = subprocess.Popen([os.environ['FAKE_SSH_BASH'], '-c', remote], stdin=subprocess.PIPE)
sent, broke = 0, False
while True:
    data = sys.stdin.buffer.read(65536)
    if not data:
        break
    if cut and sent + len(data) > cut:
        child.stdin.write(data[:cut - sent])
        broke = True
        if once:
            open(once, 'w').close()
        break
    child.stdin.write(data)
    sent += len(data)
child.stdin.close()
rc = child.wait()
sys.exit(255 if broke else rc)
'''


class Checks:
    """counts checks and failures"""

    def __init__(self) -> None:
        self.count = 0
        self.fails: list[str] = []
        self.skipped: list[str] = []

    def ok(self, condition: bool, what: str) -> None:
        """one check"""
        self.count += 1
        if not condition:
            self.fails.append(what)
            print('  FAIL', what)


def find_bash() -> str | None:
    """a POSIX shell that runs Windows Python with Windows paths: Git Bash on Windows (never System32 = WSL)"""
    names = [os.environ.get('TRU_TEST_BASH')]
    if os.name == 'nt':
        names += [str(Path(os.environ.get('ProgramFiles', 'C:\\Program Files')) / 'Git' / 'bin' / 'bash.exe')]
    names.append(shutil.which('bash'))
    for name in names:
        if name and Path(name).is_file() and 'system32' not in name.lower():
            return name
    return None


def fill(folder: Path) -> None:
    """a small build: nested folders, an empty file, a 3 MB file, names with spaces"""
    files = {'mods/a.drm': b'a' * 1000, 'mods/sub dir/b.mul': os.urandom(3 * 1000 * 1000), 'mods/empty.raw': b'',
             'tru.exe': b'MZ' + os.urandom(5000), 'trudlcport_install.json': b'{"files": {}}'}
    for rel, data in files.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def quiet() -> tuple[list[str], Callable[[str], None]]:
    """a log that collects"""
    lines: list[str] = []
    return lines, lines.append


def test_receiver(tmp: Path, c: Checks) -> None:
    """safe names, the partial folder, a broken stream leaves no half file in place, md5 listing"""
    for name, good in (('mods/a.drm', True), ('../x', False), ('/abs', False), ('C:/x', False),
                       ('.trudlc_partial/x', False), ('./mods/./b', True)):
        c.ok((R.safe_rel(name) is not None) == good, 'safe name %s -> %s' % (name, R.safe_rel(name)))
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode='w') as tar:
        for name, size in (('one.bin', 2000), ('two.bin', 400000)):
            info = tarfile.TarInfo(name)
            info.size = size
            tar.addfile(info, io.BytesIO(b'x' * size))
    whole = data.getvalue()
    result = R.extract(str(tmp / 'full'), io.BytesIO(whole))
    c.ok(result['files'] == 2 and not result['error'], 'whole stream: 2 files (%s)' % result)
    result = R.extract(str(tmp / 'cut'), io.BytesIO(whole[:200000]))
    c.ok(result['error'] and result['files'] == 1, 'cut stream: error, 1 complete file (%s)' % result)
    c.ok((tmp / 'cut' / 'one.bin').is_file() and not (tmp / 'cut' / 'two.bin').exists(), 'no half file in place')
    c.ok((tmp / 'cut' / R.PARTIAL / 'two.bin').is_file(), 'the half file stays in the partial folder')
    c.ok(list(R.md5_tree(str(tmp / 'cut'))) == ['one.bin'], 'md5 listing leaves the partial folder out')
    names = R.md5_names(str(tmp / 'full'), ['ONE.bin', 'missing.bin'])
    c.ok(list(names) == ['ONE.bin'] and len(names['ONE.bin']) == 32, 'md5 of named files, any case: %s' % names)
    (tmp / 'cut' / 'keep.txt').write_text('x', encoding='ascii')
    (tmp / 'cut' / R.HELPER).mkdir()
    removed = R.cleanup(str(tmp / 'cut'))['removed']
    c.ok(len(removed) == 2 and not (tmp / 'cut' / R.PARTIAL).exists() and (tmp / 'cut' / 'one.bin').is_file()
         and (tmp / 'cut' / 'keep.txt').is_file(), 'cleanup: only the two working folders go (%s)' % removed)


def env(**values: str) -> Callable[[], None]:
    """set environment values, return the undo"""
    old = {k: os.environ.get(k) for k in values}
    os.environ.update(values)

    def undo() -> None:
        for key, value in old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    return undo


def test_copy(tmp: Path, c: Checks, target: T.Target) -> None:
    """copy, nothing again, changed / deleted again, network break + resume, rounds, Python sender, stall"""
    src = tmp / 'src'
    fill(src)
    source = T.manifest(src)
    dest = (tmp / 'device' / 'game build').as_posix()
    lines, log = quiet()
    report = T.copy_folder(target, src, dest, log=log)
    c.ok(report['ok'] and report['verified'] == 5 and report['sender'] == 'tar', 'copy with the system tar: %s' %
         lines[-1:])
    c.ok(R.md5_tree(dest) == source, 'the device folder = the source (md5 of every file)')
    c.ok(not (Path(dest) / R.PARTIAL).exists() and not (Path(dest) / R.HELPER).exists() and len(report['cleaned']) >= 1
         and any('working folders removed' in line for line in lines),
         'after md5 success: .trudlc_partial and .trudlc_recv removed, a log line says so (%s)' % report.get('cleaned'))
    c.ok(any('systemd-inhibit' in w for w in report['warnings']), 'no systemd on the "device": warning with the cause')
    report = T.copy_folder(target, src, dest, log=log)
    c.ok(report['ok'] and not report['rounds'], 'second run: nothing sent')
    (Path(dest) / 'mods' / 'a.drm').write_bytes(b'changed')
    (Path(dest) / 'tru.exe').unlink()
    report = T.copy_folder(target, src, dest, log=log)
    c.ok(report['ok'] and report['rounds'][0]['sent'] == 2, 'changed + deleted file: only these 2 sent')
    # network break in the middle of the 3 MB file, one round only
    broken = (tmp / 'device' / 'broken').as_posix()
    undo = env(FAKE_SSH_CUT=str(1500 * 1000))
    try:
        lines, log = quiet()
        report = T.copy_folder(target, src, broken, rounds=1, log=log)
    finally:
        undo()
    row = report['rounds'][0]
    c.ok(not report['ok'] and row['rc'] != 0 and report['missing'], 'break: reported (exit %s, missing %s)' % (
        row['rc'], report['missing']))
    there = R.md5_tree(broken) if Path(broken).is_dir() else {}
    c.ok(all(source[rel] == digest for rel, digest in there.items()) and len(there) < len(source),
         'break: every file in place is complete (%d of %d)' % (len(there), len(source)))
    c.ok(any((Path(broken) / R.PARTIAL).rglob('*.mul')), 'break: the half file waits in the partial folder')
    c.ok((Path(broken) / R.HELPER).is_dir() and 'cleaned' not in report, 'break: the working folders stay')
    c.ok(any('Run the same command again' in line for line in lines), 'break: the message says how to go on')
    report = T.copy_folder(target, src, broken, log=log)
    c.ok(report['ok'] and report['rounds'][0]['sent'] == len(report['missing'] or []) + len(
        [r for r in source if r not in there]), 'resume: only the missing files sent (%s)' % report['rounds'])
    # a break in round 1 is mended in round 2 of the same call
    mended = (tmp / 'device' / 'mended').as_posix()
    undo = env(FAKE_SSH_CUT=str(1500 * 1000), FAKE_SSH_CUT_ONCE=str(tmp / 'cut_once'))
    try:
        report = T.copy_folder(target, src, mended, rounds=3, log=log)
    finally:
        undo()
    c.ok(report['ok'] and len(report['rounds']) == 2 and report['rounds'][0]['rc'] != 0,
         'break in round 1, mended in round 2 (%s)' % [(r['rc'], r['sent']) for r in report['rounds']])
    report = T.copy_folder(target, src, (tmp / 'device' / 'py').as_posix(), tar=None, log=log)
    c.ok(report['ok'] and report['sender'] == 'python tarfile', 'Python tarfile sender')
    undo = env(FAKE_SSH_HANG='1')
    try:
        lines, log = quiet()
        report = T.copy_folder(target, src, (tmp / 'device' / 'hang').as_posix(), rounds=1, stall_s=3, log=log)
    finally:
        undo()
    c.ok(not report['ok'] and report['rounds'][0]['stalled'] and any('no byte moved' in line for line in lines),
         'device stops reading: the watchdog stops the copy and says so')


def test_copy_speed(c: Checks, target: T.Target) -> None:
    """the progress line of a copy: the speed since the last line, not the average (fast start, then slow)"""
    lines, log = quiet()
    stream = T.Stream(target, Path('.'), [], '', log=log, total=100 * 10 ** 6)

    def relay() -> None:
        """40 MB at once, then 1 MB every half second"""
        stream.sent = 40 * 10 ** 6
        for _ in range(10):
            time.sleep(0.5)
            stream.sent += 10 ** 6
    thread = threading.Thread(target=relay, daemon=True)
    thread.start()
    stalled = stream._watch(thread, [])
    found = [re.search(r'sent \d+ MB of 100 MB, ([\d.]+) MB/s \(average ([\d.]+)\)', line) for line in lines]
    c.ok(not stalled and len(found) >= 2 and all(found), 'copy speed: a line every %d s (%s)' % (T.PROGRESS_S, lines))
    now, average = (float(found[-1].group(1)), float(found[-1].group(2))) if found and found[-1] else (0, 0)
    c.ok(1 <= now <= 3.5 and average > 2 * now, 'copy speed: the speed now (%s), not the average (%s)' % (now, average))


def test_quickcheck(tmp: Path, c: Checks, target: T.Target) -> None:
    """QuickCheck end to end against the local "device" (this machine through the fake ssh)"""
    target.python = sys.executable.replace('\\', '/')
    lines, log = quiet()
    game = tmp / 'qc_game'
    (game / 'MOVIES').mkdir(parents=True, exist_ok=True)
    for name in ('Credits_DLC1.bik', 'credits_dlc2.BIK'):
        (game / 'MOVIES' / name).write_bytes(b'x')
    none = R.places(game.as_posix())['places'][0]
    (game / R.RECORD).write_text(json.dumps(dict(build='B1', time='T1', files=dict(a='1', b='2'))), encoding='utf-8')
    result = T.quickcheck(target, (tmp / 'qc').as_posix(), log=log, python_measure=target.python,
                          game=game.as_posix())
    c.ok(result.get('game_dir') == game.as_posix() and (result.get('game_free_mb') or 0) > 0 and
         result.get('game_credits') is True, 'QuickCheck: free space and credits at the game folder there (%s, %s MB, '
         'credits %s)' % (result.get('game_dir'), result.get('game_free_mb'), result.get('game_credits')))
    c.ok(none['record'] is None and result['places']['places'][0].get('record') == dict(build='B1', time='T1', files=2),
         'QuickCheck: the install record of the game folder there (%s)' % result['places']['places'][0].get('record'))
    gone = R.places((tmp / 'no_such' / 'game').as_posix())['places'][0]
    c.ok(not gone['exists'] and (gone['free_mb'] or 0) > 0 and gone['credits'] is False,
         'places: a missing game folder - free space of its nearest parent, nothing created (%s)' % gone)
    c.ok(not (tmp / 'no_such').exists(), 'places: reads only')
    c.ok(result['ssh']['rc'] == 0 and result['copy']['ok'] and result['copy']['verified'] == 202,
         'QuickCheck: package 202 files copied, md5 right (%s)' % result.get('copy'))
    c.ok(result['copy'].get('removed') and not list((tmp / 'qc').glob('run_*')), 'QuickCheck: its test package is removed there')
    c.ok((result['raw']['recv'] or {}).get('bytes', 0) > 20 * 1000 * 1000, 'QuickCheck: stream without writing')
    c.ok(result['raw']['large_mb_s'] and result['raw']['small_mb_s'], 'QuickCheck: network with large and with small files')
    c.ok(len(result['drives']) == 2 and result['drives'][0].get('write_mb_s') and result['drives'][0].get('small_mb_s')
         and result['drives'][1].get('same_as'), 'QuickCheck: drives of the work folder and the game (one drive here: '
         'measured once) (%s)' % result['drives'])
    c.ok(not [p for p in list(tmp.iterdir()) + list((tmp / 'qc').iterdir()) if p.name.startswith(R.SPEED_PREFIX)] and
         sorted(p.name for p in game.iterdir()) == ['MOVIES', R.RECORD], 'QuickCheck: no test folder left, the game folder untouched')
    c.ok(result['copy_mb_s'] and result['free_mb'], 'QuickCheck: copy speed and free space for place')
    bench = (result.get('hardware') or {}).get('bench') or {}
    c.ok(bench.get('backend') in ('native', 'numpy') and bench.get('load_s'),
         'QuickCheck: encoder speed measured on the device (%s)' % bench)
    text = T.render_quickcheck(result)
    c.ok(any('copy:' in line for line in text) and any('encoder:' in line for line in text), 'QuickCheck text')
    c.ok('verdict' in (result.get('network') or {}) and any('held up:' in line for line in text),
         'QuickCheck: network part and its line (%s)' % result.get('network'))
    c.ok(result['same']['text'] and any('same:' in line for line in text),
         'QuickCheck: same-result line (%s)' % result['same']['text'])
    info = dict(links=[dict(kind='wlan', state='up', wlan=dict(rx_bitrate='86.7 MBit/s')),
                       dict(kind='lan', state='down', speed=1000)])
    c.ok(T.link_text(info, 5.0) == 'WLAN connection 86.7 MBit/s, measured 5.0 MB/s = 40 Mbit/s',
         'WLAN: connection rate and measured speed: %s' % T.link_text(info, 5.0))
    failed = T.quickcheck(T.Target('nobody@nowhere', ssh=[sys.executable, '-c', 'import sys; sys.exit(255)']),
                          '/x', log=lambda line: None)
    c.ok(failed['ssh']['rc'] == 255 and 'copy' not in failed and 'ssh failed' in T.render_quickcheck(failed)[0],
         'no ssh: QuickCheck stops at once and says so')


def test_drives(tmp: Path, c: Checks) -> None:
    """the drive test: which drive, only its own files removed, a folder that is not there, what holds the copy up"""
    folder = tmp / 'drive'
    folder.mkdir(parents=True, exist_ok=True)
    own = folder / (R.SPEED_PREFIX + 'x')
    own.mkdir()
    for name in ('large.bin', 'keep.txt'):
        (own / name).write_bytes(b'x')
    R.remove_files(str(own), ['large.bin', 'small000.bin'])
    c.ok([p.name for p in own.iterdir()] == ['keep.txt'], 'drive test: removes its own names only, a folder with more stays')
    kinds = [R.drive_kind(*row) for row in (('mmcblk0', '', '/sys/devices/x/mmcblk0'), ('sda', 'SD/MMC CRW', '/sys/x/usb2/sda'),
                                           ('sdb', 'Stick', '/sys/x/usb2/sdb'), ('nvme0n1', 'P5', '/sys/x/nvme0n1'),
                                           ('loop0', '', '/sys/x/loop0'))]
    c.ok(kinds == ['card', 'card', 'usb', 'internal', None], 'drive test: SD card (slot, USB reader), USB, internal: %s' % kinds)
    gone = R.drive_speeds([(tmp / 'not there').as_posix()])['drives'][0]
    c.ok('error' in gone and not (tmp / 'not there').exists(), 'drive test: a missing folder is said, not made (%s)' % gone)
    said = [N.slow_drive([dict(write_mb_s=one), dict(write_mb_s=two)], 11.0) for one, two in ((900, 85), (900, 6), (5, 85), (6, 6))]
    c.ok([row and row['code'] for row in said] == [None, 'game_drive', 'work_drive', 'game_drive'] and
         N.slow_drive([dict(error='x')], 11.0) is None and N.slow_drive([], 11.0) is None, 'drive test: slower than the network: %s'
         % said)
    lan = dict(name='e', kind='lan', speed=100)
    c.ok(N.verdict(lan, lan, 11.0, 10.0, [dict(write_mb_s=6.0)])['code'] == 'work_drive' and
         N.verdict(lan, lan, 11.0, 10.0, [dict(write_mb_s=85.0)])['code'] == 'both_ports', 'verdict: drives before cables')


def test_network(tmp: Path, c: Checks) -> None:
    """both ends of the connection from stand-ins (made-up addresses of the range for documentation, RFC 5737): the
    interface that holds the address of the ssh connection, the adapter here with the address the device sees, and the
    verdict where the copy is held up"""
    pc, device, other, nobody = (str(ipaddress.IPv4Address(bytes((192, 0, 2, last)))) for last in (5, 7, 8, 99))
    text = '2: eth0    inet %s/24 brd x scope global eth0\n3: wlan0    inet %s/24 scope global wlan0\n' % (device, other)
    c.ok([R.interface_of(a, text) for a in (device, '::ffff:' + device, other + '%wlan0', nobody)] ==
         ['eth0', 'eth0', 'wlan0', None], 'device: interface of the ssh connection from "ip -o addr"')
    for name, state, speed in (('eth0', 'up', '100'), ('wlan0', 'down', '-1'), ('lo', 'unknown', '')):
        (tmp / 'net' / name).mkdir(parents=True)
        (tmp / 'net' / name / 'operstate').write_text(state + '\n', encoding='ascii')
        (tmp / 'net' / name / 'speed').write_text(speed + '\n', encoding='ascii')
    real_run, undo = R.run, env(SSH_CONNECTION='%s 50000 %s 22' % (pc, device))
    try:
        R.run = lambda cmd, timeout=20: (0, text)
        found = R.ssh_link(str(tmp / 'net'))
        R.run = lambda cmd, timeout=20: (99, 'no ip program')
        plain = R.ssh_link(str(tmp / 'net'))
    finally:
        undo()
        R.run = real_run
    c.ok(found == plain and found['client'] == pc and found['link']['name'] == 'eth0'
         and found['link']['speed'] == 100, 'device: name and speed from /sys/class/net, also without "ip": %s' % found)
    adapters = [dict(name='Ethernet', kind='lan', speed=1000, addresses=['', pc]),
                dict(name='VPN', kind='other', speed=None, addresses=[other])]
    c.ok(N.adapter_with(pc, adapters) == dict(name='Ethernet', kind='lan', speed=1000)
         and N.adapter_with(nobody, adapters) is None and 'error' in N.pc_link(None),
         'this PC: the adapter with the address the device sees, none for an unknown one')
    if os.name == 'nt':
        real = N.windows_adapters()
        c.ok(all(a['name'] and a['kind'] in ('lan', 'wlan', 'other') for a in real) and
             any(N.adapter_with(own, real) == {k: v for k, v in a.items() if k != 'addresses'}
                 for a in real for own in a['addresses']), 'this PC: adapters read (%d up)' % len(real))
    lan = {speed: dict(name='e', kind='lan', speed=speed) for speed in (100, 1000, 2500)}
    wlan = dict(name='w', kind='wlan', speed=None, wlan=dict(rx_bitrate='866.7 MBit/s 80MHz', signal='-52 dBm', freq='5180'))
    rows = (('between', lan[1000], lan[1000], 10.8, 10.7), ('device_port', lan[1000], lan[100], 10.9, 10.8),
            ('pc_port', lan[100], lan[1000], 10.9, 10.8), ('both_ports', lan[100], lan[100], 10.9, 10.8),
            ('full', lan[2500], lan[1000], 109, 100), ('storage', lan[1000], lan[1000], 109, 40),
            ('slower', lan[1000], lan[1000], 60, 55), ('slower', lan[1000], lan[100], 4, 4),
            ('wlan', lan[1000], wlan, 40, 38), ('unknown', dict(error='x'), lan[1000], 10.8, 10.7))
    for code, here, there, stream, copy in rows:
        said = N.verdict(here, there, stream, copy)
        line = N.VERDICT_TEXTS[said['code']].format(*said['args'])
        c.ok(said['code'] == code, 'verdict %s expected: %s' % (code, line))
    c.ok(N.end_text(wlan) == '"w" WLAN 866.7 Mbit/s, -52 dBm, 5180 MHz', 'WLAN end: %s' % N.end_text(wlan))
    real_link, N.pc_link = N.pc_link, lambda client: lan[1000]
    try:
        both = N.connection(dict(ssh_link=found), 10.9, 10.8)
        old = N.connection({}, 10.9, 10.8)
    finally:
        N.pc_link = real_link
    c.ok(both['verdict']['code'] == 'device_port' and both['device']['name'] == 'eth0'
         and old['verdict']['code'] == 'unknown' and len(N.connection_lines(old)) == 3,
         'connection of a QuickCheck: %s / an old receiver: unknown' % N.connection_lines(both))


def test_same_result(c: Checks) -> None:
    """same-result verdict from two probes (values as measured 20.12.2026 on the PC and the Steam Machine)"""
    pc = dict(zlib=dict(version='1.3.1.zlib-ng', packed_md5='01571df0'),
              ffmpeg=dict(found=True, version='ffmpeg version 9.1', xma1=True))
    machine = dict(zlib=dict(version='1.3.2', packed_md5='f7c587fa'),
                   ffmpeg=dict(found=True, version='ffmpeg version n8.1.2', xma1=True))
    same = T.same_result(pc, pc)
    c.ok(same['bytes'] and same['audio'] and 'DRM bytes the same' in same['text'], 'same probes: same bytes and audio')
    other = T.same_result(pc, machine)
    c.ok(other['bytes'] is False and other['audio'] is False and 'same content' in other['text'] and
         'not audible' in other['text'], 'PC vs Machine: other packing, same content, audio not audible: %s'
         % other['text'])
    no_ff = T.same_result(pc, dict(zlib=pc['zlib'], ffmpeg=dict(found=False)))
    c.ok(no_ff['audio'] is False and 'cannot build the audio' in no_ff['text'], 'device without ffmpeg: said so')
    c.ok(T.same_result(pc, None)['bytes'] is None, 'old receiver without the probe: not measured')
    probe = T.tru_recv.same_probe()
    c.ok(len(probe['zlib']['packed_md5']) == 32 and probe['zlib']['packed_md5'] == T.tru_recv.same_probe()['zlib'][
        'packed_md5'], 'zlib probe repeatable on one device (%s)' % probe['zlib'])


def fake_ffmpeg(folder: Path, name: str, decoders: tuple[str, ...]) -> Path:
    """an ffmpeg stand-in that prints a version line and these decoders (cmd file on Windows, sh elsewhere)"""
    if os.name == 'nt':
        path = folder / ('ffmpeg_%s.cmd' % name)
        lines = ''.join('echo  A....D %s  XMA\n' % d for d in decoders)
        path.write_text('@echo off\nif "%%2"=="-version" (echo ffmpeg version 9\n exit /b 0)\n%s' % lines, encoding='ascii')
        return path
    path = folder / ('ffmpeg_%s' % name)
    lines = '; '.join('echo " A....D %s  XMA"' % d for d in decoders)
    path.write_text('#!/bin/sh\ncase "$2" in -version) echo "ffmpeg version 9";; *) %s;; esac\n' % lines, encoding='ascii')
    path.chmod(0o755)
    return path


def test_xma_rule(tmp: Path, c: Checks) -> None:
    """one XMA decoder rule (xma1, tru_find.XMA_DECODERS): the QuickCheck probe on the device (tru_recv.ffmpeg_probe),
    the setup check (tru_find.ffmpeg) and the build's own stop (tools/audio_fill.ffmpeg_ok) agree for an ffmpeg with
    both, only xma1 and only xma2"""
    import tru_find
    c.ok(tru_find.XMA_DECODERS == ('xma1',), 'the decoder the build needs: %s' % (tru_find.XMA_DECODERS,))
    audio_fill = None
    try:
        sys.path.insert(0, str(HERE.parent / 'tools'))
        import audio_fill
    except ImportError:
        print('  (numpy missing: tools/audio_fill.ffmpeg_ok not compared)')
    finally:
        sys.path.pop(0)
    old = os.environ.get('TRU_FFMPEG')
    try:
        for name, decoders, want in (('both', ('xma1', 'xma2'), True), ('xma1', ('xma1',), True),
                                     ('xma2', ('xma2',), False)):
            fake = fake_ffmpeg(tmp, name, decoders)
            os.environ['TRU_FFMPEG'] = str(fake)
            answers = dict(quickcheck=R.ffmpeg_probe().get('xma1'), check=tru_find.ffmpeg(str(fake))[2])
            if audio_fill is not None:
                saved = audio_fill.AP.FFMPEG
                audio_fill.AP.FFMPEG = str(fake)
                answers['build'] = audio_fill.ffmpeg_ok()[0]
                audio_fill.AP.FFMPEG = saved
            c.ok(set(answers.values()) == {want}, 'ffmpeg with %s: all say %s (%s)' % (name, want, answers))
    finally:
        if old is None:
            os.environ.pop('TRU_FFMPEG', None)
        else:
            os.environ['TRU_FFMPEG'] = old


def write_files(folder: Path, files: dict[str, bytes]) -> None:
    """files below folder"""
    for rel, data in files.items():
        path = folder / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)


def fake_games(tmp: Path) -> tuple[Path, Path]:
    """a finished PC build (new tru.exe, mods/, install record) and the device's game folder (old tru.exe, a
    ModLoader binkw32.dll + ModLoader.asi, no mods/); no game data, made-up bytes"""
    pc, device = tmp / 'pc game', tmp / 'device game'
    base = {'bigfile.000': b'big', 'patch.000': b'patch'}
    mods = {'mods/a.drm': b'a' * 3000, 'mods/sub dir/b.mul': b'b' * 70000}
    new_exe = b'MZ new build' + b'\0' * 2000
    record = dict(build='selftest-1', files={rel[5:]: hashlib.md5(data).hexdigest() for rel, data in mods.items()},
                  extra={'tru.exe': hashlib.md5(new_exe).hexdigest()})
    write_files(pc, dict(base, **mods, **{'tru.exe': new_exe,
                                          'trudlcport_install.json': json.dumps(record).encode('utf-8')}))
    write_files(device, dict(base, **{'tru.exe': b'MZ steam' + b'\0' * 1000, 'binkw32.dll': b'proxy dll',
                                      'ModLoader.asi': b'loader'}))
    return pc, device


def test_device(tmp: Path, c: Checks, target: T.Target) -> None:
    """the device side run from here: state (setup check + md5 of tru.exe / binkw32.dll / ModLoader.asi there), the
    finish of a PC build (not running, import plan, import with the replaced files kept, setup check), a second finish
    (nothing to replace), a running game stops it before anything changes, the watchdog lines of remote_run"""
    import tru_platform
    pc, device = fake_games(tmp)
    tools = (tmp / 'tools').as_posix()
    lines, log = quiet()
    state = T.device_state(target, device.as_posix(), tools, log=log)
    want = {name: hashlib.md5((device / name).read_bytes()).hexdigest() for name in T.TARGET_NAMES}
    c.ok(state['ok'] and state['schema'] == 'tru_remote_state/1' and state['files'] == want,
         'state: setup check ran on the "device", md5 of the 3 target files (%s / %s)' % (state['files'], state['error']))
    c.ok(any('installer scripts sent' in line for line in lines) and any('tru.exe' in line for line in lines),
         'state: log lines (%s)' % lines[-3:])
    rc, out = tru_platform.build_export(pc, tmp / 'export')
    c.ok(rc == 0, 'build export of the fake PC build: %s' % out)
    remote_export = (tmp / 'device home' / 'trudlc_build').as_posix()
    c.ok(T.copy_folder(target, tmp / 'export', remote_export, log=log)['ok'], 'export copied to the "device"')
    old_exe = (device / 'tru.exe').read_bytes()
    lines, log = quiet()
    result = T.finish(target, remote_export, device.as_posix(), tools, log=log, send=False)
    steps = [(s['step'], s['rc']) for s in result['steps']]
    c.ok(result['ok'] and steps == [('not running', 0), ('import plan', 0), ('import', 0), ('check', 0)],
         'finish: not running, plan, import, check (%s; %s)' % (steps, lines[-4:]))
    c.ok((device / 'tru.exe').read_bytes() == (pc / 'tru.exe').read_bytes() and (device / 'mods' / 'sub dir' /
         'b.mul').is_file(), 'finish: the build is in the device game folder')
    kept = [p for p in device.iterdir() if p.name.startswith('tru.exe.before_trudlcport_build_')]
    c.ok(len(kept) == 1 and kept[0].read_bytes() == old_exe, 'finish: the replaced tru.exe is kept (%s)' % kept)
    check = result['check'] or {}
    c.ok(check.get('record_build') == 'selftest-1' and check.get('record_ok') == check.get('record_files') == 3,
         'finish: setup check there reads the install record, 3 of 3 files right (%s)' % check)
    c.ok(any('device: replace' in line or 'device: new' in line for line in lines) and
         any('INSTALLED' in line for line in lines), 'finish: the device output is in the log, live')
    result = T.finish(target, remote_export, device.as_posix(), tools, log=log, send=False)
    c.ok(result['ok'] and len([p for p in device.iterdir() if '.before_trudlcport_build_' in p.name]) == 1,
         'finish again: nothing to replace, no new backup')
    before = T.manifest(device)
    procs = json.dumps([dict(pid=4711, name='tru.exe', path=(device / 'tru.exe').as_posix(), under_game=True)])
    undo = env(FAKE_SSH_PROCS=procs)
    try:
        lines, log = quiet()
        result = T.finish(target, remote_export, device.as_posix(), tools, log=log, send=False)
    finally:
        undo()
    c.ok(not result['ok'] and result['steps'] == [dict(step='not running', rc=3)] and T.manifest(device) == before and
         any('the game runs there (PID 4711)' in line for line in lines),
         'game running on the device: stops before anything changes (%s)' % lines[-1:])
    lines, log = quiet()
    lost = T.pc_copy_run(target, pc, tmp / 'xbox', tmp / 'kit', [], tmp / 'lost_work', (tmp / 'no such game').as_posix(), log=log,
                         build=lambda command: 1 / 0, remote_dir=tools)
    c.ok(not lost['ok'] and lost['steps'] == [dict(step='state', rc=1)] and any('nothing was built or changed' in x for x in lines),
         'the game folder given is not there on the device: stops before the build (%s)' % lines[-1:])
    test_pc_copy(tmp / 'flow', c, target)
    test_remote_run(tmp, c, target)


def test_pc_copy(tmp: Path, c: Checks, target: T.Target) -> None:
    """pc_copy_run in one go with a stand-in build (copies the fake PC build into --out): the device state is written
    and handed to build-copy, export, copy, finish; a failed build sends nothing"""
    pc, device = fake_games(tmp)
    seen: list[list[str]] = []

    def build(command: list[str]) -> int:
        """the stand-in of tru_setup.py build-copy"""
        seen.append(command)
        shutil.copytree(pc, Path(command[command.index('--out') + 1]))
        return 0
    lines, log = quiet()
    work = tmp / 'work'
    result = T.pc_copy_run(target, pc, tmp / 'xbox', tmp / 'kit', ['--lang', 'en'], work, device.as_posix(),
                           (tmp / 'device home' / 'trudlc_build').as_posix(), log=log, build=build,
                           remote_dir=(tmp / 'tools').as_posix())
    steps = [s['step'] for s in result['steps']]
    c.ok(result['ok'] and steps == ['state', 'build', 'export', 'copy', 'not running', 'import plan', 'import', 'check'],
         'pc-copy in one go: %s (%s)' % (steps, lines[-3:]))
    state = json.loads((work / 'device_state.json').read_text(encoding='utf-8'))
    command = seen[0] if seen else []
    c.ok(state['files'].get('tru.exe') and '--target-state' in command and command[command.index('--target-state') + 1]
         == str(work / 'device_state.json') and command[-2:] == ['--lang', 'en'] and 'build-copy' in command,
         'pc-copy: build-copy gets the measured device state and the options (%s)' % command[-6:])
    c.ok((device / 'tru.exe').read_bytes() == (pc / 'tru.exe').read_bytes(), 'pc-copy: the build is on the "device"')
    c.ok([line[:5] for line in lines if line.startswith('[')] == ['[%d/5]' % n for n in range(1, 6)],
         'pc-copy: the 5 numbered step lines in the log')
    upload = tmp / 'device home' / 'trudlc_build'
    c.ok(not upload.exists() and (result.get('upload_removed') or {}).get('removed') and
         any('upload folder' in line and 'removed after the import' in line for line in lines) and
         (result.get('upload') or {}).get('owned'),
         'pc-copy: the upload folder it marked is removed after the import and its md5 check (%s)' % (
             [line for line in lines if 'upload folder' in line]))
    gone = result.get('pc_removed') or {}
    c.ok(gone.get('build', {}).get('removed') and gone.get('export', {}).get('removed') and
         [p.name for p in work.iterdir()] == ['device_state.json'] and
         sum('this PC: ' in line and 'removed after the finished install' in line for line in lines) == 2,
         'pc-copy: build and export of this run are removed from this PC, the device state stays (%s)' % gone)
    lines, log = quiet()
    result = T.pc_copy_run(target, pc, tmp / 'xbox', tmp / 'kit', [], tmp / 'work_keep', device.as_posix(),
                           upload.as_posix(), log=log, build=build, remote_dir=(tmp / 'tools').as_posix(),
                           keep_build=True)
    c.ok(result['ok'] and 'pc_removed' not in result and (tmp / 'work_keep' / 'build').is_dir() and
         len(list((tmp / 'work_keep').glob('export_*'))) == 1, 'pc-copy --keep-build: build and export stay')
    _pc_copy_beside(tmp / 'beside', c, target, build)
    before = T.manifest(device)
    lines, log = quiet()
    result = T.pc_copy_run(target, pc, tmp / 'xbox', tmp / 'kit', [], tmp / 'work2', device.as_posix(),
                           (tmp / 'device home' / 'b2').as_posix(), log=log, build=lambda command: 1,
                           remote_dir=(tmp / 'tools').as_posix())
    c.ok(not result['ok'] and result['steps'][-1] == dict(step='build', rc=1) and T.manifest(device) == before and
         not (tmp / 'device home' / 'b2').exists(), 'pc-copy: build failed -> nothing sent, the device unchanged')
    procs = json.dumps([dict(pid=4712, name='tru.exe', path=(device / 'tru.exe').as_posix(), under_game=True)])
    undo = env(FAKE_SSH_PROCS=procs)
    try:
        lines, log = quiet()
        result = T.pc_copy_run(target, pc, tmp / 'xbox', tmp / 'kit', [], tmp / 'work3', device.as_posix(),
                               upload.as_posix(), log=log, build=build, remote_dir=(tmp / 'tools').as_posix())
    finally:
        undo()
    c.ok(not result['ok'] and upload.is_dir() and (upload / R.UPLOAD_MARK).is_file() and
         'upload_removed' not in result and any('stays there' in line and 'upload folder' in line for line in lines),
         'pc-copy: the import did not run (game running there) -> the upload folder stays for the next run (%s)' % (
             [line for line in lines if 'upload folder' in line]))
    c.ok((tmp / 'work3' / 'build' / 'tru.exe').is_file() and len(list((tmp / 'work3').glob('export_*'))) == 1 and
         'pc_removed' not in result and any('the build and the export stay in' in line for line in lines),
         'pc-copy: a run that stopped keeps build and export on this PC (%s)' % lines[-1:])


def test_own_exe(tmp: Path, c: Checks, target: T.Target) -> None:
    """the player's own exe goes to the device, so that an update there alone finds what the port's tru.exe is made from:
    with a build of this PC, and before the device builds itself; never over a file there, never when it has one"""
    import tru_setup
    own = b'MZ stand-in of the unlocked exe' * 50
    real, tru_setup.accepted_originals = tru_setup.accepted_originals, lambda: ['0' * 32, hashlib.md5(own).hexdigest()]
    tools = (tmp / 'tools').as_posix()
    try:
        pc, device = fake_games(tmp / 'copied')
        write_files(pc, {'tru.exe.unpacked.exe': own})
        lines, log = quiet()
        result = T.pc_copy_run(target, pc, tmp / 'xbox', None, [], tmp / 'work', device.as_posix(), log=log, remote_dir=tools,
                               build=lambda command: shutil.copytree(pc, command[command.index('--out') + 1]) and 0)
        c.ok(result['ok'] and (device / tru_setup.OWN_EXE).read_bytes() == own, 'own exe: comes with the build of this PC (%s)' % lines[-3:])
        c.ok(result['check']['record_files'] == 3, 'own exe: not a file of the install record')
        pc, device = fake_games(tmp / 'built')
        lines, log = quiet()
        c.ok(T.exe_for_device(target, tools, device.as_posix(), pc, [], log) is None and 'none on this PC' in lines[-1],
             'own exe: this PC has none and the device no Steam original: said so, the install there decides (%s)' % lines)
        write_files(pc, {'some name.unpacked.exe': own})
        before = T.manifest(device)
        found = T.exe_for_device(target, tools, device.as_posix(), pc, [], log)
        c.ok(found == pc / 'some name.unpacked.exe' and T.manifest(device) == before, 'own exe: found by its md5 (%s)' % found)
        code = T.send_own_exe(target, tools, device.as_posix(), found, log)
        after = T.manifest(device)
        c.ok(code == 0 and after.pop(tru_setup.OWN_EXE) == hashlib.md5(own).hexdigest() and after == before,
             'own exe: written on the device, nothing else changed (%s)' % lines[-1:])
        c.ok(T.exe_for_device(target, tools, device.as_posix(), pc, [], log) is None, 'own exe: there already, not sent again')
        (device / tru_setup.OWN_EXE).write_bytes(b'another file')
        code = T.send_own_exe(target, tools, device.as_posix(), found, log)
        c.ok(code == 1 and (device / tru_setup.OWN_EXE).read_bytes() == b'another file' and 'cannot be written' in lines[-1],
             'own exe: never over another file (%s)' % lines[-1:])
        broken = R.take_exe(str(pc), ['1' * 32], 'x.exe', '1' * 32, b'half')
        c.ok(not broken['written'] and not (pc / 'x.exe').exists(), 'own exe: a broken transfer leaves no file (%s)' % broken)
    finally:
        tru_setup.accepted_originals = real
    c.ok(not [rel for rel in T.installer_files() if rel.lower().endswith('.exe')], 'own exe: none among the files of the installer')
    test_unlock_for_device(tmp / 'unlock', c, target)
    test_update_for_device(tmp / 'update', c, target)


def test_unlock_for_device(tmp: Path, c: Checks, target: T.Target) -> None:
    """a new player: this PC and the device have only the Steam tru.exe, the device builds itself. This PC unlocks a copy
    (stand-ins of Steamless and install.sh) and sends it; where it cannot, the run stops before anything is copied"""
    import tru_run_steps
    import tru_setup
    import tru_tools
    import tru_tools_selftest as tools_test
    finished, _device = fake_games(tmp / 'made')
    kit, tree, xbox = tmp / 'kit', tmp / 'tree', tmp / 'xbox here'
    shutil.copytree(finished / 'mods', kit / 'mods')
    for name in ('tru.exe', 'trudlcport_install.json'):
        shutil.copy2(finished / name, kit / name)
    write_files(tree, {rel: (HERE.parent / rel).read_bytes() for rel in T.DEVICE_BUNDLE if (HERE.parent / rel).is_file()})
    write_files(tree, {'install.sh': b'while [ $# -gt 0 ]; do case "$1" in --game) G="$2"; shift;; --kit) K="$2"; shift;; esac; shift; done\n'
                                     b'[ -f "$G/tru.exe.unpacked.exe" ] || { echo "no unlocked tru.exe"; exit 1; }\ncp -R "$K"/. "$G"/\n'})
    write_files(xbox, {'pack10.000': b'made-up pack'})
    steam, unlocked = tools_test.STEAM, tools_test.UNLOCKED
    md5 = {name: hashlib.md5(data).hexdigest() for name, data in (('STEAM_MD5', steam), ('UNLOCKED_MD5', unlocked))}
    real_unlocked, steamless = tru_tools.unlocked, tmp / 'steamless' / 'Steamless.CLI.exe'
    seen: list = []

    def run(name: str, more: list[str], system: str = 'windows', found: bool = True, pc: bool = True, old_exe: bytes = steam, **given: Path) -> tuple:
        """(result, the log, this PC's game folder unchanged, what is on the device beside the scripts) of one run"""
        folder = tmp / name
        here, device, home = folder / 'pc game', folder / 'device game', folder / 'home'
        write_files(here, {'tru.exe': steam, 'bigfile.000': b'big', 'patch.000': b'patch'})
        write_files(device, {'tru.exe': old_exe, 'bigfile.000': b'big', 'patch.000': b'patch', 'binkw32.dll': b'proxy dll', 'ModLoader.asi': b'x'})
        before, (lines, log) = T.manifest(here), quiet()
        with tru_find.test_lock(folder / 'tools here'), \
                tools_test.replaced(tru_find, platform_key=lambda *_a: system, steamless=lambda *_a: str(steamless) if found else None), \
                tools_test.replaced(tru_setup, accepted_originals=lambda: [md5['UNLOCKED_MD5']]), \
                tools_test.replaced(tru_tools, unlocked=lambda *a: real_unlocked(*a, tools_test.fake_steamless(unlocked, seen)), **md5):
            result = T.device_run(target, xbox, None, device.as_posix(), kit, more, log=log, dlc_dest=(home / 'xbox').as_posix(), tree=tree,
                                  dest=(home / 'installer').as_posix(), remote_dir=(folder / 'scripts').as_posix(), pc_game=here if pc else None, **given)
        copied = sorted(p.name for p in home.iterdir()) if home.is_dir() else []
        return result, lines, T.manifest(here) == before, copied, device
    result, lines, kept, copied, device = run('works', ['--fetch-tools'])
    steps = [(s['step'], s['rc']) for s in result['steps']]
    c.ok(result['ok'] and steps == [('send xbox files', 0), ('not running', 0), ('send own exe', 0), ('send installer', 0), ('send kit', 0),
                                    ('install', 0), ('check', 0)], 'unlock: this PC unlocks and sends, the device builds: %s (%s)' % (steps, lines[-3:]))
    own = device / tru_setup.OWN_EXE
    c.ok(kept and own.is_file() and own.read_bytes() == unlocked and len(seen) == 1 and (device / 'tru.exe.unpacked.exe') == own,
         'unlock: the unlocked copy is on the device, the game folder of this PC as before, Steamless ran once (%d)' % len(seen))
    window = tru_run_steps.run_steps('device')
    for line in lines:
        window.feed(line)
    states = {row['code']: row['state'] for row in window.rows()}
    c.ok(any(line.startswith('this PC: ') for line in lines) and states['xbox'] == states['send'] == tru_run_steps.DONE,
         'unlock: its lines skip no step of the window (%s)' % states)
    for name, options in (('forbidden', dict(more=[], found=False)), ('linux', dict(more=['--fetch-tools'], system='linux', found=False)),
                          ('no game', dict(more=['--fetch-tools'], pc=False))):
        result, lines, kept, copied, device = run(name, **options)
        c.ok(not result['ok'] and [(s['step'], s['rc']) for s in result['steps']] == [('own exe', 1)] and not copied and kept and
             not (device / tru_setup.OWN_EXE).exists(), 'unlock, %s: stopped before anything is copied (%s, %s)' % (name, result['steps'], copied))
        c.ok(tru_run_steps.reason(lines)[0] == 'unlock' and 'nothing was copied or built' in lines[-1],
             'unlock, %s: the last line says why (%s)' % (name, lines[-1]))
    write_files(tmp, {'else/own.exe': unlocked})
    result, lines, kept, copied, device = run('named file', [], found=False, pc_exe=tmp / 'else' / 'own.exe')
    c.ok(result['ok'] and (device / tru_setup.OWN_EXE).read_bytes() == unlocked, 'unlock: an unlocked exe named by the player is sent, wherever it '
         'lies (%s)' % lines[-1:])
    for name, options in (('another exe', dict(more=[], found=False, old_exe=b'MZ an exe of the port')), ('without exe', dict(more=['--no-exe'], found=False))):
        result, lines, kept, copied, device = run(name, **options)
        c.ok([s['step'] for s in result['steps']][:3] == ['send xbox files', 'not running', 'send installer'] and copied == ['installer', 'xbox'],
             'unlock, %s: the install on the device decides, as before (%s)' % (name, result['steps']))


def test_xbox_packages(tmp: Path, c: Checks, target: T.Target, tree: Path, plan: Path) -> None:
    """a device that builds itself and Xbox files that are still in their packages: the ones of this PC are taken out here and only the needed
    files go over; a package that cannot be used stops before anything is copied; the ones on the device are seen there"""
    import tru_run_steps
    from tru_packages_selftest import make_package
    name, xbox = 'TitleUpdate.000', tmp / 'content'
    title = xbox / '0000000000000000' / '534307EC'
    folders = {'pack10.000': title / '00000002', name: title / '000B0000'}
    for number, (file_name, folder) in enumerate(folders.items()):
        folder.mkdir(parents=True)
        make_package(folder / ('P%d' % number), [('spa.bin', b'x'), (file_name, file_name.encode() * 50)], kind=0xB0000 if number else 2)
    write_files(xbox, {'another game/big.bin': b'not for the device'})

    def run(case: str, pc: Path | None, there: Path | None, given: Path | None = None) -> tuple:
        """(steps, the log, the files on the device)"""
        _pc, device = fake_games(tmp / case)
        home, (lines, log) = tmp / case / 'home', quiet()
        result = T.device_run(target, pc, there.as_posix() if there else None, device.as_posix(), plan, ['--no-exe'], log=log,
                              dlc_dest=(home / 'xbox').as_posix(), tree=tree, dest=(home / 'installer').as_posix(),
                              remote_dir=(tmp / case / 'scripts').as_posix(), pc_tu=given)
        sent = sorted(p.name for p in (home / 'xbox').rglob('*') if p.is_file()) if home.is_dir() else []
        return {s['step']: s['rc'] for s in result['steps']}, lines, sent
    for case, folder in (('content', xbox), ('deeper', title / '00000002')):
        steps, lines, sent = run(case, folder, None)
        c.ok(steps.get('install') == 0 and sent == ['TitleUpdate.000', 'pack10.000'] and any('--xbox-tu' in x for x in lines) is False,
             'packages of this PC, %s folder: only the needed files go over (%s, %s)' % (case, steps, sent))
    c.ok((xbox / 'trudlcport_xbox_files' / 'pack10.000').read_bytes() == b'pack10.000' * 50, 'the files are taken out beside the packages')
    write_files(tmp / 'plain', {'pack10.000': b'made-up pack'})
    steps, lines, sent = run('update', tmp / 'plain', None, title / '000B0000' / 'P1')
    c.ok(steps.get('title update') == 0 and steps.get('install') == 0 and sent == ['TitleUpdate.000', 'pack10.000'], 'the title update named as a package: %s %s' % (steps, sent))
    steps, lines, sent = run('there', None, title / '00000002')
    c.ok('title update' not in steps and not sent, 'packages on the device: the title update in its own folder is seen (%s)' % steps)
    shutil.copytree(title, tmp / 'cut' / '534307EC')
    os.truncate(tmp / 'cut' / '534307EC' / '00000002' / 'P0', 50000)
    steps, lines, sent = run('stopped', tmp / 'cut', None)
    c.ok('install' not in steps and not sent and tru_run_steps.reason(lines)[0] == 'package', 'a package that is cut off: a stop before the copy (%s, %s)' % (steps, lines[-1:]))


def test_update_for_device(tmp: Path, c: Checks, target: T.Target) -> None:
    """the device builds itself with the build plan, which needs the title update: the one of this PC goes with it when the Xbox
    files the device uses have none; without one anywhere the run stops before anything is copied. install.sh is a stand-in
    that only looks for the file"""
    import tru_run_steps
    plan = HERE.parent / 'docs' / 'data' / 'install_plan'
    if not plan.is_dir():
        print('  (no build plan in this checkout: the title update for a device not tested)')
        return
    tree, name, data = tmp / 'tree', 'TitleUpdate.000', b'made-up title update'
    write_files(tree, {rel: (HERE.parent / rel).read_bytes() for rel in T.DEVICE_BUNDLE if (HERE.parent / rel).is_file()})
    write_files(tree, {'install.sh': b'while [ $# -gt 0 ]; do case "$1" in --dlc) D="$2"; shift;; --xbox-tu) U="$2"; shift;; esac; shift; done\n'
                                     b'if [ -f "$U" ] || [ -n "$(find "$D" -name TitleUpdate.000)" ]; then echo "found it"; else echo "TitleUpdate.000 not found"; exit 1; fi\n'})
    write_files(tmp / 'else', {name: data})
    elsewhere = tmp / 'else' / name

    def run(case: str, here: bool, on_device: bool | None = None, given: Path | None = None) -> tuple:
        """(steps, the log, the title updates on the device, what is there beside the scripts, its own Xbox files unchanged). here / on_device:
        the Xbox files of this PC / of the device have the title update; on_device None: they are only on this PC"""
        folder = tmp / case
        _pc, device = fake_games(folder)
        home, xbox, there = folder / 'home', folder / 'xbox here', folder / 'xbox on the device'
        write_files(xbox, {'pack10.000': b'made-up pack', **({'sub/' + name: data} if here else {})})
        write_files(there, {'pack10.000': b'made-up pack', **({name: data} if on_device else {})})
        before, (lines, log) = T.manifest(there), quiet()
        result = T.device_run(target, xbox, None if on_device is None else there.as_posix(), device.as_posix(), plan, ['--no-exe'], log=log,
                              dlc_dest=(home / 'xbox').as_posix(), tree=tree, dest=(home / 'installer').as_posix(),
                              remote_dir=(folder / 'scripts').as_posix(), pc_tu=given)
        copied = sorted(p.name for p in home.iterdir()) if home.is_dir() else []
        sent = [p.read_bytes() == data for p in home.rglob(name)]
        return {s['step']: s['rc'] for s in result['steps']}, lines, sent, copied, T.manifest(there) == before
    for case, options in (('beside the Xbox files', dict(here=False, given=elsewhere)), ('a folder', dict(here=False, given=elsewhere.parent)),
                          ('Xbox files on the device', dict(here=False, on_device=False, given=elsewhere))):
        steps, lines, sent, copied, kept = run(case, **options)
        c.ok(steps.get('title update') == 0 and steps.get('install') == 0 and sent == [True] and kept and any('--xbox-tu' in x for x in lines),
             'title update, %s: sent, the install there finds it (%s, %s)' % (case, steps, sent))
    for case, options in (('among them', dict(here=True, given=elsewhere)), ('on the device', dict(here=False, on_device=True, given=elsewhere))):
        steps, lines, sent, copied, kept = run(case, **options)
        c.ok('title update' not in steps and steps.get('install') == 0 and not any('--xbox-tu' in x for x in lines) and kept,
             'title update, %s: nothing more is sent (%s)' % (case, steps))
    for case, options in (('nowhere', dict(here=False)), ('nowhere, Xbox files on the device', dict(here=False, on_device=False)),
                          ('gone', dict(here=False, given=tmp / 'no such' / name))):
        steps, lines, sent, copied, kept = run(case, **options)
        c.ok(steps.pop('not running', 0) == 0 and steps == {'title update': 1} and not copied and kept, 'title update, %s: stopped before anything is '
             'copied (%s, %s)' % (case, steps, copied))
        c.ok(tru_run_steps.reason(lines)[0] == 'update', 'title update, %s: the last line says why (%s)' % (case, lines[-1:]))
    test_xbox_packages(tmp / 'packages', c, target, tree, plan)
    _pc, device = fake_games(tmp / 'direct')
    dest, (lines, log) = tmp / 'direct' / 'installer', quiet()
    result = T.install_on_device(target, device.as_posix(), (tmp / 'direct' / 'none').as_posix(), plan, ['--no-exe'], tree, dest.as_posix(),
                                 (tmp / 'direct' / 'scripts').as_posix(), log=log, pc_tu=elsewhere)
    c.ok({s['step']: s['rc'] for s in result['steps']}.get('install') == 0 and (dest / 'title_update' / name).read_bytes() == data,
         'title update, install by itself: in the folder of the installer there (%s)' % result['steps'])
    c.ok(T.needs_update(None, [], HERE.parent) and not T.needs_update(tmp / 'else', [], tree), 'title update: the build plan needs it, a kit does not')


def registry_build(tmp: Path) -> tuple[Path, Path, Path, list[str]]:
    """(PC game folder, Xbox files, kit, build options) of a made-up build with one extra that sets a registry value"""
    import tru_extras as X
    import tru_setup_selftest as made_up
    kit = made_up.make_exe_kit(tmp)[0]
    code = bytearray(0x100)
    code[0x40:0x42] = b'\x74\x12'
    game, dlc, local = made_up.make_game(tmp / 'pc', X._ec()._synthetic_pe(bytes(code))), tmp / 'xbox', tmp / 'local'
    extra = X._manifest('dof', sites=[{'va': '0x401040', 'len': 2, 'orig': '7412', 'writes': True}],
                        registry=[{'key': 'HKCU\\Software\\TruDlcSelftest', 'name': 'Dof', 'type': 'REG_DWORD', 'value': 1}])
    write_files(tmp, {'manifests/dof/extra.json': json.dumps(extra).encode(), **{'local/' + n: n.encode() for n in extra['files']}})
    dlc.mkdir()
    for folder, names, endian in ((game, ('bigfile.000', 'patch.000'), '<'), (dlc, ('pack10.000', 'pack11.000'), '>')):
        for name in names:
            X._bigfile(str(folder / name), {}, endian)
    return game, dlc, kit, ['--no-exe', '--extras-manifests', str(tmp / 'manifests'), '--extras-dir', str(local), '--offline',
                            '--jobs', '1']


def test_registry(tmp: Path, c: Checks, target: T.Target) -> None:
    """a build for a device with an extra that sets a registry value, with the real build-copy and the real import (each
    "registry" is a JSON file): the PC's one is not touched, the device gets the value, its old value survives a second
    build and comes back with a build without the extra; a registry that refuses stops with the reason, the next run does it"""
    game, dlc, kit, options = registry_build(tmp / 'made')
    device = fake_games(tmp)[1]
    here, there = tmp / 'registry_pc.json', tmp / 'registry_device.json'
    name = 'HKCU\\Software\\TruDlcSelftest\\\\Dof'
    there.write_text(json.dumps({name: [7, 'REG_DWORD']}), encoding='utf-8')

    def build(command: list[str]) -> int:
        """build-copy as a process of this PC"""
        done = subprocess.run(command, env=dict(os.environ, TRU_TEST_REGISTRY=str(here)), capture_output=True)
        return done.returncode

    def run(number: int, more: list[str]) -> tuple[dict, list[str], dict, list]:
        """one pc-copy: the result, its log, the install record on the device, the value there"""
        lines, log = quiet()
        result = T.pc_copy_run(target, game, dlc, kit, options + more, tmp / ('work%d' % number), device.as_posix(), log=log,
                               build=build, remote_dir=(tmp / 'tools').as_posix())
        record = json.loads((device / 'trudlcport_install.json').read_text(encoding='utf-8'))
        return result, lines, record, json.loads(there.read_text(encoding='utf-8')).get(name)
    undo = env(TRU_TEST_REGISTRY=str(there))
    try:
        for number in (1, 2):
            result, lines, record, value = run(number, ['--extra', 'dof'])
            rows = record['extras']['dof']['registry']
            c.ok(result['ok'] and value == [1, 'REG_DWORD'] and not here.exists() and rows[0]['old'] == [7, 'REG_DWORD'] and
                 'pending' not in rows[0], 'registry, build %d: set on the device, not on the PC, the first old value kept (%s, %s)' % (
                     number, rows, [x for x in lines if 'registry' in x] or lines[-3:]))
        result, lines, record, value = run(3, [])
        c.ok(result['ok'] and value == [7, 'REG_DWORD'] and not here.exists() and any('put back' in x for x in lines),
             'registry: a build without the extra puts the old value back (%s, %s)' % (value, lines[-3:]))
        if os.name != 'nt':                            # a made-up folder has no Proton prefix: stopped before the copy
            return
        undo_file = env(TRU_TEST_REGISTRY='')          # no stand-in: the real one of this computer, and that is locked
        try:
            result, lines, record, value = run(4, ['--extra', 'dof'])
        finally:
            undo_file()
        c.ok(not result['ok'] and record['extras']['dof']['registry'][0].get('pending') and any('NOT set' in x for x in lines),
             'registry: refused on the device: the run says so, the record too (%s)' % [x for x in lines if 'registry' in x])
        result, lines, record, value = run(5, ['--extra', 'dof'])
        c.ok(result['ok'] and value == [1, 'REG_DWORD'] and record['extras']['dof']['registry'][0]['old'] == [7, 'REG_DWORD'],
             'registry: the next run sets it (%s)' % lines[-2:])
    finally:
        undo()


def test_installed_already(tmp: Path, c: Checks, target: T.Target) -> None:
    """a device that has the build already: both ways end after the look at it, nothing is built, sent or changed. Everything an
    install would repair or do otherwise is seen before: missing / changed file, tru.exe put back by Steam, no ModLoader, another
    build, a record without an id, credits missing, other choices, a part made without an optional Xbox file"""
    import install_dlc
    pc, device = fake_games(tmp)
    shutil.copytree(pc / 'mods', device / 'mods')
    shutil.copy2(pc / 'tru.exe', device / 'tru.exe')
    movies = {'Movies/credits_DLC%d.bik' % number: b'BIKi' for number in (1, 2)}
    write_files(device, movies)
    record = json.loads((pc / 'trudlcport_install.json').read_text(encoding='utf-8'))
    manifest = dict(format=3, build=record['build'], exe=dict(md5=record['extra']['tru.exe'], source={}, patch='p'),
                    files=[dict(rel=rel, md5=md5, aux=[], dlc='dlc1') for rel, md5 in record['files'].items()])
    kit, other, xbox, tools = tmp / 'kit', tmp / 'other_kit', tmp / 'xbox', (tmp / 'tools').as_posix()
    costume = dict(rel='c.drm', md5='1' * 32, aux=[], dlc='dlc1', source=dict(archive='pack1.000'))
    write_files(tmp, {'kit/manifest.json': json.dumps(manifest).encode(), 'xbox/pack10.000': b'x',
                      'other_kit/manifest.json': json.dumps(dict(manifest, files=manifest['files'] + [costume])).encode()})
    record.update(build_id=install_dlc.build_id(manifest), dlc1_only=False, languages=[], extras={}, fallback=[])

    def write_record(**more: object) -> None:
        """the install record on the device"""
        write_files(device, {'trudlcport_install.json': json.dumps(dict(record, **more)).encode()})
    write_record()
    before, built = T.manifest(device), []

    def build(command: list[str]) -> int:
        """no build may start (it stops here)"""
        built.append(command)
        return 1
    lines, log = quiet()
    copied = T.pc_copy_run(target, pc, xbox, kit, [], tmp / 'work', device.as_posix(), log=log, build=build, remote_dir=tools)
    c.ok(copied['ok'] and copied.get('nothing') and not built and (copied['check'] or {}).get('record_ok') == 3 and
         any('nothing to do' in line for line in lines), 'installed already: this PC builds nothing (%s)' % lines[-3:])
    c.ok(not any(line.startswith('device: setup check') for line in lines), 'installed already: not taken for the end of a run (%s)' % lines)
    lines, log = quiet()
    there = T.device_run(target, xbox, None, device.as_posix(), kit, [], log=log, remote_dir=tools,
                         dlc_dest=(tmp / 'device home' / 'xbox').as_posix(), dest=(tmp / 'device home' / 'inst').as_posix())
    c.ok(there['ok'] and there.get('nothing') and not (tmp / 'device home' / 'xbox').exists() and
         not (tmp / 'device home' / 'inst').exists(), 'installed already: nothing is sent to the device (%s)' % lines[-3:])
    c.ok(T.manifest(device) == before, 'installed already: the game folder there stays as it is')

    def look() -> dict:
        """what is installed there now"""
        return T.installed_there(target, device.as_posix(), kit, tools, lambda line: None, send=False)
    whole = look()

    def todo(more: tuple[str, ...] = (), use: Path = kit, dlc: Path | None = xbox, **record_with: object) -> str:
        """what an install with these options would have to do, with another install record"""
        return T.install_to_do(dict(whole, record=dict(whole['record'], **record_with)), list(more), use, dlc)

    def broken(path: Path, data: bytes | None) -> str:
        """what an install would have to do with this file changed there (None: gone)"""
        kept = path.read_bytes()
        path.unlink() if data is None else path.write_bytes(data)
        try:
            return T.install_to_do(look(), [], kit, xbox)
        finally:
            path.write_bytes(kept)
    with_costume = install_dlc.build_id(json.loads((other / 'manifest.json').read_text(encoding='utf-8')))
    found = {
        'a missing file': (broken(device / 'mods' / 'a.drm', None), 'missing or changed'),
        'a changed file': (broken(device / 'mods' / 'a.drm', b'z' * 3000), 'missing or changed'),
        'the tru.exe of Steam': (broken(device / 'tru.exe', b'MZ steam'), 'missing or changed'),
        'no ModLoader': (broken(device / 'ModLoader.asi', None), 'does not load'),
        'a missing credits movie': (broken(device / 'Movies' / 'credits_DLC2.bik', None), 'end credits'),
        'another build': (todo(use=other), 'another build'),
        '--reinstall': (todo(('--reinstall',)), 'options'),
        'the choice of DLC 1 only': (todo(('--dlc1-only',)), 'other choices'),
        'the choice of an extra': (todo(('--extra', 'x')), 'other choices'),
        'other languages': (todo(languages=['EN']), 'other choices'),
        'an extra not chosen any more': (todo(extras={'gone': dict(files={})}), 'other choices'),
        'the Xbox files only on the device': (todo(use=other, dlc=None, build_id=with_costume), 'pack1.000')}
    write_record(build_id=None)
    found['a record without an id'] = T.install_to_do(look(), [], kit, xbox), 'another build'
    write_record(extra={})
    found['tru.exe not of the record'] = broken(device / 'tru.exe', b'MZ steam'), 'tru.exe there'
    write_record()
    c.ok(todo(use=other, build_id=with_costume) == '', 'a costume pack nobody has: nothing to do')
    write_files(xbox, {'pack1.000': b'x'})
    found['a costume pack that is there now'] = todo(use=other, build_id=with_costume), 'pack1.000'
    for case, (answer, wanted) in found.items():
        c.ok(wanted in answer, 'installed there, %s: seen before the build (%r)' % (case, answer))
    c.ok(todo() == '' and todo(('--no-credits', '--jobs', '4', '--modloader')) == '', 'installed there, all right again: nothing to do')
    main_game, wmv = b'BIKi the credits of the main game', {number: 'credits_DLC%d.wmv' % number for number in (1, 2)}
    write_files(device, {'Movies/credits.bik': main_game, **{rel: main_game for rel in movies}})

    def credits(more: tuple[str, ...] = (), dlc: Path | None = xbox) -> str:
        """what an install would have to do with the movies there now; dlc None: the Xbox files are only on the device (device_dlc)"""
        found = T.installed_there(target, device.as_posix(), kit, tools, lambda line: None, send=False,
                                  device_dlc=None if dlc else device_dlc.as_posix())
        return T.install_to_do(found, list(more), kit, dlc)
    device_dlc = tmp / 'device home' / 'my xbox'
    write_files(device_dlc, {'pack10.000': b'x'})
    c.ok(credits() == '' and credits(dlc=None) == '', 'the credits of the main game stand in, no .wmv anywhere: nothing to do (%r, %r)' % (
        credits(), credits(dlc=None)))
    write_files(xbox, {wmv[2]: b'x'})
    c.ok(wmv[2] in credits() and wmv[1] not in credits(), 'a stand-in there and its .wmv on this PC now: the install makes it (%r)' % credits())
    c.ok(credits(('--no-credits',)) == '' and credits(dlc=None) == '', 'a stand-in there: not with --no-credits, not for files the device does not have')
    write_files(device_dlc, {wmv[1]: b'x'})
    c.ok(wmv[1] in credits(dlc=None), 'a stand-in there and its .wmv on the device now: the install makes it (%r)' % credits(dlc=None))
    lines, log = quiet()
    T.pc_copy_run(target, pc, xbox, kit, [], tmp / 'work3', device.as_posix(), log=log, build=build, remote_dir=tools)
    c.ok(len(built) == 1 and any(wmv[2] in line for line in lines), 'a stand-in there: this PC builds (%s)' % lines[-3:])
    built.clear()
    write_files(device, movies)
    c.ok(credits() == '' and credits(dlc=None) == '', 'the real end credits are there: nothing to do')
    (device / 'mods' / 'a.drm').write_bytes(b'z' * 3000)
    lines, log = quiet()
    result = T.pc_copy_run(target, pc, xbox, kit, [], tmp / 'work2', device.as_posix(), log=log, build=build, remote_dir=tools)
    c.ok(len(built) == 1 and not result['ok'] and any('something to do: files are missing' in line for line in lines),
         'a changed file there: this PC builds (%s)' % lines[-3:])


def test_late_credits(tmp: Path, c: Checks) -> None:
    """install_dlc.py on an installed build: the real end credits that come later are seen, unpacked or in an Xbox package"""
    import install_dlc
    from tru_packages_selftest import make_package
    main_game = b'BIKi' + bytes([252, 0, 0, 0]) + b'c' * 248 + bytes(4)
    game, xbox = tmp / 'game', tmp / 'xbox'
    write_files(game, {'Movies/%s.bik' % name: main_game for name in ('credits', 'credits_DLC1', 'credits_DLC2')})
    write_files(xbox, {'readme.txt': b'x'})
    args = argparse.Namespace(no_credits=False, dlc1_only=False, redo_credits=False, dlc=str(xbox), xbox_tu=None)

    def state() -> tuple[bool, list[str]]:
        """(there is something to do, the lines of the check)"""
        return install_dlc.credits_to_do(args, str(game)), install_dlc.credits_lines(args, str(game))
    c.ok(not state()[0], 'the credits of the main game stand in, no .wmv anywhere: nothing to do (%s)' % state()[1])
    package = xbox / 'a package'
    make_package(package, [('credits_DLC2.wmv', b'wmv' * 500)])
    todo, lines = state()
    c.ok(todo and 'there already' in lines[0] and 'made from your credits_DLC2.wmv' in lines[1], 'its .wmv is in a package now: the install makes it (%s)' % lines)
    package.unlink()
    write_files(xbox, {'credits_DLC1.wmv': b'wmv'})
    todo, lines = state()
    c.ok(todo and 'made from your credits_DLC1.wmv' in lines[0], 'its .wmv lies there now: the install makes it (%s)' % lines)
    write_files(game, {'Movies/credits_DLC1.bik': main_game.replace(b'c', b'd')})
    c.ok(not state()[0], 'the real end credits are there: nothing to do (%s)' % state()[1])


def test_loader_option(c: Checks) -> None:
    """--modloader goes to the build only when the device's game folder has no ModLoader"""
    lines, log = quiet()
    there = {'binkw32.dll': '5afebc', 'ModLoader.asi': '107da1'}
    states = (there, {'binkw32.dll': T.RAD_BINK, 'ModLoader.asi': '107da1'}, {'binkw32.dll': '5afebc'}, {})
    got = [T.without_loader(['--credits', '--modloader'], files, log) for files in states]
    c.ok(got == [['--credits']] + [['--credits', '--modloader']] * 3 and len(lines) == 3 and
         T.without_loader(['--credits'], {}, log) == ['--credits'] and
         T.without_loader(['--modloader', 'a.zip', '--jobs', '4'], there, log) == ['--jobs', '4'], 'ModLoader: built in only where it is missing (%s)' % got)


def _pc_copy_beside(tmp: Path, c: Checks, target: T.Target, build) -> None:
    """pc-copy without --dest: the build goes next to the game folder and is moved into place; a run cut off in the middle
    of the import (files moved already) is finished by the next one"""
    pc, device = fake_games(tmp)
    beside = tmp / R.UPLOAD_NAME
    old_exe = (device / 'tru.exe').read_bytes()

    def run(name: str) -> tuple[dict, list[str]]:
        """one pc-copy with the default place"""
        lines, log = quiet()
        return T.pc_copy_run(target, pc, tmp / 'xbox', tmp / 'kit', [], tmp / name, device.as_posix(), log=log, build=build,
                             remote_dir=(tmp / 'tools').as_posix()), lines
    real_finish, T.finish = T.finish, lambda *a, **kw: dict(ok=False, steps=[dict(step='import', rc=1)], check=None)
    try:
        first, lines = run('work1')
    finally:
        T.finish = real_finish
    c.ok(not first['ok'] and (beside / 'mods' / 'a.drm').is_file() and any('on the drive of the game' in x for x in lines),
         'pc-copy: the build is sent next to the game folder (%s)' % [x for x in lines if 'goes to' in x])
    (device / 'mods').mkdir(exist_ok=True)
    os.rename(beside / 'mods' / 'a.drm', device / 'mods' / 'a.drm')      # as if the import had been cut off here
    result, lines = run('work2')
    kept = [p.read_bytes() for p in device.iterdir() if p.name.startswith('tru.exe.before_trudlcport_build_')]
    c.ok(result['ok'] and not beside.exists() and kept == [old_exe] and any('moved; 1 replaced' in x for x in lines) and
         (device / 'mods' / 'a.drm').read_bytes() == (pc / 'mods' / 'a.drm').read_bytes() and
         (device / 'tru.exe').read_bytes() == (pc / 'tru.exe').read_bytes(),
         'pc-copy: the next run finishes it: moved into place, old exe kept, the folder gone (%s)' % lines[-3:])
    result, lines = run('work3')
    c.ok(result['ok'] and any('3 of 4 files already on the device in the game folder' in x or '4 of 4 files already on the '
                              'device in the game folder' in x for x in lines) and not beside.exists() and
         any(re.match(r'copy [12] files', x) for x in lines), 'pc-copy again: only what differs is sent (%s)' % [
             x for x in lines if 'files' in x][:4])
    (device / 'mods' / 'a.drm').write_bytes(b'z' * 3000)
    result, lines = run('work4')
    c.ok(result['ok'] and (device / 'mods' / 'a.drm').read_bytes() == (pc / 'mods' / 'a.drm').read_bytes() and
         any('copy 2 files' in x for x in lines), 'pc-copy: a changed file of the same size is sent again (%s)' % [
             x for x in lines if 'files' in x][:4])
    real_run, T.run_remote = T.run_remote, lambda *a, **kw: dict(rc=1, out='', err='no such option', seconds=0.1)
    try:
        every = T.changed_files(target, (tmp / 'tools').as_posix(), next((tmp / 'work1').glob('export_*')), device.as_posix(),
                                lambda line: None)
    finally:
        T.run_remote = real_run
    c.ok(every is None, 'pc-copy: no answer to the comparison: every file is sent')


def test_own_folder(tmp: Path, c: Checks) -> None:
    """remove_own_folder: only what this run made; hard links lose only their name here, a later file, a linked folder
    or a folder from before the run keeps everything, a neighbour is never touched"""
    game, work = tmp / 'game', tmp / 'work'
    write_files(game, {'bigfile.000': b'player' * 1000})
    write_files(work, {'build/mods/a.drm': b'a' * 2000000, 'build/tru.exe': b'exe', 'other/keep.txt': b'k'})
    os.link(game / 'bigfile.000', work / 'build' / 'bigfile.000')
    made = T.own_folder(work / 'build')
    c.ok(made == {'mods/a.drm': 2000000, 'tru.exe': 3, 'bigfile.000': 0}, 'own folder: files listed, a hard link counts 0')
    write_files(work, {'build/photo.jpg': b'p'})
    answer = T.remove_own_folder(work / 'build', made)
    c.ok(not answer['removed'] and 'photo.jpg' in answer['why'] and (work / 'build' / 'tru.exe').is_file(),
         'own folder: a file that came later keeps the whole folder (%s)' % answer)
    (work / 'build' / 'photo.jpg').unlink()
    c.ok(not T.remove_own_folder(work / 'build', None)['removed'] and (work / 'build' / 'tru.exe').is_file(),
         'own folder: there before the run -> kept')
    if link_folder(game, work / 'build' / 'linked'):
        c.ok(T.own_folder(work / 'build') is None and not T.remove_own_folder(work / 'build', made)['removed'] and
             (game / 'bigfile.000').is_file(), 'own folder: a linked folder inside -> kept, its target untouched')
        os.rmdir(work / 'build' / 'linked') if os.name == 'nt' else (work / 'build' / 'linked').unlink()
    answer = T.remove_own_folder(work / 'build', made)
    c.ok(answer['removed'] and answer['mb'] == 2 and not (work / 'build').exists(), 'own folder: removed (%s)' % answer)
    c.ok((game / 'bigfile.000').read_bytes() == b'player' * 1000 and (work / 'other' / 'keep.txt').is_file(),
         'own folder: the player\'s archive behind the hard link and the neighbour folder are as before')
    c.ok(not T.remove_own_folder(work / 'build', made)['removed'], 'own folder: not there any more -> nothing to remove')


def link_folder(target: Path, link: Path) -> bool:
    """a folder link (Windows: a junction, needs no rights); False when this system cannot make one"""
    if os.name != 'nt':
        os.symlink(target, link)
        return True
    import _winapi
    _winapi.CreateJunction(str(target), str(link))
    return True


def test_upload_folder(tmp: Path, c: Checks) -> None:
    """tru_recv.py --mark-upload / --remove-upload: only a folder named trudlc_build, no wildcard, no link; owned when
    made now or holding only a build export; a foreign folder of that name is marked not owned and never removed"""
    made = tmp / 'a' / R.UPLOAD_NAME
    mark = R.mark_upload(str(made))
    c.ok(mark['owned'] and not mark['existed'] and (made / R.UPLOAD_MARK).is_file(), 'upload: made now -> owned (%s)' % mark)
    write_files(made, {'mods/x.drm': b'x'})
    gone = R.remove_upload(str(made))
    c.ok(not gone['removed'] and (made / 'mods/x.drm').is_file(),
         'upload: owned, but without a build export manifest -> kept (%s)' % gone)
    write_files(made, {R.BUILD_MANIFEST: json.dumps(dict(files=[dict(rel='mods/x.drm')])).encode(), 'photo.jpg': b'p'})
    mark, gone = R.mark_upload(str(made)), R.remove_upload(str(made))
    c.ok(mark['owned'] and not gone['removed'] and 'photo.jpg' in gone['why'] and (made / 'photo.jpg').is_file(),
         'upload: owned, a file of the player came later -> kept, the reason names it (%s)' % gone)
    (made / 'photo.jpg').unlink()
    gone = R.remove_upload(str(made))
    c.ok(gone['removed'] and not made.exists(), 'upload: an owned folder with only the build export is removed (%s)' % gone)
    other = tmp / 'b' / 'my_files'
    write_files(other, {'keep.txt': b'k'})
    c.ok(not R.mark_upload(str(other))['owned'] and not R.remove_upload(str(other))['removed'] and
         (other / 'keep.txt').is_file() and not (other / R.UPLOAD_MARK).exists(),
         'upload: another folder name is never marked or removed')
    foreign = tmp / 'c' / R.UPLOAD_NAME
    write_files(foreign, {'photo.jpg': b'p'})
    mark = R.mark_upload(str(foreign))
    gone = R.remove_upload(str(foreign))
    c.ok(not mark['owned'] and mark['existed'] and not gone['removed'] and (foreign / 'photo.jpg').is_file(),
         'upload: a folder of that name with other files: not owned, not removed (%s / %s)' % (mark, gone))
    earlier = tmp / 'd' / R.UPLOAD_NAME
    write_files(earlier, {'mods/y.drm': b'y', R.BUILD_MANIFEST: json.dumps(dict(files=[dict(rel='mods/y.drm')])).encode()})
    (earlier / R.PARTIAL).mkdir()
    mark = R.mark_upload(str(earlier))
    c.ok(mark['owned'] and mark['existed'], 'upload: an earlier build export (manifest + its files) is owned (%s)' % mark)
    c.ok(not R.remove_upload(str(tmp / 'd' / 'trudlc_*'))['removed'] and earlier.is_dir(),
         'upload: a wildcard is refused')
    (earlier / R.BUILD_MANIFEST).write_text(json.dumps(dict(files=[dict(rel='mods/new.drm')])), encoding='utf-8')
    write_files(earlier, {'mods/new.drm': b'n'})           # the next export has no mods/y.drm any more
    R.mark_upload(str(earlier))                            # a third run: the marker keeps what the first one left
    write_files(earlier, {'photo.jpg': b'p'})
    gone = R.remove_upload(str(earlier))
    c.ok(not gone['removed'] and 'photo.jpg' in gone['why'], 'upload: beside left files a foreign one still counts (%s)' % gone)
    (earlier / 'photo.jpg').unlink()
    gone = R.remove_upload(str(earlier))
    c.ok(gone['removed'] and not earlier.exists(), 'upload: a file an earlier export left is the installer\'s: removed (%s)' % gone)
    no_mark = tmp / 'e' / R.UPLOAD_NAME
    write_files(no_mark, {'mods/z.drm': b'z'})
    c.ok(not R.remove_upload(str(no_mark))['removed'] and no_mark.is_dir(), 'upload: no marker -> not removed')


def test_upload_place(tmp: Path, c: Checks) -> None:
    """tru_recv.py --upload-place: next to the game, else the home folder with the reason, nothing made; --remove-package:
    only the QuickCheck's own names in a folder run_<time>"""
    library, home = tmp / 'common', (tmp / 'home' / R.UPLOAD_NAME)
    game, beside = library / 'game', library / R.UPLOAD_NAME
    write_files(game, {'tru.exe': b'x'})
    ask = lambda where=game: R.upload_place(str(where), str(home))
    found = ask()
    c.ok(found['beside'] and Path(found['dest']) == Path(os.path.realpath(beside)) and not beside.exists() and not home.exists(),
         'upload place: next to the game, nothing made (%s)' % found)
    R.mark_upload(str(beside))
    c.ok(ask()['beside'], 'upload place: an unfinished upload next to the game goes on there')
    R.mark_upload(str(home))
    found = ask()
    c.ok(not found['beside'] and Path(found['dest']) == home and 'unfinished' in found['why'],
         'upload place: an unfinished upload in the home folder goes on there (%s)' % found)
    (home / R.UPLOAD_MARK).unlink()
    (beside / R.UPLOAD_MARK).unlink()
    write_files(beside, {'photo.jpg': b'p'})
    found = ask()
    c.ok(not found['beside'] and 'not the installer' in found['why'], 'upload place: a foreign folder there -> home (%s)' % found)
    c.ok(not ask(library / 'none')['beside'], 'upload place: no game folder -> home')
    package = tmp / 'run_20261222_120000'
    T.make_test_package(package)
    write_files(package, {'small/photo.jpg': b'p'})
    gone = R.remove_package(str(package))
    c.ok(not gone['removed'] and [p.name for p in package.rglob('*') if p.is_file()] == ['photo.jpg'],
         'test package: another file in it stays, with its folder (%s)' % gone)
    (package / 'small' / 'photo.jpg').unlink()
    c.ok(R.remove_package(str(package))['removed'] and not package.exists(), 'test package: removed')
    write_files(tmp / 'mine', {'small/s000.bin': b'x'})
    c.ok(not R.remove_package(str(tmp / 'mine'))['removed'] and (tmp / 'mine/small/s000.bin').is_file(),
         'test package: a folder of another name is not touched')


def test_build_notes(c: Checks) -> None:
    """final_check: the notes about building on the device (numpy, native library) only when the device built itself"""
    report = dict(stages=dict(record=dict(build='b', ok=3, files=3)), problems=[],
                  notes=[dict(code='no_numpy', text='Without numpy the audio and textures cannot be converted: the '
                              'install stops before the build'), dict(code='native_missing', text='no native library'),
                         dict(code='ffmpeg_way_steamos', text='ffmpeg'), dict(code='prefix_two', text='two prefixes')])
    real = T.remote_run
    T.remote_run = lambda *_a, **_kw: dict(rc=0, out=json.dumps(report), seconds=0.1)
    try:
        lines, log = quiet()
        copied = T.final_check(T.Target('h'), '~/t', '/g', log, device_built=False)
        built = T.final_check(T.Target('h'), '~/t', '/g', log)
    finally:
        T.remote_run = real
    c.ok(copied['ready'] and copied['notes'] == ['two prefixes'] and copied['notes_left_out'] == ['no_numpy', 'native_missing', 'ffmpeg_way_steamos'] and
         not any('Without numpy' in line for line in lines[:4]) and any('left out (no_numpy, native_missing' in line for line in lines),
         'this PC built: the numpy note is left out, one line says so (%s)' % copied['notes'])
    c.ok(not any('this PC built' in line or 'imported' in line for line in lines), 'the line does not say who built: a check of an install that is '
         'there does not know (%s)' % lines)
    low = dict(code='low_space', text='Only 4.9 GB free on the game drive (about 6.0 GB are needed)')
    said = [T.state_lines(dict(host='h', game='/g', files={}, report=dict(stages=dict(record=record), problems=[low])))[-1] for record in (
        dict(build='b', files=3), None)]
    c.ok('an update of the installed DLC takes much less' in said[0] and said[1].endswith('are needed)'),
         'little room on the device: with the DLC installed the line says that this is for a whole build (%s)' % said)
    c.ok(built['notes'] == ['ffmpeg', 'two prefixes'], 'the device built itself: no note about the folder of the check (%s)' % built['notes'])
    before = T.state_lines(dict(host='h', game='/g', files={}, report=report))
    c.ok(any('two prefixes' in line for line in before) and not any('numpy' in line or 'native' in line for line in before),
         'device state before the install: no note about the folder of the check (%s)' % before)


def test_remote_run(tmp: Path, c: Checks, target: T.Target) -> None:
    """remote_run: output line by line, a line after quiet_s without output, the limit stops our own ssh"""
    waiter = tmp / 'wait_then_print.py'
    waiter.write_text('import sys, time\nprint("first", flush=True)\ntime.sleep(float(sys.argv[1]))\nprint("last")\n',
                      encoding='utf-8')
    line = '%s %s' % (T.rq(target.python), T.rq(waiter.as_posix()))
    lines, log = quiet()
    done = T.remote_run(target, line + ' 3', 'wait test', log, limit_s=60, quiet_s=1)
    c.ok(done['rc'] == 0 and done['out'].splitlines() == ['first', 'last'] and '  device: first' in lines,
         'remote_run: output in order and live in the log (%s)' % done)
    c.ok(any('wait test: still running on the device' in text for text in lines),
         'remote_run: a line after 1 s without output (no silent wait): %s' % lines)
    lines, log = quiet()
    done = T.remote_run(target, line + ' 6', 'limit test', log, limit_s=2, quiet_s=1)
    c.ok(done['rc'] == 98 and any('no end after 2 s' in text for text in lines), 'remote_run: limit stops the ssh (%s)'
         % lines[-1:])


def test_installer_parts(tmp: Path, c: Checks, target: T.Target) -> None:
    """install_on_device with a stand-in install.sh (copies the kit into the game folder): the installer files and a named
    kit reach the device, install.sh gets --game / --dlc / --kit, its output is in the log, the setup check after it; without
    a kit, or with the build plan, none is sent;
    copy_folder only=; json_at; installer_files leaves Windows binaries and scripts out"""
    tree = tmp / 'tree'
    for rel in T.DEVICE_BUNDLE:
        if (HERE.parent / rel).is_file():
            write_files(tree, {rel: (HERE.parent / rel).read_bytes()})
    write_files(tree, {'install.sh': b'while [ $# -gt 0 ]; do case "$1" in --game) G="$2"; shift;; --kit) K="$2"; '
                                     b'shift;; esac; shift; done\necho "stand-in install into $G"\n'
                                     b'if [ -n "$K" ]; then cp -R "$K"/. "$G"/; fi\necho "stand-in install done"\n',
                       'LICENSE': b'x', 'tools/big.dll': b'MZ', 'tools/pc.ps1': b'# x', 'tools/keep.py': b'# x', 'extras/a/extra.json': b'{}'})
    files = T.installer_files(tree)
    c.ok('install.sh' in files and 'tools/keep.py' in files and 'tools/big.dll' not in files and
         'tools/pc.ps1' not in files and
         'scripts/tru_setup.py' in files, 'installer files: no Windows binaries (%d files)' % len(files))
    sent = {rel.split('/')[-1] for rel in T.installer_files()}
    needed = {'audio_fill.py', 'lang_variants_build.py', 'trufast.py', 'run_cache.py', 'typed_swap.py', 'mus_convert.py', 'shaderlib.py',
              'xenos2sm3.py', 'xenos2sm3_vs.py', 'sm3asm.py', 'sm3opt.py', 'xenos_xlat.py', 'lang_variants_md5.tsv',
              'pc_layout.py', 'section_orders.py', 'section_numbers.py', 'section_fixes.py', 'vertex_formats.py', 'install_plan.py'}
    if (HERE.parent / 'docs' / 'data' / 'install_plan').is_dir():      # this checkout has a build plan
        needed |= {'plan.json', 'files.json', 'corrections.json', 'places.json.xz', 'sounds.json.xz', 'shaders.json.xz'}
    c.ok(needed <= sent, 'installer files: every converter install_dlc.py loads is sent (missing: %s)' % sorted(needed - sent))
    c.ok(all((HERE.parent / rel).is_file() for rel in T.QC_BUNDLE if not rel.endswith('.so')), 'QuickCheck files: all there')
    pc, device = fake_games(tmp)
    kit = tmp / 'kit'
    shutil.copytree(pc / 'mods', kit / 'mods')
    for name in ('tru.exe', 'trudlcport_install.json'):
        shutil.copy2(pc / name, kit / name)
    lines, log = quiet()
    dest = (tmp / 'device home' / 'trudlc_installer').as_posix()
    result = T.install_on_device(target, device.as_posix(), '/dlc/on/device', kit, ['--lang', 'en'], tree, dest,
                                 (tmp / 'tools').as_posix(), log=log)
    steps = [(s['step'], s['rc']) for s in result['steps']]
    c.ok(result['ok'] and steps == [('not running', 0), ('send installer', 0), ('send kit', 0), ('install', 0),
                                    ('check', 0)], 'install on the device: steps %s (%s)' % (steps, lines[-3:]))
    c.ok('  device: stand-in install done' in lines and any('--dlc /dlc/on/device' in t for t in lines),
         'install on the device: install.sh output live in the log, its options logged')
    c.ok((Path(dest) / 'scripts' / 'tru_setup.py').is_file() and not (Path(dest) / 'tools' / 'big.dll').exists(),
         'install on the device: the installer files are there, the Windows binary is not')
    write_files(tmp / 'xbox here', {'pack10.000': b'made-up pack'})
    xbox_dest = (tmp / 'device home' / 'trudlc_xbox').as_posix()
    lines, log = quiet()
    # always with the fake game folder: without one the "device" (this computer) would search its own games
    result = T.device_run(target, tmp / 'xbox here', None, device.as_posix(), kit, [], log=log, dlc_dest=xbox_dest,
                          tree=tree, dest=dest, remote_dir=(tmp / 'tools').as_posix())
    c.ok([s['step'] for s in result['steps']][:2] == ['send xbox files', 'not running'] and
         (Path(xbox_dest) / 'pack10.000').is_file() and any('--dlc %s' % xbox_dest in t for t in lines),
         'device build: the Xbox files of this PC go over first, install.sh gets their folder there (%s)' % (
             [s['step'] for s in result['steps']]))
    write_files(tmp / 'plan', {'plan.json': b'{}'})
    for none in (None, tmp / 'plan'):
        lines, log = quiet()
        result = T.device_run(target, None, '/dlc/on/device', device.as_posix(), none, [], log=log, tree=tree, dest=dest,
                              remote_dir=(tmp / 'tools').as_posix())
        c.ok(result['ok'] and 'send kit' not in [s['step'] for s in result['steps']] and not any('--kit' in t for t in lines),
             'device build with %s: no kit sent or named (%s)' % ('the build plan' if none else 'nothing named', lines[-2:]))
    only = T.copy_folder(target, pc, (tmp / 'only').as_posix(), log=log, only=['tru.exe', 'mods/a.drm'])
    c.ok(only['ok'] and only['files'] == 2 and sorted(R.md5_tree((tmp / 'only').as_posix())) == ['mods/a.drm',
                                                                                                    'tru.exe'],
         'copy_folder only=: just these 2 files')
    c.ok(T.json_at('noise {"a": {"b": 1}} log: x.log\n') == {'a': {'b': 1}} and T.json_at('no json') is None,
         'json_at: the object, whatever follows it')


def test_texts(tmp: Path, c: Checks) -> None:
    """remote quoting, the manual way"""
    c.ok(T.rq('~/a b') == '"$HOME"/\'a b\'' and T.rq('/x') == '/x', 'remote paths: home and quoting')
    text = '\n'.join(T.manual_lines())
    c.ok('compatdata/8140/pfx' in text and 'Eidos' in text and 'start the game once' in text.lower(),
         'manual way: prefix, save folder, start once')
    remote = T.Target('h', key='k', port=2222, ssh=['ssh']).argv('true')
    c.ok(remote == ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10', '-i', 'k', '-p', '2222', 'h', 'true'],
         'ssh command line: %s' % remote)
    secret = T.Target('h', key='k', ssh=['ssh'], password='geheim')
    line, env = secret.argv('true'), secret.env()
    c.ok('geheim' not in ' '.join(line) + repr(secret) and '-i' not in line and 'BatchMode=yes' not in line and
         env['SSH_ASKPASS_REQUIRE'] == 'force' and Path(env['SSH_ASKPASS']).is_file() and T.Target('h').env() is None,
         'password login: ssh asks the helper, the password is not on the command line or in a text')
    seen = []
    real_run = T.subprocess.run
    T.subprocess.run = lambda argv, **kw: seen.append(kw) or T.subprocess.CompletedProcess(argv, 0, b'', b'')
    try:
        T.run_remote(T.Target('h', ssh=['ssh']), 'true', 5)
        T.run_remote(T.Target('h', ssh=['ssh']), 'cat', 5, data=b'x')
    finally:
        T.subprocess.run = real_run
    c.ok(seen[0].get('stdin') is T.subprocess.DEVNULL and 'input' not in seen[0] and seen[1].get('input') == b'x'
         and 'stdin' not in seen[1] and seen[0].get('env') is None, 'run_remote: stdin empty without data (Windows ssh.exe waits on a console), '
         'data as input: %s' % [sorted(k) for k in seen])


@tru_find.locked_test
def run(only: list[str] | None = None) -> int:
    """all tests, or only the named ones (parts side by side); exit code 1 on a failure or an unknown name"""
    c = Checks()
    bash = find_bash()
    with tempfile.TemporaryDirectory(prefix='trudlc_remote_') as name:
        tmp = Path(name)
        fake = tmp / 'fake_ssh.py'
        fake.write_text(FAKE_SSH, encoding='utf-8')
        target = T.Target('deck@device', python=sys.executable.replace('\\', '/'), ssh=[sys.executable, str(fake)])
        tests = [('test_receiver', lambda f: test_receiver(f, c)), ('test_texts', lambda f: test_texts(f, c)),
                 ('test_network', lambda f: test_network(f, c)),
                 ('test_drives', lambda f: test_drives(f, c)),
                 ('test_same_result', lambda f: test_same_result(c)),('test_xma_rule', lambda f: test_xma_rule(f, c)),
                 ('test_loader_option', lambda f: test_loader_option(c)), ('test_late_credits', lambda f: test_late_credits(f, c)),
                 ('test_upload_folder', lambda f: test_upload_folder(f, c)),
                 ('test_upload_place', lambda f: test_upload_place(f, c)),
                 ('test_own_folder', lambda f: test_own_folder(f, c)), ('test_build_notes', lambda f: test_build_notes(c))]
        if bash:
            tests += [('test_copy', lambda f: test_copy(f, c, target)),
                      ('test_copy_speed', lambda f: test_copy_speed(c, target)),
                      ('test_quickcheck', lambda f: test_quickcheck(f, c, target)),
                      ('test_device', lambda f: test_device(f, c, target)),
                      ('test_own_exe', lambda f: test_own_exe(f, c, target)),
                      ('test_registry', lambda f: test_registry(f, c, target)),
                      ('test_installed_already', lambda f: test_installed_already(f, c, target)),
                      ('test_installer', lambda f: test_installer_parts(f, c, target))]
        else:
            c.skipped += ['test_copy', 'test_quickcheck', 'test_device', 'test_own_exe', 'test_registry', 'test_installed_already',
                          'test_installer']
        unknown = [name for name in only or [] if name not in [test_name for test_name, _ in tests] + c.skipped]
        if unknown:
            print('no such test: %s' % ', '.join(unknown))
            return 1
        tests = [row for row in tests if not only or row[0] in only]
        undo = env(FAKE_SSH_BASH=bash or '', TRU_RUN_LOG='off')
        try:
            for test_name, test in tests:
                folder = tmp / test_name
                folder.mkdir()
                before = c.count
                test(folder)
                print('  %-18s %d checks' % (test_name, c.count - before))
        finally:
            undo()
    for name in c.skipped:
        print('  %-18s SKIPPED (no POSIX shell: set TRU_TEST_BASH)' % name)
    print('tru_remote selftest: %d checks, %d failed%s -> %s' % (c.count, len(c.fails), ', %d skipped' % len(c.skipped)
                                                                  if c.skipped else '', 'FAIL' if c.fails else 'pass'))
    return 1 if c.fails else 0


if __name__ == '__main__':
    sys.exit(run(sys.argv[1:]))
