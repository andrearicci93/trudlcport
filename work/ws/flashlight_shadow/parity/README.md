# Flashlight shadow: the one PC call behind gates 1, 2 and 4

Category `parity`. **Offline** result (code, data and the exe's own code run in process); **not seen in game yet**.
It builds on the four gates found and played with TruFlashShadow (`../REPORT.md`) and is meant as input for that plugin.

## Finding

The game updates every dynamic light once per frame (PC loop `0x5c9820` -> `0x5c94a0`; Xbox title update `0x82279f60` ->
`0x82279990`). For the spot light of the personal light object (PC `[0xed00b0]`) both versions first test the level byte
`+0x1f8` (0 = leave), then:

| | Xbox (TU `0x82279a24`, retail `0x8227cddc`) | PC (`0x5c9504`) |
|---|---|---|
| shadow | `SetCastShadow(level byte +0x1f9)` | `SetCastShadow(0)`, a constant (`push 0` at `0x5c9509`) |
| beam texture | untouched | render light -> resource -> `SetTexture(0)` (`0x5c950f..0x5c952b`) |

So the PC game switches the shadow off again in every frame. What follows from it:

- **Gate 1** (cast bit `+0xc5` bit 2 cleared) is this call: scene light `0x5743a0` -> PCRenderLight `0x50a3a0`.
- **Gate 2** (never in the shadow list) and **gate 4** (terrain part masks without the light, filled at run time in
  `0x56abf0`) read the scene light's shadow flag, `+0x188`, which `0x559030` computes from the same switch.
- **Gate 3** (static batches without data flag bit 2) is level data, the same on the Xbox: it stays stock.
- **Lara and her gear** are already left out by the data. The spot's entry in the light table of `g_personal_light`
  (DTP 3404) has flags `0x4f`; bit `0x40` makes the creation code (`0x5c384a`, Xbox `0x8227a564`) call
  `SetShadowMask(mask & ~8)`. Group 8 is the player instance and the items she holds; `0x55e7a0` tests the group of each
  instance against that mask. An instance added to the shadow list by hand skips the test - which is why Lara casts when
  the light is forced into every draw.
- The level byte `+0x1f9` is in the PC data and equal to the Xbox in all 81 levels matched by name. Not (1,1) as
  (`+0x1f8`, `+0x1f9`): `l5_valaskjalf`, `l5_valaskjalf_entry`, `l5_valaskjalf_entryb`, `l2_cliffclimb` (1,0);
  `l1_ship_sinking_hall` (0,1); `l5_valgrind` (0,0). DLC levels: all (1,1), `dlc2_machine_room` (0,1).

## The patch

40 bytes at `0x5c9504`, no hook and no code cave; `edx` still holds the level struct there. Bytes and listing:
`src/flash_parity_site.h`.

- original `8b078b50586a008bcfffd2 8b078b50608bcfffd2 8b108bc88b421cffd0 8b108bc88b42206a00ffd0`
- shadow only `0fb682f9010000508bcf8b07ff5058 8b078bcfff5060 8b108bc8ff521c 8b108bc86a00ff5220 6690`
- shadow and beam texture (all the Xbox does) `0fb682f9010000508bcf8b07ff5058 eb17` + 23 x `90`

`src/TruFlashParity.cpp` is a test plugin with this patch only (ini `Enabled=0` by default, `BeamTexture=0/1`).
Do not run it together with TruFlashShadow.

## Checks

- `tools/flashlight_parity_check.py EXE [--xbox IMAGE]`: the PC bytes, the methods behind the call, the Xbox instruction.
- `test/parity_check.cmd EXE`: runs the exe's own `0x5c94a0`, `0x5743a0`, `0x50a3a0`, `0x559030` and `0x55e7a0` on made-up
  objects. Stock: the shadow goes off, an object of group 1 does not cast. Patched: it stays on as the level byte says,
  group 1 casts, group 8 does not, level (1,0) has no shadow, other spot lights are untouched. A variant reading the
  wrong level byte must fail, and does. Passed on the Steamless output (`56d1ce2d`) and on the chain exe (stage 52).
  The harness replaces the scene notification `0x572db0`; the draw itself is not covered.

## To check in game

1. A dark area: the shadow is there, and Lara and her gear cast none.
2. After zone changes: the spot is the stock one, so it should come and go as on the Xbox.
3. Where three or more other shadow lights overlap: the PC material shaders keep three shadowed lights per draw (Xbox
   seven) and drop the rest (`0x504e56`), so `FlashFirst` of TruFlashShadow may still be useful.
4. `BeamTexture=1`: record 3407 has a projected texture (id 711). What it looks like on PC is a **hypothesis**: no one has
   seen it yet.
