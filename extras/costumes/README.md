# TruCostumePacks (extra `costumes`, data only, off by default) - design and status

The Xbox 360 costume packs `pack1.000` (Wetsuit Costume Pack: `dlc_costume_k`, `dlc_costume_p`) and `pack2.000`
(Classic Costumes: `dlc_costume_a`, `dlc_costume_h`), converted on the player's PC from the player's own packs, as the
core does for `pack10` / `pack11`. No game bytes are shipped. `pack20` (`dlc_costume_l` / `m`) is not part of it.
Levels as in `AGENTS.md`: **offline** = read from the data or the code, **in game** = seen, **hypothesis**.

**Status: the four outfits convert and pass the offline gate (section 4). Not installable yet (no kit entries, no
installer switch), not played.**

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

Most of these steps were run by scripts under `work/ws` (not in the repository). `tools/costume_fixes.py` now replays
them as rules (section 4).

## 4. Conversion recipe and results [offline, Mac M5, 2026-12-14]

Recipe (each step a repository tool; the commands are in section 6):

1. `tools/render_tables_build.py` - rebuilds `work/render/` (materials, shader libs, mesh / terrain tables). Three of
   its tables had no generator ("Finding 28"); a second run gives the same 14 files byte for byte.
2. `tools/convert_dlc.py OUT dlc_costume_<x>.drm` - 13 - 20 min per pack costume, about 20 s per DLC 1 costume.
3. `tools/costume_fixes.py fix` - the structural fixes the core made to the DLC 1 costumes, as rules (B175 u16model,
   B176 override, the player chart's state records, B90 texture 259, and the dtp_audit FP / IDR words).
4. `tools/engine_walk_check.py --dir D --fix OUT` - anim event lists and animinfo counts (its fixers, proved on the
   base pairs: 0 PC words changed).
5. `tools/costume_fixes.py fix` again (nothing left to fix on all four) and `tools/wave_swap.py` (real audio).
6. `tools/costume_pack_gate.py CAND ref6 --tree B320/mods`.

**Oracle (proof that the recipe reproduces the core).** The six DLC 1 costumes put through the same recipe equal the
core's files (baseline B320) in every section - textures (incl. the appended 259), audio, materials, shader libs,
meshes, DTPs - except:

| Costume | Differences to B320 | Core step not in the recipe |
|---|---|---|
| b, c, e, o | 1 word of the player chart DTP (`+0x7584c`) | B211, oracle 12647 / 850 with shifted blocks |
| f | the same word, 1 material (2 words), 2 / 3 shader libs | B83 / B133 / B271 shader fixes |
| j | the same word, 1 material (9 words) | B41 MaterialParams |

The recipe needs none of these for the pack costumes: their materials that share an id with the core are byte-equal
to it (`sameid`), and their chart is not a PC template (see "Not covered").

**Gate** (`costume_pack_gate.py`, reference = the six DLC 1 costumes of B320, all six identical in every count: 34
`nonlocal_5` info, `analog` 1, 5 animinfo `rec`, 0 elsewhere; `--tree` = same id -> same bytes over all of B320):

| Costume | Gate | Sections (PC / Xbox) | Notes |
|---|---|---|---|
| `dlc_costume_k` (pack1) | PASS | 4264 / 4264 | new ids: 5 libs, 13 materials |
| `dlc_costume_p` (pack1) | PASS | 4221 / 4221 | new ids: 9 libs, 17 materials |
| `dlc_costume_a` (pack2) | PASS | 4168 / 4168 | new ids: 1 lib, 8 materials |
| `dlc_costume_h` (pack2) | PASS | 4191 / 4192 | texture 259 appended; 2 shader libs fewer (two Xbox libs map to PC libs the DRM already has); new ids: 1 lib, 5 materials |

All four: engine_walk 34 `nonlocal_5` info (as the reference), dtp_audit 0, model_point_fix 0, hinfo 0, animinfo 5
`rec` (the reference's DTP 1068 records), model_validate 0, sameid 0. The new-material counts are the ones
`docs/COSTUMES.md` predicted for an index without the costume packs (k 13, p 17, a 8, h 5); `work/idx_dlc.json` lists
pack1 / pack2 after pack10 / pack11, so the core's records keep their order. The DLC 1 costumes through the same gate
(as reconverted, without the core's later material fixes): b, c, e, o PASS; f, j EXCESS `sameid` (the B41 / B83
materials) - as expected.

Controls: `dlc_costume_j` vs the six -> PASS; `doppelganger_casual` -> EXCESS (exit 1); `dlc_costume_j` without the
core's B41 material fix -> EXCESS `sameid:different_bytes_10` (exit 1). The gate moves with its input.

What the fixes found in the pack costumes (k / p / a / h):

| Step | k | p | a | h |
|---|---|---|---|---|
| u16model (u16 pairs) | 10 | 0 | 1212 | 1266 |
| statechart (state record headers + transition lists, the chart DTP of 1 252 760 bytes) | 9162 | 9162 | 9162 | 9162 |
| dtp_audit FP words / IDR ids | 667 / 111 | 605 / 127 | 582 / 158 | 582 / 158 |
| evlist / animinfo (engine_walk_check fix) | 37 / 15 | 37 / 15 | 37 / 15 | 37 / 15 |
| texture 259 appended | - | - | - | yes |
| audio waves replaced | 556 | 496 | 493 | 493 |

Before the fixes `k` failed the gate (37 + 1 engine-walk `crash` findings, 667 FP + 111 IDR, chart: 1404 of 1418 state
records wrong); `docs/COSTUMES.md` expected about 118 crash candidates per pack costume.

**Not covered (open):**
- The player chart of the pack costumes (DTP 1 252 760 bytes, 1418 state records = base 12647) has no base pair of the
  same size, so `dtp_audit` has no rule for its other words: only the state records are checked. On the DLC 1
  costumes the core changed exactly one chart word by its 12647 / 850 oracle (B211); that oracle was not run on the
  pack charts [hypothesis: words outside the state records may still be in the wrong byte order].
- The core's shader fixes (B83 one lib per material, B133 / B271 native D3D9) were made on port-translated shaders;
  the pack costumes use PC shader libs only (`pc_shader_sections`, new ids: k 5, p 9, a 1, h 1) [hypothesis: nothing
  to fix; to confirm on the native D3D9 path].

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

## 6. Commands (repository root, `main`; paths as in `tools/pairs.py` / `tools/convert_dlc.py`)

    python -I tools/render_tables_build.py                              # once: work/render/
    python -I tools/convert_dlc.py OUT dlc_costume_k.drm                # also p, a, h
    python -I tools/costume_fixes.py fix OUT/dlc_costume_k.drm S1/dlc_costume_k.drm
    python -I tools/engine_walk_check.py --dir S1 --fix S2              # writes S2/dir/<file> when it fixes something
    python -I tools/costume_fixes.py fix S2/dir/dlc_costume_k.drm S3/dlc_costume_k.drm --name dlc_costume_k.drm
    python -I tools/wave_swap.py S3 FINAL dlc_costume_k.drm
    python -I tools/costume_pack_gate.py FINAL REF6 --tree <core mods>  # REF6 = the six DLC 1 costumes of the core

Next: kit entries and installer switch (section 5); the open points of section 4; in game (section 7).

## 7. To check in game (not done)

Steam, core B320 (or later) + the four files: finished save -> PDA -> Revisit Location -> a DLC 1 and a base level:
the outfit list shows Classic Lara / Legend Lara / Wetsuit / Blue Wetsuit next to the DLC 1 outfits; each loads, Lara
moves, climbs, swims (wetsuits), uses weapons, dies and reloads; the outfit stays after a level change. DLC 2 is not
affected (the doppelganger has its own costume).
