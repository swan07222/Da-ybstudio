"""The pictures of the installer: sidebar.bmp (first and last page, 164 x 314) and header.bmp (the pages between, 150 x 57), each at twice
the size, which NSIS fits to the screen. python installer/make_art.py"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
ICON = Image.open(HERE.parent / 'app/window/icon.ico').convert('RGBA')
FONT = 'C:/Windows/Fonts/segoeui{}.ttf'


def fade(size, top, bottom):
    image = Image.new('RGB', size)
    draw = ImageDraw.Draw(image)
    for y in range(size[1]):
        grey = round(top + (bottom - top) * y / size[1])
        draw.line([(0, y), (size[0], y)], fill=(grey, grey, grey))
    return image, draw


side, draw = fade((328, 628), 44, 14)
for k in range(9):  # the floor of a scene, seen from above
    draw.line([(164 + (k - 4) * 34, 440), (164 + (k - 4) * 130, 628)], fill=(52, 52, 52), width=2)
for y in (440, 466, 504, 560):
    draw.line([(0, y), (328, y)], fill=(52, 52, 52), width=2)
icon = ICON.resize((132, 132), Image.LANCZOS)
side.paste(icon, (98, 130), icon)
draw.text((164, 306), 'Ybtianke', font=ImageFont.truetype(FONT.format('b'), 44), fill=(245, 245, 245), anchor='mm')
draw.text((164, 354), 'Studio', font=ImageFont.truetype(FONT.format(''), 38), fill=(176, 176, 176), anchor='mm')
side.save(HERE / 'sidebar.bmp')

head = Image.new('RGB', (300, 114), (255, 255, 255))  # on the white strip at the top of a page
icon = ICON.resize((84, 84), Image.LANCZOS)
head.paste(icon, (201, 15), icon)
head.save(HERE / 'header.bmp')
