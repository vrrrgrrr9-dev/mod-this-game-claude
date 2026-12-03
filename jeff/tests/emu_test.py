"""Run the mod's native code (from the patched libyoyo.so) under Unicorn with a mocked engine.

usage: python emu_test.py <patched libyoyo.so> <jeff.elf> <engine.ld>

The engine stubs keep a small model of instances, variables, sprites and layers. The tests
run the original object, sprite and instance ID getters to preserve their return types.
The tests drive: function-table registration, the
character-menu hook, the select-list hook (offline + online), then Jeff (Create, both combos, both
skills, Bone Breaker) and Black Holing Scyther (Create, both combo chains tick by tick with real
alarm timing, crouch/air attacks, Event Horizon, Void Lance, SINGULARITY + the void stage).
This can't prove the game will accept everything (that needs a phone), but it catches crashes,
wrong arguments and logic slips in the native code.
"""
import math, re, struct, subprocess, sys
from unicorn import Uc, UcError, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_INVALID
from unicorn.arm64_const import *

SO, ELF, LD = sys.argv[1:4]
import os
GEN_DIR = os.path.dirname(os.path.abspath(ELF))
BASE = 0x10000000                       # load bias (non-zero so NULL derefs fault)
HEAP = 0x80000000; HEAP_SZ = 0x4000000
STACK = 0x90000000; STACK_SZ = 0x200000
STUBS = 0xA0000000                      # fake vtable targets
RET_MAGIC = 0xB0000000

so = open(SO, 'rb').read()
uc = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
# enable FP/SIMD
uc.reg_write(UC_ARM64_REG_CPACR_EL1, 0x300000)

# ---- map PT_LOAD segments -------------------------------------------------------------------
phoff, = struct.unpack_from('<Q', so, 0x20); phnum, = struct.unpack_from('<H', so, 0x38)
for i in range(phnum):
    t, fl, off, va, pa, fsz, msz, al = struct.unpack_from('<IIQQQQQQ', so, phoff + 56 * i)
    if t != 1:
        continue
    start = (BASE + va) & ~0xfff; end = (BASE + va + msz + 0xfff) & ~0xfff
    try:
        uc.mem_map(start, end - start)
    except UcError:
        # overlapping page with previous segment: map the remainder
        for p in range(start, end, 0x1000):
            try: uc.mem_map(p, 0x1000)
            except UcError: pass
    uc.mem_write(BASE + va, so[off:off + fsz])
uc.mem_map(HEAP, HEAP_SZ); uc.mem_map(STACK, STACK_SZ); uc.mem_map(STUBS, 0x10000); uc.mem_map(RET_MAGIC, 0x1000)

# ---- symbols ------------------------------------------------------------------------------
ENG = {}
for l in open(LD):
    m = re.match(r'(\w+) = (0x[0-9a-f]+);', l)
    if m: ENG[m.group(1)] = int(m.group(2), 16)
ENG.update(mod_initllvm_hook=0x3000000, mod_get_char_hook=0x3044a70, mod_charsel_ext=0x3043880)
J = {p[2]: int(p[0], 16) for p in (l.split() for l in subprocess.run(['nm', ELF], capture_output=True, text=True).stdout.splitlines()) if len(p) == 3}

heap_ptr = HEAP
def alloc(n):
    global heap_ptr
    a = heap_ptr; heap_ptr += (n + 15) & ~15
    uc.mem_write(a, b'\0' * n); return a
def rd(a, n): return bytes(uc.mem_read(a, n))
def u64(a): return struct.unpack('<Q', rd(a, 8))[0]
def cstr(a):
    b = b''
    while True:
        c = rd(a, 1)
        if c == b'\0': return b.decode()
        b += c; a += 1

# ---- variable ids -------------------------------------------------------------------------
VAR_ID = {}
for name, addr in ENG.items():
    if name.startswith('g_VAR_') or name.startswith('g_FUNC_'):
        vid = 100000 + len(VAR_ID)
        VAR_ID[vid] = name[6:] if name.startswith('g_VAR_') else name
        uc.mem_write(BASE + addr + 8, struct.pack('<i', vid))
NAME_ID = {v: k for k, v in VAR_ID.items()}

# ---- RValues & instance model -------------------------------------------------------------
REAL, STRING, ARRAY, UNDEF, OBJECT, BOOL = 0, 1, 2, 5, 6, 13
strings = {}                      # addr -> python str
def rv_read(a):
    v, fl, k = struct.unpack('<QII', rd(a, 16)); k &= 0xffffff
    if k in (REAL, BOOL): return ('num', struct.unpack('<d', struct.pack('<Q', v))[0])
    if k == STRING: return ('str', strings.get(v, '?'))
    if k == OBJECT: return ('inst', v)
    if k == ARRAY: return ('array', v)
    if k == UNDEF: return ('undef', None)
    return ('kind%d' % k, v)
def rv_write(a, val):
    if isinstance(val, tuple) and val[0] == 'str':
        s = alloc(len(val[1]) + 1); uc.mem_write(s, val[1].encode() + b'\0'); strings[s] = val[1]
        uc.mem_write(a, struct.pack('<QII', s, 0, STRING)); return
    if isinstance(val, tuple) and val[0] == 'array':
        uc.mem_write(a, struct.pack('<QII', val[1], 0, ARRAY)); return
    if val is None:
        uc.mem_write(a, struct.pack('<QII', 0, 0, UNDEF)); return
    uc.mem_write(a, struct.pack('<dII', float(val), 0, REAL))

class Inst:
    def __init__(self, obj, iid):
        self.obj, self.id = obj, iid
        self.ptr = alloc(0xc0)
        uc.mem_write(self.ptr, struct.pack('<Q', VTABLE))
        uc.mem_write(self.ptr + 0xb4, struct.pack('<iii', iid, obj, -1))
        self.slots = {}           # var name -> slot addr (for vtable refs)
        self.arr = {}             # (var, idx) -> value
    def slot(self, var):
        if var not in self.slots:
            a = alloc(16); rv_write(a, None); self.slots[var] = a
        return self.slots[var]
    def get(self, var, idx=None):
        if idx is not None and idx != -0x80000000:
            return self.arr.get((var, idx), 0.0)
        t, v = rv_read(self.slot(var))
        return v
    def set(self, var, val, idx=None):
        if idx is not None and idx != -0x80000000:
            self.arr[(var, idx)] = val; return
        if var == 'sprite_index':
            uc.mem_write(self.ptr + 0xbc, struct.pack('<i', int(val)))
        rv_write(self.slot(var), val)

insts = {}; by_ptr = {}
next_id = [100001]
CHARACTER_OBJS = {420, 491, 523, 685, 686, 687, 688, 689, 690}
def new_inst(obj):
    i = Inst(obj, next_id[0]); next_id[0] += 1
    insts[i.id] = i; by_ptr[i.ptr] = i
    i.set('object_index', obj); i.set('id', i.id); i.set('x', 0); i.set('y', 0); i.set('depth', 0); i.set('image_xscale', 1)
    return i

# vtable: [2] read ref, [3] write ref -> stubs
VTABLE = alloc(8 * 8)
for k, addr in enumerate(range(8)):
    uc.mem_write(VTABLE + 8 * k, struct.pack('<Q', STUBS + 0x100 * k))
glob = None

def resolve(rv_addr):
    t, v = rv_read(rv_addr)
    if t == 'inst': return by_ptr.get(v)
    if t == 'kind15' and v & 0xffffffff00000000 == INSTANCE_REF:
        return insts.get(v & 0xffffffff)
    if t == 'num':
        if v >= 100000: return insts.get(int(v))
        lst = [i for i in insts.values() if i.obj == int(v)]
        return lst[0] if lst else None
    return None

# ---- stubs --------------------------------------------------------------------------------
calls = []
def X(n): return uc.reg_read(UC_ARM64_REG_X0 + n) if n < 29 else None
def W(n): return X(n) & 0xffffffff
def sW(n): v = W(n); return v - (1 << 32) if v & 0x80000000 else v
def S(n): return struct.unpack('<f', struct.pack('<I', uc.reg_read(UC_ARM64_REG_Q0 + n) & 0xffffffff))[0]
def D(n): return struct.unpack('<d', struct.pack('<Q', uc.reg_read(UC_ARM64_REG_Q0 + n) & 0xffffffffffffffff))[0]
def ret_x(v): uc.reg_write(UC_ARM64_REG_X0, v & 0xffffffffffffffff)
def ret_d(v): uc.reg_write(UC_ARM64_REG_Q0, struct.unpack('<Q', struct.pack('<d', v))[0])
def args_rv(argc, ptr):
    return [rv_read(ptr + 16 * i) for i in range(argc)]
def args_pp(argc, ptr):
    return [rv_read(u64(ptr + 8 * i)) for i in range(argc)]

sprites = {}; next_spr = [3000]; sounds = {}; next_snd = [900]
state = dict(blend=0, func_table=None)
blink_queries, legacy_placement = [], []

def st_vref(_k):
    def f():
        inst = by_ptr.get(X(0)) or (glob if X(0) == glob.ptr else None)
        var = VAR_ID.get(sW(1), str(sW(1)))
        ret_x(inst.slot(var))
    return f
def st_getvalue():
    inst = resolve(X(0)); var = VAR_ID[sW(1)]; idx = sW(2)
    assert var != 'room_width', 'room_width was read through the generic instance accessor'
    if inst is None:
        rv_write(X(3), None); calls.append(('get_missing', var)); return
    v = inst.get(var, idx)
    if isinstance(v, str): rv_write(X(3), ('str', v))
    else: rv_write(X(3), v)
def st_setvalue(direct=False):
    def f():
        inst = by_ptr.get(X(0)) if direct else resolve(X(0))
        var = VAR_ID[sW(1)]; idx = sW(2); t, v = rv_read(X(3))
        if inst is None:
            calls.append(('set_missing', var)); return
        inst.set(var, v if t != 'str' else ('str', v), idx)
    return f
def st_getdirect():
    inst = by_ptr.get(X(0)); var = VAR_ID[sW(1)]; rv_write(X(3), inst.get(var, sW(2)))

NATIVE_REFERENCE_GETTERS = {'id': 0xe950dc, 'object_index': 0xe95230, 'sprite_index': 0xe95388}

def st_builtin_get():
    inst = by_ptr[X(0)]
    var = VAR_ID[sW(1)]
    if var in NATIVE_REFERENCE_GETTERS:
        index, out = X(2), X(3)
        uc.reg_write(UC_ARM64_REG_X1, index)
        uc.reg_write(UC_ARM64_REG_X2, out)
        return BASE + NATIVE_REFERENCE_GETTERS[var]
    if state.get('invalid_blink_bbox') and var == 'bbox_left':
        uc.mem_write(X(3), struct.pack('<QII', 0, 0, 0xffffff))
        return
    bounds = {'bbox_left': ('x', -10), 'bbox_right': ('x', 10),
              'bbox_top': ('y', -52), 'bbox_bottom': ('y', 0)}
    if var in bounds:
        axis, offset = bounds[var]
        value = math.floor(inst.get(axis)) + offset
    else:
        value = inst.get(var, sW(2))
    rv_write(X(3), value)
def st_room_width():
    rv_write(X(2), state.get('blink_width', 1280))
def st_place_meeting():
    legacy_placement.append(X(1))
    rv_write(X(0), 0)
def st_collision_rectangle():
    assert W(3) == 7 and X(1) == X(2)
    l, t, r, b, solid, precise, notme = (v for _, v in args_rv(7, X(4)))
    assert solid == 425 and precise and notme
    assert 0 <= l < r < state.get('blink_width', 1280) and t < b
    floor = (0, 300, 1280, 380)
    solids = [floor, *state.get('blink_solids', ())]
    hit = any(l <= x2 and r >= x1 and t <= y2 and b >= y1 for x1, y1, x2, y2 in solids)
    blink_queries.append((l, t, r, b, hit))
    write_ref(X(0), 0x0400000100000000, 190001 if hit else -4)
def st_bool(): t, v = rv_read(X(0)); ret_x(1 if (t == 'num' and v > 0.5) else 0)
def st_real():
    t, v = rv_read(X(0))
    assert t != 'kind16777215', 'the runner raises an error when converting an invalid built-in value'
    ret_d(v if t == 'num' else 0.0)
def st_int32():
    t, v = rv_read(X(0))
    if t in ('num', 'kind15'):
        ret_x(int(v) & 0xffffffff)
    else:
        ret_x(by_ptr[v].id if t == 'inst' else 0)
def st_free(): pass
def st_create_string():
    s = cstr(X(1)); rv_write(X(0), ('str', s))
def st_find(): i = insts.get(sW(0)); ret_x(i.ptr if i else 0)
def st_sprite_add():
    a = args_rv(W(3), X(4)); sid = next_spr[0]; next_spr[0] += 1
    sprites[sid] = (a[0][1], int(a[1][1]), int(a[4][1]), int(a[5][1])); rv_write(X(0), sid)

buffers, audio_faults = {}, {}
buffer_loads, deleted_buffers = [], []
BUFFER_REF, SOUND_REF = 0x0800000100000000, 0x0100000200000000
SPRITE_REF, ROOM_REF = 0x0100000100000000, 0x0100000300000000
INSTANCE_REF = 0x0400000100000000
def write_ref(ptr, tag, index):
    uc.mem_write(ptr, struct.pack('<QII', tag | (index & 0xffffffff), 0, 15))
def buffer_arg():
    kind, ref = rv_read(X(4))
    assert kind == 'kind15' and ref & 0xffffffff00000000 == BUFFER_REF
    return ref & 0xffffffff
def st_file_exists():
    _, name = rv_read(X(4))
    rv_write(X(0), name.endswith('.pcm') and audio_faults.get(name) != 'missing')
def st_buffer_load():
    _, name = rv_read(X(4))
    assert name.endswith('.pcm') and audio_faults.get(name) != 'missing'
    index = len(buffer_loads)
    buffer_loads.append(name)
    buffers[index] = name, 11 if audio_faults.get(name) == 'invalid_size' else 88200
    write_ref(X(0), BUFFER_REF, index)
def st_buffer_size():
    rv_write(X(0), buffers[buffer_arg()][1])
def st_buffer_delete():
    name, _ = buffers.pop(buffer_arg())
    deleted_buffers.append(name)
    rv_write(X(0), None)
def st_buffer_sound():
    assert W(3) == 6
    name, size = buffers[buffer_arg()]
    assert size > 0 and size % 2 == 0
    assert [value for _, value in args_rv(6, X(4))[1:]] == [4, 44100, 0, size, 0]
    if audio_faults.get(name) == 'create_failed':
        write_ref(X(0), SOUND_REF, -1)
        return
    sid = next_snd[0]
    next_snd[0] += 1
    sounds[sid] = name
    write_ref(X(0), SOUND_REF, sid)
def st_stream():
    raise AssertionError('a fighter tried to create a streamed sound')
voices, pitched_effects, buffered_plays = {}, [], []
def st_play():
    a = args_rv(W(3), X(4)); calls.append(('play', a[0][1]))
    v = 1000 + len(voices); voices[v] = a[0][1]              # every voice its own id, so a pitch change can be traced
    if a[0][1] in sounds: buffered_plays.append(sounds[a[0][1]])
    rv_write(X(0), v)
def st_pitch():
    a = args_rv(2, X(4)); snd = voices.get(int(a[0][1]) if a[0][0] == 'num' else -1)
    if snd in sounds: pitched_effects.append((sounds[snd], a[1][1]))
    rv_write(X(0), None)
def st_noop_ret(): rv_write(X(0), None) if X(0) else None
def st_blend():
    a = args_rv(1, X(4))
    if state.get('blend') != a[0][1]: calls.append(('blend_switch',))
    state['blend'] = a[0][1]; rv_write(X(0), None)
def st_objspr(): a = args_rv(2, X(4)); calls.append(('object_set_sprite', a[0][1], a[1][1])); rv_write(X(0), None)
def st_icreate():
    a = args_rv(4, X(4)); i = new_inst(int(a[3][1])); i.set('x', a[0][1]); i.set('y', a[1][1])
    calls.append(('instance_create', int(a[3][1]), a[0][1], a[1][1])); rv_write(X(0), i.id)
def st_inum():
    a = args_rv(1, X(4)); obj = int(a[0][1])
    n = len([i for i in insts.values() if (i.obj == obj or (obj == 420 and i.obj in CHARACTER_OBJS))])
    rv_write(X(0), n)
def st_ifind():
    a = args_rv(2, X(4)); obj, k = int(a[0][1]), int(a[1][1])
    lst = [i for i in insts.values() if (i.obj == obj or (obj == 420 and i.obj in CHARACTER_OBJS))]
    iid = lst[k].id if k < len(lst) else -4
    if state.get('typed_instance_find'):
        write_ref(X(0), INSTANCE_REF, iid)
    else:
        rv_write(X(0), iid)
def st_iexists():
    a = args_rv(1, X(4)); t, v = a[0]
    ok = (t == 'num' and int(v) in insts) or (t == 'inst' and v in by_ptr)
    rv_write(X(0), 1 if ok else 0)
def st_draw_ext():
    spr = sW(1)
    if spr not in sprites: calls.append(('BAD_SPRITE_DRAW', spr))
    calls.append(('draw', spr, round(S(0), 2), state['blend'], round(S(3), 2), round(S(6), 3), S(1), S(2), S(4), S(5), sW(2)))   # + x, y, ys, rot, col
def st_draw_self():
    i = by_ptr.get(X(0))
    calls.append(('draw_self', int(i.get('sprite_index')) if i and isinstance(i.get('sprite_index'), (int, float)) else None))
def slot_owner(addr):
    for inst in list(insts.values()) + [glob]:
        for var, a in inst.slots.items():
            if a == addr: return inst, var
    return None, None
arrays = {}                                     # (inst id, var) -> array length
LAYERS = {1: [101], 2: [201, 202], 3: [301], 4: [401]}     # layer -> element ids
ELTYPE = {1: 1, 2: 2, 3: 5, 4: 4}                          # element id // 100 -> type (2 = instance)
def st_legacy():
    fid = VAR_ID.get(sW(4), '?')
    if 'gui_width' in fid: rv_write(X(2), 1280.0)
    elif 'gui_height' in fid: rv_write(X(2), 720.0)
    elif 'array_length' in fid:
        inst, var = slot_owner(u64(X(5)))
        rv_write(X(2), float(arrays.get((inst.id, var), 0)) if inst else 0.0)
    else: rv_write(X(2), None)
    ret_x(X(2))
def st_layer_all():
    inst, var = slot_owner(X(0))
    for i, l in enumerate(sorted(LAYERS)): inst.arr[(var, i)] = l
    arrays[(inst.id, var)] = len(LAYERS); rv_write(X(0), ('array', 0x7777))
def st_layer_elems():
    a = args_rv(1, X(4)); els = LAYERS.get(int(a[0][1]), [])
    inst, var = slot_owner(X(0))
    for i, e in enumerate(els): inst.arr[(var, i)] = e
    arrays[(inst.id, var)] = len(els); rv_write(X(0), ('array', 0x8888))
def st_eltype(): a = args_rv(1, X(4)); rv_write(X(0), float(ELTYPE.get(int(a[0][1]) // 100, 0)))
def st_layer_vis(): a = args_rv(2, X(4)); calls.append(('layer_visible', int(a[0][1]), a[1][1])); rv_write(X(0), None)
def st_cam(v): return lambda: rv_write(X(0), v)
def st_stretched(): a = args_rv(8, X(4)); calls.append(('stretched', int(a[0][1]))); rv_write(X(0), None)
LAYER_DEPTH = {1: 900000.0, 2: 0.0, 3: 500.0, 4: -200.0}     # layer 4 is in front of the fighters
def st_layer_depth(): a = args_rv(1, X(4)); rv_write(X(0), LAYER_DEPTH.get(int(a[0][1]), 0.0))
def st_part(): a = args_rv(12, X(4)); calls.append(('part', int(a[0][1]))); rv_write(X(0), None)
def st_spritepos():
    a = args_rv(11, X(4)); calls.append(('spritepos', int(a[0][1]), [v for _, v in a[2:10]])); rv_write(X(0), None)
prim = {'open': False, 'n': 0, 'strips': 0, 'verts': 0}
def st_prim_begin():
    if prim['open']: calls.append(('PRIM_NESTED',))
    prim['open'] = True; prim['n'] = 0; calls.append(('prim_begin',)); rv_write(X(0), None)
def st_vertex():
    if not prim['open']: calls.append(('VERTEX_OUTSIDE',))
    a = args_rv(4, X(4))
    if not (0.0 <= a[3][1] <= 1.0): calls.append(('BAD_ALPHA', a[3][1]))
    prim['n'] += 1; prim['verts'] += 1; rv_write(X(0), None)
def st_prim_end():
    if not prim['open']: calls.append(('PRIM_END_UNOPENED',))
    prim['open'] = False; prim['strips'] += 1; calls.append(('prim_end', prim['n'])); rv_write(X(0), None)
def st_script(name):
    def f():
        argc = sW(3); a = args_pp(argc, X(4)) if argc > 0 else []
        calls.append((name, argc, a)); rv_write(X(2), None); ret_x(X(2))
    return f
def st_event(name):
    def f(): calls.append((name,))
    return f
def st_mod_init():
    vars_ = X(0)
    tbl = alloc(24 * 0xe65)
    for i in range(0xe65):
        uc.mem_write(tbl + 24 * i, struct.pack('<QQQ', 0x1000 + i, 0x2000 + i, 0))
    uc.mem_write(vars_ + 0x14, struct.pack('<i', 0xe65)); uc.mem_write(vars_ + 0x28, struct.pack('<Q', tbl))
    state['func_table'] = tbl
def st_mod_get_char():
    calls.append(('mod_get_char', sW(3))); ret_x(X(2))

# ---- surfaces and pixel buffers (impact frames): pixels kept as R G B A, rows top first ----------
CAM0 = (100.0, 50.0, 600.0, 300.0)                       # the camera's view (state['cam'] overrides it)
surfaces, surf_stack, gpu_depth, pbufs = {}, [], [0], {}
next_surf, next_pbuf = [7000], [800]
app_surf = {'enabled': False, 'id': 6999}
PALETTE = {'att': (235, 190, 120), 'vic': (205, 205, 225)}
def sim_fill(sid, x0, y0, x1, y1, rgba):
    s_ = surfaces[sid]; w, h = s_['w'], s_['h']
    x0, y0, x1, y1 = max(0, int(x0)), max(0, int(y0)), min(w - 1, int(x1)), min(h - 1, int(y1))
    for y in range(y0, y1 + 1):
        row = bytes(rgba) * (x1 - x0 + 1)
        s_['px'][(y * w + x0) * 4:(y * w + x1 + 1) * 4] = row
def bgr(c): c = int(c); return (c & 255, (c >> 8) & 255, (c >> 16) & 255)
def st_surface_create():
    a = args_rv(2, X(4)); w, h = int(a[0][1]), int(a[1][1])
    sid = next_surf[0]; next_surf[0] += 1
    surfaces[sid] = {'w': w, 'h': h, 'px': bytearray(w * h * 4)}
    calls.append(('surface_create', sid, w, h)); rv_write(X(0), float(sid))
def sid_of(v): return int(v[1]) if v[0] == 'num' else -1
def st_surface_exists(): a = args_rv(1, X(4)); rv_write(X(0), 1.0 if sid_of(a[0]) in surfaces else 0.0)
def st_surface_free(): a = args_rv(1, X(4)); surfaces.pop(sid_of(a[0]), None); calls.append(('surface_free', sid_of(a[0]))); rv_write(X(0), None)
def st_set_target():
    a = args_rv(1, X(4)); sid = sid_of(a[0])
    if sid not in surfaces: calls.append(('BAD_TARGET', sid)); rv_write(X(0), 0.0); return
    surf_stack.append(sid); calls.append(('set_target', sid)); rv_write(X(0), 1.0)
def st_reset_target():
    if surf_stack: surf_stack.pop()
    else: calls.append(('BAD_RESET',))
    calls.append(('reset_target',)); rv_write(X(0), 1.0)
def st_clear_alpha():
    a = args_rv(2, X(4))
    if surf_stack: sim_fill(surf_stack[-1], 0, 0, 1e9, 1e9, bgr(a[0][1]) + (int(255 * a[1][1]),))
    calls.append(('clear', surf_stack[-1] if surf_stack else None, int(a[0][1]), a[1][1])); rv_write(X(0), None)
def st_rect():
    calls.append(('rect', round(S(0)), round(S(1)), round(S(2)), round(S(3))))
    if surf_stack: sim_fill(surf_stack[-1], S(0), S(1), S(2), S(3), bgr(state.get('draw_colour', 0xffffff)) + (255,))
def st_set_colour(): calls.append(('colour', W(0))); state['draw_colour'] = W(0)
def st_draw_stretched():
    a = args_rv(5, X(4)); calls.append(('surface_stretched', sid_of(a[0]), a[3][1], a[4][1]))
    if surf_stack and sid_of(a[0]) == app_surf['id']:      # the stage: a dusk gradient with lit windows
        t = surfaces[surf_stack[-1]]
        for y in range(t['h']):
            sim_fill(surf_stack[-1], 0, y, t['w'] - 1, y, (30 + y // 3, 40 + y // 4, 90 + y // 3, 255))
        for k in range(0, t['w'], 37): sim_fill(surf_stack[-1], k, 40, k + 6, 52, (250, 240, 200, 255))
    rv_write(X(0), None)
def st_event_perform():
    inst = by_ptr.get(X(1)); a = args_rv(2, X(4))
    calls.append(('event_perform', inst.id if inst else None, int(a[0][1]), int(a[1][1])))
    if inst and surf_stack:                                  # the fighter's body through the camera
        cx, cy, cw, ch = state.get('cam', CAM0)
        t = surfaces[surf_stack[-1]]; kx, ky = t['w'] / cw, t['h'] / ch
        fx, fy = (inst.get('x') - cx) * kx, (inst.get('y') - cy) * ky
        col = PALETTE['att' if inst.obj == 491 else 'vic']
        sim_fill(surf_stack[-1], fx - 9 * kx, fy - 46 * ky, fx + 9 * kx, fy, col + (255,))
        sim_fill(surf_stack[-1], fx - 3 * kx, fy - 40 * ky, fx + 3 * kx, fy - 30 * ky, (20, 20, 20, 255))   # dark detail
    rv_write(X(0), None)
def st_buffer_create():
    a = args_rv(3, X(4)); n = int(a[0][1]); bid = next_pbuf[0]; next_pbuf[0] += 1
    pbufs[bid] = (alloc(n), n); calls.append(('buffer_create', bid, n)); rv_write(X(0), float(bid))
ds_maps, udp_sent = {}, []
def st_ds_map_find():
    a = args_rv(2, X(4))
    v = ds_maps.get(int(a[0][1]) if a[0][0] == 'num' else -1, {}).get(a[1][1])
    rv_write(X(0), v)
def st_udp_send():
    a = args_rv(5, X(4))
    bid, n = sid_of(a[3]), int(a[4][1])
    addr = pbufs.get(bid, (0, 0))[0]
    udp_sent.append((a[0][1], a[1][1], a[2][1], bytes(uc.mem_read(addr, n)) if addr else b''))
    rv_write(X(0), float(n))
def st_any_buffer_delete():
    kind, ref = rv_read(X(4))
    if kind == 'num' and int(ref) in pbufs:
        pbufs.pop(int(ref)); calls.append(('pbuf_delete', int(ref))); rv_write(X(0), None); return
    st_buffer_delete()
def st_buffer_address():
    a = args_rv(1, X(4)); addr = pbufs.get(sid_of(a[0]), (0, 0))[0]
    uc.mem_write(X(0), struct.pack('<QII', addr, 0, 3))
def st_buffer_get_surface():
    a = args_rv(3, X(4)); addr, n = pbufs[sid_of(a[0])]; px = surfaces[sid_of(a[1])]['px']
    uc.mem_write(addr, bytes(px[:n])); calls.append(('buffer_get_surface', sid_of(a[0]), sid_of(a[1]))); rv_write(X(0), None)
def st_buffer_set_surface():
    a = args_rv(3, X(4)); addr, n = pbufs[sid_of(a[0])]; t = surfaces[sid_of(a[1])]
    t['px'][:] = rd(addr, len(t['px'])); calls.append(('buffer_set_surface', sid_of(a[0]), sid_of(a[1]))); rv_write(X(0), None)
def st_draw_surface_ext():
    a = args_rv(8, X(4)); calls.append(('draw_surface_ext', sid_of(a[0]), round(a[1][1], 1), round(a[2][1], 1),
                                        round(a[3][1], 3), round(a[4][1], 3), round(a[7][1], 3)))
    rv_write(X(0), None)
def st_app_enable():
    a = args_rv(1, X(4)); app_surf['enabled'] = bool(a[0][1]); calls.append(('app_surface', bool(a[0][1])))
    if app_surf['enabled'] and app_surf['id'] not in surfaces: surfaces[app_surf['id']] = {'w': 1200, 'h': 600, 'px': bytearray(1200 * 600 * 4)}
    rv_write(X(0), None)
def st_app_get(): rv_write(X(2), float(app_surf['id']) if app_surf['enabled'] else -1.0)
def st_camera_apply(): calls.append(('camera_apply',)); rv_write(X(0), None)
def st_texfilter(): calls.append(('texfilter', args_rv(1, X(4))[0][1])); rv_write(X(0), None)
def st_gpu_push(): gpu_depth[0] += 1; rv_write(X(0), None)
def st_gpu_pop():
    gpu_depth[0] -= 1
    if gpu_depth[0] < 0: calls.append(('BAD_GPU_POP',))
    rv_write(X(0), None)

STUB = {
    'BOOL_RValue': st_bool, 'REAL_RValue_Ex': st_real, 'INT32_RValue': st_int32, 'FREE_RValue__Pre': st_free,
    'YYCreateString': st_create_string, 'YYGML_Variable_GetValue': st_getvalue,
    'YYGML_Variable_SetValue': st_setvalue(False), 'Variable_SetValue_Direct': st_setvalue(True),
    'GV_Room': lambda: write_ref(X(2), ROOM_REF, state.get('test_room', 0)),
    'GV_RoomWidth': st_room_width, 'Variable_GetBuiltIn_Direct': st_builtin_get, 'Variable_GetValue_Direct': st_getdirect,
    'YYGML_FindInstance': st_find,
    'YYGML_CallLegacyFunction': st_legacy, 'YYGML_draw_sprite_ext': st_draw_ext, 'YYGML_draw_self': st_draw_self,
    'YYGML_shader_reset': lambda: calls.append(('shader_reset',)),
    'YYGML_draw_text_color': lambda: calls.append(('text_color', cstr(X(0)))),
    'YYGML_draw_text_transformed_color': lambda: calls.append(('text_tf', cstr(X(0)), round(S(0), 2), round(S(1), 2), round(S(2), 3), round(S(3), 3), W(1))),
    'YYGML_draw_set_halign': lambda: calls.append(('halign', W(0))),
    'F_StringWidth': lambda: rv_write(X(0), 6.0 * len(args_rv(1, X(4))[0][1] or '')),
    'F_StringHeight': lambda: rv_write(X(0), 12.0),
    'F_DrawGetColor': lambda: rv_write(X(0), float(state.get('draw_colour', 0xffffff))),
    'F_DrawGetAlpha': lambda: rv_write(X(0), 1.0),
    'YYGML_draw_set_alpha': lambda: None, 'YYGML_draw_set_colour': st_set_colour,
    'YYGML_draw_rectangle': st_rect,
    'F_SpriteAdd': st_sprite_add, 'F_SpriteExists': st_noop_ret, 'F_AudioCreateStream': st_stream,
    'F_FileExists': st_file_exists, 'F_BufferLoad': st_buffer_load, 'F_BufferGetSize': st_buffer_size,
    'F_BufferDelete': st_any_buffer_delete, 'F_AudioCreateBufferSound': st_buffer_sound,
    'F_DsMapFindValue': st_ds_map_find, 'F_NetworkSendUDP': st_udp_send,
    'F_AudioPlaySound': st_play, 'F_AudioStopSound': st_noop_ret, 'F_AudioSoundPitch': st_pitch,
    'F_GPUSetBlendMode': st_blend, 'F_InstanceCreateDepth': st_icreate, 'F_InstanceNumber': st_inum,
    'F_InstanceFind': st_ifind, 'F_InstanceExists': st_iexists, 'F_ObjectSetSprite': st_objspr,
    'F_DrawCircle': st_noop_ret, 'F_DrawLineWidth': st_noop_ret,
    'F_SurfaceCreate': st_surface_create, 'F_SurfaceExists': st_surface_exists, 'F_SurfaceFree': st_surface_free,
    'F_SurfaceSetTarget': st_set_target, 'F_SurfaceResetTarget': st_reset_target, 'F_DrawClearAlpha': st_clear_alpha,
    'F_DrawSurfaceStretched': st_draw_stretched, 'F_DrawSurfaceExt': st_draw_surface_ext,
    'F_CameraApply': st_camera_apply,
    'F_EventPerform': st_event_perform, 'F_GPUPushState': st_gpu_push, 'F_GPUPopState': st_gpu_pop,
    'F_GPUSetTexFilter': st_texfilter,
    'F_BufferCreate': st_buffer_create, 'F_BufferGetAddress': st_buffer_address,
    'F_BufferGetSurface': st_buffer_get_surface, 'F_BufferSetSurface': st_buffer_set_surface,
    'F_AppSurfaceEnable': st_app_enable,
    'F_AppSurfaceIsEnabled': lambda: rv_write(X(0), 1.0 if app_surf['enabled'] else 0.0),
    'GV_ApplicationSurface': st_app_get,
    'gml_Script_scr_plr_step': st_script('scr_plr_step'), 'gml_Script_scr_combo_normal': st_script('scr_combo_normal'),
    'gml_Script_scr_char_charge_effect': st_script('scr_char_charge_effect'),
    'gml_Object_o_parent_character_Create_0': st_event('parent_create'),
    'gml_Object_o_parent_character_Destroy_0': st_event('parent_destroy'),
    'gml_Object_o_plr_custom_Step_0': st_event('custom_step'), 'gml_Object_o_plr_custom_Draw_0': st_event('custom_draw'),
    'mod_initllvm_hook': st_mod_init, 'mod_get_char_hook': st_mod_get_char, 'mod_charsel_ext': st_event('mod_charsel_ext'),
    'F_ViewGetCamera': st_cam(3.0), 'F_CameraGetViewX': lambda: rv_write(X(0), state.get('cam', CAM0)[0]),
    'F_CameraGetViewY': lambda: rv_write(X(0), state.get('cam', CAM0)[1]),
    'F_CameraGetViewWidth': lambda: rv_write(X(0), state.get('cam', CAM0)[2]),
    'F_CameraGetViewHeight': lambda: rv_write(X(0), state.get('cam', CAM0)[3]),
    'F_LayerGetAll': st_layer_all, 'F_LayerGetAllElements': st_layer_elems, 'F_LayerGetElementType': st_eltype,
    'F_LayerSetVisible': st_layer_vis, 'F_PlaceMeeting': st_place_meeting,
    'F_CollisionPoint': st_cam(0.0), 'F_CollisionRectangle': st_collision_rectangle,
    'F_DrawSpriteStretchedExt': st_stretched,
    'F_AudioIsPlaying': st_cam(0.0),
    'F_LayerGetDepth': st_layer_depth, 'F_DrawSpritePartExt': st_part, 'F_DrawSpritePos': st_spritepos,
    'F_DrawPrimitiveBegin': st_prim_begin, 'F_DrawVertexColor': st_vertex, 'F_DrawPrimitiveEnd': st_prim_end,
}
HOOKS = {BASE + ENG[k]: f for k, f in STUB.items()}
for k in range(8):
    HOOKS[STUBS + 0x100 * k] = st_vref(k)

def on_code(u, addr, size, _):
    f = HOOKS.get(addr)
    if f is None:
        if addr == RET_MAGIC: u.emu_stop()
        return
    next_pc = f()
    u.reg_write(UC_ARM64_REG_PC, u.reg_read(UC_ARM64_REG_LR) if next_pc is None else next_pc)
uc.hook_add(UC_HOOK_CODE, on_code, begin=BASE, end=BASE + 0x4000000)
uc.hook_add(UC_HOOK_CODE, on_code, begin=STUBS, end=STUBS + 0x10000)
uc.hook_add(UC_HOOK_CODE, on_code, begin=RET_MAGIC, end=RET_MAGIC + 4)
def on_bad(u, access, addr, size, value, _):
    print(f'!! invalid memory access at {addr:#x} pc={u.reg_read(UC_ARM64_REG_PC) - BASE:#x}')
    return False
uc.hook_add(UC_HOOK_MEM_INVALID, on_bad)

# g_pGlobal -> fake global object
glob = Inst(-5, -5); by_ptr[glob.ptr] = glob
uc.mem_write(BASE + ENG['g_pGlobal'], struct.pack('<Q', glob.ptr))

def call(fn, *args, fargs=()):
    for i, a in enumerate(args):
        uc.reg_write(UC_ARM64_REG_X0 + i, a)
    for i, a in enumerate(fargs):
        uc.reg_write(UC_ARM64_REG_S0 + i, struct.unpack('<I', struct.pack('<f', a))[0])
    uc.reg_write(UC_ARM64_REG_SP, STACK + STACK_SZ - 0x100)
    uc.reg_write(UC_ARM64_REG_LR, RET_MAGIC)
    uc.reg_write(UC_ARM64_REG_X18, 0)
    uc.emu_start(BASE + J[fn], RET_MAGIC, count=5_000_000)
    return X(0)

fails = []
def check(cond, msg):
    print(('  ok   ' if cond else '  FAIL ') + msg)
    if not cond: fails.append(msg)

def no_form():
    ret_x(0)
    uc.reg_write(UC_ARM64_REG_X1, 5 << 32)
HOOKS[BASE + J['coco_named_value']] = no_form

# ============================== tests =========================================================
print('[1] function table registration')
vars_ = alloc(0x40); uc.mem_write(vars_ + 0x14, struct.pack('<i', 0xe41))
call('jeff_initllvm', vars_)
n, = struct.unpack('<i', rd(vars_ + 0x14, 4)); tbl = u64(vars_ + 0x28)
check(n == 0xe98, f'count 0xe65 -> {n:#x} (51 added callbacks)')
check(tbl == BASE + J['g_funcs'] if 'g_funcs' in J else tbl != state['func_table'], 'table pointer moved to Jeff table')
exp = ['Create_0', 'Step_0', 'Draw_0', 'Draw_64', 'Destroy_0', 'Alarm_0', 'Alarm_2', 'Alarm_3']
for k, e in enumerate(exp):
    nm, fn, gs = struct.unpack('<QQQ', rd(tbl + 24 * (0xe65 + k), 24))
    check(cstr(nm) == 'gml_Object_o_jeff_' + e and fn == BASE + J['gml_Object_o_jeff_' + e], f'entry {0xe65 + k:#x} = {cstr(nm)}')
sexp = ['Create_0', 'Step_0', 'Draw_0', 'Draw_64', 'Draw_72', 'Destroy_0', 'Alarm_0', 'Alarm_2', 'Alarm_3']
for k, e in enumerate(sexp):
    nm, fn, gs = struct.unpack('<QQQ', rd(tbl + 24 * (0xe6d + k), 24))
    check(cstr(nm) == 'gml_Object_o_scyther_' + e and fn == BASE + J['gml_Object_o_scyther_' + e], f'entry {0xe6d + k:#x} = {cstr(nm)}')
gexp = ['Create_0', 'Step_0', 'Draw_0', 'Draw_64', 'Destroy_0', 'Alarm_0', 'Alarm_2', 'Alarm_3', 'Draw_72']
for k, e in enumerate(gexp):
    nm, fn, gs = struct.unpack('<QQQ', rd(tbl + 24 * (0xe76 + k), 24))
    check(cstr(nm) == 'gml_Object_o_grey_' + e and fn == BASE + J['gml_Object_o_grey_' + e], f'entry {0xe76 + k:#x} = {cstr(nm)}')
for k, e in enumerate(('cust_step', 'cust_draw', 'cust_draw_gui')):
    nm, fn, gs = struct.unpack('<QQQ', rd(tbl + 24 * (0xe7f + k), 24))
    check(fn == BASE + J[e] and cstr(nm).startswith('gml_Object_o_plr_custom_'), f'entry {0xe7f + k:#x} = {cstr(nm)}')
for k, name in enumerate(('zombie_create', 'zombie_step', 'zombie_draw', 'zombie_face',
                          'zombie_attack', 'zombie_finish_attack', 'cust_destroy')):
    nm, fn, gs = struct.unpack('<QQQ', rd(tbl + 24 * (0xe82 + k), 24))
    check(fn == BASE + J[name], f'entry {0xe82 + k:#x} = {cstr(nm)}')
for k, name in enumerate(('emerald_create', 'emerald_step', 'emerald_draw', 'emerald_gui', 'emerald_face',
                          'emerald_alarm2', 'emerald_alarm3', 'emerald_destroy')):
    nm, fn, gs = struct.unpack('<QQQ', rd(tbl + 24 * (0xe90 + k), 24))
    check(fn == BASE + J[name] and cstr(nm).startswith('gml_Object_o_emerald_bot_'), f'entry {0xe90 + k:#x} = {cstr(nm)}')
nm, fn, gs = struct.unpack('<QQQ', rd(tbl + 24 * 0xe64, 24))
check(nm == 0x1000 + 0xe64 and fn == 0x2000 + 0xe64, 'mod entries copied')

print('[2] scr_menu_get_char hook')
menu = new_inst(300)
argrv = alloc(16); rv_write(argrv, 1005.0); argv = alloc(8); uc.mem_write(argv, struct.pack('<Q', argrv))
ret = alloc(16)
call('jeff_get_char', menu.ptr, menu.ptr, ret, 1, argv)
check(menu.get('char_name') == 'Jeff', 'char_name = Jeff')
check(menu.get('char_obj') == 685, 'char_obj = 685 (o_jeff)')
check(menu.get('char_face') in sprites and sprites[menu.get('char_face')][0] == 'jeff_face.png', 'char_face = jeff_face.png sprite')
check(len(sprites) == 127 and len(sounds) == 9, f'loaded {len(sprites)} sprites / {len(sounds)} sounds')
check(any(c[0] == 'object_set_sprite' and c[1] == 685 for c in calls), 'object_set_sprite(o_jeff, preview)')
calls.clear()
rv_write(argrv, 7.0)
call('jeff_get_char', menu.ptr, menu.ptr, ret, 1, argv)
check(calls and calls[0] == ('mod_get_char', 1), 'other ids fall through to the mod hook')

print('[3] character select list')
glob.slots['charord'] = alloc(16); uc.mem_write(glob.slots['charord'], struct.pack('<QII', 0x1234, 0, ARRAY))
glob.set('chars_num', 3)
glob.slots['char'] = alloc(16); uc.mem_write(glob.slots['char'], struct.pack('<QII', 0x5678, 0, ARRAY))
for i, v in enumerate([12, 5, 9], 1): glob.arr[('charord', i)] = v
call('jeff_charsel_ext', menu.ptr)
check([glob.arr.get(('charord', i)) for i in range(1, 10)] == [1005, 1006, 1007, 1008, 1009, 1011, 12, 5, 9],
      'all six additional fighters appear at the front of the roster')
check(glob.get('chars_num') == 9, 'chars_num 3 -> 9')
check(all(glob.arr.get(('char', c)) == 1 for c in (1005, 1006, 1007, 1008, 1009, 1011)), 'global.char[1005..1011] = 1 (owned)')
call('jeff_charsel_ext', menu.ptr)
check(glob.get('chars_num') == 9, 'second rebuild does not add them twice')

print('[3b] online character select (global.game_gm == 2): Jeff, Scyther and Grey stay out')
glob.set('game_gm', 2.0)
glob.slots['game_plrchar'] = alloc(16); uc.mem_write(glob.slots['game_plrchar'], struct.pack('<QII', 0x9abc, 0, ARRAY))
glob.arr[('game_plrchar', 1)] = 685; glob.arr[('game_plrchar', 2)] = 523
for i, v in enumerate([12, 5, 9], 1): glob.arr[('charord', i)] = v
glob.arr.pop(('charord', 4), None); glob.arr.pop(('charord', 5), None); glob.arr.pop(('charord', 6), None); glob.set('chars_num', 3)
call('jeff_charsel_ext', menu.ptr)
check([glob.arr.get(('charord', i)) for i in range(1, 5)] == [12, 5, 9, None] and glob.get('chars_num') == 3,
      f"online list unchanged: {[glob.arr.get(('charord', i)) for i in range(1, 5)]}")
check(glob.arr.get(('game_plrchar', 1)) == -1, 'leftover offline Jeff pick cleared (game_plrchar[1] = -1)')
check(glob.arr.get(('game_plrchar', 2)) == 523, 'other picks untouched')
check(not any(k[0] == 'game_plrchar' and k[1] > 2 for k in glob.arr), 'only slots 1-2 touched')
glob.arr[('game_plrchar', 2)] = 686
call('jeff_charsel_ext', menu.ptr)
check(glob.arr.get(('game_plrchar', 2)) == -1, 'leftover Scyther pick cleared too')
glob.arr[('game_plrchar', 2)] = 687
call('jeff_charsel_ext', menu.ptr)
check(glob.arr.get(('game_plrchar', 2)) == -1, 'leftover Grey pick cleared too')
glob.arr[('game_plrchar', 2)] = 523
glob.set('game_gm', 1.0)
call('jeff_charsel_ext', menu.ptr)
check([glob.arr.get(('charord', i)) for i in (1, 2, 3)] == [1005, 1006, 1007] and glob.get('chars_num') == 9,
      'back offline (game_gm 1): all six listed again')
glob.arr[('charord', 10)] = 1010; glob.set('chars_num', 10)      # + the retired Cosmic Frog, last
glob.set('game_gm', 2.0)                                           # straight from that local select to online
call('jeff_charsel_ext', menu.ptr)
check([glob.arr.get(('charord', i)) for i in range(1, 4)] == [12, 5, 9] and glob.get('chars_num') == 3,
      f"online after a local select: the session's list loses all of ours "
      f"({[glob.arr.get(('charord', i)) for i in range(1, 11)]}, {glob.get('chars_num')})")
call('jeff_charsel_ext', menu.ptr)
check(glob.get('chars_num') == 3, 'and stays that way')
glob.set('game_gm', 1.0)
call('jeff_charsel_ext', menu.ptr)
check([glob.arr.get(('charord', i)) for i in range(1, 10)] == [1005, 1006, 1007, 1008, 1009, 1011, 12, 5, 9] and
      glob.get('chars_num') == 9, 'local again: all six back, once')

print('[3c] cheats: local fights only (global.game_gm == 2 turns them all off)')
CHEAT_WORD = BASE + 0x3060000
def cheat_word(): return struct.unpack('<I', uc.mem_read(CHEAT_WORD, 4))[0]
def call_at(va, *args, stop=None):
    for i, a in enumerate(args): uc.reg_write(UC_ARM64_REG_X0 + i, a)
    uc.reg_write(UC_ARM64_REG_SP, STACK + STACK_SZ - 0x100); uc.reg_write(UC_ARM64_REG_LR, RET_MAGIC)
    uc.reg_write(UC_ARM64_REG_X18, 0)
    uc.emu_start(BASE + va, RET_MAGIC if stop is None else BASE + stop, count=5_000_000)
def branch_at(va):
    w = struct.unpack('<I', uc.mem_read(BASE + va, 4))[0]
    imm = w & 0x3ffffff
    if imm & 0x2000000: imm -= 0x4000000
    return (w & 0x7c000000) == 0x14000000, bool(w >> 31), va + imm * 4
check(branch_at(0x3055e50) == (True, False, J['jeff_cheats_set']), 'nativeSetCheats -> jeff_cheats_set')
check(branch_at(0xaeb6a4) == (True, False, J['jeff_process_hook']), 'RunnerJNILib_Process entry -> jeff_process_hook')
check(branch_at(0x303d640) == (True, True, J['jeff_cheat_button_pause']), "pause menu's Cheats button -> jeff_cheat_button_pause")
check(cheat_word() == 0x1f, 'the Coco default (0x1f) is in place at start')
glob.set('game_gm', 1.0)
call('jeff_frame')
check(cheat_word() == 0x1f, 'offline: the default stays on')
call_at(0x3055e50, 0, 0, 0xfc1)               # the dialog: mana, HP/one-tap, immunity, dash (+ junk bits)
check(cheat_word() == 0x1c1, f'offline: switches apply at once ({cheat_word():#x})')
glob.set('game_gm', 2.0)                       # online: one frame through the real Process entry
regs = {UC_ARM64_REG_X0 + i: 0x1111 * (i + 1) for i in range(8)}
for r, v in regs.items(): uc.reg_write(r, v)
for i in range(8): uc.reg_write(UC_ARM64_REG_Q0 + i, 0x4000000000000000 + i)
uc.reg_write(UC_ARM64_REG_Q10, 0x3ff8000000000000)
sp0 = STACK + STACK_SZ - 0x100
uc.reg_write(UC_ARM64_REG_SP, sp0); uc.reg_write(UC_ARM64_REG_LR, RET_MAGIC); uc.reg_write(UC_ARM64_REG_X18, 0)
uc.emu_start(BASE + 0xaeb6a4, BASE + 0xaeb6a8, count=5_000_000)
check(uc.reg_read(UC_ARM64_REG_PC) == BASE + 0xaeb6a8, 'the hook carries on into Process')
check(all(uc.reg_read(r) == v for r, v in regs.items()) and uc.reg_read(UC_ARM64_REG_LR) == RET_MAGIC
      and all(uc.reg_read(UC_ARM64_REG_Q0 + i) & 0xffffffffffffffff == 0x4000000000000000 + i for i in range(8)),
      "Process's arguments and return address untouched")
check(uc.reg_read(UC_ARM64_REG_SP) == sp0 - 0x80 and struct.unpack('<Q', uc.mem_read(sp0 - 0x80, 8))[0] == 0x3ff8000000000000,
      "Process's first instruction (str d10, [sp, #-0x80]!) done by the hook")
check(cheat_word() == 0, 'online: every cheat off')
call_at(0x3055e50, 0, 0, 0x1ff)
check(cheat_word() == 0x3c, f'online: only the menu switches go through - chickens, money, unlocks, XP ({cheat_word():#x})')
call_at(0x3055e50, 0, 0, 0x1fb)
check(cheat_word() == 0x38, 'online: Chicken Characters off means no chickens (money, unlocks and XP stay)')
call_at(0x3055e50, 0, 0, 0x1c3 | 0x800)
check(cheat_word() == 0 and call('local_mod_cheat', 0x800) == 0,
      'online: the fight switches (mana, cooldown, HP, immunity, dash, Instant Powers) all stay off')
call_at(0x3055e50, 0, 0, 0x1ff)
check(call('local_cheat_enabled', 1) == 0 and call('local_cheat_enabled', 0x40) == 0 and call('local_cheat_enabled', 0x80) == 0,
      'online: mana, HP and immunity stay off for the mod code too')
calls.clear()
HOOKS[BASE + 0x303c3d0] = lambda: calls.append(('coco_button', X(0), round(S(0), 1), X(3)))
uc.reg_write(UC_ARM64_REG_Q0, struct.unpack('<I', struct.pack('<f', 42.0))[0])
call('jeff_cheat_button_pause', 0xbeef, 0, 0, 3)
check(not any(c[0] == 'coco_button' for c in calls), 'online: the pause menu has no Cheats button')
glob.set('game_gm', 1.0)
call('jeff_frame')
check(cheat_word() == 0x1ff, 'back offline: the switches made online apply')
calls.clear(); uc.reg_write(UC_ARM64_REG_Q0, struct.unpack('<I', struct.pack('<f', 42.0))[0])
call('jeff_cheat_button_pause', 0xbeef, 0, 0, 3)
check(('coco_button', 0xbeef, 42.0, 3) in calls, 'offline: the Cheats button is drawn, its arguments passed through')
glob.set('game_gm', 2.0); call('jeff_frame'); glob.set('game_gm', 1.0)   # leave it as the game would find it
call('jeff_frame')

print('[4] create + alarm0')
ctrl = new_inst(431); ctrl.set('plr_team', 1); ctrl.set('plr_dmg', 46); ctrl.set('plr_energy', 100); ctrl.set('plr_maxenergy', 100)
for k in ('key_defend', 'keyp_special', 'is_hurt', 'is_fallen', 'is_dead', 'is_onair', 'is_charging'): ctrl.set(k, 0)
jeff = new_inst(685); jeff.set('x', 400); jeff.set('y', 300)
call('gml_Object_o_jeff_Create_0', jeff.ptr, jeff.ptr)
check(('parent_create',) in calls, 'event_inherited (parent create) called')
check(jeff.get('stats_hp') == 2300 and jeff.get('char_name') == 'Jeff', 'stats/name set')
check(sprites.get(jeff.get('spr_defend'), ('',))[0] == 'jeff_defend.png', 'spr_defend = crouch-block sprite')
check(jeff.get('spr_mask_stand') == 1684, 'collision mask = erbito mask')
jeff.set('parent', ctrl.id)
call('gml_Object_o_jeff_Alarm_0', jeff.ptr, jeff.ptr)
check(sprites.get(ctrl.get('spr_face'), ('',))[0] == 'jeff_face.png', 'controller spr_face = jeff_face')

print('[5] combos: dark flame punches (A) and blue flame kicks (B)')
for start, label, want in ((1, 'A', ['jeff_jab.png', 'jeff_cross.png', 'jeff_hook.png', 'jeff_flurry.png', 'jeff_uppercut.png']),
                           (50, 'B', ['jeff_kick1.png', 'jeff_kick2.png', 'jeff_kick3.png', 'jeff_kick4.png'])):
    calls.clear(); jeff.set('combo_next', start)
    call('gml_Object_o_jeff_Alarm_3', jeff.ptr, jeff.ptr)
    check(ctrl.get('is_attacking') == 1, f'attack {label}: is_attacking set when the combo starts')
    seq = []
    for _ in range(len(want)):
        cn = [c for c in calls if c[0] == 'scr_combo_normal']
        seq.append(sprites[int(cn[-1][2][0][1])][0] if cn else sprites.get(int(jeff.get('sprite_index')), ('',))[0])
        hits = len([c for c in calls if c[0] == 'instance_create' and c[1] == 224])
        if seq[-1] == 'jeff_flurry.png':                   # the flurry runs on Jeff's own step
            for _ in range(26): call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
            check(len([c for c in calls if c[0] == 'instance_create' and c[1] == 224]) - hits >= 5, 'flame flurry: 5 quick hits')
        calls.clear()
        jeff.set('combo_nextcombo', 1)
        call('gml_Object_o_jeff_Alarm_2', jeff.ptr, jeff.ptr)
    check(seq == want, f'attack {label}: {seq}')
    check(ctrl.get('is_attacking') == 0 and jeff.get('combo_next') == -1, f'attack {label}: the finisher ends the combo, is_attacking cleared')

print('[5b] the burning fist / foot')
spr_id = {v[0]: k for k, v in sprites.items()}
calls.clear()
jeff.set('sprite_index', spr_id['jeff_kick2.png']); jeff.set('image_index', 1); jeff.set('image_speed', 0)
call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
jeff.set('sprite_index', spr_id['jeff_kick2.png']); jeff.set('image_index', 1)
call('gml_Object_o_jeff_Draw_0', jeff.ptr, jeff.ptr)
drawn = {sprites[c[1]][0] for c in calls if c[0] == 'draw' and c[1] in sprites}
check({'jeff_jf_fist.png', 'jeff_jf_trail.png', 'jeff_jf_burst.png'} <= drawn, f'dark flame round the kicking foot + a flare as it lands')
plays = [c for c in calls if c[0] == 'play']
calls.clear()
for _ in range(3):
    call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
    jeff.set('sprite_index', spr_id['jeff_kick2.png']); jeff.set('image_index', 1)
check(sum(1 for c in calls if c[0] == 'play') == 0, 'the flare fires once per burning frame, not every step')
jeff.set('sprite_index', spr_id['jeff_stand.png']); jeff.set('image_index', 0)

ectrl = new_inst(431); ectrl.set('plr_team', 2); ectrl.set('plr_hp', 1900); ectrl.set('is_dead', 0)
enemy = new_inst(523); enemy.set('x', 520); enemy.set('y', 300); enemy.set('parent', ectrl.id)

print('[6] skill 1: Meteor Shower')
calls.clear(); jeff.set('combo_next', 100); jeff.set('x', 400)
call('gml_Object_o_jeff_Alarm_3', jeff.ptr, jeff.ptr)
for t in range(130):
    call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
    call('gml_Object_o_jeff_Draw_0', jeff.ptr, jeff.ptr)
hb = [c for c in calls if c[0] == 'instance_create' and c[1] == 224]
check(len(hb) >= 9, f'meteor impacts: {len(hb)} hitboxes')
check(hb and all(abs(c[3] - 286) < 2 for c in hb) and min(c[2] for c in hb) > 430, 'meteors land on the ground in front of him')
drawn = {sprites[c[1]][0] for c in calls if c[0] == 'draw' and c[1] in sprites}
check({'jeff_jf_portal.png', 'jeff_jf_meteor.png', 'jeff_jf_crater.png', 'jeff_jf_aura.png'} <= drawn, 'black holes in the sky, flaming meteors, craters, aura drawn')
check(not any(c[0] == 'BAD_SPRITE_DRAW' for c in calls), 'no invalid sprite draws')

print('[7] skill 2: Abyss Palm (black hole)')
calls.clear(); jeff.set('combo_next', 110); jeff.set('x', 400); enemy.set('x', 540)
call('gml_Object_o_jeff_Alarm_3', jeff.ptr, jeff.ptr)
for t in range(100):
    call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
    call('gml_Object_o_jeff_Draw_0', jeff.ptr, jeff.ptr)
hb = [c for c in calls if c[0] == 'instance_create' and c[1] == 224]
check(len(hb) >= 6, f'black hole hitboxes: {len(hb)}')
check(enemy.get('x') < 540 - 5, f'opponent dragged toward the hole (x 540 -> {enemy.get("x"):.0f})')
drawn = {sprites[c[1]][0] for c in calls if c[0] == 'draw' and c[1] in sprites}
check({'jeff_jf_bh.png', 'jeff_jf_bhring_b.png', 'jeff_jf_bhring_f.png', 'jeff_jf_burst.png', 'jeff_jf_rock.png'} <= drawn, 'black hole core, flame disk (back/front), rocks, detonation drawn')

print('[8] special: Bone Breaker (shield + one skill tap; a full bar waits a moment for a double tap)')
enemy.set('x', 520); jeff.set('x', 400); ectrl.set('plr_hp', 1900)
calls.clear()
ctrl.set('key_defend', 1); ctrl.set('keyp_special', 1); ctrl.set('plr_energy', 100)
call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
check(ctrl.get('keyp_special') == 0, 'skill press held back (no normal skill)')
check(ctrl.get('plr_energy') == 100, 'nothing spent while it waits for a second tap')
for _ in range(17): call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
check(ctrl.get('plr_energy') == 0, 'one tap with the shield held: full energy bar spent once the window closed')
calls.clear(); call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
check(not any(c[0] == 'scr_plr_step' for c in calls), 'framework step paused during special')
ctrl.set('key_defend', 0)
gui_draws = 0
for t in range(14 + 156 + 40):
    calls.clear()
    call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
    call('gml_Object_o_jeff_Draw_64', jeff.ptr, jeff.ptr)
    gui_draws += sum(1 for c in calls if c[0] == 'draw' and c[1] in sprites and sprites[c[1]][0].startswith('jeff_cut_'))
    if t == 5:
        check(abs(jeff.get('x') - 400) > 1, f'Jeff dashes toward the enemy (x={jeff.get("x"):.0f})')
check(gui_draws >= 150, f'cutscene panels drawn on GUI layer: {gui_draws} frames')
check(ectrl.get('plr_hp') == 0, f'enemy HP -> {ectrl.get("plr_hp")}')
check(ctrl.get('can_gethurt') == 1, 'Jeff vulnerable again after the special')
ctrl.set('keyp_special', 0)
calls.clear(); call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
check(any(c[0] == 'scr_plr_step' for c in calls), 'framework step resumes afterwards')

def jstep(n=1, draw=False, gui=False, acc=None):
    for _ in range(n):
        if acc is not None: calls.clear()
        call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
        if draw: call('gml_Object_o_jeff_Draw_0', jeff.ptr, jeff.ptr)
        if gui: call('gml_Object_o_jeff_Draw_64', jeff.ptr, jeff.ptr)
        if acc is not None:
            acc |= jdrawn()
            acc |= {('part', sprites[c[1]][0]) for c in calls if c[0] == 'part' and c[1] in sprites}
            acc |= {('self', sprites[c[1]][0]) for c in calls if c[0] == 'draw_self' and c[1] in sprites}
            if any(c[0] == 'BAD_SPRITE_DRAW' for c in calls): acc.add('BAD_SPRITE_DRAW')
def jdrawn(): return {sprites[c[1]][0] for c in calls if c[0] == 'draw' and c[1] in sprites}
def tap(key, down=2, up=3, **kw):
    ctrl.set(key, 1); jstep(down, **kw); ctrl.set(key, 0); jstep(up, **kw)
enemy.set('sprite_index', spr_id['jeff_hurt.png']); enemy.set('image_index', 0)   # (any loaded sprite: the cinematics draw it)

print('[8b] double-tap shield: blue -> red (the black form, sun sword and sun shield)')
ctrl.set('keyp_special', 0); ctrl.set('key_defend', 0); ctrl.set('key_down', 0); jstep(2)
seen = set()
tap('key_defend', draw=True, acc=seen); tap('key_defend', draw=True, acc=seen)
jstep(40, draw=True, acc=seen)
check(sprites.get(jeff.get('spr_stand'), ('',))[0] == 'jeff_rstand.png' and sprites.get(jeff.get('spr_defend'), ('',))[0] == 'jeff_rdefend.png',
      'red stance: spr_stand / spr_defend = rstand / rdefend')
check(('part', 'jeff_d_power.png') in seen, 'the black form rises from his feet (drawn row by row over the old one)')
check(sprites.get(ctrl.get('spr_face'), ('',))[0] == 'jeff_face_d.png', 'HUD portrait: the black form')
want = {'jeff_js_sword.png', 'jeff_js_shield.png', 'jeff_jd_glow.png', 'jeff_js_swirl.png', 'jeff_js_fist.png'}
check(want <= seen, f'sun sword, sun shield, glowing eyes, swirl and the band of fire drawn (missing: {sorted(want - seen)})')
calls.clear(); jeff.set('sprite_index', spr_id['jeff_rstand.png']); jeff.set('image_index', 0)
call('gml_Object_o_jeff_Draw_0', jeff.ptr, jeff.ptr)
ds = [sprites.get(c[1], ('?',))[0] for c in calls if c[0] == 'draw_self']
check(ds == ['jeff_d_rstand.png'], f'the body is drawn with its black copy: {ds}')
check(jeff.get('sprite_index') == spr_id['jeff_rstand.png'], 'sprite_index restored after drawing (game logic sees the normal sprite)')
jeff.set('sprite_index', spr_id['jeff_hurt.png']); calls.clear(); call('gml_Object_o_jeff_Draw_0', jeff.ptr, jeff.ptr)
check([sprites.get(c[1], ('?',))[0] for c in calls if c[0] == 'draw_self'] == ['jeff_d_hurt.png'], 'every animation has its black copy (hurt)')
check('BAD_SPRITE_DRAW' not in seen, 'no invalid sprite draws')

print('[8c] red combos: sun sword (A) and sun shield (B)')
for start, label, want in ((1, 'A', ['jeff_rs1.png', 'jeff_rs2.png', 'jeff_rs3.png', 'jeff_rs4.png', 'jeff_rs5.png']),
                           (50, 'B', ['jeff_rb1.png', 'jeff_rb2.png', 'jeff_rb3.png', 'jeff_rb4.png'])):
    calls.clear(); jeff.set('combo_next', start)
    call('gml_Object_o_jeff_Alarm_3', jeff.ptr, jeff.ptr)
    seq = []
    for _ in range(len(want)):
        cn = [c for c in calls if c[0] == 'scr_combo_normal']
        seq.append(sprites[int(cn[-1][2][0][1])][0] if cn else sprites.get(int(jeff.get('sprite_index')), ('',))[0])
        calls.clear(); jeff.set('combo_nextcombo', 1)
        call('gml_Object_o_jeff_Alarm_2', jeff.ptr, jeff.ptr)
    check(seq == want, f'attack {label}: {seq}')
    check(ctrl.get('is_attacking') == 0 and jeff.get('combo_next') == -1, f'attack {label}: the finisher ends the combo')
calls.clear(); jeff.set('sprite_index', spr_id['jeff_rs1.png']); jeff.set('image_index', 1)
call('gml_Object_o_jeff_Draw_0', jeff.ptr, jeff.ptr)
check({'jeff_js_trail.png', 'jeff_js_glow.png'} <= jdrawn(), 'the blade blazes on the slashing frame')
jeff.set('sprite_index', spr_id['jeff_rstand.png']); jeff.set('image_index', 0)

print('[8d] red skills: Solar Flare (skill 1), Corona (skill 2)')
seen = set(); jeff.set('x', 400); jeff.set('image_xscale', 1); enemy.set('x', 520)
calls.clear(); jeff.set('combo_next', 100); call('gml_Object_o_jeff_Alarm_3', jeff.ptr, jeff.ptr)
hb = []
for _ in range(90):
    calls.clear(); jstep(1, draw=True)
    hb += [c for c in calls if c[0] == 'instance_create' and c[1] == 224]; seen |= jdrawn()
check(len(hb) >= 4 and min(c[2] for c in hb) > 420, f'Solar Flare: the crescent travels forward, {len(hb)} hits')
check({'jeff_js_wave.png', 'jeff_js_aura.png'} <= seen, 'crescent of sun fire + sun aura drawn')
seen = set(); calls.clear(); jeff.set('combo_next', 110); call('gml_Object_o_jeff_Alarm_3', jeff.ptr, jeff.ptr)
hb = []
for _ in range(60):
    calls.clear(); jstep(1, draw=True)
    hb += [c for c in calls if c[0] == 'instance_create' and c[1] == 224]; seen |= jdrawn()
check(len(hb) >= 2 and min(c[2] for c in hb) < 400 < max(c[2] for c in hb), f'Corona: blasts both sides ({len(hb)} hitboxes)')
check({'jeff_js_burst.png', 'jeff_cin_ring.png'} <= seen, 'the flare and its shock rings drawn')

print('[8e] double-tap skill (full bar): RED BLACK HOLE cinematic, K.O.')
ectrl.set('plr_hp', 1900); ctrl.set('plr_energy', 100); enemy.set('x', 520); jstep(20)
ctrl.set('keyp_special', 1); jstep(1); jstep(3); ctrl.set('keyp_special', 1); jstep(1); ctrl.set('keyp_special', 0)
check(ctrl.get('plr_energy') == 0, 'bar spent on the second tap')
check(ctrl.get('can_gethurt') == 0, 'untouchable during the cinematic')
check(ectrl.get('plr_hp') == 1900, 'no K.O. yet')
seen = set(); hp_at = None
for t in range(CIN_RED := 170):
    jstep(1, draw=True, gui=True, acc=seen)
    if t == 120: hp_at = ectrl.get('plr_hp')
check({'jeff_cin_bg.png', 'jeff_rbh_core.png', 'jeff_rbh_disk_b.png', 'jeff_rbh_disk_f.png', 'jeff_d_meteor.png', 'jeff_d_pose.png',
       'jeff_js_burst.png', 'jeff_cin_ring.png', 'jeff_jf_rock.png', 'jeff_hurt.png'} <= seen,
      'cinematic: red sky, black hole (core + disk), the black form, the opponent pulled in, the burst')
check(hp_at == 1900 and ectrl.get('plr_hp') == 0, f'the K.O. lands as the fight comes back (HP {hp_at} -> {ectrl.get("plr_hp")})')
check(ctrl.get('can_gethurt') == 1, 'Jeff vulnerable again')
check('BAD_SPRITE_DRAW' not in seen, 'no invalid sprite draws')
calls.clear(); jstep(1)
check(any(c[0] == 'scr_plr_step' for c in calls), 'framework step resumes afterwards')

print('[8f] double-tap shield + double-tap skill together: HOLLOW PURPLE cinematic, K.O.')
ectrl.set('plr_hp', 1900); ctrl.set('plr_energy', 100); enemy.set('x', 520); jstep(20)
ctrl.set('key_defend', 1); ctrl.set('keyp_special', 1); jstep(1); ctrl.set('keyp_special', 0); jstep(1)
ctrl.set('key_defend', 0); jstep(3)
ctrl.set('key_defend', 1); ctrl.set('keyp_special', 1); jstep(1); ctrl.set('keyp_special', 0); jstep(1); ctrl.set('key_defend', 0)
check(ctrl.get('plr_energy') == 0, 'bar spent')
seen = set()
for t in range(200): jstep(1, draw=True, gui=True, acc=seen)
check({'jeff_cin_bg.png', 'jeff_hp_orb_b.png', 'jeff_hp_orb_r.png', 'jeff_hp_orb_p.png', 'jeff_hp_nuke.png', 'jeff_d_purple.png', 'jeff_d_pose.png'} <= seen,
      'cinematic: blue + red orbs, merged into purple, flicked, the nuclear blast, the pose')
check(ectrl.get('plr_hp') == 0 and ctrl.get('can_gethurt') == 1, 'K.O., Jeff vulnerable again')
check(sprites.get(jeff.get('spr_stand'), ('',))[0] == 'jeff_rstand.png', 'the shield double tap did not also switch his power')
check('BAD_SPRITE_DRAW' not in seen, 'no invalid sprite draws')

print('[8g] one skill tap with a full bar reaches the game after the window; double-tap shield back to blue')
ctrl.set('plr_energy', 100); jstep(20)
ctrl.set('keyp_special', 1); ctrl.set('key_down', 1); jstep(1); ctrl.set('keyp_special', 0); ctrl.set('key_down', 0)
jstep(16)
check(ctrl.get('keyp_special') == 0, 'held back for the tap window')
jstep(1)
check(ctrl.get('keyp_special') == 1 and ctrl.get('key_down') == 1, 'then handed to the game with down still held (skill 2)')
check(ctrl.get('plr_energy') == 100, 'no finisher')
ctrl.set('keyp_special', 0); ctrl.set('key_down', 0)
seen = set()
tap('key_defend', draw=True, acc=seen); tap('key_defend', draw=True, acc=seen); jstep(40, draw=True, acc=seen)
check(sprites.get(jeff.get('spr_stand'), ('',))[0] == 'jeff_stand.png', 'back to blue: spr_stand = stand')
check(sprites.get(ctrl.get('spr_face'), ('',))[0] == 'jeff_face.png', 'HUD portrait back to white Jeff')
check(('part', 'jeff_power.png') in seen and 'jeff_jf_aura.png' in seen, 'the white form rises back, blue fire returns')
calls.clear(); jeff.set('sprite_index', spr_id['jeff_stand.png']); call('gml_Object_o_jeff_Draw_0', jeff.ptr, jeff.ptr)
check([sprites.get(c[1], ('?',))[0] for c in calls if c[0] == 'draw_self'] == ['jeff_stand.png'] and 'jeff_js_sword.png' not in jdrawn(),
      'white body again, no sword')

print('[9] special without energy does nothing')
ctrl.set('key_defend', 1); ctrl.set('keyp_special', 1); ctrl.set('plr_energy', 40); ectrl.set('plr_hp', 1500)
call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
check(ctrl.get('plr_energy') == 40 and ectrl.get('plr_hp') == 1500, 'no energy spent, enemy untouched')

print('[9b] Jeff homes in on the opponent; as the CPU he uses one of his three finishers')
ctrl.set('key_defend', 0); ctrl.set('keyp_special', 0); ctrl.set('plr_energy', 40)
jeff.set('x', 400); jeff.set('image_xscale', 1); jeff.set('hspeed', 0); enemy.set('x', 480); ectrl.set('plr_hp', 1500)
calls.clear(); jeff.set('combo_next', 1)
call('gml_Object_o_jeff_Alarm_3', jeff.ptr, jeff.ptr)
call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
check(5 < jeff.get('hspeed') < 8, f'jab steps in toward the opponent 80 px away, no long dash (hspeed {jeff.get("hspeed"):.1f})')
for _ in range(6): call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
jeff.set('combo_next', -1); call('gml_Object_o_jeff_Alarm_2', jeff.ptr, jeff.ptr)
jeff.set('x', 400); jeff.set('hspeed', 0); enemy.set('x', 560)
calls.clear(); jeff.set('combo_next', 1)
call('gml_Object_o_jeff_Alarm_3', jeff.ptr, jeff.ptr)
call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
check(abs(jeff.get('hspeed')) < 0.5, f'opponent 160 px away: no lunge at all (hspeed {jeff.get("hspeed"):.1f})')
for _ in range(6): call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
jeff.set('combo_next', -1); call('gml_Object_o_jeff_Alarm_2', jeff.ptr, jeff.ptr)
enemy.set('x', 480)
picked = set()
for trial in range(6):
    ectrl.set('plr_hp', 1500)
    ctrl.set('plr_controller', 2); ctrl.set('keyp_special', 1); ctrl.set('plr_energy', 100)
    calls.clear(); call('gml_Object_o_jeff_Step_0', jeff.ptr, jeff.ptr)
    ctrl.set('keyp_special', 0)
    if ctrl.get('plr_energy') != 0:
        check(False, 'CPU Jeff fired a finisher without holding shield'); break
    gui = set()
    for t in range(14 + 156 + 40): jstep(1, gui=True, acc=gui)
    picked.add('purple' if 'jeff_hp_nuke.png' in gui else 'red hole' if 'jeff_rbh_core.png' in gui else 'bone breaker' if 'jeff_cut_a.png' in gui else '?')
    if not (ectrl.get('plr_hp') == 0 and ctrl.get('can_gethurt') == 1):
        check(False, f'CPU finisher {picked} lands on the player'); break
check(len(picked) >= 2 and '?' not in picked, f'the CPU mixes its finishers: {sorted(picked)}')
ctrl.set('plr_controller', 0); ctrl.set('keyp_special', 0)

print('[10] destroy')
calls.clear(); call('gml_Object_o_jeff_Destroy_0', jeff.ptr, jeff.ptr)
check(('parent_destroy',) in calls, 'parent destroy called')

# ============================== Black Holing Scyther ==========================================
def spr_name(c): return sprites[c[1]][0] if c[0] == 'draw' and c[1] in sprites else None
def drawn_names(): return {spr_name(c) for c in calls if spr_name(c)}

print('[11] Scyther: scr_menu_get_char(1006)')
calls.clear(); rv_write(argrv, 1006.0)
nspr = len(sprites)
call('jeff_get_char', menu.ptr, menu.ptr, ret, 1, argv)
check(menu.get('char_name') == 'Black Holing Scyther' and menu.get('char_obj') == 686, 'name / object 686')
check(sprites.get(menu.get('char_face'), ('',))[0] == 'scyther_face.png', 'portrait card = scyther_face.png')
nsc = len(sprites) - nspr
check(nsc >= 70 and sum(1 for v in sounds.values() if str(v).startswith('scyther_')) == 8, f'loaded {nsc} Scyther sprites, 8 sounds')
check(any(c[0] == 'object_set_sprite' and c[1] == 686 for c in calls), 'object_set_sprite(o_scyther, preview)')

print('[12] Scyther: create + alarm0')
sc_ctrl = new_inst(431); sc_ctrl.set('plr_team', 1); sc_ctrl.set('plr_dmg', 48); sc_ctrl.set('plr_energy', 100); sc_ctrl.set('plr_maxenergy', 100)
for k in ('key_defend', 'keyp_special', 'is_hurt', 'is_fallen', 'is_dead', 'is_onair', 'is_charging'): sc_ctrl.set(k, 0)
scy = new_inst(686); scy.set('x', 400); scy.set('y', 300); scy.set('image_xscale', 1); scy.set('image_alpha', 1)
calls.clear()
call('gml_Object_o_scyther_Create_0', scy.ptr, scy.ptr)
check(('parent_create',) in calls, 'event_inherited (parent create) called')
check(scy.get('stats_hp') == 2250 and scy.get('char_name') == 'Black Holing Scyther', 'stats/name set')
check(sprites.get(scy.get('spr_defend'), ('',))[0] == 'scyther_defend.png', 'spr_defend = scythe guard')
scy.set('parent', sc_ctrl.id)
call('gml_Object_o_scyther_Alarm_0', scy.ptr, scy.ptr)
check(sprites.get(sc_ctrl.get('spr_face'), ('',))[0] == 'scyther_face.png', 'controller spr_face = scyther_face')

def tick(press_next=True, draw=True):
    """one frame: alarms (alarm[2] counts down and fires), Step, Draw, Draw Begin, Draw GUI."""
    a2 = scy.arr.get(('alarm', 2), -1)
    if a2 is not None and a2 > 0:
        a2 -= 1; scy.arr[('alarm', 2)] = a2
        if a2 == 0:
            scy.arr[('alarm', 2)] = -1
            if press_next: scy.set('combo_nextcombo', 1)
            call('gml_Object_o_scyther_Alarm_2', scy.ptr, scy.ptr)
    call('gml_Object_o_scyther_Step_0', scy.ptr, scy.ptr)
    if draw:
        call('gml_Object_o_scyther_Draw_72', scy.ptr, scy.ptr)
        call('gml_Object_o_scyther_Draw_0', scy.ptr, scy.ptr)
        call('gml_Object_o_scyther_Draw_64', scy.ptr, scy.ptr)

sc_ectrl = new_inst(431); sc_ectrl.set('plr_team', 2); sc_ectrl.set('plr_hp', 1900); sc_ectrl.set('is_dead', 0)
foe = new_inst(523); foe.set('x', 470); foe.set('y', 300); foe.set('parent', sc_ectrl.id)

COMBO_A = ['scyther_a1.png', 'scyther_a2.png', 'scyther_thrust.png', 'scyther_a3.png', 'scyther_a4.png']
COMBO_B = ['scyther_b1.png', 'scyther_b2.png', 'scyther_phase.png', 'scyther_b3.png', 'scyther_b4.png']
def prim_ok():
    bad = [c for c in calls if c[0] in ('PRIM_NESTED', 'VERTEX_OUTSIDE', 'PRIM_END_UNOPENED', 'BAD_ALPHA')]
    return not bad and not prim['open'], bad[:3]
def run_chain(start, frames, press=True, track=None):
    calls.clear(); scy.set('combo_next', start); scy.set('hspeed', 0)
    call('gml_Object_o_scyther_Alarm_3', scy.ptr, scy.ptr)
    shown = []
    for _ in range(frames):
        tick(press_next=press)
        nm = sprites.get(int(scy.get('sprite_index')), ('',))[0]
        if not shown or shown[-1] != nm: shown.append(nm)
        if track: track()
        if sc_ctrl.get('is_attacking') == 0: break
    return shown

print('[13] Scyther combo A: Rift Cleave -> Twin Crescent -> Comet Thrust -> Orbit Reap -> Event Horizon Cleave')
scy.set('x', 400); scy.set('image_xscale', 1); foe.set('x', 470)
calls.clear(); scy.set('combo_next', 1); scy.set('hspeed', 0)
call('gml_Object_o_scyther_Alarm_3', scy.ptr, scy.ptr)
tick()
check(scy.get('hspeed') > 5, f'homes in on the opponent 70 px away (hspeed {scy.get("hspeed"):.1f})')
prim['verts'] = 0
shown = ['scyther_a1.png']
for _ in range(200):
    tick()
    nm = sprites.get(int(scy.get('sprite_index')), ('',))[0]
    if shown[-1] != nm: shown.append(nm)
    if sc_ctrl.get('is_attacking') == 0: break
check([s_ for s_ in shown if s_ in COMBO_A] == COMBO_A, f'steps shown: {shown}')
hits = [c for c in calls if c[0] == 'instance_create' and c[1] == 224]
check(len(hits) >= 9, f'hitboxes: {len(hits)} (1 + 2 + 2 + 3 + 1: the cleave hits once, on the slam)')
behind = [c for c in hits if c[2] < scy.get('x') - 10]
check(len(behind) >= 1, 'Orbit Reap also hits behind him')
d = drawn_names()
check({'scyther_rift_v.png', 'scyther_rift_e.png', 'scyther_riftbig_v.png'} <= d, 'every cut tears reality (small + giant tears drawn)')
check({'scyther_arc_rise_b.png', 'scyther_arc_rise_f.png', 'scyther_arc_orbit_b.png', 'scyther_arc_cleave_f.png'} <= d, '3D arcs drawn (back + front layers)')
check({'scyther_orbb.png', 'scyther_orbf.png'} <= d and ({'scyther_wpn0.png', 'scyther_wpn1.png'} & d), 'scythe drawn in hand and twirling in its 3D orbit')
check({'scyther_hitfx.png', 'scyther_bh_debris.png', 'scyther_dash.png'} <= d, 'cut flashes, debris with depth, dash lines drawn')
smear = sum(1 for c in calls if c[0] == 'draw' and c[1] in sprites and sprites[c[1]][0] == 'scyther_smear.png')
noprim = not any(c[0] in ('prim_end', 'prim_begin') for c in calls)
check(smear >= 40 and noprim, f'3D blade trails + rings drawn as sprite quads: {smear} smear segments, no draw_primitive ({noprim})')
check(sc_ctrl.get('is_attacking') == 0 and scy.get('combo_next') == -1, 'finisher ends the combo, is_attacking cleared')
check(not any(c[0] == 'BAD_SPRITE_DRAW' for c in calls), 'no invalid sprite draws')

print('[13b] Event Horizon Cleave: one knockdown on the slam, nothing fires as the tear closes')
scy.set('x', 400); scy.set('image_xscale', 1); scy.set('y', 300); scy.set('vspeed', 0); foe.set('x', 470)
for _ in range(30): tick(press_next=False)
calls.clear(); scy.set('combo_next', 5); scy.set('hspeed', 0)
call('gml_Object_o_scyther_Alarm_3', scy.ptr, scy.ptr)
events = []
for t in range(1, 60):
    n0 = len(calls)
    tick(press_next=False)
    for c in calls[n0:]:
        if c[0] == 'instance_create' and c[1] == 224: events.append((t, 'hit'))
        if c[0] == 'play': events.append((t, 'sound'))
    if sc_ctrl.get('is_attacking') == 0: break
hit_t = [t for t, k in events if k == 'hit']
check(len(hit_t) == 1 and 18 <= hit_t[0] <= 24, f'one hit, on the slam (frames {hit_t})')
check(not [t for t, k in events if t > 30], f'nothing fires after the slam settles (events {[e for e in events if e[0] > 30]})')
check({'scyther_slash.pcm', 'scyther_rip.pcm'} <= {sounds.get(c[1]) for c in calls if c[0] == 'play'},
      'Event Horizon Cleave plays its slash and tear from PCM buffers')

print('[14] Scyther combo B: Crescent Throw -> Spur Vault -> Phase Step -> Dimensional Stitch -> Singular Rend')
scy.set('x', 400); scy.set('image_xscale', 1); foe.set('x', 470)
sides = set()
def side():
    if scy.get('sprite_index') == next(k for k, v in sprites.items() if v[0] == 'scyther_phase.png'):
        sides.add('right' if scy.get('x') > foe.get('x') else 'left')
probe_start, legacy_start = len(blink_queries), len(legacy_placement)
shown = run_chain(50, 360, track=side)
check([s_ for s_ in shown if s_ in COMBO_B] == COMBO_B, f'steps shown: {shown}')
d = drawn_names()
check('scyther_disc.png' in d, 'thrown scythe drawn as a spinning disc')
check(sides == {'left', 'right'}, f'Phase Step blinks through him to both sides: {sorted(sides)}')
check(len(blink_queries) - probe_start == 4 and len(legacy_placement) == legacy_start,
      'Phase Step and Singular Rend query terrain without temporarily moving Scyther')
hits = [c for c in calls if c[0] == 'instance_create' and c[1] == 224]
check(len(hits) >= 14, f'hitboxes: {len(hits)}')
check(sc_ctrl.get('is_attacking') == 0, 'combo B ends cleanly')
ok, bad = prim_ok()
check(ok, f'primitives balanced {bad}')

print('[15] Scyther run attack, crouch and air attacks')
sc_ctrl.set('is_running', 1); scy.set('x', 400); scy.set('image_xscale', 1)
calls.clear(); scy.set('combo_next', 1); scy.set('hspeed', 0)
call('gml_Object_o_scyther_Alarm_3', scy.ptr, scy.ptr)
sc_ctrl.set('is_running', 0)
seen = set(); fast = 0
for _ in range(30):
    tick(press_next=False); seen.add(sprites.get(int(scy.get('sprite_index')), ('',))[0]); fast = max(fast, scy.get('hspeed'))
check('scyther_dashatk.png' in seen and fast >= 10, f'Meteor Dash out of a run (top speed {fast:.0f})')
for k in range(40): tick(press_next=False)
for start, anim in ((10, 'scyther_crouchatk.png'), (60, 'scyther_crouchb.png')):
    calls.clear(); scy.set('combo_next', start); scy.set('image_xscale', 1); scy.set('hspeed', 0)
    call('gml_Object_o_scyther_Alarm_3', scy.ptr, scy.ptr)
    seen = set()
    for _ in range(40):
        tick(press_next=False); seen.add(sprites.get(int(scy.get('sprite_index')), ('',))[0])
    check(anim in seen and any(c[0] == 'instance_create' and c[1] == 224 for c in calls), f'{anim[8:-4]}: shown and hits')
# air A, pressed again -> Sky Splitter dive; air B -> Gravity Drop; landing makes a crater
for start, anims_, press in ((11, ('scyther_airatk.png', 'scyther_airatk2.png'), True), (61, ('scyther_airb.png',), False)):
    calls.clear(); scy.set('combo_next', start); scy.set('image_xscale', 1); sc_ctrl.set('is_onair', 1)
    call('gml_Object_o_scyther_Alarm_3', scy.ptr, scy.ptr)
    seen = set(); landed_at = None
    for f in range(90):
        tick(press_next=press); seen.add(sprites.get(int(scy.get('sprite_index')), ('',))[0])
        if 'scyther_airatk2.png' in seen or start == 61:
            if landed_at is None and scy.get('vspeed') >= 9: landed_at = f + 6
        if landed_at is not None and f >= landed_at: sc_ctrl.set('is_onair', 0)
        if sc_ctrl.get('is_attacking') == 0 and f > 10: break
    crater = sum(1 for c in calls if c[0] == 'instance_create' and c[1] == 224)
    rings = sum(1 for c in calls if c[0] == 'draw' and c[1] in sprites and sprites[c[1]][0] == 'scyther_smear.png')
    check(set(anims_) <= seen and crater >= 2 and rings >= 4, f'{"/".join(a_[8:-4] for a_ in anims_)}: shown, dive + crater hits {crater}, ring segments {rings}')
    check(sc_ctrl.get('is_attacking') == 0, f'{start}: ends after landing')
    sc_ctrl.set('is_onair', 0)

print('[16] Scyther skill 1: Event Horizon')
calls.clear(); scy.set('combo_next', 100); scy.set('x', 400); scy.set('image_xscale', 1); foe.set('x', 540)
call('gml_Object_o_scyther_Alarm_3', scy.ptr, scy.ptr)
for _ in range(120):
    tick(press_next=False)
d = drawn_names()
check({'scyther_bh_core.png', 'scyther_bh_diskb.png', 'scyther_bh_diskf.png', 'scyther_bh_pull.png', 'scyther_bh_burst.png'} <= d, 'black hole: core, disk (back/front), pull, collapse drawn')
check(foe.get('x') < 540 - 5, f'opponent dragged toward the hole (x 540 -> {foe.get("x"):.0f})')
hits = [c for c in calls if c[0] == 'instance_create' and c[1] == 224]
check(len(hits) >= 9, f'black hole hitboxes: {len(hits)}')

print('[17] Scyther skill 2: Void Lance')
calls.clear(); scy.set('combo_next', 110)
call('gml_Object_o_scyther_Alarm_3', scy.ptr, scy.ptr)
for _ in range(100):
    tick(press_next=False)
d = drawn_names()
check({'scyther_vl_iris.png', 'scyther_vl_beam.png', 'scyther_vl_tip.png', 'scyther_vl_nova.png', 'scyther_riftbig_v.png'} <= d, 'aperture tear, iris, beam, tip, nova drawn')

print('[18] Scyther special: SINGULARITY (no K.O.) + the void stage')
DECOR = {}
for l in open(GEN_DIR + '/stage_decor.h'):
    m_ = re.match(r'\s+(\d+),\s+/\* (\w+) \*/', l)
    if m_: DECOR[m_.group(2)] = int(m_.group(1))
bk = new_inst(DECOR['o_map_bk']); bk.set('depth', 900000); bk.set('visible', 1)
tree = new_inst(DECOR['o_tile_tree_1']); tree.set('depth', 300); tree.set('visible', 1)
grass_front = new_inst(DECOR['o_tile_grass_1']); grass_front.set('depth', -50); grass_front.set('visible', 1)
floor_ = new_inst(425); floor_.set('bbox_left', 0); floor_.set('bbox_right', 1499); floor_.set('bbox_top', 300); floor_.set('bbox_bottom', 620)
ledge = new_inst(425); ledge.set('bbox_left', 520); ledge.set('bbox_right', 583); ledge.set('bbox_top', 230); ledge.set('bbox_bottom', 261)
calls.clear(); foe.set('x', 520); scy.set('x', 400); sc_ectrl.set('plr_hp', 1900)
first_new = next_id[0]                         # instances created from here on belong to the special
sc_ctrl.set('key_defend', 1); sc_ctrl.set('keyp_special', 1); sc_ctrl.set('plr_energy', 100)
tick()
check(sc_ctrl.get('plr_energy') == 0 and sc_ctrl.get('keyp_special') == 0, 'full bar spent, skill press consumed')
sc_ctrl.set('key_defend', 0)
cut = hero = 0
for _ in range(40 + 180 + 45):
    tick(press_next=False)
    cut += sum(1 for c in calls if spr_name(c) and spr_name(c).startswith('scyther_cut_'))
    hero += sum(1 for c in calls if spr_name(c) == 'scyther_sp.png' and c[4] > 1.5)   # big = the cutscene hero
    calls_keep = [c for c in calls if c[0] in ('instance_create', 'layer_visible', 'stretched')]
    calls.clear(); calls.extend(calls_keep)
check(cut >= 170, f'cutscene drawn on the GUI layer: {cut} frames')
check(hero >= 30, f'act 3: the rooster drawn live at 2x detail over the panels ({hero} frames)')
check(sc_ectrl.get('plr_hp') == 1900, f'no instant K.O. (HP still {sc_ectrl.get("plr_hp")})')
big = [i for i in insts.values() if i.obj == 224 and i.id >= first_new and (i.get('stats_dmg') or 0) >= 500]
check(len(big) == 1 and big[0].get('can_defend') == 0, f'one huge unblockable hit ({big[0].get("stats_dmg") if big else 0:.0f} dmg)')
hidden = sorted(c[1] for c in calls if c[0] == 'layer_visible' and not c[2])
check(hidden == [1, 3], f'background/tile/asset layers behind the fighters hidden, instance layer + front layer kept: {hidden}')
check(bk.get('visible') == 0 and tree.get('visible') == 0, 'stage backdrop (o_map_bk) and scenery behind the fighters hidden')
check(grass_front.get('visible') == 1, 'scenery in front of the fighters left alone')
calls.clear(); tick()
d = drawn_names()
check(any(c[0] == 'stretched' for c in calls) and {'scyther_void_rocks.png'} <= d, 'void sky and floating rocks drawn')
tops = [c for c in calls if c[0] == 'spritepos' and sprites[c[1]][0] == 'scyther_void_top.png']
fronts = [c for c in calls if c[0] == 'part' and sprites[c[1]][0] == 'scyther_void_floor.png']
far_y = sorted({round(c[2][1]) for c in tops})
check(len(tops) >= 8 and len(fronts) >= 3 and far_y == [216, 286], f'perspective stone slabs on both solids: {len(tops)} top quads, {len(fronts)} front strips, far edges at y {far_y}')
q = [c[2] for c in tops if round(c[2][1]) == 286]
near_w = max(c[4] for c in q) - min(c[6] for c in q); far_w = max(c[2] for c in q) - min(c[0] for c in q)
check(far_w < near_w, f'top face narrows toward the far edge (near {near_w:.0f} px, far {far_w:.0f} px)')
check(sc_ctrl.get('can_gethurt') == 1 and any(c[0] == 'scr_plr_step' for c in calls), 'Scyther back to normal afterwards')

print('[19] Scyther special without a full bar does nothing')
sc_ctrl.set('key_defend', 1); sc_ctrl.set('keyp_special', 1); sc_ctrl.set('plr_energy', 40)
calls.clear(); tick()
check(sc_ctrl.get('plr_energy') == 40, 'no energy spent')
sc_ctrl.set('key_defend', 0); sc_ctrl.set('keyp_special', 0)

print('[20] Scyther as the CPU: uses SINGULARITY when its bar is full')
sc_ctrl.set('plr_controller', 2); sc_ctrl.set('keyp_special', 1); sc_ctrl.set('plr_energy', 60)
calls.clear(); tick()
check(sc_ctrl.get('plr_energy') == 60, 'not with 60 energy (normal skill instead)')
scy.set('x', 400); foe.set('x', 470); sc_ctrl.set('keyp_special', 1); sc_ctrl.set('plr_energy', 100)
calls.clear(); tick()
check(sc_ctrl.get('plr_energy') == 0 and sprites.get(int(scy.get('sprite_index')), ('',))[0] == 'scyther_sp.png', 'CPU fired the special without holding shield')
for _ in range(40 + 180 + 45):
    tick(press_next=False); calls.clear()
check(sc_ctrl.get('can_gethurt') == 1, 'and finished it')
sc_ctrl.set('plr_controller', 0); sc_ctrl.set('keyp_special', 0)

print('[21] Scyther destroy')
calls.clear(); call('gml_Object_o_scyther_Destroy_0', scy.ptr, scy.ptr)
check(('parent_destroy',) in calls, 'parent destroy called')

# ============================== Grey ==========================================================
print('[22] Grey: scr_menu_get_char(1007)')
calls.clear(); rv_write(argrv, 1007.0)
nspr = len(sprites)
call('jeff_get_char', menu.ptr, menu.ptr, ret, 1, argv)
check(menu.get('char_name') == 'Grey' and menu.get('char_obj') == 687, 'name / object 687')
check(sprites.get(menu.get('char_face'), ('',))[0] == 'grey_face.png', 'portrait card = grey_face.png')
ngr = len(sprites) - nspr
check(ngr == 61 and sum(1 for v in sounds.values() if str(v).startswith('grey_')) == 4, f'loaded {ngr} Grey sprites, 4 sounds')
check(any(c[0] == 'object_set_sprite' and c[1] == 687 for c in calls), 'object_set_sprite(o_grey, preview)')

print('[23] Grey: create + alarm0')
for other in (foe, enemy):
    other.set('x', -3000)                                    # earlier opponents out of the way
gr_ctrl = new_inst(431); gr_ctrl.set('plr_team', 1); gr_ctrl.set('plr_dmg', 47); gr_ctrl.set('plr_energy', 100); gr_ctrl.set('plr_maxenergy', 100)
for k in ('key_defend', 'keyp_special', 'is_hurt', 'is_fallen', 'is_dead', 'is_onair', 'is_charging', 'is_running', 'plr_controller'): gr_ctrl.set(k, 0)
grey = new_inst(687); grey.set('x', 400); grey.set('y', 300); grey.set('image_xscale', 1); grey.set('image_alpha', 1)
calls.clear()
call('gml_Object_o_grey_Create_0', grey.ptr, grey.ptr)
check(('parent_create',) in calls, 'event_inherited (parent create) called')
check(grey.get('stats_hp') == 2200 and grey.get('char_name') == 'Grey', 'stats/name set')
check(sprites.get(grey.get('spr_stand'), ('',))[0] == 'grey_m_stand.png' and sprites.get(grey.get('spr_run'), ('',))[0] == 'grey_m_run.png',
      'framework sprites are the invisible state markers')
grey.set('parent', gr_ctrl.id)
call('gml_Object_o_grey_Alarm_0', grey.ptr, grey.ptr)
check(sprites.get(gr_ctrl.get('spr_face'), ('',))[0] == 'grey_face.png', 'controller spr_face = grey_face')
g_ectrl = new_inst(431); g_ectrl.set('plr_team', 2); g_ectrl.set('plr_hp', 1900); g_ectrl.set('is_dead', 0)
gfoe = new_inst(523); gfoe.set('x', 460); gfoe.set('y', 300); gfoe.set('parent', g_ectrl.id)

def gtick(press_next=True, draw=True, gui=False, physics=True):
    a2 = grey.arr.get(('alarm', 2), -1)
    if a2 is not None and a2 > 0:
        a2 -= 1; grey.arr[('alarm', 2)] = a2
        if a2 == 0:
            grey.arr[('alarm', 2)] = -1
            if press_next: grey.set('combo_nextcombo', 1)
            call('gml_Object_o_grey_Alarm_2', grey.ptr, grey.ptr)
    call('gml_Object_o_grey_Step_0', grey.ptr, grey.ptr)
    if physics:
        x = grey.get('x') + (grey.get('hspeed') or 0); y = grey.get('y') + (grey.get('vspeed') or 0); vs = grey.get('vspeed') or 0
        if y < 300: vs += 0.45; gr_ctrl.set('is_onair', 1)
        else: y = 300; vs = 0; gr_ctrl.set('is_onair', 0)
        grey.set('x', x); grey.set('y', y); grey.set('vspeed', vs)
    if draw: call('gml_Object_o_grey_Draw_0', grey.ptr, grey.ptr)
    if gui: call('gml_Object_o_grey_Draw_64', grey.ptr, grey.ptr)

g_strips = []                                            # vertex counts of the primitive strips drawn
GBAD = ('BAD_SPRITE_DRAW', 'PRIM_NESTED', 'VERTEX_OUTSIDE', 'PRIM_END_UNOPENED', 'BAD_ALPHA')
def grun(start, frames=400, press=True, setup=None):
    seen, hits, xs = set(), [], []
    calls.clear(); grey.set('combo_next', start); grey.set('hspeed', 0); g_strips.clear()
    if setup: setup()
    call('gml_Object_o_grey_Alarm_3', grey.ptr, grey.ptr)
    for _ in range(frames):
        n0 = len(calls)
        gtick(press_next=press)
        new = calls[n0:]
        seen |= {sprites[c[1]][0] for c in new if c[0] == 'draw' and c[1] in sprites}
        hits += [c for c in new if c[0] == 'instance_create' and c[1] == 224]
        g_strips.extend(c[1] for c in new if c[0] == 'prim_end')
        if any(c[0] in GBAD for c in new): seen.add('BAD_SPRITE_DRAW')
        xs.append((grey.get('x'), grey.get('image_xscale')))
        if gr_ctrl.get('is_attacking') == 0: break
        calls.clear()
    for _ in range(12): gtick(press_next=False)          # clones / projectiles finish
    return seen, hits, xs

def head_alpha():                                        # Grey's head fill: the disc at G_HEAD_R / 16, normal blend
    a = [c[5] for c in calls if c[0] == 'draw' and c[1] in sprites and sprites[c[1]][0] == 'grey_shape.png'
         and c[2] == 1 and c[3] == 0 and abs(c[4] - 0.38) < 0.006]
    return max(a) if a else None

print('[23b] Grey materialises at the start of the match')
calls.clear(); gtick(press_next=False); a0 = head_alpha()
for _ in range(44): calls.clear(); gtick(press_next=False)
a1 = head_alpha()
check(a0 is not None and a0 < 0.2 and a1 is not None and a1 > 0.99, f'fades in out of pixels: head alpha {a0} -> {a1}')

print('[24] Grey combo A: jab-cross, clone cut, frost rise, fireball flip, fatal glitch')
grey.set('x', 400); grey.set('image_xscale', 1); gfoe.set('x', 455)
seen, hits, xs = grun(1)
check(len(hits) >= 14, f'hitboxes: {len(hits)}')
check({'grey_shape.png', 'grey_sword.png', 'grey_spear.png', 'grey_spike.png', 'grey_fire.png', 'grey_spawn.png',
       'grey_shatter.png', 'grey_arc.png'} <= seen, f'stickman, glitch sword, spear, ice spikes, fireballs, clones, shatter, swing drawn (missing {sorted({"grey_shape.png", "grey_sword.png", "grey_spear.png", "grey_spike.png", "grey_fire.png", "grey_spawn.png", "grey_shatter.png", "grey_arc.png"} - seen)})')
check(any(x > 455 and xsc < 0 for x, xsc in xs), 'Fatal Glitch: teleported behind him and turned round')
check('BAD_SPRITE_DRAW' not in seen, 'no invalid sprite draws, primitives well formed')
check(gr_ctrl.get('is_attacking') == 0 and grey.get('combo_next') == -1, 'the finisher ends the combo')
check({'grey_star.png', 'grey_smoke.png'} <= seen, f'impact stars and fireball smoke drawn (missing {sorted({"grey_star.png", "grey_smoke.png"} - seen)})')
check(len(g_strips) == 0 and 'grey_shape.png' in seen,
      f'ribbon trails / lightning drawn as sprite quads, no draw_primitive ({len(g_strips)} strips)')

print('[25] Grey combo B: roundhouse, twin clone kick, ice lance shatter, meteor axe')
grey.set('x', 400); grey.set('image_xscale', 1); gfoe.set('x', 455)
seen, hits, xs = grun(50)
check(len(hits) >= 8, f'hitboxes: {len(hits)} (the ice shards only hit what they touch)')
check({'grey_spike.png', 'grey_shard.png', 'grey_fireburst.png', 'grey_ring.png', 'grey_spawn.png'} <= seen,
      f'ice lance, shards, fire burst, shock ring, clone drawn (missing {sorted({"grey_spike.png", "grey_shard.png", "grey_fireburst.png", "grey_ring.png", "grey_spawn.png"} - seen)})')
check('BAD_SPRITE_DRAW' not in seen, 'no invalid sprite draws')

print('[26] Grey crouch, air and run attacks')
for start, label, setup in ((10, 'Glitch Sweep Blade', None), (60, 'Frost Slide', None),
                            (11, 'Aerial Glitch Spin', lambda: (grey.set('y', 230), grey.set('vspeed', -3), gr_ctrl.set('is_onair', 1))),
                            (61, 'Phantom Dive', lambda: (grey.set('y', 230), grey.set('vspeed', -3), gr_ctrl.set('is_onair', 1))),
                            (1, 'Glitch Dash (running)', lambda: gr_ctrl.set('is_running', 1))):
    grey.set('x', 380); grey.set('image_xscale', 1); gfoe.set('x', 450)
    seen, hits, xs = grun(start, press=False, setup=setup)
    gr_ctrl.set('is_running', 0)
    check(len(hits) >= 1 and 'BAD_SPRITE_DRAW' not in seen, f'{label}: {len(hits)} hits')
    for _ in range(30): gtick(press_next=False)

print('[26b] Grey: impacts and hit-stop only on blows that land')
def sweep(foe_x):
    grey.set('x', 380); grey.set('image_xscale', 1); gfoe.set('x', foe_x)
    seen, hits, xs = grun(10, press=False)
    for _ in range(30): gtick(press_next=False)
    return len(xs), seen, len(hits)
n_hit, seen_hit, h1 = sweep(450)
n_miss, seen_miss, h2 = sweep(1400)
check(h1 == h2 >= 1, f'same hitboxes either way ({h1} / {h2})')
check('grey_star.png' in seen_hit and 'grey_star.png' not in seen_miss, 'impact star when it lands, none on a whiff')
check(n_hit > n_miss, f'hit-stop only when it lands: {n_hit} frames vs {n_miss} on a whiff')
gfoe.set('x', 450)

print('[26c] Grey air chain: glitch spin -> clone uplink -> data crash, landing with a quake')
grey.set('x', 380); grey.set('image_xscale', 1); gfoe.set('x', 430)
def high_jump(): grey.set('y', 170); grey.set('vspeed', -2); gr_ctrl.set('is_onair', 1)
seen, hits, xs = grun(11, frames=240, setup=high_jump)
check(len(hits) >= 6, f'all three air moves, the uplink clone and the landing hit: {len(hits)} hitboxes')
check({'grey_bolt.png', 'grey_spear.png', 'grey_ring.png', 'grey_shatter.png'} <= seen,
      f'uplink lightning, the spear dive, the landing rings and shatter drawn (missing {sorted({"grey_bolt.png", "grey_spear.png", "grey_ring.png", "grey_shatter.png"} - seen)})')
check('BAD_SPRITE_DRAW' not in seen and gr_ctrl.get('is_attacking') == 0, 'clean, and the attack is over after landing')
for _ in range(30): gtick(press_next=False)
grey.set('x', 380); gfoe.set('x', 430)
def low_jump(): grey.set('y', 292); grey.set('vspeed', 0); gr_ctrl.set('is_onair', 1)
seen, hits, xs = grun(11, frames=120, setup=low_jump)
check('grey_bolt.png' not in seen and gr_ctrl.get('is_attacking') == 0, 'landed before the spin ended: no chain on the ground')
for _ in range(30): gtick(press_next=False)

print('[27] Grey skills: Glitch Axe (launcher), Element Overload')
grey.set('x', 380); grey.set('image_xscale', 1); gfoe.set('x', 430)
first_new = next_id[0]
seen, hits, xs = grun(100, press=False)
for _ in range(30): gtick(press_next=False); seen |= {sprites[c[1]][0] for c in calls if c[0] == 'draw' and c[1] in sprites}; hits += [c for c in calls if c[0] == 'instance_create' and c[1] == 224]; calls.clear()
axe_hb = [i for i in insts.values() if i.obj == 224 and i.id >= first_new]
check(len(hits) == 1 and len(axe_hb) == 1, f'Glitch Axe: one hit ({len(hits)})')
check(axe_hb and axe_hb[0].get('vforce') <= -10 and axe_hb[0].get('can_knock') == 1,
      f'it launches him high and knocks him down (vforce {axe_hb[0].get("vforce") if axe_hb else None})')
check({'grey_axe.png', 'grey_spawn.png', 'grey_arc.png', 'grey_ring.png'} <= seen,
      f'the axe, its materialising, the swing arc and the ring drawn (missing {sorted({"grey_axe.png", "grey_spawn.png", "grey_arc.png", "grey_ring.png"} - seen)})')
check('BAD_SPRITE_DRAW' not in seen and gr_ctrl.get('is_attacking') == 0, 'clean, and the move is over')
grey.set('x', 380); gfoe.set('x', 470)
seen, hits, xs = grun(110, press=False)
for _ in range(40): gtick(press_next=False); seen |= {sprites[c[1]][0] for c in calls if c[0] == 'draw' and c[1] in sprites}; hits += [c for c in calls if c[0] == 'instance_create' and c[1] == 224]; calls.clear()
check(len(hits) >= 12, f'Element Overload: {len(hits)} hits')
check({'grey_spike.png', 'grey_pillar.png', 'grey_spear.png'} <= seen, 'ice prison, fire pillar, spear rain drawn')
check(all(abs(c[2] - 470) < 60 for c in hits), 'all of it lands on the opponent')

print('[28] Grey special: MOONFALL + the lava world')
g_bk = new_inst(DECOR['o_map_bk']); g_bk.set('depth', 900000); g_bk.set('visible', 1)
g_tree = new_inst(DECOR['o_tile_tree_1']); g_tree.set('depth', 300); g_tree.set('visible', 1)
grey.set('x', 400); grey.set('image_xscale', 1); gfoe.set('x', 470); g_ectrl.set('plr_hp', 1900)
for _ in range(20): gtick(press_next=False)
calls.clear()
gr_ctrl.set('key_defend', 1); gr_ctrl.set('keyp_special', 1); gr_ctrl.set('plr_energy', 100)
gtick(gui=True)
gr_ctrl.set('key_defend', 0); gr_ctrl.set('keyp_special', 0)
check(gr_ctrl.get('plr_energy') == 0 and gr_ctrl.get('can_gethurt') == 0, 'bar spent, untouchable')
check(grey.get('depth') == -15000, 'drawn over the HUD')
seen, hits, bad, maxd, maxb, held, hit_t = set(), [], False, 0, 0, True, -1
by_phase = {}
for t in range(1, 521):                                    # MOONFALL is 500 frames
    calls.clear()
    call('gml_Object_o_grey_Draw_72', grey.ptr, grey.ptr)
    gtick(gui=True)
    names = {sprites[c[1]][0] for c in calls if c[0] in ('draw', 'stretched', 'part') and c[1] in sprites}
    seen |= names
    for ph, (a_, b_) in (('ground', (40, 90)), ('space', (120, 236)), ('impact', (242, 370)), ('lava', (420, 500))):
        if a_ <= t < b_: by_phase.setdefault(ph, set()).update(names)
    new_hits = [c for c in calls if c[0] == 'instance_create' and c[1] == 224]
    if new_hits and hit_t < 0: hit_t = t
    hits += new_hits
    bad |= any(c[0] in GBAD for c in calls)
    maxd = max(maxd, sum(1 for c in calls if c[0] in ('draw', 'stretched', 'part', 'prim_end')))
    maxb = max(maxb, sum(1 for c in calls if c[0] == 'blend_switch'))
    if t < 410 and abs(gfoe.get('x') - 470) > 1: held = False
    calls_keep = [c for c in calls if c[0] == 'layer_visible']
    calls.clear(); calls.extend(calls_keep)
check(len(hits) == 1 and 410 <= hit_t <= 416, f'one blow, when it lands back on the ground: {len(hits)} hits at frame {hit_t}')
check({'grey_moon_big.png'} <= by_phase.get('ground', set()), 'the Moon appears in the sky over the battlefield')
check({'grey_earth.png', 'grey_moon_big.png', 'grey_stars.png'} <= by_phase.get('space', set()), f'space: Earth, Moon, stars ({sorted(by_phase.get("space", set()))})')
check({'grey_earth_top.png'} <= seen, 'the horizon crop as the camera clears the atmosphere')
check({'grey_earth_melt.png', 'grey_plume.png', 'grey_glow.png', 'grey_rocks.png'} <= by_phase.get('impact', set()),
      f'impact: melt front, plume, glow, Moon debris ({sorted(by_phase.get("impact", set()))})')
check({'grey_lava_sky.png', 'grey_lava_far.png', 'grey_lava_mid.png', 'grey_lava_crust.png'} <= by_phase.get('lava', set()),
      f'the lava world drawn afterwards ({sorted(by_phase.get("lava", set()))})')
check(not bad, 'no invalid draws or primitives during the special')
check(maxd < 1400, f'draw calls per frame stay bounded (max {maxd})')
check(maxb <= 24, f'blend-mode switches per frame stay few, so draws batch (max {maxb})')
check(held, 'the opponent is held in place until the blow')
check(g_bk.get('visible') == 0 and g_tree.get('visible') == 0, 'the stage backdrop and the scenery behind the fighters hidden')
check(gr_ctrl.get('can_gethurt') == 1 and grey.get('depth') != -15000, 'vulnerable again, depth restored')
calls.clear(); gtick()
check(any(c[0] == 'scr_plr_step' for c in calls), 'framework step resumes afterwards')
calls.clear(); call('gml_Object_o_grey_Draw_72', grey.ptr, grey.ptr)
check({'grey_lava_sky.png', 'grey_lava_crust.png'} <= {sprites[c[1]][0] for c in calls if c[0] in ('draw', 'stretched', 'part') and c[1] in sprites},
      'the lava world stays for the rest of the match')

print('[28b] Grey: a second MOONFALL in the same match starts clean, and lasts 500 frames')
grey.set('x', 400); grey.set('image_xscale', 1); gfoe.set('x', 470); g_ectrl.set('plr_hp', 1900)
for _ in range(10): gtick(press_next=False)
gr_ctrl.set('key_defend', 1); gr_ctrl.set('keyp_special', 1); gr_ctrl.set('plr_energy', 100)
calls.clear(); gtick(gui=True)
gr_ctrl.set('key_defend', 0); gr_ctrl.set('keyp_special', 0)
early_rocks, end_t = 0, -1
for t in range(1, 521):
    calls.clear(); gtick(gui=True)
    if 120 <= t < 150:                                   # space, before the Moon sheds anything this time
        early_rocks += sum(1 for c in calls if c[0] == 'draw' and c[1] in sprites and sprites[c[1]][0] == 'grey_rocks.png')
    if end_t < 0 and gr_ctrl.get('can_gethurt') == 1: end_t = t
check(early_rocks == 0, f'no frozen debris left over from the first MOONFALL ({early_rocks} rock draws)')
check(499 <= end_t <= 501, f'the special lasts 500 frames at 60 fps (over at frame {end_t})')
calls.clear()

print('[28c] Grey bow stance (double-tap shield) + INFERNO ARROW (shield + skill in the stance)')
def drawn_now(): return {sprites[c[1]][0] for c in calls if c[0] in ('draw', 'stretched', 'part') and c[1] in sprites}
grey.set('x', 400); grey.set('image_xscale', 1); gfoe.set('x', 470); g_ectrl.set('plr_hp', 1900)
for _ in range(30): gtick(press_next=False)
def shield_tap(): gr_ctrl.set('key_defend', 1); gtick(press_next=False); gr_ctrl.set('key_defend', 0); gtick(press_next=False)
shield_tap()
for _ in range(30): gtick(press_next=False)
calls.clear(); gtick(press_next=False)
check('grey_bow.png' not in drawn_now(), 'one shield press: no bow')
shield_tap(); shield_tap()
for _ in range(12): gtick(press_next=False)
calls.clear(); gtick(press_next=False)
check('grey_bow.png' in drawn_now(), 'double-tap shield: the bow in his hand')
calls.clear()
gr_ctrl.set('key_defend', 1); gr_ctrl.set('keyp_special', 1); gr_ctrl.set('plr_energy', 100)
gtick(gui=True)
gr_ctrl.set('key_defend', 0); gr_ctrl.set('keyp_special', 0)
check(gr_ctrl.get('plr_energy') == 0 and gr_ctrl.get('can_gethurt') == 0, 'bar spent, untouchable')
first_new = next_id[0]
seen, ph, hits, hit_t, bad, maxd, maxb, end_t = set(), {}, [], -1, False, 0, 0, -1
rig_len, hand_gap = [], []
PH = (('closeup', (40, 120)), ('flight', (136, 176)), ('flash', (178, 186)), ('top', (188, 236)), ('spike', (238, 248)),
      ('cloud', (250, 316)), ('after', (320, 378)))
for t in range(1, 401):
    calls.clear()
    call('gml_Object_o_grey_Draw_72', grey.ptr, grey.ptr)
    gtick(gui=True)
    names = drawn_now(); seen |= names
    for k_, (a_, b_) in PH:
        if a_ <= t < b_: ph.setdefault(k_, set()).update(names)
    nh = [c for c in calls if c[0] == 'instance_create' and c[1] == 224]
    if nh and hit_t < 0: hit_t = t
    hits += nh
    bad |= any(c[0] in GBAD for c in calls)
    maxd = max(maxd, sum(1 for c in calls if c[0] in ('draw', 'stretched', 'part', 'prim_end')))
    maxb = max(maxb, sum(1 for c in calls if c[0] == 'blend_switch'))
    if end_t < 0 and gr_ctrl.get('can_gethurt') == 1: end_t = t
    if 2 <= t < 24 or 50 <= t < 120:                     # the rig: rebuild the line segments' ends
        shape = [c for c in calls if c[0] == 'draw' and c[1] in sprites and sprites[c[1]][0] == 'grey_shape.png' and len(c) > 10]
        def ends(c):                                     # (seg: width 2w, length len + w)
            w = c[8] * 32 / 2
            L, a = (c[4] * 32 - w) / 2, math.radians(-c[9])
            return (c[6] - math.cos(a) * L, c[7] - math.sin(a) * L), (c[6] + math.cos(a) * L, c[7] + math.sin(a) * L)
        if t < 24:                                       # the world: the string (0.8 px) runs to the hand's joint cap
            strs = [ends(c) for c in shape if c[2] == 0 and abs(c[8] * 32 / 2 - 0.8) < 0.02 and c[10] == 215 + 225 * 256 + 240 * 65536]
            caps = [(c[6], c[7]) for c in shape if c[2] == 1]
            if len(strs) == 2 and caps:
                nk = strs[0][1]
                hand_gap.append(min(math.hypot(nk[0] - x_, nk[1] - y_) for x_, y_ in caps))
        else:                                            # the close-up: the arrow shaft (C_LINE, gh * 0.011 thick)
            sh = [c for c in shape if c[2] == 0 and c[10] == 10 + 10 * 256 + 14 * 65536 and abs(c[8] * 32 / 2 - 720 * 0.011) < 0.05]
            if sh: rig_len.append(sh[0][4] * 32 - sh[0][8] * 32 / 2)
hb = [i for i in insts.values() if i.obj == 224 and i.id >= first_new]
check(len(hits) == 1 and 316 <= hit_t <= 320, f'one blow, back on the ground: {len(hits)} hits at frame {hit_t}')
check(hb and hb[0].get('can_defend') == 0 and hb[0].get('can_knock') == 1 and hb[0].get('vforce') <= -10,
      'unblockable, launches and knocks down')
def has(ph_, need): return set(need) <= ph.get(ph_, set())
check(has('closeup', ['grey_ia_sky.png', 'grey_firebow.png', 'grey_fire.png', 'grey_shape.png']), f'close-up: the sky, the bow of fire, the arrow, Grey ({sorted(ph.get("closeup", []))})')
check(has('flight', ['grey_firetrail.png', 'grey_speedring.png', 'grey_ia_hills.png']), f'flight: the fire streak, speed rings, the plain ({sorted(ph.get("flight", []))})')
check(has('top', ['grey_ia_top.png', 'grey_ia_crater.png', 'grey_rocks.png']), f'from above: the ground, the crater, rocks ({sorted(ph.get("top", []))})')
check(has('spike', ['grey_ia_splash.png']), 'the white-out spike')
check(has('cloud', ['grey_ia_cloud.png', 'grey_rocks.png', 'grey_ring.png']), f'the mushroom cloud, rocks, the ground ring ({sorted(ph.get("cloud", []))})')
check(has('after', ['grey_ia_cloud.png', 'grey_bow.png']), 'afterwards: the cloud behind, the bow still in his hand')
check('grey_earth.png' not in seen, 'not MOONFALL')
check(not bad, 'no invalid draws or primitives')
check(maxd < 1400 and maxb <= 24, f'draws / blend switches per frame bounded (max {maxd} / {maxb})')
check(379 <= end_t <= 381, f'the cinematic lasts 380 frames (over at frame {end_t})')
check(len(hand_gap) > 10 and max(hand_gap) < 0.5, f'in the world the string runs to his hand ({len(hand_gap)} frames, max gap {max(hand_gap or [9]):.2f} px)')
check(len(rig_len) > 30 and max(rig_len) / min(rig_len) < 1.09 and all(abs(a_ - b_) / a_ < 0.012 for a_, b_ in zip(rig_len, rig_len[1:])),
      f'the arrow slides back with the hand at one length (only the slow push-in: {min(rig_len or [1]):.0f}..{max(rig_len or [1]):.0f} px)')
calls.clear()
shield_tap(); shield_tap()
for _ in range(12): gtick(press_next=False)
calls.clear(); gtick(press_next=False)
check('grey_bow.png' not in drawn_now(), 'double-tap shield again: the bow is put away')
gr_ctrl.set('key_defend', 1); gr_ctrl.set('keyp_special', 1); gr_ctrl.set('plr_energy', 100)
gtick(gui=True); gr_ctrl.set('key_defend', 0); gr_ctrl.set('keyp_special', 0)
seen = set()
for t in range(1, 521):
    calls.clear(); gtick(gui=True); seen |= drawn_now()
check('grey_earth.png' in seen and 'grey_firebow.png' not in seen, 'out of the stance: MOONFALL again')
calls.clear()

print('[28d] custom characters (the game\'s creator) holding the bow: shield + skill = INFERNO ARROW')
cu_ctrl = new_inst(431)
for k, v in (('plr_team', 1), ('plr_dmg', 40), ('plr_energy', 100), ('plr_maxenergy', 100)): cu_ctrl.set(k, v)
for k in ('key_defend', 'keyp_special', 'is_hurt', 'is_fallen', 'is_dead', 'is_onair', 'plr_controller'): cu_ctrl.set(k, 0)
cust = new_inst(491); cust.set('x', 380); cust.set('y', 300); cust.set('image_xscale', 1); cust.set('parent', cu_ctrl.id)
cust.set('depth', 0); cust.set('spr_charge', 1059)
for k in ('back', 'head', 'feet', 'bottom', 'top', 'design', 'overtop', 'belt', 'arms', 'arms2', 'overall', 'face', 'mask', 'hair', 'hat'):
    cust.set('img_' + k, 1); cust.set('col_' + k, 0x80c0ff)
cust.set('col_body', 0xa0d0ff); cust.set('col_pup', 0); cust.set('img_wp', 5)
for sid in range(1326, 1344): sprites.setdefault(sid, ('s_plr_custom_stand_layer.png', 1, 32, 64))   # the game's own layer sprites
gfoe.set('x', 470); g_ectrl.set('plr_hp', 1900)
def ctick(gui=True):
    call('cust_step', cust.ptr, cust.ptr); call('cust_draw', cust.ptr, cust.ptr)
    if gui: call('cust_draw_gui', cust.ptr, cust.ptr)
calls.clear(); ctick()
check(any(c[0] == 'custom_step' for c in calls) and any(c[0] == 'custom_draw' for c in calls), 'the game\'s own step and draw still run')
cu_ctrl.set('key_defend', 1); cu_ctrl.set('keyp_special', 1); calls.clear(); ctick()
check(cu_ctrl.get('plr_energy') == 100 and any(c[0] == 'custom_step' for c in calls), 'CPU and other controllers retain their ordinary non-bow special')
cust.set('img_wp', 62); glob.set('game_gm', 2); calls.clear(); ctick()
check(cu_ctrl.get('plr_energy') == 100 and any(c[0] == 'custom_step' for c in calls), 'online / LAN: the game\'s own move (no desync for a phone without the mod)')
glob.set('game_gm', 0); calls.clear(); ctick()
cu_ctrl.set('key_defend', 0); cu_ctrl.set('keyp_special', 0)
check(cu_ctrl.get('plr_energy') == 0 and not any(c[0] == 'custom_step' for c in calls), 'the bow: bar spent, the arrow starts instead of the game\'s special')
seen, hits, bad, held, own, layers = set(), [], False, True, 0, set()
for t in range(1, 381):
    calls.clear(); ctick()
    seen |= {sprites[c[1]][0] for c in calls if c[0] in ('draw', 'stretched', 'part') and c[1] in sprites}
    layers |= {c[1] for c in calls if c[0] == 'draw' and 1326 <= c[1] <= 1343}
    hits += [c for c in calls if c[0] == 'instance_create' and c[1] == 224]
    bad |= any(c[0] in GBAD for c in calls)
    own += sum(1 for c in calls if c[0] == 'custom_step')
    if t < 300 and abs(gfoe.get('x') - 470) > 1: held = False
check(len(hits) == 1, f'one unblockable blow: {len(hits)} hits')
check({'grey_ia_sky.png', 'grey_firebow.png', 'grey_ia_cloud.png'} <= seen, f'the cinematic drawn ({sorted(s_ for s_ in seen if "ia_" in s_ or "fire" in s_)})')
check(len(layers) >= 14, f'the close-up draws the character itself, layer by layer ({len(layers)} layer sprites)')
check(not bad, 'no invalid draws')
check(held, 'the opponent held until the blow')
check(own >= 1 and cu_ctrl.get('can_gethurt') == 1 and cust.get('depth') == 0, f'the game\'s step back afterwards, depth restored ({own} steps after)')

print('[28e] Weapon cinematics for the equipped Creator weapon')
sprites[1342] = ('s_plr_custom_stand_wp', 65, 44, 76)
cu_ctrl.set('plr_controller', 1)
for weapon, title, expected_hits in (
    (5, 'Horizon Cleave', 1), (13, 'Crosscut Rush', 2), (60, 'Faultline Smash', 1),
    (37, 'Spiral Snare', 1), (54, 'Piercing Volley', 2), (61, 'Arcane Descent', 1),
    (41, 'Bulwark Breaker', 1), (8, 'Comet Thrust', 1),
):
    cust.set('img_wp', weapon)
    cust.set('image_speed', 0.31)
    cu_ctrl.set('is_attacking', 0)
    cu_ctrl.set('can_gethurt', 1)
    cu_ctrl.set('plr_energy', 100)
    cu_ctrl.set('keyp_special', 1)
    cu_ctrl.set('key_defend', 1)
    calls.clear()
    ctick()
    check(cu_ctrl.get('plr_energy') == 0 and cu_ctrl.get('can_gethurt') == 0,
          f'{title} spends the full mana bar and starts the cutscene')
    hitboxes, caption, shape = [], False, False
    for _ in range(78):
        calls.clear()
        ctick()
        hitboxes += [c for c in calls if c[0:2] == ('instance_create', 224)]
        caption |= ('text_color', title) in calls
        shape |= any(c[0:3] == ('draw', 1342, weapon) for c in calls)
    check(caption and shape and len(hitboxes) == expected_hits and cust.get('depth') == 0 and
          cu_ctrl.get('can_gethurt') == 1 and cu_ctrl.get('is_attacking') == 0,
          f'{title} shows the equipped weapon, creates {expected_hits} hitbox(es), and restores combat state')
cu_ctrl.set('plr_energy', 100)
cu_ctrl.set('keyp_special', 1)
glob.set('game_gm', 2)
calls.clear(); ctick()
check(cu_ctrl.get('plr_energy') == 100 and ('custom_step',) in calls,
      'online uses the native special with the same equipped weapon')
glob.set('game_gm', 0)
ctick()
glob.set('game_freeze', 1)
ctick()
check(cust.get('depth') == 0 and cu_ctrl.get('is_attacking') == 0 and cu_ctrl.get('can_gethurt') == 1,
      'a paused cutscene releases its controller and draw depth')
glob.set('game_freeze', 0)
for weapon in (5, 62):
    calls.clear()
    cust.set('img_wp', weapon)
    cu_ctrl.set('key_defend', 1)
    cu_ctrl.set('keyp_special', 1)
    cu_ctrl.set('plr_energy', 100)
    cu_ctrl.set('can_gethurt', 1)
    cu_ctrl.set('is_attacking', 0)
    ctick()
    check(cu_ctrl.get('can_gethurt') == 0, 'the cinematic pauses ordinary damage')
    call('cust_destroy', cust.ptr, cust.ptr)
    check(cu_ctrl.get('can_gethurt') == 1 and cu_ctrl.get('is_attacking') == 0 and ('parent_destroy',) in calls,
          f'weapon {weapon} releases the surviving controller when its fighter is destroyed')
cu_ctrl.set('key_defend', 0)

print('[29] Grey as the CPU: MOONFALL with a full bar')
gr_ctrl.set('plr_controller', 2); gr_ctrl.set('keyp_special', 1); gr_ctrl.set('plr_energy', 100)
grey.set('x', 400); gfoe.set('x', 470)
calls.clear(); gtick()
gr_ctrl.set('keyp_special', 0)
check(gr_ctrl.get('plr_energy') == 0, 'CPU fired it without holding shield')
for _ in range(520): gtick(); calls.clear()
check(gr_ctrl.get('can_gethurt') == 1, 'and finished it')
gr_ctrl.set('plr_controller', 0)

print('[30] Grey moves about: idle, walk, run, jump (front flip), guard, hurt, knocked down')
states = []
def draws_now():
    return sum(1 for c in calls if c[0] == 'draw' and c[1] in sprites and sprites[c[1]][0] == 'grey_shape.png')
for label, setup in (('idle', lambda: None), ('walk', lambda: (grey.set('hspeed', 3.0), grey.set('sprite_index', grey.get('spr_walk')))),
                     ('run', lambda: (grey.set('hspeed', 8.0), gr_ctrl.set('is_running', 1))),
                     ('jump', lambda: (grey.set('y', 299), grey.set('vspeed', -7), gr_ctrl.set('is_onair', 1))),
                     ('guard', lambda: gr_ctrl.set('key_defend', 1)), ('hurt', lambda: gr_ctrl.set('is_hurt', 1)),
                     ('fallen', lambda: gr_ctrl.set('is_fallen', 1))):
    setup()
    calls.clear(); gtick(physics=label == 'jump')
    n = draws_now()
    states.append((label, n))
    for _ in range(8): calls.clear(); gtick(physics=label == 'jump')
    for k in ('is_running', 'key_defend', 'is_hurt', 'is_fallen'): gr_ctrl.set(k, 0)
    grey.set('hspeed', 0); grey.set('sprite_index', grey.get('spr_stand')); grey.set('y', 300); grey.set('vspeed', 0); gr_ctrl.set('is_onair', 0)
check(all(n >= 40 for _, n in states), f'the stickman is drawn bone by bone in every state: {states}')
calls.clear(); gr_ctrl.set('key_defend', 1); gtick(); gtick()
check('grey_hex.png' in {sprites[c[1]][0] for c in calls if c[0] == 'draw' and c[1] in sprites}, 'guard shows the glitch barrier')
gr_ctrl.set('key_defend', 0)

print('[30b] Grey glitches when hit, crashes when knocked down, is deleted when K.O.')
def drawn_names_g(): return {sprites[c[1]][0] for c in calls if c[0] == 'draw' and c[1] in sprites}
calls.clear(); gr_ctrl.set('is_hurt', 1); gtick(); gtick()
check('grey_glitch.png' in drawn_names_g(), 'hit: a glitch burst')
gr_ctrl.set('is_hurt', 0); gr_ctrl.set('is_fallen', 1)
calls.clear(); gtick(); gtick()
check({'grey_glitch.png', 'grey_ring.png', 'grey_smoke.png'} <= drawn_names_g(), 'knocked down: glitch, a ring, dust')
g_ectrl.set('is_dead', 0); gr_ctrl.set('is_dead', 1)
for _ in range(100): calls.clear(); gtick()
ad = head_alpha()
check(ad is not None and 0.3 < ad < 0.4, f'K.O.: dissolves down to a faint ghost (head alpha {ad})')
gr_ctrl.set('is_dead', 0); gr_ctrl.set('is_fallen', 0)
for _ in range(3): calls.clear(); gtick()
check(head_alpha() is not None and head_alpha() > 0.99, 'back to normal when the round restarts')

print('[30c] Grey at rest: now and then the glitch sword appears, spins and is dismissed')
grey.set('x', 400); grey.set('y', 300); grey.set('vspeed', 0); grey.set('hspeed', 0); gr_ctrl.set('is_onair', 0)
seen, hb = set(), 0
for _ in range(430):
    calls.clear(); gtick(press_next=False)
    seen |= drawn_names_g(); hb += sum(1 for c in calls if c[0] == 'instance_create' and c[1] == 224)
check({'grey_sword.png', 'grey_shatter.png'} <= seen and hb == 0, f'idle flourish drawn, no hitboxes ({hb})')

print('[30d] Grey wins: once every opponent is down he twirls the blade, a clone joins him, the blade shatters')
ctrls = [i for i in insts.values() if i.obj == 431 and i is not gr_ctrl and i.get('plr_team') not in (None, 1)]
saved = [(i, i.get('is_dead')) for i in ctrls]
for i in ctrls: i.set('is_dead', 1)
seen, hb = set(), 0
for _ in range(170):
    calls.clear(); gtick(press_next=False)
    seen |= drawn_names_g(); hb += sum(1 for c in calls if c[0] == 'instance_create' and c[1] == 224)
check({'grey_sword.png', 'grey_spawn.png', 'grey_shatter.png'} <= seen and hb == 0,
      f'victory: blade, clone, shatter; no hitboxes (missing {sorted({"grey_sword.png", "grey_spawn.png", "grey_shatter.png"} - seen)})')
for i, v in saved: i.set('is_dead', v)
for _ in range(10): calls.clear(); gtick(press_next=False)
check('grey_sword.png' not in drawn_names_g(), 'a new round (opponent back up): the victory ends')

print('[30e] Fatal Glitch blinks on the Training floor')
grey.set('x', 400); grey.set('image_xscale', 1); gfoe.set('x', 455)
start_audio = len(buffered_plays)
probe_start, legacy_start = len(blink_queries), len(legacy_placement)
_, _, xs = grun(5, press=False)
check('grey_glitch.pcm' in buffered_plays[start_audio:], 'Fatal Glitch plays its sound from a PCM buffer')
check(any(x > 455 and f < 0 for x, f in xs) and len(blink_queries) == probe_start + 1 and
      len(legacy_placement) == legacy_start, 'Fatal Glitch clears the floor and uses a world-space collision check')

print('[30f] Fatal Glitch blocked by a wall or the edge of the room')
state['blink_solids'] = ((470, 200, 510, 301),)
grey.set('x', 400); grey.set('image_xscale', 1)
_, _, wall = grun(5, press=False)
check(all(x < 455 and f > 0 for x, f in wall) and blink_queries[-1][-1],
      'a solid destination blocks the blink without flipping Grey')
state.pop('blink_solids')
state['blink_width'] = 480
grey.set('x', 400); grey.set('image_xscale', 1)
probe_start = len(blink_queries)
_, _, edge = grun(5, press=False)
check(all(x < 455 and f > 0 for x, f in edge) and len(blink_queries) == probe_start,
      'an out-of-room destination is rejected before querying the engine')
state.pop('blink_width')
state['invalid_blink_bbox'] = True
grey.set('x', 400); grey.set('image_xscale', 1)
probe_start = len(blink_queries)
_, _, invalid = grun(5, press=False)
check(all(x < 455 and f > 0 for x, f in invalid) and len(blink_queries) == probe_start,
      'an invalid built-in collision bound is rejected before querying the engine')
state.pop('invalid_blink_bbox')

print('[31] Grey destroy')
calls.clear(); call('gml_Object_o_grey_Destroy_0', grey.ptr, grey.ptr)
check(('parent_destroy',) in calls, 'parent destroy called')

print('[32] buffered audio')
check(len(buffers) == len(sounds) == 21 and not deleted_buffers,
      'all 21 original effects loaded once and their PCM buffers stayed alive')
check(len(buffered_plays) > 20 and not pitched_effects,
      f'{len(buffered_plays)} buffered plays at recorded pitch')
audio_faults.update({'grey_glitch.pcm': 'missing', 'grey_clone.pcm': 'invalid_size',
                     'grey_ice.pcm': 'create_failed'})
uc.mem_write(BASE + J['g_grey_loaded'], struct.pack('<i', 0))
call('grey_load_assets', menu.ptr)
effects = struct.unpack('<4i', rd(BASE + J['g_grey_snd'], 16))
check(effects[:3] == (203, 467, 177) and sounds.get(effects[3]) == 'grey_crash.pcm',
      'missing, malformed and rejected effects fall back to the original sound bank')
check(deleted_buffers == ['grey_clone.pcm', 'grey_ice.pcm'],
      'only failed allocations are released')

print('[33] combat with live player controllers')
glob.set('game_gm', 1)
glob.set('game_freeze', 0)
match = new_inst(28)
match.set('match_over', 0)
state['typed_instance_find'] = True
call_at(0x3055e50, 0, 0, 1)
human = new_inst(431)
cpu = new_inst(431)
for controller, role, team in [(human, 1, 10), (cpu, 2, 11)]:
    for var, value in dict(plr_hp=900, plr_controller=role, plr_team=team, plr_energy=14,
                           plr_maxenergy=100, can_gethurt=1, can_attack=1, plr_dmg=40).items():
        controller.set(var, value)
body = new_inst(491)
bot = new_inst(523)
body.set('parent', human.id)
bot.set('parent', cpu.id)
bot.set('x', 70)
target = alloc(16)
mask = new_inst(413)
mask.set('obj_parent', human.id)
mask_arg = alloc(16)
rv_write(mask_arg, mask.id)
hit_args = alloc(16)
uc.mem_write(hit_args, struct.pack('<QQ', mask_arg, target))
hit_return = alloc(16)
rv_write(hit_return, None)

def stock_subtract():
    a, b = X(0), X(1)
    rv_write(a, rv_read(a)[1] - rv_read(b)[1])
    ret_x(a)

def stock_recover():
    rv_write(X(0), rv_read(X(0))[1] + sW(1))
HOOKS[BASE + J['stock_add_integer']] = stock_recover

def stock_hit():
    target_instance = resolve(u64(X(4) + 8))
    target_controller = insts[int(target_instance.get('parent'))]
    target_controller.set('plr_hp', target_controller.get('plr_hp') - 37)
    target_controller.set('is_fallen', 1)
    target_instance.set('hspeed', 7)
    target_instance.set('vspeed', -8)
    rv_write(X(2), 1)
    ret_x(X(2))

HOOKS[BASE + J['subtract_rvalue']] = stock_subtract
HOOKS[BASE + J['stock_collision']] = stock_hit
base_step = HOOKS.pop(BASE + ENG['gml_Script_scr_plr_step'])
HOOKS[BASE + J['stock_plr_step']] = base_step
call_at(0x13d1ed4, body.ptr, body.ptr, hit_return, 0, 0)
call_at(0x13d1ed4, bot.ptr, bot.ptr, hit_return, 0, 0)
check(human.get('plr_energy') == 100 and cpu.get('plr_energy') == 14,
      'instant mana refills the live human controller only')
hp_slot = alloc(16)
damage_slot = alloc(16)
victim_ref = alloc(16)
rv_write(hp_slot, 900)
rv_write(damage_slot, 37)
rv_write(victim_ref, cpu.id)
call('combat_subtract', hp_slot, damage_slot, victim_ref, hit_args, 2)
check(rv_read(hp_slot)[1] == 863, 'the stock subtraction runs for a custom fighter hitting a bot')
call_at(0x3055e50, 0, 0, 0x40)
call('combat_subtract', hp_slot, damage_slot, victim_ref, hit_args, 2)
check(rv_read(hp_slot)[1] == 826, 'Infinite HP does not turn an ordinary CPU hit into a one-hit KO')
rv_write(victim_ref, human.id)
call('combat_subtract', hp_slot, damage_slot, victim_ref, hit_args, 2)
check(rv_read(hp_slot)[1] == 826, 'Infinite HP retains its local-player protection')
call('practice_recover_hp', hp_slot, 5, cpu.ptr)
check(rv_read(hp_slot)[1] == 826, 'CPU Training health preserves accumulated hit damage')
call('practice_recover_hp', hp_slot, 5, human.ptr)
check(rv_read(hp_slot)[1] == 831, 'The Training player retains ordinary recovery')
call_at(0x3055e50, 0, 0, 0)

# Absolute Immunity used to use the cached local controller. A live CPU remains hittable.
call_at(0x3055e50, 0, 0, 0x80)
rv_write(target, bot.id)
call_at(0x113b4a0, body.ptr, bot.ptr, hit_return, 2, hit_args)
check(cpu.get('plr_hp') == 863, 'player immunity never swallows a hit on a CPU')
rv_write(target, body.id)
call_at(0x113b4a0, bot.ptr, body.ptr, hit_return, 2, hit_args)
check(human.get('plr_hp') == 900, 'player immunity protects the live local player')

call_at(0x3055e50, 0, 0, 0)
for key in ['key_defend', 'key_down', 'keyp_action2']:
    human.set(key, 1)
call_at(0x13d1ed4, body.ptr, body.ptr, hit_return, 0, 0)
body.set('hspeed', 1)
body.set('vspeed', 0.25)
human.set('is_fallen', 0)
call_at(0x113b4a0, bot.ptr, body.ptr, hit_return, 2, hit_args)
check(human.get('plr_hp') == 863 and human.get('is_fallen') == 1 and
      (body.get('hspeed'), body.get('vspeed')) == (1, 0.25), 'No Knockback preserves damage and the original velocity')
glob.set('game_gm', 2)
call('jeff_frame')
call_at(0x3055e50, 0, 0, 0x1ff)
call_at(0x113b4a0, bot.ptr, body.ptr, hit_return, 2, hit_args)
check(human.get('plr_hp') == 826 and (body.get('hspeed'), body.get('vspeed')) == (7, -8),
      'online executes the ordinary collision and damage even with local switches selected')
glob.set('game_gm', 1)
call('jeff_frame')
call_at(0x3055e50, 0, 0, 0)

print('[34] zombie fighters and toxic break')
for char_id, zombie_object, face, standing in [(1008, 688, 2294, 2296), (1009, 689, 2304, 2306)]:
    rv_write(argrv, char_id)
    call('jeff_get_char', menu.ptr, menu.ptr, ret, 1, argv)
    check(menu.get('char_obj') == zombie_object and menu.get('char_face') == face,
          f'roster entry {char_id} selects object {zombie_object}')
    zombie = new_inst(zombie_object)
    call('zombie_create', zombie.ptr, zombie.ptr)
    check(zombie.get('img_voice') == 0 and zombie.get('current_voice_audio') == -1,
          'stock hit detection may read voice state on silent zombies')
    check(zombie.get('sprite_index') == standing and zombie.get('stats_dmg') > 0, 'zombie create uses the stock sprite with combat stats')
    write_ref(zombie.slot('parent'), INSTANCE_REF, human.id)
    call('zombie_face', zombie.ptr, zombie.ptr)
    check(human.get('spr_face') == face, 'controller HUD receives the zombie face')
    attack_sprite = 2292 if zombie_object == 688 else 2302
    check(zombie.get('image_speed') == 1, 'zombie sprites play at the enemy zombies\' own frame rate')
    zombie.set('parent', human.id)
    for var, value in dict(is_hurt=0, is_onair=0, is_dead=0, is_attacking=0).items():
        human.set(var, value)
    zombie.set('x', 100); zombie.set('y', 200); zombie.set('image_xscale', 1)
    zombie.set('combo_next', 1)
    calls.clear()
    call('zombie_attack', zombie.ptr, zombie.ptr)
    check(not any(c[0] == 'scr_combo_normal' for c in calls) and zombie.get('sprite_index') == attack_sprite and
          zombie.get('image_index') == 0 and zombie.get('alarm', 2) == 24 and human.get('is_attacking') == 1 and
          zombie.get('atk_hit') == 1, 'a zombie attack starts the enemy zombie strike: 24 steps, bite pending')
    zombie.set('image_index', 1.5)
    first = next_id[0]
    call('zombie_step', zombie.ptr, zombie.ptr)
    check(not [i for k, i in insts.items() if k >= first and i.obj == 224 and i.get('sprite_index') == 656],
          'no bite before the strike reaches frame 2')
    zombie.set('image_index', 2)
    first = next_id[0]
    call('zombie_step', zombie.ptr, zombie.ptr)
    bites = [i for k, i in insts.items() if k >= first and i.obj == 224 and i.get('sprite_index') == 656]
    b = bites[0] if len(bites) == 1 else None
    check(b is not None and (b.get('x'), b.get('y')) == (121, 179) and (b.get('xx'), b.get('yy')) == (21, -21) and
          b.get('stats_dmg') == 40 and b.get('can_follow') == 1 and b.get('can_knock') == 1 and
          b.get('vforce') == -4 and b.get('hforce') == 8 and b.get('stats_duration') == 5 and
          b.get('obj_parent') == human.id and zombie.get('hspeed') == 2 and zombie.get('atk_hit') == 0,
          'the bite lands on frame 2 like the enemy zombie\'s: s_mask_hit_16 21 px ahead, knockdown, lunge')
    first = next_id[0]
    zombie.set('image_index', 3)
    call('zombie_step', zombie.ptr, zombie.ptr)
    check(not [i for k, i in insts.items() if k >= first and i.obj == 224 and i.get('sprite_index') == 656],
          'one bite per strike')
    zombie.set('image_xscale', -1); zombie.set('combo_next', 100)
    call('zombie_attack', zombie.ptr, zombie.ptr)
    zombie.set('image_index', 2)
    first = next_id[0]
    call('zombie_step', zombie.ptr, zombie.ptr)
    bites = [i for k, i in insts.items() if k >= first and i.obj == 224 and i.get('sprite_index') == 656]
    check(len(bites) == 1 and bites[0].get('xx') == -25 and bites[0].get('hforce') == -10 and
          bites[0].get('stats_dmg') == 72 and zombie.get('hspeed') == -6,
          'skill 1 is the same bite as a lunge, facing left')
    zombie.set('combo_next', 1)
    call('zombie_attack', zombie.ptr, zombie.ptr)
    human.set('is_hurt', 1)
    zombie.set('image_index', 2)
    first = next_id[0]
    call('zombie_step', zombie.ptr, zombie.ptr)
    check(not [i for k, i in insts.items() if k >= first and i.obj == 224 and i.get('sprite_index') == 656] and
          zombie.get('atk_hit') == 0, 'a zombie hit before its bite frame does not bite')
    human.set('is_hurt', 0)
    zombie.set('combo_next', -1)
    call('zombie_finish_attack', zombie.ptr, zombie.ptr)
    check(human.get('is_attacking') == 0, 'zombie attack recovery clears its attack state')

def toxic_hits(since):
    return [i for k, i in insts.items() if k >= since and i.obj == 224 and i.get('sprite_index') == 659]
glob.set('game_freeze', 1)
zombie.set('cd_toxic_dmg', 1)
hp_before_freeze = cpu.get('plr_hp')
calls.clear()
first = next_id[0]
call('zombie_step', zombie.ptr, zombie.ptr)
check(('scr_plr_step', 0, []) in calls and not toxic_hits(first) and cpu.get('plr_hp') == hp_before_freeze,
      'stock fighter step still runs when the poison cloud is paused')
glob.set('game_freeze', 0)
match.set('match_over', 1)
calls.clear()
call('zombie_step', zombie.ptr, zombie.ptr)
check(('scr_plr_step', 0, []) in calls and not toxic_hits(first),
      'the live match controller stops poison after a match ends')
match.set('match_over', 0)

hp = cpu.get('plr_hp')
first = next_id[0]
call('zombie_step', zombie.ptr, zombie.ptr)
t = toxic_hits(first)
check(len(t) == 1 and (t[0].get('x'), t[0].get('y')) == (100, 179) and t[0].get('image_xscale') == 3 and
      abs(t[0].get('stats_dmg') - 40 / 6) < 1e-9 and t[0].get('stuntime') == 3 and t[0].get('stats_duration') == 2 and
      t[0].get('can_follow') == 0 and t[0].get('obj_parent') == human.id and zombie.get('cd_toxic_dmg') == 15,
      'the toxic cloud lets off the enemy toxic zombie\'s poison hit (s_mask_hit_32 x3, a sixth, 3-step stun)')
first = next_id[0]
for _ in range(14):
    call('zombie_step', zombie.ptr, zombie.ptr)
dust = [i for k, i in insts.items() if k >= first and i.obj == 163]
check(not toxic_hits(first) and dust and all(i.get('sprite_index') == 483 and i.get('col') == 65280 and
      i.get('image_alpha') == 0.1 and abs(i.get('x') - 100) <= 36 and 170 <= i.get('y') <= 194 for i in dust),
      'between poison hits the toxic zombie trails the enemy\'s green dust')
call('zombie_step', zombie.ptr, zombie.ptr)
check(len(toxic_hits(first)) == 1 and cpu.get('plr_hp') == hp, 'the cloud bites every 15 steps through the stock hit')
zombie.set('image_xscale', 1); zombie.set('combo_next', 110)
call('zombie_attack', zombie.ptr, zombie.ptr)
zombie.set('image_index', 2)
first = next_id[0]
call('zombie_step', zombie.ptr, zombie.ptr)
burst = [i for i in toxic_hits(first) if i.get('image_xscale') == 4.5]
check(len(burst) == 1 and burst[0].get('stuntime') == 24 and
      len([i for k, i in insts.items() if k >= first and i.obj == 163]) >= 14,
      'the toxic zombie\'s savage bite lets the whole cloud off at once')
zombie.set('combo_next', -1)
call('zombie_finish_attack', zombie.ptr, zombie.ptr)

groaner = new_inst(688)
call('zombie_create', groaner.ptr, groaner.ptr)
groaner.set('parent', human.id)
groaner.set('audio_voice_cd', 0)
calls.clear()
for _ in range(1500):
    call('zombie_step', groaner.ptr, groaner.ptr)
groans = [c[1] for c in calls if c[0] == 'play']
check(groans and all(474 <= g <= 479 for g in groans) and len(groans) < 20,
      'playable zombies groan now and then like the enemy zombies')
bot.set('x', 55)
human.set('breakcombo_charge', 10)
human.set('key_defend', 1)
human.set('keyp_down', 1)
human.set('is_hurt', 1)
call('creator_step_before', body.ptr)
check(human.get('breakcombo_charge') == 0 and human.get('is_hurt') == 0, 'toxic break spends a full combo-break meter and escapes hitstun')
call('creator_step_before', body.ptr)
check(cpu.get('plr_hp') == hp - 14, 'the combo break emits a damage pulse')

print('[34b] blood on landed hits (local fights only) and the online guard')
for z in [i for i in insts.values() if i.obj in (688, 689)]:
    z.set('x', 900)
cpu.set('plr_child', bot.id); cpu.set('plr_maxhp', 900)
human.set('plr_child', body.id)
body.set('x', 40); body.set('y', 300); bot.set('x', 60); bot.set('y', 300)
call('blood_draw', match.ptr, match.ptr)
rv_write(hp_slot, 900); rv_write(damage_slot, 60); rv_write(victim_ref, cpu.id)
call('combat_subtract', hp_slot, damage_slot, victim_ref, hit_args, 2)
check(rv_read(hp_slot)[1] == 840, 'blood never changes the damage dealt')
calls.clear()
call('blood_draw', match.ptr, match.ptr)
rects = [c for c in calls if c[0] == 'rect']
reds = [c[1] for c in calls if c[0] == 'colour' and c[1] != 0xffffff]
check(len(rects) >= 20 and reds and all((r & 0xff) >= 90 and ((r >> 8) & 0xff) <= 40 and (r >> 16) <= 40 for r in reds),
      'a landed hit sprays red droplets')
for _ in range(8):
    call('blood_draw', match.ptr, match.ptr)
calls.clear()
call('blood_draw', match.ptr, match.ptr)
xs = [c[1] for c in calls if c[0] == 'rect']
check(xs and sum(xs) / len(xs) > 64, 'the spray flies away from the attacker')
for _ in range(70):
    call('blood_draw', match.ptr, match.ptr)
calls.clear()
call('blood_draw', match.ptr, match.ptr)
stains = [c for c in calls if c[0] == 'rect' and c[2] == c[4] and 296 <= c[2] <= 303]
check(stains, 'droplets splat into stains on the floor')
glob.set('game_freeze', 1)
calls.clear()
call('blood_draw', match.ptr, match.ptr)
frozen = sorted(c[1:] for c in calls if c[0] == 'rect')
calls.clear()
call('blood_draw', match.ptr, match.ptr)
check(frozen and frozen == sorted(c[1:] for c in calls if c[0] == 'rect'), 'paused fights hold the blood still')
glob.set('game_freeze', 0)
state['test_room'] = 5
calls.clear()
call('blood_draw', match.ptr, match.ptr)
check(not [c for c in calls if c[0] == 'rect'], 'a new room starts clean')
state.pop('test_room')
call('blood_draw', match.ptr, match.ptr)
call('combat_subtract', hp_slot, damage_slot, victim_ref, hit_args, 2)
glob.set('game_gm', 2)
call('combat_subtract', hp_slot, damage_slot, victim_ref, hit_args, 2)
calls.clear()
call('blood_draw', match.ptr, match.ptr)
check(not [c for c in calls if c[0] in ('rect', 'colour')], 'online: no blood is drawn and what was there is dropped')
glob.set('game_gm', 1)
calls.clear()
call('blood_draw', match.ptr, match.ptr)
check(not [c for c in calls if c[0] == 'rect'], 'online hits never queued blood for later')
call('combat_subtract', hp_slot, damage_slot, victim_ref, hit_args, 2)
calls.clear()
call('blood_draw', human.ptr, human.ptr)
check(not [c for c in calls if c[0] == 'rect'], 'with a match controller the fighters\' controllers leave the blood to it')
del insts[match.id]; del by_ptr[match.ptr]
first_controller = next(i for i in insts.values() if i.obj == 431)
calls.clear()
call('blood_draw', cpu.ptr, cpu.ptr)
check(first_controller is not cpu and not [c for c in calls if c[0] == 'rect'], 'without one, only the first controller draws')
calls.clear()
call('blood_draw', first_controller.ptr, first_controller.ptr)
check([c for c in calls if c[0] == 'rect'], 'modes without a match controller still bleed')
insts[match.id] = match; by_ptr[match.ptr] = match

check(call('online_mode') == 0, 'a local fight is not online')
online_ctl = new_inst(36)
check(call('online_mode') == 1, 'an online match controller marks the match online even if game_gm says otherwise')
call_at(0x3055e50, 0, 0, 0x41)
call('jeff_frame')
rv_write(hp_slot, 900); rv_write(victim_ref, human.id)
call('combat_subtract', hp_slot, damage_slot, victim_ref, hit_args, 2)
check(rv_read(hp_slot)[1] == 840 and call('local_cheat_enabled', 1) == 0,
      'with the online controller present the local cheats are off')
calls.clear()
call('blood_draw', match.ptr, match.ptr)
check(not [c for c in calls if c[0] == 'rect'], 'and there is no blood')
del insts[online_ctl.id]; del by_ptr[online_ctl.ptr]
call('jeff_frame')
check(call('online_mode') == 0 and call('local_cheat_enabled', 1) == 1, 'local again once it is gone')
call_at(0x3055e50, 0, 0, 0)
call('jeff_frame')
rv_write(victim_ref, cpu.id)

print('[34c] impact frames: the finisher of a full combo')
IMP = BASE + J['g_imp']
def imp_state(): return struct.unpack('<i', uc.mem_read(IMP, 4))[0]
def imp_field(off, fmt='<i'): return struct.unpack(fmt, uc.mem_read(IMP + off, struct.calcsize(fmt)))[0]
state['cam'] = (260.0, 196.0, 120.0, 60.0)               # small, so the emulated composition stays quick
glob.set('game_gm', 1.0); glob.set('game_freeze', 0); call_at(0x3055e50, 0, 0, 0); call('jeff_frame')
human.set('plr_child', body.id); cpu.set('plr_child', bot.id); cpu.set('plr_maxhp', 900); human.set('plr_maxhp', 900)
body.set('x', 300); body.set('y', 250); bot.set('x', 340); bot.set('y', 250)
for c in (human, cpu): c.set('is_hurt', 0); c.set('is_onair', 0); c.set('is_fallen', 0)
def land(knock=False, reeling=True, damage=40, hp=900, attacker=None, color=0x2828dc, frames=12):
    hb = new_inst(224)
    hb.set('obj_parent', (attacker or human).id); hb.set('can_knock', 1 if knock else 0)
    hb.set('vforce', -4 if knock else -1); hb.set('hforce', 5); hb.set('hit_color', color)
    hb.set('x', 336); hb.set('y', 222)
    cpu.set('is_hurt', 1 if reeling else 0)
    call('impact_hit_begin', hb.ptr, bot.ptr)
    rv_write(hp_slot, hp); rv_write(damage_slot, damage); rv_write(victim_ref, cpu.id)
    call('combat_subtract', hp_slot, damage_slot, victim_ref, hit_args, 2)
    call('impact_hit_end')
    for _ in range(frames): call('jeff_frame')
    return hb
def gui(host=None):
    calls.clear(); call('impact_gui', (host or match).ptr, (host or match).ptr); return list(calls)

land(reeling=False); land(); land(knock=False)
check(imp_state() == 0, 'three plain hits are not a finished combo')
land(reeling=False); land(); land(knock=True)
check(imp_state() == 1, 'two hits closed by a knockdown, the victim reeling throughout: a finisher')
c = gui(human)
check(not c and imp_state() == 1, 'a fighter controller leaves it to the match controller')
c = gui()
check(('rect', 0, 0, 1280, 720) in c and ('app_surface', True) in c and ('play', 13.0) in c and
      any(x[0] == 'play' and x[1] in (162.0, 163.0) for x in c) and imp_state() == 2,
      'the hit frame: a white flash, application_surface on, the strong-hit and impact sounds')
c = gui()
created = [x for x in c if x[0] == 'surface_create']
targets = [x for x in c if x[0] in ('set_target', 'reset_target')]
evs = [x for x in c if x[0] == 'event_perform']
sets = [x for x in c if x[0] == 'buffer_set_surface']
check(len(created) == 3 and all((x[2], x[3]) == (120, 60) for x in created),
      f'three surfaces the camera\'s size ({created[:1]})')
check(len(targets) % 2 == 0 and not surf_stack and gpu_depth[0] == 0 and not any(x[0].startswith('BAD') for x in c),
      'every surface target and GPU state pushed is popped again')
check(('surface_stretched', app_surf['id'], 120.0, 60.0) in c, 'the kept frame is copied, shrunk to the camera')
check(sorted(x[1] for x in evs) == sorted([body.id, bot.id]) and all(x[2:] == (8, 0) for x in evs) and
      c.count(('camera_apply',)) == 2, 'attacker and victim drawn alone through the camera by their own Draw events')
check(len(sets) == 3 and ('app_surface', False) in c and not app_surf['enabled'] and imp_state() == 3,
      f'three frames uploaded, application_surface switched back off, playing '
      f'({len(sets)} {imp_state()} {[x[0] for x in c if x[0] not in ("rect", "colour")][-14:]})')
w, h = 120, 60
outs = [bytes(surfaces[x[2]]['px']) for x in sets]
from PIL import Image
for nm, px in zip(('negative', 'inkA', 'inkB'), outs):
    Image.frombytes('RGBA', (w, h), px).save(os.path.join(GEN_DIR, f'impact_{nm}.png'))
def share(px, pred):
    n = len(px) // 4; return sum(1 for k in range(0, len(px), 4 * 7) if pred(px[k], px[k + 1], px[k + 2])) / (n / 7)
dark_ink = share(outs[1], lambda r, g, b: r + g + b < 160)
white_ink = share(outs[1], lambda r, g, b: r > 240 and g > 240 and b > 240)
accent_ink = share(outs[1], lambda r, g, b: r > 200 and g < 80 and b < 80)
bright_neg = share(outs[0], lambda r, g, b: r + g + b > 500)
check(0.45 < dark_ink < 0.95 and 0.03 < white_ink < 0.5 and accent_ink > 0.002 and outs[1] != outs[2],
      f'ink frame: dark ground, white lines and burst, the hit colour; the two ink frames differ '
      f'({dark_ink:.2f} {white_ink:.2f} {accent_ink:.3f})')
check(bright_neg > 0.4, f'the first frame is the negative ({bright_neg:.2f} bright)')
d0 = [x for x in c if x[0] == 'draw_surface_ext']
check(len(d0) == 1 and d0[0][1] == sets[0][2] and d0[0][6] == 1.0 and abs(d0[0][4] - 1280 / 120) < 0.01,
      f'the negative shows first, full screen ({d0})')
dur = imp_field(8)
check(16 <= dur <= 22, f'a plain finisher lasts 16-22 frames at 60 fps, 0.27-0.37 s ({dur})')
seen, alphas, texts, scales = [], [], [], []
for t in range(1, dur + 3):
    c = gui()
    ds = [x for x in c if x[0] == 'draw_surface_ext']
    if ds: seen.append(ds[0][1]); alphas.append(ds[0][6]); scales.append((ds[0][4], ds[0][5]))
    texts += [x[1] for x in c if x[0] == 'text_tf']
check(scales and all(abs(a - 1280 / 120) < 0.01 and abs(b - 720 / 60) < 0.01 for a, b in scales),
      'the camera stays put: the whole view at one scale, no close-up or zoom')
check(imp_state() == 0 and len(seen) == dur - 1 and not app_surf['enabled'] and gpu_depth[0] == 0,
      f'it plays for {dur} frames and ends with application_surface off')
check(len(set(seen[1:6])) == 2 and alphas[-1] < 0.2 and all(a == 1.0 for a in alphas[:dur - 9]) and
      all(alphas[k] >= alphas[k + 1] for k in range(dur - 9, len(alphas) - 1)),
      'the ink frames alternate, then it fades out')
check('3 HITS' in texts and 'K.O.' not in texts, 'the combo\'s hit count shows')
glob.set('deltatime', 2.0)                       # a phone running at 30 fps: the game's own delta time
land(reeling=False); land(knock=False); land(knock=True, frames=80)
gui(); gui()
n30 = 1
while imp_state() == 3 and n30 < 200: gui(); n30 += 1
check(imp_state() == 0 and n30 <= imp_field(8) // 2 + 2, f'at 30 fps it lasts the same time: {n30} frames for {imp_field(8)} at 60')
glob.set('deltatime', 1.0)

hp_before = cpu.get('plr_hp')
land(reeling=False); land(knock=False); land(knock=True, frames=80)
check(imp_state() == 1, 'and the next full combo gets its own')
for _ in range(3): gui()
for _ in range(dur + 40): gui()
check(imp_state() == 0, 'played out')
land(reeling=False); land(); 
for _ in range(80): call('jeff_frame')
land(knock=True)
check(imp_state() == 0, 'a combo that dropped (too slow) does not count')
land(reeling=False); land(reeling=False); land(knock=True, reeling=False)
check(imp_state() == 0, 'hits the victim was not reeling from are no combo')
land(reeling=False); land(hp=900, damage=40); land(knock=False, damage=50, hp=40)
check(imp_state() == 1 and imp_field(48, '<B') == 1, 'a KO ending a run of hits is a finisher (marked KO)')
c = gui()
check(('play', 464.0) in c, 'a KO sounds the game\'s own KO impact')
gui(); texts = []
for _ in range(20): texts += [x[1] for x in gui() if x[0] == 'text_tf']
check('K.O.' in texts, 'and says K.O.')
for _ in range(80): gui()
check(imp_state() == 0, 'done')

call_at(0x3055e50, 0, 0, 0x400); call('jeff_frame')
land(reeling=False); land(); land(knock=True)
check(imp_state() == 0, 'Impact Frames switched off: nothing')
call_at(0x3055e50, 0, 0, 0); call('jeff_frame')
land(reeling=False); land(); land(knock=True)
check(imp_state() == 1, 'on again')
gui()
call_at(0x3055e50, 0, 0, 0x400)
gui()
check(imp_state() == 0 and not app_surf['enabled'], 'switching it off mid-way stops it and puts application_surface back')
call_at(0x3055e50, 0, 0, 0); call('jeff_frame')
land(reeling=False); land(); land(knock=True)
gui()
state['test_room'] = 7
gui()
check(imp_state() == 0 and not app_surf['enabled'], 'a new room cancels it, application_surface back off')
state.pop('test_room')
glob.set('game_gm', 2.0); call('jeff_frame')
land(reeling=False); land(); land(knock=True)
check(imp_state() == 0, 'online: no impact frames')
glob.set('game_gm', 1.0); call('jeff_frame')

call_at(0x3055e50, 0, 0, 0x200); call('jeff_frame')
call('blood_draw', match.ptr, match.ptr)
rv_write(hp_slot, 900); rv_write(damage_slot, 80); rv_write(victim_ref, cpu.id)
call('combat_subtract', hp_slot, damage_slot, victim_ref, hit_args, 2)
calls.clear(); call('blood_draw', match.ptr, match.ptr)
check(not [x for x in calls if x[0] == 'rect'], 'Blood switched off: no blood')
call_at(0x3055e50, 0, 0, 0); call('jeff_frame')
call('combat_subtract', hp_slot, damage_slot, victim_ref, hit_args, 2)
calls.clear(); call('blood_draw', match.ptr, match.ptr)
check(len([x for x in calls if x[0] == 'rect']) > 30, 'on again: a heavy hit sprays plenty')
cpu.set('plr_hp', 900); human.set('plr_hp', 900)
for c_ in (human, cpu): c_.set('is_hurt', 0)
state.pop('cam')

state['test_room'] = 92
cpu.set('plr_hp', 1e30)
cpu.set('plr_maxhp', 1e30)
bot.set('stats_hp', 1850)
call_at(0x13d1ed4, bot.ptr, bot.ptr, hit_return, 0, 0)
rv_write(target, bot.id)
call_at(0x113b4a0, body.ptr, bot.ptr, hit_return, 2, hit_args)
check(cpu.get('plr_hp') == 1813 and cpu.get('plr_maxhp') == 1850,
      'oversized training HP is replaced by usable match HP and can decrease')
state.pop('test_room')

print('[34d] Emerald Bot Mk-III: its own fighter (emerald.c)')
rv_write(argrv, 1011)
calls.clear()
call('jeff_get_char', menu.ptr, menu.ptr, ret, 1, argv)
em_loaded = {v[0] for v in sprites.values() if str(v[0]).startswith('emerald_')}
check(menu.get('char_name') == 'Emerald Bot' and menu.get('char_title') == 'Jade Sentinel Mk-III' and
      menu.get('char_obj') == 690 and sprites.get(int(menu.get('char_face')), ('',))[0] == 'emerald_bot_face.png',
      'roster entry: name, title, object 690 and its own face card')
check(len(em_loaded) == 90 and sum(1 for v in sounds.values() if str(v).startswith('emerald_')) == 12,
      f'its 31 strips, their 31 OVERDRIVE twins, 27 effects + the face, and 12 sounds loaded ({len(em_loaded)})')
check(any(c[0] == 'object_set_sprite' and c[1] == 690 for c in calls), 'the select preview is its stand strip')
glob.set('game_gm', 2.0)
calls.clear(); call('jeff_get_char', menu.ptr, menu.ptr, ret, 1, argv)
check(calls and calls[0] == ('mod_get_char', 1), 'online: no Emerald Bot entry')
glob.set('game_gm', 1.0)

def em_name(v): return sprites.get(int(v), ('',))[0] if isinstance(v, (int, float)) else None
em_ctrl = new_inst(431)
for k, v in (('plr_team', 1), ('plr_dmg', 64), ('plr_energy', 100), ('plr_maxenergy', 100), ('plr_controller', 1),
             ('can_gethurt', 1), ('can_move', 1), ('can_attack', 1)):
    em_ctrl.set(k, v)
for k in ('key_defend', 'keyp_special', 'is_hurt', 'is_fallen', 'is_dead', 'is_onair', 'is_attacking',
          'is_airattacking', 'is_defending'):
    em_ctrl.set(k, 0)
em = new_inst(690); em.set('x', 3000); em.set('y', 300); em.set('image_xscale', 1); em.set('depth', -10)
calls.clear()
call('emerald_create', em.ptr, em.ptr)
check(('parent_create',) in calls and em.get('stats_hp') == 3400 and em.get('stats_dmg') == 64 and
      em.get('char_name') == 'Emerald Bot' and em.get('img_voice') == 0, 'create: inherited, Mk-II stats, a complete hit state')
EM_STATES = dict(spr_stand='stand', spr_walk='walk', spr_run='run', spr_jump='jump', spr_fall='fall',
                 spr_crouch='crouch', spr_defend='guard', spr_hurt='hurt', spr_hurtup='hurtup',
                 spr_hurtdown='hurtdown', spr_fallen='fallen', spr_charge='charge')
check(all(em_name(em.get(k)) == f'emerald_bot_{v}.png' for k, v in EM_STATES.items()), 'every state has its own strip')
check(all(sprites[int(em.get(k))][2:] == (56, 88) for k in EM_STATES), 'strips share the feet origin (56, 88)')
em.set('parent', em_ctrl.id); em_ctrl.set('plr_child', em.id)
em.set('leavecombo_penaltytime', 8)                       # (the parent's Create sets it in the game)
state['cam'] = (2700.0, 150.0, 600.0, 300.0)              # the camera around this fight
call('emerald_face', em.ptr, em.ptr)
check(em_name(em_ctrl.get('spr_face')) == 'emerald_bot_face.png', 'its HUD face')

em_foe_ctrl = new_inst(431)
for k, v in (('plr_team', 2), ('plr_hp', 3000), ('is_dead', 0), ('can_move', 1), ('can_attack', 1), ('can_gethurt', 1)):
    em_foe_ctrl.set(k, v)
em_foe = new_inst(523); em_foe.set('x', 3070); em_foe.set('y', 300); em_foe.set('parent', em_foe_ctrl.id)
EM_FLOOR = 300.0
def em_motion():
    """the engine's motion after Step: hspeed / vspeed move it; a floor at y 300; ground friction"""
    x, y = em.get('x'), em.get('y')
    hs, vs = em.get('hspeed') or 0, em.get('vspeed') or 0
    x += hs; y += vs
    if y < EM_FLOOR:
        em_ctrl.set('is_onair', 1); vs += 0.45
    else:
        if em_ctrl.get('is_onair') == 1: hs = 0
        y = EM_FLOOR; vs = min(vs, 0) if vs < 0 else 0; em_ctrl.set('is_onair', 0)
        hs = 0
    em.set('x', x); em.set('y', y); em.set('hspeed', hs); em.set('vspeed', vs)
def em_tick(press_next=True, draw=True):
    a2 = em.arr.get(('alarm', 2), -1)
    if a2 is not None and a2 > 0:
        a2 -= 1; em.arr[('alarm', 2)] = a2
        if a2 == 0:
            em.arr[('alarm', 2)] = -1
            if press_next: em.set('combo_nextcombo', 1)
            call('emerald_alarm2', em.ptr, em.ptr)
    call('emerald_step', em.ptr, em.ptr)
    em_motion()
    if draw:
        call('emerald_draw', em.ptr, em.ptr)
        call('emerald_gui', em.ptr, em.ptr)
def is_support(h): return h.get('sprite_index') == 658 and abs(h.get('image_xscale') - 0.9) < 1e-5
def em_hits(since=0, support=False):
    """its hitboxes since an id; the drones' own fire (a smaller bolt, it comes on its own) apart"""
    return [insts[k] for k in sorted(insts) if k >= since and insts[k].obj == 224 and is_support(insts[k]) == support]
def em_reset(x=3000, foe_x=3070):
    em.set('x', x); em.set('y', EM_FLOOR); em.set('hspeed', 0); em.set('vspeed', 0); em.set('image_xscale', 1)
    em_ctrl.set('is_onair', 0); em_ctrl.set('is_attacking', 0); em_ctrl.set('is_hurt', 0); em_ctrl.set('is_fallen', 0)
    em.arr[('alarm', 2)] = -1; em.set('combo_next', -1); em.set('combo_nextcombo', 0)
    em_foe.set('x', foe_x); em_foe.set('y', EM_FLOOR)
def em_chain(start, frames=160, press=True, track=None):
    calls.clear(); em.set('combo_next', start)
    first = next_id[0]
    call('emerald_alarm3', em.ptr, em.ptr)
    shown, t_hits = [], []
    for t in range(frames):
        before = next_id[0]
        em_tick(press_next=press)
        nm = em_name(em.get('sprite_index'))
        if not shown or shown[-1] != nm: shown.append(nm)
        t_hits += [t] * len(em_hits(before))
        if track: track(t)
        if em_ctrl.get('is_attacking') == 0: break
    return shown, em_hits(first), t_hits
def no_bad_draws(): return not any(c[0] == 'BAD_SPRITE_DRAW' for c in calls)

print('[34e] Emerald Bot: attack A - Plasma Jab, Piston Cross, Twin Hammer, Rocket Uppercut')
em_reset()
lifted = []
shown, hb, t_hits = em_chain(1, track=lambda t: lifted.append(em.get('y')))
names = [n for n in shown if n and n.startswith('emerald_bot_a')]
check(names == ['emerald_bot_a1.png', 'emerald_bot_a2.png', 'emerald_bot_a3.png', 'emerald_bot_a4.png'], f'the chain plays: {shown}')
check(len(hb) == 4 and t_hits[0] >= 3, f'one hitbox a blow, on the strike frame (first at tick {t_hits[0] if t_hits else None})')
check(all(h.get('can_follow') == 1 and h.get('obj_parent') == em_ctrl.id for h in hb), 'the blows ride along with it and belong to its controller')
check(hb[-1].get('can_knock') == 1 and hb[-1].get('vforce') == -9.5 and abs(hb[-1].get('stats_dmg') - 64 * 1.9) < 0.01,
      'Rocket Uppercut launches (knockdown, vforce -9.5, 1.9x damage)')
check(min(lifted) < EM_FLOOR - 10, f'the thrusters lift it on the uppercut (top y {min(lifted):.0f})')
check(em.get('x') > 3000 + 20, f'it steps in toward the opponent 70 px away (x {em.get("x"):.0f})')
check(em_ctrl.get('is_attacking') == 0 and em.get('combo_next') == -1, 'the finisher ends the attack')
check({'emerald_fx_burst.png', 'emerald_fx_shock.png'} <= {em_name(c[1]) for c in calls if c[0] == 'draw'}, 'bursts at the fists, a shockwave on the hammer')
check(no_bad_draws(), 'no invalid sprite draws')
em_reset()
shown, hb, t_hits = em_chain(1, press=False)
check(len(hb) == 1 and em_ctrl.get('is_attacking') == 0, 'without a press the chain stops after the jab (penalty window)')

print('[34f] Emerald Bot: attack B - Arc Blade, Reverse Arc, Saw Spin, Meteor Stomp')
em_reset(foe_x=3060)
ys = []
shown, hb, t_hits = em_chain(50, track=lambda t: ys.append(em.get('y')))
names = [n for n in shown if n and n.startswith('emerald_bot_b')]
check(names == ['emerald_bot_b1.png', 'emerald_bot_b2.png', 'emerald_bot_b3.png', 'emerald_bot_b4.png'], f'the chain plays: {shown}')
check(len(hb) == 6, f'hitboxes: {len(hb)} (1 + 1 + 3 saw cuts + the landing shockwave)')
saw = hb[2:5]
check(saw[-1].get('stuntime') == 28 and saw[0].get('stuntime') == 16, 'the last saw cut holds them for the stomp')
wave = hb[-1]
check(wave.get('can_knock') == 1 and wave.get('sprite_index') == 660 and abs(wave.get('image_xscale') - 2.4) < 1e-5 and wave.get('can_follow') == 0
      and wave.get('can_hit_fallen') == 1, 'Meteor Stomp: a wide knockdown shockwave along the floor')
check(min(ys) < EM_FLOOR - 15 and ys[-1] == EM_FLOOR, f'it jumps on its thrusters and comes down (top y {min(ys):.0f})')
check(abs(wave.get('y') - (EM_FLOOR - 14)) < 1, 'the shockwave is made where it lands')
check(any(c == ('play', 163.0) for c in calls) and em_ctrl.get('is_attacking') == 0, 'a heavy impact sound; the attack ends')
check({'emerald_fx_arc.png'} <= {em_name(c[1]) for c in calls if c[0] == 'draw'}, 'blade arcs drawn')
check(no_bad_draws(), 'no invalid sprite draws')

print('[34g] Emerald Bot: crouch and air attacks')
em_reset()
shown, hb, _ = em_chain(10)
check(len(hb) == 1 and hb[0].get('xx') == 50 and abs(hb[0].get('image_xscale') - 2.2) < 1e-5, 'Plasma Jet: a long low beam hitbox')
check('emerald_fx_rail_body.png' in {em_name(c[1]) for c in calls if c[0] == 'draw'}, 'its beam drawn')
em_reset()
shown, hb, _ = em_chain(60)
check(len(hb) == 1 and hb[0].get('sprite_index') == 660 and hb[0].get('can_knock') == 1, 'Pulse Slam: a ring of force that knocks down')
em_reset(foe_x=3400)                                         # (the drones' own fire needs someone in reach)
em.set('y', 220); em_ctrl.set('is_onair', 1)
orb_seen = []; first = next_id[0]
shown, hb, _ = em_chain(11, frames=60, track=lambda t: orb_seen.append(any(em_name(c[1]) == 'emerald_fx_orb.png' for c in calls if c[0] == 'draw')))
for _ in range(40): em_tick()
shot = [h for h in em_hits(first) if h.get('can_follow') == 0 and h.get('sprite_index') == 659 and abs(h.get('image_xscale') - 1.5) < 1e-5]
check(any(orb_seen) and shot, f'Plasma Orb: the shot flies and splashes where it lands ({len(shot)} splash hitbox)')
check(shot and shot[-1].get('x') > 3000, 'the splash is ahead of it')
em_reset()
em.set('y', 200); em_ctrl.set('is_onair', 1)
dive_hs = []
shown, hb, _ = em_chain(61, frames=60, track=lambda t: dive_hs.append((em.get('hspeed'), em.get('vspeed'))))
check(len(hb) >= 1 and all(h.get('can_knock') == 1 for h in hb), f'Thruster Dive: {len(hb)} diving kick hitboxes (knockdown)')
check(any(hs >= 4.9 and vs >= 6.5 for hs, vs in dive_hs[:6]), 'it dives forward and down')
check(em.get('y') == EM_FLOOR and em_ctrl.get('is_attacking') == 0, 'and ends when it touches down')
check(no_bad_draws(), 'no invalid sprite draws')

print('[34h] Emerald Bot skill 1: RAIL CANNON')
em_reset(foe_x=3300)
x0 = em.get('x')
shown, hb, t_hits = em_chain(100, frames=120)
check(set(shown) & {'emerald_bot_rail.png'} and len(hb) == 5, f'5 beam hits ({len(hb)})')
check(all(h.get('sprite_index') == 660 and h.get('image_xscale') >= 3 and h.get('can_follow') == 0 for h in hb),
      'the hits cover the beam across the screen')
check(hb[-1].get('can_knock') == 1 and all(h.get('can_knock') != 1 for h in hb[:-1]), 'the last one knocks down')
check(t_hits[0] >= 37, f'nothing before it fires (first hit at tick {t_hits[0]})')
sn = [sounds.get(c[1]) for c in calls if c[0] == 'play']
check('emerald_railcharge.pcm' in sn and 'emerald_railfire.pcm' in sn and sn.index('emerald_railcharge.pcm') < sn.index('emerald_railfire.pcm'),
      'it charges, then fires (its own sounds)')
beam = [c for c in calls if c[0] == 'draw' and em_name(c[1]) == 'emerald_fx_rail_body.png']
check(len(beam) >= 100 and any(em_name(c[1]) == 'emerald_fx_rail_hit.png' for c in calls if c[0] == 'draw'), f'the beam drawn ({len(beam)} segments) with its impact')
check(em.get('x') < x0 - 5, f'the recoil slides it back ({em.get("x") - x0:.0f} px)')
check(em_ctrl.get('is_attacking') == 0 and em.get('image_speed') > 0, 'done: the framework has it back')
em_reset(foe_x=3300)
calls.clear(); em.set('combo_next', 100); call('emerald_alarm3', em.ptr, em.ptr)
for _ in range(20): em_tick()
em_ctrl.set('is_hurt', 1); first = next_id[0]
for _ in range(60): em_tick()
check(not em_hits(first), 'hit while charging: the shot is lost')
em_ctrl.set('is_hurt', 0)
for _ in range(40): em_tick()
check(no_bad_draws(), 'no invalid sprite draws')

print('[34i] Emerald Bot skill 2: DRONE SWARM + EMP')
em_reset(foe_x=3150)
drone_xy, seen_calls = [], [0]
def track_drones(t):
    d = [(c[6], c[7]) for c in calls[seen_calls[0]:] if c[0] == 'draw' and em_name(c[1]) == 'emerald_fx_drone.png']
    seen_calls[0] = len(calls)
    drone_xy.append(d)
shown, hb, t_hits = em_chain(110, frames=130, track=track_drones)
bolts = [h for h in hb if h.get('sprite_index') == 658]
emp = [h for h in hb if h.get('sprite_index') == 660]
check(len(bolts) == 6, f'six drone bolts reach the opponent ({len(bolts)})')
check(all(abs(h.get('x') - 3150) < 20 for h in bolts), 'they burst on the opponent')
check(len(emp) == 1 and emp[0].get('can_knock') == 1 and abs(emp[0].get('image_xscale') - 2.4) < 1e-5, 'then the EMP nova blows them away')
mid = drone_xy[40] if len(drone_xy) > 40 else []
check(mid and all(abs(x - 3150) < 50 for x, y in mid), f'the drones flank the opponent ({mid})')
check(drone_xy[-1] and all(abs(x - em.get('x')) < 40 for x, y in drone_xy[-1]), 'and come home')
check(no_bad_draws() and em_ctrl.get('is_attacking') == 0, 'no invalid sprite draws; done')

print('[34j] Emerald Bot special: ORBITAL JUDGMENT')
em_reset(foe_x=3200)
em_ctrl.set('plr_energy', 100); em_ctrl.set('key_defend', 1); em_ctrl.set('keyp_special', 1)
em_foe_ctrl.set('plr_hp', 3000)
calls.clear(); first = next_id[0]
em_tick()
check(em_ctrl.get('plr_energy') == 0 and em_ctrl.get('keyp_special') == 0, 'shield + skill on a full bar: the bar is spent, the press is ours')
check(em_ctrl.get('can_gethurt') == 0 and em_foe_ctrl.get('can_move') == 0 and em_foe_ctrl.get('can_attack') == 0,
      'it is untouchable and the opponent is held')
check(not any(c[0] == 'scr_plr_step' for c in calls), 'the framework does not run while it calls the strike')
em_ctrl.set('key_defend', 0)
gui_rects, sat, pillar, white = 0, False, 0, False
em_foe.set('x', 3260)
for t in range(1, 230):
    calls.clear()
    em_tick()
    if t == 30:
        check(em_foe.get('x') == 3200, 'held in place')
        check(any(em_name(c[1]) == 'emerald_fx_reticle.png' for c in calls if c[0] == 'draw'), 'the lock-on reticle')
    if 50 <= t < 100:
        sat |= any(em_name(c[1]) == 'emerald_fx_sat.png' for c in calls if c[0] == 'draw')
        gui_rects += sum(1 for c in calls if c[0] == 'rect' and c[3] >= 1279 and c[4] >= 719)
    pillar += sum(1 for c in calls if c[0] == 'draw' and em_name(c[1]) == 'emerald_fx_pillar.png')
    if t == 105: white = any(c[0] == 'rect' and c[3] >= 1279 for c in calls)
    if t == 175: em_foe.set('x', 3330); em_foe.set('y', 240)          # (the blow sends them flying)
    if t == 178: pillar_x = {round(c[6]) for c in calls if c[0] == 'draw' and em_name(c[1]) == 'emerald_fx_pillar.png'}
    if em_ctrl.get('is_attacking') == 0 and t > 10: break
ult = em_hits(first)
ticks = [h for h in ult if h.get('can_knock') != 1]
blow = [h for h in ult if h.get('can_knock') == 1]
check(sat and gui_rects >= 40, f'the orbit cutaway: space, the planet, the satellite ({gui_rects} full-screen frames)')
check(white, 'a white-out as the strike lands')
check(pillar >= 200, f'the pillar of light out of the sky ({pillar} segments)')
check(len(ticks) == 8 and all(h.get('can_defend') == 0 and h.get('can_hit_fallen') == 1 for h in ticks),
      f'eight burning hits, unblockable ({len(ticks)})')
check(len(blow) == 1 and abs(blow[0].get('stats_dmg') - 64 * 12) < 0.01 and blow[0].get('can_defend') == 0, 'then the blow (12x)')
check(all(abs(h.get('x') - 3200) < 1 for h in ult), 'all on the locked opponent')
check(pillar_x == {3200}, f'after the blow the pillar stays where it struck, not on the flying opponent ({pillar_x})')
check(em_foe_ctrl.get('can_move') == 1 and em_foe_ctrl.get('can_attack') == 1, 'the opponent is let go')
check(em_ctrl.get('can_gethurt') == 1 and em_ctrl.get('is_attacking') == 0 and em.get('depth') == -10, 'it is back: hurtable, depth restored')
check(no_bad_draws(), 'no invalid sprite draws')
em_reset(foe_x=3200)
em_ctrl.set('plr_energy', 60); em_ctrl.set('key_defend', 1); em_ctrl.set('keyp_special', 1)
em_tick()
check(em_ctrl.get('plr_energy') == 60 and em_ctrl.get('keyp_special') == 1, 'without a full bar: nothing (the press stays for the framework)')
em_ctrl.set('keyp_special', 0); em_ctrl.set('key_defend', 0)
em_reset(foe_x=3200)
em_ctrl.set('plr_energy', 100); em_ctrl.set('key_defend', 1); em_ctrl.set('keyp_special', 1)
em.arr[('alarm', 3)] = 2
em_tick(); first = next_id[0]
check(em.arr.get(('alarm', 3)) == -1, 'the strike cancels an attack still queued')
em.set('combo_next', 100); call('emerald_alarm3', em.ptr, em.ptr)     # (one that fires anyway)
for _ in range(230): em_tick()
check(len([h for h in em_hits(first) if h.get('can_knock') == 1]) == 1 and em_ctrl.get('can_gethurt') == 1 and
      em_foe_ctrl.get('can_move') == 1, 'a late attack alarm does not cut into the strike: it ends and lets go')
em_ctrl.set('keyp_special', 0); em_ctrl.set('key_defend', 0)
em_reset(foe_x=3200)
em_ctrl.set('plr_energy', 100); em_ctrl.set('key_defend', 1); em_ctrl.set('keyp_special', 1); em_ctrl.set('can_attack', 0)
em_tick()
check(em_ctrl.get('plr_energy') == 100, 'while it cannot attack (held by a strike, reloading): no strike')
em_ctrl.set('can_attack', 1); em_ctrl.set('keyp_special', 0); em_ctrl.set('key_defend', 0)
em_reset(foe_x=3200)
em_ctrl.set('plr_controller', 2); em_ctrl.set('plr_energy', 100); em_ctrl.set('keyp_special', 1)
em_tick()
check(em_ctrl.get('plr_energy') == 0 and em_foe_ctrl.get('can_move') == 0, 'the CPU calls it too (no shield needed)')
call('emerald_destroy', em.ptr, em.ptr)
check(em_foe_ctrl.get('can_move') == 1 and em_ctrl.get('can_gethurt') == 1, 'destroyed mid-strike: the opponent is let go')
call('emerald_create', em.ptr, em.ptr); em.set('parent', em_ctrl.id)
em_reset(foe_x=3200)
em_ctrl.set('plr_energy', 100); em_ctrl.set('keyp_special', 1)
em_tick()
em.set('parent', -4)                                       # its link to the controller breaks mid-strike
for _ in range(3): em_tick()
em.set('parent', em_ctrl.id)
check(em_ctrl.get('can_gethurt') == 1 and em_ctrl.get('is_attacking') == 0 and em_foe_ctrl.get('can_move') == 1,
      'its controller link breaks mid-strike: still made hurtable again, the opponent let go')
em_ctrl.set('plr_controller', 1)
call('emerald_create', em.ptr, em.ptr); em.set('parent', em_ctrl.id)
em_reset(foe_x=4000)
em_ctrl.set('plr_energy', 100); em_ctrl.set('key_defend', 1); em_ctrl.set('keyp_special', 1)
em_tick()
check(em_ctrl.get('plr_energy') == 100 and em_ctrl.get('is_attacking') == 0, 'nobody in reach: no strike, the bar is kept')
em_ctrl.set('keyp_special', 0); em_ctrl.set('key_defend', 0)

print('[34k] Emerald Bot: idle, guard, online')
em_reset(foe_x=3400)
calls.clear()
em_ctrl.set('is_defending', 1)
for _ in range(3): em_tick()
dr = {em_name(c[1]) for c in calls if c[0] == 'draw'}
check({'emerald_fx_hex.png', 'emerald_fx_drone.png', 'emerald_fx_glow.png'} <= dr, 'guarding: the hex shield; the drones orbit; the core glows')
check(state['blend'] == 0, 'blend mode back to normal after drawing')
em_ctrl.set('is_defending', 0)
em.set('sprite_index', em.get('spr_walk')); em_tick(draw=False)
check(abs(em.get('image_speed') - 0.34) < 1e-6, 'the walk cycle runs at its own pace')
glob.set('game_gm', 2.0)
em_reset(); first = next_id[0]
em.set('combo_next', 1); call('emerald_alarm3', em.ptr, em.ptr)
for _ in range(20): em_tick()
check(not em_hits(first), 'online (it is offline-only): no blows')
glob.set('game_gm', 1.0)
em_ctrl.set('is_attacking', 0)
print('[34l] Emerald Bot Mk-III: OVERDRIVE')
def strip_of(k): return em_name(em.get(k))
C_EMERALD_RGB = 70 | (255 << 8) | (160 << 16)
def em_fresh():
    call('emerald_create', em.ptr, em.ptr); em.set('parent', em_ctrl.id); em.set('leavecombo_penaltytime', 8)
    em_ctrl.set('plr_controller', 1); em_ctrl.set('can_gethurt', 1); em_ctrl.set('can_attack', 1)
def em_double_tap():
    for k in (1, 0, 1): em_ctrl.set('key_defend', k); em_tick()
    em_ctrl.set('key_defend', 0)
em_fresh()
em_reset(foe_x=3060)
n0 = len(buffered_plays); first = next_id[0]; texts = []; ring = False
calls.clear()
em_double_tap()
check(em_ctrl.get('is_attacking') == 1 and em_ctrl.get('can_gethurt') == 0 and strip_of('sprite_index') == 'emerald_bot_od.png',
      'double-tap shield: the power-up starts (untouchable)')
for t in range(40):
    calls.clear(); em_tick()
    ring |= any(em_name(c[1]) == 'emerald_fx_odring.png' for c in calls if c[0] == 'draw')
    texts += [c[1] for c in calls if c[0] == 'text_color']
    if em_ctrl.get('is_attacking') == 0: break
burst = em_hits(first)
check(len(burst) == 2 and all(h.get('can_knock') == 1 for h in burst) and {h.get('hforce') > 0 for h in burst} == {True, False},
      'the core goes critical: a burst that blows away anyone close, on both sides')
check(ring and 'emerald_overdrive.pcm' in buffered_plays[n0:] and 'OVERDRIVE!' in texts, 'its ring, its sound, "OVERDRIVE!"')
check(em_ctrl.get('can_gethurt') == 1 and strip_of('spr_stand') == 'emerald_od_stand.png' and
      strip_of('spr_walk') == 'emerald_od_walk.png' and strip_of('spr_hurt') == 'emerald_od_hurt.png',
      'then OVERDRIVE: every state strip is the glowing twin; hurtable again')
em_reset(foe_x=3060)
shown, hb, _ = em_chain(1, press=False)
check(hb and abs(hb[0].get('stats_dmg') - 64 * 1.3 * 0.9) < 0.01 and 'emerald_od_a1.png' in shown,
      f'+30% damage, the blows in the glowing strips ({hb[0].get("stats_dmg") if hb else None})')
ghosts = [c for c in calls if c[0] == 'draw' and str(em_name(c[1])).startswith('emerald_od_') and c[3] == 1 and c[10] == C_EMERALD_RGB]
check(ghosts and any(em_name(c[1]) == 'emerald_fx_ember.png' for c in calls if c[0] == 'draw'), f'afterimages ({len(ghosts)}) and embers')
ticks = 0
while strip_of('spr_stand') != 'emerald_bot_stand.png' and ticks < 700:
    em_tick(draw=False); ticks += 1
check(500 < ticks < 620, f'it lasts ten seconds ({ticks} more frames here)')
calls.clear(); em_tick()
check(any(em_name(c[1]) == 'emerald_fx_steam.png' for c in calls if c[0] == 'draw') and 'emerald_vent.pcm' in buffered_plays[-6:]
      and any(c == ('text_color', 'COOLING...') for c in calls), 'then it vents steam: "COOLING..."')
em_double_tap()
check(em_ctrl.get('is_attacking') == 0 and strip_of('spr_stand') == 'emerald_bot_stand.png', 'cooling down: a double tap does nothing')
for _ in range(480): em_tick(draw=False)
em_double_tap()
check(strip_of('sprite_index') == 'emerald_bot_od.png', 'cooled down: it can go again')
for _ in range(40): em_tick(draw=False)
em_fresh(); em_reset(foe_x=3060)
em_ctrl.set('plr_controller', 2); em_ctrl.set('plr_hp', 1500); em_ctrl.set('plr_maxhp', 3400)
for _ in range(100):
    em_tick(draw=False)
    if strip_of('sprite_index') == 'emerald_bot_od.png': break
check(strip_of('sprite_index') == 'emerald_bot_od.png', 'the CPU goes OVERDRIVE once it is hurt')
for _ in range(40): em_tick(draw=False)
em_ctrl.set('plr_hp', 3400)

print('[34m] Mk-III: Rocket Charge (running + A)')
em_fresh(); em_reset(foe_x=3100)
em.set('hspeed', 6.0)                                         # running
x0 = em.get('x')
shown, hb, t_hits = em_chain(1)
check('emerald_bot_dash.png' in shown and 'emerald_bot_a1.png' not in shown, 'running + A: the shoulder tackle, not the jab')
check(len(hb) == 3 and hb[-1].get('can_knock') == 1 and all(h.get('can_knock') != 1 for h in hb[:2]), f'three hits, the last knocks down ({len(hb)})')
check(em.get('x') - x0 > 100, f'it charges in on its thrusters ({em.get("x") - x0:.0f} px)')

print('[34n] Mk-III: Magnetic Grapple (running + B)')
em_reset(foe_x=3110)
em.set('hspeed', 6.0)
held_seen, lifted = [], []
def track_grab(t):
    held_seen.append(em_foe_ctrl.get('can_move') == 0); lifted.append(em_foe.get('y'))
shown, hb, _ = em_chain(50, track=track_grab)
check('emerald_bot_grab.png' in shown and 'emerald_bot_b1.png' not in shown, 'running + B: the grapple, not the blade')
check(any(held_seen), 'the claw catches the opponent and holds them')
check(min(lifted) < 300 - 50, f'lifted overhead (top y {min(lifted):.0f})')
slam = [h for h in hb if h.get('can_knock') == 1]
check(len(slam) == 1 and slam[0].get('can_defend') == 0 and abs(slam[0].get('stats_dmg') - 64 * 2.4) < 0.01,
      'and slammed down: a knockdown no guard stops (2.4x)')
check(em_foe_ctrl.get('can_move') == 1 and em_foe_ctrl.get('can_attack') == 1, 'then let go')
check({'emerald_fx_claw.png', 'emerald_fx_cable.png'} <= {em_name(c[1]) for c in calls if c[0] == 'draw'}, 'the claw on its cable drawn')
em_foe.set('y', 300)
em_reset(foe_x=3400); em.set('hspeed', 6.0)
shown, hb, _ = em_chain(50)
check(not hb and em_foe_ctrl.get('can_move') == 1 and em_ctrl.get('is_attacking') == 0, 'nobody in reach: the claw comes back empty')
em_reset(foe_x=3110); em.set('hspeed', 6.0)
em.set('combo_next', 50); call('emerald_alarm3', em.ptr, em.ptr)
for _ in range(16): em_tick()
caught = em_foe_ctrl.get('can_move') == 0
em_ctrl.set('is_hurt', 1); em_tick(); em_ctrl.set('is_hurt', 0)
check(caught and em_foe_ctrl.get('can_move') == 1, 'hit while it holds them: they are let go')
for _ in range(100):
    em_tick()
    if em_ctrl.get('is_attacking') == 0: break
em_foe_ctrl.set('can_gethurt', 0)
em_reset(foe_x=3110); em.set('hspeed', 6.0)
shown, hb, _ = em_chain(50)
check(not hb and em_foe_ctrl.get('can_move') == 1, 'someone who cannot be hurt cannot be caught')
em_foe_ctrl.set('can_gethurt', 1); em_foe.set('y', 300)

print('[34o] Mk-III: the drones shoot on their own')
em_reset(foe_x=3150); first = next_id[0]
for _ in range(160): em_tick(draw=False)
bolts = em_hits(first, support=True)
check(len(bolts) >= 1 and all(abs(h.get('x') - 3150) < 20 for h in bolts) and all(abs(h.get('stats_dmg') - 64 * 0.2) < 0.01 for h in bolts),
      f'idle, an opponent in reach: a drone fires at them, a light shot ({len(bolts)})')
em_reset(foe_x=3400)
for _ in range(60): em_tick(draw=False)
first = next_id[0]
for _ in range(160): em_tick(draw=False)
check(not em_hits(first, support=True), 'nobody in reach: they hold fire')

print('[34p] Mk-III: the victory')
others = {k: v for k, v in insts.items() if v.obj in CHARACTER_OBJS and v not in (em, em_foe)}
for k in others: del insts[k]
em_reset(foe_x=3400)
em_foe_ctrl.set('is_dead', 1)
calls.clear()
for _ in range(80): em_tick()
check(strip_of('sprite_index') == 'emerald_bot_win.png', 'every opponent down: a fist to the sky')
check(any(c[0] == 'draw' and em_name(c[1]) == 'emerald_fx_drone.png' and c[7] < 300 - 85 for c in calls[-60:]), 'its drones circle high above it')
em_foe_ctrl.set('is_dead', 0); em_tick(draw=False)
check(em.get('image_speed') > 0, 'a new round: it lets the pose go')
insts.update(others)

print('[34q] Mk-III: OVERDRIVE skills')
em_fresh(); em_reset(foe_x=3300)
em_double_tap()
for _ in range(32): em_tick(draw=False)
check(strip_of('spr_stand') == 'emerald_od_stand.png', '(overdriven)')
em_reset(foe_x=3300)
shown, hb, _ = em_chain(100, frames=130)
check(len(hb) == 7 and hb[-1].get('can_knock') == 1 and abs(hb[-1].get('hforce') - 9) < 1e-6, f'RAIL CANNON: seven hits, a harder last one ({len(hb)})')
em_reset(foe_x=3150)
drone_xy, seen_calls = [], [0]
shown, hb, _ = em_chain(110, frames=130, track=track_drones)
bolts = [h for h in hb if h.get('sprite_index') == 658]
check(len(bolts) == 12 and max(len(d) for d in drone_xy) == 4, f'DRONE SWARM: four drones, twelve bolts ({len(bolts)})')
em_reset(foe_x=3200)
em_ctrl.set('plr_energy', 100); em_ctrl.set('key_defend', 1); em_ctrl.set('keyp_special', 1)
first = next_id[0]
em_tick()
em_ctrl.set('key_defend', 0); em_ctrl.set('keyp_special', 0)
sats, side_pillars = 0, 0
for t in range(1, 230):
    calls.clear(); em_tick()
    if t == 70: sats = sum(1 for c in calls if c[0] == 'draw' and em_name(c[1]) == 'emerald_fx_sat.png')
    if t == 120: side_pillars = len({round(c[6]) for c in calls if c[0] == 'draw' and em_name(c[1]) == 'emerald_fx_pillar.png'})
    if em_ctrl.get('is_attacking') == 0 and t > 10: break
ult = em_hits(first)
center = [h for h in ult if h.get('can_knock') != 1 and abs(h.get('x') - 3200) < 1]
side = [h for h in ult if h.get('can_knock') != 1 and abs(h.get('x') - 3200) >= 1]
blow = [h for h in ult if h.get('can_knock') == 1]
check(sats == 3 and side_pillars == 3, f'ORBITAL JUDGMENT: FULL ARRAY - three satellites, three pillars ({sats}, {side_pillars})')
check(len(center) == 10 and len(side) >= 8, f'ten burning hits on the target, the side pillars burn around it ({len(center)}, {len(side)})')
check(len(blow) == 1 and abs(blow[0].get('stats_dmg') - 64 * 1.3 * 14) < 0.01, 'and the blow (14x, overdriven)')
check(em_foe_ctrl.get('can_move') == 1 and em_ctrl.get('can_gethurt') == 1, 'everyone let go')
check(no_bad_draws(), 'no invalid sprite draws')
em_fresh(); em_reset()
print('[34r] Emerald Bot effects')
def drawn_of(name, blend_mode=None):
    return [c for c in calls if c[0] == 'draw' and em_name(c[1]) == name and (blend_mode is None or c[3] == blend_mode)]
em_fresh(); em_reset(foe_x=3060)
hb = new_inst(224); hb.set('x', 3050); hb.set('y', 262); hb.set('obj_parent', em_ctrl.id)
calls.clear()
call('emerald_hit_landed', hb.ptr, em_foe.ptr, fargs=(80.0,))
em_tick()
sp = drawn_of('emerald_fx_pixel.png', 1)
check(len(sp) >= 6 and all(abs(c[6] - 3050) < 40 for c in sp), f'its blow lands: plasma sparks fly where it struck ({len(sp)})')
hb2 = new_inst(224); hb2.set('x', 3006); hb2.set('y', 270); hb2.set('obj_parent', em_foe_ctrl.id)
em_foe_ctrl.set('plr_child', em_foe.id)
calls.clear()
call('emerald_hit_landed', hb2.ptr, em.ptr, fargs=(400.0,))
for _ in range(3): em_tick()
check(drawn_of('emerald_fx_chip.png') and len(drawn_of('emerald_fx_pixel.png', 1)) >= 6, 'it is hit: sparks and armour chips off its plates')
calls.clear()
call('emerald_hit_landed', hb.ptr, em_foe.ptr, fargs=(float('nan'),))
call('emerald_hit_landed', 0, em_foe.ptr, fargs=(80.0,))
check(True, 'no hitbox / a NaN hit: nothing (no crash)')
em_reset(foe_x=3400)
em.set('y', 200); em_ctrl.set('is_onair', 1); em.set('vspeed', 0)
noz = []
for t in range(60):
    calls.clear(); em_tick()
    if em_ctrl.get('is_onair') == 1 and t < 8:
        noz += [c for c in calls if c[0] == 'draw' and em_name(c[1]) == 'emerald_fx_glow.png' and c[3] == 1
                and em.get('x') - 30 < c[6] < em.get('x') - 4 and em.get('y') - 40 < c[7] < em.get('y')]
    if em_ctrl.get('is_onair') == 0: break
calls.clear()
for _ in range(3): em_tick()
check(noz, f'in the air: thruster exhaust out of the nozzle behind it ({len(noz)})')
check(drawn_of('emerald_fx_puff.png', 0), 'it lands: dust thrown both ways')
em_reset(foe_x=3060)
shown, hb_, _ = em_chain(50)
calls.clear(); em_tick()
check(drawn_of('emerald_fx_crack.png') and drawn_of('emerald_fx_scorch.png'), 'Meteor Stomp leaves a glowing crack and a scorch on the floor')
em_reset(foe_x=3300)
bolts_seen = 0
calls.clear(); em.set('combo_next', 100); call('emerald_alarm3', em.ptr, em.ptr)
for t in range(45):
    calls.clear(); em_tick()
    if 22 < t < 37: bolts_seen += len([c for c in drawn_of('emerald_fx_pixel.png', 1) if abs(c[9]) > 0.5])
    if t == 37: rail_flash = [c for c in calls if c[0] == 'rect' and c[3] >= 1279 and c[4] >= 719]
for _ in range(60):
    em_tick(draw=False)
    if em_ctrl.get('is_attacking') == 0: break
check(bolts_seen >= 4, f'the rail charges: lightning crawls into the muzzle ({bolts_seen} strokes)')
check(rail_flash, 'it fires: the screen flashes')
em_reset(foe_x=3400)
em_ctrl.set('plr_hp', 500); em_ctrl.set('plr_maxhp', 3400)
calls.clear()
for _ in range(20): em_tick()
check(len(drawn_of('emerald_fx_puff.png', 0)) >= 2, 'worn down: it smokes')
em_ctrl.set('plr_hp', 3400)
em_ctrl.set('is_dead', 1)
calls.clear(); em_tick(); em_tick()
check(len(drawn_of('emerald_fx_pixel.png', 1)) >= 20 and drawn_of('emerald_fx_chip.png') and
      any(c[0] == 'rect' and c[3] >= 1279 for c in calls), 'knocked out: it blows apart at the seams (sparks, chips, a flash)')
for _ in range(30): em_tick(draw=False)
calls.clear(); em_tick()
check(drawn_of('emerald_fx_puff.png', 0), 'and smokes where it lies')
em_ctrl.set('is_dead', 0)
em_fresh(); em_reset(foe_x=3400)
em_double_tap()
calls.clear()
for _ in range(60): em_tick()
check(len(drawn_of('emerald_fx_pixel.png', 1)) >= 10, 'OVERDRIVE: lightning crawls over its plates')
em_fresh(); em_reset(foe_x=3400)
state['test_room'] = 515; call('blood_draw', match.ptr, match.ptr)       # (a fresh room: an empty pool)
rv_write(hp_slot, 3000); rv_write(damage_slot, 400); rv_write(victim_ref, em_ctrl.id)
call('combat_subtract', hp_slot, damage_slot, victim_ref, hit_args, 2)
calls.clear(); call('blood_draw', match.ptr, match.ptr)
state.pop('test_room')
cols = [c[1] for c in calls if c[0] == 'colour']
green = [c for c in cols if ((c >> 8) & 255) > (c & 255) + 40]
red = [c for c in cols if (c & 255) > ((c >> 8) & 255) + 60]
check(green and not red, f'the robot bleeds green coolant and black oil, not blood ({len(green)} coolant draws)')
em_fresh(); em_reset()
state.pop('cam')

rv_write(argrv, 1010)
calls.clear()
call('jeff_get_char', menu.ptr, menu.ptr, ret, 1, argv)
check(calls and calls[0] == ('mod_get_char', 1), 'retired roster ID has no Cosmic Frog entry')

print('[35] layered walk and custom gear')
write_ref(body.slot('spr_walk'), SPRITE_REF, 1432)
body.set('sprite_index', 1432)
body.set('image_index', 0.4)
body.set('img_pose', 2)
body.set('x', 14)
human.set('is_fallen', 0)
human.set('keyp_down', 0)
call('creator_step_after', body.ptr)
original_draw = HOOKS[BASE + ENG['gml_Object_o_plr_custom_Draw_0']]
observed_frames = []
HOOKS[BASE + ENG['gml_Object_o_plr_custom_Draw_0']] = lambda: observed_frames.append(body.get('image_index'))
call('creator_draw_fighter', body.ptr, body.ptr)
HOOKS[BASE + ENG['gml_Object_o_plr_custom_Draw_0']] = original_draw
check(observed_frames == [1] and body.get('image_index') == 0.4, 'outfit draw receives the selected walk frame and the stock index is restored')
human.set('key_down', 1)
human.set('keyp_action1', 1)
call('creator_step_before', body.ptr)
check(human.get('keyp_action1') == 0, 'Guard + Down + Punch equips the first item')
human.set('key_down', 0)
human.set('keyp_action1', 1)
calls.clear()
call('creator_step_before', body.ptr)
hit = next((c for c in calls if c[0] == 'scr_combo_normal'), None)
check(hit and hit[2][7][1] == 62, 'Guard + Punch performs the Grave Claw item strike')
call('cust_destroy', body.ptr, body.ptr)
check(('parent_destroy',) in calls, 'registered Creator destruction preserves the inherited event')

print('[36] independent extra palette slots and draw tint')
editor = new_inst(90)
tinted = new_inst(154)
tinting = {'slot': 0, 'picked': 0x0fa47c, 'saved': [0x102030, 0x405060]}
false_rv = alloc(16)
rv_write(false_rv, 0)

def begin_edit():
    address = X(8)
    slot = tinting['slot']
    editor.set('temp_effect2', 5)
    editor.set('temp_effect2col', tinting['saved'][slot])
    uc.mem_write(address, struct.pack('<Q', editor.ptr) +
                 struct.pack('<dIIdIIii', 1, 0, 0, 0x224466, 0, 0, slot, 0))

def content_pick():
    active = struct.unpack('<I', rd(BASE + J['extra_palette'], 4))[0]
    if active:
        editor.set('temp_effect2col', tinting['picked'])
    rv_write(X(2), None)
    ret_x(X(2))

def finish_edit():
    ptr = X(0)
    slot, = struct.unpack('<i', rd(ptr + 40, 4))
    if X(1):
        tinting['saved'][slot] = editor.get('temp_effect2col')
    editor.set('temp_effect2', 1)
    editor.set('temp_effect2col', 0x224466)

HOOKS[BASE + J['coco_extra_edit']] = begin_edit
HOOKS[BASE + J['coco_finish_extra_edit']] = finish_edit
HOOKS[BASE + J['stock_custom_content']] = content_pick
call_at(0x1569f54, menu.ptr, menu.ptr, hit_return, 0, 0, stop=0x1569f58)
tinting['slot'] = 1
tinting['picked'] = 0x2020f0
call_at(0x159f528, menu.ptr, menu.ptr, hit_return, 0, 0, stop=0x159f52c)
check(tinting['saved'] == [0x0fa47c, 0x2020f0] and editor.get('temp_effect2col') == 0x224466,
      'palette and recent-color picks commit separately and restore the stock color')
check(call('extra_palette_selected', false_rv) & 0xff == 0, 'ordinary palette selection is left to the stock check')

recorded_tints = []
def stock_effect():
    recorded_tints.append(struct.unpack('<i', rd(BASE + J['effect_tint'], 4))[0])
    ret_x(X(2))
HOOKS[BASE + J['stock_custom_effect']] = stock_effect
for selected in [0x2020f0, 0, 0xffffff]:
    body.set('col_effect', selected)
    call_at(0x3040e30, body.ptr, body.ptr, hit_return, 0, 0, stop=0x3040e34)
check(recorded_tints == [0x2020f0, 0, 0xffffff], 'extra draw scopes the chosen tint including black and white')
check(struct.unpack('<i', rd(BASE + J['effect_tint'], 4))[0] == -1, 'extra draw restores the tint scope')
rv_write(target, tinted.id)
rv_write(damage_slot, 0xabcdef)
uc.mem_write(BASE + J['effect_tint'], struct.pack('<i', 0x2020f0))
call('extra_effect_set', target, NAME_ID['col'], 0x80000000, damage_slot)
check(tinted.get('col') == 0x2020f0, 'extra particle writes use the chosen tint')
check(call('extra_effect_shader_ok', false_rv) & 0xff == 0, 'unsupported outlines leave the shader off')
uc.mem_write(BASE + J['effect_tint'], struct.pack('<i', -1))
call('extra_effect_set', target, NAME_ID['col'], 0x80000000, damage_slot)
check(tinted.get('col') == 0xabcdef, 'normal particle colors are forwarded unchanged')

outline_allowed = alloc(16)
rv_write(outline_allowed, 1)
outline = {'tint': 0x21acf9}

def outline_dispatch():
    outline['dispatch_lr'] = uc.reg_read(UC_ARM64_REG_LR)
    outline['original'] = [body.get(name) for name in ('img_effect', 'img_effect2', 'col_effect')]
    body.set('img_effect', 10)
    body.set('img_effect2', 0)
    body.set('col_effect', outline['tint'])
    uc.reg_write(UC_ARM64_REG_LR, STUBS + 0x900)
    return BASE + J['extra_effect_draw']

def restore_original_effect():
    for name, value in zip(('img_effect', 'img_effect2', 'col_effect'), outline['original']):
        body.set(name, value)
    return outline['dispatch_lr']

def outline_script():
    if struct.unpack('<i', rd(BASE + J['effect_tint'], 4))[0] < 0:
        calls.append(('apply_outline', body.get('img_effect'), body.get('col_effect')))
        ret_x(X(2))
        return
    outline['return'] = (uc.reg_read(UC_ARM64_REG_LR), X(2))
    uc.reg_write(UC_ARM64_REG_X0, outline_allowed)
    return BASE + 0x132e820

def exit_outline_test():
    assert X(0) == 0, 'outline waits until after the other effects'
    address, ret = outline['return']
    ret_x(ret)
    return address

HOOKS[BASE + J['stock_effect_dispatch']] = outline_dispatch
HOOKS[BASE + J['stock_custom_effect']] = outline_script
HOOKS[BASE + 0x132e824] = exit_outline_test
HOOKS[STUBS + 0x900] = restore_original_effect
body.set('img_effect', 2)
body.set('img_effect2', 3)
body.set('col_effect', 0x019eff)
calls.clear()
call_at(0x1993e7c, body.ptr, body.ptr, hit_return, 0, 0, stop=0x1993e80)
check(('apply_outline', 10, outline['tint']) in calls and
      body.get('img_effect') == 2 and body.get('img_effect2') == 3 and body.get('col_effect') == 0x019eff,
      'the extra outline uses its tint on the fighter and restores both stock effect slots')
HOOKS[BASE + J['stock_effect_dispatch']] = lambda: calls.append(('front_effects',)) or ret_x(X(2))
call_at(0x1998018, body.ptr, body.ptr, hit_return, 0, 0, stop=0x199801c)
check(calls[-2:] == [('shader_reset',), ('front_effects',)], 'the outline is reset before foreground drawing')
HOOKS[BASE + J['stock_effect_dispatch']] = outline_dispatch
body.set('img_effect', 10)
calls.clear()
call_at(0x1993e7c, body.ptr, body.ptr, hit_return, 0, 0, stop=0x1993e80)
check(not any(event[0] == 'apply_outline' for event in calls) and
      any(event[0] == 'draw' and event[10] == outline['tint'] for event in calls),
      'when a stock outline owns the shader, the extra tint still has a separate glow')

print('[37] Original move cards in the six native Creator tabs')
import json
with open(os.path.join(os.path.dirname(__file__), '..', 'art', 'creator_moves.json')) as catalog_file:
    catalog = json.load(catalog_file)
form = 17
files = {}
current_file = ['', 0]

def editor_form_for_test():
    uc.mem_write(BASE + J['coco_editor_form'], struct.pack('<i', form))
    ret_x(editor.ptr)

def named_value_for_test():
    assert cstr(X(3)) == 'coco_slots_form'
    ret_x(struct.unpack('<Q', struct.pack('<d', float(form + 1)))[0])
    uc.reg_write(UC_ARM64_REG_X1, 0)

def preset_open_for_test():
    _, current_file[0] = rv_read(X(4))
    current_file[1] = 0
    rv_write(X(0), 7)

def preset_create_for_test():
    preset_open_for_test()
    files[current_file[0]] = []

def preset_read_for_test():
    contents = files[current_file[0]]
    offset = current_file[1]
    rv_write(X(0), contents[offset] if offset < len(contents) else 0)
    current_file[1] += 1

def preset_write_for_test():
    value = float(f"{rv_read(X(4) + 16)[1]:g}")
    files[current_file[0]].append(value)
    rv_write(X(0), None)

def has_preset_file():
    _, name = rv_read(X(4))
    rv_write(X(0), name in files or name in ('creator_original_moves.png', 'roster_cards.png'))

def combo_script_for_test(label):
    def run():
        sprite = struct.unpack('<i', rd(BASE + J['preset_sprite'], 4))[0]
        action = args_pp(sW(3), X(4))[0][1]
        calls.append((label, sprite, int(action)))
        by_ptr[X(0)].set('combo_next', 101 if action == 100 else -1)
        ret_x(X(2))
    return run

HOOKS[BASE + ENG['F_FileExists']] = has_preset_file
HOOKS[BASE + J['coco_prepare_editor']] = editor_form_for_test
HOOKS[BASE + J['coco_named_value']] = named_value_for_test
HOOKS[BASE + J['stock_picker_content']] = lambda: ret_x(X(2))
HOOKS[BASE + J['stock_creator_combos']] = combo_script_for_test('standard')
for name, fn in [('F_FileTextOpenRead', preset_open_for_test), ('F_FileTextOpenWrite', preset_create_for_test),
                 ('F_FileTextReadReal', preset_read_for_test), ('F_FileTextWriteReal', preset_write_for_test),
                 ('F_FileTextClose', st_noop_ret)]:
    HOOKS[BASE + ENG[name]] = fn
for source in set(row[1] for row in catalog):
    HOOKS[BASE + source] = combo_script_for_test(source)

desired = [(0x11ffa40, 50), (0x114570c, 1), (0x11ffa40, 60),
           (0x114570c, 10), (0x114570c, 110), (0x11ffa40, 100)]
chosen = []
for slot, (object_id, (source, action)) in enumerate(zip((98, 99, 115, 116, 117, 118), desired)):
    for x in (58, 108):
        item = new_inst(object_id)
        item.set('x', x)
        item.set('y', 211)
        item.set('depth', -100)
        item.set('visible', 1)
        item.set('bought', 1)
    editor.set('itemobj', object_id)
    call('creator_picker_content', editor.ptr, editor.ptr, hit_return, 0, 0)
    cards = [item for item in insts.values() if item.obj == object_id and (item.get('item_id') or 0) >= 24000]
    count = sum(entry[0] == slot // 2 for entry in catalog)
    check(len(cards) == count and cards[0].get('x') == 158 and cards[0].get('y') == 211,
          f'native slot {slot+1} extends the stock item strip with all matching moves')
    call('creator_picker_content', editor.ptr, editor.ptr, hit_return, 0, 0)
    again = [item for item in insts.values() if item.obj == object_id and (item.get('item_id') or 0) >= 24000]
    check(len(again) == count, 'rebuilding a loaded row does not duplicate its original moves')
    idx = next(i for i, row in enumerate(catalog, 1) if row[1:3] == [source, action])
    card = next(item for item in cards if item.get('item_id') == idx + 24000)
    card.set('visible', 1)
    call(f'creator_move_click_{slot}', card.ptr, card.ptr)
    calls.clear()
    call(f'creator_move_draw_{slot}', card.ptr, card.ptr)
    check(any(c[0] == 'draw' and c[2] == idx - 1 and sprites[c[1]][0] == 'creator_original_moves.png'
              for c in calls) and ('text_color', 'IN USE') in calls, 'tap and draw use the pre-textured selected card')
    chosen.append(idx)

check(not files, 'choosing a card stays in the editor draft until Save')
call('creator_save_content', editor.ptr, editor.ptr, hit_return, 0, 0)
check(files == {'creator_moves_0017.dat': chosen}, 'Save commits all six exact choices on this form')
uc.mem_write(BASE + J['saved'] + 7*form, bytes(7))
write_ref(body.slot('spr_punch1'), SPRITE_REF, 1259)
body.set('spr_kick1', 1310)
body.set('spr_skill1', 1430)
body.set('spr_skill2', 1431)
color_names = ('col_combo1', 'col_combo2', 'col_seccombo1', 'col_seccombo2', 'col_skill1', 'col_skill2')
slot_colors = (0x9ab0c2, 0x334455, 0, 0xffffff, 0xa7b901, 0x1199ff)
for name, tint in zip(color_names, slot_colors):
    body.set(name, tint)

move_ret = {}
def use_native_hit_color_write(source):
    def enter():
        combo_script_for_test(source)()
        move_ret['address'] = uc.reg_read(UC_ARM64_REG_LR)
        move_ret['result'] = X(0)
        uc.reg_write(UC_ARM64_REG_X0, target)
        uc.reg_write(UC_ARM64_REG_X1, NAME_ID['hit_color'])
        uc.reg_write(UC_ARM64_REG_X2, 0x80000000)
        uc.reg_write(UC_ARM64_REG_X3, damage_slot)
        return BASE + 0x1143b80
    return enter

def return_from_hit_color_write():
    ret_x(move_ret['result'])
    return move_ret['address']

HOOKS[BASE + 0x1143b84] = return_from_hit_color_write
for source in set(row[1] for row in catalog):
    HOOKS[BASE + source] = use_native_hit_color_write(source)
rv_write(target, tinted.id)
for input_move, (source, source_move), sprite, tint in zip(
        (1, 50, 10, 60, 100, 110), desired, (1259, 1310, 1259, 1310, 1430, 1431), slot_colors):
    rv_write(argrv, input_move)
    calls.clear()
    call_at(0x11708c0, body.ptr, body.ptr, hit_return, 1, argv)
    check((source, sprite, source_move) in calls, f'slot action {input_move} reloads and executes the original action')
    check(tinted.get('hit_color') == tint, f'slot action {input_move} reaches the native hitbox with its own color')
for source in set(row[1] for row in catalog):
    HOOKS[BASE + source] = combo_script_for_test(source)
del HOOKS[BASE + 0x1143b84]

windball = new_inst(618)
windball.set('col', 0x6688ff)
projectile = windball
def spawn_for_tint():
    write_ref(X(2), INSTANCE_REF, projectile.id)
    ret_x(X(2))
def has_skill_parent():
    assert W(3) == 2
    first = rv_read(X(4))
    object_id = first[1] & 0xffffffff if first[0] == 'kind15' else first[1]
    assert rv_read(X(4) + 16)[1] == 428
    rv_write(X(0), object_id == 618)
HOOKS[BASE + ENG['YYGML_CallLegacyFunction']] = spawn_for_tint
HOOKS[BASE + ENG['F_ObjectIsAncestor']] = has_skill_parent
uc.mem_write(BASE + J['preset_tint'], struct.pack('<i', 0))
call_at(0x1149194, body.ptr, body.ptr, hit_return, 4, NAME_ID['g_FUNC_instance_create_depth'], argv,
        stop=0x1149198)
check(windball.get('col') == 0, 'the native projectile spawn applies black after the Create event')
projectile = tinted
tinted.set('col', 0x334455)
call_at(0x10cec60, body.ptr, body.ptr, hit_return, 4, NAME_ID['g_FUNC_instance_create_depth'], argv,
        stop=0x10cec64)
check(tinted.get('col') == 0x334455, 'the projectile hook leaves non-skill objects alone')
uc.mem_write(BASE + J['preset_tint'], struct.pack('<i', -1))
HOOKS[BASE + ENG['YYGML_CallLegacyFunction']] = st_legacy

check(body.get('combo_next') == 111, 'a charged Skill 1 assigned to Skill 2 still schedules its release')
rv_write(argrv, 111)
calls.clear()
call_at(0x11708c0, body.ptr, body.ptr, hit_return, 1, argv)
check((0x11ffa40, 1431, 101) in calls, 'the charge release stays with its chosen skill')
call('creator_move_energy', body.ptr)
check(body.get('energy_skill1_cost') == 36 and body.get('energy_skill2_cost') == 24, 'each slot uses the chosen skill cost')
glob.set('game_gm', 2)
calls.clear()
call_at(0x11708c0, body.ptr, body.ptr, hit_return, 1, argv)
check(any(c[0] == 'standard' for c in calls), 'online uses the ordinary Creator combo dispatch')
glob.set('game_gm', 1)

form = 18
files['creator_combos_0018.dat'] = [7]
rv_write(argrv, 1)
calls.clear()
call_at(0x11708c0, body.ptr, body.ptr, hit_return, 1, argv)
check((0x114570c, 1259, 1) in calls, 'an old Arashi Combo 1 preset reloads on its original form')
rv_write(argrv, 50)
calls.clear()
call_at(0x11708c0, body.ptr, body.ptr, hit_return, 1, argv)
check((0x11ffa40, 1310, 50) in calls, 'an old Erbito Combo 2 preset reloads on its original form')

print('[38] Character-select namecards')
tile = new_inst(282)                         # o_menu_charsel_char: charsel_char = the object, charsel_id = the ID
tile.set('charsel_unlocked', 1)
for char_id, frame in [(1001, 1), (1002, 0), (1003, 2), (1004, 3), (1005, 4),
                       (1006, 5), (1007, 6), (1008, 7), (1009, 8), (1011, 9)]:
    tile.set('charsel_id', char_id)
    tile.set('charsel_char', {1005: 685, 1006: 686, 1007: 687, 1008: 688, 1009: 689, 1011: 690}.get(char_id, 679))
    calls.clear()
    call_at(0x16e4868, tile.ptr, tile.ptr)
    check(any(c[0] == 'draw' and c[2] == frame and sprites[c[1]][0] == 'roster_cards.png'
              for c in calls) and tile.get('mask_index') == 882,
          f'character {char_id} uses its own card with the standard 48 × 77 tap mask')
HOOKS[BASE + J['stock_roster_card']] = st_event('native_roster_card')
tile.set('charsel_id', 6); tile.set('charsel_char', 523)
calls.clear()
call_at(0x16e4868, tile.ptr, tile.ptr)
check(('native_roster_card',) in calls, 'base roster card keeps the native draw path')
glob.set('game_gm', 2.0)
tile.set('x', 100); tile.set('y', 50); tile.set('image_xscale', 1); tile.set('image_yscale', 1)
for char_id in (1000, 1001, 1003, 1004):
    tile.set('charsel_id', char_id); tile.set('charsel_char', 679)
    calls.clear()
    call_at(0x16e4868, tile.ptr, tile.ptr)
    badge = [c for c in calls if c[0] == 'text_tf']
    strip = [c for c in calls if c[0] == 'rect']
    ok = len(badge) == 1 and badge[0][1] == 'MOD ONLY' and badge[0][6] == 0x3cc8ff and len(strip) == 1
    if ok:
        _, _, tx, ty, sx, sy, _ = badge[0]
        ok = (100 < tx and tx + 48 * sx < 148 and 50 < ty < 60 and strip[0][1] >= 100 and strip[0][2] == 51 and
              strip[0][3] <= 147 and strip[0][4] <= 66 and ('halign', 0) in calls)
    check(ok, f'online: chicken {char_id}\'s card says MOD ONLY inside the card ({badge} {strip})')
tile.set('charsel_id', 6); tile.set('charsel_char', 1003)   # a stock fighter whose OBJECT number looks like a chicken ID
calls.clear()
call_at(0x16e4868, tile.ptr, tile.ptr)
check(not [c for c in calls if c[0] == 'text_tf'], 'online: other cards carry no badge')
glob.set('game_gm', 1.0)
tile.set('charsel_id', 1001); tile.set('charsel_char', 679)
calls.clear()
call_at(0x16e4868, tile.ptr, tile.ptr)
check(not [c for c in calls if c[0] == 'text_tf'], 'offline: chicken cards carry no badge')

print('[39] Secondary appearance layers and Android PNG import')
check(branch_at(0x1306aec) == (True, True, J['creator_draw_layer']) and
      branch_at(0x130fe7c) == (True, True, J['creator_draw_layer']),
      "the actual Creator room preview's draw calls reach the appearance hook")
base_buttons = (45, 48, 58, 62, 63, 64, 65, 69, 73, 74, 83, 47, 75)
stock_spawns = []
spawn_script = alloc(24)
spawn_args = [alloc(16) for _ in range(3)]
uc.mem_write(spawn_script, struct.pack('<QQQ', *spawn_args))

def stock_spawn():
    sample = args_pp(sW(3), X(4))
    stock_spawns.append(tuple(entry[1] for entry in sample))
    ret_x(X(2))

HOOKS[BASE + J['stock_creator_button']] = stock_spawn
for i, obj in enumerate(base_buttons):
    for address, number in zip(spawn_args, (420, 58 + i * 34, obj)):
        rv_write(address, number)
    call_at(0x15a07b8, editor.ptr, editor.ptr, hit_return, 3, spawn_script, stop=0x15a07bc)
check([int(p[2]) for p in stock_spawns[1::2]] == list(range(691, 704)) and
      [int(p[1]) for p in stock_spawns] == list(range(58, 58 + 26 * 34, 34)),
      'all 11 secondary rows plus Body PNG and Walk PNG are inserted in the stock scrolling list')

form = 22
first_feet = new_inst(63)
first_feet.set('selected', 0)
feet2 = new_inst(695)
feet2.set('visible', 1)
feet_item = new_inst(104)
editor.set('temp_feet', 2)
editor.set('temp_feetcol', 0x8899ff)
seen_edits = []

def stock_event_for_test():
    event, instance = X(0), X(1)
    if event == 1092:
        by_ptr[instance].set('selected', 1)
    elif event == 1267:
        seen_edits.append((editor.get('temp_feet'), first_feet.get('selected')))
        editor.set('temp_feet', 5)
    elif event == 1269:
        seen_edits.append((editor.get('temp_feet'), first_feet.get('selected')))

HOOKS[BASE + J['creator_stock_event']] = stock_event_for_test
call('creator_appearance_row_create', feet2.ptr, feet2.ptr)
check(feet2.get('txt') == 'Feet 2', 'second row inherits the stock layout and has its own label')
call('creator_appearance_row_press', feet2.ptr, feet2.ptr)
call('creator_appearance_item_equip', feet_item.ptr, feet_item.ptr)
call('creator_appearance_item_draw', feet_item.ptr, feet_item.ptr)
check(seen_edits == [(0, 1), (5, 1)] and editor.get('temp_feet') == 2 and first_feet.get('selected') == 0,
      'stock item strip equips and marks Feet 2 without changing the first slot')

def stock_palette_for_test():
    check(editor.get('temp_feet') == 5 and first_feet.get('selected') == 1, 'palette targets the active second slot')
    editor.set('temp_feetcol', 0x33aa44)
    ret_x(X(2))

HOOKS[BASE + J['stock_custom_content']] = stock_palette_for_test
call('extra_palette_click', editor.ptr, editor.ptr, hit_return, 0, 0)
check(editor.get('temp_feetcol') == 0x8899ff, 'Feet 1 keeps its own color after changing Feet 2')
call('creator_save_content', editor.ptr, editor.ptr, hit_return, 0, 0)
layer_file = 'creator_layers_0022.dat'
check(files[layer_file][12:15] == [5, 0x33a, 0xa44], 'Save keeps every color bit under the exact form ID')

def draw_layer(s, asset, style):
    call('creator_draw_layer', s.ptr, asset, 0x8899ff, fargs=(style, 186, 133, -1, 1, 0, 1))

call('creator_appearance_begin', body.ptr, 0, fargs=(-1,))
calls.clear()
draw_layer(body, 1422, 2)
call('creator_appearance_end')
feet = [c for c in calls if c[0:2] == ('draw', 1422)]
check(len(feet) == 2 and [c[2] for c in feet] == [2, 5] and feet[0][6:10] == feet[1][6:10] and feet[1][10] == 0x33aa44,
      'both feet use the same mirrored walk sprite position and independent styles')

form = 25
files['creator_layers_0025.dat'] = files[layer_file][:]
call('creator_appearance_begin', body.ptr, 0, fargs=(-1,))
calls.clear()
draw_layer(body, 1422, 2)
call('creator_appearance_end')
feet = [c for c in calls if c[0:2] == ('draw', 1422)]
check(len(feet) == 2 and feet[1][2] == 5 and feet[1][10] == 0x33aa44,
      'reading a saved second layer recovers the exact color')
form = 22

body_png, walk_png = new_inst(702), new_inst(703)
for button in (body_png, walk_png):
    button.set('visible', 1)
action = BASE + J['coco_account_action']
call('creator_appearance_row_press', body_png.ptr, body_png.ptr)
check(struct.unpack('<i', rd(action, 4))[0] == 0x4000 + form, 'Body PNG sends the current form to Android')
uc.mem_write(action, bytes(4))
call('creator_appearance_row_press', walk_png.ptr, walk_png.ptr)
check(struct.unpack('<i', rd(action, 4))[0] == 0x4400 + form, 'Walk PNG sends its own picker action for that form')
uc.mem_write(action, bytes(4))

def sprite_file_exists():
    _, name = rv_read(X(4))
    rv_write(X(0), name in files or name in gallery)
HOOKS[BASE + ENG['F_FileExists']] = sprite_file_exists
HOOKS[BASE + ENG['F_SpriteDelete']] = st_noop_ret
form = 23
revision = 1795800000123
gallery = {f'creator_{kind}_0023_{revision}.png' for kind in ('body', 'walk')}
files['creator_body_0023.dat'] = [revision, 1]
files['creator_walk_0023.dat'] = [revision, 8]
for phase, filename, frame in [(-1, 'body', 0), (0.63, 'walk', 5)]:
    call('creator_appearance_begin', body.ptr, 0, fargs=(phase,))
    calls.clear()
    draw_layer(body, 1343, 0)
    draw_layer(body, 1333, 2)
    call('creator_appearance_end')
    equipped = [c for c in calls if c[0] == 'draw']
    check(len(equipped) == 1 and equipped[0][2] == frame and
          sprites[equipped[0][1]] == (f'creator_{filename}_0023_{revision}.png', 1 if frame == 0 else 8, 32, 64),
          f'{filename} PNG uses the right form file, frame, and foot anchor')
form = 24
call('creator_appearance_begin', body.ptr, 0, fargs=(-1,))
calls.clear()
draw_layer(body, 1343, 0)
call('creator_appearance_end')
check(any(c[0:3] == ('draw', 1343, 0) for c in calls), 'another form uses its stock body')
glob.set('game_gm', 2)
form = 23
call('creator_appearance_begin', body.ptr, 0, fargs=(0.63,))
calls.clear()
draw_layer(body, 1343, 0)
call('creator_appearance_end')
check(any(c[0:3] == ('draw', 1343, 0) for c in calls), 'stock rendering still runs online')

print('[40] Deletion and reuse of a custom-character form')
glob.set('game_gm', 1)
form = 17
files['creator_combos_0017.dat'] = [7]
HOOKS[BASE + J['stock_creator_delete']] = lambda: ret_x(X(2))
call_at(0x152ed04, editor.ptr, editor.ptr, hit_return, 0, 0, 0, stop=0x152ed08)
check(files['creator_moves_0017.dat'] == [0] * 6,
      'the delete event clears every saved move and suppresses legacy presets')
rv_write(argrv, 1)
calls.clear()
call_at(0x11708c0, body.ptr, body.ptr, hit_return, 1, argv)
check(any(c[0] == 'standard' for c in calls), 'a newly created fighter in that slot starts with the stock combo')

print('[41] Instant Powers (Cheats panel bit 11): a power fires at once, the fighter is free while it goes on')
glob.set('game_gm', 1); glob.set('game_freeze', 0); call('jeff_frame')
match.set('match_over', 0)
for k in [k for k, v in insts.items() if v.obj == 224]:      # the earlier tests' leftover hitboxes
    by_ptr.pop(insts[k].ptr, None); del insts[k]
IP = 0x800
call_at(0x3055e50, 0, 0, IP)
check(cheat_word() == 0 and call('local_mod_cheat', IP) == 1, 'the switch is the mod\'s own: the Coco word never gets it')
def ip_set(f, c, nxt, chained, a2, last=3):
    for k, v in dict(last_action=last, is_attacking=1, is_hurt=0, is_dead=0).items(): c.set(k, v)
    f.set('combo_next', nxt); f.set('combo_nextcombo', chained); f.arr[('alarm', 2)] = a2
def ip_step(f):
    call_at(0x13d1ed4, f.ptr, f.ptr, hit_return, 0, 0)
    return f.arr.get(('alarm', 2))
ip_set(body, human, 101, 1, 40)
check(ip_step(body) == 1, 'a power\'s charge (combo_next 101, chained, alarm[2] 40) is cut to one frame')
ip_set(body, human, 111, 1, 40)
check(ip_step(body) == 1, '... the second power\'s too (111)')
ip_set(body, human, -1, 0, 90)
check(ip_step(body) == 1, 'once the power is out, the throw pose is cut: the fighter is free the next frame')
follow = new_inst(224); follow.set('obj_parent', human.id); follow.set('can_follow', 1)
ip_set(body, human, -1, 0, 90)
check(ip_step(body) == 90, 'a live hitbox that follows the fighter (a rush, a held beam) is left to play out')
follow.set('can_follow', 0)
check(ip_step(body) == 1, 'a hitbox that flies on its own does not hold the fighter')
by_ptr.pop(follow.ptr, None); del insts[follow.id]
ip_set(body, human, -1, 0, 30, last=1)
check(ip_step(body) == 30, 'an ordinary combo (last_action 1) keeps its timing')
ip_set(body, human, 2, 1, 12, last=1)
check(ip_step(body) == 12, '... and its chain window')
ip_set(body, human, 102, 1, 20)
check(ip_step(body) == 20, 'only the charge before the release is cut: a later step keeps its time')
ip_set(bot, cpu, 101, 1, 40)
check(ip_step(bot) == 40, 'a CPU fighter is untouched')
ip_set(body, human, 101, 1, 40); human.set('is_hurt', 1)
check(ip_step(body) == 40, 'a hurt fighter is untouched')
human.set('is_hurt', 0)
glob.set('game_gm', 2); call('jeff_frame')
ip_set(body, human, 101, 1, 40)
check(ip_step(body) == 40, 'online: off')
glob.set('game_gm', 1); call('jeff_frame')
call_at(0x3055e50, 0, 0, 0)
ip_set(body, human, 101, 1, 40)
check(ip_step(body) == 40, 'switched off: the stock timing')
call_at(0x3055e50, 0, 0, IP)
ours = new_inst(690); ours.set('parent', human.id)
ip_set(ours, human, 101, 1, 40)
check(ip_step(ours) == 40, 'our own fighters are left to their own code (below)')
by_ptr.pop(ours.ptr, None); del insts[ours.id]
human.set('is_attacking', 0); human.set('last_action', 0)

def run_free(start, frames, ctl, fighter, alarm3, alarm2, step, draws=()):
    """one power from the button: the frame the fighter is free, and the hitboxes made before / after that"""
    calls.clear(); first = next_id[0]
    fighter.set('combo_next', start); fighter.arr[('alarm', 2)] = -1
    call(alarm3, fighter.ptr, fighter.ptr)
    free_t, free_id = None, None
    for t in range(frames):
        a2 = fighter.arr.get(('alarm', 2), -1)
        if a2 is not None and a2 > 0:
            a2 -= 1; fighter.arr[('alarm', 2)] = a2
            if a2 == 0:
                fighter.arr[('alarm', 2)] = -1
                call(alarm2, fighter.ptr, fighter.ptr)
        call(step, fighter.ptr, fighter.ptr)
        for d in draws: call(d, fighter.ptr, fighter.ptr)
        if free_t is None and ctl.get('is_attacking') == 0: free_t, free_id = t, next_id[0]
    hb = [insts[k] for k in sorted(insts) if k >= first and insts[k].obj == 224]
    after = [h for h in hb if free_id is not None and h.id >= free_id]
    return free_t, hb, after

# Jeff (blue or red, whichever he is in now)
for k, v in dict(plr_controller=1, is_hurt=0, is_fallen=0, is_dead=0, is_attacking=0, key_defend=0, keyp_special=0,
                 plr_energy=100, can_move=1, can_attack=1).items(): ctrl.set(k, v)
jeff.set('x', 400); jeff.set('y', 300); jeff.set('image_xscale', 1); enemy.set('x', 520); ectrl.set('plr_hp', 1900)
for step in (100, 110):
    free_t, hb, after = run_free(step, 110, ctrl, jeff, 'gml_Object_o_jeff_Alarm_3', 'gml_Object_o_jeff_Alarm_2',
                                 'gml_Object_o_jeff_Step_0', ('gml_Object_o_jeff_Draw_0',))
    check(free_t is not None and free_t <= 2 and len(hb) >= 2, f'Jeff power {step}: free after {free_t} frames, {len(hb)} hits ({len(after)} after he is free)')
check(not any(c[0] == 'BAD_SPRITE_DRAW' for c in calls), 'Jeff: no invalid sprite draws')

# Scyther: Event Horizon pulls on its own; the rift fires its lance on its own
for k, v in dict(plr_controller=1, is_hurt=0, is_fallen=0, is_dead=0, is_attacking=0, key_defend=0, keyp_special=0,
                 plr_energy=100, can_move=1, can_attack=1).items(): sc_ctrl.set(k, v)
scy.set('x', 400); scy.set('y', 300); scy.set('image_xscale', 1); foe.set('x', 470); sc_ectrl.set('plr_hp', 1900)
SCY_DRAW = ('gml_Object_o_scyther_Draw_72', 'gml_Object_o_scyther_Draw_0', 'gml_Object_o_scyther_Draw_64')
free_t, hb, after = run_free(100, 100, sc_ctrl, scy, 'gml_Object_o_scyther_Alarm_3', 'gml_Object_o_scyther_Alarm_2',
                             'gml_Object_o_scyther_Step_0', SCY_DRAW)
check(free_t is not None and free_t <= 2 and len(after) >= 3, f'Scyther Event Horizon: free after {free_t} frames; the hole hits {len(after)} times on its own')
free_t, hb, after = run_free(110, 100, sc_ctrl, scy, 'gml_Object_o_scyther_Alarm_3', 'gml_Object_o_scyther_Alarm_2',
                             'gml_Object_o_scyther_Step_0', SCY_DRAW)
check(free_t is not None and free_t <= 2 and len(after) >= 8, f'Scyther Void Lance: free after {free_t} frames; the rift fires the lance by itself ({len(after)} hits)')
check(not any(c[0] == 'BAD_SPRITE_DRAW' for c in calls), 'Scyther: no invalid sprite draws')

# Grey: the axe swing comes at once; Element Overload's cast goes on without him
gr_ctrl = new_inst(431)
for k, v in dict(plr_team=1, plr_dmg=47, plr_energy=100, plr_maxenergy=100, plr_controller=1, is_hurt=0, is_fallen=0,
                 is_dead=0, is_onair=0, is_charging=0, is_running=0, is_attacking=0, key_defend=0, keyp_special=0,
                 can_move=1, can_attack=1).items(): gr_ctrl.set(k, v)
grey = new_inst(687); grey.set('x', 400); grey.set('y', 300); grey.set('image_xscale', 1); grey.set('image_alpha', 1)
call('gml_Object_o_grey_Create_0', grey.ptr, grey.ptr)
grey.set('parent', gr_ctrl.id)
call('gml_Object_o_grey_Alarm_0', grey.ptr, grey.ptr)
gfoe.set('x', 460); g_ectrl.set('plr_hp', 1900)
free_t, hb, after = run_free(100, 60, gr_ctrl, grey, 'gml_Object_o_grey_Alarm_3', 'gml_Object_o_grey_Alarm_2',
                             'gml_Object_o_grey_Step_0', ('gml_Object_o_grey_Draw_0',))
check(free_t is not None and free_t <= 16 and len(hb) >= 1,
      f'Grey Glitch Axe: no wind-up - the swing and its hit-stop, then free after {free_t} frames (56 without; {len(hb)} hit)')
free_t, hb, after = run_free(110, 90, gr_ctrl, grey, 'gml_Object_o_grey_Alarm_3', 'gml_Object_o_grey_Alarm_2',
                             'gml_Object_o_grey_Step_0', ('gml_Object_o_grey_Draw_0',))
check(free_t is not None and free_t <= 3 and len(after) >= 4, f'Grey Element Overload: free after {free_t} frames; the cast lands {len(after)} hits without him')
check(not any(c[0] in GBAD for c in calls), 'Grey: no invalid draws')

# Emerald Bot: the rail beam it fired and the drones it sent out go on while it moves
em_reset(foe_x=3300)
free_t, hb, after = run_free(100, 60, em_ctrl, em, 'emerald_alarm3', 'emerald_alarm2', 'emerald_step', ('emerald_draw',))
beam = [c for c in calls if c[0] == 'draw' and em_name(c[1]) == 'emerald_fx_rail_body.png']
check(free_t is not None and free_t <= 2 and len(hb) == 5 and len(after) >= 4,
      f'Rail Cannon: fires at once, free after {free_t} frames, the beam lands {len(hb)} hits ({len(after)} after)')
check(len(beam) >= 100, f'the beam stays drawn where it was fired ({len(beam)} segments)')
em_reset(foe_x=3150)
free_t, hb, after = run_free(110, 120, em_ctrl, em, 'emerald_alarm3', 'emerald_alarm2', 'emerald_step', ('emerald_draw',))
bolts = [h for h in hb if h.get('sprite_index') == 658 and not is_support(h)]
emp = [h for h in hb if h.get('sprite_index') == 660]
check(free_t is not None and free_t <= 2 and len(bolts) == 6 and len(emp) == 1,
      f'Drone Swarm: free after {free_t} frames; the drones still fire 6 bolts ({len(bolts)}) and the EMP goes off ({len(emp)})')
check(no_bad_draws(), 'Emerald: no invalid sprite draws')
call_at(0x3055e50, 0, 0, 0)

print('[42] Mana Regen (Cheats panel bit 12): the bar refills by itself, for ever')
MR = 0x1000
glob.set('game_gm', 1); glob.set('game_freeze', 0); glob.set('deltatime', 1.0); call('jeff_frame')
match.set('match_over', 0)
for k, v in dict(plr_energy=20, plr_maxenergy=100, is_dead=0, is_hurt=0, is_attacking=0, last_action=0).items(): human.set(k, v)
for k, v in dict(plr_energy=20, plr_maxenergy=100, is_dead=0).items(): cpu.set(k, v)
call_at(0x3055e50, 0, 0, MR)
check(cheat_word() == 0 and call('local_mod_cheat', MR) == 1, 'its own switch: the Coco word never gets it')
def mr_frames(n, f=body, new_frame=True):
    for _ in range(n):
        if new_frame: call('jeff_frame')
        call_at(0x13d1ed4, f.ptr, f.ptr, hit_return, 0, 0)
mr_frames(1)
e1 = human.get('plr_energy')
mr_frames(59)
check(abs(e1 - 20.5) < 1e-9 and abs(human.get('plr_energy') - 50) < 1e-9,
      f'it refills at the game\'s own charging speed: 0.5 a frame, 30 a second ({e1}, {human.get("plr_energy")})')
mr_frames(1, new_frame=False)
check(abs(human.get('plr_energy') - 50) < 1e-9, 'once a frame, however many steps run in it')
human.set('plr_energy', 24)                         # a power spent
mr_frames(31)
held = human.get('plr_energy')
mr_frames(1)
check(held == 24 and abs(human.get('plr_energy') - 24.5) < 1e-9,
      f'after spending it waits half a second (31 frames), then refills again ({held} -> {human.get("plr_energy")})')
glob.set('deltatime', 2.0)
mr_frames(1)
check(abs(human.get('plr_energy') - 25.5) < 1e-9, 'at 30 fps (deltatime 2) it refills twice as much a frame: the same per second')
glob.set('deltatime', 1.0)
human.set('plr_energy', 99.8); mr_frames(3)
check(human.get('plr_energy') == 100, f'it stops at a full bar ({human.get("plr_energy")})')
mr_frames(1, f=bot)
check(cpu.get('plr_energy') == 20, 'a CPU fighter gets none')
glob.set('game_gm', 2); call('jeff_frame')
human.set('plr_energy', 40); mr_frames(10)
check(human.get('plr_energy') == 40, 'online: off (a fight cheat)')
glob.set('game_gm', 1); call('jeff_frame')
call_at(0x3055e50, 0, 0, MR | 1)
human.set('plr_energy', 40); mr_frames(1)
check(human.get('plr_energy') == 100, 'with Infinite Mana on as well, the bar is simply kept full')
call_at(0x3055e50, 0, 0, 0)
human.set('plr_energy', 40); mr_frames(10)
check(human.get('plr_energy') == 40, 'switched off: no regen')

print('[43] Online: a SHARED Infinite Mana, only once both phones (this mod, switch on) have agreed on it')
check(branch_at(0x14e0bc4) == (True, False, J['online_net_event']), "o_control_online's receive event -> online_net_event")
HOOKS[BASE + J['stock_online_net']] = lambda: calls.append(('stock_online_net', X(0)))
OL = new_inst(36)                                        # the online match's controller (socket, tick)
OL.set('socket', 7.0); OL.set('tick', 100.0)
glob.set('otherplrip', ('str', '10.0.0.2')); glob.set('otherplrport', 6510.0)
glob.set('game_gm', 2); glob.set('game_freeze', 0)
human.set('plr_energy', 10); human.set('plr_maxenergy', 100); human.set('is_dead', 0)
cpu.set('plr_energy', 10); cpu.set('plr_maxenergy', 100)
call_at(0x3055e50, 0, 0, 1)                              # Infinite Mana on
call('jeff_frame')                                       # (the game thread applies the online mode each frame)
check(cheat_word() == 0, 'online the Coco word still gets no fight switch')
def ol_frames(n, step=1):
    for _ in range(n):
        OL.set('tick', OL.get('tick') + step); call('jeff_frame')
def packets(): return [dict(zip(('id', 'w', 'm', 'ver', 'nonce', 'seen', 'flags', 'phase', 'pad', 'T'),
                                struct.unpack('<BBBBIIBBHI', pk[3]))) | {'to': (pk[1], pk[2], pk[0])} for pk in udp_sent]
def deliver(nonce, seen, on, phase, T, raw=None):
    pkt = raw if raw is not None else struct.pack('<BBBBIIBBHI', 201, ord('W'), ord('M'), 1, nonce, seen, 1 if on else 0, phase, 0, T)
    bid = next_pbuf[0]; next_pbuf[0] += 1
    addr = alloc(len(pkt)); uc.mem_write(addr, pkt); pbufs[bid] = (addr, len(pkt))
    mid = 9000 + bid
    ds_maps[mid] = {'type': 3.0, 'buffer': float(bid), 'size': float(len(pkt)), 'ip': ('str', '10.0.0.2')}
    OL.set('async_load', float(mid))
    calls.clear(); call_at(0x14e0bc4, OL.ptr, OL.ptr)
    return calls[:]
def mana_step(f=body):
    call_at(0x13d1ed4, f.ptr, f.ptr, hit_return, 0, 0)
udp_sent.clear(); ol_frames(4)
pk = packets()
check(pk and all(p['id'] == 201 and (p['w'], p['m'], p['ver']) == (ord('W'), ord('M'), 1) and p['flags'] == 1 and
                 p['phase'] == 0 and p['nonce'] and p['to'] == ('10.0.0.2', 6510.0, 7.0) for p in pk),
      f'switched on, it says so to the other phone through the match socket ({len(pk)} hello packets)')
me = pk[-1]['nonce']
ol_frames(600)
mana_step()
check(human.get('plr_energy') == 10, 'an opponent without the mod never answers: no mana for anyone')
c = deliver(0, 0, False, 0, 0, raw=bytes([114, 1, 0]) + bytes(9))
check(('stock_online_net', OL.ptr) in c, "the game's own packets still go on to the game's code")
# we lead (a bigger nonce on the other side): hello -> proposal -> ack -> commit -> from T on
peer = me + 1000
deliver(peer, 0, True, 0, 0)
udp_sent.clear(); ol_frames(4)
check(packets() and packets()[-1]['seen'] == peer and packets()[-1]['phase'] == 0,
      'it has seen the other phone, but waits until the other phone has seen it')
deliver(peer, me, True, 0, 0)
udp_sent.clear(); ol_frames(4)
prop = [p for p in packets() if p['phase'] == 1]
T = prop[-1]['T'] if prop else 0
now = int(OL.get('tick'))
check(prop and 290 <= T - now <= 305, f'both on, both seen: the leader proposes a start tick 5 s ahead (T = now + {T - now})')
deliver(peer, me, True, 2, T)                             # the other phone accepts
ol_frames(T - 95 - int(OL.get('tick')))
udp_sent.clear(); ol_frames(10)
check(any(p['phase'] == 3 and p['T'] == T for p in packets()), '90 ticks before T, with the answer in hand, it commits')
mana_step()
check(human.get('plr_energy') == 10, 'not yet: the rule starts at T')
ol_frames(T - int(OL.get('tick')))
human.set('plr_energy', 10); cpu.set('plr_energy', 10)
mana_step(); mana_step(bot)
check(human.get('plr_energy') == 100 and cpu.get('plr_energy') == 100, 'from tick T both fighters have infinite mana')
OL.set('tick', float(T - 5)); human.set('plr_energy', 10)
mana_step()
check(human.get('plr_energy') == 10, 'a tick before T replayed (rollback): still without - the same as the first time')
OL.set('tick', float(T + 50))
call_at(0x3055e50, 0, 0, 0); human.set('plr_energy', 10); mana_step()
check(human.get('plr_energy') == 100, 'once agreed, the switch no longer changes this match')
calls.clear(); OL.set('tick', float(T + 20)); call('impact_gui', match.ptr, match.ptr)
check(any(c[0] == 'text_tf' and 'INFINITE MANA' in (c[1] or '') for c in calls), 'both screens say so when it starts')
call_at(0x3055e50, 0, 0, 1)
# a new match: we follow (a smaller nonce on the other side)
del insts[OL.id]; del by_ptr[OL.ptr]
OL = new_inst(36); OL.set('socket', 7.0); OL.set('tick', 50.0)
udp_sent.clear(); ol_frames(4)
me2 = packets()[-1]['nonce']
human.set('plr_energy', 10); mana_step()
check(me2 != me and human.get('plr_energy') == 10, 'a new match starts over (a new nonce, no rule)')
lead = 1 if me2 > 1 else 0
check(lead, 'the test needs a nonce above 1')
deliver(lead, me2, True, 0, 0)
now = int(OL.get('tick'))
deliver(lead, me2, True, 1, now + 100)                    # too close to accept
udp_sent.clear(); ol_frames(3)
check(not any(p['phase'] == 2 for p in packets()), 'a proposal with less than 120 ticks to spare is not taken')
T2 = int(OL.get('tick')) + 300
deliver(lead, me2, True, 1, T2)
udp_sent.clear(); ol_frames(3)
check(any(p['phase'] == 2 and p['T'] == T2 for p in packets()), 'the follower takes the proposal and answers it')
deliver(lead, me2, True, 3, T2)
ol_frames(T2 - int(OL.get('tick')))
human.set('plr_energy', 10); mana_step()
check(human.get('plr_energy') == 100, 'with the commit before T, the follower has it from T too')
# a follower whose commit never comes drops T
del insts[OL.id]; del by_ptr[OL.ptr]
OL = new_inst(36); OL.set('socket', 7.0); OL.set('tick', 50.0)
udp_sent.clear(); ol_frames(4); me3 = packets()[-1]['nonce']
deliver(1, me3, True, 0, 0); T3 = int(OL.get('tick')) + 300
deliver(1, me3, True, 1, T3)
ol_frames(T3 + 10 - int(OL.get('tick')))
human.set('plr_energy', 10); mana_step()
check(human.get('plr_energy') == 10, 'no commit by T: the follower never starts it')
# switched off at our end: never agreed
del insts[OL.id]; del by_ptr[OL.ptr]
call_at(0x3055e50, 0, 0, 0)
OL = new_inst(36); OL.set('socket', 7.0); OL.set('tick', 50.0)
udp_sent.clear(); ol_frames(10)
check(not udp_sent, 'switched off: nothing is sent')
deliver(1, 0, True, 1, 400)
udp_sent.clear(); ol_frames(400)
human.set('plr_energy', 10); mana_step()
check(not udp_sent and human.get('plr_energy') == 10, 'and nothing is agreed')
c = deliver(5, 0, True, 0, 0, raw=bytes([201, ord('X'), ord('M'), 1]) + bytes(16))
check(('stock_online_net', OL.ptr) in c, 'a packet that is not ours is left to the game')
del insts[OL.id]; del by_ptr[OL.ptr]
glob.set('game_gm', 1); call('jeff_frame')

print('[44] Impossible poo: a CPU difficulty after Very hard (the button, the saved switch, the CPU brain, the damage edge)')
POO = 'impossible_poo.txt'
call_at(0x3055e50, 0, 0, 0)
glob.set('game_gm', 1); glob.set('game_freeze', 0); match.set('match_over', 0); call('jeff_frame')
files.pop(POO, None)
uc.mem_write(BASE + J['poo_state'], struct.pack('<i', -1))          # the file not read yet
def stock_click_stub():
    d = int(glob.get('custom_difficulty'))
    glob.set('custom_difficulty', float({1: 2, 2: 3, 3: 4, 4: 1}.get(d, d)))
    calls.append(('stock_click', d))
HOOKS[BASE + J['stock_difficulty_click']] = stock_click_stub
HOOKS[BASE + J['stock_difficulty_draw']] = lambda: calls.append(('stock_draw',))
HOOKS[BASE + ENG['YYGML_draw_set_font']] = lambda: calls.append(('font', W(0)))
plain_legacy = HOOKS[BASE + ENG['YYGML_CallLegacyFunction']]
def legacy_text():
    if 'draw_text_colour' in VAR_ID.get(sW(4), '?'):
        a = args_pp(8, X(5))
        calls.append(('text_colour', a[2][1], a[0][1], a[1][1], int(a[3][1]), a[7][1]))
        rv_write(X(2), None); ret_x(X(2)); return
    return plain_legacy()
HOOKS[BASE + ENG['YYGML_CallLegacyFunction']] = legacy_text
sprites[770] = 'difficulty marks'; sprites[1770] = 'difficulty button'
btn = new_inst(4410)
for k, v in dict(x=200, y=100, sprite_index=1770, image_index=0, image_alpha=1.0).items(): btn.set(k, v)
btn.set('txt', ('str', 'Difficulty'))
glob.set('col_buttons', float(0x33cc66))
def click():
    calls.clear(); call_at(0x170403c, btn.ptr, btn.ptr); return list(calls)
def draw(room):
    state['test_room'] = room; calls.clear(); call_at(0x170455c, btn.ptr, btn.ptr); return list(calls)
glob.set('custom_difficulty', 4.0)
check(call('impossible_poo') == 0 and ('stock_draw',) in draw(13), 'no file yet: Very Hard is Very Hard, drawn the stock way')
c = click()
check(not [x for x in c if x[0] == 'stock_click'] and glob.get('custom_difficulty') == 4 and files.get(POO) == [1.0],
      f'a click on Very Hard: Impossible poo (the number stays 4, our file says 1) {files.get(POO)}')
check(call('impossible_poo') == 1, 'Impossible poo is on')
c = draw(13)
texts = [x for x in c if x[0] == 'text_colour']
check(('stock_draw',) not in c and [x[1] for x in texts] == ['Difficulty', 'Difficulty', 'Impossible poo', 'Impossible poo'],
      f'the button draws our label under the stock title {[x[1] for x in texts]}')
lab = texts[-1]; shadow = texts[-2]; title = texts[1]
check(lab[2] == 200 - 6 * 14 / 2 and lab[3] == 90 and shadow[2] == lab[2] - 1 and shadow[3] == 91 and shadow[4] == 0,
      f'centred like the stock label, with its shadow ({lab[2]}, {lab[3]}) ({shadow[2]}, {shadow[3]})')
check(title[3] == 66 and title[4] == 0xffffff and ('font', 6) in c and c.index(('font', 6)) < c.index(('font', 0)),
      'the title above it in its own font, white, then the label font')
check(lab[4] & 0xff == 0xff and (lab[4] >> 8 & 0xff) == (lab[4] >> 16) and (lab[4] >> 8 & 0xff) < 0x80,
      f'the label is red ({lab[4]:#08x})')
check(btn.get('col') == float(0x33cc66), 'self.col is left as the stock draw leaves it (the buttons colour)')
spr = [x for x in c if x[0] == 'draw']
check(len(spr) == 1 and spr[0][1] == 1770 and spr[0][10] == 0xffffff, 'the button sprite itself, as the stock draw')
c = draw(36)
marks = [x for x in c if x[0] == 'draw' and x[1] == 770]
check(len(marks) == 5 and [m[6] for m in marks] == [150, 175, 200, 225, 250] and all(m[7] == 118 and m[10] == 0x2020ff for m in marks),
      f'match setup: five red marks where Very Hard has four {[m[6] for m in marks]}')
check([x[1] for x in c if x[0] == 'text_colour'] == ['Impossible poo'] * 2, 'no title outside the settings')
c = draw(2)
check([x[1] for x in c if x[0] == 'text_colour'] == ['Bots: Impossible poo'] * 2, 'room 2 says "Bots: Impossible poo"')
c = click()
check(('stock_click', 4) in c and glob.get('custom_difficulty') == 1 and files.get(POO) == [0.0] and call('impossible_poo') == 0,
      'a click on Impossible poo: Easy (the switch off, then the stock click)')
check(('stock_draw',) in draw(13), 'Easy draws the stock way')
for want in (2, 3, 4):
    c = click()
    check(('stock_click', want - 1) in c and glob.get('custom_difficulty') == want, f'then {want} the stock way')
check(call('impossible_poo') == 0, 'reaching Very Hard again is Very Hard')
click()
check(call('impossible_poo') == 1 and glob.get('custom_difficulty') == 4, 'and the next click Impossible poo again')
uc.mem_write(BASE + J['poo_state'], struct.pack('<i', -1))
check(call('impossible_poo') == 1, 'kept: a new start reads it back from the file')
files[POO] = [0.0]; uc.mem_write(BASE + J['poo_state'], struct.pack('<i', -1))
check(call('impossible_poo') == 0, 'a file saying 0: off')
files[POO] = [1.0]; uc.mem_write(BASE + J['poo_state'], struct.pack('<i', -1))
glob.set('custom_difficulty', 3.0)
check(call('impossible_poo') == 0, 'the switch counts only with the number at 4 (Hard is Hard)')
c = click()
check(('stock_click', 3) in c and files.get(POO) == [0.0], 'a click elsewhere clears a stale switch, then steps the stock way')
check(glob.get('custom_difficulty') == 4 and call('impossible_poo') == 0, 'so Hard steps to Very Hard, not past it')
click()
check(call('impossible_poo') == 1, 'Impossible poo')

# ---- the brain
others = [i for i in insts.values() if i.obj == 431]
saved_dead = [(i, i.get('is_dead')) for i in others]
for i in others: i.set('is_dead', 1)
C2, H2 = new_inst(431), new_inst(431)
CF, HF = new_inst(523), new_inst(491)
for k, v in dict(plr_controller=2, plr_team=21, is_dead=0, plr_energy=100.0, plr_maxenergy=100.0, defend_charge=7.0).items(): C2.set(k, v)
for k, v in dict(plr_controller=1, plr_team=20, is_dead=0, plr_energy=100.0, plr_maxenergy=100.0).items(): H2.set(k, v)
C2.set('plr_child', CF.id); CF.set('parent', C2.id); H2.set('plr_child', HF.id); HF.set('parent', H2.id)
CF.set('energy_skill1_cost', 30.0); CF.set('energy_skill2_cost', 60.0)
KEYS = ('key_left', 'key_right', 'key_up', 'key_down', 'key_defend', 'key_charge', 'keyp_action1', 'keyp_action2', 'keyp_special')
STOCK_KEYS = dict(key_right=1.0, keyp_action1=1.0)
def stock_ai_stub():
    c = by_ptr.get(X(0))
    if c:
        for k in KEYS: c.set(k, STOCK_KEYS.get(k, 0.0))
        calls.append(('stock_ai', c.id))
    ret_x(X(2))
HOOKS[BASE + J['stock_ai_veryhard']] = stock_ai_stub
ai_ret = alloc(16)
BRAIN_BYTES = int(next(l.split()[1] for l in subprocess.run(['nm', '-S', ELF], capture_output=True, text=True).stdout.splitlines()
                       if l.endswith(' brains')), 16)
def reset_fight(dx=40, cf_face=1, hf_face=-1):
    uc.mem_write(BASE + J['brains'], b'\0' * BRAIN_BYTES)            # a fresh brain for each case
    for c in (C2, H2):
        for k in ('is_onair', 'is_attacking', 'is_hurt', 'is_fallen', 'is_defending', 'is_charging'): c.set(k, 0)
        c.set('can_move', 1)
    C2.set('plr_energy', 100.0); C2.set('defend_charge', 7.0)
    for k in ('keyp_action1', 'keyp_action2', 'keyp_special'): H2.set(k, 0)
    CF.set('x', 300); CF.set('y', 250); HF.set('x', 300 + dx); HF.set('y', 250)
    CF.set('image_xscale', cf_face); HF.set('image_xscale', hf_face)
def ai(frames=1, new_frame=True):
    for _ in range(frames):
        if new_frame: call('jeff_frame')
        calls.clear(); call_at(0x111c9f0, C2.ptr, C2.ptr, ai_ret, 0, 0)
    return {k[4:] if k.startswith('key_') else k: C2.get(k) for k in KEYS}
reset_fight()
glob.set('custom_difficulty', 3.0)
k = ai()
check(('stock_ai', C2.id) in calls and k['right'] == 1 and k['keyp_action1'] == 1 and k['defend'] == 0,
      'Very Hard and below: the stock script alone')
glob.set('custom_difficulty', 4.0)
check(call('impossible_poo') == 1, '(Impossible poo on)')
# an attack starting in reach is guarded, 97 times in 100, at once, and never answered with a hit
guarded, late, swung = 0, 0, 0
for ep in range(30):
    reset_fight(); ai(3)
    H2.set('is_attacking', 1)
    swing = False
    for f in range(4):
        k = ai()
        swing = swing or k['keyp_action1'] or k['keyp_action2'] or k['keyp_special']
        if k['defend']:
            guarded += 1; late += f >= 1; swung += swing; break
check(guarded >= 27 and late == 0, f'an attack starting in reach: guarded {guarded}/30, all on its first frame')
check(swung == 0, 'and while it comes it never swings into it')
reset_fight(); ai(3); H2.set('is_attacking', 1)
k = [ai() for _ in range(4)]
H2.set('is_attacking', 0)
check(not ai()['defend'], 'their string over: it stops guarding')
read = 0
for ep in range(20):                                   # it reads the buttons: guarded before the attack starts
    reset_fight(); ai(3)
    H2.set(('keyp_action1', 'keyp_action2', 'keyp_special')[ep % 3], 1)
    read += ai()['defend'] == 1
check(read >= 18, f'an attack or power PRESSED in reach: guarded on that frame {read}/20')
reset_fight(dx=300); ai(3); H2.set('keyp_special', 1)
check(ai()['defend'] == 0, 'a power pressed far away is not (its shot is, once it flies)')
reset_fight(); C2.set('defend_charge', 3.0)
ai(10)
g10 = C2.get('defend_charge')
ai(40)
check(g10 == 4 and C2.get('defend_charge') == 7, f'its guard points come back every 10 frames, up to 7 ({g10}, {C2.get("defend_charge")})')
reset_fight(dx=300); C2.set('plr_energy', 10.0)
ai(20)
check(C2.get('plr_energy') == 20, f'its mana comes back by itself, 30 a second ({C2.get("plr_energy")})')
C2.set('plr_energy', 98.9); ai(2)
check(C2.get('plr_energy') == 99, f'up to one short of a full bar, no further ({C2.get("plr_energy")})')
reset_fight(dx=40, hf_face=1); ai(3); H2.set('is_attacking', 1)
check(not any(ai()['defend'] for _ in range(4)), 'an attack facing the other way is no threat')
reset_fight(dx=300); ai(3); H2.set('is_attacking', 1)
check(not any(ai()['defend'] for _ in range(4)), 'nor one far away')
# a hitbox of theirs about to touch it: guarded at once
first = 0
for ep in range(20):
    reset_fight(); ai(2)
    hb = new_inst(224); hb.set('obj_parent', H2.id); hb.set('x', 318); hb.set('y', 250); hb.set('can_defend', 1)
    k = ai(); first += k['defend'] == 1
    del insts[hb.id]; del by_ptr[hb.ptr]
check(first >= 17, f'a hitbox of theirs touching: guarded on the first frame {first}/20')
reset_fight(); ai(2)
hb = new_inst(224); hb.set('obj_parent', CF.id); hb.set('x', 318); hb.set('y', 250)
check(ai()['defend'] == 0, 'its own hitboxes are not threats')
del insts[hb.id]; del by_ptr[hb.ptr]
# what cannot be guarded: back off and jump
dodged, blocked = 0, 0
for ep in range(20):
    reset_fight(); ai(2)
    hb = new_inst(224); hb.set('obj_parent', H2.id); hb.set('x', 318); hb.set('y', 250); hb.set('can_defend', 0)
    k = ai(); blocked += k['defend'] == 1; dodged += k['left'] == 1 and k['up'] == 1
    del insts[hb.id]; del by_ptr[hb.ptr]
check(blocked == 0 and dodged >= 17, f'an unguardable hitbox: never guarded, backed off and jumped {dodged}/20')
reset_fight(); ai(2); C2.set('defend_charge', 0.0)
hb = new_inst(224); hb.set('obj_parent', H2.id); hb.set('x', 318); hb.set('y', 250); hb.set('can_defend', 1)
k = ai()
check(k['defend'] == 0, 'with its guard broken it does not hold guard')
del insts[hb.id]; del by_ptr[hb.ptr]
# their powers in flight (children of the skill parent, 428)
plain_inum, plain_ifind = HOOKS[BASE + ENG['F_InstanceNumber']], HOOKS[BASE + ENG['F_InstanceFind']]
def skill_kids(obj): return [i for i in insts.values() if i.obj == 4281] if obj == 428 else None
def inum_kids():
    kids = skill_kids(int(args_rv(1, X(4))[0][1]))
    if kids is None: return plain_inum()
    rv_write(X(0), len(kids))
def ifind_kids():
    a = args_rv(2, X(4)); kids = skill_kids(int(a[0][1]))
    if kids is None: return plain_ifind()
    k = int(a[1][1]); rv_write(X(0), kids[k].id if k < len(kids) else -4)
HOOKS[BASE + ENG['F_InstanceNumber']] = inum_kids; HOOKS[BASE + ENG['F_InstanceFind']] = ifind_kids
seen = 0
for ep in range(20):
    reset_fight(dx=300); C2.set('plr_energy', 100.0); ai(2)
    shot = new_inst(4281); shot.set('obj_parent', H2.id); shot.set('x', 450); shot.set('y', 240); shot.set('hspeed', -10)
    k = ai(); seen += k['defend'] == 1
    del insts[shot.id]; del by_ptr[shot.ptr]
check(seen >= 17, f'a power flying at it: guarded {seen}/20')
reset_fight(dx=300); ai(2)
shot = new_inst(4281); shot.set('obj_parent', H2.id); shot.set('x', 450); shot.set('y', 240); shot.set('hspeed', 10)
check(ai()['defend'] == 0, 'one flying away is not')
del insts[shot.id]; del by_ptr[shot.ptr]
# it doesn't get stuck guarding: a power that isn't flying counts only while it touches, and guarding on and on
# with nothing landing on the guard it stops and attacks
reset_fight(); ai(2)
wall = new_inst(4281); wall.set('obj_parent', H2.id); wall.set('x', 330); wall.set('y', 250); wall.set('hspeed', 0)
check(not any(ai()['defend'] for _ in range(10)), 'a turret / wall of theirs that is near but not touching: no threat')
wall.set('x', 305)
run_, longest, swung = 0, 0, 0
for _ in range(100):
    k = ai()
    run_ = run_ + 1 if k['defend'] else 0; longest = max(longest, run_)
    swung += k['keyp_action1'] or k['keyp_action2']
check(longest <= 40 and swung > 0, f'one touching it for ever: it guards at most 40 frames ({longest}), then fights ({swung} presses)')
del insts[wall.id]; del by_ptr[wall.ptr]
reset_fight(); ai(2); H2.set('is_attacking', 1)
run_, longest, swung = 0, 0, 0
for _ in range(100):
    k = ai()
    run_ = run_ + 1 if k['defend'] else 0; longest = max(longest, run_)
    swung += k['keyp_action1'] or k['keyp_action2']
check(longest <= 40 and swung > 0, f'a long wind-up in reach that never lands: guarded {longest} frames, then punished ({swung} presses)')
reset_fight(); ai(2); H2.set('is_attacking', 1)
held = 0
for f in range(100):
    if f % 12 == 11: C2.set('defend_charge', C2.get('defend_charge') - 1)   # a blocked hit costs a guard point
    held += ai()['defend']
check(held >= 85, f'a real string (hits landing on the guard): guarded throughout ({held}/100)')
reset_fight(); ai(2)
hb = new_inst(224); hb.set('obj_parent', H2.id); hb.set('x', 318); hb.set('y', 250); hb.set('can_defend', 0)
k = [ai() for _ in range(6)]
del insts[hb.id]; del by_ptr[hb.ptr]
check(sum(x['up'] for x in k) <= 1 and sum(x['left'] for x in k) >= 4, 'from an unguardable hit it backs off, and jumps once, not every frame')
reset_fight(dx=3, cf_face=-1); ai(2)
k = [ai() for _ in range(4)]
check(not any(x['right'] for x in k) and any(x['keyp_action1'] or x['keyp_action2'] for x in k),
      'right on top of it: no turning back and forth, it just attacks')
HOOKS[BASE + ENG['F_InstanceNumber']] = plain_inum; HOOKS[BASE + ENG['F_InstanceFind']] = plain_ifind
# our fighters' CPUs fire their ultimate on a power press with a full bar: at most every 30 s
uc.mem_write(CF.ptr + 0xb8, struct.pack('<i', 685))            # (object_index is read from the instance itself)
reset_fight(dx=200); H2.set('is_charging', 1)
specials = sum(ai()['keyp_special'] for _ in range(300))
check(specials == 1, f'Jeff (and the others) as the CPU, a full bar: one ultimate, then none for 30 s ({specials} in 5 s)')
C2.set('plr_energy', 70.0)
check(sum(ai()['keyp_special'] for _ in range(60)) >= 1, 'with less than a full bar its ordinary powers go on')
uc.mem_write(CF.ptr + 0xb8, struct.pack('<i', 523))
reset_fight(dx=200); H2.set('is_charging', 1)
check(sum(ai()['keyp_special'] for _ in range(300)) >= 5, 'a stock fighter on a full bar: powers as usual')
# offence
reset_fight(); ai(2); H2.set('is_hurt', 1)
k = ai()
check((k['keyp_action1'] or k['keyp_action2']) and not k['defend'] and not k['left'] and not k['right'],
      'a hurt fighter in reach: hit it')
reset_fight(cf_face=-1); ai(2)
k = ai()
check(k['right'] == 1 and not (k['keyp_action1'] or k['keyp_action2']), 'facing away: turn first, no swing')
reset_fight(); ai(2); H2.set('is_fallen', 1)
k = [ai() for _ in range(5)]
check(not any(x['keyp_action1'] or x['keyp_action2'] or x['keyp_special'] for x in k), 'over a knocked-down fighter it waits')
H2.set('is_fallen', 0)
k = ai()
check(k['keyp_action1'] or k['keyp_action2'], 'and hits it as it gets up')
reset_fight(dx=200); H2.set('is_charging', 1)
k = [ai() for _ in range(3)]
check(any(x['keyp_special'] for x in k) and any(x['keyp_special'] and x['down'] for x in k),
      'at range, at a charging fighter: a power (the second one, with mana for both)')
reset_fight(dx=200); H2.set('is_charging', 1); H2.set('is_defending', 1)
check(not any(ai()['keyp_special'] for _ in range(3)), 'not at a guarding one')
reset_fight(dx=300); C2.set('plr_energy', 10.0); ai(1)
k = ai()
check(k['charge'] == 1 and not k['left'] and not k['right'], 'far, safe and low on mana: it charges')
reset_fight(dx=300); C2.set('plr_energy', 10.0); ai(1); H2.set('is_attacking', 1)
check(ai()['charge'] == 0, 'not while the other one attacks')
reset_fight(dx=120); C2.set('plr_energy', 100.0)
k = [ai() for _ in range(3)]
check(any(x['right'] == 1 for x in k) and not any(x['defend'] or x['left'] for x in k), 'near: it walks straight at it')
# the string: kept going, ended with the second power
reset_fight(); ai(2); H2.set('is_hurt', 1)
C2.set('is_attacking', 0); ai()
C2.set('is_attacking', 1)
k = [ai() for _ in range(8)]
check(all(x['keyp_action1'] or x['keyp_action2'] for x in k), 'it keeps pressing through its own string')
C2.set('is_attacking', 0)
k = ai()
check(k['keyp_special'] == 1 and k['down'] == 1, 'and ends a long string on a reeling fighter with the second power')
C2.set('is_hurt', 1)
k = ai()
check(not any(k[x] for x in k), 'hurt itself: no keys')
# a second call in the same frame repeats the frame's keys
reset_fight(); ai(2); H2.set('is_hurt', 1)
k1 = ai(); k2 = ai(new_frame=False)
check(k1 == k2, 'twice in one frame: the same keys')
glob.set('game_gm', 2); call('jeff_frame')
reset_fight(); H2.set('is_attacking', 1)
k = ai(new_frame=False)
check(k['right'] == 1 and k['keyp_action1'] == 1 and k['defend'] == 0, 'online: the stock script alone')
glob.set('game_gm', 1); call('jeff_frame')
# the damage edge, only between this CPU and a local player
reset_fight(); ai(2)
def hit_by(owner, victim_ctl, victim_fighter, dmg=20, hp=900):
    hb = new_inst(224); hb.set('obj_parent', owner.id)
    call('impact_hit_begin', hb.ptr, victim_fighter.ptr)
    rv_write(hp_slot, hp); rv_write(damage_slot, dmg); rv_write(victim_ref, victim_ctl.id)
    call('combat_subtract', hp_slot, damage_slot, victim_ref, hit_args, 2)
    call('impact_hit_end')
    del insts[hb.id]; del by_ptr[hb.ptr]
    return rv_read(hp_slot)[1]
check(hit_by(C2, H2, HF) == 860, 'its hits take twice the HP (20 -> 40)')
check(hit_by(H2, C2, CF) == 890, 'the player\'s hits on it take half (20 -> 10)')
check(hit_by(C2, H2, HF, dmg=1) == 898 and hit_by(H2, C2, CF, dmg=1) == 899, 'never less than 1')
check(hit_by(cpu, H2, HF) == 880, 'a CPU that is not running the brain: no change')
glob.set('custom_difficulty', 3.0)
check(hit_by(C2, H2, HF) == 880, 'Very Hard and below: no change')
glob.set('custom_difficulty', 4.0)
for _ in range(130): call('jeff_frame')
check(hit_by(C2, H2, HF) == 880, 'the edge lapses two seconds after the brain last ran')
for i, v in saved_dead: i.set('is_dead', v)
for i in (C2, H2, CF, HF, btn):
    insts.pop(i.id, None); by_ptr.pop(i.ptr, None)
HOOKS[BASE + ENG['YYGML_CallLegacyFunction']] = plain_legacy
glob.set('custom_difficulty', 2.0); files.pop(POO, None); uc.mem_write(BASE + J['poo_state'], struct.pack('<i', -1))

print('\nRESULT:', 'ALL PASSED' if not fails else f'{len(fails)} FAILED')
sys.exit(1 if fails else 0)
