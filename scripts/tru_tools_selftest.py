#!/usr/bin/env python3
"""Self test of tru_tools.py (python -I scripts/tru_tools.py --selftest): made-up archives, a made-up ffmpeg and Steamless, no
network, no real program. The lock (tru_find.test_lock) is set and tested first: every download function of the installer
refuses to run.

Covered: the lock; the releases (addresses, platforms); fetch from a .zip and a .tar.xz, the
second time without a download, a wrong SHA-256, --offline, an archive the player put there, a program without the decoder,
an unsafe path, a broken download; the Steam original by md5; unlocking on a copy, a wrong result, the fixed release when the
Steamless here does not do it, no permission; the exe way of install_dlc.py and the check with it; the table of the question.
"""
from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import io
import json
import os
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tru_find  # noqa: E402
import tru_tools as T  # noqa: E402

GOOD, NO_XMA = b'program with xma1', b'program without the decoder'
STEAM, UNLOCKED = b'made-up Steam tru.exe', b'made-up unlocked tru.exe'


class Checks:
    """counts checks and failures"""

    def __init__(self) -> None:
        """no checks yet"""
        self.count = 0
        self.fails: list[str] = []

    def ok(self, condition: object, what: str) -> None:
        """one check"""
        self.count += 1
        if not condition:
            self.fails.append(what)
            print('  FAIL', what)


@contextlib.contextmanager
def replaced(owner: object, **values: object):
    """attributes of a module for the time of a test"""
    kept = {name: getattr(owner, name) for name in values}
    for name, value in values.items():
        setattr(owner, name, value)
    try:
        yield
    finally:
        for name, value in kept.items():
            setattr(owner, name, value)


def problem(call: Callable[[], object]) -> str:
    """the text of the Problem call raises, '' without one"""
    try:
        call()
    except T.Problem as exc:
        return str(exc)
    return ''


def md5(data: bytes) -> str:
    """md5 of bytes"""
    return hashlib.md5(data).hexdigest()


def packed(tool: T.Tool, files: dict[str, bytes]) -> tuple[T.Tool, bytes]:
    """a made-up release file of the tool's kind and the tool with its size and sum"""
    out = io.BytesIO()
    if tool.file.endswith('.zip'):
        with zipfile.ZipFile(out, 'w') as archive:
            for name, data in files.items():
                archive.writestr(name, data)
    else:
        with tarfile.open(fileobj=out, mode='w:xz') as archive:
            for name, data in files.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
    data = out.getvalue()
    return dataclasses.replace(tool, size=len(data), sha256=hashlib.sha256(data).hexdigest()), data


def fake_ffmpeg(path: str | None = None, *_more: object) -> tuple[str | None, str, bool]:
    """tru_find.ffmpeg that reads the file instead of running it"""
    if not path or not os.path.isfile(path):
        return None, '', False
    return path, 'ffmpeg made-up', Path(path).read_bytes() == GOOD


def tools_folder(folder: Path) -> Path:
    """an empty tools folder of its own for the next checks"""
    os.environ[tru_find.TOOLS_ENV] = str(folder)
    return folder


def test_lock(_tmp: Path, c: Checks) -> None:
    """no download function of the installer reaches the network in a test, no program outside the tools folder is found"""
    import tru_extras
    import tru_modloader
    import tru_update
    calls = {'tools': lambda: T.download(T.FFMPEG_WINDOWS, _tmp / 'x', print), 'modloader': lambda: tru_modloader.download('https://x'),
             'extras': lambda: tru_extras._download('https://x'), 'update': lambda: tru_update.download('https://x')}
    for name, call in calls.items():
        try:
            call()
            blocked = False
        except tru_find.DownloadBlocked:
            blocked = True
        c.ok(blocked, 'the lock stops the download of %s' % name)
    c.ok(tru_find.steamless() is None, 'the lock hides the Steamless of this PC (%s)' % tru_find.steamless())


def test_releases(_tmp: Path, c: Checks) -> None:
    """the fixed releases"""
    for tool in set(T.TOOLS.values()):
        c.ok(tool.url.startswith('https://%s/releases/download/' % tool.source) and tool.url.endswith('/' + tool.file) and
             len(tool.sha256) == 64 and tool.size > 500000 and '/latest/' not in tool.url, '%s: a fixed address' % tool.file)
    c.ok(T.tool_for('ffmpeg', 'steamos', 'x86_64') is T.FFMPEG_LINUX and T.tool_for('ffmpeg', 'macos', 'x86_64') is None and
         T.tool_for('ffmpeg', 'linux', 'aarch64') is None and T.tool_for('Steamless', 'linux', 'x86_64') is None,
         'platforms: Linux and SteamOS the same build, macOS / ARM / Steamless on Linux only explained')
    lists = ''.join((HERE.parent / 'docs' / 'data' / name).read_text(encoding='utf-8')
                    for name in ('exe_hash_list.tsv', 'exe_hash_list_known.tsv'))
    c.ok(T.UNLOCKED_MD5 in lists and T.STEAM_MD5 in tru_find.EXE_NAMES and T.UNLOCKED_MD5 in tru_find.EXE_NAMES,
         'the md5 of the unlocked tru.exe is the one of the lists')
    lines = T.table([T.tool_row(T.FFMPEG_WINDOWS), T.tool_row(T.STEAMLESS_WINDOWS), T.loader_row()])
    c.ok(len(lines) == 3 and '9.0.2' in lines[0] and '114.8 MB' in lines[0] and 'github.com/GyanD' in lines[0] and '0.6 MB' in
         lines[1] and 'ModLoader' in lines[2], 'the table: %s' % lines)


def test_fetch(tmp: Path, c: Checks) -> None:
    """a made-up release: checked, unpacked, tried, kept; every way it can go wrong leaves nothing behind"""
    for tool, folder in ((T.FFMPEG_WINDOWS, 'ffmpeg-9.0.2-essentials_build'), (T.FFMPEG_LINUX, 'ffmpeg-linux64')):
        kind = tool.file.rsplit('.', 1)[-1]
        good, data = packed(tool, {folder + '/bin/' + tool.exe: GOOD, folder + '/bin/' + tool.keep[1]: b'probe',
                                   folder + '/bin/ffplay': b'play', folder + '/doc/' + tool.exe: b'text'})
        asked: list[str] = []

        def get(wanted: T.Tool, target: Path, say: Callable[[str], None]) -> None:
            """the stand-in of the download"""
            asked.append(wanted.url)
            target.write_bytes(data)
        home, said = tools_folder(tmp / kind), []
        with replaced(tru_find, ffmpeg=fake_ffmpeg):
            c.ok('--offline' in problem(lambda: T.fetch(good, True, said.append, get)) and not asked and not home.exists(),
                 '%s: --offline loads nothing' % kind)
            path = T.fetch(good, False, said.append, get)
            c.ok(path.read_bytes() == GOOD and sorted(p.name for p in path.parent.iterdir()) == sorted(tool.keep) and
                 [p.name for p in home.iterdir()] == [path.parent.name], '%s: only the needed programs, the archive gone (%s)' % (
                     kind, sorted(str(p) for p in home.rglob('*'))))
            c.ok(T.fetch(good, True, said.append, get) == path and asked == [tool.url], '%s: the second time it is there' % kind)
            home = tools_folder(tmp / (kind + '_bad'))
            bad = dataclasses.replace(good, sha256='0' * 64)
            c.ok('not used' in problem(lambda: T.fetch(bad, False, said.append, get)) and not list(home.iterdir()),
                 '%s: a wrong SHA-256 is not used, nothing stays' % kind)
            home = tools_folder(tmp / (kind + '_given'))
            home.mkdir()
            (home / tool.file).write_bytes(data)
            asked.clear()
            c.ok(T.fetch(good, True, said.append, get).is_file() and not asked and (home / tool.file).is_file(),
                 '%s: an archive the player put there works offline and stays' % kind)
            home = tools_folder(tmp / (kind + '_noxma'))
            poor, data = packed(tool, {folder + '/bin/' + tool.exe: NO_XMA})
            c.ok('xma1' in problem(lambda: T.fetch(poor, False, said.append, get)) and not list(home.iterdir()),
                 '%s: a program without the decoder is not used, nothing stays' % kind)
            wild, data = packed(tool, {'../../' + tool.exe: GOOD})
            c.ok('unsafe' in problem(lambda: T.fetch(wild, False, said.append, get)) and not list(home.iterdir()),
                 '%s: a path that leaves the folder is refused' % kind)

    def broken(_tool: T.Tool, target: Path, _say: Callable[[str], None]) -> None:
        """a download that stops half way"""
        target.with_name(target.name + '.part').write_bytes(b'half')
        raise OSError('no network')
    home = tools_folder(tmp / 'broken')
    c.ok('no network' in problem(lambda: T.fetch(T.FFMPEG_WINDOWS, False, print, broken)) and not list(home.iterdir()),
         'a download that stops: said, nothing stays')
    c.ok('blocked' in problem(lambda: T.fetch(T.FFMPEG_WINDOWS)).lower(), 'the real download is locked in the self-test')


def test_ffmpeg_choice(tmp: Path, c: Checks) -> None:
    """the ffmpeg here is used when it fits; else the one of the installer's folder; without permission nothing is fetched"""
    home = tools_folder(tmp / 'choice')
    asked: list[str] = []

    def fetch(tool: T.Tool, *_more: object) -> Path:
        """the stand-in of fetch"""
        asked.append(tool.version)
        return home / 'fetched'
    with replaced(T, fetch=fetch), replaced(tru_find, ffmpeg=lambda *_a: ('here', 'v', True)):
        c.ok(T.ffmpeg(True) == 'here' and not asked, 'the one here fits: nothing fetched')
    with replaced(T, fetch=fetch, tool_for=lambda *_a: T.FFMPEG_WINDOWS), replaced(tru_find, ffmpeg=lambda *_a: ('old', 'v', False)):
        c.ok(T.ffmpeg(False) is None and not asked, 'no permission: nothing fetched')
        c.ok(T.ffmpeg(True) == str(home / 'fetched') and asked == ['9.0.2'], 'allowed: the fixed release')
    name = 'ffmpeg.exe' if os.name == 'nt' else 'ffmpeg'
    own = home / 'ffmpeg-9.0.2' / name
    own.parent.mkdir(parents=True)
    own.write_bytes(GOOD)
    places = tru_find.ffmpeg_places({tru_find.TOOLS_ENV: str(home)})
    c.ok(str(own) in places and places.index(str(own)) == len(places) - 1, 'the search ends in the installer\'s folder (%s)' % places)


def fake_steamless(result: bytes, seen: list) -> Callable[[list[str], Path], str]:
    """a run of Steamless: writes result as <exe>.unpacked.exe"""
    def run(command: list[str], folder: Path) -> str:
        seen.append((command, folder))
        Path(command[-1] + '.unpacked.exe').write_bytes(result)
        return 'exit 0'
    return run


def made_up_game(folder: Path) -> Path:
    """a game folder with a Steam tru.exe"""
    folder.mkdir()
    (folder / 'tru.exe').write_bytes(STEAM)
    for name in ('bigfile.000', 'patch.000'):
        (folder / name).write_bytes(b'')
    return folder


def test_unlock(tmp: Path, c: Checks) -> None:
    """Steamless runs on a copy; only the md5 of the list counts; the game folder is as before"""
    game = made_up_game(tmp / 'game')
    release, data = packed(T.STEAMLESS_WINDOWS, {'Steamless.CLI.exe': b'cli', 'Plugins/Steamless.API.dll': b'api'})
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in game.iterdir()}
    seen: list = []
    good, wrong = fake_steamless(UNLOCKED, seen), fake_steamless(b'other', seen)

    def get(_tool: T.Tool, target: Path, _say: Callable[[str], None]) -> None:
        """the stand-in of the download"""
        target.write_bytes(data)
    real_fetch = T.fetch
    with replaced(T, STEAM_MD5=md5(STEAM), UNLOCKED_MD5=md5(UNLOCKED), tool_for=lambda *_a: release,
                  fetch=lambda tool, offline=False, say=print: real_fetch(tool, offline, say, get)), \
            replaced(tru_find, platform_key=lambda *_a: 'windows'):
        original = T.steam_original(game)
        c.ok(original == game / 'tru.exe' and T.steam_original(game, ['patch.000']) is None, 'the Steam original found by its md5')
        home = tools_folder(tmp / 'none')
        c.ok(T.unlock_way(False) is None and 'missing' in problem(lambda: T.unlocked(original, False, False, print, good)) and
             not seen and not home.exists(), 'Steamless missing and not allowed: nothing runs')
        c.ok((T.unlock_way(True) or {}).get('fetch', {}).get('name') == 'Steamless', 'allowed: its row for the question')
        lines: list[str] = []
        path = T.unlocked(original, True, False, lines.append, good)
        command, folder = seen[-1]
        c.ok(path.read_bytes() == UNLOCKED and command[1:3] == ['--quiet', '--realign'] and not command[3].startswith(str(game)) and
             (folder / 'Steamless.API.dll').read_bytes() == b'api' and any('md5 right' in x for x in lines),
             'fetched, run on a copy, the result kept (%s)' % lines[-1:])
        c.ok(sorted(p.name for p in (home / 'unlocked').iterdir()) == ['tru.exe.unpacked.exe'], 'the copy is gone')
        seen.clear()
        c.ok(T.unlocked(original, False, True, print, wrong) == path and not seen and T.unlock_way(False) == dict(fetch=None),
             'the next time it is there: no run, no download')
        path.unlink()
        c.ok('md5' in problem(lambda: T.unlocked(original, True, False, print, wrong)) and not path.exists() and len(seen) == 1,
             'a result with another md5 is not used (the same release is not run twice)')
        elsewhere = tmp / 'elsewhere' / 'Steamless.CLI.exe'
        seen.clear()
        with replaced(tru_find, steamless=lambda *_a: str(elsewhere)):
            def mixed(command: list[str], folder: Path) -> str:
                """the Steamless of the PC fails, the fixed release works"""
                return (wrong if command[0] == str(elsewhere) else good)(command, folder)
            c.ok(T.unlocked(original, True, False, print, mixed) == path and len(seen) == 2, 'the one here fails: the tested release')
    with replaced(tru_find, platform_key=lambda *_a: 'steamos'):
        tools_folder(tmp / 'linux')
        c.ok(T.unlock_way(True) is None and 'Steamless' in problem(lambda: T.unlocked(game / 'tru.exe', True)), 'SteamOS: only explained')
    c.ok(before == {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in game.iterdir()}, 'the game folder is as before')


def test_exe_way(tmp: Path, c: Checks) -> None:
    """install_dlc.py and the check: the Steam tru.exe alone is a way when Steamless is there or may be fetched"""
    import argparse
    import install_dlc
    import tru_setup as S
    game, kit = made_up_game(tmp / 'way'), tmp / 'kit'
    kit.mkdir()
    exe = dict(md5='f' * 32, source=dict(md5=md5(UNLOCKED)), patch='patches/tru.exe.bsdiff')
    files = [dict(rel='a.drm', md5='0' * 32, aux=['audio'])]
    (kit / 'manifest.json').write_text(json.dumps(dict(build='X', format=3, exe=exe, files=files)), encoding='utf-8')
    made = tmp / 'made.exe'
    made.write_bytes(UNLOCKED)
    tools_folder(tmp / 'way_tools')
    asked: list[bool] = []

    def unlocked(_original: Path, fetch_it: bool, _offline: bool, _say: object) -> Path:
        """the stand-in of the run"""
        asked.append(fetch_it)
        if not fetch_it:
            raise T.Problem('Steamless is missing')
        return made
    no_ffmpeg = dict(path=None, version='', xma=False)
    real_environment = S.environment
    with replaced(T, STEAM_MD5=md5(STEAM), UNLOCKED_MD5=md5(UNLOCKED), unlocked=unlocked), \
            replaced(tru_find, platform_key=lambda *_a: 'windows'), \
            replaced(T, tool_for=lambda name, *_a: T.TOOLS[(name, 'windows')]), \
            replaced(S, environment=lambda *a: dict(real_environment(*a), ffmpeg=no_ffmpeg)):
        args = argparse.Namespace(fetch_tools=False, offline=False, exe_source=None, no_exe_migrate=True, clang=None)
        c.ok(install_dlc.unlocked_way(args, str(game), exe, None, None) is None, 'no permission: no way, the old message')
        args.fetch_tools = True
        way = install_dlc.unlocked_way(args, str(game), exe, None, None) or {}
        c.ok(way.get('kind') == 'source' and way.get('src') == UNLOCKED and asked == [False, True], 'allowed: the unlocked exe')
        for more, wanted in (([], (False, [])), (['--fetch-tools'], (True, ['ffmpeg', 'Steamless'])),
                             (['--fetch-tools', '--offline'], (False, []))):
            report = S.check(str(game), None, str(kit), discover=False, more=more)
            codes = [p['code'] for p in report['problems']]
            free = 'exe_no_way' not in codes and 'no_ffmpeg' not in codes
            c.ok((free, [r['name'] for r in report['fetch']]) == wanted, 'check %s: %s, problems %s' % (more, report['fetch'], codes))
            stop = S.build_copy_stop(game, kit, tmp / 'out', more)
            c.ok((stop is None) == wanted[0], 'build-copy %s: %s' % (more, stop))
            for code in S.LANGUAGES:
                tr = S.Texts(code)
                S.render(report, tr)
                c.ok(not tr.missing, '%s: texts missing %s' % (code, sorted(tr.missing)))
        report = S.check(str(game), None, str(kit), discover=False, no_exe=True, more=['--fetch-tools'])
        c.ok([r['name'] for r in report['fetch']] == ['ffmpeg'], 'only the DLC files: no Steamless')


def run() -> int:
    """all tests; exit code 1 on a failure"""
    c = Checks()
    with tempfile.TemporaryDirectory(prefix='trudlc_tools_') as base:
        tmp = Path(base)
        with tru_find.test_lock(tmp / 'tools'):
            for test in (test_lock, test_releases, test_fetch, test_ffmpeg_choice, test_unlock, test_exe_way):
                folder = tmp / test.__name__
                folder.mkdir()
                before = c.count
                test(folder, c)
                print('  %-18s %d checks' % (test.__name__, c.count - before))
    print('tru_tools selftest: %d checks, %d failed -> %s' % (c.count, len(c.fails), 'FAIL' if c.fails else 'pass'))
    return 1 if c.fails else 0


if __name__ == '__main__':
    sys.exit(run())
