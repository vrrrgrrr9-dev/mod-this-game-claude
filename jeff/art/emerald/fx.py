"""Emerald Bot Mk-II's effect sprites (pixel art, emerald plasma).

name -> (frame w, h, frames, origin x, y, painter(img, frame, frames)).
"""
import math, random
from PIL import Image, ImageDraw

E0, E1, E2, E3 = (18, 150, 84), (40, 230, 130), (130, 255, 196), (236, 255, 246)
DK = (8, 40, 26)
GOLD = (236, 196, 92)


def rgba(c, a=255):
    return tuple(c[:3]) + (int(a),)


def ellipse(d, cx, cy, rx, ry, col, width=0):
    box = (cx - rx, cy - ry, cx + rx, cy + ry)
    if width: d.ellipse(box, outline=col, width=width)
    else: d.ellipse(box, fill=col)


def rail_body(img, k, n):            # a horizontal beam slice that tiles left-right; energy flows along it
    d = ImageDraw.Draw(img); w, h = img.size; cy = h // 2
    for y in range(h):
        t = abs(y - cy) / (h / 2)
        if t < 0.18: c = E3
        elif t < 0.36: c = E2
        elif t < 0.62: c = E1
        elif t < 0.86: c = E0
        else: continue
        d.line([(0, y), (w - 1, y)], fill=rgba(c))
    rnd = random.Random(7)
    for i in range(10):                                   # bright streaks flowing forward (wrap at w)
        x = (rnd.randrange(w) + k * w // n) % w; y = cy + rnd.choice([-5, -4, 4, 5, -6, 6])
        ln = rnd.randrange(4, 10)
        for j in range(ln): img.putpixel(((x + j) % w, y), rgba(E3 if j > ln // 2 else E2))


def rail_head(img, k, n):            # muzzle flare: a burst of rays and a hot ball
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = w // 2, h // 2
    s = 1 - abs(k - n * 0.3) / n
    rnd = random.Random(11 + k)
    for i in range(14):
        a = i * math.tau / 14 + rnd.uniform(-0.1, 0.1); ln = (10 + 12 * s) * rnd.uniform(0.6, 1.1)
        d.line([(cx, cy), (cx + math.cos(a) * ln, cy + math.sin(a) * ln * 0.7)], fill=rgba(E1), width=1)
    ellipse(d, cx, cy, 8 + 6 * s, 7 + 5 * s, rgba(E1)); ellipse(d, cx, cy, 5 + 4 * s, 4 + 3 * s, rgba(E2))
    ellipse(d, cx, cy, 2 + 3 * s, 2 + 2 * s, rgba(E3))


def rail_hit(img, k, n):             # where the beam ends: a splash of plasma and sparks
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = w // 2, h // 2
    u = k / (n - 1)
    r = 6 + 22 * u
    ellipse(d, cx, cy, r, r * 0.8, rgba(E0, 255 * (1 - u)), width=2)
    ellipse(d, cx, cy, max(1, 12 * (1 - u)), max(1, 10 * (1 - u)), rgba(E2))
    rnd = random.Random(5)
    for i in range(16):
        a = rnd.uniform(0, math.tau); s = rnd.uniform(0.5, 1.0)
        x, y = cx + math.cos(a) * r * s * 1.2, cy + math.sin(a) * r * s
        d.rectangle((x, y, x + 1, y + 1), fill=rgba(E3 if i % 3 == 0 else E1, 255 * (1 - u * 0.7)))


def burst(img, k, n):                # a plasma punch / small blast
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = w // 2, h // 2
    u = k / (n - 1)
    for i in range(8):
        a = i * math.tau / 8 + 0.3; ln = 6 + 10 * u
        d.line([(cx + math.cos(a) * ln * 0.4, cy + math.sin(a) * ln * 0.4), (cx + math.cos(a) * ln, cy + math.sin(a) * ln)],
               fill=rgba(E2, 255 * (1 - u)), width=1)
    ellipse(d, cx, cy, 7 * (1 - u * 0.6), 7 * (1 - u * 0.6), rgba(E1, 255 * (1 - u * 0.5)))
    ellipse(d, cx, cy, 4 * (1 - u), 4 * (1 - u), rgba(E3))


def arc(img, k, n):                  # the blade's sweep: a crescent of light that fades from the tail
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = w // 2, h // 2
    u = k / (n - 1)
    for i in range(30):
        t = i / 29
        a0 = math.radians(-70 + 150 * t)
        r_out, r_in = 30, 30 - 8 * math.sin(math.pi * t)
        alpha = 255 * (1 - u) * (0.25 + 0.75 * t)
        for r in range(int(r_in), int(r_out) + 1):
            x, y = cx + math.cos(a0) * r, cy + math.sin(a0) * r
            c = E3 if r > r_out - 2 else (E2 if r > r_out - 4 else E1)
            if 0 <= x < w and 0 <= y < h: img.putpixel((int(x), int(y)), rgba(c, alpha))


def hexshield(img, k, n):            # a curved panel of hexagons
    d = ImageDraw.Draw(img); w, h = img.size
    for row in range(-1, 8):
        for col in range(-1, 4):
            cx = 6 + col * 10 + (5 if row % 2 else 0); cy = 4 + row * 7.5
            pts = [(cx + 5 * math.cos(math.radians(60 * i + 30)), cy + 5 * math.sin(math.radians(60 * i + 30))) for i in range(6)]
            lit = (row + col + k) % 4 == 0
            d.polygon(pts, fill=rgba(E1, 70 if not lit else 130), outline=rgba(E2, 200 if lit else 150))
    edge = Image.new('L', img.size, 0); ImageDraw.Draw(edge).ellipse((-w * 0.2, -4, w * 1.0, h + 4), fill=255)
    img.putalpha(Image.composite(img.getchannel('A'), Image.new('L', img.size, 0), edge))


def drone(img, k, n):                # a small hex drone: dark shell, gold ring, emerald eye, thruster glow
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = w // 2, h // 2 - 1
    pts = [(cx + 6 * math.cos(math.radians(60 * i)), cy + 4.5 * math.sin(math.radians(60 * i))) for i in range(6)]
    d.polygon(pts, fill=(36, 46, 56, 255), outline=(7, 18, 15, 255))
    d.line([(cx - 5, cy - 1), (cx + 5, cy - 1)], fill=rgba(GOLD), width=1)
    ellipse(d, cx + 2, cy + 1, 1.6, 1.6, rgba(E3 if k == 0 else E2))
    d.rectangle((cx - 2, cy + 5, cx + 1, cy + 5 + k), fill=rgba(E1))


def spark(img, k, n):
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = w // 2, h // 2
    s = [4, 6, 4, 2][k % 4]
    d.line([(cx - s, cy), (cx + s, cy)], fill=rgba(E3), width=1); d.line([(cx, cy - s), (cx, cy + s)], fill=rgba(E3), width=1)
    d.point((cx, cy), fill=rgba((255, 255, 255)))


def shock(img, k, n):                # a ground shockwave seen edge-on
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = w // 2, h - 6
    u = k / (n - 1)
    rx, ry = 10 + (w / 2 - 12) * u, 3 + 6 * u
    ellipse(d, cx, cy, rx, ry, rgba(E1, 255 * (1 - u)), width=2)
    ellipse(d, cx, cy, rx * 0.7, ry * 0.7, rgba(E3, 200 * (1 - u)), width=1)
    rnd = random.Random(3)
    for i in range(14):                                  # flung debris
        x = cx + rnd.uniform(-1, 1) * rx; y = cy - rnd.uniform(0, 12) * math.sin(math.pi * min(1, u * 1.4))
        d.rectangle((x, y, x + 1, y + 1), fill=rgba((90, 120, 110) if i % 2 else E2, 255 * (1 - u)))


def emp(img, k, n):                  # the EMP nova: a hexagonal ring with lightning
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = w // 2, h // 2
    u = k / (n - 1)
    r = 8 + (w / 2 - 10) * u
    pts = [(cx + r * math.cos(math.radians(60 * i + 15 * u)), cy + r * 0.8 * math.sin(math.radians(60 * i + 15 * u))) for i in range(6)]
    d.polygon(pts, outline=rgba(E2, 255 * (1 - u)))
    pts2 = [(cx + (r - 3) * math.cos(math.radians(60 * i + 15 * u)), cy + (r - 3) * 0.8 * math.sin(math.radians(60 * i + 15 * u))) for i in range(6)]
    d.polygon(pts2, outline=rgba(E1, 200 * (1 - u)))
    rnd = random.Random(17 + k)
    for i in range(6):                                   # crackling arcs between the corners
        a = rnd.uniform(0, math.tau); x, y = cx + math.cos(a) * r * 0.5, cy + math.sin(a) * r * 0.4
        for j in range(5):
            nx, ny = x + rnd.uniform(-6, 6), y + rnd.uniform(-6, 6)
            d.line([(x, y), (nx, ny)], fill=rgba(E3, 230 * (1 - u)), width=1); x, y = nx, ny


def pillar(img, k, n):               # the orbital laser: a vertical slice that tiles up-down
    d = ImageDraw.Draw(img); w, h = img.size; cx = w // 2
    for x in range(w):
        t = abs(x - cx) / (w / 2)
        if t < 0.16: c = E3
        elif t < 0.3: c = (200, 255, 228)
        elif t < 0.5: c = E2
        elif t < 0.72: c = E1
        elif t < 0.92: c = E0
        else: continue
        d.line([(x, 0), (x, h - 1)], fill=rgba(c, 255 if t < 0.72 else 190))
    rnd = random.Random(9)
    for i in range(12):                                  # energy falling down the beam
        x = cx + rnd.choice([-1, 1]) * rnd.randrange(4, w // 2 - 4); y = (rnd.randrange(h) + k * h // n) % h
        for j in range(rnd.randrange(4, 9)): img.putpixel((x, (y + j) % h), rgba(E3))


def pillar_base(img, k, n):          # where the pillar hits the ground: a dome of light and flying rock
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = w // 2, h - 8
    u = k / (n - 1)
    ellipse(d, cx, cy, 30 + 46 * u, 10 + 10 * u, rgba(E1, 230 * (1 - u * 0.6)))
    ellipse(d, cx, cy, 20 + 30 * u, 7 + 6 * u, rgba(E2, 240))
    ellipse(d, cx, cy - 4, 14 + 10 * u, 18 + 14 * (1 - u), rgba(E3, 255))
    rnd = random.Random(21)
    for i in range(22):
        a = rnd.uniform(math.pi, math.tau); s = rnd.uniform(0.4, 1.0) * (0.3 + u)
        x, y = cx + math.cos(a) * 70 * s, cy + math.sin(a) * 50 * s
        d.rectangle((x, y, x + 2, y + 2), fill=(70, 90, 84, int(255 * (1 - u * 0.5))))


def satellite(img, k, n):            # the orbital array: a hexagonal core, solar wings, the emitter below
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = w // 2, h // 2
    for s in (-1, 1):                                    # solar wings
        x0 = cx + s * 8; x1 = cx + s * 30
        d.polygon([(x0, cy - 5), (x1, cy - 7), (x1, cy + 3), (x0, cy + 1)], fill=(24, 60, 90, 255), outline=(7, 18, 15, 255))
        for j in range(1, 5):
            xx = x0 + (x1 - x0) * j / 5; d.line([(xx, cy - 5), (xx, cy + 2)], fill=(60, 130, 170, 255))
    pts = [(cx + 9 * math.cos(math.radians(60 * i)), cy + 8 * math.sin(math.radians(60 * i))) for i in range(6)]
    d.polygon(pts, fill=(36, 46, 56, 255), outline=(7, 18, 15, 255))
    d.line([(cx - 7, cy - 2), (cx + 7, cy - 2)], fill=rgba(GOLD), width=1)
    ellipse(d, cx, cy + 1, 3.5, 3.5, rgba(E1)); ellipse(d, cx, cy + 1, 1.8, 1.8, rgba(E3))
    d.polygon([(cx - 3, cy + 7), (cx + 3, cy + 7), (cx + 2, cy + 12), (cx - 2, cy + 12)], fill=(62, 78, 92, 255), outline=(7, 18, 15, 255))


def reticle(img, k, n):              # lock-on: brackets closing in, a turning diamond
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = w // 2, h // 2
    g = 20 - 4 * k
    for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
        x, y = cx + sx * g, cy + sy * g
        d.line([(x, y), (x - sx * 6, y)], fill=rgba(E2), width=2); d.line([(x, y), (x, y - sy * 6)], fill=rgba(E2), width=2)
    r = 6
    a = math.radians(22.5 * k)
    pts = [(cx + r * math.cos(a + i * math.pi / 2), cy + r * math.sin(a + i * math.pi / 2)) for i in range(4)]
    d.polygon(pts, outline=rgba(E3))
    d.point((cx, cy), fill=rgba(E3))


def orb(img, k, n):                  # a plasma orb (air shot, drone bolt)
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = w // 2, h // 2
    s = [0, 1, 0, -1][k % 4]
    ellipse(d, cx, cy, 6 + s * 0.5, 6 + s * 0.5, rgba(E1, 200)); ellipse(d, cx, cy, 4, 4, rgba(E2)); ellipse(d, cx, cy, 2, 2, rgba(E3))


def glow(img, k, n):                 # soft round glow, white (tinted and blended additively at runtime)
    w, h = img.size; cx, cy = (w - 1) / 2, (h - 1) / 2
    for y in range(h):
        for x in range(w):
            r = math.hypot(x - cx, y - cy) / (w / 2)
            if r < 1: img.putpixel((x, y), (255, 255, 255, int(255 * (1 - r) ** 2)))


def claw(img, k, n):                 # the magnetic grapple's head: a hub and three gold prongs (frame 1: shut)
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = 5, h // 2
    spread = 4 if k == 0 else 1.5
    for s in (-1, 0, 1):
        tip = (cx + 10, cy + s * spread)
        mid = (cx + 6, cy + s * (spread + 1.5))
        d.line([(cx + 2, cy + s * 1.5), mid, tip], fill=rgba(GOLD), width=2)
        d.point(tip, fill=rgba((255, 246, 200)))
    d.ellipse((cx - 4, cy - 4, cx + 3, cy + 3), fill=(36, 46, 56, 255), outline=(7, 18, 15, 255))
    ellipse(d, cx, cy, 1.5, 1.5, rgba(E2 if k == 0 else E3))


def cable(img, k, n):                # the grapple's cable: a steel line with an energy core (tiles left-right)
    d = ImageDraw.Draw(img); w, h = img.size; cy = h // 2
    d.line([(0, cy - 1), (w - 1, cy - 1)], fill=(62, 78, 92, 255)); d.line([(0, cy + 1), (w - 1, cy + 1)], fill=(36, 46, 56, 255))
    d.line([(0, cy), (w - 1, cy)], fill=rgba(E2))
    d.point((k % w, cy), fill=rgba(E3))


def steam(img, k, n):                # a vent's puff of steam, rising and thinning
    d = ImageDraw.Draw(img); w, h = img.size
    u = k / (n - 1)
    rnd = random.Random(4)
    for i in range(6):
        ox, oy = rnd.uniform(-4, 4), rnd.uniform(-2, 2)
        r = 2.5 + 6 * u * rnd.uniform(0.7, 1.1)
        cx, cy = w / 2 + ox * (1 + u), h - 5 + oy - 12 * u
        ellipse(d, cx, cy, r, r, (226, 238, 234, int(200 * (1 - u) ** 1.3)))


def odring(img, k, n):               # OVERDRIVE: a flash, then a double ring racing out, lightning between
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = w // 2, h // 2
    u = k / (n - 1)
    if k < 2: ellipse(d, cx, cy, 18 - 6 * k, 18 - 6 * k, rgba(E3, 230))
    r = 10 + (w / 2 - 8) * u
    ellipse(d, cx, cy, r, r * 0.85, rgba(E2, 255 * (1 - u)), width=3)
    ellipse(d, cx, cy, r * 0.72, r * 0.72 * 0.85, rgba(E1, 220 * (1 - u)), width=2)
    rnd = random.Random(31 + k)
    for i in range(9):
        a = rnd.uniform(0, math.tau); x, y = cx + math.cos(a) * r * 0.25, cy + math.sin(a) * r * 0.2
        for j in range(6):
            t = (j + 1) / 6
            nx = cx + math.cos(a) * r * (0.25 + 0.7 * t) + rnd.uniform(-4, 4)
            ny = cy + math.sin(a) * r * 0.85 * (0.25 + 0.7 * t) + rnd.uniform(-4, 4)
            d.line([(x, y), (nx, ny)], fill=rgba(E3, 240 * (1 - u)), width=1); x, y = nx, ny


def ember(img, k, n):                # a rising emerald ember (overdrive)
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = w // 2, h // 2
    s = [1.6, 1.2, 0.8, 0.5][k % 4]
    ellipse(d, cx, cy, s + 1, s + 1, rgba(E1, 160)); ellipse(d, cx, cy, s, s, rgba(E3))


def pixel(img, k, n):                # a white dot with a soft rim: sparks and lightning are drawn from it
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 3, 3), fill=(255, 255, 255, 110)); d.rectangle((0, 1, 3, 2), fill=(255, 255, 255, 255))


def puff(img, k, n):                 # a soft lumpy cloud (smoke, dust), white: tinted at runtime
    w, h = img.size; rnd = random.Random(12 + k)
    blobs = [(w / 2 + rnd.uniform(-4, 4), h / 2 + rnd.uniform(-3, 3), rnd.uniform(5, 8)) for _ in range(5)]
    for y in range(h):
        for x in range(w):
            v = 0.0
            for bx, by, r in blobs:
                q = 1 - ((x - bx) ** 2 + (y - by) ** 2) / (r * r)
                if q > v: v = q
            if v > 0: img.putpixel((x, y), (255, 255, 255, int(255 * min(1, v * 1.6) ** 1.2)))


def chip(img, k, n):                 # a broken armour plate fragment, turning (4 frames)
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = w / 2, h / 2
    a = k * math.pi / 4
    pts = [(cx + 3.2 * math.cos(a + t), cy + 2.2 * math.sin(a + t)) for t in (0.0, 2.2, 3.4, 4.9)]
    d.polygon(pts, fill=(46, 170, 112, 255), outline=(7, 18, 15, 255))
    d.point(pts[0], fill=(176, 255, 212, 255))


def scorch(img, k, n):               # a burn on the floor: an elongated soft mark, white (tinted dark / glowing)
    w, h = img.size; cx, cy = (w - 1) / 2, (h - 1) / 2
    rnd = random.Random(2)
    for y in range(h):
        for x in range(w):
            r = math.hypot((x - cx) / (w / 2), (y - cy) / (h / 2))
            r += 0.08 * math.sin(x * 0.7) * math.cos(y * 1.3)
            if r < 1: img.putpixel((x, y), (255, 255, 255, int(255 * (1 - r) ** 0.8)))


def crack(img, k, n):                # cracks torn in the floor, radiating from the middle, white
    d = ImageDraw.Draw(img); w, h = img.size; cx, cy = w // 2, h // 2
    rnd = random.Random(8)
    for i in range(7):
        a = rnd.uniform(-0.5, 0.5) + (math.pi if i % 2 else 0)
        x, y = cx, cy
        for j in range(5):
            nx = x + math.cos(a) * rnd.uniform(5, 9); ny = y + math.sin(a) * rnd.uniform(0.5, 3) * (1 if rnd.random() < 0.5 else -1)
            ny = max(1, min(h - 2, ny))
            d.line([(x, y), (nx, ny)], fill=(255, 255, 255, 255), width=1)
            x, y = nx, ny; a += rnd.uniform(-0.4, 0.4)
    d.ellipse((cx - 3, cy - 2, cx + 3, cy + 2), fill=(255, 255, 255, 255))


def ray(img, k, n):                  # a light ray: bright at its root, fading out along it
    w, h = img.size; cy = (h - 1) / 2
    for x in range(w):
        for y in range(h):
            t = x / (w - 1); q = 1 - abs(y - cy) / (h / 2) * (0.6 + 0.4 * t)
            if q > 0: img.putpixel((x, y), (255, 255, 255, int(255 * q * (1 - t) ** 1.5)))


FX = {
    'rail_body': (32, 24, 4, 0, 12, rail_body),
    'rail_head': (48, 48, 6, 24, 24, rail_head),
    'rail_hit': (64, 64, 6, 32, 32, rail_hit),
    'burst': (32, 32, 5, 16, 16, burst),
    'arc': (72, 72, 6, 36, 36, arc),
    'hex': (40, 56, 4, 6, 28, hexshield),
    'drone': (16, 14, 2, 8, 6, drone),
    'spark': (16, 16, 4, 8, 8, spark),
    'shock': (112, 32, 6, 56, 26, shock),
    'emp': (128, 112, 8, 64, 56, emp),
    'pillar': (64, 32, 4, 32, 0, pillar),
    'pillar_base': (180, 80, 6, 90, 72, pillar_base),
    'sat': (72, 32, 1, 36, 16, satellite),
    'reticle': (48, 48, 4, 24, 24, reticle),
    'orb': (16, 16, 4, 8, 8, orb),
    'glow': (32, 32, 1, 16, 16, glow),
    'claw': (16, 16, 2, 5, 8, claw),
    'cable': (8, 6, 4, 0, 3, cable),
    'steam': (24, 24, 6, 12, 19, steam),
    'odring': (128, 128, 8, 64, 64, odring),
    'ember': (8, 8, 4, 4, 4, ember),
    'pixel': (4, 4, 1, 0, 2, pixel),
    'puff': (24, 24, 2, 12, 12, puff),
    'chip': (8, 8, 4, 4, 4, chip),
    'scorch': (96, 16, 1, 48, 8, scorch),
    'crack': (96, 24, 1, 48, 12, crack),
    'ray': (64, 8, 1, 0, 4, ray),
}


def strip(name):
    w, h, n, ox, oy, fn = FX[name]
    out = Image.new('RGBA', (w * n, h), (0, 0, 0, 0))
    for k in range(n):
        img = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        fn(img, k, n)
        out.alpha_composite(img, (w * k, 0))
    return out
