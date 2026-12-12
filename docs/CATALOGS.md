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
