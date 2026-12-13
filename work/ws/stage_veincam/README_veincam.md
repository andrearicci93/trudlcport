# Stage 52 `veincam`: the title update's camera on the DLC 2 rock veins (number provisional)

`patch_veincam.py IN.exe OUT.exe` on stage 51 `threadcap` (md5 `6751d4f8532d387b5da06d10d5912eea`), output md5
`c2b13f5faef10b10eae89ae202085c47` (`.tucmb` md5 `1f590bf3c6dc2a7f4e54d253d042ac5d`), 856 bytes changed: 35 `.text`
sites, the `.tucmb` mask dword and the code. Gates: `check_veincam.py IN51.exe NEW.exe NEW.json` (capstone) and
`emu_veincam.py IN51.exe NEW.exe` (unicorn); both take `--out FILE`.

## What the title update (TU) does and the PC 1.1 does not

| Part | TU | PC 1.1 and every chain stage up to 51 | Address |
|---|---|---|---|
| Camera mode on a vein | the class of the tracked box gives markup type 22 (the DLC 2 rock veins) mode `0x3d` = 61 | type 22 -> 1 (the normal mode) | PC `0x5e7db0` (tail `0x5e7e4a`), TU `0x822ac0c8`; its only caller `0x5e8295` in CameraManager::RequestMode `0x5e8210` stores the mode at manager `0xe804f0` +0x58 |
| Settings of the gameplay cameras | own settings id first, else GlobalInfo +0x144 / +0x148, but +0x14c / +0x150 (DTP 21237 / 21238) while the doppelganger flag `[[tracker]+0x1244]` is set | always GlobalInfo +0x144 / +0x148 (DTP 20 / 21) | TU `0x822bc198` (38 calls) / `0x822c61d8` (10 calls); PC inlined 28 + 6 times as a 20-byte block `call 0x5d4080; mov eax, [eax+0x144|0x148]; push eax; call 0x54df80; add esp, 4` |
| Per-mode values | DTP 21237 lists modes 60..63 in its per-mode table (S+0x134 / +0x138: position sets 22194 [76] / [77]) and key 22 in its second table (S+0x13c / +0x140) | DTP 20 (and the retail Xbox DTP 21) have no entry for 58..63: mode 61 there runs only the reset `0x5fee10`, with fewer values than mode 1 (4 records) | apply `0x601d30` -> first entry with the mode `0x5f99f0` -> params `0x5ff080` |

So mode 61 only helps when 21237 is the settings in use, and 21237 is only used while the doppelganger plays and the
DTP is in `generalbank.drm`. The PC GlobalInfo cannot take the two TU ids (the TU inserted them at +0x14c / +0x150, every
later field moved by 8 bytes), so the stage looks them up by number through the game's own lookup `0x54df80` (with the
stage 31 range guard). The doppelganger flag byte is the one stage 8 `tuload` sets at the DLC 2 player init (read by
larabase f36 `0x777dc0`).

## Fix

| Bit (`.tucmb` mask `0x1243000`, byte `0x1243003`) | Rule |
|---|---|
| 24 (`0x01`) | site `0x5e7e4a` (`cmp eax, 6; je 0x5e7e54`, 5 B) -> `jmp 0x1243d90`: class 22 -> `0x3d` when `0x54df80(21237)` is not 0; otherwise (bit clear, other class, DTP not loaded) the replaced compare and on at `0x5e7e4f` = stage 51 |
| 25 (`0x02`) | the 34 blocks -> `call 0x1243dda` (+0x144) / `call 0x1243e27` (+0x148); `jmp short` to the block end; 13 `nop`: with the tracker `[0xfadb58]` not 0, its byte +0x1244 set and `0x54df80(21237 / 21238)` not 0, that record; otherwise the block's own two calls in the same order. ecx / edx are kept (the block clobbered them) |

Without the three TU DTPs in `generalbank.drm` (the upstream tree has none; the data step of the same package adds them)
both parts change nothing and the exe behaves as stage 51. Diagnostics (run time only, 0 in the file, wrap):
`0x1243ff0` type-22 boxes given mode 61, `0x1243ff4` type-22 boxes left at 1 because DTP 21237 is not loaded,
`0x1243ff8` / `0x1243ffc` fallbacks answered with 21237 / 21238. Code `0x1243d90` .. `0x1243e73` (228 B: vein class
`0x1243d90`, Lara camera fallback `0x1243dda`, combat camera fallback `0x1243e27`), free code behind it up to the cells
`0x1243ff0` (380 B).

## Gates (offline)

- `check_veincam.py`: `0x5e7e4a` decodes to `jmp 0x1243d90`, the rest of the class `0x5e7db0 .. 0x5e7e70` byte-equal;
  each block decodes to `call <fallback>; jmp <block end>; 13 x nop`; no branch of the camera code `0x5e0000 .. 0x606000`
  (linear sweep, input and output) lands inside a replaced range; the cave decodes to the expected list; the copy count
  of the block in the whole file is exactly the 28 + 6 sites (the script asserts it); mask `0x3fffffc`; cells 0 in the
  file; every changed byte in a declared range; the stage 38 .. 51 code, the `.tucmb` tables / cells, the getter, the
  lookup with its guard, the flag reader and every other section byte-equal.
- `emu_veincam.py`: nothing stubbed (the getter, the lookup and its guard run as they are); made-up section table
  `0xc36f28`, GlobalInfo `[0xe7ee50]` (+0x144 = 20, +0x148 = 21) and tracker `[0xfadb58]`. Part A: each of the 34 blocks
  from its start to its end x 8 masks x 3 tracker states (none / flag 0 / flag 1) x 5 table states; part B: the class
  tail `0x5e7e4a` with classes 0 .. 40 and 0x100 x 8 masks x 2 table states. Stage 51 gives the retail record / 9 for 4
  and 6 else 1 in every case; stage 52 the same unless the rule above applies; registers other than eax, the stack and
  the cells checked.

## Plugins

- The fork's TruShadowPower `[Camera] DoppelgangerSettings` (default 0) patches the same 34 blocks at run time after
  checking their 20 bytes; on stage 52 the check fails, so by its source it logs "code does not match (a +0x144 fallback
  block) - off" and patches nothing (not run). The stage then does the choice.
- The fork's TruMenu `exe.set ours.tu5e7db0` (the 16-byte in-place variant of bit 24) refuses: its site holds neither
  its old nor its new bytes. `exe.list` shows the entry as replaced.
- The optional extras proposed in #115 (TruQoL 0.1.1, TruFlashShadow): every site `match`, no overlap / near / clash on
  stage 52 (its `tools/extras_check.py`, exit 0).
