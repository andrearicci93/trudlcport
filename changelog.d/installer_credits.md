## Installer: end credits without RAD Video Tools, on every system - Dec 2026 (DLC files unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | `scripts/bink_write.py` (new): our own Bink 1 writer, Python and numpy. `scripts/credits_convert.py` makes both credits movies with it; every install does this at its end, no option needed (`--no-credits` leaves them out). RAD Video Tools and the 1.5 GB of work files are gone, `--rad` too. Without a `.wmv` the credits of the main game are copied, so that a chapter can be finished. The movies go into the movies folder that is there (`Movies`): on Linux a second one, `movies`, hides the game's own movies | Offline: both movies decoded to the end by the game's own `binkw32.dll`; picture 67 dB, sound 27 dB against the `.wmv`; both in 155 s on a 6-core laptop with the game open. Self test pass. Not yet seen in the game. Steam Machine: whole install 162 s, 35 s of it for both movies; folder name checked with Proton's wine |
