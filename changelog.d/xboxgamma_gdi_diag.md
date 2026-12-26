## TruXboxGamma 0.2.2-diag - Dec 2026 (diagnostic build, not released)

| Area | Change | Status |
|---|---|---|
| `xboxgamma` | Diagnostic build: logs the D3D9/CreateDevice/Reset/SetGammaRamp module paths, adapter identifier and display mode, monitor device, and `CreateDevice`/`Reset` presentation parameters. Adds `GdiFallback=1` (default `0`, release behaviour unchanged): also sets the selected ramp with GDI `SetDeviceGammaRamp` on the game monitor's display DC, logs the call and read-back, and restores the original desktop ramp on foreground loss and process exit | Offline: `src/build.bat` clean (`/W4 /WX`), `tools/extras_check.py --selftest` pass, ASI imports GDI32 gamma functions. Not tested in game yet |
