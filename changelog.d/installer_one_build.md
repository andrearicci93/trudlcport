## Installer: the guided install builds every file once - Dec 2026 (installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | Before an install the guided mode ran `--check`, which builds every file, and then the install built them again. It now runs the new `--check-inputs`: Xbox files, game archives, the way to `tru.exe`, tools and extras. The build is made beside `mods/` as before and goes live only when every file is right | Self test: one build per install, a changed pack still stops before it |
