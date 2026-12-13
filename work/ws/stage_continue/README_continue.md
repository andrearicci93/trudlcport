# Stage 50 `continue`: "Continue" after the DLC credits (number provisional)

`patch_continue.py IN.exe OUT.exe` on stage 49 `mission` (md5 `817b2ddc362bb9adc85177b892589704`), output md5
`31e73fc7ce89edb1233c24658ef6aa69` (`.tucmb` md5 `d63aef7755d24a096db0cc6a5721149e`), 160 bytes changed: one `.text` site,
the `.tucmb` mask dword, two name cells and the code. Gates: `check_continue.py IN49.exe NEW.exe NEW.json` (capstone)
and `emu_continue.py IN49.exe NEW.exe` (unicorn); both take `--out FILE`.

## What goes wrong (PC 1.1 and every chain stage up to 49)

| Step | PC | Address |
|---|---|---|
| End scene | the last scene of DLC 2 (unit `dlc2_treasure_room_cine`, scenes `045_finale` / `050_crush`) sets checkpoints 12163 / 12164 on its own `cinematic_object` (script 3523 f3 posts 0x196 to its own instance) | handler `0x6a1a70` |
| Record | the handler writes the record into the player tracker: unit name +0x648, id +0x6c8 (= the instance's intro id) | `0x6a1d90`, `0x6a1da5` |
| Snapshot | `SAVE_SaveGame(0)`: instances and game block into the live arena, then `memcpy([0xc5925c], [0xc59258], 0x140004)` | call `0x6a1e12`, `0x5570f0` |
| Autosave countdown | `[0xe7ee5c]` = 5; held while a cinematic plays (`0x453f00`), so it is usually still pending when the credits return to the main menu, and fires five free frames into the next level | `0x6a1e20`, `0x5d48e8` .. `0x5d490c` |
| Credits, main menu | the credits script 26418 (`credits_DLC2`) and the way back to the main menu call neither `SAVE_SaveGame` nor `SAVE_RestoreGame` | - |
| "Continue" | `uiwinsave` f3 `0x7804e0` -> `[0xfaf7bd]` = 1 -> idle state `0x78b1d6`: `SAVE_RestoreGame(1)` of the snapshot (`0x78b217`) and level start of its unit | `0x78b217` |
| Result | Lara at the scene origin in `dlc2_treasure_room_cine` (the scene's stage, no playable floor); a pending countdown can then write that state into `Autosave.TRUSave` (seen once in the fork on 2026-12-01: written 2 s after such a "Continue", content 12164), so a later game start continues there too | `0x78a619` (copies `[0xc5925c]`) |

The DLC 1 end does the same with the record `dlc_treasureroom` 9459 (the scene's `cinematic_object`, origin in the air,
black picture). The title update never continues there: its "Continue" (`0x824916b8`) skips every save whose game block
+0x1a4 carries the DLC mark (filter `0x82478ac0`, new in the TU) and loads the newest base game save.

Who reads the snapshot between the end-scene checkpoint and the main menu (static, `pe_callers` / `pe_abs_uses` on stage
49): `SAVE_RestoreGame` `0x557130` has 7 callers - death restart `0x5dad63`, save load `0x5dadbf`, in-place restart
`0x5de537`, `uisavemenu` f6 `0x77d8bd`, boot read `0x78b00a` / `0x78b0f5`, Continue `0x78b217`; the snapshot arena
`[0xc5925c]` is otherwise read by the autosave writer (`0x555b70`, called at `0x78a619`) and written by `SAVE_SaveGame`
and the boot read (`0x78affd`). `SAVE_SaveGame` has 3 callers: the checkpoint handler `0x6a1e12`, the placement
`0x5d4330` and a developer menu action `0x5dfbb7`. None of the DLC scripts calls `uisavemenu` f4 / f5 / f6, and there is
no death in the scene or the credits. So nothing the game needs reads the end-scene snapshot except "Continue" and the
autosave.

## Fix

| Bit (`.tucmb` mask `0x1243000`, byte `0x1243002`) | Rule |
|---|---|
| 21 (`0x20`) | record unit = `dlc2_treasure_room_cine`, any id (12163 and 12164) |
| 22 (`0x40`) | record unit = `dlc_treasureroom` and id = 9459 (only that record; the unit is a played room, its other checkpoints stay) |

Site `0x6a1e0b` (`call 0x698150`, 5 B, the call right before `push 0; call SAVE_SaveGame`) -> `call 0x1243c60`. The cave
makes the moved call (eax = its argument as before), then reads the tracker record (`[0xfadb58]` + 0x648 / + 0x6c8).
No match, both bits clear or no tracker: `ret` to `0x6a1e10` = the game's own `push 0; call SAVE_SaveGame`. Match: the
return slot becomes SAVE_SaveGame's argument 0 and the cave jumps to `0x6a1e17`, so the stack and the code after the call
are exactly as if the call had run (the handler does not use eax there). The snapshot keeps the checkpoint before the end
scene; the countdown autosave (`0x6a1e20`) still runs later and writes that snapshot again. The call `0x6a1e12` itself
stays byte-equal, so a plugin that hooks it keeps its byte check.

Diagnostics (run time only, 0 in the file): `0x1243098` count of skipped copies (wraps), `0x124309c` id of the last one.
Data: `0x1243110` `dlc2_treasure_room_cine`, `0x1243130` `dlc_treasureroom` (0x20 each, zero padded). Code
`0x1243c60` .. `0x1243ce8` (137 B), free code behind it up to `0x1244000` (791 B).

## Not done here

- The title update's filter itself (DLC mark +0x1a4 on unit load, "Continue" skips marked saves): it needs the mark
  (unit-loaded listener slot 3 `0x5d4ab0`), a filter at the Continue thunk `0x7804e0` and a base game autosave that a DLC
  checkpoint does not overwrite (the PC writes `Autosave.TRUSave` after every checkpoint; the Xbox writes no autosave in
  the DLCs). With this stage the end scene can no longer become the snapshot, so "Continue" after the credits loads the
  last checkpoint of the DLC before the end scene instead of the base game.
- The loading picture of that "Continue" (the base game picture in front of the scene set, seen 2026-12-13) is not
  changed and not traced.
