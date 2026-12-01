"""Shared Infinite Mana online (online_rules.c) fuzz under the emulator: two simulated phones are not available, so
one phone runs the real code while a scripted other side sends well-formed, malformed, truncated and foreign packets
at random, with ticks jumping forward and back (rollback), switch flips, matches ending mid-talk, and fighters
stepping all along. Flags invalid memory, runaways, and the rule starting without the full exchange (a proposal or
commit from the leader the phone answered, before its start tick).
usage: fuzz_online.py <libyoyo.so> <jeff.elf> <engine.ld> <frames> <seed>"""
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
def call_at2(va, *args):
    cur[0] = hex(va)
    for i, a in enumerate(args): uc.reg_write(UC_ARM64_REG_X0 + i, a)
    uc.reg_write(UC_ARM64_REG_SP, STACK + STACK_SZ - 0x100); uc.reg_write(UC_ARM64_REG_LR, RET_MAGIC); uc.reg_write(UC_ARM64_REG_X18, 0)
    try: uc.emu_start(BASE + va, RET_MAGIC, count=20_000_000)
    except UcError as e: bad.append(('UcError', str(e), hex(va), hex(uc.reg_read(UC_ARM64_REG_PC) - BASE)))
vars_ = alloc(0x40); uc.mem_write(vars_ + 0x14, struct.pack('<i', 0xe41))
call2('jeff_initllvm', vars_)
HOOKS[BASE + J['stock_online_net']] = lambda: None
HOOKS.pop(BASE + ENG['gml_Script_scr_plr_step'], None)   # the patched entry must reach combat_plr_step
HOOKS[BASE + J['stock_plr_step']] = lambda: None
rng = random.Random(int(SEED))
glob.set('game_gm', 2); glob.set('game_freeze', 0)
glob.set('otherplrip', ('str', '10.0.0.2')); glob.set('otherplrport', 6510.0)
ctrls, fighters = [], []
for team, role in ((1, 1), (2, 4)):
    c = new_inst(431)
    for k, v in dict(plr_team=team, plr_controller=role, plr_energy=10.0, plr_maxenergy=100.0, is_dead=0).items(): c.set(k, v)
    f = new_inst(523); f.set('parent', c.id)
    ctrls.append(c); fighters.append(f)
hit_return = alloc(16)
OL = [None]
def new_match():
    if 'peer_T' in globals(): peer_T[0] = 0
    if OL[0]:
        insts.pop(OL[0].id, None); by_ptr.pop(OL[0].ptr, None)
    o = new_inst(36); o.set('socket', 7.0); o.set('tick', float(rng.randint(0, 5000)))
    OL[0] = o
new_match()
seen_T = {}            # what the other side has proposed / committed (the only ways the rule may start)
def deliver(pkt):
    bid = next_pbuf[0]; next_pbuf[0] += 1
    addr = alloc(max(1, len(pkt))); uc.mem_write(addr, pkt); pbufs[bid] = (addr, len(pkt))
    mid = 9000 + bid
    ds_maps[mid] = {'type': rng.choice([3.0, 3.0, 3.0, 1.0, None]), 'buffer': float(bid), 'size': float(len(pkt))}
    OL[0].set('async_load', float(mid))
    call_at2(0x14e0bc4, OL[0].ptr, OL[0].ptr)
mask = [1]
last_phase, last_T, peer_T = [0], [0], [0]
call_at2(0x3055e50, 0, 0, 1)
peer_nonce = [rng.randint(1, 2**31 - 1)]
my_nonce = [0]
started = 0
for f in range(int(FRAMES)):
    o = OL[0]
    r = rng.random()
    if r < 0.0008: new_match()
    elif r < 0.003:
        mask[0] = rng.choice([0, 1, 1, 0x1001]); call_at2(0x3055e50, 0, 0, mask[0])
    elif r < 0.008: glob.set('game_gm', 1)
    elif r < 0.010: glob.set('game_gm', 2)
    o.set('tick', o.get('tick') + 1)                     # the game's tick: one a frame
    udp_sent.clear()
    call2('jeff_frame')
    for pk in udp_sent:
        if len(pk[3]) >= 20 and pk[3][0] == 201:
            my_nonce[0], _, _, last_phase[0], _, last_T[0] = struct.unpack_from('<IIBBHI', pk[3], 4)
    # a well-behaved other phone most of the time (the noise below still interferes)
    if rng.random() < 0.6 and my_nonce[0]:
        now = int(o.get('tick'))
        def say(phase, T):
            pkt = struct.pack('<BBBBIIBBHI', 201, ord('W'), ord('M'), 1, peer_nonce[0], my_nonce[0], 1, phase, 0, T)
            if phase in (1, 2, 3): seen_T[(int(o.id), T)] = True
            deliver(pkt)
        if peer_nonce[0] > my_nonce[0]:                      # we lead: answer our proposal
            say(2 if last_phase[0] in (1, 3) else 0, last_T[0] if last_phase[0] in (1, 3) else 0)
        else:                                                # we follow: propose, then commit
            if not peer_T[0] or now > peer_T[0] + 400: peer_T[0] = now + 300
            say(3 if now >= peer_T[0] - 90 else 1, peer_T[0])
    for _ in range(rng.choice([0, 0, 1, 2])):
        kind = rng.random()
        T = int(o.get('tick')) + rng.choice([0, 50, 130, 300, 400, -20])
        if kind < 0.55:
            phase = rng.choice([0, 1, 2, 3, 7])
            # the other phone's own packets, now and then contradicting themselves (switch off, not seen us)
            seen = my_nonce[0] if rng.random() < 0.97 else rng.randint(0, 2**32 - 1)
            nonce = peer_nonce[0] if rng.random() < 0.995 else rng.randint(0, 2**32 - 1)   # (a stray sender restarts the talk)
            if rng.random() < 0.002: peer_nonce[0] = rng.randint(1, 2**31 - 1)
            flags = 1 if rng.random() < 0.97 else rng.choice([0, 255])
            pkt = struct.pack('<BBBBIIBBHI', 201, ord('W'), ord('M'), 1, nonce, seen, flags, phase, 0, max(0, T) & 0xffffffff)
            if phase in (1, 2, 3): seen_T[(int(o.id), max(0, T))] = True      # (2: our proposal answered)
        elif kind < 0.7: pkt = bytes(rng.randint(0, 255) for _ in range(rng.choice([0, 1, 3, 12, 19, 20, 64])))
        elif kind < 0.85: pkt = bytes([201, ord('W'), ord('M'), 1]) + bytes(rng.randint(0, 255) for _ in range(rng.choice([0, 5, 16, 40])))
        else: pkt = bytes([rng.choice([66, 114, 116, 201])]) + bytes(rng.randint(0, 255) for _ in range(20))
        deliver(pkt)
    tick_now = int(o.get('tick'))
    ticks = [tick_now]
    if rng.random() < 0.15:                              # a rollback: the last few ticks replayed, then this one
        k = rng.randint(1, 8); ticks = list(range(max(0, tick_now - k), tick_now + 1))
    for t in ticks:
        o.set('tick', float(t))
        for fi, c in zip(fighters, ctrls):
            c.set('plr_energy', 10.0)
            call_at2(0x13d1ed4, fi.ptr, fi.ptr, hit_return, 0, 0)
            if c.get('plr_energy') == 100.0:
                started += 1
                if not any(key[0] == int(o.id) and key[1] <= t for key in seen_T):
                    bad.append(('RULE_BEFORE_AN_AGREED_TICK', f, t))
    o.set('tick', float(tick_now))
    calls.clear()
    if bad: print('frame', f, 'PROBLEM:', bad[:5]); break
print('frames', FRAMES, 'rule-active fighter steps', started, 'problems', len(bad))
