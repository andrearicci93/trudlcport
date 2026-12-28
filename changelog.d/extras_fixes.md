## Extras: the choice of the player counts, a file that could not be written is reported - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | an extra whose file could not be written (for example held back by a virus scanner) ended with "Final check: OK" and exit code 0. Now the installer names the file and ends with 1, Verify reports it, and taking the extra out keeps it in the install record until its files are really gone | self-test |
| Installer | an extra the player chose is switched on: its option `enabled` is set to 1 in its `.ini`. A changed `.ini` is no longer reported as damaged, `--verify` only looks whether it is there | self-test, played on a Steam Machine |
