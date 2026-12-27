## Build plan for B363_dutchtexts - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | `docs/data/install_plan/` makes `B363_dutchtexts` (#256) with exe stage 62 `notify` (`074981bd0556ba1fc59d1fbfc68cb049`): the Dutch text table has its new name, all other files are those of the plan of B362. 66 files and the exe differ from RC1. Build id `8e51e86e` | offline: installed into a clean copy of the Steam game, `--verify` 570 files OK; put over an installed B362, 1 file built, 23 s, `locals.bin_032` is gone, `--verify` 570 files OK, every file with the md5 of the clean install; a second install has nothing to do. The mission screen in Dutch was seen in the game by LukasKurthRocks (#256) |
| Tools | `make_build_plan.py --update` also takes files out of the plan that the build no longer has (`install_plan_build.py --update --drop`); before, a renamed or removed file needed the whole plan (about 98 min) | offline: this plan was made with it in 48 s, every md5 of the plan is that of the build; self tests |
