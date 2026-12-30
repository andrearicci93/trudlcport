# Stage 66 `lightorder`: the flickering light in the throne room (B368, number provisional)

Input stage 65 `shadowcam` `96c66d2c`, output `4ccbee9f10308d04c47b2910863d63e6`. 577 bytes change.

## Fault

Lara's Shadow, cutscene in the throne room: the light on Natla's chair and on the doppelganger flickers. In the Xbox version it
does not.

- A PC material shader takes 3 shadow lights, 3 plain lights and the sun. The Xbox shaders take 7 lights of any kind.
- The set builder `0x504cc0` walks the light list of a draw and keeps the first lights that fit. A light without a place is taken out
  (`0x504e56`): it does not light the object at all.
- Six lights of the cutscene reach the chair: four shadow lights and two plain ones. One shadow light is left out, although a plain
  place is free.
- The list of a model is in the order in which the lights were collected, and that order changes from frame to frame. Measured in
  the game (2026-11-09, cutscene held at 9.28 s, three frames in a row): the cool side light, the white far light and the bright warm
  light were left out in turn.
- Level geometry gets its list another way (`0x511928`). It had the same order in every frame measured.

## Change

| Address | Before | After |
|---|---|---|
| `0x504e6d` (7 bytes, behind the loop of the builder) | `mov cl, [esp+0x16]; movzx eax, cl` | `jmp 0x1244590`; 2 x `nop` |
| `0x504367` (9 bytes, slot distributor `0x5042b0`) | `mov ecx, [esp+0x10]; mov eax, 1` | `jmp 0x12447f9`; 4 x `nop` |
| `0x1244590` (646 bytes, `.tuclb`) | free | the rule below |

1. Every light of the list has a place: the replaced instructions and the game's own way. The set has the same bytes as before.
2. A light has no place and the draw is a model: the scene's copy of the list is sorted, then the game's own loop runs once more. The
   order is the sun, lights with a projector picture, then the others by their distance to the middle of the object's lights, then by
   address. The distance counts in steps of about 1.2, so a light that trembles, like the one Lara carries, does not swap two others.
3. A light has no place and the draw is level geometry: the game's choice stays.
4. A shadow light that is still left out takes a plain place when one is free: it lights the object without a shadow. It stands
   behind the sorted entries of the set.
5. The slot distributor sends a shadow light that finds the three shadow slots taken to the next plain slot.

The position of the object is not known in the builder. The middle of its lights stands in for it.

All state is in registers and on the stack. The distributor needs no mark: the order of the entries in the set is enough, and the
set table `0x504700` tells sets apart by exactly that. No mask bit.

## Effect elsewhere

- A draw where every light has a place is byte-equal, in the base game too.
- A model that already lost a light gets a fixed choice, and it can be another one than before.
- Level geometry never loses a light it had; it can get one more.
- Cost: about 1300 more instructions for a model that loses a light, 6 for a draw that does not. In the throne room that were 5 of
  the 96 light sets of a frame. Five more belong to level geometry; there no plain place is free, so nothing changes.

## Limits

- Lights beyond 3 + 3 + sun are still left out. The Xbox takes 7.
- A light with a projector picture cannot go to a plain slot.
- With three or more projector lights in one draw the game's distributor can use slot 2 twice. This fault is in the game and stays.
  In the 9180 random draws that lose a light it comes up 77 times without the stage and 230 times with it. Such a draw was not seen
  in play: the throne room has one projector light.

## Gates

- `check_lightorder.py IN65.exe NEW.exe NEW.json`: 40 / 40.
- `emu_lightorder.py IN65.exe NEW.exe`: 14 / 14. The game's own builder, set table and distributor, with the lights of the throne room
  in all 720 orders of the list, and 20000 random draws with 0 to 10 lights. With stage 65 as NEW it fails five checks.

## Tested in game

2026-12-30, LukasKurthRocks: Steam Machine, Proton, this exe against stage 65. Throne room cutscene (`dlc2_ceremony_room`, first visit),
held.

| | stage 65 | this stage |
|---|---|---|
| Throne at 9.28 s, 6 s of video at 60 frames/s: mean brightness (0 to 255) | 64.1 to 79.6 | 78.3 to 79.8 |
| The same, frame changes above 1.0 | 213 of 359 | 0 of 359 |
| Lights kept for the models at the throne, 6 frames | 5 of 6; missing in turn #90, #94, #93, #90, #91, #90 | 6 of 6, the same in every frame |
| Doppelganger and Natla at 18.5 s, 4 s of video, whole picture: frame changes above 0.3 | 186 of 239, largest 6.34 | 0 of 239, largest 0.02 |

The shadow lights: #90 bright warm, #91 white and far away, #93 cool from the side, #94 warm from above.

At 18.5 s Natla has warm hair and a cool face at the same time, as in the Xbox version (Xenia, recorded 2026-11-09). At 34 s and 39 s
both exes are steady and look the same. The torches on the wall still flicker, as they should.

Light sets at the start point of three rooms, 3 frames each:

| Room | Light sets | that lose a light, stage 65 / 66 |
|---|---|---|
| `l4_traprooms` | 137 | 0 / 0 |
| `l1_ship_sinking_hall` | 32 | 0 / 0 |
| `dlc_dungeon` | 136 | 3 / 3 |

In `dlc_dungeon` 135 of the 136 sets are the same. In the other one light #10 is left out instead of #33; no difference seen in the
picture. Frames per second, stage 65 / 66: `l1_ship_sinking_hall` 60.0 / 59.9, `dlc_dungeon` 60.0 / 60.0.

Not tested: Windows, other rooms, Lara's flashlight while she moves.
