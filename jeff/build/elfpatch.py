"""Inject Jeff's linked blob (jeff.elf) into libyoyo.so and wire the hooks.

usage: elfpatch.py <libyoyo.so in> <jeff.elf> <libyoyo.so out>

* appends the blob's two PT_LOAD segments (RX code at 0x3600000, RW data/bss at 0x3700000),
  16 KiB aligned like the rest of the library;
* moves the program header table into the reserved .phdrs area at the start of the RX segment
  (the old table has no room for two more entries) and updates PT_PHDR / e_phoff / e_phnum;
* installs version-checked branches for the roster, combat, and the extra Creator effect slots.
"""
import struct, subprocess, sys

PAGE = 0x4000
PT_LOAD, PT_PHDR = 1, 6
INJ_VA, INJ_OFF = 0x3000000, 0x1d20000          # the Coco mod's code segment
# site, expected original target, link, replacement
BASE_BRANCHES = [
    (0x966ea0, 0x3000000, False, 'jeff_initllvm'),
    (0x13b89a0, 0x3044a70, False, 'jeff_get_char'),
    (0x3043844, 0x3043880, True, 'jeff_charsel_ext'),
    (0x3043860, 0x3043880, True, 'jeff_charsel_ext'),
    (0x303d640, 0x303c3d0, True, 'jeff_cheat_button_pause'),
]
FEATURE_BRANCHES = [
    (0x159f8e0, 0x303e1d0, False, 'creator_button_start'),
    (0x15a07b8, 0x303e210, True, 'creator_button_spawn'),
    (0x152ed04, 0x303f290, True, 'creator_appearance_delete'),
    (0x113b4a0, 0x3002980, False, 'combat_collision'),
    (0x113d404, 0x30036f0, True, 'combat_subtract_bridge'),
    (0x113e268, 0x30036f0, True, 'combat_subtract_bridge'),
    (0x113f79c, 0x30036f0, True, 'combat_subtract_bridge'),
    (0x11417e0, 0x30036f0, True, 'combat_subtract_bridge'),
    (0x156406c, 0x303e030, False, 'extra_effect_preview'),
    (0x1569f54, 0x303e760, True, 'extra_palette_click'),
    (0x159f528, 0x303e760, True, 'extra_palette_click'),
    (0x1310bf4, 0x1b8a440, True, 'extra_palette_selected'),
    (0x3040e30, 0x303e740, True, 'extra_effect_draw'),
    (0x132e820, 0x1b8a440, True, 'extra_effect_shader_ok'),
    (0x1993e7c, 0x3040550, True, 'extra_effect_body'),
    (0x1998018, 0x3040550, True, 'extra_effect_foreground'),
    (0x1389ba0, 0x1b8a7b0, True, 'practice_recover_bridge'),
    (0x156c410, 0x1b8b250, True, 'creator_picker_content'),
    (0x1553d38, 0x1b8b250, True, 'creator_save_content'),
    (0x10cec60, 0x1b8a490, True, 'preset_projectile_spawn'),  # shared instance_create script
    (0x1576420, 0x3001fc0, False, 'creator_move_click_0'),
    (0x1577a9c, 0x3001ff0, False, 'creator_move_click_1'),
    (0x1590d44, 0x3002260, False, 'creator_move_click_2'),
    (0x15923c0, 0x3002290, False, 'creator_move_click_3'),
    (0x1593a3c, 0x30022c0, False, 'creator_move_click_4'),
    (0x15956a0, 0x30022f0, False, 'creator_move_click_5'),
]
BASE_RAW = [
    (0x3055e50, [0x90000068, 0x12002049, 0xf943bd08, 0x889ffd09, 0xd65f03c0], 'jeff_cheats_set'),
    (0xaeb6a4, [0xfc180fea, 0x6d0123e9], 'jeff_process_hook'),
]
FEATURE_RAW = [
    (0x13d1ed4, [0xfc190fe8, 0xa9017bfd], 'combat_plr_step'),
    (0x14e0bc4, [0xfc180fea, 0x6d0123e9], 'online_net_event'),   # o_control_online's receive event
    (0x170403c, [0xd10283ff, 0xfd0023e8], 'difficulty_click'),   # the difficulty button: Mouse_7
    (0x170455c, [0x6db82beb, 0x6d0123e9], 'difficulty_draw'),    # and its Draw_0
    (0x111c9f0, [0x6db923e9, 0xa9017bfd], 'ai_veryhard'),        # scr_ai_veryhard (Impossible poo's brain)
    (0x11708c0, [0x6db733ed, 0x6d012beb], 'creator_combo_dispatch'),
    (0x157725c, [0xd10443ff, 0xa90d7bfd], 'creator_move_draw_0'),
    (0x15788d8, [0xd10443ff, 0xa90d7bfd], 'creator_move_draw_1'),
    (0x1591b80, [0xd10443ff, 0xa90d7bfd], 'creator_move_draw_2'),
    (0x15931fc, [0xd10443ff, 0xa90d7bfd], 'creator_move_draw_3'),
    (0x1594878, [0xfc1a0fe8, 0xa900fbfd], 'creator_move_draw_4'),
    (0x15964dc, [0xfc1a0fe8, 0xa900fbfd], 'creator_move_draw_5'),
    (0x16e4868, [0xfc190fe8, 0xa9017bfd], 'draw_roster_card'),
    (0x1142b14, [0xa9ba7bfd, 0xa9016ffc], 'preset_combo_normal'),
    (0x1144df4, [0xa9ba7bfd, 0xa9016ffc], 'preset_combo_uppercut'),
]

# Exact call-count guards identify the three audited native scripts.
# Start, end, target, number of calls, replacement
SCOPED_CALLS = [
    (0x132c824, 0x13447fc, 0x1b8a4a0, 167, 'extra_effect_set'),
    (0x114570c, 0x114ad14, 0x1b8b050, 9, 'preset_combo_normal'),
    (0x114570c, 0x114ad14, 0x1b8b060, 1, 'preset_combo_uppercut'),
    (0x11ffa40, 0x1205b00, 0x1b8b050, 12, 'preset_combo_normal'),
    (0x11ffa40, 0x1205b00, 0x1b8b060, 1, 'preset_combo_uppercut'),
]

CREATOR_DRAW_CALLS = [
    (0x1344b44, 0x1352c44, 0x1b8a740, 84, 'creator_draw_layer'),
    (0x1993170, 0x1999754, 0x1b8a740, 18, 'creator_draw_layer'),
]
V19_3_CALLS = SCOPED_CALLS + CREATOR_DRAW_CALLS
# The Creator's preview draws inline inside scr_custom_char_content.
V19_4_CALLS = V19_3_CALLS + [
    (0x1305d90, 0x130fe80, 0x1b8a740, 93, 'creator_draw_layer'),
]

# Instance writes from the original moves and the shared melee helpers.
# The hook changes colors only during playback of an equipped Creator move.
MOVE_SCRIPTS = [
    (0x1142b14, 0x114570c, 12, 0),   # Melee helpers
    (0x114570c, 0x114ab18, 15, 3),   # Arashi
    (0x114ad14, 0x1157d4c, 39, 37),  # Azrael
    (0x1157f48, 0x1161e74, 27, 20),  # Berserker
    (0x11e2164, 0x11ec4a0, 67, 16),  # Dakar
    (0x11f2200, 0x11fb1b0, 54, 16),  # Delta Dakar
    (0x11ffa40, 0x1205904, 14, 12),  # Erbito
    (0x1205b00, 0x120c020, 21, 12),  # Erbito T1
    (0x120c21c, 0x1212cdc, 23, 14),  # Erbito Blue
    (0x1212ed8, 0x1218c4c, 23, 12),  # Erbito Black
    (0x1218e48, 0x1220c00, 29, 20),  # Black Rose
    (0x12321d0, 0x12373ac, 19, 6),   # Kaaru
    (0x12375a8, 0x123cc6c, 21, 8),   # Cursed Kaaru
    (0x125b570, 0x1264cac, 50, 16),  # Ultiman
    (0x12696d8, 0x126e8e4, 15, 6),   # Yukiko
]
MOVE_COLOR_CALLS = V19_4_CALLS + [(start, end, 0x1b8a4a0, writes, 'preset_effect_color')
                                 for start, end, writes, _ in MOVE_SCRIPTS]
RELEASE_CALLS = MOVE_COLOR_CALLS + [(start, end, 0x1b8a490, calls, 'preset_projectile_spawn')
                                    for start, end, _, calls in MOVE_SCRIPTS if calls]
CALL_TABLES = {b'WOTU19P1': SCOPED_CALLS, b'WOTU19P2': V19_3_CALLS,
               b'WOTU19P3': V19_4_CALLS, b'WOTU19P4': MOVE_COLOR_CALLS, b'WOTU19P5': RELEASE_CALLS}


def read_phdrs(d):
    phoff, = struct.unpack_from('<Q', d, 0x20)
    phentsize, phnum = struct.unpack_from('<HH', d, 0x36)
    assert phentsize == 56
    return [list(struct.unpack_from('<IIQQQQQQ', d, phoff + i * 56)) for i in range(phnum)]


def va2off(phdrs, va):
    for p in phdrs:
        if p[0] == PT_LOAD and p[3] <= va < p[3] + p[5]:
            return va - p[3] + p[2]
    raise ValueError(hex(va))


def enc_b(pc, target, link=False):
    off = (target - pc) >> 2
    assert -(1 << 25) <= off < (1 << 25), 'branch out of range'
    return (0x94000000 if link else 0x14000000) | (off & 0x3ffffff)


def dec_b(w, pc):
    if (w & 0x7c000000) != 0x14000000:
        return None, None
    imm = w & 0x3ffffff
    if imm & 0x2000000:
        imm -= 0x4000000
    return pc + imm * 4, bool(w >> 31)


def symbols(elf):
    out = subprocess.run(['nm', elf], capture_output=True, text=True, check=True).stdout
    return {p[2]: int(p[0], 16) for p in (l.split() for l in out.splitlines()) if len(p) == 3}


def main():
    src, blob, dst = sys.argv[1:4]
    d = bytearray(open(src, 'rb').read())
    j = open(blob, 'rb').read()
    sym = symbols(blob)
    ph = read_phdrs(d)
    jph = [p for p in read_phdrs(j) if p[0] == PT_LOAD]
    assert len(jph) == 2, 'expected RX + RW segments in jeff.elf'
    rx, rw = jph
    for p in ph:
        if p[0] == PT_LOAD:
            assert not (p[3] < rw[3] + rw[5] and rx[3] < p[3] + p[5]), 'VA overlap with existing segment'

    # --- append segments -------------------------------------------------------------------
    def append_seg(seg):
        nonlocal d
        off = (len(d) + PAGE - 1) // PAGE * PAGE
        d += b'\0' * (off - len(d))
        filesz = seg[5]
        d += j[seg[2]:seg[2] + filesz]
        return off
    rx_off = append_seg(rx)
    rw_off = append_seg(rw)

    # --- new program header table -----------------------------------------------------------
    new = []
    last_load = max(i for i, p in enumerate(ph) if p[0] == PT_LOAD)
    for i, p in enumerate(ph):
        if p[0] == PT_PHDR:
            p = list(p)
            p[2], p[3], p[4] = rx_off, rx[3], rx[3]
            p[5] = p[6] = (len(ph) + 2) * 56
        new.append(p)
        if i == last_load:
            new.append([PT_LOAD, 5, rx_off, rx[3], rx[3], rx[5], rx[6], PAGE])
            new.append([PT_LOAD, 6, rw_off, rw[3], rw[3], rw[5], rw[6], PAGE])
    table = b''.join(struct.pack('<IIQQQQQQ', *p) for p in new)
    assert len(table) <= 0x400, 'reserved .phdrs area too small'
    d[rx_off:rx_off + len(table)] = table
    struct.pack_into('<Q', d, 0x20, rx_off)
    struct.pack_into('<H', d, 0x38, len(new))

    # --- hooks ------------------------------------------------------------------------------
    ph2 = [p for p in new]
    calls = []
    for start, end, target, expected_count, name in RELEASE_CALLS:
        matches = [va for va in range(start, end, 4)
                   if struct.unpack_from('<I', d, va2off(ph2, va))[0] == enc_b(va, target, True)]
        assert len(matches) == expected_count, (name, hex(start), len(matches))
        calls.extend((va, target, True, name) for va in matches)
    for va, exp, is_bl, name in BASE_BRANCHES + FEATURE_BRANCHES + calls:
        off = va2off(ph2, va)
        w, = struct.unpack_from('<I', d, off)
        tgt, bl = dec_b(w, va)
        if tgt != exp or bl != is_bl:
            sys.exit(f'unexpected instruction at {va:#x}: {w:#010x} (target {tgt}); is this the WOTU_COCO69 libyoyo.so?')
        struct.pack_into('<I', d, off, enc_b(va, sym[name], is_bl))
        if name not in ('extra_effect_set', 'preset_combo_normal', 'preset_combo_uppercut',
                        'creator_draw_layer', 'preset_effect_color', 'preset_projectile_spawn'):
            print(f'patched {va:#x}: -> {name} @ {sym[name]:#x}')

    # cheats for local fights only (src/hooks.c): an instruction replaced by a branch, each site
    # checked word for word first
    for va, words, name in BASE_RAW + FEATURE_RAW:
        off = va2off(ph2, va)
        got = list(struct.unpack_from(f'<{len(words)}I', d, off))
        if got != words:
            sys.exit(f'unexpected code at {va:#x}: {[hex(w) for w in got]}; is this the WOTU_COCO69 libyoyo.so?')
        struct.pack_into('<I', d, off, enc_b(va, sym[name]))
        print(f'patched {va:#x}: b {name} @ {sym[name]:#x}')
    cheat_word, = struct.unpack_from('<I', d, va2off(ph2, 0x3060000))
    if cheat_word != 0x1f:                         # COCO_CHEATS_DEFAULT in src/hooks.c
        sys.exit(f'the Coco cheat word defaults to {cheat_word:#x}, expected 0x1f')

    # Compress each address into a 2-byte word offset from the corresponding script's start.
    # Records live after the blob, out of the mapped image and clear of runtime execution.
    encoded = bytearray()
    for start, end, target, count, name in RELEASE_CALLS:
        sites = [va for va, original, link, replacement in calls
                 if start <= va < end and original == target and replacement == name]
        assert len(sites) == count
        encoded.extend(struct.pack(f'<{count}H', *((va - start) // 4 for va in sites)))
    d += encoded + b'WOTU19P5' + struct.pack('<I', len(encoded))
    open(dst, 'wb').write(d)
    print(f'RX {rx[3]:#x} off {rx_off:#x} size {rx[5]:#x}; RW {rw[3]:#x} off {rw_off:#x} '
          f'filesz {rw[5]:#x} memsz {rw[6]:#x}; phnum {len(new)}; out {len(d)} bytes')


if __name__ == '__main__':
    main()
