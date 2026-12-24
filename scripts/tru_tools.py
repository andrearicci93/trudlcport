#!/usr/bin/env python3
"""Tools the installer needs and does not ship: a tool that is there is used (tru_find), else one fixed release is fetched
from its official source, used only with its SHA-256 and only after it did its job here.

  ffmpeg     Windows: gyan.dev essentials build; Linux / SteamOS (x86_64): the last BtbN build of a month (its daily builds
             go after 14 days, the last one of a month stays two years). Both are linked by ffmpeg.org/download.html.
             macOS: only explained
  Steamless  Windows: unlocks the player's own Steam tru.exe (unlocked): it runs on a copy, the result must have the md5 of
             docs/data/exe_hash_list.tsv. Elsewhere only explained (a .NET Framework program)
  RAD Video Tools are never fetched (their licence): tru_find.RAD_URL is the page of the vendor

Everything lands in the installer's own folder (build/tools, tru_find.tools_dir); the game folder is only read. An archive the
player puts there himself (Tool.file) is taken without a download. Nothing here asks: the callers do (missing_rows -> table),
and without their permission (--fetch-tools) nothing is fetched. With TRU_TEST_LOCK set (every self-test) no download and no
program outside TRU_TOOLS_DIR can run.

  python -I scripts/tru_tools.py              what is there, what would be fetched (fetches nothing)
  python -I scripts/tru_tools.py --fetch      fetches them now into build/tools, also when others are there (a test of the way)
  python -I scripts/tru_tools.py --selftest   made-up archives and programs, no network
"""
from __future__ import annotations

import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tru_find  # noqa: E402

FFMPEG, STEAMLESS = 'ffmpeg', 'Steamless'
STEAM_MD5 = 'b36da327a320eab8b5c8464b27685840'         # the Steam tru.exe v1.1
UNLOCKED_MD5 = '56d1ce2dffa62f16354063da2df44d5a'      # what Steamless makes of it with --realign (exe_hash_list.tsv)
UNLOCK_OPTIONS = ('--quiet', '--realign')
UNLOCKED = ('unlocked', 'tru.exe.unpacked.exe')        # below tools_dir
UNLOCK_LIMIT_S = 120
TIMEOUT_S = 60                                         # seconds without a byte
CHUNK = 1 << 20
SAY_EVERY_S = 3.0
RENAME_TRIES = 20                                      # a virus scanner may hold a new program for some seconds


class Problem(Exception):
    """a tool cannot be had or did not do its job; the game folder is as before"""


@dataclass(frozen=True)
class Tool:
    """one fixed release: size and sha256 are the ones of the release file"""
    name: str
    version: str
    file: str
    size: int
    sha256: str
    url: str
    source: str                                        # what the player reads
    exe: str                                           # the program in it
    keep: tuple[str, ...] = ()                         # only these files of bin/, () = everything


# Size and SHA-256 = the asset digests GitHub shows (read 2026-12-22 over its API). The ffmpeg zip and the Steamless zip are
# the files this project tested with (installer/windows/Invoke-TruConverter.ps1 $TestedAssetSums, the same sums; Steamless:
# GitHub shows no digest, the sum is the one of the tested file). The Linux build ran in a Debian
# container, not on SteamOS yet: the decoder check after unpacking decides
FFMPEG_WINDOWS = Tool(
    FFMPEG, '9.0.2', 'ffmpeg-9.0.2-essentials_build.zip', 114768076,
    '60f467265b1e312373dbcd92200c2618a74850f98d3d078e94296bb3fa2047ba',
    'https://github.com/GyanD/codexffmpeg/releases/download/9.0.2/ffmpeg-9.0.2-essentials_build.zip',
    'github.com/GyanD/codexffmpeg', 'ffmpeg.exe', ('ffmpeg.exe', 'ffprobe.exe'))
FFMPEG_LINUX = Tool(
    FFMPEG, '9.1', 'ffmpeg-n9.1-7-gb19b76de55-linux64-gpl-9.1.tar.xz', 64532092,
    '1baa4ab43583a6c9882e7c7e61ed3bf16f8f09254c9a4265d616c30fe1fdf173',
    'https://github.com/BtbN/FFmpeg-Builds/releases/download/autobuild-2026-11-30-12-45/'
    'ffmpeg-n9.1-7-gb19b76de55-linux64-gpl-9.1.tar.xz',
    'github.com/BtbN/FFmpeg-Builds', 'ffmpeg', ('ffmpeg', 'ffprobe'))
STEAMLESS_WINDOWS = Tool(
    STEAMLESS, '3.1.0.5', 'Steamless.v3.1.0.5.-.by.atom0s.zip', 610646,
    'e3e2d22e098ff3fb359b2876aa2bed9596f0501e6ff588cbffae90a76d2dc4f5',
    'https://github.com/atom0s/Steamless/releases/download/v3.1.0.5/Steamless.v3.1.0.5.-.by.atom0s.zip',
    'github.com/atom0s/Steamless', 'Steamless.CLI.exe')
TOOLS = {
    (FFMPEG, 'windows'): FFMPEG_WINDOWS,
    (FFMPEG, 'linux'): FFMPEG_LINUX,
    (FFMPEG, 'steamos'): FFMPEG_LINUX,
    (STEAMLESS, 'windows'): STEAMLESS_WINDOWS,
}
X64 = ('amd64', 'x86_64')


def tool_for(name: str, key: str = '', machine: str = '') -> Tool | None:
    """the release for this platform (tru_find.platform_key), None = only explained here"""
    if (machine or platform.machine()).lower() not in X64:
        return None
    return TOOLS.get((name, key or tru_find.platform_key()))


# ------------------------------------------------------------------ what a run would fetch
def row(name: str, version: str, size: int, source: str) -> dict:
    """one line of the question before a download"""
    return dict(name=name, version=version, size=size, source=source)


def tool_row(tool: Tool) -> dict:
    """the line of a tool"""
    return row(tool.name, tool.version, tool.size, tool.source)


def loader_row() -> dict:
    """the line of ModLoader (fetched by tru_modloader.py)"""
    import tru_modloader
    return row('ModLoader', tru_modloader.VERSION.lstrip('v'), tru_modloader.SIZE, 'github.com/TombRaiderModding/ModLoader')


def table(rows: Iterable[dict]) -> list[str]:
    """name, version, size, source in columns (the text version of the question)"""
    return ['  %-10s %-8s %7.1f MB  %s' % (r['name'], r['version'], r['size'] / 1e6, r['source']) for r in rows]


# ------------------------------------------------------------------ fetching
def folder_of(tool: Tool) -> Path:
    """the folder of the unpacked release"""
    return tru_find.tools_dir() / ('%s-%s' % (tool.name.lower(), tool.version))


def sha256_file(path: Path) -> str:
    """the SHA-256 of a file"""
    total = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(CHUNK), b''):
            total.update(block)
    return total.hexdigest()


def download(tool: Tool, target: Path, say: Callable[[str], None]) -> None:
    """the release file into target (<target>.part until it is complete), a line every few seconds"""
    tru_find.guard_download(tool.url)
    part = target.with_name(target.name + '.part')
    done, last = 0, time.monotonic()
    asked = urllib.request.Request(tool.url, headers={'User-Agent': 'trudlc-installer'})
    with urllib.request.urlopen(asked, timeout=TIMEOUT_S) as answer, part.open('wb') as out:
        for block in iter(lambda: answer.read(CHUNK), b''):
            out.write(block)
            done += len(block)
            if done > tool.size:
                raise OSError('more than the %d bytes of the release' % tool.size)
            if time.monotonic() - last >= SAY_EVERY_S:
                last = time.monotonic()
                say(progress_line(tool, done))
    say(progress_line(tool, done))
    os.replace(part, target)


def progress_line(tool: Tool, done: int) -> str:
    """'Downloading ffmpeg 9.0.2: 40 of 115 MB' (tru_run_steps.py reads it)"""
    return 'Downloading %s %s: %d of %d MB' % (tool.name, tool.version, round(done / 1e6), max(1, round(tool.size / 1e6)))


def fetch(tool: Tool, offline: bool = False, say: Callable[[str], None] = print,
          get: Callable[[Tool, Path, Callable[[str], None]], None] = download) -> Path:
    """the program of the release: unpacked before, else from its archive (put there by the player, or downloaded), checked by
    its SHA-256 and by what it can do. Problem when it cannot be had"""
    program = folder_of(tool) / tool.exe
    if program.is_file():
        return program
    archive = tru_find.tools_dir() / tool.file
    given = archive.is_file()
    if not given and offline:
        raise Problem('%s: --offline forbids the download: get %s and put it into %s' % (tool.name, tool.url, archive.parent))
    try:
        archive.parent.mkdir(parents=True, exist_ok=True)
        if not given:
            say('%s %s: %s (%.1f MB)' % (tool.name, tool.version, tool.url, tool.size / 1e6))
            get(tool, archive, say)
        return _from_archive(tool, archive, say)
    except (OSError, EOFError, zipfile.BadZipFile, tarfile.TarError, ImportError) as exc:
        raise Problem('%s: not fetched (%s: %s)' % (tool.name, type(exc).__name__, exc)) from exc
    finally:
        if not given:                                  # only what this run loaded itself
            for path in (archive, archive.with_name(archive.name + '.part')):
                path.unlink(missing_ok=True)


def _from_archive(tool: Tool, archive: Path, say: Callable[[str], None]) -> Path:
    """check the archive, unpack it beside its place, try the program, then give the folder its name"""
    found = sha256_file(archive)
    if found != tool.sha256:
        raise Problem('%s: %s has SHA-256 %s, expected %s: not used' % (tool.name, archive.name, found, tool.sha256))
    final = folder_of(tool)
    fresh = final.with_name('%s.new_%s_%d' % (final.name, time.strftime('%Y%m%d_%H%M%S'), os.getpid()))
    try:
        unpack(tool, archive, fresh)
        _works(tool, fresh / tool.exe)
        _rename(fresh, final)
    finally:
        shutil.rmtree(fresh, ignore_errors=True)       # this run's own folder, gone already when it got its name
    say('%s %s: SHA-256 right, ready in %s' % (tool.name, tool.version, final))
    return final / tool.exe


def _rename(fresh: Path, final: Path) -> None:
    """fresh -> final; tried again while a scanner still holds the new program"""
    for attempt in range(RENAME_TRIES):
        try:
            os.rename(fresh, final)
            return
        except PermissionError:
            if attempt == RENAME_TRIES - 1:
                raise
            time.sleep(0.5)


def wanted_name(tool: Tool, member: str) -> str | None:
    """where a file of the archive goes below the tool's folder, None = not needed; a path that leaves it is refused"""
    name = member.replace('\\', '/')
    parts = name.split('/')
    if name.startswith('/') or ':' in name or '..' in parts:
        raise Problem('%s: unsafe path %r in the archive' % (tool.name, member))
    if not tool.keep:
        return name
    return parts[-1] if parts[-1] in tool.keep and parts[-2:-1] == ['bin'] else None


def unpack(tool: Tool, archive: Path, folder: Path) -> None:
    """the needed files of a .zip / .tar.xz into a new folder"""
    folder.mkdir(parents=True)
    if archive.name.endswith('.zip'):
        with zipfile.ZipFile(archive) as packed:
            for info in packed.infolist():
                if not info.is_dir():
                    _write(folder, wanted_name(tool, info.filename), lambda member=info: packed.open(member))
    else:
        with tarfile.open(archive, 'r:xz') as packed:
            for info in packed:
                if info.isfile():
                    _write(folder, wanted_name(tool, info.name), lambda member=info: packed.extractfile(member))
    api = folder / 'Plugins' / 'Steamless.API.dll'
    if tool.name == STEAMLESS and api.is_file():       # the program wants it beside itself (tools/win_diag/fix_exe.py)
        shutil.copyfile(api, folder / api.name)


def _write(folder: Path, name: str | None, source: Callable[[], object]) -> None:
    """one file of the archive, runnable"""
    if name is None:
        return
    target = folder / name
    target.parent.mkdir(parents=True, exist_ok=True)
    with source() as incoming, target.open('wb') as out:
        shutil.copyfileobj(incoming, out, CHUNK)
    target.chmod(0o755)


def _works(tool: Tool, program: Path) -> None:
    """ffmpeg runs here and has the XMA1 decoder; Steamless: the program is there (unlocked() checks its result)"""
    if not program.is_file():
        raise Problem('%s: %s is not in %s' % (tool.name, tool.exe, tool.file))
    if tool.name == FFMPEG and not tru_find.ffmpeg(str(program))[2]:
        raise Problem('ffmpeg %s does not run here or lacks the xma1 decoder: not used' % tool.version)


def ffmpeg(fetch_it: bool = False, offline: bool = False, say: Callable[[str], None] = print) -> str | None:
    """an ffmpeg with the XMA1 decoder: found here, else fetched when that is allowed; None (with a line) without one"""
    path, _version, fits = tru_find.ffmpeg()
    if fits:
        return path
    tool = tool_for(FFMPEG)
    if tool is None or not fetch_it:
        return None
    try:
        return str(fetch(tool, offline, say))
    except Problem as exc:
        say(str(exc))
        return None


# ------------------------------------------------------------------ Steamless: the player's own tru.exe without its wrapper
def steam_original(game: str | Path, only: Iterable[str] | None = None) -> Path | None:
    """the Steam tru.exe in the game folder by its md5, under any name (tru.exe first); only: just these files count"""
    folder = Path(game)
    if not folder.is_dir():
        return None
    allowed = None if only is None else set(only)
    names = [p.name for p in sorted(folder.iterdir()) if p.is_file() and (
        p.name.lower().endswith('.exe') or p.name.lower().startswith('tru.exe'))]
    for name in sorted(names, key=lambda n: (n.lower() != 'tru.exe', n.lower() != 'tru.exe.steam_original')):
        if (allowed is None or name in allowed) and tru_find.md5_file(str(folder / name)) == STEAM_MD5:
            return folder / name
    return None


def unlocked_file() -> Path:
    """where the unlocked tru.exe is kept (not in the game folder)"""
    return tru_find.tools_dir().joinpath(*UNLOCKED)


def unlocked_before() -> bool:
    """an earlier run made it already"""
    path = unlocked_file()
    return path.is_file() and tru_find.md5_file(str(path)) == UNLOCKED_MD5


def unlock_way(fetch_it: bool, key: str = '') -> dict | None:
    """can this machine unlock the Steam tru.exe: dict(fetch = the row of Steamless when it has to be fetched, else None);
    None = no (not Windows, or Steamless is missing and may not be fetched)"""
    if unlocked_before():
        return dict(fetch=None)
    if (key or tru_find.platform_key()) != 'windows':
        return None
    if tru_find.steamless():
        return dict(fetch=None)
    tool = tool_for(STEAMLESS, key)
    return dict(fetch=tool_row(tool)) if tool and fetch_it else None


def run_program(command: list[str], folder: Path) -> str:
    """run it without a window; its output"""
    done = subprocess.run(command, cwd=str(folder), stdin=subprocess.DEVNULL, capture_output=True, text=True, errors='replace',
                          timeout=UNLOCK_LIMIT_S, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return 'exit %d: %s' % (done.returncode, (done.stdout + done.stderr).strip()[-300:])


def unlocked(original: Path, fetch_it: bool = False, offline: bool = False, say: Callable[[str], None] = print,
             run: Callable[[list[str], Path], str] = run_program) -> Path:
    """the unlocked tru.exe of the Steam original, by the Steamless found here, else by the fixed release when that may be
    fetched. The original is only read; a result with another md5 is not used (Problem)"""
    if unlocked_before():
        return unlocked_file()
    if unlock_way(fetch_it) is None:
        raise Problem('Steamless is missing: ' + tru_find.hint('steamless'))
    why = []
    have = tru_find.steamless()
    if have:
        found = _unlock_with(Path(have), original, run)
        if found == '':
            say('tru.exe: %s unlocked with Steamless (%s), md5 right' % (original.name, have))
            return unlocked_file()
        why.append(found)
    tool = tool_for(STEAMLESS)
    own = folder_of(tool) / tool.exe if tool else None
    if tool and fetch_it and (not have or Path(have) != own):      # the one here did not do it: the tested release
        found = _unlock_with(fetch(tool, offline, say), original, run)
        if found == '':
            say('tru.exe: %s unlocked with Steamless %s, md5 right' % (original.name, tool.version))
            return unlocked_file()
        why.append(found)
    raise Problem('Steamless did not make the expected tru.exe (md5 %s): %s' % (UNLOCKED_MD5, '; '.join(why)))


def _unlock_with(program: Path, original: Path, run: Callable[[list[str], Path], str]) -> str:
    """run Steamless on a copy in a folder of its own; '' = the result is right and kept, else why not"""
    final = unlocked_file()
    work = final.parent / ('run_%s_%d' % (time.strftime('%Y%m%d_%H%M%S'), os.getpid()))
    try:
        work.mkdir(parents=True)
        copy = work / 'tru.exe'
        shutil.copyfile(original, copy)
        said = run([str(program), *UNLOCK_OPTIONS, str(copy)], program.parent)
        made = work / 'tru.exe.unpacked.exe'
        if not made.is_file():
            return 'no result (%s)' % said
        found = tru_find.md5_file(str(made))
        if found != UNLOCKED_MD5:
            return 'md5 %s (%s)' % (found, said)
        os.replace(made, final)
        return ''
    except (OSError, subprocess.SubprocessError) as exc:
        return '%s: %s' % (type(exc).__name__, exc)
    finally:
        shutil.rmtree(work, ignore_errors=True)        # this run's own folder with the copy


def main() -> int:
    """what is there and what would be fetched"""
    path, version, fits = tru_find.ffmpeg()
    print('ffmpeg: %s' % ('%s (%s), XMA1 %s' % (path, version, 'yes' if fits else 'NO') if path else 'not found'))
    print('Steamless: %s' % (tru_find.steamless() or 'not found'))
    print('would be fetched here when missing (install_dlc.py --fetch-tools):')
    tools = [tool for tool in (tool_for(FFMPEG), tool_for(STEAMLESS)) if tool]
    print('\n'.join(table(map(tool_row, tools))) or '  nothing: only explained on this platform')
    if '--fetch' not in sys.argv[1:]:
        return 0
    try:
        for tool in tools:
            fetch(tool)
    except Problem as exc:
        print(exc)
        return 1
    return 0


if __name__ == '__main__':
    if '--selftest' in sys.argv[1:]:
        import tru_tools_selftest
        sys.exit(tru_tools_selftest.run())
    sys.exit(main())
