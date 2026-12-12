# Tomb Raider: Underworld - the Xbox 360 DLC on PC

**trudlcport** brings the two Xbox 360-only downloadable chapters of *Tomb Raider: Underworld* to the PC game, with no
emulator:

- **Beneath the Ashes** (DLC 1)
- **Lara's Shadow** (DLC 2)

It is a **converter**: you give it the DLC you own on Xbox 360 and the PC game you own, and it builds the PC version of
the DLC on your computer. The project does not distribute any game file.

| Beneath the Ashes | Beneath the Ashes | Lara's Shadow |
|---|---|---|
| ![The cobwebbed bridge](docs/screenshots/dlc1_webbed_bridge_2576.jpg) | ![The water wheel hall](docs/screenshots/dlc1_water_wheel_1080p.jpg) | ![The doppelganger in the ceremony room](docs/screenshots/dlc2_ceremony_room_1080p.jpg) |

## Status

**Release candidate 1 is in preparation. There is no download right now.**

The earlier test kits (B270, B289) were withdrawn on 2026-12-12: they carried part of the converted files inside their
patches. The first release will be the converter, which makes every file on your PC from your own data.

What the current build (RC1) does, on the Steam PC game:

- **Beneath the Ashes** was played from the start to the end credits (build B132); RC1 has not been replayed to the end
  yet.
- **Lara's Shadow** can be played as the doppelganger through its levels, with the title update's combat (finishers,
  punch combos, thrall deaths) and rock-vein climbing. The ending is fixed but not yet confirmed in game.

Known open issues and per-area detail: [docs/STATUS.md](docs/STATUS.md). What changed in each build:
[CHANGELOG.md](CHANGELOG.md).

## What you will need

- **Tomb Raider: Underworld** for PC: Steam (exe v1.1). The GOG exe is accepted too, but less tested.
- **Your own Xbox 360 DLC files**: `pack10.000` (Beneath the Ashes) and `pack11.000` (Lara's Shadow), plus
  `credits_DLC1.wmv` and `credits_DLC2.wmv` for the end credits.
- [ModLoader](https://github.com/TombRaiderModding/ModLoader/releases) in the game folder.
- [Steamless](https://github.com/atom0s/Steamless/releases), run once on your own `tru.exe` (Steam only).
- **Python 3.9 or newer**.
- For the end credits: [ffmpeg](https://www.gyan.dev/ffmpeg/builds/) and
  [RAD Video Tools](https://www.radgametools.com/bnkdown.htm). Without the credits movie, the game stays on a black
  screen after the final cutscene of each DLC.

The install guide comes with the release.

## Settings

- **Lock the game to 60 fps.** Physics and camera are tied to the frame rate; above 60 fps, boxes, ragdolls and physics
  puzzles break. Use V-Sync on a 60 Hz display, your GPU driver's frame limiter, RTSS, or
  [dxwrapper](https://github.com/elishacloud/dxwrapper) with `LimitPerFrameFPS = 60`.
- If your GPU driver refuses a shader ("A problem has occurred with your display driver"), use
  [DXVK](https://github.com/doitsujin/dxvk/releases): copy `x32\d3d9.dll` next to `tru.exe`.

More help: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Contributing

Start from [AGENTS.md](AGENTS.md): rules, workflow, and which project a change belongs to. How the build is made:
[docs/BUILD_ORDER.md](docs/BUILD_ORDER.md) (data) and [docs/EXE_PATCHES.md](docs/EXE_PATCHES.md) (exe). Engine and
format knowledge: [docs/ENGINE.md](docs/ENGINE.md), [docs/FINDINGS.md](docs/FINDINGS.md).

## Credits

- The Tomb Raider modding community, for [ModLoader](https://github.com/TombRaiderModding/ModLoader) and the
  TR8 / cdcEngine format work.
- LukasKurthRocks and the community fork: the title-update combat and climbing stages, many data rules and the
  kit-free build tools.
- Everyone who tested on their own GPU and sent reports.
- Xenia, for the Xenos texture and shader documentation.
- [Steamless](https://github.com/atom0s/Steamless), [DXVK](https://github.com/doitsujin/dxvk),
  [dgVoodoo2](http://dege.fw.hu/), [ffmpeg](https://ffmpeg.org/) and RAD Video Tools, which are used but not
  redistributed.

## Legal

Tomb Raider: Underworld and its DLC belong to their respective owners. This is an unofficial fan project for people
who own both the PC game and the Xbox 360 DLC.

- **No game files are distributed**, neither in this repository nor in a release. The converter reads the files you
  own and writes the result on your PC.
- The repository holds code, documentation, and tables the project made itself (checksums, offsets, conversion rules).
- The credits movies are made on your PC from your own `.wmv` files.
- Code is MIT-licensed (see [LICENSE](LICENSE)).
