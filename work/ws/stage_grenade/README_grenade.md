# Stage 57 `grenade`: a projectile does not touch what its own thrower carries (B332, number provisional)

Input stage 56 `approach` `b1b592f5`, output `c1f8684555ab4ed9efdf9a43d92fb500`. 66 bytes change. Played in game
on 2026-12-24 (below).

## Fault

With the golden shotgun on Lara's back a thrown sticky grenade stays in the air next to her hand and explodes there. With
the normal shotgun in its place the next throw flew (149 units per tick).

| Step | Code | What happens |
|---|---|---|
| 1 | launch `0x6c9300` | the grenade gets a body in collision group 0xc; +0x54 = the thrower |
| 2 | pair filter `0x48d170` | drops the pair only when the partner is the answer to query 0x3b, and a grenade answers with its launcher (`g_grenade_thrower`), not with Lara |
| 3 | contact callback `0x496220` | posts message 0x3b to both, returns 1 = the contact goes to the solver |
| 4 | `0x6c6110` -> `0x6c6020` | joint at the contact point, state `0x6b6e80` (stuck). Worn equipment has no body, so the grenade is tied to the world |

The values read from the grenade in the air fit only this way: joint with first body 0, joint point 14.8 units from the
grenade, no enemy handle. The other ways to the stuck state make no joint, set the enemy handle, or use the point (0, 0, 0).
The game does not store the partner. The cell `0x1243fec` of this stage does, and in game it held the golden shotgun.

The collision shapes of both shotguns have the same sizes and flags. Those of the golden one are shifted by (0, 13.67,
-9.29) = 5.7 cm, also in the Xbox file.

## Xbox

The retail exe and the title update have the same filter (`0x82131220` in the TU), query (`0x823a1690`), message code
(`0x823a2070`) and stick code (`0x823a1b68`). None of them looks at the thrower. So this stage translates nothing, it is a
protection of our own.

## Change

| Address | Before | After |
|---|---|---|
| `0x48d1bf` (5 bytes, in the filter) | `mov eax, [edi]; push 0x3b; push eax` | `jmp 0x1243e80` |
| `0x1243e80` (60 bytes, `.tucmb`) | free | rule below, then the three moved instructions and back to `0x48d1c4` |
| `0x1243000` (mask) | 0x3fffffc | 0x7fffffc, bit 26 = this rule |

Rule: the projectile has a thrower (+0x54 not 0), and the partner is that thrower or hangs on it (partner +0x54) -> the
filter's own `return 0`, so there is no contact at all.

- Why not in `0x6c6020`: the contact is already in the solver there. The grenade would no longer stick, but it would bounce
  off the equipment.
- Unchanged: enemies (group 9, message 0x3c, `0x6c8fc0`), the world, moving parts, what an enemy carries. For a projectile
  of an enemy the enemy is the thrower.
- A thrower handle that is not valid at the launch gives +0x54 = 0, then the filter is the old one.
- Spear, dart and Natla's fireball have a body too: they no longer end at their own thrower's equipment. `pr_thorbolt` and
  the bullets have no body and never reach the filter.
- Diagnostics: `0x1243fe8` count of dropped pairs, `0x1243fec` partner instance of the last one.

## Gates

- `check_grenade.py IN56.exe NEW.exe NEW.json`: 42 / 42.
- `emu_grenade.py IN56.exe NEW.exe`: 15579 / 15579. It runs the whole filter with the game's own query and handle functions
  on both exes. With the stage 56 exe as NEW 720 checks fail.
- `emu_animcap.py` 61 / 61 and `emu_releasewalk.py` 1008 / 1008 on this exe, so the stages 54 and 55 work as before.

## Played (2026-12-24, Proton)

This exe, DLC 1 `dlc_caverns`, golden shotgun on the back: two throws, both grenades landed 14.2 m away. The count
`0x1243fe8` went 0 -> 9 -> 18, the last partner `0x1243fec` was the golden shotgun.

## Played on another exe (2026-12-23, Proton)

Exe `211701a5` = stage 53 with the same 66 bytes. DLC 1 `dlc_caverns`, golden shotgun on the back:

| | Grenade 1 s after the throw | 2 s |
|---|---|---|
| bit 26 on | 9.1 m away | 13.9 m |
| bit 26 off | 1.7 m, in the air next to Lara | the same place |
| bit 26 on, at an enemy | on the enemy | stays on it, explodes, the enemy dies |

## To test in game

On this exe: one throw at an enemy, one at a wall, one spear.
