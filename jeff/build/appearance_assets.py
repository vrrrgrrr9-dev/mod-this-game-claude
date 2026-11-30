"""Shared Creator row order and layered sprite metadata."""
from pathlib import Path
import struct
import re

SECOND_ROWS = ('back', 'bottom', 'design', 'face', 'feet', 'hair',
               'hat', 'mask', 'overall', 'overtop', 'top')
ART_ROWS = ('body_png', 'walk_png')
FIRST_ROW = 691
ART_TEMPLATES = {'body_png': 'o_custom_b_body', 'walk_png': 'o_custom_b_pose'}
NATIVE_POSES = {'charge', 'crouch', 'defend', 'fall', 'fallen', 'hurt', 'hurt_down', 'hurt_up',
                'jump', 'kick1', 'punch1', 'punch2', 'punch3', 'run',
                'stand', 'stand1', 'stand2', 'stand3', 'throw', 'walk'}

def template(name):
    return ART_TEMPLATES.get(name, 'o_custom_b_' + name)

def u32(data, at):
    return struct.unpack_from('<I', data, at)[0]

def table(data, chunk):
    start = 8
    while start < len(data):
        size = u32(data, start + 4)
        if data[start:start + 4] == chunk:
            return start + 8
        start += 8 + size
    raise ValueError(f'No {chunk!r} table')

def entries(data, chunk):
    start = table(data, chunk)
    for i in range(u32(data, start)):
        at = u32(data, start + 4 * (i + 1))
        name = u32(data, at)
        yield i, at, data[name:name + u32(data, name - 4)].decode()

def codes(data, at):
    events = at + 84 + 8 * u32(data, at + 80)
    assert u32(data, events) == 15
    for category in range(15):
        group = u32(data, events + 4 * (category + 1))
        for i in range(u32(data, group)):
            event = u32(data, group + 4 * (i + 1))
            if u32(data, event + 4) == 1:
                yield (category, u32(data, event)), u32(data, u32(data, event + 8) + 32)

def build_header(game, target, engine):
    data = Path(game).read_bytes()
    objects = {name: (i, dict(codes(data, at))) for i, at, name in entries(data, b'OBJT')}
    lines = ['/* Generated from the base APK. */',
             f'enum {{ CREATOR_FIRST_ROW = {FIRST_ROW}, SECOND_ROWS = {len(SECOND_ROWS)} }};',
             'static const AppearanceRow appearance_rows[] = {']
    for name in SECOND_ROWS + ART_ROWS:
        obj, event = objects[template(name)]
        item_obj, item = objects.get('o_custom_item_' + name, (-1, {}))
        create_item = item.get((0, 0), -1)
        callbacks = [create_item + i for i in (2, 3, 4)] if create_item >= 0 else [-1, -1, -1]
        for key, code, hooked in zip(((6, 7), (6, 4), (8, 0)), callbacks, range(0xe8b, 0xe8e)):
            assert item.get(key, -1) in (code, hooked)
        fields = [obj, event[(0, 0)], event[(6, 7)], item_obj, *callbacks]
        text = {'body_png': 'Body PNG', 'walk_png': 'Walk PNG', 'overtop': 'Over Top 2'}.get(name, name.title() + ' 2')
        lines.append('    { ' + ', '.join(map(str, fields)) + f', "{text}" }},')
    offsets = {name: int(va, 16) for name, va in
               re.findall(r'(g_VAR_temp_\w+) = (0x[0-9a-f]+);', Path(engine).read_text())}
    base = offsets['g_VAR_temp_back']
    lines += ['};', 'static const unsigned char item_rows[] = {']
    for index, name in enumerate(SECOND_ROWS, 1):
        lines.append('    [%d] = %d,' % (objects['o_custom_item_' + name][0], index))
    lines += ['};', 'static const int layer_offsets[][2] = {']
    for name in SECOND_ROWS:
        lines.append('    { %d, %d },' % (offsets['g_VAR_temp_' + name] - base,
                                         offsets['g_VAR_temp_' + name + 'col'] - base))
    lines += ['};', 'static const unsigned short appearance_sprites[1433 - 1043] = {']
    for i, at, full in entries(data, b'SPRT'):
        if not (1043 <= i <= 1432 and full.startswith('s_plr_custom_')):
            continue
        name = full.removeprefix('s_plr_custom_')
        if name in NATIVE_POSES:
            kind = 254
        else:
            pose, _, layer = name.rpartition('_')
            if pose not in NATIVE_POSES or layer not in (*SECOND_ROWS, 'arms', 'belt', 'head', 'pup'):
                continue
            kind = SECOND_ROWS.index(layer) + 1 if layer in SECOND_ROWS else 255
        assert u32(data, at + 56) == 0xffffffff
        count = u32(data, at + 84)
        assert 0 < count <= 255
        lines.append(f'    [{i} - 1043] = {count} * 256 + {kind},  /* {name} */')
    lines.append('};')
    Path(target).write_text('\n'.join(lines) + '\n')
