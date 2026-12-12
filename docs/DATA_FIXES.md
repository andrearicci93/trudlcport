# Data fixes (files the game loads) - catalogue

Every known fault in a file the game loads that the port has to correct, one row per fault family (a tool or one rule
of a tool): the site, the origin, the rule that fixes it and its test level. Detail per row in `docs/ENGINE.md`.

## What belongs here (and what does not)

A fault belongs in this catalogue when the wrong value lives in a **file the game loads**: a DLC DRM converted from the
Xbox originals (or data the Xbox title update has and the PC never received). The game takes those values from the
file at load time, so a patch of the exe or of the running game's memory does not fix them (writing the corrected goo
ring ledge word into the running game had no effect). Such a fault is a **conversion fault**: the fix is a **rule in a
tool / in the conversion** that builds the file correctly from the player's own Xbox originals, proven on the base game
(Eidos' own Xbox -> PC conversion). A DLC file is never shipped or patched as a file.

A fault in **code** or in a constant inside the executable does not belong here.

Rule of thumb: where the wrong value lives decides (loaded file -> here; exe code / constant -> not here); the origin
(conversion, TU data, upstream) is a separate column.

## Columns

| Column | Meaning |
|---|---|
| ID | `D.<name>` = one fault family; `D.<name>.<rule>` = one rule of a tool |
| Site | DRM / DTP / offset, or the record family the rule covers |
| Origin | `conversion` = the Xbox -> PC converter wrote a wrong word; `TU data` = data the Xbox title update has and the PC never received; `upstream` = a value the upstream build introduced |
| What | the fault and its effect |
| Rule / tool | the tool (and rule) that checks / fixes it; the base proof is named in the tool's docstring and in `docs/ENGINE.md` |
| Known since / Fixed since | date of the finding / the PR that brings the rule |
| Needed for | `DLC 1` / `DLC 2` / `DLCs` / `unknown` - where a wrong word was found, never guessed |
| Test level | `offline` (tool, data compare, code) / `tested in game <date> (place)` - the same levels as `docs/ENGINE.md` |

## Catalogue

| ID | Site | Origin | What | Rule / tool | Known since | Fixed since | Needed for | Test level |
|---|---|---|---|---|---|---|---|---|
| D.markuppoly | `dlc2_uo_gooconverter` DTP 22645 +0x938 (markup 2207 poly line, point 24 z) | conversion | ring z 3273.258 written as a u16 pair (-0.0): the upper goo ring ledge ends at the seam, the last piece slanted. Found in our conversion; B281 has the word right (0 wrong words), so the tool is a guard there | rule P1 (every poly-line word u32), `tools/markup_poly_fix.py` | 2026-11-30 | this PR | DLC 2 | tested in game 2026-12-01 (goo room, upper ring: climbed all the way round, our build) |
| D.halfswap | `yeti_thrall_dlc2_` DTP 24577, `yeti_thrall_armored_dlc2_` DTP 24890 (B281: 4 + 2 words; our conversion: 7 + 10) | conversion | f32 values (B281: 10.0, 90.0, 99.89, 199.78) written as u16 pairs while the same value is a u32 elsewhere in the DTP (read as almost 0); the goo ring word above has the same signature | rule VF, `tools/halfswap_value_fix.py` | 2026-12-01 | this PR | DLC 2 | tested in game 2026-12-01 (yeti thrall and armored yeti: attacks, turning, running normal; our build) - which records the words belong to is open |
| D.thrallext | `_extension` objects of the DLC 2 thralls (object data type `0x3d`: header, steps, hit records, pairs, regeneration list, move records they point at) | conversion | words typed by the learned table in the wrong byte order (B281: 195 + 33 move words in 3 DRMs), one anim id run through the object id remap (108 -> 124), owner id `+0x08` = Xbox + 5 (another object) | rules ext / ownerid / move, `tools/thrall_extension_fix.py` | 2026-11-07 | this PR | DLC 2 | offline |
| D.uberorder.R8 | `dlc2_uo_machine_column` DTP 25548 (object command table) | conversion | command value 2 written as a u16 pair (0x20000) and one record kept in Xbox order: one column part stays at its second stage after the third switch | rule R8, `tools/uber_record_order_fix.py` | 2026-11-30 | see separate PR (machine column: object command table) | DLC 2 | see that PR |
| D.castmember | DLC 2 machine room scripts (member access after a cast) | conversion | a member operand kept from the Xbox layout: crash after "Machine power turned off" | see separate PR (script cast member) | 2026-12-01 | see separate PR (script cast member) | DLC 2 | see that PR |
| D.meleelink | melee attack records reached only through a follow-up link (`+0x1c8`) | conversion | per-field byte order; a wrong `+0x78` freezes the enemy (B281: 8 words in 3 DLC 2 thralls) | `tools/melee_link_record_fix.py` | - | #22 | DLC 2 | offline (the freeze was seen in game) |
| D.chunkowner | chunkdoll object data `+0x08` (owner object id): `viking_thrall_chunkdoll_dlc2_` DTP 24559 `+0x108` | conversion | owner id = Xbox + 5: 932 (`yeti_thrall_dlc2_extension`) for 927 (`viking_thrall_dlc2_`), the value of the converter's symbol id map, not of the object id remap (B270 / B281: 1 word; the three other DLC chunkdolls are right) | rule owner, `tools/chunkdoll_owner_fix.py` | 2026-11-30 | this PR | DLC 2 | offline |
| D.waveid | SoundPlex Wave leaves `+0` / `+4` | conversion | wave id converted as a DTP id or not mapped: silent leaves (B281: 215 ids in 22 DLC 2 DRMs) | `tools/soundplex_wave_id_fix.py` | - | #20 | DLC 2 | offline |
| D.texcount | object texture list group counts (object data DTP `[+0x64]` / `[+0x68]`) | conversion (pack11 rebuild of B288) | count left in Xbox byte order: `0x52b360` walks past the section, crash `0x52b4a0` (B288 / B289: 1 word, `dlc_fx_cine_thrall_death` DTP 20369) | rule texcount, `tools/texlist_count_fix.py` | 2026-12-09 | this PR | DLCs (shared FX) | tested in game 2026-12-09 (crash before, none with the fix) |
| D.uitextid | text id of `uitext` script members / arguments / locals (depth-1 init node `+0x5c`): DLC 1 copies of the chapter title Script 72, title-update error screens, DLC 2 objective / hint revealed pop-ups, skip-cutscene prompt 3581, area list 26728, unlock screen 23339 | conversion | Xbox text id written through the Symbol map instead of the text map: another text, or an id past the table (B290: 993 fields in 26 unit DRMs; 110 fields of PC base copies left as the PC has them) | rule uitextid, `tools/uitext_id_fix.py` | 2026-12-10 | this PR | DLCs | offline (not seen in game; which of these screens the PC shows is not known) |
| D.uiinit | init blocks of UI element members (PC userTypes 301 `uitext` / 303 / 316 / 320 `uibitmap`) in DLC scripts: DLC 2 objective / hint notifiers (24482, 26535, 26556, ...), caption / title screen 26728, UI texts 3581, countdown screens of the title-update error screen (DLC 2 25657 / 25658 / 26635 / 26655 / ..., DLC 1 22899 ... 26179) | conversion | words classed per label, not per field: floats through the Symbol map (0.1 -> `0xcccd334f`, -1.0 -> `0x0000c160`), u32 fields and the colour `ff606060` as two u16, the PC-only field 0; the flags word of the colour timeline of 26728 (`+0x628`) as `00010000` turns its notify-at-end flag off: black screen after the treasure room cinematic of ceremony visit 2. B291: 2 387 words in 31 scripts of 24 unit DRMs (the text ids of these members are set by D.uitextid) | `tools/ui_init_fix.py` proof / scan / fix (rule per userType, tag and init path, proven on generalbank Xbox <-> PC), gate `tools/ui_text_init_scan.py` | 2026-11-09 | this PR | DLCs | tested in game: notifier banner visible (2026-11-10, our build); black screen gone with the four 26728 DRMs of this step (A / B, same save, B289 data) |
| D.rottarget | camera orientation records (`rotationtarget` script members, 0x1c-byte init record read by gamebase f54): DLC 1 intro end 23175, `dlc_dungeon` 23212; DLC 2 start 24707, ceremony room 25757 / 25724 / 26417 / 26809, goo machines 22893 / 22894, machine room 22892 / 22887 / 26527 - 26529, 22681, 22865 | conversion | the flag word `+0x18` (u8 yaw on, u8 pitch on, 2 padding bytes) swapped as one u32: the flags sit on the padding and f54 does nothing, the camera keeps a steep angle after a cutscene that moves Lara; 7 yaw targets also through the Symbol map (35.0 -> `0x000043ec`). B292: 49 records in 16 scripts of 16 unit DRMs, 56 words | `tools/rottarget_fix.py` proof / scan / fix (flags = the Xbox bytes, curves = the Xbox f32 swapped; layout checked on every Xbox record) | 2026-12-10 | this PR | DLCs | offline (the steep camera was seen in game, our build; the fixed records not yet) |
| D.eventlist | object event lists (object `+4`) and anim event lists (type-7 DTPs with a u32 0 head), record words | conversion | a record word in another byte order than the base game's class for its key; kind-1 sub `0x32` ids must stay one u32 (as u16 halves they faulted in `0x54df80`). B281: object lists 0 words (the sub `0x32` ids are right), anim lists 2 words in `doppelganger_casual` (kind-2 events of type 13 / 14) | `tools/object_event_lists_fix.py` (rules `eventlist`, `animfx`) | 2026-11-01 | this PR | DLC 2 | offline (the sub `0x32` fault was seen in game, our build) |
| D.mapmesh | sonar map collision meshes (`*_map.drm`, type 13) | conversion | KD nodes swapped as u32 / header and counts left raw: sonar hang, meshes not found (B281: 18 of 22 maps) | `tools/map_mesh_fix.py` | - | #19 | DLCs | offline (the hang was seen in game) |
| D.watervolume | water volume intro data `+0x10` (unit DRMs) | conversion | linked instance id swapped as u32: the PC reads id 0 (B270 / B281: 27 words in 11 DRMs) | `tools/watervolume_ids.py` | - | #14 | DLCs | offline |
| D.unitid.waterlink | water volume intro data `+0x10` (unit DRMs): `dlc_watertunnel` DTP 20192 `+0xe10`, `dlc_yggdrasil_hall02` DTP 23100 `+0x2580` / `+0x2640` | conversion | linked id run through the Symbol id map (idmap type 100) instead of kept as an intro id: 9443 -> 14597, 10622 -> 15556 (the 3 "other" values of `tools/watervolume_ids.py`) | rule waterlink, `tools/unit_intro_id_fix.py` | 2026-12-03 | this PR | DLCs | offline |
| D.unitid.unitid | unit DTP UnderWaterRay records (underwater light rays; count root `+0x160`, root `+0x164` -> records of 0x100 B, `+0` = {u16 intro id of the instance the rays attach to, u16 0}): 30 of the 33 records of the 10 DLC units that have them (B285) | conversion | intro id run through the Symbol id map (18 records, e.g. `dlc_dungeon` 9675 -> 12289) or swapped as a u32 so the u16 reads 0 (12 records, `dlc_dungeon` 3-14); base game: every record of a unit holds the same id (84 / 84). Neither value names an existing DLC instance (`INSTANCE_Find` returns NULL): no visible change expected, data parity | rule unitid, `tools/unit_intro_id_fix.py` | 2026-12-03 | #40 (record 0), this PR (records 1..n) | DLCs | offline |
| D.unitid.intro70 | intro word `+0x70`: `dlc2_goo_room` water volume (uid 11538), DTP 24993 `+0x4e10` | conversion | flag byte moved: Xbox `80 00 00 00`, PC `00 00 00 80`; the base game keeps this word raw (1 619 / 1 619) | rule intro70, `tools/unit_intro_id_fix.py` | 2026-12-03 | this PR | DLC 2 | offline |
| D.packprio | 9 names present in pack10 and pack11 (3 goo FX, `dlc_fx_cine_thrall_death`, `co_dlc_knight_thrall`, 4 `co_*`) | conversion | the pack10 copy was converted; the Xbox (both DLCs installed) loads the pack11 copy (archive priority pack11 > pack10) | `tools/convert_dlc.py` search order; rebuilt with `work/ws/pack_priority/` | 2026-12-03 | this PR | DLCs | offline |
| D.doppelcostume | `dlc_doppel_costume_a` (clone of `doppelganger_casual`) | conversion | clone built before the audio swap (silent), two input actions 0 of the DLC 2 chart fire the grapple in DLC 1 | `tools/doppel_costume_clone.py` | - | #18 | DLCs | offline |
| D.uidebug | init blocks of `uidebugtext` script members / arguments / locals (native type 8:91): the golden shotgun's unlock screen `dlc_dungeon` 23339 member 2, 45 countdown digits of the "title update missing" error screen in 24 unit DRMs | conversion | no base sample for the userType: flags, floats and colours converted as u16 halves with the first half Symbol-mapped (B281: 415 words in 46 members, 19 script ids); nothing visible on PC 1.1 (these screens are never opened there) | `script_learn.uidebug_words` (converter, new conversions); `tools/uidebugtext_fix.py` scan / fix (finished trees, same rule), base (A/B on the base pairs) | 2026-12-06 | this PR | DLCs | offline |
| D.symplace | the copy of generalbank script 72 in 12 DLC 1 DRMs (`dlc_caverns`, `dlc_caverns_hall`, `dlc_dispatcher`, `dlc_dungeon`, `dlc_dungeonhalla`, `dlc_dungeonhallb`, `dlc_level1_start`, `dlc_pillory`, `dlc_treasureroom`, `dlc_water_wheel`, `dlc_watertunnel`, `dlc1_health_pack`): prototype names `+0x6a40` / `+0x6a5c` | conversion (an older build of the B270 history) | Xbox Symbols 2047 / 2048 written as the collision placeholders 42047 / 42048 (40000 + Xbox), which name no PC Symbol; the base pair of script 72 (Xbox title update / PC patch) has PC 2108 / 2109 at the same offsets. B289: 24 words in 12 DRMs; the 14 DLC 2 scripts with these Symbols are right. No visible change expected: the resident script 72 of generalbank is the one the game uses (not re-checked for this step) | `tools/symbol_placeholder_fix.py` proof / scan / fix (RULE 2047 -> 2108, 2048 -> 2109; base vote over the generalbank script pairs, 0 contradicting) | 2026-11-30 | this PR | DLC 1 | offline |

"Known since" is given where the finding date is recorded; `-` = before this catalogue.

## Open (found, no rule yet)

| Site | What | State |
|---|---|---|
| integer words (not a plausible f32) held as a u16 pair while the same Xbox value is a u32 in the same section | many DLC type-7 words of this kind | no general rule: the base game holds the same small value both ways in one section thousands of times; only structure rules (such as R8 of `tools/uber_record_order_fix.py`) can decide |
| mesh sections (type 12) | a few f32-shaped words of the same kind | no base pairs for type 12 in the pair cache; not ruled |

## How to keep this file current

- One row per fault family; add the row in the PR that brings the rule. Keep the current state, not the history.
- Name the tool that reproduces the result; no game assets, no private paths, no personal names.
