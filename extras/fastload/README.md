# TruFastLoad - faster loading

Extra `fastload` (`qol`, off by default) for the base game and for the DLCs. No game file changes.

**State: measured in the running game** (isolated copy, no input, one PC), base game and both DLCs. Not yet played through
by a person, and measured on one graphics driver only.

## Measured in the game

`bench/run_bench.py`, seconds from the request of a level to its end, median of 3 runs (min-max). Ryzen 5 4500U with its
Vega graphics (driver 31.0.21924), NVMe SSD, Windows 11. Several levels are loaded one after the other in one process.

| Level | As it is | Plugin, first visit | Plugin, level seen before | Factor |
|---|---|---|---|---|
| `l1_seatop` | 49.70 (49.46-50.52) | 10.68 (10.66-10.69) | 4.27 (4.19-4.29) | 11.6 |
| `l2_junglehub` | 35.58 (35.50-36.06) | 6.78 (6.73-6.85) | 3.28 (3.28-3.29) | 10.8 |
| `l1_ship_exterior` | 54.90 (54.68-55.15) | 3.06 (3.05-3.31) | 4.48 (4.47-4.52) | 12.3 |
| `dlc_dungeon` | 16.75 (16.74-16.75) | 1.64 (1 run) | 1.17 (1.16-1.18) | 14.3 |
| `dlc_water_wheel` | 15.91 (15.90-15.91) | 1.39 (1 run) | 1.12 (1.11-1.13) | 14.2 |
| `dlc2_goo_room` | 15.67 (15.67-15.68) | 1.46 (1 run) | 1.09 (1.08-1.11) | 14.4 |
| `dlc2_machine_room` | 17.36 (17.36-17.36) | 1.44 (1 run) | 1.18 (1.16-1.18) | 14.7 |

These are with `SkipMinimumWait=1`. With the default (0) the first load after the start stays at 15.14 s and a reload at
3.03 s; the other loads are the same (3.14 and 4.45 s for the second and fourth level). The reload took 0.02 s without its
minimum; it was requested by the bench, not by a death in play.

What each part brings (base game): without `ShaderWarmup` the three levels take 45.65 / 26.33 / 45.65 s, so nearly all of
the gain there is the shader warm-up. In the DLC levels the gain is the frame pacing: few of their shaders are warmed.

First 200 frames of a level (3.33 s at 60 Hz without a dropped frame):

| | `l1_seatop` | `l2_junglehub` | `l1_ship_exterior` |
|---|---|---|---|
| As it is | 3.71 | 3.59 | 3.55 |
| Plugin, level seen before | 3.58 | 3.57 | 3.51 |
| Plugin, first visit | 3.54 | 3.78 | **4.42** |

So the first visit to a level can stutter at its start, 0.9 s in all in the worst case seen; the second does not. The DLC
levels lose 0.7 to 3.1 s in their first 200 frames with and without the plugin alike.

**Not measured:** new areas streamed in while walking, a reload after a real death, other graphics cards and drivers. The
warm-up cost is a property of the driver, so the factor will differ elsewhere. The frame rate in play does not change.

**Open: the test copy sometimes hangs in its first seconds** (main thread in `Present`, waiting for the graphics driver),
also without the plugin: 5 of 25 and 1 of 14 starts without it, 1 of 25 and 1 of 14 with it in the same two series, 11 of 41
in the last series with it (0 of 5 without). The cause is not known. `run_bench.py` starts the copy again and says so.

**With other plugins:** TruMotionBlur compares the code of one draw call this plugin used to change; since then that draw is
noted at the call before it. Checked in the isolated copy (`dlc_dungeon`, `dlc2_goo_room`, 1.26 and 1.16 s): TruFastLoad,
TruMotionBlur, TruDoF, TruShadowHD and TruFlashParity all report themselves active in one run. The times in the tables
are from before that change.

## Why the game loads slowly

**1. Shader warm-up.** For every pixel shader of a level the game draws one tiny triangle per combination of its boolean
constants (0x524df0, called at 0x5097e3), one shader per frame, so that the driver has it ready. The driver compiles each
combination separately, about 18 ms each on one thread: 229 shaders and 2382 compilations in `l1_seatop`, 41 of its 50 s.
Of 3157 combinations warmed in two levels, 163 were used by a draw call.

**2. One step per frame.** Every loading loop (level load, single files, reload after death) runs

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
| `ShaderWarmup` | 1 | warms only the combinations the draw calls use, up to 8 shaders per loading-screen frame; they are kept in `TruFastLoad.shaders` next to the plugin (delete it to start again) |
| `SkipMinimumWait` | 0 | removes the 15 s and 3 s minimums |
| `AllCores` | 0 | does not tie the main thread to the first CPU core (0x47a0c9) |

Order of the files, hand-over and everything done with the data stay the engine's own, on the same thread. When the queue
is empty the loops run frame by frame as before: the end of a load also waits for work done once per frame.

## Measured offline (loading code alone)

`bench/offline_bench.py`: the exe's file system, CDRM layer, worker threads and loading loop 0x5d2870 on the archives of
the base game, with a made-up 60 Hz display. Ryzen 5 4500U, NVMe SSD, Windows 11; median of 5 runs, seconds.

| Set (level unit + map + Lara + 90 objects) | As it is | TruFastLoad | Factor | Files identical |
|---|---|---|---|---|
| `l1_ship_exterior`, 149 MB, 370 MB unpacked | 14.29 (14.22-14.64) | 1.20 (0.82-1.63) | 11.9 | 102 of 102 |
| `l2_junglehub`, 107 MB, 284 MB unpacked | 11.17 (11.06-11.46) | 0.84 (0.61-1.11) | 13.3 | 101 of 101 |
| `l7_arctic_sea`, 159 MB, 371 MB unpacked | 15.15 (15.11-15.41) | 0.78 (0.77-0.85) | 19.4 | 106 of 106 |

"Identical" = same CRC as an independent unpacker (Python zlib). Not in these numbers: what the engine does with the
data (textures, shaders, objects), the real cost of a loading-screen frame, and the real list of files of a level. For
those see "Measured in the game".

Also checked offline: every third block sent to the game's own inflate (build with `TRU_TEST_REFUSE`): 101 of 101
identical; one changed byte at a site: the plugin writes nothing; the stage-53 exe loads the same set as well.

## Measuring in the game

`bench/run_bench.py prepare` makes an isolated copy (hard links to the archives, saves redirected, registry writes
dropped), `run` starts it once per configuration and run without input, `report` prints the medians per level load.
A first visit needs `TruFastLoad.shaders` deleted before the run; a level counts as seen before after a longer run (`--hold 900`).
`bench/TruLoadBench.asi` is only for that copy.
