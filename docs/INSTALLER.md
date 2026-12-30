# Installer: one Python installer, thin launchers

How the installer works, for contributors and for players who want every option. The player guide is
[INSTALL.md](INSTALL.md). Every install step lives in Python, so Windows, Linux and the Steam Deck run the same code; the
launchers only get a Python with the pinned modules and start it.

## Layout

| File | What it is |
|---|---|
| `install.bat` | Windows double-click start: runs `install.ps1`, pauses at the end when started without arguments |
| `install.ps1` | Windows launcher (PowerShell 5.1+): finds or sets up Python, then `scripts/install_dlc.py` |
| `install.sh` | Linux / Steam Deck / macOS launcher (POSIX sh): the same |
| `scripts/install_dlc.py` | the installer: check, install, verify, restore, extras (`--help`) |
| `scripts/tru_wizard.py` | guided mode, `install_dlc.py --wizard` (what the launchers start without arguments) |
| `scripts/tru_find.py` | finds the game (Steam / GOG / Heroic, Proton prefix) and checks the setup (ModLoader, exe, ffmpeg + XMA) |
| `scripts/tru_setup.py` | setup check, read only: game (incl. SD cards), exe stage, install record, running game, DLC, extras; text or JSON |
| `scripts/tru_setup_gui.py`, `scripts/tru_language_box.py`, `scripts/tru_device_dialog.py`, `scripts/tru_tools_box.py`, `scripts/tru_run_steps.py` | the window (Tk): small main window with status, steps and "Show more", settings window with tabs (stored as `gui_` keys in `trudlc.settings.json`), English / German / Italian / French / Spanish, light / dark / like the system; the steps read from the lines the programs print |
| `scripts/lang/tru_setup.<code>.json` | texts of the check and the window, one file per language (English is the reference) |
| `scripts/tru_archives.py` | archives (`.zip`, `.7z`, `.rar`, `.tar`) the Xbox files may lie in: what is in one, the bytes of one file (section "Archives") |
| `scripts/tru_packages.py`, `scripts/tru_stfs.py` | the Xbox 360 packages: finds them, checks them, takes the needed files out (section "Xbox packages"); the reader of the package format |
| `scripts/tru_extras.py` | extras backend (`extras/README.md`, section Installer) |
| `scripts/tru_platform.py` | has the game run once on this device, what hardware is it, how long would a build take, is it faster to build on the PC and copy; export and import of a finished build with md5 |
| `scripts/tru_remote.py`, `scripts/tru_recv.py`, `scripts/tru_net.py`, `scripts/tru_login.py` | a device over ssh: QuickCheck, copy with md5 and resume, install there; the part that runs on the device; both ends of the connection |
| `scripts/tru_awake.py` | the device stays awake during a build |
| `scripts/tru_proton_reg.py` | registry values of the extras in the Proton prefix of the game (Linux, Steam Deck, Steam Machine) |
| `scripts/tru_modloader.py` | `--modloader`: ModLoader v1.2 into a game folder that has none (given file, cache or download, SHA-256 checked; the game's own `binkw32.dll` is renamed, not lost) |
| `scripts/tru_tools.py` | `--fetch-tools`: a missing ffmpeg / Steamless as a fixed release, SHA-256 checked, into `build/tools`; unlocks a copy of the Steam `tru.exe` (section "Missing tools") |
| `scripts/tru_update.py` | is there a newer installer or extra? Reads the feed named in `docs/data/installer_version.json` (empty = no check) and compares it with `docs/data/extras_manifest.json` (written by `tools/extras_manifest.py`); installs nothing |
| `scripts/tru_native.py` | the ready-made native library of a release: status, download, pins (section Native library) |
| `docs/data/native_library.json` | its pins: release, file per platform, size, SHA-256 |
| `scripts/requirements-installer.txt` | the modules, pinned by version and SHA-256 (`tools/installer_pins.py` writes it) |
| `docs/data/exe_hash_list_known.tsv` | exes the chain list does not have (Steamless without `--realign`, kit exes, test exes), with source |

The first word after the launcher picks the front end: `install.bat gui` / `./install.sh gui` opens the window, `install.bat check` / `./install.sh check` runs the setup check (on Linux and macOS with any Python 3.8+, no venv, no modules), `build-copy` builds for
another machine; anything else goes to `install_dlc.py` as before.

## Build plan instead of a kit (`docs/data/install_plan/`)

When the repository has a build plan, the installer needs no kit: without `--kit` it uses the plan. Without a plan nothing changes, the
kit is used as before. The plan belongs to one build and is made from the kit of that build with one script; the one in
the repository is of `B364_wavenumbers` with exe stage 65 (id `4c7dcb99`).

| Part | What an entry means |
|---|---|
| `plan.json` | name of the build, `tru.exe` (md5, size, profile), md5 of the tables of contents of the archives it was made with, md5 of the other parts |
| `files.json` | one line per finished file: the Xbox or PC file it is made from, the rules, md5 of source and result |
| `corrections.json` | one line per section: words the rules and tables do not give. Own ones (pointers, numbers, sizes), the others only as the place in a file of the player where they stand |
| `places.json.xz` | which sections of the PC game a file takes over: archive, entry, section, size, md5 |
| `sounds.json.xz` | which Xbox sound belongs to which finished one, md5 of the sound heads, quality to reach |
| `shaders.json.xz` | the port's shader libraries as a selection of translated Xbox and PC shaders with other registers; no instruction |

When a new plan is needed, how a maintainer makes it with one command (`tools/release/make_build_plan.py`) and what to look at before the
commit: [BUILD_PLAN.md](BUILD_PLAN.md). What the single steps do: [DEVELOPMENT.md](DEVELOPMENT.md).

`tools/install_plan.py` reads the plan (`python -I tools/install_plan.py <file>` shows the corrections of one file). Self-test:
`tools/release/test_install_plan.py`.

Before the build the installer reads every entry of the Xbox and PC archives it needs one by one and compares the md5 (0.9 s), with a
plan and with a kit. An archive that is another version or damaged is named with the entries that differ; nothing is built or
written then.

A plan whose files are made from the title update (`xdrm`, or a correction with words from it) needs `TitleUpdate.000`. Without it the
installer stops at the start of the checks, also with `--check`: it names the file, the files made from it and where it belongs. With a
kit nothing changes, there the title update stays one of the optional Xbox files.

An install of the same build says "nothing to do" only when it could not do more than the last one: not when a costume pack or the
title update it lacked is there now, and not when the last one ran with `--no-exe` and this one does not. Folders `mods.new_*` a
stopped install of another build left are named with their size, never deleted.

## Setup check (`scripts/tru_setup.py`)

    python -I scripts/tru_setup.py check [--game G] [--dlc D] [--tu T] [--kit K] [--json] [--lang en|de|it|fr|es] [--quick] [--no-exe]

Read only. It finds the game like `tru_find.py` and also on SD cards (SteamOS 3.5+ mounts a card at
`/run/media/<user>/<label>` or `/run/media/<user>/<uuid>` and keeps the old `/run/media/mmcblk0p1` as a link; a
library on a card is also listed in `libraryfolders.vdf`), reads `tru.exe` and every `tru.exe.*` backup against both
hash lists, compares the exe stage with the kit's exe (an exe newer than the kit is reported as newer, not as an
older build), checks the install record file by file, looks for `tru.exe` running from the game folder (Windows:
process list with the full image path; Linux / Proton: `/proc/*/cmdline`, Wine `Z:\` paths included), checks the
Xbox files (plain folder or the Xenia layout `content/<profile>/534307EC/00000002/...`; EmuDeck keeps it in
`<romsPath>/xbox360/content`, `romsPath` from `~/.config/EmuDeck/settings.sh`, default `~/Emulation/roms`), the
environment (Python, venv, tkinter, the pinned modules, ffmpeg with XMA, free space, the native library)
and lists the extras. `--json` gives schema `tru_setup/1` (described at the top of the script; new keys may be added,
existing keys keep their meaning) - the interface for other front ends. Exit 0 = nothing blocks an install.

Free space: 6 GB on the game drive for a whole build. With less than that and the port installed, `space_needed()` counts the files
the install would build (twice their size and 1 GB), the others are hard links. What it cannot be sure about counts as built.

The last line is one of three verdicts:

| Verdict | when | JSON |
|---|---|---|
| `NOT READY` | a problem the player has to solve: game, Xbox files, a running game, ffmpeg with XMA when the kit converts audio, no way to the kit's `tru.exe` (below), ... | `ready: false` (exit 1) |
| `READY AFTER SETUP` | only the installer modules (bsdiff4 / numpy) are missing: the launcher `install.bat` / `./install.sh` sets them up in its venv before it builds | `ready: true`, `launcher_sets_up: [...]`, `build_ready: false` |
| `READY` | a build can run here now | `ready: true`, `build_ready: true` |

Way to the kit's `tru.exe` (`stages.exe_way`, the line "way to the port's tru.exe"): the check asks `install_dlc.exe_way()`
the same question the install asks, in the same order ("Where tru.exe comes from" below; the migration is only
planned). Without a way it is the problem `exe_no_way` with the install's own message (Steam: run Steamless; a port exe:
clang for the migration; `--dlc1-only` without `pack11.000`; a damaged Steamless output; a kit newer than the installer).
The Steamless output of the default options is as good as the one of `--realign`: only a note. `--no-exe`
(the install then keeps `tru.exe` and installs only the DLC files) turns it into the note `exe_no_way_skipped`.
The message is English in `install_dlc.py`'s output and in the JSON (`args`, `text`); the check shows it in its
language (`--lang de|it|fr|es`) from `stages.exe_way.msg` (code + arguments: md5 values and file names stay as they are,
texts `Setup.ExeMsg.<code>`; English is the fallback; finding field `parts`). A port exe of a chain stage whose
migration only lacks clang, with no Steam original in the folder, gets its own message (code `chain_clang`: which
stages need clang, `--clang DIR` / `CLANG_DIR`, or the Steam original with Steamless, or `--no-exe`) instead of the
general one. The note `exe_migrate_no` ("the install starts from the original exe") only appears when that way is
there (Steamless output or GOG exe) or not known (no kit); without a way the problem `exe_no_way` says it all.

### Where tru.exe comes from

The installer makes the port's `tru.exe` on the player's PC, from the player's own files. The kit names only its md5,
size and profile (a stage of the exe chain, e.g. `b328`).

| Part | from |
|---|---|
| the game's exe | the player: the Steamless output of the Steam `tru.exe` (default options, md5 `2d3d469f...`, or `--realign`, `56d1ce2d...`) or the GOG `tru.exe` (`76b4da2f...`) as it is |
| 96 bytes of the final fight | the player: `pack11.000` |
| the port's changes | this repository: `docs/data/exe_patches.json` (every patch site) and `docs/data/exe_range_recipe.json` (the added sections; code and tables moved inside the exe are references with md5, not bytes) |

`install_dlc.py` `exe_way()` decides before the build, the first that fits:

1. `tru.exe` is the kit's exe already: nothing to do.
2. An original of the player, found by md5: `tru.exe.unpacked.exe`, `tru.exe` itself, the copies earlier installs kept,
   `<name>.unpacked.exe` next to a Steam original with another name, then every other `tru.exe.*` in the folder. An
   original comes before any port exe, so an update over an older build starts from it.
3. An exe of an older build, no original left: the migration steps (`tools/exe_migrate.py`; some need clang).
4. Only the Steam original (Windows): Steamless unlocks a copy of it (`unlocked_way()`, section "Missing tools").
5. None of these: the message what is missing, exit 1, the game folder unchanged.

From an original, `tools/exe_from_catalogue.py` (`ExeBook`) builds the exe in memory (0.04 s) and gives it back only when
its md5 is the one the kit names; it replaces `tru.exe` at the end of the install, the old one is kept. The log says
"made from tru.exe.unpacked.exe, with the exe catalogue and recipe (profile b318), no exe patch of the kit", the install
record has it as `exe_made`.

A kit of format 2 / 3 with an exe patch still installs. Its patch is only the fallback: for an exe the catalogue does not
know, and for `--dlc1-only` without `pack11.000`. A format 4 kit has no such patch: without `pack11.000` the install stops
before the build (`--no-exe` installs the DLC files alone). A newer kit can name a profile this installer does not have:
use the installer of that kit.

Measured 2026-12-22 on a PC, new player's folder (Steam original, default Steamless output, RAD `binkw32.dll`), kit
without an exe patch: check READY, install exit 0 in 4 min 10 s (494 files, 80 language files), `tru.exe` md5
`c2b13f5f...`, `--verify` 575 files OK, `--restore` gives the Steam original back. The exe alone, also from the GOG exe and
from `--realign`: under 1 s, same md5. The build was not started as a game in this measurement.

Missing modules are notes, not problems (the check also runs with a system Python without modules), and ffmpeg is a
note when the kit converts no audio; each with the vendor way and nothing downloaded: `modules` (numpy / bsdiff4: the
launcher's venv, or `pip install --require-hashes -r scripts/requirements-installer.txt`), `no_ffmpeg` / `no_xma`
(a problem when the kit converts audio) followed by `ffmpeg_way_<platform>` (the builds
https://ffmpeg.org/download.html links: Windows `winget install Gyan.FFmpeg` or the gyan.dev zip; Linux the
distribution package or the BtbN static build; SteamOS the BtbN `linux64-gpl` archive into the home folder; macOS the
evermeet.cx build), `no_numpy` (numpy is there, yet the converters cannot run; numpy missing is said only by
`modules`, because the launcher sets it up) and `native_missing` (the native library is not used, with the reason: same
bytes, many times slower). The line "Conversion:" and `environment.native` (`native`, `path`, `md5`, `reason`, `numpy`,
`runs` = native / numpy / none) come from `tru_find.native_state()`, which loads the library with ctypes and checks its
ABI without importing numpy.
Without numpy the line says "needs numpy (the launcher sets it up), then native (C library, md5 ...)" when the
library loads, else "... then numpy".
`install_dlc.py` stops before the build with the same advice when numpy, bsdiff4 or ffmpeg with XMA is missing (the
game folder is not changed).

"ffmpeg with XMA" means the decoder `xma1` (`ffmpeg -decoders`); `xma2` is not needed. Every XMA stream the build
decodes is a RIFF with format tag 0x165 (XMA1): the `.mul` channels and the language files through
`tools/mul_audio.py` `riff_xma1_mono()`, the Wave sections as the Xbox DRM carries them - all 20 148 Xbox Wave
sections of the 137 kit files with Wave audio are tag 0x165 (none 0x166 = XMA2), and ffprobe reports `xma1` for both
kinds (counted 2026-12-21 on the current kit and the Xbox packages). The setup check (`tru_find.XMA_DECODERS`),
`install_dlc.py` (`audio_fill.ffmpeg_ok()`) and the QuickCheck probe on a device (`tru_recv.ffmpeg_probe()`) ask for
exactly this decoder; before, the setup check also demanded `xma2`.

Text in the other languages: the ModLoader state (`Setup.ModLoader.<code>`), the migration reasons (`Setup.MigReason.
<code>`: clang missing, input not in the hash list, steps that cannot run from this checkout, no path) and tkinter
yes / no are translated in the check's text output; English stays the fallback and is word for word as before.

What else stops an install for sure is decided before the build too, in seconds: the way to the kit's `tru.exe`
(without `--no-exe`) and the PC game's own files the kit takes unchanged (`pc_original`). Without a way the install
prints `PROBLEMS before the build (nothing was built, nothing has been changed in the game folder):` with the same
message as before, exit 1 - measured 2.4 - 2.7 s on the PC for the Steam original without Steamless and for a port exe
(stage 49) without clang; before this the same message came after the whole build (Steam Deck 12 min, notebook
19.5 min). With a way nothing changes: the same exe bytes (the migration still checks the md5 after every step).
A kit folder without `manifest.json`, or with a broken one, gives one line with its path and "choose the kit folder in
which manifest.json lies", exit 1, no traceback (`install_dlc.py`, `build-copy`, the guided mode).

Xbox inputs: besides `pack10.000` / `pack11.000` (required) the check lists `credits_DLC*.wmv`, `pack1.000`,
`pack2.000`, `pack20.000` and the title update `TitleUpdate.000` with size / md5 against the known Xbox files.
The TU is searched under `--dlc` or taken from `--tu <file or folder>` (`install_dlc.py --xbox-tu`). What counts as
missing follows the kit (`dlc.needs` in the JSON): a kit that builds files from the TU (`xdrm` parts) needs it
(problem `tu_missing`); a kit whose fallbacks only use it reports a note (`tu_optional`). Without `--tu` the TU is also
looked for in Xenia's title update folders `<content>/*/534307EC/000B0000/` (the content folder `--dlc` lies in, and
the EmuDeck ones), by the check and by the install. A file that is only in an Xbox package counts as there (next section).

Closing the game: `close_process()` asks first (Windows: `WM_CLOSE` to its windows, Linux: `SIGTERM`), waits up to
15 s and forces only after a second question. It only closes `tru.exe` running from the chosen game folder; in test
mode (`--selftest`, `TRU_SETUP_TEST_MODE=1`) only processes the test started itself.

## Xbox packages (`scripts/tru_packages.py`)

The console keeps a DLC and a title update as one file (STFS, begins with `LIVE`, `PIRS` or `CON `). The installer takes them as they
are, on every system the same way, with the Python standard library only.

    python -I scripts/tru_packages.py FOLDER             what is in the packages below FOLDER, every byte checked; writes nothing
    python -I scripts/tru_packages.py FOLDER --out DIR   takes the files out

- **Found by content:** the first bytes, title `534307EC`, content type `00000002` (DLC) or `000B0000` (title update). Name and folder do
  not matter. Looked for below `--dlc` and `--xbox-tu`, and in the title update folders named above. Unpacked files come first; packages
  are only read for the files that are missing.
- **Checked:** every block against its SHA-1, every hash table against the one above it, the top one against the header. Then size and MD5
  of the file against the known version (`REFERENCE`).
- **Where to:** `trudlcport_xbox_files` in the folder of `--dlc`. When `--dlc` lies inside a console or Xenia content tree, next to that
  tree's profiles, because Xenia takes a folder deeper in it for a package. Without room or write access there: in the game folder. Never the
  temporary folder. A file gets its name only when it is whole. The next run uses the files again.
- **When:** at the start of `install_dlc.py`, also with `--check` and `--check-inputs`, because they read the packs. The game folder is only
  used when there is no other room. `tru_setup.py check` writes nothing: it reads the packages, says what the install will take out and
  where to (`dlc.unpack`), and lists packages that cannot be used (`dlc.bad`).
- **Onto a device in the network:** packages on this PC are unpacked here, and only the needed files are sent. Packages on the device are
  unpacked there, next to them (on an SD card: on the card).

| Package | What the installer says |
|---|---|
| ends too early | `is cut off`, with both sizes |
| a checksum is wrong, or the header has impossible numbers | `is damaged`, with the place |
| one of the 13 known prototypes (`PROTOTYPES`, by content id) | `is a prototype`, not used |
| another title id, but with the file names of this game | another game or another edition, not used, please report |
| whole, but size or MD5 not the known ones | another version (`dlc_version`): name, title id, media id, version, content id, size, MD5, please report. The files are taken out, and the check of every archive entry decides whether they fit |

What is known about versions (2026-12-27): one version of each file, the one in `REFERENCE`. The packages we have unpacked files of: content
id `9CA70CF0...` (Beneath the Ashes), `600A1264...` (Lara's Shadow). The Xbox game disc we have carries media id `45247B70` and no region lock.
A title update belongs to a media id. Whether other discs, title updates or DLC packages of this game exist is not proven.

A package is a file from outside, so the reader trusts nothing in it: numbers are checked against the size of the file, a chain of blocks
that runs in a circle stops, and a name from the package is never used as a path, only compared with the names the installer knows.

**Why unpacked and not read directly:** measured with `pack11.000` (382 entries, 1195 MB, PC with 18 cores): from the unpacked file 0.6 s, out
of the package 2.0 s, with every block checked 3.8 s, about 1 MB of memory for the tables. It would work, but the archives are opened by path
in many tools and in every worker process, and ffmpeg needs the credits as files. Unpacking takes 8 s once and 2.3 GB, and the build stays
as it is.

Self-test: `python -I scripts/tru_packages.py --selftest` (made-up packages: both kinds of hash tables, one to three levels, damaged, cut off
and hostile ones). `python -I scripts/tru_packages_selftest.py make OUT NAME=FILE ...` makes a package from unpacked files for a test.

### Archives (`scripts/tru_archives.py`)

Files that are missing after the search for unpacked files and packages are looked for in archives, found by their first bytes. An archive
may hold packages or the unpacked files. An archive inside an archive is not opened.

| Archive | Read by |
|---|---|
| `.zip` (stored, deflate, bzip2, lzma) | Python |
| `.tar`, also with gz, bz2, xz | Python |
| `.7z` (stored, LZMA, LZMA2) | our own reader with the `lzma` module of Python |
| `.rar` | Windows: `System32\tar.exe`, part of Windows since version 1803. SteamOS, Linux: `bsdtar` |
| what these cannot read (deflate64, PPMd, ...) | 7-Zip or UnRAR, when the player has one |

- The `tar.exe` of Windows 10 cannot read a usual `.7z` ("LZMA codec is unsupported", version 3.5.2), so there is a reader for it. The
  `tar` of Git for Windows is another program (GNU tar) and is never used.
- **The check** is quick: a released package is known by its first bytes (`RELEASED`, by content id, the checksum of the header must be
  right). For another one only the places the package reader asks for are read. Every block is checked when the install takes the files out.
- **Unpacking:** a package comes out of the archive into `trudlcport_xbox_files`, its files are taken out and checked, then this copy is
  deleted. Unpacked files go there directly.
- **Not more than needed:** a file in an archive that is bigger than any package (`MAX_PACKAGE`) or has the ending of another kind of file is
  not looked at. A packed tar has no list of its files, all of it has to be unpacked to see them. So it is only opened when `pack10.000`,
  `pack11.000` or `TitleUpdate.000` is missing. A line says so before a long look.
- **When it does not work** the message has the reason: `archive_damaged` (damaged, cut off), `archive_password`, `archive_method` (packed in a
  rare way), `archive_tool` (no program for it). A broken archive is only named when `pack10.000`, `pack11.000` or `TitleUpdate.000` is missing.

Measured (2026-12-27, both DLC packages and the title update, 2.2 GB): `.zip` found in 1 s, taken out in 20 s; solid `.7z` 7 s and 50 s.

## Build for another machine (`build-copy`)

    python -I scripts/tru_setup.py build-copy --game G --dlc D --kit K --out O [--link-mode auto|hardlink|symlink|copy]
                                             [--target-state STATE.json]

For a machine where the game cannot be written (or macOS, which only builds): `O` gets copies of `tru.exe` (+ its
Steamless / original backups, ModLoader files) and links to `bigfile.*` / `patch.*` (the installer only reads them),
and the Steam original under another name (found by md5, e.g. `tru_steam_b36da327.exe` next to a port exe) with
its Steamless output `<name>.unpacked.exe` when that is there - hard-linked, copied with `--link-mode copy` or when no
hard link is possible - so the install in `O` finds the same way to the kit exe, and gives the same message, as in
the game folder; `install_dlc.py` installs into `O`, and `O/COPY_TO_GAME.txt` lists what to copy into the real game folder:
`mods/`, the install record, the extras' files and each of `tru.exe`, `binkw32.dll`, `ModLoader.asi` that the target
game folder does not have with the same md5. The target's state comes from `--target-state <file>` (JSON
`{"files": {path: md5}}`, e.g. `tru_remote.py state --out`); with it each listed file says why (missing, or the
target's md5, named when it is the Steam original `b36da327` or the RAD `binkw32.dll` `2f912c88`), without it all three
are listed and the file says the target was not measured. Before (21.12.2026) the list followed the source folder:
its exe was the kit exe already, so only `mods/` and the record were named while the Steam Machine had the Steam
`tru.exe` and the RAD `binkw32.dll`. The game
folder is never written (size and time of every file are compared before and after). Before anything is staged it
reads the kit's `manifest.json` and asks for the way to the kit's `tru.exe` among the files it would stage (without
`--no-exe` after `--`): no way = the install's message, exit 1, `O` is not made.

## Python

The launchers look for a Python 3.12 - 3.14 (Windows: `py -3.13/-3.12/-3.14`, `python` not the Store stub; Linux:
`python3.13`, `python3.12`, `python3.14`, `python3`; `TRU_PYTHON` overrides) that can make a venv. Without one they
download **uv 0.13.10** (SHA-256 pinned in the launcher, checked before use) and let it install a private CPython 3.13
(uv checks its own downloads). The modules go into a private venv (`%LOCALAPPDATA%\trudlcport\venv-<hash>` on Windows,
`~/.local/share/trudlcport/venv-<hash>` on Linux; `TRU_INSTALLER_HOME` overrides), installed with `--require-hashes`
from `scripts/requirements-installer.txt`: no admin rights, nothing system-wide, a changed pin makes a new venv.
A venv counts as ready when its marker file is there **and** `import bsdiff4, numpy` works in it; otherwise it is set
up again (and checked once more after the setup). `TRU_INSTALLER_NO_SETUP=1` makes the launchers stop with exit 3
instead of setting up (for tests: no download). The read-only setup check (`install.bat check`, `./install.sh check`,
also `games` / `processes` on Windows) sets up nothing: without a ready venv it runs `scripts/tru_setup.py` with any
Python 3.8+ as it is and reports the missing modules.

## Native library

`tools/native/trufast.c` makes the install many times faster. Without it the Python code gives the same content. The
built library is not in the repository, and a player may not be able to build it (SteamOS has no compiler), so a release
can carry it. `docs/data/native_library.json` names the release, the file per platform (`win-amd64`, `linux-x86_64`), its
size and its SHA-256. While `tag` is `null` there is no such release: nothing is offered.

- When no library is here, it stands in the one table of missing tools the guided mode asks about (section "Missing tools").
  `--fetch-tools` takes it too. `--native-library get` takes only this one without a question, `skip` leaves it out, also
  with `--fetch-tools`. The window has a tick for it under the conversion line (on; only shown when none
  works here and a release has one). It asks no extra question: the download starts with Install. With `--yes` alone and with `--offline` nothing is downloaded.
- A file with another size or SHA-256 is not written. The new library must pass `tools/trufast.py --selftest`, else it is
  renamed to `trufast.dll.not_used_<time>` (`.so` on Linux) and the install goes on without it.
- A library that is here and loads (built on this PC) is never replaced.
- By hand, with the Python of the installer: `python -I scripts/tru_native.py` (status), `get`, `get --from FILE`.

For a release: start the workflow `Native library` (`.github/workflows/native-library.yml`, by hand on the Actions page). It builds both
files, runs the self test and shows the commit and the SHA-256. It also runs in a pull request that changes the library. Or build them on a PC (`tools/native/build.cmd`;
`python tools/native/build_docker.py`). Then

    python -I scripts/tru_native.py pin --tag TAG win-amd64=FILE linux-x86_64=FILE

writes the pins and prints the names to upload the files under. The pins also hold a SHA-256 of the C source: the self test
fails when the source was changed after the files were built. Commit the pins before the tag is set, and upload exactly
these files: another compiler gives other bytes.

## Log files

`install_dlc.py` (also the wizard), `tru_setup.py` and the window write one log per run:
`<logs>/<tool>_<YYYYmmdd_HHMMSS>.log` with the command line, everything the tool printed and the exit code. `<logs>` is `TRU_INSTALLER_LOGS`, else
`TRU_INSTALLER_HOME/logs`, else `%LOCALAPPDATA%\trudlcport\logs` (Windows) or
`${XDG_DATA_HOME:-~/.local/share}/trudlcport/logs`; the last line of a run names the file. `TRU_RUN_LOG=off` writes
none, nor do `--selftest` runs. Not in the log: what child programs write straight to the console (ffmpeg, worker processes).
`tru_setup.py build-copy` passes everything `install_dlc.py` prints (stdout and stderr, line by line) through its own
output, so the build is in the `tru_setup_*.log` of that run. `install_dlc.py` lists every texture or mesh /
animation section a converter refused (left out, bytes unchanged) with file, section id and the exception, and counts
them ("Converters left nothing out (0 textures, 0 sections skipped)" when there were none).

Why 3.12+: numpy is pinned to the version the release kit is built with (2.5.5; its texture conversion must give the
bytes the kit checks), and numpy 2.5 has wheels for CPython 3.12 - 3.14 only.

## Shaders translated on the player's PC

The kit has no translated shader in it. `install_dlc.py` translates the Xbox shaders of the player's own DLC files and
rebuilds the port's shader libraries from the result (`shdr` in the manifest, `shdr_aux`):

| Step | Code | From |
|---|---|---|
| Xbox pixel shaders -> D3D9 `ps_3_0` | `work/ws/shader4/xenos2sm3.py` | the Xbox DRM of the file |
| Xbox vertex shaders -> D3D9 `vs_3_0` | `work/ws/shader4/xenos2sm3_vs.py` (same translator, plus vertex fetches, exports, named constants) | the Xbox DRM; the kit gives only the numbers of the shaders used (`shdr.xvs`) |
| constant registers of the vertex shaders | `vs_registers()` | the constant tables in the player's `pc-w\shaderlib.drm` (`bigfile.000`), read as far as names are asked for, once per process |
| PC light code, hashes of unchanged entries | `pc_shader_list()` | the player's PC archives |
| the library | `shdr_lib()`, checked by md5 | the instructions of the steps above, by position |

A file with translated vertex shaders has `xvs` in its patch sources. An `install_dlc.py` from before that stops before it
writes anything: "This kit needs a newer install_dlc.py (unknown patch sources: xvs)". Older kits (without `xvs`) install
as before. Self-test without game data: `python -I tools/release/test_shdr_pools.py`.

## Missing tools (`scripts/tru_tools.py`)

A tool that is there is used (PATH, the winget packages of the user, `--ffmpeg`). A missing one is downloaded only when the
player allows it: `--fetch-tools` (`install_dlc.py`, the wizard, `build-copy ... -- --fetch-tools`) or the question in the
window. `--offline` / "never download" wins over it.

| Tool | Release (fixed in the code: address, size, SHA-256) | Where from | Where |
|---|---|---|---|
| ffmpeg | 9.0.2 essentials, 114.8 MB | github.com/GyanD/codexffmpeg (gyan.dev) | Windows x86_64 |
| ffmpeg | n9.1-7 linux64-gpl, 64.5 MB, tag `autobuild-2026-11-30-12-45` | github.com/BtbN/FFmpeg-Builds | Linux / SteamOS x86_64 |
| Steamless | 3.1.0.5, 0.6 MB | github.com/atom0s/Steamless | Windows |
| ModLoader | v1.2, 1.3 MB (`scripts/tru_modloader.py`, `--modloader`) | github.com/TombRaiderModding/ModLoader | everywhere |
| `trufast`, the native library | the release `docs/data/native_library.json` names, 0.2 MB (section "Native library"); none yet | this repository | Windows, Linux x86_64 |

The SHA-256 values are the ones GitHub shows for the files; for Steamless and ModLoader, where it shows none, the ones of
the tested files. BtbN deletes its daily builds after 14 days and keeps the last one of a month for two years: this is one
of those (until the end of November 2028), so a newer release has to replace it before. It is not the build the project
tests with; the decoder check below decides on the player's device. macOS: only explained.

What happens: download into `build/tools`, SHA-256, unpack only what is needed (`ffmpeg`, `ffprobe`; Steamless whole), try
it (ffmpeg must have the decoder `xma1`), then the folder gets its name (`ffmpeg-9.0.2`). A wrong checksum, a broken
download or a program that does not work leaves nothing behind. An archive the player puts into `build/tools` himself is
taken without a download, also with `--offline`. With `--check` and `--check-inputs` the tools are downloaded too (the inputs are checked with
them); the game folder is not touched.

`python -I scripts/tru_tools.py` shows what is there and what would be downloaded, with `--fetch` it does that now.

**Taking ModLoader out again** is done by hand, `--restore` leaves it: move `ModLoader.asi` and `binkw32.dll` out of the game
folder and give `binkw32.dll.before_trudlcport_<time>` its old name `binkw32.dll`.

**Steam's `tru.exe`** (Windows): when only it is there, the installer runs Steamless itself (`--quiet --realign`) on a copy
in `build/tools/unlocked`. Only a result with the md5 `56d1ce2d...` is used and kept there for the next time; the game
folder is only read. The Steamless of the PC is tried first, the fixed release when that one does not give this md5. On
Linux it stays by hand: Steamless is a .NET Framework program and has not been tested under Wine.

The question before a download is one for everything that is missing: name, version, size, source. The wizard asks once;
`--yes` alone downloads nothing, `--yes --fetch-tools` does. The window puts the lines into its question before the install;
without the tick "ask before every download" (Settings → Tools, `gui_ask_download`) it downloads unasked. The setup check
gets `--fetch-tools` too: a tool the install downloads is a note (`fetch_tool`) and stands in `fetch[]`, not a problem, so the
window says READY with "ffmpeg is missing, will be downloaded (114.8 MB)".

Tests never reach the network: `tru_find.test_lock()` (the self-tests of the installer scripts that download or install run
inside it) sets `TRU_TEST_LOCK`, with which each download function and everything that writes a real registry refuses, and
`TRU_TOOLS_DIR`, an empty folder in place of `build/tools`; child processes inherit both.

## End credits (`scripts/credits_convert.py`, `scripts/bink_write.py`)

Every install ends with the two credits movies, unless they are there already (`--redo-credits` makes them again,
`--no-credits` leaves them out). On an installed build the installer makes only them. `bink_write.py` is our own Bink 1 writer
(Python and numpy): ffmpeg decodes the `.wmv`, unchanged 8 x 8 blocks are skipped, one-colour blocks filled, all others stored
as they are. Credits are still text on black, so this is enough; no motion search, no DCT. RAD Video Tools are not needed.

| What | Result |
|---|---|
| Picture against the `.wmv` | 67 dB (12 s part) |
| Sound against the `.wmv` | 27 dB (12 s part) |
| Both `binkw32.dll`, called by a test program: the one of ModLoader, which the game loads, and the game's own | all 12 271 and 12 181 frames equal to ffmpeg's to the last bit; both sound tracks whole, against ffmpeg's 0.2 of 32 768 (rms), single samples up to 308 |
| Size | 150 and 162 MB |
| Time | 155 s for both on a 6-core laptop with the game open; one alone 78 s |

A change of the writer must be checked with **ModLoader's** `binkw32.dll`: it holds a newer Bink player that is stricter than
the game's own and than ffmpeg. It has room for one row of block types, so each row has its own count (#214).

Level: offline. Without a `.wmv` the main game's `movies/credits.bik` is copied under the missing name; the `.wmv` replaces the
copy later, on this PC and on a device (`tru_recv.py --record` names the copies there). `--restore` renames the
movies the installer made. Self-test with a made-up movie: `python -I scripts/credits_convert.py --selftest`.

## Guided mode

`install.bat` / `./install.sh` without arguments (or `python -I scripts/install_dlc.py --wizard`):

1. Python and the pinned modules.
2. The game: Steam libraries (`libraryfolders.vdf`; Windows registry and default folder; Linux `~/.local/share/Steam`,
   `~/.steam`, Flatpak, Snap; SD card libraries are in the same file), GOG (Windows registry; Linux Heroic and
   `~/Games`). On Linux the Proton prefix (`steamapps/compatdata/<appid>/pfx`) is shown with the game.
3. What to do: install, check only, verify, restore (default: verify when a build is installed); add / remove extras when
   the release offers some or one is installed.
4. The Xbox DLC folder (searched below it for `pack10.000`, `pack11.000`, `pack1.000`, `pack2.000`, `credits_DLC*.wmv`)
   and the kit folder.
5. Checks: ModLoader, the `tru.exe` (Steam original / GOG / Steamless output / port build), free space, ffmpeg with the
   XMA decoders (required when the kit converts audio), the way to the kit's
   `tru.exe` (`install_dlc.exe_way()`, only planned: no way stops here before any `install_dlc.py` run, unless the
   wizard was started with `--no-exe`). Missing tools a download can bring stand in one table with one question before
   them (section "Missing tools"); every other problem comes with how to fix it on this OS (`tru_find.hint()`).
6. Extras, only when the release offers some (`OFFERED` in `scripts/tru_extras.py`; RC1 and RC2: none): title, description,
   category, authors, release state; the default ones ticked, cheats hidden unless `--allow-cheats`.
7. `install_dlc.py --check-inputs` (seconds: Xbox files, archives, exe, tools, extras; the action "check only" runs `--check`,
   which builds every file once), a last question, the install, `install_dlc.py --verify`; how to undo. When the kit's
   build is installed already, the wizard verifies it first: intact -> it asks whether to install it again (default
   no: "nothing to do"); a changed file -> it installs again.

`install_dlc.py` itself does the same without asking: the same build installed with the same choices (DLC 1 only,
languages, no `--extra` / `--no-extra` / `--exe-source`) and every recorded file intact -> "nothing to do", exit 0,
nothing installed. `--reinstall` installs it again anyway. `--check-inputs` asks the same question first and answers it instead of
"N files to build": "an install has nothing to do", or "an install only makes the end credits" / "adds ModLoader". A missing or
changed file, another build, other languages, `--reinstall` or an Xbox file that was not there last time mean a build. `--check`
builds every file all the same and says it at the end.

"The same build" is decided by its content, not by the name (every kit has the name of the game folder it was made
from): `install_dlc.build_id()` = md5 over the paths and md5 values of all finished files (a packed DRM: of its content),
`tru.exe` and the language files. Two kits with the same result have the same id whatever their patches are, and an older
kit has one too, because it is worked out from the manifest; the field `build_id` in `manifest.json` is for reading only.
The install record and the journal of a stopped install keep the id. A record or journal of an older installer has none:
then the name must be the same and every file must be the kit's by its content (the md5; for DRMs packed on this PC the md5
of what is inside; for audio encoded on this PC the md5 of everything but the audio). A record found right this way gets the
id at the next start of the installer. With another kit only the files that differ are built, the others are taken over from
`mods/` (`--rebuild-all` builds every file). The setup check has the answer as `stages.kit.installed`. Self-test:
`tools/release/test_build_id.py`.

Every question has a flag (`--game`, `--dlc`, `--kit`, `--action`, `--extra`, `--no-extra`, `--jobs`, `--no-credits`,
`--ffmpeg` ...) and `--yes` takes the default answers, so the same wizard runs unattended.

## Window (`scripts/tru_setup_gui.py`)

`install.bat gui` / `./install.sh gui` (or `python -I scripts/tru_setup_gui.py`): the setup check and the steps of
`install_dlc.py` in one small window. It drives the same `install_dlc.py` flags as the wizard and holds no install
step of its own; without tkinter it says so and names the terminal mode. The check runs at start (`--no-check`
skips it, `--no-discover` searches no game and takes only `--game`).

Main window, top to bottom (with a device over ssh the section "Install on" comes first and the game section is titled
"Game on this PC (source for the build, nothing is installed here)", or "only its tru.exe is needed for this way" when the
device builds):

- Title, the language button, the button "⚙ Settings". The language button (`tru_language_box.py`) shows the flag of the current
  language and an arrow; it opens a list with flag and name of each, the current one ticked: English, German, Italian, French,
  Spanish (the languages with speech in the DLC packages). Mouse, or Tab, then Space / Enter / Down, the arrow keys or the first
  letter, Enter, Esc. It switches the running window; the language of the next start is in the settings, as before. The list
  opens above the button when there is no room below and stays on the screen the window is on. At the start the language of the system; a text missing in a language file is shown in English. The guided
  mode (`tru_wizard.py`) is English only. A new language: one file `scripts/lang/tru_setup.<code>.json`, its code in
  `tru_setup.LANGUAGES`, `DECIMAL_COMMA` and `windows_language()`, its file in the two lists of `tru_remote.py`; the self test
  of `tru_setup.py` compares keys, placeholders and the names of the buttons a text mentions.
- Game: the folder with ✔ / ✖, one line (store, `tru.exe` state, DLC installed or not); "change" offers the games
  found or a folder dialog.
- Xbox 360 DLC: the folder and one line for DLC 1 / DLC 2 / title update / costumes.
- Install on: this device with the time `tru_platform.build_estimate()` gives for the conversion (native library or numpy) and processes chosen
  (plus the end credits when they are made, 00:49 measured), and what "automatic" picked (native C before numpy,
  processes from cores + memory). With a device over ssh (Settings → Devices): the device, a warning when ssh is not allowed (then the installer does nothing there and the
  log shows the manual way), the game there and whether the DLC is installed (from the last install of the session, else
  the QuickCheck; before both "not read yet"), the button "QuickCheck" with its line (time, copy MB/s), after it a
  small table (MB/s: write, small files, read, free space; a row for the network and one per drive the chosen way uses,
  the one that holds the copy up in the warning colour), one short line what holds it up, a warning when the space does
  not fit, and the ways as radio buttons: "The device builds itself" / "This PC builds, then copies the build to the
  device" with the time of `tru_platform.place` and whether it is measured or estimated (adapter names and why something
  was not measured: in the log), "(proposal)" behind the fastest one; "Both build a part" stays grey with its reason. Before a QuickCheck the
  way is "this PC builds" when the Xbox files are only here, else "the device builds". After a run the device's own
  check stands under the ways: INSTALLED with the build and the files right, or NOT INSTALLED with the step it stopped
  at and the problems there. MB/s have a decimal comma in every language but English. Every time in the window is `mm:ss`, from
  an hour on `h:mm:ss` (`tru_run_steps.clock`). Beside a running copy stands its speed now; when files are already
   right on the device, a line says how many are not sent again.
- Credits: the tick is on, on every system and for both ways to a device; every install makes the missing movies. Without the tick
  `--no-credits`. No `credits_DLC*.wmv` among the Xbox files: the section in the warning colour, the credits of the main game stand
  in. Both movies already there: the tick is grey, they stay. A stand-in counts as missing as soon as its `.wmv` is there.
- Extras (optional), only when the release offers some (`OFFERED` in `scripts/tru_extras.py`).
- Status: INSTALLED (every recorded file right, or an install of this session: how long it took, how to start the game; a line
  when only the end credits are missing; with a device: the QuickCheck found this build there with the choices of the window),
  INSTALLING, NOT INSTALLED (the step the last install stopped in and why; until another target or folder is chosen or
  the check is asked for), else READY / READY AFTER SETUP / NOT READY from `tru_setup.verdict()` with one reason line.
  Without a kit (no `manifest.json`) it says NOT READY, what is missing, where it belongs (the folder `kit` next to the
  port) and where another place is set (Settings → Expert → Kit folder); a click on Install says the same. When every problem is one that installing again repairs (Steam put files back, broken install record) the
  status reads READY (INSTALL AGAIN) and the button "Install again" is on. Without a way to the kit exe a button
  "Install DLC files only" ticks `--no-exe`.
- Install (with a device: "Install on the device"), Show more / Show less, Close.
- Steps, once an install runs: every step with ✓ done / ▶ running / ○ open / ✗ failed and its time, a bar over the whole
  run (build, end credits, copy and the end on the device, weighted by their expected seconds), the running step and how
  far it is, the time so far and about how much is left; at the end the total. Read by `scripts/tru_run_steps.py` from
  the lines `install_dlc.py`, `tru_remote.py` and `credits_convert.py` print. This device: check, prepare, DLC files
  (the language files among them), end credits, final check, verify. "This PC builds": read the device, the same build steps, pack,
  copy, install and check there. "The device builds": read it, Xbox files, installer and kit, build, end credits, final check, check.
  Steps the ticks leave out are not listed.

The window keeps its size (it opens 760 px wide and at most 980 px high, less on a small screen) and can be pulled larger or
smaller; what it shows never changes it. The status, the steps and the buttons stay at the bottom; the sections above them
fill the rest and scroll when they need more. While the check runs a cover with a loading circle lies over the sections.

An install, Verify, Restore and Apply extras end with a message window: "Installation successful", where, how long, how
to start the game - "Nothing to do" when the check before the install found this build, every file intact (nothing runs after it) - or the step it stopped in, the reason in the player's words (`Gui.Reason.<code>`: kit, modules,
ffmpeg, Xbox files, space, access, connection, exe) with the line the program ended with, and the path of the log. End
credits that could not be built do not stop an install; the message names them. The window and its parts are built once
at the start (step list and message window included); afterwards only their texts and states change.

The reason lines use the window's own words where the check's text names a command line switch (`Gui.Problem.<code>`:
"change" under Game / Xbox 360 DLC, Show more → Title Update, "Only the DLC files", Settings → Tools for ffmpeg); the
log and the terminal keep the check's text.

"Install on the device" (`tru_remote.pc_copy_run` or `device_run`, see "The end on the device" below) asks first,
then runs in the background with its step list; every line of both sides goes into the log and the run's log file (lines
from the device start with `device:`). The run's files (device state, build, export, `result.json`) are in
`<work folder>/device_runs/<host>_<time>`; build and export (about 5.3 GB) are removed again when the whole run worked,
the small files stay (see **pc-copy** below).

"Show more" adds `--no-exe` ("Only the DLC files"), the language versions (all ticked = `--languages`, none =
`--no-languages`), the title update path (`--xbox-tu`), the buttons Check / Verify install / Apply extras / Restore /
Open log / Troubleshooting (Windows) and the log with every command and its output.

Settings window (tabs General / Devices / Build / Tools / Locations / Expert): language and appearance (like the
system / dark / light); Devices: "Install on" this device or a device over ssh (Steam Machine / Steam Deck), host,
user, key file (stored as a path only, never its content; there is no password field: ssh logs in with the key or the
ssh agent, `BatchMode=yes`), port (empty = 22), the tick "Allow ssh" (without it nothing runs on the device), the game
folder there (empty = the one its check finds) and the Xbox files there (empty = copied from this PC), "Where to
build" (as proposed after the QuickCheck / the device / this PC), the note that "Both build a part" is not built yet,
and "Check connection" (one ssh round trip with the fields as they are, before OK); the conversion (automatic / numpy: numpy sets `TRU_NO_NATIVE=1` for the
install process only) and the processes (automatic / a number = `--jobs`), the paths of ffmpeg, clang, the Steamless
output (empty = the installer searches) and "ask before every download" (section "Missing tools"), the
locations (settings file, logs, venv, work folder, backups, install record; display only) and the expert flags
`--reinstall`, `--rebuild-all`, `--offline`, `--timing`, `--allow-cheats`, `--dlc1-only`, `--no-exe-migrate`,
`--kit`. The device keys: `gui_target` (this / ssh), `gui_ssh_host`, `gui_ssh_user`, `gui_ssh_key`,
`gui_ssh_port` (0 = 22), `gui_ssh_allow`, `gui_build_place` (proposal / device / pc_copy), `gui_device_game`,
`gui_device_dlc`. `gui_tu` keeps the "Title Update" field of "Show more" (set when a check finds the file next to
the DLC folder or the player chooses it; not in the dialog). OK writes them into `trudlc.settings.json` (`tools/settings.py`, `TRUDLC_SETTINGS` or
`--settings` picks another file) under keys starting with `gui_`: the other keys stay as they are, the file before
is kept as `<file>.before_gui_<time>` and it is written without a BOM (the same rule as the Windows converter
window). Cancel writes nothing; `tools/settings.py --check` does not report the `gui_` keys as unknown.

What the player chooses in the main window is written into the same file at once and set again at the next start:
`gui_game`, `gui_dlc` (only when the folder is still there, else the window says under the section that it is gone),
`gui_way` (the way for a device; empty = as proposed, and empty again when "Where to build" is changed), `gui_credits`
(auto / on / off), `gui_speech`, `gui_extras`, `gui_no_exe`, `gui_more`. The file of before is kept once per session. An
option on the command line (`--game`, `--dlc`) goes first.

"Like the system" asks, in this order: the Windows registry (`AppsUseLightTheme`), macOS (`AppleInterfaceStyle`),
KDE `kdeglobals` (SteamOS desktop mode is KDE Plasma: the colour scheme name, else the window background colour),
`GTK_THEME`, `gsettings` (`color-scheme` prefer-dark / prefer-light); nothing found = dark.

Steam put its files back: when the install record exists but `tru.exe` differs from the recorded one, or
`binkw32.dll` is the RAD original while `ModLoader.asi` is there, the check reports `steam_restored` first and the
window offers "Install again" (`--reinstall`). Measured: moving the game to another Steam library makes Steam
restore `tru.exe` and `binkw32.dll`; `mods/`, the `.asi` / `.ini` files, the install record and the backups stay.
"Verify integrity of game files" very likely does the same (not measured).

`--shot <file.png>` (Windows) writes the window's own pixels as a PNG once the check is done; the selftest writes
every state with `--shots <folder> --close-after <s>`.

## Linux and the Steam Deck

- The game runs under Proton; the installer writes only into the game folder (`mods/`, `tru.exe`, extras files), which
  is the same folder on Linux. ModLoader's `binkw32.dll` proxy loads without a DLL override (Wine has no built-in
  binkw32, so the game folder's DLL is used). Measured on a Steam Machine with Proton 11.0-100 (21.12.2026): no launch
  option set for TRU, every plugin wrote its "loaded" line. The setup check shows the Steam launch
  option `WINEDLLOVERRIDES="binkw32=n,b" %command%` only as a fallback, "only if the plugins do not load" (note
  `proton_launch`, JSON `proton_launch` unchanged). Nothing writes into Steam. `PROTON_LOG=1` in front of it writes
  `~/steam-8140.log`.
- Proton prefix: `steamapps/compatdata/8140/pfx` next to the game (`library`) and the same folder under each Steam root
  (`steam_root`); every one found is listed (`games[].prefixes`: path, origin, `used`, `started`) and the check takes
  the one Steam used or made last (`proton_prefix`, `prefix_from`): the newest mtime of `pfx.lock`, `tracked_files`,
  `version` (written at every start) and `config_info` (written when Steam makes the prefix) in
  `compatdata/8140/` (`tru_find.proton_prefixes()`).
- Moving the game to another Steam library (measured 21.12.2026, internal drive -> SD card): the old prefix moves with
  the game, but Steam then starts the game with a **new, empty prefix under the Steam root** (created right after the
  move). That prefix has no saves and no settings (language back to English, subtitles off), and on its first start
  Steam runs the game's install script: the DirectX setup window appears and the player has to click it through
  (accept the licence, Next, Finish). The installer cannot do that step for the player; Steam does it once per new
  prefix. The old saves (`drive_c/users/steamuser/Documents/Eidos/Tomb Raider - Underworld`) and the settings
  (`user.reg`, key `Software\Crystal Dynamics\Tomb Raider: Underworld`: `Language`, `SubtitleLanguage`,
  `ExtendedDialog`, ...) stay untouched in the moved prefix and can be copied over while the game is closed.
  With two prefixes the check takes the newer one (the new prefix: `config_info` 3 min after the move, `pfx.lock`
  from its first start) and adds the note `prefix_two` (both paths, the saves in each): Steam made a new prefix, the
  DirectX setup comes once on its first start and the player clicks it through (the installer cannot), saves and
  language stay in the old prefix, nothing was copied. The window shows it as a warning under the game. Copying the
  saves / settings over is a later step.
- Steam as a Flatpak sees an SD card or another drive only with a permission: the check names the command
  (`flatpak override --user --filesystem=<card> com.valvesoftware.Steam`, note `flatpak_cards`) and runs nothing.
- Steamless (Steam exe) is a Windows program: run it on a Windows PC once; the GOG exe needs no Steamless. Installed from the
  window of a Windows PC over ssh, that PC does it ("The player's own exe" below).
- ffmpeg: `--fetch-tools` (section "Missing tools"), the distribution's package, or the static build ffmpeg.org links
  (https://github.com/BtbN/FFmpeg-Builds/releases, `ffmpeg-master-latest-linux64-gpl.tar.xz`) unpacked in the home
  folder and `--ffmpeg <path>/bin/ffmpeg`.
- Extras that set registry values (TruDoF): `scripts/tru_proton_reg.py` reads them from the prefix's `user.reg` and writes
  them with `proton runinprefix reg import <file>` inside the runtime environment the Proton version of the prefix names
  (`toolmanifest.vdf` `require_tool_appid` → `appmanifest_<id>.acf` → folder with `_v2-entry-point`), all values of an extra
  with one import. Measured 2026-12-22 on the Steam Machine, on a copy of the prefix: outside that environment the import also
  changes 817 font paths of the prefix, inside nothing else. The game must be closed; `user.reg` is kept as
  `user.reg.before_trudlcport_<time>`; then the file is read until it has the values (Wine writes it some seconds later).
  When it does not, the old file is put back, the other one stays as `user.reg.failed_<time>`, and the run says why. Refused
  before anything is written: no prefix yet (start the game once), that Proton version or its runtime not installed, Steam as
  a Flatpak. Install, `--verify`, taking out and `--restore` use it; an extra whose old values cannot be put back stays
  installed as a whole.
- Line ends: `.gitattributes` keeps every `*.sh` at LF, so a folder cloned on Windows (Git for Windows defaults to
  `core.autocrlf=true`) or packed there with `git archive` runs `install.sh` after copying it to the Deck; with CRLF it
  stopped at line 18 (`set: -: invalid option`). A Windows clone made before keeps its CRLF copies after `git pull`
  (unchanged files are not written again): `git rm --cached -q -- '*.sh'`, then `git checkout HEAD -- '*.sh'` in that
  clone writes them with LF (local changes to the `.sh` files are lost); copy the folder again afterwards.
- macOS: `install.sh` knows the uv assets for Apple silicon and Intel, but their SHA-256 are not pinned yet, so it
  asks for a Python 3.12 - 3.14 instead; `scripts/requirements-installer.txt` has no macOS wheels yet. The setup check
  runs with any Python 3.8+. macOS builds only (`build-copy` from a copy of the game files).

## Where to build: this device, the PC + copy (Steam Machine / Steam Deck)

The build is CPU work; a Steam Machine or a Steam Deck can build itself, or a Windows PC builds and copies the result
(`build-copy`) to it. Which is faster depends on both CPUs, the network and where the Xbox files are. The installer
proposes, **the player chooses**.

**Device kind.** `tru_platform.py hardware` reads the CPU name on the device: `AMD Custom APU 0932` = Steam Deck OLED,
`AMD Custom APU 0405` = Steam Deck LCD, `AMD Custom CPU 1772` = Steam Machine; any other SteamOS device is
`steamos_unknown` and nothing is assumed for it. The host name is never used (a Steam Machine may be called
`steamdeck`). The DMI fields (`/sys/class/dmi/id`) are recorded for later checks.

**Speed.** `--measure` runs the installer tree's audio encoder on a 1 s test signal, one process alone and all workers
at once, and says which backend ran: `native` (the library `trufast`) or `numpy` (same bytes; `TRU_NO_NATIVE=1` forces
it). The result is compared with the i9-9980XE on the **same** backend (native 0.20 s alone / 0.26 s with 18 at once;
numpy 2.36 s / 4.95 s) and turned into an estimate of the whole build from the builds on that PC: native 94 s, of it 86 s
in parallel (the files, the language files among them); numpy 1 353 s (1 345 s parallel), about 14x as long. A
measurement made with an older native library is not compared. The parallel part scales with the device's throughput, the
rest with one process alone. Unmeasured, the estimate takes the worker count as i9 cores and says so. No device has been
built or measured with `trufast` yet; run the QuickCheck again before relying on its minutes.

**Place.** `tru_platform.py place --device <hw.json> | --quickcheck <qc.json> [--copy-mb-s S] [--inputs pc|device|both]
[--device-free-mb M] [--measure] [--json]` (schema `tru_platform_place/1`) lists the options with the minutes of every
part and where each number comes from (measured / assumed):

| Option | Parts | Offered when |
|---|---|---|
| `device` | copy the Xbox files to the device (only when they are on the PC only), build there | always |
| `pc_copy` | build on this PC, copy the build (~2.7 GB) | the Xbox files are on the PC **and** a copy speed was measured |
| `mix` | each side builds a part | computed, never selectable: the installer has no per-file split yet |

The proposal is the fastest selectable option; it switches away from `device` only when another is at least 15 %
faster. A device with less free space than 1.2 x the build gets a warning. Without a measured copy speed there is no
`pc_copy` proposal.

## QuickCheck and the copy over ssh (`scripts/tru_remote.py`)

Only with the player's permission for ssh (`-AllowSsh`). **Without it there is no remote function**: the installer
prints the manual way (`tru_remote.py manual [--game G]`): start the game once on the device, the game folder, the
Proton prefix `steamapps/compatdata/8140/pfx`, the save folder `pfx/drive_c/users/steamuser/Documents/Eidos/Tomb
Raider - Underworld`, build export / import, keep the device awake.

    python -I scripts/tru_remote.py quickcheck --host <user@host> [--key K] [--port P] [--json] [--out F]
    python -I scripts/tru_remote.py copy --host <user@host> --src <folder> --dest <folder on the device> [--rounds 3] [--stall-s 60]

**First login** (`scripts/tru_login.py`): with a key, or with user and password. The password stays in the memory of the installer and in the
environment of its own `ssh`, which asks `tru_askpass.cmd` / `.sh` for it (`SSH_ASKPASS`); it is never stored, logged or put on a command line.
A device this PC has not seen is shown with its fingerprint and has to be accepted once; one whose key has changed is refused. With a password
the installer can set up a key of its own (`~/.ssh/trudlcport_ed25519`, one line in the device's `~/.ssh/authorized_keys`), so the password is
needed only once. Undo: delete that line and the two key files.

**QuickCheck** (the installer's own small test, nothing of the game): ssh round trip; the device (links with the WLAN
connection rate next to the measured speed, free space, Python, numpy, whether a sleep lock is possible); a 40 MB test
package made on the PC (202 files) streamed and copied with md5; the scripts and the encoder sent to a work folder on
the device and `tru_platform.py hardware --measure` run there. The result feeds `place --quickcheck`.

**Speed test** (part of the QuickCheck): the network with few large and with many small files (`raw.large_mb_s`,
`raw.small_mb_s`), and the drives of the device (`tru_recv.py --drives`, result key `drives`): the one of the work folder
and the one the game lies on - internal storage, SD card (also in a USB reader), USB drive. Each one: a file of 256 MB (at
most 5 s) written with `fsync` and read back past the memory, then 200 files of 50 KB written and brought to the drive
together. It works in a new folder `.trudlc_speed_*` next to the game folder and in the work folder, and removes only its
own files and that folder; the game folder is not touched. The test package of the QuickCheck goes again after its copy
too (`tru_recv.py --remove-package`). A drive that writes slower than the network delivers is named
as what holds the copy up (verdict `game_drive` / `work_drive`).

**Both ends of the connection** (`scripts/tru_net.py`, read only, no further ssh call): `tru_recv.py --info` on the
device names the interface of this ssh connection (`SSH_CONNECTION`, `ip -o addr`, `/sys/class/net/<if>/speed`, for
WLAN `iw`: rate, signal, frequency) and the address the PC has there; on the PC the adapter that holds this address
is read (Windows `GetAdaptersAddresses`, Linux the same way as on the device): name, LAN / WLAN, speed. The result key
`network` = `pc`, `device`, `stream_mb_s`, `copy_mb_s`, `verdict` (`code` + `args`); the codes say where the copy is
held up: `device_port` / `pc_port` / `both_ports` (that end runs at less than 1 Gbit/s), `between` (both ends 1 Gbit/s
or more, measured at most 100 Mbit/s: switch, router or cable), `full` (the connection is used up), `wlan`, `storage`
(the copy with writing is below 60 % of the bare stream), `slower`, `unknown` (an end is not known, e.g. a VPN).

**Copy.** Windows `tar.exe` (bsdtar) streams the files through a small counting relay (progress every 2 s: MB, the speed since the last line, the average) into
`ssh.exe`; Python `tarfile` is the fallback sender. On the device `scripts/tru_recv.py` (standard library, Python 3.8+,
uploaded first) writes each file into `<dest>/.trudlc_partial/` and moves it to its place only when all its bytes
arrived, so a half file never counts as done. After each round the md5 of every file on the device is compared with
the source. When every md5 matched, the copy removes its two working folders on the device, `<dest>/.trudlc_partial/`
and `<dest>/.trudlc_recv/` (`tru_recv.py --cleanup`: only these two, nothing else in `<dest>`) and says so in a log
line; a broken copy keeps them, so the next run finds the partial files.

**Network break.** A stream that ends early, a receiver error or a file with a wrong / missing md5 is detected; the
next round (`--rounds`, default 3) sends only those files. If files are still missing the run ends with exit 1 and
the list; the same command later sends only the missing or wrong files (complete ones are kept). No byte for
`--stall-s` seconds stops the copy (only its own `tar` / `ssh`) and says so.

### The end on the device (state, finish, install, pc-copy)

Started on Windows, the player types nothing on the device. Every step first sends the installer's own scripts
(`tru_recv.py`, `tru_setup.py`, `tru_find.py`, `tru_platform.py`, `tru_awake.py`, `run_log.py`, `install_dlc.py`,
`tru_tools.py`, `tru_extras.py`, `tru_proton_reg.py`,
`tools/exe_migrate.py`, the language files and the exe hash lists, ~1 MB) to `~/trudlc_tools/tree` on the device and
runs them there with the installer's venv, else `python3`.

    python -I scripts/tru_remote.py state   --host <user@host> [--game G] [--out STATE.json]
    python -I scripts/tru_remote.py finish  --host <user@host> --src <export on the device> --game <game folder there>
    python -I scripts/tru_remote.py install --host <user@host> --game G --dlc <Xbox files there> [--pc-game <game here>]
                                            [--pc-exe <unlocked tru.exe here>] [--pc-tu <TitleUpdate.000 here>] [-- options]
    python -I scripts/tru_remote.py pc-copy --host <user@host> --pc-game G --dlc D --work <folder here>
                                            [--game <game folder there>] [--dest <folder there>] [--keep-build]
                                            [-- options]

- **state**: `tru_setup.py check --json --quick` on the device (the game found or given, its prefixes, `tru.exe`, the
  install record, a running game, problems and notes) and the md5 of `tru.exe`, `binkw32.dll`, `ModLoader.asi` in its
  game folder (`tru_recv.py --md5 --names`). Schema `tru_remote_state/1`; the key `files` is the input of
  `build-copy --target-state`, so `COPY_TO_GAME.txt` and the export follow the device, not the PC.
- **finish** (after `copy` of a `build export`): 1. the game must not run there (`tru_setup.py processes`; a running
  `tru.exe` from the game folder stops the run before anything changes: "close it on the device"), 2. `build import`
  plan (new / replace / same), 3. `build import --apply`: every replaced file is renamed first to
  `<name>.before_trudlcport_build_<time>` (that is the backup; the import record `trudlcport_build_import_<time>.json`
  lists them), then the md5 of every file is checked, 4. `tru_setup.py check --json` there: **INSTALLED** = an install
  record with every listed file present with its md5, ModLoader in place, Steam put nothing back, no running game.
  After `finish` alone the export stays on the device (`~/trudlc_build`) until the player deletes it. The notes about
  building there (numpy, ffmpeg, native library: `tru_remote.BUILD_NOTES`) are left out, the device did not build; one log
  line counts them. They still show when the device builds itself.
- **install** (the device builds itself): the game must not run; the installer folders (`install.sh`, `LICENSE`,
  `scripts`, `tools`, `extras`, `docs/data`, the shader translator in `work/ws/shader4` and `work/ws/xenos`, without
  Windows binaries, caches or a single file over 50 MB) go to
  `~/trudlc_installer` and the kit to `~/trudlc_installer/kit` (both with md5 and resume); then
  `sh ./install.sh --game G --dlc D --kit <kit there> <options>` runs there (its own venv, its own keep-awake lock),
  then the check as in finish. Xbox files only on the PC are copied to `~/trudlc_xbox` first (`device_run`).
- **The title update for a device that builds itself**: when the Xbox files the device uses have no `TitleUpdate.000`
  (`tru_recv.py --find`), the one of the PC (the field Title Update of the window, `--pc-tu`) goes to `~/trudlc_xbox` (`install`
  by itself: `title_update` in the installer folder) and the install there gets it with `--xbox-tu`; a folder of the player on the
  device is not written to. When the build plan needs it and it is nowhere, the run stops before anything is copied (step `title update`, reason `Gui.Reason.update`).
- **The player's own exe** (Steamless output or GOG, found by md5): goes to the device once, as `tru.exe.unpacked.exe` in the
  game folder. Steamless is a Windows program and some stages of the exe need clang, so without it the device could not
  raise its `tru.exe` to a new stage by itself. With `build-copy` it is part of the build export (role `original`, not in the
  install record); before the device builds itself `tru_recv.py --own-exe` asks whether an exe is there and writes the one of
  the PC (`--pc-game`) only when none is, never over another file. When the PC too has only the Steam `tru.exe`, it unlocks a copy
  first, like an install here ("Missing tools": Steamless of this PC, or the fixed release with `--fetch-tools`; the window names
  it in its question). An unlocked exe named in the settings (Steamless output, here `--pc-exe`) is taken first. Where that is not
  possible (a Linux PC, no permission, no game folder here) and the device has nothing but the Steam `tru.exe`, the run stops before the Xbox files and the installer are copied (step `own exe`, reason
  `Gui.Reason.unlock`). The exe never leaves the player's own devices.
- **ModLoader**: the window passes `--modloader` unless "never download" is set. For "this PC builds" the option goes to the
  build only when the device's game folder has no ModLoader (its own version stays), then both files come with the build.
- **Registry values of extras** belong to the device: `build-copy` passes `--registry-later`, so the build only notes them in
  the install record (`pending`) and the registry of the PC is not touched (before, the values were set on the PC).
  `build import --apply` sets them there after the md5 check (`tru_extras.settle()`) and records the old value; over an
  earlier build the first old value stays, and values only that build had are put back. When they cannot be set there (see
  "Linux and the Steam Deck"), the import stops before it copies anything. After copying by hand
  `install_dlc.py --game G --extras-only --extra ID` on the device sets them (`COPY_TO_GAME.txt` says so); until then the
  check and `--verify` name them.
- **Installed already**: pc-copy and `device_run` (the window's "the device builds itself") first read the install record on the
  device (`tru_recv.py --record`). When it has the id of this build, the setup check there compares the md5 of every file;
  `tru_remote.install_to_do()` then applies the rules of `install_dlc.py`, ModLoader, `tru.exe` and the end credits included.
  Nothing to do = the run ends there, before a build and before the Xbox files are sent. What this PC cannot know counts as
  something to do: a record without an id, or optional Xbox files that are only on the device. Credits of the main game that stand
  in there are something to do when their `.wmv` is among the Xbox files now; on the device `tru_recv.py --find` looks. The
  QuickCheck of the window asks the same (about 2.3 GB are read there, only when the id is this build's).
- **pc-copy**: state → `tru_setup.py build-copy --target-state` into `<work>/build` (the PC's game folder is only
  read) → `build export` into a new `<work>/export_<time>` → copy to the device → finish. Where the
  build goes first on the device (`tru_recv.py --upload-place`, unless `--dest` is given): `trudlc_build` next to the game
  folder, so it is written only once and `build import --apply --move` renames the files into place; the home folder
  (`~/trudlc_build`) when an unfinished upload lies there, when the folder next to the game is on another drive or not
  writable, or when a `trudlc_build` there is not the installer's. The game folder changes only after the md5 check of the
  whole build, as before, and every replaced file is kept. Before the copy `tru_recv.py --same-files` compares the build
  with the game folder there (size, then md5); only files that differ are sent, and `build import --partial` accepts that
  the others are missing in the export as long as the game folder still has them with the right md5. The window uses it for "This PC
  builds, then copies the build to the device". The upload folder goes again afterwards: before the copy
  `tru_recv.py --mark-upload` writes the marker `.trudlc_upload` into it ("owned": the folder is made now, or was there
  with only a build export of an earlier run); after `build import --apply` with its md5 check of every file
  `tru_recv.py --remove-upload` removes the folder, only when its name is `trudlc_build`, it is no link, the path has
  no wildcard, the marker says owned and it holds only files the build export lists (checked again right before the
  removal: a file somebody put there keeps the whole folder; the files of earlier exports, named in the marker, are the
  installer's own). A log line says what happened (MB freed, or why it was kept). When the copy or
  the import stops, the folder stays and the next run sends only what is missing. On the PC `<work>/build` and
  `<work>/export_<time>` go too, but only after the whole run worked (import, md5 and the check there): only folders this
  run made itself, listed right after they were finished; a folder from before the run, a file that came in later or a
  linked folder inside keeps it, and a log line names the reason. The archives in `build` are hard links: only that name
  goes, the game folder's files stay. After a stop, or with `--keep-build`, both stay.

Every remote step prints its output live into the log (`device: ...`). After 30 s without output a line says what runs
and for how long (`<step>: still running on the device, N s without output (M s in all)`); a step over its limit
(check 5 - 15 min, import 30 min, the build on the device 6 h) stops only its own ssh and says that the step on the
device may go on. The window and `logged_main` write one log file per run with both sides' lines.

## Keep awake (`scripts/tru_awake.py`)

- **SteamOS / Linux**: the build and the receiver run under an idle:sleep lock - `systemd-run --user ... systemd-inhibit
  --what=idle:sleep` (works from an ssh session), else plain `systemd-inhibit`. Without systemd-inhibit a warning names
  the cause: Steam puts the device to sleep after 1 h without input, also on mains power. The lock is given back when
  the run ends (pipe closed, no process killed).
- **Windows**: `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)` while the build runs, reset at the end. The
  power plan is only read (`powercfg`, standby on AC); when it is shorter than the estimated build a warning says so.
  Nothing in the power plan is changed.
- `install_dlc.py` holds the lock for the whole run and prints what it did; `TRU_KEEP_AWAKE=off` turns it off;
  `python -I scripts/tru_awake.py status [--estimate-s S]` shows the state.

## Tests

    python -I scripts/tru_modloader.py --selftest  ModLoader step: made-up release file, no network
    python -I scripts/tru_tools.py --selftest      the download lock, ffmpeg / Steamless from made-up archives, unlocking on a
                                                   copy, the exe way and the check with them; no network, no real program
    python -I scripts/tru_update.py --selftest     made-up feeds, no network
    python -I scripts/tru_proton_reg.py --selftest a made-up prefix, Proton and runtime: one import, read back, nothing else
                                                   changed, every failure ends with the old user.reg; an extra with it
    python -I scripts/tru_extras.py --selftest     extras backend: choose / fetch / SHA-256 / gate / install / verify / remove, data kit
    python -I scripts/tru_find.py --selftest       Steam (two libraries, Proton prefix), Heroic GOG, DLC search, Deck, ffmpeg XMA
    python -I scripts/credits_convert.py --selftest   end credits: a made-up movie written and read back, the stand-in
    python -I scripts/tru_wizard.py --selftest     end to end: a changed pack stops before writing; install core + default
                                                   extra; verify sees a changed file; extras off / on; restore gives the folder back
    python -I scripts/tru_setup.py --selftest      Windows / Linux / Flatpak / SD card / Heroic layouts, Xenia and plain DLC,
                                                   hash lists + kit relation, record, extras, fake /proc, a dummy process
                                                   closed and forced, build-copy staging, language files, Steam put
                                                   tru.exe / binkw32.dll back (steam_restored)
    python -I scripts/tru_native.py --selftest     native library: a server on this PC; no release, no / yes, --yes, --offline, wrong
                                                   bytes, a library that does not load, one that works, the pins of this repository
    python -I scripts/tru_setup_gui.py --selftest  the window built hidden in every language and theme: status, credits, the
                                                   steps and times of the three kinds of runs, the message window, the
                                                   kit missing, the choices at the next start, an install through the
                                                   run thread with its programs replaced, "Show more", settings tabs,
                                                   saving gui_ keys (a throw-away file),
                                                   system theme order, install flags, a device over ssh (no host / not
                                                   allowed / ways / QuickCheck / result, Install with the device
                                                   functions replaced), the height with "Show more"; [--shots DIR
                                                   --close-after S] PNGs
    python -I scripts/run_log.py --selftest        log folder choice, file name, output / exit message in the log
    python -I scripts/tru_platform.py --selftest   device kind by CPU name, encoder backend + reference, build estimate, place
    python -I scripts/tru_remote.py --selftest     receiver, copy + resume after a cut stream, stall, QuickCheck, state,
                                                   finish, install, pc-copy on a made-up game folder (fake ssh in Git
                                                   Bash / sh; SKIPPED without one)
    python -I scripts/tru_login.py --selftest      first login: the helper for the password, a new device, the key (made-up device)
    python -I scripts/tru_awake.py --selftest      Windows execution state, powercfg standby, systemd lock and fallback
