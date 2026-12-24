<div align="center">

# Tomb Raider: Underworld &mdash; the Xbox 360 DLC on PC

**Beneath the Ashes** and **Lara's Shadow**, the two chapters that never left the Xbox 360,<br>
playable in the PC game &mdash; no emulator.

A project by **[andrearicci93](https://github.com/andrearicci93)** and **[LukasKurthRocks](https://github.com/LukasKurthRocks)**, with its [contributors](#credits).

</div>

| Beneath the Ashes | Lara's Shadow |
|---|---|
| ![The waterfall and the wooden bridge](docs/screenshots/dlc1_waterfall_bridge_1080p.jpg) | ![The doppelganger fights a thrall](docs/screenshots/dlc2_thrall_fight_1080p.jpg) |
| ![Lara on the grapple](docs/screenshots/dlc1_grapple_swing_1080p.jpg) | ![The ruined throne](docs/screenshots/dlc2_throne_ruins_1080p.jpg) |
| ![Lara with her pistols](docs/screenshots/dlc1_lara_pistols_1080p.jpg) | ![The doppelganger from above](docs/screenshots/dlc2_view_from_above_1080p.jpg) |

## What it is

In 2009 two story chapters for *Tomb Raider: Underworld* came out on the Xbox 360 only. **trudlcport** brings them to
the PC game:

- **Beneath the Ashes** (DLC 1): Lara explores the ruins under Croft Manor.
- **Lara's Shadow** (DLC 2): you play Natla's doppelganger, with her own moves, shadow powers and combat.

It is a **converter**, not a download of game files. You give it the PC game and the Xbox 360 DLC you own. It builds the
DLC for the PC **on your computer**. This repository and its releases carry no game files.

```mermaid
flowchart LR
    A["Your PC game<br>(Steam or GOG)"] --> C["trudlcport installer<br>runs on your PC"]
    B["Your Xbox 360 files<br>pack10, pack11, title update"] --> C
    C --> D["Both DLCs in the PC game"]
```

## What you get

The aim is the DLC **as on the Xbox 360 with its title update**:

- **Both chapters** with their cutscenes, voices and music.
- **The doppelganger's moves from the title update:** shadow powers, finishers, punch combos and wall-runs on the rock
  veins with their own camera.
- **The title update's additions:** the PDA of both chapters, the DLC loading screens and the sound settings.
- **The look of the Xbox version:** its shaders, translated for the PC.
- **Fixes for the PC game** where the DLC needs them, for example the start on PCs with 32 or more CPU threads.

## What you need

**The games**

| What | Notes |
|---|---|
| **Tomb Raider: Underworld for PC** | Steam (exe v1.1) or GOG |
| **The two DLCs from your Xbox 360** | `pack10.000` and `credits_DLC1.wmv` (Beneath the Ashes), `pack11.000` and `credits_DLC2.wmv` (Lara's Shadow) |
| **The title update from your Xbox 360** | `TitleUpdate.000` |

You do not need the Xbox 360 disc of the game: the DLCs are not on it.

**The tools**

| What | Notes |
|---|---|
| [ModLoader](https://github.com/TombRaiderModding/ModLoader/releases) | copy its files into the game folder |
| [Steamless](https://github.com/atom0s/Steamless/releases) | Steam version only: run it once on `tru.exe` and leave `tru.exe.unpacked.exe` in the game folder |
| [ffmpeg](https://ffmpeg.org/download.html) with the XMA decoder | Windows: `winget install Gyan.FFmpeg` |

Python is not on the list: the installer uses yours or sets up a private one. The install needs 6 GB of free space.

## Install

1. Download **Source code (zip)** of the newest [release](https://github.com/andrearicci93/trudlcport/releases) and unzip it.
2. Close the game.
3. Start `install.bat` (Windows) or `./install.sh` (Linux, Steam Deck).
4. Answer its questions: the game folder, then the folder with your Xbox 360 files.
5. In the game, go to **Downloadable Content** and start a **new** game in one of the two chapters.

The installer checks all your files before it changes anything. It keeps your old `mods` folder and `tru.exe`, checks
every file it wrote and can undo the install: start it again and choose *restore*.

**How long it takes** depends on the native library. The installer offers to download it. Without it the result is the
same, only slower.

| Computer | With the library | Without |
|---|---|---|
| PC with 18 cores | 76 seconds | 24 minutes |
| 6-core laptop | about 6 minutes | not measured |

Full guide: [docs/INSTALL.md](docs/INSTALL.md).

### End credits

**Without its credits movie, the game stays on a black screen after the final cutscene of each chapter.** The installer
makes both movies from your `.wmv` files. For now this works on Windows only and needs
[RAD Video Tools](https://www.radgametools.com/bnkdown.htm):

    install.bat --wizard --credits

Already installed without them? The [install guide](docs/INSTALL.md#the-end-credits) has the command that makes only the movies.

## Settings

- **Keep the game at 60 fps.** Its physics and camera depend on the frame rate. Above 60 fps, boxes, ragdolls and
  puzzles break. Use V-Sync on a 60 Hz display or the frame limiter of your graphics driver.
- **"A problem has occurred with your display driver"** on Windows: use
  [DXVK](https://github.com/doitsujin/dxvk/releases) and copy `x32\d3d9.dll` next to `tru.exe`.

More help: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Status

This is the first public version. Please [report](https://github.com/andrearicci93/trudlcport/issues) what does not work, with
your game version (Steam or GOG) and the place in the game.

Both chapters were played to their end credits during the development. What was played on this exact build:
[docs/STATUS.md](docs/STATUS.md).

**Known issues**

- In the throne room cutscene of Lara's Shadow ("Obey me now") one piece is missing.
- In the machine room of Lara's Shadow a white glow stays inside a column after its switch was used.
- Now and then the game crashes right at its start, a fault of the PC game. Start it again.

The full list is in [docs/STATUS.md](docs/STATUS.md).

## Credits

trudlcport is the work of **[andrearicci93](https://github.com/andrearicci93)** and
**[LukasKurthRocks](https://github.com/LukasKurthRocks)**.

**Contributors**

- **[Sevastopol2269](https://github.com/Sevastopol2269)**: research on the engine, enemy speed.
- **[joeyxo-rgb](https://github.com/joeyxo-rgb)**: tests, fixes.
- Everyone who tested on their own PC and sent reports.

**Thanks to**

- the Tomb Raider modding community, for [ModLoader](https://github.com/TombRaiderModding/ModLoader) and the work on the
  game's file formats;
- [Xenia](https://xenia.jp/), for the documentation of Xbox 360 textures and shaders;
- [libdeflate](https://github.com/ebiggers/libdeflate), part of the native library;
- [Steamless](https://github.com/atom0s/Steamless), [DXVK](https://github.com/doitsujin/dxvk),
  [ffmpeg](https://ffmpeg.org/) and [RAD Video Tools](https://www.radgametools.com/bnkdown.htm), used but not shipped.

## Contributing

Start from [AGENTS.md](AGENTS.md): the rules, the workflow and where a change belongs. How the port is built:
[docs/BUILD_ORDER.md](docs/BUILD_ORDER.md) (data) and [docs/EXE_PATCHES.md](docs/EXE_PATCHES.md) (exe). How the engine
and its files work: [docs/ENGINE.md](docs/ENGINE.md) and [docs/FINDINGS.md](docs/FINDINGS.md).

## Legal

*Tomb Raider: Underworld* and its DLC belong to their owners. This is an unofficial, non-commercial fan project for
people who own both the PC game and the Xbox 360 DLC.

- **No game files are distributed**, neither here nor in a release. The installer reads your files and writes the result
  on your PC.
- The repository holds code, documentation and tables made by the project: checksums, offsets, rules.
- The code is under the MIT license, see [LICENSE](LICENSE).
