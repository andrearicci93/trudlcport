## Repository: files nobody uses are out - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| `work/` | 267 scripts of finished investigations that no tool, build step, document or other script points to | import audit and self tests as before; no file of the build chain, the build plan or the installer is touched |
| `tools/win_diag/native_test` | The results of one test run of November (`native_report.txt`, `native_progress.txt`, `shaders_index.tsv`); the test writes its own | |
| `docs/` | 8 screenshots no page shows any more, the lists of the old kits B132 and B269 | |
| `docs/data/path_audit_baseline.json` | Written again: the fixed paths of the removed scripts are gone from it | `path_audit.py check` ok |
