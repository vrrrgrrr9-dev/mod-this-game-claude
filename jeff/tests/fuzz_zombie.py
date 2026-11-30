"""Zombie + blood fuzz under the emulator: random strikes (every move), hurts, pauses, room changes,
online flips, the toxic cloud, accepted hits with blood every frame. Flags invalid memory / runaways.
usage: fuzz_zombie.py <libyoyo.so> <jeff.elf> <engine.ld> <frames> <seed>"""
import sys, random, struct
SO, ELF, LD, FRAMES, SEED = sys.argv[1:6]
sys.argv = [sys.argv[0], SO, ELF, LD]
src = open('/home/user/mod-this-game-claude/jeff/tests/emu_test.py').read()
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
rng = random.Random(int(SEED))
glob.set('game_gm', 1); glob.set('game_freeze', 0)
match = new_inst(28); match.set('match_over', 0)
fighters = []
for obj, x, team in ((688, 300, 1), (689, 360, 2), (688, 420, 3), (689, 480, 4)):
    ctrl = new_inst(431)
    for k, v in (('plr_team', team), ('plr_dmg', 40), ('plr_energy', 100), ('plr_maxenergy', 100), ('plr_hp', 1850),
                 ('plr_maxhp', 1850), ('plr_controller', 2), ('can_gethurt', 1)):
        ctrl.set(k, v)
    for k in ('is_hurt', 'is_fallen', 'is_dead', 'is_onair', 'is_attacking'): ctrl.set(k, 0)
    ch = new_inst(obj); ch.set('x', x); ch.set('y', 300); ch.set('image_xscale', 1 if team % 2 else -1)
    call2('zombie_create', ch.ptr, ch.ptr)
    ch.set('parent', ctrl.id); ctrl.set('plr_child', ch.id)
    call2('zombie_face', ch.ptr, ch.ptr)
    fighters.append(dict(ch=ch, ctrl=ctrl))
def stock_subtract():
    a, b = X(0), X(1)
    va, vb = rv_read(a)[1], rv_read(b)[1]
    rv_write(a, (va or 0) - (vb or 0) if isinstance(va, float) and isinstance(vb, float) else 0)
    ret_x(a)
HOOKS[BASE + J['subtract_rvalue']] = stock_subtract
hp_slot, dmg_slot, ref = alloc(16), alloc(16), alloc(16)
hit_args = alloc(16); rv_write(hit_args, 0)
STARTS = [1, 2, 3, 50, 51, 10, 60, 11, 61, 100, 110, 7, 999]
created0 = next_id[0]; hits = 0; bites = 0
for f in range(int(FRAMES)):
    r = rng.random()
    if r < 0.01: glob.set('game_freeze', 1 - glob.get('game_freeze'))
    elif r < 0.015: glob.set('game_gm', 2 if glob.get('game_gm') == 1 else 1)
    elif r < 0.02: state['test_room'] = rng.choice([0, 3, 92])
    elif r < 0.023: match.set('match_over', 1 - match.get('match_over'))
    for F in fighters:
        ch, ctrl = F['ch'], F['ctrl']
        if rng.random() < 0.02: ctrl.set('is_hurt', 1 - ctrl.get('is_hurt'))
        if rng.random() < 0.01: ctrl.set('is_onair', 1 - ctrl.get('is_onair'))
        if rng.random() < 0.005: ctrl.set('plr_hp', rng.choice([0, -5, 1850, 1e30, float('nan')]))
        if rng.random() < 0.003: ctrl.set('plr_dmg', rng.choice([0, -1, 40, 1e300, float('inf')]))
        if rng.random() < 0.002: ch.set('parent', rng.choice([ctrl.id, -4, 0, 99999999]))
        elif ch.get('parent') != ctrl.id and rng.random() < 0.2: ch.set('parent', ctrl.id)
        a2 = ch.arr.get(('alarm', 2), -1)
        if a2 is not None and a2 > 0:
            a2 -= 1; ch.arr[('alarm', 2)] = a2
            if a2 == 0:
                ch.arr[('alarm', 2)] = -1
                if rng.random() < 0.3: ch.set('combo_nextcombo', 1); ch.set('combo_next', rng.choice(STARTS))
                call2('zombie_finish_attack', ch.ptr, ch.ptr)
        if ctrl.get('is_attacking') == 0 and rng.random() < 0.1:
            ch.set('combo_next', rng.choice(STARTS)); call2('zombie_attack', ch.ptr, ch.ptr)
        ch.set('image_index', (ch.get('image_index') or 0) + rng.choice([1/6, 1/6, 1/6, 0.5, 0, 3]))
        before = next_id[0]
        call2('zombie_step', ch.ptr, ch.ptr)
        bites += len([i for k, i in insts.items() if k >= before and i.obj == 224 and i.get('sprite_index') == 656])
        if rng.random() < 0.08:
            victim = rng.choice(fighters)
            rv_write(hp_slot, 1000); rv_write(dmg_slot, rng.choice([1, 6.67, 40, 72, 900, 1e9, -3, float('nan'), 1e300]))
            rv_write(ref, rng.choice([victim['ctrl'].id, victim['ch'].id, 0, -4]))
            call2('combat_subtract', hp_slot, dmg_slot, ref, hit_args, 2); hits += 1
    call2('blood_draw', match.ptr, match.ptr)
    if f % 200 == 0:     # keep the emulated world small: drop old hitboxes / particles
        for k in [k for k, i in insts.items() if k >= created0 and i.obj in (224, 163)]:
            by_ptr.pop(insts[k].ptr, None); del insts[k]
print('frames', FRAMES, 'hits', hits, 'bites', bites, 'problems', len(bad))
for b in bad[:20]: print('  ', b)
sys.exit(1 if bad else 0)
