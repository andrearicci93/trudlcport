# Flashlight shadow: the one PC call behind gates 1, 2 and 4

Category `parity`. The shadow is **confirmed in game** on Steam (2026-12-23, DLC 1 `dlc_dungeon`, see below); the analysis is
**offline** (code, data and the exe's own code run in process). Not seen yet: the base game and the GOG build.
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

`src/TruFlashParity.cpp` is a test plugin with this patch (ini `Enabled=0` by default).
Do not run it together with TruFlashShadow.

## Where the game has a flashlight shadow

The flashlight has two modes besides off: in a **dark zone** (byte `0xed00aa` set) the spot with its shadow, in a bright
one a point light only, which never casts. The mode picker is `0x6b17c0`; TruFlashShadow found it first (`AllZones`). The
byte starts from the unit's data, `[[unit + 0x70] + 0x2b4] + 0xa` (`0x5d3ff0`); scripts can change it (native `0x777cd0`).

Start value of the DLC units, read from the converted files. It equals the Xbox one in all 18 units compared (**offline**):

| | Units |
|---|---|
| dark: shadow | `dlc_level1_start`, `dlc_caverns_hall`, `dlc_dungeon`, `dlc_dungeonhalla`, `dlc_dungeonhallb`, `dlc_pillory`, `dlc_water_wheel`, `dlc_yggdrasil_hall01`, `dlc_yggdrasil_hall02`, `dlc_yggdrasil_end` |
| bright: none | `dlc_caverns`, `dlc_watertunnel`, `dlc_treasureroom` |

DLC 2 does not matter here: the doppelganger has no flashlight (owner, in game). Its units all start bright.

**Base game** (PC archives against the Xbox disc and title update: the byte and the two level bytes are equal in all 81
units compared, **offline**):

| | Units |
|---|---|
| dark: shadow (35) | `l1_baldrs_*`, `l1_baldrsstairs_*`, `l1_kraken_*`, `l1_krakenstairs_*`, `l1_norse_hallway_a`, `l1_seafloor`; `l2_flushtunnel`, `l2_maproom`, `l2_norsehall`, `l2_norsehub`, `l2_towerconnector`; `l3_chamberrockhall`, `l3_chapel`, `l3_secretchamber`, `l3_stairhall`; `l4_pool`, `l4_ragnarok_room`, `l4_staircase_*`, `l4_trailstart`, `l4_traprooms`; `l7_helheim*`, `l7_yggdrasil_end`, `l7_yggdrasil_hall*` |
| dark, but no shadow by the level bytes (3) | `l5_valaskjalf_entry`, `l5_valaskjalf_entryb` (1,0), `l5_valgrind` (0,0) |
| bright: none | the other units: the ships, `l2_junglehub`, `l3_main_hall`, `l3_caverns_start`, `l4_temple`, `l5_startsnow`, `l7_thin_ice`, ... |

Which units change the byte by script is not looked up yet.

## Three shadow lights per draw

The selector `0x504cc0` walks the draw's light list and keeps three casting lights at most. The next one is left out of
the draw completely, its light as well as its shadow (`0x504e56`). Stock, the flashlight does not cast and has the
places for lights without shadow (three more), so it is rarely left out. With the shadow on it is the one left out when three casting
lights come before it. The list that counts is the **all lights** list (scene `+0x123c`); the order of the shadow list
(`+0x1248`) only feeds the caster registration `0x504ee0`, so putting the flashlight first there changes nothing.
The harness shows both cases with the exe's own code (**offline**).

TruFlashParity 0.2 puts the flashlight first in that list when it would be left out (`FlashFirst=1`). The price: another
shadow light is left out of that draw while the flashlight is on. The Xbox takes seven.

## Seen in game (2026-12-23, Steam, `dlc_dungeon`, 0.2.1)

- The owner sees the shadows. While the game ran, the level byte `+0x1f9` was switched between 0 and 1 six times with nothing
  else changed: only the shadows change. The bars of a gate cast a fan of shadows on the wall behind it.
- The effect is subtle: 3.1 to 3.6 % of the screen changes there (0.9 to 1.8 % without a switch, from Lara's idle motion).
- Whole session: the shadow map was drawn in 24,045 of the 24,152 frames with the spot. The flashlight met three or more
  other casting lights in 1,248 of 286,258 draws (0.4 %), and `FlashFirst` moved it to the front in all of them. Raising the
  PC's limit of three casting lights is therefore not needed for the flashlight in this level.

## Test plugin 0.2.1

| Key | Default | Meaning |
|---|---|---|
| `Enabled` | 0 | the 40-byte patch, and the two keys below |
| `FlashFirst` | 1 | as above (call at `0x5076c2`) |
| `AllZones` | 0 | 1 = the spot with its shadow in bright zones too (compare at `0x6b17ef`): an addition, the Xbox does not do it |
| `BeamTexture` | 0 | 1 = keep the projected texture, as on the Xbox |
| `Pairs` | 0 | test: save this many picture pairs, with and three frames later without the shadow (call at `0x51538e`). The camera must stand still |

The log names each unit with its zone, and every 5 s with the flashlight on: how often the spot was there, whether its
shadow map was drawn, and in how many draws it met three or more other casting lights.

## Checks

- `tools/flashlight_parity_check.py EXE [--xbox IMAGE]`: the PC bytes, the methods behind the call, the Xbox instruction.
- `test/parity_check.cmd EXE`: runs the exe's own `0x5c94a0`, `0x5743a0`, `0x50a3a0`, `0x559030` and `0x55e7a0` on made-up
  objects. Stock: the shadow goes off, an object of group 1 does not cast. Patched: it stays on as the level byte says,
  group 1 casts, group 8 does not, level (1,0) has no shadow, other spot lights are untouched. A variant reading the
  wrong level byte must fail, and does. Passed on the Steamless output (`56d1ce2d`) and on the chain exe (stage 52).
  With the built plugin (`PARITY_ASI`), also: four casting lights in one draw through `0x5076a0` and `0x504cc0`, and the
  mode picker in a dark and a bright zone with `AllZones` 0 and 1. The harness replaces the scene notification `0x572db0`,
  the shader lookup `0x504700` and the mode setter `0x6b1620`; the draw itself is not covered.

## To check in game

1. A dark area of the base game: the shadow is there. Everywhere: Lara and her gear cast none.
2. After zone changes: the spot is the stock one, so it should come and go as on the Xbox.
3. Where three or more other shadow lights overlap: does another light visibly go out with `FlashFirst=1`?
4. `BeamTexture=1`: record 3407 has a projected texture (id 711). What it looks like on PC is a **hypothesis**: no one has
   seen it yet.
