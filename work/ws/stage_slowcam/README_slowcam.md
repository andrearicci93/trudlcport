# Stage 58 `slowcam`: the camera keeps its speed in slow motion (B347, number provisional)

Input stage 57 `grenade` `c1f86845`, output `ddc07aaaee3b2d6e8ed6fb301e845245`. 159 bytes change. The camera part was played.

## What the title update does and the PC does not

`frame` = gt+0x100 = frame time * world time scale (PC `0xe7f188`, unit 1/30 s), `scale` = gt+0x118 (PC `0xe7f1a0`).

| Camera | PC function, site | TU, its `fdivs` | Retail Xbox |
|---|---|---|---|
| camera manager | `0x5f3c70`, `0x5f3c79` | `0x822ad048`, `0x822ad078` | `0x822affd8`: frame / 30 |
| LaraCamera | `0x5fe2d0`, `0x5fe30a` | `0x822beeb8`, `0x822bef08` | `0x822c1678`: frame / 30 |
| LaraCameraRewrite (the gameplay camera) | `0x602690`, `0x6026ca` | `0x822c39c8`, `0x822c3a18` | `0x822c6720`: frame / 30 |
| LaraCombatCamera | `0x604470`, `0x6044aa` | `0x822c79d0`, `0x822c7a28` | `0x822ca700`: frame / 30 |
| camera shake pool | `0x5f3390`, `0x5f339e` | `0x822af4d8`, `0x822af51c` | `0x822b2408`: frame / 30 |

The PC is the retail code: `fld [frame]; fdiv 30.0`. The title update: `lfs frame; lfs scale; fdivs; fmuls 1/30`. It tests
neither the scale nor the doppelganger. The shadow power sets the scale to 0.3, so on the PC the camera needs 3.3 times as long
for every turn.

Second part: behind GlobalParams[7] (stage 28) the title update sets InstanceParams[1] of the player's render model
(`0x8247498c` .. `0x82474a20`): (1, 0, 0, 0) while a cinematic runs, else 0. The PC libraries of the doppelganger's materials
read it as c133 and multiply their edge light by `1 - c133.x`. Without the write c133 stays 0 and the light stays on in
cinematics.

## Change

| Address | Before | After |
|---|---|---|
| the five sites (6 bytes each) | `fld dword ptr [0xe7f188]` | `call 0x1243ec0; nop` |
| `0x1243ec0` (40 bytes) | free | the `fld`, with bit 27 `fdiv dword ptr [0xe7f1a0]`; counts reads with a scale that is not 1 |
| `0x1241b7e` (6 bytes, stage 28 code) | `call dword ptr [eax+0x84]` | `jmp 0x1243ee8; nop` |
| `0x1243ee8` (99 bytes) | free | the call, with bit 28 InstanceParams[1], back to `0x1241b84` |
| `0x1243f50` / `0x1243f60` | free | the two vectors |
| `0x1243000` (mask) | 0x7fffffc | 0x1ffffffc: bit 27 = time step, bit 28 = cinematic |

- The `fdiv qword ptr [30.0]` behind each site stays. eax, ecx, edx and the x87 stack are as before; the flags are not read
  behind any site before the next instruction that sets them.
- Scale 0 gives no number, as in the title update. The game never sets it: its own player update `0x7228e9` divides by it.
- The path to `0x1241b7e` already has the title update's conditions (game, doppelganger, tuning, renderer).
- Diagnostics: `0x1243fe0` divided reads with a scale that is not 1, `0x1243fe4` writes of (1, 0, 0, 0).

## Not translated, because it has no effect

- The camera manager's bit 1 (`0x823d7f14`): its only reader is the class CombatCamera, which no mode change selects.
- The messages 0x1f4 / 0x1f5: they move two DLC 2 switches between nodes that nothing leads to (ENGINE 22.2).

The title update also divides at five places of Lara's own movement code (`0x8240cf88`, `0x8240e3a0`, `0x82411850`,
`0x82411c30`, `0x82419c98`). They are not part of this stage.

## Gates

- `check_slowcam.py IN57.exe NEW.exe NEW.json`: 67 / 67.
- `emu_slowcam.py IN57.exe NEW.exe`: 13362 / 13362. The five functions run from their first instruction with 8 frame times,
  12 scales from 0.001 to 2, 4 masks and 3 x87 settings; then the sites alone; then the stage 28 code with the game's own
  model setter. 12 of 12 wrong variants fail.
- `emu_grenade.py` 15579 / 15579 and `emu_veincam.py` as before on this exe.

## Plugins

The fork's TruShadowPower has both parts as run-time code. On stages from 52 on it checks bytes that stage 52 replaced and
leaves the four cameras alone; its shake part finds the site changed on this exe and stays off. So nothing divides twice.

## In game

2026-12-25, Proton, DLC 2, in the exe `4372ec81` with two more proposed stages, the same turn of the camera for 1.5 s with
the shadow power on:

| Bit 27 | Camera turns | `0x1243fe0` |
|---|---|---|
| set | 233 degrees | counts up, only while the power is on |
| cleared | 70 degrees (0.30) | stands still |

Not looked at: the edge light in a cinematic with the doppelganger (`0x1243fe4` counts up there) and other slow motions.
