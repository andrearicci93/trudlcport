"""run_gates.py - Windows version of work/ws/b253_catena/run_gates_b253.sh (+ gates b265_sap / b269_crash).
Runs the unicorn emulation gates on COPIES of the scripts (rebuild/src, Mac -> Windows paths, temporary files inside exe_chain).
  python -I -B run_gates.py nat   natural pair: stage input -> stage output (reference exe in work/ws)
  python -I -B run_gates.py fin   stage input -> FINAL exe (2b7ee74c), like the 'fin' mode of the .sh
  python -I -B run_gates.py fin EXE   like 'fin' but with a different final exe (e.g. a new stage on top of 2b7ee74c)
Logs in work/ws/exe_chain/gates/<mode>/<gate>.txt. Gates that need dumps not present on this PC: reported as MISSING_DUMP."""
import sys, os, re, glob, shutil, subprocess, hashlib
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import rebuild as RB
ROOT = RB.ROOT
WS = ROOT + 'work/ws/'; SRC = RB.SRC; SWS = SRC + 'work/ws/'
G = ROOT + 'work/ws/exe_chain/gates/'
FINAL = WS + 'b269_crash/tru_s8n_sap_cs2_cs.exe'
B289 = WS + 'b289_hudicon/tru_s8n_sap_cs2_tu616_hud_cs.exe'; COMBAT = WS + 'stage_combat/tru_s8n_sap_cs2_tu616_hud_combat_cs.exe'  # stage 37 / 38 (B294)
STATE1004 = WS + 'stage_combat/40_state1004.exe'  # stage 40 (input: FIN1008, stage 39 = #64 on 38)
COMBAT2 = WS + 'stage_combat/41_combat2.exe'  # stage 41 on stage 40
DIFMEDIUM = WS + 'stage_combat/42_difmedium.exe'  # stage 42 on stage 41
K2FIX = WS + 'stage_k2fix/43_k2fix.exe'  # stage 43 on stage 42
DEATH = WS + 'stage_combat/44_death.exe'  # stage 44 on stage 43
MELEE = WS + 'stage_combat/45_melee.exe'  # stage 45 on stage 44
CLIMB = WS + 'stage_climb/46_climb.exe'  # stage 46 on stage 45
PADSHADOW = WS + 'stage_padshadow/47_padshadow.exe'  # stage 47 on stage 46
HIT = WS + 'stage_combat/48_hit.exe'  # stage 48 on stage 47
MISSION = WS + 'stage_combat/49_mission.exe'  # stage 49 on stage 48
CONTINUE = WS + 'stage_continue/50_continue.exe'  # stage 50 on stage 49
THREADCAP = WS + 'stage_threadcap/51_threadcap.exe'  # stage 51 on stage 50
VEINCAM = WS + 'stage_veincam/52_veincam.exe'  # stage 52 on stage 51
HEAP512 = WS + 'stage_heap512/53_heap512.exe'  # stage 53 on stage 52
ANIMCAP = WS + 'stage_animcap/54_animcap.exe'  # stage 54 on stage 53
RELEASEWALK = WS + 'stage_releasewalk/55_releasewalk.exe'  # stage 55 on stage 54
APPROACH = WS + 'stage_approach/56_approach.exe'  # stage 56 on stage 55
GRENADE = WS + 'stage_grenade/57_grenade.exe'  # stage 57 on stage 56
SLOWCAM = WS + 'stage_slowcam/58_slowcam.exe'  # stage 58 on stage 57
SHADOWBAR = WS + 'stage_shadowbar/59_shadowbar.exe'  # stage 59 on stage 58
STARTGUARD = WS + 'stage_startguard/60_startguard.exe'  # stage 60 on stage 59
NODIAG = WS + 'stage_nodiag/61_nodiag.exe'  # stage 61 on stage 60
NOTIFY = WS + 'stage_notify/62_notify.exe'  # stage 62 on stage 61
VEINREACH = WS + 'stage_veinreach/63_veinreach.exe'  # stage 63 on stage 62
SHADOWSHOT = WS + 'stage_shadowshot/64_shadowshot.exe'  # stage 64 on stage 63
SHADOWCAM = WS + 'stage_shadowcam/65_shadowcam.exe'  # stage 65 on stage 64
LIGHTORDER = WS + 'stage_lightorder/66_lightorder.exe'  # stage 66 on stage 65
LOGF = WS + 'b234/tru_s8n_logf_cs.exe'; ATT = WS + 'b236/tru_s8n_att_cs.exe'; G0 = WS + 'b236/tru_s8n_g0_cs.exe'; FX = WS + 'b236/tru_s8n_fx_cs.exe'
FX2 = WS + 'b236/tru_s8n_fx2_cs.exe'; KEEP = WS + 'b236/tru_s8n_keep_cs.exe'; GP7 = WS + 'b245_fx/tru_s8n_gp7_cs.exe'; DMG = WS + 'b245_qe/tru_s8n_dmg_cs.exe'
B245 = WS + 'b245_all/tru_s8n_b245_cs.exe'; FIN = WS + 'b245_fin/tru_s8n_fin_cs.exe'; DTPG = WS + 'b246_crash/tru_s8n_dtpg_cs.exe'
CHUNK = WS + 'b247_chunk/tru_s8n_chunk_cs.exe'; HAIR = WS + 'b262_hairdump/out/tru_s8n_hairdt_cs.exe'; SAP = WS + 'b265_sap/tru_s8n_sap_cs.exe'
FIN1008 = WS + 'b293_finisher/39_fin1008.exe'  # stage 39 (#64 on stage 38)
# (name, gate, ORIG, natural PAT, json of the natural PAT or None, required dumps)
GATES = [
 ('att',  'b236/emu_att.py', LOGF, ATT, None, []),
 ('att3', 'b236/emu_att3.py', LOGF, ATT, None, []),
 ('g0',   'b236/emu_g0.py', ATT, G0, None, []),
 ('fx',   'b250_verifica/emu_fx_local.py', G0, FX, None, []),
 ('fx2',  'b236/emu_fx2.py', FX, FX2, None, []),
 ('keep', 'b236/emu_keep.py', FX2, KEEP, None, []),
 ('b245', 'b245_fx/emu_b245.py', KEEP, GP7, None, []),
 ('dmg',  'b245_qe/emu_dmg.py', KEEP, DMG, None, [ROOT + 'work/xbox_exe/tru_base.bin', ROOT + 'work/xbox_exe/tru_patched.bin']),
 ('fin',  'b250_verifica/emu_fin_local.py', B245, FIN, None, []),
 ('dtpg', 'b246_crash/emu_dtpg.py', FIN, DTPG, WS + 'b246_crash/tru_s8n_dtpg_cs.json', [ROOT + 'work/crash/B245_lotta/tru.exe.7852.dmp']),
 ('chunk', 'b247_chunk/emu_chunk.py', DTPG, CHUNK, WS + 'b247_chunk/tru_s8n_chunk_cs.json', [ROOT + 'work/crash/B246_finisher/live_t43.dmp']),
 ('combat', 'stage_combat/check_combat.py', B289, COMBAT, WS + 'stage_combat/tru_s8n_sap_cs2_tu616_hud_combat_cs.json', []),  # static (capstone), no emulator; in 'fin' mode the final exe must be the stage 38 output
 ('state1004', 'stage_combat/check_state1004.py', FIN1008, STATE1004, WS + 'stage_combat/40_state1004.json', []),  # static (capstone); input = stage 39 (#64 on stage 38)
 ('state1004emu', 'stage_combat/emu_state1004.py', FIN1008, STATE1004, None, []),  # unicorn: record 1004 slots 0 / 1 on stage 39 and 40, masks on / off
 ('combat2', 'stage_combat/check_combat2.py', STATE1004, COMBAT2, WS + 'stage_combat/41_combat2.json', []),  # static (capstone); input = stage 40
 ('combat2emu', 'stage_combat/emu_combat2.py', STATE1004, COMBAT2, None, []),  # unicorn: the four sites on stage 40 and 41, masks on / off (bit 6 too)
 ('state1004emu41', 'stage_combat/emu_state1004.py', FIN1008, COMBAT2, None, []),  # unicorn: record 1004 slots still as stage 40 on stage 41
 ('difmedium', 'stage_combat/check_difmedium.py', COMBAT2, DIFMEDIUM, WS + 'stage_combat/42_difmedium.json', []),  # static (capstone); input = stage 41
 ('difmediumemu', 'stage_combat/emu_difmedium.py', COMBAT2, DIFMEDIUM, None, []),  # unicorn: case 8 on stage 41 and 42, the five fields, mask bit 7 on / off
 ('combat2emu42', 'stage_combat/emu_combat2.py', STATE1004, DIFMEDIUM, None, []),  # unicorn: the stage 41 sites still as stage 41 on stage 42
 ('k2fix', 'stage_k2fix/check_k2fix.py', DIFMEDIUM, K2FIX, WS + 'stage_k2fix/43_k2fix.json', []),  # static (capstone): only K2 changed, 474.075, one consumer (S7d type 22); TU image if present
 ('difmediumemu43', 'stage_combat/emu_difmedium.py', COMBAT2, K2FIX, None, []),  # unicorn: case 8 still as stage 42 on stage 43
 ('death', 'stage_combat/check_death.py', K2FIX, DEATH, WS + 'stage_combat/44_death.json', []),  # static (capstone); input = stage 43
 ('deathemu', 'stage_combat/emu_death.py', K2FIX, DEATH, None, []),  # unicorn: the 10 sites on stage 43 and 44, each stage 44 bit on / off
 ('combat2emu44', 'stage_combat/emu_combat2.py', STATE1004, DEATH, None, []),  # unicorn: the stage 41 sites still as stage 41 on stage 44
 ('difmediumemu44', 'stage_combat/emu_difmedium.py', COMBAT2, DEATH, None, []),  # unicorn: case 8 still as stage 42 on stage 44
 ('melee', 'stage_combat/check_melee.py', DEATH, MELEE, WS + 'stage_combat/45_melee.json', []),  # static (capstone); input = stage 44
 ('meleeemu', 'stage_combat/emu_melee.py', DEATH, MELEE, None, []),  # unicorn: T-M1 / T-M2 / T-M3 on stage 44 and 45, bits 14 / 15 on / off
 ('deathemu45', 'stage_combat/emu_death.py', K2FIX, MELEE, None, []),  # unicorn: the stage 44 sites still as stage 44 on stage 45
 ('climb', 'stage_climb/check_climb.py', MELEE, CLIMB, WS + 'stage_climb/46_climb.json', []),  # static (capstone); input = stage 45
 ('climbemu', 'stage_climb/emu_climb.py', MELEE, CLIMB, None, []),  # unicorn: the six sites on stage 45 and 46, bits 0..3 on / off
 ('meleeemu46', 'stage_combat/emu_melee.py', DEATH, CLIMB, None, []),  # unicorn: the stage 45 sites still as stage 45 on stage 46
 ('padshadow', 'stage_padshadow/check_padshadow.py', CLIMB, PADSHADOW, WS + 'stage_padshadow/47_padshadow.json', []),  # static (capstone); input = stage 46, own block only
 ('padshadowemu', 'stage_padshadow/emu_padshadow.py', CLIMB, PADSHADOW, None, []),  # unicorn: the call 0x123df5c on stage 46 and 47, pad / Shift / focus / input cases
 ('climbemu47', 'stage_climb/emu_climb.py', MELEE, PADSHADOW, None, []),  # unicorn: the stage 46 sites still as stage 46 on stage 47
 ('meleeemu47', 'stage_combat/emu_melee.py', DEATH, PADSHADOW, None, []),  # unicorn: the stage 45 sites still as stage 45 on stage 47
 ('deathemu47', 'stage_combat/emu_death.py', K2FIX, PADSHADOW, None, []),  # unicorn: the stage 44 sites still as stage 44 on stage 47
 ('hit', 'stage_combat/check_hit.py', PADSHADOW, HIT, WS + 'stage_combat/48_hit.json', []),  # static (capstone); input = stage 47
 ('hitemu', 'stage_combat/emu_hit.py', PADSHADOW, HIT, None, []),  # unicorn: the 6 places on stage 47 and 48, bits 16 / 17 / 18 on / off
 ('climbemu48', 'stage_climb/emu_climb.py', MELEE, HIT, None, []),  # unicorn: the stage 46 sites still as stage 46 on stage 48
 ('meleeemu48', 'stage_combat/emu_melee.py', DEATH, HIT, None, []),  # unicorn: the stage 45 sites still as stage 45 on stage 48
 ('deathemu48', 'stage_combat/emu_death.py', K2FIX, HIT, None, []),  # unicorn: the stage 44 sites still as stage 44 on stage 48
 ('mission', 'stage_combat/check_mission.py', HIT, MISSION, WS + 'stage_combat/49_mission.json', []),  # static (capstone); input = stage 48
 ('missionemu', 'stage_combat/emu_mission.py', HIT, MISSION, None, []),  # unicorn: case 8 and its tail on stage 48 and 49, bits 19 / 20 and stage 42's bit 7 on / off
 ('hitemu49', 'stage_combat/emu_hit.py', PADSHADOW, MISSION, None, []),  # unicorn: the stage 48 places still as stage 48 on stage 49
 ('climbemu49', 'stage_climb/emu_climb.py', MELEE, MISSION, None, []),  # unicorn: the stage 46 sites still as stage 46 on stage 49
 ('meleeemu49', 'stage_combat/emu_melee.py', DEATH, MISSION, None, []),  # unicorn: the stage 45 sites still as stage 45 on stage 49
 ('deathemu49', 'stage_combat/emu_death.py', K2FIX, MISSION, None, []),  # unicorn: the stage 44 sites still as stage 44 on stage 49
 ('continue', 'stage_continue/check_continue.py', MISSION, CONTINUE, WS + 'stage_continue/50_continue.json', []),  # static (capstone); input = stage 49
 ('continueemu', 'stage_continue/emu_continue.py', MISSION, CONTINUE, None, []),  # unicorn: the end of the checkpoint handler on stage 49 and 50, bits 21 / 22 on / off, 18 records
 ('missionemu50', 'stage_combat/emu_mission.py', HIT, CONTINUE, None, []),  # unicorn: the stage 49 places still as stage 49 on stage 50
 ('threadcap', 'stage_threadcap/check_threadcap.py', CONTINUE, THREADCAP, WS + 'stage_threadcap/51_threadcap.json', []),  # static (capstone); input = stage 50
 ('threadcapemu', 'stage_threadcap/emu_threadcap.py', CONTINUE, THREADCAP, None, []),  # unicorn: the affinity call and the whole CPU count on stage 50 and 51, bit 23 on / off, 17 mask cases
 ('missionemu51', 'stage_combat/emu_mission.py', HIT, THREADCAP, None, []),  # unicorn: the stage 49 places still as stage 49 on stage 51
 ('veincam', 'stage_veincam/check_veincam.py', THREADCAP, VEINCAM, WS + 'stage_veincam/52_veincam.json', []),  # static (capstone); input = stage 51
 ('veincamemu', 'stage_veincam/emu_veincam.py', THREADCAP, VEINCAM, None, []),  # unicorn: the 34 settings fallbacks and the vein class tail on stage 51 and 52, bits 24 / 25 on / off, tracker / table states
 ('missionemu52', 'stage_combat/emu_mission.py', HIT, VEINCAM, None, []),  # unicorn: the stage 49 places still as stage 49 on stage 52
 ('heap512', 'stage_heap512/check_heap512.py', VEINCAM, HEAP512, WS + 'stage_heap512/53_heap512.json', []),  # static (capstone); input = stage 52
 ('heap512emu', 'stage_heap512/emu_heap512.py', VEINCAM, HEAP512, None, []),  # unicorn: heap constructor and growth on stage 52 and 53
 ('missionemu53', 'stage_combat/emu_mission.py', HIT, HEAP512, None, []),  # unicorn: the stage 49 places still as stage 49 on stage 53
 ('veincamemu53', 'stage_veincam/emu_veincam.py', THREADCAP, HEAP512, None, []),  # unicorn: the stage 52 places still as stage 52 on stage 53
 ('animcap', 'stage_animcap/check_animcap.py', HEAP512, ANIMCAP, WS + 'stage_animcap/54_animcap.json', []),  # static (capstone); input = stage 53
 ('animcapemu', 'stage_animcap/emu_animcap.py', HEAP512, ANIMCAP, None, []),  # unicorn: the game's animation table with 2660 / 3920 / 6000 entries
 ('heap512emu54', 'stage_heap512/emu_heap512.py', VEINCAM, ANIMCAP, None, []),  # unicorn: the stage 53 heap still as stage 53 on stage 54
 ('missionemu54', 'stage_combat/emu_mission.py', HIT, ANIMCAP, None, []),  # unicorn: the stage 49 places still as stage 49 on stage 54
 ('veincamemu54', 'stage_veincam/emu_veincam.py', THREADCAP, ANIMCAP, None, []),  # unicorn: the stage 52 places still as stage 52 on stage 54
 ('releasewalk', 'stage_releasewalk/check_releasewalk.py', ANIMCAP, RELEASEWALK, WS + 'stage_releasewalk/55_releasewalk.json', []),  # static (capstone); input = stage 54
 ('releasewalkemu', 'stage_releasewalk/emu_releasewalk.py', ANIMCAP, RELEASEWALK, None, []),  # unicorn: the release list on stage 54 and 55, every size and growth, the crash of the dumps
 ('animcapemu55', 'stage_animcap/emu_animcap.py', HEAP512, RELEASEWALK, None, []),  # unicorn: the animation table still as stage 54 on stage 55
 ('heap512emu55', 'stage_heap512/emu_heap512.py', VEINCAM, RELEASEWALK, None, []),  # unicorn: the stage 53 heap still as stage 53 on stage 55
 ('missionemu55', 'stage_combat/emu_mission.py', HIT, RELEASEWALK, None, []),  # unicorn: the stage 49 places still as stage 49 on stage 55
 ('veincamemu55', 'stage_veincam/emu_veincam.py', THREADCAP, RELEASEWALK, None, []),  # unicorn: the stage 52 places still as stage 52 on stage 55
 ('approach', 'stage_approach/check_approach.py', RELEASEWALK, APPROACH, WS + 'stage_approach/56_approach.json', []),  # static (capstone); input = stage 55
 ('approachemu', 'stage_approach/emu_approach.py', RELEASEWALK, APPROACH, None, []),  # unicorn: the melee approach of stage 55 and 56 at 30 to 165 fps
 ('releasewalkemu56', 'stage_releasewalk/emu_releasewalk.py', ANIMCAP, APPROACH, None, []),  # unicorn: the release list still as stage 55 on stage 56
 ('animcapemu56', 'stage_animcap/emu_animcap.py', HEAP512, APPROACH, None, []),  # unicorn: the animation table still as stage 54 on stage 56
 ('heap512emu56', 'stage_heap512/emu_heap512.py', VEINCAM, APPROACH, None, []),  # unicorn: the stage 53 heap still as stage 53 on stage 56
 ('missionemu56', 'stage_combat/emu_mission.py', HIT, APPROACH, None, []),  # unicorn: the stage 49 places still as stage 49 on stage 56
 ('veincamemu56', 'stage_veincam/emu_veincam.py', THREADCAP, APPROACH, None, []),  # unicorn: the stage 52 places still as stage 52 on stage 56
 ('grenade', 'stage_grenade/check_grenade.py', APPROACH, GRENADE, WS + 'stage_grenade/57_grenade.json', []),  # static (capstone); input = stage 56
 ('grenadeemu', 'stage_grenade/emu_grenade.py', APPROACH, GRENADE, None, []),  # unicorn: the projectile filter 0x48d170 on stage 56 and 57, bit 26 on / off, thrower / launcher / partner cases, the stick path
 ('approachemu57', 'stage_approach/emu_approach.py', RELEASEWALK, GRENADE, None, []),  # unicorn: the melee approach still as stage 56 on stage 57
 ('releasewalkemu57', 'stage_releasewalk/emu_releasewalk.py', ANIMCAP, GRENADE, None, []),  # unicorn: the release list still as stage 55 on stage 57
 ('animcapemu57', 'stage_animcap/emu_animcap.py', HEAP512, GRENADE, None, []),  # unicorn: the animation table still as stage 54 on stage 57
 ('heap512emu57', 'stage_heap512/emu_heap512.py', VEINCAM, GRENADE, None, []),  # unicorn: the stage 53 heap still as stage 53 on stage 57
 ('missionemu57', 'stage_combat/emu_mission.py', HIT, GRENADE, None, []),  # unicorn: the stage 49 places still as stage 49 on stage 57
 ('veincamemu57', 'stage_veincam/emu_veincam.py', THREADCAP, GRENADE, None, []),  # unicorn: the stage 52 places still as stage 52 on stage 57
 ('slowcam', 'stage_slowcam/check_slowcam.py', GRENADE, SLOWCAM, WS + 'stage_slowcam/58_slowcam.json', []),  # static (capstone); input = stage 57
 ('slowcamemu', 'stage_slowcam/emu_slowcam.py', GRENADE, SLOWCAM, None, []),  # unicorn: the five camera functions on stage 57 and 58 with world scales 0.001 .. 2, bits 27 / 28 on / off, InstanceParams[1]
 ('grenadeemu58', 'stage_grenade/emu_grenade.py', APPROACH, SLOWCAM, None, []),  # unicorn: the projectile filter still as stage 57 on stage 58
 ('approachemu58', 'stage_approach/emu_approach.py', RELEASEWALK, SLOWCAM, None, []),  # unicorn: the melee approach still as stage 56 on stage 58
 ('releasewalkemu58', 'stage_releasewalk/emu_releasewalk.py', ANIMCAP, SLOWCAM, None, []),  # unicorn: the release list still as stage 55 on stage 58
 ('animcapemu58', 'stage_animcap/emu_animcap.py', HEAP512, SLOWCAM, None, []),  # unicorn: the animation table still as stage 54 on stage 58
 ('heap512emu58', 'stage_heap512/emu_heap512.py', VEINCAM, SLOWCAM, None, []),  # unicorn: the stage 53 heap still as stage 53 on stage 58
 ('missionemu58', 'stage_combat/emu_mission.py', HIT, SLOWCAM, None, []),  # unicorn: the stage 49 places still as stage 49 on stage 58
 ('veincamemu58', 'stage_veincam/emu_veincam.py', THREADCAP, SLOWCAM, None, []),  # unicorn: the stage 52 places still as stage 52 on stage 58
 ('shadowbar', 'stage_shadowbar/check_shadowbar.py', SLOWCAM, SHADOWBAR, WS + 'stage_shadowbar/59_shadowbar.json', []),  # static (capstone); input = stage 58
 ('shadowbaremu', 'stage_shadowbar/emu_shadowbar.py', SLOWCAM, SHADOWBAR, None, []),  # unicorn: the larabase binder, f71 / f72 / f73 in every state, one use of the shadow power frame by frame
 ('slowcamemu59', 'stage_slowcam/emu_slowcam.py', GRENADE, SHADOWBAR, None, []),  # unicorn: the cameras still as stage 58 on stage 59
 ('grenadeemu59', 'stage_grenade/emu_grenade.py', APPROACH, SHADOWBAR, None, []),  # unicorn: the projectile filter still as stage 57 on stage 59
 ('approachemu59', 'stage_approach/emu_approach.py', RELEASEWALK, SHADOWBAR, None, []),  # unicorn: the melee approach still as stage 56 on stage 59
 ('releasewalkemu59', 'stage_releasewalk/emu_releasewalk.py', ANIMCAP, SHADOWBAR, None, []),  # unicorn: the release list still as stage 55 on stage 59
 ('animcapemu59', 'stage_animcap/emu_animcap.py', HEAP512, SHADOWBAR, None, []),  # unicorn: the animation table still as stage 54 on stage 59
 ('heap512emu59', 'stage_heap512/emu_heap512.py', VEINCAM, SHADOWBAR, None, []),  # unicorn: the stage 53 heap still as stage 53 on stage 59
 ('missionemu59', 'stage_combat/emu_mission.py', HIT, SHADOWBAR, None, []),  # unicorn: the stage 49 places still as stage 49 on stage 59
 ('veincamemu59', 'stage_veincam/emu_veincam.py', THREADCAP, SHADOWBAR, None, []),  # unicorn: the stage 52 places still as stage 52 on stage 59
 ('startguard', 'stage_startguard/check_startguard.py', SHADOWBAR, STARTGUARD, WS + 'stage_startguard/60_startguard.json', []),  # static (capstone); input = stage 59
 ('startguardemu', 'stage_startguard/emu_startguard.py', SHADOWBAR, STARTGUARD, None, []),  # unicorn: the sound start 0x586db0 with the exe's FMOD code and an output that fails, on stage 59 and 60
 ('shadowbaremu60', 'stage_shadowbar/emu_shadowbar.py', SLOWCAM, STARTGUARD, None, []),  # unicorn: the shadow meter functions still as stage 59 on stage 60
 ('slowcamemu60', 'stage_slowcam/emu_slowcam.py', GRENADE, STARTGUARD, None, []),  # unicorn: the cameras still as stage 58 on stage 60
 ('grenadeemu60', 'stage_grenade/emu_grenade.py', APPROACH, STARTGUARD, None, []),  # unicorn: the projectile filter still as stage 57 on stage 60
 ('approachemu60', 'stage_approach/emu_approach.py', RELEASEWALK, STARTGUARD, None, []),  # unicorn: the melee approach still as stage 56 on stage 60
 ('releasewalkemu60', 'stage_releasewalk/emu_releasewalk.py', ANIMCAP, STARTGUARD, None, []),  # unicorn: the release list still as stage 55 on stage 60
 ('animcapemu60', 'stage_animcap/emu_animcap.py', HEAP512, STARTGUARD, None, []),  # unicorn: the animation table still as stage 54 on stage 60
 ('heap512emu60', 'stage_heap512/emu_heap512.py', VEINCAM, STARTGUARD, None, []),  # unicorn: the stage 53 heap still as stage 53 on stage 60
 ('missionemu60', 'stage_combat/emu_mission.py', HIT, STARTGUARD, None, []),  # unicorn: the stage 49 places still as stage 49 on stage 60
 ('veincamemu60', 'stage_veincam/emu_veincam.py', THREADCAP, STARTGUARD, None, []),  # unicorn: the stage 52 places still as stage 52 on stage 60
 ('climbemu60', 'stage_climb/emu_climb.py', MELEE, STARTGUARD, None, []),  # unicorn: the climbing fixes still as stage 46 on stage 60 (same section .tuclb)
 ('nodiag', 'stage_nodiag/check_nodiag.py', STARTGUARD, NODIAG, WS + 'stage_nodiag/61_nodiag.json', []),  # static (capstone); input = stage 60
 ('nodiagemu', 'stage_nodiag/emu_nodiag.py', STARTGUARD, NODIAG, None, []),  # unicorn: conditions, wall test and animation start on stage 60 and 61
 ('startguardemu61', 'stage_startguard/emu_startguard.py', SHADOWBAR, NODIAG, None, []),  # unicorn: the sound start still as stage 60 on stage 61
 ('shadowbaremu61', 'stage_shadowbar/emu_shadowbar.py', SLOWCAM, NODIAG, None, []),  # unicorn: the shadow meter functions still as stage 59 on stage 61
 ('slowcamemu61', 'stage_slowcam/emu_slowcam.py', GRENADE, NODIAG, None, []),  # unicorn: the cameras still as stage 58 on stage 61
 ('grenadeemu61', 'stage_grenade/emu_grenade.py', APPROACH, NODIAG, None, []),  # unicorn: the projectile filter still as stage 57 on stage 61
 ('approachemu61', 'stage_approach/emu_approach.py', RELEASEWALK, NODIAG, None, []),  # unicorn: the melee approach still as stage 56 on stage 61
 ('releasewalkemu61', 'stage_releasewalk/emu_releasewalk.py', ANIMCAP, NODIAG, None, []),  # unicorn: the release list still as stage 55 on stage 61
 ('animcapemu61', 'stage_animcap/emu_animcap.py', HEAP512, NODIAG, None, []),  # unicorn: the animation table still as stage 54 on stage 61
 ('heap512emu61', 'stage_heap512/emu_heap512.py', VEINCAM, NODIAG, None, []),  # unicorn: the stage 53 heap still as stage 53 on stage 61
 ('missionemu61', 'stage_combat/emu_mission.py', HIT, NODIAG, None, []),  # unicorn: the stage 49 places still as stage 49 on stage 61
 ('veincamemu61', 'stage_veincam/emu_veincam.py', THREADCAP, NODIAG, None, []),  # unicorn: the stage 52 places still as stage 52 on stage 61
 ('climbemu61', 'stage_climb/emu_climb.py', MELEE, NODIAG, None, []),  # unicorn: the climbing fixes still as stage 46 on stage 61
 ('notify', 'stage_notify/check_notify.py', NODIAG, NOTIFY, WS + 'stage_notify/62_notify.json', []),  # static (capstone); input = stage 61
 ('notifyemu', 'stage_notify/emu_notify.py', NODIAG, NOTIFY, None, []),  # unicorn: constructor / reset, the handler 0x768a20 and the activities of a record on stage 61 and 62, bit 29 on / off
 ('nodiagemu62', 'stage_nodiag/emu_nodiag.py', STARTGUARD, NOTIFY, None, []),  # unicorn: conditions, wall test and animation start still as stage 61 on stage 62
 ('startguardemu62', 'stage_startguard/emu_startguard.py', SHADOWBAR, NOTIFY, None, []),  # unicorn: the sound start still as stage 60 on stage 62
 ('shadowbaremu62', 'stage_shadowbar/emu_shadowbar.py', SLOWCAM, NOTIFY, None, []),  # unicorn: the shadow meter functions still as stage 59 on stage 62
 ('slowcamemu62', 'stage_slowcam/emu_slowcam.py', GRENADE, NOTIFY, None, []),  # unicorn: the cameras still as stage 58 on stage 62
 ('grenadeemu62', 'stage_grenade/emu_grenade.py', APPROACH, NOTIFY, None, []),  # unicorn: the projectile filter still as stage 57 on stage 62
 ('approachemu62', 'stage_approach/emu_approach.py', RELEASEWALK, NOTIFY, None, []),  # unicorn: the melee approach still as stage 56 on stage 62
 ('releasewalkemu62', 'stage_releasewalk/emu_releasewalk.py', ANIMCAP, NOTIFY, None, []),  # unicorn: the release list still as stage 55 on stage 62
 ('animcapemu62', 'stage_animcap/emu_animcap.py', HEAP512, NOTIFY, None, []),  # unicorn: the animation table still as stage 54 on stage 62
 ('heap512emu62', 'stage_heap512/emu_heap512.py', VEINCAM, NOTIFY, None, []),  # unicorn: the stage 53 heap still as stage 53 on stage 62
 ('missionemu62', 'stage_combat/emu_mission.py', HIT, NOTIFY, None, []),  # unicorn: the stage 49 places still as stage 49 on stage 62
 ('veincamemu62', 'stage_veincam/emu_veincam.py', THREADCAP, NOTIFY, None, []),  # unicorn: the stage 52 places still as stage 52 on stage 62
 ('climbemu62', 'stage_climb/emu_climb.py', MELEE, NOTIFY, None, []),  # unicorn: the climbing fixes still as stage 46 on stage 62
 ('veinreach', 'stage_veinreach/check_veinreach.py', NOTIFY, VEINREACH, WS + 'stage_veinreach/63_veinreach.json', []),  # static (capstone); input = stage 62
 ('veinreachemu', 'stage_veinreach/emu_veinreach.py', NOTIFY, VEINREACH, None, []),  # unicorn: script function 0x31 on stage 62 and 63
 ('shadowshot', 'stage_shadowshot/check_shadowshot.py', VEINREACH, SHADOWSHOT, WS + 'stage_shadowshot/64_shadowshot.json', []),  # static (capstone); input = stage 63
 ('shadowshotemu', 'stage_shadowshot/emu_shadowshot.py', VEINREACH, SHADOWSHOT, None, []),  # unicorn: weapon query 0x38 on stage 63 and 64
 ('shadowcam', 'stage_shadowcam/check_shadowcam.py', SHADOWSHOT, SHADOWCAM, WS + 'stage_shadowcam/65_shadowcam.json', []),  # static (capstone); input = stage 64
 ('shadowcamemu', 'stage_shadowcam/emu_shadowcam.py', SHADOWSHOT, SHADOWCAM, None, []),  # unicorn: the mode choice of the camera manager on stage 64 and 65
 ('shadowshotemu65', 'stage_shadowshot/emu_shadowshot.py', VEINREACH, SHADOWCAM, None, []),  # unicorn: the bullet choice still as stage 64 on stage 65
 ('veinreachemu65', 'stage_veinreach/emu_veinreach.py', NOTIFY, SHADOWCAM, None, []),  # unicorn: the script function still as stage 63 on stage 65
 ('notifyemu65', 'stage_notify/emu_notify.py', NODIAG, SHADOWCAM, None, []),  # unicorn: the handler 0x768a20 still as stage 62 on stage 65
 ('nodiagemu65', 'stage_nodiag/emu_nodiag.py', STARTGUARD, SHADOWCAM, None, []),  # unicorn: conditions, wall test and animation start still as stage 61 on stage 65
 ('startguardemu65', 'stage_startguard/emu_startguard.py', SHADOWBAR, SHADOWCAM, None, []),  # unicorn: the sound start still as stage 60 on stage 65
 ('shadowbaremu65', 'stage_shadowbar/emu_shadowbar.py', SLOWCAM, SHADOWCAM, None, []),  # unicorn: the shadow meter functions still as stage 59 on stage 65
 ('slowcamemu65', 'stage_slowcam/emu_slowcam.py', GRENADE, SHADOWCAM, None, []),  # unicorn: the cameras still as stage 58 on stage 65
 ('grenadeemu65', 'stage_grenade/emu_grenade.py', APPROACH, SHADOWCAM, None, []),  # unicorn: the projectile filter still as stage 57 on stage 65
 ('approachemu65', 'stage_approach/emu_approach.py', RELEASEWALK, SHADOWCAM, None, []),  # unicorn: the melee approach still as stage 56 on stage 65
 ('releasewalkemu65', 'stage_releasewalk/emu_releasewalk.py', ANIMCAP, SHADOWCAM, None, []),  # unicorn: the release list still as stage 55 on stage 65
 ('animcapemu65', 'stage_animcap/emu_animcap.py', HEAP512, SHADOWCAM, None, []),  # unicorn: the animation table still as stage 54 on stage 65
 ('heap512emu65', 'stage_heap512/emu_heap512.py', VEINCAM, SHADOWCAM, None, []),  # unicorn: the stage 53 heap still as stage 53 on stage 65
 ('missionemu65', 'stage_combat/emu_mission.py', HIT, SHADOWCAM, None, []),  # unicorn: the stage 49 places still as stage 49 on stage 65
 ('veincamemu65', 'stage_veincam/emu_veincam.py', THREADCAP, SHADOWCAM, None, []),  # unicorn: the stage 52 places still as stage 52 on stage 65
 ('climbemu65', 'stage_climb/emu_climb.py', MELEE, SHADOWCAM, None, []),  # unicorn: the climbing fixes still as stage 46 on stage 65
 ('lightorder', 'stage_lightorder/check_lightorder.py', SHADOWCAM, LIGHTORDER, WS + 'stage_lightorder/66_lightorder.json', []),  # static (capstone); input = stage 65
 ('lightorderemu', 'stage_lightorder/emu_lightorder.py', SHADOWCAM, LIGHTORDER, None, []),  # unicorn: set builder and slot distributor on stage 65 and 66
 ('shadowcamemu66', 'stage_shadowcam/emu_shadowcam.py', SHADOWSHOT, LIGHTORDER, None, []),  # unicorn: the mode choice still as stage 65 on stage 66
 ('shadowshotemu66', 'stage_shadowshot/emu_shadowshot.py', VEINREACH, LIGHTORDER, None, []),  # unicorn: the bullet choice still as stage 64 on stage 66
 ('veinreachemu66', 'stage_veinreach/emu_veinreach.py', NOTIFY, LIGHTORDER, None, []),  # unicorn: the script function still as stage 63 on stage 66
 ('notifyemu66', 'stage_notify/emu_notify.py', NODIAG, LIGHTORDER, None, []),  # unicorn: the handler 0x768a20 still as stage 62 on stage 66
 ('nodiagemu66', 'stage_nodiag/emu_nodiag.py', STARTGUARD, LIGHTORDER, None, []),  # unicorn: conditions, wall test and animation start still as stage 61 on stage 66
 ('startguardemu66', 'stage_startguard/emu_startguard.py', SHADOWBAR, LIGHTORDER, None, []),  # unicorn: the sound start still as stage 60 on stage 66
 ('shadowbaremu66', 'stage_shadowbar/emu_shadowbar.py', SLOWCAM, LIGHTORDER, None, []),  # unicorn: the shadow meter functions still as stage 59 on stage 66
 ('slowcamemu66', 'stage_slowcam/emu_slowcam.py', GRENADE, LIGHTORDER, None, []),  # unicorn: the cameras still as stage 58 on stage 66
 ('grenadeemu66', 'stage_grenade/emu_grenade.py', APPROACH, LIGHTORDER, None, []),  # unicorn: the projectile filter still as stage 57 on stage 66
 ('approachemu66', 'stage_approach/emu_approach.py', RELEASEWALK, LIGHTORDER, None, []),  # unicorn: the melee approach still as stage 56 on stage 66
 ('releasewalkemu66', 'stage_releasewalk/emu_releasewalk.py', ANIMCAP, LIGHTORDER, None, []),  # unicorn: the release list still as stage 55 on stage 66
 ('animcapemu66', 'stage_animcap/emu_animcap.py', HEAP512, LIGHTORDER, None, []),  # unicorn: the animation table still as stage 54 on stage 66
 ('heap512emu66', 'stage_heap512/emu_heap512.py', VEINCAM, LIGHTORDER, None, []),  # unicorn: the stage 53 heap still as stage 53 on stage 66
 ('missionemu66', 'stage_combat/emu_mission.py', HIT, LIGHTORDER, None, []),  # unicorn: the stage 49 places still as stage 49 on stage 66
 ('veincamemu66', 'stage_veincam/emu_veincam.py', THREADCAP, LIGHTORDER, None, []),  # unicorn: the stage 52 places still as stage 52 on stage 66
 ('climbemu66', 'stage_climb/emu_climb.py', MELEE, LIGHTORDER, None, []),  # unicorn: the climbing fixes still as stage 46 on stage 66
]
SINGLE = [  # single-exe gates (patched exe)
 ('sap',  'b265_sap/emu_sapctor.py', SAP),
 ('cs2',  'b269_crash/emu_guard2.py', FINAL),
 ('fin1008', 'b293_finisher/emu_fin1008.py', FIN1008),
 ('fin1008s', 'b293_finisher/check_fin1008.py', FIN1008),
 ('k2fix44', 'stage_k2fix/check_k2fix.py', DEATH),  # static (capstone), NEW only: K2 still 474.075 with its one consumer on stage 44
 ('k2fix45', 'stage_k2fix/check_k2fix.py', MELEE),  # static (capstone), NEW only: the same on stage 45
 ('k2fix46', 'stage_k2fix/check_k2fix.py', CLIMB),  # static (capstone), NEW only: K2 still 474.075 with its one consumer on stage 46
 ('k2fix47', 'stage_k2fix/check_k2fix.py', PADSHADOW),  # static (capstone), NEW only: K2 still 474.075 with its one consumer on stage 47
 ('fin1008emu47', 'b293_finisher/emu_fin1008.py', PADSHADOW),  # unicorn: the stage 39 finisher handlers still run on stage 47 (code next to ps_held in .tufin)
 ('fin1008s47', 'b293_finisher/check_fin1008.py', PADSHADOW),  # static: the stage 39 bytes still match on stage 47
 ('k2fix48', 'stage_k2fix/check_k2fix.py', HIT),  # static (capstone), NEW only: the same on stage 48
 ('fin1008emu48', 'b293_finisher/emu_fin1008.py', HIT),  # unicorn: the stage 39 finisher handlers still run on stage 48
 ('fin1008s48', 'b293_finisher/check_fin1008.py', HIT),  # static: the stage 39 bytes still match on stage 48
 ('k2fix49', 'stage_k2fix/check_k2fix.py', MISSION),  # static (capstone), NEW only: the same on stage 49
 ('fin1008emu49', 'b293_finisher/emu_fin1008.py', MISSION),  # unicorn: the stage 39 finisher handlers still run on stage 49
 ('fin1008s49', 'b293_finisher/check_fin1008.py', MISSION),  # static: the stage 39 bytes still match on stage 49
 ('k2fix50', 'stage_k2fix/check_k2fix.py', CONTINUE),  # static (capstone), NEW only: the same on stage 50
 ('fin1008emu50', 'b293_finisher/emu_fin1008.py', CONTINUE),  # unicorn: the stage 39 finisher handlers still run on stage 50
 ('k2fix51', 'stage_k2fix/check_k2fix.py', THREADCAP),  # static (capstone), NEW only: the same on stage 51
 ('fin1008emu51', 'b293_finisher/emu_fin1008.py', THREADCAP),  # unicorn: the stage 39 finisher handlers still run on stage 51
 ('k2fix52', 'stage_k2fix/check_k2fix.py', VEINCAM),  # static (capstone), NEW only: the same on stage 52
 ('fin1008emu52', 'b293_finisher/emu_fin1008.py', VEINCAM),  # unicorn: the stage 39 finisher handlers still run on stage 52
 ('k2fix53', 'stage_k2fix/check_k2fix.py', HEAP512),  # static (capstone), NEW only: the same on stage 53
 ('fin1008emu53', 'b293_finisher/emu_fin1008.py', HEAP512),  # unicorn: the stage 39 finisher handlers still run on stage 53
 ('k2fix54', 'stage_k2fix/check_k2fix.py', ANIMCAP),  # static (capstone), NEW only: the same on stage 54
 ('fin1008emu54', 'b293_finisher/emu_fin1008.py', ANIMCAP),  # unicorn: the stage 39 finisher handlers still run on stage 54
 ('k2fix55', 'stage_k2fix/check_k2fix.py', RELEASEWALK),  # static (capstone), NEW only: the same on stage 55
 ('fin1008emu55', 'b293_finisher/emu_fin1008.py', RELEASEWALK),  # unicorn: the stage 39 finisher handlers still run on stage 55
 ('k2fix56', 'stage_k2fix/check_k2fix.py', APPROACH),  # static (capstone), NEW only: the same on stage 56
 ('fin1008emu56', 'b293_finisher/emu_fin1008.py', APPROACH),  # unicorn: the stage 39 finisher handlers still run on stage 56
 ('k2fix57', 'stage_k2fix/check_k2fix.py', GRENADE),  # static (capstone), NEW only: the same on stage 57
 ('fin1008emu57', 'b293_finisher/emu_fin1008.py', GRENADE),  # unicorn: the stage 39 finisher handlers still run on stage 57
 ('k2fix58', 'stage_k2fix/check_k2fix.py', SLOWCAM),  # static (capstone), NEW only: the same on stage 58
 ('fin1008emu58', 'b293_finisher/emu_fin1008.py', SLOWCAM),  # unicorn: the stage 39 finisher handlers still run on stage 58
 ('k2fix59', 'stage_k2fix/check_k2fix.py', SHADOWBAR),  # static (capstone), NEW only: the same on stage 59 (its code begins right behind K2)
 ('fin1008emu59', 'b293_finisher/emu_fin1008.py', SHADOWBAR),  # unicorn: the stage 39 finisher handlers still run on stage 59
 ('k2fix60', 'stage_k2fix/check_k2fix.py', STARTGUARD),  # static (capstone), NEW only: the same on stage 60
 ('fin1008emu60', 'b293_finisher/emu_fin1008.py', STARTGUARD),  # unicorn: the stage 39 finisher handlers still run on stage 60
 ('k2fix61', 'stage_k2fix/check_k2fix.py', NODIAG),  # static (capstone), NEW only: the same on stage 61
 ('fin1008emu61', 'b293_finisher/emu_fin1008.py', NODIAG),  # unicorn: the stage 39 finisher handlers still run on stage 61
 ('k2fix62', 'stage_k2fix/check_k2fix.py', NOTIFY),  # static (capstone), NEW only: the same on stage 62
 ('fin1008emu62', 'b293_finisher/emu_fin1008.py', NOTIFY),  # unicorn: the stage 39 finisher handlers still run on stage 62
 ('k2fix65', 'stage_k2fix/check_k2fix.py', SHADOWCAM),  # static (capstone), NEW only: the same on stage 65
 ('fin1008emu65', 'b293_finisher/emu_fin1008.py', SHADOWCAM),  # unicorn: the stage 39 finisher handlers still run on stage 65
 ('k2fix66', 'stage_k2fix/check_k2fix.py', LIGHTORDER),  # static (capstone), NEW only: the same on stage 66
 ('fin1008emu66', 'b293_finisher/emu_fin1008.py', LIGHTORDER),  # unicorn: the stage 39 finisher handlers still run on stage 66
]


def prepare():
    RB.prepare()
    extra = ['work/ws/b250_verifica']
    for d in extra:
        os.makedirs(SRC + d + '/tmp', exist_ok=True)
        for f in glob.glob(ROOT + d + '/*.py'):
            s = open(f, encoding='utf-8').read().replace('/path/to/trudlcport', ROOT.rstrip('/'))
            open(SRC + d + '/' + os.path.basename(f), 'w', encoding='utf-8', newline='').write(s)
    for d in ('b250_verifica', 'b245_fin'): shutil.copy(WS + 'b245_fin/tru_s8n_fin_cs.json', SWS + d + '/tru_s8n_fin_cs.json')
    # in the copies: every reference to a copied script/folder -> the copy (so no gate writes to or imports from the originals)
    for f in glob.glob(SRC + 'work/ws/**/*.py', recursive=True) + glob.glob(SRC + 'tools/*.py'):
        s = open(f, encoding='utf-8', errors='surrogateescape').read(); s0 = s
        def rp(m):
            p = m.group(0); rel = p[len(ROOT):]
            if os.path.exists(SRC + rel) or rel.startswith('work/ws/b250_verifica/tmp'): return SRC + rel
            return p
        s = s.replace("[sys.executable, '-I',", "[sys.executable, '-I', '-B',")   # the gates re-run the scripts with -I: without -B they would write __pycache__ in the originals
        s = re.sub(re.escape(ROOT) + r"(?:work/ws/(?:b236|b245_fx|b245_qe|b245_fin|b246_crash|b247_chunk|b250_verifica|b262_hairdump|b265_sap|b269_crash|b293_finisher|dlc2_tuport/exe_build|dlc2_wallvein)|tools)(?:/[A-Za-z0-9_.]+)*", rp, s)
        if s != s0: open(f, 'w', encoding='utf-8', errors='surrogateescape', newline='').write(s)


def run1(name, args, cwd, mode):
    env = dict(RB.ENV); env['PYTHONDONTWRITEBYTECODE'] = '1'
    try:
        r = subprocess.run([sys.executable, '-I', '-B'] + args, capture_output=True, text=True, env=env, cwd=cwd, timeout=900)
        out, rc = r.stdout + r.stderr, r.returncode
    except subprocess.TimeoutExpired:
        out, rc = 'TIMEOUT 900 s', -1
    open(G + mode + '/' + name + '.txt', 'w', encoding='utf-8').write('$ ' + ' '.join(args) + '\n' + out)
    last = out.strip().splitlines()[-1] if out.strip() else ''
    return '%-6s rc=%d %s' % (name, rc, last[:200])


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'nat'
    final = sys.argv[2] if len(sys.argv) > 2 else FINAL
    os.makedirs(G + mode, exist_ok=True); prepare()
    jobs = []
    for name, g, orig, pat, js, dumps in GATES:
        miss = [x for x in dumps if not os.path.exists(x)]
        if miss: jobs.append((name, None, 'MISSING_DUMP ' + ' '.join(miss))); continue
        p = pat if mode == 'nat' else final
        if mode != 'nat' and js:   # the gate reads <NEW>.json: copy of the final exe next to the stage json
            p = G + mode + '/final_%s.exe' % name; shutil.copy(final, p); shutil.copy(js, os.path.splitext(p)[0] + '.json')
        jobs.append((name, ([SWS + g, orig, p], os.path.dirname(SWS + g)), None))
    for name, g, exe in SINGLE:
        jobs.append((name, ([SWS + g, exe if mode == 'nat' else final], os.path.dirname(SWS + g)), None))
    with ThreadPoolExecutor(6) as ex:
        futs = [(n, ex.submit(run1, n, a[0], a[1], mode)) if a else (n, msg) for n, a, msg in jobs]
        res = [(f.result() if not isinstance(f, str) else '%-6s %s' % (n, f)) for n, f in futs]
    open(G + mode + '/ESITO.txt', 'w', encoding='utf-8').write('mode %s, final %s md5 %s\n' % (mode, final, hashlib.md5(open(final, 'rb').read()).hexdigest()) + '\n'.join(res) + '\n')
    print('\n'.join(res))


if __name__ == '__main__':
    main()
