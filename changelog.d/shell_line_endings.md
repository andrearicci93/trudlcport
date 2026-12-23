## Shell scripts always LF - Dec 2026 (no build change)

| Area | Change | Status |
|---|---|---|
| Repository | `.gitattributes` (new): `*.sh text eol=lf`, nothing else (no `* text=auto`). The index already holds every `.sh` with LF, but a Windows clone with `core.autocrlf=true` (the Git for Windows default) writes them with CRLF, and a folder copied from there to Linux or a Steam Deck stops with `/bin/sh^M: bad interpreter` or `set: -: invalid option`. An older Windows clone gets LF copies with `git rm --cached -q -- '*.sh'` and `git checkout HEAD -- '*.sh'` | Offline: `git ls-files --eol '*.sh'` shows `eol=lf` for all 6 scripts, no index content changes. Fresh clone with `core.autocrlf=true`: 0 CR bytes in the scripts, 6 of 6 with CR before |
