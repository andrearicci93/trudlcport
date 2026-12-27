#!/usr/bin/env python3
"""Setup check of the DLC port: what is on this machine, before and after an install. Read only, standard library only.

What it reports (text in one of LANGUAGES, or JSON with a stable schema):
  game        Steam libraries (Windows registry + libraryfolders.vdf; Linux ~/.local/share/Steam, ~/.steam/steam,
              Flatpak, SD card libraries under /run/media; appmanifest_8140.acf) and GOG (registry id 1900745791,
              Heroic). On Linux the Proton prefix (steamapps/compatdata/8140/pfx). macOS has no game: it only builds,
              with --game pointing at a copy of the game files. Discovery is tru_find.py's; this module adds SD cards.
  stages      tru.exe and every tru.exe.* backup against docs/data/exe_hash_list.tsv (upstream chain) and
              docs/data/exe_hash_list_known.tsv (further measured exes: Steamless without --realign, kit exes, fork
              exes); the install record trudlcport_install.json (build, files ok / missing / changed); the kit (exe
              stage of the kit against the exe in the folder: an exe NEWER than the kit is reported as newer).
  running     tru.exe running from the game folder (Windows: process list + full image path; Linux / Proton:
              /proc/*/cmdline). close_process() closes it only after a question (Windows WM_CLOSE to its windows,
              Linux SIGTERM), waits up to 15 s and forces only after a second question. In test mode (selftest or
              TRU_SETUP_TEST_MODE=1) it refuses every process this module did not start itself.
  dlc         pack10.000 / pack11.000 (+ pack1 / pack2 / credits) in a plain folder or in the Xenia layout
              (content/<profile>/534307EC/00000002/...), size and md5 against the known files, unpacked or still in the
              Xbox 360 packages (tru_packages.py); EmuDeck's Xenia
              content folder (<romsPath>/xbox360/content, romsPath from ~/.config/EmuDeck/settings.sh) is offered.
  environment Python, venv, tkinter, the installer modules (bsdiff4, numpy), ffmpeg with the XMA decoders, free space,
              what a build here converts with (native C library, numpy = same bytes, slower, or none).
  extras      installed (install record) and available (extras/*/extra.json) with category; cheats only with
              --allow-cheats.

  python -I scripts/tru_setup.py check [--game G] [--dlc D] [--kit K] [--json] [--lang en|de|it|fr|es] [--quick] [--no-exe]
         verdict: NOT READY (a problem the player must solve: game, DLC files, ffmpeg with XMA when the kit converts
         audio, no way to the kit's tru.exe without --no-exe, ...), READY AFTER SETUP (only installer modules missing,
         which the launcher install.bat / install.sh sets up itself) or READY (a build can run here now); exit 0 unless
         NOT READY
  python -I scripts/tru_setup.py games | processes [--game G] [--json]
  python -I scripts/tru_setup.py build-copy --game G --dlc D --kit K --out O [--link-mode auto|hardlink|symlink|copy]
         [--dry-run] [-- <more install_dlc.py options>]
         build the port for another machine: the game folder is only read; O gets a copy of tru.exe (+ backups),
         links to the archives and to the Steam original under another name (by md5, with its Steamless output),
         install_dlc.py installs into O, and O/COPY_TO_GAME.txt lists what to copy into the game folder.
  python -I scripts/tru_setup.py --selftest     synthetic Windows / Linux / Flatpak / SD card / GOG / Xenia trees,
                                                hash lists, install record, extras, a dummy process (no game data)

JSON (check --json), schema "tru_setup/1": {schema, time, platform{system, machine, steam_deck}, environment{python,
executable, venv, tkinter, modules{name: [have, pinned]}, ffmpeg{path, version, xma}, platform_key: windows|steamos|linux|macos}, games[{path, store, library,
appid, proton_prefix, sd_card}], game (chosen path or null), stages{exe{name, md5, kind, stage, stage_no, label,
status}, backups[exe...], record{build, time, files, ok, missing, changed, hashed, extras[]} or null, kit{path, build,
exe_md5, exe_stage, relation} or null, exe_way{kind: same|source|gog|migrate|null, tru_exe, source, steps[], how:
catalogue|patch|null, profile, problem, msg{code, args} or null} or null}, running[{pid, name, path, under_game}],
dlc{folder, layout, required_ok, files{name: {path, size, md5, state, packed}} (packed: path is the package the file is in),
packed[packages the install takes files from], unpack{names, gb, place, free_gb, places[{path, free_gb}]} or null,
bad[{path, state, why}] (packages that cannot be used)} or null, extras{available[{id, title, category, default, installed}],
cheats_hidden}, free_gb{game, out}, problems[{code, args, text, parts}], notes[{code, args, text, parts}], ready (no
problem: nothing the player must solve blocks an install), launcher_sets_up[module names this Python lacks], build_ready
(ready and no module missing: a build can run with this Python now), no_exe (checked for an install with --no-exe),
library (the native library a release has while none works here: name, version, size, source; else null)}.
parts is null or the arguments of the translated text (an argument may be a text {key, args, text}: finding_text()).
New keys may be added; existing keys keep their meaning.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Iterable

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import tru_find  # noqa: E402  (scripts/ of this checkout)
import tru_native  # noqa: E402
import tru_packages  # noqa: E402
import tru_tools  # noqa: E402

SCHEMA = 'tru_setup/1'
APP_ID = '8140'
GOG_ID = '1900745791'
XENIA_TITLE = '534307EC'
XENIA_CONTENT_TYPE = '00000002'
XENIA_TU_TYPE = '000B0000'                      # Xenia's content type of a title update (kInstaller)
PROTON_LAUNCH_OPTION = 'WINEDLLOVERRIDES="binkw32=n,b" %command%'
FLATPAK_STEAM = 'com.valvesoftware.Steam'
RECORD = 'trudlcport_install.json'
HASH_LIST = REPO / 'docs' / 'data' / 'exe_hash_list.tsv'
HASH_LIST_KNOWN = REPO / 'docs' / 'data' / 'exe_hash_list_known.tsv'
LANG_DIR = HERE / 'lang'
LANGUAGES = ('en', 'de', 'it', 'fr', 'es')
DECIMAL_COMMA = ('de', 'it', 'fr', 'es')
FREE_GB_NEEDED = 6.0
CLOSE_WAIT_S = 15.0
MEDIA_ROOTS = ('/run/media', '/media')
GAME_ARCHIVES = re.compile(r'^(bigfile|patch)\.\d{3}$', re.IGNORECASE)
EXE_COPY_NAMES = ('tru.exe', 'tru.exe.unpacked.exe', 'tru.exe.steam_original', 'tru.exe.steam_original.unpacked.exe',
                  'tru.exe.steamless_original', 'ModLoader.asi', 'binkw32.dll')
OWN_EXE = 'tru.exe.unpacked.exe'                # the name the player's own exe gets on another device
DLC_REFERENCE = tru_packages.REFERENCE          # size and md5 of the Xbox 360 files
DLC_REQUIRED = ('pack10.000', 'pack11.000')
DLC_GOOD = ('ok', 'found', 'version')           # states of a file an install can start with ('version': tru_packages)
TITLE_UPDATE = tru_packages.TITLE_UPDATE
ORIGINAL_KINDS = ('steam_original', 'gog_original', 'steamless', 'steamless_norealign')


# ------------------------------------------------------------------ texts
class Texts:
    """window and report texts of one language (scripts/lang/tru_setup.<code>.json); a missing key falls back to
    English, then to the key itself"""

    def __init__(self, code: str = 'en', folder: Path = LANG_DIR) -> None:
        """load the language (English when there is no file for code)"""
        self.folder = folder
        self.code = code if code in self.available() else 'en'
        self.english = self._load('en')
        self.table = self.english if self.code == 'en' else self._load(self.code)
        self.missing: set[str] = set()

    def available(self) -> list[str]:
        """language codes with a file, in the order of LANGUAGES, then the others"""
        found = sorted(p.name.split('.')[1] for p in self.folder.glob('tru_setup.*.json'))
        return [c for c in LANGUAGES if c in found] + [c for c in found if c not in LANGUAGES]

    def _load(self, code: str) -> dict:
        """the JSON of one language file ({} when it is missing or broken)"""
        path = self.folder / ('tru_setup.%s.json' % code)
        try:
            return json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return {}

    def meta(self, name: str, default: str = '') -> str:
        """a value of the language header (name, code, flag)"""
        return str(self.table.get(name, default))

    def has(self, key: str) -> bool:
        """True when this language or English has the key"""
        return key in self.table.get('texts', {}) or key in self.english.get('texts', {})

    def get(self, key: str, *args: object) -> str:
        """the text of key with {0}, {1} ... filled in"""
        texts = self.table.get('texts', {})
        text = texts.get(key)
        if text is None:
            self.missing.add(key)
            text = self.english.get('texts', {}).get(key, key)
        try:
            return text.format(*args)
        except (IndexError, KeyError, ValueError):
            return text


# ------------------------------------------------------------------ data classes
@dataclass
class Game:
    """one game folder found on this machine"""
    path: str
    store: str
    library: str | None = None
    appid: str | None = None
    proton_prefix: str | None = None
    sd_card: bool = False
    prefix_from: str | None = None              # 'library' (next to the game) or 'steam_root' (the fallback)
    prefixes: list = field(default_factory=list)  # every prefix found, Steam's last used first (tru_find.proton_prefixes)


@dataclass
class ExeInfo:
    """what one exe file is, by its md5"""
    name: str
    md5: str
    kind: str = 'unknown'
    stage: str = ''
    stage_no: int | None = None
    label: str = ''
    status: str = ''


@dataclass
class Proc:
    """a running process"""
    pid: int
    name: str
    path: str
    under_game: bool = False


@dataclass
class Finding:
    """a problem or a note: a stable code, its arguments and the English text; parts (when set) = the arguments for a
    translated text, where an argument may itself be a text {key, args, text} (see finding_text)"""
    code: str
    args: list = field(default_factory=list)
    text: str = ''
    parts: list | None = None


# ------------------------------------------------------------------ helpers
def md5_file(path: Path) -> str:
    """md5 of a file in 1 MiB blocks"""
    digest = hashlib.md5()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def read_text(path: Path) -> str:
    """the text of a file, '' when it cannot be read"""
    try:
        return Path(path).read_text(encoding='utf-8', errors='replace')
    except OSError:
        return ''


def is_under(path: str, folder: str) -> bool:
    """True when path lies in folder (case-insensitive, either slash)"""
    if not path or not folder:
        return False
    norm_path = path.replace('\\', '/').rstrip('/').casefold()
    norm_folder = folder.replace('\\', '/').rstrip('/').casefold()
    return norm_path == norm_folder or norm_path.startswith(norm_folder + '/')


def free_gb(path: str | None) -> float | None:
    """free space in GB on the drive of path (None when unknown)"""
    if not path:
        return None
    try:
        return round(shutil.disk_usage(path).free / 1e9, 1)
    except OSError:
        return None


# ------------------------------------------------------------------ game discovery
def sd_mounts(media_roots: Iterable[str] = MEDIA_ROOTS) -> list[Path]:
    """mounted cards and drives that hold a Steam library or an EmuDeck folder: /run/media/<label> (SteamOS before
    3.5, now a link), /run/media/<user>/<label or uuid> (SteamOS 3.5+ and desktop Linux), /media/<user>/<label>"""
    found: list[Path] = []
    for root in media_roots:
        base = Path(root)
        if not base.is_dir():
            continue
        for level1 in _subdirs(base):
            candidates = [level1] if _holds_library(level1) else _subdirs(level1)
            found += [m for m in candidates if _holds_library(m) and m not in found]
    unique: dict[str, Path] = {}
    for mount in found:                          # /run/media/mmcblk0p1 is a link to /run/media/deck/<label> on 3.5+
        unique.setdefault(os.path.realpath(mount), mount)
    return list(unique.values())


def _subdirs(folder: Path) -> list[Path]:
    """the folders in folder, sorted ([] when it cannot be read)"""
    try:
        return sorted(p for p in folder.iterdir() if p.is_dir())
    except OSError:
        return []


def _holds_library(mount: Path) -> bool:
    """True when a mount holds a Steam library or an EmuDeck folder"""
    return any((mount / name).is_dir() for name in ('steamapps', 'SteamLibrary', 'Emulation'))


def steam_roots(home: str | None = None, os_name: str = os.name, mounts: Iterable[Path] = ()) -> list[str]:
    """Steam folders: tru_find's (registry / default folders / Flatpak / Snap) plus the SD card libraries"""
    roots = list(tru_find.steam_roots(home, os_name))
    for mount in mounts:
        for lib in (mount, mount / 'SteamLibrary'):
            if (lib / 'steamapps').is_dir() and str(lib) not in roots:
                roots.append(str(lib))
    return roots


def gog_registry_path() -> str | None:
    """install folder of the GOG game from the registry (id 1900745791), Windows only"""
    if os.name != 'nt':
        return None
    import winreg
    for sub in ('SOFTWARE\\WOW6432Node\\GOG.com\\Games\\' + GOG_ID, 'SOFTWARE\\GOG.com\\Games\\' + GOG_ID):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub) as key:
                return str(winreg.QueryValueEx(key, 'path')[0])
        except OSError:
            continue
    return None


def find_games(home: str | None = None, os_name: str = os.name, mounts: Iterable[Path] | None = None,
               extra_roots: Iterable[str] = ()) -> list[Game]:
    """every game folder found (Steam libraries incl. SD cards, GOG); macOS finds none (it only builds)"""
    if sys.platform == 'darwin' and os_name != 'nt' and home is None:
        return []
    mount_list = list(sd_mounts() if mounts is None and os_name != 'nt' else (mounts or []))
    roots = steam_roots(home, os_name, mount_list) + [r for r in extra_roots]
    raw = tru_find.steam_games(roots) + tru_find.gog_games(home, os_name)
    gog = gog_registry_path() if os_name == 'nt' and home is None else None
    if gog and tru_find.is_game(gog):
        raw.append(dict(path=os.path.realpath(gog), store='gog', library=None, appid=None, proton_prefix=None))
    out: list[Game] = []
    seen: set[str] = set()
    for item in raw:
        key = os.path.normcase(item['path'])
        if key in seen:
            continue
        seen.add(key)
        on_card = any(is_under(item['path'], str(m)) for m in mount_list)
        found = tru_find.proton_prefixes(item, roots)
        prefix, prefix_from = proton_prefix(item, found)
        out.append(Game(item['path'], item['store'], item.get('library'), item.get('appid'), prefix, on_card,
                        prefix_from, found))
    return out


def proton_prefix(item: dict, found: list[dict]) -> tuple[str | None, str | None]:
    """the Proton prefix of a Steam game: of steamapps/compatdata/<appid>/pfx next to the game ('library') and the
    same folder under each Steam root ('steam_root'), the one Steam used (or made) last. Measured 21.12.2026 on a Steam
    Machine: after moving the game from the internal drive to an SD card the old prefix moved with it, but Steam started
    the game with a new prefix under the Steam root (made 3 min after the move)"""
    if found:
        return found[0]['path'], found[0]['origin']
    if item.get('proton_prefix'):
        return item['proton_prefix'], 'library'
    return None, None


def prefix_findings(game: Game | None) -> list[Finding]:
    """two prefixes of one game (after a move to another library): which one Steam uses, what the player meets"""
    if game is None or len(game.prefixes) < 2:
        return []
    used, other = game.prefixes[0], game.prefixes[1]
    return [_finding('prefix_two', used['path'], other['path'], save_count(other['path']), save_count(used['path']))]


SAVE_FOLDER = ('drive_c', 'users', 'steamuser', 'Documents', 'Eidos', 'Tomb Raider - Underworld')


def save_count(pfx: str) -> int:
    """TRU save files (*.TRUSave) in the prefix's save folder"""
    folder = Path(pfx).joinpath(*SAVE_FOLDER)
    try:
        return sum(1 for p in folder.iterdir() if p.suffix.lower() == '.trusave')
    except OSError:
        return 0


def flatpak_steam(home: str | None = None) -> bool:
    """Steam installed as a Flatpak (its folder under ~/.var/app)"""
    return (Path(home or Path.home()) / '.var' / 'app' / FLATPAK_STEAM / '.local' / 'share' / 'Steam').is_dir()


# ------------------------------------------------------------------ exe stages
class ExeHashes:
    """the exe md5 lists: the upstream chain list and the list of further measured exes"""

    BUILTIN = {
        'b36da327a320eab8b5c8464b27685840': ('steam_original', 'input', 'Steam original v1.1 (SteamStub)'),
        '76b4da2fd9178299065bb83412f324ef': ('gog_original', 'input', 'GOG original (used as it is)'),
        '56d1ce2dffa62f16354063da2df44d5a': ('steamless', '0 vanilla', 'Steamless output of the Steam exe'),
    }

    def __init__(self, main: Path = HASH_LIST, known: Path = HASH_LIST_KNOWN) -> None:
        """read both lists (a missing list counts as empty)"""
        self.rows: dict[str, list[tuple[str, str, str, str]]] = {}
        self._read_main(read_text(main))
        self._read_known(read_text(known))

    def _add(self, md5: str, kind: str, stage: str, label: str, status: str) -> None:
        """one row (an md5 may have several: two branches can make the same bytes)"""
        self.rows.setdefault(md5.lower(), []).append((kind, stage, label, status))

    def _read_main(self, text: str) -> None:
        """docs/data/exe_hash_list.tsv: stage rows and mask rows (the input rows are built in)"""
        for line in text.splitlines()[1:]:
            cols = line.split('\t')
            if len(cols) < 2 or len(cols[0]) != 32:
                continue
            if cols[1] == 'mask':
                note = cols[6] if len(cols) > 6 else ''
                self._add(cols[0], 'mask', 'mask', 'mask variant of %s (%s)' % (cols[5][:8], note), 'list')
            elif cols[1] != 'input':
                self._add(cols[0], 'stage', cols[1], 'chain stage %s' % cols[1], 'list')

    def _read_known(self, text: str) -> None:
        """docs/data/exe_hash_list_known.tsv: md5, kind, stage, label, source, status"""
        for line in text.splitlines()[1:]:
            cols = line.split('\t')
            if len(cols) >= 6 and len(cols[0]) == 32:
                self._add(cols[0], cols[1], cols[2], cols[3], cols[5])

    def classify(self, name: str, md5: str) -> ExeInfo:
        """kind, stage and label of an exe by its md5"""
        info = ExeInfo(name, md5)
        if md5 in self.BUILTIN:
            info.kind, info.stage, info.label = self.BUILTIN[md5]
            info.status = 'builtin'
            info.stage_no = 0 if info.kind == 'steamless' else None
            return info
        rows = self.rows.get(md5)
        if not rows:
            return info
        stage_rows = [r for r in rows if r[0] == 'stage'] or rows
        kind, stage, _label, status = stage_rows[0]
        info.kind, info.stage, info.status = kind, stage, status
        info.label = ' / '.join(dict.fromkeys(r[2] for r in rows))
        numbers = [int(r[1].split()[0]) for r in rows if r[1].split() and r[1].split()[0].isdigit()]
        info.stage_no = max(numbers) if numbers else None
        return info


def exe_files(game: Path) -> list[Path]:
    """tru.exe, its backups (tru.exe.*) and every other .exe of the game folder: a backup is found by its md5, not by
    its name (e.g. tru_steam_b36da327.exe = the Steam original); stages_report keeps another .exe only when an md5
    list knows it"""
    try:
        names = sorted(p for p in game.iterdir() if p.is_file() and (p.name.lower().startswith('tru.exe')
                                                                     or p.name.lower().endswith('.exe')))
    except OSError:
        return []
    return sorted(names, key=lambda p: (p.name.lower() != 'tru.exe', p.name.lower()))


def _exe_migrate():
    """tools/exe_migrate.py of this checkout (None when it is not there)"""
    tools = str(REPO / 'tools')
    if tools not in sys.path:
        sys.path.insert(0, tools)
    try:
        import exe_migrate
    except ImportError:
        return None
    return exe_migrate


def newest_stage_md5(graph) -> str | None:
    """md5 of the highest chain stage of the hash list (newest row when that stage has several md5)"""
    numbered = [e for e in graph.edges if e.stage.split() and e.stage.split()[0].isdigit()]
    if not numbered:
        return None
    return max(numbered, key=lambda e: (int(e.stage.split()[0]), e.date)).dst


def migration_report(infos: list[ExeInfo], kit_md5: str | None) -> dict | None:
    """migration steps (tools/exe_migrate.py) from a chain-stage exe of the folder (tru.exe first, then the backups) to
    the kit exe, or to the newest chain stage without a kit: the first plan that can run here, else the plan of
    tru.exe with its reason; None when no exe of the folder is a chain stage"""
    module = _exe_migrate()
    stages = [i for i in infos if i.kind == 'stage']
    if module is None or not stages:
        return None
    graph = module.load_graph(str(HASH_LIST), str(REPO))
    target = kit_md5 or newest_stage_md5(graph)
    if not target:
        return None
    first = None
    for info in stages:
        plan = module.plan(graph, info.md5, target)
        entry = dict(source=info.name, source_md5=info.md5, source_stage=info.stage, target=target,
                     target_label=plan['target_label'], target_from='kit' if kit_md5 else 'newest chain stage',
                     ready=plan['ready'], reason=plan['reason'], needs_clang=plan['needs_clang'],
                     clang=plan['clang'], steps=[s['stage'] for s in plan['steps']],
                     clang_stages=[s['stage'] for s in plan['steps'] if s.get('needs_clang')]
                     if plan['needs_clang'] and not plan['clang'] else [])
        if plan['ready']:
            return entry
        first = first or entry
    return first


def _installer():
    """scripts/install_dlc.py of this checkout as a module (its exe way and manifest reader; importing it runs no
    install)"""
    import install_dlc
    return install_dlc


def accepted_originals() -> list[str]:
    """md5 of the player's exes the port's tru.exe can be made from (Steamless output, GOG), best first; [] in a
    checkout without the exe catalogue"""
    module = _installer().exe_book()[0]
    return list(module.INPUTS) if module else []


def own_original(game: Path | None) -> Path | None:
    """the player's own exe the port's tru.exe is made from, found by its md5: in the game folder, else the copy an
    earlier run unlocked (tru_tools.unlocked_file); None = neither is here"""
    found: dict[str, Path] = {}
    for path in exe_files(game) if game else []:
        found.setdefault(md5_file(path), path)
    best = next((found[md5] for md5 in accepted_originals() if md5 in found), None)
    tools = _installer().tools_module()
    if best is None and tools and tools.unlocked_before():
        return tools.unlocked_file()
    return best


def keep_original(out: Path, game: Path, given: str | None = None) -> str | None:
    """the player's own exe into a finished build-copy folder as OWN_EXE, so that it goes to the device with the build: a
    later update there starts from it (Steamless is a Windows program). given: the file of --exe-source. None = it is
    there already, or there is none"""
    accepted = accepted_originals()
    if any(p.name.lower().startswith('tru.exe') and md5_file(p) in accepted for p in exe_files(out)):
        return None
    own = own_original(game)
    if own is None and given and Path(given).is_file() and md5_file(Path(given)) in accepted:
        own = Path(given)
    if own is None:
        return None
    _link_or_copy(own, out / OWN_EXE, 'copy')
    return 'copy %s (your own exe, for updates on the device)' % OWN_EXE


def raw_record(game: Path) -> dict | None:
    """the install record as written (None when missing or unreadable)"""
    try:
        record = json.loads((game / RECORD).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) else None


def default_kit() -> Path | None:
    """what the install is built by when no kit is named: the build plan of the repository when it has one, else a kit found near it"""
    plan = _installer().PLAN
    return Path(plan) if _installer().is_plan(plan) else next((Path(k) for k in tru_find.kits()), None)


def recipe_folder(kit: str | None = None) -> str:
    """what the install is built by: the kit named here, else default_kit(), else the folder where a kit is looked for first"""
    return kit or str(default_kit() or REPO / 'kit')


def recipe_there(folder: str) -> bool:
    """the folder holds a kit or the build plan"""
    return bool(folder) and os.path.isfile(_installer().recipe_head(folder))


def read_manifest(kit: Path) -> dict:
    """manifest.json of a kit, or the build plan of the repository in the same form, parsed once per state of the file (about 0.6 s, one
    check asks four times); callers only read it. OSError or ValueError when it is missing or damaged"""
    path = Path(_installer().recipe_head(str(kit)))
    stat = path.stat()
    return _parsed(str(path), stat.st_mtime_ns, stat.st_size)


@functools.lru_cache(maxsize=1)
def _parsed(path: str, _mtime: int, _size: int) -> dict:
    """the content of a kit or plan; time and size of its file are part of the key: a changed file is read again"""
    installer = _installer()
    if os.path.basename(path) != installer.PLAN_HEAD:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    try:
        return installer.repo_tool('install_plan').load(os.path.dirname(path))
    except (KeyError, RuntimeError) as exc:
        raise ValueError(str(exc)) from exc


def exe_way_report(game: Path, kit: Path | None, more: Iterable[str] = (), only: Iterable[str] | None = None,
                   dlc: Path | None = None) -> dict | None:
    """the way install_dlc.py would get the kit's tru.exe here (install_dlc.exe_way: the same candidates and order,
    the migration only planned, nothing run or written); more = install_dlc.py options (--exe-source, --no-exe-migrate,
    --clang, --dlc1-only: then pack11.000 may be missing in the folder dlc, and the way says what that means); None
    without a readable kit or without an exe in it. kind: same / source / gog / migrate / None (no way: problem holds
    install_dlc.py's message); source = the file it starts from; how = catalogue (made with the exe catalogue and recipe,
    profile) or patch (the kit's own exe patch)"""
    if kit is None:
        return None
    try:
        manifest = read_manifest(kit)
    except (OSError, ValueError):
        return None
    exe = manifest.get('exe') if isinstance(manifest, dict) else None
    if not exe or not (game / 'tru.exe').is_file():
        return None
    options = list(more)
    installer = _installer()
    pack11 = installer.PACK11_LATER                    # missing for a normal install: a finding of its own
    if '--dlc1-only' in options and dlc is not None:
        packages = tru_packages.search([str(dlc)], ['pack11.000']).take
        pack11 = tru_packages.ready(str(dlc), None, str(game), ['pack11.000']).get('pack11.000') or (
            pack11 if packages else None)
    way = installer.exe_way(str(game), exe, raw_record(game), option_value(options, '--exe-source'),
                            '--no-exe-migrate' in options, option_value(options, '--clang'), run=False,
                            say=lambda line: None, only=set(only) if only is not None else None, pack11=pack11)
    found = dict(kind=way['kind'], tru_exe=way['cur'], source=(way['info'] or {}).get('source') or way['file'],
                 steps=(way['info'] or {}).get('steps', []), how=way['how'], profile=way['profile'], problem=way['problem'],
                 msg=way.get('msg'), fetch=None)
    if way['kind'] is None and option_value(options, '--exe-source') is None:
        found.update(unlock_report(game, exe, options, only, pack11, installer))
    return found


def may_fetch(more: Iterable[str]) -> bool:
    """these install_dlc.py options allow it to download a missing tool"""
    options = list(more)
    return '--fetch-tools' in options and '--offline' not in options


def unlock_report(game: Path, exe: dict, options: list[str], only: Iterable[str] | None, pack11: str | None,
                  installer: object) -> dict:
    """the way of a game folder with only the Steam tru.exe when the install unlocks it itself (install_dlc.unlocked_way):
    kind 'steamless', source = the file, fetch = Steamless when it has to be downloaded; {} when it cannot"""
    if installer.exe_plan(exe, pack11)['code']:
        return {}
    original = tru_tools.steam_original(game, only)
    way = tru_tools.unlock_way(may_fetch(options)) if original else None
    if way is None:
        return {}
    return dict(kind='steamless', source=original.name, problem=None, msg=None, fetch=way['fetch'])


def option_value(options: list[str], name: str) -> str | None:
    """the value after an option (--name value or --name=value), None when it is not given"""
    for index, item in enumerate(options):
        if item.startswith(name + '='):
            return item[len(name) + 1:]
        if item == name and index + 1 < len(options):
            return options[index + 1]
    return None


def kit_builds_audio(kit: Path | None) -> bool | None:
    """True when the kit converts audio (an 'audio' part or language files: ffmpeg with XMA is needed), None without
    a readable kit"""
    if kit is None:
        return None
    try:
        manifest = read_manifest(kit)
    except (OSError, ValueError):
        return None
    if not isinstance(manifest, dict):
        return None
    return bool(manifest.get('lang_variants')) or any('audio' in (f.get('aux') or []) for f in manifest.get('files') or [])


def kit_relation(current: ExeInfo, kit_exe: ExeInfo | None) -> str:
    """same / original / newer / older / branch / unknown: the exe in the folder against the exe the kit makes"""
    if kit_exe is None:
        return 'unknown'
    if current.md5 == kit_exe.md5:
        return 'same'
    if current.kind in ORIGINAL_KINDS:
        return 'original'
    if current.stage_no is None or kit_exe.stage_no is None:
        return 'unknown'
    if current.stage_no > kit_exe.stage_no:
        return 'newer'
    if current.stage_no < kit_exe.stage_no:
        return 'older'
    return 'branch'


def read_kit(kit: Path | None, hashes: ExeHashes) -> dict | None:
    """build, exe md5 and exe stage of a kit (manifest.json)"""
    if kit is None:
        return None
    try:
        manifest = read_manifest(kit)
    except (OSError, ValueError):
        return None
    exe_md5 = (manifest.get('exe') or {}).get('md5')
    exe = hashes.classify('kit exe', exe_md5) if exe_md5 else None
    return dict(path=str(kit), plan=_installer().is_plan(str(kit)), build=manifest.get('build'), build_id=_installer().build_id(manifest),
                format=manifest.get('format'), exe_md5=exe_md5,
                exe_stage=exe.stage if exe else None, exe_stage_no=exe.stage_no if exe else None,
                files=len(manifest.get('files', [])), exe_info=exe)


def read_record(game: Path, hashed: bool = True) -> dict | None:
    """the install record of install_dlc.py with every listed file checked (md5 unless hashed=False)"""
    path = game / RECORD
    if not path.is_file():
        return None
    try:
        record = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        return dict(build=None, error='%s: %s' % (RECORD, exc))
    listed = [(game / 'mods' / rel, md5) for rel, md5 in (record.get('files') or {}).items()]
    listed += [(game / rel, md5) for rel, md5 in (record.get('extra') or {}).items()]
    for extra in (record.get('extras') or {}).values():
        listed += [(game / rel, md5) for rel, md5 in (extra.get('files') or {}).items()]
    counts = {'ok': 0, 'missing': 0, 'changed': 0}
    changed: list[str] = []
    for file_path, md5 in listed:
        if not file_path.is_file():
            counts['missing'] += 1
            changed.append('missing: %s' % file_path.relative_to(game).as_posix())
        elif hashed and md5_file(file_path) != md5:
            counts['changed'] += 1
            changed.append('changed: %s' % file_path.relative_to(game).as_posix())
        else:
            counts['ok'] += 1
    for name, extra in sorted((record.get('extras') or {}).items()):   # a build from another computer: not set here yet
        waiting = [row['name'] for row in extra.get('registry') or [] if row.get('pending')]
        counts['changed'] += len(waiting)
        changed += ['registry %s not set (extra %s)' % (value, name) for value in waiting]
    return dict(build=record.get('build'), build_id=record.get('build_id'), time=record.get('time'), files=len(listed), hashed=hashed,
                extras=sorted(record.get('extras') or {}), exe_md5=(record.get('extra') or {}).get('tru.exe'),
                problems=changed[:50], **counts)


def kit_installed(game: Path, kit: Path) -> bool | None:
    """the installed build is the result of this kit (install_dlc.record_is_kit: the same id; a record written before
    there were ids: the same name and every file by its content); None without a readable record"""
    path = game / RECORD
    record = raw_record(game)
    if not record or record.get('build') is None or not record.get('files'):
        return None
    if record.get('build_id'):
        return _installer().record_is_kit(str(game), record, read_manifest(kit))
    return _kit_installed_old(str(game), path.stat().st_mtime_ns, str(kit),
                              os.stat(_installer().recipe_head(str(kit))).st_mtime_ns)


@functools.lru_cache(maxsize=4)
def _kit_installed_old(game: str, _record_time: int, kit: str, _kit_time: int) -> bool:
    """kit_installed for a record without an id: it reads the packed files, so once per state of record and kit (whether
    the files are still the recorded ones is read_record's part)"""
    return _installer().record_is_kit(game, raw_record(Path(game)), read_manifest(Path(kit)))


# FREE_GB_NEEDED is a whole build: about 2.5 GB, its cache, the end credits and room to spare
SPACE_REST_GB = 1.0                             # an update beside its files: the end credits (0.3), tru.exe, room to spare
FILE_BYTES = 50 * 10**6                         # a file whose size the kit does not say (the biggest one has about as much)
SPOKEN_BYTES = 10 * 10**6                       # a language file that is not there (3 MB each on average)
LINK_DRIVES = ('ext2', 'ext3', 'ext4', 'btrfs', 'xfs', 'f2fs', 'zfs', 'overlay', 'tmpfs')


def space_needed(game: Path, kit: Path | None) -> float:
    """GB an install into this game folder should find free: FREE_GB_NEEDED for a whole build. With the port installed only the files
    that are not this kit's yet are built, the others are hard links: twice their size and SPACE_REST_GB. A file it cannot be sure
    about counts as built, and without a kit, an install record or hard links on the drive it is a whole build. It reads every
    installed file: only asked when there is less than FREE_GB_NEEDED"""
    record = raw_record(game) or {}
    have = record.get('files') or {}
    if not have or kit is None or not hard_links(game):
        return FREE_GB_NEEDED
    installer = _installer()
    try:
        manifest = read_manifest(kit)
        files = {f['rel']: f for f in manifest['files']}
        spoken = installer.language_list() if manifest.get('lang_variants') else {}
    except (OSError, ValueError, KeyError, TypeError):
        return FREE_GB_NEEDED
    encoded = set(record.get('audio_reencoded') or [])

    def built(rel: str) -> int:
        """the bytes this file adds: 0 when the install takes the one that is there (install_dlc.reuse_present, reuse_languages)"""
        path, f = str(game / 'mods' / rel), files.get(rel)
        size = (f.get('size') or FILE_BYTES) if f else SPOKEN_BYTES
        if not os.path.isfile(path):
            return size
        md5 = md5_file(Path(path))
        known = have.get(rel) == md5
        same = installer.installed_as(f, path, md5, known and rel in encoded) if f else known and installer.language_is(spoken[rel], path, md5)
        return 0 if same else max(size, os.path.getsize(path))
    amount = sum(installer.side_by_side(built, sorted(set(files) | set(spoken))))
    return min(FREE_GB_NEEDED, round(SPACE_REST_GB + 2 * amount / 1e9, 1))


def hard_links(folder: Path, proc_root: str = '/proc') -> bool:
    """the drive of the folder can give one file two names (NTFS, the Linux file systems; not exFAT or FAT); False when unknown"""
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        kernel32 = ctypes.WinDLL('kernel32')           # an own copy: argtypes here do not change those of others
        kernel32.GetVolumeInformationW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD, wintypes.LPDWORD, wintypes.LPDWORD,
                                                   wintypes.LPDWORD, wintypes.LPWSTR, wintypes.DWORD]
        flags, drive = wintypes.DWORD(), os.path.splitdrive(os.path.abspath(folder))[0] + '\\'
        return bool(kernel32.GetVolumeInformationW(drive, None, 0, None, None, ctypes.byref(flags), None, 0)) and bool(
            flags.value & 0x00400000)                  # FILE_SUPPORTS_HARD_LINKS
    try:
        table = (Path(proc_root) / 'mounts').read_text(encoding='utf-8', errors='replace')
    except OSError:
        return False
    return drive_type(os.path.realpath(folder), table) in LINK_DRIVES


def drive_type(place: str, mounts: str) -> str:
    """the file system a path lies on, from the text of the system's mount table ('' = none fits)"""
    rows = [line.split() for line in mounts.splitlines()]
    points = [(row[1].replace('\\040', ' '), row[2]) for row in rows if len(row) > 2]
    points = [(point, kind) for point, kind in points if (place + '/').startswith(point.rstrip('/') + '/')]
    return max(points, key=lambda row: len(row[0]))[1] if points else ''


def steam_restored(game: Path, record: dict | None, loader_code: str) -> list[str]:
    """the files Steam put back over an install of the port: tru.exe other than the recorded one, binkw32.dll the RAD
    original while ModLoader.asi is there (measured 21.12.2026 after "Move install folder" to another Steam library:
    tru.exe -> Steam original, binkw32.dll -> RAD original, mods/ and the record untouched; "Verify integrity of game
    files" very likely the same, not measured). [] without a record of the port or when nothing was put back"""
    if not record or record.get('build') is None:
        return []
    found = ['tru.exe'] if 'changed: tru.exe' in (record.get('problems') or []) else []
    if loader_code == 'rad_bink' and (game / 'ModLoader.asi').is_file():
        found.append('binkw32.dll')
    return found


def stages_report(game: Path, kit: Path | None, hashes: ExeHashes, hashed: bool = True) -> dict:
    """exe, backups (every exe of the folder an md5 list knows), migration steps, record and kit relation of one game
    folder"""
    infos = []
    for path in exe_files(game):
        info = hashes.classify(path.name, md5_file(path))
        if info.kind == 'unknown' and not path.name.lower().startswith('tru.exe'):
            continue                                   # a launcher or an uninstaller: not one of ours
        infos.append(info)
    current = next((i for i in infos if i.name.lower() == 'tru.exe'), None)
    kit_info = read_kit(kit, hashes)
    relation = kit_relation(current, kit_info['exe_info']) if current and kit_info else None
    if kit_info:
        kit_info.pop('exe_info')
        kit_info['relation'] = relation
        kit_info['installed'] = kit_installed(game, kit)
    ordered = ([current] if current else []) + [i for i in infos if i is not current]
    return dict(exe=asdict(current) if current else None,
                backups=[asdict(i) for i in infos if i is not current],
                migration=migration_report(ordered, kit_info.get('exe_md5') if kit_info else None),
                record=read_record(game, hashed), kit=kit_info)


# ------------------------------------------------------------------ running game
class RefusedError(RuntimeError):
    """a process the guard does not allow to be closed"""


class ProcessGuard:
    """who may be closed: in test mode only processes this module started itself (owned), otherwise only tru.exe
    running from the chosen game folder"""

    def __init__(self, test_mode: bool | None = None) -> None:
        """test_mode None = from TRU_SETUP_TEST_MODE"""
        env = os.environ.get('TRU_SETUP_TEST_MODE', '') == '1'
        self.test_mode = env if test_mode is None else test_mode
        self.owned: set[int] = set()

    def check(self, proc: Proc) -> None:
        """raise RefusedError unless proc may be closed"""
        if self.test_mode and proc.pid not in self.owned:
            raise RefusedError('test mode: PID %d was not started by this test' % proc.pid)
        if not self.test_mode and not (proc.under_game and proc.name.lower() == 'tru.exe'):
            raise RefusedError('PID %d is not tru.exe from the game folder' % proc.pid)


def list_processes(names: Iterable[str] = ('tru.exe',), game: str | None = None,
                   proc_root: str = '/proc') -> list[Proc]:
    """running processes whose image (Windows) or command line (Linux / Proton, macOS) is one of names"""
    wanted = {n.lower() for n in names}
    if os.name == 'nt' and proc_root == '/proc':
        found = _win_processes(wanted)
    elif sys.platform == 'darwin' and proc_root == '/proc':
        found = _ps_processes(wanted)
    else:
        found = _proc_processes(wanted, proc_root)
    for proc in found:
        proc.under_game = _runs_from(proc.path, game)
    return found


def _runs_from(path: str, game: str | None) -> bool:
    """True when the image path (or its Wine form Z:\\...) lies in the game folder"""
    if not game:
        return False
    return is_under(path, game) or is_under(_unix_path(path), game)


def _unix_path(path: str) -> str:
    """a Wine path Z:\\home\\... as /home/...; other paths unchanged"""
    if re.match(r'^[zZ]:[\\/]', path):
        return '/' + path[3:].replace('\\', '/')
    return path


def _proc_processes(wanted: set[str], proc_root: str) -> list[Proc]:
    """Linux / Proton: an argument of /proc/<pid>/cmdline whose file name is wanted"""
    out: list[Proc] = []
    root = Path(proc_root)
    if not root.is_dir():
        return out
    for entry in root.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            args = (entry / 'cmdline').read_bytes().split(b'\0')
        except OSError:
            continue
        for arg in args:
            text = arg.decode('utf-8', 'replace')
            base = re.split(r'[\\/]', text)[-1].lower()
            if base in wanted:
                out.append(Proc(int(entry.name), base, text))
                break
    return out


def _ps_processes(wanted: set[str]) -> list[Proc]:
    """macOS: ps -axo pid=,command= (CrossOver / Wine paths included)"""
    try:
        lines = subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True, encoding='utf-8',
                               errors='replace', timeout=20, check=False).stdout.splitlines()
    except (OSError, subprocess.SubprocessError):
        return []
    out: list[Proc] = []
    for line in lines:
        pid, _, command = line.strip().partition(' ')
        for part in re.split(r'\s+(?=[A-Za-z]:\\|/)', command):
            base = re.split(r'[\\/]', part.strip())[-1].lower()
            if pid.isdigit() and base in wanted:
                out.append(Proc(int(pid), base, part.strip()))
                break
    return out


def _win_processes(wanted: set[str]) -> list[Proc]:
    """Windows: the Toolhelp process list, the full image path through QueryFullProcessImageNameW"""
    import ctypes
    from ctypes import wintypes

    class ProcessEntry(ctypes.Structure):
        """PROCESSENTRY32W"""
        _fields_ = [('dwSize', wintypes.DWORD), ('cntUsage', wintypes.DWORD), ('th32ProcessID', wintypes.DWORD),
                    ('th32DefaultHeapID', ctypes.c_size_t), ('th32ModuleID', wintypes.DWORD),
                    ('cntThreads', wintypes.DWORD), ('th32ParentProcessID', wintypes.DWORD),
                    ('pcPriClassBase', ctypes.c_long), ('dwFlags', wintypes.DWORD),
                    ('szExeFile', ctypes.c_wchar * 260)]

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snapshot = kernel.CreateToolhelp32Snapshot(0x2, 0)
    if not snapshot or snapshot == wintypes.HANDLE(-1).value:
        return []
    out: list[Proc] = []
    entry = ProcessEntry()
    entry.dwSize = ctypes.sizeof(ProcessEntry)
    try:
        more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            if entry.szExeFile.lower() in wanted:
                pid = int(entry.th32ProcessID)
                out.append(Proc(pid, entry.szExeFile.lower(), _win_image_path(pid) or entry.szExeFile))
            more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    return out


def _win_image_path(pid: int) -> str | None:
    """full image path of pid (None without the right to ask)"""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    handle = kernel.OpenProcess(0x1000, False, pid)            # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        size = wintypes.DWORD(32768)
        buffer = ctypes.create_unicode_buffer(size.value)
        if kernel.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return buffer.value
        return None
    finally:
        kernel.CloseHandle(handle)


def _win_post_close(pid: int) -> int:
    """WM_CLOSE to the visible top-level windows of pid (all of its windows when none is visible); returns the count"""
    import ctypes
    from ctypes import wintypes
    user = ctypes.WinDLL('user32', use_last_error=True)
    visible: list[int] = []
    hidden: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def collect(hwnd: int, _param: int) -> bool:
        """EnumWindows callback: the windows of pid, visible ones apart"""
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid:
            (visible if user.IsWindowVisible(hwnd) else hidden).append(hwnd)
        return True

    user.EnumWindows(collect, 0)
    targets = visible or hidden
    for hwnd in targets:
        user.PostMessageW(hwnd, 0x0010, 0, 0)                  # WM_CLOSE
    return len(targets)


def _win_wait(pid: int, seconds: float) -> bool:
    """True when pid has ended within seconds"""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    handle = kernel.OpenProcess(0x00100000, False, pid)        # SYNCHRONIZE
    if not handle:
        return True
    try:
        return kernel.WaitForSingleObject(handle, int(seconds * 1000)) == 0
    finally:
        kernel.CloseHandle(handle)


def _win_terminate(pid: int) -> None:
    """TerminateProcess (only after the second question, see close_process)"""
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    handle = kernel.OpenProcess(0x0001, False, pid)            # PROCESS_TERMINATE
    if handle:
        kernel.TerminateProcess(handle, 1)
        kernel.CloseHandle(handle)


def _posix_ended(pid: int) -> bool:
    """True when pid has ended but its parent has not collected it yet (state Z in /proc/<pid>/stat)"""
    stat = read_text(Path('/proc/%d/stat' % pid))
    return stat.rpartition(')')[2].split()[:1] == ['Z']


def _posix_alive(pid: int) -> bool:
    """True while pid runs (signal 0 sends nothing)"""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return not _posix_ended(pid)


def _posix_wait(pid: int, seconds: float) -> bool:
    """True when pid has ended within seconds"""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if not _posix_alive(pid):
            return True
        time.sleep(0.2)
    return not _posix_alive(pid)


def close_process(proc: Proc, guard: ProcessGuard, ask: Callable[[str], bool],
                  wait_s: float = CLOSE_WAIT_S) -> str:
    """close the game after a question; force only after a second one. Returns kept / closed / killed / running.
    ask(question_key) gets 'Setup.CloseAsk' first and 'Setup.ForceAsk' second."""
    guard.check(proc)
    if not ask('Setup.CloseAsk'):
        return 'kept'
    if os.name == 'nt':
        _win_post_close(proc.pid)
        ended = _win_wait(proc.pid, wait_s)
    else:
        os.kill(proc.pid, signal.SIGTERM)
        ended = _posix_wait(proc.pid, wait_s)
    if ended:
        return 'closed'
    if not ask('Setup.ForceAsk'):
        return 'running'
    if os.name == 'nt':
        _win_terminate(proc.pid)
        ended = _win_wait(proc.pid, 5)
    else:
        os.kill(proc.pid, getattr(signal, 'SIGKILL', signal.SIGTERM))
        ended = _posix_wait(proc.pid, 5)
    return 'killed' if ended else 'running'


# ------------------------------------------------------------------ Xbox DLC
def emudeck_paths(home: str | None = None, mounts: Iterable[Path] = ()) -> list[Path]:
    """Xenia content folders of EmuDeck: <romsPath>/xbox360/content (romsPath from ~/.config/EmuDeck/settings.sh,
    default ~/Emulation/roms) and <card>/Emulation/roms/xbox360/content on every mounted card"""
    home_path = Path(home or Path.home())
    roms: list[Path] = []
    settings = read_text(home_path / '.config' / 'EmuDeck' / 'settings.sh')
    for name in ('romsPath', 'emulationPath'):
        match = re.search(r'^\s*%s=["\']?([^"\'\n]+)' % name, settings, re.M)
        if match:
            value = match.group(1).strip().replace('$HOME', str(home_path))
            value = str(home_path) + value[1:] if value.startswith('~') else value
            roms.append(Path(value) if name == 'romsPath' else Path(value) / 'roms')
    roms.append(home_path / 'Emulation' / 'roms')
    roms += [Path(m) / 'Emulation' / 'roms' for m in mounts]
    out: list[Path] = []
    for folder in roms:
        content = folder / 'xbox360' / 'content'
        if content.is_dir() and content not in out:
            out.append(content)
    return out


TU_NEAR_DEPTH = 2                                      # folders below a sibling of the DLC folder that are looked in


def title_update_places(dlc: Path) -> list[Path]:
    """every file named TitleUpdate.000 (case-insensitive) near the DLC folder, in this order: under the DLC folder
    (all depths, like the check), then the files of its parent folder and of each sibling folder down to
    TU_NEAR_DEPTH folders below it (sorted names)"""
    want = TITLE_UPDATE.casefold()
    out = [Path(p) for p in _walk_names(dlc, want, None)]
    parent = dlc.parent
    if parent == dlc or not parent.is_dir():
        return out
    out += [f for f in _files(parent) if f.name.casefold() == want]
    for sibling in _subdirs(parent):
        if os.path.normcase(str(sibling)) != os.path.normcase(str(dlc)):
            out += [Path(p) for p in _walk_names(sibling, want, TU_NEAR_DEPTH)]
    return out


def _walk_names(folder: Path, want: str, depth: int | None) -> list[str]:
    """paths of the files named want (casefolded) under folder, at most depth folders below it (None: all)"""
    out: list[str] = []
    top = len(Path(folder).parts)
    for dirpath, dirs, files in os.walk(folder):
        dirs.sort()
        if depth is not None and len(Path(dirpath).parts) - top >= depth:
            dirs[:] = []                                  # files here still count, folders below not
        out += [os.path.join(dirpath, f) for f in sorted(files) if f.casefold() == want]
    return out


def find_title_update(dlc: Path, reference: tuple[int | None, str | None] | None = None) -> dict:
    """the title update near the DLC folder (title_update_places): a find is taken only when it passes the check of
    the DLC row (input_state: size and md5 of the reference). Returns path (the first valid find or None), valid
    (all valid finds) and other ([path, state] of the finds that did not pass)"""
    reference = reference or DLC_REFERENCE[TITLE_UPDATE]
    valid: list[str] = []
    other: list[list[str]] = []
    for place in title_update_places(Path(dlc)):
        try:
            state = input_state(str(place), reference, True)['state']
        except OSError as exc:
            state = 'unreadable (%s)' % exc
        if state == 'ok':
            valid.append(str(place))
        else:
            other.append([str(place), state])
    return dict(path=valid[0] if valid else None, valid=valid, other=other)


def _files(folder: Path) -> list[Path]:
    """the files in folder, sorted ([] when it cannot be read)"""
    try:
        return sorted(p for p in folder.iterdir() if p.is_file())
    except OSError:
        return []


def input_state(path: str | None, reference: tuple[int | None, str | None], hashed: bool) -> dict:
    """path, size, md5 and state (ok, found, size, md5, missing) of one input file"""
    if path is None:
        return dict(path=None, size=None, md5=None, state='missing')
    size, md5 = reference
    have_size = os.path.getsize(path)
    have_md5 = md5_file(Path(path)) if hashed and md5 else None
    if size is not None and have_size != size:
        state = 'size'
    elif have_md5 is not None and have_md5 != md5:
        state = 'md5'
    else:
        state = 'ok' if have_md5 else 'found'              # 'found': not hashed, or no reference md5 known
    return dict(path=path, size=have_size, md5=have_md5, state=state)


def dlc_report(folder: Path | None, hashed: bool = True, tu: Path | None = None,
               content_roots: Iterable[Path] = (), game: Path | None = None) -> dict | None:
    """the Xbox files under folder with size / md5 state, unpacked or in an Xbox package (there every byte is checked too when
    hashed); required_ok when an install can start with pack10 and pack11. Nothing is written (keys: the module docstring)"""
    if folder is None:
        return None
    roots, update, home = list(content_roots), str(tu) if tu else None, str(game) if game else None
    found = tru_packages.ready(str(folder), update, home, DLC_REFERENCE, roots)
    files = {name: input_state(found.get(name), reference, hashed) for name, reference in DLC_REFERENCE.items()}
    missing = [name for name in DLC_REFERENCE if name not in found]
    packages = tru_packages.search(tru_packages.package_folders(str(folder), update, roots), missing) if missing else tru_packages.Search()
    for name in list(packages.take):
        files[name] = packed_state(packages, name, hashed)
    marker = ('%s/%s' % (XENIA_TITLE, XENIA_CONTENT_TYPE)).casefold()
    layout = 'xenia' if any(marker in (f['path'] or '').replace('\\', '/').casefold() for f in files.values()) else 'folder'
    return dict(folder=str(folder), layout=layout, required_ok=all(files[n]['state'] in DLC_GOOD for n in DLC_REQUIRED), files=files,
                packed=sorted({source.path for source in packages.take.values()}), unpack=unpack_report(packages, str(folder), home),
                bad=[dict(path=source.path, state=source.state, why=source.why) for source in packages.bad])


def packed_state(packages: tru_packages.Search, name: str, hashed: bool) -> dict:
    """input_state of a file in an Xbox package: 'version' = whole, but not the known one; a damaged package goes to
    packages.bad and the file counts as missing"""
    source = packages.take[name]
    size, md5 = source.files[name].size, None
    known = DLC_REFERENCE[name][0] in (None, size)
    if source.loose and not known:                     # no package that proves it is whole
        return dict(path=source.path, size=size, md5=None, state='size', packed=True, version=None)
    if hashed and not source.member:                   # in an archive: checked when the install takes it out
        try:
            row = tru_packages.copy_out(source, name, None)
        except (tru_packages.tru_stfs.Damaged, OSError) as exc:
            source.state, source.why = 'damaged', str(exc)
            packages.bad += [source] if source not in packages.bad else []
            del packages.take[name]
            return input_state(None, DLC_REFERENCE[name], hashed)
        md5, known = row['md5'], row['known']
    state = 'version' if not known else 'ok' if md5 and DLC_REFERENCE[name][1] else 'found'
    return dict(path=source.path, size=size, md5=md5, state=state, packed=True, version=None if known else source.text())


def unpack_report(packages: tru_packages.Search, folder: str, game: str | None) -> dict | None:
    """what the install takes out of the packages and where to (place None: no room anywhere); None when nothing"""
    if not packages.take:
        return None
    places = tru_packages.places(folder, game)
    place = tru_packages.room(places, packages.bytes())
    free = lambda path: round(tru_packages.free_bytes(path) / 1e9, 1)
    return dict(names=sorted(packages.take), gb=round(packages.bytes() / 1e9, 1), place=str(place) if place else None,
                free_gb=free(place) if place else None, places=[dict(path=str(p.parent), free_gb=free(p)) for p in places])


def kit_inputs(kit: Path | None) -> dict:
    """which Xbox files a kit needs: required (pack10 / pack11, the TU when a file is built from it: 'xdrm') and
    optional (the fallback needs: without them the port's own version of those parts is used)"""
    manifest: dict = {}
    if kit is not None:
        try:
            manifest = read_manifest(kit)
        except (OSError, ValueError):
            manifest = {}
    files = manifest.get('files') or []
    required = list(DLC_REQUIRED)
    if any('xdrm' in (f.get('aux') or []) or (f.get('fix') or {}).get('update') for f in files):
        required.append(TITLE_UPDATE)
    needs = {n for f in files for n in ((f.get('fallback') or {}).get('needs') or [])}
    return dict(required=required, optional=sorted(needs - set(required)))


# ------------------------------------------------------------------ environment and extras
def tk_state() -> str:
    """'yes' with the Tk version, or why not"""
    try:
        import tkinter
    except ImportError as exc:
        return 'no (%s)' % exc
    return 'yes (Tk %s)' % tkinter.TkVersion


def environment(ffmpeg_path: str | None = None) -> dict:
    """Python, venv, tkinter, installer modules, ffmpeg, what a build here converts with (native library or numpy)"""
    path, version, xma = tru_find.ffmpeg(ffmpeg_path)
    modules = {name: list(pair) for name, pair in tru_find.python_state()['modules'].items()}
    return dict(python=sys.version.split()[0], executable=sys.executable, venv=sys.prefix != sys.base_prefix,
                tkinter=tk_state(), modules=modules, ffmpeg=dict(path=path, version=version, xma=xma),
                native=tru_find.native_state(), platform_key=tru_find.platform_key())


def extras_report(record: dict | None, allow_cheats: bool = False, folder: Path = REPO / 'extras') -> dict:
    """available extras (extras/*/extra.json, of the repository's own only those this release offers) with category and
    default; installed ones from the record"""
    import tru_extras
    installed = set((record or {}).get('extras') or [])
    rows: list[dict] = []
    for manifest in sorted(folder.glob('*/extra.json')):
        try:
            data = json.loads(manifest.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            if not tru_extras.offered([dict(id=manifest.parent.name)], str(folder), installed): continue
            rows.append(dict(id=manifest.parent.name, title=manifest.parent.name, category='?', default='?',
                             installed=False, error='manifest unreadable'))
            continue
        if not tru_extras.offered([dict(id=data.get('id', manifest.parent.name))], str(folder), installed): continue
        default = str(data.get('default', 'off')).lower() in ('on', 'true', '1', 'yes')
        rows.append(dict(id=data.get('id', manifest.parent.name), title=data.get('title', manifest.parent.name),
                         category=data.get('category', '?'), default='on' if default else 'off',
                         installed=data.get('id', manifest.parent.name) in installed))
    hidden = [r for r in rows if r['category'] == 'cheat' and not allow_cheats]
    shown = [r for r in rows if r not in hidden]
    return dict(available=shown, cheats_hidden=len(hidden), installed=sorted(installed))


# ------------------------------------------------------------------ the whole check
_ENGLISH: list[Texts] = []


def _finding(code: str, *args: object, parts: list | None = None) -> Finding:
    """a Finding with its English text (the JSON carries it; the text output translates the code, with parts in place
    of args when given)"""
    if not _ENGLISH:
        _ENGLISH.append(Texts('en'))
    return Finding(code, list(args), _ENGLISH[0].get('Setup.Problem.' + code, *args), parts)


def finding_text(finding: dict, tr: Texts) -> str:
    """the text of a finding (report dict) in the language of tr: its parts translated when it has them, else args"""
    parts = finding.get('parts')
    args = [part_text(part, tr) for part in parts] if parts is not None else finding['args']
    return tr.get('Setup.Problem.' + finding['code'], *args)


def part_text(part: object, tr: Texts) -> str:
    """one argument of a finding: a text {key, args, text} in the language of tr (its English text when no language
    file has the key), anything else as it is"""
    if not isinstance(part, dict) or 'key' not in part:
        return str(part)
    if not tr.has(part['key']):
        return str(part.get('text', part['key']))
    return tr.get(part['key'], *[part_text(arg, tr) for arg in part.get('args') or []])


def exe_message_part(way: dict) -> object:
    """install_dlc.py's message when there is no way to the kit exe, as a translatable text (Setup.ExeMsg.<code>,
    md5 values and file names as they are); the English message itself when the way carries no code"""
    msg = way.get('msg')
    if not msg:
        return way['problem']
    return dict(key='Setup.ExeMsg.' + msg['code'], args=list(msg['args']), text=way['problem'])


# the other reasons of tools/exe_migrate.py plan() (code, its English text as a pattern); the arguments stay as they
# are (md5 values, stage labels, the step reasons of the hash list); a reason that matches none stays English
MIG_REASONS = (
    ('unknown', re.compile(r'^the input md5 (\S+) is not in the hash list$')),
    ('blocked', re.compile(r'^a path exists, but (\d+) step\(s\) cannot run from this checkout: (.*)$', re.S)),
    ('no_path', re.compile(r'^no path from (\S+) \((.*?)\) to (\S+) \((.*?)\): newer, on another branch, or not linked by '
                           r'input_md5$', re.S)),
)


def migration_reason_part(mig: dict) -> object:
    """why a migration cannot run here as a translatable text: clang missing (Setup.MigReason.clang), the input not in
    the hash list, steps that cannot run from this checkout, no path (Setup.MigReason.<code>); else the English reason"""
    if mig.get('clang_stages'):
        return dict(key='Setup.MigReason.clang', args=[', '.join(mig['clang_stages'])], text=mig['reason'])
    for code, pattern in MIG_REASONS:
        found = pattern.match(mig['reason'] or '')
        if found:
            return dict(key='Setup.MigReason.' + code, args=list(found.groups()), text=mig['reason'])
    return mig['reason']


def modloader_part(code: str) -> dict:
    """the ModLoader state of tru_find.modloader_state as a translatable text (Setup.ModLoader.<code>)"""
    return dict(key='Setup.ModLoader.' + code, args=[], text=tru_find.MODLOADER_TEXTS[code])


def yes_no_text(value: str, tr: Texts) -> str:
    """'yes (...)' / 'no (...)' of tk_state() with yes / no in the language of tr (the rest as it is)"""
    for word, key in (('yes', 'Setup.Yes'), ('no', 'Setup.No')):
        if value == word or value.startswith(word + ' '):
            return tr.get(key) + value[len(word):]
    return value


def check(game: str | None = None, dlc: str | None = None, kit: str | None = None, hashed: bool = True,
          allow_cheats: bool = False, ffmpeg_path: str | None = None, discover: bool = True,
          tu: str | None = None, no_exe: bool = False, more: Iterable[str] = ()) -> dict:
    """the full report (see the module docstring for the JSON schema); no_exe = the install runs with --no-exe (no
    exe way needed: only the DLC files); more =
    the install_dlc.py options the install will get, as far as they decide the exe way (exe_way_report)"""
    more = list(more)
    mounts = sd_mounts() if os.name != 'nt' else []
    games = find_games(mounts=mounts) if discover else []
    chosen = game or (games[0].path if games else None)
    problems: list[Finding] = []
    notes: list[Finding] = []
    if chosen and not tru_find.is_game(chosen):
        problems.append(_finding('not_game', chosen))
    if not chosen:
        problems.append(_finding('no_game'))
    kit_path = Path(kit) if kit else default_kit()
    hashes = ExeHashes()
    stages = stages_report(Path(chosen), kit_path, hashes, hashed) if chosen and tru_find.is_game(chosen) else None
    content_roots = emudeck_paths(mounts=mounts)
    dlc_folder = Path(dlc) if dlc else next(iter(content_roots), None)
    if stages:
        stages['exe_way'] = exe_way_report(Path(chosen), kit_path, more, dlc=dlc_folder)
        _stage_findings(stages, problems, notes)
        _exe_way_findings(stages['exe_way'], no_exe, problems, notes)
        have_loader, loader_code = tru_find.modloader_state(chosen)
        restored = steam_restored(Path(chosen), stages.get('record'), loader_code)
        if restored:                                   # first: the reason the window shows; installing again fixes it
            problems.insert(0, _finding('steam_restored', ', '.join(restored)))
        if not have_loader:                           # the install works, but the game does not load the DLC
            notes.append(_finding('modloader', tru_find.MODLOADER_TEXTS[loader_code],
                                  parts=[modloader_part(loader_code)]))
    running = [asdict(p) for p in list_processes(game=chosen)]
    for proc in running:
        (problems if proc['under_game'] else notes).append(_finding('running', proc['pid'], proc['path']))
    dlc_info = dlc_report(dlc_folder, hashed, Path(tu) if tu else None, content_roots, Path(chosen) if stages else None)
    needs = kit_inputs(kit_path)
    if '--dlc1-only' in more:                          # not needed for the DLC files; for tru.exe the exe way says it
        needs['required'].remove('pack11.000')
    if dlc_info is not None:
        dlc_info['needs'] = needs
    _dlc_findings(dlc_info, needs, problems, notes)
    _package_findings(dlc_info, needs, bool((stages or {}).get('record')), problems, notes)
    chosen_game = next((g for g in games if chosen and os.path.normcase(g.path) == os.path.normcase(chosen)), None)
    notes += prefix_findings(chosen_game)
    launch = proton_launch(chosen, games)
    if launch:                                         # a fallback: Proton 11 loads the proxy without it (measured)
        notes.append(_finding('proton_launch', launch))
    if os.name != 'nt' and flatpak_steam():
        notes += [_finding('flatpak_cards', str(m), FLATPAK_STEAM) for m in mounts]
    env = environment(ffmpeg_path)
    audio = bool(kit_builds_audio(kit_path))
    fetch = fetch_rows(env, (stages or {}).get('exe_way'), audio, no_exe, more, ffmpeg_path)
    library = None if env['native']['native'] else tru_native.release_row()
    _env_findings(env, problems, notes, audio, [r['name'] for r in fetch])
    notes += [_finding('fetch_tool', r['name'], r['version'], round(r['size'] / 1e6, 1), r['source']) for r in fetch]
    space = dict(game=free_gb(chosen), out=free_gb(tempfile.gettempdir()))
    if space['game'] is not None and space['game'] < FREE_GB_NEEDED:
        needed = space_needed(Path(chosen), kit_path) if stages and hashed else FREE_GB_NEEDED
        if space['game'] < needed:
            problems.append(_finding('low_space', space['game'], needed))
    record = (stages or {}).get('record')
    unpack = (dlc_info or {}).get('unpack')
    if unpack and unpack['place'] and not record and same_drive(chosen, unpack['place']) and \
            FREE_GB_NEEDED <= (space['game'] or 0) < FREE_GB_NEEDED + unpack['gb']:
        problems.append(_finding('low_space', space['game'], round(FREE_GB_NEEDED + unpack['gb'], 1)))
    setup = launcher_sets_up(env)
    return dict(schema=SCHEMA, time=time.strftime('%Y-%m-%dT%H:%M:%S'),
                platform=dict(system=platform.system(), machine=platform.machine(),
                              steam_deck=tru_find.is_steam_deck()),
                environment=env, games=[asdict(g) for g in games], game=chosen, stages=stages, running=running,
                dlc=dlc_info, extras=extras_report(record, allow_cheats), free_gb=space, proton_launch=launch,
                problems=[asdict(p) for p in problems], notes=[asdict(n) for n in notes], ready=not problems,
                launcher_sets_up=setup, build_ready=not problems and not setup, no_exe=no_exe, fetch=fetch, library=library)


def same_drive(game: str | None, place: str) -> bool:
    """the folder place (or the one it will be made in) is on the drive of the game folder"""
    try:
        return bool(game) and os.stat(game).st_dev == os.stat(os.path.dirname(place)).st_dev
    except OSError:
        return False


def fetch_rows(env: dict, way: dict | None, audio: bool, no_exe: bool, more: Iterable[str], ffmpeg_path: str | None) -> list[dict]:
    """the tools this install would download (tru_tools rows): ffmpeg when the kit converts audio and none here has the
    decoder (not when the player named one himself), Steamless when only it opens the way to the kit's tru.exe"""
    rows = []
    if audio and not env['ffmpeg']['xma'] and not ffmpeg_path and may_fetch(more):
        tool = tru_tools.tool_for(tru_tools.FFMPEG)
        rows += [tru_tools.tool_row(tool)] if tool else []
    if way and way.get('fetch') and not no_exe:
        rows.append(way['fetch'])
    return rows


def launcher_sets_up(env: dict) -> list[str]:
    """the installer modules this Python lacks: the launcher (install.bat / install.sh) sets them up in its own venv
    before it builds, so they do not make the check NOT READY, but a build with this Python cannot run yet"""
    return [name for name, (have, _pin) in env['modules'].items() if not have]


def verdict(report: dict) -> tuple[str, list[str]]:
    """the text key and its arguments of the verdict line (text output, window): NOT READY (a problem the player must
    solve), READY AFTER SETUP (only modules the launcher sets up are missing) or READY (a build can run here now)"""
    if not report['ready']:
        return 'Setup.Verdict.not_ready', []
    setup = report.get('launcher_sets_up') or []
    if setup:
        return 'Setup.Verdict.after_setup', [', '.join(setup)]
    return 'Setup.Verdict.ready', []


def proton_launch(chosen: str | None, games: list[Game], system: str | None = None) -> str | None:
    """the Steam launch option that makes Proton load ModLoader's binkw32.dll from the game folder: shown for a
    Steam game on Linux (the player copies it; nothing writes into Steam)"""
    if (system or platform.system()) != 'Linux' or not chosen:
        return None
    game = next((g for g in games if os.path.normcase(g.path) == os.path.normcase(chosen)), None)
    if game is not None and game.store != 'steam':
        return None
    return PROTON_LAUNCH_OPTION


def _stage_findings(stages: dict, problems: list[Finding], notes: list[Finding]) -> None:
    """problems / notes of the exe, the kit relation and the record"""
    exe = stages.get('exe')
    if exe and exe['kind'] == 'steamless_norealign':   # aligned in memory by the install (exe_from_catalogue.normalise)
        notes.append(_finding('norealign'))
    if exe and exe['kind'] == 'unknown':
        notes.append(_finding('exe_unknown', exe['md5']))
    mig = stages.get('migration')
    way = stages.get('exe_way')
    if mig and mig['ready'] and mig['steps']:
        notes.append(_finding('exe_migrate', mig['source'], mig['source_stage'], mig['target_label'] or mig['target'][:8],
                              len(mig['steps']), ', '.join(mig['steps'])))
    elif mig and not mig['ready'] and (way is None or way['kind'] in ('source', 'gog')):
        # "the install starts from the original exe" only when that way is there (or not known: no kit); without a way
        # the problem exe_no_way says it, with the migration's reason in its message
        target = mig['target_label'] or mig['target'][:8]
        notes.append(_finding('exe_migrate_no', mig['source'], mig['source_stage'], target, mig['reason'],
                              parts=[mig['source'], mig['source_stage'], target, migration_reason_part(mig)]))
    kit = stages.get('kit')
    if kit and kit.get('relation') == 'newer':         # install_dlc.py refuses it (or would step the exe back)
        problems.append(_finding('exe_newer', exe['stage'], kit['exe_stage']))
    record = stages.get('record')
    if record and (record.get('missing') or record.get('changed')):
        problems.append(_finding('record_bad', record.get('missing', 0), record.get('changed', 0)))


def _exe_way_findings(way: dict | None, no_exe: bool, problems: list[Finding], notes: list[Finding]) -> None:
    """no way to the kit's tru.exe: a problem (install_dlc.py stops before the build with the same message), a note
    with --no-exe (only the DLC files are installed, tru.exe stays as it is)"""
    if not way or way['kind'] is not None:
        return
    parts = [exe_message_part(way)]                    # install_dlc.py's message, translated in the text output
    if no_exe:
        notes.append(_finding('exe_no_way_skipped', way['problem'], parts=parts))
    else:
        problems.append(_finding('exe_no_way', way['problem'], parts=parts))


def _dlc_findings(dlc: dict | None, needs: dict, problems: list[Finding], notes: list[Finding]) -> None:
    """problems of the files the kit needs (pack10, pack11, the TU when it builds from it); notes of the optional
    ones (a missing TU the kit's fallbacks would use, a further file with another size / md5)"""
    if dlc is None:
        problems.append(_finding('no_dlc'))
        return
    for name, info in dlc['files'].items():
        state = info['state']
        if state == 'version':
            notes.append(_finding('dlc_version', name, info['path'], info['version'], info['size'], info['md5'] or '-', tru_packages.ISSUES))
        if state in DLC_GOOD:
            continue
        if name == TITLE_UPDATE and state == 'missing':
            _tu_missing(needs, problems, notes)
        elif name in needs['required']:
            problems.append(_finding('dlc_' + state, name))
        elif state != 'missing':
            notes.append(_finding('dlc_' + state, name))


def _package_findings(dlc: dict | None, needs: dict, installed: bool, problems: list[Finding], notes: list[Finding]) -> None:
    """the Xbox packages: a note what the install takes out of them, a problem when there is no room for it (not when the
    DLC is installed already); packages that cannot be used: problems (first in the list) while a needed file is missing"""
    if dlc is None:
        return
    unpack = dlc.get('unpack')
    if unpack and unpack['place']:
        notes.append(_finding('dlc_packed', len(dlc['packed']), unpack['gb'], unpack['place'], unpack['free_gb']))
    elif unpack:
        room = '; '.join('%s: %s GB' % (p['path'], p['free_gb']) for p in unpack['places'])
        (notes if installed else problems).append(_finding('pkg_space', unpack['gb'], room))
    lost = any(dlc['files'][name]['state'] == 'missing' for name in needs['required'])
    bad = [_finding('pkg_' + row['state'], row['path'], row['why'], tru_packages.ISSUES) for row in dlc.get('bad') or []]
    if lost:
        problems[:0] = bad
    else:
        notes += bad


def _tu_missing(needs: dict, problems: list[Finding], notes: list[Finding]) -> None:
    """the title update is not there: a problem when the kit builds from it, a note when only its fallbacks use it"""
    if TITLE_UPDATE in needs['required']:
        problems.append(_finding('tu_missing'))
    elif TITLE_UPDATE in needs['optional']:
        notes.append(_finding('tu_optional'))


def _env_findings(env: dict, problems: list[Finding], notes: list[Finding], audio: bool = False,
                  fetched: Iterable[str] = ()) -> None:
    """modules, ffmpeg, the native library and tkinter. Missing modules stay notes (the check also runs with a system
    Python without modules, the launcher sets them up in its venv, and install_dlc.py stops before the build with the
    same advice: report['launcher_sets_up']). ffmpeg without XMA is a problem when the kit converts audio (audio=True:
    the player has to get it, no launcher does), else a note; neither when the install downloads it (fetched). No note
    about the conversion while numpy is among the missing modules (the 'modules' note says the launcher sets it up; the
    conversion line says what runs then); no_numpy only when numpy is there but the converters still cannot run."""
    missing = launcher_sets_up(env)
    if missing:
        notes.append(_finding('modules', ', '.join(missing)))
    way = 'ffmpeg_way_' + env.get('platform_key', tru_find.platform_key())
    target = problems if audio else notes
    if tru_tools.FFMPEG in fetched:
        pass
    elif not env['ffmpeg']['path']:
        target.append(_finding('no_ffmpeg'))
        notes.append(_finding(way))
    elif not env['ffmpeg']['xma']:
        target.append(_finding('no_xma'))
        notes.append(_finding(way))
    native = env.get('native') or {}
    if native.get('runs') == 'none' and 'numpy' not in missing:
        notes.append(_finding('no_numpy'))             # numpy missing is said by 'modules' (the launcher sets it up)
    if native.get('runs') == 'numpy':
        notes.append(_finding('native_missing', native['reason']))
    if not env['tkinter'].startswith('yes'):
        notes.append(_finding('no_tk'))


# ------------------------------------------------------------------ text output
def render(report: dict, tr: Texts) -> list[str]:
    """the report as text lines in the language of tr"""
    env = report['environment']
    out = [tr.get('Setup.Heading'), '']
    out.append(tr.get('Setup.System', '%s %s%s' % (report['platform']['system'], report['platform']['machine'],
                                                    ', Steam Deck' if report['platform']['steam_deck'] else '')))
    out.append(tr.get('Setup.Python', env['python'], env['executable'], tr.get('Setup.Yes' if env['venv'] else
                                                                                'Setup.No'), yes_no_text(env['tkinter'], tr)))
    mods = ', '.join('%s %s' % (n, have or tr.get('State.missing')) for n, (have, _pin) in env['modules'].items())
    out.append(tr.get('Setup.Modules', mods))
    ff = env['ffmpeg']
    out.append(tr.get('Setup.Ffmpeg', '%s (%s), XMA %s' % (ff['path'], ff['version'][:40], tr.get(
        'Setup.Yes' if ff['xma'] else 'Setup.No')) if ff['path'] else tr.get('State.missing')))
    if env.get('native'):
        out.append(tr.get('Setup.Conversion', native_text(env['native'], tr)))
    out.append('')
    out.append(tr.get('Setup.GamesFound', len(report['games'])))
    for game in report['games']:
        prefix_key = 'Setup.ProtonPrefixRoot' if game.get('prefix_from') == 'steam_root' else 'Setup.ProtonPrefix'
        extra = (tr.get(prefix_key, game['proton_prefix']) if game['proton_prefix'] else '')
        extra += tr.get('Setup.SdCard') if game['sd_card'] else ''
        out.append('  [%s] %s%s' % (game['store'], game['path'], extra))
    out.append(tr.get('Setup.GameChosen', report['game'] or '-'))
    out += _render_stages(report.get('stages'), tr)
    out += _render_running(report, tr)
    out += _render_dlc(report.get('dlc'), tr)
    ext = report['extras']
    if ext['available'] or ext['cheats_hidden']:
        out.append(tr.get('Setup.Extras', len(ext['available']), len(ext['installed'])))
    for row in ext['available']:
        out.append('  [%s] %s (%s, %s %s)' % ('x' if row['installed'] else ' ', row['title'],
                                            category_text(row['category'], tr), tr.get('Setup.Default'),
                                            tr.get('Setup.Default.' + ('on' if row['default'] == 'on' else 'off'))))
    if ext['cheats_hidden']:
        out.append('  ' + tr.get('Setup.CheatsHidden', ext['cheats_hidden']))
    out.append(tr.get('Setup.FreeSpace', report['free_gb']['game'], report['free_gb']['out']))
    if report.get('proton_launch'):                    # on a line of its own, to copy into Steam
        out += [tr.get('Setup.ProtonLaunch'), '    ' + report['proton_launch']]
    out.append('')
    for kind in ('problems', 'notes'):
        if report[kind]:
            out.append(tr.get('Setup.' + kind.capitalize()))
            out += ['  - ' + finding_text(f, tr) for f in report[kind]]
    key, args = verdict(report)
    out.append(tr.get(key, *args))
    return out


def native_text(state: dict | None, tr: Texts) -> str:
    """'native (md5 ...)', 'numpy (slower, same result)' or, without numpy, 'needs numpy (the launcher sets it up)'
    (with 'then native (md5 ...)' when the C library loads) in the language of tr"""
    if not state:
        return '-'
    if state['runs'] == 'native':
        return tr.get('Setup.Native.native', (state['md5'] or '')[:8])
    if state['runs'] == 'none' and state.get('native'):
        return tr.get('Setup.Native.none_native', (state['md5'] or '')[:8])
    return tr.get('Setup.Native.' + state['runs'])


def category_text(category: str, tr: Texts) -> str:
    """the translated extras category (parity, qol, enhancement, cheat); other values as they are"""
    return tr.get('ExtraCategory.' + category) if category in ('parity', 'qol', 'enhancement', 'cheat') else category


def _render_stages(stages: dict | None, tr: Texts) -> list[str]:
    """text lines of exe, backups, kit and record"""
    if not stages:
        return []
    out: list[str] = []
    exe = stages.get('exe')
    if exe:
        out.append(tr.get('Setup.Exe', exe_text(exe, tr), exe['md5']))
    for backup in stages.get('backups', []):
        out.append('  ' + tr.get('Setup.Backup', backup['name'], exe_text(backup, tr)))
    if stages.get('exe_way'):
        out.append('  ' + exe_way_text(stages['exe_way'], tr))
    kit = stages.get('kit')
    if kit:
        out.append(tr.get('Setup.Plan' if kit.get('plan') else 'Setup.Kit', kit['path'], kit['build'], kit['exe_stage'] or '?'))
        out.append('  ' + tr.get('Setup.KitRel.' + (kit['relation'] or 'unknown'), exe['stage'] if exe else '?',
                                 kit['exe_stage'] or '?'))
        if kit.get('installed') is False:
            out.append('  ' + tr.get('Setup.KitOther'))
    else:
        out.append(tr.get('Setup.NoKit'))
    record = stages.get('record')
    if record is None:
        out.append(tr.get('Setup.NoRecord'))
    else:
        out.append(tr.get('Setup.Record', record.get('build'), record.get('files', 0), record.get('ok', 0),
                          record.get('missing', 0), record.get('changed', 0)))
        if not record.get('hashed', True):
            out.append('  ' + tr.get('Setup.RecordQuick'))
    return out


def exe_way_text(way: dict, tr: Texts) -> str:
    """how the install gets the kit's tru.exe, in the language of tr"""
    kind = way['kind'] or 'none'
    return tr.get('Setup.ExeWay.' + kind, way.get('source') or '-', len(way.get('steps') or []))


def exe_text(exe: dict, tr: Texts) -> str:
    """what an exe is, in the language of tr (kind, stage or label, 'not sure' for unsure list rows)"""
    kind = tr.get('Setup.ExeKind.' + exe['kind'])
    details = {'stage': exe['stage'], 'mask': exe['stage'], 'kit': exe['stage'], 'fork': exe['label']}
    detail = details.get(exe['kind'], '')
    unsure = ' (%s)' % tr.get('Setup.Unsure') if exe.get('status') == 'unsure' else ''
    return '%s%s%s' % (kind, ' ' + detail if detail else '', unsure)


def _render_running(report: dict, tr: Texts) -> list[str]:
    """text lines of the running game"""
    if not report['running']:
        return [tr.get('Setup.NotRunning')]
    return [tr.get('Setup.Running', p['pid'], p['path']) for p in report['running']]


def _render_dlc(dlc: dict | None, tr: Texts) -> list[str]:
    """text lines of the DLC files"""
    if dlc is None:
        return [tr.get('Setup.NoDlc')]
    out = [tr.get('Setup.Dlc', dlc['folder'], tr.get('Setup.DlcLayout.' + dlc['layout']))]
    for name, info in dlc['files'].items():
        text = tr.get('Setup.DlcState.' + info['state'])
        if info.get('packed'):
            text += ', ' + tr.get('Setup.DlcPacked')
        out.append('  %-17s %s%s' % (name, text, ' - ' + info['path'] if info['path'] else ''))
    return out


# ------------------------------------------------------------------ build for another machine
def stage_game(game: Path, out: Path, link_mode: str = 'auto') -> list[str]:
    """out = a folder the installer may write: small files copied, the big archives linked (read only for the
    installer), the Steam original under another name and its Steamless output hard-linked (copied with link_mode
    copy or across drives: steam_original_names). The game folder is never written. Returns one line per file."""
    # A folder an earlier build-copy left (its install record or mods/) is used again: its mods/ stays, so
    # install_dlc.py takes over every file already there with the right md5 and builds only the rest; the exe files
    # are copied again, archives of the same size stay.
    again = out.exists() and ((out / RECORD).is_file() or (out / 'mods').is_dir())
    if out.exists() and any(out.iterdir()) and not again:
        raise RuntimeError('%s is not empty: choose a new folder' % out)
    out.mkdir(parents=True, exist_ok=True)
    lines: list[str] = ['again: %s holds an earlier build (mods/ kept, files with the right md5 are not built again)'
                        % out] if again else []
    steam = steam_original_names(game)
    for item in sorted(game.iterdir()):
        target = out / item.name
        if item.name in EXE_COPY_NAMES and item.is_file():
            shutil.copy2(item, target)
            lines.append('copy %s' % item.name)
        elif item.name in steam:                       # read only for the installer: linked like the archives
            if again and target.exists() and target.stat().st_size == item.stat().st_size:
                lines.append('kept %s' % item.name)
                continue
            lines.append('%s %s (%s)' % (_link_or_copy(item, target, link_mode), item.name, steam[item.name]))
        elif GAME_ARCHIVES.match(item.name) and item.is_file():
            if again and target.exists() and target.stat().st_size == item.stat().st_size:
                lines.append('kept %s' % item.name)
                continue
            lines.append('%s %s' % (_link(item, target, link_mode), item.name))
    return lines


def steam_original_names(game: Path) -> dict[str, str]:
    """the Steam original under another name than the EXE_COPY_NAMES (by md5, install_dlc.steam_originals: the
    notebook keeps it as tru_steam_b36da327.exe next to a port exe) and the Steamless output written next to it
    (<name>.unpacked.exe): name -> what it is. build-copy stages them too, so install_dlc.py finds the same way (and
    gives the same message) in the staged folder as in the game folder"""
    found: dict[str, str] = {}
    for path in _installer().steam_originals(str(game)):
        name = os.path.basename(path)
        if name in EXE_COPY_NAMES:
            continue
        found[name] = 'Steam original by md5'
        unpacked = os.path.splitext(name)[0] + '.unpacked.exe'
        if (game / unpacked).is_file() and unpacked not in EXE_COPY_NAMES:
            found[unpacked] = 'its Steamless output'
    return found


def staged_exe_names(game: Path) -> set[str]:
    """the exe files stage_game puts into the out folder: the EXE_COPY_NAMES there and the Steam original under
    another name with its Steamless output"""
    copied = {item.name for item in game.iterdir() if item.name in EXE_COPY_NAMES and item.is_file()}
    return copied | set(steam_original_names(game))


def _link_or_copy(src: Path, dst: Path, mode: str) -> str:
    """a hard link like the archives (a copy with --link-mode copy or when no hard link is possible, e.g. another
    drive); returns how. An existing dst (an earlier build-copy folder) is replaced by a rename, never written
    through: it may be a hard link to the game folder's file"""
    new = dst.with_name(dst.name + '.trudlc_new')
    if new.exists():                                   # left by a stopped run: only this name goes, not its target
        new.unlink()
    how = 'copy'
    if mode != 'copy':
        try:
            os.link(src, new)
            how = 'hardlink'
        except OSError:
            pass
    if how == 'copy':
        shutil.copy2(src, new)
    os.replace(new, dst)
    return how


def _link(src: Path, dst: Path, mode: str) -> str:
    """link (or copy) one archive; returns how"""
    order = {'auto': ('hardlink', 'symlink'), 'hardlink': ('hardlink',), 'symlink': ('symlink',),
             'copy': ('copy',)}[mode]
    for how in order:
        try:
            if how == 'hardlink':
                os.link(src, dst)
            elif how == 'symlink':
                os.symlink(src, dst)
            else:
                shutil.copy2(src, dst)
            return how
        except OSError:
            continue
    raise RuntimeError('%s: no link possible (other drive, no symlink right): use --link-mode copy' % src.name)


def _snapshot(game: Path) -> dict[str, tuple[int, int]]:
    """size and modification time of every file in the game folder (proof that the build left it alone)"""
    out: dict[str, tuple[int, int]] = {}
    for item in game.iterdir():
        if item.is_file():
            info = item.stat()
            out[item.name] = (info.st_size, info.st_mtime_ns)
    return out


def run_child(command: list[str]) -> int:
    """a child tool with its output (also its workers' and ffmpeg's) passed line by line through this process's
    stdout, so it lands in this run's log too (run_log: the child writes no log of its own); its exit code. The child
    should print UTF-8 (python -X utf8: -I ignores PYTHONIOENCODING)"""
    with subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as child:
        for raw in iter(child.stdout.readline, b''):
            sys.stdout.write(raw.decode('utf-8', 'replace').replace('\r\n', '\n'))
            sys.stdout.flush()
        return child.wait()


def build_copy_stop(game: Path, kit: Path, out: Path, more: list[str], dlc: Path | None = None) -> str | None:
    """what stops the build for sure, found before anything is staged (seconds, not a whole build): a kit folder
    without a readable manifest.json, and no way to the kit's tru.exe in the files stage_game copies (without
    --no-exe). An out folder of an earlier build-copy may hold further exe files: there install_dlc.py decides (it
    stops before its build as well)."""
    try:
        _installer().read_manifest(str(kit))
    except SystemExit as exc:
        return str(exc)
    again = out.exists() and ((out / RECORD).is_file() or (out / 'mods').is_dir())
    if '--no-exe' in more or again:
        return None
    way = exe_way_report(game, kit, more, only=staged_exe_names(game), dlc=dlc)
    if way is None or way['kind'] is not None:
        return None
    return ('PROBLEMS before the build (nothing was staged or built, the game folder was not changed):\n  %s\n'
            'With --no-exe after -- only the DLC files are built (tru.exe stays as it is).' % way['problem'])


def build_copy(game: Path, dlc: Path, kit: Path, out: Path, link_mode: str = 'auto', dry_run: bool = False,
               more: Iterable[str] = (), installer: Path = HERE / 'install_dlc.py',
               target_state: Path | None = None) -> int:
    """install the port into a staging copy of the game folder (out) and list what to copy into the real one (by the
    measured state of the target game folder when target_state is given, see copy_list)"""
    if not tru_find.is_game(str(game)):
        print('Not a game folder (tru.exe, bigfile.000, patch.000): %s' % game)
        return 2
    try:
        target = read_target_state(target_state)
    except (OSError, ValueError) as exc:
        print('--target-state: %s' % exc)
        return 2
    before = _snapshot(game)
    command = [sys.executable, '-u', '-I', '-X', 'utf8', str(installer), '--game', str(out), '--dlc', str(dlc),
               '--kit', str(kit), '--registry-later']  # an extra's registry values belong to the device, not to this PC
    command += list(more)
    if dry_run:
        print('would stage %s -> %s and run: %s' % (game, out, ' '.join(command)))
        return 0
    stop = build_copy_stop(game, kit, out, list(more), dlc)
    if stop:
        print(stop)
        return 1
    for line in stage_game(game, out, link_mode):
        print('  ' + line)
    code = run_child(command)
    if _snapshot(game) != before:
        print('WARNING: the game folder changed during the build (size or time of a file)')
        return 3
    record = read_record(out, hashed=False)
    if code or record is None:
        print('install_dlc.py ended with exit %d: nothing to copy' % code)
        return code or 1
    kept = keep_original(out, game, option_value(command, '--exe-source'))
    if kept:
        print('  ' + kept)
    lines = copy_list(out, game.name, target)
    (out / 'COPY_TO_GAME.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('\n'.join(lines))
    return 0


# the files a Steam game folder holds in Steam's own version (Steam puts them back after a library move): a build
# copied over needs its own ones whenever the target has another md5, whatever the source folder had
TARGET_FILES = ('tru.exe', 'binkw32.dll', 'ModLoader.asi')
TARGET_KNOWN = {'b36da327a320eab8b5c8464b27685840': 'the Steam original', '2f912c88c18c4aa65b2153339482f320':
                'the RAD original, not the ModLoader proxy'}


def read_target_state(path: Path | None) -> dict | None:
    """{relative path: md5} of the target game folder as measured there (tru_recv.py --md5 --names, tru_remote.py
    state: the key "files"); None = not measured"""
    if path is None:
        return None
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    files = data.get('files') if isinstance(data, dict) else None
    if not isinstance(files, dict):
        raise ValueError('%s: no "files" {path: md5} in it' % path)
    return {str(k): str(v).lower() for k, v in files.items()}


def copy_list(out: Path, game_name: str, target: dict | None = None) -> list[str]:
    """COPY_TO_GAME.txt: mods/, the install record, the extras' files, and each of TARGET_FILES (plus what the record
    lists outside mods/) that the target game folder does not have with the same md5 - by the target's measured state,
    not by what the source folder had (21.12.2026: the source exe was the kit exe already, so the list named only mods/
    and the record, while the Steam Machine had the Steam tru.exe and the RAD binkw32.dll). Not measured: all listed."""
    raw = json.loads((out / RECORD).read_text(encoding='utf-8'))
    files = sorted(set(raw.get('extra') or {}) | {rel for extra in (raw.get('extras') or {}).values()
                                                  for rel in (extra.get('files') or {})})
    files += [name for name in TARGET_FILES if (out / name).is_file() and name not in files]
    head = ('Copy these into the game folder (%s); the old mods/ and tru.exe of the game folder are not kept by a plain'
            ' copy, so keep your own backup first:' % game_name)
    lines, same = [head, '  mods/', '  ' + RECORD], []
    for rel in files:
        if not (out / rel).is_file():
            continue
        md5 = md5_file(out / rel)
        there = None if target is None else target.get(rel)
        if target is not None and there == md5:
            same.append(rel)
            continue
        lines.append('  %s%s' % (rel, _target_reason(target, there)))
    own = own_original(out)
    if own and own.parent == out and own.name.lower() != 'tru.exe':
        lines.append('  %s  (your own exe: a later update on the device starts from it)' % own.name)
    if target is None:
        lines.append('(the target game folder was not measured: %s listed in case it holds the Steam / RAD versions)'
                     % ', '.join(n for n in TARGET_FILES if (out / n).is_file()))
    elif same:
        lines.append('(the same md5 in the target already, not listed: %s)' % ', '.join(same))
    waiting = [name for name, extra in sorted((raw.get('extras') or {}).items()) if any(
        row.get('pending') for row in extra.get('registry') or [])]
    if waiting:                                        # "build import" (tru_platform.py, tru_remote.py) does it by itself
        lines.append('After copying by hand, on that device: install_dlc.py --game <game folder> --extras-only %s (their registry '
                     'values are not set by a copy)' % ' '.join('--extra ' + name for name in waiting))
    return lines


def _target_reason(target: dict | None, there: str | None) -> str:
    """why a file is listed: missing in the target, or its md5 there (named when it is a known original)"""
    if target is None:
        return ''
    if there is None:
        return '  (missing in the target)'
    return '  (target: %s%s)' % (there[:8], ', ' + TARGET_KNOWN[there] if there in TARGET_KNOWN else '')


# ------------------------------------------------------------------ command line
def parser() -> argparse.ArgumentParser:
    """the command line"""
    ap = argparse.ArgumentParser(prog='tru_setup.py', description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--selftest', action='store_true', help='synthetic trees, no game data')
    sub = ap.add_subparsers(dest='command')
    for name in ('check', 'games', 'processes'):
        cmd = sub.add_parser(name)
        cmd.add_argument('--game')
        cmd.add_argument('--json', action='store_true')
        cmd.add_argument('--lang', default=None, help='%s (default: the system language)' % ', '.join(LANGUAGES))
        if name == 'check':
            cmd.add_argument('--dlc')
            cmd.add_argument('--tu', help='the Xbox title update TitleUpdate.000 (or its folder) if not under --dlc')
            cmd.add_argument('--kit', help='default: the build plan of the repository, when it has one, else a kit found near it')
            cmd.add_argument('--ffmpeg')
            cmd.add_argument('--quick', action='store_true', help='no md5 of the installed files and DLC packs')
            cmd.add_argument('--allow-cheats', action='store_true')
            cmd.add_argument('--fetch-tools', action='store_true', help='the install will run with --fetch-tools: a tool it '
                             'downloads itself is no problem (nothing is downloaded by the check)')
            cmd.add_argument('--offline', action='store_true', help='the install will run with --offline')
            cmd.add_argument('--no-exe', action='store_true', help='the install will run with --no-exe: no way to '
                             'the kit\'s tru.exe needed (only the DLC files)')
            cmd.add_argument('--out', help='write the JSON report to this file as well')
    build = sub.add_parser('build-copy')
    build.add_argument('--game', required=True)
    build.add_argument('--dlc', required=True)
    build.add_argument('--kit', help='default: the build plan of the repository, when it has one')
    build.add_argument('--out', required=True)
    build.add_argument('--link-mode', choices=('auto', 'hardlink', 'symlink', 'copy'), default='auto')
    build.add_argument('--dry-run', action='store_true')
    build.add_argument('--target-state', help='JSON {"files": {path: md5}} of the target game folder: COPY_TO_GAME.txt '
                       'lists tru.exe / binkw32.dll / ModLoader.asi by it')
    build.add_argument('more', nargs='*', help='further install_dlc.py options after --')
    return ap


def system_language() -> str:
    """one of LANGUAGES from the environment (LANG, LC_ALL) or Windows' UI language, else English"""
    for name in ('TRU_LANG', 'LC_ALL', 'LC_MESSAGES', 'LANG'):
        value = os.environ.get(name, '')[:2].lower()
        if value in LANGUAGES:
            return value
    if os.name == 'nt':
        import ctypes
        return windows_language(ctypes.windll.kernel32.GetUserDefaultUILanguage())
    return 'en'


def windows_language(lang_id: int) -> str:
    """one of LANGUAGES for a Windows language id (its low ten bits are the language, the rest is the region)"""
    return {0x07: 'de', 0x0a: 'es', 0x0c: 'fr', 0x10: 'it'}.get(lang_id & 0x3ff, 'en')


def clean_argv(argv: list[str]) -> list[str]:
    """Windows: "<game folder>\\" (a backslash before the closing quote) reaches Python as <game folder>" or swallows
    the options after it. A Windows path never holds a quote: a trailing one is dropped, any other one stops with a
    message."""
    if os.name != 'nt':
        return argv
    out: list[str] = []
    for value in argv:
        if value.endswith('"') and value.count('"') == 1:
            value = value[:-1]
        if '"' in value:
            raise SystemExit('This value holds a quote: %r\nA folder written as "...\\" (a backslash before the '
                             'closing quote) runs into the options after it. Write the folder without the last '
                             'backslash.' % value)
        out.append(value)
    return out


def main(argv: list[str] | None = None) -> int:
    """command line entry"""
    argv = clean_argv(sys.argv[1:] if argv is None else list(argv))
    if argv[:1] == ['platform']:                   # everything after it belongs to tru_platform.py (incl. --selftest)
        import tru_platform
        return tru_platform.main(argv[1:])
    args = parser().parse_args(argv)
    if args.selftest:
        import tru_setup_selftest
        return tru_setup_selftest.run()
    command = args.command or 'check'
    if command == 'build-copy':
        return build_copy(Path(args.game), Path(args.dlc), Path(_installer().recipe_folder(args.kit)), Path(args.out), args.link_mode,
                          args.dry_run, args.more,
                          target_state=Path(args.target_state) if args.target_state else None)
    tr = Texts(getattr(args, 'lang', None) or system_language())
    if command == 'games':
        games = [asdict(g) for g in find_games()]
        print(json.dumps(games, indent=1) if args.json else '\n'.join('[%s] %s' % (g['store'], g['path'])
                                                                       for g in games) or tr.get('GameNone'))
        return 0
    if command == 'processes':
        procs = [asdict(p) for p in list_processes(game=args.game)]
        print(json.dumps(procs, indent=1) if args.json else '\n'.join(_render_running(dict(running=procs), tr)))
        return 0
    more = [flag for flag, on in (('--fetch-tools', args.fetch_tools), ('--offline', args.offline)) if on]
    report = check(args.game, args.dlc, args.kit, not args.quick, args.allow_cheats, args.ffmpeg, tu=args.tu,
                   no_exe=args.no_exe, more=more)
    text = json.dumps(report, indent=1, ensure_ascii=False)
    if args.out:
        Path(args.out).write_text(text + '\n', encoding='utf-8')
    print(text if args.json else '\n'.join(render(report, tr)))
    return 0 if report['ready'] else 1


if __name__ == '__main__':
    import run_log
    sys.exit(run_log.logged_main('tru_setup', main))
