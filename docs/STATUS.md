# Status

Release candidate RC1: data `B334_menuquit`, exe chain stage 57 `grenade` (`c1f8684555ab4ed9efdf9a43d92fb500`), build id
`e4a80f45`.

**In game** = played on this build. **Earlier** = played on an earlier state of the same data or exe, not again on this build.
**Offline** = checked by tools only.

The plays of 2026-12-24 were on `B333_startscene`. The only difference to this build is the ring menu script in `generalbank.drm`.

## Beneath the Ashes (DLC 1)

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
| Install on a Steam Deck OLED from a PC, both ways | 567 of 567 files right (SteamOS 3.9.8, 2026-12-25, `B333`). Not played there |
| Retail DVD | not supported |

## Known issues

| Where | What |
|---|---|
| Lara's Shadow, throne room cutscene ("Obey me now") | one piece is missing. Cause unknown |
| Lara's Shadow, machine room | a white glow stays inside a column after its switch was used. It does not block anything |
| Lara's Shadow, ceremony room | the extra goo effects are switched off, because they drew wrong shapes. The goo itself is there |
| Start of the game | rare crash when the sound system does not start (fault of the PC game). Start it again |
| Everywhere | physics and camera depend on the frame rate (as in the PC game): keep it at 60 fps |

Found in the data, not seen as a fault in play on this build: the guillotine of DLC 1 (`dlc1_uo_guillotine`: pixel shaders 738 /
739 read `v0.w`, which vertex shader 211 does not write) and the texture layout of dungeon material 23211.

What each build changed: [CHANGELOG.md](../CHANGELOG.md). Open questions of the research: [INVESTIGATION.md](INVESTIGATION.md).
