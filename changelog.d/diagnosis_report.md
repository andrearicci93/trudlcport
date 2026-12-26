## Troubleshooting report: stutters, installed build, original exe - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| `tools/win_diag/Get-TruDiagnosis.ps1` | The frame rate part also lists the gaps between two new images: the longest, how many over 50 and 100 ms, and when the longest five were. Holes of the recording itself are listed apart, and the report names the limits (at most 60 recorded images per second; a camera that stands still looks like a gap). `-FpsVideo` measures a video instead of the running game. Without ffmpeg the report says how to get it | Made-up video with 6 known pauses: the 5 over 50 ms (67 to 517 ms) found with the right length and time, the one of exactly 50 ms not counted; videos without a pause: none over 50 ms. Two older recordings of the game window read. Not yet run on the running game |
| `tools/win_diag/Get-TruDiagnosis.ps1` | The warning about 32 or more logical CPUs only comes for an exe without the fix (before stage 51); for an unknown exe it is a hint | PC with 36 logical CPUs, exe of Steam, stage 62 and stand-ins |
| `tools/win_diag/Get-TruDiagnosis.ps1` | The original Steam and GOG exe are called by name (was "input"), with the note that the port is not installed, or that the original exe came back over an installed port. The stages 53 to 62 are no longer "proposed" | Steam: real file. GOG: by the table only |
| `tools/win_diag/Get-TruDiagnosis.ps1` | New line with the installed build and its id, from the install record of the installer (`e4a80f45` = RC1, `f25e1ab3` = a state after RC1) | Real record of `B361_hair` and stand-ins (older, unknown, broken, none) |
| `tools/win_diag/Get-TruDiagnosis.ps1` | The log in the zip no longer has the Windows user name in its paths, as the report already | Run with the default folder, PowerShell 5.1 and 7 |
| `docs/TROUBLESHOOTING.md` | New section: when the report helps, the command, what it reads, what to check before posting | |
