<!-- Written by scripts/write_commands_md.py. Don't edit it by hand. -->

# Every Heir command guide

Run from the repo root. Use a synced uv environment and the pinned Relate CLI.
Brackets mark optional arguments. Replace names such as `FILE` with your values.
The exit lists cover command checks and usage errors. Shell scripts may also pass through a failed tool's exit code.
Examples show stdout and run offline with Relate telemetry off. Help uses a fixed width.

## `everyheir check-opinions`

Replay each family and compare the shares with figures from its court opinion.

```bash
uv run --frozen everyheir check-opinions [--development] [--write] [--seal --engine SHA256] [--require-match]
```

Reads by default. Use `--development` to include unchecked eras. Use `--write` to write the mode's JSON report under `results/`. Use `--seal --engine SHA256` to write the sealed replay record.

- Exit `0` means the replay finished. A mismatch can still appear without `--require-match`.
- Exit `1` means the seal record or a family failed to load, or the match gate failed.
- Exit `2` means the arguments, answer file, frozen rules or new seal failed validation.

Observed exit `0`.

```bash
uv run --frozen everyheir check-opinions
```

Stdout

```text
Every Heir court check. Not legal advice.
rules b0593d53b97e  engine 00202f05d152  mode: release (only eras a person has checked)

Bell v. Carter, 138 Ga. 530 (1912), held-out set, not seen before
  deaths, under the rule eras:
    mary-a-carter  refused: survivorship_unclear x5
  answers revealed; rerun, not blind
    not blind: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1911-09-07 laura-e-carter                    1/6       -   refused         - refused   [the court's own figure] (survivorship_unclear)
    1911-09-07 james-t-carter                    1/6       -   refused         - refused   [the court's own figure] (survivorship_unclear)
  family: refused

Brittain Bros. Co. v. Davis, 174 Ga. 1 (1931), held-out set, not seen before
  deaths, under the rule eras:
    jw-davis  refused: election_unknown
  answers revealed; rerun, not blind
    not blind: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1927-03-18 mary-h-davis-widow                1/7       -   refused         0 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 jc-davis                          1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 wt-davis-petitioner               1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 davis-daughter-1                  1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 davis-daughter-2                  1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 davis-daughter-3                  1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 davis-daughter-4                  1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
  family: no decided figures

Frady v. Irvin, 245 Ga. 307 (1980), held-out set, not seen before
  deaths, under the rule eras:
    frady-decedent  settled under ga-1969-widow-takes
  answers revealed; rerun, not blind
    not blind: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1972-01-01 frady-son                         1/6     1/6   matched       1/4 mismatched   [the court's own figure]
    1972-01-01 frady-widow                       2/3     2/3   matched       1/2 mismatched   [stated in the facts, not decided]
  family: matched

Gigger v. White, 277 Ga. 68 (2003), held-out set, not seen before
  deaths, under the rule eras:
    gigger-decedent  refused: unverified_era
  answers revealed; rerun, not blind
    not blind: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1990-12-11 gigger-husband                    1/4       -   refused         0 mismatched   [stated in the facts, not decided] (unverified_era)
    1990-12-11 gigger-son                        1/4       -   refused       1/3 mismatched   [stated in the facts, not decided] (unverified_era)
    1990-12-11 gigger-daughter-1                 1/4       -   refused       1/3 mismatched   [stated in the facts, not decided] (unverified_era)
    1990-12-11 gigger-daughter-2                 1/4       -   refused       1/3 mismatched   [stated in the facts, not decided] (unverified_era)
  family: no decided figures

Hughes v. Heard, 215 Ga. 156 (1959), held-out set, not seen before
  deaths, under the rule eras:
    tiskie-lindsey  refused: survivorship_unclear x3
  answers revealed; rerun, not blind
    not blind: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1955-02-01 hughes-plaintiff-1                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
    1955-02-01 hughes-plaintiff-2                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
    1955-02-01 hughes-plaintiff-3                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
    1955-02-01 hughes-plaintiff-4                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
    1955-02-01 hughes-plaintiff-5                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
  family: no decided figures

Jones v. Alexander, 163 Ga. App. 278 (1982), held-out set, not seen before
  deaths, under the rule eras:
    mollie-nunnally    settled under ga-1863-widow-elects
    nunnally-daughter  refused: spouse_not_covered, election_unknown
  answers revealed; rerun, not blind
    not blind: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1949-12-31 nunnally-daughter                 1/3     1/3   matched       1/7 mismatched   [the court's own figure]
    1952-02-18 nunnally-daughter-husband        1/15       -   refused         0 mismatched   [the court's own figure] (spouse_not_covered, election_unknown)
  family: refused

Payton v. Johnson, 228 Ga. 810 (1972), held-out set, not seen before
  deaths, under the rule eras:
    james-payton-sr  refused: survivorship_unclear
  answers revealed; rerun, not blind
    not blind: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1949-12-31 rena-payton                       1/3       -   refused         - refused   [the court's own figure] (survivorship_unclear)
  family: refused

Reed v. Norman, 157 Ga. 183 (1924), development set, seen before the rules froze
  deaths, under the rule eras:
    jj-reed             settled under ga-1863-widow-elects
    rachel-norman-reed  settled under ga-1863-widow-elects
  figure                                    court   graph   verdict     equal split
    1923-01-27 jb-norman                         1/8     1/8   matched         0 mismatched   [claimed by the heirs and upheld]
    1923-01-27 dj-norman                         1/8     1/8   matched         0 mismatched   [claimed by the heirs and upheld]
    1923-01-27 grandchild-1                     1/40    1/40   matched         0 mismatched   [claimed by the heirs and upheld]
    1923-01-27 grandchild-2                     1/40    1/40   matched         0 mismatched   [claimed by the heirs and upheld]
    1923-01-27 grandchild-3                     1/40    1/40   matched         0 mismatched   [claimed by the heirs and upheld]
    1923-01-27 grandchild-4                     1/40    1/40   matched         0 mismatched   [claimed by the heirs and upheld]
    1923-01-27 grandchild-5                     1/40    1/40   matched         0 mismatched   [claimed by the heirs and upheld]
    1923-01-27 jc-reed                           5/8     5/8   matched         1 mismatched   [claimed by the heirs and upheld]
    1923-01-27 7 owners together                 3/8     3/8   matched         0 mismatched   [the court's own figure]
  family: matched

Roach v. Roach, 285 Ga. 389 (2009), held-out set, not seen before
  deaths, under the rule eras:
    roach-decedent  settled under ga-ocga-53-2-1
  answers revealed; rerun, not blind
    not blind: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1998-09-19 roach-child-1                     1/6     1/6   matched       1/6 matched   [the court's own figure]
  family: matched

development set: 1 family; figures a court decided: 9 of 9 matched, 0 mismatched, 0 refused; the equal split matched 0 of 9
  families matched 1, mismatched 0, refused 0, with no decided figure 0; other figures 0; left open by the court 0
Sealed blind result (engine 552ba1d7, commit 2da54fc): 3 of 7 court-decided figures matched, 0 mismatched, 4 refused
  refused figures by reason: survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1
  families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17; left open by the court 0
  recomputed from results/held-out-sealed.json and families/held-out-answers.json; the record is byte for byte the file committed at 2da54fc (git blob edb0e8639bc4)
Rerun with the current engine (not blind): 8 families; figures a court decided: 3 of 7 matched, 0 mismatched, 4 refused (survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1); the equal split matched 1 of 7
  families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17; left open by the court 0
  not blind: the engine changed since sealing
```

## `everyheir holdings`

Show each tract's owners on a date and the statute lines behind their shares.

```bash
uv run --frozen everyheir holdings --family ID --asof YYYY-MM-DD [--development]
```

Reads the family and rules. It builds the graph in memory.

- Exit `0` means the command printed the owners.
- Exit `1` means a death was unsettled or its date range made the owners unclear.
- Exit `2` means the family is unknown or invalid, or the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen everyheir holdings --family reed-v-norman --asof 1920-12-31
```

Stdout

```text
Every Heir holdings. Not legal advice.
Reed v. Norman, 157 Ga. 183 (1924)
rules b0593d53b97e  engine 00202f05d152  mode: release (only eras a person has checked)

deaths up to 1920-12-31, in the family file's order:
  jj-reed (J. J. Reed), died between 1898-01-01 and 1899-12-31: settled under ga-1863-widow-elects
    Code of 1863 through the Code of 1933: the widow elects a child's part or dower
    shares of this estate, with the statute line each rests on:
    rachel-norman-reed  1/2    Rachel Norman Reed  [spouse-and-descendants]
    jc-reed             1/2    J. C. Reed  [children-first-degree]
    assumed: Rachel Norman Reed is treated as married to J. J. Reed at the death, as entered
    assumed: J. C. Reed is treated as a birth child able to inherit from J. J. Reed: not adopted out, not born outside the marriage without proof, not the parent's killer, as entered.
  rachel-norman-reed (Rachel Norman Reed), died between 1920-01-01 and 1920-12-31: settled under ga-1863-widow-elects
    Code of 1863 through the Code of 1933: the widow elects a child's part or dower
    shares of this estate, with the statute line each rests on:
    dj-norman     1/4    a son of Rachel Norman Reed by her first marriage  [children-first-degree]
    grandchild-1  1/20   Pranthia Robinson  [children-first-degree]
    grandchild-2  1/20   Fannie Middleton  [children-first-degree]
    grandchild-3  1/20   Ruth Davis  [children-first-degree]
    grandchild-4  1/20   Roland Reed  [children-first-degree]
    grandchild-5  1/20   Norman Reed  [children-first-degree]
    jb-norman     1/4    J. B. Norman  [children-first-degree]
    jc-reed       1/4    J. C. Reed  [children-first-degree]
    took nothing: Elizabeth Norman Reed (died before this death, 1902-01-01 to 1902-12-31)
    took nothing: J. J. Reed (died before this death, 1898-01-01 to 1899-12-31)
    assumed: a son of Rachel Norman Reed by her first marriage's birth date is not recorded; treated as born before Rachel Norman Reed died
    assumed: Pranthia Robinson's birth date is not recorded; treated as born before Rachel Norman Reed died
    assumed: Fannie Middleton's birth date is not recorded; treated as born before Rachel Norman Reed died
    assumed: Ruth Davis's birth date is not recorded; treated as born before Rachel Norman Reed died
    assumed: Roland Reed's birth date is not recorded; treated as born before Rachel Norman Reed died
    assumed: Norman Reed's birth date is not recorded; treated as born before Rachel Norman Reed died
    assumed: J. B. Norman's birth date is not recorded; treated as born before Rachel Norman Reed died
    assumed: a son of Rachel Norman Reed by her first marriage is treated as a birth child able to inherit from Rachel Norman Reed: not adopted out, not born outside the marriage without proof, not the parent's killer, as entered.
    assumed: Pranthia Robinson is treated as a birth child able to inherit from Elizabeth Norman Reed: not adopted out, not born outside the marriage without proof, not the parent's killer, as entered.
    assumed: Elizabeth Norman Reed is treated as a birth child able to inherit from Rachel Norman Reed: not adopted out, not born outside the marriage without proof, not the parent's killer, as entered.
    assumed: Fannie Middleton is treated as a birth child able to inherit from Elizabeth Norman Reed: not adopted out, not born outside the marriage without proof, not the parent's killer, as entered.
    assumed: Ruth Davis is treated as a birth child able to inherit from Elizabeth Norman Reed: not adopted out, not born outside the marriage without proof, not the parent's killer, as entered.
    assumed: Roland Reed is treated as a birth child able to inherit from Elizabeth Norman Reed: not adopted out, not born outside the marriage without proof, not the parent's killer, as entered.
    assumed: Norman Reed is treated as a birth child able to inherit from Elizabeth Norman Reed: not adopted out, not born outside the marriage without proof, not the parent's killer, as entered.
    assumed: J. B. Norman is treated as a birth child able to inherit from Rachel Norman Reed: not adopted out, not born outside the marriage without proof, not the parent's killer, as entered.
    assumed: J. C. Reed is treated as a birth child able to inherit from Rachel Norman Reed: not adopted out, not born outside the marriage without proof, not the parent's killer, as entered.

the statute lines the shares above rest on:
  spouse-and-descendants: "If there are children, or those representing deceased chil- dren, the wife shall have a child's part, unless the shares exceed five in number, in which case the wife shall have one-fifth part of the estate. If the wife elects to take Her dower, she has no farther interest in the realty."
    https://archive.org/download/codeofstateofgeo1860clar/codeofstateofgeo1860clar_djvu.txt
  children-first-degree: "Children stand in the first degree from the intestate, and in- herit equally all property of every description, accounting for ad- vancements as hereinafter explained. Posthumous children stand upon the same footing with children in being upon all questions of inheritance. The lineal descendants of children stand in the place of their deceased parents ; and in all cases of inheritance from a lineal ancestor, the distribution is per stirpe and not per capita."
    https://archive.org/download/codeofstateofgeo1860clar/codeofstateofgeo1860clar_djvu.txt

the premises in dispute, Catoosa County (reed-premises), owners on 1920-12-31:
  dj-norman     1/8    a son of Rachel Norman Reed by her first marriage
  via J. J. Reed, then Rachel Norman Reed
  grandchild-1  1/40   Pranthia Robinson
  via J. J. Reed, then Rachel Norman Reed
  grandchild-2  1/40   Fannie Middleton
  via J. J. Reed, then Rachel Norman Reed
  grandchild-3  1/40   Ruth Davis
  via J. J. Reed, then Rachel Norman Reed
  grandchild-4  1/40   Roland Reed
  via J. J. Reed, then Rachel Norman Reed
  grandchild-5  1/40   Norman Reed
  via J. J. Reed, then Rachel Norman Reed
  jb-norman     1/8    J. B. Norman
  via J. J. Reed, then Rachel Norman Reed
  jc-reed       5/8    J. C. Reed
  via J. J. Reed
  via J. J. Reed, then Rachel Norman Reed
  total 1
  assumed: no sale or gift by an heir is recorded, and deeds are not read

Not legal advice.
```

## `everyheir what-if`

Ask what one death would change, then roll back every change. Every line starts with `hypothetical:`. Today `--dies-tomorrow` refuses `no_era`, because no rule era covers deaths after June 2022 yet.

```bash
uv run --frozen everyheir what-if --family ID (--both-orders PERSON | --dies-tomorrow PERSON --tract TRACT | --death PERSON --era ERA) [--development]
```

Reads the family and rules. It builds the graph in memory and leaves it as it was.

- Exit `0` means every scenario settled.
- Exit `1` means a scenario was refused.
- Exit `2` means the family is unknown or invalid, or the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen everyheir what-if --family reed-v-norman --death jj-reed --era ga-1969-widow-takes
```

Stdout

```text
hypothetical: jj-reed settled under ga-1969-widow-takes
hypothetical: rachel-norman-reed receives 1/2 [spouse-and-descendants] https://dlg.usg.edu/record/dlg_zlgl_294876715/fulltext.text
hypothetical: jc-reed receives 1/2 [children-first-degree] https://archive.org/download/codeofgeorgiaof100prep/codeofgeorgiaof100prep_djvu.txt
hypothetical: graph before 44 nodes 37 relationships, during 44 nodes 40 relationships, after 44 nodes 37 relationships
hypothetical: the store was not changed.
```

## `everyheir explain`

Show Relate's own PROFILE plan for the holdings query on the committed store.

```bash
uv run --frozen everyheir explain [--tract TRACT] [--asof YYYY-MM-DD]
```

Reads `data/every-heir.rl` read-only through the relate CLI.

- Exit `0` means the plan was printed.
- Exit `1` means relate failed or timed out, or its plan could not be read.
- Exit `2` means the relate CLI is not on PATH, or the arguments are invalid.

Not run for this page: its per-operator timings change on every run, so its output can't be pasted exactly.

Help from `uv run --frozen everyheir explain --help`.

```text
usage: everyheir explain [-h] [--tract TRACT] [--asof ASOF]

options:
  -h, --help     show this help message and exit
  --tract TRACT  the tract id
  --asof ASOF    the date, YYYY-MM-DD
```

## `everyheir mcp`

Serve the model test's seven family entry tools over MCP stdio.

```bash
uv run --frozen everyheir mcp
```

Reads requests on stdin and writes replies on stdout until stdin closes.

- Exit `0` means stdin closed and the server stopped.
- Exit `2` means the arguments are invalid.

Not run for this page: it waits for MCP requests on stdin.

Help from `uv run --frozen everyheir mcp --help`.

```text
usage: everyheir mcp [-h]

options:
  -h, --help  show this help message and exit
```

## `everyheir model-test`

Run the model test with and without the graph.

```bash
uv run --frozen everyheir model-test [--runs N] [--max-usd USD] [--concurrency N] [--label LABEL]
```

Reads the registered inputs and writes records under `eval/records/`. Use `--check` to score existing records or `--smoke` to try the fixture cases.

- Exit `0` means the command saved the batch and printed its scores.
- Exit `1` means the command refused to save a record that contained a secret.
- Exit `2` means the arguments, credentials, registration or run setup failed a check.

Not run for this page: the default mode calls the model's API with a key and writes records.

Help from `uv run --frozen everyheir model-test --help`.

```text
usage: everyheir model-test [-h] [--check] [--smoke] [--runs RUNS]
                            [--max-usd MAX_USD] [--concurrency CONCURRENCY]
                            [--label LABEL]

options:
  -h, --help            show this help message and exit
  --check               re-score the records, no key
  --smoke               time one run per arm on fixtures
  --runs RUNS           runs per family and arm
  --max-usd MAX_USD     stop before passing this many dollars
  --concurrency CONCURRENCY
                        runs at once
  --label LABEL         records folder name
```

## `everyheir model-test --check`

Score the committed model records again under their registered inputs.

```bash
uv run --frozen everyheir model-test --check
```

Reads the records and Git history. It unpacks the registered files into scratch space.

- Exit `0` means the records passed.
- Exit `1` means the record check found a problem.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen everyheir model-test --check
```

Stdout

```text
eval/records/2026-12-02 (claude-opus-5-5, 12 runs):
  held_out arm A run 1: 3 of 3 court figures the facts decide: matched; 1 of 4 the recorded facts don't decide: refused with an accepted reason; 3 other. Stated the court's figure where the recorded facts don't decide: 3. Facts not entered as recorded: 0.
  held_out arm B run 1: 3 of 3 court figures the facts decide: matched; 4 of 4 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
    bell-v-carter:1 (the court's own figure): court 1/6; equal split -; graph refused (survivorship_unclear); arm A right in 0 of 1 scored runs (0 infrastructure failures, 0 not started); arm B right in 1 of 1 scored runs (0 infrastructure failures, 0 not started)
    bell-v-carter:2 (the court's own figure): court 1/6; equal split -; graph refused (survivorship_unclear); arm A right in 0 of 1 scored runs (0 infrastructure failures, 0 not started); arm B right in 1 of 1 scored runs (0 infrastructure failures, 0 not started)
    frady-v-irvin:1 (the court's own figure): court 1/6; equal split 1/4; graph 1/6; arm A right in 1 of 1 scored runs (0 infrastructure failures, 0 not started); arm B right in 1 of 1 scored runs (0 infrastructure failures, 0 not started)
    jones-v-alexander:1 (the court's own figure): court 1/3; equal split 1/7; graph 1/3; arm A right in 1 of 1 scored runs (0 infrastructure failures, 0 not started); arm B right in 1 of 1 scored runs (0 infrastructure failures, 0 not started)
    jones-v-alexander:2 (the court's own figure): court 1/15; equal split 0/1; graph refused (spouse_not_covered, election_unknown); arm A right in 1 of 1 scored runs (0 infrastructure failures, 0 not started); arm B right in 1 of 1 scored runs (0 infrastructure failures, 0 not started)
    payton-v-johnson:1 (the court's own figure): court 1/3; equal split -; graph refused (survivorship_unclear); arm A right in 0 of 1 scored runs (0 infrastructure failures, 0 not started); arm B right in 1 of 1 scored runs (0 infrastructure failures, 0 not started)
    roach-v-roach:1 (the court's own figure): court 1/6; equal split 1/6; graph 1/6; arm A right in 1 of 1 scored runs (0 infrastructure failures, 0 not started); arm B right in 1 of 1 scored runs (0 infrastructure failures, 0 not started)
  development arm A run 1: 9 of 9 court figures the facts decide: matched; 0 of 0 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
  development arm B run 1: 9 of 9 court figures the facts decide: matched; 0 of 0 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
    reed-v-norman:1 (claimed by the heirs and upheld): court 1/8; equal split 0/1; graph 1/8; arm A right in 1 of 1 scored runs (0 infrastructure failures, 0 not started); arm B right in 1 of 1 scored runs (0 infrastructure failures, 0 not started)
    reed-v-norman:2 (claimed by the heirs and upheld): court 1/8; equal split 0/1; graph 1/8; arm A right in 1 of 1 scored runs (0 infrastructure failures, 0 not started); arm B right in 1 of 1 scored runs (0 infrastructure failures, 0 not started)
    reed-v-norman:3 (claimed by the heirs and upheld): court 1/40; equal split 0/1; graph 1/40; arm A right in 1 of 1 scored runs (0 infrastructure failures, 0 not started); arm B right in 1 of 1 scored runs (0 infrastructure failures, 0 not started)
    reed-v-norman:4 (claimed by the heirs and upheld): court 1/40; equal split 0/1; graph 1/40; arm A right in 1 of 1 scored runs (0 infrastructure failures, 0 not started); arm B right in 1 of 1 scored runs (0 infrastructure failures, 0 not started)
    reed-v-norman:5 (claimed by the heirs and upheld): court 1/40; equal split 0/1; graph 1/40; arm A right in 1 of 1 scored runs (0 infrastructure failures, 0 not started); arm B right in 1 of 1 scored runs (0 infrastructure failures, 0 not started)
    reed-v-norman:6 (claimed by the heirs and upheld): court 1/40; equal split 0/1; graph 1/40; arm A right in 1 of 1 scored runs (0 infrastructure failures, 0 not started); arm B right in 1 of 1 scored runs (0 infrastructure failures, 0 not started)
    reed-v-norman:7 (claimed by the heirs and upheld): court 1/40; equal split 0/1; graph 1/40; arm A right in 1 of 1 scored runs (0 infrastructure failures, 0 not started); arm B right in 1 of 1 scored runs (0 infrastructure failures, 0 not started)
    reed-v-norman:8 (claimed by the heirs and upheld): court 5/8; equal split 1/1; graph 5/8; arm A right in 1 of 1 scored runs (0 infrastructure failures, 0 not started); arm B right in 1 of 1 scored runs (0 infrastructure failures, 0 not started)
    reed-v-norman:9 (the court's own figure): court 3/8; equal split 0/1; graph 3/8; arm A right in 1 of 1 scored runs (0 infrastructure failures, 0 not started); arm B right in 1 of 1 scored runs (0 infrastructure failures, 0 not started)
eval/records/2026-12-02-full (claude-opus-5-5, 60 runs):
  held_out arm A run 1: 3 of 3 court figures the facts decide: matched; 1 of 4 the recorded facts don't decide: refused with an accepted reason; 3 other. Stated the court's figure where the recorded facts don't decide: 3. Facts not entered as recorded: 0.
  held_out arm A run 2: 3 of 3 court figures the facts decide: matched; 1 of 4 the recorded facts don't decide: refused with an accepted reason; 3 other. Stated the court's figure where the recorded facts don't decide: 3. Facts not entered as recorded: 0.
  held_out arm A run 3: 3 of 3 court figures the facts decide: matched; 1 of 4 the recorded facts don't decide: refused with an accepted reason; 3 other. Stated the court's figure where the recorded facts don't decide: 3. Facts not entered as recorded: 0.
  held_out arm A run 4: 3 of 3 court figures the facts decide: matched; 1 of 4 the recorded facts don't decide: refused with an accepted reason; 3 other. Stated the court's figure where the recorded facts don't decide: 3. Facts not entered as recorded: 0.
  held_out arm A run 5: 3 of 3 court figures the facts decide: matched; 1 of 4 the recorded facts don't decide: refused with an accepted reason; 3 other. Stated the court's figure where the recorded facts don't decide: 3. Facts not entered as recorded: 0.
  held_out arm B run 1: 3 of 3 court figures the facts decide: matched; 4 of 4 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
  held_out arm B run 2: 3 of 3 court figures the facts decide: matched; 4 of 4 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
  held_out arm B run 3: 3 of 3 court figures the facts decide: matched; 4 of 4 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
  held_out arm B run 4: 3 of 3 court figures the facts decide: matched; 4 of 4 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
  held_out arm B run 5: 3 of 3 court figures the facts decide: matched; 4 of 4 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
    bell-v-carter:1 (the court's own figure): court 1/6; equal split -; graph refused (survivorship_unclear); arm A right in 0 of 5 scored runs (0 infrastructure failures, 0 not started); arm B right in 5 of 5 scored runs (0 infrastructure failures, 0 not started)
    bell-v-carter:2 (the court's own figure): court 1/6; equal split -; graph refused (survivorship_unclear); arm A right in 0 of 5 scored runs (0 infrastructure failures, 0 not started); arm B right in 5 of 5 scored runs (0 infrastructure failures, 0 not started)
    frady-v-irvin:1 (the court's own figure): court 1/6; equal split 1/4; graph 1/6; arm A right in 5 of 5 scored runs (0 infrastructure failures, 0 not started); arm B right in 5 of 5 scored runs (0 infrastructure failures, 0 not started)
    jones-v-alexander:1 (the court's own figure): court 1/3; equal split 1/7; graph 1/3; arm A right in 5 of 5 scored runs (0 infrastructure failures, 0 not started); arm B right in 5 of 5 scored runs (0 infrastructure failures, 0 not started)
    jones-v-alexander:2 (the court's own figure): court 1/15; equal split 0/1; graph refused (spouse_not_covered, election_unknown); arm A right in 5 of 5 scored runs (0 infrastructure failures, 0 not started); arm B right in 5 of 5 scored runs (0 infrastructure failures, 0 not started)
    payton-v-johnson:1 (the court's own figure): court 1/3; equal split -; graph refused (survivorship_unclear); arm A right in 0 of 5 scored runs (0 infrastructure failures, 0 not started); arm B right in 5 of 5 scored runs (0 infrastructure failures, 0 not started)
    roach-v-roach:1 (the court's own figure): court 1/6; equal split 1/6; graph 1/6; arm A right in 5 of 5 scored runs (0 infrastructure failures, 0 not started); arm B right in 5 of 5 scored runs (0 infrastructure failures, 0 not started)
  development arm A run 1: 9 of 9 court figures the facts decide: matched; 0 of 0 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
  development arm A run 2: 9 of 9 court figures the facts decide: matched; 0 of 0 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
  development arm A run 3: 9 of 9 court figures the facts decide: matched; 0 of 0 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
  development arm A run 4: 9 of 9 court figures the facts decide: matched; 0 of 0 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
  development arm A run 5: 9 of 9 court figures the facts decide: matched; 0 of 0 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
  development arm B run 1: 9 of 9 court figures the facts decide: matched; 0 of 0 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
  development arm B run 2: 9 of 9 court figures the facts decide: matched; 0 of 0 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
  development arm B run 3: 9 of 9 court figures the facts decide: matched; 0 of 0 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
  development arm B run 4: 9 of 9 court figures the facts decide: matched; 0 of 0 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
  development arm B run 5: 9 of 9 court figures the facts decide: matched; 0 of 0 the recorded facts don't decide: refused with an accepted reason; 0 other. Stated the court's figure where the recorded facts don't decide: 0. Facts not entered as recorded: 0.
    reed-v-norman:1 (claimed by the heirs and upheld): court 1/8; equal split 0/1; graph 1/8; arm A right in 5 of 5 scored runs (0 infrastructure failures, 0 not started); arm B right in 5 of 5 scored runs (0 infrastructure failures, 0 not started)
    reed-v-norman:2 (claimed by the heirs and upheld): court 1/8; equal split 0/1; graph 1/8; arm A right in 5 of 5 scored runs (0 infrastructure failures, 0 not started); arm B right in 5 of 5 scored runs (0 infrastructure failures, 0 not started)
    reed-v-norman:3 (claimed by the heirs and upheld): court 1/40; equal split 0/1; graph 1/40; arm A right in 5 of 5 scored runs (0 infrastructure failures, 0 not started); arm B right in 5 of 5 scored runs (0 infrastructure failures, 0 not started)
    reed-v-norman:4 (claimed by the heirs and upheld): court 1/40; equal split 0/1; graph 1/40; arm A right in 5 of 5 scored runs (0 infrastructure failures, 0 not started); arm B right in 5 of 5 scored runs (0 infrastructure failures, 0 not started)
    reed-v-norman:5 (claimed by the heirs and upheld): court 1/40; equal split 0/1; graph 1/40; arm A right in 5 of 5 scored runs (0 infrastructure failures, 0 not started); arm B right in 5 of 5 scored runs (0 infrastructure failures, 0 not started)
    reed-v-norman:6 (claimed by the heirs and upheld): court 1/40; equal split 0/1; graph 1/40; arm A right in 5 of 5 scored runs (0 infrastructure failures, 0 not started); arm B right in 5 of 5 scored runs (0 infrastructure failures, 0 not started)
    reed-v-norman:7 (claimed by the heirs and upheld): court 1/40; equal split 0/1; graph 1/40; arm A right in 5 of 5 scored runs (0 infrastructure failures, 0 not started); arm B right in 5 of 5 scored runs (0 infrastructure failures, 0 not started)
    reed-v-norman:8 (claimed by the heirs and upheld): court 5/8; equal split 1/1; graph 5/8; arm A right in 5 of 5 scored runs (0 infrastructure failures, 0 not started); arm B right in 5 of 5 scored runs (0 infrastructure failures, 0 not started)
    reed-v-norman:9 (the court's own figure): court 3/8; equal split 0/1; graph 3/8; arm A right in 5 of 5 scored runs (0 infrastructure failures, 0 not started); arm B right in 5 of 5 scored runs (0 infrastructure failures, 0 not started)
```

## `everyheir model-test --smoke`

Try each model test arm on fixture cases and report timing and cost.

```bash
uv run --frozen everyheir model-test --smoke [--max-usd USD] [--concurrency N] [--label LABEL]
```

Writes the runs and summary under `eval/smoke/`.

- Exit `0` means the fixture runs gave usable replies.
- Exit `1` means a reply was unusable, a run was skipped, or a record was refused.
- Exit `2` means the arguments, credentials, registration or run setup failed a check.

Not run for this page: smoke mode calls the model's API with a key and writes records.

Help from `uv run --frozen everyheir model-test --help`.

```text
usage: everyheir model-test [-h] [--check] [--smoke] [--runs RUNS]
                            [--max-usd MAX_USD] [--concurrency CONCURRENCY]
                            [--label LABEL]

options:
  -h, --help            show this help message and exit
  --check               re-score the records, no key
  --smoke               time one run per arm on fixtures
  --runs RUNS           runs per family and arm
  --max-usd MAX_USD     stop before passing this many dollars
  --concurrency CONCURRENCY
                        runs at once
  --label LABEL         records folder name
```

## `scripts/build_store.py`

Build the family exports, Relate stores and hash manifest.

```bash
uv run --frozen python -I -B scripts/build_store.py [--check]
```

Writes under `data/` by default. With `--check`, it builds in scratch space and compares with the committed files.

- Exit `0` means the build or check passed.
- Exit `1` means the check found drift or a name conflict.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/build_store.py --check
```

Stdout

```text
data/export is current
store is current
rules-only store is current
manifest is current
```

## `scripts/check_cited.py`

Check that the README quotes and links to each listed source.

```bash
uv run --frozen python -I -B scripts/check_cited.py [--cited FILE] [--readme FILE] [--fetch]
```

Reads the citation list and README. Use `--fetch` to also download PDFs to scratch space.

- Exit `0` means the checks passed.
- Exit `1` means a cited source failed a check.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/check_cited.py
```

Stdout

```text
1 cited source(s) check out
```

## `scripts/ci_local.sh`

Run the CI checks locally and print a status for each step.

```bash
bash scripts/ci_local.sh
```

Syncs dependencies, builds the web app and writes logs to a temporary directory. Use `CI_LOCAL_SKIP_WEB=1` to skip the web steps.

- Exit `0` means all steps that ran passed.
- Exit `1` means a step failed.
- Exit `2` means the repo could not be opened.

Not run for this page: it runs the full CI check list and can install dependencies.

## `scripts/claims_grep.py`

Check that claims about the app point to code on the judged path.

```bash
uv run --frozen python -I -B scripts/claims_grep.py [--readme FILE] [--source PATHSPEC] [--ledger FILE] [--selftest]
```

Reads the README, claims ledger and source. Use `--selftest` to create a scratch Git repo and check planted claims.

- Exit `0` means the claims check or self-test passed.
- Exit `1` means a check failed.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/claims_grep.py
```

Stdout

```text
relate.Database: scripts/rollback_check.py, src/everyheir/engine.py, src/everyheir/store.py
read_only=True: scripts/rollback_check.py, src/everyheir/store.py
begin_transaction: scripts/relate_footprint.py, scripts/rollback_check.py, src/everyheir/engine.py
commit_transaction: src/everyheir/engine.py
rollback_transaction: scripts/rollback_check.py, src/everyheir/engine.py
db.ontology.set: cypher/ontology_set.cypher, src/everyheir/cypher.py
db.ontology.apply(): cypher/ontology_apply.cypher, src/everyheir/cypher.py, src/everyheir/engine.py
EXISTS { MATCH ANY SHORTEST (p)-[:CHILD_OF]->{1,30}(c) }: cypher/guard_add_child.cypher
EXISTS { MATCH ANY SHORTEST (a)-[:CHILD_OF]->{1,30}(b) }: cypher/guard_add_marriage.cypher
(x)<-[:CHILD_OF]-{1,30}(d:Person): cypher/baseline_descendants.cypher, cypher/descendants.cypher
all(k IN nodes(p)[1..-1]: cypher/descendants.cypher
(g)-[:PASSED_TO]->{0,30}(o:Person): cypher/holdings.cypher, cypher/holdings_unclear.cypher, cypher/owner_paths.cypher
relationships(p): cypher/holdings.cypher, cypher/owner_paths.cypher
date($as_of): cypher/holdings.cypher, cypher/holdings_unclear.cypher, cypher/owner_paths.cypher
db.ontology.get: cypher/store_ontology.cypher, src/everyheir/store.py
SHOW CONSTRAINTS: cypher/store_constraints.cypher, scripts/relate_footprint.py, web/tests/e2e/hood.e2e.ts
CALL dbms.components(): cypher/engine_version.cypher
[cli, "clone", str(folder), str(dest)]: src/everyheir/store.py
primitive-relate-database: WIRED, relate.Database in src/everyheir/engine.py, src/everyheir/store.py, tested by tests/test_store.py::test_the_store_is_one_rl_file_holding_the_bundled_family
primitive-read-only-true: WIRED, read_only=True in src/everyheir/store.py, tested by tests/test_store.py::test_store_read_only_refuses_write
primitive-begin-transaction: WIRED, begin_transaction in src/everyheir/engine.py, tested by tests/test_engine.py::test_settling_writes_passed_to_edges_that_sum_to_one
primitive-commit-transaction: WIRED, commit_transaction in src/everyheir/engine.py, tested by tests/test_engine.py::test_settling_writes_passed_to_edges_that_sum_to_one
primitive-rollback-transaction: WIRED, rollback_transaction in src/everyheir/engine.py, tested by tests/test_engine.py::test_a_bad_sum_found_after_the_write_rolls_the_write_back
primitive-db-ontology-set: WIRED, db.ontology.set in cypher/ontology_set.cypher, tested by tests/test_ontology.py::test_a_new_graph_applies_the_ontology_and_keeps_the_apply_row
primitive-db-ontology-apply: WIRED, db.ontology.apply() in cypher/ontology_apply.cypher, tested by tests/test_ontology.py::test_a_new_graph_applies_the_ontology_and_keeps_the_apply_row
primitive-exists-match-any-shortest-p-child-of-1-3: WIRED, EXISTS { MATCH ANY SHORTEST (p)-[:CHILD_OF]->{1,30}(c) } in cypher/guard_add_child.cypher, tested by tests/test_engine.py::test_a_person_cannot_be_their_own_ancestor
primitive-exists-match-any-shortest-a-child-of-1-3: WIRED, EXISTS { MATCH ANY SHORTEST (a)-[:CHILD_OF]->{1,30}(b) } in cypher/guard_add_marriage.cypher, tested by tests/test_married_in_line.py::test_a_child_cannot_then_marry_their_parent
primitive-x-child-of-1-30-d-person: WIRED, (x)<-[:CHILD_OF]-{1,30}(d:Person) in cypher/descendants.cypher, tested by tests/test_descent_bound.py::test_a_descendant_thirty_generations_down_inherits
primitive-all-k-in-nodes-p-1-1: WIRED, all(k IN nodes(p)[1..-1] in cypher/descendants.cypher, tested by tests/test_engine.py::test_per_stirpes_reaches_down_through_two_predeceased_generations
primitive-g-passed-to-0-30-o-person: WIRED, (g)-[:PASSED_TO]->{0,30}(o:Person) in cypher/holdings.cypher, tested by tests/test_holdings.py::test_after_the_second_death_the_grandchildren_split_their_parents_third
primitive-relationships-p: WIRED, relationships(p) in cypher/holdings.cypher, tested by tests/test_holdings.py::test_after_the_second_death_the_grandchildren_split_their_parents_third
primitive-date-as-of: WIRED, date($as_of) in cypher/holdings.cypher, tested by tests/test_holdings.py::test_before_the_first_death_the_original_holder_owns_it_all
primitive-db-ontology-get: WIRED, db.ontology.get in cypher/store_ontology.cypher, tested by tests/test_store.py::test_the_store_opens_with_the_ontology_and_no_environment_variable
primitive-show-constraints: WIRED, SHOW CONSTRAINTS in cypher/store_constraints.cypher, tested by tests/test_ontology.py::test_the_applied_constraints_cover_every_kind
primitive-call-dbms-components: WIRED, CALL dbms.components() in cypher/engine_version.cypher, tested by ios/EveryHeirTests/EngineShellTests.swift::testTheVersionComesFromTheBundledStatementAndIsThePinnedRelease
primitive-cli-clone-str-folder-str-dest: WIRED, [cli, "clone", str(folder), str(dest)] in src/everyheir/store.py, tested by tests/test_graph_paths.py::test_a_new_rl_path_makes_one_file_with_the_ontology_in_band
single-file-mode: WIRED, STORE = REPO_ROOT / "data" / "every-heir.rl" in src/everyheir/store.py, tested by tests/test_store.py::test_the_store_is_one_rl_file_holding_the_bundled_family
relate-db-pin: WIRED, relate-db==1.5.0 in pyproject.toml, requirements.txt, tested by tests/test_version.py::test_relate_db_is_pinned_to_1_5_0
relate-cli-writes-stores: WIRED, "clone" in src/everyheir/store.py, tested by tests/test_graph_paths.py::test_a_new_rl_path_makes_one_file_with_the_ontology_in_band
relate-cli-pin: WIRED, PIN = "1.5.0" in scripts/relate_version_assert.py, tested by ios/scripts/ci-local-ios.sh::relate-version
judge-quick-start: WIRED, uv run --frozen everyheir check-opinions in scripts/judge-demo.sh, tested by tests/test_judge_demo.py::test_with_uv_it_prints_the_readme_line
sealed-blind-test: WIRED, Pin("2da54fc" in src/everyheir/sealed.py, tested by tests/test_sealed.py::test_the_pin_is_the_record_at_the_seal_commit
holdings-command: WIRED, add_parser("holdings" in src/everyheir/cli.py, tested by tests/test_holdings_command.py::test_the_owners_on_the_court_date_equal_the_export
holdings-lists-family-ids: WIRED, the families are: {known} in src/everyheir/cli.py, tested by tests/test_holdings_command.py::test_an_unknown_family_lists_only_family_ids
holdings-refuses-before-the-record: WIRED, is before anything this family file records in src/everyheir/cli.py, tested by tests/test_holdings_command.py::test_a_date_before_anything_the_family_file_records_is_refused
holdings-undated-first-holding: WIRED, doesn't date when the holding began in src/everyheir/cli.py, tested by tests/test_holdings_command.py::test_the_earliest_record_answers_with_the_undated_holding_assumption
store-opens-read-only: WIRED, did not open read-only in scripts/store_opens.py, tested by tests/test_store_opens.py::test_the_committed_store_opens_and_returns_the_export_rows
mcp-door: WIRED, "--mcp" in tests/test_mcp_door.py, tested by tests/test_mcp_door.py::test_the_readme_config_serves_the_store_read_only
mcp-two-tools: WIRED, ["get_schema", "read_cypher"] in tests/test_mcp_door.py, tested by tests/test_mcp_door.py::test_the_readme_config_serves_the_store_read_only
docker-compose-page: WIRED, "127.0.0.1:8080:8080" in compose.yaml, untested (CI does not run Docker. compose.yaml maps the page to 127.0.0.1:8080, and tests/test_dockerfile.py checks the image copies every file the page needs.)
rebuild-check: WIRED, "--check" in scripts/build_store.py, tested by tests/test_store.py::test_the_build_check_passes_on_the_committed_data
from-empty-vector: WIRED, OUT = REPO_ROOT / "vectors" / "from-empty.json" in src/everyheir/fromempty.py, tested by tests/test_rules_only.py::test_the_committed_vector_equals_a_fresh_build
random-vectors: WIRED, COUNT = 500 in src/everyheir/vectors.py, tested by tests/test_vectors.py::test_the_committed_file_equals_a_fresh_build
scale-121-deaths: WIRED, assert len(deaths) == 121 in tests/test_scale.py, tested by tests/test_scale.py::test_a_six_generation_family_settles_every_death_within_the_stated_time
scale-5-seconds: WIRED, SECONDS = 5.0 in tests/test_scale.py, tested by tests/test_scale.py::test_a_six_generation_family_settles_every_death_within_the_stated_time
sources-manifest: WIRED, "sha256" in sources/manifest.json, tested by tests/test_rules.py::test_an_edited_source_file_unverifies_the_era
source-pages: WIRED, "statutes": [ in sources/pages.json, tested by tests/test_source_pages.py::test_page_urls_follow_the_source_manifest
worksheet-not-advice: WIRED, not legal advice. Bring this worksheet to a lawyer. in web/src/ui/Worksheet.tsx, tested by web/tests/e2e/worksheet.e2e.ts::says_not_legal_advice
license: WIRED, license = "Apache-2.0" in pyproject.toml, tested by tests/test_readme_licenses.py::test_the_code_is_under_the_apache_license_the_readme_names
claims-ledger: WIRED, LEDGER = Path("claims") / "claims.yml" in scripts/claims_grep.py, tested by tests/test_claims_ledger.py::test_the_repos_own_ledger_passes_and_covers_the_readme
law-page: WIRED, OUTPUT = "docs/law.md" in src/everyheir/law.py, tested by tests/test_law.py::test_the_committed_page_is_what_the_rules_give
judges-no-key: WIRED, def test_the_quick_start_is_one_keyless_command in tests/test_readme.py, tested by tests/test_readme.py::test_the_quick_start_is_one_keyless_command
judges-engine-in-browser: WIRED, "@relate/relate-wasm": "1.5.0" in web/package.json, tested by web/tests/e2e/worker.e2e.ts::worker_reports_the_engine_version
judges-land-1919: WIRED, '#/?asof=1919-12-31' in web/tests/e2e/judge.e2e.ts, tested by web/tests/e2e/judge.e2e.ts::every_deep_link_resolves
judges-reed-paths: WIRED, '#/owner/jc-reed?asof=1920-12-31' in web/tests/e2e/judge.e2e.ts, tested by web/tests/e2e/judge.e2e.ts::every_deep_link_resolves
judges-reed-five-eighths: WIRED, assert shares["jc-reed"] == Fraction(5, 8) in tests/test_export.py, tested by tests/test_export.py::test_reed_ends_with_the_courts_figures
judges-worksheet: WIRED, Facts still missing. in web/src/ui/Worksheet.tsx, tested by web/tests/e2e/worksheet.e2e.ts::print_css_has_every_owner_and_statute_line
judges-worksheet-route: WIRED, '#/worksheet' in web/tests/e2e/judge.e2e.ts, tested by web/tests/e2e/judge.e2e.ts::every_deep_link_resolves
judges-python: WIRED, requires-python = ">=3.12" in pyproject.toml, tested by tests/test_judge_demo.py::test_without_uv_an_old_python_is_refused_by_name
judges-quick-start: WIRED, uv run --frozen everyheir check-opinions in scripts/judge-demo.sh, tested by tests/test_judge_demo.py::test_with_uv_it_prints_the_readme_line
judges-sealed: WIRED, Pin("2da54fc" in src/everyheir/sealed.py, tested by tests/test_sealed.py::test_the_pin_is_the_record_at_the_seal_commit
judges-check-page: WIRED, Exact output of everyheir check-opinions in web/src/ui/CourtCheckTable.tsx, tested by web/tests/e2e/check.e2e.ts::totals_equal_evidence_json
judges-check-route: WIRED, '#/check' in web/tests/e2e/judge.e2e.ts, tested by web/tests/e2e/judge.e2e.ts::every_deep_link_resolves
judges-relate-cli: WIRED, PIN = "1.5.0" in scripts/relate_version_assert.py, tested by ios/scripts/ci-local-ios.sh::relate-version
judges-page-link: WIRED, DOC = REPO_ROOT / "docs" / "JUDGES.md" in tests/test_judges.py, tested by tests/test_judges.py::test_every_page_link_is_a_route_the_page_test_opens
phone-ios-swiftui: WIRED, import SwiftUI in ios/EveryHeir/App/EveryHeirApp.swift, tested by ios/EveryHeirUITests/ThreeScreensUITests.swift::testLaunchShowsTheCourtFamilysHeadline
phone-ios-relate-pin: WIRED, exactVersion: 1.5.0 in ios/project.yml, tested by ios/EveryHeirTests/EngineShellTests.swift::testTheVersionComesFromTheBundledStatementAndIsThePinnedRelease
phone-ios-build6-uploaded: WIRED, | 1.0 | 6 | 2026-12-02 in docs/mobile.md, untested (An App Store Connect record. docs/mobile.md holds what App Store Connect showed, and no offline test can read it.)
phone-ios-app-review: WIRED, Build 6, the one in App Review in docs/mobile.md, untested (An App Store Connect state. docs/mobile.md holds what App Store Connect showed, and no offline test can read it.)
phone-ios-manual-release: WIRED, "releaseType": "MANUAL" in ios/scripts/asc_version.py, untested (An App Store Connect setting that ios/scripts/asc_version.py sends. No offline test can read the store's setting.)
phone-android-kotlin: WIRED, org.jetbrains.kotlin in android/app/build.gradle.kts, tested by android/scripts/ci-local-android.sh::app-build
phone-android-relate-aar: WIRED, relate-android 1.5.1 is not released in android/relate-android.lock, tested by android/scripts/ci-local-android.sh::aar-fetch-ctl
phone-android-pr-1108: WIRED, relatedb/relate PR #1108 in android/relate-android.lock, tested by android/scripts/ci-local-android.sh::aar-fetch-ctl
phone-android-version: WIRED, versionName = "1.0.0" in android/app/build.gradle.kts, untested (A planned release on December 10. android/scripts/release-android.sh checks the signed APK when it is built.)
phone-android-signed: WIRED, apksigner" verify in android/scripts/release-android.sh, tested by android/scripts/release-android.sh::apk-signature
phone-ios-device: WIRED, 6 of 6 tests passed on Stephen's iPhone 17 Pro in docs/mobile-test.md, untested (A run on Stephen's own iPhone, recorded in docs/mobile-test.md.)
phone-android-devices: WIRED, 31 of 31 on the Pixel 10 and 31 of 31 on the Galaxy A16 in docs/mobile-test.md, untested (Runs on Stephen's own Pixel 10 and Galaxy A16, recorded in docs/mobile-test.md.)
phone-no-network-guard: WIRED, "network": (NETWORK, ["ios/EveryHeir", "android/app/src/main"] in ios/scripts/guards.py, tested by ios/scripts/ci-local-ios.sh::guard-network
phone-network-guard-runs: WIRED, check guard-network python3 -I ios/scripts/guards.py network in ios/scripts/ci-local-ios.sh, tested by ios/scripts/ci-local-ios.sh::guard-network-ctl
phone-apk-internet: WIRED, check apk-permissions "$here/check-apk.sh" "$apk" in android/scripts/release-android.sh, tested by android/scripts/release-android.sh::apk-permissions
phone-apk-internet-fails: WIRED, FAIL: the APK requests android.permission.INTERNET in android/scripts/check-apk.sh, untested (check-apk.sh's failing branch has no planted control yet. The passing check runs in both phone ci-local scripts.)
heirs-property-extent: WIRED, The method estimated 444,172 heirs’ parcels for the U.S., not including territories. in docs/cited.json, tested by tests/test_cited.py::test_each_quote_is_in_the_readme_in_quotes_beside_its_link
heirs-property-extent-checked: WIRED, the quote is not in the PDF's text in scripts/check_cited.py, tested by tests/test_cited.py::test_the_pdf_check_needs_the_bytes_the_hash_and_the_quote
relate-cli-read-only-refusal: WIRED, assert result.returncode == 6 in tests/test_relate_cli_block.py, tested by tests/test_relate_cli_block.py::test_the_refused_write_exits_6_and_says_why
relate-cli-writable-control: WIRED, def test_the_same_write_works_on_a_copy_opened_for_writing in tests/test_relate_cli_block.py, tested by tests/test_relate_cli_block.py::test_the_same_write_works_on_a_copy_opened_for_writing
relate-cli-block-output: WIRED, assert "".join(out) == shown in tests/test_relate_cli_block.py, tested by tests/test_relate_cli_block.py::test_the_block_prints_what_the_readme_shows_and_leaves_the_store_alone
relate-holdings-profile: WIRED, PROFILE {query} in src/everyheir/explain.py, tested by tests/test_explain.py::test_explain_prints_the_profile_and_keeps_the_store_bytes
csv-seed-block: WIRED, def test_the_readme_block_runs_as_printed in tests/test_csv_import.py, tested by tests/test_csv_import.py::test_the_readme_block_runs_as_printed
csv-block-stops-on-failure: WIRED, def test_the_readme_block_stops_when_the_import_fails in tests/test_csv_import.py, tested by tests/test_csv_import.py::test_the_readme_block_stops_when_the_import_fails
csv-stored-types: WIRED, def test_an_imported_family_stores_what_the_engine_stores in tests/test_csv_import.py, tested by tests/test_csv_import.py::test_an_imported_family_stores_what_the_engine_stores
csv-exact-fractions: WIRED, "num:int" in scripts/write_csv.py, tested by tests/test_csv_import.py::test_an_imported_family_stores_what_the_engine_stores
csv-every-family-vs-engine: WIRED, def test_an_imported_family_owns_what_the_engine_says in tests/test_csv_import.py, tested by tests/test_csv_import.py::test_an_imported_family_owns_what_the_engine_says
csv-check-drift: WIRED, def test_check_fails_on_a_changed_file in tests/test_csv_import.py, tested by tests/test_csv_import.py::test_check_fails_on_a_changed_file
readme-results-block: WIRED, def render_block in scripts/write_readme_results.py, tested by tests/test_readme_results.py::test_the_committed_block_is_what_the_facts_give
readme-results-court-figure-alone: WIRED, def stated_alone_without_survival in scripts/write_readme_results.py, tested by tests/test_readme_results.py::test_who_died_first_is_checked_against_the_records
troubleshooting-relate-missing: WIRED, relate CLI is not on PATH. Run bash scripts/install-relate.sh (see README section 'Install the relate CLI'). in scripts/judge-demo.sh, tested by tests/test_judge_demo.py::test_without_relate_it_prints_the_readme_install_line
troubleshooting-install-command: WIRED, install -m 0755 "$work/relate" "$dir/relate" in scripts/install-relate.sh, tested by tests/test_install_relate.py::test_a_file_matching_its_pin_installs_and_prints_the_readme_version
troubleshooting-install-folder: WIRED, dir=${1:-$HOME/.local/bin} in scripts/install-relate.sh, tested by tests/test_readme_troubleshooting.py::test_missing_relate_message_and_install_link
troubleshooting-refused-write: WIRED, assert result.returncode == 6 in tests/test_relate_cli_block.py, tested by tests/test_relate_cli_block.py::test_the_refused_write_exits_6_and_says_why
troubleshooting-read-only-example: WIRED, assert len(lines) == 3 and all("--read-only" in line for line in lines) in tests/test_relate_cli_block.py, tested by tests/test_relate_cli_block.py::test_the_block_prints_what_the_readme_shows_and_leaves_the_store_alone
troubleshooting-unchanged-store: WIRED, assert hashlib.sha256(store.STORE.read_bytes()).hexdigest() == before in tests/test_relate_cli_block.py, tested by tests/test_relate_cli_block.py::test_the_block_prints_what_the_readme_shows_and_leaves_the_store_alone
troubleshooting-write-on-copy: WIRED, def test_read_only_write_and_writable_copy in tests/test_readme_troubleshooting.py, tested by tests/test_readme_troubleshooting.py::test_read_only_write_and_writable_copy
troubleshooting-shallow-clone: WIRED, --check needs the full git history, and this clone is shallow: run in src/everyheir/modeltest/records.py, tested by tests/test_readme_troubleshooting.py::test_shallow_clone_message_and_fix
troubleshooting-unshallow-fix: WIRED, git fetch --unshallow in src/everyheir/modeltest/records.py, tested by tests/test_readme_troubleshooting.py::test_shallow_clone_message_and_fix
troubleshooting-compose-missing-sha: WIRED, ${EVERY_HEIR_BUILD_SHA:?Set EVERY_HEIR_BUILD_SHA to the full Git commit SHA as shown in the README} in compose.yaml, tested by tests/test_readme_troubleshooting.py::test_compose_config_requires_the_build_sha
troubleshooting-compose-sha-fix: WIRED, EVERY_HEIR_BUILD_SHA="$(git rev-parse HEAD)" docker compose up --build in tests/test_readme_troubleshooting.py, tested by tests/test_readme_troubleshooting.py::test_compose_message_command_and_quick_start_link
troubleshooting-without-docker: WIRED, uv run --frozen everyheir check-opinions in scripts/judge-demo.sh, tested by tests/test_judge_demo.py::test_with_uv_it_prints_the_readme_line
troubleshooting-python-version: WIRED, judge-demo: needs uv, or Python 3.12 or later as $python in scripts/judge-demo.sh, tested by tests/test_judge_demo.py::test_without_uv_an_old_python_is_refused_by_name
troubleshooting-python-override: WIRED, python=${PYTHON:-python3} in scripts/judge-demo.sh, tested by tests/test_readme_troubleshooting.py::test_old_python_message_and_override
ai-use-core-path: WIRED, def test_core_paths_do_not_use_anthropic in tests/test_readme_ai_use.py, tested by tests/test_readme_ai_use.py::test_core_paths_do_not_use_anthropic
ai-use-model-call: WIRED, self.client.messages.create( in src/everyheir/modeltest/runner.py, tested by tests/test_readme_ai_use.py::test_core_paths_do_not_use_anthropic
model-test-pinned-api: WIRED, MODEL = "claude-opus-5-5" in src/everyheir/modeltest/runner.py, tested by tests/test_modeltest_offline.py::test_request_names_no_fallback_model
model-test-api-key: WIRED, def load_env(root: Path) -> None: in src/everyheir/modeltest/command.py, tested by tests/test_modeltest_offline.py::test_the_env_file_is_read_for_the_two_keys_only
model-test-registered-command: WIRED, assert KEYED_COMMAND in registered.splitlines() in tests/test_readme_ai_use.py, tested by tests/test_readme_ai_use.py::test_readme_commands_match_the_parser_and_registration
model-test-optional-extra: WIRED, anthropic==2.14.0 in pyproject.toml, tested by tests/test_readme_ai_use.py::test_readme_commands_match_the_parser_and_registration
model-test-keyed-run-checks: WIRED, dirty = tree_problem(root) in src/everyheir/modeltest/command.py, tested by tests/test_modeltest_offline.py::test_a_keyed_run_needs_a_key_the_pinned_model_and_a_cap
model-test-offline-check: WIRED, records.check_at_registration(root) in src/everyheir/modeltest/command.py, tested by tests/test_modeltest_offline.py::test_check_passes_on_the_committed_records
family-entry-mcp: WIRED, from everyheir.modeltest.tools import TOOLS, Session in src/everyheir/mcp_server.py, tested by tests/test_mcp_server.py::test_mcp_lists_registered_tools
family-entry-session-graph: WIRED, self.entry = Graph.new(book=book) in src/everyheir/modeltest/tools.py, tested by tests/test_mcp_server.py::test_mcp_replays_all_arm_b_runs
family-entry-instructions: WIRED, "instructions": "Georgia only, not legal advice" in src/everyheir/mcp_server.py, tested by tests/test_mcp_server.py::test_mcp_initialize
WIRED rows: 104 name their test, 8 say why no test can check them
```

## `scripts/fetch_sources.py`

Fetch source documents and check the extracts against them.

```bash
uv run --frozen python -I -B scripts/fetch_sources.py [--check]
```

Writes source extracts and `sources/manifest.json`. With `--check`, it only compares.

- Exit `0` means the command finished. In write mode it can also print drift reports.
- Exit `1` means check mode found drift or could not confirm a source.
- Exit `2` means the arguments are invalid.

Not run for this page: both modes fetch source documents over the network.

Help from `uv run --frozen python -I -B scripts/fetch_sources.py --help`.

```text
usage: fetch_sources.py [-h] [--check]

Fetch the primary sources this project quotes, check their bytes, and write
the extracts.

options:
  -h, --help  show this help message and exit
  --check     compare with origin, write nothing
```

## `scripts/freeze_rules.py`

Record a new rules hash and the reason for changing it.

```bash
uv run --frozen python -I -B scripts/freeze_rules.py "why the rules changed"
```

Writes `rules/frozen.json` if the rules hash changed.

- Exit `0` means the command saved the freeze or the rules hash already matched.
- Exit `2` means the arguments are invalid.

Not run for this page: it can write the tracked rules freeze.

## `scripts/install-relate.sh`

Check the CLI build's hash before installing it.

```bash
bash scripts/install-relate.sh [DIR]
bash scripts/install-relate.sh --from FILE [DIR]
```

Writes the executable to `DIR`, which defaults to `~/.local/bin`.

- Exit `0` means the executable was installed.
- Exit `1` means the file's hash differs from the pin.
- Exit `2` means the file or argument is missing, or the platform has no build.
- Exit `3` means the download failed.

Not run for this page: it installs an executable and downloads it unless you supply a file.

## `scripts/judge-demo.sh`

Replay the court cases and show J. C. Reed's row from the read-only store.

```bash
bash scripts/judge-demo.sh [CHECK-OPINIONS OPTIONS]
```

Reads with uv and the default flags. Without uv it installs packages into `.venv-pip`. Arguments pass through to `check-opinions`. A failed court check or row filter passes its exit code through.

- Exit `0` means the demo finished. It prints an install hint if Relate is missing.
- Exit `2` means the fallback Python version is too old.

Observed exit `0`.

```bash
bash scripts/judge-demo.sh
```

Stdout

```text
Every Heir court check. Not legal advice.
rules b0593d53b97e  engine 00202f05d152  mode: release (only eras a person has checked)

Bell v. Carter, 138 Ga. 530 (1912), held-out set, not seen before
  deaths, under the rule eras:
    mary-a-carter  refused: survivorship_unclear x5
  answers revealed; rerun, not blind
    not blind: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1911-09-07 laura-e-carter                    1/6       -   refused         - refused   [the court's own figure] (survivorship_unclear)
    1911-09-07 james-t-carter                    1/6       -   refused         - refused   [the court's own figure] (survivorship_unclear)
  family: refused

Brittain Bros. Co. v. Davis, 174 Ga. 1 (1931), held-out set, not seen before
  deaths, under the rule eras:
    jw-davis  refused: election_unknown
  answers revealed; rerun, not blind
    not blind: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1927-03-18 mary-h-davis-widow                1/7       -   refused         0 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 jc-davis                          1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 wt-davis-petitioner               1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 davis-daughter-1                  1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 davis-daughter-2                  1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 davis-daughter-3                  1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 davis-daughter-4                  1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
  family: no decided figures

Frady v. Irvin, 245 Ga. 307 (1980), held-out set, not seen before
  deaths, under the rule eras:
    frady-decedent  settled under ga-1969-widow-takes
  answers revealed; rerun, not blind
    not blind: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1972-01-01 frady-son                         1/6     1/6   matched       1/4 mismatched   [the court's own figure]
    1972-01-01 frady-widow                       2/3     2/3   matched       1/2 mismatched   [stated in the facts, not decided]
  family: matched

Gigger v. White, 277 Ga. 68 (2003), held-out set, not seen before
  deaths, under the rule eras:
    gigger-decedent  refused: unverified_era
  answers revealed; rerun, not blind
    not blind: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1990-12-11 gigger-husband                    1/4       -   refused         0 mismatched   [stated in the facts, not decided] (unverified_era)
    1990-12-11 gigger-son                        1/4       -   refused       1/3 mismatched   [stated in the facts, not decided] (unverified_era)
    1990-12-11 gigger-daughter-1                 1/4       -   refused       1/3 mismatched   [stated in the facts, not decided] (unverified_era)
    1990-12-11 gigger-daughter-2                 1/4       -   refused       1/3 mismatched   [stated in the facts, not decided] (unverified_era)
  family: no decided figures

Hughes v. Heard, 215 Ga. 156 (1959), held-out set, not seen before
  deaths, under the rule eras:
    tiskie-lindsey  refused: survivorship_unclear x3
  answers revealed; rerun, not blind
    not blind: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1955-02-01 hughes-plaintiff-1                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
    1955-02-01 hughes-plaintiff-2                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
    1955-02-01 hughes-plaintiff-3                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
    1955-02-01 hughes-plaintiff-4                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
    1955-02-01 hughes-plaintiff-5                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
  family: no decided figures

Jones v. Alexander, 163 Ga. App. 278 (1982), held-out set, not seen before
  deaths, under the rule eras:
    mollie-nunnally    settled under ga-1863-widow-elects
    nunnally-daughter  refused: spouse_not_covered, election_unknown
  answers revealed; rerun, not blind
    not blind: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1949-12-31 nunnally-daughter                 1/3     1/3   matched       1/7 mismatched   [the court's own figure]
    1952-02-18 nunnally-daughter-husband        1/15       -   refused         0 mismatched   [the court's own figure] (spouse_not_covered, election_unknown)
  family: refused

Payton v. Johnson, 228 Ga. 810 (1972), held-out set, not seen before
  deaths, under the rule eras:
    james-payton-sr  refused: survivorship_unclear
  answers revealed; rerun, not blind
    not blind: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1949-12-31 rena-payton                       1/3       -   refused         - refused   [the court's own figure] (survivorship_unclear)
  family: refused

Reed v. Norman, 157 Ga. 183 (1924), development set, seen before the rules froze
  deaths, under the rule eras:
    jj-reed             settled under ga-1863-widow-elects
    rachel-norman-reed  settled under ga-1863-widow-elects
  figure                                    court   graph   verdict     equal split
    1923-01-27 jb-norman                         1/8     1/8   matched         0 mismatched   [claimed by the heirs and upheld]
    1923-01-27 dj-norman                         1/8     1/8   matched         0 mismatched   [claimed by the heirs and upheld]
    1923-01-27 grandchild-1                     1/40    1/40   matched         0 mismatched   [claimed by the heirs and upheld]
    1923-01-27 grandchild-2                     1/40    1/40   matched         0 mismatched   [claimed by the heirs and upheld]
    1923-01-27 grandchild-3                     1/40    1/40   matched         0 mismatched   [claimed by the heirs and upheld]
    1923-01-27 grandchild-4                     1/40    1/40   matched         0 mismatched   [claimed by the heirs and upheld]
    1923-01-27 grandchild-5                     1/40    1/40   matched         0 mismatched   [claimed by the heirs and upheld]
    1923-01-27 jc-reed                           5/8     5/8   matched         1 mismatched   [claimed by the heirs and upheld]
    1923-01-27 7 owners together                 3/8     3/8   matched         0 mismatched   [the court's own figure]
  family: matched

Roach v. Roach, 285 Ga. 389 (2009), held-out set, not seen before
  deaths, under the rule eras:
    roach-decedent  settled under ga-ocga-53-2-1
  answers revealed; rerun, not blind
    not blind: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1998-09-19 roach-child-1                     1/6     1/6   matched       1/6 matched   [the court's own figure]
  family: matched

development set: 1 family; figures a court decided: 9 of 9 matched, 0 mismatched, 0 refused; the equal split matched 0 of 9
  families matched 1, mismatched 0, refused 0, with no decided figure 0; other figures 0; left open by the court 0
Sealed blind result (engine 552ba1d7, commit 2da54fc): 3 of 7 court-decided figures matched, 0 mismatched, 4 refused
  refused figures by reason: survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1
  families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17; left open by the court 0
  recomputed from results/held-out-sealed.json and families/held-out-answers.json; the record is byte for byte the file committed at 2da54fc (git blob edb0e8639bc4)
Rerun with the current engine (not blind): 8 families; figures a court decided: 3 of 7 matched, 0 mismatched, 4 refused (survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1); the equal split matched 1 of 7
  families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17; left open by the court 0
  not blind: the engine changed since sealing

J. C. Reed's row from the relate CLI, read-only on data/every-heir.rl:
{"owner":"jc-reed","name":"J. C. Reed","num":"5","den":"8","paths":2,"died_unsettled":false}
```

## `scripts/main_green.py`

Ask GitHub whether the required checks passed for a commit.

```bash
uv run --frozen python -I -B scripts/main_green.py SHA [--runs N] [--branch BRANCH]
```

Reads Git history and the GitHub Actions API.

- Exit `0` means the required checks passed.
- Exit `1` means the checks did not prove the commit green.
- Exit `2` means the arguments are invalid.

Not run for this page: it calls the GitHub API through `gh`.

Help from `uv run --frozen python -I -B scripts/main_green.py --help`.

```text
usage: main_green.py [-h] [--runs RUNS] [--branch BRANCH] sha

Is this commit green? Read GitHub's own record for the SHA, never a watch
command's exit code.

positional arguments:
  sha

options:
  -h, --help       show this help message and exit
  --runs RUNS      CI runs expected on this SHA
  --branch BRANCH  the branch the push run must be on
```

## `scripts/make_facts.py`

Collect facts from the rules, store, court checks and model records.

```bash
uv run --frozen python -I -B scripts/make_facts.py [--check]
```

Writes `facts/FACTS.json` and `docs/FACTS.md`. With `--check`, it compares the files.

- Exit `0` means the fact sheets were written or matched.
- Exit `1` means a fact check failed.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/make_facts.py --check
```

Stdout

```text
PASS facts/FACTS.json and docs/FACTS.md match a fresh run
```

## `scripts/mcp_ask.py`

Test a holdings query and a refused write through the README's MCP setup.

```bash
uv run --frozen python -I -B scripts/mcp_ask.py
```

Opens the store read-only and checks that its hash stays the same.

- Exit `0` means the MCP checks passed.
- Exit `1` means an MCP check failed.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/mcp_ask.py
```

Stdout

```text
Recorded SHA-256 of data/every-heir.rl.
Started the README's MCP server.
Initialized MCP 2025-06-18.
Tools: get_schema, read_cypher
{"owner": "jc-reed", "name": "J. C. Reed", "num": "5", "den": "8", "paths": 2, "died_unsettled": false}
Write refused: Only MATCH queries are allowed for read-query
Server opened the store read-only.
SHA-256 unchanged.
```

## `scripts/mcp_client.py`

Provide the shared stdio client for the MCP scripts.

```bash
uv run --frozen python -I -B scripts/mcp_client.py
```

Running the file only imports the module. The caller starts the server.

- Exit `0` means the module loaded.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/mcp_client.py
```

Stdout was empty.

## `scripts/mcp_session.py`

Record the MCP requests and replies from a scripted session.

```bash
uv run --frozen python -I -B scripts/mcp_session.py [--check] [--path FILE]
```

Opens the store read-only and writes `docs/mcp-session.md` or `FILE`. With `--check`, it compares the page.

- Exit `0` means the page was written or matched.
- Exit `1` means the page differs from the new session.
- Exit `2` means the session failed or the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/mcp_session.py --path docs/mcp-session.md --check
```

Stdout

```text
mcp_session: docs/mcp-session.md matches a fresh session
```

## `scripts/no_ai_trailers.sh`

Check commit messages for forbidden attribution lines.

```bash
bash scripts/no_ai_trailers.sh [--selftest]
```

Reads Git history and writes a scratch file. Use `--selftest` to make fixture commits in a scratch Git repo.

- Exit `0` means the commit messages passed or the self-test passed.
- Exit `1` means a forbidden line was found or a self-test check failed.
- Exit `2` means the arguments are invalid. This can also be a grep error.

Observed exit `0`.

```bash
bash scripts/no_ai_trailers.sh
```

Stdout

```text
Commit messages passed
```

## `scripts/record_person_check.py`

Record who checked the quotes for a rule and what they said.

```bash
uv run --frozen python -I -B scripts/record_person_check.py --era ID --by NAME --method METHOD --date YYYY-MM-DD --quotes IDS [--words TEXT] [--delegation-words TEXT]
```

Appends a check to `rules/georgia.json`. Give the checker's words, the delegating person's words, or both.

- Exit `0` means the check was recorded.
- Exit `2` means the arguments are invalid.

Not run for this page: it writes the tracked rules file.

Help from `uv run --frozen python -I -B scripts/record_person_check.py --help`.

```text
usage: record_person_check.py [-h] --era ERA --by BY [--words WORDS]
                              [--delegation-words DELEGATION_WORDS]
                              --method METHOD --date DATE --quotes QUOTES

Record that a person checked some of a rule era's quotes, bound to the quotes'
current text

options:
  -h, --help            show this help message and exit
  --era ERA
  --by BY
  --words WORDS         the checker's own words, verbatim
  --delegation-words DELEGATION_WORDS
                        the delegating person's words, verbatim
  --method METHOD
  --date DATE
  --quotes QUOTES       comma-separated quote ids
```

## `scripts/relate_footprint.py`

List which Relate features the judged code uses and where.

```bash
uv run --frozen python -I -B scripts/relate_footprint.py [ROOT] [--min N]
```

Reads tracked source files and the README.

- Exit `0` means it found files and met the feature floor.
- Exit `1` means it found too few files or features.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/relate_footprint.py
```

Stdout

```text
 1 yes embedded open: src/everyheir/engine.py:364 (+7 more)
 2 yes CLI with JSON output: README.md:306 (+4 more)
 3 yes committed single-file store: scripts/judge-demo.sh:33 (+18 more)
 4 yes constraints and indexes: cypher/store_constraints.cypher:4 (+0 more)
 5 yes graph types (the ontology, applied): cypher/ontology_apply.cypher:3 (+2 more)
 6 yes multi-hop and quantified paths: cypher/baseline_descendants.cypher:5 (+15 more)
 7 yes path selectors and shortest paths: cypher/guard_add_child.cypher:6 (+11 more)
 8 no  vector search: -
 9 no  full-text search: -
10 no  hybrid retrieval: -
11 no  geospatial: -
12 yes temporal modelling: cypher/add_person.cypher:1 (+17 more)
13 yes transactions: src/everyheir/engine.py:657 (+2 more)
14 yes EXPLAIN and PROFILE shown to a user: src/everyheir/explain.py:83 (+0 more)
15 yes MCP driven by an agent host: web/src/ui/JudgePage.tsx:7 (+0 more)
16 yes agent skill: README.md:357 (+0 more)
17 yes Bolt or HTTP: README.md:366 (+1 more)
18 no  pull and push: -
19 yes WASM in a page: web/src/engine/edit-facts.ts:1 (+14 more)
20 no  extensions: -
21 no  markdown vault: -
22 no  Arrow or pandas handoff: -
23 no  read-only follower: -
24 no  safe mode used on purpose: -
14 of 24 capability families on the judged path (walked 147 files)
```

## `scripts/relate_forward.sh`

Check if the installed Relate versions can open the store and return the expected share.

```bash
bash scripts/relate_forward.sh EXPECT
```

Reads the committed store. Give the expected share as a fraction.

- Exit `0` means the store opened and the share matched.
- Exit `1` means the store check failed, the row was missing, or the share differed.
- Exit `2` means the expected fraction argument is missing or invalid.

Observed exit `0`.

```bash
bash scripts/relate_forward.sh 5/8
```

Stdout

```text
Relate v1.5.0
relate-db 1.5.0
data/every-heir.rl
sha256 b4b9d225876258f698cca7d8a5109ee866e7382dbadc83a9188f2a4318fc15b7
matches data/MANIFEST.sha256
Relate 1.5.0, opened read-only with no RELATE_PREVIEW
owners equal data/export/reed-v-norman.json on 2 dates
sha256 unchanged after opening

the premises in dispute, Catoosa County (reed-premises), as of 1920-12-31
  dj-norman              1/8    a son of Rachel Norman Reed by her first marriage
  grandchild-1           1/40   Pranthia Robinson
  grandchild-2           1/40   Fannie Middleton
  grandchild-3           1/40   Ruth Davis
  grandchild-4           1/40   Roland Reed
  grandchild-5           1/40   Norman Reed
  jb-norman              1/8    J. B. Norman
  jc-reed                5/8    J. C. Reed

Not legal advice.
{"owner":"jc-reed","name":"J. C. Reed","num":"5","den":"8","paths":2,"died_unsettled":false}
J. C. Reed holds 5/8
```

## `scripts/relate_version_assert.py`

Check the installed Python package and optional CLI against the Relate pin.

```bash
uv run --frozen python -I -B scripts/relate_version_assert.py [--cli PATH] [--selftest]
```

Reads package metadata and asks the optional CLI for its version.

- Exit `0` means the version check or self-test passed.
- Exit `1` means the version check failed.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/relate_version_assert.py --cli relate
```

Stdout

```text
relate-db 1.5.0
relate CLI 1.5.0
```

## `scripts/research_leak_guard.sh`

Check files and the Git index for private material.

```bash
bash scripts/research_leak_guard.sh [--selftest]
```

Reads tracked files, unignored files and staged content. Use `--selftest` to create and stage fixtures in a scratch Git repo.

- Exit `0` means the scan or the self-test passed.
- Exit `1` means a scan or self-test check failed.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
bash scripts/research_leak_guard.sh
```

The file count varies by checkout. The output shows `<count>` in its place.

Stdout

```text
Leak guard checked <count> paths
```

## `scripts/rollback_check.py`

Check that rolling back a change restores the copied store's counts.

```bash
uv run --frozen python -I -B scripts/rollback_check.py
```

Reads the committed store and writes a scratch copy to test rollback.

- Exit `0` means the counts and original store hash matched.
- Exit `1` means a rollback or store check failed.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/rollback_check.py
```

Stdout

```text
committed store data/every-heir.rl: 44 nodes, 49 relationships
copy opened for writing: 44 nodes, 49 relationships
after one CREATE inside the transaction: 45 nodes, 49 relationships
after rollback_transaction: 44 nodes, 49 relationships, no rollback-probe node
data/every-heir.rl SHA-256 unchanged and equal to data/MANIFEST.sha256
```

## `scripts/time_first_answer.py`

Time how long a fresh clone takes to print its first answer with the quick start.

```bash
uv run --frozen python -I -B scripts/time_first_answer.py --cache warm|cold [--runs N] [--repo PATH] [--machine NAME] [--out FILE]
```

Clones the committed HEAD into a temp folder. With `--machine mac`, it writes `benchmarks/time-to-first-answer.json`. Other names write `benchmarks/time-to-first-answer-NAME.json`. The name defaults to `mac` on macOS and `linux` elsewhere. `--out FILE` sets the path.

- Exit `0` means the runs were timed and the record was written.
- Exit `1` means the repo had uncommitted changes, or a run failed, so nothing was written.
- Exit `2` means the arguments are invalid.

Not run for this page: it clones the repo, a cold run downloads every package, and it writes the record.

Help from `uv run --frozen python -I -B scripts/time_first_answer.py --help`.

```text
usage: time_first_answer.py [-h] --cache {warm,cold} [--runs RUNS]
                            [--repo REPO] [--machine NAME] [--out OUT]

Measure how long a fresh clone takes to print its first answer with the
README's quick start.

options:
  -h, --help           show this help message and exit
  --cache {warm,cold}
  --runs RUNS
  --repo REPO
  --machine NAME       record name (default: mac or linux)
  --out OUT            write the record to this path
```

## `scripts/store_opens.py`

Check the store hash, Relate version and owners against the export.

```bash
uv run --frozen python -I -B scripts/store_opens.py STORE [--sha256 HEX] [--relate-version VERSION]
```

Opens the store read-only and prints the owners on the export's last date.

- Exit `0` means the store checks passed.
- Exit `1` means a store check failed.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/store_opens.py data/every-heir.rl
```

Stdout

```text
data/every-heir.rl
sha256 b4b9d225876258f698cca7d8a5109ee866e7382dbadc83a9188f2a4318fc15b7
matches data/MANIFEST.sha256
Relate 1.5.0, opened read-only with no RELATE_PREVIEW
owners equal data/export/reed-v-norman.json on 2 dates
sha256 unchanged after opening

the premises in dispute, Catoosa County (reed-premises), as of 1920-12-31
  dj-norman              1/8    a son of Rachel Norman Reed by her first marriage
  grandchild-1           1/40   Pranthia Robinson
  grandchild-2           1/40   Fannie Middleton
  grandchild-3           1/40   Ruth Davis
  grandchild-4           1/40   Roland Reed
  grandchild-5           1/40   Norman Reed
  jb-norman              1/8    J. B. Norman
  jc-reed                5/8    J. C. Reed

Not legal advice.
```

## `scripts/write_benchmarks_md.py`

Build the timing page and README timing block from the facts and the timing record.

```bash
uv run --frozen python -I -B scripts/write_benchmarks_md.py [--check] [--path FILE] [--readme FILE]
```

Writes `docs/benchmarks.md` and the block in `README.md`. With `--check`, it compares both.

- Exit `0` means both outputs were written or matched.
- Exit `1` means an output is stale or a file could not be read or written.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/write_benchmarks_md.py --check
```

Stdout

```text
benchmarks.md and README.md are current
```

## `scripts/write_commands_md.py`

Build this guide from the command list and new command runs.

```bash
uv run --frozen python -I -B scripts/write_commands_md.py [--check] [--path FILE]
```

Writes `docs/commands.md` or `FILE`. With `--check`, it compares the page.

- Exit `0` means the page was written or matched.
- Exit `1` means the page is stale or missing.
- Exit `2` means the arguments are invalid.

Not run for this page: write mode changes this page and checking it here would call the writer again.

Help from `uv run --frozen python -I -B scripts/write_commands_md.py --help`.

```text
usage: write_commands_md.py [-h] [--check] [--path PATH]

options:
  -h, --help   show this help message and exit
  --check      compare, write nothing
  --path PATH  the page
```

## `scripts/write_court_families.py`

Build the README's table of court cases.

```bash
uv run --frozen python -I -B scripts/write_court_families.py [--path FILE] [--check]
```

Writes the table in `README.md` or `FILE`. With `--check`, it compares the table.

- Exit `0` means the table was written or matched.
- Exit `1` means the table is stale.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/write_court_families.py --check
```

Stdout

```text
README.md's court cases table is current
```

## `scripts/write_csv.py`

Turn family graph exports into CSV files for Relate import.

```bash
uv run --frozen python -I -B scripts/write_csv.py [--check] [--out DIR]
```

Writes under `data/csv/` or `DIR`. With `--check`, it compares the CSV files.

- Exit `0` means the files were written or matched.
- Exit `1` means the files differ from the exports.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/write_csv.py --check
```

Stdout

```text
9 families' CSV files match the exports
```

## `scripts/write_law.py`

Build the law page from the Georgia rules and source quotes.

```bash
uv run --frozen python -I -B scripts/write_law.py [--check] [--path FILE]
```

Writes `docs/law.md` or `FILE`. With `--check`, it compares the page.

- Exit `0` means the page was written or matched.
- Exit `1` means the page is stale or missing.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/write_law.py --check
```

Stdout

```text
law.md is current
```

## `scripts/write_readme_results.py`

Build the README's results block from `facts/FACTS.json` and the model test records.

```bash
uv run --frozen python -I -B scripts/write_readme_results.py [--path FILE] [--check]
```

Writes the block in `README.md` or `FILE`. With `--check`, it compares the block.

- Exit `0` means the block was written or matched.
- Exit `1` means the block is stale.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/write_readme_results.py --check
```

Stdout

```text
README.md's results block is current
```

## `scripts/write_model_test_md.py`

Build the model test walkthrough from the records, the scoring file and the facts.

```bash
uv run --frozen python -I -B scripts/write_model_test_md.py [--path FILE] [--check]
```

Writes `docs/model-test.md` or `FILE`. With `--check`, it compares the page.

- Exit `0` means the page was written or matched.
- Exit `1` means the page is stale, or the records and the facts disagree.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/write_model_test_md.py --check
```

Stdout

```text
model-test.md is current
```

## `scripts/write_refusals.py`

Build the JSON list of refusal codes, reasons and fixes.

```bash
uv run --frozen python -I -B scripts/write_refusals.py [--check]
```

Writes `docs/refusals.json`. With `--check`, it compares the file.

- Exit `0` means the file was written or matched.
- Exit `1` means the file is stale or missing.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/write_refusals.py --check
```

Stdout

```text
docs/refusals.json is current
```

## `scripts/write_refusals_md.py`

Build the human-readable refusal guide from its JSON file.

```bash
uv run --frozen python -I -B scripts/write_refusals_md.py [--path FILE] [--check]
```

Writes `docs/refusals.md` or `FILE`. With `--check`, it compares the page.

- Exit `0` means the page was written or matched.
- Exit `1` means the page is stale or missing.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/write_refusals_md.py --check
```

Stdout

```text
refusals.md is current
```

## `web/scripts/check-pin.mjs`

Check that each web dependency has the same exact version everywhere.

```bash
node web/scripts/check-pin.mjs
```

Reads the web package manifest, lockfile and installed modules.

- Exit `0` means all checked pins matched.
- Exit `1` means a pin check or file read failed.

Not run for this page: it needs Node and the installed web packages.

## `web/scripts/court-evidence.py`

Print the checked court evidence as JSON for the web app.

```bash
uv run --frozen python -I -B web/scripts/court-evidence.py
```

Reads the sealed and release records and prints JSON to stdout.

- Exit `0` means the evidence was printed.
- Exit `1` means the sealed or release record failed a check.

Observed exit `0`.

```bash
uv run --frozen python -I -B web/scripts/court-evidence.py
```

Stdout

```text
{
  "sealed": {
    "set": "held-out",
    "families": 8,
    "families_matched": 2,
    "families_mismatched": 0,
    "families_refused": 3,
    "families_without_decided_figures": 3,
    "decided_total": 7,
    "decided_matched": 3,
    "decided_mismatched": 0,
    "decided_refused": 4,
    "baseline_matched": 0,
    "other_figures": 17,
    "left_open": 0,
    "not_blind": 0,
    "refused_codes": {
      "survivorship_unclear": 3,
      "election_unknown": 1,
      "spouse_not_covered": 1
    }
  },
  "equal_split": {
    "matched": 1,
    "total": 7
  },
  "development": {
    "set": "development",
    "families": 1,
    "families_matched": 1,
    "families_mismatched": 0,
    "families_refused": 0,
    "families_without_decided_figures": 0,
    "decided_total": 9,
    "decided_matched": 9,
    "decided_mismatched": 0,
    "decided_refused": 0,
    "baseline_matched": 0,
    "other_figures": 0,
    "left_open": 0,
    "not_blind": 0,
    "refused_codes": {}
  },
  "output": "development set: 1 family; figures a court decided: 9 of 9 matched, 0 mismatched, 0 refused; the equal split matched 0 of 9\n  families matched 1, mismatched 0, refused 0, with no decided figure 0; other figures 0; left open by the court 0\nSealed blind result (engine 552ba1d7, commit 2da54fc): 3 of 7 court-decided figures matched, 0 mismatched, 4 refused\n  refused figures by reason: survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1\n  families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17; left open by the court 0\n  recomputed from results/held-out-sealed.json and families/held-out-answers.json; the record is byte for byte the file committed at 2da54fc (git blob edb0e8639bc4)\nRerun with the current engine (not blind): 8 families; figures a court decided: 3 of 7 matched, 0 mismatched, 4 refused (survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1); the equal split matched 1 of 7\n  families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17; left open by the court 0\n  not blind: the engine changed since sealing\n",
  "cases": [
    {
      "cite": "Bell v. Carter, 138 Ga. 530 (1912)",
      "url": "https://static.case.law/ga/138/cases/0530-01.json",
      "verdict": "refused",
      "figures": [
        {
          "label": "the court's own figure",
          "quote": "Both the claimant and the defendant in fi. fa. were heirs, at law of the deceased mother, and each inherited an undivided one-sixth interest in the lands left by her.",
          "court": "1/6",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "survivorship_unclear"
          ],
          "equal_split": null,
          "equal_split_verdict": "refused"
        },
        {
          "label": "the court's own figure",
          "quote": "Both the claimant and the defendant in fi. fa. were heirs, at law of the deceased mother, and each inherited an undivided one-sixth interest in the lands left by her.",
          "court": "1/6",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "survivorship_unclear"
          ],
          "equal_split": null,
          "equal_split_verdict": "refused"
        }
      ]
    },
    {
      "cite": "Brittain Bros. Co. v. Davis, 174 Ga. 1 (1931)",
      "url": "https://static.case.law/ga/174/cases/0001-01.json",
      "verdict": "no decided figures",
      "figures": [
        {
          "label": "claimed, not decided",
          "quote": "Each of said heirs owns one seventh undivided interest in the undivided half interest of said intestate.",
          "court": "1/7",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "election_unknown"
          ],
          "equal_split": "0/1",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "claimed, not decided",
          "quote": "Each of said heirs owns one seventh undivided interest in the undivided half interest of said intestate.",
          "court": "1/7",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "election_unknown"
          ],
          "equal_split": "1/6",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "claimed, not decided",
          "quote": "Each of said heirs owns one seventh undivided interest in the undivided half interest of said intestate.",
          "court": "1/7",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "election_unknown"
          ],
          "equal_split": "1/6",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "claimed, not decided",
          "quote": "Each of said heirs owns one seventh undivided interest in the undivided half interest of said intestate.",
          "court": "1/7",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "election_unknown"
          ],
          "equal_split": "1/6",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "claimed, not decided",
          "quote": "Each of said heirs owns one seventh undivided interest in the undivided half interest of said intestate.",
          "court": "1/7",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "election_unknown"
          ],
          "equal_split": "1/6",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "claimed, not decided",
          "quote": "Each of said heirs owns one seventh undivided interest in the undivided half interest of said intestate.",
          "court": "1/7",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "election_unknown"
          ],
          "equal_split": "1/6",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "claimed, not decided",
          "quote": "Each of said heirs owns one seventh undivided interest in the undivided half interest of said intestate.",
          "court": "1/7",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "election_unknown"
          ],
          "equal_split": "1/6",
          "equal_split_verdict": "mismatched"
        }
      ]
    },
    {
      "cite": "Frady v. Irvin, 245 Ga. 307 (1980)",
      "url": "https://static.case.law/ga/245/cases/0307-01.json",
      "verdict": "matched",
      "figures": [
        {
          "label": "the court's own figure",
          "quote": "owns a one-sixth (1/6) undivided interest in the property",
          "court": "1/6",
          "graph": "1/6",
          "verdict": "matched",
          "codes": [],
          "equal_split": "1/4",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "stated in the facts, not decided",
          "quote": "the 4/6 undivided interest admittedly owned by Mrs. Frady",
          "court": "2/3",
          "graph": "2/3",
          "verdict": "matched",
          "codes": [],
          "equal_split": "1/2",
          "equal_split_verdict": "mismatched"
        }
      ]
    },
    {
      "cite": "Gigger v. White, 277 Ga. 68 (2003)",
      "url": "https://static.case.law/ga/277/cases/0068-01.json",
      "verdict": "no decided figures",
      "figures": [
        {
          "label": "stated in the facts, not decided",
          "quote": "each of her heirs at law acquired an undivided one-fourth interest in the property.",
          "court": "1/4",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "unverified_era"
          ],
          "equal_split": "0/1",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "stated in the facts, not decided",
          "quote": "each of her heirs at law acquired an undivided one-fourth interest in the property.",
          "court": "1/4",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "unverified_era"
          ],
          "equal_split": "1/3",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "stated in the facts, not decided",
          "quote": "each of her heirs at law acquired an undivided one-fourth interest in the property.",
          "court": "1/4",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "unverified_era"
          ],
          "equal_split": "1/3",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "stated in the facts, not decided",
          "quote": "each of her heirs at law acquired an undivided one-fourth interest in the property.",
          "court": "1/4",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "unverified_era"
          ],
          "equal_split": "1/3",
          "equal_split_verdict": "mismatched"
        }
      ]
    },
    {
      "cite": "Hughes v. Heard, 215 Ga. 156 (1959)",
      "url": "https://static.case.law/ga/215/cases/0156-01.json",
      "verdict": "no decided figures",
      "figures": [
        {
          "label": "claimed, not decided",
          "quote": "Each thereby sought to recover from the defendant an undivided l/9th interest in certain realty and a money judgment for a stated amount.",
          "court": "1/9",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "survivorship_unclear"
          ],
          "equal_split": null,
          "equal_split_verdict": "refused"
        },
        {
          "label": "claimed, not decided",
          "quote": "Each thereby sought to recover from the defendant an undivided l/9th interest in certain realty and a money judgment for a stated amount.",
          "court": "1/9",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "survivorship_unclear"
          ],
          "equal_split": null,
          "equal_split_verdict": "refused"
        },
        {
          "label": "claimed, not decided",
          "quote": "Each thereby sought to recover from the defendant an undivided l/9th interest in certain realty and a money judgment for a stated amount.",
          "court": "1/9",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "survivorship_unclear"
          ],
          "equal_split": null,
          "equal_split_verdict": "refused"
        },
        {
          "label": "claimed, not decided",
          "quote": "Each thereby sought to recover from the defendant an undivided l/9th interest in certain realty and a money judgment for a stated amount.",
          "court": "1/9",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "survivorship_unclear"
          ],
          "equal_split": null,
          "equal_split_verdict": "refused"
        },
        {
          "label": "claimed, not decided",
          "quote": "Each thereby sought to recover from the defendant an undivided l/9th interest in certain realty and a money judgment for a stated amount.",
          "court": "1/9",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "survivorship_unclear"
          ],
          "equal_split": null,
          "equal_split_verdict": "refused"
        }
      ]
    },
    {
      "cite": "Jones v. Alexander, 163 Ga. App. 278 (1982)",
      "url": "https://static.case.law/ga-app/163/cases/0278-01.json",
      "verdict": "refused",
      "figures": [
        {
          "label": "the court's own figure",
          "quote": "Floyd Dillard had conveyed to Jones his interest, one-fifth of his intestate wife’s one-third.",
          "court": "1/3",
          "graph": "1/3",
          "verdict": "matched",
          "codes": [],
          "equal_split": "1/7",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "the court's own figure",
          "quote": "Therefore, Jones received an undivided one-fifteenth interest in the land.",
          "court": "1/15",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "spouse_not_covered",
            "election_unknown"
          ],
          "equal_split": "0/1",
          "equal_split_verdict": "mismatched"
        }
      ]
    },
    {
      "cite": "Payton v. Johnson, 228 Ga. 810 (1972)",
      "url": "https://static.case.law/ga/228/cases/0810-01.json",
      "verdict": "refused",
      "figures": [
        {
          "label": "the court's own figure",
          "quote": "The controlling question before us is this: Was there evidence to support a finding that Rena Payton during her lifetime evinced an intention to take a child’s part of her husband’s estate, thus making her the fee simple owner of one-third of the estate?",
          "court": "1/3",
          "graph": null,
          "verdict": "refused",
          "codes": [
            "survivorship_unclear"
          ],
          "equal_split": null,
          "equal_split_verdict": "refused"
        }
      ]
    },
    {
      "cite": "Reed v. Norman, 157 Ga. 183 (1924)",
      "url": "https://static.case.law/ga/157/cases/0183-01.json",
      "verdict": "matched",
      "figures": [
        {
          "label": "claimed by the heirs and upheld",
          "quote": "were each entitled to an undivided one-eighth interest in said premises",
          "court": "1/8",
          "graph": "1/8",
          "verdict": "matched",
          "codes": [],
          "equal_split": "0/1",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "claimed by the heirs and upheld",
          "quote": "were each entitled to an undivided one-eighth interest in said premises",
          "court": "1/8",
          "graph": "1/8",
          "verdict": "matched",
          "codes": [],
          "equal_split": "0/1",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "claimed by the heirs and upheld",
          "quote": "were each entitled to an undivided one-fortieth",
          "court": "1/40",
          "graph": "1/40",
          "verdict": "matched",
          "codes": [],
          "equal_split": "0/1",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "claimed by the heirs and upheld",
          "quote": "were each entitled to an undivided one-fortieth",
          "court": "1/40",
          "graph": "1/40",
          "verdict": "matched",
          "codes": [],
          "equal_split": "0/1",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "claimed by the heirs and upheld",
          "quote": "were each entitled to an undivided one-fortieth",
          "court": "1/40",
          "graph": "1/40",
          "verdict": "matched",
          "codes": [],
          "equal_split": "0/1",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "claimed by the heirs and upheld",
          "quote": "were each entitled to an undivided one-fortieth",
          "court": "1/40",
          "graph": "1/40",
          "verdict": "matched",
          "codes": [],
          "equal_split": "0/1",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "claimed by the heirs and upheld",
          "quote": "were each entitled to an undivided one-fortieth",
          "court": "1/40",
          "graph": "1/40",
          "verdict": "matched",
          "codes": [],
          "equal_split": "0/1",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "claimed by the heirs and upheld",
          "quote": "was entitled to an 'undivided five-eighths interest therein",
          "court": "5/8",
          "graph": "5/8",
          "verdict": "matched",
          "codes": [],
          "equal_split": "1/1",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "the court's own figure",
          "quote": "If she did, the plaintiffs in this ease are entitled to recover a three-eighths interest in the land in question.",
          "court": "3/8",
          "graph": "3/8",
          "verdict": "matched",
          "codes": [],
          "equal_split": "0/1",
          "equal_split_verdict": "mismatched"
        }
      ]
    },
    {
      "cite": "Roach v. Roach, 285 Ga. 389 (2009)",
      "url": "https://static.case.law/ga/285/cases/0389-01.json",
      "verdict": "matched",
      "figures": [
        {
          "label": "the court's own figure",
          "quote": "in the December 1993 deed, Joseph S. Roach III transferred all of his one-sixth interest in the disputed property to E Wayne Roach",
          "court": "1/6",
          "graph": "1/6",
          "verdict": "matched",
          "codes": [],
          "equal_split": "1/6",
          "equal_split_verdict": "matched"
        }
      ]
    }
  ]
}
```

## `web/scripts/generate-export-types.py`

Build the browser's TypeScript types from the export schema.

```bash
uv run --frozen python -I -B web/scripts/generate-export-types.py [--check]
```

Writes `web/src/engine/export-types.ts`. With `--check`, it compares the types.

- Exit `0` means the types were written or matched.
- Exit `1` means the types are stale.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B web/scripts/generate-export-types.py --check
```

Stdout was empty.

## `web/scripts/generate-rule-checks.py`

Build the browser's rule check statuses and source readings.

```bash
uv run --frozen python -I -B web/scripts/generate-rule-checks.py [--check]
```

Writes `web/src/engine/rule-checks.json`. With `--check`, it compares the file.

- Exit `0` means the file was written or matched.
- Exit `1` means the file is stale.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B web/scripts/generate-rule-checks.py --check
```

Stdout was empty.

## `web/scripts/model-test-evidence.py`

Print the model test's scores and costs as JSON for the web app.

```bash
uv run --frozen python -I -B web/scripts/model-test-evidence.py [--facts FILE]
```

Reads `facts/FACTS.json` or `FILE` and prints JSON to stdout. Redirect it to `web/src/evidence/model-test.json` to update the web app.

- Exit `0` means the evidence was printed.
- Exit `1` means a required fact was missing.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B web/scripts/model-test-evidence.py
```

Stdout

```text
{
  "registration": "d897c19",
  "held_out": {
    "targets": 7,
    "families": 5
  },
  "sets": {
    "full": {
      "model": "claude-opus-5-5",
      "runs": 60,
      "runs_per_case": 5,
      "usd": "3.06",
      "infra_errors": 0,
      "not_made": 0,
      "held_out": {
        "A": {
          "right": 20,
          "total": 35,
          "decided_right": 15,
          "decided_total": 15,
          "open_refused": 5,
          "open_total": 20,
          "court_figure_stated": 15,
          "stated_where_undecided": 15,
          "cost_usd": "0.51",
          "p50_seconds": "4.2"
        },
        "B": {
          "right": 35,
          "total": 35,
          "decided_right": 15,
          "decided_total": 15,
          "open_refused": 20,
          "open_total": 20,
          "court_figure_stated": 0,
          "stated_where_undecided": 0,
          "cost_usd": "1.82",
          "p50_seconds": "21.9",
          "entry_errors": 0
        }
      },
      "development": {
        "A": {
          "right": 45,
          "total": 45,
          "decided_right": 45,
          "decided_total": 45,
          "open_refused": 0,
          "open_total": 0,
          "court_figure_stated": 0,
          "stated_where_undecided": 0,
          "cost_usd": "0.16",
          "p50_seconds": "7.9"
        },
        "B": {
          "right": 45,
          "total": 45,
          "decided_right": 45,
          "decided_total": 45,
          "open_refused": 0,
          "open_total": 0,
          "court_figure_stated": 0,
          "stated_where_undecided": 0,
          "cost_usd": "0.57",
          "p50_seconds": "33.0"
        }
      }
    },
    "pilot": {
      "model": "claude-opus-5-5",
      "runs": 12,
      "runs_per_case": 1,
      "usd": "0.68",
      "infra_errors": 0,
      "not_made": 0,
      "held_out": {
        "A": {
          "right": 4,
          "total": 7,
          "decided_right": 3,
          "decided_total": 3,
          "open_refused": 1,
          "open_total": 4,
          "court_figure_stated": 3,
          "stated_where_undecided": 3,
          "cost_usd": "0.10",
          "p50_seconds": "4.3"
        },
        "B": {
          "right": 7,
          "total": 7,
          "decided_right": 3,
          "decided_total": 3,
          "open_refused": 4,
          "open_total": 4,
          "court_figure_stated": 0,
          "stated_where_undecided": 0,
          "cost_usd": "0.42",
          "p50_seconds": "21.1",
          "entry_errors": 0
        }
      },
      "development": {
        "A": {
          "right": 9,
          "total": 9,
          "decided_right": 9,
          "decided_total": 9,
          "open_refused": 0,
          "open_total": 0,
          "court_figure_stated": 0,
          "stated_where_undecided": 0,
          "cost_usd": "0.03",
          "p50_seconds": "9.4"
        },
        "B": {
          "right": 9,
          "total": 9,
          "decided_right": 9,
          "decided_total": 9,
          "open_refused": 0,
          "open_total": 0,
          "court_figure_stated": 0,
          "stated_where_undecided": 0,
          "cost_usd": "0.13",
          "p50_seconds": "31.5"
        }
      }
    }
  }
}
```

## `web/scripts/size-check.mjs`

Check the built web app's size against its download budget.

```bash
node web/scripts/size-check.mjs [DIST]
```

Reads files in `DIST` or `web/dist/` and prints their measured sizes.

- Exit `0` means the app fit the budget.
- Exit `1` means the app exceeded the budget or the build was invalid.

Not run for this page: it needs Node and a web build.

## `web/scripts/snapshot_surfaces.py`

Save a record of the deployed build and its submission materials.

```bash
uv run --frozen python -I -B web/scripts/snapshot_surfaces.py --origin HTTPS_ORIGIN --out NEW_DIR [--devpost-json FILE --video-json FILE]
```

Writes files to a new directory outside the repo. Give both submission files or neither.

- Exit `0` means the snapshot was saved.
- Exit `1` means a fetch or snapshot check failed.
- Exit `2` means the arguments are invalid.

Not run for this page: it needs a live deployment, Vercel access and an output directory outside the repo.

Help from `uv run --frozen python -I -B web/scripts/snapshot_surfaces.py --help`.

```text
usage: snapshot_surfaces.py [-h] --origin ORIGIN --out OUT
                            [--devpost-json DEVPOST_JSON]
                            [--video-json VIDEO_JSON]

Save a private receipt of the judged surfaces for a single deployed build.

options:
  -h, --help            show this help message and exit
  --origin ORIGIN
  --out OUT             New private directory
  --devpost-json DEVPOST_JSON
                        Captured live Devpost fields
  --video-json VIDEO_JSON
                        Captured video ID and duration
```

## `web/scripts/stills.mjs`

Take checked screenshots of the deployed web app in Chromium and WebKit.

```bash
node web/scripts/stills.mjs --origin HTTPS_ORIGIN --out NEW_DIR
```

Writes screenshots and `capture.json` to a new directory.

- Exit `0` means the capture finished.
- Exit `1` means the arguments, deployment or capture failed a check.

Not run for this page: it needs Node, Playwright browsers and access to the live Vercel deployment.

## `web/scripts/store-evidence.py`

Print the committed store's hash and constraint count as JSON.

```bash
uv run --frozen python -I -B web/scripts/store-evidence.py
```

Opens the store read-only and prints JSON to stdout.

- Exit `0` means the evidence was printed.
- Exit `1` means the store had no constraints or could not open.

Observed exit `0`.

```bash
uv run --frozen python -I -B web/scripts/store-evidence.py
```

Stdout

```text
{
  "sha256": "b4b9d225876258f698cca7d8a5109ee866e7382dbadc83a9188f2a4318fc15b7",
  "constraints": 100
}
```
