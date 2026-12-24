# Stage 53 `heap512`: main game heap 512 MB (B323, number provisional)

Input stage 52 `veincam` `c2b13f5f`, output `7f81a6290b3a95c52a8390261ccac922`. Two bytes change. Not played.

## Fault

"ERROR: Out of memory requesting 18576752 bytes" in DLC 2, on the way into the machine room (terrain section 26684); the
goo room (25113, 18 239 056 bytes) gave the same box. The main game heap is one region of 256 MB. Every unit change frees
and allocates blocks of all sizes, so the free space falls into pieces.

| Unit (session of 2026-12-22, fork plugins, Proton) | In use | Largest possible block |
|---|---|---|
| `dlc_level2_start` | 167.8 MB | 88.2 MB |
| `dlc_yggdrasil_hall01` | 176.5 MB | 79.5 MB |
| `dlc_yggdrasil_hall02` | 181.4 MB | 72.5 MB |
| `dlc2_ceremony_room` | 214.2 MB | 41.7 MB |
| `dlc2_hall_ceremony_goo` | 209.1 MB | 33.6 MB |
| `dlc2_goo_room` | 208.2 MB | 16.2 MB |
| machine room asks for 17.7 MB (18 576 752 bytes) | 213.9 MB | 16.2 MB -> crash |

(MB = 1024 x 1024 bytes in this table.) 1.16 GB of the address space were free at that moment, so the limit is the heap size, not the process.

## Change

| Address | Instruction | Before | After |
|---|---|---|---|
| `0x59a092` | `push size` of `VirtualAlloc(0, size, MEM_RESERVE, PAGE_NOACCESS)` | 0x10000000 | 0x20000000 |
| `0x59a09f` | `mov [esi+0x438], size` | 0x10000000 | 0x20000000 |

- Every reader of the size uses `[heap+0x438]`: growth limit `0x597fae`, text of a failed reserve `0x59a0bf`, getter
  `0x5972c0` ("total free" of the error text, budget of the small heap).
- Reserved memory is not used memory. Pages are committed only when the heap grows (`0x597ffe`), as before.
- If 512 MB cannot be reserved in one piece, the game shows its own message "Unable to reserve 512MB of address space."
  and ends. This needs LARGE_ADDRESS_AWARE, which the chain sets.
- No switch: a constant cannot be tested against the mask without code. The way back is the stage 52 exe.

## Gates

- `check_heap512.py IN52.exe NEW.exe NEW.json`: 12 / 12.
- `emu_heap512.py IN52.exe NEW.exe`: 48 / 48. It runs the game's constructor and growth function on both exes: the limit is
  256 and 512 MB, and with 240 MB in use the machine room terrain fails on stage 52 and fits on stage 53. With the stage 52
  exe as NEW 11 checks fail.

## To test in game

DLC 2 from the start through the machine room in one session, without a restart. The game must start without the
"Unable to reserve" message, also on a Steam Deck.
