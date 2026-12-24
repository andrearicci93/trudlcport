# Stage 55 `releasewalk`: released render resources are deleted by index (B330, number provisional)

Input stage 54 `animcap` `6d3a3a2a`, output `d65cfb6295763611d09e2ce53b6b0797`. 45 bytes in place in `.text`, 42 of them
differ. The same 45 bytes were played on another exe (below), this exe was not played.

## Fault

The game closes while the area loads again after Lara's death: access violation at `0x47abb7`, ecx = 0x810. Two full dumps, both
from the DLC 1 water area (2026-11-13 `dlc_pillory`, 2026-12-23 `dlc_water_wheel`).

| Step | Code | What happens |
|---|---|---|
| 1 | Release (`0x515690` and six more) | a released resource goes on the list {count, capacity, data} at PCRenderDevice +0xfdac. After the death several areas are unloaded at once: 512 entries, the list is exactly full |
| 2 | `0x47ab90`, called in the device frame | deletes the entries one after the other, with a pointer into the data |
| 3 | entry 105, the water surface: `0x515f70` -> `0x516180` -> `0x5161b8` | releases its texture, which goes on the same list |
| 4 | `0x55e3c0` | the list is full: new buffer with 1024 places, the old one is freed |
| 5 | `0x47abb1` | the pointer stays in the old buffer. It never meets the new end, runs past the old one and takes the size of the freed heap block (0x810) for an object |

The dump of 2026-12-23 shows all of it: count 513, capacity 1024, pointer = old buffer + 0x808, 512 entries deleted, the texture left. The
water surface has the id 7140 and the texture 7141, made right after it. In the older dump the water surface was not looked for, the
numbers are the same.

The crash needs a release inside the loop **and** a list that is full at that moment. With 511 or 513 entries the same death passes.

## Xbox

- The retail exe (`0x821ac710`) and the title update (`0x821aa5b0`, the same code) keep a chain through the resources at the device
  +0x60240 .. +0x6024c. Nothing grows and nothing moves. A resource waits three rounds, presumably because the GPU may still read it.
- The Xbox prototype of 2007 still has the PC's loop, so this was changed before the Xbox release.
- It cannot be taken over as it is: the PC resource has no field for the chain. The stage is a protection of our own.

## Change

| Address | Before | After |
|---|---|---|
| `0x47aba1` .. `0x47abcd` | pointer in edi, end = data + count * 4 every round | index in edi, `index < count`, entry = data[index]; count and data read every round |

- Same order, same calls, empty entries skipped, and what is appended during the loop is deleted in the same loop, as before.
- No switch: the way back is the exe of the stage before.

## Gates

- `check_releasewalk.py IN54.exe NEW.exe NEW.json`: 21 / 21.
- `emu_releasewalk.py IN54.exe NEW.exe`: 1008 / 1008. It runs the game's own loop, append and growth code on both exes: 0 to 1025 entries,
  empty ones, releases from the first / middle / last / every entry, growth up to nine times. In all 135 cases with growth the old
  exe crashes. The crash of the dump is rebuilt with the game's own classes and gives the same registers. With the old exe as NEW
  137 checks fail.
- `emu_animcap.py IN53.exe NEW.exe`: 61 / 61, so the animation table of stage 54 works as before.

## Played on another exe (2026-12-23, Proton)

The list was made full on purpose before every loop, so the fault did not depend on luck.

| Exe (fork build) | What | Result |
|---|---|---|
| `4acbeb10`, has these 45 bytes in the file | deaths in `dlc_dungeon`, area changes, main menu, new start of DLC 2 | the list grew during the loop 9 times, no crash |
| `211701a5`, the 45 bytes in memory only | 7 deaths in `dlc_water_wheel`, 8 area changes | the list grew at every death, no crash |
| `211701a5` without them | the same setup | the game closed at the first death, 2 of 2, and at the first load of `dlc_dungeon`; the crash address was not recorded |

Both exes are stage 53 with another stage of the fork on top. That stage touches other bytes.

## To test in game

Deaths in the DLC 1 water area, and that nothing else changed: area changes, level start, back to the main menu. A count of exactly 512
is rare. A debugger can make it certain: at `0x47ab90`, before the loop, set the capacity to the count when the count is not 0.
Then the first release inside the loop grows the list, the old exe must crash and the new one must not.
