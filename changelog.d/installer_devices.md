## Installer: a Steam Deck or Steam Machine from a PC over ssh - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | `scripts/tru_platform.py`: has the game run once on this device, its hardware, an estimate of the build time, where to build; export and import of a finished build with md5, every replaced file kept | self-test; used on a Steam Machine from the fork |
| Installer | `scripts/tru_remote.py`, `tru_recv.py`, `tru_net.py`: `quickcheck`, `copy` (md5, resume), `state`, `finish`, `install` (the device builds itself) and `pc-copy` (the PC builds) over ssh | self-test with a made-up ssh and device; used on a Steam Machine from the fork |
| Installer | `scripts/tru_login.py` (new): first login with user and password, a new device is shown with its fingerprint first; the installer can set up a key of its own, so the password is needed once. The password is never stored | self-test; fingerprint and the way of the password with a real Steam Machine, not yet a login with the right one |
| Installer | The player's own unlocked exe goes to the device once, as `tru.exe.unpacked.exe`, only when none is there: without it the device could not raise its `tru.exe` to a new stage by itself | offline with the real exes: stage 53 to 54 without clang; no real device |
| Installer | `scripts/tru_awake.py`: a build keeps the device awake (systemd lock, Windows execution state); nothing in the power plan is changed | self-test; real runs on a PC |
| Extras | Registry values of an extra are set in the Proton prefix of the game (`scripts/tru_proton_reg.py`); a build for another device only notes them, its import sets them there | self-test; once on a copy of a real prefix |
| Installer | The setup check says what a build converts with: the native library or numpy | self-test |
