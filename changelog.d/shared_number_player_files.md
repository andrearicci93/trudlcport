## Shared number check: the DLC 2 player files are compared, too - Dec 2026 (installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Tools | `tools/shared_number_check.py` no longer leaves out `doppelganger_casual`, `player_tru_dlc2_extension` and `dlc_doppel_costume_a`. It compares them like every other file and prints one line for each: how many materials other files have, too, and which numbers differ | Self-test 6 of 6. B334: 61 and 1 shared materials, none differs. B346: 60 and 1, none differs. An earlier test build with 7069 under its old number: found now, passed before |
