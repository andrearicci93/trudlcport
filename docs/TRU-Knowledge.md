# What we know about the game (plain words)

The same knowledge as `docs/ENGINE.md`, without addresses: what the game does and what that means for the DLC port.
Filled topic by topic like `docs/ENGINE.md`. Level of each line: **in game** (seen in a running game), **offline**
(proven by a tool, a data comparison or the code), **hypothesis** (not proven).

## Puzzle machines

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Command lists | A moving puzzle object (a machine with several parts) has a small list of commands; a switch sends one line of it, and each line tells each part which step to go to. Every number in that list is a plain 32-bit value, and the PC base game stores all of them turned round from the Xbox | offline | ENGINE 9.1 |
| DLC 2 machine column | In the converted machine column one command was turned round the wrong way, so after the third switch one of the three column parts got a step number it does not know and stayed one stage down; the column was never complete and what follows it (energy pillars, light rays, a yeti) never came. A fix tool turns these numbers round as the base game does - in B281 4 numbers in this one file | offline | ENGINE 9.1 |
| In game | With the fixed command list the column rose all the way, the room powered down when leaving it and DLC 2 could be played to the end (our build, same rule) | in game | ENGINE 9.1 |

## The game program (exe)

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Why the exe is patched | The PC game never received the Xbox title update. Rules the DLCs rely on that live in the program itself (new climbing types, new damage types, the doppelganger player) are missing and can only be added by changing bytes of the player's own exe | offline | EXE_PATCHES |
| Exe or data | A wrong value inside the program is fixed in the exe; a wrong value in a DLC file the game loads is fixed by the converter. Writing a corrected DLC value into memory while the game ran changed nothing | in game | EXE_PATCHES "What belongs here" |
| One list of every change | Every exe change of the B-numbered builds, stage by stage, is listed with its bytes, what it is for and how far it is tested; a tool checks any exe against the list; the known exes were rebuilt from the list byte for byte | offline | EXE_PATCHES |
| Ledge depth (B274) | The title update lets Lara grab a ledge above a slightly higher floor than PC 1.1 does. Without it she does not grab one DLC 2 goo-room ledge and falls into the goo; with it she grabs it | in game | EXE_PATCHES B274 |
| Rock-vein jumps (K13a) | DLC 2 adds new climbing types (rock veins). PC 1.1 does not know their jump settings, so a jump from a ledge aimed at the wrong place; with the title-update rule it aims at the vein | in game | EXE_PATCHES ours.k13a |
| Camera on a vein | While Lara hangs on a vein the title update switches the camera to a climbing mode; PC 1.1 keeps the normal mode | in game | EXE_PATCHES ours.tu5e7db0 |

## Water

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Water volumes, byte order | A water volume names the object it belongs to (for example the goo surface of a room) and carries a few switches; both are 16-bit values. The base game keeps them as 16-bit pairs in all 55 of its volumes. In the converted DLC data (B270 / B281) 27 of these names in 11 DLC areas were turned round as one 32-bit value, so the game reads "no object" there | offline | ENGINE 11.1 |
| What that changes | Without its object the volume skips the surface settings that only apply with one - the water or goo surface of those areas may look or behave differently from the Xbox | hypothesis | ENGINE 11.1, INVESTIGATION 11 |
| Water levels | Water surfaces are moved by script to the height of placed markers; an unknown marker leaves the level as it is | offline | ENGINE 11.1 |
| DLC 1 dungeon water | Only the sluice gate at the water wheel (second visit) sets the "water flowing" flag; with it the dungeon raises its water, without it the water stays low | offline | ENGINE 11.1 |
| Drowning | Land enemies in deep water die a drown death | offline | ENGINE 11.1 |

## Enemies

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Combo attacks | An enemy's close-combat attacks can chain: after one strike it may jump to a follow-up attack. Follow-ups that are only reached this way were converted the wrong way round | offline | ENGINE 13.5 |
| Freezing thralls | With such a broken follow-up the enemy starts an attack that never ends and stands frozen (seen in game). A fix tool sets these values as the base game does; in B281 8 values in the three DLC 2 thralls | offline | ENGINE 13.5 |

## Maps

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Sonar maps | Each area has its own map file with a simplified 3D shape of the rooms; only the PDA sonar uses it | offline | ENGINE 14.1 |
| Map byte order | In most DLC map files these shapes were converted the wrong way round: in some the search tree points outside itself (the sonar hung), in others the game does not find the shape at all. A fix tool rewrites them exactly as the base game stores its own maps | offline | ENGINE 14.1 |
| In game | The sonar hang was seen in game; that the fixed maps show every room without a hang is not yet confirmed | hypothesis | ENGINE 14.1 |

## Sound

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Which sound plays | A sound tree names the sound it plays by a number. A wrong number does not crash the game - the sound just stays silent | offline | ENGINE 18.1 |
| DLC 2 sound numbers | In the converted DLC 2 data 215 of these numbers were wrong (converted like other ids, or not converted at all), so these sounds stay silent: the doppelganger, the goo rooms, machines and bridges. A fix tool sets them as the base game does | offline | ENGINE 18.1 |
| In game | That the sounds are back is not yet confirmed in game | hypothesis | ENGINE 18.1 |

## Costumes

| Topic | What it means | Level | Detail |
|---|---|---|---|
| Doppelganger costume | The extra doppelganger costume has no Xbox file of its own; it is a copy of the doppelganger's normal file with a new object number. Copied before the audio was filled in, it stayed silent - copied afterwards, it has the real sounds | offline | ENGINE 19.1 |
| Costume controls in DLC 1 | The copy carries the DLC 2 player's controls; two of them listened to the left stick, so in DLC 1 the stick fired the grapple. The copy now takes these two from the normal Lara | offline | ENGINE 19.1 |

## Player

| Topic | What it means | Level | Detail |
|---|---|---|---|
| What the DLC 2 player loads | The DLC 2 player (the doppelganger) names a few objects that are loaded with it. Two of these numbers were not translated to the PC numbering, so it names a spear and a thor-bolt projectile instead of the camera shakes and the health pack object. A fix tool translates them as the base game does | offline | ENGINE 12.1 |
| Order of the player's moves | For each move state the game tries the possible next moves in a fixed order and takes the first that fits. In two states of the DLC 2 player two entries were swapped; these two can never fit at the same time, so the swap changes nothing - the fix only restores the Xbox order | offline | ENGINE 12.1 |
| Costume copy | The extra doppelganger costume is a copy of the DLC 2 player and has the same two faults; built again from the fixed file it has them fixed | offline | ENGINE 12.1, 19.1 |
| In game | What the two wrong object numbers change in game was not checked | hypothesis | ENGINE 12.1 |
