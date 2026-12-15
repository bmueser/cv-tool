"""Draw the Add CV Line icon: a parchment scroll with "CV" on it. Writes a 1024 px PNG.

    python make_icon.py <out.png>

Drawn at twice the size and scaled down, so the edges are smooth. Needs Pillow and a serif
font that ships with macOS (Baskerville, else Georgia or Times).
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

S = 2048  # drawing size; the PNG is half of it
PAPER, PAPER_DARK, PAPER_EDGE = (243, 229, 196), (214, 189, 140), (160, 128, 78)
INK, RIBBON = (52, 36, 24), (138, 30, 36)
FONTS = [("/System/Library/Fonts/Supplemental/Baskerville.ttc", 1), ("/System/Library/Fonts/Supplemental/Georgia Bold.ttf", 0),
         ("/System/Library/Fonts/Supplemental/Times New Roman Bold.ttf", 0)]


def font(size):
    for path, index in FONTS:
        if Path(path).exists():
            return ImageFont.truetype(path, size, index=index)
    return ImageFont.load_default(size)


def roll(d, top, bottom, left, right):
    """A rolled end: a shaded cylinder with a spiral at each end."""
    h = bottom - top
    bands = 24
    for i in range(bands):  # light in the middle, darker to the edges
        t = abs(i - bands * 0.38) / bands
        c = tuple(int(a + (b - a) * min(1, t * 1.8)) for a, b in zip(PAPER, PAPER_DARK))
        y0 = top + h * i / bands
        d.rectangle([left + h / 2, y0, right - h / 2, y0 + h / bands + 1], fill=c)
    d.line([left + h / 2, top, right - h / 2, top], fill=PAPER_EDGE, width=10)
    d.line([left + h / 2, bottom, right - h / 2, bottom], fill=PAPER_EDGE, width=10)
    for cx in (left + h / 2, right - h / 2):
        d.ellipse([cx - h / 2, top, cx + h / 2, bottom], fill=PAPER_DARK, outline=PAPER_EDGE, width=10)
        for k, r in enumerate((0.36, 0.22, 0.1)):
            d.ellipse([cx - h * r, top + h / 2 - h * r, cx + h * r, top + h / 2 + h * r],
                      fill=PAPER if k % 2 else PAPER_DARK, outline=PAPER_EDGE, width=8)


def draw():
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    left, right = 430, 1618
    body_top, body_bottom = 470, 1580
    roll_h = 250

    shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle([left - 40, body_top - roll_h / 2 + 60, right + 40, body_bottom + roll_h / 2 + 70],
                                             radius=120, fill=(0, 0, 0, 110))
    img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(45)))

    d = ImageDraw.Draw(img)
    d.rectangle([left, body_top, right, body_bottom], fill=PAPER, outline=PAPER_EDGE, width=10)
    shade = Image.new("RGBA", (S, S), (0, 0, 0, 0))  # a faint shade along both sides of the sheet, blended in
    sd = ImageDraw.Draw(shade)
    for i in range(18):
        a = int(70 * (1 - i / 18))
        sd.line([left + 8 + i * 5, body_top, left + 8 + i * 5, body_bottom], fill=PAPER_EDGE + (a,), width=5)
        sd.line([right - 8 - i * 5, body_top, right - 8 - i * 5, body_bottom], fill=PAPER_EDGE + (a,), width=5)
    img.alpha_composite(shade)
    d = ImageDraw.Draw(img)

    cv = font(560)
    box = d.textbbox((0, 0), "CV", font=cv, anchor="ls")
    d.text(((left + right) / 2 - (box[0] + box[2]) / 2, 1130), "CV", font=cv, fill=INK, anchor="ls")
    for k, y in enumerate((1250, 1335, 1420)):  # lines of text below
        inset = 150 + 110 * (k == 2)
        d.line([left + inset, y, right - inset - 90 * (k == 1), y], fill=PAPER_EDGE, width=16)

    roll(d, body_top - roll_h / 2, body_top + roll_h / 2, left - 130, right + 130)
    roll(d, body_bottom - roll_h / 2, body_bottom + roll_h / 2, left - 130, right + 130)
    d.polygon([(1385, body_bottom + roll_h / 2 - 20), (1475, body_bottom + roll_h / 2 - 20),
               (1475, body_bottom + roll_h / 2 + 190), (1430, body_bottom + roll_h / 2 + 140),
               (1385, body_bottom + roll_h / 2 + 190)], fill=RIBBON)  # a ribbon from the lower roll
    return img.resize((S // 2, S // 2), Image.LANCZOS)


if __name__ == "__main__":
    draw().save(sys.argv[1] if len(sys.argv) > 1 else "icon.png")
