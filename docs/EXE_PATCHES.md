# Executable patches (`tru.exe`) - catalogue

Every known change to the PC executable that the port needs, applies or considers: the upstream exe chain (crash
guards, title-update (TU) code translated by upstream, upstream's own code), TU code we translate in place, and the
state of each one. One entry per patch, one or more sites per entry. Machine-readable twin (the source of truth for
the tool): `docs/data/exe_patches.json`. Tool: `tools/exe_patches.py` (`check` / `diff` / `list`, `--selftest`; it
only reads exes).

Addresses are PC virtual addresses (image base 0x400000; header bytes = 0x400000 + file offset) of the
Steamless-unpacked Steam `tru.exe` v1.1. TU / retail addresses are Xbox 360 (base 0x82000000). `tru+X` in older notes =
VA - 0x400000.

Words used here: **upstream** = this repository's exe chain (`work/ws/exe_chain/CATENA.md` and its `tools/chain.py`,
the B-numbered kits); **fork** = the tree this catalogue comes from, which plays the B138 kit exe plus the `ours_b138`
entries. References written as `fork ENGINE n`, `fork Knowledge n`, `fork DATA_FIXES Kn` or "fork workspace notes" in
the evidence column point to the fork's own notes; they are not in this repository and nothing here depends on them.

## Overview

TU code the PC exe never received is patched into the exe; DLC data are rebuilt by the converter (data rules, not
part of this catalogue).

47 entries (2026-12-10; `tools/exe_patches.py list` prints the counts):

| Needed for \ Origin | guard | TU | upstream | diag | all |
|---|---|---|---|---|---|
| base game | 2 | - | - | - | 2 |
| DLC 1 | 1 | 1 | - | - | 2 |
| DLC 2 | 10 | 25 | 3 | - | 38 |
| tool | - | - | - | 2 | 2 |
| unknown | 3 | - | - | - | 3 |
| all | 16 | 26 | 3 | 2 | 47 |

TU = 19 upstream translations + B274 + 6 own translations (`ours.*`). No entry is needed by both DLCs (`DLCs`) on the
evidence at hand.

## What belongs here (and what does not)

A fault belongs in this catalogue when it lives in **code** (or in constants inside the executable): the PC exe
never received the Xbox title update, so TU logic and TU constants are missing and can only be added by patching the
exe (in place or in a new section). Upstream crash guards and upstream code fixes are exe changes for the same reason.
The fix is a byte patch of the player's own Steam exe; this catalogue records every site with its original and
patched bytes, and `tools/exe_patches.py check` verifies any exe against them.

A fault in a **file the game loads** (DLC DRMs converted from the Xbox originals, TU data files) does not belong here,
even when the symptom looks the same in game: the game takes those values from the file at load time, so patching
memory or the exe does not fix them (2026-11-30: writing the corrected ledge word at run time had no effect). Those
faults are conversion faults; the fix is a rule in the converter pipeline that rebuilds the file correctly from the
player's Xbox originals; those rules come with the DLC data fixes, not with this catalogue. The DLC files themselves
are never shipped or patched as files.

Rule of thumb: where the wrong value lives decides the catalogue (exe code / constant -> here; loaded file -> data
fixes); the origin (TU, conversion, upstream) is a separate column.

## Reference executables

| Name | md5 | What | Catalogue profile |
|---|---|---|---|
| Steam v1.1 | `b36da327a320eab8b5c8464b27685840` | encrypted Steam exe (kept as `tru.exe.steam_original`) | - |
| Steamless | `56d1ce2dffa62f16354063da2df44d5a` | Steamless `--realign` output; input of every build | `steamless` (no entry patched) |
| build_exe.sh | `f47814ff116a4a33842bdb846bf97982` | upstream `scripts/build_exe.sh`: LAA + 3 guards | `build_exe_sh` |
| B138 | `5560abacbc6968cdc17871c3ec8ca21c` | upstream chain stage `reticle` (B117) = B138 kit exe = the exe the fork plays | `b138` |
| B270 | `2b7ee74c37394be208195efd0952cd5f` | upstream B269 / B270 exe (`tools/win_diag/fix_exe.py`, chain stage `cs2`) | `b270` |
| B274 | `eee91f786b7d198a51de2b2d7c7cddab` | upstream chain stage `tu616` (`work/ws/exe_chain/tools/chain.py`); not published as an exe | `b274` |
| B289 | `746e02d9da5cb2237d45f9ce26681fbd` | B274 + `ours.tu77bd80`: upstream chain stage `tu77bd80` (`work/ws/b289_hudicon/patch_tu77bd80.py`); the B289 kit exe | `b289` |
| B293 | `58129c149895a20e09cd371d8cdb1b1e` | B294 + `ours.fin1008`: upstream chain stage 39 `fin1008` (`work/ws/b293_finisher/patch_fin1008.py`; the same entry on B289 gave `97de9ef2`); not played | `b293` |
| ours | `6f795ed40271b3d91a45e654486b3de8` | B274 state, K13 as our in-place translation (`ours.k13a` / `ours.k13b`) + `ours.tu5e7db0` | `ours` |
| ours_b138 (first) | `2ce1444f1a2bded1b6a7ac5ced9b3e1e` | B138 + `B274` + `ours.k13a` + `ours.k13b` + `ours.tu5e7db0` (no upstream payload), 2026-12-01 | `ours_b138_0112` |
| ours_b138 | `a077a515b3d674faab281e8651a0d065` | the first ours_b138 + `ours.tu6fe790` (hook + cave in the `.text` zero tail, no new section); the exe the fork played on 2026-12-01 | `ours_b138` |
| B294 | `85e9e2cce9f189462c3549a4728f26ed` | B289 + `ours.combat`: chain stage 38 `combat` (`work/ws/stage_combat/patch_combat.py`); limit tested in game on the compare, exe started, not fought with | `b294` |
| B297 | `db5b55ed1c59cabb322bc3a5a607e5f1` | B294 + #64 `fin1008` (stage 39, `58129c14`) + `ours.state1004`: chain stage 40 `state1004` (`work/ws/stage_combat/patch_state1004.py`); played 2026-12-10 | `b297` |
| B298 | `1148411a7f5e0c3210b1e01b08bce30b` | B297 + `ours.combat2`: chain stage 41 `combat2` (`work/ws/stage_combat/patch_combat2.py`); played 2026-12-10 | `b298` |
| B299 | `c0730dfb0d935923576b699aead53b61` | B298 + `ours.difmedium`: chain stage 42 `difmedium` (`work/ws/stage_combat/patch_difmedium.py`); played 2026-12-10 | `b299` |
| B303 | `3c500b5fc9c73f88fb74c979f57bd7a5` | B299 + `ours.k2fix`: chain stage 43 `k2fix` (`work/ws/stage_k2fix/patch_k2fix.py`); not played as a chain exe | `stage43` |
| B301 | `2b8fe4493979c6b4d555f164d9a28eb7` | B303 + `ours.death`: chain stage 44 `death` (`work/ws/stage_combat/patch_death.py`); not played | `b301` |
| B302 | `9b92cf01635594c5a9c91c39fd57b61b` | B301 + `ours.melee`: chain stage 45 `melee` (`work/ws/stage_combat/patch_melee.py`); not played | `b302` |
| B304 | `ff579bbe84db3413b6e8e6a8b2b8bb48` | B302 + `ours.climb`: chain stage 46 `climb` (`work/ws/stage_climb/patch_climb.py`); not played | `b304` |
| B308 | `7c2b414cb52a98e2d877d8efebc1b4e0` | B304 + `ours.padshadow`: chain stage 47 `padshadow` (`work/ws/stage_padshadow/patch_padshadow.py`); not played | `b308` |
| B309 | `dbea1eb7016484c6507cd391919dd7e1` | B308 + `ours.hit`: chain stage 48 `hit` (`work/ws/stage_combat/patch_hit.py`); the same code played 2026-12-12 as stage 47 on B304 (in the exe `7f088e9d` with the mission stage), this exe not played | `b309` |
| B310 | `817b2ddc362bb9adc85177b892589704` | B309 + `ours.mission`: chain stage 49 `mission` (`work/ws/stage_combat/patch_mission.py`); the same code played 2026-12-12 as stage 48 (`7f088e9d`), this exe played the same day | `b310` |
| B313 | `31e73fc7ce89edb1233c24658ef6aa69` | B310 + `ours.continue`: chain stage 50 `continue` (`work/ws/stage_continue/patch_continue.py`; number provisional); not played | `b313` |
| B317 | `6751d4f8532d387b5da06d10d5912eea` | B313 + `ours.threadcap`: chain stage 51 `threadcap` (`work/ws/stage_threadcap/patch_threadcap.py`; number provisional); not played | `b317` |
| B318 | `c2b13f5faef10b10eae89ae202085c47` | B317 + `ours.veincam`: chain stage 52 `veincam` (`work/ws/stage_veincam/patch_veincam.py`; number provisional); camera on rock veins, doppelganger camera settings, combat camera | `b318` |
| B323 | `7f81a6290b3a95c52a8390261ccac922` | B318 + `ours.heap512`: chain stage 53 `heap512` (`work/ws/stage_heap512/patch_heap512.py`; number provisional); not played | `b323` |
| B328 | `6d3a3a2a4997ba9f9a5d59c005d6ca5e` | B323 + `ours.animcap`: chain stage 54 `animcap` (`work/ws/stage_animcap/patch_animcap.py`; number provisional); not played | `b328` |
| B330 | `d65cfb6295763611d09e2ce53b6b0797` | B328 + `ours.releasewalk`: chain stage 55 `releasewalk` (`work/ws/stage_releasewalk/patch_releasewalk.py`; number provisional); this exe not played, its 45 bytes played on another one | `b330` |
| B331 | `b1b592f5603fd872095443edb3bd6e66` | B330 + `ours.approach`: chain stage 56 `approach` (`work/ws/stage_approach/patch_approach.py`; number provisional); this exe not played, its two bytes played in memory of another one | `b331` |
| B332 | `c1f8684555ab4ed9efdf9a43d92fb500` | B331 + `ours.grenade`: chain stage 57 `grenade` (`work/ws/stage_grenade/patch_grenade.py`; number provisional); played 2026-12-24 (Proton, DLC 1, two throws with the golden shotgun on the back: both 14.2 m away) | `b332` |
| B347 | `ddc07aaaee3b2d6e8ed6fb301e845245` | B332 + `ours.slowcam`: chain stage 58 `slowcam` (`work/ws/stage_slowcam/patch_slowcam.py`; number provisional); its bytes played 2026-12-25 in the exe `4372ec81` with two more proposed stages (Proton, DLC 2) | `b347` |
| B348 | `628efba8a08a7fcea0c4522d683eb177` | B347 + `ours.shadowbar`: chain stage 59 `shadowbar` (`work/ws/stage_shadowbar/patch_shadowbar.py`; number provisional); its bytes played 2026-12-25 in the exe `4372ec81` with one more proposed stage (Proton, DLC 2, with the data step B349_shadowhud) | `b348` |
| B356 | `9d12a21dca2d0637cf2832ad54c4e3e6` | B348 + `ours.startguard`: chain stage 60 `startguard` (`work/ws/stage_startguard/patch_startguard.py`; number provisional); this exe played 2026-12-26 (Proton): main menu, DLC 2, DLC 1 and base game, with sound and with a forced sound error; its bytes also in the exe `276ff49e` with one more proposed stage | `b356` |
| B357 | `318e5595aa0bcb578ffb219e033621ca` | B356 without `up.log` and `up.logf`, + `ours.nodiag`: chain stage 61 `nodiag` (`work/ws/stage_nodiag/patch_nodiag.py`; number provisional); this exe played 2026-12-26 (Proton): main menu, DLC 2, DLC 1 and base game; its bytes also in the exe `074981bd` with one more proposed stage, 64 rooms loaded; wall run and whole fight not played | `b357` |
| B350 | `074981bd0556ba1fc59d1fbfc68cb049` | B357 + `ours.notify`: chain stage 62 `notify` (`work/ws/stage_notify/patch_notify.py`; number provisional); this exe played 2026-12-26 (Proton): the corkscrew stops with Lara (Steam Deck), 64 rooms loaded without a crash (Steam Machine); its bytes also 2026-12-25 in the exe `4372ec81` (Proton, DLC 2) | `b350` |
| B365 | `71ec42c5bb51b752e9beb8f283b796eb` | B350 + `ours.veinreach`: chain stage 63 `veinreach` (`work/ws/stage_veinreach/patch_veinreach.py`; number provisional); its bytes played 2026-12-30 in the exe `96c66d2c` with two more stages (Proton, DLC 2) | `b365` |
| B366 | `e711d27e40da9c44751def1575585a67` | B365 + `ours.shadowshot`: chain stage 64 `shadowshot` (`work/ws/stage_shadowshot/patch_shadowshot.py`; number provisional); its bytes played 2026-12-30 in the exe `96c66d2c` with one more stage (Proton, DLC 2) | `b366` |
| B367 | `96c66d2cae9450538407da10d0eacbe8` | B366 + `ours.shadowcam`: chain stage 65 `shadowcam` (`work/ws/stage_shadowcam/patch_shadowcam.py`; number provisional); this exe played 2026-12-30 (Proton, DLC 2, compared with the title update in Xenia) | `b367` |
| B368 | `4ccbee9f10308d04c47b2910863d63e6` | B367 + `ours.lightorder`: chain stage 66 `lightorder` (`work/ws/stage_lightorder/patch_lightorder.py`; number provisional); this exe played 2026-12-30 (Proton, DLC 2, against stage 65) | `b368` |

Every profile was rebuilt in our fork on 2026-12-01 from the Steamless output and the catalogue sites, byte for byte
(md5 MATCH: `build_exe_sh` `f47814ff`, `b138` `5560abac`, `b270` `2b7ee74c`, `b274` `eee91f78`, `ours` `6f795ed4`,
`ours_b138_0112` `2ce1444f`, `ours_b138` `a077a515`); the build mode used for that is not part of this repository.
The four upstream md5 values (build_exe.sh, B138, B270, B274) came out exactly, so the catalogue covers every byte
upstream changes. The upstream chain itself (35 stages + `tu616` + `tu77bd80` + `fin1008`, stage -> md5 -> script) is in
`work/ws/exe_chain/CATENA.md` / `tools/chain.py`; most stage scripts are not in this repository, so the catalogue
takes those bytes from the exe compare (Steamless -> B270, 1306 changed bytes outside the new sections, every one
assigned to exactly one entry; `diff` Steamless -> B270: 106 ranges, all catalogued).

## In game 2026-12-01

Steam PC, exe `ours_b138` (md5 `a077a515...`, rebuilt in our fork from that profile), DLC 2 played to the credits
without a crash. A/B = the same spot with the entry's original bytes and with the patch:

| Entry | Original | Patched | Level |
|---|---|---|---|
| B274 (0x85e4ac) | ledge floor test refuses, Lara dies in the goo at `dlc2_goo_room` ledge 2580 | Lara grabs the ledge | tested in game (A/B) |
| ours.k13a (0x5d5930) | the jump from ledge 2527 targets another box | the jump targets the vein | tested in game (A/B) |
| ours.tu5e7db0 (0x5e7e4a) | camera mode 1 while hanging on the vein | camera mode 61 | tested in game (A/B) |
| ours.k13b, ours.tu6fe790 | - | in the played exe, no fault seen | played, not targeted |

The five `up.*` entries of B138 have been in the played exe since 2026-10-27. Every other `up.*` entry was not played
in the fork (upstream played B270 in its VM).

## Columns

| Column | Meaning |
|---|---|
| ID | `up.<stage>` = upstream chain stage (or part of one); `B274` = TU constant (upstream B274); `ours.*` = own in-place TU translation; aliases K1 - K14 / `#n` = the numbering of the 2026-11-06 exe compare |
| Sites | PC address and length of each site (full list with bytes in the JSON) |
| Origin | `guard` = crash guard without TU template; `TU` = title-update logic (translated by upstream or by us); `upstream` = upstream's own code / data; `diag` = upstream diagnostics |
| Needed for (evidence) | `base game` = a gap or fault of the main game, visible without a DLC; `DLC 1` / `DLC 2` / `DLCs` = without the patch the DLC does not work or not as on the Xbox; `tool` = diagnostics; `unknown` = no evidence. Every value names its evidence (game test, DLC data, code, upstream CHANGELOG); never guessed. **ELIM** = elimination for upstream crash guards added after B138: upstream added them while it converted DLC 2 (B139 - B269, CHANGELOG B269 "crash guards"), the base game runs on the retail exe, and DLC 1 was played from start to end credits on B132, whose exe is chain stage `reticle` (= B138) - so neither needs the guard. JSON fields `needed_for` / `needed_for_evidence` |
| Stage / build | upstream chain stage and the build of its reference exe (`chain.py`); "inferred" = stage taken from the target section / CATENA stage text, not from a stage exe |
| Bytes | original / patched (hex, single short site only; else see JSON) |
| Status | test level: `offline` / `to test (exe)` / `tested live` (run-time memory patch in the fork) / `tested in exe` (in the exe the fork plays) / `tested in game <date> (A/B)` (same spot with and without the entry) / `played, not targeted` (in the played exe, no test of its own) |

## Catalogue

| ID | Sites | Origin | Needed for (evidence) | Stage / build | What | Bytes | Status |
|---|---|---|---|---|---|---|---|
| up.laa | 0x400116 1 B | guard | unknown: no record why upstream set the flag (no crash or memory figure in CHANGELOG / ENGINE) | laa / <= B138 | LARGE_ADDRESS_AWARE (Characteristics 0x103 -> 0x123) | `03` / `23` | tested in exe (B138) |
| up.fmodinit | 0x582200 6, 0x83de00 14 | guard | base game: boot crash before any DLC content (FMOD System::init fails, AV 0x7b92fb); upstream B138 CHANGELOG "Rare crash right at game start" | fmodinit / B87-B90 | `tools/fmod_init_guard.py`: FMOD init failure leaves three locals 0 (AV 0x7b92fb) | JSON | tested in exe (B138) |
| up.lighttex | 0x50a645 6, 0x50a683 6, cave 0x83de60 128, counters 0x83de20 4, `.text` flags | guard | unknown: AV 0x5076fa seen in PC dumps (2 of 36 lights); level / data of the light not recorded (fork ENGINE 16) | lighttex / B87-B90 | `tools/light_tex_guard.py`: light X+0x418 points at a render view (AV 0x5076fa); `.text` writable | JSON | tested in exe (B138) |
| up.soundplex | 0x5920d5 7, 0x83df00 4, 0x83df40 68 | guard | DLC 1: AV 0x592218 in the upstream user test of B89 (2026-10-17), a DLC 1 build (DLC 2 converted from B139); the file of the null node is not named (tools/soundplex_guard.py) | soundplex / B87-B90 | `tools/soundplex_guard.py`: SoundPlex node without data plays nothing (AV 0x592218) | JSON | tested in exe (B138) |
| up.reticle | 0x71e710 6, 0x83dfd0 44 | guard | unknown: B117 guard; what triggered it is not recorded (fork workspace notes) | reticle / B117 | lock-on target guard (playerDrawCombatLock, handle resolver 0x5b39d0); fork: `combat_lock_guard.py` rebuilds it 1:1 | JSON | tested in exe (B138) |
| up.nullret | 0x4d095a 1 (row 3) | guard | DLC 2: ELIM B139-B157 | nullret / B139-B157 | member id path 0x4d08e0: member not found -> return 0 | `22` / `46` | offline / to test (exe) |
| up.dlc2data | 0x7ab6a3 5, 0x7b5d23 4, cave 0x83dc80 383 | upstream | DLC 2: natives 0x46..0x49 of the native class `dlc2data`, upstream B157 (DLC 2 work) | dlc2data / B157 | Lara binder natives 0x46..0x49 + native class `dlc2data` | JSON | offline / to test (exe) |
| up.sections | header (8 sites), `.tuload` 0x1236000, `.tuext` 0x1237000, `.tufx` 0x1241000, `.tufin` 0x1242000 | upstream | DLC 2: carries the code of the DLC 2 TU entries (every entry with requires up.sections) | tuload / s1 / fx / fin, B158-B245 | four new sections (code + data of every later stage; NumberOfSections, SizeOfImage, section table) | JSON (md5) | offline / to test (exe) |
| up.tuload | 0x5d4469 8, 0x5de3a3 6, 0x8abe50 4 | TU | DLC 2: player object 857 doppelganger_casual = the DLC 2 player (fork ENGINE 19, fork Knowledge 2.3) | tuload / B158 | player object `lara_doppelganger` -> `doppelganger_casual` | JSON | offline / to test (exe) |
| up.s1.tables | 0x768b82 28, 0x768bd7 16, 0x787343 4, 0x78735a 4, 0x78736b 3 | TU | DLC 2: doppelganger condition / action / state tables = the DLC 2 player (fork Knowledge 2.3) | s1 / B159 | Lara and doppelganger condition / action / state tables -> TU copies in `.tuext` | JSON | offline / to test (exe) |
| up.s2.frame | 0x7228af 4 | TU | DLC 2: shadow power module = DLC 2 (fork Knowledge 4) | s2 / B159 | per-frame player hook (shadow module) | `1d ff ff ff` / `8c b7 b1 00` | offline / to test (exe) |
| up.s2.pred | 0x7655c0 4, 0x765600 4 | TU | DLC 2: shadow meter predicates 1046 / 1047 = DLC 2 shadow power (fork Knowledge 4) | s2 / B159 | predicates 1046 / 1047: shadow meter bit 0 / bit 6 | JSON | offline / to test (exe) |
| up.s4.tm10 | 10 sites 0x716845 .. 0x7228a5 | TU | DLC 2: upstream CHANGELOG B269: TU code "needed by DLC2 (wall-run, attacks)"; the fork ports the same list at run time for the DLC 2 combat | s4 (inferred) / B159 | targeting list 7 -> 10, mask 0x71 -> 0x3f1, array 0x1c -> 0x28 | JSON | offline / to test (exe) |
| up.s4.slot7 | 0x71d8c2, 0x765a0d, 0x765a29, 0x76d9b6 (1 each) | TU | DLC 2: upstream CHANGELOG B269 "attacks"; the fork maps TU slot 6 at run time for the DLC 2 combat | s4 (inferred) / B159 | targeting slot `push 6` -> `push 7` (TU numbering) | `06` / `07` | offline / to test (exe) |
| up.k13a | 0x5d593f 5 (#15) | TU | DLC 2: same logic as ours.k13a: live 2026-11-30 DLC 2 ledges 2517 / 2527 -> vein 2569 | s6 (inferred) / B159 | K13a getter 0x5d5930: 21 / 22 / 23 -> `[P+0x5c0]` + 0 / 0xa0 / 0x140 via `.tuext` 0x123f520; alternative to `ours.k13a` | `83 f8 15 75 0e` / `e9 dc 9b c6 00` | offline / to test (exe) |
| up.k13b | 0x759b74 5 (#60) | TU | DLC 2: markup types 22 / 23 = DLC 2 rock veins (TU-new types; the TU changes no base-game data, fork Knowledge 13) | s6 (inferred) / B159 | K13b 0x759a90: types 15 / 22 / 23 -> `[P+0x214]` via `.tuext` 0x123f74f; alternative to `ours.k13b` | `83 f8 0f 75 25` / `e9 d6 5b ae 00` | offline / to test (exe) |
| up.s6.markup | 8 sites 0x5d6e68 .. 0x782a6c | TU | DLC 2: markup types 22 / 23 = DLC 2 rock veins (TU-new types; the TU changes no base-game data, fork Knowledge 13) | s6 (inferred) / B159 | types 22 / 23: markup slots 0 / 1 / +8, type limit + table, Geo5, wall move, conditions 607 / 608 | JSON | offline / to test (exe) |
| up.s7.wallrun | 7 sites 0x6fe0e5 .. 0x7117e3 | TU | DLC 2: wall run on veins (fork Knowledge 3 "Wall run (DLC 2)"); upstream CHANGELOG B269 "wall-run" | s7 (inferred) / B159 | wall run on type 22: segment range, **segment step 0x6fe798 (= TU 0x82400598, type 22 -> -1)**, TNode, corners, bone | JSON | offline / to test (exe) |
| up.s8.nullkey | 0x785dc6 9 | guard | DLC 2: ELIM B159 | s8 / B159 | null action key guard | JSON | offline / to test (exe) |
| up.fmodempty | 0x7c497b 6, 0x83de40 23 | guard | base game: boot crash before any DLC content (empty FMOD list, AV 0x7c4984); B269 still lists "Rare FMOD crash at start-up" | fmodempty / B159-B225 | empty FMOD list at boot (AV 0x7c4984) -> error 0x25 | JSON | offline / to test (exe) |
| up.cs | 0x5ee94d 6, 0x83df90 22 | guard | DLC 2: ELIM B225; DLC 2 pack11 ships its own camerashakes.drm (+ shake 26087, fork ENGINE 22) | cs / B225 | camerashakes guard 1 | JSON | offline / to test (exe) |
| up.s8n | 0x723330 5, 0x723380 5, 0x7295a0 7 | guard | DLC 2: ELIM B234 | s8n / B234 | null markup filter guards (pointer < 0x10000) | JSON | offline / to test (exe) |
| up.log | 0x441fb0 6, 0x785967 7 | diag | tool: diagnostics: animation / chart condition logger | log / B234 | animation logger + chart condition logger (rings in `.tuext`) | JSON | offline / to test (exe) |
| up.btnmap | 0x7820e0 9 (K8, #75) | TU | DLC 2: K8: TU buttons 141..147 of the DLC 2 chart attacks and shadow power (fork DATA_FIXES K8) | loge + fin / B234, B245 | input condition 150: buttons 141..147 from the PC records of the same key (we have it as TU data) | JSON | offline / to test (exe) |
| up.logf | 0x7594c0 6, 0x7595a7 5 | diag | tool: diagnostics: wall probe logger | logf / B234 | wall probe logger | JSON | offline / to test (exe) |
| up.att608 | 0x772f8a 6 | TU | DLC 2: action 608 attaches to a type 22 vein; live 2026-11-19 dlc2_goo_room (fork ENGINE 14 N10) | att / B236 | action case 608: attach to markup type 22 | `8d 83 a7 fd ff ff` / `e9 f1 df ac 00 90` | offline / to test (exe) |
| up.g0 | 0x448100 8, `.shad` 0x10d9f00 214 | guard | DLC 2: ELIM B236 | g0 / B236 | native script 0 guard | JSON | offline / to test (exe) |
| up.fx.cm | 0x7227db 4, 0x722866 4 (K11) | TU | DLC 2: K11 doppelganger mode only (fork Knowledge 3: no adrenaline in the DLC 2 doppelganger mode) | fx (inferred) / B236 | CombatManager::Update skips the adrenaline tick + bar in doppelganger mode (TU 0x823dca00) | JSON | offline / to test (exe) |
| up.fx.null | 0x625ff5 6 | guard | DLC 2: ELIM B236 | fx (inferred) / B236 | null pointer guard in 0x625f60 | JSON | offline / to test (exe) |
| up.fx2 | 0x5bc70e 4 | guard | DLC 2: ELIM B236 | fx2 / B236 | instance pointer guard before 0x597690 | `7e af fd ff` / `70 4d c8 00` | offline / to test (exe) |
| up.keep | 0x5de3b6 4 (K12) | TU | DLC 2: K12: object 857 (DLC 2 player) must be in the keep list, else camera crash 0x5ff851 (fork ENGINE 20.1) | keep / B236 | current player object into the GlobalInfo +4 keep list | `a6 33 fe ff` / `46 32 c6 00` | offline / to test (exe) |
| up.gp7 | 0x773bea 5 | TU | DLC 2: shadow sounds / shadow meter HUD (fork Knowledge 4) | gp7 / B245 | GlobalParams[7] + shadow sounds / meter HUD | `5f 5e 8b e5 5d` / `e9 5e de ac 00` | offline / to test (exe) |
| up.dmg | 0x63761b 1, 0x6376d5 11 (K14) | TU | DLC 2: K14: DLC 2 damage types 17..27; on PC 1.1 DLC 2 hits do nothing (fork Knowledge 13, live) | dmg / B245 | enemy damage switch 0..16 -> 0..27 (TU 0x822f60e0 1:1) | JSON | offline / to test (exe) |
| up.splash | 0x6e68dc 6 (K9) | TU | DLC 2: K9: doppelganger damage types 0x10 / 0x16 (fork ENGINE 13.7) | fin / B245 | MeleeSplashDamage: damage type 0x1a -> 0x10, 0x10 -> 0x16 (doppelganger) | `8b 48 0c 83 ec 0c` / `e9 26 bb b5 00 90` | offline / to test (exe) |
| up.fin | 0x71dc5e, 0x7659ed, 0x85b0fc, 0x85b15c, 0x8abe54 (4 each) | upstream | DLC 2: finisher on thralls (DLC 2 enemies, fork Knowledge 3 / 13); upstream CHANGELOG B269 "attacks" | fin / B245 | finisher package: targeting 9 parameters, condition 2011, message 0x11c handlers, player init wrapper | JSON | offline / to test (exe) |
| up.dtpg | 0x54df80 11, 0x54dfa0 11 | guard | DLC 2: ELIM B246 | dtpg / B246 | DTP id range guard in the section getters | JSON | offline / to test (exe) |
| up.chunk | 0x624d0b 7, 0x697067 8 | guard | DLC 2: ChunkDoll "failed to create geom" live 2026-11-07 hall02 (DLC 2), first thrall shatter (fork CHANGELOG 2026-11-07) | chunk / B247 | no ChunkDoll while the physics world is locked | JSON | offline / to test (exe) |
| up.hairdt | 0x5bbec2 6 (K1) | TU | DLC 2: K1 doppelganger mode only; upstream CHANGELOG B269 "cloth time step for the doppelganger's hair" | hairdt / B262 | player cloth dt / world time scale (TU 0x82278120), doppelganger mode only | `d9 05 88 f1 e7 00` / `e9 39 58 c8 00 90` | offline / to test (exe) |
| up.sap | 0x5be3a8 7, 0x5be3c7 2 (K2) | TU | DLC 2: ELIM B265; upstream CHANGELOG B269 "larger SweepAndPrune pool" | sap / B265 | SweepAndPrune pool 1000 / 200 -> 3000 / 500 (TU 0x8227b9f0) | JSON | offline / to test (exe) |
| up.cs2 | 0x5ee9bc 6, 0x83dfa8 26 | guard | DLC 2: ELIM B269; DLC 2 pack11 ships its own camerashakes.drm (fork ENGINE 22) | cs2 / B269 | camerashakes guard 2 | JSON | offline / to test (exe) |
| B274 | 0x85e4ac 4 | TU | DLC 2: in game 2026-12-01 A/B `dlc2_goo_room` ledge 2580 (original: floor test refuses, Lara dies in the goo; patched: grab); base-game ledges 616 - 629 deep not checked | tu616 / B274 | ledge floor limit (read by 0x7260b0 at 0x726354 / 0x7263eb): -628.9395 -> -616.2975 as the TU | `21 3c 1d c4` / `0a 13 1a c4` | tested in game 2026-12-01 (A/B) |
| ours.k13a | 0x5d5930 64 (in place) | TU | DLC 2: in game 2026-12-01 A/B `dlc2_goo_room` ledge 2527 (original: the jump targets another box; patched: the vein); 2026-11-30 as a run-time patch: `dlc2_uo_piston_a` ledge 2517, ledge 2527 -> vein 2569 | - | K13a getter (TU 0x8229ed50): 21 / 22 / 23 -> `[P+0x5c0]` + 0 / 0xa0 / 0x140; bytes below | below | tested in game 2026-12-01 (A/B) |
| ours.k13b | 0x759b01 120 (in place) | TU | DLC 2: markup types 22 / 23 = DLC 2 rock veins (TU-new types; the TU changes no base-game data, fork Knowledge 13) | - | K13b (TU 0x82452198): one type call, 16..20 / 1 / 6 / 4 / 9 / 15 / 22 / 23 -> `[P+0x214]` | JSON | played, not targeted (2026-12-01) |
| ours.tu5e7db0 | 0x5e7e4a 16, 0x5e7e6a 3 | TU | DLC 2: type 22 -> camera mode 61, a TU climb mode of the doppelganger camera settings (DTP 21237, fork ENGINE 22); markup types 22 / 23 = DLC 2 rock veins (TU-new types; the TU changes no base-game data, fork Knowledge 13) | - | box class 0x5e7db0 (TU 0x822ac0c8): type 22 -> 0x3d (camera mode 61, caller 0x5e8295 -> camera manager +0x58); in game 2026-12-01 hanging on the vein: mode 61, without the patch 1 | JSON | tested in game 2026-12-01 (A/B) |
| ours.tu6fe790 | 0x6fe798 8, cave 0x83dee8 22 | TU | DLC 2: type 22 vein boxes get no neighbour segment (TU 0x82400598); markup types 22 / 23 = DLC 2 rock veins (TU-new types; the TU changes no base-game data, fork Knowledge 13) | - | segment step 0x6fe790 (TU 0x82400598): -1 for flag 0x400000 **or type 22**; alternative to the segment-step part of `up.s7.wallrun` | `f7 c6 00 00 40 00 74 05` / `e8 4b f7 13 00 75 06 90` | played, not targeted (2026-12-01) |
| ours.combat | 0x400106 1, 0x400151 2, 0x400388 40 (header, section 11), 0x696fa8 7, `.tucmb` 0x1243000 4096 | TU | DLC 2: the DLC 2 thralls shatter into chunkdolls (8 / 13 / 14 pieces, 7.5 s); with 4 alive PC 1.1 and retail refuse the next one, the TU allows 8 | combat / B294 | combat parts of the TU in one own section `.tucmb` with one mask bit each (mask 0x1243000, default 0x04): bit2 chunkdoll limit 4 -> 8 (TU 0x823766c0); bits 0 / 1 reserved; grows the section count / image size of `up.sections` again (`takes_over`); text below | JSON | offline / to test (exe) |
| ours.state1004 | 0x1239c1c 8 (record 1004 slots 0 / 1 in `.tuext`), `.tucmb` 0x1243000 4096 | TU | DLC 2: the punch combo X X X X (records 752 > 755 > 754 > 753) hits only with its first punch on PC 1.1 and retail; the TU clears the hit list on every combo record (record 1004 slot 1) | state1004 / B297 | Lara's state 1004 slots 0 / 1 = TU 0x8245efc8 behind bit 6 of the `.tucmb` mask (default 0x44): clear the hit list +0xa4 unless parameter 0x415, then 0x7036c0; code 0x1243300 (115 B), clear counter 0x124300c; rewrites the section of `ours.combat` (`takes_over`); text below | JSON | tested in game 2026-12-10 |
| ours.combat2 | 0x69f224 8, 0x6e692d 5, 0x719169 6, 0x7192da 5, `.tucmb` 0x1243000 4096 | TU | base game: Lara's melee contact hit and the melee splash (the TU code has no DLC test) | combat2 / B298 | three melee parts of the TU behind bits 3 / 4 / 5 of the `.tucmb` mask (default 0x44 -> 0x7c): splash main target excluded from the area hit, impulse 0x91 gate for flag 0x400000, hit message msg+0x44 / +0x48 from the attack data; code 0x1243240 (147 B); rewrites the section of `ours.combat` and `ours.state1004` (`takes_over`); text below | JSON | tested in game 2026-12-10 (bit 3 open) |
| ours.difmedium | 0x77e8c0 7, `.tucmb` 0x1243000 4096 | TU | DLCs: a level started from the DLC mission screen (dialog accept case 8) | difmedium / B299 | the TU's tailoring reset to Medium in case 8 behind bit 7 of the `.tucmb` mask (default 0x7c -> 0xfc): the five setters 0x6e75a0 / 5e0 / 620 / 660 / 6a0 with 1 before the level start (TU 0x8247f2e8..0x8247f3a0); code 0x1243380 (73 B); rewrites the section of `ours.combat`, `ours.state1004`, `ours.combat2` (`takes_over`); detail `work/ws/stage_combat/README_difmedium.md` | JSON | tested in game 2026-12-10 (EnemyHP 0 -> 1; mask test not run) |
| ours.k2fix | 0x123d9b4 4 (`.tuext`, file 0x6279b4) | TU | DLC 2: type-22 TNode (rock vein) attach height; PR #77 (contributor, Steam, 2026-12-12): with the word patched Lara grabs and hangs at the intended height | k2fix / B303 | stage-7 attach drop K2 2.024233 -> 474.075 as the TU (0x8207e5ac, signed `lfs -0x1a54(r9)`); read only by the S7d `subss xmm2, [0x123d9b4]` behind `cmp eax, 0x16`; text below | `08 8d 01 40` / `9a 09 ed 43` | offline / to test (exe) |
| ours.death | 0x6203e4 5, 0x6203fb 5, 0x63ad82 7, 0x65b181 6, 0x6824b9 5, 0x6826d3 5, 0x858c90 4, 0x85b0fc 4, 0x85b104 4, 0x85b15c 4, `.tucmb` 0x1243000 4096 | TU | DLC 2: the thralls' companion (child data type 0x3d) drives notifications 33 / 34 / 38 for the level scripts (hall02 finisher hint), the regeneration list, the Land landing and T5 in the TU; PC 1.1 has none | death / B301 | the TU's death chain behind bits 8..13 of the `.tucmb` mask (default 0xfc -> 0x3ffc): 33 at the death check / T2, 34 after the RegenerateDeath Exit, finisher kind 7 + 38, companion regeneration list, Land (T2, slot 13, T3 exception), T5; code 0x1243400 (1345 B), data 0x1243040; rewrites the section of `ours.combat`, `ours.state1004`, `ours.combat2`, `ours.difmedium` and the two message slots of `up.fin` (`takes_over`); detail `work/ws/stage_combat/README_death.md` | JSON | offline / to test (exe) |
| ours.melee | 0x65c9ea 10, 0x66672c 4, 0x666740 4, 0x859160 4, `.tucmb` 0x1243000 4096 | TU | base game: every enemy in MeleeAttack (the TU code has no DLC test); the RegenerateDeath clause of T-M3 only for the DLC 2 thralls with a companion | melee / B302 | the TU's MeleeAttack changes behind bits 14 / 15 of the `.tucmb` mask (default 0x3ffc -> 0xfffc): T-M1 messages 0x15 / 0x8a / 0xbe only without data, T-M2 Enter brain+0xc bit 0, T-M3 Vaulted / RegenerateDeath may interrupt; code 0x1243960 (192 B); uses `ours.death`'s companion lookup; rewrites the section of `ours.combat` .. `ours.death` (`takes_over`); detail `work/ws/stage_combat/README_melee.md` | JSON | offline / to test (exe) |
| ours.climb | header 0x400106 1, 0x400151 2, 0x4003b0 40; 0x5d84ad 5, 0x5d8596 5, 0x5d975c 9, 0x6fa855 16, 0x74e814 8, 0x74eaed 5, `.tuclb` 0x1244000 4096 | TU | base game: Lara's climbing everywhere (the TU code has no DLC test) | climb / B304 | three published TU climbing fixes in the own section `.tuclb` (mask 0x1244000 default 0x0f, marker CLB1): bit0 ledge corner (TU 0x8242eeac), bit1 jump targets on vertical segments (TU 0x823f6b08 +0x96c), bit2 edge probe stick part, bit3 edge probe best edge (TU 0x82294f90); code 0x1244100 (1007 B, diagnostics counters +0x14 / +0x18 / +0x1c); grows NumberOfSections / SizeOfImage of `up.sections` / `ours.combat` again (`takes_over`); detail `work/ws/stage_climb/README_climb.md` | JSON | offline / to test (exe) |
| ours.padshadow | 0x123df5c 5 (call, `.tuext`), `.tufin` 0x1242f80 67 | TU | DLC 2: shadow power from the controller. The TU shadow update (`0x823d7a10`, `0x823d7b6c..0x823d7b98`) turns it on while record 141 (RB) or 145 (LB) is held; the port's `sh_held` reads only GetAsyncKeyState(VK_SHIFT), so a controller could not use it (player report, #47) | padshadow / B308 | the call to `sh_held` in `shadow_update` goes to `ps_held` = `sh_held` (Shift, focus test kept) OR, while input is enabled (`[0x8ab4e6]`), PC record 22 (RB) or 21 (LB) held (`[[[0xa02b68]+0x18]]` +0x420 / +0x3f0, bit 4), no focus test on the pad path; text below | `e8 cc fc ff ff` / `e8 1f 50 00 00` + code | offline / to test (exe) |
| ours.hit | 0x620940 6, 0x620971 6, 0x620983 8, 0x623429 5, 0x63b157 5, 0x64f338 5, `.tucmb` 0x1243000 4096 | TU | DLC 2: only enemies with a companion carry hit records (the DLC 2 thralls: damage types 18..27 of Lara's DLC 2 melee and 0 / 1 / 2 / 4); without a record the TU code is the PC code; PC 1.1 never reads the records, so every DLC 2 blow takes the heavy reaction | hit / B309 | the TU's hit structures (K-1, TU 0x82301dc0) and knockback (TU 0x822f73a8) behind bits 16 / 17 / 18 of the `.tucmb` mask (default 0xfffc -> 0x7fffc, byte 0x1243002): bit16 the three selector calls pass the instance and take the companion record of the damage type before the PC table; bit17 knockback factor = record +0x40 instead of 3.0 / -3.0; bit18 argument 3 of the knockback's second call = the flag byte of ENEMY_PickAdjustAnimation (TU 0x822f7890) instead of 1; code 0x1243a20 (408 B), counters 0x1243080 / 84 / 88; uses `ours.death`'s companion lookup 0x12438b9; rewrites the section of `ours.combat` .. `ours.melee` (`takes_over`); bits 16 / 17 played as the fork's run-time plugin 0.6.7; detail `work/ws/stage_combat/README_hit.md` | JSON | tested in game 2026-12-12 (the same code as stage 47 on B304, exe `7f088e9d`) |
| ours.mission | 0x77e8c7 28, 0x77e8f9 5, `.tucmb` 0x1243000 4096 | TU | DLC 2: a level started from the game (pause menu -> DLC -> mission screen -> yes): the TU starts `dlc_level2..6_start` without the outfit selection and as a new game (chosen costume zeroed), so DLC 2 started from DLC 1 begins with the doppelganger; PC 1.1 shows the outfit screen and keeps the earlier outfit | mission / B310 | the rest of the TU's dialog accept case 8 behind bits 19 / 20 of the `.tucmb` mask (default 0x7fffc -> 0x1ffffc, byte 0x1243002): bit19 site 0x77e8c7 (behind the jump of `ours.difmedium`) -> f27 UILoadLevel 0x77e170(name, 0 for the five TU units else 1, 0, 1) (TU 0x8247f3c8..0x8247f510; unit table 0x12430a0 = TU 0x820760f8); bit20 the tail call 0x77e8f9 is followed by the render-hold clear `mov byte [0xdb94de], 0` (TU 0x8247f57c); code 0x1243bb8 (168 B), counters 0x124308c / 90 / 94; rewrites the section of `ours.combat` .. `ours.hit` (`takes_over`); both parts played as the fork's run-time plugin TruDlc2Player 0.6 / 0.7; detail `work/ws/stage_combat/README_mission.md` | JSON | tested in game 2026-12-12 (the same code as stage 48 on the first hit build, exe `7f088e9d`) |
| ours.continue | 0x6a1e0b 5, `.tucmb` 0x1243000 4096 | PC fix | DLCs: the last scene of DLC 2 (`dlc2_treasure_room_cine`, checkpoints 12163 / 12164) and of DLC 1 (`dlc_treasureroom`, record 9459) sets a checkpoint on its own `cinematic_object`; the snapshot copy makes "Continue" after the credits start in the scene set (DLC 2: no floor; DLC 1: in the air, black picture) and the pending countdown autosave writes that state to `Autosave.TRUSave`, so it survives a restart; the TU's Continue skips DLC-marked saves and loads the base game | continue / B313 (provisional) | behind bits 21 / 22 of the `.tucmb` mask (default 0x1ffffc -> 0x7ffffc, byte 0x1243002): site 0x6a1e0b (`call 0x698150` right before `push 0; call SAVE_SaveGame` in the checkpoint handler 0x6a1a70) -> code 0x1243c60 (137 B): the moved call, then the tracker record (`[0xfadb58]` +0x648 unit / +0x6c8 id): bit21 unit `dlc2_treasure_room_cine`, bit22 unit `dlc_treasureroom` and id 9459 -> no `SAVE_SaveGame(0)` (the return slot becomes its argument, jmp 0x6a1e17); snapshot, live block and the countdown autosave keep the checkpoint before; the call 0x6a1e12 stays byte-equal; names 0x1243110 / 0x1243130, cells 0x1243098 / 0x124309c; rewrites the section of `ours.combat` .. `ours.mission` (`takes_over`); the same rule ran as a run-time plugin in the fork; detail `work/ws/stage_continue/README_continue.md` | JSON | offline / to test (exe) |
| ours.threadcap | 0x4a2238 6, `.tucmb` 0x1243000 4096 | PC fix | base game: on a PC with 32 or more logical CPUs (a 32-bit process sees the mask `0xffffffff`) the CPU count `0x4a21d0` never leaves its loop (step `0x4a2455` `shl` modulo 32) and writes past a 256-byte stack array (`0x4a235d`): the game crashes at start; `start /affinity FFFF` was the work-around | threadcap / B317 (provisional) | behind bit 23 of the `.tucmb` mask (default 0x7ffffc -> 0xfffffc, byte 0x1243002): site 0x4a2238 (`call [0x83e0a8]` GetProcessAffinityMask) -> `call 0x1243cf0; nop` (148 B): the real call through the same import slot, then, when it succeeded, each mask with bit 31 keeps its lowest 8 set bits of bits 0..30 (cap 0x1243d55); at most 31 CPUs, a failed call or the bit clear: unchanged; unequal masks (`start /affinity`) keep the game's 8-at-once path; cells 0x1243104 (count) / 0x1243108 / 0x124310c (masks before); rewrites the section of `ours.combat` .. `ours.continue` (`takes_over`); the same cap ran as a run-time plugin in the fork; detail `work/ws/stage_threadcap/README_threadcap.md` | JSON | offline / to test (exe) |
| ours.veincam | 0x5e7e4a 5, 34 x 20 (camera settings fallbacks 0x5f9a6c .. 0x604d5d), `.tucmb` 0x1243000 4096 | TU | DLC 2: on a rock vein (markup type 22) the TU camera takes mode 61, and while the doppelganger plays it takes the settings DTP 21237 / 21238, whose per-mode table is the only one with values for 60..63; PC 1.1 keeps mode 1 and DTP 20 / 21 | veincam / B318 (provisional) | behind bits 24 / 25 of the `.tucmb` mask (default 0xfffffc -> 0x3fffffc, byte 0x1243003), code 0x1243d90 (228 B): bit 24 `0x5e7e4a` (`cmp eax, 6; je`) -> `jmp 0x1243d90`, type 22 -> 0x3d when `0x54df80(21237)` != 0 (TU 0x822ac0c8); bit 25 the 28 + 6 blocks `call 0x5d4080; mov eax, [eax+0x144\|0x148]; push eax; call 0x54df80; add esp, 4` -> `call 0x1243dda \| 0x1243e27; jmp short; 13 nop`: doppelganger byte `[[0xfadb58]+0x1244]` set and the TU DTP loaded -> its record (TU 0x822bc198 / 0x822c61d8), else the block's own calls; without the DTPs = stage 51; cells 0x1243ff0 .. 0x1243ffc; rewrites the section of `ours.combat` .. `ours.threadcap` (`takes_over`); alternative to `ours.tu5e7db0` (`conflicts`, same first instruction); detail `work/ws/stage_veincam/README_veincam.md` | JSON | tested in game (Steam, stage 52 exe + camera DTPs: rock vein camera mode 61, doppelganger camera settings, combat camera) |
| ours.heap512 | 0x59a093 4, 0x59a0a5 4 | PC fix | DLC 2: the main game heap is one fixed region of 256 MB; after several unit changes no free piece is left for the terrain of the machine room (18.6 MB) or goo room (18.2 MB): "Out of memory requesting 18576752 bytes" while the process still has more than 1 GB of address space | heap512 / B323 (provisional) | the two constants of the heap constructor `0x59a050`: reserve size and size in the heap state +0x438, 256 -> 512 MB; committed memory grows only on demand as before; needs `up.laa`; detail `work/ws/stage_heap512/README_heap512.md` | `00000010` / `00000020` (both) | offline / to test (exe) |
| ours.animcap | 21 table operands, 4 limits, 1 size (0x433fb6 .. 0x5b4caa, 4 each), section header 0x4003d8 40, `.tuanm` 0x1245000 49152 (no bytes in the file) | PC fix | DLC 1 / DLC 2: a save of the other DLC loaded from the game keeps Lara (1744 animations) loaded next to the doppelganger (1361): about 3900 for a table of 3000. The insert `0x433fb0` writes past its end and the load copies to address 0 (`0x8148fa`) | animcap / B328 (provisional) | the table `0x8c1240` moves to the own section `.tuanm` with 6000 entries; no code added; detail `work/ws/stage_animcap/README_animcap.md` | `40128c00` / `00502401` | offline / to test (exe) |
| ours.releasewalk | 0x47aba1 45 | own protection (the Xbox has another list there, without the fault) | every render resource of the game; seen in DLC 1: crash at `0x47abb7` while the area loads again after a death in the water area. The list of released resources grows while it is being deleted, its old buffer is freed, and the loop's pointer stays in it | releasewalk / B330 (provisional) | the loop runs by index and reads count and data of the list (PCRenderDevice +0xfdac) every round; same order, same calls, what is appended during the loop is deleted in it as before; no section, no mask bit; detail `work/ws/stage_releasewalk/README_releasewalk.md` | catalogue (45 bytes) | tested in game 2026-12-23 (code, on another exe) |
| ours.approach | 0x647157 1, 0x64715e 1 | TU | every enemy with a step in its melee record; seen in DLC 2: the yeti thralls seem to teleport when they pounce, the faster the higher the frame rate. PC 1.1 cuts the approach `0x647080` to a fixed step per picture, the title update (0x8230f3c8) to step * frame time | approach / B331 (provisional) | the limited move is step * t (t in 1/30 s): 2845 units per second at every rate for the yeti pounce, before 5689 at 60 fps; nothing changes at 30 fps; no section, no mask bit; detail `work/ws/stage_approach/README.md` | `d9` -> `da`, `f1` -> `f9` | tested in game 2026-12-24 (bytes in memory, on another exe) |
| ours.grenade | 0x48d1bf 5, `.tucmb` 0x1243e80 60 | own protection (the TU has the PC's code) | DLC 1 / DLC 2: with the golden shotgun on Lara's back a thrown sticky grenade stays in the air next to her hand and explodes there; the projectile filter `0x48d170` keeps a grenade clear only of its launcher, not of the other things the thrower carries, and a sticky grenade holds on to what it touches | grenade / B332 (provisional) | in the filter a pair is dropped when the partner is the projectile's thrower (instance +0x54) or hangs on it (partner +0x54); bit 26 of the `.tucmb` mask, diagnostics `0x1243fe8` count / `0x1243fec` last partner; enemies (0x3c path), world, moving parts and what an enemy carries unchanged; detail `work/ws/stage_grenade/README_grenade.md` | `8b076a3b50` / `e9bc6cdb00` | tested in game 2026-12-23 (code, on another exe) |
| ours.slowcam | 0x5f3c79 6, 0x5fe30a 6, 0x6026ca 6, 0x6044aa 6, 0x5f339e 6, 0x1241b7e 6 (`.tufx`), `.tucmb` 0x1243ec0 139 + 0x1243f50 32 | TU (retail does not have either part) | DLC 2: while the shadow power slows the world to 0.3 the camera follows, turns back and shakes at 0.3 of its speed; in cinematics the doppelganger keeps a rim light the title update takes away | slowcam / B347 (provisional) | bit 27: the camera manager, LaraCamera, LaraCameraRewrite, LaraCombatCamera and the camera shake pool divide the frame time by the world time scale, as TU 0x822ad048 / 0x822beeb8 / 0x822c39c8 / 0x822c79d0 / 0x822af4d8; no test of the scale or the doppelganger, so every slow motion of the game counts; bit 28: InstanceParams[1] of the player model = (1, 0, 0, 0) in a cinematic, else 0 (TU 0x8247498c); diagnostics `0x1243fe0` / `0x1243fe4`; detail `work/ws/stage_slowcam/README_slowcam.md` | JSON | tested in game 2026-12-25 (camera; the cinematic part not) |
| ours.shadowbar | 3 operands in the cave of `up.dlc2data` 0x83dca2 / 0x83dcb0 / 0x83dcbe 4 each, `.tuext` 0x123d9b8 219 | TU | DLC 2: the title update's HUD script colours the shadow meter from `larabase` f71 (strike ready), f72 (power can start) and f73 (refill delay left); `up.dlc2data` binds them to placeholders that always say 0, so the meter would be red all the time and never pulse | shadowbar / B348 (provisional) | f71 / f72 / f73 as the TU (0x824aa0a0 / 0x824aa120 / 0x824aa150) on the shadow power of `up.s2.frame`; own mask cell 0x123d9b8, default 1; nothing calls them before the data step B349_shadowhud; detail `work/ws/stage_shadowbar/README_shadowbar.md` | `e0dc8300` / `c0d92301`, `f0dc8300` / `16da2301`, `00dd8300` / `5bda2301`, rest JSON | tested in game 2026-12-25 (colours; the pulse not) |
| ours.startguard | 0x586fa1 6, 0x7bdfda 9, 0x7c4bde 9, `.tuclb` 0x1244500 78 | own protection (completes up.fmodinit / up.fmodempty) | base game: crash at the start, before the main menu, when the sound device opens but does not start. FMOD cleans up, its output object is gone, and the channel group "music" writes into it (`0x7bdfe0`); the release of any group reads it (`0x7c4be4`). No dump known, found in the code | startguard / B356 (provisional) | any error of FMOD System::init in the sound start `0x586db0` -> NoSound output and init again, as the game does without a sound device, so it runs on silent; two tests for the missing output object behind it; no mask bit; detail `work/ws/stage_startguard/README_startguard.md` | JSON | tested in game 2026-12-26 (with sound and with a forced sound error) |
| ours.nodiag | 0x785967 7 | upstream (guard of stage s1, without the diagnostics on top) | DLC 2: a condition without a handler counts as false instead of a call to address 0. `up.log` had moved this test of stage s1 into its own code | nodiag / B357 (provisional) | takes the place of `up.log` and `up.logf`, a profile with it has neither: their other three sites (0x441fb0, 0x7594c0, 0x7595a7) hold the retail bytes again; the loggers' code and rings stay in `.tuext`, unused; detail `work/ws/stage_nodiag/README_nodiag.md` | `ff54242083c40c` / `e99781ab009090` | tested in game 2026-12-26 (three levels; wall run and whole fight to test) |
| ours.notify | 0x768a20 9, 0x78748f 6, 0x78754a 6, 0x6eff83 5, `.tucmb` 0x1243f70 90 | TU (0x82473928; retail 0x8246e238 = PC) | DLC 2 machine room: the corkscrew runs to its end by itself after a short push with the shadow power; on the Xbox it stops when Lara stops. The room's script turns it at the notifications 23 / 24 of her moves and stops it at any other, and the PC never sends the 0 that every move without a number of its own stands for | notify / B350 (provisional) | the handler of activity 916 also sends 0 and leaves out the same number twice in a row; the last number is a new word at the end of the chart machine (+0x540, allocation 0x540 -> 0x544); bit 29 of the `.tucmb` mask, diagnostics `0x1243fd8` count / `0x1243fdc` last number; the four base game units that read these numbers do nothing at 0; detail `work/ws/stage_notify/README_notify.md` | JSON | tested in game 2026-12-26 (one of the seven corkscrews) |
| ours.veinreach | 0x6e9e05 6, `.tuclb` 0x1244550 46 | TU (0x823f08c8; retail 0x823ee1e0 = PC) | DLC 2: in a jump to a rock vein the doppelganger flies feet first until she sticks to it, on the Xbox she reaches out with her hands. Her in-air animation script asks the exe whether there is something to hold on to; a vein has none of the flags the PC looks at | veinreach / B365 (provisional) | the script function 0x31 (`0x6e9e00`) also says yes when the jump target is a markup of type 22; no mask bit; detail `work/ws/stage_veinreach/README_veinreach.md` | `8b886c0a0000` / `e946a7b50090`, rest JSON | tested in game 2026-12-30 (one vein) |
| ours.shadowshot | 0x6c1e01 20 | TU (0x823beb40) | DLC 2: thralls shot dead with the shadow power fall and get up again instead of bursting. A gun has a second bullet for slow motion with more damage and a damage type the thralls do not regenerate from; the PC picks it by Lara's adrenaline, which the doppelganger does not have | shadowshot / B366 (provisional) | weapon query 0x38 asks the predicate 1047 (`0x765600`, `up.s2.pred`): the shadow power in doppelganger mode, else Lara's bit as before; no code, no mask bit; detail `work/ws/stage_shadowshot/README_shadowshot.md` | JSON | tested in game 2026-12-30 (damage and burst as on the Xbox) |
| ours.shadowcam | 0x5e80a9 11, `.tuclb` 0x1244580 15 | TU (0x822acdd0) | DLC 2: while the doppelganger aims with the shadow power the camera stays far away, on the Xbox it goes close to her (mode 0x34). The PC picks the slow-motion mode by Lara's adrenaline | shadowcam / B367 (provisional) | the mode choice of the camera manager (`0x5e7fe0`) asks the predicate 1047 like `ours.shadowshot`; Lara's flags stay in eax for the code behind; no mask bit; the camera that swings behind her at the shadow strikes is the same on the Xbox and not touched; detail `work/ws/stage_shadowcam/README_shadowcam.md` | `8b81fc0100008bc8c1e91b` / `e8d2c4c500909090909090`, rest JSON | tested in game 2026-12-30 (same as the Xbox) |
| ours.lightorder | 0x504e6d 7, 0x504367 9, `.tuclb` 0x1244590 646 | PC fix (the Xbox shaders take 7 lights of any kind) | DLC 2, throne room cutscene: the light on Natla's chair and on the doppelganger flickers. Four shadow lights reach them, a PC shader takes three, and the order of the light list, which changes from frame to frame, decides which one is left out | lightorder / B368 (provisional) | set builder `0x504cc0`: a model that would lose a light gets its list in a fixed order; a shadow light without a shadow place takes a free plain place and is drawn without a shadow; slot distributor `0x5042b0`: it goes to a plain slot. A draw where every light has a place keeps the same bytes, level geometry keeps every light it had; no mask bit; detail `work/ws/stage_lightorder/README_lightorder.md`, ENGINE 17.6 | JSON | tested in game 2026-12-30 (throne room, no flicker) |
| ours.tu77bd80 | 0x77be4c 1, 0x77bfb8 4, 0x83dc60 10, 0x83dc6c 20 | TU | DLC 1: weapon kind 5 = the golden shotgun (DLC 1 reward 219); the TU function 0x8247dbc0 has a sixth case, retail 0x82478168 and PC 1.1 stop at 4; in game 2026-12-07 (fork, DLC 1) with the entry the golden shotgun shows its own HUD icon | tu77bd80 / B289 | HUD weapon icon 0x77bd80 (TU 0x8247dbc0): kind 5 -> `wp_dlc_gold_shotgun` instead of the default `wp_handgun` (the name picks the icon); compare 4 -> 5, sixth table entry in the int3 padding after the table, case + name in the `.text` zero tail; bytes below | JSON | tested in game 2026-12-07 |
| ours.fin1008 | 0x1239c70 16, 0x1239d04 4, 0x1242020 1, 0x1242d70 518 | TU | DLC 2: finisher Y on a downed thrall misses / overshoots on PC 1.1 (issue #60: 340..660 units, up to 345 past the target); TU record 1008 = enter / empty / tick (retail and PC: slot 4 only), TU record 1015 slot 2 = ThrallFatalityEnd; the TU code has no doppelganger test, so every finisher changes | fin1008 / B293 | finisher Y as the TU: records 1008 / 1015 of the `.tuext` state table, enter / tick aim the anim channel at the targeter-7 target every frame, exit kills a target still held; code in `.tufin`; switch fin mask bit 6; text below | JSON | offline / to test (exe) |

`ours.k13a` bytes (64 B at 0x5d5930; identical to the run-time patch the fork wrote on 2026-11-30; the catalogue
builder checked both):

```
original 56578b7c240c8bcf33f6e8018afeff83f815750ea194f0e7008b48508bb1c005000085f67508e845feffff5f5ec35f8bc65ec3cccccccccccccccccccccccccc
patched  56578b7c240c8bcf33f6e8018afeff83e81583f80277208b0d94f0e7008b49508bb1c005000085f6740d69c0a000000003f08bc65f5ec3e834feffff5f5ec3cc
```

**K13 upstream vs ours** (B270 code read with capstone, 2026-12-01): upstream hooks 0x5d593f (`cmp eax,0x15; jne` ->
`jmp 0x123f520`); its `.tuext` code picks 0 / 0xa0 / 0x140 for 21 / 22 / 23, else back to 0x5d5952 (flag switch), and
adds `[P+0x5c0]` - the same result as the TU and as `ours.k13a`. Difference: upstream also tests `[0xe7f094]` and
`[[0xe7f094]+0x50]` for null (then the flag switch); ours, like the retail type-21 path, does not. Same effect in play.
K13b: upstream 0x759b74 -> `.tuext` 0x123f74f: 15 / 22 / 23 -> 0x759b79, else 0x759b9e - same types and targets as
`ours.k13b`. The two pairs are alternatives (`conflicts` in the JSON); `check` reports the unused one as `replaced`.

**Segment step 0x6fe790 (`ours.tu6fe790`, 2026-12-01)**: TU 0x82400598 returns -1 (no neighbour segment) when the box
flag 0x400000 is set or the box's markup type (getter 0x5be340) is 22; the PC tests only the flag. Upstream has this
since B159 inside `up.s7.wallrun` (hook 0x6fe798 -> `.tuext` 0x123f586, code read 2026-12-01: `test esi,0x400000; jne
0x6fe7a0; mov ecx,edx; call 0x5be340; cmp eax,0x16; je 0x6fe7a0; jmp 0x6fe7a5` - the TU logic). Taking that stage into
`ours_b138` would bring the whole `up.sections` payload, so `ours.tu6fe790` is our own variant without a new section:
the 8 bytes `test esi,0x400000; je 0x6fe7a5` at 0x6fe798 become `call 0x83dee8; jne 0x6fe7a5; nop`, and a 22-byte cave
in the zero tail of `.text` (0x83dee8, between the `lighttex` cave ending 0x83dee0 and the `soundplex` counters at
0x83df00; zero in the Steamless, B138 and B270 exes, no fork run-time patch address there) sets ZF: flag set -> `xor eax,eax; ret`,
else `mov ecx,edx; call 0x5be340; cmp eax,0x16; ret`; ZF 1 falls into 0x6fe7a0 (`or eax,-1`). edx (box) and esi are
kept, eax / ecx are reloaded on both paths. The bytes were decoded and the branch targets checked by a fork workspace
script (not included); the catalogue holds the result. Same hook site as `up.s7.wallrun`, so the two are alternatives
(`conflicts`). The two inlined copies of the step (0x7097cb / 0x709894, TU 0x82400bc0) are corner sites the fork
handles at run time (type 22 skips the angle); they are not in this catalogue.

**Box class 0x5e7db0 (`ours.tu5e7db0`)**: its only caller 0x5e8295 (in 0x5e8210, thiscall) stores the result at
`[this+0x58]` and sets byte `+0x7d`; +0x58 is the camera mode of the camera manager 0xe804f0 (fork ENGINE 22: TU mode +0x54
= PC +0x58), read by offset match, not live. TU type 22 -> 0x3d = camera mode 61, one of the TU climb modes 60..63 of
the doppelganger camera settings (TU DTP 21237; the PC settings DTP 20 has no entry for 58..63).

**Chunkdoll limit 8, combat section `.tucmb` (`ours.combat`, B294, 2026-12-10)**: chain stage 38 `combat`
(`work/ws/stage_combat/patch_combat.py IN OUT`, IN = B289 `746e02d9`, OUT `85e9e2cce9f189462c3549a4728f26ed`, profile `b294`)
adds the section `.tucmb` (VA 0x1243000, 0x1000, RWX, raw 0x62d000) for the combat parts of the TU, each behind its own bit
of the mask dword 0x1243000 (file offset 0x62d000, marker `CMB1` at 0x1243004, default 0x04; mask 0 = the B289 behaviour on
every path). It uses nothing in `.tufin` and nothing in `.tuext`: the fin mask 0x1242020 stays 0x3f, records 1008 / 1015 stay
retail. Detail and test list: `work/ws/stage_combat/README.md`.

- Header: NumberOfSections 10 -> 11 (0x400106), SizeOfImage 0xE43000 -> 0xE44000 (0x400151), section header 11 at 0x400388.
  The first two are sites of `up.sections` too; the entry names `takes_over: ["up.sections"]`, so `check` reads both entries
  as patched on this exe and `ours.combat` as original on every exe from before it (rule below).
- bit0 / bit1: reserved, clear (a first draft held states 1008 / 1015 there; kept free so bit2 keeps its number).
- bit2 (on), 0x696fa8 (7 bytes): `cmp dword ptr [0xecfc70], 4` -> `jmp 0x1243200` + 2 x `int3`; at 0x1243200 (33 bytes):
  `test byte ptr [0x1243000], 4; je; cmp dword ptr [0xecfc70], 8; jmp 0x696faf; cmp dword ptr [0xecfc70], 4; jmp 0x696faf`.
  "Create chunkdoll" 0x696f90 refuses while the global count is at the limit; retail 0x823769a0 compares with 4, the TU
  0x823766c0 with 8 (0x82376700 `cmpwi r11, 8`). The count has no array behind it (only `inc` 0x6970b8 and `dec` 0x696e5c).
  eax (the chunkdoll object id used at 0x696fc7) is not written; the kept `jl` at 0x696faf decides as before. With
  `up.chunk` (stage 32): the lock guard at 0x697067 runs after the limit, for every chunkdoll; 8 x 14 = 112 piece bodies of
  the 405 in the physics pool at most (the fork measured 13 / 405 in use when the hall02 crash of 2026-11-07 happened).
- free data 0x1243008..0x1243200 and free code 0x1243221..0x1244000 (3551 B) for later combat parts, each with the next
  free bit.
- The finisher Y (state 1008 enter / tick) and the 1015 exit (ThrallFatalityEnd) are the stage `fin1008` of upstream PR #64,
  planned as stage 39 on top of this one. Its sites (0x1239c70 16 B, 0x1239d04 4 B, 0x1242020 1 B, 0x1242d70 518 B, data
  0x1242d60 12 B) share no byte with this stage, and its script runs unchanged on this output except for the input md5
  (offline: output `58129c149895a20e09cd371d8cdb1b1e`, byte-identical to this stage applied on top of #64's output;
  `check_fin1008.py` all MATCH, `emu_fin1008.py` 18 / 18 once its emulator maps the image up to 0x1244000).

Offline proof (2026-12-10): asserts on the input md5, on the fin mask, the two records (retail) and the compare context;
`.tufin` and `.tuext` byte-equal before and after; a second run gives the same md5; the gate
`work/ws/stage_combat/check_combat.py B289.exe NEW.exe` (capstone only) passes 19 / 19: changed bytes only at the header
fields, the compare and the new section, `.tufin` / `.tuext` untouched, records 1008 / 1015 retail; the 33 code bytes decode
without gaps, no call / ret, every jump goes to own code or back to 0x696faf; the entry starts with its mask test; a walk
over the decoded limit code for masks 0x00 / 0x03 / 0x04 / 0x07 / 0xff and count 0..9 gives B289 `count < 4` and the stage
`count < 8` (bit2 set) / `count < 4` (bit2 clear), eax untouched; no branch in `.text` targets 0x696fa9..0x696fae.
`state1008_check.py` (#61): all required sites MATCH. `exe_patches.py check` reads the B294 exe as profile `b294` (no
unknown), B289 as `b289` (`ours.combat` original); `diff` B289 -> B294: every range catalogued. Not run: `rebuild.py catena`
(inputs of the earlier stages not present). Not in game yet.

**Punch combo hit list (`ours.state1004`, B297, 2026-12-10)**: chain stage 40 `state1004`
(`work/ws/stage_combat/patch_state1004.py IN OUT`, IN = stage 39 `58129c149895a20e09cd371d8cdb1b1e` = #64 on B294, OUT
`db5b55ed1c59cabb322bc3a5a607e5f1`, profile `b297`) writes record 1004 slots 0 / 1 of Lara's state table copy (`.tuext`
0x1239c1c, `20e07500 00000000` -> `00332401 12332401`; slot 2 0x75e060 stays) and 115 bytes of code at 0x1243300 in `.tucmb`,
mask 0x04 -> 0x44 (bit 6). Both entries start with `test byte ptr [0x1243000], 0x40`; bit clear: slot 0 jumps to the PC
enter 0x75e020, slot 1 returns. Bit set = TU 0x8245efc8: parameter 0x415 through 0x783f50 / 0x784c20; not set (or no node)
-> clear 0x6e6950 on the player and count it at 0x124300c; then `jmp 0x7036c0` as the PC enter. No header change, nothing in
`.text` / `.tufin`; 0x1243008 and 0x1243240..0x12432ff stay free for the proposed `combat2` (bits 3 - 5). Detail, code and
test list: `work/ws/stage_combat/README_state1004.md`. Offline proof (2026-12-10): `check_state1004.py IN39 NEW` 25 / 25,
`emu_state1004.py IN39 NEW` 34 / 34 (unicorn), a second run gives the same md5; `exe_patches.py check`: stage 40 = `b297`
with no unknown entry (`ours.combat`, `ours.fin1008`, `ours.state1004` patched), stage 39 `b293`, B294 `b294`, B289 `b289`;
`--selftest` 23 / 23; `diff` stage 39 -> 40: 3 ranges, all catalogued. `takes_over` judges the unknown sites of an entry
as `check` does (section md5 without the hex sites of later entries), so `up.sections` stays patched on stages 39 / 40.
In game 2026-12-10 (exes 38 + 39 + 40): combo X X X X chains, every punch hits, 0x124300c up once per combo record.

**Melee splash main target, impulse gate, hit speed (`ours.combat2`, B298, 2026-12-10)**: chain stage 41
`combat2` (`work/ws/stage_combat/patch_combat2.py IN OUT`, IN = stage 40 `db5b55ed1c59cabb322bc3a5a607e5f1` = `state1004`
on stage 39, OUT `1148411a7f5e0c3210b1e01b08bce30b`, profile `b298`) puts 147 bytes of code at 0x1243240 in `.tucmb` (behind
the stage 38 code, below the stage 40 code 0x1243300) and sets bits 3 / 4 / 5 of the mask (0x44 -> 0x7c). No header change,
nothing in `.tufin` / `.tuext`; the stage 38 code / site, the stage 40 code, record 1004 and the count cell 0x124300c and
upstream's F4 site 0x6e68dc byte-equal. Detail, code and test list: `work/ws/stage_combat/README_combat2.md`.

- bit3, splash main target: 0x6e692d `call 0x69f1e0` -> `call 0x1243240` (bit set: instance of the handle CM+0x48 through
  0x5b39d0 into 0x1243008, else 0; then `jmp 0x69f1e0`, return 0x6e6932 as before); 0x69f224 `cmp esi, edi; je 0x69f7ed`
  (8 B) -> `jmp 0x1243261` + 3 x `int3`: self test, then `cmp edi, [0x1243008]` only in a call whose return address
  `[ebp+4]` is 0x6e6932. TU 0x823e1220 passes the instance as an 18th argument and 0x8237ae88 skips it at 0x8237af64; the
  nine other TU callers pass 0.
- bit4, impulse gate: 0x7192da `lea edx, [esp+0x20]; push edx` -> `jmp 0x1243287`: `[[ebx+0x10]]+4` bit 0x400000 -> 0x719398
  (no impulse 0x91), else the two moved instructions and back to 0x7192df. TU 0x823e1870..0x823e1884 (no null tests there,
  none here).
- bit5, hit speed: 0x719169 three `push 0` -> `jmp 0x12432ac` + `int3`: `push 0; push (int) A+0x14; push (int) A+0x10`
  (`cvttss2si`, truncation as the TU's `fctiwz` at 0x823e169c / 0x823e16ac), back to 0x71916f. Not ported: the TU's type-27
  substitute record `[CM+0xc8]` (0x823e160c..0x823e1674).
- Catalogue: the section site has the same va / len as the ones of `ours.combat` and `ours.state1004` with another md5; the
  entry names `takes_over: ["ours.combat", "ours.state1004"]` (both earlier sections read patched while this one is; this one
  reads original while the section is the stage 40 or the stage 38 one).

Offline proof (2026-12-10): `check_combat2.py IN40 NEW` 28 / 28 (changed bytes only at the declared places, frozen ranges
incl. the stage 40 code / cell / record, data area, decode without gaps, branch targets, one call 0x5b39d0, mask test first
in every part, sites, no branch into a replaced site); `emu_combat2.py IN40 NEW` 48 / 48 (unicorn on both images, masks on /
off, bit 6 on / off); `emu_state1004.py IN39 NEW` 34 / 34 (record 1004 slots on the stage 41 exe); a second run gives the same
md5; `exe_patches.py check`: stage 41 = `b298` with no unknown entry (`ours.combat`, `ours.fin1008`, `ours.state1004` and
`ours.combat2` patched), `ours.combat2` original on stage 40 (`b297`) and 39 (`b293`); `--selftest` 23 / 23; `diff` stage
40 -> 41: 6 ranges, all catalogued. In game 2026-12-10: bits 3 - 5 set = thralls stay on their feet (no 0x91), hits with
attack force (msg+0x44 200 / +0x48 1); mask 0xc4 = 0x91 on every punch, msg+0x44 0 / +0x48 0; bit 3 not hit in a group yet.

**HUD weapon icon 0x77bd80 (`ours.tu77bd80`, 2026-12-07)**: the function that names the weapon in Lara's hand for
the HUD (`uigamedata`; the HUD shows no text, the name picks the weapon icon) switches on the weapon kind (byte +4 of
the weapon data). PC 1.1 and the retail exe compare with
4 (`cmp eax,4; ja 0x77bf35; jmp [eax*4+0x77bfa4]`, five cases `wp_uzi`, `wp_shotgun`, `wp_assault_rifle`, `wp_tranq`,
`wp_speargun`); the TU compares with 5 (TU 0x8247dc94) and its sixth case (0x8247dd10) names `wp_dlc_gold_shotgun`, the
only code reference of that name in the TU image. On PC 1.1 kind 5 takes the default branch 0x77bf35, which returns
the preset `wp_handgun`: the HUD shows the pistols' icon while the golden shotgun is in hand. The entry needs no new section:

- 0x77be4c: the compare's immediate 4 -> 5 (`83 f8 04` -> `83 f8 05`).
- 0x77bfb8: the sixth table entry (`60 dc 83 00` = 0x83dc60) in the int3 padding right after the five-entry table
  (0x77bfb8 .. 0x77bfbf; the next function starts at 0x77bfc0). No branch lands in it, and the table address has one
  reference, the `jmp` at 0x77be53 (byte search and rel32 scan of the Steamless exe).
- 0x83dc60 (10 bytes): `push 0x83dc6c; jmp 0x77bf6a` (`68 6c dc 83 00 e9 00 e3 f3 ff`). 0x77bf6a is the common tail
  where every original case continues after pushing the address of its name; 0x4a2a90 there copies the `const char *`.
  The original cases push a stack buffer they filled, this case pushes a constant: the same single push.
- 0x83dc6c (20 bytes): `wp_dlc_gold_shotgun` and its NUL; it ends at 0x83dc80, where the `up.dlc2data` cave starts.

0x83dc60 .. 0x83dc7f is zero and unreferenced in the Steamless, build_exe.sh, B138, B270, B274, `ours` and `ours_b138`
exes and in the exe of the draft stage 37 `padshadow` of #47 (on stage 36); the GOG exe after `gog_exe_normalize` equals the Steamless exe.
The first zero byte of that run (0x83dc5f) is left alone. Offline proof: `tools/exe_patches.py build` with this entry on
the `ours_b138` and the `b274` profile (md5 `ba0568fb46a6c9f9b6ef1f5bfb7b53a3` and `746e02d9da5cb2237d45f9ce26681fbd`);
`diff` against the profile exe = exactly the three ranges of this entry; the new case decoded and followed to the name
and to 0x77bf6a. In game 2026-12-07 (fork, DLC 1, the `ours_b138` exe with this entry): the golden shotgun, the
pistols and the shotgun each show their own HUD icon. The fork's run-time form of the same logic (a six-entry copy of
the table in plugin memory, 2026-12-06) refused the changed bytes in that run, so the icon came from the exe alone.

Upstream chain stage 37 `tu77bd80` (`work/ws/b289_hudicon/patch_tu77bd80.py`, B289) writes the same bytes on the B274
exe: it asserts the input md5, the five-entry table and its single reference, and that 0x83dc5f..0x83dc7f is zero and
unreferenced. Output `746e02d9da5cb2237d45f9ce26681fbd` (profile `b289`) = the fork's build of `b274` + this entry above;
`rebuild.py catena` reproduces it from the Steamless output. Not played yet with our exe.

**Finisher Y, state 1008 / 1015 (`ours.fin1008`, 2026-12-10)**: on PC 1.1 and the retail Xbox, player state 1008
(record `{1008, 0, 0, 0, 0, 0x76d9a0, 0}`) has only slot 4, which stores the facing and the target point in
gameTracker +0x1270 / +0x1260; the leap is the animation's root motion and misses or overshoots a downed thrall. The TU
record (0x82758940) is `{0x3f0, enter 0x8245f7b0, 0, empty 0x82455a38, tick 0x8245fa40, 0, 0}`: enter takes targeter 7
(`up.s4.slot7` data) and keeps its handle, enter and tick aim the anim channel of the machine's section at the target
every frame (mode 3 `{face, point, n * 100 | frame count}`, mode 2 while the gameTracker +0x31c busy test holds). TU record
1015 slot 2 (0x8245fe58, "ThrallFatalityEnd") kills a target still held in CM+0x48 (death switch, kind 0) before the
retail clear. Chain stage 39 `fin1008` (`work/ws/b293_finisher/patch_fin1008.py`, B293, on stage 38 `combat`) ports the three handlers to x86
with the PC equivalents of every TU callee (targeter 0x71c9a0, FaceTarget 0x76a750, n 0x75f3e0, channel writers
0x438d00 / 0x438dc0 / 0x43e480, death switch 0x641650, clear 0x6e66d0):

- 0x1239c70 (16 B): record 1008 slots 0..3 of the state table the game uses (`.tuext` 0x1238d00, push at 0x768b99) =
  enter 0x1242d71, 0, empty 0x1242d70, tick 0x1242dcb. Slot 4 keeps the retail 0x76d9a0 (deviation D1: the TU drops it,
  but it also rewrote state 231, which reads that blackboard; TU state 231 is not ported, `docs/ENGINE.md` 12.2).
- 0x1239d04 (4 B): record 1015 slot 2 0x75e0f0 -> exit 0x1242f09 (it tail-jumps to the retail clear).
- 0x1242020 (1 B): fin mask 0x3f -> 0x7f, bit 6 = this entry; cleared at run time, enter / tick do nothing and the exit
  is the retail clear.
- 0x1242d70 (518 B): the code; data (machine, object, id of the kept handle) at 0x1242d60..0x1242d6b, zero in the file.
  The TU keeps the handle in machine +0x4f4 / +0x4f8, which on the PC are other fields.

The retail table 0x8b0a50 (unused by the game) is not touched. Offline proof: `check_fin1008.py` all MATCH (DIFF on the
input stage 37), `emu_fin1008.py` 18 / 18 (unicorn; real PC channel writers and 1015 clear, stubs for the non-leaf
callees; harness sanity: four mutated copies fail 1..5 scenarios, stage 37 fails all 18), `rebuild.py catena` reproduces
`97de9ef2` on B289. Renumbered to stage 39 on B294 (only the input md5 changed): output `58129c14`, `check_fin1008.py` all
MATCH, `emu_fin1008.py` 18 / 18 (it now maps the image up to its end, `.tucmb` included), `check` reads it as profile
`b293` with no unknown entry, `diff` B294 -> B293 = the 4 sites of the entry. The fork's run-time translation of the same handlers (issue
#60, PR #61) landed and killed 5 / 5 finishers in game on B289; the exe form is not played. Detail and test list:
`work/ws/b293_finisher/README.md`.

**Type-22 attach drop K2 (`ours.k2fix`, stage 43, 2026-12-12)**: found by @joeyxo-rgb (upstream PR #77). Stage 7 (S7d,
site 0x707fc8 -> stub 0x123f5cb in `.tuext`) lowers the attach z of a type-22 TNode by K2 (`subss xmm2, [0x123d9b4]`, only in
the `cmp eax, 0x16` branch; K2 has no other reference). The TU reads that constant with `lis r9,-0x7df8; lfs f0,-0x1a54(r9)`
(0x823fddc4 / 8) and subtracts it at 0x823fde04 (`fsubs f12,f13,f0`): the displacement 0xe5ac is signed, so the TU word is
0x8207e5ac = 0x43ed099a = 474.075. `stage7_src.py` read it unsigned (0x8208e5ac, inside `.pdata`, 0x40018d08 = 2.024233).
Chain stage 43 `k2fix` (`work/ws/stage_k2fix/patch_k2fix.py IN OUT`, IN = stage 42 `c0730dfb0d935923576b699aead53b61`, OUT
`3c500b5fc9c73f88fb74c979f57bd7a5`, profile `stage43`) writes that one word (file 0x6279b4, `08 8d 01 40` -> `9a 09 ed 43`)
and nothing else; stage 7 is left as it is so that the md5s and input asserts of stages 8..42 stay. No mask bit (a constant
cannot be switched without code). Offline proof (2026-12-12): `check_k2fix.py IN42 NEW --tu tru_patched.bin` 18 / 18 (only
the 4 bytes changed, K2 = 474.075, K1 unchanged, the stub decodes, one K2 read behind the type-22 test, one reference in
the file, the TU proof); on the stage 42 exe 16 / 18 (K2 value and changed bytes FAIL, as expected); two mutated copies (a
second K2 reference, the subss pointed at K1) fail. `exe_patches.py check`: stage 43 = `stage43` with no unknown entry,
`ours.k2fix` original on stage 42 (`b299`); `diff` stage 42 -> 43: 1 range, catalogued. In game: PR #77 reports the same
word played on the contributor's installed exe (Steam, 2026-12-12); the chain exe of stage 43 is not played.

**Shadow power from the pad (`ours.padshadow`, stage 47, 2026-12-12)**: the TU shadow update S_Update `0x823d7a10` reads the
controller-0 input record table `[[[0x8286dd90]+0x18]]` (stride 0x30) at `0x823d7b6c..0x823d7b98`: record 141 (+0x1a70) bit 4
(held), else record 145 (+0x1b30) bit 4; no focus, input-enabled or null test. TU generalbank DTP 48 binds 141 / 145 (set 17)
to pad sources 32 / 33 = pad codes 7 / 6, which the pad decoder (PC `0x484b70`, tables `0x844e40` / `0x844e78` = TU
`0x82056b88` / `0x82056bc0`) makes from XInput RIGHT_SHOULDER (0x0200) / LEFT_SHOULDER (0x0100). On the PC the same
sources (same descriptors) feed only the set-1 actions 22 / 21 (PC DTP 47), i.e. records 22 (+0x420) / 21 (+0x3f0) of
`[[[0xa02b68]+0x18]]`; `0x484b70` calls XInputGetState (`[0xa02b8c]`) with no focus test, and GetForegroundWindow is not in
the import table (only the shadow module's `sh_held` resolves it). Chain stage 47 `padshadow`
(`work/ws/stage_padshadow/patch_padshadow.py IN OUT`, IN = stage 46 `ff579bbe84db3413b6e8e6a8b2b8bb48`, OUT
`7c2b414cb52a98e2d877d8efebc1b4e0`, profile `b308`): the call `0x123df5c` (`e8 cc fc ff ff` -> `e8 1f 50 00 00`, `movzx ebx,
al` kept) goes to `ps_held` at `.tufin` `0x1242f80` (67 B, after the stage 39 code that ends at `0x1242f75`): `sh_held()`
(Shift, its focus test kept, since GetAsyncKeyState is system wide) -> 1; else `[0x8ab4e6]` (input enabled, as the PC's
player-control readers of the table test it) and the three pointer levels non-null, then record 22 bit 4, else record 21
bit 4. `sh_held` and the `loge` call of it (`0x1240f25`) keep their bytes; no mask bit; the free-space check covers only the
67 B block (zero, no absolute reference, no rel32 branch into it in stage 46; the `.tufin` tail 0x1242f76..0x1243000 is zero
in every chain exe from stage 30 to 46). It replaces the draft stage 37 of #47, which took stage 36 as input, placed its code at
`0x1242d10` (inside the run of the later `fin1008` and the area `patch_aa_mask.py` asserts) and kept the focus test on the
pad path. Offline proof (2026-12-12): `check_padshadow.py` 25 / 25, `emu_padshadow.py` 25 / 25 (stage 46 as NEW: 2 / 4 and
15 / 25; a copy with the focus test on the pad path, one with the held bit 0x10 and one reading record 20 fail too),
`inputmap_evidence.py` 4 / 4; `check` reads stage 47 as `b308` with no unknown entry and stage 46 as `b304`; `diff` 46 -> 47 = 2
ranges, catalogued. Not played.

## Profiles and the tool

```
python -I tools/exe_patches.py check EXE [--json OUT]                 # state per entry; exit 0 = all known
python -I tools/exe_patches.py diff OLD_EXE NEW_EXE [--json OUT]       # changed ranges -> entry or "new (candidate)"
python -I tools/exe_patches.py list                                    # entries, profiles, Needed for / origin counts; exit 1 = Needed for missing
python -I tools/exe_patches.py --selftest                              # synthetic PE, 23 checks
```

The tool only reads exes. A profile names the entries of one reference exe and its md5; `check` names the profile an
exe matches (`b274` = the unpublished B274 exe `eee91f78...`). Each profile was rebuilt in our fork byte for byte (see
"Reference executables"). The JSON was generated in the fork from the exe compare (Steamless -> B270) and the stage
table of `CATENA.md`; the generator is not part of this repository, so new entries are added to the JSON by hand and
checked with `list` (Needed for) and `check` / `diff` (bytes, against an exe that holds them).

Sites longer than 256 bytes (the four new sections, the `dlc2data` cave) are kept as md5 only; `check` compares them by
md5. A later entry may write inside one of those sections with its own hex sites (`ours.fin1008` in `.tuext` /
`.tufin`): `check` puts such a site back to its `orig` bytes, where it reads as patched, before it compares the section
md5, so the section entry and the later entry are both recognised; any other changed byte in the section still reads as
`unknown`. A site in a section the exe does not have reads as `original`. `requires` names entries that must be in the same exe (e.g. every hook into a new section needs `up.sections`);
`conflicts` names alternatives on the same site, and `check` reports the unused side as `replaced`.

`takes_over` names an earlier entry whose header fields a later entry rewrites at the same va and length (one more new
section moves NumberOfSections / SizeOfImage again; `ours.combat` over `up.sections`). `check` then reads such a site of
the earlier entry as patched while the later entry's twin site is patched, and the later entry's twin site as original
while it holds the earlier entry's original bytes (an exe from before both). Every other byte keeps its own state, so a
section count no entry writes still reads as `unknown`. The same holds for a section site (`ours.state1004` over
`ours.combat`, `ours.combat2` over both: a later stage adds code to an earlier stage's section): the earlier section reads as patched while the later
one is, the later one as original while the section is the earlier entry's patched one; a section no entry writes stays
`unknown`.

### Building an exe from the catalogue

```
python -I tools/exe_from_catalogue.py cover [--profile P]                  # per entry: hex bytes, md5-only bytes
python -I tools/exe_from_catalogue.py harvest REF.exe STORE.json [--profile P]   # long ranges of an exe of P
python -I tools/exe_from_catalogue.py build IN.exe OUT_DIR [--profile P] [--partial]
                                      [--recipe RECIPE.json [--pack11 PACK11.000] | --store STORE.json]
python -I tools/exe_from_catalogue.py --selftest                           # synthetic PE, 19 checks
python -I tools/exe_range_recipe.py make IN.exe RECIPE.json STORE.json [STORE.json ...] [--pack11 PACK11.000]
python -I tools/exe_range_recipe.py stats RECIPE.json [--exe IN.exe] [--pack11 PACK11.000] [--json OUT]
python -I tools/exe_range_recipe.py --selftest                             # synthetic data, 19 checks
```

`build` writes every site of a profile in chain order onto the Steamless exe (the GOG exe and the Steamless output made
without `--realign` are recognised by md5 and turned into it in memory) and compares the result with the profile md5.
The hex sites come from the catalogue; the long ranges (the six new sections and the `dlc2data` cave, 8 ranges, 62 341
bytes for profile `b318`) come from a store that `harvest` reads from an exe of the profile (e.g. the output of
`rebuild.py catena`), each range checked against its catalogue md5. The store is game-derived (it also holds tables the
stages copy from the exe itself) and is never committed; `harvest` and `build` refuse paths inside the repository.
Without a store, `--partial` shows what the catalogue alone gives: on every profile from `build_exe_sh` to `b318` the
catalogue-only exe differs from the stage exe inside the long ranges only.

**Recipe instead of a store.** `docs/data/exe_range_recipe.json` describes every version of every long range of the 34
chain profiles as pieces: `hex` (bytes the port wrote), `zero`, `copy` (offset, length and md5 of a stretch of the
input exe, the Steamless output `56d1ce2d`: code and tables the stages moved or extended), `ref` (a stretch of an
earlier range of the recipe: later versions of a section and the `fin1008` code that overlaps `.tufin`) and `dlc` (the
96 bytes stage `fin` takes from DTP 22497 of `player_tru_dlc2_extension.drm` in the player's `pack11.000`: fields read
big-endian at fixed offsets, written little-endian). Every copy and dlc piece carries its md5 and every range is keyed by
the md5 of its bytes, so a build either gives exactly the stage bytes or stops. With it, `build --recipe ... --pack11 ...`
makes every profile from the player's exe alone (Steamless output with or without `--realign`, or the GOG exe): no
stage exe, no store, no kit patch. `exe_range_recipe.py make` writes the recipe from stores (one per profile) and the
input exe; a copy needs 16+ equal bytes, and `make` refuses a recipe whose hex still holds a run of 16+ bytes of the
input exe. Without `--pack11` the fin values stay in the recipe as hex (variant for a build without the DLC files).
A new section without bytes in the file (`.tuanm` of stage 54) is only a header, which the catalogue has as hex: such a
stage adds no range, its profile names the same ranges as the stage before.

**In the installer.** `scripts/install_dlc.py` makes the port's `tru.exe` this way (`ExeBook` of
`tools/exe_from_catalogue.py`): the md5 of the kit's exe entry names the profile, the player's Steamless output (with or
without `--realign`) or GOG exe is the input, the values of stage `fin` come from the player's `pack11.000`. The result is
written only with the md5 the kit names. The kit then carries no exe bytes (kit format 4: `{rel, md5, size, profile}`). A new
chain stage therefore needs its profile in the catalogue **and** the recipe before a kit names it; the kit builder writes
an exe patch only for an exe that is no profile yet. See [INSTALLER.md](INSTALLER.md) "Where tru.exe comes from".

## Run-time patches in the fork

The fork applies much of the same TU logic at run time (memory patches, not part of this repository). Those patches
check the bytes of every site before they write and refuse on a mismatch, so they do not mix with the `up.*` entries
that sit on the same sites (wall run, shadow combat, shadow power, player switch, doppelganger tables). One point
matters for this repository too: **the targeting slot numbering differs** - the upstream stage renumbers slot 6 -> 7
(`up.s4.slot7`), the fork maps TU slot 6 to slot 7 at run time; use one side only. The `ours_b138` profile was chosen
because it touches none of those sites (only the B274 constant overlaps a read-only check).

## Candidates (no evidence yet, not patched)

TU functions next to the DLC areas (ranking of the fork's TU diff) that no entry and no fork run-time patch covers. Kept
in the JSON as `candidates`; one moves into the catalogue only with evidence that DLC data or a game test need it.

| TU | Retail / PC | Kind | What | Needed for | State |
|---|---|---|---|---|---|
| 0x823e0568 | - / - | new function (124 B), TU callers 0x823e0758, 0x823e07d8, 0x823eca24 | bool predicate: doppelganger flag `[[0x829892b0]+0x1244]` -> bit 1 of `[[tracker+0x508]+4]`, else CM +0x1fc bit 20; then bit 7 of the u16 `[[obj]+0x40]` | DLC 2 by code (doppelganger branch) | what it gates not identified; no PC twin |
| 0x82451de0 | - / - | new function (132 B), TU callers 0x8246dd8c, 0x8246dda0 | object `[r3+0]` passes 0x8227b430, then a timer test (GameTracker word +0xcc scaled minus obj +0x34 below a limit) | unknown | callers not identified |
| 0x823a3d20 | 0x823a4098 / - | changed, open (markup / navigation) | two new blocks (68 / 76 B) with GameTracker and player tracker reads | unknown | PC twin not determined |
| 0x824a28c0 | 0x8249ced0 / - | changed, partial (player / chart) | 2028 B rewritten block | unknown | not read |
| 0x8240a430 | 0x824077e0 / 0x716f30 | changed, partial (player / chart) | 220 B new block | unknown | not read |
| 0x8225de30 | 0x8225fbc8 / - | changed, open (enemy / combat) | 1716 B changed block | unknown | not read |
| 0x8233b580 | - / - | new function (1452 B, enemy / combat) | enemy jump animation alignment | unknown | callers not identified |
| 0x82406390, 0x823c3eb8, 0x823c6790 | 0x82403850 / 0x716860 | list 7 -> 10 | receiver list `[0x829ca648]` (in `up.s4.tm10` as constants; the fork at run time) | DLC 2 via `up.s4.tm10` | the 3 extra TU objects unidentified |

Settled on 2026-12-01: the "index 6 -> 7" of fork ENGINE 14.1 (TU 0x8245fde8 / 0x8246f280, PC candidates 0x765a00 /
0x76d9a0) is `up.s4.slot7` (sites 0x765a0d / 0x765a29 / 0x76d9b6 / 0x71d8c2), handled at run time in the fork.

## Open

- Stages marked "inferred" (s4, s6, s7, fx): the stage exes are not public; `PATCHES.tsv` (written by
  `work/ws/exe_chain/tools/chain_diff.py`, the file itself is not in the repository) names the responsible stage per
  range and would settle them.
- `nullret` and `fmodempty` builds are ranges (B139-B157, B159-B225): no reference exe kept upstream.
- K13b (`ours.k13b`) and TU 0x82400598 (`ours.tu6fe790`): played on 2026-12-01 (DLC 2 to the credits), no targeted
  A/B test yet. TU receiver list
  7 -> 10 (`up.s4.tm10`) is applied by upstream as constants; the TU list has 3 more entries (fork ENGINE 14.1) - check which
  objects before trusting it.
- Needed for `unknown` (`up.laa`, `up.lighttex`, `up.reticle`) and the single DLC 1 entry (`up.soundplex`, file of the
  null node not named): an exe without the entry and a play test of the matching DLC would decide.
- `ours.combat`: the limit 8 / 4 tested in game at the same compare (INVESTIGATION 14), the exe started; open: a fight on
  the B294 exe with mask 0x04 / 0x00 (hall02, 5 and more thralls), test list in `work/ws/stage_combat/README.md`.
- `ours.state1004`: played 2026-12-10 (combo X X X X, every punch hits); the A / B run with bit 6 clear not reported
  (INVESTIGATION 16); other users of state 1004 outside the punch combo (if any) and
  where parameter 0x415 is set in the data were not listed.
- `ours.combat2`: played 2026-12-10 (bits 4 / 5 seen); the exe part of bit 3 (splash) not hit in a group yet
  (INVESTIGATION 17); the TU type-27 substitute record `[CM+0xc8]` is not ported; which
  enemies carry the flag 0x400000 was not listed.
- `ours.tu77bd80`: tables that pick something by weapon kind without a compare (holster, model) were not searched for
  kind 5.
- `ours.fin1008`: that the PC anim system consumes channel modes 2 / 3 during state 1008 as the Xbox does (consumer not
  traced); TU state 231 (0x82464160) not ported, so slot 4 of 1008 is kept (D1); the 1015 exit kill was never reached in
  the fork's runs.
