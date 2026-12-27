#!/usr/bin/env python3
"""Window of the DLC port installer (Tk): a small main window, "Show more" and a settings dialog.

Main window, top to bottom: title, language button (tru_language_box.py: a list of tru_setup.LANGUAGES), Settings button . Game (the folder
found with a tick or a cross, one state line, "change" = the games found or another folder) . Xbox 360 DLC (folder,
one line DLC 1 / DLC 2 / title update / costumes) . Install on (this device, the minutes tru_platform estimates, the
conversion "automatic") . Tools (tru_tools_box.py: there or missing, a tick for each, Install now) . Credits (ticked: every install makes the missing movies, on any device; without the Xbox movies the
credits of the main game stand in) . Extras (only when the release offers some) . Status (INSTALLED / READY / READY AFTER SETUP / NOT READY
of tru_setup.check with one reason; the build plan missing = NOT READY; without a way to the port's exe
the button "Install DLC files only" = --no-exe) . what runs . Install, Show more / Show less, Close . Steps of an
install (scripts/tru_run_steps.py: every step with its state and time, the bar over the whole run, the running step and
how far it is; folded only the bar, the running step and the time left). From the status down nothing scrolls. Every time is mm:ss, from an hour on h:mm:ss (tru_run_steps.clock).
An install, verify, restore or extras run ends with a message window (class MessageWindow): how it ended, where, how
long, what next - or the step it stopped in, the reason and the log.
Show more: only the DLC files (--no-exe), language versions (--languages / --no-languages), title update
(--xbox-tu), Check, Verify, Apply extras, Restore, Open log, Troubleshooting (Windows only) and the log.
Install on a device over ssh (Steam Machine / Steam Deck; Settings -> Devices, only with the tick "Allow ssh"): the
link "Connect a device" (tru_device_dialog.py) logs in with user and password or a key and starts the QuickCheck. The
section "Install on" names the device, QuickCheck measures it (tru_remote.quickcheck), the ways "the device builds
itself" / "this PC builds, then copies" are radio buttons with the minutes of tru_platform.place and where the numbers
come from, "both build a part" stays grey with its reason. "Install on the device" runs tru_remote.pc_copy_run or
device_run: every step with its output in the log (device: ...), the progress, the device's own check at the end in the
window; the run's files (device state, build, export, result.json) in <work folder>/device_runs/<host>_<time>.
The window opens at most MAX_HEIGHT high (980 px with its title bar, less on a small screen) and keeps its size: the content fills it, the
sections scroll, status, steps and buttons keep their place under them; only the player pulls it larger or smaller.
While the check runs a cover with a loading circle lies over the sections and takes the clicks.
Settings (own window, tabs): General (language, appearance like the system / dark / light) . Devices (this device or
a device over ssh: host, user, key file as a path, port, "Allow ssh", the game folder and Xbox
files there, where to build, Check connection) . Build
(conversion automatic / numpy = TRU_NO_NATIVE=1 for the install process only; processes automatic /
a number = --jobs) . Tools (ffmpeg, clang, Steamless output; ask before every download: the question before
an install names what is missing and will be downloaded, fetch_question; without the tick it is downloaded unasked) .
Locations (shown only) . Expert (--reinstall, --rebuild-all, --offline, --timing, --allow-cheats, --dlc1-only,
--no-exe-migrate, the folder of an old kit; without one the build plan of the port is used).

Stored: OK in the settings dialog, and what the player chooses in the main window at once (WINDOW_DEFAULTS: folders,
way, ticks, Show more; the next start shows the same). Only the gui_... keys of the settings file of tools/settings.py
(trudlc.settings.json in the repository; another file with TRUDLC_SETTINGS or --settings - the same file and rule as
the Windows converter installer/windows/Invoke-TruConverter.ps1). Every other key stays as it is; the file before is
kept as <file>.before_gui_<time> (for the choices of the main window once per session). Start folders: --game / --dlc,
the folder chosen last time when it is still there (else the window says that it is gone), game_dir / xbox_dlc_dir.

"Automatic" takes the fastest way with the same result: the native C library before numpy (tru_find), one process per
physical core, as many big files at a time as the free memory holds (install_dlc.py). Appearance "like the system": Windows registry
AppsUseLightTheme, macOS AppleInterfaceStyle, KDE kdeglobals (~/.config, ~/.config/kdedefaults, /etc/xdg: the colour
scheme name, else its window background), GTK_THEME, GNOME gsettings color-scheme; nothing found = dark.

The check runs at start (read only). Install and Restore ask first; a running game is closed only after a question
(and forced only after a second one). Without tkinter it says so and names the terminal mode (install_dlc.py --wizard).

  python -I scripts/tru_setup_gui.py [--game G] [--dlc D] [--kit K] [--lang en|de|it|fr|es] [--theme system|light|dark]
         [--settings FILE] [--allow-cheats] [--no-exe] [--no-check] [--no-discover] [--close-after S]
         [--geometry-out FILE] [--shot FILE]
  python -I scripts/tru_setup_gui.py --selftest [--settings FILE] [--shots DIR --close-after S]

--no-discover: no search for games (only --game); --close-after closes the window itself after S seconds;
--geometry-out writes the screen rectangle of the window (x y w h, physical pixels); --shot writes the window as a PNG
once the check is done (Windows: the window's own pixels through PrintWindow, never the screen around it). The self
test builds every part hidden in every language and theme; with --shots it shows them and writes one PNG per state.
"""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import json
import os
import queue
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
import zlib
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import run_log  # noqa: E402
import tru_device_dialog  # noqa: E402
import tru_language_box  # noqa: E402
import tru_login  # noqa: E402
import tru_net as N  # noqa: E402
import tru_platform as P  # noqa: E402
import tru_remote as T  # noqa: E402
import tru_run_steps as R  # noqa: E402
import tru_setup as S  # noqa: E402
import tru_modloader as L  # noqa: E402
import tru_native  # noqa: E402
import tru_tools  # noqa: E402
import tru_tools_box  # noqa: E402
import tru_update as U  # noqa: E402

try:
    import tkinter as tk
    from tkinter import filedialog, font as tkfont, messagebox, ttk
except ImportError as _tk_error:                     # handled in main(): a clear message, then the terminal mode
    tk = None
    TK_ERROR = str(_tk_error)
else:
    TK_ERROR = ''

PALETTES = {
    'light': dict(bg='#f3f3f3', fg='#1b1b1b', field='#ffffff', accent='#0b5cad', muted='#5f6368', button='#e1e1e1',
                  select='#cde3f8', ok='#1e7d32', bad='#b3261e', warn='#8a5a00', warn_bg='#fff4ce'),
    'dark': dict(bg='#1f2023', fg='#e8eaed', field='#2b2c30', accent='#8ab4f8', muted='#9aa0a6', button='#3c4043',
                 select='#394457', ok='#81c995', bad='#f28b82', warn='#fdd663', warn_bg='#3a3221'),
}
INSTALLER = HERE / 'install_dlc.py'
DEVICE_PLATFORM = 'linux-x86_64'                       # the native library a device over ssh takes (tru_native.FILES)
DIAGNOSIS = S.REPO / 'tools' / 'win_diag' / 'Get-TruDiagnosis.ps1'
SETTINGS_TOOL = S.REPO / 'tools' / 'settings.py'
SETTINGS_NAME = 'trudlc.settings.json'
WRAP = 640                                            # text width of the main window (pixels)
SPEECH = ('EN', 'FR', 'DE', 'IT', 'ES')              # the speech languages of install_dlc.py --languages (its default)
CREDIT_SOURCES = ('credits_DLC1.wmv', 'credits_DLC2.wmv')
COSTUMES = ('pack1.000', 'pack2.000')
OK_STATES = S.DLC_GOOD
CREDITS_WARN = ('no_wmv',)                              # credits states with the section in the warning colour
TICK, CROSS = '✔', '✖'
TABS = ('general', 'devices', 'build', 'tools', 'places', 'expert')
FIXED_BY_INSTALL = {'steam_restored', 'record_bad'}  # NOT READY that installing again repairs: Install stays on
MAX_HEIGHT = 980                                      # the window opens at most this high (with its title bar)
SCREEN_REST = 60                                      # and leaves so much of the screen free (task bar)
FRAME_HEIGHT = 40                                     # title bar and frame of the window around its content (pixels)
GAME_NAME = 'Tomb Raider: Underworld'                 # the title of a window too narrow for Gui.Title
START_WIDTH = 760                                     # the size the window opens with; its content never changes it
MIN_SIZE = (620, 560)                                 # the player can pull it larger, and smaller down to this
STATUS_LINES = 2                                      # room kept for the status reason, so the parts below stay put
LOCK_S = 60                                           # the cover over the sections during a check opens at the latest then
SETTLE_MS = 150                                       # the sections take a new width when the edge rests so long
TABLE_HEAD = ('write', 'small', 'read', 'free')          # the columns of the measured values (Gui.Table.*)
TABLE_ROWS = 3                                        # network, work folder, game
SLOW_ROWS = {'game_drive': 'game', 'work_drive': 'work', 'storage': 'game', 'unknown': ''}    # else the network
SPIN_MS = 15                                          # one step of the loading circle (about 60 a second)
CHECK_WORKER = '--check-worker'                       # this file as the process that runs the check (check_worker)
CHECK_MARK = 'TRU-CHECK-RESULT '                      # its result line starts with this
WAYS = ('device', 'pc_copy', 'mix')                   # tru_platform.PLACE_OPTIONS: where to build for a device
QUICKCHECK_DIR = '~/trudlc_quickcheck'
FLASH_S = 4.0                                         # the end of a run stays highlighted this long (line above the buttons)
# the buttons that start a run: grey while any run is active; the pressed one says it runs (text key; '' = its own)
RUN_BUTTONS = {'install': '', 'quickcheck': 'Gui.Dev.QuickCheck', 'fix_no_exe': 'Gui.InstallDlcOnly', 'btn_check': 'Check',
               'btn_verify': 'Verify', 'btn_extras': 'Gui.ApplyExtras', 'btn_restore': 'Restore',
               'btn_diagnose': 'Diagnose', 'tools_button': 'Gui.Tools.Install'}
MAX_STEPS = max(len(steps) for steps in R.KINDS.values())     # the step list: so many lines are built, once
STEP_ROWS = (MAX_STEPS + 1) // 2                      # they stand in two columns
STEP_SIGNS = {R.OPEN: '○', R.RUNNING: '▶', R.DONE: '✓', R.FAILED: '✗', R.SKIPPED: '-'}
STEP_STYLES = {R.OPEN: 'Muted.TLabel', R.RUNNING: 'Busy.TLabel', R.DONE: 'Ok.TLabel', R.FAILED: 'Bad.TLabel',
               R.SKIPPED: 'Muted.TLabel'}
# runs whose end gets the message window (a check and a QuickCheck only fill the window)
MESSAGE_RUNS = ('install', 'device', 'verify', 'restore', 'extras')

# ------------------------------------------------------------------ settings (the gui_ keys of the settings file)
GUI_DEFAULTS = dict(gui_language='system', gui_theme='system', gui_conversion='auto', gui_jobs=0,
                    gui_ffmpeg='', gui_clang='', gui_exe_source='', gui_ask_download=True,
                    gui_reinstall=False, gui_rebuild_all=False, gui_offline=False, gui_timing=False,
                    gui_allow_cheats=False, gui_dlc1_only=False, gui_no_exe_migrate=False, gui_kit='',
                    gui_target='this', gui_ssh_host='', gui_ssh_user='', gui_ssh_key='',
                    gui_ssh_port=0, gui_ssh_allow=False, gui_build_place='proposal', gui_device_game='',
                    gui_device_dlc='', gui_tu='', gui_updates=True)
# what the player chooses in the main window itself, written at once (not in the settings dialog): folders, the way for
# a device ('' = as proposed), ticks. gui_credits auto = on whenever they can be built; gui_speech = the ticked speech
# languages; gui_extras = the extras whose tick differs from its default, '+id' / '-id'
WINDOW_DEFAULTS = dict(gui_game='', gui_dlc='', gui_way='', gui_no_exe=False, gui_credits='auto',
                       gui_speech=','.join(SPEECH), gui_extras='', gui_more=False, gui_library=True, gui_steps=True,
                       gui_tools_off='')
STORED = dict(GUI_DEFAULTS, **WINDOW_DEFAULTS)
GUI_CHOICES = dict(gui_language=('system',) + S.LANGUAGES, gui_theme=('system', 'dark', 'light'),
                   gui_conversion=('auto', 'numpy'),
                   gui_target=('this', 'ssh'), gui_build_place=('proposal', 'device', 'pc_copy'),
                   gui_way=('', 'device', 'pc_copy'), gui_credits=('auto', 'on', 'off'))
EXPERT_FLAGS = (('gui_reinstall', '--reinstall'), ('gui_rebuild_all', '--rebuild-all'), ('gui_offline', '--offline'),
                ('gui_timing', '--timing'), ('gui_allow_cheats', '--allow-cheats'), ('gui_dlc1_only', '--dlc1-only'),
                ('gui_no_exe_migrate', '--no-exe-migrate'))
TOOL_PATHS = (('gui_ffmpeg', '--ffmpeg', 'file'), ('gui_clang', '--clang', 'folder'),
              ('gui_exe_source', '--exe-source', 'file'))


def settings_module():
    """tools/settings.py of this checkout (None when the folder ships without it)"""
    if not SETTINGS_TOOL.is_file():
        return None
    spec = importlib.util.spec_from_file_location('trudlc_settings', SETTINGS_TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def settings_file(explicit: str | None = None) -> Path:
    """the settings file: --settings, else TRUDLC_SETTINGS, else trudlc.settings.json in the repository (the rule of
    tools/settings.py settings_path)"""
    module = settings_module()
    if module is not None:
        return Path(module.settings_path(explicit))
    return Path(explicit or os.environ.get('TRUDLC_SETTINGS') or S.REPO / SETTINGS_NAME)


def read_settings(path: Path) -> tuple[dict, str | None]:
    """the whole file as written (comment keys included) and an error text ({} without a file)"""
    if not path.is_file():
        return {}, None
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        return {}, str(exc)
    if not isinstance(data, dict):
        return {}, 'the file does not hold one JSON object'
    return data, None


def gui_values(raw: dict) -> dict:
    """the window settings and choices from the file: each gui_ key with a valid value, else its default"""
    out = dict(STORED)
    for key, default in STORED.items():
        if key in raw and _valid(key, raw[key], default):
            out[key] = float(raw[key]) if isinstance(default, float) else raw[key]
    return out


def _valid(key: str, value: object, default: object) -> bool:
    """True when value fits the key (a choice, a bool, a count >= 0, a number > 0, a text)"""
    if key in GUI_CHOICES:
        return value in GUI_CHOICES[key]
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, int):
        return isinstance(value, int) and not isinstance(value, bool) and value >= 0
    if isinstance(default, float):
        return isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0
    return isinstance(value, str)


def save_gui_settings(path: Path, values: dict, stamp: str | None = None,
                      keep: bool = True) -> tuple[list[str], Path | None]:
    """write the gui_ keys into the settings file when one of them differs from what the file says now; every other
    key and its place stay; the file before is kept as <file>.before_gui_<stamp> (keep). Returns (changed keys,
    backup)"""
    raw, error = read_settings(path)
    if error:
        raise ValueError('%s is not readable as JSON, left as it is: %s' % (path, error))
    current = gui_values(raw)
    values = dict(current, **values)
    changed = [key for key in STORED if values[key] != current[key]]
    if not changed:
        return [], None
    merged = dict(raw)
    merged.update({key: values[key] for key in STORED})
    backup = None
    if keep and path.is_file():
        backup = path.with_name('%s.before_gui_%s' % (path.name, stamp or time.strftime('%Y%m%d_%H%M%S')))
        shutil.copy2(path, backup)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + '.gui_tmp')
    temp.write_text(json.dumps(merged, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')   # no BOM: settings.py
    os.replace(temp, path)
    return changed, backup


def start_folder(key: str, path: Path) -> str:
    """game_dir / xbox_dlc_dir of the settings file (environment TRUDLC_<KEY> first, as tools/settings.py reads it)"""
    module = settings_module()
    if module is None:
        return ''
    try:
        value, _origin = module.lookup(key, None, str(path))
    except (SystemExit, KeyError, OSError):
        return ''
    return value or ''


# ------------------------------------------------------------------ appearance of the system
def query_command(command: list[str]) -> tuple[int | None, str, str]:
    """(exit code or None when the command is missing / fails to start, stdout, stderr) of a short query"""
    try:
        done = subprocess.run(command, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=5,
                              check=False)
    except (OSError, subprocess.SubprocessError):
        return None, '', ''
    return done.returncode, done.stdout, done.stderr


def system_theme_info(os_name: str = os.name, sys_platform: str = sys.platform, env: dict | None = None,
                      query: Callable[[list[str]], tuple[int | None, str, str]] = query_command,
                      windows_light: Callable[[], int | None] | None = None,
                      kde_files: list[Path] | None = None) -> tuple[str, str]:
    """('dark' | 'light', where it came from): Windows registry, macOS, KDE kdeglobals, GTK_THEME, gsettings
    color-scheme; 'dark' when none of them says it"""
    env = os.environ if env is None else env
    if os_name == 'nt':
        found = windows_theme(windows_light or apps_use_light_theme)
    elif sys_platform == 'darwin':
        found = mac_theme(query)
    else:
        found = (kde_theme(kde_places() if kde_files is None else kde_files) or gtk_theme(env)
                 or gnome_theme(query))
    return found or ('dark', 'nothing found')


def apps_use_light_theme() -> int | None:
    """AppsUseLightTheme of the current user (None when it is not there)"""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            'Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize') as key:
            return int(winreg.QueryValueEx(key, 'AppsUseLightTheme')[0])
    except (OSError, ValueError):
        return None


def windows_theme(reader: Callable[[], int | None]) -> tuple[str, str] | None:
    """the Windows app mode (registry)"""
    value = reader()
    if value is None:
        return None
    return ('light' if value else 'dark'), 'Windows AppsUseLightTheme=%d' % value


def mac_theme(query: Callable[[list[str]], tuple[int | None, str, str]]) -> tuple[str, str] | None:
    """macOS: AppleInterfaceStyle Dark, or not set (= light); None when 'defaults' does not answer"""
    code, out, err = query(['defaults', 'read', '-g', 'AppleInterfaceStyle'])
    if code is None:
        return None
    if out.strip() == 'Dark':
        return 'dark', 'macOS AppleInterfaceStyle=Dark'
    if code != 0 and 'does not exist' in err:
        return 'light', 'macOS AppleInterfaceStyle not set'
    return None


def kde_places(home: Path | None = None) -> list[Path]:
    """the kdeglobals files in the order KDE reads them: the user's, the look-and-feel defaults (Plasma 5.27+), the
    system's"""
    home = home or Path.home()
    return [home / '.config' / 'kdeglobals', home / '.config' / 'kdedefaults' / 'kdeglobals',
            Path('/etc/xdg/kdeglobals')]


def ini_sections(text: str) -> dict[str, dict[str, str]]:
    """[section] key=value of an INI text (KDE config files)"""
    sections: dict[str, dict[str, str]] = {}
    current = sections.setdefault('', {})
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('[') and line.endswith(']'):
            current = sections.setdefault(line[1:-1], {})
        elif '=' in line and not line.startswith('#'):
            key, _, value = line.partition('=')
            current[key.strip()] = value.strip()
    return sections


def kde_theme(files: list[Path]) -> tuple[str, str] | None:
    """KDE: the colour scheme name says dark / light, else the window background of the scheme (SteamOS: 'Vapor')"""
    for path in files:
        sections = ini_sections(S.read_text(path))
        scheme = sections.get('General', {}).get('ColorScheme', '')
        for word in ('dark', 'light'):
            if word in scheme.lower():
                return word, 'KDE %s ColorScheme=%s' % (path, scheme)
        colour = [int(c) for c in re.findall(r'\d+', sections.get('Colors:Window', {}).get('BackgroundNormal', ''))[:3]]
        if len(colour) == 3:
            light = 0.299 * colour[0] + 0.587 * colour[1] + 0.114 * colour[2] >= 128
            return ('light' if light else 'dark'), 'KDE %s ColorScheme=%s, window background %s' % (
                path, scheme or '-', ','.join(map(str, colour)))
    return None


def gtk_theme(env: dict) -> tuple[str, str] | None:
    """GTK_THEME (e.g. Adwaita:dark)"""
    value = env.get('GTK_THEME', '')
    if not value:
        return None
    return ('dark' if 'dark' in value.lower() else 'light'), 'GTK_THEME=%s' % value


def gnome_theme(query: Callable[[list[str]], tuple[int | None, str, str]]) -> tuple[str, str] | None:
    """gsettings color-scheme prefer-dark / prefer-light ('default' says nothing)"""
    _code, out, _err = query(['gsettings', 'get', 'org.gnome.desktop.interface', 'color-scheme'])
    for word in ('dark', 'light'):
        if 'prefer-' + word in out:
            return word, 'gsettings color-scheme=prefer-%s' % word
    return None


def dpi_aware() -> None:
    """Windows: per-monitor DPI awareness, so window coordinates are physical pixels (screenshots)"""
    if os.name != 'nt':
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        return


# ------------------------------------------------------------------ window pictures (Windows, no screen grab)
def keep_pixels(root: 'tk.Tk') -> None:
    """Windows: Tk's windows are made with "draw everything again on every change of size" (class styles CS_HREDRAW,
    CS_VREDRAW); without it only what changed is drawn (forty labels, one step in height: 116 -> 40 ms)"""
    if os.name != 'nt':
        return
    import ctypes
    user = ctypes.windll.user32
    user.GetAncestor.restype, user.GetAncestor.argtypes = ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_uint]
    read = getattr(user, 'GetClassLongPtrW', user.GetClassLongW)     # the Ptr names exist only in 64-bit Windows
    write = getattr(user, 'SetClassLongPtrW', user.SetClassLongW)
    read.restype, read.argtypes = ctypes.c_size_t, [ctypes.c_void_p, ctypes.c_int]
    write.restype, write.argtypes = ctypes.c_size_t, [ctypes.c_void_p, ctypes.c_int, ctypes.c_size_t]
    root.update_idletasks()
    for handle in (user.GetAncestor(root.winfo_id(), 2), root.winfo_id()):      # GA_ROOT = the frame of the window
        style = read(handle, -26)                      # GCL_STYLE
        if style & 3:
            write(handle, -26, style & ~3)


def window_png(widget: 'tk.Misc', path: Path) -> str | None:
    """the top-level window of widget as a PNG through PrintWindow (the window's own pixels, cut to its visible frame);
    None when written, else why not"""
    if os.name != 'nt':
        return 'window pictures need Windows (PrintWindow)'
    import ctypes
    from ctypes import wintypes
    widget.update_idletasks()
    widget.update()
    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    handle = ctypes.c_void_p
    user32.GetAncestor.restype = handle
    user32.GetAncestor.argtypes = [handle, ctypes.c_uint]
    user32.GetWindowDC.restype = handle
    user32.GetWindowDC.argtypes = [handle]
    user32.ReleaseDC.argtypes = [handle, handle]
    user32.PrintWindow.argtypes = [handle, handle, ctypes.c_uint]
    user32.GetWindowRect.argtypes = [handle, ctypes.POINTER(wintypes.RECT)]
    gdi32.CreateCompatibleDC.restype = handle
    gdi32.CreateCompatibleDC.argtypes = [handle]
    gdi32.CreateCompatibleBitmap.restype = handle
    gdi32.CreateCompatibleBitmap.argtypes = [handle, ctypes.c_int, ctypes.c_int]
    gdi32.SelectObject.restype = handle
    gdi32.SelectObject.argtypes = [handle, handle]
    gdi32.DeleteObject.argtypes = [handle]
    gdi32.DeleteDC.argtypes = [handle]
    gdi32.GetDIBits.argtypes = [handle, handle, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p,
                                ctypes.c_uint]
    hwnd = user32.GetAncestor(widget.winfo_id(), 2)                      # GA_ROOT
    outer, frame = wintypes.RECT(), wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(outer))
    if ctypes.windll.dwmapi.DwmGetWindowAttribute(handle(hwnd), 9, ctypes.byref(frame), ctypes.sizeof(frame)) != 0:
        frame = outer                                                    # 9 = DWMWA_EXTENDED_FRAME_BOUNDS
    width, height = outer.right - outer.left, outer.bottom - outer.top
    window_dc = user32.GetWindowDC(hwnd)
    memory_dc = gdi32.CreateCompatibleDC(window_dc)
    bitmap = gdi32.CreateCompatibleBitmap(window_dc, width, height)
    old = gdi32.SelectObject(memory_dc, bitmap)
    try:
        if not user32.PrintWindow(hwnd, memory_dc, 2):                   # PW_RENDERFULLCONTENT
            return 'PrintWindow failed'
        pixels = _dib_pixels(gdi32, memory_dc, bitmap, width, height)
    finally:
        gdi32.SelectObject(memory_dc, old)
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(memory_dc)
        user32.ReleaseDC(hwnd, window_dc)
    box = (frame.left - outer.left, frame.top - outer.top, frame.right - frame.left, frame.bottom - frame.top)
    write_png(path, *_crop_bgra(pixels, width, box))
    return None


def _dib_pixels(gdi32: object, memory_dc: object, bitmap: object, width: int, height: int) -> bytes:
    """the bitmap as top-down BGRA bytes (GetDIBits, 32 bit)"""
    import ctypes
    from ctypes import wintypes

    class BitmapInfoHeader(ctypes.Structure):
        """BITMAPINFOHEADER"""
        _fields_ = [('biSize', wintypes.DWORD), ('biWidth', wintypes.LONG), ('biHeight', wintypes.LONG),
                    ('biPlanes', wintypes.WORD), ('biBitCount', wintypes.WORD), ('biCompression', wintypes.DWORD),
                    ('biSizeImage', wintypes.DWORD), ('biXPelsPerMeter', wintypes.LONG),
                    ('biYPelsPerMeter', wintypes.LONG), ('biClrUsed', wintypes.DWORD),
                    ('biClrImportant', wintypes.DWORD)]

    header = BitmapInfoHeader(ctypes.sizeof(BitmapInfoHeader), width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
    buffer = ctypes.create_string_buffer(width * height * 4)
    gdi32.GetDIBits(memory_dc, bitmap, 0, height, buffer, ctypes.byref(header), 0)
    return buffer.raw


def _crop_bgra(pixels: bytes, width: int, box: tuple[int, int, int, int]) -> tuple[int, int, bytes]:
    """(width, height, RGB bytes) of the box (left, top, width, height) of a top-down BGRA picture"""
    left, top, box_w, box_h = box
    rows = bytearray()
    for row in range(top, top + box_h):
        start = (row * width + left) * 4
        rows += pixels[start:start + box_w * 4]
    rgb = bytearray(box_w * box_h * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = rows[2::4], rows[1::4], rows[0::4]
    return box_w, box_h, bytes(rgb)


def write_png(path: Path, width: int, height: int, rgb: bytes) -> None:
    """an RGB picture as PNG (standard library: zlib)"""
    def chunk(tag: bytes, data: bytes) -> bytes:
        """one PNG chunk with its CRC"""
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xffffffff)
    stride = width * 3
    raw = b''.join(b'\x00' + rgb[row * stride:(row + 1) * stride] for row in range(height))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
                     + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))


# ------------------------------------------------------------------ files and folders
def open_path(path: Path) -> None:
    """open a file or folder with the system's program (the log)"""
    if os.name == 'nt':
        os.startfile(str(path))                        # noqa: S606 (a log file or folder of this run)
        return
    subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', str(path)])


def work_dir(env: dict | None = None) -> Path:
    """the launcher's work folder (venv, logs): TRU_INSTALLER_HOME, else the folder of the default logs folder"""
    env = os.environ if env is None else env
    if env.get('TRU_INSTALLER_HOME'):
        return Path(env['TRU_INSTALLER_HOME'])
    return run_log.log_dir({k: v for k, v in env.items() if k != run_log.ENV_DIR}).parent


def ssh_target(values: dict) -> 'T.Target | None':
    """the device of the Devices settings (host, user, key file as a path, port); None without a host"""
    host = str(values.get('gui_ssh_host') or '').strip()
    if not host:
        return None
    user = str(values.get('gui_ssh_user') or '').strip()
    if user and '@' not in host:
        host = '%s@%s' % (user, host)
    return T.Target(host, str(values.get('gui_ssh_key') or '').strip() or None, int(values.get('gui_ssh_port') or 0) or None)


def window_finding(finding: dict, tr: 'S.Texts') -> str:
    """a finding in the window's words: Gui.Problem.<code> when the window has its own text (its buttons and settings
    instead of the command line switches), else the text of the check"""
    key = 'Gui.Problem.' + finding['code']
    if not tr.has(key):
        return S.finding_text(finding, tr)
    parts = finding.get('parts')
    args = [S.part_text(window_part(part, tr), tr) for part in parts] if parts is not None else finding['args']
    return tr.get(key, *args)


def window_part(part: object, tr: 'S.Texts') -> object:
    """an argument of a finding in the window's words: what to do about tru.exe step by step (Gui.ExeMsg.<code>)
    instead of the command line message with its md5 values (Setup.ExeMsg.<code>, log and check)"""
    if not isinstance(part, dict) or not str(part.get('key', '')).startswith('Setup.ExeMsg.'):
        return part
    key = 'Gui.' + part['key'][len('Setup.'):]
    return dict(part, key=key) if tr.has(key) else part


def way_inputs(pc_dlc: str, device_dlc: str) -> str:
    """where the Xbox files are for tru_platform.place: pc / device / both"""
    if pc_dlc and device_dlc:
        return 'both'
    return 'device' if device_dlc else 'pc'


def compute_place(quick: dict, pc_hw: dict | None, inputs: str, end_credits: bool = False) -> tuple[dict | None, dict]:
    """tru_platform.place from a QuickCheck (the device's measured hardware, copy speed, free space) and this PC's
    hardware; (None, {}) when the QuickCheck has no measured copy or no hardware of the device. measured = which
    build estimates rest on a measured encoder speed (else they are assumed from the cores). end_credits: "this PC
    builds" builds the end credits too; the steps around the copy always count (P.PC_COPY_REST_S)"""
    device_hw = quick.get('hardware') or {}
    if not quick.get('copy_mb_s') or not device_hw or device_hw.get('error'):
        return None, {}
    free = quick.get('game_free_mb') if quick.get('game_free_mb') is not None else quick.get('free_mb')
    try:                                               # the build lands in the game folder: its free space counts
        place = P.place(device_hw, pc_hw, quick['copy_mb_s'], inputs, free, credits=end_credits,
                        rest_s=P.PC_COPY_REST_S)
        device, pc = P.build_estimate(device_hw), P.build_estimate(pc_hw) if pc_hw else None
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None, {}
    return place, dict(device=device['measured'], pc=bool(pc) and pc['measured'], device_workers=device['workers'],
                       pc_workers=(pc or {}).get('workers'), device_why=measure_reason(quick))


def measure_reason(quick: dict) -> str:
    """why the device's encoder speed was not measured (the QuickCheck could not run the encoder there), '' when it
    was: a missing module first ("No module named 'numpy'"), else the error of the measurement, shortened"""
    hw = quick.get('hardware') or {}
    bench = hw.get('bench') or {}
    if bench.get('backend'):
        return ''
    text = ' '.join(str(x) for x in (bench.get('error'), hw.get('error'), hw.get('measure_log')) if x)
    module = re.search(r"No module named '?[\w.]+'?", text)
    if module:
        return module.group(0)
    info = quick.get('info') or {}
    if not text and 'numpy' in info and not info['numpy']:
        return "No module named 'numpy'"               # the device's own answer: no numpy for the measurement
    return text.strip()[-160:]


# ------------------------------------------------------------------ the window
class SetupWindow:
    """the installer window, built once (build); afterwards refresh() puts every state into the same widgets (texts,
    ticks, states, shown / hidden). A language switch loads the other language file and sets every bound text again
    (relabel), a design switch configures the ttk styles and the few plain tk widgets again (repaint): like WPF
    resources, nothing is destroyed and built again"""

    def __init__(self, root: 'tk.Tk', args: argparse.Namespace, hw: dict | None = None) -> None:
        """settings file, language, theme and fields (options first, then the settings file, then the system)"""
        self.root = root
        self.args = args
        self.settings_path = settings_file(args.settings)
        raw, self.settings_error = read_settings(self.settings_path)
        self.prefs = gui_values(raw)
        self.theme_info = system_theme_info()
        self.lang = args.lang or self.pref_language()
        self.theme = self.resolve_theme()
        self.tr = S.Texts(self.lang)
        self.style = ttk.Style(root)
        self.style.theme_use('clam')
        self.os_name = os.name
        self.gone: dict[str, str] = {}                 # remembered folders that are not there any more (said under them)
        self.game = tk.StringVar(value=self.start_value(args.game, 'gui_game', 'game_dir'))
        self.dlc = tk.StringVar(value=self.start_value(args.dlc, 'gui_dlc', 'xbox_dlc_dir'))
        self.tu = tk.StringVar(value=self.prefs['gui_tu'])    # remembered; found near the DLC folder by a check
        self.library = tk.BooleanVar(value=bool(self.prefs['gui_library']))   # fetch the native library with the install
        off = self.prefs['gui_tools_off'].split(',')
        self.tool_ticks = {code: self.library if code == 'native' else tk.BooleanVar(value=code not in off) for code in tru_tools_box.CODES}
        self.no_exe = tk.BooleanVar(value=bool(args.no_exe or self.prefs['gui_no_exe']))   # --no-exe in Check and Install
        self.credits = tk.BooleanVar(value=False)
        self.credits_shown = ''                        # the credits state the tick was set for (refresh_credits)
        spoken = self.prefs['gui_speech'].split(',')
        self.speech = {code: tk.BooleanVar(value=code in spoken) for code in SPEECH}
        self.more = bool(self.prefs['gui_more'])
        self.kept_before = False                       # the settings file of before this session's choices is kept once
        self.report: dict | None = None
        self.hw = hw
        self.estimate: dict | None = None
        self.credits_in_game = False
        self.checking = False
        self.check_apart = True                        # the check in its own process (the self test: in this one)
        self.steps: 'R.RunSteps | None' = None         # the steps of the install that runs or ran last (tru_run_steps)
        self.installed: dict | None = None             # the last good install of this session: target, game, seconds
        self.stopped: dict | None = None               # the message of the last install when it did not get through
        self.nothing = False                           # the check of the install that runs found nothing to do (run_command)
        self.message: dict | None = None               # what the message window says (kept for a language switch)
        self.recheck = False
        self.games: list[str] = []
        self.quick: dict | None = None                 # the last QuickCheck of the device (tru_remote.quickcheck)
        self.place: dict | None = None                 # tru_platform.place for it, and which estimates were measured
        self.measured: dict = {}
        self.place_for: tuple | None = None            # what self.place was computed for (update_place)
        self.way = tk.StringVar(value='')              # the way chosen in the window: device / pc_copy
        self.way.trace_add('write', lambda *_args: self.on_way())
        self.device_result: dict | None = None         # the last run on the device (pc_copy_run / device_run)
        self.extra_vars: dict[str, 'tk.BooleanVar'] = {}
        self.extra_default: dict[str, bool] = {}       # the tick of an extra nobody touched
        self.lines: 'queue.Queue[object]' = queue.Queue()
        self.busy = False
        self.log_text: list[str] = []
        self.log: 'tk.Text | None' = None
        self.widgets: dict[str, object] = {}
        self.dialog: SettingsDialog | None = None
        self.login: tru_device_dialog.DeviceDialog | None = None
        self.device_folder = work_dir()                # the last device is remembered here, also for a newer installer folder
        self.passwords: dict[tuple, str] = {}          # (host, port): password, only while this window is open
        self.missing_keys: set[tuple[str, str]] = set()      # (language, key) without a text: the self test reads it
        self.wrapped: list[tuple[object, int]] = []    # (label, pixels less than the sections' width): wraps with it
        self.wrap_width = 0                            # the width the labels wrap for now
        self.update: dict | None = None                # the answer of tru_update.check
        self.settled = 0                               # the width the edge rested at last (settle)
        self.settle_timer: str | None = None           # it runs while the edge is being pulled
        self.fit_waiting = False                       # fit_scroll is asked for and has not run yet (fit_soon)
        self.line_pixels = 0                           # the height of a text line (line_height)
        self.cover_since: float | None = None          # the cover with the loading circle shows since then
        self.builds = 0                                # full builds of the window: one at the start (the self test counts)
        self.bound: list[tuple[object, Callable[[], None]]] = []     # texts set again on a language switch
        self.keyed: list[tuple[object, str, str, tuple]] = []         # (widget, option, key, args) of the bound texts
        self.painted: list[tuple[object, Callable[[], None]]] = []   # plain tk widgets coloured again on a design switch
        self.arranged: dict[str, list[object]] = {}    # the widgets shown in a frame, in order (arrange)
        self.extra_boxes: dict[str, 'ttk.Checkbutton'] = {}
        self.run: dict | None = None                   # the run active now: what, the button pressed, its start
        self.run_lines: list[str] = []                 # the log lines of the run (the reason when it stops)
        self.run_end: object = None                    # its exit code, or the text of an error of the window itself
        self.run_host = ''                             # the device of the install over ssh that runs or ran last
        self.pending_check = False                     # a check asked for during a run: it starts when the run ends
        self.activity: dict = {}                       # the last run that ended: what, seconds, result(), highlighted until
        self.root.protocol('WM_DELETE_WINDOW', self.on_close)
        self.build()
        self.write(self.tr.get('Gui.SystemTheme', '%s (%s)' % self.theme_info))
        if self.settings_error:
            self.write(self.tr.get('Gui.SettingsUnreadable', self.settings_path, self.settings_error))
        for key, folder in self.gone.items():
            self.write(self.tr.get('Gui.Gone', self.tr.get('Gui.Browse.What.' + key[4:]), folder))
        self.root.after(100, self.pump)

    # ---------------------------------------------------------- choices
    def start_value(self, option: str | None, key: str, setting: str) -> str:
        """a folder at the start: the option, the folder chosen last time (when it is still there), the setting"""
        kept = self.prefs[key]
        if option or not kept:
            return option or start_folder(setting, self.settings_path)
        if os.path.isdir(kept):
            return kept
        self.gone[key] = kept
        return start_folder(setting, self.settings_path)

    def remember(self, **choices: object) -> None:
        """keep choices of the main window (WINDOW_DEFAULTS keys) in the settings file at once, so the next start shows
        them again; written only when they differ, the file of before the first one of a session is kept"""
        if self.settings_error or all(self.prefs[key] == value for key, value in choices.items()):
            return
        self.prefs.update(choices)
        try:
            changed, _backup = save_gui_settings(self.settings_path, choices, keep=not self.kept_before)
        except (OSError, ValueError) as exc:
            self.write(self.tr.get('Gui.SaveFailed', exc))
            return
        self.kept_before = self.kept_before or bool(changed)

    def remember_ticks(self) -> None:
        """the ticks of "Contents" and the extras as they are now"""
        off = [('+' if var.get() else '-') + ident for ident, var in sorted(self.extra_vars.items())
               if bool(var.get()) != self.extra_default.get(ident)]
        self.remember(gui_no_exe=bool(self.no_exe.get()), gui_extras=','.join(off),
                      gui_speech=','.join(code for code in SPEECH if self.speech[code].get()))

    def pref_language(self) -> str:
        """the language of the settings, else the system's"""
        return self.prefs['gui_language'] if self.prefs['gui_language'] != 'system' else S.system_language()

    def resolve_theme(self) -> str:
        """--theme, else the setting; 'system' = the appearance of the system (dark when nothing says it)"""
        choice = self.args.theme or self.prefs['gui_theme']
        return self.theme_info[0] if choice == 'system' else choice

    def allow_cheats(self) -> bool:
        """--allow-cheats or the expert setting"""
        return bool(self.args.allow_cheats or self.prefs['gui_allow_cheats'])

    def kit(self) -> str:
        """what the install is built by: --kit, else the kit of the expert setting, else the build plan of the port or a kit near it"""
        return S.recipe_folder(self.args.kit or self.prefs['gui_kit'])

    def kit_text(self) -> str:
        """'' when it is there; else what is missing, where it belongs and where to name another place"""
        kit, tr = self.kit(), self.tr
        if S.recipe_there(kit):
            return ''
        way = (S.REPO / 'kit', tr.get('Gui.Settings'), tr.get('Gui.Tab.expert'), tr.get('Gui.KitLabel'))
        chosen = self.args.kit or self.prefs['gui_kit']
        return tr.get('Gui.KitWrong', kit, *way) if chosen else tr.get('Gui.NeedKit', *way)

    # ---------------------------------------------------------- layout
    def build(self) -> None:
        """build every widget once; the texts and colours are set on them (bind / paint), the states by refresh"""
        self.builds += 1
        self.apply_theme()
        self.bind(self.root, lambda: self.root.title(self.tr.get('Gui.Title')))
        outer = ttk.Frame(self.root, padding=10)
        outer.pack(fill='both', expand=True)
        outer.columnconfigure(0, weight=1)             # rows as high as they need; the sections (row 1) take the rest
        outer.rowconfigure(1, weight=1)
        self.build_header(outer)
        body = self.scroll_area(outer)
        self.build_bottom(outer)
        self.start_size()
        for part in (self.build_game, self.build_dlc, self.build_target, self.build_tools, self.build_credits, self.build_extras,
                     self.build_more):
            part(body)
        self.build_cover()
        self.box = MessageWindow(self)
        self.refresh()
        keep_pixels(self.root)

    def start_size(self) -> None:
        """the size the window opens with (it fits the screen) and the smallest one; from then on only the player changes
        it, nothing the window shows"""
        height = min(MAX_HEIGHT, self.root.winfo_screenheight() - SCREEN_REST) - FRAME_HEIGHT
        width = min(START_WIDTH, self.root.winfo_screenwidth())
        self.root.geometry('%dx%d' % (width, height))
        self.root.minsize(min(MIN_SIZE[0], width), min(MIN_SIZE[1], height))

    def refresh(self) -> None:
        """put the current state into the widgets: texts, ticks, states, which sections and rows are shown"""
        self.refresh_header()
        self.refresh_game()
        self.refresh_dlc()
        self.settle_way()
        self.refresh_credits()                         # before the target: its times count the credits tick
        self.update_place()
        self.refresh_target()
        self.tools.refresh()
        self.refresh_extras()
        self.refresh_status()
        self.refresh_bottom()
        self.refresh_steps()
        self.box.refresh()
        names = ['sec_game', 'sec_dlc', 'sec_target', 'sec_tools', 'sec_credits', 'sec_extras']
        if self.prefs['gui_target'] == 'ssh':          # where it goes first; this PC's folders are only the source
            names = ['sec_target', 'sec_game', 'sec_dlc', 'sec_tools', 'sec_credits', 'sec_extras']
        names += ['sec_content', 'more_buttons', 'sec_log'] if self.more else []
        if not self.extra_vars:                        # nothing on offer: no empty section
            names.remove('sec_extras')
        self.arrange('body', [(self.widgets[name], dict(fill='both' if name == 'sec_log' else 'x', pady=3,
                                                         expand=name == 'sec_log')) for name in names])
        self.refresh_cover()

    # ---------------------------------------------------------- texts and colours (set again, never built again)
    def bind(self, widget: object, apply: Callable[[], None]) -> object:
        """apply(): sets a text of widget from the current language; now and on every language switch"""
        self.bound.append((widget, apply))
        apply()
        return widget

    def tx(self, widget: object, key: str, *args: object, option: str = 'text') -> object:
        """the text key of widget's option (text / title ...): set now and again on a language switch"""
        self.keyed.append((widget, option, key, args))
        return self.bind(widget, lambda: widget.configure(**{option: self.tr.get(key, *args)}))

    def paint(self, widget: object, apply: Callable[[], None]) -> object:
        """apply(): colours a plain tk widget (no ttk style) from the current design; now and on every design switch"""
        self.painted.append((widget, apply))
        apply()
        return widget

    @staticmethod
    def alive(widget: object) -> bool:
        """the widget still exists (a closed settings dialog drops out of the lists)"""
        try:
            return bool(widget.winfo_exists())
        except (tk.TclError, AttributeError):
            return False

    def relabel(self) -> None:
        """every bound text in the current language (main window and an open settings dialog)"""
        self.bound = [(widget, apply) for widget, apply in self.bound if self.alive(widget)]
        self.keyed = [entry for entry in self.keyed if self.alive(entry[0])]
        for _widget, apply in self.bound:
            apply()

    def repaint(self) -> None:
        """the ttk styles and every painted plain tk widget in the current design"""
        self.apply_theme()
        self.painted = [(widget, apply) for widget, apply in self.painted if self.alive(widget)]
        for _widget, apply in self.painted:
            apply()

    def arrange(self, name: str, items: list) -> None:
        """show exactly these widgets of one frame in this order (a widget or (widget, pack options)); the ones shown
        before and not now are hidden, not destroyed; nothing is packed again when the list is the same"""
        rows = [item if isinstance(item, tuple) else (item, {}) for item in items]
        widgets = [widget for widget, _options in rows]
        if self.arranged.get(name) == widgets:
            return
        kept = [widget for widget in self.arranged.get(name, []) if widget in widgets]
        for widget in self.arranged.get(name, []):
            if widget not in widgets:
                widget.pack_forget()
        before = None
        for widget, options in rows:                   # a shown widget keeps showing: packed at its new place, no flash
            place = {'after': before} if before is not None else {'before': kept[0]} if kept and kept[0] is not widget else {}
            fill = 'none' if isinstance(widget, ttk.Label) else 'x'      # a label as wide as its text: not drawn again
            widget.pack(**dict(dict(anchor='w', fill=fill, padx=0, pady=0, expand=False), **options), **place)
            before = widget
        self.arranged[name] = widgets

    def set_text(self, name: str, text: str, style: str | None = None) -> None:
        """the text (and style) of a named widget, only when it differs (no needless redraw)"""
        widget = self.widgets[name]
        if str(widget.cget('text')) != text:
            widget.configure(text=text)
        if style is not None and str(widget.cget('style')) != style:
            widget.configure(style=style)

    def set_language(self, code: str) -> None:
        """switch the language for this session: the other language file, every text set again in place (entries,
        log and states stay; the setting changes only in the settings dialog)"""
        self.missing_keys.update((self.tr.code, key) for key in self.tr.missing)
        self.lang = code
        self.tr = S.Texts(code)
        self.relabel()
        self.refresh()

    def set_theme(self, theme: str) -> None:
        """switch the design: styles and plain widgets coloured again in place"""
        self.theme = theme
        self.repaint()
        self.refresh()

    def scroll_area(self, parent: 'ttk.Frame') -> 'ttk.Frame':
        """the frame for the sections: as wide and high as the window leaves room, it scrolls when they need more"""
        holder = ttk.Frame(parent)
        holder.grid(row=1, column=0, sticky='nsew')
        holder.columnconfigure(0, weight=1)
        holder.rowconfigure(0, weight=1)
        # a wanted height of 1 would stop Tk from laying the frame out once the scroll bar is hidden (seen)
        canvas = tk.Canvas(holder, highlightthickness=0, bd=0, width=100, height=60)
        self.paint(canvas, lambda: canvas.configure(background=PALETTES[self.theme]['bg']))
        bar = ttk.Scrollbar(holder, orient='vertical', command=canvas.yview)
        holder.columnconfigure(1, minsize=bar.winfo_reqwidth())      # its room stays: the width does not jump with it
        canvas.configure(yscrollcommand=bar.set)
        inner = ttk.Frame(canvas)
        item = canvas.create_window((0, 0), window=inner, anchor='nw')
        canvas.grid(row=0, column=0, sticky='nsew')
        inner.bind('<Configure>', self.fit_soon)
        canvas.bind('<Configure>', self.fit_soon)
        canvas.bind('<Enter>', lambda _event: canvas.bind_all('<MouseWheel>', self.on_wheel))
        canvas.bind('<Leave>', lambda _event: canvas.unbind_all('<MouseWheel>'))
        self.widgets.update(scroll=canvas, scrollbar=bar, body=inner, holder=holder)
        self.body_item, self.body_size = item, (0, 0, 0)
        return inner

    def fit_soon(self, _event: 'tk.Event | None' = None) -> None:
        """fit_scroll once after all size changes of this turn: never in the middle of a layout"""
        if not self.fit_waiting:
            self.fit_waiting = True
            self.root.after_idle(self.fit_scroll)

    def fit_scroll(self) -> None:
        """the sections as wide as the canvas and at least as high (the log fills the rest), the texts wrap at that
        width, the scroll bar shows when they are higher. Never changes the size of the window"""
        self.fit_waiting = False
        canvas, bar, inner = (self.widgets[k] for k in ('scroll', 'scrollbar', 'body'))
        width, room = canvas.winfo_width(), canvas.winfo_height()
        if width <= 1:                                 # not laid out yet
            return
        if self.body_size[0] not in (0, width) and width != self.settled:
            self.settle(width)                         # the edge is being pulled: the sections keep their width so long
            width = self.body_size[0]
        self.wrap_texts(width)
        need = inner.winfo_reqheight()
        fill = room if self.more and need < room else 0     # 0 = their own height: only then a higher section is told
        size = (width, fill, max(need, room))
        if size == self.body_size:
            return
        self.body_size = size
        canvas.itemconfigure(self.body_item, width=width, height=fill)
        canvas.configure(scrollregion=(0, 0, width, size[2]))
        if need > room:
            bar.grid(row=0, column=1, sticky='ns')
        else:
            bar.grid_remove()
            canvas.yview_moveto(0)

    def settle(self, width: int) -> None:
        """take this width for the sections once it has not changed for SETTLE_MS (every section and text is laid out
        and drawn again for it, which cannot follow the mouse)"""
        if self.settle_timer is not None:
            self.root.after_cancel(self.settle_timer)

        def rest() -> None:
            """the edge rests"""
            self.settle_timer, self.settled = None, width
            self.fit_scroll()
        self.settle_timer = self.root.after(SETTLE_MS, rest)

    def wrap(self, label: 'ttk.Label', less: int = 24) -> 'ttk.Label':
        """the label wraps at the width of the sections less so many pixels (the frame around it, what is beside it)"""
        self.wrapped.append((label, less))
        return label

    def wrap_texts(self, width: int) -> None:
        """every wrapped label for this width of the sections (only when it changed)"""
        if width == self.wrap_width:
            return
        self.wrap_width = width
        for label, less in self.wrapped:
            label.configure(wraplength=max(120, width - less))

    # ---------------------------------------------------------- the cover while the check runs
    def build_cover(self) -> None:
        """the cover over the sections while the check runs: loading circle, what happens, the seconds. It takes the
        clicks, so nobody changes a folder under a running check"""
        cover = ttk.Frame(self.widgets['holder'])
        middle = ttk.Frame(cover)
        middle.place(relx=0.5, rely=0.45, anchor='center')
        circle = tk.Canvas(middle, width=52, height=52, highlightthickness=0, bd=0)
        ring = circle.create_oval(6, 6, 46, 46, width=5)
        arc = circle.create_arc(6, 6, 46, 46, width=5, style='arc', start=90, extent=-90)
        circle.pack()

        def colours() -> None:
            """the circle in the current design"""
            palette = PALETTES[self.theme]
            circle.configure(background=palette['bg'])
            circle.itemconfigure(ring, outline=palette['field'])
            circle.itemconfigure(arc, outline=palette['accent'])
        self.paint(circle, colours)
        self.tx(ttk.Label(middle, justify='center', wraplength=420), 'Searching').pack(pady=(10, 0))
        time_label = ttk.Label(middle, text='', style='Muted.TLabel')
        time_label.pack()
        self.widgets.update(cover=cover, cover_circle=circle, cover_time=time_label)
        self.cover_arc = arc

    def refresh_cover(self) -> None:
        """shown while a check runs, at most LOCK_S: then the player can go on (the buttons stay grey)"""
        cover = self.widgets['cover']
        if not self.checking:
            self.cover_since = None
            cover.grid_remove()
            return
        if self.cover_since is not None:
            return
        self.cover_since = time.monotonic()
        self.set_text('cover_time', '')
        cover.grid(row=0, column=0, columnspan=2, sticky='nsew')
        cover.tkraise()
        self.spin()

    def spin(self) -> None:
        """the loading circle turns while the cover shows; opens the cover after LOCK_S"""
        if self.cover_since is None or not self.alive(self.widgets['cover']):
            return
        seconds = time.monotonic() - self.cover_since
        if seconds > LOCK_S:
            self.widgets['cover'].grid_remove()        # cover_since stays: this check does not close it again
            return
        self.widgets['cover_circle'].itemconfigure(self.cover_arc, start=90 - seconds * 300 % 360)
        if seconds >= 1:
            self.set_text('cover_time', R.clock(int(seconds)))
        self.root.after(SPIN_MS, self.spin)

    def on_wheel(self, event: 'tk.Event') -> None:
        """the mouse wheel over the sections scrolls them"""
        canvas = self.widgets.get('scroll')
        if canvas is not None and canvas.winfo_exists():
            canvas.yview_scroll(int(-event.delta / 120) or (-1 if event.delta > 0 else 1), 'units')

    def section(self, parent: 'ttk.Frame', key: str, name: str) -> 'ttk.LabelFrame':
        """a labelled section (not shown yet: refresh arranges the sections); without a key its refresh sets the title"""
        box = ttk.LabelFrame(parent, padding=(8, 4))
        if key:
            self.tx(box, key)
        self.widgets[name] = box
        box.bind('<Configure>', self.fit_soon)
        return box

    def label(self, parent: 'tk.Misc', text: str = '', style: str = 'TLabel', name: str = '', key: str = '',
              args: tuple = (), pack: bool = True) -> 'ttk.Label':
        """a wrapped text line (kept under name; with key its text follows the language)"""
        widget = self.wrap(ttk.Label(parent, text=text, style=style, wraplength=WRAP, justify='left'))
        if key:
            self.tx(widget, key, *args)
        if pack:
            widget.pack(anchor='w')
        if name:
            self.widgets[name] = widget
        return widget

    def build_header(self, parent: 'ttk.Frame') -> None:
        """title, language button, Settings"""
        head = ttk.Frame(parent)
        head.grid(row=0, column=0, sticky='ew', pady=(0, 4))
        right = ttk.Frame(head)
        right.pack(side='right')                       # first: in a narrow window the title gives way, not the buttons
        self.widgets['title'] = title = ttk.Label(head, style='Title.TLabel')
        title.pack(side='left')
        self.bind(title, self.fit_title)
        for part in (head, right):                     # another width of the window, other words on the button
            part.bind('<Configure>', lambda _event: self.fit_title())
        texts = [S.Texts(code) for code in self.tr.available()]
        self.languages = tru_language_box.LanguageBox(self, right, [
            (tr.code, tr.meta('name', tr.code), tr.table.get('flag', {})) for tr in texts], lambda: PALETTES[self.theme])
        self.languages.button.pack(side='left', fill='y')
        button = ttk.Button(right, command=self.open_settings)
        self.tx(button, 'Gui.Settings').pack(side='left', padx=(10, 0))
        self.widgets['settings'] = button

    def fit_title(self) -> None:
        """the whole title where it fits beside the buttons, else the name of the game (the title bar has the whole one)"""
        title, full = self.widgets['title'], self.tr.get('Gui.Title')
        head = title.master
        room = head.winfo_width() - sum(part.winfo_reqwidth() for part in head.winfo_children() if part is not title)
        font = tkfont.Font(root=self.root, font=ttk.Style(self.root).lookup('Title.TLabel', 'font'))
        title.configure(text=full if head.winfo_width() <= 1 or font.measure(full) + 8 <= room else GAME_NAME)

    def refresh_header(self) -> None:
        """the flag of the current language on its button"""
        self.languages.refresh()

    def path_line(self, box: 'ttk.LabelFrame', name: str, command: Callable[[], None]) -> None:
        """tick / cross (name_mark), the path (name_path), and the "change" link on the right"""
        row = ttk.Frame(box)
        row.pack(fill='x')
        mark = ttk.Label(row, text='', style='Ok.TLabel', width=2)
        mark.pack(side='left')
        self.tx(ttk.Button(row, style='Link.TButton', command=command), 'Gui.Change').pack(side='right')
        path = self.wrap(ttk.Label(row, text='', wraplength=WRAP - 120, justify='left'), 150)
        path.pack(side='left', fill='x', expand=True)
        self.widgets.update({name + '_mark': mark, name + '_path': path})

    def set_path_line(self, name: str, ok: bool | None, text: str) -> None:
        """tick / cross and path text of a path line"""
        self.set_text(name + '_mark', '' if ok is None else TICK if ok else CROSS, 'Ok.TLabel' if ok else 'Bad.TLabel')
        self.set_text(name + '_path', text)

    def build_game(self, parent: 'ttk.Frame') -> None:
        """the game folder, one state line, the warning of two prefixes (shown when there)"""
        box = self.section(parent, '', 'sec_game')
        self.path_line(box, 'game', self.choose_game)
        self.label(box, '', 'WarnText.TLabel', 'game_gone', pack=False)
        self.label(box, '', 'Muted.TLabel', 'game_state', pack=False)
        self.label(box, '', 'WarnText.TLabel', 'prefix_warning', pack=False)

    def refresh_game(self) -> None:
        """the game line in place: while a check runs its state line says so; for a device the section says that this
        is the folder on this PC, and what it is for"""
        remote = self.prefs['gui_target'] == 'ssh'
        used = (self.way.get() or self.default_way()) != 'device'
        self.set_text('sec_game', self.tr.get('Gui.GameSource' if remote and used else 'Gui.GameUnused' if remote else
                                              'Gui.GameSection'))
        ok, text, state = self.game_lines()
        self.set_path_line('game', ok, text)
        self.set_text('game_state', state)
        prefix = next((n for n in (self.report or {}).get('notes') or [] if n['code'] == 'prefix_two'), None)
        if prefix:                                     # after a library move: new prefix, DirectX setup, saves elsewhere
            self.set_text('prefix_warning', '⚠ ' + S.finding_text(prefix, self.tr))
        self.arrange('game', self.gone_line('game') + [self.widgets['game_state']] + (
            [self.widgets['prefix_warning']] if prefix else []))

    def gone_line(self, name: str) -> list:
        """the line "the folder chosen last time is gone" of the game / DLC section, when it applies"""
        folder = self.gone.get('gui_' + name)
        if not folder:
            return []
        self.set_text(name + '_gone', '⚠ ' + self.tr.get('Gui.Gone', self.tr.get('Gui.Browse.What.' + name), folder))
        return [self.widgets[name + '_gone']]

    def game_lines(self) -> tuple[bool | None, str, str]:
        """(found, path text, state line: store . tru.exe . DLC installed or not; 'Checking ...' while a check runs)"""
        ok, text, state = self.game_found()
        return ok, text, self.tr.get('Gui.Checking') if self.checking else state

    def game_found(self) -> tuple[bool | None, str, str]:
        """(found, path text, state line) of the last check"""
        tr, report = self.tr, self.report
        if report is None:
            return None, self.game.get() or tr.get('Searching'), ''
        game = report.get('game')
        if not game:
            return False, tr.get('Gui.GameNotFound'), ''
        wrong = next((p for p in report['problems'] if p['code'] == 'not_game'), None)
        if wrong:
            return False, game, window_finding(wrong, tr)
        store = next((g['store'] for g in report['games'] if os.path.normcase(g['path']) == os.path.normcase(game)),
                     'folder')
        parts = [tr.get('Gui.Store.' + store) if tr.has('Gui.Store.' + store) else store]
        stages = report.get('stages') or {}
        if stages.get('exe'):
            parts.append('tru.exe: ' + S.exe_text(stages['exe'], tr))
        parts.append(self.record_text(stages.get('record')))
        if any(p['under_game'] for p in report['running']):
            parts.append(tr.get('Gui.GameRunning'))
        return True, game, ' · '.join(parts)

    def record_text(self, record: dict | None) -> str:
        """DLC installed (build) / damaged / not installed yet"""
        if record is None:
            return self.tr.get('Gui.DlcNotInstalled')
        bad = (record.get('missing') or 0) + (record.get('changed') or 0)
        if bad:
            return self.tr.get('Gui.DlcDamaged', record.get('build'), bad)
        return self.tr.get('Gui.DlcInstalled', record.get('build'))

    def build_dlc(self, parent: 'ttk.Frame') -> None:
        """the Xbox 360 DLC folder and one line of what it holds"""
        box = self.section(parent, 'Gui.DlcSection', 'sec_dlc')
        self.path_line(box, 'dlc', self.choose_dlc)
        self.label(box, '', 'WarnText.TLabel', 'dlc_gone', pack=False)
        self.label(box, '', 'Muted.TLabel', 'dlc_state', pack=False)
        self.label(box, '', 'Muted.TLabel', 'dlc_tu', pack=False)

    def refresh_dlc(self) -> None:
        """the DLC line in place, under it the title update file when the field names one (found or chosen)"""
        ok, text, state = self.dlc_lines()
        self.set_path_line('dlc', ok, text)
        self.set_text('dlc_state', state)
        tu = self.tu.get().strip()
        self.set_text('dlc_tu', self.tr.get('Gui.Tu.Line', tu) if tu else '')
        self.arrange('dlc', self.gone_line('dlc') + [self.widgets['dlc_state']] + ([self.widgets['dlc_tu']] if tu else []))

    def dlc_lines(self) -> tuple[bool | None, str, str]:
        """(found, folder, 'Beneath the Ashes . Lara's Shadow . Title Update . Costumes n of 2' with tick / cross)"""
        tr, report = self.tr, self.report
        if report is None:
            return None, self.dlc.get() or '-', ''
        dlc = report.get('dlc')
        if dlc is None:
            return False, tr.get('Gui.DlcNotFound'), ''
        files = dlc['files']

        def mark(name: str) -> str:
            """tick or cross of one file"""
            return TICK if (files.get(name) or {}).get('state') in OK_STATES else CROSS
        costumes = sum((files.get(n) or {}).get('state') in OK_STATES for n in COSTUMES)
        parts = ['%s %s' % (tr.get('Gui.Dlc.pack10'), mark('pack10.000')),
                 '%s %s' % (tr.get('Gui.Dlc.pack11'), mark('pack11.000')),
                 '%s %s' % (tr.get('Gui.Dlc.Tu'), mark(S.TITLE_UPDATE)),
                 '%s %s' % (tr.get('Gui.Dlc.Costumes', costumes, len(COSTUMES)),
                            TICK if costumes == len(COSTUMES) else '')]
        packed = [window_finding(note, tr) for note in report['notes'] if note['code'] == 'dlc_packed']
        return bool(dlc['required_ok']), dlc['folder'], '\n'.join([' · '.join(p.strip() for p in parts)] + packed)

    def build_target(self, parent: 'ttk.Frame') -> None:
        """two frames, one shown: this device (minutes, conversion) or a device over ssh (build_device)"""
        box = self.section(parent, 'Gui.TargetSection', 'sec_target')
        this = ttk.Frame(box)
        self.label(this, '', 'TLabel', 'this_target')
        self.label(this, '', 'Muted.TLabel', 'this_detail')
        self.link(this, 'Gui.Con.ToDevice', self.to_device, 'to_device').pack(anchor='w', pady=(4, 0))
        device = ttk.Frame(box)
        self.widgets.update(target_this=this, target_device=device)
        self.build_device(device)

    def link(self, parent: 'ttk.Frame', key: str, command: Callable[[], object], name: str) -> 'ttk.Button':
        """a text that acts like a button"""
        button = ttk.Button(parent, command=command, style='Link.TButton', cursor='hand2')
        self.widgets[name] = button
        return self.tx(button, key)

    def to_device(self) -> None:
        """the device becomes the target: a known one at once, else the login window"""
        if ssh_target(self.prefs) is None or not self.prefs['gui_ssh_allow']:
            self.open_device()
        elif not self.blocked('quickcheck'):
            self.apply_settings(dict(gui_target='ssh'))

    def to_this(self) -> None:
        """this PC becomes the target again; the device stays in the settings"""
        if not self.blocked('quickcheck'):
            self.apply_settings(dict(gui_target='this'))

    def blocked(self, what: str) -> bool:
        """a run is on: say so, the target stays"""
        if self.busy:
            self.busy_message(what)
        return self.busy

    def open_device(self, show: bool = True) -> 'tru_device_dialog.DeviceDialog | None':
        """the window "Connect a device" (one at a time)"""
        if self.blocked('quickcheck'):
            return None
        if self.login is None or not self.login.top.winfo_exists():
            self.login = tru_device_dialog.DeviceDialog(self, lambda: PALETTES[self.theme]['bg'], self.device_folder, show)
        self.login.top.lift()
        return self.login

    def use_device(self, target: 'T.Target', key: str, password: str | None) -> None:
        """the login worked: the device is the target, its QuickCheck starts. The password is kept in memory only"""
        user, _at, host = target.host.rpartition('@')
        self.passwords.pop((target.host, target.port), None)
        if password:
            self.passwords[(target.host, target.port)] = password
        if self.apply_settings(dict(gui_target='ssh', gui_ssh_host=host, gui_ssh_user=user, gui_ssh_key=key, gui_ssh_port=target.port or 0,
                                    gui_ssh_allow=True)):
            self.on_quickcheck()

    def settle_way(self) -> None:
        """a way the player can take is chosen when a device is the target and may be used"""
        if self.prefs['gui_target'] != 'ssh' or not self.prefs['gui_ssh_allow'] or ssh_target(self.prefs) is None:
            return
        if not self.way.get() or self.way.get() not in self.open_ways():
            self.way.set(self.default_way())

    def refresh_target(self) -> None:
        """the frame of the chosen target in place; 'target' / 'target_detail' name its two first lines"""
        remote = self.prefs['gui_target'] == 'ssh'
        self.arrange('target', [self.widgets['target_device' if remote else 'target_this']])
        self.widgets['target'] = self.widgets['dev_target' if remote else 'this_target']
        self.widgets['target_detail'] = self.widgets['dev_detail' if remote else 'this_detail']
        if remote:
            self.refresh_device()
            return
        first, second = self.target_lines()
        self.set_text('this_target', first)
        self.set_text('this_detail', second)

    def build_device(self, box: 'ttk.Frame') -> None:
        """the device over ssh: who, ssh allowed or not, QuickCheck, the ways with minutes and where the numbers come
        from (Mix grey with its reason), the result of the last run there; refresh_device shows the rows that apply"""
        self.label(box, '', 'TLabel', 'dev_target', pack=False)
        self.label(box, '', 'WarnText.TLabel', 'dev_detail', pack=False)
        links = ttk.Frame(box)
        self.link(links, 'Gui.Con.Open', self.open_device, 'con_open').pack(side='left')
        self.link(links, 'Gui.Con.ToThis', self.to_this, 'to_this').pack(side='left', padx=(12, 0))
        self.widgets['con_row'] = links
        row = ttk.Frame(box)
        button = ttk.Button(row, command=self.on_quickcheck)
        self.tx(button, 'Gui.Dev.QuickCheck').pack(side='left')
        line = self.wrap(ttk.Label(row, text='', style='Muted.TLabel', wraplength=WRAP - 150, justify='left'), 150)
        line.pack(side='left', padx=(8, 0), fill='x', expand=True)
        self.widgets.update(qc_row=row, quickcheck=button, quick_line=line)
        self.label(box, '', 'TLabel', 'dev_state', pack=False)
        self.build_table(box)
        self.label(box, '', 'WarnText.TLabel', 'dev_held', pack=False)
        self.label(box, '', 'WarnText.TLabel', 'dev_space', pack=False)
        for code in WAYS:
            radio = ttk.Radiobutton(box, text='', value=code, variable=self.way,
                                    command=lambda: self.remember(gui_way=self.way.get()))
            label = self.wrap(ttk.Label(box, text='', style='Muted.TLabel', wraplength=WRAP - 30, justify='left'), 54)
            self.widgets.update({'way_' + code: radio, 'way_detail_' + code: label})
        self.label(box, '', 'Ok.TLabel', 'device_result', pack=False)

    def refresh_device(self) -> None:
        """the device rows in place: only the ones that apply now are shown"""
        tr, widgets = self.tr, self.widgets
        target = ssh_target(self.prefs)
        if target is None:
            self.set_text('dev_target', '★ ' + tr.get('Gui.Dev.NoHost', tr.get('Gui.Settings'), tr.get('Gui.Tab.devices')),
                          'WarnText.TLabel')
            self.arrange('device', [widgets['dev_target'], widgets['con_row']])
            return
        self.set_text('dev_target', '★ ' + tr.get('Gui.Dev.TargetLine', target.host), 'TLabel')
        if not self.prefs['gui_ssh_allow']:
            self.set_text('dev_detail', tr.get('Gui.Dev.NotAllowed', tr.get('Gui.Settings'), tr.get('Gui.Tab.devices')),
                          'WarnText.TLabel')
            self.arrange('device', [widgets['dev_target'], widgets['dev_detail'], widgets['con_row']])
            return
        self.set_text('quick_line', self.quick_text())
        state, style = self.device_state_text()
        self.set_text('dev_state', state, style)
        shown: list = [widgets['dev_target'], widgets['con_row'], widgets['dev_state']] + [
            (widgets['qc_row'], dict(pady=(2, 2)))]
        if self.refresh_table():
            shown.append((widgets['dev_table'], dict(pady=(4, 0), fill='none')))
        for name, text in (('dev_held', self.held_text()), ('dev_space', self.space_text())):
            if text:
                self.set_text(name, text)
                shown.append((widgets[name], dict(pady=(2, 0))))
        for way in self.way_rows():
            shown += self.way_row(way)
        if self.device_result is not None:
            ok = self.device_result.get('ok')
            self.set_text('device_result', self.device_result_text(), 'Ok.TLabel' if ok else 'Bad.TLabel')
            shown.append(widgets['device_result'])
        self.arrange('device', shown)

    def device_state_text(self) -> tuple[str, str]:
        """(the game on the device and whether the DLC is installed there, its style): from the last install of this
        session, else the QuickCheck; before both, that it is not known yet"""
        tr, quick = self.tr, self.quick or {}
        done = self.installed or {}
        if done.get('target') == 'ssh':
            return '%s %s · %s' % (TICK, done.get('game') or '-', tr.get('Gui.DlcInstalled', done.get('build'))), 'Ok.TLabel'
        if not quick or (quick.get('ssh') or {}).get('rc'):
            return tr.get('Gui.Dev.StateUnknown', tr.get('Gui.Dev.QuickCheck')), 'Muted.TLabel'
        if not quick.get('game_dir'):
            return tr.get('Gui.Dev.NoGame', tr.get('Gui.Settings'), tr.get('Gui.Tab.devices')), 'WarnText.TLabel'
        record = self.device_record()
        check = (quick.get('installed') or {}).get('check') or {}
        bad = (check.get('record_files') or 0) - (check.get('record_ok') or 0)
        if record and bad:
            return '%s %s · %s' % (TICK, quick['game_dir'], tr.get('Gui.DlcDamaged', record.get('build'), bad)), 'WarnText.TLabel'
        text = tr.get('Gui.DlcInstalled', record.get('build')) if record else tr.get('Gui.DlcNotInstalled')
        return '%s %s · %s' % (TICK, quick['game_dir'], text), 'Ok.TLabel' if record else 'TLabel'

    def device_record(self) -> dict | None:
        """the install record of the device's game folder as the last QuickCheck read it"""
        return (self.device_place() or {}).get('record')

    def device_place(self) -> dict | None:
        """what the last QuickCheck read about the device's game folder (tru_recv.places)"""
        quick = self.quick or {}
        places = (quick.get('places') or {}).get('places') or []
        return next((p for p in places if p.get('path') == quick.get('game_dir')), None)

    def held_text(self) -> str:
        """what holds the copy up, one short line; '' before a QuickCheck (or from an old one)"""
        network = (self.quick or {}).get('network')
        if not network:
            return ''
        found = network['verdict']
        args = [str(arg).replace('.', ',') if self.lang in S.DECIMAL_COMMA else arg for arg in found['args']]
        return self.tr.get('Gui.Net.' + found['code'], *args)

    def table_rows(self) -> list[dict]:
        """the measured values of the last QuickCheck, one row for the network and one per drive the chosen way uses: name,
        its cells (TABLE_HEAD) and whether it holds the copy up; [] before one"""
        tr, quick = self.tr, self.quick or {}
        if not quick.get('network') or (quick.get('ssh') or {}).get('rc'):
            return []
        raw, slow = quick.get('raw') or {}, SLOW_ROWS.get(quick['network']['verdict']['code'], 'network')
        rows = [dict(name=tr.get('Gui.Table.network'), slow=slow == 'network', cells=[
            self.speed(raw.get('large_mb_s') or quick['network'].get('stream_mb_s')), self.speed(raw.get('small_mb_s')), '', ''])]
        drives = list(zip(quick.get('drives') or [], ('work', 'game'), (quick.get('free_mb'), quick.get('game_free_mb'))))
        if len(drives) > 1 and drives[1][0].get('same_as'):
            drives = drives[1:]                        # one drive for both
        elif len(drives) > 1 and not self.home_used():
            drives = [row for row in drives if row[1] == 'game']
        for drive, use, free in drives:
            name = tr.get('Gui.Drive.Name.%s' % ((drive.get('drive') or {}).get('kind') or 'other'))
            rows.append(dict(name=name, slow=slow == use, cells=[
                self.speed(drive.get(key)) for key in ('write_mb_s', 'small_mb_s', 'read_mb_s')] + [self.size(free)]))
        return rows

    def build_table(self, parent: 'ttk.Frame') -> None:
        """the small table of the measured values: a head and TABLE_ROWS rows, filled by refresh_table"""
        table = ttk.Frame(parent)
        self.widgets['dev_table'] = table
        for number in range(TABLE_ROWS + 1):
            for column in range(len(TABLE_HEAD) + 1):
                cell = ttk.Label(table, text='', style='Muted.TLabel')
                cell.grid(row=number, column=column, sticky='e' if column else 'w', padx=(18 if column else 0, 0))
                self.widgets['cell_%d_%d' % (number, column)] = cell
        table.columnconfigure(0, minsize=130)

    def refresh_table(self) -> bool:
        """the table in place; the row that holds the copy up in the warning colour. False: nothing measured"""
        rows = self.table_rows()
        head = dict(name='MB/s', slow=False, cells=[self.tr.get('Gui.Table.' + key) for key in TABLE_HEAD])
        for number in range(TABLE_ROWS + 1):
            row = ([head] + rows)[number] if number <= len(rows) else None
            style = 'Muted.TLabel' if number == 0 else 'WarnText.TLabel' if row and row['slow'] else 'TLabel'
            for column in range(len(TABLE_HEAD) + 1):
                name = 'cell_%d_%d' % (number, column)
                if row is None:
                    self.widgets[name].grid_remove()
                    continue
                self.set_text(name, row['name'] if column == 0 else row['cells'][column - 1], style)
                self.widgets[name].grid()
        return bool(rows)

    def speed(self, mb_s: float | None) -> str:
        """MB/s: one decimal below 100, none above, '-' when not measured"""
        return '-' if not mb_s else '%d' % round(mb_s) if mb_s >= 100 else self.number(mb_s)

    def quick_text(self) -> str:
        """the QuickCheck line: not run yet, ssh failed, or copy speed and free space measured"""
        tr, quick = self.tr, self.quick
        if quick is None:
            return tr.get('Gui.Dev.QuickNone')
        ssh = quick.get('ssh') or {}
        if ssh.get('rc'):
            return tr.get('Gui.Dev.ConnFail', ssh['rc'], ssh.get('error') or '')
        speed = quick.get('copy_mb_s')
        text = tr.get('Gui.Dev.QuickLine', quick.get('time', '')[11:16], self.number(speed) if speed else '-')
        return '%s %s' % (text, self.share_text(speed)) if speed else text

    def share_text(self, mb_s: float) -> str:
        """a copy speed in the unit of the connection: '(82 of 100 Mbit/s)', without a known connection '(82 Mbit/s)'"""
        network = (self.quick or {}).get('network') or {}
        ends = [N.link_speed(network.get(end) or {}) for end in ('pc', 'device')]
        if not all(ends) or mb_s * 8 > min(ends):
            return self.tr.get('Gui.Dev.QuickMbit', '%.0f' % (mb_s * 8))
        return self.tr.get('Gui.Dev.QuickShare', '%.0f' % (mb_s * 8), '%g' % min(ends))

    def number(self, value: float) -> str:
        """a number with one decimal, a decimal comma in every language but English"""
        text = '%.1f' % value
        return text.replace('.', ',') if self.lang in S.DECIMAL_COMMA else text

    def size(self, mb: float | None) -> str:
        """MB as '882 GB' / '58,9 GB' (one decimal under 100 GB) / '-'"""
        if mb is None:
            return '-'
        gb = mb / 1000.0
        return '%d GB' % round(gb) if gb >= 100 else '%s GB' % self.number(gb)

    def space_need(self, way: str) -> tuple[float, float]:
        """(MB the game folder, MB the work folder on the device need for a way): the build lands in the game folder
        (x FREE_MARGIN as tru_platform.place); "this PC builds" copies the build export next to the game folder and moves
        it into place, or to the home folder first when the QuickCheck says that place cannot take it; "the device builds"
        copies the Xbox files to the home folder when they are only on this PC (its own build space is not measured)"""
        inputs = way_inputs(self.dlc.get(), self.prefs['gui_device_dlc'])
        size = P.EXPORT_CREDITS_MB if way == 'pc_copy' and self.makes_credits() else P.BUILD_MB
        game = size * P.FREE_MARGIN
        if way == 'pc_copy':
            return game, 0 if (self.device_place() or {}).get('upload_beside') else size
        return game, P.XBOX_INPUT_MB if inputs == 'pc' else 0

    def space_text(self) -> str:
        """a warning per place on the device where the chosen way needs more than is free there, '' when it fits (the free
        space itself stands in the table) and before a QuickCheck"""
        tr, quick = self.tr, self.quick or {}
        if not quick or (quick.get('ssh') or {}).get('rc'):
            return ''
        game_free, home_free = quick.get('game_free_mb'), quick.get('free_mb')
        way = self.way.get() or self.default_way()
        need_game, need_home = self.space_need(way)
        same = game_free is not None and home_free is not None and abs(game_free - home_free) < 50
        checks = [(home_free, need_game + need_home, 'Gui.Dev.SpaceWhere.both')] if same else [
            (game_free, need_game, 'Gui.Dev.SpaceWhere.game'), (home_free, need_home, 'Gui.Dev.SpaceWhere.home')]
        low = [(free, need, where) for free, need, where in checks if free is not None and need and free < need]
        return '\n'.join('⚠ ' + tr.get('Gui.Dev.SpaceLow', tr.get('Gui.Where.' + way), tr.get(where), self.size(need),
                                         self.size(free)) for free, need, where in low)

    def home_used(self) -> bool:
        """does the chosen way put anything big into the device's work folder (home)? Not when this PC builds and the build
        goes next to the game folder"""
        return (self.way.get() or self.default_way()) != 'pc_copy' or not (self.device_place() or {}).get('upload_beside')

    def way_rows(self) -> list[dict]:
        """per way (device, pc_copy, mix): available, seconds (None = not measured), why not, its origin line"""
        rows = []
        for code in WAYS:
            option = next((o for o in (self.place or {}).get('options') or [] if o['code'] == code), None)
            if option is None:
                available, why, seconds = code != 'mix', 'not_built' if code == 'mix' else None, None
            else:
                available = option['available'] and code != 'mix'
                why = option['why'] or ('not_built' if code == 'mix' else None)
                seconds = option['seconds'] if option['parts'] else None
            rows.append(dict(code=code, available=available, why=why, seconds=seconds,
                             origin=self.way_origin(code, option)))
        return rows

    def open_ways(self) -> list[str]:
        """the ways the player can choose now"""
        return [row['code'] for row in self.way_rows() if row['available']]

    def default_way(self) -> str:
        """the way chosen in the window last time, else the setting; 'as proposed' = the QuickCheck proposal, before it:
        the PC builds when the Xbox files are only here, else the device"""
        if self.prefs['gui_way']:
            return self.prefs['gui_way']
        choice = self.prefs['gui_build_place']
        proposal = (self.place or {}).get('proposal')
        if choice == 'proposal':
            choice = proposal or ('pc_copy' if self.dlc.get() and not self.prefs['gui_device_dlc'] else 'device')
        return choice

    def way_origin(self, code: str, option: dict | None) -> str:
        """where the minutes of a way come from: measured, or estimated from the cores (why: in the log)"""
        tr = self.tr
        if code == 'mix':
            return ''
        quick = self.quick or {}
        if self.place is None and quick and not (quick.get('ssh') or {}).get('rc'):
            return tr.get('Gui.Dev.NoPlace', measure_reason(quick) or (quick.get('hardware') or {}).get('error') or '-')
        if self.place is None or option is None:
            return ''
        measured, workers = (self.measured.get(key) for key in (('device', 'device_workers') if code == 'device' else
                                                                ('pc', 'pc_workers')))
        parts = [tr.get('Gui.Dev.Src.measured') if measured else tr.get('Gui.Dev.Src.assumed', workers or '?')]
        if code == 'pc_copy' and self.makes_credits():
            parts.append(tr.get('Gui.Dev.Src.credits'))
        return ' · '.join(parts)

    def way_row(self, row: dict) -> list:
        """one way as a radio button with its minutes; its origin, or why it is not available, under it (the widgets
        to show, for arrange)"""
        tr = self.tr
        text = tr.get('Gui.Where.' + row['code'])
        if row['seconds'] is not None:
            text = tr.get('Gui.Dev.WayMinutes', text, R.clock(row['seconds']))
        if (self.place or {}).get('proposal') == row['code']:
            text += '  ' + tr.get('Gui.Dev.Proposal')
        name = 'way_' + row['code']
        self.set_text(name, text)
        detail = row['origin'] if row['available'] else tr.get('Gui.Dev.Unavailable', tr.get('Gui.WhereWhy.' + row['why']))
        self.widgets[name].state(['!disabled'] if row['available'] else ['disabled'])
        shown: list = [(self.widgets[name], dict(fill='none', pady=(2, 0)))]
        if detail:
            self.set_text('way_detail_' + row['code'], detail)
            shown.append((self.widgets['way_detail_' + row['code']], dict(padx=(24, 0))))
        return shown

    def device_result_text(self) -> str:
        """the result of the last run on the device: INSTALLED with the record, or where it stopped and why"""
        tr, result = self.tr, self.device_result or {}
        check = result.get('check') or {}
        if result.get('ok'):
            return tr.get('Gui.Dev.ResultOk', check.get('record_build'), check.get('record_ok'), check.get('record_files'))
        steps = result.get('steps') or []
        stopped = next((s['step'] for s in reversed(steps) if s.get('rc')), steps[-1]['step'] if steps else 'state')
        key = 'Gui.Dev.Step.' + stopped.replace(' ', '_')
        text = tr.get('Gui.Dev.ResultBad', tr.get(key) if tr.has(key) else stopped)
        for finding in check.get('findings') or []:
            text += '\n  - ' + window_finding(finding, tr)
        return text

    def target_lines(self) -> tuple[str, str]:
        """'* This device . about mm:ss' and 'Conversion: native (C) ... . N processes ...'"""
        tr, est = self.tr, self.estimate
        first = '★ ' + (tr.get('Gui.ThisDevice', R.clock(self.seconds_here())) if est else
                             tr.get('Gui.ThisDeviceNoEstimate'))
        if not est:
            return first, tr.get('Gui.TargetWait')
        jobs = tr.get('Gui.Jobs.Set' if est['jobs_set'] else 'Gui.Jobs.Auto', est['workers'])
        return first, tr.get('Gui.TargetDetail', self.conversion_choice(), jobs)

    def seconds_here(self) -> float:
        """the estimated seconds of an install on this PC: the build, and the end credits when they are ticked"""
        return self.estimate['seconds'] + (P.CREDITS_S if self.makes_credits() else 0)

    def makes_credits(self) -> bool:
        """will the install make end credits movies: the tick, and there is something to make"""
        return bool(self.credits.get()) and self.credits_state() == 'make'

    def update_place(self) -> None:
        """compute the ways again when the credits count differently from the last time (more to build and to copy)"""
        wanted = (id(self.quick), self.makes_credits())
        if self.place is None or self.quick is None or self.place_for == wanted:
            return
        self.place_for = wanted
        place, measured = compute_place(self.quick, self.hw, self.place['inputs'], wanted[1])
        if place is not None:
            self.place, self.measured = place, measured

    def on_credits(self) -> None:
        """the player's click on the credits tick: remembered, and every estimate follows"""
        self.remember(gui_credits='on' if self.credits.get() else 'off')
        self.refresh()

    def on_library(self) -> None:
        """the player's click on the tick of the native library: remembered, and the estimate follows"""
        self.remember(gui_library=bool(self.library.get()))
        self.estimate = self.estimate_now()
        self.refresh()

    def library_row(self) -> dict | None:
        """the native library (tru_tools row) this run could fetch: none works where it builds, a release has one, and the
        settings allow downloads and the library; None = no tick. A device gets the one of this PC when there is one"""
        if self.prefs['gui_offline'] or self.prefs['gui_conversion'] == 'numpy':
            return None
        if self.prefs['gui_target'] == 'ssh' and (self.way.get() or self.default_way()) == 'device':
            return None if self.device_library() else tru_native.release_row(self.device_platform)
        return (self.report or {}).get('library')

    @property
    def device_platform(self) -> str:
        """the native library a device over ssh takes"""
        return DEVICE_PLATFORM

    def device_library(self) -> bool:
        """this PC has the native library for a device: it goes along with the installer"""
        return (HERE.parent / 'tools' / 'native' / tru_native.FILES[DEVICE_PLATFORM]).is_file()

    def device_ffmpeg(self) -> bool:
        """the QuickCheck saw an ffmpeg on the device that reads the Xbox sound"""
        there = (((self.quick or {}).get('info') or {}).get('same') or {}).get('ffmpeg') or {}
        return bool(there.get('xma1'))

    def device_exe(self) -> bool:
        """the QuickCheck saw an exe in the game folder of the device that the port's tru.exe can be made from"""
        there = (self.device_place() or {}).get('exes')
        return bool(there) and any(md5 in there for md5 in S.accepted_originals())

    def library_flags(self) -> list[str]:
        """--native-library get / skip as ticked; [] while there is no tick"""
        return ['--native-library', 'get' if self.library.get() else 'skip'] if self.library_row() else []

    def conversion_choice(self) -> str:
        """'native (C), automatic' / 'numpy, setting' ..."""
        if self.prefs['gui_conversion'] == 'numpy':
            return self.tr.get('Gui.Enc.Set', self.tr.get('Gui.Enc.numpy'))
        state = (self.report or {}).get('environment', {}).get('native') or {}
        runs = 'native' if self.fast_build() else state.get('runs', 'numpy')
        return self.tr.get('Gui.Enc.Auto', self.tr.get('Gui.Enc.' + runs))

    def fast_build(self) -> bool:
        """will an install on this PC run with the native library: it is here, or it comes with the install"""
        state = (self.report or {}).get('environment', {}).get('native') or {}
        comes = bool((self.report or {}).get('library')) and bool(self.library.get()) and not self.prefs['gui_offline']
        return self.prefs['gui_conversion'] == 'auto' and (state.get('runs') == 'native' or comes)

    def build_tools(self, parent: 'ttk.Frame') -> None:
        """the tools the install needs: there or missing, with a tick and "Install now" (tru_tools_box.py)"""
        self.tools = tru_tools_box.ToolBox(self, self.section(parent, 'Gui.Tools.Section', 'sec_tools'), self.tool_ticks)

    def build_credits(self, parent: 'ttk.Frame') -> None:
        """the end credits section: tick box and one line (refresh_credits colours them)"""
        box = self.section(parent, 'Gui.CreditsSection', 'sec_credits')
        self.widgets['credits_box'] = box
        tick = ttk.Checkbutton(box, variable=self.credits, command=self.on_credits)
        self.tx(tick, 'Gui.CreditsBuild').pack(anchor='w')
        self.widgets['credits_tick'] = tick
        self.label(box, '', 'Ok.TLabel', 'credits_text', pack=False)

    def refresh_credits(self) -> None:
        """the tick as the player left it (on at first) and the line for the state; no tick while there is nothing to make"""
        state = self.credits_state()
        warn = state in CREDITS_WARN
        self.widgets['credits_box'].configure(style='Warn.TLabelframe' if warn else 'TLabelframe')
        tick = self.widgets['credits_tick']
        tick.configure(style='Warn.TCheckbutton' if warn else 'TCheckbutton')
        if state != self.credits_shown:
            self.credits.set(self.prefs['gui_credits'] != 'off')
            self.credits_shown = state
        tick.state(['disabled'] if state in ('unknown', 'present') else ['!disabled'])
        if state != 'unknown':
            self.set_text('credits_text', self.credits_text(state), 'Warn.TLabel' if warn else 'Ok.TLabel')
        self.arrange('credits', [self.widgets['credits_text']] if state != 'unknown' else [])

    def credits_state(self) -> str:
        """unknown (no check yet); present (both movies are where the install goes: this game folder, or the device as the
        QuickCheck says); no_wmv (the Xbox files have no credits movies: the main game's stand in); make (also when the main game's
        stand in there and their .wmv is among the Xbox files now)"""
        report = self.report
        if report is None:
            return 'unknown'
        remote = self.prefs['gui_target'] == 'ssh'
        on_device = bool(remote and self.prefs['gui_device_dlc'] and (self.way.get() or self.default_way()) == 'device')
        if (self.quick or {}).get('game_credits') if remote else self.credits_in_game:
            late = T.late_credits((self.quick or {}).get('installed') or {}, None if on_device else wmv_there(report)) if remote else []
            return 'make' if late else 'present'
        if on_device:
            return 'make'                              # the Xbox files on the device: its own check looks at them
        files = (report.get('dlc') or {}).get('files') or {}
        no_wmv = bool(files) and any((files.get(n) or {}).get('state') not in OK_STATES for n in CREDIT_SOURCES)
        return 'no_wmv' if no_wmv else 'make'

    def credits_text(self, state: str) -> str:
        """the line under the credits tick box"""
        return self.tr.get('Gui.Credits.' + state)

    def on_way(self) -> None:
        """another way chosen (device builds / this PC builds): the credits, what this PC's game folder is for and the
        status follow at once"""
        if 'credits_tick' in self.widgets:
            self.refresh_credits()
            self.refresh_game()
            self.refresh_status()
        if 'dev_table' in self.widgets and self.prefs['gui_target'] == 'ssh':      # what the chosen way uses on the device
            self.refresh_device()

    def build_extras(self, parent: 'ttk.Frame') -> None:
        """one tick box per extra, cheats included (refresh_extras hides them without --allow-cheats or the setting)"""
        box = self.section(parent, 'ExtrasHeader', 'sec_extras')
        self.label(box, '', 'Muted.TLabel', 'extras_none', key='ExtrasNone', args=(S.REPO / 'extras',), pack=False)
        chosen = {word[1:]: word[0] == '+' for word in self.prefs['gui_extras'].split(',') if word}
        for row in S.extras_report(None, True)['available']:
            self.extra_default[row['id']] = bool(row['installed'] or row['default'] == 'on')
            value = chosen.get(row['id'], self.extra_default[row['id']])
            var = self.extra_vars.setdefault(row['id'], tk.BooleanVar(value=value))
            tick = ttk.Checkbutton(box, variable=var, command=self.remember_ticks)
            self.bind(tick, lambda t=tick, r=row: t.configure(text='%s  (%s, %s)' % (
                r['title'], S.category_text(r['category'], self.tr),
                self.tr.get('ExtrasDefaultOn' if r['default'] == 'on' else 'ExtrasDefaultOff'))))
            self.extra_boxes[row['id']] = tick
        self.label(box, '', 'Muted.TLabel', 'cheats_hidden', pack=False)

    def refresh_extras(self) -> None:
        """the tick boxes of the extras that may show now (cheats only with --allow-cheats or the expert setting)"""
        record = ((self.report or {}).get('stages') or {}).get('record')
        rows = S.extras_report(record, self.allow_cheats())
        shown: list = [] if rows['available'] else [self.widgets['extras_none']]
        shown += [self.extra_boxes[row['id']] for row in rows['available'] if row['id'] in self.extra_boxes]
        if rows['cheats_hidden']:
            self.set_text('cheats_hidden', self.tr.get('Setup.CheatsHidden', rows['cheats_hidden']))
            shown.append(self.widgets['cheats_hidden'])
        self.arrange('extras', shown)

    def build_status(self, parent: 'ttk.Frame') -> None:
        """the status section: verdict, reason, the --no-exe way out (shown when it applies); above the buttons, so it
        is always visible while the sections scroll"""
        box = self.section(parent, 'Gui.StatusSection', 'sec_status')
        line = tk.Frame(parent, height=2, bd=0)        # the sections scroll above it, the parts below keep their place
        self.paint(line, lambda: line.configure(background=PALETTES[self.theme]['accent']))
        line.grid(row=2, column=0, sticky='ew', pady=(6, 4))
        box.grid(row=3, column=0, sticky='ew', pady=(3, 0))
        self.label(box, '', 'StatusMuted.TLabel', 'status')
        room = ttk.Frame(box)
        room.pack(fill='x')
        room.columnconfigure(0, weight=1)
        room.rowconfigure(0, minsize=STATUS_LINES * self.line_height())
        self.label(room, '', 'Muted.TLabel', 'status_reason', pack=False).grid(row=0, column=0, sticky='nw')
        button = ttk.Button(box, command=self.use_no_exe)
        self.tx(button, 'Gui.InstallDlcOnly')
        self.widgets['fix_no_exe'] = button

    def line_height(self) -> int:
        """pixels of one text line of the window, the highest of the styles that change in a kept row (a row one pixel
        too low grows with its first text, and then every section is laid out again: measured 0.4 s)"""
        if not self.line_pixels:
            probe = ttk.Label(self.root, text='%s Xg' % ''.join(STEP_SIGNS.values()))
            for style in ('TLabel', 'Muted.TLabel', 'Busy.TLabel', 'Flash.TLabel', 'Ok.TLabel'):
                probe.configure(style=style)
                self.line_pixels = max(self.line_pixels, probe.winfo_reqheight())
            probe.destroy()
        return self.line_pixels

    def refresh_status(self) -> None:
        """INSTALLED / READY / READY AFTER SETUP / NOT READY with one reason; the --no-exe way out when the exe way is
        missing"""
        level, reason, fix = self.status_state()
        style = {'ready': 'StatusOk.TLabel', 'reinstall': 'StatusOk.TLabel', 'after_setup': 'StatusWarn.TLabel',
                 'not_ready': 'StatusBad.TLabel', 'installed': 'StatusOk.TLabel', 'failed': 'StatusBad.TLabel',
                 'installing': 'StatusWarn.TLabel'}
        self.set_text('status', self.tr.get('Gui.Status.' + level), style.get(level, 'StatusMuted.TLabel'))
        self.set_text('status_reason', reason)
        self.arrange('status_fix', [(self.widgets['fix_no_exe'], dict(fill='none', pady=(4, 0)))] if fix else [])

    def status_state(self) -> tuple[str, str, bool]:
        """(level, reason line, offer --no-exe): an install that runs or ended in this session first, else what the
        check says"""
        run = self.install_state()
        return run + (False,) if run else self.check_state()

    def check_state(self) -> tuple[str, str, bool]:
        """(level, reason line, offer --no-exe): the kit, an install already there, the verdict of tru_setup.check"""
        tr, report = self.tr, self.report
        if self.checking:
            return 'checking', tr.get('Searching'), False
        if report is None:
            return 'unchecked', tr.get('Idle'), False
        kit = self.kit_text()
        if kit:
            return 'not_ready', kit, False
        if self.prefs['gui_target'] != 'ssh' and self.installed_here():
            return 'installed', self.installed_reason(), False
        if self.prefs['gui_target'] == 'ssh' and self.same_on_device():
            return 'installed', self.device_reason(self.quick['installed']['check']), False
        key, args = S.verdict(report)
        if key == 'Setup.Verdict.after_setup':
            return 'after_setup', tr.get('Gui.Why.after_setup', *args), False
        left_out = self.tools.left_out()
        if key == 'Setup.Verdict.ready' and left_out:
            text = tr.get('Gui.Tools.Off', ', '.join(self.tools.name(code) for code in left_out))
            fix = left_out == ['steamless']
            return 'not_ready', text + ('\n' + tr.get('Gui.Why.no_way_fix') if fix else ''), fix
        if key == 'Setup.Verdict.ready':
            return 'ready', tr.get('Gui.Tools.OffLoader') if self.tools.no_loader() else self.ready_reason(), False
        problems = report['problems']
        reason = window_finding(problems[0], tr) if problems else ''
        if len(problems) > 1:
            reason += tr.get('Gui.Why.more', len(problems) - 1)
        if problems and all(p['code'] in FIXED_BY_INSTALL for p in problems):
            return 'reinstall', reason, False
        fix = not report.get('no_exe') and any(p['code'] == 'exe_no_way' for p in problems)
        if fix:
            reason += '\n' + tr.get('Gui.Why.no_way_fix')
        return 'not_ready', reason, fix

    def install_state(self) -> tuple[str, str] | None:
        """(level, reason) of an install that runs now, or of the last one of this session on the chosen target: it stays
        until another target or folder is chosen; None without one"""
        tr = self.tr
        if (self.run or {}).get('what') in ('install', 'device'):
            return 'installing', tr.get('Gui.Why.installing')
        target = self.prefs['gui_target']
        if target == 'ssh' and self.device_result is not None and not self.device_result.get('ok'):
            return 'failed', self.device_result_text()
        if target != 'ssh' and self.stopped is not None:
            return 'failed', '\n'.join(self.stop_lines(self.stopped))
        done = self.installed
        if done is None or done['target'] != target:
            return None
        if target == 'ssh' and done.get('check'):      # it was there already
            return 'installed', self.device_reason(done['check'])
        if target == 'ssh':
            return 'installed', tr.get('Gui.Why.installed_dev', done['host'], done.get('game') or '-',
                                       R.clock(done['seconds'])) + '\n' + tr.get('Gui.Next.device')
        if self.checking or self.report is None or not self.installed_here():
            return None                                # this PC: its own check decides, right after the install
        return 'installed', tr.get('Gui.Why.installed_now', R.clock(done['seconds'])) + ' ' + self.installed_reason()

    def installed_here(self) -> bool:
        """the game folder of this PC holds a complete install of the kit chosen now (every recorded file as it was
        written), and the check has no problem with it"""
        report = self.report or {}
        stages = report.get('stages') or {}
        record, kit = stages.get('record'), stages.get('kit') or {}
        if not record or record.get('missing') or record.get('changed') or not report.get('ready'):
            return False
        return kit.get('installed') is not False           # by its content, not by its name (tru_setup.kit_installed)

    def installed_reason(self) -> str:
        """'Build N, M of M files right. Start the game through Steam.', or that Install would still make the end credits"""
        record = self.report['stages']['record']
        return self.tr.get('Gui.Why.installed', record.get('build'), record.get('ok') or record.get('files') or 0, record.get('files') or 0) + \
            '\n' + (self.tr.get('Gui.Why.credits_open', self.tr.get('Gui.Install')) if self.makes_credits() else self.next_step())

    def same_on_device(self) -> bool:
        """the QuickCheck found the result of this install on the device, with the choices made now (tru_remote.install_to_do)"""
        found = (self.quick or {}).get('installed') or {}
        if not found.get('check'):
            return False
        there = (self.way.get() or self.default_way()) == 'device'
        dlc = self.dlc.get() if not (there and self.prefs['gui_device_dlc']) else ''
        more = self.remote_args() if there else self.copy_args()
        return not T.install_to_do(found, more, Path(self.kit()), Path(dlc) if dlc else None)

    def device_reason(self, check: dict) -> str:
        """'Build N, M of M files right. Start the game on the device through Steam.'"""
        return self.tr.get('Gui.Why.installed', check.get('record_build'), check.get('record_ok'), check.get('record_files')) + \
            '\n' + self.tr.get('Gui.Next.device')

    def next_step(self) -> str:
        """how to start the game: through Steam, else as the player does with this copy"""
        report = self.report or {}
        game = os.path.normcase(report.get('game') or '')
        store = next((g['store'] for g in report.get('games') or [] if os.path.normcase(g['path']) == game), 'folder')
        return self.tr.get('Gui.Next.steam' if store == 'steam' else 'Gui.Next.other')

    def ready_reason(self) -> str:
        """'Everything found. Takes about mm:ss.': this device = its build estimate; a device over ssh = the time of the
        way chosen there (build and copies), or where it will show before a QuickCheck. A tool the install downloads is named
        in its place"""
        tr, fetch = self.tr, self.fetch_text()
        if fetch:
            return fetch if self.prefs['gui_target'] == 'ssh' or not self.estimate else '%s\n%s' % (
                fetch, tr.get('Gui.Why.time', R.clock(self.seconds_here())))
        if self.prefs['gui_target'] != 'ssh':
            return tr.get('Gui.Why.ready', R.clock(self.seconds_here())) if self.estimate else tr.get('Gui.Why.ready_noest')
        way = self.way.get() or self.default_way()
        row = next((r for r in self.way_rows() if r['code'] == way), None)
        if row is None or row['seconds'] is None:
            return tr.get('Gui.Why.ready_noquick', tr.get('Gui.Dev.QuickCheck'))
        return tr.get('Gui.Why.ready_way', R.clock(row['seconds']), tr.get('Gui.Where.' + way))

    def restored(self) -> bool:
        """Steam put tru.exe / binkw32.dll back over the install (problem steam_restored of the check): the window
        offers "Install again" with --reinstall"""
        return any(p['code'] == 'steam_restored' for p in (self.report or {}).get('problems') or [])

    def build_steps(self, parent: 'ttk.Frame') -> None:
        """the list of the steps of an install (every line built here, refresh_steps shows it once one runs), under it
        the bar over the whole run, the running step with the whole time and how far that step is"""
        steps = ttk.LabelFrame(parent, padding=(8, 2))
        steps.grid(row=5, column=0, sticky='ew', pady=(6, 0))
        steps.grid_remove()                            # refresh_steps shows it, complete, when an install starts
        self.tx(steps, 'Gui.StepsSection')
        lines = ttk.Frame(steps)
        lines.pack(fill='x')
        for column in (0, 1):
            lines.columnconfigure(column, weight=1, uniform='steps')     # two halves: a longer text moves nothing
        for line in range(STEP_ROWS):
            lines.rowconfigure(line, minsize=self.line_height())
        for index in range(MAX_STEPS):
            self.widgets['step_%d' % index] = ttk.Label(lines, text='', style='Muted.TLabel')
        bar = ttk.Progressbar(steps, mode='determinate', maximum=100)
        bar.pack(fill='x', pady=(4, 2))
        row = ttk.Frame(steps)
        row.pack(fill='x')
        row.columnconfigure(0, weight=1)
        for line in (0, 1):
            row.rowconfigure(line, minsize=self.line_height())
        for name, style, line, column in (('progress_phase', 'TLabel', 0, 0), ('step_total', 'TLabel', 0, 1),
                                          ('progress_detail', 'Muted.TLabel', 1, 0)):
            self.widgets[name] = ttk.Label(row, text='', style=style)
            self.widgets[name].grid(row=line, column=column, sticky='w' if column == 0 else 'e')
        self.widgets.update(steps=steps, step_lines=lines, progress_bar=bar)
        fold = ttk.Button(row, command=self.toggle_steps, style='Link.TButton', cursor='hand2')
        self.bind(fold, lambda: fold.configure(text=self.tr.get('Gui.Steps.Less' if self.prefs['gui_steps'] else 'Gui.Steps.More')))
        fold.grid(row=1, column=1, sticky='e')
        self.widgets['step_fold'] = fold

    def toggle_steps(self) -> None:
        """the list of the steps shown or hidden; the bar, the running step and the time left stay"""
        self.remember(gui_steps=not self.prefs['gui_steps'])
        self.widgets['step_fold'].configure(text=self.tr.get('Gui.Steps.Less' if self.prefs['gui_steps'] else 'Gui.Steps.More'))
        self.refresh_steps()

    def planned_steps(self) -> 'R.RunSteps':
        """the steps Install would take now (none started), for the list before a run"""
        if self.prefs['gui_target'] == 'ssh':
            return self.device_steps(self.way.get() or self.default_way(), bool(self.prefs['gui_device_dlc']))
        return self.steps_here()

    def refresh_steps(self) -> None:
        """the list of the steps of the install that runs or ran last: sign, step, time; the whole time, the bar and the
        running step (called every 100 ms by pump while a run is active). Before one it is hidden but already filled
        with the steps to come; when it shows the sections give the room, the window stays as it is"""
        steps = self.steps or self.planned_steps()
        rows = steps.rows()
        for index, row in enumerate(rows):
            self.set_text('step_%d' % index, self.step_text(row), STEP_STYLES[row['state']])
        self.arrange_steps(len(rows))
        self.set_text('step_total', self.steps_total() if self.steps else '')
        self.set_text('progress_phase', self.progress_phase() if self.steps else '')
        self.set_text('progress_detail', self.part_text(steps.part) if self.steps and steps.ok is None and self.prefs['gui_steps'] else '')
        bar, percent = self.widgets['progress_bar'], steps.percent() if self.steps else 0
        if int(float(bar.cget('value'))) != percent:
            bar.configure(value=percent)
        lines, whole = self.widgets['step_lines'], self.prefs['gui_steps'] or steps.ok is False     # a stopped run shows where
        if whole != bool(lines.winfo_manager()):
            lines.pack(fill='x', before=bar) if whole else lines.pack_forget()
        status, room = self.widgets['sec_status'], whole or not self.steps or steps.ok is not None     # folded: the bar says enough
        if room != bool(status.winfo_manager()):
            status.grid() if room else status.grid_remove()
        holder = self.widgets['steps']
        if bool(self.steps) != bool(holder.winfo_manager()):
            holder.grid() if self.steps else holder.grid_remove()

    def arrange_steps(self, count: int) -> None:
        """the first count step lines in two columns, read downwards; laid out again only for another number of steps"""
        if self.arranged.get('steps') == [count]:
            return
        half = (count + 1) // 2
        for index in range(MAX_STEPS):
            label = self.widgets['step_%d' % index]
            if index < count:
                label.grid(row=index % half, column=index // half, sticky='w', padx=(0, 16))
            else:
                label.grid_remove()
        self.arranged['steps'] = [count]

    def step_text(self, row: dict) -> str:
        """one line of the step list: sign, step, time (left out steps say so, open ones have no time), beside a running
        copy its speed now"""
        text = '%s %s' % (STEP_SIGNS[row['state']], self.tr.get('Gui.Step.' + row['code']))
        if row['state'] == R.SKIPPED:
            return '%s · %s' % (text, self.tr.get('Gui.Step.Skipped'))
        if row['seconds'] is None:
            return text
        text = '%s · %s' % (text, R.clock(row['seconds']))
        part = self.steps.part
        if row['state'] != R.RUNNING or part.get('kind') != 'copy':
            return text
        return '%s · %s MB/s (%d Mbit/s)' % (text, self.number(part['mb_s']), round(part['mb_s'] * 8))

    def steps_total(self) -> str:
        """under the list: the time so far and about how much is left, at the end the whole time"""
        steps = self.steps
        if steps.ok is not None:
            return self.tr.get('Gui.Steps.Total', R.clock(steps.elapsed()))
        left = steps.left()
        so_far = self.tr.get('Gui.Steps.SoFar', R.clock(steps.elapsed()))
        return so_far + (self.tr.get('Gui.ProgressLeft', R.clock(left)) if left is not None else '')

    def progress_phase(self) -> str:
        """'Step 4 of 10: language files . 52 %', at the end that it is done or where it stopped"""
        steps, tr = self.steps, self.tr
        if steps.ok:
            return tr.get('Gui.Phase.done')
        code = steps.running()
        name = tr.get('Gui.Step.' + code) if code else '-'
        if steps.ok is False:
            return tr.get('Gui.Phase.failed', name)
        return tr.get('Gui.Phase.step', steps.current + 1, len(steps.steps), name, steps.percent())

    def part_text(self, part: dict) -> str:
        """how far the running step is, from its own lines: files, MB copied"""
        tr = self.tr
        if part.get('kind') == 'files':
            return tr.get('Gui.ProgressFiles', part['done'], part['total'], round(part['share'] * 100))
        if part.get('kind') in ('copy', 'unpack'):
            return tr.get('Gui.ProgressCopy', part['done'], part['total'])
        if part.get('kind') == 'fetch':
            return tr.get('Gui.ProgressFetch', part['name'], part['done'], part['total'])
        if part.get('kind') == 'there':
            return tr.get('Gui.ProgressThere', part['done'], part['total'])
        return ''

    def build_more(self, parent: 'ttk.Frame') -> None:
        """Show more: content choices, title update, the other buttons and the log (shown with Show more)"""
        box = self.section(parent, 'Gui.ContentSection', 'sec_content')
        tick = ttk.Checkbutton(box, variable=self.no_exe, command=self.remember_ticks)
        self.tx(tick, 'Gui.NoExe').pack(anchor='w')
        row = ttk.Frame(box)
        row.pack(fill='x', pady=(2, 0))
        self.tx(ttk.Label(row), 'Gui.Languages').pack(side='left')
        for code in SPEECH:
            ttk.Checkbutton(row, text=code, variable=self.speech[code],
                            command=self.remember_ticks).pack(side='left', padx=(6, 0))
        row = ttk.Frame(box)
        row.pack(fill='x', pady=(4, 0))
        self.tx(ttk.Label(row, width=14), 'Gui.Dlc.Tu').pack(side='left')
        ttk.Entry(row, textvariable=self.tu).pack(side='left', fill='x', expand=True, padx=4)
        browse = ttk.Button(row, command=lambda: self.browse(self.tu, 'file', what='tu'))
        self.tx(browse, 'Browse').pack(side='left')
        buttons = ttk.Frame(parent)
        self.widgets['more_buttons'] = buttons
        actions: list[tuple[str, str, Callable[[], None]]] = [
            ('btn_check', 'Check', lambda: self.on_check('btn_check')), ('btn_verify', 'Verify', self.on_verify),
            ('btn_extras', 'Gui.ApplyExtras', self.on_extras), ('btn_restore', 'Restore', self.on_restore),
            ('btn_log', 'Gui.OpenLog', self.on_open_log)]
        if self.os_name == 'nt':
            actions.append(('btn_diagnose', 'Diagnose', self.on_diagnose))
        for name, key, command in actions:
            button = ttk.Button(buttons, command=command)
            self.tx(button, key).pack(side='left', padx=(0, 6))
            self.widgets[name] = button
        self.build_log(parent)

    def look_for_updates(self) -> None:
        """at the start: is there a newer installer or extra (tru_update), off the window thread; a failure only stands in
        the log"""
        if not self.prefs['gui_updates'] or self.prefs['gui_offline']:
            return

        def ask() -> None:
            """the question and its answer in the log"""
            try:
                found = U.check()
            except U.Problem as exc:
                self.write(self.tr.get('Gui.Update.Failed', exc))
                return
            for line in U.lines(found):
                self.write(line)
            self.call_soon(lambda: self.show_update(found))
        threading.Thread(target=ask, daemon=True).start()

    def show_update(self, found: dict) -> None:
        """keep the answer and show it"""
        self.update = found
        self.refresh_update()

    def refresh_update(self) -> None:
        """the link beside Close: only there when something is newer"""
        found, link = self.update or {}, self.widgets['update']
        if not found.get('installer') and not found.get('extras'):
            link.pack_forget()
            return
        link.configure(text=self.tr.get('Gui.Update.Link'))
        link.pack(side='right', padx=(0, 8))

    def update_text(self) -> str:
        """what is newer, one line each"""
        tr, found = self.tr, self.update
        rows = [tr.get('Gui.Update.Row', 'Installer', found['have'], found['installer'])] if found['installer'] else []
        rows += [tr.get('Gui.Update.Row', row['title'], row['have'], row['new']) for row in found['extras']]
        return '\n'.join(rows)

    def on_update(self) -> None:
        """the click on the link: what is newer; with a real release page the offer to open it in the browser"""
        tr, found = self.tr, self.update
        if not found['page']:
            messagebox.showinfo(tr.get('Gui.Title'), self.update_text(), parent=self.root)
        elif messagebox.askyesno(tr.get('Gui.Title'), self.update_text() + '\n\n' + tr.get('Gui.Update.Open'), parent=self.root):
            webbrowser.open(found['page'])

    def build_log(self, parent: 'ttk.Frame') -> None:
        """the log (built once: every line of the session is in it, shown with Show more)"""
        box = self.section(parent, 'LogHeader', 'sec_log')
        self.log = tk.Text(box, height=7, wrap='word', relief='flat', font='TkFixedFont', width=80)
        log = self.log
        self.paint(log, lambda: log.configure(bg=PALETTES[self.theme]['field'], fg=PALETTES[self.theme]['fg'],
                                              insertbackground=PALETTES[self.theme]['fg']))
        bar = ttk.Scrollbar(box, command=log.yview)
        log.configure(yscrollcommand=bar.set)
        bar.pack(side='right', fill='y')
        log.pack(fill='both', expand=True)
        log.insert('end', '\n'.join(self.log_text) + ('\n' if self.log_text else ''))
        log.see('end')

    def build_bottom(self, parent: 'ttk.Frame') -> None:
        """the parts that never scroll: the status, the line of what runs, Install, Show more / Show less, Close
        (refresh_bottom sets their texts and states), under them the steps of an install"""
        row = ttk.Frame(parent)
        row.grid(row=6, column=0, sticky='ew', pady=(6, 0))
        self.widgets['button_row'] = row
        self.build_steps(parent)
        install = ttk.Button(row, command=self.on_install, style='Accent.TButton')
        install.pack(side='left')
        self.widgets['install'] = install
        more = ttk.Button(row, command=self.toggle_more)
        more.pack(side='left', padx=(8, 0))
        self.widgets['more'] = more
        self.tx(ttk.Button(row, command=self.on_close), 'Close').pack(side='right')
        self.widgets['update'] = ttk.Button(row, style='Link.TButton', command=self.on_update)     # shown by refresh_update
        line = self.wrap(ttk.Label(parent, text='', style='Muted.TLabel', wraplength=WRAP, justify='left'), 0)
        line.grid(row=4, column=0, sticky='ew', pady=(6, 0))     # what runs (seconds), then what came out
        parent.rowconfigure(4, minsize=self.line_height() + 6)   # its line stays free when it says nothing
        self.widgets['activity'] = line
        self.build_status(parent)

    def install_text(self) -> str:
        """Install / Install again / Install on the device"""
        remote = self.prefs['gui_target'] == 'ssh'
        return self.tr.get('Gui.Dev.Install' if remote else 'Gui.Reinstall' if self.restored() else 'Gui.Install')

    def install_allowed(self) -> bool:
        """Install on: over ssh with a device and the tick "Allow ssh" (its own check decides there), here unless NOT
        READY for a reason installing again does not repair"""
        if self.prefs['gui_target'] == 'ssh':
            return ssh_target(self.prefs) is not None and bool(self.prefs['gui_ssh_allow']) and not self.tools.left_out()
        codes = {p['code'] for p in (self.report or {}).get('problems') or []}
        if not codes and self.kit_text():              # only the kit is missing: the click says what to do
            return True
        return not (self.check_state()[0] == 'not_ready' and not codes & FIXED_BY_INSTALL)

    def refresh_bottom(self) -> None:
        """the texts and states of Install and Show more / Show less, the run buttons, the line above the buttons"""
        self.set_text('more', self.tr.get('Gui.Less' if self.more else 'Gui.More'))
        self.refresh_buttons()
        self.refresh_activity()

    def refresh_buttons(self) -> None:
        """the buttons that start a run: grey while a run is active (the line above the buttons says why), the pressed
        one says that it runs; Install also follows its own rule"""
        pressed = (self.run or {}).get('button')
        for name, key in RUN_BUTTONS.items():
            button = self.widgets.get(name)
            if button is None:
                continue
            text = self.install_text() if name == 'install' else self.tr.get(key)
            if self.busy and name == pressed:
                text = self.tr.get('Gui.Act.Button', text)
            self.set_text(name, text)
            free = not self.busy and (name != 'install' or self.install_allowed()) and (name != 'tools_button' or bool(self.tools.picked()))
            button.state(['!disabled'] if free else ['disabled'])

    def what_text(self, what: str | None) -> str:
        """the name of a run for the player (check, QuickCheck, install ...)"""
        return self.tr.get('Gui.Act.What.' + what) if what else ''

    def activity_text(self) -> tuple[str, str]:
        """(text, style) of the line above the buttons: what runs and for how long, else how the last run ended
        (highlighted for FLASH_S), else nothing"""
        tr = self.tr
        if self.run:
            text = tr.get('Gui.Act.Running', self.what_text(self.run['what']),
                          R.clock(int(time.monotonic() - self.run['start'])))
            if self.run['what'] == 'tools' and self.tools.progress:
                text += ' · ' + self.tools.progress
            if self.pending_check:
                text += ' · ' + tr.get('Gui.Act.Queued')
            return text, 'Busy.TLabel'
        if not self.activity:
            return '', 'Muted.TLabel'
        result = self.activity['result']() if self.activity.get('result') else ''
        text = tr.get('Gui.Act.Done', self.what_text(self.activity['what']), R.clock(self.activity['seconds']))
        text += (': ' + result) if result else '.'
        return text, 'Flash.TLabel' if time.monotonic() < self.activity['until'] else 'Muted.TLabel'

    def refresh_activity(self) -> None:
        """the line above the buttons (called every 100 ms by pump: the seconds count, the highlight ends)"""
        if 'activity' in self.widgets:
            self.set_text('activity', *self.activity_text())

    # ---------------------------------------------------------- theme
    def apply_theme(self, top: 'tk.Misc | None' = None) -> None:
        """the ttk palette of the current theme (on the main window, or a dialog)"""
        p = PALETTES[self.theme]
        style = self.style
        family = tkfont.nametofont('TkDefaultFont').actual('family')     # a font name, not the name of a Tk font
        style.configure('.', background=p['bg'], foreground=p['fg'], fieldbackground=p['field'],
                        bordercolor=p['button'], lightcolor=p['bg'], darkcolor=p['bg'], troughcolor=p['field'])
        style.configure('TLabelframe', background=p['bg'], bordercolor=p['muted'])
        style.configure('TLabelframe.Label', background=p['bg'], foreground=p['accent'])
        style.configure('Warn.TLabelframe', background=p['warn_bg'], bordercolor=p['warn'])
        style.configure('Warn.TLabelframe.Label', background=p['warn_bg'], foreground=p['warn'])
        style.configure('Warn.TFrame', background=p['warn_bg'])
        style.configure('Warn.TLabel', background=p['warn_bg'], foreground=p['warn'])
        # indicatorforeground = the tick of clam: black by default, unreadable on the dark field (seen 2026-12-21)
        style.configure('Warn.TCheckbutton', background=p['warn_bg'], foreground=p['fg'],
                        indicatorbackground=p['field'], indicatorforeground=p['fg'])
        style.map('Warn.TCheckbutton', background=[('active', p['warn_bg'])])
        style.configure('Title.TLabel', font=(family, 13, 'bold'), foreground=p['fg'])
        style.configure('Muted.TLabel', foreground=p['muted'])
        style.configure('Ok.TLabel', foreground=p['ok'])
        style.configure('WarnText.TLabel', foreground=p['warn'])
        style.configure('Bad.TLabel', foreground=p['bad'])
        style.configure('Busy.TLabel', foreground=p['accent'], font=(family, 9, 'bold'))   # a run is active
        style.configure('Flash.TLabel', background=p['select'], foreground=p['fg'], font=(family, 9, 'bold'))
        for name, colour in (('StatusOk', 'ok'), ('StatusWarn', 'warn'), ('StatusBad', 'bad'), ('StatusMuted', 'muted')):
            style.configure(name + '.TLabel', font=(family, 11, 'bold'), foreground=p[colour])
        for name, colour in (('HeadOk', 'ok'), ('HeadBad', 'bad')):       # the headline of the message window
            style.configure(name + '.TLabel', font=(family, 15, 'bold'), foreground=p[colour])
        style.configure('TButton', background=p['button'], foreground=p['fg'], padding=(10, 4))
        style.map('TButton', background=[('active', p['select']), ('disabled', p['bg'])],
                  foreground=[('disabled', p['muted'])])
        style.configure('Flag.TButton', width=0, padding=(6, 2))          # the language button, as wide as its flag and arrow
        style.configure('Accent.TButton', background=p['accent'], foreground=p['bg'], padding=(16, 5))
        style.map('Accent.TButton', background=[('active', p['select']), ('disabled', p['button'])],
                  foreground=[('active', p['fg']), ('disabled', p['muted'])])
        style.configure('Link.TButton', background=p['bg'], foreground=p['accent'], borderwidth=0, padding=(4, 0),
                        relief='flat')
        style.map('Link.TButton', background=[('active', p['bg'])], foreground=[('active', p['fg'])])
        style.configure('TEntry', fieldbackground=p['field'], foreground=p['fg'], insertcolor=p['fg'])
        style.map('TEntry', fieldbackground=[('readonly', p['field'])])
        style.configure('TCombobox', fieldbackground=p['field'], foreground=p['fg'], background=p['button'],
                        arrowcolor=p['fg'])
        style.map('TCombobox', fieldbackground=[('readonly', p['field'])], foreground=[('readonly', p['fg'])])
        style.configure('TCheckbutton', background=p['bg'], foreground=p['fg'], indicatorbackground=p['field'],
                        indicatorforeground=p['fg'])
        style.map('TCheckbutton', background=[('active', p['bg'])], foreground=[('disabled', p['muted'])])
        style.configure('TRadiobutton', background=p['bg'], foreground=p['fg'], indicatorbackground=p['field'],
                        indicatorforeground=p['fg'])
        style.map('TRadiobutton', background=[('active', p['bg'])], foreground=[('disabled', p['muted'])])
        style.configure('TNotebook', background=p['bg'], bordercolor=p['muted'])
        style.configure('TNotebook.Tab', background=p['button'], foreground=p['fg'], padding=(10, 4))
        style.map('TNotebook.Tab', background=[('selected', p['field'])], foreground=[('selected', p['accent'])])
        style.configure('Horizontal.TProgressbar', background=p['accent'], troughcolor=p['field'])
        style.configure('Treeview', background=p['field'], fieldbackground=p['field'], foreground=p['fg'])
        style.configure('Treeview.Heading', background=p['button'], foreground=p['fg'])
        (top or self.root).configure(background=p['bg'])
        self.root.option_add('*TCombobox*Listbox.background', p['field'])
        self.root.option_add('*TCombobox*Listbox.foreground', p['fg'])

    def missing_for(self, code: str) -> list[str]:
        """the keys used so far without a text in language code (English falls back to the key itself)"""
        found = self.missing_keys | {(self.tr.code, key) for key in self.tr.missing}
        return sorted(key for lang, key in found if lang == code)

    def toggle_more(self) -> None:
        """Show more / Show less: the parts are shown or hidden in place"""
        self.more = not self.more
        self.remember(gui_more=self.more)
        self.refresh()

    # ---------------------------------------------------------- settings
    def open_settings(self, show: bool = True) -> 'SettingsDialog':
        """the settings dialog (one at a time)"""
        if self.dialog is not None and self.dialog.top.winfo_exists():
            self.dialog.top.lift()
            return self.dialog
        self.dialog = SettingsDialog(self, show)
        return self.dialog

    def apply_settings(self, values: dict) -> bool:
        """OK in the settings dialog: write the gui_ keys, then use them (language, theme, estimate); False when the
        file could not be written (the dialog stays open)"""
        try:
            changed, backup = save_gui_settings(self.settings_path, values)
        except (OSError, ValueError) as exc:
            self.write(self.tr.get('Gui.SaveFailed', exc))
            messagebox.showerror(self.tr.get('Gui.SettingsTitle'), self.tr.get('Gui.SaveFailed', exc), parent=self.root)
            return False
        values = dict(self.prefs, **values)            # the dialog has no window choices (WINDOW_DEFAULTS)
        if any(values[k] != self.prefs[k] for k in ('gui_ssh_host', 'gui_ssh_user', 'gui_ssh_port', 'gui_target')):
            self.quick = self.place = self.device_result = None       # another device: its measurements are gone
            self.measured = {}
            self.forget_run()
        place_changed = values['gui_build_place'] != self.prefs['gui_build_place']
        self.prefs = values
        if place_changed:                              # "Where to build" set anew: it counts, not the last click
            self.remember(gui_way='')
        self.way.set('')                               # the way setting may have changed: chosen again on build
        if changed:
            self.write(self.tr.get('Gui.Saved', self.settings_path, ', '.join(changed)))
            if backup:
                self.write(self.tr.get('Gui.SavedBackup', backup))
        language, theme = self.pref_language(), self.resolve_theme()
        self.estimate = self.estimate_now()
        if theme != self.theme:
            self.theme = theme
            self.repaint()
        if language != self.lang:
            self.set_language(language)                # refreshes too
        else:
            self.refresh()
        return True

    def estimate_now(self) -> dict | None:
        """the build minutes of tru_platform for this device with the conversion and processes chosen"""
        if self.hw is None or self.report is None:
            return None
        hw = dict(self.hw)
        jobs = self.prefs['gui_jobs']
        if jobs:
            hw.update(physical_cores=jobs, ram_avail_mb=None, ram_total_mb=None)
        est = P.build_estimate(hw, 'native' if self.fast_build() else 'numpy')
        return dict(seconds=est['seconds'], workers=est['workers'], jobs_set=bool(jobs), source=est['source'])

    def forget_run(self) -> None:
        """another target or folder, or a new check asked for: the steps and the result of the last install do not count
        any more (not while one runs)"""
        if self.busy:
            return
        self.steps = self.installed = self.stopped = None
        if self.device_result is not None and not self.device_result.get('ok'):
            self.device_result = None

    # ---------------------------------------------------------- log and threads
    def write(self, line: str) -> None:
        """a log line (from any thread: through the queue)"""
        self.lines.put(line)

    def event(self, kind: str, value: object) -> None:
        """a progress event from the run thread (phase name, or the exit code at the end)"""
        self.lines.put((kind, value))

    def call_soon(self, action: Callable[[], None]) -> None:
        """action on the window thread, after the lines queued before it (from a run thread; no tk call there)"""
        self.lines.put(('call', action))

    def pump(self) -> None:
        """move queued lines into the log and the progress state; the line above the buttons; start the check again
        after an install"""
        self.drain()
        self.refresh_activity()
        if self.steps is not None and self.steps.ok is None:
            self.refresh_steps()
        if self.recheck and not self.busy:
            self.recheck = False
            self.on_check()
        self.root.after(100, self.pump)

    def drain(self) -> None:
        """every queued item now"""
        try:
            while True:
                self.take(self.lines.get_nowait())
        except queue.Empty:
            pass

    def take(self, item: object) -> None:
        """one queued item: a log line (also read for the steps), a step that starts, the end of an install or a run"""
        if isinstance(item, tuple):
            kind, value = item
            if kind == 'run_end':
                self.end_run(value)
                return
            if kind == 'call':                         # a run thread fills the window: on the window thread, in order
                value()
                return
            if kind == 'step' and self.steps is not None:
                self.steps.begin(value)
            elif kind == 'done':
                self.take_done(value)
            self.refresh_steps()
            return
        line = str(item)
        self.log_text.append(line)
        self.run_lines.append(line)
        run_log.note(line)                             # the run's log file (the window's lines and tool output)
        if self.steps is not None and self.steps.ok is None and self.steps.feed(line):
            self.refresh_steps()
        if self.log is not None and self.log.winfo_exists():
            self.log.insert('end', line + '\n')
            self.log.see('end')

    def take_done(self, value: object) -> None:
        """the programs of a run ended: value = the exit code, or the text of an error of the window itself. The game
        folder may have changed: the check runs again after the run"""
        self.run_end = value
        what = (self.run or {}).get('what')
        if self.steps is not None and what in (None, 'install', 'device'):
            self.steps.finish(value == 0)
        self.recheck = what is None or what in MESSAGE_RUNS

    def run_async(self, work: Callable[[], 'Callable[[], str] | None'], what: str, button: str | None = None) -> bool:
        """work in a thread, one run at a time. At once: the run buttons grey, the pressed one (button) says it runs,
        the line above the buttons counts the seconds; at the end that line shows what came out (work returns a
        function for that text, so it follows a language switch), highlighted for FLASH_S, and a check asked for
        meanwhile starts. Another run asked for during one: a box says what runs, since when and that the click was
        not carried out (the buttons are grey then, so only a way around them gets there)"""
        if self.busy:
            self.busy_message(what)
            return False
        self.busy = True
        self.run = dict(what=what, button=button, start=time.monotonic())
        self.run_lines, self.run_end = [], None
        self.refresh_buttons()
        self.refresh_activity()

        def wrapper() -> None:
            """run work, log its error, then hand the end to the window thread"""
            result = None
            try:
                result = work()
            except (OSError, RuntimeError, ValueError) as exc:
                error = str(exc)
                self.write(self.tr.get('Failed', error))
                self.event('done', error)
                result = lambda: self.tr.get('Gui.Act.Error', error)     # noqa: E731
            finally:
                self.lines.put(('run_end', result))
        threading.Thread(target=wrapper, daemon=True).start()
        return True

    def end_run(self, result: 'Callable[[], str] | None') -> None:
        """a run ended (window thread): buttons free, the end line highlighted and in the log, a waiting check starts,
        the message window for an install, verify, restore or extras"""
        run, self.run, self.busy = self.run or {}, None, False
        if run.get('what') == 'check':                 # also after an error: after_check did not run then
            self.checking = False
        seconds = time.monotonic() - run.get('start', time.monotonic())
        self.activity = dict(what=run.get('what'), seconds=int(seconds), result=result, until=time.monotonic() + FLASH_S)
        self.write(self.activity_text()[0])
        self.message_after(run.get('what'), seconds)
        self.refresh()
        if self.pending_check:
            self.pending_check = self.recheck = False
            self.on_check()

    # ---------------------------------------------------------- the message at the end of a run
    def message_after(self, what: str | None, seconds: float) -> None:
        """fill and show the message window for the run that just ended; remember a good install for the status"""
        if what not in MESSAGE_RUNS or self.run_end is None:
            return
        ok = self.run_end == 0
        host = self.run_host if what == 'device' else ''
        game = (self.device_result or {}).get('game') or '' if what == 'device' else self.game.get()
        install = what in ('install', 'device')
        code, line = ('', '') if ok else ('', self.run_end) if isinstance(self.run_end, str) else R.reason(self.run_lines)
        nothing = ok and install and bool((self.device_result or {}).get('nothing') if what == 'device' else self.nothing)
        self.message = dict(what=what, ok=ok, nothing=nothing, seconds=seconds, host=host, game=game, code=code, line=line,
                            step=self.steps.running() if install and self.steps else '',
                            credits=self.steps.failed_credits() if install and self.steps else [],
                            log=str(self.log_target()))
        if install and ok and not (nothing and what == 'install'):     # nothing done on this PC: the check says INSTALLED
            check = (self.device_result or {}).get('check') or {}
            self.installed = dict(target='ssh' if what == 'device' else 'this', host=host, game=game, seconds=seconds,
                                  build=check.get('record_build'), check=check if nothing else None)
        elif what == 'install' and not ok:
            self.stopped = self.message
        elif what == 'restore' and ok:
            self.steps = self.installed = self.stopped = None
        self.write(' '.join(self.message_texts(self.message)))
        self.box.show()

    def message_texts(self, message: dict) -> tuple[str, str]:
        """(headline, lines) of the message window in the language of the window"""
        tr, ok = self.tr, message['ok']
        kind = 'install' if message['what'] == 'device' else message['what']
        head = tr.get('Gui.Msg.%s.%s' % (kind, 'same' if message.get('nothing') else 'ok' if ok else 'bad'))
        where = tr.get('Gui.Msg.Device', message['host'], message['game'] or '-') if message['what'] == 'device' else \
            tr.get('Gui.Msg.Here', message['game'] or '-')
        lines = [where, tr.get('Gui.Msg.Time', R.clock(message['seconds']))]
        if not ok:
            return head, '\n'.join(lines + self.stop_lines(message) + ['', tr.get('Gui.Msg.Log', message['log'])])
        lines += [tr.get('Gui.Msg.NoCredits', number) for number in message['credits']]
        if kind == 'install':
            lines += ['', tr.get('Gui.Next.device') if message['what'] == 'device' else self.next_step()]
        return head, '\n'.join(lines)

    def stop_lines(self, message: dict) -> list[str]:
        """where a run stopped and why, for the player: the step, the reason in the window's words, else the line the
        program ended with"""
        tr = self.tr
        lines = []
        if message['what'] == 'device' and self.device_result:
            lines.append(self.device_result_text())
        elif message['step']:
            lines.append(tr.get('Gui.Msg.Step', tr.get('Gui.Step.' + message['step'])))
        if message['code']:
            lines.append(tr.get('Gui.Msg.Reason', tr.get('Gui.Reason.' + message['code'])))
        if message['line']:
            lines.append(tr.get('Gui.Msg.Line', message['line'][:300]))
        return lines

    def busy_message(self, what: str) -> None:
        """a box for a run asked for while another runs: what runs, since when, what happened to the click"""
        run = self.run or {}
        text = self.tr.get('Gui.Act.Busy', self.what_text(run.get('what')),
                           R.clock(int(time.monotonic() - run.get('start', time.monotonic()))), self.what_text(what))
        self.write(text.replace('\n\n', ' '))
        messagebox.showinfo(self.tr.get('Gui.Title'), text, parent=self.root)

    def exit_result(self, code: int) -> Callable[[], str]:
        """the end text of a run with an exit code (all good / an error with the code and where the details are)"""
        if code == 0:
            return lambda: self.tr.get('Gui.Act.Ok')
        return lambda: self.tr.get('Gui.Act.Bad', code, self.tr.get('Gui.More'))

    def run_logged(self, command: list[str], env: dict | None = None) -> Callable[[], str]:
        """run_command, then its end text (for run_async)"""
        code = self.run_command(command, env)
        self.event('done', code)
        return self.exit_result(code)

    def run_command(self, command: list[str], env: dict | None = None) -> int:
        """a process with its output in the log; returns the exit code"""
        self.write(self.tr.get('Gui.RunStart', ' '.join('"%s"' % c if ' ' in c else c for c in command)))
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                   encoding='utf-8', errors='replace', env=env)
        for line in process.stdout or []:
            self.write('  ' + line.rstrip())
            self.nothing = self.nothing or R.NOTHING in line
        code = process.wait()
        self.write(self.tr.get('Finished', code))
        return code

    # ---------------------------------------------------------- check
    def on_check(self, button: str | None = None) -> None:
        """setup check in a thread (with the hardware for the estimate and the credits in the game folder); during
        another run it is noted and starts after it (no box: a folder chosen meanwhile is checked then)"""
        if self.busy:
            if not self.pending_check:
                self.pending_check = True
                self.write(self.tr.get('Gui.Act.QueuedLog', self.what_text((self.run or {}).get('what'))))
            self.refresh_activity()
            return
        if button:                                     # the player asks: what the check says counts, not the last run
            self.forget_run()
        options = self.check_options()
        hw = self.hw

        def work() -> Callable[[], str]:
            """the check off the window thread; the window is filled on it"""
            found = self.check_result(options, hw)
            self.call_soon(lambda: self.after_check(*found))
            return lambda: self.tr.get('Gui.Status.' + self.status_state()[0])
        if self.run_async(work, 'check', button):
            self.write(self.tr.get('Searching'))
            self.checking = True
            self.refresh()

    def check_result(self, options: dict, hw: dict | None) -> tuple:
        """what after_check takes, from the check in a process of its own: Python runs one thread at a time and gives
        the window no turn while it parses a big JSON file (measured 1.4 s with a thread). When that process does not
        answer the check runs in this one"""
        if self.check_apart:
            try:
                return check_in_process(options, hw)
            except (OSError, ValueError) as exc:
                self.write(self.tr.get('Gui.CheckHere', exc))
        return full_check(options, hw)

    def check_options(self) -> dict:
        """the arguments of tru_setup.check from the fields, tick boxes and settings (read on the window thread)"""
        return dict(game=self.game.get() or None, dlc=self.dlc.get() or None, kit=self.kit() or None,
                    allow_cheats=self.allow_cheats(), no_exe=bool(self.no_exe.get()), tu=self.tu.get() or None,
                    ffmpeg_path=self.prefs['gui_ffmpeg'] or None, 
                    discover=not self.args.no_discover,
                    more=self.exe_options() + ([] if self.prefs['gui_offline'] else ['--fetch-tools']))

    def exe_options(self) -> list[str]:
        """the install options of the settings that decide the way to the kit's tru.exe, for the check"""
        more: list[str] = []
        for key, flag in (('gui_exe_source', '--exe-source'), ('gui_clang', '--clang')):
            more += [flag, self.prefs[key]] if self.prefs[key] else []
        return more + [flag for key, flag in EXPERT_FLAGS if key in ('gui_dlc1_only', 'gui_no_exe_migrate') and self.prefs[key]]

    @staticmethod
    def check_with_tu(options: dict) -> tuple[dict, dict | None]:
        """the check (off the window thread) with the title update looked for near the DLC folder when the field is
        empty or names a file that is gone (tru_setup.find_title_update: only a find that passes the size / md5
        check is taken). Without a DLC folder in the fields the check finds it first; a TU found then runs the check
        once more with it. Returns (report, the search or None when none ran)"""
        if options['tu'] and os.path.exists(options['tu']):
            return S.check(**options), None
        gone = options['tu']
        options = dict(options, tu=None)
        search = None
        if options['dlc'] and os.path.isdir(options['dlc']):
            search = dict(S.find_title_update(Path(options['dlc'])), gone=gone, folder=options['dlc'])
            options['tu'] = search['path']
        report = S.check(**options)
        folder = (report.get('dlc') or {}).get('folder')
        if search is None and folder and os.path.isdir(folder):
            search = dict(S.find_title_update(Path(folder)), gone=gone, folder=folder)
            if search['path']:
                report = S.check(**dict(options, tu=search['path']))
        return report, search

    def after_check(self, report: dict, hw: dict, credits_in_game: bool, tu_find: dict | None = None) -> None:
        """fill the fields, log the details and the verdict"""
        self.checking = False
        if tu_find is not None:
            self.take_tu(tu_find, report)
        self.report, self.hw, self.credits_in_game = report, hw, credits_in_game
        self.games = [g['path'] for g in report['games']]
        if not self.game.get() and report['game']:
            self.game.set(report['game'])
        if not self.dlc.get() and report.get('dlc'):
            self.dlc.set(report['dlc']['folder'])
        self.estimate = self.estimate_now()            # the credits tick: refresh_credits (on when they can be built)
        self.refresh()
        self.log_report(report)

    def take_tu(self, search: dict, report: dict) -> None:
        """the title update search of a check into the field, the log and the settings (gui_tu: the next start has
        it); every further find and every file that failed the check is named in the log"""
        tr = self.tr
        if search.get('gone'):
            self.write(tr.get('Gui.Tu.Gone', search['gone']))
        if not search['path']:                         # the check may have it all the same: in its Xbox package
            if (((report.get('dlc') or {}).get('files') or {}).get(S.TITLE_UPDATE) or {}).get('state') not in OK_STATES:
                self.write(tr.get('Gui.Tu.None', search['folder']))
        else:
            self.tu.set(search['path'])
            self.write(tr.get('Gui.Tu.Found', search['path']))
        for path in search['valid'][1:]:
            self.write(tr.get('Gui.Tu.Further', path))
        for path, state in search['other']:
            self.write(tr.get('Gui.Tu.Rejected', path, state))
        self.remember_tu()

    def remember_tu(self) -> None:
        """keep the title update field as gui_tu in the settings file (written only when it differs)"""
        value = self.tu.get().strip()
        if value == self.prefs['gui_tu'] or self.settings_error:
            return
        try:
            save_gui_settings(self.settings_path, dict(self.prefs, gui_tu=value))
        except (OSError, ValueError) as exc:
            self.write(self.tr.get('Gui.SaveFailed', exc))
            return
        self.prefs['gui_tu'] = value
        self.write(self.tr.get('Gui.Tu.Saved', self.settings_path))

    def log_report(self, report: dict) -> None:
        """the details of the check into the log: tools, stages, processes, problems, notes, verdict"""
        tr = self.tr
        self.write(tr.get('ToolsHeader') + ':')
        for row in self.tool_rows(report):
            self.write('  %s: %s - %s' % row[:3])
        self.write(tr.get('Gui.StagesSection') + ':')
        for row in self.stage_rows(report):
            self.write('  %s: %s - %s' % row[:3])
        for proc in report['running']:
            self.write(tr.get('Setup.Running', proc['pid'], proc['path']))
        if not report['running']:
            self.write(tr.get('Gui.ProcessesNone'))
        for finding in report['problems'] + report['notes']:
            self.write('- ' + window_finding(finding, tr))
        if report.get('proton_launch'):                # a line of its own, to select and copy into Steam
            self.write(tr.get('Setup.ProtonLaunch'))
            self.write('    ' + report['proton_launch'])
        if self.estimate:
            self.write(tr.get('Gui.EstimateSource', self.estimate['source']))
        key, args = S.verdict(report)                  # the same verdict as the text check
        self.write(tr.get(key, *args))

    def tool_rows(self, report: dict) -> list[tuple[str, str, str, str]]:
        """Python, venv, tkinter, modules, ffmpeg, the native library, ModLoader, free space"""
        tr = self.tr
        env = report['environment']
        ready, missing = tr.get('State.ready'), tr.get('State.missing')
        rows = [(tr.get('Tool.Python'), ready, '%s %s' % (env['python'], env['executable']), 'ok'),
                (tr.get('Gui.Tool.Venv'), tr.get('Setup.Yes' if env['venv'] else 'Setup.No'), sys.prefix, 'ok'),
                (tr.get('Gui.Tool.Tk'), ready, env['tkinter'], 'ok')]
        for name, (have, pin) in env['modules'].items():
            tag = 'bad' if not have else 'ok' if have == pin else 'warn'
            state = missing if not have else ready if have == pin else tr.get('State.warning')
            rows.append((name, state, '%s (pinned %s)' % (have or '-', pin), tag))
        ff = env['ffmpeg']
        fetched = {r['name'] for r in report.get('fetch') or []}
        state = ready if ff['xma'] else tr.get('State.fetch') if tru_tools.FFMPEG in fetched else missing
        rows.append((tr.get('Tool.Ffmpeg'), state, '%s %s' % (ff['path'] or '-', 'XMA' if ff['xma'] else ''),
                     'ok' if ff['xma'] else 'warn'))
        setup = report.get('launcher_sets_up') or []
        state = env.get('native')
        if state:                                      # native = ok, numpy = slower but the same bytes, none = no build
            none_tag = 'warn' if 'numpy' in setup else 'bad'       # numpy missing: the launcher sets it up
            rows.append((tr.get('Gui.Tool.Conversion'), S.native_text(state, tr), state['path'] if state['native'] else state['reason'] or '',
                         {'native': 'ok', 'numpy': 'warn'}.get(state['runs'], none_tag)))
        if report['game'] and S.tru_find.is_game(report['game']):
            have, code = S.tru_find.modloader_state(report['game'])
            rows.append((tr.get('Tool.ModLoader'), ready if have else missing, tr.get('Setup.ModLoader.' + code),
                         'ok' if have else 'warn'))
        space = report['free_gb']['game']
        rows.append((tr.get('Gui.Tool.Space'), '%s GB' % (round(space, 1) if space is not None else '-'),
                     report['game'] or '-', 'bad' if any(p['code'] == 'low_space' for p in report['problems']) else 'ok'))
        return rows

    def stage_rows(self, report: dict) -> list[tuple[str, str, str, str]]:
        """exe, backups, kit relation, install record"""
        tr = self.tr
        stages = report.get('stages') or {}
        rows: list[tuple[str, str, str, str]] = []
        exe = stages.get('exe')
        if exe:
            rows.append((tr.get('Gui.Stage.Exe'), exe['stage'] or exe['kind'], S.exe_text(exe, tr),
                         'warn' if exe['kind'] == 'unknown' else 'ok'))
        for backup in stages.get('backups', []):
            rows.append((tr.get('Gui.Stage.Backup'), backup['stage'] or backup['kind'], backup['name'], 'ok'))
        way = stages.get('exe_way')
        if way:                                        # no way: the install would stop before the build (not with --no-exe)
            rows.append((tr.get('Gui.Stage.ExeWay'), way['kind'] or '-', S.exe_way_text(way, tr),
                         'ok' if way['kind'] else 'warn' if report.get('no_exe') else 'bad'))
        kit = stages.get('kit')
        if kit:
            relation = kit['relation'] or 'unknown'
            rows.append((tr.get('Gui.Stage.Plan' if kit.get('plan') else 'Gui.Stage.Kit'), str(kit['build']), tr.get(
                'Setup.KitRel.' + relation, exe['stage'] if exe else '?', kit['exe_stage'] or '?') + (
                    ' · ' + tr.get('Setup.KitOther') if kit.get('installed') is False else ''),
                'warn' if relation in ('newer', 'unknown', 'branch') else 'ok'))
        record = stages.get('record')
        text = tr.get('Setup.NoRecord') if record is None else tr.get(
            'Setup.Record', record.get('build'), record.get('files', 0), record.get('ok', 0),
            record.get('missing', 0), record.get('changed', 0))
        bad = record is not None and (record.get('missing') or record.get('changed'))
        rows.append((tr.get('Gui.Stage.Record'), str((record or {}).get('build') or '-'), text, 'bad' if bad else 'ok'))
        return rows

    # ---------------------------------------------------------- actions
    def need(self, *names: str) -> bool:
        """True when the named folders are there, else a message that says what is missing and where to set it"""
        missing = {'game': '' if self.game.get() else self.tr.get('Gui.NeedGame'),
                   'dlc': '' if self.dlc.get() else self.tr.get('Gui.NeedDlc'), 'kit': self.kit_text()}
        for name in names:
            if missing[name]:
                messagebox.showwarning(self.tr.get('Gui.Title'), missing[name], parent=self.root)
                return False
        return True

    def game_closed(self) -> bool:
        """True when no tru.exe runs from the game folder (after closing it on request)"""
        guard = S.ProcessGuard()
        for proc in S.list_processes(game=self.game.get()):
            if not proc.under_game:
                continue
            self.write(self.tr.get('Setup.Running', proc.pid, proc.path))
            result = S.close_process(proc, guard, self.ask)
            self.write(self.tr.get('Gui.CloseResult.' + result))
            if result in ('kept', 'running'):
                return False
        return True

    def ask(self, key: str) -> bool:
        """a yes / no question (close / force the game)"""
        return bool(messagebox.askyesno(self.tr.get('Gui.CloseTitle'), self.tr.get(key), parent=self.root))

    def installer(self, *args: str) -> list[str]:
        """the install_dlc.py command line"""
        command = [sys.executable, '-u', '-I', str(INSTALLER)] + list(args)
        return command + (['--allow-cheats'] if self.allow_cheats() else [])

    def extra_flags(self, installed: set[str]) -> list[str]:
        """--extra / --no-extra for the ticked boxes against the installed (or default) extras"""
        flags: list[str] = []
        for ident, var in sorted(self.extra_vars.items()):
            if var.get() and ident not in installed:
                flags += ['--extra', ident]
            if not var.get() and ident in installed:
                flags += ['--no-extra', ident]
        return flags

    def install_args(self) -> list[str]:
        """install_dlc.py options of Install (also its --check-inputs): folders, extras, --no-exe, credits, languages,
        title update, tool paths, processes and the expert flags of the settings"""
        defaults = {r['id'] for r in S.extras_report(None, True)['available'] if r['default'] == 'on'}
        base = ['--game', self.game.get(), '--dlc', self.dlc.get(), '--kit', self.kit()]
        base += self.extra_flags(defaults)
        base += ['--no-exe'] if self.no_exe.get() else []
        base += self.credit_flags() + self.speech_flags() + self.loader_flags() + self.tool_flags('') + self.library_flags()
        base += ['--xbox-tu', self.tu.get()] if self.tu.get() else []
        for key, flag, _kind in TOOL_PATHS:
            if self.prefs[key]:
                base += [flag, self.prefs[key]]
        base += ['--jobs', str(self.prefs['gui_jobs'])] if self.prefs['gui_jobs'] else []
        if self.restored() and not self.prefs['gui_reinstall']:
            base.append('--reinstall')                 # Steam put its files back: the same build again
        for key, flag in EXPERT_FLAGS:
            if self.prefs[key] and key == 'gui_timing':
                base += [flag, str(run_log.log_dir() / ('install_timing_%s.jsonl' % time.strftime('%Y%m%d_%H%M%S')))]
            elif self.prefs[key] and key != 'gui_allow_cheats':     # --allow-cheats: installer() adds it
                base.append(flag)
        return base

    def credit_flags(self) -> list[str]:
        """--no-credits without the tick: every install makes the missing movies by itself"""
        return [] if self.credits.get() else ['--no-credits']

    def loader_flags(self) -> list[str]:
        """--modloader: the install adds ModLoader where it is missing (a download: not when the settings forbid it, and not
        without its tick)"""
        return [] if self.prefs['gui_offline'] or not self.tools.wanted('loader') else ['--modloader']

    def tool_rows_missing(self, way: str) -> list[dict]:
        """the tools the run downloads (tru_tools rows): the missing ones with a tick"""
        return [row for row in self.tool_rows_open(way) if self.tools.wanted(row['name'].lower())]

    def tool_rows_open(self, way: str) -> list[dict]:
        """the missing tools the installer could download: the ones the check named; way 'device' (it builds itself): ffmpeg there
        and Steamless here (this PC unlocks the tru.exe for it), unless the QuickCheck saw a fitting one there"""
        if self.prefs['gui_offline']:
            return []
        named = list((self.report or {}).get('fetch') or [])
        if way != 'device':
            return named
        rows = [] if self.device_ffmpeg() else [tru_tools.tool_row(tru_tools.FFMPEG_LINUX)]
        return rows + ([] if self.device_exe() else [row for row in named if row['name'] == tru_tools.STEAMLESS])

    def tool_flags(self, way: str) -> list[str]:
        """--fetch-tools: something the question names, or every download is allowed unasked (settings)"""
        missing, ticked = self.tool_rows_open(way), self.tool_rows_missing(way)
        allowed = not self.prefs['gui_offline'] and (not self.prefs['gui_ask_download'] or ticked)
        return ['--fetch-tools'] if allowed and len(missing) == len(ticked) else []

    def loader_rows(self) -> list[dict]:
        """ModLoader when the run downloads it: [] when it is there, in the cache or not allowed"""
        if not self.loader_flags() or L.cached() or self.loader_code() == 'found':
            return []
        return [tru_tools.loader_row()]

    def fetch_question(self, rows: list[dict]) -> str:
        """the part of a question that names the downloads, one line each: name, version, size, source; '' without one or
        when the settings say not to ask"""
        if not rows or not self.prefs['gui_ask_download']:
            return ''
        lines = [self.tr.get('Gui.Fetch.Row', r['name'], r['version'], self.number(r['size'] / 1e6), r['source']) for r in rows]
        return '\n\n' + '\n'.join([self.tr.get('Gui.Fetch.Ask')] + lines)

    def fetch_text(self) -> str:
        """'ffmpeg is missing, will be downloaded (114.8 MB)' for the status, '' when nothing is"""
        way = (self.way.get() or self.default_way()) if self.prefs['gui_target'] == 'ssh' else ''
        rows = [] if way == 'device' else self.tool_rows_missing(way)
        if not rows:
            return ''
        return self.tr.get('Gui.Fetch.Many' if len(rows) > 1 else 'Gui.Fetch.One', ', '.join(r['name'] for r in rows),
                           self.number(sum(r['size'] for r in rows) / 1e6))

    def loader_code(self) -> str | None:
        """tru_find.modloader_state of the game folder the install goes into; None = not known yet"""
        if self.prefs['gui_target'] == 'ssh':
            return (self.device_place() or {}).get('modloader')
        game = (self.report or {}).get('game')
        return S.tru_find.modloader_state(game)[1] if game else None

    def speech_flags(self) -> list[str]:
        """--languages with the ticked ones, --no-languages without any (nothing when all five are ticked)"""
        chosen = [code for code in SPEECH if self.speech[code].get()]
        if not chosen:
            return ['--no-languages']
        return [] if len(chosen) == len(SPEECH) else ['--languages', ','.join(chosen)]

    def child_env(self) -> dict | None:
        """the environment of install_dlc.py: TRU_NO_NATIVE=1 when numpy is chosen (only for it)"""
        return dict(os.environ, TRU_NO_NATIVE='1') if self.prefs['gui_conversion'] == 'numpy' else None

    def on_install(self) -> None:
        """close the game on request, confirm, then --check-inputs, the install and --verify with progress (a device over
        ssh: on_install_remote)"""
        if self.prefs['gui_target'] == 'ssh':
            self.on_install_remote()
            return
        if not self.need('game', 'dlc', 'kit') or not self.game_closed():
            return
        downloads = self.fetch_question(self.tool_rows_missing('') + self.loader_rows())
        if not messagebox.askyesno(self.tr.get('Gui.Title'), self.tr.get('Gui.ConfirmInstall', self.game.get()) + downloads,
                                   parent=self.root):
            return
        base, env, game = self.install_args(), self.child_env(), self.game.get()
        start = 'tools' if self.tools.coming()[2] else 'prepare'     # the install begins with ModLoader when it is missing

        def work() -> Callable[[], str]:
            """--check-inputs (seconds; the build itself goes live only when every file of it is right), then the install, then
            --verify; each only after the one before passed. The check ends the run when it found this build in the game
            folder, every file intact, and an install would do nothing"""
            code = 0
            for step, args in (('check', base + ['--check-inputs']), (start, base),
                               ('verify', ['--game', game, '--verify'])):
                self.event('step', step)
                code = self.run_command(self.installer(*args), env)
                if code != 0 or self.nothing:
                    break
            self.event('done', code)
            return self.exit_result(code)
        self.start_install(work, 'install', self.steps_here())

    def left_out_steps(self) -> tuple[str, ...]:
        """the steps of a build that do not apply: the end credits without their tick, the tools when none has to come"""
        return (() if self.makes_credits() else ('credits',)) + (() if self.tools.coming()[0] else ('tools',))

    def unpack_steps(self) -> tuple[str, ...]:
        """the step 'unpack' to leave out when the check found nothing to take out of Xbox packages here"""
        return () if ((self.report or {}).get('dlc') or {}).get('unpack') else ('unpack',)

    def steps_here(self) -> 'R.RunSteps':
        """the steps of an install on this PC"""
        return R.run_steps('this', (self.estimate or {}).get('seconds') or 0, leave_out=self.left_out_steps() + self.unpack_steps(),
                           load_mb=self.tools.coming()[1])

    def start_install(self, work: Callable[[], Callable[[], str]], what: str, steps: 'R.RunSteps') -> None:
        """run an install with its step list (the list and the status are there before its first line)"""
        before = self.steps, self.installed, self.stopped, self.device_result
        self.steps, self.installed, self.stopped, self.device_result = steps, None, None, None
        self.nothing = False
        if self.run_async(work, what, 'install'):
            self.refresh()
        else:
            self.steps, self.installed, self.stopped, self.device_result = before

    # ---------------------------------------------------------- a device over ssh
    def device_target(self) -> 'T.Target | None':
        """the device of the settings when ssh to it is allowed; else a message (and the manual way in the log)"""
        tr = self.tr
        target = ssh_target(self.prefs)
        if target is None:
            messagebox.showwarning(tr.get('Gui.Title'), tr.get('Gui.Dev.NoHost', tr.get('Gui.Settings'),
                                                               tr.get('Gui.Tab.devices')), parent=self.root)
            return None
        if not self.prefs['gui_ssh_allow']:
            text = tr.get('Gui.Dev.NotAllowed', tr.get('Gui.Settings'), tr.get('Gui.Tab.devices'))
            messagebox.showwarning(tr.get('Gui.Title'), text, parent=self.root)
            for line in T.manual_lines(self.prefs['gui_device_game'] or None):
                self.write(line)
            return None
        target.password = self.passwords.get((target.host, target.port))
        return target

    def device_work(self, target: 'T.Target') -> Path:
        """a new folder for one run with this device (state, build, export, result) in the installer's work folder"""
        name = re.sub(r'[^A-Za-z0-9._-]', '_', target.host.split('@')[-1])
        return work_dir() / 'device_runs' / ('%s_%s' % (name, time.strftime('%Y%m%d_%H%M%S')))

    def on_quickcheck(self) -> None:
        """QuickCheck of the device in a thread, then tru_platform.place: the ways with their minutes"""
        target = self.device_target()
        if target is None:
            return
        hw, inputs = self.hw, way_inputs(self.dlc.get(), self.prefs['gui_device_dlc'])
        end_credits = self.makes_credits()
        work, device_game = self.device_work(target), self.prefs['gui_device_game'] or None
        device_dlc = self.prefs['gui_device_dlc'] or None
        kit = Path(self.kit())

        def run() -> Callable[[], str]:
            """the QuickCheck off the window thread; with an install record there also whether it is this build and whole"""
            self.write(self.tr.get('Gui.Dev.QuickStart', target.host))
            result = T.quickcheck(target, QUICKCHECK_DIR, log=self.write, game=device_game)
            if any(place.get('record') for place in (result.get('places') or {}).get('places') or []) and result.get('game_dir'):
                result['installed'] = T.installed_there(target, result['game_dir'], kit, log=self.write, device_dlc=device_dlc)
            place, measured = compute_place(result, hw, inputs, end_credits)
            work.mkdir(parents=True, exist_ok=True)
            (work / 'quickcheck.json').write_text(json.dumps(dict(quickcheck=result, place=place), indent=1),
                                                  encoding='utf-8')
            self.call_soon(lambda: self.after_quickcheck(result, place, measured, work))
            return self.quick_text
        self.run_async(run, 'quickcheck', 'quickcheck')

    def after_quickcheck(self, result: dict, place: dict | None, measured: dict, work: Path) -> None:
        """show the measured ways; with "as proposed" the proposal is chosen, unless the player chose a way himself"""
        self.quick, self.place, self.measured = result, place, measured
        self.place_for = None
        for line in T.render_quickcheck(result) + (P.render_place(place) if place else []):
            self.write(line)
        self.write(self.tr.get('Gui.Dev.Saved', work / 'quickcheck.json'))
        by_itself = self.prefs['gui_build_place'] == 'proposal' and not self.prefs['gui_way']
        if place and by_itself and place.get('proposal') in ('device', 'pc_copy'):
            self.way.set(place['proposal'])
        self.refresh()
        ssh = result.get('ssh') or {}
        if ssh.get('rc') and tru_login.reason(ssh.get('error') or '') == 'denied':
            self.root.after_idle(self.open_device)     # no key and no password (any more): the login window

    def remote_args(self) -> list[str]:
        """install_dlc.py options for a build on the device: the choices of the window, no folders and no tool paths
        of this PC (the device finds its own)"""
        defaults = {r['id'] for r in S.extras_report(None, True)['available'] if r['default'] == 'on'}
        base = self.extra_flags(defaults) + (['--no-exe'] if self.no_exe.get() else []) + self.credit_flags() + self.speech_flags()
        base += self.loader_flags() + self.tool_flags('device') + self.library_flags()
        base += [flag for key, flag in EXPERT_FLAGS if self.prefs[key] and key != 'gui_timing']
        if self.allow_cheats() and '--allow-cheats' not in base:
            base.append('--allow-cheats')
        return base

    def copy_args(self) -> list[str]:
        """install_dlc.py options for a build here that goes onto the device: the window's options without its three folders. The build
        folder is new, so it is told when the device has both end credits already: they would be made again for nothing. That Steam
        put its files back in the game folder of this PC says nothing about the device"""
        more = self.install_args()[6:] + (['--allow-cheats'] if self.allow_cheats() else [])
        if self.restored() and not self.prefs['gui_reinstall']:
            more.remove('--reinstall')
        return more + (['--no-credits'] if self.credits_state() == 'present' and '--no-credits' not in more else [])

    def on_install_remote(self) -> None:
        """install on the device from here: the way chosen (this PC builds and copies, or the device builds), every
        step with its output in the log and the progress, the device's own check at the end shown in the window"""
        tr = self.tr
        target = self.device_target()
        if target is None:
            return
        way = self.way.get() or self.default_way()
        device_dlc = self.prefs['gui_device_dlc']
        if way == 'pc_copy' and not self.need('game', 'dlc', 'kit'):
            return
        if way == 'device' and not (self.need('kit') and (device_dlc or self.need('dlc'))):
            return
        downloads = self.fetch_question(self.tool_rows_missing(way) + self.loader_rows())
        if not messagebox.askyesno(tr.get('Gui.Title'), tr.get('Gui.Dev.Confirm', target.host, tr.get('Gui.Where.' + way)) +
                                   downloads, parent=self.root):
            return
        work, env = self.device_work(target), self.child_env()
        game, dlc, kit = self.game.get(), self.dlc.get(), self.kit()
        if way == 'pc_copy':                           # the window's options without its three folders
            more = self.copy_args()
        else:
            more = self.remote_args()
        device_game = self.prefs['gui_device_game'] or None
        # files of this PC the device gets when it has none itself: the title update, an unlocked tru.exe named in the settings
        own = {name: Path(path) if path else None for name, path in (('pc_tu', self.tu.get().strip()), ('pc_exe', self.prefs['gui_exe_source']))}

        steps = self.device_steps(way, bool(device_dlc))
        self.run_host = target.host
        log = self.write                               # the steps read every line of the log (take)

        def run() -> Callable[[], str]:
            """the whole run on the device, off the window thread"""
            self.write(tr.get('Gui.Dev.RunStart', target.host, tr.get('Gui.Where.' + way), work))
            if way == 'pc_copy':
                result = T.pc_copy_run(target, Path(game), Path(dlc), Path(kit), more, work, device_game, log=log,
                                       build=lambda command: self.run_command(command, env))
            else:
                work.mkdir(parents=True, exist_ok=True)
                result = T.device_run(target, Path(dlc) if dlc else None, device_dlc or None, device_game, Path(kit),
                                      more, log=log, pc_game=Path(game) if game else None, **own)
            (work / 'result.json').write_text(json.dumps(result, indent=1), encoding='utf-8')
            self.call_soon(lambda: self.after_remote(result))
            self.event('done', 0 if result['ok'] else 1)
            if result['ok']:
                return lambda: self.tr.get('Gui.Act.Ok')
            return lambda: self.tr.get('Gui.Act.DevBad', self.tr.get('Gui.TargetSection'))
        self.start_install(run, 'device', steps)

    def device_steps(self, way: str, xbox_there: bool) -> 'R.RunSteps':
        """the steps of an install on the device with the seconds of the way chosen (tru_platform.place)"""
        option = next((o for o in (self.place or {}).get('options') or [] if o['code'] == way), None) or {}
        parts = option.get('parts') or []
        build = sum(p['seconds'] for p in parts if p['what'].startswith('build '))
        copy = sum(p['seconds'] for p in parts if p['what'].startswith('copy '))
        # the device unpacks only its own packages, and nobody here knows whether it has some; the ones of this PC are unpacked here
        unpack = self.unpack_steps() if way == 'pc_copy' else () if xbox_there else ('unpack',)
        return R.run_steps(way, build, copy, self.left_out_steps() + unpack + (('xbox',) if xbox_there else ()), load_mb=self.tools.coming()[1])

    def after_remote(self, result: dict) -> None:
        """the result of the run on the device into the window and the log"""
        self.device_result = result
        self.write(self.device_result_text())
        self.refresh()

    def use_no_exe(self) -> None:
        """the way out without an exe way: only the DLC files (--no-exe), checked again"""
        self.no_exe.set(True)
        self.on_check('fix_no_exe')

    def on_verify(self) -> None:
        """install_dlc.py --verify"""
        if self.need('game'):
            command = self.installer('--game', self.game.get(), '--verify')
            self.run_async(lambda: self.run_logged(command), 'verify', 'btn_verify')

    def on_restore(self) -> None:
        """confirm, close the game on request, install_dlc.py --restore"""
        if not self.need('game') or not self.game_closed():
            return
        if messagebox.askyesno(self.tr.get('Gui.Title'), self.tr.get('Gui.ConfirmRestore', self.game.get()),
                               parent=self.root):
            command = self.installer('--game', self.game.get(), '--restore')
            self.run_async(lambda: self.run_logged(command), 'restore', 'btn_restore')

    def on_extras(self) -> None:
        """add / remove the ticked extras on an installed build"""
        if not self.need('game'):
            return
        record = S.read_record(Path(self.game.get()), hashed=False)
        if record is None:
            self.tell('extras', self.tr.get('Gui.ExtrasNoInstall'))
            return
        flags = self.extra_flags(set(record.get('extras') or []))
        if not flags:
            self.tell('extras', self.tr.get('Gui.ExtrasNothing'))
            return
        asked = self.fetch_question(self.loader_rows()).strip()
        if asked and not messagebox.askyesno(self.tr.get('Gui.Title'), asked, parent=self.root):
            return
        if self.game_closed():
            command = self.installer('--game', self.game.get(), '--extras-only', *flags, *self.loader_flags())
            self.run_async(lambda: self.run_logged(command), 'extras', 'btn_extras')

    def tell(self, what: str, text: str) -> None:
        """a click that starts no run: its answer in the log and highlighted in the line above the buttons"""
        self.write(text)
        self.activity = dict(what=what, seconds=0, result=lambda: text, until=time.monotonic() + FLASH_S)
        self.refresh_activity()

    def on_diagnose(self) -> None:
        """the troubleshooting report (Windows tool, changes nothing)"""
        if os.name != 'nt':
            self.write(self.tr.get('Gui.DiagnoseWindowsOnly'))
            return
        self.write(self.tr.get('DiagnoseTip'))
        command = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(DIAGNOSIS)]
        command += ['-GameDir', self.game.get()] if self.game.get() else []
        self.run_async(lambda: self.run_logged(command), 'diagnose', 'btn_diagnose')

    def log_target(self) -> Path:
        """the log file of this run, else the logs folder"""
        active = os.environ.get(run_log.ENV_ACTIVE, '')
        return Path(active) if active and Path(active).is_file() else run_log.log_dir()

    def on_open_log(self) -> None:
        """open the log file of this run (or the logs folder) with the system's program"""
        target = self.log_target()
        if not target.exists():
            self.write(self.tr.get('Gui.NoLog', target))
            return
        open_path(target)

    def choose_game(self) -> None:
        """"change": a menu of the games found and "Choose a folder..."; the check runs again"""
        menu = tk.Menu(self.root, tearoff=0)
        for path in self.games:
            menu.add_command(label=path, command=lambda p=path: self.set_folder(self.game, p))
        if self.games:
            menu.add_separator()
        menu.add_command(label=self.tr.get('Gui.ChooseFolder'),
                         command=lambda: self.browse(self.game, recheck=True, what='game'))
        menu.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())

    def choose_dlc(self) -> None:
        """"change" of the DLC folder: a folder dialog, then the check again"""
        self.browse(self.dlc, recheck=True, what='dlc')

    def set_folder(self, var: 'tk.StringVar', path: str) -> None:
        """a game folder from the menu, then the check again"""
        var.set(path)
        self.folder_chosen('game', path)
        self.on_check()

    def folder_chosen(self, what: str, path: str) -> None:
        """the player chose the game / DLC folder: remembered for the next start, the last install does not count"""
        self.gone.pop('gui_' + what, None)
        self.remember(**{'gui_' + what: path})
        self.forget_run()

    def browse(self, var: 'tk.StringVar', kind: str = 'folder', recheck: bool = False, what: str = '') -> None:
        """choose a folder (or a file); what = the field it is for. One log line per dialog: which field, the folder
        it opened in and what came of it (chosen path or cancelled)"""
        start = var.get() or str(Path.home())
        if kind == 'file':
            start = str(Path(start).parent)
            chosen = filedialog.askopenfilename(parent=self.root, initialdir=start)
        else:
            chosen = filedialog.askdirectory(parent=self.root, initialdir=start)
        self.write(self.browse_line(kind, what, start, chosen))
        if not chosen:
            return
        var.set(chosen)
        if recheck and what in ('game', 'dlc'):
            self.folder_chosen(what, chosen)
        if what == 'tu':
            self.remember_tu()
            self.refresh()
        if recheck:
            self.on_check()

    def browse_line(self, kind: str, what: str, start: str, chosen: str) -> str:
        """the log line of one folder / file dialog"""
        tr = self.tr
        field = tr.get('Gui.Browse.What.' + what) if tr.has('Gui.Browse.What.' + what) else what
        end = tr.get('Gui.Browse.Chosen', chosen) if chosen else tr.get('Gui.Browse.Cancelled')
        return tr.get('Gui.Browse.' + ('File' if kind == 'file' else 'Folder'), field or '-', start, end)

    def on_close(self) -> None:
        """close the window (asks while a run is active; the run itself is not ended)"""
        if self.busy and not messagebox.askyesno(self.tr.get('Gui.Title'), self.tr.get('CloseBusy'), parent=self.root):
            return
        self.root.destroy()


# ------------------------------------------------------------------ the check in a process of its own
def wmv_there(report: dict) -> Callable[[str], bool]:
    """is this file among the Xbox files the setup check found"""
    files = (report.get('dlc') or {}).get('files') or {}
    return lambda name: (files.get(name) or {}).get('state') in OK_STATES


def credits_whole(game: str | None, report: dict) -> bool:
    """both end credits are in the game folder, and none is a copy of the main game's whose .wmv is there now (credits_convert.plan)"""
    if not game or not os.path.isdir(game) or P.check_credits(Path(game)).state != 'ok':
        return False
    return not T.late_credits(dict(stand_in=T.tru_recv.stand_in_credits(game)), wmv_there(report))


def full_check(options: dict, hw: dict | None) -> tuple:
    """the setup check, the hardware and the credits in the game folder: the arguments of SetupWindow.after_check"""
    report, tu_find = SetupWindow.check_with_tu(options)
    return report, hw or P.hardware(), credits_whole(report.get('game'), report), tu_find


def check_in_process(options: dict, hw: dict | None) -> tuple:
    """full_check in another Python process (options and result as JSON); ValueError without a result"""
    command = [sys.executable, '-I', '-X', 'utf8', str(Path(__file__).resolve()), CHECK_WORKER]
    done = subprocess.run(command, input=json.dumps([options, hw]), capture_output=True, text=True, encoding='utf-8',
                          errors='replace', creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    line = next((row for row in done.stdout.splitlines() if row.startswith(CHECK_MARK)), None)
    if line is None:
        raise ValueError('exit %d: %s' % (done.returncode, (done.stderr.strip().splitlines() or ['-'])[-1][:300]))
    return tuple(json.loads(line[len(CHECK_MARK):]))


def check_worker() -> int:
    """the other end of check_in_process: options from stdin, the result as one line on stdout"""
    options, hw = json.loads(sys.stdin.read())
    with contextlib.redirect_stdout(sys.stderr):       # what the check prints is not the result
        result = full_check(options, hw)
    print(CHECK_MARK + json.dumps(result))
    return 0


# ------------------------------------------------------------------ the message at the end
class MessageWindow:
    """the window that says how an install, a verify, a restore or the extras ended: built once with the main window and
    hidden; show() fills it from window.message and shows it, a language or design switch changes it in place"""

    def __init__(self, window: SetupWindow) -> None:
        """headline, lines, "Open log" and OK (hidden)"""
        self.window = window
        self.shown = False
        self.top = top = tk.Toplevel(window.root)
        top.withdraw()
        top.resizable(False, False)
        window.bind(top, lambda: top.title(window.tr.get('Gui.Title')))
        window.paint(top, lambda: top.configure(background=PALETTES[window.theme]['bg']))
        outer = ttk.Frame(top, padding=16)
        outer.pack(fill='both', expand=True)
        self.head = ttk.Label(outer, text='', style='HeadOk.TLabel')
        self.head.pack(anchor='w')
        self.lines = ttk.Label(outer, text='', wraplength=WRAP - 120, justify='left')
        self.lines.pack(anchor='w', fill='x', pady=(10, 14))
        row = ttk.Frame(outer)
        row.pack(fill='x')
        self.ok = ttk.Button(row, command=self.hide, style='Accent.TButton')
        window.tx(self.ok, 'Gui.Ok').pack(side='right')
        window.tx(ttk.Button(row, command=window.on_open_log), 'Gui.OpenLog').pack(side='left')
        top.protocol('WM_DELETE_WINDOW', self.hide)
        top.bind('<Escape>', lambda _event: self.hide())
        top.bind('<Return>', lambda _event: self.hide())

    def refresh(self) -> None:
        """the texts of the last message in the language of the window"""
        message = self.window.message
        if message is None:
            return
        head, lines = self.window.message_texts(message)
        self.head.configure(text='%s %s' % (STEP_SIGNS[R.DONE if message['ok'] else R.FAILED], head),
                            style='HeadOk.TLabel' if message['ok'] else 'HeadBad.TLabel')
        self.lines.configure(text=lines)

    def show(self) -> None:
        """fill it and show it over the main window (a hidden main window - the self test - keeps it hidden)"""
        self.refresh()
        self.shown = True
        root = self.window.root
        if not root.winfo_viewable():
            return
        self.top.transient(root)
        self.top.update_idletasks()
        left = root.winfo_rootx() + max(0, (root.winfo_width() - self.top.winfo_reqwidth()) // 2)
        self.top.geometry('+%d+%d' % (left, root.winfo_rooty() + 120))
        self.top.deiconify()
        self.top.lift()
        self.top.grab_set()
        self.ok.focus_set()

    def hide(self) -> None:
        """OK / close: hidden, not destroyed"""
        self.shown = False
        self.top.grab_release()
        self.top.withdraw()


# ------------------------------------------------------------------ the settings dialog
class SettingsDialog:
    """the settings in tabs; OK writes them (SetupWindow.apply_settings), Cancel forgets them"""

    def __init__(self, window: SetupWindow, show: bool = True) -> None:
        """a Toplevel over the window with the tabs General, Build, Tools, Locations, Expert; its texts and colours
        are bound like the main window's (a language or design switch sets them again in place)"""
        self.window = window
        self.top = tk.Toplevel(window.root)
        top = self.top
        if not show:
            top.withdraw()
        window.bind(top, lambda: top.title(self.tr.get('Gui.SettingsTitle')))
        top.transient(window.root)
        window.paint(top, lambda: top.configure(background=PALETTES[window.theme]['bg']))
        prefs = window.prefs
        self.vars: dict[str, 'tk.Variable'] = {}
        for key, default in GUI_DEFAULTS.items():
            if isinstance(default, bool):
                self.vars[key] = tk.BooleanVar(value=prefs[key])
            else:
                self.vars[key] = tk.StringVar(value=str(prefs[key]))
        self.choice_texts: dict[str, dict[str, str]] = {}
        outer = ttk.Frame(self.top, padding=10)
        outer.pack(fill='both', expand=True)
        self.notebook = ttk.Notebook(outer)
        self.notebook.pack(fill='both', expand=True)
        for name in TABS:
            frame = ttk.Frame(self.notebook, padding=10)
            self.notebook.add(frame, text='')
            window.bind(frame, lambda f=frame, n=name: self.notebook.tab(f, text=self.tr.get('Gui.Tab.' + n)))
            getattr(self, 'tab_' + name)(frame)
        row = ttk.Frame(outer)
        row.pack(fill='x', pady=(10, 0))
        window.tx(ttk.Button(row, command=top.destroy), 'Gui.Cancel').pack(side='right')
        window.tx(ttk.Button(row, command=self.ok, style='Accent.TButton'), 'Gui.Ok').pack(side='right', padx=6)
        top.protocol('WM_DELETE_WINDOW', top.destroy)
        if show:
            top.grab_set()

    @property
    def tr(self) -> 'S.Texts':
        """the texts of the window's current language"""
        return self.window.tr

    def grid_row(self, frame: 'ttk.Frame', row: int, key: str, widget: 'tk.Widget') -> None:
        """label left (a text key; '--...' = a switch name, the same in every language), widget right"""
        label = ttk.Label(frame, text=key)
        if not key.startswith('--'):
            self.window.tx(label, key)
        label.grid(row=row, column=0, sticky='w', padx=(0, 12), pady=3)
        widget.grid(row=row, column=1, sticky='we', pady=3)
        frame.columnconfigure(1, weight=1)

    def choice(self, frame: 'ttk.Frame', row: int, key: str, label: str, texts: Callable[[], dict[str, str]]) -> None:
        """a read-only combo box of one gui_ choice (value -> text; texts() again on a language switch)"""
        shown = tk.StringVar(value='')
        self.vars[key + '_shown'] = shown

        def chosen(*_args: object) -> None:
            """the value of the text shown (a text of another language changes nothing)"""
            value = next((v for v, t in self.choice_texts[key].items() if t == shown.get()), None)
            if value is not None:
                self.vars[key].set(value)
        shown.trace_add('write', chosen)
        box = ttk.Combobox(frame, textvariable=shown, state='readonly', width=40)

        def relabel() -> None:
            """the texts of the choices in the current language, the chosen value kept"""
            self.choice_texts[key] = texts()
            box.configure(values=list(self.choice_texts[key].values()))
            shown.set(self.choice_texts[key][str(self.vars[key].get())])
        self.window.bind(box, relabel)
        self.grid_row(frame, row, label, box)

    def note(self, frame: 'ttk.Frame', row: int, key: str, *args: object,
             text: Callable[[], str] | None = None) -> None:
        """a muted note over both columns (a text key, or text() for a composed text)"""
        label = ttk.Label(frame, style='Muted.TLabel', wraplength=560, justify='left')
        if text is None:
            self.window.tx(label, key, *args)
        else:
            self.window.bind(label, lambda: label.configure(text=text()))
        label.grid(row=row, column=0, columnspan=3, sticky='w', pady=(8, 0))

    def tick(self, frame: 'ttk.Frame', key: str, text: Callable[[], str] | None = None) -> 'ttk.Checkbutton':
        """a tick box of one gui_ flag; its text from key (Gui.<key>) or text()"""
        box = ttk.Checkbutton(frame, variable=self.vars[key])
        self.window.bind(box, lambda: box.configure(text=text() if text else self.tr.get(key)))
        return box

    def tab_general(self, frame: 'ttk.Frame') -> None:
        """language and appearance"""
        tr = lambda: self.tr                           # noqa: E731 (the language of the moment)

        def languages() -> dict[str, str]:
            """system + the language names (each in its own language)"""
            names = {'system': tr().get('Gui.Set.LangSystem')}
            names.update({code: S.Texts(code).meta('name', code) for code in S.LANGUAGES})
            return names
        self.choice(frame, 0, 'gui_language', 'Gui.Language', languages)
        self.choice(frame, 1, 'gui_theme', 'Gui.Set.Theme',
                    lambda: {name: tr().get('Gui.Set.Theme.' + name) for name in GUI_CHOICES['gui_theme']})
        self.tick(frame, 'gui_updates', lambda: tr().get('Gui.Set.Updates')).grid(row=3, column=0, columnspan=3, sticky='w', pady=(8, 0))
        theme, source = self.window.theme_info
        self.note(frame, 2, '', text=lambda: tr().get('Gui.Set.ThemeNote', tr().get('Gui.Set.Theme.' + theme), source))

    def tab_devices(self, frame: 'ttk.Frame') -> None:
        """where to install: this device, or a device over ssh (host, user, key file as a path, port; only with the
        tick "allow ssh"), its game folder and Xbox files there, where to build; Check connection. The password has its own window"""
        tr = lambda: self.tr                           # noqa: E731 (the language of the moment)
        self.choice(frame, 0, 'gui_target', 'Gui.Dev.TargetLabel',
                    lambda: {'this': tr().get('Gui.Dev.This'), 'ssh': tr().get('Gui.Dev.Ssh')})
        if self.vars['gui_ssh_port'].get() == '0':
            self.vars['gui_ssh_port'].set('')
        rows = (('gui_ssh_host', 'Gui.Dev.Host', None), ('gui_ssh_user', 'Gui.Dev.User', None),
                ('gui_ssh_key', 'Gui.Dev.Key', 'file'), ('gui_ssh_port', 'Gui.Dev.Port', None))
        for row, (key, text, kind) in enumerate(rows, start=1):
            self.grid_row(frame, row, text, self.entry_line(frame, key, kind, 10 if key == 'gui_ssh_port' else 46))
        self.tick(frame, 'gui_ssh_allow', lambda: tr().get('Gui.Dev.Allow')).grid(
            row=5, column=0, columnspan=3, sticky='w', pady=(6, 2))
        self.grid_row(frame, 6, 'Gui.Dev.Game', self.entry_line(frame, 'gui_device_game', None, 46))
        self.grid_row(frame, 7, 'Gui.Dev.Xbox', self.entry_line(frame, 'gui_device_dlc', None, 46))
        self.choice(frame, 8, 'gui_build_place', 'Gui.Dev.Place',
                    lambda: {'proposal': tr().get('Gui.Dev.Place.proposal'), 'device': tr().get('Gui.Where.device'),
                             'pc_copy': tr().get('Gui.Where.pc_copy')})
        self.note(frame, 9, '', text=lambda: '%s: %s' % (tr().get('Gui.Where.mix'), tr().get(
            'Gui.Dev.Unavailable', tr().get('Gui.WhereWhy.not_built'))))
        line = ttk.Frame(frame)
        line.grid(row=10, column=0, columnspan=3, sticky='w', pady=(8, 0))
        self.connection = tk.StringVar(value='')
        button = ttk.Button(line, command=self.check_connection)
        self.window.tx(button, 'Gui.Dev.CheckConnection').pack(side='left')
        self.connection_button = button
        self.connection_end: str | None = None         # the answer of the last check (set by its thread)
        self.connection_label = ttk.Label(line, textvariable=self.connection, wraplength=420, justify='left')
        self.connection_label.pack(side='left', padx=(8, 0))
        self.note(frame, 11, 'Gui.Dev.Note')

    def entry_line(self, frame: 'ttk.Frame', key: str, kind: str | None, width: int) -> 'ttk.Frame':
        """an entry of one gui_ text, with Browse when it is a file"""
        line = ttk.Frame(frame)
        wide = width > 10                              # the port stays narrow
        ttk.Entry(line, textvariable=self.vars[key], width=width).pack(side='left', fill='x' if wide else 'none',
                                                                         expand=wide and kind is None)
        if kind:
            button = ttk.Button(line, command=lambda: self.window.browse(self.vars[key], kind, what=key))
            self.window.tx(button, 'Browse').pack(side='left', padx=(4, 0))
        return line

    def check_connection(self) -> None:
        """one ssh round trip to the device as the fields say now (not saved yet), the answer next to the button"""
        tr = self.tr
        values = {key: self.vars[key].get() for key in ('gui_ssh_host', 'gui_ssh_user', 'gui_ssh_key', 'gui_ssh_allow')}
        if not values['gui_ssh_allow']:
            self.connection.set(tr.get('Gui.Dev.NeedAllow'))
            return
        port = str(self.vars['gui_ssh_port'].get()).strip()
        if port and not port.isdigit():
            self.connection.set(tr.get('Gui.Bad.port'))
            return
        target = ssh_target(dict(values, gui_ssh_port=int(port or 0)))
        if target is None:
            self.connection.set(tr.get('Gui.Dev.NeedHost'))
            return
        target.password = self.window.passwords.get((target.host, target.port))
        root, button, start = self.window.root, self.connection_button, time.monotonic()
        button.state(['disabled'])                     # pressed: grey and "... running" at once, seconds next to it
        button.configure(text=tr.get('Gui.Act.Button', tr.get('Gui.Dev.CheckConnection')))
        self.connection_end = None

        def tick() -> None:
            """the seconds while it runs; the answer highlighted when it is there"""
            if not self.top.winfo_exists():
                return
            if self.connection_end is None:
                self.connection.set(tr.get('Gui.Act.Running', tr.get('Gui.Act.What.connection'),
                                           R.clock(int(time.monotonic() - start))))
                root.after(200, tick)
                return
            button.state(['!disabled'])
            button.configure(text=tr.get('Gui.Dev.CheckConnection'))
            self.connection.set(self.connection_end)
            self.connection_label.configure(style='Flash.TLabel')
            root.after(int(FLASH_S * 1000), lambda: self.connection_label.configure(style='TLabel')
                       if self.top.winfo_exists() else None)

        def run() -> None:
            """the round trip off the window thread"""
            done = T.run_remote(target, 'true', 30)
            text = tr.get('Gui.Dev.ConnOk', round(done['seconds'] * 1000)) if done['rc'] == 0 else tr.get(
                'Gui.Dev.ConnFail', done['rc'], done['err'].strip()[-200:])
            self.window.write('%s: %s' % (target.host, text))
            self.connection_end = text
        tick()
        threading.Thread(target=run, daemon=True).start()

    def tab_build(self, frame: 'ttk.Frame') -> None:
        """the conversion (native library or numpy) and processes"""
        tr = lambda: self.tr                           # noqa: E731 (the language of the moment)

        def ways() -> dict[str, str]:
            """automatic / numpy"""
            return {'auto': tr().get('Gui.Set.EncAuto'), 'numpy': tr().get('Gui.Set.EncNumpy')}
        self.choice(frame, 0, 'gui_conversion', 'Gui.Set.Conversion', ways)
        jobs = tk.StringVar(value='' if self.window.prefs['gui_jobs'] == 0 else str(self.window.prefs['gui_jobs']))
        self.vars['gui_jobs_shown'] = jobs
        box = ttk.Combobox(frame, textvariable=jobs, width=40)
        self.auto_jobs = ''                            # the text of "automatic" shown now (values() reads it)

        def relabel() -> None:
            """'automatic' in the current language (a number stays as it is)"""
            before, self.auto_jobs = self.auto_jobs, tr().get('Gui.Set.JobsAuto')
            box.configure(values=[self.auto_jobs, '2', '4', '6', '8', '12', '16', '18'])
            if jobs.get().strip() in ('', before):
                jobs.set(self.auto_jobs)
        self.window.bind(box, relabel)
        self.grid_row(frame, 1, 'Gui.Set.Jobs', box)
        self.note(frame, 2, 'Gui.Set.BuildNote')

    def tab_tools(self, frame: 'ttk.Frame') -> None:
        """tool paths (empty = the installer searches) and "ask before every download\""""
        env = (self.window.report or {}).get('environment') or {}
        found = {'gui_ffmpeg': (env.get('ffmpeg') or {}).get('path')}
        for row, (key, _flag, kind) in enumerate(TOOL_PATHS):
            line = ttk.Frame(frame)
            ttk.Entry(line, textvariable=self.vars[key], width=46).pack(side='left', fill='x', expand=True)
            button = ttk.Button(line, command=lambda k=key, w=kind: self.window.browse(self.vars[k], w, what=k))
            self.window.tx(button, 'Browse').pack(side='left', padx=(4, 0))
            self.grid_row(frame, row * 2, 'Gui.Set.Tool.' + key, line)
            hint = ttk.Label(frame, style='Muted.TLabel')
            if found.get(key):
                self.window.tx(hint, 'Gui.Set.Found', found[key])
            else:
                self.window.tx(hint, 'Gui.Set.Search')
            hint.grid(row=row * 2 + 1, column=1, sticky='w')
        self.tick(frame, 'gui_ask_download', lambda: self.tr.get('Gui.Set.AskDownload')).grid(
            row=len(TOOL_PATHS) * 2, column=0, columnspan=3, sticky='w', pady=(8, 0))
        self.note(frame, len(TOOL_PATHS) * 2 + 1, 'Gui.Set.ToolsNote')

    def tab_places(self, frame: 'ttk.Frame') -> None:
        """where things are (read only, from the code: run_log, the launcher's work folder, the record name)"""
        for row, (key, _value) in enumerate(self.places()):
            entry = ttk.Entry(frame, width=70)

            def fill(e: 'ttk.Entry' = entry, k: str = key) -> None:
                """the place in the current language (a folder, or a text when there is none)"""
                e.state(['!readonly'])
                e.delete(0, 'end')
                e.insert(0, dict(self.places())[k])
                e.state(['readonly'])
            self.window.bind(entry, fill)
            self.grid_row(frame, row, 'Gui.Place.' + key, entry)

    def places(self) -> list[tuple[str, str]]:
        """(name, where) of the work folder, venv, logs, backups, install record, settings file"""
        tr = self.tr
        game = self.window.game.get()
        record = S.raw_record(Path(game)) if game and os.path.isdir(game) else None
        backups = ', '.join(b for b in ((record or {}).get('mods_backup'), (record or {}).get('exe_backup')) if b)
        venv = sys.prefix if sys.prefix != sys.base_prefix else tr.get('Gui.Place.NoVenv', sys.prefix)
        return [('work', str(work_dir())), ('venv', venv), ('logs', str(run_log.log_dir())),
                ('backups', tr.get('Gui.Place.BackupsIn', game, backups or '-') if game else tr.get('Gui.Place.NoGame')),
                ('record', str(Path(game) / S.RECORD) if game else tr.get('Gui.Place.NoGame')),
                ('settings', str(self.window.settings_path))]

    def tab_expert(self, frame: 'ttk.Frame') -> None:
        """the expert flags, kit folder"""
        note = ttk.Label(frame, style='Muted.TLabel')
        self.window.tx(note, 'Gui.Set.ExpertNote').grid(row=0, column=0, columnspan=3, sticky='w', pady=(0, 6))
        for row, (key, flag) in enumerate(EXPERT_FLAGS, start=1):
            self.tick(frame, key, lambda k=key, f=flag: '%s  %s' % (f, self.tr.get('Gui.X.' + k))).grid(
                row=row, column=0, columnspan=3, sticky='w')
        line = ttk.Frame(frame)
        ttk.Entry(line, textvariable=self.vars['gui_kit'], width=46).pack(side='left', fill='x', expand=True)
        button = ttk.Button(line, command=lambda: self.window.browse(self.vars['gui_kit'], what='gui_kit'))
        self.window.tx(button, 'Browse').pack(side='left', padx=(4, 0))
        start = len(EXPERT_FLAGS) + 1
        self.grid_row(frame, start, 'Gui.KitLabel', line)
        self.note(frame, start + 1, 'Gui.X.KitNote', self.window.kit() or '-')

    def values(self) -> tuple[dict | None, str]:
        """the typed settings of the dialog, or None and the text of the first wrong field"""
        out: dict = {}
        for key, default in GUI_DEFAULTS.items():
            out[key] = self.vars[key].get()
        jobs = self.vars['gui_jobs_shown'].get().strip()
        try:
            out['gui_jobs'] = 0 if jobs in ('', self.auto_jobs, self.tr.get('Gui.Set.JobsAuto')) else int(jobs)
        except ValueError:
            return None, self.tr.get('Gui.Bad.jobs')
        if out['gui_jobs'] < 0:
            return None, self.tr.get('Gui.Bad.jobs')
        port = str(out['gui_ssh_port']).strip()
        if port and (not port.isdigit() or not 0 < int(port) < 65536):
            return None, self.tr.get('Gui.Bad.port')
        out['gui_ssh_port'] = int(port or 0)
        for key, default in GUI_DEFAULTS.items():
            if isinstance(default, str):
                out[key] = str(out[key]).strip()
        return out, ''

    def ok(self) -> bool:
        """check the fields, write them, close the dialog"""
        values, error = self.values()
        if values is None:
            messagebox.showwarning(self.tr.get('Gui.SettingsTitle'), error, parent=self.top)
            return False
        if not self.window.apply_settings(values):
            return False
        self.top.destroy()
        return True


# ------------------------------------------------------------------ start
def window_rect(root: 'tk.Tk') -> tuple[int, int, int, int]:
    """screen rectangle of the window with its frame (Windows: the visible frame from DWM, without the invisible
    resize border that GetWindowRect includes)"""
    root.update_idletasks()
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes
        hwnd = ctypes.windll.user32.GetAncestor(root.winfo_id(), 2)    # GA_ROOT
        rect = wintypes.RECT()
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(hwnd, 9, ctypes.byref(rect), ctypes.sizeof(rect)) != 0:
            ctypes.windll.user32.GetWindowRect(hwnd, ctypes.byref(rect))   # 9 = DWMWA_EXTENDED_FRAME_BOUNDS
        return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top
    return root.winfo_rootx(), root.winfo_rooty(), root.winfo_width(), root.winfo_height()


def parser() -> argparse.ArgumentParser:
    """the command line"""
    ap = argparse.ArgumentParser(prog='tru_setup_gui.py', description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--game')
    ap.add_argument('--dlc')
    ap.add_argument('--kit', help='a kit of an older release (default: the expert setting, else the build plan of the port)')
    ap.add_argument('--lang', choices=S.LANGUAGES)
    ap.add_argument('--theme', choices=('system', 'light', 'dark'), help='default: the setting, else like the system')
    ap.add_argument('--settings', help='settings file (default: TRUDLC_SETTINGS, else trudlc.settings.json)')
    ap.add_argument('--allow-cheats', action='store_true')
    ap.add_argument('--no-exe', action='store_true', help='tick "Only the DLC files" at start (tru.exe stays as it is)')
    ap.add_argument('--check', action='store_true', help='(the check runs at start anyway; kept for old command lines)')
    ap.add_argument('--no-check', action='store_true', help='no check at start')
    ap.add_argument('--no-discover', action='store_true', help='no search for games: only --game')
    ap.add_argument('--close-after', type=float, default=0, help='close the window itself after this many seconds')
    ap.add_argument('--geometry-out', help='write "x y w h" of the window to this file once it is drawn')
    ap.add_argument('--shot', help='write the window as a PNG to this file once the check is done (Windows)')
    ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--shots', help='with --selftest: one PNG per window state into this folder (needs --close-after)')
    return ap


# ------------------------------------------------------------------ self test
SAMPLE_GAME = str(Path('SteamLibrary') / 'steamapps' / 'common' / 'Tomb Raider Underworld')
SAMPLE_DLC = 'Xbox-DLC'
SAMPLE_HW = dict(name='selftest', system='Windows', physical_cores=8, logical_cpus=16, ram_total_mb=32768,
                 ram_avail_mb=24576, encoder='native', core_speed=1.0)


def sample_report(base: dict, kind: str = 'ready') -> dict:
    """a check report for the self test (no game data, no real folders): ready (exe way there), no_way (Steam
    original without Steamless), after_setup (modules missing)"""
    report = json.loads(json.dumps(base))
    exe = dict(name='tru.exe', md5='56d1ce2dffa62f16354063da2df44d5a', kind='steamless', stage=None, stage_no=None,
               label=None, status='ok')
    way = dict(kind='source', tru_exe='tru.exe', source='tru.exe.unpacked.exe', steps=[], problem=None, msg=None)
    report.update(game=SAMPLE_GAME, games=[dict(path=SAMPLE_GAME, store='steam', library='SteamLibrary', appid='8140',
                                                proton_prefix=None, sd_card=False)],
                  stages=dict(exe=exe, backups=[], record=None, kit=None, exe_way=way), running=[], problems=[],
                  notes=[], ready=True, launcher_sets_up=[], build_ready=True, no_exe=False)
    files = {name: dict(path=name, size=size, md5=md5, state='ok') for name, (size, md5) in S.DLC_REFERENCE.items()}
    report['dlc'] = dict(folder=SAMPLE_DLC, layout='folder', required_ok=True, files=files, packed=[])
    report['environment']['native'].update(runs='native', native=True)
    if kind == 'no_way':
        report['stages']['exe'].update(md5='b36da327a320eab8b5c8464b27685840', kind='steam_original')
        way.update(kind=None, source=None, problem='no way', msg=dict(code='steam', args=['56d1', '76b4', 'b36d']))
        report['problems'] = [S.asdict(S._finding('exe_no_way', 'no way', parts=[S.exe_message_part(way)]))]
        report['ready'] = report['build_ready'] = False
    if kind == 'after_setup':
        report['launcher_sets_up'] = ['bsdiff4', 'numpy']
        report['build_ready'] = False
    if kind == 'restored':                             # Steam put tru.exe and binkw32.dll back (moved library)
        report['stages']['exe'].update(md5='b36da327a320eab8b5c8464b27685840', kind='steam_original')
        report['stages']['record'] = dict(build='B1', time='t', files=576, hashed=True, extras=[], exe_md5='c2b13f5f',
                                          problems=['changed: tru.exe'], ok=575, missing=0, changed=1)
        report['problems'] = [S.asdict(S._finding('steam_restored', 'tru.exe, binkw32.dll')),
                              S.asdict(S._finding('record_bad', 0, 1))]
        report['ready'] = report['build_ready'] = False
    if kind == 'installed':                            # the port in the game folder, every recorded file as written
        report['stages']['record'] = dict(build='B1', time='t', files=576, hashed=True, extras=[], exe_md5='c2b13f5f',
                                          problems=[], ok=576, missing=0, changed=0)
    return report


class Checks:
    """counted checks of the self test"""

    def __init__(self) -> None:
        """no checks yet"""
        self.count = 0
        self.fails: list[str] = []

    def check(self, ok: bool, what: str) -> None:
        """one check: a FAIL line when not ok"""
        self.count += 1
        if not ok:
            self.fails.append(what)


def texts_of(widget: 'tk.Misc') -> list[str]:
    """every widget text in the tree under widget that is shown (labels, buttons, tick boxes, frames; hidden parts -
    not packed / gridded - are left out: the window hides them instead of destroying them)"""
    out: list[str] = []
    try:
        text = widget.cget('text')
    except tk.TclError:
        text = ''
    if text:
        out.append(str(text))
    for child in widget.winfo_children():
        if child.winfo_manager():
            out += texts_of(child)
    return out


def visible(widget: 'tk.Misc | None') -> bool:
    """the widget and every parent up to its window are placed (packed / gridded): it shows when the window shows"""
    while widget is not None and not isinstance(widget, (tk.Tk, tk.Toplevel)):
        if not widget.winfo_manager():
            return False
        widget = widget.master
    return widget is not None


def tick_box(widget: 'tk.Misc', text: str) -> 'ttk.Checkbutton | None':
    """the ttk.Checkbutton with this text in the widget tree"""
    if isinstance(widget, ttk.Checkbutton) and widget.cget('text') == text:
        return widget
    for child in widget.winfo_children():
        found = tick_box(child, text)
        if found is not None:
            return found
    return None


def show(window: SetupWindow, report: dict | None, credits_in_game: bool = False) -> None:
    """put a report into the window as after_check does (without the log lines)"""
    window.checking = False
    window.report, window.credits_in_game = report, credits_in_game
    window.hw = SAMPLE_HW
    window.credits_shown = ''                          # a new check: the credits tick at its default again
    window.estimate = window.estimate_now()
    window.refresh()


@S.tru_find.locked_test
def selftest(args: argparse.Namespace) -> int:
    """every part in every language and theme (hidden), settings saved only into the given / a temporary file, the
    appearance rules, the progress lines; with --shots one PNG per state"""
    shots = Path(args.shots) if args.shots else None
    if shots and not args.close_after:
        print('--shots needs --close-after (the window closes itself)')
        return 2
    if shots:
        dpi_aware()
        timer = threading.Timer(args.close_after, lambda: (print('selftest: --close-after reached, stopped'),
                                                           os._exit(3)))
        timer.daemon = True
        timer.start()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(args.settings) if args.settings else Path(tmp) / SETTINGS_NAME
        repo_file = S.REPO / SETTINGS_NAME
        before = repo_file.stat().st_mtime_ns if repo_file.is_file() else None
        c = Checks()
        _theme_checks(c)
        _steps_checks(c)
        _settings_file_checks(c, Path(tmp))
        root = tk.Tk()
        if not shots:
            root.withdraw()
        root.geometry('+40+40')
        path.write_text(json.dumps({'_comment': 'selftest of tru_setup_gui.py', 'game_dir': '/path/to/game',
                                    'out_dir': 'out'}, indent=2) + '\n', encoding='utf-8')
        kit = Path(tmp) / 'kit'                        # a stand-in kit: the check of the window looks for manifest.json
        kit.mkdir()
        (kit / 'manifest.json').write_text('{}\n', encoding='utf-8')
        window = SetupWindow(root, parser().parse_args(['--settings', str(path), '--no-check', '--no-discover',
                                                        '--kit', str(kit)]), hw=SAMPLE_HW)
        base = S.check(discover=False)
        _check_apart_checks(c, Path(tmp))
        window.check_apart = False                     # the checks below replace S.check: only seen in this process
        find_tu = S.find_title_update                  # the checks below use stand-in folders: no search near them
        S.find_title_update = lambda *_a, **_kw: dict(path=None, valid=[], other=[])
        try:
            _window_checks(window, base, c)
            _run_window_checks(window, base, c)
            _choice_checks(window, path, Path(tmp), c)
            _settings_dialog_checks(window, path, c)
            _login_checks(window, path, c)
            _no_rebuild_checks(window, base, c)
            _feedback_checks(window, base, c)
            _install_flow_checks(window, base, c)
            _tu_checks(window, base, find_tu, c)
            _browse_log_checks(window, c)
            _language_switch_checks(window, c)
            _language_box_checks(window, path, c)
            _theme_switch_checks(window, c)
            if shots:
                _shots(window, base, shots, c)
        finally:
            S.find_title_update = find_tu
        root.destroy()
        after = repo_file.stat().st_mtime_ns if repo_file.is_file() else None
        c.check(before == after, 'the repository settings file was changed (%s -> %s)' % (before, after))
    for fail in c.fails:
        print('FAIL', fail)
    print('tru_setup_gui selftest: %d checks, %d failed -> %s' % (c.count, len(c.fails), 'FAIL' if c.fails else 'pass'))
    return 1 if c.fails else 0


def _check_apart_checks(c: Checks, folder: Path) -> None:
    """the check in its own process says the same as in this one; without an answer there is a ValueError"""
    options = dict(game=None, dlc=None, kit=str(folder / 'kit'), allow_cheats=False, no_exe=False, tu=None, ffmpeg_path=None,
                   discover=False, more=[])

    def steady(found: tuple) -> str:
        """without what changes from one moment to the next (time, free space and memory, running processes)"""
        report = dict(found[0], free_gb=None, running=None, time=None)
        return json.dumps([report, sorted(found[1]), found[2], found[3]], sort_keys=True)
    apart, here = check_in_process(options, None), json.loads(json.dumps(full_check(options, None)))
    c.check(steady(apart) == steady(tuple(here)), 'the check in its own process: another report than in this one')
    try:
        check_in_process(dict(options, unknown=1), None)
        c.check(False, 'a check process that fails must raise ValueError')
    except ValueError as exc:
        c.check('unknown' in str(exc), 'a check process that fails says why: %s' % exc)


def _theme_checks(c: Checks) -> None:
    """the appearance rules: Windows, macOS, KDE (name, background), GTK_THEME, gsettings, nothing found = dark"""
    def query(answers: dict) -> Callable[[list[str]], tuple[int | None, str, str]]:
        """a fake query: the answer of the first word of the command, (None, '', '') when it is not there"""
        return lambda command: answers.get(command[0], (None, '', ''))
    nothing = query({})
    c.check(system_theme_info('nt', 'win32', {}, nothing, lambda: 0)[0] == 'dark', 'Windows AppsUseLightTheme=0')
    c.check(system_theme_info('nt', 'win32', {}, nothing, lambda: 1)[0] == 'light', 'Windows AppsUseLightTheme=1')
    c.check(system_theme_info('nt', 'win32', {}, nothing, lambda: None) == ('dark', 'nothing found'),
            'Windows without AppsUseLightTheme -> dark')
    mac = {'defaults': (0, 'Dark\n', '')}
    c.check(system_theme_info('posix', 'darwin', {}, query(mac))[0] == 'dark', 'macOS Dark')
    unset = {'defaults': (1, '', 'The domain/default pair of (kCFPreferencesAnyApplication, AppleInterfaceStyle) '
                                 'does not exist')}
    c.check(system_theme_info('posix', 'darwin', {}, query(unset))[0] == 'light', 'macOS without the key -> light')
    c.check(system_theme_info('posix', 'darwin', {}, nothing)[0] == 'dark', 'macOS without defaults -> dark')
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        named = folder / 'named'
        named.write_text('[General]\nColorScheme=BreezeDark\n', encoding='utf-8')
        vapor = folder / 'vapor'
        vapor.write_text('[General]\nColorScheme=Vapor\n\n[Colors:Window]\nBackgroundNormal=41,43,47\n', encoding='utf-8')
        bright = folder / 'bright'
        bright.write_text('[General]\nColorScheme=Breeze\n[Colors:Window]\nBackgroundNormal=239,240,241\n',
                          encoding='utf-8')
        bare = folder / 'bare'
        bare.write_text('[General]\nColorScheme=Vapor\n', encoding='utf-8')
        linux = dict(os_name='posix', sys_platform='linux', env={}, query=nothing)
        c.check(system_theme_info(**linux, kde_files=[named])[0] == 'dark', 'KDE ColorScheme=BreezeDark')
        c.check(system_theme_info(**linux, kde_files=[vapor])[0] == 'dark', 'KDE Vapor with a dark window background')
        c.check(system_theme_info(**linux, kde_files=[bright])[0] == 'light', 'KDE Breeze with a light background')
        c.check(system_theme_info(**linux, kde_files=[bare, vapor])[0] == 'dark',
                'KDE: the user file names only the scheme, the look-and-feel defaults have its colours')
        c.check(system_theme_info(**linux, kde_files=[folder / 'none'])[0] == 'dark', 'no KDE file, nothing else -> dark')
    gtk = dict(os_name='posix', sys_platform='linux', query=nothing, kde_files=[])
    c.check(system_theme_info(env={'GTK_THEME': 'Adwaita:dark'}, **gtk)[0] == 'dark', 'GTK_THEME Adwaita:dark')
    c.check(system_theme_info(env={'GTK_THEME': 'Adwaita'}, **gtk)[0] == 'light', 'GTK_THEME Adwaita')
    for answer, want in (("'prefer-dark'\n", 'dark'), ("'prefer-light'\n", 'light'), ("'default'\n", 'dark')):
        got = system_theme_info('posix', 'linux', {}, query({'gsettings': (0, answer, '')}), kde_files=[])
        c.check(got[0] == want, 'gsettings %s -> %s (got %s)' % (answer.strip(), want, got))


# the lines of the three kinds of runs that move the step list (as the programs print them, seconds after the start)
BUILD_LINES = (
    (12, '  Processing 574 files, 80 of them language files (DE,EN,ES,FR,IT) with 18 worker processes (18 cores), 2 threads each'),
    (84, '    25/574 files  48% of the work  1 min 12 s, about 1 min 18 s left  | running: a.mul (0 min 56 s)'),
    (130, '    50/574 files  69% of the work  1 min 58 s, about 0 min 53 s left  | running: b.drm (1 min 02 s)'),
    (230, '    500/574 files  92% of the work  3 min 38 s, about 0 min 19 s left  | running: c.drm (0 min 12 s)'))
CREDITS_LINES = (
    (280, '  End credits: making 2 movie(s) from your Xbox files ...'),
    (320, '  End credits of DLC 1: 12271 frames, 146 MB'), (330, '  End credits: 49 s'))
FINAL_LINE = (560, '  Installed: 494 files (0 DLC2 files skipped).')
TOOL_LINES = ((1, '  ffmpeg 9.0.2: https://made-up (114.8 MB)'), (3, '  Downloading ffmpeg 9.0.2: 70 of 115 MB'),
              (4, '  Steamless 3.1.0.5: https://made-up (0.6 MB)'), (5, '  tru.exe: tru.exe unlocked with Steamless 3.1.0.5, md5 right'))
SAMPLE_RUNS = {
    'this': (('check', 0),) + TOOL_LINES + (('tools', 6), (7, '  ModLoader v1.2 from https://made-up, SHA-256 right'),
                                            (7, '  ModLoader: binkw32.dll installed (v1.2)'), (7.1, '  ModLoader: ModLoader.asi installed (v1.2)')) + BUILD_LINES + CREDITS_LINES + (FINAL_LINE, ('verify', 565)),
    'pc_copy': ((0, '[1/5] device state deck@<device address> ...'), (10, '[2/5] build on this PC into <folder> ...')) +
    tuple((10 + at, line) for at, line in TOOL_LINES) + BUILD_LINES + CREDITS_LINES + (FINAL_LINE, (566, '[3/5] build export -> <folder>'), (590, '[4/5] copy to the device ...'),
                                   (730, '  sent 1377 MB of 2754 MB, 10.1 MB/s (average 9.8)'), (863, '[5/5] finish on the device ...')),
    'device': ((0, '[1/5] device state deck@<device address> ...'), (10, 'the Xbox files of this PC -> ~/trudlc_xbox'),
               (60, '  sent 500 MB of 1000 MB, 10.0 MB/s'), (110, 'device: the installer (12 files) -> ~/trudlc_build'),
               (140, 'device: install.sh --game <folder>')) + tuple((141 + at, 'device: ' + line) for at, line in TOOL_LINES) +
    tuple((150 + at, 'device: ' + line) for at, line in BUILD_LINES) + ((560, 'device: End credits: making 2 movie(s) from your Xbox files ...'),
                                                                        (600, 'device:   Installed: 494 files.'),
                                                                        (610, 'device: setup check')),
}


class FakeClock:
    """a clock the checks set themselves (seconds)"""

    def __init__(self) -> None:
        """at 0"""
        self.at = 0.0

    def __call__(self) -> float:
        """the time now"""
        return self.at


def played(kind: str, until: float = 1e9, leave_out: tuple[str, ...] = (), **options: object) -> tuple['R.RunSteps', FakeClock, list[int]]:
    """the sample run of a kind (without Xbox packages) played up to a time: (steps, its clock, the percent after every line)"""
    clock = FakeClock()
    steps = R.run_steps(kind, 259, 256, leave_out + ('unpack',), now=clock, **options)
    percents = []
    for first, second in SAMPLE_RUNS[kind]:
        at, line = (second, None) if isinstance(first, str) else (first, second)
        if at > until:
            break
        clock.at = float(at)
        steps.begin(first) if line is None else steps.feed(line)
        percents.append(steps.percent())
    return steps, clock, percents


def _steps_checks(c: Checks) -> None:
    """the times as mm:ss, and the step list of the three kinds of runs from their output lines (tru_run_steps)"""
    want = {0: '00:00', 1: '00:01', 59.6: '01:00', 500: '08:20', 942: '15:42', 3599: '59:59', 3600: '1:00:00',
            3725: '1:02:05', -3: '00:00'}
    got = {seconds: R.clock(seconds) for seconds in want}
    c.check(got == want, 'times as mm:ss, from an hour h:mm:ss: %s' % got)
    for kind, end in (('this', 573), ('pc_copy', 942), ('device', 640)):
        steps, clock, percents = played(kind)
        codes = [row['code'] for row in steps.rows() if row['state'] in (R.DONE, R.RUNNING)]
        c.check(codes == [code for code in R.KINDS[kind] if code != 'unpack'] and steps.current == len(steps.steps) - 1,
                '%s: every step reached in its order: %s' % (kind, codes))
        c.check(percents == sorted(percents) and 0 <= percents[0] and percents[-1] <= 99 and len(set(percents)) > 5,
                '%s: one percent over the whole run, never back: %s' % (kind, percents))
        clock.at = float(end)
        steps.finish(True)
        rows = steps.rows()
        c.check(all(row['state'] == R.DONE for row in rows) and steps.percent() == 100 and steps.elapsed() == end and
                abs(sum(row['seconds'] for row in rows) - end) < 1, '%s: at the end all done, their times add up to the '
                'whole run %s: %s' % (kind, R.clock(end), [(r['code'], r['seconds']) for r in rows]))
    steps, clock, _percents = played('pc_copy', until=350)
    c.check(steps.running() == 'credits' and steps.part == {}, 'end credits: one step: %s %s' % (steps.running(), steps.part))
    left = steps.left()
    c.check(left is not None and 300 < left < 450, 'time left of the whole run, the copy in it: %s' % left)
    steps, clock, _percents = played('pc_copy', until=730)
    c.check(steps.part.get('done') == 1377 and abs(steps.part['share'] - 0.5) < 0.01 and 200 < steps.left() < 240,
            'copy line: half of it, the time left from its own speed: %s %s' % (steps.part, steps.left()))
    c.check(steps.part['mb_s'] == 10.1, 'copy line: the speed now, not the average: %s' % steps.part)
    steps.feed('  577 of 579 files already on the device with the right md5: not sent again')
    c.check(steps.part == dict(kind='there', done=577, total=579), 'files already on the device: %s' % steps.part)
    steps.finish(False)
    states = {row['code']: row['state'] for row in steps.rows()}
    c.check(states['copy'] == R.FAILED and states['export'] == R.DONE and states['finish'] == R.OPEN and
            steps.percent() < 100 and steps.left() is None, 'a run that stops: the running step failed, the rest open: %s' % states)
    steps, clock, _percents = played('this', until=330)
    steps.feed('NOTE: credits_DLC1.bik is missing (the movie could not be made): the game stays on a black screen after the final cutscene')
    c.check(steps.failed_credits() == [1] and steps.running() == 'credits' and steps.begin('final'),
            'end credits that fail do not stop the run: %s' % steps.failed_credits())
    steps, clock, _percents = played('this', leave_out=('credits',))
    c.check(len(steps.steps) == 6 and steps.running() == 'verify', 'without the credits tick: no steps for them')
    for kind in R.KINDS:
        steps, clock, _percents = played(kind, leave_out=('tools',))
        c.check([row['code'] for row in steps.rows()] == [code for code in R.KINDS[kind] if code not in ('tools', 'unpack')] and
                all(row['state'] in (R.DONE, R.RUNNING) for row in steps.rows()), '%s: no tool to download: no step for it, the others as before' % kind)
        steps, clock, _percents = played(kind, until=dict(this=3, pc_copy=13, device=144)[kind])
        c.check(steps.running() == 'tools' and steps.part.get('name') == 'ffmpeg 9.0.2', '%s: a download is the step tools: %s %s' % (
            kind, steps.running(), steps.part))
    steps, clock, _percents = played('this', until=0)
    for step, line in (('tools', None), ('', 'ModLoader v1.2 from cache, SHA-256 right'), ('', 'ModLoader: ModLoader.asi installed (v1.2)')):
        steps.feed(line) if line else steps.begin(step)
    c.check([row['state'] for row in steps.rows()][:3] == [R.DONE, R.DONE, R.RUNNING], 'only ModLoader: check, tools, prepare: %s' % steps.rows()[:3])
    for tools, want in (((), 'tools'), (('tools',), 'check')):
        steps, clock, _percents = played('this', until=3, leave_out=tools)
        steps.feed('  Processing 486 files with 18 worker processes (18 cores), 2 threads each')
        c.check(steps.running() == want and steps.part == {}, 'the trial build of the check is not the build: %s %s' % (steps.running(), steps.part))
        steps.begin('prepare')
        steps.feed('  Processing 566 files with 18 worker processes (18 cores), 2 threads each')
        c.check(steps.running() == 'files' and R.SKIPPED not in [row['state'] for row in steps.rows()], 'after it every step comes, none is passed over')
    for kind, first, prefix in (('this', 'check', ''), ('pc_copy', '[2/5] build', ''), ('device', 'device: install.sh', 'device: ')):
        steps = R.run_steps(kind, 259, 256)            # with Xbox packages: a step of its own between the tools and the build
        steps.begin(first) if first == 'check' else steps.feed(first)
        for line in ('  ffmpeg 9.0.2: https://made-up (114.8 MB)', '  Unpacking the Xbox packages: 5 file(s), 2255 MB -> <folder>',
                     '    Unpacking: 1128 of 2255 MB'):
            steps.feed(prefix + line)
        c.check(steps.running() == 'unpack' and steps.part == dict(kind='unpack', done=1128, total=2255, share=1128 / 2255),
                '%s: unpacking is a step and says how far it is: %s %s' % (kind, steps.running(), steps.part))
        if kind == 'this':
            steps.begin('tools')                       # the install after the check: ModLoader is missing
            c.check(steps.running() == 'prepare', 'after the unpacking the install goes on: %s' % steps.running())
        steps.feed(prefix + '  Processing 566 files with 18 worker processes (18 cores), 2 threads each')
        c.check(steps.running() == 'files', '%s: then the build' % kind)
    slow, fast = (R.run_steps('this', 100, load_mb=mb).steps[1]['expected'] for mb in (117, 0))
    c.check(slow > fast > 0, 'the time for the tools follows their size: %s %s' % (slow, fast))
    steps, clock, _percents = played('this', leave_out=('credits',))
    c.check(not steps.begin('files') and not steps.feed('  something else'), 'never back, other lines change nothing')
    for code, line in (('kit', '  No manifest.json in <folder>'), ('ffmpeg', '  this step needs ffmpeg'),
                       ('space', "OSError: [WinError 112] There is not enough space on the disk"),
                       ('space', '  ' + S.tru_packages.no_room([], 5)),
                       ('package', '  pack11.000 not found: ' + S.tru_packages.bad_text(S.tru_packages.Source('p', 'cut', '1 / 2 bytes'))),
                       ('package', '  ' + S.tru_packages.bad_text(S.tru_packages.Source('p', 'damaged', 'block 1 is wrong'))),
                       ('package', '  ' + S.tru_packages.bad_text(S.tru_packages.Source('p', 'prototype', 'x'))),
                       ('access', "PermissionError: [WinError 5] Access is denied: 'tru.exe'"),
                       ('network', '  ssh connection lost'), ('modules', '  Missing module: bsdiff4'),
                       ('unlock', '  stopped, nothing was copied or built: ' + T.LOCKED % 'Steamless: not fetched (Connection refused)'),
                       ('update', '  stopped, nothing was copied or built: ' + T.NO_UPDATE)):
        got_code, got_line = R.reason(['> python install_dlc.py', '  Checking', line, 'Log: <file>'])
        c.check(got_code == code and got_line == line.strip(), 'reason %s from %r: %s %r' % (code, line, got_code, got_line))
    c.check(R.reason(['  all fine', '  the last words'])[1] == 'the last words', 'no known reason: the last line of the program')


def _settings_file_checks(c: Checks, tmp: Path) -> None:
    """gui_ keys: other keys and comments stay, no write without a change, backup, bad values -> defaults"""
    path = tmp / 'file_checks.json'
    path.write_text('{"_comment": "c", "game_dir": "/path/to/game", "gui_theme": "light", "gui_jobs": -3}\n',
                    encoding='utf-8')
    values = gui_values(read_settings(path)[0])
    c.check(values['gui_theme'] == 'light' and values['gui_jobs'] == 0, 'settings: valid value read, bad one -> default')
    changed, backup = save_gui_settings(path, values, 'selftest')
    c.check(changed == [] and backup is None, 'settings: the file says the same, nothing written (%s)' % changed)
    values = dict(values, gui_jobs=8, gui_conversion='numpy')
    changed, backup = save_gui_settings(path, values, 'selftest2')
    written = json.loads(path.read_text(encoding='utf-8'))
    c.check(sorted(changed) == ['gui_conversion', 'gui_jobs'], 'settings: changed keys %s' % changed)
    c.check(written['_comment'] == 'c' and written['game_dir'] == '/path/to/game' and list(written)[:2] == [
        '_comment', 'game_dir'], 'settings: other keys and their order stay')
    c.check(backup is not None and backup.is_file() and 'gui_jobs": -3' in backup.read_text(encoding='utf-8'),
            'settings: the file before is kept')
    c.check(not path.read_bytes().startswith(b'\xef\xbb\xbf'), 'settings: no BOM (tools/settings.py reads it)')
    c.check(save_gui_settings(path, values, 'selftest3') == ([], None), 'settings: nothing written without a change')
    module = settings_module()
    if module is not None:
        lines: list[str] = []
        module.check((), str(path), lines.append)
        c.check(not any('gui_' in line for line in lines), 'tools/settings.py --check is silent about gui_ keys')
    broken = tmp / 'broken.json'
    broken.write_text('{"game_dir": ', encoding='utf-8')
    try:
        save_gui_settings(broken, values)
        c.check(False, 'settings: a broken file is written over')
    except ValueError:
        c.check(broken.read_text(encoding='utf-8') == '{"game_dir": ', 'settings: a broken file stays as it is')


def _window_checks(window: SetupWindow, base: dict, c: Checks) -> None:
    """main window without the Show more parts in every language and theme, Show more, credits, status, --no-exe"""
    ready, no_way = sample_report(base), sample_report(base, 'no_way')
    for code in S.LANGUAGES:
        for theme in ('light', 'dark'):
            window.more = False
            window.set_language(code)
            window.set_theme(theme)
            show(window, no_way)
            tr = window.tr
            texts = texts_of(window.root)
            c.check(tr.get('LogHeader') not in texts and not visible(window.log) and tr.get('Verify') not in texts,
                    '%s/%s: main window shows a Show more part' % (code, theme))
            c.check(tr.get('Gui.More') in texts and tr.get('Gui.Settings') in texts, '%s/%s: More / Settings' % (code, theme))
            reason = window.widgets['status_reason'].cget('text')
            c.check(tr.get('Gui.ExeMsg.steam') in reason and all(w in reason for w in ('Steamless', 'tru.exe.unpacked.exe', tr.get('Check')))
                    and 'b36d' not in reason and 'MD5' not in reason,
                    '%s/%s: the exe message says in plain words what to do (no md5): %s' % (code, theme, reason))
            c.check(visible(window.widgets['fix_no_exe']) and window.widgets['install'].instate(['disabled']),
                    '%s/%s: NOT READY without an exe way: button "%s", Install off' % (code, theme, tr.get('Gui.InstallDlcOnly')))
            window.toggle_more()
            texts = texts_of(window.root)
            c.check(all(tr.get(k) in texts for k in ('LogHeader', 'Verify', 'Restore', 'Gui.OpenLog', 'Check'))
                    and visible(window.log) and tick_box(window.root, tr.get('Gui.NoExe')) is not None,
                    '%s/%s: Show more parts missing' % (code, theme))
            c.check(tr.get('Gui.Less') in texts, '%s/%s: "Show less" after the click' % (code, theme))
            show(window, ready)
            tr = window.tr
            c.check(window.widgets['status'].cget('text') == tr.get('Gui.Status.ready'), '%s/%s: READY' % (code, theme))
            c.check(bool(window.tool_rows(ready) and window.stage_rows(ready)), '%s/%s: detail rows' % (code, theme))
            window.open_settings(show=False).top.destroy()
            for state in ('make', 'no_wmv', 'present'):
                window.credits_text(state)
            for level in ('checking', 'unchecked', 'after_setup'):
                tr.get('Gui.Status.' + level)
            c.check(not window.missing_for(code), '%s/%s: missing keys %s' % (code, theme, window.missing_for(code)))
    window.more = False
    window.set_language('en')
    _lang_file_checks(c)
    _credits_checks(window, base, c)
    _status_checks(window, base, c)
    _no_exe_checks(window, base, c)
    _device_checks(window, base, c)
    _space_checks(window, base, c)
    _way_time_checks(window, base, c)
    _height_checks(window, base, c)


def ended(window: SetupWindow, what: str, result: object, seconds: float, lines: tuple[str, ...] = ()) -> tuple[str, str]:
    """a run of the window that ends now, as its thread would report it: (headline, lines) of the message window"""
    window.box.shown = False
    window.run, window.busy = dict(what=what, button=None, start=time.monotonic() - seconds), True
    window.run_lines, window.run_end = list(lines), None
    window.take(('done', result))
    window.end_run(window.exit_result(result if isinstance(result, int) else 1))
    window.recheck = False                             # no check of the stand-in folders afterwards
    return str(window.box.head.cget('text')), str(window.box.lines.cget('text'))


def _run_window_checks(window: SetupWindow, base: dict, c: Checks) -> None:
    """an install in the window, in every language: the step list and the status while it runs, the message and the status
    at its end (good, stopped), verify / restore / extras, a device; the kit missing; nothing built again for it"""
    builds, step_0, box = window.builds, window.widgets['step_0'], window.box.top
    ready, done = sample_report(base), sample_report(base, 'installed')
    window.os_name = 'nt'
    window.game.set(SAMPLE_GAME)
    for code in S.LANGUAGES:
        window.set_language(code)
        tr = window.tr
        window.forget_run()
        show(window, ready)
        planned = [str(window.widgets['step_%d' % index].cget('text')) for index in range(len(window.steps_here().steps))]
        packed = json.loads(json.dumps(ready))         # files in Xbox packages: the DLC line says so, the run has its step
        packed['dlc'].update(unpack=dict(names=['pack10.000']), packed=['p'])
        packed['notes'] = [S.asdict(S._finding('dlc_packed', 1, 1.0, SAMPLE_DLC, 50.0))]
        show(window, packed)
        c.check(S.finding_text(packed['notes'][0], tr) in str(window.widgets['dlc_state'].cget('text')) and tr.get('Gui.Step.unpack') in [
            tr.get('Gui.Step.' + step['code']) for step in window.steps_here().steps], '%s: files in Xbox packages are named' % code)
        show(window, ready)
        c.check('unpack' not in [step['code'] for step in window.steps_here().steps], '%s: no package, no step' % code)
        c.check(not visible(window.widgets['steps']) and planned[0] == '○ ' + tr.get('Gui.Step.check') and
                all(line.startswith('○ ') for line in planned) and float(window.widgets['progress_bar'].cget('value')) == 0
                and window.widgets['step_total'].cget('text') == '',
                '%s: before an install the list is hidden, filled with the steps to come: %s' % (code, planned))
        window.steps, clock, _percents = played('this', until=350)
        window.run, window.busy = dict(what='install', button='install', start=time.monotonic() - 65), True
        show(window, ready)
        rows = [str(window.widgets['step_%d' % index].cget('text')) for index in range(len(window.steps.steps))]
        c.check(visible(window.widgets['steps']) and visible(window.widgets['step_%d' % (len(rows) - 1)]) and
                rows[0] == '✓ %s · 00:01' % tr.get('Gui.Step.check') and rows[1] == '✓ %s · 00:06' % tr.get('Gui.Step.tools') and
                rows[4] == '▶ %s · 00:50' % tr.get('Gui.Step.credits') and rows[-1] == '○ ' + tr.get('Gui.Step.verify'),
                '%s: the step list: done with its time, running, open: %s' % (code, rows))
        c.check(tr.get('Gui.Steps.SoFar', '05:30') in str(window.widgets['step_total'].cget('text')) and
                '01:0' in window.activity_text()[0], '%s: whole time and the line above the buttons as mm:ss: %s | %s' % (
                    code, window.widgets['step_total'].cget('text'), window.activity_text()[0]))
        detail = str(window.widgets['progress_detail'].cget('text'))
        c.check(window.widgets['status'].cget('text') == tr.get('Gui.Status.installing'), '%s: status while it runs' % code)
        window.steps, clock, _percents = played('pc_copy', until=730)
        window.refresh_steps()
        copy = next(text for text in (str(window.widgets['step_%d' % index].cget('text')) for index in range(10))
                    if tr.get('Gui.Step.copy') in text)
        c.check(copy.endswith(' · 02:20 · %s MB/s (81 Mbit/s)' % window.number(10.1)) and
                window.widgets['progress_detail'].cget('text') == tr.get('Gui.ProgressCopy', 1377, 2754),
                '%s: the speed now beside the running copy: %s | %s' % (
                    code, copy, window.widgets['progress_detail'].cget('text')))
        window.steps, clock, _percents = played('this')
        clock.at = 573.0
        shown = lambda: [visible(window.widgets[name]) for name in ('step_lines', 'sec_status', 'progress_bar', 'progress_phase', 'step_total')]     # noqa: E731
        window.toggle_steps()
        folded = shown()
        window.steps.finish(False)
        window.refresh_steps()
        stopped = shown()
        window.steps = played('this', until=350)[0]
        window.toggle_steps()
        c.check(folded == [False, False, True, True, True] and stopped == [True] * 5 == shown(), '%s: steps folded: the bar, the running step and '
                'the time left stay; a stopped run shows every step (%s %s)' % (code, folded, stopped))
        window.steps, clock, _percents = played('this')
        clock.at = 573.0
        window.report = done                           # what the check after the install will say
        head, text = ended(window, 'install', 0, 573)
        c.check(window.box.shown and tr.get('Gui.Msg.install.ok') in head and SAMPLE_GAME in text and '09:33' in text and
                tr.get('Gui.Next.steam') in text, '%s: message "%s" with folder, time, next step: %s' % (code, head, text))
        status, reason = (str(window.widgets[name].cget('text')) for name in ('status', 'status_reason'))
        c.check(status == tr.get('Gui.Status.installed') and '09:33' in reason and '576' in reason,
                '%s: status after the install: %s: %s' % (code, status, reason))
        c.check(tr.get('Gui.Steps.Total', '09:33') == window.widgets['step_total'].cget('text') and
                window.widgets['progress_phase'].cget('text') == tr.get('Gui.Phase.done'), '%s: the whole time at the end' % code)
        window.forget_run()
        window.refresh()
        c.check(window.widgets['status'].cget('text') == tr.get('Gui.Status.installed') and
                not visible(window.widgets['steps']),
                '%s: the next start says INSTALLED too (from the check)' % code)
        kit_row = dict(path='k', build='B1', exe_stage=None, relation='same')
        for same in (True, False):                     # the name of the build is the same, its content decides
            window.report = json.loads(json.dumps(done))
            window.report['stages']['kit'] = dict(kit_row, installed=same)
            c.check(window.installed_here() == same and same != any(tr.get('Setup.KitOther') in str(row) for row in
                    window.stage_rows(window.report)), '%s: a kit of the same name, installed %s' % (code, same))
        window.report = done
        window.steps = played('this', until=130)[0]
        head, text = ended(window, 'install', 1, 131, ('  OSError: [WinError 112] There is not enough space on the disk',))
        c.check(tr.get('Gui.Msg.install.bad') in head and tr.get('Gui.Step.files') in text and
                tr.get('Gui.Reason.space') in text and str(window.log_target()) in text and '02:11' in text,
                '%s: message of a stopped install: step, reason, log: %s: %s' % (code, head, text))
        c.check(window.widgets['status'].cget('text') == tr.get('Gui.Status.failed') and tr.get('Gui.Reason.space') in
                window.widgets['status_reason'].cget('text'), '%s: status after a stopped install' % code)
        ended(window, 'verify', 0, 5)
        c.check(window.widgets['status'].cget('text') == tr.get('Gui.Status.failed'), '%s: another run keeps it' % code)
        window.forget_run()
        for what in ('verify', 'restore', 'extras'):
            good = ended(window, what, 0, 5)[0]
            bad = ended(window, what, 'no such folder', 5)
            c.check(tr.get('Gui.Msg.%s.ok' % what) in good and tr.get('Gui.Msg.%s.bad' % what) in bad[0] and
                    'no such folder' in bad[1], '%s: message after %s: %s / %s' % (code, what, good, bad))
        window.box.shown = False
        window.run, window.busy = dict(what='check', button=None, start=time.monotonic()), True
        window.end_run(None)
        c.check(not window.box.shown, '%s: no message after a check' % code)
        _device_run_checks(window, ready, c)
        c.check(not window.missing_for(code), '%s: missing keys %s' % (code, window.missing_for(code)))
    _kit_checks(window, ready, c)
    c.check(window.builds == builds and window.widgets['step_0'] is step_0 and window.alive(step_0) and
            window.box.top is box and window.alive(box) and window.arranged.get('steps') is not None,
            'step list and message window: the widgets of the start, nothing built again (%d)' % (window.builds - builds))
    window.box.hide()
    window.game.set('')
    window.forget_run()
    window.set_language('en')


def _device_run_checks(window: SetupWindow, ready: dict, c: Checks) -> None:
    """a device over ssh in the language of the window: where it goes comes first, this PC's folder is the source; both
    ends of the network; the message and the status after an install there"""
    tr, code = window.tr, window.lang
    window.prefs = dict(gui_values({}), **SAMPLE_DEVICE)
    window.dlc.set('d')
    window.quick = None
    window.way.set('')
    show(window, ready)
    order =window.arranged['body'][:3]
    c.check(order == [window.widgets[name] for name in ('sec_target', 'sec_game', 'sec_dlc')] and
            window.widgets['sec_game'].cget('text') == tr.get('Gui.GameSource'),
            '%s: device first, the folder of this PC named as the source: %s' % (code, window.widgets['sec_game'].cget('text')))
    c.check(window.widgets['dev_state'].cget('text') == tr.get('Gui.Dev.StateUnknown', tr.get('Gui.Dev.QuickCheck')) and
            not visible(window.widgets['dev_table']), '%s: before a QuickCheck: the device is not read yet' % code)
    window.way.set('device')
    c.check(window.widgets['sec_game'].cget('text') == tr.get('Gui.GameUnused'), '%s: the device builds: not needed' % code)
    window.way.set('pc_copy')
    window.quick = sample_quick()
    window.place, window.measured = compute_place(window.quick, SAMPLE_HW, 'pc', True)
    show(window, ready)
    state, network = (str(window.widgets[name].cget('text')) for name in ('dev_state', 'dev_held'))
    speed = '11,0 MB/s' if code in S.DECIMAL_COMMA else '11.0 MB/s'
    c.check('<SD card>' in state and tr.get('Gui.DlcNotInstalled') in state, '%s: the game on the device: %s' % (code, state))
    held_up = tr.get('Gui.Net.device_port', '100 Mbit/s', '1 Gbit/s', speed)
    c.check(held_up == network and visible(window.widgets['dev_table']) and '\n' not in network, '%s: what holds the copy up, one '
            'line: %s' % (code, network))
    window.steps, clock, _percents = played('pc_copy')
    clock.at = 942.0
    window.device_result = dict(ok=True, game=window.quick['game_dir'], steps=[],
                                check=dict(record_build='B1', record_ok=576, record_files=576))
    window.run_host = 'deck@<device address>'
    head, text = ended(window, 'device', 0, 942)
    c.check(tr.get('Gui.Msg.install.ok') in head and window.run_host in text and '<SD card>' in text and '15:42' in text and
            tr.get('Gui.Next.device') in text, '%s: message after an install on the device: %s: %s' % (code, head, text))
    reason = str(window.widgets['status_reason'].cget('text'))
    c.check(window.widgets['status'].cget('text') == tr.get('Gui.Status.installed') and '15:42' in reason and '<SD card>' in
            reason and tr.get('Gui.DlcInstalled', 'B1') in window.widgets['dev_state'].cget('text'),
            '%s: status INSTALLED on the device: %s' % (code, reason))
    window.device_result = dict(ok=False, steps=[dict(step='copy', rc=1)], check=None)
    window.steps = played('pc_copy', until=730)[0]
    window.installed = None
    head, text = ended(window, 'device', 1, 740, ('  ssh connection lost',))
    c.check(tr.get('Gui.Msg.install.bad') in head and tr.get('Gui.Dev.Step.copy') in text and tr.get('Gui.Reason.network') in
            text and window.widgets['status'].cget('text') == tr.get('Gui.Status.failed'),
            '%s: a copy that breaks off: step, reason, status: %s' % (code, text))
    _same_on_device_checks(window, ready, c)
    window.prefs, window.quick, window.place, window.measured = gui_values({}), None, None, {}
    window.forget_run()
    window.way.set('')
    window.dlc.set('')


def _same_on_device_checks(window: SetupWindow, ready: dict, c: Checks) -> None:
    """the QuickCheck found this build on the device: INSTALLED before a build, for both ways; not with a damaged file (named),
    missing credits or another choice in the window; and the message of a run that found nothing to do"""
    tr, code, installer, kit = window.tr, window.lang, S._installer(), window.args.kit
    window.args.kit, plan = installer.PLAN, S.read_manifest(Path(installer.PLAN))
    exe = plan['exe']['md5']
    record = dict(build='B1', build_id=installer.build_id(plan), dlc1_only=False, languages=sorted(SPEECH), extras={}, fallback=[],
                  extra={'tru.exe': exe}, files={f['rel']: f['md5'] for f in plan['files']})
    whole = dict(ready=True, exe=exe, record_build='B1', record_ok=576, record_files=576)
    window.forget_run()
    window.device_result = None

    def state(credits: bool = True, **check: object) -> tuple[bool, str]:
        """(INSTALLED, the line of the device) after a QuickCheck with this answer"""
        place = dict(path='g', exists=True, record=dict(build='B1'))
        window.quick = dict(sample_quick(), game_dir='g', game_credits=credits, places=dict(places=[place]),
                            installed=dict(game='g', record=record, credits=credits, check=dict(whole, **check)))
        show(window, ready)
        return window.widgets['status'].cget('text') == tr.get('Gui.Status.installed'), str(window.widgets['dev_state'].cget('text'))
    for way in ('pc_copy', 'device'):
        window.way.set(way)
        c.check(state()[0] and tr.get('Gui.Next.device') in window.widgets['status_reason'].cget('text'), '%s, %s: the build is on the '
                'device already: INSTALLED before a run' % (code, way))
        bad = state(ready=False, record_ok=574)
        c.check(not bad[0] and tr.get('Gui.DlcDamaged', 'B1', 2) in bad[1], '%s, %s: two files damaged there: %s' % (code, way, bad))
        c.check(not state(credits=False)[0], '%s, %s: the end credits are missing there' % (code, way))
        window.speech['FR'].set(False)
        c.check(not state()[0], '%s, %s: another choice of languages' % (code, way))
        window.speech['FR'].set(True)
    window.steps = played('pc_copy', until=20)[0]
    window.device_result = dict(ok=True, nothing=True, game='g', steps=[], check=whole)
    head = ended(window, 'device', 0, 12)[0]
    c.check(tr.get('Gui.Msg.install.same') in head and window.widgets['status'].cget('text') == tr.get('Gui.Status.installed') and
            tr.get('Gui.Why.installed', 'B1', 576, 576) in window.widgets['status_reason'].cget('text'),
            '%s: a run that found nothing to do on the device: %s' % (code, head))
    window.device_result, window.args.kit = None, kit


def _kit_checks(window: SetupWindow, ready: dict, c: Checks) -> None:
    """no build plan and no kit, or a chosen folder without a kit: NOT READY with what to do, in the status and after the click on
    Install (which stays possible)"""
    boxes: list[tuple] = []
    saved, kit = messagebox.showwarning, window.args.kit
    window.args.kit, recipe, gone = None, S.recipe_folder, str(Path('port') / 'install_plan')
    window.dlc.set('d')
    try:
        messagebox.showwarning = lambda *a, **_kw: boxes.append(a)
        S.recipe_folder = lambda chosen=None: chosen or gone
        for code in S.LANGUAGES:
            window.set_language(code)
            tr = window.tr
            for chosen in ('', 'elsewhere'):
                boxes.clear()
                window.args.kit = chosen or None
                show(window, ready)
                reason = str(window.widgets['status_reason'].cget('text'))
                window.widgets['install'].invoke()
                parts = (chosen, str(S.REPO / 'kit'), tr.get('Gui.Settings'), tr.get('Gui.Tab.expert'), tr.get('Gui.KitLabel'))
                c.check(window.widgets['status'].cget('text') == tr.get('Gui.Status.not_ready') and
                        all(part in reason for part in parts) and
                        [box[1] for box in boxes] == [reason], '%s: kit "%s" missing: NOT READY, the click says the same: %s %s' % (
                            code, chosen, reason, boxes))
    finally:
        messagebox.showwarning, S.recipe_folder, window.args.kit = saved, recipe, kit
        window.dlc.set('')


def second_window(window: SetupWindow, path: Path) -> SetupWindow:
    """a window started again with the same settings file (hidden, its timers off)"""
    top = tk.Toplevel(window.root)
    top.withdraw()
    top.after = lambda *_a: None
    return SetupWindow(top, parser().parse_args(['--settings', str(path), '--no-check', '--no-discover',
                                                 '--kit', window.kit()]), hw=SAMPLE_HW)


def _choice_checks(window: SetupWindow, path: Path, tmp: Path, c: Checks) -> None:
    """what the player chooses in the window is there again at the next start: folders, way, ticks, Show more; a folder
    that is gone is said and not used; the settings file of before is kept once, other keys stay"""
    game, dlc = tmp / 'my game', tmp / 'my dlc'
    game.mkdir()
    dlc.mkdir()
    window.prefs, window.kept_before, window.os_name = gui_values(read_settings(path)[0]), False, 'nt'
    before = len(list(path.parent.glob(path.name + '.before_gui_*')))
    show(window, sample_report(S.check(discover=False)))
    for var, what, folder in ((window.game, 'game', game), (window.dlc, 'dlc', dlc)):
        var.set(str(folder))
        window.folder_chosen(what, str(folder))
    window.widgets['credits_tick'].invoke()            # ticked by itself: the click takes it off
    window.no_exe.set(True)
    window.speech['ES'].set(False)
    extra = next(iter(sorted(window.extra_vars)), None)
    if extra:
        window.extra_boxes[extra].invoke()
    window.remember_ticks()
    window.prefs = dict(window.prefs, **SAMPLE_DEVICE)
    window.refresh()
    window.widgets['way_device'].invoke()
    window.toggle_more()
    again = second_window(window, path)
    got = dict(game=again.game.get(), dlc=again.dlc.get(), credits=again.prefs['gui_credits'], no_exe=again.no_exe.get(),
               speech=[code for code in SPEECH if again.speech[code].get()], way=again.default_way(), more=again.more,
               extra=extra and again.extra_vars[extra].get())
    want = dict(game=str(game), dlc=str(dlc), credits='off', no_exe=True, speech=['EN', 'FR', 'DE', 'IT'], way='device',
                more=True, extra=extra and window.extra_vars[extra].get())
    c.check(got == want and not again.gone, 'the next start shows the same choices: %s' % got)
    again.prefs = gui_values(read_settings(path)[0])
    show(again, sample_report(S.check(discover=False)))
    c.check(not again.credits.get() and not again.widgets['credits_tick'].instate(['disabled']),
            'the end credits stay without a tick when the player took it off')
    again.root.destroy()
    raw = read_settings(path)[0]
    added = len(list(path.parent.glob(path.name + '.before_gui_*'))) - before
    c.check(raw.get('game_dir') == '/path/to/game' and raw.get('_comment', '').startswith('selftest') and added <= 1,
            'choices: the other keys stay, the file of before kept once (%d)' % added)
    game.rmdir()
    again = second_window(window, path)
    line = again.widgets['game_gone']
    c.check(again.game.get() != str(game) and str(game) in str(line.cget('text')) and line.winfo_manager() != '' and
            again.dlc.get() == str(dlc), 'a folder that is gone: said, not used; the other one stays: %s' % line.cget('text'))
    again.root.destroy()
    window.more = False
    if extra:
        window.extra_boxes[extra].invoke()
    window.no_exe.set(False)
    window.speech['ES'].set(True)
    window.remember(**WINDOW_DEFAULTS)
    window.prefs = gui_values({})
    window.way.set('')
    window.game.set('')
    window.dlc.set('')
    show(window, None)


def _way_time_checks(window: SetupWindow, base: dict, c: Checks) -> None:
    """a device over ssh: the status gives the minutes of the way chosen (not the build here) and follows another way
    at once; before a QuickCheck it says where they will show. The device estimate says "only estimated, not
    measured" with its cores, and why measuring did not work there; no hardware at all: no minutes, and why"""
    window.prefs = dict(gui_values({}), **SAMPLE_DEVICE)
    window.dlc.set('d')
    for code in S.LANGUAGES:
        window.set_language(code)
        tr = window.tr
        window.quick = window.place = None
        window.way.set('')
        show(window, sample_report(base))
        reason = window.widgets['status_reason'].cget('text')
        c.check(reason == tr.get('Gui.Why.ready_noquick', tr.get('Gui.Dev.QuickCheck')),
                '%s: device, no QuickCheck yet: the status says where the time will show (%s)' % (code, reason))
        quick = sample_quick()
        quick['hardware'] = dict(SAMPLE_DEVICE_HW, bench=dict(error="ModuleNotFoundError: No module named 'numpy'"))
        window.quick = quick
        window.place, window.measured = compute_place(quick, SAMPLE_HW, 'pc')
        show(window, sample_report(base))
        for way in ('pc_copy', 'device'):
            window.way.set(way)
            rows = {o['code']: o for o in window.place['options']}
            reason = window.widgets['status_reason'].cget('text')
            c.check(R.clock(rows[way]['seconds']) in reason and tr.get('Gui.Where.' + way) in reason and
                    R.clock(window.estimate['seconds']) not in reason,
                    '%s: status = time of the way "%s" (%s), not the build here: %s' % (
                        code, way, R.clock(rows[way]['seconds']), reason))
        detail = window.widgets['way_detail_device'].cget('text')
        c.check(detail == tr.get('Gui.Dev.Src.assumed', window.measured['device_workers']) and
                any('not measured' in line and 'numpy' in line for line in T.render_quickcheck(quick)),
                '%s: device estimate: only estimated, from its cores; why not measured: in the log (%s)' % (code, detail))
        window.quick = dict(sample_quick(), hardware=dict(error='tru_platform.py: exit 1'))
        window.place, window.measured = compute_place(window.quick, SAMPLE_HW, 'pc')
        show(window, sample_report(base))
        c.check(window.place is None and 'exit 1' in window.widgets['way_detail_device'].cget('text'),
                '%s: no hardware of the device: no minutes, and why' % code)
    window.set_language('en')
    window.prefs, window.quick, window.place, window.measured = gui_values({}), None, None, {}
    window.way.set('')
    window.dlc.set('')


def _space_checks(window: SetupWindow, base: dict, c: Checks) -> None:
    """the space line after a QuickCheck: free at the device's game folder and in its work folder; a warning when the
    chosen way needs more there (the same drive: both needs together); place() warns by the game folder's space"""
    window.prefs = dict(gui_values({}), **SAMPLE_DEVICE)
    window.dlc.set('d')
    for code in S.LANGUAGES:
        window.set_language(code)
        tr = window.tr
        window.quick = sample_quick()
        window.place, window.measured = compute_place(window.quick, SAMPLE_HW, 'pc')
        show(window, sample_report(base))
        free = [str(window.widgets['cell_%d_4' % number].cget('text')) for number in (2, 3)]
        c.check(not visible(window.widgets['dev_space']) and free == [window.size(50000), '882 GB'],
                '%s: free space in the table, no warning when it fits: %s' % (code, free))
        window.quick = dict(sample_quick(), game_free_mb=1000)
        window.place, window.measured = compute_place(window.quick, SAMPLE_HW, 'pc')
        window.way.set('pc_copy')
        show(window, sample_report(base))
        text = window.widgets['dev_space'].cget('text')
        c.check(tr.get('Gui.Dev.SpaceWhere.game') in text and tr.get('Gui.Where.pc_copy') in text and
                str(window.widgets['dev_space'].cget('style')) == 'WarnText.TLabel' and
                any(w['code'] == 'device_space' for w in window.place['warnings']),
                '%s: too little at the game folder: warning for the chosen way, place() warns too: %s' % (code, text))
        window.quick = dict(sample_quick(), game_free_mb=4000, free_mb=4000)
        show(window, sample_report(base))
        text = window.widgets['dev_space'].cget('text')
        need = P.EXPORT_CREDITS_MB if window.makes_credits() else P.BUILD_MB
        c.check(tr.get('Gui.Dev.SpaceWhere.both') in text and window.size(need * P.FREE_MARGIN + need) in text,
                '%s: the same drive: both needs together: %s' % (code, text))
        beside = dict(path=window.quick['game_dir'], upload_beside=True)
        window.quick = dict(sample_quick(), free_mb=1000, places=dict(places=[beside]))
        show(window, sample_report(base))
        c.check(window.space_need('pc_copy') == (need * P.FREE_MARGIN, 0) and not visible(window.widgets['dev_space']),
                '%s: the build goes next to the game: nothing needed in the home folder' % code)
        window.quick = dict(sample_quick(), game_dir=None, game_free_mb=None)
        show(window, sample_report(base))
        c.check(window.widgets['dev_state'].cget('text') == tr.get('Gui.Dev.NoGame', tr.get('Gui.Settings'),
                                                                   tr.get('Gui.Tab.devices')),
                '%s: no game folder found there: where to enter it' % code)
    window.set_language('en')
    window.prefs, window.quick, window.place = gui_values({}), None, None
    window.way.set('')
    window.dlc.set('')


SAMPLE_DEVICE = dict(gui_target='ssh', gui_ssh_host='<device address>', gui_ssh_user='deck', gui_ssh_allow=True)
SAMPLE_DEVICE_HW = dict(SAMPLE_HW, name='device', system='Linux', physical_cores=4, logical_cpus=8, ram_total_mb=16384,
                        ram_avail_mb=12288)


def sample_quick() -> dict:
    """a QuickCheck result for the self test (made-up numbers, no device)"""
    return dict(schema='tru_remote_quickcheck/1', host='deck@<device address>', ssh=dict(rc=0, seconds=0.2, error=''),
                time='2026-12-21T18:00:00', copy_mb_s=10.0, free_mb=50000, hardware=SAMPLE_DEVICE_HW,
                game_dir='<SD card>/steamapps/common/Tomb Raider Underworld', game_free_mb=882000, game_credits=False,
                network=dict(pc=dict(name='Ethernet', kind='lan', speed=1000), device=dict(name='enp1s0', kind='lan',
                                                                                           speed=100),
                             stream_mb_s=11.0, copy_mb_s=10.0, verdict=dict(code='device_port', args=[
                                 '100 Mbit/s', '1 Gbit/s', '11.0 MB/s'])),
                info=dict(os='SteamOS', free_mb=50000), raw=dict(recv=dict(mb_s=11.0), large_mb_s=11.5, small_mb_s=10.5),
                drives=[dict(path='<home>', drive=dict(kind='internal'), write_mb_s=1900.4, read_mb_s=2800.0,
                             small_mb_s=400.0, error=None),
                        dict(path='<SD card>', drive=dict(kind='card'), write_mb_s=85.2, read_mb_s=85.1, small_mb_s=60.5,
                             error=None)],
                copy=dict(ok=True, verified=202, files=202, mb_s=10.0))


def _device_checks(window: SetupWindow, base: dict, c: Checks) -> None:
    """a device over ssh: no host, not allowed, allowed (QuickCheck, the ways, Mix grey), after a QuickCheck (minutes,
    origin, proposal, decimal comma), the result of a run, the window's own problem texts, Install over ssh with the
    device functions replaced (no ssh, no thread)"""
    ready = sample_report(base)
    target = ssh_target(dict(SAMPLE_DEVICE, gui_ssh_key='id_device', gui_ssh_port=2222))
    c.check(target is not None and target.host == 'deck@<device address>' and target.key == 'id_device' and
            target.port == 2222, 'ssh target from the settings: user + host, key file as a path, port')
    for code in S.LANGUAGES:
        window.set_language(code)
        tr = S.Texts(code)
        texts = [window_finding(S.asdict(S._finding(k)), tr) for k in ('no_dlc', 'no_game', 'tu_missing', 'tu_optional',
                                                                         'ffmpeg_way_windows', 'ffmpeg_way_steamos')]
        c.check(not any('--' in t for t in texts), '%s: window texts of the problems without command line switches: %s' % (
            code, [t for t in texts if '--' in t]))
        window.prefs = dict(gui_values({}), gui_target='ssh')
        show(window, ready)
        c.check(tr.get('Gui.Tab.devices') in window.widgets['target'].cget('text') and
                window.widgets['install'].instate(['disabled']), '%s: ssh without a host: where to set it, Install off' % code)
        window.prefs = dict(gui_values({}), **dict(SAMPLE_DEVICE, gui_ssh_allow=False))
        show(window, ready)
        c.check('deck@<device address>' in window.widgets['target'].cget('text') and not visible(window.widgets['quickcheck'])
                and window.widgets['install'].instate(['disabled']) and window.widgets['target_detail'].cget('style') ==
                'WarnText.TLabel', '%s: ssh not allowed: warning, no QuickCheck, Install off' % code)
        window.prefs = dict(gui_values({}), **SAMPLE_DEVICE)
        window.quick = window.place = window.device_result = None
        window.way.set('')
        show(window, ready)
        c.check(visible(window.widgets['quickcheck']) and not window.widgets['install'].instate(['disabled']) and
                window.widgets['install'].cget('text') == tr.get('Gui.Dev.Install') and
                window.widgets['way_mix'].instate(['disabled']) and not window.widgets['way_device'].instate(['disabled'])
                and tr.get('Gui.WhereWhy.not_built') in window.widgets['way_detail_mix'].cget('text'),
                '%s: ssh allowed: QuickCheck, ways, Mix grey with its reason, Install on' % code)
        c.check(window.way.get() == 'pc_copy', '%s: before a QuickCheck with the Xbox files here: this PC builds (%s)' % (
            code, window.way.get()))
        place, measured = compute_place(sample_quick(), SAMPLE_HW, 'pc')
        window.after_quickcheck(sample_quick(), place, measured, Path('quickcheck'))
        best = place['proposal'] if place else None
        radio = window.widgets.get('way_' + str(best))
        c.check(place is not None and best in ('device', 'pc_copy') and window.way.get() == best and radio is not None and
                tr.get('Gui.Dev.Proposal') in radio.cget('text'), '%s: after QuickCheck: proposal %s chosen and marked' % (
                    code, best))
        detail = window.widgets['way_detail_pc_copy'].cget('text')
        speed = '10,0' if code in S.DECIMAL_COMMA else '10.0'
        c.check(tr.get('Gui.Dev.Src.assumed', measured['pc_workers']) in detail and speed in window.widgets[
            'quick_line'].cget('text'), '%s: origin of the numbers with the copy speed (%s)' % (code, detail))
        _drive_checks(window, code, c)
        _loader_checks(window, base, code, c)
        _update_checks(window, code, c)
        window.device_result = dict(ok=True, steps=[], check=dict(record_build='B1', record_ok=576, record_files=576))
        show(window, ready)
        ok_text = window.widgets['device_result'].cget('text')
        window.device_result = dict(ok=False, steps=[dict(step='state', rc=0), dict(step='not running', rc=3)],
                                    check=None)
        show(window, ready)
        c.check('576' in ok_text and tr.get('Gui.Dev.Step.not_running') in window.widgets['device_result'].cget('text'),
                '%s: the result of the run on the device in the window' % code)
        c.check(not window.missing_for(code), '%s: missing keys %s' % (code, window.missing_for(code)))
    window.set_language('en')
    _device_install_checks(window, base, c)
    window.prefs = gui_values({})
    window.quick = window.place = window.device_result = None
    window.measured = {}


def _login_checks(window: SetupWindow, path: Path, c: Checks) -> None:
    """Connect a device: the texts in every language, no host, a wrong password, the login with and without a key; the QuickCheck
    starts by itself and the password is in no file and no log (the login itself replaced: no ssh, no thread)"""
    saved = tru_login.connect, T.quickcheck, window.on_quickcheck, window.prefs, window.write
    folder, ssh_folder = window.device_folder, tru_login.ssh_folder
    window.device_folder = path.parent / 'device_test'
    tru_login.ssh_folder = lambda: window.device_folder / 'ssh'
    started: list[object] = []
    lines: list[str] = []
    ends = [dict(ok=False, reason='denied', error='Permission denied', key='', key_error=''),
            dict(ok=True, reason='', error='', key='', key_error='no'), dict(ok=True, reason='', error='', key='own_key', key_error='')]
    try:
        window.write = lines.append
        window.on_quickcheck = lambda: started.append(window.device_target())
        for code in S.LANGUAGES:
            window.set_language(code)
            dialog = window.open_device(show=False)
            c.check(dialog.vars['user'].get() == 'deck' and dialog.vars['password'].get() == '' and
                    not window.missing_for(code), '%s: Connect a device: user deck, empty password, missing keys %s' % (code, window.missing_for(code)))
            dialog.close()
        window.set_language('en')
        window.prefs = gui_values({})
        show(window, None)
        c.check(visible(window.widgets['to_device']) and not visible(window.widgets['con_open']), 'this PC: the link to a device in the main window')
        dialog = window.open_device(show=False)
        dialog.connect()
        c.check(dialog.status.get() == window.tr.get('Gui.Dev.NeedHost'), 'Connect without an address: it says so, no login')
        dialog.vars['host'].set('<device address>')
        dialog.vars['password'].set('sEcret-1')
        target = dialog.target()
        c.check(target.host == 'deck@<device address>' and target.password == 'sEcret-1' and target.key is None, 'the device as typed')
        tru_login.connect = lambda *_a: ends.pop(0)
        dialog.log_in(target, True)
        dialog.finish(target, dialog.end)
        c.check(dialog.top.winfo_exists() and window.tr.get('Gui.Con.Why.denied', target.host, '')[:12] in dialog.status.get() and not started,
                'a wrong password: said, the window stays: %s' % dialog.status.get())
        dialog.log_in(target, True)
        dialog.finish(target, dialog.end)
        c.check(not dialog.top.winfo_exists() and len(started) == 1 and started[0].password == 'sEcret-1' and window.prefs['gui_target'] == 'ssh'
                and window.prefs['gui_ssh_allow'], 'logged in without a key: the QuickCheck starts with the password of this session')
        c.check(visible(window.widgets['con_open']) and not visible(window.widgets['to_device']), 'a device: the links Connect and back to this PC')
        dialog = window.open_device(show=False)
        dialog.vars['password'].set('sEcret-1')
        dialog.log_in(target, True)
        dialog.finish(target, dialog.end)
        c.check(len(started) == 2 and started[1].password is None and started[1].key == 'own_key', 'logged in and the key set up: no password any more')
        c.check('sEcret-1' not in path.read_text(encoding='utf-8') + ''.join(lines), 'the password is not in the settings file and not in the log')
        note = window.device_folder / tru_device_dialog.LAST
        c.check(note.is_file() and 'sEcret-1' not in note.read_text(encoding='utf-8') and '<device address>' in note.read_text(encoding='utf-8'),
                'the last device is remembered beside the installer folder, without the password')
        device = dict(host='steam-box', user='deck', port=2222, key='')
        before = window.prefs
        for text, want in ((json.dumps(device), ('steam-box', 'deck', 2222)), ('{broken', ('', 'deck', None)), ('[1]', ('', 'deck', None)),
                           (json.dumps(dict(device, host='-oProxyCommand=x')), ('', 'deck', None)), ('', ('', 'deck', None))):
            note.write_text(text, encoding='utf-8')
            window.prefs = gui_values({})
            dialog = window.open_device(show=False)
            got = (dialog.vars['host'].get(), dialog.vars['user'].get(), dialog.port)
            hint = visible(dialog.key_hint)
            dialog.close()
            c.check(got == want and window.prefs['gui_target'] == 'this' and not window.prefs['gui_ssh_allow'] and not hint,
                    'the last device %r fills the fields, nothing is switched on: %s' % (text[:24], got))
        window.device_folder.joinpath('ssh').mkdir(exist_ok=True)
        (window.device_folder / 'ssh' / tru_login.KEY_NAME).write_text('made-up', encoding='utf-8')
        dialog = window.open_device(show=False)
        dialog.vars['host'].set('steam-box')
        c.check(dialog.key_hint.winfo_manager() == 'grid' and dialog.target().key.endswith(tru_login.KEY_NAME) and dialog.target().password is None,
                'the key of the installer is there: the window says that no password is needed')
        dialog.close()
        window.prefs = before
        window.to_this()
        c.check(window.prefs['gui_target'] == 'this' and window.prefs['gui_ssh_host'] == '<device address>', 'back to this PC: the device stays known')
        window.to_device()
        c.check(window.prefs['gui_target'] == 'ssh', 'a known device is the target again with one click')
    finally:
        tru_login.connect, T.quickcheck, window.on_quickcheck, _prefs, window.write = saved
        shutil.rmtree(path.parent / 'device_test', ignore_errors=True)
        window.device_folder, tru_login.ssh_folder = folder, ssh_folder
        window.apply_settings({key: value for key, value in saved[3].items() if key in GUI_DEFAULTS})
        window.prefs, window.quick, window.place = saved[3], None, None


def _loader_checks(window: SetupWindow, base: dict, code: str, c: Checks) -> None:
    """ModLoader missing on the device: one line, the install gets --modloader; with "never download" the player has to;
    there: no line"""
    kept = (window.quick, window.prefs)
    seen = []
    for loader, offline in (('rad_bink', False), ('no_asi', True), ('found', False)):
        window.prefs = dict(kept[1], gui_offline=offline)
        window.quick = dict(kept[0], places=dict(places=[dict(path=kept[0]['game_dir'], modloader=loader)]))
        show(window, sample_report(base))
        row = next(r for r in window.tools.rows if r['code'] == 'loader')
        seen.append((row['state'], visible(window.widgets['tool_tick_loader']), '--modloader' in window.install_args(),
                     '--modloader' in window.remote_args()))
    window.quick, window.prefs = kept
    show(window, sample_report(base))
    c.check(seen == [('missing', True, True, True), ('manual', False, False, False), ('here', False, True, True)], '%s: ModLoader missing on the '
            'device: a tick and the option, by hand when downloads are off, no tick when it is there (%s)' % (code, seen))


def _update_checks(window: SetupWindow, code: str, c: Checks) -> None:
    """the update link: not there without news, what the click says with and without a release page; the ModLoader download is named
    with its size before an install, not when the file is there already"""
    tr, link = window.tr, window.widgets['update']
    saved = messagebox.showinfo, messagebox.askyesno, webbrowser.open, L.cached
    said: list[str] = []
    news = dict(installer='0.9.1', have='0.9.0', extras=[dict(id='x', title='Extra X', have='1.0', new='1.1')], page=U.HOST + 'a/b',
                asked=True)
    try:
        messagebox.showinfo = lambda _title, text, **_kw: said.append(text)
        messagebox.askyesno = lambda _title, text, **_kw: said.append(text) or True
        webbrowser.open = lambda url: said.append(url)
        window.show_update(U.check() if not U.load(U.DATA / 'installer_version.json')['feed'] else dict(news, installer='', extras=[]))
        none = link.winfo_manager()
        window.show_update(dict(news, page=''))
        shown = str(link.cget('text')), link.winfo_manager()
        window.on_update()
        window.show_update(news)
        window.on_update()
        L.cached = lambda: False
        asks = window.fetch_question(window.loader_rows())
        L.cached = lambda: True
        silent = window.fetch_question(window.loader_rows())
    finally:
        messagebox.showinfo, messagebox.askyesno, webbrowser.open, L.cached = saved
        window.show_update(None)
    c.check(none == '' and shown == (tr.get('Gui.Update.Link'), 'pack') and link.winfo_manager() == '',
            '%s: update link only with news (%s)' % (code, shown))
    c.check(len(said) == 3 and '0.9.1' in said[0] and 'Extra X' in said[0] and
            said[2] == news['page'], '%s: what is newer; the page opens only for a real release (%s)' % (code, said))
    c.check('ModLoader 1.2' in asks and window.number(1.3) in asks and silent == '', '%s: the ModLoader download is named before the '
            'install (%s)' % (code, asks.strip()))
    _fetch_checks(window, code, c)
    _library_checks(window, code, c)
    _tools_checks(window, code, c)


def _library_checks(window: SetupWindow, code: str, c: Checks) -> None:
    """the tick for the native library: only while none is here and a release has one; on = get and the fast estimate, off = skip
    and the slow one; not with "never download" or numpy chosen; on a device that builds itself the file for the device"""
    kept, hw = (window.report, window.prefs, window.quick, window.way.get(), window.library.get()), window.hw
    row = tru_tools.row('trufast', 'v1', 194000, 'github.com/made-up')
    base = sample_report(S.check(discover=False))
    slow = dict(base, environment=dict(base['environment'], native=dict(base['environment']['native'], native=False, runs='numpy')))
    tick = window.widgets['tool_tick_native']
    real = tru_native.release_row

    def state(report: dict, **prefs: object) -> tuple[bool, list[str]]:
        """(is the tick shown, what --native-library gets)"""
        window.prefs = dict(gui_values({}), **prefs)
        show(window, report)
        args = window.install_args() if window.prefs['gui_target'] != 'ssh' else window.remote_args()
        return visible(tick), args[args.index('--native-library') + 1:][:1] if '--native-library' in args else []
    try:
        window.library.set(True)
        window.hw = SAMPLE_HW
        c.check(state(dict(slow, library=None)) == (False, []) and state(base) == (False, []), '%s: library: no release, or it is here: no tick' % code)
        c.check(state(dict(slow, library=row)) == (True, ['get']) and window.number(0.194) in str(tick.cget('text')) and
                row['source'] in str(tick.cget('text')), '%s: library: the tick with size and source (%r)' % (code, tick.cget('text')))
        window.estimate = window.estimate_now()
        fast, words = window.estimate['seconds'], window.target_lines()[1]
        window.library.set(False)
        window.on_library()
        c.check(state(dict(slow, library=row)) == (True, ['skip']) and window.estimate_now()['seconds'] > fast and window.target_lines()[1] != words,
                '%s: library: the tick off: skip, a longer estimate' % code)
        window.library.set(True)
        c.check(state(dict(slow, library=row), gui_offline=True) == (False, []) and state(dict(slow, library=row), gui_conversion='numpy') == (False, []),
                '%s: library: never download, or numpy chosen: no tick' % code)
        tru_native.release_row = lambda key=None: dict(row, version=key)
        window.way.set('device')
        there = (HERE.parent / 'tools' / 'native' / tru_native.FILES[DEVICE_PLATFORM]).is_file()
        c.check(state(base, **SAMPLE_DEVICE) == ((False, []) if there else (True, ['get'])), '%s: library: the device builds: its own file' % code)
    finally:
        tru_native.release_row = real
        window.report, window.prefs, window.quick, window.hw = kept[0], kept[1], kept[2], hw
        window.way.set(kept[3])
        window.library.set(kept[4])
        show(window, window.report)


def flush_calls(window: SetupWindow) -> None:
    """the queued actions now (the self test has no main loop); the other lines stay queued"""
    kept = []
    while not window.lines.empty():
        item = window.lines.get()
        if isinstance(item, tuple) and item[0] == 'call':
            item[1]()
        else:
            kept.append(item)
    for item in kept:
        window.lines.put(item)


def _tools_checks(window: SetupWindow, code: str, c: Checks) -> None:
    """the section Tools: everything there = one line; missing = a tick, size and source each and "Install now"; a tick off counts for
    the install and the status; "never download": where to get them; the click fetches the ticked ones only, one that fails
    does not stop the others; a device: no button for what goes onto it (downloads and threads replaced)"""
    tr, widgets, box = window.tr, window.widgets, window.tools
    kept = (window.report, window.prefs, window.quick, window.way.get(), S.tru_find.modloader_state, tru_tools_box.fetch, window.run_async,
            window.game_closed, window.write, {name: tick.get() for name, tick in window.tool_ticks.items()})
    rows = [tru_tools.tool_row(tru_tools.FFMPEG_WINDOWS), tru_tools.tool_row(tru_tools.STEAMLESS_WINDOWS)]
    library = tru_tools.row('trufast', 'v1', 194000, 'github.com/made-up')
    base = sample_report(S.check(discover=False))
    base['environment']['ffmpeg'] = dict(path='ffmpeg', version='ffmpeg version 9.0.2-essentials_build', xma=True)
    empty = json.loads(json.dumps(base))
    empty['environment']['ffmpeg'] = dict(path=None, version='', xma=False)
    empty['environment']['native'].update(native=False, runs='numpy')
    empty['stages']['exe_way'].update(kind='steamless')
    empty.update(fetch=rows, library=library)
    ticks = [widgets['tool_tick_' + name] for name in tru_tools_box.CODES]
    button = widgets['tools_button']
    loader = ['found']
    lines: list[str] = []
    fetched: list[str] = []

    def one_fails(name: str, _game: str, say: Callable[[str], None]) -> None:
        """the replaced download"""
        fetched.append(name)
        say('Downloading x 1: 1 of 2 MB')
        if name == 'ffmpeg':
            raise tru_tools.Problem('made-up reason')

    def at_once(work: Callable, _what: str, _button: str | None = None) -> bool:
        """the replaced thread"""
        lines.append(work()())
        flush_calls(window)
        return True
    try:
        S.tru_find.modloader_state = lambda _game: (loader[0] == 'found', loader[0])
        window.prefs = gui_values({})
        for tick in window.tool_ticks.values():
            tick.set(True)
        show(window, base)
        line = str(widgets['tools_line'].cget('text'))
        c.check(visible(widgets['tools_line']) and 'ffmpeg 9.0.2' in line and tr.get('Gui.Tools.Unneeded', 'Steamless') in line and 'ModLoader' in line
                and tr.get('Gui.Tools.native') in line and not any(map(visible, ticks + [button])), '%s: tools: all there, one line (%s)' % (code, line))
        loader[0] = 'rad_bink'
        show(window, empty)
        texts = [str(tick.cget('text')) for tick in ticks]
        size = window.number(sum(r['size'] for r in rows + [library] + ([] if L.cached() else [tru_tools.loader_row()])) / 1e6)
        c.check(all(map(visible, ticks)) and visible(button) and not button.instate(['disabled']) and not visible(widgets['tools_here']) and
                widgets['tools_line'].cget('text') == tr.get('Gui.Tools.Head', 4, size) and
                rows[0]['source'] in texts[0] and window.number(rows[0]['size'] / 1e6) in texts[0] and '3.1.0.5' in texts[1] and
                'github.com/made-up' in texts[2] and 'ModLoader 1.2' in texts[3], '%s: tools: all missing, a tick with size and source each %s' % (code, texts))
        args = window.install_args()
        c.check('--fetch-tools' in args and '--modloader' in args and args[args.index('--native-library') + 1] == 'get' and
                window.status_state()[0] == 'ready', '%s: tools: ticked, the install fetches them' % code)
        for name, words in (('ffmpeg', 'ffmpeg'), ('steamless', 'Steamless')):
            window.tool_ticks[name].set(False)
            box.on_tick(name)
            state = window.status_state()
            c.check(state[0] == 'not_ready' and words in state[1] and state[2] == (name == 'steamless') and '--fetch-tools' not in window.install_args() and
                    widgets['install'].instate(['disabled']) and window.prefs['gui_tools_off'] == name, '%s: tools: %s off: NOT READY says so (%s)' % (code, name, state[1]))
            window.tool_ticks[name].set(True)
            box.on_tick(name)
        show(window, dict(base, fetch=rows[:1], environment=dict(base['environment'], ffmpeg=empty['environment']['ffmpeg'])))
        there = str(widgets['tools_here'].cget('text'))
        c.check(visible(widgets['tools_here']) and tr.get('Gui.Tools.native') in there and 'ffmpeg' not in there and [visible(t) for t in ticks] == [True, False, False, True],
                '%s: tools: two missing with a tick, under them what is there already (%s)' % (code, there))
        window.tool_ticks['ffmpeg'].set(False)
        box.on_tick('ffmpeg')
        c.check(ticks[0].cget('text') == tr.get('Gui.Tools.Not', 'ffmpeg %s' % rows[0]['version'], window.number(rows[0]['size'] / 1e6), rows[0]['source']),
                '%s: tools: a tick off says that it is not downloaded (%s)' % (code, ticks[0].cget('text')))
        window.tool_ticks['ffmpeg'].set(True)
        box.on_tick('ffmpeg')
        show(window, empty)
        window.tool_ticks['loader'].set(False)
        box.on_tick('loader')
        c.check(window.status_state()[:2] == ('ready', tr.get('Gui.Tools.OffLoader')) and '--modloader' not in window.install_args() and
                box.picked() == ['ffmpeg', 'steamless', 'native'], '%s: tools: ModLoader off: the install works, the status warns' % code)
        window.tool_ticks['loader'].set(True)
        box.on_tick('loader')
        tru_tools_box.fetch, window.run_async, window.game_closed, window.write = one_fails, at_once, lambda: True, lines.append
        box.install()
        note = str(widgets['tool_note_ffmpeg'].cget('text'))
        c.check(fetched == ['ffmpeg', 'steamless', 'native', 'loader'] and lines[-1] == tr.get('Gui.Tools.FailedEnd', 'ffmpeg') and window.pending_check,
                '%s: tools: Install now takes every ticked one, a failure stops none (%s)' % (code, lines[-1]))
        window.refresh()
        note = str(widgets['tool_note_ffmpeg'].cget('text'))
        c.check(note == tr.get('Gui.Tools.Failed', 'made-up reason'), '%s: tools: the reason stands under the tool (%s)' % (code, note))
        for tick in window.tool_ticks.values():
            tick.set(False)
        window.refresh()
        c.check(button.instate(['disabled']), '%s: tools: nothing ticked: the button is grey' % code)
        for tick in window.tool_ticks.values():
            tick.set(True)
        box.errors = {}
        window.prefs = gui_values(dict(gui_offline=True))
        show(window, dict(empty, fetch=[]))
        hint = str(widgets['tool_text_ffmpeg'].cget('text'))
        c.check(not any(map(visible, ticks + [button])) and 'github.com' in hint + tru_tools_box.FFMPEG_PAGE and
                S.tru_find.MODLOADER_URL in str(widgets['tool_text_loader'].cget('text')), '%s: tools: never download: where to get them (%s)' % (code, hint))
        window.prefs = dict(gui_values({}), **SAMPLE_DEVICE)
        window.quick = dict(sample_quick(), places=dict(places=[dict(path=sample_quick()['game_dir'], modloader='rad_bink')]))
        window.way.set('pc_copy')
        show(window, base)
        c.check(visible(ticks[3]) and not visible(button) and tr.get('Gui.Tools.OnDevice') in str(widgets['tool_note_loader'].cget('text')),
                '%s: tools: a device: ModLoader comes with the install, no button' % code)
        window.way.set('device')
        show(window, base)
        c.check([r['remote'] for r in box.rows] == [True, False, True, True] and not visible(button), '%s: tools: the device builds: nothing for '
                'this PC' % code)
        show(window, empty)
        note = str(widgets['tool_note_steamless'].cget('text'))
        named = [r['name'] for r in window.tool_rows_missing('device')]
        c.check(visible(ticks[1]) and tr.get('Gui.Tools.ForDevice') in note and visible(button) and box.picked() == ['steamless'] and
                'Steamless' in named and window.tool_flags('device') == ['--fetch-tools'], '%s: tools: the device builds, the Steam tru.exe of '
                'this PC is locked: Steamless for this PC, named in the question (%s, %s)' % (code, note, named))
        window.tool_ticks['steamless'].set(False)
        window.refresh()
        c.check(widgets['install'].instate(['disabled']) and window.status_state()[2], '%s: tools: the device builds, without Steamless: Install '
                'off, only the DLC files offered' % code)
        window.tool_ticks['steamless'].set(True)
        window.quick = dict(sample_quick(), places=dict(places=[dict(path=sample_quick()['game_dir'], exes=S.accepted_originals()[:1])]))
        show(window, empty)
        c.check(not visible(ticks[1]) and 'Steamless' not in [r['name'] for r in window.tool_rows_missing('device')], '%s: tools: the device '
                'has an unlocked tru.exe: no Steamless' % code)
        c.check(not window.missing_for(code), '%s: tools: missing keys %s' % (code, window.missing_for(code)))
    finally:
        S.tru_find.modloader_state, tru_tools_box.fetch, window.run_async, window.game_closed, window.write = kept[4:9]
        window.report, window.prefs, window.quick = kept[:3]
        window.way.set(kept[3])
        window.pending_check, box.errors = False, {}
        for name, on in kept[9].items():
            window.tool_ticks[name].set(on)
        show(window, window.report)


def _fetch_checks(window: SetupWindow, code: str, c: Checks) -> None:
    """tools the install downloads: READY with one short line, one question with a line for each, --fetch-tools; without
    "ask before every download" no lines but the option; "never download": neither; a device that builds itself: its ffmpeg"""
    kept, tr = (window.report, window.prefs, window.quick, window.way.get()), window.tr
    rows = [tru_tools.tool_row(tru_tools.FFMPEG_WINDOWS), tru_tools.tool_row(tru_tools.STEAMLESS_WINDOWS)]
    base = sample_report(S.check(discover=False))
    base['environment']['ffmpeg'] = dict(path=None, version='', xma=False)
    try:
        window.prefs = gui_values({})
        c.check('--fetch-tools' in window.check_options()['more'], '%s: the check knows that tools may be downloaded' % code)
        for shown in (rows[:1], rows):
            show(window, dict(base, fetch=shown))
            reason = str(window.widgets['status_reason'].cget('text'))
            size = window.number(sum(r['size'] for r in shown) / 1e6)
            c.check(window.status_state()[0] == 'ready' and size in reason and all(r['name'] in reason for r in shown) and
                    len(reason.splitlines()) == STATUS_LINES and '--fetch-tools' in window.install_args(),
                    '%s: a tool that is downloaded: READY, one line (%r)' % (code, reason))
        asked = window.fetch_question(window.tool_rows_missing('')).strip().splitlines()
        c.check(len(asked) == 3 and all(r['version'] in line and r['source'] in line for r, line in zip(rows, asked[1:])),
                '%s: one question, a line for each tool (%s)' % (code, asked))
        c.check((tr.get('Tool.Ffmpeg'), tr.get('State.fetch')) in [row[:2] for row in window.tool_rows(window.report)],
                '%s: the log says that ffmpeg is downloaded' % code)
        window.prefs = dict(window.prefs, gui_ask_download=False)
        c.check(window.fetch_question(rows) == '' and '--fetch-tools' in window.install_args(), '%s: "ask" off: no question, '
                'downloaded' % code)
        window.prefs = dict(window.prefs, gui_ask_download=True, gui_offline=True)
        c.check(not window.tool_rows_missing('') and '--fetch-tools' not in window.install_args() + window.check_options()['more'] +
                window.remote_args(), '%s: "never download": not even with the option' % code)
        window.prefs = dict(gui_values({}), **SAMPLE_DEVICE)
        show(window, dict(base, fetch=rows[:1]))
        fits = [bool(window.tool_flags('device'))]
        window.quick = dict(sample_quick(), info=dict(same=dict(ffmpeg=dict(found=True, xma1=True))))
        c.check(fits + [bool(window.tool_flags('device'))] == [True, False] and '--fetch-tools' in window.tool_flags(''),
                '%s: a device that builds itself: its own ffmpeg counts' % code)
        window.prefs = gui_values({})
        show(window, dict(base, fetch=[]))
        c.check('--fetch-tools' not in window.install_args(), '%s: nothing missing: no download option' % code)
    finally:
        window.report, window.prefs, window.quick = kept[:3]
        window.way.set(kept[3])
        show(window, window.report)


def _drive_checks(window: SetupWindow, code: str, c: Checks) -> None:
    """the speed test in the window: network with large / small files, both drives, one drive for both, a drive that
    holds the copy up, one not measured, an older QuickCheck without the test"""
    tr, kept = window.tr, window.quick
    dot = ',' if code in S.DECIMAL_COMMA else '.'
    c.check(tr.get('Gui.Dev.QuickShare', '80', '100') in window.quick_text(), '%s: copy speed also in the unit of the connection '
            '(%s)' % (code, window.quick_text()))
    window.quick = dict(kept, network=dict(pc=dict(error='x'), device=kept['network']['device']))
    c.check(tr.get('Gui.Dev.QuickMbit', '80') in window.quick_text(), '%s: connection not known: only Mbit/s (%s)' % (
        code, window.quick_text()))
    window.quick = kept
    rows = window.table_rows()
    c.check([row['cells'] for row in rows] == [['11%s5' % dot, '10%s5' % dot, '', ''], ['1900', '400', '2800', window.size(50000)],
                                               ['85%s2' % dot, '60%s5' % dot, '85%s1' % dot, '882 GB']] and
            [row['slow'] for row in rows] == [True, False, False] and rows[2]['name'] == tr.get('Gui.Drive.Name.card'),
            '%s: table: network, both drives, the network marked (%s)' % (code, rows))
    beside = dict(kept, places=dict(places=[dict(path=kept['game_dir'], upload_beside=True)]))
    way, seen = window.way.get(), {}
    for choice in ('device', 'pc_copy'):
        window.quick = beside
        window.way.set(choice)
        seen[choice] = [row['name'] for row in window.table_rows()][1:]
    window.way.set(way)
    card, inside = tr.get('Gui.Drive.Name.card'), tr.get('Gui.Drive.Name.internal')
    c.check(seen == dict(device=[inside, card], pc_copy=[card]), '%s: the work folder shows only for a way that uses it (%s)' % (
        code, seen))
    slow = dict(kept, drives=[kept['drives'][0], dict(kept['drives'][1], write_mb_s=6.0)])
    slow['network'] = dict(kept['network'], verdict=N.verdict(kept['network']['pc'], kept['network']['device'], 11.0, 10.0,
                                                              slow['drives']))
    window.quick = slow
    c.check(slow['network']['verdict']['code'] == 'game_drive' and [row['slow'] for row in window.table_rows()][-1] and
            window.held_text() == tr.get('Gui.Net.game_drive'), '%s: speed test: a slow drive holds it up (%s)' % (
                code, window.held_text()))
    first = kept['drives'][1]
    window.quick = dict(kept, drives=[first, dict(first, same_as=first['path'])])
    shared = window.table_rows()
    window.quick = dict(kept, drives=[dict(path='x', error='PermissionError: no')])
    failed = window.table_rows()
    window.quick = {key: value for key, value in kept.items() if key not in ('drives', 'raw')}
    old = window.table_rows()
    window.quick = kept
    c.check(len(shared) == 2 and failed[1]['cells'][:3] == ['-'] * 3 and len(old) == 1 and old[0]['cells'][0] == '11%s0' % dot,
            '%s: speed test: one drive for both, not measured, an older QuickCheck' % code)


def _device_install_checks(window: SetupWindow, base: dict, c: Checks) -> None:
    """Install over ssh: pc_copy gets the window's options without its folders, device gets no paths of this PC;
    the result lands in the window and in result.json of the run folder (the device functions replaced: no ssh)"""
    calls: list[tuple[str, tuple, dict]] = []
    saved = (T.pc_copy_run, T.device_run, messagebox.askyesno)
    folder = Path(tempfile.mkdtemp(prefix='trudlc_gui_device_'))

    def fake(name: str) -> Callable[..., dict]:
        """a stand-in of a device function: records the call, answers like a finished run"""
        def run(*args: object, **kw: object) -> dict:
            calls.append((name, args, kw))
            kw['log']('[5/5] finish on the device ...')
            return dict(ok=True, steps=[dict(step='check', rc=0)], check=dict(record_build='B2', record_ok=3,
                                                                                record_files=3))
        return run
    try:
        T.pc_copy_run, T.device_run = fake('pc_copy'), fake('device')
        messagebox.askyesno = lambda *a, **k: True
        window.run_async = lambda work, *_a, **_kw: (work(), True)[1]
        window.device_work = lambda target: folder
        window.on_check = lambda *_a: None             # no check of the made-up folders after the run
        window.prefs = dict(gui_values({}), **SAMPLE_DEVICE, gui_ffmpeg='ffmpeg.exe')
        window.game.set('g')
        window.dlc.set('d')
        show(window, sample_report(base))
        window.way.set('pc_copy')
        window.on_install()
        window.drain()
        window.root.update()
        name, args, kw = calls[-1] if calls else ('', (), {})
        more = args[4] if len(args) > 4 else []
        c.check(name == 'pc_copy' and '--game' not in more and '--kit' not in more and '--ffmpeg' in more,
                'Install over ssh, this PC builds: the options without the three folders (%s)' % more)
        c.check(window.device_result is not None and window.device_result['ok'] and (folder / 'result.json').is_file()
                and window.steps is not None and window.steps.ok, 'Install over ssh: result in the window and in result.json')
        window.way.set('device')
        window.tu.set('else/TitleUpdate.000')
        window.prefs['gui_exe_source'] = 'else/own.exe'
        window.on_install()
        window.drain()
        window.root.update()
        name, args, kw = calls[-1] if calls else ('', (), {})
        c.check((kw.get('pc_tu'), kw.get('pc_exe')) == (Path('else/TitleUpdate.000'), Path('else/own.exe')),
                'Install over ssh, the device builds: the title update field and the exe of the settings go with it (%s)' % kw)
        more = args[5] if len(args) > 5 else ['?']
        c.check(name == 'device' and not any(a in more for a in ('--game', '--dlc', '--kit', '--ffmpeg', '--no-credits')),
                'Install over ssh, the device builds: no paths of this PC in its options (%s)' % more)
    finally:
        T.pc_copy_run, T.device_run, messagebox.askyesno = saved
        del window.run_async, window.device_work, window.on_check
        window.recheck = False
        shutil.rmtree(folder, ignore_errors=True)
        window.forget_run()
        window.game.set('')
        window.dlc.set('')
        window.tu.set('')


def _height_checks(window: SetupWindow, base: dict, c: Checks) -> None:
    """the content never changes the size of the window: check, steps, Show more, target, language, design; the lowest
    size still shows status, steps and buttons; the scroll bar shows when the sections need it"""
    root = window.root
    hidden = root.state() == 'withdrawn'
    if hidden:                                         # laid out for real, but not to be seen
        root.attributes('-alpha', 0.0)
        root.deiconify()
    root.update()
    sizes: dict[str, tuple[int, ...]] = {}
    rooms: dict[bool, dict[str, int]] = {}

    def note(name: str) -> None:
        """the size of the window, where the buttons are and the room of the sections now; no section is squeezed"""
        root.update()
        low = [key for key, box in window.widgets.items() if key.startswith('sec_') and box.winfo_ismapped() and
               box.winfo_height() < box.winfo_reqheight()]
        body, room = window.widgets['body'], window.widgets['scroll'].winfo_height()
        c.check(not low and (body.winfo_reqheight() > room) == bool(window.widgets['scrollbar'].winfo_ismapped()),
                '%s: squeezed %s, sections %d px in %d px, scroll bar %d' % (
                    name, low, body.winfo_reqheight(), room, window.widgets['scrollbar'].winfo_ismapped()))
        row = window.widgets['button_row']
        sizes[name] = (root.winfo_width(), root.winfo_height(), row.winfo_rooty() - root.winfo_rooty())
        rooms.setdefault(visible(window.widgets['steps']), {})[name] = room
    try:
        for prefs, kind in ((gui_values({}), 'this'), (dict(gui_values({}), **SAMPLE_DEVICE), 'pc_copy')):
            window.prefs, window.more, window.steps = prefs, False, None
            show(window, sample_report(base))
            note(kind)
            window.checking = True
            window.refresh()
            note(kind + ' check')
            c.check(window.widgets['cover'].winfo_ismapped() == 1, '%s: the cover lies over the sections during a check' % kind)
            window.checking = False
            window.refresh()
            root.update()
            c.check(not window.widgets['cover'].winfo_ismapped(), '%s: the cover is gone after the check' % kind)
            window.steps = played(kind, until=350)[0]
            show(window, sample_report(base))
            note(kind + ' install')
            window.more = True
            show(window, sample_report(base))
            note(kind + ' more')
            need, room = window.widgets['body'].winfo_reqheight(), window.widgets['scroll'].winfo_height()
            c.check((need > room) == bool(window.widgets['scrollbar'].winfo_ismapped()),
                    '%s: sections %d px in %d px: the scroll bar when they need it' % (kind, need, room))
        for code in S.LANGUAGES:
            window.set_language(code)
            note('language ' + code)
        window.set_theme('light')
        note('design')
        window.set_theme('dark')
        print('  window size and place of the buttons over %d states: %s; room of the sections without / with the steps: %s / %s' % (
            len(sizes), sorted(set(sizes.values())), set(rooms[False].values()), set(rooms[True].values())))
        c.check(all(len(set(found.values())) == 1 for found in rooms.values()), 'the room of the sections changes only with the steps: %s' % rooms)
        c.check(len(set(sizes.values())) == 1, 'the content moved the window or its buttons: %s' % sizes)
        c.check(root.winfo_height() + FRAME_HEIGHT <= MAX_HEIGHT or root.winfo_height() == root.winfo_screenheight(),
                'the window opens %d px high' % root.winfo_height())      # SteamOS game mode: every window fills the screen
        old = root.geometry()
        for width, height in (MIN_SIZE, (1100, 760)):
            root.geometry('%dx%d' % (width, height))
            root.update()
            row, scroll = window.widgets['button_row'], window.widgets['scroll']
            bottom = row.winfo_rooty() - root.winfo_rooty() + row.winfo_height()
            c.check(bottom <= root.winfo_height() and scroll.winfo_height() > 60 and
                    row.winfo_width() > root.winfo_width() - 40, '%d x %d: buttons at the bottom over the whole width, '
                    'sections %d px high (buttons end at %d)' % (width, height, scroll.winfo_height(), bottom))
        language, title = window.lang, window.widgets['title']
        for width in (MIN_SIZE[0], START_WIDTH, 1400):
            root.geometry('%dx%d' % (width, MIN_SIZE[1]))
            for code in window.tr.available():
                window.set_language(code)
                root.update()
                c.check(title.winfo_width() >= title.winfo_reqwidth() and
                        title.cget('text') in (window.tr.get('Gui.Title'), GAME_NAME)[:1 if width == 1400 else 2],
                        '%d px, %s: the title is whole: %r, %d of %d px' % (
                            width, code, title.cget('text'), title.winfo_width(), title.winfo_reqwidth()))
        window.set_language(language)
        root.geometry(old)
        root.update()
    finally:
        if hidden:
            root.withdraw()
            root.attributes('-alpha', 1.0)
        window.set_language('en')
        window.prefs, window.more, window.steps, window.checking = gui_values({}), False, None, False
        window.refresh()


def _lang_file_checks(c: Checks) -> None:
    """every window text (Gui.*) of the English file is in every other language file, with the same placeholders"""
    english = S.Texts('en').english.get('texts', {})
    for code in S.LANGUAGES[1:]:
        table = S.Texts(code).table.get('texts', {})
        missing = sorted(k for k in english if k.startswith('Gui.') and k not in table)
        c.check(not missing, '%s: Gui keys missing in the language file: %s' % (code, missing))
        other = sorted(k for k in english if k.startswith('Gui.') and k in table and
                       sorted(re.findall(r'\{\d\}', english[k])) != sorted(re.findall(r'\{\d\}', table[k])))
        c.check(not other, '%s: other placeholders than English: %s' % (code, other))


def _credits_checks(window: SetupWindow, base: dict, c: Checks) -> None:
    """credits: ticked on every system and way, no flag; the tick off: --no-credits; no Xbox movies: the warning colour; movies
    already there: nothing to make"""
    ready = sample_report(base)
    box, tick, line = (window.widgets['credits_' + name] for name in ('box', 'tick', 'text'))

    def state() -> tuple:
        """(state, ticked, can be clicked, style of the section, flags for this PC, flags for the device)"""
        return (window.credits_state(), bool(window.credits.get()), not tick.instate(['disabled']), str(box.cget('style')),
                [a for a in window.install_args() if 'credits' in a], [a for a in window.remote_args() if 'credits' in a])
    for system in ('nt', 'posix'):
        window.os_name = system
        show(window, ready)
        c.check(state() == ('make', True, True, 'TLabelframe', [], []) and window.makes_credits() and line.cget('style') == 'Ok.TLabel',
                'credits on %s: ticked, no flag needed: %s' % (system, state()))
    window.os_name = 'nt'
    window.credits.set(False)
    window.refresh()
    c.check(state() == ('make', False, True, 'TLabelframe', ['--no-credits'], ['--no-credits']) and window.left_out_steps() == ('credits',),
            'credits: the tick off: %s' % (state(),))
    without = sample_report(base)
    for name in CREDIT_SOURCES:
        without['dlc']['files'][name] = dict(path=None, size=None, md5=None, state='missing')
    show(window, without)
    c.check(state()[:4] == ('no_wmv', True, True, 'Warn.TLabelframe') and not window.makes_credits() and
            line.cget('text') == window.tr.get('Gui.Credits.no_wmv'), 'credits without the Xbox movies: %s' % (state(),))
    show(window, ready, credits_in_game=True)
    c.check(state()[:4] == ('present', True, False, 'TLabelframe') and not window.makes_credits(), 'credits already in the game: they stay: %s' % (state(),))
    window.prefs = dict(gui_values({}), **SAMPLE_DEVICE)
    for way in ('device', 'pc_copy'):
        window.way.set(way)
        show(window, ready, credits_in_game=True)
        c.check(state()[:3] == ('make', True, True), 'credits for a device, %s: made (the game folder of this PC does not count): %s' % (way, state()))
    window.quick = dict(sample_quick(), game_credits=True)
    window.refresh()
    c.check(window.credits_state() == 'present', 'credits already on the device (QuickCheck)')
    late = {}                                          # the main game's credits stand in on the device
    for way, device_dlc, wmv in (('pc_copy', '', []), ('device', '/xbox', []), ('device', '/xbox', ['credits_DLC1.wmv'])):
        window.prefs = dict(gui_values({}), **dict(SAMPLE_DEVICE, gui_device_dlc=device_dlc))
        window.way.set(way)
        window.quick = dict(sample_quick(), game_credits=True, installed=dict(stand_in=['1', '2'], device_wmv=wmv))
        for case, report in (('with', ready), ('without', without)):
            show(window, report)
            late[way, bool(wmv), case] = window.credits_state(), '--no-credits' in window.copy_args()
    c.check(late == {('pc_copy', False, 'with'): ('make', False), ('pc_copy', False, 'without'): ('present', True),
                     ('device', False, 'with'): ('present', True), ('device', False, 'without'): ('present', True),
                     ('device', True, 'with'): ('make', False), ('device', True, 'without'): ('make', False)},
            'a stand-in on the device gives way to a .wmv that is there now: %s' % late)
    with tempfile.TemporaryDirectory(prefix='trudlc_credits_') as name:
        movies = Path(name, 'Movies')
        movies.mkdir()
        for film in ('credits.bik', 'credits_DLC1.bik', 'credits_DLC2.bik'):
            (movies / film).write_bytes(b'BIKi main game')
        stand_in = credits_whole(name, ready), credits_whole(name, without)
        for film in ('credits_DLC1.bik', 'credits_DLC2.bik'):
            (movies / film).write_bytes(b'BIKi own')
        c.check(stand_in == (False, True) and credits_whole(name, ready), 'the same in the game folder of this PC: %s' % (stand_in,))
    for way in ('this', 'pc_copy', 'device'):          # the command and the list of steps say the same
        window.prefs = gui_values({}) if way == 'this' else dict(gui_values({}), **SAMPLE_DEVICE)
        window.way.set('' if way == 'this' else way)
        for case in ('make', 'present', 'no_wmv', 'off'):
            window.quick = None if way == 'this' else dict(sample_quick(), game_credits=case == 'present')
            show(window, without if case == 'no_wmv' else ready, credits_in_game=way == 'this' and case == 'present')
            window.credits.set(case != 'off')
            window.refresh()
            args = window.install_args() if way == 'this' else window.copy_args() if way == 'pc_copy' else window.remote_args()
            off = [a for a in args if a == '--no-credits']
            listed = 'credits' in [step['code'] for step in window.planned_steps().steps]
            c.check(len(off) == (case == 'off' or (way, case) == ('pc_copy', 'present')) and listed == (case == 'make'),
                    'credits, %s, %s: command %s, step in the list %s' % (way, case, off or 'makes what is missing', listed))
    window.credits.set(True)
    window.prefs, window.quick = gui_values({}), None
    window.way.set('')
    show(window, None)
    c.check(window.credits_state() == 'unknown' and not visible(line), 'credits before the check')


def _status_checks(window: SetupWindow, base: dict, c: Checks) -> None:
    """status READY with minutes, READY AFTER SETUP with the launcher advice, NOT READY with the first problem"""
    show(window, sample_report(base))
    with_credits = window.credits.get()
    times = {}
    for ticked in (True, False):                       # the end credits count when they are ticked
        window.credits.set(ticked)
        window.refresh()
        times[ticked] = R.clock(window.estimate['seconds'] + (P.CREDITS_S if ticked else 0))
        c.check(times[ticked] in window.widgets['status_reason'].cget('text') and times[ticked] in
                window.widgets['target'].cget('text'), 'READY, end credits %s: about %s in status and target: %s' % (
                    ticked, times[ticked], window.widgets['status_reason'].cget('text')))
    window.credits.set(with_credits)
    show(window, sample_report(base, 'after_setup'))
    c.check(window.widgets['status'].cget('text') == window.tr.get('Gui.Status.after_setup')
            and 'install.sh gui' in window.widgets['status_reason'].cget('text'), 'READY AFTER SETUP')
    window.prefs = dict(window.prefs, gui_jobs=4, gui_conversion='numpy')
    show(window, sample_report(base))
    detail = window.widgets['target_detail'].cget('text')
    c.check(window.estimate['workers'] == 4 and window.tr.get('Gui.Enc.Set', 'numpy') in detail,
            'settings: 4 processes and numpy in the estimate (%s)' % detail)
    own = os.environ.get('TRU_NO_NATIVE')
    env = window.child_env()
    c.check(env is not None and env.get('TRU_NO_NATIVE') == '1', 'numpy: TRU_NO_NATIVE=1 for the install process only')
    c.check(os.environ.get('TRU_NO_NATIVE') == own, 'the window keeps its own environment')
    args = window.install_args()
    c.check(args[args.index('--jobs') + 1] == '4', 'settings: --jobs 4 (%s)' % args)
    window.prefs = dict(window.prefs, gui_jobs=0, gui_conversion='auto', gui_reinstall=True)
    args = window.install_args()
    c.check('--reinstall' in args and '--jobs' not in args and window.child_env() is None, 'expert flags in the install (%s)' % args)
    window.prefs = gui_values({})
    for code in S.LANGUAGES:
        window.set_language(code)
        show(window, sample_report(base, 'restored'))
        tr = window.tr
        reason = window.widgets['status_reason'].cget('text')
        c.check(window.widgets['status'].cget('text') == tr.get('Gui.Status.reinstall'),
                '%s: Steam put files back: status "%s"' % (code, tr.get('Gui.Status.reinstall')))
        c.check(reason.startswith(tr.get('Setup.Problem.steam_restored', 'tru.exe, binkw32.dll'))
                and window.widgets['install'].cget('text') == tr.get('Gui.Reinstall')
                and not window.widgets['install'].instate(['disabled']) and '--reinstall' in window.install_args(),
                '%s: Steam put files back: reason, "%s" on, --reinstall (%s)' % (code, tr.get('Gui.Reinstall'), reason))
    for code in S.LANGUAGES:
        window.set_language(code)
        moved = sample_report(base)
        moved['notes'] = [S.asdict(S._finding('prefix_two', '/new/pfx', '/old/pfx', 5, 0))]
        show(window, moved)
        warning = window.widgets.get('prefix_warning')
        c.check(visible(warning) and '/old/pfx' in warning.cget('text') and 'DirectX' in warning.cget('text'),
                '%s: two prefixes: warning under the game' % code)
    window.set_language('en')
    show(window, sample_report(base))
    c.check(not visible(window.widgets['prefix_warning']), 'one prefix: no warning')
    c.check(window.widgets['install'].cget('text') == window.tr.get('Gui.Install') and '--reinstall' not in
            window.install_args(), 'no --reinstall without a reason')
    window.speech['ES'].set(False)
    c.check(window.speech_flags() == ['--languages', 'EN,FR,DE,IT'], 'languages: four of five')
    for code in SPEECH:
        window.speech[code].set(False)
    c.check(window.speech_flags() == ['--no-languages'], 'languages: none -> --no-languages')
    for code in SPEECH:
        window.speech[code].set(True)
    c.check(window.speech_flags() == [], 'languages: all five -> the default')


def _no_exe_checks(window: SetupWindow, base: dict, c: Checks) -> None:
    """the tick box "only the DLC files": off at start, --no-exe in Check and Install; the way-out button ticks it"""
    window.game.set('g')
    window.dlc.set('d')
    c.check(not (window.no_exe.get() or window.check_options()['no_exe'] or '--no-exe' in window.install_args()),
            'tick box "only the DLC files" is on at start')
    window.no_exe.set(True)
    c.check(window.check_options()['no_exe'] and '--no-exe' in window.install_args(),
            'ticked: no --no-exe in Check / Install: %s %s' % (window.check_options(), window.install_args()))
    no_way = sample_report(base, 'no_way')
    row = next((r for r in window.stage_rows(dict(no_way, no_exe=True)) if r[0] == window.tr.get('Gui.Stage.ExeWay')), None)
    c.check(row is not None and row[3] == 'warn', 'exe-way row with --no-exe and no way: %s (expected warn)' % (row,))
    window.no_exe.set(False)
    show(window, no_way)
    calls: list[bool] = []
    window.on_check = lambda *_a: calls.append(window.no_exe.get())      # no thread in the self test
    window.widgets['fix_no_exe'].invoke()
    c.check(calls == [True], 'button "Install DLC files only": ticks --no-exe and checks again (%s)' % calls)
    del window.on_check
    window.no_exe.set(False)
    _exe_text_checks(window, base, c)


def _exe_text_checks(window: SetupWindow, base: dict, c: Checks) -> None:
    """every message without a way to the kit's tru.exe in the window's plain words (no md5, no command line switch),
    the GOG one without Steamless; the Steamless output of the default options is no warning; the check gets the exe
    settings the install gets"""
    md5s = ['%032x' % (0xabc000 + number) for number in range(7)]
    window_codes = [code for code in S._installer().EXE_MESSAGES if code != 'build_failed']   # that one ends an install
    for lang in S.LANGUAGES:
        tr = S.Texts(lang)
        texts = {}
        for code in window_codes:
            args = {'exe_source': ['X.exe'], 'unpacked_bad': ['X.exe', md5s[0], 'tru.exe']}.get(code, md5s)
            part = dict(key='Setup.ExeMsg.' + code, args=args, text='m')
            texts[code] = window_finding(S.asdict(S._finding('exe_no_way', 'm', parts=[part])), tr)
        bad = [code for code, text in texts.items() if not tr.has('Gui.ExeMsg.' + code) or 'MD5' in text or '--' in text
               or (code not in ('steam_named', 'steam_named_clang') and any(value in text for value in md5s))]
        c.check(not bad, '%s: exe messages of the window with md5 / switches or without own words: %s' % (lang, bad))
        c.check('Steamless' not in texts['other_gog'] and 'GOG' in texts['other_gog'] and 'github.com/atom0s/Steamless' in texts[
            'steam'], '%s: GOG without a Steamless hint, Steam names the program: %s' % (lang, texts['other_gog']))
    default_output = sample_report(base)
    default_output['stages']['exe'].update(kind='steamless_norealign', md5='2d3d469ffad728a7e03efe0c33f2c274')
    row = next(r for r in window.stage_rows(default_output) if r[0] == window.tr.get('Gui.Stage.Exe'))
    c.check(row[3] == 'ok', 'the Steamless output of the default options is no warning: %s' % (row,))
    saved = dict(window.prefs)
    try:
        window.prefs.update(gui_exe_source='u.exe', gui_clang='cl', gui_dlc1_only=True, gui_no_exe_migrate=True)
        more = window.check_options()['more']
        c.check(more == ['--exe-source', 'u.exe', '--clang', 'cl', '--dlc1-only', '--no-exe-migrate', '--fetch-tools'],
                'the check gets the exe settings of the install: %s' % more)
    finally:
        window.prefs.update(saved)
    c.check(window.check_options()['more'] == ['--fetch-tools'], 'no exe setting: only the download option for the check')


def _settings_dialog_checks(window: SetupWindow, path: Path, c: Checks) -> None:
    """the dialog with every tab; OK writes the gui_ keys into the given file only, Cancel writes nothing"""
    show(window, None)
    dialog = window.open_settings(show=False)
    tabs = [dialog.notebook.tab(t, 'text') for t in dialog.notebook.tabs()]
    c.check(tabs == [window.tr.get('Gui.Tab.' + n) for n in TABS], 'settings tabs %s' % tabs)
    places = dict(dialog.places())
    c.check(places['settings'] == str(path) and places['logs'] == str(run_log.log_dir()), 'settings: locations %s' % places)
    before = path.read_text(encoding='utf-8')
    dialog.top.destroy()
    c.check(path.read_text(encoding='utf-8') == before, 'settings: Cancel writes nothing')
    dialog = window.open_settings(show=False)
    dialog.vars['gui_theme_shown'].set(window.tr.get('Gui.Set.Theme.light'))
    dialog.vars['gui_language_shown'].set('Deutsch')
    dialog.vars['gui_jobs_shown'].set('6')
    dialog.vars['gui_conversion_shown'].set(window.tr.get('Gui.Set.EncNumpy'))
    dialog.vars['gui_offline'].set(True)
    ok = dialog.ok()
    written = json.loads(path.read_text(encoding='utf-8'))
    c.check(ok and written.get('gui_theme') == 'light' and written.get('gui_language') == 'de'
            and written.get('gui_jobs') == 6 and written.get('gui_conversion') == 'numpy'
            and written.get('gui_offline') is True, 'settings OK: gui_ keys written (%s)' % written)
    c.check(written.get('game_dir') == '/path/to/game' and written.get('out_dir') == 'out'
            and written.get('_comment', '').startswith('selftest'), 'settings OK: other keys stay')
    c.check(window.theme == 'light' and window.lang == 'de', 'settings OK: theme and language used at once')
    dialog = window.open_settings(show=False)
    dialog.vars['gui_jobs_shown'].set('many')
    c.check(dialog.values()[0] is None, 'settings: a wrong process count is refused')
    dialog.top.destroy()
    dialog = window.open_settings(show=False)
    tr = window.tr
    dialog.check_connection()
    c.check(dialog.connection.get() == tr.get('Gui.Dev.NeedAllow'), 'Devices: Check connection without the tick: '
            'no ssh, it says so')
    dialog.vars['gui_ssh_allow'].set(True)
    dialog.check_connection()
    c.check(dialog.connection.get() == tr.get('Gui.Dev.NeedHost'), 'Devices: Check connection without a host')
    dialog.vars['gui_target_shown'].set(tr.get('Gui.Dev.Ssh'))
    dialog.vars['gui_ssh_host'].set('<device address>')
    dialog.vars['gui_ssh_user'].set('deck')
    dialog.vars['gui_ssh_key'].set('id_device')
    dialog.vars['gui_ssh_port'].set('70000')
    c.check(dialog.values()[0] is None, 'Devices: a wrong port is refused')
    dialog.vars['gui_ssh_port'].set('')
    dialog.vars['gui_build_place_shown'].set(tr.get('Gui.Where.pc_copy'))
    ok = dialog.ok()
    written = json.loads(path.read_text(encoding='utf-8'))
    c.check(ok and written.get('gui_target') == 'ssh' and written.get('gui_ssh_host') == '<device address>' and
            written.get('gui_ssh_key') == 'id_device' and written.get('gui_ssh_port') == 0 and
            written.get('gui_ssh_allow') is True and written.get('gui_build_place') == 'pc_copy' and
            not any('pass' in key for key in written), 'Devices OK: gui_ keys written, the key file as a path, no '
            'password key (%s)' % sorted(k for k in written if k.startswith('gui_ssh')))
    window.prefs = gui_values({})
    switch(window, 'en', 'dark')


def _no_rebuild_checks(window: SetupWindow, base: dict, c: Checks) -> None:
    """the window is built once: a check, a folder choice, Show more, a QuickCheck, the language (DE -> EN -> IT -> DE)
    and the design (dark -> light -> dark) change it in place (the check and the device replaced: no thread, no ssh)"""
    status = window.widgets['status']
    saved = (S.check, filedialog.askdirectory, T.quickcheck)
    folder = Path(tempfile.mkdtemp(prefix='trudlc_gui_inplace_'))
    counts: dict[str, int] = {}

    def measure(name: str, action: Callable[[], object]) -> None:
        """full builds during one action"""
        before = window.builds
        action()
        window.drain()
        window.root.update()
        counts[name] = window.builds - before
    try:
        S.check = lambda **_kw: sample_report(base)
        filedialog.askdirectory = lambda **_kw: str(folder)
        T.quickcheck = lambda *_a, **_kw: sample_quick()
        window.run_async = lambda work, *_a, **_kw: (work(), True)[1]
        window.device_work = lambda _target: folder
        measure('check', window.on_check)
        measure('folder choice', window.choose_dlc)
        measure('Show more', lambda: (window.toggle_more(), window.toggle_more()))
        window.prefs = dict(gui_values({}), **SAMPLE_DEVICE)
        measure('QuickCheck', window.on_quickcheck)
        measure('language', lambda: [window.set_language(code) for code in ('de', 'en', 'fr', 'de')])
        measure('design', lambda: [window.set_theme(theme) for theme in ('dark', 'light', 'dark')])
    finally:
        S.check, filedialog.askdirectory, T.quickcheck = saved
        del window.run_async, window.device_work
        shutil.rmtree(folder, ignore_errors=True)
        window.prefs = gui_values({})
        window.quick = window.place = window.device_result = None
        window.dlc.set('')
    print('  full builds of the window per action: %s; all in all %d (the one at the start)' % (counts, window.builds))
    c.check(set(counts.values()) == {0} and window.builds == 1, 'a full build after the start: %s, all in all %d' % (
        counts, window.builds))
    c.check(window.widgets['status'] is status and window.alive(status), 'the status line is still the same widget')
    switch(window, 'en', 'dark')


def wait_for(window: SetupWindow, done: Callable[[], bool], seconds: float = 10.0) -> bool:
    """let the window work (its queue, its timers) until done() or the time is up"""
    end = time.monotonic() + seconds
    while not done() and time.monotonic() < end:
        window.drain()
        window.root.update()
        time.sleep(0.02)
    return done()


def _feedback_checks(window: SetupWindow, base: dict, c: Checks) -> None:
    """a click shows at once that it hit: the pressed button says it runs, the run buttons are grey, the line above
    the buttons counts the seconds; a check asked for during the run starts after it without a box; another run
    asked for gets a box that says what runs and what happened to the click; the end is shown highlighted"""
    gate = threading.Event()
    boxes: list[tuple] = []
    saved = (messagebox.showinfo, S.check)
    try:
        messagebox.showinfo = lambda *a, **_kw: boxes.append(a)
        S.check = lambda **_kw: sample_report(base)
        window.more = True
        show(window, sample_report(base))
        tr = window.tr
        started = window.run_async(lambda: (gate.wait(10), None)[1], 'verify', 'btn_verify')
        line = window.widgets['activity'].cget('text')
        grey = [n for n in ('install', 'btn_check', 'btn_restore', 'btn_extras', 'btn_verify')
                if window.widgets[n].instate(['disabled'])]
        c.check(started and window.widgets['btn_verify'].cget('text') == tr.get('Gui.Act.Button', tr.get('Verify')) and
                len(grey) == 5 and tr.get('Gui.Act.What.verify') in line and
                str(window.widgets['activity'].cget('style')) == 'Busy.TLabel',
                'click: the pressed button runs, the run buttons grey (%s), the line says what runs: %s' % (grey, line))
        window.on_check()                              # a folder chosen during the run: noted, no box
        c.check(window.pending_check and not boxes and tr.get('Gui.Act.Queued') in window.widgets['activity'].cget('text'),
                'a check during a run: noted for after it, no box (%s)' % boxes)
        refused = window.run_async(lambda: None, 'restore', 'btn_restore')
        text = boxes[0][1] if boxes else ''
        c.check(not refused and len(boxes) == 1 and tr.get('Gui.Act.What.verify') in text and
                tr.get('Gui.Act.What.restore') in text, 'another run during a run: a box with what runs and what '
                'happened to the click: %r' % text)
        gate.set()
        ended = wait_for(window, lambda: not window.busy and not window.pending_check and
                         (window.activity or {}).get('what') == 'check')
        line = window.widgets['activity'].cget('text')
        c.check(ended and window.report is not None and tr.get('Gui.Status.ready') in line and
                str(window.widgets['activity'].cget('style')) == 'Flash.TLabel',
                'the noted check ran after the first run; its end highlighted with the result: %s' % line)
        c.check(not window.widgets['btn_verify'].instate(['disabled']) and
                window.widgets['btn_verify'].cget('text') == tr.get('Verify'), 'after the run: the buttons free again')
        window.activity['until'] = 0
        window.refresh_activity()
        c.check(str(window.widgets['activity'].cget('style')) == 'Muted.TLabel', 'the highlight ends by itself')
    finally:
        messagebox.showinfo, S.check = saved
        window.more = False
        window.refresh()


def _install_flow_checks(window: SetupWindow, base: dict, c: Checks) -> None:
    """a click on Install through the real run thread and queue (only the programs replaced by their sample lines): the
    steps, the message, the check afterwards and the status, for an install that gets through and one that stops"""
    boxes: list[tuple] = []
    calls: list[str] = []
    codes = {'--check-inputs': 0, '--verify': 0, 'install': 0}
    saved = (messagebox.askyesno, messagebox.showwarning, S.check)
    after = ['ready']

    def program(command: list[str], _env: dict | None = None) -> int:
        """install_dlc.py: its lines into the log, its exit code"""
        name = next((flag for flag in ('--check-inputs', '--verify') if flag in command), 'install')
        calls.append(name)
        window.nothing = name == '--check-inputs' and after[0] == 'same'       # what run_command reads in its output
        if name == 'install':
            window.write('  ModLoader: ModLoader.asi installed (v1.2)')
        for _at, line in (BUILD_LINES + CREDITS_LINES + (FINAL_LINE,) if name == 'install' and not codes[name] else ()):
            window.write(line)
        if codes[name]:
            window.write("  PermissionError: [WinError 5] Access is denied: 'tru.exe'")
        elif name == 'install':
            after[0] = 'installed'
        return codes[name]
    try:
        messagebox.askyesno = lambda *_a, **_kw: True
        messagebox.showwarning = lambda *a, **_kw: boxes.append(a)
        S.check = lambda **_kw: sample_report(base, 'installed' if after[0] == 'same' else after[0])
        window.os_name = 'nt'
        with tempfile.TemporaryDirectory() as folder:
            says = Path(folder) / 'says.py'
            for text, known in (('Inputs OK (566 files to build)', False), (S._installer().NOTHING_TO_DO, True)):
                says.write_text('print("Build B1: %s.")\n' % text, encoding='utf-8')
                window.nothing = False
                window.run_command([sys.executable, '-I', str(says)])
                c.check(window.nothing == known, 'the window reads whether an install has something to do: %s' % text)
        window.run_command, window.game_closed = program, lambda: True
        window.game.set(SAMPLE_GAME)
        window.dlc.set(SAMPLE_DLC)
        for failing in ('install', None, 'same'):      # 'same': the build is there already
            codes['install'] = 1 if failing == 'install' else 0
            calls.clear()
            after[0] = 'same' if failing == 'same' else after[0]
            window.message, window.box.shown = None, False
            show(window, sample_report(base))
            window.widgets['install'].invoke()
            grey = window.widgets['install'].instate(['disabled'])
            level = window.status_state()[0]
            done = wait_for(window, lambda: not window.busy and not window.recheck and window.message is not None and
                            (window.activity or {}).get('what') == 'check')
            states = [row['state'] for row in window.steps.rows()] if window.steps else []
            status = window.widgets['status'].cget('text')
            if failing == 'same':
                head = window.message_texts(window.message)[0]
                c.check(done and calls == ['--check-inputs'] and window.message['ok'] and head == window.tr.get('Gui.Msg.install.same') and
                        states[0] == R.DONE and set(states[1:]) == {R.SKIPPED} and window.installed is None and
                        status == window.tr.get('Gui.Status.installed'),
                        'the same build again: the check ends the run, nothing to do: %s %s %s %s' % (calls, states, head, status))
            elif failing:
                c.check(done and calls == ['--check-inputs', 'install'] and window.message['code'] == 'access' and
                        window.message['step'] == 'prepare' and status == window.tr.get('Gui.Status.failed'),
                        'Install that stops: no verify, the reason, the status after the check: %s %s %s' % (
                            calls, window.message, status))
            else:
                c.check(done and grey and level == 'installing' and calls == ['--check-inputs', 'install', '--verify'] and
                        set(states) == {R.DONE} and window.box.shown and window.message['ok'] and
                        status == window.tr.get('Gui.Status.installed') and not boxes,
                        'Install through the run thread: every step done, message, INSTALLED after the check: %s %s %s %s' % (
                            calls, states, status, boxes))
            window.box.hide()
    finally:
        messagebox.askyesno, messagebox.showwarning, S.check = saved
        del window.run_command, window.game_closed
        window.forget_run()
        window.game.set('')
        window.dlc.set('')
        window.refresh()


def _tu_checks(window: SetupWindow, base: dict, find_tu: Callable[..., dict], c: Checks) -> None:
    """the title update near the DLC folder: found by a check (a sibling folder two levels down), taken only with the
    right size / md5 (a file with other bytes in the parent is named), passed to the check, shown under the DLC line,
    remembered as gui_tu; a remembered file that is gone: searched again (stand-in reference, stand-in folders)"""
    tmp = Path(tempfile.mkdtemp(prefix='trudlc_gui_tu_'))
    good = b'title update stand-in'
    (tmp / 'probe').write_bytes(good)
    reference = (len(good), S.md5_file(tmp / 'probe'))
    dlc = tmp / 'downloads' / 'TRU DLC'
    dlc.mkdir(parents=True)
    found = tmp / 'downloads' / 'Title Update' / 'disc'
    found.mkdir(parents=True)
    (found / 'TitleUpdate.000').write_bytes(good)
    (tmp / 'downloads' / 'titleupdate.000').write_bytes(b'other bytes')
    lines: list[str] = []
    asked: list[object] = []
    saved = (S.check, S.find_title_update, window.settings_path, window.prefs)
    try:
        S.check = lambda **kw: (asked.append(kw.get('tu')), sample_report(base))[1]
        S.find_title_update = lambda folder, reference_=None: find_tu(folder, reference)
        window.settings_path = tmp / SETTINGS_NAME
        window.prefs = gui_values({})
        window.write = lambda line: (lines.append(line), window.lines.put(line))
        window.run_async = lambda work, *_a, **_kw: (work(), True)[1]
        window.dlc.set(str(dlc))
        window.tu.set('')
        window.on_check()
        window.drain()
        window.root.update()
        path = str(found / 'TitleUpdate.000')
        tr = window.tr
        stored = gui_values(read_settings(window.settings_path)[0])['gui_tu']
        c.check(window.tu.get() == path and asked == [path] and stored == path and window.prefs['gui_tu'] == path,
                'TU two levels down in a sibling found, passed to the check, remembered (%s, check got %s, file %s)' % (
                    window.tu.get(), asked, stored))
        c.check(tr.get('Gui.Tu.Found', path) in lines and
                tr.get('Gui.Tu.Rejected', str(tmp / 'downloads' / 'titleupdate.000'), 'size') in lines,
                'log: the find and the file with other bytes (%s)' % [ln for ln in lines if 'itle' in ln])
        label = window.widgets['dlc_tu']
        c.check(visible(label) and path in str(label.cget('text')), 'the DLC section shows the file: %r' % label.cget('text'))
        asked.clear()
        lines.clear()
        window.tu.set(str(tmp / 'gone' / 'TitleUpdate.000'))
        window.on_check()
        window.drain()
        c.check(window.tu.get() == path and asked == [path] and
                tr.get('Gui.Tu.Gone', str(tmp / 'gone' / 'TitleUpdate.000')) in lines,
                'a remembered TU that is gone: named, found again (%s)' % asked)
        asked.clear()
        lines.clear()
        window.on_check()
        window.drain()
        c.check(asked == [path] and tr.get('Gui.Tu.Found', path) not in lines and
                tr.get('Gui.Tu.None', str(dlc)) not in lines,
                'a remembered TU that is there: used as it is, no search (%s)' % asked)
    finally:
        S.check, S.find_title_update, window.settings_path, window.prefs = saved
        del window.write, window.run_async
        window.tu.set('')
        window.dlc.set('')
        window.refresh()
        shutil.rmtree(tmp, ignore_errors=True)


def _browse_log_checks(window: SetupWindow, c: Checks) -> None:
    """one log line per folder / file dialog: the field, the folder it opened in, chosen or cancelled"""
    lines: list[str] = []
    saved = (filedialog.askdirectory, filedialog.askopenfilename)
    answers = iter(['', 'chosen-folder'])
    var = tk.StringVar(master=window.root, value='')
    try:
        window.write = lambda line: (lines.append(line), window.lines.put(line))
        filedialog.askopenfilename = lambda **_kw: ''
        filedialog.askdirectory = lambda **_kw: next(answers)
        tr = window.tr
        window.browse(var, 'file', what='gui_ffmpeg')
        window.browse(var, 'folder', what='dlc')
        window.browse(var, 'folder', what='dlc')
        home = str(Path.home())
        want = [tr.get('Gui.Browse.File', 'gui_ffmpeg', str(Path(home).parent), tr.get('Gui.Browse.Cancelled')),
                tr.get('Gui.Browse.Folder', tr.get('Gui.Browse.What.dlc'), home, tr.get('Gui.Browse.Cancelled')),
                tr.get('Gui.Browse.Folder', tr.get('Gui.Browse.What.dlc'), home,
                       tr.get('Gui.Browse.Chosen', 'chosen-folder'))]
        c.check(lines == want and var.get() == 'chosen-folder',
                'one log line per dialog, cancelled or chosen: %s' % lines)
    finally:
        filedialog.askdirectory, filedialog.askopenfilename = saved
        del window.write
        window.drain()


def _language_switch_checks(window: SetupWindow, c: Checks) -> None:
    """from language to language with Show more and an open settings dialog: every bound text in the new language, no text
    of the old language left anywhere in the window"""
    window.more = True
    window.refresh()
    dialog = window.open_settings(show=False)
    english = S.Texts('en').english.get('texts', {})
    plain = [key for key, text in english.items() if '{' not in text]
    for code in ('de', 'en', 'it', 'fr', 'es', 'de'):
        old_tr, new_tr = window.tr, S.Texts(code)
        window.set_language(code)
        wrong, changed = [], 0
        for widget, option, key, args in window.keyed:
            want = new_tr.get(key, *args)
            if str(widget.cget(option)) != want:
                wrong.append('%s=%r' % (key, str(widget.cget(option))))
            elif want != old_tr.get(key, *args):
                changed += 1
        stale = ({old_tr.get(k) for k in plain} - {new_tr.get(k) for k in plain}) & set(texts_of(window.root))
        theme = dialog.vars['gui_theme'].get()
        c.check(not wrong and (old_tr.code == code or changed), '%s -> %s: %d bound texts, %d changed, wrong: %s' % (
            old_tr.code, code, len(window.keyed), changed, wrong[:5]))
        c.check(not stale, '%s -> %s: texts of the old language still shown: %s' % (old_tr.code, code, sorted(stale)[:5]))
        c.check(dialog.vars['gui_theme_shown'].get() == new_tr.get('Gui.Set.Theme.' + theme) and
                dialog.top.title() == new_tr.get('Gui.SettingsTitle'),
                '%s: the open settings dialog follows (choice and title)' % code)
    dialog.top.destroy()
    window.more = False
    window.set_language('en')


def _language_box_checks(window: SetupWindow, path: Path, c: Checks) -> None:
    """one button for the language in the header, whatever their number; its list with flag and name of each, the current one
    ticked; keys and clicks; a run and the settings file stay as they are; the place of the list at the edges of a screen"""
    head = window.widgets['title'].master
    parts = [w for frame in head.winfo_children() if frame.winfo_children() for w in frame.winfo_children()]
    c.check(len(parts) == 2, 'the header has the language button and Settings beside the title, not one part per language: %s' % parts)
    box = getattr(window, 'languages', None)
    if box is None:
        return
    names = [S.Texts(code).meta('name') for code in S.LANGUAGES]
    c.check(box.codes == list(S.LANGUAGES) and [str(row[2].cget('text')).strip() for row in box.rows] == names,
            'the list: every language in its own words: %s' % box.names)
    c.check(all(str(row[2].cget('image')) == str(box.flags[code]) for code, row in zip(box.codes, box.rows)), 'the list: a flag on every line')
    saved, kept, steps = path.read_bytes(), (window.busy, window.steps, window.run), played('this', until=350)[0]
    window.busy, window.steps, window.run = True, steps, dict(what='install', button='install', start=time.monotonic())
    runs = steps.running()
    ticks = lambda: [str(row[1].cget('text')) for row in box.rows]     # noqa: E731
    select = PALETTES[window.theme]['select']
    for number, code in enumerate(box.codes):
        box.open()
        box.on_key('Home')
        for _step in range(number):
            box.on_key('Down')
        lit = [str(row[0].cget('background')) == select for row in box.rows]
        box.on_key('Return' if number % 2 else 'space')
        c.check(window.lang == code and not box.opened and lit == [n == number for n in range(len(names))], '%s: chosen with the keys, its '
                'line was the marked one: %s, %s' % (code, window.lang, lit))
        c.check(ticks() == [TICK if n == number else '' for n in range(len(names))] and str(box.flags[code]) in str(box.button.cget('image')),
                '%s: its flag on the button, its tick in the list: %s' % (code, ticks()))
        c.check(box.tip_text.cget('text') == '%s: %s' % (window.tr.get('Gui.Language'), names[number]), '%s: the tip names it: %s' % (
            code, box.tip_text.cget('text')))
    c.check(window.busy and window.steps is steps and steps.running() == runs and steps.ok is None, 'a run goes on while the language '
            'changes: %s, %s, %s' % (runs, steps.running(), steps.ok))
    window.busy, window.steps, window.run = kept
    c.check(path.read_bytes() == saved, 'the button switches this session, the settings file stays as it is')
    box.open()
    box.on_key('Home')
    box.on_key('Up')
    last = box.chosen
    box.on_key('d')
    c.check((last, box.chosen, box.opened) == (len(names) - 1, box.codes.index('de'), True), 'the list: Up from the first line, a first letter')
    before = window.lang
    box.on_key('Escape')
    c.check(not box.opened and window.lang == before, 'the list: Esc closes it and changes nothing')
    box.button.invoke()
    opened = box.opened
    box.button.invoke()
    c.check(opened and not box.opened, 'the button opens and closes the list')
    box.open()
    box.choose(box.codes.index('it'))
    c.check(window.lang == 'it' and not box.opened and all('<ButtonRelease-1>' in part.bind() for row in box.rows for part in row),
            'the list: a click on a line, wherever it is: %s' % window.lang)
    c.check({'<Key-Return>', '<Key-Down>', '<Key-KP_Enter>'} <= set(box.button.bind()) and str(box.button.cget('takefocus')) != '0' and
            {'<Key>', '<FocusOut>'} <= set(box.top.bind()), 'keys: the button is in the Tab order and opens with Enter and Down: %s %s' % (
                box.button.bind(), box.top.bind()))
    place, size, area = tru_language_box.place_list, (150, 140), (1920, 0, 3840, 1040)          # a second screen on the right
    spots = {'room below': ((2000, 100, 50, 28), (2000, 128)), 'at the right edge': ((3780, 100, 50, 28), (3690, 128)),
             'at the bottom': ((2000, 1000, 50, 28), (2000, 860)), 'in the corner': ((3800, 1010, 50, 28), (3690, 870)),
             'half outside on the left': ((1900, 100, 50, 28), (1920, 128))}
    for where, (button, wanted) in spots.items():
        c.check(place(button, size, area) == wanted, 'the list %s: %s instead of %s' % (where, place(button, size, area), wanted))
    c.check(place((0, 40, 50, 28), size, (0, 0, 800, 160)) == (0, 20), 'the list on a screen too low for it above and below: inside it')
    colours = {code: tru_language_box.flag_colours(S.Texts(code).table['flag'], 30, 20) for code in box.codes}
    points = [colours['fr'][10][0], colours['fr'][0][29], colours['es'][10][15], colours['en'][10][3], colours['en'][2][15], colours['en'][1][8]]
    c.check(points == ['#002395', '#ED2939', '#F1BF00', '#c8102e', '#c8102e', '#012169'], 'the flags: colours at some points: %s' % points)
    window.set_language('en')


def _theme_switch_checks(window: SetupWindow, c: Checks) -> None:
    """dark -> light -> dark: ttk styles and the plain tk widgets (log, scroll area, window) in the new colours"""
    window.more = True
    window.refresh()
    for theme in ('dark', 'light', 'dark'):
        window.set_theme(theme)
        p = PALETTES[theme]
        got = (str(window.style.lookup('TLabel', 'background')), str(window.log.cget('bg')),
               str(window.widgets['scroll'].cget('background')), str(window.root.cget('background')))
        c.check(got == (p['bg'], p['field'], p['bg'], p['bg']), 'design %s in place: label, log, scroll area, window '
                '%s' % (theme, got))
        field = str(window.style.lookup('TEntry', 'fieldbackground', ('readonly',)))
        c.check(field == p['field'], 'design %s: a read-only field has the colour of the others (%s)' % (theme, field))
    window.more = False
    window.refresh()


def switch(window: SetupWindow, code: str, theme: str) -> None:
    """language and design of the window, set in place as the flags and the settings do"""
    window.set_language(code)
    window.set_theme(theme)


def _shots(window: SetupWindow, base: dict, folder: Path, c: Checks) -> None:
    """one PNG per state: every language x dark / light x main / more / settings, then credits and status variants"""
    window.root.attributes('-topmost', True)
    ready, no_way = sample_report(base), sample_report(base, 'no_way')
    window.os_name = 'nt'
    for code in S.LANGUAGES:
        for theme in ('dark', 'light'):
            window.more = False
            switch(window, code, theme)
            show(window, ready)
            _shot(window.root, folder / ('%s_%s_main.png' % (code, theme)), c)
            window.toggle_more()
            _shot(window.root, folder / ('%s_%s_more.png' % (code, theme)), c)
            window.more = False
            dialog = window.open_settings(show=True)
            dialog.top.grab_release()
            dialog.top.attributes('-topmost', True)
            _shot(dialog.top, folder / ('%s_%s_settings_general.png' % (code, theme)), c)
            if code == 'de' and theme == 'dark':
                for index, name in enumerate(TABS[1:], start=1):
                    dialog.notebook.select(index)
                    _shot(dialog.top, folder / ('de_dark_settings_%s.png' % name), c)
            dialog.top.destroy()
    switch(window, 'de', 'dark')
    missing = sample_report(base)
    for name in CREDIT_SOURCES:
        missing['dlc']['files'][name] = dict(path=None, size=None, md5=None, state='missing')
    show(window, missing)
    _shot(window.root, folder / 'de_dark_credits_no_wmv.png', c)
    show(window, dict(ready, fetch=[tru_tools.tool_row(tru_tools.FFMPEG_WINDOWS), tru_tools.tool_row(tru_tools.STEAMLESS_WINDOWS)]))
    _shot(window.root, folder / 'de_dark_status_fetch.png', c)
    show(window, ready, credits_in_game=True)
    _shot(window.root, folder / 'de_dark_credits_present.png', c)
    window.tu.set('<downloads>/Title Update/TitleUpdate.000')   # a found title update under the DLC line
    show(window, ready)
    _shot(window.root, folder / 'de_dark_tu_found.png', c)
    window.tu.set('')
    show(window, no_way)
    _shot(window.root, folder / 'de_dark_status_noway.png', c)
    show(window, sample_report(base, 'restored'))
    _shot(window.root, folder / 'de_dark_status_restored.png', c)
    _feedback_shots(window, ready, folder, c)
    _device_shots(window, ready, folder, c)
    _run_shots(window, base, folder, c)


def _run_shots(window: SetupWindow, base: dict, folder: Path, c: Checks) -> None:
    """an install on this PC: its steps while the end credits are built, the message at the end (good and bad, DE and
    EN), the status afterwards; the kit missing"""
    ready, kit = sample_report(base), window.args.kit
    game = '<Steam>/steamapps/common/Tomb Raider Underworld'
    for code, theme in (('de', 'dark'), ('en', 'light')):
        switch(window, code, theme)
        window.steps, clock, _percents = played('this', until=350)
        window.run, window.busy = dict(what='install', button='install', start=time.monotonic() - 350), True
        show(window, ready)
        _shot(window.root, folder / ('%s_%s_steps_running.png' % (code, theme)), c)
        window.run, window.busy = None, False
        window.steps, clock, _percents = played('this')
        clock.at = 573.0
        window.steps.finish(True)
        window.game.set(game)
        window.run_end = 0
        window.message_after('install', 573)
        window.box.top.grab_release()
        window.box.top.attributes('-topmost', True)
        show(window, sample_report(base, 'installed'))
        _shot(window.box.top, folder / ('%s_%s_message_ok.png' % (code, theme)), c)
        window.box.hide()
        _shot(window.root, folder / ('%s_%s_installed.png' % (code, theme)), c)
        window.steps, clock, _percents = played('this', until=130)
        window.steps.finish(False)
        window.run_end, window.run_lines = 1, ["  OSError: [WinError 112] There is not enough space on the disk"]
        window.message_after('install', 131)
        window.box.top.grab_release()
        show(window, ready)
        _shot(window.box.top, folder / ('%s_%s_message_bad.png' % (code, theme)), c)
        window.box.hide()
        _shot(window.root, folder / ('%s_%s_failed.png' % (code, theme)), c)
        window.forget_run()
        window.run_end, window.run_lines = None, []
        window.game.set('')
    switch(window, 'de', 'dark')
    window.args.kit, recipe = None, S.recipe_folder
    S.recipe_folder = lambda chosen=None: str(Path('port') / 'install_plan')
    show(window, ready)
    _shot(window.root, folder / 'de_dark_plan_missing.png', c)
    window.args.kit, S.recipe_folder = kit, recipe
    show(window, ready)


def _feedback_shots(window: SetupWindow, ready: dict, folder: Path, c: Checks) -> None:
    """a run with Show more: pressed button and grey buttons with the seconds above them, a check noted meanwhile;
    then the highlighted end (DE dark, EN light)"""
    saved = S.check
    try:
        S.check = lambda **_kw: ready
        for code, theme in (('de', 'dark'), ('en', 'light')):
            switch(window, code, theme)
            window.more = True
            show(window, ready)
            gate = threading.Event()
            window.run_async(lambda: (gate.wait(10), None)[1], 'verify', 'btn_verify')
            window.on_check()
            wait_for(window, lambda: False, 1.2)
            _shot(window.root, folder / ('%s_%s_running.png' % (code, theme)), c)
            gate.set()
            wait_for(window, lambda: not window.busy and (window.activity or {}).get('what') == 'check')
            _shot(window.root, folder / ('%s_%s_run_done.png' % (code, theme)), c)
    finally:
        S.check = saved
        window.more = False
        switch(window, 'de', 'dark')


def _device_shots(window: SetupWindow, ready: dict, folder: Path, c: Checks) -> None:
    """a device over ssh: not allowed, after a QuickCheck (DE and EN), the result of a run, with Show more (scrolls)"""
    window.prefs = dict(gui_values({}), **dict(SAMPLE_DEVICE, gui_ssh_allow=False))
    show(window, ready)
    _shot(window.root, folder / 'de_dark_device_not_allowed.png', c)
    window.prefs = dict(gui_values({}), **SAMPLE_DEVICE)
    window.quick = sample_quick()
    window.place, window.measured = compute_place(window.quick, SAMPLE_HW, 'pc')
    window.way.set('')
    show(window, ready)
    _shot(window.root, folder / 'de_dark_device.png', c)
    window.device_result = dict(ok=True, steps=[], check=dict(record_build='B1', record_ok=576, record_files=576))
    show(window, ready)
    _shot(window.root, folder / 'de_dark_device_result.png', c)
    switch(window, 'en', 'light')
    show(window, ready)
    _shot(window.root, folder / 'en_light_device_result.png', c)
    switch(window, 'de', 'dark')
    window.device_result = None
    window.steps = played('pc_copy', until=730)[0]     # the copy half way
    window.run, window.busy = dict(what='device', button='install', start=time.monotonic() - 730), True
    show(window, ready)
    _shot(window.root, folder / 'de_dark_device_steps.png', c)
    window.run, window.busy = None, False
    window.more = True
    show(window, ready)
    _shot(window.root, folder / 'de_dark_device_more.png', c)
    rect = window_rect(window.root)
    print('  window on the screen with Show more and the device: %d x %d px (with title bar and frame)' % rect[2:])
    c.check(rect[3] <= MAX_HEIGHT, 'the window with Show more is %d px high on the screen (at most %d)' % (
        rect[3], MAX_HEIGHT))
    window.more = False
    window.steps, clock, _percents = played('pc_copy')
    clock.at = 942.0
    window.steps.finish(True)
    window.device_result = dict(ok=True, game=sample_quick()['game_dir'], steps=[],
                                check=dict(record_build='B1', record_ok=576, record_files=576))
    window.run_host, window.run_end = 'deck@<device address>', 0
    window.message_after('device', 942)
    window.box.top.grab_release()
    window.box.top.attributes('-topmost', True)
    show(window, ready)
    _shot(window.box.top, folder / 'de_dark_device_message_ok.png', c)
    window.box.hide()
    _shot(window.root, folder / 'de_dark_device_installed.png', c)
    window.run_end = None
    window.forget_run()
    window.prefs = gui_values({})
    window.quick = window.place = window.device_result = None


def _shot(widget: 'tk.Misc', path: Path, c: Checks) -> None:
    """one window picture (counted)"""
    error = window_png(widget, path)
    c.check(error is None and path.is_file() and path.stat().st_size > 1000, 'picture %s: %s' % (path.name, error))


def main(argv: list[str] | None = None) -> int:
    """start the window (or say why not)"""
    args = parser().parse_args(argv)
    if tk is None:
        tr = S.Texts(args.lang or S.system_language())
        print(tr.get('Gui.NoTk', TK_ERROR, 'python -I scripts/install_dlc.py --wizard'))
        return 2
    if args.selftest:
        return selftest(args)
    dpi_aware()
    root = tk.Tk()
    root.geometry('+60+%d' % (SCREEN_REST // 4))
    window = SetupWindow(root, args)
    if not args.no_check:
        root.after(300, window.on_check)
        root.after(1500, window.look_for_updates)
    if args.geometry_out or args.shot:                 # screenshot mode: on top, so the rectangle shows this window
        root.attributes('-topmost', True)
    if args.geometry_out:
        def write_rect() -> None:
            """the window rectangle for the screenshot tool"""
            Path(args.geometry_out).write_text('%d %d %d %d\n' % window_rect(root), encoding='utf-8')
        root.after(1500, write_rect)
    if args.shot:
        def take_shot() -> None:
            """the window picture once the check is done (or no check runs)"""
            if window.busy or window.checking:
                root.after(500, take_shot)
                return
            error = window_png(root, Path(args.shot))
            print('window picture: %s' % (error or args.shot))
        root.after(1500, take_shot)
    if args.close_after:
        root.after(int(args.close_after * 1000), root.destroy)
    root.mainloop()
    return 0


if __name__ == '__main__':
    if sys.argv[1:] == [CHECK_WORKER]:                 # no window and no log file of its own
        sys.exit(check_worker())
    sys.exit(run_log.logged_main('tru_setup_gui', main))
