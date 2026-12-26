# Stage 60 `startguard`: no sound instead of a crash at the start (B356, number provisional)

Input stage 59 `shadowbar` `628efba8`, output `9d12a21dca2d0637cf2832ad54c4e3e6`. 87 bytes change. This exe was played on
2026-12-26 (Proton): main menu, DLC 2, DLC 1 and the main game, with sound and with a forced sound error. No dump of the crash
that is left is known: it was found in the code and emulated.

## Fault

The sound start `0x586db0` runs once, before the first picture. It calls FMOD System::init (`0x586f72`) and looks at one error
only, 0x38: then stereo and a second try (`0x586f9c`). With any other error the game goes on as if the sound system were there.

| When init fails | What FMOD leaves | Crash | Guard |
|---|---|---|---|
| the device cannot be opened | the output object stays, no master group | `0x7b92fb`, `0x7c4984` (both known from dumps) | stage 2 `fmodinit`, stage 17 `fmodempty` |
| the device opens but does not start, or FMOD's mixer thread cannot be made | FMOD cleans up (`0x7c1865` -> `0x7c1360` -> `0x7c0f18`): no output object (system +0x4d0 = 0) | `0x7bdfe0`: a channel group with the name "music" writes to +0x34 of the output object. The game makes this group at every start. `0x7c4be4`: the release of any group reads the same field | none before this stage |

Without any sound device nothing goes wrong: the game asks for the number of devices and takes FMOD's NoSound output (`0x586ea1`).

## Change

| Address | Before | After |
|---|---|---|
| `0x586fa1` (6 bytes), behind the last init | `mov ecx, [0xcc9f80]` | `call 0x1244500; nop` |
| `0x7bdfda` (9 bytes), createChannelGroup | `mov eax, [ebx+0x4d0]; mov [eax+0x34], esi` | `call 0x124452f`; 4 x `nop` |
| `0x7c4bde` (9 bytes), release of a group | `mov eax, [eax+0x4d0]; cmp esi, [eax+0x34]` | `call 0x124453d`; 4 x `nop` |
| `0x1244500` (47 bytes, `.tuclb`) | free | error of init: setOutput(NoSound), init again with the game's arguments; then the replaced instruction |
| `0x124452f` (14 bytes) | free | the store only with an output object |
| `0x124453d` (17 bytes) | free | the comparison only with an output object, else "not equal" |

- With a sound system that starts, the first site adds one test, the other two do what they did.
- The game then runs without sound until the next start. A device that comes back is not picked up.
- The two tests behind it matter only when the silent output fails too.
- No mask bit, like the stages 2 and 17.

## Gates

- `check_startguard.py IN59.exe NEW.exe NEW.json`: 45 / 45.
- `emu_startguard.py IN59.exe NEW.exe`: 39 / 39. The exe's own sound start and FMOD code; replaced are Windows, the game heap and the
  answers of the first output. Controls: without the guard of stage 2 it crashes at `0x7b92fb`, without the one of stage 17 at
  `0x7c4984`. Stage 59 with a device that does not start: `0x7bdfe0` and `0x7c4be4`. Stage 60: the silent output runs, a stream
  plays, System::update returns 0. 7 of 7 wrong variants fail.
- The gates of the earlier stages as before (`run_gates.py`, names ending in `60`).

## Not covered

- FMOD's mixer thread does not run in the emulator, and no real driver error was tried.
- FMOD without memory at the start (its own pool, 37 MB): crashes at `0x7b92d2` and `0x7c3535` stay possible.

## In game

2026-12-26 (Steam Machine, Proton 11), with the exe of this stage, and with the exe `276ff49e` = this stage and `notify`:

1. Normal start: main menu, DLC 2, DLC 1 and the main game, with sound.
2. The same exe with an output that always counts as not started: 6 bytes at `0x7c18bd`, `8bf83bfb75a2` -> `6a3a5feba390` (error
   0x3a, then FMOD's own cleanup). NoSound does not come this way. The same places, silent. The stage 57 exe with these bytes
   crashes at `0x7bdfe0` before the main menu.

Not tested: a real driver error, Windows, a longer session (about 20 seconds per level).
