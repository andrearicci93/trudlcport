# The build plan

The build plan (`docs/data/install_plan/`) is the list the installer works from when there is no kit: which finished file is made from which file of the player, what is corrected, and the md5 it must have. It holds places, numbers and md5 values, no part of the game.

| Who | Has | Makes |
|---|---|---|
| Maintainer | the finished build | the plan, and commits it |
| Player | this repository with the plan, the own PC game and Xbox files | the finished DLC files |

## When a new plan is needed

| Change | New plan? |
|---|---|
| A data step or fix changes a finished file of `mods/` | **yes** |
| Another exe stage goes into the build | **yes** (first its profile, see [EXE_PATCHES.md](EXE_PATCHES.md)) |
| Installer code that builds files in another way | **yes** |
| Documentation, extras, tools that build nothing | no |

Several fixes can share one plan. Until the new plan is in, players get the build of the old one.

An installed older build is updated: only the files that changed are built again.

## How to make it

Needs the finished build as the game gets it (packed DRMs), the PC game, the Xbox DLC packs and `TitleUpdate.000`. The folders come from `trudlc.settings.json` ([DEVELOPMENT.md](DEVELOPMENT.md), "Paths").

    python -I tools/release/make_build_plan.py --baseline <finished build> --exe-md5 <md5 of its tru.exe>

It takes about 1.5 hours, most of it for two kits. These kits are only a step in between, they stay in the work folder and are not for players. If it stops, it names the step and how to go on (`--from <step>`).

### Only a few files changed

Add `--update`. It compares the build with the plan in the repository, builds only the files whose md5 is another one, and replaces them in the plan. A file the build no longer has leaves the plan. All other files keep their lines. At the end every md5 of the plan is compared with the build.

    python -I tools/release/make_build_plan.py --update --baseline <finished build> --exe-md5 <md5 of its tru.exe>

Measured for one changed file on a 6-core laptop: 50 seconds. The first run also makes the indexes of the game archives, 17 minutes in all. The whole plan takes 98 minutes there.

| `--update` is right for | Make the whole plan for |
|---|---|
| a data step that changes, adds, renames or removes some files | a change of the rules or of the installer code that builds files |
| another exe stage | a change of `docs/data/section_*.json` or `vertex_formats.json` |

The indexes of the game archives stay in `out/build_plan_index` for the next run (`--index` names another folder). They are made from game files and never go into the repository.

## Before the commit

1. **Look at the words it lists at the end.** They look like a text or a decimal number. The plan must hold no text and no other part of the game. A value that the PC game or the Xbox file holds is not listed: the plan has its place.
2. **Install it once** into a copy of the game, without a kit: `python scripts/install_dlc.py --game <copy> --dlc <Xbox files> --xbox-tu <TitleUpdate.000>`, then the same with `--verify`.
3. **Start the game** from this copy.
4. Commit `docs/data/install_plan/` and `docs/data/section_*.json` together. The kits, the work folder and the copy of the game never go into the repository.

The last lines name the build and its id. Two plans with the same id make files with the same content.

## Rules for contributors and agents

- Your PR changes a finished file: say in the PR that a new plan is needed. Do not add a plan made from your own build, it would give players your build.
- Never edit the files of the plan by hand. They name each other by md5, and the installer refuses a plan that does not fit.

What the parts of the plan mean and how the installer uses them: [INSTALLER.md](INSTALLER.md), "Build plan instead of a kit".
