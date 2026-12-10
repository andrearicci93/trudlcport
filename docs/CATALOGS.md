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
