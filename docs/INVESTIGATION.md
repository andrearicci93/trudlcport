# What still has to be investigated

Ordered roughly by value to a player. Every item lists the evidence so far, hypotheses, and the tools to start from. Rules that proved useful: no blind VM trials; read the code and build an offline oracle first; static gates before every test; never mix the two shader "regimes" (transplant vs direct translation) in one material.

## 1. dlc_dungeon looks "broken" on natural arrival (highest priority)
**Symptom:** reaching *dlc_dungeon* by playing (pillory → dungeon) gives a level that looks wrong/broken. The exact symptom was not described yet — **first ask the tester what is missing or wrong** (missing geometry? lighting? collision? objects?).
**Facts:** loading the same level via the F8 debug menu (`dungeon_direct_cal`) loads and stays alive; the natural path crashed with R6025 (fixed) and then `0x592218` (guarded). The difference is the set of DRMs resident when the level loads.
**Hypotheses**
* Another instance of the *texture lifetime* class: the engine keeps one global texture cache keyed by id with a per-DRM refcount, so a texture used by a material but contained only in a DRM that gets unloaded dangles. `work/crash/B84_r6025/tex_lifetime_check.py --types 5,9,10` checks this statically for scenarios `all_resident` and `only12`; `only12` still reports **84 unknown textures** (type 5) — look at those first.
* The same class for other resource types (shader libs, DTPs): extend the check beyond types 5/9/10.
* The SoundPlex null node (guarded) may be one symptom of a missing/unloaded DTP; read the guard counters (VA `0x83DF00`, magic `SPG1`: calls, hits, last_edi, last_type) after reaching the level.
* The dead-bit issue (item 6) can hide objects whose spawn is gated by a `uid ≥ 16352`.
**How:** capture the engine log (`tools/vm_logtail.ps1`) on a natural arrival and compare with a direct-load log; diff the list of loaded units/objects; `tools/vm_crash_watch.ps1` can take a full dump if something crashes.

## 2. Cobwebs (materials 20673, 20676, 23173, 23329, 20876)
**Facts:** webs use PC stock lit shader library 242 (8 slots) with additive blend (`material +0x38 = 5`, `SRCALPHA/ONE`); the Xbox shaders are libs 2199/2209/2094. Params were synthesised by `tools/web_cutout.py` (never validated against an oracle). In the fog-aware harness (`work/ws/giro6/web_calib.py`, `web_lever.py`) the PC output is ~2× brighter than Xbox for 23173/23329 (fixed with `c104.x` = 0.46/0.44) and ~1.0–1.4× *dimmer* for the other three. The user still sees them wrong.
**Pitfalls found:** `s15` in these shaders is the **fog lookup** (`texld (v4.w, c54.z), s15`), not only the light attenuation sampler — return 0 for the fog read in any harness, or the output collapses to the fog colour. Data is identical in every DRM (`work/ws/giro6/web_cmp.py`), so differences between levels come from lighting/fog context, not from the material.
**Unknowns:** which of the 8 PC slots / 2 Xbox variants the engine really selects; the real fog colour and ambient/irradiance per level; whether alpha (PC 0.35–0.81 of the Xbox flat alpha on strand pixels) is the real problem; whether the Xbox draws webs in a different pass/sort order (the `+0x40` bit pattern differs but is only a sort class).
**Next:** get a reference frame of the same room on the Xbox/Xenia and compare numerically; test one lever at a time in the VM (`c104.x`, `c100.w` alpha, `c98.x` opacity) on a single web material.

## 3. Reddish surfaces in dlc_caverns_hall
**Facts:** all 14 stock-PC-shader materials of the hall have MaterialParams identical to the Xbox (`work/ws/giro7/hall_params_audit.py`); surrogate-lib materials only show rule-driven record permutations; the simulation with a red ambient and strong lights gives PC−Xbox chroma differences ≤ 0.006; mean texels equal. Earlier, B41 had introduced red tints and 5–15× multipliers; B42/B83 removed the ≥ 2× ones.
**Hypotheses not yet tested:** per-level ambient/irradiance values fed by the engine (registers c70–c76, `g_Ambient` c15) come from level data we converted — check the light/irradiance DTPs of the hall; vertex colour channel order (BGRA vs RGBA) in converted meshes; texture format conversion details (DXT/DXN, sRGB); the not-simulated surrogate libs of the hall list (materials 21164/20345, 23211, 23198, 20167, 20548, 20265, 21084, 24275, 20211); materials in streamgroups visible from the hall (not audited).
**Next:** a reference screenshot of the same spot from the Xbox; then bisect by replacing one material's lib at a time.

## 4. Bridge collapse / Adrenaline trap
After `Cine_End` of `pdlc1_010_intro` the bridge should collapse (`ma_ei_breakable_k..t`, script 23175 in `dlc_level1_start`, `dlc_caverns`). The bridge exists but behaviour is unverified. Needs script decoding: Xbox script interpreter `FUN_82223398` vs PC `FUN_0057ce50` (same 133-case structure); see `work/ws/cancello/` for a worked example of tracing a script chain.

## 5. Sluice gate at the water wheel
Last analysis (15 Oct): the bar is `dlc1_uo_sewer_gate` (intro 9759), it lowers by itself ~7 s after load and consumes its `initial→locked` transition before the grapple; a link record between two joints is suspected. Status in current builds unknown — **re-test first**.

## 6. Dead bits (uid ≥ 16352)
The engine has 16352 bits for unique ids. DLC intro uids 29392, 29397, 29395, 29396, 26713 (Xbox ids + 20000) are outside. A remap to free uids 12241–12245 across intro + DTP + script words was built (layer L2 in `work/ws/giro6/layers.py`) but **dropped** because the uids also appear in map sections (type 13: `dlc_dungeon_map`, `dlc_pillory_map`, `dlc_dungeonhalla_map`, `dlc_dungeonhallb_map`) that the remap did not touch. A correct fix must remap those too (`work/ws/giro6/uid_refs_all.py` lists every reference).

## 7. SoundPlex null node (root cause)
`FUN_005920b0` walks SoundPlex nodes `{u32 type 0..13, ptr data}`; type 0 reads a float through `data`. Some node arrives with `data == NULL`. `work/ws/giro7/soundplex_null_audit.py` found no Xbox↔PC discrepancy in DTPs that exist on both sides, but DTPs with different size (848, 20327, 20558) and DRMs without an Xbox twin are unaudited. Find which DTP produces the null node (read `last_edi` from the counters, locate the owning DTP in memory).

## 8. Remaining lit-shader surrogates and the shader oracle
Libs 21118 / 20262 have no donor. 21164 (and 20345, the same grapple ring in `dlc1_ei_grapple_ceiling`) has one: the PC base ring material 16637 of `ar_ei_grapple_wall` (`docs/DATA_FIXES.md` D.owned.ring, `tools/rule_owned.py`). The direct-light path of the harness is unvalidated (direct light share < 50 % in 16/32 cases), so lit-material conclusions are weak. A better oracle (e.g. compare against a real Xbox/Xenia render of one lit surface under known lights) would unlock items 2 and 3.

## 9. Everything else
* DLC2 (*Lara's Shadow*, `pack11.000`): the converter handles generic parts, nothing was tested.
* F8 debug menu not working for the tester.
* Audio quality (IMA encoder) never re-judged after B43; A/B listening clips (original XMA vs converted) were produced by scripts that are not part of this repo.
* Water in the dungeon, stained-glass window noise, torch/axe visuals: listed as open in older notes, not re-checked.

## 10. Goo room: instant death on the eitr-tub ledges (found on GOG, Nov 2026)
**Symptom (in game, GOG, B270 data + B272/B273 + B274):** shimmying along the lip of the round eitr tubs in `dlc2_goo_room`, Lara dies instantly (full health, death sound) after a random number of steps; only on this ledge type. The tub top is closed (she cannot jump in).
**Facts (sampled, chart record of machine 0 + player tracker `+0xa64` / `+0xc94`):**
* PC, 4 deaths: at a ledge-piece end `450 -> 462/463 -> 522/523` (ledge-end jump left / right, sid 2005, parent 524 / 457), dead within 0.6 s, height unchanged.
* Xbox (Xenia, same tub, ~5 300 samples in 450 / 462 / 463): always `450 -> 463 -> 436` (keeps shimmying), never 522/523, no death.
* 522/523 need `{600,610,1}`: condition 610 = handler `0x763eb0` -> template `0x782ad0` on the detected markup `+0xa64 / +0xa68`. On PC `+0xa64` holds a type-1 ledge at those joints, **the same ledge record Lara hangs on (`+0xa64 == +0xc94`)**; on Xbox `+0xa64` stays empty.
* Ruled out: chart records 436-470 / 515-530 / 615-622 equal to the Xbox (only 457: remapped section id, as expected); goo-room collision equal to the Xbox (7 meshes, 10 491 faces, flags under the base game's PC byte rule, positions); B274 (dies without it too).
**Hypotheses:** the ledge-target search does not exclude the current ledge on PC because a field of the tub's ledge markup (owner / id / flags) was converted wrongly (same family as the B272 typelist fault); or record 457's remapped activity 1114 (t3 `0x48e -> 0x3c7`) on the jump branch. Possibly related to A19 (shadow "teleport" between ledges).
**Next:** dump the tub's type-1 markup records PC vs Xbox field by field; read the target search that fills `+0xa64` for the "same as current" test.

## 11. Water volumes: effect of the linked instance id in game
**Fact (offline):** 27 water volumes of both DLCs read linked id 0 because block `+0x10` was swapped as u32 (`docs/FINDINGS.md` "Water volumes", `docs/ENGINE.md` 11.1, `tools/watervolume_ids.py`).
**Hypothesis:** without the linked instance, `WATERVOLUME_Init` skips the surface parameters (flags 0x4 / 0x8), so those water / goo surfaces differ from the Xbox. Not seen in game yet.
**Explained (offline, Dec 2026):** the 3 "other" values (`dlc_watertunnel` 1, `dlc_yggdrasil_hall02` 2) are the Xbox id run through the Symbol id map; the same fault hits the UnderWaterRay records (unit DTP root `+0x160` count / `+0x164` array, first u16 = intro id of the instance the rays attach to, read through `INSTANCE_Find`) of all 10 DLC units that have them (`docs/FINDINGS.md` "Unit and water volume ids", `tools/unit_intro_id_fix.py`). `INSTANCE_Find` (`0x5b3950`) looks the id up among the intro uids of the instances born; none of the DLC ray ids or water link ids (right or wrong) is such a uid, except the `dlc2_goo_room` link, so the fix is data parity with no visible change expected.
**Next:** compare the surfaces in game (or in Xenia) in `dlc_dungeon`, `dlc_water_wheel`, `dlc_yggdrasil_hall02`, `dlc2_goo_room` and `dlc_level2_start`.

## 12. Tool steps whose helper modules are not in the repository yet
**Fact (offline, `python -I tools/import_audit.py`, nothing executed):** `tools/converter_faults_fix.py` came in with the SoundPlex wave-id step, which only uses its `base_refs` / `pairs_by_position`. Its own steps load helper modules that have not been contributed yet:

| Caller | Needs |
|---|---|
| `converter_faults_fix` step `objevent`, `idword` | `obj_eventlist_fix` |
| step `animlist` | `animlist_check` |
| step `fxnode` | `fxnode_id_fix` |
| step `statevm` | `statevm_check` |
| step `chartid` | `statechart_corpus`, `state_actlist_fix`, `chart_idvalue_fix` |
| `proof`, `compare` (difference regions) | the modules above |
| `soundplex_sequence_fix scan --profile` | `objdata_texlist_check` |

These imports go through `_require()`: the tool stops with "X needs tools/Y.py, which is not in this repository yet" instead of a bare `ModuleNotFoundError`, and the audit lists them as OPTIONAL. The only remaining MISSING import is `minidump` in `tools/dump_info.py`, the PyPI package (`minidump.minidumpfile`), which is not in `requirements.txt`.
**Why it was missed:** the test runs of the wave-id step read cached base references from the contributor's checkout, so `base_refs()` never reached its import of `bigfile_extract` (now read through `archive.py`). A run that reuses cached inputs does not reach every import; the audit reads every import of every function instead.
**Next:** the helper modules come with the contributions of those steps; run the audit on every checkout before a PR (`AGENTS.md`).
**Update (Dec 2026):** the helper modules of the table are in the repository now (`tools/obj_eventlist_fix.py`, `animlist_check.py`, `fxnode_id_fix.py`, `statevm_check.py`, `statechart_corpus.py`, `state_actlist_fix.py`, `chart_idvalue_fix.py`, `objdata_texlist_check.py`, and what they import: `state_translist_fix.py`, `pe_callers.py`, `profile_last_source.py`). `tools/import_audit.py` lists 0 OPTIONAL imports; `converter_faults_fix.py proof` on the base pair (`lara.drm` Xbox / PC): all six steps PROVEN, exit 0 (offline). The `_require()` guards stay. Not run yet: `converter_faults_fix.py check` on B289.

## 13. Golden shotgun (DLC 1 reward 219)

* `ours.tu77bd80` (HUD icon, kind 5): tables that pick something by weapon kind without a compare (holster, model) were
  not searched for kind 5.
* B284: the fix tool `tools/uidebugtext_fix.py` was run on B281 only (B284 is not available to us); `scan` on B284 tells
  whether the 415 words are still there.
* How the Xbox offers the weapon: in the data read so far nothing gives it by code - the reward code sets the reward
  bit and counters only, script 23339 (the unlock screen) has no opener, and the weapon comes into the hand only by its
  name (loading-screen choice list, PDA). `docs/STATUS.md` says "unlocked after all treasures"; no matching rule was
  found. A source for that line would help.
* Loading screen: the check list in FINDINGS "Golden shotgun" applies only once the title-update version of
  generalbank script 6 is ported; its row word `+0xed20` = 6 is the TU value and was not tested in game.

## 14. Chunkdoll limit 8 (exe stage `combat`, B294)

* In game (fork build, Steam PC, Dec 2026), the limit itself: the compare byte 0x696fae (the compare this stage redirects)
  set at run time in the fork's exe, `dlc_yggdrasil_hall02`, 10 to 15 thralls killed at once: limit 8 -> 8 chunkdolls at
  once (about 9 s), limit 4 -> 4, a probe with 12 -> 12 (173 of 405 physics bodies); no crash, frame time with 12 not worse
  than with 4. What a creature over the limit shows instead was not traced.
* The B294 exe itself was started with the fork's data: main menu, DLC 2 mission start, mask 0x04 + `CMB1` at 0x1243000 and
  the jump at 0x696fa8 live, death reload as with B289. Open: a fight on the B294 exe with the mask A / B (0x04 / 0x00),
  test list in `work/ws/stage_combat/README.md`.

## 15. Finisher Y: states 1008 / 1015 (exe stage `fin1008`)

* Channel modes 2 / 3: the PC writers `0x438d00` / `0x438dc0` / `0x43e480` exist and other states use them (e.g.
  `0x75f470`), but the consumer that turns the channel into motion during state 1008 was not traced. Whether the leap
  lands on the target with stage 39 is an in-game question (test list in `work/ws/b293_finisher/README.md`).
* TU state 231 (`0x82464160`, code `0x824641a0`: a gameTracker handle at +0x1284 and the same busy test) is not ported.
  A later lever could port it and then drop slot 4 of record 1008 as the TU does (deviation D1).
* The state-1015 exit kill was never reached in the fork's 5 runs (the strike killed first); its effect in game is
  unknown.
* The TU enter's debug-print arguments read `[t+0x10]` / `[t+0x58]` even when t = 0 (a latent NULL read on the Xbox);
  not ported (the print is a `blr`).

## 16. Punch combo hit list, stage 40 `state1004` (B297)

* Played 2026-12-10 on a build with stages 38 + 39 + 40: combo X X X X chains, every punch hits, the dword 0x124300c goes
  up once per combo record. Open from the test list (`work/ws/stage_combat/README_state1004.md`): the A / B run with mask
  bit 6 clear (0x04: only the first punch should hit), the kick, a long fight with several thralls.
* Where the data set parameter 0x415 (keep the list) was not listed; other states or machines that reach record 1004 were
  not searched (machine 2 has its own table without slot 1 on the TU too).

## 17. Melee parts of stage 41 `combat2` (B298)

* Played 2026-12-10 on a build with stages 38 + 39 + 40 + 41: bits 3 - 5 set = thralls stay on their feet (no impulse 0x91),
  hits carry the attack force (msg+0x44 200 / +0x48 1); mask 0xc4 at run time = 0x91 on every punch, msg+0x44 0 / +0x48 0.
  Open: the exe part of bit 3 (splash main target) was not hit in a group yet; test list in
  `work/ws/stage_combat/README_combat2.md`.
* Which enemies carry the flag 0x400000 in `[[inst+0x10]]+4` was not listed here; the TU type-27 substitute record
  `[CM+0xc8]` is not ported.
## 18. DLC texts (text catalog, offline)

Evidence: `tools/text_catalog.py` on B290 (`docs/CATALOGS.md`, FINDINGS "DLC text ids").
* 96 of the 123 DLC text ids have no proven use in any converted DRM, among them the father's journal (5176, 5192..5200), the
  DLC 1 area names (5183..5191), the DLC 2 PDA hint pages and their texts (5220..5246, 5252..5278), the monologues
  and the DLC descriptions 5169 / 5170 / 5173 / 5177. No pack holds a generalbank; the title-update generalbank
  (its PDA) is the likely user (hypothesis, not checked: the title update was not read).
* `uitext` ids written through the Symbol map: what the player sees. Several affected Scripts share their id with a
  generalbank Script (72 chapter title, 3581); which copy the engine runs is open. The error screen and the
  objective / hint pop-ups are unit Scripts of their own; whether their text comes from the init word or is set at
  run time was not traced. A fix (text map for the `uitext` +0x5c word, both DLCs) would be one lever with its own
  gate: the `xbox_check` column of `uses.tsv` is that gate.
* The 84 fields of the DLC 2 Script 72 copies (PC 429..434) match neither the text map nor the Symbol map; their
  origin (a later fix step?) was not traced.
* DLC 1: the pack1 / pack2 table holds 58 quoted DLC 1 hint lines at Xbox 1316..1375 (and more below, e.g. 1297);
  pack10 left 1316..1354 empty and the title update uses these ids for DLC 2 texts. The only DLC 1 field into
  1316..1375 is 1374 (error screen countdown, the same text in pack1, pack10 and pack11).

## 19. Title-update loading screen (generalbank script 6 `uiloading`)
**Fact (offline):** every build ships the PC script 6 (pre-title-update, 66 900 B). The Xbox TU version (75 124 B) adds the
DLC branch: level number per DLC unit (101 / 102 / 103; the PC logs "Could not get current level num!"), the DLC story text
on the loading screen, the backgrounds `image\loading_bg_dlc1.raw` / `loading_bg_dlc2.raw` (in the DLC packs, never shipped:
no script on the PC asks for them) and the 101 / 102 / 103 broadcasts that start the DLC start cinematics. The port replaces
those broadcasts with three script workarounds (CINE_NOWAIT in 20068, the cine part of dlc2_start_fix in 20089, fix259 in
25699). The TU script also changes a few things on every base-game loading screen.
**State:** `tools/generalbank_dlc.py` exists but its script 6 conversion is broken (array counts and prototypes left
big-endian, Xbox virtual numbering, 68 calls to the wrong native, wrong text ids) and it starts from the PC base generalbank
(would drop #31 and other later fixes). Details: `work/ws/analysis_uiloading/REPORT.md`. A port that starts from a script 6
built by another tool is open as #78 (draft; its `verify` has not been run on a real install).
**Since:** B320 ports script 6. fix259 in 25699 is taken out again by B333 (`tools/start_scene_restore.py`): together with the message
103 the game crashed in `dlc2_ceremony_room` (**in game**). CINE_NOWAIT (20068) and the cine part of dlc2_start_fix (20089) are still in.
**Next:** decide whether to port it (fixed converter, built on the tree's generalbank, the two images, the three workarounds
reverted in the same build) and test it in game on a base-game load, the DLC 1 start and the DLC 2 start.

## 20. DLC 2 punch switch: the hit lands, then a crash in the primitive build
**Symptom:** with the #109 target-point word in `dlc2_uo_punch_switch` (DTP 25557 `+0x520`) Lara locks onto the switch
and the punch connects, then the game freezes and exits (**in game**, three runs, the third on the chain exe).
**Facts (offline, three identical dumps):** `c0000005` at `005031ee` (`mov ecx,[eax+4]`, `eax = 1`), inside the
`cdc::PCNGAPrimitive` constructor (vtable `0x848f14`). The constructor stores its first argument at `[record+0x14]` and the
argument is the `[node+0x4c]` word of an effect node (`0x535cc0` copies `record+0x1c` to `node+0x4c`); the draw path
`0x546340 -> 0x53ef30 -> 0x502750 -> 0x503fa0 -> 0x503990 -> 0x502ff0` passes it straight through. `0x546340` draws the
node only when `[node+0x4c] != 0`, so `0` is the safe "no material" value; `1` is dereferenced. Detail and the
read-only dump checker: `work/ws/punch_switch/`.
**Root cause (offline, exact):** the word comes from the one record list still at the Xbox length in the installed
tree, `dlc_fx_bloom` DTP 26699 (4 records at `0xa0`, next block `0x130`, the list B278 left out; the switch's own DTP
24400 list is correct, one record with `+0x1c = 0`). Read at the PC stride, record 3 starts at `0x118` and its `+0x1c`
is the dword at `0x134`: `01 00 00 00`, byte for byte the value the dump dereferences. With the real 0x24 length all
four records have `+0x18..+0x23 = 0`. The fix already exists: B306_leftovers (#75, `tools/model_reclist_stride_fix.py`)
re-spaces the list to 0x28 and widens the section 1 064 -> 1 080 bytes; the test install predates it (`dlc_fx_bloom`
md5 `12bf3fff…` instead of `f89f1a9e…`). The dumps have no process heap, so the loaded record itself was not read.
**Verified in game (2026-12-14):** the crash is the pre-B306 bloom data, not the exe chain. The current chain output
(`rebuild.py catena` on `main` `7d06a81`, md5 `c2b13f5f…`, stage 52; `exe_patches.py check` says profile `b318`) crashes
on the same save and switch exactly as before: `c0000005` at `005031ee`, `eax = 1`, bytes `8b 48 04` (dump 02:05).
Replacing only `dlc_fx_bloom.drm` with the B306 output (`12bf3fff…` -> `f89f1a9e…`, from
`tools/model_reclist_stride_fix.py`, byte-equal to the md5 in the B306 commit), nothing else changed: same exe, same
save, no crash, the three machine-room switches punched. The final room holds two instances of the capsule /
adrenaline switch (`dlc2_uo_capsuleadren_switch` DTP 25840 `+0x51c`, the second target-point word of #109,
`71b4f0df…` -> `20a83397…`), which carried the same seg 1 / TYPE 0 word and needed it to be targetable at all; with it
both worked and DLC 2 was played to the credits. Stages 38..45 are not involved in this crash.
**Next:** RC1 (any kit) must ship B306 and #109 together: a B289 install crashes on this switch, and its final-room
switches cannot be targeted. Both are already merged in `main` (B306 with #75, #109 as `b618757`), so a build from
`main` carries both. The white glow inside the punched column (cause and fix: `tools/switch_glow_fix.py`, B338_switchglow: the stand-in shaders of
material 22844 do not know the colours the game fades the light with) is visible with the #109 word and is cosmetic
(another word of the switch file, not the bloom list). This test applied three files only (the bloom DRM and the two
switches); afterwards the remaining 8 DRMs of #109 and the other 2 of B306 were applied on the same install and every
one reproduced its step's md5 byte for byte, so B306 and #109 now match the repository on a real install.

## 21. Hair lighting parity (PC Phong vs Xbox anisotropic lobe, open)
**DLC files:** done with step B361_hair (lib 69 as lib 3757, FINDINGS "Fix for the DLC files"). The base game keeps
lib 56 and lib 502; whether it changes, too, is open.
**Facts (offline, Dec 2026):** base and DLC hair materials use PC shader lib 56 (Amanda base: lib 502; 2 vec4
`MaterialParams`, only `pow_pp`, no specular tint, anisotropic exponent or setup-texture shift) while the Xbox uses
lib 69 (Amanda: lib 450; 3 vec4, `log2`/`exp2` anisotropic lobe, reddish-brown tint, exponent, highlight strength,
setup-texture `s1` shift, and a soft diffuse light `(1 + N.L) / 2` vs `max(N.L, 0)` fixed in the shader, not in
`MaterialParams`). Textures, geometry, blend and alpha match. DLC conversion maps lib 69 -> 56 and its learned 3 -> 2 vec4
rule drops the Xbox tint, exponent and `s1` shift; `natla_thrall`'s `[1].z = 0.6` is kept as PC `[0].y`
(`(1,0.6,1,0.65),(1,0.5,0,0)`). Details and the read-only check:
`work/ws/hair_x360/REPORT.md`, `work/ws/hair_x360/hair_parity_check.py`, FINDINGS "Hair lighting: PC vs Xbox".
**In game (Dec 25, 2026, reported on #221):** start of Lara's Shadow, doppelganger at the same coordinates, camera
and FOV: PC RC1, PC with the DLC-only Xbox lib 69 hair shader, and Xbox in Xenia. Hair red/blue in three views: PC
1.24 / 1.28 / 1.44, PC + Xbox hair 2.21 / 2.64 / 2.50, Xbox 2.79 / 2.24 / 4.38. The grey PC sheen is gone and light
bands run across the strands as on the Xbox; the dark area above the hair tie is on both. Caveats: the Xbox frame is
darker in shadows overall (also on stone), so brightness is not compared; the inside of the hair tie is still orange
on PC and dark on Xbox. Steam Machine: 60 fps, GPU load within 1 %, no picture faults or crash; DLC 1 outfit changes
little and a base-game outfit is unchanged. Base-game mixed-source pairs (Dec 2026, owner PC captures plus internet
Xbox references) also show Xbox hair warmer / redder in all three; capture setups differ and these are illustrative
only. Still open: a same-capture base-game comparison, sun vs lamp lights, GOG, and the hair-tie interior.
**Open (port):** the DLC-only fix (lib 69 shader with 3 vec4 for the 12 DLC files / 27 material copies and the
`shader_role_check` 69 -> 56 error; VM matches Xbox in all 56 comparisons) is reported ready by LukasKurthRocks,
PR pending. Base-game scope (18 files reported) awaits the maintainer decision; if included, delivery is a ModLoader
DRM override or an exe/native shader substitution. Also `shader_role_check` still misses the 69 -> 56 hair pair in
the current tree: its measured distance is 0.0017 to 0.0023 (above `SAME = 0.001`), but `s1` changes the colour by
less than `REACH = 0.004`, the distance is below `FAR = 0.05`, and the missing slot [1] is in `KNOWN_SLOT`.

## 22. TruCinematics: scene state for gallery playback (snapshots 0.3)

**Facts (in game, Dec 2026):** TruCinematics 0.2 plays the gallery entries by loading the entry's scene through
the front-end new-game action 8 (old test redirect in mods\\generalbank.drm; entry 03 plays the L1_seatop scene's own
scripted cutscene). Entries that depend on story state showed the fresh new-game state: 040_med_ruin had the two
puzzle door lights unlit and the default outfit instead of the saved progress.

**0.3 snapshots (offline + in game 2026-12-29):** the plugin snapshots the engine save arena
(`SAVE_SaveGame(0)` -> `TruCinematics.states\<stream>.sav`) when a gallery cinstream starts in normal story
play (capture hook at `0x5b2460`, frame tick) and restores it at gallery launch (`SAVE_RestoreGame(1)`, then
the save-load path `0x7743c0`; the front-end movie/action loop bytes are stopped too). `040_med_ruin` is
snapshotted 1.5 s after its cutscene ends because the tomb gate's persistent open state (unit sticky bool and
terrain group) is written by the scene's cutscene-end handler (script 3507 f1), not before the cutscene. In
game entries 01–04 captured in story; gallery `02` with a snapshot plays and returns to the menu repeatedly;
`04` restores lights, outfit and the open tomb gate and returns to the menu.

**Fixed (0.3 render gate, offline + in game 2026-12-29):** the freshly loaded scene was visible as
controllable gameplay for 1–2 s while the stream loaded/armed. The state 1 frame handler's render/present call
(`call 0x5da1c0` at `0x5e000e`) is now skipped while a gallery launch waits, drawing a black cover frame
(`0x5cebc0(0)` + `0x5c5a30(1)`) instead, until the stream reaches state 4 and the cutscene object is armed
(`cine + 0xdd`); in game entries 02 and 04 then went from loading screen (27 / 28 hidden frames) into the
cutscene with no gameplay visible and returned to the menu; fresh-path entry 11 (`070_med_dive`) showed the
same flow.

**Fixed (0.3 session save protection, offline + in game 2026-12-29):** watching a gallery scene could trigger a
scene checkpoint: the checkpoint handler sets the autosave countdown `[0xe7ee5c]` and `SAVE_SaveGame(0)`
overwrites the checkpoint snapshot arena, then the countdown writes `Autosave.TRUSave`. The plugin now backs up
both save arenas and the arena misc word at gallery confirm, clears `[0xe7ee5c]` on entry and every active
frame, and restores the backed-up arenas/misc on cleanup. In game entry 1 (`010_pro_surprise`) returned to the
menu with `session: player save arenas restored` and the Autosave file hash/mtime unchanged.

**Fixed (0.3 scene cutscene suppression, offline + in game 2026-12-29):** rooms whose entry trigger starts
their own `Cinematic_Object.PlayCinematic` (Script 3523 f0, prototype `+0x2410` vtIndex 57, 41 code words) were
stopping the gallery stream and playing the room cutscene over it. The plugin now replaces that function's
first code word with a return while a gallery session is active. In game `045_med_kraken` (`L1_Kraken_Room`)
logged `scene PlayCinematic suppressed - gallery stream keeps playing`, stayed in stream state 4 until
`globalCine=0`, returned to the menu with no gameplay gap/restart, and left `Autosave.TRUSave` unchanged. The
signature is identical in all 11 extracted scene DRMs checked offline. `030_med_yacht`, `095_tha_powerup` and
`105_tha_powerdown` also play through the gallery stream and return to the menu. `105` exposed a second path:
`L2_maproom` still called the native cinematic stream starter (`0x4a4d49` -> `0x5b2460`) near the end and tried
to create `095_tha_powerup`; the stream-create hook now returns 0 for room stream creates during an active
session (only the plugin's own gallery create is allowed), which kept the gallery stream alive and returned to
the menu smoothly.

**Fixed (0.3 cutscene hazard/death guards, offline + in game 2026-12-30):** `210_mex_belt` (`l4_pool`) stayed
black after its first shot because the fresh-loaded scene's goo kill-volume put Lara straight into `DeathState`;
its per-frame handler `0x75aa50` called `0x52e8b0(10, 100, 90)` (fade to black over 90 frames, caller
`0x75aee3`) and played the death grunt, while health stayed 1600. The plugin now returns early from the
`DeathState` frame handler `0x75aa50`, player LP damage `0x6f4f70` and instant death `0x6f55a0` during an active
gallery session. In game `210_mex_belt` plays both shots to the menu with no death grunt. `230_val_intro` and
`275_hel_explosion` play properly; `195_mex_lords` plays properly.

**Fixed (0.3 opening-cell pre-stream, offline + in game 2026-12-30):** `190_mex_mayan`'s opening shot needed
`l4_ballcourt_group_underground` and `center_trail`, which a fresh spawn (`entrance`/`BC_to_entrance`) loads only
after playback starts. The plugin now feeds the first-frame actor position from the cinstream `.mul` (44-stream
table, converted with `Level + 0x80`) into the engine cell streaming call `0x5b8fc0` for 2.5 s while the player
stays at spawn (the hook substitutes the aligned position vector; teleporting the player was rejected because
it fired room scripts and broke `210`'s background). The override releases when the cutscene moves the player
over 1000 units. In game `190` shows the ramp/bridge from the first shot, and `190`/`210`/`230`/`275` all play
and return to the menu.

**Open:** entries with no captured snapshot still use the new-game default; state the engine save arena does
not contain (non-sticky script members, some scripted object states) may still differ on other entries. The
opening-cell preload adds 2.5 s of black cover per entry while the layers load.

## 23. TruCinematics: what the fresh gallery path skips besides the opening cell (offline, 2026-12-30)

The question is how a gallery entry can be story-accurate without a save snapshot. Offline reading of the unit
DRMs, the scene scripts and the exe shows three separate layers that the current fresh path (new-game action 8,
then direct stream create/activate) does not reproduce. Repro: `work/ws/cine/cine_env.py UNIT.drm ...`.

**Facts (offline):**
- **The unit environment block lists its cutscene names and extra units.** `Level + 0x70` points to the unit
  environment block. The cutscene count is at `+0x1dc`, and `+0x288` points to an array of name pointers. The
  engine's native cutscene stream request (`0x4a4d10`) reads exactly these: the request holds a cutscene index
  and a unit id, tests the index against `env + 0x1dc`, takes the name from `env[0x288][index]`, calls stream
  create `0x5b2460(name, unitId)` (the unit id is the second argument; the plugin passes 0) and `0x4adb50`
  activates the handle with `0x5b2520`. Examples: `l4_pool` (unit 20) names `[0] 210_mex_belt`,
  `[1] 198_mex_thralls`; `L1_kraken_entrance` (unit 38) names `[0] 040_med_ruin`; `l4_ballcourt` (unit 17) names
  `[0] 185_mex_calendar`, `[1] 190_mex_mayan`, `[2] 220_mex_exit`, `[3] 186_mex_calendar_mirror`.
- **The same block has a second list of extra unit names.** `+0x1d4` is a count and `+0x1d8` (also pointed to
  by `+0x284`) points to 16-byte records `{u16 flags, u16 id, u32, u32, char* unit}`. `l4_pool` has one record
  (`l4_ragnarok_room`), `L1_kraken_entrance` two (`l1_norse_hallway_a`, `l1_krakenstairs_a`) and `l4_ballcourt`
  three (`l4_templepath`, `l4_trailtube`, `l4_staircase_upper`). What the engine does with these records is not
  yet traced; the names are neighbouring units, so they are a candidate for the "stream the correct units /
  layers" part of a cutscene background.
- **Placed cutscene objects are script subclasses with per-cutscene hooks.** Every `cinematic_object` (object
  113) or `fx_cinematics` (object 133) intro carries its script id at intro `+0x7c`. The cutscene object
  scripts descend from `Cinematic_Object` (script 3523): a `unitref` member at `+0x04` (initialised as
  `{cutscene index, unit id}`) ties the object to one entry of the unit's environment-block cutscene list.
  Examples: `l4_pool` 14031 = (1, 20) = 198 and 14032 = (0, 20) = 210; `L1_kraken_entrance` 5321 = (0, 38) =
  040; `l4_ballcourt` 15531 = (1, 17) = 190 (intro 6389). Base 3523's message handler (`f10`) runs the
  Cine_Start / Cine_End sequence and calls the subclass overrides at vtIndex 58 (`f2` -> subclass `f0`, start
  hook) and vtIndex 60 (`f4` -> subclass `f1`, end hook). Those hooks contain the per-cutscene scene work: e.g.
  `14032 f1` logs `forcing checkpoint 90011` and changes several objects; `5321 f1` calls the unit script 5273
  `f3`/`f2`, restores sound groups/music and uses instance 748; `14032 f0` / `14031 f0` play music stingers.
- **The scene triggers set cutscene-local props before calling PlayCinematic.** `l4_pool` trigger volume 5566
  (script 14038 `f1`) resolves instances 5660, `ca_pu_thor_pillar` (5610), `ca_pu_thor_debris` (5609) and
  `co_belt` (5567), calls their scripts (`14173`, `14159`, `14158` `f0` -> `3592+0x90`; `3+0x19c` on the belt),
  then calls `PlayCinematic` (3523+0x2410) on `cinematic_object` 5548 (script 14032). Trigger 5623 (script
  14094) calls `PlayCinematic` on 5547 (script 14031). `L1_kraken_entrance` reveal object 702 (script 5322)
  calls it on 696 (script 5321). `l4_ballcourt` trigger plane 6410 (script 15545, string `ON CROSS the
  triggerplane_cine190 for cinematic`) calls `PlayCinematic` and then sets post-cutscene exit state. The
  current plugin never runs these trigger scripts (and suppresses `PlayCinematic` and room stream creation).
- **Prior story progress is not recreated by any of the cutscene code.** Goo lowered / kill volume off in
  `l4_pool`, the puzzle door lights and story costume in `L1_kraken_entrance` are state from gameplay before the
  cutscene (sticky variables, terrain groups, instance state, game block), kept in the save arena. The fresh
  action-8 load starts from new-game defaults; starting the cutscene (even through its own object/trigger) only
  addresses cutscene-local props and the hooks' end-state changes, not earlier puzzle progress.
- **Caveat on the 040 end-handler note above:** in `L1_kraken_entrance.drm`, script 3507 (super 3523) is also
  present, but its `+0x04` reference is not a unitref to unit 38 like 5321's; the earlier statement that 3507
  `f1` is 040's cutscene-end handler should be re-checked before it is relied on.

**Next one-lever experiment (proposed):** stop creating/activating the gallery stream directly for the fresh
path; instead, after the scene has loaded, start the cutscene through the scene's own `cinematic_object` for
the selected stream: look up the stream name in the loaded unit's environment-block cutscene list (index), find
the placed intro whose script's `+0x04` unitref has that (index, unit), and invoke its `PlayCinematic`
(`3523 f0`, vtIndex 57) through the engine's script call path, with the plugin only watching `globalCine` and
keeping the render gate/session cleanup. This replaces our `0x5b2460(name, 0)` + `0x5b2520` pair with the
scene's own object lifecycle (engine request `0x4a4d10` with the real unit id, Cine_Start/Cine_End hooks and
scene trigger effects if the trigger script is used). First offline check: resolve the instance's script object
and the `PlayCinematic` Function entry, and assert the `(stream name) -> (unit, env index, subclass script,
intro uid)` mapping for all 44 streams. First in-game check: `040_med_ruin` fresh (does the end hook change the
gate/terrain/goo-style state vs the snapshot?) and `210_mex_belt` (do the belt / Thor props get prepared?).
Expected boundary of this lever: it should fix the cutscene-object lifecycle and cutscene-local props, while
pre-existing story state (e.g. `l4_pool` goo lowered, `L1_kraken_entrance` lights/outfit) will still need a
small state synthesis step; measuring that split is the point of the experiment. A separate cheap lever for
the background side is to load the environment-block extra unit records and pass the real unit id to stream
create.

## 24. TruCinematics: fresh `040_med_ruin` scene start is unresolved (in game + offline, 2026-12-30/31)

This records negative results for starting `040_med_ruin` from the gallery **without a snapshot sidecar**, so
the same tests are not repeated. All in-game runs were on Steam 1.1, core exe stage 62 (`074981bd`), with the
test redirect in `mods\generalbank.drm`. The scene setup actions (early `5369`/`5370` and controller `5365`,
uid 752/753/748) ran before the cutscene in every run below; the failure is in the cutscene start/camera state.

**What was tested (in game):**
- **Starter `5322 f0` then direct `Cine_Start`:** the cutscene stream played and the screen was not black, but
  the camera stayed on the gameplay POV for the whole cutscene instead of the cutscene camera. The starter's
  `PlayCinematic` returned `state 0 -> 1` after ~2.35 s and invoked its internal calls.
- **Skip `5322`, call `PlayCinematic` directly on the cutscene object:** the screen was black from the start of
  the cutscene through its end; the stream reached state 4, played ~29 s and returned to the menu cleanly.
- **Skip `5322`, direct stream create/activate only:** same black screen, stream state 4 armed and clean
  return to the menu.
- **Run `5322 f0` with its `PlayCinematic` suppressed, then the direct stream fallback:** same black screen,
  stream created, armed and played to the end. This was meant to reproduce an earlier run whose log showed
  `5322` returning `state 0 -> 0` in 11 ms followed by a direct stream create that appeared to render. Running
  the same sequence in a fresh process was black.
- **Setup actions:** the gate probe `5362 f0` ran, but dumped `cdata` words were unchanged; a real light/torch
  visibility effect of the gate/setup actions is not proven.

**Facts (offline):**
- `5322 f0` (scene reveal object 702) is: line 0 guard on persistent globals `3586` (`+0x3c`, `+0x898`);
  line 1 fade-out `3579 f5`; line 2 a wait (`51 f7` / `op7e 0x14c9`) then `PlayCinematic` (`3523 f0` via
  proto `0x2410`) on cutscene object 696; line 3 stop/hide; line 4 another wait then `5392 entry 0x2e4`;
  line 5 return. `3523` calls fade-in `3579 f6` in the Cine_Start path (strings "post cine fadeOUT" /
  "post cine fadeIN").
- The suppressed-`PlayCinematic` variant still ran `3579 f5` and the `51 f7` wait before the suppressed call,
  so a missing fade-out or pre-call delay alone did not explain the black screen.
- At 16:37 the log showed `5322` returning `state 0 -> 0` in 11 ms then fallback direct stream create after an
  earlier same-process gallery attempt; the 00:07 fresh-process run of the same sequence was black.
  **Hypothesis:** the 16:37 visible render depended on state left over from the earlier same-process attempt,
  not on `5322`'s pre-call side effects.

**Open questions:**
- Which state does the working snapshot path restore that makes the cutscene camera/render work, and which
  part of it is set before a fresh `PlayCinematic` can take over (camera mode, cinematic flag, room stream
  active, cutscene object state)? Comparing the live engine/camera state of a snapshot-loaded entry against a
  fresh entry is the next offline-supported comparison; no fresh path is being attempted in game until then.
- Whether `5362 f0` / the setup actions actually change gate parts or lighting in the loaded scene.
- The earlier note about script 3507 as 040's cutscene-end handler still needs re-checking (see section 23).
