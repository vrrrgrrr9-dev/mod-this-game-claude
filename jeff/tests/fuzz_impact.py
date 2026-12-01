"""Impact-frame fuzz under the emulator: random hits (knockdowns, KOs, reeling or not, other attackers),
random host frames, the switch and online flipping, room changes, lost surfaces. Checks after every step:
no invalid memory / runaway, surface targets and GPU state balanced, application_surface never left on
while no impact is playing.
usage: fuzz_impact.py <libyoyo.so> <jeff.elf> <engine.ld> <steps> <seed>"""
import sys, random, struct
SO, ELF, LD, STEPS, SEED = sys.argv[1:6]
sys.argv = [sys.argv[0], SO, ELF, LD]
src = open('/home/user/mod-this-game-claude/jeff/tests/emu_test.py').read()
exec(compile(src[:src.index('# ============================== tests')], 'emu_setup', 'exec'), globals())
bad = []
def on_bad2(u, access, addr, size, value, _):
    bad.append(('mem', hex(addr), hex(u.reg_read(UC_ARM64_REG_PC) - BASE), cur[0])); return False
uc.hook_add(UC_HOOK_MEM_INVALID, on_bad2)
cur = ['']
def call2(fn, *args):
    cur[0] = fn
    for i, a in enumerate(args): uc.reg_write(UC_ARM64_REG_X0 + i, a)
    uc.reg_write(UC_ARM64_REG_SP, STACK + STACK_SZ - 0x100); uc.reg_write(UC_ARM64_REG_LR, RET_MAGIC); uc.reg_write(UC_ARM64_REG_X18, 0)
    try: uc.emu_start(BASE + J[fn], RET_MAGIC, count=20_000_000)
    except UcError as e: bad.append(('UcError', str(e), fn)); return
    if uc.reg_read(UC_ARM64_REG_PC) != RET_MAGIC: bad.append(('RUNAWAY', fn))
def stock_subtract():
    a, b = X(0), X(1); va, vb = rv_read(a)[1], rv_read(b)[1]
    rv_write(a, (va or 0) - (vb or 0) if isinstance(va, float) and isinstance(vb, float) else 0); ret_x(a)
HOOKS[BASE + J['subtract_rvalue']] = stock_subtract
def cheats(mask):
    uc.reg_write(UC_ARM64_REG_X2, mask); call2('jeff_cheats_set', 0, 0, mask)
rng = random.Random(int(SEED))
state['cam'] = (260.0, 196.0, 120.0, 60.0)
glob.set('game_gm', 1.0); glob.set('game_freeze', 0)
match = new_inst(28); match.set('match_over', 0)
ctrls, bodies = [], []
for k, (x, team) in enumerate(((300, 1), (340, 2), (320, 3))):
    c = new_inst(431); b = new_inst(491 if k == 0 else 523)
    for var, v in dict(plr_hp=900, plr_maxhp=900, plr_team=team, plr_controller=2, plr_dmg=40).items(): c.set(var, v)
    for var in ('is_hurt', 'is_onair', 'is_fallen', 'is_dead'): c.set(var, 0)
    b.set('x', x); b.set('y', 250); b.set('parent', c.id); c.set('plr_child', b.id)
    ctrls.append(c); bodies.append(b)
hp_slot, dmg_slot, ref, hit_args = alloc(16), alloc(16), alloc(16), alloc(16)
rv_write(hit_args, 0)
IMP = BASE + J['g_imp']
played = 0; maxstate = 0
for step in range(int(STEPS)):
    r = rng.random()
    if r < 0.5:                                               # a hit
        a, v = rng.sample(range(3), 2)
        hb = new_inst(224)
        hb.set('obj_parent', ctrls[a].id if rng.random() > 0.03 else 0)
        hb.set('can_knock', 1 if rng.random() < 0.35 else 0)
        hb.set('vforce', rng.choice([-1, -4, -7])); hb.set('hforce', rng.choice([3, 5, 10, -10]))
        hb.set('hit_color', rng.choice([0xffffff, 0x2828dc, 0xff8020, 0, -5, 1e9]))
        hb.set('x', rng.choice([bodies[v].get('x') - 4, 1e30, float('nan')])); hb.set('y', 222)
        ctrls[v].set('is_hurt', 1 if rng.random() < 0.75 else 0)
        call2('impact_hit_begin', hb.ptr, bodies[v].ptr)
        hp = rng.choice([900, 60, 30, 0, -5])
        rv_write(hp_slot, hp); rv_write(dmg_slot, rng.choice([40, 80, 900, 0, -3])); rv_write(ref, ctrls[v].id)
        call2('combat_subtract', hp_slot, dmg_slot, ref, hit_args, 2)
        call2('impact_hit_end')
        del insts[hb.id]; by_ptr.pop(hb.ptr, None)
    elif r < 0.85:
        call2('impact_gui', match.ptr, match.ptr)
    elif r < 0.88:
        cheats(rng.choice([0, 0x400, 0x200, 0x600]))
    elif r < 0.90:
        glob.set('game_gm', 2.0 if glob.get('game_gm') == 1.0 else 1.0)
    elif r < 0.92:
        state['test_room'] = rng.choice([0, 0, 3])
    elif r < 0.93:
        for sid in list(surfaces):                            # the GPU dropped our surfaces
            if sid != app_surf['id']: surfaces.pop(sid)
    for _ in range(rng.choice([1, 1, 3, 20])): call2('jeff_frame')
    st = struct.unpack('<i', uc.mem_read(IMP, 4))[0]
    maxstate = max(maxstate, st)
    if st == 3: played += 1
    if surf_stack: bad.append(('target stack', step, list(surf_stack))); surf_stack.clear()
    if gpu_depth[0]: bad.append(('gpu depth', step, gpu_depth[0])); gpu_depth[0] = 0
    if st == 0 and app_surf['enabled']: bad.append(('application_surface left on', step)); app_surf['enabled'] = False
    if any(c[0].startswith('BAD') for c in calls): bad.append(('bad call', step, [c for c in calls if c[0].startswith('BAD')][:3]))
    calls.clear()
print('steps', STEPS, 'frames shown', played, 'max state', maxstate, 'problems', len(bad))
for b in bad[:15]: print('  ', b)
sys.exit(1 if bad else 0)
