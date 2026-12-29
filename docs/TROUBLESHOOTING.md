# Troubleshooting (players)

Steam Deck, Steam Machine, Linux: [STEAM_DECK.md](STEAM_DECK.md).

## Lock the game to 60 fps

Tomb Raider: Underworld ties physics and camera to the frame rate (variable time step, one physics step per frame). Above 60 fps
boxes, ragdolls and physics puzzles can break, in the base game and even more in the DLC. Lock the game to **60 fps** with one of:

- in-game V-Sync on a 60 Hz display;
- the frame limiter of your GPU driver (NVIDIA Control Panel → *Max Frame Rate*, AMD *Frame Rate Target Control*) or RTSS;
- [dxwrapper](https://github.com/elishacloud/dxwrapper) with `LimitPerFrameFPS = 60`;
- dgVoodoo2 (see below), which also has an `FPSLimit` option.

## Exactly 30 fps in a window

Check whether you play with TRAWindowed, the add-on for playing in a window (its `d3d9.dll` lies next to `tru.exe`). With V-Sync on, version
1.9.0 waits twice per frame in this game, so a 60 Hz screen shows 30 fps. Without that wait it was 163 fps on the same PC. V-Sync off
in the options of the game should avoid it (read in its source, not tried yet). Then lock the game to 60 fps in another way, see above.

Do not trust the Steam overlay for this: it showed 60 while the game drew 30.

## The game does not start

- Start it from the game folder (shortcut, Steam / GOG Galaxy or Explorer). Started with another working directory it
  looks for `BIGFILE.000` there and loops without a window.
- On PCs with 32 or more CPU threads the original game crashes at the start. The `tru.exe` of this port fixes that.

## No sound at all, now and then

The sound system of the game sometimes fails to start. The original game and RC1 can crash then, since RC2 the game runs without
sound. Start it again.

## The pistols make strange sounds

This happens in RC1 and in the first version of RC2 (build id `8e51e86e`, online for some hours on 2026-12-29) when you go from Lara's
Shadow to the main game or to Beneath the Ashes without closing the game. Start the game again. Your save is not affected.

RC2 as it is now corrects it. Download it again and run its installer, it builds only the files that changed.

## The game cannot save

"Failed to create autosave file. Retry?" means that the game may not write into its save folder
`Documents\Eidos\Tomb Raider - Underworld`. The original `tru.exe` says the same then, and the folder of the game does not matter.

- **Windows Security → Virus & threat protection → Ransomware protection:** when "Controlled folder access" is on, a program that
  Windows does not know cannot write into Documents. Add the `tru.exe` of your game folder under "Allow an app through Controlled
  folder access".
- Another antivirus can have a similar protection.
- Look at the properties of `Autosave.TRUSave`: "Read-only" must be off.
- Try to create a text file in the save folder yourself, above all when Documents is in OneDrive.
- If the save folder is not there, create it yourself, with exactly this name.

Then start the game again: after "No" it saves nothing until the next start.

## "A problem has occurred with your display driver"

Some graphics drivers refuse shaders that others accept. The shaders of this port are checked for the known forms, and it was
played on Windows' own Direct3D 9. If you still get this message, use DXVK and please send us the test below.

### Workaround: DXVK (or dgVoodoo2)

Both compile the shaders themselves and do not go through Windows' D3D9 validation.

- **DXVK**: from <https://github.com/doitsujin/dxvk/releases> copy `x32\d3d9.dll` next to `tru.exe`. To undo, delete it.
- **dgVoodoo2**: from <http://dege.fw.hu/> copy `MS\x86\D3D9.dll` next to `tru.exe`, plus [`tools/native_test/dgvoodoo/dgVoodoo.conf`](../tools/native_test/dgvoodoo/dgVoodoo.conf).

### Help us: run the native test v3 (2 minutes, changes nothing)

1. Copy the folder [`tools/native_test`](../tools/native_test) from the source code of the release to any place.
2. Close the game and **move DXVK/dgVoodoo away** for the test.
3. Double-click `RUN_TEST.bat` and paste the game folder.

It reads the shaders of your installed `mods\` and creates on your GPU, with the game's device flags:

- every shader;
- every vertex layout and texture format;
- the render-target and depth formats;
- the state blocks.

It works without the game or the port too, with synthetic probes only.

Send us (GitHub issue) **`trudlcport_native_result.zip`**. `SUMMARY.txt` inside it is a short version you can paste. The zip contains:

- GPU, driver version and date, Windows build, display mode;
- every rejected shader with its lib id, source DRM, size, MD5, HRESULT and the suspicious instruction.

Also tell us **when** the box appears: at start-up, in the menu, or in the DLC (where).

If the test reports 0 rejected port shaders and the box still appears, run `RUN_DRAW_TEST.bat`.

- It also draws with every shader and can reset the screen once.
- If the driver resets, `native_progress.txt` names the shader that was being drawn.

## Asking for help: the troubleshooting report (Windows)

Use it when the game does not start, crashes, looks wrong or stutters. It answers what we would ask first.

In the window of the installer it is the button **Troubleshooting** under **Show more**. Without the window: open PowerShell in the
folder of the port (the unzipped source code) and run:

    powershell -ExecutionPolicy Bypass -File tools\win_diag\Get-TruDiagnosis.ps1

It only reads, and it changes nothing in the game, the saves or Windows. The report `TruDiagnosis.txt` and a zip go to your temp
folder; the last lines show where. It lists:

- Windows, processor, memory, graphics card and driver;
- the game folder, which `tru.exe` and which build of the port are installed, wrappers and plugins;
- names, sizes and dates of your saves (it does not open them), and whether Windows keeps the game from saving;
- crash dumps and crash events of the game.

**Stutters:** start the game, load a level, then run the command with `-FpsSeconds 60` at the end. Switch to the game within 5
seconds and move the camera the whole time. The report then also shows the real frame rate and the longest gaps between two
images. This needs [ffmpeg](https://ffmpeg.org/). The one the installer downloaded into `build\tools` is found by itself; without
one: `winget install Gyan.FFmpeg`, then open a new PowerShell window.

**Read the report before you post it.** The names of your saves are in it. Your Windows user folder is written as `%USERPROFILE%`,
in the report and in the log. Mostly the text of `TruDiagnosis.txt` is enough.

**Where to send it:** [open a new issue](https://github.com/andrearicci93/trudlcport/issues/new), one for each problem, with

- the text of `TruDiagnosis.txt`;
- what you did and where in the game it happened, a screenshot helps;
- whether it is the same without your other mods and plugins.

On SteamOS and Linux the script does not run. Please write the device, the version of SteamOS or Linux and of Proton, and the graphics card.
