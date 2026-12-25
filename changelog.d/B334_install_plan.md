## Build plan for B334_menuquit, and a quick way to update a plan - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | `docs/data/install_plan/` makes `B334_menuquit` (#217): `generalbank.drm` has new lines, the other 485 files and the exe (`c1f8684555ab4ed9efdf9a43d92fb500`) stay as they are. Build id `e4a80f45` | offline: install into a clean copy of the game 4 min 25 s without the end credits, `--verify` 567 files OK; the menu itself was played by LukasKurthRocks (#217) |
| Tools | `make_build_plan.py --update`: only the files whose md5 is not the one of the plan are built, their lines are replaced. Refused when the tables or the game files are others, or when a file left the build. The indexes of the game archives are kept for the next run (`--index`) | offline: one changed file 50 s, the first run with the indexes 17 min, before 98 min; the same plan byte for byte twice; at the end every md5 of the plan is compared with the build; self tests |
