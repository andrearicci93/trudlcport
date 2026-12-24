## Installer: a build plan in the repository can take the place of the kit - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | With `docs/data/install_plan/` in the repository the installer, the guided mode, the setup check and `build-copy` need no kit: every file is made from the player's own files by rules, places and the port's own numbers, and checked by md5. Without a plan the kit is used as before. No plan is added here: it belongs to one build | offline: `tools/release/test_install_plan.py`; the way was used for a whole install of the fork's build (574 files, kit folder locked) |
| Tools | `tools/release/install_plan_build.py` makes the plan from a kit; `tools/install_plan.py` reads it. `MD5.txt`, a list the port wrote, is left out; any other ready-made file stops it with its name | offline |
| Installer | Before the build every archive entry that is needed is compared by md5 (0.9 s): another version of a file is named before anything is written. "Nothing to do" no longer when a costume pack or the title update came later. Left-over stage folders are named | offline |
| Installer | With a build plan that makes files from the title update a missing `TitleUpdate.000` stops the installer at the start of the checks, with the name of the file and where it belongs (before: after the build of the other files). With a kit nothing changes. `docs/INSTALL.md` no longer calls it optional for an install without a kit | offline: `tools/release/test_install_plan.py` |
| Tools, docs | `tools/release/make_build_plan.py` runs all steps from a finished build to the plan with one command; `docs/BUILD_PLAN.md` says when a new plan is needed and what to check before the commit, `AGENTS.md` points to it | offline: self test |
