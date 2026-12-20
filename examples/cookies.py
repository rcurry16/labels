# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow>=11", "qrcode>=8"]
# ///
"""Christmas cookie labels, drawn from scratch with ASCII art.

Usage:
    uv run examples/cookies.py out
    uv run label.py --image out/cookies-63-dec-15.png
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from label import FONT_BOLD, HEIGHT, WIDTH, draw_icon, threshold

SAFE = 352
MONO = "/System/Library/Fonts/Menlo.ttc"

TREE = ["*", "/.\\", "/o.\\", "/.*.o\\", "/o..*.\\", "/.*.o..\\", "[___]"]
SNOWMAN = [" _===_ ", " (o.o) ", "<( : )>", "(  :  )", " '---' "]


def draw_cookie(side: int) -> tuple[Image.Image, Image.Image]:
    """Draw a bitten chocolate chip cookie, and return it with its paste mask."""
    s = side * 4
    im, mask = Image.new("L", (s, s), 255), Image.new("L", (s, s), 0)
    d, m = ImageDraw.Draw(im), ImageDraw.Draw(mask)
    d.ellipse((8, 8, s - 8, s - 8), fill=255, outline=0, width=12)
    m.ellipse((8, 8, s - 8, s - 8), fill=255)
    chips = (
        (62, 70, 15),
        (112, 52, 12),
        (102, 108, 17),
        (52, 128, 13),
        (150, 138, 15),
        (98, 166, 13),
    )
    bites = ((196, 40, 34), (168, 14, 24), (212, 78, 22))
    for x, y, r in chips:
        d.ellipse((x - r, y - r, x + r, y + r), fill=0)
    for x, y, r in bites:
        d.ellipse((x - r - 12, y - r - 12, x + r + 12, y + r + 12), fill=0)
    for x, y, r in bites:
        m.ellipse((x - r, y - r, x + r, y + r), fill=0)
    small, small_mask = (i.resize((side, side), Image.Resampling.LANCZOS) for i in (im, mask))
    return small, threshold(small_mask, 128)


def centred(draw: ImageDraw.ImageDraw, cx: int, y: int, text: str, size: int) -> None:
    """Draw bold text centred on cx, with the top of its ink at y."""
    font = ImageFont.truetype(FONT_BOLD, size)
    box = draw.textbbox((0, 0), text, font=font)
    draw.text((cx - (box[0] + box[2]) / 2, y - box[1]), text, font=font, fill=0)


def draw_label(count: int, art: list[str], size: int, step: int, icons: str) -> Image.Image:
    """Draw one cookie label."""
    img = Image.new("L", (WIDTH, HEIGHT), 255)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle((6, 6, SAFE - 4, HEIGHT - 7), 14, outline=0, width=3)
    mono = ImageFont.truetype(MONO, size, index=1)
    y = 22 + (136 - step * len(art)) // 2
    for i, line in enumerate(art):
        draw.text((84 - mono.getlength(line) / 2, y + i * step), line, font=mono, fill=0)
    centred(draw, 246, 20, str(count), 84)
    centred(draw, 246, 92, "cookies", 36)
    centred(draw, 246, 136, "Dec 15/26", 32)
    for i, emoji in enumerate(icons):
        icon, mask = draw_cookie(54) if emoji == "🍪" else draw_icon(emoji, 54)
        img.paste(icon, (20 + i * 65, 172), mask)
    return threshold(img, 128)


def main() -> None:
    """Save both labels in the folder given on the command line."""
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    draw_label(63, TREE, 24, 20, "⭐🍪🎄🍪🎁").save(out / "cookies-63-dec-15.png")
    draw_label(60, SNOWMAN, 29, 27, "⛄🍪🦌🍪🔔").save(out / "cookies-60-dec-15.png")


if __name__ == "__main__":
    main()
