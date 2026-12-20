---
name: label
description: Draw and print a label on the NiimBot B1 label printer. Use when the user asks to make, print or reprint a label, sticker or tag, such as for coffee beans, food for the freezer, cables or boxes, or gives a short form such as "Name - 150g - Nov 6/26 x2". Not for labels in GitHub, Gmail or code.
---

# Label

Draw the label, look at it, then print it. Don't ask before printing.

## Find the tool

`label.py` is three folders up from this file. This prints that folder, through the link in `~/.claude/skills`:

```bash
cd "$(dirname "$(readlink -f ~/.claude/skills/label/SKILL.md)")/../../.." && pwd
```

If there is no link, it is the folder that holds this `.claude` folder. Put the path in place of `REPO` in the commands below.

## Steps

1. Draw the label with `--dry-run`. It prints the path of the PNG.

   ```bash
   uv run "REPO/label.py" "Small Talk Coffee Beans" "150g Nov 6/26" --dry-run
   ```

2. Open the PNG with the Read tool. Check every image, including small changes to one you have already seen:
   - the words, numbers and dates match the request
   - nothing is cut off, overlapping or too small to read
   - each blank has room to write in
   - icons are easy to recognise

3. If something is wrong, fix it and look again.

4. Print it without asking. Run the same command without `--dry-run`, and add `--copies N` for more than one. Run it outside the sandbox, because the sandbox blocks Bluetooth.

5. Say what you printed, in one line.

If the printer doesn't respond, ask the user to wake it and close the phone app. Don't keep retrying. If no printer is saved, run `--setup`, also outside the sandbox.

## Ryan's usual format

For coffee, the title is the name plus "Coffee Beans". The second line is the weight, then the date as "Mon D/YY".

"Small Talk - 150g - Nov 6/26 x2" means:

```bash
uv run "REPO/label.py" "Small Talk Coffee Beans" "150g Nov 6/26" --copies 2
```

Use the same date style on other labels. For food, put the name and date in the title, then a blank for the count or the cooking steps:

```bash
uv run "REPO/label.py" "Chicken wings, Dec 19/26" "______ wings" "425 in oven for 20-25 mins" "turn every 5 mins"
```

## Use the CLI or draw from scratch

Use the CLI when the label is text, blanks, a row of emoji, a frame, a picture or a QR code. That covers most requests. `uv run "REPO/label.py" --help` lists the options.

Draw from scratch when the user wants a theme, ASCII art or a layout the CLI can't do. Don't add themes to the CLI.

1. Copy the approach in `REPO/examples/cookies.py`. Write the script in a temporary folder, not in the repo, and change its `sys.path.insert` line to `sys.path.insert(0, "REPO")`. `draw_icon` in `label.py` turns an emoji into black and white art.
2. Make the image 384x240, in pure black and white. Keep the right 32 dots blank if the saved offset is 3, which is also the default. Keep text at least 16 dots high and lines at least 2 dots thick.
3. Check the PNG as in step 2 above.
4. Print it with `uv run "REPO/label.py" --image FILE`. A 384x240 picture prints exactly as drawn.
