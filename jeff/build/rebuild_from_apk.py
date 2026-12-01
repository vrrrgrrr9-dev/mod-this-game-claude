"""Rebuild the mod from a SHIPPED APK, when the original Coco APK parts / uber-apk-signer aren't at hand.

usage: rebuild_from_apk.py <shipped.apk> <work dir> <rendered art dir> <keydir> [<zip name>=<file> ...]

1. elfunpatch.py: the shipped libyoyo.so -> the Coco mod's library it was built from (checked: elfpatch's
   own instruction checks pass again on it);
2. droidpatch.py upgrades the shipped roster and events if needed. build.build_native()
   compiles the replacement code using the existing art metadata;
3. elfpatch.py with the new blob;
4. apkpack.py: the shipped APK with the new libyoyo.so and decoded sound effects (+ any extra replaced/
   added files), zipalign-style, signed v1 + v2 with the key in <keydir> (key.pem + cert.pem). Use the
   uber-apk-signer debug key (see HANDOFF.md) or the build won't install over the user's current one.
The art dir must hold the build metadata (*.json) and PNGs identical to the shipped ones for every
sprite whose header must not change (the PNGs go in through the extra arguments, not automatically)."""
import os, subprocess, sys, zipfile
from pathlib import Path
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'art'))
import build
apk, work, assets, keydir = sys.argv[1:5]
extra = dict(arg.split('=', 1) for arg in sys.argv[5:])
os.makedirs(work, exist_ok=True)
z = zipfile.ZipFile(apk)
shipped = os.path.join(work, 'libyoyo.shipped.so'); open(shipped, 'wb').write(z.read('lib/arm64-v8a/libyoyo.so'))
droid = os.path.join(work, 'game.droid'); open(droid, 'wb').write(z.read('assets/game.droid'))
droid_new = os.path.join(work, 'game.patched.droid')
subprocess.run([sys.executable, '-I', os.path.join(HERE, 'droidpatch.py'), droid, droid_new], check=True)
items = os.path.join(work, 'creator_items.png')
subprocess.run([sys.executable, '-I', os.path.join(HERE, '..', 'art', 'creator_items.py'), items], check=True)
subprocess.run([sys.executable, '-I', os.path.join(HERE, '..', 'art', 'emerald_bot.py'), work], check=True)
bot_sprites = {f'assets/{p.name}': str(p) for pattern in ('emerald_bot_*.png', 'emerald_od_*.png', 'emerald_fx_*.png')
               for p in Path(work).glob(pattern)}
subprocess.run([sys.executable, '-I', os.path.join(HERE, '..', 'art', 'creator_cards.py'), apk, droid, work], check=True)
cards = {f'assets/{name}': os.path.join(work, name) for name in ('creator_original_moves.png', 'roster_cards.png')}
base = os.path.join(work, 'libyoyo.coco.so')
subprocess.run([sys.executable, '-I', os.path.join(HERE, 'elfunpatch.py'), shipped, base], check=True)
elf = build.build_native(work, base, assets, droid)
lib = os.path.join(work, 'libyoyo.so')
subprocess.run([sys.executable, '-I', os.path.join(HERE, 'elfpatch.py'), base, elf, lib], check=True)
effects = build.stage_effects(assets, os.path.join(work, 'pcm'), shipped=z, replacements=extra)
effects.update(build.stage_effects(work, os.path.join(work, 'pcm')))     # Emerald Bot's sounds (rendered above)
replacements = {'lib/arm64-v8a/libyoyo.so': lib, 'assets/game.droid': droid_new,
                'assets/creator_items.png': items, **bot_sprites, **cards, **effects, **extra}
for name in z.namelist():
    if name.startswith('assets/cosmic_frog_') and name.endswith('.png'):
        replacements[name] = ''
    # Emerald Bot sheets an older build shipped that the Mk-II doesn't use (strike, idle, shock ...)
    if name.startswith(('assets/emerald_bot_', 'assets/emerald_od_', 'assets/emerald_fx_')) and name.endswith('.png') \
            and name not in replacements:
        replacements[name] = ''
assert 'classes5.dex' in replacements, 'Pass classes5.dex=<compiled Creator picker dex>. See README.'
out = os.path.join(work, 'WOTU_COCO69_Jeff_rebuilt.apk')
subprocess.run([sys.executable, '-I', os.path.join(HERE, 'apkpack.py'), apk, out, keydir,
                *(f'{name}={path}' for name, path in replacements.items())], check=True)
# every file Emerald Bot's code loads must be in the APK (a missing strip only shows on a phone)
import re
wanted = set(re.findall(r'"(emerald_[a-z0-9_]+\.(?:png|pcm))"', open(os.path.join(work, 'gen', 'emerald_assets.h')).read()))
shipped = {n[len('assets/'):] for n in zipfile.ZipFile(out).namelist() if n.startswith('assets/emerald_')}
missing = sorted(wanted - shipped)
assert not missing, f'the APK lacks files Emerald Bot loads: {missing}'
print(f'Emerald Bot: all {len(wanted)} files it loads are in the APK')
print('->', out)
