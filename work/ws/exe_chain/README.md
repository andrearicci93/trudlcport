# Exe chain: how the shipped `tru.exe` is built

The port's `tru.exe` is the Steamless output of the Steam exe v1.1 (`56d1ce2d…`) run through 66 patch stages. Each
stage is a standalone script that asserts the MD5 of its input and output, so the chain either reproduces the
reference exe byte for byte or stops. Stage list and expected MD5s: `tools/chain.py`. Detailed notes:
`CATENA.md`. The bytes each stage writes are catalogued in `docs/EXE_PATCHES.md`. The MD5 of every exe the chain
produced over the git history (stage branches and mask variants included) is in `docs/data/exe_hash_list.tsv`, made by
`tools/build_variants.py` (how to check an exe: `docs/EXE_HASHES.md`).

| Output | MD5 | Stage |
|---|---|---|
| Steamless output (input) | `56d1ce2dffa62f16354063da2df44d5a` | - |
| B270 kit exe | `2b7ee74c37394be208195efd0952cd5f` | 35 `cs2` |
| B274 | `eee91f786b7d198a51de2b2d7c7cddab` | 36 `tu616` |
| B289 | `746e02d9da5cb2237d45f9ce26681fbd` | 37 `tu77bd80` |
| B294 (limit tested in game, exe started): chunkdoll limit 8 in `.tucmb` | `85e9e2cce9f189462c3549a4728f26ed` | 38 `combat` |
| B293 = #64 on B294 (not played): finisher Y states 1008 / 1015 in `.tufin` | `58129c149895a20e09cd371d8cdb1b1e` | 39 `fin1008` |
| B297 (played 2026-12-10): Lara's state 1004 slot 1 (punch combo hit list) in `.tucmb` | `db5b55ed1c59cabb322bc3a5a607e5f1` | 40 `state1004` |
| B298 (played 2026-12-10): splash main target, impulse gate, hit speed in `.tucmb` | `1148411a7f5e0c3210b1e01b08bce30b` | 41 `combat2` |
| B299 (played 2026-12-10): tailoring reset to Medium in the dialog accept case 8, as the TU, in `.tucmb` | `c0730dfb0d935923576b699aead53b61` | 42 `difmedium` |
| stage 43 (build, not played as a chain exe): type-22 attach drop K2 `.tuext` 0x123d9b4 = 474.075 as the TU (#77), one word | `3c500b5fc9c73f88fb74c979f57bd7a5` | 43 `k2fix` |
| B301 (not played): the TU's death chain of the DLC 2 thralls (notifications 33 / 34 / 38, regeneration list, Land, T5) in `.tucmb` | `2b8fe4493979c6b4d555f164d9a28eb7` | 44 `death` |
| B302 (not played): the TU's three changes to the enemy state MeleeAttack (T-M1 / T-M2 / T-M3) in `.tucmb` | `9b92cf01635594c5a9c91c39fd57b61b` | 45 `melee` |
| B304 (not played): the TU's three published climbing fixes (ledge corner, jump targets on vertical segments, edge probe) in `.tuclb` | `ff579bbe84db3413b6e8e6a8b2b8bb48` | 46 `climb` |
| B308 (not played): the DLC 2 shadow power also held with the pad (RB / LB) as the TU, Left Shift unchanged; code in `.tufin` 0x1242f80 | `7c2b414cb52a98e2d877d8efebc1b4e0` | 47 `padshadow` |
| B309 (the same code played 2026-12-12 on stage 46, this exe not played): the TU's hit structures (K-1) and knockback force from the companion hit records of the DLC 2 thralls in `.tucmb` | `dbea1eb7016484c6507cd391919dd7e1` | 48 `hit` |
| B310 (played 2026-12-12): the rest of the TU's dialog accept case 8 (DLC 2 from the game without the outfit selection, new-game block, render-hold clear) in `.tucmb` | `817b2ddc362bb9adc85177b892589704` | 49 `mission` |
| B313 (number provisional, not played): "Continue" after the DLC credits - the checkpoint of an end scene (DLC 2 `dlc2_treasure_room_cine`, DLC 1 record 9459) does not become the save snapshot, in `.tucmb` | `31e73fc7ce89edb1233c24658ef6aa69` | 50 `continue` |
| B317 (number provisional, not played): the game starts on PCs with more than 31 logical CPUs - the CPU count sees at most 8 CPUs there (GetProcessAffinityMask at 0x4a2238), in `.tucmb` | `6751d4f8532d387b5da06d10d5912eea` | 51 `threadcap` |
| B318 (number provisional, played): the title update's camera on the DLC 2 rock veins - type 22 -> camera mode 61 and, while the doppelganger plays, the camera settings DTP 21237 / 21238 when loaded (needs the generalbank DTPs of the data step; without them = stage 51), in `.tucmb` | `c2b13f5faef10b10eae89ae202085c47` | 52 `veincam` |
| B323 (number provisional, not played): main game heap 512 MB instead of 256 MB, against "Out of memory requesting" in DLC 2 after several unit changes, two constants in `.text` | `7f81a6290b3a95c52a8390261ccac922` | 53 `heap512` |
| B328 (number provisional, not played): room for 6000 loaded animations instead of 3000, against the crash when a save of the other DLC is loaded from the game, in the new section `.tuanm` | `6d3a3a2a4997ba9f9a5d59c005d6ca5e` | 54 `animcap` |
| B330 (number provisional, this exe not played): the render device deletes its released resources by index, against the crash at `0x47abb7` while the area loads again after a death, 45 bytes in `.text` | `d65cfb6295763611d09e2ce53b6b0797` | 55 `releasewalk` |
| B331 (number provisional, this exe not played): the melee approach of enemies limits its move per 1/30 s as the title update, so the yeti pounce is no longer twice as fast at 60 fps, two bytes in `.text` | `b1b592f5603fd872095443edb3bd6e66` | 56 `approach` |
| B332 (number provisional, played 2026-12-24): a grenade or spear no longer touches the equipment its own thrower carries (sticky grenade that stayed in the air next to Lara with the golden shotgun on her back), in `.tucmb` | `c1f8684555ab4ed9efdf9a43d92fb500` | 57 `grenade` |
| B347 (number provisional, camera played 2026-12-25): the cameras run at normal speed while the shadow power slows the world, and the doppelganger's model knows that a cinematic runs, both as the title update, in `.tucmb` | `ddc07aaaee3b2d6e8ed6fb301e845245` | 58 `slowcam` |
| B348 (number provisional, colours played 2026-12-25): three questions of the title update's HUD script about the DLC 2 shadow power (strike ready, can start, refill delay) get real answers, in `.tuext`; the script comes with the data step B349_shadowhud | `628efba8a08a7fcea0c4522d683eb177` | 59 `shadowbar` |
| B356 (number provisional, played 2026-12-26): the game starts without sound when the sound system does not start, instead of crashing, in `.tuclb` | `9d12a21dca2d0637cf2832ad54c4e3e6` | 60 `startguard` |
| B357 (number provisional, played 2026-12-26): the diagnostic loggers of the stages 20 `log` and 22 `logf` are no longer called, four sites in `.text` back to the code before them | `318e5595aa0bcb578ffb219e033621ca` | 61 `nodiag` |
| B350 (number provisional, played 2026-12-26 at a corkscrew): Lara's chart also sends the notification 0 to the unit scripts, as the title update, so the corkscrews of the DLC 2 machine room stop when she stops, in `.tucmb` | `074981bd0556ba1fc59d1fbfc68cb049` | 62 `notify` |
| B365 (number provisional, its bytes played 2026-12-30 in the current exe): in a jump to a rock vein of DLC 2 the doppelganger reaches out with her hands, as the title update, in `.tuclb` | `71ec42c5bb51b752e9beb8f283b796eb` | 63 `veinreach` |
| B366 (number provisional, its bytes played 2026-12-30 in the current exe): the pistols fire their slow-motion bullet while the shadow power runs, as the title update, so thralls shot dead with it burst, one site in `.text` | `e711d27e40da9c44751def1575585a67` | 64 `shadowshot` |
| B367 (number provisional, played 2026-12-30): the camera goes close to the doppelganger when she aims with the shadow power, as the title update, in `.tuclb` | `96c66d2cae9450538407da10d0eacbe8` | 65 `shadowcam` |
| current (B368, number provisional, played 2026-12-30): a model that gets more shadow lights than the PC shaders take keeps the same lights in every frame, and the fourth shadow light is drawn without a shadow, against the flicker in the throne room of DLC 2, in `.tuclb` | `4ccbee9f10308d04c47b2910863d63e6` | 66 `lightorder` |

The GOG `tru.exe` normalised with `work/ws/gog/tools/gog_exe_normalize.py` is the Steamless output, so the chain runs on
it unchanged.

## Rebuild

Requirements: Python 3 with `capstone`, `numpy`, `pefile` (`requirements.txt`), and clang for
the stages that assemble code (`asmx.py`; folder in `CLANG_DIR`, default `C:/Program Files/LLVM/bin`).

Inputs (your own files):
- `work/laa/tru_steam.exe.unpacked.exe`: Steamless output of your Steam `tru.exe` (or the normalised GOG exe);
- `pc/bigfile.000` of the PC game (stage `dlc2data` reads `lara.drm`);
- `TRU_XBOX_BASE`: folder with the Xbox base layers (`layer1.000`, `layer2.000`; stage `dlc2data`);
- `TRU_XENIA`: folder that holds `Content/534307EC/00000002/…/pack11.000` (stage `fin`).

    set TRU_XBOX_BASE=<folder with layer1.000>
    set TRU_XENIA=<folder with Content/534307EC>
    python -I -B work/ws/exe_chain/tools/rebuild.py catena

`rebuild.py` copies the stage scripts into `work/ws/exe_chain/rebuild/src/`, replaces the `/path/to/…` placeholders there
(the originals are not touched), runs every stage on the output of the previous one and prints one line per stage with
the expected and the obtained MD5 (`SI` = equal). Outputs and the log go to `work/ws/exe_chain/rebuild/catena/`; they
are game-derived files and stay out of the repository. It exits 0 only when every stage is `SI`; a stage that is `NO`
gives exit 1, and a stage whose script folder is missing from `DIRS` in `tools/rebuild.py` stops it before the first
stage with exit 2.

`rebuild.py solo` runs every stage on its own reference input exe; it needs the intermediate exes, which are not
published. `tools/chain_diff.py` regenerates `PATCHES.tsv` and the per-stage deltas from the intermediate exes.
`tools/run_gates.py` (emulator gates) needs crash dumps and helper scripts that are not in the repository.
Stage 38 `combat` (B294) has its own gate with capstone only: `python -I -B work/ws/stage_combat/check_combat.py B289.exe NEW.exe`
(it reads `NEW.json`, the manifest the stage script writes next to the output); `run_gates.py` lists it as the static
single-exe gate `combat` (detail: `work/ws/stage_combat/README.md`). Stage 40 `state1004` has a static gate
`check_state1004.py IN39.exe NEW.exe` and a unicorn gate `emu_state1004.py IN39.exe NEW.exe` (GATES `state1004` /
`state1004emu`; detail: `work/ws/stage_combat/README_state1004.md`). Stage 41 `combat2` has a static gate
`check_combat2.py IN40.exe NEW.exe` and a unicorn gate `emu_combat2.py IN40.exe NEW.exe` (GATES `combat2` / `combat2emu`;
`state1004emu41` runs the stage 40 unicorn gate on the stage 41 output; detail: `work/ws/stage_combat/README_combat2.md`).
Stage 42 `difmedium` has a static gate `check_difmedium.py IN41.exe NEW.exe` and a unicorn gate `emu_difmedium.py
IN41.exe NEW.exe` (GATES `difmedium` / `difmediumemu`; `combat2emu42` runs the stage 41 unicorn gate on the stage 42
output; detail: `work/ws/stage_combat/README_difmedium.md`).
Stage 43 `k2fix` has a static gate `check_k2fix.py IN42.exe NEW.exe [--tu TU_IMAGE]` (only the 4 bytes of K2 changed,
K2 = 474.075, one consumer: the S7d `subss` behind `cmp eax, 0x16`; with the flat TU image also the TU `lfs -0x1a54(r9)`
proof; GATES `k2fix`, and `difmediumemu43` runs the stage 42 unicorn gate on the stage 43 output). On the stage 42 exe the
gate fails on K2 (sanity case).
Stage 44 `death` has a static gate `check_death.py IN43.exe NEW.exe` and a unicorn gate `emu_death.py IN43.exe NEW.exe`
(GATES `death` / `deathemu`; `combat2emu44` / `difmediumemu44` run the stage 41 / 42 unicorn gates on the stage 44
output, the single-exe gate `k2fix44` runs `check_k2fix.py NEW.exe`; detail: `work/ws/stage_combat/README_death.md`).
Its script assembles with clang (`asmx.py`).
Stage 45 `melee` has a static gate `check_melee.py IN44.exe NEW.exe` and a unicorn gate `emu_melee.py IN44.exe NEW.exe`
(GATES `melee` / `meleeemu`; `deathemu45` runs the stage 44 unicorn gate on the stage 45 output, the single-exe gate
`k2fix45` runs `check_k2fix.py NEW.exe`; detail: `work/ws/stage_combat/README_melee.md`). Its script assembles with clang
(`asmx.py`).
Stage 46 `climb` has a static gate `check_climb.py IN45.exe NEW.exe [NEW.json]` and a unicorn gate `emu_climb.py IN45.exe
NEW.exe` (GATES `climb` / `climbemu`; `meleeemu46` runs the stage 45 unicorn gate on the stage 46 output, the single-exe
gate `k2fix46` runs `check_k2fix.py NEW.exe`; detail: `work/ws/stage_climb/README_climb.md`). Its script assembles with
clang (`asmx.py`).
Stage 47 `padshadow` has a static gate `check_padshadow.py IN46.exe NEW.exe [NEW.json]` and a unicorn gate
`emu_padshadow.py IN46.exe NEW.exe` (GATES `padshadow` / `padshadowemu`; `climbemu47` / `meleeemu47` / `deathemu47` run
the stage 46 / 45 / 44 unicorn gates on the stage 47 output, the single-exe gates `k2fix47` / `fin1008emu47` /
`fin1008s47` the stage 43 / 39 gates; `inputmap_evidence.py` reads the TU / PC input maps). Its script assembles with clang
(`asmx.py`); it checks free space only for its own block (0x1242f80 + 67 B).
Stage 48 `hit` has a static gate `check_hit.py IN47.exe NEW.exe` and a unicorn gate `emu_hit.py IN47.exe NEW.exe` (GATES
`hit` / `hitemu`; `climbemu48` / `meleeemu48` / `deathemu48` run the stage 46 / 45 / 44 unicorn gates on the stage 48
output, the single-exe gates `k2fix48` / `fin1008emu48` / `fin1008s48` the stage 43 / 39 gates; `emu_padshadow.py` is not
listed for stage 48: its pad / Shift cases pass there, but two of its checks compare the whole file with its own patch;
detail: `work/ws/stage_combat/README_hit.md`). Its script assembles with clang (`asmx.py`).
Stage 49 `mission` has a static gate `check_mission.py IN48.exe NEW.exe` and a unicorn gate `emu_mission.py IN48.exe
NEW.exe` (GATES `mission` / `missionemu`; `hitemu49` / `climbemu49` / `meleeemu49` / `deathemu49` run the stage 48 / 46 /
45 / 44 unicorn gates on the stage 49 output, the single-exe gates `k2fix49` / `fin1008emu49` / `fin1008s49` the stage
43 / 39 gates; detail: `work/ws/stage_combat/README_mission.md`). `emu_difmedium.py` stops at 0x77e8cd, inside the site
stage 49 replaces, so it does not run on stage 49; `emu_mission.py` part 3 checks the stage 42 fields there. Its script
assembles with clang (`asmx.py`).
Stage 50 `continue` has a static gate `check_continue.py IN49.exe NEW.exe NEW.json` and a unicorn gate `emu_continue.py
IN49.exe NEW.exe` (GATES `continue` / `continueemu`; `missionemu50` runs the stage 49 unicorn gate on the stage 50
output, the single-exe gates `k2fix50` / `fin1008emu50` the stage 43 / 39 gates; detail:
`work/ws/stage_continue/README_continue.md`). Its script assembles with clang (`asmx.py`).
Stage 51 `threadcap` has a static gate `check_threadcap.py IN50.exe NEW.exe NEW.json` and a unicorn gate
`emu_threadcap.py IN50.exe NEW.exe` (the affinity call and the whole CPU count 0x4a21d0 with made-up masks; GATES
`threadcap` / `threadcapemu`; `missionemu51` runs the stage 49 unicorn gate on the stage 51 output, the single-exe gates
`k2fix51` / `fin1008emu51` the stage 43 / 39 gates; `emu_continue.py` passes on the stage 51 output except its check of
the mask default 0x7ffffc, so it is not listed for stage 51; detail: `work/ws/stage_threadcap/README_threadcap.md`). Its
script assembles with clang (`asmx.py`).
Stage 52 `veincam` has a static gate `check_veincam.py IN51.exe NEW.exe NEW.json` and a unicorn gate
`emu_veincam.py IN51.exe NEW.exe` (the 34 camera settings fallbacks and the class tail 0x5e7e4a with made-up section
table, GlobalInfo and tracker; GATES `veincam` / `veincamemu`; `missionemu52` runs the stage 49 unicorn gate on the stage
52 output, the single-exe gates `k2fix52` / `fin1008emu52` the stage 43 / 39 gates; `emu_threadcap.py` and
`emu_continue.py` pass on the stage 52 output except their own check of the mask default, so they are not listed for
stage 52; detail: `work/ws/stage_veincam/README_veincam.md`). Its script assembles with clang (`asmx.py`).
Stage 53 `heap512` has a static gate `check_heap512.py IN52.exe NEW.exe NEW.json` and a unicorn gate
`emu_heap512.py IN52.exe NEW.exe` (heap constructor and growth up to the limit; GATES `heap512` / `heap512emu`;
`missionemu53` / `veincamemu53` run the stage 49 / 52 unicorn gates on the stage 53 output, the single-exe gates
`k2fix53` / `fin1008emu53` the stage 43 / 39 gates; detail: `work/ws/stage_heap512/README_heap512.md`).
Stage 54 `animcap` has a static gate `check_animcap.py IN53.exe NEW.exe NEW.json` and a unicorn gate
`emu_animcap.py IN53.exe NEW.exe` (the game's own insert, lookup, copy and release with 2660, 3920 and 6000 animations;
GATES `animcap` / `animcapemu`; `heap512emu54` / `missionemu54` / `veincamemu54` and the single-exe gates `k2fix54` /
`fin1008emu54` run the earlier gates on the stage 54 output; detail: `work/ws/stage_animcap/README_animcap.md`).
Stage 55 `releasewalk` has a static gate `check_releasewalk.py IN54.exe NEW.exe NEW.json` and a unicorn gate
`emu_releasewalk.py IN54.exe NEW.exe` (the game's release loop, append and growth code, lists of 0 to 1025 entries, the crash
of the two dumps; GATES `releasewalk` / `releasewalkemu`; `animcapemu55` / `heap512emu55` / `missionemu55` / `veincamemu55`
and the single-exe gates `k2fix55` / `fin1008emu55` run the earlier gates on the stage 55 output; detail:
`work/ws/stage_releasewalk/README_releasewalk.md`).
Stage 56 `approach` has a static gate `check_approach.py IN55.exe NEW.exe NEW.json` and a unicorn gate
`emu_approach.py IN55.exe NEW.exe` (the game's approach function at 30 to 165 fps; GATES `approach` / `approachemu`;
`releasewalkemu56` / `animcapemu56` / `heap512emu56` / `missionemu56` / `veincamemu56` and the single-exe gates `k2fix56` /
`fin1008emu56` run the earlier gates on the stage 56 output; detail: `work/ws/stage_approach/README.md`).
Stage 57 `grenade` has a static gate `check_grenade.py IN56.exe NEW.exe NEW.json` and a unicorn gate
`emu_grenade.py IN56.exe NEW.exe` (the whole projectile filter 0x48d170 with the game's query and handle functions, the
launch and the stick path; GATES `grenade` / `grenadeemu`; `releasewalkemu57` / `animcapemu57` / `heap512emu57` /
`missionemu57` / `veincamemu57` and the single-exe gates `k2fix57` / `fin1008emu57` run the earlier gates on the stage 57
output; `emu_threadcap.py` and `emu_continue.py` pass on it except their own check of the mask default; detail:
`work/ws/stage_grenade/README_grenade.md`). Its script assembles with clang (`asmx.py`).
Stage 58 `slowcam` has a static gate `check_slowcam.py IN57.exe NEW.exe NEW.json` and a unicorn gate
`emu_slowcam.py IN57.exe NEW.exe` (the five camera functions with world time scales from 0.001 to 2, the stage 28 code with
the game's own model setter; GATES `slowcam` / `slowcamemu`; `grenadeemu58` / `approachemu58` / `releasewalkemu58` /
`animcapemu58` / `heap512emu58` / `missionemu58` / `veincamemu58` and the single-exe gates `k2fix58` / `fin1008emu58` run
the earlier gates on the stage 58 output; `emu_threadcap.py` and `emu_continue.py` pass on it except their own check of the
mask default; detail: `work/ws/stage_slowcam/README_slowcam.md`). Its script assembles with clang (`asmx.py`).
Stage 59 `shadowbar` has a static gate `check_shadowbar.py IN58.exe NEW.exe NEW.json` and a unicorn gate
`emu_shadowbar.py IN58.exe NEW.exe` (the whole `larabase` binder, the three functions in every state, one use of the shadow
power frame by frame with the exe's own update; GATES `shadowbar` / `shadowbaremu`; the gates with `59` at the end of their
name run the earlier gates on the stage 59 output; detail: `work/ws/stage_shadowbar/README_shadowbar.md`). Its script
assembles with clang (`asmx.py`). Its mask cell is its own (0x123d9b8), so the `.tucmb` mask stays as it is.
Stage 60 `startguard` has a static gate `check_startguard.py IN59.exe NEW.exe NEW.json` and a unicorn gate
`emu_startguard.py IN59.exe NEW.exe` (the whole sound start with the exe's own FMOD code and an output that fails; GATES
`startguard` / `startguardemu`; the gates with `60` at the end of their name run the earlier gates on the stage 60 output;
detail: `work/ws/stage_startguard/README_startguard.md`). Its script assembles with clang (`asmx.py`).
Stage 61 `nodiag` has a static gate `check_nodiag.py IN60.exe NEW.exe NEW.json` and a unicorn gate `emu_nodiag.py IN60.exe
NEW.exe` (the three functions that had a logger, on both exes; GATES `nodiag` / `nodiagemu`; the gates with `61` at the end of
their name run the earlier gates on the stage 61 output; detail: `work/ws/stage_nodiag/README_nodiag.md`).
Stage 62 `notify` has a static gate `check_notify.py IN61.exe NEW.exe NEW.json` and a unicorn gate
`emu_notify.py IN61.exe NEW.exe [--chart PLAYER.drm]` (the handler, and the game's own activities of a record on a small chart
or on the converted DLC 2 player's; GATES `notify` / `notifyemu`; the gates with `62` at the end of their name run the
earlier gates on the stage 62 output; detail: `work/ws/stage_notify/README_notify.md`). Its script assembles with clang
(`asmx.py`).
The stages 63 `veinreach`, 64 `shadowshot` and 65 `shadowcam` each have a static gate `check_<stage>.py IN.exe NEW.exe NEW.json`
and a unicorn gate `emu_<stage>.py IN.exe NEW.exe`, which compares the function with the rules of the retail game and of the title
update (GATES with the stage name, and with `emu` at the end). `emu_veinreach.py --script <doppelganger_casual.drm>` also runs the
animation script itself, `emu_shadowshot.py --mods <mods folder>` the converted gun and thralls. The gates with `65` at the end of
their name run the earlier gates on the stage 65 output. Detail: `README_<stage>.md` in the stage folders. 63 and 65 assemble with
clang (`asmx.py`).
Stage 66 `lightorder` has a static gate `check_lightorder.py IN65.exe NEW.exe NEW.json` and a unicorn gate `emu_lightorder.py
IN65.exe NEW.exe [--cases N] [--seed N]` (the game's set builder, set table and slot distributor with the lights of the throne
room in every order and with random draws; GATES `lightorder` / `lightorderemu`; the gates with `66` at the end of their name run
the earlier gates on the stage 66 output; detail: `work/ws/stage_lightorder/README_lightorder.md`). Its script assembles with clang
(`asmx.py`).

## Stage scripts

The stage scripts stay where they were written (`tools/*_guard.py`, `work/ws/<topic>/patch_*.py`); `tools/chain.py`
maps stage -> script. Stage `s8n` (`tools/patch_nullfilter.py`) was rebuilt from its delta because the original script
was lost. `log`, `loge` and `logf` are diagnostics (loggers, button map) that later stages build on.
