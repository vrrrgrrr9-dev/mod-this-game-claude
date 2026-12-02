"""Impossible poo (impossible.c) fuzz under the emulator: several controllers (CPU and local players, random teams)
with their fighters, hitboxes and powers in flight, all their state flags, mana, guard and positions randomised
every frame (NaN and huge numbers included), fighters and controllers deleted and made at random (stale
references), the brain called once or twice a frame for each CPU, hits landing through combat_subtract, the
difficulty button clicked and drawn in random rooms, online / offline and the difficulty number flipping.
Flags invalid memory, runaways, and any frame whose keys break the rules: keys that are not 0/1, left and right
together, a guard pressed together with an attack, a brain acting online or below Impossible poo (the stock keys
must stay), or a hit's damage changed where the edge does not apply.
usage: fuzz_impossible.py <libyoyo.so> <jeff.elf> <engine.ld> <frames> <seed>"""
import sys, random, struct, os, math
SO, ELF, LD, FRAMES, SEED = sys.argv[1:6]
sys.argv = [sys.argv[0], SO, ELF, LD]
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'emu_test.py')).read()
exec(compile(src[:src.index('# ============================== tests')], 'emu_setup', 'exec'), globals())
bad = []
cur = ['']
def on_bad2(u, access, addr, size, value, _):
    bad.append((hex(addr), hex(u.reg_read(UC_ARM64_REG_PC) - BASE), cur[0])); return False
uc.hook_add(UC_HOOK_MEM_INVALID, on_bad2)
def run(va, *args):
    cur[0] = hex(va) if isinstance(va, int) else va
    target = BASE + (J[va] if isinstance(va, str) else va)
    for i, a in enumerate(args): uc.reg_write(UC_ARM64_REG_X0 + i, a)
    uc.reg_write(UC_ARM64_REG_SP, STACK + STACK_SZ - 0x100); uc.reg_write(UC_ARM64_REG_LR, RET_MAGIC)
    uc.reg_write(UC_ARM64_REG_X18, 0)
    try: uc.emu_start(target, RET_MAGIC, count=20_000_000)
    except UcError as e: bad.append(('UcError', str(e), cur[0], hex(uc.reg_read(UC_ARM64_REG_PC) - BASE))); return
    if uc.reg_read(UC_ARM64_REG_PC) != RET_MAGIC: bad.append(('RUNAWAY', cur[0]))
vars_ = alloc(0x40); uc.mem_write(vars_ + 0x14, struct.pack('<i', 0xe41))
run('jeff_initllvm', vars_)
rng = random.Random(int(SEED))

# engine stubs this fuzz needs beyond the shared ones
pfile = {'on': None}
def f_exists(): rv_write(X(0), 1.0 if pfile['on'] is not None else 0.0)
def f_open(): rv_write(X(0), rng.choice([7.0, 7.0, 7.0, -1.0]))
def f_read(): rv_write(X(0), pfile['on'] if pfile['on'] is not None else 0.0)
def f_write(): pfile['on'] = rv_read(X(4) + 16)[1]; rv_write(X(0), None)
for name, fn in (('F_FileExists', f_exists), ('F_FileTextOpenRead', f_open), ('F_FileTextOpenWrite', f_open),
                 ('F_FileTextReadReal', f_read), ('F_FileTextWriteReal', f_write), ('F_FileTextClose', st_noop_ret)):
    HOOKS[BASE + ENG[name]] = fn
HOOKS[BASE + ENG['YYGML_draw_set_font']] = lambda: None
plain_legacy = HOOKS[BASE + ENG['YYGML_CallLegacyFunction']]
def legacy():
    if 'draw_text_colour' in VAR_ID.get(sW(4), '?'):
        a = args_pp(8, X(5))
        if a[2][0] not in ('str', 'num'): bad.append(('TEXT_NOT_A_STRING', a[2]))
        rv_write(X(2), None); ret_x(X(2)); return
    return plain_legacy()
HOOKS[BASE + ENG['YYGML_CallLegacyFunction']] = legacy
plain_inum, plain_ifind = HOOKS[BASE + ENG['F_InstanceNumber']], HOOKS[BASE + ENG['F_InstanceFind']]
def kids(obj): return [i for i in insts.values() if i.obj == 4281] if obj == 428 else None
def inum():
    k = kids(int(args_rv(1, X(4))[0][1]))
    if k is None: return plain_inum()
    rv_write(X(0), len(k))
def ifind():
    a = args_rv(2, X(4)); k = kids(int(a[0][1]))
    if k is None: return plain_ifind()
    n = int(a[1][1]); rv_write(X(0), k[n].id if n < len(k) else -4)
HOOKS[BASE + ENG['F_InstanceNumber']] = inum; HOOKS[BASE + ENG['F_InstanceFind']] = ifind
for spr in (770, 1770): sprites[spr] = 'x'
KEYS = ('key_left', 'key_right', 'key_up', 'key_down', 'key_defend', 'key_charge', 'keyp_action1', 'keyp_action2', 'keyp_special')
stock_keys = {}
def stock_ai():
    c = by_ptr.get(X(0))
    if c:
        ks = {k: float(rng.random() < 0.3) for k in KEYS}
        stock_keys[c.id] = ks
        for k, v in ks.items(): c.set(k, v)
    ret_x(X(2))
HOOKS[BASE + J['stock_ai_veryhard']] = stock_ai
def stock_click():
    d = int(glob.get('custom_difficulty') or 0)
    glob.set('custom_difficulty', float({1: 2, 2: 3, 3: 4, 4: 1}.get(d, 1)))
HOOKS[BASE + J['stock_difficulty_click']] = stock_click
HOOKS[BASE + J['stock_difficulty_draw']] = lambda: None
def stock_subtract():
    a, b = X(0), X(1)
    sub_seen.append(rv_read(b)[1])
    rv_write(a, rv_read(a)[1] - rv_read(b)[1]); ret_x(a)
sub_seen = []
HOOKS[BASE + J['subtract_rvalue']] = stock_subtract

glob.set('game_gm', 1); glob.set('game_freeze', 0); glob.set('custom_difficulty', 4.0); glob.set('deltatime', 1.0)
glob.set('col_buttons', 0x33cc66)
uc.mem_write(BASE + J['poo_state'], struct.pack('<i', 1))
btn = new_inst(4410)
for k, v in dict(x=200, y=100, sprite_index=1770, image_index=0, image_alpha=1.0).items(): btn.set(k, v)
btn.set('txt', ('str', 'Difficulty'))

ctrls = []
def odd():
    return rng.choice([0.0, 1.0, -1.0, 5.0, 1e9, -1e9, float('nan'), float('inf'), 37.5, 100.0])
def make_pair():
    c = new_inst(431); f = new_inst(rng.choice([523, 491, 685, 690]))
    c.set('plr_controller', rng.choice([2, 2, 2, 1, 3, 4])); c.set('plr_team', rng.choice([1, 2, 3]))
    c.set('plr_child', f.id); f.set('parent', c.id); c.set('is_dead', 0)
    ctrls.append(c)
    return c
for _ in range(3): make_pair()
hit_slot, dmg_slot, vic_slot = alloc(16), alloc(16), alloc(16)
hit_args = alloc(16); uc.mem_write(hit_args, struct.pack('<QQ', alloc(16), alloc(16)))
ai_ret = alloc(16)
acted = 0
for frame in range(int(FRAMES)):
    r = rng.random()
    if r < 0.003: glob.set('game_gm', 2)                          # online now and then, back soon
    elif r < 0.03: glob.set('game_gm', 1)
    elif r < 0.033: glob.set('custom_difficulty', float(rng.choice([1, 2, 3])))
    elif r < 0.06: glob.set('custom_difficulty', 4.0)
    elif r < 0.062: uc.mem_write(BASE + J['poo_state'], struct.pack('<i', rng.choice([-1, 0])))
    elif r < 0.09: uc.mem_write(BASE + J['poo_state'], struct.pack('<i', 1))
    elif r < 0.095 and len(ctrls) < 6: make_pair()
    elif r < 0.1 and ctrls:                                       # a controller or a fighter goes away
        c = rng.choice(ctrls)
        f = insts.get(int(c.get('plr_child') or 0)) if isinstance(c.get('plr_child'), float) else None
        victim = c if rng.random() < 0.5 or not f else f
        insts.pop(victim.id, None); by_ptr.pop(victim.ptr, None)
        if victim is c: ctrls.remove(c)
    run('jeff_frame')
    live = [c for c in ctrls if c.id in insts]
    for c in live:                                                # their state, at random
        for k in ('is_onair', 'is_attacking', 'is_hurt', 'is_fallen', 'is_defending', 'is_charging', 'can_move', 'is_dead'):
            c.set(k, float(rng.random() < (0.05 if k == 'is_dead' else 0.3)))
        c.set('plr_energy', odd() if rng.random() < 0.1 else rng.uniform(0, 100)); c.set('plr_maxenergy', 100.0)
        c.set('defend_charge', float(rng.randint(-1, 7)))
        f = insts.get(int(c.get('plr_child'))) if isinstance(c.get('plr_child'), float) else None
        if f:
            f.set('x', rng.choice([1e9, -1e9, 0.0]) if rng.random() < 0.03 else rng.uniform(0, 800)); f.set('y', rng.uniform(150, 260))
            f.set('image_xscale', rng.choice([1, -1, 2, -2, 0]))
            f.set('energy_skill1_cost', rng.choice([0, 30, 50, -5, 1e9])); f.set('energy_skill2_cost', rng.choice([0, 60, 100, 200]))
    for _ in range(rng.choice([0, 0, 1, 2, 3])):                 # hitboxes and powers in flight
        o = rng.choice(live) if live and rng.random() < 0.9 else None
        h = new_inst(rng.choice([224, 224, 4281]))
        h.set('obj_parent', o.id if o else rng.choice([0, -4, 12345]))
        h.set('x', rng.uniform(0, 800)); h.set('y', rng.uniform(150, 260))
        h.set('hspeed', rng.choice([0, 5, -5, 12, -12, 1e9, float('nan')])); h.set('vspeed', rng.choice([0, 3, -3]))
        if rng.random() < 0.7: h.set('can_defend', float(rng.random() < 0.8))
    for h in [i for i in insts.values() if i.obj in (224, 4281)]:
        if rng.random() < 0.3: insts.pop(h.id, None); by_ptr.pop(h.ptr, None)
    state['invalid_blink_bbox'] = rng.random() < 0.05
    online = int(glob.get('game_gm')) == 2
    poo_on = glob.get('custom_difficulty') == 4
    for c in live:
        if c.id not in insts: continue
        for _ in range(rng.choice([1, 1, 1, 2])):
            run(0x111c9f0, c.ptr, c.ptr, ai_ret, 0, 0)
        ks = {k: c.get(k) for k in KEYS}
        if any(v not in (0.0, 1.0) for v in ks.values()): bad.append(('KEY_NOT_0_1', frame, ks))
        if ks['key_left'] and ks['key_right'] and ks != stock_keys.get(c.id): bad.append(('LEFT_AND_RIGHT', frame, ks))   # (the brain's own)
        if ks != stock_keys.get(c.id):
            acted += 1
            if online or not poo_on: bad.append(('BRAIN_WHERE_IT_MUST_NOT', frame, online, poo_on))
            if int(c.get('plr_controller')) != 2: bad.append(('BRAIN_FOR_A_PLAYER', frame))
            if ks['key_defend'] and (ks['keyp_action1'] or ks['keyp_action2'] or ks['keyp_special']):
                bad.append(('GUARD_AND_ATTACK', frame, ks))
    if live and rng.random() < 0.4:                               # a hit lands
        att, vic = rng.choice(live), rng.choice(live)
        hb = new_inst(224); hb.set('obj_parent', att.id)
        vf = insts.get(int(vic.get('plr_child'))) if isinstance(vic.get('plr_child'), float) else None
        run('impact_hit_begin', hb.ptr, (vf or vic).ptr)
        dmg = rng.choice([1, 7, 20, 37.5, 0, -3])
        rv_write(hit_slot, 500.0); rv_write(dmg_slot, dmg); rv_write(vic_slot, vic.id)
        sub_seen.clear()
        run('combat_subtract', hit_slot, dmg_slot, vic_slot, hit_args, 2)
        run('impact_hit_end')
        insts.pop(hb.id, None); by_ptr.pop(hb.ptr, None)
        if sub_seen and (online or not poo_on) and sub_seen[0] != dmg: bad.append(('DAMAGE_CHANGED', frame, dmg, sub_seen))
        if sub_seen and dmg > 0 and not (sub_seen[0] >= 1 and sub_seen[0] <= dmg * 1.35 + 0.5):
            bad.append(('DAMAGE_OUT_OF_RANGE', frame, dmg, sub_seen))
    if rng.random() < 0.01:
        run(0x170403c, btn.ptr, btn.ptr)
    if len(ctrls) < 2: make_pair(); make_pair()
    if rng.random() < 0.1:
        state['test_room'] = rng.choice([2, 13, 36, 5, 0]); calls.clear()
        run(0x170455c, btn.ptr, btn.ptr)
    calls.clear()
    if bad: print('frame', frame, 'PROBLEM:', bad[:5]); break
print('frames', FRAMES, 'CPU frames the brain changed the keys', acted, 'problems', len(bad))
sys.exit(1 if bad else 0)
