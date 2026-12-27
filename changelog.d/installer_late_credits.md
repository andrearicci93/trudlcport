## Installer: the real end credits replace the ones of the main game on a device, too - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | Without a `credits_DLC*.wmv` the credits of the main game are copied under the missing name. When the `.wmv` came later, an install on this PC made the real movie, but for a device over ssh the installer only looked at the file names, said "nothing to do" and left the copy. Now it compares the movies there with the one of the main game. A copy whose `.wmv` is among the Xbox files now (on this PC or on the device, also inside an Xbox package) is something to do; without the `.wmv` it stays "nothing to do" | Self-tests with a stand-in for ssh: the three new cases fail on the state before and pass now. Not run on a real device |
| Installer, window | The tick for the end credits was grey ("there already") for such a copy, and "this PC builds" was told `--no-credits`. Both follow the same rule now, also for the game folder of this PC | Self-test of the hidden window |
