# Verified technical findings

Compact reference of facts the project established. "Verified" = checked against base-game Xbox↔PC pairs, against decompiled engine code, or in a running game.

## Containers and ids
* DRM = list of typed sections; CDRM = compressed DRM. Xbox is big-endian, PC little-endian. Section types seen: 2/7/8/11 generic (7 = DTP, 8 = script, 11 = object), 5 texture, 6 wave, 9 shader lib, 10 material, 12 mesh/terrain, 13 map, 100 symbols.
* Relocations: *internal* (pointer inside a section) and *external* (section-index references). `idref`s resolve by (type,id) across the loaded set. Writing a DRM requires external-reloc section indices to be remapped when sections are added/removed; appending a section at the end is safe only if no existing external reloc targets an index ≥ the old count.
* The engine keeps **one global texture cache keyed by id with a per-DRM refcount**. A material may point to a texture that is not in its own DRM, but then that texture must be contained in at least one *resident* DRM, otherwise it dangles when the container unloads → `R6025`. Check: `work/crash/B84_r6025/tex_lifetime_check.py`.
* Same material id ⇒ the engine must see identical shader-lib bytes in every DRM (gate `gate_stesso_id`); each translated material gets its own lib id (2756–2774, 2775–2781, 2782; 975/976 are VS/PS donors copied into streamgroups).
* The engine has **16352 "dead bits"** (unique-id bits); uids ≥ 16352 are no-ops for set and read as alive. DLC ids were shifted by +20000 for 5 intro uids.

## Materials
* Header: `+0x28..0x37` tuple of 4 shader lib ids (PS pass 0, PS pass 1, lit PS, VS); `+0x38` blend type (5 = alpha-blend additive `SRCALPHA/ONE`, 6 = reverse-subtract variant, 2–4 and 7–9 other modes; via `FUN_00527a80`); `+0x40` bits 3/7 (`0x88`) = translucent sort class only; `+0x4c..0x53` per-pass bytes (`+0x50..0x52` index the 16-byte MaterialParams records); MaterialParams at the internal reloc `0x5C`, count at `+0x58`, registers start at `c100`.
* PC and Xbox MaterialParams layouts differ per shader family; the mapping is a per-lib-pair permutation/compaction, derived by role signatures (`param_rules`, `work/ws/visual2/rolefix*.py`, `work/ws/contratti`). Blindly scaling them (B41) produced neon-green planks and red tints.
* Xbox DXN (2-channel normal) textures become PC DXT5 with `x` in R, `y` in A; the translator has an option `dxn` for materials whose normal sampler isn't named `*_Normal_`.

## Shaders
* Xbox pixel shaders are lit with a light model different from PC's; "transplant" copies the PC light block into the translated Xbox shader using numerically matched inputs/outputs (oracle: base-game pairs, 300/300 self-test).
* PC stock lit lib 242 has 8 slots (which slot the engine selects for a given draw was not established); the final colour is `lerp(color, c0, fog)` with `fog = tex(s15, (v4.w, c54.z)).x` (the Xbox shaders do the same with their `AttenuationSampler`/s15 read); a harness must return 0 for that fog read.
* Harness caveats: constants are random unless set; light attenuation sampler `s15` ('ATT' sentinel `c54.z = 0.987654`); Xbox `p_Lights` uses 13 registers per light; direct-light share is only 50 %/33 %, so results about direct lighting are weak.
* Shader acceptance: a lib with a sampler `dcl` ≥ s16 made the video driver fail at start-up (B75); stay within s0–s15 and check with `vm_ps_validate.ps1` + `vm_ps_draw.ps1`.

## Engine functions and crashes (PC `tru.exe` 1.1, unpacked)
| Address | What | Crash / fix |
|---|---|---|
| `FUN_00582200` | audio init | FMOD `System::init` failure leaves three locals uninitialised → AV `0x7b92fb`; `fmod_init_guard` zeroes them |
| `FUN_0050a5f0` / `FUN_005076e0` | projected light binding | `X+0x418` sometimes holds a pointer to a render view instead of the texture → AV `0x5076fa`; `light_tex_guard` restores it when it differs from the invariant of `FinalizeInitialization` |
| `FUN_005920b0` | SoundPlex node walker (jump table `0x5923cc`, 14 node types) | type 0 reads a float via `[edi+4]`; null data → AV `0x592218`; `soundplex_guard` hooks `0x5920D5` and returns NULL for null-data nodes (not for types 2 and 8, which handle it) |
| `FUN_007c493d` | D3D device creation | boot crash `0x3c4984` = infrastructure (driver/VM), not data |
| `FUN_004d7680`, `FUN_004d4be0`, `FUN_004d4a00` | UberObject command list / transition | used to trace gate/bridge logic |
| `FUN_0057ce50` (PC) / `FUN_82223398` (Xbox) | script interpreter, 133 cases | same structure on both |

## Cutscenes, audio, physics
* Cutscene command lists are records `{u16 type, u16 frame}{u32 uid}{u16,u8,u8}{u16 msg, u16 par}[extra]`; `length = 12 + 4*(type>>12)` (format A) or `8 + ...` (B, with initial DTP id); terminator `ffff0000`. Converting them as plain u32 words swaps type/frame and the cinematic never gets `Cine_Start`.
* Audio: all DLC audio was initially emitted as silence on purpose; real audio = Xbox XMA decoded and re-encoded as IMA ADPCM into the same-size Wave sections / `.mul` streams.
* SoundPlex Wave leaves (node type 2) name their wave by id at data `+0`; there is no relocation on that word, so a wrong id is a silent sound, not a crash. PC `+0` = the PC wave id of the Xbox id (base wave map; DLC-new waves keep their id), `+4` = {u8 priority, u8, u16}. Base game: 750 DTP pairs, 4 718 leaves, 0 against (offline, `tools/soundplex_wave_id_fix.py proof`). B281: 215 wave ids wrong in 22 DLC 2 DRMs (156 converted as DTP ids, 59 not mapped) - `fix` then `scan` exit 0 (offline). Detail: `docs/ENGINE.md` 18.1.
* `dlc_doppel_costume_a.drm` has no Xbox DRM: it is `doppelganger_casual.drm` with the object id 857 -> 1031 (section id and object `+0x14`). Built before `wave_swap.py`, it keeps the 630 silence stubs (B281). Rebuilt after the swap with `tools/doppel_costume_clone.py`, it carries the real audio; B281 then has 0 silent wave sections in the 5 affected DRMs instead of 1 784 (offline). Detail: `docs/ENGINE.md` 19.
* Physics records for custom-range grapple rings (tag `0x404`): the enable byte at `+4` must stay raw.
* u16-swapped type words in PC SoundPlex nodes (e.g. `0xB0000`) fall to the walker's default case and return NULL harmlessly (costume DTPs, knight_thrall, adren_trap).

## Water volumes (intro data of object 7)
Detail: `docs/ENGINE.md` 11.1; effect in game is open: `docs/INVESTIGATION.md` 11.
* Reader (offline, PC exe): `WATERVOLUME_ProcessIntroData` `0x6ac720` reads the 0xc0-byte intro data block as `+0x12` u16 = intro id of a linked instance (`INSTANCE_Find`, volume `+0xb4`), `+0x4c` u16 -> volume `+0xc0`, `+0x4e` u16 = flags -> volume `+0x7c` (0x2 ocean; 0x4 / 0x8 surface parameters, used only with a linked instance). So block words `+0x10` and `+0x4c` are **u16 pairs**, not u32; the open "Watervolume field `+0x10`" is this linked instance id.
* Base game (offline): 21 units, 55 volumes paired Xbox/PC by rounded position: `+0x10` is {u16 0, u16 id} on both sides in 55 / 55 (the id renumbered with the unit's intros), `+0x4c` keeps the u16 pair in 13 / 13 volumes where the two byte orders differ (42 give the same bytes either way).
* DLC (offline, B270 and B281 identical): 30 volumes in 12 unit DRMs. 27 `+0x10` words in 11 DRMs are whole-word swapped, so the PC reads linked id 0: DLC1 7 of 8 (`dlc_caverns_hall`, `dlc_dungeon`, `dlc_water_wheel`, `dlc_watertunnel`), DLC2 20 of 22 (`dlc2_goo_room`, `dlc2_hall_ceremony_goo`, `dlc2_hall_goo_machine`, `dlc2_hall_machine_ceremony`, `dlc2_machine_room`, `dlc_level2_start`, `dlc_yggdrasil_end`). 3 more hold a value that is neither byte order of the Xbox word (`dlc_watertunnel` 1, `dlc_yggdrasil_hall02` 2) and are only reported. `+0x4c`: 4 right, 26 zero. Check / fix: `tools/watervolume_ids.py` (`check`, `fix`, `selftest`; `--xbox` compares with the Xbox word).
* Effect in game (hypothesis, not verified in game): with linked id 0 the volume finds no linked instance, so the surface parameters `WATERVOLUME_Init` takes only with a linked instance are skipped (goo / water surfaces of the volumes above).

## DLC 2 player chart (`doppelganger_casual`)
Detail: `docs/ENGINE.md` 12.1.
* Object child id list (root DTP `+0x48`, u16, 0-terminated): PC id = Xbox id remapped by name; base game 794 object DRMs, 178 ids, all renumbered, 0 against (offline, `tools/dlc2_player_chart_fix.py proof`). B281: 2 of 5 ids in DTP 20212 not remapped (70 / 71 = `pr_spear_concentrated` / `pr_thorbolt` instead of 54 `camerashakes` / 55 `g_healthpack`).
* State record transition-index lists (`+0x1c`, u16): the PC keeps their order (base `lara.drm`: 1 013 of 1 015 lists the same transitions in the same order, 2 other content, 0 reordered). B281: two lists of DTP 20212 hold `9 8` instead of the Xbox `8 9` (one word swapped as u32); the two transitions exclude each other, so no effect in game is expected. `fix` changes these 6 words, then `scan` exit 0; the costume clone `dlc_doppel_costume_a` carries the same words and takes the fix when rebuilt with `tools/doppel_costume_clone.py build`.

## Sonar map collision meshes (`*_map.drm`)
Detail: `docs/ENGINE.md` 14.1.
* The collision mesh of a sonar map (type-13 section: header, vertices, faces, KD nodes) has a fixed byte order per word place: floats / counts / indices s32, `+0x54` {u16 vertexType, u16 height} and int16 vertices s16, the 4-byte face / node fields raw. Base game map pairs: 2 250 506 words follow it, 0 against (offline, `tools/map_mesh_fix.py proof`).
* DLC (offline, B270 / B281): 18 of 22 maps wrong - KD node bytes swapped as u32, or header / counts / face indices left raw so that no mesh is found on PC. `tools/map_mesh_fix.py fix` rewrites 740 611 words in 18 files, `check` then passes 22 / 22. The sonar hang with the swapped KD nodes was seen in game; the fixed maps are not yet confirmed in game.

## Enemy melee records
Detail: `docs/ENGINE.md` 13.5.
* Melee attack records (0x21c B + s16 list) that the game reaches only through a follow-up link (`+0x1c8`) have no base twin, so the converter typed them by the learned table; a wrong `+0x78` {type, anim} freezes the enemy (seen in game). Typed by a table from the base game pairs: 12 652 words, 0 contradicting (offline, `tools/melee_link_record_fix.py proof`). B281: 8 words in 3 DLC 2 thrall DRMs; `fix` then `scan` pass (offline).

## Uber object command table (machine column)
Detail: `docs/ENGINE.md` 9.1.
* The object command table of an uber block (`+0x10` count, `+0x14` entries {word, record count, records}, records {link index, message kind, value}) holds u32 words only: the base game has all 1 214 informative words byte-reversed Xbox -> PC, 0 kept (offline, `tools/uber_record_order_fix.py proof`, which also proves the other uber record rules R1 - R7 with 0 words to change). The executor `0x4d77a0` skips a record whose link index is out of range; a command value that no transition matches is dropped silently.
* B281 (offline): `dlc2_uo_machine_column` DTP 25548 has 4 wrong words - entry 2 record 0 value `00 00 02 00` (command 0x20000 instead of 2 for link 0, sent by the third switch) and entry 5 record 1 kept in Xbox order; no other uber DTP of B281 breaks a rule. `fix` changes exactly these words, `scan` then passes.
* In game (our build, Steam, 2026-12-01, the same rule on our tree): the column rose stage by stage to `idle_three` on all three links; leaving the room powered the machine off, the energy pillars and yetis appeared and DLC 2 played to the credits.

## Exe patch catalogue (`tru.exe` chain, B274, K13)
Detail: `docs/EXE_PATCHES.md`, data `docs/data/exe_patches.json`, tool `tools/exe_patches.py`.
* Every byte that differs between the Steamless output (`56d1ce2d`) and B270 (`2b7ee74c`) - 1306 bytes in the old sections plus the four new sections - belongs to exactly one of 40 `up.*` entries (one per chain stage or part of one); `diff` Steamless -> B270: 106 ranges, all catalogued. Rebuilt in our fork from the Steamless output and the catalogue sites, `scripts/build_exe.sh` (`f47814ff`), B138 (`5560abac`), B270 (`2b7ee74c`) and the unpublished chain stage `tu616` = B274 (`eee91f78`) come out byte for byte (offline; the build mode is not part of this repository).
* B274, `0x85e4ac`: the ledge floor limit read by `0x7260b0` (at `0x726354` / `0x7263eb`) is -628.9395 on PC 1.1 and -616.2975 in the TU. In game 2026-12-01, A/B on the Steam exe `ours_b138` (B138 + B274 + K13a + K13b + TU `0x5e7db0` + TU `0x6fe790`, md5 `a077a515`): original value -> the ledge floor test refuses and Lara dies in the goo at `dlc2_goo_room` ledge 2580; TU value -> she grabs the ledge.
* K13a, getter `0x5d5930` (TU `0x8229ed50`): markup types 21 / 22 / 23 -> `[P+0x5c0]` + 0 / 0xa0 / 0x140; PC 1.1 knows only type 21. In game 2026-12-01 A/B: original -> the jump from ledge 2527 targets another box; patched in place -> the vein. The chain has the same result since B159 (hook `0x5d593f` -> `.tuext` `0x123f520`, with extra null tests).
* Box class `0x5e7db0` (TU `0x822ac0c8`): TU type 22 -> `0x3d`; the caller `0x5e8295` stores it as the camera mode. In game 2026-12-01 hanging on the vein: camera mode 61 with the patch, 1 without.
* Segment step `0x6fe790` (TU `0x82400598`): the TU returns -1 for a box with flag `0x400000` **or** markup type 22, PC 1.1 tests only the flag; the chain has the TU logic since B159 in stage s7 (hook `0x6fe798` -> `.tuext` `0x123f586`). `ours.tu6fe790` does the same without a new section (cave `0x83dee8` in the `.text` zero tail). It and K13b (`0x759a90`, types 22 / 23 like 15) were in the exe of the 2026-12-01 play-through (DLC 2 to the credits, no crash) but are not tested on their own.
* Exe or data: a wrong value in exe code or an exe constant is an exe patch; a wrong value in a file the game loads is a converter fix - writing the corrected ledge word of a DLC file into memory at run time had no effect (2026-11-30, in game).

## Flashlight shadows (PC, verified in game on GOG, Nov 2026)

The PC flashlight data already has the Xbox shadow spot light (`g_personal_light` DTP 3404, entry 3 = record 3407,
spot, shadow on; identical on PC and Xbox). Four PC code gates stop its shadow: (1) the cast bit PCRenderLight `+0xc5`
bit 2 is cleared after creation; (2) the flashlight is never in the shadow list passed by SetLights `0x5076a0` ->
`0x505530` (call at `0x5076c2`); (3) static batches `0x50f7c0` register as casters (`0x504ee0`) only with data flag
bit 2 (`je` at `0x50fc32 / 0x50fd10 / 0x50fe2f`); (4) `PCRenderTerrain` draw `0x5128b0` (vtable slot `0x8499c8`) casts
per part through a 128-bit caster mask (part record `+0x18..+0x24`) without the flashlight's bit. Opening all four
in memory (`work/ws/flashlight_shadow`, TruFlashShadow 0.5) gives Xbox-like flashlight shadows. Xbox and PC both
switch flashlight shadows off per lighting zone (Croft Manor start, Mexico tunnel): not a port issue.
