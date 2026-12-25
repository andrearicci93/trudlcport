## Installer: the window - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | `scripts/tru_setup_gui.py` (Tk), started with `install.bat gui` / `./install.sh gui`: game, Xbox files, this device or one over ssh, end credits, extras, one status line, Install; every step with its time, progress and what is left. English / German / Italian, light / dark. It has no install step of its own, it starts the setup check, `install_dlc.py` and `tru_remote.py` | self-test builds every part hidden in every language; used on a Windows PC from the fork, not on Linux |
| Installer | The settings of the window are `gui_` keys in `trudlc.settings.json`; the other keys stay as they are, the file before is kept | self-test |
| Credits | The window has one tick for the end credits, on every system (`--no-credits` without it), and says when the Xbox movies are missing and the credits of the main game stand in | self test |
| Installer | `scripts/tru_device_dialog.py` (new): "Connect a device" straight from the main window, with user and password or a key file; the QuickCheck starts by itself | self-test, pictures of the window; not yet a login with the right password by hand |
| Installer | `scripts/tru_tools_box.py` (new): the section "Tools" of the window: ffmpeg, Steamless, the native library and ModLoader, there or missing, a tick for each with size and source, "Install now". A tool without its tick is not downloaded by the install either | self-test with made-up downloads; ffmpeg and ModLoader fetched for real on a Windows PC |
| Installer | Downloads of missing tools are a step of their own in the list. The last device (address, user, port, path of the key, never a password) is remembered in the work folder of the installer, so a newer release knows it. A build for a device that has both end credits does not make them again | self-test |
