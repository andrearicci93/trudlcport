# Instructions for coding agents (Claude Code, Codex, …)

Project: PC port of the Xbox 360 DLC of *Tomb Raider: Underworld* (DLC1 "Beneath the Ashes", DLC2 "Lara's Shadow") through ModLoader. Read this file first, then the docs in the order below. The human you work with decides the direction and does the in-game testing; you do the investigation and the implementation.

## Read first (in this order)
1. `README.md`: what the project is and what is supported.
2. `docs/STATUS.md`: what works, what is open, where we stopped. Check it before starting: your topic may already be partly done or a known dead end.
3. `docs/AGENT_GUIDE.md`: full agent brief (ground rules, tasks A–E, entry-point scripts).
4. `docs/DEVELOPMENT.md`, `docs/PIPELINE.md`, `docs/FINDINGS.md`, `docs/INVESTIGATION.md`: repository map, build pipeline, verified engine/format knowledge, open questions.
5. `CHANGELOG.md`: what each build changed. Add an entry for every change that ends up in a build, as a fragment in `changelog.d/` (see "Build chain and changelog").

## Hard rules
- **Never commit game data**: no DRM/CDRM, bigfiles, `.exe`, `.mul`, Xbox files, converted `mods/` trees, decompiler output, dumps. `.gitignore` blocks the common extensions; do not work around it. Binary patch kits are published only as release assets by the owner.
- **Never touch the user's game folder without asking.** Keep a backup of `tru.exe` and `mods/` first. Never delete or overwrite without an explicit yes, and look at the target before doing it.
- **Baselines are immutable.** Derive a new one (`tools/baseline_derive.py`), never edit in place.
- **Code first, no blind exploration.** Read the code and build an offline check (oracle) before asking the human to play. Run the static gates on any new `mods/` tree before testing it.
- **One lever at a time.** One hypothesis, one minimal change, one gate, one in-game check. Mixed changes make results unreadable.
- **No private data in the repo**: no personal paths, usernames, emails or tokens. Use placeholders such as `/path/to/` (`scripts/set_root.sh` rewrites them for a checkout).
- **Fixes apply to both DLCs.** A conversion fix found for DLC2 must be checked (and applied if needed) on DLC1, and the other way round.

## Reporting
Say exactly what was verified **in game**, what only **offline**, and what is a **hypothesis**. If a test fails, report the output as is. Sanity-check every harness: change an input that should matter and confirm the output moves; several earlier conclusions had to be retracted because a harness was wrong. Do not write "should work" without proof.

## Supported setup and game versions
- Supported: Steam PC build of Tomb Raider: Underworld, patched `tru.exe` (see `docs/INSTALL.md`, `docs/SETUP.md`). The installer also accepts the GOG exe, normalised to the Steamless output (offline proof, not yet played with the kit), and refuses other builds (retail DVD, other exes) on purpose rather than produce a broken result.
- The development environment is Windows 11 (VM) with dgVoodoo2 plus a native D3D9 test path (`tools/win_diag`, branch `native-d3d-test`). macOS/Linux is enough for the offline tools.
- Work on a GOG install is welcome as research, but state clearly which build a result was tested on, and do not break the Steam path.
- Python tools: use a venv, `python3 -m venv tools/venv && tools/venv/bin/pip install -r requirements.txt`, then run `tools/venv/bin/python -I tools/<x>.py`.
- **English is the project's official language**: docs, code comments, docstrings, messages, commit messages and PRs. Some older scripts and
  notes are still in Italian, a leftover from when the project was one person's private workspace; they are being translated in small
  batches. Write new text in English, and do not translate strings that other scripts parse or compare.

## Workflow for contributors
1. Fork (or, if you have write access, branch) from `main`; **one branch per topic**, for example `flashlight-shadow`. Never push directly to `main`, `release-b138` or `native-d3d-test`.
2. Open a **draft PR early**, even rough, so nobody duplicates work. In the PR description: the goal, the hypothesis, the files touched, how it was checked (offline / in game), and which game build (Steam / GOG) it was tested on.
3. Before starting a topic, comment on the related issue (or open one) saying what you are going to work on.
4. Save findings next to the code: a short note in `docs/FINDINGS.md` (verified facts) or `docs/INVESTIGATION.md` (open questions), plus the script that reproduces them in `tools/` or `work/ws/`. Put raw outputs that are large or derived from game data outside the repo.
5. Keep commits small and focused; do not reformat unrelated files.
6. Before a PR that adds or changes Python tools, run `python -I tools/import_audit.py` on the checkout you push: every import, also inside functions, must resolve (exit 0). A test run that reuses cached inputs does not reach every import. A helper that comes with a later PR is loaded through `_require()` (clear message, listed as OPTIONAL).
7. New tools read machine paths (game, Xbox files, kit, output) through `tools/settings.py`, never written into the source; `python -I tools/path_audit.py check` must stay at exit 0 (see `docs/DEVELOPMENT.md`, "Paths").

### Build chain and changelog
- Do not edit `CHANGELOG.md` or the table in `docs/BUILD_ORDER.md` directly; add `changelog.d/<build>.md` and `docs/data/chain/<build>.json` (the table is written by `tools/build_chain.py list --write-doc`, the fragments are folded by `tools/changelog_assemble.py`).
- Name the parent step you built on; if it is not merged yet, write "after #n".
- Exe stages: build on the newest stage, take the next free mask bit, write "after #n".
- **Build plan** (`docs/data/install_plan/`, what players install from without a kit): it belongs to one finished build. A change to a finished file or another exe stage needs a new one, made by the maintainer: [docs/BUILD_PLAN.md](docs/BUILD_PLAN.md). Say so in the PR; never add a plan of your own build and never edit it by hand.

## Speed and memory rules

They come from measurements on the development PC (6 cores, 7 GB of RAM shared by several agent sessions). The limit there is
memory, not the processor: the same job took 62 s on a free PC and 224 s next to other jobs, and one converter alone asked for 6.9 GB.

**Running jobs**
- One heavy job at a time (more than about 700 MB, or several processes). If the machine has a shared job queue, use it. Count the
  memory of *all* the processes of a job, and tell subagents the same rule.
- Do not poll with `sleep`: start the job in the background and wait for its notification. Do not scan whole disks with `find`, `du`
  or `grep -r`; search the folder you need.
- Run only what the change can affect: the changed DRM files and the gates that read them while you work, then the full set of gates
  once on the final tree. A partial run is never reported as a full pass.
- Do not edit scripts that a running job is using; work in another worktree. After an error, find the cause before starting again.
- Look at the free disk space before a job that writes a lot, and leave some gigabytes free: a full disk makes the writes of every
  session fail. Remove your own temporary copies when the job is done; a tool with a cache limits its size.
- Check that a queued job really runs (its log grows, its process uses the processor): one that waits for input blocks the queue.
  In Git Bash, `cmd.exe /c` must be written `cmd.exe //c`; otherwise it opens a prompt and never ends.
- Stop only processes you started, and check their parents first.

**Writing tools**
- Process one DRM at a time and let it go before the next. Read large tables as a stream or from disk; do not load a big pickle whole
  in every process.
- What is proven on the base game does not change between builds: prove it once and keep the result. The key of a kept result is the
  *content* of everything it depends on (input files, code, data tables), never only a name or a date. When in doubt, compute it again.
- A gate judges each file from that file and the base game, keeps no state in module globals between files, and ends with exit code 0
  only when it passes. If it has to compare files with each other, say so in its docstring.
- Do a slow setup step (compiler environment, base tables) once per run, not once per file, and stop at once when it fails.
- The base trees and the working trees share hard links. Never write in place, never change the attributes of such a file: write a
  new file and replace the name.

**Claiming a speedup**
- Measure before and after on the same input, and report wall time, processor time and peak memory. Wall time alone depends on what
  else is running. Say whether kept results were used (first run or repeated run).
- Faster counts only with the same result: byte-identical output, or for a gate the same exit code and the same findings, also on a
  tree that *has* findings. Then break an input on purpose and check that the gate still fails.

## Which project does a change belong to?

Several projects build on this port. The category of a change decides where it lands - not who wrote it.
Ask in this order; the first "yes" decides:

| # | Question | Category | Goes to |
|---|---|---|---|
| 1 | Does the DLC need it to run as on the Xbox with the title update (crash, blocker, wrong behaviour, wrong data)? | `port` | this repository |
| 2 | Does the Xbox do it this way (retail or title update) and the PC does not? Xbox evidence required (capture, data or code comparison) | `parity` | this repository, optional; the maintainer decides |
| 3 | Only for development or testing (debug menu, live link, tracing, data checks)? | `tools` | the tools fork |
| 4 | Only changes how the PC game is operated, not content or picture? | `qol` | the tools fork (player-facing helpers may be offered here) |
| 5 | Does it skip or change the game's progression or rules (unlocks, invulnerability, weapons)? | `cheat` | an optional extra (`extras/README.md`), opt-in, never on by default, shown apart in the installer |
| 6 | Anything else (the Xbox does not do it) | `enhancement` | an optional extra (`extras/README.md`), opt-in, off by default |

- Data fixes go here first ("upstream first"), even when they were found in a fork - and they apply to both DLCs
  (see Hard rules).
- **Exe-side changes come as findings, not as code.** The exe stage is built by the maintainer's chain and must stay
  reproducible, so a plugin that patches `tru.exe` for the port (e.g. shadow power, doppelganger, rock veins) is
  contributed as a note: addresses, original and new bytes, rationale, and a check script that verifies the bytes.
- Port plugins never depend on the tools (debug menu, live link). Everything that is not `port` is off by default.
- Put the category in the commit subject (`[port]`, `[parity]`, `[tools]`, `[qol]`, `[cheat]`, `[enhancement]`) and in the PR.

### Knowledge and documentation

- `docs/FINDINGS.md` stays the verified reference. Detailed engine knowledge is added topic by topic to
  `docs/ENGINE.md` (how: addresses, structures, byte orders) and `docs/TRU-Knowledge.md` (what, in plain words),
  each topic with the contribution it belongs to; open questions go to `docs/INVESTIGATION.md`.
- Every claim carries its level, with the words of "Reporting": **in game** (seen in the game), **offline** (proven
  by a tool, a data comparison or the code), **hypothesis**. Promote a claim to `FINDINGS.md` only once verified.
- Current state and evidence only: no session narration, no private package numbers, no links to private files.
- **Game data** means assets extracted from the game: audio, video, textures, DRM / CDRM, bigfiles, dumps. They never
  go into a repository. Allowed: the game's logic (addresses, structures, rules), reimplementations, and files you
  produced or generated yourself. Lists taken from game files (words, offsets) are decided case by case - small lists
  that document a fix are usually fine; ask before adding large tables.

## Useful entry points
See the table at the end of `docs/AGENT_GUIDE.md` (DRM reading, gates, material/texture lookups, shader harness, exe guards, crash dumps).
