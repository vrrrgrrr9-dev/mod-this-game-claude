"""Render the two 24-pixel Character Creator item sprites."""
import sys
from PIL import Image, ImageDraw

sheet = Image.new("RGBA", (48, 24))
claw = ImageDraw.Draw(sheet)
claw.polygon([(3, 13), (8, 7), (13, 7), (17, 3), (22, 3), (20, 7), (15, 10), (21, 9),
              (22, 11), (16, 14), (19, 14), (18, 17), (12, 19), (10, 21), (6, 21), (3, 17)],
             fill="#44384c", outline="#211b29", width=2)
claw.polygon([(5, 15), (9, 9), (13, 9), (19, 4), (21, 4), (18, 7), (13, 11), (15, 12),
              (20, 10), (18, 12), (13, 15), (16, 16), (12, 18), (9, 17), (7, 20)],
             fill="#b9abc8")
claw.line([(6, 15), (9, 12), (11, 13), (9, 15)], fill="#f0dcea", width=1)
claw.line([(7, 17), (10, 18), (12, 16)], fill="#73ec84", width=1)

flask = Image.new("RGBA", (24, 24))
d = ImageDraw.Draw(flask)
d.polygon([(8, 3), (15, 3), (15, 8), (19, 12), (20, 16), (17, 21),
           (7, 21), (4, 17), (5, 12), (9, 8)], fill="#243b39", outline="#151f35", width=2)
d.polygon([(6, 14), (9, 12), (14, 14), (18, 12), (19, 16), (16, 20), (8, 20), (6, 17)],
          fill="#6dbc38")
d.polygon([(8, 17), (14, 16), (17, 15), (16, 19), (9, 19)], fill="#a5ff56")
d.rectangle((8, 3, 16, 6), fill="#c38a51", outline="#58361e")
d.line([(10, 8), (10, 10), (7, 13), (7, 15)], fill="#b9fff1", width=1)
d.point([(12, 16), (15, 14), (16, 11)], fill="#edffb7")
sheet.alpha_composite(flask, (24, 0))
sheet.save(sys.argv[1])
