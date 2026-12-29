# Status

Release candidate RC2: data `B363_dutchtexts`, exe chain stage 62 `notify` (`074981bd0556ba1fc59d1fbfc68cb049`), build id
`8e51e86e`. 66 files differ from RC1 (`B334_menuquit`, stage 57, build id `e4a80f45`).

The repository is one step ahead of RC2: its build plan makes `B364_wavenumbers` (build id `fc5b4059`, the same exe). 15 files of
Lara's Shadow differ, for the sound of the pistols (#276).

**In game** = seen in the game, on the state the line or its section names. **Earlier** = played on an earlier state of the same
data or exe. **Offline** = checked by tools only.

## New since RC1

"In game" in this table = seen by LukasKurthRocks on a Steam Machine or Steam Deck (2026-12-25 to 2026-12-27) with their own builds
of the same steps. andrearicci93 also played the changes on other PCs and found no fault (reported 2026-12-29): low obstacles,
water, walls and hair in Beneath the Ashes; goo, hair and face, switches, hints, mission screen, shadow meter and machine room in
Lara's Shadow. A play of RC2 from start to end is not recorded.

| What | Level |
|---|---|
| Hints of Lara's Shadow: a box with picture and text, the game waits for A | in game |
| DLC mission screen: dark box behind the text, titles and texts as on the Xbox | in game in German; the other five languages offline |
| Light inside the switches of Lara's Shadow goes out after use | in game |
| Camera shake of the doppelganger | in game when started by hand; not seen started by her movements |
| Two sounds of the machine room (second bridge, music) | offline; no fault reported in play |
| DLC materials with the shaders of the Xbox: machine room, thralls, doppelganger, objects of Lara's Shadow, water and walls of Beneath the Ashes. The goo fall at the start of Lara's Shadow is much brighter, as on the Xbox | in game in parts; the yeti, the falling rune blocks, the bridges and the treasure room offline |
| Hair of Lara, the doppelganger and the Natla thrall with the hair light of the Xbox, in the DLC files only | in game; not tried on a computer with weak graphics |
| Dutch game: the DLC texts are there. In RC1 their table has the name of another language and a Dutch game shows no DLC text | in game on the mission screen; other Dutch texts not looked at |
| Lara goes over low obstacles by herself in the six DLC 1 outfits (not possible in RC1) | in game with all six outfits |
| Shadow meter of Lara's Shadow in white, yellow to orange and red | in game |
| Camera at normal speed while the shadow power slows the world | in game |
| Corkscrews of the machine room stop when Lara stops | in game on one of seven |
| When the sound system does not start, the game runs without sound | in game with the error set by hand (Proton); not seen with a real driver error or on Windows |
| The diagnostic loggers of the port are no longer called | in game, no visible change |

## Beneath the Ashes (DLC 1)

This section and the next two were played on RC1 or shortly before it, and not again on RC2.

| What | Level |
|---|---|
| The first area | in game (Steam, 2026-12-24) |
| Sticky grenades with the golden shotgun on Lara's back | in game (2026-12-24) |
| Italian voices | in game (2026-12-24) |
| The whole chapter up to the end credits | earlier (Steam and GOG) |
| Lara's death in the water area, then loading | the fix was played on another exe; offline on this one |

## Lara's Shadow (DLC 2)

| What | Level |
|---|---|
| From the start to `dlc_yggdrasil_end`, with the doppelganger's moves and combat | in game (Steam, 2026-12-24) |
| Machine room to the end credits | earlier (Steam, 2026-12-13) |
| Yeti: speed of its attack | in game (2026-12-24) |
| Throne room cutscene ("Obey me now"): complete, the piece that was missing before is there | in game, confirmed by andrearicci93 (2026-12-26) |
| Final scene and end credits | in game by LukasKurthRocks (Steam Machine, Proton, his own build of the same data, final scene started directly) |

## Both

| What | Level |
|---|---|
| QUIT GAME at the bottom of the main menu and the pause menu | in game by LukasKurthRocks (Steam Machine, 2026-12-25) |
| Changing between the two chapters from the game, both ways | in game (2026-12-24) |
| Windows with native Direct3D 9 | in game |
| Linux / Steam Machine with Proton | in game |
| GOG | the installer makes the same `tru.exe` from it (offline); played earlier, not on this build |
| End credits made by the installer | in game by LukasKurthRocks: the start of both movies (Steam Machine, 2026-12-25). Offline: every frame right in the Bink library of ModLoader, which the game loads, and in the game's own |
| Install on a Steam Deck OLED from a PC, both ways | 567 of 567 files right (SteamOS 3.9.8, 2026-12-25, `B333`) |
| Both DLCs on a Steam Deck OLED | seven rooms loaded and measured with a test plugin, 59 to 60 fps at 1280x800 (SteamOS 3.9.8, Proton 11.0, 2026-12-26, release candidate 1). Not played by hand |
| Retail DVD | not supported |

## Known issues

| Where | What |
|---|---|
| Lara's Shadow, ceremony room | the extra goo effects are switched off, because they drew wrong shapes. The goo itself is there |
| Start of the game | now and then the sound system of the PC game does not start. RC1 crashed then, now the game runs without sound. Start it again to have sound |
| From Lara's Shadow to the base game or Beneath the Ashes without a restart | the pistols fire with a sound of the doppelganger (#276). RC1 and RC2: start the game again. Corrected after RC2 (`B364_wavenumbers`), in game from Lara's Shadow to the base game |
| Everywhere | physics and camera depend on the frame rate (as in the PC game): keep it at 60 fps |

Found in the data, not seen as a fault in play on this build: the guillotine of DLC 1 (`dlc1_uo_guillotine`: pixel shaders 738 /
739 read `v0.w`, which vertex shader 211 does not write) and the texture layout of dungeon material 23211.

What each build changed: [CHANGELOG.md](../CHANGELOG.md). Open questions of the research: [INVESTIGATION.md](INVESTIGATION.md).
