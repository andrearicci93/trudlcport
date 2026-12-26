# TruAchievements (extra `truachievements`, parity, off by default)

Standalone ASI extra for Tomb Raider: Underworld PC that announces the game's 41 official achievements locally:
a log next to the plugin, an optional D3D9 overlay panel toggled by **F1** by default (or controller Back+Start),
and Steam/Xbox-style toasts. It does not connect to Steam, Xbox Live or any online service; it writes a local
earned-state file only. Toast chimes play from the player's own game audio at runtime (no audio is shipped); an optional
player-supplied WAV file can replace them (`[Overlay] ToastSoundFile`).

The source and tests live in the author's repository (`https://github.com/joeyxo-rgb/trudlcport`) at the commit and
release tag pinned in `extra.json`; this repository holds only the manifest and this README. The release asset is a
zip containing `TruAchievements.asi` and `TruAchievements.ini`.

The PC build registers the script `achievement` natives but every script call is guarded by `corebase.f16`
(isPlatformXenon), which is always false on PC, and the native stub is a no-op. This extra supplies what the PC
build compiled out: read-only progress detection for collectibles/chapters/DLC credits, and opt-in proxies or
Xbox-rule mirrors for the engine awards that have no surviving PC path.

**Off by default:** `TruAchievements.ini` ships with `[Achievements] Enabled=0` (master switch; with 0 it writes
nothing, not even a log). The PC-only rule-relaxing options are also off: `Dlc2HintProxy=0`, `SwanDiver=0`,
`SwanDiverProxy=0`. Once `Enabled=1`, the modes that follow the Xbox rules are live by default:
`Dlc2SpeedRun=2`, `BaseSpeedDemon=2`, `CombatProxy=2`, `ClimberProxy=2`; source fallbacks match the packaged ini.
The installer copies the ASI and ini but does not turn the extra on (manifest option `enabled` defaults to false).

## Achievement texts, icons and font

- **No game text or assets are shipped.** Achievement names, descriptions, scores and icon ids are read at runtime
  from the player's own optional Xbox 360 Title Update PE (`XACH` records and the English `XSTR` table), using the
  existing TU discovery paths (`[Overlay] XboxTU`, `OPEN-THIS.pe`, `TitleUpdate.pe`, `XboxTU.pe`,
  `tu\OPEN-THIS.pe`, `mods\OPEN-THIS.pe`). A TU with `XACH` but no English `XSTR` still applies its runtime scores
  and image ids while keeping the built-in labels; malformed or zeroed data is rejected and fallbacks remain.
- **Without a usable Title Update** the panel and toasts use short labels and descriptions written for this extra
  (no official names/descriptions/icon map are embedded). No fallback wording refers to the "base game", and the
  descriptions have no trailing period.
- **Icons are optional user/community files, never shipped.** Put an icon pack in an `achievement_icons\` folder
  next to `TruAchievements.asi` (also searched: `mods\achievement_icons\`; or set `[Overlay] IconDir=...`). Community
  pack authors must pick one key space: with a Title Update, numeric files `1.png`..`41.png` and `32768.png` use the
  runtime Xbox image ids; without a Title Update, fallback icons are `row_01.png`..`row_41.png` in slot order (base
  01-31, DLC1 32-34, DLC2 35-41), and numeric files do not map onto fallback rows. Files must be 64x64 PNG. Pack
  authors should not redistribute extracted game art unless permitted; this extra ships no icons. If no loose icon
  folder exists yet, the first run creates an empty `achievement_icons\` folder with a `README.txt`. Missing icons
  draw simple markers.
- **Font:** the in-game menu font used to draw panel text is loaded at runtime from the player's own
  `mods\generalbank.drm` (the same file the game uses for its own text) whenever available; TTF fonts built at the
  exact drawn pixel sizes are the fallback.
- **Toast chime (0.8.33) and custom toast sound (0.8.34):** no audio is shipped. Live unlock toasts decode a short
  chime at runtime from the player's own DRM files: wave 4545 from `mods\dlc2_checkpoint.drm` for the base title and
  Beneath the Ashes unlocks, wave 926 from `mods\dlc2_checkpoint.drm` (fallback `mods\generalbank.drm`) for Lara's
  Shadow unlocks; base/Ash falls back to wave 926 if wave 4545 is not available, and toasts stay silent if no usable
  wave is present. `[Overlay] ToastSound=1` (default) plays it; `0` mutes the toast sound while toasts still show.
  Silent baseline/load awards never play it. Optional `[Overlay] ToastSoundFile=` points at the player's own WAV file
  instead (relative paths resolve from the folder holding the ASI, absolute paths as is; empty keeps the game chime).
  One file covers all live unlock toasts and is read once on first playback: PCM 8/16/24/32-bit integer or 32-bit
  IEEE float, mono or stereo, 8-192 kHz, up to 30 s and 32 MiB, plain or `WAVE_FORMAT_EXTENSIBLE`, converted
  in-process to 16-bit PCM and played through the same WinMM `waveOut` worker (channels kept, no resampling).
  Missing or invalid files log an error and fall back to the game chime; `ToastSound=0` still mutes all toast sound.

## Panel, controls and input isolation

- **Toggle:** F1 by default (`ToggleKey=0x70`; F6 conflicted with TruPhotoMode #153). With `PadCombo=1`, controller
  Back+Start (Select+Start) also toggles; L3+R3 is not used. The toggle key, pad combo and tab/scroll keys only act
  while the game owns the foreground window.
- **Navigation:** Q/E or Left/Right (pad LB/RB) switch tabs; mouse wheel, Up/Down, PageUp/PageDown, Home/End and
  the pad D-pad/left stick scroll long lists inside a clipped viewport with a scrollbar. The footer prompts follow
  the last-used input device (keyboard or pad) and show the configured toggle key name instead of a fixed label.
  With 0.8.32 a connected controller selects the pad prompts on startup; buttons, triggers and all stick axes count
  as pad activity, passive mouse movement does not switch to keyboard, keys/mouse buttons/wheel do, and
  disconnecting the last pad falls back to keyboard.
- **Readable layout:** larger drawn text (1080p: descriptions 22/24 px base/DLC, names 28/30 px, headers/tabs 26 px,
  key prompt text 20 px) built at the pixel size actually drawn for the current display scale. The TRU font is used
  at its native 46 px cell for the title; TTF fallbacks are used at exact drawn sizes elsewhere.
- **Unavailable status:** rows for unearned achievements that cannot be earned with the current `[Achievements]`
  options carry an amber UNAVAILABLE requirement badge; the header counts them and the footer explains the legend.
  Earned rows always remain earned. For example on PC id 57 needs the opt-in `Dlc2HintProxy=1`, and 14/17/18 need
  `SwanDiver` with `SwanDiverProxy=1`.
- **Input isolation (0.8.31; live-observed 2026-12-23 on v0.8.32):** while the panel is open the extra hooks
  `PCCombinationInputDevice`'s combined input poll (`0x483db0`, vtable `0x844c54` slot +8) and zeroes the `+0xc`
  value field of every returned 16-byte input record. After closing the panel it keeps blocking until every held
  keyboard key/button/trigger is released (type-2 axes such as stick/mouse drift are zeroed while latched but do not
  hold the latch). The panel keeps polling raw keyboard/mouse/pad directly, so its own controls work. Pausing the
  game while the panel is open is not implemented. The v0.8.32 live log shows the hook installed and
  `input block: panel open, zeroing game input values` / `released after all held keys/buttons came up` around pad
  panel open/close; exact record/latch behavior is offline-tested.

## Earlier fixes carried in 0.8.37 (0.8.19-0.8.22)

- **Croft Manor expedition (42) and Prologue (1) context (0.8.19):** the poller fallback tracks a prologue context,
  so `l3_bedroom_hall`/`l3_main_bedroom`/`l3_main_hall` count as the Prologue only while the main game has not
  started and no chapter 40-46 is persisted. Croft Manor's `l3_main_bedroom`/`l3_main_hall` are therefore no longer
  mistaken for the Prologue, and `l3_main_hall -> l4_trailstart` (or the real finale script 11393 award) gives 42.
  **in game** the v0.8.21/22 observation state lists 40/41/42 among earned IDs; the Prologue 1 award after the fix
  and the v0.8.19 native-call timing are **offline** only (tests cover fresh Prologue, Croft Manor mid-chapter,
  reload, loaded-session and in-session main-game cases).
- **Swan Diver 14/17/18 (0.8.20 and 0.8.22):** the script's own diving check (op0c) or sticky setter must be reached
  before a spot counts (0.8.20 false-positive fix: the diving-check guard is never patched; `.swan` holds verified
  spots only as `swan2 <mask>`, legacy masks ignored). Kraken's start triggerplane script 4715 has only its `f16`
  guard un-gated, never its own diving-check guard (0.8.22), so a real dive reaches the success check. The native
  swan-call detail buffer was enlarged to 512 bytes (fixes the 0xc0000409 / subcode 5 crash) and with
  `SwanDiverProxy=1` native swan calls are logged only so one dive cannot award 14 and 17. **in game** 2026-12-23:
  real Kraken dive awarded 14, real Ship dive awarded 17 via `state-swan-verified-count`, native 18 call logged
  only, no crash; full 3-spot completion and Cliff live re-test remain **offline / pending**.

## What works, with evidence level

Words as in `AGENTS.md`: **in game** = seen in the running game, **offline** = proven from code/data/tests,
**hypothesis** = not proven. Live tests below were run on the Steam 1.1 stage-52 core exe `c2b13f5f`
(MD5 `c2b13f5faef10b10eae89ae202085c47`): v0.8.17 on 2026-12-20/21 for the detection matrix, v0.8.21/22 on
2026-12-23 for the Swan Diver verified-spot proxy and crash fix, v0.8.32 on 2026-12-23 for the footer input
prompts, menu-font glyph fix, panel open/close/tab navigation and input-block log, v0.8.33 on 2026-12-24 for
the toast chime and panel polish, and v0.8.34/35 on 2026-12-24 for the player-supplied toast WAV and prompt
treasure/relic counting with timely achievement toasts, v0.8.36 on 2026-12-24 for the Master Survivalist
endgame on a fresh hard run, and v0.8.37 on 2026-12-24 for the script scanner fix (live retest: worker passes
1.1-6.7 s, Valgrind/Valhalla speed demons patched and ids 24/25 newly awarded via native-call, chapters 44/45
native calls logged). The rest of v0.8.23-v0.8.31 is still **offline-only**
(review fixes below); live tests remain pending for a run with TruShadowHD 0.19e, foreground gating, Title Update
text rendering and the exact input-record/latch cases.

| IDs | Achievement(s) | How it is detected | Level |
|---|---|---|---|
| 4, 11, 12, 13 | base treasures 10; relics 1/3/6 | read-only progress poll (`progress+0x3ee90` cells / bitset); load baselines are silent | **in game** (relics 11/12/13 thresholds; 4 baseline; 5/9/10 below; prompt count/toast timing fixed in 0.8.35) |
| 5, 9, 10 | base treasures 50/100/179 | same read-only path as 4 | **offline** only (test save was at 43/179 base treasures; thresholds 1/10 and 179 have the same counter path, not reached live) |
| 1, 40-46 | Prologue + chapters | `progress+0x10` ASCII level-name transitions (`l1_*`..`l7_*`), live changes only; loads/baselines are silent. Since 0.8.19, in-memory `corebase.f16` guard un-gate of the real Xbox award script functions calls `achievement(index)` at chapter finish; Prologue context fixed for Croft Manor (42) | 40, 41, 43, 44, 45 **in game** (v0.8.17 path); 42 same path, 46 backfilled; 1 logic wired, **not observed live after the fix**; 0.8.19-0.8.22 chapter changes **in game** state includes 40-42, native-call timing 0.8.19+ **offline** detail; **in game** v0.8.36 awarded Arctic Sea 46 via native-call-chapter (chapters 43/44/45 fell back to state-chapter in that run because of the v0.8.35 scanner delay); **in game** v0.8.37 patched Jan Mayen finale 16274 (pass #75, `l5_valaskjalf_entryb`) and logged `NATIVE-CALL #3 ... index=5 id=44 The Path of the Valkyries` at 19:56:11, and patched Andaman Sea finale A/B 7017/17834 (pass #112, `l6_ship_engine_hall`) and logged `NATIVE-CALL #4 ... index=6 id=45 Heated Rivalry` at 20:00:58 (both ids were already in state from the earlier v0.8.36 run; all chapters were already unlocked, so fresh awards for 40-43/46 were not re-observed in v0.8.37) |
| 2 | Master Survivalist | Arctic Sea finale script 18497: the chapter scanner un-gates only its outer `corebase.f16` guard in memory and leaves the inner `stickybool 0x12c` check live, so native achievement index 8 awards id 2 only while the game's own hardest-difficulty flag is set (set for a HARD new game, cleared by the game's tailoring handlers when settings are not all hard). Since 0.8.36 the progress poller no longer awards or rejects id 2 on `l7_yggdrasil_end -> l1_*`; the legacy difficulty float `0x8ab648` (always 1.0 on PC) is logged read-only, and the poller keeps only the idempotent id 46 fallback | **in game** (v0.8.36, 2026-12-24, Steam 1.1 stage-52 core `c2b13f5f`, fresh HARD run: the live log shows Arctic Sea finale script 18497 guard patched `0x6400002d -> 0x64000000` and native achievement index 8 awarding id 2 via native-call-chapter; state records 46 and 2 at 18:59:43; the poller logs no rejection). Script 18497 guard/award path, `stickybool 0x12c`, persistent flag and tailoring clear logic **offline** |
| 47, 48, 49 | DLC1: mission, Collector, Master Collector | progress cells/bitset for 28 treasures + hidden relic; DLC1 completion via `binkw32!_BinkOpen@8` seeing `credits_DLC1` | **in game** verified 2026-12-20 (49 then 48 then 47) |
| 50, 51, 53, 54 | DLC2: treasures, relic, both, mission | progress cells + bitset (20 treasures, relic 235); DLC2 completion via BinkOpen seeing `credits_DLC2` | **in game** verified 2026-12-21 |
| 57 | Shadow Combat Master | VM op65 hook on script 23101 `hint_11` (Xbox site); optional PC-only `Dlc2HintProxy=1` also awards on `hint_12` (the last lock-on hint the PC tutorial shows before it stalls) | **in game** with `Dlc2HintProxy=1` (PC never reached `hint_11`); `Dlc2HintProxy=0` **offline only** |
| 55, 56 | DLC2 Refinery Speed Run, Right of Passage | scan loaded private heaps for the script copies, un-gate their in-memory `f16` branch (original clock/timer still runs), observe the finish print call via op66 hook | **in game** verified 2026-12-21 (modes 2, v0.8.17) |
| 23, 24, 25, 27 | base Speed Demons | same in-memory `f16` un-gate for the seven start/finish script functions + native-call register hook; master 27 when all three are earned | 23, 24, 25, 27 **in game** (v0.8.17; 27 via earned-state/speed-demon-master path); the v0.8.36 log missed Valgrind/Valhalla because of the v0.8.35 scanner delay; **in game** v0.8.37 (2026-12-24): passes #34/#58/#71 patched Valgrind finish 17444/start 17510 and Valhalla Maze start 17210/finish 17178 guards, and ids 24 (Godly Runner) and 25 (Heavenly Runner) were newly awarded via `native-call` at 19:55:08/19:55:40 (state records 24/25); 23/27 not re-observed in this run |
| 14, 17, 18 | Swan Diver I/II/Master | in-memory `f16` un-gate + optional PC-only `SwanDiverProxy=1`; the script's own diving check (op0c) or sticky setter must be reached (0.8.20 false-positive fix); verified distinct-spot count persisted as `swan2 <mask>` in the `.swan` sidecar awards 14/17/18; script native swan calls are logged only while the proxy is live (0.8.22 double-award/crash fix) | **in game** verified 2026-12-21 (v0.8.17) and 2026-12-23 (v0.8.21/22: real Kraken dive -> 14, real Ship dive -> 17 via `state-swan-verified-count`, native 18 suppressed, no crash); full 3-spot completion and Cliff live re-test **offline / pending** |
| 28, 29, 30, 31, 37, 38 | Roadkiller/Master, Grenadier/Master, Weapons Expert/Master | hooks at `0x63aaa0` / `0x63ab6b`; kill gate `state+0x2c64 > 0 -> <= 0`; rules mirror Xbox TU tracker `0x822f6a50`; counters persist in sidecar | **in game** all six verified 2026-12-21 (mode 2, v0.8.17) |
| 21, 22 | Climber / Master Climber | hooks on the PC counterparts of Xbox context-0x395 wall-kick handler (`0x75e350` entry, `0x75e37f` count increment, `0x75e390` reset); thresholds read from `[[0xe7f094]+0x50]+0x844/+0x845` (2/4) | **in game** verified 2026-12-21 (v0.8.17; 2 kicks -> 21, 4 -> 22, resets observed) |

Review fixes in v0.8.23-v0.8.37 (v0.8.32-v0.8.37 partly in game, the rest **offline**; logic/harness tests, 1080p
overlay captures and real-TU parse):

| Version | Change | Evidence |
|---|---|---|
| 0.8.23 (X1) | Startup crash with probe-device plugins (e.g. TruShadowHD 0.19e): removed the stale `g_lastDevice` fallback; watchdog uses only the game's current device from `PCDeviceManager` and validates it with `IsBadReadPtr` before reading its vtable | **offline** (source invariants + harness; TruShadowHD 0.19e not present on this machine, live retest pending) |
| 0.8.24 (C1-C3) | EndScene vt[42] re-hook only wraps a pristine `d3d9.dll` entry (no mutual recursion with a foreign hook); 8 device-vtable slots are reused round-robin with fallback originals; `g_vtLock` protects lookup/fill/eviction and publishes the slot before writing `vt[42]`/`vt[16]` | **offline** |
| 0.8.25 (C4-C5) | Default `ToggleKey` F1 (`0x70`) instead of F6; toggle, controller Back+Start and tab keys only act while the game is foreground; edge state tracked while unfocused | **offline** |
| 0.8.26 (C6) | Packaged defaults: `Enabled=0`, `Dlc2HintProxy=0`, `SwanDiver=0`, `SwanDiverProxy=0`, Xbox-rule modes `Dlc2SpeedRun=2`, `BaseSpeedDemon=2`, `CombatProxy=2`, `ClimberProxy=2`; panel marks unavailable achievements (amber badge/count) and source fallbacks match the ini | **offline** |
| 0.8.27 (S1-S2) | Larger text at drawn pixel sizes, scrollable clipped list, footer prompts by last-used device and configured key name | **offline** (1080p capture/log checks only; no live run) |
| 0.8.28 (C7) | Empty/errored XInput slots probed every 2 s instead of every frame; connected pads polled every frame; only connection changes logged | **offline** |
| 0.8.29 | TRU menu font loaded from the player's own `mods\generalbank.drm` restored for panel text (TTF fallback at exact drawn sizes) | **offline** (capture/log checks only) |
| 0.8.30 (T1) | Achievement names/descriptions/scores/icon ids read from the player's own Title Update at runtime; embedded official tables removed; own fallback labels/descriptions; split numeric vs `row_XX` icon key spaces | **offline** (synthetic XACH/XSTR tests, real TU probe matched all 41 records, 1080p captures) |
| 0.8.31 (S3) | Combined input poll hook (`0x483db0`) zeroes input record `+0xc` values while the panel is open and until held keys/buttons are released after closing | **offline** (record/latch tests + naked-hook asm harness); **in game** 2026-12-23 on v0.8.32 (hook installed, zeroing on open, release after close in live log); exact latch/axis cases **offline** |
| 0.8.32 | Footer prompts follow a connected/last-used pad: pad connection, buttons, triggers and all stick axes count as pad activity; passive mouse movement no longer flips to keyboard; keys/mouse buttons/wheel do; last-pad disconnect falls back to keyboard. TRU menu-font glyph quads are inset by half a texel in U/V so linear filtering stops sampling the neighbouring edge-to-edge glyph column (stray bars) | **in game** (2026-12-23, Steam 1.1 stage-52 core `c2b13f5f`: user confirmed the footer controller prompts and menu-font glyphs; live log shows `prompt device pad` on startup and pad/keyboard switches). Font fix also checked offline in 1080p captures |
| 0.8.33 | Unlock toast chime decoded at runtime from the player's own DRM files (wave 4545 for base/DLC1, wave 926 for DLC2; no audio shipped); `[Overlay] ToastSound` mutes it; panel footer/rows polish (no "Toast notifications" footer text, locked rows show only the description; live treasure/relic counts stay on the CURRENT SAVE line) | **in game** (2026-12-24, Steam 1.1 stage-52 core `c2b13f5f`: user confirmed the toast chime and panel changes; live log shows `TruAchievements 0.8.33 init`, `overlay config: ... ToastSound=1 ...`, `toast sound: wave 4545 loaded from mods\dlc2_checkpoint.drm`). DLC2 wave 926 selection and `ToastSound=0` mute stay **offline** |
| 0.8.34 | Optional `[Overlay] ToastSoundFile=` plays the player's own WAV file for every live unlock toast instead of the game chime: PCM 8/16/24/32-bit integer or 32-bit IEEE float, mono or stereo, 8-192 kHz, up to 30 s and 32 MiB, plain or `WAVE_FORMAT_EXTENSIBLE`, converted in-process to 16-bit PCM and played through the same WinMM `waveOut` worker (channels kept, no resampling); relative paths resolve from the ASI folder; missing/invalid files log an error and fall back to the game chime; `ToastSound=0` still mutes all; nothing bundled | **in game** (2026-12-24 on v0.8.35, which carries the 0.8.34 sound code: user confirmed the custom `ding.wav` toast sound; live log shows `overlay config: ... ToastSound=1 ToastSoundFile=C:\Windows\Media\ding.wav ...` and `toast sound: custom file loaded from C:\Windows\Media\ding.wav (rate=44100, channels=2, frames=17504, 396 ms)`). Fallback/missing-file paths **offline** |
| 0.8.35 | Whole-process script memory scans (hint/speed-run/speed-demon/Swan/chapter signature search) moved off the 250 ms progress poller onto a below-normal-priority worker thread fed with the latest snapshot's progress object and level name; the poller only takes snapshots and announces changes, so treasure/relic pickups and threshold achievements are no longer delayed by tens-of-second scans | **in game** (2026-12-24, Steam 1.1 stage-52 core `c2b13f5f`: user confirmed treasure/relic counts and achievement toasts update right away; live log shows `poller: starting (250 ms, read-only); script scans on worker thread`, `chapter: target scripts in l3_main_hall: foundMask=0x9 (attempt=2; f16 guards un-gated in memory)` on the worker, and threshold toasts in the same second as the popcount lines: `Rookie Adventurer ... treasures 10/179` at `14:25:14` with `collectible bitset popcount 14 -> 15`, `Rookie Seeker ... relics 1/6` at `14:25:59` with `popcount 16 -> 17`; earlier v0.8.33 log showed an inline chapter scan holding the poller ~48-62 s); the v0.8.36 live log later showed whole-memory passes taking ~100 s on the worker with stale level snapshots (chapters 43/44/45 falling back to `state-chapter` at transitions, Valgrind/Valhalla speed-demon scripts missed before leaving the level), addressed in 0.8.37 |
| 0.8.36 | Master Survivalist (id 2) cleanup: removed the PC-dead end-game poller branch that compared the legacy difficulty float `0x8ab648` (always 1.0 on PC) with the hardest constant `0x84289c` and logged a false "not earned" line; the poller keeps only the idempotent Arctic Sea id 46 fallback. Id 2 is awarded only by the game's own Arctic Sea finale script 18497 (native achievement index 8) after the chapter scanner un-gates its outer `f16` guard, with the inner `stickybool 0x12c` check live; the legacy floats are logged read-only (`legacyDifficulty`, `hardestConstant`) | **in game** (v0.8.36, 2026-12-24, Steam 1.1 stage-52 core `c2b13f5f`, fresh HARD run: Arctic Sea finale script 18497 guard patched and native index 8 awarded id 2 via native-call-chapter; state records 46 and 2 at the same second; the poller logs no rejection). Payload/clear logic **offline** (`l7_yggdrasil_end -> l1_seatop` awards id 46 only even when both floats are 2.0; native index 8 awards id 2; script 18497 / `stickybool 0x12c` and tailoring clear logic inspected offline) |
| 0.8.37 | Script scanner latency / stale snapshot / redundant rescan fix: one unified pass over private writable committed memory for all enabled families (1 hint + 5 speed-run + 7 speed-demon + 4 Swan + 9 chapter = 26 patterns), each signature prefiltered by one DWORD anchor (per-pass 128-bit bloom + 64-bucket list) and then verified with its full masked words/opcodes; the worker runs one combined pass per cycle while direct `Update*` calls still scan their own family. The published object/level snapshot carries a generation counter: a pass that finishes after an object/level change is discarded without patching, its scan state is restored and the worker retries immediately with the fresh snapshot. Per-family masks stop rescanning once expected targets are ready; chapter and Swan retries run at 2 s for the first 15 attempts then 5 s, speed-demon retries stop after 15 attempts, and chapter scans stop once the level's expected finale signature(s) are found | **in game** (2026-12-24, Steam 1.1 stage-52 core `c2b13f5f`, installed ASI SHA-256 `84131382...66D4A`): live log shows `TruAchievements 0.8.37 init`, 105 `script-scan: pass` lines from 19:51:29 to 20:01:05 with elapsed 1,140 ms min / 2,828 ms median / 6,656 ms max (vs ~100 s in v0.8.36), and 8 stale passes discarded with `generation changed; will retry with fresh snapshot` (7 with hits=0; pass #111 had hits=2 and was discarded before patch); no errors or warnings. Valgrind finish (17444) and start (17510) were found and patched at pass #34 in `l5_valgrind_tunnel` (`targets ready ... foundMask=0x18 want=0x18`), Valhalla Maze start (17210) at pass #58 in `l5_valgrind` and finish (17178) at pass #71 in `l5_valaskjalf_entry`; the Valgrind finish timer check then ran the script body and `NATIVE-CALL #1 ... index=10 id=24 Godly Runner` / `ACHIEVEMENT #1 ... via native-call` fired at 19:55:08, and `NATIVE-CALL #2 ... index=11 id=25 Heavenly Runner` / `ACHIEVEMENT #2 ... via native-call` at 19:55:40; state records 24/25 `live native-call`. Chapter scans found Jan Mayen finale 16274 at pass #75 in `l5_valaskjalf_entryb` and Andaman Sea finale B 17834 + A 7017 at pass #112 in `l6_ship_engine_hall`; `NATIVE-CALL #3 ... index=5 id=44` at 19:56:11 and `NATIVE-CALL #4 ... index=6 id=45` at 20:00:58 logged (both ids were already in state from the earlier v0.8.36 run; all chapters were already unlocked, so fresh 40-43/46 chapter awards were not re-observed in v0.8.37). Combat 37 Deadeye and 38 Lethal Focus were also newly awarded via `state-combat-proxy-count` during the run. **offline** (v0.8.37 source invariants and oracle tests: 26 anchors/positives, corrupted-word and bad-metadata negatives, 8 MiB noise single pass under 2 s, snapshot generation publish/stale mid-scan discard/no patch/no partial state, combined SD+CH worker pass with patches and no redundant rescan, obj-change catch of a late-loaded copy, chapter 2 s retry/missing/found/stop; 344/344 tests, 345/345 with the real-TU probe). The v0.8.35 scanner latency that motivated it was recorded in the v0.8.36 live log. |

Not claimed: anything not listed above, online/Xbox/Steam achievement sync, and `ChapterAdvance=1` (experimental,
never state-verified; leave off).

## Options (`TruAchievements.ini` in the release)

| Key | Default | Meaning |
|---|---|---|
| `[Achievements] Enabled` | **0** | Master switch. Off writes nothing (not even a log). |
| `Poll` | 1 | Read-only progress poll every 250 ms; whole-process script scans run on a separate worker thread (0.8.35) as one unified anchor-prefiltered pass per cycle (0.8.37), so pickups and threshold toasts are not delayed by slow scans. |
| `Persist` | 1 | Keep earned IDs in `TruAchievements.state` next to the ASI; delete it to reset. |
| `Chapters` | 1 | Announce Prologue/chapters on live sequential level transitions and in-memory chapter finale un-gate. |
| `ChapterAdvance` | 0 | Experimental level-word heuristic, **not** state-verified. |
| `Dlc2HintProxy` | **0** | PC-only proxy for id 57 on `hint_12`; 1 relaxes the Xbox `hint_11` condition. Off by default. |
| `Dlc2SpeedRun` | **2** | DLC2 ids 55/56: 0 off, 1 probe/dry-run log only, 2 live award. Modes 1/2 patch the loaded copy's in-memory `f16` guard; the original timer still enforces the time. No file on disk is changed. |
| `BaseSpeedDemon` | **2** | Base ids 23/24/25/27: 0 off, 1 probe, 2 live award. Same in-memory `f16` un-gate; original clock still runs. |
| `SwanDiver` | 0 | Ids 14/17/18: 0 off, 1 probe, 2 live award. Same in-memory `f16` un-gate; on PC also needs `SwanDiverProxy=1`. |
| `SwanDiverProxy` | 0 | PC-only, off by default: with `SwanDiver=1/2`, counts verified spots (script diving check/sticky setter reached) across levels and awards 14/17/18 from the distinct-spot count. |
| `CombatProxy` | **2** | Ids 28/29/30/31/37/38: 0 off, 1 dry-run log, 2 live award. Mirrors Xbox tracker rules; counters in `TruAchievements.combat`. |
| `ClimberProxy` | **2** | Ids 21/22: 0 off, 1 dry-run log, 2 live award. Counts the wall-kick handler against thresholds 2/4. |
| `[Overlay] Enabled` | 1 | In-game panel (F1, or controller Back+Start, toggles it by default) and toast when the extra is enabled. |
| `Toast`, `ToastMs`, `ToggleKey`, `PadCombo`, `StartOpen`, `StartTab` | 1, 8000, **0x70**, 1, 0, 0 | Overlay behaviour. `ToggleKey=0x70` = F1; `PadCombo=1` uses controller Back+Start (Select+Start), not L3+R3. |
| `ToastSound` | 1 | Play sound for live toasts: the game-audio chime (wave 4545 base/DLC1, wave 926 DLC2) or `ToastSoundFile` when set. `0` mutes all toast sound while toasts still show. |
| `ToastSoundFile` | empty | Optional player-supplied WAV file for live toasts (0.8.34); empty keeps the game chime. Relative paths resolve from the ASI folder, absolute paths as is. Supports PCM 8/16/24/32-bit integer or 32-bit float, mono/stereo, 8-192 kHz, up to 30 s / 32 MiB, plain or `WAVE_FORMAT_EXTENSIBLE`. Missing/invalid files log an error and fall back to the game chime. |
| `XboxTU`, `IconDir` | empty | Optional user-owned Title Update PE / icon source. Text, icons and font are not shipped; `achievement_icons\` next to the ASI is the community icon-pack folder. |

## Exe hooks, guards and runtime writes

Code hooks verify the original bytes at the site before patching; on a mismatch that hook refuses to install and
logs the mismatch. The Bink wrapper is found from the exe import table (DLL and function name checked, non-zero
slot) and wraps the IAT slot; the overlay wraps D3D9 object vtable slots in `d3d9.dll` (runtime only, not exe
bytes). All these are listed in `extra.json` (`sites` = file-backed guards/writes checked by
`tools/extras_check.py`; `bss` = uninitialised exe globals read at runtime; `runtime` = heap/D3D9/input structures).

- Exe hook sites: `0x483db0` (combined input poll; zeroes returned input values while the panel is open),
  `0x5768f0` (native register helper), `0x57de34` (VM op65), `0x57deb8` (VM op66), `0x57cf68` (VM op0c), and when
  the matching proxy is enabled `0x63aaa0` / `0x63ab6b` (combat) and `0x75e350` / `0x75e37f` / `0x75e390`
  (climber).
- Bink IAT slot `0x83e424` (`binkw32!_BinkOpen@8`) is replaced in memory to see `credits_DLC1` /
  `credits_DLC2`; no exe code byte is written for this.
- Read-only exe data: progress object slots `0xc59264` / `0xc59268`, levels manager pointer `0xe7ee50`,
  legacy difficulty float `0x8ab648` and hardest constant `0x84289c` (logged read-only as `legacyDifficulty` /
  `hardestConstant` only; never an award criterion since 0.8.36 - Master Survivalist id 2 comes from the game's
  own `stickybool 0x12c` check in finale script 18497), player pointer `0xe7f094`, game tracker `0xfadb58` and
  device manager pointer `0xad75e4` (overlay watchdog).
- In-memory script copies (not exe sites): signature-matched chapter/prologue finale functions (0.8.19) and
  start/finish functions for `Dlc2SpeedRun` / `BaseSpeedDemon` / `SwanDiver` in loaded private heaps are patched in
  memory only (`f16` guard argument -> 0; the original timed/guard code still runs). Arctic Sea finale script
  18497 keeps its inner `stickybool 0x12c` check live, so id 2 is awarded only while the game's own
  hardest-difficulty flag is set. Since 0.8.37 the unified scanner patches in one pass and discards a pass whose
  object/level snapshot generation changed mid-scan. No DRM/script file is written to disk.
- Runtime structures: `PCCombinationInputDevice` combined poll buffer (`0x483db0`, 16-byte records; only `+0xc`
  value zeroed), D3D9 device vtable slots (`CreateDevice` vt[16], `EndScene` vt[42], `Reset` vt[16]) and the
  private-heap script copies above.

## Files written at runtime (next to `TruAchievements.asi`)

- `TruAchievements.log` (unless `Enabled=0`, which returns before writing anything).
- `TruAchievements.state` (with `Persist=1`), `TruAchievements.swan` (with `SwanDiver>0`, verified-spot mask
  `swan2 <mask>`), `TruAchievements.combat` (with `CombatProxy>0`).
- An empty `achievement_icons\` folder with a short `README.txt` if no loose icon folder exists yet.

Delete the ASI, the ini and these runtime files (and the optional `achievement_icons` folder if you created one) to
remove the extra completely. No registry value or file of the core port is changed on disk.

## Data, category and third-party code

- **No game assets shipped:** the ASI embeds no achievement names, descriptions, icon ids, fonts, icons, textures
  or audio. Text comes from the player's own Title Update at runtime (own short fallback labels without one); the
  menu font and toast chime from the player's own `mods\generalbank.drm` / `mods\dlc2_checkpoint.drm` (Windows
  TTF fallback for the font); icons from the player's own files. No extracted game list is committed to either
  repository.
- **Category `parity`:** the Xbox 360 has these 41 achievements and awards them, while the PC stubs are compiled
  out; most detectors mirror Xbox state or Xbox TU rules. The PC-only rule-relaxing proxies (`Dlc2HintProxy`,
  `SwanDiverProxy`) are opt-in and off by default.
- **Third-party code:** bundled in the author's source repository (MIT): Dear ImGui 1.91.5 and miniz tinfl
  (licences in `src/third_party`).

## Build, tests and release

Source and tests are in the author's repository under `extras/truachievements` (pinned in `extra.json`). From that
checkout with MSVC 2022 Build Tools x86 (`/W4 /WX`):

    extras\truachievements\src\build.bat
    extras\truachievements\test\test.cmd

The release asset `TruAchievements-0.8.37.zip` (name and SHA-256 in `extra.json`) contains
`TruAchievements.asi` and `TruAchievements.ini`. In this repository,
`python -I tools\extras_check.py "<core exe>"` verifies every `sites` entry against the core exe (written
against the stage-52 core exe `c2b13f5f`; all 13 sites also checked on the stage-57 core exe `c1f86845` and the
stage-62 core exe `074981bd` on 2026-12-26) and checks overlap/clashes with the core patches and other extras.

## Tested

- **Steam 1.1 stage-52 core `c2b13f5f` - in game (v0.8.17, 2026-12-20/21):** DLC1 47/48/49; DLC2 50/51/53/54/55/56
  and 57 (with `Dlc2HintProxy=1`); base Speed Demons 23/24/25/27; Swan Diver 14/17/18 (with `SwanDiverProxy=1`);
  combat 28/29/30/31/37/38; climber 21/22; chapters 40/41/43/44/45; relics 11/12/13; treasure 4 baseline.
- **Steam 1.1 stage-52 core `c2b13f5f` - in game (v0.8.21/22, 2026-12-23):** real Kraken swan dive awarded 14 via
  `state-swan-verified-count`; real Ship dive awarded 17 and the script's native 18 call was logged only; no crash.
  The observation run's state lists 40/41/42 among earned IDs.
- **Steam 1.1 stage-52 core `c2b13f5f` - in game (v0.8.32, 2026-12-23):** user confirmed the footer controller input
  prompts and the menu-font glyph fix. Live log shows `TruAchievements 0.8.32 init`,
  `overlay font: TRU menu font loaded from mods\generalbank.drm`, `prompt device pad` on startup, pad/keyboard
  switches, pad Back+Start panel open/close and tab navigation, and the S3 hook installed with `panel open, zeroing
  game input values` / `released after all held keys/buttons came up` lines. The loose `achievement_icons\` folder
  present in that game was found and loaded (42 PNGs).
- **Steam 1.1 stage-52 core `c2b13f5f` - in game (v0.8.33, 2026-12-24):** user confirmed the unlock toast chime and
  the panel polish work. Live log shows `TruAchievements 0.8.33 init`, `overlay config: Enabled=1 Toast=1
  ToastSound=1 ToastMs=8000 ...`, and `toast sound: wave 4545 loaded from mods\dlc2_checkpoint.drm (samples=92928,
  rate=44100, 2107 ms)`. DLC2 wave 926 selection and `ToastSound=0` mute were not separately observed live.
- **Steam 1.1 stage-52 core `c2b13f5f` - in game (v0.8.34, 2026-12-24):** player-supplied toast WAV tried with
  `ToastSoundFile=C:\Windows\Media\ding.wav`; live log shows `TruAchievements 0.8.34 init`,
  `overlay config: ... ToastSound=1 ToastSoundFile=C:\Windows\Media\ding.wav ...`, and
  `toast sound: custom file loaded from C:\Windows\Media\ding.wav (rate=44100, channels=2, frames=17504, 396 ms)`.
  The same file was confirmed audible on live unlock toasts in the v0.8.35 run below.
- **Steam 1.1 stage-52 core `c2b13f5f` - in game (v0.8.35, 2026-12-24):** treasure/relic lag fix and custom ding.
  User confirmed the treasure/relic counts and achievement toasts now update right away, and the custom ding plays.
  Live log shows `TruAchievements 0.8.35 init`, `poller: starting (250 ms, read-only); script scans on worker
  thread`, worker-thread `chapter: target scripts in l3_main_hall: foundMask=0x9 (attempt=2; f16 guards un-gated in
  memory)` while collectible popcount lines continue (e.g. `popcount 1 -> 2` at `14:16:08`), `ACHIEVEMENT #1: Rookie
  Adventurer ... via state-treasure - treasures 10/179` at `14:25:14` in the same second as `collectible bitset
  popcount 14 -> 15` with `toast sound: custom file loaded ... (rate=44100, channels=2, frames=17504, 396 ms)`, and
  `ACHIEVEMENT #2: Rookie Seeker ... via state-relic - relics 1/6` at `14:25:59` in the same second as `collectible
  bitset popcount 16 -> 17`. In the earlier v0.8.33 log the inline chapter scan held the poller for ~48-62 s before
  the popcount change was logged.
- **Steam 1.1 stage-52 core `c2b13f5f` - in game (v0.8.36, 2026-12-24):** Master Survivalist (id 2) confirmed in game
  on a fresh hard run. Live log shows `TruAchievements 0.8.36 init`, Arctic Sea finale script 18497 found and guard
  patched (`0x6400002d -> 0x64000000`), `NATIVE-CALL ... index=8 id=2 Hardened Veteran` via `native-call-chapter`,
  and the state records id 46 (Arctic Sea) and id 2 at `18:59:43`; the poller's endgame transition no longer logs a
  false "not earned" line for id 2. The same run also exposed the v0.8.35 scanner latency: whole-memory passes took
  about 100 s on the worker with stale level snapshots, chapters 43/44/45 fell back to `state-chapter` at
  transitions, and the Valgrind/Valhalla speed-demon scripts were not patched before leaving the level (23/24/25/27
  not awarded in that run).
- **Steam 1.1 stage-52 core `c2b13f5f` - in game (v0.8.37, 2026-12-24):** script scanner fix live-retested on the
  installed v0.8.37 ASI. Live log shows `TruAchievements 0.8.37 init`, 105 worker passes with elapsed 1,140 ms
  min / 2,828 ms median / 6,656 ms max (vs ~100 s in v0.8.36), and 8 stale passes discarded without patching and
  retried with fresh snapshots (7 with hits=0; pass #111 had hits=2 and was discarded before patch); no errors or
  warnings. Valgrind finish/start (17444/17510) were patched at pass #34 and Valhalla Maze start/finish
  (17210/17178) at passes #58/#71; `NATIVE-CALL #1 ... index=10 id=24 Godly Runner` / `ACHIEVEMENT #1 ... via
  native-call` at 19:55:08 and `NATIVE-CALL #2 ... index=11 id=25 Heavenly Runner` / `ACHIEVEMENT #2 ... via
  native-call` at 19:55:40 show both speed demons newly awarded (state records 24/25 `live native-call`). The
  chapter scanner patched Jan Mayen finale 16274 (pass #75) and Andaman Sea finale A/B 7017/17834 (pass #112);
  `NATIVE-CALL #3 ... index=5 id=44` at 19:56:11 and `NATIVE-CALL #4 ... index=6 id=45` at 20:00:58 logged. Those
  two chapter ids were already earned in the earlier v0.8.36 run, and all chapters were already unlocked, so fresh
  chapter awards (40-43/46) were not re-observed in this run. Combat 37/38 were also newly awarded via
  `state-combat-proxy-count` during the run.
- **Offline (v0.8.37, plus v0.8.23-v0.8.36):** MSVC x86 release build clean (`/W4 /WX`), built `TruAchievements.asi`
  661,504 bytes SHA-256 `84131382D2D037D3DFA2932F8FEA1D3DCEF901B7458BE826588A2EB3E4C66D4A` (staged repo `build.bat` clean); source tests 344/344 pass (345/345 with
  the real-TU probe argument; staged repo `test.cmd` 344/344), including v0.8.37 unified scanner/snapshot tests
  (26 pattern anchors and positives, corrupted-word and bad-metadata negatives, 8 MiB noise single pass under 2 s,
  snapshot generation publish/stale mid-scan discard/no patch/no partial state, combined speed-demon + chapter
  worker pass with patches and no redundant rescan, object-change catch of a late-loaded copy, chapter 2 s
  retry/missing/found/stop), v0.8.36 poller-cleanup source/functional tests (`l7_yggdrasil_end -> l1_seatop`
  awards id 46 only even when both floats are 2.0; native index 8 awards id 2), v0.8.34 WAV
  decode/rejection/custom-vs-fallback/mute tests, v0.8.35 scanner worker wiring and snapshot handoff tests,
  record/latch tests, a naked-hook asm harness, and synthetic DRM/FSB4 IMA ADPCM decode/rejection cases; 1080p
  overlay captures with built-in labels and with a real TU (v0.8.32: stray glyph bars gone); a real TU probe
  matched all 41 parsed records; the same harness logs confirm the input-block hook refuses a foreign exe (prologue
  mismatch) and applies only on the matching `tru.exe`; `extras_check.py --selftest`, `tru_extras.py --selftest`,
  the site check on `c2b13f5f` (all 13 sites match, no overlap/clash), and on the stage-57 core exe `c1f86845` and
  the stage-62 core exe `074981bd` (2026-12-26, both built from the exe catalogue: all 13 sites match, no
  core-patch overlap or near site, no clash with the other extras on main), `import_audit.py` and `path_audit.py
  check` pass. Release zip `TruAchievements-0.8.37.zip` (352,199 bytes, SHA-256 `4d921dbde1838491add79ef03c6e914bf32e68493fd05c7689c411e0b0367e87`) contains
  `TruAchievements.asi` (same hash) and `TruAchievements.ini` 4,428 bytes SHA-256 `18562F1FD79FA1836E8CB5DA45C30641F701D444AC161A462E44869DE2162318` (ships
  `Enabled=0`, empty `ToastSoundFile=`). The live scanner run above was on this ASI.
- **Not tested:** GOG exe / stock Steamless exe (sites are written against the stage-52 core exe); base speed
  demons 23/27 re-observed after the v0.8.37 scanner fix (not reached in the live retest; 24/25 were newly
  awarded); fresh v0.8.37 chapter awards 40-43/46 (all chapters were already unlocked in the live test state;
  44/45 native calls logged); DLC2 speed runs and Swan Diver paths after v0.8.37; base treasure 50/100/179
  thresholds live; Prologue 1 live after the fix; v0.8.23
  (X1) with TruShadowHD 0.19e (plugin absent on this machine); most of v0.8.25-v0.8.31 in game (foreground gating,
  Title Update text rendering, exact S3 latch/axis cases); DLC2 wave 926 chime selection, the base wave 4545 -> 926
  fallback path and the `ToastSound=0` mute in a live unlock (offline/unit-tested); custom `ToastSoundFile`
  missing/invalid-file fallback, non-16-bit/float/extensible WAV layouts and `ToastSoundFile` combined with
  `ToastSound=0` in game (offline/unit-tested).
