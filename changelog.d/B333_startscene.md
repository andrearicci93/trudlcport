## B333_startscene - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B333_startscene | B329_comparedwords + `tools/start_scene_restore.py fix`: script 25699 (opening scene of the DLC 2 ceremony room) back to the Xbox code in `dlc2_ceremony_room`, `dlc2_hall_ceremony_goo`, `dlc2_hall_machine_ceremony` and `dlc2_treasure_room_cine`, words `+0x9e0`, `+0xa60`, `+0xa64`. They were the workaround fix259 for the missing message 103, which the title update script of B320 sends. With both the game crashed when the room was entered from `dlc2_hall_machine_ceremony` before the scene had played | offline: selftest 6 / 6, 4 files changed on a rebuild of B329, `scan` of the result clean. In game (2026-12-24, Steam Machine, Proton, a rebuild of B329 with the four files): the way that crashed runs, the first visit from the end of Yggdrasil plays its scene. The end scene (`dlc2_treasure_room_cine`) not played |
