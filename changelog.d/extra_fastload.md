## Extra `fastload` 0.2 - Dec 2026 (plugin, off by default)

| Build | Change | Status |
|---|---|---|
| extra `fastload` (TruFastLoad 0.2) | the driver prepares only the shader combinations the game draws with (about 5 % of them); loading loops no longer wait for one display frame per 512 KB read or 1 MB unpacked; libdeflate for the zlib blocks; optional: no 15 s / 3 s minimum, main thread on every core | in game (isolated copy without input, one PC, 3 runs, no minimum, level seen before): 3 base-game levels 49.7 / 35.6 / 54.9 s -> 4.3 / 3.3 / 4.5 s, 4 DLC levels 15.7 to 17.4 s -> 1.1 to 1.2 s; the first visit takes up to 10.7 s and can stutter at its start; offline: 309 of 309 files identical; not yet played through |
