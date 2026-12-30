# Stage 64 `shadowshot`: the slow-motion bullet with the shadow power (B366, number provisional)

Input stage 63 `veinreach` `71ec42c5`, output `e711d27e40da9c44751def1575585a67`. 19 bytes change.

## Fault

Lara's Shadow: thralls shot dead with the shadow power fall and get up again. In the Xbox version they burst.

- A gun names two bullets, one for normal time (+6 of its mode record) and one for slow motion (+8). Weapon query 0x38 picks one.
- PC and retail Xbox (PC `0x6c1e01`) pick by Lara's adrenaline (Lara +0x1fc bit 27). The title update (`0x823beb40`) picks by the
  shadow power when the doppelganger is played. She has no adrenaline, so on the PC the second bullet was never fired.
- `wp_dlc_handgun`: 965 `pr_dlc_handgunbullet`, damage 5 / 3, type 0; 966 `pr_dlc_handgunbullet_concentrated`, damage 11 / 5, type 1.
- Type 0 is on the regeneration list of the thralls, type 1 is not. After a last hit of type 1 a thrall bursts (stage 44, T5).

## Change

| Address | Before | After |
|---|---|---|
| `0x6c1e01` (20 bytes) | Lara's bit 27 | `call 0x765600`; 15 x `nop` |

`0x765600` is the predicate "slow motion runs" (1047), which the chain already answers as the title update (`up.s2.pred`). Without
the doppelganger it reads the same bit of Lara as before: base game and DLC 1 get the old answer. No new code, no mask bit.

## Gates

- `check_shadowshot.py IN63.exe NEW.exe NEW.json`: 24 / 24.
- `emu_shadowshot.py IN63.exe NEW.exe`: 5 / 5, 5328 cases against both rules.
- `emu_shadowshot.py ... --mods <mods folder>` (your own converted files): 13 / 13, with the gun, its bullets and the thralls.

## Tested in game

2026-12-30, LukasKurthRocks: Steam Machine, Proton, in the exe `96c66d2c` (this stage with the stages 63 and 65), and the Xbox version
with the title update in Xenia. Viking thralls, pistols; rooms `dlc2_goo_room` (Xbox) and `dlc2_hall_goo_machine` (PC).

| | Xbox | with this stage | stage 62 |
|---|---|---|---|
| Damage per hit without the shadow power | 5 | 5 | not tested |
| Damage per hit with it | 11 | 11 | 5 |
| Shot to 0 health without it | gets up again after 7 s with full health | gets up again | not tested |
| Shot to 0 health with it | bursts, does not come back | bursts, does not come back | gets up again |

Not tested: the other two kinds of thralls, Windows.
