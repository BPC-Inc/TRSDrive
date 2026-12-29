# By Steve Brown of 80retro.com with a solid assist from Claude.
"""The icon of TRSDrive: a screen with an arrow down and one up. As a program, makes TRSDrive.ico.
That file is kept here, so only a change needs this, and pillow: python windows/icon.py windows/TRSDrive.ico
Or, for a Mac: python windows/icon.py mac/TRSDrive.icns"""
import sys

from PIL import Image, ImageDraw


def draw(size=256):
    image = Image.new("RGBA", (1024, 1024))
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle((32, 96, 992, 800), 110, fill="#c3c7cb")
    pen.rounded_rectangle((128, 184, 896, 712), 60, fill="#10202c")
    pen.rounded_rectangle((288, 856, 736, 936), 40, fill="#c3c7cb")
    pen.rectangle((448, 790, 576, 870), fill="#c3c7cb")
    for x, top in ((352, False), (672, True)):
        color = "#7fe3ff" if top else "#ffffff"
        flip = (lambda y: 896 - y) if top else (lambda y: y)
        ends = sorted((flip(264), flip(470)))
        pen.rectangle((x - 44, ends[0], x + 44, ends[1]), fill=color)
        pen.polygon([(x - 124, flip(460)), (x + 124, flip(460)), (x, flip(632))], fill=color)
    return image.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    if sys.argv[1].endswith(".icns"):
        draw(1024).save(sys.argv[1])
    else:
        draw().save(sys.argv[1], sizes=[(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 256)])
