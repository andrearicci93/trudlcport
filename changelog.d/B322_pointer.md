## B322_pointer - Dec 2026 (data; number provisional; offline)

| Build | Change | Status |
|---|---|---|
| B322_pointer | B321_nodoppel + `tools/script_mark_call.py`: the loading screen (`generalbank.drm` script 6) shows the mouse pointer when the outfit menu opens and hides it at the fade-out again. The PC script had both calls; the title-update version of B320_loadscreen comes from the Xbox and has none, so the pointer stayed on the screen after the opening cutscene. Two calls in place of two pairs of line markers, same size | The fault was seen in game (DLC 1, 2026-12-22). The fix is checked offline: 1 of 1 265 sections differs (13 bytes and its relocations), replay byte-equal; not played yet |
