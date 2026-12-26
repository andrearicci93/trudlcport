#!/usr/bin/env python3
"""Platform step of the installer: has the game run once on this device (Windows or Proton), the player's settings as
a profile, the hardware and a build plan, and a finished build carried between the player's own devices.
Standard library only, Windows and Linux. Read only unless --apply is given; nothing is ever deleted (a file that is
replaced is renamed first).

  check            step 0 "game started once?" for this device: Steam marker directx = 1, the game's registry key with
                   Graphics, Gamepad chosen, language values, the save folder, ModLoader (binkw32.dll proxy md5 +
                   ModLoader.asi), the end credits (Movies/credits_DLC1/2.bik, any case) and under Proton the prefix
                   (system.reg against default_pfx of its Proton version, PlugPlay / winebus services, *.reg.new
                   leftovers). Windows reads the registry (winreg), Proton reads pfx/user.reg and pfx/system.reg as text.
  settings export  Graphics, language and Gamepad as a profile JSON (Windows registry or the prefix user.reg).
  settings import  shows what would change; --apply writes it (Windows only, after a backup export, game closed).
                   Proton: writes a .reg file and prints the `proton runinprefix reg import` command to run by hand.
  hardware         physical cores, RAM, platform, the device kind (Steam Deck OLED / LCD, Steam Machine by the CPU name)
                   as JSON (input of plan / place on another device); --measure adds the encoder speed (native or
                   numpy, against the i9-9980XE on the same backend).
  plan             estimated build time, one device or two (--other), and where to build.
  place            where to build for a device: the device itself, this PC + copy, or mixed - minutes with their
                   source, a proposal; the player chooses. Copy options only with a measured copy speed.
  build export     mods/, tru.exe, Movies/credits_DLC*.bik, the install record and the files it lists, ModLoader when
                   present, into a new folder with an md5 manifest. The game folder is only read.
  build import     checks the md5 of the export, shows the plan; --apply copies (every replaced file renamed first,
                   game closed) and checks the md5 again.

  python -I scripts/tru_platform.py check [--game G] [--prefix P] [--json] [--lang en|de|it|fr|es]
  python -I scripts/tru_platform.py settings export --out PROFILE.json [--game G] [--prefix P]
  python -I scripts/tru_platform.py settings import PROFILE.json [--parts graphics,language,gamepad,adapter] [--game G]
                                    [--prefix P] [--reg-out FILE.reg] [--apply]
  python -I scripts/tru_platform.py hardware [--out HW.json] [--core-speed F | --measure [--tools T]] [--name N]
  python -I scripts/tru_platform.py plan [--hw HW.json] [--other HW2.json] [--measure [--tools T]] [--json]
  python -I scripts/tru_platform.py place --device DEV.json [--hw PC.json | --measure] [--copy-mb-s F]
                                    [--inputs pc|device|both] [--device-free-mb N] [--json]
  python -I scripts/tru_platform.py build export --game G --out O
  python -I scripts/tru_platform.py build import O --game G [--apply]
  python -I scripts/tru_platform.py --selftest
The same commands run through tru_setup.py: python -I scripts/tru_setup.py platform check ...
--prefix (compatdata/8140 or its pfx) switches to the Proton view; on Linux it is found from the game folder
(<library>/steamapps/common/<game> -> <library>/steamapps/compatdata/8140).
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import platform
import shutil
import struct
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Iterable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tru_find  # noqa: E402  (scripts/ of this checkout)
import tru_setup  # noqa: E402

APP_ID = '8140'
CHECK_SCHEMA = 'tru_platform_check/1'
PROFILE_SCHEMA = 'tru_platform_settings/1'
HARDWARE_SCHEMA = 'tru_platform_hw/1'
BUILD_SCHEMA = 'tru_platform_build/1'
BUILD_MANIFEST = 'tru_build_manifest.json'
RECORD = tru_setup.RECORD

# registry (HKCU = the game, HKLM = Steam's install-script marker); measured on the PC and in the prefix, 20.12.2026
GAME_KEY = 'Software\\Crystal Dynamics\\Tomb Raider: Underworld'
GRAPHICS_KEY = GAME_KEY + '\\Graphics'
STEAM_APP_KEY = 'Software\\Wow6432Node\\Valve\\Steam\\Apps\\' + APP_ID
STEAM_APP_KEY_32 = 'Software\\Valve\\Steam\\Apps\\' + APP_ID
LANGUAGE_VALUES = ('Language', 'SubtitleLanguage', 'ExtendedDialog')
GAMEPAD_VALUE = 'Gamepad'
PARTS = ('graphics', 'language', 'gamepad')
# Graphics values that name this PC's graphics adapter (seen on the PC 20.12.2026): only carried with --parts adapter
ADAPTER_VALUES = ('AdapterID', 'AdapterIdentifier')
ALL_PARTS = PARTS + ('adapter',)
SERVICES_KEY = 'System\\ControlSet001\\Services\\'
PREFIX_SERVICES = ('PlugPlay', 'winebus')
# system.reg lines of the prefix against default_pfx: broken prefix 5 539 / 92 516 (0.06), new prefix 94 968 / 92 516
PREFIX_MIN_RATIO = 0.8
PROTON_USER = 'steamuser'
SAVE_PARTS = ('Eidos', 'Tomb Raider - Underworld')
SAVE_SUFFIX = '.trusave'
MOVIES = 'Movies'
CREDITS = ('credits_DLC1.bik', 'credits_DLC2.bik')
MODLOADER_ASI = 'ModLoader.asi'
BINK_DLL = 'binkw32.dll'
RAD_BINK_MD5 = '2f912c88c18c4aa65b2153339482f320'           # the original RAD DLL of the Steam copy
MODLOADER_PROXY_MD5 = '5afebc0847d876623197a59fe267cb26'    # ModLoader's binkw32.dll proxy (docs/data/pc_game_files.tsv)
WINE_UNIX_DRIVE = 'Z'                                       # every Wine prefix maps the Linux root to this drive

REG_TYPE_NAMES = {1: 'REG_SZ', 2: 'REG_EXPAND_SZ', 3: 'REG_BINARY', 4: 'REG_DWORD', 7: 'REG_MULTI_SZ', 11: 'REG_QWORD'}

# Build time (measured 19./20.12.2026 on an Intel i9-9980XE = core_speed 1.0):
#   process seconds of the whole install (574 files + 80 language files, 1 process, 1 thread): KS #140 ~21 300,
#   FX #158 ~8 900 (section 2 "neue Summen", scaled from isolated probes);
#   speed-up of N processes = the "split" bundle of the 5 slowest audio files (section 3) at N physical cores. The 32
#   process rows ran on hyperthreads (slower than 18), so beyond 18 cores the 18-core value is kept (not measured).
#   time = process seconds / speedup(workers) / core_speed; workers = physical cores as in install_dlc.py auto_jobs.
#   Checks: KS --jobs 8 -> 3 119 s, measured 3 024 s (KSR2 18.12.); Steam Machine 6 cores, FX -> 1 642 s, measured
#   1 558 s with 12 workers (20.12.2026, 25 min 58 s).
PROCESS_SECONDS = {'ks': 21300.0, 'fx': 8900.0}
SPEEDUP = {'ks': ((1, 1.0), (4, 3.64), (8, 6.83), (18, 10.11)),
           'fx': ((1, 1.0), (4, 3.85), (8, 6.99), (18, 8.88))}
METHOD_NAMES = {'ks': 'KS #140 (same bytes as the played build)', 'fx': 'FX #158 (faster, other bytes)'}
WORKER_MB, RESERVE_MB = 150, 512  # of install_dlc.py
FASTER_BY = 0.15            # the other device builds only when it saves more than this share of the time
# Encoder speed measured on the device (--measure): the installer's own .mul encoder (mul_audio_nch.encode_planes,
# 'game', BLAS 1 thread) on its synthetic 5-channel test signal of BENCH_SECONDS, one process alone (best of BENCH_RUNS)
# and one process per worker at the same time. Why both: core speed matters more than the core count (the Steam Machine,
# 6 cores, built KS in 2 302 s, the i9-9980XE, 18 cores, in 2 138 s), and a core alone is not enough (the Machine core
# is 2.28x the i9 core alone but slows by 1.52x with 6 processes, the i9 by 1.69x only at 18).
BENCH_SECONDS = 1.0
BENCH_RUNS = 2
BENCH_REF_SECONDS = 4.28    # old KS #140 encoder on the i9-9980XE (20.12.2026 05:46): only for the --measure duration
# The encoder runs in the native library (trufast) or in numpy, the same bytes but more than 10x apart in speed, so
# --measure says which one ran and compares it with the i9-9980XE on the SAME backend: seconds of one encode of the 1 s
# test signal alone, and per encode with 18 at once (the i9's cores). numpy measured 20.12.2026 (18 processes), trufast
# 22.12.2026 (18 threads of one process: the library runs without the GIL; other programs took a few cores meanwhile).
BENCH_ENCODER = 'trufast'   # in every measurement; one without it was made with an older native library
BENCH_REF = {'native': dict(alone=0.20, load=0.26, count=18), 'numpy': dict(alone=2.36, load=4.95, count=18)}
# A whole build of this tree on the i9-9980XE (574 files, five languages, no end credits), 22.12.2026, --jobs 8 with 4
# threads each: on average 16 of the 18 cores were busy, so more processes have little left to gain (18 not measured).
# Parallel = the file phase with the language files; serial = one process: preparation, exe, install, final check.
#   native: 91.4 / 97.0 s = files 84.0 / 88.7 + rest 7.4 / 8.3
#   numpy:  1 352.5 s     = files 1 345.1 + rest 7.4
# Another device: parallel part / throughput ratio (all workers at once, against the i9's 18) + rest / ratio of one
# process alone. Not measured: throughput = workers / 18 and one process = the i9's (assumed, said so in the result).
BUILD_PHASES = {'native': dict(parallel=86.4, serial=7.9, basis='measured whole (22.12.2026, mean of two)'),
                'numpy': dict(parallel=1345.1, serial=7.4, basis='measured whole (22.12.2026)')}
BUILD_REF_WORKERS = 18
BACKEND_NAMES = {'native': 'native (C library, same bytes)', 'numpy': 'numpy (no C library, same bytes)'}
BUILD_MB = 2453             # a build export without end credits (mods/ + exe + ModLoader + record): 572 files, 24.12.2026
CREDITS_MB = 306            # both end credits of bink_write.py
EXPORT_CREDITS_MB = BUILD_MB + CREDITS_MB
CREDITS_S = 49              # both end credits on the i9-9980XE (credits_convert.py, 24.12.2026); Steam Machine 35 s
# measured in the player's run 21.12.2026 ("this PC builds, then copies" to the Steam Machine, i9-9980XE, 942 s in all):
PC_COPY_REST_S = 105        # the rest of that run: device state, export, md5 before / after the copy, import + md5 and
                            # the check on the device (942 s - 564 s build-copy - 273 s copy round)
XBOX_INPUT_MB = 2255        # pack10.000 + pack11.000 + both credits WMV + the title update (DLC_REFERENCE sizes)
FREE_MARGIN = 1.2           # the device needs this x BUILD_MB free (the build lands there in every option)
# CPU names read on the devices themselves (20.12.2026, /proc/cpuinfo "model name"): Steam Deck OLED "AMD Custom APU
# 0932", Steam Machine "AMD Custom CPU 1772"; "AMD Custom APU 0405" = Steam Deck LCD. Every other CPU is no known
# device (no guess from the host name: SteamOS names every device "steamdeck").
DEVICE_CPUS = (('amd custom apu 0932', 'steam_deck_oled'), ('amd custom apu 0405', 'steam_deck_lcd'),
               ('amd custom cpu 1772', 'steam_machine'))
DEVICE_LABELS = {'steam_deck_oled': 'Steam Deck OLED', 'steam_deck_lcd': 'Steam Deck LCD',
                 'steam_machine': 'Steam Machine', 'steamos_unknown': 'SteamOS device (model not known)',
                 'windows': 'Windows PC', 'linux': 'Linux PC', 'other': 'other system'}
DMI_FIELDS = ('sys_vendor', 'product_name', 'product_family', 'board_vendor', 'board_name')


# ------------------------------------------------------------------ small helpers
def ci_child(folder: Path, name: str) -> Path:
    """folder/name, matched without regard to case when the exact name is not there (Linux file systems)"""
    exact = folder / name
    if exact.exists() or not folder.is_dir():
        return exact
    wanted = name.casefold()
    for entry in _entries(folder):
        if entry.name.casefold() == wanted:
            return entry
    return exact


def ci_path(base: Path, rel: str) -> Path:
    """base/rel with every part matched without regard to case"""
    path = base
    for part in rel.replace('\\', '/').split('/'):
        path = ci_child(path, part)
    return path


def _entries(folder: Path) -> list[Path]:
    """the entries of folder ([] when it cannot be read)"""
    try:
        return sorted(folder.iterdir())
    except OSError:
        return []


def count_lines(path: Path) -> int | None:
    """number of lines of a file (None when it cannot be read)"""
    try:
        with Path(path).open('rb') as handle:
            return sum(block.count(b'\n') for block in iter(lambda: handle.read(1 << 20), b''))
    except OSError:
        return None


def stamp() -> str:
    """time stamp for file names"""
    return time.strftime('%Y%m%d_%H%M%S')


def free_name(path: Path) -> Path:
    """path, or path.1, path.2 ... when that name is taken"""
    candidate, number = path, 0
    while candidate.exists():
        number += 1
        candidate = path.with_name('%s.%d' % (path.name, number))
    return candidate


def dword_text(value: object) -> str:
    """a registry number as text (large ones in hex, as regedit shows them)"""
    if not isinstance(value, int):
        return '-' if value is None else str(value)
    return str(value) if value < 0x10000 else '0x%08x' % value


def wine_path(unix_path: Path | str) -> str:
    """the Wine form of an absolute Linux path (the root is drive Z: in every prefix); a Windows path stays as it is"""
    text = str(unix_path)
    if len(text) > 1 and text[1] == ':':
        return text.replace('/', '\\')
    return '%s:%s' % (WINE_UNIX_DRIVE, text.replace('/', '\\'))


def load_json(path: Path) -> dict:
    """a JSON file (ValueError with the reason when it is missing or broken)"""
    try:
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError) as exc:
        raise ValueError('%s: %s' % (path, exc)) from exc


def write_json(path: Path, data: dict) -> None:
    """data as indented UTF-8 JSON"""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')


# ------------------------------------------------------------------ registry values
def value_to_json(typ: str, value: object) -> dict:
    """one registry value as JSON: numbers stay numbers, text without the NUL padding Wine keeps, bytes as hex"""
    if isinstance(value, (bytes, bytearray)):
        return dict(type=typ, value=bytes(value).hex())
    if isinstance(value, str) and typ == 'REG_SZ':
        return dict(type=typ, value=value.rstrip('\0'))
    return dict(type=typ, value=value)


def value_from_json(entry: dict) -> tuple[str, object]:
    """(type, value) of a JSON registry value"""
    typ, value = entry['type'], entry['value']
    if typ == 'REG_BINARY' or typ.startswith('hex('):
        return typ, bytes.fromhex(value)
    if typ == 'REG_MULTI_SZ' and isinstance(value, str):          # Wine keeps it as one text with NULs
        return typ, [part for part in value.split('\0') if part]
    return typ, value


class WindowsRegistry:
    """the Windows registry through winreg: values(root, key) and set(root, key, name, type, value)"""

    ROOTS = {'HKCU': 'HKEY_CURRENT_USER', 'HKLM': 'HKEY_LOCAL_MACHINE'}

    def values(self, root: str, key: str) -> dict | None:
        """{name: (type, value)} of a key, None when the key is missing"""
        import winreg
        try:
            with winreg.OpenKey(getattr(winreg, self.ROOTS[root]), key) as handle:
                return self._enum(handle)
        except OSError:
            return None

    @staticmethod
    def _enum(handle: object) -> dict:
        """every value of an open key"""
        import winreg
        out: dict = {}
        index = 0
        while True:
            try:
                name, data, typ = winreg.EnumValue(handle, index)
            except OSError:
                return out
            out[name] = (REG_TYPE_NAMES.get(typ, 'type%d' % typ), data)
            index += 1

    def set(self, root: str, key: str, name: str, typ: str, value: object) -> None:
        """write one value (the key is created when it is missing)"""
        import winreg
        with winreg.CreateKeyEx(getattr(winreg, self.ROOTS[root]), key, 0, winreg.KEY_SET_VALUE) as handle:
            winreg.SetValueEx(handle, name, 0, getattr(winreg, typ), value)


class WineRegFile:
    """a Wine registry file (user.reg / system.reg) read as text: keys with their values, looked up in any case"""

    def __init__(self, text: str = '', exists: bool = True) -> None:
        """parse text"""
        self.exists = exists
        self.keys: dict[str, dict] = {}
        self.names: dict[str, str] = {}
        current: dict | None = None
        for line in _logical_lines(text):
            if line.startswith('['):
                current = self._open_key(line)
            elif current is not None and line[:1] in ('"', '@'):
                name, value = parse_value_line(line)
                if name is not None:
                    current[name] = value

    @classmethod
    def read(cls, path: Path) -> 'WineRegFile':
        """the file at path (an empty one when it is missing)"""
        try:
            return cls(Path(path).read_text(encoding='utf-8', errors='replace'))
        except OSError:
            return cls('', exists=False)

    def _open_key(self, line: str) -> dict:
        """the value table of a [key] line (created on first sight)"""
        end = line.rfind(']')
        name = unescape(line[1:end if end > 0 else len(line)])
        norm = self._norm(name)
        self.names.setdefault(norm, name)
        return self.keys.setdefault(norm, {})

    @staticmethod
    def _norm(key: str) -> str:
        """a key name for look-ups"""
        return key.strip('\\').casefold()

    def values(self, key: str) -> dict | None:
        """{name: (type, value)} of a key, None when it is missing"""
        return self.keys.get(self._norm(key))


def _logical_lines(text: str) -> Iterable[str]:
    """the lines of a .reg text with hex continuations ('\\' at the end) joined"""
    pending = ''
    for raw in text.splitlines():
        line = pending + raw.strip() if pending else raw.rstrip()
        if line.endswith('\\') and '=hex' in line:
            pending = line[:-1]
            continue
        pending = ''
        yield line
    if pending:
        yield pending


ESCAPES = {'n': '\n', 'r': '\r', 't': '\t', '0': '\0', 'a': '\a', 'b': '\b', 'f': '\f', 'v': '\v', 'e': '\x1b'}


def unescape(text: str) -> str:
    """a Wine .reg string or key name without its escapes (\\\\, \\", \\0, \\n, \\xHHHH ...)"""
    out: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        index += 1
        if char != '\\' or index >= len(text):
            out.append(char)
            continue
        code = text[index]
        index += 1
        if code == 'x':
            digits = _hex_run(text, index)
            out.append(chr(int(digits, 16)) if digits else 'x')
            index += len(digits)
            continue
        out.append(ESCAPES.get(code, code))
    return ''.join(out)


def _hex_run(text: str, start: int) -> str:
    """up to four hex digits at start"""
    end = start
    while end < len(text) and end - start < 4 and text[end] in '0123456789abcdefABCDEF':
        end += 1
    return text[start:end]


def read_quoted(text: str, start: int) -> tuple[str, int]:
    """the raw text of a quoted string starting at text[start] == '"' and the index after its closing quote"""
    index = start + 1
    while index < len(text):
        if text[index] == '\\':
            index += 2
            continue
        if text[index] == '"':
            return text[start + 1:index], index + 1
        index += 1
    return text[start + 1:], len(text)


def parse_value_line(line: str) -> tuple[str | None, tuple[str, object]]:
    """("name", (type, value)) of a value line; @ is the default value ''"""
    if line.startswith('@'):
        name, rest = '', line[1:]
    else:
        raw, after = read_quoted(line, 0)
        name, rest = unescape(raw), line[after:]
    if not rest.startswith('='):
        return None, ('', None)
    return name, parse_data(rest[1:].strip())


def parse_data(data: str) -> tuple[str, object]:
    """(type, value) of the data part of a value line"""
    if data.startswith('"'):
        return 'REG_SZ', unescape(read_quoted(data, 0)[0])
    if data.startswith('dword:'):
        return 'REG_DWORD', int(data[6:14] or '0', 16)
    if data.startswith('str('):
        kind = data[4:data.index(')')]
        raw = read_quoted(data, data.index('"'))[0] if '"' in data else ''
        return {'2': 'REG_EXPAND_SZ', '7': 'REG_MULTI_SZ'}.get(kind, 'str(%s)' % kind), unescape(raw)
    if data.startswith('hex'):
        return _parse_hex(data)
    return 'unknown', data


def _parse_hex(data: str) -> tuple[str, object]:
    """hex:aa,bb (binary), hex(b):... (qword) and the other hex(N) forms"""
    head, _, body = data.partition(':')
    raw = bytes(int(part, 16) for part in body.replace(' ', '').split(',') if part)
    kind = head[4:-1] if head.startswith('hex(') else ''
    if not kind:
        return 'REG_BINARY', raw
    if kind == 'b' and len(raw) == 8:
        return 'REG_QWORD', struct.unpack('<Q', raw)[0]
    if kind == '4' and len(raw) == 4:
        return 'REG_DWORD', struct.unpack('<I', raw)[0]
    return 'hex(%s)' % kind, raw


class WineRegistry:
    """the registry of a Proton prefix: HKCU = pfx/user.reg, HKLM = pfx/system.reg (read only)"""

    def __init__(self, pfx: Path | None) -> None:
        """the prefix folder (pfx); None = no prefix"""
        self.pfx = Path(pfx) if pfx else None
        self._files: dict[str, WineRegFile] = {}

    def file(self, root: str) -> WineRegFile:
        """the parsed file of HKCU or HKLM (read once)"""
        if root not in self._files:
            name = 'user.reg' if root == 'HKCU' else 'system.reg'
            self._files[root] = WineRegFile.read(self.pfx / name) if self.pfx else WineRegFile('', exists=False)
        return self._files[root]

    def values(self, root: str, key: str) -> dict | None:
        """{name: (type, value)} of a key, None when it is missing"""
        return self.file(root).values(key)


# ------------------------------------------------------------------ the device
@dataclass
class Device:
    """the game on this device and where its settings live"""
    kind: str                                   # 'windows' or 'proton'
    game: Path | None = None
    store: str = 'steam'
    compatdata: Path | None = None              # <library>/steamapps/compatdata/8140 (Proton)
    documents: Path | None = None               # the Documents folder the game saves into
    steam_root: Path | None = None              # STEAM_COMPAT_CLIENT_INSTALL_PATH (Proton)
    proton_dirs: list[Path] = field(default_factory=list)   # folders holding Proton* (steamapps/common ...)

    @property
    def pfx(self) -> Path | None:
        """the Wine prefix folder"""
        return self.compatdata / 'pfx' if self.compatdata else None


def find_game() -> Path | None:
    """the first game folder tru_setup finds on this device"""
    games = tru_setup.find_games()
    return Path(games[0].path) if games else None


def store_of(game: Path | None) -> str:
    """steam when the folder lies in a Steam library, else other (GOG, a copy)"""
    if game is None:
        return 'other'
    return 'steam' if 'steamapps' in (part.casefold() for part in Path(game).parts) else 'other'


def compatdata_of(game: Path | None) -> Path | None:
    """<library>/steamapps/compatdata/8140 of a game in <library>/steamapps/common/<game>"""
    if game is None or Path(game).parent.name.casefold() != 'common':
        return None
    return Path(game).parent.parent / 'compatdata' / APP_ID


def proton_dirs_for(game: Path | None, roots: Iterable[str]) -> list[Path]:
    """folders that may hold Proton versions and their runtime: steamapps/common of every Steam root, of every library they
    name and of the game's library, and Steam's compatibilitytools.d"""
    out: list[Path] = []
    known = [str(r) for r in roots]
    folders = [Path(r) for r in dict.fromkeys(known + tru_find.steam_libraries(known))]
    if game is not None:
        folders.append(Path(game).parent.parent.parent)
    for root in folders:
        for candidate in (root / 'steamapps' / 'common', root / 'compatibilitytools.d'):
            if candidate.is_dir() and candidate not in out:
                out.append(candidate)
    return out


def device_for(game: str | None = None, prefix: str | None = None, os_name: str = os.name) -> Device:
    """the device view: Windows registry, or the Proton prefix (given, or found next to the game on Linux)"""
    game_path = Path(game) if game else find_game()
    if os_name == 'nt' and not prefix:
        return Device('windows', game_path, store_of(game_path), documents=windows_documents())
    compat = Path(prefix) if prefix else compatdata_of(game_path)
    if compat is not None and compat.name == 'pfx':
        compat = compat.parent
    roots = tru_find.steam_roots(os_name='posix') if os_name != 'nt' else []
    pfx = compat / 'pfx' if compat else None
    documents = pfx / 'drive_c' / 'users' / PROTON_USER / 'Documents' if pfx else None
    return Device('proton', game_path, store_of(game_path), compat, documents,
                  Path(roots[0]) if roots else None, proton_dirs_for(game_path, roots))


def registry_for(device: Device) -> object:
    """the registry view of a device"""
    return WindowsRegistry() if device.kind == 'windows' else WineRegistry(device.pfx)


def windows_documents() -> Path | None:
    """the user's Documents folder (FOLDERID_Documents, follows a move to OneDrive); None off Windows"""
    if os.name != 'nt':
        return None
    from ctypes import wintypes

    class Guid(ctypes.Structure):
        """GUID"""
        _fields_ = [('Data1', wintypes.DWORD), ('Data2', wintypes.WORD), ('Data3', wintypes.WORD),
                    ('Data4', ctypes.c_ubyte * 8)]

    folder = Guid(0xFDD39AD0, 0x238F, 0x46AF, (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
    result = ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(folder), 0, None, ctypes.byref(result)) != 0:
        return None
    try:
        return Path(result.value) if result.value else None
    finally:
        ctypes.windll.ole32.CoTaskMemFree(result)


# ------------------------------------------------------------------ Proton version and template
def prefix_version(compatdata: Path | None) -> str:
    """the Proton version the prefix last ran with (compatdata/8140/version, e.g. 11.0-100), '' when unknown"""
    if compatdata is None:
        return ''
    return tru_setup.read_text(compatdata / 'version').strip()


def find_proton(version: str, folders: Iterable[Path]) -> Path | None:
    """the Proton folder of a prefix version: 'Proton <major.minor>' first, then any Proton* whose version file names
    it (GE-Proton, Experimental)"""
    if not version:
        return None
    candidates = [entry for folder in folders for entry in _entries(Path(folder))
                  if entry.is_dir() and 'proton' in entry.name.casefold()]
    major = version.split('-')[0]
    for entry in candidates:
        if entry.name.casefold() == ('proton %s' % major).casefold() and _template(entry):
            return entry
    for entry in candidates:
        if version in tru_setup.read_text(entry / 'version') and _template(entry):
            return entry
    return None


def _template(proton: Path) -> Path | None:
    """default_pfx/system.reg of a Proton folder (files/ in current Proton, dist/ in older ones)"""
    for sub in ('files', 'dist'):
        path = proton / sub / 'share' / 'default_pfx' / 'system.reg'
        if path.is_file():
            return path
    return None


# ------------------------------------------------------------------ step 0: check
@dataclass
class Item:
    """one check point: state ok / missing / unknown, the text key of its detail and the detail's arguments"""
    code: str
    state: str
    detail: str
    args: list = field(default_factory=list)


def check_directx(device: Device, reg: object) -> Item:
    """Steam's install script (DirectX) ran: HKLM ...\\Valve\\Steam\\Apps\\8140 directx = 1"""
    if device.store != 'steam':
        return Item('directx', 'unknown', 'directx_not_steam')
    values = reg.values('HKLM', STEAM_APP_KEY) or reg.values('HKLM', STEAM_APP_KEY_32) or {}
    value = values.get('directx', ('', None))[1]
    if value == 1:
        return Item('directx', 'ok', 'directx_ok', [value])
    return Item('directx', 'missing', 'directx_missing')


def check_game_key(reg: object) -> Item:
    """the game's own key exists"""
    values = reg.values('HKCU', GAME_KEY)
    if values is None:
        return Item('game_key', 'missing', 'key_missing')
    return Item('game_key', 'ok', 'key_ok', [len(values)])


def check_graphics(reg: object) -> Item:
    """the Graphics key (written by the game's settings window) has values"""
    values = reg.values('HKCU', GRAPHICS_KEY)
    if not values:
        return Item('graphics', 'missing', 'graphics_missing')
    return Item('graphics', 'ok', 'graphics_ok', [len(values)])


def gamepad_text(value: object) -> str:
    """the Gamepad value without Wine's NUL padding ('' for none)"""
    if isinstance(value, (bytes, bytearray)):
        value = bytes(value).decode('utf-16-le', 'replace')
    return str(value or '').replace('\0', '').strip()


def check_gamepad(reg: object) -> Item:
    """a pad is chosen: Gamepad is text and not only zeros"""
    text = gamepad_text((reg.values('HKCU', GAME_KEY) or {}).get(GAMEPAD_VALUE, ('', ''))[1])
    if not text or set(text) <= set('0-'):
        return Item('gamepad', 'missing', 'gamepad_empty')
    return Item('gamepad', 'ok', 'gamepad_ok', [text])


def check_language(reg: object) -> Item:
    """Language and SubtitleLanguage are set (without them the game starts in English)"""
    values = reg.values('HKCU', GAME_KEY) or {}
    numbers = [values.get(name, ('', None))[1] for name in LANGUAGE_VALUES]
    if numbers[0] is None or numbers[1] is None:
        return Item('language', 'missing', 'language_missing')
    return Item('language', 'ok', 'language_ok', [dword_text(n) for n in numbers])


def check_prefix(device: Device, reg: object) -> Item | None:
    """Proton only: system.reg against default_pfx of its version, the PlugPlay / winebus services, no *.reg.new"""
    if device.kind != 'proton':
        return None
    pfx = device.pfx
    if pfx is None or not pfx.is_dir():
        return Item('prefix', 'missing', 'prefix_none', [str(device.compatdata or '-')])
    lines = count_lines(pfx / 'system.reg') or 0
    version = prefix_version(device.compatdata)
    proton = find_proton(version, device.proton_dirs)
    template_lines = count_lines(_template(proton)) if proton else None
    services = [s for s in PREFIX_SERVICES if reg.values('HKLM', SERVICES_KEY + s) is None]
    leftovers = sorted(entry.name for entry in _entries(pfx) if entry.name.endswith('.reg.new'))
    short = bool(template_lines) and lines < PREFIX_MIN_RATIO * template_lines
    if services or leftovers or short:
        return Item('prefix', 'missing', 'prefix_broken', [lines, template_lines or '?', version or '?',
                                                           ', '.join(services) or '-', ', '.join(leftovers) or '-'])
    if not template_lines:
        return Item('prefix', 'unknown', 'prefix_no_template', [lines, version or '?'])
    return Item('prefix', 'ok', 'prefix_ok', [lines, template_lines, version])


def check_save_folder(device: Device) -> Item:
    """Documents/Eidos/Tomb Raider - Underworld exists (made by the first save)"""
    if device.documents is None:
        return Item('save_folder', 'unknown', 'save_unknown')
    folder = ci_path(device.documents, '/'.join(SAVE_PARTS))
    if not folder.is_dir():
        return Item('save_folder', 'missing', 'save_missing', [str(folder)])
    saves = [e for e in _entries(folder) if e.name.casefold().endswith(SAVE_SUFFIX)]
    return Item('save_folder', 'ok', 'save_ok', [str(folder), len(saves)])


def check_modloader(game: Path | None, proxy_md5: str = MODLOADER_PROXY_MD5, rad_md5: str = RAD_BINK_MD5) -> Item:
    """binkw32.dll is ModLoader's proxy and ModLoader.asi is there (without them the DLC does not appear)"""
    if game is None:
        return Item('modloader', 'unknown', 'no_game')
    bink = ci_child(game, BINK_DLL)
    if not bink.is_file():
        return Item('modloader', 'missing', 'modloader_no_bink')
    md5 = tru_setup.md5_file(bink)
    if md5 == rad_md5:
        return Item('modloader', 'missing', 'modloader_rad')
    if md5 != proxy_md5:
        return Item('modloader', 'unknown', 'modloader_unknown', [md5[:8]])
    if not ci_child(game, MODLOADER_ASI).is_file():
        return Item('modloader', 'missing', 'modloader_no_asi')
    return Item('modloader', 'ok', 'modloader_ok')


def check_credits(game: Path | None) -> Item:
    """both end credit films in Movies/ (any case: Linux file systems; the Steam folder is 'Movies')"""
    if game is None:
        return Item('credits', 'unknown', 'no_game')
    movies = ci_child(game, MOVIES)
    missing = [name for name in CREDITS if not ci_child(movies, name).is_file()]
    if missing:
        return Item('credits', 'missing', 'credits_missing', [', '.join('%s/%s' % (MOVIES, m) for m in missing)])
    return Item('credits', 'ok', 'credits_ok')


START_ITEMS = ('directx', 'game_key', 'graphics', 'gamepad', 'language', 'save_folder')


def check_device(device: Device, reg: object, proxy_md5: str = MODLOADER_PROXY_MD5,
                 rad_md5: str = RAD_BINK_MD5) -> dict:
    """every check point of step 0 and what to do (codes and arguments; texts come from render_check)"""
    items = [check_directx(device, reg), check_game_key(reg), check_graphics(reg), check_gamepad(reg),
             check_language(reg), check_prefix(device, reg), check_save_folder(device),
             check_modloader(device.game, proxy_md5, rad_md5), check_credits(device.game)]
    items = [i for i in items if i is not None]
    return dict(schema=CHECK_SCHEMA, time=time.strftime('%Y-%m-%dT%H:%M:%S'),
                device=dict(kind=device.kind, game=str(device.game) if device.game else None, store=device.store,
                            compatdata=str(device.compatdata) if device.compatdata else None),
                items=[asdict(i) for i in items], actions=actions_for(items, device),
                ready=not any(i.state == 'missing' for i in items))


def actions_for(items: list[Item], device: Device) -> list[dict]:
    """what the player does about the missing points (this tool never changes them itself)"""
    missing = {i.code for i in items if i.state == 'missing'}
    out: list[dict] = []
    if 'prefix' in missing:
        out.append(dict(code='prefix', args=[str(device.compatdata or '-'), destroyprefix_command(device)]))
    if missing & set(START_ITEMS):
        out.append(dict(code='start', args=[]))
    for code in ('modloader', 'credits'):
        if code in missing:
            out.append(dict(code=code, args=[]))
    return out


def proton_env(device: Device) -> str:
    """the environment a proton verb needs, as a shell prefix"""
    return "STEAM_COMPAT_CLIENT_INSTALL_PATH='%s' STEAM_COMPAT_DATA_PATH='%s'" % (
        device.steam_root or '<Steam folder>', device.compatdata or '<compatdata/8140>')


def proton_script(device: Device) -> str:
    """the proton script of the prefix's own version (another version would upgrade the prefix)"""
    proton = find_proton(prefix_version(device.compatdata), device.proton_dirs)
    return '%s/proton' % (proton or '<Proton folder of version %s>' % (prefix_version(device.compatdata) or '?'))


def destroyprefix_command(device: Device) -> str:
    """Proton's own verb for a broken prefix (not run by this tool; not tested live)"""
    return "%s '%s' destroyprefix" % (proton_env(device), proton_script(device))


def render_check(report: dict, tr: tru_setup.Texts) -> list[str]:
    """the step 0 report as text in the language of tr"""
    device = report['device']
    kind = tr.get('Platform.Kind.' + device['kind'], device.get('compatdata') or '-')
    out = [tr.get('Platform.Heading', kind), tr.get('Platform.Game', device['game'] or '-'), '']
    for item in report['items']:
        out.append('  %-9s %-34s %s' % (tr.get('Platform.State.' + item['state']), tr.get('Platform.Item.' +
                                        item['code']), tr.get('Platform.Detail.' + item['detail'], *item['args'])))
    out.append('')
    if report['actions']:
        out.append(tr.get('Platform.Actions'))
        out += ['  - ' + tr.get('Platform.Action.' + a['code'], *a['args']) for a in report['actions']]
    out.append(tr.get('Platform.Verdict.' + ('ok' if report['ready'] else 'missing')))
    return out


# ------------------------------------------------------------------ settings profile
def export_profile(reg: object, parts: Iterable[str] = PARTS, source: str = '') -> dict:
    """Graphics, language and Gamepad values as a profile"""
    wanted = set(parts)
    main = reg.values('HKCU', GAME_KEY) or {}
    names = [n for n in LANGUAGE_VALUES if 'language' in wanted] + ([GAMEPAD_VALUE] if 'gamepad' in wanted else [])
    keys = {GAME_KEY: {n: value_to_json(*main[n]) for n in names if n in main}}
    graphics = sorted((reg.values('HKCU', GRAPHICS_KEY) or {}).items())
    keys[GRAPHICS_KEY] = {n: value_to_json(*v) for n, v in graphics if _part_of(GRAPHICS_KEY, n) in wanted}
    return dict(schema=PROFILE_SCHEMA, time=time.strftime('%Y-%m-%dT%H:%M:%S'), source=source,
                parts=sorted(wanted), keys=keys)


def profile_rows(profile: dict, reg: object, parts: Iterable[str] = PARTS) -> list[dict]:
    """one row per profile value of the chosen parts: key, name, old (JSON or None), new, change"""
    if profile.get('schema') != PROFILE_SCHEMA:
        raise ValueError('not a settings profile (schema %r)' % profile.get('schema'))
    rows: list[dict] = []
    for key, values in profile.get('keys', {}).items():
        have = reg.values('HKCU', key) or {}
        for name, entry in values.items():
            if _part_of(key, name) not in parts:
                continue
            old = value_to_json(*have[name]) if name in have else None
            rows.append(dict(key=key, name=name, old=old, new=entry, change=old != entry))
    return rows


def _part_of(key: str, name: str) -> str:
    """graphics / adapter / language / gamepad of a profile value"""
    if key.casefold() == GRAPHICS_KEY.casefold():
        return 'adapter' if name in ADAPTER_VALUES else 'graphics'
    return 'gamepad' if name == GAMEPAD_VALUE else 'language'


def apply_rows(rows: list[dict], reg: object) -> list[str]:
    """write the changed rows into the registry and read them back; returns the values that did not stick"""
    bad: list[str] = []
    for row in (r for r in rows if r['change']):
        typ, value = value_from_json(row['new'])
        reg.set('HKCU', row['key'], row['name'], typ, value)
    for row in (r for r in rows if r['change']):
        have = (reg.values('HKCU', row['key']) or {}).get(row['name'])
        if have is None or value_to_json(*have) != row['new']:
            bad.append('%s\\%s' % (row['key'], row['name']))
    return bad


def reg_file_text(rows: list[dict]) -> str:
    """the rows as a 'Windows Registry Editor Version 5.00' file (for reg import inside the prefix); new None = the value is
    deleted, name '' = the default value of the key"""
    out = ['Windows Registry Editor Version 5.00', '']
    for key in dict.fromkeys(r['key'] for r in rows):
        out.append('[HKEY_CURRENT_USER\\%s]' % key)
        out += ['%s=%s' % ('"%s"' % _reg_escape(r['name']) if r['name'] else '@', _reg_data(r['new']) if r['new'] else '-')
                for r in rows if r['key'] == key]
        out.append('')
    return '\r\n'.join(out) + '\r\n'


def _reg_escape(text: str) -> str:
    """a name or text for a .reg file"""
    return text.replace('\\', '\\\\').replace('"', '\\"')


def _reg_data(entry: dict) -> str:
    """the data part of a .reg line"""
    typ, value = value_from_json(entry)
    if typ == 'REG_DWORD':
        return 'dword:%08x' % value
    if typ == 'REG_QWORD':
        return 'hex(b):' + ','.join('%02x' % b for b in struct.pack('<Q', value))
    if isinstance(value, bytes):
        suffix = '(%s)' % typ[4:-1] if typ.startswith('hex(') else ''
        return 'hex%s:%s' % (suffix, ','.join('%02x' % b for b in value))
    if typ == 'REG_EXPAND_SZ':
        return 'hex(2):' + ','.join('%02x' % b for b in (str(value) + '\0').encode('utf-16-le'))
    if typ == 'REG_MULTI_SZ':
        text = '\0'.join(value) if isinstance(value, list) else str(value).rstrip('\0')
        return 'hex(7):' + ','.join('%02x' % b for b in (text + '\0\0').encode('utf-16-le'))
    return '"%s"' % _reg_escape(str(value))


def write_reg_file(rows: list[dict], path: Path) -> Path:
    """the .reg file in UTF-16 LE with BOM, as regedit writes it"""
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(b'\xff\xfe' + reg_file_text(rows).encode('utf-16-le'))
    return Path(path)


def runinprefix_command(device: Device, reg_file: Path) -> str:
    """the vendor way to import a .reg file into the prefix (game and Steam's copy of it closed)"""
    return "%s '%s' runinprefix reg import '%s'" % (proton_env(device), proton_script(device),
                                                    wine_path(Path(reg_file).resolve().as_posix()))


# ------------------------------------------------------------------ game running
def running_game(device: Device, lister: Callable[..., list] | None = None) -> list:
    """tru.exe processes (any: under Proton the prefix is shared by every tru.exe of this library)"""
    lister = lister or tru_setup.list_processes
    return list(lister(game=str(device.game) if device.game else None))


# ------------------------------------------------------------------ hardware and plan
def physical_cores(os_name: str = os.name, cpuinfo: Path | None = None) -> int | None:
    """physical cores (Windows GetLogicalProcessorInformationEx RelationProcessorCore; Linux distinct physical id +
    core id of /proc/cpuinfo), None when unknown - the same counting as install_dlc.py (SPD2)"""
    if os_name == 'nt':
        return _win_cores()
    text = tru_setup.read_text(cpuinfo or _proc('cpuinfo'))
    cores: set[tuple[str, str]] = set()
    physical = '0'
    for line in text.splitlines():
        key, _, value = line.partition(':')
        if key.strip() == 'physical id':
            physical = value.strip()
        elif key.strip() == 'core id':
            cores.add((physical, value.strip()))
    return len(cores) or None


def _proc(name: str) -> Path:
    """a file of the Linux /proc folder"""
    return Path(os.sep, 'proc', name)


def _win_cores() -> int | None:
    """Windows: one RelationProcessorCore record per physical core"""
    try:
        kernel = ctypes.windll.kernel32
        size = ctypes.c_uint32(0)
        kernel.GetLogicalProcessorInformationEx(0, None, ctypes.byref(size))
        buffer = ctypes.create_string_buffer(size.value)
        if not size.value or not kernel.GetLogicalProcessorInformationEx(0, buffer, ctypes.byref(size)):
            return None
        count = offset = 0
        while offset < size.value:
            count += 1
            offset += struct.unpack_from('<I', buffer.raw, offset + 4)[0]
        return count or None
    except (OSError, AttributeError, struct.error):
        return None


def memory_mb(os_name: str = os.name, meminfo: Path | None = None) -> tuple[int | None, int | None]:
    """(total, available) physical RAM in MB"""
    if os_name == 'nt':
        return _win_memory()
    found: dict[str, int] = {}
    for line in tru_setup.read_text(meminfo or _proc('meminfo')).splitlines():
        key, _, value = line.partition(':')
        if key in ('MemTotal', 'MemAvailable') and value.split():
            found[key] = int(value.split()[0]) >> 10
    return found.get('MemTotal'), found.get('MemAvailable')


def _win_memory() -> tuple[int | None, int | None]:
    """Windows: GlobalMemoryStatusEx"""

    class MemoryStatus(ctypes.Structure):
        """MEMORYSTATUSEX"""
        _fields_ = [('dwLength', ctypes.c_uint32), ('dwMemoryLoad', ctypes.c_uint32)] + [
            (n, ctypes.c_uint64) for n in ('ullTotalPhys', 'ullAvailPhys', 'ullTotalPageFile', 'ullAvailPageFile',
                                           'ullTotalVirtual', 'ullAvailVirtual', 'ullAvailExtendedVirtual')]

    status = MemoryStatus()
    status.dwLength = ctypes.sizeof(MemoryStatus)
    try:
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None, None
    except (OSError, AttributeError):
        return None, None
    return status.ullTotalPhys >> 20, status.ullAvailPhys >> 20


def cpu_name(os_name: str = os.name, cpuinfo: Path | None = None) -> str:
    """the processor's name (registry on Windows, model name on Linux)"""
    if os_name == 'nt':
        values = WindowsRegistry().values('HKLM', 'HARDWARE\\DESCRIPTION\\System\\CentralProcessor\\0') or {}
        return str(values.get('ProcessorNameString', ('', platform.processor()))[1]).strip()
    for line in tru_setup.read_text(cpuinfo or _proc('cpuinfo')).splitlines():
        key, _, value = line.partition(':')
        if key.strip() == 'model name':
            return value.strip()
    return platform.processor()


def dmi_info(os_name: str = os.name, folder: Path | None = None) -> dict:
    """Linux /sys/class/dmi/id fields (vendor, product, board) as the device reports them; {} on Windows or when
    unreadable. Recorded in the hardware JSON as evidence; the device kind comes from the CPU name only."""
    if os_name == 'nt':
        return {}
    base = folder or Path(os.sep, 'sys', 'class', 'dmi', 'id')
    found = {}
    for name in DMI_FIELDS:
        text = tru_setup.read_text(base / name).strip()
        if text:
            found[name] = text
    return found


def device_kind(cpu: str, steamos: bool, os_name: str = os.name) -> str:
    """steam_deck_oled / steam_deck_lcd / steam_machine by the CPU name read on the device, else windows, linux,
    steamos_unknown (SteamOS on a CPU we have not seen) - never a guess from the host name"""
    low = (cpu or '').casefold()
    for name, kind in DEVICE_CPUS:
        if name in low:
            return kind
    if os_name == 'nt':
        return 'windows'
    return 'steamos_unknown' if steamos else 'linux'


def load_encoder(tools: Path | None = None):
    """mul_audio_nch of the installer tree (tools/ next to scripts/ unless given); (module, '') or (None, reason)"""
    folder = Path(tools) if tools else HERE.parent / 'tools'
    for key in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS'):
        os.environ.setdefault(key, '1')                    # as the installer runs it; only before numpy is loaded
    path = folder / 'mul_audio_nch.py'
    if not path.is_file():
        return None, 'not measured: %s is missing' % path
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))                    # its own imports (siblings in tools/)
    import importlib.util
    spec = importlib.util.spec_from_file_location('mul_audio_nch_bench', path)   # this file, never a cached one
    encoder = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(encoder)
    except ImportError as exc:
        return None, 'not measured: %s' % exc
    if not hasattr(encoder, 'encode_planes') or not hasattr(encoder, '_signals'):
        return None, 'not measured: the encoder in %s has no encode_planes (older checkout)' % folder
    return encoder, ''


def encoder_backend(encoder: object) -> tuple[str, str]:
    """('native' or 'numpy', detail) of a loaded mul_audio_nch: the library its trufast module (TF) loaded"""
    library = getattr(getattr(encoder, 'TF', None), 'lib', None)
    if library is None:
        return 'numpy', 'numpy (no native library loaded)'
    return 'native', 'native library %s' % library._name


def measure_alone(tools: Path | None = None, runs: int = BENCH_RUNS,
                  timer: Callable[[], float] = time.perf_counter) -> dict:
    """one process alone: dict(backend, detail, alone_s) - the best of runs encodes of the test signal - or dict(error)"""
    encoder, reason = load_encoder(tools)
    if encoder is None:
        return dict(error=reason)
    backend, detail = encoder_backend(encoder)
    signal = encoder._signals(n=int(44100 * BENCH_SECONDS) // 64 * 64)
    best = None
    for _ in range(max(1, runs)):
        start = timer()
        encoder.encode_planes(signal, 'game', 1)
        took = timer() - start
        best = took if best is None else min(best, took)
    if not best or best <= 0:
        return dict(error='not measured: no time taken')
    return dict(backend=backend, detail=detail, encoder=BENCH_ENCODER, alone_s=round(best, 4))


def bench_ratios(bench: dict) -> dict:
    """bench (backend, alone_s, load_s, count) against the i9-9980XE on the same backend: single = how much faster one
    process alone is, throughput = encodes per second of all workers at once against the i9's 18. {} for a measurement
    with an older native library: its seconds do not compare with this one's"""
    if bench['backend'] == 'native' and bench.get('encoder') != BENCH_ENCODER:
        return {}
    ref = BENCH_REF[bench['backend']]
    out = {}
    if bench.get('alone_s'):
        out['single'] = round(ref['alone'] / bench['alone_s'], 3)
    if bench.get('load_s') and bench.get('count'):
        out['throughput'] = round((bench['count'] / bench['load_s']) / (ref['count'] / ref['load']), 3)
    return out


def _bench_once(tools: str) -> float:
    """one timed encode of the test signal (runs in a worker process of measure_load_speed)"""
    encoder, reason = load_encoder(Path(tools))
    if encoder is None:
        raise RuntimeError(reason)
    signal = encoder._signals(n=int(44100 * BENCH_SECONDS) // 64 * 64)
    start = time.perf_counter()
    encoder.encode_planes(signal, 'game', 1)
    return time.perf_counter() - start


def measure_load(count: int, tools: Path | None = None,
                 run: Callable[[str, int], list[float]] | None = None) -> dict:
    """all workers at once: count processes encode the test signal together; dict(load_s = their average, count) or
    dict(error)"""
    folder = Path(tools) if tools else HERE.parent / 'tools'
    encoder, reason = load_encoder(folder)
    if encoder is None:
        return dict(error=reason)
    count = max(1, int(count))
    times = (run or _run_pool)(str(folder), count)
    if not times or min(times) <= 0:
        return dict(error='not measured: no time taken')
    return dict(load_s=round(sum(times) / len(times), 4), count=count)


def _run_pool(tools: str, count: int) -> list[float]:
    """count spawned processes, one encode each, started together"""
    from multiprocessing import get_context
    with get_context('spawn').Pool(count) as pool:
        return pool.map(_bench_once, [tools] * count)


def hardware(core_speed: float | None = None, name: str | None = None, os_name: str = os.name,
             cpuinfo: Path | None = None, meminfo: Path | None = None, os_release: str = '/etc/os-release',
             dmi_folder: Path | None = None) -> dict:
    """this device as a hardware JSON; device_kind from the CPU name (steam_deck only for a Steam Deck, steamos for
    every SteamOS device - the Steam Machine runs SteamOS too)"""
    total, avail = memory_mb(os_name, meminfo)
    cpu = cpu_name(os_name, cpuinfo)
    steamos = tru_find.is_steam_deck(os_release) if os_name != 'nt' else False
    kind = device_kind(cpu, steamos, os_name)
    return dict(schema=HARDWARE_SCHEMA, time=time.strftime('%Y-%m-%dT%H:%M:%S'), name=name or platform.node(),
                system='Windows' if os_name == 'nt' else platform.system(), machine=platform.machine(),
                cpu=cpu, physical_cores=physical_cores(os_name, cpuinfo),
                logical_cpus=os.cpu_count(), ram_total_mb=total, ram_avail_mb=avail, steamos=steamos,
                device_kind=kind, device=DEVICE_LABELS[kind], dmi=dmi_info(os_name, dmi_folder),
                steam_deck=kind.startswith('steam_deck'), steam_machine=kind == 'steam_machine',
                encoder=expected_backend(), core_speed=core_speed or 1.0,
                core_speed_source='given' if core_speed else 'assumed (i9-9980XE = 1.0)')


def expected_backend(tools: Path | None = None) -> str:
    """'native' or 'numpy': what a build of this tree would convert with, without measuring (tru_find.native_state: the
    library is loaded and its ABI checked, nothing is encoded; numpy itself is not asked, the launcher's venv has it)"""
    return 'native' if tru_find.native_state(os.environ, True, tools=str(tools) if tools else None)['native'] else 'numpy'


def workers(hw: dict) -> tuple[int, str]:
    """worker processes like install_dlc.py auto_jobs: physical cores (logical CPUs when unknown); the RAM lowers the
    count only where not even idle processes with a small file each fit"""
    cores = hw.get('physical_cores') or hw.get('logical_cpus') or 1
    why = '%d %s' % (cores, 'cores' if hw.get('physical_cores') else 'CPUs')
    avail = hw.get('ram_avail_mb') or hw.get('ram_total_mb')
    if avail is not None and (avail - RESERVE_MB) // WORKER_MB < cores:
        return max(1, int((avail - RESERVE_MB) // WORKER_MB)), '%.1f GB free RAM' % (avail / 1024.0)
    return int(cores), why


def speedup(method: str, count: int) -> float:
    """measured speed-up of count processes (linear between the SPD2 points, the 18-core value beyond)"""
    points = SPEEDUP[method]
    if count >= points[-1][0]:
        return points[-1][1]
    for (low_n, low_f), (high_n, high_f) in zip(points, points[1:]):
        if low_n <= count <= high_n:
            return low_f + (high_f - low_f) * (count - low_n) / (high_n - low_n)
    return 1.0


def estimate(hw: dict, method: str) -> dict:
    """estimated build time of one method on one device; a measured core_speed_<method> wins over core_speed. Steam
    Machine runs 20.12.2026: KS 2 302 s against 4 093 s estimated at 1.0 (= 1.78), FX 1 558 s against 1 642 s (= ~1.05)
    - the two encoders do not scale alike, so one number for both would be wrong"""
    count, why = workers(hw)
    speed = float(hw.get('core_speed_' + method) or hw.get('core_speed') or 1.0)
    seconds = PROCESS_SECONDS[method] / speedup(method, count) / speed
    return dict(method=method, workers=count, workers_why=why, speedup=round(speedup(method, count), 2),
                core_speed=speed, measured=bool(hw.get('core_speed_' + method)), seconds=round(seconds),
                minutes=round(seconds / 60.0))


def build_estimate(hw: dict, backend: str | None = None) -> dict:
    """a whole build of this tree on the device: the phases of the i9-9980XE with the same backend (BUILD_PHASES) scaled
    by the device's bench on it; not measured = its workers as i9 cores under load and one process like the i9's"""
    bench = hw.get('bench') or {}
    backend = backend or bench.get('backend') or hw.get('encoder') or 'numpy'
    ratios = bench_ratios(bench) if bench.get('backend') == backend else {}
    count = workers(hw)[0]
    throughput = ratios.get('throughput') or min(count, BUILD_REF_WORKERS) / float(BUILD_REF_WORKERS)
    single = ratios.get('single') or 1.0
    phases = BUILD_PHASES[backend]
    seconds = phases['parallel'] / throughput + phases['serial'] / single
    measured = 'throughput' in ratios and 'single' in ratios
    if measured:
        source = 'encoder measured on %s (%s): all workers %.2f x, one process %.2f x the i9-9980XE' % (
            hw.get('name') or 'the device', backend, throughput, single)
    else:
        source = 'not measured (%s): %d workers taken as i9-9980XE cores under load (assumed)' % (backend, count)
    return dict(backend=backend, seconds=round(seconds), minutes=round(seconds / 60.0, 1),
                workers=count, throughput=round(throughput, 3), single=round(single, 3), measured=measured,
                source=source, parallel_ref=phases['parallel'],
                basis='whole build on the i9-9980XE, %s: %.1f s, %s' % (backend, phases['parallel'] + phases['serial'], phases['basis']))


def plan(here: dict, other: dict | None = None) -> dict:
    """estimates for one or two devices and the advice where to build"""
    devices = [here] + ([other] if other else [])
    rows = [dict(name=d.get('name'), system=d.get('system'), build=build_estimate(d),
                 ks=estimate(d, 'ks'), fx=estimate(d, 'fx')) for d in devices]
    advice = [_where_to_build(rows)]
    return dict(schema='tru_platform_plan/1', devices=rows, advice=advice)


def _where_to_build(rows: list[dict]) -> dict:
    """build here, or on the other device when it is clearly faster (whole build of this tree, build_estimate)"""
    here = rows[0]
    if len(rows) > 1 and rows[1]['build']['seconds'] < (1 - FASTER_BY) * here['build']['seconds']:
        other = rows[1]
        return dict(code='build_other', args=[other['name'], other['build']['minutes'], here['build']['minutes']])
    return dict(code='build_here', args=[here['name'], here['build']['minutes'], here['build']['backend']])


# ------------------------------------------------------------------ where to build for a device (the player chooses)
PLACE_SCHEMA = 'tru_platform_place/1'
PLACE_OPTIONS = ('device', 'pc_copy', 'mix')
INPUT_PLACES = ('pc', 'device', 'both')
PLACE_TEXTS = {
    'device': 'The device builds itself',
    'pc_copy': 'This PC builds, then copies the build to the device',
    'mix': 'Both build a part, the PC part is copied (not built yet: needs a per-file split of the build)',
    'xbox_not_on_device': 'the Xbox files are not on the device and the copy speed is not measured',
    'xbox_not_on_pc': 'the Xbox files are not on this PC',
    'copy_not_measured': 'the copy speed to the device is not measured (QuickCheck with ssh) - no copy estimate',
    'no_pc': 'no hardware of this PC given',
    'device_space': 'the device has %d MB free, the build needs about %d MB',
    'not_built': 'not built yet',
    'not_faster': 'not faster than the best option by %d %%' % round(FASTER_BY * 100),
}


def place(device: dict, pc: dict | None = None, copy_mb_s: float | None = None, inputs: str = 'pc',
          device_free_mb: float | None = None, build_mb: float = BUILD_MB, input_mb: float = XBOX_INPUT_MB,
          credits: bool = False, rest_s: float = 0) -> dict:
    """where to build the DLC for device: on the device, on this PC + copy, or mixed (rule: PC ahead -> the PC
    builds; the device ahead -> the device builds; each better at a part -> mixed). Only a proposal with the reasons
    and estimated minutes; the player chooses. Copy options need a measured copy speed (copy_mb_s, MB/s).
    credits: with the end credits (credits_seconds() more where it is built, the export is EXPORT_CREDITS_MB instead of
    build_mb); rest_s: the steps around the copy on the device (PC_COPY_REST_S measured), as a part of their own.
    The proposal compares without both ("extra_s"): the rest of the device's own way is not measured"""
    if inputs not in INPUT_PLACES:
        raise ValueError('inputs must be one of %s' % ', '.join(INPUT_PLACES))
    dev_est = build_estimate(device)
    pc_est = build_estimate(pc) if pc else None
    copy_mb = EXPORT_CREDITS_MB if credits else build_mb
    options = [_option_device(dev_est, copy_mb_s, inputs, input_mb, credits_seconds(dev_est) if credits else 0),
               _option_pc_copy(pc_est, copy_mb_s, inputs, copy_mb, credits_seconds(pc_est) if credits else 0, rest_s)]
    if credits and copy_mb_s:                          # the credits' share of the copy
        options[1]['extra_s'] += round((copy_mb - build_mb) / copy_mb_s)
    ready = [o for o in options if o['available']]
    best = min(ready, key=lambda o: o['seconds'] - o.get('extra_s', 0)) if ready else None
    options.append(_option_mix(dev_est, pc_est, copy_mb_s, inputs, build_mb, best))
    warnings = []
    need = build_mb * FREE_MARGIN + (input_mb if inputs == 'pc' else 0)
    if device_free_mb is not None and device_free_mb < need:
        warnings.append(dict(code='device_space', args=[int(device_free_mb), int(need)]))
    return dict(schema=PLACE_SCHEMA, device=dict(name=device.get('name'), kind=device.get('device_kind'),
                                                 label=device.get('device')),
                pc=dict(name=pc.get('name')) if pc else None, copy_mb_s=copy_mb_s, inputs=inputs,
                options=options, proposal=best['code'] if best else None, warnings=warnings,
                estimate_note='all minutes are estimates: %s, scaled by each device\'s measured encoder speed; '
                              'copy = measured MB/s' % dev_est['basis'])


def _option(code: str, parts: list[dict], available: bool = True, why: str | None = None) -> dict:
    """one choice: its parts (what takes how long, from where), total seconds, available or why not"""
    seconds = sum(p['seconds'] for p in parts)
    return dict(code=code, text=PLACE_TEXTS[code], available=available, why=why, parts=parts, seconds=round(seconds),
                minutes=round(seconds / 60.0, 1))


def _build_part(where: str, est: dict) -> dict:
    """the build step of an option"""
    return dict(what='build on %s (%s)' % (where, est['backend']), seconds=est['seconds'], source=est['source'])


def _copy_part(what: str, mb: float, copy_mb_s: float) -> dict:
    """a copy step of an option at the measured speed"""
    return dict(what='copy %s (%d MB at %.1f MB/s)' % (what, mb, copy_mb_s), seconds=round(mb / copy_mb_s),
                source='measured copy speed')


def credits_seconds(est: dict | None) -> int:
    """both end credits on the device of a build estimate: one movie is one process most of the time"""
    return round(CREDITS_S / est['single']) if est else 0


def _credits_part(where: str, seconds: float) -> dict:
    """the step of the end credits"""
    return dict(what='end credits on %s' % where, seconds=seconds, source='measured 24.12.2026 on the i9-9980XE, scaled')


def _option_device(est: dict, copy_mb_s: float | None, inputs: str, input_mb: float, credits_s: float = 0) -> dict:
    """the device builds itself (with the end credits when credits_s); Xbox files only on the PC are copied over first"""
    parts = [_build_part('the device', est)] + ([_credits_part('the device', credits_s)] if credits_s else [])
    if inputs == 'pc' and copy_mb_s:
        parts.insert(0, _copy_part('the Xbox files to the device', input_mb, copy_mb_s))
    option = _option('device', parts, inputs != 'pc' or bool(copy_mb_s), None if inputs != 'pc' or copy_mb_s else 'xbox_not_on_device')
    option['extra_s'] = credits_s
    return option


def _option_pc_copy(est: dict | None, copy_mb_s: float | None, inputs: str, build_mb: float, credits_s: float = 0,
                    rest_s: float = 0) -> dict:
    """this PC builds (with the end credits when credits_s), the finished build is copied, the device imports it;
    extra_s = the seconds the comparison with the other options leaves out (credits, rest)"""
    option = _pc_copy_option(est, copy_mb_s, inputs, build_mb, credits_s, rest_s)
    option['extra_s'] = credits_s + rest_s
    return option


def _pc_copy_option(est: dict | None, copy_mb_s: float | None, inputs: str, build_mb: float, credits_s: float,
                    rest_s: float) -> dict:
    """the option of _option_pc_copy: available with the Xbox files here and a measured copy speed"""
    if est is None:
        return _option('pc_copy', [], False, 'no_pc')
    parts = [_build_part('this PC', est)]
    if credits_s:
        parts.append(_credits_part('this PC', credits_s))
    if inputs == 'device':
        return _option('pc_copy', parts, False, 'xbox_not_on_pc')
    if not copy_mb_s:
        return _option('pc_copy', parts, False, 'copy_not_measured')
    parts.append(_copy_part('the build to the device', build_mb, copy_mb_s))
    if rest_s:
        parts.append(dict(what='state, export, md5, import and check on the device', seconds=rest_s,
                          source='measured 21.12.2026 (player run)'))
    return _option('pc_copy', parts)


def _option_mix(dev: dict, pc: dict | None, copy_mb_s: float | None, inputs: str, build_mb: float,
                best: dict | None) -> dict:
    """both build a share of the parallel file phase (the device also the serial rest), the PC share is copied; the
    share is chosen so both end together. Never selectable today (no per-file split in install_dlc.py); listed when it
    would be faster than the best option by FASTER_BY"""
    if pc is None or not copy_mb_s or inputs != 'both':
        return _option('mix', [], False, 'not_built')
    dev_par = dev['parallel_ref'] / dev['throughput']
    dev_rest = dev['seconds'] - dev_par
    pc_par = pc['parallel_ref'] / pc['throughput'] + build_mb / copy_mb_s
    share = min(1.0, max(0.0, (pc_par - dev_rest) / (pc_par + dev_par)))      # share of the device
    seconds = share * dev_par + dev_rest
    parts = [dict(what='device builds %d %% of the files + the rest, PC builds and copies %d %% at the same time' % (
        round(share * 100), round((1 - share) * 100)), seconds=round(seconds), source='%s; %s' % (dev['source'],
                                                                                              pc['source']))]
    faster = best is not None and seconds < (1 - FASTER_BY) * best['seconds']
    return _option('mix', parts, False, 'not_built' if faster else 'not_faster')


def render_place(result: dict) -> list[str]:
    """the proposal as text (English; the Windows installer shows its own language)"""
    dev = result['device']
    out = ['Where to build for %s (%s):' % (dev['name'], dev['label'] or dev['kind'] or '?')]
    for option in result['options']:
        if option['code'] == 'mix' and option['why'] == 'not_faster':
            continue
        mark = '-> ' if option['code'] == result['proposal'] else '   '
        state = '~%.0f min (estimate)' % option['minutes'] if option['parts'] else ''
        if not option['available']:
            state += '  not available: %s' % PLACE_TEXTS[option['why']]
        out.append('%s%-62s %s' % (mark, option['text'], state.strip()))
        out += ['      %s: ~%.0f min (%s)' % (p['what'], p['seconds'] / 60.0, p['source']) for p in option['parts']]
    for warning in result['warnings']:
        out.append('WARNING: ' + PLACE_TEXTS[warning['code']] % tuple(warning['args']))
    out.append('Proposal: %s. You choose; the installer only proposes.' % (
        PLACE_TEXTS[result['proposal']] if result['proposal'] else 'none (see the reasons above)'))
    out.append(result['estimate_note'])
    return out


ADVICE = {
    'build_here': 'Build on this device ({0}): ~{1} min with the {2} encoder.',
    'build_other': 'Build on {0} (~{1} min instead of ~{2} min here) with tru_setup.py build-copy there, then '
                   '"build export" there and "build import" here.',
}


def render_plan(result: dict) -> list[str]:
    """the plan as text"""
    out: list[str] = []
    for row in result['devices']:
        out.append('%s (%s):' % (row['name'], row['system']))
        build = row['build']
        label = 'this tree, %s' % build['backend']
        out.append('  %-44s ~%.0f min  (%s)' % (label, build['minutes'], build['source']))
        for method in ('ks', 'fx'):
            est = row[method]
            out.append('  %-44s ~%d min  (%d workers: %s; speed-up %.2f; core speed %.2f)%s' % (
                METHOD_NAMES[method], est['minutes'], est['workers'], est['workers_why'], est['speedup'],
                est['core_speed'], ' measured' if est.get('measured') else ''))
    out.append('')
    out += [ADVICE[a['code']].format(*a['args']) for a in result['advice']]
    out.append('Estimates: "this tree" from the whole builds on the i9-9980XE with the native library / with numpy, '
               'scaled by the measured encoder speed (--measure); KS / FX rows from SPD2 (older encoders, core speed 1.0 '
               'unless given).')
    return out


# ------------------------------------------------------------------ build export / import
def build_files(game: Path, proxy_md5: str = MODLOADER_PROXY_MD5) -> list[tuple[str, str]]:
    """(relative path, role) of a finished build in the game folder"""
    found: dict[str, tuple[str, str]] = {}

    def add(rel: str, role: str) -> None:
        """one file, once (first role wins)"""
        path = ci_path(game, rel)
        if path.is_file():
            rel_real = path.relative_to(game).as_posix()
            found.setdefault(rel_real.casefold(), (rel_real, role))

    mods = ci_child(game, 'mods')
    for path in sorted(p for p in mods.rglob('*') if p.is_file()) if mods.is_dir() else []:
        add(path.relative_to(game).as_posix(), 'mods')
    add('tru.exe', 'exe')
    for name in CREDITS:
        add('%s/%s' % (MOVIES, name), 'credits')
    add(RECORD, 'record')
    for rel in _record_listed(game):
        add(rel, 'record')
    bink = ci_child(game, BINK_DLL)
    if bink.is_file() and tru_setup.md5_file(bink) == proxy_md5:
        add(BINK_DLL, 'modloader')
        add(MODLOADER_ASI, 'modloader')
    own = tru_setup.own_original(game)                 # not in the record: only a later update on the device needs it
    if own and own.parent == game and own.name.lower().startswith('tru.exe'):
        add(own.name, 'original')
    return sorted(found.values(), key=lambda pair: pair[0].casefold())


def _record_listed(game: Path) -> list[str]:
    """the files outside mods/ the install record lists (tru.exe, extras)"""
    try:
        record = json.loads(ci_child(game, RECORD).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return []
    rels = list((record.get('extra') or {}).keys())
    for extra in (record.get('extras') or {}).values():
        rels += list((extra.get('files') or {}).keys())
    return rels


def build_export(game: Path, out: Path, proxy_md5: str = MODLOADER_PROXY_MD5) -> tuple[int, list[str]]:
    """copy the build into a new folder with an md5 manifest; the game folder is only read"""
    if out.exists() and any(out.iterdir()):
        return 2, ['%s is not empty: choose a new folder' % out]
    files = build_files(game, proxy_md5)
    if not files:
        return 2, ['no build found in %s (mods/, tru.exe, %s)' % (game, RECORD)]
    out.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    for rel, role in files:
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(game / rel, target)
        rows.append(dict(rel=rel, role=role, size=target.stat().st_size, md5=tru_setup.md5_file(game / rel)))
    manifest = dict(schema=BUILD_SCHEMA, time=time.strftime('%Y-%m-%dT%H:%M:%S'), system=platform.system(),
                    record_build=_record_build(game), files=rows)
    write_json(out / BUILD_MANIFEST, manifest)
    bad = verify_export(out)
    lines = ['%d files (%s) -> %s' % (len(rows), ', '.join('%s %d' % (role, n) for role, n in _roles(rows)), out)]
    return (1, lines + bad) if bad else (0, lines + ['md5 of every copy checked: ok'])


def _record_build(game: Path) -> str | None:
    """the build named in the install record"""
    try:
        return json.loads(ci_child(game, RECORD).read_text(encoding='utf-8')).get('build')
    except (OSError, ValueError):
        return None


def _roles(rows: list[dict]) -> list[tuple[str, int]]:
    """files per role"""
    counts: dict[str, int] = {}
    for row in rows:
        counts[row['role']] = counts.get(row['role'], 0) + 1
    return sorted(counts.items())


def verify_export(folder: Path, leave_out: Iterable[str] = ()) -> list[str]:
    """every file of the manifest (but the ones of leave_out) present with its size and md5"""
    manifest = load_json(folder / BUILD_MANIFEST)
    if manifest.get('schema') != BUILD_SCHEMA:
        return ['%s: not a build export (schema %r)' % (folder, manifest.get('schema'))]
    bad: list[str] = []
    skip = set(leave_out)
    for row in (r for r in manifest['files'] if r['rel'] not in skip):
        path = folder / row['rel']
        if not path.is_file():
            bad.append('missing: %s' % row['rel'])
        elif path.stat().st_size != row['size'] or tru_setup.md5_file(path) != row['md5']:
            bad.append('changed: %s' % row['rel'])
    return bad


def import_plan(folder: Path, game: Path) -> list[dict]:
    """per file of the export: the target in the game folder (any case) and new / same / replace"""
    rows: list[dict] = []
    for row in load_json(folder / BUILD_MANIFEST)['files']:
        target = ci_path(game, row['rel'])
        if not target.is_file():
            state = 'new'
        elif tru_setup.md5_file(target) == row['md5']:
            state = 'same'
        else:
            state = 'replace'
        rows.append(dict(row, target=str(target), state=state))
    return rows


def extra_mods(rows: list[dict], game: Path) -> int:
    """files in the game's mods/ that the export does not have (left as they are)"""
    mods = ci_child(game, 'mods')
    if not mods.is_dir():
        return 0
    known = {Path(r['target']).resolve() for r in rows}
    return sum(1 for p in mods.rglob('*') if p.is_file() and p.resolve() not in known)


def build_import(folder: Path, game: Path, apply: bool = False, lister: Callable[..., list] | None = None,
                 move: bool = False, partial: bool = False) -> tuple[int, list[str]]:
    """check the export, show the plan; with apply copy it (replaced files renamed first) and check again. move: the
    files are moved out of the export instead (_take), only for an export nobody needs afterwards.
    partial: the export came without the files the game folder has already (tru_remote.pc_copy_run sends only the
    others): a file may miss in it when the game's one has the right md5"""
    rows = import_plan(folder, game) if partial else []
    bad = verify_export(folder, [r['rel'] for r in rows if r['state'] == 'same'])
    if bad:
        return 1, ['the export does not match its manifest: nothing copied'] + bad
    rows = rows or import_plan(folder, game)
    lines = ['%-8s %s' % (r['state'], r['rel']) for r in rows if r['state'] != 'same']
    counts = {s: sum(1 for r in rows if r['state'] == s) for s in ('new', 'replace', 'same')}
    lines.append('new %(new)d, replace %(replace)d, same %(same)d' % counts)
    lines.append('%d further files in mods/ are not in the export and stay as they are' % extra_mods(rows, game))
    blocked = registry_problem(folder, game)
    if blocked:
        return 1, lines + [blocked, 'nothing copied']
    if not apply:
        return 0, lines + ['dry run: nothing copied (add --apply)']
    procs = running_game(Device('windows', game), lister)
    if procs:
        return 3, lines + ['tru.exe is running (pid %s): close the game first; nothing copied' % procs[0].pid]
    return _copy_rows(folder, game, rows, lines, move)


def _take(source: Path, target: Path) -> None:
    """a file of the export moved to its place: renamed on the same drive (no second write), else copied"""
    try:
        os.rename(source, target)
    except OSError:
        shutil.copy2(source, target)


def _copy_rows(folder: Path, game: Path, rows: list[dict], lines: list[str], move: bool = False) -> tuple[int, list[str]]:
    """copy (move) new / replaced files, keep every replaced file under a new name, check the md5, write a record"""
    ts = stamp()
    backups: dict[str, str] = {}
    before = tru_setup.raw_record(game)
    for row in (r for r in rows if r['state'] != 'same'):
        target = Path(row['target'])
        if row['state'] == 'replace':
            backup = free_name(target.with_name(target.name + '.before_trudlcport_build_' + ts))
            os.rename(target, backup)
            backups[row['rel']] = backup.relative_to(game).as_posix()
        target.parent.mkdir(parents=True, exist_ok=True)
        (_take if move else shutil.copy2)(folder / row['rel'], target)
    bad = [r['rel'] for r in rows if tru_setup.md5_file(Path(r['target'])) != r['md5']]
    write_json(game / ('trudlcport_build_import_%s.json' % ts), dict(time=ts, source=str(folder), backups=backups,
                                                                      files=[r['rel'] for r in rows], bad=bad))
    lines.append('%s; %d replaced files kept as *.before_trudlcport_build_%s' % ('moved' if move else 'copied', len(backups), ts))
    if bad:
        return 1, lines + ['md5 differs after copying: %s' % ', '.join(bad)]
    lines.append('md5 of every file checked in the game folder: ok')
    lines += join_movies(game)
    keep_credits(game, before)
    code, told = settle_registry(game, before)
    return code, lines + told


def join_movies(game: Path) -> list[str]:
    """a second movies folder joined into the game's own one (credits_convert.join_folders); trouble there is a line, no failure"""
    import credits_convert
    told: list[str] = []
    try:
        notes = credits_convert.join_folders(str(game), told.append)
        return told + ['NOTE: ' + note for note in notes]
    except OSError as exc:
        return told + ['NOTE: the second movies folder stays: %s' % exc]


def keep_credits(game: Path, before: dict | None) -> None:
    """a build without end credits leaves the ones of the install before in place: the record goes on naming them, so that --restore
    takes them out too"""
    record = tru_setup.raw_record(game)
    if not record:
        return
    import credits_convert
    names = {str(rel).replace('\\', '/').rpartition('/')[2] for rel in (before or {}).get('credits') or []}
    there = {'%s/%s' % (credits_convert.folder(str(game)), name) for name in names}
    wanted = sorted(set(record.get('credits') or []) | {rel for rel in there if (game / rel).is_file()})
    if wanted != (record.get('credits') or []):
        record['credits'] = wanted
        ci_child(game, RECORD).write_text(json.dumps(record, indent=1), encoding='utf-8')


def registry_problem(folder: Path, game: Path) -> str:
    """why the registry values the extras of this export need cannot be set on this device, '' when they can or none is
    needed: known before anything is copied"""
    import tru_extras
    wanting = [name for name, extra in sorted(((tru_setup.raw_record(folder) or {}).get('extras') or {}).items())
               if extra.get('registry')]
    why = tru_extras.registry_why_not(str(game)) if wanting else ''
    return '%s: registry values cannot be set here: %s. Build without it: --no-extra %s' % (
        ', '.join(wanting), why, ' --no-extra '.join(wanting)) if why else ''


def settle_registry(game: Path, before: dict | None) -> tuple[int, list[str]]:
    """the registry values the extras of an imported build need, set on this device (tru_extras.settle; the build only noted
    them); before = the record that was in the game folder. The record says what is done, also after a failure"""
    record = tru_setup.raw_record(game)
    import tru_extras
    rows = tru_extras.registry_rows(record) + tru_extras.registry_rows(before) + list((before or {}).get('registry_back') or [])
    if record is None or not rows:
        return 0, []
    code, lines = 0, []
    try:
        lines = tru_extras.settle(str(game), record, before)
    except OSError as exc:
        code, lines = 1, ['registry values of the extras NOT set: %s' % exc]
    ci_child(game, RECORD).write_text(json.dumps(record, indent=1), encoding='utf-8')
    return code, lines


# ------------------------------------------------------------------ commands
def cmd_check(args: argparse.Namespace) -> int:
    """step 0"""
    device = device_for(args.game, args.prefix)
    report = check_device(device, registry_for(device))
    tr = tru_setup.Texts(args.lang or tru_setup.system_language())
    english = tru_setup.Texts('en')
    for item in report['items']:
        item['text'] = english.get('Platform.Detail.' + item['detail'], *item['args'])
    for action in report['actions']:
        action['text'] = english.get('Platform.Action.' + action['code'], *action['args'])
    print(json.dumps(report, indent=1, ensure_ascii=False) if args.json else '\n'.join(render_check(report, tr)))
    return 0 if report['ready'] else 1


def cmd_settings_export(args: argparse.Namespace) -> int:
    """profile JSON of this device"""
    device = device_for(args.game, args.prefix)
    if device.kind == 'proton' and running_game(device):
        print('note: tru.exe is running - user.reg is written back when the game ends; export again after that')
    profile = export_profile(registry_for(device), _parts(args.parts), source=device.kind)
    write_json(Path(args.out), profile)
    count = sum(len(v) for v in profile['keys'].values())
    print('%d values (%s) -> %s' % (count, ', '.join(profile['parts']), args.out))
    return 0 if count else 1


def cmd_settings_import(args: argparse.Namespace) -> int:
    """settings import on this device"""
    device = device_for(args.game, args.prefix)
    return import_settings(Path(args.profile), device, registry_for(device), _parts(args.parts), args.apply,
                           Path(args.reg_out) if args.reg_out else None)


def import_settings(profile: Path, device: Device, reg: object, parts: Iterable[str] = PARTS, apply: bool = False,
                    reg_out: Path | None = None, lister: Callable[..., list] | None = None) -> int:
    """show, and on Windows with apply write, a profile; Proton gets a .reg file and the command.
    Exit 0 ok / dry run, 1 values did not stick, 2 Proton --apply (not built), 3 game running."""
    rows = profile_rows(load_json(profile), reg, parts)
    for row in rows:
        print('%-7s %s\\%s: %s -> %s' % ('change' if row['change'] else 'same', row['key'], row['name'],
                                         _entry_text(row['old']), _entry_text(row['new'])))
    changes = [r for r in rows if r['change']]
    if not changes:
        print('nothing to change')
        return 0
    if running_game(device, lister):
        print('tru.exe is running: close the game first (under Proton wineserver writes user.reg back at its end)')
        return 3
    if device.kind == 'proton':
        return _import_proton(profile, device, reg, changes, apply, reg_out)
    if not apply:
        print('dry run: nothing written (add --apply)')
        return 0
    backup = profile.with_name('%s.backup_%s.json' % (profile.stem, stamp()))
    write_json(backup, export_profile(reg, ALL_PARTS, source='backup before import'))
    print('backup of the current values: %s' % backup)
    bad = apply_rows(changes, reg)
    print('written and read back: %s' % ('ok' if not bad else 'NOT ok: ' + ', '.join(bad)))
    return 1 if bad else 0


def _import_proton(profile: Path, device: Device, reg: object, changes: list[dict], apply: bool,
                   reg_out: Path | None) -> int:
    """Proton: a backup profile, the .reg file and the runinprefix command (not run here)"""
    # TODO: --apply under Proton: run `proton runinprefix reg import` ourselves once the command has been tested live on
    # the Steam Machine (prefix version, wineserver closed, values read back from user.reg). Until then the player runs
    # it; the prefix file is never edited as text by this tool (wineserver owns it).
    if apply:
        print('--apply under Proton is not built yet (the runinprefix import is not tested live): run it without '
              '--apply and start the printed command yourself')
        return 2
    base = reg_out or profile.with_suffix('.import.reg')
    backup_json = base.with_name('%s.backup_%s.json' % (base.stem, stamp()))
    write_json(backup_json, export_profile(reg, ALL_PARTS, source='backup before import (prefix user.reg)'))
    backup_rows = profile_rows(load_json(backup_json), reg, ALL_PARTS)
    write_reg_file(backup_rows, backup_json.with_suffix('.reg'))
    write_reg_file(changes, base)
    print('backup: %s (+ .reg to put the values back)' % backup_json)
    print('import file: %s' % base)
    print('with TRU closed, run:')
    print('  ' + runinprefix_command(device, base))
    return 0


def _entry_text(entry: dict | None) -> str:
    """a JSON registry value as short text"""
    if entry is None:
        return '(missing)'
    return dword_text(entry['value']) if entry['type'] == 'REG_DWORD' else repr(entry['value'])


def _parts(text: str | None) -> tuple[str, ...]:
    """the --parts list (graphics, language, gamepad when empty; adapter only when named)"""
    if not text:
        return PARTS
    parts = tuple(p.strip() for p in text.split(',') if p.strip())
    unknown = [p for p in parts if p not in ALL_PARTS]
    if unknown:
        raise SystemExit('unknown part %s (known: %s)' % (', '.join(unknown), ', '.join(ALL_PARTS)))
    return parts


def measured_speed(args: argparse.Namespace, hw: dict) -> dict:
    """--measure: the tree's encoder alone and with all workers at once, on the backend it loads (native or numpy),
    against the i9-9980XE on the same backend; the result is 'bench' (used by build_estimate); lines go to stderr"""
    if not args.measure:
        return {}
    return measure_bench(workers(hw)[0], Path(args.tools) if args.tools else None)


def measure_bench(count: int, tools: Path | None = None, alone: Callable[..., dict] = measure_alone,
                  load: Callable[..., dict] = measure_load) -> dict:
    """dict(bench=..., encoder=backend) of this device, or dict(bench=dict(error=...)) when it is not measured"""
    first = alone(tools)
    if 'error' in first:
        print('encoder speed: %s' % first['error'], file=sys.stderr)
        return dict(bench=dict(error=first['error']))
    ref = BENCH_REF[first['backend']]
    print('encoder: %s' % first['detail'], file=sys.stderr)
    print('one process alone: %.2f s (i9-9980XE %s: %.2f s)' % (first['alone_s'], first['backend'], ref['alone']),
          file=sys.stderr)
    bench = dict(first)
    under = load(count, tools)
    if 'error' in under:
        print('all workers at once: %s' % under['error'], file=sys.stderr)
        bench['load_error'] = under['error']
    else:
        bench.update(under)
        print('%d processes at once: %.2f s each (i9-9980XE %s: %d x %.2f s)' % (
            under['count'], under['load_s'], first['backend'], ref['count'], ref['load']), file=sys.stderr)
    bench.update(bench_ratios(bench), reference=dict(ref, device='i9-9980XE'))
    return dict(bench=bench, encoder=first['backend'])


def cmd_hardware(args: argparse.Namespace) -> int:
    """this device as JSON"""
    hw = hardware(args.core_speed, args.name)
    hw.update(measured_speed(args, hw))
    text = json.dumps(hw, indent=1, ensure_ascii=False)
    if args.out:
        write_json(Path(args.out), hw)
    print(text)
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    """estimates and advice"""
    if args.hw:
        here = load_json(Path(args.hw))
    else:
        here = hardware(args.core_speed)
        here.update(measured_speed(args, here))
    other = load_json(Path(args.other)) if args.other else None
    result = plan(here, other)
    print(json.dumps(result, indent=1, ensure_ascii=False) if args.json else '\n'.join(render_plan(result)))
    return 0


def cmd_place(args: argparse.Namespace) -> int:
    """where to build for a device (proposal, the player chooses)"""
    copy_mb_s, free_mb = args.copy_mb_s, args.device_free_mb
    if args.quickcheck:
        check = load_json(Path(args.quickcheck))
        device = dict(check.get('hardware') or {}, name=check.get('host'))
        copy_mb_s = copy_mb_s or check.get('copy_mb_s')
        free_mb = free_mb if free_mb is not None else check.get('free_mb')
    else:
        device = load_json(Path(args.device))
    if args.hw:
        here = load_json(Path(args.hw))
    else:
        here = hardware()
        here.update(measured_speed(args, here))
    result = place(device, here, copy_mb_s, args.inputs, free_mb)
    print(json.dumps(result, indent=1, ensure_ascii=False) if args.json else '\n'.join(render_place(result)))
    return 0


def cmd_build(args: argparse.Namespace) -> int:
    """build export / import"""
    if args.action == 'export':
        code, lines = build_export(Path(args.game), Path(args.out))
    else:
        game = Path(args.game) if args.game else find_game()
        if game is None:
            print('no game folder found: give --game')
            return 2
        code, lines = build_import(Path(args.folder), game, args.apply, move=args.move, partial=args.partial)
    print('\n'.join(lines))
    return code


def _speed_args(sub: argparse.ArgumentParser) -> None:
    """--measure / --tools of hardware and plan"""
    sub.add_argument('--measure', action='store_true',
                     help='measure the encoder speed (native or numpy, whichever loads), alone and with all workers at '
                          'once (numpy ~%d s, native ~2 s on the i9-9980XE)' % int(
                              (BENCH_RUNS + 2) * BENCH_REF['numpy']['alone'] + 1))
    sub.add_argument('--tools', help='tools/ folder of the installer tree with mul_audio_nch.py (default: next to scripts/)')


def parser() -> argparse.ArgumentParser:
    """the command line"""
    ap = argparse.ArgumentParser(prog='tru_platform.py', description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--selftest', action='store_true', help='synthetic prefixes, registry and game folders')
    sub = ap.add_subparsers(dest='command')
    check = sub.add_parser('check')
    _device_args(check)
    check.add_argument('--json', action='store_true')
    check.add_argument('--lang', help='%s (default: the system language)' % ', '.join(tru_setup.LANGUAGES))
    settings = sub.add_parser('settings')
    settings_sub = settings.add_subparsers(dest='action', required=True)
    export = settings_sub.add_parser('export')
    _device_args(export)
    export.add_argument('--out', required=True)
    export.add_argument('--parts', help=PARTS_HELP)
    imp = settings_sub.add_parser('import')
    imp.add_argument('profile')
    _device_args(imp)
    imp.add_argument('--parts', help=PARTS_HELP)
    imp.add_argument('--reg-out', help='Proton: where to write the .reg file (default: next to the profile)')
    imp.add_argument('--apply', action='store_true')
    hw = sub.add_parser('hardware')
    hw.add_argument('--out')
    hw.add_argument('--name')
    hw.add_argument('--core-speed', type=float, help='speed of one core against the i9-9980XE (1.0), if measured')
    _speed_args(hw)
    pl = sub.add_parser('plan')
    pl.add_argument('--hw', help='hardware JSON of this device (default: measured now)')
    pl.add_argument('--other', help='hardware JSON of a second device')
    pl.add_argument('--core-speed', type=float)
    _speed_args(pl)
    pl.add_argument('--json', action='store_true')
    pc = sub.add_parser('place', help='where to build for a device: the device, this PC + copy, or mixed')
    source = pc.add_mutually_exclusive_group(required=True)
    source.add_argument('--device', help='hardware JSON of the device (hardware --measure there)')
    source.add_argument('--quickcheck', help='result JSON of tru_remote.py quickcheck: the device, its copy speed and '
                                             'free space')
    pc.add_argument('--hw', help='hardware JSON of this PC (default: measured now)')
    pc.add_argument('--copy-mb-s', type=float, help='measured copy speed PC -> device in MB/s (QuickCheck); without it '
                                                    'no copy option is proposed')
    pc.add_argument('--inputs', choices=INPUT_PLACES, default='pc', help='where the Xbox files are (default: pc)')
    pc.add_argument('--device-free-mb', type=float, help='free space on the device (MB), for the space warning')
    _speed_args(pc)
    pc.add_argument('--json', action='store_true')
    build = sub.add_parser('build')
    build_sub = build.add_subparsers(dest='action', required=True)
    bex = build_sub.add_parser('export')
    bex.add_argument('--game', required=True)
    bex.add_argument('--out', required=True)
    bim = build_sub.add_parser('import')
    bim.add_argument('folder')
    bim.add_argument('--game')
    bim.add_argument('--apply', action='store_true')
    bim.add_argument('--partial', action='store_true', help='files the game folder has already with the right md5 may '
                                                            'miss in the export')
    bim.add_argument('--move', action='store_true', help='with --apply: move the files out of the export (same drive: no '
                                                         'second write); the export is used up')
    return ap


PARTS_HELP = ('graphics,language,gamepad (the default); add adapter to carry AdapterID / AdapterIdentifier, which '
              'name the graphics adapter of the device they come from')


def _device_args(cmd: argparse.ArgumentParser) -> None:
    """--game and --prefix"""
    cmd.add_argument('--game', help='game folder (default: the first one found)')
    cmd.add_argument('--prefix', help='Proton: compatdata/8140 (or its pfx); switches to the Proton view')


COMMANDS = {'check': cmd_check, 'hardware': cmd_hardware, 'plan': cmd_plan, 'place': cmd_place, 'build': cmd_build}


def main(argv: list[str] | None = None) -> int:
    """command line entry"""
    args = parser().parse_args(argv)
    if args.selftest:
        import tru_platform_selftest
        return tru_platform_selftest.run()
    if args.command == 'settings':
        return cmd_settings_export(args) if args.action == 'export' else cmd_settings_import(args)
    if args.command not in COMMANDS:
        parser().print_help()
        return 2
    try:
        return COMMANDS[args.command](args)
    except ValueError as exc:
        print('error: %s' % exc)
        return 2


if __name__ == '__main__':
    sys.exit(main())
