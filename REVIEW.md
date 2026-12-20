Checks for the review subagent. Each line says: if the diff touches X, check Y. Apply the lines whose trigger matches the diff.

- If the diff touches where `label.py` saves files, check that it can't overwrite a file the user passed in.
- If the diff touches `.claude/skills/label/SKILL.md`, run its commands one at a time, each in a new shell, from another folder.
