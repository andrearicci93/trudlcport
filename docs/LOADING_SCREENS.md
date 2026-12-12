# DLC loading screens

Status: **draft**. The loader is in `tools/generalbank_tu_loadscreen.py`. The script it writes is taken from a
generalbank built by another project's tool (see "Source" below), and the loader has not been run on a real install yet.

## What the player sees

When a DLC level loads, the title-update game shows the DLC picture, a title ring ("BENEATH THE ASHES" for DLC 1,
"LARA'S SHADOW" for DLC 2) and a description. Without the title-update loading script the PC shows the Croft Manor
background with the base hints, and the DLC title is missing.

A second, smaller problem: six base-game loading backgrounds (Mediterranean among them) are black on PC.

## What is wrong (verified)

| Item | Level | Notes |
|---|---|---|
| PC `generalbank.drm` section 8:6 (the uiloading script) is the pre-title-update version | offline | the title update's 8:6 is larger and has a DLC branch (DLC unit to level 101 / 102, DLC texts, `image\loading_bg_dlc1.raw` / `loading_bg_dlc2.raw`) |
| Start-list count of 8:6 at `+0x11b20` is 182 on PC; the title update uses 193 | offline | 182 leaves six base-game backgrounds black |
| Pictures are missing from the PC mods folder | offline | they come from the player's own `pack10.000` / `pack11.000` |

## What the fix changes

Only section 8:6 changes, and section 8:20082 is added. Section 8:20082 is referenced by id from 8:6. Everything else
in generalbank stays byte for byte.

1. Replace 8:6 with the title-update script.
2. Append 8:20082.
3. Set the count at `+0x11b20` from 182 to 193.
4. Add the two pictures and their language aliases (`image\loading_bg_dlcN.raw_<bit>`, bits 001 EN, 002 FR, 004 DE, 008 IT, 016 ES, 032 for the sixth language).

## Tests

| Check | Level | Result |
|---|---|---|
| DLC 1 loading screen: picture, ring, description | in game | works (owner, GOG, Dec 11, 2026) |
| DLC 2 loading screen: picture, ring, description | in game | works (owner, GOG, Dec 11, 2026) |
| Base-game Mediterranean background after the count fix | in game | shown (owner, GOG, Dec 11, 2026) |
| Other base-game backgrounds after the count fix | offline only | not seen in game |
| Steam build | - | not tested |
| `tools/generalbank_tu_loadscreen.py` build and verify on a real install | - | **not yet run** |

The analysis of the title-update script and the defects of the older tool is in `docs/INVESTIGATION.md`, section 19.

## Source of the script

The 8:6 script is a port made by Lukas Kurth in a separate project (MIT licence), from the title-update data.
This repository's loader needs that project's generalbank build as its input (argument `FORK01`). Upstream does not
build that input yet. Deriving it inside this repository is an open question (see `docs/INVESTIGATION.md`, section 20).

## Loader usage

    python -I tools/generalbank_tu_loadscreen.py build BASE.drm FORK01.drm OUT.drm [--base-md5 HEX]
    python -I tools/generalbank_tu_loadscreen.py verify BASE.drm OUT.drm FORK01.drm

`build` refuses if the count at `+0x11b20` is not 182, if a dependency of 8:6 differs in the base, or if a section
other than 8:6 would change. `verify` re-reads the output and repeats these checks.

## Not part of this change

- The DLC 1 start cinematic may play twice (open question, see INVESTIGATION section 20).
- Whether the DLC 2 intro and the ceremony-room load work with the new script is not yet checked in game.
