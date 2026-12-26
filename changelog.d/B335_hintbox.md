## B335_hintbox - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B335_hintbox | B334_menuquit + `tools/hint_box_port.py fix`: a hint of DLC 2 is the box of the title update with picture, text and "Press A to continue", and the game waits for A. All other hints stay a line at the top right. The title update's script 10 becomes PC script 9, script 21239 (`dlc2data`) is added. The exe has this class since chain stage 7, an exe without it crashes with this file | in game (Steam Machine, 2026-12-25, in one `generalbank.drm` with the box and the texts of the DLC mission screen): a hint of DLC 2 is the box, the game waits, A closes it. A hint outside DLC 2 not seen with it. Offline: 1 file, scripts 9 and 21239, 1264 other sections equal; changed inputs are refused, wrong words in the result are found. Needs a new build plan |
