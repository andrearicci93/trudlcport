## B326_matlanes - Dec 2026 (data; number provisional; offline)

| Build | Change | Status |
|---|---|---|
| B326_matlanes | B325_recordwords + `tools/material_lane_fix.py fix`: `dlc1_uo_sluice_gate` 21084 / 23198 and `dlc1_health_pack` 21016 have the right shaders, but 13, 13 and 6 of their values stood in the wrong lane; the tool measures the lanes in both shaders. `tools/stand_in_shader_fix.py fix`: `dlc_costume_j` 24275 gets the translated Xbox shader 2097 (library 3659) instead of the stand-in 712. New check `tools/shader_role_check.py`: does a DLC material use its textures as the Xbox shader does? | offline: PC == Xbox 1.000 in every slot, no light and each of the seven lights, 2 seeds (before: 0.000 for the three). Not played |
