## Installer: the content of a kit decides whether it is installed - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | "Already installed" is decided by an id over the md5 of all finished files, not by the name of the build. A new kit with an old name is installed, and only the files that differ are built. Records of older installers are compared by content once | offline: `tools/release/test_build_id.py`, self tests of the installer |
