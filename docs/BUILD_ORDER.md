# Build order (from B270)

How the current builds are made, step by step. The chain is data, one file per step in `docs/data/chain/<build>.json`
(read by `tools/build_chain.py`): parent, exact commands, number of files changed. This page explains it; `docs/LINEAGE.md` covers the history up to B90.

## How a build is made

A baseline is a complete `mods/` tree plus `manifest.tsv` (relative path, size, md5, origin) and `BASELINE.md` (parent,
note, changed files). A new one is derived from its parent with `tools/baseline_derive.py --parent P --name N --note ...
relpath=file ...`: the parent's files with the listed files replaced. Baselines are never edited in place.

- **B270_acqua** is the root of this chain and the newest build with a published kit (`docs/data/B270_acqua.kit_manifest.json`).
  It is the result of B1..B270 (conversion, overlays, fixes); that history is not replayable as one script. The `origin`
  column of its `manifest.tsv` names the build that last changed each file.
- **B271..B306** each apply one step to the previous build (B271..B292, B295, B296, B300, B305, B306). They are checked
  offline (gates green); B290 was played, the changed files of B292, B295, B300 and B306 were played on their own, and
  B306 with the stage 46 exe was started and played briefly as a whole (2026-12-12). The numbers in between (B293, B294,
  B297..B299, B301..B304) are exe chain stages, which change no `mods/` file.
- **B307_ring** is the ring rule of #93 (`tools/rule_owned.py apply`, special command `RING`): the DLC 1 grapple ring
  materials of `dlc1_ei_grapple_wall` / `dlc1_ei_grapple_ceiling` become the PC base ring material 16637 with its
  ShaderLibs and textures. `rule_owned.py apply` writes only below `work/rebuild` (its output guard), so the step runs it
  in `<--repo>/work/rebuild/build_chain_B307_ring` and moves the two files into the tree; the PC base ring is read from
  the `pcbig` source of `tools/locals.py`. B308..B310 are exe chain stages (47 padshadow, 48 hit, 49 mission).
- **B311_modelpoint** needs B306_leftovers (#75) before it: on B289 alone it would also write the 4 water wheel words
  that B306 writes (the same file byte for byte). Its parent is B307_ring (the two steps change different files). The
  words were read in game in the fork's build (2026-12-12); the step's output was not played as a whole.
- **B312_gpda** follows B311_modelpoint (number provisional; it was first written on B306 and changes none of the files
  of B307..B311, so a data step merged before it only becomes its `parent`). It is the first step
  that **adds** a file: `g_pda.drm`, the PDA, ported from pack11 by `tools/gpda_port.py` (the trees up to B311 have none,
  the game loads the PC `g_pda` of `patch.000`). `tools/uidebugtext_fix.py` never plans `g_pda.drm`.
- **B316_look** follows B312_gpda here; B313..B315 are the exe stage 50, B314_fadeslots and B315_eitr (open), so the
  number is provisional. Its 6 files are none of B312's or B315's. With
  B314_fadeslots it shares the same 6 DRMs: it accepts the materials on 405 or on B314's copy 3606 and writes the same
  libraries either way, so the two can be merged in any order (then only the parent changes). On these 6 files B295 ..
  B311 change only the two doppelganger files (B300 jump flags); checked offline on the B289 kit and on those files at
  B311 state (no B311 baseline here); not played.
- **B315_eitr** follows B316_look (different files) and changes one file (`co_dlc2_goo.drm`) that no other step touches
  except the fade-slot step (B314, provisional): it accepts the refraction materials on 163 or on that step's copy 3603
  and writes the same libs after it (tested). B313 / B314 are the exe stage 50 and the fade slots, so the number is
  provisional. Checked offline (VM, lint, D3DX9, slot and form gates); the step's output was not played.
- **B319_camdtp** follows B315_eitr (different file; number provisional, B317 / B318 are the exe stages 51 / 52) appends the title
  update's camera settings of the doppelganger (DTP 21237 / 21238) and their records (DTP 22194) to `generalbank.drm`
  (`tools/generalbank_tu_data_fix.py fix --rules camera`; the rule is not in the default set, so the B284 step is
  unchanged). Nothing in the exe reads them before chain stage 52 `veincam`. Not replayed here (no B311 baseline on this
  PC): the rule ran on the B281 tree (3 sections appended, every other section byte-equal, re-scan 0) and its sections
  are byte-equal to those of the fork's installed generalbank.
- **B320_loadscreen** follows B319_camdtp (same file `generalbank.drm`, other sections; number provisional) ports the
  title update's loading-screen script 6 into the tree's generalbank (8:6 replaced, 8:20082 added) and adds the two DLC
  loading backgrounds (`image/loading_bg_dlc1.raw` / `_dlc2.raw` and their `_004` copies, new in the tree). Step 1 of
  `tools/generalbank_s6_port.py` runs the converter on the TU generalbank (generic store, minutes, about 16 GB of
  memory). Not replayed here (no B319 baseline on this PC): the step's commands ran on a B319-state generalbank, see the
  pull request for the numbers.
- The exe is built separately by its own chain (`work/ws/exe_chain`, `docs/EXE_PATCHES.md`); B271..B289 change only `mods/`.
  The B288 kit uses the B274 exe (stage 36 `tu616`, `eee91f78`), the B289 kit the B289 exe (stage 37 `tu77bd80`, `746e02d9`),
  the RC1 test build (B306) the B304 exe (stage 46 `climb`, `ff579bbe`).

## The chain

<!-- chain table: generated by tools/build_chain.py list --write-doc from docs/data/chain/; do not edit by hand -->
| # | Build | Parent | Files | Step |
|---|---|---|---|---|
| 1 | B271_cmp2c | B270_acqua | 55 | pixel shaders with 2 different constant registers in one instruction -> `mov` to a free temporary (`tools/win_diag/fix_ps.py`) |
| 2 | B272_typelist | B271 | 2 | u8 type lists of the mode filters, DTP 20212 (`work/ws/dlc2_tuport/data_fix/typelist_fix.py`) |
| 3 | B273_typelist2 | B272 | 2 | profile-level type list of modes 44/46/106/117 (`typelist_fix2.py`) |
| 4 | B275_tgflag | B273 | 1 | machine_room terrain group 14 flag (`work/ws/machine_room/tgflag_fix.py`) |
| 5 | B276_scriptclash | B275 | 16 | DLC 2 thrall base script renumbered (`work/ws/b276_scriptclash/scriptclash_fix.py`) |
| 6 | B277_lukas | B276 | 22 | 42 words from the community fork's rules (`work/ws/b277_lukas/b277_fix.py`) |
| 7 | B278_relayout | B277 | 6 | DLC 2 FX record tables, stride 0x24 -> 0x28 (`work/ws/b278_relayout/b278_fix.py`) |
| 8 | B279_unitcurve | B278 | 4 | u16[64] unit curves (`work/ws/b279_unitcurve/b279_fix.py`) |
| 9 | B280_markup | B279 | 3 | MarkUp record words (`work/ws/b280_markup/b280_fix.py`) |
| 10 | B281_natnull | B280 | 8 | achievement natives missing on PC (`work/ws/b281_natnull/b281_fix.py`) |
| 11 | B282_waterlink | B281 | 11 | `tools/watervolume_ids.py fix` (#14) |
| 12 | B283_lukasfix | B282 | 47 | `wave_swap`, SoundPlex wave ids, sonar map meshes, melee records, costume clone (#18 #19 #20 #22) |
| 13 | B284_lukasfix2 | B283 | 25 | uber, cast members, halfswap, markup poly, typed families, player chart, generalbank TU data, particle / light bytes, clone (#24-#32) |
| 14 | B285_lukasfix3 | B284 | 6 | event lists, thrall extension, chunkdoll owner, clone (#35 #36 #38) |
| 15 | B286_unitid | B285 | 12 | `tools/unit_intro_id_fix.py fix` as of #40 |
| 16 | B287_rays | B286 | 5 | the same tool with the UnderWaterRay rule (#42) |
| 17 | B288_pack11 | B287 | 9 | names in pack10 and pack11 taken from pack11 (`work/ws/pack_priority`, #43) |
| 18 | B289_uidebug | B288 | 24 | `tools/uidebugtext_fix.py fix`: 415 uidebugtext init words (#48) |
| 19 | B290_texcount | B289 | 1 | `tools/texlist_count_fix.py fix`: 1 texture-list group count (`dlc_fx_cine_thrall_death`) |
| 20 | B291_uitextid | B290 | 26 | `tools/uitext_id_fix.py fix`: 993 uitext text ids through the text map |
| 21 | B292_uiinit | B291 | 26 | `tools/ui_init_fix.py fix`: 2387 UI element init words in 31 DLC scripts (D.uiinit) |
| 22 | B295_rottarget | B292 | 16 | `tools/rottarget_fix.py fix`: 49 camera orientation records (`rotationtarget`) in 16 DLC scripts, flag bytes in Xbox order, 7 yaw targets (D.rottarget) |
| 23 | B296_tailoring | B295 | 1 | `tools/generalbank_tu_data_fix.py fix --rules tailoring`: generalbank script 104 resets the player tailoring to Medium at a DLC start (TU script 134 block) |
| 24 | B300_jumpflags | B296 | 2 | `tools/jump_flags_fix.py fix`: 34 jump record flag words `+0x2c` in `doppelganger_casual` and `dlc_doppel_costume_a` (D.jumpflags, #68) |
| 25 | B305_symplace | B300 | 12 | `tools/symbol_placeholder_fix.py fix`: 24 Symbol words (placeholders 42047 / 42048 -> 2108 / 2109) in the DLC 1 copies of script 72 (D.symplace) |
| 26 | B306_leftovers | B305 | 3 | `tools/model_reclist_stride_fix.py fix` (`dlc_fx_bloom` record list 0x24 -> 0x28), `tools/record_index_word_fix.py fix` (4 water wheel index words), `tools/soundplex_sequence_fix.py fix` (2 crushers Sequence words) |
| 27 | B307_ring | B306 | 2 | `RING` = `tools/rule_owned.py apply`: DLC 1 grapple ring materials 21164 / 21093 (`dlc1_ei_grapple_wall`) and 20345 / 20344 (`dlc1_ei_grapple_ceiling`) = the PC base ring material 16637 with its ShaderLibs 1704-1707 and textures (D.owned.ring, #93) |
| 28 | B311_modelpoint | B307 | 9 | `tools/model_point_words_fix.py fix`: 35 HInfo box / target point words of model DTPs (after B306_leftovers, which writes the 4 water wheel words of the same rule) |
| 29 | B312_gpda | B311 | 1 (new) | step `GPDA`: pack11 `g_pda.drm` converted (`work/ws/pack_priority/conv.py 11`), `tools/ui_init_fix.py fix`, `tools/gpda_port.py build` (30 gate lines, exit 1 = nothing written), all three with the pinned Symbol map (`docs/data/symbol_base_gpda.json` + `docs/data/symbol_twins.json`) (D.gpda) |
| 30 | B316_look | B312 | 6 | `tools/look_material_fix.py fix`: the full-screen look materials 24958 / 24356 of the DLC 2 doppelganger and thralls translated from the Xbox (new PS libraries 3610 / 3611, VS 3612 = 406 + vertex colour, 7 Xbox params of 24958) instead of the stand-in 405 (D.look; the black DLC 2 end scene flashback) |
| 31 | B315_eitr | B316 | 1 | `tools/eitr_shader_fix.py fix`: `co_dlc2_goo` Eitr surface 26298 and refraction 26639 / 26640 drawn with pixel shaders translated from the Xbox ones (2712 -> 3432, 2375 -> 3431) instead of the PC surrogates 1594 / 163 (D.eitr) |
| 32 | B319_camdtp | B315 | 1 | `tools/generalbank_tu_data_fix.py fix --rules camera`: generalbank DTP 21237 / 21238 / 22194 (the TU camera settings of the doppelganger and their records) appended (D.gbtu.camera); read by exe chain stage 52 `veincam` |
| 33 | B320_loadscreen | B319 | 5 (new) | `tools/generalbank_s6_port.py --rows 5` (pinned Symbol map `docs/data/symbol_base_gpda.json` + twins, and `docs/data/generalbank_s6_symbols.json`): TU generalbank script 6 converted and ported into the tree's generalbank (8:6 replaced, 8:20082 added; 5 checked words, start-list count 193), `tools/script_count_gate.py` against the TU, `tools/loadscreen_images.py`: `image/loading_bg_dlc1.raw` / `_dlc2.raw` from pack11 + `_004` copies (D.loadscreen) |
| 34 | B321_nodoppel | B320 | 1 | `REMOVE dlc_doppel_costume_a.drm`: the clone of the DLC 2 player leaves the tree, so the loading screen no longer offers it as an outfit (no Xbox package has the DRM; D.doppelcostume) |
| 35 | B322_pointer | B321 | 1 | `tools/script_mark_call.py fix`: generalbank script 6 shows the mouse pointer when the outfit menu opens and hides it at the fade-out again, as the PC script did before B320 (two calls in place of two pairs of line markers; D.pointer) |
| 36 | B325_recordwords | B322 | 24 | `tools/record_words_fix.py fix`: 432 words of known record kinds the other tools do not reach (54 sound numbers in DLC 2 rooms and treadmill blocks, unit lists, camera shake curves, intros, thrall records; table 25114 in 5 character files) (D.recwords) |
| 37 | B327_texnumbers | B325 | 6 | `tools/texture_number_fix.py fix`: textures 7915 -> 259 and 7916 -> 2224 with the PC game's content, in 6 DRMs; `co_dlc_lara_f` and `lara_doppelganger` hold the texture their material names (D.texnumbers) |
| 38 | B326_matlanes | B327 | 3 | `tools/material_lane_fix.py fix`: 32 material values of `dlc1_uo_sluice_gate` 21084 / 23198 and `dlc1_health_pack` 21016 in the right lanes (D.matlanes); `tools/stand_in_shader_fix.py fix`: `dlc_costume_j` 24275 with its translated Xbox pixel shader 2097 -> 3659 (D.standin) |
| 39 | B329_comparedwords | B326 | 19 | `tools/compared_words_fix.py fix`: 64 single words in 19 DRMs, found by comparing two conversions, each decided by the base game: 15 of the DLC 2 player's tables, 4 of a water wheel, its effect, a goo column and the runes, 14 UI path words of script 3581, 26 names of the type `stdscreenmgr`, 5 object numbers in script 24967 (D.comparedwords) |
| 40 | B333_startscene | B329 | 4 | `tools/start_scene_restore.py fix`: script 25699 in 4 DLC 2 DRMs back to the Xbox code, 3 words each; the workaround fix259 crashed together with the title update's loading screen script of B320 (D.startscene) |
| 41 | B334_menuquit | B333 | 1 | `tools/menu_ring_quit.py fix`: generalbank script 7 (ring menu) has QUIT GAME on the free position at the bottom, in the main menu and in the pause menu, and DOWNLOADABLE CONTENT on slot 7 in both, as on the Xbox. The main menu had no QUIT GAME since B90 (D.menuquit) |
| 42 | B335_hintbox | B334 | 1 | `tools/hint_box_port.py fix`: generalbank script 9 becomes the title update's hint script (TU script 10) and script 21239 (`dlc2data`) is added: a hint of DLC 2 is a box with picture and text that waits for A, all other hints stay a line. Needs an exe with chain stage 7 `dlc2data` (D.hintbox) |
| 43 | B336_missionpanel | B335 | 1 | `tools/dlc_screen_panel.py build`: generalbank script 104 (DLC mission screen) gets the dark translucent box of the title update behind the picture, the text and the list, one data member with the values of TU script 134 (D.missionpanel) |
| 44 | B337_missiontext | B336 | 7 | `tools/mission_text_style.py fix`: generalbank script 104 (DLC mission screen) has the title update's text elements (a description breaks its lines itself, titles light blue), `locals.bin` 456 / 457 are the title update's texts in six languages; the hard line breaks and the lowered descriptions are out again (D.missiontext) |
| 45 | B338_switchglow | B337 | 2 | `tools/switch_glow_fix.py fix`: the light inside the DLC 2 switches (`dlc2_uo_punch_switch` 22844, `dlc2_uo_capsuleadren_switch` 26589) drawn with its Xbox pixel shaders (2476 -> 3670, 2473 -> 3671) and with vertex shader 3672 = 689 + the two colours that fade it, so it goes out after use (D.switchglow) |
| 46 | B339_camerashake | B338 | 1 (new) | `tools/camera_shake_add.py fix`: `camerashakes.drm` of the PC game with the 21st shake of pack11 (DTP 26087), which two movements of the DLC 2 player start (D.camerashake) |
| 47 | B340_dlc2streams | B339 | 2 (new) | `tools/dlc_streams_add.py fix`: the two DLC 2 streams script 26727 plays and no build had, from pack11: `dlc2_machine_room_second_bridge_reveal.mul` and `entering_hellheim(1).mul` (D.dlc2streams) |
| 48 | B341_machineroom | B340 | 3 | `tools/own_shader_fix.py fix .. machineroom`: machine room terrain 26622 and goo grinder / goo converter 25165 with their Xbox pixel shaders (2694 -> 3700, 2464 -> 3701) and the matching vertex shaders of the PC game (1595 -> 233, 71 -> 75) (D.ownshaders) |
| 49 | B342_thralls | B341 | 5 | `tools/own_shader_fix.py fix .. thralls`: helmet, armour and body of the viking and yeti thralls (2534 -> 3702) and the effect layers of thralls and doppelganger (2250 -> 3703, 2318 -> 3704, 2375 -> 3705, 2327 -> 3706) with their Xbox pixel shaders, fade slots included (D.ownshaders) |
| 50 | B343_doppelganger | B342 | 1 | `tools/own_shader_fix.py fix .. doppelganger`: face, skin, vest, trousers and equipment of the doppelganger, 13 materials of `doppelganger_casual`, with their Xbox pixel shaders (new libraries 3707 - 3720) instead of similar ones of the PC game; material 7069 -> 27007 (D.ownshaders) |
| 51 | B344_dlc2objects | B343 | 18 | `tools/own_shader_fix.py fix .. dlc2objects`: goo balls, goo columns, goo surfaces, falling rune blocks, extending bridges, runes of the ceremony room and the goo in the two switches with their Xbox pixel shaders (3721 - 3727) and vertex shaders 3730 - 3733 = 75 / 1911 of the PC game + what the Xbox ones do more (D.ownshaders) |
| 52 | B345_dlc1water | B344 | 17 | `tools/own_shader_fix.py fix .. dlc1water`: the water surfaces of DLC 1 and two surfaces of the DLC 2 treasure room with their Xbox pixel shaders (3740 - 3749) and vertex shaders 264 / 302 of the PC game or 3734 - 3738 = 302 / 164 + the waves of the Xbox (D.ownshaders) |
| 53 | B346_dlc1walls | B345 | 7 | `tools/own_shader_fix.py fix .. dlc1walls`: walls and floors of the dungeon halls, the pillory, the water wheel and the water tunnel and the dragon slider with their Xbox pixel shaders (3750 - 3756); 20773 and 23462 also with the right texture; material 21164 of the slider -> 27008 (D.ownshaders) |
| 54 | B349_shadowhud | B346 | 1 | `tools/shadow_meter_port.py fix`: generalbank script 37 becomes the title update's HUD script (TU script 38), with its class 213 (`larabase`, 74 functions) and the pictures 7899 and 7036; its class 21239 (`dlc2data`) is there since B335. The shadow meter of DLC 2 is red, white or orange to yellow as on the Xbox. Refuses a checkout without exe stage 59 `shadowbar`, with an older exe the meter is red all the time (D.shadowhud) |
| 55 | B361_hair | B349 | 12 | `tools/own_shader_fix.py fix .. hair`: hair of Lara in the six DLC costumes and two cutscene models, of the doppelganger and of the Natla thrall with the hair light of the Xbox (69 -> 3757) instead of PC 56; materials 2404, 2406, 7070 - 7072 and mesh 7067 as 27001 - 27006, because the base game has the same numbers (D.hairlight) |
| 56 | B362_hurdle | B361 | 7 | `tools/dlc2_player_chart_fix.py fix --rules conditions`: one condition of the player's state chart in the six DLC 1 outfits and `lara_doppelganger` as on the Xbox and in the base game ("is not 0" instead of "is 1"); with the wrong one the way from the ground to a hurdle could never be taken (D.playerchart.conditions) |
| 57 | B363_dutchtexts | B362 | 2 (new) | `tools/locals_dutch_slot.py fix`: the Dutch text table is `local/locals.bin_2048`, the name a Dutch game asks for, and `REMOVE`: `local/locals.bin_032`, the name of Japanese, leaves the tree; the bytes are the same (D.dutchtexts) |
| 58 | B364_wavenumbers | B363 | 15 | `tools/wave_number_clash_fix.py fix`: seven sounds of `doppelganger_casual` (701 - 707) and one of 14 DLC 2 files (10) had the number of another sound of the base game and get 5001 - 5008; after DLC 2 the pistols fired with a sound of the doppelganger until the game was started again (D.waveclash) |
<!-- end of the generated chain table -->

The table is generated from the step files: `python -I tools/build_chain.py list --write-doc` writes it, `list
--check-doc` exits 1 if it differs, `list` prints the same with the exact commands. A new step adds its own
`docs/data/chain/<build>.json` (keys in the docstring of `tools/build_chain.py`); its "parent" is the step it was built
on, so two open steps on the same parent are resolved by changing one `parent` line when the second one is merged.

## Checking and replaying

- `python -I tools/build_chain.py check`: for every step whose two baselines are present, the files that differ
  between the manifests are exactly the step's files (count and `BASELINE.md` list).
- `python -I tools/build_chain.py replay B271_cmp2c..B282_waterlink`: copies the parent's `mods/`, runs the commands of
  each step, and compares the result file by file with the last child's manifest (exit 0 = byte for byte). Needs a
  checkout with tool paths set (`scripts/set_root.sh`, or `--repo` pointing at one) and the inputs each tool reads
  (Xbox DLC packages; Xbox base layers for the proofs; PC `bigfile.000` for the costume clone, `--pc`).
- B286 has no replay of its own: the tool on `main` already has the B287 rule. Replay B287 from B286 instead.

Replay results (offline, Windows 11, 2026-12-08, tools of `main` at #43 with paths set by `work/ws/pr_watch/setup_wt_base.sh`):

| Replay | Result |
|---|---|
| B271_cmp2c..B282_waterlink (from B270) | 488 files = B282 |
| B283_lukasfix..B285_lukasfix3 (from B282) | 488 files = B285 |
| B287_rays (from B286) | 488 files = B287 |
| B288_pack11 (from B287; fresh pack10 / pack11 conversions of the 9 names) | 488 files = B288 |
| B289_uidebug (from B288; tools of `main` at #49) | 488 files = B289 |
| B290_texcount (from B289; tools of `main` at #54 + this step) | 488 files = B290 |
| B291_uitextid (from B290; tools of #55 + this step, 2026-12-10) | 488 files = B291 |
| B307_ring (stand-in parent: the B289 kit's 289 files; expected = the kit with the two files of a direct `rule_owned.py apply` of 2026-12-12; replay 2026-12-13 on Windows 10, tools of `main` at #109 + this step) | 289 files = expected; `rule_owned.py check` FAIL before, PASS after |
| sanity: B275 with a step that does nothing | 1 file differs (`dlc2_machine_room.drm`), exit 1 |

## Hand-made files

None in the builds. Every changed file comes from a command of the chain; the release kit carries patches generated
from the baseline plus one file written by the port (`MD5.txt`).
