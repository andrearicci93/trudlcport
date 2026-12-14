## Language tracks - Dec 2026 (no build change; #106 step 2, after #140)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/lang_variants_build.py`: the 80 language files `<name>.mul_001 / _002 / _004 / _008 / _016` (EN / FR / DE / IT / ES) of the 7 DLC cinematics, the 5 DLC 1 radio lines and the 4 doppelganger lines, built from the player's Xbox packages (setting `xbox_dlc_dir`) with `mul_convert` / `music_convert` and the encoder of #140, blocks of all files over `--jobs` processes; gate `docs/data/lang_variants_md5.tsv` (md5, else container md5 + SNR under the game decoder model); no `_032` / `_2048`; `check` for a mods tree or the game's mods folder, `records`, `--selftest`. Docs: ENGINE 18.6, FINDINGS, TRU-Knowledge, PIPELINE | Offline: NUMBERS |
