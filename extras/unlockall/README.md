# Unlock all (TruUnlockAll)

Extra `unlockall`, category `cheat` (it skips the game's progression; never on by default, listed apart in the installer). Every outfit, and optionally every music track,
movie and image gallery, reads as unlocked without finishing the game or collecting the rewards. Off by default.

## How it works
The game asks one function whether an unlockable is unlocked: `0x5db8a0(index)` (cdecl, bool in `al`). It reads the
unlock record (`[[0xe7ee50]+0x194]`, 32 bytes per index) and the live save block `[0xc59264]` (game-completed bit
`+8 & 0x40`, unlock bits `+0x3ee10`, chapters, collection counts). The script natives `unlockable`,
`unlockablecostume` and the typed gallery kinds each call it once, then return or test `al`. The plugin replaces those
calls (5 bytes each) with `xor eax, eax; inc eax; nop; nop`; the caller's `add esp, 4` still pops the argument.

- `Costumes=1` (default once enabled): `0x778993` (`unlockable.IsUnlocked`) and `0x778c74`
  (`unlockablecostume.IsUnlocked`).
- `Galleries=1`: `0x7789c4`, `0x778ab4`, `0x778b84`, `0x778cd4`, `0x778dc4`, `0x778ec6`, `0x779004`.
- Not touched: the Legend cheat matcher's call at `0x5d3426` (cheats keep their own gate).

Why code and not data: setting the unlock bits or the game-completed flag in memory would be saved for good (the live
block is copied to the snapshot and into the save file; a new game even carries the reward range over). The plugin
writes no game data, so removing `TruUnlockAll.asi` restores the game exactly.

Each group is applied only when every site of the group holds the expected bytes (and the two guards match), all
sites or none. The log (`TruUnlockAll.log` next to the plugin) lists what was patched or refused.

## Build and check
    call extras\build_plugin.cmd unlockall TruUnlockAll        (Visual Studio 2022 Build Tools, x86)
    python -I tools/extras_check.py <core tru.exe>             (sites against the exe and the core patches)

## Evidence
- Offline: the 11 sites (9 writes, 2 guards) match the core exe (exe chain stage 49, md5 `817b2ddc`) and the stock
  Steamless exe (`56d1ce2d`); no overlap with any patched core site. Every caller returns `al` or runs
  `add esp, 4; test al, al` right after the call (read in the disassembly).
- In game: not tested yet. To check: on a first-playthrough save, with `Costumes=1`, the outfits are listed and
  PDA -> Revisit Location is available; the chosen outfit is worn in Revisit mode (the level load uses the chosen
  costume only when the revisit flag `+0x1f4` is set); the save file is unchanged before / after; no cheat turns on.
- Hypothesis: the outfit screen and Revisit Location are gated through `unlockable.IsUnlocked` (decided in the
  generalbank / PDA scripts, not read yet).
