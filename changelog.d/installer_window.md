## Installer: the window - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | `scripts/tru_setup_gui.py` (Tk), started with `install.bat gui` / `./install.sh gui`: game, Xbox files, this device or one over ssh, end credits, extras, one status line, Install; every step with its time, progress and what is left. English / German / Italian, light / dark. It has no install step of its own, it starts the setup check, `install_dlc.py` and `tru_remote.py` | self-test builds every part hidden in every language; used on a Windows PC from the fork, not on Linux |
| Installer | The settings of the window are `gui_` keys in `trudlc.settings.json`; the other keys stay as they are, the file before is kept | self-test |
| Credits | RAD Video Tools run hidden; percent, frame and time left are printed and shown in the window. RAD is asked to close and only ended when it does not | self-test; used on a Windows PC from the fork |
