---
name: every-heir
description: Say who owns a piece of family land in one of Every Heir's Georgia court cases on a date, and why, from the repo's own engine. Use when someone asks who holds a tract in this repo's families, what share someone has, or why a share is what it is. Georgia only, not legal advice.
---

# Who owns the land on a date

Every Heir replays each death in a family under the Georgia rule in force that day. Never work a share out yourself. Ask the engine, and report what it prints.

## Steps

1. Find the family. The court families are the files in `families/`, one per court case, named by the case (for example `roach-v-roach.json`). Don't open `families/held-out-answers.json`: it holds the sealed answers of a blind test.
2. Run, from the repo root:

   ```bash
   uv run everyheir holdings --family <family id> --asof <YYYY-MM-DD>
   ```

   The family id is the file name without `.json`.
3. Read what it prints for each death up to that date:
   - **settled**: each heir's share as a fraction, the statute line it rests on (in brackets), and the rule era. Report every share, the rule era, and any line that starts with `assumed:`.
   - **refused**: no share for that death. Report each reason it names, word for word, and don't give a figure for it.
   - The owners at the end are who holds the land on that date.
4. When it can't name the owners, it exits with an error and says why: a refused death stops the answer (it names that death), the date is before the family's earliest record (it names the earliest date to ask for), or the family is unknown (it lists the families). Report that message, and the refusal reasons above it.

## When you answer

- Say it's Georgia only and not legal advice, and that a lawyer confirms who must sign.
- Give each share exactly as printed. Don't round it and don't add shares up yourself.
- When a death is refused, say the record doesn't settle it and why. That's an answer, not a failure.
- Read only. Don't edit `families/`, `rules/` or `data/`.

For Reed v. Norman you can also ask the committed store directly with the read-only `relate` line in [AGENTS.md](../../AGENTS.md).
