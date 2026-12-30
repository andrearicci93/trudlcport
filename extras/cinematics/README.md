# TruCinematics (extra `cinematics`, enhancement, off by default)

The PC `generalbank.drm` still contains the orphaned pre-release `CINEMATICS` gallery (Script 116) with 46
beta thumbnails and a warning panel, but no way to open it or play its entries (`docs/FINDINGS.md`, "Orphaned
pre-release CINEMATICS gallery"; `docs/ENGINE.md` 7.14). TruCinematics is an optional player-facing addition:
it opens the gallery from the Extras menu and plays each unlocked entry as its real in-game cutscene stream
(`pc-w\cinstream\<name>.drm` + `.mul`, base game or installed DLC mods) instead of showing the warning. It does
not change the gallery's lock state. Off by default; delete `TruCinematics.asi` and the game is as before.

![The restored CINEMATICS slot in the Extras ring, with the camera icon focused before TRAILERS & CREDITS](../../docs/screenshots/cinematics_extras_radial.jpg)

## What it does

All engine facts below are **offline** (read from the exe, the scripts or the data) unless marked otherwise.

1. **Opens the gallery without editing `generalbank.drm`.** Stock Script 7 f8 selects member `0xb58` (Script
   110) with the bytecode word `0x10000b58`; the gallery is member `0xb54` (Script 116). On the first call of
   Script 7 f8, the plugin finds that word in the loaded function's code and writes `0x10000b54` in memory. It
   checks the old word first and logs what it did; a DRM that already holds the test redirect (`0x10000b54`) is
   left alone. Script 7 f8 can arrive through the VM call helpers or through the engine's C++ script callback
   helper, so all three script call entry points are hooked. Function entries are classified once and cached
   (with a prototype-pointer check) so hot script loops do not repeatedly scan the 4928-word code array.

   **Radial Extras slot (0.3).** Stock PC Extras has five ring items (Environment, Character, Gear, Storyboards,
   Trailers & Credits) in positions 8–12; position 13 is locked and hidden by Script 7 f20's Extras branch, and
   the unused CINEMATICS icon (`0x888`) and label (`0x4ec`) are not attached to a menu item. The plugin also
   patches Script 7 bytecode in memory, in the game heap, with small copied function entries and no edits to
   the DRM:
   - f8 position 12 select word -> member `0xb54` (Script 116), and the position 13 click branch (hit area
     `0x168`, empty in stock) -> a fake block that opens member `0xb58` (Script 110); the three f8 hide lists
     also hide the new CINEMATICS widgets;
   - f20 Extras branch: position 13 is unlocked (`m0xa90[12] = 0`) and its disc `0x6a8` is shown instead of
     hidden;
   - f27/f29: the camera icon `0x888` is linked/positioned at position 12 (timeline `0x974`) and the filmstrip
     icon `0x894` at position 13 (timeline `0x96c`);
   - f43 Extras setup shows icon `0x888` and label `0x4ec`, and moves label `0x4f8` (TRAILERS & CREDITS) from
     the position 12 label spot (6.70, 3.55, 22) to position 13 (4.70, 5.15, 22);
   - the menu engine groups each position's widgets under its `uimenuitem` object for hit testing/drawing: the
     plugin moves the camera icon + CINEMATICS label from the screen root to item `0x160`, and the filmstrip
     icon + TRAILERS label from item `0x160` to item `0x168`. Existing child-list nodes are reused when
     present; missing nodes are allocated from the game heap (static nodes would be freed by the engine at
     menu teardown). This runs on **every** Extras sub-ring menu instance (the post-show hook checks ownership
     and is idempotent): returning from a gallery scene to the front end rebuilds Script 7 with fresh widgets,
     and an earlier one-time guard left that new instance unreparented (labels missing, offset hit areas, no
     disc behind Trailers). In game both entries show with their labels/discs, hit boxes and hover behaviour
     aligned after a fresh launch and after returning from a gallery scene, and open Script 116 / Script 110
     respectively.
2. **Captures the selected gallery item.** Script 116 checks the selected item with the native
   `unlockablecinematic` f0 (unlocked flag, handler `0x79d8f0`; class descriptor `0x8637d0`, binder
   `0x7ad530`). Its first argument is the runtime record wrapper; the wrapper's first dword is the index in the
   `unlockablecinematic` record table (`0x5d6670`, count `0x5d6630`). The plugin hooks the `call 0x778aa0`
   inside that handler (`0x79d8f4`) and records the index; the lock check itself is unchanged.
3. **Starts the selected entry's scene.** Script 116 f10 calls its own f13 (vtIndex 38) when an unlocked entry
   is confirmed; stock f13 only shows warning text 471. On confirm the plugin reads the record's name at
   `record + 0x14` (the same name Script 116 f2 shows as thumbnail image), replaces f13's first bytecode word
   by a return (`0x7b000000`) so the warning is not drawn, writes the entry's scene unit name (from the
   cinstream `.mul` headers) over the initial scene string at `0x855298`, stops the front-end movie start
   (`0x4a12b0` temporarily returns 0) and forces front-end action 8 (new game path) once. The engine loads
   that scene with its normal loading screen; the scene string and movie bytes are restored as soon as the
   front-end is left / on return.
4. **Plays the cutscene stream.** On the **fresh path** the selected entry is started through the scene's own
   placed `Cinematic_Object` instance (offline mapping from the unit DRMs: `cinstream` name -> scene unit id,
   env-block cutscene index, subclass script id and the `cinematic_object` intro uid). The plugin finds the
   instance (`0x5b3950`), validates its script object and native `cinematic` request (`index`, `unit`), resolves
   vtIndex 57 in the runtime vtable and calls `PlayCinematic` (script 3523 f0) through the engine's C++-to-script
   call helper `0x57b380`. The object's own state handler then creates the stream through `0x4a4d10` with the
   real unit id and activates it, and its `Cine_Start` / `Cine_End` hooks run as in story play. The plugin
   allows that one stream create, reads the request handle to follow the stream, and leaves the stream itself
   to the engine lifecycle (it does not call `5b2550` on it). If the object cannot be found or validated, the
   plugin falls back to the direct path below; snapshot launches still use the direct path.
   On the **direct path** the plugin opens `cinstream\<name>` with `5b2460(name, 0)`. It waits for the stream to
   reach state 2, for the cutscene readiness check `454490`, and for the audio object/track data to be present
   (`audio+0x18` count > 0, `audio+0x14` array pointer non-null, track 0 field `+0x0c` non-null), then
   activates it with `5b2520(handle)`. The engine's own start routine (`585ce0` -> `585d37` -> `595f70`) builds
   the per-track players during activation and then checks the last track's player; waiting for that player
   before calling `5b2520` is circular and never triggers. Activating before the audio data is loaded made the
   engine stop some streams on the spot.
5. **Follows the active cutscene back to the menu, and suppresses room-owned cutscenes (0.3).** Some scenes
   try to start their own scripted cutscene after load (for example `L1_Kraken_Room` script 4563 calls
   `Cinematic_Object.PlayCinematic`; `L1_seatop` did the same before the suppression). The room scripts reach
   `Cinematic_Object` Script 3523 function f0 (`+0xb4`, prototype `+0x2410`, vtIndex 57, 41 code words) through
   the VM call helper `0x57ad10`, so `OnCallFunction` recognises it by vtIndex, code length and fixed words and,
   while a gallery session is active, replaces its first code word with a return (`0x7b000000`). The trigger
   becomes a no-op and our gallery stream keeps playing instead of being stopped after ~1.9 s and restarted as
   the room's own cutscene over a gameplay gap. The patched function lives in the level-local script heap and is
   discarded with the level on return to the front-end. As a second guard, the stream-create hook (`0x5b2460`)
   returns 0 for any room cutscene stream create while a session is active; only the plugin's own gallery
   create is allowed (via a short `g_allowStreamCreate` flag). This stops a room cinematic that reaches the
   native stream starter through another path: in `L2_maproom`, `105_tha_powerdown` still tried to create
   `095_tha_powerup` near the end and would otherwise replace the gallery stream and leave the player in
   gameplay. The plugin watches the global cutscene pointer
   `[0xe7f1c0]`; when it ends (`globalCine == 0`) the plugin closes its stream, requests the engine's
   front-end transition `5df760(2)`, and restores f13's bytecode word, the movie start bytes and the initial
   scene string. The transition hook (`0x5df811`) also redirects an engine-requested doneType 4 to doneType 2
   while a gallery cutscene is running. When that redirect skips a scripted level change, the plugin clears
   the `uigamedata` special-load byte `0xfae8db` (set by the `l3_main_hall` end-of-prologue script before its
   `l1_seatop` request): the loading screen (generalbank Script 6 f2) would otherwise consume it on the next
   gallery load and show the white Eidos / Crystal Dynamics "Present" screen instead of the normal loading
   background. The byte is also cleared when a gallery entry starts.
6. **Keeps the session clean.** During a gallery session the music and ambience stream creators (`0x58ac60`,
   `0x58ad60`) return 0. Without that, loading a scene leaves its looping music stream (`l3_bedroom_mus_01`)
   alive after the cutscene and the returned menu stutters; blocking creation avoids touching objects the audio
   owner still references. **Player saves are protected (0.3):** at gallery confirm the plugin backs up the
   player's live and snapshot save arenas (`0x140004` bytes each) and the save-arena misc word at `0xc59260`,
   clears the pending autosave countdown `[0xe7ee5c]` (set to 5 by the checkpoint handler `0x6a1a70`; the frame
   code `0x5d48e8` counts it down to `0x789e40` -> `Autosave.TRUSave`) on entry and every active frame, and
   restores the backed-up arenas and misc word when the session returns to the front end. Checkpoints fired by
   a gallery scene therefore cannot overwrite the player's RAM checkpoint snapshot or the autosave file.
7. **Scene-state snapshots (0.3).** When a gallery cinstream name is started during normal story play
   (`0x5b2460` stream create), the plugin marks a capture pending; on the next frame tick with the cutscene
   active (`globalCine != 0`, `mainState == 1`) it calls `SAVE_SaveGame(0)` (`0x5570f0`), writes the snapshot
   save arena (`0x140004` bytes: instances, dead bits, stickies, game block with costume/chapter) to
   `TruCinematics.states\<stream>.sav`, and restores the live/snapshot arenas it backed up first, so the
   player's real checkpoint snapshot is unchanged. On a later gallery confirm with that sidecar present, the
   plugin copies the arena into the snapshot arena, calls `SAVE_RestoreGame(1)` (`0x557130`), puts the previous
   snapshot arena back, and loads the entry's scene through the save-load path `0x7743c0` (chapter + scene
   name) instead of the new-game action 8. Because the front end runs inside the `0x4a12b0` loop, the snapshot
   path also sets `0xa039b8 = 1`, sets action byte `0xfae8da = 4`, and temporarily stubs `0x4a12b0` so the
   front-end loop returns and main state 2 can run; these are restored on cleanup. Entries without a sidecar
   use the fresh new-game load path. Sidecars are local player files; delete `TruCinematics.states` to reset.
   For `040_med_ruin` the snapshot is taken 1.5 s **after the cutscene ends**: the tomb gate's persistent open
   state is written by the scene's cutscene-end script work (the scene cutscene object is script 5321; script
   3507 is the separate `051_med_thor2` object), so a start-of-cutscene snapshot would restore it closed.
8. **No gameplay glimpse before the cutscene.** The scene still loads into normal state 1 gameplay, which
   lets the cutscene stream load and arm normally, but the state 1 render/present call (`0x5da1c0`, called at
   `0x5e000e` inside `0x5dffe0`) is skipped while a gallery launch is waiting: each skipped frame draws a black
   cover frame instead (`0x5cebc0(0)` + `0x5c5a30(1)`, the same pair the loading loop uses). Rendering resumes
   only when the cutscene stream reaches state 4 and its cutscene object is armed (`cine + 0xdd != 0`), when a
   scene-owned cutscene takes over (`globalCine` differs from our stream's cutscene), or after a 10 s safety
   timeout. In game (2026-12-29) entries `02` and `04` went from the loading screen (brief black cover) directly
   into the cutscene with no controllable gameplay visible.
9. **Cutscene hazard/death guards.** A fresh scene load still has its gameplay hazards active while the gallery
   cutscene plays. In `210_mex_belt` (`l4_pool`) the goo volumes are still up (the story puzzle lowers them) and
   put Lara straight into the `DeathState` kill-volume path (her health stays at 1600 and neither damage hook is
   hit). `DeathState`'s frame handler `0x75aa50` then sets up the death cleanup and the fade to black
   (`0x52e8b0(10, 100, 90)`) while the cutscene audio and stream continue. While a gallery session is active the
   plugin returns early from the player LP-damage function `0x6f4f70`, the instant-death request `0x6f55a0`,
   and the `DeathState` frame handler `0x75aa50`, so the scene hazard cannot fade out, play the death grunt or
   restart the scene. In game `210_mex_belt` then played both shots (belt grab, fade, second shot with the belt
   on) to the menu with no death sound.
10. **Stream the cutscene's opening cell before playback.** A fresh scene load streams only the default spawn
    cell's layers. Each cinstream `.mul`'s first data frame carries actor positions in scene-unit coordinates;
    the plugin has a 44-entry table of the first actor position per stream, converts it with the current unit
    origin (`Level + 0x80`) and feeds it to the engine's cell streaming call `0x5b8fc0(entry, pos)` through a
    small hook, while the player stays at spawn. This keeps the correct stream groups (`l4_ballcourt`'s
    `underground`, `center_trail`, etc. for `190_mex_mayan`) loading under the black cover for 2.5 s before the
    stream starts; it avoids teleporting the player, which triggered room scripts (with a teleport test `210`'s
    background was unloaded). The override is released once the cutscene moves the player more than 1000 units
    (above the ~107-unit idle drift at spawn). Tested in game with `190`, `210`, `230` and `275`.

If the stream cannot be created the word is left alone and the stock warning still appears. Entries 5
(`049_med_krakendeath`) and 37 (`260_shp_intro`) have no `cinstream` stream at all on the PC data; selecting
them leaves the stock dead-end warning.

## Known limitations (0.3)

- **Scene state depends on a captured snapshot.** Without a sidecar the entry loads through the new-game
  path, so puzzle/world progress and outfit are the new-game defaults. With a sidecar the engine save state is
  restored (in game: `040_med_ruin` puzzle lights, outfit and open tomb gate all came back). State the engine
  does not put in the save arena (non-sticky script members, some scripted/object states) can still differ,
  and `040_med_ruin` relies on its post-cutscene snapshot for the gate state.
- **Brief black cover.** Between the end of the loading screen and the cutscene starting, the screen is black
  (the render/present call is skipped and a black cover drawn) for roughly the stream load/arm time (under a
  second on entries 02 and 04). The room's own `Cinematic_Object.PlayCinematic` is suppressed while a gallery
  stream is active; entry 03 (`L1_seatop`) now plays through the gallery stream path as well (verified in game
  after the suppression, log 2026-12-29).
- **In-memory Script 7 patches.** The radial-menu patches and widget-group moves are proven in game on the
  project's `mods\generalbank.drm` (B334 + test redirect `0x10000b54`). The stock `0x10000b58` select word and
  the same Script 7 offsets are checked offline against stock `generalbank.drm`; the stock-DRM select rewrite
  itself has not been played in game with the radial patch.
- **2.5 s extra black cover.** The opening-cell preload holds the render gate for 2.5 s after the scene reaches
  gameplay state before the stream starts (needed for large multi-cell units such as `l4_ballcourt`).
- **`210_mex_belt` fresh-load hazard.** The `l4_pool` goo kill volume is still active on a fresh load (player
  stays at spawn for the preload; the cutscene itself still enters `DeathState`), but its frame handler is
  skipped during the gallery session so neither the fade nor the death sound occurs. A story snapshot from
  after the goo puzzle would restore the lowered goo instead.

## Exe sites (all 17 checked byte for byte before anything is written)

`Enabled=1` validates every site below first; any differing byte refuses the whole plugin (no hook, no write).
The first fifteen are jmp detours installed at startup; the last two are data patches written only when an entry
is confirmed.

| VA | Bytes | What | Uses |
|---|---|---|---|
| `0x79d8f4` | `e8 a7 b1 fd ff` (5) | call `0x778aa0` in `unlockablecinematic` f0 (`0x79d8f0`) | records selected index, then calls `0x778aa0` itself |
| `0x57ad10` | `51 53 55 8d 41 10` (6) | VM script-call helper prologue | inspects every script function call |
| `0x57af00` | `53 55 56 8b d9` (5) | VM leave-loop script-call helper prologue | same |
| `0x57b380` | `55 56 8b 74 24 0c` (6) | C++ to script call helper prologue | same |
| `0x5dae69` | `0f b6 0d da e8 fa 00` (7) | front-end action dispatch (`movzx ecx, byte ptr [0xfae8da]`) | one-shot forces action 8 while a gallery entry starts |
| `0x47afd0` | `d9 44 24 04 51` (5) | global frame tick prologue | drives stream create/activate, cutscene-end detection and story snapshot capture |
| `0x5b2460` | `33 c9 b8 40 50 da 00` (7) | stream create prologue | records gallery cinstream names started in normal story play for snapshot capture; during an active session allows only the plugin's own gallery create and returns 0 for room cutscene stream creates |
| `0x5df811` | `53 8b 5c 24 08` (5) | transition request `0x5df760` prologue | directs the transition to doneType 2 (front-end) and closes our stream |
| `0x58ac60` | `a1 ac 9c cd 00` (5) | music stream creator prologue | returns 0 while a session is active |
| `0x58ad60` | `a1 ac 9c cd 00` (5) | ambience stream creator prologue | returns 0 while a session is active |
| `0x5e000e` | `e8 ad a1 ff ff` (5) | `call 0x5da1c0` in state 1 frame handler `0x5dffe0` | skipped while a gallery cutscene waits to start (black cover drawn); runs normally once the stream reaches state 4 and the cutscene object is armed |
| `0x75aa50` | `55 8b ec 83 e4 f0` (6) | `DeathState` frame handler (starts death fade/cleanup) | returns immediately (`ret 8`) while a gallery session is active, so scene hazards cannot fade out or restart the cutscene |
| `0x6f4f70` | `51 f7 05 74 da fa 00 00 00 02 00` (11) | player LP damage (`0x6f5030` / `0x6f5140` call it) | returns early while a gallery session is active |
| `0x6f55a0` | `a1 58 db fa 00` (5) | instant-death request | returns early while a gallery session is active |
| `0x5b8fc0` | `83 ec 08 55 8b 6c 24 10` (8) | cell streaming set `(entry, pos)` | replaces the position pointer with the aligned cutscene opening-cell vector while the preload override is active; normal player-driven streaming runs otherwise |
| `0x4a12b0` | `8b 4c 24 04` (4) | movie start prologue | overwritten with `xor eax,eax; ret; nop` during launch, restored on return |
| `0x855298` | 30 bytes (`L3_main_bedroom`, `medsea_loop`) | initial scene string | overwritten with the entry's scene name, restored when leaving the front-end |

Script functions are recognised without the loaded prototype's first word (the loader replaces it with a
relocated pointer): Script 7 f8 is the vtIndex-17 function whose code array holds `0x10000b58` (or already
`0x10000b54`); Script 116 f13 is the vtIndex-38 function whose first words are `0x000000c5`, `0x0f0001a4` (or
`0x7b000000` after suppression). Runtime BSS fields written: byte `0xa039b8` = 1 (stop front-end movie loop),
byte `0xfae8da` = 4 (leave menu loop / break its action loops) and byte `0xfae8db` = 0 (clear the special L1
loading-screen flag on launch and when redirecting the end-of-cutscene level change), plus the in-memory
Script 7 f8 and Script 116 f13 code words above, the temporary `0x4a12b0` return stub, and the save arenas at
`[0xc59258]` / `[0xc5925c]` (snapshot capture/restore, 0x140004 bytes each).

## Ini

| Key | Default | Meaning |
|---|---|---|
| `[Cinematics] Enabled` | 0 | 1 = open the gallery from Extras and play unlocked entries as cutscenes |

The plugin writes `TruCinematics.log` next to the `.asi` (startup, guards, Script 7 redirect, each launch with
item index/name/scene, stream create/activate, active scene cutscene, return to front-end and cleanup).

## Build

    call extras\build_plugin.cmd cinematics TruCinematics

## Checked offline (0.3)

- `tools/extras_check.py` on the stage-62 core exe (`074981bd`): all 17 sites match, no overlap with the core
  patch catalogue, no clash with the other extras.
- MSVC x86 `/W4 /WX` build clean (`TruCinematics.asi`).
- `test/hook_check.cmd tru.exe` over a mapped `tru.exe` image (no exe code runs): `RESULT PASS` - with
  `Enabled=1` all fifteen hook sites become `jmp` into the ASI and the two data sites stay unchanged; with
  `Enabled=0` nothing changes; a changed late hook byte or a changed scene byte makes the plugin refuse and
  write nothing.
- Static reading of the stock `generalbank.drm` (Script 7 f8 word `0x10000b58`; Script 116 f13 words
  `0x000000c5`, `0x0f0001a4`) and of the 44 available `cinstream` streams (`.mul`/`.drm` pairs, scene names from
  the `.mul` headers; records 5 and 37 have no stream) supports the path above.

## Tested in game (0.2 / 0.3, Steam, core exe stage 62 `074981bd`, 2026-12-28/29)

Test build had the existing test redirect in `mods\generalbank.drm`; the test machine uses the Windows system
`d3d9.dll` (native Direct3D 9, no dgVoodoo/DXVK wrapper in the game folder).

- `01 My God!` (`001_pro_corridor`, scene `L3_main_bedroom`, injected stream): plays and returns to the main
  menu; stream end is detected from `globalCine == 0`.
- `010_pro_surprise` (`010_pro_surprise`, scene `l3_main_hall`): plays and returns to the menu. Viewed twice
  in a row after the `0xfae8db` clear: the first and the second loading both show the normal mansion loading
  background (no white Eidos / Crystal Dynamics "Present" screen) and both cutscenes return to the menu; the
  log shows `cleared special loading-screen byte 0xfae8db` after each cutscene end (in game, 2026-12-29).
- `03 I only want the truth` (`030_med_yacht`, scene `L1_seatop`): the loaded scene script itself starts and
  plays its 84 s cutscene; the plugin stops its own pending stream when the engine does, follows the scene
  cutscene and returns to the menu when it ends.
- `04 Niflheim, World of Mist` (`040_med_ruin`, scene `L1_kraken_entrance`): fresh path plays and returns to
  the menu with puzzle lights off and the new-game default outfit. With a story-captured snapshot (0.3; taken
  after the cutscene) the lights, outfit and open tomb gate match the story scene (in game, 2026-12-29).
- `270_shp_escape` (`270_shp_escape`, scene `L6_ship_natla_room`): plays and returns to the menu.
- Cutscene and returned menu run smoothly (60 FPS; the earlier 1-5 FPS stutter was a once-per-call full code
  scan of the script-call hook) and repeated entries in one session work (01, 02 and 03 repeated, also with
  the upstream WIP TruFastLoad 0.2 enabled for faster loads).
- **0.3 snapshots (in game, 2026-12-29):** normal story play of entries 01–04 logged `capture: story cutscene
  stream '<name>' started` and `snapshot for '<name>' saved` and wrote the four sidecars under
  `TruCinematics.states\`. Gallery entry `02` with a snapshot loaded through the save path, played and returned
  to the menu twice in a row; a temporary sidecar made from `Autosave.TRUSave` first proved the load path.
  Entry `04` with its story snapshot restored lights, outfit and the open tomb gate and returned to the menu
  (its snapshot is taken 1.5 s after the cutscene ends because the gate's persistent open state is written by
  the scene cutscene-end handler).
- **0.3 render gate (in game, 2026-12-29):** before the gate, entries `02` and `04` showed 1-2 s of
  controllable gameplay after the loading screen while the stream armed. With the state 1 render/present call
  skipped and a black cover drawn until stream state 4 + cutscene object armed, both `02` and `04` went from
  the loading screen into the cutscene with no gameplay visible and returned to the menu normally. The log
  shows the stream arming about 0.8 s after the activation request and rendering resumed after 27 / 28 hidden
  frames (~1.1 s) on `02` / `04`; fresh-path entry `11` (`070_med_dive`) showed the same flow (27 hidden
  frames) and returned to the menu.
- **0.3 radial Extras menu (in game, 2026-12-29):** with the Script 7 in-memory patches and widget-group
  reparenting, Extras shows the camera icon + `CINEMATICS` label before the filmstrip icon + `TRAILERS &
  CREDITS` label, with the disc behind the Trailers button, labels visible on hover and pointer hit boxes
  centred on both icons. Camera opens Script 116 (CINEMATICS gallery), filmstrip opens Script 110 (Trailers).
  Gallery entry 0 (`001_pro_corridor`, snapshot path) then loaded, played and returned to the menu.
- **0.3 session save protection (in game, 2026-12-29):** the cleaned build with the autosave countdown cleared
  and the player save arenas backed up/restored played entry 1 (`010_pro_surprise`, snapshot path, scene
  `l3_main_hall`) and returned to the menu; the log shows `session: player save arenas restored`, and
  `Documents\Eidos\Tomb Raider - Underworld\Autosave.TRUSave` kept the same MD5
  (`61d3672c2576e99c8878cc690b0d8db7`) and timestamp (`2026-12-29 02:15:58`) before and after the session.
- **0.3 scene-cutscene suppression (in game, 2026-12-29):** before the fix, entry 4 (`045_med_kraken`, scene
  `L1_Kraken_Room`) played 1.9 s of gallery stream, then the room trigger started the scene's own cutscene:
  the log showed `stream state=5`, `scene cutscene active` and `stream slot lost`, and the picture dropped to
  gameplay for a few seconds before the cutscene restarted. With `Cinematic_Object.PlayCinematic` suppressed
  while the gallery stream is active, the same entry logged `play: scene PlayCinematic suppressed - gallery
  stream keeps playing` at +0.25 s after `cutscene playing`; the stream stayed in state 4 until
  `globalCine=0` (~36 s), with no `scene cutscene active`, `stream slot lost` or restart, closed and returned to
  the menu normally. `Autosave.TRUSave` again kept MD5 `61d3672c2576e99c8878cc690b0d8db7` and timestamp
  `2026-12-29 02:15:58`. Offline, the 41-word `PlayCinematic` signature is the same in all 11 extracted scene
  DRMs tested.
- **0.3 `095` / `105` and the room stream-create block (in game, 2026-12-29):** `095_tha_powerup` played
  smoothly and returned to the menu. `105_tha_powerdown` first showed a second path: even with
  `PlayCinematic` suppressed, the `L2_maproom` script reached the native cinematic stream starter near the end
  and tried to create `095_tha_powerup`; the new stream took over `globalCine` and left the player in gameplay.
  With stream creation blocked during the session, the log shows `blocked room cutscene stream create
  '095_tha_powerup' caller=0x004a4d49 while gallery stream is active` (three attempts), while the gallery stream
  stayed in state 4 until `globalCine=0`, closed and returned to the menu smoothly. A temporary per-call
  diagnostic had caused severe stutter (it called `VirtualQuery` on every script call); removing it made the
  final run smooth.
- **0.3 radial menu after a gallery return (in game, 2026-12-29):** the widget-group reparenting was first
  guarded to run once, so after a gallery scene returned to the front end the rebuilt Script 7 menu showed the
  old mismatch again (no labels, offset entry, no disc behind Trailers). With the guard removed it runs per
  menu instance. Entry 2 (`030_med_yacht`) played through the gallery stream (log: `scene PlayCinematic
  suppressed - gallery stream keeps playing`, stream state 4 for ~84.7 s, no scene-owned restart) and returned
  to the menu; the log then shows `Script 7 radial menu: Extras widget groups moved to positions 12 and 13`
  again ~30 s later when Extras was reopened, and the labels/disc/hover were correct. `Autosave.TRUSave` stayed
  unchanged (`61d3672c2576e99c8878cc690b0d8db7`, timestamp `2026-12-29 02:15:58`).
- **0.3 reported scene-cutoff entries (in game, 2026-12-30):** `190_mex_mayan` ("Xibalba, the Mayan Land of the
  Dead") originally missed its bike-ramp/bridge geometry for ~1 s because the opening shot lives in
  `l4_ballcourt`'s `underground`/`center_trail` cell while the fresh spawn streams `entrance`/`BC_to_entrance`;
  with the opening-cell preload it plays from the first shot with the geometry present and returns to the
  menu. `195_mex_lords` ("The Lords of Xibalba") plays and returns to the menu; `230_val_intro` ("I'll Take it
  From Here") and `275_hel_explosion` ("Breaking Through") play perfectly and return to the menu (also with the
  generic preload). `210_mex_belt` ("Godlike Power") faded to black mid-cutscene (`slot 10 -> 100` over 90
  frames from `DeathState` caller `0x0075aee3`; health stayed at 1600 because the goo kill-volume enters
  `DeathState` directly); with the `DeathState` frame handler `0x75aa50` skipped during a gallery session (plus
  the LP-damage and instant-death guards) it played both shots through to the menu with no death grunt. A
  teleport-based preload made `210`'s background look unloaded by firing room scripts; the direct cell-streaming
  override fixed that, and both `190` and `210` were verified in game (`17F2CDAD…` test build). Diagnostic group
  tracing and fade/health logs were removed before the final build.
