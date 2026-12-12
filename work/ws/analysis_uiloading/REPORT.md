# Porting the title-update `uiloading` script (generalbank script 6): offline analysis (Dec 2026)

Levels: **offline** = shown by the scripts here; **hypothesis** = not shown. Nothing run in game, nothing written to a baseline.

## Verdict
Not a clean change today. `tools/generalbank_dlc.py` runs, but the script 6 it writes is structurally broken and the file
drops later generalbank fixes. Every baseline B231-B288 ships the PC script 6 (66 900 B); the tool never entered a build.

## 1. generalbank_dlc.py today (output in `gbdlc_out/`, `gbdlc_rootfix/`)
- Starts from the PC base generalbank, not from the tree; replaces script 6 (66 900 -> 75 124 B, relocations 23 024 ->
  25 420 B) and appends TU script 20082 (196 B).
- Drops vs B288: DTP 2 player list and DTP 47 input bindings (#31), script 7 "DOWNLOADABLE CONTENT" menu patch, script 104
  dlc2_start_fix outfit string + 12 float words, DTP 36 (+688 B in B288) and script 72 (3 words, save-slot names).
- Converted script 6 is broken: 11 array count words still big-endian (members, sfi, 4 code arrays, 5 locals); 5 of 30
  prototypes with big-endian flag / vtIndex words; Xbox virtual numbering kept (52 vtable entries, own virtuals from 31;
  PC needs 53 and 32: PC uiscreen has 32 virtuals); 68 call sites to the wrong native (13 uigamedata calls keep the Xbox
  index, e.g. f33 -> f33 instead of f34, f91 -> f38 instead of f115; uimenu f31 -> f33 instead of f35; oracle = how 130
  base scripts call the same natives on Xbox and PC, e.g. 13/13 agree f33 -> f34); the 3 new text ids (TU 1285 / 1288 /
  1292) become 5032 / 1317 / 1321 instead of 5170 / 5173 / 5177 (B288 locals).
- Hypothesis: these defects explain the base-game crash (`gb1.dmp`) noted in `dlc_generic.py`.

## 2. What the TU changes beyond the DLC branch (vs Xbox retail: same 34 functions / 30 prototypes, +13 members)
f0 / f32 / f33: two bitmaps for menus with more than 5 entries; f2: popup-manager f8 call, a globalsref call, own vt3 call,
audio mute calls reordered; f3: TU-only uigamedata native #93(0) (no PC counterpart found; the tool replaces it with no-ops);
f5: `wp_dlc_gold_shotgun` in the start-of-level weapon menu; f6: one more unit-name check; f14: another render-image call;
f26: one costume text widget m479 -> m478. All of this runs on every base-game loading screen.

## 3. Interaction with the start-cinematic workarounds (all in B288)
- CINE_NOWAIT (DLC 1): script 20068 @0x250, `push 1; gotostate` after the "TU found" print.
- dlc2_start_fix cine part: script 20089 @0x364 / 0x3b0 / 0x3b4 (only the `dlc_level2_start` copy; `dlc_yggdrasil_hall01` copy untouched).
- fix259 variant b: script 25699 @0x9e0 / 0xa60 / 0xa64 in the 4 ceremony DRMs.
- The TU script 6 broadcasts on every DLC unit load: 101 to DLC 1 units ('playcine' for `dlc_level1_start`), 102 to DLC 2
  units, 103 to `dlc2_ceremony_room`. Receivers (20068 f2, 20089 f3, 25699 f1) have no state check (hypothesis: active in
  every state), so a workaround's early `gotostate 1` plus the TU message could start the cinematic twice.
- Revert all three cinematic workarounds with the port; keep the script 104 outfit change (unrelated).

## 4. What the TU selects per DLC unit (the PC lacks all of it)
Level number (DLC 1 -> 101, DLC 2 -> 102, ceremony room -> 103; today the PC logs "Could not get current level num!");
loading-screen story text (TU 1285 / 1288 / 1292) with its text animation; background `loading_bg_dlc1` (101) /
`loading_bg_dlc2` (102, 103); the 101 / 102 / 103 broadcasts. No per-unit music, save slot or outfit choice.

## 5. References missing on the PC side
The two images (`image\loading_bg_dlc1.raw`: pack10 / pack11; `loading_bg_dlc2.raw`: pack11), uigamedata #93, plus the
converter defects above. Present: the TU texts (5170 / 5173 / 5177), uipopupmgr (PC id 136), `wp_dlc_gold_shotgun`
(objectlist 884), script 20082 (no id clash).

## What a port needs
A corrected script converter for script 6 (counts, prototypes, +1 virtual shift with a 53-entry vtable, native indices from
the oracle, text ids), built on the tree's generalbank (keep #31 and the other later fixes), the 2 images, and the three
cinematic workarounds reverted in the same build.

## In-game test plan
- Base game: new game, load a save, start-of-level weapon menu with more than 5 weapons; no crash, mute/unmute right.
- DLC 1: `dlc_level1_start` shows `loading_bg_dlc1` + text; log "About to broadcast" / "Received message"; the cinematic
  plays exactly once; a DLC 1 unit change (level 101, no error); a checkpoint reload in the start unit.
- DLC 2: `dlc_level2_start` shows `loading_bg_dlc2`, `pdlc2_000_fight` once; hall01 (102: no crash, fade-in only); ceremony
  room (103: `pdlc2_030_pod` once).

Scripts and outputs: see this folder (`cmp_gb.py`, `diff6.py`, `opdiff6.py`, `natoracle.py`, `check_conv6.py`, `wa_state.py`,
`recv_scan.py`, ... and their `.txt`).
