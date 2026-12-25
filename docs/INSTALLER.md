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
| `scripts/lang/tru_setup.<code>.json` | its texts, one file per language (English is the reference) |
| `scripts/tru_extras.py` | extras backend (`extras/README.md`, section Installer) |
| `scripts/tru_modloader.py` | `--modloader`: ModLoader v1.2 into a game folder that has none (given file, cache or download, SHA-256 checked; the game's own `binkw32.dll` is renamed, not lost) |
| `scripts/tru_tools.py` | `--fetch-tools`: a missing ffmpeg / Steamless as a fixed release, SHA-256 checked, into `build/tools`; unlocks a copy of the Steam `tru.exe` (section "Missing tools") |
| `scripts/tru_update.py` | is there a newer installer or extra? Reads the feed named in `docs/data/installer_version.json` (empty = no check) and compares it with `docs/data/extras_manifest.json` (written by `tools/extras_manifest.py`); installs nothing |
| `scripts/tru_native.py` | the ready-made native library of a release: status, download, pins (section Native library) |
| `docs/data/native_library.json` | its pins: release, file per platform, size, SHA-256 |
| `scripts/requirements-installer.txt` | the modules, pinned by version and SHA-256 (`tools/installer_pins.py` writes it) |
| `docs/data/exe_hash_list_known.tsv` | exes the chain list does not have (Steamless without `--realign`, kit exes, test exes), with source |

The first word after the launcher picks the front end: `install.bat check` / `./install.sh check` runs the setup check (on Linux and macOS with any Python 3.8+, no venv, no modules), `build-copy` builds for
another machine; anything else goes to `install_dlc.py` as before.

## Build plan instead of a kit (`docs/data/install_plan/`)

When the repository has a build plan, the installer needs no kit: without `--kit` it uses the plan. Without a plan nothing changes, the
kit is used as before. The plan belongs to one build and is made from the kit of that build with one script; the one in
the repository is of `B333_startscene` with exe stage 57 (id `8026b299`).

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

    python -I scripts/tru_setup.py check [--game G] [--dlc D] [--tu T] [--kit K] [--json] [--lang en|de|it] [--quick] [--no-exe]

Read only. It finds the game like `tru_find.py` and also on SD cards (SteamOS 3.5+ mounts a card at
`/run/media/<user>/<label>` or `/run/media/<user>/<uuid>` and keeps the old `/run/media/mmcblk0p1` as a link; a
library on a card is also listed in `libraryfolders.vdf`), reads `tru.exe` and every `tru.exe.*` backup against both
hash lists, compares the exe stage with the kit's exe (an exe newer than the kit is reported as newer, not as an
older build), checks the install record file by file, looks for `tru.exe` running from the game folder (Windows:
process list with the full image path; Linux / Proton: `/proc/*/cmdline`, Wine `Z:\` paths included), checks the
Xbox files (plain folder or the Xenia layout `content/<profile>/534307EC/00000002/...`; EmuDeck keeps it in
`<romsPath>/xbox360/content`, `romsPath` from `~/.config/EmuDeck/settings.sh`, default `~/Emulation/roms`), the
environment (Python, venv, tkinter, the pinned modules, ffmpeg with XMA, free space) and lists the extras. `--json` gives schema `tru_setup/1` (described at the top of the script; new keys may be added,
existing keys keep their meaning) - the interface for other front ends. Exit 0 = nothing blocks an install.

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
language (`--lang de|it`) from `stages.exe_way.msg` (code + arguments: md5 values and file names stay as they are,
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
evermeet.cx build).
`install_dlc.py` stops before the build with the same advice when numpy, bsdiff4 or ffmpeg with XMA is missing (the
game folder is not changed).

"ffmpeg with XMA" means the decoder `xma1` (`ffmpeg -decoders`); `xma2` is not needed. Every XMA stream the build
decodes is a RIFF with format tag 0x165 (XMA1): the `.mul` channels and the language files through
`tools/mul_audio.py` `riff_xma1_mono()`, the Wave sections as the Xbox DRM carries them - all 20 148 Xbox Wave
sections of the 137 kit files with Wave audio are tag 0x165 (none 0x166 = XMA2), and ffprobe reports `xma1` for both
kinds (counted 2026-12-21 on the current kit and the Xbox packages). The setup check (`tru_find.XMA_DECODERS`) and
`install_dlc.py` (`audio_fill.ffmpeg_ok()`) ask for exactly this decoder.

Text in German / Italian: the ModLoader state (`Setup.ModLoader.<code>`), the migration reasons (`Setup.MigReason.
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
the EmuDeck ones). Files lying directly in a `.../534307EC/00000002/` or `000B0000/` folder that start with `LIVE`,
`PIRS` or `CON ` are Xbox packages Xenia did not extract (`dlc_packed`: choose Extract in Xenia's content list).

Closing the game: `close_process()` asks first (Windows: `WM_CLOSE` to its windows, Linux: `SIGTERM`), waits up to
15 s and forces only after a second question. It only closes `tru.exe` running from the chosen game folder; in test
mode (`--selftest`, `TRU_SETUP_TEST_MODE=1`) only processes the test started itself.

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
`{"files": {path: md5}}`); with it each listed file says why (missing, or the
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
  with `--fetch-tools`. With `--yes` alone and with `--offline` nothing is downloaded.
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

`install_dlc.py` (also the wizard) and `tru_setup.py` write one log per run:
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
player allows it: `--fetch-tools` (`install_dlc.py`, the wizard, `build-copy ... -- --fetch-tools`) or the question of the wizard.
`--offline` wins over it.

| Tool | Release (fixed in the code: address, size, SHA-256) | Where from | Where |
|---|---|---|---|
| ffmpeg | 9.0.2 essentials, 114.8 MB | github.com/GyanD/codexffmpeg (gyan.dev) | Windows x86_64 |
| ffmpeg | n9.1-7 linux64-gpl, 64.5 MB, tag `autobuild-2026-11-30-12-45` | github.com/BtbN/FFmpeg-Builds | Linux / SteamOS x86_64 |
| Steamless | 3.1.0.5, 0.6 MB | github.com/atom0s/Steamless | Windows |
| ModLoader | v1.2, 1.3 MB (`scripts/tru_modloader.py`, `--modloader`) | github.com/TombRaiderModding/ModLoader | everywhere |
| `trufast`, the native library | the release `docs/data/native_library.json` names, 0.2 MB (section "Native library"); none yet | this repository | Windows, Linux x86_64 |

The SHA-256 values are the ones GitHub shows for the files; for Steamless and ModLoader, where it shows none, the ones of
the tested files. BtbN deletes its daily builds after 14 days and keeps the last one of a month for two years: this is one
of those (until the end of November 2028), so a newer release has to replace it before. The decoder check below decides on
the player's device. macOS: only explained.

What happens: download into `build/tools`, SHA-256, unpack only what is needed (`ffmpeg`, `ffprobe`; Steamless whole), try
it (ffmpeg must have the decoder `xma1`), then the folder gets its name (`ffmpeg-9.0.2`). A wrong checksum, a broken
download or a program that does not work leaves nothing behind. An archive the player puts into `build/tools` himself is
taken without a download, also with `--offline`. With `--check` the tools are downloaded too (the inputs are checked with
them); the game folder is not touched.

`python -I scripts/tru_tools.py` shows what is there and what would be downloaded, with `--fetch` it does that now.

**Taking ModLoader out again** is done by hand, `--restore` leaves it: move `ModLoader.asi` and `binkw32.dll` out of the game
folder and give `binkw32.dll.before_trudlcport_<time>` its old name `binkw32.dll`.

**Steam's `tru.exe`** (Windows): when only it is there, the installer runs Steamless itself (`--quiet --realign`) on a copy
in `build/tools/unlocked`. Only a result with the md5 `56d1ce2d...` is used and kept there for the next time; the game
folder is only read. The Steamless of the PC is tried first, the fixed release when that one does not give this md5. On
Linux it stays by hand: Steamless is a .NET Framework program and has not been tested under Wine.

The question before a download is one for everything that is missing: name, version, size, source. The wizard asks once;
`--yes` alone downloads nothing, `--yes --fetch-tools` does. The setup check gets `--fetch-tools` too: a tool the install
downloads is a note (`fetch_tool`) and stands in `fetch[]`, not a problem.

Tests never reach the network: `tru_find.test_lock()` (the self-tests of the installer scripts that download or install run
inside it) sets `TRU_TEST_LOCK`, with which each download function refuses, and `TRU_TOOLS_DIR`, an empty folder in place of
`build/tools`; child processes inherit both.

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
copy later. `--restore` renames the movies the installer made. Self-test with a made-up movie:
`python -I scripts/credits_convert.py --selftest`.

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
6. Extras, only when the release offers some (`OFFERED` in `scripts/tru_extras.py`; RC1: none): title, description,
   category, authors, release state; the default ones ticked, cheats hidden unless `--allow-cheats`.
7. `install_dlc.py --check-inputs` (seconds: Xbox files, archives, exe, tools, extras; the action "check only" runs `--check`,
   which builds every file once), a last question, the install, `install_dlc.py --verify`; how to undo. When the kit's
   build is installed already, the wizard verifies it first: intact -> it asks whether to install it again (default
   no: "nothing to do"); a changed file -> it installs again.

`install_dlc.py` itself does the same without asking: the same build installed with the same choices (DLC 1 only,
languages, no `--extra` / `--no-extra` / `--exe-source`) and every recorded file intact -> "nothing to do", exit 0,
nothing installed. `--reinstall` installs it again anyway.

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
  language stay in the old prefix, nothing was copied. Copying the
  saves / settings over is a later step.
- Steam as a Flatpak sees an SD card or another drive only with a permission: the check names the command
  (`flatpak override --user --filesystem=<card> com.valvesoftware.Steam`, note `flatpak_cards`) and runs nothing.
- Steamless (Steam exe) is a Windows program: run it under Wine / Mono or on a Windows PC once; the GOG exe needs no
  Steamless.
- ffmpeg: `--fetch-tools` (section "Missing tools"), the distribution's package, or on SteamOS (read-only system) the static build ffmpeg.org links
  (https://github.com/BtbN/FFmpeg-Builds/releases, `ffmpeg-master-latest-linux64-gpl.tar.xz`) unpacked in the home
  folder; pass `--ffmpeg <path>/bin/ffmpeg`.
- Extras that set registry values (TruDoF) are refused on Linux for now (the Proton prefix registry is not written).
- Line ends: `.gitattributes` keeps every `*.sh` at LF, so a folder cloned on Windows (Git for Windows defaults to
  `core.autocrlf=true`) or packed there with `git archive` runs `install.sh` after copying it to the Deck; with CRLF it
  stopped at line 18 (`set: -: invalid option`). A Windows clone made before keeps its CRLF copies after `git pull`
  (unchanged files are not written again): `git rm --cached -q -- '*.sh'`, then `git checkout HEAD -- '*.sh'` in that
  clone writes them with LF (local changes to the `.sh` files are lost); copy the folder again afterwards.
- macOS: `install.sh` knows the uv assets for Apple silicon and Intel, but their SHA-256 are not pinned yet, so it
  asks for a Python 3.12 - 3.14 instead; `scripts/requirements-installer.txt` has no macOS wheels yet. The setup check
  runs with any Python 3.8+. macOS builds only (`build-copy` from a copy of the game files).

## Tests

    python -I scripts/tru_modloader.py --selftest  ModLoader step: made-up release file, no network
    python -I scripts/tru_tools.py --selftest      the download lock, ffmpeg / Steamless from made-up archives, unlocking on a
                                                   copy, the exe way and the check with them; no network, no real program
    python -I scripts/tru_update.py --selftest     made-up feeds, no network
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
    python -I scripts/run_log.py --selftest        log folder choice, file name, output / exit message in the log
