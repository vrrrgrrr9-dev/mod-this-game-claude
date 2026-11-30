"""Build the original-move previews and the 48 by 77 roster cards."""
import bz2
from io import BytesIO
import json
from pathlib import Path
import struct
import sys
from zipfile import ZipFile

from PIL import Image, ImageDraw, ImageFont, ImageOps

NEAREST = Image.Resampling.NEAREST
MOVES = json.loads(Path(__file__).with_name("creator_moves.json").read_text())


def game_maker_image(data):
    if data[:4] == b"2zoq":
        data = bz2.BZ2Decompressor().decompress(data[12:])
    if data[:4] != b"fioq":
        return Image.open(BytesIO(data)).convert("RGBA")

    # The GameMaker variant uses signed channel deltas and XOR cache indices.
    # https://github.com/brunardo19/GameMaker-QOI-decoder/blob/main/Specification.md
    width, height, size = struct.unpack_from("<HHI", data, 4)
    limit = 12 + size
    pixels = bytearray()
    index = [b"\0" * 4] * 64
    color = b"\0\0\0\xff"
    position = 12

    def signed(value, bits):
        sign = 1 << (bits - 1)
        return (value ^ sign) - sign

    while position < limit and len(pixels) < width * height * 4:
        op = data[position]
        position += 1
        if op < 0x40:
            color = index[op]
        elif op < 0x60:
            pixels.extend(color * ((op & 31) + 1))
            continue
        elif op < 0x80:
            count = ((op & 31) << 8) + data[position] + 33
            position += 1
            pixels.extend(color * count)
            continue
        elif op < 0xc0:
            dr = signed((op >> 4) & 3, 2)
            dg = signed((op >> 2) & 3, 2)
            db = signed(op & 3, 2)
            r, g, b, a = color
            color = bytes(((r + dr) & 255, (g + dg) & 255, (b + db) & 255, a))
        elif op < 0xe0:
            low = data[position]
            position += 1
            r, g, b, a = color
            color = bytes(((r + signed(op & 31, 5)) & 255, (g + signed(low >> 4, 4)) & 255,
                           (b + signed(low & 15, 4)) & 255, a))
        elif op < 0xf0:
            delta = ((op & 15) << 16) | (data[position] << 8) | data[position + 1]
            position += 2
            color = bytes((channel + signed((delta >> shift) & 31, 5)) & 255
                          for shift, channel in zip((15, 10, 5, 0), color))
        else:
            channels = bytearray(color)
            for i in range(4):
                if op & (8 >> i):
                    channels[i] = data[position]
                    position += 1
            color = bytes(channels)
        index[(color[0] ^ color[1] ^ color[2] ^ color[3]) & 63] = color
        pixels.extend(color)
    assert len(pixels) == width * height * 4, "Invalid GameMaker texture length"
    return Image.frombytes("RGBA", (width, height), bytes(pixels))


class SpriteArchive:
    def __init__(self, data):
        self.data = data
        self.chunks = {}
        position = 8
        while position < len(data):
            label = data[position:position + 4]
            self.chunks[label] = position + 8
            position += 8 + self.word(position + 4)
        self.pages = {}

    def word(self, position):
        return struct.unpack_from("<I", self.data, position)[0]

    def resource(self, chunk, index):
        table = self.chunks[chunk]
        assert 0 <= index < self.word(table)
        return self.word(table + 4 * (index + 1))

    def sprite(self, index, frame=0):
        sprite = self.resource(b"SPRT", index)
        assert self.word(sprite + 56) == 0xffffffff
        count = self.word(sprite + 84)
        assert count > 0
        texture = self.word(sprite + 88 + 4 * min(frame, count - 1))
        x, y, w, h, dx, dy, dw, dh, width, height, page = struct.unpack_from("<11H", self.data, texture)
        if page not in self.pages:
            texture_page = self.resource(b"TXTR", page)
            position = self.word(texture_page + 24)
            data = self.data[position:position + self.word(texture_page + 8)]
            self.pages[page] = game_maker_image(data)
        crop = self.pages[page].crop((x, y, x + w, y + h))
        result = Image.new("RGBA", (width, height))
        result.alpha_composite(crop.resize((dw, dh), NEAREST), (dx, dy))
        return result

    def preview(self, index):
        entry = self.resource(b"SPRT", index)
        count = self.word(entry + 84)
        frames = (self.sprite(index, i) for i in range(min(count, 8)))
        return max(frames, key=lambda frame: sum(i * n for i, n in enumerate(frame.getchannel("A").histogram())))


def place_artwork(image, artwork, box):
    bounds = artwork.getbbox()
    if not bounds:
        return
    art = ImageOps.contain(artwork.crop(bounds), (box[2] - box[0], box[3] - box[1]), method=NEAREST)
    x = (box[0] + box[2] - art.width) // 2
    y = (box[1] + box[3] - art.height) // 2
    image.alpha_composite(art, (x, y))


def label(draw, text, y, width, size=8):
    while True:
        try:
            font = ImageFont.truetype("DejaVuSans-Bold.ttf", size)
        except OSError:
            font = ImageFont.load_default(size=size)
        if font.getlength(text) <= width - 3 or size <= 5:
            break
        size -= 1
    draw.text((width // 2, y), text, font=font, fill="#f9fbff", anchor="mt",
              stroke_width=1, stroke_fill="#0c1830")


def write_header(path):
    rows = [f"    {{ {kind}, {source:#x}, {action}, {cost} }}," for kind, source, action, cost, *_ in MOVES]
    assert len(MOVES) < 89
    Path(path).write_text("/* Generated from creator_moves.json. */\n" + "\n".join(rows) + "\n")


def original_moves(out, archive):
    sheet = Image.new("RGBA", (46 * len(MOVES), 51))
    colors = ("#73f7f2", "#b29efa", "#f7ca72")
    for i, (kind, _, _, _, sprite, title, move) in enumerate(MOVES):
        frame = Image.new("RGBA", (46, 51))
        draw = ImageDraw.Draw(frame)
        draw.rounded_rectangle((7, 0, 38, 31), radius=5, fill="#153a57", outline=colors[kind])
        draw.rounded_rectangle((9, 2, 36, 29), radius=3, fill="#224e62")
        artwork = archive.preview(sprite)
        if not artwork.getbbox() and title == "Arashi":
            artwork = archive.preview(898)
        assert artwork.getbbox(), f"Missing preview art for {title} {move}"
        place_artwork(frame, artwork, (10, 3, 36, 29))
        label(draw, title, 33, 46)
        label(draw, move, 42, 46)
        sheet.alpha_composite(frame, (i * 46, 0))
    sheet.save(out / "creator_original_moves.png")


ROSTER = (
    ("coco_face.png", ("Coco",), "#efbd64"),
    ("coco_reality_face.png", ("Reality", "Slicer"), "#ad99fd"),
    ("green_face.png", ("Green", "Nature"), "#7cda79"),
    ("solar_face.png", ("Solar Coco",), "#f8a457"),
    ("jeff_face.png", ("Jeff",), "#e6bf71"),
    ("scyther_face.png", ("Black Holing", "Scyther"), "#bf87f5"),
    ("grey_face.png", ("Grey",), "#60dbe9"),
    (2294, ("Zombie",), "#bac2a8"),
    (2304, ("Toxic", "Zombie"), "#93ed59"),
    ("emerald_bot_face.png", ("Emerald", "Bot"), "#70f9ad"),
)


def roster_cards(out, archive, apk):
    sheet = Image.new("RGBA", (48 * len(ROSTER), 77))
    for i, (source, title, accent) in enumerate(ROSTER):
        frame = Image.new("RGBA", (48, 77))
        draw = ImageDraw.Draw(frame)
        draw.rounded_rectangle((0, 0, 47, 76), radius=3, fill="#121b35", outline=accent, width=2)
        if isinstance(source, int):
            portrait = archive.sprite(source)
        elif (out / source).is_file():
            portrait = Image.open(out / source).convert("RGBA")
        else:
            portrait = Image.open(BytesIO(apk.read(f"assets/{source}"))).convert("RGBA")
        if portrait.size == (48, 77):
            portrait = portrait.crop((2, 2, 46, 64))
        place_artwork(frame, portrait, (2, 2, 46, 59))
        draw.rectangle((2, 60, 45, 74), fill="#263357")
        draw.line((2, 59, 45, 59), fill=accent)
        if len(title) == 1:
            label(draw, title[0], 64, 48)
        else:
            label(draw, title[0], 61, 48, 7)
            label(draw, title[1], 68, 48, 7)
        sheet.alpha_composite(frame, (i * 48, 0))
    sheet.save(out / "roster_cards.png")


def main(apk_file, game, out):
    archive = SpriteArchive(Path(game).read_bytes())
    with ZipFile(apk_file) as apk:
        original_moves(out, archive)
        roster_cards(out, archive, apk)


if __name__ == "__main__":
    if sys.argv[1] == "--header":
        write_header(sys.argv[2])
    else:
        main(sys.argv[1], sys.argv[2], Path(sys.argv[3]))
