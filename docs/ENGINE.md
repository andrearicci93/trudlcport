# Engine reference (how the game works)

Detailed reference of the engine behind the DLC port: addresses, structures, byte orders, rules. `docs/FINDINGS.md`
stays the compact list of verified facts and points here for the detail; open questions live in
`docs/INVESTIGATION.md`; `docs/TRU-Knowledge.md` says the same things in plain words.

Chapters are added as topics come; their numbers follow a fixed outline, so gaps in the numbering are expected.

## Conventions

| Item | Rule |
|---|---|
| Level of each claim | **in game** = seen in a running game (say which build); **offline** = proven by a tool, a data comparison (base-game Xbox / PC pairs) or the code; **hypothesis** = read from code or names, not proven. Same words as "Reporting" in `AGENTS.md` |
| PC executable | Steam `tru.exe` 1.1, unpacked, image base `0x400000` |
| PC addresses | absolute virtual addresses (e.g. `0x6ac720`); `[0xfadb58]` = the dword at `0xfadb58` |
| Xbox addresses | `0x82......` = Xbox title update image unless marked *retail* (disc executable) |
| Field offsets | `+0x2c` relative to the object named in the row; `[[a]+b]` = pointer chain |
| Game data | no assets extracted from the game in this file (see `AGENTS.md`); addresses, structures and rules only |

## 2. Containers, sections, ids, relocations

### 2.2 Typed record families (words the learned type-7 table typed wrong)

| Item | PC | Level |
|---|---|---|
| Cause | a DLC DTP without a same-size base twin takes the converter's generic `convert` route: each word is classed by the learned type-7 table (label key + Xbox value shape). Where no base sample reached the field, a coarse key answers and the word gets the right four bytes in the wrong order for the field width (u32 swapped where the field is a u16 pair or bytes, or the other way round) | offline |
| Rule frame | each family below is ruled from base-game Xbox / PC pairs (`tools/typed_family_fix.py proof`, counts pinned); a word is changed only when the PC word is another byte order of the Xbox word, anything else is reported and left | offline |
| Base copies | a DLC DTP whose Xbox payload equals the base Xbox DTP of the same id: the PC payload is the PC base copy word for word; a 36-byte DLC trailer after the payload (ends `cafebabe`) is kept. Base game: 8 979 DTP ids with one Xbox content, every one with exactly one PC content | offline |
| Unit DTP intro data | unit DTP = target of Level `+0x74`; intro records of 0x90 bytes (count `+0xc`, array `+0x10`, object id u16 `+0x50`, data pointer `+0x78`). Intro `+0x7c` is a u32 (595 base intros); intro data blocks have one byte order per (PC object id, block size) over the base intros of four l7 units (10 keys, 181 words); name strings at pointer targets stay raw (1 167 words); the water volume block words `+0x10` / `+0x4c` are u16 pairs (11.1); root `+0xa4` block `+0x90` / `+0x94` follow the unit's base twin (the l7 unit whose Level shares at least half of the non-zero words at the same offset) | offline |
| Unit DTP path table | every other region of the unit DTP labelled by its pointer path from the root; votes from 77 base units with equal intro lists (774 257 samples). One unit held out at a time: exact key 3 wrong of 315 349 decided, wildcard key 21 of 203 862, root `+0x1a4` stride key 0 of 19 526; a key decides only with at least 10 votes of the same zero / non-zero byte shape as the word | offline |
| Uber action argument words | action records of 16 bytes {kind, `+4`, `+8`, `+0xc`} in the node lists of an uber object (object DTP `+0xc8` -> block with magic `0x8080b00b`). Base game: 195 uber DTPs; firm rules kind 6 `+4` raw (the reader `0x4837d0` takes one byte), kind 11 and 20 `+4` s32; kind 2 / 3 `+4` are play-anim requests and not ruled here | offline |
| SoundPlex type 9 records | node type 9: record count byte `+6`, records of 0x1c bytes at `[+8]`; record `+0` is read as a u16 (`movzx` at `0x587ff6` / `0x592728`), so the PC word is the u16 pair of the Xbox word. Base game: 138 DTPs, 934 words, 0 against (128 more read the same either way) | offline |
| B281 | 322 words in 16 DRMs: base copies 206 in 3 (colour ramp DTP 18577 in `dlc_yggdrasil_end` / `dlc_yggdrasil_hall02`, 82 each; DTP 19397 in `dlc_yggdrasil_hall01`, 42; ramp bytes 00 01 02 03 ... swapped as u32), unit DTP intro data 112 in 13 DLC 1 / DLC 2 units (26 of them are water volume words of 11.1), uber action 1 (`dlc2_uo_capsuleadren_switch` DTP 25839 `+0x6c4`), SoundPlex type 9 3 (`dlc1_uo_dragon_slider` DTP 23637). Check / fix: `tools/typed_family_fix.py` | offline |
| Effect | the single words were not measured in game | hypothesis |

### 2.3 Which fields have a byte order the layout tells (`tools/field_types.py`)

Compared: every section of the 297 DLC DRMs made from the Xbox files with the section of the played build, word by
word. "Missed" = a byte order of the Xbox word gives the PC word, but not the one the rule says.

| Section | Rule | Level |
|---|---|---|
| Script (type 8) | the typed walk of `tools/script_conv.py` names every word: type data, functions, bytecode with its operand words, strings; a word it does not reach is a u32. Two additions: the start value of a bool is one byte (word kept), and the first words of the start values of 21 native types hold a u16 pair or bytes (223, 909 and 1654 found after the count here). 2 809 different pairs, 608 288 words, 226 missed (start values of native types with a variable layout, Symbols 219, 221 and 299) | offline |
| Material (type 10) | the layout of 17.1: `+0x00` u16 pair, `+0x4c`, `+0x50`, `+0x70` bytes, vertex input records of 28 bytes with a u16 pair at `+8`, texture record `+0xc` {u8, u8, u16}, every other word a u32. 569 different pairs, 184 416 words, 0 missed | offline |
| Data table (type 7), strings | a pointer target that is printable text up to a NUL keeps its bytes | offline |
| Model data table | pointers at `+0x0c`, `+0x24`, `+0x2c`, `+0x34`. Header u32 up to `+0x64`, u16 pairs `+0x68` .. `+0x70`; `[+4]` segments of 0x40 bytes at `[+0xc]`, u32 but for the u16 pair `+0x34`; behind `+0x24` and `+0x34` two streams of u16 up to the next pointer target (47 000 to 74 000 words each) | offline (17 models; what the streams hold is open) |
| State chart (12.1) | state 0x28 bytes: `+0x00` .. `+0x13` u16; `[+0x18]`, `[+0x1c]` lists of u16. Transition 0x14 bytes: `+0`, `+4` u16 pairs, `[+0xc]` conditions {u16, u16, u16, u8, u8}. Event 0x10 bytes with one pointer at `+0xc`: single bytes. Animation entries 0x24 bytes in one array: `+0x10` u32, `+0x14` {u16, u8, u8}, then bytes; `[+4]` list of {u16, u8, u8} | offline (7 charts) |
| Navigation mesh, map header | 15.1 and 14.1: kept but for the word `[Level+0x68]`; map header `+8` u16 pair, `+0x10` bytes | offline |
| Not known | about 330 000 of 5.7 million words in the data tables the kit still corrects. Many of them are not a matter of layout: the converter typed them by the shape of the value (2.2), so the same field has two byte orders in the build. The installer reads them from `docs/data/section_orders.json`: per section runs of "one u32", "two u16", "bytes", two mixed forms and "first u16 twice", no values (`python tools/section_orders.py 7 20122` shows one section) | offline |
| Lists with an odd count | a state chart's lists of u16 (12.1) are filled up to 4 bytes: 0 on the Xbox, in the build the last index once more in about two of three such lists (447 of the 1 252 760-byte charts of the costumes, 426 of DTP 20212). The count in the state (`+0x0e`) says how many are read, so the filling has no effect | offline; no effect: hypothesis |

### 2.4 How a finished DRM is put together (`tools/pc_layout.py`)

Compared: the section tables, relocation tables and ids of the 297 DLC DRMs made from the Xbox files with the played
build. The k-th section below is the k-th in the file.

| Item | Rule | Level |
|---|---|---|
| Order | the sections in the order of the Xbox DRM without its shader libraries (type 9), then the PC shader libraries by number (`tools/assemble_dlc.py`); a library the port made stands right behind the PC library whose place it takes. 297 of 297 files; three files have a few more sections at the end | offline |
| Which libraries | the ones the materials name (`+0x28` .. `+0x34`), the port's own and the PC libraries those stand behind: 295 of 297 files | offline |
| Table entry | type, flags and load mask are the Xbox values in every entry; sizes are those of the finished section. Version: Xbox value for every type but data tables and scripts; there the version of the PC section with the same number and the same two sizes when the PC DRMs the file already uses hold one, else the Xbox value (44 691 of 45 488 entries) | offline |
| Relocation table | the Xbox table in PC byte order with the section index of external pointers moved by the order above: 44 836 of 45 639 tables byte for byte. The others belong to sections with another layout on the PC (re-authored scripts, meshes, materials with more parameters) | offline |
| Wave size | the samples of an XMA1 sound follow from its frame headers: 512 per frame + 128, minus the counts the first and last frame cut (10 bits each); PC data = 36 bytes per 64 samples, filled up to 32, behind 144 bytes of headers. 2 176 of 2 180 sounds (the other four have another sound in the port) | offline |
| Section numbers | one Xbox number has one PC number: 17 718 numbers, 5 625 of them changed, two with more than one PC number (script 8453, object 857). Names in id fields follow the same numbers. The table: `docs/data/section_numbers.json` (`python tools/section_numbers.py 7 1056` shows one number) | offline |
| Numbers without an id field | data tables also name other data tables in words the relocation table does not list: in the 5 993 different DLC tables that are no copy of a PC one, 106 222 words hold the number of another data table of the same file and carry its PC number in the build, 1 301 hold it by chance. Mostly a pointer or 0 before the word and 0 behind it | offline |
| Start values with a Symbol | the start value of a member of the native types with Xbox Symbol 193, 196, 223, 909 and 1654 begins with {Symbol, u16}: 6 702 words, none against. Blocks further down hold two Symbols in the first word: types 301 (third and fourth block) and 314 (third), 60 different words, two against | offline |
| PC data in the build | an animation, data table, script or material that the PC game holds with the same number and size is the PC one, not the converted one (27 032 of 27 084 such sections). A data table of the base game may have 36 bytes more in the DLC (2.2): then the PC bytes and the converted trailer | offline |
| Pointers into re-authored scripts | where the PC game has another version of a script, pointers of other sections into it go to the function, prototype or member of the same name there (`tools/script_conv.py` `offset_map`). The names do not tell for 15 places of the scripts 63, 87 and 93 (28, 56 or 672 bytes further on). Between two sections that both are PC copies the PC's own table has the place | offline |
| Longer record lists | a data table with the record list of 5.3 grows by 4 bytes per record, filled up to 16; everything behind a record moves, every pointer and id field with it. That is the whole difference in size of the data tables between Xbox and build: 18 different tables grow (Lara's and the doppelganger's models by 256 or 304 bytes), 28 with one or two records keep their size | offline |
| Units and objects | a level names units by their place in `unitlist.txt` (Level `+0x4c`, portal record `+0x84`, start values of the native types with Xbox Symbol 68, 1700 and 4485) and objects by their place in `objectlist.txt` (u16 `+0x50` of the intro and marker records). The PC lists have other places: units from 88 on are one higher, objects follow 17 stretches of one shift each | offline |
| Texts in scripts | the number of a text (7.3) follows five stretches: + 22 from 30 on, + 41 from 441, + 301 from 982, + 77 from 1178, + 3 885 from 1286. The word 8 bytes behind it is 0 on the Xbox and the u16 pair {0, 1} on the PC in every uitext | offline |
| Changed words | what is left and the same in every file with the section is in `docs/data/section_fixes.json` (`python tools/section_fixes.py 7 2513` shows one section): words with a number no field tells, words the Xbox section holds at another place (the parameters of a material: the PC shader reads them in another order; only the place is in the table), slots of textures, sizes in scripts, corrections of the port (`docs/DATA_FIXES.md`) | offline |
| Symbols | one Xbox Symbol has one PC Symbol: 5 978 Symbols in 764 558 fields, one field against it. Above 16348 all 3 191 are 480 higher; the 2 787 below fall into 238 stretches with the same shift | offline |

## 3. Main loop and global state

### 3.1 CPU count at start-up: more than 31 logical CPUs (stage 51 `threadcap`)

| Item | PC | Level |
|---|---|---|
| Call | WinMain `0x479c80` calls the CPU topology count `0x4a21d0` once (`0x47a0bb` -> `0x4a28e0` -> `0x4a2904`), before anything else is loaded; afterwards WinMain pins the main thread to CPU 0 (`0x47a0c9` `SetThreadAffinityMask(GetCurrentThread(), 1)`) | offline |
| Masks | `GetProcessAffinityMask(GetCurrentProcess(), &process [ebp+0x7c], &system [ebp+0x78])` at `0x4a2238` (`call [0x83e0a8]`, the only use of that import); unequal masks -> returns 8 at once (`0x4a2244`), which is why `start /affinity FFFF tru.exe` works around the crash | offline |
| Loop | `mask = 1 << i` while `mask <= system` (`0x4a2270`, unsigned): `SetThreadAffinityMask(GetCurrentThread(), mask)`, cpuid, one byte per CPU into the 256-byte stack arrays `[ebp+edi+0x284]` (`0x4a235d`) / `[ebp+edi+0x184]` (`0x4a23e8`), a text per CPU appended at `0xa03a90`; after the loop the process mask is restored (`0x4a2477`) | offline |
| Fault | the step `0x4a2455` `mov eax, 1; mov ecx, edi; shl eax, cl` shifts modulo 32: after bit 31 the mask is 1 again and never 0. With bit 31 set in the system mask (a 32-bit process on a PC with 32 or more logical CPUs sees `0xffffffff`) the loop does not end and `0x4a235d` writes past its stack array: start-up crash `0xc0000409` (stack cookie). Up to 31 CPUs (`0x7fffffff`) the step `0x80000000` exceeds the mask and the loop ends | offline (unicorn: the loop of stage 50 overruns with every mask that has bit 31); in game: the crash on a PC with 36 logical CPUs (dumps at `tru+0xa235d`) |
| Worker pool | `0x4a28e0`: workers = CPU count - 1 (or `[0x890708]` when >= 0); pool `0x4a2680(n)`, handles at `0xa039f0[i]` (room for 32). With the masks capped at run time to 25 or more CPUs the first level load hangs (24 workers created, 20 alive); 8 / 16 / 24 CPUs load, and more workers loaded no faster | in game (run-time cap in a plugin, PC with 36 logical CPUs) / why the workers end: not traced |
| Fix | exe chain stage 51 `threadcap` (`ours.threadcap`, B317 provisional, on stage 50 `continue`): site `0x4a2238` -> `call 0x1243cf0; nop`; the cave calls the real API through `0x83e0a8` and, when it succeeded and bit 23 of the mask `0x1243000` is set (default 0x7ffffc -> 0xfffffc, tested in byte `0x1243002`), each mask with bit 31 keeps its lowest 8 set bits of bits 0..30 (`0x1243d55`); at most 31 CPUs: unchanged. Cells `0x1243104` (count) / `0x1243108` / `0x124310c` (masks before). Gates `check_threadcap.py` 34 / 34, `emu_threadcap.py` 1299 / 1299 (stage 51 `6751d4f8`) | offline; not played |

## 4. Units, streaming

### 4.1 Unit light records

| Item | PC | Level |
|---|---|---|
| Layout | unit DRM: Level (section 0) `+0x74` -> unit DTP {`+0` u32 count, `+4` pointer list, `+8` first record}, records of 0xe0 bytes in a row. `GetLight` `0x5c03c0` = `[[[unit+8]+0x74]+4][i]` (caller `NtLight::Start` `0x4ac269`), `RelocateUnit` `0x5c6210` walks them, `0x5c6530` builds a light from one record | offline |
| Field widths | `0x5c6530` reads `+0x50 .. +0x53`, `+0x54`, `+0x5c` / `+0x5d`, `+0x6c`, `+0x88` / `+0x89`, `+0x8c .. +0x8f`, `+0x94 .. +0xa3`, `+0xa6` / `+0xa7`, `+0xa8 .. +0xb7`, `+0xd4` as single bytes; f32 at `+0x4c`, `+0x58`, `+0x60 .. +0x78`, `+0xc4 .. +0xcc`; u32 at `+0x0`, `+0x40`, `+0x48`, `+0x90`, `+0xbc`, `+0xd0`. So the 16 words `+0x50`, `+0x54`, `+0x5c`, `+0x6c`, `+0x88`, `+0x8c`, `+0x94` .. `+0xb4` (step 4), `+0xd4` keep the Xbox bytes in place | offline (code) |
| Rule | PC word = Xbox word for these 16 fields. Base game (Xbox title update / layers vs PC patch / bigfile, records paired by index): 79 units, 573 records, 9 168 field words - 9 167 are the Xbox bytes (3 238 of them informative, i.e. not equal to their u32 or u16-pair swap), 0 byte permutations, 1 of another value (re-authored on the PC: `l3_caverns_start` record 9 `+0xd4` 1 -> 0); 2 units list another record count and are not paired (`tools/particle_light_bytes_fix.py proof`) | offline |
| DLC data | B281: 2 words swapped as u32 - `dlc2_treasure_room_cine` record 5 and `dlc_level2_start` record 2, `+0xa8` Xbox `00000001`, PC `01000000`: the build reads byte `+0xa8` = 1 instead of 0 and byte `+0xab` = 0 instead of 1. `fix` writes the Xbox bytes; the colour word `+0x50` is also written when it is no byte order of the Xbox word (none in B281) | offline |
| Effect | which light setting bytes `+0xa8` / `+0xab` hold is not known; whether the two lights look different in game was not checked | hypothesis |

### 4.2 UnderWaterRay records (underwater light rays)

| Item | PC | Level |
|---|---|---|
| Layout | unit DTP root `+0x160` u32 count, `+0x164` -> that many records of 0x100 bytes. Unit init `0x5d4ab0` calls `0x6da130`, which gives each record an `UnderWaterRayDrawable` (vtable `0x85d5c4`, stored at record `+0xe8`) | offline (code) |
| Record `+0` | {u16 intro id, u16 0}: read at `0x6d7585` (position helper `0x6d7510`) and `0x6d98c6` (per-frame update) when record `+0x84` bit 0 is clear: `INSTANCE_Find` (`0x5b3950`, ids < 0x4000 through the table at `0xd99000`, filled from intro uid `+0x58` at birth) -> the rays follow that instance's position; NULL -> the record's own position `+0x40` plus the unit offset | offline (code) |
| Base game | 27 units, 84 records, Xbox / PC counts equal: every record of a unit holds the same id; PC = Xbox id renumbered as an intro id in 84 / 84 (`tools/unit_intro_id_fix.py proof`, rule `unitid`). Only `l4_pool` (5607) names an existing instance | offline |
| DLC data | B286: 20 record ids wrong (Symbol-map value in records 1-2 of `dlc_dungeon`, `dlc_dungeonhallb`, `dlc2_machine_room` and record 1 of `dlc_dungeonhalla`, `dlc_water_wheel`; `dlc_dungeon` records 3-14 swapped as a u32, the u16 reads 0). Fixed by rule `unitid` | offline |
| Effect | no DLC ray id, right or wrong, is an intro or marker uid of a DLC unit, so `INSTANCE_Find` returns NULL either way: no visible change expected | offline + hypothesis (not seen in game) |

### 4.3 Stream unit table and unit DRM

| Item | PC | Level |
|---|---|---|
| Stream unit table | `StreamTracker.StreamList` `0xdbab40`, 32 entries of 0xd8 bytes: `+0` s32 unit id, `+4` u8 state (0 free, 1 loading, 2 loaded, 4 dumping), `+5` overlay, `+6` u16 flags (1 resident: parked at (32000, 32000, -32000), never connected; 8 WaitForUnit reload; 0x40 FinishLoad; 0x80 became main; 0x800 main at finish), `+8` Level pointer, `+0xc` name[128], `+0x8c` load object, `+0xa8` needed stamp, `+0xd4` overlay parent. Lookups: by id `0x5c1b50` (state 2 only, no null test), by name `0x5c1b90` | offline (code) |
| Unit DRM | section 0 = Level. `+0` Terrain (`+8` / `+0xc` terrain groups of 0x50 bytes, `+0x10` current group); `+8` / `+0xc` classic markup list; `+0x2c` flags (0 in every DLC unit); `+0x34` render terrain list; `+0x60` NavPower image; `+0x68` 3D NavPower image; `+0x70` environment block (fog, underwater, colour tables, ambience; `+0x294` u16 default costume object; `+0x2b4` -> unit info DTP {`+0` / `+4` default gear list DTP ids, `+8` u16 default checkpoint intro index, `+0x90` u8 level byte: base 0, DLC 1 10, DLC 2 11}); `+0x74` unit DTP (intros `+0xc` / `+0x10`, 0x90 bytes each; markup `+0x2c` / `+0x30`; portal records `+0x98` / `+0x9c`, 0x40 bytes); `+0x80` origin | offline |
| Portal record | Terrain `+2` count, `+4` array of 0x100 bytes: `+0` name, `+0x82` own id, `+0x84` destination unit, `+0x90` / `+0xa0` box, `+0xb0` .. `+0xe0` quad, `+0xf0` normal | offline |
| Unit list | `unitlist.txt` lists 119 units (l1 .. l7 = 23 / 16 / 9 / 11 / 6 / 6 / 13, DLC 1 = 12, DLC 2 = 11, other DLC starts 4). `dlc_level1_left` / `dlc_level1_right` and `dlc_level3_start` .. `dlc_level6_start` are listed (also on the Xbox) but exist in no archive (PC bigfile / patch, Xbox layers / TU, DLC packs); generalbank script 104 adds a mission slot only when its DRM is found, so slots 3 - 6 are never shown (four unused retail DLC slots; their preview images and texts "DLC Mission 3..6" are placeholders) | offline |
| DLC 2 portal graph | `dlc_level2_start` -> `dlc_yggdrasil_hall01` -> `dlc_yggdrasil_hall02` -> `dlc_yggdrasil_end`; the `dlc2_*` rooms form a separate ring that the game reaches by script, not through a portal of the front units | offline |

### 4.4 Unit change and level load

1. `SIGNAL_CollideInstanceListWithSignals` `0x5d2e50` sweeps old position (`+0xc0`) -> new position (`+0x20`); only signals of the instance's current unit (`+0xe0`) count.
2. `SIGNAL_HandleStreamLevel` `0x5d2aa0` ("Hit stream portal in %s to %s"): target = portal `+0x84`; if the target is not loaded and the instance is the player it waits with `Sleep(5)` (for ever if the target is in no slot).
3. The game loop (`0x5dfc88`) compares `[0xe7f148]` with player `+0xe0` -> `INSTANCE_Post(player, 0x39)` -> `STREAM_MoveIntoNewStreamUnit` `0x5c1bf0`, which tells `TRScriptUnitManager` `0xa13eec` and calls `STREAM_LevelLoadAndInit` `0x5d30d0`.
4. LevelLoadAndInit: MarkUnitNeeded `0x5c1d20`, DumpAllUnitsNotNeeded `0x5d1a10` (no player exception), RelocateWorld `0x5cbe90` by the new origin, RelocateUnit `0x5d10d0`, LevelLoadAdjacentUnits `0x5d2940` (portal records, flag byte `+0xb` bit 0 = auto-load).
5. `STREAM_LoadLevel` `0x5d23f0`(name, portal, flag): portal NULL = main load (sets GameTracker `+0x38`, `[0xe7f148]` = -1); no free slot -> returns entry 31 without loading.
6. FinishLoad `0x5d1cd0` subtracts Level `+0x80` from the intro positions -> ConnectStreamToStream `0x5d13e0` (relocates only against the main unit; offset = difference of the portal `+0x90` points; `SceneLayer::HookPortal` `0x5cf070`).

| Item | PC | Level |
|---|---|---|
| Level change request | `GAMELOOP_RequestLevelChangeByName` `0x5df8c0`(name, GameTracker, doneType): ignored while `+0xb9` is set. `0x5df760`(doneType) sets `+0xb9` = 1 and `+0xb8` = doneType; only main state 1 serves it (`0x5e0050` -> `0x5dab40`; doneType 2 -> main state 10, 4 / 5 / 6 / 7 / 9 / 10 -> state 2, 11 -> state 6); `+0xb9` = 0 only at the start of main state 2 (`0x5de864`) and in the save load `0x7743c0`. In the front end (state 10) a request is never served | offline (code) |
| Mission start (generalbank script 104) | `uigamedata` f22 = `0x4a0f10` (byte `0xa039b8` = 1), f27 = `0x77e170`; `0x5dfb20` copies the unit name -> RequestLevelChange or main state 2 itself. With its 4th argument 1, f27 calls `0x556940(0)` (new game data), which zeroes the chosen costume words `+0x210` / `+0x20e` / `+0x20c` of the game data `[0xc59264]`; f27 puts back the tailoring fields and other blocks, not these words, so the next level load takes the unit's own default costume (a DLC 2 unit: the doppelganger player). A plain `RequestLevelChangeByName` never runs that block: the chosen costume stays | offline (code) |
| Xbox mission start | always `MainTracker_UILoadLevel` `0x8247d818`, which also resets the chosen costume | offline (code) |
| Load entry | `0x5dded0`(unit name, GameTracker): dumps the units (`0x5c1410`), waits for the loader, `STREAM_LevelLoadAndInit`; callers `0x5de2c1` (main state 2) and `0x5de9a0` (`uigamedata` native) | offline (code) |
| Unit without data | `STREAM_LoadLevel` has no exists test (only `STREAM_LoadOverlayUnit` `0x5d2610`, "%s does not exist"): a missing unit DRM ends in the fatal box "Can't open file pc-w\<unit>.drm" and the game exits | offline (code) |
| Death restart request | Lara's death state calls `0x6f55a0`: stream flags `[0xe7f0b8]` \|= 0x80000 (its only writer), player tracker `+0x968` / `+0x960` \|= 0x8000, health `+0x628` = 0. The in-game frame serves it at `0x5dfcba` (only while stream flag 0x1000 is clear): clears the bit, then `0x5d44e0` = byte `[0xe7f1f1]` != 0 and the checkpoint's unit (game data `[0xc59264]+0x10`) loaded -> `0x5de480` in place, else `0x5df760(6)` (a full load). Xbox TU twins: `0x82457700` (= `0x6f55a0`), in-game frame `0x822995a8`, in-place reload `0x82298ef0` | offline (code) |
| Reload after death (in place) | `0x5de480`: removes the instances of every loaded unit (`0x5c1c70` + `0x5d1060`), `SAVE_RestoreGame(0)` (`0x5de537`), `STREAM_LevelLoadAndInit` (`0x5de6a8`), wait loop `0x5de6c1` .. `0x5de6f2` (at least 3000 ms and the loader idle, does not wait for unrequested objects), player spawn `0x5d40c0`. The units and their sections stay loaded; only a full load (doneType 4, 6 with the checkpoint's unit not loaded, 10 = save load) dumps every unit | offline (code) |
| Textures follow the main unit's cell | every in-game frame `0x5e0032` calls the cell streaming set `0x5b8fc0`(main entry, player `+0x20`): the cell is looked up in the main unit's scene only; no cell -> the old stream group set stays. A player moved into the geometry of a loaded neighbour unit without crossing a portal gets no cell of that unit, so its stream groups (materials, textures) are never requested (seen in game: a DLC 2 room stayed dark until Lara walked through the door) | offline (code) + in game (fork build) |
| Timings | portal hop about 0.04 s, `dlc_yggdrasil_hall02` load 1.15 s | in game |

### 4.5 Limits of the loaded and visible set

Nothing in this section was tried in game.

| Item | PC | Level |
|---|---|---|
| Slot table | `0xdbab40` .. `0xdbc640`, 32 x 0xd8 in `.data`; every walker carries the end as an immediate. Table full -> `0x5d24fa` returns the last tested entry (31), nothing is requested, no message. Largest level 23 units, so 32 is enough for one level (overlay units also take entries) | offline (code) |
| Dump rule | only at a main-unit change: `STREAM_LevelLoadAndInit` raises the stamp `[0xe7f0a8]`, marks every portal target of the new main unit and the unit itself, then `STREAM_DumpAllUnitsNotNeeded` dumps every entry with an old stamp and flag bit 0 clear. No distance, no zone: only the portal graph | offline (code) |
| Kept units | a unit is moved only by `RelocateUnit` `0x5d10d0` (new main unit, and from `ConnectStreamToStream` for the neighbours of the new main unit); `RelocateWorld` moves globals only. A unit kept by force that is no neighbour of the new main unit stays in the old frame | offline (code) |
| Connect | `ConnectStreamToStream` connects only to the main unit unless the new unit's Level `+0x2c` has bit 0x100000 (0 in all 36 units read) | offline (code) |
| Far plane | per frame `0x5c7ca0` takes the fog values of the camera's unit (getter `0x5c1f50`), blended by the entry weights `+0xa4`: environment `+0x38` = camera far plane (`[0x8aa764]` -> projection `0x5129d0`), `+0x3c` = fog end (0 = far plane), `+0x40` = fog start; the blended fog colour is also the clear colour, so behind the far plane the picture is the fog colour (black for fog 0 0 0). FinishLoad copies the values to entry `+0x94` / `+0x98` / `+0x9c` / colour `+0xa0`; byte `+0xa3` != 0 makes the getter use the entry copy | offline (code) |
| Far plane values | DLC 1: `dlc_caverns` 18 963, `dlc_caverns_hall` / `dlc_level1_start` 20 000, `dlc_dungeon` 25 284, `dlc_pillory` / `dlc_water_wheel` 94 817, `dlc_watertunnel` 316 056; DLC 2: `dlc_level2_start` 63 211, `dlc_yggdrasil_hall01` 47 408, `hall02` 647 914, `dlc_yggdrasil_end` 632 111; base `l7_monastery` 20 000, `l1_seatop` 316 056 | offline |
| Stream groups | `0x5b8fc0`: on a cell change every group entry's keep byte `+8` = 0, the collect `0x5b8e80` sets it again, entries left at 0 are removed (`0x5b90c0`); load `0x5b8dc0` -> `0x5c0240` | offline (code) |
| Fixed pools | object tracker `0xdb7400`, 204 x 0x24 ("Out of objecttracker space!"); buffered intros 0x800 (table `0xc57258`); saved unit state arena 0x140000 | offline (code) |
| Main game heap | manager `[0xcd9cac]`, `+0x4c` = the main heap (`OSHeapWithSmallPoolAllocator`, vtable `0x851a0c`; alloc slot `+0x34` `0x597430`, aligned `+0x60` `0x5997b0`). Its state reserves **one region of 0x10000000 bytes (256 MB)** (`VirtualAlloc` MEM_RESERVE at `0x59a092`; failure: "Unable to reserve %dMB of address space.") and commits on demand. A failed allocation gives "ERROR: Out of memory requesting %d bytes ... (%d total free ...)", where "total free" also counts the uncommitted reserve and every fragment | offline (code) |
| Out of memory in DLC 2 | two crash dumps after many unit changes in one session: the request was a `PCRenderTerrain` buffer (ctor `0x511240`, resolver `0x551f30` type 24) for the whole terrain section of a stream group: section 26684 (`dlc2_machine_room_machine_room_all`, 18 576 752 bytes) and 25113 (`dlc2_goo_room_goo_room_all`, 18 239 056 bytes; the Xbox section has the same size). Free 30.5 / 45.4 MB in 202 / 171 blocks, the largest 11.9 MB: fragmentation of the fixed 256 MB heap, not a full address space. Other DLC 2 terrain sections are at most 11.45 MB, DLC 1 / base at most 5.9 MB | offline (2 dumps, fork build) |
| Heap over a session | DLC 2 on 2026-12-22 (fork plugins, Proton): the largest block the heap could still give was 88.2 MB at `dlc_level2_start`, 79.5, 72.5, 72.5 (halls 1, 2, end), 41.7 (ceremony room), 33.6 (hall to the goo room), 16.2 MB (goo room), with 168 -> 213 MB in use; the machine room then asked for 18 576 752 bytes. 1.16 GB of address space were free | in game (one session, log) |
| Fix | exe chain stage 53 `heap512` (`ours.heap512`, B323 provisional, on stage 52): both constants of the constructor `0x59a050` (`0x59a093` reserve, `0x59a0a5` state `+0x438`) 0x10000000 -> 0x20000000. All readers of the size go through `+0x438`: growth limit `0x597fae`, text of a failed reserve `0x59a0bf`, getter `0x5972c0` ("total free", budget of the small heap). Commit stays on demand (`0x597ffe`) | offline (static, unicorn); not played |
| Leak or fragmentation | the session above shows both more memory in use and free pieces that are too small; whether a part of the growth is a leak is not known | open |
| Loaded animations | table `0x8c1240`, 3000 x 8 B {u16 references, s16 section id, pointer}; hint of the next free entry `0x8c1210`, count of inserts `0x8c1238`. Insert `0x433fb0` (does not test the end), lookup by id `0x434050` (-1 = not found), section handler `0x54dc50` -> `0x438f10`, copy `0x54dc90`, release `0x434010`, clear `0x4340f0`; the objects keep the entry number as s16 (`0x434090`) | offline (code, unicorn) |
| Animations per file | Lara and every outfit the same 1744; `doppelganger_casual` 1361, no id in common with Lara; the rest of four DLC levels 837 to 912, of three base levels 561 to 733 | offline (DRM section headers) |
| Both players at once | a DLC 2 save (`dlc2_machine_room`) loaded while DLC 1 (`dlc_dungeon`) was played: the old level is gone, Lara's 1744 animations are still loaded. 3000 of 3000 entries in use, hint 3920, 920 entries of `doppelganger_casual` written behind the table over `0x8c7000` .. `0x8c8cc0`, then `0xc0000005` at `0x8148fa` | in game (crash dump of 2026-12-24) |
| Fix | exe chain stage 54 `animcap` (`ours.animcap`, B328 provisional, on stage 53): the table moves to its own section `.tuanm` (`0x1245000`) with 6000 entries | offline (static, unicorn); not played |
| The other way round | DLC 1 save loaded while DLC 2 is played: the same sum, so the same crash is expected | hypothesis |

### 4.6 Coordinates and scale

| Item | PC | Level |
|---|---|---|
| Live position | data position - Level `+0x80` + P; P = 0 for the player's unit, the portal difference for a neighbour | offline (memory dump) |
| Feet | instance `+0x20` is at Lara's feet; the trigger test point is `+0x20` + (0, 0, 200) | offline |
| Scale | about 290 units per metre (280 .. 310; Lara's bind mesh is 511 units high); older notes with "100 = 1 m" are off by about 3x | hypothesis |

## 5. Objects and instances

### 5.1 Particle records of the object data

| Item | PC | Level |
|---|---|---|
| Layout | object section (type 11) `+8` = id reference to the object data DTP (type 7); in it `u16 [D+0x0c]` particle records of 0x17c bytes at the internal pointer `[D+0x10]` | offline |
| Readers | the emitter set-up (`0x5442b9` ff., `0x5453a5`) reads byte and u16 fields of a record one by one; `+0x148` = {u8 animation, u8, u16 spawn bits}. A `+0x148` swapped as u32 (`dlc2_uo_goo_drips_spawned`: animation 65 on an object with 5) crashed at `0x442e62` | offline (the crash was seen in game, an older build of ours) |
| Rule | per record word offset (`+0x000 .. +0x178`, step 4) the byte class = the permutation that turns the Xbox bytes into the PC bytes (s32, s16, u16u8u8, u8u8u16, raw), calibrated on the base objects (PC object list ids 1..821, Xbox layers vs PC bigfile): 471 objects, 11 032 records; an offset is ruled when it is no relocated slot and >= 20 informative samples (exactly one class fits) all agree - 66 of 95 offsets (52 s32, 6 s16, 3 u8u8u16, 5 raw), 328 877 informative samples, none against. Computed at run time (`tools/particle_light_bytes_fix.py proof`) | offline |
| DLC data | B281: 8 words - `dlc1_uo_raft_bridge` DTP 20763 and `dlc1_uo_raft_bridge_spawned` DTP 23465, records 1 / 2 / 3 / 5 `+0x004` (raw on the base): Xbox `41010000`, PC `00000141` (swapped as u32). `fix` sets a word only when its PC bytes are another order of the Xbox bytes, never a relocated slot, in every copy of the DTP (the engine loads the first) | offline |
| Effect | what bytes `+0x004` / `+0x005` select is not known; whether the raft bridge particles look different in game was not checked | hypothesis |

### 5.1.1 Texture lists of the object data

| Item | PC | Level |
|---|---|---|
| Layout | in the object data DTP (5.1) `u16 [D+0x64]` groups at the internal pointer `[D+0x68]`, each `{u32 n; u32 texture id[n]}`; the ids are kind-A id references of type 5, the counts are never relocated | offline |
| Reader | after an object load `0x54e89c` calls `0x52b360`, which masks texture ids of the object data with `0x1fff` in place (particle records `+0x110`, five more record arrays, then every id of these groups); the group walk trusts `n` | offline |
| Fault | a count left in Xbox byte order (4 -> `0x04000000`) makes the walk write past the section: AV at `0x52b4a0`. B288 / B289: `dlc_fx_cine_thrall_death` DTP 20369, group 4 of 7 (the word was padding in the pack10 copy); crash entering `dlc2_ceremony_room` and on resuming a save there | in game 2026-12-09: crash with and without plugins; with the count fixed the save resumes, no crash |
| Rule | `texcount` (`tools/texlist_count_fix.py`): n must equal the run of type-5 references after the count word; a byte-swapped n equal to the run is fixed, anything else stops. B287: 598 groups, all equal; B289: 1 to fix; B290: 601 equal | offline |

### 5.2 Object and anim event lists

| Item | PC | Level |
|---|---|---|
| Record format | both list kinds: records {`+0` u16 h (bits 0-1 kind, bit 2 skip, bits 4-9 id, bits 12-15 payload words), `+2` s16 frame (anim lists), `+4` u8 event type, 3 bytes, `+8` payload of (h >> 12) * 4 bytes}; next record at rec + (h >> 12) * 4 + 8, end at u16 h = `0xffff`. Every paired base list walks with the same records on both sides (324 object lists, 13 483 anim lists) | offline |
| Object event list | the DTP an object section (type 11) names at `+4` (id reference to type 7), walked from byte 0 at instance init (`0x5ba480` -> `0x5ba000`); after the terminator follow the sound structs the kind-0 records point to, each holding the list DTP's own id (PC: the u32 of the PC DTP id, 657 of 657 base words) | offline |
| Anim event list | a type-7 DTP that starts with a u32 0, walked by the anim player (`0x5b26c0`) | offline |
| Kind handlers | kind 0 -> `0x5b99c0`: payload byte 0 = 0 passes the u32 pointer at payload `+4` to the emitter `0x5935d0`; 1 passes the u32 at payload `+8`, a section id, to `0x5953e0` (looked up by `0x54df80` = `[0xc36f28 + 4 * id]`). Kind 1 -> `0x547b40`: `movzx eax, word [esi]` (u16 sub type at payload `+0`), `dec`, `jmp [eax*4 + 0x54872c]`; sub `0x32` (`0x5486b2`) reads payload word 1 with `mov eax, dword [esi + 4]` and passes it to `0x535eb0` -> `0x54df80`: one u32 section id | offline (code) |
| Rule | per record word the key (kind, payload words, word index; payload byte 0 from word 2 on; for kind 2 with one payload word also the u16 event type) has the byte class (u16 pair, u32, raw, u8u8u16, u16u8u8) that fits every base word of that key; header word 0 {u16 h, s16 frame} and the terminator are u16 pairs (every header key fits u16 on the base). Base game (Xbox layers vs PC bigfile, 1 054 pairs): object lists 22 keys, 11 271 words (8 653 informative), all with a class; anim lists 118 keys, 633 456 words (428 391 informative), 106 with a class; 0 against. Computed at run time (`tools/object_event_lists_fix.py proof`) | offline |
| Taken from the reader | the sub `0x32` id word is the u32 of the Xbox word, although its key (1, 2, 3, 0) is a u16 pair on the base (no base record of sub `0x32` holds an id; one anim word, value 0). A class rule alone turns such an id into its swapped halves (`0x688c` -> `0x688c0000`). The kind-0 section id of 8-word records (key (0, 8, 4, 1)) has no class (the PC renumbers base ids): only a u16 pair of an id <= `0xffff` is set to the u32. A word whose key allows two classes that give different bytes for it is left | offline |
| DLC data | B281: object lists 0 words - the six sub `0x32` id words (`doppelganger_casual` DTP 20172 `+0xc58` / `+0xc68`, the four DLC 2 thralls `+0x39c`) already hold the u32. Anim lists 2 words in `doppelganger_casual`: DTP 22271 `+0x1c` (kind 2, event type 14: Xbox `000e0009`, PC `000e0900`) and DTP 24382 `+0x12c` (type 13: Xbox `000d0008`, PC `08000d00`); base class u16 pair (242 / 241 base words). `fix` sets a word only when its PC bytes are another order of the wanted bytes | offline |
| Effect | the u16-halves form of a sub `0x32` id faulted in `0x54df80` in an older build of ours; what the two kind-2 events of type 13 / 14 do, and whether their wrong order shows in game, was not checked | in game (the fault, our build) / hypothesis (the two events) |

### 5.2.1 Records of known kinds, reached another way

`tools/record_words_fix.py` names a word by its record kind and its place in the record and takes the byte order from every
base-game record of that kind (`proof`: 1.6 million judged base words, 0 against). Words that were wrong in B289 + the later
data steps, without the sound leaves (18.1):

| Record | Where | Words | What the PC read | Level |
|---|---|---|---|---|
| Record lists of a level unit: root `+0x6c` (0x60 bytes), `+0x1a4` (0x100), `+0x1e4` (0x70), `+0x11c` -> `+0x50` (0x60), `+0x124` -> `+0x64` (0x50) | 10 units; `dlc_level2_start` 7, `dlc2_hall_ceremony_goo` and `dlc_yggdrasil_end` 4 each | 28 | elements of a direction matrix as huge numbers (`dlc_level2_start` `+0x5d4` 3.4e34 instead of -0.002, `+0x604` -7.6e20 instead of -5861), three colours `ff000000` turned round, fourth values of a row that are noise on both sides. What the lists behind `+0x11c`, `+0x124` and `+0x1e4` are is not known | offline |
| Camera shake table: 0x3e0 bytes, seven curves of 128 single bytes, each with three f32 behind it | `dlc2_goo_room` 24307, `dlc2_machine_room` 26736 / 26840, `dlc_yggdrasil_hall02` 26008 | 18 | four steps of a curve in another order: a jerk in the shake | offline |
| Curves of 256 single bytes (table of 0x31c0 bytes) | DTP 26697 of `dlc2_uo_capsuleadren_switch` and `dlc2_uo_punch_switch` | 4 | as above; what uses them is not known | offline |
| Melee records behind a named one (13.5), record `+0x5c` of a tune (13.1), event lists behind a section number | the four DLC 2 thralls | 17 + 2 + 6 | the melee records are named by nothing, so they have no effect; the others: not known | offline |
| Intro blocks by their first word, sound tree node of type 0 | `dlc2_hall_ceremony_goo`, `dlc_dungeon`; `dlc1_uo_raft_bridge_spawned` 21223 | 2 + 1 | 2.0 as nearly 0; a flag byte as 0; {0, 3} instead of {3, 0} | offline |
| Table 25114 `+0x100` .. `+0x1ff`, single bytes | `doppelganger_casual` and the four thralls | 300 | 240 of the bytes are the curve of the base table PC 836. The Xbox bytes of these files are an even curve (41, 42) | offline; effect not known |

### 5.2.2 Single words, found by comparing two conversions

Two conversions of one Xbox file differ where one of them guessed. `tools/compared_words_fix.py` holds the places of such a
comparison and reads from the base game what belongs there (`proof`: nothing against). Words that were wrong in B289 + the later
data steps, without the ones of 5.2.1:

| Place | Words | What the PC read | Evidence in the base game | Level |
|---|---|---|---|---|
| `doppelganger_casual` 20212 `+0x2e460` .. `+0x2e690`, first field {u16, 0} of ten 0x28-byte records | 10 | 0x5a00, 0x5c00, 0x3100 instead of 90, 92, 49 | 13 words with these values and at least 8 of 12 equal neighbours, all u16 | offline; what the records are is not known |
| 20212 `+0x2e994`, `+0x2f254`, `+0x2f2d8` | 3 | {11, 0} instead of {0, 11}; two flag bytes one place too early | the same Xbox word at the same way of pointers in Lara's own table | offline |
| 20212 `+0x33b30` | 1 | 0x8000 instead of 0x80000000 | 151 words with at least 6 equal neighbours | offline |
| `doppelganger_casual` 26869 `+0x474` | 1 | first byte 0 instead of 5 | 12 words with at least 10 equal neighbours | offline |
| `dlc1_uo_water_wheel` 20788 `+0x120` | 1 | the last two letters of a name turned round | 30 words with at least 8 equal neighbours | offline |
| `fx_waterwheel_fsfx` 23464 `+0x20` | 1 | 1.0 as almost 0 | 251 words with at least 6 equal neighbours | offline |
| `dlc2_uo_goo_upcolumn` 25235 `+0x420` | 1 | 0x70000 instead of 7 | 22 words with at least 8 equal neighbours | offline |
| `dlc2_uo_runes_ceremony` 26600 `+0x134` | 1 | {7, 0} instead of {0, 7} | this place in the other models, all u16 pairs | offline |
| Script 3581 ("skip the cutscene?") `+0xc88`, `+0xc98` in seven DLC 2 rooms: one-element UI paths {u16 Symbol, 0} | 14 | Symbol 0, and the Xbox number 303 | the PC game's own copy of the script has 305 there | offline |
| Type name of `stdscreenmgr` (native script 95) in the objective / hint screens 24482, 24902, 25727, 26078, 26430, 26449, 26535, 26556, 26879 | 26 | Symbol 787, another name | the PC game writes 460 at all its places; none of its 136 native types has two names | offline; whether the game reads the name is not known |
| Script 24967 `+0x1b4` in five DLC 2 rooms: the object of the start value of a member of the native type `animation` | 5 | 936 (`dlc2_uo_falling_rune_block`) instead of 931 (`yeti_thrall_dlc2_`) | 174 of 174 such start values name the same object on both sides, by the names in the two `objectlist.txt`; 149 of them have another number on the PC | offline; what the script does with it was not played |

The start value of a member of the native type `animation` (script Xbox 54 / PC 53) begins with {u16 object, u16 number of the
animation in that object}. It looks like {Symbol, u16} and is none: 936 is the PC Symbol for Xbox Symbol 931. Objects only the DLC
has (822 and up) keep the number of the DLC's list. The rule reads every script: 285 such values in the 288 DLC DRMs with an Xbox
file, 280 were right.

### 5.3 Record lists `+0x34` / `+0x38` (record length 0x24 -> 0x28)

| Item | PC | Level |
|---|---|---|
| Layout | DTP head `+0x34` u16 count, `+0x36` u16 0, `+0x38` internal pointer -> count records; the next block starts at the next 16-byte boundary after the list. Xbox record 0x24 bytes, PC record 0x28 bytes (one u32 0 appended) | offline |
| Record words | PC = {`+0x00` u16 u16, `+0x04` u32, `+0x08` u8 u8 u16, `+0x0c` u16 u16, `+0x10` u16 u16, `+0x14` u32 DTP id through the id map, `+0x18..+0x23` 0, `+0x24` 0} (the B278 rule). Base (generic store, base id map): 27 lists with Xbox length 0x24, all 0x28 on the PC; 806 records with Xbox `+0x18..+0x23` = 0, 806 = rule; 35 records of model lists with a second id at `+0x1c` follow other rules and are not touched (`tools/model_reclist_stride_fix.py proof`) | offline |
| Fault | a list kept at 0x24: the PC reads record k at `+0x28 * k`, i.e. from record 1 on shifted by 4 * k bytes, and the last records run into the next block. B278 re-spaced six DLC 2 FX lists in place; `dlc_fx_bloom` DTP 26699 (4 records at `+0xa0`, next block `+0x130`) needs 0xa0 bytes and the section has to grow | offline |
| Step | `tools/model_reclist_stride_fix.py`: re-space to 0x28, next block `+0x130` -> `+0x140`, section 1 064 -> 1 080 bytes, every internal / id / external slot and target after the list moved by 0x10 (external pointers of other sections into it too). In B289 two of the four records also carry three words as u32 where the rule (and the base) has u16 u16 / u8 u8 u16 (record 0 `+0x00`, record 1 `+0x00` / `+0x08` / `+0x0c`); the step writes the rule's record. Result = the DTP of the community fork's tree byte for byte | offline |
| Visible? | not checked in game (what reads this list in `dlc_fx_bloom` is not traced) | not checked |
| Costume packs | in the six files made from pack1, pack2 and pack20 two tables keep their 66 records at 0x24 after the conversion: the model header of the file (object `+8`, e.g. DTP 20120 in `dlc_costume_a`) and its copy, DTP 848 (Xbox 2517). In the ten Lara files of the base game and in the DLC 1 costumes both have 0x28. The step above leaves them alone, because their records hold id slots. `tools/base_twin_fix.py` (rule header) re-spaces both, each section grows by 256 bytes | offline; effect: not checked in game |

### 5.4 Descending record index word (records of 0x50 bytes)

| Item | PC | Level |
|---|---|---|
| Where | object DTPs with records of 0x50 bytes whose word at one offset counts the records down: Xbox `27 00 00 05`, `26 00 00 05` .. `01 00 00 05` (low u16 5 or `0x0a`); e.g. base Xbox DTP 4589 / PC 4951, DLC 1 `dlc1_uo_water_wheel` DTP 20790 (+0x214 .. +0xdf4, 39 records) | offline |
| Rule | PC = {u8 index, u8 0, u16} (u8 u8 u16 of the Xbox word). Base: 77 DTP pairs, 848 run words, 848 u8 u8 u16 and no other byte order fits (`tools/record_index_word_fix.py proof`; a run = >= 3 words at step 0x50, index going down by one, second byte 0) | offline |
| Fault (B289) | `dlc1_uo_water_wheel` DTP 20790: the records with index 0x14, 0x10, 0x0c, 0x08 (`+0x804`, `+0x944`, `+0xa84`, `+0xbc4`) hold the u16 pair (`00 14 05 00`), so the index byte reads 0 there; the other 35 run words are right | offline |
| Visible? | what reads the index is not known; not checked in game | not checked |
## 6. Saves, checkpoints, stickies

### 6.1 What is saved and what is not

| Item | PC | Level |
|---|---|---|
| Saved | units, instances (by save class, 6.4), the game block (unit, checkpoint, play time, chapter, costume), stickies, dead bits | offline (code) |
| Enemy extra | 16 bytes {4, parent generator intro (enemy `+0x4c4c`; TU `+0x4c9c`), `+0x16c`, bit 23 of `+0x14`}; the generator spawn counter `+0x80` and the expected children `+0x7c` are saved too (message 0x23) | offline (code) |
| Not saved | script members of instances: the member descriptor has no "save" flag, only `stickyint` (script 68) / `stickybool` (69) members persist (6.3). Generator OnSpawn and script OnRestore do not run on a restore. PC and TU behave the same | offline (code) |

### 6.2 Save code (PC = TU)

| Item | PC | TU | Level |
|---|---|---|---|
| Arenas | two arenas of 0x140000 bytes: live SaveInfo `[0xc59258]` (= `[0xc57250]`, every `SAVE_Instance` / dead-bit writer) and snapshot `[0xc5925c]`; game block (block 6, 0x41028 bytes) of the live arena `[0xc59264]`, of the snapshot `[0xc59268]`. `SAVE_ClearMemory` `0x556940` clears both | live `[0x8287aa78]`, snapshot `[0x8287aa7c]` | offline (code) |
| `SAVE_GetSavedBlock` | `0x556310` (savedID < 7, head `id \| (size >> 2) << 8`); block types 1 unit, 2 instance extra, 3 instance with intro, 4 saved instance, 5 small instance, 6 game block | | offline (code) |
| Save order | `0x5568d0`: instances `0x556680` -> units `0x5563d0` -> `SAVE_Stickies` `0x555820` | | offline (code) |
| Instance save | classifier `SAVE_SaveableInstance` `0x556020`, dispatcher `SAVE_Instance` `0x556680`, writer "instance with intro" `0x555370`; enemy extra (query 0x17) `0x632674` -> `0x60f7a0`, restore `0x625200`; restore list `0x555640`, kind 3 `0x5bb160`, kind 4 `0x5bb640` | `0x821fd618`, `0x821fe138`, `0x821fd760`, `0x82308f74`, `0x821fdab8`, `0x82273fd0`, `0x822743f8` | offline (code) |
| Checkpoint = copy | `SAVE_SaveGame(0)` `0x5570f0`: instances of the loaded units (`0x5568c0`), game block `0x555be0`, then `memcpy(snapshot, live, 0x140004)`. `SAVE_RestoreGame` `0x557130`: `memcpy(live, snapshot)`, 0xdeadbeef check, buffered list cleared, stickies `0x5558a0`, game block restore `0x556e90` ("MAIN checkpoint restore"); a kind-3 restore rebuilds the instance and sends message 0x23 (with the extra), then 0x2a | `SAVE_SaveGame` `0x821ff750`, `SAVE_RestoreGame` `0x821ff7a8`, game block restore `0x821ff1e0` | offline (code) |
| One snapshot | there is one snapshot (the last `SAVE_SaveGame`), not one per reached checkpoint | same | offline (code) |
| Dead bits | `+0x1357f8`, 0x7fc bytes (set `0x5559a0`, test `0x555a10`, mark `0x555a80`); run-time ids (>= 0x40000000: weapons, gear) have no dead bit | | offline (code) |
| Save file I/O | open `0x6db690`: write = `CreateFileW`(GENERIC_WRITE, share 0, CREATE_ALWAYS, overlapped), read = (GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING); writer tick `0x6db810` (overlapped `WriteFile` `0x6db700`, poll `0x6db7a0`); on an error `0x6db956` closes and deletes the file. No retry, no temporary file: the slot is truncated in place | | offline (code) |
| Autosave | every checkpoint: the handler `0x6a1a70` sets the countdown `[0xe7ee5c]` = 5 after `SAVE_SaveGame(0)`; the frame code `0x5d48e8` .. `0x5d490c` counts it down -> `0x789e40(0)` -> one file `Autosave.TRUSave`. Script autosaves (`uisavemenu` f5 / f6 = `0x77d880` / `0x77d8a0`) write the same single file | only the script calls `uisavemenu` f5 / f6 (`0x824cb058` / `0x824cb0c8`): one device file per autosave id; the checkpoint handler `0x82387328` sets no autosave | offline (code); PC file times = checkpoint + about 0.3 s (5 / 5, in game) |
| "Continue" | never a manual save: in the same session the RAM snapshot (last checkpoint), after a restart `Autosave.TRUSave` (read once at boot, `0x789fc0`). Manual saves load only through "Load game" | `0x824916b8` takes the newest device entry whose DLC mark is 0 over all entries of the save list, so by code a newer manual save wins over the autosave | offline (code); Xbox: in game (emulator, TU) |
| DLC mark | the PC never sets one: the only writer of game block `+0x1a4` is `0x5de01f` and it stores 0 | unit load callback `0x8229ac18`: level byte n of the unit info DTP (`+0x90`, 4.3) != 0 -> `+0x1a4` \|= 1 << (n - 1); the TU adds bit 0x10000000 for n == 11 (DLC 2). DLC 1 units have n = 10 (bit 0x200); `dlc2_treasure_room_cine` and `dlc2_costumes` have 0. "Continue" skips every save with `+0x1a4` != 0, so after the end of a DLC it loads the base game | offline (code, data); Xbox: in game (DLC 1 played to the end, 4 manual saves `+0x1a4` = 0x200, no autosave file, "Continue" loaded the base game) |
| End-scene checkpoint (stage 50 `continue`) | the last scene of DLC 2 (`dlc2_treasure_room_cine`, scenes `045_finale` / `050_crush`) and of DLC 1 (`dlc_treasureroom`) sets a checkpoint on its own `cinematic_object` (records 12163 / 12164 and 9459; the handler writes the record into the player tracker +0x648 unit / +0x6c8 id at `0x6a1d90` / `0x6a1da5`, then `SAVE_SaveGame(0)` at `0x6a1e12`). The countdown (`0x6a1e20`) is held while the scene plays (`0x453f00`) and survives the way back to the main menu. "Continue" restores that snapshot (`0x78b217`): Lara at the scene origin (DLC 2 on the scene's stage, DLC 1 in the air); five free frames later the pending countdown writes it into `Autosave.TRUSave` (writer copies the snapshot arena, `0x555b70` at `0x78a619`), so a restart continues there as well. Snapshot readers between that checkpoint and the main menu: `SAVE_RestoreGame` `0x557130` (7 callers: death restart `0x5dad63`, save load `0x5dadbf`, in-place restart `0x5de537`, `uisavemenu` f6 `0x77d8bd`, boot read `0x78b00a` / `0x78b0f5`, Continue `0x78b217`) and the autosave writer - none runs in the credits / menu path. Stage 50: site `0x6a1e0b` (`call 0x698150`) -> `0x1243c60`: the moved call, then for record unit `dlc2_treasure_room_cine` (bit 21) or `dlc_treasureroom` + id 9459 (bit 22) no `SAVE_SaveGame(0)` (the return slot becomes its argument, `jmp 0x6a1e17`) | no such checkpoint matters: "Continue" skips DLC-marked saves (row above) | offline (code); the fault in game 2026-12-13 (stage 49, without the fork's plugins: "Continue" after the full DLC 2 credits loaded the scene set, `Autosave.TRUSave` rewritten shortly after, after a restart "Continue" loaded the scene set again); the stage not played |

| Game block field | Meaning | Level |
|---|---|---|
| `+0x0a` | version 0x0c2c | offline |
| `+0x10` / `+0x90` | checkpoint record: unit name (char[128]) / checkpoint intro unique id (writer `0x555c20`, restore `0x556f38`) | offline (code) |
| `+0x94` / `+0x114` | alternative record, used instead when word `+0x1f4` != 0 (meaning of `+0x1f4` not known) | offline (code) |
| `+0x1a0` | play time (s) | offline |
| `+0x1a4` | DLC mark (Xbox only, see above) | offline (code) |
| `+0x1f2` / `+0x1f8` | chapter / autosave id (0 = manual save) | offline (code) |
| `+0x20c` / `+0x20e` / `+0x210` | chosen costume words (cleared by the new-game block of a mission start, 4.4) | offline (code) |
| `+0x424` + 20n | chapter table | offline |

### 6.3 Sticky store

| Item | PC | Level |
|---|---|---|
| StickyManager | impl `[0xa13f18]` (created `0x4b1440`), outer `[0xa13f1c]` | offline (code) |
| Stores | int `[impl+0]` cap 0x200; bool `[impl+4]` cap 0x1000 (bits); float `[impl+8]` cap 0x80; overflow text "maximum number of stickies" | offline (code) |
| Finder entry (12 bytes) | {u32 owner, u16 key Symbol, u8 kind, pad, u32 watcher}; `StickyFinder::Find` `0x4aee30` (linear, appends missing ids); CopyIDs `0x4abfd0`, restore `0x4aef10` | offline (code) |
| Owner kinds | 0 intro unique id; 1 unit; 2 global script object (`u16 hdr+8 \| u16 hdr+0x4e << 16`, e.g. GameGlobals 0x012500ba) | offline (code) |
| Accessors | bool get `0x4b08a0` / `0x7b35a0`, set `0x4b0900` / `0x7b3520`; int `0x4b1770` / `0x4b17c0`; float `0x4b1820` / `0x4b1870`; watchers `0x4af6d0` / `0x4af740` / `0x4af7b0` | offline (code) |
| Key | the first word of the sticky member's init block | offline (code) |
| `stickybool` get | script 69 f2 = `0x7b6220` -> `0x7b35a0`(member data {`+0` owner, `+4` u16 key, `+6` u8 kind, `+8` store, `+0xc` index}): the finder runs only while `+8` is 0, else it reads bit `[+0xc]` of `[[+8]+0x14]` with no check - a script that passes another member (a wrong member offset, 7.1) crashes there | offline (code + crash dump) |
| Save tail | int ids `+0x13e9f8` / values `+0x13e1f8`; bool ids `+0x1361f4` / bits `+0x135ff4`; float ids `+0x13fbfc` / values `+0x13f9fc` | offline (code) |

### 6.4 Checkpoints, restore order, inventory

| Item | PC | Level |
|---|---|---|
| Checkpoint record | the last reached checkpoint is one 0x84-byte record {char unit[128], u32 checkpoint intro unique id} held three times: player tracker `[0xfadb58]+0x648` (player query 0x62), live game block `+0x10` and snapshot game block `+0x10` (`0x555be0` copies it from query 0x62 before the snapshot copy). The player birth takes the tracker record from the game block when `+0x90` != 0 | offline (code + memory dumps) |
| Checkpoint set = message 0x196 | `checkpointbase` (script 3511) native f3 = `INSTANCE_Post`(own instance, 0x196, 1). Handler `0x6a1a70`: the previous record checkpoint gets 0x196(0) (switch off), record unit = the own unit's name, record id = instance `+0x58`, `SAVE_SaveGame(0)` at `0x6a1e12`, autosave countdown 5. `INSTANCE_Post` (`0x5b3750`) calls the instance's message function directly (no queue), so the save is done when the call returns. TU handler `0x82387328` does the same without the autosave | offline (code) |
| Player placement | `0x5d40c0`(stream entry): player intro = the first intro of that unit with object `player`, else the costume object; that intro is rewritten to the costume object and id -1. Neither found -> fatal "Couldn't find a player object..". Checkpoint = the intro of this unit whose `+0x58` equals game block `+0x90` (any intro qualifies, a cinematic object too); id 0 -> the intro of object `checkpoint` / `invis_checkpoint` | offline (code) |
| Save classes | classifier `0x556020` on the object DTP: `+4 & 2` or instance `+0x18 & 0x20000` -> never; `+4 & 0x400000` / `+8 & 0x800` -> dead bit first; player or `+0 & 0x80000000` -> full (block 3 when the current unit differs from the birth unit, the intro id is >= 0x40000000 or there is no intro record, else block 4); else block 5 (animation words only, no position) | offline (code) |
| Block 3 / 4 fields | block 3 (`0x555370`): `+4` current unit, `+8` object, `+0xc` birth unit, `+0x10` link parent id (instance `+0x228`), `+0x14` intro id, `+0x18` / `+0x1c` flags, position / rotation, extra. Block 4 (`0x555470`): `+4` birth unit, `+0x10` link parent, `+0x14` intro id, position / rotation only if changed | offline (code) |
| Restore order | unit load -> `0x5556d0` buffers the blocks 3 / 4 of that unit (table `0xc57258`, 0x800 slots) -> `0x555640` each pass: a block stays buffered while its object is not loaded or its link parent does not exist (`INSTANCE_Find` `0x5b3950`); unit not loaded -> slot removed (buffered again at the next load) | offline (code) |
| Unit dump | `0x5c1c70`(unit, save): an instance whose current unit (`+0xe0`) is the unit is saved and removed; one whose birth unit (`+0xe4`) is the unit is saved and lives on, detached from its intro record. A movable object therefore disappears with the unit it currently stands in, not with its birth unit | offline (code) |
| Birth suppression | the intro birth `0x5bcc30` skips an intro when the instance exists, a block 3 / 4 with its intro id exists (`0x555730`) or its dead bit is set: a block that never restores means the object is gone for good | offline (code) |
| Inventory save | query 0x17 of the player (`0x709fd0`) writes the live game block: `+0x350` .. `+0x358` player fields, `+0x1a8` player unit, WeaponManager `0x6f5910`: `+0x48` 15 intro ids, `+0x84` 8 intro ids, `+0xa4` 6 u16 counts, `+0xbc` 6 floats | offline (code) |
| Inventory restore | `0x715ef0`: each id -> `0x555f60`: the instance exists -> given now, else a waiting table `0xc592a8` (64 x 0x14; full = silently dropped) fired on every birth / restore. An item whose instance never comes back stays missing | offline (code) |
| TU | none of these functions changes behaviour on the TU: `0x715ef0` = TU `0x823e8fd8` only shifts player-state offsets by 4 | offline (code) |

## 7. Scripts

### 7.1 Script VM: member operands

| Item | PC | Level |
|---|---|---|
| Interpreter | `0x57ce50`, jump table `0x57e52c` (index opcode - 1), 133 cases; Xbox `0x82223398`, same structure | offline |
| Members of the running object | `[self data] + X`: op0c u8 `0x57cf68`, op0d u16 `0x57cf82`, op0e / op10 u32 (one handler `0x57cf9e`), op0f address `0x57cfb8` | offline |
| Members of another object | `[[obj]+0xc] + X` (obj = the value on the stack, null-safe): op11 u8 `0x57cfcf`, op12 u16 `0x57cffa`, op13 u32 `0x57d029`, op14 address `0x57d04b`, op15 u32 `0x57d06d` | offline |
| Class of the operand X | own ops: the running script. Other-object ops: the instruction before it - `op7e <script T>` (cast, extra word = id reference to T), an own u32 push op0e / op10 N (declared type of member N) or op13 / op15 N (declared type of that member). Base pairs: nothing else precedes a member op (locals, arguments, return values and array elements are cast with op7e first). X is compiled against T's layout (T, its super, ...) | offline |
| Converter | `dlc_generic.script_rebase` re-lays a DLC class whose super chain grew on the PC (root size, member offsets, sfi) and shifts op0c / op0f / op10 of **its own** code only. Cast accesses from other scripts keep the Xbox offset; op0d / op0e are not shifted either (0 such words move in the base game or in our DLC tree today) | offline |
| Fault (DLC 2 machine room) | room script 25417, code `+0x1b0`: `op7e 25894; op14 0x6c; op65 stickybool get`. Class 25894 (base 16787 -> PC 12424: Xbox 108 B, PC 120 B) has its stickybool at Xbox +108, PC +120; the PC kept 108, the `animation` member of the PC base. The stickybool get native `0x7b6220` -> getter `0x7b35a0` takes it as sticky member data (`+8` store, `+0xc` index) and reads `[[+8]+0x14]` -> access violation `0x7b35de` right after the script line "Machine power turned off" | in game (crash 2026-11-30, dump) + offline |
| Rule | X_pc = the offset of the same member (chain level + index in that class's member list) in T's PC class chain; the PC chain of a DLC target = its copy in the same PC DRM, its supers there, then the PC base store. A word is changed only while it still holds the Xbox operand; any other value is reported (NOT PAIRED) | offline |
| Name match | a level with another member count on the PC (base class re-authored, e.g. 13962 / PC 9516: 31 vs 43 own members) is matched by the member's name Symbol, through **proven** Xbox -> PC Symbol pairs only: the learned Symbol map, plus a Symbol twin table / placeholder evidence where `dlc_generic.DlcIds` has them. A Symbol that `DlcIds.sym` would interpolate or guess makes the operand unprovable (never wrong, never written): a guessed name can equal another PC member's name (13962 +220: guess 9644 = the PC member at +256, the PC operand is +352) | offline |
| Base proof | every member op of the base game Xbox / PC script pairs: 21 148 operands (cast 2 195, own 18 291, own push 241, chain 421); 21 112 matched by index, 36 by name (20 through the learned map, 16 need a Symbol twin table). Without twin table (`DlcIds` of current `main`): 21 132 proven, 40 moved, 16 unprovable (classes 13272, 13962, 14512), 0 against the rule. With a twin table: 21 148 proven, 53 moved, 0 against (`tools/script_cast_member_fix.py --selftest`) | offline |
| DLC data | B281 (253 DRMs with an Xbox original): 10 words wrong, all `25417 +0x1b0` 108 -> 120, one in each DLC 2 DRM that carries script 25417 (`dlc2_ceremony_room`, `dlc2_goo_room`, `dlc2_hall_ceremony_goo`, `dlc2_hall_goo_machine`, `dlc2_hall_machine_ceremony`, `dlc2_machine_room`, `dlc2_treasure_room_cine`, `dlc2_uo_goo_grinder`, `dlc2_uo_gooconverter`, `dlc2_uo_treadmill_block_spawner`); `fix` changes only that word (`6c000014` -> `78000014`), `check` then finds 0. Same with and without twin table (that member is matched by index) | offline |
| Repaired data | the same rule applied to our own tree: on the second visit of the machine room the script line "Machine power turned off" comes, the checkpoint is saved and the game goes on; DLC 2 then played to the credits (Steam, 2026-12-01). Not yet run with B281 + `fix` | in game (our tree) |

### 7.2 uidebugtext init blocks (class fallback of the learned script table)

| Item | PC | Level |
|---|---|---|
| Where | members (and arguments / locals) of the native type `uidebugtext` (Xbox userType Symbol 329, PC 331, native type script 8:91). Their init block is a tree of plain fields: a flag, floats (size, scale), ARGB colours, counts, a text node and one byte field | offline |
| Cause | a DLC script takes the converter's `convert` route (`tools/script_learn.py`), which classes each word by the learned script table. The table has no informative base word for this userType, so every init word falls back to the generic prefix `('init', 10, 1[, 0])`, whose majority class is `id16a:100` (a Symbol in the first u16 half): flag 1 -> `0x00010000`, 9.0 -> 2.4e-41, 0.1 -> `0xcccd334f`, -1.0 -> 6.9e-41, colours as swapped u16 halves | offline |
| PC layout | the PC's own pair, PC generalbank script 9 member 1 against Xbox retail generalbank script 10 member 1: every leaf is a u32 / float / colour (`s32`), the text node (path (0, 92, *)) a string (`raw`), the leaf (0, 108) a byte field (`raw`) | offline |
| Rule | `uidebug_words`: every init leaf of a `uidebugtext` member, argument or local gets its class from that layout before the table is asked; `TRUDLC_SCRIPT_UIDEBUG=off` restores the learned classes (A/B runs) | offline |
| Finished trees | `tools/uidebugtext_fix.py` applies the same rule to a converted tree without converting again: `scan` (words to fix, exit 1) / `fix TREE OUT` (writes only the changed DRMs, each write proven, re-scan) / `base` (the rule on the base pairs, next row). The leaves and classes come from `script_learn.uidebug_roots` / `uidebug_words` on the Xbox original; a PC word is written only when it is one of the converter's outputs for that Xbox word, and only when the member entry sits at the same offset with the PC userType 331 and the same init pointer | offline |
| Base pairs (`script_learn.py eval`) | `eval` converts the base pairs (`work/script/pairs_8.pkl`, built by `tools/script_pairs.py`) with a held-out and an in-sample table and counts exact pairs and wrong words. The rule acts in `convert` only (not in `train`), so `eval` measures it only where a base pair has `uidebugtext` init words. Counted read-only over all 17 115 type-8 pairs: 5 entries with the userType, none with an init block, so the rule changes 0 words there and `eval` gives the same numbers with and without `TRUDLC_SCRIPT_UIDEBUG=off`. That shows the rule leaves the base game alone; it does not prove the layout, which comes from the PC's own pair above. `tools/uidebugtext_fix.py base` runs this A/B without writing (`eval` re-saves `work/script/script_table.pkl`) | offline |
| DLC data (B281) | 415 wrong words in 46 members of 24 unit DRMs (19 script ids): the golden shotgun's unlock screen (`dlc_dungeon` script 23339, member 2: 10 words) and 45 copies of the countdown digit of a "title update missing" error screen (9 words each, e.g. script 22902 +0x1054 flag 1, +0x1088 / +0x108c 0.1). Converted with the rule exactly these 415 words change, each to the Xbox value in PC order; no word outside these leaves changes (`uidebug_words` on the Xbox originals of the 24 DRMs, compared with B281 and with a build of the fork that has the same fix) | offline |
| Visible? | the error screen opens only where the profile menu's title-update query (`uiprofilemenu` native 18) answers "not found"; on PC 1.1 that native returns the constant 2 (`0x798580`), so the screen is never built. Script 23339 has no opener in the DLC data on either platform. The rule restores Xbox values; nothing changes on screen in the shipped game | offline |

### 7.3 uitext text ids

| Item | PC | Level |
|---|---|---|
| Where | members (and arguments / locals) whose DataType resolves (id reference at `+8`, through arrays / maps) to the native Script `uitext` (root `+0x10` nativeName; found by name, not by number). Their init block's depth-0 node points at one or more depth-1 nodes; the text id is the word at `+0x5c` of each depth-1 node. Xbox: big-endian u16 in the first half, second half 0. PC: little-endian u32. Field and pairing as in `tools/text_catalog.py` (PR #58) | offline: the 900 fields that the converter got right and the 993 fixed below all name, in the PC English table, the same text as the Xbox id in the pack11 English table |
| Right value | the text map of `tools/locals.py build` (Xbox title-update string index -> PC id, `work/generic/locals/locmap_xbox_to_pc.json` `map`): base ids by string equality, DLC ids appended (PC 5136+). `uilocalstrproperty` ids (u32 at `+0` of the node) are all right already | offline |
| Fault | the converter's learned script table has no text-id class for this word: it wrote the Xbox id through the Symbol map (`dlc_generic.DlcIds.sym`). Xbox 30 `MEDITERRANEAN SEA` -> PC 30 `Are you sure? No progress...` (the map gives 52); Xbox 372 `BHOGAVATI` -> PC 370 `AMMUNITION CAPACITY` (map 394); Xbox 1297 `OBJECTIVE REVEALED - Press ... to view` -> PC 1326 (map 5182); Xbox 1178 `CROFT MANOR` -> PC 41178, past the end of the table (map 1255) | offline |
| Rule | `uitextid` (`tools/uitext_id_fix.py`): the k-th type-8 section of the Xbox original (kit manifest source, md5 checked) pairs with the k-th of the PC file; member arrays (names, counts, DataType tags), entry index, depth-1 node offsets and the userType Symbol (through `sym`) must agree and neither word may be relocated, else LAYOUT. PC word = text map of the Xbox id -> ok; = a converter output for it (`sym`, the unmapped id, the Xbox bytes as they are) -> fix; = the PC base game's own copy (below) -> `pcbase`, not written; anything else -> UNEXPECTED (never written) | offline |
| PC base copies | where the Xbox DLC section is byte-equal (data) to the Xbox title update's generalbank Script of the same id, the converter took the PC base section (patch.000 generalbank). The 14 DLC 2 copies of Script 72 (chapter title screen) are such copies: members 54..59 hold PC 429..434 (the PC base, i.e. the retail Xbox ids 407..412), while the title update changed them to 441, 104, 104, 441, 249, 249 (text map 482, 127, 127, 482, 270, 270). Script 73 (26 copies) is a PC base copy with a re-authored member list (5 members, Xbox 4). Both are the PC game's own data; whether the DLC copies should follow the title update is the same question as for generalbank itself (the tree's generalbank Script 72 has the title-update ids at members 54..56 and the PC base ids at 57..59) and is left open | offline |
| DLC data (B290) | 2 003 uitext fields in 26 unit DRMs of 289 with an Xbox source: 900 ok, 993 to fix (all `sym`; DLC 1 842 in 12 DRMs, DLC 2 151 in 14 DRMs), 110 `pcbase` (84 Script 72, 26 Script 73), 0 UNEXPECTED, 0 LAYOUT. By screen: DLC 1 copies of the chapter title screen Script 72 (12 DRMs, 68 each: area / chapter names and descriptions), the title-update error screen (19 Scripts, 2 each: `Warning: You do not have an update...`, `Returning user to main menu in...`), objective / hint revealed pop-ups (9 DLC 2 Scripts: `OBJECTIVE REVEALED - Press ... to view`, `HINT REVEALED - Press ... to view`), the cutscene skip prompt Script 3581 (7 DLC 2 DRMs, 3 each: `SKIP CINEMATIC?`, `YES`, `NO`; the PC read `MOUSE SENSITIVITY`, `BUTTON CONFIGURATION`, `RESTORE DEFAULTS`), a list of area names and descriptions Script 26728 (4 DLC 2 DRMs, 3 each), the golden shotgun unlock screen 23339 (2). `fix` then `scan` exit 0; only these words differ | offline |
| Visible? | not seen in game. The error screen and 23339 are never opened on PC 1.1 (7.2). Generalbank has its own copy of Script 72 (not a DLC file, not changed here); which copy the engine uses when a DLC unit brings another one is not known. Whether the PC shows the objective / hint pop-ups and the skip prompt from these Scripts, and so whether B290 shows wrong texts there, is not known | hypothesis |

### 7.4 UI element init blocks (objective / hint notifiers, caption screen, UI texts)

| Item | PC | Level |
|---|---|---|
| Where | members of the UI element native types (Xbox userType Symbols 299 / 301 / 314 / 318 = PC 301 / 303 / 316 / 320) in DLC scripts: the DLC 2 objective / hint notifier screens (24482, 26535, 26556, ...: text members 5182 / 5201 "OBJECTIVE / HINT REVEALED"), the DLC 2 caption / title screen 26728 (three text elements), the UI text script 3581 (Xbox 1015), the countdown screens 25657 / 25658 / 26635 / 26655. A text element's init block: floats (0.1 times), ARGB colours, the colour word `ff606060`, the text id, the field 4, a PC-only field, counts, -1.0 | offline |
| Fault | the converter classes init words per label, not per field: floats go through the Symbol map (0.1 -> `0xcccd334f`, -1.0 -> `0x0000c160`), u32 fields as two u16 (4 -> `0x00040000`, 1 -> `0x00010000`), the colour `ff606060` as two u16, the text id through the Symbol map (7.3; 26728: 30 / 366 / 1406 instead of the PC string ids 52 / 388 / 5291), the PC-only field stays 0. B289: `tools/ui_text_init_scan.py` finds no intact text anchor in 26728, the notifiers or 3581 | offline |
| Timeline flags | the caption screen 26728 owns a colour timeline (member `+0x28`, 3.5 s); the flags word of its init node is script `+0x628`. PC layout `00000100`; B289 `00010000` (a u32 written as two u16). In the PC base generalbank no timeline node has `00010000` (0 of 667), `00000100` is the most common value (357). With `00010000` the timeline sets byte `+0x20` instead of `+0x21` ("notify the owner at the end"), so the screen is never called back and stays on the UI stack with the game paused | in game (A / B below) |
| Rule (proof) | `tools/ui_init_fix.py proof`: generalbank Xbox <-> PC, base scripts paired by name Symbol, members by declaration order (`tools/script_member_pairs.py`), init trees walked in parallel (`tools/script_init_from_pc.py`); per (PC userType, type tag, init path) the word class that turns every informative Xbox word into the PC word (`script_learn` classes), else a unanimous whole-word map for Xbox 0 (PC-only field, userType 301 path [0, 100]: `0x00010000`); the text id leaf (301 [0, 92]) proves as the locals class `id16a:101` once the locals map is read (`dlc_generic.locmap_path()`), with 3 PC prompt ids of their own. With this repository's Symbol map: 142 script pairs, 518 members, 30 328 observations, 0 contradictions (counts pinned) | offline |
| Apply | `scan TREE` / `fix TREE OUT_DIR` / `apply TREE`: every leaf of a UI member's init tree whose key has a rule gets the rule's word from the Xbox original (paired by `tools/dlc_script_pairs.py`: id map + renumbered ids + name Symbol); id words, leaves without a rule and relocation slots keep the converter's value; scripts whose PC bytes are a PC base copy are not touched. A script longer than its Xbox source (B289: one more vtable entry, the pointer table behind the data re-laid, 16 or 32 bytes more) is fixed member by member, only where the member entry and its whole init tree sit at the Xbox offsets | offline |
| DLC data (B291) | the 289 DRMs of the B289 kit with an Xbox source, rebuilt from the kit (raw MD5 = manifest), with B290_texcount and B291_uitextid applied: 2 387 words in 31 scripts of 24 unit DRMs (DLC 2: 2 044 words, 21 scripts, 14 DRMs; DLC 1: 343 words, 10 scripts, 10 DRMs). On B289 the step plans 2 564; the other 177 are the text id leaves, which B291_uitextid sets to the same values (all 177 equal, 0 other; the step counts them as already right and does not write them). Script 26728 `+0x628` `00010000` -> `00000100` in all four DRMs that carry it. Timeline nodes with `00010000`: 263 -> 36 (the 36 are 3 in each of the 12 DLC 1 copies of Script 72, where this step plans no word; open). `ui_text_init_scan` afterwards 473 anchors, 0 broken (26728 3 / 3: 52, 388, 5291; notifiers 2 / 2: 5182, 5201; 3581 3 / 3: 1283 - 1285); a second run plans 0 words; the `uitextid`, `texcount` and `uidebug` scans stay at 0 on the result | offline |
| Visible? | the notifier banners are invisible on PC without the fix (Xenia shows them); with the fix they show (contributor's tree, seen 2026-11-10, the pad button icon still missing). Black screen after the treasure room cinematic of ceremony visit 2, A / B with one save and only the four DRMs that carry 26728 swapped: with the B289 files the caption screen's timeline ends with `+0x21` = 0 and the game stays black and paused (watched for minutes); with the files of this step (byte for byte the B292 ones) `+0x21` = 1 and "Resuming objectives notifier animations" follows after 3.6 s, scene 2 plays | in game (B289 data + these four files) |

### 7.5 Camera orientation records (`rotationtarget`, gamebase f54)

| Item | PC | Level |
|---|---|---|
| Where | DLC scripts end a cutscene by moving Lara (`instance` f26) and then calling the camera command gamebase f54 with a member of type `rotationtarget` (PC type script 221, "game/script/camera/camera \| rotationtarget"). DLC 1 intro end: script 23175 (`dlc_level1_start`, cutscene object 10656) state 3 = move Lara to the intro marker, then f54 with member `+688`. DLC 2 ceremony room dispatcher 25757: f26 then f54 (member `+112`), twice | offline |
| f54 | PC native `0x7980a0` (binder `0x7b46fa`: `push 0x7980a0; push 0x36`) copies 7 words (0x1c bytes) and calls `0x7767e0`: camera manager (`0x5e7770` -> `0xe804f0`) vf `+0x4c`(a, b) with a = record `+0x00` only when the **byte** `+0x18` is not 0 (`0x776803` `mov cl,[esp+0x24]`) and b = record `+0x0c` only when the **byte** `+0x19` is not 0 (`0x7767e8` `mov cl,[esp+0x25]`). Xbox `0x824a3a70`: the same copy, `lbz r10,0x68(r1)` / `lbz r10,0x69(r1)` = bytes `+0x18` / `+0x19`, then vf `+0x4c` | offline |
| Record | `+0x00` yaw curve {f32 target in degrees, f32 rate, f32}, `+0x0c` pitch curve {same}, `+0x18` u8 yaw on, `+0x19` u8 pitch on, `+0x1a` / `+0x1b` padding. The manager (PC `0x5e82f0` = Xbox `0x822ad630`) passes it on only when the gameplay camera is current; the gameplay camera (PC `0x5fe9f0` = Xbox `0x822c2070`) sets its yaw / pitch followers (`+0x1248` / `+0x1278`; `0x609f10`: target = (value + 90) * pi / 180, rate = value * pi / 180) | offline |
| Fault | the converter swapped the word `+0x18` as one u32: Xbox `01 01 00 00` -> PC `00 00 01 01`. The flags then sit on the padding and f54 does nothing: the camera keeps the angle it had when Lara was moved (seen in game, our build: DLC 1 after the intro and DLC 2 after the ceremony visit 2 flashback, about -60 degrees from above, normal again once Lara runs or after a checkpoint load). In 7 records the yaw target went through the Symbol map as well (Xbox `0x420c0000` 35.0 -> PC `0x000043ec`, -35.0 -> `0x0000c3ec`, -170.0 -> `0x0000c50a`) | offline (the steep camera in game) |
| Rule | `tools/rottarget_fix.py`: flags = the Xbox bytes `+0x18..+0x1b` unchanged, the six curve words = the Xbox f32 byte-swapped (a non-finite Xbox float is refused). `proof TREE` checks every Xbox record behind the tree (flag bytes 0 / 1, padding 0, finite floats) and the base pairs; the base game's generalbank has no `rotationtarget` record (0), so the rule rests on the two natives above (the same bytes read on both platforms). Records are paired through `tools/dlc_script_pairs.py` and only touched where the member entry, its init node and the record sit at the Xbox offsets; PC base copies (route `pc_copy`) are not touched | offline |
| DLC data (B292) | 49 records, all with the flags swapped: 16 scripts in 16 unit DRMs (DLC 1: 23175, 23212, 2 DRMs; DLC 2: 47 records in 14 DRMs, scripts 22681, 22865, 22887, 22892, 22893, 22894, 24707, 25724, 25757, 26417, 26527 - 26529, 26809). Xbox flag bytes: `01 01 00 00` 29, `01 00 00 00` 17, `00 01 00 00` 3 (26527 - 26529, pitch only). 56 words (49 flag words, 7 yaw targets: 25724 in 4 DRMs, 22892, 24707 in 2 DRMs). `fix` then re-scan 0; the `uiinit`, `uitextid` and `texcount` scans and `ui_text_init_scan` stay at 0 / 0 broken on the result | offline |
| Visible? | not seen with the fixed records yet. Expected after the DLC 1 intro (record: yaw 0, pitch 10, rate 2000) and after the ceremony flashback: camera behind Lara instead of from above; DLC 2 start (24707): yaw -170 as on Xbox (Xenia showed -171.5 after that scene). Whether the gameplay camera is already current when f54 runs (else the manager drops the call on both platforms) is not measured | hypothesis |
### 7.6 Symbol collision placeholders in script copies (script 72)

| Item | PC | Level |
|---|---|---|
| Placeholder | `DlcIds.sym` maps an Xbox Symbol without a map entry by a guess from the lower neighbour; a guess that hits an existing PC Symbol becomes `40000 + Xbox`. Such a value names no PC Symbol | offline (code) |
| Where (B289) | the copy of generalbank script 72 in 12 DLC 1 DRMs: the prototype name words `+0x6a40` (Xbox 2047 in both halves) and `+0x6a5c` (Xbox 2048) hold 42047 / 42048. The same script in the 14 DLC 2 scripts that carry these Symbols has 2108 / 2109. In the run of the converter code for this step `DlcIds.sym` already guesses 2108 / 2109, so the placeholders come from an older build in the B270 history | offline |
| Base pair | generalbank script 72, Xbox title update against PC patch: prototypes 3 / 4 at the same offsets, Xbox 2047 / 2048, PC 2108 / 2109. Over all 153 generalbank script pairs (142 paired by the name Symbol at `+8`, 11 by section id where the name finds no single PC script; a map that guesses the name 1974 of script 72 still pairs it by its id 72) these are the only votes for 2047 / 2048 (2 each, both in script 72), 0 contradicting; 2108 / 2109 are not the base-map name of any other Xbox Symbol | offline |
| Rule | `tools/symbol_placeholder_fix.py`: a Symbol half (walker labels root name / `+0x4c`, state, prototype name, DataType userType, DataMember name) of a DLC script whose Xbox half is 2047 / 2048 and whose PC half is the placeholder 42047 / 42048 is set to 2108 / 2109; same script id (converter id map), same offset, same walker label, else reported and left alone | offline |
| Visible? | not expected: the DLC copies of script 72 are not the instance the game uses (the resident script 72 of generalbank is; noted in the community fork, not re-checked here). Data parity with the base pair | offline / not checked in game |
### 7.7 Script VM: opcodes and calls

Code word = `opcode << 24 | operand`; interpreter and member operands in 7.1. Handlers read through the jump table
`0x57e52c` (index opcode - 1).

| Item | PC | Level |
|---|---|---|
| Stack and locals | op00 nop / line marker; op01 pop; op02 / op05 push word (op05 a relocated pointer); op03 push s24; op04 push byte; op06 / 07 / 08 / 0a push local u8 / u16 / u32; op09 address of a local | offline (code) |
| Stores, strings, logic | op2e / op2f store byte / u32 (op2f skips address 0); op31 string assign; op3e / op3f int add / sub (`0x57d996` / `0x57d9a8`); op43 / op44 / op45 int `<` / `<=` / `==` (the first pushed value on the left, `0x57da36` / `0x57da4e` / `0x57da66`), op46 byte `==`; op4f strcmp; op50 / 51 / 52 NOT / AND / OR; op5c int -> float (`0x57dd57`) | offline (code) |
| Flow | op63 jump, op64 jump if 0 (pops a byte): target = the word after the jump + 4 x s24 (`0x57de22`); op7b return; op7d set state and leave (`0x57e50d`); op7e cast along `[R+8]` (`0x57e720`); op80 wait N s (`0x57e27e`) | offline (code) |
| Calls by function entry | the operand is a function entry (entry `+0` = prototype): op65 native (`0x57de34`: pops the object and the argument slots, pushes nothing, results through pointer arguments; a call through a null pointer at `0x57dea3` / `0x57deae` = an unbound native type), op66 on self (`0x57deb8` -> `CallFunction` `0x57ad10`), op69 on a popped object (`0x57df5a`, skips a null object), op71 on a popped object (`0x57dfd3`), op6b on a popped object and leave the loop (`0x57e2b0`), op6c on self and leave (`0x57e335`), op6f on a popped object and leave (`0x57e3da`) | offline (code) |
| Calls by prototype (virtual) | u16 vtable index at prototype `+6`, looked up by `0x574990`: op68 self (`0x57df06`), op6a popped object (`0x57df7d`, vtable `[[obj+8]+0x3c]`), op6e self and leave (`0x57e3c4`), op70 popped object and leave (`0x57e419`); op67 / op6d (self) take two words: a pointer to a script root `+0x3c` (vtable size, compared with the index) and the prototype | offline (code) |
| Calls into native types | in one converted DLC tree (PC natives from generalbank): op65 42 960, op66 10 706, op69 2 708, op6b 705, op67 43; a check that looks at op65 / op66 alone misses 3 498 of 57 164 (e.g. `g_binoculars` calls `screenshotsystem` by op69) | offline |
| Member defaults | a member int without an init pointer keeps its default as the inline word at member entry `+0x10` (the runtime member entry shows the same word) | offline (code + memory dump) |
| Script manager | `[0xcc4f5c]`; `ScriptObject` `+8` type, `+0xc` instance data; `CallFunction` `0x57b380` | offline (code) |
| Code count word | the word in front of a function's code array (function entry `+0x18`, count at -4) is read by the link pass `0x57ee20` (only caller `0x54f255`), which binds the native types of the pending scripts and walks every function's code from `code` to `code + 4 x count`; the interpreter itself does not read it | offline (code) |

### 7.8 Script section layout and count words

| Item | PC | Level |
|---|---|---|
| Layout | root `+0x08` name, `+0x0c` native package, `+0x10` native name, `+0x14` self id, `+0x18` super id, `+0x20` states, `+0x2c` members, `+0x30` start function (sfi list), `+0x34` prototypes, `+0x38` functions, `+0x3c` vtable size, `+0x44` vtable. Member 20 bytes {DataType 12, u16 offset, name, init}; prototype 28 bytes {script, flags, callType, u16 vtIndex, name, args, ret}; function 28 bytes; an array's count is the word at its pointer - 4 (17 039 Xbox / PC pairs, `tools/script_conv.py`) | offline |
| Port hazards | PC `uiscreen` (script 93) has 32 vtable slots, the Xbox 31; swapped u16 halves in counts; member init blocks; a base-class clash: a DLC rebuild of base class 8453 as 152 bytes against the resident class 12433 (3 300 bytes) crashed the unload at `0x5976a3` | offline (crash seen in game, fork build) |
| sfi start list | stored from the last declared member to the first (Xbox and PC, compiler layout); the engine (`0x57c1e0`) builds exactly `count` entries from the front, so a short count drops the oldest members, and TU insertions push original base members to the end. "An old widget is gone / never drawn" or "a screen without a child or focus list" -> check the sfi count against the stored entries and the Xbox first | offline (code) |
| Why count words get lost | `script_conv.Walk.root` walks the members and their init blocks before the start list, prototypes, functions and dependencies; an init block that ends right before an array swallows the array's count word (it is no pointer target) as an init word. Then (1) the converter converts that count with the class learned for the init label (an id map turned the g_pda count 13 into 12: the sonar crash), and (2) a tool that copies the PC words of an init node also copies the PC count (generalbank script 8:6: sfi 193 -> 182, plus three code counts of 8:6). Rule for every port tool: never copy or re-derive a word that is an array count in the Xbox walk - set it to the Xbox count or gate it | offline (the crash seen in game) |
| Structural counts in a converted tree | over every same-size script pair of a whole converted DLC tree only `g_pda.drm` differed (DLC 1: 3 of 61 203 count words, DLC 2: 3 of 104 803); g_pda is rebuilt separately in the fork, so the converter leaves no wrong structural count elsewhere | offline |

### 7.9 Natives

| Native / type | PC | TU | Level |
|---|---|---|---|
| `dlc2data` (script 21239) | not in the exe | TU-only: f0 = byte GameTracker `+0x1244` (doppelganger mode), f1 = hint-box byte (only TU reader: the Guide pause listener `0x8248cea8`); the only nameless native type of the DLC scripts | offline (code) |
| `dlc2data` in the exe of the chain | registered by stage 7 (`up.dlc2data`, `0x83dd10`): f0 `0x83dd93` reads tracker `+0x1244`, f1 `0x83ddb0` stores the byte in `0x83ddc0` (no reader) | the same bodies | f0 in game (HUD script of a fork build, chain exe); f1 offline (code) |
| Hint script (TU 10 = PC 9) | the one from before the title update: 6 members, a hint is a line at the top right | 14 members (box, picture, "Press A to continue"); f2 and f9 ask `dlc2data` f0: with the doppelganger the hint is the box and the game waits for A, else the line. Step B335_hintbox brings it to the PC | in game (the box in DLC 2); the line outside DLC 2 offline |
| `achievement` (script 66) | binder `0x7abb80`, all 16 natives = `0x796620` (`jmp 0x6457a0`, an empty return) | 21 natives (binder `0x8249e990`); f16 .. f20 award the DLC achievements 47 / 54 / 55 / 56 / 57. Index -> achievement id (each native a 0x68-byte stub ending `li r4, id`): f0 1, f1 40, f2 41, f3 42, f4 43, f5 44, f6 45, f7 46, f8 2, f9 23, f10 24, f11 25, f12 27, f13 14, f14 17, f15 18 (retail = TU) | offline (code) |
| `corebase` | f7 print `0x795e30`, f14 `0x795f30`; f15 and f16 = `0x79eb10` -> `0x60d630` = false | f16 = isPlatformXenon(): retail `0x82497c38` / TU `0x824c9fc8` return 1; f15 = 0 on all three. Every achievement script tests f16 | offline (code) |
| Exe-awarded achievements | the PC keeps each function without its award block: chapter end `0x5561e0` (flags game block `+0x424` + 20k), reward pickup `0x5db6a0` (counts game block `+0x3ee90` + (kind x 16 + chapter) x 4), enemy hit `0x63aaa0`, chimney jump `0x75e350` (counter `+0x4ec`) | chapter end `0x821ff9b8`, rewards `0x8229fc08` (TU) | offline (code) |
| `dlcsystem` | f0 = `0x54dc20` (always false); f1 -> `0x776cd0` -> file system `0x472b50` method `+8` (file exists); f1 decides which DLC mission slots and outfits are offered | | offline (code) |
| `uigamedata` f34 | `0x7a0e10` (binder `0x7af0c0`): unit name | | offline (code) |
| `larabase` | binder `0x7b5490`, 70 natives (0 .. 0x45); f36 = `0x79a290` -> `0x777dc0` reads GameTracker `+0x1244` | adds f70 .. f73 (binder `0x824a7d28`); in the exe chain bound since stage 7, with the TU's answers for f71 .. f73 since stage 59 (21.3) | offline (code) |
| `instanceref` | `InstanceRef::Birth` `0x4ac0d0` | | offline (code) |
| Music stop | `0x4aa490` (`push 0` -> `0x594320`) | `0x824ae8c8`, the same | offline (code) |
| Group fade | native `0x79c6b0` -> `0x4aa7b0` -> `0x587770` | | offline (code) |
| DLC native offsets | DLC scripts call natives at function-table offsets `+0x214` .. `+0x284`, past the end of the PC table | | offline |

### 7.10 Script unit manager, events, notifications

| Item | PC | TU | Level |
|---|---|---|---|
| `TRScriptUnitManager` | `0xa13eec`, vtable `0x860160`, unit list `[0xa13ef0]` | | offline (code) |
| Instance event sender | `0x799390` (vtIndex in `[0x105b864]`); only caller `0x4b0850`: the instance, then every script unit | | offline (code) |
| Who sends the death event (vt31) | Death Enter `0x66c500` (via `0x66c310`), LandDeath `0x66ccf0`, DrownDeath `0x66d890`, DeferredInstantDie `0x652630`, `0x624c60`, `0x6d3080`; not Despawn `0x61cda0`, ReallyRemoveInstance `0x5bc4e0`, RegenerateDeath | | offline (code) |
| `PlayNotification` | `0x77a540` (`ret 4`, this `[0xfae880]`): loops the stream table (state 2), unit event vt23 via `[0x105b8e0]`, sender `0x79d650`. Script message 0x20 -> `0x768a20` (the only native PC caller) | `0x8247b0f0`, this `[0x829ca684]`; `0x82473928` drops a repeat of the last id, the PC does not | offline (code) |
| Notification of a move | activity **916** (type 0x20) of a state record of Lara's chart, handler `0x768a20`. A transition applies the activities of the record, then of its parents, then of the default record, each id once, the nearest wins (`0x785cc0`, serial `[0xfaf02c]`). In the player's chart (lara 850, `doppelganger_casual` 20212) the root record 0 has 916 = **0**, so every move without its own number stands for 0. PC = retail Xbox `0x8246e238`: a number <= 0 is not sent. TU `0x82473928`: < 0 not sent, the same as the last one (machine +0x4f0, 0 after the constructor `0x82482640` and the reset `0x82482808`) not sent, 0 is sent. Exe stage 62 does the same on the PC | | offline (code + data, emulated with the game's own chart code) |
| Units that read the numbers | base game: `l1_baldrs_hall`, `l1_cine_ship_sinking`, `l2_cliffclimb` (22 = swan dive), `l3_main_hall` (12 / 14); DLC 2: `dlc_yggdrasil_hall02` / `_end` (script 23101) and the machine and ceremony room (script 25393). Only 25393 does something at any other number | | offline (scripts of 81 + 21 units) |
| Corkscrews of the machine room | script 25393 f0: 23 -> channel message `run_right`, 24 -> `run_left`, any other -> `run_stop`; the corkscrew script (class 25502) sends the object command 1 / 0 (motor to the end of its range) or 2 (stop). The numbers come from the records **447** = 23 and **446** = 24, Lara's sideways moves on the ledge while condition 1046 (shadow power) holds. 20 of the 24 records these two can go to have no number of their own. On the PC the stop never comes and the motor runs to the end; with exe stage 62 it stops with her (corkscrew 11674) | on the Xbox (TU) the corkscrew stops when Lara stops | in game (both sides, stage 62 on 2026-12-26) + offline (cause) |
| Instance message switch | `0x5b6ba0` (needs instance `+0x280`): index message - 3 (3 .. 0x23), byte map `0x5b6d98`, targets `0x5b6d74` | | offline (code) |

| Notification | Sent by (TU) | Effect in `dlc_yggdrasil_hall02` (level script 23101 f3 "OnNotification") | Level |
|---|---|---|---|
| 33 | enemy state Land slot 9 / the death check: a lethal hit on a regenerating enemy | shows the finisher hint `hint_17` once | offline (code) + in game (fork build, translated) |
| 34 | RegenerateDeath Exit (slot 12, TU `0x8235e338`) on every exit | closes `hint_17` | offline (code) |
| 38 | RegenerateDeath / Regenerate slot 10 (TU `0x8235e3a8` / `0x8235e998`): a type 16 (or type 1 sub 1) hit on a lying thrall with a companion -> death kind 7 | closes `hint_17` | offline (code) |
| Rule | the PC sends none of the three; 33, 34 and 38 must come together: 33 alone leaves `hint_17` open and blocks the next tutorial hint | | in game (fork build) |

### 7.11 State-chart VM (second VM)

| Item | PC | Level |
|---|---|---|
| VM | a separate small VM for state-chart programs: interpreter `0x432b20` (byte map `0x432e48`, jump table `0x432df8`); native table `0x8ac128` (namespace 0: 7 natives, namespace 1: 102); context 0x2c bytes (ctor `0x437020`: `+0` code, `+4` top, `+8` pc, `+0xc` base, `+0x10` stack 0x200, `+0x14` frames, `+0x1c` owner); opcodes 0x47 .. 0x52 arithmetic / logic, 0x63 jump, 0x64 jump if false, 0x65 native, 0x7b return | offline (code) |
| Converter faults | literal halves swapped and code words left unswapped, found only in `doppelganger_casual.drm` | offline |

### 7.12 Log channels

| Item | PC | Level |
|---|---|---|
| ScriptDebugger | only a log channel (`0x598760`, table `0xcda0d0`); all channel output goes to the `ret` stub `0x6457a0`. Port 9264 is the FMOD profiler (init flags 0x200080 at `0x586f67` / `0x586f91`), not a developer channel; no script debugger server exists in the exe | offline (code) |
### 7.13 UI widget members and their init blocks (generalbank screens)

Catalog and per-field evidence: `tools/ui_catalog.py`, `docs/CATALOGS.md` "UI script catalog". Offsets are from the
init block (DataMember +16 -> word -> block). Same offsets on PC and Xbox TU (every check below passes on both).

| Item | PC | Level |
|---|---|---|
| Member type | DataMember +8 (DataType union) is a kind-B id relocation of type 8 = the type's Script; the type name is that Script's nativeName (root +0x10). PC: `uibitmap` 89 (userType 320), `uitext` 92 (301), `uidebugtext` 91 (331), `uimeter` 204 (1343), `uidynamicbitmap` 245 (2703), `uirenderimage` 86 (306). Every screen script has super `uiscreen` (93) or a script derived from it | offline |
| Common header | `uibitmap`, `uitext`, `uidebugtext`, `uimeter`, `uidynamicbitmap` share one header: +0x18 / +0x1c / +0x20 x, y, z (f32, UI units, centre 0, +y down, z = layer), +0x24..+0x2c a second vec3 (meaning unknown), +0x34 / +0x38 width, height (UI units), +0x40..+0x48 rotation in degrees, +0x4c colour ARGB | inferred (value ranges, texture aspect ratios, ring symmetry; not read from code) |
| uibitmap +0x5c | texture section id: kind-A id relocation of type 5, names a texture section of the same DRM on every instance (PC 488, Xbox 324) | offline |
| uitext +0x5c | locals.bin string index (all 534 valid; strings fit the screen) | offline |
| uidebugtext +0x5c | internal pointer to the literal text | offline |
| uirenderimage | own layout: +0x08 / +0x0c x, y and +0x14 / +0x18 width, height as screen fractions, +0x10 depth, +0x20 colour; +0x24 / +0x28 / +0x2c pointers to C strings, +0x28 = image name (`dlc_outfit_costume_a`..) | fractions and image name inferred; string pointers offline |
| Negative control | with every offset moved by +4 or -4 all eight layout checks fail (`--selftest`) | offline |

### 7.14 Orphaned CINEMATICS screen (generalbank PC Script 116 / Xbox Script 106)

Detail and reproduction: `docs/FINDINGS.md` "Orphaned pre-release CINEMATICS gallery", `work/ws/cinematics_gallery/NOTES.md`,
`work/ws/cinematics_gallery/check.py`. The screen is present in PC `generalbank.drm` (patch and bigfile) and in the
Xbox retail layers and Title Update (`TitleUpdate.000` overrides the base copy). It builds a `CINEMATICS` list with
beta thumbnails, but stock code never opens it and its unlockable class has no movie-launch function.

| Item | PC | Xbox retail / Title Update | Level |
|---|---|---|---|
| Screen script | Unnamed `uiscreen` Script 116: 15 functions, size 15,284; self id +0x14 = 116, super +0x18 = 93 (`uiscreen`) | Unnamed Script 106: 13 functions, size 13,700; self id +0x14 = 106, super +0x18 = 93 | offline |
| Widgets / texts | Title `uitext` 150 = `CINEMATICS`, `LOCKED` 470, warning `uitext` 471 = `Playing a video requires you to exit the current game.  Any progress since the last saved checkpoint will be lost.\n\nDo you want to exit the game?`; `uirenderimage` names `locked_concept` and `pda_bkgd`; no `uidialogyesno` member | Same widget-type set (`uitext`, `uimenu`, `uimenuitem`, `uirenderimage`, ...); no `uidialogyesno` member | offline (PC strings from `locals.bin` English; type ids via script nativeName) |
| Script 7 member wiring | Member offset `0xb54` has type 116; `0xb58` has type 110 (working TRAILERS & CREDITS). Script 7 is the only script with a type-116 member | Retail layers: `0xaf8` type 110, `0xb48` type 106. Title Update: `0xb8c` type 110, `0xbdc` type 106. Script 7 is the only script with a type-106 member | offline |
| Stock screen select | Script 7 f8 has word `0x10000b58` at data `+0x1b724` (selects member `0xb58` = Script 110); `0x10000b54` is absent. The one-word test redirect changes this word to `0x10000b54` | Retail: word `0x10000af8` appears twice, `0x10000b48` never. Title Update: word `0x10000b8c` appears twice, `0x10000bdc` never. Stock always selects Script 110 | offline; redirect tested in game |
| `unlockablecinematic`: PC Script 252 / Xbox 247 | 5 native functions: `+0x54` `0xc1f`, `+0x70` `0xc20`, `+0x8c` `0xc22`, `+0xa8` `0xc23`, `+0xc4` `0xc24`; lacks movie-launch symbol `0xc21` | 5 native functions: `+0x54` `0xb54`, `+0x70` `0xb55`, `+0x8c` `0xb57`, `+0xa8` `0xb58`, `+0xc4` `0xb59` | offline (function table and prototype symbol ids) |
| `unlockablemovie`: PC Script 131 / Xbox 129 | 7 native functions: `+0x54` `0xc1f`, `+0x70` `0xc20`, `+0x8c` `0xc21` (movie launch), `+0xa8` `0xad5`, `+0xc4` `0xc22`, `+0xe0` `0xc23`, `+0xfc` `0xc24` | 7 native functions: `+0x54` `0xb54`, `+0x70` `0xb55`, `+0x8c` `0xb56`, `+0xa8` `0xa10`, `+0xc4` `0xb57`, `+0xe0` `0xb58`, `+0xfc` `0xb59` | offline |
| Calls from the screens | Script 116 calls `unlockablecinematic` (252) only at `+0x54` / `+0x70` / `+0xa8`; no reference to `unlockablemovie` (131) or `uidialogyesno` (109). Working Script 110 calls `unlockablemovie` at `+0x54` / `+0x70` / `+0x8c` / `+0xe0` and `uidialogyesno` at `+0x1c0` | Script 106 calls `unlockablecinematic` (247) only at `+0x54` / `+0x70` / `+0xa8`; no reference to `unlockablemovie` (129) or `uidialogyesno` (121). Working Script 102 calls `unlockablemovie` at `+0x54` / `+0x70` / `+0x8c` / `+0xe0` and `uidialogyesno` at `+0x1c0` | offline |
| Cinematic DTP and thumbnails | DTP section 36 (size 21,984): root `+0x18` = 46 records, root `+0x1c` -> `0xf90`; stride `0x1c`; record ids 178..223; names at record `+0x14`, unique, `001_pro_corridor` .. `340_hel_endgame`. Every name maps to `pc-w\image\<name>.raw` in `bigfile.000`; all 46 are `!WAR` format 3, 570x320, 32 bpp, pitch 2280, 729,728 bytes, 46 distinct blobs | DTP section 37 (size 22,672 in Title Update, 21,984 in retail layers): root `+0x18` = 46, root `+0x1c` -> `0xf90`, names at record `+0x14`; the same 46 unique names as PC | offline |
| Observed flow (test redirect) | Opens from Extras, shows list with live lock state and beta thumbnails; selecting an entry shows warning text 471; dismissing only hides the panel and starts no movie | Not redirected on Xbox | in game (PC test) + offline |
| Test setup | Steam PC build `B361_hair` (`f25e1ab3`), core exe stage 62 (`074981bd0556ba1fc59d1fbfc68cb049`, unchanged), test redirect in `mods\generalbank.drm` only (decoded Script 7 data `+0x1b724`: `0x10000b58` -> `0x10000b54`, one byte); not part of any build | Not tested | in game (Dec 2026) / offline |

## 9. Uber objects (state graph in a DTP)

### 9.1 Object command table

| Item | PC | Level |
|---|---|---|
| Uber block | `[object DTP + 0xc8]` (magic `0x8080b00b`): `+0x8` node-list count, `+0xc` node lists (0x54 B: `+0x4` node count, `+0x8` nodes of 28 B with transitions `+0xc` / `+0x10` and actions `+0x14` / `+0x18`), `+0x10` / `+0x14` the object command table. Each link (part) of a multibody object is in its own node at run time | offline (per-link nodes seen in game) |
| Command table | `+0x10` entry count, `+0x14` entries of 12 B {`+0` word, `+4` record count, `+8` records}; records of 12 B {link index, message kind, value}. The script native `uberobjectcommand (object, entry)` sends one entry: every record goes to its link | offline |
| Executor | vf+4 of the multibody anchor `0x4d77a0`: entry index checked against `+0x10`; per record the link index is checked `0 <= link < anchor+0x70` (`0x4d77e1` / `0x4d77e7` / `0x4d77e9`; out of range = record skipped, no crash), the link found through `0x5b39d0`, the record sent to `0x4d7680` (call at `0x4d7827`) | offline |
| Delivery | message kind 4 = command: a transition with condition 16 whose argument equals the value fires (`0x4d5bb0`). A value that no transition of the link's current node matches is dropped silently, as is every event while the link runs a transition (`[uber+0x80] != 0`) - there is no queue | offline |
| Byte order (rule R8) | every word of the table (count, entry words, record words) is a u32. Base game, 207 objects with an uber block (Xbox title update / layers vs PC patch / bigfile): 1 214 informative words byte-reversed Xbox -> PC, 0 kept, 0 other (`tools/uber_record_order_fix.py proof`) | offline |
| Other uber records (R1 - R7) | the same tool checks the record fields the converter got wrong elsewhere: joint record bytes `+0xc` / `+0xd` (two u8 indices, kept), joint-range `+4` (u32), object-check count (u32; a kept Xbox count 3 reads 50331648 and the check is never true), joint mask `+0x5c` and limit masks (u8, kept), transition `+0x34` and `+0x10` (kept). Proof on the same 207 base objects: 0 words would change | offline |
| DLC data | B281: `dlc2_uo_machine_column` DTP 25548, 4 of the 67 table words wrong (6 entries, 18 records): entry 2 record 0 value `00 00 02 00` (swapped as a u16 pair) = command 0x20000 instead of 2 for link 0; entry 5 record 1 kept in Xbox order (link 0x01000000, skipped by the bounds check). No other word of the 73 uber DTPs in B281 breaks R1 - R8 (`scan`). `fix` changes exactly these 4 words (headers and relocations identical); `scan` then exit 0. Another conversion of the same file (our tree, 2026-11-29) had the u16-pair value in entry 2 record 2 (link 2) and entry 5 record 2 value `00 00 00 05` wrong as well - the same rule finds both | offline |
| Machine column sequence | multibody 11688 with links 0 / 1 / 2 (three nested stages, models 0 / 1 / 2). The switches of `dlc2_machine_room` send one entry each: entry 0 from dispatcher 10175 (corkscrew 11676), entry 1 from dispatcher 10181 (weight switch 11685, also punch switch 11693), entries 2 and 5 from dispatcher 10183 (weight switch 11687, the third switch), entry 3 from dispatcher 10184 (trigger volume 11695). Entry 2 = command 2 to links 0, 1, 2 (`idle_two -> idle_three`) | offline (script scan) |
| Fault and fix in game | the link whose entry-2 record carries command 131072 stays in `idle_two` while the other two reach `idle_three` (B281: link 0 - this matches "column part 0 stays at its second stage" in `CHANGELOG.md`; our tree: link 2, seen in game 2026-11-30 with the table showing `command 131072`). The column is never complete; pillars, rays and a yeti that follow are never born. With R8 applied (our build, 2026-12-01): the table reads `command 2` for every link, the column rises stage by stage (`idle_one`, `idle_two`, then all three links `idle_three` after weight switch 11687); leaving through trigger volume 11695 / dispatcher 10184 puts all links in `idle_sunk`, "Machine power turned off", the energy pillars and yetis appear; DLC 2 played to the credits | in game (our build, Steam) |

## 11. Triggers, trigger volumes, planes

### 11.1 Water volumes

| Item | PC | Level |
|---|---|---|
| Object and intro data | water volume = object 7, intro data type 11; `WATERVOLUME_ProcessIntroData` `0x6ac720` (retail `0x823bc838`) reads the block from intro data `+4` (after the type word 11) | offline |
| Block `+0x10` | {u16 0, u16 intro id of a linked instance}: `+0x12` u16 -> `INSTANCE_Find` -> volume `+0xb4` | offline |
| Block `+0x4c` | {u16 -> volume `+0xc0`, u16 flags -> volume `+0x7c`}: flag 0x2 ocean (set in every base-game ocean unit), 0x4 / 0x8 surface parameters, applied in `WATERVOLUME_Init` only when a linked instance exists | offline |
| Other block fields | `+0x34` f32 start depth offset (> 0: depth = bottom + value), `+0x48` f32 -> volume `+0x78` | offline |
| Byte order | `+0x10` and `+0x4c` are **u16 pairs**, not u32. Base game: 21 units, 55 volumes paired Xbox / PC by rounded position: `+0x10` = {0, id} on both sides 55 / 55 (id renumbered with the unit's intros); `+0x4c` keeps the u16 pair in 13 / 13 volumes where the two orders differ. Reader widths match (u16 reads at block `+0x12`, `+0x4c`, `+0x4e`) | offline |
| DLC data | B270 / B281: 30 volumes in 12 unit DRMs, 27 `+0x10` words in 11 DRMs swapped as u32 (DLC1 7 of 8, DLC2 20 of 22) -> the PC reads linked id 0; 3 more hold a value that is neither byte order of the Xbox word (`dlc_watertunnel` 1, `dlc_yggdrasil_hall02` 2). Check / fix: `tools/watervolume_ids.py` | offline |
| Effect of linked id 0 | the volume finds no linked instance, so the surface parameters `WATERVOLUME_Init` takes only with one are skipped | hypothesis |
| Bottom / top | from the markup box (`InitMarkupBox` retail `0x823bb170`); a depth below the bottom -> depth = top | offline |
| Water level by script | the level is moved by script: the water volume script's native function (`SetWaterDepthToMarkerZVal` by prototype order) looks the marker id up in the unit DTP marker intro list (root `+0x1c` count / `+0x20` records of 0x90 bytes, object 0xfffa) and posts the new level; an unknown id only prints "Problem" and changes nothing | offline |
| `dlc_dungeon` water | the dispatcher (script 20418) lowers the water while the sticky `WaterFlowing` is false and raises it otherwise; main room 9594 (script 20415) markers 9622 (low, z -12291) / 9621 (high, z -11126), sewer 9490 (script 20774) markers 9602 / 9623. `WaterFlowing` is set only by the sluice gate in `dlc_water_wheel` (second visit) | offline |
| Drowning | land enemies in deep water: `ENEMY_CheckThenDrown` (`IsUnderwater` against directionalDeath `+0x34`) -> message 0xab -> drown death | offline |

## 12. Lara's state chart (player moves)

### 12.1 DLC 2 player chart (`doppelganger_casual` DTP 20212): child ids and transition-index lists

| Item | PC | Level |
|---|---|---|
| Child id list | an object DRM's root DTP (type-11 section `+0` = DTP id) points at `+0x48` to a 0-terminated u16 list of the objects loaded with the object. PC id = the Xbox id remapped by name through the object lists (base objects 1..821 change their id, the DLC objects from 822 keep it, as `tools/objlists.py` merges the lists). Base game: 794 object DRMs with a list pointer on both sides, 96 lists not empty, 178 ids, every one renumbered and every one equal to the remapped Xbox id, 0 against (`tools/dlc2_player_chart_fix.py proof`) | offline |
| State records and transition-index lists | state record 0x28 bytes: `+0x00` u16 id, `+0x0e` u16 transition count, pointers at `+0x14` / `+0x18` / `+0x1c` (= `+0x20`), `+0x10` / `+0x24` zero. `[+0x1c]` = u16 list of indices into the chart's transition pointer array; transition block 0x14 bytes {u16 target, u16 kind count, u16 condition count, u16, pointer kinds, pointer conditions, u32}, condition {u16 key, u16 id, u16 value, u8 flags (bit 0 = NOT), u8} | offline |
| Order is data | the chart walk `0x787570` checks a record's own transitions in list order and takes the first whose conditions hold, then the parent record's | offline |
| Rule | the PC keeps the order of every list. Base `lara.drm` (Xbox DTP 12647 / PC DTP 850): 1 418 records, the PC array has one transition more (2 374 against 2 373 slots, the later slots renumbered); of 1 015 lists 183 keep the same indices, 1 013 the same transitions in the same order, 2 hold other transitions (PC content changes), 0 the same transitions in another order; no PC index out of range. So when a converted chart has the Xbox transition array slot by slot (same size, same block per slot), its lists are the Xbox lists, each u16 on its own | offline |
| B281 | `doppelganger_casual` DTP 20212 (root DTP of object 857): child list `+0xde` holds 53, 52, **70**, 858, **71**; the Xbox list (pack11) is 69 bullet_hit, 68 fx_saving_grab_prompt, 70 camerashakes, 858 player_tru_dlc2_extension, 71 g_healthpack -> PC 53, 52, **54**, 858, **55** (in the merged list 70 / 71 are `pr_spear_concentrated` / `pr_thorbolt`). Two records with id 65535 (`+0x3e5b8`, 5 transitions at `+0x56810`; `+0x3e810`, 4 at `+0x56870`) hold `1765 4 9 8 12` / `1765 4 9 8` instead of the Xbox `... 8 9 ...`: the word `+0x56814` / `+0x56874` was swapped as one u32, the neighbours as u16. The transition array (2 480 slots) points to the same blocks as the Xbox, so the indices mean the same transitions. 6 u16 words; check / fix: `tools/dlc2_player_chart_fix.py` | offline |
| Effect of the child ids | with 70 / 71 the player object loads the spear and thor-bolt projectiles instead of the camera shakes and the health pack object; what that changes in game was not checked | hypothesis |
| Effect of the order 8 / 9 | slot 8 (-> record 90) needs condition 610 == 1 NOT to hold, slot 9 (-> record 618) needs 610 == 1, neither has kinds; so in one check at most one of them holds and both orders take the same transition - no change in game expected (offline from the data, assuming condition 610, the markup test `0x782810`, gives one value per check) | offline / hypothesis |
| Costume clone | `dlc_doppel_costume_a` is built from `doppelganger_casual` (19.1) and carries the same DTP 20212: in B281 the same 6 words; `tools/doppel_costume_clone.py build` on the fixed file gives the clone the fixed words | offline |
| Conditions of a transition | all must hold (`0x785920`); bit 0 of the flag byte turns the answer round (`0x782130`). Number 660 with key 661: `[P+0xa80]` == value (`0x7649a0`, P = `[0xfadb58]`) | offline (code) |
| Transition 85, "ground to hurdle" | leads from nine ground states (start of a run, run, stairs, sprint on stairs, landing at a run) to record 952 "hurdle_attach"; names from the chart of `dlc_costume_a`, which has them. Its list: 610 is 610; 660 is not 0, 1, 2, 4, 11, 12; 698 is 9; 202 is not 1. Two more transitions lead from the ground to 952: 87 "ground to hurdle down" (698 is 7) and 86 "ground to wall stop" (490 is 3) | offline |
| Fault in seven files | the chart (DTP 850 in `lara`) of `dlc_costume_b` / `c` / `e` / `f` / `j` / `o` and `lara_doppelganger` has `01 00 00 00` at `+0x7584c` (660 is 1) instead of `00 00 01 00` (660 is not 0). With "660 is not 1" behind it the list can never hold. It is the only list of the chart that asks for a thing and its opposite, and the only word in which these charts differ from the base game apart from the numbers of their own sections. The Xbox files have the right word. Rule `conditions` of `tools/dlc2_player_chart_fix.py`, step B362_hurdle. On the way over, the chart is in 971 "hurdle_low_over" or 974 "hurdle_low_onto" | in game (six outfits: 0 of 28, with the step 27 of 28) |
| What the player notices | in a DLC 1 outfit Lara should not go over a low obstacle by herself when she walks or runs against it; the other two ways and a jump are not affected | hypothesis, not tested in game |

### 12.2 Finisher Y: player states 1008 / 1015 (state slots, TU layout)

| Item | PC | Level |
|---|---|---|
| State record | 7 u32 {id, slot 0..5}. The game uses the table pushed at `0x768b99` (`.tuext` copy `0x1238d00` since `up.s1.tables`; the retail table `0x8b0a50` is unused). `0x785600` -> `0x7843a0` store the slots in the state node: slot 0 -> node +0x20, 1 -> +0x24, 2 -> +0x30, 3 -> +0x34, 4 -> +0x28, 5 -> +0x2c | offline |
| Slot calls | cdecl, one argument = the state machine (the object with +4 chart / u16 +2 section and +8 instance), result ignored, a 0 slot is skipped, no parent fallback. Enter walk `0x785a30`: slot 1 if the state was already active, else slot 0; second enter walk `0x785ae0`: slot 5 / slot 4; exit walk `0x7859a0`: slot 2; per frame `0x7857d0` (while machine +0x500): slot 3. Same slot numbering as the Xbox (the same records hold the same handlers at the same indices) | offline |
| Record 1008 | PC 1.1 = retail `{1008, 0, 0, 0, 0, 0x76d9a0, 0}`: slot 4 stores FaceTarget(target) in gameTracker +0x1270 and the target point in +0x1260, no channel write (the leap is root motion). TU `{0x3f0, enter 0x8245f7b0, 0, empty 0x82455a38, tick 0x8245fa40, 0, 0}`: enter takes targeter 7 and keeps the handle; enter and tick aim the anim channel `[[M+8]+0x280]+0x14 + section * 0x320` at the target (mode 3 +0 point, +0x10 face, +0x20 n * 100 or frame count, +0x24 = 3; mode 2 while `[g+0x31c]`, byte `g+0x320` and u16 `[[g+0x31c]+0x40] == 2`) | offline |
| Record 1015 | slot 0 (PC `0x75e0e0` -> `0x71d8c0`, TU `0x8245fde8`): target of slot 7 into CM +0x48 / +0x4c, CM +0x1fc bit 30. Slot 2: retail / PC `0x75e0f0` -> `0x6e66d0` clears the handle and the bit; TU `0x8245fe58` ("ThrallFatalityEnd") first kills a target still valid (`0x641650(t, &v, 0, 0, 0, 0, 1)` on the PC, v = player - target with z = 0) | offline |
| PC twins of the TU callees | targeter `0x71c9a0` (thiscall, slot 7 = `.tuext` data level +0x478 = the TU slot 7), FaceTarget `0x76a750`, n `0x75f3e0`, channel writers `0x438d00` (mode 2) / `0x438dc0` (mode 3) / `0x43e480` (mode 3 with frame count), death switch `0x641650`, handle check / set `0x5b39d0` / `0x5b39f0` | offline |
| Layout PC vs TU | the TU inserted 0x10 bytes in the state machine: the PC block +0x4f0..+0x4fc (byte +0x4f0, u16 +0x4f4, +0x4f8, +0x4fc section) is at TU +0x500..+0x50c, and the TU handle at machine +0x4f4 / +0x4f8 has no PC field. The TU inserted 4 bytes in the gameTracker before +0x540 (targeter fallback PC / retail +0x540, TU +0x544). Same on all three: gameTracker +0x504 CM, +0x31c / +0x320, +0x1260 / +0x1270; u16 `[[g+0x31c]+0x40]` (0x84-byte element of `[level+0x630]`); CM +0x48 / +0x4c / +0x1fc; object +0x14 flag 0x400000, +0x20, +0x44 id. Player: PC `[0xe7f094]`, TU `[0x82efb458+0xc]`; gameTracker: PC `[0xfadb58]`, TU `[0x829892b0]` | offline |
| Fix | exe entry `ours.fin1008` (chain stage 39, on stage 38 `combat`): TU enter / empty / tick in record 1008 slots 0 / 2 / 3, TU exit in record 1015 slot 2, code in `.tufin`; the kept handle lives in `.tufin` data keyed by the machine. Deviation D1: slot 4 keeps the retail `0x76d9a0` (the TU drops it, but the TU also rewrote state 231, `0x82464160` against retail / PC `0x75f550`, which reads the +0x1260 / +0x1270 blackboard; other PC readers `0x717d59..0x717e78`, `0x738da5`, `0x76ca71`, `0x76eaf4`) | offline (exe not played); the fork's run-time translation 5 / 5 in game (issue #60) |

### 12.3 Jump records of the player block (flag word `+0x2c`)

| Item | PC | Level |
|---|---|---|
| Jump table | player block P (the target of the player object DTP's relocated pointer `+0xc8`, 0x1034 bytes, air maximum s16 `+0xf8` = 4000): count s32 `P+0xde4`, `P+0xde8` -> {u32 jump id, record X*} (lookup `0x6f1950`(id)), records of 0xfc bytes. Base `lara`: 106 records; `doppelganger_casual` DTP 20212: 111 records | offline |
| Flag word `X+0x2c` | a bit field. While Lara hangs on a box (`[ebx+0xc94]` != 0) the jump target search tests it at `0x771c96`: bit `0x10` set -> the hang box is not excluded; bit `0x20` -> the whole hang box is put on the exclusion list (`0x780e00`, segment -1), which the target search `0x70f300` skips. A round tub ring is one box, so its next ledge piece is excluded only with `0x20` | offline (code) |
| Fault | `doppelganger_casual` DTP 20212 has no same-size base twin (route `convert`); the learned type-7 word table classed `+0x2c` as a DTP id and sent it through the DTP id map (Xbox DTP 1056 -> PC DTP 857): Xbox `0x00000420` -> PC `0x00000359` in 17 records (jump ids 73 - 77, 80 - 88, 90, 91, 99, among them the hang kinds 86 / 87). `0x359` sets `0x10` and clears `0x20` (and changes `0x400`, `0x200`, `0x100`, `0x40`, `0x8`, `0x1`): at the end of a ledge piece the search finds the piece Lara hangs on (`T+0xa64 == T+0xc94`), condition 610 holds, and states 455 / 456 / 459 take the ledge end jump #523 (left: #522 from 453 / 454 / 458) before the shimmy #436 (issue #68, goo room tubs) | offline |
| Rule | `tools/jump_flags_fix.py`: PC `X+0x2c` = the Xbox word byte-swapped (u32), records paired by jump id. `proof` on the base pairs `lara` / `lara_casual` (Xbox layer2, PC files): 212 records, 212 = rule, 0 breaks; 34 of them hold Xbox `0x420` and the PC keeps `0x420` (the word is no id) | offline |
| DLC data (B289) | 34 words in 2 DRMs: `doppelganger_casual` 17, `dlc_doppel_costume_a` 17 (the clone of 19.1, paired with the casual's Xbox original). The 6 other player DRMs with an Xbox source (`lara_doppelganger`, `dlc_costume_b` / `c` / `e` / `f` / `j` / `o`): every flag word right. B270 has the same 34 words. `fix`, then re-scan 0 | offline |
| Visible? | played 2026-12-10 with the B289 kit files in the goo room: without this step `450 -> 464 -> #522` and `#523` at the tub ends, and 0.4 s after a #522 a death with full health (2600 -> -9745, a hit of 12345 without an attacker); with this step two sessions incl. a full circle around the top tub: 0 x #522 / #523, the shimmy `450 -> 463 -> 436` / `450 -> 464 -> 437` as on Xbox. What kills Lara after #522 / #523 is not known | in game / cause of death open |

### 12.4 Diagnostic loggers in the exe (stages 20 and 22, no longer called since stage 61)

| Item | PC | Level |
|---|---|---|
| Animation start `0x441fb0` | thiscall on a channel, 6 arguments {animation header, number, 2 floats, a value, last argument = +4 of the 12-byte track record, may be 0}. Callers: `0x442f18` (state node `0x4428a0`), `0x4449f1` (thunk `0x4449c0`, from `0x5b4bb0`), `0x444faa` (`0x444f30`, the same animation on every channel, from `0x5b4c80`). Logger `0x1240e00` of stage 20: 64 entries of 64 B at `0x123fa10`, count `0x123fa00`, index `0x123fa04`, only for numbers above 2 | offline; the ring read in four dumps |
| Its fault | the logger reads `[ebp+4]` .. `[ebp+0x20]` as if every caller had a frame there. `0x444f30` keeps the last argument in ebp: with 0 the logger reads address 8 at `0x1240e54`. The retail code takes a 0 there: 19 of the 246 starts in the rings of the four dumps have one, all from `0x4428a0` | emulated; no dump known |
| Conditions `0x785920` | walks the 8-byte condition records of a transition (handler from `0x784c50`, call at `0x785967`), stops at the first that is false. Logger `0x123f860` of stage 20: result per hash in the 256 B at `0x1240a10`, 16 entries of 32 B at `0x1240b20`, count `0x1240b10`, written when an answer changes. It also holds the NULL test of stage 9 `s1` (`0x123db03`): no handler = false; the retail call would go to address 0 | offline |
| Wall test `0x7594c0` | 0 = no wall, 1 = hit but a later test failed, 2 = wall; behind two conditions (`0x7597e0`: == 2, `0x759800`: == 1). Loggers `0x123f908` / `0x123f930` (entry and return) and `0x1240f68` (ray result) of stage 22: 4 entries of 32 B at `0x1240d30`, count `0x1240d20`; the return address waits in one global cell (`0x1240d2c`) | offline |
| Cost | instructions per call: 64 per animation start (18 for the numbers 0 to 2), 29 per condition (51 when its answer changed), 52 per wall test (74 when its result changed). No file access | emulated |
| Stage 61 `nodiag` | the four sites hold the code from before the loggers: retail bytes at `0x441fb0`, `0x7594c0`, `0x7595a7`, the jump to `0x123db03` at `0x785967`. Gates `check_nodiag.py` 33 / 33, `emu_nodiag.py` 32 / 32 | offline, in game (next row) |
| In game (Proton, 2026-12-26) | the exe `276ff49e` (with the loggers), Lara stands still: the count of the conditions `0x1240b10` goes up by about 360 a second, the one of the animation starts `0x123fa00` goes up too. The stage 61 exe: main menu, then three levels (DLC 2, DLC 1, base game) with running, jumping and shooting: both stay 0, where the stage 60 exe has 665 animation starts and 16 297 conditions after the same three levels. The bytes of `nodiag` in the exe `074981bd` (with one more proposed stage, `notify`): both stay 0 while 64 rooms are loaded, no crash. A wall run and a whole fight were not played | in game |

### 12.5 Player chart of the costume packs (`dlc_costume_a`, `_h`, `_k`, `_l`, `_m`, `_p`)

| Item | PC | Level |
|---|---|---|
| What it is | the DTP the object names at `+0`, 1 252 760 bytes: the chart of the Xbox base game (DTP 12647, 549 808 bytes) built with names. All 15 494 blocks of the base chart are in it with the same words; only the numbers of the file's own sections differ (15 times the chart itself, `+0xd8` the mesh, three child tables). 6 539 pointers more lead to texts, at places where the base game holds 0: state record `+0x24` ("default", "ground"), transition `+0x10` ("to_goto_state"), jump record ("RunningJump"), helper records of 0x20 and 0x34 bytes | offline |
| Behind it | a list of 24 250 memory blocks {u32 hash, u32, u32 0, pointer} with an array of pointers to them. No pointer of the chart or of another section leads there, so nothing reads it; the byte order is not known | offline; not read: hypothesis |
| Base pair | Xbox DTP 12647 / PC DTP 850, blocks matched over the pointers: every word is another byte order of the same value but for transition numbers (one transition more on the PC, at 364: the later ones count one more, also in the u32 lists of 72 records of 20 bytes, "to_goto_state"), numbers of data tables (own chart, the child tables, activities of type 3 and 5), numbers of objects (`[+0x48]`, `+0x70c` of the block at `[+0xc8]`) and about 30 words with other content | offline |
| Rule | the PC word at the same place. A transition number keeps the Xbox value, because the costume keeps the array of the Xbox; a table number becomes the one of the file. `tools/costume_chart_fix.py proof`: the ten Lara files, each with the pair of another file, 1 115 304 words, 0 wrong. The ten charts differ in 19 to 21 words only, so this proves the matching and the numbers, not ten different charts | offline |
| Wrong after the converter | 28 424 words, the same in all six files. After `costume_fixes.py` (state records with an empty list `+0x20`) and `engine_walk_check.py --fix` 23 384: 10 301 in conditions, 5 146 in activities, 1 707 in heads and lists of the state records, 1 224 in heads of transitions, 5 006 in other blocks (jump records, tune values, the count of the transitions). 1 464 of the 6 129 activities then name a number that is in none of the tables of the exe | offline |
| Open | four words: `+0xd8`, `+0x36800` (60, on the PC 64, meaning not known), the value of activity 1102 in two lists that have one entry more on the PC. The converter writes all four as a u32 | offline |
| In game | with such a chart the game stops when the outfit is put on (`a` and `k`, 2026-12-26). Which kind of record does it is not known | in game |

### 12.6 Which in-air animation a jump gets (stage 63 `veinreach`)

| Item | PC / TU | Level |
|---|---|---|
| Who chooses | an animation script: state 0x137 of the doppelganger's chart (base twin 0x12b, "jump_inair_to_ledge") starts blend entry 140 = DTP 22428. It asks the exe about the jump target and plays node 0x47a `inair_hand_*` (arms out) or 0x47d `NG_InAir_Feet_Forward_*` (nothing to hold on to) | offline (code, data) |
| Its questions | 102 script functions, table `0x8abf90`. The title update changed one, number 0x31: retail `0x823ee1e0` = PC `0x6e9e00` answers bit 22 of the target's flags (game `+0xa6c`); TU `0x823f08c8`: that bit, or the jump target (game `+0xa64`) is a markup of type 22, a rock vein | offline (code) |
| Effect | a vein has none of the flags, so on the PC she flew at it feet first until she stuck to it; with the title update's answer she reaches out | in game (stage 62 and 65, 2026-12-30) |
| Fix | stage 63 `veinreach` (`ours.veinreach`, B365 provisional, on stage 62): site `0x6e9e05` -> `jmp 0x1244550`. Gates `check_veinreach.py` 33 / 33, `emu_veinreach.py` 3 / 3 (17990 cases) | in game 2026-12-30 (ledge 2527 to vein 2569, `dlc2_goo_room`) |

## 13. Enemies

### 13.1 Instance -> brain

| Item | PC | TU | Level |
|---|---|---|---|
| Brain pointer | `[[inst+0x2d0]]+0x2ec` (0 = no brain); stored by the enemy init `0x63c190` at `0x63c215` | | offline (code) |
| Brain | ctor `0x634020`, 0x5040 bytes | 0x50a0 bytes | offline (code) |
| Has a brain | enemy data `[inst+0x50]` magic 0xdaf00018 with byte `+0x18` (tune count) > 0 (`0x63c1b5` .. `0x63c1d3`) | | offline (code) |
| Function table | `0x8abbb8`: init `0x63c530`, process `0x638d40`, message `0x627a80` -> `0x6254b0` -> default handler `brain+0x1c44` = `0x63b330`; query `brain+0x1c48` = `0x632200` | | offline (code) |
| Behaviour tree byte | `0x63c2e2`: 1 Creature, 2 CreatureVolumetric, 3 Thrall, else Soldier (tree vtables `0x857964` / `6c` / `74` / `7c`) | | offline (code) |
| Intro data optional | the enemy init reads the intro data `inst+0x104` only behind NULL tests: tune select `0x637730` (no intro data -> tune id = object data `+0x10`, else intro data `+0x84` / `+0x68`) and the spawn setup `0x625200`. A spawned enemy without intro data gets brain, tune, senses and behaviour tree, but no patrol / spawn behaviour | | offline (code) |
| Health at birth | init: brain ctor LP 1.0, tune `0x637730`, then the first tune record with a health record `+0x3c` -> `0x620cc0` -> LP `+0x2c64` / `+0x2c6c` by the EnemyHP step of the player tailoring (`[[0xc59264]+0x3ef98]`: easy / medium / hard value of the record); no record = LP 1.0. A spawned `viking_thrall` had LP 350 like the placed ones | | offline (code) + in game (fork build) |
| Enemy objects | 26 objects carry enemy data: base 21 (`shark_blueshark`, `merc`, `merc_deux`, `bat_enemy`, `tiger`, `naga_green`, `naga_red`, `small_albino_spider`, `small_brown_spider`, `small_brown_spider_no_jump`, `panther_thrall`, `cat_panther`, `poacher`, `poacher_long_range`, `mayan_thrall`, `viking_thrall`, `giant_albino_tarantula`, `giant_albino_tarantula_blind`, `yeti_thrall`, `yeti_thrall_yggdrasil`, `shark_greenland`), DLC 1 `knight_thrall`, DLC 2 `viking_thrall_dlc2_`, `yeti_thrall_dlc2_`, `yeti_thrall_armored_dlc2_`, `viking_thrall_tutorial_dlc2_`; none in `jellyfish_a`, `amanda`, `natla_end`, `natla_thrall` | | offline |

| Brain field | Meaning | Level |
|---|---|---|
| `+0x08` | AI gate bits (bit 0x800: the damage function returns at once) | offline (code) |
| `+0x0c` | bit 0 melee flag, bit 1 "skip death check" | offline (code) |
| `+0x168` / `+0x16c` | current tune / tune id | offline (code) |
| `+0x170` / `+0x1a0` | EnemySensesControl / 12 sense slots of 0xe0 bytes | offline (code) |
| `+0x11a0` | bits 1 / 2: get-up decision (13.2, state Land) | offline (code) |
| `+0x11e0` / `+0x1254` | behaviour tree / state machine | offline (code) |
| `+0x125c` / `+0x1260` | current state object, layer 0 / 1 | offline (code) |
| `+0x18f8` / `+0x18fc` | requested state | offline (code) |
| `+0x1c44` / `+0x1c48` | message / query handler | offline (code) |
| `+0x2c60` | health component (`+0x2c64` LP, `+0x2c6c` health from the tune) | offline (code) |
| `+0x2c84` | EnemyHP step the LP was computed for | offline (code) |
| `+0x4e10` | EnemyTargeting | offline (code) |
| TU block | TU only: `+0x2c7c`, `+0x5080` Vaulted clock start (ms), `+0x5084` saved time multiplier, `+0x5090` / `+0x5094` companion handle. The TU block sits before the brain's tail: TU `+0x5088` = PC `+0x5030` (shift 0x58), so the TU fields from about `+0x5030` on have no room in the PC brain | offline (code) |

Tune (enemy data `+0x1c` array, count `+0x18`, default `+0x20`; names from the 69 retail getters
`EnemyObjectDataControl::get_*`): `+0x1c` parent tune, `+0x30` senses, `+0x3c` health, `+0x58` wrestle, `+0x64`
directionalDeath (regeneration data), `+0x68` .. `+0x70` rangedAttack1..3, `+0x80` .. `+0xac` meleeAttack1..12 (13.5),
`+0x11c` spawn, `+0x13c` meleeController.

### 13.2 Enemy state machine (not Lara's chart)

State objects are static (name `(char*)[obj+8]`, name tree `[0xecfb4c]`, 79 names); `IsInState` `0x6711f0`. State
data `(brain+0x1273 + (slot + 2 x layer) x 0x19c) & ~0xf`, data `+0x198` = state object (same on PC, retail and TU).
Helpers: switch `0x671d30`, by object `0x63d4a0` (TU `0x8230bf78`), typed data `0x63d6e0`, refusing path `0x671080`.
Vtable slots (18): 7 Enter, 8 / 9 per frame, 10 message, 11 query, 12 Exit, 13 interruption (Xbox the same).

| State | PC object | Vtable / slots | TU | Level |
|---|---|---|---|---|
| Land | `0x8ae808` | `0x858c5c`; slot 9 `0x65afe0` (LP <= 0 -> LandDeath at `0x65b1aa`; LP > 0 and brain `+0x11a0` bit 1 and not bit 2 -> Getup) | slot 9 `0x82328aa0`, TU-only slot 13 `0x82329060` | offline (code) |
| Getup | `0x8ae82c` | | `0x82779b20` | offline (code) |
| Vaulted | `0x8ae8bc` | `0x858e14`; Enter `0x64fcf0`, anim end `0x64ff30` (calls the death check), message `0x64ffe0` | TU-only Enter `0x8232b630`, message case 0xbe `0x8232be54`, slot 11 `0x8232c068`, Exit `0x8232b930` | offline (code) |
| Death | `0x8ae904` | `0x858edc`; slot 7 `0x66c500` (death event 31 via `0x66c310`); slot 8 `0x66c950` builds the chunkdoll | `0x8232cd50` | offline (code) |
| LandDeath | `0x8ae928` | slot 7 `0x66ccf0` | `0x82779c1c` | offline (code) |
| DrownDeath | | `0x66da90` | | offline (code) |
| Attack / FinishAttack | `0x8ae970` / `0x8aeb20` | FinishAttack via `0x65c660` | | offline (code) |
| MeleeAttack | `0x8aea00` | `0x85912c` (13.5) | `0x82779cf4` | offline (code) |
| Fall | `0x8ae79c` | `0x858b34`, slot 9 `0x65adb0` (damage type 8) | | offline (code) |
| RegenerateDeath | `0x8afa4c` | `0x85b0d4`; slot 7 Enter `0x67ed20`; slot 9 `0x67ee20` (clock >= wake -> Regenerate); slot 10 `0x682490` (only message 0x11c); slot 11 `0x682510`; slot 12 Exit `0x67eeb0` | vtable `0x8206ea40`, Enter `0x8235dff8`, slot 10 `0x8235e3a8` (TU-only), slot 12 `0x8235e338` | offline (code) |
| Regenerate | `0x8afa70` | `0x85b134`; slot 7 Enter `0x67eef0`; slot 10 `0x682680` (message 0x11c: brain `+0xfe8` set and ShouldRegenerate `0x67f040` -> `0x614ee0`, else `0x65ac80`); slot 11 `0x67efe0`; slot 12 Exit `0x67ef80` | slot 10 `0x8235e998` | offline (code) |

| Item | PC | TU | Level |
|---|---|---|---|
| In a death state | `IsInDeathState` `0x640e90` (Death, LandDeath, DeferredInstantDie, DrownDeath, Fade) | `0x82324700` | offline (code) |
| Death switch | `0x641650` (cdecl, 7 arguments, `EnemyDeathSwitchData` 0x20 bytes, `+0x14` kind; kind from `0x613b40`: type 4 -> 7, 0xe -> 0, else 5). Its end `0x64170b` calls `0x63d6e0`(inst, Death, &data, 0) -> `0x671d30` (files the request; unless the current state refuses, the machine switches at once through `0x671c10`) | `0x823258c8`: inlines the same call with the same callee and arguments - no port needed | offline (code) |

### 13.3 Damage

| Item | PC | TU | Level |
|---|---|---|---|
| Damage function | `0x637590` cdecl, 7 arguments (inst, vector, f amount, reset, type `[esp+0x14]`, subtype, flags*: bit 0 death check, bit 1 stamina); brain `+8` bit 0x800 returns at once | `0x822f60e0` | offline (code) |
| Type switch | `cmp esi, 0x10` at `0x637619`, byte table `0x6376c4`, jump table `0x6376b8`: A damage + death check `0x637630`, B stamina `0x637685`, C nothing `0x6376b1` | bound 0x1b, 28 entries: 17 -> nothing, 18..27 -> A. On PC 1.1 the DLC 2 types 18..27 do nothing (thralls never die); the exe chain stage `dmg` (`up.dmg` in `docs/EXE_PATCHES.md`) widens the switch as the TU | offline (code) + in game (thralls die with the stage) |
| Type names | 0 Light, 1 Medium, 2 Heavy, 4 Explosion, 6 RigidBody, 8 Falling, 10 Fire, 11 Stamina (B); C: 3, 5, 7, 9, 12, 15 | Lara in DLC 2 (`doppelganger_casual` DTP 20212): combo 18..25, shadow moves 26 / 27, shadow step 17, finisher 1 / 4 | offline (code, data) |
| Health component | `0x62e370`: a mask bit `+0x1c + (type >> 5) x 4` absorbs; else LP (`+4`) -= amount, `+8` += amount; then `0x62e180`; stamina `0x620ea0`. The one-hit-kill cheat byte `0xe91ffd` makes `0x62e39f` store LP 0 whatever the amount | `0x822f90b8` | offline (code) |
| Hit message 0x11c | `0x63aaa0` (from `0x63ad50`): type = message `+0x50`, subtype `+0x64`, argument `+0x6e`; builder `0x63c9b0` (0x80 bytes, 22 arguments); Lara's senders `0x6e6840`, `0x71917d`, `0x71d871`, `0x75519e` | | offline (code) |
| Kill | `0x6376e0` (amount = LP, flags 3; from `0x63831c`, type 6) | | offline (code) |
| Damage to Lara | LP `[[0xfadb58]+0x628]`. `0x6f5030`(f amount, int type, source): returns in cheat / god mode; type 8 unscaled, types 8 and 5 skip the hit cooldown `+0x638`; then `0x6f4f70` (LP -= amount x the difficulty factor `[[0xe7ee50]+0x24]` entry `+0xc` unless raw), `+0x63c` = type (the last damage type, the only cause field; there is no "last attacker" field). Call sites by cause: `0x71f7b1` hit records, `0x741378` type 6 crush kill, `0x755397` type 3 drowning, `0x75d176` type 8 fall landing, `0x79412b` / `0x794284` type 8 script natives, `0x6ab89f` type 1 an object. Player message 0xd(n) -> `0x6f5140` = untyped damage | | offline (code) |
| Instant death | `0x6f55a0`: stream flags \|= 0x80000, player tracker `+0x968` / `+0x960` \|= 0x8000, LP = 0, no type written; its only callers are the two slots of `DeathState` (scripted / volume deaths); the in-game frame serves the restart request at `0x5dfcba` | | offline (code) |

### 13.4 Chunkdoll owner id (thrall pieces)

| Item | PC | Level |
|---|---|---|
| Layout | chunkdoll object data D = `[DTP + 0xc8]` (internal pointer): `+0x00` {u16 1, u16 `0x3b`}, `+0x04` u16 `0xb00b`, `+0x08` {u16 object id, u16 0}, `+0x18` piece count, `+0x1c` -> piece records of 0x14 bytes (`tools/chunkdoll_record_fix.py`) | offline |
| Owner id | `+0x08` is the object id of the creature the chunkdoll belongs to. Base game, all 3 chunkdolls of the Xbox TU list: `viking_thrall_chunkdoll` -> `viking_thrall` (Xbox 361, PC 603), `yeti_thrall_chunkdoll` -> `yeti_thrall` (363 / 705), `panther_thrall_chunkdoll` -> `panther_thrall` (690 / 516). The PC holds the renumbered id, the high u16 is 0 on both platforms, the word is not relocated. No reader of `+0x08` is known (the chunkdoll create reads `+0x18` / `+0x1c`) | offline |
| Rule owner | PC word = {u16 `objlists.build_remap(PC list, Xbox TU list)`[Xbox id], u16 0}: base ids by name, DLC ids (>= 822) kept, the remap of rule ownerid in 13.7. Base proof 3 / 3 pairs, all renumbered, 0 contradicting (`tools/chunkdoll_owner_fix.py proof`) | offline |
| DLC data | 4 DLC chunkdolls: `knight_thrall_chunkdoll` (DLC 1, 855 `knight_thrall`), `yeti_thrall_chunkdoll_dlc2_` and `yeti_thrall_armored_chunkdoll_dlc_2_` (both 363 = base `yeti_thrall`, PC 705), `viking_thrall_chunkdoll_dlc2_` DTP 24559 `+0x108` (D `+0x100`, Xbox 927 `viking_thrall_dlc2_`). B281 and B270: 3 right; the viking holds 932 = Xbox + 5, which is `yeti_thrall_dlc2_extension`. `fix` sets 927, `scan` then passes | offline |
| Tree-wide | B281, every paired type-7 section of the 294 DRMs: aligned u16 words outside relocations that hold a DLC object id (822 .. 1045) on the Xbox and Xbox + 5 on the PC: 4 words in 4 DRMs - this one and the three extension owners `+0x08` of 13.7 | offline |
| Source of the + 5 | the four B281 owner words with Xbox + 5 equal the converter's symbol id map (`dlc_generic.DlcIds.sym`, type 100) of the Xbox ids: 927 -> 932, 931 -> 936, 943 -> 948 (with our copy of `work/generic/idmap.json`); the object id remap (type 11) gives 927 / 931 / 943. A replay of the class choice of `generic_type0.lookup` with our copy of the type-7 table gives class `s16` (Xbox id kept) for all 7 DLC owner words (4 chunkdolls, 3 extensions; same key, shape `0H`), so which conversion path chose the symbol map was not traced. The base-id owners (yeti chunkdolls, 363) are right in B281 | hypothesis |
| Effect | what the wrong owner id does in game is not known (no reader) | hypothesis |

### 13.4.1 Chunkdoll piece records

| Item | PC | Level |
|---|---|---|
| Readers | create chunkdoll `0x696f90` (retail `0x823769a0`, TU `0x823766c0`): D = `[[object]+0xc8]`, `D+0x18` s32 piece count N, `D+0x1c` -> N records of 0x14 bytes; spawn piece `0x696b90` (retail `0x823761d0`, TU `0x82375ea0`) reads per record `+0x00` u8 model index (-> birth `0x5bd270`, body create `0x497270`), `+0x01` u8, `+0x02` s16 bone A, `+0x04` s16 bone B, `+0x06` s16, `+0x08` f32 lerp A -> B, `+0x0c` pointer (relocated on both platforms), `+0x10` u32 flags (bit 0) | offline (code) |
| PC bytes | each field little-endian: word `+0x0` {u8, u8, s16} -> Xbox bytes x0 x1 x3 x2; word `+0x4` {s16, s16} -> x1 x0 x3 x2; words `+0x8` / `+0x10` -> x3 x2 x1 x0. Base proof: `viking_thrall_chunkdoll` and `yeti_thrall_chunkdoll` (Xbox TU / layers vs PC patch / bigfile), 27 records, 108 words, 0 contradicting (`tools/chunkdoll_record_fix.py proof`) | offline |
| Cause | the DLC 2 chunkdoll DTPs have no base twin of the same size (other piece counts), so they take the converter's generic `convert` route; for a record word `+0x0` of shape `HH` (e.g. `02 00 00 16`) several keys of the learned type-7 table hold a u16 pair, so model and the byte after it are swapped (`00 02 16 00` = model 0). Words of another shape get the right class, hence only some records (`tools/chunkdoll_record_fix.py explain`) | offline |
| DLC data | the fork's own conversion: `viking_thrall_chunkdoll_dlc2_` DTP 24559 records 0 and 2, `yeti_thrall_armored_chunkdoll_dlc_2_` DTP 26190 record 0; `knight_thrall_chunkdoll` (DLC 1) DTP 20951 has the same class (set by `tools/analog_word_fix.py`). B281 was not counted; `tools/chunkdoll_record_fix.py scan` reports it | offline |
| Rule | every word of every piece record := the typed PC bytes above, only where the PC word is another byte order of the Xbox word; a PC word that is no byte order of it stops the tool (UNEXPECTED). Header words of D and relocated words are never touched | offline |
| Effect | a piece with model 0 is spawned with the wrong model; what that looks like in game was not recorded | hypothesis |

### 13.5 Melee attack records

| Item | PC | Level |
|---|---|---|
| Layout | enemy data = `[DTP + 0xc8]` (magic `0xdaf00018`): byte `+0x18` tune count, `+0x1c` tune array, `+0x20` default tune; tune `+0x1c` = parent tune, tune `+0x80 .. +0xac` = meleeAttack1..12 (pointer to a melee record). Melee record = 0x21c bytes + s16 list (count u32 `+0x218`, entries from `+0x21c`) | offline |
| Follow-up link | the MeleeAttack update `0x665f10`: after the strike (state data `+0xa4` == 2, record `+0x146` <= 0) `0x65bc10` reads the link fields `+0x1c0` / `+0x1c4` (-> state Attack) and `+0x1c8` (-> MeleeAttack again with the linked record, `0x63d5c0`). The linked record's `+0x78` {u16 type, u16 anim} is played by `0x6276c0` -> `0x626f10`. In the data only `+0x1c8` is ever set | offline |
| Fault | a record that no tune slot references (reached only through `+0x1c8`) has no base twin at the same place, so the converter takes the learned type-7 table and writes u32 where the record has u16 pairs / bytes. With `+0x78` wrong (type 50 instead of 1) no animation runs, no end message 0x15 arrives and record `+0x136` = -1 has no time-out: the enemy freezes | offline (the freeze was seen in game) |
| Rule | every word of every reachable melee record gets, per field offset, the byte order of a type table derived from the base game Xbox / PC pairs: 22 pairs, 93 tune records, 12 652 words, 0 contradicting; the base link-only record (mayan_thrall) agrees in 136 / 136 words (`tools/melee_link_record_fix.py proof`). Where the table allows several orders, the tune records of the same file decide; still open -> left alone (UNJUDGED) | offline |
| DLC data | B281: 8 words wrong (4 in tune records, 4 in link-only records) in 3 thrall DRMs (`viking_thrall_dlc2_`, `yeti_thrall_dlc2_`, `yeti_thrall_armored_dlc2_`); `fix` changes only these words, `scan` then passes | offline |

### 13.6 f32 values held as swapped u16 halves (yetis)

| Item | PC | Level |
|---|---|---|
| Signature | inside ONE section the same Xbox 32-bit value is a u32 at one offset (PC = Xbox byte-reversed) and a u16 pair at another (PC = Xbox `b1 b0 b3 b2`). For an f32 that is a wrong word: 60.0 reads as 1.2e-41, i.e. practically 0. The goo ring word of 14.2 has the same signature (`454c9422` at DTP 22645 +0x928 as u32, +0x938 as u16 pair) | offline |
| Cause | the converter (`dlc_generic._convert_drm` route `convert` -> `generic_type0.convert_section0`) types a DLC-new DTP word by the learned type-7 table; where no base structure reached the offset, a coarse key answers and can say u16 pair for a word that is one f32 | offline |
| Rule VF | in a section of type 0 / 2 / 7 / 13, a word whose Xbox value is a plausible f32 (finite, 1e-5 <= abs <= 1e6) with a non-zero low 24 bits, is not four printable bytes and not a byte-pair run (`b0 == b1`, `b2 == b3`), and that the PC holds as the u16 pair while the same Xbox value is a u32 elsewhere in the section, is a u32. Relocation slots, 0, 0xffffffff and words with the same bytes in both orders are never tested | offline |
| Proof | base retail pairs (`work/generic/pairs.pkl` of `tools/generic_cache.py`): 990 DRMs, 58 469 sections of types 0 / 2 / 7 / 13, 115 980 f32 u16-pair words tested, the rule fires on 0 (`tools/halfswap_value_fix.py proof`). Without the low-24-bit condition it would hit 186 base byte flags `XX000000` ({u16 0x4000 / 0xc000, u16 0} next to f32 2.0 / -2.0) | offline |
| Integers | not ruled: the base game holds the same small integer as u32 and as u16 pair in one section thousands of times; only structure rules (such as R8 of the uber command table) can decide | offline |
| DLC data | B281: 6 words in 2 DRMs - `yeti_thrall_dlc2_` DTP 24577 +0x46a4 (99.89), +0x538c (10.0), +0x5e28 (199.78), +0x627c (90.0); `yeti_thrall_armored_dlc2_` DTP 24890 +0x538c (10.0), +0x6050 (199.78). `fix` changes only these words, `scan` then passes. Our own conversion of the same files had 17 such words (7 / 10) | offline |
| Which records | `+0x538c` of both DTPs is field `+0x1b8` of a melee tune record (13.5): `tools/melee_link_record_fix.py scan` reaches it and leaves it UNJUDGED (no base evidence; the other tune records of the same file hold the field as a u32), rule VF settles it; no word is changed by both tools | offline |
| Other words | the record kind and the reader of the other 4 B281 words are not identified | hypothesis |
| In game | with the rule applied to our conversion (17 words), yeti thrall and armored yeti attack, turn and run normally, with two hits inside one attack and no freeze (2026-12-01, our build, Steam); no before / after comparison of the single values | in game |

### 13.7 Thrall extension data (DLC 2 companion objects)

| Item | PC | Level |
|---|---|---|
| Objects | the DLC 2 thralls carry an `_extension` object (`viking_thrall_dlc2_extension` 870, also used by the tutorial viking; `yeti_thrall_dlc2_extension` 932; `yeti_thrall_armored_dlc2_extension` 944): the first child with object data type `0x3d`. The Xbox title update creates a companion instance from it (`0x822da800`) and reads its data (`[comp+0x50]` = object data, DTP `+0xc8` -> root) at 47 places. No base-game object has such data | offline (code) |
| Layout | root R: header 0x50 bytes ({u16 1, u16 `0x3d`}, u16 `0xb00b`, `+0x08` {u16 id, u16 0}, u8 `+0x0c` / `+0x18` / `+0x1c` / `+0x38`, anim pairs `+0x10` / `+0x14` / `+0x3a` / `+0x3c`); step table `+0x20` / `+0x24` (entries of 0x14: two anim pairs, u32, f32, u8); hit records `+0x28` / `+0x2c` (0xc4 bytes: u32 damage type, u8, pointer, then the hit reaction struct of the enemy hit switch data with one f32 inserted at record `+0x40`); {kind, f32} pairs `+0x30` / `+0x34`; regeneration list `+0x40` / `+0x44` (three u32). Every field width from its TU reader (addresses in the tool docstring); the hit reaction struct words from the base game (PC twin of the slot select `0x6159a0`) | offline |
| Fault | the converter typed these words by its learned table: u32 / u16 pair / raw mixed per word; one anim id (`+0x3c`) was run through the object id remap; the `+0x08` id got another value | offline |
| Rule ext | PC = the reader's width in little-endian (u8 raw, u16 swapped on its own, u32 / f32 reversed); the 45 struct words by a table from the base enemies' hit switch data: 19 Xbox / PC pairs, 209 structs, 9 405 words, 0 contradicting (`tools/thrall_extension_fix.py proof`; `--tu-image` / `--pc-exe` also check the 66 reader instruction words). Bytes no reader touches are judged only when every candidate order gives the same bytes | offline |
| Anim ids | `+0x10` / `+0x14` / `+0x38` / `+0x3c` and the step entry pairs are compared with the playing anim (`lhz +0x3c` `0x8235e828`, `lhz 0xe22(r30)` `0x8235e838`): the PC value is the Xbox value. B281 holds 124 for the Xbox 108 at `viking_thrall_dlc2_extension` `+0x3c`; 108 is the Xbox object id of `co_recorder` and 124 its PC id, so the anim id went through `objlists.build_remap` | offline |
| Rule ownerid | `+0x08` = {u16 object id, u16 0}; the Xbox value is the object id of the thrall that owns the extension (927 `viking_thrall_dlc2_`, 931 `yeti_thrall_dlc2_`, 943 `yeti_thrall_armored_dlc2_`). PC value = `objlists.build_remap(PC list, Xbox TU list)` of the Xbox id: base ids by name, DLC ids (>= 822) kept, so 927 / 931 / 943. B281 holds 932 / 936 / 948 (Xbox + 5), which name `yeti_thrall_dlc2_extension`, `dlc2_uo_falling_rune_block` and `dlc_fx_goo_tube_upper` in the merged list and in the build's own `objectlist.txt`. No reader of `+0x08` was found | offline |
| Move records | `+0x48` and hit record `+0x08` point at melee records of the 13.5 layout inside the extension DTP (yeti and armored yeti: `+0xc10`, `+0xe34`; the viking's `+0x48` target is a 0x60-byte block, no record). A target counts when the whole record fits and the Xbox words `+0x4c .. +0x57` are the anchor floats every base melee record holds (94 / 94); its words are typed by the type table of `tools/melee_link_record_fix.py` (re-derived, 0 contradicting), the follow-up links are followed | offline |
| DLC data | B281, 3 DRMs: ext 196 words (viking 58, armored yeti 63, yeti 75; 195 byte orders + the anim id), ownerid 3, move 33 (armored yeti 12, yeti 21); 4 more move words of the yeti (record `+0x1b4` / `+0x1b8`, two records) stay UNJUDGED, the base table allows several orders there. `fix` changes only these words, `scan` then passes | offline |
| Effect | which of these words change behaviour in game was not compared; the effect of the wrong `+0x08` id is unknown (no reader) | hypothesis |

### 13.8 Chunkdoll limit (how many thralls can lie in pieces at once)

| Item | PC | Level |
|---|---|---|
| Limit | "Create chunkdoll" `0x696f90` refuses while the global count `[0xecfc70]` is at the limit: `0x696fa8` `cmp dword ptr [0xecfc70], 4` (`83 3d 70 fc ec 00 04`), `jl 0x696fc5`; at the limit no chunkdoll is created (what the creature shows instead was not traced). Retail Xbox `0x823769a0` compares with 4, the TU `0x823766c0` with 8 (`0x82376700` `cmpwi r11, 8`) | offline |
| Count | `[0xecfc70]` is only incremented (`0x6970b8`) and decremented (`0x696e5c`); no array or pool is sized by it, so 8 needs no other change. The pieces are physics bodies: 8 chunkdolls x 14 pieces = 112 bodies at most of the 405 in the physics pool | offline |
| DLC data | the DLC 2 thralls shatter into chunkdolls of 8 / 13 / 14 pieces that stay 7.5 s (`docs/EXE_PATCHES.md` `ours.combat`), so a fight with 5 or more thralls can reach the limit 4 | offline / hypothesis |
| Fix | exe chain stage 38 `combat` (`ours.combat`, B294): 0x696fa8 -> `jmp 0x1243200` + 2 x `int3`; code in the own section `.tucmb` compares with 8 while bit 2 of the mask `0x1243000` is set (default 0x04), else with 4; the kept `jl` decides, eax is not written. Gate `check_combat.py` 19 / 19 | offline (exe not played) |

### 13.9 Punch combo: Lara's hit list between the punches (state 1004)

| Item | PC | Level |
|---|---|---|
| Hit list | player +0xa4, 8 instance slots; the contact sender `0x719050` adds the target at `0x7190ad` (`call 0x6e6990`, add-if-absent: al = 0 when present / full) before the hit message 0x11c, and drops the contact when the target is listed; clear `0x6e6950` (+0xa4..+0xc0 = 0) | offline |
| Combo chart | X X X X = records 752 > 755 > 754 > 753, Y: 760 / 762 / 759 (chart data equal on Xbox and PC) | offline |
| State 1004 | machine 1 record 1004: TU table 0x82757948 {0x8245efc8, 0x8245efc8, 0x8245f050}; retail {0x8245ba70, 0, 0x8245baa0}; PC {0x75e020, 0, 0x75e060} (chain: record 0x1239c18 of the table copy 0x1238d00 in `.tuext`). Slot 1 = enter while the state was already active in the previous chart record (getter 0x784790, test 0x781dc0). TU 0x8245efc8: unless the bool parameter 0x415 (0x783f50 node, 0x784c20 bool) is set, clear the list, then 0x823dfc98 (= PC 0x7036c0). PC 0x75e020: clear always, print stub 0x6457a0 (`ret`), 0x7036c0; no slot 1 | offline |
| Effect | without slot 1 the list keeps the first punch's target, so punches 2 - 4 of a combo never hit (a fork log on the chain exe, 2026-12-10: 752 hit 10 times, 755 / 754 / 753 / 759 0 times, 23 contacts dropped); the TU hits 20 / 40 / 60 (kicks 130 / 100 / 70) | log (fork) |
| Fix | exe chain stage 40 `state1004` (`ours.state1004`, B297): record 1004 slots 0 / 1 -> 0x1243300 / 0x1243312 in `.tucmb`, TU body behind bit 6 of the mask (default 0x44); bit clear = PC enter, slot 1 returns. Gates `check_state1004.py` 25 / 25, `emu_state1004.py` 34 / 34 | offline (exe not played) |

### 13.10 Melee contact hit and splash: what the title update added (stage 41 `combat2`)

| Item | PC = retail | TU | Level |
|---|---|---|---|
| Splash main target | `MeleeSplashDamage` `0x6e68b0` (retail `0x823dedc0`, CM in edi) calls the area damage `0x69f1e0` (retail `0x8237b2a8`, cdecl, 17 arguments) per splash record at `0x6e692d`; the area loop `0x69f224` skips only the source (`cmp esi, edi`), so the main target of the swing also takes the area hit | `0x823e1220` resolves the handle CM+0x48 per record (inline `0x823e1324..0x823e1348`, = PC `0x5b39d0`) and passes the instance as an 18th argument; `0x8237ae88` skips it right after the self test (`0x8237af64` `lwz r11, 0x32c(r1)`, `cmplw r11, r29`, `beq`); the nine other callers pass 0 | offline |
| Impulse gate | Lara's contact-hit sender `0x719050` (retail `0x823def28`; ebx = hit instance) sends the impulse 0x91 (`0x7192da..0x719394`) whenever A+0x10 > 0; the receiver `0x624c60` throws the enemy up | `0x823e1870..0x823e1884`: `[[inst+0x10]]+4` bit 0x00400000 set -> `0x823e1934` (= PC `0x719398`), no impulse | offline (fork plugin: played) |
| Hit speed | `0x719169` pushes 0 / 0 / 0 as arguments 7 / 6 / 5 of the message builder `0x63c9b0` -> msg+0x40 / +0x48 / +0x44 = 0; the knockback `0x620650` then takes the record's s+0x30, which is 0 for hit types 21 / 26 | `0x823e169c` `fctiwz f28` (A+0x10) -> r7 -> msg+0x44, `0x823e16ac` `fctiwz f29` (A+0x14) -> r8 -> msg+0x48, r9 = 0 | offline (fork plugin: played) |
| Type 27 substitute | - | `0x823e160c..0x823e1674`: for attack type 0x1b the TU copies 10 words of `[CM+0xc8]` over its copy of A when the handle at gameTracker+0x1284 resolves to an instance other than the hit one | offline, not ported |
| Fix | exe chain stage 41 `combat2` (`ours.combat2`, B298, on stage 40 `state1004`): code at `0x1243240` (147 B) in `.tucmb`, below the stage 40 code `0x1243300`, bits 3 / 4 / 5 of the mask `0x1243000` (default 0x44 -> 0x7c); 0x6e692d call -> notes the main target in `0x1243008`, 0x69f224 -> self test + main target test only for a call that returns to `0x6e6932`; 0x7192da -> TU flag test; 0x719169 -> `cvttss2si` of A+0x14 / A+0x10. Gates `check_combat2.py` 28 / 28, `emu_combat2.py` 48 / 48 | offline (exe not played) |

### 13.11 Player tailoring reset in the dialog accept case 8 (stage 42 `difmedium`)

| Item | PC = retail | TU | Level |
|---|---|---|---|
| Case 8 | `RegisterAcceptChanges` `0x77e790` (retail `0x824796a0`), jump table `0x77e97c` entry 7 = `0x77e8a9`: `cmp ebp, ebx / je 0x77e94a` (ebp = name, ebx = 0), `[0xfae914] = [esp+0x10]`, `eax = [0xc59268]`, then the inlined `UILoadLevel(name, 1, 0, 0)` `0x77e8c0..0x77e8e3`; no reset | `0x8247f0c0`, case 8 `0x8247f2c8`: name test (`0x8247f2d0`), store, print "Resetting player tailoring to Medium difficulty." (`0x8247f2e4`), then `0x8247f2e8..0x8247f3a0` = the bodies of the setters `0x824be628` / 680 / 6d8 / 730 / 788 with 1 | offline |
| Setters | natives f6..f10 of the class registered by `0x7aede0`: `0x6e75a0` EnemyHP +0x3ef98, `0x6e75e0` AmmoAdj +0x3ef9c, `0x6e7620` PlayerHP +0x3efa4, `0x6e7660` SavingGrabAdj +0x3efa8 (each `v <= 2 ? (0x6457a0(name, old, v), [[0xc59264]+off] = v)`), `0x6e76a0` +0x3efac (no metric); `0x6457a0` = `ret` | `0x822a2b50` = GameMetrics SendSettingChangedMetric; game data `[0x829be4a8]` +0x3efa0 / a4 / ac / b0 / b4 | offline |
| Effect | EnemyHP step 0 / 1 / 2 picks float +0 / +4 / +8 of an enemy's health record (`0x6e77b0`); Easy = half the hit points of the DLC 2 thralls (tutorial thrall 250 vs 500) | every DLC start from the game is Medium | fork logs |
| Fix | exe chain stage 42 `difmedium` (`ours.difmedium`, on stage 41 `combat2`): site `0x77e8c0` (7 B) -> `0x1243380` (73 B, `.tucmb`): bit 7 of the mask `0x1243000` (default 0x7c -> 0xfc) -> push eax, `push 1 / call / add esp, 4` for the five setters in the TU's order, pop eax; then the moved `mov byte [0xfae8d9], 1` and `jmp 0x77e8c7`. Gates `check_difmedium.py` 27 / 27, `emu_difmedium.py` 34 / 34 | offline (exe not played) |

### 13.12 Death chain of the DLC 2 thralls (stage 44 `death`)

| Item | PC = retail | TU | Level |
|---|---|---|---|
| Companion | the thrall object's child list `[[inst+0x10]+0x2c]` loads 870 / 932 / 944 (data type 0x3d) into the object table `0xdb7400` (0xcc x 0x24: +8 object, +0xc id, +0xe state 2; object +0x5c data, +0x60 name); no instance | `0x822da800` builds a companion instance in the enemy init, `0x822da918` answers "is it there" + its data | fork logs (plugin, companion lookup 870) |
| Notification 33 | death check `0x620380` calls EnterRegenerateDeath `0x682780` at `0x6203fb` | `0x822f6578`: PlayNotification(33) (`0x822f6638`) first; no switch in layer-0 state Land (`0x822f6654`) | fork logs (hint_17) |
| Notification 34 | RegenerateDeath Exit vtable `0x85b104` = `0x67eeb0` | `0x8235e338`: same body + PlayNotification(34) (`0x8235e384`) | fork logs |
| Finisher on a regenerating thrall | slots 10 `0x85b0fc` / `0x85b15c` = chain fin F3 wrappers (kind 7 in doppelganger mode, no 38) -> `0x682490` / `0x682680` | `0x8235e3a8` / `0x8235e998`: 0x11c, companion, type 0x10 or 1 / 1 -> `0x823258c8`(kind 7, (0, 0, 1, 0)) + PlayNotification(38) | fork logs (0.6.5 "kind 7 and notification 38") |
| Regeneration list | ShouldRegenerate `0x67f040` (tune list only), callers `0x6203e4` / `0x6824b9` / `0x6826d3` | `0x8235ece8`: companion list (+0x40 / +0x44, 0xc entries) before the tune list | data: DLC 2 extensions 1 entry {2 Heavy, 0, 0} |
| Land | slot 9 `0x65b174`: IsDead -> LandDeath; slot 13 `0x641d30` answers -1 for RegenerateDeath / Death | `0x82328d24..0x82328d78`: companion byte +0x18 == 0 -> 33 + RegenerateDeath with {(sd+0x30 >> 1) & 1, 1} via `0x8230c050` (PC `0x63d4a0`), return its result; `0x82329060`: 6 with a companion | offline |
| T5 | hit reaction `0x63ad50`, `0x63ad82` = the `[data+0x64] == 1` block | `0x823038d8` (`0x8230390c..0x82303a78`): companion, LP not above the amount, ShouldRegenerate no -> death switch kind 7 with the normalised hit direction (type 0x19 crossed with (0, 0, -1)), return the amount | fork logs (0.6.6 T5 lines, ENGINE 13.4) |
| Fix | exe chain stage 44 `death` (`ours.death`, on stage 43 `k2fix`): code `0x1243400` (1345 B, `.tucmb`), data `0x1243040..0x1243080`, bits 8..13 of the mask `0x1243000` (default 0xfc -> 0x3ffc, tested in byte `0x1243001`; every entry starts with `test byte ptr [0x1243001], <bit>`): 33 / 34 / 38 / list / Land / T5 at the 10 sites above. Gates `check_death.py` 43 / 43, `emu_death.py` 195 / 195 | offline (exe not played) |

### 13.13 Enemy state MeleeAttack (stage 45 `melee`)

| Item | PC = retail | TU | Level |
|---|---|---|---|
| State | object `0x8aea00`, vtable `0x85912c` (retail `0x82779a74` / vtable `0x8206d160`); brain `[[inst+0x2d0]]+0x2ec`, state data esi, record `[data+0x50]` | `0x82779cf4` / vtable `0x8206d450` | offline |
| T-M1 messages | slot 10 `0x666350`: switch (message - 0x15) via byte table `0x666764` + jump table `0x66672c`; entry 0 (0x15 / 0x8a) -> `0x6663c7` (+0xa4 = 2), entry 5 (0xbe) -> `0x6663b8` (self check, then +0xa4 = 2); default `0x666721` returns 0 | `0x82330d40`: the three only with data pointer 0 (`0x82331164..0x8233117c`), else return 0 | fork logs (plugin 0.6.4) |
| T-M2 Enter | slot 7 `0x65c7b0`: `0x65c9da` record+8 bit 24 -> `0x6224c0` (brain+8 \|= 0x800000), then `0x65c9ea` record+0x1f8 -> `0x618ee0` | `0x8232fb48`: plus `0x8232fd6c..0x8232fd8c` record+8 bit 2 clear -> brain+0xc \|= 1 (the bit of message 0xcb, PC `0x66670e`) | fork logs (plugin 0.6.4) |
| T-M3 interruption | slot 13 `0x642f40`: record+8 bit 2, death states, Fall / Land / FinishAttack -> `0x670400`, else -1 | `0x82330830`: also Vaulted and, with the companion (`0x822da918`), RegenerateDeath -> `next ? [next+4] : 0` | fork logs (plugin 0.6.5 H5) |
| Fix | exe chain stage 45 `melee` (`ours.melee`, on stage 44 `death`): code `0x1243960` (192 B, `.tucmb`), bits 14 / 15 of the mask `0x1243000` (default 0x3ffc -> 0xfffc, tested in byte `0x1243001`): jump table entries 0 / 5 -> `0x1243960` / `0x1243979`, `0x65c9ea` -> `0x1243997`, vtable `0x859160` -> `0x12439bf` (companion = stage 44 `0x12438b9`). Gates `check_melee.py` 35 / 35, `emu_melee.py` 71 / 71 | offline (exe not played) |
### 13.13.1 Melee approach and the frame time (stage 56 `approach`)

| Item | PC 1.1 | Title update | Level |
|---|---|---|---|
| Function | `0x647080(instance, target, step, stop)`, one direct caller: the MeleeAttack update at `0x6661b6`; step = melee record `+0x1e4` (yeti pounce 94.82) | `0x8230f3c8`, record `+0x1e4` (`0x823305d8`) | offline (code) |
| Frame time | t = brain `+0x1254` `+0x9ec` (getter `0x6703a0`), in 1/30 s; t <= 0: no move | the same | offline |
| Limit | v = distance to the stop point / t; if v > step the move is cut to `step`, whatever t is | the step is multiplied by t first (`fmuls` `0x8230f46c`) | offline; in game (60 fps: 94.8 units per picture) |
| Effect | speed = step * fps: 2845 units per second at 30 fps, 5689 at 60, 13654 at 144 | 2845 at every rate | offline; in game at 60 fps (about 5660) |
| Fix | stage 56 `approach` (`ours.approach`, B331 provisional): `0x647157` `d9` -> `da`, `0x64715e` `f1` -> `f9`: scale = step / v = step * t / distance. Bit for bit as before at t = 1 | - | offline: unicorn `emu_approach.py`; in game with the bytes in memory: about 2900 at 60 fps |
| Difference kept | the PC compares v with step, the title update the distance / t with step * t. The PC form never passes the stop point, the title update's form can when t < 1 | - | offline (arithmetic of both) |

Found by Sevastopol2269 (PR #163). The function is shared: every enemy whose melee record has a step is affected, checked in
game only with `yeti_thrall_dlc2_`.

### 13.14 Difficulty: player tailoring and the fixed legacy table

What each difficulty value changes, read on the unpatched PC exe and the TU image; values from the data. The resets
of the tailoring at a DLC start (TU) are described where they are ported (dialog accept case 8, generalbank script
104).

| Item | PC | TU | Level |
|---|---|---|---|
| Fields | game block `[0xc59264]` (save block 6, so saved with every save and in the checkpoint snapshot): `+0x3ef98` EnemyHP, `+0x3ef9c` AmmoAdj, `+0x3efa0` applied AmmoAdj (copy), `+0x3efa4` PlayerHP, `+0x3efa8` SavingGrabAdj, `+0x3efac` fifth value (no name string, no metric), byte `+0x3efb0` MetaIcon, byte `+0x3efb1` TrainingText, `+0x3ef94` (written by the new game, read only by native f18). Init `0x6e7500` (all 1 = Medium) from the new-game block; the mission start f27 `0x77e170` keeps `+0x3ef98` .. `+0x3efb1` over it | `[0x829be4a8]` `+0x3efa0` .. `+0x3efb9` (shift +8), `+0x3ef9c`; init inline in `0x821fe9a8` | offline (code) |
| Natives | class `uiexperienceadjustmentmenu` (PC script 8:108 = TU 8:120, binder `0x7aede0`): f4 set TrainingText `0x6e7560`, f5 set MetaIcon `0x715e50`, f6 .. f10 set the five values `0x6e75a0` / `5e0` / `620` / `660` / `6a0` (0 .. 2 only), f11 / f12 get the two bytes, f13 .. f17 get the five values `0x6e7710` .. `0x6e7750`, f18 get `+0x3ef94` `0x6e76e0` | same function numbers | offline (code) |
| EnemyHP | `0x620cc0`: enemy max LP = health record (tune `+0x3c`) float `+0` / `+4` / `+8` by the step (`0x6e77b0`; <= 0 -> `+4`; no record -> 1.0). The brain ctor `0x634020` stores the step at brain `+0x2c84`; the brain update `0x638d40`: step changed -> LP x= newMax / oldMax and `+0x2c84` = step, so a change applies to living enemies too | `0x822f8c18` (step test inline), `0x822d50a0`, `0x822db190` | offline (code) |
| AmmoAdj | `0x6e7760`(object data) -> s16 `+0xe6` / `+0xe4` / `+0xe2` (step 0 / 1 / 2) = ammo cap of that weapon / ammo object; users `0x6cb11a`, `0x6ce134`, `0x6e808a` (clamp to the cap), `0x6e8186`, `0x6f5fde` .. `0x6f6008` (pickup: add s16 `+0xe8` up to the cap), `0x7161cc`. `0x6ee930`(weapon 0..5) reads the applied copy: Lara's tuning s16 `+0x848` + 2w (easy) / `+0x85c` + 2w (medium) / `+0x852` + 2w (hard), weapon 5 always `+0x866` | `0x823e8a60` = `0x6ee930` (a field shift in the tune only) | offline (code); the cap values were not read |
| PlayerHP | Lara's max health = `[[0xe7ee50]+0x24]` entry [PlayerHP] `+8` (1.3 / 1.0 / 0.8) x tune `+0x44`; `0x6e7990` also x (1 + `[P+0x3ef10]` / `[0xe7ba38]`), a progress bonus of the save. A step change rescales the health (`0x6f529a`: old step `[0xfadf64]`, x newMax / oldMax) | `0x823e8408` (= `0x6e7990`) leaves the progress bonus out while the doppelganger flag (tracker `[0x829892b0]` `+0x1244`, DLC 2) is set; the PC always adds it (not ported) | offline (code) |
| SavingGrabAdj | `0x75e5c0` (player state handler, tracker `+0xee8` == 1): button prompt `0x70cc50` with the time `[[0xe7ee50]+0x24]` entry [SavingGrabAdj] `+0x14` (90 / 50 / 15) + `[[0xfad764]+0x2e0]`; `0x70cc50` adds nothing while MetaIcon is 0 | `0x82460d10` the same | offline (code); the unit of the time is not known |
| Fifth value `+0x3efac` | no exe reader, only native f17; the only script caller of f17 is the Croft Manor script PC 12059 = TU 16422 (`l3_main_bedroom`, `l3_chamberrockhall`) | `+0x3efb4` the same | offline (code) |
| No other reader | the readers above are all exe readers of the fields (displacement scan) and of the getters (call scan): nothing for hints, auto-aim, checkpoints or spawns; the generator code reads none of them. Script callers of the class: generalbank PC 8:39 = TU 8:40 (the tailoring menu), PC 8:121 = TU 8:109, PC-only 8:262, TU 8:134 (main-menu DLC start reset, f9); f11 (TrainingText) also from PC 8:9 / TU 8:10 and DLC scripts 20089, 21240, 23101, 23118, 24540, 25393 | same | offline (code) |
| Legacy difficulty index | `0x5d9e50` = int(option 0x22 `[0x8ab648]`), 3 -> 1. Option 0x22 is written only by the new game (1.0) and the profile load (from the player profile); no script native sets it, so it is **always 1 (Medium)**. Users of the same table `[[0xe7ee50]+0x24]`: `+0` (`0x63fc00`, `0x641438`), `+4` (`0x64dbc1` / `0x641458`), `+0xc` = damage to Lara (`0x6f4fac` in `0x6f4f70`, not with its no-scale flag) and the lethal-fall test (`0x6e7840` / `0x72fe20`), `+0x10` (`0x613d40`: a random 0 .. 99 against a value x the factor) | TU `0x823e8158` (= `0x6f4f70`) reads option 0x22 from the option table `0x8275a968` `+0x110`, 3 -> 1: the same | offline (code); the meaning of `+0` / `+4` / `+0x10` is not known |
| Table `[[0xe7ee50]+0x24]` | GlobalInfo `+0x24` (generalbank DTP 2), entries `+0` .. `+0x14`: Easy 2 / 0.5 / 1.3 / 0.5 / 4.2 / 90; Medium 1 / 1 / 1 / 1 / 3.6 / 50; Hard 0.6 / 1.3 / 0.8 / 1.3 / 2.2 / 15 | equal | offline (data) |
| Enemy health records | tune `+0x3c`, easy / medium / hard (Xbox = PC): `viking_thrall` 350 / 500 / 575, `yeti_thrall` 770 / 1100 / 1320, `merc` 320 / 450 / 540, `knight_thrall` (DLC 1) 350 / 500 / 575, `viking_thrall_dlc2_` and `viking_thrall_tutorial_dlc2_` 250 / 500 / 750, `yeti_thrall_dlc2_` 500 / 750 / 1000, `yeti_thrall_armored_dlc2_` 750 / 1000 / 1500 | | offline (data) |
| Live check | 2026-12-11, fork build, `dlc_yggdrasil_hall02` started directly from the main menu (not through the dialog accept case 8, so no reset to Medium), fields read only: EnemyHP / AmmoAdj / PlayerHP / SavingGrabAdj / `[P+0x3ef10]` = 0 / 0 / 0 / 0 / 0, `[0xe7ba38]` = 6, option 0x22 = 1.0, doppelganger flag 1: Lara's max health 2600 = 1.3 x 2000 is the Easy PlayerHP step, not the progress bonus (an Xbox run in an emulator showed 2000) | - | in game (fork build) |

### 13.15 Hit structures and knockback force from the companion hit records (stage 48 `hit`, K-1)

| Item | PC = retail | TU | Level |
|---|---|---|---|
| Selector | `0x6159a0` = retail `0x823042a8` (ENEMY_IsValidJumpAnimTranslation), cdecl (&s, msg, D): msg+0x6e -> D+0x53c; else byte table `0x615a80` + jump table `0x615a58` for damage types 0..16 (D+0x50 / +0x104 / +0x1b8 / +0x6a4 / +0x26c / +0x3d4 / +0x488 / +0x320 / +0x5f0, same offsets as the TU table `0x82301e7c`); `0x613c70`(msg, s) (msg+0x64 1 / 2 / 3 -> s+0x1d / +0x1c / +0x1e, `0x613c30`) -> D+0x758; answer bit 30 of s+0x14 | `0x82301dc0`: 4th argument r6 = instance; without msg+0x6e `0x822da918`(inst), records `[comp+0x28]` / count `[comp+0x2c]`, 0xc4 bytes, first +0 == msg+0x50 -> s = record + 0xc (`0x82301de8..0x82301e48`); only without a match the table; the redirect is inlined (`0x82301f08..0x82301f80`), answer the same | offline (fork plugin 0.6.7: played) |
| Callers | decision `0x623410` (call `0x623429`, inst = argument 1), hit reaction `0x63ad50` (call `0x63b157`, inst = esi), ENEMY_PickAdjustAnimation `0x64f230` (call `0x64f338`; its argument 9 `[ebp+0x28]` is the object whose +0x30 it reads as position, callers `0x6206e3` / `0x64f5ad` / `0x65215d`) | `0x82301fc0` `mr r6, r31`, `0x823038d8` `mr r6, r28` (`0x8230414c`), `0x82329810` `mr r6, r27` (= its r10, which retail `0x8232b2e0` already reads at +0x30: `lvx128 v1, r10, 0x30`); the fourth caller `0x8233b580` is TU-only (not in the stage) | offline |
| Decision | `0x623410`: s == 0 -> heavy path; s: flags +0x14 bit 28 required, amount < 1.0 needs bit 29 | `0x82301fc0`: the same code, only the instance to the selector (sbs diff) | offline |
| Knockback force | `0x620650` = retail `0x822f9990`: s from `0x64f230` (argument 2) must be != 0 with s+0x20 != 0 (`0x6206ef` / `0x6206f7`); factor `fmul qword [0x8415e8]` = 3.0 at `0x620940`; second call `0x60eeb0` with `fld dword [0x845338]` = -3.0 (`0x620971`) | `0x822f73a8`: f13 = record +0x40 of the same companion record (`0x822f77e4..0x822f783c`, loop as the selector, no +0x6e test), else `[0x820526e8]` = 3.0; f12 = f13 x factor; f1 = -f13 (`0x822f7894`) | offline (fork plugin 0.6.7: played) |
| Knockback flag | second call `0x60eeb0`(inst, &vec, 1, 1, float, [E+0x58]); argument 3 is stored at the message's vector + 0x14 (`0x60eedd`) | `0x822f7890` `lbz r4, 0x60(r1)`: the byte ENEMY_PickAdjustAnimation stores through its 4th argument (`0x82329998` / `0x823299a0`; PC `[E+0x19]`, cleared at `0x6206cf`); retail `li r4, 1` | offline, effect in game unknown (🔶) |
| Unchanged | brain+0x1254 \|= 1 before the second call: retail `0x822f9dbc`, TU `0x822f788c`, PC `0x617550`(inst, 0) | - | offline |
| Not translated | - | type 25 with a companion: direction z = 0, crossed with `0x8207db80`, z back, SafeNormalize3 `0x8213e838` (`0x822f7558..0x822f75bc`); `0x8233b580` takes the animation from the selected s+0x12 (else D+0x84a; 🔶 PC twin `0x651d70`, `movsx edx, word [edi+0x84a]` at `0x651df6`, hit data offsets differ) | - |
| Fix | exe chain stage 48 `hit` (`ours.hit`, B309, on stage 47 `padshadow`; first built as stage 47 on stage 46, only the input md5 changed): code `0x1243a20` (408 B, `.tucmb`), bits 16 / 17 / 18 of the mask `0x1243000` (default 0xfffc -> 0x7fffc, tested in byte `0x1243002`): calls `0x623429` / `0x63b157` / `0x64f338` -> `0x1243a20` / `0x1243a47` / `0x1243a6b` (selector `0x1243a91`, record lookup `0x1243aed` on stage 44 `0x12438b9`), `0x620940` -> `0x1243b25`, `0x620971` -> `0x1243b59`, `0x620983` -> `0x1243b89`; counters `0x1243080` / `0x1243084` / `0x1243088`. Gates `check_hit.py` 58 / 58, `emu_hit.py` 313 / 313 (stage 48 `dbea1eb7`) | in game 2026-12-12 as stage 47 on stage 46 (exe `7f088e9d`): thralls fall at the end of a combo, a kick throws them far; counters 165 / 8 / 1; the stage 48 exe not played |

### 13.16 Level start from the game: the rest of the dialog accept case 8 (stage 49 `mission`)

| Item | PC = retail | TU | Level |
|---|---|---|---|
| Level start | case 8 (13.11) `0x77e8c0..0x77e8e3` = `uigamedata` f27 `0x77e170`'s 4th-argument-0 tail `0x77e411..0x77e434` inlined: selection byte `[0xfae8d9] = 1`, `[[0xc59268]+0x90] = [[0xc59264]+0x90] = 0`, level request `0x5dfb20(name, 0)`; retail `0x824798a8` `MainTracker_UILoadLevel(&name, 1, 0, 0)` | `0x8247f3c8..0x8247f500`: five byte-compare loops (= strcmp) of the name against the table `0x820760f8` (stride 0x14: `dlc_level2_start` .. `dlc_level6_start`), a match -> r4 = 0 ("Attempting to load DLC2 starting unit without costume/weapon selection."), else 1; `0x8247f510` `MainTracker_UILoadLevel(&name, r4, 0, 1)` (`0x8247d818` = retail `0x82477dc0`, unchanged) | offline (fork plugin TruDlc2Player 0.6: played) |
| New-game block | f27 with argument 4 = 1: `0x77e19f..0x77e40e` saves the tailoring, calls the reset `0x556940` (`0x77e283`; zeroes the chosen costume words +0x210 / +0x20e / +0x20c), restores the tailoring, then the same tail; f27 keeps ebx / esi / edi / ebp | reset `0x821fe9a8` at `0x8247d95c` | offline |
| Render hold | the tail `0x77e8e3..0x77e8fe` (top screen vf+0x148, f7 `0x4be580`, f19 `0x4be5e0`), no store; `[0xdb94de]` is written through `0x5bfdf0(b)` by the retail writers' twins `0x5d4780` (1) / `0x5d4700` (0) and read by `0x5bf840` (dt 0 while set; TruDlc2Player 0.7 header) | tail `0x8247f514..0x8247f56c` (same calls), then `0x8247f570..0x8247f57c` `stb 0, 0x1f94(0x829be044)` = `0x829bffd8` (retail `0x829bfee8`) | offline (fork plugin 0.7: played) |
| Tracker flag +0x1244 | the tracker constructor `0x71c2d0` = `memset(this, 0, 0x1310)` (only call `0x722445`, published `0x72247b` -> `[0xfadb58]`); the chain's player init `0x1236020` (`up.tuload`) stores `+0x1244 = 1` | constructor `0x82413878` = `memset(r3, 0, 0x1320)`; the only writer of 1 is DoppelgangerInit `0x82412c84` | offline: the clear is already PC code, nothing to translate |
| Not TU code | TruDlc2Player CostumeReset (TruMenu level.load, the direct level change) and CostumeResetIntoDlc2 (the game's continue path) rebuild an outcome; the TU zeroes the chosen costume words only in the new-game block of a mission start (the row above), the TU has no direct level change, and its continue path was not compared (🔶; the TU costume mapping 857 <-> 11 in save / load is a separate open topic) | only the reset `0x821fe9a8` | not translated |
| Fix | exe chain stage 49 `mission` (`ours.mission`, B310, on stage 48 `hit`; first built as stage 48 on the first hit build, only the input md5 changed): code `0x1243bb8` (168 B, `.tucmb`), names `0x12430a0`, bits 19 / 20 of the mask `0x1243000` (default 0x7fffc -> 0x1ffffc, tested in byte `0x1243002`): site `0x77e8c7` (28 B, behind the stage 42 jump; stage 42's cave returns there) -> `0x1243bb8`: rule `0x1243c07`, f27(&{name}, sel, 0, 1), `jmp 0x77e8e3`; bit clear = the moved 28 bytes; `0x77e8f9` -> `0x1243c3f`: f19, then `mov byte [0xdb94de], 0`; counters `0x124308c` / `0x1243090` / `0x1243094`. Gates `check_mission.py` 61 / 61, `emu_mission.py` 233 / 233 (stage 49 `817b2ddc`) | in game 2026-12-12 as stage 48 (exe `7f088e9d`): DLC 1 -> DLC 2 without the outfit selection, DLC 2 -> DLC 1 with it, counters 2 / 1 / 2; the stage 49 exe `817b2ddc` played the same day (the same two starts, counters 2 / 1 / 2) |

### 13.17 Sticky grenade and the equipment on the back (stage 57 `grenade`)

P = projectile part of the instance = `[[inst+0x2d0]]+0x2ec`; S = the values of its object data, record + 0x1c (query 0x3a).

| Item | PC | Xbox (title update; the retail exe has the same code) | Level |
|---|---|---|---|
| Fault | DLC 1, 2026-12-22 / 23: with `wp_dlc_gold_shotgun` on Lara's back `pr_grenade` stays in the air next to her hand and explodes there (three measured throws, one of them frame by frame). With `wp_shotgun` in its place one throw flew at 149 units per tick. Before the golden shotgun was in the game 26 of 33 logged throws were faster than 140 units per tick, the other 7 mostly fell or landed close by | not measured (🔶 the code and the collision box of the golden shotgun are the same, so the same fault is likely) | in game; the partner was read on 2026-12-23: the instance of the golden shotgun |
| Launch | `0x6c9300`: P+0x80 = handle of the thrower, P+0x88 = handle of the weapon (for a grenade `g_grenade_thrower`), P+0x54 bit 0 + P+0x60 = aim point, instance +0x54 = thrower (`0x6c9424`, 0 for a handle that is no longer valid); a record with a body id at +0x0c gets a physics body, its shapes collision group 0xc (`0x6c958d`) | `0x823a2b30` | offline; the values read in game |
| Worn equipment | no body (instance +0x274 = 0); its shapes with geometry flag 0x100 are group 3 (`0x496cb0`, pushes at `0x496eba` / `0x496fbe`). Lara's own spheres have byte +2 not 0 -> mask 0x46 = switched off | - | offline |
| Pair filter | `0x48d170`, registered in `0x496360` for the group pairs (0xc, 1) and (0xc, 3) (table `[0xa037f4]+0x1c`, contact callbacks +0x20). No contact when: the partner is the answer to query 0x3b of the projectile; partner flags +0x18 bit 0 or bit 29; geometry flag bit 0 clear; the "not for projectiles" byte of the shape (sphere +0x20, box +0x42, capsule +0x36, type 13 +0x66) | `0x82131220` (retail `0x821312c8`), registered in `0x82134338` | offline |
| Query 0x3b | `0x6b6d10`: the instance of P+0x88 when that handle is valid, else of P+0x80. So a grenade names its launcher, and the filter knows neither the thrower nor the other things she carries | `0x823a1690` (retail `0x823a19a0`), the same order | offline |
| Contact | the callback `0x496220` (all group 0xc pairs except world and group 9) posts 0x3b to both instances and always returns 1 = the contact goes to the solver (`0x471e91`). Group 9 = enemies (`0x60f570`) has the callback `0x492680` and posts 0x3c | - | offline |
| Stick | 0x3b -> `0x6c6110` -> `0x6c6020(projectile, partner, contact)`: S+0x58 = 3 -> joint P+0x98 (`0x4e1260`, first body = the partner's, 0 = the world, point = contact point), state `0x6b6e80`; 2 -> explode `0x6c6360`. No look at the thrower | `0x823a2070` -> `0x823a1b68` (retail `0x823a23e8` -> `0x823a1ee0`): no look at the thrower either | offline |
| Other ways to `0x6b6e80` | `0x6c5fe0` and `0x6c61cb` (world contact): no joint. `0x6c91a3` (0x3c, an enemy): sets P+0x54 bit 1 and P+0x90. `0x6c8920` -> `0x6c6020`: joint point (0, 0, 0). The grenade in the air had a joint with first body 0, its point 14.8 units from the grenade, bit 1 clear and P+0x90 = 0: only the 0x3b contact with an instance without a body fits | the same four places (`0x823a1ae8`, `0x823a21fc`, `0x823a1fd8`, `0x823a1aa0`) | offline + the values read in game |
| Which projectiles | with a body: grenade (sticks to world, instance and target), spear and dart (S+0x54 / +0x58 / +0x5c = 2 / 2 / 3), Natla's fireball (2 / 2 / 2, under water 3 / 3 / 3). `pr_thorbolt` has no body id, bullets have no such record: they never reach the filter | the values are from the Xbox originals | offline |
| Fix | exe chain stage 57 `grenade` (`ours.grenade`, B332 provisional, on stage 56; own protection, nothing to translate): site `0x48d1bf` in the filter -> `0x1243e80` (60 B, `.tucmb`), bit 26 of the mask `0x1243000` (default 0x3fffffc -> 0x7fffffc): the partner is the projectile's thrower (+0x54) or hangs on it (partner +0x54) -> return 0. Refusing only the stick in `0x6c6020` would leave a grenade that bounces off the equipment. Diagnostics `0x1243fe8` count, `0x1243fec` last partner. Gates `check_grenade.py` 42 / 42, `emu_grenade.py` 15579 / 15579 | - | in game 2026-12-24 (stage 57 exe, two throws, both 14.2 m) and 2026-12-23 with the same 66 bytes on another exe (`211701a5` = stage 53 + `grenade`), DLC 1 `dlc_caverns`, golden shotgun on the back: 9.1 m after 1 s, 13.9 m after 2 s, `0x1243fec` = the golden shotgun; the same exe with bit 26 off: the grenade stays 1.7 m from Lara; a throw at an enemy sticks and kills it. The stage 57 exe itself: offline |

### 13.18 The two bullets of a gun, and thralls that burst (stage 64 `shadowshot`)

| Item | PC / TU | Level |
|---|---|---|
| Two bullets | the mode record of a gun names one bullet for normal time (`+6`) and one for slow motion (`+8`); weapon query 0x38 (`0x6c1cf0`) picks one | offline (code) |
| Slow motion means | retail and PC `0x6c1e01`: Lara's adrenaline (Lara `+0x1fc` bit 27). TU `0x823beb40`: in doppelganger mode the shadow power (game `+0x508`, its flags `+4` bit 6), else Lara's bit | offline (code) |
| `wp_dlc_handgun` (DTP 25345) | 965 `pr_dlc_handgunbullet`: damage 5 / 3, type 0; 966 `pr_dlc_handgunbullet_concentrated`: damage 11 / 5, type 1 | offline (data) |
| Thralls | type 0 is on their regeneration list, type 1 is not. A thrall whose last hit is the second bullet gets death kind 7 and bursts (13.12, T5); after the first one it lies down and gets up again | offline (code, data) |
| Seen | viking thralls, damage per hit without / with the power: Xbox 5 / 11, stage 65 5 / 11, stage 62 with it 5. Shot to 0 health with the power they burst on the Xbox and with stage 65, and get up again with stage 62 | in game 2026-12-30 (Xbox version in Xenia) |
| Fix | stage 64 `shadowshot` (`ours.shadowshot`, B366 provisional, on stage 63): the site calls the predicate 1047 (`0x765600` -> `0x123e073`). Gates `check_shadowshot.py` 24 / 24, `emu_shadowshot.py` 5 / 5 (5328 cases), 13 / 13 with the converted files | in game 2026-12-30 |

## 14. Markup, maps

### 14.1 Sonar map collision mesh (`*_map.drm`)

| Item | PC | Level |
|---|---|---|
| File | every unit has a separate `<unit>_map.drm`, used only by the PDA sonar: type-13 sections - the map header (sentinel `0xbeebbeeb`) and one collision mesh per further section (`dlc_water_wheel_map` has two) | offline |
| Mesh layout | header 0x58 B, then vertices, faces, KD nodes. Header `+0x00 .. +0x2c` floats, `+0x30 / +0x34 / +0x38` pointers (relocations), `+0x3c` and the counts `+0x40 .. +0x50` 32-bit, `+0x54` {u16 vertexType, u16 height}; vertices float4 (type 1) or int16 x3 (type 0); faces 20 B {u32 i0, i1, i2, 4 bytes, 4 bytes} (16 B: the first four); KD nodes {f32, f32, u32, 4 bytes: u8 axis, u8 leaf face count, 2 bytes} | offline |
| Units (type 0) | the general sections of a unit's own DRM hold the same collision Mesh structure, with one difference: the fourth word of a face is two single bytes and a u16 (swapped on the PC); in type 13 it is kept. With this rule the meshes of all 297 DRMs taken from the Xbox come out as in the played build but for 887 of 2.84 million bytes (`tools/typed_swap.py`) | offline |
| Byte order | decided by the place of each word, not learned: floats / counts / indices s32, `+0x54` and int16 vertices s16, the 4-byte fields raw. Base game map pairs (Xbox title update / layers vs PC bigfile, mesh of the same size): 23 meshes with the same content, 295 077 nodes, 258 253 faces, 2 250 506 words follow the rule, 0 against (`tools/map_mesh_fix.py proof`); 16 more were re-baked on PC | offline |
| DLC data | type 13 has no typed converter, so the generic table got it wrong: in B270 / B281, 18 of 22 DLC maps are wrong - KD node bytes swapped as u32 (e.g. `dlc_yggdrasil_hall01_map`: 749 of 5 933 nodes; the walk at `0x46c566` reads `+0xd` as the leaf count, so an inner node points outside the array), or header `+0x54` / counts / face indices left raw so that the PC finds no mesh at all (16 maps, all small `dlc2_*` rooms among them). `map_mesh_fix.py fix` rewrites 740 611 words in those 18 files; `check` then passes 22 / 22 | offline |
| Effect | with the swapped KD nodes the PDA sonar hung (seen in game, our build, Steam); that the fixed maps remove the hang and show the missing meshes is not yet confirmed in game | hypothesis |

### 14.2 Object markup poly lines (ledges, rings)

| Item | PC | Level |
|---|---|---|
| Layout | object DTP `+0x54` u32 markup count, `+0x58` relocated pointer to the markup records (0x5c bytes each); record `+0x58` = relocated pointer to its poly line {`+0x00` s32 point count, `+0x04 .. +0x0c` zero, `+0x10` points of 16 bytes {f32 x, y, z, w}}. Record `+0x2c` is the markup id (remapped on the PC: 267 base records carry another id) | offline |
| Rule P1 | every word of a poly line (count, header words, all point words) is a u32: PC = the Xbox word byte-reversed. Base game Xbox / PC pairs: 79 object DTPs, 265 poly lines, 704 points, 3 876 words (2 311 informative) follow it, 0 against (`tools/markup_poly_fix.py proof`) | offline |
| Cause | the converter types a DLC-new object DTP word by the learned type-7 table, keyed by the label of the region (the record `+0x58` path) and the offset in it. Where no base poly line of that label reaches the offset (from offset 0x180 = point 23 on) the coarse key ('C', root, last path component, offset) answers - u16 pair at offsets 0x180 / 0x18c / 0x198 / 0x19c | offline |
| DLC data | `dlc2_uo_gooconverter` DTP 22645, poly line of markup 2207 (the upper goo ring, 25 points): our conversion had `+0x938` (point 24 z, 3273.258) as a u16 pair (= -0.0), so the last ring point lay below the ring. B281 has this word right: 0 wrong words in 288 DRMs with an Xbox original (29 object DTPs, 83 poly lines, 2 288 words) - in B281 the tool is a guard | offline |
| In game | upper goo ring in our build before the fix (2026-11-30): the ledge ended at the seam, Lara hung on the last slanted piece 253 units lower and the camera tilted. After the fix (2026-12-01, two visits): Lara climbed all the way round; second visit 106 of 114 hang log lines at the same height, camera mode 11 throughout, jump-off with a target set (our build, Steam) | in game |

### 14.3 Markup type 22: TNode attach drop K2 (rock veins)

Found by @joeyxo-rgb (upstream PR #77); in the exe chain as stage 43 `k2fix`.

| Item | PC | Level |
|---|---|---|
| TU site | `0x823fddc4` `lis r9,-0x7df8` (`3d20 8208`), `0x823fddc8` `lfs f0,-0x1a54(r9)` (`c009 e5ac`); `0x823fde04` `fsubs f12,f13,f0`, `0x823fde08` `stfs f12,0xa8(r1)`: the attach z of a type-22 TNode is lowered by this constant | offline |
| Value | signed displacement: `0x8207e5ac` = `0x43ed099a` = 474.075. Unsigned (the stage-7 source): `0x8208e5ac`, inside `.pdata`, `0x40018d08` = 2.024233 | offline |
| PC stage 7 | S7d: site `0x707fc8` `jmp` -> stub `0x123f5cb` (`.tuext`); K1 `0x123d9b0` = 47.4075 (two readers, S7d / S7e), K2 `0x123d9b4` (file `0x6279b4`) read only by `subss xmm2, [0x123d9b4]` at `0x123f62d`, behind `cmp eax, 0x16` at `0x123f5d2` | offline |
| Fix | stage 43 `k2fix` (`work/ws/stage_k2fix/patch_k2fix.py`) on stage 42: K2 `08 8d 01 40` -> `9a 09 ed 43`, nothing else; `stage7_src.py` keeps the old K2_BITS so that the md5s of stages 8..42 stay | offline |
| Effect | PR #77, the same word on the contributor's installed exe (Steam, 2026-12-12): she grabs and hangs at the intended height, the hard goo-corridor jump before the machine room succeeded first try; the stage 43 chain exe is not played | in game (contributor) |
## 15. Navmesh (NavPower)

### 15.1 Navigation image and areas

| Item | PC | Level |
|---|---|---|
| Data | unit Level `+0x60` -> first dword 0xffffffff, image at `+4` -> AddResource `0x42e990` (called at `0x48c42f` / `0x48c499`) | offline (code) |
| Image | resource 1 {0, 1, size, checksum, kind 0x10000}, u32 COUNT, COUNT resources of kind 0x20000. Little-endian on both platforms **except COUNT**, which is in the native order of the platform (82 base-game Xbox / PC pairs) | offline |
| Conversion | a conversion that swaps COUNT like the payload breaks the image: the fork's own DLC conversion had 5 187 such words in 10 DLC 2 units and fixes them with a rule (navigation words = the Xbox bytes, COUNT swapped); the B289 kit has it right: all 22 unit DRMs with a navigation image (10 DLC 1, 12 DLC 2, 315 635 words) equal the Xbox image with COUNT swapped, 0 words differ (checked 2026-12-12) | offline |
| Area | header `+0xc` size, `+0x10` checksum, `+0x30` end, `+0x48` / `+0x54` bounding box; area `+0` centre, `+0xc` normal, `+0x18` radius, `+0x30` edge count (low 7 bits) and flags, `+0x34` flags (0x1100 in every file), edges of 0x14 bytes from `+0x38` | offline |
| Area `+0x30` bits | 0..6 edges, 7..16 island (0x3ff = none in files), 17..21 layer, 22..24 graph, **26 custom area** (hand-made, not generated; only copied), **27 blocked by an obstacle** (run time only, set by `0x413922` in `0x4137d0` when the obstacle penalty is >= 15) | offline (code) |
| Area `+0x34` / `+0x2c` | `+0x34` byte 0 = OR of the obstacle flags, bits 8..11 = rounded obstacle penalty multiplier 1..15 (`0x4137d0`); `+0x2c` = usage mask: when non-zero the mover mask must hit it (`0x41bd12` / `0x41c102`) | offline (code) |
| Pathfinder skip | bit 27 and (`+0x34` byte 0 & mover obstacle mask) != 0 -> the area is skipped, unless the mover already stands in a blocked area (`0x41bd26` / `0x41c0ea`) | offline (code) |
| Obstacles | `0x48aa30` -> `0x41b5b0` -> `0x41af30` ("ObstacleDat::m_penaltyMult") -> BoxObstacle ctor `0x413340` (vtable `0x841c00`, `+0x10` penalty, `+0x14` flags); penalty 15.0 = full block. Which game objects place obstacles was not traced | offline (code) |
| Runtime | planner `[0x8bf310]` -> 32 layers -> 8 graphs -> area block `[g+0x1c]`, size `[[g+0x18]+8]`, stride 0x38 + 0x14 x edges | offline (code) |

### 15.2 DLC data and 3D images

| Item | PC | Level |
|---|---|---|
| DLC statistics | 21 DLC units, 3 141 areas: bit 27 in no file; `+0x34` always 0x1100; `+0x2c` 0 except in bit-26 areas; bit 26 only in DLC 1 (209 areas, all `+0x2c` = 1: `dlc_caverns` 27, `dlc_caverns_hall` 133, `dlc_dungeonhallb` 9, `dlc_water_wheel` 10, `dlc_level1_start` 30), 133 of them face downward; DLC 2 has none | offline |
| `dlc_yggdrasil_end` | the navigation of the end room was rebuilt for the DLC: 45 of its 600 areas are identical to base `l7_yggdrasil_end` (549 areas) | offline |
| 3D image | Level `+0x68` points into the same navigation section as `+0x60`; first dword 1 = a 3D image follows, 0 = empty. 21 of the 119 listed units have one; every unit whose object list names a volumetric creature (`bat_enemy`, `shark_blueshark`, `shark_greenland`) has one, the only other is `dlc_dungeon`. The arena units `l7_helheim03`, `l7_yggdrasil_hall02`, `dlc_yggdrasil_hall02` have none | offline |
| Navigation is unit data | the enemy DRMs carry no navigation; an enemy paths on the graphs of the loaded units | offline |

### 15.3 Debug drawing left in the exe

| Item | PC | Level |
|---|---|---|
| Renderer bridge | vtable `0x845224` (`[0x8c0f3c]`): slot 0 -> `DRAW_DrawLines` `0x5bfcd0`, slot 1 triangles `0x5bfa40`, slot 3 text = empty stub; frame hook `0x5da141` -> `0x42f900` gated by `[[0x8c0f0c]+0x10]` | offline (code) |
| Switches | 39 BoolSettings (vtable `0x841144`), all 0 in `.bss`: `planner_areas` `0x8bf2e5`, `planner_areas_solid` `0x8bf2e6`, `planner_connectivity` `0x8bf2e7`, `area_normals` `0x8bf2ec`, `obstacles` `0x8bf308`, `recent_navprobes` `0x8bf309`, `draw_mover3d_path` `0x8bf006` | offline (code) |
| Layer mask | `[0x88e454]` (file value 0xffffffff), read only by the planner draw `0x418680`; nothing is drawn unless a navigation layer is in the mask | offline (code) + in game (drawn with the switches and the mask set) |
| Edge colours | `0x40c3a0`: light blue = edge type 0x200; red = area bit 27 on either side; orange = `+0x34` bits 8..11 > 1; yellow = bits 12..15 > 1; blue = bit 26 differs; magenta = bit 26; else green. Areas are filled with alpha 0.25 | offline (code) + in game (red edges = bit 27 seen in `dlc_yggdrasil_hall02` / `dlc_yggdrasil_end`) |

## 16. Render meshes (type 12)

### 16.1 Vertex format hashes and the DEC3N table (`tools/mesh_tables_build.py`)

| Item | PC | Level |
|---|---|---|
| Vertex format | `{u64 hash, u16 n, u8 stride, u8 0, u32 0, elems[n] {u32 semantic, u16 offset, u8 type, u8 0}}` (layout in `tools/mesh_convert.py`). The PC bigfile.000 holds 18 element lists in 1 527 Mesh sections of 1 056 DRMs, each list always with the same hash (0 conflicts); the base pairs give the same 18 lists and hashes. `mesh_convert` looks the hash up by element list (semantic, offset, PC type); an unknown list gets a synthetic md5 hash | offline |
| DEC3N -> UBYTE4N | Xbox element type `0x11` (three 10-bit two's complement values: `x >> 20`, `x >> 10`, `x`) becomes PC type 5, bytes 0 / 1 / 2 (+ byte 3 = 127). The byte per 10-bit value is a table, not a formula: majority over the base pairs (Mesh sections paired by position, batches of equal vertex count, element `0x11` against type 5 at the same offset, every Xbox Mesh id once): 11 650 581 components, 95.92 % on the majority byte, 0 ties; 127 of 1 024 values differ from `trunc(127.5 + s / 4)`, 1 value never occurs (formula kept) | offline |
| Files | `mesh_convert` reads `work/render/pc_vdecl_hash.pkl` and `work/render/dec3n_lut.pkl`. `mesh_tables_build.py build` writes both from the PC game alone (format hashes from bigfile.000, DEC3N table from `docs/data/mesh_tables.json`, md5 gate on both); `learn` re-derives both from the base pairs (needs the Xbox layers) and compares them with the recorded file | offline |
| Installer | reads the hashes from the player's `bigfile.000` too: `docs/data/vertex_formats.json` (`tools/release/vertex_formats_build.py`, 9 s) names one place per element list, 18 in all, no hash; the md5 of the 18 blocks is checked | offline |
| Effect | DLC Mesh sections converted with these tables against the B289 kit: 331 sections in 230 DRMs, 330 byte-equal outside the id words (texture / material ids, mapped by the id table), relocations 331 / 331 equal. The one left is `co_lights.drm` Mesh 22614 (no batches): the kit keeps 8 header words at `+0x30` .. `+0x4c` in Xbox byte order, `mesh_convert` swaps them - not a table byte. Without the tables 307 of the 331 differ (3 648 hash bytes, 1 120 655 UBYTE4N bytes) | offline |
| Terrain | `tools/terrain_convert.py` does not read these two tables | offline (code) |

## 17. Materials and shaders

### 17.1 Material section (type 10)

| Offset | Content | Level |
|---|---|---|
| `+0x28` / `+0x2c` / `+0x30` / `+0x34` | 4 shader lib ids (data) / `PCShaderLib*` (run time): PS pass 0 (depth / alpha test), PS pass 1, PS pass 2 (colour, lit), VS; 0 = empty | offline |
| `+0x38` | blend type (5 additive SRCALPHA / ONE, 6 reverse subtract, 2 - 4 / 7 - 9 others; `0x527a80`) | offline (code) |
| `+0x40` | bits 0x88 = translucent sort class only | offline (code) |
| `+0x44` bit 1 | back-buffer users (153 / 153 such materials): render key 0x400 at `0x50fa54` -> list `+0x648` instead of `+0x628` (`0x503367`, terrain `0x5116f8`) | offline (code, data) |
| `+0x4d`, `+0x4e` | render flags: Xbox {6, 0} is {3, 3} on the PC (923 different materials of the DLC files), {0, 0} stays (3) | offline |
| `+0x4c` .. `+0x53` | per-pass bytes: `+0x51` ordinary texture records, `+0x52` all records; records [`+0x52`, `+0x52` + byte `+0x50`) are per-instance textures | offline |
| `+0x58` / `+0x5c` | PS MaterialParams count / pointer -> PS c100 (`0x505acf`) | offline (code) |
| `+0x68` / `+0x6c` | VS MaterialParams count / pointer -> VS c25 (`0x505c2a`); `+0x3c` is not a VS count | offline (code) |
| Texture record | {u32 id, f32, u32 type, u8 kind, u8 slot, u16 filter}; kind 9 = back buffer, 10 = depth buffer (texture from `[[renderer+0xfa50]+0x46c+kind*4]`); a sampler without a record keeps the previous draw's texture. Set-up `0x505ad4` .. `0x505bb2`, bind `0x5076e0` (mip bias via `0x527840`) | offline (code) |
| Per-instance records | kind 1 / 2 / 3 (terrain: three per-chunk atlases fetched at texcoord0.zw); the record holds a default id (PC 121 / 255 / 719, Xbox 119 / 288 / 147), the real texture comes from the terrain Y record's i32 x4 = indices into the terrain texture list. The terrain init `0x510780` resolves them into a 0x24-byte entry per Y record at `[obj+0x38]`; the draw (`0x510dd0` -> `0x505a90`, loop `0x505b80`) samples `entry[kind - 1]`, 0 -> the record default. Record word `+8` ("type") is not read by the bind loops | offline (code, data) |
| Per-instance defaults | the id word `+0` is an id reference (type 5) like in the ordinary records; default ids pair Xbox 119 -> PC 121 (kind 1, 731 / 731 pairs), 288 -> 255 (kind 2, 265), 147 -> 719 (kind 3, 625); f32 / filter / type equal in all 1 736 paired per-instance records. The converter re-slots them like ordinary records, so a shader translation must map them too | offline (data) |
| MaterialParams | the layouts differ between Xbox and PC per shader family (a per-lib-pair permutation / compaction); blind scaling gives wrong colours (green planks, red tints). When a PS is replaced by a translation, its MaterialParams become the Xbox values (missing vec4s appended, the block grows, relocations behind it shift) | offline + in game (the wrong colours) |

### 17.2 Runtime objects

| Item | PC | Level |
|---|---|---|
| MaterialSection | vtable `0x84c8d4`, hash {buckets `0x8a6ebc`, nodes `0x8a6ec4`}, bucket = id % buckets; node {next, id, PCMaterial*, data, refcount, size}; resolve `0x550ae0` / `0x550b20`; node write `0x551e84`; the **first loaded copy of a material id wins** (`0x551ec9`) | offline (code) |
| PCMaterial | 0x1c bytes, vtable `0x849018`, ctor `0x505cf0` (RenderDevice `+0xa0` = `0x507180`); slot 0 `0x505980` clears all 4 libs if any lib has no D3D shader | offline (code) |
| ShaderLibSection | vtable `0x84c874`, {`0x8a6ef0`, `0x8a6ef8`}; PCShaderLib vtable `0x849a78` (RenderDevice `+0xa8` = `0x5071f0`) | offline (code) |
| Current material | `[0xa14188]` (written by `0x506b80` / `0x5066e0`) | offline (code) |
| Loaded stream groups | vector {count `0x8aa5cc`, capacity `0x8aa5d0`, entries `0x8aa5d4`} (12 bytes: record (`+0xc` name), u32, u8 keep); load `0x5b8dc0`, streaming set `0x5b8fc0` | offline (code) |
| Stream group content | stream groups hold only materials, shader libs, textures, terrain and tiny DTPs | offline (data) |

### 17.2.1 Deferred release of render resources (stage 55 `releasewalk`)

| Item | PC | Xbox (retail; the title update has the same code) | Level |
|---|---|---|---|
| Resource node | `PCExternalResource` inside every render resource: {vtable, id (counter `0xa14148`), previous, next, device}, ctor `0x502600`, dtor `0x502670`; at +4 in PCTexture, PCRenderModel, PCRenderLight, PCLightResource, PCRenderTerrain and PCShaderLib, +8 in PCMaterial, +0x10 in PCWaterSurface, +0x24 in PCRenderModelInstance, +0x5c in PCRenderTarget. All living nodes hang on the device, `+0xfda4` / `+0xfda8` | the node has a field for the chain below, at +4 | offline; read in two crash dumps |
| Release | does not delete: appends the node to the list {count, capacity, data} at PCRenderDevice (`[0xa1407c]`) `+0xfdac`. Seven functions with the same code: `0x506bb0`, `0x50dad0`, `0x50fe70`, `0x510530`, `0x5117b0`, `0x515690`, `0x516d80` | puts the node at the end of a chain: device `+0x6024c` = where to write the next one. Also seven: `0x821b0170`, `0x821b1cd0`, `0x821b73f0`, `0x821bcb00`, `0x821be890`, `0x821c0278`, `0x821c0e38` | offline |
| Growth | a full list doubles: `0x55e3c0` allocates, copies, **frees the old buffer** | nothing to grow | offline |
| Delete | `0x47ab90` deletes every entry (slot 0 of the node, argument 1), sets the count 0, frees the buffer. Five callers: `0x50994c` / `0x509965` (device frame), `0x509425` (the device is taken down), `0x47af6d` / `0x47afb0` (in `0x47af40` / `0x47afa0`, which set and clear a flag; not looked at further) | `0x821ac710` (TU `0x821aa5b0`) deletes the chain at `+0x60240`, then moves `+0x60244` -> `+0x60240` and `+0x60248` -> `+0x60244`: a resource waits three rounds, presumably because the GPU may still read it. The device dtor calls it three times | offline |
| Release from a destructor | a resource can release another one while the list is deleted: water surface `0x515f70` -> `0x453b30` -> `0x516180`, call `0x5161b8` -> its texture (made at `0x5160e0`) | goes to the newest chain, which is not being deleted | offline |
| Fault | the loop keeps a pointer into the data and reads count and data again only for the end. When the list grows during the loop, the pointer stays in the freed buffer and never meets the new end: the rest is deleted from freed memory, then the words behind the buffer are read as objects. Crash at `0x47abb7` with ecx = 0x810 = size of the freed heap block. Two dumps after a death in the DLC 1 water area (2026-11-13, 2026-12-23): 512 entries = capacity, plus one texture; in the second dump entry 105 was the water surface, its id 7140, the texture 7141. The list must be exactly full, so the same death often passes | no such fault. The prototype of 2007 (`XenonRenderDevice::ResolveDeferredReleases`) still has the PC's loop | in game (the crash); the cause from code and dumps |
| Fix | exe chain stage 55 `releasewalk` (`ours.releasewalk`, B330 provisional, on stage 54; own protection: the PC node has no field for the chain): `0x47aba1` .. `0x47abcd` walk by index, count and data read every round. Gates `check_releasewalk.py` 21 / 21, `emu_releasewalk.py` 1008 / 1008 | - | in game 2026-12-23 with the same 45 bytes on another exe (fork build `4acbeb10`; the list made full on purpose before every loop): grew during the loop 9 times, no crash. The stage 55 exe itself: offline |
| Same form of loop | other loops of the PC keep a pointer and read the end again. Six more of them delete their entries: `0x425030`, `0x44c640`, `0x44db40`, `0x44db74`, `0x44e020`, `0x44eb10`. Whether a list there can grow during the loop was not looked at | the same form in `0x820f0fe0`, `0x820f7de8`, `0x820f8190`, `0x820fada0` | offline (search for the form only) |

### 17.3 Shader lib container (type 9) and registers

| Item | Xbox / PC | Level |
|---|---|---|
| Entry | Xbox: `0xbaadf00d`, size, 8-byte hash, Xenos container (0x102a1100 PS / 0x102a1101 VS), constant table, microcode. PC: u32 word0, u32 size, hash, D3D9 tokens; **PC size word = (16 + code bytes) \| (dcl_cube sampler mask << 16)** (6 139 / 6 139 base libs) | offline |
| Samplers | a declaration at s16 or above broke the driver at start-up: stay in s0 .. s15. s15 = fog / attenuation lookup `texld (v4.w, c54.z)` (the Xbox shaders read their `AttenuationSampler` s15 the same way); final colour `lerp(color, c0, fog)`. Xbox `p_Lights` uses 13 registers per light | offline + in game (the start-up failure) |
| PS registers Xbox -> PC | MaterialParams c100 -> c100; MaterialOpacity c1 -> c98; TimeVector c33 -> c53; CameraPosition c35 -> c1; AlphaThreshold c4 -> c2; ScreenExtents c16 -> c51; DepthToW c36 -> c77; GlobalParams[7] c147; InstanceParams c132 | offline |
| VS registers Xbox -> PC | MaterialParams c100 -> c25; TimeVector c98 -> c23; TexcoordScale c161 -> c254; CameraPos c16 -> c24; fogScaleAndOffset c96 -> c22; World / WVP / VP stay c4 / c0 / c12; the PC adds NormalScaleOffset c21, WorldToPSSM0 c81, SkinMatrices c85 + 168 | offline |
| Permutation slots | pass-2 PS: Xbox 2 -> PC 8 (PC k <- Xbox k & 1); pass-0 PS: Xbox 2 -> PC 4 (PC 2 = depth permutation c78, PC 3 empty); VS 256 permutations, the PC lacks Xbox 40 - 42 / 104 - 106 / 168 - 170 / 232 - 234 and adds PSSM in 32 / 96 / 160 / 224; PC depth VS slots write z/w to TEXCOORD6. A missing permutation slot means the surface is not drawn | offline + in game (a DLC 1 water surface not drawn) |
| Built-in exe shader libs | the PC keeps `.shad` blobs in `tru.exe` (e.g. ColorDOF `0x10d8fc0`; 13 constant tables). Xbox render device fields `rd+0xfd84` .. `+0xfdb0` (ctor `0x821afd78`): motion-blur VS lib `0x8272fc20` (4 shaders), velocity PS lib `0x82730e80`, post-fx lib `0x82710530` (22 shaders vs PC 4; slot 14 = camera motion blur, slots 12 / 13 = VSM blur). They are in no DRM: a port takes them from the exe image | offline (code) |

### 17.4 DLC 1 grapple rings: base ring material as donor

| Item | PC | Level |
|---|---|---|
| Material | material section (type 10): `+0x28 / +0x2c / +0x30 / +0x34` = ShaderLib ids (pixel shader per pass 0-2, vertex shader), each an id reference of relocation kind 9; textures are id references of kind 5 | offline |
| DLC data | `dlc1_ei_grapple_wall` materials 21164 (far LOD) / 21093 (near LOD), `dlc1_ei_grapple_ceiling` 20345 / 20344. Their Xbox shader tuple has no PC translation (item 8 of `docs/INVESTIGATION.md`); the near LOD (8 texture registers) shows the normal map as colour with every shader tried, the far LOD renders right with the base PC shaders | offline |
| Donor | base ring `ar_ei_grapple_wall` (PC bigfile), material 16637 with ShaderLibs 1704-1707 and its textures. Taking only the shaders is not enough: the base shaders read the texture slots in the base material's roles, so both LODs get the whole base material (data and relocations) | offline |
| Rule ring | 4 steps per file: far LOD slots 0-3 -> 1704-1707 (ShaderLibs copied from the base file), near LOD := copy of the far LOD, both := base material 16637 (missing textures / ShaderLibs copied, vertex-shader inputs of the base material must be covered by the DLC mesh); ShaderLibs only the replaced materials used are dropped. Check: both materials and every section the base material references equal the base file's sections byte for byte (`tools/rule_owned.py` check / apply) | offline |
| In game | rings drawn flat yellow before the rule; with the rule the DLC 1 grapple rings look like the base game's rings (tested in game 2026-10-30, our build) | in game |
| Not covered | the switch rings of `dlc1_uo_bend_switches` (pillory) are other materials and not part of this rule | offline |

### 17.5 Does a DLC material draw the Xbox picture?

| Item | Fact | Level |
|---|---|---|
| Values in the wrong places | `dlc1_uo_sluice_gate` 21084 (PC shader 1068) and 23198 (PC 356), `dlc1_health_pack` 21016 (PC 1038): the shaders are exact PC twins, but 13, 13 and 6 MaterialParams stand in the wrong lane (mean colour distance to the Xbox 0.28 / 0.07 / 0.02). Each of these shaders has one base material only, with several equal values (1.0), and the learned lane map took the first equal one. `tools/material_lane_fix.py` measures the lanes in both shaders: all values equal, then one raised on each side, equal answers = the same value. Then every slot, without a light and with each of the seven PC lights, equals the Xbox (0.000 -> 1.000). The measured lanes applied to the base materials 14898, 4602 and 14821 give the PC game's own values (32 of 34, 35 of 37, 39 of 41 lanes answer) | offline |
| Stand-in of outfit J | `dlc_costume_j` 24275 (Xbox pixel shader 2097) draws with PC 712 and leaves four textures out. `tools/stand_in_shader_fix.py` puts the Xbox shading into the PC light code of the stand-in (library 3659): 1.000 over 8 slots, no light and each light. The difference in the picture is small | offline |
| Light inside the DLC 2 switches | mesh 22754 of `dlc2_uo_punch_switch`, batch 0 (40 triangles, a cylinder 590 wide and 1290 high inside the column) with material 22844; `dlc2_uo_capsuleadren_switch` 26589 the same way. Xbox pixel shader 2476 / 2473: colour x COLOR0.w, alpha x COLOR1.w x MaterialOpacity. The stand-ins 688 / 689 have neither: the light never goes out. The other outputs of 689 equal Xbox 2477; against 2474 the position differs, the Xbox adds a sine wave along the normal. `tools/switch_glow_fix.py` | offline; with the fix the light goes out in game |
| COLOR1 = colour of a model part | a skinned vertex shader can pass on the fourth row of the bone matrix, c[85 + 4 x bone + 3], as a colour; without bones it writes 0. The PC game does it itself (vertex shader 1512: COLOR0 = vertex colour, COLOR1 = this row; 1849 and 2027 COLOR1 alone; others, for example 26 and 709, put the row into COLOR0) | offline |
| Lit bit | bit 31 of material `+0x44`: set in all 608 materials of a build whose pass-2 shader has the light chain. A material that gets an unlit shader takes the Xbox word (bit off) | offline (data) |
| Visibility accumulators | some Xbox light blocks also add up the bare visibility of the lights (no colour): 2097 multiplies the reflection with it. On the PC the factor in front of the light colour is that visibility (sun without shadow = 1) | offline |
| Lights on both sides | PC pixel shader: ShadowLights[3] c178 (5 registers each, bools b0 - b2), NonShadowLights[3] c193 (b3 - b5), SunLight c208 (b6, direction c209, colour c212); s11 - s13 light pictures, s14 shadow map. Xbox: `p_Lights` 13 registers per light, 0 - 5 point / spot, 6 = sun (only [79] direction and [81] colour) | offline |
| Vertex shader stand-ins | 26622 (machine room terrain, Xbox 2695) on PC 1595 and 25165 (goo grinder, Xbox 2465) on PC 71: 1595 adds a wave along the normal from its own MaterialParams c25 / c26 and TimeVector (base-game goo), which 2695 does not have and for which the material brings no values; 71 lacks TEXCOORD3 / 4 (normal, view). PC 233 and 75 are twins of base Xbox shaders that compute exactly what 2695 and 2465 do: all outputs equal in the 36 slots that draw colour | offline |
| Comparing vertex shaders | PC slot k with one of the bits 0x38 is the Xbox slot k + 8 (the PC left the group 8 - 15 out). In the slots without bit 0x80 the PC mesh holds normals and tangents as 0 .. 1 and the shader unpacks them with NormalScaleOffset c21; the Xbox shader gets them unpacked | offline |
| Texture list of a material | record of 16 bytes: u32 texture, f32, u32 use (0 - 7), u8 kind, u8 sampler register, u16; ordinary records first (u8 `+0x52`), then the ones filled per terrain piece (u8 `+0x50`); `+0x4f` = all of them, `+0x51` = the ordinary ones without pictures of the engine. The order of the list has no meaning for the shader, only the register has: PC materials of the base game often have the Xbox textures in another order. Compare lists by texture or by use, not by place | offline |
| Parts of the doppelganger of DLC 2 | mesh 21730 of `doppelganger_casual`, by the boxes of its triangle groups: 26348 face, 26349 neck, 26350 arms and belly, 26352 hands, 26351 gloves, 26355 vest, 26356 its hem, 21686 / 21687 trousers, 26357 - 26360 equipment, 26346 boots and hair tie, 26347 braid, 25521 / 26344 / 26345 hair, 7069 eyes. The vest without a direct light: contrast (standard deviation of the brightness, real textures) 0.014 with PC 695, 0.060 on the Xbox and with 3708. Braid and hair tie have the same textures, values, mesh corners, bones and shader results on both sides | offline |
| Changed material, number of the base game | the first loaded copy of a number wins (17.2), and its library goes with the file it came from. A material another file holds with other libraries gets a number of its own; only its mesh names it. 7069 (also in `doppelganger`, `lara_doppelganger` and a base game file, all with 691) is 27007 in `doppelganger_casual`. 21164 (also in `dlc1_ei_grapple_wall`, the base game ring 1706 since B307) is 27008 in `dlc1_uo_dragon_slider`. Hair: 2404, 2406, 7070 - 7072 of the DLC files are 27001 - 27005, and mesh 7067, which names three of them and which only one DTP names, is 27006; the base game keeps the old numbers with PC 56. `renumber` in `docs/data/own_shaders.json`; `tools/shared_number_check.py` compares the DLC 2 player files, too, and names them in its output | offline |
| Doppelganger files, same number and other content | B334 and B346, `doppelganger`, `doppelganger_casual`, `lara_doppelganger`, `player_tru_dlc2_extension` against every file of the tree and of the PC base game, all bytes: materials and libraries 0 (up to 62 materials per file are shared, all equal), nothing named that the file does not hold. The Xbox has none either. Textures: 25 / 49 / 45 / 0 numbers have other bytes than the base game copy. Same picture in another compression, but for 208 to 210 (button picture: Xbox A, PC a blue dot), 241 (64 against 256 pixels) and 2226 (alpha; base game copy only in `co_doppelganger`) | offline |
| Second copy of a loaded number | the start function of the section handler counts up and sets a flag (material `0x551ec9`, texture `0x551fb5` .. `0x551fbf`); the loader turns it into bit 0 of the section entry (`0x54ff36` .. `0x54ff43`) and skips the data of such a section (`0x5500d4` .. `0x55012d`), whatever its size. On unload the count goes down, only the last file frees it (material `0x550970`, texture `0x550c20`, library `0x550e00`). A texture names nothing else, so two versions of a texture cannot leave a dead pointer; a material names libraries, so two versions can | offline (code) |
| Waves in the vertex shader | Xbox 2371 and 2459 (goo of DLC 2) move the vertex along its normal before the bones do: two sines of TimeVector.x and TEXCOORD0, speed c100.xy, height c100.zw, frequency c101.xy (PC c25 / c26), times 1 - COLOR0.x. PC 1911, the stand-in, is the same shader without it. The vertex values are in the material at `+0x68` (number) and `+0x6c` (pointer); the converter carries them over. Slots with bit 0x80 have no waves on the Xbox either | offline |
| Colour of a model part | Xbox 2471, 2565 and 2580 pass on the fourth row of the bone matrix as COLOR1 (slots without bones: 0), 2580 also TEXCOORD1 in TEXCOORD0.zw as (v, u) x TexcoordScale.y. The rest is PC 75 | offline |
| Goo fall at the start of DLC 2 | `dlc_level2_start` 24691 (Xbox 2458): PC 1910 drew the surface black, so it was missing. Brightness of the fall (0 to 255), same camera and same hint on both sides: 167 with 1910, 229 with 3726, 225 to 237 in three pictures of Xenia; the pool in front of it 141, 145 and 181 (its shader and data equal the Xbox; the PC has no bloom) | in game, Xenia |
| Waves of the DLC 1 water | Xbox 2058, 2066, 2095, 2174, 2210 and 2217 move terrain water the same way, with one or two vertex values (26584: height 10); 2095, 2210 and 2217 turn the normal with the wave. PC 243, 1220 and 164 have no waves. `tools/own_shader_fix.py` (`with_wave`) finds the place in the translated Xbox program where the moved position stands (solved from the clip position), puts that code in front of the PC program and gives it the moved position as the vertex, in the depth slots, too, so depth and colour stay on the same surface | offline |
| Done | `tools/shader_role_check.py` named 157 copies of 67 materials on B289 + the later data steps. All are done (`tools/own_shader_fix.py`: mean colour distance to the Xbox before 0.05 to 0.7 with made-up textures and light, after 0). 22844 and 26589, the light inside the switches of DLC 2, came with B338_switchglow. Not compared yet: the pixel shaders of pass 0 / 1 (depth, alpha test) | offline |
| Hair light, Xbox 69 | N = normal, T = strand direction ([1].x tangent + [1].y bitangent, made square to N), H = half vector, s = setup texture s1.w x [2].z x T.L, wrap = (1 + N.L) / 2, lobe(t) = (1 - (t.H)^2)^([2].x / 2). Colour = s4 x (s0 x [1].z x (ambient + wrap x (sqrt(1 - (T.L)^2) + [0].rgb x lobe(T - sN))) + s2 x [2].y x wrap x lobe(T + sN)). [0].rgb is the tint of the first highlight as red, green, blue (the `.zxy` in the shader code is only the order of its registers), [0].w the weight of the irradiance, [1].z the weight of the diffuse texture, [1].w the sign of the whole normal-map normal, [2].x the exponent 50, [2].y the weight of the second highlight, [2].z how far s1 shifts both. The formula == the shader for three sun directions (gap 0.00000). Lara, Alister, doppelganger [0] = (0.110, 0.043, 0.043), a reddish brown; Natla (0.361, 0.357, 0.329) and [1].z = 0.6. Amanda has 450 with exponent 60 | offline |
| Hair light, PC 56 | the PC game's own twin of 69: s4 x (s0 x [0].y x (ambient + max(N.L, 0)) + s2 x [0].w x max(R.V, 0)^[1].x) with [1].x = 1. Values: [0] = (irradiance weight, diffuse weight, sign of the normal, highlight weight), [1].y = the shift of 69, which 56 does not read. Tint, exponent, s1 and the soft light (wrap) have no place. 57 == Xbox 70 (36 slots). All 16 base game DRMs with a 69 on the Xbox have 56 on the PC: 10 Laras, `alister`, `co_alister`, `co_doppelganger`, `co_natla` and two more; Amanda (450) has 502 with the same values. Without a light 56 == 69; with real textures and one light the colour distance is 0.02 to 0.09. The DLC files had 56, too; since B361_hair they have 3757 = 69 in the PC light code. Same camera, doppelganger at the start of DLC 2, red / blue of the hair from behind: 1.28 with 56, 2.64 with 3757, 2.24 in Xenia (#221) | offline; doppelganger in game |

### 17.6 Which lights a draw gets (stage 66 `lightorder`)

| Item | PC / Xbox | Level |
|---|---|---|
| Limit | PC material shader: 3 shadow lights (b0 - b2, c178, 5 registers each), 3 plain lights (b3 - b5, c193), sun (b6, c208). Xbox: `LightEnabled[7]` b14, `p_Lights[7]` c140, `p_ShadowEnabled[7]`: 7 lights of any kind | offline (shaders) |
| Light list of a model | the light pass `0x56d5c0` walks the collected lights (`+0x250` / `+0x258`) and adds each to the list of every object it reaches (object `+0xdc`, count `+0xe4`, at `0x56d9cd`). The draw `0x56bbc0` hands the whole list to the device: SetLights `0x5076a0` -> `0x505530`, copy at scene `+0x123c`, count `+0x1234`, cached set `+0x1654` cleared | offline (code) |
| List of level geometry | made from two 64-bit masks and a table of its own (`0x511928`, table `0xa14f88`), caller of the builder `0x511ad2`. Same order in every frame measured, also while the order of the models changed | offline (code); order in game 2026-11-09 |
| Set builder `0x504cc0` | (this = scene) keeps the first lights of the list that fit, 7 at most: 1 sun (`[light+0x1c]+0x42c` == 2), 3 shadow places, 3 plain places; plain lights beyond 3 use free shadow places, shadow lights never use a plain one. Shadow light: CastsShadow `0x50a080` = light `+0xc5` bit 2 and resource `+0x1878`; a light with a projector picture (resource `+0x418`, at most 2) takes a shadow place too. A light without a place is taken out at `0x504e56`: it does not light the draw at all | offline (code) |
| The set | word number, byte count, byte category (bits 0-1 shadow places, 2-3 plain, 4-5 projector, 6 sun, 7 shadow with shadows switched off), then the light instances sorted by address. Table `0x504700` (scene `+0x1250`, 256 sets per frame) compares count and entries, not the category | offline (code) |
| Slot distributor `0x5042b0` | walks the set when the draw runs: sun slot 6, projector lights from 0, other shadow lights behind them, plain lights 3 .. 5; `0x50a5f0` writes the constants of a slot, `0x526940` the bool mask | offline (code) |
| Throne room of DLC 2 | six lights of the cutscene reach the models at the throne. Shadow lights: bright warm (0.95 / 0.82 / 0.60), white, 15 500 units away (0.86), cool from the side (0.21 / 0.36 / 0.40), warm from above (0.76 / 0.61 / 0.35); plain: cool and dim, warm. The list of the models changes its order from frame to frame, and one shadow light is left out: in three frames in a row the cool one, the white one and the bright warm one. That is the flicker on Natla's chair and on the doppelganger. 96 light sets in the frame, 10 lose a light: 5 of models, 5 of the level | in game 2026-11-09 (test plugin, cutscene held at 9.28 s) |
| Fix | stage 66 `lightorder` (`ours.lightorder`, B368 provisional, on stage 65): `0x504e6d` -> `0x1244590`, `0x504367` -> `0x12447f9`. Only when a light has no place: a model's list is sorted (sun, projector lights, distance to the middle of the lights in steps of about 1.2, address) and the loop runs again; then the shadow lights left out take the free plain places, behind the sorted entries. The set carries the choice to the distributor, no other memory. The white light is the one drawn without a shadow in the throne room. Gates `check_lightorder.py` 40 / 40, `emu_lightorder.py` 14 / 14 (20000 random draws, 10820 of them byte-equal to stage 65 because every light has a place). Throne at 9.28 s, 6 s of video: 0 of 359 frame changes above 1.0 in mean brightness, stage 65 has 213; 6 of 6 lights in every frame. `dlc_dungeon`, start point: 135 of 136 light sets as in stage 65, one leaves out another light; no set loses a light at the start points of `l4_traprooms` and `l1_ship_sinking_hall` | in game 2026-12-30 (Proton) |

## 18. Sound

### 18.1 SoundPlex Wave leaves

| Item | PC | Level |
|---|---|---|
| Reader | the leaf handler `0x591220` reads the data of a Wave leaf (node type 2): `+0` u32 wave id, `+4` u8 FMOD priority, `+5` u8, `+6` u16; the id is looked up among the loaded wave sections (section type 6) by id. There is no relocation on `+0`, so a wrong id gives a silent leaf, not a crash | offline |
| Rule | PC `+0` = the PC wave id of the Xbox id (base wave map for base waves; DLC-new waves keep their Xbox id); 0 / 0xffffffff stay. PC `+4` = the Xbox word with the u16 half swapped (u8 u8 u16) | offline |
| Proof | base game DTP pairs (same size, same internal relocations): 750 pairs, 4 718 leaves, `+0` = mapped id in all (4 655 changed, 62 identity), `+4` u8u8u16 in all, 0 against; the same rule on the 4 leaves of trees embedded in anim event lists (`tools/soundplex_wave_id_fix.py proof [--embedded]`) | offline |
| DLC data | the learned type-7 table gave the wave id word the DTP-id class or no class: in B281 215 wave ids in 22 DLC 2 DRMs are wrong (156 converted as DTP ids, 59 not mapped). `fix` rewrites only these words; `scan` then exit 0 (1 930 leaf words ok) | offline |
| Effect | those leaves play no sound (doppelganger, goo rooms, machines, bridges); not yet confirmed in game | hypothesis |
| Leaves inside other tables | a level unit or a moving object can hold sound trees in the middle of its table; each node there is {type, pointer, number of the own table, 0}. The tools above walk trees from `+0` or from an event list only. B289: 54 such leaves in eight DLC 2 DRMs hold the PC number of a data table: `dlc2_hall_ceremony_goo` (21), `dlc2_hall_goo_machine` (12), `dlc2_machine_room` (5), `dlc_yggdrasil_hall01` (4), `dlc_yggdrasil_hall02` (6), the three `dlc2_uo_treadmill_block_spawned` files (2 each). The Wave sections they mean stand in the same files (an energy hum). `tools/record_words_fix.py` (rule waves): 214 such leaves in the base game, 0 against | offline; that they are silent: hypothesis |
| Costume packs | the six files made from pack1, pack2 and pack20 (`dlc_costume_a`, `_h`, `_k`, `_l`, `_m`, `_p`): the converter leaves 2 986 of their 3 102 leaves (475 to 535 per file) with the Xbox number or the number of a data table, and turns `+4` as a u32, so the priority byte reads 0. 2 046 of them name another Wave of the file, 940 none of it. The tools above skipped them: a renumbered base DTP counted as the PC game's own section, but in these packs only 218 of about 1 570 are (`docs/COSTUMES.md`). Next to them stand other wrong words of the same trees (table numbers of the nodes 1, 7 and 8, the count of a List, the repeat byte of a Sequence, 18.3), and animation event words. `tools/base_twin_fix.py` compares every word with the base game's own pair of the same table: 841 065 words, 10 252 leaf words and 108 966 node words of the ten Lara files, 0 against | offline; that Lara sounds wrong or is silent in places: hypothesis |
| One table for all DRMs | the loaded Wave sections stand in one table indexed by number (manager `+8` + number x 0x18, 0x1400 entries, `0x584307`), entry `+0` = how many loaded DRMs have it. The loader (manager vtable `+4` = `0x5882c0`) counts an entry that is loaded already once more and skips the data; the release (`0x58e4a0`) counts down and frees the entry at 0. Two sounds with one number are therefore never both there: the one loaded first stays for both until all DRMs with this number are gone | offline (code) |
| Numbers used twice by pack11 | of 17 928 Wave sections of pack1, pack2, pack10 and pack11 with a number of the base game, 21 in 15 files have another content: `doppelganger_casual` 761 - 767 (PC 701 - 707, in the base game the seven shots of the pistols, `wp_handgun`) and number 10 in 14 DLC 2 files (in the base game a sound of `generalbank`, which is always loaded; the title update takes it out of `generalbank`, the PC file still has it). They get 5001 - 5008 with the 27 leaves that name them: `tools/wave_number_clash_fix.py` (`proof`, `scan`, `fix`), step B364_wavenumbers | offline (data) |
| What was heard | from Lara's Shadow to the base game or Beneath the Ashes without a restart: every shot of the pistols is a sound of the doppelganger, a restart cures it (issue #276 and a recording: 701 - 705 of `doppelganger_casual` are the five best matches of its 78 sounds of similar length, the real shots are not in it). Number 10: the DLC 2 rooms always get the sound of `generalbank`; how that sounds in play was not looked at | in game (the shots); offline (number 10). With the fix the shots are right after DLC 2 (in game, base game; to DLC 1 not reported) |

### 18.2 SoundPlex Sequence repeat word (`data+0xc`)

| Item | PC | Level |
|---|---|---|
| Reader | Sequence node (type 10) data {`+0` u32 count, `+4` / `+8` pointers, `+0xc` s8 repeat + 3 bytes}; the PC reads the BYTE `+0xc` (`0x5920b0` case 10, update `0x593720`), the Xbox the first byte of the big-endian word; repeat 0 = endless (details in `tools/soundplex_sequence_fix.py`) | offline (code) |
| Rule | the whole word `+0xc` raw (= the Xbox bytes). Base: 90 pairs, 172 nodes, 71 words raw only, 23 raw or u8u8u16, 78 uninformative, 0 against (`tools/soundplex_sequence_fix.py proof`) | offline |
| DLC data (B289) | `dlc1_uo_crushers` DTP 20247 `+0x18c` / `+0x3bc`: Xbox `06 00 01 00`, PC `06 00 00 01` (u8 u8 u16); the repeat byte the engine reads is 6 on both, only `+0xe` / `+0xf` differ (no known reader). DLC 2: 0 | offline |
| Visible? | not expected (the repeat byte is right); data parity, and the step's gate passes on the kit | offline |
### 18.3 SoundPlex node types

| Node | PC handler / layout | Level |
|---|---|---|
| Walker | `0x5920b0`, jump table `0x5923cc`, 14 types; node {u32 type, ptr data}. Null data on type 0 -> access violation at `0x592218`; a u16-swapped type word (e.g. 0xb0000) falls to the default and returns NULL without harm (seen in costume DTPs, `knight_thrall`, `adren_trap`) | offline (code) |
| 0 TimeIn | walker case `0x5921f9`: allocates 0x1c bytes, reads only the f32 at data `+0`, ctor `0x583bf0` | offline (code) |
| 1 Indirect | data -> DTP id of another tree | offline |
| 2 Wave (leaf) | `0x591220`, see 18.1. Group table `[0x8a80d8]` indexed by params `+0x14`; the bounds check `0x591281` only logs, so a raw group value is an access violation. `+4` u8 = FMOD priority (getDefaults / setDefaults with priority 255 - byte); a u32-swapped `+4` word turns the byte into 0 and `+6` non-zero, which runs an extra channel-mode branch | offline (code) |
| 4 Assign | `0x590970`, 0x48 bytes: `+0` child, `+4` .. `+0x3c` s32 / f32, `+0x40` s32 sound group (0 / -1 = inherit), `+0x44` {u8 max instances, u8 counter, u16} | offline (code) |
| 5 Envelope | `0x590ce0`: data {`+0` child, `+4` u32 track count, `+8` -> track pointers, `+0xc` ptr}; allocates 16 x count (a raw count gave a 256 MB out-of-memory). Track {u16 parameter index, u16, ptr curve}; curve {s32 loop / hold start, s32 loop / hold end (-1 = none), u32 point count, points of 12 bytes {f32, f32 value, flags}}; flag bit 1 -> curve `+0` = point index, bit 2 -> curve `+4` | offline (code) |
| 8 | data word is an id (surface variant) | offline |
| 9 Modulation (name not confirmed) | walker case `0x592335` -> ctor `0x590f30`, update `0x592640`: data {`+0` child, `+4` byte bit 0, `+5` u8 record count, `+8` -> records of 0x1c bytes}; record {`+0` u16 selector (low byte 0xff = random `+0xc` .. `+0x10`; low nibble = input parameter; bits 8 - 11 = output slot; `& 0xf00 == 0x100` = add, else multiply; bits 12 - 13 mode), `+2` byte bit 0 = record off, `+4` .. `+0x10` f32, `+0x14` u32, `+0x18` ptr}. Xbox -> PC: data `+4` s32, record `+0` u16 swap (the type 9 rule of 2.2), `+0x14` s32 | offline (code, base pairs) |
| 10 Sequence | ctor `0x58e070` (vtable `0x85127c`), update `0x593720`; data {u32 count, children, ptr, s8 repeat + 3 bytes}: repeat 0 = play the children for ever (18.2) | offline (code) |
| 12 DSP | {child, u16 DSP kind, u16 0, params, 0}; chain `0x59219f` -> `0x58def0` -> `0x58dad0` -> `0x587620` (kinds 1 .. 11, table `0x5876fc`) -> FMOD createDSPByType; kind 7 -> FMOD type 5 = highpass (params `0x582ec0`: cutoff 2200 Hz, resonance 1.3334); an out-of-range kind gives no DSP and no crash. The DSP kind is a u16: `dlc_caverns_hall` DTP 23469 `+0x74` kept raw (0x0700) in the fork's own conversion gave no highpass | offline (code) |
| Envelope flags (DLC 2) | `player_tru_dlc2_extension.drm` (shadow power loop sound): the envelope flags word must be the u16 pair (Xbox `00 03 00 00` -> PC `03 00 00 00`); u32-swapped there is no hold point | offline |

### 18.4 Emitters and object sound slots

| Item | PC | TU | Level |
|---|---|---|---|
| Anim event kind 0 | `0x5b99c0`: payload byte 0 = 0 -> emitter through `0x5935d0` (sound manager `[0x8a8100]`); the emitter joins the instance sound list `[inst+0x248]` only if payload byte 1 bit 0 is set, otherwise the handle is freed at once (a looping tree then never ends). Byte 0 = 1 -> `0x5953e0` (sound by section id; lookup `0x54df80` = `[0xc36f28 + id x 4]`) | `0x8226d900` with one more argument | offline (code) |
| Sound by section id | `0x594fb0` / `0x594ff0` (AI attack sound) / `0x595050` pass the lookup result unchecked to `0x594ea0`, which uses it only as a hash key and as the data of the emitter `0x5935d0`; `0x5935d0` tests the data for 0. So "not found" (0) is safe on these paths; an id >= 0x8000 reads beyond the lookup table and faults | | offline (code + crash dump) |
| Emitter | 0xb0 bytes, ctor `0x590860` (vtable `0x851240`, `+0x14` params block); `0x5935d0` sets `+0xc` = the SoundPlex section id and starts the walker `0x5920b0(data, &emitter+0x14, &emitter+0x50, emitter)` | | offline (code) |
| Voice -> emitter | the wave node ctor `0x591220` keeps its 4th argument (the emitter) at node `+0x10` and plays the voice itself (`call 0x58bfc0` VoicePool::Play at `0x591351`, one stack argument = wave table entry `+4`, the sample object); before Play the node's params are replaced by a new 0x90-byte params object (ctor `0x5906e0`, the node's params kept at `+0x74`). Wave table: manager vtable `+0x64` = `0x584300`, entry = manager `+8` + id x 0x18, entry `+0` != 0 = loaded | | offline (code) |
| Owning object | the instance whose sound list `[inst+0x248]` (`+0xc` slot table of 0xc bytes, slot = handle, `[handle]` = emitter; `+0x10` dynamic list, end node `[0xcd3bb8]`) holds the emitter; an emitter in no list was released at once by its starter | | offline (code) |
| Anim event kind 2 | `0x5b9fd8` -> `0x5b69c0` (type table `0x5b6b30`) -> slot object `0x593d50`(slot, mode, p3, p4); instance sound object `0x58d6a0`: count `[obj+0xa8]`, table `[obj+0xac]` (8 bytes per slot) | `0x8226de00` with a 5th argument | offline (code) |
| The TU's extra argument | kind 0 (arg 8) and kind 2 (arg 5): a segment (bone) remap only: when set and no matrix is given, the payload segment goes through `0x821cc2c8`(model, seg) - a table at model `+0x4c` of 3-byte entries {u8 a, u8 b, u8 n} swaps the bone ranges [a, a+n) and [b, b+n) (left / right pairs). The PC passes the segment unchanged: the emitter starts at / follows the other side's bone; volume, group and wave are the same | (TU) | offline (code) |
| Embedded trees | the root of an anim event-list tree is the target of a kind-0 record's payload `+4` (internal relocation) with payload byte 0 = 0. Base Xbox: 2 398 event lists, 1 624 with sound roots (15 061 kind-0 sound records, 14 899 point at an Assign); their trees reach waves almost only through Indirect nodes, only 4 Wave leaves sit in an embedded tree (`tools/soundplex_wave_id_fix.py proof --embedded`) | | offline (data) |
| Doppelganger anim sounds | the DLC 2 player's anim-event trees are not quieter than Lara's: tree volume (product of the Assign volumes) and first group of the started trees in the same ranges as `lara_casual` / `lara_jungle_a` (4 213 starts traced in game) | | offline (data) + in game (trace) |

### 18.5 `.mul` streams: the game's own IMA decoder

| Item | PC | Level |
|---|---|---|
| Container | header word 3 = channel count = Xbox stream count (1, 2, 4 or 6); every audio block (block type 0) holds the channels one after another, each as 36-byte IMA blocks of 64 samples; PC channel k = Xbox stream k (32 base music pairs, Xbox layers against PC `bigfile.000`: correlation 0.99 - 1.00, no reordering) | offline (base pairs) |
| Decoder | `.mul` streams (cinstream, voice, event, music) are decoded by tru.exe's own MMX IMA decoder `0x5957a0` (tables built once at `0x595670`), not by FMOD; FMOD's IMA decoder is used for the Wave sections (type 6) only | offline (code) |
| Nibble order | block = int16 header sample + step index byte; samples 1 .. 63 come from nibbles 1 .. 63, **nibble 0 is ignored** ("game order"). FMOD and the Wave sections take sample 1 from nibble 0 ("FSB order"). Base tracks `l2_cliffclimb_mus_01` / `_02` against their Xbox source: 38.7 / 45.4 dB decoded in game order, 24.6 / 26.0 dB in FSB order | offline (base pairs) |
| Step cap | the step table `0x8a9588` is capped at `0x1fff` = 8191 when it is built: indices 75 .. 88 all decode with 8191 (largest change per sample 15 358 instead of 32 767 x 15 / 8) | offline (code) |
| Arithmetic | diff = `pmulhw(+-2048 * (2n + 1), 4 * step)` = floor(+-(2n + 1) * step / 8) (multiplier table `0xcd3fd0`); four samples per MMX step with saturating sums: o0 = sat(prev + d0), o1 = sat(o0 + d1), o2 = sat(o0 + sat(d1 + d2)), o3 = sat(o1 + sat(d2 + d3)). Model: `tools/mul_audio_nch.py` `decode_game` | offline (code) |
| An encoder that ignores the cap | it chooses steps above 8191, the game adds smaller changes, the decoded wave drifts away in loud high-frequency parts (sibilants) and jumps back at the next block header (every 64 samples): a click | offline; in game: clicks heard in the DLC 1 intro cutscene |
| Encoder | `tools/mul_audio_nch.py` `encode_game`: beam search per block on the exact decoder model (all 89 start indices, 128 paths for samples 1 .. 7, then 16), per block the better of that and the standard encode under the same model; its internal model equals `decode_game` sample for sample (`--selftest`). Blocks are independent apart from the standard encoder's one-block warm-up, so ranges of blocks run in parallel processes with the same bytes | offline |

### 18.6 Language tracks of the `.mul` streams

| Item | PC | Level |
|---|---|---|
| Records | the Xbox packages keep every localised `.mul` once per speech language: spec `ffffffe1` (English; also every language bit from 5 up), `ffffe002` French, `ffffe004` German, `ffffe008` Italian, `ffffe010` Spanish. DLC: pack10 the cinematics `pdlc1_010_intro`, `pdlc1_030_finale` and the five radio lines `vo/dlc1/{lara,zip}`, pack11 the cinematics `pdlc2_020_ghoul`, `030_pod`, `040_podon`, `045_finale`, `050_crush` and the four doppelganger lines `vo/dlc2/doppelganger/i_dg_pdlc2_{cere_02,mach_02,mach_07,mach_08}`: 16 streams x 5 = 80 records; `pdlc2_000_fight` has only the neutral record `ffffffff`. No package has a speech record for another language | offline (data) |
| What differs | the speech, and in the cinematics the subtitle tails of the cine blocks: `pdlc2_020_ghoul` and `pdlc2_045_finale` have another PC container per language (other sizes), the other five cinematics the same container in all five languages | offline (data) |
| File name | the game sets the specialisation mask `1 << language` (`SetLanguage` `0x49a900`); the ModLoader asks for `<path>_%03d` with `mask & 0x7fffffff`, then for the plain path. Suffix 001 EN, 002 FR, 004 DE, 008 IT, 016 ES; Dutch (language 11) asks for `_2048`, finds nothing and plays the plain English file, as on the Xbox; `_032` is language 5 (Japanese), not Dutch. Same rule for the texts: `local/locals.bin_2048` is Dutch; as `_032` (up to B362) a Dutch game never read it and showed "DLC Missie 1 / Unavailable" (step B363_dutchtexts) | offline (code); Dutch texts in game |
| Without them | a build tree or kit with only `<name>.mul` (from the English record) plays these cutscenes and lines in English on every game language; with them the DLC 1 intro speaks German on a German game | offline (rule); in game: German intro with the files (fork build) |
| Cinematic ids | `mul_convert.convert` maps the unit id of the cinematic header (type-110 space): for the 35 language records only 88 -> 89, 103 -> 104, 105 -> 106 change (`dlc_generic.DlcIds`, 59 lookups, the same in every language); `tools/lang_variants_build.py` carries these three, a player has no learned id map | offline |
| Build | `tools/lang_variants_build.py`: per record `mul_convert.convert` (cinematic) or `music_convert.convert_mul` (voice), then the encoder of 18.5; gate against `docs/data/lang_variants_md5.tsv` (md5; else container md5 with the IMA data zeroed + SNR per channel under the game decoder model, because the IMA bytes follow ffmpeg's XMA decoder) | offline |

### 18.7 Music control files (`music\<name>\<name>.mus`, `.sam`)

| Item | PC | Level |
|---|---|---|
| Header | 16 words, `Mus!` as text in both byte orders: `[1]` song offset - 8, `[2]` offset of the preset table, `[4]` version (5 on the Xbox, 0 on the PC), `[6]` songs (1), `[7]` tracks, `[8]` 120, `[9]` track records, `[10]` / `[11]` number / offset of the marks, `[12]` samples (4), `[13]` programs (52), `[14]` presets (50). Offsets of the songs and programs from `0x40`, of the presets at `[2]`, then the sample records | offline (25 DLC files, one PC base track) |
| Records | sample 0x34 B: name[20], offset, 0, size, loop, rate, key, loops, 0 (the `.sam` it describes). Program: name[20], number of splits, 0x68 B per split with four single bytes at `+0x40`. Preset: name[20], bank, number, number of layers, 12 B per layer {s32, four single bytes, u32 program}. The four bytes read as key and velocity range (0, 127, 0, 127). Behind the end of a name stand left-overs of the authoring tool, the same on both platforms | offline; meaning of the four bytes: guess from the values |
| Song | `QSMa` as text, u32 600000 (tempo), u16 480, u16, u16, u16, u32, 4 bytes kept, the path of the source file (the PC files name another drive) and the events as bytes; then 32-bit marks into the events and one record of 0x58 B per track, 32-bit numbers, `+0x10` = samples of the track | offline |
| Byte order | everything else is one 32-bit number per word: the layout gives all 25 DLC files byte for byte as built before (`tools/mus_convert.py`), no table of word classes as in `tools/music_convert.py` is needed. Not from the Xbox file: version, sample records and drive letter (any base game track of the PC has them), track length = the `.mul` total rounded to 256 | offline |
| `.sam` | four test samples (sine tones, a brass sound), the same in every track: the DLC tracks have the Xbox base game's file, the port takes the PC one of `l3_chapel_mus_01` | offline |

### 18.8 Sound start and a sound system that does not start (stages 2, 17 and 60)

FMOD Ex is linked into `tru.exe`; the game calls it at 204 places through 79 wrappers, `0x7b904a` .. `0x7b9ff3`. A wrapper with
a system or channel handle looks the handle up (`0x7bac01`, `0x7c7e5a`). A DSP or group handle is only compared with 0
(`0x7c4cd3`, `0x7c4757`), so a handle that was never written crashes.

| Item | PC | Level |
|---|---|---|
| Sound start | `0x586db0`, from `0x5904f0` in the game start `0x5def70`: System_Create -> `[0xcc9f80]`, getNumDrivers; no device -> setOutput(2) = NoSound (`0x586ea1`); init(512 channels, `0x200080`) at `0x586f72`. Only the result 0x38 is looked at: stereo and once more (`0x586f9c`). Every other error is ignored | offline (code) |
| Output | auto (`0x7e7387`): type 9 when the audio devices of Windows 7 and newer answer, else 6 = DirectSound | offline (code) |
| init `0x7c13c6` fails while the output is opened | returns at once. System +0xc = 0, no master group, the output object (+0x4d0) stays. Crashes `0x7b92fb` (guard: stage 2) and `0x7c4984` (guard: stage 17). With both guards nothing else crashes | two dumps of October 2026 for the addresses; emulated |
| init fails later (the output does not start: `0x7c18b7`, for type 9 `IAudioClient::Start` at `0x7fc6d8`, error 0x39; or no mixer thread) | cleans up with `0x7c1360` -> `0x7c0f18`, and +0x4d0 = 0. Then `0x7bdfe0` (createChannelGroup of a group named "music" writes +0x34 of the output object; the game makes this group at every start, `0x5df0ec` -> `0x593530` -> `0x591ef0` -> `0x592072`) and `0x7c4be4` (release of any group) crash | emulated; no dump |
| After a failed init | createSound answers 0x4d, the game then drops the sound (`0x586a20`) or keeps an empty one (`0x586b90`); playSound fails and is checked (`0x58c00c`); System::update returns 0x4d | offline (code), emulated |
| Fix | exe chain stage 60 `startguard` (`ours.startguard`, B356 provisional): an error of init -> NoSound and init again, so the game runs on without sound; and a test for the missing output object at the two addresses. Gates `check_startguard.py` 45 / 45, `emu_startguard.py` 39 / 39 | offline, in game (next row) |
| In game (Proton, 2026-12-26) | stage 57 with an output that always counts as not started (6 bytes at `0x7c18bd`): crash at `0x7bdfe0` after 5 s, before the main menu. The stage 60 exe with the same 6 bytes: main menu, then three levels (DLC 2, DLC 1, base game) without any sound (-91 dB); without the 6 bytes: the main menu and the same levels with sound (-14.7 to -18.8 dB). The bytes of `startguard` in the exe `276ff49e` (with one more proposed stage, `notify`): the same, main menu twice, three levels at -91.0 dB with the 6 bytes and -15.0 to -17.6 dB without. No access error in `tru.exe`. Stage 57 without a sound server: main menu, no crash | in game |
| Sound of the movies | does not go through FMOD: `BinkOpenDirectSound`. So the movie of the main menu can still be heard when FMOD runs with NoSound | in game (loudness), offline (code) |
| Not protected | FMOD without memory for its system object (41 608 bytes of a 37 MB pool): crash at `0x7b92d2`, the handle of the first DSP is never written; no memory for its connection pool during init: `0x7c3535` | emulated; not expected at a start |

## 19. Costumes

### 19.1 Doppelganger costume `dlc_doppel_costume_a`

The build no longer has this outfit since B321_nodoppel (`docs/COSTUMES.md`, "Not part of a port"): no Xbox package has
its DRM, so the Xbox never offers it. The rows describe the clone in the builds before; the steps B283..B316 still
write it, and step B321 takes it out.

| Item | PC | Level |
|---|---|---|
| Source | no Xbox DRM exists (pack20 lists the object, merged id 1031); the B270 file is the converted `doppelganger_casual.drm` with one recipe change: the object section (type 11) gets id 1031 instead of 857, and so does the object's own id word at data `+0x14`; header, dependency names, section list, flags / version / spec / relocations unchanged | offline |
| Audio | built before `wave_swap.py`, the clone keeps the 630 silence stubs of its source (B281: 1 784 silent wave sections in 5 DRMs - `doppelganger_casual` 630, `lara_doppelganger` 489, `player_tru_dlc2_extension` 1, `wp_dlc_handgun` 34, the clone 630). `wave_swap.py` fixes the first four (it finds no Xbox source for the clone); `tools/doppel_costume_clone.py build` after the swap gives 0 silent sections in all five | offline |
| Controls | the clone carries the DLC 2 player's state chart (DTP 20212). Two input transitions there use action 0 (the left-stick axes), dormant in DLC 2 but live in a DLC 1 unit: with the costume in DLC 1 the left stick fired the grapple. The tool sets these two action words to the values of the same transitions in the base player chart (`lara.drm` DTP 850): grapple held 0 -> 46, slot-4 item pressed 0 -> 62; `doppelganger_casual` itself is not touched | offline (the fault was seen in game; the fix is not yet seen in game) |

## 20. Player

### 20.1 GlobalInfo player object list (generalbank DTP 2)

| Item | PC | Level |
|---|---|---|
| List | GlobalInfo `[0xe7ee50]` = generalbank DTP 2 `+0xf0`; GlobalInfo `+4` -> {u16 count, u16 pad, `+4` pointer -> u16 object ids} = the player / costume objects | offline |
| Readers | `0x5c1820` requests a unit's intro objects and `0x5c1900` dumps them on unit unload (`STREAM_DumpObject` `0x5c16d0`), both except the ids in the list; `0x5d4166` rewrites intro records whose object is in the list to the current costume `[0xe7f1c8]`; `0x583441` index of the current costume, `0x6f0acd` next costume of the cycle, `0x5de62d` level init (intro flag 0x80 except for list ids) | offline |
| TU data | `TitleUpdate.000` generalbank: 29 ids = the 28 retail ids (objects 8..35) + 857 `doppelganger_casual` (the DLC 2 player), appended; retail, PC 1.1 and B281: the 28 | offline |
| Effect without 857 | the unit unload dumps the DLC 2 player object with the unit's intro objects; on a reload the player spawn returns 0 and the camera faults at `0x5ff851` (seen in game on our build before the fix; no crash on reload with it) | in game |
| Fix (data) | `tools/generalbank_tu_data_fix.py` rule `playerlist`: a new id block (PC ids + TU-only ids) at the end of DTP 2, the list pointer `+4` retargeted, count 29; the old block stays as unused bytes. Base proof: TU = retail + [857], PC base list = retail. B281: 1 id | offline |
| Exe alternative (upstream chain stage `keep`) | the call to `0x5c1760` at `0x5de3b5` (level init) goes to `0x1241600`: when `[0xe7f1c8]` is not 0 and not in the list (count <= 62), the list is copied to `0x1241e00`, the GlobalInfo list pointer is set to the copy and the id appended; when the id is already in the list nothing is written. With the data fix and costume 857 the stub finds 857 and changes nothing; it still appends a costume outside the TU list (for example 1031) | offline (disassembly of the B270 exe) |

### 20.2 HUD weapon icon, weapon kind 5 (golden shotgun)

| Item | PC | Level |
|---|---|---|
| Function | `0x77bd80` (TU `0x8247dbc0`, retail `0x82478168`): the name of the weapon in Lara's hand for the HUD (`uigamedata`); the HUD shows no text, the name picks the weapon icon. Choice byte player state `+0x50d`: 0 = `wp_handgun`, 2 = `wp_thorhammer`, 1 = the weapon in slot 1, named by its kind (byte `+4` of the weapon data, query `0x36`) | offline |
| Kinds | 0 `wp_uzi`, 1 `wp_shotgun`, 2 `wp_assault_rifle`, 3 `wp_tranq`, 4 `wp_speargun`; the TU adds 5 `wp_dlc_gold_shotgun` (TU `cmplwi 5`, sixth case `0x8247dd10`, the only code reference of that name in the TU image). PC 1.1 and retail compare with 4; kind 5 takes the default branch `0x77bf35` = `wp_handgun` | offline |
| Ammunition | the golden shotgun uses ammunition kind 1 (the shotgun's); the ammunition functions behind `larabase` 11 / 12 (`0x777950` / `0x777a10`) take kinds 0..5 and need no change | offline |
| Search | TU against retail: of the call sites of query `0x36` (TU 65, retail 68) three read byte `+4` right after it and only this one tests a kind limit; compares with 5 after that byte and changed constants 4 -> 5 / 5 -> 6 add no other weapon-kind place. Tables indexed by the kind without a compare are not ruled out | offline |
| Fix | exe entry `ours.tu77bd80` (`docs/EXE_PATCHES.md`): compare 5, sixth table entry in the int3 padding, case + name in the `.text` zero tail | in game 2026-12-07 (fork, DLC 1): golden shotgun, pistols and shotgun each show their own icon |

### 20.3 Player tailoring reset at a DLC start from the main menu (generalbank script 104)

| Item | Xbox / PC | Level |
|---|---|---|
| Tailoring | five player adjustment values (EnemyHP, AmmoAdj, PlayerHP, SavingGrabAdj, a fifth value), each 0..2, 1 = Medium; game data PC `[0xc59264]` +0x3ef98 / 9c / a4 / a8 / ac (TU `[0x829be4a8]` +0x3efa0 / a4 / ac / b0 / b4); setters = natives f6..f10 of the native script `uiexperienceadjustmentmenu` (TU 8:120, PC 8:108; PC exe `0x6e75a0` / `0x6e75e0` / `0x6e7620` / `0x6e7660` / `0x6e76a0`, registered by `0x7aede0`) | offline |
| TU | mission screen script 134 function 9, branch "no game in progress" (main menu -> DLC -> level -> yes), `+0x2500..+0x2578` between the internal call (op68) and the level test (op0e): `op05 'Resetting player tailoring to Medium difficulty.'; op04 1; op66 (8,228) f7` (corebase print), then five times `op03 1; op0f 692; op65 (8,120) f6..f10`. The TU's dialog accept case 8 (pause menu -> DLC) does the same in code (`0x8247f2e8..0x8247f3a0`) | offline |
| Retail / PC | retail Xbox script 134 and PC script 104 f9 have no such calls: a lowered step survives a DLC start from the menu; EnemyHP picks float +0 / +4 / +8 of an enemy's health record (`0x6e77b0`), so on Easy the DLC 2 thralls have half their hit points (tutorial thrall 250 instead of 500) | offline / fork logs |
| PC anchor | PC script 104 f9: `op68` at `+0x23b4`, line marker `op00 0xfc` at `+0x23bc`, level test `op0e` at `+0x23c0` (PC patch base and B281 kit: the same f9, 57 members, 16 dependencies) | offline |
| Fix | rule `tailoring` of `tools/generalbank_tu_data_fix.py`: the marker becomes `op63` to a block appended to script 104 (the marker, the 18 TU instructions translated, `op63` back to `+0x23c0`); call targets mapped by native name (8:228 -> 8:230 corebase f7, 8:120 -> 8:108 f6..f10, same function offsets); TU member 692 (type 8:120, name 2692) -> new PC member 680 (type 8:108, name 2972, entry copied from PC 8:121 m18, which pairs with TU 8:109 m18); dependency 108 added; instance size 680 -> 684; f9 stackSize 11 -> 12; members / dependencies re-homed, root pointers +0x2c / +0x48. B281: script 104 +1396 bytes, every other section unchanged | offline; the same block in game on the fork's tree 2026-12-10 (all five fields 1 after main menu -> DLC 2) |

### 20.3.1 Camera settings of the doppelganger (generalbank DTP 21237 / 21238 / 22194)

| Item | Xbox / PC | Level |
|---|---|---|
| TU choice | the gameplay cameras take their settings from their own id, else GlobalInfo `+0x144` / `+0x148`, but `+0x14c` / `+0x150` (DTP 21237 / 21238) while the doppelganger flag `[[tracker]+0x1244]` is set (TU `0x822bc198`, 38 calls / `0x822c61d8`, 10 calls). The TU GlobalInfo (DTP 2 `+0xf0`) holds the ids 21, 22, **21237, 21238**, 23, ...; retail Xbox and PC hold 21, 22, 23, ... (PC: 20, 21, 22, ...) - the TU inserted two words, so the PC GlobalInfo cannot take them (every later field would move) | offline (code, data) |
| Records | 21237 (5592 B) = retail DTP 21 (= PC DTP 20) except the recenter delay / ramp (`S+0xb4` / `+0xb8`: 0.25 s / 5.0 s instead of 5.0 / 2.0) and the per-mode tables (S = section + 0x10; table A S+0x134 / +0x138: 35 entries instead of 25, new entries for modes 0, 32..34, 58..63; table B S+0x13c / +0x140: key 22 for 60..63); 21238 (4992 B) = the combat camera twin of DTP 22 / PC 21; 22194 (9312 B) = 86 position / curve records of 0x6c bytes (u16 pair, 7 floats, a 64-byte u8 LUT, pointer, u8) that both reference by id (sets [76] / [77] for 60..63) | offline (data) |
| Where | only in the TU generalbank: not in the retail Xbox or PC generalbank, not in a DLC pack, not in the B281 tree; no PC file uses the three ids | offline (section lists) |
| Fix | rule `camera` of `tools/generalbank_tu_data_fix.py` (only with `--rules camera`; build step B319_camdtp): the three sections converted and appended (TU order); 21237 / 21238: word alignment with the retail twin, an aligned word takes the PC twin's bytes (978 / 1117 words), single-byte words keep their bytes (3), the rest u32 (366 / 71), id references 31 / 21 / 22 -> 30 / 20 / 21 (51 / 60); 22194: per record u16 pair, LUT bytes kept (86 monotone tables), u8 at +0x68, the rest u32. B281: 3 sections appended, every other section byte-equal. The exe reads them only with chain stage 52 `veincam` (the fallback choice and mode 61 on the veins) | in game (Steam, stage 52 exe + camera DTPs); byte-equal to the fork's installed generalbank (played since 2026-11-11, the records read by the fork's run-time choice 2026-12-06) |
### 20.4 Climbing: the title update's three published fixes (stage 46 `climb`)

The TU's published fix list (Eidos, March 2009) names "Lara getting stuck on ledge corners", "improved jump targeting
for pillar jumps" and "ledge detection"; the three blocks below are where the TU code differs from retail there (that
these blocks are exactly the listed fixes is inferred). None of them has a DLC test: they act in the whole game.

| Item | PC = retail | TU | Level |
|---|---|---|---|
| Ledge corner | ledge function `0x74e5a0` (retail `0x8242bc30`); player tracker `[0xfadb58]` +0xc94 / +0xc98 box / t, +0xeac / +0xeb0 partner box / t; after the partner tests `0x74e7c6..0x74e80e` the segment fetch `0x5c3aa0`; look-ahead direction `0x787ef0` called at `0x74eaed` (result == 4 at `0x74eafe`; side effects: `0x783f50` stores the node in [arg+0x520], `0x784b30` counts the access) | `0x8242ecd8`, block `0x8242eeac..0x8242ef40`: dir = look-ahead (once, `0x8242eebc`, reused at `0x8242f094`); partner box == box and floorf(partner t) == floorf(t) -> t = floorf(t) - 0.001 (dir 4, `[0x82053608]`) or + 1.01 (`[0x8207ddf8]`) | offline (exe); plugin form in game |
| Jump targets on vertical segments | ParabolaVsSegment `0x6f9940` (retail `0x823f43d8`), general case `0x6fa83f` (vertical segment and a jump with horizontal speed): t = -(v . p) / k, then max(t, 0), min(t, tMax) and 1 target at the segment point; frame S: [S+18h] t, [S+48h] tOut, [S+4Ch] ptOut, [S+50h] velocity, [S+80h] origin, [S+0A0h] k, [S+0F0h] gravity; parabola +0x24 tMax; closest point on a segment `0x46ab60`; ParabolaVsPoint `0x6f96c0` | `0x823f6b08` +0x96c: t = \|t\|, fsel min tMax, fsel max 0, the segment point closest to parabola(t), then ParabolaVsPoint(tOut, ptOut, parabola, point, 1) -> 0..2 targets | offline (exe); plugin form in game |
| Edge probe | PhysicsCheckEdgesAndWalls `0x5d7fa0` (retail `0x82298780`): with tuning `[0xfad764]` +0x628 bit 0x4000 the probe fan starts at i = -1 and the stick direction [S+0ECh] is merged into the fan (`0x5d8596..0x5d865c`), even with the stick at rest; best score [S+13Ch] starts at 0.0 (`0x5d80dc`), a candidate wins only when score > best (`0x5d975c` `test ah, 5 / jp`) | `0x82294f90`: i = -1 only when the stick magnitude `[[0xfadfb0]+0xb0]+0x18` > 0.1 (+0x4cc..+0x4dc), probed as its own angle, skipped when ((first - step - stick) / 2pi - floor) x 2pi < 0.1 (+0x5a4..+0x5f8); best starts at -1.0 (+0xc0) and wins unless score < best (+0x14bc `blt`: the later of equal edges) | offline (exe); plugin form in game |
| Fix | exe chain stage 46 `climb` (`ours.climb`, on stage 45 `melee`): own section `.tuclb` (VA `0x1244000`, mask `0x1244000` default 0x0f, marker `CLB1`, code `0x1244100`, 1007 B; counters of nudges / jump-target TU cases / stick probes at `0x1244014` / `0x1244018` / `0x124401c`); bit0 ledge corner (`0x74e814` 8 B + call `0x74eaed`), bit1 jump targets (`0x6fa855` 16 B), bit2 stick probe (`0x5d84ad` / `0x5d8596`), bit3 best edge (`0x5d84ad` / `0x5d975c`); a clear bit = the PC code; gates `check_climb.py` 25 / 25, `emu_climb.py` 165 / 165 | offline (exe) |
| In game | the fork's run-time plugin with the same three parts (loaded since 2026-11-13): first vertical-segment case and stick probe 2026-11-13, first ledge-corner nudge 2026-11-19 (partner t 1.0, t 1.0623 -> 0.999, look-ahead 4); what each looks like on screen is not recorded | plugin log |

## 21. Input

### 21.1 Input action map (generalbank PC DTP 47 / Xbox DTP 48)

| Item | PC | Level |
|---|---|---|
| Layout | {u32 binding count, u32 -> bindings, u32 source count, u32 -> sources}; binding = 4 bytes {action, set, source A, source B (0xff none)}; source = 0x18 bytes {u8, u8, u16 code, 5 x u32}. PC DTP 47: 167 bindings, 63 sources (PC-authored); Xbox DTP 48: 34 sources | offline |
| Readers | Lara's chart conditions 150 / 151 / 152 / 153 test bit 4 / not 4 / 0x10 / 0x20 of input action record `<value>` (`0x760b50` / `0x760bc0` / `0x760c40` / `0x760cb0`, the same code on the TU) | offline |
| TU data | TU DTP 48 = retail (139) + 6 bindings in set 17 (Lara): 141 <- source 32, 142 <- 3, 143 <- 2, 145 <- 33, 146 <- 2, 147 <- 3. The PC has none of them; the 4 sources have the TU descriptor on the PC and are the sources the PC binds to set 1 actions 22 / 12 / 11 / 21 | offline |
| Effect without them | records 142 / 143 / 147 (the DLC 2 chart's attack requests) and 141 / 145 (shadow power buttons) never see the pad | in game (our build: the states they lead to ran after the fix) |
| Fix (data) | rule `inputmap`: the TU-only bindings (TU minus retail, TU order) appended after the PC's last binding, sources moved up, pointer `+0xc` and count follow. B281: 6 bindings | offline |
| Exe alternative (upstream chain stage `loge`) | hook at `0x7820e0` (chart condition check): in doppelganger mode the state bits of set 1 actions 22 / 12 / 11 / 21 are copied into 141..147 (table `0x1240f60`), 141 also from the Shift key. With the data fix these records already read the same sources, in every mode as on the TU | offline (code read) / hypothesis (same bits) |

### 21.2 Shadow power button: pad and keyboard (stage 47 `padshadow`)

| Item | Xbox TU / PC | Level |
|---|---|---|
| TU test | S_Update `0x823d7a10`, `0x823d7b6c..0x823d7b98`: controller-0 record table `[[[0x8286dd90]+0x18]]` (stride 0x30), record 141 (+0x1a70) bit 4 held, else record 145 (+0x1b30) bit 4 held -> power on; no focus, input-enabled or null test | offline (TU code) |
| TU binding | generalbank DTP 48, set 17: 141 <- source 32, 145 <- source 33; sources 32 / 33 = pad codes 7 / 6; pad decoder tables PC `0x844e40` / `0x844e78` = TU `0x82056b88` / `0x82056bc0`: XInput 0x0200 RIGHT_SHOULDER -> 7, 0x0100 LEFT_SHOULDER -> 6. So the TU power = RB or LB held (`work/ws/stage_padshadow/inputmap_evidence.py`) | offline (data, code) |
| PC records | the same sources (same descriptors) feed only the set-1 actions 22 (RB) / 21 (LB) of PC DTP 47 = records 22 (+0x420) / 21 (+0x3f0) of `[[[0xa02b68]+0x18]]`; no keyboard source on them | offline (data) |
| PC pad read | `0x484b70` calls XInputGetState (`[0xa02b8c]`, resolved at `0x4824f0`) per pad with no focus test; GetForegroundWindow is not imported, only the shadow module's `sh_held` resolves it | offline (code) |
| Port before | shadow_update (stage s2, `.tuext`) asks `sh_held` `0x123dc2d`: `[0x8ab4e6]` (input enabled, Xbox `0x8275422a`) != 0, own process window in front, GetAsyncKeyState(VK_SHIFT) bit 15; nothing reads the pad | offline (code) |
| Fix | stage 47 `padshadow` (`ours.padshadow`): call `0x123df5c` -> `ps_held` `.tufin` `0x1242f80` (67 B) = `sh_held` OR (`[0x8ab4e6]` != 0, three non-null levels, record 22 or 21 bit 4); the focus test stays on the Shift path only; gates `check_padshadow.py` 25 / 25, `emu_padshadow.py` 25 / 25 | offline (exe); the fork plays the same logic on the chain (review of #47) |

### 21.3 Colour of the shadow meter (stage 59 `shadowbar`)

| Item | Xbox TU / PC | Level |
|---|---|---|
| Who colours it | TU generalbank script 38 (PC script 37) function 15 `DisplayHUDGroup` through `uimeter` f25 (red, green, blue, alpha). `larabase` f36 (byte tracker `+0x1244`) decides between the old rule and the block for the shadow meter. The PC script has only the old rule: white, or 1 / fill / 0 | offline (script code) |
| TU rule | 1. f72 no -> 1 / 0 / 0 = red. 2. else f71 yes -> 1 / 1 + p / 1 + p = white. 3. else 1 / (fill + 0.4 + p, kept in 0 .. 1) / 0 = orange to yellow. The colour goes to the meter (member 504) and, while `dlc2data` f0 says yes, to a second element (member 16) | the colours in game 2026-12-25, the rest offline (script code) |
| Pulse | p is member 2624, moved by function 37: while f73 > 0 it runs between 0 and -0.7 and back, else it is 0. So the meter pulses **during the refill delay**, not because it is above 75 % | offline (script code) |
| f71 strike ready | TU `0x824aa0a0`: meter flag 8 and value > tuning `+0x70` x 0.01 x tuning `+0x10` = 750. Flag 8 comes at 300 while the meter fills and goes below 300 | offline (TU code) |
| f72 can start | TU `0x824aa120` -> CanActivate `0x823d8120`: flag 0x200 (the meter was empty) and value <= tuning `+0x28` = 150 -> no; else the flag is cleared, yes. The power itself asks the same function before it starts | offline (TU code) |
| f73 delay left | TU `0x824aa150`: meter `+0x10`, never below 0.0. A move that costs power sets it to tuning `+0x24` = 6 s; the meter fills with 75 per second then instead of 200 | offline (TU code) |
| f70 | TU `0x824aa060` sets the delay to 6 s; no script calls it | offline (TU code, scripts of generalbank) |
| Meter object | TU tracker `+0x508`, made with the tracker with flags 0 (`0x82409c9c`). Exe chain: S' `0x123d710` in `.tuext`, made in the first shadow_update of a new tracker; tuning `0x123d790` | offline (code) |
| Port before | stage 7 binds f70 .. f73 (`0x7b5d23` -> `0x83dc80`) to placeholders `0x83dcd0` / `0x83dce0` / `0x83dcf0` / `0x83dd00`: nothing / 0 / 0 / 0.0. With the TU script the meter would be red in every picture | in game 2026-12-25 (mask cell 0: red with a nearly full meter) |
| Fix | stage 59 `shadowbar` (`ours.shadowbar`, B348 provisional, on stage 58): the three push operands name `0x123d9c0` / `0x123da16` / `0x123da5b` (211 B, `.tuext`): the TU's rules on `sh_gets` `0x123db1f` and `sh_canact` `0x123dcf1`. Own mask cell `0x123d9b8`, default 1. Before the meter of a tracker is made f72 says yes, as a new TU meter does. Gates `check_shadowbar.py` 30 / 30, `emu_shadowbar.py` 29981 / 29981 | in game 2026-12-25 with the data step |
| Data | step B349_shadowhud (`tools/shadow_meter_port.py`): TU scripts 38 / 211 as PC scripts 37 / 213, script 21239, textures 7899 / 7036. Script and exe stage belong together: `pair EXE DRM` checks them | in game 2026-12-25 |
| Red after an empty meter | 23 pictures at 30 fps (0.8 s) without a delay, 60 (2 s) with one; measured in the fork build about 0.7 s and 2.4 s | offline (emulation); in game (fork build) |

## 22. Camera

### 22.1 Rock vein camera mode and the doppelganger camera settings (stage 52 `veincam`)

| Item | Xbox TU / PC | Level |
|---|---|---|
| Mode request | CameraManager::RequestMode `0x5e8210` (thiscall, manager `0xe804f0`): modes 0x35 / 0x38 / 0x39 ask the class of the tracked box `0x5e7db0` (its only caller `0x5e8295`) and store the answer as the camera mode (`[this+0x58]`, `+0x7d` = 1). TU `0x822ac0c8` (same function): markup type 22 (rock vein) -> `0x3d` = mode 61; PC: 4 / 6 -> 9, type 22 -> 1 | offline (code); in game in the fork 2026-12-01 (hanging on a vein: 61 with the in-place variant `ours.tu5e7db0`, 1 without) |
| Settings choice | TU `0x822bc198` (38 calls) / `0x822c61d8` (10 calls, combat camera): the camera's own settings id first, else GlobalInfo `+0x144` / `+0x148`, but `+0x14c` / `+0x150` (DTP 21237 / 21238) while the doppelganger flag `[[tracker]+0x1244]` is set. PC: the same fallback inlined as `call 0x5d4080; mov eax, [eax+0x144\|0x148]; push eax; call 0x54df80; add esp, 4` - 28 blocks (+0x144) in `0x5f9a6c .. 0x6026b6`, 6 (+0x148) in `0x602b5c .. 0x604d5d`, no other copy in the exe; the PC GlobalInfo holds other DTPs at +0x14c / +0x150 (the TU inserted its two ids there, every later field moved by 8 bytes) | offline (code) |
| Per-mode table | settings record S = section + 0x10; SetMode `0x6020e0` -> apply `0x601d30`: reset `0x5fee10`, then the first entry of table A (S+0x134 count / S+0x138, 16-byte entries {nModes, modes*, nParams, params*}) that lists the mode with params (`0x5f99f0`), its 0x18-byte params run by `0x5ff080`; table B S+0x13c / S+0x140 {key, nModes, modes*}. TU 21237: 35 A entries, mode 61 -> sets 22194 [76] / [77], B key 22 for 60..63. PC DTP 20 and the retail Xbox DTP 21: 25 A entries, none for 0 / 32..34 / 58..63 -> mode 61 there = the reset only (mode 1 has 4 params) | offline (data: Xbox TU / retail generalbank, PC generalbank) |
| Data | DTP 21237 (5592 B), 21238 (4992 B) and the curve records 22194 (9312 B, 86 x 0x6c) are only in the TU generalbank; the PC and retail Xbox generalbank and every DLC pack lack them; the B281 tree's generalbank has none | offline (section lists) |
| Fix | stage 52 `veincam` (`ours.veincam`, B318 provisional, on stage 51): bit 24 site `0x5e7e4a` -> `jmp 0x1243d90`: type 22 -> 0x3d when `0x54df80(21237)` is not 0; bit 25 the 34 blocks -> `call 0x1243dda` / `0x1243e27`: tracker not 0, flag +0x1244 set (stage 8 `tuload` writes it) and the TU DTP loaded -> that record, else the block's own calls; ecx / edx kept. Without the DTPs both parts = stage 51. Gates `check_veincam.py` 37 / 37, `emu_veincam.py` 4752 / 4752 | in game (Steam, stage 52 exe + camera DTPs) |

### 22.2 Camera in slow motion and what else the title update's shadow power tells the game (stage 58 `slowcam`)

gt = PC `0xe7f088` = TU `0x82efb458` = retail Xbox `0x82efb358`. gt+0x100 (PC `0xe7f188`) = frame time * world time scale, in
units of 1/30 s; gt+0x118 (PC `0xe7f1a0`) = the world time scale. The game multiplies at `0x5da595` .. `0x5da5b5`.

| Item | Xbox TU / PC | Level |
|---|---|---|
| Time step of the cameras | Retail and PC start the cameras with gt+0x100 / 30. The TU has `lfs 0x100; lfs 0x118; fdivs; fmuls 1/30` at five places: camera manager `0x822ad048` (PC `0x5f3c70`, site `0x5f3c79`), LaraCamera `0x822beeb8` (`0x5fe2d0`, `0x5fe30a`), LaraCameraRewrite `0x822c39c8` (`0x602690`, `0x6026ca`), LaraCombatCamera `0x822c79d0` (`0x604470`, `0x6044aa`), camera shake pool `0x822af4d8` (`0x5f3390`, `0x5f339e`; 0 when gt+0xbb = 6 on both). Retail `0x822affd8` / `0x822c1678` / `0x822c6720` / `0x822ca700` / `0x822b2408` do not divide. No test of the scale or of the doppelganger flag | offline (code); the division played in the fork as a run-time plugin: 0.38616 / 0.300 = 1.28722 |
| Effect | the shadow power sets the world to 0.3, so on the PC the camera follows, turns back and shakes at 0.3 of its speed; with the TU at normal speed. Measured on the PC in 1.5 s with the power on: 233 degrees with stage 58, 70 with its bit 27 cleared | in game (turning, 2026-12-25), the rest offline (code) |
| Scale 0 | the TU divides without a test. The PC's own player update `0x7228e9` divides by the same word. Seen in game: 0.001 to 1, never 0 | in game (logs of the fork) |
| Cinematic flag of the model | TU `0x8247498c` .. `0x82474a20`, behind GlobalParams[7] and under its conditions: r3 = the player's current render model ([+0x244] -> +0x10[(s8) [+4]+0x234]), `vtbl[0x50](1, v)` = InstanceParams[1], v = (1, 0, 0, 0) while a cinematic runs ([gt+0x138], its byte +0xdd, +0x2c not -1 = PC `0x453f00`), else 0. PC setter `0x4f4f60`. Fourteen shader libraries of the Xbox `doppelganger_casual.drm` have InstanceParams c132 x 2, the PC libraries read c133: `1 - c133.x` is a factor of the rim light (limit MaterialParams c104). So in cinematics the PC keeps a rim light the TU takes away | offline (code + shaders) |
| Camera manager bit 1 | the TU's power start `0x823d7f14` calls manager vtable +0xa4 (PC `0x5eb200`: +0x80 \|= 2) and never clears it. Its only reader `0x5e5e8e` (TU `0x822a9a7c`) is in the class CombatCamera, camera slot 2 of the manager; every mode change turns mode 2 into slot 12 = LaraCombatCamera (`0x5edf0e`, `0x5ee0bc`). No visible effect, not translated | offline (code) |
| Messages 0x1f4 / 0x1f5 | the TU's power start / stop posts them to every instance that answers query 0x172. The only receiver is the uber object `0x823c7e58` (PC `0x6d5ac0`, whose table ends at 0x186): `0x823c74e0` takes a transition of the current node with condition **24** (power on) / **25** (power off), both unknown to the PC. In all DLC packs two objects have such transitions: `dlc2_uo_punch_switch` (`disableTarget` <-> `old`) and `dlc2_uo_capsuleadren_switch` (`disableTarget` <-> `bad_spot`). No transition and no command leads to `disableTarget`, and the two other nodes have no action. No effect with the shipped data, not translated | offline (code + data: 64 uber objects of the DLC packs) |
| Fix | stage 58 `slowcam` (`ours.slowcam`, B347 provisional, on stage 57): bit 27 the five sites -> `call 0x1243ec0`, bit 28 the GlobalParams[7] call `0x1241b7e` -> `jmp 0x1243ee8`; counts `0x1243fe0` / `0x1243fe4`. Gates `check_slowcam.py` 67 / 67, `emu_slowcam.py` 13362 / 13362 | bit 27 in game 2026-12-25; bit 28 offline |

### 22.3 The camera while the doppelganger aims with the shadow power (stage 65 `shadowcam`)

| Item | PC / TU | Level |
|---|---|---|
| Mode choice | `0x5e7fe0` of the camera manager stores one of four modes (`+0x58`) while the combat camera runs: 0x33 (a grapple), 0x34 (slow motion), 0x30 (locked on a target, Lara `+0x1fc` bit 10) or 1 | offline (code) |
| Slow motion means | retail and PC `0x5e80a9`: Lara's adrenaline (bit 27). TU `0x822acdd0`: the shadow power in doppelganger mode, else Lara's bit | offline (code) |
| Aiming with the power on | Xbox and stage 65: mode 0x34, the camera is close to her. Stage 62: mode 1, it stays far away | in game 2026-12-30 (Xbox version in Xenia) |
| Shadow strikes | X: modes 0x3b and 0x22, Y: mode 0x20; the camera swings behind her. The same on the Xbox, with stage 62 and with stage 65: it is how the game works, no fault of the port | in game 2026-12-30 |
| Fix | stage 65 `shadowcam` (`ours.shadowcam`, B367 provisional, on stage 64): site `0x5e80a9` -> `call 0x1244580`, which asks the predicate 1047 and keeps Lara's flags in eax. Gates `check_shadowcam.py` 34 / 34, `emu_shadowcam.py` 5 / 5 (4156 cases) | in game 2026-12-30 |

## How to keep this file current

- Add to the chapter the topic belongs to (or add the chapter); keep the current state, not the history of how it
  was found.
- Every row carries its level (in game / offline / hypothesis). Move a fact to `docs/FINDINGS.md` once it is verified;
  put open questions in `docs/INVESTIGATION.md`.
- Name the tool that reproduces a result; no game assets, no private paths, no personal names.
