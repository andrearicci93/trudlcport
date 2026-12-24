## Installer: the native library from a release - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | `scripts/tru_native.py` and `docs/data/native_library.json` (new): the guided mode offers the ready-made native library of a release, downloads it after a yes, checks size and SHA-256 and runs its self test. A library that is here and loads is never replaced. No release is named yet, so nothing is offered | `--selftest` 21 / 21; real files from a web server on the same machine: Windows and Steam Machine |
| Tools | `.github/workflows/native-library.yml` (new, reads only; by hand, and in a pull request that changes the library): builds the Windows and the Linux file, runs the self tests, shows the commit and the SHA-256 | the Linux build in Debian 12 gives the same bytes on a PC; the first run on GitHub is the one of its pull request |
| Docs | `docs/INSTALLER.md` "Native library": what the player sees and how a release pins the files. `docs/DEVELOPMENT.md`: libdeflate in the credits | |
