#!/usr/bin/env python3
"""ModLoader for install_dlc.py (--modloader): without it the game does not read mods/ and the DLC does not appear.

The release file of the project (GitHub, VERSION) is taken from a given file, the cache (build/modloader/) or downloaded, and
used only with its SHA-256. A game folder that has a ModLoader already (tru_find.modloader_state) is left as it is; a file that
has to give way (the game's own binkw32.dll) is renamed to <name>.before_trudlcport_<time>. Nothing is deleted.

  python -I scripts/tru_modloader.py --selftest      made-up release files, no network
"""
from __future__ import annotations

import hashlib
import io
import os
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import tru_find  # noqa: E402

VERSION = 'v1.2'
PAGE = tru_find.MODLOADER_URL
NAME = 'ModLoader.zip'
URL = '%s/download/%s/%s' % (PAGE, VERSION, NAME)
SIZE = 1313604
SHA256 = 'a97c23fb0d13ba7fcaea0c92ce9396e8d6579bce9d22f314b07dcfc55fce521b'     # the release file, measured 12.12.2026
ASI, PROXY = 'ModLoader.asi', 'binkw32.dll'
CACHE = HERE.parent / 'build' / 'modloader'
TIMEOUT_S = 60


class Problem(Exception):
    """ModLoader cannot be had as asked; nothing was written"""


def needed(game: str | Path) -> list[str]:
    """the files the game folder lacks: none with a ModLoader there, only the .asi beside another ASI loader's
    binkw32.dll, else both"""
    _ok, code = tru_find.modloader_state(str(game))
    if code == 'found':
        return []
    if code == 'no_asi':
        return [ASI]
    return [PROXY] + ([] if child(Path(game), ASI).is_file() else [ASI])


def child(folder: Path, name: str) -> Path:
    """folder/name, or the entry of the same name in another case (Linux)"""
    if (folder / name).exists():
        return folder / name
    return next((p for p in folder.iterdir() if p.name.lower() == name.lower()), folder / name)


def cached(cache: Path = CACHE, sha256: str = SHA256) -> bool:
    """the right release file is there already: nothing to download"""
    path = cache / VERSION / NAME
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == sha256


def download(url: str) -> bytes:
    """the bytes behind url"""
    tru_find.guard_download(url)
    with urllib.request.urlopen(url, timeout=TIMEOUT_S) as answer:
        return answer.read()


def release(source: str = '', offline: bool = False, cache: Path = CACHE, get: Callable[[str], bytes] = download,
            sha256: str = SHA256) -> tuple[bytes, str]:
    """(the release file, where it came from): source (a file), else the cache, else downloaded into the cache"""
    kept = cache / VERSION / NAME
    if source:
        path = Path(source)
        if not path.is_file():
            raise Problem('ModLoader: %s is not there' % path)
        return checked(path.read_bytes(), str(path), sha256), str(path)
    if cached(cache, sha256):
        return kept.read_bytes(), 'cache'
    if offline:
        raise Problem('ModLoader is missing and --offline forbids the download: get %s from %s, then --modloader FILE' % (
            NAME, PAGE))
    try:
        data = get(URL)
    except OSError as exc:
        raise Problem('ModLoader: the download of %s failed (%s)' % (URL, exc)) from exc
    checked(data, URL, sha256)
    kept.parent.mkdir(parents=True, exist_ok=True)
    kept.write_bytes(data)
    return data, URL


def checked(data: bytes, origin: str, sha256: str) -> bytes:
    """data when it is the release file, else a Problem"""
    found = hashlib.sha256(data).hexdigest()
    if found != sha256:
        raise Problem('ModLoader: %s has SHA-256 %s, expected %s (%s): not used' % (origin, found, sha256, VERSION))
    return data


def put(game: Path, names: list[str], data: bytes, stamp: str) -> list[str]:
    """these files of the release file into the game folder; a file there before is renamed first. Lines for the log"""
    lines = []
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        members = {os.path.basename(m).lower(): m for m in archive.namelist() if not m.endswith('/')}
        payload = {name: archive.read(members[name.lower()]) for name in names}
    for name, content in payload.items():
        target = child(game, name)
        fresh = game / (name + '.new_' + stamp)
        fresh.write_bytes(content)
        if target.exists():
            kept = target.with_name('%s.before_trudlcport_%s' % (target.name, stamp))
            os.rename(target, kept)
            lines.append('ModLoader: the %s of the game kept as %s' % (target.name, kept.name))
        os.rename(fresh, target)
        lines.append('ModLoader: %s installed (%s)' % (target.name, VERSION))
    return lines


def add(game: str | Path, source: str = '', offline: bool = False, check: bool = False, **more) -> list[str]:
    """ModLoader into the game folder when it lacks it; check = only say what would happen. Lines for the log"""
    names = needed(game)
    if not names:
        return ['ModLoader: there already']
    if check:
        return ['ModLoader: missing (%s), the install adds it (%s, %.1f MB)' % (', '.join(names), source or URL, SIZE / 1e6)]
    data, origin = release(source, offline, **more)
    return ['ModLoader %s from %s, SHA-256 right' % (VERSION, origin)] + put(Path(game), names, data, time.strftime('%Y%m%d_%H%M%S'))


# ------------------------------------------------------------------ self-test
def _extras_order(game: Path, given: Path, sha: str) -> list[str]:
    """install_dlc.py --extras-only --modloader with stand-ins for the build and the extras: what is there when the plugin goes
    in"""
    import argparse
    import types
    import install_dlc
    game.mkdir()
    (game / 'tru.exe').write_bytes(b'MZ')
    seen: list[str] = []

    def install(folder: str, *_more: object) -> list[str]:
        """the stand-in of tru_extras.install"""
        seen.extend((['loader'] if (Path(folder) / ASI).is_file() and (Path(folder) / PROXY).is_file() else []) + ['plugin'])
        return []
    extras = types.SimpleNamespace(install=install, remove=lambda *_a: [], check_data=lambda *_a: [])
    stand = dict(load_record=lambda _g: dict(extras={}), plan_extras=lambda *_a, **_k: (extras, [dict(extra=dict(id='x'))], [], []),
                 verify=lambda *_a: [], stop_if_running=lambda _g: None)
    kept = {name: getattr(install_dlc, name) for name in stand}
    mine = sys.modules.get('tru_modloader')
    sys.modules['tru_modloader'] = types.SimpleNamespace(Problem=Problem, add=lambda folder, source, offline, check: add(
        folder, source, offline, check, sha256=sha))
    args = argparse.Namespace(extra=['x'], no_extra=[], check=False, modloader=str(given), offline=True)
    try:
        for name, value in stand.items():
            setattr(install_dlc, name, value)
        install_dlc.extras_only(args, str(game))
    except SystemExit as done:
        if done.code:
            seen.append('exit %s' % done.code)
    finally:
        for name, value in kept.items():
            setattr(install_dlc, name, value)
        if mine is None:
            del sys.modules['tru_modloader']
        else:
            sys.modules['tru_modloader'] = mine
    return seen


@tru_find.locked_test
def selftest() -> int:
    """a made-up release file: both files, only the .asi, nothing, wrong SHA-256, offline, cache, failed download, check"""
    fails: list[str] = []

    def ok(good: object, what: str) -> None:
        """one check"""
        if not good:
            fails.append(what)
            print('FAIL', what)

    def problem(call: Callable[[], object]) -> str:
        """the text of the Problem call raises, '' without one"""
        try:
            call()
        except Problem as exc:
            return str(exc)
        return ''
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        for name, content in ((ASI, b'asi'), (PROXY, b'proxy'), ('mods/readme.txt', b'text')):
            archive.writestr(name, content)
    data = buffer.getvalue()
    sha, asked = hashlib.sha256(data).hexdigest(), []

    def get(url: str) -> bytes:
        """the stand-in of the download"""
        asked.append(url)
        return data

    def broken(url: str) -> bytes:
        """a download that fails"""
        raise OSError('no network')
    with tempfile.TemporaryDirectory(prefix='trudlc_loader_') as base:
        tmp = Path(base)
        games = {}
        for name, files in (('none', {}), ('steam', {'BINKW32.dll': b'rad'}), ('other', {PROXY: b'other loader'}),
                            ('have', {PROXY: b'proxy', ASI: b'asi'})):
            games[name] = tmp / name
            games[name].mkdir()
            for rel, content in files.items():
                (games[name] / rel).write_bytes(content)
        real = tru_find.modloader_state

        def state(game: str) -> tuple[bool, str]:
            """the state of the made-up folders: the "rad" bytes stand for the game's own dll"""
            folder = Path(game)
            bink = child(folder, PROXY)
            if not bink.is_file():
                return False, 'no_bink'
            if bink.read_bytes() == b'rad':
                return False, 'rad_bink'
            return ((True, 'found') if child(folder, ASI).is_file() else (False, 'no_asi'))
        tru_find.modloader_state = state
        try:
            more = dict(cache=tmp / 'cache', get=get, sha256=sha)
            ok(any('the install adds it' in x for x in add(games['steam'], check=True, **more)) and not asked and
               len(list(games['steam'].iterdir())) == 1, 'check: says it, loads and writes nothing')
            ok('--offline' in problem(lambda: add(games['none'], offline=True, **more)) and not asked, 'offline: no download')
            ok('no network' in problem(lambda: add(games['none'], cache=tmp / 'c2', get=broken, sha256=sha)), 'failed download')
            ok('not used' in problem(lambda: add(games['none'], cache=tmp / 'c2', get=lambda url: b'other', sha256=sha)) and
               not list(games['none'].iterdir()) and not (tmp / 'c2').exists(), 'wrong SHA-256: nothing written, not cached')
            lines = add(games['steam'], **more)
            names = sorted(p.name for p in games['steam'].iterdir())
            kept = [n for n in names if '.before_trudlcport_' in n]
            ok(state(str(games['steam'])) == (True, 'found') and len(kept) == 1 and len(names) == 3 and
               (games['steam'] / kept[0]).read_bytes() == b'rad', 'Steam original: both files, the old dll kept (%s)' % lines)
            ok(asked == [URL], 'downloaded once from the release page')
            add(games['none'], **more)
            ok(asked == [URL] and state(str(games['none'])) == (True, 'found'), 'the second time from the cache')
            add(games['other'], **more)
            ok((games['other'] / PROXY).read_bytes() == b'other loader' and (games['other'] / ASI).read_bytes() == b'asi',
               'another ASI loader stays, only the .asi is added')
            before = sorted(p.name for p in games['have'].iterdir())
            ok(add(games['have'], **more) == ['ModLoader: there already'] and before == sorted(
                p.name for p in games['have'].iterdir()), 'there already: nothing changes')
            given = tmp / 'mine.zip'
            given.write_bytes(data)
            ok(release(str(given), True, tmp / 'c3', broken, sha)[1] == str(given), 'a given file, also offline')
            ok('is not there' in problem(lambda: release(str(tmp / 'no.zip'))), 'a given file that is missing')
            ok(_extras_order(tmp / 'extras', given, sha) == ['loader', 'plugin'], 'extras only: ModLoader first, then the plugin')
        finally:
            tru_find.modloader_state = real
    print('tru_modloader selftest: %s' % ('FAIL' if fails else 'pass'))
    return 1 if fails else 0


if __name__ == '__main__':
    sys.exit(selftest() if '--selftest' in sys.argv[1:] else print(__doc__))
