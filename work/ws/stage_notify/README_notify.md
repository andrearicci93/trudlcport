# Stage 62 `notify`: a move without a number tells the scripts 0 (B350, number provisional)

Input stage 61 `nodiag` `318e5595`, output `074981bd0556ba1fc59d1fbfc68cb049`. 102 bytes change. This exe was played on
2026-12-26 (Proton): the corkscrew stops with Lara, and 64 rooms loaded without a crash. Its bytes were also played on
2026-12-25 in the exe `4372ec81` (stage 59 with this stage alone; Proton, DLC 2).

## Fault

DLC 2 machine room: Lara turns a corkscrew by climbing along it with the shadow power. On the Xbox (title update) it stops when
she stops. On the PC it runs to the end of its range by itself.

| Step | Where | What happens |
|---|---|---|
| 1 | Lara's chart, records 446 / 447 (`doppelganger_casual.drm`, DTP 20212; Xbox and PC the same) | her two sideways moves with the power on (condition 1046) hold activity 916 = 24 / 23 |
| 2 | handler of activity 916, PC `0x768a20` | sends the number to the unit scripts (PlayNotification `0x77a540`) |
| 3 | unit script 25393, OnNotification | 23 -> `run_right`, 24 -> `run_left`, any other number -> `run_stop` |
| 4 | script of the corkscrew | turns the motor on or stops it |
| 5 | Lara stops: the next record has no 916 of its own | the engine takes the one of the nearest parent, here the root record's: 0 |
| 6 | the handler with the number 0 | PC and retail Xbox (`0x8246e238`): `<= 0` -> nothing. Title update (`0x82473928`): 0 is sent -> `run_stop` |

20 of the 24 records that the two moves can go to end at the root record's 0. The other four have a number of their own
(jumps), so on the PC only those stop the corkscrew.

## The title update's handler

- Number < 0: not sent.
- The same number as the last one: not sent. A move that starts again (446 -> 446) does not repeat its number, and a chain of
  moves without numbers sends one 0.
- Else PlayNotification(number).
- In every case the number is remembered in the chart machine, +0x4f0. The constructor `0x82482640` and the reset `0x82482808`
  set it to 0.

## Change

| Address | Before | After |
|---|---|---|
| `0x768a20` (9 bytes) | `mov eax, [esp+8]; cmp word ptr [eax+2], 0x20` | `jmp 0x1243f7d`; 4 x `nop` |
| `0x6eff83` (5 bytes) | `push 0x540`, the size of a chart machine | `push 0x544` |
| `0x78748f` constructor, `0x78754a` reset (6 bytes each) | `mov [esi+0x514], ebx` (ebx = 0) | `call 0x1243f70; nop` |
| `0x1243f70` (13 bytes, `.tucmb`) | free | the store, and machine +0x540 = 0 |
| `0x1243f7d` (77 bytes) | free | the title update's handler; bit 29 clear: the old one |
| `0x1243000` (mask) | 0x1ffffffc | 0x3ffffffc, bit 29 = the handler |

- The PC machine has no free word, so the last number goes behind its old end. The machine is allocated and constructed at one
  place, `0x6eff83` / `0x6eff9a`.
- The handler acts in the whole game, as in the title update. Four units of the base game read these numbers
  (`l1_baldrs_hall`, `l1_cine_ship_sinking`, `l2_cliffclimb`, `l3_main_hall`); they compare with 22, 12 or 14 and do nothing at 0.
- Diagnostics: `0x1243fd8` count of numbers sent, `0x1243fdc` the last one.

## Gates

- `check_notify.py IN61.exe NEW.exe NEW.json`: 47 / 47.
- `emu_notify.py IN61.exe NEW.exe`: 2710 / 2710. Constructor and reset, the handler alone, and the game's own function that
  applies the activities of a record (`0x785e70`) on a small chart. 10 of 10 wrong variants fail.
- `emu_notify.py ... --chart doppelganger_casual.drm` (your own converted file): 3022 / 3022. The same with the records of the
  DLC 2 player: without the stage the corkscrew goes on turning in 20 of the 24 records behind each move, with it in none.
- `emu_nodiag.py`, `emu_startguard.py`, `emu_shadowbar.py`, `emu_slowcam.py`, `emu_grenade.py`, `emu_approach.py` and the gates of the stages 39, 43 to 46, 48, 49 and 52 to 55 as before.

## Not changed

A command that reaches the corkscrew while its last one is still starting is dropped (`0x4d5bb0`), as in the Xbox code. A push
shorter than that start (0.25 s on 2026-11-30) can therefore still run on.

## Plugins

The fork's TruShadowCombat before 0.6.32 does not know the new bytes at `0x768a20` and leaves its own notifications 33 / 34 / 38
off. 0.6.32 knows them.

## Tested in game

2026-12-26 (Steam Deck, Proton 11), corkscrew 11674 of the DLC 2 machine room. Lara hangs under the cobra head, the shadow
power is held, the stick is pushed sideways for a moment and let go. The ends of the corkscrew are at -92 and +92 degrees.

| Exe | Push | Angle when she stops | Five seconds later |
|---|---|---|---|
| stage 61 `318e5595` | right, 350 ms | -23, still turning | +92, at the end |
| stage 62 `074981bd` | right, 350 ms | -36 | -36 |
| stage 62 | right, 500 ms | -7 | -7 |
| stage 62 | left from the middle, 250 ms | -44 | -44 |
| stage 62 | 1 second, either way | at the end | at the end |

- `0x1243fdc` shows 23 or 24 while she climbs and 0 when she stops.
- The controls were pressed by a test plugin, not by hand.
- Not tested: the other six corkscrews of the room (the same object with the same script), the four units of the base game that
  read the numbers, Windows.
