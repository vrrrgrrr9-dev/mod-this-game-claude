"""Emerald Bot Mk-III fuzz under the emulator: four bots (two teams, CPU and human) throwing every move (running
ones too), both skills (Instant Powers on and off: the beam and drones left to go on alone), OVERDRIVE (shield double taps) and ORBITAL JUDGMENT at random, with hurts, knockdowns, air flips, broken controller links, bad damage values,
online flips, room changes, destroy + re-create mid-move, and accepted hits (blood, impact frames) every frame.
Flags invalid memory, runaways, invalid sprite draws, a blend mode left additive, an opponent left held,
anyone left unhurtable or stuck mid-attack.
usage: fuzz_emerald.py <libyoyo.so> <jeff.elf> <engine.ld> <frames> <seed>"""
import sys, random, struct, os
SO, ELF, LD, FRAMES, SEED = sys.argv[1:6]
sys.argv = [sys.argv[0], SO, ELF, LD]
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'emu_test.py')).read()
exec(compile(src[:src.index('# ============================== tests')], 'emu_setup', 'exec'), globals())
bad = []
def on_bad2(u, access, addr, size, value, _):
    bad.append((hex(addr), hex(u.reg_read(UC_ARM64_REG_PC) - BASE), cur[0])); return False
uc.hook_add(UC_HOOK_MEM_INVALID, on_bad2)
cur = ['']
def call2(fn, *args):
    cur[0] = fn
    for i, a in enumerate(args): uc.reg_write(UC_ARM64_REG_X0 + i, a)
    uc.reg_write(UC_ARM64_REG_SP, STACK + STACK_SZ - 0x100); uc.reg_write(UC_ARM64_REG_LR, RET_MAGIC); uc.reg_write(UC_ARM64_REG_X18, 0)
    try: uc.emu_start(BASE + J[fn], RET_MAGIC, count=20_000_000)
    except UcError as e: bad.append(('UcError', str(e), fn, hex(uc.reg_read(UC_ARM64_REG_PC) - BASE))); return
    if uc.reg_read(UC_ARM64_REG_PC) != RET_MAGIC: bad.append(('RUNAWAY', fn))
    return X(0)
vars_ = alloc(0x40); uc.mem_write(vars_ + 0x14, struct.pack('<i', 0xe41))
call2('jeff_initllvm', vars_)
rng = random.Random(int(SEED)); online_t = [0]
glob.set('game_gm', 1); glob.set('game_freeze', 0)
call2('jeff_cheats_set', 0, 0, 0x800 if int(SEED) % 2 else 0)   # Instant Powers on in odd seeds (and flipped below)
match = new_inst(28); match.set('match_over', 0)
state['cam'] = (100.0, 50.0, 600.0, 300.0)
FLOOR = 300.0
fighters = []
def spawn(F):
    ch = new_inst(690); ch.set('x', F['x0']); ch.set('y', FLOOR); ch.set('image_xscale', F['face']); ch.set('depth', -10)
    call2('emerald_create', ch.ptr, ch.ptr)
    ch.set('parent', F['ctrl'].id); F['ctrl'].set('plr_child', ch.id); ch.set('leavecombo_penaltytime', 8)
    call2('emerald_face', ch.ptr, ch.ptr)
    F['ch'] = ch
for x, team, cpu in ((250, 1, 2), (330, 2, 1), (410, 1, 1), (490, 2, 2)):
    ctrl = new_inst(431)
    for k, v in (('plr_team', team), ('plr_dmg', 64), ('plr_energy', 100), ('plr_maxenergy', 100), ('plr_hp', 3400),
                 ('plr_maxhp', 3400), ('plr_controller', cpu), ('can_gethurt', 1), ('can_move', 1), ('can_attack', 1)):
        ctrl.set(k, v)
    for k in ('is_hurt', 'is_fallen', 'is_dead', 'is_onair', 'is_attacking', 'is_airattacking', 'is_defending',
              'key_defend', 'keyp_special'):
        ctrl.set(k, 0)
    F = dict(ctrl=ctrl, x0=x, face=1 if team == 1 else -1)
    spawn(F); fighters.append(F)
def stock_subtract():
    a, b = X(0), X(1)
    va, vb = rv_read(a)[1], rv_read(b)[1]
    rv_write(a, (va or 0) - (vb or 0) if isinstance(va, float) and isinstance(vb, float) else 0)
    ret_x(a)
HOOKS[BASE + J['subtract_rvalue']] = stock_subtract
hp_slot, dmg_slot, ref = alloc(16), alloc(16), alloc(16)
hit_args = alloc(16); rv_write(hit_args, 0)
STARTS = [1, 2, 3, 4, 50, 51, 52, 53, 10, 60, 11, 61, 100, 110, 7, 999, -1, 0]
created0 = next_id[0]; ults = 0; blows = 0; holds = 0
def motion(ch, ctrl):
    x, y = ch.get('x'), ch.get('y')
    hs, vs = ch.get('hspeed') or 0, ch.get('vspeed') or 0
    if not all(isinstance(v, (int, float)) and v == v and abs(v) < 1e6 for v in (x, y, hs, vs)):
        bad.append(('NONFINITE_MOTION', x, y, hs, vs)); x, y, hs, vs = 300.0, FLOOR, 0.0, 0.0
    x += hs; y += vs
    if y < FLOOR: ctrl.set('is_onair', 1); vs += 0.45
    else: y = FLOOR; vs = 0; hs = 0; ctrl.set('is_onair', 0)
    ch.set('x', x); ch.set('y', y); ch.set('hspeed', hs); ch.set('vspeed', vs)
for f in range(int(FRAMES)):
    r = rng.random()
    if r < 0.003: online_t[0] = rng.randint(10, 60)                         # a short online spell
    online_t[0] -= 1
    glob.set('game_gm', 2 if online_t[0] > 0 else 1)
    if r < 0.003: pass
    elif r < 0.008: state['test_room'] = rng.choice([0, 3, 92])
    elif r < 0.010: match.set('match_over', 1 - match.get('match_over'))
    elif r < 0.012: call2('jeff_frame')
    elif r < 0.014: call2('jeff_cheats_set', 0, 0, rng.choice([0, 0x800, 0x801, 0x1000, 0x1800]))   # Instant Powers / Mana Regen flipped
    for F in fighters:
        ch, ctrl = F['ch'], F['ctrl']
        if rng.random() < 0.008:                                            # hit: a short stun
            F['hurt_t'] = rng.randint(4, 30)
            if rng.random() < 0.5:                                          # (the game's hurt cancels the attack)
                ctrl.set('is_attacking', 0); ch.arr[('alarm', 2)] = -1
        if rng.random() < 0.002: F['fall_t'] = rng.randint(20, 70)             # knocked down for a while
        F['hurt_t'] = F.get('hurt_t', 0) - 1; F['fall_t'] = F.get('fall_t', 0) - 1
        ctrl.set('is_hurt', 1 if F['hurt_t'] > 0 else 0); ctrl.set('is_fallen', 1 if F['fall_t'] > 0 else 0)
        if rng.random() < 0.01: ch.set('vspeed', -rng.uniform(3, 8))          # a jump / a launch
        if rng.random() < 0.004: ctrl.set('plr_dmg', rng.choice([0, -1, 64, 1e300, float('inf'), float('nan')]))
        elif rng.random() < 0.05: ctrl.set('plr_dmg', 64)
        if rng.random() < 0.003: ch.set('parent', rng.choice([ctrl.id, -4, 0, 99999999]))
        elif ch.get('parent') != ctrl.id and rng.random() < 0.2: ch.set('parent', ctrl.id)
        if rng.random() < 0.002:                                            # destroyed (and back) at any moment
            call2('emerald_destroy', ch.ptr, ch.ptr)
            by_ptr.pop(ch.ptr, None); insts.pop(ch.id, None)
            spawn(F); ch = F['ch']
        ctrl.set('is_defending', 1 if rng.random() < 0.1 else 0)
        if rng.random() < 0.04:                                             # ORBITAL JUDGMENT (or a plain skill)
            ctrl.set('plr_energy', rng.choice([100, 100, 60, 1e30, float('nan')]))
            ctrl.set('keyp_special', 1); ctrl.set('key_defend', 1 if rng.random() < 0.7 else 0)
        a2 = ch.arr.get(('alarm', 2), -1)
        if isinstance(a2, float) and a2 > 0:
            a2 -= 1; ch.arr[('alarm', 2)] = a2
            if a2 == 0:
                ch.arr[('alarm', 2)] = -1
                if rng.random() < 0.6: ch.set('combo_nextcombo', 1)
                call2('emerald_alarm2', ch.ptr, ch.ptr)
        if rng.random() < 0.01:                                             # a shield double tap (OVERDRIVE)
            F['taps'] = [1, 0, 1, 0]
        if F.get('taps'): ctrl.set('key_defend', F['taps'].pop(0))
        if ctrl.get('is_attacking') == 0 and rng.random() < 0.05:
            if rng.random() < 0.35: ch.set('hspeed', rng.choice([-7.0, 7.0]))   # running: Rocket Charge / Grapple
            ch.set('combo_next', rng.choice(STARTS)); call2('emerald_alarm3', ch.ptr, ch.ptr)
        before = next_id[0]
        call2('emerald_step', ch.ptr, ch.ptr)
        if ctrl.get('can_gethurt') == 0: ults += 1
        if ctrl.get('can_move') == 0: holds += 1
        ctrl.set('keyp_special', 0)
        if not F.get('taps'): ctrl.set('key_defend', 0)
        blows += len([i for k, i in insts.items() if k >= before and i.obj == 224 and i.get('can_knock') == 1])
        motion(ch, ctrl)
        calls.clear()
        call2('emerald_draw', ch.ptr, ch.ptr)
        call2('emerald_gui', ch.ptr, ch.ptr)
        if any(c[0] == 'BAD_SPRITE_DRAW' for c in calls): bad.append(('BAD_SPRITE_DRAW', f))
        if state['blend'] != 0: bad.append(('BLEND_LEFT_ADDITIVE', f)); state['blend'] = 0
        if rng.random() < 0.06:                                             # an accepted hit's effects
            hb = new_inst(224); hb.set('x', ch.get('x') + rng.uniform(-60, 60)); hb.set('y', 300 - rng.uniform(0, 80))
            hb.set('obj_parent', rng.choice(fighters)['ctrl'].id if rng.random() < 0.9 else -4)
            victim = rng.choice(fighters)['ch']
            uc.reg_write(UC_ARM64_REG_S0, struct.unpack('<I', struct.pack('<f', rng.choice([1.0, 64.0, 900.0, 1e30, float('nan'), -5.0])))[0])
            call2('emerald_hit_landed', hb.ptr if rng.random() < 0.95 else 0, victim.ptr)
        if rng.random() < 0.08:
            victim = rng.choice(fighters)
            rv_write(hp_slot, 1000); rv_write(dmg_slot, rng.choice([1, 40, 72, 900, 1e9, -3, float('nan')]))
            rv_write(ref, rng.choice([victim['ctrl'].id, victim['ch'].id, 0, -4]))
            call2('combat_subtract', hp_slot, dmg_slot, ref, hit_args, 2)
    call2('blood_draw', match.ptr, match.ptr)
    call2('impact_gui', match.ptr, match.ptr)
    if f % 200 == 0:     # keep the emulated world small: drop old hitboxes
        for k in [k for k, i in insts.items() if k >= created0 and i.obj in (224, 163)]:
            by_ptr.pop(insts[k].ptr, None); del insts[k]
# the end: nobody may be left held by a strike that is over
for _ in range(260):
    for F in fighters:
        F['ctrl'].set('is_hurt', 0); F['ctrl'].set('is_fallen', 0)
        if F['ch'].get('parent') != F['ctrl'].id: F['ch'].set('parent', F['ctrl'].id)
        a2 = F['ch'].arr.get(('alarm', 2), -1)
        if isinstance(a2, float) and a2 > 0:
            a2 -= 1; F['ch'].arr[('alarm', 2)] = a2
            if a2 == 0: F['ch'].arr[('alarm', 2)] = -1; call2('emerald_alarm2', F['ch'].ptr, F['ch'].ptr)
        call2('emerald_step', F['ch'].ptr, F['ch'].ptr)
        motion(F['ch'], F['ctrl'])
held = [(F['ctrl'].id, 'can_move' if F['ctrl'].get('can_move') == 0 else 'can_gethurt') for F in fighters
        if F['ctrl'].get('can_move') == 0 or F['ctrl'].get('can_gethurt') == 0]
if held: bad.append(('LEFT_HELD_OR_UNHURTABLE', held))
stuck = [F['ctrl'].id for F in fighters if F['ctrl'].get('is_attacking') == 1]
if stuck: bad.append(('LEFT_ATTACKING', stuck))
print('frames', FRAMES, 'untouchable frames', ults, 'held frames', holds, 'knockdown hitboxes', blows, 'problems', len(bad))
for b in bad[:20]: print('  ', b)
sys.exit(1 if bad else 0)
