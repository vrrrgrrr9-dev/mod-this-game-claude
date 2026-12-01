"""Emerald Bot Mk-II "Jade Sentinel": the mech rig, rendered as crisp pixel art.

A side-view skeleton (hip, torso, head, two-segment arms and legs, a thruster pack) carries armour
plates drawn as polygons. Each plate is filled, then every one of its edges is lit by the direction
it faces (upper-left light: lit edges get a highlight pixel line, edges facing away a shade line),
then outlined on its own, so limbs read clearly against each other. Far-side limbs are darker.
Glowing parts (the emerald core, the visor eye, wrist emitters, thruster flames, the energy blade,
the cannon's charge) are drawn last, without outline.

Angles are degrees from straight down; positive swings toward the front (facing right).
"""
import math
from PIL import Image, ImageDraw

W, H = 112, 96
OX, OY = 56, 88                     # the feet's centre on the ground, in the frame

INK = (7, 18, 15, 255)
J = [(14, 52, 40), (24, 92, 66), (36, 146, 98), (74, 210, 142), (176, 255, 212)]     # jade, dark -> light
S = [(18, 24, 30), (36, 46, 56), (62, 78, 92), (108, 128, 144)]                   # steel
G = [(150, 104, 30), (226, 180, 76), (255, 230, 160)]                               # gold trim
E = [(30, 230, 130), (120, 255, 190), (232, 255, 244)]                              # emerald glow
VISOR = (5, 12, 14)
LIGHT = (-0.55, -0.83)
SC = 0.86                           # the rig's size: ~64 px from sole to crest, a head taller than a fighter


def lerp(a, b, t):
    return a + (b - a) * t


def tone(c, k):
    return tuple(max(0, min(255, int(v * k))) for v in c[:3])


class Rig:
    """Positions of every joint for one pose."""

    def __init__(self, p):
        self.p = p
        t = math.radians(p['torso'])
        self.u = (math.sin(t), -math.cos(t))          # torso up
        self.f = (math.cos(t), math.sin(t))           # torso forward
        self.hip = (p['hx'], p['hy'])

    def T(self, a, b):                                # torso frame: a forward, b up from the hip
        a *= SC; b *= SC
        return (self.hip[0] + self.f[0] * a + self.u[0] * b, self.hip[1] + self.f[1] * a + self.u[1] * b)

    @staticmethod
    def limb(joint, ang, x, y):                       # limb frame: y along the limb, x across (front)
        a = math.radians(ang)
        d, c = (math.sin(a), math.cos(a)), (math.cos(a), -math.sin(a))
        x *= SC; y *= SC
        return (joint[0] + c[0] * x + d[0] * y, joint[1] + c[1] * x + d[1] * y)

    def head(self, x, y):                             # head frame at the neck: x forward, y up
        a = math.radians(self.p['torso'] + self.p['head'])
        u, f = (math.sin(a), -math.cos(a)), (math.cos(a), math.sin(a))
        n = self.T(1, 27)
        x *= SC; y *= SC
        return (n[0] + f[0] * x + u[0] * y, n[1] + f[1] * x + u[1] * y)


class Canvas:
    def __init__(self):
        self.img = Image.new('RGBA', (W, H), (0, 0, 0, 0))

    def part(self, pts, base, light=None, shade=None, outline=True, details=None):
        """one armour plate: filled, edge-lit, outlined, composited on top"""
        pts = [(x + OX, y + OY) for x, y in pts]
        layer = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        mask = Image.new('L', (W, H), 0)
        ImageDraw.Draw(mask).polygon(pts, fill=255)
        d = ImageDraw.Draw(layer)
        d.polygon(pts, fill=base + (255,))
        n = len(pts)
        area = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
        for i in range(n):
            (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % n]
            ex, ey = x1 - x0, y1 - y0
            ln = math.hypot(ex, ey) or 1
            nx, ny = (ey / ln, -ex / ln) if area > 0 else (-ey / ln, ex / ln)     # outward normal
            dot = nx * LIGHT[0] + ny * LIGHT[1]
            if dot > 0.3 and light:
                d.line([(x0, y0), (x1, y1)], fill=light + (255,), width=1)
            elif dot < -0.35 and shade:
                d.line([(x0, y0), (x1, y1)], fill=shade + (255,), width=1)
        if details:
            details(d, lambda q: (q[0] + OX, q[1] + OY))
        layer.putalpha(Image.composite(layer.getchannel('A'), Image.new('L', (W, H), 0), mask))
        if outline:
            m = layer.getchannel('A').point(lambda v: 255 if v > 0 else 0)
            grown = Image.new('L', (W, H), 0)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                grown.paste(255, (0, 0), m.transform(m.size, Image.AFFINE, (1, 0, -dx, 0, 1, -dy)))
            ring = Image.composite(grown, Image.new('L', (W, H), 0), m.point(lambda v: 0 if v else 255))
            ink = Image.new('RGBA', (W, H), INK)
            ink.putalpha(ring)
            self.img.alpha_composite(ink)
        self.img.alpha_composite(layer)

    def glow(self, pts, col):
        ImageDraw.Draw(self.img).polygon([(x + OX, y + OY) for x, y in pts], fill=col + (255,))

    def dot(self, x, y, r, col):
        x += OX; y += OY
        ImageDraw.Draw(self.img).ellipse((x - r, y - r, x + r, y + r), fill=col + (255,))

    def px(self, x, y, col):
        x, y = int(round(x + OX)), int(round(y + OY))
        if 0 <= x < W and 0 <= y < H:
            self.img.putpixel((x, y), col + (255,))


DEFAULT = dict(hx=0.0, hy=-27.0, torso=4.0, head=-3.0,
               fu=18.0, fe=62.0, bu=6.0, be=78.0,              # arms: front / back upper angle, elbow bend
               ft=10.0, fk=20.0, ff=0.0, bt=-12.0, bk=16.0, bf=0.0,   # legs: thigh, knee bend, foot angle
               thrust=0.0, blade=0.0, cannon=0.0, charge=0.0, eye=1.0, core=1.0, ground=1.0,
               fist=1.0, hurt=0.0, guard=0.0, drones=0.0, shake=0.0)


def leg_points(rig, which):
    p = rig.p
    hipj = rig.T(2 if which == 'f' else -2, 0)
    th = p['ft'] if which == 'f' else p['bt']
    sh = th - (p['fk'] if which == 'f' else p['bk'])
    knee = Rig.limb(hipj, th, 0, 15)
    ankle = Rig.limb(knee, sh, 0, 15)
    return hipj, knee, ankle, th, sh


def foot_bottom(rig):
    ys = []
    for w in 'fb':
        _, _, ankle, _, _ = leg_points(rig, w)
        fa = rig.p['ff'] if w == 'f' else rig.p['bf']
        ys += [Rig.limb(ankle, 90 + fa, x, y)[1] for x, y in ((-4, -6), (4, -7), (4, 11), (-2, 12))]
    return max(ys)


def draw_leg(cv, rig, which, far):
    k = 0.7 if far else 1.0
    jj = [tone(c, k) for c in J]; ss = [tone(c, k) for c in S]
    hipj, knee, ankle, th, sh = leg_points(rig, which)
    L = Rig.limb
    cv.part([L(hipj, th, x, y) for x, y in ((-5, -2), (5, -2), (4, 15), (-4, 15))], ss[1], ss[2], ss[0])   # thigh
    cv.part([L(hipj, th, x, y) for x, y in ((-1, 2), (6, 1), (6, 11), (-1, 12))], jj[2], jj[3], jj[1])    # thigh plate
    cv.part([L(knee, sh, x, y) for x, y in ((-4, -1), (5, -2), (6, 6), (4, 15), (-4, 15), (-5, 6))], jj[2], jj[3], jj[1])  # shin
    cv.part([L(knee, sh, x, y) for x, y in ((0, -5), (7, -4), (8, 2), (1, 3))], jj[3], jj[4], jj[2])     # knee guard
    for t in (4.0, 6.0, 8.0):                                                                           # shin light strip
        q = L(knee, sh, 3.6, t); cv.px(q[0], q[1], E[1] if not far else tone(E[0], 0.75))
    fa = rig.p['ff'] if which == 'f' else rig.p['bf']
    cv.part([L(ankle, 90 + fa, x, y) for x, y in ((-4, -6), (4, -7), (4, 11), (-2, 12), (-4, 4))], ss[1], ss[2], ss[0])   # foot
    cv.part([L(ankle, 90 + fa, x, y) for x, y in ((-4, 4), (3, 4), (3, 12), (-2, 12))], jj[2], jj[3], jj[1])   # toe cap


def draw_arm(cv, rig, which, far):
    p = rig.p
    k = 0.7 if far else 1.0
    jj = [tone(c, k) for c in J]; ss = [tone(c, k) for c in S]; gg = [tone(c, k) for c in G]
    sh = rig.T(8, 21) if which == 'f' else rig.T(-6, 22)            # three-quarter view: the chest between the arms
    ua = p['fu'] if which == 'f' else p['bu']
    fa = ua + (p['fe'] if which == 'f' else p['be'])
    L = Rig.limb
    elbow = L(sh, ua, 0, 12)
    cv.part([L(sh, ua, x, y) for x, y in ((-3, -1), (3, -1), (3, 12), (-3, 12))], ss[1], ss[2], ss[0])   # upper arm
    cv.dot(elbow[0], elbow[1], 2.2, ss[2])
    cannon = which == 'f' and p['cannon'] > 0.5
    if cannon:                                                                # the rail cannon
        cv.part([L(elbow, fa, x, y) for x, y in ((-5, -1), (5, -1), (6, 9), (5, 20), (-5, 20), (-6, 9))], jj[1], jj[3], jj[0])
        cv.part([L(elbow, fa, x, y) for x, y in ((-3, 18), (3, 18), (3, 26), (-3, 26))], ss[2], ss[3], ss[0])
        cv.part([L(elbow, fa, x, y) for x, y in ((-6, 4), (-3, 4), (-3, 15), (-6, 15))], gg[1], gg[2], gg[0])
        for t in (0.25, 0.5, 0.75):
            q = L(elbow, fa, 5.5, 4 + 12 * t); cv.px(q[0], q[1], E[1])
        mz = L(elbow, fa, 0, 26)
        c = p['charge']
        if c > 0:
            cv.dot(mz[0], mz[1], 1.5 + 3.5 * c, E[0]); cv.dot(mz[0], mz[1], 1 + 2.2 * c, E[1]); cv.dot(mz[0], mz[1], 0.6 + 1.2 * c, E[2])
        return mz
    cv.part([L(elbow, fa, x, y) for x, y in ((-4, -1), (4, -2), (5, 8), (4, 12), (-4, 12))], jj[2], jj[3], jj[1])   # forearm armour
    wrist = L(elbow, fa, 0, 12)
    cv.part([L(wrist, fa, x, y) for x, y in ((-3.5, 0), (3.5, 0), (4, 7), (-3.5, 7))], ss[1], ss[2], ss[0])    # fist
    q = L(wrist, fa, 0, 3.5); cv.px(q[0], q[1], ss[3])
    q = L(elbow, fa, 3.5, 10); cv.px(q[0], q[1], E[1] if not far else tone(E[0], 0.8))                       # wrist emitter
    if which == 'f' and p['blade'] > 0:                                       # energy blade along the forearm
        ln = 22 * p['blade']
        base, tip = L(wrist, fa, 0, 2), L(wrist, fa, 0, 2 + ln)
        cv.glow([L(wrist, fa, x, y) for x, y in ((-2.5, 2), (2.5, 2), (1.2, 2 + ln), (0, 4 + ln), (-1.2, 2 + ln))], E[0])
        cv.glow([L(wrist, fa, x, y) for x, y in ((-1, 3), (1, 3), (0.5, 1 + ln), (-0.5, 1 + ln))], E[2])
    return L(wrist, fa, 0, 6)


def draw_body(cv, rig):
    p = rig.p
    T = rig.T
    # thruster pack (behind) and its flames
    global LAST_NOZZLE
    LAST_NOZZLE = T(-14, 4)                                         # (where the code's exhaust comes out: manifest.py)
    cv.part([T(x, y) for x, y in ((-8, 24), (-15, 22), (-17, 12), (-14, 6), (-8, 8))], S[1], S[2], S[0])
    cv.part([T(x, y) for x, y in ((-16, 9), (-12, 9), (-12, 5), (-16, 5))], S[2], S[3], S[0])
    if p['thrust'] > 0:
        ln = 5 + 11 * p['thrust']
        n0, n1 = T(-16, 5), T(-12, 5)
        tip = T(-14 - 4 * p['thrust'], 5 - ln)
        cv.glow([n0, n1, tip], E[0])
        cv.glow([T(-15, 5), T(-13, 5), T(-14 - 2 * p['thrust'], 5 - ln * 0.6)], E[2])
    # waist and hips
    cv.part([T(x, y) for x, y in ((-6, 1), (6, 1), (7, 8), (-7, 8))], S[1], S[2], S[0])
    # abdomen plate
    cv.part([T(x, y) for x, y in ((-6, 6), (7, 6), (9, 12), (-8, 12))], J[1], J[3], J[0])
    # chest
    def chest_details(d, P):
        d.line([P(T(-9, 15)), P(T(-5, 25))], fill=J[1] + (255,), width=1)            # panel seam
        for k in range(3):                                                          # side vents
            d.line([P(T(-10, 14 + 2 * k)), P(T(-7, 14 + 2 * k))], fill=S[0] + (255,), width=1)
    cv.part([T(x, y) for x, y in ((-9, 10), (9, 10), (13, 16), (12, 24), (5, 28), (-8, 28), (-12, 19))], J[2], J[4], J[1],
            details=chest_details)
    # the emerald core: a gold setting, a glowing gem, a white heart
    cx, cy = T(0, 17)
    global LAST_CORE
    LAST_CORE = (cx, cy)                                            # (the code's glow sits on it: manifest.py)
    r = 4.3 * (0.9 + 0.15 * p['core'])
    cv.part([(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)], G[1], G[2], G[0])
    rr = r - 1.4
    cv.glow([(cx, cy - rr), (cx + rr, cy), (cx, cy + rr), (cx - rr, cy)], E[0])
    r2 = rr * (0.45 + 0.25 * min(1.5, p['core']))
    cv.glow([(cx, cy - r2), (cx + r2, cy), (cx, cy + r2), (cx - r2, cy)], E[1])
    cv.px(cx, cy, E[2]); cv.px(cx - 1, cy - 1, E[2])
    # collar
    cv.part([T(x, y) for x, y in ((-5, 26), (6, 26), (4, 29), (-3, 29))], S[1], S[2], S[0])


def draw_head(cv, rig):
    p = rig.p
    Hd = rig.head
    cv.part([Hd(x, y) for x, y in ((-5, 0), (6, 0), (8, 5), (7, 11), (-3, 12), (-6, 6))], J[2], J[4], J[1])    # helmet
    cv.part([Hd(x, y) for x, y in ((-5, 11), (-2, 12), (-8, 17))], G[1], G[2], G[0])                            # crest fin
    cv.part([Hd(x, y) for x, y in ((0, 4), (8, 4), (8, 8), (0, 8))], VISOR, None, None, outline=False)           # visor band
    e = p['eye']
    for i in range(5):                                                       # the scanning slit, brightest in front
        q = Hd(3.5 + i * 1.0, 6)
        cv.px(q[0], q[1], E[2] if i >= 3 else (E[1] if i >= 1 else E[0]))
    if e >= 1.5:                                                             # flared: the slit doubles
        for i in range(5):
            q = Hd(3.5 + i * 1.0, 5); cv.px(q[0], q[1], E[1])
        q = Hd(9, 6); cv.px(q[0], q[1], E[2])


def draw_pauldron(cv, rig, which, far):
    k = 0.7 if far else 1.0
    jj = [tone(c, k) for c in J]; gg = [tone(c, k) for c in G]
    a, b = (8, 21) if which == 'f' else (-6, 22)
    T = rig.T
    z = 0.72
    cv.part([T(a + x * z, b + y * z) for x, y in ((-7, 3), (5, 6), (10, 1), (9, -6), (-5, -7))], jj[2], jj[4], jj[1])
    cv.part([T(a + x * z, b + y * z) for x, y in ((-6, -6), (8, -6), (8, -9), (-4, -8))], gg[1], gg[2], gg[0])
    cv.part([T(a + x * z, b + y * z) for x, y in ((-2, -2), (7, -1), (6, -4), (-2, -4))], jj[3], jj[4], jj[2], outline=False)


def render(pose):
    p = dict(DEFAULT); p.update(pose)
    rig = Rig(p)
    if p['ground'] >= 0.5:                                    # feet on the ground
        drop = foot_bottom(rig)
        p['hy'] -= drop
        rig = Rig(p)
    cv = Canvas()
    draw_arm(cv, rig, 'b', True)
    draw_pauldron(cv, rig, 'b', True)
    draw_leg(cv, rig, 'b', True)
    draw_body(cv, rig)
    draw_head(cv, rig)
    draw_leg(cv, rig, 'f', False)
    muzzle = draw_arm(cv, rig, 'f', False)
    draw_pauldron(cv, rig, 'f', False)
    img = cv.img
    if p['hurt'] > 0:                                         # a hit flash: everything a shade whiter
        px = img.load()
        for y in range(H):
            for x in range(W):
                r, g, b, a = px[x, y]
                if a: px[x, y] = (min(255, r + 70), min(255, g + 70), min(255, b + 70), a)
    return img, (muzzle[0] + OX, muzzle[1] + OY)


OVERDRIVE = dict(                    # the Mk-III's overdrive palette: brighter plates, white-hot trim, blazing glow
    J=[(16, 70, 48), (30, 124, 82), (46, 190, 118), (110, 250, 170), (214, 255, 232)],
    S=[(16, 20, 26), (30, 38, 48), (54, 68, 84), (100, 120, 138)],
    G=[(210, 160, 50), (255, 226, 120), (255, 252, 226)],
    E=[(120, 255, 190), (210, 255, 236), (255, 255, 255)])


def render_overdrive(pose):
    """the same pose in OVERDRIVE: hot palette, thrusters lit, eye and core flared, an emissive rim"""
    global J, S, G, E
    keep = (J, S, G, E)
    J, S, G, E = OVERDRIVE['J'], OVERDRIVE['S'], OVERDRIVE['G'], OVERDRIVE['E']
    try:
        p = dict(DEFAULT); p.update(pose)
        p['thrust'] = max(p['thrust'], 0.35); p['eye'] = max(p['eye'], 1.6); p['core'] = max(p['core'], 1.6)
        img, muzzle = render(p)
    finally:
        J, S, G, E = keep
    return emissive_rim(img), muzzle


def emissive_rim(img, col=(90, 255, 170), inner=200, outer=80):
    """two rings of light just outside the ink outline"""
    from PIL import ImageChops
    a = img.getchannel('A').point(lambda v: 255 if v > 0 else 0)

    def grow(m):
        g = m.copy()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            g = ImageChops.lighter(g, m.transform(m.size, Image.AFFINE, (1, 0, -dx, 0, 1, -dy)))
        return g
    g1 = grow(a); g2 = grow(g1)
    out = Image.new('RGBA', img.size, (0, 0, 0, 0))
    for ring, alpha in ((ImageChops.subtract(g2, g1), outer), (ImageChops.subtract(g1, a), inner)):
        layer = Image.new('RGBA', img.size, col + (0,))
        layer.putalpha(ring.point(lambda v, al=alpha: al if v else 0))
        out.alpha_composite(layer)
    out.alpha_composite(img)
    return out


def ease(t):
    return t * t * (3 - 2 * t)


def animate(keys, frames, loop=False):
    """keys: [(time 0..1, pose dict)] -> frame poses (eased between keys)"""
    out = []
    for i in range(frames):
        t = i / frames if loop else (i / (frames - 1) if frames > 1 else 0)
        for k in range(len(keys) - 1):
            t0, a = keys[k]; t1, b = keys[k + 1]
            if t0 <= t <= t1:
                u = ease((t - t0) / (t1 - t0) if t1 > t0 else 0)
                base = dict(DEFAULT); base.update(a)
                nxt = dict(DEFAULT); nxt.update(b)
                out.append({k2: lerp(base[k2], nxt[k2], u) for k2 in DEFAULT})
                break
        else:
            base = dict(DEFAULT); base.update(keys[-1][1]); out.append(base)
    return out
