# Catalogs

Read-only catalogs built from game data. Each section is self-contained: what the catalog shows, how to build it,
where the output goes and how far its field meanings are proven. The output is derived from game data, so it stays
local (`out/` is git-ignored) and is never committed.

## UI script catalog

`tools/ui_catalog.py` lists, for every screen script in `generalbank.drm`, the widget members (bitmaps, texts,
render images, ...) with picture id, size and position, for the PC base copy and for our patched copy, and shows the
differences between the two. The Xbox copy can be added as evidence for the field layout.

```
python -I tools/ui_catalog.py --pc /path/to/pc --tree work/baseline/<build>/mods [--xbox /path/to/xbox_layers]
python -I tools/ui_catalog.py --selftest --pc /path/to/pc
```

* `--pc`: folder with `patch.000` / `bigfile.000` of the PC install (default `<repo>/pc`); `patch.000` wins.
  English strings come from `pc-w\local\locals.bin` (specMask `0xfffff7e1`).
* `--tree`: our mods tree (default `work/baseline/B290_texcount/mods`); its `local/locals.bin_001` is used for the
  text column when present. `--tree ""` catalogs the base copy only.
* `--xbox`: Xbox base layers (`TitleUpdate.000` wins over `layer1.000` / `layer2.000`), optional, read only.
* Output in `out/catalog/ui/`: `index.html` (one page: sources, field layout with levels, the layout checks,
  base-vs-ours table, one section per screen with a layout sketch and a member table with texture previews; no
  external resources), `ui_catalog_<src>.tsv` (one row per widget member), `ui_screens_<src>.tsv`,
  `ui_fields.tsv`, `ui_diff.tsv` (cause `drm` = generalbank words differ, `locals` = same text id, other string),
  `ui_checks.txt`.

### How widgets are found

* A member's type is the Script named by its DataType union (DataMember +8, a kind-B id relocation of type 8); the
  type's name is the nativeName string of that Script (root +0x10). On PC: `uibitmap` = script 89 (member userType
  320), `uitext` = 92 (301), `uidebugtext` = 91 (331), `uimeter` = 204 (1343), `uidynamicbitmap` = 245 (2703),
  `uirenderimage` = 86 (306). There is no Symbol name table; the member name is shown as its raw Symbol id.
* A screen = a type-8 section with at least one member of these six types. PC base: 52 screens, all derived from
  `uiscreen` (script 93, super chain through root +0x18), 1404 widget members (606 uibitmap, 534 uitext,
  143 uidebugtext, 62 uirenderimage, 58 uimeter, 1 uidynamicbitmap). Xbox TU copy: 37 screens, 871 members.
* The member's init pointer (+16) points at a word that points at the init block; the fields below are offsets
  in that block. Widget arrays (BaseType 6) have no init block and are only counted.

### Init block fields and levels

Levels: **proven** = a relocation or a data check holds on every instance; **inferred** = all checks below agree,
not read from engine code; **unknown** = shown raw.

| Types | Offset | Field | Level | Evidence |
|---|---|---|---|---|
| uibitmap, uitext, uidebugtext, uimeter, uidynamicbitmap (common header) | +0x18 / +0x1c / +0x20 | x, y, z (f32) | inferred | x, y within \|x\| <= 20, \|y\| <= 12 on all 1342 header widgets (Xbox 809); screen titles at y = -7, button prompts ("BACK", "SELECT") at y = 8.5 over a dark band at 8.2, so +y is down; ring labels share y with the ring bitmaps (script 7: PLAY MISSION -5.15, COMMUNITY INFO -3.55, DOWNLOAD CONTENT -1.25); z = layer (22 / 25 / 35 / 90 / 600) |
| common header | +0x24..+0x2c | vec3 | unknown | (0.5, 0.5, 0.5) or a copy of x, y, z; in our mission list it moved together with y |
| common header | +0x34 / +0x38 | width, height (f32, UI units) | inferred | w/h equals the texture's aspect ratio within 15 % on 184 of 206 bitmaps with a texture of at least 32x32 (Xbox 151 / 165); 512x8 / 1024x4 strips are stretched on purpose; one scale for all: median 36 texels per unit (about 720 px over 20 units) |
| common header | +0x40 / +0x44 / +0x48 | rotation x, y, z (degrees) | inferred | only 0 / 90 / 180; the right half of the ring (script 7) has ry = 180, the mirror of the left half |
| common header | +0x4c | colour ARGB | inferred | colour-like values (`ffc0c0c0`, `b2000000` on the dark band) |
| uibitmap | +0x5c | texture section id | proven | every non-zero value (488 / 488, Xbox 324 / 324) carries a kind-A id relocation of type 5 and names a texture section of the same generalbank |
| uitext | +0x5c | locals.bin string index | proven (offline) | 534 / 534 are 0 or a non-empty English string, 279 distinct; the strings fit the screens (script 7 sub-ring: PLAY MISSION / COMMUNITY INFO / DOWNLOAD CONTENT) |
| uidebugtext | +0x5c | pointer to the literal text | proven | internal pointer to a C string on 143 / 143 |
| uimeter, uidynamicbitmap | +0x5c | - | unknown | raw |
| uirenderimage | +0x08 / +0x0c, +0x10 | x, y (screen fraction), depth | inferred | x, y, w, h within 0..1 on 62 / 62; full-screen backgrounds are (0.5, 0.5) with size (1, 1) |
| uirenderimage | +0x14 / +0x18 | width, height (screen fraction) | inferred | as above |
| uirenderimage | +0x20 | colour | inferred | `ffffffff` / `00ffffff` |
| uirenderimage | +0x24 / +0x28 / +0x2c | pointers to C strings | proven | internal pointers; +0x28 holds the image name (`loading_bg_mansion`, `outfit_casual`, `dlc_outfit_costume_a`..`p`) - "image name" is inferred |

All other words (header +0x00..+0x14, +0x30, +0x3c, +0x50..+0x58, the uitext tail +0x60..+0x7c) are listed raw.
Whether x, y is the centre or a corner of the widget is not determined; the sketch draws centred rectangles.

### Checks (sanity of the harness)

`--selftest` (and every run, in `ui_checks.txt`) runs the checks of the table on each source, then the same checks
with every field offset moved by +4 and by -4: all 8 checks pass with the right offsets and all 8 fail with the moved
ones on base, ours and Xbox. It also asserts that script 6 (loading screen) holds the 16 `dlc_outfit_costume_a`..`p`
render images. All of this is offline; nothing here was looked at in game.

### Base vs ours (B290_texcount)

28 field differences, all in three screens: script 104 (mission list) moves the description texts down
(members 22, 24, 26, 28, 30, 32: y -4.75 -> -2.9, the "description above the title" fix) and shows the DLC titles
and descriptions through our merged locals; script 72 members 54-56 point at other text ids (429 / 430 / 431 ->
482 / 127 / 127), members 57-59 show other strings through the locals; script 105 member 5 says "content packs"
instead of "level packs" (locals). The ring menu patch of `tools/menu_dlc_patch.py` (script 7) changes call
operands and a `uilocalstrproperty` member, not widget members, so it does not show here.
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
# Catalogs

Read-only inventories of the DLC data. Their outputs hold game data and stay local (`out/` is ignored by git).

## Text catalog

`tools/text_catalog.py` lists the DLC texts of both DLCs in every language, with the id, a category and every place
a DRM of the mods tree uses the id.

```
python -I tools/text_catalog.py --tree /path/to/mods --pc /path/to/pc \
    [--xbox /path/to/Content/534307EC/00000002] [--locmap /path/to/locmap_xbox_to_pc.json] [--out DIR]
python -I tools/text_catalog.py --selftest
```

* `--tree`: a converted PC mods tree (`local/locals.bin_NNN` and the DRMs). Default: setting `tree_dir`.
* `--manifest`: file -> DLC (`dlc1` / `dlc2` / `shared`) and the Xbox source of each DRM. Default
  `docs/data/B289_uidebug.kit_manifest.json`.
* `--pc`: folder with `patch.000` (else `bigfile.000`), for the PC base text table.
* `--xbox` (optional, setting `xbox_dlc_dir`): the Xbox DLC packages. Adds the `converter` level, the Xbox check of
  each text field and the English text of pack1 / pack2 / pack10 / pack11 for each DLC id.
* `--locmap` (optional): `locmap_xbox_to_pc.json` written by `tools/locals.py build`. Without it the Xbox check
  covers only the DLC ids (Xbox >= 1284 -> PC + 3885), and fields that hold base ids stay `unchecked`.
* Output (default `<out_dir>/catalog/texts`): `texts_<NNN>_<language>.tsv`, `uses.tsv`, `unused.tsv`,
  `languages.tsv`, `summary.txt` and `texts.html` (all languages side by side, with filters for category, DLC,
  use level, origin and a text search). Run time with `--xbox` on a full tree: about 2 minutes.

### Which ids

| origin | rule |
|---|---|
| `xbox-dlc` | id >= base table size and >= 5169: a DLC text the Xbox title update appended (PC = Xbox + 3885, `tools/locals.py build_map`) |
| `xbox-base` | 5136..5168: Xbox base-game texts the PC table lacks (appended by the same build, in Xbox order) |
| `pc-changed` | a PC base id whose text in the tree differs from `patch.000` in at least one language (placeholders replaced by the title-update text) |
| `base` | a PC base id that a DLC DRM (not `shared`) uses at a proven level |

### Columns

* `texts_*.tsv`: `id`, `xbox_id` (DLC ids), `origin`, `dlc` (DLCs of the proven uses; `-` = none found),
  `category`, `category_level`, `category_rule`, `use_level` (best level of its uses), `n_proven`, `n_candidate`,
  `base_text` (`pc-changed` only), `text`. Tabs and line breaks in texts are written as `\t` / `\n`.
* `uses.tsv`: one row per use: `id`, `level`, `dlc`, `file`, `section_type`, `section_id`, `offset`, `how`,
  `xbox_check`, `copy_of` (the Script id also exists in `generalbank.drm`; `identical to generalbank` = the bytes are
  the PC Script, so it was not converted and is not checked), `script_strings` (debug strings of that Script).
* `unused.tsv`: catalog ids without a proven use.

### Where used: levels

| level | what | proof |
|---|---|---|
| `structure` | Script member / argument / local whose type resolves (DataType id reference) to the native Script `uitext` (u32 at +0x5c of the depth-1 init node) or `uilocalstrproperty` (u32 at +0 of the depth-1 init node) | proven by structure. `uilocalstrproperty` +0 is the only Script label the converter's learned table classes as a text id (`id16a:101`, userType 223); `uitext` +0x5c holds the menu texts of generalbank Script 104 (450..463) |
| `xbox-mapped` | the same field in the Xbox source (member lists of both copies agree), mapped Xbox -> PC; listed only where it differs from the PC word | proven by structure on the Xbox side |
| `converter` | Xbox word x (1284..1406) and the PC word x + 3885 at the same offset of the paired section (all section types but animation, texture, wave, shader, mesh) | the converter wrote it through the text map |
| `candidate` | a bare value match in a Script: bytecode push immediate or init word in the catalog range; functions that push more than 64 distinct constants are left out (constant tables: function 6 of Script 74 in the DLC 1 units pushes 461, among them 1284..1406) | **not proof** |

`xbox_check` on `structure` rows: `ok (xbox N)`, `DIFFERS: xbox N maps to PC M` (the PC word is another id),
`unchecked` (base id without `--locmap`). DTP and Data sections are not searched for bare values: on B290 about 27 000 aligned
u16 / u32 words there fall into 5136..5291 by chance.

### Language of each table (inferred from content)

The share of frequent function words of eight languages over all texts of a table; the best one is written to
`languages.tsv` with the runner-up. On B290: `001` English, `002` French, `004` German, `008` Italian, `016` Spanish,
`032` Dutch (shares 0.22..0.35, runner-up <= 0.17). The table header's language field is 0, 1, 3, 2, 4, 5 in that
order (`004` = 3, `008` = 2). Inferred from the content, not from the engine.

### Categories

Rules in this order; the first that applies wins. `evidence` = a proven use (not a `DIFFERS` one) plus the debug
strings of the Script that holds it; `heuristic` = the text alone (English). Anything else is `unknown`.

| rule | category | level | test |
|---|---|---|---|
| `ctx_generalbank_ui` | menu | evidence | a text field of a `generalbank.drm` Script (front end, pause, loading screens) |
| `ctx_hint` | hint | evidence | the Script's strings name `hint_NN` or `TRAINING TEXT` |
| `ctx_message` | message | evidence | the Script's strings mention an error screen, the objective / hint revealed animation, the unlock screen or the countdown timer |
| `ctx_chapter` | other | evidence | the chapter title Script |
| `same_text_as_N` | as id N | heuristic | same English text (white space folded) as an id that already has a category |
| `pat_journal` | diary | heuristic | "journal" in the text |
| `pat_pda_title` | pda | heuristic | `... Hint [n.n]` page titles, OBJECTIVES / CONTROLS / REVEAL headings |
| `pat_pda_controls` | pda | heuristic | numbered control pages (`1. ` + button glyph) |
| `pat_message` | message | heuristic | `Warning:`, `Returning user`, `... REVEALED - Press`, `Press <glyph> to continue` |
| `pat_thought` | hint | heuristic | Lara's quoted thoughts (`"I need/should/must ...`) |
| `pat_tutorial` | hint | heuristic | an instruction with a button glyph |
| `pat_imperative` | hint | heuristic | an imperative sentence (Use / Turn / Enter / Continue / Climb / Destroy / Scale ...) |
| `pat_monologue` | diary | heuristic | >= 100 characters, first person, no glyph, not quoted |

Without `--xbox` the `DIFFERS` uses cannot be told apart, so their Scripts count as evidence for the PC word.

### Result on B290_texcount (offline, with `--xbox` and `--locmap`)

331 ids: 123 `xbox-dlc`, 33 `xbox-base`, 32 `pc-changed`, 143 `base`. Use rows: 2 393 `structure`, 1 077
`xbox-mapped`, 55 `converter`, 15 `candidate`. 202 ids have a proven use, 2 only candidates, 127 none
(`unused.tsv`). Of the 123 DLC ids, 27 have a proven use (DLC 1: 4, DLC 2: 25); the father's journal, the DLC 1 area
names, the DLC 2 PDA hint pages and the monologues have none in any converted DRM (`docs/INVESTIGATION.md` 14).
Categories: menu 156, hint 63, pda 31, diary 14, message 8, other 4, unknown 55 (188 evidence, 88 heuristic).
Xbox check of the `structure` uses: 1 024 `ok`, 1 077 `DIFFERS` (`docs/FINDINGS.md` "DLC text ids").
Self-check: 122 of the 123 DLC ids hold the pack11 English text (the exception, 5211, is empty in pack11).

Harness checks: generalbank Script 104 is found as the user of 450 / 451 / 456 / 457 / 463; a changed French
string in a copy of the tables shows up in `texts_002_french.tsv`; a manifest with two DRMs reduces the uses to
those files; without `--xbox` the `converter` / `xbox-mapped` rows disappear.
