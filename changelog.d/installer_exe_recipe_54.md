## Installer: exe recipe up to stage 55 - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | `docs/data/exe_range_recipe.json` has the profiles `b328` (stage 54 animcap) and `b330` (stage 55 releasewalk), so a kit or a build plan can name it and the installer makes it from the player's own exe. The new section `.tuanm` has no bytes in the file, so the profile needs no new range | offline: the md5 of the exe chain comes out of the Steamless output with and without `--realign` and of the GOG exe |
