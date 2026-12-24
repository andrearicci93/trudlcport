# Install the DLC on your PC (players)

This turns your **Steam PC copy of Tomb Raider: Underworld** into the build the author plays (latest build **B289**, test pre-release), using **your own** Xbox 360 DLC files.

The installer works only from files you own and checks every one of them:

- it decompresses the DLC files and converts their Xbox textures on your PC;
- it applies binary patches, then recompresses the files;
- it checks every source, every intermediate result and every written file against `manifest.json`.

If it says "Installed" and "Final check ... OK", your files match the author's.

Time: about 15 minutes, plus 5-20 minutes per credits movie. Disk: about 4 GB free: the new `mods\` (2 GB), the backup of your previous one and the unzipped kit (0.9 GB). The credits need about 1.5 GB of temporary space. The `--check` run takes several minutes, because it converts the textures too.

---

## 1. What you need

| # | What | Where it comes from | Check |
|---|---|---|---|
| 1 | **Tomb Raider: Underworld, Steam, PC** (exe v1.1), or the **GOG** version | Steam / GOG | `tru.exe` MD5 `b36da327a320eab8b5c8464b27685840` (Steam) or `76b4da2fd9178299065bb83412f324ef` (GOG) |
| 2 | [**Steamless**](https://github.com/atom0s/Steamless/releases) (tested: the March 2024 release, v3.1.0.x, default options) | GitHub | Steam only: run it once on your `tru.exe`. It writes `tru.exe.unpacked.exe` (MD5 `2d3d469ffad728a7e03efe0c33f2c274`; with "Realign sections" / `--realign`: `56d1ce2dffa62f16354063da2df44d5a`). The installer in this repository takes both, the `install_dlc.py` of the B289 release only the second. GOG: not needed |
| 3 | **Beneath the Ashes**: `pack10.000` (+ `credits_DLC1.wmv`) | your Xbox 360 content folder `Content/<profile>/534307EC/00000002/9CA70CF0EDA43654D158C2E37470D301DFA850E753/` | checked by the installer |
| 4 | **Lara's Shadow**: `pack11.000` (+ `credits_DLC2.wmv`) | same, folder `600A12643FCDAC84003E6E0DBD0A1A8F7DAE9DD153/` | required, also for the patched `tru.exe` (it takes a few values from it). `--dlc1-only` (untested) without it works only with a kit that carries an exe patch, or with `--no-exe` |
| 4b | *Optional*: `pack1.000` / `pack2.000` (same content folder, `E5AFB2B959A72C52120D73678AED11BD8752686753/`, `9FDDD06617D1016DE468ACF53AC663E8BA2AD41853/`) | your Xbox 360 files | not needed. Without them the installer uses the port's own version of a small part: text 5211 stays as in pack11 (no DLC script shows it) |
| 4c | The Xbox **title update** archive `TitleUpdate.000`: in the `--dlc` folder, or named with `--xbox-tu` | your Xbox 360 files | without a kit (the installer uses the build plan of this repository): **required**, parts of `generalbank.drm` (loading screen, hint box, HUD) and of `globalsoundinfo.drm` are made from it. The installer says so before it builds anything. With the B289 kit the installer also works without it: the DLC 1 adrenaline-bridge rumble then uses the base game's bridge-collapse rumble |
| 5 | **ModLoader** (`ModLoader.asi` + its `binkw32.dll` proxy) | <https://github.com/TombRaiderModding/ModLoader/releases> | makes the game read the `mods` folder |
| 6 | **Python 3.9+** with `bsdiff4` and `numpy` | <https://www.python.org/>, then `python -m pip install bsdiff4 numpy` | `python --version` |
| 7 | **ffmpeg** (with the XMA decoder; the gyan.dev and BtbN builds have it) and, for the credits (Windows only), **RAD Video Tools** | <https://www.gyan.dev/ffmpeg/builds/>, <https://www.radgametools.com/bnkdown.htm> | converter kits: the DLC audio is decoded from your Xbox files and encoded on your PC (`--ffmpeg` if it is not on PATH); the credits are needed to finish each DLC (see step 4) |
| 8 | The **kit**: `trudlcport-kit-B289.zip`, `install_dlc.py`, `tex_convert.py`, `credits_convert.py` | this repository's **Releases** page | the kit's MD5 is in the release notes |

Other versions of the game (retail DVD, other exe) are **not supported**. The installer refuses them instead of producing a broken build.

**GOG:** the installer takes the GOG `tru.exe` as it is. It differs from the Steamless output only in the DOS-stub area (`0x40..0xFF`) and in 16 padding bytes at the end of `.text`; the installer zeroes both, checks that the result is the Steamless exe (MD5 above), then makes the patched exe from it like on Steam. GOG builds differ here: a newer GOG build ships the Ultimate ASI Loader as `binkw32.dll` (`5afebc08…`, then add only `ModLoader.asi`), an older one (offline installer 1.1, 2021) has the original RAD Bink `binkw32.dll` (~350 KB, `2f912c88…`): then install ModLoader's `binkw32.dll` proxy as on Steam (the installer warns about it). Tested on GOG by a contributor (offline installer 1.1): install, `--verify` and `--restore` OK, DLC 1 played.

**Saves:** the DLC writes its progress into the game's single `Autosave.TRUSave`. Back up the save folder before you play the DLC.

## 2. Install ModLoader and unpack the exe

1. Copy the ModLoader files (`ModLoader.asi` and the `binkw32.dll` proxy) into the game folder, usually `C:\Program Files (x86)\Steam\steamapps\common\Tomb Raider Underworld`.
2. Steam only: run Steamless on `tru.exe` in that folder, with its default options (B289 release: with "Realign sections"). Keep the `tru.exe.unpacked.exe` it writes. The installer makes the patched exe on your PC from it and leaves your Steam `tru.exe` as a backup ([how](INSTALLER.md#where-truexe-comes-from)). GOG: nothing to do.

## 3. Run the installer

### With the window

In the folder of this whole repository, with the `kit` folder in it: `install.bat gui`. Choose the game folder and the folder with the Xbox files. The status says **READY** or what is missing; then **Install**. The window can bring ModLoader, ffmpeg and Steamless itself, after asking.

**Onto a Steam Machine or a Steam Deck in your network:**

1. On the device: start the game once and close it. In Desktop Mode, Konsole: `passwd`, then `sudo systemctl enable --now sshd`.
2. On the PC, PowerShell: `ssh-keygen -t ed25519`, then
   `type $env:USERPROFILE\.ssh\id_ed25519.pub | ssh deck@<device> "mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys"`
3. In the window: **Settings → Devices**, a device over ssh, its address, user `deck`, the key file, tick **Allow ssh**.
4. **QuickCheck** proposes who builds, the PC or the device. You choose, then **Install on the device**. At the end the device checks itself.

### By command

1. Put `install_dlc.py`, `tex_convert.py`, `credits_convert.py` and the unzipped `kit` folder in one folder.
2. Close the game. Open PowerShell in that folder.
3. Do a dry run first. It only reads:
   ```
   python install_dlc.py --game "C:\Program Files (x86)\Steam\steamapps\common\Tomb Raider Underworld" --dlc "D:\xbox\Content" --kit .\kit --check
   ```
   `--dlc` can be any folder with `pack10.000`, `pack11.000` and the `.wmv` files somewhere below it.
4. If it prints **All inputs OK**, run the same command without `--check`. To build the credits movies in the same run, add:
   ```
   --credits --rad "C:\Tools\RADVideo\radvideo64.exe" --ffmpeg "C:\Tools\ffmpeg\bin\ffmpeg.exe"
   ```
   If the credits fail (RAD sometimes needs a second try), run the same command again with `--credits`. When this build is already installed and intact, only the credits are built and nothing else is touched (`--reinstall` forces a full install).

What the installer writes (nothing is deleted):

| In the game folder | Content | What it keeps |
|---|---|---|
| `mods\` | about 480 files: levels, objects, audio, menu and texts of both DLCs | your previous `mods\`, as `mods_backup_<date>` |
| `tru.exe` | patched exe (title-update code for DLC2, crash guards, large-address-aware) | the previous exe, as `tru.exe.before_trudlcport_<date>` (and `tru.exe.steam_original`) |
| `movies\credits_DLC1.bik`, `credits_DLC2.bik` | end credits, made on your PC (only with `--credits`) | — |
| `trudlcport_install.json` | install record: MD5 of every installed file and the backup names | — |

- `--no-exe` keeps your exe. DLC2 will not work properly without the patched one.
- If files are reported as *content-identical, only packed differently*, that is fine. The installer packs faster than the author did; the decompressed content matches the author's byte for byte.

### Updating from B270

Run the installer again with the new kit. It finds the `tru.exe.unpacked.exe` (or `tru.exe.steam_original`) left by the
previous install; your current `mods\` is kept as `mods_backup_<date>` and the patched exe as `tru.exe.before_trudlcport_<date>`.

### Updating from B132/B138

Your `tru.exe` is the one patched by the old build, and the Steam exe is in `tru.exe.steam_original`.

1. Run Steamless (default options) on `tru.exe.steam_original`. It writes `tru.exe.steam_original.unpacked.exe`, which the installer finds by itself.
2. Run the installer as above. Your old `mods\` is kept as `mods_backup_<date>`.

## 4. Play

Start the game from Steam: main menu → **Downloadable Content** → **Beneath the Ashes** or **Lara's Shadow** → **Play mission**.

- Start a **new** DLC game.
- **Lock the game to 60 fps** ([TROUBLESHOOTING.md](TROUBLESHOOTING.md)).
- The end credits movie is **required to finish** each DLC. Without it the game stays on a black screen after the final cutscene.

## 5. Check, update, uninstall

| Goal | Command |
|---|---|
| Check that nothing changed since the install | `python install_dlc.py --game "<game folder>" --verify` |
| Update to a newer build | run the installer again with the new kit. The current `mods\` is kept as a backup |
| Uninstall / go back | `python install_dlc.py --game "<game folder>" --restore`. It puts back the previous `mods\` and `tru.exe`, and renames the credits movies with a date suffix |

## 6. If something goes wrong

| Message / symptom | Meaning / fix |
|---|---|
| `tru.exe: need the Steamless-unpacked v1.1 exe` | run Steamless on the Steam `tru.exe` (the message names the file), or pass `--exe-source <file>` |
| `tru.exe: tru.exe.unpacked.exe is there, but it is not what Steamless makes ...` | the file is damaged, changed or from another exe: delete it and run Steamless on `tru.exe` again |
| `tru.exe: your tru.exe is ..., not the GOG original` | the GOG `tru.exe` was changed: let GOG Galaxy repair the game, then start again (no Steamless) |
| `tru.exe: pack11.000 (Lara's Shadow) not found` | the patched exe needs `pack11.000`, also for DLC 1 alone: put it into the `--dlc` folder, or use `--no-exe` |
| `tru.exe: this installer does not know the exe of this kit` | the kit is newer than the installer: use the installer that came with the kit |
| `source ... has a different MD5` | your DLC or game file is a different version or is damaged |
| `converted source differs from the kit` | your `numpy`/Python converts the textures differently. Please report it with your Python and numpy versions |
| `pack11.000 ... not found` | point `--dlc` at the folder that contains it. It is needed for DLC 1 alone too: the port's `tru.exe` takes a few values from it |
| `TitleUpdate.000 (the Xbox 360 title update of the game) not found` | an install without a kit needs it: put the file into the `--dlc` folder, or name it with `--xbox-tu` (row 4c of step 1) |
| Black screen after a final cutscene | credits movie missing: `--credits` |
| Game crashes immediately at start, sometimes | known FMOD (audio) start-up failure. Start it again |
| The DLC entry is missing from the menu | ModLoader is not installed |
| The DLC no longer loads after moving the game to another Steam library or after "Verify integrity of game files" | Steam put back its own `tru.exe` and `binkw32.dll` (measured for the move; very likely the same for the verify). Run the installer again (`--reinstall`); `mods\` stays |
| Linux / Steam Deck: after moving the game to another Steam library the DirectX setup appears, the saves are gone and the language is English | Steam started the game with a new, empty Proton prefix (measured; the installer's check finds both prefixes and names them). Click the DirectX setup through (accept the licence, Next, Finish: Steam's own step, the installer cannot do it). Saves and settings are still in the moved prefix (`steamapps/compatdata/8140` next to the game): with the game closed, copy `pfx/drive_c/users/steamuser/Documents/Eidos/Tomb Raider - Underworld` into the new prefix, then set the language again |
| "A problem has occurred with your display driver" | see [TROUBLESHOOTING.md](TROUBLESHOOTING.md): native test v3, DXVK |

## Using a coding agent

Open this repository in your agent (Claude Code, Codex, …) and say:

> Install the Tomb Raider: Underworld DLC port for me. Follow `docs/INSTALL.md`. My game is in `<folder>` and my Xbox DLC files are somewhere under `<folder>`. Download the latest release kit, run the installer with `--check` first, show me the result, and only then install. Do not delete anything.
