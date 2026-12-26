## Installer: right notes in the device check - Dec 2026 (installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | `scripts/tru_remote.py`: the device check no longer says "conversion with numpy, many times slower" or "without numpy the install stops". It ran from its own small folder without the native library, and before the installer had brought numpy; the build itself used the library | Seen on a Steam Deck OLED, gone there with this change. Self test pass |
| Installer | The line about notes left out no longer says that this PC built: the check cannot know it for an install that is there already | Self test |
| Installer | "Only 4.9 GB free (about 6.0 GB are needed)" also came for an update that changes one file, and made the window say NOT READY. With the port installed the setup check now counts the files that will be built (`tru_setup.space_needed`); a file it is not sure about, a drive without hard links or no install record mean a whole build as before. In the device state, where no build plan is at hand, the line says that the number is for a whole build | Self test. On copies of the game, read only: update from B333 to B334 1.0 GB, a folder without the port 6.0 GB. It reads the installed files for that (15 to 19 s on a hard disk), only when less than 6 GB are free |
