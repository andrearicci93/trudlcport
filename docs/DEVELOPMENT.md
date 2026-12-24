# Development notes

Moved out of the README. Player instructions: [INSTALL.md](INSTALL.md). Paths below are relative to the repository root.

## Repository map

| Path | What it is |
|---|---|
| `docs/SETUP.md` | Which files you need and how to install the result |
| `docs/STATUS.md` | What works, what does not, where we stopped |
| `docs/INVESTIGATION.md` | What still has to be investigated, with hypotheses and the tools to use |
| `docs/PIPELINE.md` | How the build is produced, layer by layer, and which script does what |
| `docs/FINDINGS.md` | Verified technical knowledge about the file formats and the engine |
| `docs/LINEAGE.md` | History of the build steps (B1 → B90) |
| `docs/CATALOGS.md` | Offline catalogs built from your own game data (texture catalog: ids, owners, formats, previews, unresolved texture ids) |
| `docs/AGENT_GUIDE.md` | A ready-made brief for a coding agent (Claude Code, Codex, …) to run or continue the project |
| `tools/` | Converters (Xbox → PC), DRM reader/writer, shader translator pieces, exe patch tools, gates, VM helper scripts |
| `work/ws/` | Workstream scripts (shader translation, cutscene fixes, giro5/6/7 layers, code-first reverse engineering helpers) |
| `work/crash/` | Crash-diagnosis scripts |
| `scripts/` | `build_exe.sh`, `make_laa.py`, `check_inputs.py`, `verify_mods.py`, `set_root.sh` |

## Paths: settings file and path audit

Paths that differ per machine (PC game, Xbox files, release kit, output folder) are read through `tools/settings.py` from your own `trudlc.settings.json` (copy `trudlc.settings.example.json`; check it with `python -I tools/settings.py --check`). Many older scripts still have paths written into the source: the `/path/to/` placeholders that `scripts/set_root.sh` rewrites, drive letters, home folders. `tools/path_audit.py` lists them and keeps new ones out:

- `python -I tools/path_audit.py scan [--root tools] [--details] [--markdown]`: per file the fixed paths, the settings key that should replace each one (`REPO` = the checkout itself, `?` = no key fits) and whether the file already imports `settings`. Docstrings, help texts and messages are listed with `--details --all` but not counted.
- `python -I tools/path_audit.py check`: exit 1 when a file has a fixed path that is not in `docs/data/path_audit_baseline.json`. Run it before a PR that adds or changes tools. After moving paths to the settings file, write the baseline again: `python -I tools/path_audit.py baseline --write docs/data/path_audit_baseline.json`.

## Rebuilding from scratch (developers)

1. Read [SETUP.md](SETUP.md) and collect the required files.
2. `python3 -m venv tools/venv && tools/venv/bin/pip install -r requirements.txt` (Windows: `tools\venv\Scripts\`).
3. `scripts/set_root.sh` (rewrites the hard-coded path placeholders to your checkout).
4. `python3 scripts/check_inputs.py "<your TRU game folder>" --md5`.
5. Build the patched exe: `scripts/build_exe.sh <Steamless-unpacked tru.exe> out/tru.exe`.
6. Produce / obtain the `mods/` tree and check it with `python3 scripts/verify_mods.py <game>/mods`.

**Honest caveat:** the full chain from the raw Xbox files to the 279-file `mods/` tree was developed incrementally over ~90 derived builds and is **not yet a single one-command script**. The converters, the layers and the verification manifest are here; the glue is described in [PIPELINE.md](PIPELINE.md) and [LINEAGE.md](LINEAGE.md). A coding agent can follow [AGENT_GUIDE.md](AGENT_GUIDE.md) to rebuild it step by step and verify each step against the manifest.

## Data gates in one run and native helpers

`tools/gates.py` runs the read-only `scan` / `check` of the data gates on a `mods/` tree (`list` names them) and keeps every result
until something it was made from changes:

- `python -I tools/gates.py scan TREE --jobs 2`: one line per gate; exit 0 = all green, 1 = findings, 3 = a gate stopped with an error.
- `python -I tools/gates.py verify TREE`: runs each gate the ordinary way too and compares exit code and output. Do this after changing
  `gates.py` or adding a gate, on a green tree and on one with findings. The folder of the tree has to be named `mods`, as
  everywhere: some tools find the Xbox original of a file in a sub folder through that name.
- `python -I tools/gates.py selftest`.

A worker opens one DRM at a time for all gates, the proofs on the base game are kept, and a result is found again by the content of the
DRM, the source of the tool and the data files it reads. The cache is outside the repository (`TRU_GATE_CACHE`, default
`%LOCALAPPDATA%/tru-gates`), holds data derived from the game (about 2 GB, at most 5 GB of base results),
and can be deleted at any time; a run stops when the disk has less than 3 GB free. `--fresh` ignores it.

Six checks compare files with each other and are **not** part of the run; start them as before: `compared_words_fix.py`,
`material_lane_fix.py`, `texture_number_fix.py`, `shader_role_check.py`, `shared_number_check.py`, `stand_in_shader_fix.py`.
A new gate that judges file by file gets an entry in `GATES`.

`tools/native/build_dev.cmd` builds the optional `trudev.dll` (not in the repository): `build_patches_kit.py` then computes the bsdiff
patches natively, with the bytes of the `bsdiff4` package; without the library it uses that package. Check a build with
`python -I tools/trudev.py selftest`. `tools/native/vcenv.cmd` keeps the compiler environment, so a plugin build does not start
`vcvarsall.bat` every time.

## Using a coding agent

To **install** the DLC, open this repo in your agent and say:

> Install the Tomb Raider: Underworld DLC port for me following `docs/INSTALL.md`. My game is in `<path>`, my Xbox DLC files are under `<path>`. Download the latest release kit, run the installer with `--check` first and show me the result before installing. Do not delete anything.

To **continue the development**, say for example:

> Read `README.md` and `docs/AGENT_GUIDE.md`. My PC game is in `<path>`, my Xbox 360 files are in `<path>`. Check my inputs, build the patched exe, and then work through `docs/PIPELINE.md` to produce the `mods/` tree, verifying against `docs/data/B90_gold_L4.manifest.tsv`. Stop and ask before touching anything inside the game folder.

## Language note

All documentation is in English. Source-code comments, docstrings and some log strings inside the scripts are largely in **Italian** (the original working language); the code is otherwise self-explanatory and each guard tool prints its exact patch bytes.

## Credits and third-party software

Not included, needed by the setup: [ModLoader](https://github.com/TombRaiderModding/ModLoader) (GPL-3.0), [TRLAU-Menu-Hook](https://github.com/TheIndra55/TRLAU-menu-hook), [dgVoodoo2](http://dege.fw.hu/), [Steamless](https://github.com/atom0s/Steamless), and (for analysis) Ghidra. The Xbox 360 executable analysis used XenonRecomp's `xex_dump`/`XenonAnalyse`. Thanks to the Tomb Raider modding community for the cdcEngine tooling.

Included: [libsais](https://github.com/IlyaGrebnov/libsais) by Ilya Grebnov (Apache-2.0, `tools/native/libsais/`), used by the developer library `trudev` only; it is not part of a release kit.

## Building a release kit (format 3)

`tools/release/build_release_kit.py` runs the whole build on any OS (Windows included) and stops at the first failing step:
`python -I tools/release/build_release_kit.py --baseline <name> --exe-md5 <md5> --exe-source <Steamless output> [--exe <final exe>] [--pc DIR] [--dlc DIR]`.
Before the steps below it runs the native D3D9 shader gate on the baseline (0 `ABS_CONST`, 0 `SINCOS_SAME`, 0 pixel shaders
with 2+ different constant registers in one instruction); after them it installs the kit into a scratch game folder
(`scripts/install_dlc.py`, then `--verify`), compares every installed file and `tru.exe` by md5 with the baseline, and zips
the kit. The audit step is also the PC-literal gate of converter step 1 (issue #106, see step 3 below). Nothing is published. The tools find the repository from their own location; `--pc` (default `<repo>/pc`) and
`--dlc` give the PC archives and the Xbox DLC folder. `--jobs auto` (default) sets the worker processes of the gate and the install test from the CPU count and the free RAM divided by the worker peak measured in the last run (`OUT/release_jobs.json`; `tools/release/parallel.py`, one process-pool helper, largest items first). The patch builder is adaptive: files go largest first, and the next one starts while its estimated peak (base + MB of peak per MB of file, learned during the run from the workers' peak RSS) fits the free RAM left after a reserve and after what the files in flight have yet to grow; so the big files run one or two at a time and the many small ones on every core. A worker that dies (out of memory) does not stop the build: the files in flight run again one at a time with a higher estimate. Each finished file's manifest entry is kept in `OUT/patch_cache/` (outside the kit, keyed by its inputs and checked against the patch md5), so a build that stops goes on from the files it finished when it is started again with the same `--out`. On this 6-core / 7 GB machine RAM, not cores, is the limit.

The steps, also usable one by one from `tools/release/`:
1. `map_sources_kit.py --baseline <name>`: for each file of the baseline, the user-owned source it is patched from (`pack10`/`pack11`/PC archives, donor for clones) and the DLC it belongs to. A name in pack10 and pack11 is patched from the pack11 copy (the one the Xbox loads), unless
   both copies are byte-identical: then from pack10, so it stays a DLC 1 file. Only `MD5.txt` may have no source.
   Files in `PC_ORIGINAL` (converter step 5 of issue #106; today `l3_main_bedroom.drm`, a converted base-game unit no DLC unit refers to) are left out of the kit: the sources file lists them under `pc_original` with the md5 of the player's copy in `bigfile.000`, the installer checks that copy and writes nothing to `mods/`, so the game reads its own file.
2. `build_patches_kit.py --baseline <name> --exe-md5 <md5>`: bsdiff4 patches between decompressed DRMs, with the Xbox textures converted by `scripts/tex_convert.py` as an extra source (the installer runs the very same `build_old`/`finish`/`pc_sections` code from `scripts/install_dlc.py`). Every patch is re-applied and checked before it is written.
   `tru.exe`: when `--exe-md5` is a profile of the exe catalogue and its recipe, the kit gets no exe patch, only `{rel, md5, size, profile}` (kit format 4; the installer makes the exe, [INSTALLER.md](INSTALLER.md) "Where tru.exe comes from"). A new chain stage therefore first needs its profile in `docs/data/exe_patches.json` and `docs/data/exe_range_recipe.json`. Any other exe needs `--exe <final exe> --exe-source <Steamless output>` and gets a bsdiff4 patch from that output; without them the builder stops before the long build. `--exe-check <player's exe>` makes the exe once like the installer does; `--exe-only --out <kit> --exe-md5 <md5>` writes only the exe entry of a finished kit again (seconds). Self-test: `tools/release/test_exe_entry.py`.
   PC-copy source (format 3, converter step 1 of issue #106, `pc_copies.py`): the DRM parts the player's own `patch.000` / `bigfile.000` already hold are not carried by the patch. The manifest entry lists them in `pcsec` (archive, entry name hash, spec, part `h` header / `r` relocation table / `d` section data / `s` byte range, section index or offset, size, md5: our own metadata, no bytes); the installer reads them from the player's archives, checks each md5 and appends them to the bsdiff source. Parts taken: section data and relocation tables of 64+ bytes byte-identical to a PC part; for section data or a relocation table the port edited, the one of the PC section with the same type and section id, else one of the same type and size in a PC DRM that already gives parts; the header of the PC DRM that gives most parts. After `bsdiff4.diff` every patch goes through `bsdiff_refine.py`: a literal run that still holds 64+ bytes present in the patch source (bsdiff's heuristic sometimes misses an exact match) is rewritten as a zero-delta copy from the source (an ordinary bsdiff4 patch, the installer is unchanged). If the gate (step 3) still finds PC content in a patch, `build_release_kit.py` adds the PC byte ranges it found to those files (`--extra-parts`: part `s`, entry offset and length, plus the whole part a range starts in when that part has at most 64 KiB) and patches only them again (`--update`), at most four times; the build stops when a pass does not halve the failing bytes or the gate still fails after the last pass. The PC part index is a folder of flat `.npy` arrays next to the kit (`pc_parts_<key>`, key = md5 of the archive list with sizes and mtimes; game-derived, never published), memory-mapped by the worker processes. `--no-pc-copy` builds the old way (comparisons only).
   Install-time conversions (converter steps 3 and 4 of issue #106; `conversions()` in `scripts/install_dlc.py`, called by the builder too): a menu image (`!WAR` `.raw`) gets the player's Xbox image converted by `scripts/image_convert.py` as source (`img`: the Xbox copy whose conversion is byte-equal to the baseline file; `dlc_outfit_costume_n` is in pack10 and pack11 with flags word 0x10 / 0x70 and the same pixels, the baseline has the pack10 form); an Xbox DRM gets its animation, render mesh and terrain sections converted by `tools/convert_generic.py` / `mesh_convert.py` / `terrain_convert.py` as source (`conv`), with the tables pinned so every PC converts alike (DEC3N table from `docs/data/mesh_tables.json`, synthetic vertex format hashes, no terrain Y-hash table, ids not remapped): not exact conversions, the patch carries the difference. The installer finds those modules next to itself or in `../tools`. `--no-conv` builds without `conv` (comparisons only).
   Three more install-time sources of an Xbox DRM (issue #106 step 6 and the residue; FINDINGS "The port's shader libraries cannot be rebuilt byte for byte" and "Install-time sources for the other DRM sections"): `swap`, every other section (data tables, scripts, general, collision meshes, materials, objects ...) through `convert_generic.convert` with the ids not remapped (32-bit words, relocation table converted), then the same data with 16-bit words swapped; `shd`, only where the baseline has shader libraries that are no PC copy: every Xbox pixel shader of the DRM translated by `work/ws/shader4/xenos2sm3.py` + `sm3asm.py` (Xbox constant and sampler registers, boolean constants unset / all 0 / all 1); `xtex`, a texture section the port took from another Xbox DRM of the packs (`op` `tex`: its location and md5 in the manifest) or re-encoded (`op` `luma`: `tex_convert.luma_alpha_dxt5`, the cobweb texture 6610), or an Xbox texture the port renumbered (`xsid`: the Xbox id, e.g. 2079 -> 2226 of the DLC 2 costumes), recorded only when that conversion is byte-equal to the baseline section (an index of the texture ids of the Xbox packs and of the md5 of every converted Xbox texture, `xbox_tex2_<key>.json`, is written next to the kit). `swap` and `shd` are not exact: the patch carries the difference. The installer finds the translator in `../work/ws/shader4` and `../work/ws/xenos` (or next to itself). `--no-swap`, `--no-shd`, `--no-xtex`: comparisons only.
   Five more (FINDINGS "More install-time sources"): `swapmix`, the Xbox DRM header in PC byte order and the sections of `swap` once more with each word 32-bit or 16-bit swapped by a value test (mixed structures); `pcshd`, the 3 PC pixel shaders of the player's archives closest to each shader of a port library (4-token windows; the index `pcshd_<key>/` is written next to the kit), kept only where the patch with them has fewer literal bytes than without; `loc`, `local/locals.bin_NNN` rebuilt from the player's PC table of that language and the pack11 / pack10 tables (an id / index list, word-wrap widths and the zero offsets: no text); `xraw`, the Xbox `tr8\xenon-w` lists of pack11 / pack10 (raw and 32-bit swapped) for `objectlist.txt`, `unitlist.txt`, `objlist.dat`. Wave sections are muted with mute version 2 (the FSB4 / sample header too, checked by md5; `swapmix` gives each Wave pre-header and the muted header). `--no-pcshd`, `--no-loc` (also `xraw`): comparisons only. `pc_copies.plan` adds the headers of the 3 PC DRMs giving most parts.
   Shader-library recipes (`shdr`, `tools/release/shader_recipe.py`, FINDINGS "The port's shader libraries rebuilt from recipes"): for a DRM with port shader libraries the builder records each shader as instructions taken from pools the installer rebuilds (`install_dlc.shader_blobs` of the Xbox DRM, PC shaders listed in `shdr.pc`, the shaders rebuilt before), xor changes of registers / swizzles / masks, `def` floats read from the Xbox DRM (`x`), and only otherwise stored instructions (`g`); entry hashes are recomputed by `f4_build.make_hash` with a stored salt where possible. Each library is checked byte for byte when the kit is built and by md5 at install time; then `shd` / `pcshd` are not needed. `patch_audit.py` counts the stored glue and hashes as part `g` / type `shaderglue` for the literal gate. `--no-shdr`: comparisons only. The PC instruction index is `pcshd_<key>/instr.json`.
   Optional Xbox files (`install_dlc.OPTIONAL_ARCHIVES`: pack1 / pack2 under `--dlc`, `TitleUpdate.000` from `--xbox-tu`): a file whose exact bytes need one of them (text 5211 of `locals.bin_*`, the DLC 1 rumble entry) carries a `fallback` recipe (`needs`, `md5`; `loc` without those rows, `pad` with the port's entry copied from the PC entry `long_vol3_bridgecollapse`); the installer builds the fallback without the patch when such a file is missing and lists it in the install record (`fallback`). The kit builder checks that a `loc` fallback differs from the baseline only in the optional rows. `build_release_kit.py --xbox-tu` passes the title update to the builder and the install test.
   Install-time audio (converter step 2 of issue #106, `tools/audio_fill.py`): a `.mul` with audio blocks and a DRM whose Wave sections pair with the Wave sections of its Xbox DRM (k-th with k-th, as `wave_swap.py` paired them; same length and section header) are patched to the baseline with that audio **muted** (`audio`: the md5 of the muted file, the Xbox record of the `.mul`, the Wave pairs, the SNR of the baseline audio per channel / Wave against the Xbox stream decoded on the build machine); 1 MiB of zeros joins the patch source so the muted runs are copies, not literals. The installer decodes the player's Xbox streams with ffmpeg and encodes them: `.mul` with the `game` encoder of `mul_audio_nch.py` (#140), Wave sections with `wave_convert.xbox_wave_to_pc` (the FSB4 header hash, md5 of the name and the first 256 data bytes, is muted with the data). The result is the baseline md5 only where ffmpeg gives the same PCM: ffmpeg's XMA decoder is not bit-reproducible across PCs (see FINDINGS "XMA decoding is not bit-exact"), so the installer accepts other audio bytes when the rest of the file is exact (muted md5) and every channel / Wave is at most `audio_fill.TOL_DB` (1.0 dB) below the kit's SNR, as #142 gates its language files. The kit builder and the installer need ffmpeg with the XMA1 decoder (`TRU_FFMPEG`, PATH, or the installer's `--ffmpeg`; not shipped). The language files of #142 (`tools/lang_variants_build.py`, `docs/data/lang_variants_md5.tsv`) are built by the installer after the plain files into the same stage folder when the manifest has `lang_variants` (`--languages`, `--no-languages`). `--no-audio` builds the old way (comparisons only).
3. `patch_audit.py <kit> [--pc DIR] [--baseline DIR]`: per file, how many output bytes are literal inside the patch (bsdiff "extra" block) instead of derived from the user's files, and how many come from the PC-copy source. With `--pc` (what `build_release_kit.py` runs) it is also the PC-literal gate: it lists every stretch of 64+ consecutive bytes that a literal run shares with the content of the player's PC archives (every entry, DRMs decompressed; stretches that are only fill repeating with a period of 1, 2, 3, 4, 6, 8, 12 or 16 bytes are not counted) with its PC location, and exits 1 if any stretch has 128 bytes or more. Shorter stretches are reported only: after the PC-copy source and the feedback passes they are byte patterns that unrelated audio frames, texture blocks and data tables share by chance (the reasoning and the numbers are in the `patch_audit.py` docstring). About 15 minutes and 1.5 GB of RAM on the RC1 kit. Use it before every release. `--baseline` adds the literal bytes by DRM section type (EXTRA runs mapped onto the parts of the decompressed baseline file); `--sections TSV` lists every part with literal bytes (file, part, section index, type, id, size, bytes).
   Literal gate (issue #106 step 7, `--allowlist`, run by `build_release_kit.py` as step `4z_literal`): every literal byte of the kit (DRM parts, other files, `tru.exe`) must be covered by a row of `docs/data/kit_literal_allowlist.tsv` (file pattern, part, type, section id, byte ceiling, reason); the build stops when more than `--literal-limit` (default 0) bytes are outside it. A row is the explicit budget of one kind of residue: the exe code written for the port, and each kind of game-derived byte that no install-time source rebuilds yet, with the reason. A new kind of literal, or more bytes of a known one, fails the build until the allowlist is changed in a reviewed PR.
