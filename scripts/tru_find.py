#!/usr/bin/env python3
"""Find the game and check the player's setup, for the wizard (tru_wizard.py) on Windows, Linux and the Steam Deck.

  games()          Steam libraries (libraryfolders.vdf: Windows registry / default folder; Linux ~/.local/share/Steam,
                   ~/.steam, Flatpak, Snap; the Steam Deck's SD card libraries are listed in the same file) and GOG
                   (Windows registry; Linux Heroic, ~/Games). On Linux the game runs under Proton: the prefix
                   (steamapps/compatdata/<appid>/pfx) is reported with the game.
  exe_state()      which tru.exe a folder holds (Steam original, GOG, Steamless output, a port build, unknown)
  dlc_files()      the Xbox 360 files under a folder (pack10.000, pack11.000, pack1.000, pack2.000, credits_DLC*.wmv)
  ffmpeg()         ffmpeg and whether it has the XMA decoders (Xbox audio); hint() says how to get it on this OS
  python_state()   Python and the pinned modules (scripts/requirements-installer.txt)
  native_state()   what a build here converts with: the native C library, numpy (same bytes, slower) or none
Read only: nothing here writes.

  python -I scripts/tru_find.py                 print what it finds on this PC
  python -I scripts/tru_find.py --selftest      synthetic Steam / GOG / Heroic folders, no game data
"""
import contextlib, functools, glob, hashlib, json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
EXE_NAMES = {'b36da327a320eab8b5c8464b27685840': 'Steam original (needs Steamless, or the installer takes tru.exe.unpacked.exe)',
             '76b4da2fd9178299065bb83412f324ef': 'GOG original (used as it is)',
             '56d1ce2dffa62f16354063da2df44d5a': 'Steamless output of the Steam exe',
             '2d3d469f': 'Steamless output WITHOUT "Realign sections": run Steamless again with default options'}
DLC_FILES = ('pack10.000', 'pack11.000', 'pack1.000', 'pack2.000', 'credits_DLC1.wmv', 'credits_DLC2.wmv')
DLC_ROLE = {'pack10.000': 'Beneath the Ashes (DLC 1, required)', 'pack11.000': 'Lara\'s Shadow (DLC 2, required)',
            'pack1.000': 'Wetsuit Costume Pack (costume extra)', 'pack2.000': 'Classic Costumes (costume extra)',
            'credits_DLC1.wmv': 'end credits DLC 1 (--credits)', 'credits_DLC2.wmv': 'end credits DLC 2 (--credits)'}


def md5_file(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for blk in iter(lambda: f.read(1 << 20), b''): h.update(blk)
    return h.hexdigest()


def is_game(d):
    return bool(d) and all(os.path.isfile(os.path.join(d, f)) for f in ('tru.exe', 'bigfile.000', 'patch.000'))


def _child(d, name):
    """case-insensitive child of d (Linux file systems)"""
    p = os.path.join(d, name)
    if os.path.exists(p) or not os.path.isdir(d): return p
    for n in os.listdir(d):
        if n.lower() == name.lower(): return os.path.join(d, n)
    return p


def is_steam_deck(os_release='/etc/os-release'):
    try: t = open(os_release, encoding='utf-8').read().lower()
    except OSError: return False
    return 'id=steamos' in t or 'variant_id=steamdeck' in t


def _reg_value(path, name):
    try:
        import winreg
        root, sub = path.split('\\', 1)
        with winreg.OpenKey(getattr(winreg, root), sub) as k: return winreg.QueryValueEx(k, name)[0]
    except Exception:
        return None


def _reg_subkeys(path):
    try:
        import winreg
        root, sub = path.split('\\', 1)
        with winreg.OpenKey(getattr(winreg, root), sub) as k:
            return ['%s\\%s' % (path, winreg.EnumKey(k, i)) for i in range(winreg.QueryInfoKey(k)[0])]
    except Exception:
        return []


def steam_roots(home=None, os_name=os.name, env=os.environ):
    home = home or os.path.expanduser('~')
    if os_name == 'nt':
        c = [_reg_value('HKEY_CURRENT_USER\\Software\\Valve\\Steam', 'SteamPath'),
             _reg_value('HKEY_LOCAL_MACHINE\\SOFTWARE\\WOW6432Node\\Valve\\Steam', 'InstallPath'),
             os.path.join(env.get('ProgramFiles(x86)', 'C:\\Program Files (x86)'), 'Steam')]
    else:
        c = [os.path.join(home, p) for p in ('.local/share/Steam', '.steam/steam', '.steam/root', '.var/app/com.valvesoftware.Steam/.local/share/Steam',
                                              'snap/steam/common/.local/share/Steam')]
    out = []
    for r in c:
        if r and os.path.isdir(r):
            r = os.path.realpath(r)
            if r not in out: out.append(r)
    return out


def vdf_paths(text):
    """library folders of steamapps/libraryfolders.vdf ("path" entries, \\\\ unescaped)"""
    return [p.replace('\\\\', '\\') for p in re.findall(r'"path"\s+"([^"]+)"', text)]


def _acf(path):
    try: t = open(path, encoding='utf-8', errors='replace').read()
    except OSError: return {}
    return dict(re.findall(r'"(appid|installdir|name)"\s+"([^"]*)"', t))


def steam_libraries(roots):
    """every Steam library folder of these Steam roots (libraryfolders.vdf), the roots first"""
    libs = []
    for r in roots:
        for p in [r] + vdf_paths(_read(os.path.join(r, 'steamapps', 'libraryfolders.vdf'))):
            p = os.path.realpath(p)
            if p not in libs and os.path.isdir(os.path.join(p, 'steamapps')): libs.append(p)
    return libs


def steam_games(roots):
    out = []
    for lib in steam_libraries(roots):
        apps = os.path.join(lib, 'steamapps')
        byname = {}
        for f in os.listdir(apps):
            if f.startswith('appmanifest_') and f.endswith('.acf'):
                a = _acf(os.path.join(apps, f))
                if a.get('installdir'): byname[a['installdir'].lower()] = a
        common = os.path.join(apps, 'common')
        for d in sorted(os.listdir(common)) if os.path.isdir(common) else []:
            g = os.path.join(common, d)
            if not is_game(g): continue
            a = byname.get(d.lower(), {})
            pfx = os.path.join(apps, 'compatdata', a['appid'], 'pfx') if a.get('appid') else None
            out.append(dict(path=g, store='steam', library=lib, appid=a.get('appid'),
                            proton_prefix=pfx if pfx and os.path.isdir(pfx) else None))
    return out


# compatdata/<appid>/: Proton writes pfx.lock, tracked_files and version at every start, Steam writes config_info when
# it makes the prefix (measured 21.12.2026: the new prefix after a library move had config_info 3 min after the move,
# pfx.lock only from its first start)
PREFIX_STAMPS = ('pfx.lock', 'tracked_files', 'version', 'config_info')


def prefix_used(pfx):
    """when Steam last used or made this prefix (pfx folder): the newest mtime of the PREFIX_STAMPS next to it, 0.0 =
    none there"""
    base = os.path.dirname(pfx.rstrip('/\\'))
    times = [os.path.getmtime(os.path.join(base, n)) for n in PREFIX_STAMPS if os.path.isfile(os.path.join(base, n))]
    return max(times) if times else 0.0


def proton_prefixes(item, roots):
    """every Proton prefix of a Steam game: compatdata/<appid>/pfx next to the game ('library') and under each Steam
    root ('steam_root'), the one Steam used last first. Measured 21.12.2026: after moving the game to another library
    Steam keeps the old prefix next to the game but starts the game with a new one under the Steam root"""
    if item.get('store') != 'steam' or not item.get('appid'):
        return []
    places = []
    if item.get('library'):
        places.append((os.path.join(item['library'], 'steamapps', 'compatdata', str(item['appid']), 'pfx'), 'library'))
    places += [(os.path.join(r, 'steamapps', 'compatdata', str(item['appid']), 'pfx'), 'steam_root') for r in roots]
    out, seen = [], set()
    for path, origin in places:
        key = os.path.normcase(os.path.realpath(path))
        if key in seen or not os.path.isdir(path): continue
        seen.add(key)
        out.append(dict(path=path, origin=origin, used=prefix_used(path),
                        started=os.path.isfile(os.path.join(os.path.dirname(path), 'pfx.lock'))))
    return sorted(out, key=lambda p: -p['used'])


def _read(p):
    try: return open(p, encoding='utf-8', errors='replace').read()
    except OSError: return ''


def gog_games(home=None, os_name=os.name):
    home = home or os.path.expanduser('~')
    cands = []
    if os_name == 'nt':
        for k in _reg_subkeys('HKEY_LOCAL_MACHINE\\SOFTWARE\\WOW6432Node\\GOG.com\\Games'):
            cands.append(_reg_value(k, 'path'))
    else:
        for cfg in ('.config/heroic/gog_store/installed.json', '.var/app/com.heroicgameslauncher.hgl/config/heroic/gog_store/installed.json'):
            try: data = json.loads(_read(os.path.join(home, cfg)) or '{}')
            except ValueError: continue
            for x in data.get('installed', []) if isinstance(data, dict) else []:
                if isinstance(x, dict): cands.append(x.get('install_path'))
        games = os.path.join(home, 'Games')
        for d in sorted(os.listdir(games)) if os.path.isdir(games) else []:          # Heroic / Lutris default folders
            cands.append(os.path.join(games, d))
            sub = os.path.join(games, d)
            if os.path.isdir(sub): cands += [os.path.join(sub, e) for e in sorted(os.listdir(sub))]
    out = []
    for c in cands:
        if c and is_game(c): out.append(dict(path=os.path.realpath(c), store='gog', library=None, appid=None, proton_prefix=None))
    return out


def games(home=None, os_name=os.name):
    seen, out = set(), []
    for g in steam_games(steam_roots(home, os_name)) + gog_games(home, os_name):
        k = os.path.normcase(g['path'])
        if k not in seen: seen.add(k); out.append(g)
    return out


def exe_state(game, record=None, hash_list=os.path.join(REPO, 'docs', 'data', 'exe_hash_list.tsv')):
    p = os.path.join(game, 'tru.exe')
    if not os.path.isfile(p): return None, 'no tru.exe'
    h = md5_file(p)
    if record and record.get('extra', {}).get('tru.exe') == h: return h, 'patched by this port (build %s)' % record.get('build')
    for k, v in EXE_NAMES.items():
        if h.startswith(k): return h, v
    for ln in _read(hash_list).splitlines()[1:]:
        c = ln.split('\t')
        if c and c[0] == h: return h, 'port exe chain stage %s' % c[1]
    return h, 'unknown exe'


def dlc_files(folder):
    """{name: path} of the Xbox files under folder (first match, case-insensitive)"""
    out = {}
    if not folder or not os.path.isdir(folder): return out
    want = {n.lower(): n for n in DLC_FILES}
    for dp, dn, fn in os.walk(folder, followlinks=True):
        for f in fn:
            n = want.get(f.lower())
            if n and n not in out: out[n] = os.path.join(dp, f)
    return out


# The ffmpeg decoders a build needs: only xma1. Every XMA stream it decodes is a RIFF with format tag 0x165 (XMA1),
# which ffmpeg hands to its xma1 decoder: the .mul channels are wrapped by tools/mul_audio.py riff_xma1_mono() with tag
# 0x165, the Wave sections carry the Xbox RIFF as it is, and every Xbox Wave the kit fills is tag 0x165 (counted on the
# DLC packs 21.12.2026; docs/INSTALLER.md). The same rule: tools/audio_fill.py ffmpeg_ok(), scripts/tru_recv.py
# ffmpeg_probe() (QuickCheck); tru_remote_selftest checks them against each other.
XMA_DECODERS = ('xma1',)


# ------------------------------------------------------------------ the installer's own tools, the lock of the self-tests
TOOLS_ENV = 'TRU_TOOLS_DIR'                            # another folder than build/tools (self-tests)
LOCK_ENV = 'TRU_TEST_LOCK'                             # set: no download function runs, no registry is written, no Steamless of
                                                       # this PC is found


class DownloadBlocked(OSError):
    """a download was asked for while LOCK_ENV is set"""


def guard_download(url):
    """the first line of every download function: refuses while the lock is set"""
    if os.environ.get(LOCK_ENV): raise DownloadBlocked('download blocked (%s is set): %s' % (LOCK_ENV, url))


def guard_registry():
    """the first line of whatever writes a real registry (Windows, a Proton prefix): refuses while the lock is set"""
    if os.environ.get(LOCK_ENV): raise PermissionError('registry blocked (%s is set)' % LOCK_ENV)


@contextlib.contextmanager
def test_lock(folder):
    """a self-test, and every process it starts: no download, no real registry written, the tools folder is folder (not the
    real one)"""
    want = {LOCK_ENV: '1', TOOLS_ENV: str(folder)}
    kept = {k: os.environ.get(k) for k in want}
    os.environ.update(want)
    try: yield
    finally:
        for k, v in kept.items():
            if v is None: os.environ.pop(k, None)
            else: os.environ[k] = v


def locked_test(run):
    """decorator of a self-test: runs it with test_lock and an empty tools folder of its own"""
    @functools.wraps(run)
    def locked(*args, **kw):
        with tempfile.TemporaryDirectory(prefix='trudlc_lock_') as folder, test_lock(folder): return run(*args, **kw)
    return locked


def tools_dir(env=None):
    """where tru_tools.py puts what it fetches"""
    return Path((os.environ if env is None else env).get(TOOLS_ENV) or os.path.join(REPO, 'build', 'tools'))


def _winget_packages(pattern, env):
    """programs of a winget package of this user (found also when PATH does not have them yet)"""
    base = env.get('LOCALAPPDATA')
    return sorted(glob.glob(os.path.join(base, 'Microsoft', 'WinGet', 'Packages', pattern))) if base else []


def ffmpeg_places(env=os.environ):
    """the ffmpeg programs here in the order they are tried: PATH, winget, the installer's own folder"""
    name = 'ffmpeg.exe' if os.name == 'nt' else 'ffmpeg'
    found = [shutil.which('ffmpeg')] + _winget_packages(os.path.join('Gyan.FFmpeg*', 'ffmpeg-*', 'bin', name), env)
    return [p for p in found if p] + sorted(glob.glob(os.path.join(str(tools_dir(env)), 'ffmpeg-[0-9]*', name)))


def steamless(env=None):
    """Steamless.CLI.exe: PATH and winget (the program itself, a link does not find its DLLs), the installer's own folder;
    None without one"""
    env = os.environ if env is None else env
    found = sorted(glob.glob(os.path.join(str(tools_dir(env)), 'steamless-[0-9]*', 'Steamless.CLI.exe')))
    if not env.get(LOCK_ENV):
        on_path = shutil.which('Steamless.CLI.exe')
        found = ([os.path.realpath(on_path)] if on_path else []) + _winget_packages(
            os.path.join('atom0s.Steamless*', '**', 'Steamless.CLI.exe'), env) + found
    return next((p for p in found if os.path.isfile(p)), None)


def ffmpeg(explicit=None, env=os.environ):
    """(path or None, version line, has the XMA decoder the build needs: XMA_DECODERS): the given one (or TRU_FFMPEG), else
    the first of ffmpeg_places that has the decoder, else the first one there"""
    given = explicit or env.get('TRU_FFMPEG')
    if given: return _ffmpeg_state(given)
    states = []
    for p in ffmpeg_places(env):
        states.append(_ffmpeg_state(p))
        if states[-1][2]: return states[-1]
    return next((s for s in states if s[0]), (None, '', False))


def _ffmpeg_state(p):
    """ffmpeg() of one program"""
    if not p or not os.path.isfile(p): return None, '', False
    try:
        v = subprocess.run([p, '-hide_banner', '-version'], capture_output=True, text=True, timeout=30).stdout.splitlines()
        d = subprocess.run([p, '-hide_banner', '-decoders'], capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return p, '', False
    names = {ln.split()[1] for ln in d.splitlines() if len(ln.split()) > 1}
    return p, (v[0] if v else ''), set(XMA_DECODERS) <= names


def platform_key(os_name=os.name, deck=None, sys_platform=sys.platform):
    """'windows', 'steamos', 'macos' or 'linux': which vendor way the hints name"""
    if os_name == 'nt': return 'windows'
    if is_steam_deck() if deck is None else deck: return 'steamos'
    return 'macos' if sys_platform == 'darwin' else 'linux'


# Where a missing ffmpeg comes from: the builds https://ffmpeg.org/download.html itself links (checked 2026-12-21:
# Windows gyan.dev + BtbN, Linux packages Debian / Ubuntu / RPM Fusion + BtbN static builds, macOS evermeet.cx; the
# winget id Gyan.FFmpeg is in microsoft/winget-pkgs manifests/g/Gyan/FFmpeg). Nothing here downloads: tru_tools.py does,
# when the player allows it (--fetch-tools).
FFMPEG_WAY = {
    'windows': 'Get a full build: "winget install Gyan.FFmpeg" in a terminal, or the zip from https://www.gyan.dev/ffmpeg/builds/ '
               '(then --ffmpeg <path to ffmpeg.exe>).',
    'steamos': 'SteamOS has no package manager in Desktop Mode: take the Linux static build that ffmpeg.org links '
               '(https://github.com/BtbN/FFmpeg-Builds/releases, ffmpeg-master-latest-linux64-gpl.tar.xz), unpack it into your home '
               'folder and pass --ffmpeg <path>/bin/ffmpeg.',
    'linux': 'Install your distribution\'s package (Debian / Ubuntu: sudo apt install ffmpeg; Fedora: the RPM Fusion ffmpeg package; '
             'Arch: sudo pacman -S ffmpeg) or the static build ffmpeg.org links (https://github.com/BtbN/FFmpeg-Builds/releases, '
             'linux64-gpl).',
    'macos': 'Take the static macOS build that ffmpeg.org links (https://evermeet.cx/ffmpeg/, an Intel build), unpack it and pass '
             '--ffmpeg <path>/ffmpeg.',
}
NUMPY_WAY = ('numpy and bsdiff4 are not shipped with the port. The launcher (install.bat on Windows, ./install.sh on Linux / SteamOS / macOS) '
             'sets up its own venv with the pinned numpy and bsdiff4 (scripts/requirements-installer.txt, checked hashes). '
             'Starting a script directly: python -m pip install --require-hashes -r scripts/requirements-installer.txt '
             '(numpy: https://numpy.org/install/).')


def hint(tool, os_name=os.name, deck=None, sys_platform=sys.platform):
    if tool == 'ffmpeg':
        key = platform_key(os_name, deck, sys_platform)
        return ('ffmpeg is not shipped with the port. %s%s Its XMA1 decoder (xma1) reads the Xbox audio: check that '
                '"ffmpeg -decoders" lists it.' % ('' if key == 'macos' else 'With --fetch-tools the installer downloads a tested or '
                                                  'fixed release into its own folder. ', FFMPEG_WAY[key]))
    if tool == 'numpy':
        return NUMPY_WAY
    if tool == 'rad':
        return ('The end credits are encoded with RAD Video Tools (Windows, free download from RAD Game Tools / Epic). On Linux and '
                'the Steam Deck build them on a Windows PC and copy movies/credits_DLC1.bik and credits_DLC2.bik into the game folder; '
                'without them the game stays on a black screen after the final cutscene.')
    if tool == 'steamless':
        return ('The Steam tru.exe is wrapped by SteamStub. On Windows the installer unlocks it itself when Steamless is there or '
                'may be downloaded (--fetch-tools). By hand: run Steamless (https://github.com/atom0s/Steamless, default options) on '
                'tru.exe: it writes tru.exe.unpacked.exe next to it, which the installer uses. On Linux run Steamless.CLI.exe '
                'under Wine or Mono, or unpack it once on a Windows PC. The GOG exe needs nothing.')
    if tool == 'modloader':
        return ('ModLoader (ModLoader.asi + its binkw32.dll proxy, see docs/INSTALL.md) must be in the game folder, or the DLC '
                'does not appear. The original RAD binkw32.dll is not enough.')
    return ''


# ModLoader states (code: English text); tru_setup.py check shows them translated (Setup.ModLoader.<code>)
MODLOADER_URL = 'https://github.com/TombRaiderModding/ModLoader/releases'
MODLOADER_TEXTS = {
    'no_bink': 'binkw32.dll missing',
    'rad_bink': 'binkw32.dll is the original RAD DLL, not the ASI loader',
    'no_asi': 'ModLoader.asi missing',
    'found': 'ModLoader found',
}


def modloader_state(game):
    """(ok, code of MODLOADER_TEXTS)"""
    asi = os.path.isfile(os.path.join(game, 'ModLoader.asi'))
    b = os.path.join(game, 'binkw32.dll')
    if not os.path.isfile(b): return False, 'no_bink'
    if md5_file(b) == '2f912c88c18c4aa65b2153339482f320': return False, 'rad_bink'
    return (True, 'found') if asi else (False, 'no_asi')


def modloader(game):
    """(ok, text)"""
    ok, code = modloader_state(game)
    return ok, MODLOADER_TEXTS[code]


# ------------------------------------------------------------------ RAD Video Tools (end credits)
RAD_URL = 'https://www.radgametools.com/bnkdown.htm'


def _credits_module():
    """scripts/credits_convert.py (its find_rad is the one search; loaded from this folder, not from sys.path)"""
    import importlib.util
    spec = importlib.util.spec_from_file_location('tru_find_credits_convert', os.path.join(HERE, 'credits_convert.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def rad(explicit=None, os_name=os.name):
    """RAD Video Tools for the end credits: dict(path, found, usable, reason). The search is credits_convert.find_rad
    (explicit path, RAD_VIDEO_TOOLS, PATH, the usual install folders); usable only on Windows (the Bink compressor is a
    Windows program: elsewhere the credits are built on a Windows PC and copied)"""
    try:
        module = _credits_module()
    except (OSError, ImportError) as err:
        return dict(path=None, found=False, usable=False, reason='credits_convert.py not loadable: %s' % err)
    try:
        path = module.find_rad(explicit)
    except module.Fail as err:                         # an explicit path that does not exist
        return dict(path=None, found=False, usable=False, reason=str(err).replace('ERROR: ', '', 1))
    if os_name != 'nt':
        return dict(path=path, found=bool(path), usable=False, reason='RAD Video Tools run on Windows only')
    return dict(path=path, found=bool(path), usable=bool(path), reason=None if path else 'radvideo64.exe not found')


# ------------------------------------------------------------------ the native library (standard library only)
# tools/native/trufast.c (audio, textures, zlib) is not in the repository as a library; without it the build runs the
# numpy code with the same bytes, slower. Which one a build here would run is told without numpy (ctypes only), by the
# rule of tools/trufast.py, which loads the library and needs numpy: tru_setup_selftest (test_native_rule) compares the
# two for every case (library in tools/, in tools/native/, missing, not loadable, another ABI, switched off).
NATIVE_ABI = 1           # ABI of tools/trufast.py
NATIVE_NAME = 'trufast' + {'win32': '.dll', 'darwin': '.dylib'}.get(sys.platform, '.so')
NATIVE_OFF = 'TRU_NO_NATIVE'   # =1: numpy although the library is there


def native_places(here=HERE, tools=None):
    """the places a build looks for the library, in this order: next to trufast.py and in native/ below it. here:
    scripts/, tools: tools/ (default: next to here)"""
    tools = tools or os.path.join(os.path.dirname(here), 'tools')
    return [os.path.join(tools, NATIVE_NAME), os.path.join(tools, 'native', NATIVE_NAME)]


def numpy_present():
    """numpy importable (found, not imported: the check stays fast)"""
    import importlib.util
    return importlib.util.find_spec('numpy') is not None


def _library_problem(path):
    """why the library at path cannot be used, None when it loads with the right ABI"""
    try:
        import ctypes
        abi = ctypes.CDLL(path).tf_abi
        abi.restype = ctypes.c_int32
        version = abi()
    except (OSError, AttributeError) as err:
        return 'library not loadable: %s' % str(err)[:200]
    return None if version == NATIVE_ABI else 'library ABI %d, this port needs %d' % (version, NATIVE_ABI)


def native_state(env=os.environ, have_numpy=None, here=HERE, tools=None):
    """dict(native, path, md5, reason, numpy, runs): runs = 'native' (the C library loads with the right ABI), 'numpy'
    (same bytes, slower) or 'none' (numpy missing: the converters need it either way, the build cannot run); reason:
    why not native (a missing library names every place searched)"""
    places = native_places(here, tools); there = [p for p in places if os.path.isfile(p)]
    out = dict(native=False, path=(there or places)[0], md5=None, reason=None, numpy=numpy_present() if have_numpy is None else have_numpy)
    if env.get(NATIVE_OFF) == '1': out['reason'] = '%s=1' % NATIVE_OFF
    elif not there: out['reason'] = 'no library at %s' % ' or '.join(places)
    else:
        problems = [_library_problem(p) for p in there]
        good = next((p for p, why in zip(there, problems) if why is None), None)      # one that does not load: the next one
        out.update(native=good is not None, path=good or there[0], reason=None if good else problems[0])
        out['md5'] = md5_file(out['path'])
    out['runs'] = ('native' if out['native'] else 'numpy') if out['numpy'] else 'none'
    return out


def pins(path=os.path.join(HERE, 'requirements-installer.txt')):
    return dict(re.findall(r'^([A-Za-z0-9_-]+)==([^\s;\\]+)', _read(path), re.M))


def python_state():
    out = {'python': sys.version.split()[0], 'executable': sys.executable, 'modules': {}}
    for m, want in pins().items():
        try: v = __import__(m).__version__
        except Exception: v = None
        out['modules'][m] = (v, want)
    return out


def free_gb(path):
    try: return shutil.disk_usage(path).free / 1e9
    except OSError: return None


def kit_aux(kit):
    try: man = json.load(open(os.path.join(kit, 'manifest.json'), encoding='utf-8'))
    except (OSError, ValueError): return None
    return sorted({k for f in man.get('files', []) for k in f.get('aux', [])})


def kits(extra_dirs=()):
    """kit folders (manifest.json + patches/) next to the repository, in its parent and in the given folders"""
    out = []
    for base in list(extra_dirs) + [REPO, os.path.dirname(REPO), os.path.join(os.path.expanduser('~'), 'Downloads')]:
        for d in [os.path.join(base, 'kit')] + ([os.path.join(base, n, 'kit') for n in sorted(os.listdir(base)) if n.startswith('trudlcport-kit')] if os.path.isdir(base) else []):
            if os.path.isfile(os.path.join(d, 'manifest.json')) and os.path.realpath(d) not in out: out.append(os.path.realpath(d))
    return out


# ------------------------------------------------------------------ self test
def selftest():
    import tempfile
    fails = []
    with tempfile.TemporaryDirectory() as home:
        def game(d):
            os.makedirs(d, exist_ok=True)
            for f in ('tru.exe', 'bigfile.000', 'patch.000'): open(os.path.join(d, f), 'wb').write(b'x')
        steam = os.path.join(home, '.local', 'share', 'Steam'); sd = os.path.join(home, 'sdcard', 'SteamLibrary')
        os.makedirs(os.path.join(steam, 'steamapps', 'common')); os.makedirs(os.path.join(sd, 'steamapps', 'compatdata', '8140', 'pfx'))
        open(os.path.join(steam, 'steamapps', 'libraryfolders.vdf'), 'w').write(
            '"libraryfolders"\n{\n "0"\n {\n  "path"  "%s"\n }\n "1"\n {\n  "path"  "%s"\n }\n}\n' % (steam, sd))
        game(os.path.join(sd, 'steamapps', 'common', 'Tomb Raider Underworld'))
        open(os.path.join(sd, 'steamapps', 'appmanifest_8140.acf'), 'w').write('"AppState"\n{\n "appid" "8140"\n "installdir" "Tomb Raider Underworld"\n}\n')
        os.makedirs(os.path.join(steam, 'steamapps', 'common', 'Other Game'))                      # not the game: ignored
        heroic = os.path.join(home, 'Games', 'Heroic', 'Tomb Raider Underworld'); game(heroic)
        cfg = os.path.join(home, '.config', 'heroic', 'gog_store'); os.makedirs(cfg)
        json.dump({'installed': [{'install_path': heroic}]}, open(os.path.join(cfg, 'installed.json'), 'w'))
        got = games(home, 'posix')
        stores = sorted((g['store'], os.path.basename(g['path']), bool(g['proton_prefix'])) for g in got)
        if stores != [('gog', 'Tomb Raider Underworld', False), ('steam', 'Tomb Raider Underworld', True)]:
            fails.append('games on a Linux / Deck layout: %s' % stores)
        if vdf_paths('"path"\t\t"D:\\\\Games\\\\Steam"') != ['D:\\Games\\Steam']: fails.append('vdf Windows path unescape')
        dlc = os.path.join(home, 'xbox', 'Content', '0000', '534307EC', '00000002', 'ABC'); os.makedirs(dlc)
        for n in ('PACK10.000', 'pack1.000'): open(os.path.join(dlc, n), 'wb').write(b'x')
        if sorted(dlc_files(os.path.join(home, 'xbox'))) != ['pack1.000', 'pack10.000']: fails.append('dlc_files case-insensitive search')
        osr = os.path.join(home, 'os-release'); open(osr, 'w').write('NAME="SteamOS"\nID=steamos\nVARIANT_ID=steamdeck\n')
        if not is_steam_deck(osr) or is_steam_deck(os.path.join(home, 'none')): fails.append('Steam Deck detection')
        ways = {k: hint('ffmpeg', o, d, p) for k, o, d, p in (('windows', 'nt', False, 'win32'), ('steamos', 'posix', True, 'linux'),
                                                              ('linux', 'posix', False, 'linux'), ('macos', 'posix', False, 'darwin'))}
        if ('winget install Gyan.FFmpeg' not in ways['windows'] or 'BtbN' not in ways['steamos'] or 'apt install ffmpeg' not in ways['linux']
                or 'evermeet.cx' not in ways['macos'] or 'johnvansickle' in ''.join(ways.values())): fails.append('ffmpeg hints %s' % ways)
        if 'requirements-installer.txt' not in hint('numpy'): fails.append('numpy hint')
        scripts_dir, tools_dir = os.path.join(home, 'scripts'), os.path.join(home, 'tools')
        off = native_state({NATIVE_OFF: '1'}, True)
        if off['native'] or off['reason'] != 'TRU_NO_NATIVE=1' or off['runs'] != 'numpy': fails.append('native library switched off: %s' % off)
        gone = native_state({}, True, scripts_dir)
        if gone['native'] or gone['runs'] != 'numpy' or gone['reason'] != 'no library at %s or %s' % (
                os.path.join(tools_dir, NATIVE_NAME), os.path.join(tools_dir, 'native', NATIVE_NAME)):
            fails.append('native library missing: the reason names both places (%s)' % gone)
        junk = os.path.join(tools_dir, NATIVE_NAME); os.makedirs(tools_dir); open(junk, 'wb').write(b'not a library')
        bad = native_state({}, False, scripts_dir)
        if bad['native'] or not bad['reason'].startswith('library not loadable') or bad['runs'] != 'none' or not bad['md5'] or bad['path'] != junk:
            fails.append('native library not loadable / no numpy: %s' % bad)
        for name, decoders, want in (('both', ('xma1', 'xma2'), True), ('xma1', ('xma1',), True), ('xma2', ('xma2',), False)):
            fake = os.path.join(home, 'ffmpeg_%s%s' % (name, '.cmd' if os.name == 'nt' else ''))
            if os.name == 'nt':
                lines = ''.join('echo  A....D %s  XMA\n' % d for d in decoders)
                open(fake, 'w').write('@echo off\nif "%%2"=="-version" (echo ffmpeg version 9\n exit /b 0)\n%s' % lines)
            else:
                lines = '; '.join('echo " A....D %s  XMA"' % d for d in decoders)
                open(fake, 'w').write('#!/bin/sh\ncase "$2" in -version) echo "ffmpeg version 9";; *) %s;; esac\n' % lines)
                os.chmod(fake, 0o755)
            if ffmpeg(fake)[2] is not want: fails.append('ffmpeg with %s: XMA decoder the build needs %s' % (name, 'not seen' if want else 'seen'))
        fake_rad = os.path.join(home, 'radvideo64.exe'); open(fake_rad, 'wb').write(b'x')
        win, linux, gone = rad(fake_rad, 'nt'), rad(fake_rad, 'posix'), rad(os.path.join(home, 'no', 'radvideo64.exe'), 'nt')
        if not (win['found'] and win['usable'] and win['path'] == fake_rad):
            fails.append('rad: a given radvideo64.exe on Windows: %s' % win)
        if not linux['found'] or linux['usable'] or 'Windows only' not in linux['reason']:
            fails.append('rad: found on Linux is not usable: %s' % linux)
        if gone['found'] or gone['usable'] or 'does not exist' not in gone['reason']:
            fails.append('rad: a given path that does not exist: %s' % gone)
        if RAD_URL not in _credits_module().URL_RAD: fails.append('rad: RAD_URL is the address credits_convert names')
    for f in fails: print('FAIL', f)
    print('tru_find selftest', 'FAIL' if fails else 'pass')
    return 1 if fails else 0


def main():
    if '--selftest' in sys.argv: return selftest()
    print('Python %s (%s)%s' % (sys.version.split()[0], sys.executable, ', Steam Deck' if is_steam_deck() else ''))
    for m, (have, want) in python_state()['modules'].items(): print('  %-8s %s (pinned %s)' % (m, have or 'MISSING', want))
    gs = games()
    print('Games found: %d' % len(gs))
    for g in gs:
        print('  [%s] %s  tru.exe: %s%s' % (g['store'], g['path'], exe_state(g['path'])[1], ('  Proton prefix ' + g['proton_prefix']) if g['proton_prefix'] else ''))
    p, v, xma = ffmpeg()
    print('ffmpeg: %s' % ('%s, %s, XMA %s' % (p, v, 'yes' if xma else 'NO') if p else 'not found'))
    if not xma: print('  ' + hint('ffmpeg'))
    st = native_state()
    print('conversion: %s' % {'native': 'native library %s (md5 %s)' % (st['path'], st['md5']), 'numpy': 'numpy, slower, same result (%s)'
                              % st['reason'], 'none': 'needs numpy: not with this Python, the launcher install.bat / install.sh sets it '
                              'up in its venv'}[st['runs']])
    if not numpy_present(): print('  ' + hint('numpy'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
