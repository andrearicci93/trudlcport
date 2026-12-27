## B338_switchglow - Dec 2026 (data; number provisional)

| Build | Change | Status |
|---|---|---|
| B338_switchglow | B337_missiontext + `tools/switch_glow_fix.py fix`: the light inside the two switches of DLC 2 goes out again after use (the white glow in the column of the machine room). Its materials, `dlc2_uo_punch_switch` 22844 and `dlc2_uo_capsuleadren_switch` 26589, get their Xbox pixel shaders (2476 / 2473) instead of the PC shader 688, and the PC vertex shader 689 passes on the two colours the Xbox shaders fade the light with: the vertex colour and the fourth row of the bone matrix | in game (Steam Machine, 2026-12-25): the column of the machine room is dark 40 s after the third switch, a capsule switch of the last room is red before and dark 3 s after the hit. Offline: 2 files, in each one material and two new libraries, all other sections equal; both shaders == Xbox in the VM; changed inputs refused, wrong words found. Needs a new build plan |
