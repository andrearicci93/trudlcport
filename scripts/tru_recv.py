#!/usr/bin/env python3
"""Device side of the copy PC -> device (scripts/tru_remote.py sends it over ssh first). Standard library only, Python
3.8+, Linux / SteamOS (Windows for the self test). Prints one JSON line per call; nothing outside DEST is written.

  --extract DEST   read a tar stream from stdin; every file goes to DEST/.trudlc_partial/<path> first and is renamed
                   to DEST/<path> only when all its bytes arrived (a broken stream leaves no half file in DEST).
                   JSON: bytes, seconds (first byte -> end, without the ssh login), mb_s, files, error. Exit 3 when the
                   stream broke off (the files renamed before stay, they are complete).
  --md5 DEST       md5 of every file below DEST (not .trudlc_partial / .trudlc_recv): {"files": {path: md5}};
                   with --names a,b only these paths below DEST (any case; a missing one is left out)
  --cleanup DEST   after a complete copy: remove DEST/.trudlc_partial and DEST/.trudlc_recv (only these two folders)
                   {"removed": [...]}
  --discard        read the stream and drop it (network speed only)
  --info DEST      this device: OS, links (LAN / WLAN with the rates of `iw dev <name> link`), free space of DEST,
                   Python, numpy, whether a systemd inhibitor lock works from this session, and the same-result probe
                   (same_probe: zlib version + md5 of a fixed packed block, ffmpeg version + xma1 decoder); ssh_link =
                   the interface of this ssh connection and the address it comes from (for tru_net.py)
  --places         the game folders of this device (--game PATH, else the ones tru_find.py next to this file finds):
                   {"places": [{"path", "exists", "free_mb" (of the folder or its nearest existing parent), "credits"
                   (Movies/credits_DLC1.bik and credits_DLC2.bik there, any case), "record" (build, time and file count
                   of the install record trudlcport_install.json there, null without one), "store", "exes" (the md5 of tru.exe and
                   tru.exe.*)}], "error"}; reads only
  --drives FOLDER ...  how fast the drives of these folders are: a new folder of its own in each one, there a large file
                   (SPEED_MB, at most SPEED_S seconds) written with fsync and read back, then small files; its own files
                   and that folder are removed. {"drives": [{"path", "drive": {name, model, kind}, "free_mb",
                   "write_mb_s", "read_mb_s", "small_mb_s", "error", "same_as" (a drive measured before)}]}
  --record GAME    the install record in a game folder as it was written, and whether both end credits are there (reads only):
                   {"record": {...} or null, "credits": bool, "stand_in": [the DLC numbers whose movie is a copy of the main
                   game's credits]}
  --same-files GAME    stdin = the manifest of a build export: which of its files the game folder has already with their size
                   and md5 (any case; reads only): {"same": [rel, ...]}
  --own-exe GAME --accept MD5,...   does the game folder have an exe of the player the port's tru.exe can be made from (tru.exe
                   and tru.exe.* by md5)? {"have": name or null, "exes": [the md5 of all of them]}; with --name N
                   --md5sum M stdin = that exe from the player's PC: written as GAME/N when none is there, N is
                   free and its md5 is M. {"have", "written": bool, "why"}
  --find FOLDER --names F,...   the first file with each of these names below FOLDER (any case; reads only), else the Xbox package it is
                   in: {"found": {name: path}}
  --mark-upload DEST   before a copy into the upload folder DEST (its name must be UPLOAD_NAME): DEST/.trudlc_upload
                   says the installer owns the folder - made now, or there before holding only a build export and the
                   copy's working folders. {"owned": bool, "existed": bool, "why": ...}
  --upload-place GAME  where the upload folder goes: next to the game folder (its drive: the import only renames the files),
                   else --home DEST: when that one holds an unfinished upload, when the game's drive differs from the one
                   its parent folder is on, when that folder is not writable or has a foreign UPLOAD_NAME. Makes nothing.
                   {"dest", "beside": bool, "why"}
  --remove-package DEST  the QuickCheck's own test package (a folder run_<date>_<time>): its small / large .bin files and
                   the empty folders; anything else in it keeps the folder. {"removed": bool}
  --remove-upload DEST after the import and its md5 check: DEST goes, but only when its name is UPLOAD_NAME, it is no
                   link, has no wildcard, its marker says owned and it holds only files its build export manifest
                   lists. {"removed": bool, "mb": freed, "why": ...}
"""
from __future__ import annotations

import argparse
import hashlib
import io
import ipaddress
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

PARTIAL = '.trudlc_partial'
HELPER = '.trudlc_recv'
SKIP_DIRS = (PARTIAL, HELPER)
CHUNK = 1 << 20
UPLOAD_NAME = 'trudlc_build'           # the only folder name --remove-upload removes (tru_remote.pc_copy_run's dest)
UPLOAD_HOME = '~/' + UPLOAD_NAME         # it goes there when the game's drive cannot take it (upload_place)
UPLOAD_MARK = '.trudlc_upload'         # the installer's own marker in it (written by --mark-upload)
UPLOAD_SCHEMA = 'trudlc_upload/1'
SPEED_MB, SPEED_S = 256, 5             # the drive test writes and reads so much, or as far as it gets in this time
SPEED_SMALL = (200, 50 * 1000)         # its small files (= tru_remote.QC_SMALL)
SPEED_PREFIX = '.trudlc_speed_'        # its own folder, removed at the end
BUILD_MANIFEST = 'tru_build_manifest.json'   # = tru_platform.BUILD_MANIFEST (the manifest of a build export)
RECORD = 'trudlcport_install.json'           # = tru_setup.RECORD


class TimedReader(io.RawIOBase):
    """stdin counted, the time of the first byte kept"""

    def __init__(self, raw) -> None:
        self.raw, self.count, self.first = raw, 0, None

    def readable(self) -> bool:
        return True

    def readinto(self, buffer) -> int:
        data = self.raw.read(len(buffer))
        if data and self.first is None:
            self.first = time.perf_counter()
        self.count += len(data)
        buffer[:len(data)] = data
        return len(data)


def safe_rel(name: str) -> str | None:
    """a member name as a relative path inside DEST, or None (absolute, '..', empty)"""
    parts = [p for p in name.replace('\\', '/').split('/') if p not in ('', '.')]
    if not parts or name.startswith('/') or ':' in parts[0] or '..' in parts or parts[0] in SKIP_DIRS:
        return None
    return '/'.join(parts)


def extract(dest: str, stream) -> dict:
    """the tar stream into dest, file by file through the partial folder"""
    reader = TimedReader(stream)
    files = skipped = 0
    error = None
    try:
        with tarfile.open(fileobj=io.BufferedReader(reader, CHUNK), mode='r|') as archive:
            for member in archive:
                rel = safe_rel(member.name)
                if member.isdir():
                    continue
                if rel is None or not member.isfile():
                    skipped += 1
                    continue
                _receive(dest, rel, member, archive.extractfile(member))
                files += 1
    except (tarfile.TarError, EOFError, OSError, ValueError) as exc:
        error = '%s: %s' % (type(exc).__name__, exc)
    end = time.perf_counter()
    seconds = end - (reader.first or end)
    return dict(bytes=reader.count, seconds=round(seconds, 3), files=files, skipped=skipped, error=error,
                mb_s=round(reader.count / 1e6 / seconds, 2) if seconds > 0 else None)


def _receive(dest: str, rel: str, member: tarfile.TarInfo, source) -> None:
    """one file: write into the partial folder, check the size, then rename into place"""
    temp = os.path.join(dest, PARTIAL, *rel.split('/'))
    os.makedirs(os.path.dirname(temp), exist_ok=True)
    size = 0
    with open(temp, 'wb') as out:
        while True:
            data = source.read(CHUNK)
            if not data:
                break
            out.write(data)
            size += len(data)
    if size != member.size:
        raise EOFError('%s: %d of %d bytes' % (rel, size, member.size))
    final = os.path.join(dest, *rel.split('/'))
    os.makedirs(os.path.dirname(final), exist_ok=True)
    os.replace(temp, final)
    os.utime(final, (member.mtime, member.mtime))


def md5_tree(dest: str) -> dict:
    """{relative path: md5} of every file below dest (the partial and helper folders left out)"""
    found = {}
    for base, dirs, names in os.walk(dest):
        if base == dest:
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in names:
            path = os.path.join(base, name)
            digest = hashlib.md5()
            with open(path, 'rb') as handle:
                for block in iter(lambda: handle.read(CHUNK), b''):
                    digest.update(block)
            found[os.path.relpath(path, dest).replace(os.sep, '/')] = digest.hexdigest()
    return found


def md5_names(dest: str, names: list[str]) -> dict:
    """{relative path as asked: md5} of the named files below dest (case-insensitive like the game folder on Linux);
    a missing file is not listed"""
    found = {}
    for rel in names:
        path = dest
        for part in [p for p in rel.replace('\\', '/').split('/') if p]:
            path = _child(path, part)
        if os.path.isfile(path):
            found[rel] = md5_of(path)
    return found


def same_files(game: str, rows: list[dict]) -> dict:
    """the files of a build export manifest (rel, size, md5) the game folder has already; only a file of the same size is
    read"""
    game = os.path.expanduser(game)
    same = []
    for row in rows:
        path = game
        for part in row['rel'].split('/'):
            path = _child(path, part)
        if os.path.isfile(path) and os.path.getsize(path) == row['size'] and md5_of(path) == row['md5']:
            same.append(row['rel'])
    return dict(same=same)


def find_files(folder: str, names: list[str]) -> dict[str, str]:
    """name: path of the first file with each of these names below folder, in any case; reads only"""
    want, found = {name.lower(): name for name in names}, {}
    for base, _dirs, files in os.walk(folder, followlinks=True):
        for name in files:
            if name.lower() in want:
                found.setdefault(want[name.lower()], os.path.join(base, name))
    return found


def find_xbox(folder: str, names: list[str]) -> dict[str, str]:
    """find_files; what is not found so is looked for in the Xbox packages (then the path is the package) and in the title update folder of
    the content tree folder lies in, with tru_packages.py next to this file (in the installer's tree)"""
    found = find_files(folder, names)
    missing = [name for name in names if name not in found]
    if not missing or not os.path.isdir(folder):
        return found
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import tru_packages
    except ImportError:
        return found
    found.update(tru_packages.wanted(folder, names=missing))
    packages = tru_packages.search(tru_packages.package_folders(folder), missing)
    return dict({name: source.path for name, source in packages.take.items()}, **found)


def exe_md5s(game: str) -> dict[str, str]:
    """name: md5 of every tru.exe / tru.exe.* in the game folder; reads only"""
    names = sorted(os.listdir(game)) if os.path.isdir(game) else []
    return {n: md5_of(os.path.join(game, n)) for n in names
            if n.lower().startswith('tru.exe') and os.path.isfile(os.path.join(game, n))}


def own_exe(exes: dict[str, str], accept: list[str]) -> str | None:
    """the name of the first of these exes (exe_md5s) with one of these md5"""
    return next((name for name, md5 in exes.items() if md5 in accept), None)


def take_exe(game: str, accept: list[str], name: str, md5: str, data: bytes) -> dict:
    """the player's exe from the PC as game/name: only when none is there, never over another file"""
    have = own_exe(exe_md5s(game), accept)
    path = _child(game, name)
    if have:
        return dict(have=have, written=False, why='there already')
    if not os.path.isdir(game) or os.path.basename(name) != name or os.path.lexists(path):
        return dict(have=None, written=False, why='%s cannot be written there (no such folder, or the name is taken)' % name)
    if hashlib.md5(data).hexdigest() != md5:
        return dict(have=None, written=False, why='it did not arrive whole')
    part = path + '.trudlc_partial'
    with open(part, 'wb') as handle:
        handle.write(data)
    os.replace(part, path)
    return dict(have=name, written=True, why='from the PC')


def md5_of(path: str) -> str:
    """md5 of a file"""
    digest = hashlib.md5()
    with open(path, 'rb') as handle:
        for block in iter(lambda: handle.read(CHUNK), b''):
            digest.update(block)
    return digest.hexdigest()


def _child(folder: str, name: str) -> str:
    """folder/name, or the entry of folder with the same name in another case"""
    path = os.path.join(folder, name)
    if os.path.exists(path) or not os.path.isdir(folder):
        return path
    return next((os.path.join(folder, n) for n in os.listdir(folder) if n.lower() == name.lower()), path)


def cleanup(dest: str) -> dict:
    """the two working folders of a copy below dest, and nothing else (the files in dest stay)"""
    removed = []
    for name in SKIP_DIRS:
        path = os.path.join(dest, name)
        if os.path.isdir(path) and not os.path.islink(path):
            shutil.rmtree(path)
            removed.append(path)
    return dict(removed=removed)


def upload_refusal(dest: str) -> str | None:
    """why dest is not an upload folder this tool may own / remove: another name, a wildcard, a link; None = fine"""
    if any(char in dest for char in '*?['):
        return 'a wildcard in the path'
    if os.path.basename(os.path.normpath(dest)) != UPLOAD_NAME:
        return 'not the upload folder %s' % UPLOAD_NAME
    if os.path.islink(os.path.normpath(dest)):
        return 'a link'
    return None


def upload_place(game: str, home: str = UPLOAD_HOME) -> dict:
    """where the build goes on this device (see --upload-place): next to the game folder, else home; makes nothing"""
    home = os.path.expanduser(home)
    game = os.path.realpath(os.path.expanduser(game))
    parent = os.path.dirname(game)
    beside = os.path.join(parent, UPLOAD_NAME)
    why = None
    if read_json(os.path.join(home, UPLOAD_MARK)).get('owned'):
        why = 'an unfinished upload is there'
    elif not os.path.isdir(game):
        why = 'no game folder'
    elif os.stat(game).st_dev != os.stat(parent).st_dev:
        why = 'the folder next to the game is on another drive'
    elif not os.access(parent, os.W_OK):
        why = 'the folder next to the game is not writable'
    elif os.path.lexists(beside) and (upload_refusal(beside) or not _only_export(beside)[0]):
        why = 'there is a folder of that name next to the game that is not the installer\'s'
    dest = home if why else beside
    return dict(dest=dest.replace(os.sep, '/'), beside=why is None, why=why or 'on the drive of the game')


def remove_package(dest: str) -> dict:
    """the test package of a QuickCheck after its copy: only its own file names, then the empty folders"""
    dest = os.path.normpath(os.path.expanduser(dest))
    if not re.fullmatch(r'run_\d{8}_\d{6}', os.path.basename(dest)) or os.path.islink(dest):
        return dict(removed=False, why='not a test package folder')
    for part in ('small', 'large'):
        folder = os.path.join(dest, part)
        if os.path.isdir(folder) and not os.path.islink(folder):
            remove_files(folder, [name for name in os.listdir(folder) if re.fullmatch(part[0] + r'\d{3}\.bin', name)])
    remove_files(dest, [])
    left = os.path.isdir(dest)
    return dict(removed=not left, why='other files in it' if left else 'the package only')


def mark_upload(dest: str) -> dict:
    """the marker before a copy into dest: owned when the folder is made now, or was there with only a build export
    (its manifest, the files it lists) and the copy's working folders; another folder of that name is never owned"""
    refused = upload_refusal(dest)
    if refused:
        return dict(owned=False, existed=os.path.isdir(dest), why=refused)
    existed = os.path.isdir(dest)
    owned, why = True, 'made by the installer now'
    if existed:
        owned, why = _only_export(dest)
    ours = sorted(installer_files(dest)) if existed and owned else []    # before the copy brings another manifest
    os.makedirs(dest, exist_ok=True)
    marker = os.path.join(dest, UPLOAD_MARK)
    if owned or not os.path.isfile(marker):
        with open(marker, 'w', encoding='utf-8') as out:
            json.dump(dict(schema=UPLOAD_SCHEMA, owned=owned, existed=existed, why=why, files=ours,
                           time=time.strftime('%Y-%m-%dT%H:%M:%S')), out)
    return dict(owned=owned, existed=existed, why=why)


def _only_export(dest: str) -> tuple[bool, str]:
    """(True, why) when an existing dest holds only what the installer puts there: a build export (its manifest and
    the files it lists), the copy's working folders and the marker"""
    if read_json(os.path.join(dest, UPLOAD_MARK)).get('owned'):
        return True, 'marked by the installer before'
    foreign = foreign_content(dest)
    if foreign:
        return False, 'there before, %s: not the installer\'s' % foreign
    return True, 'there before, holding only a build export (an earlier run of the installer)'


def read_json(path: str) -> dict:
    """the JSON object in a file, {} when it is missing or not readable"""
    try:
        with open(path, encoding='utf-8') as handle:
            found = json.load(handle)
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def installer_files(dest: str) -> set:
    """the files the installer itself put into dest: those the build export manifest there lists and those of earlier
    exports (the marker names them; a build without ModLoader after one with it leaves such files)"""
    rows = read_json(os.path.join(dest, BUILD_MANIFEST)).get('files') or []
    listed = {row['rel'] for row in rows if isinstance(row, dict) and 'rel' in row}
    return listed | set(read_json(os.path.join(dest, UPLOAD_MARK)).get('files') or [])


def foreign_content(dest: str) -> str | None:
    """what in dest is not from the installer: no readable build export manifest, or the first file that neither it nor
    an earlier export lists (the copy's working folders and the marker are fine); None = only files of the installer"""
    if not read_json(os.path.join(dest, BUILD_MANIFEST)).get('files'):
        return 'without a build export manifest'
    allowed = installer_files(dest) | {BUILD_MANIFEST, UPLOAD_MARK}
    for rel in md5_free_list(dest):
        if rel not in allowed:
            return 'with a file the build export does not list: %s' % rel
    return None


def md5_free_list(dest: str) -> list:
    """every file below dest as a relative path (the working folders left out), without reading the files"""
    found = []
    for base, dirs, names in os.walk(dest):
        if base == dest:
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        found += [os.path.relpath(os.path.join(base, name), dest).replace(os.sep, '/') for name in names]
    return found


def remove_upload(dest: str) -> dict:
    """the upload folder after a finished import: removed only when upload_refusal finds nothing, its marker says the
    installer owns it and it holds only the build export (nothing else is touched)"""
    refused = upload_refusal(dest)
    marker = os.path.join(dest, UPLOAD_MARK)
    if refused:
        return dict(removed=False, mb=0, why=refused)
    if not os.path.isdir(dest):
        return dict(removed=False, mb=0, why='not there')
    try:
        with open(marker, encoding='utf-8') as handle:
            mark = json.load(handle)
    except (OSError, ValueError):
        return dict(removed=False, mb=0, why='no marker of the installer in it')
    if mark.get('schema') != UPLOAD_SCHEMA or not mark.get('owned'):
        return dict(removed=False, mb=0, why='the marker says the folder is not the installer\'s (%s)' % mark.get('why'))
    foreign = foreign_content(dest)                    # looked at again: a file may have come after the marker
    if foreign:
        return dict(removed=False, mb=0, why='the folder is %s' % foreign)
    size = 0
    for base, _dirs, names in os.walk(dest):
        for name in names:
            try:
                size += os.path.getsize(os.path.join(base, name))
            except OSError:
                pass
    shutil.rmtree(dest)
    return dict(removed=True, mb=round(size / 1e6), why='marked by the installer')


def discard(stream) -> dict:
    """read and drop the stream (network only)"""
    reader = TimedReader(stream)
    while reader.read(CHUNK):
        pass
    end = time.perf_counter()
    seconds = end - (reader.first or end)
    return dict(bytes=reader.count, seconds=round(seconds, 3),
                mb_s=round(reader.count / 1e6 / seconds, 2) if seconds > 0 else None)


def run(cmd: list[str], timeout: int = 20) -> tuple[int, str]:
    """exit code and output of a small read-only command"""
    try:
        out = subprocess.run(cmd, capture_output=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        return 99, str(exc)
    return out.returncode, (out.stdout + out.stderr).decode('utf-8', 'replace')


def read_text(path: str) -> str:
    """a small text file, '' when unreadable"""
    try:
        with open(path, encoding='utf-8') as handle:
            return handle.read().strip()
    except OSError:
        return ''


def wlan_rates(name: str) -> dict | None:
    """rx / tx bitrate, frequency and signal of a WLAN link (iw), None without iw"""
    code, text = run(['iw', 'dev', name, 'link'])
    if code != 0:
        return None
    rates = {}
    for line in text.splitlines():
        line = line.strip()
        for key in ('rx bitrate', 'tx bitrate', 'freq', 'signal'):
            if line.startswith(key + ':'):
                rates[key.replace(' ', '_')] = line.split(':', 1)[1].strip()
    return rates


def links(net: str = '/sys/class/net') -> list:
    """network links of this Linux device: name, kind (lan / wlan), state, speed (Mbit/s), WLAN rates"""
    if not os.path.isdir(net):
        return []
    rows = []
    for name in sorted(os.listdir(net)):
        if name == 'lo':
            continue
        base = os.path.join(net, name)
        wireless = os.path.isdir(os.path.join(base, 'wireless'))
        speed = read_text(os.path.join(base, 'speed'))
        row = dict(name=name, kind='wlan' if wireless else 'lan', state=read_text(os.path.join(base, 'operstate')),
                   speed=int(speed) if speed.lstrip('-').isdigit() and int(speed) > 0 else None)
        if wireless and row['state'] == 'up':
            row['wlan'] = wlan_rates(name)
        rows.append(row)
    return rows


def same_address(one: str, other: str) -> bool:
    """the same IP address (an IPv4 one may come as ::ffff:a.b.c.d; a scope %... is left out)"""
    try:
        pair = [ipaddress.ip_address(text.split('%', 1)[0]) for text in (one, other)]
    except ValueError:
        return False
    plain = [getattr(address, 'ipv4_mapped', None) or address for address in pair]
    return plain[0] == plain[1]


def interface_of(address: str, text: str) -> str | None:
    """the interface that holds this address in the output of "ip -o addr show"
    ('2: enp4s0    inet <address>/24 brd ... scope global enp4s0 ...')"""
    for line in text.splitlines():
        words = line.split()
        if len(words) > 3 and words[2] in ('inet', 'inet6') and same_address(words[3].split('/', 1)[0], address):
            return words[1].split('@', 1)[0]
    return None


def link_with(address: str, net: str = '/sys/class/net') -> dict | None:
    """the network link of this Linux device that holds this address; without "ip" the only wired / WLAN link that is
    up, None when that is not clear"""
    rows = links(net)
    code, text = run(['ip', '-o', 'addr', 'show'])
    if code == 0:
        name = interface_of(address, text)
        return next((row for row in rows if row['name'] == name), None)
    up = [row for row in rows if row['state'] == 'up' and (row['speed'] or row['kind'] == 'wlan')]
    return up[0] if len(up) == 1 else None


def ssh_link(net: str = '/sys/class/net') -> dict:
    """the interface this ssh connection comes in on (read only): client = the address of the other side as this device
    sees it, link = name, kind, state, speed (Mbit/s), wlan (iw: rates, signal, frequency)"""
    words = os.environ.get('SSH_CONNECTION', '').split()      # client address, client port, own address, own port
    if len(words) != 4:
        return dict(error='no ssh connection')
    link = link_with(words[2], net)
    return dict(client=words[0], link=link) if link else dict(client=words[0], error='interface not found')


def numpy_version() -> str | None:
    """numpy of this Python, None when missing"""
    try:
        import numpy
    except ImportError:
        return None
    return numpy.__version__


def keep_awake_check() -> dict:
    """can this session hold an idle:sleep lock (the copy / build lock of tru_awake.py)"""
    if not shutil.which('systemd-inhibit'):
        return dict(ok=False, detail='no systemd-inhibit')
    code, text = run(['systemd-run', '--user', '--pipe', '--wait', '--collect', '--quiet', 'systemd-inhibit',
                      '--what=idle:sleep', '--who=trudlc', '--why=check', 'true'])
    return dict(method='systemd-run --user + systemd-inhibit', ok=code == 0, detail=text.strip()[:200])


PROBE_SIZE = 256 * 1024   # one CDRM block


def probe_bytes() -> bytes:
    """compressible, deterministic data shaped like a DRM block (small structs, repeats, some noise)"""
    out = bytearray()
    state = 20261220
    while len(out) < PROBE_SIZE:
        state = (state * 1103515245 + 12345) & 0x7fffffff
        out += (state % 251).to_bytes(1, 'little') * (1 + state % 7) + b'\x00\x00\x80\x3f' + bytes(state % 5)
    return bytes(out[:PROBE_SIZE])


def ffmpeg_probe() -> dict:
    """the ffmpeg the build would use (TRU_FFMPEG, else PATH): version line, xma1 decoder present"""
    found = os.environ.get('TRU_FFMPEG') or shutil.which('ffmpeg')
    if not found:
        return dict(found=False)
    code, text = run([found, '-hide_banner', '-version'])
    version = text.splitlines()[0].split(' Copyright')[0].strip() if text else ''
    code_dec, decoders = run([found, '-hide_banner', '-decoders'])
    xma1 = code_dec == 0 and any(line.split()[1:2] == ['xma1'] for line in decoders.splitlines() if line.strip())
    return dict(found=code == 0, path=found, version=version, xma1=xma1)


def same_probe() -> dict:
    """will this device build the same files as another one? Measured 20.12.2026 (full build PC vs Steam Machine): another
    zlib packs the DRMs into other bytes of the same content; another ffmpeg decodes the Xbox audio into minimally other
    samples (SNR >= 80 dB, not audible). The encoder gives the same bytes everywhere."""
    import zlib
    packed = zlib.compress(probe_bytes(), 9)
    return dict(zlib=dict(version=zlib.ZLIB_RUNTIME_VERSION, packed_md5=hashlib.md5(packed).hexdigest()),
                ffmpeg=ffmpeg_probe())


def info(dest: str) -> dict:
    """this device for the QuickCheck"""
    os.makedirs(dest, exist_ok=True)
    usage = shutil.disk_usage(dest)
    pretty = read_text('/etc/os-release').split('PRETTY_NAME=', 1)[-1].split('\n', 1)[0].strip('"')
    return dict(host=platform.node(), os=pretty or platform.platform(), python=platform.python_version(),
                numpy=numpy_version(), free_mb=round(usage.free / 1e6), links=links(), ssh_link=ssh_link(),
                keep_awake=keep_awake_check() if sys.platform.startswith('linux') else None, same=same_probe())


CREDIT_FILES = ('credits_dlc1.bik', 'credits_dlc2.bik')


def free_mb_at(path: str) -> int | None:
    """free MB of the file system path lies on (its nearest existing parent when it is not there); None when no
    parent exists"""
    probe = os.path.abspath(os.path.expanduser(path))
    while not os.path.exists(probe):
        parent = os.path.dirname(probe)
        if parent == probe:
            return None
        probe = parent
    return round(shutil.disk_usage(probe).free / 1e6)


def has_credits(game: str) -> bool:
    """both end credit films in <game>/Movies (any case: Linux file systems)"""
    try:
        movies = next((os.path.join(game, e) for e in os.listdir(game) if e.lower() == 'movies'), None)
        names = {e.lower() for e in os.listdir(movies)} if movies else set()
    except OSError:
        return False
    return all(name in names for name in CREDIT_FILES)


def stand_in_credits(game: str) -> list[str]:
    """the DLC numbers whose end credits here are a copy of the main game's (credits_convert.py next to this file)"""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import credits_convert
        return [number for number in ('1', '2') if credits_convert.is_stand_in(game, number)]
    except (ImportError, OSError):
        return []


def install_record(game: str) -> dict | None:
    """build, time and file count of the install record in a game folder; None without a readable one"""
    record = read_json(os.path.join(game, RECORD))
    if not record.get('files'):
        return None
    return dict(build=record.get('build'), time=record.get('time'), files=len(record['files']))


def loader_code(game: str) -> str | None:
    """tru_find.modloader_state of a game folder (found / no_bink / rad_bink / no_asi); None without tru_find next to this
    file or without the folder"""
    if not os.path.isdir(game):
        return None
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import tru_find
        return tru_find.modloader_state(game)[1]
    except (ImportError, OSError):
        return None


def places(game: str | None = None) -> dict:
    """the game folders of this device with their free space, credits and install record (read only); game = the one of the settings,
    else every one tru_find.py (next to this file, in the installer's tree) finds"""
    found, error = [], None
    if game:
        found = [dict(path=os.path.expanduser(game), store=None)]
    else:
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import tru_find
            found = [dict(path=g['path'], store=g.get('store')) for g in tru_find.games()]
        except (ImportError, OSError, KeyError) as exc:
            error = 'no game search here (%s)' % exc
    out = [dict(path=p['path'], exists=os.path.isdir(p['path']), free_mb=free_mb_at(p['path']),
                credits=has_credits(p['path']), record=install_record(p['path']), store=p['store'],
                modloader=loader_code(p['path']), exes=sorted(set(exe_md5s(p['path']).values())),
                upload_beside=upload_place(p['path'])['beside']) for p in found]
    return dict(places=out, error=error)


def drive_of(path: str, sysfs: str = '/sys') -> dict:
    """the drive a path lies on: name (sda), model, kind = card (SD card, also in a USB reader) / usb / internal / None
    (not Linux, or a drive the system does not describe)"""
    device = os.stat(path).st_dev
    node = '%s/dev/block/%d:%d' % (sysfs, os.major(device), os.minor(device)) if hasattr(os, 'major') else ''
    if not os.path.exists(node):
        return dict(name=None, model=None, kind=None)
    real = os.path.realpath(node)
    if os.path.exists(os.path.join(real, 'partition')):
        real = os.path.dirname(real)
    name = os.path.basename(real)
    model = read_text(os.path.join(real, 'device', 'model')) or read_text(os.path.join(real, 'device', 'name'))
    return dict(name=name, model=model or None, kind=drive_kind(name, model, real))


def drive_kind(name: str, model: str, real: str) -> str | None:
    """card / usb / internal from the name, the model and the place in /sys of a block device"""
    if name.startswith('mmcblk') or any(word in model.upper() for word in ('SD/MMC', 'CARD', 'CRW')):
        return 'card'
    if '/usb' in real.replace(os.sep, '/'):
        return 'usb'
    return 'internal' if name.startswith(('nvme', 'sd')) else None


def speed(amount: int, seconds: float) -> float | None:
    """MB/s"""
    return round(amount / 1e6 / seconds, 1) if seconds > 0 else None


def write_speed(path: str) -> tuple[int, float]:
    """(bytes, seconds): one large file written, every block brought to the drive (fsync), not only into memory"""
    block, done = os.urandom(16 * CHUNK), 0
    start = time.perf_counter()
    with open(path, 'wb', buffering=0) as out:
        while done < SPEED_MB * CHUNK and time.perf_counter() - start < SPEED_S:
            done += out.write(block)
            os.fsync(out.fileno())
    return done, time.perf_counter() - start


def read_speed(path: str) -> tuple[int, float]:
    """(bytes, seconds): that file read back from the drive; (0, 0) where the system cannot forget its copy in memory
    (no posix_fadvise: Windows)"""
    if not hasattr(os, 'posix_fadvise'):
        return 0, 0.0
    done = 0
    with open(path, 'rb', buffering=0) as source:
        os.posix_fadvise(source.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
        start = time.perf_counter()
        while time.perf_counter() - start < SPEED_S:
            data = source.read(CHUNK)
            if not data:
                break
            done += len(data)
    return done, time.perf_counter() - start


def small_speed(folder: str, names: list[str]) -> tuple[int, float]:
    """(bytes, seconds): the small files written like an import writes them, one after the other, and then all brought
    to the drive"""
    data, done = os.urandom(SPEED_SMALL[1]), 0
    paths = [os.path.join(folder, name) for name in names]
    start = time.perf_counter()
    for path in paths:
        with open(path, 'wb', buffering=0) as out:
            done += out.write(data)
    if run(['sync', '-f', folder], 60)[0] != 0:         # the whole file system at once; without that program one by one
        for path in paths:
            with open(path, 'rb+', buffering=0) as out:
                os.fsync(out.fileno())
    return done, time.perf_counter() - start


def drive_speed(folder: str) -> dict:
    """write, read and small files in MB/s on the drive of folder, in a new folder of its own there; only the files it
    wrote and that folder are removed again"""
    folder = os.path.abspath(os.path.expanduser(folder))
    out = dict(path=folder, free_mb=free_mb_at(folder), write_mb_s=None, read_mb_s=None, small_mb_s=None, error=None)
    large, small = 'large.bin', ['small%03d.bin' % number for number in range(SPEED_SMALL[0])]
    own = None
    try:
        out['drive'] = drive_of(folder)
        if (out['free_mb'] or 0) < 4 * SPEED_MB:
            return dict(out, error='less than %d MB free' % (4 * SPEED_MB))
        own = tempfile.mkdtemp(prefix=SPEED_PREFIX, dir=folder)
        out['write_mb_s'] = speed(*write_speed(os.path.join(own, large)))
        out['read_mb_s'] = speed(*read_speed(os.path.join(own, large)))
        out['small_mb_s'] = speed(*small_speed(own, small))
    except OSError as exc:
        out['error'] = '%s: %s' % (type(exc).__name__, exc.strerror)
    finally:
        if own:
            remove_files(own, [large] + small)
    return out


def remove_files(folder: str, names: list[str]) -> None:
    """these files and then the empty folder; what cannot be removed stays"""
    for name in names:
        try:
            os.remove(os.path.join(folder, name))
        except OSError:
            continue
    try:
        os.rmdir(folder)
    except OSError:
        return


def drive_speeds(folders: list[str]) -> dict:
    """drive_speed for each folder; one on a drive that was measured already only names it (same_as)"""
    rows, seen = [], {}
    for folder in folders:
        try:
            device = os.stat(os.path.expanduser(folder)).st_dev
        except OSError as exc:
            rows.append(dict(path=folder, error='%s: %s' % (type(exc).__name__, exc.strerror)))
            continue
        if device in seen:
            rows.append(dict(seen[device], path=os.path.expanduser(folder), same_as=seen[device]['path']))
            continue
        seen[device] = drive_speed(folder)
        rows.append(seen[device])
    return dict(drives=rows)


def main(argv: list[str] | None = None) -> int:
    """one mode, one JSON line"""
    ap = argparse.ArgumentParser(prog='tru_recv.py', description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument('--extract', metavar='DEST')
    group.add_argument('--md5', metavar='DEST')
    group.add_argument('--discard', action='store_true')
    group.add_argument('--info', metavar='DEST')
    group.add_argument('--cleanup', metavar='DEST')
    group.add_argument('--places', action='store_true')
    group.add_argument('--drives', metavar='FOLDER', nargs='+')
    group.add_argument('--record', metavar='GAME')
    group.add_argument('--same-files', metavar='GAME')
    group.add_argument('--own-exe', metavar='GAME')
    group.add_argument('--mark-upload', metavar='DEST')
    group.add_argument('--remove-upload', metavar='DEST')
    group.add_argument('--upload-place', metavar='GAME')
    group.add_argument('--remove-package', metavar='DEST')
    group.add_argument('--find', metavar='FOLDER')
    ap.add_argument('--home', default=UPLOAD_HOME, help='with --upload-place: the folder when the game\'s drive cannot take it')
    ap.add_argument('--names', help='with --md5: only these paths below DEST, comma separated; with --find: the file names')
    ap.add_argument('--game', help='with --places: this game folder instead of a search')
    ap.add_argument('--accept', default='', help='with --own-exe: the md5 of the exes that count, comma separated')
    ap.add_argument('--name', help='with --own-exe: the name the exe on stdin gets')
    ap.add_argument('--md5sum', help='with --own-exe --name: its md5')
    args = ap.parse_args(argv)
    code = 0
    if args.extract:
        os.makedirs(args.extract, exist_ok=True)
        result = extract(args.extract, sys.stdin.buffer)
        code = 3 if result['error'] else 0
    elif args.md5 and args.names:
        result = dict(files=md5_names(args.md5, [n for n in args.names.split(',') if n]))
    elif args.md5:
        result = dict(files=md5_tree(args.md5) if os.path.isdir(args.md5) else {})
    elif args.cleanup:
        result = cleanup(args.cleanup)
    elif args.discard:
        result = discard(sys.stdin.buffer)
    elif args.places:
        result = places(args.game)
    elif args.drives:
        result = drive_speeds(args.drives)
    elif args.record:
        game = os.path.expanduser(args.record)
        result = dict(record=read_json(os.path.join(game, RECORD)) or None, credits=has_credits(game), stand_in=stand_in_credits(game))
    elif args.same_files:
        result = same_files(args.same_files, json.load(sys.stdin)['files'])
    elif args.own_exe:
        game, accept = os.path.expanduser(args.own_exe), args.accept.split(',')
        if args.name:
            result = take_exe(game, accept, args.name, args.md5sum, sys.stdin.buffer.read())
        else:
            exes = exe_md5s(game)
            result = dict(have=own_exe(exes, accept), exes=sorted(set(exes.values())))
    elif args.mark_upload:
        result = mark_upload(os.path.expanduser(args.mark_upload))
    elif args.upload_place:
        result = upload_place(args.upload_place, args.home)
    elif args.remove_package:
        result = remove_package(args.remove_package)
    elif args.find:
        result = dict(found=find_xbox(os.path.expanduser(args.find), (args.names or '').split(',')))
    elif args.remove_upload:
        result = remove_upload(os.path.expanduser(args.remove_upload))
    else:
        result = info(args.info)
    print(json.dumps(result), flush=True)
    return code


if __name__ == '__main__':
    sys.exit(main())
