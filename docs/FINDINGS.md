# Verified technical findings

Compact reference of facts the project established. "Verified" = checked against base-game Xbox↔PC pairs, against decompiled engine code, or in a running game.

## Containers and ids
* DRM = list of typed sections; CDRM = compressed DRM. Xbox is big-endian, PC little-endian. Section types seen: 2/7/8/11 generic (7 = DTP, 8 = script, 11 = object), 5 texture, 6 wave, 9 shader lib, 10 material, 12 mesh/terrain, 13 map, 100 symbols.
* Relocations: *internal* (pointer inside a section) and *external* (section-index references). `idref`s resolve by (type,id) across the loaded set. Writing a DRM requires external-reloc section indices to be remapped when sections are added/removed; appending a section at the end is safe only if no existing external reloc targets an index ≥ the old count.
* The engine keeps **one global texture cache keyed by id with a per-DRM refcount**. A material may point to a texture that is not in its own DRM, but then that texture must be contained in at least one *resident* DRM, otherwise it dangles when the container unloads → `R6025`. Check: `work/crash/B84_r6025/tex_lifetime_check.py`.
* Same material id ⇒ the engine must see identical shader-lib bytes in every DRM (gate `gate_stesso_id`); each translated material gets its own lib id (2756–2774, 2775–2781, 2782; 975/976 are VS/PS donors copied into streamgroups).
* DLC-new Symbols (type 100, Xbox id above the base map's largest Xbox Symbol 16348) are written as Xbox id + **480** (PC max 16828 - 16348); the base pair 16348 -> 10718 is fixed too. The numbers are fixed in `docs/data/dlc_symbol_shift.json` and read by `tools/dlc_generic.py`: a learned map rebuilt without its top pair would otherwise give 481 and move every DLC-new Symbol by one. Offline: the B270 kit's DLC scripts use 480 (38 220 script values checked by the community fork, none at 481); with the fixed file `DlcIds.sym` is unchanged on all 65 536 values for our map and equal to it for a map without 16348.
* The engine has **16352 "dead bits"** (unique-id bits); uids ≥ 16352 are no-ops for set and read as alive. DLC ids were shifted by +20000 for 5 intro uids.

## Generalbank title-update data
Detail: `docs/ENGINE.md` 20.1 and 21.1.
* The title update only appends to two generalbank tables the DLC 2 player needs: the input action map (Xbox DTP 48 = retail + 6 bindings in set 17, actions 141..147 from pad sources 32 / 3 / 2 / 33) and the GlobalInfo player object list (DTP 2, 28 ids + 857 `doppelganger_casual`). The PC generalbank (and B281) has neither (offline, `tools/generalbank_tu_data_fix.py proof` / `scan`).
* Both values live in the file the game loads, so they are fixed as data: `tools/generalbank_tu_data_fix.py fix` appends the TU-only entries (taken from `TitleUpdate.000` minus the retail layer at run time); B281: 6 bindings + 1 id, only DTP 47 and DTP 2 change (offline). Without 857 in the list a reload in DLC 2 crashed the camera; with it, no crash (in game, our build).
* The title update's mission screen script (134 f9, main menu -> DLC -> level) resets the player tailoring to Medium (print + five calls of `uiexperienceadjustmentmenu` f6..f10 with 1); retail Xbox script 134 and PC script 104 do not. Rule `tailoring` of the same tool appends the translated block to PC script 104 (B281: +1396 bytes, only script 104 changes; offline; the same block in game on the fork's tree 2026-12-10). Detail: `docs/ENGINE.md` 20.3.

## Materials
* Header: `+0x28..0x37` tuple of 4 shader lib ids (PS pass 0, PS pass 1, lit PS, VS); `+0x38` blend type (5 = alpha-blend additive `SRCALPHA/ONE`, 6 = reverse-subtract variant, 2–4 and 7–9 other modes; via `FUN_00527a80`); `+0x40` bits 3/7 (`0x88`) = translucent sort class only; `+0x4c..0x53` per-pass bytes (`+0x50..0x52` index the 16-byte MaterialParams records); MaterialParams at the internal reloc `0x5C`, count at `+0x58`, registers start at `c100`.
* PC and Xbox MaterialParams layouts differ per shader family; the mapping is a per-lib-pair permutation/compaction, derived by role signatures (`param_rules`, `work/ws/visual2/rolefix*.py`, `work/ws/contratti`). Blindly scaling them (B41) produced neon-green planks and red tints.
* Xbox DXN (2-channel normal) textures become PC DXT5 with `x` in R, `y` in A; the translator has an option `dxn` for materials whose normal sampler isn't named `*_Normal_`.
* DLC 1 grapple rings (`dlc1_ei_grapple_wall` 21164 / 21093, `dlc1_ei_grapple_ceiling` 20345 / 20344): the PC base ring material 16637 of `ar_ei_grapple_wall` (ShaderLibs 1704-1707, its textures) is the donor; both LODs take it whole, because the base shaders read the texture slots in the base material's roles (tested in game 2026-10-30, our build; `docs/ENGINE.md` 17.4, `tools/rule_owned.py`). B270 / B281 still carry the converted materials (offline: `check` fails on both files).
* DLC 2 end sequence Eitr (`co_dlc2_goo`, catalogue `docs/DATA_FIXES.md` D.eitr): material 26298 (Xbox PS 2712: the CTAB of slot 0
  declares MaterialParams[20], the fade slot 1 MaterialParams[21], so the PC material takes the Xbox's 21 vec4) and the refraction 26639 / 26640
  (Xbox PS 2375; the engine sampler `AttenuationSampler` s15 has the same name and register on the PC) translate directly with
  `xenos2sm3`: every constant the two shaders read (CameraPosition, TimeVector, GlobalParams, MaterialOpacity, MaterialParams)
  has a register in the surrogate's own CTAB, so no learned name table is needed. All 16 slots equal the Xbox-register
  translation in the VM (offline, `tools/eitr_shader_fix.py`). Before: B289 slot check 2 slot gaps (163 has no odd slots),
  3 surrogates; after: 0 / 0.

## Model HInfo boxes and target points (model DTPs, `tools/model_point_fix.py`)
Catalogue `docs/DATA_FIXES.md` D.modelpoint.
* HB boxes (68 B) and HC capsules (56 B) in arrays of more than one element sit on a 16-byte stride (0x50 / 0x40 apart):
  base game HB 163 strided arrays / 0 packed, HC 12 / 0; HS spheres are packed. Walking the stride more than doubles the elements
  of the 1 057 base Xbox model DTPs (925 -> 2 058); learned on the 1 055 base pairs this gives 40 (kind, word) rules, each with one byte order, 0 against
  (e.g. HB `+0x30` s16b2 1 491 informative samples, HB `+0x28` s32 634, HB `+0x3c` b2s16 962, HB `+0x40` raw 51,
  target point `+0x00` u16 pair 58); applied to the real PC bytes of all 1 055 base pairs they change 0 words.
* `dlc1_uo_pillory` DTP 20626 (24 boxes, all with the same Xbox `+0x30` word `11 00 00 00`): boxes 0..12 are right in B289,
  boxes 13..23 keep `11 00 00 00`, so the flags read 0x0011. In game on the fork's build (2026-11-28) Lara walked into the
  pillar exactly on the 165 degree arc of boxes 13..23; with the words fixed the collision holds.
* Target point word `+0x00` is {u16 seg, u16 TYPE}; the PC reads TYPE with `movzx eax, word [pt+2]` (0x71690d) and
  `TYPE & 1` gives the target flags. The two DLC 2 switches carry seg 1 / TYPE 0 in B289. In game 2026-12-12 on the
  fork's build (words fixed) the punch switch's target point reads seg 0 / TYPE 1 in memory and the machine column boxes
  hold the fixed words; using the switch was not checked yet.
* The target point id (`+0x1c`) is a platform enum and stays out of these rules (`model_point_fix.SKIP`).

## Particle and light record bytes
Detail: `docs/ENGINE.md` 4.1 and 5.1.
* Particle records (0x17c B, object data DTP `[+0x10]`, count u16 `+0x0c`): 66 of 95 word offsets have one byte class on all base objects (471 objects, 11 032 records, 328 877 informative samples, 0 against; offline, `tools/particle_light_bytes_fix.py proof`). B281: `+0x004` (raw) swapped as u32 in 4 records each of `dlc1_uo_raft_bridge` / `dlc1_uo_raft_bridge_spawned` (8 words); `fix` then `scan` exit 0 (offline).
* Object texture lists (object data DTP `u16 [+0x64]` groups `{u32 n; ids}` at `[+0x68]`): `0x52b360` masks every id with
  `0x1fff` after an object load and trusts n; a count in Xbox byte order crashed at `0x52b4a0` (B288 / B289
  `dlc_fx_cine_thrall_death`, in game 2026-12-09). Rule and tool: `docs/ENGINE.md` 5.1.1, `tools/texlist_count_fix.py`.
* Unit light records (0xe0 B, Level `+0x74` -> unit DTP): the light build reads 16 words only as bytes, and the base game keeps the Xbox bytes in all 9 168 such words of 573 records but one re-authored word (offline, same tool). B281: `+0xa8` swapped as u32 in `dlc2_treasure_room_cine` and `dlc_level2_start` (2 words); `fix` then `scan` exit 0 (offline). The effect of both in game is not checked.

## Small data leftovers in the B289 kit (record list, index word, Sequence repeat)
Detail: `docs/ENGINE.md` 5.3, 5.4, 18.2; catalogue `docs/DATA_FIXES.md` D.reclist, D.indexword, D.seqrepeat.
* Record lists `+0x34` / `+0x38`: Xbox records 0x24 B, PC 0x28 B (27 base lists, 806 / 806 records = the B278 rule).
  `dlc_fx_bloom` DTP 26699 still has 0x24 (the list B278 left out because the section must grow): re-spaced, section
  1 064 -> 1 080 bytes, pointers after the list moved; the result equals the community fork's DTP byte for byte.
* Descending record index word of 0x50-byte records ({u8 index, u8 0, u16}): 77 base DTP pairs, 848 / 848 words
  u8 u8 u16. `dlc1_uo_water_wheel` DTP 20790 has the u16 pair in the 4 records with index 0x14 / 0x10 / 0x0c / 0x08.
* SoundPlex Sequence `+0xc`: `dlc1_uo_crushers` DTP 20247, 2 words u8 u8 u16 instead of raw; the repeat byte (6) is
  right, so no change in sound is expected. The tool was merged without a build step; the step makes its gate pass.
* Tested in game (2026-12-11): the three fixed files load in their units (machine room, water wheel, dungeon halls),
  no crash; no visible or audible change was seen.

## Shaders
* Xbox pixel shaders are lit with a light model different from PC's; "transplant" copies the PC light block into the translated Xbox shader using numerically matched inputs/outputs (oracle: base-game pairs, 300/300 self-test).
* PC stock lit lib 242 has 8 slots (which slot the engine selects for a given draw was not established); the final colour is `lerp(color, c0, fog)` with `fog = tex(s15, (v4.w, c54.z)).x` (the Xbox shaders do the same with their `AttenuationSampler`/s15 read); a harness must return 0 for that fog read.
* Harness caveats: constants are random unless set; light attenuation sampler `s15` ('ATT' sentinel `c54.z = 0.987654`); Xbox `p_Lights` uses 13 registers per light; direct-light share is only 50 %/33 %, so results about direct lighting are weak.
* Shader acceptance: a lib with a sampler `dcl` ≥ s16 made the video driver fail at start-up (B75); stay within s0–s15 and check with `vm_ps_validate.ps1` + `vm_ps_draw.ps1`.
* Full-screen look materials of the DLC 2 doppelganger (model record list DTP 20134 of `doppelganger_casual`): records 10 / 11 -> material 24356, 12 / 13 -> 24958 (colour 0x80ffffff, held until removed), 14 -> 20744 (event 0x32, the shadow-power look). A record with a material word is drawn as a full-screen quad with that material (instance effect type 0x85, PC `tru+0x1469a0` -> `tru+0x146340` -> `tru+0x13ef30`). The converter gives 24356 / 24958 the stand-in 405 (rgb = textures x InstanceParams c132, alpha = MaterialOpacity c98): a screen quad gets no InstanceParams, so it is black and opaque. Xbox 2368 (24958) redraws the back buffer with 13 taps towards the centre and a grey / tint mix by MaterialParams and GlobalParams[7] (c147), alpha = MaterialOpacity; Xbox 2324 (24356) draws 2 x the vertex colour. Their Xbox VS (2325 / 2402) pass `Color0` in the colour and fog slots, PC VS 406 does not. Fixed by B316_look (D.look). The kit's own translation of 20744 (lib 3100: params as `def` c209..c214 / c223, PC VS 12 which passes the colour) is the same slot-0 shader as a direct translation with the params in c100..c106.

## Engine functions and crashes (PC `tru.exe` 1.1, unpacked)
| Address | What | Crash / fix |
|---|---|---|
| `FUN_00582200` | audio init | FMOD `System::init` failure leaves three locals uninitialised → AV `0x7b92fb`; `fmod_init_guard` zeroes them |
| `FUN_0050a5f0` / `FUN_005076e0` | projected light binding | `X+0x418` sometimes holds a pointer to a render view instead of the texture → AV `0x5076fa`; `light_tex_guard` restores it when it differs from the invariant of `FinalizeInitialization` |
| `FUN_005920b0` | SoundPlex node walker (jump table `0x5923cc`, 14 node types) | type 0 reads a float via `[edi+4]`; null data → AV `0x592218`; `soundplex_guard` hooks `0x5920D5` and returns NULL for null-data nodes (not for types 2 and 8, which handle it) |
| `FUN_007c493d` | FMOD, adds an effect to a channel group (not D3D device creation) | boot crash `0x7c4984` (module offset `0x3c4984`) when FMOD did not start; `fmod_empty_guard` |
| `FUN_004d7680`, `FUN_004d4be0`, `FUN_004d4a00` | UberObject command list / transition | used to trace gate/bridge logic |
| `FUN_0057ce50` (PC) / `FUN_82223398` (Xbox) | script interpreter, 133 cases | same structure on both |

## Script member operands (cast accesses)
Detail: `docs/ENGINE.md` 7.1.
* Script code reaches a member of another object as `op7e <script T>` (cast) then `op11..op15 X`; X is compiled against T's class layout. `dlc_generic.script_rebase` re-lays a DLC class whose base grew on the PC and shifts only the member ops of that class's own code (op0c / op0f / op10), so a cast access from another script keeps the Xbox offset. Rule X_pc = the same member (chain level + index) in T's PC chain; a level with another member count on the PC is matched by name Symbol through proven Symbol pairs only (a guessed Symbol = unprovable, never written). Base game pairs, 21 148 member operands: with `main`'s `DlcIds` 21 132 proven, 40 moved, 16 unprovable, 0 against; with a Symbol twin table 21 148 proven, 53 moved, 0 against (offline, `tools/script_cast_member_fix.py --selftest`).
* DLC 2 machine room crash at `0x7b35de` after "Machine power turned off" (in game, 2026-11-30): room script 25417 reads the stickybool of switch class 25894 at Xbox +108 instead of PC +120 and the sticky getter `0x7b35a0` takes another member as sticky data. B281: this one word in 10 DLC 2 DRMs; `fix` then `check` 0 wrong (offline). With the same rule on our tree the line passed, the checkpoint was saved and DLC 2 was played to the credits (in game, 2026-12-01, Steam).

## Symbol placeholders in DLC script copies (script 72)
Detail: `docs/ENGINE.md` 7.6; catalogue `docs/DATA_FIXES.md` D.symplace.
* A Symbol value `40000 + Xbox` is the converter's collision placeholder; it names no PC Symbol. The copy of generalbank
  script 72 in 12 DLC 1 DRMs still holds the prototype names Xbox 2047 / 2048 as 42047 / 42048 (`+0x6a40` / `+0x6a5c`).
  The base pair of script 72 (Xbox title update / PC patch) has PC 2108 / 2109 there; over the 153 generalbank script
  pairs (142 by name, 11 by section id) these are the only votes, 0 contradicting (`tools/symbol_placeholder_fix.py
  proof`). DLC 2's copies are right.
* B289 (offline): 24 words in 12 DRMs; `fix` then `scan` 0. No visible change expected: the game uses the resident
  script 72 of generalbank, not the DLC copies (not re-checked in game).

## Cutscenes, audio, physics
* Cutscene command lists are records `{u16 type, u16 frame}{u32 uid}{u16,u8,u8}{u16 msg, u16 par}[extra]`; `length = 12 + 4*(type>>12)` (format A) or `8 + ...` (B, with initial DTP id); terminator `ffff0000`. Converting them as plain u32 words swaps type/frame and the cinematic never gets `Cine_Start`.
* Audio: all DLC audio was initially emitted as silence on purpose; real audio = Xbox XMA decoded and re-encoded as IMA ADPCM into the same-size Wave sections / `.mul` streams.
* `.mul` streams are decoded by tru.exe's own MMX IMA decoder `0x5957a0`, not by FMOD: nibble 0 of a block is ignored (samples 1 .. 63 from nibbles 1 .. 63, "game order"; FMOD and the Wave sections use nibble 0 for sample 1) and the step is capped at 8191 (offline, code and base pairs). An encoder for `.mul` must target that decoder: `tools/mul_audio_nch.py` `encode_game` models it exactly; the FSB-order encode decodes far worse under it and a cap-blind encode leaves clicks (offline; clicks heard in game in the DLC 1 intro). Detail: `docs/ENGINE.md` 18.5.
* Language tracks: the Xbox DLC packages keep 16 `.mul` streams (7 cinematics, 5 DLC 1 radio lines, 4 doppelganger lines) once per speech language (specs `ffffffe1` EN, `ffffe002` FR, `ffffe004` DE, `ffffe008` IT, `ffffe010` ES; no other language). The PC ModLoader loads `<path>_%03d` of the mask `1 << language` before the plain name, so these are 80 files `<name>.mul_001 / _002 / _004 / _008 / _016`; without them every DLC cutscene plays in English. Dutch asks for `_2048` and falls back to the English file (no Dutch speech exists); `_032` is the Japanese slot. Built on the player's PC by `tools/lang_variants_build.py` (offline; German DLC 1 intro heard in game). Detail: `docs/ENGINE.md` 18.6.
* SoundPlex Wave leaves (node type 2) name their wave by id at data `+0`; there is no relocation on that word, so a wrong id is a silent sound, not a crash. PC `+0` = the PC wave id of the Xbox id (base wave map; DLC-new waves keep their id), `+4` = {u8 priority, u8, u16}. Base game: 750 DTP pairs, 4 718 leaves, 0 against (offline, `tools/soundplex_wave_id_fix.py proof`). B281: 215 wave ids wrong in 22 DLC 2 DRMs (156 converted as DTP ids, 59 not mapped) - `fix` then `scan` exit 0 (offline). Detail: `docs/ENGINE.md` 18.1.
* `dlc_doppel_costume_a.drm` has no Xbox DRM: it is `doppelganger_casual.drm` with the object id 857 -> 1031 (section id and object `+0x14`). Built before `wave_swap.py`, it keeps the 630 silence stubs (B281). Rebuilt after the swap with `tools/doppel_costume_clone.py`, it carries the real audio; B281 then has 0 silent wave sections in the 5 affected DRMs instead of 1 784 (offline). Detail: `docs/ENGINE.md` 19. Since B321_nodoppel the build leaves it out: the loading screen offers a DLC outfit only when its DRM exists, and the Xbox has none for this one (`docs/COSTUMES.md`).
* In game (Dec 10, 2026, GOG exe, B270-based DLC 2 tree): after `wave_swap.py` (1 154 stubs -> real audio in `doppelganger_casual` 630, `lara_doppelganger` 489, `wp_dlc_handgun` 34, `player_tru_dlc2_extension` 1) and `soundplex_wave_id_fix.py` (215 words in 22 DLC 2 DRMs), the shadow-power swish plays on every press and the DLC handgun firing sound is audible. After #20 alone, both were still silent; adding #18 restored them. Before the data fixes, the game started both sounds (sound log: gunshot voices on group 62 with 3D volume 0.2–0.3, swish on group 78), but their waves were silence stubs. Steam, other restored sounds, and the alternate costume were not tested.
* Physics records for custom-range grapple rings (tag `0x404`): the enable byte at `+4` must stay raw.
* u16-swapped type words in PC SoundPlex nodes (e.g. `0xB0000`) fall to the walker's default case and return NULL harmlessly (costume DTPs, knight_thrall, adren_trap).

## Typed record families (learned type-7 table)
Detail: `docs/ENGINE.md` 2.2.
* DLC DTPs without a same-size base twin are typed word by word by the learned type-7 table; where no base sample reached a field the word comes out with the right bytes in the wrong order. Four record families have a firm rule from the base-game pairs (offline, `tools/typed_family_fix.py proof`, 0 against): base copies (8 979 ids, the PC base copy word for word), unit DTP intro data (intro `+0x7c` u32, intro data blocks by object and size, names raw, water volume u16 pairs, a pointer-path table over 77 base units), uber action argument words (kind 6 `+4` raw, kind 11 / 20 `+4` s32) and SoundPlex type 9 record `+0` (u16 pair, 934 base words).
* B281 (offline): 322 words in 16 DRMs - base copies 206 in 3 (`dlc_yggdrasil_end`, `dlc_yggdrasil_hall01`, `dlc_yggdrasil_hall02`), unit DTP intro data 112 in 13, uber action 1 (`dlc2_uo_capsuleadren_switch`), SoundPlex type 9 3 (`dlc1_uo_dragon_slider`). `fix` then `scan` exit 0; only the planned words change.

## Object and anim event lists
Detail: `docs/ENGINE.md` 5.2.
* Object event lists (object `+4`) and anim event lists (type-7 DTP with a u32 0 head) share one record format; each record word key (kind, payload words, word index, payload byte 0, event type) has one byte class on the base pairs: object lists 324 lists / 11 271 words, anim lists 13 483 lists / 633 456 words, 0 against (offline, `tools/object_event_lists_fix.py proof`). The kind-1 sub `0x32` id word is one u32 by its reader (`0x5486b2`, `mov eax, dword [esi + 4]` -> `0x54df80`), although its key is a u16 pair on the base; the tool takes it from the reader (offline, code).
* B281 (offline): object lists 0 words (the six sub `0x32` ids hold the u32); anim lists 2 words in `doppelganger_casual` (kind-2 events of type 14 / 13, DTPs 22271 / 24382, base class u16 pair); `fix` then `scan` exit 0. The effect of the two words in game is not checked.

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

## Data words in the wrong byte order (markup poly lines, f32 values as u16 halves)
Detail: `docs/ENGINE.md` 13.6 and 14.2; catalogue `docs/DATA_FIXES.md`.
* Object markup poly lines (ledge lines, rings: object DTP `+0x58` records, record `+0x58` poly line) are u32 words only: base game 3 876 words, 0 against (offline, `tools/markup_poly_fix.py proof`). Our conversion of `dlc2_uo_gooconverter` had one ring point z (DTP 22645 +0x938) as a u16 pair, the coarse key of the learned type-7 table being the cause; with the word fixed Lara climbs the whole upper goo ring (in game 2026-12-01, our build). B281 has this word right (offline: 0 wrong words).
* An f32 that the PC holds as a u16 pair while the same Xbox value is a u32 elsewhere in the same section is a wrong word (rule VF): base game 115 980 tested words, 0 hits (offline, `tools/halfswap_value_fix.py proof`). B281: 6 words in the DLC 2 yeti thralls (`yeti_thrall_dlc2_` DTP 24577, `yeti_thrall_armored_dlc2_` DTP 24890), e.g. 10.0 / 90.0 / 199.78 read as almost 0 (offline). Integers are not ruled this way (the base holds both forms of the same small value thousands of times).

## Chunkdoll owner id (thrall pieces)
Detail: `docs/ENGINE.md` 13.4; catalogue `docs/DATA_FIXES.md`.
* Chunkdoll object data `+0x08` holds the object id of the creature the chunkdoll belongs to; the base game renumbers it like every object id (3 / 3 base chunkdolls, offline, `tools/chunkdoll_owner_fix.py proof`). B281 and B270: `viking_thrall_chunkdoll_dlc2_` holds 932 (`yeti_thrall_dlc2_extension`) for the Xbox 927 (`viking_thrall_dlc2_`); the three other DLC chunkdolls are right. `fix` then `scan` pass (offline).
* The B281 owner words with Xbox + 5 (this one and the three thrall extension owners, ENGINE 13.7) equal the converter's symbol id map (`DlcIds.sym`) of the Xbox ids, not the object id remap (offline, with our copy of the id tables); which conversion path chose the symbol map is not traced (hypothesis). No other DLC object id at Xbox + 5 in B281 (offline, aligned u16 words of all paired type-7 sections).

## Enemy melee records
Detail: `docs/ENGINE.md` 13.5.
* Melee attack records (0x21c B + s16 list) that the game reaches only through a follow-up link (`+0x1c8`) have no base twin, so the converter typed them by the learned table; a wrong `+0x78` {type, anim} freezes the enemy (seen in game). Typed by a table from the base game pairs: 12 652 words, 0 contradicting (offline, `tools/melee_link_record_fix.py proof`). B281: 8 words in 3 DLC 2 thrall DRMs; `fix` then `scan` pass (offline).

## Thrall extension data (DLC 2 companion objects)
Detail: `docs/ENGINE.md` 13.7; catalogue `docs/DATA_FIXES.md`.
* The `_extension` objects of the DLC 2 thralls (object data type `0x3d`, read by the Xbox title update at 47 places) have no base twin; the converter typed their words by the learned table. Field widths from the TU readers, the embedded hit reaction struct from the base enemies (19 pairs, 9 405 words, 0 contradicting), the move records they point at by the melee record table (offline, `tools/thrall_extension_fix.py proof`). B281: 196 + 33 words in 3 DRMs; `fix` then `scan` pass (offline).
* Two value faults: the anim id at `+0x3c` of the viking extension went through the object id remap (Xbox 108 = `co_recorder` -> PC 124); the owner id at `+0x08` holds Xbox + 5 in B281 (932 / 936 / 948 instead of 927 / 931 / 943), ids of other objects in the build's own object list. `objlists.build_remap` keeps DLC ids, so the PC value is the Xbox id (offline).
* The hit records (`+0x28` / `+0x2c`, 0xc4 bytes) have readers only in the title update: the hit structure selector `0x82301dc0` (record + 0xc before the enemy's own table for damage types 0..16) and the knockback `0x822f73a8` (record `+0x40` as force, else 3.0); retail and PC 1.1 have none, so Lara's DLC 2 blows (types 18..27) get no hit structure on the PC (offline, sbs diff retail / TU). Exe stage 48 `hit` adds both readers (`docs/ENGINE.md` 13.15; played 2026-12-12 as stage 47 on stage 46).

## Jump records of the DLC 2 player (issue #68, goo room)
Detail: `docs/ENGINE.md` 12.3; catalogue `docs/DATA_FIXES.md` D.jumpflags.
* The flag word `+0x2c` of a jump record decides at `0x771c96` whether the target search may pick the box Lara hangs
  on (bit `0x10`) or excludes the whole box (bit `0x20`). In `doppelganger_casual` the converter sent it through the DTP
  id map (Xbox DTP 1056 -> PC DTP 857): `0x420` -> `0x359` in 17 jump kinds, among them the hang kinds 86 / 87. At the
  end of a ledge piece of a round goo tub the search then finds Lara's own ring and the chart takes the ledge end jump
  #522 / #523 instead of the shimmy. The base pairs keep the word as a byte-swapped u32 (`lara` / `lara_casual`: 212 /
  212 records, 34 of them `0x420`), `tools/jump_flags_fix.py proof`.
* B289 (offline): 34 words in 2 DRMs (`doppelganger_casual` 17, its clone `dlc_doppel_costume_a` 17; B270 the same);
  the 6 other player DRMs with an Xbox source have 0. `fix` then `scan` 0. Played 2026-12-10 with these files: kit
  without the step = #522 / #523 at the tub ends and one death with full health; with the step 0 x #522 / #523 (two
  sessions, a full circle around the top tub). The cause of death after #522 / #523 is not known.

## Uber object command table (machine column)
Detail: `docs/ENGINE.md` 9.1.
* The object command table of an uber block (`+0x10` count, `+0x14` entries {word, record count, records}, records {link index, message kind, value}) holds u32 words only: the base game has all 1 214 informative words byte-reversed Xbox -> PC, 0 kept (offline, `tools/uber_record_order_fix.py proof`, which also proves the other uber record rules R1 - R7 with 0 words to change). The executor `0x4d77a0` skips a record whose link index is out of range; a command value that no transition matches is dropped silently.
* B281 (offline): `dlc2_uo_machine_column` DTP 25548 has 4 wrong words - entry 2 record 0 value `00 00 02 00` (command 0x20000 instead of 2 for link 0, sent by the third switch) and entry 5 record 1 kept in Xbox order; no other uber DTP of B281 breaks a rule. `fix` changes exactly these words, `scan` then passes.
* In game (our build, Steam, 2026-12-01, the same rule on our tree): the column rose stage by stage to `idle_three` on all three links; leaving the room powered the machine off, the energy pillars and yetis appeared and DLC 2 played to the credits.

## Flashlight shadows (Xbox parity update, verified in game, Dec 2026)

The PC flashlight data already has the Xbox shadow spot light (`g_personal_light` DTP 3404, entry 3 = record 3407,
spot, shadow on; identical on PC and Xbox). Four PC code gates stop its shadow: (1) the cast bit PCRenderLight `+0xc5`
bit 2 is cleared after creation; (2) the flashlight is never in the shadow list passed by SetLights `0x5076a0` ->
`0x505530` (call at `0x5076c2`); (3) static batches `0x50f7c0` register as casters (`0x504ee0`) only with data flag
bit 2 (`je` at `0x50fc32 / 0x50fd10 / 0x50fe2f`); (4) `PCRenderTerrain` draw `0x5128b0` (vtable slot `0x8499c8`) casts
per part through a 128-bit caster mask (part record `+0x18..+0x24`) without the flashlight's bit.

In the owner-reported in-game GOG test, the Xbox-accurate profile used stock zone and brightness behavior
(`AllZones=0`, `ShadowFovScale=1.0`), data-marked static batches, terrain caster masks, and `StaticAllCast=0`.
Disabling forced casting of unmarked batches removed the straight beam cut seen with the broader caster setting.
That cut was a PC-side bug, not Xbox behavior; the Xbox comparison shows a continuous beam without the artificial cut.
Stock zone switching, including the Jan Mayen bright-zone detach, matches Xbox behavior. High-speed flickering was
also observed on Xbox and is not classified as a PC-only defect. Lara and her gear may still cast; their exclusion
remains an ongoing bugfix, not part of this update. Steam was not tested.

## Exe patch catalogue (`tru.exe` chain, B274, K13)
Detail: `docs/EXE_PATCHES.md`, data `docs/data/exe_patches.json`, tool `tools/exe_patches.py`.
* Every byte that differs between the Steamless output (`56d1ce2d`) and B270 (`2b7ee74c`) - 1306 bytes in the old sections plus the four new sections - belongs to exactly one of 40 `up.*` entries (one per chain stage or part of one); `diff` Steamless -> B270: 106 ranges, all catalogued. Rebuilt in our fork from the Steamless output and the catalogue sites, `scripts/build_exe.sh` (`f47814ff`), B138 (`5560abac`), B270 (`2b7ee74c`) and the unpublished chain stage `tu616` = B274 (`eee91f78`) come out byte for byte (offline; the build mode is not part of this repository).
* B274, `0x85e4ac`: the ledge floor limit read by `0x7260b0` (at `0x726354` / `0x7263eb`) is -628.9395 on PC 1.1 and -616.2975 in the TU. In game 2026-12-01, A/B on the Steam exe `ours_b138` (B138 + B274 + K13a + K13b + TU `0x5e7db0` + TU `0x6fe790`, md5 `a077a515`): original value -> the ledge floor test refuses and Lara dies in the goo at `dlc2_goo_room` ledge 2580; TU value -> she grabs the ledge.
* K13a, getter `0x5d5930` (TU `0x8229ed50`): markup types 21 / 22 / 23 -> `[P+0x5c0]` + 0 / 0xa0 / 0x140; PC 1.1 knows only type 21. In game 2026-12-01 A/B: original -> the jump from ledge 2527 targets another box; patched in place -> the vein. The chain has the same result since B159 (hook `0x5d593f` -> `.tuext` `0x123f520`, with extra null tests).
* Box class `0x5e7db0` (TU `0x822ac0c8`): TU type 22 -> `0x3d`; the caller `0x5e8295` stores it as the camera mode. In game 2026-12-01 hanging on the vein: camera mode 61 with the patch, 1 without.
* Segment step `0x6fe790` (TU `0x82400598`): the TU returns -1 for a box with flag `0x400000` **or** markup type 22, PC 1.1 tests only the flag; the chain has the TU logic since B159 in stage s7 (hook `0x6fe798` -> `.tuext` `0x123f586`). `ours.tu6fe790` does the same without a new section (cave `0x83dee8` in the `.text` zero tail). It and K13b (`0x759a90`, types 22 / 23 like 15) were in the exe of the 2026-12-01 play-through (DLC 2 to the credits, no crash) but are not tested on their own.
* Type-22 attach drop K2 (stage 7 S7d, found by @joeyxo-rgb, PR #77): the TU lowers the attach z of a type-22 TNode by **474.075**, not 2.024233. TU `0x823fddc4` `lis r9,-0x7df8` / `0x823fddc8` `lfs f0,-0x1a54(r9)`: the displacement `0xe5ac` is signed, so the word is `0x8207e5ac` = `0x43ed099a` = 474.075, subtracted at `0x823fde04` (`fsubs f12,f13,f0`); read unsigned, `0x8208e5ac` lies in `.pdata` and holds `0x40018d08` = 2.024233, the value `stage7_src.py` carried (offline, TU image). In the chain exe K2 is `.tuext` `0x123d9b4` (file `0x6279b4`), read only by `subss xmm2, [0x123d9b4]` in the S7d stub `0x123f5cb` behind `cmp eax, 0x16`; K1 `0x123d9b0` (47.4075) has two readers (S7d / S7e) and stays (offline, capstone). Exe chain stage 43 `k2fix` writes the word (`08 8d 01 40` -> `9a 09 ed 43`, output `3c500b5f`), gate `work/ws/stage_k2fix/check_k2fix.py` (offline). In game: PR #77 reports the same word on the contributor's installed Steam exe (2026-12-12): Lara grabs and hangs at the intended height and the goo-corridor jump before the machine room succeeded; the stage 43 chain exe is not played.
* Exe or data: a wrong value in exe code or an exe constant is an exe patch; a wrong value in a file the game loads is a converter fix - writing the corrected ledge word of a DLC file into memory at run time had no effect (2026-11-30, in game).

## Unit and water volume ids (offline, Dec 2026)
* Water volume links (intro data `+0x10`) and the UnderWaterRay records (underwater light rays) of a unit carry intro
  ids. The ray records: unit DTP root `+0x160` = count, `+0x164` -> that many records of 0x100 bytes; record `+0` =
  {u16 intro id of the instance the rays attach to, u16 0}. `tru.exe` reads that u16 at `0x6d7585` / `0x6d98c6` and looks
  it up with `INSTANCE_Find` (`0x5b3950`) when record `+0x84` bit 0 is clear; with no instance the rays use the record's
  own position. Base game: PC = Xbox id renumbered in the intro-id numbering (level-block offsets) in 64 / 64 volumes and
  84 / 84 ray records (27 units; every record of a unit holds the same id on both platforms); the Symbol id map would give
  the right value in only 6 / 64 and 5 / 84. In 15 / 15 base units with water a water link equals the ray id. On the DLC
  the converter ran 3 volume links and 18 ray ids through the Symbol map and wrote 12 ray ids (`dlc_dungeon` records
  3-14) swapped as a u32; the DLC intro ids are kept, so the PC value is the Xbox id. In the DLC neither the right nor the
  wrong ray ids name an existing instance (none is an intro or marker uid of a DLC unit; the swapped words read 0), so
  `INSTANCE_Find` returns NULL either way: no visible change is expected (data parity). Intro word `+0x70` keeps the
  Xbox bytes raw (base 1 619 / 1 619); the only DLC breach is the `dlc2_goo_room` water volume. Tool:
  `tools/unit_intro_id_fix.py` (proof / scan / fix, rules `waterlink`, `unitid` = the ray records, `intro70`).

## GOG `tru.exe` (offline, Dec 2026)
* The GOG exe (`76b4da2f`) is the Steamless output of the Steam exe (`56d1ce2d`) with two differences, both outside the
  executed code: `0x40..0xFF` (DOS-stub area) holds the SteamStub `VLV` block that Steamless zeroes, and the last 16
  bytes of `.text` (file `0x43DFF0`, VA `0x83DFF0`) are `0x10` padding instead of zeros. Proof: the Steamless output with
  these two ranges taken from the Steam exe / set to `0x10` has the GOG whole-file MD5; of 1 575 blocks of 4 KiB only
  these two differ (`work/ws/gog/data/blocks_gog_tru_76b4da2f.txt`). Zeroing both turns the GOG exe into the Steamless
  output, so every exe stage and the kit's exe patch apply unchanged (`scripts/install_dlc.py gog_to_steamless`,
  `work/ws/gog/tools/gog_exe_normalize.py`). The GOG data files were already byte-identical to Steam.

## Xbox archive priority (offline, Dec 2026)
* With both DLCs installed the Xbox mounts the DLC packs in ascending number (`FUN_822d12a8` probes `dlc%i:\Pack%i.000`,
  `FUN_822d2618` adds them through `0x8211c5a8(fs, pack, 0, 1)`, which inserts at the front of the archive list), appends
  the base layers and then inserts the TitleUpdate at the front; lookup (`FUN_8211c138` / `8211c268`) returns the first
  archive that has the name. Priority: TitleUpdate > pack11 > pack10 > pack2 > pack1 > base layers. Consistent: the TU's
  `objectlist`, `objlist.dat`, `unitlist`, `locals.bin` equal pack11's.
* 23 names exist in two packs with different content. The port took the pack10 copy of 9 of them (`tools/convert_dlc.py`
  searched pack10 first): the three goo FX (`dlc_fx_goo_dun_ist`, `_tres_ist`, `_tres_line_ist`: pack11 drops one particle
  record and its texture, edits 2-3 records and a 50000 -> 2000 radius), `dlc_fx_cine_thrall_death` (pack11: 14 records instead
  of 10, 9 textures and 1 DTP more, animation 4246 -> 6535 / 6536), `co_dlc_knight_thrall` (5 FX records edited) and four
  `co_*` files whose pack11 copy differs only in script order. Used by `dlc_dungeon`, `dlc_treasureroom` (DLC 1) and
  `dlc2_machine_room`, `dlc2_hall_*`, `dlc2_treasure_room_cine` (DLC 2). `tools/convert_dlc.py` now searches in the Xbox
  order; the 9 files are rebuilt with `work/ws/pack_priority/`. In-game look: untested.

## Files the release kit still ships (offline, Dec 2026)
* Inventory with `tools/kit_dependency.py` against the B138 and B270 kit manifests and the trees of a full build of the
  community fork (`docs/data/kit_dependency.tsv`). B270: 485 files; 194 equal (99 md5, 95 same
  content with another zlib stream), 283 produced but different (audio encoding, data fixes, shaders),
  1 built on top of the kit file, 7 only from the kit.
* The 7 files only from the kit and their own way: `tru.exe` (the exe chain; the B138 exe = `scripts/build_exe.sh` plus the fourth guard `up.reticle` that
  `docs/data/exe_patches.json` already lists); `globalsoundinfo.drm` (`tools/globalsoundinfo_build.py`: the player's PC
  file plus the title update edit of sound DTP 792, three new sound groups for DLC 2, 88 bytes of recorded values; raw
  DRM md5 = the kit file with `--kit-form`, see below); `dlc_doppel_costume_a.drm` (`tools/doppel_costume_clone.py`); `MD5.txt` (not needed); and
  three files that need no tool because the PC original from the bigfile covers them: `l3_main_bedroom.drm` (a
  converted Xbox unit, no DLC unit refers to it), `co_monitor_frame.drm` (object 111, requested only by two base game
  units) and `pr_handgunbullet.drm` (object 59; B270 set the three wrong words of B138 in DTP 2906 back to the PC
  values, so the PC original equals B270 apart from resident script copies and one normal byte; not checked in game).
* Menu images (`image/*.raw`, 38 files in B306): `raw_image_convert.xbox_to_pc` of the player's Xbox image is
  byte-equal to the baseline file for all 38 (offline, `build_patches_kit.py` `img`). 37 from the copy the kit maps;
  `dlc_outfit_costume_n.raw` (format 13, linear) is in pack10 and pack11 with the same pixels but header flags word [4]
  0x10 (pack10) / 0x70 (pack11): the baseline was converted from the pack10 copy, so that copy is the conversion source.
* `globalsoundinfo.drm`, group entry `+0x7c` is a u16 DSP kind (`0x58de54` compares a word, `0x587620` reads it with
  `movzx`; base entries 58 / 59 carry it as u16 halves). The kit writes the two new values of groups 77 / 78 (4 / 1)
  swapped as u32, so on PC their u16 reads 0 and the two groups get no DSP effect. `globalsoundinfo_build.py` writes
  the base-rule form by default (TU form, recorded md5); `--kit-form` gives the kit bytes (md5 = the kit file). Heard
  in game on a build of our fork (DLC 2, Dec 2026): group 77 echo clearly, group 78 chorus faintly.


## Finisher Y (player states 1008 / 1015, Dec 2026)
Detail: `docs/ENGINE.md` 12.2, `docs/EXE_PATCHES.md` `ours.fin1008`, `work/ws/b293_finisher/README.md`. All offline
(code reading of the TU, retail and PC images, byte compare, emulation); the exe form is not played.
* PC 1.1 and the retail Xbox give state 1008 (finisher Y) only slot 4 (`0x76d9a0`: facing / target point into
  gameTracker +0x1270 / +0x1260); the TU record adds enter / empty / tick handlers that aim the anim channel of the
  machine's section at the targeter-7 target every frame, and gives state 1015 an exit (ThrallFatalityEnd) that kills a
  target still held in CM+0x48.
* PC state slots are cdecl with the state machine as the only argument; slot numbering equals the Xbox (enter slot 0,
  exit slot 2, per frame slot 3, second enter slot 4).
* The TU inserted 0x10 bytes in the state machine (PC +0x4f0..+0x4fc = TU +0x500..+0x50c; TU +0x4f4 / +0x4f8 have no PC
  field) and 4 bytes in the gameTracker before +0x540 (TU +0x544); the other fields the handlers use have the same
  offsets on PC, retail and TU.
* Exe chain stage 39 `fin1008` (B293 exe `58129c14` on B294; on B289 `97de9ef2`) ports the three handlers with the PC
  twins of every TU callee; `emu_fin1008.py` 18 / 18, `check_fin1008.py` all MATCH, `rebuild.py catena` reproduced the
  B289 form.

## UI widget members (generalbank screens, offline, Dec 2026)
* A script member's type is the Script named by its DataType union (kind-B id relocation of type 8), named by that
  Script's nativeName: PC `uibitmap` 89, `uitext` 92, `uidebugtext` 91, `uirenderimage` 86. PC generalbank has 52
  screen scripts (all under `uiscreen` 93) with 1404 widget members.
* Init block +0x5c holds the content: `uibitmap` = texture section id (kind-A id relocation type 5, resolves in the
  same DRM on every instance, PC and Xbox), `uitext` = locals.bin string index, `uidebugtext` = pointer to the text.
  Position / size / rotation fields are inferred only (`docs/ENGINE.md` 7.13, `tools/ui_catalog.py`).
## DLC text ids (offline, Dec 2026)
Tool and levels: `tools/text_catalog.py`, `docs/CATALOGS.md` "Text catalog".
* The text tables are `mods/local/locals.bin_NNN` (UTF-8). DLC texts: PC id = Xbox id + 3885 (PC 5169..5291 = Xbox
  1284..1406); 5136..5168 are Xbox base-game texts the PC table lacks. 122 of the 123 DLC ids of B290 hold the
  pack11 English text (5211 is empty in pack11).
* Scripts hold text ids in two native types, found through the member's DataType id reference to the native Script:
  `uitext` (u32 at +0x5c of the depth-1 init node; on the Xbox the id is the u16 in the first half of that word) and
  `uilocalstrproperty` (+0 of the depth-1 node). Checks: generalbank Script 104 gives the DLC menu ids 450 / 451 /
  456 / 457 / 463; 1 024 DLC fields equal the Xbox source word mapped by the text map.
* No DTP or Data word of the converted DLC DRMs was written through the text map: Xbox x in 1284..1406 with the PC
  word x + 3885 at the same offset occurs only in the 55 `uilocalstrproperty` Script words.
* `uitext` text ids of the DLC Scripts went through the **Symbol** map. The walker's offset field saturates at 64, so
  +0x5c has the label `('init', 10, 1, 64, ut)`, which the learned script table does not contain; the lookup falls
  back to `('init', 10, 1)`, class `id16a:100` (a Symbol in the first u16), the same fallback as the uidebugtext words
  (Golden shotgun, below). B290: 1 077 `uitext` fields in 26 DRMs differ from the mapped Xbox word
  (`uilocalstrproperty`: none). 933 of the 1 017 inside the table equal `DlcIds.sym` of the Xbox word (replayed on our
  `work/generic/idmap.json`), 60 hold 40000 + Xbox id (outside the table: the chapter title Script 72 copies of DLC
  1), 84 in the DLC 2 copies of Script 72 match neither. The DLC ids among them, 148 fields in 24 DRMs: Xbox 1290 /
  1374 (title-update error screen) -> PC 1319 / 1403 instead of 5175 / 5259, 1297 / 1316 (objective / hint revealed
  pop-up) -> 1326 / 1345 instead of 5182 / 5201, 1286 / 1289 (unlock screen) -> 5033 / 1318 instead of 5171 / 5174,
  1406 -> 1435 instead of 5291. The PC ids they hold are base tutorial lines or empty. Effect in game: not tested
  (`docs/INVESTIGATION.md` 14).

## Golden shotgun (DLC 1 reward 219, Dec 2026)
Detail: `docs/ENGINE.md` 7.2 and 20.2, `docs/EXE_PATCHES.md` `ours.tu77bd80`.
* HUD icon: `0x77bd80` names the weapon in hand by its kind, and the name picks the HUD icon; PC 1.1 knows kinds 0..4,
  the TU adds kind 5 = `wp_dlc_gold_shotgun`. Without it the HUD shows the pistols' icon while the golden shotgun is in
  hand. Exe entry `ours.tu77bd80`: compare 5, sixth table entry in the int3 padding after the table, case + name in the
  `.text` zero tail (no new section). In game 2026-12-07 (fork, DLC 1): golden shotgun, pistols and shotgun each show
  their own icon, from the exe alone.
* uidebugtext init blocks: the learned script table has no base sample for `uidebugtext` (Xbox userType 329), so the
  converter Symbol-mapped the first u16 of flags, floats and colours. B281: 415 wrong words in 46 members of 24 unit
  DRMs (`dlc_dungeon` 23339 member 2: 10; 45 countdown digits of the title-update error screen: 9 each).
  `tools/script_learn.py` `uidebug_words` classes them by the PC layout; nothing outside these leaves changes. PC 1.1
  never shows these screens, so the fix restores Xbox values without a visible change. For a finished tree:
  `tools/uidebugtext_fix.py` (`scan` B281: 415 words in 24 DRMs; `fix`, re-scan 0; only these words differ).
* uitext text ids (`docs/ENGINE.md` 7.3): the id at `+0x5c` of a `uitext` member's depth-1 init node (Xbox u16 +
  0, PC u32) was written through the Symbol map instead of the text map (Xbox 30 `MEDITERRANEAN SEA` -> PC 30 `Are
  you sure?...`, map 52). B290: 993 such fields in 26 unit DRMs (DLC 1 842, DLC 2 151: DLC 1 copies of the chapter
  title Script 72, title-update error screens, DLC 2 objective / hint revealed pop-ups, the DLC 2 skip-cutscene
  prompt, an area name list, the unlock screen); 900 fields right. For every one of the 1 893 the PC English text of
  the right id equals the Xbox pack11 English text, for none of the 993 the old one (offline). 110 fields of PC base
  copies (DLC 2 Script 72 members 54..59, Script 73) are the PC game's own data and are not written.
  `tools/uitext_id_fix.py` (`scan` / `fix`, re-scan 0). Not seen in game.
* UI element init words (`docs/ENGINE.md` 7.4): the other init words of the same UI members (floats, u32 fields,
  the colour `ff606060`, the PC-only field behind the text id) were classed per label, not per field. B291: 2 387 words
  in 31 scripts of 24 unit DRMs; the text ids of these members are already right there (B291_uitextid, same 177 values).
  One of them is the flags word of the caption screen 26728's colour timeline (`+0x628`, `00010000` instead of
  `00000100`): the timeline never notifies the screen at its end, and the game stays black and paused after the
  treasure room cinematic of ceremony visit 2. In game, same save, only the four DRMs with 26728 swapped: black with the
  B289 files, plays on with the fixed ones. `tools/ui_init_fix.py` (`proof` / `scan` / `fix`, re-scan 0), gate
  `tools/ui_text_init_scan.py`.
* Camera orientation records (`docs/ENGINE.md` 7.5): the camera command gamebase f54 applies a `rotationtarget`
  record's yaw / pitch curve only when the byte `+0x18` / `+0x19` is set (PC `0x7767e0`, Xbox `0x824a3a70`). The
  converter swapped that word as one u32 (`01 01 00 00` -> `00 00 01 01`), so f54 does nothing in every DLC record
  (B292: 49 of 49, 16 scripts in 16 unit DRMs; 7 yaw targets also through the Symbol map): after the DLC 1 intro and
  the DLC 2 ceremony flashback the camera stays steep from above. `tools/rottarget_fix.py` (`proof` / `scan` / `fix`,
  re-scan 0). In game (16 DRMs swapped, A / B): DLC 1 intro end A steep from above (pitch -60), B behind Lara (pitch -17);
  DLC 2 start A no turn, B turned to the record's yaw -170. The ceremony flashback return was not played.
* Unlock screen heading (text 5174; our choice, not a port fault): the heading of the unlock screen (script 23339,
  member 1) is a developer placeholder, Xbox 1289 = PC 5174, the same on both platforms and untranslated except
  Dutch; the original constructor hides it and no script opens 23339. `tools/locals.py` has an opt-in rule
  (`build --test-weapon-name`, or `testweapon IN_DIR OUT_DIR` on finished tables) that gives PC 5174 the weapon's
  name PC 5172 (Xbox 1287) in each language. Without a mod that shows the heading nothing visible changes.

**Loading screen check list** (title-update version of generalbank script 6 only). PC 1.1 and B281 carry the PC
script 6, which has no golden-shotgun entry, so nothing changes in B281. A port of the TU script 6 should end with
these five words in section 8:6 (offsets of the fork's port, 75 348 bytes; "first port" = what the fork's first
conversion wrote):

| Offset | Word | TU | first port | should be | Why |
|---|---|---|---|---|---|
| `+0xc7e0` | label text id of the golden entry | 1287 | 1287 | 5172 | 1287 is the Xbox id; PC 5172 is the weapon's name (DLC text ids: PC = Xbox + 3885) |
| `+0x10cfc` | label binding path | [16417, 361] | [16417, 363] | [16897, 363] | 16897 = the PC name of the label member (DLC Symbol shift), field 361 -> 363 |
| `+0xeda4` | binding count | 1 | 0 | 1 | the first port took the count for a glyph-list count and zeroed it |
| `+0xed20` | menu row word | 6 (TU `+0xed1c`) | 5 | 6 | the PC menu block has one word more in front; 5 came with the PC init block |
| `+0x11b20` | start-list count (construction list) | 193 | 182 | 193 | the PC init block before it brings the PC count; with 182 eleven entries (six base-game backgrounds) get no parent and stay black (fork, in game) |

The first three are in the fork's tree and were seen in game. `+0xed20` = 6 is the TU value and was **not tested in
game** (the fork still has 5). The words matter only with the TU script 6; the fork's build steps for that port can
follow as a separate PR.


## Chunkdoll limit 8 (thrall pieces, Dec 2026)
Detail: `docs/ENGINE.md` 13.8, `docs/EXE_PATCHES.md` `ours.combat`, `work/ws/stage_combat/README.md`. All offline (code
reading of the TU, retail and PC images, byte compare, static walk of the stage code); in game: the limit 8 / 4 at the
same compare (8 / 4 chunkdolls at once, no crash), the B294 exe started; not fought with on the B294 exe.
* "Create chunkdoll" refuses while the global count is at the limit: PC 1.1 `0x696fa8` `cmp dword ptr [0xecfc70], 4` and
  retail Xbox `0x823769a0` compare with 4, the TU `0x823766c0` with 8 (`0x82376700 cmpwi r11, 8`). The count has no array
  behind it (only `inc` `0x6970b8` / `dec` `0x696e5c`), so 8 needs no other change. Exe chain stage 38 `combat` (B294 exe
  `85e9e2cc`) sets the limit 8 behind bit 2 of the mask in its own section `.tucmb`; `check_combat.py` 19 / 19.


## Punch combo: every punch hits (stage 40 `state1004`, Dec 2026)
Detail: `docs/ENGINE.md` 13.9, `docs/EXE_PATCHES.md` `ours.state1004`, `work/ws/stage_combat/README_state1004.md`. Offline
(TU / retail / PC code reading, static and unicorn gates); the exe stage was not played.
* Lara's contact hit adds its target to the player's hit list (+0xa4, 8 slots) and drops a contact whose target is already
  listed (`0x7190ad` add-if-absent `0x6e6990`). The TU clears the list on every combo record: record 1004 of Lara's state
  machine has a slot 1 (re-enter) = `0x8245efc8` (clear unless parameter 0x415). Retail and PC 1.1 have no slot 1, so punches
  2 - 4 of X X X X never hit; a fork log on the chain exe (2026-12-10) shows 752 hit 10 times and 755 / 754 / 753 / 759 never.

## Melee splash main target, impulse gate, hit speed (stage 41 `combat2`, Dec 2026)
Detail: `docs/ENGINE.md` 13.10, `docs/EXE_PATCHES.md` `ours.combat2`, `work/ws/stage_combat/README_combat2.md`. Offline
(TU / retail / PC code reading, static and unicorn gates); the exe stage was not played. The same translations run in the
fork as a run-time plugin.
* Splash: the TU passes the main target of a melee splash as an 18th argument to the area damage (`0x823e1220` ->
  `0x8237ae88`), which skips it after its self test (`0x8237af64`); PC 1.1 and retail have 17 arguments and hit the main
  target twice (direct + area).
* Impulse gate: the TU sends no impulse 0x91 from Lara's contact hit to a target with `[[inst+0x10]]+4` bit 0x400000
  (`0x823e1870`); PC 1.1 `0x7192da` and retail send it to every target, which throws the enemy up on every punch.
* Hit speed: the TU fills the hit message msg+0x44 / +0x48 with (int) A+0x10 / A+0x14 of the attack data (`0x823e169c` /
  `0x823e16ac`); PC 1.1 `0x719169` pushes 0 / 0, so hit types 21 / 26 (record s+0x30 = 0) are never knocked back.
* Not ported: the TU's type-27 substitute attack record `[CM+0xc8]` (`0x823e160c..0x823e1674`).
## Base-twin check of the converted DLC (offline, Dec 2026)
Tool: `tools/base_twin_check.py TREE` (read-only).
* Offline: on B291 and on B292 (253 DLC DRMs with an Xbox source), 31 879 sections of types 2 / 7 / 8 / 11 are base copies
  the DLC did not change (normalised Xbox content = an Xbox base content of the same id). 31 838 equal the PC base content
  byte for byte. The other 41 are scripts PC 213 (27 DRMs) and 66 (14 DRMs) with another size than the PC base; their
  Xbox content matches another Xbox base version of the id (`loose`). These are version mismatches between the stores, not
  proven conversion faults.
* Offline: 5 294 base sections the DLC changed have one layout on all four sides (Xbox DLC, Xbox base, PC base, PC DLC).
  In every one of them, each word the DLC left equal to the Xbox base is the PC base word. 268 sections of another size and 2 with
  other relocations are skipped. That is the case of the DLC 1 copies of Script 72 (a re-authored UI script): their init words
  were wrong in B291 and are covered by `tools/ui_init_fix.py` (B292), not by this check.
* The harness was sanity-checked on a copy of `dlc_caverns`: one changed word in an unchanged base copy and one u16-swapped
  word in a checked DLC-changed section are each reported (exit 1).
## Shadow power from the pad (stage 47 `padshadow`, offline, Dec 2026)
* Offline (TU code): the TU shadow update `0x823d7a10` turns the DLC 2 shadow power on while input record 141 or 145 is
  held (`0x823d7b6c..0x823d7b98`, bit 4 of `[[[0x8286dd90]+0x18]]` +0x1a70 / +0x1b30), with no window-focus test.
* Offline (data): records 141 / 145 are bound in the TU to the pad sources of RB / LB (32 / 33); on the PC these sources feed
  only records 22 / 21 (`work/ws/stage_padshadow/inputmap_evidence.py` 4 / 4).
* Offline (code): the port's `sh_held` read only the Shift key; exe chain stage 47 `padshadow` adds the pad records 22 / 21
  without a focus test and keeps Shift with it (`check_padshadow.py`, `emu_padshadow.py`). Not played; ENGINE 21.2.

## Level start from the game: DLC 2 without the outfit selection (stage 49 `mission`, Dec 2026)
Detail: `docs/ENGINE.md` 13.16, `docs/EXE_PATCHES.md` `ours.mission`, `work/ws/stage_combat/README_mission.md`. Offline
(TU / retail / PC code reading, static and unicorn gates); played 2026-12-12 with the same code as stage 48 on the first
hit build (DLC 1 -> DLC 2 from the pause menu without the outfit selection, DLC 2 -> DLC 1 with it); the stage 49 exe
itself not played. The same translation runs in the fork as a run-time plugin.
* Pause menu -> DLC -> mission screen -> yes ends in the dialog accept case 8. The TU compares the level name with
  `dlc_level2_start` .. `dlc_level6_start` (`0x820760f8`) and calls `MainTracker_UILoadLevel(&name, 0 / 1, 0, 1)`
  (`0x8247f510`): no outfit selection for those units, and the 4th argument 1 runs the new-game block with the reset that
  zeroes the chosen costume. Retail and PC 1.1 call `(&name, 1, 0, 0)`: the outfit screen appears and a DLC 1 outfit chosen
  earlier in the session is kept, so DLC 2 started from DLC 1 loads Lara instead of the doppelganger.
* After the case the TU clears the render hold byte (`0x8247f57c`, PC `0xdb94de`); retail and PC 1.1 do not.
* The game tracker's doppelganger byte +0x1244 needs no fix: the PC tracker constructor `0x71c2d0` clears it with its
  memset (0x1310 bytes) as the TU's `0x82413878` (0x1320).

## Continue after the DLC credits: end-scene checkpoints (stage 50 `continue`, Dec 2026)
Detail: `docs/ENGINE.md` 6.2 "End-scene checkpoint", `docs/EXE_PATCHES.md` `ours.continue`,
`work/ws/stage_continue/README_continue.md`. Offline (PC code reading, static and unicorn gates); the fault itself seen in
game 2026-12-13 on stage 49 without plugins; the stage not played.
* The last scene of DLC 2 (`dlc2_treasure_room_cine`) sets checkpoints 12163 / 12164 on its own `cinematic_object`; the
  checkpoint handler copies them into the save snapshot (`SAVE_SaveGame(0)` at `0x6a1e12`). After the credits "Continue"
  restores that snapshot (`0x78b217`) and Lara starts on the scene's stage; the countdown autosave, held during the scene,
  fires a few frames into that level and writes the state into `Autosave.TRUSave`, so it stays broken after a restart. The
  DLC 1 end does the same with record `dlc_treasureroom` 9459 (origin in the air).
* Nothing else reads that snapshot before the main menu (`SAVE_RestoreGame` has 7 callers, none in the credits / menu path).
* The TU never continues into a DLC from the main menu: its "Continue" skips saves with the DLC mark (game block `+0x1a4`).
  The PC has no mark; stage 50 instead does not copy the end-scene checkpoints (bits 21 / 22), so "Continue" and the
  autosave keep the checkpoint before the end scene. An autosave already written in the scene set is not repaired.

## Start-up crash with more than 31 logical CPUs (stage 51 `threadcap`, Dec 2026)
Detail: `docs/ENGINE.md` 3.1, `docs/EXE_PATCHES.md` `ours.threadcap`, `work/ws/stage_threadcap/README_threadcap.md`.
Offline (PC code reading, static and unicorn gates); the crash seen in game on a PC with 36 logical CPUs; the stage not
played.
* WinMain calls the CPU count `0x4a21d0` once. With equal process / system masks it walks `1 << i` while that is not above
  the system mask; the step `0x4a2455` shifts modulo 32, so with bit 31 set (a 32-bit process on a PC with 32 or more
  logical CPUs sees `0xffffffff`) the loop does not end and `0x4a235d` writes past a 256-byte stack array. Unequal masks
  return 8 at once (`0x4a2244`), which is why `start /affinity FFFF` works.
* Stage 51 caps each mask with bit 31 to its lowest 8 set bits right after `GetProcessAffinityMask` (`0x4a2238`); 31 CPUs
  or fewer stay unchanged. 8 is the value of the unequal-mask path; with 25 or more CPUs the first level load hung in the
  fork's run-time test, 8 / 16 / 24 loaded equally fast.

## Camera on the DLC 2 rock veins (stage 52 `veincam`, Dec 2026)
Detail: `docs/ENGINE.md` 22.1, `docs/EXE_PATCHES.md` `ours.veincam`, `work/ws/stage_veincam/README_veincam.md`.
Verified in game (Steam build, stage 52 exe + camera DTPs 21237/21238/22194 in `generalbank.drm`): camera on rock veins (mode 61), doppelganger camera settings (turns back behind her sooner), and combat camera all behave as on the Xbox TU.
* The TU gives markup type 22 (rock vein) camera mode 61 (`0x822ac0c8`); the PC keeps 1. Mode 61 has per-mode values
  only in the TU's doppelganger camera settings DTP 21237 (sets 22194 [76] / [77], second-table key 22); the PC settings
  DTP 20 and the retail Xbox DTP 21 have no entry for modes 0 / 32..34 / 58..63, so on DTP 20 mode 61 is only the reset
  `0x5fee10` (fewer values than mode 1).
* The TU picks 21237 / 21238 while the doppelganger flag is set (`0x822bc198` / `0x822c61d8`); the PC inlines the same
  fallback 28 + 6 times and always reads GlobalInfo +0x144 / +0x148. DTP 21237 / 21238 / 22194 are not in any PC, retail
  Xbox or DLC file, only in the TU generalbank.
* Stage 52 translates both parts, each only when the TU DTP is loaded; without the DTPs it is stage 51. The data step that
  adds the three DTPs to `generalbank.drm` is separate (build step B319_camdtp).

## Out of memory in DLC 2 (stage 53 `heap512`, Dec 2026)
Detail: `docs/ENGINE.md` 4.5, `docs/EXE_PATCHES.md` `ours.heap512`, `work/ws/stage_heap512/README_heap512.md`.
The crash seen three times in game (fork build); the stage offline only (static and unicorn gates), not played.
* The main game heap is one region of 256 MB. After several unit changes its free space is in pieces, and the terrain
  sections of the machine room (18 576 752 bytes) and goo room (18 239 056 bytes) need one piece each.
* In the session of 2026-12-22 the largest possible block fell from 88.2 to 16.2 MB on the way from the DLC 2 start to the
  goo room, while 1.16 GB of address space were free.
* Stage 53 lets the heap reserve 512 MB. Two constants; memory is still committed only when it is needed.

## Crash when a save of the other DLC is loaded from the game (stage 54 `animcap`, Dec 2026)
Detail: `docs/ENGINE.md` 4.5, `docs/EXE_PATCHES.md` `ours.animcap`, `work/ws/stage_animcap/README_animcap.md`.
The crash seen once in game (dump of 2026-12-24); the stage offline only (static and unicorn gates), not played.
* The game has room for 3000 loaded animations. Lara brings 1744, the DLC 2 player 1361 others, a DLC level about 900.
* Loading a DLC 2 save while DLC 1 is played keeps Lara's animations loaded: about 3900. The game does not test the end of
  the table, writes over other data and then copies to address 0.
* Stage 54 moves the table to a section of its own with 6000 entries.

## Crash while the area loads again after a death (stage 55 `releasewalk`, Dec 2026)
Detail: `docs/ENGINE.md` 17.2.1, `docs/EXE_PATCHES.md` `ours.releasewalk`, `work/ws/stage_releasewalk/README_releasewalk.md`.
The crash seen twice in game (fork builds, DLC 1 water area). The 45 bytes of the stage were played on another exe (fork build
`4acbeb10`, 2026-12-23); the stage 55 exe is checked offline (static and unicorn gates).
* The game puts released models and textures on a list and deletes the list once per frame. A water surface that is deleted
  releases its own texture, which goes on the same list. If the list is exactly full at that moment, it moves to a larger
  buffer, but the loop goes on in the old, freed one and crashes at its end.
* So the crash needs an exact count (512 in both dumps). The same death passes in most runs.
* The Xbox release and the title update keep a chain instead of a list, nothing moves there. The PC resources have no field for
  that chain, so the stage is a protection of our own: the loop counts and looks up the list again every round.

## Enemy pounce too fast above 30 fps (stage 56 `approach`, Dec 2026)
Detail: `docs/ENGINE.md` 13.13.1, `docs/EXE_PATCHES.md` `ours.approach`, `work/ws/stage_approach/README.md`. Found by
Sevastopol2269 (PR #163).
* PC 1.1 limits the approach of a melee attack per picture, the title update per 1/30 s. At 60 fps the DLC 2 yeti therefore
  pounces twice as fast as on the Xbox.
* Measured in game at 60 fps (2026-12-24, Steam Machine, position read from memory): about 5660 units per second, calculated
  5689. With the two bytes of the stage in memory about 2900, calculated 2845; the yeti still attacks. One long pounce on
  each side. Other enemies and the stage 56 exe itself are not played.

## Sticky grenade that stays in the air (stage 57 `grenade`, Dec 2026)
Detail: `docs/ENGINE.md` 13.17, `docs/EXE_PATCHES.md` `ours.grenade`, `work/ws/stage_grenade/README_grenade.md`.
The fault seen in game (fork build, DLC 1). The stage 57 exe was played on 2026-12-24: two throws, both
14.2 m. Offline: static and unicorn gates.
* With the golden shotgun on Lara's back a thrown grenade stays next to her hand and explodes there. With the normal
  shotgun in its place the next throw flew.
* The physics filter for projectiles drops a pair only when the partner is the grenade launcher. The other things Lara
  wears can be touched, and a sticky grenade holds on to what it touches. The worn weapon has no body, so the grenade is
  tied to the world: it hangs in the air.
* The retail Xbox exe and the title update have the same filter, query and stick code. Stage 57 is a protection of our own:
  a projectile does not touch its thrower or what the thrower carries.

## Camera in the slow motion of the shadow power (stage 58 `slowcam`, Dec 2026)
Detail: `docs/ENGINE.md` 22.2, `docs/EXE_PATCHES.md` `ours.slowcam`, `work/ws/stage_slowcam/README_slowcam.md`. Code of the
title update, the retail Xbox exe and the PC read side by side; static and unicorn gates. The camera part was played on
2026-12-25, the cinematic part not looked at.
* The title update divides the frame time of four camera classes and of the camera shake by the world time scale. Retail
  and PC do not, so while the shadow power slows the world to 0.3 the PC camera runs at 0.3 of its speed too. Measured in
  game over 1.5 s: 70 degrees without the division, 233 with it.
* In a cinematic the title update sets InstanceParams[1].x of the player's model to 1, and the doppelganger's shaders then
  drop their rim light. The PC never sets it.
* Two more parts of the title update's power start have no effect with the shipped game: a camera bit whose only reader
  is a camera class that never runs, and the messages 0x1f4 / 0x1f5, which only move two DLC 2 switches between nodes
  that nothing leads to.

## Colour of the DLC 2 shadow meter (stage 59 `shadowbar`, Dec 2026)
Detail: `docs/ENGINE.md` 21.3, `docs/EXE_PATCHES.md` `ours.shadowbar`, `work/ws/stage_shadowbar/README_shadowbar.md`.
Played on 2026-12-25 together with the data step: every colour seen, the pulse not.
* The title update's HUD script asks the exe three questions about the shadow power before it colours the meter. Stage 7
  binds the three functions, but they always answer 0. With the script alone the meter would be red all the time.
* Xbox rule: red from the moment the meter is empty until it is above 150 of 1000 again; white above 750; orange to yellow
  in between. During the 6 second refill delay after a costly move the colour pulses.
* Stage 59 gives the three functions the title update's rules on the shadow power the exe already has. Without the new
  script (data step B349_shadowhud) nothing calls them.

## Start without sound (stage 60 `startguard`, Dec 2026)
Detail: `docs/ENGINE.md` 18.8, `docs/EXE_PATCHES.md` `ours.startguard`, `work/ws/stage_startguard/README_startguard.md`.
Found in the code and emulated, then seen in game with a forced error (26 December, Proton, with the stage 60 exe and before
that in the exe `276ff49e` with one more proposed stage). A real one is not known.
* The guards of the stages 2 and 17 hold. The game's sound start, run in an emulator with FMOD's own code and a device that
  cannot be opened, crashes without them at `0x7b92fb` / `0x7c4984`, the two addresses of the old dumps, and runs through with
  them.
* A third way was open: the device opens but does not start. FMOD then takes its output down, and the game's channel group
  "music" writes into it: crash at `0x7bdfe0`, at every such start.
* Without a sound device the game has always started silent, with FMOD's NoSound output. Stage 60 does the same after any error
  of the sound start.

## The diagnostic loggers in the exe (stages 20 `log` and 22 `logf`, taken out by stage 61 `nodiag`, Dec 2026)
Detail: `docs/ENGINE.md` 12.4, `docs/EXE_PATCHES.md` `ours.nodiag`, `work/ws/stage_nodiag/README_nodiag.md`.
In game (26 December, Proton): the stage 61 exe runs in the main menu, DLC 2, DLC 1 and the main game, the counters stay 0;
in the exe `074981bd` with one more proposed stage 64 rooms load. The crash of the logger is only emulated.
* They write into memory, never into a file: three small rings in `.tuext`. No tool of this repository reads the rings; the wall
  run report (`work/ws/vena_ledge/REPORT.md`) used the condition ring by hand.
* They are cheap: 29 instructions per condition, 52 per wall test, 64 per animation start (emulated). Four dumps of the
  running game (129 to 279 s after its start) hold 54 to 84 logged animation starts and 1 171 to 3 328 changed conditions. No gain in frame rate is
  measured or claimed.
* The animation logger can crash where the retail code does not: it reads through `ebp`, and one of the three callers passes the
  track's last argument in it, which may be 0. Emulated (`0x1240e54` reads address 8); no dump of it is known.

## The corkscrew that does not stop (stage 62 `notify`, Dec 2026)
Detail: `docs/ENGINE.md` 7.10, `docs/EXE_PATCHES.md` `ours.notify`, `work/ws/stage_notify/README_notify.md`. The fault was
seen in game on the PC, the right behaviour on the Xbox version. The cause was found offline. The stage 62 exe was played at
corkscrew 11674 on 2026-12-26 (Steam Deck, Proton): it stops when she stops, in both directions.
* DLC 2 machine room: Lara turns a corkscrew by climbing along it with the shadow power. When she stops, it stops on the
  Xbox and runs to its end on the PC. The data of the corkscrew are the same.
* Her moves tell the scripts a number. The script of the room turns the corkscrew at 23 and 24 and stops it at any other
  number. A move without a number of its own stands for 0. The title update sends that 0, the PC (like the first Xbox
  version) drops it, so the stop never arrives.
* The game's own code run in an emulator on the DLC 2 player's chart: without the stage the corkscrew goes on turning in 20 of
  the 24 records the two moves can go to, with it in none.

## Three questions about the shadow power (stages 63 `veinreach`, 64 `shadowshot`, 65 `shadowcam`, Dec 2026)
Detail: `docs/ENGINE.md` 12.6, 13.18, 22.3, `docs/EXE_PATCHES.md`, the READMEs in `work/ws/stage_veinreach`, `stage_shadowshot`,
`stage_shadowcam`. Played by LukasKurthRocks on 2026-12-30 (Steam Machine, Proton, stage 62 against stage 65); for 64 and 65 also
the Xbox version with the title update in Xenia. Not tested on Windows yet.
* In a jump to a rock vein she reaches out with her hands. Before, she flew at it feet first: the script that picks the
  animation asks the exe for something to hold on to, and only the title update counts a vein.
* A gun has a second bullet for slow motion. The PC picks it by Lara's adrenaline, the title update by the shadow power when the
  doppelganger is played. With the right bullet the damage is 11 instead of 5, and a thrall shot dead bursts instead of getting up
  again, as on the Xbox.
* The camera has a mode for slow motion with the same difference. It shows when she aims with the power on: close to her (mode
  0x34) as on the Xbox, before far away (mode 1).
* The camera that swings behind her at the shadow strikes X and Y is the same on the Xbox. It was reported as a fault and is none.

## The flickering light in the throne room (stage 66 `lightorder`, Dec 2026)
Detail: `docs/ENGINE.md` 17.6, `docs/EXE_PATCHES.md`, `work/ws/stage_lightorder/README_lightorder.md`. The cause was measured in the
game on 2026-11-09. Played by LukasKurthRocks on 2026-12-30 (Steam Machine, Proton, stage 65 against stage 66). Not tested on Windows yet.
* A PC shader takes three shadow lights, three plain lights and the sun, an Xbox shader seven lights of any kind. Four shadow
  lights reach Natla's chair; the PC leaves one out, and the order of the list, which changes from frame to frame, decides which.
* The stage sorts the list of a model that would lose a light and draws the fourth shadow light without a shadow in a plain
  place that is free. All six lights of the scene then light the chair, as on the Xbox.
* It works in every level. A draw where every light has a place keeps the same bytes; a model that lost a light before can now
  show another choice than before, and the same one in every frame.
* The throne in a held picture, 6 s of video: its brightness jumps in 213 of 359 frame changes with stage 65, in none with stage 66.
  Natla has warm hair and a cool face at the same time, as in the Xbox version.

## Mesh tables of the converter (`tools/mesh_tables_build.py`, #106 step 3, offline, Dec 2026)
Detail: `docs/ENGINE.md` 16.1, `docs/data/mesh_tables.json`.
* `tools/mesh_convert.py` reads `work/render/pc_vdecl_hash.pkl` (vertex format element list -> the PC's 8-byte hash) and
  `work/render/dec3n_lut.pkl` (Xbox DEC3N 10-bit value -> PC UBYTE4N byte). `mesh_tables_build.py build` writes both on
  the player's PC from the PC game alone: 18 vertex formats from bigfile.000 (0 conflicting hashes; the base pairs give
  the same 18), the DEC3N table from `docs/data/mesh_tables.json`; both gated by their recorded md5.
* The DEC3N table is learned from the base pairs (`learn`, needs the Xbox layers): 1 054 pairs, 1 501 Mesh pairs,
  11 650 581 components, 95.92 % on the majority byte, 0 ties; 127 of 1 024 values differ from `trunc(127.5 + s / 4)`.
* DLC Mesh sections converted with these tables against the B289 kit: 330 of 331 byte-equal outside the id words,
  relocations 331 / 331; the one left (`co_lights.drm` Mesh 22614, no batches) differs in 8 header words the kit keeps in
  Xbox order, not in a table byte. Without the tables 307 of 331 differ.

## XMA decoding is not bit-exact across PCs (ffmpeg, #106 step 2, offline, Dec 2026)
* The IMA bytes of the DLC audio (`.mul` audio blocks, Wave sections) are a function of the PCM that ffmpeg's XMA1
  decoder gives, and that PCM is not the same everywhere: on the same three DLC streams (two `zip` radio lines, the
  DLC 1 intro) ffmpeg's SIMD path and `-cpuflags 0` differ in 11 - 23 samples per stream by 1 LSB (Windows, ffmpeg
  9.0.2 gyan.dev); the same ffmpeg commit (BtbN n9.1-34-g0cad0744d7) gives the same PCM on Windows and Linux for the
  two radio lines but other PCM for the intro, with and without `-cpuflags 0`. The baseline audio was encoded on macOS.
* Consequence: no encoder run on the player's PC can promise the baseline md5. Re-running the B138 encoder
  (`work/ws/audio_crackle/imamul.encode_mul`, which wrote the 91 baseline `.mul`) on the Windows PCM changes 1 - 3 of
  2 032 blocks of the two radio lines; the sample in every block header differs where the PCM differs.
* So the converter kit mutes the audio in its patches and the installer checks it like #142: exact bytes outside the
  audio (muted md5) plus the SNR per channel / Wave against the Xbox stream (`tools/audio_fill.py`, DEVELOPMENT step 2).


## The port's shader libraries cannot be rebuilt byte for byte at install time (#106 step 6, offline, Dec 2026)
* In the B306 kit of #149 the literal shader bytes (10.5 MB) are 471 ShaderLib sections with 194 ids, all pixel-shader
  libraries (kind 1) of the port (ids 27xx - 29xx, 3100 / 3101). 3 336 of their entries carry literal bytes; 3 317 of
  them are SM3 bytecode equal to none of the 20 777 shader entries of `patch.000` / `bigfile.000` (the other 19 are PC
  blobs, 296 literal bytes), and only one library has an Xbox library of the same id in its source DRM (the Xbox DRMs
  number their libraries differently). There is no CTAB in them: the literal bytes are instructions (`mov` 86 %
  literal, `mul` 53 %, `add` 46 %, `texld` 39 %, `mad` 27 %, `dcl` 0 %).
* How they were made (`work/ws/b255_nativo/origine_lib.txt`, PIPELINE stage 3): research builders over about 15
  baselines, B80 - B223 (`work/ws/shader4` f10 / f12 light transplant and f13 unlit translation, `build_B87.py`, giro5 /
  giro6, the DLC 2 lit-C rebuild of B147 - B153, the RGB bridge of B158, the slot fill of B223), then the native D3D9
  fixes (B133 `cmp -|c|` / `sincos`, B271 constsplit). The builders read intermediate baselines (B73, B83 ...),
  `work/render` pickles and the draw results of a VM, choose free ids from the state of the tree and keep only what the
  VM accepted. None of that exists on a player's PC, so no library can be replayed exactly.
* What works instead (`scripts/install_dlc.py` `shd`): every Xbox pixel shader of the DRM translated by
  `work/ws/shader4/xenos2sm3.py` with the constants and samplers on their Xbox registers and the boolean constants unset
  / all 0 / all 1 (256 of them: with only 32, the shaders that branch on bool 142 were refused), as a patch source. The
  instruction stream is then close enough for bsdiff to copy most of it; probe of 8 DRMs (5 with port libraries):
  shader literal 698 KB -> 134 KB. Constant registers taken from the PC CTAB names of the same DRM gave less than the
  Xbox registers.

## Install-time sources for the other DRM sections and the port's textures (#106, offline, Dec 2026)
* The general, collision mesh, DTP, script and material sections of the kit, with their relocation tables, are the Xbox
  sections in PC byte order plus the port's word fixes. `convert_generic.convert` with the ids not remapped (32-bit
  words, relocation tables converted exactly) plus the same data with 16-bit words swapped, as a patch source (`swap`),
  turns them into copies and small deltas: probe of 5 DRMs, these types 2.0 MB -> 5.6 KB literal; the non-zero DIFF
  bytes went down too.
* Texture 6610 (DLC 1 cobwebs, 12 DRMs) = `tex_convert.luma_alpha_dxt5(tex_convert.convert(Xbox 6610))`, byte-equal in
  all 12 (`web_cutout.py`; the re-encode now lives in `tex_convert.py`). Texture 6549 of
  `streamgroups/dlc_watertunnel_watertunnel_main` is not in its Xbox DRM; it is the converted 6549 of 14 pack10 DRMs and
  one pack11 DRM, byte-equal. Both are install-time sources (`xtex`).
* Texture 2226 of `doppelganger_casual` / `dlc_doppel_costume_a` (A8R8G8B8 256 x 256, 8 mips) is no texture 2226 of
  any pack: it is the Xbox texture **2079** of `doppelganger.drm` (pack10) and `lara_doppelganger.drm` (pack11) through
  `tex_convert.convert`, byte-equal (all 349 548 bytes); the port renumbered it (the PC base 2226 is another texture,
  DXT5). `xtex` takes an Xbox id (`xsid`) for such textures; the kit builder finds them by the md5 of every converted
  Xbox texture of the packs.

## More install-time sources: text tables, lists, PC donor shaders, mixed swap (#106, offline, Dec 2026)
* **Text tables.** Every string of the port's `local/locals.bin_NNN` that is not the player's PC string of the same id is
  a string of the pack11 table of that language (pack11 = the title update table, all six languages equal), as it is
  or word-wrapped by `tools/locals_wrap_desc.py` (ids 456 / 457, width 50 - 52, with or without rewrap). One exception:
  id 5211 ("The Eitr Stone that Father stored down here might be ahead.", six languages, 60 - 80 bytes each), which a
  later `tools/locals.py rule_dir` step appended; that text is only in pack1 / pack2 (Xbox 1326; pack11 has it empty,
  German / Dutch "KEIN TEXT" / "NO TEXT"), and no converted DLC DRM uses id 5211 (`tools/text_catalog.py`: no proven
  and no candidate use). The installer reads pack1 / pack2 when the player has them (optional); without them it keeps
  the pack11 value (`install_dlc.fallback`, the same as the Xbox with the final DLC). The layout is `locals.py write_pc` (equal strings shared) plus the appended
  strings, so `loc` rebuilds the tables from the player's files and an id / index list.
* **Object and unit lists.** pack11's `tr8\xenon-w\objectlist.txt` / `unitlist.txt` have the size of the port's lists
  and give every DLC line; `objlist.dat` comes from pack11's in 32-bit-swapped form plus small deltas (`xraw`).
* **Rumble library.** The DLC entry of `padshocklib.tfb` (`dlc1_adren_bridge`, used by `dlc_caverns` Script 20914, the
  adrenaline bridge) is only in the Xbox title update `padshocklib.tfb`, not in pack10 / pack11. The installer reads the
  title update when the player has it (optional, `--xbox-tu`); without it the port's own entry is used: a copy of the
  player's PC entry `long_vol3_bridgecollapse` under the DLC name (5 s of pulses 0.05 - 0.25 from 0.9 s, where the
  Xbox entry is 1.5 s of 0.08 - 0.23 from the start). The table stays sorted, so the game's binary search finds every
  name (`padshock_convert.lookup`).
* **Wave sections.** The 11 literal bytes per Wave were the sample name `silence.wav` in the FSB4 sample header. With
  mute version 2 the FSB4 and sample header (bytes 16 - 144) is muted in the patch and written by the installer from
  its own conversion, and `swapmix` gives the 16-byte pre-header (the Xbox one 32-bit swapped) followed by those
  zeros; the header is checked by md5 (it must equal the kit's, as before). Muting the pre-header too was worse: on
  `dlc2_treasure_room_cine` the delta bytes went 43 KB -> 450 KB and the patch 33 KB -> 409 KB (bsdiff lost its
  anchors between the sections).
* **Zero runs.** `bsdiff_refine.py` turned literal stretches into copies by a rolling hash; every all-zero window
  hashes alike and was mapped to the first zero window of the source, often shorter than 64 bytes, so long zero runs
  (the 50 KB of `.mul` tails) stayed literal. All-zero windows now map to the longest zero run of the source.
* **Mixed 16 / 32-bit swap.** Sections that mix 16- and 32-bit fields are close to neither plain swap. A third copy of
  the Xbox sections with every word 32-bit swapped when it reads as a float (exponent 101 - 159), an integer below
  0x10000 or -1, else 16-bit swapped (`swapmix`, with the Xbox DRM header in PC byte order in front) took
  `dlc2_machine_room` from 49.6 KB to 4.7 KB literal; over the kit general 59 KB -> 0.4 KB and headers 24 KB -> 0.1 KB.
* **PC donor shaders.** The port's lit pixel shaders carry the light code transplanted from PC base shaders
  (`work/ws/shader4/f9_transplant.py`, `f12_build_all.py`), register-renamed, so no 64-byte run equals PC content. The
  3 PC pixel shaders (of 5 536 in `patch.000` / `bigfile.000`) that share the most 4-token windows with each port shader
  are a good patch source (`pcshd`): `yeti_thrall_armored_dlc2_` shader literal 62 KB -> 33 KB. In other files the
  donors mislead bsdiff (`dlc2_uo_natlapod` 15 KB -> 29 KB), so the kit builder makes both patches and keeps the one
  with fewer literal bytes.

## What the correction bytes of the kit's patches are (#106, offline, Dec 2026)
* Every one of the 5 120 554 diff bytes that are not zero in the 494 patches traced to its section and field: 2.84 MB
  collision meshes and 0.91 MB block heads of `.mul` streams, then ids, references and Symbols (0.41 MB), byte order of
  DTP / script / material words (0.41 MB), sections the port resized (0.17 MB), DRM headers (0.17 MB), `.mus` / `.sam`
  (0.09 MB). No rounding error and few port fixes: `swapmix` guesses the byte order of a word by its value.
* `swaptyp` (`tools/typed_swap.py`) takes the place of `swapmix`: the same bytes, but collision meshes (section types 0 and
  13, the rule of `tools/map_mesh_fix.py` / `generic_type0.py`), pointers, section ids and unit name streams in their
  exact order. DRM corrections 4 120 376 -> 1 282 484. `dlc_dungeon_map`: 288 506 -> 2.
* `mulconv` for every `.mul` with audio, not only for cutscenes: the installer makes the silent PC container from the
  Xbox stream. 908 046 -> 14, literal bytes 380 -> 0.
* Together: corrections 5 120 554 -> 1 374 630, patches 2.49 -> 1.77 MB. The manifest without indentation: 115 -> 21.6 MB.
  Whole install with that kit: 574 / 574 files byte-equal to the install of the kit before.
* `musconv` (`tools/mus_convert.py`) for the 25 `.mus`: the byte order follows from the layout of the file (ENGINE 18.7); the 14
  words that differ come from the `.mus` of a base game track in the player's `bigfile.000`, the track length from the Xbox
  `.mul`. The 25 `.sam` are the file of that base game track. 92 080 -> 0 correction bytes, no table.
* `fieldtyp` (`tools/field_types.py`) takes the place of `swaptyp`: the byte order of scripts, materials, strings, models, state
  charts and navigation meshes by their layout (ENGINE 2.3).
* `layout` (`tools/pc_layout.py`): the installer lays out the whole finished DRM (order, section table, relocation tables,
  sound sizes, PC copies in their place, numbers a rule gives: ENGINE 2.4). The patch only corrects single values.
* Three optional tables for what the rules do not know, each made from a finished build by a script and without a value of
  the game: `section_orders.json` (kind of byte order per run of words), `section_numbers.json` (Xbox number -> PC number as
  runs), `section_fixes.json` (words the port changed, by place and kind;
  a word that stands elsewhere in the Xbox section only as that place). They belong to one build: those in the
  repository are of `B333_startscene`; `tools/release/section_<name>_build.py` makes them. Without them the rules work alone.
* Measured on the build of the fork (494 files), correction bytes in the patches: 1 374 630 (kit before) -> 1 126 430
  (`musconv`, `fieldtyp`) -> 271 640 with the orders table and `layout` -> 11 891 with all three tables. Same 574 files.

## The port's shader libraries rebuilt from recipes (#106, offline, Dec 2026)
* What a port shader is made of (40 sampled, 18 117 instructions, registers normalised): 47 % instructions of the Xbox
  shader translated by `xenos2sm3`, 44 % PC light code (shadow-map filtering, light loops) transplanted from PC base
  shaders, 9 % neither; with swizzles and write masks compared too, only 18 / 36 % match: most of the difference is
  register binding and the B158 RGB permutation, not logic.
* A recipe per shader (`tools/release/shader_recipe.py`, installer `shdr`) takes every instruction from a pool the
  player's files give - the Xbox pixel shaders of the DRM translated as for `shd`, PC pixel shaders of the player's
  archives (3 + 6 per shader by 4-token windows, plus those that hold an otherwise missing instruction, from an index of
  all 5 536), the shaders rebuilt before it - as it is or with register numbers / swizzles / write masks changed (an xor
  over those bits only); a `def` whose floats are words of the player's Xbox DRM (the material values the builders baked
  in) is read from there. B306: 486 libraries, 3 475 shaders, every library byte-equal (installer code, fresh pools).
* Left stored: 38 instructions (608 bytes) of the native D3D9 fixes (B133 `cmp -|c|` rewritten as a `def` + `cmp` with a
  constant swizzle, `rcp ..._abs`; the rewrite of `tools/win_diag/fix_ps.py` / constsplit): in no translation (today's
  `xenos2sm3` and the oldest in git, 8367da09) and in none of the PC shaders. And 1 222 entry hashes (728 distinct):
  `work/ws/shader4/f4_build.py make_hash` (blake2b, salt) over the bytecode before those fixes, which keep hashes and ids
  ("entry hashes and ids stay unchanged", `fix_ps.py`); 2 253 others are recomputed (the salt is stored). None of the
  stored hashes occurs in an Xbox or PC shader library.
* Vertex shaders (played build of the fork, 33 DRMs): the port translated Xbox vertex shaders the PC game has no twin
  of. The installer translates them itself now (`work/ws/shader4/xenos2sm3_vs.py`, the pixel-shader translator plus
  vertex fetches, exports and named constants): 5 312 translations byte-equal to the port's builder on the same
  translator, no stored vertex-shader instruction left (19 664 bytes before).
* The constant registers of a translated vertex shader come from the player's PC game: over all 15 241 distinct PC
  vertex shaders every constant name has exactly one register, and the game's common shader libraries
  (`pc-w\shaderlib.drm` in `bigfile.000`) name all 11 the DLC shaders ask for.
* No pixel-shader instruction is stored any more (13 696 bytes before: 462 `dp2add` of the transplanted light code, 149
  `cmp`, 48 `mad`, 31 `rcp`, 9 `add`): each of them has a counterpart in the DRM's translated Xbox shaders or in a PC
  pixel shader that differs only in register numbers, the register type (constant / temp / input) or the source modifier
  (`abs`, sign). The matcher offers those now, but only for an instruction nothing closer is found for (`shader_recipe.py`
  `WMASK` after `PMASK`): offered for every instruction, 34 000 more register changes and 0.7 MB more recipe; as a
  fallback 2 500 and none. 77 files made again; the installer is unchanged and rebuilds all of them (494 files verified).
  Left: the 512 bytes of the 64 entry hashes of the upstream knight libraries.
* Cost of the recipes at install time (one process, all 93 files, 191 s): reading the PC shader rows 112 s (704 DRM reads
  of only 34 different PC DRMs), translating the Xbox pixel shaders 66 s and the vertex shaders 9.5 s (half of a
  translation is writing shader text and parsing it again), everything else 3 s.

## Hair lighting: PC vs Xbox (#127, offline + in-game, Dec 2026)
* **Same data:** base hair textures decode equal (normal maps differ only by DXN vs DXT5 storage, correlated), total hair
  triangles / indices are equal, blend state `+0x38` (0 / 4) and shader alpha match. Not texture, geometry, blend or
  alpha.
* **Shader:** base `lara.drm` hair materials PC 2404 / 2406 (shader tuple `(54,55,56,57)`, pass 2 lib 56) vs Xbox 2603 /
  2605 (`(67,68,69,70)`, pass 2 lib 69). PC lib 56 occupied slots (0, 2, 4, 6): `MaterialParams` count 2, 7 `pow_pp` with
  `c101.x` (exponent 1.0), no `log`/`exp`/`crs`, no setup sampler `s1`. Xbox lib 69 occupied slots (0, 1):
  `MaterialParams` count 3, 14 `log2` / 14 `exp2`, setup sampler `s1`, swizzles for the anisotropic hair lobe (tint
  `(0)` reddish brown, RGB order; `.zxy` is only the register order, tangent `(1).x/.y`, normal sign `(1).w`,
  exponent `(2).xx = 50`, highlight strength `(2).y = 0.65`, setup-texture shift factor `(2).z = 0.5`; in the
  translated code `(2).z` scales the `s1.w` sample that offsets the two lobe vectors, `(2).y` scales the final
  specular term and `(1).z` multiplies the diffuse texture). Lib 69 also has a soft diffuse light `(1 + N.L) / 2`
  where lib 56 has `max(N.L, 0)`; that is fixed in the shader, not a `MaterialParams` value. PC params 2 vec4
  `(1,1,-1/+1,0.65),(1,0.5,0,0)`; Xbox 3 vec4 `(0.1098,0.04314,0.04314,1),(0,1,1,-1/+1),(50,0.65,0.5,0)`. All PC base
  outfits/characters scanned use the PC tuple except Amanda (`amanda.drm`, `co_amanda.drm`: PC tuple
  `(500,501,502,503)` / lib 502, params `(1,1,1,0.65)` with `(1,1,0,0)` / `(1,2,0,0)`; Xbox tuple
  `(448,449,450,451)` / lib 450, tint `(0.678,0.678,0.557)`, exponent 60, highlight shift `(2).z = 1 / 2`). A
  scan of 2 046 PC DRM type-9 sections found no hair-like `crs` + `MaterialParams` PC shader in use for hair.
* **VM (offline, caveat):** software emulation of both shaders on the same textures/interpolants gives a small mean
  difference under the sun (about 0.011 RGB) but max pixel difference 0.13-0.18 and 15.5-17.6 % of pixels above 0.02;
  alpha identical. Engine `s11-s15` and setup `s1` are stubbed; synthetic scene. In-game visibility is confirmed by
  the comparison bullet below.
* **DLC:** Xbox pack 10/11 hair materials (`dlc_costume_b/c/e/f/j/o` 2603/2605, `doppelganger` / `lara_doppelganger`
  6731-6733, `co_dlc_lara[_f]` 2603/2605, `doppelganger_casual` 26344/26345, `natla_thrall` 26382-26384 with tint
  `(0.3608,0.3569,0.3294)` and `[1]=(0,1,0.6,1)`) all use lib 69 (slot hashes equal base). Conversion maps lib 69 -> 56,
  replaces base-id materials with PC ones, and applies the learned 3 -> 2 vec4 rule
  `(2, [('x',3),('x',6),('x',7),('x',9),('x',3),('x',10),('x',4),('x',11)])` (learned from all base hair pairs,
  including `co_natla.drm`, which disambiguates `[1].y` from `[1].z`). It keeps `natla_thrall`'s `[1].z = 0.6` as PC
  `[0].y` (`(1,0.6,1,0.65),(1,0.5,0,0)`); lost are the Xbox tint, exponent and setup-texture `s1` shift. No
  DLC-specific extra degradation found.
* **Fix for the DLC files:** step B361_hair (`tools/own_shader_fix.py`, group `hair`) puts lib 69 with its three vec4
  into the light code of the PC (lib 3757) after the conversion: 12 files, 27 material copies, every slot and light equal
  to the Xbox shader. The base game keeps lib 56, so the changed materials have numbers of their own (27001 - 27006).
  The formula of both lights: `docs/ENGINE.md` 17.5. `shader_role_check` reports 69 -> 56 as an error now; it cannot
  pair the six copies in `doppelganger` and `lara_doppelganger`, whose hair mesh has another number on the Xbox.
* **Check:** `work/ws/hair_x360/hair_parity_check.py` (read-only; base + optional DLC via `xbox_dlc_dir` / `--dlc`);
  report `work/ws/hair_x360/REPORT.md`. Gate note: `shader_role_check` on 69 -> 56 measures a mean colour distance of
  0.0017 to 0.0023, above `SAME = 0.001`, so it compares the texture roles; it stays silent because `s1` changes the
  colour by less than `REACH = 0.004` and the distance is below `FAR = 0.05`, and the missing slot [1] is in
  `KNOWN_SLOT` (PC twin has no fade slot either), so it misses the code difference. Steam files scanned offline; GOG
  untested.
* **In game (Dec 25, 2026, reported on #221):** start of Lara's Shadow, doppelganger at the same coordinates, camera
  and FOV: PC RC1, PC with the DLC-only Xbox lib 69 hair shader, and Xbox in Xenia. Hair red/blue in three views:
  PC 1.24 / 1.28 / 1.44, PC + Xbox hair 2.21 / 2.64 / 2.50, Xbox 2.79 / 2.24 / 4.38. The grey PC sheen is gone and
  light bands run across the strands as on the Xbox; the dark area above the hair tie is on both. Caveats: the Xbox frame
  is darker in shadows overall (also on stone), so brightness is not compared; the inside of the hair tie is still
  orange on PC and dark on Xbox. Steam Machine: 60 fps, GPU load within 1 %, no picture faults or crash; DLC 1 outfit
  changes little and a base-game outfit is unchanged. The fix (DLC-only lib 69 shader with 3 vec4, 12 files / 27
  material copies, plus the `shader_role_check` 69 -> 56 error; VM matches Xbox in all 56 comparisons) is reported
  ready by LukasKurthRocks, PR pending; base-game scope (18 files reported) awaits the maintainer decision.
* **Comparison images (Dec 2026, mixed sources):** three base-game pairs assembled by the owner. PC_2 / PC_3 are
  owner in-game Steam captures (exe chain stage 57, per owner; mod state not recorded); PC_1 is an internet image from
  raidingtheglobe.com (watermark); Xbox images are internet reference captures (capture method unknown). Pairs 1 and 2
  have closely matching lighting (skin hue nearly equal); pair 3 lighting differs (cabin wall in shadow on PC, sun on
  Xbox) and is not matched. Xbox hair is warmer / redder in all three: maintainer crown/fringe red/blue PC
  1.36 / 1.41 / 1.36, Xbox 1.89 / 1.77 / 2.30; in pairs 1 and 2 the PC crown/fringe is lighter, not darker.
  Capture setups/resolutions differ (not a same-capture test); no DLC footage in these pairs; no shader causal
  measurement from these images alone (the in-game bullet above gives the same-capture causal comparison).

## Orphaned pre-release CINEMATICS gallery (PC Script 116 / Xbox 106, offline + in game, Dec 2026)
Detail: `docs/ENGINE.md` 7.14; check `work/ws/cinematics_gallery/check.py`; test notes
`work/ws/cinematics_gallery/NOTES.md`.
* **What it is (offline):** PC `generalbank.drm` (patch and bigfile) has an unnamed `uiscreen` Script 116
  (15 functions), and the Xbox retail layers and Title Update have the matching unnamed Script 106
  (13 functions). It builds a `CINEMATICS` screen (text 150) with its own menu list, a `LOCKED` label
  (text 470), preview `uirenderimage` and a warning panel (`pda_bkgd`, text 471: "Playing a video
  requires you to exit the current game..."). It has no `uidialogyesno` member and no reference to
  `unlockablemovie` or `uidialogyesno`.
* **Orphaned in the stock flow (offline):** the only screen-list entry for it is Script 7 member
  `0xb54` (type 116); the stock Script 7 f8 code selects member `0xb58` instead (`0x10000b58` at data
  `+0x1b724`), which is the working TRAILERS & CREDITS screen Script 110. No code word selects
  `0xb54`. The same holds on Xbox: Script 7 has a type-106 member alongside type-110, but its stock
  select word points at type 110 (retail `0x10000af8`, TU `0x10000b8c`) and no word points at type 106.
  Test redirect (one word in Script 7 f8, `0x10000b58` -> `0x10000b54`): the screen opens from the
  Extras entry and lists the beta thumbnails with their live lock state.
* **No playback path (offline + in game):** Script 116 calls `unlockablecinematic` (Script 252) only at
  `+0x54` (unlocked flag), `+0x70` (title) and `+0xa8` (preview). Script 252 has 5 native functions
  (symbols `0xc1f`, `0xc20`, `0xc22`, `0xc23`, `0xc24`) and lacks `0xc21`. The working screen
  Script 110 calls `unlockablemovie` (Script 131) at `+0x54`, `+0x70`, `+0x8c` and `+0xe0`, has a
  `uidialogyesno` (Script 109) member/reference, and Script 131 has 7 functions including `0xc21` at
  `+0x8c`. In game, selecting an entry of the redirected screen shows the warning panel with text 471
  verbatim; dismissing it only hides the panel and starts no video.
* **46 thumbnails (offline + in game):** PC DTP section 36 (21,984 bytes) has 46 unique records, ids
  178..223, names `001_pro_corridor` .. `340_hel_endgame`. Xbox DTP section 37 has the same 46 names
  (21,984 bytes in retail layers, 22,672 in the Title Update). Each PC name maps to
  `pc-w\image\<name>.raw` in `bigfile.000`; all 46 are 570x320 32-bpp `!WAR` images (format 3,
  729,728 bytes) and 46 distinct blobs. The redirected screen shows the beta thumbnails in game.
* **Scope:** this is unfinished pre-release data left in retail/TU generalbank, not a disabled working
  feature. The optional extra `extras/cinematics` (TruCinematics 0.2) adds playback from the gallery; the
  stock game has none.
* **Playback path (extra TruCinematics 0.2, offline + in game, 2026-12-28):** Script 7 f8 word
  `0x10000b58` -> `0x10000b54`; `unlockablecinematic` f0 call `0x79d8f4` records the wrapper index into the
  record table (`0x5d6670`, name `+0x14`); Script 116 f13 starts `0x000000c5` / `0x0f0001a4` and is hidden with
  `0x7b000000`; front-end action 8 with the scene string at `0x855298` loads the entry's scene; stream
  `5b2460(name, 0)` is ready for `5b2520` when stream state is 2, `454490` is true and the audio tracks are
  present (`audio+0x18` count, `audio+0x14` array, track 0 `+0x0c` non-null); the start routine `585ce0` ->
  `585d37` calls `595f70` to build the track players and then checks `tracks[(count - 1) * 0x44 + 0x10]`
  (waiting for that player before `5b2520` deadlocks; activating before the audio data loads makes the engine
  stop the stream itself); the engine clears `globalCine` (`0xe7f1c0`) through `0x57ffe0` at cutscene end and `5df760(2)`
  returns to state 10; blocking the music/ambience stream creators `0x58ac60` / `0x58ad60` during the session
  stops the leftover `l3_bedroom_mus_01` loop. The white Eidos / Crystal Dynamics "Present" loading screen
  on a repeated entry comes from `uigamedata` byte `0xfae8db`: the `l3_main_hall` end-of-prologue script
  sets it before its `l1_seatop` request, our doneType 4 -> 2 redirect skipped that load, and the loading
  screen (generalbank Script 6 f2) consumed the stale flag on the next entry; the plugin now clears it on the
  redirect and on launch. **Scene-state snapshots (0.3, offline + in game 2026-12-29):** normal story play of
  a gallery cinstream is caught at stream create `0x5b2460`; the next frame tick with `globalCine != 0`
  calls `SAVE_SaveGame(0)` (`0x5570f0`), writes the 0x140004-byte snapshot arena to
  `TruCinematics.states\<stream>.sav`, and restores the backed-up live/snapshot arenas so the real checkpoint
  snapshot is untouched. Gallery launch with a sidecar writes it into the snapshot arena, calls
  `SAVE_RestoreGame(1)` (`0x557130`), restores the previous snapshot arena, and starts the scene with the
  save-load path `0x7743c0` (chapter from the restored game block, scene name); the front end runs inside the
  `0x4a12b0` loop, so the snapshot path also sets `0xa039b8` = 1, action byte `0xfae8da` = 4 and temporarily
  stubs `0x4a12b0` (without these the front-end loop never returns to the main loop / action loop). In game:
  entries 01–04 captured in story play; gallery `02` with a snapshot (first a test sidecar from
  `Autosave.TRUSave`, then the story one) loads, plays and returns to the menu twice; `04` restores the
  puzzle lights, outfit and open tomb gate (its snapshot is taken 1.5 s after cutscene end because the gate's
  persistent open state is written by the scene cutscene-end handler, script 3507 f1 setting the unit sticky
  bool and terrain group). In game (Steam, core exe stage 62, test redirect in
  `mods\generalbank.drm`): entries 0 (`001_pro_corridor`), 1 (`010_pro_surprise`), 2 (`030_med_yacht`; the
  `L1_seatop` scene script plays its own 84 s cutscene and the plugin follows it), 3 (`040_med_ruin`) and 38
  (`270_shp_escape`) play and return to the 60 FPS menu. Entry 3 shows the new-game default puzzle lights and
  outfit because the scene is loaded fresh (not from a save). Entry 1 viewed twice in a row after the
  `0xfae8db` clear shows the normal mansion loading background both times (no white Present screen; verified
  in game 2026-12-29; log shows the byte cleared after each cutscene end). Entries 5 and 37 have no cinstream
  files. The radial Extras rewrite (below) runs in memory in game; the base f8 `0x10000b58 -> 0x10000b54`
  rewrite is checked against stock `generalbank.drm` offline, while the in-game runs used the test-redirect
  file (`0x10000b54`). **No gameplay glimpse before the cutscene (0.3 render gate, offline + in game
  2026-12-29):** the scene still
  loads into state 1 so the stream loads/arms normally, but the state 1 frame handler's render/present call
  (`call 0x5da1c0` at `0x5e000e` inside `0x5dffe0`) is hooked: while a gallery launch waits, each frame draws
  a black cover (`0x5cebc0(0)` + `0x5c5a30(1)`) instead. Rendering resumes only when the stream reaches state
  4 and its cutscene object is armed (`cine + 0xdd != 0`, set by `0x454480` from the state 3 stream path), when
  a scene-owned cutscene takes over (`globalCine` differs from the stream's cutscene), or after a 10 s timeout.
  Before this gate entries 02 and 04 showed 1–2 s of controllable gameplay after the loading screen (the
  stream went state 2 -> 4 and armed about 0.8 s after `5b2520`, not immediately); with the gate both went
  from the loading screen (brief black cover, 27 / 28 hidden frames, ~1.1 s) into the cutscene with no
  gameplay visible and returned to the menu; fresh-path entry 11 (`070_med_dive`) showed the same 27-frame
  hide and returned to the menu (log, 2026-12-29).
* **Restored Extras radial slot (0.3, offline + in game, 2026-12-29):** the PC Extras ring has five items in
  positions 8–12 (Environment, Character, Gear, Storyboards, Trailers & Credits); Script 7 f20's Extras branch
  locks position 13 (`m0xa90[12] = 1`) and hides its disc `0x6a8`, and the unused gadgets `0x888` (camera) /
  `0x4ec` (`CINEMATICS`, text 150) sit under the screen root instead of a ring item. The extra patches Script 7
  in memory from the game heap (fake function entries copied from existing 0/1/4-arg functions, retargeted
  call sites `op68 -> op66`; no DRM edits): f8 slot-12 select -> member `0xb54` (Script 116) and slot-13 hit
  area `0x168` (empty branch) -> fake click opening member `0xb58` (Script 110); f20 unlocks position 13 and
  shows disc `0x6a8`; f27/f29 link and position icon `0x888` at slot 12 / timeline `0x974`, `0x894` at slot 13
  / timeline `0x96c`; f43 shows `0x888`/`0x4ec` and moves label `0x4f8` to (4.70, 5.15, 22); f8's three hide
  lists also hide `0x888`/`0x4ec`. The ring menu's hit tests run through the `uimenuitem` child lists, so the
  moved widgets are reparented: `0x888`/`0x4ec` from screen root to item `0x160`, `0x894`/`0x4f8` from item
  `0x160` to item `0x168` (list nodes removed and reinserted; missing nodes are game-heap allocated because the
  engine frees them on teardown — static nodes crashed in the heap free at `0x598520`). In game both buttons
  appear with the disc, labels and hover behaviour aligned, camera opens Script 116 and filmstrip opens Script
  110; entry 0 (`001_pro_corridor`) then played and returned to the menu. The reparenting runs on every Extras
  sub-ring menu instance (ownership-checked, idempotent): returning from a gallery scene rebuilds Script 7 and
  its widgets, and a one-time guard left the new instance with the old misaligned labels/hit areas/disc (seen
  after `030_med_yacht`; fixed 2026-12-29, after which `030_med_yacht` returned to the menu and the reopened
  Extras logged `Extras widget groups moved to positions 12 and 13` again with correct labels/disc/hover).
  **Session save protection (0.3,
  offline + in game, 2026-12-29):** at gallery confirm the plugin backs up the player's live/snapshot save
  arenas and save-arena misc word `0xc59260`, clears the autosave countdown `[0xe7ee5c]` on entry and every
  active frame (checkpoint handler `0x6a1a70` sets it to 5; frame code `0x5d48e8` counts down to `0x789e40` ->
  `Autosave.TRUSave`), and restores the backed-up arenas/misc on cleanup; in game entry 1 (`010_pro_surprise`)
  returned to the menu with `session: player save arenas restored` and `Autosave.TRUSave` unchanged (same MD5
  `61d3672c2576e99c8878cc690b0d8db7` and mtime before/after). **Scene cutscene suppression (0.3, offline + in
  game, 2026-12-29):** some room entry triggers start their own cutscene after the gallery stream is already
  playing (for example `L1_Kraken_Room` script 4563 logs `about to play cinematic 45!` and calls
  `Cinematic_Object.PlayCinematic`). The class is Script 3523 in the room DRM: function f0 at `+0xb4`, prototype
  `+0x2410` vtIndex 57, 41 code words (first words `00000000 09000000 0f000040 65000000 ... 08000000 5d000000
  04000000 46000000 6400000e`), reached through the VM call helper `0x57ad10`. While a gallery session is active
  the plugin recognises that function in `OnCallFunction` and overwrites its first code word with `0x7b000000`
  (return), so the trigger is a no-op and the gallery stream is not stopped; the patched code is level-local and
  discarded with the level. Before the fix entry 4 (`045_med_kraken`) showed the stream go state 4 -> 5 at
  +1.9 s, `scene cutscene active` and `stream slot lost`, then a few seconds of gameplay before the room's own
  cutscene restarted and ran to the menu. With the suppression the same entry logged `scene PlayCinematic
  suppressed - gallery stream keeps playing` at +0.25 s, stayed in stream state 4 until `globalCine=0` (~36 s),
  closed the stream and returned to the menu with no `scene cutscene active` / `stream slot lost`; the save
  protection log and `Autosave.TRUSave` hash/mtime were unchanged. Offline, the same `PlayCinematic` signature
  was checked in all 11 extracted scene DRMs. **Room stream-create block (0.3, offline + in game, 2026-12-29):**
  in `L2_maproom`, `105_tha_powerdown` reached the native cinematic stream starter by another path near the end
  of the gallery stream and tried to create `095_tha_powerup` through `0x5b2460` (caller `0x4a4d49` inside
  `0x4adb50` -> `0x4a4d10`: it reads the room stream name table at `+0x288` and calls stream create, then
  activates the handle). That new stream took over `globalCine` and left the player in gameplay instead of
  returning to the menu. The `0x5b2460` hook now returns 0 for any stream create during an active session unless
  a short `g_allowStreamCreate` flag is set around the plugin's own gallery create. In game
  `105_tha_powerdown` logged three blocked `095_tha_powerup` creates (`caller=0x004a4d49`), stayed in stream
  state 4 until `globalCine=0`, and returned smoothly to the menu; `095_tha_powerup` also played and returned
  normally. (A temporary per-call `VirtualQuery` diagnostic caused severe cutscene stutter and was removed
  before the final run.) **Scene hazards and the `210_mex_belt` black mid-cutscene (0.3, offline + in game,
  2026-12-30):** `190_mex_mayan` plays with only a fresh-load gap in its first shot (bike-ramp/bridge geometry
  streams in after about 1 s), `195_mex_lords`, `230_val_intro` and `275_hel_explosion` play and return to the
  menu. `210_mex_belt` (`l4_pool`) played its first shot and then stayed black while the audio and the 16 s
  stream continued: health stayed 1600 and the LP-damage/instant-death hooks were not hit; the scene's goo
  kill-volume put Lara straight into `DeathState` (class vtable `0x85e0c0`, per-frame handler `0x75aa50`), whose
  update calls the fade slot setter `0x52e8b0(10, 100, 90)` (caller `0x75aee3`; 90 frames) and plays the death
  grunt. The plugin now returns early from the `DeathState` frame handler `0x75aa50`, LP damage `0x6f4f70` and
  instant death `0x6f55a0` while a gallery session is active. In game `210_mex_belt` then played both shots
  (belt grab, fade, second shot) to the menu with no death grunt at the start. **Opening-cell streaming (0.3,
  offline + in game, 2026-12-30):** the `190` opening shot lives in `l4_ballcourt`'s `underground` /
  `center_trail` cell (player position 816.2, 5070.7, -17164.9), while the fresh spawn streams `entrance` /
  `BC_to_entrance` / `trailtube`; the cell streaming call `0x5b8fc0(entry, pos)` selected the late groups. The
  first actor position of each cinstream's first CINE data frame (44 streams, local scene-unit coordinates) is
  tabled in the plugin; before stream creation it is converted with `Level + 0x80` and fed to `0x5b8fc0`
  through a hook for 2.5 s while the player stays at spawn (teleporting the player fixed 190 but triggered
  `210`'s room scripts and left its background unloaded). The override is released once the cutscene moves the
  player more than 1000 units (spawn idle drift is about 107 units). In game `190_mex_mayan` then showed the
  ramp/bridge from the first shot, and `190`, `210`, `230`, `275` all played and returned to the menu.
* **In game (Dec 2026):** Steam PC build `B361_hair` (`f25e1ab3`), core exe stage 62
  (`074981bd0556ba1fc59d1fbfc68cb049`, unchanged), test redirect in `mods\generalbank.drm` only.
