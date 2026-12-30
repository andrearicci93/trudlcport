## Build plan with exe stage 65 - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | `docs/data/install_plan/` makes the same data `B364_wavenumbers` with exe stage 65 `shadowcam` (`96c66d2cae9450538407da10d0eacbe8`, #280). Build id `4c7dcb99` | offline: installed into a clean copy of the Steam game in 281 s, `--verify` 570 files OK; put over RC2 (`fc5b4059`), only `tru.exe` changes, 23 s; put over the first version of RC2 (`8e51e86e`), 15 files built, 75 s. All three give the same files, a second install has nothing to do. The exe was played by LukasKurthRocks (Proton, 2026-12-30), the installed copy was not started |
| Docs | `docs/STATUS.md`: what is new since RC2; the flickering light in the throne room cutscene of Lara's Shadow is back in the known issues | reported by a player on RC1 |
| Tools | `Get-TruDiagnosis.ps1` knows the exe stages 63 to 65 and the new build id | text only |
