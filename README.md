# trudlcport

This project ports the **Xbox 360-only DLC of Tomb Raider: Underworld** to the **Steam PC game**, with no emulator:

- **Beneath the Ashes** (DLC1) can be played from the start to the end credits.
- **Lara's Shadow** (DLC2) can be played as the doppelganger through its levels. Its ending is fixed offline but has not yet been confirmed in game.

Latest build: **B289** (test pre-release, build `B289_uidebug`) → [Release v-B289](https://github.com/andrearicci93/trudlcport/releases/tag/v-B289). Previous: **B270** (`B270_acqua`).

B270_acqua is B269_nativo (B269_tubi plus native-D3D9 shader fixes) plus a fix for black water in the DLC1 dungeons. B269_tubi was tested in the VM; B269_nativo is in its first VM test; B270_acqua was installed in the VM: the black water of the DLC1 dungeons is fixed (it now looks translucent, like on Xbox).

**B271–B289 (Nov–Dec 2026), kit published as a test pre-release.** Development moved to a Windows PC with the real game and **native Direct3D 9**. The rock veins now grab (B272–B274), and the machine-room terrain-group fix is in (B275). B276–B281 add more DLC2 data fixes and B282 corrects the water volumes (a finding of the community fork, see Credits): they are checked offline and not yet confirmed in game. B283–B288 apply the check / fix tools contributed by the community fork (audio, map meshes, record byte orders, thrall data, unit ids) and take the names present in both DLC packs from pack11, as the Xbox does; B289 restores the init words of the golden shotgun's unlock screen. All of them are offline only. The machine room can be passed with a corrected savegame; its live fault is still open. Every step from B270 to B289 is recorded and can be replayed byte for byte ([docs/BUILD_ORDER.md](docs/BUILD_ORDER.md)), and a kit can now be built on Windows (`tools/release/build_release_kit.py`). The B289 kit (its exe adds the golden shotgun's HUD icon of the title update) passed the install test offline: every installed file and the exe equal the build by MD5. B271–B289 were not played as a whole yet. Details are in the [CHANGELOG](CHANGELOG.md).


## Screenshots

On the Steam PC game, no emulator:

| Beneath the Ashes (DLC1) | Beneath the Ashes (DLC1) | Lara's Shadow (DLC2) |
|---|---|---|
| ![Beneath the Ashes: the cobwebbed bridge (B269_nativo)](docs/screenshots/dlc1_webbed_bridge_2576.jpg) | ![Beneath the Ashes: the water wheel hall (B269_nativo)](docs/screenshots/dlc1_water_wheel_1080p.jpg) | ![Lara's Shadow: the doppelganger in the ceremony room (B269)](docs/screenshots/dlc2_ceremony_room_1080p.jpg) |
| The cobwebbed bridge, build B269_nativo | The water wheel hall, build B269_nativo | The doppelganger in the ceremony room, build B269 |

## What you need

- **Tomb Raider: Underworld**, the Steam PC version (exe v1.1).
- **Your own Xbox 360 DLC files**: `pack10.000` (Beneath the Ashes) and `pack11.000` (Lara's Shadow). For the end credits you also need `credits_DLC1.wmv` and `credits_DLC2.wmv`.
- [Steamless](https://github.com/atom0s/Steamless/releases) (Steam version only), run once on your own `tru.exe`. The patched exe is made on your PC from its output. The installer of the B289 release takes only the output with "Realign sections" (`--realign`), MD5 `56d1ce2d…`; the installer in this repository takes that and the output of the default options.
- [ModLoader](https://github.com/TombRaiderModding/ModLoader/releases) in the game folder.
- **Python 3.9+**, then `python -m pip install bsdiff4 numpy`.
- For the end credits only, on Windows: [ffmpeg](https://www.gyan.dev/ffmpeg/builds/) and [RAD Video Tools](https://www.radgametools.com/bnkdown.htm). **Without the credits movie, the game stays on a black screen after the final cutscene of each DLC.**

## Install

> **Temporary test kit.** The B289 kit attached to the release is a test build for a few testers. It still carries about 38% of the installed bytes literally inside the patches (see Legal). The final release will not: the installer will recreate every file from your own game data.

1. From the [B289 release](https://github.com/andrearicci93/trudlcport/releases/tag/v-B289) download `install_dlc.py`, `tex_convert.py`, `credits_convert.py` and `trudlcport-kit-B289.zip`. Put them in one folder and unzip the kit there into a folder named `kit`.
2. Run Steamless on `<game folder>\tru.exe`, for this release with "Realign sections". It writes `tru.exe.unpacked.exe` next to it; leave that file there.
3. Close the game and check your files first. This step writes nothing:
   `python install_dlc.py --game "<game folder>" --dlc "<folder with the Xbox files>" --kit kit --check`
4. If it says **All inputs OK**, run the same command without `--check`. Add the credits options if you want them:
   `--credits --rad "<...\radvideo64.exe>" --ffmpeg "<...\ffmpeg.exe>"`
   This takes 5-20 minutes per DLC.
5. Lock the game to **60 fps**. In Steam, go to *Downloadable content* and start a **new** DLC game.

What the installer does:

- **Checks everything.** It verifies every source file and every installed file against MD5s.
- **Uses all your CPU cores.** Files are rebuilt in parallel (up to 8 processes; about 1.5 minutes for the 484 files on a 10-core PC instead of ~8). If the PC runs out of RAM, lower it with `--jobs 2` (`--jobs 1` = sequential).
- **Keeps backups.** Your previous `mods\` folder and `tru.exe` are kept.
- **Writes an install record.** `trudlcport_install.json` lists what was installed:
  - `python install_dlc.py --game "<game folder>" --verify` re-checks the installed files.
  - `python install_dlc.py --game "<game folder>" --restore` undoes the install. It deletes nothing: removed files are renamed with a date suffix.

Full guide: [docs/INSTALL.md](docs/INSTALL.md).

## Requirements and settings

- **Lock the game to 60 fps.** Physics and camera are tied to the frame rate. Above 60 fps, boxes, ragdolls and physics puzzles break. Any of these works:
  - in-game V-Sync on a 60 Hz display, or `EnableVSync=1` in the registry;
  - the NVIDIA *Max Frame Rate* or AMD *Frame Rate Target Control* limiter;
  - RTSS;
  - [dxwrapper](https://github.com/elishacloud/dxwrapper) with `LimitPerFrameFPS = 60`.
- **Windows' own Direct3D 9** rejects 500 pixel shaders of the published **B270** kit (two different constant registers read by one instruction, `X5584`), which shows up as *"A problem has occurred with your display driver"* when DLC 1 starts (seen again on a GOG install, Dec 2026). B271 rewrote them (56 DRM) and was played on a real Windows PC with native D3D9; the B289 kit carries that fix (0 such shaders, checked at kit build). With the B270 kit use the workaround in [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) (DXVK / dgVoodoo2, or `tools/win_diag/fix_ps.py` on the installed tree). Builds B147-B268 also had 240 shaders with `cmp` / `sincos` forms an AMD driver rejected; those were fixed in B269. Other GPUs and drivers are still to be confirmed by the native test.
- **[DXVK](https://github.com/doitsujin/dxvk/releases)** is the fallback if a GPU still refuses something: copy `x32\d3d9.dll` next to `tru.exe`. dgVoodoo2 also works.

## Troubleshooting

| Symptom | What to do |
|---|---|
| `tru.exe: need the Steamless-unpacked v1.1 exe` | run Steamless on the Steam `tru.exe` (MD5 `b36da327…`) and try again |
| `source ... has a different MD5` | your game or DLC file is a different version or is damaged. Use "Verify integrity" in Steam |
| Black screen after a final cutscene | `movies\credits_DLC1.bik` / `credits_DLC2.bik` is missing: run the installer again with `--credits` |
| Crash right at start-up, now and then | the FMOD audio init fails and the game ignores the error. Start the game again |
| "A problem has occurred with your display driver" | run the native test (`trudlcport-native-test-v3.zip` in the release) and send `trudlcport_native_result.zip`. Meanwhile use DXVK |
| Boxes, ragdolls or camera behave strangely | lock the game to 60 fps |
| The DLC is missing from the menu | ModLoader is not installed |

More: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Status (B289 test pre-release; B271–B289 checked offline)

"Played" means the project owner ran it in game (Windows 11 VM, dgVoodoo2). "Offline" means it was only checked with static gates and comparisons against the Xbox/PC originals.

| | |
|---|---|
| DLC1 *Beneath the Ashes* | Played end to end on B132. Later builds carry back to DLC1 the data fixes found for DLC2, all verified offline. The VM tests of B139-B269 focused on DLC2, so a full replay of DLC1 on B270 is still to do. A GOG-install run to the credits is documented in [work/ws/gog/README.md](work/ws/gog/README.md). |
| DLC2 *Lara's Shadow* | Played on B231-B269, up to the final area: <br>• the doppelganger's costume, colours, hair and attacks (Q/E, Shift+E, finisher) <br>• thralls, goo cannons, pools, bridges, columns <br>• the ceremony-room cutscene <br>• flying with F2 without crashes |

Known open issues:

- **Cutscene flicker on Natla.** Block-shaped patches appear on Natla, the doppelganger and the throne in the Natla cutscene. Cause not found.
- **Wall-run on the rock veins.** Fixed in B272–B274 (markup-type lists restored to the Xbox bytes, plus the ledge-band threshold of the title update): dropping onto a vein with the shadow now grabs it. Played on a Windows PC, not on the B270 kit. Other veins still have to be checked spot by spot.
- **Goo FX in the ceremony room switched off.** The four `dlc_fx_goo_ceremony*` effects rendered wrong shapes, so their emitters are at 0. The goo itself is fine.
- **Black water in the DLC1 dungeons (material 20262).** Fixed offline in B270, not yet seen in game. The surrogate vertex shader 976 did not write COLOR0, which the water pixel shader uses for its alpha. A newer driver reads that as 0, so the water turned invisible over a dark floor. The water now uses the base-game VS 164, the same shader plus vertex colour. Material 26584 in the DLC2 treasure room is fixed the same way (VS 243).
- **Guillotine (`dlc1_uo_guillotine`).** Not fixed. Its pixel shaders 738/739 discard on `v0.w`, which vertex shader 211 never writes.
- **Machine room.** The terrain (material 26622) is black: the fix is ready but needs a vertex shader too. The dark pipes (materials 22915/25901) are fixed offline in B269 and not yet confirmed. B275 fixes a terrain-group mask (played). The "transparent wall" is a collision-only rectangle that is identical on Xbox, so it is probably by design. After the third switch the central column stays at its second stage and its pillars, rays and one yeti are never born. The room data, scripts and engine code match the Xbox; the missing step is the delivery of an event at run time. A corrected savegame lets you pass the room ([report](work/ws/machine_room/REPORT.md)).
- **Shadow "teleport" between ledges (A19).** Still open. Found on GOG: instant death on the eitr-tub ledges of the goo room, see [docs/INVESTIGATION.md](docs/INVESTIGATION.md) section 10.
- **Goo grinder / goo converter material 25165.** Black surrogate shader, not fixed.
- **Final sequence of DLC2.** The 045 → 050 → credits chain is fixed offline in B266, and B281 neutralises 11 calls to a native `achievement` function that the PC does not have (the PC has 16 achievements, the Xbox title update 21). Not yet confirmed in game. Credits need `credits_DLC2.bik`.
- **Golden shotgun.** Untested in our builds. B289 fixes the data of its unlock screen (offline). On PC 1.1 the HUD shows the pistols' icon while it is in hand; the B289 exe adds the title update's weapon kind 5 (entry `ours.tu77bd80` in [docs/EXE_PATCHES.md](docs/EXE_PATCHES.md), exe chain stage `tu77bd80`; seen in game on the community fork with the same bytes, not yet played with our exe).
- **B289 kit: crash entering `dlc2_ceremony_room`** (in game, 2026-12-09): a texture-list count in `dlc_fx_cine_thrall_death` kept in Xbox byte order. Fixed in B290 (one word; played: the save resumes there, no crash), not yet in a published kit.
- **Older open items.** Rare FMOD crash at start-up, dungeon material 23211.

Per-area detail: [docs/STATUS.md](docs/STATUS.md). Changes since B138: [CHANGELOG.md](CHANGELOG.md).

## Experimental extras (not part of the installer)

- **GOG version.** The installer accepts the GOG `tru.exe` (MD5 `76b4da2f…`) without Steamless: it differs from the Steamless output only in two ranges outside the executed code, which the installer zeroes (offline proof: whole-file MD5). The GOG data files were already byte-identical to Steam. A full install of this kit on GOG has **not been played yet**. Research, tools and earlier GOG test results (DLC1 to the credits, DLC2 played, B272–B274 confirmed) are in [work/ws/gog/README.md](work/ws/gog/README.md).
- **Flashlight shadows.** `TruFlashShadow`, an ASI plugin that gives the PC flashlight the Xbox 360's real-time shadows. It patches memory only, so removing the `.asi` restores the stock game. Tested on GOG, **not on Steam**: every patch site is byte-checked and stays off on a mismatch. Source and open issues: [work/ws/flashlight_shadow/REPORT.md](work/ws/flashlight_shadow/REPORT.md). No built `.asi` is published yet.
- **Contributing.** Coding agents and contributors start from [AGENTS.md](AGENTS.md), which also says which project a change belongs to (port, parity, tools, qol, enhancement). How the builds are made: [docs/BUILD_ORDER.md](docs/BUILD_ORDER.md).

## Credits

- The Tomb Raider modding community, for [ModLoader](https://github.com/TombRaiderModding/ModLoader) and the TR8/cdcEngine format work.
- Xenia, for the Xenos texture and shader documentation.
- [Steamless](https://github.com/atom0s/Steamless), [DXVK](https://github.com/doitsujin/dxvk), [dgVoodoo2](http://dege.fw.hu/), [ffmpeg](https://ffmpeg.org/) and RAD Video Tools, which are used but not redistributed.
- LukasKurthRocks and the community fork, whose notes, rules and check / fix tools led to the B277 data fixes, the B282 water-volume fix, the B283–B289 fixes and the kit-free build tools.
- The players who tested on real GPUs and sent native-test reports.

## Legal

Tomb Raider: Underworld and its DLC belong to their respective owners. This is an unofficial fan project for people who own both the PC game and the Xbox 360 DLC.

- **No game data in the repository.** It contains only code, documentation and tables of checksums.
- **The release kit is a set of binary patches** that the installer applies to your own files, after checking their MD5s.
  - Xbox textures are converted on your PC by `tex_convert.py`, not shipped.
  - The exe patch of the B289 kit is computed against the Steamless output of your own `tru.exe`, so the kit does not carry the game's code. Kits built with the current tools carry no exe patch at all: the installer makes the patched exe from your own exe, your `pack11.000` and the list of the port's changes in this repository ([how](docs/INSTALLER.md#where-truexe-comes-from)).
  - What the installer cannot yet recreate on your PC is still **literal inside the patches**. Measured on the B269/B270 builds with `tools/release/patch_audit.py`, as a share of the installed bytes (decompressed):
    - about 37% overall (B289: 38.1%);
    - about 29% of the DRM bytes: animation, mesh, audio and shader sections;
    - about 99% of the re-encoded `.mul` audio;
    - about 42% of the menu images;
    - 0.2% of the exe, which is code written for the port.
    Previous kits (B132/B138) were about 97% literal and included the credits movie.
- **The credits movies (`.bik`) are never distributed.** You make them on your PC from your own `.wmv` files with `credits_convert.py`.
- Code is MIT-licensed (see `LICENSE`).
