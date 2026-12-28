# TruCinematics (extra `cinematics`, enhancement, off by default)

The PC `generalbank.drm` still contains the orphaned pre-release `CINEMATICS` gallery (Script 116) with 46
beta thumbnails and a warning panel, but no way to open it or play its entries (`docs/FINDINGS.md`, "Orphaned
pre-release CINEMATICS gallery"; `docs/ENGINE.md` 7.14). TruCinematics is an optional player-facing addition:
it opens the gallery from the Extras menu and plays each unlocked entry as its real in-game cutscene stream
(`pc-w\cinstream\<name>.drm` + `.mul`, base game or installed DLC mods) instead of showing the warning. It does
not change the gallery's lock state. Off by default; delete `TruCinematics.asi` and the game is as before.

## What it does

All facts below are **offline** (read from the exe, the scripts or the data), unless marked otherwise; 0.1 has
not been played in game yet.

1. **Opens the gallery without editing `generalbank.drm`.** Stock Script 7 f8 selects member `0xb58` (Script
   110) with the bytecode word `0x10000b58`; the gallery is member `0xb54` (Script 116). On the first call of
   Script 7 f8, the plugin finds that word in the loaded function's code and writes `0x10000b54` in memory. It
   checks the old word first and logs what it did; a DRM that already holds the test redirect (`0x10000b54`) is
   left alone. Script 7 f8 can arrive through the VM call helpers or through the engine's C++ script callback
   helper, so all three script call entry points are hooked.
2. **Captures the selected gallery item.** Script 116 checks the selected item with the native
   `unlockablecinematic` f0 (unlocked flag, handler `0x79da00`). Its first argument is the runtime record
   wrapper; the wrapper's first dword is the index in the `unlockablecinematic` record table (`0x5d6700`,
   count `0x5d66c0`). The plugin hooks the `call 0x778b70` inside that handler (`0x79da04`) and records the
   index; the lock check itself is unchanged.
3. **Plays the stream on confirm.** Script 116 f10 calls its own f13 (vtIndex 38) when an unlocked entry is
   confirmed; stock f13 only shows warning text 471. When f13 is entered, the plugin reads the record's name at
   `record + 0xc` (the same name Script 116 f2 shows as thumbnail image), opens it with the game's own stream
   manager `5b2460(name, 0)` and activates it with `5b2520(handle)`. The game's normal per-frame stream tick
   (`0x47afd0 -> 0x5904d0`) and cinematic draw (`0x5da132 -> 0x454bc0`) do the rest. The plugin then replaces
   the first bytecode word of f13 (`0x000000c5`) with `0x7b000000` (return) after checking the stock words, so
   the dead-end warning is not drawn over the video. If the stream cannot be created the word is left alone and
   the stock warning still appears.

If another unlocked entry is confirmed while a stream is still active, the plugin keeps the current stream and
suppresses the warning; the gallery stays usable after playback ends. The stream manager cleans its slot in
its normal frame housekeeping (`0x5b22a0`).

## Exe sites (all guarded byte for byte before anything is written)

| VA | Bytes | What | Uses |
|---|---|---|---|
| `0x79da04` | `e8 67 b1 fd ff` | call `0x778b70` in `unlockablecinematic` f0 (`0x79da00`) | records selected index, then calls `0x778b70` itself |
| `0x57ad10` | `51 53 55 8d 41 10` | VM script-call helper prologue | inspects every script function call |
| `0x57af00` | `53 55 56 8b d9` | VM leave-loop script-call helper prologue | same |
| `0x57b380` | `55 56 8b 74 24 0c` | C++ to script call helper prologue | same |

In-memory script bytecode is also checked before writing: Script 7 f8 must hold `0x10000b58` (or already
`0x10000b54`), and Script 116 f13 must start with `0x000000c5`, `0x0f0001a4` (or already `0x7b000000`). The
`.asi` refuses to install any hook when `Enabled=0` or when an exe guard differs.

## Ini

| Key | Default | Meaning |
|---|---|---|
| `[Cinematics] Enabled` | 0 | 1 = open the gallery from Extras and play unlocked entries as streams |

The plugin writes `TruCinematics.log` next to the `.asi` (startup, guards, the Script 7 redirect, each launch
with item index/name/stream handle).

## Build

    call extras\build_plugin.cmd cinematics TruCinematics

## Checked offline (0.1)

- `tools/extras_check.py` on the stage-62 core exe (`074981bd`): all 4 sites match, no overlap with the core
  patch catalogue; no clash with the other extras.
- MSVC x86 `/W4 /WX` build clean (`TruCinematics.asi`, 127 KB).
- `test/hook_check.cmd tru.exe` over a mapped `tru.exe` image (no exe code runs): `RESULT PASS` - with
  `Enabled=1` all four sites become `jmp` into the ASI; with `Enabled=0` all four stay unchanged; with one
  guard byte changed the plugin refuses and writes nothing (log: `refused: bytes at ... differ`).
- Static reading of the stock `generalbank.drm` (Script 7 f8 word index 4656 = `0x10000b58`; Script 116 f13
  words `0x000000c5`, `0x0f0001a4`) and of the core exe (stream creation `5b2460` / `5b2520`, record table
  `5d6700`, unlockablecinematic f0 handler) supports the path above.

## Still to check in game (0.1)

1. `Enabled=1`: log shows the four hooks and, on opening Extras -> the CINEMATICS entry, the Script 7 f8 word
   redirect; the gallery opens on stock `generalbank.drm`.
2. Select an unlocked entry: the log names the item and starts `<name>`; the real cutscene stream plays on
   screen without the warning panel; returning to the gallery and selecting another entry starts that stream.
3. Locked entries still show their lock state and start nothing.
