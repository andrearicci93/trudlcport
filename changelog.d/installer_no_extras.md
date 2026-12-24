## Installer: the release offers no extras - Dec 2026 (installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | RC1 is the DLC alone. `OFFERED` in `scripts/tru_extras.py` names the extras a release offers and is empty: the guided mode has no extras step, `--list-extras` says so, no extra is installed by default. `--extra <id>` still installs one by name, and an installed extra stays visible | Offline: self tests of `tru_extras.py`, `tru_wizard.py` and `tru_setup.py` (194 checks) pass |
