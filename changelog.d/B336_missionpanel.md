## B336_missionpanel - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B336_missionpanel | B335_hintbox + `tools/dlc_screen_panel.py build`: the DLC mission screen has the dark translucent box of the title update behind the picture, the text and the list. The PC script 104 is the one from before the title update and has no box, so everything stands on the scene. The tool (in the repository since B320 as a helper of the script gates) now refuses a script 104 it does not know | in game (Steam Machine, 2026-12-25, in one `generalbank.drm` with the texts of this screen and the hint box of DLC 2): the box is there for both entries, opened from the main menu. Offline: 1 file, only script 104 changes (1264 other sections equal), changed inputs are refused, wrong words in the result are found. Needs a new build plan |
