# Build order (B270 -> B300)

How the current builds are made, step by step. The chain is data in `tools/build_chain.py` (`STEPS`): parent, exact
commands, number of files changed. This page explains it; `docs/LINEAGE.md` covers the history up to B90.

## How a build is made

A baseline is a complete `mods/` tree plus `manifest.tsv` (relative path, size, md5, origin) and `BASELINE.md` (parent,
note, changed files). A new one is derived from its parent with `tools/baseline_derive.py --parent P --name N --note ...
relpath=file ...`: the parent's files with the listed files replaced. Baselines are never edited in place.

- **B270_acqua** is the root of this chain and the newest build with a published kit (`docs/data/B270_acqua.kit_manifest.json`).
  It is the result of B1..B270 (conversion, overlays, fixes); that history is not replayable as one script. The `origin`
  column of its `manifest.tsv` names the build that last changed each file.
- **B271..B292** and **B295** each apply one step to the previous build. All of them are checked offline only (gates
  green), none was played as a whole yet. B293 and B294 are exe chain stages (#64, #65) and change no `mods/` file, so
  B295 follows B292 here.
- **B271..B289** and **B300** each apply one step to the previous build. All of them are checked offline (gates
  green), none was played as a whole yet; the two files of B300 were played on their own (2026-12-10, goo room). B290..B299 are taken by steps and exe stages of other open pull requests; B300
  follows B289 here and takes the last of them as its parent once they are merged.
- **B271..B289** each apply one step to the previous build. All of them are checked offline only (gates green), none
  was played as a whole yet.
- **B306_leftovers** follows B289 here (tested in game: the three files load); B290..B305 are taken by steps and exe stages of other open pull
  requests, so its parent becomes the last of them once they are merged (number to be agreed).
- The exe is built separately by its own chain (`work/ws/exe_chain`, `docs/EXE_PATCHES.md`); B271..B289 change only `mods/`.
  The B288 kit uses the B274 exe (stage 36 `tu616`, `eee91f78`), the B289 kit the B289 exe (stage 37 `tu77bd80`, `746e02d9`).

## The chain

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
| 21 | B292_uiinit | B291 | 24 | `tools/ui_init_fix.py fix`: 2387 UI element init words in 31 DLC scripts (D.uiinit) |
| 22 | B295_rottarget | B292 | 16 | `tools/rottarget_fix.py fix`: 49 camera orientation records (`rotationtarget`) in 16 DLC scripts, flag bytes in Xbox order, 7 yaw targets (D.rottarget) |
| 19 | B300_jumpflags | B289 | 2 | `tools/jump_flags_fix.py fix`: 34 jump record flag words `+0x2c` in `doppelganger_casual` and `dlc_doppel_costume_a` (D.jumpflags, #68) |
| 19 | B305_symplace | B289 | 12 | `tools/symbol_placeholder_fix.py fix`: 24 Symbol words (placeholders 42047 / 42048 -> 2108 / 2109) in the DLC 1 copies of script 72 (D.symplace) |
| 19 | B306_leftovers | B289 | 3 | `tools/model_reclist_stride_fix.py fix` (`dlc_fx_bloom` record list 0x24 -> 0x28), `tools/record_index_word_fix.py fix` (4 water wheel index words), `tools/soundplex_sequence_fix.py fix` (2 crushers Sequence words) |

`python -I tools/build_chain.py list` prints the same with the exact commands.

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
| sanity: B275 with a step that does nothing | 1 file differs (`dlc2_machine_room.drm`), exit 1 |

## Hand-made files

None in the builds. Every changed file comes from a command of the chain; the release kit carries patches generated
from the baseline plus one file written by the port (`MD5.txt`).
