"""Render Emerald Bot's pixel-art battle sprites and portrait."""
from math import cos, pi, sin
from pathlib import Path
import sys

from PIL import Image, ImageDraw

W, H = 96, 80
INK, SHADE, EDGE, STEEL = "#0b1721", "#174532", "#2d9964", "#5fe5a1"
CORE, PALE, LIGHT = "#9dff8d", "#dcffdf", "#ecfff8"
FRAMES = {"idle": 4, "walk": 6, "strike": 6, "hurt": 2, "crouch": 2,
          "charge": 4, "guard": 2, "jump": 3, "rail": 8, "shock": 8}


def limb(draw, a, joint, b, light, width):
    draw.line([a, joint, b], fill=INK, width=width + 4, joint="curve")
    draw.line([a, joint, b], fill=SHADE, width=width, joint="curve")
    draw.line([a, joint], fill=EDGE if light else "#21614d", width=3)
    draw.ellipse((joint[0] - 3, joint[1] - 3, joint[0] + 3, joint[1] + 3),
                 fill=STEEL if light else EDGE, outline=INK)


def diamond(draw, x, y, r, fill):
    draw.polygon([(x, y-r), (x+r, y), (x, y+r), (x-r, y)], fill=fill)


def render(action, frame):
    phase = pi * 2 * frame / FRAMES[action]
    stride = round(sin(phase) * 10) if action == "walk" else 0
    bob = 1 if action == "idle" and frame in (1, 2) else 0
    impulse = sin(pi * frame / max(1, FRAMES[action] - 1))
    squat = 8 if action == "crouch" else 0
    x = 48
    y = 43 + bob + squat - (2 if action == "jump" else 0)
    front = (x + 10 - stride, 72 - max(0, stride) // 3)
    back = (x - 10 + stride, 72 - max(0, -stride) // 3)
    reach = 11
    hand_y = y + 10

    if action == "strike":
        reach, hand_y = round(12 + impulse * 20), y - 7
    elif action == "rail":
        reach, hand_y = 25, y - 7
    elif action == "shock":
        reach, hand_y = 14, y + round(18 * impulse)
    elif action == "guard":
        reach, hand_y = 17, y - 8
    elif action == "hurt":
        x -= 4 + frame * 3
    elif action == "jump":
        front, back = (x + 14, 59 + frame * 2), (x - 9, 65)

    image = Image.new("RGBA", (W, H))
    draw = ImageDraw.Draw(image)
    if action in ("charge", "shock"):
        r = 10 + frame * 4
        draw.ellipse((x-r, 72-r//3, x+r, 72+r//3), outline=CORE if frame < 5 else EDGE, width=1)
        for i in range(6):
            angle = i * pi / 3 + phase / 2
            diamond(draw, x + round(cos(angle)*r), y - 6 + round(sin(angle)*(r // 2)), 2, CORE)

    for visible, boot in ((False, back), (True, front)):
        limb(draw, (x + (4 if visible else -6), y + 9),
             ((x + boot[0]) // 2 + (5 if visible else -3), (y + boot[1]) // 2),
             boot, visible, 7)
        bx, by = boot
        draw.polygon([(bx - 5, by - 6), (bx + 3, by - 8), (bx + 7, by - 2),
                      (bx + 8, by + 2), (bx - 6, by + 2)],
                     fill=EDGE if visible else SHADE, outline=INK)
        draw.line((bx - 3, by + 1, bx + 6, by + 1), fill=CORE if visible else EDGE)

    limb(draw, (x - 6, y - 11), (x - 15, y + 1), (x - 12 - stride // 2, y + 11), False, 7)
    draw.polygon([(x-12, y-16), (x+8, y-16), (x+13, y-9), (x+9, y+6),
                  (x+4, y+13), (x-7, y+10), (x-12, y-2)],
                 fill=SHADE, outline=INK, width=2)
    draw.polygon([(x-9, y-13), (x+9, y-13), (x+10, y-5), (x+2, y+5), (x-7, y+3)],
                 fill=EDGE)
    diamond(draw, x + 1, y - 6, 7, INK)
    diamond(draw, x + 1, y - 6, 5, CORE)
    diamond(draw, x + 1, y - 7, 2, LIGHT)

    hx, hy = x + reach, hand_y
    limb(draw, (x + 8, y-12), (x + 11 + reach // 4, (y + hy) // 2 + 2),
         (hx, hy), True, 7)
    draw.rounded_rectangle((hx-5, hy-5, hx+4, hy+4), radius=2, fill=EDGE, outline=INK, width=2)
    draw.line((hx, hy-2, hx+2, hy-2), fill=CORE, width=2)

    # Off-center visor and layered cheek armor keep the facing direction legible.
    draw.polygon([(x-11, y-21), (x-6, y-31), (x+9, y-31), (x+16, y-25),
                  (x+16, y-18), (x+9, y-14), (x-3, y-15)],
                 fill=EDGE, outline=INK, width=2)
    draw.line((x-5, y-29, x+7, y-29, x+12, y-26), fill=STEEL, width=2)
    draw.polygon([(x+1, y-26), (x+15, y-25), (x+15, y-20), (x+3, y-19)], fill=INK)
    visor = "#ff776c" if action == "hurt" else CORE
    draw.line((x+5, y-23, x+13, y-23), fill=visor, width=2)
    draw.line((x-8, y-22, x-4, y-19, x+1, y-19), fill=SHADE, width=2)

    if action == "rail" and 2 <= frame <= 5:
        draw.polygon([(hx+4, hy-3), (95, hy-7), (95, hy+5), (hx+4, hy+2)], fill=EDGE)
        draw.line((hx+4, hy, 95, hy-1), fill=LIGHT, width=2)
    if action == "strike" and 2 <= frame <= 4:
        draw.arc((hx-11, hy-13, hx+12, hy+15), -86, 60, fill=CORE, width=2)
    if action == "guard":
        draw.arc((hx-6, y-29, hx+23, y+23), -85, 89, fill=STEEL, width=2)
        draw.arc((hx-6, y-26, hx+18, y+19), -60, 67, fill=CORE, width=1)
    return image


def main(output):
    output.mkdir(parents=True, exist_ok=True)
    for action, count in FRAMES.items():
        sheet = Image.new("RGBA", (W * count, H))
        for frame in range(count):
            sheet.alpha_composite(render(action, frame), (W * frame, 0))
        sheet.save(output / f"emerald_bot_{action}.png")

    card = Image.new("RGBA", (48, 77), INK)
    draw = ImageDraw.Draw(card)
    draw.rounded_rectangle((1, 1, 46, 75), radius=3, outline=EDGE, width=2)
    for i in range(8):
        draw.line((2, 6 + i*8, 45, 6 + i*8), fill="#142d2a")
    face = render("idle", 0).crop((30, 8, 73, 51))
    face = face.resize((42, 42), Image.Resampling.NEAREST)
    card.alpha_composite(face, (3, 13))
    draw.rounded_rectangle((5, 61, 42, 68), radius=2, fill=SHADE, outline=EDGE)
    draw.line((10, 64, 36, 64), fill=CORE, width=2)
    card.save(output / "emerald_bot_face.png")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
