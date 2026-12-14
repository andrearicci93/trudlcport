# DLC 2 punch switch: the hit lands, then the game crashes in the primitive build

Status: **verified in game** (2026-12-14). The crash and its call chain are **in game** (three runs, the
third on the chain exe) and **offline** (three identical dumps plus the code). The crashing record is
**offline** the `dlc_fx_bloom` DTP 26699 record 3 read at the PC stride: the value is byte for byte the
one the dump shows. The bloom link is no longer a hypothesis: on the same exe and save, replacing only
`dlc_fx_bloom.drm` with the B306 output (`12bf3fff…` -> `f89f1a9e…`) removes the crash and the three
machine-room switches punch; the two final-room switches then needed the second target-point word of
#109 (`dlc2_uo_capsuleadren_switch`, `71b4f0df…` -> `20a83397…`) and DLC 2 was played to the credits.
The dumps still do not contain the process heap, so the loaded record could not be read back from them;
the in-game A/B is what settles it.

## Result

With the model-point word of PR #109 applied to `dlc2_uo_punch_switch` (DTP 25557, `+0x520`,
`841a3236…` -> `50b4018e…`), Lara locks onto the switch and the punch connects. Within about one second
the game freezes and then exits with an access violation. Three runs, three dumps, identical fault.

The installed DRM was byte-identical to PR #109's "after" file (md5 `50b4018e…`), so this is not a bad
patch: the target-point fix does exactly what the PR says. It exposes a **pre-existing data bug** that
only fires once the hit connects: the effect node the hit spawns reads a record list that the PC
conversion left at the Xbox length. The fix for that list already exists (B306_leftovers, #75); the
install used for this test predates it.

## Fault

```
EXCEPTION c0000005  address 005031ee (tru.exe+0x1031ee)  read at 00000005
  bytes: 8b 48 04 = mov ecx, dword ptr [eax + 4]
  eax=00000001  ebx=0574e180  ecx=0574e200  edx=00000000
  esi=008a3730  edi=00000004
```

`005031ee` is inside the constructor of a render primitive. The vtable written by the constructor is
`0x848f14`, whose MSVC RTTI name is `.?AVPCNGAPrimitive@cdc@@` (class `cdc::PCNGAPrimitive`).

The constructor stores its first stack argument at `[record+0x14]` (`00503017`/`0050301a`) and the
faulting sequence reads it back:

```
005031e4  mov eax, [ebx+0x14]     ; eax = arg1
005031ee  mov ecx, [eax+4]        ; AV when arg1 is not a pointer
005031f1  test dword [ecx+0x40], 0x200
```

The render device (`0x8492cc`, `.?AVPCRenderDevice@cdc@@`) passes this first argument itself; it is
not a register the constructor can repair.

## Call chain (PC `tru.exe` 1.1, VA = file offset + `0x400000`)

```
0x546340   submit one effect node: [node+0x30] colour, [node+0x4c] pointer, [node+0x50] flag
  -> 0x53ef30   build colour / position block, call the device slot +0x58
       -> 0x502750   wrapper (reads the device vtable, forwards 7 args as 8)
            -> 0x503fa0   device slot +0x4c (forwards 8 args as 9)
                 -> 0x503990   take 0x80 bytes from the device command ring at +0xfd84, construct
                      -> 0x502ff0   ctor, stores arg1 at [record+0x14]
```

Argument mapping was checked against the dump, not only by reading the code. At the fault the ctor's
nine stack arguments are:

```
1, 0x8a3730, [device+0xfa2c], 1, 0x10010040, 0, 0, <matrix>, <device 0x56f51b0>
```

The first one is the value that crashes, and it is the `[node+0x4c]` field of the effect node: at
`0x546dd8`-`0x546ddf` the node submit function pushes the colour and `[node+0x4c]`, and the wrappers
keep that value in the first argument slot. The same dump slot still holds it (`1`), confirming the
mapping.

## The effect node

`0x535cc0` creates the node (`type 0x85`, update function `0x535c00`) from a 0x28-byte effect
definition record and copies fields straight across:

```
535de8  mov eax, [edi+0x1c]
535deb  mov [esi+0x4c], eax
```

`edi` is `table + index * 0x28`, where `table = [object+0x38]` and `index` is a word of the effect
track (`word [track+2]`) handled at the two call sites `0x547e01` and `0x548615`. The track is walked
by the per-object effect update (`0x5469a0`, dispatched from `0x548c3b`, case `0x85` at `0x548c7b`).

The submit function only draws the node when `[node+0x4c] != 0` (`0x546dd2`), so `0` is the "no
material" sentinel and is skipped safely. Here the record provided `1`, which is not a pointer, and the
primitive constructor dereferences it unconditionally.

## Root cause (offline, exact byte match)

A read-only scan of the 259 installed DRMs finds exactly one record list that is still stored at the
Xbox length: `dlc_fx_bloom` DTP 26699, the list B278 left out because its section has to grow (4
records, section 1 064 bytes). The PC engine still reads it at 0x28 bytes per record:

```
list at 0xa0, count 4, next block 0x130
records (0x24 each) end at 0x130; 4 * 0x28 would end at 0x140
0x130: 32 d8 7c 42  01 00 00 00  00 00 ff ff  81 ff 00 00
```

Record 3 at PC stride starts at `0xa0 + 3 * 0x28 = 0x118`; its `+0x1c` field is the dword at `0x134`,
inside the first bytes of the next block:

```
0x134: 01 00 00 00  =  1   <-- exactly the value the dump dereferences
```

The same record read with the real Xbox length (0x24) has `+0x18..+0x23 = 0` in all four records, and
`+0x1c = 0`, which is the safe "no material" value. The dword at `0x130` is the float `0x427cd832`
(63.2), so the misread record also gets a plausible float at `+0x18`; only the `+0x1c` word turns into
the crash.

The switch's own object-data DTP (24400) does have a correct list (`+0x34` count 1, `+0x38` pointer
0x130, stride 0x28) and that record's `+0x1c = 0`, so the switch's own record cannot produce the
crash. The two other 0x28 reads in the bloom section that also land on a `1` (`k = 10`, `k = 14`) are
past the 4-record list; index 3 is the in-range one.

The `dlc_fx_bloom.drm` installed at the time of the crash runs was `12bf3fff…`, the pre-B306 file.
B306_leftovers (#75, `tools/model_reclist_stride_fix.py`) re-spaces this list to 0x28, widens the
section 1 064 -> 1 080 bytes and moves the later pointers; it was tested in game on 2026-12-11
(loads, no visible change) and again on 2026-12-14, where it removed the crash.

The dumps are Windows minidumps without the process heap (the record at `0x0574e180` is not present),
so the loaded bloom bytes cannot be read back from them. The section has no relocations inside
`0xa0..0x160`, so if the bloom object exists, the in-memory list is the file's list.

## Confirmed in game (2026-12-14)

1. With the chain exe (`rebuild.py catena` on `main` `7d06a81`, md5 `c2b13f5f…`, stage 52; `exe_patches.py
   check` reports profile `b318`) and the B289 bloom data, the same save and switch crash exactly as
   above (`c0000005` at `005031ee`, `eax = 1`, bytes `8b 48 04`). Stages 38..45 are therefore not the
   cause.
2. Replacing only `dlc_fx_bloom.drm` with the B306 output (`12bf3fff…` -> `f89f1a9e…`, produced with
   `tools/model_reclist_stride_fix.py`, byte-equal to the md5 of the B306 commit), nothing else changed:
   no crash, and the three machine-room switches punched.
3. The final room holds two instances of `dlc2_uo_capsuleadren_switch` (DTP 25840 `+0x51c`, the second
   target-point word of #109, `71b4f0df…` -> `20a83397…`). Both carried the seg 1 / TYPE 0 word and were
   not targetable at all; with the word both worked and DLC 2 was played to the credits.
4. Afterwards the remaining 8 DRMs of #109 and the other 2 of B306 were applied on the same install;
   every file reproduced the md5 of its step byte for byte (`356a5089`, `c09d128c`, `6392717c`,
   `962f6f9f`, `82f6a2dc`, `f3a459b3`, `66a12bda`, `9ddf0087`, `66f47950`), and the model-point scan
   reports 0 wrong words and the soundplex scan 0 wrong in 294 DRMs.

B306 and #109 have to ship together: without #109 the punch does not connect (no crash), and without
B306 the effect primitive crashes once it does. Both are already merged in `main` (B306 with #75, #109
as `b618757`), so a build from `main` carries both. The white glow inside the punched column is visible
with the #109 word and is cosmetic (another word of the switch file, not the bloom list).

If a build with both steps ever crashes again, the same counter-check still applies: log at `0x535cc0`
the object, `[object+0x34]` count, `[object+0x38]` table, the index and the selected record.

## Reproducing the checks

`work/ws/punch_switch/check_crash.py DUMP [DUMP …]` re-reads the dumps (read-only, uses
`tools/minidump_read.py`) and exits 0 only when every dump shows this fault: `c0000005`, `eip 0x005031ee`,
bytes `8b 48 04`, `eax = 1`. It is a guard against re-testing a different build: any other fault address
or value is reported and the script exits 1.

`work/ws/punch_switch/check_bloom.py DRM [DRM …]` reads a `dlc_fx_bloom.drm` (read-only) and prints the
record list state: the 0x24 (broken) or 0x28 (fixed) stride, and the `+0x1c` word of every record as the
PC reads it. On the install above it reports record 3 with `+0x1c = 1`.

The dumps themselves are Windows crash dumps and are not part of the repository.
