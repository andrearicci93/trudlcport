## Installer: ModLoader, missing tools, update check - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Installer | `--modloader [FILE]`: ModLoader v1.2 into a game folder that has none, from a given file, the cache or its GitHub release, used only with its SHA-256. The game's own `binkw32.dll` is kept under a new name | self-test with a made-up release; the real release downloaded, put into a copy of a game folder and taken out again; not started in the game |
| Installer | `--fetch-tools`: a missing ffmpeg (Windows, Linux) or Steamless (Windows) as a fixed release, SHA-256 checked, into `build/tools`. With Steamless there the installer unlocks a copy of the Steam `tru.exe` itself. Nothing is downloaded without the option or the one question of the wizard | self-test with made-up archives; the three real releases downloaded, SHA-256 right; ffmpeg with the XMA1 decoder on Windows and in a Debian container; not on SteamOS |
| Installer | `scripts/tru_update.py` compares the installer and its extras with a small feed. The feed is not published yet; until then nothing is asked or shown. `tools/extras_manifest.py` writes the list of the extras | offline self-test |
| Installer | `--extras-only` together with `--no-extras` gives a message; it ended with a Python error | self-test |
