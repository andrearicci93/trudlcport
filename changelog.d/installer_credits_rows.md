## Installer: end credits play with ModLoader's `binkw32.dll` (#214) - Dec 2026 (DLC files unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | The end credits showed broken blocks in the game. `scripts/bink_write.py` put several rows of equal block types into one count. The game's own `binkw32.dll` and ffmpeg read that, but the game loads ModLoader's `binkw32.dll`, which holds a newer player with room for one row. Now each row has its own count; the movies are 2 to 3 % larger. Movies made before must be made again: `--redo-credits` | Offline: both whole movies with both dlls, all 24 452 frames equal to ffmpeg's to the last bit, sound tracks whole; the old DLC 2 movie with ModLoader's dll is wrong in all 12 181 frames. Self test with a new check of the rows. Not yet seen in the game |
