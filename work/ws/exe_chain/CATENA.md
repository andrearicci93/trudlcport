# Port exe chain: 56d1ce2d -> 2b7ee74c (14/11/2026, offline, Windows)

**Result: chain REPRODUCED byte for byte on Windows.** From `work/laa/tru_steam.exe.unpacked.exe` (56d1ce2d), re-running 28 steps
(copies of the scripts, clang 23 from `C:\Program Files\LLVM\bin`) gives `rebuild/catena/35_cs2.exe` with MD5
`2b7ee74c37394be208195efd0952cd5f`, identical to the installed exe and to `work/ws/b269_crash/tru_s8n_sap_cs2_cs.exe`.
Every stage was also tested in isolation on its own reference input (`rebuild/solo/`, s1...s7 included): 35/35 MD5 identical.
Only exception: the script of stage **s8n** (`patch_nullfilter.py`, Mac scratchpad) no longer exists; I **rebuilt it from the delta**
(`tools/patch_nullfilter.py`, 76 bytes, assertions on the input/output md5 and on the original bytes).

## Reference MD5s
| file | md5 |
|---|---|
| `pc/tru.exe` = `work/laa/tru_steam.exe` (original Steam exe) | b36da327a320eab8b5c8464b27685840 |
| `work/laa/tru_steam.exe.unpacked.exe` (Steamless `--realign`) | 56d1ce2dffa62f16354063da2df44d5a |
| `<game>\tru.exe` = `work/ws/b269_crash/tru_s8n_sap_cs2_cs.exe` = rebuilt | 2b7ee74c37394be208195efd0952cd5f |
| `work/ws/b269_crash/out/tru_s8n_sap_cs2_aa_cs.exe` (patch_aa_mask, NOT installed, 43 B on top of 2b7ee74c) | 877b1bc5… |

Full list (94 exes under `work/` and `pc/`): `md5_sorted.txt`; lineage by byte proximity: `lineage.txt` (`tools/lineage.py`).

**The `_cs` suffix is not a checksum** (the PE CheckSum field is 0 in both the vanilla and the final exe): it marks the
**camerashakes guard** (`tools/camerashakes_guard.py`, 28 bytes: 0x5ee94d -> cave 0x83df90), added from `tru_b159_s8_fe_cs.exe`
on; the name of each later stage is inserted before `_cs`. `cs2` = second camerashakes guard (0x5ee9bc -> 0x83dfa8).
Variants `tuload_cs`, `s1_cs`, `s2_cs`, `s4_cs`, `s1n_log*`, `s2*`, `s4n`, `s8nh`, `logb/c/d`, `tap/probe_*` are side branches (diagnostics/bisect).

## Stage table (chain order)
"in"/"out" = first 8 characters of the MD5. Scripts relative to `C:\tru-port\`. Sites = VAs touched outside the new sections (see `deltas/`).

| # | stage | script | in | out | purpose | reproduced |
|---|---|---|---|---|---|---|
| 1 | laa | (internal: Characteristics \|= 0x20) | 56d1ce2d | bf5b1611 | LARGE_ADDRESS_AWARE flag (1 header byte) | yes |
| 2 | fmodinit | tools/fmod_init_guard.py | bf5b1611 | 40f76950 | 0x582200: zeroes 3 locals of the FMOD init (AV 0x7b92fb), cave 0x83de00 | yes |
| 3 | lighttex | tools/light_tex_guard.py | 40f76950 | 919209ca | projected-light X+0x418 guard (0x50a645/0x50a683), cave 0x83de60; .text becomes RWX | yes |
| 4 | soundplex | tools/soundplex_guard.py | 919209ca | f47814ff | SoundPlex dispatcher guard 0x5920d5, cave 0x83df40 | yes |
| 5 | reticle | work/ws/giro10/out_b117/exe/reticle_guard.py | f47814ff | 5560abac | (B117) grenade reticle guard 0x71e710, cave 0x83dfd0 | yes |
| 6 | nullret | work/ws/dlc2_prot/attach/patch_exe_nullret.py | 5560abac | 7eda68ed | 0x4d0959 je -> epilogue (UI anim resolver returns NULL); exe not kept, regenerated | yes |
| 7 | dlc2data | work/ws/dlc2_wallvein/patch_exe_dlc2data.py (includes patch_exe_wall) | 7eda68ed | 9974175d | native NsLaraBase 70..73 (0x7b5d23->0x83dc80) + native class `dlc2data` (0x7ab6a3->0x83dd10) | yes |
| 8 | tuload | work/ws/dlc2_tuport/spec_load/build_tuload.py | 9974175d | 7f3dcdc5 | .tuload section: TU selection lara_doppelganger->doppelganger_casual, flag game+0x1244 | yes |
| 9-16 | s1...s8 | work/ws/dlc2_tuport/exe_build/patch_exe_shadow.py `--stage N` (always from tuload, cumulative) | 7f3dcdc5 | d74264f1, ce372986, e4498234, ae7b493b, 1a59c60f, 221dcb99, 573f750e, **f2889b3a** | shadow module S' (.tuext section): s1 TU id tables + guard 0x785967; s2 per-frame hook 0x7228ae + cond 0x416/0x417; s3 action 0x3fa; s4 TM 10 slots; s5 movement actions; s6 markup 22/23; s7 type-22 navigation; s8 null action key guard 0x785dc6 | yes (all 8) |
| 17 | fmodempty | tools/fmod_empty_guard.py | f2889b3a | 1ee81820 | 0x7c497b: empty FMOD list (boot crash 0x7c4984), cave 0x83de40 | yes |
| 18 | cs | tools/camerashakes_guard.py | 1ee81820 | 9cb61a7d | camerashakes guard 0x5ee94d, cave 0x83df90 (= `_cs` suffix) | yes |
| 19 | s8n | **exe_chain/tools/patch_nullfilter.py (REBUILT; original lost)** | 9cb61a7d | 149d3132 | 3 null-markup filter guards 0x723330/0x723380/0x7295a0 -> .tuext 0x123f800.. | yes (script rebuilt) |
| 20 | log | work/ws/dlc2_tuport/animlog/patch_animlog3.py then patch_condlog.py | 149d3132 | 268bded0 | animation logger (0x441fb0) + graph condition logger (0x785968), diagnostics only | yes |
| 21 | loge | work/ws/dlc2_tuport/animlog/patch_btnmap.py (v3) | 268bded0 | 7d8ccfb0 | TU logical buttons 141..147 from the PC records of the same key (hook 0x7820e0) | yes |
| 22 | logf | work/ws/dlc2_tuport/animlog/patch_probe.py | 7d8ccfb0 | 8693889e | wall probe logger 0x7594c0 (diagnostics) | yes |
| 23 | att | work/ws/b236/patch_attach608.py | 8693889e | 0f0970d4 | case 608: attach to the type-22 markup (vein) in the tick of action 0xe6 (0x772f8a -> .tuext 0x1240f80) | yes |
| 24 | g0 | work/ws/b236/patch_native0_guard.py | 0f0970d4 | d478d4bf | native script 0 guard (0x448100 -> cave .shad 0x10d9f00) | yes |
| 25 | fx | work/ws/b236/patch_fx.py | d478d4bf | 39052325 | .tufx section: shadow power FX (hook_lara chain 0x123e044) | yes |
| 26 | fx2 | work/ws/b236/patch_fx2.py | 39052325 | 84b3ef59 | containment of instance list corruption (0x5bc70d, .tufx+0x400) | yes |
| 27 | keep | work/ws/b236/patch_keep.py | 84b3ef59 | 030ca860 | keep-list of the substitute player, pool/death (0x5de3b5, .tufx+0x600/+0xe00) | yes |
| 28 | gp7 | work/ws/b245_fx/patch_b245.py | 030ca860 | 8c7ec513 | TU GlobalParams[7] + S' sounds (0x773bea, .tufx+0x60/+0x800) | yes |
| 29 | dmg | work/ws/b245_qe/patch_dmg.py (applied on gp7 -> `b245_all`) | 8c7ec513 | 153c64cf | DLC2 damage types 0x12..0x1b in enemy damage (0x63761b, 0x6376d5) | yes |
| 30 | fin | work/ws/b245_fin/patch_fin.py (reads the Xbox pack11 from C:\Xenia-SteveRepack) | 153c64cf | aa6c4c9a | .tufin section: doppel finisher on the thralls + permanent death; mask 0x1242020 | yes |
| 31 | dtpg | work/ws/b246_crash/patch_dtpg.py | aa6c4c9a | 1c257f71 | DTP id range guard in the getters 0x54df80/0x54dfa0 (.tufin+0xc00) | yes |
| 32 | chunk | work/ws/b247_chunk/patch_chunk.py | 1c257f71 | 649cc396 | no ChunkDoll while the physics world is locked (0x697067, 0x624d0b, .tufin+0xc80; mask 0x1f->0x3f) | yes |
| 33 | hairdt | work/ws/b262_hairdump/patch_hairdt.py | 649cc396 | d114a34e | player cloth dt without time-scale (0x5bbec2, .tufx+0x700) | yes |
| 34 | sap | work/ws/b265_sap/patch_sap3000.py | d114a34e | 981ea0b3 | SweepAndPrune 1000/200 -> 3000/500 as in the TU (0x5be3a7/ac/c4) | yes |
| 35 | cs2 | work/ws/b269_crash/camerashakes_guard2.py | 981ea0b3 | **2b7ee74c** | second camerashakes guard 0x5ee9bc, cave 0x83dfa8 | yes |
| 36 | tu616 | work/ws/b274_tu616/patch_tu616.py | 2b7ee74c | eee91f78 | ledge floor limit 0x85e4ac -628.94 -> -616.30 as the TU (B274) | yes |
| 37 | tu77bd80 | work/ws/b289_hudicon/patch_tu77bd80.py | eee91f78 | 746e02d9 | HUD weapon icon: kind 5 = golden shotgun as the TU (0x77be4c, 0x77bfb8, 0x83dc60..0x83dc7f; B289) | yes |
| 38 | combat | work/ws/stage_combat/patch_combat.py | 746e02d9 | 85e9e2cc | combat parts of the TU in one new section `.tucmb` 0x1243000 with its own mask (0x1243000, file 0x62d000, default 0x04): bit2 chunkdoll limit 4 -> 8 (TU 0x823766c0, compare 0x696fa8); bits 0 / 1 reserved; nothing in `.tufin` / `.tuext`; gate `check_combat.py` (B294) | stage only (offline, script run on the B289 kit exe; not in game) |
| 39 | fin1008 | work/ws/b293_finisher/patch_fin1008.py | 85e9e2cc | 58129c14 | TU finisher Y: state 1008 enter / tick + 1015 exit (ThrallFatalityEnd) in .tufin 0x1242d60..0x1242f76, records 1008 / 1015 of the .tuext state table, fin mask bit 6 (B293, #64 renumbered 38 -> 39: only the input md5 changed) | stage only (offline, script run on the stage 38 exe built offline; on B289 `rebuild.py catena` gave `97de9ef2`; not in game) |
| 40 | state1004 | work/ws/stage_combat/patch_state1004.py | 58129c14 | **db5b55ed** | Lara's state 1004 as the TU behind bit 6 of the `.tucmb` mask (default 0x04 -> 0x44), code 0x1243300 (115 B): record 1004 of the machine-1 table (0x1239c18) slot 0 -> 0x1243300, slot 1 -> 0x1243312, both = TU 0x8245efc8 (clear the hit list +0xa4 unless parameter 0x415, then 0x7036c0), so every punch of the combo hits; clear counter 0x124300c; gates `check_state1004.py`, `emu_state1004.py` (B297) | stage only (script run on stage 39 built offline; played 2026-12-10) |
| 41 | combat2 | work/ws/stage_combat/patch_combat2.py | db5b55ed | **1148411a** | three melee parts of the TU behind bits 3 / 4 / 5 of the `.tucmb` mask (default 0x44 -> 0x7c), code 0x1243240 (147 B, below the stage 40 code): splash main target excluded from the area hit (0x6e692d, 0x69f224; TU 0x823e1220 / 0x8237af64), no impulse 0x91 to targets with flag 0x400000 (0x7192da; TU 0x823e1870), hit message msg+0x44 / +0x48 from the attack force (0x719169; TU 0x823e169c); gates `check_combat2.py`, `emu_combat2.py` (B298) | stage only (script run on stage 40 built offline; played 2026-12-10) |
| 42 | difmedium | work/ws/stage_combat/patch_difmedium.py | 1148411a | **c0730dfb** | the TU's "Resetting player tailoring to Medium difficulty." in the dialog accept case 8 (pause menu -> DLC -> mission screen -> yes) behind bit 7 of the `.tucmb` mask (default 0x7c -> 0xfc): site 0x77e8c0 (first instruction of the inlined UILoadLevel, after the name test) -> code 0x1243380 (73 B): the five tailoring setters 0x6e75a0 / 5e0 / 620 / 660 / 6a0 with 1 (EnemyHP / AmmoAdj / PlayerHP / SavingGrabAdj / f10, TU 0x8247f2e8..0x8247f3a0), eax kept, then the moved instruction; gates `check_difmedium.py`, `emu_difmedium.py` | stage only (script run on stage 41 built offline; played 2026-12-10) |
| 43 | k2fix | work/ws/stage_k2fix/patch_k2fix.py | c0730dfb | **3c500b5f** | type-22 TNode attach drop K2 of stage 7 (`.tuext` 0x123d9b4, file 0x6279b4, `08 8d 01 40` -> `9a 09 ed 43`): 2.024233 -> 474.075 as the TU. TU 0x823fddc4 / 8 `lis r9,-0x7df8; lfs f0,-0x1a54(r9)` = 0x8207e5ac = 0x43ed099a; stage 7 read the displacement 0xe5ac unsigned (0x8208e5ac, `.pdata`, 0x40018d08). One word, no code, no mask bit; its only consumer is the S7d `subss xmm2, [0x123d9b4]` behind `cmp eax, 0x16` (stub 0x123f5cb). Stage 7 (`stage7_src.py` K2_BITS) is left as it is so that the md5s of stages 8..42 stay. Found by @joeyxo-rgb (PR #77); gate `check_k2fix.py` | stage only (script run on stage 42 built offline; not played as a chain exe; #77 reports the same word played on its own exe 2026-12-12) |
| 44 | death | work/ws/stage_combat/patch_death.py | 3c500b5f | **2b8fe449** | the TU's death chain of the DLC 2 thralls behind bits 8..13 of the `.tucmb` mask (default 0xfc -> 0x3ffc), code 0x1243400 (1345 B, clang via asmx.py), data 0x1243040..0x1243080: companion = child of the thrall object with data type 0x3d (TU 0x822da800 / 0x822da918); bit8 notification 33 at the death check (call 0x6203fb; TU 0x822f6578) and in T2; bit9 notification 34 after the RegenerateDeath Exit (vtable 0x85b104; TU 0x8235e338); bit10 finisher hit with a companion -> death switch kind 7 + notification 38 (vtables 0x85b0fc / 0x85b15c, before the stage 30 fin F3 wrappers; TU 0x8235e3a8 / 0x8235e998); bit11 regeneration list before the tune list (calls 0x6203e4 / 0x6824b9 / 0x6826d3; TU 0x8235ece8); bit12 Land: T2 at 0x65b181, slot 13 vtable 0x858c90, T3 Land exception (TU 0x82328aa0 / 0x82329060 / 0x822f6654); bit13 T5 at 0x63ad82 (TU 0x823038d8); gates `check_death.py`, `emu_death.py` | stage only (script run on stage 43 built offline; not in game) |
| 45 | melee | work/ws/stage_combat/patch_melee.py | 2b8fe449 | **9b92cf01** | the TU's three changes to the enemy state MeleeAttack behind bits 14 / 15 of the `.tucmb` mask (default 0x3ffc -> 0xfffc), code 0x1243960 (192 B, clang via asmx.py): bit14 T-M1 messages 0x15 / 0x8a / 0xbe end the attack only without a data pointer (jump table 0x66672c entries 0 / 5; TU 0x82330d40) and T-M2 Enter sets brain+0xc bit 0 when record+8 bit 2 is clear (0x65c9ea; TU 0x8232fb48); bit15 T-M3 slot 13 (vtable 0x859160) lets Vaulted and, with a companion (stage 44 lookup 0x12438b9), RegenerateDeath interrupt (TU 0x82330830); gates `check_melee.py`, `emu_melee.py` | stage only (script run on stage 44 built offline; not in game) |
| 46 | climb | work/ws/stage_climb/patch_climb.py | 9b92cf01 | **ff579bbe** | the TU's three published climbing fixes (whole game) in the new section `.tuclb` (VA 0x1244000, raw 0x62e000, mask 0x1244000 default 0x0f, marker `CLB1`, code 0x1244100, 1007 B, clang via asmx.py): bit0 ledge corner (site 0x74e814 + the look-ahead call 0x74eaed; TU 0x8242eeac), bit1 jump targets on vertical segments (site 0x6fa855; TU 0x823f6b08 +0x96c), bit2 edge probe stick part (sites 0x5d84ad / 0x5d8596), bit3 edge probe best edge (sites 0x5d84ad / 0x5d975c; TU 0x82294f90); gates `check_climb.py`, `emu_climb.py` | stage only (script run on stage 45 built offline; not in game) |
| 47 | padshadow | work/ws/stage_padshadow/patch_padshadow.py | ff579bbe | **7c2b414c** | DLC 2 shadow power also held with the pad as the TU (S_Update 0x823d7a10, 0x823d7b6c..0x823d7b98: record 141 or 145 held): the call to `sh_held` in shadow_update (0x123df5c, rel32 only) goes to `ps_held` in `.tufin` 0x1242f80 (67 B, clang via asmx.py) = `sh_held` (Left Shift with its focus test, unchanged) OR, while [0x8ab4e6] is set, PC record 22 (RB, +0x420) or 21 (LB, +0x3f0) of [[[0xa02b68]+0x18]] held (bit 4), no focus test on the pad path; no mask bit, `sh_held` and the `loge` call of it unchanged; free-space check of its own block only; gates `check_padshadow.py`, `emu_padshadow.py`. Supersedes the draft stage 37 of #47 | stage only (script run on stage 46 built offline; not in game) |
| 48 | hit | work/ws/stage_combat/patch_hit.py | 7c2b414c | **dbea1eb7** | the TU's hit structures (K-1) and knockback force from the companion hit records behind bits 16 / 17 / 18 of the `.tucmb` mask (default 0xfffc -> 0x7fffc, tested in byte 0x1243002), code 0x1243a20 (408 B, clang via asmx.py), diagnostics counters 0x1243080 / 0x1243084 / 0x1243088 (run time only): bit16 the three selector calls 0x623429 / 0x63b157 / 0x64f338 pass the instance and take the record of the damage type (record + 0xc) before the PC table when msg+0x6e is 0 (TU 0x82301dc0; stage 44 lookup 0x12438b9); bit17 knockback factor = record +0x40 instead of 3.0 / -3.0 (0x620940 / 0x620971; TU 0x822f77e4 / 0x822f7894); bit18 argument 3 of the knockback's second call = the flag byte of ENEMY_PickAdjustAnimation instead of 1 (0x620983; TU 0x822f7890); gates `check_hit.py`, `emu_hit.py`; first built as stage 47 on stage 46 (`6b81833c`), renumbered 47 -> 48 on `padshadow`: only the input md5 changed (no address depends on stage 46 or 47; padshadow writes only `.tufin` 0x1242f80..0x1242fc3 and the call 0x123df5c, hit only `.tucmb` and `.text`) | stage only (script run on stage 47 built offline; the same code played 2026-12-12 as stage 47 on stage 46 in the exe `7f088e9d`, this exe not played) |
| 49 | mission | work/ws/stage_combat/patch_mission.py | dbea1eb7 | **817b2ddc** | the rest of the TU's dialog accept case 8 (pause menu -> DLC -> mission screen -> yes) behind bits 19 / 20 of the `.tucmb` mask (default 0x7fffc -> 0x1ffffc, tested in byte 0x1243002), code 0x1243bb8 (168 B, clang via asmx.py), unit table 0x12430a0 (5 x 0x14 = TU 0x820760f8), diagnostics counters 0x124308c / 0x1243090 / 0x1243094 (run time only): bit19 site 0x77e8c7 (28 B, the rest of the inlined UILoadLevel behind the stage 42 jump; stage 42's cave returns there) -> f27 UILoadLevel 0x77e170(name, 0 for dlc_level2..6_start else 1, 0, 1) (TU 0x8247f3c8..0x8247f510: no outfit selection for the DLC 2 units, new-game block with the costume reset 0x556940); bit20 the tail call 0x77e8f9 -> f19 0x4be5e0, then `mov byte [0xdb94de], 0` (render hold, TU 0x8247f570..0x8247f57c); gates `check_mission.py`, `emu_mission.py`; first built as stage 48 on the first hit build (`7f088e9d`), renumbered 48 -> 49: only the input md5 changed | stage only (script run on stage 48 built offline; the same code played 2026-12-12 as `7f088e9d`, this exe not played) |
| 50 | continue | work/ws/stage_continue/patch_continue.py | 817b2ddc | **31e73fc7** | "Continue" after the DLC credits: the checkpoint of an end scene does not become the save snapshot, behind bits 21 / 22 of the `.tucmb` mask (default 0x1ffffc -> 0x7ffffc, tested in byte 0x1243002), code 0x1243c60 (137 B, clang via asmx.py), unit names 0x1243110 / 0x1243130, diagnostics cells 0x1243098 (count) / 0x124309c (last id) (run time only): site 0x6a1e0b (the call 0x698150 right before `push 0; call SAVE_SaveGame 0x5570f0` in the checkpoint handler 0x6a1a70) -> the moved call, then the record the handler has just written (tracker `[0xfadb58]` +0x648 unit / +0x6c8 id): bit21 unit `dlc2_treasure_room_cine` (12163 / 12164), bit22 unit `dlc_treasureroom` with id 9459 -> the return slot becomes SAVE_SaveGame's argument and the cave jumps to 0x6a1e17 (no snapshot copy; live block, snapshot and the countdown autosave stay on the checkpoint before); the call 0x6a1e12 stays byte-equal; gates `check_continue.py`, `emu_continue.py` | stage only (script run on stage 49 built offline; not played) |
| 51 | threadcap | work/ws/stage_threadcap/patch_threadcap.py | 31e73fc7 | **6751d4f8** | start-up on PCs with more than 31 logical CPUs behind bit 23 of the `.tucmb` mask (default 0x7ffffc -> 0xfffffc, tested in byte 0x1243002), code 0x1243cf0 (148 B, clang via asmx.py), diagnostics cells 0x1243104 (count) / 0x1243108 (process mask before) / 0x124310c (system mask before) (run time only): site 0x4a2238 (`call [0x83e0a8]` GetProcessAffinityMask of the CPU count 0x4a21d0, 6 B) -> `call 0x1243cf0; nop`: the real call through the same import slot, then, when it succeeded and a mask has bit 31 set (the count loop 0x4a2270 cannot end: step 0x4a2455 `shl` modulo 32, write 0x4a235d past a 256-byte stack array), each such mask keeps its lowest 8 set bits of bits 0..30; at most 31 CPUs, a failed call or bit 23 clear: unchanged; `start /affinity FFFF` keeps its unequal-mask path; gates `check_threadcap.py`, `emu_threadcap.py` | stage only (script run on stage 50 built offline; not played) |
| 52 | veincam | work/ws/stage_veincam/patch_veincam.py | 6751d4f8 | **c2b13f5f** | the title update's camera on the DLC 2 rock veins behind bits 24 / 25 of the `.tucmb` mask (default 0xfffffc -> 0x3fffffc, tested in byte 0x1243003), code 0x1243d90 (228 B, clang via asmx.py), diagnostics cells 0x1243ff0 .. 0x1243ffc (run time only): bit24 site 0x5e7e4a (`cmp eax, 6; je 0x5e7e54` in the box class 0x5e7db0, 5 B) -> `jmp 0x1243d90`: markup type 22 -> camera mode 0x3d = 61 as the TU 0x822ac0c8 when DTP 21237 is loaded (else 1 as before); bit25 the 34 camera settings fallback blocks (`call 0x5d4080; mov eax, [eax+0x144|0x148]; push eax; call 0x54df80; add esp, 4`, 28 + 6) -> `call 0x1243dda | 0x1243e27; jmp short; 13 nop`: while the doppelganger byte `[[0xfadb58]+0x1244]` is set and DTP 21237 / 21238 is loaded the lookup of that id (TU 0x822bc198 / 0x822c61d8), else the block's own two calls; without the TU DTPs both parts leave stage 51's behaviour; gates `check_veincam.py`, `emu_veincam.py` | stage only (script run on stage 51 built offline; not played) |
| 53 | heap512 | work/ws/stage_heap512/patch_heap512.py | c2b13f5f | **7f81a629** | main game heap 256 -> 512 MB: the two constants 0x10000000 -> 0x20000000 in the heap constructor 0x59a050 (0x59a093 = size of the `VirtualAlloc` reserve, 0x59a0a5 = size in the heap state +0x438); two bytes, no code, no section, no mask bit; pages are still committed only when the heap grows; gates `check_heap512.py`, `emu_heap512.py` (B323, number provisional) | stage only (offline, script run on the stage 52 exe; not played) |
| 54 | animcap | work/ws/stage_animcap/patch_animcap.py | 7f81a629 | **6d3a3a2a** | table of the loaded animations 3000 -> 6000 entries, moved from 0x8c1240 to the new section 13 `.tuanm` (VA 0x1245000, size 0xc000, no bytes in the file); 26 operands in `.text`, no code, no mask bit; a later new section starts at VA 0x1251000, raw 0x62f000 (unchanged); gates `check_animcap.py`, `emu_animcap.py` (B328, number provisional) | stage only (offline, script run on the stage 53 exe; not played) |
| 55 | releasewalk | work/ws/stage_releasewalk/patch_releasewalk.py | 6d3a3a2a | **d65cfb62** | the render device deletes its released resources by index (own protection; the Xbox game has a chain there that cannot outgrow its memory): the loop 0x47aba1 .. 0x47abcd of 0x47ab90, 45 B in place (25 B code + 20 nop), reads count and data of the list at PCRenderDevice +0xfdac every round; no section, no cave, no mask bit; gates `check_releasewalk.py`, `emu_releasewalk.py` (B330, number provisional) | whole chain from the Steamless output; the 45 bytes played on another exe, this exe not played |
| 56 | approach | work/ws/stage_approach/patch_approach.py | d65cfb62 | **b1b592f5** | the melee approach 0x647080 limits its move per 1/30 s as the title update 0x8230f3c8, not per picture: 0x647157 `d9` -> `da`, 0x64715e `f1` -> `f9`; two bytes in place, no section, no cave, no mask bit; gates `check_approach.py`, `emu_approach.py` (B331, number provisional; found in PR #163) | stage only (script run on the stage 55 exe; the two bytes played in memory of another exe, this exe not played) |
| 57 | grenade | work/ws/stage_grenade/patch_grenade.py | b1b592f5 | **c1f86845** | a projectile no longer touches the equipment its own thrower carries (own protection, the TU has the PC's code) behind bit 26 of the `.tucmb` mask (default 0x3fffffc -> 0x7fffffc, tested in byte 0x1243003), code 0x1243e80 (60 B, clang via asmx.py), diagnostics cells 0x1243fe8 (count) / 0x1243fec (last partner) (run time only): site 0x48d1bf (`mov eax, [edi]; push 0x3b; push eax` in the pair filter 0x48d170 of collision group 0xc against 1 and 3, 5 B) -> `jmp 0x1243e80`: the partner is the projectile's thrower (instance +0x54) or hangs on it (partner +0x54) -> the filter's own return 0 at 0x48d217, else the moved instructions and back to 0x48d1c4; gates `check_grenade.py`, `emu_grenade.py` (B332, number provisional) | whole chain from the Steamless output; played 2026-12-24 (Proton, DLC 1, two throws with the golden shotgun on the back: both 14.2 m away) |
| 58 | slowcam | work/ws/stage_slowcam/patch_slowcam.py | c1f86845 | **ddc07aaa** | two parts of the title update's shadow power behind bits 27 / 28 of the `.tucmb` mask (default 0x7fffffc -> 0x1ffffffc, tested in byte 0x1243003), code 0x1243ec0 (139 B, clang via asmx.py), vectors 0x1243f50 / 0x1243f60, diagnostics cells 0x1243fe0 / 0x1243fe4 (run time only): bit27 `fld dword ptr [0xe7f188]` at 0x5f3c79 (camera manager), 0x5fe30a (LaraCamera), 0x6026ca (LaraCameraRewrite), 0x6044aa (LaraCombatCamera), 0x5f339e (shake pool), 6 B each -> `call 0x1243ec0; nop` = frame time / world time scale [0xe7f1a0] (TU 0x822ad078, 0x822bef08, 0x822c3a18, 0x822c7a28, 0x822af51c; retail does not divide); bit28 the GlobalParams[7] call 0x1241b7e in the stage 28 code (6 B) -> `jmp 0x1243ee8; nop`: the same call, then InstanceParams[1] of the player model = (1, 0, 0, 0) in a cinematic, else 0 (TU 0x8247498c); gates `check_slowcam.py`, `emu_slowcam.py` (B347, number provisional) | whole chain from the Steamless output; bit 27 played 2026-12-25 in the exe 4372ec81 with two more proposed stages (Proton, DLC 2: 233 degrees in 1.5 s with the shadow power on, 70 with the bit cleared) |
| 59 | shadowbar | work/ws/stage_shadowbar/patch_shadowbar.py | ddc07aaa | **628efba8** | the title update's natives `larabase` f71 / f72 / f73 (TU 0x824aa0a0 / 0x824aa120 / 0x824aa150: shadow strike ready, power can start, refill delay left) answer from the shadow power of stage s2 instead of the placeholders of stage 7: push operands 0x83dca2 / 0x83dcb0 / 0x83dcbe -> 0x123d9c0 / 0x123da16 / 0x123da5b; code 211 B in the free end of the `.tuext` data block (clang via asmx.py), own mask cell 0x123d9b8 (default 1, bit 0; file 0x6279b8), marker `SHB1`; `.tucmb` and its mask untouched; gates `check_shadowbar.py`, `emu_shadowbar.py` (B348, number provisional) | whole chain from the Steamless output; the same 215 bytes played 2026-12-25 in the exe 4372ec81 with one more proposed stage (Proton, DLC 2, with the data step B349_shadowhud: all colours of the meter; mask cell 0: red all the time) |
| 60 | startguard | work/ws/stage_startguard/patch_startguard.py | 628efba8 | **9d12a21d** | the game starts without sound when FMOD System::init fails (own protection, completes stages 2 and 17), code 0x1244500 in `.tuclb` (78 B, clang via asmx.py), no mask bit: 0x586fa1 (6 B, behind the last init of the sound start 0x586db0) -> `call 0x1244500; nop`: with an error setOutput(2) = NoSound and init again, as the game does without a device; 0x7bdfda (9 B, createChannelGroup) -> `call 0x124452f; 4 nop` and 0x7c4bde (9 B, release of a channel group) -> `call 0x124453d; 4 nop`: no access to the output object when FMOD has none (crashes 0x7bdfe0 / 0x7c4be4); gates `check_startguard.py`, `emu_startguard.py` (B356, number provisional) | whole chain from the Steamless output; this exe played 2026-12-26 (Proton: main menu, DLC 2, DLC 1 and base game, with sound and with a forced sound error), the same 87 bytes also in the exe 276ff49e with one more proposed stage |
| 61 | nodiag | work/ws/stage_nodiag/patch_nodiag.py | 9d12a21d | **318e5595** | the loggers of the stages 20 `log` and 22 `logf` are no longer called: 0x441fb0 (6 B), 0x7594c0 (6 B) and 0x7595a7 (5 B) get back the retail bytes, 0x785967 (7 B) the jump to the NULL test 0x123db03 of stage 9 `s1` (not the retail call: a condition without a handler would call address 0); no code, no section, no mask bit; the loggers' code and rings stay in `.tuext`, unused; gates `check_nodiag.py`, `emu_nodiag.py` (B357, number provisional) | whole chain from the Steamless output; this exe played 2026-12-26 (Proton: main menu, DLC 2, DLC 1 and base game, the counters stay 0), the same 19 bytes also in the exe 074981bd with one more proposed stage (64 rooms loaded, the counters stay 0) |
| 62 | notify | work/ws/stage_notify/patch_notify.py | 318e5595 | **074981bd** | activity 916 of Lara's chart (notification for the unit scripts) as the title update 0x82473928 behind bit 29 of the `.tucmb` mask (default 0x1ffffffc -> 0x3ffffffc, tested in byte 0x1243003), code 0x1243f70 (90 B, clang via asmx.py), diagnostics cells 0x1243fd8 / 0x1243fdc (run time only): handler 0x768a20 (9 B) -> `jmp 0x1243f7d`: the number 0 is sent too (PC and retail Xbox drop it), the same number twice in a row once; last number = new word +0x540 of the chart machine: allocation 0x6eff83 `push 0x540` -> `push 0x544`, cleared in the constructor 0x78748f and the reset 0x78754a (6 B each -> `call 0x1243f70; nop`); gates `check_notify.py`, `emu_notify.py` (B350, number provisional) | whole chain from the Steamless output; this exe played 2026-12-26 (Proton): corkscrew 11674 stops with Lara in both directions, 64 rooms loaded without a crash; the same 102 bytes also 2026-12-25 in the exe 4372ec81 (DLC 2) |
| 63 | veinreach | work/ws/stage_veinreach/patch_veinreach.py | 074981bd | **71ec42c5** | script function 0x31 of the animation scripts (is there something to hold on to?) as the title update 0x823f08c8, code 0x1244550 in `.tuclb` (46 B, clang via asmx.py), no mask bit: 0x6e9e05 (6 B) -> `jmp 0x1244550; nop`: bit 22 of game +0xa6c as before, or the jump target game +0xa64 is a markup of type 22 (rock vein); gates `check_veinreach.py`, `emu_veinreach.py` (B365, number provisional) | whole chain from the Steamless output; the same 41 bytes played 2026-12-30 in the exe 96c66d2c (Proton, DLC 2: she reaches for the vein) |
| 64 | shadowshot | work/ws/stage_shadowshot/patch_shadowshot.py | 71ec42c5 | **e711d27e** | the slow-motion bullet of a gun as the title update 0x823beb40, no code, no section, no mask bit: 0x6c1e01 (20 B in weapon query 0x38) -> `call 0x765600; 15 nop`, the predicate 1047 of stage `s2`; gates `check_shadowshot.py`, `emu_shadowshot.py` (B366, number provisional) | whole chain from the Steamless output; the same 19 bytes played 2026-12-30 in the exe 96c66d2c (Proton, DLC 2: damage 11 and the thralls burst, as on the Xbox) |
| 65 | shadowcam | work/ws/stage_shadowcam/patch_shadowcam.py | e711d27e | **96c66d2c** | the slow-motion mode 0x34 of the combat camera as the title update 0x822acdd0, code 0x1244580 in `.tuclb` (15 B, clang via asmx.py), no mask bit: 0x5e80a9 (11 B in the mode choice 0x5e7fe0) -> `call 0x1244580; 6 nop`: eax = Lara's flags as before, ecx = the predicate 1047; gates `check_shadowcam.py`, `emu_shadowcam.py` (B367, number provisional) | whole chain from the Steamless output; this exe played 2026-12-30 (Proton, DLC 2: aiming with the shadow power in mode 0x34, as on the Xbox) |
| 66 | lightorder | work/ws/stage_lightorder/patch_lightorder.py | 96c66d2c | **4ccbee9f** | fixed choice of lights for a model that gets more shadow lights than the PC shaders take (PC fix, the Xbox shaders take 7 lights of any kind), code 0x1244590 in `.tuclb` (646 B, clang via asmx.py), no mask bit: 0x504e6d (7 B, behind the loop of the set builder 0x504cc0) -> `jmp 0x1244590; 2 nop`: every light has a place = the replaced code; a model that loses a light: its list sorted once (sun, projector lights, coarse distance to the middle of the lights, address) and the loop again; then shadow lights left out take the free plain places; 0x504367 (9 B, slot distributor 0x5042b0) -> `jmp 0x12447f9; 4 nop`: a shadow light behind the third goes to the next plain slot; gates `check_lightorder.py`, `emu_lightorder.py` (B368, number provisional) | whole chain from the Steamless output; this exe played 2026-12-30 (Proton, DLC 2: the throne room no longer flickers, 0 instead of 213 of 359 frame changes) |

Machine results: `rebuild/catena/esito_catena.tsv`, `rebuild/solo/esito_solo.tsv`, full logs `rebuild/*/rebuild_*.log`.
The side-branch exes (nullret_cs/gold B231, b157_wall_nat, tuload_flag11, s8nh, logb/c/d...) are NOT in the chain.

## Produced files
- `PATCHES.tsv`: 212 contiguous ranges of differing bytes 56d1ce2d->2b7ee74c in the original sections + header (VA, file offset, length,
  section, original/new bytes truncated to 32 B, responsible stage = last stage that wrote those bytes), plus one row for each
  of the 4 new sections (.tuload, .tuext, .tufx, .tufin: VA, size, md5, stages that write to it). 25 014 differing bytes in total.
- `deltas/NN_<stage>.json`: exact byte difference of each link (file offset -> new bytes), with input/output md5.
- `tools/chain.py` (chain definition), `tools/chain_diff.py` (md5 check + deltas + PATCHES.tsv), `tools/rebuild.py` (rebuild),
  `tools/patch_nullfilter.py` (rebuilt s8n stage), `tools/run_gates.py` (gates on Windows), `tools/freespace.py` (free space), `tools/lineage.py`.
- `rebuild/src/`: copies of the scripts with the `/path/to/...` placeholders replaced by the checkout root, `TRU_XENIA` and `TRU_XBOX_BASE`; the `sys.path`
  entries point to the copies. Originals never modified (verified: no new file outside exe_chain; game folder only read).
- Space: `rebuild/solo` 222 MB, `rebuild/catena` 179 MB (intermediate exes; they can be deleted, each one is regenerated in ~1 min).

Commands (PowerShell or Git Bash, from `C:\tru-port\work\ws\exe_chain`):
```
python -I -B tools/rebuild.py catena     # 56d1ce2d -> 2b7ee74c, ~1 min
python -I -B tools/rebuild.py solo       # every stage on its reference input
python -I -B tools/chain_diff.py         # regenerates deltas/ and PATCHES.tsv
python -I -B tools/run_gates.py nat|fin [EXE]
```
Always `-B` (the scripts import modules from the originals read-only: no `__pycache__`). clang is needed (`C:\Program Files\LLVM\bin`,
added to PATH by rebuild.py) for all the stages that use `asmx.py` (s1...s8, log*, fx*, keep, gp7, fin, dtpg, chunk, hairdt).

## Adding a NEW stage on top of 2b7ee74c
1. **Script** `patch_xxx.py IN.exe OUT.exe` modelled on `work/ws/b247_chunk/patch_chunk.py`: `assert md5(IN) == '2b7ee74c…'`; VA->offset map
   from the sections; `pat(va, old, new)` that asserts the original bytes and the same length; code in Intel syntax assembled with
   `asmx.assemble(ASM, CODE_VA, SYMS)` (clang i386); manifest `OUT.json` (sites, labels, data); name `tru_s8n_sap_cs2_<new>_cs.exe`.
   Then add the row in `tools/chain.py` (a new script folder also into `DIRS` of `tools/rebuild.py`; it refuses to run
   otherwise) and check with `rebuild.py catena` (exit 0 = every stage `SI`).
2. **Where to put the code** (`freespace_2b7ee74c.txt`, runs of zeros with no absolute references and no call/jmp rel32 into them):
   - **.tufin 0x1242d0a..0x1243000 (758 B, RWX)**: right after the chunk code (0x1242c80, 138 B). Since stage 39: 0x1242d60..0x1242f76 used by
     `fin1008` (data 0x1242d60..0x1242d6b, code 0x1242d70..); free 0x1242f76..0x1243000 (138 B); since stage 47: 0x1242f80..0x1242fc2 used by `padshadow` (`ps_held`, 67 B), free **0x1242fc3..0x1243000 (61 B)** (and the 10 B gap 0x1242f76..0x1242f7f); 0x1242d0a..0x1242d60 kept free for the not
     installed `b269_crash/patch_aa_mask.py` (it asserts zero at 0x1242d10..0x1242d50).
   - .tufin 0x12420f1..0x1242200 (271 B) has no references but lies in the fin data area (0..0x200): avoid it.
   - .tuext has free runs between the extended tables (e.g. 0x123bcaf..0x123c000 849 B, 0x1237e03..0x1238000 509 B, 0x123d9b8..0x123db00 328 B,
     0x123f785..0x123f800 123 B): they are tails of the s1-s8 tables/data; use them only after checking their layout in RAPPORTO_exe_build.txt.
     Since stage 59 `shadowbar`: 0x123d9b8 mask cell (default 1), 0x123d9bc marker `SHB1`, 0x123d9c0..0x123da92 code (211 B), free 0x123da93..0x123db00 (109 B).
     The large run 0x123f9e2..0x1240e00 is NOT free (rings of the animation/condition/probe loggers, written at run time).
     Since stage 61 `nodiag` nothing writes the rings or runs the loggers (code 0x123f860..0x123f903, 0x123f908..0x123f9e2, 0x1240e00..0x1240ebe,
     0x1240f68..0x1240f7b). Their bytes are still there; a stage that wants the space has to clear them first.
   - .tufx: the tail 0x1241bac..0x1242000 contains the keep-list at .tufx+0xe00: it is not entirely free.
   - .text: the historical tail 0x83dc5f..0x83e000 is **full** (tu77bd80 0x83dc60..0x83dc7f, wall, dlc2data, fmod x2, lighttex, soundplex, cs, cs2, reticle up to 0x83dffc).
   - .shad 0x10d9e0e..0x10d9f00 (242 B, RX, before the g0 cave): not writable, code only.
   - Clean alternative: a **new section** like fin/fx (`patch_fin.py` lines 36-47): there is room in the header (10 sections, the table ends at
     0x388, zeros up to 0x1000); new VA 0x1243000, raw 0x62d000 (= end of file), update NumberOfSections and SizeOfImage.
     Stage 38 `combat` takes this section as `.tucmb` (0x1243000..0x1244000) for combat parts of the TU; it uses nothing in `.tufin`
     (no fin mask bit, no cave there), so the `.tufin` tail stays for the stage `fin1008` of #64 (0x1242d60..0x1242f76, fin mask
     bit 6), stage 39 on top. Layout:

     | `.tucmb` offset | use |
     |---|---|
     | 0x000 | mask dword (file offset 0x62d000), one bit per part, default 0x04 (stage 40 `state1004`: 0x44, stage 41 `combat2`: 0x7c, stage 42 `difmedium`: 0xfc, stage 44 `death`: 0x3ffc, stage 45 `melee`: 0xfffc, stage 48 `hit`: 0x7fffc, stage 49 `mission`: 0x1ffffc, stage 50 `continue`: 0x7ffffc, stage 51 `threadcap`: 0xfffffc, stage 52 `veincam`: 0x3fffffc, stage 57 `grenade`: 0x7fffffc, stage 58 `slowcam`: 0x1ffffffc, stage 62 `notify`: 0x3ffffffc; stage 43 `k2fix`, stage 46 `climb`, stage 47 `padshadow` and the stages 53 .. 55 do not touch `.tucmb`) |
     | 0x004 | marker `CMB1` |
     | 0x008 | stage 41 `combat2`: main target of the running splash call (3a) |
     | 0x00c | stage 40 `state1004`: count of hit list clears (diagnostics, wraps) |
     | 0x010..0x03f | free data for later combat parts |
     | 0x040..0x07f | stage 44 `death`: vector (0, 0, 1, 0) 0x1243040, T5 vector 0x1243050 (16-aligned, written per call), FLT_MIN bits / 1.0 / -1.0 / 0.0 at 0x1243060..0x124306c, scratch 0x1243070 |
     | 0x080 / 0x084 / 0x088 | stage 48 `hit`: diagnostics counters (run time only, wrap, 0 in the file): selections from a companion record, knockbacks with the record's factor, second knockback calls with flag byte 0 |
     | 0x08c / 0x090 / 0x094 | stage 49 `mission`: diagnostics counters (run time only, wrap, 0 in the file): case-8 starts through the TU rule, of them without the outfit selection, render-hold clears after the case tail |
     | 0x098 / 0x09c | stage 50 `continue`: diagnostics cells (run time only, 0 in the file): count of end-scene checkpoints not copied into the snapshot (wraps), id of the last one |
     | 0x0a0..0x103 | stage 49 `mission`: unit-name table as the TU's 0x820760f8 (5 x 0x14: dlc_level2_start .. dlc_level6_start, zero padded) |
     | 0x104 / 0x108 / 0x10c | stage 51 `threadcap`: diagnostics cells (run time only, 0 in the file): count of capped affinity calls (wraps), process mask and system mask before the last cap |
     | 0x110..0x14f | stage 50 `continue`: end-scene unit names, 0x20 each, zero padded: `dlc2_treasure_room_cine` 0x1243110, `dlc_treasureroom` 0x1243130 |
     | 0x150..0x1ff | free data for later parts |
     | 0x200..0x220 | code: chunkdoll limit part (33 B) |
     | 0x240..0x2d2 | code: stage 41 `combat2` (147 B: splash call 0x1243240, area loop 0x1243261, impulse 0x1243287, hit speed 0x12432ac) |
     | 0x2d3..0x2ff | free (45 B) |
     | 0x300..0x372 | code: stage 40 `state1004` (115 B: slot 0 0x1243300, slot 1 0x1243312, TU body 0x1243320) |
     | 0x373..0x37f | free (13 B) |
     | 0x380..0x3c8 | code: stage 42 `difmedium` (73 B: case 8 0x1243380, moved instruction 0x12433bd) |
     | 0x3c9..0x3ff | free (55 B) |
     | 0x400..0x940 | code: stage 44 `death` (1345 B: death check call 0x1243400, RegenerateDeath Exit 0x1243451, RegenerateDeath / Regenerate messages 0x1243486 / 0x12434b6, ShouldRegenerate calls 0x12434e6, Land slot 13 0x124359c, Land slot 9 0x12435f5, hit reaction T5 0x1243655, finisher block 0x1243852, companion lookup 0x12438b9) |
     | 0x941..0x95f | free (31 B) |
     | 0x960..0xa1f | code: stage 45 `melee` (192 B: message entries 0 / 5 0x1243960 / 0x1243979, Enter 0x1243997, slot 13 0x12439bf) |
     | 0xa20..0xbb7 | code: stage 48 `hit` (408 B: selector calls 0x1243a20 / 0x1243a47 / 0x1243a6b, selector 0x1243a91, record lookup 0x1243aed, knockback factor 0x1243b25, second factor 0x1243b59, flag argument 0x1243b89) |
     | 0xbb8..0xc5f | code: stage 49 `mission` (168 B: case 8 0x1243bb8, unit rule 0x1243c07, case tail 0x1243c3f) |
     | 0xc60..0xce8 | code: stage 50 `continue` (137 B: checkpoint entry 0x1243c60, string compare 0x1243cd9) |
     | 0xce9..0xcef | free (7 B) |
     | 0xcf0..0xd83 | code: stage 51 `threadcap` (148 B: affinity call 0x1243cf0, mask cap 0x1243d55) |
     | 0xd84..0xd8f | free (12 B) |
     | 0xd90..0xe73 | code: stage 52 `veincam` (228 B: vein class 0x1243d90, Lara camera fallback 0x1243dda, combat camera fallback 0x1243e27) |
     | 0xe74..0xe7f | free (12 B) |
     | 0xe80..0xebb | code: stage 57 `grenade` (60 B: projectile filter 0x1243e80) |
     | 0xebc..0xebf | free (4 B) |
     | 0xec0..0xf4a | code: stage 58 `slowcam` (139 B: frame time of the cameras 0x1243ec0, InstanceParams[1] 0x1243ee8) |
     | 0xf50..0xf6f | stage 58 `slowcam`: vectors (0, 0, 0, 0) 0x1243f50 and (1, 0, 0, 0) 0x1243f60 (16-aligned, read only) |
     | 0xf70..0xfc9 | code: stage 62 `notify` (90 B: word +0x540 of the chart machine 0x1243f70, handler of activity 916 0x1243f7d) |
     | 0xfca..0xfd7 | free (14 B) |
     | 0xfd8 / 0xfdc | stage 62 `notify`: diagnostics cells (run time only, 0 in the file): count of notifications sent (wraps), number of the last one |
     | 0xfe0 / 0xfe4 | stage 58 `slowcam`: diagnostics cells (run time only, wrap, 0 in the file): divided reads with a world time scale that is not 1, InstanceParams[1] = (1, 0, 0, 0) |
     | 0xfe8 / 0xfec | stage 57 `grenade`: diagnostics cells (run time only, 0 in the file): count of dropped projectile pairs (wraps), partner instance of the last one |
     | 0xff0 / 0xff4 / 0xff8 / 0xffc | stage 52 `veincam`: diagnostics cells (run time only, wrap, 0 in the file): type-22 boxes given mode 61, type-22 boxes left at 1 without DTP 21237, fallbacks answered with 21237, with 21238 |

     Mask bits: bit0 / bit1 reserved (clear; a first draft held states 1008 / 1015 there, which `fin1008` now does), bit2 chunkdoll
     limit 8 (on), bit3 splash main target, bit4 impulse gate, bit5 hit speed (stage 41, on), bit6 state 1004 slot 1 (stage 40,
     on), bit7 tailoring reset to Medium in dialog case 8 (stage 42, on), bit8 notification 33, bit9 notification 34, bit10
     finisher kind 7 + notification 38, bit11 companion regeneration list, bit12 Land, bit13 T5 (stage 44, on; tested in the
     second byte 0x1243001, every stage 44 entry starts with `test byte ptr [0x1243001], <bit>`), bit14 MeleeAttack T-M1 + T-M2, bit15
     MeleeAttack T-M3 (stage 45, on; same entry form), bit16 hit structures from the companion records, bit17 knockback
     factor from the record, bit18 knockback flag argument (stage 48, on; tested in the third byte 0x1243002, every stage 48
     entry starts with `test byte ptr [0x1243002], <bit>`), bit19 dialog case 8 level start as the TU (unit rule + new-game
     block), bit20 render-hold clear after the case tail (stage 49, on; same byte and entry form), bit21 DLC 2 end scene checkpoint
     not copied into the snapshot, bit22 the same for the DLC 1 end record 9459 (stage 50, on; same byte; its one entry starts
     with `test byte ptr [0x1243002], 0x60` = both bits, each rule then tests its own bit), bit23 CPU count cap for PCs with more than 31 logical CPUs (stage 51, on; same byte,
     `test byte ptr [0x1243002], 0x80`), bit24 camera mode 61 for the DLC 2 rock veins, bit25 the doppelganger camera settings
     21237 / 21238 (stage 52, on; tested in the fourth byte 0x1243003, `test byte ptr [0x1243003], 1 | 2`), bit26 no contact between a projectile and its thrower's equipment (stage 57, on; same
     byte, `test byte ptr [0x1243003], 4`), bit27 the frame time of the cameras without the slow motion, bit28 InstanceParams[1] of
     the player model in a cinematic (stage 58, on; same byte, `test byte ptr [0x1243003], 8 | 0x10`), bit29 activity 916 also sends 0
     and each number once (stage 62, on; same byte, `test byte ptr [0x1243003], 0x20`), bit30 / bit31 free. A later combat part appends its code after the last part, takes the next free bit and keeps the
     addresses of the parts before it (the gates `check_combat.py` / `check_state1004.py` / `check_combat2.py` check every
     declared part). The section is the last one of the file, so it can grow (SizeOfImage) while no
     stage adds a section after it; a further new section would start at VA 0x1244000, raw 0x62e000.
     Since stage 46 `climb` that further section exists (`.tuclb`, below): `.tucmb` stays at 0x1000 (full since stage 62: 14 B free);
     a combat part that needs more goes into a new section behind `.tuanm` (stage 54; VA 0x1251000, raw 0x62f000).
   - Stage 46 `climb` adds section 12 `.tuclb` (VA 0x1244000..0x1245000, raw 0x62e000, RWX) for the TU's climbing fixes
     (own topic, own mask and marker, so the combat mask bits 16.. stay free for combat). Layout:

     | `.tuclb` offset | use |
     |---|---|
     | 0x000 | mask dword (file offset 0x62e000), default 0x0f: bit0 ledge corner, bit1 jump targets on vertical segments, bit2 edge probe stick part, bit3 edge probe best edge; bit4..31 free |
     | 0x004 | marker `CLB1` |
     | 0x008 | byte: look-ahead result of this ledge pass present (set at 0x74e814, taken at 0x74eaed) |
     | 0x00c | dword: that look-ahead result |
     | 0x010 | byte: best-edge rule latched by the edge check setup (0x5d84ad) for the best test (0x5d975c) |
     | 0x014 / 0x018 / 0x01c | diagnostics counters (wrap, nothing in the exe reads them): ledge nudges, jump-target TU cases, stick probes |
     | 0x020..0x03b | TU constants: 0.001, 1.01, 0.1, 1/2pi, 2pi, 0.5, sign bit |
     | 0x03c..0x0ff | free data |
     | 0x100..0x4ee | code: stage 46 `climb` (1007 B: ledge 0x1244100, look-ahead 0x1244215, jump target 0x1244230, edge setup 0x124430d, edge loop 0x1244389, best edge 0x12444ca) |
     | 0x4ef..0x4ff | free (17 B) |
     | 0x500..0x54d | code: stage 60 `startguard` (78 B: silent start 0x1244500, music group 0x124452f, release of a group 0x124453d); no mask bit |
     | 0x54e..0x54f | free (2 B) |
     | 0x550..0x57d | code: stage 63 `veinreach` (46 B: jump target 0x1244550); no mask bit |
     | 0x57e..0x57f | free (2 B) |
     | 0x580..0x58e | code: stage 65 `shadowcam` (15 B: slow motion for the camera mode 0x1244580); no mask bit |
     | 0x58f | free (1 B) |
     | 0x590..0x815 | code: stage 66 `lightorder` (646 B: end of the set builder 0x1244590, sort 0x12445ed, shadow lights left out 0x124472e, slot distributor 0x12447f9); no mask bit |
     | 0x816..0xfff | free code (2026 B) |

     The main entries start with `test byte ptr [0x1244000], <bit>`; the look-ahead, loop and best entries follow the
     cells / pass mode their partner entry wrote, so a bit change in the middle of one call cannot mix the two forms.
3. **Switches**: the recent guards are conditioned on bits of the fin mask at 0x1242020 (0x7f since stage 39: bit0-4 fin F1-F5, bit5 chunk,
   bit6 (0x40) fin1008): a new stage can use bit7 (0x80) so that it can be switched off at run time. A gate that compares the mask with 0x3f on a later exe
   needs the new value: the local `b247_chunk/emu_chunk.py` (not in the repository) does so in `fin` mode, so on stage 39 or later that one
   structural check reports 0x7f (expected). Stage 38 `combat` has its own mask cell at the start
   of its section (0x1243000, file offset 0x62d000; marker `CMB1` at +4), so the fin mask keeps its free bits. To hook into the player's frame, chain onto `hook_lara`
   (0x123e044 -> gp7 0x1241800 -> fx2 -> fx -> shadow_update 0x123df0c), never replace it.
4. **Emulation gate** (model: `b269_crash/emu_guard2.py`, `b265_sap/emu_sapctor.py` for the simple ones; `b247_chunk/emu_chunk.py`,
   `b246_crash/emu_dtpg.py` for the complete ones): unicorn `UC_MODE_32`, map 0x400000 and copy `.text` (or all the sections) from the file
   (`fmod_init_guard.va2off`), map a stack and fake memory (or the memory of a minidump), put a sentinel address as the
   return address and run `emu_start(site, sentinel)` on ORIG and on NEW, comparing eax/esp/written memory and the calls (hook
   `UC_HOOK_CODE`). The complete gates also check: NEW reproducible from ORIG + script, bytes changed only at the declared sites,
   capstone decoding of the new code. Add the gate to `tools/run_gates.py` (GATES/SINGLE lists).

## Do the gates run on Windows?
- `work/ws/b253_catena/run_gates_b253.sh` **no, not as is**: it is zsh (`#!/bin/zsh`, `typeset -A`), with `cd /Users/...` and the Mac venv; there is no zsh here.
  It only calls Python scripts (`emu_att`, `emu_att3`, `emu_g0`, `b250_verifica/emu_fx_local`, `emu_fx2`, `emu_keep`, `emu_b245`, `emu_dmg`,
  `b250_verifica/emu_fin_local`, `emu_dtpg`, `emu_chunk`) with the arguments `ORIG PAT`. Replaced by `tools/run_gates.py` (same pairs, + sap and cs2).
- Result on Windows (`gates/nat/ESITO.txt`, natural pairs): att PASS 6, att3 PASS 9, g0 PASS 30, fx PASS 43, fx2 PASS 18, keep PASS 15,
  b245 PASS 32, dmg PASS 13, fin PASS 59, sap 3000 boxes before NULL, cs2 4 cases ok ret. **dtpg and chunk NOT runnable**: the dumps
  `work/crash/B245_lotta/tru.exe.7852.dmp` and `work/crash/B246_finisher/live_t43.dmp` are missing; `b262_hairdump/emu_hairdt.py` also needs the
  `hair_*.dmp` dumps (B262_hair contains only keydump.log).
- `fin` mode (stage input -> 2b7ee74c, `gates/fin/`): att/att3/g0 PASS; fx, fx2, keep, b245, dmg, fin give FAIL **only in the structural
  checks** (reproducibility NEW = ORIG+script, "bytes changed only at the sites", hook_lara redirected by the later stages), with the same
  FAILs as the Mac logs `b253_catena/logs_ref/*_fin.txt` (made against chunk); one extra difference: b245 "fx/fx2/keep code in .tufx unchanged" now
  FAILs because hairdt wrote to .tufx+0x700 (expected). The functional checks in emulation are all OK.

**Note (write outside exe_chain):** on the first run of `run_gates.py fin` the gate `emu_fin_local` re-ran `patch_fin.py` with
`python -I` without `-B`, and Python wrote 3 bytecode cache files to `C:\tru-port\tools\__pycache__\` (`archive`, `bigfile`,
`names.cpython-312.pyc`, at 15:12). They are only caches (no effect on the content). I did not delete them. Fixed: `run_gates.py` now
adds `-B` in the copies; a new full run did not write anything else.

## Remaining uncertainties
- s8n: the script is rebuilt from the bytes (it is not the original source); semantics inferred from the disassembly + the project memory notes (guards <0x10000).
- No runtime test (offline): the rebuild proves only byte identity, not the in-game behaviour.
- Reproduction depends on clang: obtained with clang 23.1.5; another version might encode some instruction differently.
- "Free space" = zeros without static references: areas written only through register+offset cannot be detected this way; check the layout declared by the scripts.
