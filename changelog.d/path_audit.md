## Path audit - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/path_audit.py` + `docs/data/path_audit_baseline.json`: every path written into the sources of `tools/`, `work/ws/` and `scripts/` (`/path/to/` placeholders, drive letters, home folders, absolute paths, `pc/` / `out/` / `mods/` relative to the current folder), each with the key of `tools/settings.py` that should replace it, and whether the file imports `settings`; `check` fails only on paths that are not in the baseline (gate for new tools); `docs/DEVELOPMENT.md` "Paths", `AGENTS.md` workflow step 7 | Offline: `--selftest` 16 / 16; on `main` (7d06a81d) 1 055 files, 575 with fixed paths, 1 484 fixed paths (`tools/`: 286 files, 72 / 209); `check` against its own baseline exit 0, with a new path in a copy exit 1; `import_audit.py` 0 missing |
