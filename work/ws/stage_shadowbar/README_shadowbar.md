# Stage 59 `shadowbar`: the answers for the colour of the DLC 2 shadow meter (B348, number provisional)

Input stage 58 `slowcam` `ddc07aaa`, output `628efba8a08a7fcea0c4522d683eb177`. 215 bytes change. Played with the data step
B349_shadowhud.

## What the player sees

| | Xbox (title update) and this stage | PC before | PC with the new HUD script, without this stage |
|---|---|---|---|
| meter was empty, not yet above 150 of 1000 | red | fill colour | red |
| above 750 | white | fill colour or white | red |
| in between | orange to yellow by the fill | fill colour | red |
| during the refill delay after a costly move | the colour pulses | - | red, no pulse |

## Why

The title update's HUD script (TU 38 = PC 37) asks three functions of the script class `larabase`. The PC exe never had them.
Stage 7 `dlc2data` binds them, but to placeholders:

| Function | Question | TU | Placeholder |
|---|---|---|---|
| f71 | shadow strike ready? | `0x824aa0a0` | `0x83dce0`: no |
| f72 | can the power start? | `0x824aa120` -> `0x823d8120` | `0x83dcf0`: no |
| f73 | refill delay left | `0x824aa150` | `0x83dd00`: 0.0 |

The shadow power itself is in the exe since stage s2, with the same rule for "can start" (`sh_canact`). This stage connects both.

## Change

| Address | Before | After |
|---|---|---|
| `0x83dca2` / `0x83dcb0` / `0x83dcbe` (4 bytes each, operands in the binder of stage 7) | the three placeholders | `0x123d9c0` / `0x123da16` / `0x123da5b` |
| `0x123d9b8` (`.tuext`, end of the data block of the shadow power) | free | mask cell, default 1; marker `SHB1` |
| `0x123d9c0` (211 bytes) | free | f71 / f72 / f73 |

- Bit 0 of the mask cell clear = the placeholders answer, as without this stage. It can be changed at run time.
- The `.tucmb` section and its mask are not touched, so the change does not depend on stage 58; only the input md5 does.
- f72 clears flag 0x200 on a yes, as the TU does.
- Before the meter of a new player tracker exists, f72 says yes and the others 0. That is what a new meter answers in the TU.
- f70 (sets the delay) has no caller in the title update. Its placeholder stays.
- With the older HUD script nothing calls the three functions.

## Gates

- `check_shadowbar.py IN58.exe NEW.exe NEW.json`: 30 / 30.
- `emu_shadowbar.py IN58.exe NEW.exe`: 29981 / 29981. It runs the exe's own binder and shadow power on both exes. 12 of 12
  wrong variants are found.
- The gates of the stages 39, 43 to 46, 48, 49 and 52 to 58 give the same result as before this stage.

## In game

2026-12-25, Proton, DLC 2, the same 215 bytes in the exe `4372ec81` with one more proposed stage, with the data step
B349_shadowhud. RB held until the meter is empty, then let go:

| Mask cell | Colour of the meter |
|---|---|
| 1 | white, yellow, orange, red; then orange, yellow, white |
| 0 | red with a nearly full meter |

Not seen: the pulse during the refill delay after a costly move.
