"""Undo build/elfpatch.py on a built libyoyo.so (e.g. from a shipped APK), giving back the Coco mod's
library it started from, so elfpatch.py can inject a new blob into it.

usage: elfunpatch.py <patched libyoyo.so> <out libyoyo.so>

elfpatch only (1) appended two PT_LOAD segments, the first starting with the moved program header
table, (2) pointed e_phoff / e_phnum at that table, and (3) overwrote instructions it had checked
word for word. All of it is undone here from elfpatch.py's own tables; the result is then checked by
running elfpatch.py's checks again (the caller does that by patching it)."""
import struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import elfpatch as E

src, dst = sys.argv[1:3]
d = bytearray(open(src, 'rb').read())
ph = E.read_phdrs(d)
phoff, = struct.unpack_from('<Q', d, 0x20)
loads = [i for i, p in enumerate(ph) if p[0] == E.PT_LOAD]
rx, rw = ph[loads[-2]], ph[loads[-1]]
assert rx[3] == 0x3600000 and rw[3] == 0x3700000 and rx[2] == phoff, 'not an elfpatch output'
orig = [p for p in ph if p not in (rx, rw)]
# the original table: still in place at the original e_phoff (= the PT_PHDR entry's offset before the move)
# (the Coco mod had already moved it once; the PT_PHDR entry elfpatch rewrote no longer says where, so find
#  the copy whose own PT_PHDR entry points at itself and whose other entries match)
old_phoff = None
for cand in range(0, rx[2] - len(orig) * 56, 8):
    w, = struct.unpack_from('<I', d, cand)
    if w != E.PT_PHDR: continue
    poff, = struct.unpack_from('<Q', d, cand + 8)
    if poff != cand: continue
    t = [list(struct.unpack_from('<IIQQQQQQ', d, cand + i * 56)) for i in range(len(orig))]
    if all(a == b for a, b in zip(t[1:], orig[1:])):
        old_phoff = cand; break
assert old_phoff is not None, 'original program header table not found'
print('original program header table at', hex(old_phoff))
old = [list(struct.unpack_from('<IIQQQQQQ', d, old_phoff + i * 56)) for i in range(len(orig))]
for a, b in zip(old, orig):
    if a[0] == E.PT_PHDR:
        assert a[2] == old_phoff, 'original PT_PHDR not at 0x40'
    else:
        assert a == b, ('original table mismatch', a, b)
struct.pack_into('<Q', d, 0x20, old_phoff)
struct.pack_into('<H', d, 0x38, len(old))
# the instructions: back to what elfpatch checked was there
for va, target, link, name in E.BASE_BRANCHES + E.FEATURE_BRANCHES:
    off = E.va2off(old, va)
    word, = struct.unpack_from('<I', d, off)
    expect = E.enc_b(va, target, link)
    actual, actual_link = E.dec_b(word, va)
    assert word == expect or (actual is not None and rx[3] <= actual < rx[3] + rx[5] and actual_link == link), name
    struct.pack_into('<I', d, off, expect)
for va, words, name in E.BASE_RAW + E.FEATURE_RAW:
    off = E.va2off(old, va)
    word, = struct.unpack_from('<I', d, off)
    actual, link = E.dec_b(word, va)
    assert word == words[0] or (actual is not None and rx[3] <= actual < rx[3] + rx[5] and not link), name
    assert list(struct.unpack_from(f'<{len(words) - 1}I', d, off + 4)) == words[1:], name
    struct.pack_into('<I', d, off, words[0])

# v19 records the checked call offsets after the two appended segments.
# Older builds have no recorded calls, and untouched scoped scripts are expected.
seen = set()
marker = bytes(d[-12:-4])
if marker in E.CALL_TABLES:
    recorded_calls = E.CALL_TABLES[marker]
    size, = struct.unpack_from('<I', d, len(d) - 4)
    assert size == 2 * sum(count for _, _, _, count, _ in recorded_calls), 'unexpected scoped-call metadata'
    pos = len(d) - 12 - size
    assert pos == rw[2] + rw[5], 'unexpected metadata placement'
    for start, end, original, count, name in recorded_calls:
        offsets = struct.unpack_from(f'<{count}H', d, pos)
        pos += count * 2
        for offset in offsets:
            va = start + offset * 4
            assert start <= va < end and va not in seen, (name, hex(va))
            seen.add(va)
            off = E.va2off(old, va)
            word, = struct.unpack_from('<I', d, off)
            target, link = E.dec_b(word, va)
            assert link and target is not None and rx[3] <= target < rx[3] + rx[5], (name, hex(va))
            struct.pack_into('<I', d, off, E.enc_b(va, original, True))
for start, end, target, count, name in E.RELEASE_CALLS:
    valid = sum(struct.unpack_from('<I', d, E.va2off(old, va))[0] == E.enc_b(va, target, True)
                for va in range(start, end, 4))
    assert valid == count, (name, hex(start), valid)
# drop the appended segments (the zero padding before them is re-added identically by elfpatch's alignment)
d = d[:rx[2]]
while d and d[-1] == 0 and len(d) % E.PAGE: d = d[:-1]
open(dst, 'wb').write(d)
print('unpatched:', len(d), 'bytes; phnum', len(old))
