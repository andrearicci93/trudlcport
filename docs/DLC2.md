# DLC 2 *Lara's Shadow*: notes from a second port

The community fork converted DLC 2 (`pack11.000`) on its own in October 2026, before most of the B140+ work here was
public. This page keeps what that run found that is not yet in `docs/FINDINGS.md` / `docs/ENGINE.md`: how the title
update behaves on the Xbox, what the pack11 data holds, and the causes of the faults met on the way. Many of the faults
are solved here in another way; the causes are kept because the same patterns return in other files. Levels as in
`docs/ENGINE.md`: offline = read from the data / code, in game = seen (on the fork's build unless the line says Xbox).

## Xbox reference (title update 0.0.2.3, Xenia Canary)
* Holding LB or RB blurs and brightens the screen; the world runs at **0.3** and Lara at **1.2** of normal speed, and
  the shadow meter (the silhouette in the HUD) drains. With LB / RB + A Lara jumps to and climbs the rock veins; the
  meter drains while she hangs, she falls when it is empty, it refills (Xbox, in game).
* The power is exe code of the title update (`default.xexp`), not data: function-level diff of the Xbox exe without and
  with the title update (memory images from Xenia): 391 new functions (about 157 KB), 937 changed, partly by relinking
  (offline).
* The world / player time scales are an engine feature of the retail exe too; the PC exe has the same system with the
  script natives `gamebase` #23 / #24 (world / player time scale with ramp) (offline).
* First tutorial hint: "The shadow meter drains when LB or RB is held." The DLC menu description is locals index 457
  with five hard line breaks, as on DLC 1 (Xbox, in game).
* Xenia draws level geometry and cutscenes of this title with heavy hatching unless `render_target_path_d3d12 = "rov"`
  (or FSI on Vulkan) is set (xenia-canary game-compatibility #418); with ROV they render correctly, only slower (Xbox,
  in game).
* Outfits are chosen on the level start screen, not on the story transition from the prologue into the first level of
  a new game; see `docs/COSTUMES.md`.

## pack11 data
* `player_tru_dlc2_extension.drm`: 57 sections, 44 scripts, mostly copies of base classes (`gamebase`, cameras,
  sensors); new for DLC 2 only script 22498, DTPs 22496 / 22497 / 22499 / 22864, mesh 22500, object 858 (offline).
* `g_pda.drm` of pack11 against the DLC 1 one: 19 sections new or changed - script 26427 (DLC journal / objectives
  menu with the DLC 1 and DLC 2 levels, `pda_dlc2_bg_1280/960`), script 26428 (DLC 2 controls pages per language,
  `controls_dlc2_e/f/g/i/s/d`), textures 7491, 7563, 7582, 14 grown PDA scripts (revisit-level list and others).
  `uimeter` (script 204) is in the DLC 1 `g_pda` too (offline).
* A `g_pda` built from the DLC version replaces PDA scripts that the base game also uses. Merged into the PC `g_pda`
  with the converted DLC scripts as they come (Xbox vtables one slot short, Xbox init blocks and button glyphs), the
  DLC 2 level ran and a new base game crashed (in game, 2026-10-29). Test the base game (new game, load a save, PDA)
  after every change to a shared file.
* Mesh 22994 (pack11 record 156) has a vertex format the PC base game does not have (position, normal, blend indices,
  three UV sets, tangent, binormal), so it has no PC declaration hash. The PC hash ignores BLENDWEIGHT (4 pairs of
  formats that differ only by it share a hash); FNV-1 / 1a 64, MD5, SHA-1 and CRC32 over the semantic ids (with or
  without BLENDWEIGHT, sorted or not, with types / offsets) reproduce none of the 14 hashes (offline). Open whether the
  engine accepts an unknown hash.
* The waterfall at the DLC 2 start is material 24920 in `dlc_level2_start.drm`: the base eitr water-surface material on
  a vertical mesh, converted like the base (in game, found by painting candidate materials). A material fix or a
  marker test must change the **first loaded** copy of a material id; later copies of the same id are not used
  (in game).

## Causes met on the way (October 2026)
| Symptom | Cause | Level |
|---|---|---|
| Crash right after choosing *Lara's Shadow*, execution at address 2 | a script moved into `generalbank` (the title update's loading screen, script 6): external relocations name (section, offset), and only the section had been remapped; the offset points into the target script, whose PC layout differs (e.g. script 63: 7 083 -> 8 619 bytes) | in game |
| Same crash after the offsets were fixed | the converted base script must also match the PC class layout: vtable size and slot order (the PC has one inherited slot more at 31, so prototype vtIndex shifts) and the function name Symbols; and its member init values were converted per label, not per field type (u32 / u8 / u16 / UTF-16 fields and button glyph codes wrong). A full crash dump named the object that held the bad data | in game |
| Loading screen freezes | `image\loading_bg_dlc2.raw` was never installed (name missing from the name list) | in game |
| Intro at one frame per two seconds, looping sound | one cloth object of `co_dlc_lara` / `co_dlc_lara_f`: its pass count 4 stored as two s16 halves = 262 144 (learned type-7 table); about 1 s per call against 1 - 2 ms for the other six. Found by timing the calls per object, not by counts | in game |
| Crash one second after the intro | UI timeline target paths in script init data (`{u32 n, u16 *ids}` inline) are member name Symbols; they were left as Xbox numbers and the engine's path lookup handed a stack address to the timeline. The DLC 1 data of the B138 kit has the same words without a visible effect | in game |
| Empty hint box | string ids kept in high u16 halves of the new DLC scripts were mapped as Symbols. A breakpoint on `GetLocalString` (`+0x9a7a0`) logging the ids while the text is on screen finds them fastest | in game |
| Title of the DLC 2 loading screen invisible | the title record had the unmapped Xbox id 410 (= PC 432); with it fixed, forcing the element's boolean `+0x88` to 1 shows the title, so the switch that sets it is off | in game (debugger) |

## Rules that came out of it
* DLC support came with the Xbox title update, not with retail: when something DLC-specific is missing on PC, compare
  the title update's version of the `generalbank` script first (mission screen, loading screen with DLC background and
  intro trigger, golden shotgun, `dlc2data`) (offline).
* Pair unknown function names by call sites, not by position: look-alike natives with the same arguments get paired
  with the neighbour where the PC inserted functions (offline).
* A rule proven on DLC 1 can meet data DLC 1 does not have: a float rule that matched B138 on every DLC 1 change would
  have rewritten 16 105 words of the two DLC 2 doppelganger model DTPs. They are Lara-type character models (header
  `04c20453`, 16-bit arrays); measured against base `lara.drm` on PC the converter was right (96.1 % s16 against
  96.8 %). Treat a large count from a fix as a question (offline).
* Watch the save game: a broken streamgroup name made "Create new savegame" hang in DLC 1; test saving early in DLC 2
  (in game, DLC 1).
* A debugger attached with `cdb -p` keeps "kill on exit": when cdb ends, the game ends with it. End each cdb script with
  a hard stop (`qd` after N hits or on the expected event), or end the game normally first (in game).
