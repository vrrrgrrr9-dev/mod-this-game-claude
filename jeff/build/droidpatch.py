"""Add the mod fighters and Character Creator events to game.droid.

usage: droidpatch.py <game.droid in> <game.droid out>

GameMaker data files are full of absolute file offsets, so nothing is inserted in the middle:
* the OBJT pointer list grows by up to six entries into the dead bytes the Coco mod left after it (the
  old copy of object 0 that the mod relocated; both slots verified unreferenced before writing);
* the new object structs, names and event lists are appended at the end of the file (inside the
  last chunk, AUDO, exactly where the mod put its own objects); FORM/AUDO sizes grow.

Event CodeIds index the YYC function table: 0xe65.. are Jeff's, 0xe6d.. Scyther's, 0xe76.. Grey's, 0xe82.. the
zombies', 0xe90.. Emerald Bot's functions appended by src/hooks.c (jeff_initllvm); the rest are reused originals.
Mod objects the input APK already has (a rebuild) get their event lists brought up to the tables.

Also carries the "shaderfix" (from the user's WOTU_Scyther_shaderfix.apk): the game's screen
distortion shader computes `0.05 / d` with d = min(0.25, dot(B,B)), which is 0 at the exact centre
of the effect; it is clamped to >= 0.01 instead. Same length, patched in place in the STRG chunk.
"""
import struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from appearance_assets import ART_ROWS, FIRST_ROW, SECOND_ROWS, template

OBJ_PARENT_CHARACTER = 420
OBJ_PARENT_SOLID = 425
ALARM4 = 3052               # gml_Object_o_plr_erbitobkr_Alarm_4  (parent.can_attack = true)
SOLID = 3057                # gml_Object_o_plr_erbitobkr_Collision_o_parent_solid
# event type -> [(subtype, code id)]  (0 create, 1 destroy, 2 alarm, 3 step, 4 collision, 8 draw:
# subtype 0 = Draw, 64 = Draw GUI, 72 = Draw Begin)
OBJECTS = [
    ('o_jeff', {
        0: [(0, 0xe65)], 1: [(0, 0xe69)],
        2: [(0, 0xe6a), (2, 0xe6b), (3, 0xe6c), (4, ALARM4)],
        3: [(0, 0xe66)], 4: [(OBJ_PARENT_SOLID, SOLID)],
        8: [(0, 0xe67), (64, 0xe68)]}),
    ('o_scyther', {
        0: [(0, 0xe6d)], 1: [(0, 0xe72)],
        2: [(0, 0xe73), (2, 0xe74), (3, 0xe75), (4, ALARM4)],
        3: [(0, 0xe6e)], 4: [(OBJ_PARENT_SOLID, SOLID)],
        8: [(0, 0xe6f), (64, 0xe70), (72, 0xe71)]}),
    ('o_grey', {
        0: [(0, 0xe76)], 1: [(0, 0xe7a)],
        2: [(0, 0xe7b), (2, 0xe7c), (3, 0xe7d), (4, ALARM4)],
        3: [(0, 0xe77)], 4: [(OBJ_PARENT_SOLID, SOLID)],
        8: [(0, 0xe78), (64, 0xe79), (72, 0xe7e)]}),
]


ZOMBIE_EVENTS = {
    0: [(0, 0xe82)], 2: [(0, 0xe85), (2, 0xe87), (3, 0xe86), (4, ALARM4)],
    3: [(0, 0xe83)], 4: [(OBJ_PARENT_SOLID, SOLID)], 8: [(0, 0xe84)],
}
# Emerald Bot Mk-II (src/emerald.c): its own events since v22 (it used the zombies' before)
EMERALD_EVENTS = {
    0: [(0, 0xe90)], 1: [(0, 0xe97)],
    2: [(0, 0xe94), (2, 0xe95), (3, 0xe96), (4, ALARM4)],
    3: [(0, 0xe91)], 4: [(OBJ_PARENT_SOLID, SOLID)],
    8: [(0, 0xe92), (64, 0xe93)]}
OBJECTS.extend([('o_player_zombie', ZOMBIE_EVENTS), ('o_player_toxic_zombie', ZOMBIE_EVENTS),
                ('o_emerald_bot', EMERALD_EVENTS)])
START_SPRITE = {'o_player_zombie': 2296, 'o_player_toxic_zombie': 2306}


# existing objects whose events we take over (the original functions are called from ours) or extend:
# o_plr_custom = the game's custom characters (Character Creation): weapon cinematics
PATCH = [('o_plr_custom', {(3, 0): (0xe7f, 'gml_Object_o_plr_custom_Step_0'),
                           (8, 0): (0xe80, 'gml_Object_o_plr_custom_Draw_0')},
          {1: [(0, 0xe88)], 8: [(64, 0xe81)]}),
         # o_control_game = the match controller: Draw End draws the blood (blood.c); the fighters'
         # controllers (o_player_control) carry the same Draw End for modes without a match
         # controller (blood.c lets only one host draw)
         # Draw GUI End (75) on both plays the impact frames (impact.c)
         ('o_control_game', {}, {8: [(73, 0xe8e), (75, 0xe8f)]}),
         ('o_player_control', {}, {8: [(73, 0xe8e), (75, 0xe8f)]})]

SHADER_FIX = (b'min( 0.25, dot( B,B ) ', b'clamp(dot(B,B),.01,.25')


def u32(d, o): return struct.unpack_from('<I', d, o)[0]


def chunks(d):
    out, p = {}, 8
    while p < len(d):
        out[d[p:p + 4].decode()] = (p + 8, u32(d, p + 4))
        p += 8 + u32(d, p + 4)
    return out


def main():
    src, dst = sys.argv[1:3]
    d = bytearray(open(src, 'rb').read())
    assert d[:4] == b'FORM'
    ch = chunks(d)
    objt, objt_sz = ch['OBJT']
    n = u32(d, objt)
    names = []
    for i in range(n):
        q = u32(d, objt + 4 + 4 * i); s = u32(d, q); names.append(d[s:s + u32(d, s - 4)].decode())
    base_count = 685
    object_names = [name for name, _ in OBJECTS]
    row_names = ['o_creator_' + name + ('2' if name in SECOND_ROWS else '')
                 for name in SECOND_ROWS + ART_ROWS]
    assert base_count + len(OBJECTS) == FIRST_ROW
    assert n in (base_count, base_count + 3, base_count + 5, FIRST_ROW, FIRST_ROW + len(row_names)), 'unexpected object count' 
    assert names[OBJ_PARENT_CHARACTER] == 'o_parent_character', 'unexpected game.droid'
    if n == FIRST_ROW and names[-1] == 'o_cosmic_frog':
        # Same object index, different roster ID. The old fighter is replaced.
        obj = u32(d, objt + 4 + 4 * (n - 1))
        name_at = u32(d, obj)
        new_name = b'o_emerald_bot'
        struct.pack_into('<I', d, name_at - 4, len(new_name))
        d[name_at:name_at + 14] = new_name + b'\0'
        names[-1] = new_name.decode()
    assert names[base_count:] == (object_names + row_names)[:n - base_count], 'unexpected mod objects'
    additions = OBJECTS[n - base_count:]
    list_end = objt + 4 + 4 * n
    # The pointer list may grow only into unreferenced leftovers after OBJT.
    new_rows = row_names if n <= FIRST_ROW else []
    if additions or new_rows:
        import array
        arr = array.array('I')
        arr.frombytes(bytes(d[:len(d) // 4 * 4]))
        for k in range(len(additions) + len(new_rows)):
            assert arr.count(list_end + 4 * k) == 0, f'slot {k} after the object list is referenced'
    # template: copy the physics block of o_green_nature (a working mod character)
    tpl = u32(d, objt + 4 + 4 * names.index('o_green_nature'))
    phys = d[tpl + 9 * 4: tpl + 21 * 4]            # usesPhysics .. kinematic (12 dwords)

    audo, audo_sz = ch['AUDO']
    assert audo + audo_sz == len(d), 'AUDO is expected to be the last chunk'
    base = (len(d) + 3) & ~3
    blob = bytearray()

    def here(): return base + len(blob)

    def put(fmt, *v): blob.extend(struct.pack(fmt, *v))

    objs = []
    for name, events in additions:
        # name string: [len][bytes][0]; pointers point at the bytes
        put('<I', len(name)); name_ptr = here(); blob.extend(name.encode() + b'\0')
        while len(blob) % 4: blob.append(0)
        type_lists = {}
        for etype, evs in events.items():
            ev_ptrs = []
            for sub, code in evs:
                act = here()
                put('<14i', 1, 603, 7, 0, 0, 0, 2, 0, code, 0, -1, 0, 0, 0)
                ev = here()
                put('<III', sub, 1, act)
                ev_ptrs.append(ev)
            lst = here()
            put('<I', len(ev_ptrs)); [put('<I', p) for p in ev_ptrs]
            type_lists[etype] = lst
        for etype in range(15):
            if etype not in type_lists:
                type_lists[etype] = here(); put('<I', 0)
        obj = here()
        put('<I', name_ptr)
        put('<iIIIiIiI', START_SPRITE.get(name, -1), 1, 1, 0, 0, 0, OBJ_PARENT_CHARACTER, 0xffffffff)   # sprite..mask
        blob.extend(phys)
        put('<I', 15); [put('<I', type_lists[t]) for t in range(15)]
        objs.append(obj)


    def single_event(sub, code):
        action = here()
        put('<14i', 1, 603, 7, 0, 0, 0, 2, 0, code, 0, -1, 0, 0, 0)
        event = here()
        put('<III', sub, 1, action)
        at = here()
        put('<II', 1, event)
        return at

    for key, name in zip(SECOND_ROWS + ART_ROWS, new_rows):
        original = u32(d, objt + 4 * (names.index(template(key)) + 1))
        event_offset = 84 + 8 * u32(d, original + 80)
        rec = bytearray(d[original:original + event_offset + 64])
        assert u32(rec, event_offset) == 15
        put('<I', len(name))
        struct.pack_into('<I', rec, 0, here())
        blob.extend(name.encode() + b'\0')
        while len(blob) % 4: blob.append(0)
        struct.pack_into('<I', rec, event_offset + 4, single_event(0, 0xe89))
        struct.pack_into('<I', rec, event_offset + 4 + 6 * 4, single_event(7, 0xe8a))
        objs.append(here())
        blob.extend(rec)

    # Use the stock item widgets for both layers, with the selection swapped for the second layer.
    for key in SECOND_ROWS:
        q = u32(d, objt + 4 * (names.index('o_custom_item_' + key) + 1))
        ev = q + 84 + 8 * u32(d, q + 80)
        replacements = {(6, 7): 0xe8b, (6, 4): 0xe8c, (8, 0): 0xe8d}
        for (kind, sub), code in replacements.items():
            lst = u32(d, ev + 4 * (kind + 1))
            actions = [u32(d, e + 8) for e in (u32(d, lst + 4 * (k + 1)) for k in range(u32(d, lst)))
                       if u32(d, e) == sub and u32(d, e + 4) == 1]
            assert len(actions) == 1, (key, kind, sub)
            struct.pack_into('<I', d, actions[0] + 32, code)

    # mod objects the input already has: bring their events up to the tables above (an event whose
    # code changed is retargeted in place, a missing one is added; e.g. Emerald Bot's own events)
    for name, events in OBJECTS[:max(0, min(len(OBJECTS), n - base_count))]:
        q = u32(d, objt + 4 + 4 * names.index(name))
        ev = q + 84 + 8 * u32(d, q + 80)
        assert u32(d, ev) == 15, f'{name}: unexpected object layout'
        for etype, evs in events.items():
            lst = u32(d, ev + 4 + 4 * etype)
            old_ptrs = [u32(d, lst + 4 + 4 * k) for k in range(u32(d, lst))]
            existing = {u32(d, e): e for e in old_ptrs}
            new_ptrs = []
            for sub, code in evs:
                if sub in existing:
                    e = existing[sub]
                    assert u32(d, e + 4) == 1, f'{name} {etype}/{sub}: expected one action'
                    act = u32(d, e + 8)
                    if u32(d, act + 32) != code:
                        print(f'{name} event {etype}/{sub}: code {u32(d, act + 32):#x} -> {code:#x}')
                        struct.pack_into('<I', d, act + 32, code)
                    continue
                act = here()
                put('<14i', 1, 603, 7, 0, 0, 0, 2, 0, code, 0, -1, 0, 0, 0)
                e = here()
                put('<III', sub, 1, act)
                new_ptrs.append(e)
            if new_ptrs:
                nl = here()
                put('<I', len(old_ptrs) + len(new_ptrs)); [put('<I', x) for x in old_ptrs + new_ptrs]
                struct.pack_into('<I', d, ev + 4 + 4 * etype, nl)
                print(f'{name} event type {etype}: added', [(sub, hex(c)) for sub, c in evs if sub not in existing])

    # take over / extend events of existing objects
    for name, repl, adds in PATCH:
        q = u32(d, objt + 4 + 4 * names.index(name))
        nverts = u32(d, q + 80)                     # physics shape vertex count (then 8 bytes each)
        ev = q + 84 + 8 * nverts
        assert u32(d, ev) == 15, f'{name}: unexpected object layout'
        for (etype, sub), (code, orig) in repl.items():
            lst = u32(d, ev + 4 + 4 * etype)
            hits = 0
            for k in range(u32(d, lst)):
                e = u32(d, lst + 4 + 4 * k)
                if u32(d, e) != sub: continue
                assert u32(d, e + 4) == 1, f'{name} {etype}/{sub}: expected one action'
                act = u32(d, e + 8)
                before = u32(d, act + 32)
                if before != code:
                    print(f'{name} event {etype}/{sub}: code {before:#x} ({orig}) -> {code:#x}')
                    struct.pack_into('<I', d, act + 32, code)
                hits += 1
            assert hits == 1, f'{name} {etype}/{sub}: event not found'
        for etype, evs in adds.items():
            lst = u32(d, ev + 4 + 4 * etype)
            old_ptrs = [u32(d, lst + 4 + 4 * k) for k in range(u32(d, lst))]
            existing = {u32(d, e): e for e in old_ptrs}
            new_ptrs = []
            for sub, code in evs:
                if sub in existing:
                    e = existing[sub]
                    assert u32(d, e + 4) == 1 and u32(d, u32(d, e + 8) + 32) == code, (
                        f'{name} {etype}/{sub}: unexpected existing event')
                    continue
                act = here()
                put('<14i', 1, 603, 7, 0, 0, 0, 2, 0, code, 0, -1, 0, 0, 0)
                e = here()
                put('<III', sub, 1, act)
                new_ptrs.append(e)
            if not new_ptrs:
                continue
            nl = here()
            put('<I', len(old_ptrs) + len(new_ptrs)); [put('<I', x) for x in old_ptrs + new_ptrs]
            struct.pack_into('<I', d, ev + 4 + 4 * etype, nl)
            print(f'{name} event type {etype}: added', [(sub, hex(c)) for sub, c in evs])

    # Remove the retired combo cycler when rebuilding an existing v19/v19.1 APK.
    preview = u32(d, objt + 4 + 4 * names.index('o_custom_char_plr'))
    mouse = u32(d, preview + 84 + 8 * u32(d, preview + 80) + 4 + 4 * 6)
    event_count = u32(d, mouse)
    events = [u32(d, mouse + 4 + 4 * i) for i in range(event_count)]
    kept = [e for e in events if not (
        u32(d, e) == 56 and u32(d, e + 4) == 1 and u32(d, u32(d, e + 8) + 32) == 0xe89
    )]
    if len(kept) != event_count:
        new_list = here()
        put('<I', len(kept))
        for event in kept:
            put('<I', event)
        struct.pack_into('<I', d, preview + 84 + 8 * u32(d, preview + 80) + 4 + 4 * 6, new_list)

    # the distortion shader's divide by zero (see the module docstring)
    strg, strg_sz = ch['STRG']
    old, new = SHADER_FIX
    assert len(old) == len(new)
    k = d.find(old, strg, strg + strg_sz)
    if k >= 0 and d.find(old, k + 1, strg + strg_sz) < 0:
        d[k:k + len(old)] = new
        print(f'shader fix applied at {k:#x}')
    else:
        assert d.find(new, strg, strg + strg_sz) >= 0, 'distortion shader pattern changed'

    # write: grow the pointer list into the dead slots, append blob, fix sizes
    struct.pack_into('<I', d, objt, n + len(objs))
    for k, obj in enumerate(objs):
        struct.pack_into('<I', d, list_end + 4 * k, obj)
    if blob:
        d += b'\0' * (base - len(d))
        d += blob
    struct.pack_into('<I', d, audo - 4, len(d) - audo)
    struct.pack_into('<I', d, 4, len(d) - 8)
    open(dst, 'wb').write(d)
    for k, (name, events) in enumerate(additions):
        print(f'{name} = object {n + k} at {objs[k]:#x}; events', {t: [hex(c) for _, c in v] for t, v in events.items()})


if __name__ == '__main__':
    main()
