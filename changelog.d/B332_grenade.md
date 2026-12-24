## B332_grenade - Dec 2026 (exe only; number provisional)

| Build | Change | Status |
|---|---|---|
| B332 exe | B331 exe (stage 56 `approach`) + exe chain stage 57 `grenade` (`work/ws/stage_grenade/patch_grenade.py`, catalogue entry `ours.grenade`): a grenade, spear or dart no longer touches its own thrower or the equipment the thrower carries. Against the sticky grenade that stays in the air next to Lara's hand while the golden shotgun is on her back. Site `0x48d1bf` in the projectile filter, 60 bytes in `.tucmb`, bit 26 of its mask. Own protection, the title update has the same code as the PC. md5 `c1f8684555ab4ed9efdf9a43d92fb500` | offline: `check_grenade.py` 42 / 42, `emu_grenade.py` 15579 / 15579, gates of the stages 39 / 43 .. 46 / 48 / 49 / 52 .. 56 on the new exe; played 2026-12-24 (Proton, DLC 1, two throws with the golden shotgun on the back: both 13.8 m away) |
