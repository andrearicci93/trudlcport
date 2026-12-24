#!/usr/bin/env python3
"""Self test of tru_platform.py (python -I scripts/tru_platform.py --selftest): synthetic folders only, no game data,
no real registry, no network, no process is started or ended.

Covered: the Wine .reg reader (escapes, NUL padding, hex continuation, qword, expand strings, any-case keys), step 0
on a good and a broken Proton prefix (system.reg against default_pfx, PlugPlay / winebus, *.reg.new), a prefix that
does not exist yet, a missing Proton template, a Proton folder found by its version file, the Windows view through a
fake registry (Steam and GOG), ModLoader (proxy / RAD original / no ASI / unknown), the end credits in any case, the
settings profile (export, plan, apply with read-back, backup, game running, Proton .reg file + runinprefix command,
Proton --apply refused), hardware from synthetic /proc files, the build-time estimate against the SPD2 numbers and the
Steam Machine run, the whole-build estimate per audio / texture encoder (expected from the files, loaded by
--measure), the plan for one and two devices, build export / import (manifest, tamper check, plan, apply with
renamed backups, game running), the texts in English, German and Italian, and the tru_setup.py platform entry.
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tru_platform as P  # noqa: E402
import tru_setup  # noqa: E402

GAME_NAME = 'Tomb Raider Underworld'
PROXY_BYTES = b'synthetic modloader proxy'
RAD_BYTES = b'synthetic rad original'
PAD_GUID = '00000000-0000-0000-5849-6e70757400'


class Checks:
    """counts checks and failures"""

    def __init__(self) -> None:
        """no checks yet"""
        self.count = 0
        self.fails: list[str] = []

    def ok(self, condition: bool, what: str) -> None:
        """one check"""
        self.count += 1
        if not condition:
            self.fails.append(what)
            print('  FAIL', what)


class FakeRegistry:
    """a registry in memory: {(root, key casefolded): {name: (type, value)}}"""

    def __init__(self, data: dict | None = None) -> None:
        """start with data"""
        self.data: dict = {}
        for (root, key), values in (data or {}).items():
            self.data[(root, key.casefold())] = dict(values)

    def values(self, root: str, key: str) -> dict | None:
        """a copy of the values of a key, None when missing"""
        found = self.data.get((root, key.casefold()))
        return dict(found) if found is not None else None

    def set(self, root: str, key: str, name: str, typ: str, value: object) -> None:
        """write one value"""
        self.data.setdefault((root, key.casefold()), {})[name] = (typ, value)


class FakeProc:
    """a process entry as list_processes returns it"""

    def __init__(self, pid: int) -> None:
        """only the pid is read"""
        self.pid = pid


def md5(data: bytes) -> str:
    """md5 of bytes"""
    return hashlib.md5(data).hexdigest()


def write(path: Path, data: bytes | str) -> Path:
    """a file with its folders"""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode('utf-8'))
    return path


def quiet(call: Callable[[], object]) -> tuple[object, str]:
    """run call with its printed lines captured"""
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        result = call()
    return result, buffer.getvalue()


# ------------------------------------------------------------------ synthetic Wine files
def wine_key(key: str) -> str:
    """a key name as Wine writes it (backslashes doubled)"""
    return key.replace('\\', '\\\\')


def wine_reg(keys: dict[str, list[str]], filler: int = 0, relative: str = 'Machine') -> str:
    """a Wine registry file: the given keys with their value lines, plus filler keys up to about filler lines"""
    out = ['WINE REGISTRY Version 2', ';; All keys relative to \\\\%s' % relative, '', '#arch=win64', '']
    for key, lines in keys.items():
        out += ['[%s] 1766190000' % wine_key(key), '#time=1dc7000000000000'] + lines + ['']
    number = 0
    while len(out) < filler:
        out += ['[Software\\\\Filler\\\\Key%d] 1766190000' % number, '"Value"=dword:00000001', '']
        number += 1
    return '\n'.join(out) + '\n'


def good_user_reg() -> str:
    """user.reg of a prefix in which the game ran: pad chosen (Wine's NUL padding), German, graphics"""
    padded = PAD_GUID + '\\0' * 6
    return wine_reg({P.GAME_KEY: ['"ExtendedDialog"=dword:00000001', '"Gamepad"="%s"' % padded,
                                  '"Language"=dword:00000002', '"SubtitleLanguage"=dword:00000002'],
                     P.GRAPHICS_KEY: ['"AntiAliasing"=dword:00000008', '"EnableVSync"=dword:00000001',
                                      '"Fullscreen"=dword:00000001', '"FullscreenModeID"=dword:3c438780']},
                    relative='User\\\\S-1-5-21-0-0-0-1000')


def good_system_reg(filler: int) -> str:
    """system.reg with the Steam marker and both services"""
    return wine_reg({P.STEAM_APP_KEY: ['"directx"=dword:00000001', '"GamingRepair"=dword:00000001'],
                     P.SERVICES_KEY + 'PlugPlay': ['"Start"=dword:00000002'],
                     P.SERVICES_KEY + 'winebus': ['"Start"=dword:00000002']}, filler)


def make_library(root: Path, broken: bool = False, template: bool = True) -> P.Device:
    """a Steam library with the game, its compatdata/8140 prefix and Proton 11.0 (template 1 000 lines)"""
    common = root / 'steamapps' / 'common'
    game = common / GAME_NAME
    for name in ('tru.exe', 'bigfile.000', 'patch.000'):
        write(game / name, b'x')
    write(game / 'binkw32.dll', PROXY_BYTES)
    write(game / 'ModLoader.asi', b'asi')
    write(game / 'movies' / 'CREDITS_dlc1.bik', b'c1')
    write(game / 'movies' / 'credits_DLC2.bik', b'c2')
    if template:
        write(common / 'Proton 11.0' / 'files' / 'share' / 'default_pfx' / 'system.reg', good_system_reg(1000))
    compat = root / 'steamapps' / 'compatdata' / P.APP_ID
    write(compat / 'version', '11.0-100\n')
    pfx = compat / 'pfx'
    if broken:
        write(pfx / 'system.reg', wine_reg({}, 50))
        write(pfx / 'system.reg.new', b'\0' * 64)
        write(pfx / 'user.reg', wine_reg({P.GAME_KEY: ['"Gamepad"="%s"' % ('0' * 8 + '\\0' * 4)]}))
    else:
        write(pfx / 'system.reg', good_system_reg(1000))
        write(pfx / 'user.reg', good_user_reg())
        docs = pfx / 'drive_c' / 'users' / P.PROTON_USER / 'Documents'
        write(docs / 'Eidos' / 'Tomb Raider - Underworld' / 'Autosave.TRUSave', b'save')
    documents = pfx / 'drive_c' / 'users' / P.PROTON_USER / 'Documents'
    return P.Device('proton', game, 'steam', compat, documents, root, [common])


def states(report: dict) -> dict[str, str]:
    """{code: state} of a check report"""
    return {item['code']: item['state'] for item in report['items']}


# ------------------------------------------------------------------ tests
def test_wine_reader(tmp: Path, c: Checks) -> None:
    """escapes, NUL padding, hex continuation, qword, str(2), keys in any case"""
    text = '\n'.join([
        'WINE REGISTRY Version 2', '',
        '[Software\\\\Crystal Dynamics\\\\Tomb Raider: Underworld] 1766190000',
        '#time=1dc7000000000000',
        '"Gamepad"="%s\\0\\0\\0"' % PAD_GUID,
        '"Quote \\"x\\""="a\\\\b\\"c"',
        '"Bin"=hex:01,02,\\',
        '  03,04',
        '"Big"=hex(b):01,00,00,00,00,00,00,00',
        '"Path"=str(2):"%SystemRoot%\\\\x"',
        '"Num"=dword:ffffffff',
        '@="default"', ''])
    reg = P.WineRegFile(text)
    values = reg.values('software\\crystal dynamics\\TOMB RAIDER: UNDERWORLD') or {}
    c.ok(P.gamepad_text(values.get('Gamepad', ('', ''))[1]) == PAD_GUID, 'Wine NUL padding removed from Gamepad')
    c.ok(values.get('Quote "x"') == ('REG_SZ', 'a\\b"c'), 'escaped quotes and backslashes: %r' % (
        values.get('Quote "x"'),))
    c.ok(values.get('Bin') == ('REG_BINARY', b'\x01\x02\x03\x04'), 'hex continuation line: %r' % (values.get('Bin'),))
    c.ok(values.get('Big') == ('REG_QWORD', 1), 'hex(b) as qword')
    c.ok(values.get('Path') == ('REG_EXPAND_SZ', '%SystemRoot%\\x'), 'str(2) as expand string')
    c.ok(values.get('Num') == ('REG_DWORD', 0xffffffff), 'dword ffffffff')
    c.ok(values.get('') == ('REG_SZ', 'default'), 'default value @')
    c.ok(P.WineRegFile.read(tmp / 'none.reg').exists is False, 'a missing file reads as empty')


def test_good_prefix(tmp: Path, c: Checks) -> None:
    """a prefix in which the game ran: every point ok"""
    device = make_library(tmp / 'lib')
    report = P.check_device(device, P.WineRegistry(device.pfx), md5(PROXY_BYTES), md5(RAD_BYTES))
    got = states(report)
    c.ok(set(got.values()) == {'ok'} and len(got) == 9, 'good prefix: all 9 points ok: %s' % got)
    c.ok(report['ready'] and not report['actions'], 'good prefix: ready, nothing to do')
    item = next(i for i in report['items'] if i['code'] == 'prefix')
    c.ok(item['args'][1] == P.count_lines(device.proton_dirs[0] / 'Proton 11.0' / 'files' / 'share' / 'default_pfx'
                                          / 'system.reg'), 'template line count from Proton 11.0: %s' % item['args'])
    gamepad = next(i for i in report['items'] if i['code'] == 'gamepad')
    c.ok(gamepad['args'] == [PAD_GUID], 'gamepad shown without padding: %s' % gamepad['args'])
    c.ok(P.compatdata_of(device.game) == device.compatdata, 'compatdata/8140 found from the game folder')
    found = P.device_for(str(device.game), str(device.pfx), os_name='posix')
    c.ok(found.compatdata == device.compatdata and found.kind == 'proton', '--prefix pfx -> compatdata/8140')
    c.ok(str(found.documents).replace('\\', '/').endswith('users/steamuser/Documents'), 'Documents of steamuser')


def test_broken_prefix(tmp: Path, c: Checks) -> None:
    """the case of 20.12.2026: short system.reg, no services, system.reg.new, no language, pad zeros"""
    device = make_library(tmp / 'lib', broken=True)
    report = P.check_device(device, P.WineRegistry(device.pfx), md5(PROXY_BYTES), md5(RAD_BYTES))
    got = states(report)
    c.ok(got['prefix'] == 'missing', 'broken prefix seen: %s' % got)
    item = next(i for i in report['items'] if i['code'] == 'prefix')
    c.ok(item['args'][3] == 'PlugPlay, winebus' and item['args'][4] == 'system.reg.new',
         'missing services and leftover named: %s' % item['args'])
    c.ok(got['gamepad'] == 'missing' and got['language'] == 'missing' and got['directx'] == 'missing',
         'zeros pad, no language, no directx: %s' % got)
    codes = [a['code'] for a in report['actions']]
    c.ok(codes[:2] == ['prefix', 'start'] and not report['ready'], 'prefix action first, then start: %s' % codes)
    command = report['actions'][0]['args'][1]
    c.ok('destroyprefix' in command and 'Proton 11.0' in command and 'STEAM_COMPAT_DATA_PATH' in command,
         'vendor verb with the prefix version: %s' % command)
    c.ok((device.compatdata / 'pfx' / 'system.reg.new').is_file() and device.compatdata.is_dir(),
         'the check changes nothing (leftover and folder still there)')


def test_prefix_variants(tmp: Path, c: Checks) -> None:
    """no prefix yet, a missing template, a Proton folder found by its version file"""
    device = make_library(tmp / 'a')
    no_pfx = P.Device('proton', device.game, 'steam', tmp / 'a' / 'none' / P.APP_ID, None, None, device.proton_dirs)
    item = P.check_prefix(no_pfx, P.WineRegistry(no_pfx.pfx))
    c.ok(item.state == 'missing' and item.detail == 'prefix_none', 'no prefix yet: %s' % item)
    report = P.check_device(no_pfx, P.WineRegistry(no_pfx.pfx), md5(PROXY_BYTES))
    c.ok(states(report)['save_folder'] == 'unknown' and not report['ready'], 'no prefix: not ready')
    bare = make_library(tmp / 'b', template=False)
    item = P.check_prefix(bare, P.WineRegistry(bare.pfx))
    c.ok(item.state == 'unknown' and item.detail == 'prefix_no_template', 'template missing -> unknown: %s' % item)
    common = tmp / 'c'
    write(common / 'GE-Proton11-1' / 'version', '1766190000 proton-11.0-100\n')
    write(common / 'GE-Proton11-1' / 'files' / 'share' / 'default_pfx' / 'system.reg', 'x\n')
    c.ok(P.find_proton('11.0-100', [common]) == common / 'GE-Proton11-1', 'Proton folder by its version file')
    c.ok(P.find_proton('', [common]) is None, 'no version -> no template')


def windows_fake(language: int = 2) -> FakeRegistry:
    """the Windows registry of a PC on which the game ran"""
    return FakeRegistry({
        ('HKLM', P.STEAM_APP_KEY): {'directx': ('REG_DWORD', 1)},
        ('HKCU', P.GAME_KEY): {'Gamepad': ('REG_SZ', PAD_GUID), 'Language': ('REG_DWORD', language),
                               'SubtitleLanguage': ('REG_DWORD', language), 'ExtendedDialog': ('REG_DWORD', 1),
                               'Other': ('REG_SZ', 'not in the profile')},
        ('HKCU', P.GRAPHICS_KEY): {'AntiAliasing': ('REG_DWORD', 0), 'EnableDepthOfField': ('REG_DWORD', 1),
                                   'Blob': ('REG_BINARY', b'\x00\x01'),
                                   'AdapterIdentifier': ('REG_SZ', '{synthetic-adapter}')}})


def windows_game(root: Path) -> tuple[Path, Path]:
    """a game folder (Steam layout) and a Documents folder with a save"""
    game = root / 'steamapps' / 'common' / GAME_NAME
    for name in ('tru.exe', 'bigfile.000', 'patch.000'):
        write(game / name, b'x')
    write(game / 'binkw32.dll', PROXY_BYTES)
    write(game / 'ModLoader.asi', b'asi')
    write(game / 'Movies' / 'credits_DLC1.bik', b'c1')
    write(game / 'Movies' / 'credits_DLC2.bik', b'c2')
    docs = root / 'Documents'
    write(docs / 'Eidos' / 'Tomb Raider - Underworld' / 'Autosave.TRUSave', b'save')
    return game, docs


def test_windows(tmp: Path, c: Checks) -> None:
    """the Windows view through a fake registry: Steam ok, GOG without marker, nothing set yet"""
    game, docs = windows_game(tmp)
    device = P.Device('windows', game, P.store_of(game), documents=docs)
    report = P.check_device(device, windows_fake(), md5(PROXY_BYTES), md5(RAD_BYTES))
    got = states(report)
    c.ok(set(got.values()) == {'ok'} and 'prefix' not in got and len(got) == 8, 'Windows: 8 points ok: %s' % got)
    gog = P.Device('windows', game, 'other', documents=docs)
    got = states(P.check_device(gog, windows_fake(), md5(PROXY_BYTES)))
    c.ok(got['directx'] == 'unknown', 'GOG: no Steam marker -> unknown')
    report = P.check_device(device, FakeRegistry(), md5(PROXY_BYTES))
    got = states(report)
    c.ok(all(got[k] == 'missing' for k in ('directx', 'game_key', 'graphics', 'gamepad', 'language')),
         'nothing set yet: all registry points missing: %s' % got)
    c.ok([a['code'] for a in report['actions']] == ['start'], 'action: start the game once')


def test_modloader_credits(tmp: Path, c: Checks) -> None:
    """ModLoader states and the end credits in any case"""
    game = tmp / 'game'
    c.ok(P.check_modloader(game, md5(PROXY_BYTES), md5(RAD_BYTES)).detail == 'modloader_no_bink', 'no binkw32.dll')
    write(game / 'binkw32.dll', RAD_BYTES)
    c.ok(P.check_modloader(game, md5(PROXY_BYTES), md5(RAD_BYTES)).detail == 'modloader_rad', 'RAD original')
    write(game / 'binkw32.dll', PROXY_BYTES)
    c.ok(P.check_modloader(game, md5(PROXY_BYTES), md5(RAD_BYTES)).detail == 'modloader_no_asi', 'proxy, no ASI')
    write(game / 'binkw32.dll', b'other')
    item = P.check_modloader(game, md5(PROXY_BYTES), md5(RAD_BYTES))
    c.ok(item.state == 'unknown' and item.args == [md5(b'other')[:8]], 'unknown binkw32.dll: %s' % item)
    c.ok(P.check_modloader(None).state == 'unknown', 'no game folder -> unknown')
    write(game / 'MOVIES' / 'Credits_DLC1.BIK', b'c1')
    item = P.check_credits(game)
    c.ok(item.state == 'missing' and 'credits_DLC2.bik' in item.args[0], 'one film missing: %s' % item)
    write(game / 'MOVIES' / 'CREDITS_DLC2.bik', b'c2')
    c.ok(P.check_credits(game).state == 'ok', 'both films found in any case')


def test_settings_windows(tmp: Path, c: Checks) -> None:
    """profile export, plan, apply with backup and read-back, game running"""
    source = windows_fake(language=2)
    profile = P.export_profile(source, source='test')
    main = profile['keys'][P.GAME_KEY]
    c.ok(sorted(main) == ['ExtendedDialog', 'Gamepad', 'Language', 'SubtitleLanguage'], 'profile: only the 4 values')
    c.ok(profile['keys'][P.GRAPHICS_KEY]['Blob'] == dict(type='REG_BINARY', value='0001'), 'binary values as hex')
    c.ok('AdapterIdentifier' not in profile['keys'][P.GRAPHICS_KEY]
         and 'AdapterIdentifier' in P.export_profile(source, P.ALL_PARTS)['keys'][P.GRAPHICS_KEY],
         'adapter values only with --parts adapter')
    path = tmp / 'profile.json'
    P.write_json(path, profile)
    target = windows_fake(language=0)
    target.data.pop(('HKCU', P.GRAPHICS_KEY.casefold()))
    rows = P.profile_rows(P.load_json(path), target)
    changes = sorted(r['name'] for r in rows if r['change'])
    c.ok(changes == ['AntiAliasing', 'Blob', 'EnableDepthOfField', 'Language', 'SubtitleLanguage'],
         'plan: changed and new values: %s' % changes)
    only = P.profile_rows(P.load_json(path), target, ('language',))
    c.ok(sorted(r['name'] for r in only) == ['ExtendedDialog', 'Language', 'SubtitleLanguage'], '--parts language')
    device = P.Device('windows', tmp / 'game')
    code, _ = quiet(lambda: P.import_settings(path, device, target, lister=lambda game: []))
    c.ok(code == 0 and target.values('HKCU', P.GAME_KEY)['Language'] == ('REG_DWORD', 0), 'dry run writes nothing')
    code, text = quiet(lambda: P.import_settings(path, device, target, apply=True, lister=lambda game: [FakeProc(7)]))
    c.ok(code == 3 and target.values('HKCU', P.GAME_KEY)['Language'] == ('REG_DWORD', 0), 'game running -> stop')
    code, text = quiet(lambda: P.import_settings(path, device, target, apply=True, lister=lambda game: []))
    backups = [p for p in tmp.iterdir() if p.name.startswith('profile.backup_')]
    c.ok(code == 0 and target.values('HKCU', P.GAME_KEY)['Language'] == ('REG_DWORD', 2), 'apply: %s' % text)
    c.ok(len(backups) == 1 and P.load_json(backups[0])['keys'][P.GAME_KEY]['Language']['value'] == 0,
         'backup holds the old values')
    c.ok(target.values('HKCU', P.GRAPHICS_KEY)['Blob'] == ('REG_BINARY', b'\x00\x01'), 'binary written back as bytes')
    code, text = quiet(lambda: P.import_settings(path, device, target, apply=True, lister=lambda game: []))
    c.ok(code == 0 and 'nothing to change' in text, 'second import: nothing to change')


def test_settings_proton(tmp: Path, c: Checks) -> None:
    """Proton: export from user.reg, the .reg file and the command; --apply refused; user.reg untouched"""
    device = make_library(tmp / 'lib', broken=True)
    good = make_library(tmp / 'good')
    profile = P.export_profile(P.WineRegistry(good.pfx), source='proton')
    c.ok(profile['keys'][P.GAME_KEY]['Gamepad']['value'] == PAD_GUID, 'Proton export: Gamepad without padding')
    path = tmp / 'from_machine.json'
    P.write_json(path, profile)
    before = md5((device.pfx / 'user.reg').read_bytes())
    code, text = quiet(lambda: P.import_settings(path, device, P.WineRegistry(device.pfx), apply=True,
                                                 lister=lambda game: []))
    c.ok(code == 2 and not list(tmp.glob('*.reg')), 'Proton --apply refused, nothing written')
    code, text = quiet(lambda: P.import_settings(path, device, P.WineRegistry(device.pfx), lister=lambda game: []))
    reg_file = tmp / 'from_machine.import.reg'
    raw = reg_file.read_bytes() if reg_file.is_file() else b''
    body = raw[2:].decode('utf-16-le') if raw[:2] == b'\xff\xfe' else ''
    c.ok(code == 0 and body.startswith('Windows Registry Editor Version 5.00\r\n'), '.reg file UTF-16 with BOM')
    c.ok('[HKEY_CURRENT_USER\\Software\\Crystal Dynamics\\Tomb Raider: Underworld]' in body
         and '"Language"=dword:00000002' in body and '"Gamepad"="%s"' % PAD_GUID in body
         and '"FullscreenModeID"=dword:3c438780' in body, '.reg file lines: %r' % body[:300])
    c.ok('runinprefix reg import' in text and 'Proton 11.0' in text and 'STEAM_COMPAT_DATA_PATH' in text,
         'runinprefix command printed: %s' % text[-300:])
    c.ok(any(p.name.endswith('.json') and '.backup_' in p.name for p in tmp.iterdir())
         and any(p.suffix == '.reg' and '.backup_' in p.name for p in tmp.iterdir()), 'backup JSON + .reg written')
    c.ok(md5((device.pfx / 'user.reg').read_bytes()) == before, 'the prefix user.reg is never edited')
    linux = '/' + '/'.join(('home', 'user', 'x y.reg'))
    c.ok(P.wine_path(linux) == P.WINE_UNIX_DRIVE + ':\\home\\user\\x y.reg', 'Wine path of a Linux path')


def write_cpuinfo(path: Path, cores: int, threads_per_core: int) -> Path:
    """a /proc/cpuinfo with one physical package"""
    lines: list[str] = []
    for number in range(cores * threads_per_core):
        lines += ['processor\t: %d' % number, 'model name\t: Synthetic CPU', 'physical id\t: 0',
                  'core id\t\t: %d' % (number % cores), '']
    return write(path, '\n'.join(lines))


def test_hardware_plan(tmp: Path, c: Checks) -> None:
    """cores and RAM from /proc files, the estimate against SPD2 and the Steam Machine run, the advice"""
    cpuinfo = write_cpuinfo(tmp / 'cpuinfo', 6, 2)
    meminfo = write(tmp / 'meminfo', 'MemTotal:       16000000 kB\nMemFree: 1 kB\nMemAvailable:   12000000 kB\n')
    hw = P.hardware(name='machine', os_name='posix', cpuinfo=cpuinfo, meminfo=meminfo)
    c.ok(hw['physical_cores'] == 6 and hw['cpu'] == 'Synthetic CPU', '6 cores / 12 threads -> 6: %s' % hw)
    hw['encoder'] = 'numpy'          # this checkout may hold the native library; the advice below compares numpy builds
    c.ok((hw['ram_total_mb'], hw['ram_avail_mb']) == (15625, 11718), 'RAM')
    pc = dict(name='pc', system='Windows', physical_cores=18, logical_cpus=36, ram_avail_mb=33000,
              core_speed=1.0)
    ks, fx = P.estimate(pc, 'ks'), P.estimate(pc, 'fx')
    c.ok((ks['minutes'], fx['minutes'], ks['workers']) == (35, 17, 18), 'PC: KS ~35, FX ~17 min (SPD2 table)')
    c.ok(P.estimate(dict(pc, physical_cores=8), 'ks')['seconds'] == 3119, 'KS 8 workers: 3 119 s (measured 3 024)')
    machine_fx = P.estimate(hw, 'fx')['seconds']
    c.ok(abs(machine_fx - 1558) / 1558 < 0.1, 'Steam Machine FX %d s against measured 1 558 s' % machine_fx)
    c.ok(P.workers(dict(physical_cores=8, ram_avail_mb=6 * 1024))[0] == 8 and P.workers(dict(
        physical_cores=8, ram_avail_mb=1024))[0] == 3, 'the RAM limits the workers only where idle ones do not fit')
    import install_dlc
    c.ok((P.WORKER_MB, P.RESERVE_MB) == (install_dlc.WORKER_MB, install_dlc.RESERVE_MB), 'the same limits as install_dlc.py')
    c.ok(P.speedup('fx', 32) == 8.88, 'beyond 18 cores: the 18-core value')
    advice = [a['code'] for a in P.plan(hw, pc)['advice']]
    c.ok(advice == ['build_other'], 'machine + PC: build on the PC: %s' % advice)
    advice = [a['code'] for a in P.plan(pc)['advice']]
    c.ok(advice == ['build_here'], 'PC alone: %s' % advice)
    c.ok([a['code'] for a in P.plan(hw)['advice']] == ['build_here'], 'Linux alone')
    lines = P.render_plan(P.plan(hw, pc))
    c.ok(any('Build on pc' in line for line in lines), 'plan text names the faster device')
    machine = dict(hw, core_speed_ks=1.78)
    machine_ks = P.estimate(machine, 'ks')
    c.ok(abs(machine_ks['seconds'] - 2302) / 2302 < 0.1 and machine_ks['measured'],
         'Steam Machine KS with measured core speed 1.78: %d s against measured 2 302 s' % machine_ks['seconds'])
    c.ok(P.estimate(machine, 'fx')['seconds'] == machine_fx, 'a KS core speed leaves the FX estimate alone')
    c.ok(any(' measured' in line for line in P.render_plan(P.plan(machine))), 'plan text marks a measured speed')


def test_core_speed(tmp: Path, c: Checks) -> None:
    """--measure: the installer's encoder timed against the i9-9980XE on the same backend (native / numpy), honest when
    the encoder is missing; the build estimate from the bench against the NAT2 whole builds"""
    result = P.measure_alone(tmp / 'no_tools')
    c.ok('missing' in result.get('error', ''), 'no tools folder: not measured (%s)' % result)
    old = write(tmp / 'old_tools' / 'mul_audio_nch.py', 'def swap(xd, pd):\n    return pd\n')
    result = P.measure_alone(old.parent)
    c.ok('older checkout' in result.get('error', ''), 'old encoder without encode_planes: not measured (%s)' % result)
    numpy_tool = write(tmp / 'numpy_tools' / 'mul_audio_nch.py',
                       'def _signals(n=64, seed=7):\n    return [0] * n\n\n\n'
                       'def encode_planes(pcm, encoder=None, jobs=1):\n    return [pcm]\n\n\n'
                       'class TF:\n    lib = None\n')
    native_tool = write(tmp / 'native_tools' / 'mul_audio_nch.py', numpy_tool.read_text().replace(
        'lib = None', 'class lib:\n        _name = "abc"'))
    ref = P.BENCH_REF
    ticks = iter([0.0, ref['numpy']['alone'] / 2, 10.0, 10.0 + ref['numpy']['alone']])
    result = P.measure_alone(numpy_tool.parent, runs=2, timer=lambda: next(ticks))
    c.ok(result.get('backend') == 'numpy' and P.bench_ratios(result).get('single') == 2.0,
         'numpy: best of two runs at half the numpy reference = 2.0 x (%s)' % result)
    ticks = iter([0.0, ref['native']['alone']])
    result = P.measure_alone(native_tool.parent, runs=1, timer=lambda: next(ticks))
    c.ok(result.get('backend') == 'native' and 'abc' in result.get('detail', '') and
         P.bench_ratios(result).get('single') == 1.0, 'native: compared with the NATIVE reference (%s)' % result)
    c.ok(P.bench_ratios(dict(backend='native', alone_s=0.4, load_s=0.5, count=18)) == {},
         'a measurement with an older native library is not compared with this one')
    load = P.measure_load(6, numpy_tool.parent, run=lambda tools, count: [0.5] * count)
    c.ok(load == dict(load_s=0.5, count=6), 'load: the average of the pool times (%s)' % load)
    c.ok('older checkout' in P.measure_load(6, old.parent, run=lambda t, n: [1.0] * n).get('error', ''),
         'load: old encoder not measured')
    bench = quiet(lambda: P.measure_bench(6, native_tool.parent, alone=lambda tools: measured('native', 0.02),
                                          load=lambda n, tools: dict(load_s=0.03, count=n)))[0]
    c.ok(bench['encoder'] == 'native' and bench['bench']['throughput'] == round((6 / 0.03) / (18 / ref['native']['load']), 3),
         'measure_bench: native backend, throughput against the i9 with 18 at once (%s)' % bench)
    failed = quiet(lambda: P.measure_bench(6, None, alone=lambda tools: dict(error='not measured: x')))[0]
    c.ok(failed == dict(bench=dict(error='not measured: x')), 'measure_bench: an error stays an error (%s)' % failed)
    for backend, phases in P.BUILD_PHASES.items():         # the i9 itself = the whole builds
        i9 = dict(physical_cores=18, ram_avail_mb=33000, bench=measured(backend, ref[backend]['alone'], ref[backend]['load'], 18))
        est, total = P.build_estimate(i9), round(phases['parallel'] + phases['serial'])
        c.ok(est['seconds'] == total and est['measured'] and backend in est['basis'], 'i9 %s = whole build %d s: %s' % (
            backend, total, est['basis']))
    half = dict(physical_cores=9, ram_avail_mb=33000)
    machine = dict(half, bench=measured('native', ref['native']['alone'], ref['native']['load'], 9))
    parallel, serial = P.BUILD_PHASES['native']['parallel'], P.BUILD_PHASES['native']['serial']
    c.ok(P.build_estimate(machine)['seconds'] == round(2 * parallel + serial), 'half the encodes at once: the files take twice as long')
    other = P.build_estimate(machine, 'numpy')
    c.ok(not other['measured'] and 'assumed' in other['source'], 'another backend than measured: assumed, said so')
    c.ok(P.build_estimate(half)['seconds'] == round(2 * P.BUILD_PHASES['numpy']['parallel'] + P.BUILD_PHASES['numpy']['serial']),
         'not measured, no library: numpy, 9 workers = half the i9 throughput')
    test_backend(tmp, c)


def measured(backend: str, alone_s: float, load_s: float | None = None, count: int | None = None) -> dict:
    """a bench as --measure writes it"""
    out = dict(backend=backend, detail='d', encoder=P.BENCH_ENCODER, alone_s=alone_s)
    return dict(out, load_s=load_s, count=count) if load_s else out


def relative(single: float, throughput: float, count: int) -> dict:
    """a native bench so many times as fast as the i9-9980XE: one process alone, all workers at once"""
    ref = P.BENCH_REF['native']
    return measured('native', ref['alone'] / single, count * ref['load'] / (ref['count'] * throughput), count)


@contextlib.contextmanager
def environment(**values: str | None):
    """os.environ with these values (None = unset), restored afterwards"""
    old = {k: os.environ.get(k) for k in values}
    try:
        set_environment(values)
        yield
    finally:
        set_environment(old)


def set_environment(values: dict) -> None:
    for key, value in values.items():
        if value is None:
            os.environ.pop(key, None)
            continue
        os.environ[key] = value


def test_backend(tmp: Path, c: Checks) -> None:
    """what a build converts with, by the installer's search rule (tru_find.native_state; every case: tru_setup_selftest
    test_native_rule): no library or a file that is none = numpy, the library of this checkout when it is there"""
    tools = tmp / 'backend' / 'tools'
    tools.mkdir(parents=True)
    with environment(TRU_NO_NATIVE=None):
        c.ok(P.expected_backend(tools) == 'numpy', 'no library -> numpy')
        write(tools / 'native' / P.tru_find.NATIVE_NAME, b'not a library')
        c.ok(P.expected_backend(tools) == 'numpy', 'a file that is no library -> numpy')
        there = any(Path(p).is_file() for p in P.tru_find.native_places())
        c.ok(P.expected_backend() == ('native' if there else 'numpy'), 'this checkout: %s' % P.expected_backend())
    with environment(TRU_NO_NATIVE='1'):
        c.ok(P.expected_backend() == 'numpy', 'TRU_NO_NATIVE=1 -> numpy')


def test_device_kind(tmp: Path, c: Checks) -> None:
    """Steam Deck OLED / LCD and Steam Machine by the CPU name read on the device, SteamOS kept apart, DMI recorded"""
    cases = (('AMD Custom APU 0932', True, 'posix', 'steam_deck_oled'), ('AMD Custom APU 0405', True, 'posix',
                                                                          'steam_deck_lcd'),
             ('AMD Custom CPU 1772', True, 'posix', 'steam_machine'), ('AMD Ryzen 7 7840U', True, 'posix',
                                                                       'steamos_unknown'),
             ('Intel(R) Core(TM) i9-9980XE', False, 'nt', 'windows'), ('AMD Ryzen 5', False, 'posix', 'linux'))
    for cpu, steamos, os_name, kind in cases:
        c.ok(P.device_kind(cpu, steamos, os_name) == kind, '%s -> %s' % (cpu, kind))
    release = write(tmp / 'os-release', 'NAME="SteamOS"\nID=steamos\nVARIANT_ID=steamdeck\n')
    meminfo = write(tmp / 'meminfo', 'MemTotal: 16000000 kB\nMemAvailable: 12000000 kB\n')
    dmi = tmp / 'dmi'
    write(dmi / 'sys_vendor', 'Valve\n')
    write(dmi / 'board_name', 'Synthetic board\n')
    for cpu, deck, machine in (('AMD Custom CPU 1772', False, True), ('AMD Custom APU 0932', True, False)):
        cpuinfo = write(tmp / 'cpuinfo', 'processor\t: 0\nmodel name\t: %s\nphysical id\t: 0\ncore id\t: 0\n' % cpu)
        hw = P.hardware(name='steamdeck', os_name='posix', cpuinfo=cpuinfo, meminfo=meminfo, os_release=str(release),
                        dmi_folder=dmi)
        c.ok(hw['steamos'] and hw['steam_deck'] is deck and hw['steam_machine'] is machine,
             '%s on SteamOS, host name steamdeck: deck %s, machine %s (%s)' % (cpu, deck, machine, hw['device']))
    c.ok(hw['dmi'] == dict(sys_vendor='Valve', board_name='Synthetic board'), 'DMI fields recorded: %s' % hw['dmi'])
    c.ok(P.dmi_info('nt', dmi) == {}, 'no DMI on Windows')


def test_place(tmp: Path, c: Checks) -> None:
    """where to build: PC + copy, the device itself, mixed; the reasons when an option is not available"""
    # speeds against the i9-9980XE as the QuickChecks of 20.12.2026 found them (with the library of that day)
    pc = dict(name='pc', physical_cores=18, ram_avail_mb=33000, bench=relative(1.0, 1.0, 18))
    machine = dict(name='machine', device_kind='steam_machine', device='Steam Machine', physical_cores=6,
                   ram_avail_mb=12000, bench=relative(1.82, 0.595, 6))
    deck = dict(machine, name='deck', device_kind='steam_deck_oled', physical_cores=4, bench=relative(0.74, 0.271, 4))
    build = P.build_estimate(pc)['seconds']
    result = P.place(machine, pc, 11.0, 'pc')
    by = {o['code']: o for o in result['options']}
    c.ok(by['pc_copy']['seconds'] == build + round(P.BUILD_MB / 11.0) and '(native)' in by['pc_copy']['parts'][0]['what'],
         'PC + copy = %d s + %d MB / 11 MB/s' % (build, P.BUILD_MB))
    honest = {o['code']: o for o in P.place(machine, pc, 11.0, 'pc', credits=True, rest_s=P.PC_COPY_REST_S)['options']}
    c.ok(honest['pc_copy']['seconds'] == build + P.CREDITS_S + round(P.EXPORT_CREDITS_MB / 11.0) + P.PC_COPY_REST_S and
         len(honest['pc_copy']['parts']) == 4 and honest['device']['seconds'] == by['device']['seconds'] + round(P.CREDITS_S / 1.82),
         'PC + copy with the end credits: + %d s credits, %d MB export, + %d s on the device ; the '
         'device its own share (%s)' % (P.CREDITS_S, P.EXPORT_CREDITS_MB, P.PC_COPY_REST_S,
                                           [p['what'] for p in honest['pc_copy']['parts']]))
    plain = {speed: P.place(machine, pc, speed, 'pc')['proposal'] for speed in (3.0, 11.0, 100.0)}
    c.ok(plain == {speed: P.place(machine, pc, speed, 'pc', credits=True, rest_s=P.PC_COPY_REST_S)['proposal']
                   for speed in plain}, 'the credits tick and the rest never change the proposal (%s)' % plain)
    c.ok(len(by['device']['parts']) == 2 and 'Xbox files' in by['device']['parts'][0]['what'],
         'Xbox files only on the PC: the device option copies them first')
    fewest = min((o for o in result['options'] if o['available']), key=lambda o: o['seconds'])['code']
    c.ok(result['proposal'] == fewest, 'Machine, data on the PC: the shorter way, %s (%s)' % (fewest, [
        (o['code'], o['minutes']) for o in result['options']]))
    result = P.place(machine, pc, 11.0, 'both')
    c.ok(result['proposal'] == 'device', 'Machine with the data already there: it builds itself (%s)' % [
        (o['code'], o['minutes']) for o in result['options']])
    result = P.place(deck, pc, 40.0, 'both')
    c.ok(result['proposal'] == 'pc_copy', 'Deck with the data there and a fast link: PC + copy (%s)' % [
        (o['code'], o['minutes']) for o in result['options']])
    result = P.place(machine, pc, None, 'pc')
    by = {o['code']: o for o in result['options']}
    c.ok(not by['pc_copy']['available'] and by['pc_copy']['why'] == 'copy_not_measured' and
         by['device']['why'] == 'xbox_not_on_device' and result['proposal'] is None,
         'no copy speed: no copy option, the device lacks the Xbox files -> no proposal')
    c.ok(P.place(machine, None, None, 'device')['proposal'] == 'device', 'no PC: the device')
    c.ok(P.place(machine, pc, 11.0, 'device')['options'][1]['why'] == 'xbox_not_on_pc', 'Xbox files only on the device')
    mix = [o for o in P.place(machine, pc, 11.0, 'both')['options'] if o['code'] == 'mix'][0]
    c.ok(not mix['available'] and mix['why'] in ('not_built', 'not_faster') and mix['parts'],
         'mix is computed, never selectable (%s %s min)' % (mix['why'], mix['minutes']))
    slow_link = P.place(machine, pc, 0.3, 'both')
    c.ok([o for o in slow_link['options'] if o['code'] == 'mix'][0]['why'] == 'not_faster',
         'slow copy (0.3 MB/s): mix not faster')
    warn = P.place(machine, pc, 11.0, 'pc', device_free_mb=3000)['warnings']
    c.ok(warn and warn[0]['code'] == 'device_space', 'too little space on the device: warning (%s)' % warn)
    lines = P.render_place(P.place(deck, pc, 11.0, 'pc'))
    c.ok(any(line.startswith('->') and 'This PC builds' in line for line in lines) and
         any('estimate' in line for line in lines), 'text marks the proposal and the estimates')
    try:
        P.place(machine, pc, 11.0, 'usb')
        c.ok(False, 'unknown inputs place refused')
    except ValueError:
        c.ok(True, 'unknown inputs place refused')
    P.write_json(tmp / 'machine.json', machine)
    P.write_json(tmp / 'deck.json', deck)
    P.write_json(tmp / 'pc.json', pc)
    code, text = quiet(lambda: P.main(['place', '--device', str(tmp / 'deck.json'), '--hw', str(tmp / 'pc.json'),
                                       '--copy-mb-s', '11', '--json']))
    c.ok(code == 0 and json.loads(text).get('proposal') == 'pc_copy', 'place --json from the command line')
    P.write_json(tmp / 'qc.json', dict(host='deck@machine', hardware=machine, copy_mb_s=11.0, free_mb=2000))
    code, text = quiet(lambda: P.main(['place', '--quickcheck', str(tmp / 'qc.json'), '--hw', str(tmp / 'pc.json'),
                                       '--inputs', 'both', '--json']))
    found = json.loads(text) if code == 0 else {}
    c.ok(found.get('proposal') == 'device' and found.get('copy_mb_s') == 11.0 and found['warnings'][0]['code'] ==
         'device_space', 'place --quickcheck: copy speed and free space from the QuickCheck (%s)' % text[:150])


def make_build(game: Path) -> None:
    """a finished build: mods/, tru.exe, credits, record with an extra, ModLoader, archives (not exported)"""
    write(game / 'mods' / 'a.drm', b'new a')
    write(game / 'mods' / 'sub' / 'b.drm', b'new b')
    write(game / 'tru.exe', b'exe 52')
    write(game / 'Movies' / 'credits_DLC1.bik', b'c1')
    write(game / 'Movies' / 'credits_DLC2.bik', b'c2')
    write(game / 'TruX.asi', b'extra')
    write(game / 'binkw32.dll', PROXY_BYTES)
    write(game / 'ModLoader.asi', b'asi')
    write(game / 'bigfile.000', b'archive')
    record = dict(build='B999_test', files={'a.drm': md5(b'new a')}, extra={'tru.exe': md5(b'exe 52')},
                  extras={'x': dict(files={'TruX.asi': md5(b'extra')})})
    write(game / P.RECORD, json.dumps(record))


def snapshot(folder: Path) -> dict[str, tuple[int, int]]:
    """size and time of every file under folder"""
    return {p.relative_to(folder).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in folder.rglob('*') if p.is_file()}


def test_build(tmp: Path, c: Checks) -> None:
    """export with manifest, tamper check, import plan, apply with renamed backups, game running"""
    source = tmp / 'source'
    make_build(source)
    before = snapshot(source)
    out = tmp / 'export'
    code, lines = P.build_export(source, out, md5(PROXY_BYTES))
    manifest = P.load_json(out / P.BUILD_MANIFEST)
    roles = sorted({r['role'] for r in manifest['files']})
    rels = sorted(r['rel'] for r in manifest['files'])
    c.ok(code == 0 and len(rels) == 9 and roles == ['credits', 'exe', 'modloader', 'mods', 'record'],
         'export: 9 files in 5 roles: %s %s' % (rels, lines))
    c.ok('bigfile.000' not in rels and snapshot(source) == before, 'archives not exported, source unchanged')
    c.ok(P.build_export(source, out, md5(PROXY_BYTES))[0] == 2, 'export refuses a folder that is not empty')
    target = tmp / 'target'
    write(target / 'mods' / 'a.drm', b'old a')
    write(target / 'mods' / 'old.drm', b'stays')
    write(target / 'tru.exe', b'exe 52')
    (target / 'movies').mkdir()
    code, lines = P.build_import(out, target, lister=lambda game: [])
    plan_states = {Path(r['rel']).name: r['state'] for r in P.import_plan(out, target)}
    c.ok(code == 0 and plan_states['a.drm'] == 'replace' and plan_states['tru.exe'] == 'same'
         and plan_states['b.drm'] == 'new', 'import plan: %s' % plan_states)
    c.ok(any('1 further files' in line for line in lines) and (target / 'mods' / 'a.drm').read_bytes() == b'old a',
         'dry run copies nothing and counts the extra mods file: %s' % lines[-3:])
    code, lines = P.build_import(out, target, apply=True, lister=lambda game: [FakeProc(9)])
    c.ok(code == 3 and (target / 'mods' / 'a.drm').read_bytes() == b'old a', 'game running -> nothing copied')
    code, lines = P.build_import(out, target, apply=True, lister=lambda game: [])
    backups = [p.name for p in (target / 'mods').iterdir() if '.before_trudlcport_build_' in p.name]
    c.ok(code == 0 and (target / 'mods' / 'a.drm').read_bytes() == b'new a' and len(backups) == 1,
         'apply: replaced, old file kept: %s %s' % (backups, lines[-2:]))
    c.ok((target / 'mods' / 'old.drm').read_bytes() == b'stays', 'files not in the export stay')
    movies = [p.name for p in target.iterdir() if p.name.casefold() == 'movies']
    c.ok(movies == ['movies'] and (target / 'movies' / 'credits_DLC1.bik').is_file(), 'credits into the existing '
         'movies folder (any case): %s' % movies)
    c.ok(list(target.glob('trudlcport_build_import_*.json')), 'import record written')
    c.ok(all(r['state'] == 'same' for r in P.import_plan(out, target)), 'after apply every file is the same')
    write(out / 'mods' / 'a.drm', b'tampered')
    code, lines = P.build_import(out, target, apply=True, lister=lambda game: [])
    c.ok(code == 1 and any('changed: mods/a.drm' in line for line in lines), 'tampered export refused')
    moved = tmp / 'moved'
    write(moved / 'mods' / 'a.drm', b'old a')
    out2 = tmp / 'export2'
    P.build_export(source, out2, md5(PROXY_BYTES))
    wanted = {r['rel']: r['md5'] for r in P.load_json(out2 / P.BUILD_MANIFEST)['files']}
    code, lines = P.build_import(out2, moved, apply=True, lister=lambda game: [], move=True)
    left = [p.name for p in out2.rglob('*') if p.is_file()]
    c.ok(code == 0 and left == [P.BUILD_MANIFEST] and any(line.startswith('moved; 1 replaced') for line in lines) and
         all(P.tru_setup.md5_file(P.ci_path(moved, rel)) == value for rel, value in wanted.items()),
         'import with move: every file in place with its md5, the export used up (%s, %s)' % (left, lines[-2:]))
    plain, bare, had = tmp / 'plain', tmp / 'export_bare', tmp / 'had'
    make_build(plain)
    shutil.rmtree(plain / 'Movies')
    P.build_export(plain, bare, md5(PROXY_BYTES))
    make_build(had)
    write(had / P.RECORD, json.dumps(dict(build='B998', files={}, credits=['movies/credits_DLC1.bik', 'movies/credits_DLC9.bik'])))
    code, lines = P.build_import(bare, had, apply=True, lister=lambda game: [])
    kept = json.loads((had / P.RECORD).read_text(encoding='utf-8'))
    c.ok(code == 0 and kept['build'] == 'B999_test' and kept['credits'] == ['Movies/credits_DLC1.bik'] and
         (had / 'Movies' / 'credits_DLC1.bik').read_bytes() == b'c1',
         'a build without end credits: the ones there stay, also in the record (%s)' % kept.get('credits'))
    out3, there = tmp / 'export3', tmp / 'partial'
    P.build_export(source, out3, md5(PROXY_BYTES))
    write(there / 'mods' / 'a.drm', (out3 / 'mods' / 'a.drm').read_bytes())
    write(out3 / 'mods' / 'a.drm', b'stale, of an earlier run')
    strict = P.build_import(out3, there, apply=True, lister=lambda game: [])
    code, lines = P.build_import(out3, there, apply=True, lister=lambda game: [], partial=True)
    c.ok(strict[0] == 1 and code == 0 and all(r['state'] == 'same' for r in P.import_plan(out3, there)),
         'partial import: a file the game has already may miss or be old in the export (%s)' % lines[-2:])
    (out3 / 'mods' / 'a.drm').unlink()
    write(there / 'mods' / 'a.drm', b'changed meanwhile')
    code, lines = P.build_import(out3, there, apply=True, lister=lambda game: [], partial=True)
    c.ok(code == 1 and any('missing: mods/a.drm' in line for line in lines) and (there / 'mods' / 'a.drm').read_bytes() ==
         b'changed meanwhile', 'partial import: a file missing in both is refused, nothing changed')
    real_rename, P.os.rename = P.os.rename, lambda one, other: (_ for _ in ()).throw(OSError(18, 'another drive'))
    try:
        write(tmp / 'far' / 'x', b'x')
        P._take(tmp / 'far' / 'x', tmp / 'far' / 'y')
    finally:
        P.os.rename = real_rename
    c.ok((tmp / 'far' / 'y').read_bytes() == b'x', 'import with move: another drive -> copied')


def sample_check_report() -> dict:
    """a report that uses every detail and action text"""
    details = ['directx_ok', 'directx_missing', 'directx_not_steam', 'key_ok', 'key_missing', 'graphics_ok',
               'graphics_missing', 'gamepad_ok', 'gamepad_empty', 'language_ok', 'language_missing', 'prefix_ok',
               'prefix_none', 'prefix_broken', 'prefix_no_template', 'save_ok', 'save_missing', 'save_unknown',
               'modloader_ok', 'modloader_no_bink', 'modloader_rad', 'modloader_no_asi', 'modloader_unknown',
               'credits_ok', 'credits_missing', 'no_game']
    codes = ['directx', 'game_key', 'graphics', 'gamepad', 'language', 'prefix', 'save_folder', 'modloader', 'credits']
    states_cycle = ['ok', 'missing', 'unknown']
    items = [dict(code=codes[n % len(codes)], state=states_cycle[n % 3], detail=d, args=['a', 'b', 'c', 'd', 'e'])
             for n, d in enumerate(details)]
    actions = [dict(code=a, args=['x', 'y']) for a in ('prefix', 'start', 'modloader', 'credits')]
    return dict(device=dict(kind='proton', game='g', compatdata='c'), items=items, actions=actions, ready=False)


def test_texts(tmp: Path, c: Checks) -> None:
    """Platform texts in English, German and Italian with the same placeholders; the report renders without gaps"""
    english = tru_setup.Texts('en')
    keys = [k for k in english.table.get('texts', {}) if k.startswith('Platform.')]
    c.ok(len(keys) >= 49, 'English Platform texts: %d' % len(keys))
    for code in ('de', 'it'):
        texts = tru_setup.Texts(code).table.get('texts', {})
        missing = [k for k in keys if k not in texts]
        wrong = [k for k in keys if k in texts and _placeholders(english.table['texts'][k]) != _placeholders(texts[k])]
        c.ok(not missing and not wrong, '%s: missing %s, placeholders differ %s' % (code, missing[:5], wrong[:5]))
        dashes = [k for k in keys if k in texts and (chr(0x2013) in texts[k] or chr(0x2014) in texts[k])]
        c.ok(not dashes, '%s: no long dashes: %s' % (code, dashes[:5]))
    report = sample_check_report()
    for code in tru_setup.LANGUAGES:
        tr = tru_setup.Texts(code)
        lines = P.render_check(report, tr)
        windows = P.render_check(dict(report, device=dict(kind='windows', game=None), ready=True), tr)
        c.ok(len(lines) > 30 and len(windows) > 30 and not tr.missing, '%s render: missing %s' % (
            code, sorted(tr.missing)[:6]))


def _placeholders(text: str) -> list[str]:
    """the {0}, {1} ... of a text, sorted"""
    import re
    return sorted(re.findall(r'\{\d+\}', text))


def test_entry(tmp: Path, c: Checks) -> None:
    """tru_setup.py platform ... reaches tru_platform.main"""
    pc = dict(schema=P.HARDWARE_SCHEMA, name='pc', system='Windows', physical_cores=18, ram_avail_mb=33000)
    machine = dict(schema=P.HARDWARE_SCHEMA, name='machine', system='Linux', physical_cores=6,
                   ram_avail_mb=12000)
    P.write_json(tmp / 'pc.json', pc)
    P.write_json(tmp / 'machine.json', machine)
    code, text = quiet(lambda: tru_setup.main(['platform', 'plan', '--hw', str(tmp / 'machine.json'), '--other',
                                               str(tmp / 'pc.json'), '--json']))
    result = json.loads(text) if text.strip().startswith('{') else {}
    c.ok(code == 0 and [a['code'] for a in result.get('advice', [])] == ['build_other'],
         'tru_setup.py platform plan --json: %s' % text[:200])
    code, text = quiet(lambda: P.main(['plan', '--hw', str(tmp / 'none.json')]))
    c.ok(code == 2 and 'error' in text, 'a missing hardware file is an error, not a crash')


@P.tru_find.locked_test
def run() -> int:
    """all tests; exit code 1 on a failure"""
    c = Checks()
    tests: list[Callable[[Path, Checks], None]] = [test_wine_reader, test_good_prefix, test_broken_prefix,
                                                   test_prefix_variants, test_windows, test_modloader_credits,
                                                   test_settings_windows, test_settings_proton, test_hardware_plan,
                                                   test_core_speed, test_device_kind, test_place, test_build,
                                                   test_texts, test_entry]
    with tempfile.TemporaryDirectory() as tmp_name:
        for test in tests:
            folder = Path(tmp_name) / test.__name__
            folder.mkdir()
            before = c.count
            test(folder, c)
            print('  %-24s %d checks' % (test.__name__, c.count - before))
    print('tru_platform selftest: %d checks, %d failed -> %s' % (c.count, len(c.fails), 'FAIL' if c.fails else 'pass'))
    return 1 if c.fails else 0


if __name__ == '__main__':
    sys.exit(run())
