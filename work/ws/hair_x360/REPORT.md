# Hair lighting on PC vs Xbox 360 (offline findings and in-game comparison)

The Xbox 360 version gives Lara's hair a distinct anisotropic, tinted specular highlight. On PC the same hair materials use
standard Phong lighting, without the Xbox hair lobe's specular tint, anisotropic exponent or setup-texture highlight shift,
and the DLC conversion pipeline turns the Xbox hair shaders and parameters into that same PC form. This report collects
the offline evidence and the in-game comparison that confirms the visual attribution.

Status:
- **Offline findings, plus comparison images (Dec 2026, mixed sources and limits):** the file-level facts come from
  the retail PC files (Steam build) and the Xbox 360 base game / DLC package data, read with the tools in this
  repository. Three base-game comparison pairs were assembled by the owner: pairs 1 and 2 have closely matching
  lighting (skin hue nearly equal), pair 3 has different lighting (cabin wall in shadow on PC, sun on Xbox) and is
  not matched. PC_2 and PC_3 are owner in-game Steam captures (exe chain stage 57, per owner; mod state not recorded);
  PC_1 is an internet image from raidingtheglobe.com (watermark); the three Xbox images are internet reference
  captures (capture method, resolution and compression unknown). These pairs have no DLC or doppelganger footage and
  are not a same-capture test.
- **In-game comparison (Dec 25, 2026, reported on #221 by LukasKurthRocks):** same-capture PC RC1 vs PC with the
  DLC-only Xbox lib 69 hair shader vs Xbox in Xenia, at the start of Lara's Shadow; see "In-game comparison" below.
  Steam Machine: 60 fps, GPU load within 1 %, no picture faults or crash.
- **Steam: offline checks and in-game comparisons on Steam; GOG: not tested.**
- **Findings-only contribution:** no game file, converter, plugin or exe stage is changed by this contribution. The
  offline check script reads files and writes nothing.

## The result in one paragraph

Lara's hair textures, geometry and blend setup are the same on PC and Xbox. The difference is in the lit pixel shader:
the Xbox hair shader (`lib 69`, or `lib 450` for Amanda) evaluates an anisotropic Kajiya-Kay style lobe with `log2` /
`exp2`, a reddish-brown specular tint, a highlight exponent, a highlight strength and a setup-texture `s1` shift, in an
extra 3-vec4 `MaterialParams` block. The PC hair shader (`lib 56`; `lib 502` for Amanda) has only the stock per-light
Phong `pow_pp`, and its materials carry 2 vec4 parameters. A software emulation of both shaders on the same interpolants
and textures shows a modest mean difference but pixel-level differences on 15-18 % of the hair pixels, concentrated
where the specular lobe is visible. DLC hair uses the same Xbox library 69 and the existing DLC conversion maps it to
PC library 56 with a learned 3 -> 2 vec4 parameter rule; the converted material keeps `natla_thrall`'s `[1].z = 0.6`
(PC `[0].y`), while the Xbox tint, exponent and `s1` shift are not represented in the PC shader.

Evidence levels: material/shader/parameter facts and the rendered magnitude are **offline** (files and software VM);
the visibility of the difference and the DLC-only Xbox hair shader comparison are **in game** (reported by
LukasKurthRocks, #221, Dec 25, 2026); the remaining open checks are listed at the end.

## What is the same (offline)

Checked on base `lara.drm` (PC vs Xbox):
- **Textures:** hair diffuse/opacity textures (PC 306-308 / Xbox 320-322) decode byte-identically; the related textures
  305/337 and 311/325, 312/326 also match. The normal maps (PC 309/323 256x256, 310/324 128x64) differ only by
  DXN vs DXT5 storage; decoded values agree (correlation 0.98 / 0.94, same means and standard deviations).
- **Geometry:** total triangles (37 831) and indices (113 493) are identical; per hair group triangle counts match
  (material 13: 2 521 tris both; material 15: 1 941 tris both). Only batch/group splitting differs.
- **Blend and alpha:** both hair materials have the same blend state on PC and Xbox (`+0x38` = 0 and 4) and the alpha
  output of both shaders matches in the VM to 1e-5. Alpha test threshold / blend table in the PC exe behaves as
  expected for this path.
- **Textures in the shader VM:** all sampling uses the same texture data; no difference comes from the textures.

## The hair material and shader difference (offline)

Base `lara.drm` hair materials:

| | PC | Xbox |
|---|---|---|
| material ids | 2404 / 2406 | 2603 / 2605 |
| shader tuple | (54, 55, 56, 57) | (67, 68, 69, 70) |
| pass-2 shader | lib 56 | lib 69 |
| blend `+0x38` | 0 / 4 | 0 / 4 |
| MaterialParams | 2 vec4 | 3 vec4 |
| values | `(1,1,-1,0.65),(1,0.5,0,0)` and `(1,1,1,0.65),(1,0.5,0,0)` | `(0.1098,0.04314,0.04314,1),(0,1,1,-1),(50,0.65,0.5,0)` and the same with `+1` in `[1].w` |

PC pixel shader lib 56 (occupied slots 0, 2, 4, 6):
- CTAB `MaterialParams` is `(set=2, reg=100, count=2)`.
- Each slot has 7 `pow_pp` instructions, each `pow_pp(..., c101.x)`, exponent `c101.x = 1.0`, and no `log`, `exp` or
  `crs` instruction; sampler `s1` (setup texture) is not sampled. Samplers are `s0, s2, s3, s4` and engine `s11-s15`.
- `c100` = `(irradiance weight, diffuse tint, normal scale, spec/irradiance scale)`, `c101.x` = specular exponent,
  `c101.y = 0.5` is not used in the light lobe.

Xbox pixel shader lib 69 (occupied slots 0, 1):
- CTAB `MaterialParams` is `(set=2, reg=100, count=3)`; it also names `MaterialOpacity` (reg 1), `p_Lights` (reg 140,
  count 87) and the setup sampler `p_default_Setup_#_Texture` on s1.
- Both slots contain 14 `log2` and 14 `exp2` instructions and sample the setup texture `s1`.
- `MaterialParams` swizzles implement the hair lobe: `(0)` reddish-brown specular tint (RGB order: `.x` red, `.y`
  green, `.z` blue; raising `.x` changes only red; `.zxy` is only the order of the registers), `(1).x/.y` tangent
  rotation inputs, `(1).w` sign of the normal (multiplied with all three parts of the normal from the normal map),
  `(1).z` diffuse multiplier, `(2).xx` exponent (50), `(2).y` highlight strength (0.65), `(2).z` highlight shift
  factor (0.5). In the translated code `(2).z` scales the `s1.w` sample that offsets the two lobe vectors, `(2).y`
  scales the final specular term, `(2).x` multiplies the `log2` lobe and `(1).z` multiplies the base diffuse texture
  sample.
- Lib 69 also has a soft diffuse light, `(1 + N.L) / 2`, where lib 56 has `max(N.L, 0)`. That one is fixed in the
  shader and is not one of the `MaterialParams`.
- The lit/Xbox light xref also resolves the hair light slots used by the Xbox code.

Amanda / other outfits:
- All PC base outfits and characters scanned except Amanda (`lara`, `lara_casual`, `lara_bikini`, `lara_jungle_a/b`,
  `lara_snow_light`, `lara_wetsuit_cold`, `co_doppelganger`, `alister`, `co_natla`) use the PC tuple
  `(54,55,56,57)` / pass 2 lib 56 with 2-vec4 params; their Xbox counterparts use `(67,68,69,70)` / lib 69.
  `amanda.drm` and `co_amanda.drm` use PC tuple `(500,501,502,503)` / pass 2 lib 502 with 2-vec4 params
  `(1,1,1,0.65)` and `(1,1,0,0)` / `(1,2,0,0)`, and Xbox tuple `(448,449,450,451)` / lib 450 with 3-vec4 params
  (tint `(0.678,0.678,0.557)`, exponent 60, highlight strength 0.65, highlight shift `(2).z = 1 / 2`). `natla` hair
  variants use tint `(0.3608,0.3569,0.3294,1)`, `[1].z = 0.6`, exponent 50, highlight strength 0.65 and shift
  `(2).z = 0.5` on Xbox; on PC `co_natla.drm` 7133 / 7134 / 7137 keep `[1].z = 0.6` as `[0].y` with lib 56.
- Scan of 2 046 PC DRM type-9 sections: every entry of lib 56 has `MaterialParams` count 2 and only `pow_pp`; 109
  unique shader entries elsewhere use `MaterialParams` >= 8 registers or `log/exp/crs`, but the disassembled candidates
  are generic multi-layer materials, not a PC hair-lobe shader. No PC hair material uses them.

## Software VM comparison (offline, with caveats)

A software emulation of the SM3 and Xbox shader code (`work/ws/shader4/sm3dis.py` plus a private VM harness in the
temporary work area) evaluated the PC and Xbox lights for the hair materials on the same texels, real hair textures and
the same synthetic interpolants/scene:

- **Default scene, sun light:** mean RGB PC `(0.267, 0.591, 0.582)` vs Xbox `(0.263, 0.585, 0.578)` for material
  2404/2603; mean absolute colour difference 0.012, maximum 0.134, 17.6 % of pixels above 0.02. Material 2406/2605:
  mean 0.012, max 0.183, 16.7 % above 0.02.
- **Controlled scene:** sun mean difference 0.011, max 0.094, 16.0 % above 0.02 (2404/2603); 0.011, max 0.096,
  15.5 % (2406/2605). Smaller lobe under a lamp light (mean 0.003).
- **Alpha:** identical to 1e-5 in every case (0.6901 env-default, 0.7075 controlled); perturbing opacity or texture
  alpha scales both identically.
- **Perturbation checks:** changing PC `c100.y` 1 -> 0.5, PC `c101.x` 1 -> 50, Xbox `[2].x` 50 -> 1, Xbox `[0]` tint
  to white, or shift/normal-sign values each changes the relevant light output as expected. The Xbox setup texture `s1` is
  stubbed, so its contribution is not measured; engine texture slots `s11-s15` are stubbed to defaults.
- **Caveat:** this is an offline emulation with synthetic interpolants and a partial environment. It proves the shader
  code difference and shows it can matter at pixel level; it does not prove how visible it is in the game.

## DLC hair (offline)

Xbox DLC hair uses the same library 69 (slot hashes match base `lara.drm` lib 69 exactly):
- Pack 10: `dlc_costume_b/c/e/f/j/o.drm` materials 2603 / 2605; `doppelganger.drm` 6731-6733, both with lib 69.
- Pack 11: `co_dlc_lara.drm`, `co_dlc_lara_f.drm` 2603 / 2605; `lara_doppelganger.drm` 6731-6733;
  `doppelganger_casual.drm` (the archive entry behind the `dlc_doppel_costume_a.drm` name) 26344 / 26345;
  `natla_thrall.drm` 26382-26384 with tint `(0.3608,0.3569,0.3294)`, `[1] = (0,1,0.6,1)` (diffuse multiplier 0.6)
  and the same exponent 50 / highlight strength 0.65 / shift 0.5; all use lib 69.

Current conversion path (`tools/shader_map.py`, `tools/material_dlc.py`, `tools/material_convert.py`):
- Xbox lib 69 is mapped to PC lib 56. Base-id hair materials are replaced by the real PC materials (2603/2605 ->
  2404/2406, 6731-6733 -> 7070-7072).
- New DLC hair materials are converted with lib 56 and the learned parameter rule from all base hair pairs:
  `(2, [('x',3),('x',6),('x',7),('x',9),('x',3),('x',10),('x',4),('x',11)])`, giving PC
  `(1,1,+-1,0.65),(1,0.5,0,0)` and a 16-byte shorter section (3 -> 2 vec4). The two base `lara.drm` pairs alone cannot
  tell `[1].y` from `[1].z` (both 1.0); `co_natla.drm` (`.y = 1.0`, `.z = 0.6`) selects `[1].z`.
- That rule reads `[0].w`, `[1].z`, `[1].w`, `[2].y`, `[0].w`, `[2].z`, `[1].x`, `[2].w`. It ignores the Xbox tint
  `[0].x/.y/.z`, exponent `[2].x` (and the constant `[1].y = 1`). For `natla_thrall` the converted material keeps
  `[1].z = 0.6` as PC `[0].y`, giving `(1,0.6,1,0.65),(1,0.5,0,0)`; the tint `(0.3608,0.3569,0.3294)`, exponent 50
  and the setup-texture `s1` highlight shift are lost with the PC lib 56 shader.

So with the current conversion path DLC hair ends up with the same simplified PC hair lighting as the base game; no
DLC-specific extra degradation was found beyond the Xbox tint, exponent and `s1` shift that the PC lib 56 path already
drops (`natla_thrall`'s 0.6 is kept).

Gate note: `tools/shader_role_check.py` on the hair pair (69 -> 56) measures a mean colour distance of 0.0017 to
0.0023, above `SAME = 0.001`, so it does compare the texture roles. It stays silent because `s1` changes the colour by
less than `REACH = 0.004` (no MASK/UNUSED finding) and the distance is below `FAR = 0.05` (no VALUES warning); the
missing Xbox slot [1] is in `KNOWN_SLOT` (the PC twin has no fade slot either). It therefore does not catch the
anisotropic-vs-Phong code difference.

## In-game comparison (Dec 25, 2026, reported on #221)

LukasKurthRocks compared start of Lara's Shadow, the doppelganger at the same coordinates, camera position, angle and
field of view: PC RC1, PC with the DLC-only Xbox lib 69 hair shader, and Xbox in Xenia.

| Hair red/blue, same box in each frame | PC RC1 | PC + Xbox hair shader | Xbox |
|---|---|---|---|
| From behind and the side | 1.24 | 2.21 | 2.79 |
| From behind | 1.28 | 2.64 | 2.24 |
| From the front and the side | 1.44 | 2.50 | 4.38 |

- With the Xbox hair shader the grey PC sheen is gone and the light bands run across the strands as on the Xbox; the dark
  area above the hair tie is present on both.
- Caveats: the Xbox frame is darker in shadows overall (also on the stone), so overall brightness is not compared;
  the inside of the hair tie is still orange on PC and dark on Xbox.
- Steam Machine checks: 60 fps and GPU load within 1 % before and after, no picture faults or crash; DLC 1 outfit
  changes only a little (red/blue 2.24 -> 2.81 from the front); a base-game outfit is unchanged. The tester's plugins
  were loaded in the PC runs.
- Status of the fix: reported ready as DLC-only (12 files, 27 material copies, Xbox lib 69 shader with all three vec4,
  `shader_role_check.py` reports 69 -> 56 as an error; shader VM matches Xbox in all 56 comparisons). PR pending;
  base-game scope (18 files reported) awaits the maintainer decision.

## Owner comparison images (Dec 2026, mixed sources and limits)

Three base-game prologue pairs assembled by the owner (yacht close-up, yacht front view, cabin / laptop):
- **Sources:** PC_2 and PC_3 are owner in-game Steam captures (exe chain stage 57, per owner; mod state not recorded);
  PC_1 is an internet image from raidingtheglobe.com (visible watermark); all three Xbox images are internet reference
  captures (capture method, resolution and compression unknown).
- **Lighting:** pairs 1 and 2 have closely matching lighting (maintainer measurement: skin hue nearly equal in pairs
  1 and 2); pair 3 has different lighting (cabin wall in shadow on PC, in sun on Xbox) and is not a matched-light
  pair.
- **What they show:** the Xbox hair is warmer / redder in all three pairs. Crown/fringe red/blue measured by the
  maintainer: PC 1.36 / 1.41 / 1.36, Xbox 1.89 / 1.77 / 2.30. In pairs 1 and 2 the PC crown/fringe is lighter, not
  darker, than the Xbox; the PC hair is cooler / less red. Pair 3 lighting differs, so its luminance and tone
  comparison is confounded. Visual inspection alone does not separate tint from specular sheen.
- **Limits:** mixed sources, capture setups, resolutions and compression; not a same-capture test; no DLC or
  doppelganger footage in these pairs; no measurement of shader causation from these images alone. Evidence level:
  PC_2/PC_3 in game (owner), PC_1 and Xbox reference images; qualitatively consistent with the offline warm-tinted lobe
  difference and with the same-capture in-game comparison above.

## Reproduce (offline)

```
python -I work/ws/hair_x360/hair_parity_check.py \
  --pc /path/to/pc/game --xbox-base /path/to/xbox/base [--dlc /path/to/xbox/dlc]
```

Paths come from `tools/settings.py` when the options are omitted; without `xbox_dlc_dir` / `--dlc` the DLC part is
skipped with a note. Output on the current data: 266 checks PASS with base + DLC (65 base-only), exit 0. Sanity checks:
changing one expected parameter makes the check fail (exit 1), a missing DLC path is rejected.

The check script simulates `material_convert` on the Xbox material sections rather than reading an installed `mods/`
tree; the resulting `natla_thrall` params `(1,0.6,1,0.65),(1,0.5,0,0)` match the converted `natla_thrall.drm`
materials 26382-26384 (offline).

## Remaining in-game checks (not run by this contribution)

The DLC 2 doppelganger same-capture trio comparison was reported by LukasKurthRocks (#221, above). Still open:
a same-capture base-game comparison, a DLC 1 costume under the same conditions, sun vs lamp lights, GOG, and the
remaining hair-tie interior colour difference. Proposal, no files changed:
1. Load a base-game scene with strong directional light and rotate the camera around Lara's hair; compare with an
   Xbox 360 capture of the same scene/outfit.
2. Repeat for a DLC 1 costume and the DLC 2 doppelganger; note highlight shape/width, colour tint and response to
   view angle under sun vs lamp light.
3. Check the hair-tie interior difference separately; it is not explained by the hair shader.

## Next steps (not in this contribution)

- Land the reported DLC-only Xbox lib 69 hair shader (3 vec4, 12 files / 27 material copies) and the
  `shader_role_check` 69 -> 56 error fix; PR pending after the translated-materials work.
- Decide base-game scope (18 files reported) and delivery (base DRM override via ModLoader or native/exe shader
  substitution) with the maintainer.
- Run the remaining in-game checks above (base game, DLC 1, sun vs lamp, GOG, hair-tie interior).

## Files

- `work/ws/hair_x360/REPORT.md` (this report).
- `work/ws/hair_x360/hair_parity_check.py` (offline, read-only check).
- `docs/FINDINGS.md` short offline entry.
- `docs/INVESTIGATION.md` section 21 (open in-game confirmation / port options).

## Contributors

Offline investigation with an agent (DeepSeek) on the owner's request, December 2026.
