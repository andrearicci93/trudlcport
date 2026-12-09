# Catalogs

Offline lookup tables built from your own game data. The outputs go to `out/catalog/` (git-ignored): they are derived
from game data and must never be committed.

## Texture catalog (`tools/tex_catalog.py`)

One catalog per scope, one combined page:

| Scope | Input |
|---|---|
| `base` | PC archives `pc/bigfile.000` (+ `.001`-`.003`) and `pc/patch.000`; `patch.000` wins over the bigfile for the same name. Every `.drm` (CDRM-wrapped too) and every loose `!WAR` `.raw` image of the PC name list. `generalbank.drm` is one of them (filter button on the page) |
| `shared` | files of the converted `mods/` tree whose kit manifest entry has `"dlc": "shared"` (`generalbank.drm`, `co_monitor_frame.drm`, `globalsoundinfo.drm`, `l3_main_bedroom.drm`, `pr_handgunbullet.drm`) |
| `dlc1` / `dlc2` | files of the converted tree with `"dlc": "dlc1"` / `"dlc2"` |

Shared files are a scope of their own (not copied into `dlc1` and `dlc2`); DLC references fall back to `shared`, then `base`.

```
python -I tools/tex_catalog.py --selftest
python -I tools/tex_catalog.py [--scopes base,shared,dlc1,dlc2] [--pc DIR] [--tree DIR] [--manifest JSON] \
                               [--names TXT] [--out DIR] [--size 64] [--jobs N] [--limit N]
```

Defaults are repository-relative: `--pc pc`, `--tree work/baseline/B290_texcount/mods`,
`--manifest docs/data/B289_uidebug.kit_manifest.json`, `--names ref/yura-release/FileLists/Tomb Raider Underworld (PC).txt`,
`--out out/catalog/textures`. Inputs are only read. The full run (about 1 400 files) takes a few minutes with 5 workers.

Outputs: `textures_<scope>.tsv`, `unresolved_<scope>.tsv`, `previews/<md5[:2]>/<md5>.png` (one per distinct
texture data), `index.html` (open it from the folder; no network needed: sortable, filterable table with thumbnails,
views "textures", "ring candidates" and "unresolved ids"), `errors.tsv` only when a file could not be read.

### Columns (`textures_<scope>.tsv`)

| Column | Meaning |
|---|---|
| `kind` | `drm` = texture section (type 5) of a DRM, `raw` = loose `!WAR` image |
| `id`, `id_hex` | section id (empty for `.raw`) |
| `name` | `.raw`: the file name. DRM texture: the first DRM that carries it (sections have no names) |
| `owners`, `n_owners` | the DRMs that carry the same id with the same data (`generalbank.drm` first, then sorted; first 6, then `...`) and their count |
| `id_variants` | how many different data (md5) the scope has for this id; > 1 = the same id differs between DRMs |
| `w`, `h`, `mips` | size of the base level, mip levels beyond the base |
| `format` | `DXT1`, `DXT3`, `DXT5`, `ARGB` (A8R8G8B8), `RAW-ARGB` for `.raw`; `+cube` = cubemap (flag `0x8000`); `?...` = not a PCD9 texture |
| `alpha`, `alpha_min` | see the alpha rule below; `alpha_min` = smallest decoded alpha |
| `bytes`, `md5` | size and md5 of the section data (24-byte PCD9 header + texels) or of the `.raw` file: the same md5 in two places is the same texture |
| `in_base` | scopes other than `base`: `same` = the base has this id (`.raw`: this name) with the same md5, `differs` = with other data, `no` = not in the base |
| `lum`, `acov` | mean luminance (0-255) and mean alpha (0-1) of the preview |
| `hint` | `normal?` when every preview pixel has G >= 250 and B <= 6 (a converted DXN normal map: R = X, alpha = Y) |
| `ring`, `ring_r`, `ring_w` | ring score (0-1), ring radius and width, see below |
| `preview` | PNG path relative to the output folder |

**Row key**: scope + id + md5. The same texture copied into many DRMs is one row; the same id with different data gives one row per variant.

**Alpha rule**: decided on the whole base level (all six faces of a cubemap) from the decoded alpha. DXT1: `yes` when
a block in 3-colour mode (c0 <= c1) uses index 3 (transparent black). DXT3, DXT5, ARGB, `.raw`: `yes` when any
decoded alpha is below 255. Converted normal maps (`hint = normal?`) report `yes` because their alpha is the Y channel.

**Ring score** (to find a soft white ring): the preview is resized to 32x32 and the signal is
`alpha/255 * luminance/255` (bright and opaque). Radial profile around the centre (r = 1 at half the side, bins 0.1
wide); `peak` = brightest bin with 0.2 <= r < 0.95, `centre` = mean at r < 0.15, `edge` = mean at r >= 0.98.
`ring = min(peak - centre, peak - edge) * symmetry * whiteness`, where symmetry compares 8 angular sectors of the
peak band and whiteness is min(R, G, B) of the alpha-weighted mean colour there. `ring_w` = profile width above half
height (large = soft). The page view "ring candidates" sorts by `ring` and leaves out `normal?` rows.

### Unresolved ids (`unresolved_<scope>.tsv`)

Every u32 behind a relocation of kind A (`idref_a`) or a resource reference (`idref`) with section type 5 (texture)
in any section of the scope's DRMs (`tools/drm_reloc.py`) whose value is not the id of a texture section of the same
scope. Columns: referencing `drm`, `sec_index`, `sec_type`, `sec_id`, `offset`, `ref` (`A` / `res`), `missing_id`,
`resolves_in`: for `dlc1` / `dlc2` `shared`, `base` or `none`; for `shared` `base` or `none`; for `base` `none`.
The summary table on the page counts the references that resolve inside the scope too.

### Limits

- DRM texture sections have no names: the catalog can only name the DRMs that carry them.
- The previews are small (64 px by default) and show the texels as stored (no material, no tint, no blending mode);
  normal maps look odd.
- The ring score is a heuristic for sorting, not a classifier: look at the candidates.
- `base` takes one record per DRM name (spec `0xffffffff`, else the first); `.raw` images with language variants
  get one row per variant (`[spec ...]` in the name). Files without a name in the PC name list are skipped.
- A reference resolving by id does not prove the engine has that DRM loaded at that moment.
