"""Tests for label.py. The no_programs fixture stops every test from reaching a printer."""

import itertools
import json
import subprocess
from pathlib import Path

import pytest
from PIL import Image, ImageChops

import label
from examples import cookies

EXAMPLES = Path(__file__).parent.parent / "examples"
COFFEE = ["Holiday Espresso Coffee Beans", "150g Dec 3/26"]
WINGS = ["Chicken wings, Dec 19/26", "______ wings", "425 in oven for 20-25 mins", "turn often"]
SAFE_BOX = label.Box(10, 10, 342, 230)


@pytest.fixture(autouse=True)
def programs(monkeypatch, tmp_path):
    """Record the programs label.py would run, and keep its files in tmp_path."""
    calls: list[list[str]] = []
    result = subprocess.CompletedProcess([], 0, stdout="")

    def fake_run(cmd, **_):
        calls.append(cmd)
        return result

    def no_subprocess(*_args, **_kwargs):
        raise AssertionError("a test tried to run a real program")

    monkeypatch.setattr(label, "run", fake_run)
    monkeypatch.setattr(subprocess, "run", no_subprocess)
    monkeypatch.setattr(subprocess, "Popen", no_subprocess)
    monkeypatch.setattr(label, "SETTINGS_FILE", tmp_path / "settings.json")
    monkeypatch.setattr(label, "OUT_DIR", tmp_path / "out")
    cli = tmp_path / "niimblue-cli"
    cli.touch()
    monkeypatch.setattr(label, "CLI", cli)
    calls_and_result = type("Programs", (), {"calls": calls, "result": result})
    return calls_and_result


def ink(img: Image.Image) -> tuple[int, int, int, int]:
    """Return the box around every black dot."""
    box = ImageChops.invert(img).getbbox()
    assert box, "the label is blank"
    return box


def saved(tmp_path: Path, *args: str) -> Image.Image:
    """Run a dry run and return the image it saved."""
    out = tmp_path / "label.png"
    assert label.main([*args, "--dry-run", "--out", str(out)]) == 0
    return Image.open(out)


# --- Layout


def test_four_lines_are_drawn_in_order():
    rows = label.lay_out(["A", "B", "C", "D"], SAFE_BOX)
    assert [row.text for row in rows] == ["A", "B", "C", "D"]
    assert [row.baseline for row in rows] == sorted({row.baseline for row in rows})


def test_line2_is_the_second_line(tmp_path):
    with_option = saved(tmp_path, "A", "C", "--line2", "B").tobytes()
    assert with_option == saved(tmp_path, "A", "B", "C").tobytes()


def test_options_can_sit_between_texts(tmp_path):
    between = saved(tmp_path, "A", "--border", "B").tobytes()
    assert between == saved(tmp_path, "A", "B", "--border").tobytes()


def test_long_title_wraps_and_stays_the_largest():
    rows = label.lay_out(COFFEE, SAFE_BOX)
    assert [row.text for row in rows] == ["Holiday Espresso", "Coffee Beans", "150g Dec 3/26"]
    assert rows[0].size == rows[1].size >= rows[2].size
    assert rows[0].size >= 36


def test_title_does_not_wrap_for_a_small_gain():
    assert [row.text for row in label.lay_out(WINGS, SAFE_BOX)] == WINGS


def test_short_title_stays_on_one_row():
    assert [r.text for r in label.lay_out(["Spare Keys", "Front door"], SAFE_BOX)] == [
        "Spare Keys",
        "Front door",
    ]


@pytest.mark.parametrize("border", [False, True])
@pytest.mark.parametrize(
    "lines",
    [COFFEE, WINGS, ["A", "B", "C", "D"], ["Spare Keys"], ["___"], ["Ågård jpqy", "Çé"]],
)
def test_ink_stays_in_the_safe_area(lines, border):
    left, top, right, bottom = ink(label.render(lines, border=border))
    assert left >= 6 and top >= 6 and right <= 349 and bottom <= 234


@pytest.mark.parametrize("border", [False, True])
@pytest.mark.parametrize("text", ["___", "___ wings", "Opened ___ by"])
def test_blank_is_wide_enough_with_room_to_write(text, border):
    img = label.render(["Chicken wings", text], border=border)
    row = next(
        r
        for r in label.lay_out(
            ["Chicken wings", text],
            label.Box(18, 18, 336, 222) if border else SAFE_BOX,
        )
        if "___" in r.text
    )
    black = [x for x in range(label.WIDTH) if img.getpixel((x, row.baseline + 1)) == 0]
    runs, start = [], None
    for x in range(label.WIDTH + 1):
        if x in black and start is None:
            start = x
        elif x not in black and start is not None:
            runs.append((start, x))
            start = None
    left, right = max(runs, key=lambda run: run[1] - run[0])
    assert right - left >= 96
    clear = img.crop((left, row.baseline - 64, right, row.baseline))
    assert clear.getextrema() == (255, 255)


def test_more_underscores_make_a_wider_blank():
    font = label.load_font(label.FONT_REGULAR, 24)
    assert label.text_width("___", font) == 96
    assert label.text_width("_" * 10, font) == 160


@pytest.mark.parametrize(
    "lines",
    [
        ["word " * 80],
        ["x" * 60],
        list("ABCDEFGHIJKLMNOP"),
        ["_" * 40],
        ["___", "___", "___", "___"],
    ],
)
def test_text_that_cannot_fit_prints_and_saves_nothing(lines, programs, tmp_path, capsys):
    out = tmp_path / "label.png"
    assert label.main([*lines, "--printer", "B1-TEST", "--out", str(out)]) == 1
    assert "doesn't fit" in capsys.readouterr().err
    assert programs.calls == []
    assert not out.exists()


def test_emoji_in_text_points_to_icons(capsys):
    assert label.main(["🎄 Cookies", "--dry-run"]) == 1
    assert "--icons" in capsys.readouterr().err


@pytest.mark.parametrize("args", [[], [""], ["  ", "\n"], ["--border"]])
def test_nothing_to_print_is_an_error(args, capsys):
    assert label.main([*args, "--dry-run"]) == 1
    assert "nothing to print" in capsys.readouterr().err


# --- Extras


def test_label_is_pure_black_and_white(tmp_path):
    img = saved(tmp_path, *COFFEE, "--icons", "⭐🎄🎁", "--border")
    assert img.size == (384, 240)
    assert set(img.tobytes()) == {0, 255}


def test_icons_draw_a_row_under_the_text():
    plain = label.render(["63 cookies"])
    img = label.render(["63 cookies"], icons="⭐🎄🎁")
    row = img.crop((0, 176, 352, 230))
    columns = [x for x in range(352) if row.crop((x, 0, x + 1, 54)).getextrema()[0] == 0]
    groups = 1 + sum(b - a > 1 for a, b in itertools.pairwise(columns))
    assert groups == 3
    assert ink(plain)[3] < 176


def test_emoji_with_a_variation_selector_is_one_icon():
    assert label.icon_row("❤️ ⭐", 332, 54).size == (54 * 2 + label.GAP, 54)


@pytest.mark.parametrize("icons", ["👩‍🍳", "🇨🇦", "1️⃣", "👍🏽"])
def test_joined_emoji_are_refused(icons):
    with pytest.raises(label.LabelError, match="can't draw flags"):
        label.render(["Title"], icons=icons)


@pytest.mark.parametrize(
    ("icons", "message"), [(" ", "at least one"), ("abc", "no emoji"), ("⭐" * 12, "Use fewer")]
)
def test_bad_icons_are_an_error(icons, message):
    with pytest.raises(label.LabelError, match=message):
        label.render(["Title"], icons=icons)


def test_border_draws_a_frame():
    img = label.render(["Title"], border=True)
    assert ink(img) == (6, 6, 349, 234)
    assert all(img.getpixel((x, 7)) == 0 for x in range(30, 320))


def test_picture_is_fitted_and_dithered(tmp_path):
    photo = tmp_path / "photo.png"
    Image.linear_gradient("L").resize((1200, 600)).save(photo)
    img = saved(tmp_path, "--image", str(photo))
    left, top, right, bottom = ink(img)
    assert left >= 10 and right <= 342
    assert (right - left) / (bottom - top) == pytest.approx(2, abs=0.05)
    middle = img.crop((100, 110, 250, 130)).histogram()
    assert 0.4 < middle[0] / (middle[0] + middle[255]) < 0.6


def test_picture_is_turned_the_right_way_up(tmp_path):
    photo = tmp_path / "photo.jpg"
    exif = Image.Exif()
    exif[0x0112] = 6
    Image.new("L", (400, 200), 0).save(photo, exif=exif)
    assert label.open_picture(photo).size == (200, 400)


def test_clear_parts_of_a_picture_are_white(tmp_path):
    photo = tmp_path / "photo.png"
    Image.new("RGBA", (50, 50), (0, 0, 0, 0)).save(photo)
    assert label.open_picture(photo).getextrema() == (255, 255)


def test_label_sized_picture_is_not_changed(tmp_path):
    source = Image.open(EXAMPLES / "cookies.png")
    assert saved(tmp_path, "--image", str(EXAMPLES / "cookies.png")).tobytes() == source.tobytes()


def test_label_sized_drawing_keeps_clean_edges(tmp_path):
    drawing = tmp_path / "drawing.png"
    grey = Image.linear_gradient("L").resize((384, 240))
    grey.save(drawing)
    img = saved(tmp_path, "--image", str(drawing))
    assert img.tobytes() == bytes(255 if v >= 128 else 0 for v in grey.tobytes())


@pytest.mark.parametrize("args", [[], ["Photo"]])
def test_a_picture_in_the_out_folder_is_not_overwritten(args):
    label.OUT_DIR.mkdir()
    photo = label.OUT_DIR / "photo.png"
    Image.linear_gradient("L").save(photo)
    before = photo.read_bytes()
    assert label.main([*args, "--image", str(photo), "--dry-run"]) == 0
    assert photo.read_bytes() == before
    assert (label.OUT_DIR / "photo-label.png").exists()


def test_picture_sits_beside_text(tmp_path):
    photo = tmp_path / "photo.png"
    Image.new("L", (300, 300), 0).save(photo)
    img = label.render(["Keys"], image=photo)
    assert img.crop((10, 60, 100, 180)).getextrema() == (0, 0)
    assert ink(img.crop((170, 0, 384, 240)))[2] <= 342 - 170


@pytest.mark.parametrize("content", [None, b"", b"not a picture"])
def test_unreadable_picture_is_an_error(content, tmp_path, capsys):
    photo = tmp_path / "photo.png"
    if content is not None:
        photo.write_bytes(content)
    assert label.main(["--image", str(photo), "--dry-run"]) == 1
    assert "can't read the picture" in capsys.readouterr().err


def test_qr_dots_are_whole_and_at_least_three_pixels():
    code = label.make_qr("x" * 180, 160)
    assert code.size == (159, 159)
    assert code.resize((53, 53), Image.Resampling.NEAREST).resize(code.size, 0) == code


@pytest.mark.parametrize("length", [200, 2000, 5000])
def test_qr_that_would_not_scan_is_refused(length, capsys):
    assert label.main(["Title", "--qr", "x" * length, "--dry-run"]) == 1
    assert "--qr" in capsys.readouterr().err


def test_qr_refusal_gives_the_dot_size():
    with pytest.raises(label.LabelError, match="2 pixels wide and need to be at least 3"):
        label.make_qr("x" * 200, 160)


def test_preview_opens_the_image_and_does_not_print(programs, tmp_path):
    out = tmp_path / "label.png"
    assert label.main(["Title", "--preview", "--out", str(out)]) == 0
    assert programs.calls == [["open", str(out.resolve())]]


def test_dry_run_runs_nothing(programs, tmp_path):
    saved(tmp_path, "Title")
    assert programs.calls == []


# --- Printer


def test_setup_saves_the_printer_it_finds(programs):
    programs.result.stdout = "a1b2: D110-1\nc3d4: B1-TEST\n"
    assert label.main(["--setup"]) == 0
    assert json.loads(label.SETTINGS_FILE.read_text()) == {"printer": "B1-TEST"}
    assert programs.calls[0][1:] == ["scan", "-t", "ble", "-n", "15000"]


@pytest.mark.parametrize(
    ("scan", "message"), [("", "no B1 found"), ("1: B1-A\n2: B1-B\n", "--setup --printer NAME")]
)
def test_setup_saves_nothing_unless_it_finds_one_printer(scan, message, programs, capsys):
    programs.result.stdout = scan
    assert label.main(["--setup"]) == 1
    assert message in capsys.readouterr().err
    assert not label.SETTINGS_FILE.exists()


def test_printer_option_overrides_the_saved_printer(programs):
    label.save_setting("printer", "B1-SAVED")
    label.main(["Title"])
    label.main(["Title", "--printer", "B1-OTHER", "--copies", "2", "--density", "5"])
    assert [call[call.index("-a") + 1] for call in programs.calls] == ["B1-SAVED", "B1-OTHER"]
    assert programs.calls[1][-5:-1] == ["-n", "2", "-q", "5"]


def test_printing_without_a_printer_points_to_setup(programs, capsys):
    assert label.main(["Title"]) == 1
    assert "--setup" in capsys.readouterr().err
    assert programs.calls == []


def test_printer_failure_is_an_error(programs, capsys):
    programs.result.returncode = 1
    assert label.main(["Title", "--printer", "B1-TEST"]) == 1
    assert "did not respond" in capsys.readouterr().err


def test_calibrate_prints_the_ruler(programs):
    assert label.main(["--calibrate", "--printer", "B1-TEST"]) == 0
    assert programs.calls[0][-1] == str(label.RULER)
    assert label.RULER.exists()


def test_offset_is_saved_and_moves_the_label(tmp_path):
    label.save_setting("printer", "B1-TEST")
    at_default = ink(saved(tmp_path, "Title", "--border"))
    assert label.main(["--offset", "-2"]) == 0
    assert json.loads(label.SETTINGS_FILE.read_text()) == {"printer": "B1-TEST", "offset_mm": -2}
    assert at_default == (6, 6, 349, 234)
    assert ink(saved(tmp_path, "Title", "--border")) == (30, 6, 381, 234)


@pytest.mark.parametrize("content", ["{", "[]", '{"offset_mm": "3"}', '{"offset_mm": 99}'])
def test_damaged_settings_are_an_error(content, capsys):
    label.SETTINGS_FILE.write_text(content)
    assert label.main(["Title", "--dry-run"]) == 1
    assert "is damaged" in capsys.readouterr().err


def test_relative_out_works_from_another_folder(programs, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert label.main(["Title", "--printer", "B1-TEST", "--out", "here.png"]) == 0
    sent = Path(programs.calls[0][-1])
    assert sent.is_absolute()
    assert sent.samefile(tmp_path / "here.png")


@pytest.mark.parametrize("args", [["--copies", "0"], ["--density", "9"], ["--offset", "nan"]])
def test_bad_numbers_are_refused(args):
    with pytest.raises(SystemExit) as error:
        label.main(["Title", *args])
    assert error.value.code == 2


# --- Examples


def test_cookies_example_matches_the_original():
    """The icons come from the macOS emoji font, so an Apple redesign would fail this."""
    drawn = cookies.draw_label(63, cookies.TREE, 24, 20, "⭐🍪🎄🍪🎁")
    original = Image.open(EXAMPLES / "cookies.png")
    assert drawn.size == original.size
    assert drawn.tobytes() == original.tobytes()
