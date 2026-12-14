<#
.SYNOPSIS
    trudlcport converter for players, version 0.5: pre-check of tools, game, DLC files and disk space; with -Apply
    missing tools are installed after a question per tool; the build steps of converter\steps.psd1 run in the work
    folder (-Build), their results go into the game folder only at the end, after a confirmation (-Install / -Apply),
    with a backup of every replaced file (-Restore undoes it, -Verify checks it). Optional extras (upstream manifests
    extras/<id>/extra.json): -ListExtras, -CheckExtras, -Extras <ids> with -Install / -Verify / -Restore. Terminal
    face; the window Show-TruConverter.ps1 runs the same functions (one engine, two faces).

.DESCRIPTION
    Working name, the converter frame is not final. Without -Apply / -Build / -Install nothing is changed (like 0.1):
    every check runs and the plan says what would happen, step by step. With -Apply every missing tool gets the
    question "Install / Use a path / Skip / Stop".
    -NoRun only defines the functions and tables (dot-source: . .\Invoke-TruConverter.ps1 -NoRun), for the window and
    for tests.

    Build steps (0.4): the steps are data, not code - converter\steps.psd1 lists them (id, title, commands with
    placeholders for the game / DLC / work folder, outputs, md5 / exit code / gate checks, dependencies, optional,
    files for the game folder). converter\TruConverterChain.ps1 reads, checks and runs them; how to add a step:
    docs/CONVERTER_STEPS.md. A step is done only when its checks pass; state.json keeps every step, a later run skips
    done steps whose definition, inputs and outputs are unchanged. Parts that are not built yet (issue #106) are
    placeholder steps that say "not built yet". The game folder is written only by the step Install at the end.
    Modes: (none) = check + plan; -Build = run the build steps in the work folder; -Install = -Build + install into
    the game folder; -Apply = install missing tools + -Install; -Verify / -Restore = check / undo the last install;
    -CheckSteps = check the step file only.

    Extras (0.5, frame for the upstream manifest format of #115, which may still change; built against extras-base
    a266bfc3): converter\TruConverterExtras.ps1 reads extras\<id>\extra.json into one internal object per extra (only
    that reader knows the JSON fields: authors, license, pinned source, category incl. cheat, sites or sites_path).
    -ListExtras lists them; -CheckExtras runs the upstream gate tools/extras_check.py on the installed tru.exe (released
    = every site "match", no "overlap", no "clash"); -Extras <id,id> -Install installs released extras next to tru.exe
    (backup of a file already there, record trudlcport_extras.json, tru.exe hashed before and after: an extra never
    changes a core file), -Extras <ids> -Verify checks their files, -Extras <ids> -Restore removes them and puts back
    what they replaced. -Extras <ids> alone = plan; "all" never includes a cheat for an install. Not built yet:
    downloading the plugin binary (source.asset; until then -ExtrasFilesDir gives a local folder), registry values.

    Troubleshooting (-Diagnose): the read-only script tools/win_diag/Get-TruDiagnosis.ps1 of this repository runs as
    its own process with live output (system, game folder, saves, crashes, frame rate while the game runs); the game
    folder comes from -GameDir or from the last run of the converter (state.json "game"). The window has the same as a
    button.

    Settings file: a run that builds or installs (-Build / -Install / -Apply) writes the folders it used into
    trudlc.settings.json of the repository (keys of tools/settings.py: game_dir, xbox_dlc_dir, out_dir = the work
    folder, python), so the Python tools started later by hand find the same folders. Other keys of an existing file
    stay as they are; the file before the change is kept as trudlc.settings.json.before_trudlcport_<time>.

    The running game: before the game folder is written (install, restore, extras install / remove), a tru.exe that
    runs from that folder is closed after a question (as its window would close, up to 15 s with a line every 3 s);
    only if it still runs, a second question ends exactly that PID with Stop-Process. No other process is touched: a
    tru.exe of another folder is only reported, one whose path cannot be read is reported and nothing is written.
    -WhatIf only says it. The installer's own tool processes (winget, pip, Python) keep their rule: a silent or slow
    one is reported, never ended. Test mode: the game process is simulated by the mock ("gameProcess"), a real one is
    never closed or ended.

    The Python side stays as it is: every Python tool (scripts/install_dlc.py, the guards of scripts/build_exe.sh,
    tools/mesh_tables_build.py, ...) runs as its own process with a log, its exit code and a watchdog; this script
    only finds the tools, asks, starts, checks and records.

    Test mode (-TestMock): a safety catch refuses every write into a game folder that is not below a folder the mock
    lists under "testGameRoots", and every found Steam / GOG install; winget, the GitHub API and downloads the mock does
    not list are refused as before.

    Versions (project rule): a minimum version only where a function needs it (Python 3.9, ffmpeg 3.0
    for the XMA1 decoder, Steamless 3.1.0.0 for Steamless.CLI.exe with --realign); RAD Video Tools by a function check
    (the Binkc / BinkMix command lines in radvideo64.exe), not by a version number. Any other or newer version is only
    an info "tested with ...", never "missing" and never a stop. The converter stops only for a wrong DLC file (md5)
    and for a missing original tru.exe.

    Steps (each with a progress bar and an info line):
      1. Header: banner, version, log path, mode.
      2. Tools: Python (3.9 or newer) and the packages of requirements.txt (import check with a script file), ffmpeg,
         Steamless (Steam only), RAD Video Tools (end credits). Search order: parameter path, PATH, known folders
         (Program Files, the per-user local program folder, WinGet packages), own bin folder.
      3. Game: Steam (registry SteamPath, libraryfolders.vdf, appmanifest_8140.acf, installdir) and GOG (registry
         GOG.com\Games, gameName "Tomb Raider: Underworld"). The folder must be confirmed (-GameDir skips that).
         tru.exe and its backups are sorted by md5 into four stages: original (Steam v1.1, Steamless output, GOG) /
         converted by this converter (md5 the converter wrote, recorded in state.json, and an original backup) /
         unknown exe with an original backup (warning) / no original (missing). ModLoader is checked in the game folder.
      4. DLC files: pack10.000, pack11.000, credits_DLC1.wmv, credits_DLC2.wmv anywhere below -DlcDir, checked by size
         and md5. A wrong file is "missing" and stops the run before any install: data would be missing otherwise.
      5. Space: free space on the drive of the work folder (and the game drive) against an estimate.
      6. Install (with -Apply) or plan (without): per missing tool, in this order of ways: winget (user scope where
         possible) -> GitHub release (asset digest, into the own bin folder of the work folder, no admin) -> homepage
         last (by hand, with a clear hint). Python packages go into a venv in the work folder, never into a system
         Python: pip download (newest versions that fit requirements.txt, wheels only), the SHA-256 rule per wheel
         against the digest PyPI publishes, then pip install --require-hashes --no-index from exactly these files.
         Python, ffmpeg and Steamless are checked against their minimum version (older = missing); ffmpeg also for
         the decoders, encoders, formats and ffprobe.exe this project uses, RAD Video Tools for its Binkc / BinkMix
         command lines. Another version than the tested one is an info only.
         Steamless is offered as Steamless.CLI.exe --quiet --realign <exe>; only that call gives the Steamless output
         56d1ce2d... (without --realign the output is 2d3d469f..., reported in yellow).
      7. Build steps (plan without -Build / -Install / -Apply): the steps of converter\steps.psd1 in their order; with
         -Install / -Apply the install steps at the end copy the results into the game folder after one question.
      8. Summary: one row per item, ready / missing / warning; exit code 0 = ready, 1 = something is missing,
         2 = error.

    SHA-256 rule (never a hard stop):
      (a) a sum of this project for the tested version: a different file = info "not the tested version",
          the run goes on;
      (b) the source's sum for exactly this file (GitHub asset digest, PyPI digest): a different file = warning, default answer
          No, the file is used only after an explicit yes (-Yes does not count);
      no source sum: warning, the file is used after a confirmation (unless it matches the tested sum of (a)).
      -VerifyFile / -VerifySha256 run case (b) on a file of your choice.

    Resume: state.json in the work folder keeps every step (pending / running / done / failed / skipped, time,
    result, data). A second run skips install steps that are done and still valid (tool still there, same version),
    tries failed and interrupted (running) steps again and does not hash DLC files again whose path, size and time
    are unchanged. -Fresh ignores state.json.

    Watchdog: no step waits silently. winget, pip and downloads print their output or a sign of life; after
    -WatchdogSeconds without output the run says where it waits; after -InstallTimeoutMinutes it stops waiting and
    reports the process (never ended by the converter).

.PARAMETER GameDir
    Game folder (with tru.exe). Skips the search and the confirmation.
.PARAMETER GameSource
    Which found install to offer first: Any (default), Steam or GOG.
.PARAMETER DlcDir
    Folder with your Xbox 360 DLC files (searched with all subfolders). Asked for when missing (interactive only).
.PARAMETER WorkDir
    Work folder (state.json, logs, bin, venv). Default: the folder trudlcport-work next to this script.
.PARAMETER PythonPath
    python.exe to use (file or folder).
.PARAMETER FfmpegPath
    ffmpeg.exe to use (file or folder).
.PARAMETER SteamlessPath
    Steamless.CLI.exe to use (file or folder).
.PARAMETER RadVideoPath
    radvideo64.exe to use (file or folder).
.PARAMETER RequirementsPath
    requirements.txt to check and install. Default: the repository root (two folders up), then next to this script.
.PARAMETER RequiredSpaceGB
    Override the space estimate for the work folder (GB).
.PARAMETER VerifyFile
    A file to check against -VerifySha256 as a source sum (case b of the SHA-256 rule).
.PARAMETER VerifySha256
    The source SHA-256 for -VerifyFile.
.PARAMETER WatchdogSeconds
    Seconds without output / data before the run reports where it waits (default 30).
.PARAMETER InstallTimeoutMinutes
    Minutes after which a still running winget / pip / download is reported and no longer waited for (default 30).
    The process is not ended.
.PARAMETER Apply
    Install missing tools after a question per tool, then -Install. Without it no tool is installed.
.PARAMETER Build
    Run the build steps in the work folder (no tool is installed, the game folder is not touched).
.PARAMETER Install
    -Build, then the install steps: the results go into the game folder after one confirmation; every replaced file
    is kept with a time suffix, the record is trudlcport_install.json (format of scripts/install_dlc.py).
.PARAMETER Restore
    Undo the last install in the game folder (needs -GameDir or the found game); nothing is deleted.
.PARAMETER Verify
    Check the installed files of the game folder against its install record.
.PARAMETER CheckSteps
    Only read and check the step file (fields, ids, dependencies, placeholders); exit 0 = good, 1 = problems.
.PARAMETER StepsFile
    The step file. Default: converter\steps.psd1 next to this script (tests use their own files).
.PARAMETER KitDir
    Folder of an old release kit (manifest.json) for the optional step kit-check (install_dlc.py --check).
.PARAMETER SkipSteps
    Step ids to skip, separated by commas (e.g. credits-dlc1,credits-dlc2).
.PARAMETER ListExtras
    List the extras of the extras folder (manifest fields, tested, problems); with -GameDir also which are installed.
.PARAMETER CheckExtras
    Run tools/extras_check.py on the installed tru.exe for the extras of -Extras (default: all); nothing is written
    into the game folder.
.PARAMETER Extras
    Extra ids, separated by commas (e.g. qol,flashshadow; "all" = every manifest, with -Verify / -Restore every
    installed extra). Alone = plan; with -Install / -Apply = install; -Verify = check the installed files; -Restore =
    remove them.
.PARAMETER ExtrasDir
    The extras folder (extras\<id>\extra.json). Default: extras\ of the repository this script belongs to; the gate
    tools\extras_check.py (and docs\data\exe_patches.json) is taken from the same repository folder.
.PARAMETER ExtrasFilesDir
    Not built yet in the final form: a local folder with the plugin files (<folder>\<id>\<file>, e.g. an own build);
    the manifests name no binary. Files from here are not checked against a source SHA-256.
.PARAMETER FetchExtraSites
    With -CheckExtras / -Extras: let the gate download the site lists that manifests name with source.sites_path
    (raw.githubusercontent.com at the pinned commit, tools/extras_check.py --fetch) into <work folder>\extras\cache.
    Without it only that cache is read, and an extra whose list is not there fails as "unresolved". Refused in test
    mode.
.PARAMETER Diagnose
    Troubleshooting report: runs tools/win_diag/Get-TruDiagnosis.ps1 (read only: system, game folder, saves,
    crashes, frame rate while the game runs) with the game folder of -GameDir or of the last converter run (state.json
    of the work folder); prints the paths of the report and the zip. Changes nothing.
.PARAMETER IncludeDumps
    With -Diagnose: copy the newest crash dumps of tru.exe into the report (Get-TruDiagnosis.ps1 -IncludeDumps).
.PARAMETER DiagnoseOutDir
    With -Diagnose: the report folder. Default: <work folder>\diagnosis\TruDiagnosis_<time> (the zip goes next to it).
.PARAMETER NoZip
    With -Diagnose: no zip, the report folder only.
.PARAMETER SkipFps
    With -Diagnose: no frame rate measurement (otherwise it records the game window for 15 s while the game runs).
.PARAMETER ExcludeName
    With -Diagnose: one name pattern of plugin files not to list (e.g. '*Test*'); handed to Get-TruDiagnosis.ps1
    -ExcludeName. One pattern only: Get-TruDiagnosis.ps1 runs as its own process with -File, which passes a list as
    one text.
.PARAMETER SettingsFile
    The settings file of the Python tools to write the used folders into (tools/settings.py). Default: the
    environment variable TRUDLC_SETTINGS, else trudlc.settings.json in the repository root. In test mode (-TestMock)
    the file is written only when this parameter names it.
.PARAMETER Fresh
    Ignore an existing state.json (start every step again).
.PARAMETER Yes
    Tests / non-interactive runs only: confirms the found game folder, answers "Install" to every tool question and
    confirms files without a source sum. Never accepts a source SHA-256 mismatch.
.PARAMETER TestMock
    Tests only: a JSON file that replaces winget, the GitHub API, downloads and answers ("testGameRoots": the only
    folders a test run may write into; "gameProcess": a simulated running tru.exe with pid, path, closes,
    forceWorks; "confirm": closegame / forcegame answer the two questions).
.PARAMETER Trace
    PowerShell line trace (Set-PSDebug -Trace 1).
.PARAMETER WhatIf
    Say what would change and change nothing: no tool is installed, the build steps only plan, nothing is written into
    the game folder (core install / restore, extras install / remove). The log of the run is written. -Confirm asks
    before every such change.
.PARAMETER NoRun
    Only define functions and tables, run nothing (for dot-sourcing by the window Show-TruConverter.ps1 and tests).

.EXAMPLE
    .\Invoke-TruConverter.ps1 -DlcDir '..\xbox-content'
.EXAMPLE
    .\Invoke-TruConverter.ps1 -DlcDir '..\xbox-content' -Apply
.EXAMPLE
    .\Invoke-TruConverter.ps1 -GameSource GOG -DlcDir '..\xbox-content' -WorkDir '..\trudlcport-work' -Yes -Verbose
.EXAMPLE
    .\Invoke-TruConverter.ps1 -DlcDir '..\xbox-content' -Build -SkipSteps 'credits-dlc1,credits-dlc2'
.EXAMPLE
    .\Invoke-TruConverter.ps1 -Verify
.EXAMPLE
    .\Invoke-TruConverter.ps1 -CheckSteps -StepsFile '.\converter\steps.psd1'
.EXAMPLE
    .\Invoke-TruConverter.ps1 -ListExtras
.EXAMPLE
    .\Invoke-TruConverter.ps1 -CheckExtras -Extras 'qol,flashshadow'
.EXAMPLE
    .\Invoke-TruConverter.ps1 -Extras qol -Install -ExtrasFilesDir '..\my-builds'
.EXAMPLE
    .\Invoke-TruConverter.ps1 -Extras qol -Restore
.EXAMPLE
    .\Invoke-TruConverter.ps1 -Diagnose -IncludeDumps
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$GameDir,
    [ValidateSet('Any', 'Steam', 'GOG')][string]$GameSource = 'Any',
    [string]$DlcDir,
    [string]$WorkDir,
    [string]$PythonPath,
    [string]$FfmpegPath,
    [string]$SteamlessPath,
    [string]$RadVideoPath,
    [string]$RequirementsPath,
    [ValidateRange(0, 10000)][double]$RequiredSpaceGB = 0,
    [string]$VerifyFile,
    [string]$VerifySha256,
    [ValidateRange(5, 3600)][int]$WatchdogSeconds = 30,
    [ValidateRange(1, 600)][int]$InstallTimeoutMinutes = 30,
    [switch]$Apply,
    [switch]$Build,
    [switch]$Install,
    [switch]$Restore,
    [switch]$Verify,
    [switch]$CheckSteps,
    [string]$StepsFile,
    [string]$KitDir,
    [string]$SkipSteps,
    [switch]$ListExtras,
    [switch]$CheckExtras,
    [string]$Extras,
    [string]$ExtrasDir,
    [string]$ExtrasFilesDir,
    [switch]$FetchExtraSites,
    [switch]$Diagnose,
    [switch]$IncludeDumps,
    [string]$DiagnoseOutDir,
    [switch]$NoZip,
    [switch]$SkipFps,
    [string]$ExcludeName,
    [string]$SettingsFile,
    [switch]$Fresh,
    [switch]$Yes,
    [string]$TestMock,
    [switch]$Trace,
    [switch]$NoRun
)

$ErrorActionPreference = 'Stop'
if ($PSBoundParameters.ContainsKey('Debug')) { $DebugPreference = 'Continue' }

$ConverterVersion = '0.5'
$ScriptDir = $PSScriptRoot
$RepoRoot = Split-Path -Parent (Split-Path -Parent $ScriptDir)
$LocalPrograms = [Environment]::GetFolderPath('LocalApplicationData')
$UserAgent = 'trudlcport-converter/' + $ConverterVersion
$Script:LogFile = $null
$Script:State = $null
$Script:StatePath = $null
$Script:Previous = $null
$Script:Mock = $null
$Script:MockDir = ''
$Script:MockFound = @{}
$Script:Rows = New-Object System.Collections.Generic.List[object]
$Script:Needs = New-Object System.Collections.Generic.List[object]
$Script:Changes = New-Object System.Collections.Generic.List[string]
$Script:PythonPick = $null
$Script:PythonReports = New-Object System.Collections.Generic.List[object]
$Script:Steamless = $null
$Script:DlcMismatch = $false
$Script:ExeNoOriginal = $false
$Script:Stopped = $false
$Script:RepairHint = ''
$Script:Interactive = [Environment]::UserInteractive -and ![Console]::IsInputRedirected
# set by the window (Show-TruConverter.ps1): a queue for log lines, rows and progress, a script block that asks the
# person in front of the window, and the answers chosen per tool row before Apply (Key -> install / skip / path:<p>)
$Script:UiQueue = $null
$Script:AskHandler = $null
$Script:PresetAnswers = @{}
# build steps (0.4): tool paths for the placeholders, the md5 cache of the chain
$Script:ToolPaths = @{}
$Script:ChainMd5Cache = @{}
$StepNames = @('tools', 'game', 'dlc', 'space', 'install', 'build', 'summary')
$InstallOrder = @('Python', 'Packages', 'Ffmpeg', 'Steamless', 'ModLoader', 'RadVideo')
$DefaultStepsFile = Join-Path $ScriptDir 'converter\steps.psd1'
# the chain machine (reads and runs converter\steps.psd1); functions only
. (Join-Path $ScriptDir 'converter\TruConverterChain.ps1')
# the optional extras (reads extras\<id>\extra.json, gate, install / verify / remove); functions only
. (Join-Path $ScriptDir 'converter\TruConverterExtras.ps1')

# ---- reference values ----------------------------------------------------------------------------------------------
# tru.exe md5, originals only (no table of patched / custom builds).
# Steam v1.1 = scripts/install_dlc.py STEAM_EXE_MD5; Steamless output = docs/EXE_PATCHES.md "Steamless --realign
# output" and docs/INSTALL.md; GOG = scripts/install_dlc.py GOG_EXE_MD5.
$KnownExes = @{
    'b36da327a320eab8b5c8464b27685840' = @{ Kind = 'steam'; Text = 'Steam v1.1 original (SteamStub)' }
    '56d1ce2dffa62f16354063da2df44d5a' = @{ Kind = 'steamless'; Text = 'Steam v1.1, Steamless-unpacked' }
    '76b4da2fd9178299065bb83412f324ef' = @{ Kind = 'gog'; Text = 'GOG' }
}
# known exes that are NOT originals but have their own hint (yellow instead of "not an original"). Steamless without
# --realign gives 2d3d469f...: the same code and data, 13 bytes of the section table differ (measured 2026-12-13).
# Provisional: whether it may go into $KnownExes is open (originals only).
$ExeHints = @{
    '2d3d469ffad728a7e03efe0c33f2c274' = @{ Kind = 'steamless-norealign'; Text = 'Steamless without --realign - run Steamless again on the original with --realign' }
}
# the only Steamless call that gives the Steamless output 56d1ce2d... (without an option the output is 2d3d469f...);
# tools/win_diag/fix_exe.py uses the same options
$SteamlessArguments = @('--quiet', '--realign')
$SteamlessOutputMd5 = '56d1ce2dffa62f16354063da2df44d5a'
# names under which install_dlc.py and the Windows scripts keep the original exe (scripts/install_dlc.py); install_dlc.py
# also keeps tru.exe.before_trudlcport_<time> before it writes a patched exe
$ExeFileNames = @('tru.exe', 'tru.exe.unpacked.exe', 'tru.exe.steam_original', 'tru.exe.steam_original.unpacked.exe', 'tru.exe.steamless_original')
$ExeBackupPattern = 'tru.exe.before_trudlcport_*'
# console colours of the four exe stages (dark green = original)
$ExeStageColors = @{ original = 'DarkGreen'; converted = 'Green'; unknown = 'Yellow'; norealign = 'Yellow'; none = 'Red' }
# binkw32.dll md5: the game's own RAD Bink (scripts/install_dlc.py RAD_BINK_MD5) and the ASI loader that comes with
# ModLoader v1.2 (docs/INSTALL.md "a newer GOG build ships the Ultimate ASI Loader as binkw32.dll (5afebc08...)")
$BinkOriginalMd5 = '2f912c88c18c4aa65b2153339482f320'
$BinkLoaderMd5 = '5afebc0847d876623197a59fe267cb26'
# Xbox 360 DLC files: size and md5 measured on the project's own Xbox copies (pack10.000 / pack11.000: the same values
# as the step dlc-files of converter\steps.psd1)
$DlcFiles = @(
    @{ Name = 'pack10.000'; What = 'DLC 1 Beneath the Ashes'; Size = 973111296; Md5 = '5568bcf26ff41c37eb676805bb55da93' },
    @{ Name = 'pack11.000'; What = 'DLC 2 Lara''s Shadow'; Size = 1189642240; Md5 = '2af94eb5ab87be1b05c9c863dc2c088d' },
    @{ Name = 'credits_DLC1.wmv'; What = 'DLC 1 end credits'; Size = 44101260; Md5 = '386ee1c176ce7f296873733fd45b91b9' },
    @{ Name = 'credits_DLC2.wmv'; What = 'DLC 2 end credits'; Size = 46498561; Md5 = '7842a2bcbd015f0f47265a337461628d' }
)
# SHA-256 of the tool files this project tested with (case a of the SHA-256 rule), measured 2026-12-12 on the copies
# the project uses: ffmpeg 9.0.2 essentials (gyan.dev); ModLoader = release v1.2.
$TestedSums = @{
    'ffmpeg.exe'    = @{ Version = '9.0.2 essentials (gyan.dev)'; Sha256 = '3256173f3f8bffd7df12227c68adf68025edb1832273a9530688a7bb1ed8edec' }
    'ModLoader.asi' = @{ Version = 'ModLoader v1.2'; Sha256 = '5b7a6bb3ed2453eebd327dce1b728e324ff4786e15c5726c94a8a813421d2dd1' }
    'binkw32.dll'   = @{ Version = 'ModLoader v1.2 ASI loader proxy'; Sha256 = 'baba99929487b005bb9b168acfd852550055f22e5f1059c9032765209bb185e5' }
}
# SHA-256 of the release assets this project tested with (case a for downloads): the ffmpeg 9.0.2 essentials zip,
# ModLoader.zip v1.2 and the Steamless v3.1.0.5 zip (GitHub shows no digest for the last two).
$TestedAssetSums = @{
    'ffmpeg-9.0.2-essentials_build.zip'  = '60f467265b1e312373dbcd92200c2618a74850f98d3d078e94296bb3fa2047ba'
    'Steamless.v3.1.0.5.-.by.atom0s.zip' = 'e3e2d22e098ff3fb359b2876aa2bed9596f0501e6ff588cbffae90a76d2dc4f5'
    'ModLoader.zip'                      = 'a97c23fb0d13ba7fcaea0c92ce9396e8d6579bce9d22f314b07dcfc55fce521b'
}
# where a missing tool comes from, in this order (winget ids measured with winget search on 2026-12-12; GitHub
# asset patterns checked against releases/latest on 2026-12-12: codexffmpeg 9.1, Steamless v3.1.0.5, ModLoader v1.2)
$ToolOrigins = @{
    Python    = @{ Item = 'Python'; Winget = 'Python.Python.3.13'; UserScope = $true; Repo = ''; Asset = ''; Homepage = 'https://www.python.org/downloads/windows/'; ExeNames = @('python.exe') }
    Packages  = @{ Item = 'Python packages'; Winget = ''; UserScope = $false; Repo = ''; Asset = ''; Homepage = ''; ExeNames = @('python.exe') }
    Ffmpeg    = @{ Item = 'ffmpeg'; Winget = 'Gyan.FFmpeg'; UserScope = $true; Repo = 'GyanD/codexffmpeg'; Asset = '^ffmpeg-[0-9][0-9.]*-essentials_build\.zip$'; Homepage = 'https://www.gyan.dev/ffmpeg/builds/'; ExeNames = @('ffmpeg.exe') }
    Steamless = @{ Item = 'Steamless'; Winget = 'atom0s.Steamless'; UserScope = $true; Repo = 'atom0s/Steamless'; Asset = '^Steamless.*\.zip$'; Homepage = ''; ExeNames = @('Steamless.CLI.exe') }
    ModLoader = @{ Item = 'ModLoader'; Winget = ''; UserScope = $false; Repo = 'TombRaiderModding/ModLoader'; Asset = '^ModLoader\.zip$'; Homepage = ''; ExeNames = @('ModLoader.asi') }
    RadVideo  = @{ Item = 'RAD Video Tools (end credits)'; Winget = ''; UserScope = $false; Repo = ''; Asset = ''; Homepage = 'https://www.radgametools.com/bnkdown.htm'; ExeNames = @('radvideo64.exe') }
}
$TestedVersions = @{ Python = '3.13'; Packages = 'requirements.txt'; Ffmpeg = '9.0.2'; Steamless = '3.1.0.5'; ModLoader = 'v1.2'; RadVideo = '2026.10' }
# minimum versions only where a function needs them ("versions of the tools only as long as we really need them");
# older = missing, any other version = info "tested with ...", never a stop. Each from the vendor's own change log /
# source. Python 3.9: scripts/install_dlc.py "Requirements: Python 3.9+". ffmpeg 3.0: first release with the
# XMA1 decoder (ffmpeg Changelog "version 3.0: XMA1 & XMA2 decoder"); every other ffmpeg function used here is older.
# Steamless 3.1.0.0: first release with Steamless.CLI.exe and its --realign option. RAD Video Tools has no minimum:
# the function check below looks for the command lines instead.
$MinVersions = @{ Python = '3.9'; Ffmpeg = '3.0'; Steamless = '3.1.0.0' }
$MinPythonVersion = [version]$MinVersions.Python
# the command lines of radvideo64.exe that scripts/credits_convert.py calls; since 2020.06 they are part of
# radvideo64.exe (RAD Bink history "Changes from 2.7r/1.300r to 2020.06"), and its help text names them
$RadNeeds = @('Binkc', 'BinkMix')
# what this project asks of ffmpeg: decoders for the Xbox audio (XMA1 in RIFF from a pipe, tools/
# audio_parse.py, tools/mul_audio.py), the Xbox credits movie (ASF, WMV3, WMA v2) and the check of the built Bink 1
# movie (scripts/credits_convert.py); PNG and PCM encoders, the muxers and the pipe protocol of the same calls.
# The lists come from ffmpeg -decoders / -encoders / -formats / -protocols, so a build without a part is seen.
$FfmpegNeeds = @(
    @{ List = 'decoders'; Name = 'xma1'; For = 'Xbox audio' },
    @{ List = 'decoders'; Name = 'wmv3'; For = 'credits movie video' },
    @{ List = 'decoders'; Name = 'wmav2'; For = 'credits movie audio' },
    @{ List = 'decoders'; Name = 'binkvideo'; For = 'check of the built .bik' },
    @{ List = 'decoders'; Name = 'binkaudio_dct'; For = 'check of the built .bik' },
    @{ List = 'encoders'; Name = 'png'; For = 'credits frames' },
    @{ List = 'encoders'; Name = 'pcm_s16le'; For = 'credits / audio WAV' },
    @{ List = 'demuxers'; Name = 'asf'; For = 'credits movie' },
    @{ List = 'demuxers'; Name = 'wav'; For = 'Xbox audio (RIFF)' },
    @{ List = 'demuxers'; Name = 'bink'; For = 'check of the built .bik' },
    @{ List = 'muxers'; Name = 'image2'; For = 'credits frames' },
    @{ List = 'muxers'; Name = 'wav'; For = 'audio WAV' },
    @{ List = 'muxers'; Name = 's16le'; For = 'multi-channel audio' },
    @{ List = 'muxers'; Name = 'null'; For = 'check of the built .bik' },
    @{ List = 'protocols'; Name = 'pipe'; For = 'Xbox audio' }
)
# SHA-256 of the Python wheels this project tested with (case a of the SHA-256 rule): pip download of the upstream
# requirements.txt with Python 3.13 64-bit on 2026-12-12. Not a pin: pip takes the newest versions that fit
# requirements.txt; another file only gives the info "not the tested version". The source sum is the digest PyPI
# publishes for exactly that file (https://pypi.org/pypi/<name>/<version>/json).
$TestedWheelSums = @{
    'bsdiff4-1.4.4-cp313-cp313-win_amd64.whl' = '03e817b0e9c37f8f6f98aebd0ea8343d70d0d9e040a8fdf28935d621099c4e91'
    'capstone-5.0.9-py3-none-win_amd64.whl'   = '732cedbbb56d42e723f14d7af6387f1454194a820b4b96b56d1e53f865ef85d0'
    'minidump-0.0.24-py3-none-any.whl'        = '9c016e35c8fe37c82a01b0a266f5416a0b0138934d92affb436ac2e72372bec6'
    'numpy-2.5.5-cp313-cp313-win_amd64.whl'   = 'e0608d1585557b68dcb6a70a41654f7536567960afad79d91752d2863b242b68'
    'pefile-2024.8.26-py3-none-any.whl'       = '76f8b485dcd3b1bb8166f1128d395fa3d87af26360c2358fb75b80019b957c6f'
    'pillow-13.0.0-cp313-cp313-win_amd64.whl' = '9dda0788a9932776a75d8bcc020076edc308ce2508b51f6739a45e3158b3fc42'
}
# winget exit codes (APPINSTALLER_CLI_ERROR_*): no installer for the scope, package already installed
$WingetNoApplicableInstaller = -1978335216
$WingetAlreadyInstalled = -1978335189

# ---- log, state, rows ------------------------------------------------------------------------------------------------
function Write-TruLog {
    param([string]$Message, [ValidateSet('INFO', 'VERBOSE', 'DEBUG', 'WARN', 'ERROR')][string]$Level = 'INFO', [string]$Color)
    $Line = '{0} [{1}] {2}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss.fff'), $Level, $Message
    # -WhatIf:$false: the log of the run is written also with -WhatIf
    if ($Script:LogFile) { Add-Content -LiteralPath $Script:LogFile -Value $Line -Encoding UTF8 -WhatIf:$false }
    Send-TruUiEvent -Kind 'log' -Data ([pscustomobject]@{ Level = $Level; Message = $Message; Color = $Color })
    switch ($Level) {
        'INFO' { if ($Color) { Write-Host $Message -ForegroundColor $Color } else { Write-Host $Message } }
        'VERBOSE' { Write-Verbose $Message }
        'DEBUG' { Write-Debug $Message }
        'WARN' { Write-Warning $Message }
        'ERROR' { Write-Host $Message -ForegroundColor Red }
    }
}

function Send-TruUiEvent {
    # hands a log line, a row or a progress value to the window (Show-TruConverter.ps1); nothing without a window
    param([string]$Kind, [object]$Data)
    if (!$Script:UiQueue) { return }
    $Script:UiQueue.Enqueue([pscustomobject]@{ Kind = $Kind; Data = $Data })
}

function Write-TruBanner {
    $Banner = @'
  _                 _ _                       _
 | |_ _ __ _   _  __| | | ___ _ __   ___  _ __| |_
 | __| '__| | | |/ _` | |/ __| '_ \ / _ \| '__| __|
 | |_| |  | |_| | (_| | | (__| |_) | (_) | |  | |_
  \__|_|   \__,_|\__,_|_|\___| .__/ \___/|_|   \__|
                             |_|
'@
    foreach ($BannerLine in ($Banner -split "`r?`n")) { Write-TruLog $BannerLine }
}

function Get-TruModeText {
    $ExtrasModeText = @{ list = 'list the extras (-ListExtras)'; check = 'check the extras against the installed tru.exe (-CheckExtras), changes nothing'; plan = 'extras plan (-Extras), changes nothing'; install = 'install the chosen extras after a question (-Extras -Install)'; verify = 'check the installed extras (-Extras -Verify)'; remove = 'remove the chosen extras after a question (-Extras -Restore)' }
    if ($Diagnose) { return 'troubleshooting report (-Diagnose, Get-TruDiagnosis.ps1), changes nothing' }
    $ExtrasMode = Get-TruExtrasMode
    if ($ExtrasMode) { return $ExtrasModeText[$ExtrasMode] }
    if ($Restore) { return 'undo the last install in the game folder (-Restore)' }
    if ($Verify) { return 'check the installed files (-Verify)' }
    if ($Apply) { return 'install tools after a question per tool, build steps, then the game folder after a question (-Apply)' }
    if ($Install) { return 'build steps, then the game folder after a question (-Install); no tool is installed' }
    if ($Build) { return 'build steps in the work folder (-Build); no tool is installed, the game folder is not touched' }
    return 'check only, changes nothing (-Build / -Install / -Apply change things)'
}

function Get-TruChainMode {
    # plan (nothing runs), build (work folder) or install (work folder, then the game folder); -WhatIf = plan
    if ($WhatIfPreference) { return 'plan' }
    if ($Apply -or $Install) { return 'install' }
    if ($Build) { return 'build' }
    return 'plan'
}

function Test-TruChanges {
    # $true when this run may change something (tools, work folder build, game folder)
    return ($Apply -or $Build -or $Install -or $Restore)
}

function Show-TruStep {
    param([int]$Number, [string]$Title)
    $Percent = [int](($Number - 1) * 100 / ($StepNames.Count + 1))
    Write-Progress -Id 1 -Activity ('trudlcport converter {0}' -f $ConverterVersion) -Status $Title -PercentComplete $Percent
    Send-TruUiEvent -Kind 'step' -Data ([pscustomobject]@{ Number = $Number; Total = ($StepNames.Count + 1); Title = $Title; Percent = $Percent })
    Write-TruLog ''
    Write-TruLog ('[{0}/{1}] {2}' -f $Number, ($StepNames.Count + 1), $Title)
}

function Get-TruStateColor {
    param([string]$State)
    switch ($State) {
        'ready' { return 'Green' }
        'missing' { return 'Red' }
        'warning' { return 'Yellow' }
    }
    return 'Gray'
}

function Add-TruRow {
    param([string]$Item, [ValidateSet('ready', 'missing', 'warning', 'info')][string]$State, [string]$Detail, [string]$Color)
    if (!$Color) { $Color = Get-TruStateColor $State }
    $Script:Rows.Add([pscustomobject]@{ Item = $Item; State = $State; Detail = $Detail; Color = $Color })
    Send-TruUiEvent -Kind 'row' -Data ([pscustomobject]@{ Item = $Item; State = $State; Detail = $Detail; Color = $Color })
    $Level = if ($State -eq 'warning') { 'WARN' } else { 'INFO' }
    Write-TruLog ('  {0,-8} {1}: {2}' -f $State, $Item, $Detail) -Level $Level -Color $Color
}

function Update-TruRow {
    # replaces the row of an item in place (after an install) and writes the new one
    param([string]$Item, [string]$State, [string]$Detail, [string]$Color)
    $Position = -1
    for ($Index = $Script:Rows.Count - 1; $Index -ge 0; $Index--) {
        if ($Script:Rows[$Index].Item -ne $Item) { continue }
        $Script:Rows.RemoveAt($Index)
        $Position = $Index
    }
    Add-TruRow -Item $Item -State $State -Detail $Detail -Color $Color
    if ($Position -lt 0 -or $Position -ge $Script:Rows.Count - 1) { return }
    $New = $Script:Rows[$Script:Rows.Count - 1]
    $Script:Rows.RemoveAt($Script:Rows.Count - 1)
    $Script:Rows.Insert($Position, $New)
}

function Add-TruNeed {
    # a tool that -Apply would install (Key from $ToolOrigins, Item = its summary row)
    param([string]$Key, [string]$Item)
    foreach ($Need in $Script:Needs) { if ($Need.Key -eq $Key) { return } }
    $Script:Needs.Add([pscustomobject]@{ Key = $Key; Item = $Item })
}

function Get-TruNeed {
    param([string]$Key)
    foreach ($Need in $Script:Needs) { if ($Need.Key -eq $Key) { return $Need } }
    return $null
}

function Read-TruPreviousState {
    if ($Fresh) {
        Write-TruLog '-Fresh: state.json of an earlier run is ignored' -Level VERBOSE
        return $null
    }
    if (!(Test-Path -LiteralPath $Script:StatePath -PathType Leaf)) { return $null }
    try { $Previous = [IO.File]::ReadAllText($Script:StatePath) | ConvertFrom-Json }
    catch {
        Write-TruLog ('state.json not readable, starting fresh: {0}' -f $_.Exception.Message) -Level WARN
        return $null
    }
    Write-TruLog ('state.json of an earlier run: version {0}, updated {1}' -f $Previous.version, $Previous.updated)
    return $Previous
}

function Get-TruPrevStep {
    param([string]$Name)
    if (!$Script:Previous -or !$Script:Previous.PSObject.Properties['steps']) { return $null }
    $Entry = $Script:Previous.steps.PSObject.Properties[$Name]
    if (!$Entry) { return $null }
    return $Entry.Value
}

function Get-TruPrevExe {
    # the exe record (stage 2): md5 the converter wrote into the game folder (install step) and the backup of the exe
    # it replaced; empty until an install wrote tru.exe
    $Empty = [ordered]@{ written_md5 = $null; backup_path = $null; written_at = $null; note = 'no tru.exe written by the converter yet' }
    if (!$Script:Previous -or !$Script:Previous.PSObject.Properties['exe'] -or !$Script:Previous.exe) { return $Empty }
    $Old = $Script:Previous.exe
    foreach ($Name in @('written_md5', 'backup_path', 'written_at', 'note')) {
        if ($Old.PSObject.Properties[$Name]) { $Empty[$Name] = $Old.$Name }
    }
    return $Empty
}

function Get-TruPrevGame {
    # the game folder the last run used (kept for -Diagnose and the next run); '' when unknown
    if (!$Script:Previous -or !$Script:Previous.PSObject.Properties['game']) { return '' }
    return [string]$Script:Previous.game
}

function Set-TruGameState {
    # remembers the game folder of this run in state.json ("game")
    param([string]$Path)
    if (!$Path -or !$Script:State) { return }
    $Script:State.game = $Path
    Save-TruState
}

function New-TruState {
    # check steps start as pending; install steps and build steps of an earlier run are kept (resume)
    $Steps = [ordered]@{}
    foreach ($StepName in $StepNames) { $Steps[$StepName] = [ordered]@{ status = 'pending'; time = $null; result = '' } }
    foreach ($Key in $InstallOrder) {
        $Name = 'install-' + $Key.ToLowerInvariant()
        $Old = Get-TruPrevStep $Name
        if ($Old) { $Steps[$Name] = $Old } else { $Steps[$Name] = [ordered]@{ status = 'pending'; time = $null; result = '' } }
    }
    $Script:State = [ordered]@{
        converter = 'trudlcport'
        version   = $ConverterVersion
        mode      = Get-TruModeText
        started   = (Get-Date).ToString('s')
        updated   = (Get-Date).ToString('s')
        log       = $Script:LogFile
        exe       = Get-TruPrevExe
        game      = Get-TruPrevGame
        steps     = $Steps
        chain     = [ordered]@{ file = ''; steps = (Get-TruPrevChainSteps) }
        extras    = [ordered]@{}
    }
    Save-TruState
}

function Get-TruPrevChainSteps {
    # the build steps of an earlier run, kept as they were until this run touches them
    $Steps = [ordered]@{}
    $Old = Get-TruPrevChain
    if (!$Old) { return $Steps }
    foreach ($Property in $Old.PSObject.Properties) { $Steps[$Property.Name] = $Property.Value }
    return $Steps
}

function Get-TruPrevChain {
    # chain.steps of state.json from an earlier run (object) or $null
    if (!$Script:Previous -or !$Script:Previous.PSObject.Properties['chain'] -or !$Script:Previous.chain) { return $null }
    if (!$Script:Previous.chain.PSObject.Properties['steps']) { return $null }
    return $Script:Previous.chain.steps
}

function Save-TruState {
    $Script:State.updated = (Get-Date).ToString('s')
    $Json = $Script:State | ConvertTo-Json -Depth 8
    [IO.File]::WriteAllText($Script:StatePath, $Json, (New-Object System.Text.UTF8Encoding($false)))
}

function Set-TruStepState {
    param([string]$Step, [ValidateSet('pending', 'running', 'done', 'failed', 'skipped')][string]$Status, [string]$Result, [object]$Data)
    $Entry = [ordered]@{ status = $Status; time = (Get-Date).ToString('s'); result = $Result }
    if ($null -ne $Data) { $Entry['data'] = $Data }
    $Script:State.steps[$Step] = $Entry
    Save-TruState
    Write-TruLog ('state {0} = {1}: {2}' -f $Step, $Status, $Result) -Level VERBOSE
}

# ---- test mock (tests only) -----------------------------------------------------------------------------------------
function Read-TruMock {
    if (!$TestMock) { return }
    $MockFile = (Resolve-Path -LiteralPath $TestMock).Path
    $Script:Mock = [IO.File]::ReadAllText($MockFile) | ConvertFrom-Json
    $Script:MockDir = Split-Path -Parent $MockFile
    Write-TruLog ('TEST MOCK active ({0}): winget, GitHub API, downloads and answers listed there are simulated' -f $MockFile) -Level WARN
}

function Get-TruMockValue {
    param([string]$Section, [string]$Name)
    if (!$Script:Mock) { return $null }
    $Part = $Script:Mock.PSObject.Properties[$Section]
    if (!$Part) { return $null }
    if (!$Name) { return $Part.Value }
    if ($null -eq $Part.Value) { return $null }
    $Entry = $Part.Value.PSObject.Properties[$Name]
    if (!$Entry) { return $null }
    return $Entry.Value
}

function Test-TruMockActive {
    # a test mock is given: winget, the GitHub API and downloads it does not list are refused, never run for real.
    # Stops when the mock is not loaded as an object (once a dot-sourcing caller with its own [string] $Mock variable
    # turned the mock into text, and the real winget ran) - callers that dot-source must not reuse the $Script: names
    # of this file (Mock, State, Rows, Needs, ...).
    if (!$TestMock) { return $false }
    if ($Script:Mock -isnot [System.Management.Automation.PSCustomObject]) { throw ('TEST MOCK given ({0}) but not loaded as an object - stopped before anything real runs' -f $TestMock) }
    return $true
}

function Get-TruTestWriteRefusal {
    # safety catch of the test mode: with -TestMock the converter writes into a game folder only when that folder
    # lies below a folder the mock lists under "testGameRoots" (relative to the mock file) and is not a Steam / GOG
    # install found on this PC; returns the reason to refuse ('' = allowed). Without -TestMock: '' (players).
    param([string]$Path)
    if (!(Test-TruMockActive)) { return '' }
    $Full = [IO.Path]::GetFullPath($Path).TrimEnd('\')
    foreach ($Found in @(Get-TruGameCandidates)) {
        if ([IO.Path]::GetFullPath($Found.Path).TrimEnd('\') -eq $Full) { return ('TEST MOCK safety catch: {0} is a real {1} install - nothing written' -f $Full, $Found.Source) }
    }
    foreach ($Root in @(Get-TruMockValue 'testGameRoots' | Where-Object { $_ })) {
        $RootFull = (Resolve-TruMockPath ([string]$Root)).TrimEnd('\') + '\'
        if (($Full + '\').StartsWith($RootFull, [StringComparison]::OrdinalIgnoreCase)) { return '' }
    }
    return ('TEST MOCK safety catch: {0} is not below a "testGameRoots" folder of the mock - nothing written' -f $Full)
}

function Resolve-TruMockPath {
    param([string]$Path)
    if ([IO.Path]::IsPathRooted($Path)) { return $Path }
    return [IO.Path]::GetFullPath((Join-Path $Script:MockDir $Path))
}

function Test-TruMockAbort {
    # simulates an interrupted run right after a step was set to running
    param([string]$StepName)
    if ((Get-TruMockValue 'abortAfterRunning') -ne $StepName) { return }
    throw ('Simulated abort (test mock) after {0} was set to running' -f $StepName)
}

# ---- questions ------------------------------------------------------------------------------------------------------
function Confirm-TruShouldProcess {
    # -WhatIf / -Confirm (SupportsShouldProcess): every change of the PC or the game folder passes here, also after the
    # converter's own question. -WhatIf = say what would happen, change nothing. In the window's background runspace
    # there is no advanced caller: there $WhatIfPreference decides.
    param([string]$Target, [string]$Action)
    $Cmdlet = Get-Variable -Name 'PSCmdlet' -ValueOnly -ErrorAction SilentlyContinue
    $Allowed = if ($Cmdlet) { $Cmdlet.ShouldProcess($Target, $Action) } else { !$WhatIfPreference }
    if (!$Allowed) { Write-TruLog ('-WhatIf / not confirmed: {0} - {1}; nothing changed' -f $Action, $Target) }
    return $Allowed
}

function Confirm-TruChoice {
    # Yes / No question. Non-interactive: the default answer; -Yes answers yes only where AllowAutoYes is set; a test
    # mock answer under "confirm" -> MockKey stands for the person in front of the screen.
    param([string]$Question, [bool]$DefaultYes, [bool]$AllowAutoYes, [string]$MockKey)
    $MockAnswer = if ($MockKey) { Get-TruMockValue 'confirm' $MockKey } else { $null }
    if ($MockAnswer) {
        Write-TruLog ('{0} -> {1} (test mock)' -f $Question, $MockAnswer)
        return ([string]$MockAnswer -match '^(y|yes)$')
    }
    if ($AllowAutoYes -and $Yes) {
        Write-TruLog ('{0} -> yes (-Yes)' -f $Question)
        return $true
    }
    if ($Script:AskHandler) {
        $WindowAnswer = [bool](& $Script:AskHandler 'confirm' $Question $DefaultYes)
        Write-TruLog ('{0} -> {1} (window)' -f $Question, $(if ($WindowAnswer) { 'yes' } else { 'no' }))
        return $WindowAnswer
    }
    if (!$Script:Interactive) {
        Write-TruLog ('{0} -> {1} (non-interactive, default answer)' -f $Question, $(if ($DefaultYes) { 'yes' } else { 'no' }))
        return $DefaultYes
    }
    $Hint = if ($DefaultYes) { '[Y/n]' } else { '[y/N]' }
    $Answer = Read-Host ('{0} {1}' -f $Question, $Hint)
    Write-TruLog ('{0} -> answer "{1}"' -f $Question, $Answer) -Level VERBOSE
    if (!$Answer) { return $DefaultYes }
    return ($Answer.Trim() -match '^(y|yes|j|ja)$')
}

function ConvertTo-TruChoice {
    # "install", "skip", "stop" or "path:<path>" -> Action / Path
    param([string]$Text)
    if ($Text -match '^path:(.+)$') { return [pscustomobject]@{ Action = 'path'; Path = $Matches[1].Trim('"', ' ') } }
    return [pscustomobject]@{ Action = $Text.ToLowerInvariant(); Path = '' }
}

function Read-TruInstallChoice {
    # Install / Use a path / Skip / Stop for one missing tool
    param([string]$Key, [string]$Item)
    $MockAnswer = Get-TruMockValue 'answers' $Key
    if ($MockAnswer) {
        Write-TruLog ('{0}: Install / Use a path / Skip / Stop? -> {1} (test mock)' -f $Item, $MockAnswer)
        return (ConvertTo-TruChoice $MockAnswer)
    }
    if ($Script:PresetAnswers.ContainsKey($Key)) {
        Write-TruLog ('{0}: Install / Use a path / Skip / Stop? -> {1} (chosen in the window before Apply)' -f $Item, $Script:PresetAnswers[$Key])
        return (ConvertTo-TruChoice ([string]$Script:PresetAnswers[$Key]))
    }
    if ($Yes) {
        Write-TruLog ('{0}: Install / Use a path / Skip / Stop? -> install (-Yes)' -f $Item)
        return (ConvertTo-TruChoice 'install')
    }
    if ($Script:AskHandler) {
        $WindowAnswer = [string](& $Script:AskHandler 'choice' $Item $false)
        Write-TruLog ('{0}: Install / Use a path / Skip / Stop? -> {1} (window)' -f $Item, $WindowAnswer)
        return (ConvertTo-TruChoice $WindowAnswer)
    }
    if (!$Script:Interactive) {
        Write-TruLog ('{0}: non-interactive without -Yes -> skip (start the converter in a console to answer)' -f $Item)
        return (ConvertTo-TruChoice 'skip')
    }
    return (Read-TruConsoleChoice -Item $Item)
}

function Read-TruConsoleChoice {
    param([string]$Item)
    while ($true) {
        $Answer = (Read-Host ('{0}: [I]nstall / use a [P]ath / [S]kip / s[T]op' -f $Item)).Trim().ToLowerInvariant()
        Write-TruLog ('{0}: answer "{1}"' -f $Item, $Answer) -Level VERBOSE
        if ($Answer -match '^(i|install)$') { return (ConvertTo-TruChoice 'install') }
        if ($Answer -match '^(s|skip)$') { return (ConvertTo-TruChoice 'skip') }
        if ($Answer -match '^(t|stop)$') { return (ConvertTo-TruChoice 'stop') }
        if ($Answer -notmatch '^(p|path)$') { continue }
        $Path = Read-Host 'Path (file or folder)'
        return (ConvertTo-TruChoice ('path:' + $Path))
    }
}

# ---- files and processes --------------------------------------------------------------------------------------------
function Read-TruChunk {
    # one read with the watchdog: no data within WatchdogSeconds = stop waiting and report where it hangs
    param([System.IO.Stream]$Stream, [byte[]]$Buffer, [string]$Path)
    $ReadTask = $Stream.ReadAsync($Buffer, 0, $Buffer.Length)
    if (!$ReadTask.Wait($WatchdogSeconds * 1000)) {
        throw ('Watchdog: no data from {0} for {1} s (at byte {2}).' -f $Path, $WatchdogSeconds, $Stream.Position)
    }
    return $ReadTask.Result
}

function Read-TruChunkPatient {
    # a download read: every WatchdogSeconds without data a line that says where it waits; gives up after
    # InstallTimeoutMinutes
    param([System.IO.Stream]$Stream, [byte[]]$Buffer, [string]$What, [long]$Done)
    $ReadTask = $Stream.ReadAsync($Buffer, 0, $Buffer.Length)
    $Waited = 0
    while (!$ReadTask.Wait($WatchdogSeconds * 1000)) {
        $Waited += $WatchdogSeconds
        Write-TruLog ('  ... {0}: no data for {1} s at byte {2:N0}, still waiting' -f $What, $Waited, $Done) -Level WARN
        if ($Waited -ge $InstallTimeoutMinutes * 60) { throw ('Watchdog: no data from {0} for {1} s (at byte {2:N0}); stopped waiting.' -f $What, $Waited, $Done) }
    }
    return $ReadTask.Result
}

function Show-TruHashProgress {
    param([string]$Activity, [long]$Done, [long]$Total, [datetime]$Started)
    $Seconds = [Math]::Max(0.1, ((Get-Date) - $Started).TotalSeconds)
    $Percent = if ($Total -gt 0) { [int][Math]::Min(100, $Done * 100 / $Total) } else { 0 }
    $Status = '{0:N0} of {1:N0} MB, {2:N0} MB/s' -f ($Done / 1MB), ($Total / 1MB), ($Done / 1MB / $Seconds)
    Write-Progress -Id 2 -ParentId 1 -Activity $Activity -Status $Status -PercentComplete $Percent
    Send-TruUiEvent -Kind 'progress' -Data ([pscustomobject]@{ Activity = $Activity; Status = $Status; Percent = $Percent })
}

function Get-TruFileHash {
    # MD5 / SHA-256 with a progress bar, a VERBOSE line every 15 s and the read watchdog
    param([string]$Path, [ValidateSet('MD5', 'SHA256')][string]$Algorithm = 'MD5')
    $Hasher = if ($Algorithm -eq 'MD5') { [System.Security.Cryptography.MD5]::Create() } else { [System.Security.Cryptography.SHA256]::Create() }
    $Stream = [System.IO.File]::Open($Path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::Read)
    $Activity = '{0} {1}' -f $Algorithm, (Split-Path -Leaf $Path)
    try {
        $Buffer = New-Object byte[] (4MB)
        $Total = $Stream.Length
        $Done = [long]0
        $Started = Get-Date
        $LastLine = $Started
        while ($true) {
            $Count = Read-TruChunk -Stream $Stream -Buffer $Buffer -Path $Path
            if ($Count -le 0) { break }
            [void]$Hasher.TransformBlock($Buffer, 0, $Count, $null, 0)
            $Done += $Count
            Show-TruHashProgress -Activity $Activity -Done $Done -Total $Total -Started $Started
            if (((Get-Date) - $LastLine).TotalSeconds -lt 15) { continue }
            $LastLine = Get-Date
            Write-TruLog ('  {0}: {1:N0} of {2:N0} MB' -f $Activity, ($Done / 1MB), ($Total / 1MB)) -Level VERBOSE
        }
        [void]$Hasher.TransformFinalBlock($Buffer, 0, 0)
        $Hash = ([BitConverter]::ToString($Hasher.Hash) -replace '-', '').ToLowerInvariant()
        Write-TruLog ('{0} {1} = {2} ({3:N1} s)' -f $Algorithm, $Path, $Hash, ((Get-Date) - $Started).TotalSeconds) -Level DEBUG
        return $Hash
    }
    finally {
        $Stream.Dispose()
        $Hasher.Dispose()
        Write-Progress -Id 2 -ParentId 1 -Activity $Activity -Completed
    }
}

function ConvertTo-TruArgumentLine {
    param([string[]]$ArgumentList)
    $Quoted = foreach ($Argument in $ArgumentList) {
        if ($Argument -match '[\s"]') { '"' + ($Argument -replace '"', '\"') + '"' } else { $Argument }
    }
    return ($Quoted -join ' ')
}

function Split-TruLines {
    param([string]$Text)
    return @(($Text -split "`r?`n") | Where-Object { $_ -ne '' })
}

function New-TruStartInfo {
    param([string]$FilePath, [string[]]$ArgumentList, [string]$WorkingDirectory)
    $StartInfo = New-Object System.Diagnostics.ProcessStartInfo
    $StartInfo.FileName = $FilePath
    $StartInfo.Arguments = ConvertTo-TruArgumentLine $ArgumentList
    if ($WorkingDirectory) { $StartInfo.WorkingDirectory = $WorkingDirectory }
    $StartInfo.UseShellExecute = $false
    $StartInfo.CreateNoWindow = $true
    $StartInfo.RedirectStandardOutput = $true
    $StartInfo.RedirectStandardError = $true
    $StartInfo.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $StartInfo.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    return $StartInfo
}

function Invoke-TruProcess {
    # runs a short tool call without a window, every output line to the log (DEBUG); a tool still running after the
    # timeout is reported with its PID and NOT ended
    param([string]$FilePath, [string[]]$ArgumentList, [int]$TimeoutSeconds = $WatchdogSeconds)
    $StartInfo = New-TruStartInfo -FilePath $FilePath -ArgumentList $ArgumentList
    Write-TruLog ('run "{0}" {1}' -f $FilePath, $StartInfo.Arguments) -Level DEBUG
    try { $Process = [System.Diagnostics.Process]::Start($StartInfo) }
    catch { return [pscustomobject]@{ ExitCode = $null; Output = @(); Why = $_.Exception.Message } }
    $OutTask = $Process.StandardOutput.ReadToEndAsync()
    $ErrTask = $Process.StandardError.ReadToEndAsync()
    if (!$Process.WaitForExit($TimeoutSeconds * 1000)) {
        $Why = 'still running after {0} s (PID {1}, not ended)' -f $TimeoutSeconds, $Process.Id
        Write-TruLog ('Watchdog: "{0}" {1}' -f $FilePath, $Why) -Level WARN
        return [pscustomobject]@{ ExitCode = $null; Output = @(); Why = $Why }
    }
    $Process.WaitForExit()
    $Output = @(Split-TruLines $OutTask.Result)
    $ErrorLines = @(Split-TruLines $ErrTask.Result)
    foreach ($OutLine in $Output) { Write-TruLog ('  out: {0}' -f $OutLine) -Level DEBUG }
    foreach ($ErrLine in $ErrorLines) { Write-TruLog ('  err: {0}' -f $ErrLine) -Level DEBUG }
    $Why = if ($ErrorLines.Count) { $ErrorLines[-1] } else { '' }
    return [pscustomobject]@{ ExitCode = $Process.ExitCode; Output = $Output; Why = $Why }
}

# ---- long tool calls with live output (winget, venv, pip) -----------------------------------------------------------
function New-TruStreamReader {
    param([System.IO.StreamReader]$Reader, [string]$Tag)
    $Buffer = New-Object char[] 4096
    return [pscustomobject]@{ Reader = $Reader; Buffer = $Buffer; Task = $Reader.ReadAsync($Buffer, 0, $Buffer.Length); Partial = ''; Done = $false; Tag = $Tag }
}

function Test-TruProgressLine {
    # progress bars and spinners (winget redraws them with CR): shown as progress, logged at most every 10 s
    param([string]$Line)
    if ($Line -match '\d+(\.\d+)?\s*[KMG]i?B\s*/\s*\d') { return $true }
    if ($Line -match '^\s*\d{1,3}\s*%\s*$') { return $true }
    return (($Line -replace '[^A-Za-z]', '').Length -lt 3)
}

function Write-TruStreamLine {
    param([pscustomobject]$Run, [string]$Line)
    $Text = $Line.Trim()
    if (!$Text) { return }
    if (!(Test-TruProgressLine $Text)) {
        $Run.Lines.Add($Text)
        $Run.LastLine = $Text
        Write-TruLog ('    | {0}' -f $Text)
        return
    }
    $Run.LastProgress = $Text
    if (((Get-Date) - $Run.LastProgressLog).TotalSeconds -lt 10) { return }
    $Run.LastProgressLog = Get-Date
    if (($Text -replace '[^A-Za-z0-9]', '').Length -lt 2) { return }
    Write-TruLog ('    | {0}' -f $Text)
}

function Receive-TruStreamData {
    # takes what one reader has delivered; returns $true when new data came
    param([pscustomobject]$Stream, [pscustomobject]$Run)
    if ($Stream.Done -or !$Stream.Task.IsCompleted) { return $false }
    $Count = $Stream.Task.Result
    if ($Count -le 0) {
        $Stream.Done = $true
        Write-TruStreamLine -Run $Run -Line $Stream.Partial
        $Stream.Partial = ''
        return $false
    }
    $Text = $Stream.Partial + [string]::new($Stream.Buffer, 0, $Count)
    $Pieces = $Text -split "[`r`n]"
    for ($Index = 0; $Index -lt $Pieces.Count - 1; $Index++) { Write-TruStreamLine -Run $Run -Line $Pieces[$Index] }
    $Stream.Partial = $Pieces[-1]
    $Stream.Task = $Stream.Reader.ReadAsync($Stream.Buffer, 0, $Stream.Buffer.Length)
    return $true
}

function Write-TruSilenceNote {
    param([pscustomobject]$Run, [string]$What, [int]$ProcessId)
    $Now = Get-Date
    if (($Now - $Run.LastData).TotalSeconds -lt $WatchdogSeconds -or ($Now - $Run.LastNote).TotalSeconds -lt $WatchdogSeconds) { return }
    $Run.LastNote = $Now
    $Last = if ($Run.LastProgress) { $Run.LastProgress } else { $Run.LastLine }
    Write-TruLog ('  ... {0}: no output for {1:N0} s, still running (PID {2}, {3:N0} s so far); last line: {4}' -f $What, ($Now - $Run.LastData).TotalSeconds, $ProcessId, ($Now - $Run.Started).TotalSeconds, $Last)
}

function Invoke-TruStreamProcess {
    # runs a long tool without a window; every output line goes to the screen and the log at once; silence longer
    # than WatchdogSeconds is reported; after TimeoutSeconds (default InstallTimeoutMinutes) the converter stops
    # waiting (process NOT ended)
    param([string]$FilePath, [string[]]$ArgumentList, [string]$What, [int]$TimeoutSeconds = 0, [string]$WorkingDirectory)
    if ($TimeoutSeconds -le 0) { $TimeoutSeconds = $InstallTimeoutMinutes * 60 }
    $StartInfo = New-TruStartInfo -FilePath $FilePath -ArgumentList $ArgumentList -WorkingDirectory $WorkingDirectory
    Write-TruLog ('run "{0}" {1}' -f $FilePath, $StartInfo.Arguments)
    try { $Process = [System.Diagnostics.Process]::Start($StartInfo) }
    catch { return [pscustomobject]@{ ExitCode = $null; Output = @(); Why = $_.Exception.Message; Hung = $false; Seconds = 0 } }
    $Started = Get-Date
    $Run = [pscustomobject]@{ Lines = (New-Object System.Collections.Generic.List[string]); LastLine = ''; LastProgress = ''; LastProgressLog = $Started; LastData = $Started; LastNote = $Started; Started = $Started }
    $Out = New-TruStreamReader -Reader $Process.StandardOutput -Tag 'out'
    $Err = New-TruStreamReader -Reader $Process.StandardError -Tag 'err'
    while ($true) {
        $GotOut = Receive-TruStreamData -Stream $Out -Run $Run
        $GotErr = Receive-TruStreamData -Stream $Err -Run $Run
        if ($GotOut -or $GotErr) { $Run.LastData = Get-Date }
        if ($Out.Done -and $Err.Done -and $Process.HasExited) { break }
        $Elapsed = ((Get-Date) - $Started).TotalSeconds
        Write-Progress -Id 2 -ParentId 1 -Activity $What -Status ('{0:N0} s; {1}' -f $Elapsed, $(if ($Run.LastProgress) { $Run.LastProgress } else { $Run.LastLine }))
        Write-TruSilenceNote -Run $Run -What $What -ProcessId $Process.Id
        if ($Elapsed -ge $TimeoutSeconds) {
            $Why = 'still running after {0:N0} s (PID {1}); not ended by the converter - let it finish or end it yourself, then start again' -f $TimeoutSeconds, $Process.Id
            Write-TruLog ('Watchdog: {0} {1}' -f $What, $Why) -Level WARN
            return [pscustomobject]@{ ExitCode = $null; Output = $Run.Lines.ToArray(); Why = $Why; Hung = $true; Seconds = $Elapsed }
        }
        Start-Sleep -Milliseconds 200
    }
    $Process.WaitForExit()
    Write-Progress -Id 2 -ParentId 1 -Activity $What -Completed
    $Seconds = ((Get-Date) - $Started).TotalSeconds
    Write-TruLog ('  {0}: exit {1} after {2:N1} s' -f $What, $Process.ExitCode, $Seconds)
    return [pscustomobject]@{ ExitCode = $Process.ExitCode; Output = $Run.Lines.ToArray(); Why = $Run.LastLine; Hung = $false; Seconds = $Seconds }
}

# ---- SHA-256 rule ---------------------------------------------------------------------------------------------------
function Test-TruSha256 {
    <#
    Kind Tested: Expected is this project's sum of the tested version; a mismatch is an info only, Continue stays true.
    Kind Source: Expected is the source's sum for exactly this file; a mismatch is a warning with default answer No,
    Continue is true only after an explicit yes (-Yes does not count). Never throws for a mismatch.
    Actual: the file's SHA-256 when already known (no second read).
    #>
    param([string]$Path, [string]$Expected, [ValidateSet('Tested', 'Source')][string]$Kind, [string]$What, [string]$Actual)
    if (!$Actual) { $Actual = Get-TruFileHash -Path $Path -Algorithm SHA256 }
    $Result = [pscustomobject]@{ Verdict = 'match'; Actual = $Actual; Expected = $Expected.ToLowerInvariant(); Continue = $true; Message = '' }
    if ($Actual -eq $Result.Expected) {
        $Result.Message = 'SHA-256 {0} = {1}' -f (Format-TruShort $Actual), $(if ($Kind -eq 'Tested') { 'tested version' } else { 'source sum' })
        return $Result
    }
    if ($Kind -eq 'Tested') {
        $Result.Verdict = 'not-tested'
        $Result.Message = 'info: not the tested file (tested with {0}): SHA-256 {1}, tested {2}' -f $What, (Format-TruShort $Actual), (Format-TruShort $Result.Expected)
        return $Result
    }
    $Name = Split-Path -Leaf $Path
    Write-TruLog ('{0}: SHA-256 {1} differs from the source sum {2}. The file may be damaged or replaced.' -f $Path, $Actual, $Result.Expected) -Level WARN
    $Result.Continue = Confirm-TruChoice -Question ('Use {0} anyway?' -f $Name) -DefaultYes $false -AllowAutoYes $false -MockKey $Name
    $Result.Verdict = if ($Result.Continue) { 'source-mismatch-accepted' } else { 'source-mismatch-declined' }
    $Result.Message = 'SHA-256 {0} differs from the source sum {1}; {2}' -f (Format-TruShort $Actual), (Format-TruShort $Result.Expected), $(if ($Result.Continue) { 'used after an explicit yes' } else { 'not used (default No)' })
    return $Result
}

function Format-TruShort {
    param([string]$Hash)
    if (!$Hash) { return '-' }
    return $Hash.Substring(0, [Math]::Min(8, $Hash.Length)) + '...'
}

function Test-TruTestedSum {
    # case (a) for a found tool file; Verdict 'no-reference' when the project has no tested sum for that file name
    param([string]$Path)
    $Name = Split-Path -Leaf $Path
    if (!$TestedSums.ContainsKey($Name)) { return [pscustomobject]@{ Verdict = 'no-reference'; Message = 'no tested SHA-256 for this file yet' } }
    $Reference = $TestedSums[$Name]
    return (Test-TruSha256 -Path $Path -Expected $Reference.Sha256 -Kind Tested -What $Reference.Version)
}

# ---- tool search ----------------------------------------------------------------------------------------------------
function Format-TruOrigin {
    param([hashtable]$Origin)
    $Parts = New-Object System.Collections.Generic.List[string]
    if ($Origin.Winget) { $Parts.Add('winget ' + $Origin.Winget) }
    if ($Origin.Repo) { $Parts.Add('GitHub https://github.com/' + $Origin.Repo + '/releases') }
    if ($Origin.Homepage) { $Parts.Add('homepage ' + $Origin.Homepage + ' (last way, by hand)') }
    return ('would come from: ' + ($Parts -join ' -> '))
}

function Get-TruOwnBinDirs {
    return @((Join-Path $ScriptDir 'bin'), (Join-Path $WorkDir 'bin'))
}

function Find-TruOnPath {
    param([string]$ExeName)
    $Commands = @(Get-Command $ExeName -All -CommandType Application -ErrorAction SilentlyContinue)
    foreach ($Command in $Commands) {
        if ($Command.Source -like '*\WindowsApps\*') { continue }
        Write-TruLog ('PATH candidate: {0}' -f $Command.Source) -Level DEBUG
        return $Command.Source
    }
    return $null
}

function Find-TruByPattern {
    param([string]$Pattern)
    Write-TruLog ('known-folder pattern: {0}' -f $Pattern) -Level DEBUG
    $Items = @(Get-Item -Path $Pattern -ErrorAction SilentlyContinue | Where-Object { !$_.PSIsContainer } | Sort-Object FullName -Descending)
    if (!$Items.Count) { return $null }
    return $Items[0].FullName
}

function Find-TruInFolder {
    param([string]$Folder, [string]$ExeName)
    if (!(Test-Path -LiteralPath $Folder -PathType Container)) { return $null }
    $Hit = @(Get-ChildItem -LiteralPath $Folder -Recurse -Depth 4 -File -Filter $ExeName -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notlike '*\_download\*' })
    if ($Hit.Count) { return $Hit[0].FullName }
    return $null
}

function Find-TruInOwnBin {
    param([string]$ExeName)
    foreach ($BinDir in (Get-TruOwnBinDirs)) {
        $Hit = Find-TruInFolder -Folder $BinDir -ExeName $ExeName
        if ($Hit) { return $Hit }
    }
    return $null
}

function Resolve-TruParamTool {
    # a parameter path: the file itself or the exe inside the given folder
    param([string]$ParamPath, [string[]]$ExeNames)
    if (!$ParamPath) { return $null }
    if (Test-Path -LiteralPath $ParamPath -PathType Leaf) { return (Resolve-Path -LiteralPath $ParamPath).Path }
    foreach ($ExeName in $ExeNames) {
        $Candidate = Join-Path $ParamPath $ExeName
        if (Test-Path -LiteralPath $Candidate -PathType Leaf) { return (Resolve-Path -LiteralPath $Candidate).Path }
    }
    return $null
}

function Find-TruTool {
    # the tool's place (Find-TruToolPlace), with a symbolic link resolved to its target
    param([string]$ParamPath, [string[]]$ExeNames, [string]$EnvName, [string[]]$KnownPatterns)
    $Found = Find-TruToolPlace -ParamPath $ParamPath -ExeNames $ExeNames -EnvName $EnvName -KnownPatterns $KnownPatterns
    if (!$Found.Path) { return $Found }
    $Target = Resolve-TruToolLink -Path $Found.Path
    if ($Target -eq $Found.Path) { return $Found }
    Write-TruLog ('{0} is a symbolic link: the tool runs from its target {1}' -f $Found.Path, $Target) -Level VERBOSE
    return [pscustomobject]@{ Path = $Target; FoundBy = ('{0}, link target' -f $Found.FoundBy) }
}

function Resolve-TruToolLink {
    # WinGet puts symbolic links into Microsoft\WinGet\Links (on PATH). A .NET Framework program started through such
    # a link looks for its DLLs next to the link, not next to the program: Steamless.CLI.exe from the link stops with
    # "Steamless.API ... not found" (measured 2026-12-14). The target is the real program; a link without a readable
    # target stays as it is.
    param([string]$Path)
    $Item = Get-Item -LiteralPath $Path -Force -ErrorAction SilentlyContinue
    if (!$Item -or $Item.LinkType -ne 'SymbolicLink') { return $Path }
    $Target = @($Item.Target | Where-Object { $_ })[0]
    if (!$Target) { return $Path }
    if (![IO.Path]::IsPathRooted($Target)) { $Target = Join-Path (Split-Path -Parent $Path) $Target }
    if (!(Test-Path -LiteralPath $Target -PathType Leaf)) { return $Path }
    return [IO.Path]::GetFullPath($Target)
}

function Find-TruToolPlace {
    # search order: parameter -> PATH -> environment variable -> known folders -> own bin; returns Path / FoundBy
    param([string]$ParamPath, [string[]]$ExeNames, [string]$EnvName, [string[]]$KnownPatterns)
    if ($ParamPath) {
        $Hit = Resolve-TruParamTool -ParamPath $ParamPath -ExeNames $ExeNames
        $Note = if ($Hit) { 'parameter' } else { 'parameter path not found: ' + $ParamPath }
        return [pscustomobject]@{ Path = $Hit; FoundBy = $Note }
    }
    foreach ($ExeName in $ExeNames) {
        $Hit = Find-TruOnPath $ExeName
        if ($Hit) { return [pscustomobject]@{ Path = $Hit; FoundBy = 'PATH' } }
    }
    $EnvValue = if ($EnvName) { [Environment]::GetEnvironmentVariable($EnvName) } else { '' }
    if ($EnvValue) {
        $Hit = Resolve-TruParamTool -ParamPath $EnvValue -ExeNames $ExeNames
        if ($Hit) { return [pscustomobject]@{ Path = $Hit; FoundBy = ('environment ' + $EnvName) } }
    }
    foreach ($Pattern in $KnownPatterns) {
        $Hit = Find-TruByPattern $Pattern
        if ($Hit) { return [pscustomobject]@{ Path = $Hit; FoundBy = 'known folder' } }
    }
    foreach ($ExeName in $ExeNames) {
        $Hit = Find-TruInOwnBin $ExeName
        if ($Hit) { return [pscustomobject]@{ Path = $Hit; FoundBy = 'own bin' } }
    }
    return [pscustomobject]@{ Path = $null; FoundBy = 'not found' }
}

function Get-TruProgramRoots {
    return @(${env:ProgramFiles}, ${env:ProgramFiles(x86)}, $LocalPrograms, (Join-Path $LocalPrograms 'Programs')) | Where-Object { $_ }
}

function Get-TruFileVersion {
    param([string]$Path)
    $Info = (Get-Item -LiteralPath $Path).VersionInfo
    if ($Info.ProductVersion) { return $Info.ProductVersion.Trim() }
    if ($Info.FileVersion) { return $Info.FileVersion.Trim() }
    return 'no version info'
}

function Add-TruToolRow {
    # one summary row for a found / missing tool, with the tested-sum check (case a); a missing tool becomes a need
    param([string]$Item, [string]$Key, [pscustomobject]$Hit, [string]$Version, [string]$Note)
    $NoteText = if ($Note) { '; ' + $Note } else { '' }
    if (!$Hit.Path) {
        Add-TruRow $Item 'missing' ('{0}; {1}{2}' -f $Hit.FoundBy, (Format-TruOrigin $ToolOrigins[$Key]), $NoteText)
        Add-TruNeed -Key $Key -Item $Item
        return
    }
    $Unfit = Get-TruUnfitReason -Key $Key -Path $Hit.Path -Version $Version
    if ($Unfit) {
        Add-TruRow $Item 'missing' ('{0} ({1}): {2}; {3}{4}' -f $Hit.Path, $Hit.FoundBy, $Unfit, (Format-TruOrigin $ToolOrigins[$Key]), $NoteText)
        Add-TruNeed -Key $Key -Item $Item
        return
    }
    $Info = Get-TruTestedInfo -Key $Key -Version $Version -Check (Test-TruTestedSum -Path $Hit.Path)
    Add-TruRow $Item 'ready' ('{0} ({1}), version {2}, {3}; {4}{5}' -f $Hit.Path, $Hit.FoundBy, $Version, (Get-TruMinText $Key), $Info, $NoteText)
}

function Get-TruUnfitReason {
    # older than a needed minimum version or a needed function missing = the tool cannot be used; '' = usable
    param([string]$Key, [string]$Path, [string]$Version)
    if (!(Test-TruMinVersion -Key $Key -Version $Version)) { return ('version {0} is older than the minimum {1} (a function this project uses is missing before)' -f $Version, $MinVersions[$Key]) }
    return (Test-TruToolFit -Key $Key -Path $Path)
}

function Get-TruTestedInfo {
    # a usable tool is ready either way: the tested version / file, or an info "tested with ..."
    param([string]$Key, [string]$Version, [pscustomobject]$Check)
    if ($Key -eq 'Packages') { return 'packages of requirements.txt (wheels: see the install lines)' }
    $SumText = if ($Check.Verdict -eq 'no-reference') { '' } else { '; ' + $Check.Message }
    if ((Test-TruTestedVersion -Key $Key -Version $Version) -and $Check.Verdict -ne 'not-tested') { return ('the tested version{0}' -f $SumText) }
    Write-TruLog ('{0}: version {1}; tested with {2} - another version is fine, info only' -f $Key, $Version, $TestedVersions[$Key])
    return ('info: tested with {0}{1}' -f $TestedVersions[$Key], $SumText)
}

function Get-TruMinText {
    param([string]$Key)
    if ($MinVersions.ContainsKey($Key)) { return ('minimum {0}' -f $MinVersions[$Key]) }
    if ($Key -eq 'RadVideo') { return ('no minimum version, function check: {0} found' -f ($RadNeeds -join ' / ')) }
    return 'no minimum version needed'
}

# ---- Python ---------------------------------------------------------------------------------------------------------
function Get-TruPythonRegistry {
    # PEP 514 entries (python.org installer), nothing is run
    $Found = New-Object System.Collections.Generic.List[string]
    foreach ($Hive in 'HKCU:\Software\Python\PythonCore', 'HKLM:\Software\Python\PythonCore', 'HKLM:\Software\WOW6432Node\Python\PythonCore') {
        foreach ($Key in @(Get-ChildItem -LiteralPath $Hive -ErrorAction SilentlyContinue)) {
            $Install = Get-ItemProperty -LiteralPath (Join-Path $Key.PSPath 'InstallPath') -ErrorAction SilentlyContinue
            if (!$Install) { continue }
            $Exe = if ($Install.ExecutablePath) { $Install.ExecutablePath } elseif ($Install.'(default)') { Join-Path $Install.'(default)' 'python.exe' } else { '' }
            if (!$Exe -or !(Test-Path -LiteralPath $Exe -PathType Leaf)) { continue }
            Write-TruLog ('Python candidate (registry {0}): {1}' -f $Key.PSChildName, $Exe) -Level DEBUG
            $Found.Add($Exe)
        }
    }
    return $Found
}

function Get-TruPythonCandidates {
    # parameter -> own venv in the work folder -> PATH -> registry -> known folders -> own bin
    param([string]$ParamPath)
    $List = New-Object System.Collections.Generic.List[object]
    if ($ParamPath) {
        $Hit = Resolve-TruParamTool -ParamPath $ParamPath -ExeNames @('python.exe')
        $List.Add([pscustomobject]@{ Path = $Hit; FoundBy = $(if ($Hit) { 'parameter' } else { 'parameter path not found: ' + $ParamPath }) })
        return $List
    }
    $Venv = Join-Path $WorkDir 'venv\Scripts\python.exe'
    if (Test-Path -LiteralPath $Venv -PathType Leaf) { $List.Add([pscustomobject]@{ Path = $Venv; FoundBy = 'work folder venv' }) }
    $OnPath = Find-TruOnPath 'python.exe'
    if ($OnPath) { $List.Add([pscustomobject]@{ Path = $OnPath; FoundBy = 'PATH' }) }
    foreach ($Exe in (Get-TruPythonRegistry)) { $List.Add([pscustomobject]@{ Path = $Exe; FoundBy = 'registry (PEP 514)' }) }
    foreach ($Root in (Get-TruProgramRoots)) {
        $Hit = Find-TruByPattern (Join-Path $Root 'Python\Python3*\python.exe')
        if ($Hit) { $List.Add([pscustomobject]@{ Path = $Hit; FoundBy = 'known folder' }) }
        $Hit = Find-TruByPattern (Join-Path $Root 'Python3*\python.exe')
        if ($Hit) { $List.Add([pscustomobject]@{ Path = $Hit; FoundBy = 'known folder' }) }
    }
    $Own = Find-TruInOwnBin 'python.exe'
    if ($Own) { $List.Add([pscustomobject]@{ Path = $Own; FoundBy = 'own bin' }) }
    return $List
}

function Resolve-TruRequirements {
    if ($RequirementsPath -and (Test-Path -LiteralPath $RequirementsPath -PathType Leaf)) { return (Resolve-Path -LiteralPath $RequirementsPath).Path }
    if ($RequirementsPath) { return $RequirementsPath }
    foreach ($Candidate in @((Join-Path $RepoRoot 'requirements.txt'), (Join-Path $ScriptDir 'requirements.txt'))) {
        if (Test-Path -LiteralPath $Candidate -PathType Leaf) { return $Candidate }
    }
    return $null
}

function Invoke-TruPythonCheck {
    # runs tru_converter_imports.py (a script file, never -c) with one interpreter; returns the parsed JSON or $null
    param([string]$Python, [string]$Requirements)
    $CheckScript = Join-Path $ScriptDir 'tru_converter_imports.py'
    if (!(Test-Path -LiteralPath $CheckScript -PathType Leaf)) { throw ('Missing part of the converter: {0}' -f $CheckScript) }
    $ReqArgument = if ($Requirements) { $Requirements } else { '' }
    $Run = Invoke-TruProcess -FilePath $Python -ArgumentList @('-E', '-X', 'utf8', $CheckScript, $ReqArgument) -TimeoutSeconds ($WatchdogSeconds * 2)
    if ($Run.ExitCode -ne 0 -or !$Run.Output.Count) {
        Write-TruLog ('{0}: import check failed (exit {1}): {2}' -f $Python, $Run.ExitCode, $Run.Why) -Level VERBOSE
        return $null
    }
    try { return ($Run.Output[-1] | ConvertFrom-Json) }
    catch { Write-TruLog ('{0}: unreadable check output: {1}' -f $Python, $Run.Output[-1]) -Level VERBOSE }
    return $null
}

function Get-TruPythonScore {
    # ranking of a checked interpreter: new enough, then 64-bit, then all packages import, then search order
    param([pscustomobject]$Report)
    $Score = 0
    if ([version]$Report.python -ge $MinPythonVersion) { $Score += 4 }
    if ($Report.bits -eq 64) { $Score += 2 }
    if (!@($Report.packages | Where-Object { !$_.ok }).Count) { $Score += 1 }
    return $Score
}

function Select-TruPython {
    # every candidate is checked once; the best score wins, ties keep the search order; all reports are kept for the
    # choice of the venv base
    param([object[]]$Candidates, [string]$Requirements)
    $Best = $null
    $Seen = @{}
    foreach ($Candidate in $Candidates) {
        if (!$Candidate.Path -or $Seen.ContainsKey($Candidate.Path.ToLowerInvariant())) { continue }
        $Seen[$Candidate.Path.ToLowerInvariant()] = $true
        $Report = Invoke-TruPythonCheck -Python $Candidate.Path -Requirements $Requirements
        if (!$Report) { continue }
        $Script:PythonReports.Add([pscustomobject]@{ Path = $Candidate.Path; FoundBy = $Candidate.FoundBy; Report = $Report })
        $Score = Get-TruPythonScore -Report $Report
        Write-TruLog ('Python {0} ({1}-bit) at {2}: score {3} of 7' -f $Report.python, $Report.bits, $Candidate.Path, $Score) -Level VERBOSE
        if ($Best -and $Best.Score -ge $Score) { continue }
        $Best = [pscustomobject]@{ Path = $Candidate.Path; FoundBy = $Candidate.FoundBy; Report = $Report; Score = $Score }
    }
    return $Best
}

function Select-TruVenvBase {
    # base interpreter for the work-folder venv: 3.9+, 64-bit, not the venv itself; the tested minor version first,
    # then the newest
    $VenvRoot = (Join-Path $WorkDir 'venv').ToLowerInvariant()
    $Usable = @($Script:PythonReports | Where-Object {
            !$_.Path.ToLowerInvariant().StartsWith($VenvRoot) -and [version]$_.Report.python -ge $MinPythonVersion -and $_.Report.bits -eq 64
        })
    if (!$Usable.Count) { return $null }
    $Tested = @($Usable | Where-Object { $_.Report.python -like ($TestedVersions.Python + '.*') })
    if ($Tested.Count) { return $Tested[0] }
    return @($Usable | Sort-Object { [version]$_.Report.python } -Descending)[0]
}

function Get-TruPackageText {
    param([pscustomobject]$Report)
    return (@($Report.packages | ForEach-Object { '{0} {1}' -f $_.name, $_.version }) -join ', ')
}

function Add-TruPackageRow {
    param([pscustomobject]$Pick, [string]$Requirements)
    if (!$Requirements) {
        Add-TruRow 'Python packages' 'warning' 'requirements.txt not found (repository root or next to the script); not checked'
        return
    }
    if ($Pick.Report.error) {
        Add-TruRow 'Python packages' 'warning' ('{0}: {1}' -f $Requirements, $Pick.Report.error)
        return
    }
    $Packages = @($Pick.Report.packages)
    $Missing = @($Packages | Where-Object { !$_.ok })
    foreach ($Package in $Missing) { Write-TruLog ('  {0} (import {1}): {2}' -f $Package.name, $Package.module, $Package.error) -Level VERBOSE }
    if (!$Missing.Count) {
        Add-TruRow 'Python packages' 'ready' ('{0} of {0} import ({1}): {2}' -f $Packages.Count, $Requirements, (Get-TruPackageText $Pick.Report))
        return
    }
    $MissingNames = @($Missing | ForEach-Object { $_.name }) -join ', '
    Add-TruRow 'Python packages' 'missing' ('{0} of {1} do not import: {2} ({3}); would be installed with pip into a venv in the work folder ({4})' -f $Missing.Count, $Packages.Count, $MissingNames, $Requirements, (Join-Path $WorkDir 'venv'))
    Add-TruNeed -Key 'Packages' -Item 'Python packages'
}

function Test-TruPython {
    $Requirements = Resolve-TruRequirements
    Write-TruLog ('requirements file: {0}' -f $(if ($Requirements) { $Requirements } else { 'not found' })) -Level VERBOSE
    $Candidates = @(Get-TruPythonCandidates -ParamPath $PythonPath)
    Write-TruLog ('Python candidates: {0}' -f $Candidates.Count) -Level VERBOSE
    $Pick = Select-TruPython -Candidates $Candidates -Requirements $Requirements
    $Script:PythonPick = $Pick
    if (!$Pick) {
        $Why = if ($PythonPath) { 'not usable: ' + $PythonPath } else { 'no Python found' }
        Add-TruRow 'Python' 'missing' ('{0}; {1}' -f $Why, (Format-TruOrigin $ToolOrigins.Python))
        Add-TruRow 'Python packages' 'missing' 'not checked (no Python)'
        Add-TruNeed -Key 'Python' -Item 'Python'
        Add-TruNeed -Key 'Packages' -Item 'Python packages'
        return 'Python missing'
    }
    $Version = [version]$Pick.Report.python
    if ($Version -lt $MinPythonVersion) {
        Add-TruRow 'Python' 'missing' ('{0} is Python {1}, need {2} or newer; {3}' -f $Pick.Path, $Version, $MinPythonVersion, (Format-TruOrigin $ToolOrigins.Python))
        Add-TruRow 'Python packages' 'missing' 'not checked (Python too old)'
        Add-TruNeed -Key 'Python' -Item 'Python'
        Add-TruNeed -Key 'Packages' -Item 'Python packages'
        return ('Python {0} too old' -f $Version)
    }
    $Tested = if (Test-TruTestedVersion -Key 'Python' -Version $Version.ToString()) { 'the tested version' } else { 'info: tested with ' + $TestedVersions.Python }
    Add-TruRow 'Python' 'ready' ('{0} ({1}), Python {2} {3}-bit, need {4}+, {5}' -f $Pick.Path, $Pick.FoundBy, $Version, $Pick.Report.bits, $MinPythonVersion, $Tested)
    Add-TruPackageRow -Pick $Pick -Requirements $Requirements
    return ('Python {0}' -f $Version)
}

# ---- ffmpeg, Steamless, RAD Video Tools -----------------------------------------------------------------------------
function Find-TruFfmpeg {
    param([string]$ParamPath)
    $WingetPackages = Join-Path $LocalPrograms 'Microsoft\WinGet\Packages'
    $Patterns = @(
        (Join-Path $WingetPackages 'Gyan.FFmpeg*\ffmpeg-*\bin\ffmpeg.exe'),
        (Join-Path $LocalPrograms 'Microsoft\WinGet\Links\ffmpeg.exe')
    )
    foreach ($Root in (Get-TruProgramRoots)) { $Patterns += (Join-Path $Root 'ffmpeg*\bin\ffmpeg.exe') }
    return (Find-TruTool -ParamPath $ParamPath -ExeNames @('ffmpeg.exe') -EnvName 'TRUDLC_FFMPEG' -KnownPatterns $Patterns)
}

function Get-TruFfmpegVersion {
    param([string]$Path)
    $Run = Invoke-TruProcess -FilePath $Path -ArgumentList @('-hide_banner', '-version')
    if ($Run.ExitCode -ne 0 -or !$Run.Output.Count) { return ('unknown ({0})' -f $Run.Why) }
    if ($Run.Output[0] -match '^ffmpeg version (\S+)') { return $Matches[1] }
    return $Run.Output[0]
}

function Get-TruFfmpegList {
    # names of one ffmpeg list (-decoders / -encoders / -formats / -protocols); -formats gives demuxers (D) and muxers (E)
    param([string]$Path, [string]$Option)
    $Run = Invoke-TruProcess -FilePath $Path -ArgumentList @('-hide_banner', $Option)
    $Names = @{ items = @{}; demuxers = @{}; muxers = @{} }
    if ($Run.ExitCode -ne 0) { return $Names }
    foreach ($Line in $Run.Output) { Add-TruFfmpegListLine -Names $Names -Option $Option -Line $Line }
    return $Names
}

function Add-TruFfmpegListLine {
    param([hashtable]$Names, [string]$Option, [string]$Line)
    if ($Option -eq '-protocols') {
        $Names.items[$Line.Trim()] = $true
        return
    }
    if ($Option -ne '-formats') {
        if ($Line -match '^\s*[VAS][A-Z.]{5}\s+(\S+)\s') { $Names.items[$Matches[1]] = $true }
        return
    }
    # ffmpeg 3.x: " DE name", newer: " DE  name" with a third column (d = device)
    if ($Line -notmatch '^ ([D. ])([E. ])[d. ]?\s+(\S+)') { return }
    $Demux = $Matches[1] -eq 'D'
    $Mux = $Matches[2] -eq 'E'
    foreach ($Name in ($Matches[3] -split ',')) {
        if ($Demux) { $Names.demuxers[$Name] = $true }
        if ($Mux) { $Names.muxers[$Name] = $true }
    }
}

function Test-TruFfmpegFit {
    # the ffmpeg functions this project uses ($FfmpegNeeds) and ffprobe.exe next to ffmpeg.exe (credits_convert.py);
    # returns '' when everything is there, else the reason
    param([string]$Path)
    $Lists = @{
        decoders = (Get-TruFfmpegList -Path $Path -Option '-decoders').items
        encoders = (Get-TruFfmpegList -Path $Path -Option '-encoders').items
        protocols = (Get-TruFfmpegList -Path $Path -Option '-protocols').items
    }
    $Formats = Get-TruFfmpegList -Path $Path -Option '-formats'
    $Lists.demuxers = $Formats.demuxers
    $Lists.muxers = $Formats.muxers
    $Missing = @($FfmpegNeeds | Where-Object { !$Lists[$_.List].ContainsKey($_.Name) } | ForEach-Object { '{0} {1} ({2})' -f ($_.List -replace 's$', ''), $_.Name, $_.For })
    Write-TruLog ('ffmpeg functions: {0} of {1} found ({2} decoders, {3} encoders, {4} demuxers, {5} muxers, {6} protocols listed)' -f ($FfmpegNeeds.Count - $Missing.Count), $FfmpegNeeds.Count, $Lists.decoders.Count, $Lists.encoders.Count, $Lists.demuxers.Count, $Lists.muxers.Count, $Lists.protocols.Count) -Level VERBOSE
    $Reasons = New-Object System.Collections.Generic.List[string]
    if ($Missing.Count) { $Reasons.Add(('this ffmpeg build lacks: {0}' -f ($Missing -join ', '))) }
    $Probe = Join-Path (Split-Path -Parent $Path) 'ffprobe.exe'
    if (!(Test-Path -LiteralPath $Probe -PathType Leaf)) { $Reasons.Add('no ffprobe.exe next to ffmpeg.exe (credits_convert.py needs it)') }
    return ($Reasons -join '; ')
}

function Get-TruSteamlessVersion {
    # Steamless.CLI.exe keeps the file version 3.1.0.0 in every 3.1 release (Steamless.CLI/Properties/AssemblyInfo.cs);
    # the release version is the one of Steamless.exe in the same release folder
    param([string]$Path)
    $Gui = Join-Path (Split-Path -Parent $Path) 'Steamless.exe'
    if (Test-Path -LiteralPath $Gui -PathType Leaf) { return (Get-TruFileVersion $Gui) }
    Write-TruLog ('Steamless: no Steamless.exe next to {0}; the version shown is the one of the CLI file (3.1.0.0 in every 3.1 release)' -f $Path) -Level WARN
    return (Get-TruFileVersion $Path)
}

function Test-TruToolFit {
    # functions a found tool must have besides its version; '' = fine
    param([string]$Key, [string]$Path)
    if ($Key -eq 'Ffmpeg') { return (Test-TruFfmpegFit -Path $Path) }
    if ($Key -eq 'RadVideo') { return (Test-TruRadFit -Path $Path) }
    return ''
}

function Test-TruRadFit {
    # RAD Video Tools by function, not by version: radvideo64.exe names the command lines it runs
    # in its help text ("Binkc", "BinkMix"); the file is only read, radvideo64.exe is not started (it opens a window)
    param([string]$Path)
    try { $Text = [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($Path)) }
    catch { return ('not readable: {0}' -f $_.Exception.Message) }
    $Missing = @($RadNeeds | Where-Object { $Text -notmatch ('(?i)\b{0}\b' -f [regex]::Escape($_)) })
    Write-TruLog ('RAD Video Tools functions: {0} of {1} command lines found in {2}' -f ($RadNeeds.Count - $Missing.Count), $RadNeeds.Count, $Path) -Level VERBOSE
    if (!$Missing.Count) { return '' }
    return ('this radvideo64.exe lacks the command lines {0} (scripts/credits_convert.py needs them)' -f ($Missing -join ', '))
}

function Test-TruTestedVersion {
    # $true when the found version is the tested one (ffmpeg "9.0.2-essentials_build-..." counts as 9.0.2, Python
    # 3.13.17 as 3.13); entries that are no version number (requirements.txt, ModLoader v1.2 = checked by SHA-256)
    # are not compared here
    param([string]$Key, [string]$Version)
    $Tested = [string]$TestedVersions[$Key]
    if ($Tested -notmatch '^[0-9]') { return $true }
    $Plain = ($Version -replace '^[^0-9]*', '') -replace '[^0-9.].*$', ''
    return ($Plain -eq $Tested -or $Plain.StartsWith($Tested + '.'))
}

function Find-TruSteamless {
    param([string]$ParamPath)
    $WingetPackages = Join-Path $LocalPrograms 'Microsoft\WinGet\Packages'
    $Patterns = @(
        (Join-Path $WingetPackages 'atom0s.Steamless*\Steamless.CLI.exe'),
        (Join-Path $WingetPackages 'atom0s.Steamless*\*\Steamless.CLI.exe'),
        (Join-Path $LocalPrograms 'Microsoft\WinGet\Links\Steamless.CLI.exe')
    )
    foreach ($Root in (Get-TruProgramRoots)) {
        $Patterns += (Join-Path $Root 'Steamless*\Steamless.CLI.exe')
        $Patterns += (Join-Path $Root 'Steamless*\*\Steamless.CLI.exe')
    }
    return (Find-TruTool -ParamPath $ParamPath -ExeNames @('Steamless.CLI.exe') -KnownPatterns $Patterns)
}

function Find-TruRadVideo {
    # the folders scripts/credits_convert.py searches, and the usual install folders
    param([string]$ParamPath)
    $Patterns = New-Object System.Collections.Generic.List[string]
    foreach ($Root in (Get-TruProgramRoots)) {
        foreach ($Sub in 'RADVideo', 'RAD Video Tools', 'RAD Game Tools\RAD Video Tools', 'RAD Game Tools', 'Epic Games Tools\RAD Video Tools', 'Bink') {
            $Patterns.Add((Join-Path (Join-Path $Root $Sub) 'radvideo64.exe'))
        }
    }
    return (Find-TruTool -ParamPath $ParamPath -ExeNames @('radvideo64.exe') -EnvName 'RAD_VIDEO_TOOLS' -KnownPatterns $Patterns)
}

function Test-TruTools {
    $PythonResult = Test-TruPython
    $Ffmpeg = Find-TruFfmpeg -ParamPath $FfmpegPath
    $FfmpegVersion = if ($Ffmpeg.Path) { Get-TruFfmpegVersion $Ffmpeg.Path } else { '' }
    Add-TruToolRow -Item 'ffmpeg' -Key 'Ffmpeg' -Hit $Ffmpeg -Version $FfmpegVersion
    $Script:Steamless = Find-TruSteamless -ParamPath $SteamlessPath
    Write-TruLog ('Steamless: {0} ({1}); needed or not is decided with the game exe' -f $Script:Steamless.Path, $Script:Steamless.FoundBy) -Level VERBOSE
    $Rad = Find-TruRadVideo -ParamPath $RadVideoPath
    $RadVersion = if ($Rad.Path) { Get-TruFileVersion $Rad.Path } else { '' }
    Add-TruToolRow -Item $ToolOrigins.RadVideo.Item -Key 'RadVideo' -Hit $Rad -Version $RadVersion
    Set-TruToolPaths -Ffmpeg $Ffmpeg.Path -Rad $Rad.Path
    return ('{0}; ffmpeg {1}; Steamless {2}; RAD {3}' -f $PythonResult, (Get-TruToolStateWord -Key 'Ffmpeg' -Path $Ffmpeg.Path), $(if ($Script:Steamless.Path) { 'found' } else { 'missing' }), (Get-TruToolStateWord -Key 'RadVideo' -Path $Rad.Path))
}

function Set-TruToolPaths {
    # the paths the build steps get as {Ffmpeg} {Ffprobe} {Steamless} {Rad}; a tool that is not usable stays empty
    param([string]$Ffmpeg, [string]$Rad)
    $Paths = @{ Ffmpeg = ''; Ffprobe = ''; Steamless = ''; Rad = '' }
    if ($Ffmpeg -and !(Get-TruNeed 'Ffmpeg')) {
        $Paths.Ffmpeg = $Ffmpeg
        $Probe = Join-Path (Split-Path -Parent $Ffmpeg) 'ffprobe.exe'
        if (Test-Path -LiteralPath $Probe -PathType Leaf) { $Paths.Ffprobe = $Probe }
    }
    if ($Script:Steamless.Path) { $Paths.Steamless = $Script:Steamless.Path }
    if ($Rad -and !(Get-TruNeed 'RadVideo')) { $Paths.Rad = $Rad }
    $Script:ToolPaths = $Paths
}

function Get-TruChainPython {
    # the Python of the build steps: the venv of the work folder (has the packages), else the Python the check chose
    $Venv = Join-Path $WorkDir 'venv\Scripts\python.exe'
    if (Test-Path -LiteralPath $Venv -PathType Leaf) { return $Venv }
    if ($Script:PythonPick -and [version]$Script:PythonPick.Report.python -ge $MinPythonVersion) { return $Script:PythonPick.Path }
    return ''
}

function Get-TruToolStateWord {
    # found / not usable (found, but too old or lacking a function) / missing, for the state.json line
    param([string]$Key, [string]$Path)
    if (!$Path) { return 'missing' }
    if (Get-TruNeed $Key) { return 'not usable' }
    return 'found'
}

# ---- game -----------------------------------------------------------------------------------------------------------
function Get-TruSteamLibraries {
    $SteamRoot = (Get-ItemProperty -LiteralPath 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).SteamPath
    if (!$SteamRoot) { return @() }
    $SteamRoot = [IO.Path]::GetFullPath(($SteamRoot -replace '/', '\'))
    Write-TruLog ('Steam: SteamPath {0}' -f $SteamRoot) -Level DEBUG
    $Libraries = New-Object System.Collections.Generic.List[string]
    $Libraries.Add($SteamRoot)
    $Vdf = Join-Path $SteamRoot 'steamapps\libraryfolders.vdf'
    if (!(Test-Path -LiteralPath $Vdf -PathType Leaf)) { return $Libraries }
    foreach ($Match in [regex]::Matches([IO.File]::ReadAllText($Vdf), '"path"\s+"([^"]+)"')) {
        $Libraries.Add(($Match.Groups[1].Value -replace '\\\\', '\'))
    }
    return @($Libraries | Select-Object -Unique)
}

function Find-TruSteamGame {
    $Found = New-Object System.Collections.Generic.List[object]
    foreach ($Library in (Get-TruSteamLibraries)) {
        $Manifest = Join-Path $Library 'steamapps\appmanifest_8140.acf'
        Write-TruLog ('Steam library {0}: appmanifest_8140.acf {1}' -f $Library, (Test-Path -LiteralPath $Manifest)) -Level DEBUG
        if (!(Test-Path -LiteralPath $Manifest -PathType Leaf)) { continue }
        $Match = [regex]::Match([IO.File]::ReadAllText($Manifest), '"installdir"\s+"([^"]+)"')
        if (!$Match.Success) { continue }
        $Folder = Join-Path $Library ('steamapps\common\' + $Match.Groups[1].Value)
        $Found.Add([pscustomobject]@{ Source = 'Steam'; Path = $Folder; Exe = 'tru.exe'; Detail = ('Steam library, appmanifest_8140.acf installdir "{0}"' -f $Match.Groups[1].Value) })
    }
    return $Found
}

function Find-TruGogGame {
    $Found = New-Object System.Collections.Generic.List[object]
    foreach ($Hive in 'HKLM:\SOFTWARE\WOW6432Node\GOG.com\Games', 'HKLM:\SOFTWARE\GOG.com\Games') {
        foreach ($Key in @(Get-ChildItem -LiteralPath $Hive -ErrorAction SilentlyContinue)) {
            $Values = Get-ItemProperty -LiteralPath $Key.PSPath -ErrorAction SilentlyContinue
            if (!$Values -or $Values.gameName -ne 'Tomb Raider: Underworld' -or !$Values.path) { continue }
            $ExeName = if ($Values.exe) { Split-Path -Leaf $Values.exe } else { 'tru.exe' }
            $Found.Add([pscustomobject]@{ Source = 'GOG'; Path = $Values.path.TrimEnd('\'); Exe = $ExeName; Detail = ('GOG registry entry {0}' -f $Key.PSChildName) })
        }
        if ($Found.Count) { break }
    }
    return $Found
}

function Get-TruGameCandidates {
    $All = @(Find-TruSteamGame) + @(Find-TruGogGame)
    $All = @($All | Where-Object { $_ -and (Test-Path -LiteralPath (Join-Path $_.Path $_.Exe) -PathType Leaf) })
    if ($GameSource -eq 'Any') { return $All }
    $Preferred = @($All | Where-Object { $_.Source -eq $GameSource })
    $Others = @($All | Where-Object { $_.Source -ne $GameSource })
    return @($Preferred + $Others)
}

function Select-TruGame {
    # -GameDir wins; else the found installs, the first offered for confirmation (interactive: a number or Enter)
    if ($GameDir) {
        if (!(Test-Path -LiteralPath (Join-Path $GameDir 'tru.exe') -PathType Leaf)) { return [pscustomobject]@{ Path = $null; Why = ('no tru.exe in -GameDir {0}' -f $GameDir) } }
        return [pscustomobject]@{ Path = (Resolve-Path -LiteralPath $GameDir).Path; Source = 'parameter'; Detail = '-GameDir (not confirmed again)'; Why = '' }
    }
    $Candidates = @(Get-TruGameCandidates)
    if (!$Candidates.Count) { return [pscustomobject]@{ Path = $null; Why = 'no Steam or GOG install found; give the folder with -GameDir' } }
    for ($Index = 0; $Index -lt $Candidates.Count; $Index++) {
        Write-TruLog ('  [{0}] {1}: {2} ({3})' -f ($Index + 1), $Candidates[$Index].Source, $Candidates[$Index].Path, $Candidates[$Index].Detail)
    }
    $Choice = Read-TruGameChoice -Count $Candidates.Count
    if ($Choice -lt 0) { return [pscustomobject]@{ Path = $null; Why = 'found, but not confirmed (non-interactive without -Yes, or answered no); use -GameDir' } }
    $Pick = $Candidates[$Choice]
    return [pscustomobject]@{ Path = $Pick.Path; Source = $Pick.Source; Detail = ($Pick.Detail + ', confirmed'); Why = '' }
}

function Read-TruGameChoice {
    # index of the confirmed install, -1 = none
    param([int]$Count)
    if ($Count -eq 1 -or $Yes -or !$Script:Interactive) {
        $Ok = Confirm-TruChoice -Question 'Use game folder [1]?' -DefaultYes $false -AllowAutoYes $true
        if ($Ok) { return 0 }
        return -1
    }
    $Answer = Read-Host ('Which game folder? 1-{0}, Enter = 1, n = none' -f $Count)
    Write-TruLog ('game folder choice -> "{0}"' -f $Answer) -Level VERBOSE
    if (!$Answer) { return 0 }
    $Number = 0
    if (![int]::TryParse($Answer, [ref]$Number) -or $Number -lt 1 -or $Number -gt $Count) { return -1 }
    return ($Number - 1)
}

function Get-TruExePaths {
    # tru.exe, the known backup names, install_dlc.py backups and the backup recorded in state.json (stage 2)
    param([string]$Folder)
    $Paths = New-Object System.Collections.Generic.List[string]
    foreach ($Name in $ExeFileNames) { $Paths.Add((Join-Path $Folder $Name)) }
    foreach ($Backup in @(Get-ChildItem -LiteralPath $Folder -Filter $ExeBackupPattern -File -ErrorAction SilentlyContinue)) { $Paths.Add($Backup.FullName) }
    $Recorded = $Script:State.exe.backup_path
    if ($Recorded) { $Paths.Add([string]$Recorded) }
    return @($Paths | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -Unique)
}

function Get-TruExeInventory {
    # md5 of every exe candidate in the game folder (read only)
    param([string]$Folder)
    $Inventory = New-Object System.Collections.Generic.List[object]
    foreach ($Path in (Get-TruExePaths -Folder $Folder)) {
        $Md5 = Get-TruFileHash -Path $Path -Algorithm MD5
        $Known = $KnownExes[$Md5]
        $Hint = $ExeHints[$Md5]
        $Kind = if ($Known) { $Known.Kind } elseif ($Hint) { $Hint.Kind } else { 'other' }
        $Text = if ($Known) { $Known.Text } elseif ($Hint) { $Hint.Text } else { 'not an original' }
        $Name = Split-Path -Leaf $Path
        $Inventory.Add([pscustomobject]@{ Name = $Name; Path = $Path; Md5 = $Md5; Kind = $Kind; Text = $Text; IsOriginal = [bool]$Known })
        Write-TruLog ('  {0}: md5 {1} = {2}' -f $Name, $Md5, $Text) -Level VERBOSE
    }
    return $Inventory
}

function Select-TruOriginalBackup {
    # the backup to convert from: Steamless output or GOG first (no Steamless needed), else the Steam original; the
    # backup recorded in state.json wins among equals
    param([object[]]$Backups)
    $Recorded = [string]$Script:State.exe.backup_path
    foreach ($Kind in @('steamless', 'gog', 'steam')) {
        $OfKind = @($Backups | Where-Object { $_.Kind -eq $Kind })
        if (!$OfKind.Count) { continue }
        $Mine = @($OfKind | Where-Object { $Recorded -and $_.Path -eq $Recorded })
        if ($Mine.Count) { return $Mine[0] }
        return $OfKind[0]
    }
    return $null
}

function Get-TruExeStage {
    <#
    Four stages:
      original  - tru.exe is the Steam v1.1 original, the Steamless output or the GOG exe (dark green);
      converted - tru.exe has the md5 this converter wrote (state.json exe.written_md5) and an original backup exists:
                  the backup is the source for the new run (green);
      unknown   - another tru.exe, but an original backup exists: go on with the backup, with a warning (yellow);
      norealign - tru.exe is the Steamless output made without --realign (2d3d469f...): yellow with the hint to run
                  Steamless again on the original with --realign; the backup is the source when there is one
                  (provisional);
      none      - neither tru.exe nor a backup is an original: missing, check or reinstall the game (red).
    #>
    param([object[]]$Inventory)
    $Main = @($Inventory | Where-Object { $_.Name -eq 'tru.exe' })[0]
    $Backups = @($Inventory | Where-Object { $_.Name -ne 'tru.exe' -and $_.IsOriginal })
    if ($Main.IsOriginal) { return [pscustomobject]@{ Stage = 'original'; Main = $Main; Source = $Main } }
    $Backup = Select-TruOriginalBackup -Backups $Backups
    $Written = [string]$Script:State.exe.written_md5
    if ($Backup -and $Written -and $Main.Md5 -eq $Written) { return [pscustomobject]@{ Stage = 'converted'; Main = $Main; Source = $Backup } }
    # provisional: the Steamless output without --realign is yellow with its own hint, with or without an original
    # backup; whether it may count as an original is open
    if ($Main.Kind -eq 'steamless-norealign') { return [pscustomobject]@{ Stage = 'norealign'; Main = $Main; Source = $Backup } }
    if ($Backup) { return [pscustomobject]@{ Stage = 'unknown'; Main = $Main; Source = $Backup } }
    return [pscustomobject]@{ Stage = 'none'; Main = $Main; Source = $null }
}

function Resolve-TruGameKind {
    # Steam / GOG for a folder; -GameDir is compared with the installs the registry knows, else ''
    param([pscustomobject]$Game)
    $MockKind = Get-TruMockValue 'gameKind'
    if ($MockKind) { return [string]$MockKind }
    if ($Game.Source -eq 'Steam' -or $Game.Source -eq 'GOG') { return $Game.Source }
    $Wanted = $Game.Path.TrimEnd('\')
    foreach ($Candidate in @(Get-TruGameCandidates)) {
        if ($Candidate.Path.TrimEnd('\') -eq $Wanted) { return $Candidate.Source }
    }
    return ''
}

function Get-TruRepairHint {
    # how to get the original tru.exe back; only for a recognised Steam / GOG install
    param([string]$Kind)
    switch ($Kind) {
        'Steam' { return 'Steam restores the original tru.exe: Library -> right-click Tomb Raider: Underworld -> Properties -> Installed Files -> "Verify integrity of game files".' }
        'GOG' { return 'GOG Galaxy restores the original tru.exe: Tomb Raider: Underworld -> Manage installation -> Verify / Repair; otherwise reinstall the game.' }
    }
    return ''
}

function Get-TruExeStageText {
    param([pscustomobject]$Stage, [string]$RepairHint)
    switch ($Stage.Stage) {
        'original' { return ('original: tru.exe = {0}' -f $Stage.Main.Text) }
        'converted' { return ('converted by this converter: tru.exe md5 = the one written last time (state.json); source for a new run = backup {0} ({1})' -f $Stage.Source.Name, $Stage.Source.Text) }
        'unknown' { return ('unknown exe, original backup found: tru.exe is not an original; the converter goes on with the backup {0} ({1})' -f $Stage.Source.Name, $Stage.Source.Text) }
        'norealign' { return (Get-TruNoRealignText -Stage $Stage -RepairHint $RepairHint) }
    }
    $Text = 'no original: neither tru.exe nor a backup is the Steam v1.1 original, the Steamless output or the GOG exe - the converter stops here'
    if ($RepairHint) { return ($Text + '. ' + $RepairHint) }
    return ($Text + '; check the game files or reinstall the game')
}

function Get-TruNoRealignText {
    param([pscustomobject]$Stage, [string]$RepairHint)
    $Text = 'tru.exe = {0} (md5 {1})' -f $Stage.Main.Text, (Format-TruShort $Stage.Main.Md5)
    if ($Stage.Source) { return ('{0}; the converter goes on with the backup {1} ({2})' -f $Text, $Stage.Source.Name, $Stage.Source.Text) }
    $Restore = if ($RepairHint) { $RepairHint } else { 'Restore the original tru.exe (check the game files or reinstall the game).' }
    return ('{0}; no original backup found: {1} Then run {2} on it (provisional: reported in yellow, not a stop)' -f $Text, $Restore, (Get-TruSteamlessCallText 'tru.exe'))
}

function Get-TruSteamlessCallText {
    # the Steamless call this converter offers and the md5 its output must have
    param([string]$ExeName)
    return ('Steamless.CLI.exe {0} {1} (output md5 must be {2})' -f ($SteamlessArguments -join ' '), $ExeName, (Format-TruShort $SteamlessOutputMd5))
}

function Add-TruExeRows {
    # game row (exe stage, coloured), a yellow row per backup made by Steamless without --realign, and the row that
    # says whether Steamless is needed
    param([pscustomobject]$Game, [object[]]$Inventory)
    $Stage = Get-TruExeStage -Inventory $Inventory
    $NeedsHint = $Stage.Stage -eq 'none' -or ($Stage.Stage -eq 'norealign' -and !$Stage.Source)
    $Hint = if ($NeedsHint) { Get-TruRepairHint (Resolve-TruGameKind $Game) } else { '' }
    $Script:RepairHint = if ($Stage.Stage -eq 'none') { $Hint } else { '' }
    $Script:ExeNoOriginal = $Stage.Stage -eq 'none'
    $Others = @($Inventory | Where-Object { $_.Name -ne 'tru.exe' } | ForEach-Object { '{0} = {1}' -f $_.Name, $_.Text })
    $OtherText = if ($Others.Count) { '; files: ' + ($Others -join ', ') } else { '' }
    $State = switch ($Stage.Stage) { 'unknown' { 'warning' } 'norealign' { 'warning' } 'none' { 'missing' } default { 'ready' } }
    Add-TruRow 'Game' $State ('{0}: {1} ({2}); tru.exe md5 {3}; {4}{5}' -f $Game.Source, $Game.Path, $Game.Detail, $Stage.Main.Md5, (Get-TruExeStageText -Stage $Stage -RepairHint $Hint), $OtherText) -Color $ExeStageColors[$Stage.Stage]
    foreach ($Stale in @($Inventory | Where-Object { $_.Name -ne 'tru.exe' -and $_.Kind -eq 'steamless-norealign' })) {
        Add-TruRow ('Steamless output ' + $Stale.Name) 'warning' ('md5 {0}: {1} ({2}); this file is not used' -f (Format-TruShort $Stale.Md5), $Stale.Text, (Get-TruSteamlessCallText '<original exe>'))
    }
    if ($Stage.Source) { Add-TruSteamlessRow -Source $Stage.Source -Inventory $Inventory }
    return $Stage
}

function Add-TruSteamlessRow {
    param([pscustomobject]$Source, [object[]]$Inventory)
    if ($Source.Kind -ne 'steam') {
        Add-TruRow 'Steamless' 'ready' ('not needed: the source exe {0} is already {1}' -f $Source.Name, $Source.Text)
        return
    }
    $Unpacked = @($Inventory | Where-Object { $_.Kind -eq 'steamless' })
    if ($Unpacked.Count) {
        Add-TruRow 'Steamless' 'ready' ('not needed: {0} is already the Steamless output' -f $Unpacked[0].Name)
        return
    }
    $Hit = $Script:Steamless
    $Version = if ($Hit.Path) { Get-TruSteamlessVersion $Hit.Path } else { '' }
    Write-TruLog ('Steamless needed: {0} is the Steam original; the later build step runs {1}' -f $Source.Name, (Get-TruSteamlessCallText $Source.Name)) -Level VERBOSE
    Add-TruToolRow -Item ('Steamless (for {0})' -f $Source.Name) -Key 'Steamless' -Hit $Hit -Version $Version -Note ('runs as ' + (Get-TruSteamlessCallText $Source.Name))
}

function Add-TruModLoaderRow {
    param([string]$Folder)
    $Asi = Join-Path $Folder 'ModLoader.asi'
    $Bink = Join-Path $Folder 'binkw32.dll'
    if (!(Test-Path -LiteralPath $Asi -PathType Leaf)) {
        Add-TruRow 'ModLoader' 'missing' ('no ModLoader.asi in the game folder; {0}' -f (Format-TruOrigin $ToolOrigins.ModLoader))
        Add-TruNeed -Key 'ModLoader' -Item 'ModLoader'
        return
    }
    $AsiCheck = Test-TruTestedSum -Path $Asi
    $BinkMd5 = if (Test-Path -LiteralPath $Bink -PathType Leaf) { Get-TruFileHash -Path $Bink -Algorithm MD5 } else { '' }
    $BinkText = Get-TruBinkText -Md5 $BinkMd5
    # another ModLoader.asi is an info only; a binkw32.dll that is not the loader proxy means ModLoader.asi is not loaded
    $State = if ($BinkMd5 -ne $BinkLoaderMd5) { 'warning' } else { 'ready' }
    $AsiText = if ($AsiCheck.Verdict -eq 'match') { 'the tested ' + $TestedVersions.ModLoader + ' (' + $AsiCheck.Message + ')' } else { $AsiCheck.Message }
    Add-TruRow 'ModLoader' $State ('ModLoader.asi {0}; {1}' -f $AsiText, $BinkText)
}

function Get-TruBinkText {
    param([string]$Md5)
    if (!$Md5) { return 'binkw32.dll missing (the ASI loader proxy that comes with ModLoader)' }
    if ($Md5 -eq $BinkLoaderMd5) { return 'binkw32.dll = ASI loader proxy (md5 5afebc08...)' }
    if ($Md5 -eq $BinkOriginalMd5) { return 'binkw32.dll is the game''s own RAD Bink: the ModLoader proxy is missing, ModLoader.asi is not loaded' }
    return ('binkw32.dll md5 {0}: not known' -f $Md5)
}

function Test-TruGame {
    $Game = Select-TruGame
    if (!$Game.Path) {
        Add-TruRow 'Game' 'missing' $Game.Why
        return $null
    }
    Write-TruLog ('game folder: {0} ({1})' -f $Game.Path, $Game.Source) -Level VERBOSE
    $Inventory = @(Get-TruExeInventory -Folder $Game.Path)
    $Stage = Add-TruExeRows -Game $Game -Inventory $Inventory
    Add-TruModLoaderRow -Folder $Game.Path
    $Game | Add-Member -NotePropertyName ExeStage -NotePropertyValue $Stage.Stage
    # the original the build steps start from ({ExeSource}) and its kind (When.ExeSourceKind)
    $Game | Add-Member -NotePropertyName ExeSourcePath -NotePropertyValue $(if ($Stage.Source) { $Stage.Source.Path } else { '' })
    $Game | Add-Member -NotePropertyName ExeSourceKind -NotePropertyValue $(if ($Stage.Source -and $Stage.Source.IsOriginal) { $Stage.Source.Kind } else { '' })
    return $Game
}

# ---- DLC files ------------------------------------------------------------------------------------------------------
function Resolve-TruDlcDir {
    if ($DlcDir) { return $DlcDir }
    if (!$Script:Interactive) { return $null }
    $Answer = Read-Host 'Folder with your Xbox 360 DLC files (pack10.000, pack11.000, credits_DLC*.wmv; subfolders are searched)'
    Write-TruLog ('DLC folder answer: "{0}"' -f $Answer) -Level VERBOSE
    if (!$Answer) { return $null }
    return $Answer.Trim('"', ' ')
}

function Find-TruDlcCandidates {
    # every file below Root whose name is one of the wanted names (case-insensitive), grouped by name
    param([string]$Root)
    $Wanted = @{}
    foreach ($Spec in $DlcFiles) { $Wanted[$Spec.Name.ToLowerInvariant()] = New-Object System.Collections.Generic.List[object] }
    $Files = @(Get-ChildItem -LiteralPath $Root -Recurse -File -ErrorAction SilentlyContinue)
    Write-TruLog ('DLC folder {0}: {1} files below it' -f $Root, $Files.Count) -Level VERBOSE
    foreach ($File in $Files) {
        $Key = $File.Name.ToLowerInvariant()
        if (!$Wanted.ContainsKey($Key)) { continue }
        $Wanted[$Key].Add($File)
    }
    return $Wanted
}

function Get-TruFileStamp {
    param([System.IO.FileInfo]$File)
    return $File.LastWriteTimeUtc.ToString('o')
}

function ConvertTo-TruStampText {
    # a stamp read back from state.json: PowerShell 7 turns ISO date texts into [datetime] (ConvertFrom-Json), Windows
    # PowerShell 5.1 keeps the text; both give the text of Get-TruFileStamp again
    param([object]$Value)
    if ($Value -is [datetime]) { return $Value.ToUniversalTime().ToString('o') }
    return [string]$Value
}

function Find-TruVerifiedEarlier {
    # an md5 that an earlier run verified for this file, if path, size and time are unchanged (state.json dlc.data)
    param([System.IO.FileInfo]$File, [hashtable]$Spec)
    $Old = Get-TruPrevStep 'dlc'
    if (!$Old -or !$Old.PSObject.Properties['data'] -or !$Old.data) { return $null }
    foreach ($Entry in @($Old.data.files)) {
        if ($Entry.path -ne $File.FullName -or [long]$Entry.size -ne $File.Length) { continue }
        if ((ConvertTo-TruStampText $Entry.stamp) -ne (Get-TruFileStamp $File) -or $Entry.md5 -ne $Spec.Md5) { continue }
        return $Entry
    }
    return $null
}

function Test-TruDlcFile {
    # size first, then md5 of each same-size candidate; the first match wins. A wrong file = missing ("with a wrong
    # md5 we stop, data would be missing otherwise").
    param([hashtable]$Spec, [object[]]$Candidates, [System.Collections.Generic.List[object]]$Verified)
    if (!$Candidates.Count) {
        Add-TruRow $Spec.Name 'missing' ('{0}: not found below the DLC folder' -f $Spec.What)
        return $false
    }
    $Notes = New-Object System.Collections.Generic.List[string]
    foreach ($File in $Candidates) {
        if ($File.Length -ne $Spec.Size) {
            $Notes.Add(('{0}: size {1:N0}, expected {2:N0}' -f $File.FullName, $File.Length, $Spec.Size))
            continue
        }
        $Earlier = Find-TruVerifiedEarlier -File $File -Spec $Spec
        $Md5 = if ($Earlier) { $Spec.Md5 } else { Get-TruDlcMd5 -File $File }
        if ($Md5 -eq $Spec.Md5) {
            $How = if ($Earlier) { 'md5 ok in an earlier run, file unchanged (path, size, time) - not hashed again' } else { 'md5 ok' }
            Add-TruRow $Spec.Name 'ready' ('{0}: {1}, {2} ({3})' -f $Spec.What, $File.FullName, $How, (Format-TruShort $Md5))
            $Verified.Add([ordered]@{ name = $Spec.Name; path = $File.FullName; size = $File.Length; stamp = (Get-TruFileStamp $File); md5 = $Md5 })
            return $true
        }
        $Notes.Add(('{0}: md5 {1}, expected {2}' -f $File.FullName, $Md5, $Spec.Md5))
    }
    $Script:DlcMismatch = $true
    Add-TruRow $Spec.Name 'missing' ('{0}: found, but not the known file: {1}. The converter stops here: with another file, data would be missing. Use the original Xbox 360 file.' -f $Spec.What, ($Notes -join '; '))
    return $false
}

function Get-TruDlcMd5 {
    param([System.IO.FileInfo]$File)
    Write-TruLog ('  md5 {0} ({1:N0} MB) ...' -f $File.FullName, ($File.Length / 1MB))
    return (Get-TruFileHash -Path $File.FullName -Algorithm MD5)
}

function Test-TruDlc {
    # returns Text (result) and Files (verified files for state.json)
    $Verified = New-Object System.Collections.Generic.List[object]
    $Root = Resolve-TruDlcDir
    if (!$Root) {
        Add-TruRow 'DLC files' 'missing' 'no DLC folder given: start again with -DlcDir <folder with pack10.000, pack11.000, credits_DLC1.wmv, credits_DLC2.wmv> (subfolders are searched)'
        return [pscustomobject]@{ Text = 'no DLC folder'; Ok = $false; Files = @() }
    }
    if (!(Test-Path -LiteralPath $Root -PathType Container)) {
        Add-TruRow 'DLC files' 'missing' ('DLC folder not found: {0}' -f $Root)
        return [pscustomobject]@{ Text = 'DLC folder not found'; Ok = $false; Files = @() }
    }
    $Found = Find-TruDlcCandidates -Root $Root
    $Ready = 0
    $Seen = 0
    foreach ($Spec in $DlcFiles) {
        # ToArray(): @() around a generic List throws "argument types do not match" in Windows PowerShell 5.1 here
        $Candidates = $Found[$Spec.Name.ToLowerInvariant()].ToArray()
        $Seen += $Candidates.Count
        if (Test-TruDlcFile -Spec $Spec -Candidates $Candidates -Verified $Verified) { $Ready++ }
    }
    if (!$Seen) {
        Write-TruLog ('No DLC file below {0}. Point -DlcDir at the folder that holds pack10.000 / pack11.000.' -f $Root) -Level WARN
    }
    $Text = '{0} of {1} DLC files ok' -f $Ready, $DlcFiles.Count
    if ($Script:DlcMismatch) { $Text += '; a file does not match - stop' }
    return [pscustomobject]@{ Text = $Text; Ok = ($Ready -eq $DlcFiles.Count); Files = $Verified.ToArray(); Root = (Resolve-Path -LiteralPath $Root).Path }
}

# ---- space ----------------------------------------------------------------------------------------------------------
function Get-TruSpaceEstimate {
    <#
    ESTIMATE, not measured for the converter yet. Parts:
      Xbox DLC files unpacked in the work folder: assumed as large as pack10.000 + pack11.000 (2.16 GB, sizes from
        docs/data/playerpath_manifest.json) - the real unpacked size is not measured;
      built PC files (mods): 2 GB (docs/INSTALL.md: "the new mods\ (2 GB)");
      end credits: 1.5 GB temporary (docs/INSTALL.md: "The credits need about 1.5 GB of temporary space");
      Python venv with the packages: 0.5 GB (assumption);
      plus 25 % margin.
    #>
    $PackBytes = [double]0
    foreach ($Spec in $DlcFiles) { if ($Spec.Name -like 'pack*') { $PackBytes += $Spec.Size } }
    $Sum = $PackBytes + 2GB + 1.5GB + 0.5GB
    return [Math]::Ceiling($Sum * 1.25 / 1GB)
}

function Get-TruFreeSpace {
    param([string]$Path)
    $Root = [IO.Path]::GetPathRoot([IO.Path]::GetFullPath($Path))
    $Drive = New-Object System.IO.DriveInfo($Root)
    return [pscustomobject]@{ Root = $Root; Free = [double]$Drive.AvailableFreeSpace; Total = [double]$Drive.TotalSize }
}

function Add-TruSpaceRow {
    param([string]$Item, [string]$Path, [double]$NeedGB, [string]$Why)
    try { $Space = Get-TruFreeSpace -Path $Path }
    catch {
        Add-TruRow $Item 'warning' ('free space not readable for {0}: {1}' -f $Path, $_.Exception.Message)
        return
    }
    $FreeGB = $Space.Free / 1GB
    $State = if ($FreeGB -ge $NeedGB) { 'ready' } else { 'missing' }
    Add-TruRow $Item $State ('{0} {1:N1} GB free of {2:N1} GB, need about {3:N1} GB ({4})' -f $Space.Root, $FreeGB, ($Space.Total / 1GB), $NeedGB, $Why)
}

function Test-TruSpace {
    param([pscustomobject]$Game)
    $Estimate = Get-TruSpaceEstimate
    $NeedGB = if ($RequiredSpaceGB -gt 0) { $RequiredSpaceGB } else { $Estimate }
    $Why = if ($RequiredSpaceGB -gt 0) { '-RequiredSpaceGB' } else { 'estimate, not measured: unpacked DLC + 2 GB mods + 1.5 GB credits + 0.5 GB venv + 25 %' }
    # the game drive gets the new mods folder (2 GB, docs/INSTALL.md) + margin; same drive = both needs together
    $GameNeedGB = 2.5
    $SameDrive = $Game -and $Game.Path -and ([IO.Path]::GetPathRoot($Game.Path) -eq [IO.Path]::GetPathRoot([IO.Path]::GetFullPath($WorkDir)))
    if ($SameDrive) {
        Add-TruSpaceRow -Item 'Space (work folder + game)' -Path $WorkDir -NeedGB ($NeedGB + $GameNeedGB) -Why ($Why + '; game folder on the same drive: + 2.5 GB')
        return ('need {0} GB + {1} GB on one drive' -f $NeedGB, $GameNeedGB)
    }
    Add-TruSpaceRow -Item 'Space (work folder)' -Path $WorkDir -NeedGB $NeedGB -Why $Why
    if ($Game -and $Game.Path) { Add-TruSpaceRow -Item 'Space (game drive)' -Path $Game.Path -NeedGB $GameNeedGB -Why 'new mods folder 2 GB (docs/INSTALL.md) + margin' }
    return ('need {0} GB work folder, {1} GB game drive' -f $NeedGB, $GameNeedGB)
}

# ---- source sum check on request (case b) ---------------------------------------------------------------------------
function Test-TruVerifyRequest {
    if (!$VerifyFile) { return }
    if (!$VerifySha256 -or $VerifySha256 -notmatch '^[0-9a-fA-F]{64}$') {
        Add-TruRow 'Source SHA-256 check' 'warning' '-VerifyFile needs -VerifySha256 with 64 hex digits'
        return
    }
    if (!(Test-Path -LiteralPath $VerifyFile -PathType Leaf)) {
        Add-TruRow 'Source SHA-256 check' 'warning' ('file not found: {0}' -f $VerifyFile)
        return
    }
    $Check = Test-TruSha256 -Path $VerifyFile -Expected $VerifySha256 -Kind Source -What 'source sum'
    $State = if ($Check.Verdict -eq 'match') { 'ready' } else { 'warning' }
    Add-TruRow 'Source SHA-256 check' $State ('{0}: {1}' -f $VerifyFile, $Check.Message)
}

# ---- install: winget ------------------------------------------------------------------------------------------------
function Find-TruWinget {
    if ((Get-TruMockValue 'wingetAvailable') -eq $false) { return $null }
    $Command = @(Get-Command 'winget.exe' -CommandType Application -ErrorAction SilentlyContinue)
    if (!$Command.Count) { return $null }
    return $Command[0].Source
}

function Get-TruWingetArguments {
    param([string]$Id, [bool]$UserScope)
    $List = @('install', '--id', $Id, '--exact', '--accept-package-agreements', '--accept-source-agreements', '--disable-interactivity')
    if ($UserScope) { $List += @('--scope', 'user') }
    return $List
}

function Invoke-TruWingetCall {
    # the real winget, or the test mock: "winget" -> <id> -> exit / lines / command / foundPath
    param([string]$Winget, [string]$Key, [string]$Id, [string[]]$ArgumentList)
    $Mock = Get-TruMockValue 'winget' $Id
    if (!$Mock -and (Test-TruMockActive)) {
        Write-TruLog ('TEST MOCK: winget {0} is not in the test mock - a test never runs the real winget' -f $Id) -Level WARN
        return [pscustomobject]@{ ExitCode = 1; Output = @(); Why = 'not in the test mock (a test never runs the real winget)'; Hung = $false; Seconds = 0 }
    }
    if (!$Mock) { return (Invoke-TruStreamProcess -FilePath $Winget -ArgumentList $ArgumentList -What ('winget install ' + $Id)) }
    Write-TruLog ('MOCK winget {0}' -f (ConvertTo-TruArgumentLine $ArgumentList)) -Level WARN
    if ($Mock.PSObject.Properties['foundPath'] -and $Mock.foundPath) { $Script:MockFound[$Key] = Resolve-TruMockPath $Mock.foundPath }
    if ($Mock.PSObject.Properties['command'] -and $Mock.command) {
        $Command = @($Mock.command)
        $Rest = @($Command | Select-Object -Skip 1 | ForEach-Object { if ($_ -like '*.ps1') { Resolve-TruMockPath $_ } else { $_ } })
        return (Invoke-TruStreamProcess -FilePath $Command[0] -ArgumentList $Rest -What ('winget install ' + $Id + ' (mock command)'))
    }
    foreach ($Line in @($Mock.lines)) { if ($Line) { Write-TruLog ('    | {0}' -f $Line) } }
    $Lines = @($Mock.lines | Where-Object { $_ })
    $Last = if ($Lines.Count) { $Lines[-1] } else { '' }
    return [pscustomobject]@{ ExitCode = [int]$Mock.exit; Output = $Lines; Why = $Last; Hung = $false; Seconds = 0 }
}

function Install-TruByWinget {
    param([string]$Key)
    $Origin = $ToolOrigins[$Key]
    if (!$Origin.Winget) { return $null }
    $Winget = Find-TruWinget
    if (!$Winget) {
        Write-TruLog ('{0}: winget not found on this PC; next way' -f $Origin.Item)
        return $null
    }
    $Run = Invoke-TruWingetCall -Winget $Winget -Key $Key -Id $Origin.Winget -ArgumentList (Get-TruWingetArguments -Id $Origin.Winget -UserScope $Origin.UserScope)
    if ($Run.ExitCode -eq $WingetNoApplicableInstaller -and $Origin.UserScope) {
        Write-TruLog ('{0}: winget has no user-scope installer; trying again without --scope (may ask for admin rights)' -f $Origin.Item)
        $Run = Invoke-TruWingetCall -Winget $Winget -Key $Key -Id $Origin.Winget -ArgumentList (Get-TruWingetArguments -Id $Origin.Winget -UserScope $false)
    }
    if ($Run.Hung) { return [pscustomobject]@{ Path = $null; FoundBy = ''; Way = 'winget'; Why = $Run.Why; Hung = $true } }
    if ($Run.ExitCode -ne 0 -and $Run.ExitCode -ne $WingetAlreadyInstalled) {
        Write-TruLog ('{0}: winget failed (exit {1}): {2}; next way' -f $Origin.Item, $Run.ExitCode, $Run.Why) -Level WARN
        return $null
    }
    $Hit = Find-TruAfterInstall -Key $Key
    if (!$Hit) {
        Write-TruLog ('{0}: winget reported exit {1}, but the tool is not found (a new console may be needed for PATH); next way' -f $Origin.Item, $Run.ExitCode) -Level WARN
        return $null
    }
    $Script:Changes.Add(('winget install {0}' -f $Origin.Winget))
    return [pscustomobject]@{ Path = $Hit; FoundBy = ('winget ' + $Origin.Winget); Way = 'winget'; Why = ''; Hung = $false }
}

function Find-TruAfterInstall {
    # searches the tool again without the parameter path (a winget install lands in its own folders)
    param([string]$Key)
    if ($Script:MockFound.ContainsKey($Key)) { return $Script:MockFound[$Key] }
    switch ($Key) {
        'Python' {
            $Pick = Select-TruPython -Candidates @(Get-TruPythonCandidates -ParamPath '') -Requirements (Resolve-TruRequirements)
            if ($Pick -and [version]$Pick.Report.python -ge $MinPythonVersion) { return $Pick.Path }
            return $null
        }
        'Ffmpeg' { return (Find-TruFfmpeg -ParamPath '').Path }
        'Steamless' { return (Find-TruSteamless -ParamPath '').Path }
        'RadVideo' { return (Find-TruRadVideo -ParamPath '').Path }
        'ModLoader' { return (Find-TruInFolder -Folder (Join-Path $WorkDir 'bin') -ExeName 'ModLoader.asi') }
    }
    return $null
}

# ---- install: GitHub release ----------------------------------------------------------------------------------------
function Get-TruGitHubRelease {
    # releases/latest of a repository, or the test mock: "github" -> <repo> -> release JSON file
    param([string]$Repo)
    $MockFile = Get-TruMockValue 'github' $Repo
    if ($MockFile) {
        $Path = Resolve-TruMockPath $MockFile
        Write-TruLog ('MOCK GitHub API {0}: {1}' -f $Repo, $Path) -Level WARN
        return ([IO.File]::ReadAllText($Path) | ConvertFrom-Json)
    }
    if (Test-TruMockActive) { throw ('TEST MOCK: GitHub {0} is not in the test mock - a test never asks the real API' -f $Repo) }
    $Uri = 'https://api.github.com/repos/{0}/releases/latest' -f $Repo
    Write-TruLog ('GET {0}' -f $Uri)
    $ProgressPreference = 'SilentlyContinue'
    return (Invoke-RestMethod -Uri $Uri -Headers @{ 'User-Agent' = $UserAgent; 'Accept' = 'application/vnd.github+json' } -TimeoutSec $WatchdogSeconds)
}

function Get-TruAssetDigest {
    param([object]$Asset)
    if (!$Asset.PSObject.Properties['digest'] -or !$Asset.digest) { return '' }
    if ([string]$Asset.digest -match '^sha256:([0-9a-fA-F]{64})$') { return $Matches[1].ToLowerInvariant() }
    return ''
}

function Open-TruDownloadSource {
    # the HTTP response stream, or for the test mock ("download" -> <asset name> -> local file) a file stream
    param([string]$Url, [string]$Name)
    $MockFile = Get-TruMockValue 'download' $Name
    if ($MockFile) {
        $Path = Resolve-TruMockPath $MockFile
        Write-TruLog ('MOCK download {0}: copy of {1}' -f $Name, $Path) -Level WARN
        $File = [IO.File]::OpenRead($Path)
        return [pscustomobject]@{ Stream = $File; Length = $File.Length; Response = $null }
    }
    if (Test-TruMockActive) { throw ('TEST MOCK: download {0} is not in the test mock - a test never downloads' -f $Name) }
    $Request = [Net.HttpWebRequest]::Create($Url)
    $Request.UserAgent = $UserAgent
    $Request.Timeout = $WatchdogSeconds * 1000
    $Request.ReadWriteTimeout = $InstallTimeoutMinutes * 60000
    $Response = $Request.GetResponse()
    return [pscustomobject]@{ Stream = $Response.GetResponseStream(); Length = $Response.ContentLength; Response = $Response }
}

function Save-TruDownload {
    # download to <target>.part with progress, a line every 15 s and the patient watchdog, then rename
    param([string]$Url, [string]$Name, [string]$Target)
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Target) | Out-Null
    $Part = $Target + '.part'
    $Source = Open-TruDownloadSource -Url $Url -Name $Name
    $Output = [IO.File]::Create($Part)
    $Activity = 'download ' + $Name
    try {
        $Buffer = New-Object byte[] (1MB)
        $Done = [long]0
        $Started = Get-Date
        $LastLine = $Started
        Write-TruLog ('download {0} ({1:N1} MB) -> {2}' -f $Url, ($Source.Length / 1MB), $Part)
        while ($true) {
            $Count = Read-TruChunkPatient -Stream $Source.Stream -Buffer $Buffer -What $Activity -Done $Done
            if ($Count -le 0) { break }
            $Output.Write($Buffer, 0, $Count)
            $Done += $Count
            Show-TruHashProgress -Activity $Activity -Done $Done -Total $Source.Length -Started $Started
            if (((Get-Date) - $LastLine).TotalSeconds -lt 15) { continue }
            $LastLine = Get-Date
            Write-TruLog ('  {0}: {1:N1} of {2:N1} MB' -f $Activity, ($Done / 1MB), ($Source.Length / 1MB))
        }
        Write-TruLog ('  {0}: {1:N1} MB in {2:N1} s' -f $Activity, ($Done / 1MB), ((Get-Date) - $Started).TotalSeconds)
    }
    finally {
        $Output.Dispose()
        $Source.Stream.Dispose()
        if ($Source.Response) { $Source.Response.Dispose() }
        Write-Progress -Id 2 -ParentId 1 -Activity $Activity -Completed
    }
    Move-Item -LiteralPath $Part -Destination $Target -Force
}

function Test-TruDownloadSums {
    # the SHA-256 rule for a downloaded asset; returns $true when the file may be used
    param([string]$Path, [string]$Name, [string]$Digest)
    $Actual = Get-TruFileHash -Path $Path -Algorithm SHA256
    $TestedOk = $false
    if ($TestedAssetSums.ContainsKey($Name)) {
        $Tested = Test-TruSha256 -Path $Path -Expected $TestedAssetSums[$Name] -Kind Tested -What ('tested ' + $Name) -Actual $Actual
        $TestedOk = $Tested.Verdict -eq 'match'
        Write-TruLog ('  {0}: {1}' -f $Name, $Tested.Message)
    }
    else { Write-TruLog ('  {0}: SHA-256 {1}; info: no tested sum of this project for this file (not the tested version)' -f $Name, (Format-TruShort $Actual)) }
    if ($Digest) {
        $Source = Test-TruSha256 -Path $Path -Expected $Digest -Kind Source -What 'GitHub asset digest' -Actual $Actual
        Write-TruLog ('  {0}: {1}' -f $Name, $Source.Message)
        return $Source.Continue
    }
    if ($TestedOk) {
        Write-TruLog ('  {0}: no source sum published (GitHub digest empty); the file matches this project''s tested sum' -f $Name)
        return $true
    }
    Write-TruLog ('{0}: no source sum published (GitHub digest empty) and no matching tested sum. The file cannot be checked.' -f $Name) -Level WARN
    return (Confirm-TruChoice -Question ('Use {0} without a source sum?' -f $Name) -DefaultYes $false -AllowAutoYes $true -MockKey $Name)
}

function Expand-TruZip {
    # unzips with a line per 15 s; refuses entries that would land outside the target folder
    param([string]$Zip, [string]$Destination)
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    New-Item -ItemType Directory -Force -Path $Destination | Out-Null
    $Root = [IO.Path]::GetFullPath($Destination).TrimEnd('\') + '\'
    $Archive = [IO.Compression.ZipFile]::OpenRead($Zip)
    try {
        $Entries = @($Archive.Entries)
        $Started = Get-Date
        $LastLine = $Started
        for ($Index = 0; $Index -lt $Entries.Count; $Index++) {
            Expand-TruZipEntry -Entry $Entries[$Index] -Root $Root
            Write-Progress -Id 2 -ParentId 1 -Activity ('unzip ' + (Split-Path -Leaf $Zip)) -Status $Entries[$Index].FullName -PercentComplete ([int](($Index + 1) * 100 / $Entries.Count))
            if (((Get-Date) - $LastLine).TotalSeconds -lt 15) { continue }
            $LastLine = Get-Date
            Write-TruLog ('  unzip: {0} of {1} entries' -f ($Index + 1), $Entries.Count)
        }
        Write-TruLog ('  unzip {0}: {1} entries -> {2}' -f (Split-Path -Leaf $Zip), $Entries.Count, $Destination)
    }
    finally {
        $Archive.Dispose()
        Write-Progress -Id 2 -ParentId 1 -Activity ('unzip ' + (Split-Path -Leaf $Zip)) -Completed
    }
}

function Expand-TruZipEntry {
    param([System.IO.Compression.ZipArchiveEntry]$Entry, [string]$Root)
    $Target = [IO.Path]::GetFullPath((Join-Path $Root $Entry.FullName))
    if (!$Target.StartsWith($Root, [StringComparison]::OrdinalIgnoreCase)) { throw ('Zip entry outside the target folder refused: {0}' -f $Entry.FullName) }
    if ($Entry.FullName.EndsWith('/') -or !$Entry.Name) {
        New-Item -ItemType Directory -Force -Path $Target | Out-Null
        return
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Target) | Out-Null
    [IO.Compression.ZipFileExtensions]::ExtractToFile($Entry, $Target, $true)
}

function Get-TruSafeName {
    param([string]$Text)
    return ($Text -replace '[^A-Za-z0-9._-]', '_')
}

function Install-TruByGitHub {
    param([string]$Key)
    $Origin = $ToolOrigins[$Key]
    if (!$Origin.Repo) { return $null }
    try { $Release = Get-TruGitHubRelease -Repo $Origin.Repo }
    catch {
        Write-TruLog ('{0}: GitHub release not readable: {1}; next way' -f $Origin.Item, $_.Exception.Message) -Level WARN
        return $null
    }
    $Asset = @($Release.assets | Where-Object { $_.name -match $Origin.Asset })[0]
    if (!$Asset) {
        Write-TruLog ('{0}: release {1} of {2} has no asset matching {3}; next way' -f $Origin.Item, $Release.tag_name, $Origin.Repo, $Origin.Asset) -Level WARN
        return $null
    }
    $Digest = Get-TruAssetDigest $Asset
    Write-TruLog ('{0}: GitHub {1} release {2}, asset {3} ({4:N1} MB), source sum {5}' -f $Origin.Item, $Origin.Repo, $Release.tag_name, $Asset.name, ($Asset.size / 1MB), $(if ($Digest) { 'sha256 ' + (Format-TruShort $Digest) } else { 'none published' }))
    $Target = Join-Path (Join-Path $WorkDir 'bin\_download') $Asset.name
    try { Save-TruDownload -Url $Asset.browser_download_url -Name $Asset.name -Target $Target }
    catch {
        Write-TruLog ('{0}: download failed: {1}; next way' -f $Origin.Item, $_.Exception.Message) -Level WARN
        return $null
    }
    if (!(Test-TruDownloadSums -Path $Target -Name $Asset.name -Digest $Digest)) {
        $Rejected = $Target + '.rejected'
        Move-Item -LiteralPath $Target -Destination $Rejected -Force
        Write-TruLog ('{0}: not used; the download is kept as {1}; next way' -f $Origin.Item, $Rejected) -Level WARN
        return $null
    }
    $Folder = Join-Path (Join-Path $WorkDir 'bin') ('{0}-{1}' -f $Key.ToLowerInvariant(), (Get-TruSafeName $Release.tag_name))
    Expand-TruZip -Zip $Target -Destination $Folder
    $Hit = Find-TruInFolder -Folder $Folder -ExeName $Origin.ExeNames[0]
    if (!$Hit) {
        Write-TruLog ('{0}: {1} not found in {2} after unzipping; next way' -f $Origin.Item, $Origin.ExeNames[0], $Folder) -Level WARN
        return $null
    }
    $Script:Changes.Add(('GitHub {0} {1} -> {2}' -f $Origin.Repo, $Release.tag_name, $Folder))
    return [pscustomobject]@{ Path = $Hit; FoundBy = ('GitHub {0} {1}' -f $Origin.Repo, $Release.tag_name); Way = 'github'; Why = ''; Hung = $false }
}

function Show-TruHomepageHint {
    param([string]$Key)
    $Origin = $ToolOrigins[$Key]
    if (!$Origin.Homepage) { return }
    Write-TruLog ('LAST WAY for {0}: the vendor homepage {1}. The converter does not download from homepages (they can be changed by others and publish no checked sum here). Download it there yourself, check that the address is the vendor''s own, install it, then start the converter again or answer "Use a path".' -f $Origin.Item, $Origin.Homepage) -Level WARN
}

# ---- install: Python packages (venv) --------------------------------------------------------------------------------
function Get-TruFolderSize {
    param([string]$Folder)
    $Sum = (Get-ChildItem -LiteralPath $Folder -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum
    if (!$Sum) { return [double]0 }
    return [double]$Sum
}

function New-TruVenv {
    # python -m venv <work folder>\venv with the chosen base interpreter; returns the venv python or $null
    param([string]$VenvDir)
    $VenvPython = Join-Path $VenvDir 'Scripts\python.exe'
    if (Test-Path -LiteralPath $VenvPython -PathType Leaf) {
        Write-TruLog ('venv exists: {0}' -f $VenvDir)
        return $VenvPython
    }
    $Base = Select-TruVenvBase
    if (!$Base) {
        Write-TruLog ('no 64-bit Python {0}+ found as the base of the venv' -f $MinPythonVersion) -Level WARN
        return $null
    }
    $Tested = if (Test-TruTestedVersion -Key 'Python' -Version ([string]$Base.Report.python)) { 'the tested version' } else { ('info: tested with {0}, any Python {1}+ works' -f $TestedVersions.Python, $MinPythonVersion) }
    Write-TruLog ('venv base: Python {0} at {1} ({2}); {3}' -f $Base.Report.python, $Base.Path, $Base.FoundBy, $Tested)
    $Run = Invoke-TruStreamProcess -FilePath $Base.Path -ArgumentList @('-E', '-m', 'venv', $VenvDir) -What 'python -m venv'
    if ($Run.ExitCode -ne 0 -or !(Test-Path -LiteralPath $VenvPython -PathType Leaf)) {
        Write-TruLog ('venv not created (exit {0}): {1}' -f $Run.ExitCode, $Run.Why) -Level WARN
        return $null
    }
    $Script:Changes.Add(('venv {0} (Python {1})' -f $VenvDir, $Base.Report.python))
    return $VenvPython
}

function New-TruPipFail {
    param([string]$Why, [bool]$Hung = $false)
    return [pscustomobject]@{ Path = $null; Way = 'pip'; Why = $Why; Hung = $Hung; Warning = '' }
}

function Save-TruWheels {
    # pip download of requirements.txt (with dependencies, binary wheels only) into a new folder of this run, without
    # pip's own cache (nothing is written outside the work folder); returns the folder and the wheel files, or Why
    param([string]$VenvPython, [string]$Requirements)
    $WheelDir = Join-Path $WorkDir ('bin\_wheels\{0}' -f (Get-Date -Format 'yyyyMMdd_HHmmss'))
    New-Item -ItemType Directory -Force -Path $WheelDir | Out-Null
    $Arguments = @('-E', '-m', 'pip', 'download', '--disable-pip-version-check', '--no-input', '--no-cache-dir', '--progress-bar', 'off', '--only-binary', ':all:', '--dest', $WheelDir, '-r', $Requirements)
    $Run = Invoke-TruStreamProcess -FilePath $VenvPython -ArgumentList $Arguments -What 'pip download -r requirements.txt'
    $Result = [pscustomobject]@{ Folder = $WheelDir; Files = @(); Why = ''; Hung = $Run.Hung }
    if ($Run.Hung) { $Result.Why = $Run.Why; return $Result }
    if ($Run.ExitCode -ne 0) { $Result.Why = 'pip download exit {0}: {1}' -f $Run.ExitCode, $Run.Why; return $Result }
    $Result.Files = @(Get-ChildItem -LiteralPath $WheelDir -File | Where-Object { $_.Extension -eq '.whl' } | Sort-Object Name)
    if (!$Result.Files.Count) { $Result.Why = 'pip download wrote no wheel into ' + $WheelDir }
    return $Result
}

function Get-TruPypiDigest {
    # the SHA-256 PyPI publishes for exactly this file (https://pypi.org/pypi/<name>/<version>/json, urls[].digests);
    # '' when PyPI cannot be asked or lists no digest. Test mock: "pypi" -> <file name> -> digest or "none".
    param([string]$Name, [string]$Version, [string]$FileName)
    $MockDigest = Get-TruMockValue 'pypi' $FileName
    if ($MockDigest) {
        Write-TruLog ('MOCK PyPI digest {0}: {1}' -f $FileName, $MockDigest) -Level WARN
        if ($MockDigest -eq 'none') { return '' }
        return ([string]$MockDigest).ToLowerInvariant()
    }
    $Uri = 'https://pypi.org/pypi/{0}/{1}/json' -f $Name, $Version
    Write-TruLog ('GET {0}' -f $Uri) -Level VERBOSE
    $ProgressPreference = 'SilentlyContinue'
    try { $Release = Invoke-RestMethod -Uri $Uri -Headers @{ 'User-Agent' = $UserAgent } -TimeoutSec $WatchdogSeconds }
    catch {
        Write-TruLog ('{0}: PyPI not reachable ({1})' -f $FileName, $_.Exception.Message) -Level WARN
        return ''
    }
    $Match = @($Release.urls | Where-Object { $_.filename -eq $FileName })
    if ($Match.Count -ne 1 -or !$Match[0].digests.sha256) { return '' }
    return ([string]$Match[0].digests.sha256).ToLowerInvariant()
}

function Test-TruWheel {
    # the SHA-256 rule for one wheel: (a) the tested sum of this project, (b) the PyPI digest; returns Name, Version,
    # Sha256, Use (may be used), Tested (= the tested file)
    param([System.IO.FileInfo]$File)
    $Parts = $File.Name.Split('-')
    $Wheel = [pscustomobject]@{ Name = $Parts[0]; Version = $Parts[1]; File = $File.Name; Sha256 = (Get-TruFileHash -Path $File.FullName -Algorithm SHA256); Use = $true; Tested = $false; Unchecked = $false }
    Write-TruLog ('  wheel {0}: SHA-256 {1} (tested-wheel line: ''{0}'' = ''{1}'')' -f $File.Name, $Wheel.Sha256) -Level VERBOSE
    if ($TestedWheelSums.ContainsKey($File.Name)) {
        $Tested = Test-TruSha256 -Path $File.FullName -Expected $TestedWheelSums[$File.Name] -Kind Tested -What ('tested ' + $File.Name) -Actual $Wheel.Sha256
        $Wheel.Tested = $Tested.Verdict -eq 'match'
        Write-TruLog ('  {0}: {1}' -f $File.Name, $Tested.Message)
    }
    else { Write-TruLog ('  {0}: info: not the tested version (no tested SHA-256 of this project for this file)' -f $File.Name) }
    $Digest = Get-TruPypiDigest -Name $Wheel.Name -Version $Wheel.Version -FileName $File.Name
    if ($Digest) {
        $Source = Test-TruSha256 -Path $File.FullName -Expected $Digest -Kind Source -What 'PyPI digest' -Actual $Wheel.Sha256
        Write-TruLog ('  {0}: {1}' -f $File.Name, $Source.Message) -Level $(if ($Source.Verdict -eq 'match') { 'INFO' } else { 'WARN' })
        $Wheel.Use = $Source.Continue
        $Wheel.Unchecked = $Source.Verdict -eq 'source-mismatch-accepted'
        return $Wheel
    }
    if ($Wheel.Tested) {
        Write-TruLog ('  {0}: no PyPI digest; the file matches this project''s tested sum' -f $File.Name)
        return $Wheel
    }
    Write-TruLog ('{0}: no PyPI digest and no matching tested sum. The file cannot be checked.' -f $File.Name) -Level WARN
    $Wheel.Use = Confirm-TruChoice -Question ('Use {0} without a source sum?' -f $File.Name) -DefaultYes $false -AllowAutoYes $true -MockKey $File.Name
    $Wheel.Unchecked = $Wheel.Use
    return $Wheel
}

function Get-TruWheelWarning {
    # warning text for the summary row: wheels used against / without the PyPI digest
    param([object[]]$Wheels)
    $Unchecked = @($Wheels | Where-Object { $_.Unchecked } | ForEach-Object { $_.File })
    if (!$Unchecked.Count) { return '' }
    return ('used after a yes although the PyPI digest differs or is missing: ' + ($Unchecked -join ', '))
}

function Get-TruWheelInfo {
    # info text for the summary row: wheels that are not the tested ones (another version is fine, info only)
    param([object[]]$Wheels)
    $NotTested = @($Wheels | Where-Object { !$_.Tested } | ForEach-Object { $_.File })
    if (!$NotTested.Count) { return '' }
    return ('info: not the tested wheels: ' + ($NotTested -join ', '))
}

function Write-TruHashedRequirements {
    # one line per checked wheel: name==version --hash=sha256:<sum>, for pip install --require-hashes
    param([object[]]$Wheels, [string]$Path)
    $Lines = @($Wheels | ForEach-Object { '{0}=={1} --hash=sha256:{2}' -f $_.Name, $_.Version, $_.Sha256 })
    [IO.File]::WriteAllLines($Path, [string[]]$Lines, (New-Object System.Text.UTF8Encoding($false)))
    Write-TruLog ('hashed requirements: {0} ({1} lines)' -f $Path, $Lines.Count)
}

function Install-TruPackages {
    # Python packages into the venv of the work folder, never into a system Python: pip download (newest versions that
    # fit requirements.txt, wheels only) -> SHA-256 rule per wheel (tested sum, PyPI digest; a mismatch is a warning
    # with default No) -> pip install --require-hashes --no-index from exactly these files
    $Requirements = Resolve-TruRequirements
    if (!$Requirements) { return (New-TruPipFail 'requirements.txt not found') }
    $VenvDir = Join-Path $WorkDir 'venv'
    $Started = Get-Date
    $VenvPython = New-TruVenv -VenvDir $VenvDir
    if (!$VenvPython) { return (New-TruPipFail 'venv not created') }
    $Download = Save-TruWheels -VenvPython $VenvPython -Requirements $Requirements
    if ($Download.Why) { return (New-TruPipFail $Download.Why $Download.Hung) }
    $Wheels = @($Download.Files | ForEach-Object { Test-TruWheel -File $_ })
    $Declined = @($Wheels | Where-Object { !$_.Use } | ForEach-Object { $_.File })
    if ($Declined.Count) { return (New-TruPipFail ('SHA-256 check not passed for {0} (nothing was installed, files left in {1})' -f ($Declined -join ', '), $Download.Folder)) }
    $Hashed = Join-Path $Download.Folder 'requirements.hashed.txt'
    Write-TruHashedRequirements -Wheels $Wheels -Path $Hashed
    $Arguments = @('-E', '-m', 'pip', 'install', '--disable-pip-version-check', '--no-input', '--no-cache-dir', '--progress-bar', 'off', '--require-hashes', '--no-index', '--no-deps', '--find-links', $Download.Folder, '-r', $Hashed)
    $Run = Invoke-TruStreamProcess -FilePath $VenvPython -ArgumentList $Arguments -What 'pip install --require-hashes'
    $Seconds = ((Get-Date) - $Started).TotalSeconds
    $SizeMB = (Get-TruFolderSize $VenvDir) / 1MB
    Write-TruLog ('venv {0}: {1:N1} MB, venv + download + check + install {2:N1} s' -f $VenvDir, $SizeMB, $Seconds)
    if ($Run.Hung) { return (New-TruPipFail $Run.Why $true) }
    if ($Run.ExitCode -ne 0) { return (New-TruPipFail ('pip exit {0}: {1}' -f $Run.ExitCode, $Run.Why)) }
    $Script:Changes.Add(('pip install --require-hashes ({0} wheels checked) into {1} ({2:N1} MB, {3:N0} s)' -f $Wheels.Count, $VenvDir, $SizeMB, $Seconds))
    return [pscustomobject]@{ Path = $VenvPython; FoundBy = ('work folder venv, {0} wheels SHA-256 checked, {1:N1} MB, {2:N0} s' -f $Wheels.Count, $SizeMB, $Seconds); Way = 'pip'; Why = ''; Hung = $false; Warning = (Get-TruWheelWarning -Wheels $Wheels); Info = (Get-TruWheelInfo -Wheels $Wheels) }
}

# ---- install: one tool ----------------------------------------------------------------------------------------------
function Get-TruToolVersion {
    # the version that state.json keeps to see on a later run whether a done step still holds
    param([string]$Key, [string]$Path)
    switch ($Key) {
        'Python' {
            $Report = Invoke-TruPythonCheck -Python $Path -Requirements ''
            if ($Report) { return [string]$Report.python }
            return ''
        }
        'Packages' {
            $Report = Invoke-TruPythonCheck -Python $Path -Requirements (Resolve-TruRequirements)
            if (!$Report -or @($Report.packages | Where-Object { !$_.ok }).Count) { return '' }
            return ('Python {0}: {1}' -f $Report.python, (Get-TruPackageText $Report))
        }
        'Ffmpeg' { return (Get-TruFfmpegVersion $Path) }
        'Steamless' { return (Get-TruSteamlessVersion $Path) }
        'ModLoader' { return ('SHA-256 ' + (Get-TruFileHash -Path $Path -Algorithm SHA256)) }
    }
    return (Get-TruFileVersion $Path)
}

function Test-TruMinVersion {
    # $true when no minimum is set or the version is new enough
    param([string]$Key, [string]$Version)
    if ($Key -eq 'Packages') { return $true }
    if (!$MinVersions.ContainsKey($Key)) {
        Write-TruLog ('{0}: version {1}, tested with {2}; no minimum version needed' -f $Key, $Version, $TestedVersions[$Key]) -Level VERBOSE
        return $true
    }
    $Parsed = $null
    $Plain = ($Version -replace '^[^0-9]*', '') -replace '[^0-9.].*$', ''
    if (![version]::TryParse($Plain, [ref]$Parsed)) {
        Write-TruLog ('{0}: version "{1}" not readable, minimum {2} not checked' -f $Key, $Version, $MinVersions[$Key]) -Level WARN
        return $true
    }
    Write-TruLog ('{0}: version {1}, minimum {2}, tested with {3}' -f $Key, $Version, $MinVersions[$Key], $TestedVersions[$Key])
    return ($Parsed -ge [version]$MinVersions[$Key])
}

function Get-TruNeedItem {
    param([string]$Key)
    $Need = Get-TruNeed $Key
    if ($Need) { return $Need.Item }
    return $ToolOrigins[$Key].Item
}

function Complete-TruInstall {
    # after an install / a given path: version, minimum, tested sum, summary row, state.json
    param([string]$Key, [string]$StepName, [pscustomobject]$Hit)
    $Item = Get-TruNeedItem $Key
    $Version = Get-TruToolVersion -Key $Key -Path $Hit.Path
    if (!$Version) {
        Update-TruRow $Item 'missing' ('{0} ({1}) does not work as {2} (no version / packages do not import)' -f $Hit.Path, $Hit.FoundBy, $Key)
        Set-TruStepState -Step $StepName -Status 'failed' -Result ('not usable: ' + $Hit.Path)
        return
    }
    $Unfit = Get-TruUnfitReason -Key $Key -Path $Hit.Path -Version $Version
    if ($Unfit) {
        Update-TruRow $Item 'missing' ('{0}: {1}' -f $Hit.Path, $Unfit)
        Set-TruStepState -Step $StepName -Status 'failed' -Result ('not usable: {0}: {1}' -f $Hit.Path, $Unfit)
        return
    }
    $Info = Get-TruTestedInfo -Key $Key -Version $Version -Check (Test-TruTestedSum -Path $Hit.Path)
    $State = 'ready'
    # TODO: ModLoader into the game folder as a build step with Deliver (ModLoader.asi + binkw32.dll proxy): waits for
    # a decision (open question: may the installer write the loader into the game folder?)
    $Note = if ($Key -eq 'ModLoader') { '; staged in the work folder - copying it into the game folder is not a build step yet (open decision)' } else { '' }
    $HitInfo = if ($Hit.PSObject.Properties['Info']) { [string]$Hit.Info } else { '' }
    if ($HitInfo) { $Note += '; ' + $HitInfo }
    $HitWarning = if ($Hit.PSObject.Properties['Warning']) { [string]$Hit.Warning } else { '' }
    if ($HitWarning) {
        $State = 'warning'
        $Note += '; ' + $HitWarning
    }
    Update-TruRow $Item $State ('{0} ({1}), version {2}, {3}; {4}{5}' -f $Hit.Path, $Hit.FoundBy, $Version, (Get-TruMinText $Key), $Info, $Note)
    $Data = [ordered]@{ path = $Hit.Path; version = $Version; way = $Hit.Way; found_by = $Hit.FoundBy }
    Set-TruStepState -Step $StepName -Status 'done' -Result ('{0}: {1}' -f $Hit.Way, $Hit.Path) -Data $Data
    if ($Key -eq 'Python') { Update-TruPythonAfterInstall }
}

function Update-TruPythonAfterInstall {
    # a new Python: check again so that the venv gets the new interpreter as its base
    $Script:PythonPick = Select-TruPython -Candidates @(Get-TruPythonCandidates -ParamPath '') -Requirements (Resolve-TruRequirements)
}

function Install-TruByWays {
    # winget first; GitHub only when winget did not deliver (a winget still running is not raced)
    param([string]$Key)
    $Hit = Install-TruByWinget -Key $Key
    if ($Hit -and ($Hit.Path -or $Hit.Hung)) { return $Hit }
    return (Install-TruByGitHub -Key $Key)
}

function Install-TruTool {
    # one missing tool after "install": winget -> GitHub -> homepage hint
    param([string]$Key, [string]$StepName)
    Set-TruStepState -Step $StepName -Status 'running' -Result 'install started'
    Test-TruMockAbort -StepName $StepName
    $Hit = if ($Key -eq 'Packages') { Install-TruPackages } else { Install-TruByWays -Key $Key }
    if ($Hit -and $Hit.Path) {
        Complete-TruInstall -Key $Key -StepName $StepName -Hit $Hit
        return
    }
    Show-TruHomepageHint -Key $Key
    $Why = if ($Hit -and $Hit.Why) { $Hit.Why } else { 'no automatic way worked' }
    if ($ToolOrigins[$Key].Homepage) { $Why += '; homepage by hand: ' + $ToolOrigins[$Key].Homepage }
    Update-TruRow (Get-TruNeedItem $Key) 'missing' ('not installed: {0}' -f $Why)
    Set-TruStepState -Step $StepName -Status 'failed' -Result $Why
}

function Use-TruGivenPath {
    param([string]$Key, [string]$StepName, [string]$Path)
    $Hit = Resolve-TruParamTool -ParamPath $Path -ExeNames $ToolOrigins[$Key].ExeNames
    if (!$Hit) {
        Update-TruRow (Get-TruNeedItem $Key) 'missing' ('given path not found: {0}' -f $Path)
        Set-TruStepState -Step $StepName -Status 'failed' -Result ('given path not found: ' + $Path)
        return
    }
    Complete-TruInstall -Key $Key -StepName $StepName -Hit ([pscustomobject]@{ Path = $Hit; FoundBy = 'path given'; Way = 'path' })
}

function Test-TruStepStillValid {
    # a done install step of an earlier run holds when its tool is still there with the same version
    param([string]$Key, [object]$Old)
    if (!$Old -or $Old.status -ne 'done' -or !$Old.PSObject.Properties['data'] -or !$Old.data) { return $false }
    $Path = [string]$Old.data.path
    if (!$Path -or !(Test-Path -LiteralPath $Path -PathType Leaf)) {
        Write-TruLog ('{0}: done in an earlier run, but {1} is gone - doing it again' -f $Key, $Path)
        return $false
    }
    $Now = Get-TruToolVersion -Key $Key -Path $Path
    if ($Now -ne [string]$Old.data.version) {
        Write-TruLog ('{0}: done in an earlier run, but the version changed ({1} -> {2}) - doing it again' -f $Key, $Old.data.version, $Now)
        return $false
    }
    return $true
}

function Get-TruPlanText {
    param([string]$Key)
    $Origin = $ToolOrigins[$Key]
    if ($Key -eq 'Packages') {
        $Base = Select-TruVenvBase
        $BaseText = if ($Base) { 'Python {0} at {1}' -f $Base.Report.python, $Base.Path } else { 'a Python 3.9+ (none found yet)' }
        return ('python -m venv {0} (base {1}), pip download -r {2} (wheels only), SHA-256 of every wheel against the PyPI digest, then pip install --require-hashes --no-index from these files' -f (Join-Path $WorkDir 'venv'), $BaseText, (Resolve-TruRequirements))
    }
    $Ways = New-Object System.Collections.Generic.List[string]
    if ($Origin.Winget) { $Ways.Add(('winget {0}' -f (ConvertTo-TruArgumentLine (Get-TruWingetArguments -Id $Origin.Winget -UserScope $Origin.UserScope)))) }
    if ($Origin.Repo) { $Ways.Add(('GitHub {0} releases/latest, asset {1}, into {2}' -f $Origin.Repo, $Origin.Asset, (Join-Path $WorkDir 'bin'))) }
    if ($Origin.Homepage) { $Ways.Add(('homepage {0} (last way, by hand)' -f $Origin.Homepage)) }
    $Text = $Ways -join ' -> '
    if ($Key -eq 'Steamless') { $Text += '; the later build step runs ' + (Get-TruSteamlessCallText '<Steam original exe>') }
    return $Text
}

function Invoke-TruInstallOne {
    # plan or install for one needed tool; returns $false after "stop"
    param([string]$Key)
    $Item = Get-TruNeedItem $Key
    $StepName = 'install-' + $Key.ToLowerInvariant()
    $Old = Get-TruPrevStep $StepName
    if (Test-TruStepStillValid -Key $Key -Old $Old) {
        Update-TruRow $Item 'ready' ('done in an earlier run ({0}, state.json): {1}, version {2} - skipped' -f $Old.time, $Old.data.path, $Old.data.version)
        return $true
    }
    if ($Old -and ($Old.status -eq 'failed' -or $Old.status -eq 'running')) {
        Write-TruLog ('{0}: earlier run left this step {1} ({2}: {3}) - {4}' -f $Item, $Old.status, $Old.time, $Old.result, $(if ($Apply) { 'trying again' } else { 'would try again' }))
    }
    if (!$Apply) {
        Write-TruLog ('  plan {0}: ask Install / Use a path / Skip / Stop; Install = {1}' -f $Item, (Get-TruPlanText $Key))
        return $true
    }
    if (!(Confirm-TruShouldProcess -Target $Item -Action ('install: ' + (Get-TruPlanText $Key)))) { return $true }
    $Choice = Read-TruInstallChoice -Key $Key -Item $Item
    switch ($Choice.Action) {
        'install' { Install-TruTool -Key $Key -StepName $StepName }
        'path' { Use-TruGivenPath -Key $Key -StepName $StepName -Path $Choice.Path }
        'skip' { Set-TruStepState -Step $StepName -Status 'skipped' -Result 'skipped by the user' }
        default {
            Set-TruStepState -Step $StepName -Status 'skipped' -Result 'stopped by the user'
            return $false
        }
    }
    return $true
}

function Write-TruEarlierDone {
    # install steps done in an earlier run whose tool the checks find again: nothing to do
    foreach ($Key in $InstallOrder) {
        if (Get-TruNeed $Key) { continue }
        $Old = Get-TruPrevStep ('install-' + $Key.ToLowerInvariant())
        if (!$Old -or $Old.status -ne 'done') { continue }
        Write-TruLog ('  {0}: done in an earlier run ({1}), found again by the check - nothing to do' -f (Get-TruNeedItem $Key), $Old.time)
    }
}

function Invoke-TruInstall {
    Write-TruEarlierDone
    if (!$Script:Needs.Count) {
        Write-TruLog '  nothing to install'
        return 'nothing to install'
    }
    if ($Script:DlcMismatch) {
        Write-TruLog ('  A DLC file does not match (see above): the converter stops here, nothing is {0}. Fix the DLC folder first.' -f $(if ($Apply) { 'installed' } else { 'planned' })) -Level WARN
        return 'stopped: DLC file does not match'
    }
    if ($Script:ExeNoOriginal) {
        Write-TruLog ('  No original tru.exe (see above): the converter stops here, nothing is {0}. Restore the original exe first.' -f $(if ($Apply) { 'installed' } else { 'planned' })) -Level WARN
        return 'stopped: no original tru.exe'
    }
    $Count = 0
    foreach ($Key in $InstallOrder) {
        if (!(Get-TruNeed $Key)) { continue }
        $Count++
        if (Invoke-TruInstallOne -Key $Key) { continue }
        $Script:Stopped = $true
        Write-TruLog '  stopped by the user: no further tool is installed' -Level WARN
        break
    }
    $Mode = if ($Apply) { 'handled' } else { 'planned' }
    return ('{0} of {1} tools {2}{3}' -f $Count, $Script:Needs.Count, $Mode, $(if ($Script:Stopped) { ', stopped by the user' } else { '' }))
}

# ---- summary --------------------------------------------------------------------------------------------------------
function Write-TruSummary {
    $ItemWidth = [Math]::Max(4, (@($Script:Rows | ForEach-Object { $_.Item.Length }) | Measure-Object -Maximum).Maximum)
    Write-TruLog ('{0} {1} {2}' -f 'Item'.PadRight($ItemWidth), 'State'.PadRight(8), 'Detail')
    Write-TruLog ('{0} {1} {2}' -f ('-' * $ItemWidth), ('-' * 8), ('-' * 6))
    foreach ($Row in $Script:Rows) {
        Write-TruLog ('{0} {1} {2}' -f $Row.Item.PadRight($ItemWidth), $Row.State.PadRight(8), $Row.Detail) -Color $Row.Color
    }
    $Missing = @($Script:Rows | Where-Object { $_.State -eq 'missing' }).Count
    $Warnings = @($Script:Rows | Where-Object { $_.State -eq 'warning' }).Count
    $ReadyCount = @($Script:Rows | Where-Object { $_.State -eq 'ready' }).Count
    $Verdict = if ($Missing) { 'NOT READY: something is missing' } else { 'READY' }
    if ($Script:Stopped) { $Verdict += ' (stopped by the user)' }
    $Color = if ($Missing) { 'Red' } else { 'Green' }
    Write-TruLog ('{0} - ready {1}, missing {2}, warning {3}.' -f $Verdict, $ReadyCount, $Missing, $Warnings) -Color $Color
    if ($Script:RepairHint) { Write-TruLog ('No original tru.exe: ' + $Script:RepairHint) -Color Red }
    Write-TruChanges
    return [pscustomobject]@{ Missing = $Missing; Warnings = $Warnings; Ready = $ReadyCount }
}

function Write-TruChanges {
    if (!(Test-TruChanges)) {
        Write-TruLog 'Nothing was changed (check only; -Build / -Install / -Apply change things). Only state.json and the log were written.'
        return
    }
    if (!$Script:Changes.Count) {
        Write-TruLog 'Nothing was installed or written into the game folder in this run (build results, if any: <work folder>\chain).'
        return
    }
    Write-TruLog 'Changed in this run:'
    foreach ($Change in $Script:Changes) { Write-TruLog ('  - {0}' -f $Change) }
}

function Resolve-TruWorkDir {
    if (!$WorkDir) { $Script:WorkDir = Join-Path $ScriptDir 'trudlcport-work' }
    $Script:WorkDir = [IO.Path]::GetFullPath($Script:WorkDir)
    New-Item -ItemType Directory -Force -Path (Join-Path $Script:WorkDir 'logs') -WhatIf:$false | Out-Null
}

function Invoke-TruChecks {
    Show-TruStep -Number 2 -Title 'Tools'
    Set-TruStepState -Step 'tools' -Status 'done' -Result (Test-TruTools)

    Show-TruStep -Number 3 -Title 'Game'
    $Game = Test-TruGame
    $GameResult = if ($Game) { '{0} {1}, exe stage {2}' -f $Game.Source, $Game.Path, $Game.ExeStage } else { 'not found / not confirmed' }
    $GameOk = $Game -and $Game.ExeStage -ne 'none'
    if ($Game -and $Game.Path) { Set-TruGameState -Path $Game.Path }
    Set-TruStepState -Step 'game' -Status $(if ($GameOk) { 'done' } else { 'failed' }) -Result $GameResult

    Show-TruStep -Number 4 -Title 'DLC files'
    $Dlc = Test-TruDlc
    Set-TruStepState -Step 'dlc' -Status $(if ($Dlc.Ok) { 'done' } else { 'failed' }) -Result $Dlc.Text -Data ([ordered]@{ files = $Dlc.Files })

    Show-TruStep -Number 5 -Title 'Space'
    Set-TruStepState -Step 'space' -Status 'done' -Result (Test-TruSpace -Game $Game)
    Test-TruVerifyRequest
    return [pscustomobject]@{ Game = $Game; Dlc = $Dlc }
}

# ---- build steps (converter\steps.psd1) -----------------------------------------------------------------------------
function Resolve-TruStepsFile {
    if ($StepsFile) { return [IO.Path]::GetFullPath($StepsFile) }
    return $DefaultStepsFile
}

function New-TruChainContext {
    # the placeholder values and conditions of this run, from the checks
    param([pscustomobject]$Checks)
    $Game = $Checks.Game
    $Dlc = $Checks.Dlc
    $Values = @{ Repo = $RepoRoot; Work = $Script:WorkDir; Game = ''; Dlc = ''; Kit = ''; Python = (Get-TruChainPython); ExeSource = '' }
    foreach ($Key in $Script:ToolPaths.Keys) { $Values[$Key] = $Script:ToolPaths[$Key] }
    if ($Game -and $Game.Path) {
        $Values.Game = $Game.Path
        $Values.ExeSource = $Game.ExeSourcePath
    }
    if ($KitDir -and (Test-Path -LiteralPath $KitDir -PathType Container)) { $Values.Kit = (Resolve-Path -LiteralPath $KitDir).Path }
    if ($Dlc -and $Dlc.PSObject.Properties['Root']) { $Values.Dlc = $Dlc.Root }
    $Known = @{}
    foreach ($File in @($Dlc.Files)) { Add-TruDlcValue -Values $Values -Known $Known -File $File }
    $Kind = if ($Game -and $Game.PSObject.Properties['ExeSourceKind']) { $Game.ExeSourceKind } else { '' }
    $Skip = @(([string]$SkipSteps) -split '[,;\s]+' | Where-Object { $_ })
    return @{ Mode = (Get-TruChainMode); Values = $Values; ExeSourceKind = $Kind; SkipSteps = $Skip; Previous = (Get-TruPrevChain); KnownMd5 = $Known }
}

function Add-TruDlcValue {
    # {Pack10} {Pack11} {CreditsWmv1} {CreditsWmv2} and their verified md5 (not hashed again by the chain)
    param([hashtable]$Values, [hashtable]$Known, [object]$File)
    $Names = @{ 'pack10.000' = 'Pack10'; 'pack11.000' = 'Pack11'; 'credits_dlc1.wmv' = 'CreditsWmv1'; 'credits_dlc2.wmv' = 'CreditsWmv2' }
    $Name = $Names[([string]$File.name).ToLowerInvariant()]
    if (!$Name) { return }
    $Values[$Name] = [string]$File.path
    $Known[('{0}|{1}|{2}' -f $File.path, $File.size, $File.stamp)] = [string]$File.md5
}

function Invoke-TruBuildSteps {
    # step 7: the chain of build steps (plan, build, or build + install); returns the text for state.json
    param([pscustomobject]$Checks)
    $Chain = Read-TruChainFile -Path (Resolve-TruStepsFile)
    $Script:State.chain.file = $Chain.Path
    if ($Chain.Problems.Count) {
        foreach ($Problem in $Chain.Problems) { Write-TruLog ('  step file: ' + $Problem) -Level WARN }
        Add-TruRow 'Build steps' 'missing' ('step file {0} has {1} problem(s): {2} - check it with -CheckSteps' -f $Chain.Path, $Chain.Problems.Count, (@($Chain.Problems | Select-Object -First 3) -join '; '))
        return 'step file has problems'
    }
    $Stop = Get-TruChainStopReason
    if ($Stop) {
        Add-TruRow 'Build steps' 'missing' ('not started: {0}' -f $Stop)
        return ('not started: ' + $Stop)
    }
    $Run = Invoke-TruChain -Chain $Chain -Context (New-TruChainContext -Checks $Checks)
    Write-Progress -Id 2 -ParentId 1 -Activity 'build steps' -Completed
    return (Add-TruChainRows -Chain $Chain -Run $Run)
}

function Get-TruChainStopReason {
    # the two stops of the converter hold for the build steps too
    if ($Script:DlcMismatch) { return 'a DLC file does not match (see above)' }
    if ($Script:ExeNoOriginal) { return 'no original tru.exe (see above)' }
    return ''
}

function Add-TruChainRows {
    # summary rows: the build steps as one row, the game folder as one row when the install steps ran
    param([pscustomobject]$Chain, [pscustomobject]$Run)
    $Order = @('done', 'failed', 'blocked', 'skipped', 'planned', 'todo')
    $Parts = @($Order | Where-Object { $Run.Counts.ContainsKey($_) } | ForEach-Object { '{0} {1}' -f $_, $Run.Counts[$_] })
    $Todo = @($Chain.Steps | Where-Object { $_.Todo } | ForEach-Object { $_.Id })
    $OptionalFailed = @($Chain.Steps | Where-Object { $_.Optional -and @('failed', 'blocked') -contains $Run.Results[$_.Id].Status }).Count
    $State = if ($Run.ChainFailed) { 'missing' } elseif ($Todo.Count -or $OptionalFailed) { 'warning' } else { 'ready' }
    $TodoText = if ($Todo.Count) { '; not built yet: {0}' -f ($Todo -join ', ') } else { '' }
    $Text = '{0} ({1} steps): {2}{3}' -f (Split-Path -Leaf $Chain.Path), $Chain.Steps.Count, ($Parts -join ', '), $TodoText
    Add-TruRow 'Build steps' $State $Text
    Add-TruGameFolderRow -Run $Run
    return $Text
}

function Add-TruGameFolderRow {
    param([pscustomobject]$Run)
    $Result = $Run.Results['install']
    if (!$Result -or $Result.Status -eq 'planned') { return }
    $State = if ($Result.Status -eq 'done') { 'ready' } else { 'missing' }
    $Detail = if ($Run.Installed) { 'installed {0} file(s) into {1} (record trudlcport_install.json, backups _{2}); -Restore undoes it; {3}' -f $Run.Installed.Count, $Run.Installed.Game, $Run.Installed.Stamp, $Result.Detail } else { $Result.Detail }
    Add-TruRow 'Game folder' $State $Detail
}

# ---- settings file of the Python tools (tools/settings.py) ----------------------------------------------------------
function Resolve-TruSettingsFile {
    # -SettingsFile, else TRUDLC_SETTINGS (the same rule as tools/settings.py), else trudlc.settings.json in the
    # repository root
    if ($SettingsFile) { return [IO.Path]::GetFullPath($SettingsFile) }
    if ($env:TRUDLC_SETTINGS) { return [IO.Path]::GetFullPath($env:TRUDLC_SETTINGS) }
    return (Join-Path $RepoRoot 'trudlc.settings.json')
}

function Get-TruSettingsValues {
    # the keys of tools/settings.py this run knows: game folder, Xbox DLC folder, work folder (out_dir), Python
    param([pscustomobject]$Checks)
    $Values = [ordered]@{}
    $Game = $Checks.Game
    $Dlc = $Checks.Dlc
    if ($Game -and $Game.Path) { $Values['game_dir'] = [string]$Game.Path }
    if (Test-TruSettingsDlc -Dlc $Dlc) { $Values['xbox_dlc_dir'] = [string]$Dlc.Root }
    $Values['out_dir'] = [string]$Script:WorkDir
    $Python = Get-TruChainPython
    if ($Python) { $Values['python'] = [string]$Python }
    return $Values
}

function Test-TruSettingsDlc {
    # the DLC folder counts for xbox_dlc_dir only when pack10.000 or pack11.000 was verified below it
    param([object]$Dlc)
    if (!$Dlc -or !$Dlc.PSObject.Properties['Root'] -or !$Dlc.Root) { return $false }
    $Packs = @($Dlc.Files | Where-Object { $_ -and @('pack10.000', 'pack11.000') -contains ([string]$_.name).ToLowerInvariant() })
    return ($Packs.Count -gt 0)
}

function Read-TruSettingsJson {
    # the existing settings file as an object; $null when there is none; throws on a file that is not one JSON object
    param([string]$Path)
    if (!(Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    $Text = [IO.File]::ReadAllText($Path)
    if (!$Text.Trim()) { throw 'the file is empty' }
    $Data = $Text | ConvertFrom-Json
    if ($Data -isnot [System.Management.Automation.PSCustomObject]) { throw 'the file does not hold one JSON object' }
    return $Data
}

function Get-TruSettingsChanges {
    # the keys whose value differs from the file (no file: every key)
    param([object]$Current, [System.Collections.Specialized.OrderedDictionary]$Values)
    $Changed = New-Object System.Collections.Generic.List[string]
    foreach ($Key in $Values.Keys) {
        $Old = if ($Current -and $Current.PSObject.Properties[$Key]) { [string]$Current.$Key } else { $null }
        if ($Old -cne $Values[$Key]) { $Changed.Add($Key) }
    }
    return $Changed.ToArray()
}

function ConvertTo-TruSettingsText {
    # the keys and comments of the file stay in their order, the keys of this run are set or added
    param([object]$Current, [System.Collections.Specialized.OrderedDictionary]$Values)
    $Merged = [ordered]@{}
    if ($Current) { foreach ($Property in $Current.PSObject.Properties) { $Merged[$Property.Name] = $Property.Value } }
    foreach ($Key in $Values.Keys) { $Merged[$Key] = $Values[$Key] }
    return ($Merged | ConvertTo-Json -Depth 6)
}

function Update-TruSettingsFile {
    # setting up: the folders of this run go into the settings file of the Python tools (only with -Build / -Install /
    # -Apply, after -WhatIf / -Confirm); one row says what happened
    param([pscustomobject]$Checks)
    $Path = Resolve-TruSettingsFile
    $Values = Get-TruSettingsValues -Checks $Checks
    $Keys = @($Values.Keys) -join ', '
    if ((Get-TruChainMode) -eq 'plan') {
        Add-TruRow 'Settings file' 'info' ('would write {0} into {1} (with -Build / -Install / -Apply)' -f $Keys, $Path)
        return
    }
    if ((Test-TruMockActive) -and !$SettingsFile) {
        Add-TruRow 'Settings file' 'info' ('test mode: {0} not written (only a file named with -SettingsFile)' -f $Path)
        return
    }
    try { $Current = Read-TruSettingsJson -Path $Path }
    catch {
        Add-TruRow 'Settings file' 'warning' ('{0} is not readable as JSON, left as it is: {1}' -f $Path, $_.Exception.Message)
        return
    }
    $Changed = @(Get-TruSettingsChanges -Current $Current -Values $Values)
    if (!$Changed.Count) {
        Add-TruRow 'Settings file' 'ready' ('{0}: {1} unchanged' -f $Path, $Keys)
        return
    }
    if (!(Confirm-TruShouldProcess -Target $Path -Action ('write {0}' -f ($Changed -join ', ')))) {
        Add-TruRow 'Settings file' 'info' ('-WhatIf: would write {0} into {1}' -f ($Changed -join ', '), $Path)
        return
    }
    Write-TruSettingsFile -Path $Path -Current $Current -Values $Values -Changed $Changed
}

function Write-TruSettingsFile {
    # UTF-8 without BOM: tools/settings.py reads the file with json.load(encoding='utf-8'), which refuses a BOM; the
    # file before the change is kept as <file>.before_trudlcport_<time>
    param([string]$Path, [object]$Current, [System.Collections.Specialized.OrderedDictionary]$Values, [string[]]$Changed)
    $Backup = ''
    if ($Current) {
        $Backup = '{0}.before_trudlcport_{1}' -f $Path, (Get-Date -Format 'yyyyMMdd_HHmmss')
        Copy-Item -LiteralPath $Path -Destination $Backup -WhatIf:$false
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Path) -WhatIf:$false | Out-Null
    [IO.File]::WriteAllText($Path, (ConvertTo-TruSettingsText -Current $Current -Values $Values), (New-Object System.Text.UTF8Encoding($false)))
    $Script:Changes.Add(('settings file {0}: {1}' -f $Path, ($Changed -join ', ')))
    $BackupText = if ($Backup) { '; before: {0}' -f (Split-Path -Leaf $Backup) } else { '; new file' }
    Add-TruRow 'Settings file' 'ready' ('{0}: wrote {1}{2}' -f $Path, ($Changed -join ', '), $BackupText)
    foreach ($Key in $Changed) { Write-TruLog ('  settings {0} = {1}' -f $Key, $Values[$Key]) -Level VERBOSE }
}

# ---- -CheckSteps, -Verify, -Restore ---------------------------------------------------------------------------------
function Invoke-TruStepsFileCheck {
    # -CheckSteps: the step file only; returns the exit code
    $Chain = Read-TruChainFile -Path (Resolve-TruStepsFile)
    Write-TruLog ('step file {0}: {1} {2}, {3} steps' -f $Chain.Path, $Chain.Name, $Chain.Version, $Chain.Steps.Count)
    foreach ($Step in $Chain.Steps) {
        $Kind = if ($Step.Todo) { 'todo: ' + $Step.Todo } elseif ($Step.Optional) { $Step.Phase + ', optional' } else { $Step.Phase }
        Write-TruLog ('  {0,-26} {1} ({2})' -f $Step.Id, $Step.Title, $Kind)
    }
    foreach ($Problem in $Chain.Problems) { Write-TruLog ('  PROBLEM: ' + $Problem) -Color Red }
    if ($Chain.Problems.Count) {
        Write-TruLog ('{0} problem(s) - the converter would not run these steps' -f $Chain.Problems.Count) -Color Red
        return 1
    }
    Write-TruLog 'step file OK' -Color Green
    return 0
}

function Invoke-TruRecordMode {
    # -Verify / -Restore: game folder and its install record only; returns the exit code
    Show-TruStep -Number 3 -Title 'Game'
    $Game = Select-TruGame
    if (!$Game.Path) {
        Add-TruRow 'Game' 'missing' $Game.Why
        Set-TruStepState -Step 'game' -Status 'failed' -Result $Game.Why
        return (Complete-TruRecordMode)
    }
    Add-TruRow 'Game' 'ready' ('{0} ({1})' -f $Game.Path, $Game.Source)
    Set-TruStepState -Step 'game' -Status 'done' -Result $Game.Path
    Set-TruGameState -Path $Game.Path
    $Title = if ($Restore) { 'Restore the game folder' } else { 'Verify the installed files' }
    Show-TruStep -Number 7 -Title $Title
    $Outcome = if ($Restore) { Restore-TruInstall -Game $Game.Path } else { Test-TruInstalledFiles -GameFolder $Game.Path }
    $Item = if ($Restore) { 'Restore' } else { 'Installed files' }
    Add-TruRow $Item $(if ($Outcome.ExitCode -eq 0) { 'ready' } else { 'missing' }) $Outcome.Why
    Set-TruStepState -Step 'build' -Status $(if ($Outcome.ExitCode -eq 0) { 'done' } else { 'failed' }) -Result $Outcome.Why
    return (Complete-TruRecordMode)
}

function Complete-TruRecordMode {
    Show-TruStep -Number 8 -Title 'Summary'
    $Summary = Write-TruSummary
    $ExitCode = if ($Summary.Missing) { 1 } else { 0 }
    Set-TruStepState -Step 'summary' -Status 'done' -Result ('exit {0}: ready {1}, missing {2}, warning {3}' -f $ExitCode, $Summary.Ready, $Summary.Missing, $Summary.Warnings)
    Send-TruUiEvent -Kind 'summary' -Data ([pscustomobject]@{ ExitCode = $ExitCode; Ready = $Summary.Ready; Missing = $Summary.Missing; Warnings = $Summary.Warnings; Stopped = $false; RepairHint = ''; Changes = $Script:Changes.ToArray(); LogFile = $Script:LogFile })
    return $ExitCode
}

# ---- -Diagnose (Get-TruDiagnosis.ps1) -------------------------------------------------------------------------------
function Resolve-TruDiagnoseGame {
    # -GameDir, else the game folder of the last converter run (state.json "game"), else Get-TruDiagnosis.ps1 searches
    if ($GameDir) { return [pscustomobject]@{ Path = [IO.Path]::GetFullPath($GameDir); From = '-GameDir' } }
    $Previous = Get-TruPrevGame
    if ($Previous -and (Test-Path -LiteralPath (Join-Path $Previous 'tru.exe') -PathType Leaf)) { return [pscustomobject]@{ Path = $Previous; From = 'the last converter run (state.json of the work folder)' } }
    return [pscustomobject]@{ Path = ''; From = 'not known to the converter: Get-TruDiagnosis.ps1 searches Steam and GOG itself' }
}

function Get-TruDiagnoseArguments {
    param([string]$DiagnosisScript, [string]$OutDir, [string]$Game)
    $Arguments = @('-NoProfile', '-File', $DiagnosisScript, '-OutDir', $OutDir)
    if ($Game) { $Arguments += @('-GameDir', $Game) }
    if ($IncludeDumps) { $Arguments += '-IncludeDumps' }
    if ($NoZip) { $Arguments += '-NoZip' }
    if ($SkipFps) { $Arguments += '-SkipFps' }
    if ($ExcludeName) { $Arguments += @('-ExcludeName', $ExcludeName) }
    if ($Trace) { $Arguments += '-Trace' }
    if ($VerbosePreference -eq 'Continue') { $Arguments += '-Verbose' }
    return $Arguments
}

function Invoke-TruDiagnoseMode {
    # -Diagnose: Get-TruDiagnosis.ps1 as its own process (live output, watchdog); rows with the report and zip paths;
    # window event "diagnosis" (folder for the button "Open folder"); returns the exit code
    Show-TruStep -Number 7 -Title 'Troubleshooting report (Get-TruDiagnosis.ps1)'
    $DiagnosisScript = Join-Path $RepoRoot 'tools\win_diag\Get-TruDiagnosis.ps1'
    if (!(Test-Path -LiteralPath $DiagnosisScript -PathType Leaf)) {
        Add-TruRow 'Troubleshooting' 'missing' ('Get-TruDiagnosis.ps1 is missing in the repository: {0}' -f $DiagnosisScript)
        return (Complete-TruRecordMode)
    }
    $Game = Resolve-TruDiagnoseGame
    Write-TruLog ('game folder: {0} ({1})' -f $(if ($Game.Path) { $Game.Path } else { '-' }), $Game.From)
    $OutDir = if ($DiagnoseOutDir) { [IO.Path]::GetFullPath($DiagnoseOutDir) } else { Join-Path $Script:WorkDir ('diagnosis\TruDiagnosis_' + (Get-Date -Format 'yyyyMMdd_HHmmss')) }
    Send-TruDiagnoseHint
    $Shell = (Get-Process -Id $PID).Path
    $Run = Invoke-TruStreamProcess -FilePath $Shell -ArgumentList (Get-TruDiagnoseArguments -DiagnosisScript $DiagnosisScript -OutDir $OutDir -Game $Game.Path) -What 'Get-TruDiagnosis.ps1' -TimeoutSeconds 900
    $Report = Get-TruDiagnoseLine -Lines $Run.Output -Pattern '^report: (.+)$'
    $Zip = Get-TruDiagnoseLine -Lines $Run.Output -Pattern '^zip \(send this file\): (.+)$'
    Add-TruDiagnoseRows -Run $Run -Report $Report -Zip $Zip
    if ($Report) { Send-TruUiEvent -Kind 'diagnosis' -Data ([pscustomobject]@{ Report = $Report; Zip = $Zip; Folder = (Split-Path -Parent $Report) }) }
    return (Complete-TruRecordMode)
}

function Send-TruDiagnoseHint {
    # the frame rate part records the game window while the game runs: the person should move the camera
    if ($SkipFps -or !@(Get-Process -Name 'tru' -ErrorAction SilentlyContinue).Count) { return }
    Write-TruLog 'The game is running: after the first sections the report records the game window for 15 s - switch to the game and move the camera the whole time.' -Color Yellow
    Send-TruUiEvent -Kind 'hint' -Data ([pscustomobject]@{ Key = 'DiagnoseCamera' })
}

function Get-TruDiagnoseLine {
    param([string[]]$Lines, [string]$Pattern)
    foreach ($Line in $Lines) { if ($Line -match $Pattern) { return $Matches[1].Trim() } }
    return ''
}

function Add-TruDiagnoseRows {
    param([pscustomobject]$Run, [string]$Report, [string]$Zip)
    if ($Run.ExitCode -ne 0 -or !$Report) {
        Add-TruRow 'Troubleshooting' 'missing' ('Get-TruDiagnosis.ps1 exit {0}: {1}' -f $Run.ExitCode, $Run.Why)
        return
    }
    $Warnings = Get-TruDiagnoseLine -Lines $Run.Output -Pattern '^== Summary: (\d+) warning'
    $WarningText = if ($Warnings) { '; {0} warning(s) in the report' -f $Warnings } else { '' }
    Add-TruRow 'Troubleshooting report' 'ready' ('{0}{1}' -f $Report, $WarningText)
    if ($Zip) { Add-TruRow 'Troubleshooting zip' 'ready' ('{0} (send this file)' -f $Zip) }
    else { Add-TruRow 'Troubleshooting zip' 'info' 'no zip (-NoZip)' }
}

# ---- main -----------------------------------------------------------------------------------------------------------
function Invoke-TruConverterMain {
    # the whole run (terminal and window); returns the exit code 0 / 1 / 2
    $ExitCode = 2
    # English number format in the output and the log, whatever the system language
    [System.Threading.Thread]::CurrentThread.CurrentCulture = [System.Globalization.CultureInfo]::InvariantCulture
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    # @()[-1]: only the exit code counts, even if a step should ever write something to the output
    try { $ExitCode = [int]@(Invoke-TruConverterSteps)[-1] }
    catch {
        $ExitCode = 2
        Write-TruLog ('ERROR: {0}' -f $_.Exception.Message) -Level ERROR
        Write-TruLog $_.ScriptStackTrace -Level DEBUG
        if ($Script:State) { Set-TruStepState -Step 'summary' -Status 'failed' -Result ('exit 2: ' + $_.Exception.Message) }
    }
    finally {
        if ($Trace) { Set-PSDebug -Off }
        Write-Progress -Id 1 -Activity 'trudlcport converter' -Completed
        if ($Script:LogFile) { Write-Host ('Log: {0}' -f $Script:LogFile) }
        Write-Host ('Exit code: {0}' -f $ExitCode)
    }
    return $ExitCode
}

function Invoke-TruConverterSteps {
    Resolve-TruWorkDir
    $Script:LogFile = Join-Path $Script:WorkDir ('logs\Invoke-TruConverter_{0}.log' -f (Get-Date -Format 'yyyyMMdd_HHmmss'))
    $Script:StatePath = Join-Path $Script:WorkDir 'state.json'
    if ($Trace) { Set-PSDebug -Trace 1 }
    Show-TruStep -Number 1 -Title 'Header'
    Write-TruBanner
    Write-TruLog ('trudlcport converter {0} - {1}' -f $ConverterVersion, (Get-TruModeText))
    Write-TruLog ('Log:         {0}' -f $Script:LogFile)
    Write-TruLog ('Work folder: {0} (state.json)' -f $Script:WorkDir)
    Write-TruLog ('PowerShell {0}, interactive {1}, -Yes {2}, watchdog {3} s, install timeout {4} min' -f $PSVersionTable.PSVersion, $Script:Interactive, [bool]$Yes, $WatchdogSeconds, $InstallTimeoutMinutes) -Level VERBOSE
    Read-TruMock
    if ($CheckSteps) { return (Invoke-TruStepsFileCheck) }
    $Script:Previous = Read-TruPreviousState
    New-TruState
    if ($Diagnose) { return (Invoke-TruDiagnoseMode) }
    if (Get-TruExtrasMode) { return (Invoke-TruExtrasMode) }
    if ($Restore -or $Verify) { return (Invoke-TruRecordMode) }

    # @()[-1]: only the result object counts, even if a check should ever write something to the output
    $Checks = @(Invoke-TruChecks)[-1]

    Show-TruStep -Number 6 -Title $(if ($Apply) { 'Install tools' } else { 'Tool install plan (no tool is installed)' })
    Set-TruStepState -Step 'install' -Status 'done' -Result (Invoke-TruInstall)

    Show-TruStep -Number 7 -Title $(switch (Get-TruChainMode) { 'install' { 'Build steps, then the game folder' } 'build' { 'Build steps (work folder)' } default { 'Build steps (plan, nothing runs)' } })
    Update-TruSettingsFile -Checks $Checks
    $BuildResult = Invoke-TruBuildSteps -Checks $Checks
    Set-TruStepState -Step 'build' -Status $(if (@($Script:Rows | Where-Object { $_.Item -eq 'Build steps' -and $_.State -eq 'missing' }).Count) { 'failed' } else { 'done' }) -Result $BuildResult

    Show-TruStep -Number 8 -Title 'Summary'
    $Summary = Write-TruSummary
    $ExitCode = if ($Summary.Missing) { 1 } else { 0 }
    Set-TruStepState -Step 'summary' -Status 'done' -Result ('exit {0}: ready {1}, missing {2}, warning {3}' -f $ExitCode, $Summary.Ready, $Summary.Missing, $Summary.Warnings)
    Send-TruUiEvent -Kind 'summary' -Data ([pscustomobject]@{ ExitCode = $ExitCode; Ready = $Summary.Ready; Missing = $Summary.Missing; Warnings = $Summary.Warnings; Stopped = $Script:Stopped; RepairHint = $Script:RepairHint; Changes = $Script:Changes.ToArray(); LogFile = $Script:LogFile })
    return $ExitCode
}

# dot-sourced with -NoRun (window, tests): functions and tables only
if ($NoRun) { return }
exit (Invoke-TruConverterMain)
