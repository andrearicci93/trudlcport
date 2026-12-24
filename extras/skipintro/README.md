# TruSkipIntro (extra `skipintro`, qol, off by default)

Skips the start-up intro movie (`intro.bik`), so the game goes from the legal screens straight to "press start".
Nothing else changes: the menu background movie, the attract movie, movies in levels and the end credits play as
before. Delete `TruSkipIntro.asi` and the game is as before.

## How

The front-end script plays the start-up movie through the script native `PlayMovie` (uigamedata f21 `0x7a0cf0` ->
`0x77bc60`), which calls the blocking video player `0x4a12b0(name, loop)` at `0x77bc7b`. The script learns that a
movie ended only by that call returning; for a Bink file that cannot be opened the player returns 0 at once, and the
front-end state 1 handler (`0x5dae86`) moves on to "press start" by itself. (Static analysis by LukasKurthRocks for
TruQoL 0.1.2.)

The plugin rewrites the rel32 of that one call. While the front-end state `[0xfae8da]` is 0 or 1, the main state
`[0xe7ed60]` is not a level / level load / outfit selection and the front end has not reached state 2 in this run, it
returns as the player does for a missing file (the player's three entry writes, result 0). Every other movie goes on
to `0x4a12b0`.

## Works with TruAspect

TruAspect writes a hook at the player entry `0x4a12b0` (`UltrawideCrop`). TruSkipIntro does **not** compare those
bytes (TruQoL 0.1.8's SkipIntro did, which made the two clash) and calls whatever sits at `0x4a12b0`, so TruAspect's
movie hook still runs for every movie that plays. `tools/extras_check.py` with all extras: no clash.

## Options (`TruSkipIntro.ini`)

| Key | Default | Meaning |
|---|---|---|
| `[SkipIntro] Enabled` | 0 | 1 = skip the start-up intro movie (read once at start) |
| `[SkipIntro] LogLevel` | 1 | 0 = summary only, 1 = one line per skipped movie (`TruSkipIntro.log`) |

## Build

    call extras\build_plugin.cmd skipintro TruSkipIntro

Output in `build\extras\skipintro\` (not tracked).

## Checked offline

- `tools/extras_check.py` on exe chain stage 52 (`c2b13f5f`) with every extra: 6/6 sites match, no overlap or near
  with the core patches, no clash.
- `extras/maptest.c` (stage 52 image mapped into a suspended process, `Enabled=1`): the call at `0x77bc7b` goes to
  the plugin; front-end state 1 / main state 10 -> result 0 and the player's stop / loop / pause bytes written as the
  player does; main state 2 (level load), front-end state 2, and front-end state 1 again after 2 -> passed on to a
  stand-in for TruAspect's hook at `0x4a12b0` (result `0x1234`). In a process without the exe image the plugin
  refuses (`bytes at 0x0077bc60 differ`) and with `Enabled=0` it patches nothing.

## To check in game (not done yet)

Steam, stage 52 core:
1. `Enabled=0`: log `disabled in the ini`, the intro plays.
2. `Enabled=1`: log `on: ...` and `skipped: movie 'intro' (front-end state N, main state M)`; legal screens, then
   "press start" without the intro; the menu background movie runs; New Game / Load work.
3. Same with TruAspect on at 21:9: no `refused` line in either log; a movie in a level still plays cropped.
4. Back to the main menu from a level and wait for the attract movie: it plays.
