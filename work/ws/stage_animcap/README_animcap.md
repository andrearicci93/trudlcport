# Stage 54 `animcap`: room for 6000 loaded animations (B328, number provisional)

Input stage 53 `heap512` `7f81a629`, output `6d3a3a2a4997ba9f9a5d59c005d6ca5e`. 26 operands and one section header change.
Not played.

## Fault

Crash `0xc0000005` at `0x8148fa` (a copy to address 0, called from `0x54dcab`) while a DLC 2 save (`dlc2_machine_room`) was
loading, started from the running DLC 1 (`dlc_dungeon`). From the crash dump of 2026-12-24:

| Loaded animations | Count |
|---|---|
| Lara (every outfit has the same ones), still loaded | 1744 |
| `doppelganger_casual`, the DLC 2 player | 1361 |
| the DLC 2 level (`dlc2_machine_room` and its objects) | 912, not all of them loaded yet |
| entries handed out | 3920 |
| entries in the table | 3000 |

The insert `0x433fb0` does not test the end of the table, so 920 entries were written over the data behind it. The lookup
`0x434050` stops at 3000 and answers -1 for those animations; the section handler then copies the first one to address 0.
The animations of the level played before were gone, so the sum of the two players is the cause and not a leak.
One player with a level needs 2305 to 2656 entries in the seven levels counted.

## Change

| What | Before | After |
|---|---|---|
| table | `0x8c1240` (`.data`) | `0x1245000` (new section 13 `.tuanm`, size 0xc000, read / write, no bytes in the file) |
| entries | 3000 x 8 bytes | 6000 x 8 bytes |
| operands in `.text` | 21 addresses, 4 limits, 1 size | the same instructions with the new values |

- No code is added and no instruction changes its length.
- No switch: an address cannot be tested against the mask without code. The way back is the stage 53 exe.
- The insert still does not test its end; it is 6000 now. The entry number is an s16 in the object lists, so 32767 is the
  largest table the game could use.
- A search runs over the whole table when an id is not in it, so it takes twice as long as before; not measured in game.
- Tools that read the table must take its address from an operand (for example `[0x4340b4]`) and not use `0x8c1240`. The
  fork's TruMenu compares the bytes at `0x4340b0` for `arena.load`; on this exe that check will not match.

## Gates

- `check_animcap.py IN53.exe NEW.exe NEW.json`: 31 / 31. Includes a sweep over all of `.text`: on stage 53 exactly these 21
  instructions name the table, on stage 54 none names the old place. One operand left at the old value fails it.
- `emu_animcap.py IN53.exe NEW.exe`: 61 / 61. The game's own functions with 2660, 3920 and 6000 animations. Stage 53 shows
  the fault (entry -1, data behind the table overwritten, the copy faults); stage 54 keeps, finds and frees all of them.
- Windows maps the section: read back as 48000 zero bytes from a process created suspended.

## To test in game

1. Play DLC 1, load a DLC 2 save from the pause menu.
2. The other way round: play DLC 2, load a DLC 1 save (the same sum, so the same crash is expected without this stage).
3. A base game level, and a reload after death.
