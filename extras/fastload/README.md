# TruFastLoad - faster loading

Extra `fastload` (`qol`, off by default) for the base game and for the DLCs. No game file changes.

**State: offline only.** The numbers below come from the exe's own loading code in a test host, not from the running
game. How long a load takes in the game, before and after, is still to be measured (`bench/run_bench.py`).

## Why the game loads slowly

Every loading loop (level load, single files, reload after death) runs

    Sleep(5);  draw and present one loading-screen frame (0x5dddf0);  one file system Update (0x5c1da0)

and one Update moves a state machine by one step: at most one `ReadFile` of 512 KB in flight, and one batch of at most
1 MB of unpacked data, which is handed over by a later Update. So the number of frames sets the loading time and not the
disk: the test sets need 660 to 910 frames for 107 to 159 MB, about 10 MB/s from the disk. The files are opened without
the Windows cache (`FILE_FLAG_NO_BUFFERING`), so a second load is as slow as the first.

Two fixed minimums come on top: the first level load after the start of the game lasts at least 15 s (0x5de211, flag
0x8b40f0) and a reload after death at least 3 s (0x5de6e2). What they are for is not known (hypothesis: a notice on the
loading screen that has to stay readable).

## What the plugin does

| Key | Default | Effect |
|---|---|---|
| `Enabled` | 0 | master switch |
| `NoFramePacing` | 1 | repeats the same Update for up to `FrameMs` between two loading-screen frames, until there is nothing left to load; drops the `Sleep(5)` of these loops |
| `FrameMs` | 33 | time between two loading-screen frames |
| `FastInflate` | 1 | the worker threads unpack with libdeflate 1.27 (MIT, `src/libdeflate`) instead of the zlib in the exe; a block it refuses goes to the game's own code |
| `SkipMinimumWait` | 0 | removes the 15 s and 3 s minimums |
| `AllCores` | 0 | does not tie the main thread to the first CPU core (0x47a0c9) |

Order of the files, hand-over and everything done with the data stay the engine's own, on the same thread. When the queue
is empty the loops run frame by frame as before: the end of a load also waits for work done once per frame.

## Measured offline

`bench/offline_bench.py`: the exe's file system, CDRM layer, worker threads and loading loop 0x5d2870 on the archives of
the base game, with a made-up 60 Hz display. Ryzen 5 4500U, NVMe SSD, Windows 11; median of 5 runs, seconds.

| Set (level unit + map + Lara + 90 objects) | As it is | TruFastLoad | Factor | Files identical |
|---|---|---|---|---|
| `l1_ship_exterior`, 149 MB, 370 MB unpacked | 14.29 (14.22-14.64) | 1.20 (0.82-1.63) | 11.9 | 102 of 102 |
| `l2_junglehub`, 107 MB, 284 MB unpacked | 11.17 (11.06-11.46) | 0.84 (0.61-1.11) | 13.3 | 101 of 101 |
| `l7_arctic_sea`, 159 MB, 371 MB unpacked | 15.15 (15.11-15.41) | 0.78 (0.77-0.85) | 19.4 | 106 of 106 |

"Identical" = same CRC as an independent unpacker (Python zlib). Not in these numbers: what the engine does with the
data (textures, shaders, objects), the real cost of a loading-screen frame, and the real list of files of a level. The
factor in the game will therefore be smaller; how much smaller is what the test in the game has to show.

Also checked offline: every third block sent to the game's own inflate (build with `TRU_TEST_REFUSE`): 101 of 101
identical; one changed byte at a site: the plugin writes nothing; the stage-53 exe loads the same set as well.

## Measuring in the game

`bench/run_bench.py prepare` makes an isolated copy (hard links to the archives, saves redirected, registry writes
dropped), `run` starts it once per configuration and run without input, `report` prints the medians per level load.
`bench/TruLoadBench.asi` is only for that copy.
