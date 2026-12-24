## Installer: exe recipe up to stage 57 - Dec 2026

| Area | Change | Status |
|---|---|---|
| Installer | `docs/data/exe_range_recipe.json` has the profiles `b328` (stage 54 animcap), `b330` (stage 55 releasewalk), `b331` (stage 56 approach) and `b332` (stage 57 grenade), so a kit or a build plan can name it and the installer makes it from the player's own exe. The new section `.tuanm` has no bytes in the file, so the profile needs no new range | offline: the md5 of the exe chain comes out of the Steamless output with and without `--realign` and of the GOG exe |
