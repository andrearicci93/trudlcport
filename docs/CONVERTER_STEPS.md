# Converter build steps: how to add your own step

The Windows installer front end (`installer/windows/Invoke-TruConverter.ps1`, window `Show-TruConverter.ps1`, start
`Start-Installer.bat`; "converter" is its working name) runs a chain of build steps. The steps are **data, not
code**: `installer/windows/converter/steps.psd1` lists them in their order. To add a process you add one table there;
the machine (`converter/TruConverterChain.ps1`) finds it, checks it, runs it, records it in `state.json` and shows it
in the window. No PowerShell code needs to change.

The installer is PowerShell; the conversion stays Python. Every Python tool of this repository (`scripts/install_dlc.py`,
the guards of `scripts/build_exe.sh`, `tools/mesh_tables_build.py`, ...) runs unchanged as a process of its own, with
its output in the log, its exit code checked and a watchdog; the installer finds the tools, asks, starts, checks and
records, and it never replaces a Python tool.

| File (`installer/windows/`) | What it is |
|---|---|
| `Start-Installer.bat` | double-click start: opens the window |
| `Invoke-TruConverter.ps1` | the engine: checks, tool install, build steps, install / verify / restore, extras, troubleshooting (terminal face) |
| `Show-TruConverter.ps1` | the window (WPF; English / German / Italian, light / dark); runs the same engine functions |
| `converter/steps.psd1` | the build steps (data) |
| `converter/TruConverterChain.ps1` | the machine that reads and runs the steps |
| `converter/TruConverterExtras.ps1` | the extras reader, gate (`tools/extras_check.py`), install / verify / remove |
| `lang/TruConverter.<language>.xml` | window texts |
| `tru_converter_imports.py` | read-only check: Python version and which packages of `requirements.txt` import |
| `tru_converter_gog_exe.py` | the GOG step: `gog_to_steamless()` of `scripts/install_dlc.py` as a step of its own |

## 1. What the machine does with a step

- Steps run in file order. `DependsOn` may only name earlier steps.
- A step is **done** only when every command returns an allowed exit code, every output file was written in this run
  and every md5 / gate check passes. Otherwise it is **failed** and the steps that depend on it are **blocked**.
- A failed step that is not `Optional` stops the install at the end; an optional one does not.
- The next run skips a done step when its definition, its inputs (paths, sizes, times of the files in its command
  lines) and its outputs are unchanged, and no step it depends on ran again.
- Every step gets its own empty work folder `{Step}` (`<work folder>\chain\<id>`) with a scratch folder `{Tmp}`.
- Long commands print their output live; after `-WatchdogSeconds` without output the log says where it waits; after
  `TimeoutSeconds` the step fails (the process is never ended by the converter).
- The game folder is written **only** by the builtin step `Install` at the very end, after one question: every
  replaced file is kept with a time suffix, `-Restore` undoes it, `-Verify` checks it. The install record is
  `trudlcport_install.json` in the format of `scripts/install_dlc.py`, so `install_dlc.py --verify` / `--restore`
  work on it too.
- **The running game**: before the game folder is written (install, restore, extras install / remove), a `tru.exe`
  that runs from that folder is closed after a question (as its window would close; up to 15 s, a line every 3 s).
  Only if it still runs, a second question ends exactly that PID (`Stop-Process`). No other process is touched: a
  `tru.exe` of another folder is only reported; one whose path cannot be read is reported and nothing is written.
  `-WhatIf` only says it. The rule for the installer's own tool processes stays: reported, never ended (above).

Modes: no switch = check + plan (nothing runs); `-Build` = run the build steps in the work folder; `-Install` =
`-Build` + install; `-Apply` = install missing tools + `-Install`.

## 2. Fields of a step

| Field | Needed | Meaning |
|---|---|---|
| `Id` | yes | unique, lower-case letters, digits and `-` (e.g. `dlc-audio`) |
| `Title` | yes | English text for the terminal and the log |
| `Run` | yes* | list of commands, run in order (see below) |
| `Outputs` | no | files the step writes, relative to `{Step}`; each must be written in this run |
| `Check` | no | `ExitCodes = @(0)` (default 0), `Md5 = @{ 'file' = 'md5' }` (a list of md5 values = any of them), `Gate = @{ Python = ...; Arguments = ... }` (one more command, exit 0 = pass) |
| `DependsOn` | no | ids of earlier steps |
| `Optional` | no | `$true`: a failure does not stop the install |
| `When` | no | `@{ ExeSourceKind = 'steam' }` (or `steamless`, `gog`) and / or `@{ Given = @('Kit') }` (placeholders that must have a value); otherwise the step is skipped |
| `Provides` | no | `@{ Name = 'file' }`: a file of `Outputs` that later steps use as `{File:Name}` |
| `Deliver` | no | `@{ 'file' = 'mods\x.drm' }`: a file of `Outputs` and its place in the game folder |
| `TimeoutSeconds` | no | default 1800 |
| `Phase` | no | `build` (default) or `install` (runs only with `-Install` / `-Apply`) |
| `Todo` | no | marks a placeholder: no `Run`, never runs, shows "not built yet (<text>)" |
| `Note` | no | free text for readers |

\* A step without `Run` is allowed when it only checks md5 values of existing files (`Check.Md5`).

A command is one of:

```powershell
@{ Python = 'tools/my_tool.py'; Arguments = @('fix', '{Step}\in.drm', '{Step}') }   # a .py of the repository (path from its root, "/")
@{ Tool = 'Ffmpeg'; Arguments = @('-i', '{Pack10}', '{Tmp}\a.wav') }                # Steamless, Ffmpeg, Ffprobe, RadVideo
@{ Builtin = 'CopyFile'; Arguments = @('{File:SourceExe}', '{Step}\tru.exe') }      # CopyFile; Install / VerifyInstall (Phase install)
```

Python scripts run with the converter's Python (the venv of the work folder with `requirements.txt`, else the Python
the check found) as `python -u -X utf8 <script> <arguments>`, working folder `{Step}`.

Placeholders: `{Repo}` `{Work}` `{Game}` `{Dlc}` `{Kit}` `{Step}` `{Tmp}` `{Python}` `{Ffmpeg}` `{Ffprobe}`
`{Steamless}` `{Rad}` `{ExeSource}` (the original exe the game check found) `{Pack10}` `{Pack11}` `{CreditsWmv1}`
`{CreditsWmv2}` (the DLC files the check verified by md5) and `{File:<name>}`. A placeholder without a value makes
the step fail with its name.

## 3. Example

A tool `tools/menu_images_build.py` that takes `pack10.000` and writes the converted menu images into a folder:

```powershell
        @{
            Id             = 'dlc-menu-images'
            Title          = 'DLC files: menu images (raw_image_convert)'
            DependsOn      = @('dlc-files')
            Run            = @(@{ Python = 'tools/menu_images_build.py'; Arguments = @('--pack', '{Pack10}', '--out', '{Step}') })
            Outputs        = @('dlc_outfit_costume_n.raw')
            Check          = @{ Md5 = @{ 'dlc_outfit_costume_n.raw' = '0123456789abcdef0123456789abcdef' } }
            Deliver        = @{ 'dlc_outfit_costume_n.raw' = 'mods\dlc_outfit_costume_n.raw' }
            TimeoutSeconds = 600
        }
```

Replace the placeholder step with the same `Id` (remove its `Todo`) or add a new one at the right place in the list.

## 4. Check and test

1. `powershell -NoProfile -File installer\windows\Invoke-TruConverter.ps1 -CheckSteps` - reads the step file only and
   lists every problem (unknown field, id twice, `DependsOn` on a later step, unknown placeholder, `{File:x}` that no
   earlier step provides, `Deliver` / `Provides` not in `Outputs`, ...). Exit 0 = good.
2. Plan: `Invoke-TruConverter.ps1 -DlcDir <folder>` shows every step with its command line, nothing runs.
3. Build: `Invoke-TruConverter.ps1 -DlcDir <folder> -Build [-SkipSteps a,b]` runs the steps in the work folder only.
   The log is `<work folder>\logs\Invoke-TruConverter_<time>.log`, the results `<work folder>\chain\<id>\`.
4. Window text: add `<text key="Step.<id>">...</text>` to `installer/windows/lang/TruConverter.en.xml` (and the other
   languages); `Show-TruConverter.ps1 -CheckLanguages` lists a step without its text. Without it the window shows the
   `Title`.
5. Your own test chain: a step file anywhere, `-StepsFile <file>`; Python paths starting with `./` are next to that
   step file (small test scripts).

## 5. Extras (optional features on top of the core)

The converter reads the extras manifests of the upstream format (`extras/<id>/extra.json`, `extras/README.md`, issue
#115; built against `extras-base` commit `a266bfc3`). Only `converter/TruConverterExtras.ps1` reads the JSON fields
(`ConvertTo-TruExtra`); everything else uses the object it returns, so a format change is one change there. A manifest
that `tools/extras_check.py` would reject (missing `authors` / `license`, `source.commit` not 40 hex characters,
unknown category, ...) is listed with its problems and never handed to the gate. Unknown fields are an info only.

The same functions run in the terminal and in the window (group "Extras": one switch per extra with name, version,
category, authors and licence, default, a status dot and a tooltip with what the manifest says was tested; cheats in
a group of their own, never ticked at start; buttons Check / Install / Verify / Remove).

| Command | What it does |
|---|---|
| `-ListExtras [-GameDir <folder>]` | every manifest: category, default, authors, licence, pinned source, sites, files, tested, problems; with a game folder also what is installed |
| `-CheckExtras [-Extras a,b]` | runs `tools/extras_check.py` on the installed `tru.exe`; released = every site `match`, no `overlap`, no `clash` with another chosen or installed extra (`near` = info); otherwise the tool's line is shown |
| `-Extras a,b` | plan: the gate plus what would be installed |
| `-Extras a,b -Install` | installs released extras after one question: the files next to `tru.exe`, a file already there is kept as `<file>.before_trudlcport_<time>`, record `trudlcport_extras.json`; `tru.exe` is hashed before and after |
| `-Extras a,b -Verify` | the installed files of these extras against the record |
| `-Extras a,b -Restore` | removes them: their files get `.removed_<time>`, files they replaced come back, then `tru.exe` is compared and the core record (if any) is verified |
| `-ExtrasDir <folder>` | another extras folder (default `extras/` of this repository; the gate and the exe patch catalogue are taken from the same repository folder) |
| `-FetchExtraSites` | lets the gate download site lists named by `source.sites_path` (`--fetch`) into `<work folder>\extras\cache`; without it only that cache is read and such an extra is `unresolved` |
| `-WhatIf` | says what would change, changes nothing (also for the core) |

Rules: an extra never changes a core file (`tru.exe` and its backups, `binkw32.dll`, the install records, any file of
the core record are refused); an extra that is already installed is not installed again (remove it first); `-Extras
all` installs no cheat (a cheat only by its id); in test mode (`-TestMock`) the converter writes only below the
mock's `testGameRoots` and never into a found Steam / GOG install, and `-FetchExtraSites` is refused.

Open (marked `# TODO:` in the code, "not built yet" in the run):

- **Plugin files**: the manifest names the files and, once the author publishes a release, `source.asset {name,
  sha256}`. Downloading that asset at the pinned commit and checking its SHA-256 is not built yet; until then only a
  local folder `-ExtrasFilesDir <folder>\<id>\<file>` (an own build) can be installed, without a source sum.
- **Registry values** of an extra (`registry`): not built yet (no manifest uses them so far).
- Core and extras in one run (component selection of the installer plan in #113): today two runs, `-Install` for the
  core and `-Extras ... -Install` for the extras.

## 6. One file for the player

A player starts one file, `installer/windows/Start-Installer.bat` (the window; the terminal face is
`Invoke-TruConverter.ps1`) - everything else (Python and its packages, ffmpeg, Steamless, the build steps, the extras)
is fetched or checked by the installer. PowerShell is used because it comes with Windows (5.1 on every Windows 10 /
11); nothing has to be installed before the first start. The installer starts the Python tools; it does not become
one, and Python is not used as the installer.

## 7. Troubleshooting report

`-Diagnose [-IncludeDumps] [-NoZip] [-SkipFps]` runs `tools/win_diag/Get-TruDiagnosis.ps1` (read only: system, game
folder, saves, crashes, frame rate while the game runs) with the game folder of `-GameDir` or of the last converter
run, and prints the paths of the report and of the zip to send. The window has the same as the button
"Troubleshooting" (with "Open folder" afterwards).

## 8. Settings file of the Python tools

A run that builds or installs (`-Build`, `-Install`, `-Apply`) writes the folders it used into `trudlc.settings.json`
of the repository (the file `tools/settings.py` reads; another file: `-SettingsFile` or `TRUDLC_SETTINGS`):

| Key | Value |
|---|---|
| `game_dir` | the confirmed game folder |
| `xbox_dlc_dir` | the folder given with `-DlcDir`, once `pack10.000` or `pack11.000` was verified below it |
| `out_dir` | the work folder of the installer |
| `python` | the Python of the build steps (the venv of the work folder, else the Python the check chose) |

Other keys and comments of an existing file stay; the file before the change is kept as
`trudlc.settings.json.before_trudlcport_<time>`; the file is written as UTF-8 without BOM (`json.load` refuses a
BOM). A key the run does not know (no game confirmed, no DLC folder) is left as it is. Without `-Build` / `-Install`
/ `-Apply`, and with `-WhatIf`, the run only says what it would write; in test mode (`-TestMock`) it writes only a
file named with `-SettingsFile`. Check the result with `python -I tools/settings.py --check`.
