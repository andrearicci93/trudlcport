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
| D.eventlist | object event lists (object `+4`) and anim event lists (type-7 DTPs with a u32 0 head), record words | conversion | a record word in another byte order than the base game's class for its key; kind-1 sub `0x32` ids must stay one u32 (as u16 halves they faulted in `0x54df80`). B281: object lists 0 words (the sub `0x32` ids are right), anim lists 2 words in `doppelganger_casual` (kind-2 events of type 13 / 14) | `tools/object_event_lists_fix.py` (rules `eventlist`, `animfx`) | 2026-11-01 | this PR | DLC 2 | offline (the sub `0x32` fault was seen in game, our build) |
| D.mapmesh | sonar map collision meshes (`*_map.drm`, type 13) | conversion | KD nodes swapped as u32 / header and counts left raw: sonar hang, meshes not found (B281: 18 of 22 maps) | `tools/map_mesh_fix.py` | - | #19 | DLCs | offline (the hang was seen in game) |
| D.watervolume | water volume intro data `+0x10` (unit DRMs) | conversion | linked instance id swapped as u32: the PC reads id 0 (B270 / B281: 27 words in 11 DRMs) | `tools/watervolume_ids.py` | - | #14 | DLCs | offline |
| D.unitid.waterlink | water volume intro data `+0x10` (unit DRMs): `dlc_watertunnel` DTP 20192 `+0xe10`, `dlc_yggdrasil_hall02` DTP 23100 `+0x2580` / `+0x2640` | conversion | linked id run through the Symbol id map (idmap type 100) instead of kept as an intro id: 9443 -> 14597, 10622 -> 15556 (the 3 "other" values of `tools/watervolume_ids.py`) | rule waterlink, `tools/unit_intro_id_fix.py` | 2026-12-03 | this PR | DLCs | offline |
| D.unitid.unitid | unit DTP UnderWaterRay records (underwater light rays; count root `+0x160`, root `+0x164` -> records of 0x100 B, `+0` = {u16 intro id of the instance the rays attach to, u16 0}): 30 of the 33 records of the 10 DLC units that have them (B285) | conversion | intro id run through the Symbol id map (18 records, e.g. `dlc_dungeon` 9675 -> 12289) or swapped as a u32 so the u16 reads 0 (12 records, `dlc_dungeon` 3-14); base game: every record of a unit holds the same id (84 / 84). Neither value names an existing DLC instance (`INSTANCE_Find` returns NULL): no visible change expected, data parity | rule unitid, `tools/unit_intro_id_fix.py` | 2026-12-03 | #40 (record 0), this PR (records 1..n) | DLCs | offline |
| D.unitid.intro70 | intro word `+0x70`: `dlc2_goo_room` water volume (uid 11538), DTP 24993 `+0x4e10` | conversion | flag byte moved: Xbox `80 00 00 00`, PC `00 00 00 80`; the base game keeps this word raw (1 619 / 1 619) | rule intro70, `tools/unit_intro_id_fix.py` | 2026-12-03 | this PR | DLC 2 | offline |
| D.packprio | 9 names present in pack10 and pack11 (3 goo FX, `dlc_fx_cine_thrall_death`, `co_dlc_knight_thrall`, 4 `co_*`) | conversion | the pack10 copy was converted; the Xbox (both DLCs installed) loads the pack11 copy (archive priority pack11 > pack10) | `tools/convert_dlc.py` search order; rebuilt with `work/ws/pack_priority/` | 2026-12-03 | this PR | DLCs | offline |
| D.doppelcostume | `dlc_doppel_costume_a` (clone of `doppelganger_casual`) | conversion | clone built before the audio swap (silent), two input actions 0 of the DLC 2 chart fire the grapple in DLC 1 | `tools/doppel_costume_clone.py` | - | #18 | DLCs | offline |
| D.uidebug | init blocks of `uidebugtext` script members / arguments / locals (native type 8:91): the golden shotgun's unlock screen `dlc_dungeon` 23339 member 2, 45 countdown digits of the "title update missing" error screen in 24 unit DRMs | conversion | no base sample for the userType: flags, floats and colours converted as u16 halves with the first half Symbol-mapped (B281: 415 words in 46 members, 19 script ids); nothing visible on PC 1.1 (these screens are never opened there) | `script_learn.uidebug_words` (converter, new conversions); `tools/uidebugtext_fix.py` scan / fix (finished trees, same rule), base (A/B on the base pairs) | 2026-12-06 | this PR | DLCs | offline |
| D.reclist | record lists of DTPs (`+0x34` u16 count, `+0x38` pointer): `dlc_fx_bloom` DTP 26699 (4 records at `+0xa0`) | conversion | the Xbox record length 0x24 kept (PC 0x28): the PC reads every record from the second on shifted by 4 * k bytes; B278 re-spaced six such lists in place and left this one out because its section must grow. In B289 two records also hold three words as u32 instead of u16 u16 / u8 u8 u16 | `tools/model_reclist_stride_fix.py` proof / scan / fix (B278 record rule, section widened by 0x10, every later pointer moved; base: 27 lists, 806 / 806 records) | 2026-10-31 | this PR | DLC 2 | tested (loads, 2026-12-11) |
| D.indexword | descending record index word of 0x50-byte records ({u8 index, u8 0, u16}): `dlc1_uo_water_wheel` DTP 20790 `+0x804` / `+0x944` / `+0xa84` / `+0xbc4` | conversion | the four records with index 0x14 / 0x10 / 0x0c / 0x08 hold the u16 pair (`00 14 05 00`), the index byte reads 0; the other 35 records are right. Reader unknown | `tools/record_index_word_fix.py` proof / scan / fix (base: 77 DTP pairs, 848 / 848 words u8 u8 u16) | 2026-11-05 (`+0xbc4`), 2026-12-11 (the other three) | this PR | DLC 1 | tested (loads, 2026-12-11) |
| D.seqrepeat | SoundPlex Sequence node data `+0xc`: `dlc1_uo_crushers` DTP 20247 `+0x18c` / `+0x3bc` | conversion | word in u8 u8 u16 order instead of raw; the repeat byte the PC reads is right (6), only `+0xe` / `+0xf` differ | `tools/soundplex_sequence_fix.py` (merged without a build step; base 90 pairs, 0 against) | 2026-11-05 | this PR (build step) | DLC 1 | tested (loads, 2026-12-11) |

"Known since" is given where the finding date is recorded; `-` = before this catalogue.

## Open (found, no rule yet)

| Site | What | State |
|---|---|---|
| integer words (not a plausible f32) held as a u16 pair while the same Xbox value is a u32 in the same section | many DLC type-7 words of this kind | no general rule: the base game holds the same small value both ways in one section thousands of times; only structure rules (such as R8 of `tools/uber_record_order_fix.py`) can decide |
| mesh sections (type 12) | a few f32-shaped words of the same kind | no base pairs for type 12 in the pair cache; not ruled |

## How to keep this file current

- One row per fault family; add the row in the PR that brings the rule. Keep the current state, not the history.
- Name the tool that reproduces the result; no game assets, no private paths, no personal names.
