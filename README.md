<div align="center">

# Tomb Raider: Underworld &mdash; the Xbox 360 DLC on PC

**Beneath the Ashes** and **Lara's Shadow**, the two chapters that never left the Xbox 360,<br>
playable in the PC game &mdash; no emulator.

A project by **[andrearicci93](https://github.com/andrearicci93)** and **[LukasKurthRocks](https://github.com/LukasKurthRocks)**, with its [contributors](#credits).

**Status: Release Candidate 1 in preparation &middot; no download yet**

</div>

| Beneath the Ashes | Beneath the Ashes | Lara's Shadow |
|---|---|---|
| ![The cobwebbed bridge](docs/screenshots/dlc1_webbed_bridge_2576.jpg) | ![The water wheel hall](docs/screenshots/dlc1_water_wheel_1080p.jpg) | ![The doppelganger in the ceremony room](docs/screenshots/dlc2_ceremony_room_1080p.jpg) |

<!-- RC1 SCREENSHOTS (maintainer): add the RC1 shots here, same table layout, files in docs/screenshots/.
     Keep the three above. Suggested: a Lara's Shadow wall-run on a rock vein, the end sequence (Eitr / goo),
     a Beneath the Ashes dungeon with water. -->

## What it is

In 2009 Crystal Dynamics released two story chapters for *Tomb Raider: Underworld* on Xbox 360 only. **trudlcport**
brings them to the PC game:

- **Beneath the Ashes** (DLC 1): Lara returns to the ruins of Croft Manor and explores what lies beneath them.
- **Lara's Shadow** (DLC 2): you play Natla's doppelganger, with her own moves, shadow powers and combat.

It is a **converter**, not a download of game files. You give it the PC game you own and the Xbox 360 DLC you own; it
rebuilds the DLC for the PC **on your computer**. The release carries code, tables and patches only, no game data.

```mermaid
flowchart LR
    A["Your PC game<br>(Steam or GOG)"] --> C["trudlcport converter<br>runs on your PC"]
    B["Your Xbox 360 DLC<br>pack10 / pack11"] --> C
    C --> D["The DLC in the PC game<br>(loaded by ModLoader)"]
```

## What you get

The port aims at the DLC **as on the Xbox 360 with its title update**, not a rough approximation:

- **Both chapters, start to finish**, with their cutscenes, voice, music and end credits.
- **The doppelganger's title-update gameplay**: shadow powers, finishers, punch combos, knockback, thrall deaths,
  wall-runs on the rock veins with the title update's climbing camera.
- **The title update's additions**: the PDA for both chapters, the DLC loading screens and the title update's sound
  settings.
- **The look of the Xbox version**: shaders translated from the Xbox originals (the goo and Eitr of the final sequence,
  the grey flashback, water, cobwebs, grapple rings).
- **Fixes for the PC game itself** where the DLC needs them, for example starting on PCs with 32 or more CPU threads,
  and "Continue" after the final credits.

Each of these lives in a reproducible build chain and is checked against the Xbox originals; see
[Status](#status) for what has been played.

## Two layers: the port and the extras

When you install, you choose what you want:

| Layer | What it is | Default |
|---|---|---|
| **Port** | The DLC as on the Xbox 360 with the title update. This is the project. | always |
| **Extras** | Optional plugins on top of the port, each with its own switch. They patch the game in memory only: switching one off or removing it restores the plain port. | off, except the frame limiter |

### Extras

| Extra | What it does | Kind | Author | State |
|---|---|---|---|---|
| **Frame limiter** (TruQoL) | Caps the game at 60 fps, which its physics needs (see [Settings](#settings)). Turns itself off where it is not needed. | quality of life | LukasKurthRocks | on by default; the cap still needs a test on a PC that runs above 60 fps |
| **Flashlight shadows** (TruFlashShadow) | The real-time flashlight shadows of the Xbox 360 version, which the PC version lacks. | Xbox parity | Sevastopol2269 | played on GOG; Steam test pending |
| **Motion blur** (TruMotionBlur) | The Xbox 360 per-object motion blur, which the PC version lacks. | Xbox parity | andrearicci93 | in development |
| **Depth of field** (TruDoF) | The Xbox 360 depth-of-field blur, stronger than the PC one. | quality of life | andrearicci93 | checked offline; in-game test pending |
| **Skip intro** (TruSkipIntro) | Skips the start-up videos. | quality of life | andrearicci93 | checked offline; in-game test pending |
| **Ultrawide** (TruAspect) | Correct picture and field of view on 21:9 and wider screens. | enhancement | Sevastopol2269 | new version from its author pending |
| **Shadow resolution** (TruShadowHD) | Sharper shadows than either console or PC shipped with. Replaces TruShadowRes. | enhancement | Sevastopol2269 | pending |
| **Photo mode** (TruPhotoMode) | Freezes the game and frees the camera for screenshots. | enhancement | andrearicci93 | first in-game run on Steam; work in progress |
| **Xbox costume packs** | The outfits of the two Xbox 360 costume packs, built from your own `pack1` / `pack2`. A data extra, no plugin. | Xbox parity | andrearicci93 | converted and checked offline; not installable yet |

<!-- RC1 SCREENSHOTS (maintainer): optional row of extras shots here (flashlight shadows, photo mode, a costume). -->

Every extra is checked against the port's patched game, and the installer will not offer two extras that touch the
same code. Each one is pinned to an exact release of its author's own repository and
credited in the installer.

**Cheats are not part of this project.** Unlocks and similar switches live in their authors' own repositories.

## What you will need

- **Tomb Raider: Underworld for PC**: the Steam version (exe v1.1). The GOG version is supported but less tested.
- **Your own Xbox 360 DLC files**, from the DLC installed on your Xbox 360:
  - `pack10.000` (Beneath the Ashes) and `pack11.000` (Lara's Shadow);
  - `credits_DLC1.wmv` and `credits_DLC2.wmv` for the end credits;
  - optional, for the costume extra: `pack1.000` and `pack2.000` (the two Xbox 360 costume packs).
- **ffmpeg with the XMA decoder.** The converter decodes the Xbox audio with it; it is not shipped with the release.
  - Windows: `winget install Gyan.FFmpeg`, or a full build from [gyan.dev](https://www.gyan.dev/ffmpeg/builds/).
  - Linux: your distribution's `ffmpeg` package, or a static build from [BtbN](https://github.com/BtbN/FFmpeg-Builds/releases).
  - Check it: `ffmpeg -hide_banner -decoders` must list `xma1`.
- **Time.** The install converts everything on your PC, and re-encoding the audio takes most of it: from about
  30 minutes to 2 hours, depending on your CPU (28 minutes measured on a 10-core Apple M5; 4-8 core PCs are an
  estimate).

**Platforms.** Windows. Linux and the Steam Deck are a goal, with the same Python installer: a proposal is being
prepared.

## Install

The installer checks every input before it changes anything, keeps a backup of what it replaces, verifies every file
it writes and can undo the install. Its final form is still being decided, so **the step-by-step guide comes with the
release**.

## Settings

- **Keep the game at 60 fps.** Physics and camera are tied to the frame rate; above 60 fps, boxes, ragdolls and physics
  puzzles break. The frame-limiter extra does this for you; V-Sync on a 60 Hz display or your GPU driver's limiter work
  too.
- If your GPU driver refuses a shader ("A problem has occurred with your display driver"), use
  [DXVK](https://github.com/doitsujin/dxvk/releases): copy `x32\d3d9.dll` next to `tru.exe`.

More help: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Status

**RC1 is not released yet.** The last step is the converter itself: every file has to be made on your PC from your own
data, so that a release carries no game data at all ([#106](https://github.com/andrearicci93/trudlcport/issues/106)).
The earlier test kits were withdrawn for that reason. Progress towards RC1:
[#113](https://github.com/andrearicci93/trudlcport/issues/113).

How much of the release kit is still game data (measured offline):

- **23.25 %** with what is merged today: PC copies, meshes, animations and menu images are made on your PC.
- **In progress**: the audio ([#149](https://github.com/andrearicci93/trudlcport/pull/149)), then shaders and the
  remaining sections with a gate that refuses any unlisted game byte
  ([#151](https://github.com/andrearicci93/trudlcport/pull/151)), then the last bytes. The goal is zero.

Played on the Steam PC game:

- **Beneath the Ashes**: played from start to end credits on an earlier build; on the RC1 chain, checked in parts.
- **Lara's Shadow**: played from start to the end on the RC1 chain (December 2026).

Still open, all in Lara's Shadow:
- Part of the final cutscene's effects, fixed since then but not yet replayed.
- One machine-room effect that keeps glowing after the third switch.

The full list is in [docs/STATUS.md](docs/STATUS.md).

## Credits

trudlcport is made by **[andrearicci93](https://github.com/andrearicci93)** and
**[LukasKurthRocks](https://github.com/LukasKurthRocks)**, together with these contributors:

- **[LukasKurthRocks](https://github.com/LukasKurthRocks)**: the title update's combat, climbing and camera, many of the
  data rules, the converter's audio, mesh and language tools, and the frame limiter.
- **[Sevastopol2269](https://github.com/Sevastopol2269)**: flashlight shadows, ultrawide and shadow resolution.
- **[joeyxo-rgb](https://github.com/joeyxo-rgb)** and everyone who tested on their own PC and sent reports.
- The Tomb Raider modding community, for [ModLoader](https://github.com/TombRaiderModding/ModLoader) and the
  TR8 / cdcEngine format work.
- [Xenia](https://xenia.jp/), for the Xenos texture and shader documentation.
- [Steamless](https://github.com/atom0s/Steamless), [DXVK](https://github.com/doitsujin/dxvk),
  [ffmpeg](https://ffmpeg.org/) and RAD Video Tools, which the converter uses but does not redistribute.

## Contributing

Contributions are welcome. Start from [AGENTS.md](AGENTS.md): the rules, the workflow, and which layer a change belongs
to. How the port is built: [docs/BUILD_ORDER.md](docs/BUILD_ORDER.md) (data) and
[docs/EXE_PATCHES.md](docs/EXE_PATCHES.md) (exe). Engine and format knowledge: [docs/ENGINE.md](docs/ENGINE.md) and
[docs/FINDINGS.md](docs/FINDINGS.md). Extras: [#115](https://github.com/andrearicci93/trudlcport/pull/115).

## Legal

*Tomb Raider: Underworld* and its DLC belong to their respective owners. This is an unofficial, non-commercial fan
project for people who own both the PC game and the Xbox 360 DLC.

- **No game files are distributed**, neither in this repository nor in a release. The converter reads the files you
  own and writes the result on your PC.
- The repository holds code, documentation and tables the project made itself (checksums, offsets, conversion rules).
- The credits movies are made on your PC from your own `.wmv` files.
- Code is MIT-licensed (see [LICENSE](LICENSE)).
