## B368_lightorder - Dec 2026 (exe only; number provisional; not tested in game)

| Build | Change | Status |
|---|---|---|
| B368 exe | B367 exe (stage 65 `shadowcam`) + exe chain stage 66 `lightorder` (`work/ws/stage_lightorder/patch_lightorder.py`, catalogue entry `ours.lightorder`): against the flickering light on Natla's chair and on the doppelganger in the throne room of Lara's Shadow. Four shadow lights reach them, the PC shaders take three, and another one was left out in every frame. A model that would lose a light now keeps the same choice, and the fourth shadow light is drawn without a shadow. md5 `4ccbee9f10308d04c47b2910863d63e6` | offline: `check_lightorder.py` 40 / 40, `emu_lightorder.py` 14 / 14; the whole chain from the Steamless output gives all 66 stages |
