<div align="center">

# Tomb Raider: Underworld &mdash; the Xbox 360 DLC on PC

**Beneath the Ashes** and **Lara's Shadow**, the two chapters that never left the Xbox 360,<br>
playable in the PC game &mdash; no emulator.

A project by **[andrearicci93](https://github.com/andrearicci93)** and **[LukasKurthRocks](https://github.com/LukasKurthRocks)**, with its [contributors](#credits).

</div>

| Beneath the Ashes | Lara's Shadow |
|---|---|
| ![A giant spider leaps at Lara](docs/screenshots/dlc1_spider_leaps_1080p.jpg) | ![The doppelganger in the machine room](docs/screenshots/dlc2_machine_room_1080p.jpg) |
| ![The water wheel](docs/screenshots/dlc1_water_wheel_light_1080p.jpg) | ![The ceremony room](docs/screenshots/dlc2_ceremony_throne_1080p.jpg) |
| ![Lara in the caverns](docs/screenshots/dlc1_lara_caverns_1080p.jpg) | ![The doppelganger fights a thrall](docs/screenshots/dlc2_thrall_fight_1080p.jpg) |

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
- **Voices in English, French, German, Italian and Spanish,** as on the Xbox. In other languages of the game the voices are
  English.
- **Fixes for the PC game** where the DLC needs them, for example the start on PCs with 32 or more CPU threads.

## What you need

**The games**

| What | Notes |
|---|---|
| **Tomb Raider: Underworld for PC** | Steam (exe v1.1) or GOG |
| **The two DLCs from your Xbox 360** | Beneath the Ashes (`pack10.000` and `credits_DLC1.wmv`) and Lara's Shadow (`pack11.000` and `credits_DLC2.wmv`) |
| **The title update from your Xbox 360** | the official patch of the Xbox game (`TitleUpdate.000`). The console offered it when you started the game online. It is not part of the DLCs |

You do not need the Xbox 360 disc of the game.

**Put these three into one folder and choose it in the installer.** It builds the DLCs for the PC and takes what it needs from the
title update.

*You do not have to unpack anything: on the Xbox 360 each of the three is one package, a file with a long name, and the files above
are inside. The installer takes them out, and the name of a package does not matter. Files you have unpacked already are fine too.*

Which files these are and where to find them: [Where the Xbox files are](docs/INSTALL.md#where-the-xbox-files-are).

**The tools** come with the install. The installer looks for [ModLoader](https://github.com/TombRaiderModding/ModLoader),
[ffmpeg](https://ffmpeg.org/) and, for the Steam version, [Steamless](https://github.com/atom0s/Steamless). It asks once, then
downloads what is missing from the projects' own release pages. Python is set up too if you have none.

*Linux and Steam Deck with the Steam version:* Steamless is a Windows program. Install
[from a Windows PC over your network](#steam-deck-and-steam-machine), then the PC does this step. Or do it
[by hand](docs/INSTALL.md#linux-and-the-steam-version).

The install needs 6 GB of free space, and 2.5 GB more to unpack the packages.

## Install

1. Download **Source code (zip)** of the newest [release](https://github.com/andrearicci93/trudlcport/releases) and unzip it.
2. Close the game.
3. Start `install.bat` (Windows) or `./install.sh` (Linux, Steam Deck).
4. Answer its questions: the game folder, the folder with your Xbox 360 files, and whether it may download the missing tools.
5. In the game, go to **Downloadable Content** and start a **new** game in one of the two chapters.

The installer checks all your files before it changes anything. It keeps your old `mods` folder and `tru.exe`, checks
every file it wrote and can undo the install: start it again and choose *restore*.

**How long it takes** depends on the native library, one of the downloads. Without it the result is the same, only slower.

| Computer | With the library | Without |
|---|---|---|
| PC with 18 cores | 76 seconds | 24 minutes |
| 6-core laptop | about 6 minutes | not measured |

Full guide: [docs/INSTALL.md](docs/INSTALL.md).

### With a window

`install.bat gui` (Linux: `./install.sh gui`) opens a window instead of the questions, light or dark, in English, German,
Italian, French or Spanish. It finds the game, shows what is missing and gets the tools.

![The installer window, half light and half dark: language list, game, Xbox files, tools, status READY](docs/screenshots/installer_window.png)

### Steam Deck and Steam Machine

The window can also install onto a Steam Deck or a Steam Machine in your network. It measures both and proposes who builds, the
PC or the device. At the end the device checks every file. How to: [docs/INSTALL.md](docs/INSTALL.md#with-the-window). Playing there:
[docs/STEAM_DECK.md](docs/STEAM_DECK.md).

| Steam Deck OLED | Time |
|---|---|
| The Deck builds itself | 4:47 minutes |
| The PC builds and copies, 100 Mbit/s | 8:54 minutes |

### End credits

The installer also makes the end credits of both chapters from your `.wmv` files. If you do not have them, the credits of the
main game play instead. Without any credits movie the game would stay on a black screen after the final cutscene.

## Before you play

- **Save your main game first.** The game has one autosave for everything, a DLC writes over it. Copy the folder
  `Documents\Eidos\Tomb Raider - Underworld` if you want to keep your progress.
- **Keep the game at 60 fps.** Its physics and camera depend on the frame rate. Above 60 fps, boxes, ragdolls and
  puzzles break. Use V-Sync on a 60 Hz display or the frame limiter of your graphics driver.
- **"A problem has occurred with your display driver"** on Windows: use
  [DXVK](https://github.com/doitsujin/dxvk/releases) and copy `x32\d3d9.dll` next to `tru.exe`.

More help: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md), or ask on our [Discord server](https://discord.gg/ZtXYS2Qjvd).

**Still broken?** On Windows the [troubleshooting report](docs/TROUBLESHOOTING.md#asking-for-help-the-troubleshooting-report-windows)
collects what we need to know. It only reads. Then [open a new issue](https://github.com/andrearicci93/trudlcport/issues/new) with its text.

### Playing the doppelganger

- **Hold LB or RB** for her shadow power: the world slows down, she does not. It drains the shadow meter, which refills.
- **LB or RB with A** at a rock vein: she jumps to it and climbs. When the meter is empty, she falls.

## Questions

- **Is this a repack or a recompilation?** Neither. It converts the data of the two DLCs and builds them into the PC game you own. It
  is no ready-made download, and it does not run the Xbox game on the PC.
- **Can I still play the main story?** Yes. The DLCs are extra entries in the main menu.
- **Why do I need my own files?** The DLCs belong to the publisher of the game, so we cannot share them.
- **Does it work on the Steam Deck?** Yes, see [Steam Deck and Steam Machine](#steam-deck-and-steam-machine).

## Status

This is the second release candidate. Please [report](https://github.com/andrearicci93/trudlcport/issues) what does not work, with
your game version (Steam or GOG) and the place in the game.

**Discord:** questions, pictures and talk about the game: <https://discord.gg/ZtXYS2Qjvd>. Please read the rules first: nobody there
shares game files.

Both chapters were played to their end credits during the development. What was played on this exact build:
[docs/STATUS.md](docs/STATUS.md).

**Known issues**

- Now and then the sound system of the PC game does not start. The game then runs without sound. Start it again.
- RC1 and RC2: after playing Lara's Shadow, start the game again before you go on with the main game or Beneath the Ashes. Otherwise
  the pistols make wrong sounds. This is corrected for the next release.
- Ceremony room of Lara's Shadow: some extra goo effects are switched off, because they drew wrong shapes.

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
- [MultimediaWiki](https://wiki.multimedia.cx/index.php/Bink_Video) and FFmpeg, for the documentation of the Bink format;
- [libdeflate](https://github.com/ebiggers/libdeflate), part of the native library;
- [Steamless](https://github.com/atom0s/Steamless), [DXVK](https://github.com/doitsujin/dxvk),
  [ffmpeg](https://ffmpeg.org/), used but not shipped.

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
