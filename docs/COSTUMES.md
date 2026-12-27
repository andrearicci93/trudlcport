# Xbox 360 costume packs

Three Xbox costume packs exist besides the two story DLCs. None of them is converted in this repository; this page
collects what their data says, for whoever ports them. `tools/costume_cmp.py` compares DLC costume objects with the
Xbox base `lara_*` objects. Levels as in `docs/ENGINE.md`: offline = read from the data / code, in game = seen.

## Which pack is which
* Each pack has 13 records: two costume DRMs (about 31 - 32 MB each), their outfit preview images, the object / unit
  lists and six `locals.bin` (one per language). Content folder `Content/534307EC/00000002/` (offline).

| Pack | Content folder | Costume DRMs | Preview | Official name |
|---|---|---|---|---|
| `pack1.000` | `E5AFB2B959A72C52120D73678AED11BD8752686753` | `dlc_costume_k`, `dlc_costume_p` | red wetsuit / blue wetsuit with shorts | Wetsuit Costume Pack |
| `pack2.000` | `9FDDD06617D1016DE468ACF53AC663E8BA2AD41853` | `dlc_costume_a`, `dlc_costume_h` | classic Lara (teal top, shorts) / olive top + shorts | Classic Costumes |
| `pack20.000` | `AC0089F81B621CD0E0C156B6176EFCC6C844705D53` | `dlc_costume_l`, `dlc_costume_m` | white / grey outfit / black catsuit with blue belt | Designer Costume Pack |

* Names: the outfit name of slot `<x>` is string index 61 + slot in every pack's `locals.bin` (spec 0xfffff7e1, pack20
  version 1407 strings): a = 61 "Classic Lara", h = 68 "Legend Lara", l = 72 "Fashion Winner", m = 73 "People's
  Choice", p = 76 "Blue Wetsuit", k = 71 (string 48 of the same table is "Wetsuit") (offline). On the PC index 61 +
  slot becomes strings 83 - 98; all six names are already in the B138 kit's `locals.bin_001` (offline).
* Previews: `xenon-w\image\dlc_outfit_costume_<x>.raw` ('!WAR' images). The six preview images of the packs are byte
  for byte the ones of pack11, which B138 already ships (offline).

## How the game offers a costume
* The loading-screen script (generalbank script 6, function 26) calls `dlcsystem` f1 for each of `dlc_costume_a.drm`
  .. `dlc_costume_p.drm` and `dlc_doppel_costume_a..d.drm` and adds an outfit menu item only for the files that exist.
  On PC f1 is `0x7973c0` -> `0x776cd0`: build the path, ask the file system (`0x472b50`, method `+8`, "file exists").
  The same 20-call loop is in the retail PC script and in the title update's (offline).
* The level load accepts the chosen costume id only when `<name>.drm` exists (validator `0x5c54e0`). No unlock flag
  for DLC costumes was found: as on the Xbox (a mounted package), the file being there is the licence (offline).
* Objects 20 - 35 = `dlc_costume_a..p` are already in the PC base object list and in the merged list. So a port is
  **data only**: the six `dlc_costume_<x>.drm`; no exe change (offline).
* In game on the Xbox (Xenia): outfits are chosen on the level start screen. In a first playthrough PDA -> Revisit
  Location is greyed out, so the costume menu needs a finished game (Treasure Hunt).

## Not part of a port
| Item | Rule | Why |
|---|---|---|
| `dlc_costume_g.drm`, `dlc_costume_n.drm` | never install | not real costumes: both carry the name of slot o ("Grey Jungle Shorts", strings 67 / 74); g's preview is o's image byte for byte, n's a tinted placeholder. No file = no outfit entry, and the validator refuses the id |
| unit `dlc\dlc_costume_containers\dlc_costumes4` (pack20) | never in `unitlist.txt` / `objlist.dat` | a list-only container (`lara`, `dlc_costume_l`, `dlc_costume_m` + gear) without a DRM in any pack; as unit-list entry 8 it would move the 112 entries after it |
| object ids 26 (`dlc_costume_g`) and 33 (`dlc_costume_n`) | keep in `objectlist.txt` | ids are positions; the PC base list, the Xbox lists and the DRMs refer to objects by id |
| `dlc_doppel_costume_a.drm` | never install (removed in B321_nodoppel) | no Xbox package has it: the port had cloned it from the DLC 2 player `doppelganger_casual`. Seen in game: an outfit without a preview (`image\dlc_outfit_doppel_costume_a.raw` is a 1 472-byte stub in pack10 too) that mixes Lara and the doppelganger and cannot be played properly |
| `image\dlc_outfit_costume_{g,n}.raw` | keep | pack11 ships them; script 6 function 17 loads images only for the slots function 26 added |

`dlc_doppel_costume_a` from the pack20 object list stays object 1031 in the merged list: ids are positions, and no unit
list (`objlist.dat`) names it (offline).

## Converting them: what to expect
* The pack DTPs (type 7) use base ids (k: 1 571 of 1 577 in the id map), but only 218 of about 1 511 (id, size) pairs
  match any Xbox base or DLC record (layer1 / layer2 / title update / pack10 / pack11). Size difference to the same id
  in layer1 `lara` (k): 0 bytes 218, +36 122, +44 86, +448 51, +1 028 46, +48 45, ... The packs were built against a
  generation of the base data that is neither on the disc nor in the title update (offline).
* So a copy of the PC base bytes never applies: about 1 354 - 1 358 DTPs per costume go through the learned type-7
  table (a DLC 1 costume: about 750 PC copies + 790 templates). Per costume 118 places (anim event list words, effect
  node sections) stay where the proven rule and the converter disagree inside renumbered base DTPs; they are the
  crash candidates (offline). In the community fork all six converted cleanly through the stage-1 route
  (0 materials and shaders missing, 0 relocation errors) and the DLC 1 / DLC 2 trees stayed byte-equal with the
  extended tables. In game (2026-12-26, `dlc_caverns`): all six stand in the outfit menu with name and picture and look
  right; moving about, cutscenes and sounds are not checked.
* The fix tools take a data table with a base number for the PC game's own section and leave it alone; in these packs it
  is not. Run `tools/base_twin_fix.py fix` as the last step: every word against the base game's own Xbox / PC pair of the
  same table. After the converter it finds 57 016 to 57 237 words per file: 65 tables of single bytes that were turned as
  u32 (53 500 words), 475 to 535 sound leaves (ENGINE 18.1) and about 2 600 others, and the record lists of the model
  header and of its copy, DTP 848, that still have the Xbox record length (ENGINE 5.3). It does not judge the player's
  state chart (1 252 760 bytes): the base game's has another size (offline).
* `dlc_costume_l` / `_m`: `tools/convert_dlc.py` finds them in `pack20.000`. 65 section numbers are in no other pack;
  `tools/verify_ids.py extend` gives them their PC numbers and leaves existing entries as they are (offline).
* A render-table index built from pack10 / pack11 alone misses 5 - 17 materials per costume (k 13, p 17, a 8, h 5,
  l 12, m 6); index the costume packs after pack10 / pack11 so the existing records keep their order (offline).
* Each costume took 75 - 90 minutes to convert, now about a minute. Nearly all of that time went into one search of
  `tools/dtpid_sweep.py` (`fieldmates`): it looked through the list of the 46 285 pointers of the state chart once per pointer, for
  each of the 93 words in question, and now counts each distance once per section. The files are the same byte for byte (offline).
* The player's state chart (the DTP the object names at `+0`, 1 252 760 bytes, e.g. 20122 in `dlc_costume_a`) is the chart
  of the Xbox base game with names (ENGINE 12.5). After the converter 28 424 of its words are wrong, the same ones in all
  six files (offline). With a wrong chart the game stops with its "fatal error" box when the outfit is put on
  (in game, 2026-12-26, `a` and `k`). `tools/costume_chart_fix.py fix` sets them from the base game's own pair; it can run
  at any point after the converter, also after `tools/engine_walk_check.py --fix` and `tools/wave_swap.py`.

The author's B90 manifest lists `convert_costumes.log` from the test VM's `mods/`: costumes were converted once, but no
script or notes for it are in the repository.
