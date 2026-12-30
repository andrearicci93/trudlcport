## Build plan with exe stage 66 - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | `docs/data/install_plan/` makes the same data `B364_wavenumbers` with exe stage 66 `lightorder` (`4ccbee9f10308d04c47b2910863d63e6`, #283). Build id `1f221d33` | offline: installed into a clean copy of the Steam game in 351 s, `--verify` 570 files OK; put over RC2 (`fc5b4059`) and over the last plan (`4c7dcb99`), only `tru.exe` changes, 24 s each. All three give the same files, a second install has nothing to do. The exe was played by LukasKurthRocks (Proton, 2026-12-30), the installed copy was not started |
| Docs | `docs/STATUS.md`: the light in the throne room cutscene is in the list of what is new since RC2 | text only |
| Tools | `Get-TruDiagnosis.ps1` knows exe stage 66 and the new build id | text only |
