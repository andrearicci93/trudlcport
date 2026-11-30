# Engine reference (how the game works)

Detailed reference of the engine behind the DLC port: addresses, structures, byte orders, rules. `docs/FINDINGS.md`
stays the compact list of verified facts and points here for the detail; open questions live in
`docs/INVESTIGATION.md`; `docs/TRU-Knowledge.md` says the same things in plain words.

Chapters are added as topics come; their numbers follow a fixed outline, so gaps in the numbering are expected.

## Conventions

| Item | Rule |
|---|---|
| Level of each claim | **in game** = seen in a running game (say which build); **offline** = proven by a tool, a data comparison (base-game Xbox / PC pairs) or the code; **hypothesis** = read from code or names, not proven. Same words as "Reporting" in `AGENTS.md` |
| PC executable | Steam `tru.exe` 1.1, unpacked, image base `0x400000` |
| PC addresses | absolute virtual addresses (e.g. `0x6ac720`); `[0xfadb58]` = the dword at `0xfadb58` |
| Xbox addresses | `0x82......` = Xbox title update image unless marked *retail* (disc executable) |
| Field offsets | `+0x2c` relative to the object named in the row; `[[a]+b]` = pointer chain |
| Game data | no assets extracted from the game in this file (see `AGENTS.md`); addresses, structures and rules only |

## 11. Triggers, trigger volumes, planes

### 11.1 Water volumes

| Item | PC | Level |
|---|---|---|
| Object and intro data | water volume = object 7, intro data type 11; `WATERVOLUME_ProcessIntroData` `0x6ac720` (retail `0x823bc838`) reads the block from intro data `+4` (after the type word 11) | offline |
| Block `+0x10` | {u16 0, u16 intro id of a linked instance}: `+0x12` u16 -> `INSTANCE_Find` -> volume `+0xb4` | offline |
| Block `+0x4c` | {u16 -> volume `+0xc0`, u16 flags -> volume `+0x7c`}: flag 0x2 ocean (set in every base-game ocean unit), 0x4 / 0x8 surface parameters, applied in `WATERVOLUME_Init` only when a linked instance exists | offline |
| Other block fields | `+0x34` f32 start depth offset (> 0: depth = bottom + value), `+0x48` f32 -> volume `+0x78` | offline |
| Byte order | `+0x10` and `+0x4c` are **u16 pairs**, not u32. Base game: 21 units, 55 volumes paired Xbox / PC by rounded position: `+0x10` = {0, id} on both sides 55 / 55 (id renumbered with the unit's intros); `+0x4c` keeps the u16 pair in 13 / 13 volumes where the two orders differ. Reader widths match (u16 reads at block `+0x12`, `+0x4c`, `+0x4e`) | offline |
| DLC data | B270 / B281: 30 volumes in 12 unit DRMs, 27 `+0x10` words in 11 DRMs swapped as u32 (DLC1 7 of 8, DLC2 20 of 22) -> the PC reads linked id 0; 3 more hold a value that is neither byte order of the Xbox word (`dlc_watertunnel` 1, `dlc_yggdrasil_hall02` 2). Check / fix: `tools/watervolume_ids.py` | offline |
| Effect of linked id 0 | the volume finds no linked instance, so the surface parameters `WATERVOLUME_Init` takes only with one are skipped | hypothesis |
| Bottom / top | from the markup box (`InitMarkupBox` retail `0x823bb170`); a depth below the bottom -> depth = top | offline |
| Water level by script | the level is moved by script: the water volume script's native function (`SetWaterDepthToMarkerZVal` by prototype order) looks the marker id up in the unit DTP marker intro list (root `+0x1c` count / `+0x20` records of 0x90 bytes, object 0xfffa) and posts the new level; an unknown id only prints "Problem" and changes nothing | offline |
| `dlc_dungeon` water | the dispatcher (script 20418) lowers the water while the sticky `WaterFlowing` is false and raises it otherwise; main room 9594 (script 20415) markers 9622 (low, z -12291) / 9621 (high, z -11126), sewer 9490 (script 20774) markers 9602 / 9623. `WaterFlowing` is set only by the sluice gate in `dlc_water_wheel` (second visit) | offline |
| Drowning | land enemies in deep water: `ENEMY_CheckThenDrown` (`IsUnderwater` against directionalDeath `+0x34`) -> message 0xab -> drown death | offline |

## 18. Sound

### 18.1 SoundPlex Wave leaves

| Item | PC | Level |
|---|---|---|
| Reader | the leaf handler `0x591220` reads the data of a Wave leaf (node type 2): `+0` u32 wave id, `+4` u8 FMOD priority, `+5` u8, `+6` u16; the id is looked up among the loaded wave sections (section type 6) by id. There is no relocation on `+0`, so a wrong id gives a silent leaf, not a crash | offline |
| Rule | PC `+0` = the PC wave id of the Xbox id (base wave map for base waves; DLC-new waves keep their Xbox id); 0 / 0xffffffff stay. PC `+4` = the Xbox word with the u16 half swapped (u8 u8 u16) | offline |
| Proof | base game DTP pairs (same size, same internal relocations): 750 pairs, 4 718 leaves, `+0` = mapped id in all (4 655 changed, 62 identity), `+4` u8u8u16 in all, 0 against; the same rule on the 4 leaves of trees embedded in anim event lists (`tools/soundplex_wave_id_fix.py proof [--embedded]`) | offline |
| DLC data | the learned type-7 table gave the wave id word the DTP-id class or no class: in B281 215 wave ids in 22 DLC 2 DRMs are wrong (156 converted as DTP ids, 59 not mapped). `fix` rewrites only these words; `scan` then exit 0 (1 930 leaf words ok) | offline |
| Effect | those leaves play no sound (doppelganger, goo rooms, machines, bridges); not yet confirmed in game | hypothesis |

## How to keep this file current

- Add to the chapter the topic belongs to (or add the chapter); keep the current state, not the history of how it
  was found.
- Every row carries its level (in game / offline / hypothesis). Move a fact to `docs/FINDINGS.md` once it is verified;
  put open questions in `docs/INVESTIGATION.md`.
- Name the tool that reproduces a result; no game assets, no private paths, no personal names.
