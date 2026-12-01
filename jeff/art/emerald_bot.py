"""Emerald Bot Mk-II "Jade Sentinel": render every sprite strip, effect, sound and the portrait.

usage: emerald_bot.py <out dir>
Writes emerald_bot_<animation>.png (112 x 96 frames, feet at 56, 88), the same strips in OVERDRIVE
(emerald_od_<animation>.png), emerald_fx_<effect>.png,
emerald_<sound>.ogg and emerald_bot_face.png (the 48 x 77 HUD face, also the roster card's art).
The list the code loads is art/emerald/manifest.py (-> gen/emerald_assets.h).
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'emerald'))
from PIL import Image, ImageDraw
import mech
from anims import ANIMS
import fx
import emerald_sfx


def strips(out):
    for name, (n, keys, loop) in ANIMS.items():
        poses = mech.animate(keys, n, loop)
        sheet = Image.new('RGBA', (mech.W * n, mech.H), (0, 0, 0, 0))
        hot = Image.new('RGBA', (mech.W * n, mech.H), (0, 0, 0, 0))      # the same strip in OVERDRIVE
        for k, p in enumerate(poses):
            sheet.alpha_composite(mech.render(p)[0], (mech.W * k, 0))
            hot.alpha_composite(mech.render_overdrive(p)[0], (mech.W * k, 0))
        sheet.save(os.path.join(out, f'emerald_bot_{name}.png'))
        hot.save(os.path.join(out, f'emerald_od_{name}.png'))
    for name in fx.FX:
        fx.strip(name).save(os.path.join(out, f'emerald_fx_{name}.png'))


def portrait(out):
    """the HUD face: a close bust in a dark jade frame with a hex grid and a glowing core"""
    keep = (mech.W, mech.H, mech.OX, mech.OY, mech.SC)
    mech.W, mech.H, mech.OX, mech.OY, mech.SC = 120, 150, 54, 146, 1.55
    bust, _ = mech.render(dict(torso=2, head=-6, fu=30, fe=70, bu=-10, be=80, eye=2.0, core=1.5))
    mech.W, mech.H, mech.OX, mech.OY, mech.SC = keep
    card = Image.new('RGBA', (48, 77), (0, 0, 0, 0))
    d = ImageDraw.Draw(card)
    for y in range(77):                                            # deep jade gradient
        c = (6 + y // 9, 30 + y // 3, 26 + y // 5)
        d.line([(1, y), (46, y)], fill=c + (255,))
    for y in range(0, 77, 6):                                      # hex-grid texture
        for x in range(-3 + (y // 6 % 2) * 4, 48, 8):
            d.point((x, y), fill=(40, 120, 84, 255)); d.point((x + 1, y + 1), fill=(30, 90, 64, 255))
    # frame the head and the core: find the crest (topmost opaque row) and the head around it
    a = bust.getchannel('A')
    x0, y0, x1, y1 = a.getbbox()
    cols = [x for x in range(x0, x1) for y in range(y0, min(y1, y0 + 22)) if a.getpixel((x, y))]
    hx = sum(cols) // max(1, len(cols))
    left, top = hx - 24, y0 - 1
    crop = bust.crop((left, top, left + 46, top + 58))              # crest, head, shoulders and core
    card.alpha_composite(crop, (1, 5))
    d.rectangle((0, 0, 47, 76), outline=(14, 60, 40, 255))
    d.rectangle((1, 1, 46, 75), outline=(80, 230, 150, 255))
    d.rectangle((2, 63, 45, 74), fill=(6, 24, 18, 235))
    d.line([(3, 64), (44, 64)], fill=(226, 180, 76, 255))
    card.save(os.path.join(out, 'emerald_bot_face.png'))


if __name__ == '__main__':
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    strips(out)
    portrait(out)
    emerald_sfx.build(out)
    print('emerald bot mk-iii: sprites (+ overdrive), effects, portrait and sounds in', out)
