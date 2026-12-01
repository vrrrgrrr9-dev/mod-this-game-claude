"""Emerald Bot Mk-II's runtime assets -> gen/emerald_assets.h (the one list the art and the code share)."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from anims import ANIMS
from fx import FX
from mech import OX, OY

SOUNDS = ['servo', 'thrust', 'railcharge', 'railfire', 'blade', 'pew', 'emp', 'lock', 'orbital', 'overdrive', 'claw', 'vent']


def sprites():
    """the body strips, the same strips in OVERDRIVE (EMO_x = EM_x + EM_ANIM_COUNT), the effects, the face"""
    out = [(f'emerald_bot_{n}.png', 'EM_' + n.upper(), k, OX, OY) for n, (k, _, _) in ANIMS.items()]
    out += [(f'emerald_od_{n}.png', 'EMO_' + n.upper(), k, OX, OY) for n, (k, _, _) in ANIMS.items()]
    out += [(f'emerald_fx_{n}.png', 'EMF_' + n.upper(), v[2], v[3], v[4]) for n, v in FX.items()]
    out.append(('emerald_bot_face.png', 'EM_FACE', 1, 0, 0))
    return out


def points():
    """per animation frame: the front fist / cannon tip, the chest core and the thruster nozzle, from the origin,
    facing right"""
    import mech
    out = {}
    for n, (k, keys, loop) in ANIMS.items():
        rows = []
        for p in mech.animate(keys, k, loop):
            m = mech.render(p)[1]
            c, z = mech.LAST_CORE, mech.LAST_NOZZLE
            rows.append((round(m[0] - OX), round(m[1] - OY), round(c[0]), round(c[1]), round(z[0]), round(z[1])))
        out[n] = rows
    return out


def header():
    sp = sprites()
    o = ['/* generated from art/emerald/manifest.py - do not edit */', '#pragma once', '#include <stdint.h>', '']
    o.append('enum {'); o += [f'    {e},' for _, e, *_ in sp]; o.append('    EM_SPRITE_COUNT\n};')
    o.append(f'#define EM_ANIM_COUNT {len(ANIMS)}           /* EMO_x == EM_x + EM_ANIM_COUNT */')
    o.append('enum {'); o += [f'    ES_{n.upper()},' for n in SOUNDS]; o.append('    ES_COUNT\n};')
    o.append('typedef struct { char file[32]; uint8_t frames; int16_t ox, oy; } EmeraldSpriteDef;')
    o.append('static const EmeraldSpriteDef k_emerald_sprites[EM_SPRITE_COUNT] = {')
    for f, e, k, ox, oy in sp:
        assert len(f) < 32, f
        o.append(f'    {{"{f}", {k}, {ox}, {oy}}},')
    o.append('};')
    o.append('static const char k_emerald_sounds[ES_COUNT][24] = {')
    o += [f'    "emerald_{n}.pcm",' for n in SOUNDS]
    o.append('};')
    # every body frame's front fist / cannon tip, chest core and thruster nozzle: k_em_points[k_em_point_first[anim]
    # + frame] = {fist x, y, core x, y, nozzle x, y} from the origin, facing right (k_em_point_first: -1 = none)
    pts = points()
    first, flat = [], []
    where = {}
    for f, e, k, ox, oy in sp:
        n = f[len('emerald_bot_'):-4] if f.startswith('emerald_bot_') else (
            f[len('emerald_od_'):-4] if f.startswith('emerald_od_') else None)
        if n in where:
            first.append(where[n])                       # (an overdrive strip: the same pose, the same points)
        elif n in pts:
            where[n] = len(flat); first.append(len(flat)); flat += pts[n]
        else:
            first.append(-1)
    o.append(f'#define EM_POINT_COUNT {len(flat)}')
    o.append('static const int16_t k_em_point_first[EM_SPRITE_COUNT] = {' + ', '.join(map(str, first)) + '};')
    o.append('static const int8_t k_em_points[EM_POINT_COUNT][6] = {')
    for i in range(0, len(flat), 4):
        o.append('    ' + ' '.join('{%d, %d, %d, %d, %d, %d},' % q for q in flat[i:i + 4]))
    o.append('};')
    return '\n'.join(o) + '\n'


if __name__ == '__main__':
    open(sys.argv[1], 'w').write(header())
