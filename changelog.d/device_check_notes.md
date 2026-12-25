## Installer: right notes in the device check - Dec 2026 (installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | `scripts/tru_remote.py`: the device check no longer says "conversion with numpy, many times slower" or "without numpy the install stops". It ran from its own small folder without the native library, and before the installer had brought numpy; the build itself used the library | Seen on a Steam Deck OLED, gone there with this change. Self test pass |
