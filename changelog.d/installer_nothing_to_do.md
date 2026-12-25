## Installer: the check says when there is nothing to do - Dec 2026 (installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | `--check-inputs` over the same build, every file intact, said "566 files to build", and only the install said that there is nothing to do. The check now says it, or that only the end credits are made; the window ends the run there with "Nothing to do" | Offline on a copy of the game, 17 runs: the same build, another build, a file changed by one byte, shortened or gone, another `tru.exe`, a credits movie gone, other languages, `--reinstall`. The check answered right every time and the install after it did what it had said. It takes 7 to 15 s then (about 2.3 GB of md5), once 85 s; with another build 3 to 5 s as before |
| Installer | A device over ssh: before a build or a copy the install record there is read and, with the same build id, the md5 of every file. The same build with the same choices: the run ends there, nothing is built or sent. The QuickCheck of the window asks the same, the status reads INSTALLED or how many files are damaged | Self test with a stand-in for ssh: both ways end before the build, 15 cases with something to do are found. Not run on a real device |
| Installer | An install with `--no-languages` counted as the same as one with languages: ticking them later did nothing | Self test |
