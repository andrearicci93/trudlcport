# Changelog

"Played" means the project owner ran it in game (Windows 11 VM). "Offline" means it was checked only with static gates and data comparisons against the Xbox/PC originals and has **not yet been seen in game**.

## RC2, updated on 2026-12-29 - Dec 2026 (data B364_wavenumbers, exe stage 62)

| Part | Content | Status |
|---|---|---|
| Release | Data `B364_wavenumbers`, the same exe `074981bd0556ba1fc59d1fbfc68cb049`, build id `fc5b4059`; 76 files differ from RC1, 15 from the first version of RC2 (`8e51e86e`, online for some hours on the same day): the pistols sound right after Lara's Shadow (#276). The tag `v1.0-rc2` was moved. No kit, no game files, no extras. The native library is the one of RC1 | What was seen in the game: `docs/STATUS.md` |

## Troubleshooting report: what keeps the game from saving - Dec 2026 (no build change; #272)

| Area | Change | Status |
|---|---|---|
| Tools | `Get-TruDiagnosis.ps1`, section Saves: state of the Windows "Controlled folder access", how often it stopped `tru.exe` (Defender event 1123), another antivirus, documents folder in OneDrive, write-protected saves. It still only reads | real run on Windows 11 with the protection off; the other states with made-up answers of Windows and a made-up save folder |
| Docs | `docs/TROUBLESHOOTING.md`: "The game cannot save"; a row in `docs/INSTALL.md` | text only |

## Build plan for B364_wavenumbers - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | `docs/data/install_plan/` makes `B364_wavenumbers` (#277) with exe stage 62 `notify` (`074981bd0556ba1fc59d1fbfc68cb049`): 15 files of Lara's Shadow with free numbers for eight sounds, all other files are those of the plan of B363. Build id `fc5b4059` | offline: installed into a clean copy of the Steam game, `--verify` 570 files OK; put over an installed B363 (RC2), 15 files built, 53 s, `--verify` 570 files OK, every file with the md5 of the clean install; a second install has nothing to do. The 15 files of the build were played: the pistols sound right after going from Lara's Shadow to the base game (#276) |

## B364_wavenumbers - Dec 2026 (data; tested in game)

| Build | Change | Status |
|---|---|---|
| B364_wavenumbers | B363_dutchtexts + `tools/wave_number_clash_fix.py`: seven sounds of `doppelganger_casual` and one sound of 14 DLC 2 files had the number of another sound of the base game and get the free numbers 5001 - 5008, with the 27 leaves that name them. The game keeps the first sound with a number, so after Lara's Shadow the pistols of the base game and of Beneath the Ashes fired with a sound of the doppelganger until a restart (#276). 15 files. Release candidates 1 and 2 have the fault, too | the fault: in game. The fix: in game from DLC 2 to the base game without a restart; offline `proof` on 17 928 sound sections of the Xbox packs, `scan` 0, all 33 gates; `soundplex_wave_id_fix.py` knows the new numbers |

## RC2, second release candidate - Dec 2026 (data B363_dutchtexts, exe stage 62)

| Part | Content | Status |
|---|---|---|
| Release | Data `B363_dutchtexts`, exe `074981bd0556ba1fc59d1fbfc68cb049`, build id `8e51e86e`; 66 files differ from RC1. No kit, no game files, no extras. The native library is the one of RC1 | What was seen in the game: `docs/STATUS.md` |
| Documentation | `README.md`, `docs/INSTALL.md`, `docs/STATUS.md` and `docs/TROUBLESHOOTING.md` brought to RC2 | |

## Converter: a missing table stops it - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| `animfx.py`, `aidata_fix.py` | without their learned table in `work/generic` they went on with no rules and gave no message. Outfits a, h, k and p then had 19 wrong words in one list of animation sounds (type 7, 1581). Now they stop and name the command that makes the table | tried without and with the table |

## Costume packs: the player's state chart - Dec 2026 (tools; installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Tools | New `tools/costume_chart_fix.py` for the six outfits of the Xbox costume packs (`dlc_costume_a`, `_h`, `_k`, `_l`, `_m`, `_p`): their state chart is the chart of the Xbox base game with names, so every word gets the PC form the base game has at the same place. 28 424 words per file after the converter (D.playerchart.costumes, ENGINE 12.5). With the chart of the converter the game stops when the outfit is put on | offline: `proof` on the ten Lara files of the base game, 1 115 304 words, 0 wrong; the Lara files of B361_hair: no word changes |

## Costume packs: a last fix step for the data tables, pack20 for the converter - Dec 2026 (tools; installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Tools | New `tools/base_twin_fix.py` for the six outfits of the Xbox costume packs (`dlc_costume_a`, `_h`, `_k`, `_l`, `_m`, `_p`): compares the words of their data tables with the base game's own Xbox / PC pair of the same table and sets the ones the converter guessed wrong, about 57 000 per file, among them about 500 sound numbers; the record lists of the model header and of its copy get the PC length (D.basetwin). The state chart is not judged | offline: `proof` on the ten Lara files of the base game, 841 065 words, 10 252 leaf words, 108 966 node words, 20 record lists, 0 wrong; the seven Lara files of B361_hair: 0 words found |
| Tools | `tools/convert_dlc.py` finds `dlc_costume_l` / `_m` in `pack20.000`, `tools/verify_ids.py extend` gives the 65 section numbers only that pack has their PC numbers. Nothing changes without the pack | offline |
| Tools | `tools/soundplex_wave_id_fix.py` also checks data tables with a renumbered base id: 17 016 sound leaves of the B361_hair files instead of 1 526, all right, no byte of these files changes | offline |

## Steam Deck page - Dec 2026 (docs only)

| Build | Change | Status |
|---|---|---|
| - | `docs/STEAM_DECK.md` and `docs/STATUS.md`: release candidate 1 on a Steam Deck OLED, seven rooms of both DLCs at 59 to 60 frames per second, 1280x800 | measured in game with a test plugin (Proton 11.0, 2026-12-26); not played by hand |

## Installer: right notes in the device check - Dec 2026 (installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | `scripts/tru_remote.py`: the device check no longer says "conversion with numpy, many times slower" or "without numpy the install stops". It ran from its own small folder without the native library, and before the installer had brought numpy; the build itself used the library | Seen on a Steam Deck OLED, gone there with this change. Self test pass |
| Installer | The line about notes left out no longer says that this PC built: the check cannot know it for an install that is there already | Self test |
| Installer | "Only 4.9 GB free (about 6.0 GB are needed)" also came for an update that changes one file, and made the window say NOT READY. With the port installed the setup check now counts the files that will be built (`tru_setup.space_needed`); a file it is not sure about, a drive without hard links or no install record mean a whole build as before. In the device state, where no build plan is at hand, the line says that the number is for a whole build | Self test. On copies of the game, read only: update from B333 to B334 1.0 GB, a folder without the port 6.0 GB. It reads the installed files for that (15 to 19 s on a hard disk), only when less than 6 GB are free |

## Troubleshooting report: stutters, installed build, original exe - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| `tools/win_diag/Get-TruDiagnosis.ps1` | The frame rate part also lists the gaps between two new images: the longest, how many over 50 and 100 ms, and when the longest five were. Holes of the recording itself are listed apart, and the report names the limits (at most 60 recorded images per second; a camera that stands still looks like a gap). `-FpsVideo` measures a video instead of the running game. Without ffmpeg the report says how to get it | Made-up video with 6 known pauses: the 5 over 50 ms (67 to 517 ms) found with the right length and time, the one of exactly 50 ms not counted; videos without a pause: none over 50 ms. Two older recordings of the game window read. Not yet run on the running game |
| `tools/win_diag/Get-TruDiagnosis.ps1` | The warning about 32 or more logical CPUs only comes for an exe without the fix (before stage 51); for an unknown exe it is a hint | PC with 36 logical CPUs, exe of Steam, stage 62 and stand-ins |
| `tools/win_diag/Get-TruDiagnosis.ps1` | The original Steam and GOG exe are called by name (was "input"), with the note that the port is not installed, or that the original exe came back over an installed port. The stages 53 to 62 are no longer "proposed" | Steam: real file. GOG: by the table only |
| `tools/win_diag/Get-TruDiagnosis.ps1` | New line with the installed build and its id, from the install record of the installer (`e4a80f45` = RC1, `f25e1ab3` = newer than RC1) | Real record of `B361_hair` and stand-ins (older, unknown, broken, none) |
| `tools/win_diag/Get-TruDiagnosis.ps1` | The log in the zip no longer has the Windows user name in its paths, as the report already | Run with the default folder, PowerShell 5.1 and 7 |
| `tools/win_diag/Get-TruDiagnosis.ps1` | Without ffmpeg on PATH the script takes the one the installer downloaded (`TRU_TOOLS_DIR`, else `build\tools` of the checkout). Before, the frame rate was not measured then | PowerShell 5.1 and 7, 6 cases each: no ffmpeg, folder without the program, `build\tools`, `TRU_TOOLS_DIR`, PATH first, the script alone. With a stand-in folder, not with the downloaded build itself |
| `docs/TROUBLESHOOTING.md` | New section: when the report helps, the command, what it reads, what to check before posting | |

## Docs: orphaned pre-release CINEMATICS gallery - Dec 2026 (no build change)

| Page | Change | Status |
|---|---|---|
| `docs/FINDINGS.md` | The orphaned `CINEMATICS` screen (PC Script 116 / Xbox 106): no stock selector, no movie-launch native, 46 beta thumbnails; test redirect in game | offline + in game (Steam PC, test redirect only) |
| `docs/ENGINE.md` | New 7.14: Script 116/106, Script 7 wiring, `unlockablecinematic` / `unlockablemovie` natives, DTP 36/37 and thumbnails | offline |
| `work/ws/cinematics_gallery/` | Read-only check and test notes for the findings | offline + in game |

## Docs: questions players ask - Dec 2026 (no build change)

| Page | Change | Status |
|---|---|---|
| `README.md` | New part "Questions": repack or recompilation, the main story, own files, Steam Deck | asked by players |

## Docs: what the Xbox files are and where they are - Dec 2026 (no build change)

| Page | Change | Status |
|---|---|---|
| `README.md` | A short table: what `pack10.000`, `pack11.000`, the credits and `TitleUpdate.000` are, with their sizes | asked for by a player |
| `docs/INSTALL.md` | New part "Where the Xbox files are": packages, how to unpack them with Xenia, the folder of the title update, its size and MD5; the error `TitleUpdate.000 ... not found` points to it | |

## Extras: TruDoF is switched on when the player chooses it - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Extras | `extras/dof/extra.json` has the option `enabled`, so the installer writes `Enabled=1` into `TruDoF.ini` for a player who chose it. The focus in cutscenes (`Cinematic`) stays off | offline |

## Extras: the choice of the player counts, a file that could not be written is reported - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | an extra whose file could not be written (for example held back by a virus scanner) ended with "Final check: OK" and exit code 0. Now the installer names the file and ends with 1, Verify reports it, and taking the extra out keeps it in the install record until its files are really gone | self-test |
| Installer | an extra the player chose is switched on: its option `enabled` is set to 1 in its `.ini`. A changed `.ini` is no longer reported as damaged, `--verify` only looks whether it is there | self-test, played on a Steam Machine |

## Converter: outfits of the Xbox packs in a minute - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/dtpid_sweep.py`: the search `fieldmates` counts each distance once per section. Before, it went through all pointers of the section again for every word; on the state chart of an outfit (46 285 pointers) that was 19 s per word, half an hour per outfit on our PC. New `selftest` | 14 459 made-up words equal its definition; old and new function agree on 21 154 made-up and 177 real words |
| Tools | `tools/hash_index.py` (new): one look-up for the two compact class tables (`dlc_generic.py`, `generic_type0.py`), in place of one numpy search per word | the eight DLC files below |
| Tools | `tools/wave_convert.py` `decode_waves`: many waves per ffmpeg process, used by `assemble_dlc.py` and `wave_swap.py`, in place of one ffmpeg per wave | `wave_swap.py` on `dlc_costume_k` (556 waves): same file, 34 s -> 6 s |
| Result | `dlc_costume_k` / `_p` / `_a` / `_h`: 54 - 59 s each in `convert_dlc.py` (75 - 90 minutes before, measured by LukasKurthRocks). Eight files of the DLCs together: 275 s -> 74 s | offline: the eight files are the same byte for byte with the old and the new converter (`dlc_costume_j`, `dlc_dungeonhalla`, `dlc_dungeon`, `co_dlc_knight_thrall`, `dlc_caverns_hall`, `dlc1_uo_dungeon_final_gate`, `dlc2_machine_room`, `dlc_fx_cine_thrall_death`). No whole pack outfit was made with the old converter to compare |

## Installer: the PC unlocks the Steam tru.exe for a device that builds itself - Dec 2026 (installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | A device over ssh that builds itself, and only the Steam `tru.exe` on the PC and on the device: the window said READY and "Steamless not needed", the device stopped after the Xbox files and the installer were copied ("need the Steamless-unpacked v1.1 exe"). Now the PC unlocks a copy, as an install on the PC does, and sends it first; Steamless has its row under Tools and its line in the question before the download. The game folder of the PC is only read | Whole install on a Steam Machine (SteamOS 3.9.10): 567 of 567 files right. Before this change it stopped (stand-in for ssh) |
| Installer | Where the PC cannot unlock it (Linux, no permission for the download, no game folder chosen) and the device has nothing but the Steam `tru.exe`, the run stops before anything big is copied and says what to do | Self test, 11 checks, 9 of them fail without this change |
| Installer | A device that builds itself did not get the title update from the field "Title Update" of the window: with `TitleUpdate.000` outside the folder of the Xbox files the install there stopped after everything was copied. It goes with them now, also when the Xbox files are on the device already and have none. When it is nowhere, the run stops before the copy. An unlocked exe named in the settings outside the game folder is sent too | On copies of a Steam game with a stand-in for ssh, before and after. Self test |
| Installer | The QuickCheck reads the md5 of `tru.exe` and `tru.exe.*` on the device: with an unlocked one there, Steamless is not asked for | Self test |

## Installer window: French and Spanish - Dec 2026 (installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | The window and the setup check also in French and Spanish: `scripts/lang/tru_setup.fr.json` and `tru_setup.es.json`, chosen by the language of Windows or `LANG`. A text missing in a file is shown in English. The guided mode stays English | Self test: same keys and placeholders in all five languages, and a text that names a button uses the name the button has there. No native speaker has read the two files yet |
| Installer | One button for the language instead of a row of flags: the current flag with an arrow, a list with flag and name of each. Mouse or keys. It takes less room than the three flags did, so the title is whole more often | Self test, red with the row of flags. Measured on a hidden window at 100, 125, 150 and 200 %: list whole in the middle of a screen, at its right and lower edge and in the corner; title whole at the start size and, up to 150 %, at the smallest one (at 200 % the short title lacks 34 to 54 px there, 81 to 101 before) |

## Installer: the real end credits replace the ones of the main game on a device, too - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | Without a `credits_DLC*.wmv` the credits of the main game are copied under the missing name. When the `.wmv` came later, an install on this PC made the real movie, but for a device over ssh the installer only looked at the file names, said "nothing to do" and left the copy. Now it compares the movies there with the one of the main game. A copy whose `.wmv` is among the Xbox files now (on this PC or on the device, also inside an Xbox package) is something to do; without the `.wmv` it stays "nothing to do" | Self-tests with a stand-in for ssh: the three new cases fail on the state before and pass now. Not run on a real device |
| Installer, window | The tick for the end credits was grey ("there already") for such a copy, and "this PC builds" was told `--no-credits`. Both follow the same rule now, also for the game folder of this PC | Self-test of the hidden window |

## Installer: the check says when there is nothing to do - Dec 2026 (installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | `--check-inputs` over the same build, every file intact, said "566 files to build", and only the install said that there is nothing to do. The check now says it, or that only the end credits are made; the window ends the run there with "Nothing to do" | Offline on a copy of the game, 19 runs: the same build, another build, a file changed by one byte, shortened or gone, another `tru.exe`, a credits movie gone, other languages, `--reinstall`. The check answered right every time and the install after it did what it had said. It takes 7 to 18 s then (about 2.3 GB of md5), in an earlier round once 85 s on a busy hard disk; with another build 3 to 6 s as before |
| Installer | A device over ssh: before a build or a copy the install record there is read and, with the same build id, the md5 of every file. The same build with the same choices: the run ends there, nothing is built or sent. The QuickCheck of the window asks the same, the status reads INSTALLED or how many files are damaged | Self test with a stand-in for ssh: both ways end before the build, 15 cases with something to do are found. Not run on a real device |
| Installer | An install with `--no-languages` counted as the same as one with languages: ticking them later did nothing | Self test |

## Known issues: throne room cutscene - Dec 2026 (docs only)

| Area | Change | Status |
|---|---|---|
| `README.md`, `docs/STATUS.md` | The missing piece in the throne room cutscene of Lara's Shadow ("Obey me now") is no known issue any more | in game, confirmed by andrearicci93 (2026-12-26) |

## Player docs after RC1 - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| `README.md` | The installer window, install onto a Steam Deck / Steam Machine, languages, the single autosave, the doppelganger's controls; new screenshots | |
| `docs/STEAM_DECK.md` (new) | Steam Deck, Steam Machine, Linux: what was tried, start, controls, paths | Steam Machine: played in parts. Steam Deck: installed, not played |
| `docs/STATUS.md` | End credits made by the installer: the start of both movies seen in game | Steam Machine, 2026-12-25 |

## Installer: a broken connection to the device no longer costs a minute - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | `scripts/tru_remote.py`: when the connection broke while copying to a device, the `tar` on the PC kept waiting for a reader, and the installer waited 60 s for `tar` before it went on. Now the pipe is closed at once | self test on Windows, no real device |

## Repository: files nobody uses are out - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| `work/` | 267 scripts of finished investigations that no tool, build step, document or other script points to | import audit and self tests as before; no file of the build chain, the build plan or the installer is touched |
| `tools/win_diag/native_test` | The results of one test run of November (`native_report.txt`, `native_progress.txt`, `shaders_index.tsv`); the test writes its own | |
| `docs/` | 8 screenshots no page shows any more, the lists of the old kits B132 and B269 | |
| `docs/data/path_audit_baseline.json` | Written again: the fixed paths of the removed scripts are gone from it | `path_audit.py check` ok |

## Shared number check: the DLC 2 player files are compared, too - Dec 2026 (installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/shared_number_check.py` no longer leaves out `doppelganger_casual`, `player_tru_dlc2_extension` and `dlc_doppel_costume_a`. It compares them like every other file and prints one line for each: how many materials other files have, too, and which numbers differ | Self-test 6 of 6. B334: 61 and 1 shared materials, none differs. B346: 60 and 1, none differs. An earlier test build with 7069 under its old number: found now, passed before |

## Player docs: how to ask for help, 30 fps in a window - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Docs | `docs/TROUBLESHOOTING.md`: where the troubleshooting report goes and what else to write, its button in the installer window, 30 fps with TRAWindowed. README: a short pointer to it | text only |

## Tools: a build on another drive than the repository - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Tools | Seven fix tools, run with `--report`, stopped with `ValueError: path is on mount ...` when the tree and the working directory are on different Windows drives. The files were written by then, but the report, the re-scan and the exit code were missing. `build_chain.py` runs them without `--report`, so it did not stop there: `eitr_shader_fix`, `jump_flags_fix`, `model_reclist_stride_fix`, `record_index_word_fix`, `rottarget_fix`, `symbol_placeholder_fix`, `ui_init_fix`. New `shown(path, base)` in `tools/settings.py` (taken over from `model_point_words_fix`): relative as before, absolute on another drive | offline: each of the seven tools run with the tree on another drive: before 7 of 7 stop, after 7 of 7 write report and re-scan; 9 written files are the same, and with everything on one drive also the reports |
| Tools | The same fault in 10 more tools that print or store a path: `gpda_port` (string table given with `TRUDLC_LOCMAP`), `dtp_audit`, `dtp_keys`, `model_point_fix`, `soundplex_fields`, `converter_faults_fix`, `overlay_merge`, `tap_sites`, `lang_variants_build`, `path_audit`. The two other copies of the function (`gpda_port`, `gpda_dlc2_sonar`) use the shared one | offline: `gpda_port`, `dtp_audit` and `path_audit` run before (stop) and after (pass); the others by reading |

## Installer: takes the Xbox files out of archives, too - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | Packages and unpacked Xbox files may lie in a `.zip`, `.7z`, `.rar` or `.tar` below the chosen folder. Nothing has to be installed for it: Python reads zip, tar and 7z, the system's own `tar.exe` / `bsdtar` reads rar | real packages in zip and 7z on Windows, size and MD5 right; self-tests |
| Installer | An archive that cannot be unpacked is named with the reason, in all five languages: damaged or not complete, password, packed in a rare way, no program for it | real broken and locked archives; self-tests |

## Installer: takes the Xbox 360 packages as they are - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | The packages of the two DLCs and of the title update no longer have to be unpacked by hand. The installer finds them below the chosen folder by their content (`LIVE` / `PIRS` / `CON `, title `534307EC`, type `00000002` or `000B0000`), whatever their name or folder is, checks every block and takes the needed files out into `trudlcport_xbox_files` beside the packages, or into the game folder when there is no room. Unpacked files work as before and come first. The packages are only read. New `scripts/tru_stfs.py` (reader) and `scripts/tru_packages.py`, standard library only | packages made from our own unpacked files (both kinds of hash tables, blocks in a row and in chains): unpacked in 8 s on a PC, the build is the same as from the unpacked files, `--verify` OK; the same md5 under Linux (Docker). A leaked prototype and a system update package read right. **No released DLC or title update package tested yet** |
| Installer | Clear messages in all five languages, also in the setup check and the window: cut off, damaged, prototype, another edition, no room. A whole package of another version is named with title, media id, version, size and MD5 and a request to report it, not called damaged | self-tests |
| Installer | Onto a device: packages on the PC are unpacked there and only the needed files are sent; packages on the device are unpacked on the device | self-test with a stand-in for ssh |
| Installer | The title update in the `000B0000` folder of a console or Xenia content tree was found by the setup check only, now by the install too | self-test |

## B363_dutchtexts - Dec 2026 (data; number provisional; seen in the game)

| Build | Change | Status |
|---|---|---|
| B363_dutchtexts | B362_hurdle + `tools/locals_dutch_slot.py fix` and `REMOVE`: the Dutch text table is `local/locals.bin_2048` instead of `local/locals.bin_032`, the bytes are the same. The game asks for the number `1 << language`, and Dutch is language 11. With the old name a Dutch game showed "DLC Missie 1 / Unavailable" on the mission screen. Release candidate 1 has it, too | seen in the game (Steam Machine, 2026-12-27): mission screen in German, Italian, Spanish, English and French right before and after, in Dutch only with the new name. Needs a new build plan |

## Build plan for B363_dutchtexts - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | `docs/data/install_plan/` makes `B363_dutchtexts` (#256) with exe stage 62 `notify` (`074981bd0556ba1fc59d1fbfc68cb049`): the Dutch text table has its new name, all other files are those of the plan of B362. 66 files and the exe differ from RC1. Build id `8e51e86e` | offline: installed into a clean copy of the Steam game, `--verify` 570 files OK; put over an installed B362, 1 file built, 23 s, `locals.bin_032` is gone, `--verify` 570 files OK, every file with the md5 of the clean install; a second install has nothing to do. The mission screen in Dutch was seen in the game by LukasKurthRocks (#256) |
| Tools | `make_build_plan.py --update` also takes files out of the plan that the build no longer has (`install_plan_build.py --update --drop`); before, a renamed or removed file needed the whole plan (about 98 min) | offline: this plan was made with it in 48 s, every md5 of the plan is that of the build; self tests |

## B362_hurdle - Dec 2026 (data; number provisional; seen in the game)

| Build | Change | Status |
|---|---|---|
| B362_hurdle | B361_hair + `tools/dlc2_player_chart_fix.py fix --rules conditions`: one word in 7 files (`dlc_costume_b` / `c` / `e` / `f` / `j` / `o`, `lara_doppelganger`), player chart `+0x7584c`. The way from the ground to a hurdle (transition 85) had the condition "660 is 1" where the Xbox files, the Xbox base game and all ten Lara files of the PC game have "660 is not 0". The next condition of the same list is "660 is not 1", so Lara could never take this way in a DLC 1 outfit. Release candidate 1 has the same word | offline: `proof` on the ten Lara files of the base game, 56 470 conditions, 0 against the rule; scan before 7 words, after the step 0; `doppelganger_casual` has the right word. Seen in the game (2026-12-27, Mexico, `l4_ballcourt`, four edges of 0.3 to 0.9 m, all six outfits): over the edge 0 of 28 times before, 27 of 28 with the step; base outfit 4 of 4. Needs a new build plan |
| `tools/dlc2_player_chart_fix.py` | new rule `conditions`, only with `--rules conditions`; the default rules and step B284 are unchanged | `proof --rules translist` as before |

## Build plan for B362_hurdle - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | `docs/data/install_plan/` makes `B362_hurdle` (#254) with exe stage 62 `notify` (`074981bd0556ba1fc59d1fbfc68cb049`): 7 files differ from the plan of B361, 65 files and the exe from RC1. Build id `1d19c144` | offline: installed into a clean copy of the Steam game, 4 min 58 s, `--verify` 570 files OK; the build of B361 put over it and updated again, 7 files built, 67 s, `--verify` 570 files OK; a second install has nothing to do. The changed move was seen in the game by LukasKurthRocks (#254) |

## B361_hair - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B361_hair | B349_shadowhud + `tools/own_shader_fix.py fix .. hair`: the hair in the DLC files gets the hair light of the Xbox (pixel shader 69 -> new library 3757, 12 files, 27 material copies): `dlc_costume_b` / `c` / `e` / `f` / `j` / `o`, `co_dlc_lara`, `co_dlc_lara_f`, `doppelganger`, `lara_doppelganger`, `doppelganger_casual`, `natla_thrall`. PC 56 is the PC game's own simpler twin: hard diffuse light and a grey highlight with exponent 1; it has no place for the tint, the exponent 50 and the texture that shifts the highlights. The hair of the base game is drawn with 56 on the PC, too, and is not changed. 2404, 2406, 7070 - 7072 and the mesh 7067 are numbers of base game sections; the changed ones are 27001 - 27005 and 27006, so no base game file is drawn with them. Finding by @joeyxo-rgb (#221) | in game (Steam Machine, 2026-12-25): the hair of the doppelganger is much closer to the Xbox, Lara in a DLC 1 costume changes a little, no spots, no crash, 60 fps before and after; 11 of the 12 files are the same bytes as these, `doppelganger_casual` differs only by the steps B342 and B343. Offline: every slot == Xbox (1.000) without light and with each of the seven lights, vertex shader 57 == Xbox 70 in 36 slots; pass 0 / 1 get the same as before; whole tree: `shader_role_check.py` no error, `shared_number_check.py` no number with two meanings. Needs a new build plan |
| `tools/shader_role_check.py` | Xbox 69 on PC 56 is an error now (it was on the list of known pairs, because the PC game has it, too) | the tree before the step: 21 errors, after it none; it cannot pair the 6 copies in `doppelganger` and `lara_doppelganger`, their hair mesh has another number on the Xbox. selftest 3 / 3 |

## Build plan for B361_hair - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | `docs/data/install_plan/` makes `B361_hair` (B341 .. B346 of #233, B349 of #234, B361 of #243) with exe stage 62 `notify` (`074981bd0556ba1fc59d1fbfc68cb049`; #234, #235, #238, #239): 56 files and the exe differ from the plan of B340, 65 files and the exe from RC1. Build id `f25e1ab3` | offline: RC1 installed into a clean copy of the Steam game and updated to this build, 1 min 47 s; `--verify` 570 files OK; every file built again from nothing, 3 min 32 s, the same result; a second install has nothing to do. What was played: `docs/STATUS.md` |

## B357_nodiag - Dec 2026 (exe only; number provisional; played, wall run and whole fight not)

| Build | Change | Status |
|---|---|---|
| B357 exe | B356 exe (stage 60 `startguard`) + exe chain stage 61 `nodiag` (`work/ws/stage_nodiag/patch_nodiag.py`, catalogue entry `ours.nodiag`): the diagnostic loggers of the stages 20 `log` and 22 `logf` are no longer called. They noted animation starts, chart conditions and wall tests in memory. The animation logger reads address 8 when the game starts an animation on every channel (`0x444f30`) with 0 as last argument; emulated, no dump known. Four sites in `.text` get back the code from before these stages; `0x785967` keeps the NULL test of stage 9, not the retail call. 19 bytes, no new code, no mask bit. md5 `318e5595aa0bcb578ffb219e033621ca`. `tools/exe_from_catalogue.py` and `tools/exe_range_recipe.py` find the newest profile by its newest entry, because a stage can now take entries out. `tools/win_diag` checks `0x785dc6` instead of `0x441fb0` | this exe played 26 December (Steam Machine, Proton 11): main menu, DLC 2, DLC 1 and the main game, the counters of the loggers stay 0; its bytes also in the exe `074981bd` with one more proposed stage (`notify`), 64 rooms loaded without a crash; wall run and whole fight not played. Offline: `check_nodiag.py` 33 / 33, `emu_nodiag.py` 32 / 32 (same results as stage 60), the gates of the earlier stages on the new exe, whole chain from the Steamless output; the installer's way (catalogue and recipe, profile `b357`) gives the same md5 from the Steam and the GOG exe. Needs a new build plan |

## B356_startguard - Dec 2026 (exe only; number provisional; played with sound and with a forced error)

| Build | Change | Status |
|---|---|---|
| B356 exe | B348 exe (stage 59 `shadowbar`) + exe chain stage 60 `startguard` (`work/ws/stage_startguard/patch_startguard.py`, catalogue entry `ours.startguard`): the game starts without sound when the sound system does not start. The sound start `0x586db0` ignores the errors of FMOD System::init; the stages 2 and 17 stop two of the crashes behind that, a third was open (`0x7bdfe0`, when the device opens but does not start). Now any error leads to FMOD's silent output, as the game does without a device, and two places test for a missing output. 78 bytes in `.tuclb`, three sites in `.text`, no mask bit. md5 `9d12a21dca2d0637cf2832ad54c4e3e6` | this exe played 26 December (Steam Machine, Proton 11): main menu, DLC 2, DLC 1 and the main game, with sound; with a forced sound error the same places, silent, where RC1 crashes at `0x7bdfe0`. Its bytes also in the exe `276ff49e` with one more proposed stage (`notify`), same results. A real driver error and Windows not tested. Offline: `check_startguard.py` 45 / 45, `emu_startguard.py` 39 / 39 (the exe's own FMOD code; it also shows the two old crashes without their guards), the gates of the earlier stages on the new exe, whole chain from the Steamless output; the installer's way (catalogue and recipe, profile `b356`) gives the same md5 from the Steam and the GOG exe. Needs a new build plan |

## B350_notify - Dec 2026 (exe only; number provisional)

| Build | Change | Status |
|---|---|---|
| B350 exe | B357 exe (stage 61 `nodiag`) + exe chain stage 62 `notify` (`work/ws/stage_notify/patch_notify.py`, catalogue entry `ours.notify`): the corkscrews of the DLC 2 machine room stop when Lara stops. The script of the room stops them at any notification that is not 23 or 24, and the PC never sent the 0 of a move without a number of its own. The handler `0x768a20` now sends it and leaves out repeats, as the title update `0x82473928`; the chart machine grows by one word for the last number. 90 bytes in `.tucmb`, bit 29 of its mask, four sites in `.text`. md5 `074981bd0556ba1fc59d1fbfc68cb049` | this exe played 2026-12-26: corkscrew 11674 on a Steam Deck (Proton 11) stops with Lara in both directions, with the stage 61 exe it runs on to its end; on a Steam Machine (Proton 11) 64 rooms loaded without a crash. Its bytes also on 2026-12-25 in the exe `4372ec81` (DLC 2). The other six corkscrews of the room and Windows not tested. Offline: `check_notify.py` 47 / 47, `emu_notify.py` 2710 / 2710 (3022 / 3022 with the DLC 2 player's chart), gates of the stages 39 / 43 .. 46 / 48 / 49 / 52 .. 61 on the new exe, whole chain from the Steamless output; the installer's way (catalogue and recipe, profile `b350`) gives the same md5 from the Steam and the GOG exe. Needs a new build plan |

## B349_shadowhud - Dec 2026 (data; number provisional; needs the B348 exe)

| Build | Change | Status |
|---|---|---|
| B349_shadowhud | B346_dlc1walls + `tools/shadow_meter_port.py fix`: the shadow meter of DLC 2 has the colours of the title update. Red while the power is used up, white when the shadow strike is ready, orange to yellow in between, pulsing during the refill delay. Until now it had the one colour rule of the breath bar. The title update's script 38 becomes PC script 37, with its class 213 (`larabase`) and the pictures 7899 and 7036; its class 21239 (`dlc2data`) is there since B335. The step refuses to run without exe stage 59 `shadowbar`: with an older exe the meter is red all the time | in game (Steam Machine, 2026-12-25, this `generalbank.drm` byte for byte): the meter goes from white over yellow and orange to red and back; the pulse was not seen. Offline: 1 file, 2 scripts changed, 2 pictures added, all other sections equal; changed inputs are refused, wrong words in the result are found. Needs a new build plan |

## B348_shadowbar - Dec 2026 (exe only; number provisional)

| Build | Change | Status |
|---|---|---|
| B348 exe | B347 exe (stage 58 `slowcam`) + exe chain stage 59 `shadowbar` (`work/ws/stage_shadowbar/patch_shadowbar.py`, catalogue entry `ours.shadowbar`): the three functions the title update's HUD script asks before it colours the DLC 2 shadow meter (shadow strike ready, power can start, refill delay left) answer from the shadow power of the exe. Until now they were placeholders that always say 0. Three pointers and 211 bytes in `.tuext`, own mask cell 0x123d9b8. Nothing changes in the game before the data step B349_shadowhud. md5 `628efba8a08a7fcea0c4522d683eb177` | in game (Steam Machine, 2026-12-25, the same 215 bytes in the exe `4372ec81` with one more proposed stage, with the data step): the meter goes from white over yellow and orange to red and back; with the mask cell 0 it is red with a nearly full meter. The pulse was not seen. Offline: `check_shadowbar.py` 30 / 30, `emu_shadowbar.py` 29981 / 29981, gates of the stages 39 / 43 .. 46 / 48 / 49 / 52 .. 58 on the new exe, whole chain from the Steamless output; the installer's way (catalogue and recipe, profile `b348`) gives the same md5 from the Steam and the GOG exe. Needs a new build plan |

## B347_slowcam - Dec 2026 (exe only; number provisional)

| Build | Change | Status |
|---|---|---|
| B347 exe | B332 exe (stage 57 `grenade`) + exe chain stage 58 `slowcam` (`work/ws/stage_slowcam/patch_slowcam.py`, catalogue entry `ours.slowcam`): two parts of the title update's shadow power. The camera manager, the three Lara cameras and the camera shake divide the frame time by the world time scale, so the camera keeps its speed while the shadow power slows the world to 0.3 (five sites, bit 27 of the `.tucmb` mask); InstanceParams[1] of the player's model is set while a cinematic runs, so the doppelganger loses the extra edge light there (site `0x1241b7e`, bit 28). 139 bytes of code in `.tucmb`. md5 `ddc07aaaee3b2d6e8ed6fb301e845245` | in game (Steam Machine, 2026-12-25, in the exe `4372ec81` with two more proposed stages): with the shadow power on the camera turns 233 degrees in 1.5 s, with bit 27 cleared 70. The edge light in a cinematic was not looked at. Offline: `check_slowcam.py` 67 / 67, `emu_slowcam.py` 13362 / 13362, gates of the stages 39 / 43 .. 46 / 48 / 49 / 52 .. 57 on the new exe; the installer's way (catalogue and recipe, profile `b347`) gives the same md5 from the Steam and the GOG exe. Needs a new build plan |

## B346_dlc1walls - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B346_dlc1walls | B345_dlc1water + `tools/own_shader_fix.py fix .. dlc1walls`: 8 materials of DLC 1 get the Xbox shading in the light code of the PC: 20167 and 20211 (dungeon halls, had PC 529), 20547 and 21214 (pillory, water wheel, had 1429), 20201 (water tunnel, had 1348), 21164 (dragon slider, had 207; far too bright in the calculation), 20773 and 23462 (water tunnel, dungeon hall). The last two had a translation, but in the place of their texture 6559 / 6498 stood 6549. 21164 is in `dlc1_ei_grapple_wall`, too, there it is the ring of B307_ring; the one of the slider gets the number 27008 (the first loaded copy of a number wins) | in game (Steam Machine, 2026-12-25): four rooms of DLC 1 without spots; the dragon slider was not seen. Offline: 7 files, 12 material copies, all other sections equal; every slot == Xbox (1.000) without light and with each of the seven lights. `shader_role_check.py` on the whole tree: no error and no warning; RC1 has 359 errors, 7 of them went with B338_switchglow. Needs a new build plan |
| `tools/shared_number_check.py` | the list of open numbers is empty: 21164 was the last one | whole tree: no number with two meanings |

## B345_dlc1water - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B345_dlc1water | B344_dlc2objects + `tools/own_shader_fix.py fix .. dlc1water`: 12 water materials of DLC 1 (20262, 20264, 20265, 20673, 20676, 20876, 22587 - 22589, 23173, 23253, 23329) and two surfaces of the DLC 2 treasure room (26583, 26584) get their own shaders. PC 2783 stood in for most of them: it left the texture that brightens the water out, so the water was up to 0.3 too dark with made-up light. 20262, 23253, 26583 and 26584 had the right picture but no variant for fading. The Xbox moves the water of nine of them in small waves, the PC did not: new vertex shaders 3734 - 3738 = 302 / 164 of the PC game + these waves | in game (Steam Machine, 2026-12-25): four rooms of DLC 1 without holes or spots; at those places the water looks as before. Offline: 17 files, 38 material copies, all other sections equal; pixel shaders == Xbox in every slot (1.000) without light and with each of the seven lights, vertex shaders == Xbox in all slots without bones, which are the ones terrain has. Needs a new build plan |

## B344_dlc2objects - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B344_dlc2objects | B343_doppelganger + `tools/own_shader_fix.py fix .. dlc2objects`: 11 materials in 18 files of DLC 2 get their own shaders. Goo 23164 (converter ball, `dlc_yggdrasil_end`, goo corridor) and 24691 (goo fall at the start of `dlc_level2_start`) came out black with PC 1910, the goo balls and columns 25169, 25855, 25940, 25941 with another brightness. The shell of the falling rune blocks, treadmill blocks, the pod and the extending bridges (26228, 26662, 25528) and the runes 26602 did not know the colour the game gives a part of the model; 26602 also lacked its second texture coordinate. 22670 (goo in the two switches) mixed up two textures. New vertex shaders 3730 / 3731 = 75 of the PC game + that colour (+ the second coordinate), 3732 / 3733 = 1911 + the waves the Xbox shader moves the goo with | in game (Steam Machine, 2026-12-25): the goo fall at the start of Lara's Shadow is much brighter and wider than before, and that is the Xbox: brightness 167 before, 229 now, 225 to 237 in Xenia from the same camera (0 to 255). Goo columns, the runes and the goo of the ceremony room look right. Offline: 18 files, 19 material copies, all other sections equal; pixel shaders == Xbox in every slot (1.000), vertex shaders == Xbox in all 36 slots that draw colour, with waves in all 60. Needs a new build plan |

## B343_doppelganger - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B343_doppelganger | B342_thralls + `tools/own_shader_fix.py fix .. doppelganger`: 13 materials of `doppelganger_casual` (face 26348, neck 26349, arms and belly 26350, hands 26352, vest 26355 / 26356, trousers 21686 / 21687, equipment 26357, 26359, 26360, hair strands 25521, eyes 7069) get the Xbox shading in the light code of the PC. Shaders of the base game stood there; mean colour distance to the Xbox with made-up light 0.41 / 0.29 (neck, arms), 0.28 (face), 0.23 (hands), 0.09 to 0.22 (21686, 21687, 26355, 26356), below 0.03 for the rest, now 0. The vest lost its folds and its gloss where no light shines on it: with its real textures the contrast there was a quarter of the Xbox. 26355, 26356, 21686 and 21687 had a texture too many or too few; the list of the Xbox is there now, pass 0 / 1 keep their textures. 7069 is in the base game, too, under the same number; the changed one gets the number 27007 (the first loaded copy of a number wins). 26347 is left: its PC shader gives the Xbox picture | in game (Steam Machine, 2026-12-25, still with the number 7069): skin and clothes without wrong patterns. Offline: 1 file, all other sections equal; every slot == Xbox (1.000) without light and with each of the seven lights. Needs a new build plan |

## B342_thralls - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B342_thralls | B341_machineroom + `tools/own_shader_fix.py fix .. thralls`: 16 materials of `viking_thrall_dlc2_`, `viking_thrall_tutorial_dlc2_`, `yeti_thrall_dlc2_`, `yeti_thrall_armored_dlc2_` and `doppelganger_casual` get their own pixel shaders, translated from the Xbox. Helmet and armour of the viking thralls and the body of the yeti thrall (26361, 26424, 26437) had PC 1972, which mirrors the surroundings too strongly (on the helmet about five times): mean colour distance to the Xbox with made-up light 0.5 to 0.7, now 0. The effect layers (24351 - 24353, 24357 - 24361, 21531 with PC 655; 24817, 25059 with PC 163) were off by 0.05 to 0.1. 24354 and 20744 had the right picture but no variant for fading | in game (Steam Machine, 2026-12-25): a viking thrall with and without shadow power, nothing black or white; the helmet is darker and has less gold than before, as calculated. Offline: 5 files, 70 material copies, all other sections equal; every slot == Xbox (1.000) without light and with each of the seven lights. Needs a new build plan |

## B341_machineroom - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B341_machineroom | B340_dlc2streams + `tools/own_shader_fix.py fix .. machineroom`: two materials of the DLC 2 machine room that were drawn with a similar shader of the PC game get their own one, translated from the Xbox: the terrain 26622 (Xbox 2694, was 1594) and the shell of the goo grinder and the goo converter 25165 (Xbox 2464, was 70). Their vertex shaders were stand-ins, too: 1595 moves the terrain in waves with values this material does not have, 71 does not pass on the normal. 233 and 75 of the PC game compute exactly what the Xbox ones do | in game (Steam Machine, 2026-12-25): floor, goo columns and goo river look right, the grinder was not looked at closely. Offline: 3 files, one material each, all other sections equal; pixel shaders == Xbox in all 8 slots (1.000), vertex shaders == Xbox in all 36 slots that draw colour. Needs a new build plan |
| `tools/shader_role_check.py` | textures of both sides are matched by their use, no longer by their place in the list: PC shaders of the base game often come with another order. On the RC1 data 5 materials are no longer named (26347, 26357, 26359, 26360, 20265) and 3 new ones are (22589; 20773 and 23462 with a wrong texture) | selftest 3 / 3 |

## B340_dlc2streams - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B340_dlc2streams | B339_camerashake + `tools/dlc_streams_add.py fix`: two sound streams of the DLC 2 machine room, the reveal of the second bridge and the music `entering_hellheim(1)`. Script 26727 plays both, they are in pack11 without a name in the Xbox file list, no build had them | offline: 2 new files, no other file changes; of the 60 streams of the DLC packs that the DRMs name, 2 were missing, now 0. Not heard in the game. Needs a new build plan |

## Build plan for B340_dlc2streams - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | `docs/data/install_plan/` makes `B340_dlc2streams` (B335 .. B340, #227): 12 files differ from RC1, three of them are new. The other files, the tables and the exe (`c1f8684555ab4ed9efdf9a43d92fb500`) stay as they are. Build id `8c5c1bef` | offline: RC1 installed into a clean copy of the Steam game and updated to this build, 36 s; `--verify` 570 files OK; every file built again from nothing, 4 min 51 s, the same result; a second install has nothing to do. What was played: `docs/STATUS.md` |

## B339_camerashake - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B339_camerashake | B338_switchglow + `tools/camera_shake_add.py fix`: `camerashakes.drm` with the 21st camera shake, which DLC 2 brings along (pack11). Two movements of the DLC 2 player start it (`doppelganger_casual`, event lists 22272 and 24382); without the file the exe does not find its number and leaves the shake out | in game (Steam Machine, 2026-12-25): the game has 21 shakes, and the new one, started by hand, moves the camera. Not seen started by the two movements. Offline: 1 new file, the PC game's file with one entry and one table more; by the same rule the 20 shakes both files have come out as in the PC game; foreign inputs are refused, wrong words in the result are found. No exe change. Needs a new build plan |

## B338_switchglow - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B338_switchglow | B337_missiontext + `tools/switch_glow_fix.py fix`: the light inside the two switches of DLC 2 goes out again after use (the white glow in the column of the machine room). Its materials, `dlc2_uo_punch_switch` 22844 and `dlc2_uo_capsuleadren_switch` 26589, get their Xbox pixel shaders (2476 / 2473) instead of the PC shader 688, and the PC vertex shader 689 passes on the two colours the Xbox shaders fade the light with: the vertex colour and the fourth row of the bone matrix | in game (Steam Machine, 2026-12-25): the column of the machine room is dark 40 s after the third switch, a capsule switch of the last room is red before and dark 3 s after the hit. Offline: 2 files, in each one material and two new libraries, all other sections equal; both shaders == Xbox in the VM; changed inputs refused, wrong words found. Needs a new build plan |

## B337_missiontext - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B337_missiontext | B336_missionpanel + `tools/mission_text_style.py fix`: title and description on the DLC mission screen look as on the Xbox. The description breaks its lines itself, stands at its old height, and the title is light blue. The hard line breaks of B202 .. B218 and the lowered descriptions are out again: in some languages they left single words alone in a line | in game in German (Steam Machine, 2026-12-25, in one `generalbank.drm` with the dark box of this screen and the hint box of DLC 2): both titles light blue, the text right below. The other five languages not seen. Offline: `generalbank.drm` (24 words of script 104) and six `locals.bin` (texts 456 / 457), nothing else changes; changed inputs are refused, wrong words in the result are found. Needs a new build plan |

## B336_missionpanel - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B336_missionpanel | B335_hintbox + `tools/dlc_screen_panel.py build`: the DLC mission screen has the dark translucent box of the title update behind the picture, the text and the list. The PC script 104 is the one from before the title update and has no box, so everything stands on the scene. The tool (in the repository since B320 as a helper of the script gates) now refuses a script 104 it does not know | in game (Steam Machine, 2026-12-25, in one `generalbank.drm` with the texts of this screen and the hint box of DLC 2): the box is there for both entries, opened from the main menu. Offline: 1 file, only script 104 changes (1264 other sections equal), changed inputs are refused, wrong words in the result are found. Needs a new build plan |

## B335_hintbox - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B335_hintbox | B334_menuquit + `tools/hint_box_port.py fix`: a hint of DLC 2 is the box of the title update with picture, text and "Press A to continue", and the game waits for A. All other hints stay a line at the top right. The title update's script 10 becomes PC script 9, script 21239 (`dlc2data`) is added. The exe has this class since chain stage 7, an exe without it crashes with this file | in game (Steam Machine, 2026-12-25, in one `generalbank.drm` with the box and the texts of the DLC mission screen): a hint of DLC 2 is the box, the game waits, A closes it. A hint outside DLC 2 not seen with it. Offline: 1 file, scripts 9 and 21239, 1264 other sections equal; changed inputs are refused, wrong words in the result are found. Needs a new build plan |

## RC1, first release candidate - Dec 2026 (data B334_menuquit, exe stage 57)

| Part | Content | Status |
|---|---|---|
| Release | Both Xbox 360 DLCs, built on the player's PC from their own files. No kit and no game files in the release. Data `B334_menuquit`, exe `c1f8684555ab4ed9efdf9a43d92fb500`, build id `e4a80f45`. No extras | What was played on this build: `docs/STATUS.md` |
| Documentation | `README.md`, `docs/INSTALL.md`, `docs/STATUS.md` and `docs/TROUBLESHOOTING.md` written for the first release; new screenshots | |

## Installer window: one build instead of two - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Install | Install in the window runs `install_dlc.py --check-inputs` before the build, no longer `--check`, which built every file once more | real install from the window on a clean Steam copy: 567 of 567 files right, step "check" 4 s instead of 2:25 min; the total (8:11 min) is not comparable, another heavy job ran at the same time |
| Title | The title is no longer cut in a narrow window or with a large display scaling: where the whole one does not fit, it says "Tomb Raider: Underworld" (the title bar has the whole one) | self test in every language and three widths |
| Italian | Thirteen texts corrected ("Avanzate", "Rallentato da", "Wi-Fi" ...) | placeholders checked by the self test |

## Audio encoder - Dec 2026 (no build change; #106 step 2)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/mul_audio_nch.py`: `.mul` audio encoded for tru.exe's own IMA decoder `0x5957a0` (nibble 0 ignored, step capped at 8191; `decode_game` model, `encode_game` beam search per block), one channel per Xbox stream as before; channel ranges in `--jobs` processes with the same bytes; `--encoder blind / fsb` keep the old encoders; `check`, `--selftest`. `tools/mul_audio_batch.py --jobs N` spreads the blocks of all files over the processes, Xbox packages from the setting `xbox_dlc_dir`. Docs: ENGINE 18.5, FINDINGS, TRU-Knowledge, PIPELINE | Offline: `--selftest` 30 / 30; `dlc_dungeon_mus_01.mul` (19.6 MB, 6 channels) 70.0 s with 36 processes, 97.9 s with 8 (serial 854.6 s), the same md5 with 8 / 18 / 36 processes as the earlier serial build (1 / 8 / 36 on three more files); under the game decoder model against the Xbox source 54.4 - 59.9 dB (the FSB-order encode of `main`: 16.9 - 23.8 dB); all 93 DLC `.mul` with `mul_audio_batch.py --jobs 36` in 22.1 min, 93 / 93 byte-equal to the earlier serial build; against the B270 kit (91 files, 207 channels) SNR median 43.3 / 42.0 dB, per channel -0.9 .. +4.5 dB; `import_audit.py` 0 missing |

## Converter step 2: audio at install time - Dec 2026 (no build change; #106 step 2, after #140 and #142)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/audio_fill.py` (new): the kit patches build every `.mul` with audio blocks and every DRM whose Wave sections pair with its Xbox DRM with that audio **muted** (`audio` in the manifest: muted md5, Xbox record, SNR of the baseline per channel / Wave); `scripts/install_dlc.py` decodes the player's Xbox streams with ffmpeg (not shipped; `--ffmpeg`, `TRU_FFMPEG`, PATH) and encodes them (`.mul`: `mul_audio_nch.py` encoder `game` of #140; Wave: `wave_convert.xbox_wave_to_pc`); result `exact` (baseline md5) or `audio` (other IMA bytes, every byte outside the audio exact, every channel / Wave at most 1.0 dB below the kit's SNR). Cutscene `.mul` get their silent PC container as patch source (`mulconv`, `lang_variants_build.stub_of` of #142). The installer builds the 80 language files of #142 after the plain files (`--languages`, `--no-languages`); `build_release_kit.py`: kit gate (no `.mul` with audio left unmuted), install test (structure of every audio file, SNR against the baseline audio in `logs/5_audio.tsv`, #142 `check` per language). Docs: DEVELOPMENT step 2, INSTALL (ffmpeg), FINDINGS (XMA decoding is not bit-exact) | Offline, B306_leftovers kit, built on the Linux mini PC and on macOS (the same 24 747 894 literal bytes): literal share 23.38 % (792.1 MB, steps 1 + 3-5) -> 0.73 % (24.7 MB), audio (`.mul` + Wave sections) about 775 MB -> 0.3 MB (`.mul` 0.1 MB, Wave 0.2 MB), what is left is shader libraries 10.5 MB and other DRM sections; PC-literal gate PASS after 4 feedback passes; 91 `.mul` and 17 124 Wave sections in 131 DRMs muted, 0 left unpaired; install test (macOS, 4 workers, 1 699 s with the 80 language files): 483 files + exe, 0 problems, 126 audio files md5-equal to the baseline, 96 with other audio bytes and every other byte exact (SNR against the baseline audio min 22.97 dB, median 56.29 dB), language files 16 / 16 ok-quality in each of EN / FR / DE / IT / ES; Windows (ffmpeg 9.0.2 gyan.dev): 3-file install test OK; `audio_fill.py --selftest` 8 / 8, `lang_variants_build.py --selftest` 0 failed, `import_audit.py` 0 missing. Not played |

## Converter: the installer lays out the finished DRM by rules - Dec 2026

| Area | Change | Status |
|---|---|---|
| Kit | New install-time sources (#106): `musconv` (`tools/mus_convert.py`, music control files), `fieldtyp` (`tools/field_types.py`, byte order by the layout of scripts, materials, data tables and navigation meshes), `layout` (`tools/pc_layout.py`, the whole finished DRM: order, section table, relocation tables, sound sizes, PC copies). The patches only correct single values | offline: self tests; kits of two builds made and installed, every file by md5 |
| Kit | Three optional tables for what the rules do not know: `docs/data/section_orders.json`, `section_numbers.json`, `section_fixes.json`, made from a finished build by `tools/release/section_*_build.py`. They hold kinds, places and numbers, no values of the game. They belong to one build and are not in the repository; the kit builder uses the ones it finds | offline |
| Installer | Reads the new sources; older kits still install. An older installer says that the kit is too new | offline |

## Converter: install-time sources for the kit's remaining literal bytes - Dec 2026 (no build change; #106, after #151)

| Area | Change | Status |
|---|---|---|
| Tools | `scripts/install_dlc.py`: more install-time patch sources, made by the kit builder with the same code: `xtex` takes an Xbox id (`xsid`) for a texture the port renumbered (2226 of the DLC 2 costumes = Xbox 2079 of `doppelganger.drm` / `lara_doppelganger.drm`, converted); `loc` rebuilds `local/locals.bin_NNN` from the player's PC table and the pack11 / pack10 tables (id / index list, wrap widths, zero offsets; no text in the kit); `xraw` adds the Xbox object / unit lists of the packs; `swapmix` adds the Xbox DRM header in PC byte order and a 16 / 32-bit mixed swap of the other sections; `pcshd` adds the 3 PC pixel shaders of the player's archives closest to each shader of a port library (the PC light code the port transplanted), kept per file only where it lowers the literal bytes. `tools/audio_fill.py`: Wave mute version 2 (the FSB4 / sample header muted and written from the conversion, md5-checked; `swapmix` gives the pre-headers). `tools/release/bsdiff_refine.py`: all-zero windows map to the longest zero run of the source (50 KB of `.mul` zeros were literal). `tools/release/pc_copies.py`: the headers of the 3 PC DRMs giving most parts. `docs/data/kit_literal_allowlist.tsv`: new ceilings, every row classed GAME DATA / DERIVED / PORT; FINDINGS "More install-time sources", DEVELOPMENT | Offline, kit B306_leftovers + exe ff579bbe, LAN mini PC (Debian, 2 jobs): literal 2 583 160 -> 1 392 757 bytes (0.08 % -> 0.04 %): texture 699 048 -> 0, locals 65 429 -> 106, Wave 168 858 -> 312, `.mul` 50 384 -> 380, header 24 053 -> 756, general 59 403 -> 440, name lists 5 652 -> 0, shader libraries 1 459 644 -> 1 347 821; literal gate PASS (0 bytes outside); install test (Linux, patches mostly built on macOS) 483 files + tru.exe, 0 problems, verify 564 OK, language files 80 / 80. Nothing played |

## Converter: no game data left in the kit outside the shader libraries - Dec 2026 (no build change; #106, after #160)

| Area | Change | Status |
|---|---|---|
| Tools | `scripts/install_dlc.py`: optional Xbox files (`pack1.000` / `pack2.000` under `--dlc`, `TitleUpdate.000` with the new `--xbox-tu`) as sources of two small parts, with a port-authored fallback recipe in the manifest when they are missing (`fallback`: `loc` without the optional rows, `pad` with the port's rumble entry), listed in the install record. Text 5211 ("The Eitr Stone ...", used by no DLC script) comes from pack1 / pack2 or keeps the pack11 value (empty, "KEIN TEXT", "NO TEXT"); the DLC 1 rumble entry `dlc1_adren_bridge` comes from the title update or is a copy of the PC entry `long_vol3_bridgecollapse`. `tools/release/build_patches_kit.py`: the optional files as sources, the fallback recipes, `loc` matches wrapped strings with end blanks (Italian 457) and checks that a fallback differs from the baseline only in the optional ids; `build_release_kit.py --xbox-tu`. Allowlist rows of `locals.bin_*` and `padshocklib.tfb` removed. INSTALL, FINDINGS, DEVELOPMENT | Offline (LAN mini PC): literal 1 392 757 -> 1 392 527 bytes, game data 230 -> 0; literal gate PASS without the two rows; install test (all optional files) 483 files + tru.exe, 0 problems, verify 564 OK; fallback path checked on the 7 files (only id 5211 / the rumble entry differ). The fallback rumble is not played |

## Converter: the port's shader libraries rebuilt on the player's PC - Dec 2026 (no build change; #106, after #161)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/release/shader_recipe.py` (new) and `scripts/install_dlc.py` `shdr`: every port pixel-shader library of a DRM rebuilt at install time from a recipe: each instruction taken from the Xbox shaders of the DRM translated by `xenos2sm3`, from PC pixel shaders of the player's archives or from a shader rebuilt before it, as it is or with registers / swizzles / write masks changed; `def` constants read from the player's Xbox DRM; the library layout rebuilt, entry hashes recomputed with `f4_build.make_hash` where possible; md5 per library. Stored: 608 bytes of native-fix instructions and 1 222 entry hashes (PORT, evidence in FINDINGS). `patch_audit.py` counts them as part `g` (`shaderglue`); `build_patches_kit.py` PC instruction index; `build_release_kit.py --no-install-test`. Allowlist: shader-library row removed, `shaderglue` row added | Offline (kit on a MacBook Pro M5, install test on the LAN mini PC): shader libraries in the patches 1 347 821 -> 0, kit literal 1 392 527 -> 44 714 B + 10 384 B stored in the recipes (PORT); literal gate PASS; install test 483 files + tru.exe, 0 problems, verify 564 OK, 8 519 s. Nothing played |

## Release kit tools - step 1 of #106 (PC-copy source + gate) - Dec 2026 (no build change, offline)

| Area | Change | Status |
|---|---|---|
| Kit format 3 | `scripts/install_dlc.py` reads the DRM parts the player's own `patch.000` / `bigfile.000` already hold and appends them to the bsdiff source: manifest `pcsec` = archive, entry name hash, spec, part (`h` header, `r` relocation table, `d` section data, `s` byte range), index or offset, size, md5 (our own metadata, no bytes); every part's md5 and every output file's md5 are checked as before. Format 2 kits are still read. `build_old` / `pc_sections` are the same functions in the kit builder and the installer | Offline: RC1 test kit, install test below |
| Kit builder | `tools/release/pc_copies.py` (new): index of every part of every PC DRM (md5, type + section id, type + size) as flat `.npy` arrays memory-mapped by the workers (`pc_parts_<key>`, rebuilt only when the archive list changes), and the plan per file (exact parts, the near part of a section the port edited, the header of the base DRM). `tools/release/bsdiff_refine.py` (new): a literal run that still holds 64+ bytes present in the patch source becomes a zero-delta copy (bsdiff4 format unchanged). `tools/release/parallel.py` (new): one process-pool helper, largest items first, `--jobs auto` = min(CPUs, free RAM / worker peak measured in the last run, scaled by item size); for the patch builder adaptive (each file starts while its estimated peak fits the free RAM, the per-MB cost learned during the run; a dead worker's files run again one at a time). `build_patches_kit.py`: finished files are kept in `OUT/patch_cache/` (outside the kit), so an interrupted build resumes. `build_patches_kit.py`: `--extra-parts`, `--update`, `--no-pc-copy`, `--jobs auto` | Offline: synthetic checks of the rewrite (all-literal patches: every embedded 64+ byte copy moved, the result applies byte for byte); the memory-mapped index gives the same plans as the first (pickle) version on 4 files |
| Gate | `tools/release/patch_audit.py --pc DIR` (the option its old docstring promised): every literal stretch of 64+ bytes equal to the PC archives' content (every entry, DRMs decompressed) is listed with its PC location; 128+ bytes fail (exit 1); also the literal share and the PC-copy share; `--jobs`, `--fail-fast`. `build_release_kit.py` runs it as step 4 and, when it fails, feeds the PC ranges it found back to those files and patches only them again (at most 4 passes, stop when a pass does not halve the failing bytes) | Offline: FAIL on the RC1 kit of the old format (`--fail-fast`), PASS on the new kit (0 bytes in 128+ stretches; 52 269 bytes in 64..127-byte stretches, reported only) |
| RC1 rebuild | B306_leftovers + exe `ff579bbe` rebuilt into a test kit (not published): literal share 38.06 % -> 28.55 % (1 306.6 MB -> 980.0 MB carried in the patches, 326.6 MB less); 838.6 MB of DRM parts referenced from the player's PC archives (24.4 % of the output) | Offline: install test (`scripts/install_dlc.py` into a scratch game folder, then `--verify`): 484 installed files + `tru.exe` compared by md5 with B306 + exe `ff579bbe`, 0 problems |

## Release kit tools - steps 3, 4 and 5 of #106 (install-time conversions, PC original) - Dec 2026 (no build change, offline)

| Area | Change | Status |
|---|---|---|
| Step 5 | `tools/release/map_sources_kit.py` `PC_ORIGINAL`: `l3_main_bedroom.drm` (a converted base-game unit no DLC unit refers to) leaves the kit; the manifest lists it under `pc_original` with the md5 of the player's copy in `bigfile.000`, `scripts/install_dlc.py` checks that copy and writes nothing to `mods/`; `build_patches_kit.py` stops if the file comes back as a patch, `build_release_kit.py` kit gate and install test check it | Offline: install test, the file is absent from `mods/`, the player's copy md5 `38cc3138` checked. **Not played**: needs one in-game check (Croft Manor bedroom of the base game with the port installed) |
| Step 4 | `scripts/image_convert.py` (new, the core of `tools/raw_image_convert.py`): every menu image gets the player's Xbox image converted at install time as patch source (`img`); the Xbox copy whose conversion is byte-equal to the baseline is chosen (`dlc_outfit_costume_n`: pack10 copy, flags word 0x10 instead of 0x70 in pack11, same pixels); kit gate: every image byte-equal | Offline: 38 / 38 byte-equal, literal 16.9 MB -> 0, install test md5 = baseline |
| Step 3 | `install_dlc.py` `section_aux` (`conv`): the animation, render mesh and terrain sections of each Xbox DRM converted at install time by `tools/convert_generic.py` / `mesh_convert.py` / `terrain_convert.py` (tables pinned: DEC3N from `docs/data/mesh_tables.json`, synthetic vertex format hashes, no terrain Y-hash table, ids not remapped) join the patch source; `build_patches_kit.py --no-conv` for comparisons | Offline: B306_leftovers + exe `ff579bbe`, one clean `build_release_kit.py` run (mini PC, 2 jobs, 3 h 25 min): literal share 28.55 % -> **23.25 %** (787.9 MB), rendermesh 176.8 MB and animation 8.9 MB -> < 0.05 MB each, 259 DRMs with `conv`; PC-literal gate PASS after 4 feedback passes; install test 483 files + `tru.exe`, 0 problems |
| Audit | `tools/release/patch_audit.py --baseline DIR`: literal bytes by DRM section type | Offline |

## Converter steps 6 and 7: translated shaders, the other DRM sections and the literal gate - Dec 2026 (no build change; #106 steps 6, 7, after #149)

| Area | Change | Status |
|---|---|---|
| Tools | `scripts/install_dlc.py`: three more install-time patch sources of an Xbox DRM, made by the kit builder with the same code: `swap` (every other section through `convert_generic.convert`, ids not remapped, relocation tables converted, plus the data with 16-bit words swapped), `shd` (every Xbox pixel shader translated by `work/ws/shader4/xenos2sm3.py` + `sm3asm.py`, Xbox registers, boolean constants unset / 0 / 1; only where the baseline has shader libraries that are no PC copy), `xtex` (texture sections taken from another Xbox DRM or re-encoded, recorded only when byte-equal: 6549, and 6610 through `tex_convert.luma_alpha_dxt5`, moved there from `web_cutout.py`). `patch_audit.py`: `--sections`, and the literal gate `--allowlist` / `--literal-limit`; `build_release_kit.py` runs it as step `4z_literal` with `docs/data/kit_literal_allowlist.tsv` (17 rows, each with its byte ceiling and reason; default 0 bytes outside). Docs: FINDINGS (the port's shader libraries are not replayable; sources of the other sections and textures), DEVELOPMENT | Offline, B306_leftovers kit + exe ff579bbe on macOS M5 (4 jobs): literal share 0.73 % (24.7 MB, #149) -> 0.08 % (2.58 MB); shader libraries 10.48 -> 1.46 MB, general / collision mesh / DTP / script / material / relocation tables 10.4 MB -> 0.09 MB, texture 3.56 -> 0.70 MB (2226 only); PC-literal gate PASS after 1 feedback pass; literal gate PASS (0 bytes outside the allowlist; harness checked: a ceiling 902 bytes lower fails with exactly those 902 bytes); patches 822 s; kit 27.3 -> 14.1 MB; install test (4 workers, 1 531 s with the 80 language files): 483 files + exe, 0 problems; the new sources cost 25 CPU-s at install time (swap 3 s for 289 DRMs, shd 20 s for 94, xtex 2 s for 13). Not played |

## Developer tools: data gates in one run, native diff, less memory - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/gates.py` (new): 32 data gates on a tree in one run, one DRM at a time, base proofs and results kept by content. `tools/trudev.py` + `tools/native/` (new, optional library, uses libsais): bsdiff patches of `build_patches_kit.py`. `tools/zblocks.py` (new): CDRM blocks compressed on threads. `tools/diskdict.py` (new): large tables read from disk. `typed_family_fix.py`: 6.9 GB of memory -> 1.6 GB. `tools/native/vcenv.cmd` (new): compiler environment kept for plugin builds | Offline, Windows laptop with 6 cores and 7 GB of RAM. All gates on B322: 3 038 s one after another (other jobs running) -> 450 s from an empty cache with 2 workers (948 s of processor time, 3.3 GB peak); B325 after it (24 changed files) 46 s; the same tree again 2 s. On B282 (28 of the 32 gates report findings): 2 641 s -> 123 s with the base proofs kept. Exit codes and findings equal to the tools run one by one on B322 and B282, and on a B322 tree with three old files put in (8 gates). Diff of 5 DRMs 407 s -> 89 s, same bytes as `bsdiff4`; CDRM encoding of 68 MB 7.7 s -> 1.6 s, same bytes |

## Installer: the question for the Xbox files is asked again - Dec 2026 (installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | Guided mode: Enter, a wrong path or a folder without the needed files no longer ends the installer. It says what is missing and asks again (`q` leaves). A path in quotes works, as the Explorer copies it. `TitleUpdate.000` is in the list of files and is asked for here when the build plan is used, no longer only by the check after it | Self test on Windows (Enter, wrong path, empty folder, quotes, `q`, no more input) |
| Installer | `install_dlc.py --modloader`: ModLoader goes into the game folder after every check, before the build. A stop at the checks said that nothing was changed, but ModLoader was there already | A run with an unknown `tru.exe`: stops, the folder is unchanged |

## Installer: the content of a kit decides whether it is installed - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | "Already installed" is decided by an id over the md5 of all finished files, not by the name of the build. A new kit with an old name is installed, and only the files that differ are built. Records of older installers are compared by content once | offline: `tools/release/test_build_id.py`, self tests of the installer |

## Installer: a build plan in the repository can take the place of the kit - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | With `docs/data/install_plan/` in the repository the installer, the guided mode, the setup check and `build-copy` need no kit: every file is made from the player's own files by rules, places and the port's own numbers, and checked by md5. Without a plan the kit is used as before. No plan is added here: it belongs to one build | offline: `tools/release/test_install_plan.py`; the way was used for a whole install of the fork's build (574 files, kit folder locked) |
| Tools | `tools/release/install_plan_build.py` makes the plan from a kit; `tools/install_plan.py` reads it. `MD5.txt`, a list the port wrote, is left out; any other ready-made file stops it with its name | offline |
| Installer | Before the build every archive entry that is needed is compared by md5 (0.9 s): another version of a file is named before anything is written. "Nothing to do" no longer when a costume pack or the title update came later. Left-over stage folders are named | offline |
| Installer | With a build plan that makes files from the title update a missing `TitleUpdate.000` stops the installer at the start of the checks, with the name of the file and where it belongs (before: after the build of the other files). With a kit nothing changes. `docs/INSTALL.md` no longer calls it optional for an install without a kit | offline: `tools/release/test_install_plan.py` |
| Tools | `tools/release/install_plan_build.py` also looks at PC sections with another number that are nearly the same, `tools/release/section_fixes_build.py` at the other places of the Xbox section. Values of the game found this way are kept as places, not as numbers: decimal numbers in the plan 30 -> 18, in `section_fixes.json` 235 -> 26 | offline: self tests; the plan of one build made again, all 486 files by md5, same build id |
| Tools, docs | `tools/release/make_build_plan.py` runs all steps from a finished build to the plan with one command; `docs/BUILD_PLAN.md` says when a new plan is needed and what to check before the commit, `AGENTS.md` points to it | offline: self test |

## Installer: end credits without RAD Video Tools, on every system - Dec 2026 (DLC files unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | `scripts/bink_write.py` (new): our own Bink 1 writer, Python and numpy. `scripts/credits_convert.py` makes both credits movies with it; every install does this at its end, no option needed (`--no-credits` leaves them out). RAD Video Tools and the 1.5 GB of work files are gone, `--rad` too. Without a `.wmv` the credits of the main game are copied, so that a chapter can be finished. The movies go into the movies folder that is there (`Movies`): on Linux a second one, `movies`, hides the game's own movies. A second folder that is there already is joined into the first: only the credits movies move, it is removed only when it is empty | Offline: both movies decoded to the end by the game's own `binkw32.dll`; picture 67 dB, sound 27 dB against the `.wmv`; both in 155 s on a 6-core laptop with the game open. Self test pass. Not yet seen in the game. Steam Machine: whole install 162 s, 35 s of it for both movies; folder name checked with Proton's wine, joining two folders in five cases with the real movies |

## Installer: end credits play with ModLoader's `binkw32.dll` (#214) - Dec 2026 (DLC files unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | The end credits showed broken blocks in the game. `scripts/bink_write.py` put several rows of equal block types into one count. The game's own `binkw32.dll` and ffmpeg read that, but the game loads ModLoader's `binkw32.dll`, which holds a newer player with room for one row. Now each row has its own count; the movies are 2 to 3 % larger. Movies made before must be made again: `--redo-credits` | Offline: both whole movies with both dlls, all 24 452 frames equal to ffmpeg's to the last bit, sound tracks whole; the old DLC 2 movie with ModLoader's dll is wrong in all 12 181 frames. Self test with a new check of the rows. Not yet seen in the game |

## Installer: a Steam Deck or Steam Machine from a PC over ssh - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | `scripts/tru_platform.py`: has the game run once on this device, its hardware, an estimate of the build time, where to build; export and import of a finished build with md5, every replaced file kept | self-test; used on a Steam Machine from the fork |
| Installer | `scripts/tru_remote.py`, `tru_recv.py`, `tru_net.py`: `quickcheck`, `copy` (md5, resume), `state`, `finish`, `install` (the device builds itself) and `pc-copy` (the PC builds) over ssh | self-test with a made-up ssh and device; used on a Steam Machine from the fork |
| Installer | `scripts/tru_login.py` (new): first login with user and password, a new device is shown with its fingerprint first; the installer can set up a key of its own, so the password is needed once. The password is never stored | self-test; fingerprint and the way of the password with a real Steam Machine, not yet a login with the right one |
| Installer | The player's own unlocked exe goes to the device once, as `tru.exe.unpacked.exe`, only when none is there: without it the device could not raise its `tru.exe` to a new stage by itself | offline with the real exes: stage 53 to 54 without clang; no real device |
| Installer | `scripts/tru_awake.py`: a build keeps the device awake (systemd lock, Windows execution state); nothing in the power plan is changed | self-test; real runs on a PC |
| Extras | Registry values of an extra are set in the Proton prefix of the game (`scripts/tru_proton_reg.py`); a build for another device only notes them, its import sets them there | self-test; once on a copy of a real prefix |
| Installer | The setup check says what a build converts with: the native library or numpy | self-test |

## Installer: tru.exe from the player's exe and the patch catalogue - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/exe_from_catalogue.py` (new) builds an exe of the chain from the player's exe, `docs/data/exe_patches.json` and `docs/data/exe_range_recipe.json` (new, written by `tools/exe_range_recipe.py`): 17 147 bytes the port wrote, references with md5 for code and tables that come from the player's exe; 96 bytes come from the player's `pack11.000`. Input: Steamless output with default options or `--realign`, or the GOG exe | `--selftest` 19 / 19 each; 20 / 20 chain profiles with the md5 of the hash list. No clang needed |
| Installer | `install_dlc.py` makes the port's `tru.exe` this way, in memory, and writes it only with the md5 the kit names. A kit's own exe patch stays the fallback for an exe the catalogue does not know. The Steamless output of the default options is accepted now. Clear stops before the build: damaged `tru.exe.unpacked.exe`, wrong `--exe-source`, changed GOG exe, no `pack11.000`, a kit newer than the installer | Steamless output (both kinds) and GOG exe give stage 52 `c2b13f5f` in under 1 s. Whole install as a new player: exit 0, `--verify` 575 files OK, `--restore` gives the start state back. The exe has the md5 that was played before; this install was not started as a game |
| Release | `build_patches_kit.py` / `build_release_kit.py` write no exe patch when the target md5 is in the catalogue (kit format 4: md5, size, profile). `--exe-only` renews only the exe entry of a kit, `--exe-check EXE` builds the profile once. `patch_audit.py`, `kit_inspect.py`, `kit_rebuild.py` read such an entry | `tools/release/test_exe_entry.py` 15 / 15 |
| Docs | `docs/INSTALLER.md` "Where tru.exe comes from"; `docs/INSTALL.md`, `README.md`, `docs/DEVELOPMENT.md` follow. The installer of the B289 release takes only the Steamless output with "Realign sections"; both player texts say so now | - |

## Installer: exe recipe up to stage 53 - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | `docs/data/exe_range_recipe.json` has the profile `b323` (stage 53 heap512), so a kit or a build plan can name it and the installer makes it from the player's own exe | offline: it comes out with the md5 of the exe chain; a test fails when the newest stage of the catalogue has no recipe |

## Installer: exe recipe up to stage 57 - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | `docs/data/exe_range_recipe.json` has the profiles `b328` (stage 54 animcap), `b330` (stage 55 releasewalk), `b331` (stage 56 approach) and `b332` (stage 57 grenade), so a kit or a build plan can name it and the installer makes it from the player's own exe. The new section `.tuanm` has no bytes in the file, so the profile needs no new range | offline: the md5 of the exe chain comes out of the Steamless output with and without `--realign` and of the GOG exe |

## Installer: ModLoader, missing tools, update check - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | `--modloader [FILE]`: ModLoader v1.2 into a game folder that has none, from a given file, the cache or its GitHub release, used only with its SHA-256. The game's own `binkw32.dll` is kept under a new name | self-test with a made-up release; the real release downloaded, put into a copy of a game folder and taken out again; not started in the game |
| Installer | `--fetch-tools`: a missing ffmpeg (Windows, Linux) or Steamless (Windows) as a fixed release, SHA-256 checked, into `build/tools`. With Steamless there the installer unlocks a copy of the Steam `tru.exe` itself. Nothing is downloaded without the option or the one question of the wizard | self-test with made-up archives; the three real releases downloaded, SHA-256 right; ffmpeg with the XMA1 decoder on Windows and in a Debian container; not on SteamOS |
| Installer | `scripts/tru_update.py` compares the installer and its extras with a small feed. The feed is not published yet; until then nothing is asked or shown. `tools/extras_manifest.py` writes the list of the extras | offline self-test |
| Installer | `--extras-only` together with `--no-extras` gives a message; it ended with a Python error | self-test |

## Installer: native kernels, shared results, one queue - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | `tools/native/trufast.c` with `tools/trufast.py` (new, optional library): the `game` audio encoder and decoder, the Wave encoder and decoder, texture untiling, DXN to DXT5, inflate and deflate (libdeflate 1.27, source and license in `tools/native/libdeflate`). AVX2 only when the CPU has it. Without the library the Python / numpy code runs as before | `python -I tools/trufast.py --selftest`: 33 / 33, the kernels give the bytes of the numpy code |
| Installer | `tools/run_cache.py` (new): the worker processes share conversion results for the length of one run (17 124 Waves are 2 037 different ones); the folder is removed at the end | `--selftest` 7 / 7 |
| Installer | `scripts/install_dlc.py`: DLC files and language files in one queue, the long ones first, never more big files at a time than fit into the free RAM. This replaces the 800 MB per worker rule | Offline, 6 cores, 7 GB RAM: whole install (483 files and 80 language files) 193 s, all 563 files with the content of the reference install, same `tru.exe`; at most 1.9 GB for all processes. Small kit (22 + 80 files): 36 s, `main` 688 s, same content |
| Installer | A stopped install also goes on with its finished language files. What a stopped run left unfinished is removed from the stage folder before it is built again (it may be a hard link to a file in `mods/`) | Offline: stopped after 68 of 102 files, resumed, same content; the installed files stay as they were |
| Installer | DRMs are packed with libdeflate (same content, other bytes). `--reference-zlib` packs with zlib level 9 as the reference build does; the kit builder's install test uses it | Offline |
| Tools | `tools/native/test_trufast.py` (new): the library against the Python code, with the full search as the reference and the cases without a library. `trufast.py --selftest` compared the textures with `tools/tex_convert.py`, which has no native code; it takes `scripts/tex_convert.py` now | Windows: 30 / 30 and 34 / 34 |

## Installer: the native library from a release - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | `scripts/tru_native.py` and `docs/data/native_library.json` (new): the guided mode offers the ready-made native library of a release, downloads it after a yes, checks size and SHA-256 and runs its self test. A library that is here and loads is never replaced. No release is named yet, so nothing is offered | `--selftest` 21 / 21; real files from a web server on the same machine: Windows and Steam Machine |
| Tools | `.github/workflows/native-library.yml` (new, reads only; by hand, and in a pull request that changes the library): builds the Windows and the Linux file, runs the self tests, shows the commit and the SHA-256 | the Linux build in Debian 12 gives the same bytes on a PC; the first run on GitHub is the one of its pull request |
| Docs | `docs/INSTALLER.md` "Native library": what the player sees and how a release pins the files. `docs/DEVELOPMENT.md`: libdeflate in the credits | |

## Installer: the release offers no extras - Dec 2026 (installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | RC1 is the DLC alone. `OFFERED` in `scripts/tru_extras.py` names the extras a release offers and is empty: the guided mode has no extras step, `--list-extras` says so, no extra is installed by default. `--extra <id>` still installs one by name, and an installed extra stays visible | Offline: self tests of `tru_extras.py`, `tru_wizard.py` and `tru_setup.py` (194 checks) pass |

## Installer: the guided install builds every file once - Dec 2026 (installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | Before an install the guided mode ran `--check`, which builds every file, and then the install built them again. It now runs the new `--check-inputs`: Xbox files, game archives, the way to `tru.exe`, tools and extras. The build is made beside `mods/` as before and goes live only when every file is right | Self test: one build per install, a changed pack still stops before it. Real run on a clean game copy with no tools on the PC: 567 files right, build 365 s, about 6.5 minutes in all with the downloads |
| Texts | `README.md` and `docs/INSTALL.md` say that the installer downloads the missing tools after one question; the messages no longer speak of a kit | Self tests of the wizard, the check, the tools, ModLoader and the extras pass |

## Installer: setup check, problems before the build, install_dlc.py fixes - Dec 2026 (installed content unchanged, DRMs packed with zlib level 6; on top of #156, #159, #162)

| Area | Change | Status |
|---|---|---|
| Installer | `scripts/tru_setup.py` (new, standard library, read only): `check` finds the game (Steam, GOG, SD cards), names every exe of the folder by md5, checks the install record, a running game, the Xbox files (plain folder or Xenia layout), Python modules, ffmpeg with XMA, extras. Text in English, German, Italian or JSON (`tru_setup/1`); verdict NOT READY / READY AFTER SETUP / READY. `build-copy` builds into another folder and lists what to copy. Launchers: first word `check` / `build-copy` | `tru_setup.py --selftest` 166 checks (synthetic trees, no game data). `check` was run on a Windows PC, a laptop, a Steam Deck and a Steam Machine |
| Installer | `scripts/install_dlc.py`: the way to the kit's `tru.exe`, the kit manifest, numpy and ffmpeg are checked before the build. Before, a missing way was only said after it | Steam Deck with the Steam exe and no Steamless: stop after 2.8 s instead of 12 min; laptop with an older port exe and no clang: 2.6 s instead of 19.5 min |
| Installer | `scripts/install_dlc.py`: a running game stops the install; the first backup stays the way back over several updates; `--restore` reports a missing exe backup as a problem (exit 1); the same kit again = "nothing to do"; a stopped install goes on with its finished files; files already right are not built again | Offline on copies of a game folder: install, update, restore, missing backup, folder names with spaces and umlauts |
| Installer | `scripts/install_dlc.py`: one process per physical core as far as the free RAM goes, longest files first, every packed DRM with zlib level 6 (checked by its content, `raw_md5`), seconds per phase in the log (`--timing FILE`), one line per texture or section a converter left out | Whole install, 18-core PC: 574 files with the content of the build before. A DRM packs 3 - 4.5x faster and is 0.8 % larger |
| Installer | `scripts/install_dlc.py`: an Xbox package the kit's files are made from and that is not there is named before the build. Workers by free RAM: 800 MB each and 512 MB left free | Kit that needs an unknown package: stop after 3 s instead of 25 min. Whole installs: all processes together 2.8 GB with 3 workers and 3.9 GB with 6; 572 / 572 files with the content of the reference build |
| Tools | `tools/exe_migrate.py` (new): the shortest way from the md5 of a port exe to the kit's exe over `docs/data/exe_hash_list.tsv`; runs the stage scripts on copies and checks the md5 after each | `--selftest` 26 checks; stage 49 -> 52 in 3.2 s |
| Installer | One log file per run (`scripts/run_log.py`); `install.ps1` hashes and unzips with .NET (`Get-FileHash` was not available in a tester's PowerShell 5.1), checks the venv by importing its modules and keeps a trailing backslash in a folder name | `run_log.py --selftest`; the launchers were run on Windows, a Steam Deck and a Steam Machine |
| Installer | `tru_wizard.py --selftest`: the synthetic kit files carry `size`. The converter stack sorts by it, so the self test of #156 fails once both are merged | `tru_wizard.py --selftest` pass |

## Installer speed - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/mul_audio_nch.py` (proposal on top of #140, = #158): beam search with unique integer keys + `np.partition`, back pointers, exact window pruning (`HALF`), `threads=`; `scripts/install_dlc.py`: encode threads on the CPUs `--jobs` leaves free, language files on every CPU, progress line with the time left; `tools/audio_fill.py`: Waves decoded by one ffmpeg per 48, FSB encode / SNR in one pass; `LazyCdrm` for `pc_sections`; zlib level 6 for DRMs whose audio was re-encoded | Offline, Windows laptop (Ryzen 5 4500U, `--jobs 3`): full install 14 715 s -> 5 355 s (files 11 644 -> 4 517 s, language files 3 056 -> 822 s), final check OK, 210 files re-encoded as before, peak private RAM 2.6 GB; encoder 2.4x per core with SNR equal to 0.01 dB; Waves and `pc_sections` same bytes as before; selftests 0 failed / 12 of 12 |

## Installer: the window - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | `scripts/tru_setup_gui.py` (Tk), started with `install.bat gui` / `./install.sh gui`: game, Xbox files, this device or one over ssh, end credits, extras, one status line, Install; every step with its time, progress and what is left. English / German / Italian, light / dark. It has no install step of its own, it starts the setup check, `install_dlc.py` and `tru_remote.py` | self-test builds every part hidden in every language; used on a Windows PC from the fork, not on Linux |
| Installer | The settings of the window are `gui_` keys in `trudlc.settings.json`; the other keys stay as they are, the file before is kept | self-test |
| Credits | The window has one tick for the end credits, on every system (`--no-credits` without it), and says when the Xbox movies are missing and the credits of the main game stand in | self test |
| Installer | `scripts/tru_device_dialog.py` (new): "Connect a device" straight from the main window, with user and password or a key file; the QuickCheck starts by itself | self-test, pictures of the window; not yet a login with the right password by hand |
| Installer | `scripts/tru_tools_box.py` (new): the section "Tools" of the window: ffmpeg, Steamless, the native library and ModLoader, there or missing, a tick for each with size and source, "Install now". A tool without its tick is not downloaded by the install either | self-test with made-up downloads; ffmpeg and ModLoader fetched for real on a Windows PC |
| Installer | Downloads of missing tools are a step of their own in the list. The last device (address, user, port, path of the key, never a password) is remembered in the work folder of the installer, so a newer release knows it. A build for a device that has both end credits does not make them again | self-test |

## Kit without port shader instructions, sources by field type - Dec 2026 (kit format; installed bytes unchanged; on top of #162)

| Area | Change | Status |
|---|---|---|
| Installer | The Xbox vertex shaders of a DRM are translated on the player's PC too (`work/ws/shader4/xenos2sm3_vs.py`, new, on the pixel-shader translator) and join the instruction pools of the `shdr` recipes (`xvs`). The constant registers come from the player's own `pc-w\shaderlib.drm` | 5 312 vertex shaders of 33 DRMs give the bytes of the research translator. Whole install + 3 s |
| Release | `shader_recipe.py`: vertex-shader pools, entry-hash rules, and an instruction whose counterpart differs in register type or source modifier may be used where nothing closer is found | Stored shader bytes of a kit of the fork's played build 33 872 -> 512 (hashes only), ceiling 10 384. `test_shdr_pools.py` |
| Installer, release | `swaptyp` (`tools/typed_swap.py`, new) takes the place of `swapmix`: collision meshes, pointers, section ids and name streams in the byte order of their field type instead of a guess per word. Every `.mul` with audio gets its silent container from the installer (`mulconv`, before only cutscenes) | Correction bytes in the patches 5 120 554 -> 1 374 630. `test_typed_swap.py` |
| Release | More sources: DTPs of the costume packs by a 2-bit order mask (`dtpmask`), the title update's `generalbank.drm` (`xdrm`), language files left to the installer (#142), costume packs as optional sources. A file whose costume pack is missing is left out and listed. `manifest.json` has no indentation | Kit 117.3 -> 23.3 MB; 494 of 494 kit files have a source. `test_dtpmask.py` |
| Tools | #161 text tables: rows of an optional file that is missing are left out of `ids` too; unwrapped descriptions are a `loc` row | `test_loc_recipe.py` |
| All | Kits with `swapmix` and without `xvs` still install. An older `install_dlc.py` stops before it writes anything: "This kit needs a newer install_dlc.py (unknown patch sources: ...)" | Whole install on an 18-core PC: `--verify` 575 files OK, 574 / 574 files byte-equal to the install of the kit before. Offline; the files are the ones already played |

## Language tracks - Dec 2026 (no build change; #106 step 2, after #140)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/lang_variants_build.py`: the 80 language files `<name>.mul_001 / _002 / _004 / _008 / _016` (EN / FR / DE / IT / ES) of the 7 DLC cinematics, the 5 DLC 1 radio lines and the 4 doppelganger lines, built from the player's Xbox packages (setting `xbox_dlc_dir`) with `mul_convert` / `music_convert` and the encoder of #140, blocks of all files over `--jobs` processes; gate `docs/data/lang_variants_md5.tsv` (md5, else container md5 + SNR under the game decoder model); no `_032` / `_2048`; `check` for a mods tree or the game's mods folder, `records`, `--selftest`. Docs: ENGINE 18.6, FINDINGS, TRU-Knowledge, PIPELINE | Offline: `--selftest` 16 / 16; all 80 files with `--jobs 36` in 485.1 s, 80 / 80 md5-equal to the list and to the files of our earlier build installed in the game (`check --installed` 80 / 80); four files with 1 / 8 / 36 processes: the same bytes (330.4 / 50.9 / 39.1 s); quality gate on real data: a changed PCM gives ok-quality, the cap-blind encode DIFF (DE intro 11.1 / 9.6 dB against the listed 21.1 / 18.0 dB); `import_audit.py` 0 missing, `path_audit.py check` (#139) 0 new paths |

## Path audit - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/path_audit.py` + `docs/data/path_audit_baseline.json`: every path written into the sources of `tools/`, `work/ws/` and `scripts/` (`/path/to/` placeholders, drive letters, home folders, absolute paths, `pc/` / `out/` / `mods/` relative to the current folder), each with the key of `tools/settings.py` that should replace it, and whether the file imports `settings`; `check` fails only on paths that are not in the baseline (gate for new tools); `docs/DEVELOPMENT.md` "Paths", `AGENTS.md` workflow step 7 | Offline: `--selftest` 16 / 16; on `main` (7d06a81d) 1 055 files, 575 with fixed paths, 1 484 fixed paths (`tools/`: 286 files, 72 / 209); `check` against its own baseline exit 0, with a new path in a copy exit 1; `import_audit.py` 0 missing |

## Shell scripts always LF - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Repository | `.gitattributes` (new): `*.sh text eol=lf`, nothing else (no `* text=auto`). The index already holds every `.sh` with LF, but a Windows clone with `core.autocrlf=true` (the Git for Windows default) writes them with CRLF, and a folder copied from there to Linux or a Steam Deck stops with `/bin/sh^M: bad interpreter` or `set: -: invalid option`. An older Windows clone gets LF copies with `git rm --cached -q -- '*.sh'` and `git checkout HEAD -- '*.sh'` | Offline: `git ls-files --eol '*.sh'` shows `eol=lf` for all 6 scripts, no index content changes. Fresh clone with `core.autocrlf=true`: 0 CR bytes in the scripts, 6 of 6 with CR before |

## Build plan for B334_menuquit, and a quick way to update a plan - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | `docs/data/install_plan/` makes `B334_menuquit` (#217): `generalbank.drm` has new lines, the other 485 files and the exe (`c1f8684555ab4ed9efdf9a43d92fb500`) stay as they are. Build id `e4a80f45` | offline: install into a clean copy of the game 4 min 25 s without the end credits, `--verify` 567 files OK; the menu itself was played by LukasKurthRocks (#217) |
| Tools | `make_build_plan.py --update`: only the files whose md5 is not the one of the plan are built, their lines are replaced. Refused when the tables or the game files are others, or when a file left the build. The indexes of the game archives are kept for the next run (`--index`) | offline: one changed file 50 s, the first run with the indexes 17 min, before 98 min; the same plan byte for byte twice; at the end every md5 of the plan is compared with the build; self tests |

## B334_menuquit - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B334_menuquit | B333_startscene + `tools/menu_ring_quit.py fix`: generalbank script 7 (ring menu) has QUIT GAME on the free position at the bottom, in the main menu and in the pause menu, and DOWNLOADABLE CONTENT on slot 7 in both, as on the Xbox. The main menu had no QUIT GAME since B90, the pause menu got its own back in B132 | offline: 1 file, only script 7 changes (1264 other sections equal), a changed input is refused, a wrong word in the result is found. The same script 7, byte for byte, is in a fork build that was played. This file itself not started. Needs a new build plan |

## Installer: the build plan of B333_startscene - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | `docs/data/install_plan/` and the three tables `docs/data/section_orders.json`, `section_numbers.json` and `section_fixes.json`, made with `tools/release/make_build_plan.py` from the finished build `B333_startscene` with exe stage 57 (`c1f8684555ab4ed9efdf9a43d92fb500`). Build id `8026b299`, 486 files. The installer now needs no kit | offline: fresh install without a kit into a copy of the game in 5 min 53 s (6-core laptop, native library), `--verify` 567 files OK, every file has the content of the build except 210 with sound encoded on the PC; not started as a game |

## B333_startscene - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B333_startscene | B329_comparedwords + `tools/start_scene_restore.py fix`: script 25699 (opening scene of the DLC 2 ceremony room) back to the Xbox code in `dlc2_ceremony_room`, `dlc2_hall_ceremony_goo`, `dlc2_hall_machine_ceremony` and `dlc2_treasure_room_cine`, words `+0x9e0`, `+0xa60`, `+0xa64`. They were the workaround fix259 for the missing message 103, which the title update script of B320 sends. With both the game crashed when the room was entered from `dlc2_hall_machine_ceremony` before the scene had played | offline: selftest 6 / 6, 4 files changed on a rebuild of B329, `scan` of the result clean. In game (2026-12-24, Steam Machine, Proton, a rebuild of B329 with the four files): the way that crashed runs, the first visit from the end of Yggdrasil plays its scene. The end scene (`dlc2_treasure_room_cine`) not played |

## B332_grenade - Dec 2026 (exe only; number provisional)

| Build | Change | Status |
|---|---|---|
| B332 exe | B331 exe (stage 56 `approach`) + exe chain stage 57 `grenade` (`work/ws/stage_grenade/patch_grenade.py`, catalogue entry `ours.grenade`): a grenade, spear or dart no longer touches its own thrower or the equipment the thrower carries. Against the sticky grenade that stays in the air next to Lara's hand while the golden shotgun is on her back. Site `0x48d1bf` in the projectile filter, 60 bytes in `.tucmb`, bit 26 of its mask. Own protection, the title update has the same code as the PC. md5 `c1f8684555ab4ed9efdf9a43d92fb500` | offline: `check_grenade.py` 42 / 42, `emu_grenade.py` 15579 / 15579, gates of the stages 39 / 43 .. 46 / 48 / 49 / 52 .. 56 on the new exe; played 2026-12-24 (Proton, DLC 1, two throws with the golden shotgun on the back: both 14.2 m away) |

## B331_approach - Dec 2026 (exe only; number provisional)

| Build | Change | Status |
|---|---|---|
| B331 exe | B330 exe (stage 55 `releasewalk`) + exe chain stage 56 `approach` (`work/ws/stage_approach/patch_approach.py`, catalogue entry `ours.approach`): the step limit of the melee approach `0x647080` counts per 1/30 s as in the title update, not per picture. Above 30 fps enemies moved too far per second during a melee attack: the pounce of the DLC 2 yeti ran at 5689 units per second at 60 fps instead of 2845. Two bytes (`0x647157`, `0x64715e`), no section, no mask bit; nothing changes at 30 fps. Found by Sevastopol2269 (#163). md5 `b1b592f5603fd872095443edb3bd6e66` | offline: `check_approach.py` 9 / 9, `emu_approach.py` 15 / 15, gates of the stages 39 / 43 / 49 / 52 .. 55 on the new exe. In game (2026-12-24, Steam Machine, 60 fps, the two bytes switched on in memory of another exe): one long pounce of `yeti_thrall_dlc2_` about 5660 units per second without and about 2900 with them, it still attacks. This exe not played; other enemies not checked |

## B330_releasewalk - Dec 2026 (exe only; number provisional)

| Build | Change | Status |
|---|---|---|
| B330 exe | B328 exe (stage 54 `animcap`, after #187) + exe chain stage 55 `releasewalk` (`work/ws/stage_releasewalk/patch_releasewalk.py`, catalogue entry `ours.releasewalk`): the render device deletes its released resources by index. Against the crash at `0x47abb7` while the area loads again after a death in the DLC 1 water area: the list of released resources grew while it was being deleted, and the loop went on in the freed buffer. 45 bytes in place, no section, no mask bit. Own protection, the Xbox game has another list there without the fault. md5 `d65cfb6295763611d09e2ce53b6b0797` | offline: `check_releasewalk.py` 21 / 21, `emu_releasewalk.py` 1008 / 1008, gates of the stages 39 / 43 .. 46 / 48 / 49 / 52 .. 54 on the new exe; the same 45 bytes played on another exe (fork build `4acbeb10`, 2026-12-23), this exe not played |

## B329_comparedwords - Dec 2026 (data; number provisional; offline)

| Build | Change | Status |
|---|---|---|
| B329_comparedwords | B326_matlanes + `tools/compared_words_fix.py fix`: 64 single words in 19 DRMs. Two conversions of the same Xbox files were compared; the comparison gave the places, the user's own base game decides what belongs there. Data tables (19 words): a list of ten records and five more words of `doppelganger_casual`, one word each of `dlc1_uo_water_wheel`, `fx_waterwheel_fsfx`, `dlc2_uo_goo_upcolumn`, `dlc2_uo_runes_ceremony`. Scripts (45): two UI paths of the "skip the cutscene?" question in seven DLC 2 rooms, the name of the native type `stdscreenmgr` in nine objective / hint screens (14 DRMs), the object a start value of script 24967 names in five DLC 2 rooms: 931 `yeti_thrall_dlc2_` instead of 936 (every start value of this kind in every DLC script was read: 285, the other 280 are right) | offline: `proof` nothing in the base game against the rules; every changed file read back, only the planned bytes differ, a second scan finds nothing. Not played, effects not known |

## B328_animcap - Dec 2026 (exe only; number provisional; offline)

| Build | Change | Status |
|---|---|---|
| B328 exe | B323 exe (stage 53 `heap512`, after #179) + exe chain stage 54 `animcap` (`work/ws/stage_animcap/patch_animcap.py`, catalogue entry `ours.animcap`): room for 6000 loaded animations instead of 3000. Against the crash when a DLC 2 save is loaded while DLC 1 is played: Lara and the doppelganger are loaded at once, about 3900 animations. The table moves to its own section `.tuanm`; 26 operands change, no code is added. md5 `6d3a3a2a4997ba9f9a5d59c005d6ca5e` | offline: `check_animcap.py` 31 / 31, `emu_animcap.py` 61 / 61, gates of the stages 39 / 43 / 49 / 52 / 53 on the new exe; not played |

## B327_texnumbers - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B327_texnumbers | B325_recordwords + `tools/texture_number_fix.py fix`: Xbox texture 997 is PC texture 259 and Xbox 2078 is PC 2224, but the port gave them the free numbers 7915 and 7916. PC materials that name 259 / 2224 had to borrow the texture from another DRM (B89 appended a copy to seven DRMs; `co_dlc_lara_f` and `lara_doppelganger` were left). Now 5 DRMs carry them under the PC number, in `dlc_costume_f` one reference changes. New check `lent`: no DRM may name a texture it does not hold | Offline on the rebuilt tree. In game with our own build, which lacked the B89 copies: `dlc_costume_j`, water wheel -> pillory ended with R6025, with the fix seven changes of room without a fault |

## B326_matlanes - Dec 2026 (data; number provisional; offline)

| Build | Change | Status |
|---|---|---|
| B326_matlanes | B327_texnumbers + `tools/material_lane_fix.py fix`: `dlc1_uo_sluice_gate` 21084 / 23198 and `dlc1_health_pack` 21016 have the right shaders, but 13, 13 and 6 of their values stood in the wrong lane; the tool measures the lanes in both shaders. `tools/stand_in_shader_fix.py fix`: `dlc_costume_j` 24275 gets the translated Xbox shader 2097 (library 3659) instead of the stand-in 712. New check `tools/shader_role_check.py`: does a DLC material use its textures as the Xbox shader does? | offline: PC == Xbox 1.000 in every slot, no light and each of the seven lights, 2 seeds (before: 0.000 for the three). Not played |

## B325_recordwords - Dec 2026 (data; number provisional; offline)

| Build | Change | Status |
|---|---|---|
| B325_recordwords | B322_pointer + `tools/record_words_fix.py fix`: 432 words in 24 DRMs. 54 sound numbers inside the tables of DLC 2 rooms and treadmill blocks named a data table instead of the sound (8 DRMs). 78 words of other known records had the wrong byte order: lists of level units (28), camera shake and switch curves (22), melee and event records of the DLC 2 thralls (25), intros (2), one sound tree (1). Table 25114 of `doppelganger_casual` and the four thralls held the byte curve of another table (300 words). The byte orders come from the base game's own Xbox / PC pairs, no table of offsets; `docs/data/record_words_base.txt` lists the base files used | offline: `proof` 0 of 1.6 million judged base words against; every changed file read back, only the planned bytes differ, a second scan finds nothing. Not played |

## B323_heap512 - Dec 2026 (exe only; number provisional; offline)

| Build | Change | Status |
|---|---|---|
| B323 exe | B318 exe (stage 52 `veincam`) + exe chain stage 53 `heap512` (`work/ws/stage_heap512/patch_heap512.py`, catalogue entry `ours.heap512`): the main game heap may grow to 512 MB instead of 256 MB. Two constants in the heap constructor (`0x59a093`, `0x59a0a5`), two bytes. Against "Out of memory requesting 18576752 bytes" at the DLC 2 machine room after several unit changes. md5 `7f81a6290b3a95c52a8390261ccac922` | offline: `check_heap512.py` 12 / 12, `emu_heap512.py` 48 / 48, gates of the stages 39 / 43 / 49 / 52 on the new exe; not played |

## B322_pointer - Dec 2026 (data; number provisional; in game on DLC 1)

| Build | Change | Status |
|---|---|---|
| B322_pointer | B321_nodoppel + `tools/script_mark_call.py`: the loading screen (`generalbank.drm` script 6) shows the mouse pointer when the outfit menu opens and hides it at the fade-out again. The PC script had both calls; the title-update version of B320_loadscreen comes from the Xbox and has none, so the pointer stayed on the screen after the opening cutscene. Two calls in place of two pairs of line markers, same size | The fault was seen in game (DLC 1, 2026-12-22). Fix in game (Steam, DLC 1, same day): no pointer after the cutscene, and a log shows the hide call at the fade-out. Offline: 1 of 1 265 sections differs, replay byte-equal. DLC 2 uses the same script |

## B321_nodoppel - Dec 2026 (data; number provisional; offline)

| Build | Change | Status |
|---|---|---|
| B321_nodoppel | B320_loadscreen without `dlc_doppel_costume_a.drm` (`docs/data/chain/B321_nodoppel.json`, new command `REMOVE` of `tools/build_chain.py`, `--remove` of `tools/baseline_derive.py`). The file was the port's own clone of the DLC 2 player; no Xbox package has it, and its preview image is a 1 472-byte stub there as well (the real previews have 225 628 bytes). The loading screen lists a DLC outfit only when its DRM exists, so the outfit "doppelganger" is no longer offered. DLC 2 itself is not affected: it plays `doppelganger_casual` / `lara_doppelganger` | The fault was seen in game (2026-12-22: no preview, a mix of Lara and the doppelganger that cannot be played properly). The removal is checked offline: the other 492 files are byte-equal, no unit list names the outfit; not played yet |

## B320_loadscreen - Dec 2026 (data; number provisional; offline, the same script played in the community fork)

| Build | Change | Status |
|---|---|---|
| B320_loadscreen | B319_camdtp + the title-update loading screen. `tools/generalbank_s6_port.py --rows 5 --sym-twins docs/data/symbol_twins.json --sym-base docs/data/symbol_base_gpda.json --symbols docs/data/generalbank_s6_symbols.json`: the TU generalbank converted with the DLC converter and its script 6 (`uiloading`: DLC picture, title ring and description, level numbers 101 / 102 / 103, the golden-shotgun entry) ported into the tree's `generalbank.drm` in seven steps; 8:6 replaced (66 900 -> 75 348 bytes), 8:20082 added; five words checked (label text 5172, label path [member 102, 363], binding count 1, menu row word 5, start-list count 193). `tools/script_count_gate.py` against the TU (73 count words, only the known code counts differ). `tools/loadscreen_images.py`: `image/loading_bg_dlc1.raw` / `loading_bg_dlc2.raw` from pack11 in PC layout and their `_004` copies (new in the tree). New tools: the port steps, the script gates, the image step (D.loadscreen) | offline: the step's three commands on a B319-state generalbank, exit 0, all checks ok; 8:6 (data and relocations) and 8:20082 byte-equal to the sections the community fork plays since 2026-12-06; the four images byte-equal to the fork's played tree. Not played from this step; DLC 1 / DLC 2 start cinematics with the tree's three start workarounds not tested together with the TU script |

## B319_camdtp - Dec 2026 (data only; number provisional; played with stage 52)

| Build | Change | Status |
|---|---|---|
| B319_camdtp | B315_eitr + `tools/generalbank_tu_data_fix.py` rule `camera` (`fix --rules camera`; not in the default rule set): the title update's camera settings of the doppelganger, DTP 21237 (Lara camera) and 21238 (combat camera), and the 86 records they reference, DTP 22194, appended to `generalbank.drm`. The TU picks them while the doppelganger plays; only 21237 has values for the climbing modes 60..63 (camera on a rock vein). PC 1.1, the retail Xbox, every DLC pack and B281 lack all three. Word forms from the base pairs retail 21 / PC 20 and 22 / PC 21 (aligned twin words take the PC bytes, single-byte words keep their bytes, the rest u32, id references 31 / 21 / 22 -> 30 / 20 / 21; 22194: u16 pair, 64-byte u8 LUT, u8, the rest u32). Base proof pinned (`proof --rules camera` PROVEN); on the B281 tree: 3 sections appended (+19 896 bytes), every other section byte-equal, re-scan 0; the three sections byte-equal to the fork's installed generalbank. On their own they change nothing in game: the exe reads them from chain stage 52 `veincam` on | played 2026-12-14 with stage 52 (the same three sections, in the fork's generalbank): camera mode 61 on the DLC 2 veins, mode 1 with the stage bits cleared; `build_chain.py` step 32, not replayed (no B311 baseline on this PC) |

## B318_veincam - Dec 2026 (exe only; number provisional; played)

| Build | Change | Status |
|---|---|---|
| B318 exe | B317 exe (stage 51 `threadcap`) + exe chain stage 52 `veincam` (`work/ws/stage_veincam/patch_veincam.py`, catalogue entry `ours.veincam`): the title update's camera on the DLC 2 rock veins. The TU gives markup type 22 camera mode 61 (`0x822ac0c8`) and, while the doppelganger plays, takes the camera settings DTP 21237 / 21238 (`0x822bc198` / `0x822c61d8`); only 21237 has values for the climbing modes 60..63, the PC settings DTP 20 has none. Behind bits 24 / 25 of the `.tucmb` mask (default 0xfffffc -> 0x3fffffc, tested in byte 0x1243003), code 0x1243d90 (228 B; diagnostics cells 0x1243ff0 .. 0x1243ffc): bit 24 `0x5e7e4a` -> type 22 gives 0x3d when DTP 21237 is loaded; bit 25 the 34 inlined settings fallbacks (28 x GlobalInfo +0x144, 6 x +0x148) take DTP 21237 / 21238 while the doppelganger flag `[[0xfadb58]+0x1244]` is set and the DTP is loaded. Without the three TU DTPs in `generalbank.drm` (data step B319_camdtp) the exe behaves as stage 51. Gates `check_veincam.py` 37 / 37, `emu_veincam.py` 4752 / 4752, `emu_mission.py` 233 / 233, `check_k2fix.py` 10 / 10, `emu_fin1008.py` 18 / 18 on the stage 52 output; `exe_patches.py check` profile `b318`; output md5 `c2b13f5faef10b10eae89ae202085c47` | played 2026-12-14 (Steam, `dlc2_goo_room`, the three DTPs in the generalbank, mouse and keyboard): hanging on the veins gives camera mode 61 and the stage counter rises (13 -> 27); with bits 24 / 25 cleared in the running game mode 1 and the camera stays much closer to the player, the counter stands still. The base game cannot reach the stage (no type 22, no doppelganger flag), not played there |

## B315_eitr - Dec 2026 (data, offline)

| Build | Change | Status |
|---|---|---|
| B315_eitr | B316_look (B313 / B314 are the exe stage 50 and the fade slots, so the number is provisional) + `tools/eitr_shader_fix.py`: in `co_dlc2_goo.drm` the Eitr surface of the DLC 2 end sequence (material 26298, Xbox PS 2712) and the goo refraction (26639 / 26640, Xbox PS 2375) get pixel shaders translated from the Xbox ones (new libs 3432 / 3431, 8 slots each, odd = Xbox fade slot) instead of the PC surrogates 1594 / 163; 26298 takes the Xbox's 21 MaterialParams (PC 20). Fixed table, no pickle and no `work/` data; the PC registers come from the surrogate's CTAB, the samplers from the material records | Offline on the B292 kit tree (`co_dlc2_goo.drm` = the B289 file, md5 `af017f4e`; the steps B295..B311 name other files): `fix` 1 file, 2 groups, 16 slots PC == Xbox in the VM, f4_lint and native forms clean, interpolators written by the VS, read-back (75 sections in order, 3 materials changed), re-scan 0; slot check before 2 gaps / 3 surrogates, after 0 / 0; form check 0 hard forms; D3DX9 assembles all 16 slots (Windows). The community fork's build has the same translations (3431 the same bytecode, 3432 bit-exact in the VM, material 26298 byte-equal) and draws the end sequence right (NVIDIA, 2026-12-13); this step's output was not played |

## B316_look - Dec 2026 (data; offline)

| Build | Change | Status |
|---|---|---|
| B316_look | B312_gpda (B313..B315 are the exe stage 50, the fade slots and the Eitr step; the number is provisional) + `tools/look_material_fix.py`: the full-screen look materials 24958 (grey look, Xbox PS 2368, 7 params) and 24356 (colour flash, Xbox PS 2324) of `doppelganger_casual`, `dlc_doppel_costume_a`, `viking_thrall_dlc2_`, `viking_thrall_tutorial_dlc2_`, `yeti_thrall_dlc2_`, `yeti_thrall_armored_dlc2_` get translated pixel shaders (new libraries 3610 / 3611, 8 slots each, slot k from Xbox slot k & 1), a vertex shader that passes the vertex colour (3612 = 406 + `dcl_color` / `mov` in the 12 colour and fog slots) and the Xbox MaterialParams, instead of the stand-in 405 that draws a black screen when it is used for a full-screen quad (no InstanceParams). 12 material copies; every other section unchanged; the md5 of the input VS and of each new library is fixed | Offline on the B289 kit (289 DRMs: the materials are in these 6 only, ids 3610..3612 free) and on the 6 files at B311 state (B300 jump flags in the two doppelganger files): `fix` 6 files, 12 materials, 0 refused, every write re-read, re-scan 0; two runs byte-equal; per slot VM == Xbox 1.000, f4_lint, native forms, D3DX9; the same libraries after B314_fadeslots (stand-in 3606). The new libraries equal the fork's 2832 / 2830 byte for byte and 2834 instruction for instruction (played in the fork's build since 2026-11-06). The fork's slot gate on the 5 files with an Xbox source: 76 -> 66 slot gaps, 84 -> 74 surrogates (with B314 as well: 0 gaps); its form gate 0 hard forms; `import_audit` 0 missing. Reported on an AMD GPU (DLC 2 end scene flashback black for about 5 s); these files not played yet |

## B317_threadcap - Dec 2026 (exe only; number provisional; offline)

| Build | Change | Status |
|---|---|---|
| B317 exe | B313 exe (stage 50 `continue`) + exe chain stage 51 `threadcap` (`work/ws/stage_threadcap/patch_threadcap.py`, catalogue entry `ours.threadcap`): the game starts on PCs with more than 31 logical CPUs. The CPU count `0x4a21d0` (called once by WinMain) walks `1 << i` up to the system mask; the step shifts modulo 32, so with bit 31 set (32 or more CPUs, as a 32-bit process sees them) the loop does not end and writes past a 256-byte stack array (start-up crash). Behind bit 23 of the `.tucmb` mask (default 0x7ffffc -> 0xfffffc, tested in byte 0x1243002) the `GetProcessAffinityMask` call at 0x4a2238 goes through code 0x1243cf0 (148 B; diagnostics cells 0x1243104 / 0x1243108 / 0x124310c): after the real call each mask with bit 31 keeps its lowest 8 set bits; with 31 CPUs or fewer, a failed call or the bit clear nothing changes. Gates `check_threadcap.py` 34 / 34, `emu_threadcap.py` 1299 / 1299, `emu_mission.py` 233 / 233, `check_k2fix.py` 10 / 10, `emu_fin1008.py` 18 / 18 on the stage 51 output; `exe_patches.py check` profile `b317`; output md5 `6751d4f8532d387b5da06d10d5912eea` | offline (the crash itself seen in game on a PC with 36 logical CPUs; the same cap ran as a run-time plugin in the fork) |

## B313_continue - Dec 2026 (exe only; number provisional; offline)

| Build | Change | Status |
|---|---|---|
| B313 exe | B310 exe (stage 49 `mission`) + exe chain stage 50 `continue` (`work/ws/stage_continue/patch_continue.py`, catalogue entry `ours.continue`): "Continue" after the DLC credits no longer starts in the end-scene set. The last scene of DLC 2 (`dlc2_treasure_room_cine`, checkpoints 12163 / 12164) and of DLC 1 (`dlc_treasureroom`, record 9459) sets a checkpoint on its own `cinematic_object`; behind bits 21 / 22 of the `.tucmb` mask (default 0x1ffffc -> 0x7ffffc, tested in byte 0x1243002) the checkpoint handler skips `SAVE_SaveGame(0)` for these records (site 0x6a1e0b, code 0x1243c60, 137 B; unit names 0x1243110 / 0x1243130; diagnostics cells 0x1243098 / 0x124309c), so the snapshot, "Continue" and the countdown autosave keep the checkpoint before the end scene. A clear bit = the stage 49 behaviour. Gates `check_continue.py` 32 / 32, `emu_continue.py` 1731 / 1731, `emu_mission.py` 233 / 233, `check_k2fix.py` 10 / 10, `emu_fin1008.py` 18 / 18 on the stage 50 output; `exe_patches.py check` profile `b313`; output md5 `31e73fc7ce89edb1233c24658ef6aa69` | offline (the bug itself seen in game 2026-12-13 on stage 49 without plugins; the same rule ran as a run-time plugin in the fork) |

## B307_ring - Dec 2026 (build chain step for #93)

| Build | Change | Status |
|---|---|---|
| B307_ring | B306_leftovers + the ring rule of #93 as a step of `tools/build_chain.py` (special command `RING` = `tools/rule_owned.py apply`, run below `work/rebuild` as its output guard requires, the two files then put into the tree): `dlc1_ei_grapple_wall` materials 21164 / 21093 and `dlc1_ei_grapple_ceiling` 20345 / 20344 = the PC base ring material 16637 with its ShaderLibs 1704-1707 and textures, the ShaderLibs only the replaced materials used dropped. Before, the chain went from B306 to B311 without it, so a chain build kept the flat yellow rings (#113). B311_modelpoint now has B307_ring as parent (different files) | Offline: `build_chain.py list` 28 steps; on stand-in baselines from the B289 kit (289 files) `check` B307_ring ok (2 files) and `replay B307_ring` 289 files = expected, 0 differ; the ring files `c5bed9f3` -> `dff2de74` (wall) and `371555ea` -> `d528f53e` (ceiling), the same md5 as a direct `rule_owned.py apply` on the kit (2026-12-12); `rule_owned.py check` FAIL before, PASS after; `import_audit.py` 216 files, 0 MISSING. In game: the maintainer played the hand-derived B307 rings (#93, 2026-12-13); the chain step's output not played |

## B310_mission - Dec 2026 (exe only; the same code played as stage 48)

| Build | Change | Status |
|---|---|---|
| B310 exe | B309 exe (stage 48 `hit`) + exe chain stage 49 `mission` (`work/ws/stage_combat/patch_mission.py`, catalogue entry `ours.mission`): the rest of the title update's dialog accept case 8 (a level started from the game: pause menu -> DLC -> mission screen -> yes) behind bits 19 / 20 of the `.tucmb` mask (default 0x7fffc -> 0x1ffffc, tested in byte 0x1243002), code 0x1243bb8 (168 B), unit table 0x12430a0 (= TU 0x820760f8), diagnostics counters 0x124308c / 0x1243090 / 0x1243094: bit19 site 0x77e8c7 (the rest of the inlined UILoadLevel behind the stage 42 jump) calls f27 UILoadLevel 0x77e170(name, 0 for `dlc_level2..6_start` else 1, 0, 1) as the TU 0x8247f3c8..0x8247f510 - no outfit selection for the DLC 2 units and the new-game block with the costume reset; bit20 the tail call 0x77e8f9 is followed by the render-hold clear `mov byte [0xdb94de], 0` (TU 0x8247f570..0x8247f57c). A clear bit = the stage 48 code. First built as stage 48 on the first hit build (`7f088e9d`); renumbered on the hit stage 48 only the input md5 changed (stage 49 = stage 46 + the padshadow bytes + the bytes of `7f088e9d`, byte for byte, disjoint). Gates `check_mission.py` 61 / 61, `emu_mission.py` 233 / 233 (incl. the stage 42 tailoring fields on stage 49; `emu_difmedium.py` stops inside the replaced site and does not apply there), `emu_hit.py` 313 / 313, `emu_climb.py` 165 / 165, `emu_melee.py` 71 / 71, `emu_death.py` 195 / 195, `emu_combat2.py` 48 / 48, `emu_state1004.py` 34 / 34, `emu_fin1008.py` 18 / 18, `check_fin1008.py` all MATCH, `check_k2fix.py` 10 / 10 on the stage 49 output; `exe_patches.py check` profile `b310`; output md5 `817b2ddc362bb9adc85177b892589704` | played 2026-12-12 as stage 48 on stage 47 hit (exe `7f088e9d`): DLC 1 -> DLC 2 from the pause menu without the outfit selection (doppelganger), DLC 2 -> DLC 1 with it, with the bits off the selection comes, from the main menu unchanged; the stage 49 exe `817b2ddc` played 2026-12-12 too: DLC 2 -> DLC 1 with the selection, DLC 1 -> DLC 2 without it, counters 2 / 1 / 2 |

## B309_hit - Dec 2026 (exe only; the same code played as stage 47)

| Build | Change | Status |
|---|---|---|
| B309 exe | B308 exe (stage 47 `padshadow`) + exe chain stage 48 `hit` (`work/ws/stage_combat/patch_hit.py`, catalogue entry `ours.hit`): the title update's hit structures (K-1) and knockback force from the companion hit records of the DLC 2 thralls behind bits 16 / 17 / 18 of the `.tucmb` mask (default 0xfffc -> 0x7fffc, tested in byte 0x1243002), code 0x1243a20 (408 B), diagnostics counters 0x1243080 / 0x1243084 / 0x1243088: bit16 the three selector calls 0x623429 / 0x63b157 / 0x64f338 pass the instance and take the record of the damage type (record + 0xc) before the PC table when msg+0x6e is 0 (TU 0x82301dc0; stage 44 companion lookup), bit17 knockback factor = record +0x40 instead of 3.0 / -3.0 (0x620940 / 0x620971; TU 0x822f77e4 / 0x822f7894), bit18 argument 3 of the knockback's second call = the flag byte of ENEMY_PickAdjustAnimation instead of 1 (0x620983; TU 0x822f7890). A clear bit = the stage 47 code. First built as stage 47 on stage 46 (`6b81833c`); on `padshadow` only the input md5 changed (padshadow writes `.tufin` 0x1242f80..0x1242fc3 and the call 0x123df5c, this stage `.tucmb` and six `.text` sites: stage 48 = stage 46 + both byte sets, which are disjoint). Gates `check_hit.py` 58 / 58, `emu_hit.py` 313 / 313, `emu_climb.py` 165 / 165, `emu_melee.py` 71 / 71, `emu_death.py` 195 / 195, `emu_difmedium.py` 34 / 34, `emu_combat2.py` 48 / 48, `emu_state1004.py` 34 / 34, `emu_fin1008.py` 18 / 18, `check_fin1008.py` all MATCH, `check_k2fix.py` 10 / 10 on the stage 48 output; `exe_patches.py check` profile `b309`; output md5 `dbea1eb7016484c6507cd391919dd7e1` | played 2026-12-12 as stage 47 on stage 46 (exe `7f088e9d` with the mission stage): thralls fall at the end of a combo, a kick throws them far, with the bits off they do not; the stage 48 exe not played |

## Release candidate RC1 - Dec 2026 (data B306 + exe B304; test build, played briefly)

| Part | Content | Status |
|---|---|---|
| data | B306_leftovers: B289 + B290 texcount, B291 uitextid, B292 uiinit, B295 rottarget, B296 tailoring, B300 jumpflags, B305 symplace, B306 leftovers (`tools/build_chain.py` steps 19..26; `build_chain.py check` 26 steps, 0 bad) | Offline: every step reproduced on the maintainer's baselines, the full gate set exits 0 on B306 except the clone timestamp finding of the old B300 output (content right; fixed in the tool by #74) and the informational base-twin check (only the two known length differences, 0 word faults). In game (Steam, 2026-12-12): the game starts and plays; not played through |
| exe | B304: stage 37 B289 + 38 combat (B294), 39 fin1008 (B293), 40 state1004 (B297), 41 combat2 (B298), 42 difmedium (B299), 43 k2fix (B303), 44 death (B301), 45 melee (B302), 46 climb (B304) = `ff579bbe84db3413b6e8e6a8b2b8bb48` | Offline: the chain rebuilt from the Steamless exe byte for byte (all stages SI), every stage gate (static and unicorn) passes, no stage writes another stage's bytes. In game: the fork played the 38..46 exe (2026-12-12); the maintainer started it with B306 (2026-12-12) |

## B308_padshadow - Dec 2026 (exe only, not played)

| Build | Change | Status |
|---|---|---|
| B308 exe | B304 exe (stage 46 `climb`) + exe chain stage 47 `padshadow` (`work/ws/stage_padshadow/patch_padshadow.py`, catalogue entry `ours.padshadow`, profile `b308`): the DLC 2 shadow power is also held with the pad, RB or LB, as in the title update (S_Update 0x823d7a10 tests input records 141 / 145 held at 0x823d7b6c..0x823d7b98; TU generalbank binds them to pad sources 32 / 33 = RIGHT / LEFT_SHOULDER, which on the PC feed records 22 / 21). Before, the port read only GetAsyncKeyState(VK_SHIFT), so a controller could not use the power (player report, #47). The call to `sh_held` in shadow_update (0x123df5c, rel32 only) goes to `ps_held` in `.tufin` 0x1242f80 (67 B, after the stage 39 code): Left Shift exactly as before (with its window-in-front test), else, while input is enabled, record 22 or 21 held, with no window-in-front test (the TU has none, the pad is read through XInput). `sh_held` and its `loge` caller keep their bytes; no mask bit. Supersedes the draft stage 37 of #47 (rebuilt on stage 46, code moved out of the `fin1008` run, free-space check of its own block only, no focus test on the pad path). `check_fin1008.py` now bounds its cave checks to its own part of `.tufin` (0x1242d60..0x1242f80). Output md5 `7c2b414cb52a98e2d877d8efebc1b4e0` | offline: `rebuild.py catena` 56d1ce2d -> stage 47 all stages SI, exit 0; `check_padshadow.py` 25 / 25, `emu_padshadow.py` 25 / 25 (stage 46 as NEW: 2 / 4, 15 / 25), `inputmap_evidence.py` 4 / 4; on the stage 47 exe `emu_climb.py` 165 / 165, `emu_melee.py` 71 / 71, `emu_death.py` 195 / 195, `emu_combat2.py` 48 / 48, `emu_state1004.py` 34 / 34, `emu_difmedium.py` 34 / 34, `check_k2fix.py` 15 / 15, `emu_fin1008.py` 18 / 18, `check_fin1008.py` all match; `exe_patches.py check` profile `b308`, `--selftest` 23 / 0 failed. Not played |

## B304_climb - Dec 2026 (exe only, offline)

| Build | Change | Status |
|---|---|---|
| B304 exe | B302 exe (stage 45 `melee`) + exe chain stage 46 `climb` (`work/ws/stage_climb/patch_climb.py`, catalogue entry `ours.climb`): the title update's three published climbing fixes for the whole game in the new section `.tuclb` (VA 0x1244000, mask default 0x0f, marker CLB1, code 0x1244100, 1007 B, diagnostics counters per part), one bit each: bit0 ledge corner - same box and same segment as the corner partner -> t = floor - 0.001 / floor + 1.01, the look-ahead called once (site 0x74e814 + the call 0x74eaed; TU 0x8242eeac), bit1 jump targets on vertical segments - \|t\|, clamp, ParabolaVsPoint on the segment point (site 0x6fa855; TU 0x823f6b08 +0x96c), bit2 edge probe - the stick direction only above magnitude 0.1 and as its own probe (sites 0x5d84ad / 0x5d8596), bit3 best edge from -1.0, the later of equal edges wins (sites 0x5d84ad / 0x5d975c; TU 0x82294f90). A clear bit = the PC code. Gates `check_climb.py` 25 / 25, `emu_climb.py` 165 / 165, `check_k2fix.py` 10 / 10, `emu_melee.py` 71 / 71, `emu_death.py` 195 / 195, `emu_combat2.py` 48 / 48, `emu_state1004.py` 34 / 34, `emu_difmedium.py` 34 / 34, `emu_fin1008.py` 18 / 18 on the stage 46 output; output md5 `ff579bbe84db3413b6e8e6a8b2b8bb48`. `tools/rebuild.py`: `work/ws/stage_climb` in `DIRS` (the stage script was never copied to `rebuild/src/`), exit 1 when a stage is not reproduced, exit 2 when a script folder of `chain.py` is missing from `DIRS` | offline; `rebuild.py catena` 56d1ce2d -> stage 46 all stages SI, exit 0 (fresh checkout, no older `src/` copy) |

## B302_melee - Dec 2026 (exe only, offline)

| Build | Change | Status |
|---|---|---|
| B302 exe | B301 exe (stage 44 `death`) + exe chain stage 45 `melee` (`work/ws/stage_combat/patch_melee.py`, catalogue entry `ours.melee`): the title update's three changes to the enemy state MeleeAttack behind bits 14 / 15 of the `.tucmb` mask (default 0x3ffc -> 0xfffc): T-M1 messages 0x15 / 0x8a / 0xbe end the attack only without a data pointer (jump table 0x66672c entries 0 / 5; TU 0x82330d40), T-M2 MeleeAttack Enter sets brain+0xc bit 0 when record+8 bit 2 is clear (0x65c9ea; TU 0x8232fb48), T-M3 slot 13 lets Vaulted and, with a companion, RegenerateDeath interrupt (vtable 0x859160; TU 0x82330830); code 0x1243960 (192 B). Gates `check_melee.py` 35 / 35, `emu_melee.py` 71 / 71, `emu_death.py` 195 / 195, `emu_combat2.py` 48 / 48, `emu_state1004.py` 34 / 34, `emu_difmedium.py` 34 / 34, `check_k2fix.py` 10 / 10 on the stage 45 output; output md5 `9b92cf01635594c5a9c91c39fd57b61b` | offline |

## B301_death - Dec 2026 (exe only, offline)

| Build | Change | Status |
|---|---|---|
| B301 exe | B303 exe (stage 43 `k2fix`, on B299) + exe chain stage 44 `death` (`work/ws/stage_combat/patch_death.py`, catalogue entry `ours.death`): the title update's death chain of the DLC 2 thralls behind bits 8..13 of the `.tucmb` mask (default 0xfc -> 0x3ffc): notification 33 at the death check and in T2 (TU 0x822f6578), notification 34 after the RegenerateDeath Exit (TU 0x8235e338), finisher hit on a regenerating thrall -> death kind 7 + notification 38 (TU 0x8235e3a8 / 0x8235e998), the companion's regeneration list before the tune list (TU 0x8235ece8), Land: T2 at the landing, slot 13, the T3 Land exception (TU 0x82328aa0 / 0x82329060 / 0x822f6654), T5 (TU 0x823038d8); companion = child with data type 0x3d (TU 0x822da800); code 0x1243400 (1345 B), 6 `.text` sites + 4 vtable entries. Gates `check_death.py` 43 / 43, `emu_death.py` 195 / 195, `emu_combat2.py` 48 / 48, `emu_state1004.py` 34 / 34, `emu_difmedium.py` 34 / 34, `check_k2fix.py` 10 / 10 on the stage 44 output; output md5 `2b8fe4493979c6b4d555f164d9a28eb7` | offline |

## B303_k2fix - Dec 2026 (exe only; played on the 38..46 chain exe 2026-12-12)

| Build | Change | Status |
|---|---|---|
| B303 exe | B299 exe (stage 42 `difmedium`) + exe chain stage 43 `k2fix` (`work/ws/stage_k2fix/patch_k2fix.py`, catalogue entry `ours.k2fix`): the type-22 TNode attach drop K2 of stage 7 (`.tuext` 0x123d9b4, file 0x6279b4) is 474.075 as the title update, not 2.024233. The TU reads it with `lis r9,-0x7df8; lfs f0,-0x1a54(r9)` (0x823fddc4) - a signed displacement, word 0x8207e5ac = 0x43ed099a; `stage7_src.py` had read it unsigned (0x8208e5ac in `.pdata`). One word (`08 8d 01 40` -> `9a 09 ed 43`), nothing else; stage 7 is left as it is so that the md5s of stages 8..42 stay. Found by @joeyxo-rgb (PR #77). Output md5 `3c500b5fc9c73f88fb74c979f57bd7a5`. Gate `work/ws/stage_k2fix/check_k2fix.py` | offline: `rebuild.py catena` 56d1ce2d -> stage 43 all stages SI; `check_k2fix.py` 18 / 18 (stage 42 exe: 16 / 18, K2 FAIL as expected); stage 39..42 unicorn / static gates PASS on the stage 43 exe; `exe_patches.py check` profile `stage43`. Not played (PR #77 reports the same word in game on the contributor's exe) |

## B299_difmedium - Dec 2026 (exe only, played 2026-12-10)

| Build | Change | Status |
|---|---|---|
| B299 exe | B298 exe (stage 41 `combat2`) + exe chain stage 42 `difmedium` (`work/ws/stage_combat/patch_difmedium.py`, catalogue entry `ours.difmedium`): the title update's "Resetting player tailoring to Medium difficulty." in the dialog accept case 8 (pause menu -> DLC -> mission screen -> yes, TU 0x8247f2e8..0x8247f3a0) behind bit 7 of the `.tucmb` mask (default 0x7c -> 0xfc): site 0x77e8c0 -> code 0x1243380 (73 B) calls the five tailoring setters 0x6e75a0 / 0x6e75e0 / 0x6e7620 / 0x6e7660 / 0x6e76a0 with 1; PC 1.1 keeps a lowered step (EnemyHP Easy = half the DLC 2 thralls' hit points). Gates `check_difmedium.py` 27 / 27, `emu_difmedium.py` 34 / 34, `emu_combat2.py` 48 / 48 and `emu_state1004.py` 34 / 34 on the stage 42 output; output md5 `c0730dfb0d935923576b699aead53b61` | offline; in game 2026-12-10: DLC 1 -> pause menu -> DLC -> DLC 2 -> yes sets EnemyHP 0 -> 1, tutorial thrall 500 / yeti 750 hit points |

## B298_combat2 - Dec 2026 (exe only, played 2026-12-10)

| Build | Change | Status |
|---|---|---|
| B298 exe | B297 exe (stage 40 `state1004`) + exe chain stage 41 `combat2` (`work/ws/stage_combat/patch_combat2.py`, catalogue entry `ours.combat2`): three melee parts of the title update in `.tucmb` behind bits 3 / 4 / 5 of the mask 0x1243000 (default 0x44 -> 0x7c): the melee splash no longer hits its main target with the area hit (0x6e692d / 0x69f224, TU 0x823e1220 / 0x8237af64); Lara's contact hit sends no impulse 0x91 to targets with flag 0x400000 (0x7192da, TU 0x823e1870); the hit message carries the attack force in msg+0x44 / +0x48 (0x719169, TU 0x823e169c / 0x823e16ac). Code 0x1243240 (147 B) below the stage 40 code 0x1243300, cell 0x1243008; no new section, nothing in `.tufin` / `.tuext`, stage 38 / 40 code, record 1004 and the count cell 0x124300c unchanged. md5 `1148411a` | Offline: `check_combat2.py` 28 / 28, `emu_combat2.py` 48 / 48 (unicorn, masks with bit 6 on / off), `emu_state1004.py` 34 / 34 on the stage 41 exe, second run same md5; `exe_patches.py check`: stage 41 = `b298` with no unknown entry, stage 40 / 39: `ours.combat2` original; `--selftest` 23 / 23. In game 2026-12-10: bits 3 - 5 set = thralls stay on their feet (no 0x91), hits with attack force; mask 0xc4 at run time = 0x91 on every punch, no attack force; splash main-target rule seen with the fork's run-time plugin (exe bit 3 not hit in a group yet); the same three translations run in the fork as a run-time plugin |

## B297_state1004 - Dec 2026 (exe only, played 2026-12-10)

| Build | Change | Status |
|---|---|---|
| B297 exe | stage 39 `fin1008` (#64 on B294) + exe chain stage 40 `state1004` (`work/ws/stage_combat/patch_state1004.py`, catalogue entry `ours.state1004`): Lara's punch combo hits with every punch, as the title update. Record 1004 of Lara's state table (`.tuext` 0x1239c18) gets slot 0 and the TU-only slot 1 (re-enter) = TU 0x8245efc8: clear the player's hit list +0xa4 unless the state parameter 0x415 is set, then 0x7036c0; code 0x1243300 (115 B) in `.tucmb` behind bit 6 of the mask 0x1243000 (default 0x04 -> 0x44; bit clear = the PC enter, no slot 1), clear counter 0x124300c. Before, the list kept the first punch's target and the contact sender 0x719050 dropped punches 2 - 4. No new section, nothing in `.text` / `.tufin`; 0x1243008 and 0x1243240..0x12432ff left free for the proposed `combat2`. md5 `db5b55ed`. `tools/exe_patches.py`: `takes_over` also for a section site, unknown sites judged as `check` does | Offline: `check_state1004.py` 25 / 25, `emu_state1004.py` 34 / 34 (unicorn), second run same md5; `exe_patches.py check`: stage 40 = `b297` with no unknown entry, stage 39 = `b293`, B294 = `b294`, B289 = `b289`; `--selftest` 23 / 23. In game 2026-12-10 (exes 38 + 39 + 40, + 41 / + 42): combo X X X X chains, every punch hits, clear count at 0x124300c up once per combo record |

## B293_fin1008 — Dec 2026 (exe only, not played)

| Build | Change | Status |
|---|---|---|
| B293 exe | B294 exe (stage 38 `combat`) + exe chain stage 39 `fin1008` (`work/ws/b293_finisher/patch_fin1008.py`, catalogue entry `ours.fin1008`): finisher Y as in the title update. Record 1008 of the state table gets the TU enter / empty / tick handlers (aim the leap at the targeter-7 target every frame), record 1015 slot 2 the TU exit (kills a target the strike left alive), code in `.tufin`, switch = fin mask bit 6 (0x3f -> 0x7f). Slot 4 of 1008 keeps the retail handler (deviation D1, `docs/ENGINE.md` 12.2). Applies to every finisher (no doppelganger test in the TU code). md5 `58129c14` (on B289 the same script gave `97de9ef2`; renumbered 38 -> 39, only the input md5 changed). `tools/exe_patches.py`: a section md5 now ignores the hex sites of later entries inside that section | Offline: on B289 `rebuild.py catena` reproduced `97de9ef2`; on B294 `emu_fin1008.py` 18 / 18 (image mapped up to its end, `.tucmb` included), `check_fin1008.py` all MATCH; `exe_patches.py check` = profile `b293` (no unknown entry), `diff` 38 -> 39 = the 4 sites of the entry, `--selftest` 20 / 20. Not played; the fork's run-time translation of the same handlers landed 5 / 5 (issue #60) |

## B294_combat - Dec 2026 (exe only; the limit tested in game, the stage exe started but not fought with)

| Build | Change | Status |
|---|---|---|
| B294 exe | B289 exe + exe chain stage 38 `combat` (`work/ws/stage_combat/patch_combat.py`, catalogue entry `ours.combat`): chunkdoll limit 4 -> 8 as the title update (0x696fa8, TU 0x823766c0 `cmpwi r11, 8`), code in the new section `.tucmb` behind bit 2 of the mask 0x1243000 (default 0x04, 0 = B289). Nothing in `.tufin` / `.tuext`; #64 `fin1008` follows as stage 39 with only a new input md5. md5 `85e9e2cc`. `tools/exe_patches.py`: `takes_over` lets a later entry grow the section count / image size of `up.sections` again | Offline: `check_combat.py` 19 / 19, second run same md5; `exe_patches.py check` = profile `b294` (no unknown), `--selftest` 18 / 18. In game (fork build, Steam PC): the limit at the same compare (byte 0x696fae set at run time in the fork's exe) - 8 chunkdolls at once with 8, 4 with 4, no crash; the B294 exe itself starts with the fork's data, mask + `CMB1` and the jump are live, death reload as B289. A fight on the B294 exe (mask A / B) not done |
## UI script catalog — Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/ui_catalog.py`: per generalbank screen script the widget members (bitmap / text / render image ...) with picture id, size, position, text, base PC copy vs our tree (optional Xbox); TSV + one HTML page in `out/catalog/ui/` (local only); field levels in `docs/CATALOGS.md`, `docs/ENGINE.md` 7.13 | Offline: 52 screens / 1404 members on PC; 8 / 8 layout checks pass on base, B290 and Xbox TU, all fail with offsets moved by ±4; B290 vs base: 28 field differences (scripts 72, 104, 105) |
## Texture catalog — Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/tex_catalog.py` + `docs/CATALOGS.md`: catalog of every texture section and loose `.raw` image of the PC archives (`base`, with a `generalbank.drm` filter) and of the converted tree (`shared`, `dlc1`, `dlc2` from the kit manifest): id, owner DRMs, size, format, alpha, md5, a ring score, small PNG previews, and the texture ids referenced through relocations that no section of the scope provides (DLC: resolves in `shared` / `base` / nowhere). Output in `out/catalog/textures/` (never committed) | Offline: `--selftest` (synthetic DXT1 / DXT5 / `.raw`, missing id); full run on the PC archives and B290_texcount |
## Text catalog — Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Texts | `tools/text_catalog.py` + `docs/CATALOGS.md` "Text catalog": every DLC text id (both DLCs, six languages, language inferred from content) with category and where it is used (`uitext` / `uilocalstrproperty` fields, converter words, candidates), TSV per language + one HTML page; output stays local. Found: 1 077 `uitext` text ids of DLC Scripts went through the Symbol map (FINDINGS "DLC text ids") | Offline: B290 331 ids, 202 with a proven use; Script 104 menu ids found; not a build change, nothing fixed |

## Release kit tools — Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Kit build | `tools/release/build_release_kit.py`: the whole kit build (shader gate, sources, patches, audit, install test, zip) on any OS, replacing the Mac-only script. `map_sources_kit.py` / `build_patches_kit.py` find the repository from their own location (no author path), take `--pc` / `--dlc`, and write `/` paths on Windows (before, 9 files had no source there and would have been copied into the kit as they are). A name in pack10 and pack11 is patched from pack11 unless both copies are identical | Offline: B288 kit built on Windows with exe `eee91f78`; install test 484 files + `tru.exe` = B288 byte for byte, `--verify` 485 OK; literal share 38.1 % (B270 kit 37.3 %) |

## Build order — Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Build chain | `tools/build_chain.py` + `docs/BUILD_ORDER.md`: the steps B270 -> B288 as data (parent, exact commands, files); `check` compares them with the baselines' manifests, `replay` re-runs them on a copy of the parent and compares file by file | Offline: `check` 17 / 17; replays B271..B282, B283..B285, B287, B288 each equal to the baseline byte for byte (488 files); a no-op step is caught |

## Converter — Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Symbols | `tools/dlc_generic.py` takes the DLC-new Symbol rule from `docs/data/dlc_symbol_shift.json` (Xbox max 16348, PC max 16828, shift 480, fixed pair 16348 -> 10718) instead of the learned map's maxima, so the project and the community fork write the same DLC Symbol values. Same output as before on our map | Offline: `DlcIds.sym` equal on all 65 536 values; a map without 16348 now gives the same table (before: 49 186 values one higher, plus 16348 itself; on the fork's map also one guessed base Symbol that had taken PC 10718, which now gets 40000 + Xbox id, as two Xbox Symbols must not share one PC name) |

## B312, Dec 2026 (Windows; the step's PDA file played in game)

| Build | Change | Status |
|---|---|---|
| B312_gpda | B311_modelpoint (#109; first written on B306, the step adds one file and changes none of B307..B311; the number is provisional) + step `GPDA`: `g_pda.drm`, the PDA, ported from pack11 by `tools/gpda_port.py` (6 ported + 3 new scripts, the rest PC sections; 30 build gate lines, exit 1 = nothing written; knowledge `docs/data/gpda_port.json` = recipes, rules and md5 of every PC / pack11 section it accepts). The first step that adds a file (`NEW_FILES` in `tools/build_chain.py`): up to B306 the game loads the PC `g_pda` and the DLC 2 PDA is missing. `tools/uidebugtext_fix.py` never plans `g_pda.drm` (`SKIP`) and never plans a word of an inline u16 array (status `path`): the #48 rule swapped two u16 Symbol paths of PDA script 26427 as u32, and `0x4c94ac` read a NULL vtable (crash, seen in the community fork with its own copy of the rule) | Offline: import audit 0 missing; B289 kit `uidebugtext_fix.py scan` unchanged (24 DRMs, 2 540 leaves, 0 words, 0 path words); with the PDA file added `main` exit 1 (2 UNEXPECTED), this branch exit 0 (skipped). The fork's build of the same tool (md5 `23b68257`) is played since 2026-12-07; the step's own file (below) played 2026-12-12 |
| B312_gpda (Symbol map) | Step `GPDA` runs its three commands with `TRUDLC_SYM_TWINS=docs/data/symbol_twins.json`, a new opt-in of `tools/dlc_generic.py` (exact Symbol twins of the base script pairs after the learned map, before every guess; their PC Symbols join the collision set). Off by default: no other step and no other conversion changes. Without it the fresh conversion gave PDA script 26427 two entries with userType 831 instead of 833 (Xbox 829; 831 is the PC Symbol of another name), so `gpda_port` found no rule for their flag bytes and kept them byte-swapped (`+0x4818`, `+0x4878`), plus 71 other Symbol words in the 9 ported / new scripts | Offline, PC `patch.000` read-only: conversion + UI init fix + build with the opt-in give a file whose 435 sections all equal the played file's by id (only the last 20 in another order: the 5 PDA shaders missing from the kit are appended); gates 30 ok / 0 FAIL / 22 WARN, as on the played file. Without the opt-in the three commands give the earlier files byte for byte (conversion `201552b6`, UI fix `71ed6da6`, build `e3b99e06`). Played 2026-12-12 with the step's own file (`d0831955`) in the fork's build: main game PDA, sonar map, weapon wheel, inventory, journal; DLC 1 inventory, weapons, golden shotgun, father's journal; DLC 2 PDA in the journal style with OBJECTIVES / TIPS, AREA INFO, CONTROLS; no fault (the other order of the last 20 sections does not show). `replay B312_gpda` not run (no baselines here) |
| B312_gpda (pinned Symbol map, locals map) | Review of #110: on a checkout whose learned `work/generic/idmap.json` has 13 799 Symbol entries (ours 7 500) the step stopped at `8:3347: 13 external relocations fail the name / kind check`. `DlcIds` takes a twin only where the learned map has no entry and `gpda_port.symmap()` applied the learned map last, so learned entries shadowed the twins and the derived calibration; learned entries outside both tables failed too (Xbox 523 -> 342 and 549 -> 369, while the PC uiscreen 93 functions are named 525 / 551). The step now pins the Symbol map its knowledge was learned with: `docs/data/symbol_base_gpda.json` (the learned Symbol part it was built with: 7 500 entries, md5 `9e3e1c68` by `dlc_generic.sym_md5`) replaces the local learned Symbol part through a new opt-in of `tools/dlc_generic.py`, `TRUDLC_SYM_BASE` (count and md5 checked on load; off by default). `tools/build_chain.py gpda()` sets it for all three commands; `tools/gpda_port.py` sets both opt-ins itself and stops on another base map; in `symmap()` the derived calibration wins over the base map; `gpda_port.py symbols` compares a local learned map with the pinned one (`--write` re-pins it before a new `learn`). The locals map of `gpda_port.py` is now `dlc_generic.locmap_path()` (`TRUDLC_LOCMAP`, else `work/generic/locals/`, as `tools/ui_init_fix.py` reads it), no longer `work/rebuild/stage1/` | Offline, PC `patch.000` read-only, the three commands of the step: our map before and after the change: conversion `1fa0ba2f`, UI fix `34dbd077`, build `d0831955` (unchanged). A copy of our map with the review's values (515 -> 333, 521 -> 340, 523 -> 342, 549 -> 369), 121 B138 values and 5 876 twin keys as learned entries (1 340 of them with another value), 13 502 entries: before the change exit 1 at the same check (8 relocations of 8:3347, among them `(PC name 342)` and `(PC name 369)`), after it the same three files (`d0831955`); gates 30 ok / 0 FAIL / 22 WARN, `gate` exit 0. A pinned file with one value changed or another valid map stops with exit 1. Without the opt-ins the conversion and UI fix are unchanged (`201552b6` / `71ed6da6`; the build on them, now pinned by `gpda_port.py` itself, still `e3b99e06`). Import audit 0 missing |
| B312_gpda (u16 path counts) | Re-check of #110 on `3b5fee01`: the build stopped at 2 gates, `8:3347 +0xc8fc .. +0xc94c n=2: count word 00000200 is not 2 little-endian` and the UI list replay `list +0x7dc4 record 9 +0xc8f0: path count 00000200`. The Script walker labels none of these 6 count words (records `{a, n, u16 *path, u16[n]}` of member #20), so the converter takes their class from the local generic mask (`work/generic/mask_table.pkl` or `mask_best.npz`, coarse key): our mask (learned with the 7 500-entry Symbol map) says `raw` (Xbox bytes `00000002`), a mask learned with a ~13 800-entry map says `id16b:100` (`00000200`, the two u16 halves swapped). The 7th record (`+0xc954`) is labelled by the walker (script table, `s32`) on both. `gpda_port.u16_paths` turned only the Xbox byte order into the little-endian count; it now takes every byte order of the Xbox count (`count_form`: raw, s16 / id16, b2s16, s16b2), so the step does not depend on the mask; a word that is no byte order of the Xbox count is still kept and gate (6) stops | Offline, PC `patch.000` read-only, the three commands of the step with the pinned Symbol map: our tables: conversion `1fa0ba2f`, UI fix `34dbd077`, build `d0831955` (unchanged), gate 30 ok / 0 FAIL, exit 0. With the mask relearned on `main` with a 13 757-entry Symbol map (same Learn chain as the review's map): conversion `e62a7634`, the 6 words `00000200` and the 7th `02000000` as in the review; on `3b5fee01` exit 1 with the review's two FAIL lines (nothing written), with this change `d0831955` (the same file), gate 30 ok, exit 0. Import audit 0 missing |

## B311, Dec 2026 (Windows; the words read in game)

| Build | Change | Status |
|---|---|---|
| B311_modelpoint | B306_leftovers (#75; B307..B310 are taken by open pull requests #93 / #104 and the exe stages 48 / 49, so the number is provisional) + `tools/model_point_words_fix.py`: the HInfo box / target point words of model DTPs in the byte order of the 40 `model_point_fix` rules, with HB / HC arrays walked on their 16-byte stride (`model_point_fix.elements(strided=True)`; the converter hook keeps the default). 35 words in 9 DRMs: `dlc1_uo_pillory` 11 (HB `+0x30`), `dlc1_uo_sewer_gate` 1, `dlc2_uo_machine_column` 14, `dlc2_uo_goo_grinder` 3, `dlc2_uo_goo_converter_ball` 2, `dlc2_uo_piston_a` 1, `dlc2_uo_corkscrew_200cm` 1, `dlc2_uo_capsuleadren_switch` 1 and `dlc2_uo_punch_switch` 1 (target point `+0x00`) | Offline: `proof` 1 055 base model pairs, the 40 rules learned again = the fixed table, 0 against, 0 words changed on the real PC bytes; on the B289 kit `scan` 39 words in 10 DRMs, `fix` 10 files, 0 refused, re-scan 0, only the logged words differ (headers, relocations, sizes equal), the other 279 files untouched; the 4 water wheel words are the ones B306 writes (same md5 `6392717c`), after B306 the water wheel scans 0. In game on the fork's build: the pillory gap (2026-11-28) is gone there with these words; checked in game 2026-12-12: the words in memory (punch switch target point seg 0 / TYPE 1, machine column boxes); using the punch switch not checked yet. `build_chain.py check` / `replay B311_modelpoint` not run (no baselines here) |

## B306, Dec 2026 (Windows; tested in game: the three files load)

| Build | Change | Status |
|---|---|---|
| B306_leftovers | B305 + three small data leftovers of the B289 kit, 3 DRMs: (1) `tools/model_reclist_stride_fix.py`: `dlc_fx_bloom` DTP 26699, the record list B278 left out (4 records still 0x24 bytes), re-spaced to 0x28 with the section widened 1 064 -> 1 080 bytes and every later pointer moved; (2) `tools/record_index_word_fix.py`: `dlc1_uo_water_wheel` DTP 20790, 4 descending record index words in u16-pair order instead of u8 u8 u16; (3) build step for the merged `tools/soundplex_sequence_fix.py`: `dlc1_uo_crushers` DTP 20247, 2 Sequence words `+0xc` u8 u8 u16 instead of raw (repeat byte already right) | Offline on the B289 kit: proofs reclist 27 base lists / 806 records = rule, index word 77 base DTP pairs / 848 words, Sequence 90 base pairs 0 against; scans 1 list, 4 words, 2 words; `fix` 3 files (md5 `dlc_fx_bloom` `12bf3fff` -> `f89f1a9e`, `dlc1_uo_water_wheel` `01f69c36` -> `6392717c`, `dlc1_uo_crushers` `5ec1b0f4` -> `66f47950`), 0 refused, re-scans 0; the bloom DTP equals the community fork's byte for byte. Tested in game 2026-12-11: the three fixed files load in their units (machine room, water wheel, dungeon halls), no crash, no visible / audible change seen; `build_chain.py check` / `replay B306_leftovers` not run (no baselines here) |

## B305, Dec 2026 (Windows; offline only, not played)

| Build | Change | Status |
|---|---|---|
| B305_symplace | B300 + `tools/symbol_placeholder_fix.py`: the 12 DLC 1 DRMs that carry a copy of generalbank script 72 hold the prototype names Xbox Symbol 2047 / 2048 (`+0x6a40` / `+0x6a5c`, both halves) as the collision placeholders 42047 / 42048 (40000 + Xbox) instead of the PC Symbols 2108 / 2109 that the base pair of script 72 proves. 24 words (48 Symbol halves) in 12 DRMs; DLC 2 (14 scripts with these Symbols) is already right | Offline on the B289 kit: `proof` generalbank (Xbox title update / PC patch) 153 script pairs (142 by the name Symbol, 11 by section id where the name finds no PC script, so a Symbol map that still guesses a placeholder for a name keeps the pair; with a map that guesses 2047 / 2048 / the name 1974 of script 72: 141 + 12, the same votes), 2 votes each for 2047 -> 2108 and 2048 -> 2109 (both in script 72), 0 contradicting; `scan` DLC 1 48 halves in 12 DRMs, DLC 2 0 (56 halves right); `fix` 12 files, 0 refused, 0 not explained, re-scan 0. No visible change expected (see `docs/DATA_FIXES.md` D.symplace). `build_chain.py check` / `replay B305_symplace` not run (no baselines here) |
## B300, Dec 2026 (Windows; the two changed files played)

| Build | Change | Status |
|---|---|---|
| B300_jumpflags | B296 + `tools/jump_flags_fix.py`: the flag word `+0x2c` of the jump records in the player block. In `doppelganger_casual` (DTP 20212) the converter sent it through the DTP id map (Xbox DTP 1056 -> PC DTP 857): `0x420` -> `0x359` in 17 jump kinds, so the jump target search (`0x771c96`) no longer excludes the box Lara hangs on, and at the end of a ledge piece of a round goo tub the shimmy turns into the ledge end jump #522 / #523 (issue #68). 34 words in 2 DRMs: `doppelganger_casual` 17 and its clone `dlc_doppel_costume_a` 17 | Offline on the B289 kit (DLC 2 DRMs, `doppelganger_casual` md5 `c18e9eb7` -> `51e61a2d`, `dlc_doppel_costume_a` `329fc2d9` -> `03b7d5cb`): `proof` base `lara` / `lara_casual` 212 records, 0 breaks (34 hold `0x420`, kept on PC); `scan` 34 words; `fix` 2 files, 0 refused, re-scan 0; the 6 other player DRMs with an Xbox source 0 words; B270 the same 34 words. Played 2026-12-10 (goo room, the two B289 kit DRMs swapped in): without the step the issue reproduces (#522 / #523 at the tub ends, one death with full health 0.4 s after #522); with the step, two sessions incl. a full circle around the top tub: 0 x #522 / #523, the shimmy `450 -> 463 -> 436` as on Xbox. `fix` / `apply` write the clone `dlc_doppel_costume_a` after its source (the clone gate `tools/doppel_costume_clone.py check` requires the clone to be newer): on the B289 kit copy the gate exits 0 on the `fix` output (before: `source is newer than the clone`), `scan` of the written files 0. `build_chain.py check` / `replay B300_jumpflags` not run (no baselines here) |
## B296, Dec 2026 (Windows; offline, played on the fork as a run-time translation)

| Build | Change | Status |
|---|---|---|
| B296_tailoring | B295 + `tools/generalbank_tu_data_fix.py` rule `tailoring`: the title update's mission screen (script 134 f9, main menu -> DLC -> level -> yes) resets the player tailoring (EnemyHP, AmmoAdj, PlayerHP, SavingGrabAdj, fifth value) to Medium; PC script 104 does not, so with enemy health on Easy the DLC 2 thralls keep half their hit points. The TU block (print + five `uiexperienceadjustmentmenu` calls with 1) is translated into a block appended to PC script 104, reached from the line marker after f9's internal call; targets mapped by native name, the member's PC name read from the PC file. `proof` / `scan` / `fix` as the two other rules | Offline: proof PROVEN (14 pinned counts), B281 scan 1 / fix + re-scan 0, only script 104 changes (+1396 B), `script_ext_check` 104: 172 external relocations, 0 suspects; in game 2026-12-10: the same block on the fork's tree (main menu -> DLC -> DLC 2 -> yes sets all five fields to 1), the file written for an upstream tree not played |
## B295, Dec 2026 (Windows; offline, 16 files A / B tested in game)

| Build | Change | Status |
|---|---|---|
| B295_rottarget | B292 (B293 / B294 are exe stages, #64 / #65) + `tools/rottarget_fix.py`: the camera orientation records of DLC scripts (member type `rotationtarget`, the record the camera command gamebase f54 hands to the camera manager). The converter swapped the record's last word as one u32, so the two flag bytes "yaw on" (`+0x18`) / "pitch on" (`+0x19`) moved onto the padding (Xbox `01 01 00 00` -> PC `00 00 01 01`) and f54 does nothing: after a cutscene that moves Lara (DLC 1 intro end, DLC 2 ceremony flashback return) the camera keeps a steep angle from above. In 7 records the yaw target had also gone through the Symbol map (Xbox 35.0 / -35.0 / -170.0 -> PC `0x000043ec` / `0x0000c3ec` / `0x0000c50a`). 49 records in 16 scripts of 16 unit DRMs (DLC 1: 2 records, 2 DRMs; DLC 2: 47 records, 14 DRMs), 56 words (49 flag words, 7 yaw targets) | Offline on B292 (the 289 kit DRMs with an Xbox source, B290..B292 applied): `proof` 49 Xbox records, 0 layout breaks; `fix` 16 files, 0 refused, re-scan 0; `ui_init_fix` scan 0 words, `uitext_id_fix` scan 0 to fix (1 893 ok, 110 pcbase), `texlist_count_fix` scan 0 to fix, `ui_text_init_scan` 424 anchors 0 broken on the result. In game (Steam PC, the 16 DRMs swapped, A = as converted / B = fixed, Lara not moved): DLC 1 intro end A camera steep above Lara (pitch -60), B behind Lara (pitch -17, facing as Lara); DLC 2 start A no turn (facing N), B turned (facing S, record yaw -170); continue at the checkpoint no f54 call; DLC 2 ceremony flashback not played. `build_chain.py check` / `replay B295_rottarget` not run (no baselines here) |

## B292, Dec 2026 (Windows; offline, four files A / B tested in game)

| Build | Change | Status |
|---|---|---|
| B292_uiinit | B291 + `tools/ui_init_fix.py`: 2 387 init words of UI element members in 31 DLC scripts of 24 unit DRMs (DLC 2: 2 044 words, 21 scripts, 14 DRMs; DLC 1: 343 words, 10 scripts, 10 DRMs) that the converter had written per label instead of per field: floats through the Symbol map (0.1 -> `0xcccd334f`), u32 fields and the colour `ff606060` as two u16, the PC-only field 0. Among them the flags word of the colour timeline of the DLC 2 caption screen 26728 (`+0x628`, `00010000` -> `00000100` in the four DRMs that carry it): with `00010000` the timeline never notifies the screen at its end, so the game stays black and paused after the treasure room cinematic of ceremony visit 2. The text ids of these members are already right on B291 (B291_uitextid sets the same 177 words to the same values); the step leaves them. New helpers `tools/dlc_script_pairs.py`, `script_member_pairs.py`, `script_init_from_pc.py`, `script_func_list.py`, gate `tools/ui_text_init_scan.py`, `docs/data/script_clash_ids.json`; `dlc_generic.locmap_path()` (`TRUDLC_LOCMAP`). 24 DRMs | Offline on the 289 kit DRMs with an Xbox source (B289 kit rebuilt, then B290_texcount and B291_uitextid applied with their tools): `proof` 0 contradictions (pinned counts equal), re-scan 0, `ui_text_init_scan` 473 anchors 0 broken, `uitextid` / `texcount` / `uidebug` scans exit 0 on the result, timeline flags `00010000` 263 -> 36 (the 36 are in Script 72, not a UI element). In game, same save, only the four 26728 DRMs swapped: B289 files stay black (the timeline's notify flag `+0x21` stays 0), the fixed files play on; these four B292 files are byte for byte the tested ones (MD5). `build_chain.py check` / `replay B292_uiinit` not run (no baselines here) |

## B291 — Dec 2026 (Windows; offline only, not played yet)

| Build | Change | Status |
|---|---|---|
| B291_uitextid | B290 + `tools/uitext_id_fix.py`: 993 text ids of `uitext` script members that the converter had written through the Symbol map instead of the text map (Xbox 30 `MEDITERRANEAN SEA` had become PC 30 `Are you sure?...`). DLC 1: 842 in 12 unit DRMs (the DLC copies of the chapter title Script 72, title-update error screens, the golden shotgun unlock screen); DLC 2: 151 in 14 unit DRMs (objective / hint revealed pop-ups, the skip-cutscene prompt, an area name list, error screens). 110 fields of PC base copies (DLC 2 Script 72 members 54..59, Script 73) are the PC game's own data and stay as they are. 26 DRMs | Offline: 21 gates exit 0 (the 20 of B290 + `uitextid`), re-scan 0, the PC English text of every fixed id equals the Xbox English text, `build_chain.py replay B291_uitextid` = B291 (488 files). Not seen in game; which of these screens the PC shows is not known (the error screen and the unlock screen are never opened on PC 1.1) |

## B290 — Dec 2026 (Windows; crash fix, played)

| Build | Change | Status |
|---|---|---|
| B290_texcount | B289 + `tools/texlist_count_fix.py`: the texture-list group count 4 of DTP 20369 in `dlc_fx_cine_thrall_death` (the pack11 copy taken in B288 had it in Xbox byte order, `0x04000000`). `0x52b360` walked past the section after the object load and crashed at `0x52b4a0` | Crash seen in game 2026-12-09 on the B289 kit (entering `dlc2_ceremony_room`, and again on resuming there with the plugins off). Played 2026-12-09 with the fixed file (B289 exe): the save resumes and `dlc2_ceremony_room` loads, no crash. Offline: 20 gates exit 0, 1 word in 1 file, `build_chain.py replay B290_texcount` = B290 (488 files). The B289 kit has the fault |
## B283–B289 — Dec 2026 (Windows; offline only, not played yet; B289 kit published as a test pre-release)

Each build applies the merged check / fix tools to the previous one, in sequence; on the final tree every scan / check of those tools exits 0, the base-game proofs pass (Xbox base layers available) and `libgate` passes at derive time.

| Build | Change | Status |
|---|---|---|
| B283_lukasfix | B282 + #18 (silent waves 1 784 -> 0, costume clone), #19 (sonar map meshes, 18 maps), #20 (215 SoundPlex wave ids), #22 (8 melee record words). 47 DRMs | Offline |
| B284_lukasfix2 | B283 + #24 (machine column), #25 (machine room cast members), #26 (half-swapped f32), #29 (typed record families, 296 words), #30 (player chart), #31 (generalbank TU input bindings + player list), #32 (particle / light bytes), clone rebuilt. 25 DRMs | Offline |
| B285_lukasfix3 | B284 + #35 (event lists), #36 (thrall extension data), #38 (chunkdoll owner id), clone rebuilt. 6 DRMs | Offline |
| B286_unitid | B285 + `tools/unit_intro_id_fix.py`: 3 water volume links and the first UnderWaterRay record (instance id of the underwater light rays) of 10 DLC units were run through the Symbol id map (now the Xbox intro id); the `dlc2_goo_room` water volume flag byte `+0x70`. 12 DRMs | Offline |
| B287_rays | B286 + rule `unitid` extended to every UnderWaterRay record (#40 fixed only record 0): 20 words in 5 DRMs (8 Symbol-map values, 12 ids swapped as u32 in `dlc_dungeon`). Data parity: the ids name no DLC instance, so no visible change is expected | Offline |
| B288_pack11 | B287 (#42) + the pack11 copy of the 9 names present in two packs (Xbox archive priority), rebuilt keeping the shipped sections pack11 did not change. 9 DRMs | Offline |
| B289_uidebug | B288 + #48 `tools/uidebugtext_fix.py`: 415 `uidebugtext` init words (flags, floats and colours that the converter had written as Symbol u16 halves) in 46 members of 24 unit DRMs: the golden shotgun unlock screen (`dlc_dungeon` script 23339) and the countdown digit of the title-update error screen. PC 1.1 does not show these screens, so no visible change is expected. 24 DRMs | Offline: 19 gates exit 0, `build_chain.py replay B289_uidebug` = B289 (488 files) |
| B289 exe | B274 exe + exe chain stage 37 `tu77bd80` (`work/ws/b289_hudicon/patch_tu77bd80.py`, catalogue entry `ours.tu77bd80`): weapon kind 5 = the golden shotgun gets its own HUD icon, as in the title update (PC 1.1 shows the pistols' icon). md5 `746e02d9` | Offline: `rebuild.py catena` from the Steamless output reproduces every stage; `exe_patches.py diff` = the 3 ranges of the entry, profile `b289`; same bytes the community fork played on 2026-12-07 (icon seen in game there), not played with our exe |
| B289 kit | `build_release_kit.py`: shader gate (0 ABS_CONST / SINCOS_SAME, 0 of 2547 PS with two constant registers), 483 of 484 files patched from the player's own files (only `MD5.txt` carried as written), 38.1% literal, manifest `docs/data/B289_uidebug.kit_manifest.json` | Offline: install test into a scratch game folder = B289 + exe by MD5 (484 files + `tru.exe`), `--verify` 485 OK |

The B283–B289 kit has not been played as a whole. #18 and #20 have been in the build chain since B283 (step 12 `B283_lukasfix` of `tools/build_chain.py`). Separately, they were verified in game on Dec 10, 2026, on a GOG-exe B270-based DLC 2 tree: the shadow-power swish and DLC handgun firing sound were audible after both rules. See `docs/FINDINGS.md`.

## Installer — Dec 2026 (not in a published kit yet)

| Area | Change | Status |
|---|---|---|
| GOG | `scripts/install_dlc.py` accepts the GOG `tru.exe` (`76b4da2f…`) without Steamless: it zeroes the two ranges in which it differs from the Steamless output (DOS-stub area `0x40..0xFF`, 16 padding bytes at the end of `.text`), checks the result is `56d1ce2d…`, then applies the same exe patch. Steam path unchanged | Offline: whole-file MD5 proof; installer run on a synthetic kit with a reconstructed GOG exe (installed exe = reference, `--restore` gives the GOG exe back), Steam exe and a wrong exe (refused). GOG run by a contributor (offline installer 1.1, real GOG exe): install, `--verify`, `--restore` OK, DLC 1 played |

## Tools, Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Build without the release kit | `tools/kit_dependency.py` (with `tools/kit_inspect.py` and `tools/kit_rebuild.py`) lists which files of a kit a build of your own already produces; the table for B138 and B270 is `docs/data/kit_dependency.tsv` (B270: 7 files come only from the kit, see FINDINGS "Files the release kit still ships"). `tools/globalsoundinfo_build.py` builds `globalsoundinfo.drm` from the player's PC file and the recorded title update edit (`docs/data/globalsoundinfo_tu.json`). The tools read local paths from `trudlc.settings.json` (copy of `trudlc.settings.example.json`, ignored by git; `python -I tools/settings.py --check`) | Offline |
| Sound groups 77 / 78 (DLC 2) | `tools/globalsoundinfo_build.py` writes the TU form by default: the u16 DSP kind of the two new groups (77 echo, 78 chorus) as the title update has it, so they get their effect on PC; `--kit-form` gives the B138 / B270 kit bytes (no effect). Gate: the recorded raw md5 of each form | Offline build; heard in game on a build of our fork |

## B282 — Nov 2026 (Windows, native D3D9; kit not published)

| Build | Area | Change | Status |
|---|---|---|---|
| B282_waterlink | DLC2 / DLC1 water volumes | The linked instance id and the flags of the water volume records are u16 pairs, not 32-bit words: 27 words in 11 DRM (DLC1 7, DLC2 20) were whole-word swapped, so the PC read linked id 0; 3 values that match neither byte order are left alone. `tools/watervolume_ids.py` checks and fixes them (base game 55 / 55, B281 fixed to exit 0). Found by the community fork, re-checked against the base game | Offline |

## B276–B281 — Nov 2026 (Windows, native D3D9; kit not published)

Data fixes derived from the rules of the community fork (LukasKurthRocks, each one re-checked against the Xbox data) and from the machine_room investigation. Every build was installed in the owner's game after the offline gates (484/484 files compared); none is confirmed as a fix in game yet.

| Build | Area | Change | Status |
|---|---|---|---|
| B276_scriptclash | DLC2 thralls | The base thrall script of DLC2 (12433, 152 bytes) clashed with a base-game script and was renumbered to 26893, plus 72 ids in 16 DRM. Crash `0x5976a3` when the thralls were unloaded (`work/ws/b276_scriptclash`) | Offline |
| B277_lukas | DLC2 data | 42 words in 22 DRM: PDA on the D-pad, LT lock, thrall generators, id words, fx nodes, external tuning (`work/ws/b277_lukas`). Read-only inventory of what is still missing: `work/ws/lukas_check/inv` | Installed; machine_room still broken |
| B278_relayout | DLC2 effects | 6 FX DTPs stored as a record table were re-strided from 0x24 to 0x28 (sml / tiny / tongue torches, cine_object, goo_cannonball, goo_upcolumn_pit). Base check 25/25. `dlc_fx_bloom` is left out: its section has to be widened first | Installed; machine_room still broken |
| B279_unitcurve | DLC2 / DLC1 units | 283 words of the u16[64] curves of the unit DTPs (machine_room 243 = 10 curves, ceremony_room 29, DLC1 dungeon 6, caverns 5). Base check 435/435 | Installed; no change seen |
| B280_markup | Models | 14 words of model MarkUp records (DLC2 machine_column level 1: 5 ids read as 0 and 1 float; DLC1 pillar_of_doom a/b: 8 ids) | Installed; no change seen |
| B281_natnull | DLC2 final | 11 calls to native `achievement` neutralised. The PC has 16 achievements, the Xbox title update 21: in `050_crush` (cinematic_object 12164, script 26418) the call to index 17 left the final stuck on a black screen | Installed, not yet tried |

**machine_room.** The room is unlocked with a corrected savegame ("Savegame 8": 2 bytes in the column record, `work/ws/machine_room/trusave_colpatch.py --min`; savegame tools `trusave.py` / `trusave_reset.py`). With it the structure appears complete and the game goes on past it. The live fault at the third switch (column part 0 stays at its second stage; pillars, rays and one yeti are never born) is still open: [REPORT.md](work/ws/machine_room/REPORT.md).

Tools: `tools/win_diag/dump_once.ps1`, and `tools/audio_parse.py` now finds ffmpeg on Windows.

## B271–B275 — Nov 2026 (Windows, native D3D9; kit not published)

Work moved from the VM to a Windows PC with the real game (native Direct3D 9). The exe chain was rebuilt byte for byte on Windows (`work/ws/exe_chain`, `CATENA.md`). New diagnostics run next to the game (`tools/win_diag`: TruLive recorder, game control, apitrace capture).

| Build | Area | Change | Status |
|---|---|---|---|
| B271_cmp2c | Shaders | B270 + 56 DRM with the pixel-shader forms rejected by native D3D9 rewritten | Played |
| B272_typelist | DLC2 rock veins | 9 u8 markup-type lists in the movement-mode filters of doppelganger DTP 20212 had been converted as 32/16-bit words, so type 22 (vein) was read as 0. Restored to the Xbox bytes (`work/ws/dlc2_tuport/data_fix/typelist_fix.py`) | Played |
| B273_typelist2 | DLC2 rock veins | Same fault in the profile-level list of the fall modes 44/46/106/117 (`typelist_fix2.py`). **Dropping onto a vein with the shadow now grabs it, as on Xbox** | Played, fixed |
| B274 (exe stage `tu616`) | Ledges grabbed while falling | The title update changed the "floor below the ledge" threshold of the ledge band test (PC `0x7260b0`, constant `0x85e4ac`): retail −628.94, TU −616.30. In goo_room the eitr pool is 625.9 below the ledge under the vein, so the PC rejected it. One float in `.rdata` (`work/ws/b274_tu616/patch_tu616.py`). A scan of all TU float constants against retail found no other value change (`tu_fconst_scan3.py`) | Played, fixed |
| B275_tgflag | DLC2 machine_room | Terrain-group mask of group 14 (one tier of the central structure) converted as raw bytes (0x00200000 instead of 0x2000). Only case in the 190 DLC DRMs (`work/ws/machine_room/tgflag_scan.py`) | Played |

Still open: the "transparent wall" in machine_room (a collision-only rectangle with no geometry in the data, identical on Xbox; an apitrace capture shows nothing is drawn there, so it is probably by design — see `work/ws/machine_room/REPORT.md`), the incomplete goo columns, and the shadow "teleport" between ledges (A19).

## B270 — Nov 2026 (release build `B270_acqua`; kit not published)

B270_acqua is B269_nativo plus two fixes to how a vertex shader feeds a pixel shader (COLOR0). Both are verified offline only; B270_acqua was installed in the VM and the dungeon water is no longer black; the rest of the build is as B269_nativo (not played through yet).

| Area | Change | Why |
|---|---|---|
| DLC1 dungeons: water (material 20262 in `dlc_caverns`, `dungeon_main`, `dungeon_sewer`) | VS 976 → 164. VS 164 is the same base-game vertex shader with vertex colour, copied byte for byte from the PC game | Surrogate VS 976 did not write COLOR0. The water PS takes its alpha from it (`oC0.w = MaterialOpacity * v0.w`), so with a newer driver the input was 0 and the water was invisible: "black water". The Xbox shader passes the vertex colour |
| DLC2 treasure room (material 26584) | VS 831 → 243, the twin with vertex colour already in the file | same missing COLOR0, here the alpha of an additive layer |

Still open in B270, in addition to the B269 list below:

| Issue | Notes |
|---|---|
| Guillotine `dlc1_uo_guillotine` | pixel shaders 738/739 discard on `v0.w`, which vertex shader 211 never writes. Not fixed |

## B269 — Nov 2026 (kit `trudlcport-kit-B269.zip`, kit format 2)

**Lara's Shadow (DLC2) is now converted and can be played.** This release also needs a new install procedure:

- **Installer and kit, format 2.**
  - The installer needs `pack11.000` as well. Files shared by both DLCs are built for both. `--dlc1-only` exists but is untested.
  - The exe patch now starts from the **Steamless** output of your own `tru.exe` instead of the encrypted Steam exe, so the kit no longer carries the game's code.
  - Xbox textures are converted on your PC (`tex_convert.py`, needs `numpy`) instead of travelling inside the patches.
  - Each installed file is re-read from disk and checked. `--verify` and `--restore` use an install record.
- **End credits.** The credits movies are no longer in the kit. `--credits` builds `credits_DLC1.bik` and `credits_DLC2.bik` on your PC from your own `.wmv` files (Windows, ffmpeg + RAD Video Tools). Without them the game hangs on a black screen after each final cutscene.
- **Native Direct3D 9.** The pixel shaders with forms that Windows' own D3D9 rejects on AMD are rewritten. On B269_tubi there were 240 of them: 228 `cmp` with `-|c|` and 12 `sincos` with destination = source. This is offline only; please run the native test v3.
- **What was played.** The release build is **B269_nativo**, which is B269_tubi plus the shader rewrite. B269_tubi was tested in the VM; B269_nativo is in its first VM test (TEST 56) and has not been played through yet.
- **Lock the game to 60 fps**, as before.

### What changed since B138, in plain words
| Builds | Area | Change |
|---|---|---|
| B139–B141 | DLC2 start | 210 new files converted from `pack11`. The opening cutscene starts, the doppelganger outfit is forced, and the effect ids of the first fight are mapped to PC ids |
| B147–B158 | Materials (DLC2, back-ported to DLC1) | 98 lit materials rebuilt with new shader libraries, dedicated libraries for the materials with no PC donor, missing-texture placeholders, back-buffer flags, and the RGB light bridge in transplanted libraries |
| B159–B213 | Doppelganger and thrall data | Tens of thousands of data words that the generic converter had byte-swapped the wrong way: behaviour graph, tuning, action lists, block tables, id references. Where possible each word was checked against an independent PC oracle (the PC Lara class 850); the rest was decided with context models trained on the base game and cross-checked with the data audit. The fixes were back-ported to the DLC1 costumes |
| B202, B216, B218 | DLC menu | Mission descriptions no longer overlap the title (wrapped as on Xbox) |
| B215–B236 | Doppelganger crashes and controls | Fixed crashes on spawn, actions, animation index and node lists. The black screen when jumping at a rock vein is gone (movement profile 26 was big-endian), and so is a vein marker with swapped bytes |
| B230–B231, B238–B245 | Doppelganger look | Green arms (normal map on the colour sampler), cube map, flat normals, trousers |
| B237, B246–B247 | Combat | Q/E punches and kicks deal damage. Fixed the crash on Shift+E (FX id). Distortion and trail of the shadow attack are restored without the black overlay |
| B251–B258 | Data audit | 24 + 71 more (type, index) words swapped at 32 bits. This fixes the crash after the Natla cutscene (`0x444c62`), on the cannonball, Natla pod and pistons, and on bridges, columns and pipes |
| B259 | Ceremony room | Its cutscene now starts (script message 103) |
| B260–B261 | Lighting | Irradiance probes of ceremony_room and dungeon fixed, so the doppelganger and thralls are no longer magenta near goo or while shooting. Goo cannon materials fixed |
| B264–B265 | Goo | Waterfall and goo materials fixed. The four ceremony-room goo FX are **switched off** (they drew wrong shapes) |
| B266–B268 | Ending, scripts | DLC2 final sequence (wrong script symbols that left the game paused on a black screen), 11 DLC1 scripts, yggdrasil_end camera spline, goo converter. Script vtable slots 14 and 31 match the PC layout |
| B269 | Machine room | The dark extending bridges and goo pipes (materials 22915/25901) get their translated Xbox shaders. On top of that comes the native-D3D9 shader fix above |

The **exe** chain also gained, step by step, these patches (all on the Steamless exe, offline-verified and then played):

- title-update code the PC exe lacked, needed by DLC2 (wall-run, attacks);
- crash guards;
- the cloth time step for the doppelganger's hair when time is scaled;
- a fix for the ChunkDoll geometry;
- a larger SweepAndPrune pool (3000, like the Xbox title update);
- a guard for NPC camera shakes.

### Should be fixed: please report in game
- [ ] No "display driver" box on a real GPU with Windows' own D3D9 (run the native test v3 if it still appears)
- [ ] DLC2 end: final cutscene → crush cutscene → credits → menu (needs `credits_DLC2.bik`)
- [ ] Machine room: extending bridges and goo pipes are no longer black
- [ ] DLC1 still fine from start to end credits on B269 (it received many back-ported fixes)

### Still open
| Issue | Notes |
|---|---|
| Flicker on Natla, the doppelganger and the throne in the Natla cutscene | block-shaped patches. Cause not found (duplicated instances and lights excluded) |
| Wall-run on rock veins in some places | on B269 one vein in front of the doppelganger reported `NONE` in the F8 menu. To be checked spot by spot |
| Ceremony-room goo FX switched off | they rendered wrong shapes. To be re-enabled once understood |
| Machine-room terrain material 26622 black | fix ready but needs the Xbox vertex shader too (UV scale) |
| Material 25165 (goo grinder / converter) black | surrogate shader with real parameters. Not fixed |
| Glow pass without alpha clip in some goo libraries | translator bug found in B269. The affected libraries need regenerating |
| Rare FMOD crash at start-up, golden shotgun, dungeon material 23211 | unchanged |

## B138 — 21 Oct 2026 (kit `trudlcport-kit-B138.zip`)

Update of B132. Re-run `install_dlc.py` with the new kit: the previous `mods\` is kept as `mods_backup_<date>`. Start a **new DLC game** and remember to **lock the game to 60 fps**.

**Everything new in this release is offline-verified only: B138 has not been played yet** (B132 is the last build played end to end).

### What changed since B132
| Build | Change | Why |
|---|---|---|
| B133 | 274 pixel shaders rewritten (26 DRM): `cmp` with a negated-absolute constant and `sincos` with destination = source, the only two forms the original PC game never uses. Each one is bit-equivalent in our shader VM | Windows' own Direct3D 9 rejected them, which is the probable cause of *"A problem has occured with your display driver"* on real GPUs |
| B134–B137 | Physics-joint bytes that the converter had turned into 32-bit integers: grapple puzzle of **pillory** (`bend_switches`: the whole mechanism moved when pulling a switch), **dragon_slider** in the dungeon (20 words: plates/unlocking), 4 **bat generators** in level1_start (bat count was 65535/768 instead of 3) | found by comparing every mechanism against 1415 base-game joint words (0 differences) |
| B138 | 39 `.mul` audio files re-encoded for the game's own decoder (it ignores nibble 0; the port had used the FSB convention): DLC music, radio/VO, intro and final cutscene audio | "crackly" DLC audio reported by testers (≈432 clicks/min, now ≈9 in the offline emulation) |

### Should be fixed by this build — please report in game
- [ ] **No more "display driver" box on real GPUs without dgVoodoo2/DXVK** (B133). If it still appears, run the native test and send `native_report.txt` ([TROUBLESHOOTING](docs/TROUBLESHOOTING.md)).
- [ ] **DLC music, voices and cutscene audio no longer crackle** (B138).
- [ ] **Pillory:** pulling the two grapple switches lowers the mechanism instead of moving the whole thing (B134–B137).
- [ ] **Dungeon:** dragon slider plates go up/down and unlock the way (B134–B137).
- [ ] **First area (level1_start):** the bats appear in the right number and the frame rate stays fine.

### Still open / may still be wrong
| Issue | Notes |
|---|---|
| Rare crash right at game start | FMOD audio initialisation fails and the game ignores the error; just start it again |
| Golden shotgun (unlocked after all treasures) | needs title-update scripts/tables the PC exe lacks; untested, may crash when equipped |
| Dungeon material 23211 | small visual defect (texture layout), needs a shader transplant |
| Blue reflection on Lara at the four thrall portals (balcony) | probably faithful to Xbox, unconfirmed |
| Thrall in the dungeon reveal cutscenes | no data difference found; unconfirmed in game after the AI/navmesh fix |
| Torch looks like a cone, fog/attenuation differences | torch data identical to Xbox; not understood |
| Arched window (materials 22588/22589) | never confirmed |
| Watervolume field `+0x10` | unknown namespace; water works since B105 |
| ~200 data words of mechanical objects, 224 DTP words | no offline rule; would show as odd behaviour of a mechanism |
| DLC2 *Lara's Shadow* | not converted |

Details per area: [docs/STATUS.md](docs/STATUS.md).

## B132 — 19 Oct 2026

First public release: **Beneath the Ashes playable from start to end credits** on the Steam PC game, with a one-command installer that
rebuilds the build byte for byte from the player's own files. Fixed since B90: enemies frozen (navmesh), crash when collecting DLC
treasures, cobwebs, black ceiling in pillory, black water textures, pause-menu QUIT, end-credits hang, many data fixes.
