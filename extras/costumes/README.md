# TruCostumePacks (extra `costumes`, data only, off by default) - design and status

The Xbox 360 costume packs `pack1.000` (Wetsuit Costume Pack: `dlc_costume_k`, `dlc_costume_p`) and `pack2.000`
(Classic Costumes: `dlc_costume_a`, `dlc_costume_h`), converted on the player's PC from the player's own packs, as the
core does for `pack10` / `pack11`. No game bytes are shipped. `pack20` (`dlc_costume_l` / `m`) is not part of it.
Levels as in `AGENTS.md`: **offline** = read from the data or the code, **in game** = seen, **hypothesis**.

**Status: design + one prototype conversion. Not installable yet, not played.**

## 1. What the packs hold [offline]

Each pack is a cdcEngine bigfile with 13 records (names from `work/generic/dlc_names.txt`, checked against the packs):

| Pack | Records |
|---|---|
| `pack1.000` (62 MB) | `dlc_costume_k.drm` (31.7 MB), `dlc_costume_p.drm` (31.4 MB), `image\dlc_outfit_costume_{k,p}.raw`, `objectlist.txt`, `objlist.dat`, `unitlist.txt`, 6 x `local\locals.bin` |
| `pack2.000` (63 MB) | `dlc_costume_a.drm` (32.2 MB), `dlc_costume_h.drm` (32.3 MB), `image\dlc_outfit_costume_{a,h}.raw`, the same lists, 6 x `locals.bin` |

## 2. What the PC needs to offer them [offline, `docs/COSTUMES.md`]

- **Only the four DRMs.** The loading-screen script (generalbank script 6, function 26) adds an outfit menu item for
  each `dlc_costume_<x>.drm` that exists (`dlcsystem` f1 -> file-exists); the level load accepts the costume id only
  when the file exists (`0x5c54e0`). There is no unlock flag: on the Xbox the mounted package is the licence, here the
  file is.
- Already in the core: objects 20 - 35 (`dlc_costume_a..p`) in the object lists and in the GlobalInfo player list
  (TU ids 8 .. 35 + 857), the outfit names (strings 83 - 98 in `locals.bin`), the 16 preview images
  `image\dlc_outfit_costume_<x>.raw` (the core kit ships all of them, from pack11). So: **no exe change, no list,
  string or image change.**
- **Reached the normal way**: the outfit screen at level start (PDA -> Revisit Location, available once the game is
  finished, as on the Xbox). No cheat and no TruUnlockAll is involved.

## 3. How the core makes the DLC 1 costumes (the bar these four must reach) [offline]

`dlc_costume_b / c / e / f / j / o` (pack10) are the base conversion plus these steps (origin column of the B270
`manifest.tsv`; unchanged since, B271 - B320 touch only `f` in B271):

| Step | What | Applies to a / h / k / p? |
|---|---|---|
| conversion | `tools/convert_dlc.py` (`assemble_dlc` + `dlc_generic`, type-7 route) | yes |
| B41 | MaterialParams role map (`j`) | check per material |
| B43 | real audio instead of silence stubs (`tools/wave_swap.py`) | yes |
| B83 / B133 / B271 | one shader lib per material; native-D3D9 PS fixes (`f`) | check per material |
| B90 | texture 259 appended (L1) | check |
| B175 | u16 A/B arrays of the model DTPs = swap16(Xbox) | yes (same DTP class) |
| B176 | costume override table counter | yes |
| B207 / B211 | 186 + 30 words from the base player chart oracle (Xbox 12647 / PC 850) | yes: every costume carries the full player chart |

Most of these steps were run by scripts under `work/ws` (not in the repository). Porting them as one replayable recipe
is the bulk of the work (section 6).

## 4. Prototype: `dlc_costume_k` [offline]

Gate: `tools/costume_pack_gate.py CAND_DIR REF_DIR` runs the per-file and per-overlay checks of `tools/dlc1_gate.py`
(which cannot run on Windows) on each candidate DRM alone and compares it with reference costumes; a finding kind a
candidate has more often than the worst reference is an EXCESS (exit 1).

Reference = the six DLC 1 costumes of B320 (all six identical in every count):

| Check | b / c / e / f / j / o |
|---|---|
| struct (PC vs Xbox sections) | PC +1 section (texture 259 appended in B90), histogram +1 type-5 |
| engine_walk_check | 34 `idref/nonlocal_5/info` (textures held by other DRMs) |
| dtp_audit, model_point_fix, hinfo_audit, model_validate | 0 |
| dlc_fix_scan | `analog` 1 |
| animinfo_check | 5 `rec` (DTPs 1068 / 2330; the same 5 records in b, j and o, checked) |

Gate controls: `dlc_costume_j` against the six -> PASS, exit 0; `doppelganger_casual` (B320, not a costume) against
`j` -> EXCESS (type histogram, 100 + 120 engine-walk `crash` kinds, animinfo), exit 1. So the gate moves with its input.

`dlc_costume_k` (pack1), `tools/convert_dlc.py` on the laptop (one core, BelowNormal): `dlc_generic.convert_drm` ran
through **all sections without an error** (2 h 7 min CPU), then the run stopped where the PC shader libraries are
added (`assemble_dlc.dlc_shader_src`): `work/render/pc_shader_sections.pkl` is not on this PC, and neither are its
inputs (`dlc_shader_map.json`, `dlc_materials_pc.pkl`, `pairs_render.pkl`, built by `tools/pc_shader_sections.py`),
nor on the LAN build PC. **No converted file exists yet**; the gate has not seen a candidate costume. Next run: on the
machine that holds `work/render` (or after rebuilding those tables), then `costume_pack_gate.py`.

## 5. Install design (proposal)

Same mechanism as the core kit (`scripts/install_dlc.py`, format 3): for each costume the owner's release asset holds a
binary patch from the player's own pack DRM (decompressed, textures converted locally by `tex_convert.py`, meshes /
animations by the repository converters, as the `tex` / `conv` parts of the core) to the final PC file, with the MD5 of
every source and result.

- Installer switch `--extra costumes` (off by default). Without it nothing changes.
- With it: `pack1.000` / `pack2.000` are searched under `--dlc` like `pack10` / `pack11`. A pack that is not found
  skips its two outfits with a message; the core install is not affected.
- The four files go to `mods/` and into the install record, so `--restore` / `--verify` treat them like core files and
  removing the extra means deleting them (the menu then no longer lists the outfits).
- Kit manifest: the four entries carry `"extra": "costumes"` and `"src": "pack1.000"` / `"pack2.000"`; the installer
  builds them only when the extra is on. Proposed `extra.json` field `inputs` (packs, content folders, DRM names).
- Gate before a release: `tools/costume_pack_gate.py` (section 4) PASS against the six DLC 1 costumes, plus the
  overlay gates of the chain on core + extra.

## 6. Plan

0. Make `work/render` (PC shader tables) available on a build machine; convert `k` to the end (about 2 h CPU on
   the laptop).
1. Replay the DLC 1 costume steps of section 3 as repository tools on `k` until `costume_pack_gate.py` passes; then
   `p`, `a`, `h` (about 2 h CPU each on the laptop, 75 - 90 min on the Mac).
2. Audio: `wave_swap.py` with the pack as Xbox source.
3. Build the kit entries; installer switch; DLC 1 and DLC 2 overlays checked with the four files present (same ids,
   same libs: `gate_stesso_id`, `idref_selfcont`).
4. In game (maintainer): see below.

## 7. To check in game (not done)

Steam, core B320 (or later) + the four files: finished save -> PDA -> Revisit Location -> a DLC 1 and a base level:
the outfit list shows Classic Lara / Legend Lara / Wetsuit / Blue Wetsuit next to the DLC 1 outfits; each loads, Lara
moves, climbs, swims (wetsuits), uses weapons, dies and reloads; the outfit stays after a level change. DLC 2 is not
affected (the doppelganger has its own costume).
