## Installer: a broken connection to the device no longer costs a minute - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | `scripts/tru_remote.py`: when the connection broke while copying to a device, the `tar` on the PC kept waiting for a reader, and the installer waited 60 s for `tar` before it went on. Now the pipe is closed at once | self test on Windows, no real device |
