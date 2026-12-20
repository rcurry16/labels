# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow>=11", "qrcode>=8"]
# ///
"""Draw a 50x30 mm label for the NiimBot B1 and print it.

Usage:
    uv run label.py "Title" ["More text" ...] [options]
    uv run label.py --help

The image is 384x240 dots (203 dpi, 8 dots per mm). The print head does not land
exactly on the centre of the label, so a strip on one side stays blank. The
"offset_mm" setting sets its width. Run --calibrate to measure it.
"""

from __future__ import annotations

import argparse
import functools
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import qrcode
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
from qrcode.exceptions import DataOverflowError

ROOT = Path(__file__).resolve().parent
OUT_DIR = ROOT / "out"
SETTINGS_FILE = ROOT / "settings.json"
RULER = ROOT / "calibration.png"
CLI = ROOT / "node_modules" / ".bin" / "niimblue-cli"

WIDTH, HEIGHT = 384, 240
DOTS_PER_MM = 8
DEFAULT_OFFSET_MM = 3.0
MAX_OFFSET_MM = 10
MARGIN = 10
GAP = 12

TITLE_MAX, BODY_MAX, TEXT_MIN = 72, 36, 16
# Sizes that read well at arm's length. Text wraps only when it would be smaller.
TITLE_GOOD, BODY_GOOD = 40, 24
# How much readability an extra row must add to be worth it.
ROW_COST = 0.2

BLANK = re.compile(r"(_{3,})")
BLANK_MIN_WIDTH = 12 * DOTS_PER_MM
BLANK_CLEARANCE = 8 * DOTS_PER_MM
BLANK_PER_UNDERSCORE = 2 * DOTS_PER_MM
RULE = 3

QR_SIDE = 160
QR_MIN_DOT = 3
ICON_SIDE, ICON_ALONE_SIDE, ICON_MIN = 54, 160, 24

FONT_BOLD = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
FONT_REGULAR = "/System/Library/Fonts/Supplemental/Arial.ttf"
FONT_EMOJI = "/System/Library/Fonts/Apple Color Emoji.ttc"

# Parts of flags, keycaps, skin tones and joined emoji. Pillow draws these as separate
# pictures unless the fribidi library is installed.
JOINED_EMOJI = re.compile(
    "[\N{ZERO WIDTH JOINER}\N{COMBINING ENCLOSING KEYCAP}"
    "\N{REGIONAL INDICATOR SYMBOL LETTER A}-\N{REGIONAL INDICATOR SYMBOL LETTER Z}"
    "\N{EMOJI MODIFIER FITZPATRICK TYPE-1-2}-\N{EMOJI MODIFIER FITZPATRICK TYPE-6}"
    "\N{TAG SPACE}-\N{CANCEL TAG}]"
)


class LabelError(Exception):
    """A problem the user can fix. The message is shown without a traceback."""


@dataclass(frozen=True)
class Box:
    """A rectangle on the label, in dots. Right and bottom are exclusive."""

    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top


@dataclass(frozen=True)
class Row:
    """One drawn row of text. A long line becomes several rows."""

    text: str
    font_path: str
    size: int
    x: float
    baseline: int


# --- Text -------------------------------------------------------------------


@functools.cache
def load_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    """Return a font, loaded once per size."""
    return ImageFont.truetype(path, size)


def split_blanks(text: str) -> list[str]:
    """Split text into runs of words and runs of three or more underscores."""
    return [piece for piece in BLANK.split(text) if piece]


def piece_width(piece: str, font: ImageFont.FreeTypeFont) -> float:
    """Return the width of one piece from split_blanks."""
    if BLANK.fullmatch(piece):
        return max(BLANK_MIN_WIDTH, BLANK_PER_UNDERSCORE * len(piece))
    return font.getlength(piece)


def text_width(text: str, font: ImageFont.FreeTypeFont) -> float:
    """Return the width of a row, with its write-in blanks at full size."""
    return sum(piece_width(piece, font) for piece in split_blanks(text))


def row_extent(text: str, font: ImageFont.FreeTypeFont) -> tuple[int, int]:
    """Return the dots a row needs above and below its baseline."""
    words = "".join(p for p in split_blanks(text) if not BLANK.fullmatch(p))
    box = font.getbbox("Hg" + words, anchor="ls")
    above, below = round(-box[1]), round(box[3])
    if BLANK.search(text):
        above, below = max(above, BLANK_CLEARANCE), max(below, RULE)
    return above, below


def wrap(text: str, font: ImageFont.FreeTypeFont, width: int) -> list[str] | None:
    """Break text into rows that fit width, or return None if one word is too wide."""
    rows: list[str] = []
    for word in text.split():
        if text_width(word, font) > width:
            return None
        if rows and text_width(f"{rows[-1]} {word}", font) <= width:
            rows[-1] += f" {word}"
        else:
            rows.append(word)
    return rows


def lay_out(lines: list[str], box: Box) -> list[Row]:
    """Choose sizes and positions for a bold title and the lines under it.

    The later lines share one size, which is never larger than the title. Among the
    sizes that fit, this weighs readable text against extra rows, then prefers larger text.
    """
    title, body = lines[0], lines[1:]
    best_score: tuple[float, ...] = ()
    best_rows: list[tuple[str, str, int]] = []
    best_height = 0
    for title_size in range(TITLE_MAX, TEXT_MIN - 1, -2):
        title_rows = wrap(title, load_font(FONT_BOLD, title_size), box.width)
        if title_rows is None:
            continue
        for body_size in range(min(BODY_MAX, title_size), TEXT_MIN - 1, -2):
            rows = [(row, FONT_BOLD, title_size) for row in title_rows]
            for line in body:
                wrapped = wrap(line, load_font(FONT_REGULAR, body_size), box.width)
                if wrapped is None:
                    break
                rows += [(row, FONT_REGULAR, body_size) for row in wrapped]
            else:
                extents = [row_extent(t, load_font(p, s)) for t, p, s in rows]
                height = sum(a + b for a, b in extents) + GAP * (len(rows) - 1)
                readable = min(title_size / TITLE_GOOD, 1) + min(body_size / BODY_GOOD, 1)
                score = (readable - ROW_COST * len(rows), title_size, body_size)
                if height <= box.height and score > best_score:
                    best_score, best_rows, best_height = score, rows, height
    if not best_rows:
        raise LabelError(
            "the text doesn't fit on the label. Use fewer words, lines or underscores."
        )

    placed: list[Row] = []
    y = box.top + (box.height - best_height) // 2
    for text, path, size in best_rows:
        font = load_font(path, size)
        above, below = row_extent(text, font)
        x = box.left + (box.width - text_width(text, font)) / 2
        placed.append(Row(text, path, size, x, y + above))
        y += above + below + GAP
    return placed


def draw_row(draw: ImageDraw.ImageDraw, row: Row) -> None:
    """Draw one row, with a rule on the baseline for each write-in blank."""
    font = load_font(row.font_path, row.size)
    x = row.x
    for piece in split_blanks(row.text):
        width = piece_width(piece, font)
        if BLANK.fullmatch(piece):
            left, top = round(x), row.baseline
            draw.rectangle((left, top, left + int(width) - 1, top + RULE - 1), fill=0)
        else:
            draw.text((x, row.baseline), piece, font=font, fill=0, anchor="ls")
        x += width


def check_characters(lines: list[str]) -> None:
    """Raise if Arial would draw an empty box in place of a character."""

    def drawn(char: str) -> bytes:
        img = Image.new("L", (2 * BODY_MAX, 2 * BODY_MAX))
        font = load_font(FONT_REGULAR, BODY_MAX)
        ImageDraw.Draw(img).text((BODY_MAX // 2, 0), char, font=font, fill=255)
        return img.tobytes()

    missing = drawn(chr(0xFFFF))
    for char in dict.fromkeys("".join(lines)):
        if not char.isspace() and drawn(char) == missing:
            raise LabelError(f"the font has no {char!r}. For emoji, use --icons.")


# --- QR codes, icons and pictures -------------------------------------------


def threshold(img: Image.Image, cutoff: int) -> Image.Image:
    """Turn a grey image into pure black and white. Dots at or above cutoff are white."""
    return img.point([0] * cutoff + [255] * (256 - cutoff))


def make_qr(payload: str, side: int) -> Image.Image:
    """Draw payload as a QR code that fits side, with dots of at least 3 pixels."""
    qr = qrcode.QRCode(error_correction=qrcode.ERROR_CORRECT_M, border=0)
    qr.add_data(payload)
    try:
        qr.make(fit=True)
    except (DataOverflowError, ValueError):
        raise LabelError("the --qr text is too long for any QR code.") from None
    modules = qr.modules_count
    dot = side // modules
    if dot < QR_MIN_DOT:
        raise LabelError(
            f"the --qr code won't scan. Its dots would be {dot} pixels wide and need to be "
            f"at least {QR_MIN_DOT}. Use a shorter link, or take other things off the label."
        )
    code = Image.new("L", (modules, modules), 255)
    for y, line in enumerate(qr.get_matrix()):
        for x, dark in enumerate(line):
            if dark:
                code.putpixel((x, y), 0)
    return code.resize((modules * dot, modules * dot), Image.Resampling.NEAREST)


def draw_icon(emoji: str, side: int) -> tuple[Image.Image, Image.Image]:
    """Draw an emoji as black and white art, and return it with its paste mask.

    The shading is dithered inside a solid black outline.
    """
    im = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    font = load_font(FONT_EMOJI, 160)
    ImageDraw.Draw(im).text((20, 20), emoji, font=font, embedded_color=True)
    ink = im.getbbox()
    if ink is None:
        raise LabelError(f"there is no emoji for {emoji!r}. --icons takes emoji only.")
    im = im.crop(ink)
    im.thumbnail((side - 4, side - 4), Image.Resampling.LANCZOS)
    pad = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    pad.paste(im, ((side - im.width) // 2, (side - im.height) // 2))
    mask = threshold(pad.getchannel("A"), 111)
    grey = Image.new("RGBA", pad.size, "white")
    grey.alpha_composite(pad)
    lighter = [min(255, int(v * 1.25 + 25)) for v in range(256)]
    shaded = ImageOps.autocontrast(grey.convert("L")).point(lighter)
    art = Image.new("L", pad.size, 0)
    art.paste(shaded.convert("1").convert("L"), (0, 0), mask)
    return art, mask.filter(ImageFilter.MaxFilter(5))


def icon_row(icons: str, width: int, max_side: int) -> Image.Image:
    """Draw emoji side by side, as large as width and max_side allow."""
    if JOINED_EMOJI.search(icons):
        raise LabelError("--icons can't draw flags, keycaps, skin tones or joined emoji.")
    emoji = [c for c in icons if not c.isspace() and c != "\N{VARIATION SELECTOR-16}"]
    if not emoji:
        raise LabelError("--icons needs at least one emoji.")
    gaps = GAP * (len(emoji) - 1)
    side = min(max_side, (width - gaps) // len(emoji))
    if side < ICON_MIN:
        raise LabelError(f"{len(emoji)} icons don't fit in one row. Use fewer.")
    row = Image.new("L", (side * len(emoji) + gaps, side), 255)
    for i, one in enumerate(emoji):
        art, mask = draw_icon(one, side)
        row.paste(art, (i * (side + GAP), 0), mask)
    return row


def open_picture(path: Path) -> Image.Image:
    """Open a picture the right way up, in grey on a white background."""
    try:
        with Image.open(path) as source:
            picture = ImageOps.exif_transpose(source).convert("RGBA")
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as err:
        raise LabelError(f"can't read the picture {path}: {err}") from None
    flat = Image.new("RGBA", picture.size, "white")
    flat.alpha_composite(picture)
    return flat.convert("L")


# --- The label --------------------------------------------------------------


def safe_area(offset_mm: float) -> tuple[int, int]:
    """Return the left and right edges of the part of the image that lands on the label."""
    blank = round((abs(offset_mm) + 1) * DOTS_PER_MM) if offset_mm else 0
    return (0, WIDTH - blank) if offset_mm >= 0 else (blank, WIDTH)


def paste_centred(img: Image.Image, part: Image.Image, box: Box) -> None:
    """Paste part in the middle of box."""
    x = box.left + (box.width - part.width) // 2
    img.paste(part, (x, box.top + (box.height - part.height) // 2))


def render(
    lines: list[str],
    *,
    qr: str | None = None,
    icons: str | None = None,
    image: Path | None = None,
    border: bool = False,
    offset_mm: float = DEFAULT_OFFSET_MM,
) -> Image.Image:
    """Compose the label in pure black and white.

    Icons go along the bottom, a picture on the left and a QR code on the right. Text
    takes the space that is left. A 384x240 picture on its own is not resized or dithered.
    """
    lines = [line for line in lines if line.strip()]
    if not (lines or qr or icons or image):
        raise LabelError("nothing to print. Give some text, --icons, --image or --qr.")
    check_characters(lines)
    picture = open_picture(image) if image else None
    if picture and picture.size == (WIDTH, HEIGHT) and not (lines or qr or icons or border):
        return threshold(picture, 128)

    img = Image.new("L", (WIDTH, HEIGHT), 255)
    draw = ImageDraw.Draw(img)
    left, right = safe_area(offset_mm)
    box = Box(left + MARGIN, MARGIN, right - MARGIN, HEIGHT - MARGIN)
    if border:
        draw.rounded_rectangle((left + 6, 6, right - 4, HEIGHT - 7), 14, outline=0, width=3)
        box = Box(left + 18, 18, right - 16, HEIGHT - 18)

    if icons and not (lines or qr or picture):
        paste_centred(img, icon_row(icons, box.width, ICON_ALONE_SIDE), box)
    elif icons:
        row = icon_row(icons, box.width, ICON_SIDE)
        paste_centred(img, row, Box(box.left, box.bottom - row.height, box.right, box.bottom))
        box = Box(box.left, box.top, box.right, box.bottom - row.height - GAP // 2)

    if qr:
        code = make_qr(qr, min(QR_SIDE, box.height))
        if not (lines or picture):
            paste_centred(img, code, box)
        else:
            split = box.right - code.width
            paste_centred(img, code, Box(split, box.top, box.right, box.bottom))
            box = Box(box.left, box.top, split - GAP, box.bottom)

    if picture:
        width = box.width * 9 // 20 if lines else box.width
        fitted = ImageOps.contain(ImageOps.autocontrast(picture), (width, box.height))
        frame = Box(box.left, box.top, box.left + width, box.bottom)
        paste_centred(img, fitted.convert("1").convert("L"), frame)
        box = Box(frame.right + GAP, box.top, box.right, box.bottom)

    if lines:
        for row in lay_out(lines, box):
            draw_row(draw, row)
    return threshold(img, 128)


# --- Settings and the printer -----------------------------------------------


def load_settings() -> dict[str, Any]:
    """Read the saved printer name and offset. Missing settings are left out."""
    try:
        settings = json.loads(SETTINGS_FILE.read_text())
    except FileNotFoundError:
        return {}
    except ValueError:
        settings = None
    if (
        not isinstance(settings, dict)
        or not isinstance(settings.get("printer", ""), str)
        or type(settings.get("offset_mm", 0)) not in (int, float)
        or not abs(settings.get("offset_mm", 0)) <= MAX_OFFSET_MM
    ):
        raise LabelError(f"{SETTINGS_FILE} is damaged. Delete it and run --setup again.")
    return settings


def save_setting(name: str, value: str | float) -> None:
    """Save one setting and keep the others."""
    SETTINGS_FILE.write_text(json.dumps(load_settings() | {name: value}, indent=2) + "\n")


def run(cmd: list[str], *, capture: bool = False) -> subprocess.CompletedProcess[str]:
    """Run another program. Every print, scan and preview goes through here."""
    stdout = subprocess.PIPE if capture else None
    return subprocess.run(cmd, cwd=ROOT, text=True, stdout=stdout, check=False)


def run_printer_cli(*args: str, capture: bool = False) -> str:
    """Run niimblue-cli over Bluetooth and return its output if captured."""
    if not CLI.exists():
        raise LabelError(f"the printer software is missing. Run: npm install --prefix {ROOT}")
    command, *rest = args
    result = run([str(CLI), command, "-t", "ble", *rest], capture=capture)
    if result.returncode:
        raise LabelError(
            "the printer did not respond. Wake it, close the NiimBot phone app, and check "
            "that your terminal has Bluetooth permission in System Settings."
        )
    return result.stdout or ""


def find_printer() -> str:
    """Scan for a B1 and return its Bluetooth name."""
    print("Looking for a NiimBot B1. This takes 15 seconds.", flush=True)
    found = run_printer_cli("scan", "-n", "15000", capture=True)
    names = {line.partition(": ")[2].strip() for line in found.splitlines()}
    printers = sorted(name for name in names if name.startswith("B1-"))
    if not printers:
        raise LabelError("no B1 found. Wake the printer, close the phone app and try again.")
    if len(printers) > 1:
        raise LabelError(
            f"found {len(printers)} printers: {', '.join(printers)}. "
            "Choose one with: --setup --printer NAME"
        )
    return printers[0]


def print_png(path: Path, printer: str, copies: int, density: int) -> None:
    """Send the PNG to the printer."""
    run_printer_cli(
        "print", "-a", printer, "-o", "top", "-n", str(copies), "-q", str(density), str(path)
    )


# --- Command line -----------------------------------------------------------


def slugify(text: str) -> str:
    """Turn label text into a safe filename stem."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "label"


def copies_type(value: str) -> int:
    """Parse --copies as a whole number of at least 1."""
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def offset_type(value: str) -> float:
    """Parse --offset as a distance in mm."""
    number = float(value)
    if not abs(number) <= MAX_OFFSET_MM:
        raise argparse.ArgumentTypeError(f"must be between -{MAX_OFFSET_MM} and {MAX_OFFSET_MM}")
    return number


def build_parser() -> argparse.ArgumentParser:
    """Describe the command line."""
    parser = argparse.ArgumentParser(
        description="Draw a 50x30 mm label and print it on a NiimBot B1.",
        epilog="Use ___ in the text for a blank to write in. More underscores make it wider.",
    )
    parser.add_argument("text", nargs="*", help="a bold title, then one line each")
    parser.add_argument("--line2", help="the second line, the same as a second text")
    parser.add_argument("--icons", metavar="EMOJI", help="a row of emoji, such as ⭐🎄🎁")
    parser.add_argument("--border", action="store_true", help="draw a frame")
    parser.add_argument("--image", type=Path, metavar="FILE", help="a photo or drawing")
    parser.add_argument("--qr", metavar="TEXT", help="a QR code, usually of a web address")
    parser.add_argument("--copies", type=copies_type, default=1, metavar="N")
    parser.add_argument(
        "--density", type=int, choices=range(1, 6), default=3, help="print darkness"
    )
    parser.add_argument("--out", type=Path, help="where to save the PNG (default: out/)")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--preview", action="store_true", help="open the PNG, don't print")
    output.add_argument("--dry-run", action="store_true", help="save the PNG, don't print")
    printer = parser.add_argument_group("printer")
    printer.add_argument("--printer", metavar="NAME", help="use this printer, not the saved one")
    actions = printer.add_mutually_exclusive_group()
    actions.add_argument("--setup", action="store_true", help="find the printer and save its name")
    actions.add_argument("--calibrate", action="store_true", help="print a ruler")
    actions.add_argument(
        "--offset",
        type=offset_type,
        metavar="MM",
        help="save how far right of centre the printer prints (negative for left)",
    )
    return parser


def create_label(args: argparse.Namespace, offset_mm: float) -> Path:
    """Draw the label the arguments ask for and save it."""
    lines = list(args.text)
    if args.line2:
        lines.insert(1, args.line2)
    label = render(
        lines,
        qr=args.qr,
        icons=args.icons,
        image=args.image,
        border=args.border,
        offset_mm=offset_mm,
    )
    name = lines[0] if lines else args.image.stem if args.image else "label"
    out = (args.out or OUT_DIR / f"{slugify(name)}.png").resolve()
    if args.image and out.exists() and out.samefile(args.image):
        out = out.with_stem(f"{out.stem}-label")
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
        label.save(out, format="PNG")
    except OSError as err:
        raise LabelError(f"can't save {out}: {err.strerror}") from None
    print(f"wrote {out}")
    return out


def run_command(args: argparse.Namespace) -> None:
    """Do what the arguments ask."""
    if args.setup:
        name = args.printer or find_printer()
        save_setting("printer", name)
        print(f"Saved {name} as your printer. Next, run --calibrate.")
        return
    if args.offset is not None:
        save_setting("offset_mm", args.offset)
        print(f"Saved an offset of {args.offset:g} mm.")
        return

    settings = load_settings()
    printer: str = args.printer or settings.get("printer", "")
    printing = not (args.preview or args.dry_run)
    if printing and not printer:
        raise LabelError("no printer saved. Run --setup first, or use --printer NAME.")

    if args.calibrate:
        path = RULER
    else:
        path = create_label(args, settings.get("offset_mm", DEFAULT_OFFSET_MM))
    if args.preview:
        run(["open", str(path)])
    if printing:
        print_png(path, printer, args.copies, args.density)
        if args.calibrate:
            print(
                "Measure from the left edge of the label to the 0 tick, in mm. "
                "Take away 1, then save the result with --offset."
            )


def main(argv: list[str] | None = None) -> int:
    """Run the command line and return the exit code."""
    parser = build_parser()
    args = parser.parse_intermixed_args(argv)
    content = args.text or args.line2 or args.icons or args.image or args.qr or args.border
    if content and (args.setup or args.calibrate or args.offset is not None):
        parser.error("--setup, --calibrate and --offset don't take a label")
    try:
        run_command(args)
    except LabelError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
