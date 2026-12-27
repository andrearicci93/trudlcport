#!/usr/bin/env python3
"""The registry of a game that runs under Proton, with the interface of tru_extras.WinRegistry (get / set / delete, and apply for
several values at once): read from the prefix's user.reg, written with Proton's own `proton runinprefix reg import FILE`
inside the runtime environment Proton itself runs in.

Measured 2026-12-22 on the Steam Machine (Proton 11.0-100, a copy of the prefix): the same import outside that environment sets
the values too, but changes 817 font paths of the prefix; inside it changes nothing else in user.reg. The environment is the
one the toolmanifest.vdf of the Proton version names (require_tool_appid -> appmanifest_<id>.acf -> folder, whose own
toolmanifest.vdf has the command line). The Proton version is the one the prefix ran with last, another one would upgrade it.

apply(): the game must not run; user.reg is copied first (user.reg.before_trudlcport_<time>, it stays); then the import; then
user.reg is read until it holds the values (wineserver writes it back a few seconds later). When it does not, the copy is put
back (the other file stays as user.reg.failed_<time>) and RegistryError says why. Values that are right already are left out:
without a change nothing runs. HKCU only. user.reg is never edited as text.

  python -I scripts/tru_proton_reg.py --selftest     a made-up prefix and Proton, nothing real is started
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, Iterable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tru_find  # noqa: E402
import tru_platform as P  # noqa: E402
import tru_setup  # noqa: E402

VERB = 'runinprefix'
MANIFEST = 'toolmanifest.vdf'
RUNTIME_LINE = '/_v2-entry-point --verb=%verb% --'     # the command line of SteamLinuxRuntime_4 / _sniper
RUN_LIMIT_S = 180
WAIT_S = 45.0                                          # for wineserver to write user.reg (measured: within 5 s)
QUIET_S = 3.0                                          # user.reg not written for so long: wineserver is done with it
STEP_S = 0.5
FLATPAK = 'com.valvesoftware.Steam'
DROP_ENV = ('LD_LIBRARY_PATH', 'LD_PRELOAD', 'PYTHONHOME', 'PYTHONPATH', 'VIRTUAL_ENV')


class RegistryError(OSError):
    """a value was not set; the registry is as before (or the text says what is not)"""


def split_key(key: str) -> str:
    """the part below HKCU of 'HKCU\\Software\\...'; RegistryError for another root"""
    root, _, rest = key.partition('\\')
    if root.upper() not in ('HKCU', 'HKEY_CURRENT_USER') or not rest:
        raise RegistryError('%s: only HKCU can be set in a Proton prefix' % key)
    return rest


def plain(entry: dict | None) -> tuple | None:
    """a JSON value for comparing: a list as Wine keeps it (one text with NULs), no NUL padding, hex in small letters"""
    if entry is None:
        return None
    value = '\0'.join(entry['value']) if isinstance(entry['value'], list) else entry['value']
    if isinstance(value, str):
        value = value.lower() if entry['type'] == 'REG_BINARY' else value.rstrip('\0')
    return entry['type'], value


def device_of(game: str | os.PathLike) -> P.Device:
    """the Proton view of a game folder with the prefix Steam uses (tru_setup.find_games: two prefixes after a move)"""
    wanted = os.path.normcase(os.path.realpath(game))
    prefix = next((g.proton_prefix for g in tru_setup.find_games()
                   if os.path.normcase(os.path.realpath(g.path)) == wanted and g.proton_prefix), None)
    return P.device_for(str(game), prefix)


def vdf_value(path: Path, name: str) -> str:
    """the value of "name" in a small .vdf / .acf file, '' without one"""
    found = re.search(r'"%s"\s+"((?:[^"\\]|\\.)*)"' % re.escape(name), tru_setup.read_text(path))
    return found.group(1).replace('\\\\', '\\') if found else ''


def runtime_command(proton: Path, commons: Iterable[Path]) -> list[str]:
    """the start of the command line that enters the environment this Proton names, [] when it names none (then Proton runs
    without one); RegistryError when that runtime is not installed. commons = the steamapps/common folders"""
    app = vdf_value(proton / MANIFEST, 'require_tool_appid')
    if not app:
        return []
    for common in commons:
        name = vdf_value(Path(common).parent / ('appmanifest_%s.acf' % app), 'installdir')
        folder = Path(common) / name
        if name and folder.is_dir():
            line = vdf_value(folder / MANIFEST, 'commandline') or RUNTIME_LINE
            first, *rest = shlex.split(line.replace('%verb%', VERB))
            return [str(folder / first.lstrip('/'))] + rest
    raise RegistryError('the runtime of %s (Steam app %s) is not installed: start the game once through Steam' % (proton.name, app))


def run_program(command: list[str], env: dict[str, str]) -> tuple[int, str]:
    """run it; (exit code, the end of its output)"""
    tru_find.guard_registry()
    done = subprocess.run(command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          errors='replace', timeout=RUN_LIMIT_S)
    return done.returncode, done.stdout.strip()[-400:]


class ProtonRegistry:
    """HKCU of one Proton prefix; run / lister / sleep are replaced in the self-test"""

    def __init__(self, device: P.Device, run: Callable[[list[str], dict[str, str]], tuple[int, str]] = run_program,
                 lister: Callable[..., list] | None = None, sleep: Callable[[float], None] = time.sleep) -> None:
        """the device view: game, compatdata, Steam root, the folders with Proton versions"""
        self.device = device
        self.run, self.lister, self.sleep = run, lister, sleep

    # ---------------------------------------------------------- reading
    @property
    def file(self) -> Path:
        """user.reg of the prefix"""
        return (self.device.pfx or Path()) / 'user.reg'

    def _entry(self, key: str, name: str) -> dict | None:
        """a value as JSON (type, value), read from the file now; names in any case, as Windows takes them"""
        values = P.WineRegFile.read(self.file).values(split_key(key)) or {}
        found = next((v for n, v in values.items() if n.casefold() == name.casefold()), None)
        return P.value_to_json(*found) if found else None

    def get(self, key: str, name: str) -> list | None:
        """[value, type name] (binary as hex text), None without the value"""
        found = self._entry(key, name)
        return [found['value'], found['type']] if found else None

    def holds(self, key: str, name: str, typ: str, value: object) -> bool:
        """the prefix has this value"""
        return plain(self._entry(key, name)) == plain(dict(type=typ, value=value))

    # ---------------------------------------------------------- can it be written
    def proton(self) -> Path | None:
        """the Proton folder of the version the prefix ran with last"""
        return P.find_proton(P.prefix_version(self.device.compatdata), self.device.proton_dirs)

    def why_not(self) -> str:
        """why values cannot be set here, '' when they can (nothing is run or written)"""
        device = self.device
        if device.compatdata is None or not self.file.is_file():
            return 'no Proton prefix of the game found: start it once through Steam'
        if device.steam_root is None:
            return 'the Steam folder was not found'
        if FLATPAK in device.steam_root.parts:
            return 'Steam is a Flatpak: the prefix registry is not written from outside of it'
        proton = self.proton()
        if proton is None:
            return 'Proton %s of the prefix is not installed: start the game once through Steam' % (
                P.prefix_version(device.compatdata) or '?')
        try:
            runtime_command(proton, device.proton_dirs)
        except RegistryError as exc:
            return str(exc)
        return ''

    # ---------------------------------------------------------- writing
    def set(self, key: str, name: str, typ: str, value: object) -> None:
        """one value"""
        self.apply([(key, name, typ, value)])

    def delete(self, key: str, name: str) -> None:
        """remove one value (the key stays)"""
        self.apply([(key, name, None, None)])

    def apply(self, changes: Iterable[tuple]) -> None:
        """(key, name, type or None = delete, value) all with one import; read back, else the old state and RegistryError"""
        wanted = {}
        for key, name, typ, value in changes:          # the last change of a value counts
            wanted[(split_key(key).casefold(), name.casefold())] = dict(
                key=split_key(key), name=name, new=None if typ is None else dict(type=typ, value=value))
        rows = [row for row in wanted.values() if not self._is(row)]
        if not rows:
            return
        why = self.why_not()
        if why:
            raise RegistryError(why)
        if P.running_game(self.device, self.lister):
            raise RegistryError('the game runs: close it first (wineserver writes the registry back when it ends)')
        backup = P.free_name(self.file.with_name('%s.before_trudlcport_%s' % (self.file.name, P.stamp())))
        shutil.copy2(self.file, backup)
        said = self._import(rows)
        if self._wait(lambda: all(self._is(row) for row in rows), WAIT_S if said.startswith('exit 0') else 0):
            return
        missing = ['%s\\%s' % (row['key'], row['name']) for row in rows if not self._is(row)]
        raise RegistryError('not set: %s (%s); %s' % (', '.join(missing), said, self._put_back(backup)))

    def _is(self, row: dict) -> bool:
        """the value in the file is the wanted one (or gone)"""
        return plain(self._entry('HKCU\\' + row['key'], row['name'])) == plain(row['new'])

    def command(self, reg_file: Path) -> list[str]:
        """the whole command line of the import"""
        proton = self.proton()
        return runtime_command(proton, self.device.proton_dirs) + [
            str(proton / 'proton'), VERB, 'reg', 'import', P.wine_path(reg_file.resolve().as_posix())]

    def environment(self) -> dict[str, str]:
        """what Proton wants to know; STEAM_COMPAT_MOUNTS shows Proton and the prefix to the runtime (an SD card)"""
        env = {name: value for name, value in os.environ.items() if name not in DROP_ENV}
        compat = str(self.device.compatdata)
        env.update(STEAM_COMPAT_CLIENT_INSTALL_PATH=str(self.device.steam_root), STEAM_COMPAT_DATA_PATH=compat,
                   STEAM_COMPAT_MOUNTS='%s:%s' % (self.proton(), compat))
        return env

    def _import(self, rows: list[dict]) -> str:
        """write the .reg file beside the prefix, import it, remove it; 'exit N: ...' or why it did not run"""
        reg_file = P.free_name(self.device.compatdata / ('trudlcport_%s.reg' % P.stamp()))
        try:
            P.write_reg_file(rows, reg_file)
            code, text = self.run(self.command(reg_file), self.environment())
            return 'exit %d%s' % (code, ': ' + text if text and code else '')
        except (OSError, subprocess.SubprocessError) as exc:
            return '%s: %s' % (type(exc).__name__, exc)
        finally:
            reg_file.unlink(missing_ok=True)           # this run's own file

    def _wait(self, done: Callable[[], bool], seconds: float) -> bool:
        """ask done() until it is true or the time is over"""
        for _step in range(int(seconds / STEP_S)):
            if done():
                return True
            self.sleep(STEP_S)
        return done()

    def _put_back(self, backup: Path) -> str:
        """the copy of user.reg back in its place once nobody writes the file any more"""
        if self.file.is_file() and self.file.read_bytes() == backup.read_bytes():
            return 'the registry of the prefix is as before'
        seen = [None, 0.0]

        def quiet() -> bool:
            """user.reg was not written for QUIET_S"""
            now = self.file.stat().st_mtime_ns if self.file.is_file() else -1
            seen[:] = [now, seen[1] + STEP_S if now == seen[0] else 0.0]
            return seen[1] >= QUIET_S
        self._wait(quiet, WAIT_S)
        try:
            if self.file.is_file():
                os.rename(self.file, P.free_name(self.file.with_name('%s.failed_%s' % (self.file.name, P.stamp()))))
            shutil.copy2(backup, self.file)
        except OSError as exc:
            return 'the registry was NOT put back (%s): copy %s over %s by hand' % (exc, backup.name, self.file)
        return 'the registry of the prefix was put back from %s' % backup.name


if __name__ == '__main__':
    if '--selftest' in sys.argv[1:]:
        import tru_proton_reg_selftest
        sys.exit(tru_proton_reg_selftest.run())
    print(__doc__)
