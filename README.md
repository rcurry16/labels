# labels

Print labels on a NiimBot B1 from the Mac terminal. You don't need the phone app or a browser.

```bash
uv run label.py "Holiday Espresso Coffee Beans" "150g Dec 3/26"
```

![A coffee label with a bold title on two rows and the weight and date below](examples/coffee.png)

It works with one printer, one label size and one system: the NiimBot B1, 50x30 mm labels and macOS.

## Install

You need [Homebrew](https://brew.sh), a B1 and a roll of 50x30 mm labels.

```bash
brew install node uv
git clone https://github.com/rcurry16/labels.git
cd labels
npm install
```

uv downloads Python and the drawing libraries the first time you run `label.py`.

## Print your first label

1. Turn the printer on. Close the NiimBot phone app, because the printer takes one connection at a time.

2. Find the printer and save its name. macOS may ask to let your terminal use Bluetooth. Allow it, then run the command again.

   ```bash
   uv run label.py --setup
   ```

3. Print the ruler. It shows how far off centre your printer prints.

   ```bash
   uv run label.py --calibrate
   ```

4. Measure from the left edge of the label to the 0 tick, in mm. Take away 1, then save the result. For example, a gap of 4 mm is an offset of 3.

   ```bash
   uv run label.py --offset 3
   ```

5. Print a label.

   ```bash
   uv run label.py "Spare Keys" "Front door"
   ```

## Write text

The first text is the bold title. Each one after it is a new line. The tool picks the largest size that fits, and wraps long lines.

Use `___` for a blank to write in. The blank is at least 12 mm wide, with 8 mm of space above it. Each underscore after the sixth adds 2 mm.

```bash
uv run label.py "Chicken wings, Dec 19/26" "______ wings" "425 in oven for 20-25 mins" "turn every 5 mins"
```

![A label with a blank to write the number of wings on](examples/wings.png)

If the text can't fit, the tool says so and prints nothing.

## Add icons, pictures and QR codes

```bash
uv run label.py "63 cookies" "Dec 15/26" --icons "⭐🎄🎁" --border
```

![A label with a frame and a row of star, tree and gift icons](examples/icons.png)

```bash
uv run label.py "Espresso Beans" "Roasted Sep 10" --qr "https://example.com/beans/42"
```

![A label with text on the left and a QR code on the right](examples/qr.png)

`--image photo.png` prints a picture in black and white dots, with or without text.

## Options

| Option | What it does |
| --- | --- |
| `--icons "⭐🎄"` | Draws a row of emoji |
| `--border` | Draws a frame |
| `--image FILE` | Prints a picture, on the left if there is text |
| `--qr TEXT` | Adds a QR code. Refuses one too dense to scan |
| `--copies N` | Prints more than one |
| `--density 1-5` | Sets how dark the print is. The default is 3 |
| `--preview` | Opens the label on screen and doesn't print |
| `--dry-run` | Saves the label and doesn't print |
| `--out FILE` | Saves the label somewhere other than `out/` |
| `--line2 TEXT` | Sets the second line, the same as a second text |
| `--printer NAME` | Uses this printer, not the saved one |
| `--setup` | Finds the printer and saves its name |
| `--calibrate` | Prints the ruler |
| `--offset MM` | Saves how far right of centre the printer prints. Use a negative number for left |

Your printer's name and offset are in `settings.json`, which git ignores.

## Draw your own

A 384x240 picture prints as drawn, so you can make a label in any program. Anything lighter than mid grey turns white, and the rest turns black. Keep the right 32 dots blank if your offset is 3. [examples/cookies.py](examples/cookies.py) draws this one with ASCII art:

```bash
uv run examples/cookies.py out
uv run label.py --image out/cookies-63-dec-15.png
```

![A cookie label with an ASCII Christmas tree and a row of icons](examples/cookies.png)

## Fix problems

- "The printer did not respond" or "no B1 found": the printer is asleep, too far away, or connected to the phone app. Wake it, close the app and try again.
- `Timeout waiting for Noble to be powered on`: your terminal can't use Bluetooth. Allow it in System Settings, under Privacy and Security, then Bluetooth.
- The print is faint: use `--density 5`.
- The print is off centre or cut off on one side: run `--calibrate` again. This can change when you reseat the roll.

To see how many labels are left on the roll, run `npx niimblue-cli rfid -t ble -a NAME` with your printer's name.

## Change the code

`label.py` draws the label with [Pillow](https://python-pillow.org). [niimblue-node](https://github.com/MultiMote/niimblue-node) sends it to the printer over Bluetooth.

Run `./check.sh` before you commit. It runs the linter, the type checker and the tests, and never contacts a printer.

`npm audit` reports `zod`, which niimblue-node uses only in its server mode. This tool never starts that server.

## Use it with Claude

This part is optional. The repo has a [Claude Code](https://claude.com/claude-code) skill, so you can ask for a label in plain words. Claude draws the label, looks at the image and prints it.

It works when you run Claude in this folder. To use it from any folder, link it:

```bash
mkdir -p ~/.claude/skills
ln -s "$PWD/.claude/skills/label" ~/.claude/skills/label
```
