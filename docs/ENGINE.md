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

## 13. Enemies

### 13.5 Melee attack records

| Item | PC | Level |
|---|---|---|
| Layout | enemy data = `[DTP + 0xc8]` (magic `0xdaf00018`): byte `+0x18` tune count, `+0x1c` tune array, `+0x20` default tune; tune `+0x1c` = parent tune, tune `+0x80 .. +0xac` = meleeAttack1..12 (pointer to a melee record). Melee record = 0x21c bytes + s16 list (count u32 `+0x218`, entries from `+0x21c`) | offline |
| Follow-up link | the MeleeAttack update `0x665f10`: after the strike (state data `+0xa4` == 2, record `+0x146` <= 0) `0x65bc10` reads the link fields `+0x1c0` / `+0x1c4` (-> state Attack) and `+0x1c8` (-> MeleeAttack again with the linked record, `0x63d5c0`). The linked record's `+0x78` {u16 type, u16 anim} is played by `0x6276c0` -> `0x626f10`. In the data only `+0x1c8` is ever set | offline |
| Fault | a record that no tune slot references (reached only through `+0x1c8`) has no base twin at the same place, so the converter takes the learned type-7 table and writes u32 where the record has u16 pairs / bytes. With `+0x78` wrong (type 50 instead of 1) no animation runs, no end message 0x15 arrives and record `+0x136` = -1 has no time-out: the enemy freezes | offline (the freeze was seen in game) |
| Rule | every word of every reachable melee record gets, per field offset, the byte order of a type table derived from the base game Xbox / PC pairs: 22 pairs, 93 tune records, 12 652 words, 0 contradicting; the base link-only record (mayan_thrall) agrees in 136 / 136 words (`tools/melee_link_record_fix.py proof`). Where the table allows several orders, the tune records of the same file decide; still open -> left alone (UNJUDGED) | offline |
| DLC data | B281: 8 words wrong (4 in tune records, 4 in link-only records) in 3 thrall DRMs (`viking_thrall_dlc2_`, `yeti_thrall_dlc2_`, `yeti_thrall_armored_dlc2_`); `fix` changes only these words, `scan` then passes | offline |

## 14. Markup, maps

### 14.1 Sonar map collision mesh (`*_map.drm`)

| Item | PC | Level |
|---|---|---|
| File | every unit has a separate `<unit>_map.drm`, used only by the PDA sonar: type-13 sections - the map header (sentinel `0xbeebbeeb`) and one collision mesh per further section (`dlc_water_wheel_map` has two) | offline |
| Mesh layout | header 0x58 B, then vertices, faces, KD nodes. Header `+0x00 .. +0x2c` floats, `+0x30 / +0x34 / +0x38` pointers (relocations), `+0x3c` and the counts `+0x40 .. +0x50` 32-bit, `+0x54` {u16 vertexType, u16 height}; vertices float4 (type 1) or int16 x3 (type 0); faces 20 B {u32 i0, i1, i2, 4 bytes, 4 bytes} (16 B: the first four); KD nodes {f32, f32, u32, 4 bytes: u8 axis, u8 leaf face count, 2 bytes} | offline |
| Byte order | decided by the place of each word, not learned: floats / counts / indices s32, `+0x54` and int16 vertices s16, the 4-byte fields raw. Base game map pairs (Xbox title update / layers vs PC bigfile, mesh of the same size): 23 meshes with the same content, 295 077 nodes, 258 253 faces, 2 250 506 words follow the rule, 0 against (`tools/map_mesh_fix.py proof`); 16 more were re-baked on PC | offline |
| DLC data | type 13 has no typed converter, so the generic table got it wrong: in B270 / B281, 18 of 22 DLC maps are wrong - KD node bytes swapped as u32 (e.g. `dlc_yggdrasil_hall01_map`: 749 of 5 933 nodes; the walk at `0x46c566` reads `+0xd` as the leaf count, so an inner node points outside the array), or header `+0x54` / counts / face indices left raw so that the PC finds no mesh at all (16 maps, all small `dlc2_*` rooms among them). `map_mesh_fix.py fix` rewrites 740 611 words in those 18 files; `check` then passes 22 / 22 | offline |
| Effect | with the swapped KD nodes the PDA sonar hung (seen in game, our build, Steam); that the fixed maps remove the hang and show the missing meshes is not yet confirmed in game | hypothesis |

## 18. Sound

### 18.1 SoundPlex Wave leaves

| Item | PC | Level |
|---|---|---|
| Reader | the leaf handler `0x591220` reads the data of a Wave leaf (node type 2): `+0` u32 wave id, `+4` u8 FMOD priority, `+5` u8, `+6` u16; the id is looked up among the loaded wave sections (section type 6) by id. There is no relocation on `+0`, so a wrong id gives a silent leaf, not a crash | offline |
| Rule | PC `+0` = the PC wave id of the Xbox id (base wave map for base waves; DLC-new waves keep their Xbox id); 0 / 0xffffffff stay. PC `+4` = the Xbox word with the u16 half swapped (u8 u8 u16) | offline |
| Proof | base game DTP pairs (same size, same internal relocations): 750 pairs, 4 718 leaves, `+0` = mapped id in all (4 655 changed, 62 identity), `+4` u8u8u16 in all, 0 against; the same rule on the 4 leaves of trees embedded in anim event lists (`tools/soundplex_wave_id_fix.py proof [--embedded]`) | offline |
| DLC data | the learned type-7 table gave the wave id word the DTP-id class or no class: in B281 215 wave ids in 22 DLC 2 DRMs are wrong (156 converted as DTP ids, 59 not mapped). `fix` rewrites only these words; `scan` then exit 0 (1 930 leaf words ok) | offline |
| Effect | those leaves play no sound (doppelganger, goo rooms, machines, bridges); not yet confirmed in game | hypothesis |

## 19. Costumes

### 19.1 Doppelganger costume `dlc_doppel_costume_a`

| Item | PC | Level |
|---|---|---|
| Source | no Xbox DRM exists (pack20 lists the object, merged id 1031); the B270 file is the converted `doppelganger_casual.drm` with one recipe change: the object section (type 11) gets id 1031 instead of 857, and so does the object's own id word at data `+0x14`; header, dependency names, section list, flags / version / spec / relocations unchanged | offline |
| Audio | built before `wave_swap.py`, the clone keeps the 630 silence stubs of its source (B281: 1 784 silent wave sections in 5 DRMs - `doppelganger_casual` 630, `lara_doppelganger` 489, `player_tru_dlc2_extension` 1, `wp_dlc_handgun` 34, the clone 630). `wave_swap.py` fixes the first four (it finds no Xbox source for the clone); `tools/doppel_costume_clone.py build` after the swap gives 0 silent sections in all five | offline |
| Controls | the clone carries the DLC 2 player's state chart (DTP 20212). Two input transitions there use action 0 (the left-stick axes), dormant in DLC 2 but live in a DLC 1 unit: with the costume in DLC 1 the left stick fired the grapple. The tool sets these two action words to the values of the same transitions in the base player chart (`lara.drm` DTP 850): grapple held 0 -> 46, slot-4 item pressed 0 -> 62; `doppelganger_casual` itself is not touched | offline (the fault was seen in game; the fix is not yet seen in game) |

## 20. Player

### 20.1 GlobalInfo player object list (generalbank DTP 2)

| Item | PC | Level |
|---|---|---|
| List | GlobalInfo `[0xe7ee50]` = generalbank DTP 2 `+0xf0`; GlobalInfo `+4` -> {u16 count, u16 pad, `+4` pointer -> u16 object ids} = the player / costume objects | offline |
| Readers | `0x5c1820` requests a unit's intro objects and `0x5c1900` dumps them on unit unload (`STREAM_DumpObject` `0x5c16d0`), both except the ids in the list; `0x5d4166` rewrites intro records whose object is in the list to the current costume `[0xe7f1c8]`; `0x583441` index of the current costume, `0x6f0acd` next costume of the cycle, `0x5de62d` level init (intro flag 0x80 except for list ids) | offline |
| TU data | `TitleUpdate.000` generalbank: 29 ids = the 28 retail ids (objects 8..35) + 857 `doppelganger_casual` (the DLC 2 player), appended; retail, PC 1.1 and B281: the 28 | offline |
| Effect without 857 | the unit unload dumps the DLC 2 player object with the unit's intro objects; on a reload the player spawn returns 0 and the camera faults at `0x5ff851` (seen in game on our build before the fix; no crash on reload with it) | in game |
| Fix (data) | `tools/generalbank_tu_data_fix.py` rule `playerlist`: a new id block (PC ids + TU-only ids) at the end of DTP 2, the list pointer `+4` retargeted, count 29; the old block stays as unused bytes. Base proof: TU = retail + [857], PC base list = retail. B281: 1 id | offline |
| Exe alternative (upstream chain stage `keep`) | the call to `0x5c1760` at `0x5de3b5` (level init) goes to `0x1241600`: when `[0xe7f1c8]` is not 0 and not in the list (count <= 62), the list is copied to `0x1241e00`, the GlobalInfo list pointer is set to the copy and the id appended; when the id is already in the list nothing is written. With the data fix and costume 857 the stub finds 857 and changes nothing; it still appends a costume outside the TU list (for example 1031) | offline (disassembly of the B270 exe) |

## 21. Input

### 21.1 Input action map (generalbank PC DTP 47 / Xbox DTP 48)

| Item | PC | Level |
|---|---|---|
| Layout | {u32 binding count, u32 -> bindings, u32 source count, u32 -> sources}; binding = 4 bytes {action, set, source A, source B (0xff none)}; source = 0x18 bytes {u8, u8, u16 code, 5 x u32}. PC DTP 47: 167 bindings, 63 sources (PC-authored); Xbox DTP 48: 34 sources | offline |
| Readers | Lara's chart conditions 150 / 151 / 152 / 153 test bit 4 / not 4 / 0x10 / 0x20 of input action record `<value>` (`0x760b50` / `0x760bc0` / `0x760c40` / `0x760cb0`, the same code on the TU) | offline |
| TU data | TU DTP 48 = retail (139) + 6 bindings in set 17 (Lara): 141 <- source 32, 142 <- 3, 143 <- 2, 145 <- 33, 146 <- 2, 147 <- 3. The PC has none of them; the 4 sources have the TU descriptor on the PC and are the sources the PC binds to set 1 actions 22 / 12 / 11 / 21 | offline |
| Effect without them | records 142 / 143 / 147 (the DLC 2 chart's attack requests) and 141 / 145 (shadow power buttons) never see the pad | in game (our build: the states they lead to ran after the fix) |
| Fix (data) | rule `inputmap`: the TU-only bindings (TU minus retail, TU order) appended after the PC's last binding, sources moved up, pointer `+0xc` and count follow. B281: 6 bindings | offline |
| Exe alternative (upstream chain stage `loge`) | hook at `0x7820e0` (chart condition check): in doppelganger mode the state bits of set 1 actions 22 / 12 / 11 / 21 are copied into 141..147 (table `0x1240f60`), 141 also from the Shift key. With the data fix these records already read the same sources, in every mode as on the TU | offline (code read) / hypothesis (same bits) |

## How to keep this file current

- Add to the chapter the topic belongs to (or add the chapter); keep the current state, not the history of how it
  was found.
- Every row carries its level (in game / offline / hypothesis). Move a fact to `docs/FINDINGS.md` once it is verified;
  put open questions in `docs/INVESTIGATION.md`.
- Name the tool that reproduces a result; no game assets, no private paths, no personal names.
