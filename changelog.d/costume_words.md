## Costume packs: a last fix step for the data tables, pack20 for the converter - Dec 2026 (tools; installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Tools | New `tools/base_twin_fix.py` for the six outfits of the Xbox costume packs (`dlc_costume_a`, `_h`, `_k`, `_l`, `_m`, `_p`): compares the words of their data tables with the base game's own Xbox / PC pair of the same table and sets the ones the converter guessed wrong, about 57 000 per file, among them about 500 sound numbers; the record lists of the model header and of its copy get the PC length (D.basetwin). The state chart is not judged | offline: `proof` on the ten Lara files of the base game, 841 065 words, 10 252 leaf words, 108 966 node words, 20 record lists, 0 wrong; the seven Lara files of B361_hair: 0 words found |
| Tools | `tools/convert_dlc.py` finds `dlc_costume_l` / `_m` in `pack20.000`, `tools/verify_ids.py extend` gives the 65 section numbers only that pack has their PC numbers. Nothing changes without the pack | offline |
| Tools | `tools/soundplex_wave_id_fix.py` also checks data tables with a renumbered base id: 17 016 sound leaves of the B361_hair files instead of 1 526, all right, no byte of these files changes | offline |
