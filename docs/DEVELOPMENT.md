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

## Using a coding agent

To **install** the DLC, open this repo in your agent and say:

> Install the Tomb Raider: Underworld DLC port for me following `docs/INSTALL.md`. My game is in `<path>`, my Xbox DLC files are under `<path>`. Download the latest release kit, run the installer with `--check` first and show me the result before installing. Do not delete anything.

To **continue the development**, say for example:

> Read `README.md` and `docs/AGENT_GUIDE.md`. My PC game is in `<path>`, my Xbox 360 files are in `<path>`. Check my inputs, build the patched exe, and then work through `docs/PIPELINE.md` to produce the `mods/` tree, verifying against `docs/data/B90_gold_L4.manifest.tsv`. Stop and ask before touching anything inside the game folder.

## Language note

All documentation is in English. Source-code comments, docstrings and some log strings inside the scripts are largely in **Italian** (the original working language); the code is otherwise self-explanatory and each guard tool prints its exact patch bytes.

## Credits and third-party software

Not included, needed by the setup: [ModLoader](https://github.com/TombRaiderModding/ModLoader) (GPL-3.0), [TRLAU-Menu-Hook](https://github.com/TheIndra55/TRLAU-menu-hook), [dgVoodoo2](http://dege.fw.hu/), [Steamless](https://github.com/atom0s/Steamless), and (for analysis) Ghidra. The Xbox 360 executable analysis used XenonRecomp's `xex_dump`/`XenonAnalyse`. Thanks to the Tomb Raider modding community for the cdcEngine tooling.

## Building a release kit (format 2)

`tools/release/build_release_kit.py` runs the whole build on any OS (Windows included) and stops at the first failing step:
`python -I tools/release/build_release_kit.py --baseline <name> --exe <final exe> --exe-md5 <md5> [--pc DIR] [--dlc DIR]`.
Before the steps below it runs the native D3D9 shader gate on the baseline (0 `ABS_CONST`, 0 `SINCOS_SAME`, 0 pixel shaders
with 2+ different constant registers in one instruction); after them it installs the kit into a scratch game folder
(`scripts/install_dlc.py`, then `--verify`), compares every installed file and `tru.exe` by md5 with the baseline, and zips
the kit. Nothing is published. The tools find the repository from their own location; `--pc` (default `<repo>/pc`) and
`--dlc` give the PC archives and the Xbox DLC folder.

The steps, also usable one by one from `tools/release/`:
1. `map_sources_kit.py --baseline <name>`: for each file of the baseline, the user-owned source it is patched from (`pack10`/`pack11`/PC archives, donor for clones) and the DLC it belongs to. A name in pack10 and pack11 is patched from the pack11 copy (the one the Xbox loads), unless
   both copies are byte-identical: then from pack10, so it stays a DLC 1 file. Only `MD5.txt` may have no source.
2. `build_patches_kit.py --baseline <name> --exe <final exe> --exe-md5 <md5>`: bsdiff4 patches between decompressed DRMs, with the Xbox textures converted by `scripts/tex_convert.py` as an extra source (the installer runs the very same `build_old`/`finish` code from `scripts/install_dlc.py`); the exe patch starts from the Steamless output. Every patch is re-applied and checked before it is written.
3. `patch_audit.py <kit>`: per file, how many output bytes are literal inside the patch (bsdiff "extra" block) instead of derived from the user's files. Use it before every release.
