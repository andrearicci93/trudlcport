## Installer: the question for the Xbox files is asked again - Dec 2026 (installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | Guided mode: Enter, a wrong path or a folder without the needed files no longer ends the installer. It says what is missing and asks again (`q` leaves). A path in quotes works, as the Explorer copies it. `TitleUpdate.000` is in the list of files and is asked for here when the build plan is used, no longer only by the check after it | Self test on Windows (Enter, wrong path, empty folder, quotes, `q`, no more input) |
| Installer | `install_dlc.py --modloader`: ModLoader goes into the game folder after every check, before the build. A stop at the checks said that nothing was changed, but ModLoader was there already | A run with an unknown `tru.exe`: stops, the folder is unchanged |
