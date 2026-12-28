# Orphaned pre-release CINEMATICS gallery — test notes

Topic: PC `generalbank.drm` Screen Script 116 / Xbox Script 106 and the 46-entry cinematic DTP.
Status: offline check and one in-game test done (Dec 2026). No playback feature or mod is added.

## Summary

* **Offline (verified):** the screen is an orphaned, unfinished `uiscreen` present in PC base/patch
  `generalbank.drm` and in the Xbox retail layers and Title Update. Stock Script 7 opens the working
  TRAILERS & CREDITS screen (PC 110 / Xbox 102) instead. The orphan has no `uidialogyesno` member
  and no reference to `unlockablemovie`; its `unlockablecinematic` class has no movie-launch native.
  The 46-entry DTP and all 46 PC thumbnails are present and valid.
* **In game (verified):** a one-word test redirect in Script 7 made the Extras entry open Script 116.
  The list displayed the live lock state and beta thumbnails. Selecting an entry showed the warning
  panel with text 471 verbatim; dismissing it only hid the panel and started no video.
* **Not checked / limits:** no other build was played (GOG not checked), the Xbox side was not
  redirected in game, and no playback mod was attempted. The conclusion is that the shipped data
  is an orphaned beta stub, not that a custom playback mod is impossible.

## Tested build

* Steam PC, `B361_hair`, build id `f25e1ab3b5095aced710345638114cd1`.
* Core exe stage 62, `tru.exe` MD5 `074981bd0556ba1fc59d1fbfc68cb049` (unchanged).
* Test redirect only: `mods\generalbank.drm` changed in Script 7 f8 from word `0x10000b58` to
  `0x10000b54` (decoded Script 7 data `+0x1b724`; one byte differs in the decoded DRM).
* The test machine's redirect is still installed in `mods\generalbank.drm`; restore the backed-up
  original before normal play. Do not commit the mod or any game data.

## Offline findings

Run the read-only check:

```text
python -I work/ws/cinematics_gallery/check.py --pc /path/to/PC --xbox-base /path/to/Xbox
```

Omit `--xbox-base` (or leave `xbox_game_dir` unset) to run only the PC checks. Paths can also come
from `trudlc.settings.json` (`game_dir`, `xbox_game_dir`). The check writes nothing.

### PC generalbank (patch.000 / bigfile.000)

* Script 116 is an unnamed `uiscreen` (super `uiscreen` 93), size 15,284 bytes, 15 functions.
* Its widgets include `uitext` id 150 (`CINEMATICS`), `LOCKED` id 470, warning text 471, and
  `uirenderimage` images `locked_concept` and `pda_bkgd`. It has no `uidialogyesno` member.
* Script 7 has member `0xb58` type 110 (the working TRAILERS & CREDITS screen) and member `0xb54`
  type 116 (the orphan). Script 7 f8 has only the select word `0x10000b58`, at data `+0x1b724`;
  `0x10000b54` is absent. Script 7 is the only script holding a type-116 member.
* Script 116 calls `unlockablecinematic` (Script 252) only at `+0x54`, `+0x70`, `+0xa8`. It has no
  reference to `unlockablemovie` (Script 131) or `uidialogyesno` (Script 109).
* Script 252 has 5 native functions: `+0x54` `0xc1f`, `+0x70` `0xc20`, `+0x8c` `0xc22`,
  `+0xa8` `0xc23`, `+0xc4` `0xc24`; movie-launch symbol `0xc21` is absent.
* The working screen Script 110 has a `uidialogyesno` member and calls `unlockablemovie` (Script
  131) at `+0x54`, `+0x70`, `+0x8c`, `+0xe0`, plus `uidialogyesno` at `+0x1c0`. Script 131 has 7
  native functions, including `0xc21` at `+0x8c`:
  `+0x54 c1f`, `+0x70 c20`, `+0x8c c21`, `+0xa8 ad5`, `+0xc4 c22`, `+0xe0 c23`, `+0xfc c24`.
* DTP section 36 (21,984 bytes): root `+0x18` count 46, root `+0x1c` -> record table at `0xf90`;
  records stride `0x1c`; PC ids 178..223; names at record `+0x14`, 46 unique:
  `001_pro_corridor` .. `340_hel_endgame`.
* Every DTP name maps to `pc-w\image\<name>.raw` in `bigfile.000`. All 46 images decode as PC
  `!WAR`: 128-byte header, format 3, 570x320, 32 bpp, pitch 2280, 729,728 bytes; all 46 blobs are
  distinct. Thumbnails were extracted only to a temporary folder outside the repository for the
  investigation and are not committed.

### Xbox retail layers and Title Update

* `layer1.000`, `layer2.000` and `TitleUpdate.000` each contain `xenon-w\generalbank.drm`.
* Script 106 is an unnamed `uiscreen` (super `uiscreen` 93), size 13,700 bytes, 13 functions.
  It has the same widget-type set including `uitext` and `uirenderimage`, and no `uidialogyesno`.
* Script 106 calls `unlockablecinematic` (247) only at `+0x54`, `+0x70`, `+0xa8`; no reference to
  `unlockablemovie` (129) or `uidialogyesno` (121).
* Xbox 247 has 5 native functions: `+0x54` `0xb54`, `+0x70` `0xb55`, `+0x8c` `0xb57`,
  `+0xa8` `0xb58`, `+0xc4` `0xb59` (the PC `0xc21` launch symbol's Xbox counterpart is `0xb56`,
  present only in `unlockablemovie` 129).
* Xbox 129 has 7 native functions: `+0x54` `0xb54`, `+0x70` `0xb55`, `+0x8c` `0xb56`,
  `+0xa8` `0xa10`, `+0xc4` `0xb57`, `+0xe0` `0xb58`, `+0xfc` `0xb59`.
* Working Xbox Script 102 calls `unlockablemovie` (129) at `+0x54`, `+0x70`, `+0x8c`, `+0xe0` and
  `uidialogyesno` (121) at `+0x1c0`.
* Script 7 has a type-106 member and a type-110 member. Retail layers: `0xaf8` (110) and `0xb48`
  (106), with stock select word `0x10000af8` twice and no `0x10000b48`. Title Update: `0xb8c`
  (110) and `0xbdc` (106), with stock select word `0x10000b8c` twice and no `0x10000bdc`.
* DTP section 37 has the same 46 unique names as the PC DTP (`001_pro_corridor` ..
  `340_hel_endgame`); size 22,672 in the Title Update and 21,984 in the retail layers.

## In-game test

* Setup: Steam PC build `B361_hair`, core exe stage 62, base PC files, plus the test redirect in
  `mods\generalbank.drm` (Script 7 f8 member select `0x10000b54` instead of stock `0x10000b58`).
  Stock `tru.exe` untouched.
* Result (Dec 2026): the redirected Extras entry opened the `CINEMATICS` screen; the list showed
  the beta thumbnails and their current lock state. Selecting an entry displayed the warning panel
  matching local text 471 verbatim. Dismissing the panel only closed it; no video started.
* Scope: only the PC test redirect was played. The Xbox data was checked offline only.

## Sanity checks

* With one expected value changed in a copy of `check.py` (`CINEMATIC_WIDTH` 570 -> 569), the
  check fails and exits 1.
* A missing PC or Xbox folder is rejected with exit 1.

## Files

* `docs/FINDINGS.md`: verified summary with evidence levels.
* `docs/ENGINE.md` 7.14: script/native/DTP reference.
* `work/ws/cinematics_gallery/check.py`: read-only offline check.
