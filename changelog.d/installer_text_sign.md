## Installer - text tables with a button picture - Dec 2026

| Build | Change | Status |
|---|---|---|
| Installer | The recipe for text tables (`loc`) can name a text that is one button picture of the game's font by its character number: `sign` in place of the archive, the number in place of the index. No file of the player has such a text. Without the row `make_build_plan.py` stops at B359_padglyphs, because the table for players without the costume packs would have had the words. Older plans stay as they are | offline: `tools/release/test_loc_recipe.py`; the six tables of B359_padglyphs made from the player's files are the finished ones byte for byte, those of B340_dlc2streams as before |
