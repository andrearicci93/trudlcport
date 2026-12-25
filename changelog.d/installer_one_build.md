## Installer: the guided install builds every file once - Dec 2026 (installed content unchanged)

| Area | Change | Status |
|---|---|---|
| Installer | Before an install the guided mode ran `--check`, which builds every file, and then the install built them again. It now runs the new `--check-inputs`: Xbox files, game archives, the way to `tru.exe`, tools and extras. The build is made beside `mods/` as before and goes live only when every file is right | Self test: one build per install, a changed pack still stops before it. Real run on a clean game copy with no tools on the PC: 567 files right, build 365 s, about 6.5 minutes in all with the downloads |
| Texts | `README.md` and `docs/INSTALL.md` say that the installer downloads the missing tools after one question; the messages no longer speak of a kit | Self tests of the wizard, the check, the tools, ModLoader and the extras pass |
