## Installer: takes the Xbox files out of archives, too - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | Packages and unpacked Xbox files may lie in a `.zip`, `.7z`, `.rar` or `.tar` below the chosen folder. Nothing has to be installed for it: Python reads zip, tar and 7z, the system's own `tar.exe` / `bsdtar` reads rar | real packages in zip and 7z on Windows, size and MD5 right; self-tests |
| Installer | An archive that cannot be unpacked is named with the reason, in all five languages: damaged or not complete, password, packed in a rare way, no program for it | real broken and locked archives; self-tests |
