# DLC 2 punch switch: the hit lands, then the game crashes in the primitive build

Status: the crash and its call chain are **in game** (two runs) and **offline** (two identical dumps plus
the code). Where the bad word is read from is a **hypothesis** (see the end).

## Result

With the model-point word of PR #109 applied to `dlc2_uo_punch_switch` (DTP 25557, `+0x520`,
`841a3236…` -> `50b4018e…`), Lara locks onto the switch and the punch connects. Within about one second
the game freezes and then exits with an access violation. Two runs, two dumps, identical fault.

The installed DRM was byte-identical to PR #109's "after" file (md5 `50b4018e…`), so this is not a bad
patch: the target-point fix does exactly what the PR says, and it exposes a second, independent fault.
**PR #109 is necessary but not sufficient**: shipping it alone makes this switch crash on hit.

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

## What is still open (hypothesis)

The record word `+0x1c` is `1`. Two data-side candidates remain:

1. The effect track selects a record beyond the list: `+0x38` points at a table whose count (`u16` at
   `+0x34` of the same DTP head) is smaller than the index, so the reader walks into the next block.
2. The word is a material / DTP id that the base game leaves at `0` in this position, so the PC code
   never exercised the "has a material" branch before this DLC 2 record; the id is not resolved to a
   pointer on the way in.

The switch's own object-data DTP (24400) does have a record list at `+0x34`/`+0x38` (count 1, one
0x28-byte record at `+0x130`), but that record holds `+0x1c = 0`, so the crashing record is **not** that
one. The next step is to log `[object+0x38]`, the index and the selected record at `0x535cc0` (or to
compare the effect track with the Xbox `pack11` copy) to tell the two candidates apart.

## Reproducing the check

`work/ws/punch_switch/check_crash.py DUMP [DUMP …]` re-reads the dumps (read-only, uses
`tools/minidump_read.py`) and exits 0 only when every dump shows this fault: `c0000005`, `eip 0x005031ee`,
bytes `8b 48 04`, `eax = 1`. It is a guard against re-testing a different build: any other fault address
or value is reported and the script exits 1.

The dumps themselves are Windows crash dumps and are not part of the repository.
