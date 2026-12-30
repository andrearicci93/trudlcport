# Status

Release candidate RC2: data `B364_wavenumbers`, exe chain stage 62 `notify` (`074981bd0556ba1fc59d1fbfc68cb049`), build id
`fc5b4059`. 76 files differ from RC1 (`B334_menuquit`, stage 57, build id `e4a80f45`).

RC2 was updated on 2026-12-29, some hours after it came out. The first version was `B363_dutchtexts` (build id `8e51e86e`, the same
exe). 15 files of Lara's Shadow differ, for the sound of the pistols (#276).

The repository is one step ahead of RC2: its build plan makes the exe of stage 65 `shadowcam` (`96c66d2cae9450538407da10d0eacbe8`,
build id `4c7dcb99`, the same data).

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
| The pistols of the base game and of Beneath the Ashes sound right after Lara's Shadow; before, they fired with a sound of the doppelganger until a restart (#276) | in game to the base game; to Beneath the Ashes offline |
| When the sound system does not start, the game runs without sound | in game with the error set by hand (Proton); not seen with a real driver error or on Windows |
| The diagnostic loggers of the port are no longer called | in game, no visible change |

## New since RC2

Three changes for the doppelganger in Lara's Shadow, all in the exe (stages 63 to 65). Seen by LukasKurthRocks on a Steam Machine
(2026-12-30); the pistols and the camera also compared with the Xbox version. Not tested on Windows yet.

| What | Level |
|---|---|
| In a jump to a rock vein she reaches out with her hands | in game on one vein |
| Thralls shot dead with the shadow power burst, and the pistols do more damage while it runs | in game with viking thralls |
| The camera goes close to her when she aims with the shadow power | in game |

One more change is in the exe chain (stage 66 `lightorder`), but not in the build plan, which still makes stage 65. Seen by
LukasKurthRocks on a Steam Machine (Proton, 2026-12-30), not tested on Windows.

| What | Level |
|---|---|
| Throne room cutscene: the light on Natla's chair, on Natla and on the doppelganger no longer flickers | in game, colours compared with the Xbox version |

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
| Lara's Shadow, cutscene in the throne room | a flickering light on Natla's chair and on the doppelganger (reported on RC1). Four shadow lights reach them, the PC shaders take three, and another one is left out from frame to frame. Fixed in exe stage 66 `lightorder` (in game); the build plan still makes stage 65, which has the fault |
| Start of the game | now and then the sound system of the PC game does not start. RC1 crashed then, now the game runs without sound. Start it again to have sound |
| Everywhere | physics and camera depend on the frame rate (as in the PC game): keep it at 60 fps |

Found in the data, not seen as a fault in play on this build: the guillotine of DLC 1 (`dlc1_uo_guillotine`: pixel shaders 738 /
739 read `v0.w`, which vertex shader 211 does not write) and the texture layout of dungeon material 23211.

What each build changed: [CHANGELOG.md](../CHANGELOG.md). Open questions of the research: [INVESTIGATION.md](INVESTIGATION.md).
