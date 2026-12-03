# Handoff — WOTU Coco mod (Jeff / Black Holing Scyther / Grey)

Branch: `claude/character-hooks-mechanics-3xqa5v`. Commit/push only here; no PR unless asked.
Attribution lines go at the end of every commit (see any recent commit for the two lines).

## How to build + test (no Android emulator in this env — static + Unicorn only)
Scratch root: `S=/tmp/claude-0/-home-user-mod-this-game-claude/51a3ce15-244d-5021-bb4f-fc7dfc2fb7b8/scratchpad`
- Full build + emulator tests: `bash $S/tools2/rebuild.sh $S/assets5`
  - builds `$S/jout2/WOTU_COCO69_Jeff.apk` (signed, same debug key), runs `tests/emu_test.py`.
  - the build applies the shader fix + the user's save-recovery dex fix automatically.
- Fuzz (randomized fights under Unicorn, catches hangs / invalid memory):
  `$S/venv/bin/python $S/tools2/fuzz.py $S/jout2/libyoyo.so $S/jout2/gen/jeff.elf $S/jout2/gen/engine.ld 1600 <seed> cpu grey`
- Replay renderer (rasterizes real draw calls to PNGs): `$S/tools2/replay.py ... <scenario>`
  scenarios: `grey`, `grey2`, `grey3`, `combos`, `moves`, `void`.
- Run python art/move scripts WITHOUT `-I` (they import sibling modules): `$S/venv/bin/python art/grey/moves.py <out.h>`.
- Deliverables go in `$S/deliver`. Last shipped: `WOTU_COCO69_v26.2_Impossible_Poo_Fixes.apk` (built in `$S/rb262`).

## v26.2 (Impossible poo bug fixes) — BUILT
User: "The new difficulty is severely bugged" (no details; before that "Add gojo and his strongest abilities" - declined
as a copyrighted character, offered an original fighter; the user then pointed at the difficulty). No Gojo in the game
data. Found by review (not reproducible in the emulator, which has no real fights):
- 121 objects descend from o_parent_special (428), many long-lived (turrets o_plr_custom_special_29, minions, Arashi's
  windwall, Dracula's firewall, trees, spell circles, Dakar minions): any of the enemy's near the CPU was a permanent
  threat -> permanent guard. Now: a 428 descendant with |hspeed|+|vspeed| < 1 counts only while touching (margin 4,
  no lookahead); GUARD_PATIENCE 40 frames guarding with no guard point lost (defend_charge never dropped) -> ignore
  threats IGNORE_FRAMES 45 (tail cleared) - also covers long wind-ups (charging skills: is_attacking for 40+ frames).
- v26.1's mana refill filled the bar; jeff/scyther/grey/emerald CPUs (not the zombies) start their ultimate on any
  keyp_special with a full bar (cpu_wants_special; Jeff: 2/3 K.O. cinematics). Refill now stops at min(max,100)-1;
  objects 685/686/687/690 on a full bar: no power presses while ult_wait (ULT_COOLDOWN 1800 frames, set when it presses one).
- Evade jumped every frame (bunny hop): once per threat episode (jumped). adx < 6: dir = facing (no flip-flop turning).
  A failed guard roll is re-rolled after 12 frames. Waiting in front of a long attack: WAIT_PATIENCE 45 frames.
  SKILL_COOLDOWN 40, SKILL_WHIM 6%.
- Real-game scale (SPRT): fighters 64x64, origin (32, 64), bbox x 20..43, y 16..63 (24 px wide, 48 tall); s_mask_hit_32
  hitboxes ~28 px in front -> reach to an enemy centre ~56 px: MELEE_X 56 / THREAT_X 92 hold.
- Results on the shipped build ($S/rb262): emu_test 782/782 (still turret: no threat when not touching; one touching:
  guard <= 40 frames then fights; wind-up that never lands: guarded 39 frames then punished; real string guarded
  100/100; one jump; no turning on top; Jeff CPU on a full bar: 1 ultimate in 5 s); fuzz_impossible seeds 1-3 clean.
  NOTE for tests: object_index is read natively from the instance (emu: ptr + 0xb8), not from a variable slot.

## v26.1 (Impossible poo, way harder) — BUILT
User: "Make it way harder". impossible.c: GUARD_PERCENT 97 (was 90) and no reaction delay (was 0-2 frames for
melee starts); input reading: the enemy controller's keyp_action1/2/special in reach (92x60, facing) count as a
melee threat; DAMAGE_DEALT 2.0 / DAMAGE_TAKEN 0.5 (was 1.35 / 0.70); refill() once a frame before think(): plr_energy
+0.5 x deltatime up to plr_maxenergy (NOT kept full: jeff/scyther/grey/emerald CPUs start their ultimate on any
keyp_special with a full bar - Jeff picks a K.O. cinematic 2 times in 3), defend_charge +1 every 10 frames up to 7
(stock +1/40); SKILL_COOLDOWN 30 (was 50), SKILL_WHIM 8% a frame at range (was 4%), finisher after 4 presses (was 6).
Tests: emu_test [44] updated (guard on the threat's first frame, button reading, guard / mana refill, x2 / x0.5).
Results on the shipped build ($S/rb261): emu_test 773/773 (attack starts guarded 30/30 on their first frame, presses
19/20, hitboxes 20/20, shots 20/20, unguardable dodged 18/20); fuzz_impossible seeds 1-3 (3000 frames) clean.

## v26 (Impossible poo CPU difficulty) — BUILT
User: "Make emerald bot smarter" -> "I meant make the cpu extremely hard, the name for it is "Impossible poo" and it is
after "extremely hard" level" -> "I meant very hard difficulty". So: a 5th CPU difficulty after Very Hard.
- Stock facts (decompiled, `$S/ana/c_diff.c`, `c_diffdraw.c`, `c_plrcontrols.c`, `c_ai_veryhard.c`): global.custom_difficulty
  1..4, saved by o_menu_config_difficulty Mouse_7 (0x170403c: 1>2>3>4>1, ini_write_real). Its Draw_0 (0x170455c):
  draw_sprite_ext(self), room 13 = title `txt` font 6 white at y-34 (+black shadow x-1,y+1), then font 0, self.col =
  global.col_buttons, label (room 2 prefix "Bots: ") at y-10 centred by string_width, room 36 = sprite 770 marks at
  x-50+25i,y+18 (subimg 0 x difficulty, subimg 1 for the rest of 4). scr_plr_controls picks scr_ai_easy..veryhard by
  custom_difficulty (also a boss-mode branch that always uses veryhard); difficulty only changes AI + rewards (no stat
  boosts in stock). scr_ai_veryhard (0x111c9f0) runs with self = CPU controller, writes key_* (bools) on it; skill 1 =
  keyp_special, skill 2 = key_down + keyp_special. Guard: is_defending = key_defend && !is_onair && can_move &&
  !is_hurt && !is_attacking && !is_charging && defend_charge > 0 (controller); a guarded hit (hitbox can_defend) costs
  defend_charge 1 (max 7, +1 per 40 frames) and chip damage; at 0 the guard breaks.
- `src/impossible.c`: custom_difficulty stays 4 (all stock logic = Very Hard); own switch in `impossible_poo.txt`
  (file_text real 1/0, read once, poo_state). Mouse_7 hook: 4 && off -> on (no stock call); on -> off + stock (4>1);
  else clear a stale switch + stock. Draw_0 hook: when on, own draw (same layout; draw_text_colour via
  YYGML_CallLegacyFunction so the `txt` RValue string is passed as is; label "Impossible poo" pulsing red; room 36:
  five marks tinted 0x2020ff). scr_ai_veryhard hook: stock first, then (on, fight_local_active, plr_controller 2, alive)
  the brain re-sets all 9 keys: per-controller Brain[8] (id, frame, rng seeded with id+frame, guard roll per threat
  episode 90%, react 0-2 frames for melee starts, 0 for hitboxes/shots, guard tail 8 frames while their string goes on,
  punish window 24 frames after their attack ends, skill cooldown 50, finisher flag after 6 presses on a hurt enemy).
  Threats: enemy controller is_attacking within 92x60 px facing us; o_mask_hit (224) / OBJ_PARENT_SKILL (428)
  descendants with obj_parent == enemy controller whose bbox (+14 px) meets ours now or within 3 / 18 frames of
  hspeed/vspeed. can_defend == 0 (set and false) -> back off + jump. Twice in a frame -> the same keys (only if it chose).
  Damage: combat_subtract asks impossible_damage_scale(victim): attacker = hitbox obj_parent; CPU whose brain ran in
  the last 120 frames vs local human (role 1/3): x1.35 dealt, x0.70 taken; whole damage stays whole, min 1.
- Hooks: elfpatch FEATURE_RAW (0x170403c, [0xd10283ff, 0xfd0023e8], 'difficulty_click'), (0x170455c, [0x6db82beb,
  0x6d0123e9], 'difficulty_draw'), (0x111c9f0, [0x6db923e9, 0xa9017bfd], 'ai_veryhard'); trampolines in impossible.c
  (`sub sp, sp, #0xa0` / `stp d11, d10, [sp, #-0x80]!` / `stp d9, d8, [sp, #-0x70]!`); jeff.ld difficulty_click_cont
  0x1704040, difficulty_draw_cont 0x1704560, ai_veryhard_cont 0x111c9f4. gen_engine: YYGML_draw_set_font
  (`_Z19YYGML_draw_set_fonti`), VARS custom_difficulty col_buttons defend_charge key_charge, FUNCIDS draw_text_colour.
- Tests: emu_test [44] (button cycle + file, draw layout per room, guard odds/timing, no swing into attacks, facing,
  hitboxes/shots/unguardable/guard broken, wake-up, powers at range, charge, string + finisher, hurt, online, damage
  edge and its lapse). tests/fuzz_impossible.py (random controllers/fighters/hitboxes/shots, deletions, NaN/huge values,
  online/difficulty flips, clicks/draws; invariants: keys 0/1, never left+right or guard+attack from the brain, stock
  keys online / below Impossible poo, damage unchanged where the edge does not apply, scaled within range).
- Results on the shipped build ($S/rb26c): emu_test 768/768 ([44]: attack starts guarded 26/30 within 3 frames, hitboxes
  18/20 on the first frame, shots 18/20, unguardable dodged 19/20); fuzz_impossible seeds 1-7 clean (3000 frames each
  for 2-6, 500-2600 frames a run where the brain changed the keys); fuzz_emerald 5, fuzz_online 3, tools2/fuzz25 7 clean.
  NOTE: in a backgrounded `( ... ) & ( ... ) &` line, set S inside each subshell (or export it) - a plain `S=... &&`
  before the first `&` only reaches the first job.

## v25.2 (shared Infinite Mana online) — BUILT
User asked again for infinite mana online ("Keep it fully online", they meet random players). One-sided: declined
again (cheating on real players; o_control_online compares per-tick p1/p2 checksums). Offered and built instead: a
SHARED rule that needs both phones to run this APK with the switch on (user: "Ok do the other thing then").
- `src/online_rules.c`. Online netcode facts (decompiled): o_control_online Other_68 @0x14e0bc4 reads async_load
  type (3 = data), buffer, ip, port, then `buffer_read(buffer_u8)` = message id and acts only on 66-70 / 96-118
  (input = id 114: u16 tick + 9 buffer_bool; any non-zero byte reads as pressed, so no spare bits). Step_1 @0x14da768
  sends with network_send_udp(self.socket, global.otherplrip, global.otherplrport, buf, size). Rollback:
  nonline_rollback sets tick, calls nonline_set_state(tick % max_ticks), desync_timeout 45; save_state keeps 62
  controller values + fighter values (x, y, sprite, alarms, hp, energy, keys, states).
- Protocol (id 201, 20 bytes LE: 201 'W' 'M' ver1 | u32 nonce | u32 seen | u8 flags (bit0 mana) | u8 phase | u16 0 |
  u32 T): sent every 3 frames from jeff_frame -> online_rules_frame while the switch is on (and to T+60 once
  agreed). Smaller nonce leads: when both on and each has seen the other, propose T = tick + 300; follower accepts
  with >= 120 ticks to spare and ACKs; leader commits at T-90 with the ACK (else drops T, re-proposes); follower takes
  COMMIT before T, drops T at T otherwise. A new o_control_online (match) resets. Residual risk: every COMMIT in the
  last 90 ticks lost -> phones disagree (then the game's desync handling).
- Rule: combat_plr_step, `!controller && shared_mana_now()` (committed && o_control_online.tick >= T) -> refill the
  fighter's parent, before and after the stock step; every fighter, both phones; replayed ticks identical.
  The Coco word's bit 0 stays 0 online. Banner via impact_gui -> online_rules_gui (200 frames).
- Hook: elfpatch FEATURE_RAW (0x14e0bc4, [0xfc180fea, 0x6d0123e9], 'online_net_event'); trampoline
  `stock_online_net` (str d10, [sp, #-0x80]!; b online_net_cont = 0x14e0bc8). gen_engine: F_DsMapFindValue,
  F_NetworkSendUDP; VARS async_load socket tick otherplrip otherplrport. hooks.c `user_cheat_choice()`.
- Tests: emu_test [43] (hook installed; hello packets; no answer -> nothing; game packets still reach the game; leader
  path propose/ack/commit/from T; replayed tick before T; switch-off after agreement; banner; follower path; late
  proposal refused; no commit -> nothing; switched off -> silent; foreign packet passed on) - 710/710 on the shipped
  build ($S/rb252). tests/fuzz_online.py: random / malformed / truncated / foreign packets, rollback replays, switch
  flips, matches ending; invariant "the rule only at ticks >= a T the other side proposed, answered or committed";
  seeds 1-8 clean (seed 3 reaches the rule: 2568 active fighter steps; the others' noise - stray nonces, proposals
  that contradict the scripted peer - keeps restarting the talk, which is the fail-safe path). NOTE for the fuzzer:
  pop the scr_plr_step entry stub (HOOKS) or the fighters' steps never reach combat_plr_step.

## v25.1 (Mana Regen) — BUILT
User: "Infinite mana worked, make a system that does mana replenishment infinitely".
- Cheats panel bit 12 `Mana Regen` (ON bit, default off; ModSettings LABELS[12], fight section after Infinite Mana).
  combat.c `regen_mana` (combat_plr_step, after the stock step, local human only, skipped when Infinite Mana is on):
  +0.5 x global.deltatime a frame (scr_plr_step's own charge rate: `plr_energy += 0.5 * deltatime` while key_charge
  is held, decompiled c_plrstep.c ~2140) up to plr_maxenergy; a drop in plr_energy (spent) starts a 30-frame wait.
  Per-controller state `Regen regen[8]` keyed by instance id (stalest slot reused), once a frame by g_mod_frames.
  `fight_delta()` (combat.c) is now shared with impact.c's playback clock.
- Tests: emu_test [42] - 688/688 on the shipped build ($S/rb251); fuzz_emerald seed 5 (switch flipping) clean.

User sent YouTube comments ("See? Please do their requests"), then: "Follow what the comments say (not the
100 something one though)" -> skip wendyarroyo292's Hakai / "poder al 100" / items request.
- Instant Powers (PedroEmanuel-b7f: "cancel power animations"): Cheats panel bit 11 (an ON bit, default off).
  Native: `g_mod_cheats` / `local_mod_cheat()` in hooks.c (jeff_cheats_set stores mask & MOD_CHEAT_BITS; never the
  Coco word). Stock + Creator (combat.c `instant_powers_step`, after stock_plr_step in combat_plr_step, local human
  only): stock power flow (decompiled: Alarm_3 sets parent.is_attacking + script_execute(combos, combo_next);
  Alarm_2 = scr_alarm2_combo @0x1125e04: chained & combo_next>0 -> next step; combo_next == -1 -> parent
  is_attacking/is_airattacking off; else penalty + -1). scr_plr_step's skill input sets parent.last_action = 3,
  combo_next 100/110, alarm[3] 1. With the switch: last_action 3 + is_attacking + alarm[2] > 1 -> chained 101/111
  (the charge) or -1 unchained (the throw pose) -> alarm[2] = 1, unless a live o_mask_hit (224) of the controller
  has can_follow (o_mask_hit Step destroys followers when obj_parent.is_attacking goes off: rushes / held beams
  play out). Skill objects (o_skill_*) never read is_attacking (GOT scan $S/ip/gotrefs.py). Objects 685..690
  skipped there; each fighter asks `instant_powers(s)` at skill start:
  Jeff: skill1 t=13 -> portals, release (meteor spawns moved into meteors_step keyed by portals_t: pt 5..49, pt%4==1,
  k=((pt+13)/4)%3 - identical timing; spawn while MOVE_SKILL1 or shower_free); skill2 t=9 -> hole, bh_auto detonates
  at bh_t 42 (bh_dir stored); rskill1 t=17 -> wave; rskill2 t=11 -> blast + all 3 rings. `instant_release`.
  Scyther: skill1 t=19 -> bh, end_move; skill2 t=7 -> eye, eye_auto: lance_step fires `lance_fire` at eye_t 16.
  Grey: `instant_start(s, j, t)` (mx_prev sampled); S1 from t 12, end at 20; S2 from t 9, at 10 the timeline is
  detached into bg_on/bg_tl/bg_t/bg_ev/bg_x/bg_y/bg_f (run_events each step before clones_step; no hitstop since
  j->move != tl). Emerald: rail t=RAIL_FIRE-1, at RAIL_FIRE -> fb_* (fixed muzzle) + `rail_beam` / `rail_beam_draw`
  shared with the attached beam; drones -> dr_free / dr_ft (from 6) / dr_dir, `drones_logic(s, b, t, d)` shared with
  drones_step; support_fire waits while dr_free.
- Online cheats (MigueldaCunha: "cheats in the online mod don't work"): fight cheats stay off online (as declined
  before: cheating on real players + rollback desync). ONLINE_SWITCHES 0x4 -> 0x3c: money (3), unlocks (4), XP (5)
  pass online too. Bits 3-5 are read only at 0x3001a00 (save writer), 0x30025b0-0x3002970 (menu draws),
  0x3043460 (shop / Creator item owned), 0x3043800 (adventure title), 0x3044a70 (scr_menu_get_char)
  ($S/ip/cheatbits.py).
- Impact frames (BoristheGOAT24: no camera focus, ~0.5 s shorter): zoom 1 (whole view, cx/cy centre), no push-in or
  zoom-out; dur 14 + 8*power (+10 KO) in 60-fps frames, advanced by global.deltatime (gen_engine VAR `deltatime`;
  1 at 60 fps, 2 at 30; clamped .25..3); FADE_FRAMES 6. `tf` is the LAST Impact field (emu_test reads offsets).
- Cheats panel (ModSettings.java): sections Effects {9,10} / Fight cheats {0,1,11,6,7,8} / Unlocks {2,4,3,5}; grid
  2 per row in landscape. Bits unchanged. classes5.dex rebuilt ($S/jbuild25).
- Tests: emu_test [3c] online mask, [34c] fixed scale + 30 fps duration, [41] Instant Powers (stock/Creator path +
  every added fighter) - 678/678 on the shipped build ($S/rb25c). fuzz_emerald flips the switch (seeds 1-3 clean);
  $S/tools2/fuzz25.py = fuzz.py with human plr_controller 1 + the switch + online flips (seeds 7, 11 clean);
  fuzz_impact seed 3 clean. Grey's axe frees him after 14 frames: the 8-frame swing + its 6-frame hit-stop.
  Preview: replay `emerald_instant` -> $S/deliver/instant_powers_preview.mp4 (labels: $S/ip/label.py).

## v24 (Emerald Bot effects) — BUILT
User: "Add more effects to emerald bot".
- Art: fx `pixel` (4x4, origin 0,2: strokes / sparks / lightning are stretched + rotated from it), `puff` (smoke /
  dust, tinted), `chip` (armour fragment, 4 turning frames), `scorch`, `crack` (floor decals, tinted dark and
  glowing), `ray` (victory rays). mech.LAST_NOZZLE -> k_em_points is now {fist, core, nozzle} x,y (6 values).
- Engine (emerald.c, per bot): `Part part[160]` ring (PT_SPARK streaks + 2 floor bounces, PT_CHIP tumbling +
  bounces, PT_SMOKE, PT_EXHAUST, PT_DUST, PT_PLASMA), `Bolt bolt[12]` (jagged lightning re-jittered every frame,
  drawn as `stroke()`s: glow + core), `Decal decal[10]` (char + a glow that cools as (1-u)^3), `flash` (GUI
  additive rect, x0.72 a step). vfx_step every step (the strike too); decals drawn under the bot, the rest over.
  `screen_angle` (polynomial atan2) for strokes.
- Hooks: `ambient_fx` (landing dust after >6 airborne frames, nozzle exhaust by state, footstep dust on walk 0/4
  and run 0/3, <30% HP smoke + sparks, KO explosion on is_dead's rising edge then smoke 240 frames, charge motes,
  OVERDRIVE crackle). `emerald_hit_landed(hitbox, victim, damage)` from combat_subtract via
  `impact_current_hitbox()/impact_current_victim()` (impact.c's collision bookkeeping): its own landed blows ->
  plasma sparks at the contact (clamped to the victim's body), it being hit -> sparks + chips. Per-move: hammer
  crack, slam scorch + lightning, stomp crack + scorch + chips + flash, dive scorch, charge dust, rail (charge
  lightning, fire flash + breech sparks, far-end sparks/chips, beam motes, cooling steam), drones (exhaust trails,
  EMP lightning incl. one to the opponent, flash), grapple (catch sparks, reel dust, slam crack + flash), OD burst
  (lightning, sparks, scorch, flash), vent smoke, pillar (crater decals, embers, rock, blow flash/chips/sparks,
  smoke after).
- Coolant: blood.c `Drop.fluid` (+ Gush) = 1 when the victim fighter is OBJ_EMERALD_BOT -> `coolant_colour`.
- Tests: emu_test [34r]; fuzz_emerald also fires emerald_hit_landed with random hitboxes/victims/NaN damage.
  Preview: replay `emerald4` (the replay now calls emerald_hit_landed + blood_hit for the partner's hits).

## v23 (Emerald Bot Mk-III) — BUILT
User: "upgrade emerald bot more" (after asking for an impact-frames toggle: it is already the Cheats panel's last
switch, they hadn't seen it).
- Art: `mech.render_overdrive` (palette swap OVERDRIVE J/S/G/E, thrust >= .35, eye/core flared, `emissive_rim` = two
  light rings outside the ink) -> `emerald_od_<anim>.png` for every strip; new strips dash, grab, win, od; new fx claw,
  cable, steam, odring, ember; new sounds overdrive, claw, vent. Manifest: EMO_x = EM_x + EM_ANIM_COUNT (31); OD strips
  share the normal strips' fist/core points.
- Code (`emerald.c`): `body(b, a)` picks the twin while `od`; `state_strips` re-points spr_* on the switch and
  `od_switch` swaps the showing sprite. OVERDRIVE: `shield_double_tap` (rising edges of key_defend within 16 frames),
  CPU when hp < 60% (every 90 frames), MV_OD 30 frames untouchable (burst at 18: two side hitboxes, knock), then
  od_t 600 / od_cool 480; my_dmg x1.3; strips x1.2 speed, act one step sooner; ghosts every 3 frames; embers (BFx
  now has vx/vy). Rail 7 hits / 4 frames / 1.5x beam; drones dr_n 4, 12 bolts / 3 frames; ult `ult_od`: ticks every
  6 (10), side pillars at tx +- 90(1-u) hit while > 30 px off, blow x14, 3 satellites in the GUI.
  Rocket Charge = case 1 while `running()` (is_running or |hspeed| > walkspd + .8): hspeed 8.5 (10 OD) t 5..21, hits
  at 8/13/18. Magnetic Grapple = case 50 while running: claw 11 px/step from the fist (frame 3), proximity catch
  (needs the target's can_gethurt), `hold_fighter` (controller can_move/can_attack off, x/y pinned) reel 8 / lift 14,
  slam = unblockable knock 2.4x. Support fire: ORB_SUPPORT (mask 24 at 0.9 scale - tests tell it apart) every 150 (70
  OD) frames when idle and someone is within 220 px. Victory: `enemies_beaten` (as grey.c) + 40 calm frames -> MV_WIN.
  `end_move` releases whatever a cancelled move holds; `own_ctrl` = the controller even if the link broke (FIX: after
  the refactor a strike ending with a broken link left is_attacking set); destroy clears the controller's is_attacking.
  No libm: `screen_angle` (polynomial atan2) angles the cable.
- Tests: emu_test [34l]-[34q] (OD start/burst/strips/damage/afterimages/duration/cool-down/CPU, charge, grapple incl.
  miss / hit while holding / untouchable target, support fire, victory, OD skills + FULL ARRAY); fuzz_emerald adds
  running starts, shield double taps, and LEFT_ATTACKING. Preview: replay scenario `emerald3`.
- PACKAGING CAUGHT BEFORE SHIPPING: the first v23 APK had none of the `emerald_od_*` strips (rebuild_from_apk only
  globbed bot_/fx_); the emulator's sprite_add always succeeds, so only the APK listing showed it. rebuild_from_apk
  now ships them and FAILS if any file named in gen/emerald_assets.h is missing from the APK; `body()` falls
  back to the normal strip if a twin did not load.

## v22 (Emerald Bot Mk-II "Jade Sentinel") — BUILT
User: "Now overwhelmgly upgrade green bot". Emerald Bot (roster 1011, object 690 `o_emerald_bot`) rebuilt.
- Art (`art/emerald/`, rendered by `art/emerald_bot.py <out>`): `mech.py` = posed rig of polygon plates
  (bevel lighting, ink outline, palettes J/S/G/E, 112x96 frames, feet at 56,88, SC 0.86); `anims.py` = 27
  keyframed strips; `fx.py` = 16 effect strips (rail body/head/hit, burst, arc, hex, drone, spark, shock, emp,
  pillar(+base), sat, reticle, orb, glow); `emerald_sfx.py` = 9 synthesized oggs; `manifest.py <header>` ->
  `gen/emerald_assets.h`: EM_*/EMF_* sprite table, ES_* sound table, and `k_em_points` = each body frame's
  front fist / cannon tip and chest core (the code aims beams / glows with it). `mech.LAST_CORE` feeds it.
- Code: `src/emerald.c` (own events; `zombie.c` is zombies only). Table entries 0xe90..0xe97 = create, step,
  draw, Draw GUI (64), alarm0 face, alarm2, alarm3, destroy -> 51 added callbacks (`g_funcs[+51]`).
  `droidpatch.py`: `EMERALD_EVENTS`; mod objects the input APK already has get their event lists synced
  (codes retargeted in place, missing events appended) - the v19.5 APK had o_emerald_bot on zombie events.
  `rebuild_from_apk.py` ships `emerald_bot_*.png` + `emerald_fx_*.png`, drops the old sheets (strike, idle,
  shock...), stages `emerald_*.ogg` -> pcm (`pcm_audio.EFFECT_PREFIXES` + "emerald_").
- Mechanics: blows land on the strike frame (`act_t`, combo_active); attack strips are driven with
  image_speed 0 and held on the last frame (no wrap); jumps (uppercut hop, Meteor Stomp) set vspeed AFTER
  scr_plr_step so the bot leaves the floor; homing step-in like Jeff's (hspeed += v for 6 steps); orbs work
  like Grey's projectiles (visual, hitbox made where they meet the opponent / the floor = last standing y).
  RAIL: 14-frame strip, fires at 38, 5 hits across to the camera edge (len/64 mask scale), recoil lunge.
  DRONES: flank the target, 6 bolts, EMP at 66. ORBITAL JUDGMENT: shield+skill on a full bar (CPU: skill),
  needs can_attack (a held fighter can't counter-ult); lock 0-44, GUI cutaway 44-104 (stars, planet rim in
  rows, satellite, its shot), white-out, pillar ticks every 8 frames from 108 (8 hits, unblockable), blow at
  172 (12x dmg, knock), pillar stays at the blow point; target held each step until the blow (its
  controller can_move/can_attack false, x pinned); caster can_gethurt false, depth -15000. Releases use the
  remembered controller ids (`tgt_ctrl`, `my_ctrl`) - FUZZ CAUGHT: a caster whose parent link broke mid-strike
  stayed unhurtable; and an attack queued in alarm[3] just before the strike fired mid-way and overwrote it (the
  opponent stayed held): alarm3 is ignored during the strike and ult_start cancels a queued one.
- The blob must not have absolute relocations: no static tables of `&g_VAR_*` (create uses state_strip calls).
- Tests: emu_test [34d]-[34k] (roster, strips, both chains with real alarm timing, crouch/air moves, rail,
  drones, ult incl. CPU / no target / no bar / can't attack / destroyed / link broken, guard, online);
  `tests/fuzz_emerald.py <so> <elf> <ld> <frames> <seed>` (4 bots, ults, hurts, destroy+respawn, NaN values,
  online spells; checks nobody is left held or unhurtable). Preview: `tests/replay.py ... <assets=work dir>
  <out> emerald` (a second Emerald Bot as the sparring partner reacts to the hitboxes).
- Build: `$S/venv/bin/python -I jeff/build/rebuild_from_apk.py $S/v195/v195.apk $S/rb22c jeff/rebuild_metadata
  $S/key classes5.dex=$S/jbuild21/dex/classes.dex` (Java unchanged since v21).

## v21 (impact frames, more blood, Blood / Impact Frames switches) — BUILT
User: "add more blood and a toggle on/off for it in cheats ... add impact frames to ... extremely strong
strikes ... takes a picture of the frame and immediately makes it an impact frame ... toggle button too", then
"the impact frame happens after a full combo".
- Switches: `ModSettings.java` LABELS + "Blood", "Impact Frames" = bits 9 / 10, stored as OFF bits
  (`OFF_BITS`) so old saved masks keep them on. Native: `jeff_cheats_set` keeps bits 0..8 for the Coco word,
  bits 9/10 in `g_fx_off`; `local_fx_enabled(FX_BLOOD_OFF / FX_IMPACT_OFF)` (fight.h) = local + switch on.
  Java built with downloaded android.jar (platform-33), ecj 3.33.0, r8 8.5.35 ($S/atools); the rebuilt dex
  matched the shipped one class-for-class before the change.
- Blood (`blood.c`): 8+64h spray, 4+10h mist, gobs, 1024-drop pool, gushes (N_GUSH) that follow the
  fighter for 8-26 frames after heavy hits, 2-px pools from gobs, stains 260-420 frames.
- Impact (`impact.c` engine side, `impact_art.c` pixels - also built for the host previews):
  combat_collision -> impact_hit_begin/end around scr_collision_hitmask; combat_subtract -> impact_hit_landed.
  Streak per victim (attacker, reeling = is_hurt/is_onair/is_fallen, gap <= 75 frames of g_mod_frames).
  Finisher: hits >= 3 and (can_knock | vforce <= -6 | |hforce| >= 9 | KO), or KO and hits >= 2.
  Host: Draw GUI End (code 0xe8f) on o_control_game / first o_player_control (`fx_frame_host`, blood.c).
  ARMED frame: white flash, application_surface ON (o_init turns it off: F_AppSurfaceIsEnabled saved),
  sounds 162/163 + 13 (KO 464). CAPTURE frame: camera view -> w,h <= 640x360; 3 surfaces + 6 buffers kept;
  calibrate byte order/row order once (red top row); scene = app surface stretched; cutouts = event_perform
  (ev_draw) of each fighter through camera_apply on clear surfaces; compose; buffer_set_surface; app surface
  restored. SHOWING: dur = 18 + 12 power (+14 KO); negative 2 frames, ink A/B every 2, push 1.02-1.07 and a
  dying shake, last 7 frames zoom back to the live spot while fading; "N HITS" / "K.O." captions.
  BUG CAUGHT BY TESTS: zero-initialised RValue handles look like id 0 (a real game buffer) -> g_handles_ready.
- Tests: emu_test 516/516 ([34c] runs the real ARM capture/compose on a 120x60 camera - the emulator is too
  slow at 600x300); `tests/fuzz_impact.py` (switches, online, room changes, lost surfaces) clean;
  `tests/fuzz_zombie.py` and `$S/tools2/fuzz.py` clean. Host previews: `$S/impact/preview.py` (real sprites).

## v20.2 (online select: stale added fighters, card ID field) — BUILT
User screenshot (online select, Ping 286): Coco, Reality Slicer, Green Nature, Solar Coco, Jeff, Black Holing
Scyther, then "Grey" x4. Causes: (1) `global.charord` lasts the session; `charsel_add` puts 1005..1011 in it at
a local select, and online `jeff_charsel_ext` only skipped adding -> stale entries listed online, and online
`jeff_get_char` falls through for 1008/1009/1011 (`!online_mode()` guards) leaving the previous card's data
(Grey). Fix: `charsel_remove_ours()` online (the first ext call runs before the stock Create makes the cards).
(2) o_menu_charsel_control Create (decompiled 0x16e57e0): `card.charsel_char = char_obj` (OBJECT),
`card.charsel_id = charord[i]` (roster ID). `draw_roster_card` read charsel_char -> custom cards (v19.2) and the
v20.1 badge never drew on a phone. Now reads `charsel_id` (gen_engine VARS); badge moved to the top edge,
halign set to left first. emu_test 486/486 (tests now set charsel_id + an object charsel_char).

## v20.1 (chickens online) — BUILT
User: other Coco-mod players use the chickens online and ask why they can't; they only use chickens vs
players with the mod and tell others it doesn't work for them. Done: `ONLINE_SWITCHES` (bit 2, Chicken
Characters) passes online in `jeff_frame` / `jeff_cheats_set`; all other bits stay 0 online and
`local_cheat_enabled` is unchanged. Checked in the Coco blob: bit 2 is read only by the select list
(0x3043e10, 0x30442d4) and the unlocked/owned getters (0x3043584, 0x30450d0, 0x3045620), never in fight
code, so two Coco phones stay in sync. Online, chicken cards (ids 1000-1004) draw a MOD ONLY badge
(`namecards.c`, fitted with string_width/height, draw state restored). Added fighters stay offline-only.
emu_test 483/483.

## v20 (blood, enemy-zombie attacks, online guard) — BUILT
Request: "add blood effects per hit and fix bug where chickens don't appear sometimes nor the other stuff
appear online in local fights also fix the zombies since they don't have the original attacks that the
normal zombies have". Clarified: chickens = character select; other stuff = added fighters; when = online.
- Blood: `src/blood.c`. `combat_subtract` (accepted-hit HP subtraction) calls `blood_hit`; Draw End
  (code 0xe8e) on `o_control_game` and on `o_player_control` (droidpatch PATCH) runs `blood_draw`. The match
  controller draws when it exists, otherwise the first `o_player_control`; one step per frame. Online: none.
  Rooms come back from `GV_Room` as typed refs (VALUE_REF): read `.v32`, never `rv_num` (REAL_RValue_Ex).
- Zombies: `src/zombie.c` ports `o_mob_zombie` / `o_mob_ztoxic` Step_0 (decompiled at 0x186e4ac / 0x187eb48):
  strike sprite 2292/2302 (5 frames, 10 fps, image_speed 1 => 24 steps), bite at image_index 2 =
  o_mask_hit(224) sprite 656 at x+21*face, y-21, can_follow, xx/yy, duration 5, can_knock, vforce -4,
  hforce 8*face, hit_snd 1, hspeed 2*face. Toxic: o_ef_particle(163) spr 483 col 65280 alpha .1 appear .2
  dissapear .05 one step in 3; every 15 steps o_mask_hit spr 659 xscale 3, dmg/6, stuntime 3, duration 2,
  can_follow 0. Groans sn_zomb_1..6 (474-479), snarls sn_zomb_atk1..3 (480-482). Emerald Bot unchanged.
  The zombie sprites are fps-timed: image_speed must be 1 for them (0.23 = quarter speed). New engine vars
  in gen_engine.py: atk atk_hit cd_toxic_dmg audio_voice_cd blend appear dissapear.
- Online: chickens / added fighters stay OUT of online select (cheat switch + opponents without the mod
  crash/desync). Declined again; explained. (Chickens: changed in v20.1, see above.) Added safety net: `online_mode()` is also true while an
  `o_control_online` (36, not persistent) exists.
- Tests: emu_test 475/475; `tests/fuzz_zombie.py` (zombies + blood + online flips) seeds 1-6 clean;
  `$S/tools2/fuzz.py ... jeff grey` clean. Build used:
  `$S/venv/bin/python -I jeff/build/rebuild_from_apk.py $S/v195/v195.apk $S/rb20 jeff/rebuild_metadata $S/key classes5.dex=$S/v195/classes5.dex`
- Still open (user said they'd ask next): Grey / Scyther crashes (friend: Scyther crashes when a BOT uses it).

## v18.1 teleport collision check

The v17 Training footage freezes as Scyther reaches Phase Step in combo B
after Crescent Throw and Spur Vault. Grey freezes in the anticipation frames
of Fatal Glitch, before his first blink. Both are entering the shared
destination check. The mod now reads the width from `GV_RoomWidth` and the
fighter's mask bounds from `Variable_GetBuiltIn_Direct`. It rejects invalid
bounds before calling any numeric conversion on them. The overlap check uses
`collision_rectangle` at the destination and leaves the
live fighter in place until the check succeeds. Blocked blinks keep their
original facing. The tests cover the two Training sequences, solid obstacles,
room boundaries and invalid collision bounds.

## v17 buffered audio

Event Horizon Cleave and Fatal Glitch both reached the custom streaming audio
path near the reported freezes. v17 decodes all 21 custom effects from the
shipped OGGs at build time. The fighters load the mono PCM once, keep the
buffers alive for the game session and use the game's sound bank if a clip
cannot be loaded. The two-voice limit and recorded pitch carry over from v16.

`build/rebuild_from_apk.py` accepts the shipped v16 APK. It stages the PCM
clips automatically, using FFmpeg. Keep the original art metadata generated by
`art/build_art.py` and `art/scyther/build_art.py` in the supplied assets
directory. Use the matching debug keystore described below.

## v16 crash investigation
The user's two crash videos (v15): Scyther vs a custom char, combo A -> freeze ~20 frames after the Event
Horizon Cleave slam; Grey vs a custom char, combo A -> freeze on Fatal Glitch's first frames. Both at a
streamed sound playing at pitch < 1 (cleave: SCS_SLASH/SCS_RIP 0.8 + SCS_SPIN 0.95 alive; Fatal Glitch:
GS_GLITCH 0.9); the same streams at pitch >= 1 never froze. Fix: play_c / play_custom ignore the pitch
(streams at 1.0), at most 2 alive per fighter, Jeff one new stream per frame (README "v16" section).
emu_test.py [32]: voices get unique ids and AudioSoundPitch on a stream voice is recorded -> must be none
(fails on v15, passes on v16). If it still crashes on the phone: replace the streams (e.g. decode the
OGGs to PCM at build time + buffer_load / audio_create_buffer_sound, or the game's own sounds).
**Unicorn is buildable here:** `git clone --depth 1 https://github.com/unicorn-engine/unicorn` (the git
proxy serves public repos), `cmake -G Ninja -DUNICORN_ARCH=aarch64 .. && ninja` (~30 s), copy
build/libunicorn.so* to bindings/python/unicorn/lib/, PYTHONPATH=bindings/python. Then the FULL
emu_test.py runs (v16: 288 checks, all ok, ~4 min).

## v15 BUILT: `WOTU_COCO69_Jeff_Scyther_Grey_v15.apk` (same signing key as v1..v14)
v15 was built from the shipped v14 APK (no Coco parts / uber-apk-signer.jar in that session) with
`build/rebuild_from_apk.py` (elfunpatch.py -> build_native -> elfpatch.py -> apkpack.py). Checks: elfpatch's
own instruction checks pass on the recovered base; outside the blob only the 7 hook branches differ from
v14; generated headers identical to the host-tested build; v1 `jarsigner -verify` ok, v2 re-derived and
verified; stored entries aligned; vs v14 only libyoyo.so, grey_bow.png, grey_firebow.png changed and
grey_firebow_lo.png added. NOT run under Unicorn / on a phone.
**Signing:** with uber-apk-signer's built-in debug key (cert SHA-256 1E:08:A9:03:...:7B:59:53, the same as
the Coco APK and v1..v14, so it installs as an update). That key is public: `src/main/resources/debug.keystore`
in github.com/patrickfav/uber-apk-signer (alias androiddebugkey, store/key password `android`); the session
git proxy serves anonymous clones of public repos. Export to PEM for apkpack.py:
`keytool -importkeystore -srckeystore debug.keystore -srcstorepass android -srcalias androiddebugkey
-destkeystore d.p12 -deststoretype PKCS12 -deststorepass android` then cryptography's pkcs12 loader ->
<keydir>/key.pem + cert.pem; check `python build/apksig.py <old.apk> <new.apk>` says "same signing
certificate". (A first v15 was signed with a new key by mistake; the user got "conflicts with an existing
package"; it was replaced. Never ship with any other key.)
### v15 source notes
User asked (after v14): (1) fix the Grey and Scyther crashes "from your videos", (2) overwhelmingly upgrade the
bow's draw so the character really pulls the string.
- (1) NOT DONE: the crash videos were not in that chat and nothing in this repo describes them; asked the
  user to re-attach them / say which move. Do this first once they arrive.
- (2) DONE, the archer rig (grey.c, just before `ia_step`): `ia_draw_amt` (set, hook, a heavy two-heave draw,
  anchor at the jaw, hold), `ia_rig_pts` (string through the tips -> nock -> arrow of FIXED length, so it
  slides back and its head reaches the grip at full draw), `ia_arm_to` (2-bone IK of the drawing arm onto
  the nock, elbow behind and high), `ia_rig` (Grey; the hold trembles the bow arm, length from the steady
  grip), `ia_hand` (fist + finger pad on the string; fingers fan open on release), `ia_arrow` (shaft +
  fire fletching). The fire bow is two sprites (`firebow` upper, `firebow_lo` lower, origins at the grip)
  rotated +/- IA_FLEX_DEG * flex about the grip -> smooth bend; tips/string use the same rotation
  (`ia_tips`). Bow made shallower (tips 36 px behind the grip, IA_BOW_TX; was 80) so the draw is long.
  On release the limbs spring past straight and ring (`ia_flex`), the string snaps forward.
  World view (t < IA_CUT): the stance bow is drawn stringless (fx bow frames 4-7, `g_bow_bare`) and
  `ia_draw_world_front` draws its string to the hand of the pose actually drawn + the nocked arrow.
  Custom characters get the same string/arrow/flex (screen-space `ia_rig_pts`) and a fist on the string.
- Tests: emu_test.py [22] 61 sprites; the 'draw' record now also carries x, y, ys, rot, col (appended);
  [28c] adds: world string ends on the drawn hand's joint cap (< 0.5 px), the close-up arrow shaft keeps
  one length while drawn (only the push-in zoom). Host: all Grey tests pass incl. [28d] custom chars,
  fuzz 6 x 6000 clean. tests/host: gen_shim forwards o_plr_custom Step/Draw to Python (recorded).

### (previous) v12 BUILT AND SHIPPED: `$S/deliver/WOTU_COCO69_Jeff_Scyther_Grey_v12.apk`
v12 was built in the session with the toolchain (out dir `$S/jout3`, assets `$S/assets6` = assets5 + Grey art
re-rendered by `art/grey/build_art.py`). Same signing certificate, save-recovery fix applied, no warnings.
Unicorn emu_test.py at wrap-up: 266 checks ok, 0 FAIL through [30b] (all MOONFALL / axe / arrow tests passed;
the run was cut short at [30b] by the user's wrap-up). Fuzz grey seed 11 clean, seed 12 clean at frame 1000.
Previews from the real code looked right (axe swing; INFERNO ARROW every phase). Next: finish the last emu
sections ([30b]..end) once, then the open items below (Grey's position while fighting, polish ideas).
(previous note:) v12 = v11 + the bow; source done and tested on the host
v12 adds Grey's **bow stance + INFERNO ARROW** (from a concept video the user sent: an archer draws a giant
fire bow, releases, the arrow streaks across, a yellow flash, a top-down crater, a white flash with a black
spike, a mushroom cloud). The user chose: Grey gets it; a double-tap shield toggles a bow stance; in the
stance shield + skill fires INFERNO ARROW instead of MOONFALL. Original art (not the video's character).
- Code: grey.c `bow_input` (double tap, TAP_WINDOW 16, cooldown 24, only free + grounded), the bow shown in
  the hand when src < 100 and no move weapon (GW_BOW = 5, w -90, mirrored like the axe), `start_special`
  sets `sp_kind` (SPK_ARROW if `bow`), the CPU picks randomly. Section "INFERNO ARROW": `ia_step` (pose from
  the frame alone via `ia_pose`, sounds, the blow at IA_LAND 318: dmg x9, defend 0, knock, vforce -11),
  `ia_draw_world` (fire gathering at the hand; the cloud behind the target afterwards), `ia_draw_gui` ->
  close-up (Grey drawn ~10x by `ia_big` from the real skeleton), flight, flash, top, spike, cloud.
  Timeline: IA_CUT 26, IA_LOOSE 122, IA_FLY 134, IA_FLASH 178, IA_TOP 186, IA_SPIKE 238, IA_CLOUD 248,
  IA_LAND 318, IA_DUR 380. Peak 403 draws, 16 blend switches per frame.
- Art: art/grey/arrow.py (10 sprites, registered into fx.SPRITES after moonfall: GR_ indices shifted, all by
  name). Poses BOW_AIM / BOW_DRAW / BOW_LOOSE in poses.py.
- Tests: emu_test.py [22] 60 sprites, new [28c] (single press no bow, double tap bow, the cinematic: one
  unblockable hit at 316..320, every phase's art drawn, not MOONFALL, 380 frames, toggle back -> MOONFALL).
  Host: all Grey tests pass, fuzz 6 x 6000 frames clean (fuzz now double-taps shield too).
- Ideas if the user wants more: a bow-stance moveset (arrow shots on attack), a hit-confirm close-up of the
  target, a proper cel-shaded rock sprite for the cloud shot (the moon rocks read dark up close).

### v11 (still not built either)
v11 = everything the user asked for after v10, in source:
- MOONFALL fixes: the leftover-debris bug (`start_special` clears `gp[]`), blend switches 26 -> 18 per frame
  (all additive glows of a layer share one block: see the comments in `mf_draw_space`), and it is now
  **500 frames at 60 fps** (MF_HOLD 254, MF_AFTER 354, MF_FLASH 400, MF_LAND 412 = the blow, SPC_DUR 500;
  MF_MOON..MF_HIT untouched, so the Kepler constants are still exact; slow-mo ejecta for MF_SLOWMO 54).
- MOONFALL polish, all 5 handoff ideas: (a) the shock ring follows the textures' ragged melt front
  (`moonfall.front_table()` -> `k_mf_front` in grey_assets.h, `mf_front_lag`); (b) Roche fragments: big
  chunks shed from the Earth-facing side in the last 26 frames, they strike first; (c) orange airglow on the
  melted limb (`mf_draw_airglow`, soft glows, no seg joints); (d) a 14-frame camera hold on the impact
  (MF_KEYS); (e) the ascent streaks lean and bend with a slight camera roll.
- Sub attack 1 = **Glitch Axe** (section 3 recipe): `fx.axe` (64x28, grip (4,14), edge up), weapon id 4
  (`GW_AXE`, decode `>> 2 & 7` in draw_weapon AND trails_push; mirrored with yscale -1 when facing left so
  the edge leads), choreography in moves.py `s1` with `grip2()` (2-hand IK; the target is just out of reach
  so both hands meet at the grip), an extra low-pass key at t11 so the swing goes down-under-up (the short-
  way-round lerp would otherwise swing it backwards over the top), floor-scrape sparks t10-11, hit t13 vf -11
  knock, rising sparks over the opponent, glitch-out t44. Clone Legion's CL_* scripts are kept, unused.
- Tests: emu_test.py [22] 50 sprites, [27] axe (1 hit, vforce <= -10, can_knock, grey_axe drawn),
  [28] windows for 500 frames + hit at 410..416, new [28b] second MOONFALL (no frozen debris) + 500 frames.

### Why no APK yet, and how to build v11
The session that made v11 had no Unicorn, no uber-apk-signer.jar, no original Coco APK and no network.
So it verified with a **host harness** instead (`tests/host/`, see its files' docstrings):
- `compile_check.sh <jeff> <out>` (env V10 = unzipped v10 APK dir, ASSETS = rendered art): the real ARM
  build of the blob, minus elfpatch. Compiles clean, no draw_primitive.
- `build_host.sh` + `grey_test.py`: grey.c compiled for x86-64 with a ctypes shim that forwards every engine
  call to Python stubs ported 1:1 from emu_test.py, then runs emu_test.py's Grey section ([23]..[31]) on it.
  On v10 code it reproduced the v10 emulator result exactly (blend 26, blow at 372, 674 draws), so trust it.
  UBSan in trap mode. `fuzz_grey.py` (6 x 6000 frames clean), `host_replay.py` (moonfall / axe / axeL).
**TODO for v11:** in an env with the parts + signer: `python build/build.py --parts ... --out <dir>
--signer uber-apk-signer.jar`, then the FULL emu_test.py under Unicorn (ARM, all characters), then ship as
`WOTU_COCO69_Jeff_Scyther_Grey_v11.apk`. Expect [28] max draws ~720, blend 18.
Still open (unchanged): section 2 (Grey's position), the optional texture-memory safety net.
Possible next polish: the shock ring's seg joints show as beads (same in v10) - soft glows like the airglow
would fix it; the axe's low pass dips under the floor for ~1 frame (like Glitch Sweep Blade's sword).

### Cheats (asked again, declined again)
The user asked for infinite mana ONLINE because a friend has "infinite everything" online. Declined: no online
cheats of any kind. Asked a third time with v10 ("Restore cheats online"): declined again, offline cheats unchanged. Our builds already turn cheats off online/LAN for both players, so the friend must be on
an old/different build: tell them to install the latest APK. Local/offline cheats are unchanged.

## Custom characters with the bow (v13/v14)
Characters made in the game's Character Creation holding the bow (img_wp == 62) fire INFERNO ARROW with
shield + skill on a full bar (cust_step / cust_draw / cust_draw_gui in grey.c; droidpatch repoints
o_plr_custom's Step/Draw, adds Draw GUI). OFFLINE ONLY (v14): online the game's own move runs.
Why: online is rollback netcode (nonline_save_state / nonline_set_state / nonline_rollback in o_control_online);
each phone simulates from inputs (scr_send_char_data also sends x, y, xscale, hspeed, vspeed) and checksums
(plr_hp, p2_checksum_tick) are compared -> a phone without the mod plays the normal special, mismatches, and
the match drops ("connection lost") for both. To enable online it needs, untested here (needs two phones):
(1) a both-have-the-mod handshake in the match-start data that unmodded phones ignore, and (2) the arrow's
timeline keyed to the netcode's shared tick (o_control_online.tick) instead of our own counter, so rollback /
re-simulation replays it identically on both phones.

## STATUS of the 4 requests in the user's last message

### 1. CRASH FIX — DONE in source, NOT yet built/tested/shipped  ← do this first
Commit `63369bb`. Root cause (strong evidence): the base game makes **0** `draw_primitive`/
`draw_vertex` calls (grep'd the whole binary). Our mod was the only user of that GPU path, and only
the two characters that used it (Grey, Scyther) crash to the launcher mid-move — a native/driver
crash, not a GML error. Replaced all triangle-strip drawing with stretched sprite quads (`seg()` in
grey.c and scyther.c, using GR_SHAPE / the new `scyther_smear` sprite). Both compile; zero primitive
relocations remain.
TODO: `bash $S/tools2/rebuild.sh $S/assets5`, confirm emu tests pass, fuzz a few seeds, eyeball a
`grey`/`combos` replay so the new trails/rings/lightning still look good, then ship as v9.
SECOND safety net (optional, not done): texture memory is large (Scyther ~44MB raw; six 3840x180
cutscene strips at 2.76MB each — see `art/cutscene.py` and `art/scyther/cutscene.py`, 320x180 x12).
Shrinking those would relieve OOM pressure for combined modded-vs-modded fights.

### 2. Fix Grey's position while fighting — NOT started
User says Grey sits at the wrong spot in a fight. Likely the draw origin / feet alignment or the
hitmask offset vs. where he's rendered. Look at `grey.c` `fk()` (forward kinematics, feet at y) and
`spawn_hit` offsets, and `src/hooks.c` put_char for Grey (the `2200,47,14,90,99` stats / mask args).
Compare to how Jeff/Scyther sit. Grey's sprite_index markers are 1px invisible strips; the game
positions him by those — check `spr_mask_stand`/`spr_mask_crouch` (SPR_MASK_STAND/CROUCH) match his
drawn height, else he floats or sinks.

### 3. Sub-attack 1 -> an axe swing that launches the enemy into the air — DONE in source (v11), see START HERE
"Sub attack 1" = skill 1 = combo_next 100 = `GT_S1` (currently Clone Legion: 4 clone events). Recipe:
1. Art (`art/grey/fx.py`): add `def axe(k, n=4)`: a ~64x28 px two-handed glitch axe, handle along +x from
   the grip (origin ~(4, 14)), a crescent head at the far end: dark steel with a bright cyan edge and a few
   magenta glitch pixels that shift per frame (4 frames). Add `'axe': (axe, 4, 4, 14)` to SPRITES (before
   `SPRITES.update(moonfall.SPRITES)`). Render just that PNG into `$S/assets5`
   (`python -c "import sys; sys.path.insert(0,'art/grey'); import fx; ..."` or `build_art.py` (slow: all art)).
2. Weapon id: `moves.py` WEAPONS add `'axe': 4`. In `grey.c draw_weapon` the decode is `(p->flags >> 2) & 3`:
   change to `& 7` and pick `GR_AXE` (scale 1.0) when wk == 4 (GKey.flags is uint8, room for it).
   Two-handed: in the axe poses keep ub/lb close to uf/lf so both hands sit on the handle.
3. Choreography (`moves.py`, replace the s1 block): `s1 = move(TL('S1', 50))`:
   t0 ST -> t5 wind-up (deep crouch, torso twisted back, axe low behind: uf/lf ~ 150-170, w ~ 160, 'out')
   -> t9 hold/coil ('lin', a little lower) -> t13 explosive rising swing through the front ('expo', gh=1,
   w sweeping ~160 -> -60, body rising onto the toes, mx ~ 10) -> t20 follow-through overhead (w ~ -100,
   arched back) -> t34 recover -> t50 ST ('inout', wk back to 'none').
   Events: t2 glitch n=8 + fx 'spawn' (the axe materialises) + snd 'glitch'; t12 snd 'woosh3';
   t13 `s1.hit(13, 22, -22, 64, 1.6, 1.4, 1.6, 2.5, -11.0, 30, knock=1, spr=3, col='glitch', snd=2)`
   (vf -11 = launched high, knock=1 = they fly and fall); t13 fx 'arc' (22, -26, 1.4), fx 'shock' (18, -2),
   fx 'ring', ev 'shake' n=3, snd 'strong2'. Optional: a rising streak of particles above the opponent.
4. Rebuild: the build regenerates `grey_moves.h` from moves.py (via grey_manifest.py). grey.c case 100 already
   starts GT_S1, nothing else to wire.
5. Tests: `tests/emu_test.py` [27] checks Clone Legion's clones: change it to one hit with vf <= -10 and
   knock, and `grey_axe.png` drawn. Rebuild, test, fuzz, replay `grey` to eyeball the swing, ship.

### 4. Ultimate -> MOONFALL (the Moon teleported into the sky, a realistic Earth-Moon collision) - DONE (v10, retimed to 500 frames in v11)
`special_step` / `mf_*` in grey.c, art in `art/grey/moonfall.py` (registered into fx.SPRITES).
- Timeline (frames, v11): MF_RIFT 24, MF_MOON 40, MF_ASC 90, MF_SPACE 114, MF_FALL 176, MF_HIT 240, MF_HOLD 254,
  MF_AFTER 354, MF_FLASH 400, MF_LAND 412 (the blow + `lava_activate`), SPC_DUR 500.
- Physics: Earth radius 1, Moon 0.2725; `mf_moon_c` integrates the Kepler fall BACKWARDS from the contact state
  (MF_N, MF_VR/MF_VT, MF_GM) so contact is exact. Ejecta/debris `GPt gp[]` use the same GM.
- Camera: `MF_KEYS` (log apparent radius, centre x, top y) through a cubic Hermite; perspective projection with
  occlusion (`mf_hidden`). The Moon sprite is pre-lit in a frame rotated by MF_ROT (37.15 deg) so tidal
  stretching is an x-scale without rotating its lighting.
- Lava world: Draw_72 (0xe7e, o_grey event 8/72) + Draw_0 fallback; hides scenery/layers like Scyther's void.
- Preview: `replay.py ... moonfall8` (every 8th frame of the cinematic, world + GUI).

### 5. Cheats online via a secret code — DECLINED, do not build
The user asked for a hidden code that turns the Coco cheats (infinite HP, one-tap KO, immunity...)
on in online matches. That is cheating against real players; it was declined. Cheats stay
local-only (`jeff_frame` in `src/hooks.c` forces the cheat word to 0 when `global.game_gm == 2`).

## Key files
- `src/grey.c` — Grey fighter (poses from skeleton, timelines, effects). `src/scyther.c`, `src/jeff.c`.
- `src/hooks.c` — registration, char-select gating, cheats gating.
- `art/grey/moves.py` — Grey choreography (edit → re-export grey_moves.h). `poses.py`, `skel.py`, `fx.py`.
- `build/elfpatch.py` — patches libyoyo.so (hooks + cheat patches, each verified byte-for-byte first).
- `build/droidpatch.py` — adds the o_jeff/o_scyther/o_grey objects + shader fix.
- `build/dexpatch.py` — the user's save-recovery fix (classes5.dex).
- `tests/emu_test.py` — Unicorn harness; the fuzz + replay tools reuse its setup half.

## Constraints (still in effect)
- Jeff/Scyther/Grey are OFFLINE-ONLY in character select (online play unchanged). Keep it that way.
- Fight cheats: local-only (mana, regen, cooldown, HP / one-tap, immunity, dash & jump, Instant Powers); no
  one-sided online version (asked many times, declined). The unlock switches (chickens, money, unlocks, XP) pass
  online since v25 (menus/shop/save only). Since v25.2 Infinite Mana is also a SHARED online rule: both phones with
  this APK and the switch on agree on it (online_rules.c), then both fighters get it - never one side alone.
- Impossible poo (v26) is offline only: no CPU brain and no damage edge online.
- Same signing key / package / version (installs as an update; checked by the build).
- No model identifiers in commits/code. Don't commit secrets. User email is private.
