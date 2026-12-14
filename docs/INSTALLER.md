# Installer: one Python installer, thin launchers (proposal)

Status: **proposal for the discussion with #141**, not the player guide yet (that stays `docs/INSTALL.md` until we
decide). Every install step lives in Python, so Windows, Linux and the Steam Deck run the same code; the launchers only
get a Python with the pinned modules and start it.

## Layout

| File | What it is |
|---|---|
| `install.bat` | Windows double-click start: runs `install.ps1`, pauses at the end when started without arguments |
| `install.ps1` | Windows launcher (PowerShell 5.1+): finds or sets up Python, then `scripts/install_dlc.py` |
| `install.sh` | Linux / Steam Deck launcher (POSIX sh): the same |
| `scripts/install_dlc.py` | the installer: check, install, verify, restore, extras (`--help`) |
| `scripts/tru_wizard.py` | guided mode, `install_dlc.py --wizard` (what the launchers start without arguments) |
| `scripts/tru_find.py` | finds the game (Steam / GOG / Heroic, Proton prefix) and checks the setup (ModLoader, exe, ffmpeg + XMA) |
| `scripts/tru_extras.py` | extras backend (`extras/README.md`, section Installer) |
| `scripts/requirements-installer.txt` | the modules, pinned by version and SHA-256 (`tools/installer_pins.py` writes it) |

## Python

The launchers look for a Python 3.12 - 3.14 (Windows: `py -3.13/-3.12/-3.14`, `python` not the Store stub; Linux:
`python3.13`, `python3.12`, `python3.14`, `python3`; `TRU_PYTHON` overrides) that can make a venv. Without one they
download **uv 0.13.10** (SHA-256 pinned in the launcher, checked before use) and let it install a private CPython 3.13
(uv checks its own downloads). The modules go into a private venv (`%LOCALAPPDATA%\trudlcport\venv-<hash>` on Windows,
`~/.local/share/trudlcport/venv-<hash>` on Linux; `TRU_INSTALLER_HOME` overrides), installed with `--require-hashes`
from `scripts/requirements-installer.txt`: no admin rights, nothing system-wide, a changed pin makes a new venv.

Why 3.12+: numpy is pinned to the version the release kit is built with (2.5.5; its texture conversion must give the
bytes the kit checks), and numpy 2.5 has wheels for CPython 3.12 - 3.14 only.

## Guided mode

`install.bat` / `./install.sh` without arguments (or `python -I scripts/install_dlc.py --wizard`):

1. Python and the pinned modules.
2. The game: Steam libraries (`libraryfolders.vdf`; Windows registry and default folder; Linux `~/.local/share/Steam`,
   `~/.steam`, Flatpak, Snap; SD card libraries are in the same file), GOG (Windows registry; Linux Heroic and
   `~/Games`). On Linux the Proton prefix (`steamapps/compatdata/<appid>/pfx`) is shown with the game.
3. What to do: install, check only, verify, add / remove extras, restore (default: verify when a build is installed).
4. The Xbox DLC folder (searched below it for `pack10.000`, `pack11.000`, `pack1.000`, `pack2.000`, `credits_DLC*.wmv`)
   and the kit folder.
5. Checks: ModLoader, the `tru.exe` (Steam original / GOG / Steamless output / port build), free space, ffmpeg with the
   XMA decoders (required when the kit converts audio), RAD Video Tools for `--credits`. Each problem comes with how to
   fix it on this OS (`tru_find.hint()`); nothing is downloaded or installed for the player.
6. Extras: title, description, category, authors, release state; the default ones ticked (60 fps limiter), cheats
   hidden unless `--allow-cheats`.
7. `install_dlc.py --check`, a last question, the install, `install_dlc.py --verify`; how to undo.

Every question has a flag (`--game`, `--dlc`, `--kit`, `--action`, `--extra`, `--no-extra`, `--jobs`, `--credits`,
`--ffmpeg` ...) and `--yes` takes the default answers, so the same wizard runs unattended. A window (Tk when present,
text otherwise) is not built yet: a front end only has to drive these same flags.

## Linux and the Steam Deck

- The game runs under Proton; the installer writes only into the game folder (`mods/`, `tru.exe`, extras files), which
  is the same folder on Linux. ModLoader's `binkw32.dll` proxy should load without a DLL override (Wine has no
  built-in binkw32, so the game folder's DLL is used) - hypothesis, not checked in game yet.
- Steamless (Steam exe) and RAD Video Tools (end credits) are Windows programs: run them under Wine / Mono or on a
  Windows PC once; the GOG exe needs no Steamless.
- ffmpeg: the distribution's package, or a static build on SteamOS (read-only system); pass `--ffmpeg <path>`.
- Extras that set registry values (TruDoF) are refused on Linux for now (the Proton prefix registry is not written).

## Tests

    python -I scripts/tru_extras.py --selftest     extras backend: choose / fetch / SHA-256 / gate / install / verify / remove, data kit
    python -I scripts/tru_find.py --selftest       Steam (two libraries, Proton prefix), Heroic GOG, DLC search, Deck, ffmpeg XMA
    python -I scripts/tru_wizard.py --selftest     end to end: a changed pack stops before writing; install core + default
                                                   extra; verify sees a changed file; extras off / on; restore gives the folder back
