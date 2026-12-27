#!/usr/bin/env python3
"""Self test of tru_proton_reg.py (python -I scripts/tru_proton_reg.py --selftest): a made-up Steam library with a prefix, a Proton
version and its runtime; the run of Proton is a function that changes the made-up user.reg like wineserver does (some time
after the end of the import). No process is started, no real prefix or registry is read.

Covered: what is missing (prefix, Proton, runtime, Flatpak); reading; one import for several values with the right command
line, environment and backup, everything else in user.reg unchanged; text with quotes, a backslash and an umlaut, binary;
nothing to do = no run; delete; the game runs; an import that fails, does nothing or writes something else: the old state is
back; install, verify, remove and the check before an install through tru_extras.py; the lock.
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tru_extras as X  # noqa: E402
import tru_find  # noqa: E402
import tru_platform as P  # noqa: E402
import tru_platform_selftest as made_up  # noqa: E402
import tru_proton_reg as R  # noqa: E402
from tru_tools_selftest import Checks, replaced  # noqa: E402

KEY = 'HKCU\\Software\\TruDlcSelftest'
RUNTIME_APP = '4183110'
TEXT = 'a "quoted" path\\with ä'


def library(tmp: Path) -> P.Device:
    """a Steam library: the game, its prefix, Proton 11.0 with its manifest, the runtime it names"""
    device = made_up.make_library(tmp)
    common = tmp / 'steamapps' / 'common'
    made_up.write(common / 'Proton 11.0' / 'proton', '#!/usr/bin/env python3\n')
    made_up.write(common / 'Proton 11.0' / R.MANIFEST, '"manifest"\n{\n  "version" "2"\n  "commandline" "/proton %%verb%%"\n'
                  '  "require_tool_appid" "%s"\n}\n' % RUNTIME_APP)
    made_up.write(tmp / 'steamapps' / ('appmanifest_%s.acf' % RUNTIME_APP),
                  '"AppState"\n{\n  "appid" "%s"\n  "installdir" "SteamLinuxRuntime_4"\n}\n' % RUNTIME_APP)
    made_up.write(common / 'SteamLinuxRuntime_4' / R.MANIFEST,
                  '"manifest"\n{\n  "commandline" "/_v2-entry-point --verb=%verb% --"\n}\n')
    return device


def reg_values(path: Path) -> dict:
    """every value of a user.reg: {(key, name): (type, value)}"""
    return {(key, name): value for key, values in P.WineRegFile.read(path).keys.items() for name, value in values.items()}


def imported(user_reg: str, reg_file: str) -> str:
    """user.reg after an import of the .reg text (the parts this test needs: keys, values, deleted values)"""
    lines, key = user_reg.rstrip('\n').split('\n'), ''
    for line in reg_file.splitlines():
        if line.startswith('[HKEY_CURRENT_USER\\'):
            key = '[%s]' % line[len('[HKEY_CURRENT_USER\\'):-1].replace('\\', '\\\\')
            if not any(have.startswith(key) for have in lines):
                lines += ['', key + ' 1700000000']
            continue
        if not line.startswith('"'):
            continue
        name = line[:line.index('"=') + 2]
        at = next(i for i, have in enumerate(lines) if have.startswith(key)) + 1
        end = next((i for i in range(at, len(lines)) if lines[i].startswith('[')), len(lines))
        body = [have for have in lines[at:end] if not have.startswith(name)]
        lines[at:end] = ([] if line.endswith('=-') else [line]) + body
    return '\n'.join(lines) + '\n'


class Wine:
    """the stand-in of Proton: imports the .reg file; user.reg is written at the third sleep after it"""

    def __init__(self, device: P.Device) -> None:
        """nothing ran yet; code = the exit code, change = what becomes of the new user.reg text (None = it is not written)"""
        self.file = (device.pfx or Path()) / 'user.reg'
        self.calls: list[tuple[list[str], dict[str, str]]] = []
        self.code, self.change = 0, lambda text: text
        self.waiting: list[str | None] = []

    def run(self, command: list[str], env: dict[str, str]) -> tuple[int, str]:
        """the run of one command line"""
        self.calls.append((command, env))
        path = command[-1]
        if path.startswith(P.WINE_UNIX_DRIVE + ':'):
            path = path[2:].replace('\\', '/')
        text = Path(path).read_bytes().decode('utf-16')
        new = self.change(imported(self.file.read_text(encoding='utf-8'), text))
        self.waiting = [None, None, new] if self.code == 0 else []
        return self.code, 'made-up output'

    def sleep(self, _seconds: float) -> None:
        """time passes: wineserver writes its file"""
        text = self.waiting.pop(0) if self.waiting else None
        if text is not None:
            self.file.write_text(text, encoding='utf-8', newline='\n')


def registry(device: P.Device, running: bool = False) -> tuple[R.ProtonRegistry, Wine]:
    """the registry of the made-up prefix and its stand-in of Proton"""
    wine = Wine(device)
    return R.ProtonRegistry(device, wine.run, lambda **_kw: [made_up.FakeProc(1)] if running else [], wine.sleep), wine


def refused(call: Callable[[], object]) -> str:
    """the text of the RegistryError, '' without one"""
    try:
        call()
    except R.RegistryError as exc:
        return str(exc)
    return ''


def copies(device: P.Device, kind: str) -> list[Path]:
    """the user.reg.<kind>_* files of the prefix"""
    return sorted(device.pfx.glob('user.reg.%s_*' % kind))


def test_missing(tmp: Path, c: Checks) -> None:
    """what keeps the values from being set, before anything runs"""
    device = library(tmp / 'a')
    reg, wine = registry(device)
    c.ok(reg.why_not() == '', 'everything there: %s' % reg.why_not())
    os.rename(tmp / 'a' / 'steamapps' / ('appmanifest_%s.acf' % RUNTIME_APP), tmp / 'gone.acf')
    c.ok(RUNTIME_APP in reg.why_not() and RUNTIME_APP in refused(lambda: reg.set(KEY, 'A', 'REG_DWORD', 1)) and not wine.calls and
         not copies(device, 'before_trudlcport'), 'the runtime Proton names is missing: refused, nothing runs (%s)' % reg.why_not())
    made_up.write(tmp / 'a' / 'steamapps' / 'common' / 'Proton 11.0' / R.MANIFEST, '"manifest"\n{\n}\n')
    c.ok(reg.why_not() == '' and Path(reg.command(tmp / 'x.reg')[0]).name == 'proton', 'a Proton that names no runtime runs by itself')
    made_up.write(device.compatdata / 'version', '9.0-1\n')
    c.ok('9.0-1' in reg.why_not(), 'the Proton version of the prefix is not installed: %s' % reg.why_not())
    c.ok('no Proton prefix' in registry(P.Device('proton', device.game))[0].why_not(), 'no prefix')
    flat = P.Device('proton', device.game, compatdata=device.compatdata, steam_root=tmp / '.var' / 'app' / R.FLATPAK / 'Steam')
    c.ok('Flatpak' in registry(flat)[0].why_not(), 'Steam as a Flatpak')
    c.ok('HKCU' in refused(lambda: reg.set('HKLM\\Software\\X', 'A', 'REG_DWORD', 1)), 'HKLM is refused')


def test_apply(tmp: Path, c: Checks) -> None:
    """one import, read back, everything else as before"""
    device = library(tmp / 'my library')
    reg, wine = registry(device)
    user_reg = device.pfx / 'user.reg'
    before, original = reg_values(user_reg), user_reg.read_bytes()
    c.ok(reg.get('HKCU\\' + P.GAME_KEY.upper(), 'LANGUAGE') == [before[(P.GAME_KEY.casefold(), 'Language')][1], 'REG_DWORD'] and
         reg.get(KEY, 'A') is None, 'reading: any case, None without the value')
    changes = [(KEY, 'A', 'REG_DWORD', 5), (KEY, 'Text', 'REG_SZ', TEXT), (KEY, 'Bin', 'REG_BINARY', '0AFF'),
               ('HKCU\\' + P.GAME_KEY, 'Language', 'REG_DWORD', 3)]
    reg.apply(changes)
    after = reg_values(user_reg)
    c.ok(reg.get(KEY, 'A') == [5, 'REG_DWORD'] and reg.get(KEY, 'Text') == [TEXT, 'REG_SZ'] and reg.get(KEY, 'Bin') == [
        '0aff', 'REG_BINARY'] and all(reg.holds(*change) for change in changes), 'number, text and binary set and read back')
    changed = {k for k in before if after.get(k) != before[k]}
    c.ok(changed == {(P.GAME_KEY.casefold(), 'Language')} and len(after) == len(before) + 3, 'no other value changed (%s)' % changed)
    command, env = wine.calls[0]
    common = tmp / 'my library' / 'steamapps' / 'common'
    c.ok(len(wine.calls) == 1 and command[:7] == [str(common / 'SteamLinuxRuntime_4' / '_v2-entry-point'), '--verb=runinprefix', '--',
                                                  str(common / 'Proton 11.0' / 'proton'), 'runinprefix', 'reg', 'import'],
         'one import inside the runtime (%s)' % command)
    c.ok(env['STEAM_COMPAT_DATA_PATH'] == str(device.compatdata) and env['STEAM_COMPAT_CLIENT_INSTALL_PATH'] == str(device.steam_root) and
         env['STEAM_COMPAT_MOUNTS'] == '%s:%s' % (common / 'Proton 11.0', device.compatdata), 'the environment of Proton')
    kept = copies(device, 'before_trudlcport')
    c.ok(len(kept) == 1 and kept[0].read_bytes() == original and not list(device.compatdata.glob('*.reg')),
         'user.reg kept, the .reg file gone')
    reg.apply(changes)
    c.ok(len(wine.calls) == 1 and len(copies(device, 'before_trudlcport')) == 1, 'values that are right already: nothing runs')
    reg.apply([(KEY, 'A', None, None), (KEY, 'not there', None, None)])
    c.ok(reg.get(KEY, 'A') is None and reg.get(KEY, 'Text') == [TEXT, 'REG_SZ'] and len(wine.calls) == 2, 'a value deleted, the others stay')


def test_failures(tmp: Path, c: Checks) -> None:
    """every failure ends with the old user.reg and a reason"""
    device = library(tmp / 'lib')
    reg, wine = registry(device)
    user_reg = device.pfx / 'user.reg'
    original = user_reg.read_bytes()
    ask = lambda: reg.apply([(KEY, 'A', 'REG_DWORD', 5)])   # noqa: E731
    busy, unused = registry(device, running=True)
    c.ok('the game runs' in refused(lambda: busy.set(KEY, 'A', 'REG_DWORD', 5)) and not unused.calls and not copies(
        device, 'before_trudlcport'), 'the game runs: nothing is written')
    wine.code = 1
    text = refused(ask)
    c.ok('exit 1' in text and 'as before' in text and user_reg.read_bytes() == original and not copies(device, 'failed'),
         'the import fails: %s' % text)
    wine.code, wine.change = 0, lambda _text: None
    text = refused(ask)
    c.ok('not set' in text and 'exit 0' in text and user_reg.read_bytes() == original, 'the import does nothing: %s' % text)
    wine.change = lambda text: text.replace('"A"=dword:00000005', '"A"=dword:00000006')
    text = refused(ask)
    c.ok('put back' in text and user_reg.read_bytes() == original and [reg_values(p)[(R.split_key(KEY).casefold(), 'A')][1]
                                                                    for p in copies(device, 'failed')] == [6],
         'another value comes out: the old user.reg is back, the other one kept (%s)' % text)
    wine.change = lambda text: text
    ask()
    c.ok(reg.get(KEY, 'A') == [5, 'REG_DWORD'], 'afterwards it works')
    try:
        R.run_program([sys.executable, '-c', ''], {})
        blocked = False
    except PermissionError:
        blocked = True
    c.ok(blocked, 'the lock: no real Proton in a self-test')


def test_extras(tmp: Path, c: Checks) -> None:
    """an extra with registry values under Proton: check before the install, install, verify, remove"""
    device = library(tmp / 'lib')
    reg, wine = registry(device)
    game = str(device.game)
    reg.set(KEY, 'Dof', 'REG_DWORD', 7)
    extra = X._manifest('dof', registry=[{'key': KEY, 'name': 'Dof', 'type': 'REG_DWORD', 'value': 1},
                                         {'key': KEY, 'name': 'Mode', 'type': 'REG_SZ', 'value': TEXT}])
    ready = [dict(extra=extra, files={n: n.encode() for n in extra['files']}, origin='made up', sha256=None)]
    record: dict = {}
    X.install(game, record, ready, 'T1', reg)
    c.ok(len(wine.calls) == 2 and not X.verify(game, record, reg) and [row['old'] for row in record['extras']['dof']['registry']] == [
        [7, 'REG_DWORD'], None], 'install: both values with one import, the old one recorded (%s)' % record['extras']['dof']['registry'])
    reg.set(KEY, 'Dof', 'REG_DWORD', 0)
    c.ok(len(X.verify(game, record, reg)) == 1, 'verify sees a changed value')
    wine.code = 1
    lines = X.remove(game, record, ['dof'], 'T2', reg)
    c.ok('NOT removed' in lines[0] and 'dof' in record['extras'] and (device.game / extra['files'][0]).is_file(),
         'the registry refuses: the extra stays whole (%s)' % lines)
    wine.code = 0
    X.remove(game, record, ['dof'], 'T3', reg)
    c.ok(reg.get(KEY, 'Dof') == [7, 'REG_DWORD'] and reg.get(KEY, 'Mode') is None and not record['extras'] and not (
        device.game / extra['files'][0]).exists(), 'remove: the old value back, the new one gone, the files renamed')
    data = dict(extra, kind='data')                    # no exe gate in this part
    for device_, wanted in ((device, ''), (P.Device('proton', device.game), 'no Proton prefix')):
        found = X.prepare([data], ['dof'], None, registry=registry(device_)[0], game=game, os_name='posix')[2]
        why = [p for p in found if 'registry' in p]
        c.ok((wanted in why[0]) if wanted else not why, 'check before an install: %s' % (found,))
    with replaced(R, device_of=lambda _game: device):
        os.environ.pop(X.TEST_REGISTRY_ENV, None)
        c.ok(os.name == 'nt' or X.registry_why_not(game) == '', 'on Linux the game folder leads to its prefix')


@tru_find.locked_test
def run() -> int:
    """all tests; exit code 1 on a failure"""
    c = Checks()
    with tempfile.TemporaryDirectory(prefix='trudlc_proton_') as base:
        for test in (test_missing, test_apply, test_failures, test_extras):
            folder = Path(base) / test.__name__
            folder.mkdir()
            before = c.count
            test(folder, c)
            print('  %-14s %d checks' % (test.__name__, c.count - before))
    print('tru_proton_reg selftest: %d checks, %d failed -> %s' % (c.count, len(c.fails), 'FAIL' if c.fails else 'pass'))
    return 1 if c.fails else 0


if __name__ == '__main__':
    sys.exit(run())
