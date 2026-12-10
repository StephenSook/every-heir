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

Reads by default. Use `--development` to include unchecked eras. Use `--write` to write the mode's JSON report under `results/`. Use `--seal --engine SHA256` to write the sealed replay record. The same comparison runs as one read-only Cypher query on `data/court-families.rl`, `cypher/court/court_check.cypher`, in docs/try-it.md under "Check the court's figures in Cypher".

- Exit `0` means the replay finished. A mismatch can still appear without `--require-match`.
- Exit `1` means the seal record or a family failed to load, or the match gate failed.
- Exit `2` means the arguments, the answer file, the rules hash in `rules/current.json` or a new seal failed validation.

Observed exit `0`.

```bash
uv run --frozen everyheir check-opinions
```

Stdout

```text
Every Heir court check. Georgia only. Not legal advice.
rules 71a5502524f1  engine abcba4e7d000  mode: release (only eras with a recorded check)

Bell v. Carter, 138 Ga. 530 (1912), held-out set, predicted before the court's answer file was added
  deaths, under the rule eras:
    mary-a-carter  refused: survivorship_unclear x5
  answers revealed; rerun after the seal
    after the seal: the rules changed since sealing
    after the seal: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1911-09-07 laura-e-carter                    1/6       -   refused         - refused   [the court's own figure] (survivorship_unclear)
    1911-09-07 james-t-carter                    1/6       -   refused         - refused   [the court's own figure] (survivorship_unclear)
  family: refused

Brittain Bros. Co. v. Davis, 174 Ga. 1 (1931), held-out set, predicted before the court's answer file was added
  deaths, under the rule eras:
    jw-davis  refused: election_unknown
  answers revealed; rerun after the seal
    after the seal: the rules changed since sealing
    after the seal: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1927-03-18 mary-h-davis-widow                1/7       -   refused         0 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 jc-davis                          1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 wt-davis-petitioner               1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 davis-daughter-1                  1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 davis-daughter-2                  1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 davis-daughter-3                  1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 davis-daughter-4                  1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
  family: no decided figures

Frady v. Irvin, 245 Ga. 307 (1980), held-out set, predicted before the court's answer file was added
  deaths, under the rule eras:
    frady-decedent  settled under ga-1969-widow-takes
  answers revealed; rerun after the seal
    after the seal: the rules changed since sealing
    after the seal: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1972-01-01 frady-son                         1/6     1/6   matched       1/4 mismatched   [the court's own figure]
    1972-01-01 frady-widow                       2/3     2/3   matched       1/2 mismatched   [stated in the facts, not decided]
  family: matched

Gigger v. White, 277 Ga. 68 (2003), held-out set, predicted before the court's answer file was added
  deaths, under the rule eras:
    gigger-decedent  settled under ga-1985-ocga-53-4-2
  answers revealed; rerun after the seal
    after the seal: the rules changed since sealing
    after the seal: the engine changed since sealing
    after the seal: the sealed prediction deaths differs from the replay
    after the seal: the sealed prediction holdings_provisional differs from the replay
    after the seal: the sealed prediction holdings_after_last_death differs from the replay
    after the seal: the sealed prediction holdings_after_each_death differs from the replay
  figure                                    court   graph   verdict     equal split
    1990-12-11 gigger-husband                    1/4     1/4   matched         0 mismatched   [stated in the facts, not decided]
    1990-12-11 gigger-son                        1/4     1/4   matched       1/3 mismatched   [stated in the facts, not decided]
    1990-12-11 gigger-daughter-1                 1/4     1/4   matched       1/3 mismatched   [stated in the facts, not decided]
    1990-12-11 gigger-daughter-2                 1/4     1/4   matched       1/3 mismatched   [stated in the facts, not decided]
  family: no decided figures

Hughes v. Heard, 215 Ga. 156 (1959), held-out set, predicted before the court's answer file was added
  deaths, under the rule eras:
    tiskie-lindsey  refused: survivorship_unclear x3
  answers revealed; rerun after the seal
    after the seal: the rules changed since sealing
    after the seal: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1955-02-01 hughes-plaintiff-1                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
    1955-02-01 hughes-plaintiff-2                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
    1955-02-01 hughes-plaintiff-3                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
    1955-02-01 hughes-plaintiff-4                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
    1955-02-01 hughes-plaintiff-5                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
  family: no decided figures

Jones v. Alexander, 163 Ga. App. 278 (1982), held-out set, predicted before the court's answer file was added
  deaths, under the rule eras:
    mollie-nunnally    settled under ga-1863-widow-elects
    nunnally-daughter  refused: spouse_not_covered, election_unknown
  answers revealed; rerun after the seal
    after the seal: the rules changed since sealing
    after the seal: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1949-12-31 nunnally-daughter                 1/3     1/3   matched       1/7 mismatched   [the court's own figure]
    1952-02-18 nunnally-daughter-husband        1/15       -   refused         0 mismatched   [the court's own figure] (spouse_not_covered, election_unknown)
  family: refused

Payton v. Johnson, 228 Ga. 810 (1972), held-out set, predicted before the court's answer file was added
  deaths, under the rule eras:
    james-payton-sr  refused: survivorship_unclear
  answers revealed; rerun after the seal
    after the seal: the rules changed since sealing
    after the seal: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1949-12-31 rena-payton                       1/3       -   refused         - refused   [the court's own figure] (survivorship_unclear)
  family: refused

Reed v. Norman, 157 Ga. 183 (1924), development set, seen before the held-out freeze (rules/frozen.json)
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

Roach v. Roach, 285 Ga. 389 (2009), held-out set, predicted before the court's answer file was added
  deaths, under the rule eras:
    roach-decedent  settled under ga-ocga-53-2-1
  answers revealed; rerun after the seal
    after the seal: the rules changed since sealing
    after the seal: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1998-09-19 roach-child-1                     1/6     1/6   matched       1/6 matched   [the court's own figure]
  family: matched

development set: 1 family; figures a court decided: 9 of 9 matched, 0 mismatched, 0 refused; the equal split matched 0 of 9
  families matched 1, mismatched 0, refused 0, with no decided figure 0; other figures 0; left open by the court 0
Held-out test (engine 552ba1d7, sealed in 2da54fc): 3 of 7 court-decided figures matched, 0 mismatched, 4 refused
  refused figures by reason: survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1
  families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17; left open by the court 0
  recomputed from results/held-out-sealed.json and families/held-out-answers.json; the record is byte for byte the file committed at 2da54fc (git blob edb0e8639bc4)
Rerun with the current engine (after the seal): 8 families; figures a court decided: 3 of 7 matched, 0 mismatched, 4 refused (survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1); the equal split matched 1 of 7
  Same verdict on every court-decided figure as the sealed run: 3 of 7 matched, 0 mismatched, 4 refused.
  families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17; left open by the court 0
  After the seal, the engine (each change is listed in docs/CHANGES-AFTER-SEAL.md) and the rules changed, so the replay's deaths and holdings differ in detail from the sealed prediction. All 7 court-decided verdicts are the same.
  after the seal: the engine changed since sealing; the rules changed since sealing; the sealed prediction deaths differs from the replay; the sealed prediction holdings_after_each_death differs from the replay; the sealed prediction holdings_after_last_death differs from the replay; the sealed prediction holdings_provisional differs from the replay
```

## `everyheir holdings`

Show each tract's owners on a date and the statute lines behind their shares.

```bash
uv run --frozen everyheir holdings --family ID --asof YYYY-MM-DD [--development]
```

Reads the family and rules. It builds the graph in memory.

- Exit `0` means the command printed the owners (none when the family file records no holding).
- Exit `1` means a death on or before the date was refused: the record can't settle it. A refused death counts from the first day it could have happened, so this wins over 3.
- Exit `2` means the family id is unknown, or the arguments are invalid.
- Exit `3` means a death's date range includes the date (as_of_unclear), so no owners print.
- Exit `4` means the family file can't be used: it can't be read or doesn't parse, the loader refused it, a fact in it can't be entered, or a share along a path to an owner on the date doesn't fit in 64 bits. A share too small to write when a death settles refuses that death, so it is 1.
- Exit `5` means the date is before the family file's earliest record.

Observed exit `0`.

```bash
uv run --frozen everyheir holdings --family reed-v-norman --asof 1920-12-31
```

Stdout

```text
Every Heir holdings. Georgia only. Not legal advice.
Reed v. Norman, 157 Ga. 183 (1924)
rules 71a5502524f1  engine abcba4e7d000  mode: release (only eras with a recorded check)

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
  spouse-and-descendants (ga-1863-widow-elects): "If there are children, or those representing deceased chil- dren, the wife shall have a child's part, unless the shares exceed five in number, in which case the wife shall have one-fifth part of the estate. If the wife elects to take Her dower, she has no farther interest in the realty."
    https://archive.org/download/codeofstateofgeo1860clar/codeofstateofgeo1860clar_djvu.txt
  children-first-degree (ga-1863-widow-elects): "Children stand in the first degree from the intestate, and in- herit equally all property of every description, accounting for ad- vancements as hereinafter explained. Posthumous children stand upon the same footing with children in being upon all questions of inheritance. The lineal descendants of children stand in the place of their deceased parents ; and in all cases of inheritance from a lineal ancestor, the distribution is per stirpe and not per capita."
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

Georgia only. Not legal advice.
```

## `everyheir what-if`

Ask what one death would change, then roll back every change. Every line starts with `hypothetical:`. A death on or after 2027-01-01 is refused with `no_era`, because no rule era covers it yet. Earlier deaths in the family, and whether the person is a living owner, are checked first.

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
hypothetical: graph before 94 nodes 85 relationships, during 94 nodes 88 relationships, after 94 nodes 85 relationships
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
- Exit `2` means the relate CLI isn't on PATH, there's no such tract, or the arguments are bad.

Not run for this page: its per-operator timings change on every run, so its output can't be pasted exactly.

Help from `uv run --frozen everyheir explain --help`.

```text
usage: everyheir explain [-h] [--tract TRACT] [--asof ASOF]

options:
  -h, --help     show this help message and exit
  --tract TRACT  the tract id
  --asof ASOF    the date, YYYY-MM-DD
```

## `everyheir law-search`

Search the law by its own words on the committed store, then walk from each line to the shares that cite it and the owners whose land came down through those shares.

```bash
uv run --frozen everyheir law-search WORDS [--asof YYYY-MM-DD]
```

Reads `data/every-heir.rl` read-only. Without `--asof`, the owners are today's.

- Exit `0` means the lines, shares and owners were printed (none when no line holds the words).
- Exit `2` means the text holds no run of two or more letters or digits, Relate's full-text parser refused the words, or the arguments are bad.
- Exit `3` means a death's date range includes the date (`as_of_unclear`), named for the first tract by id that has one, as in `everyheir holdings`. Any shares still show, and no owners do.
- Exit `4` means the committed store or its family file can't be read, or Relate failed on the store.
- Exit `5` means the date is before the family file's earliest record, as in `everyheir holdings`.

Help from `uv run --frozen everyheir law-search --help`.

```text
usage: everyheir law-search [-h] [--asof ASOF] words

positional arguments:
  words        words to find in the quoted law: statute lines and the court
               lines the rules cite, such as wife

options:
  -h, --help   show this help message and exit
  --asof ASOF  the date for the owners, YYYY-MM-DD (today)
```

Observed exit `0`.

```bash
uv run --frozen everyheir law-search wife --asof 2026-12-05
```

Stdout

```text
Every Heir law search. Georgia only. Not legal advice.
the committed store data/every-heir.rl: Reed v. Norman, 157 Ga. 183 (1924)
words sent: wife

Code of 1863 § 2452(3) [spouse-and-descendants] in ga-1863-widow-elects
  source: https://archive.org/download/codeofstateofgeo1860clar/codeofstateofgeo1860clar_djvu.txt
  shares that cite this line, at deaths settled under ga-1863-widow-elects:
    jj-reed (J. J. Reed) to rachel-norman-reed (Rachel Norman Reed)  1/2
  owners on 2026-12-05 whose land passed through those shares:
    dj-norman  1/8  a son of Rachel Norman Reed by her first marriage
    grandchild-1  1/40  Pranthia Robinson
    grandchild-2  1/40  Fannie Middleton
    grandchild-3  1/40  Ruth Davis
    grandchild-4  1/40  Roland Reed
    grandchild-5  1/40  Norman Reed
    jb-norman  1/8  J. B. Norman
    jc-reed  1/8  J. C. Reed

  assumed: no sale or gift by an heir is recorded, and deeds are not read

13 more lines hold those words, and no share in this family cites them at a death over by 2026-12-05:
  Code of 1863 § 2452(2) [spouse-alone] in ga-1863-widow-elects
  Code of 1933 § 113-903(3) [spouse-and-descendants-1933] in ga-1863-widow-elects
  O.C.G.A. § 53-4-2(2) (1982). 1982 Official Code, read from search snippets of two printings. No page image. [one-fifth] in ga-1982-ocga-53-4-2
  O.C.G.A. § 53-4-2(2) (1982). 1982 Official Code, read from search snippets of two printings. No page image. [spouse-and-descendants] in ga-1982-ocga-53-4-2
  O.C.G.A. § 53-4-2(2) (1982). 1982 Official Code, read from search snippets of two printings. No page image. [five-shares] in ga-1982-ocga-53-4-2
  O.C.G.A. § 53-4-2(1) (1982). 1982 Official Code, read from search snippets of two printings. No page image. [spouse-alone] in ga-1982-ocga-53-4-2
  Code of 1933 § 113-903(3), as enacted by Ga. L. 1968, p. 1093 [spouse-and-descendants] in ga-1969-widow-takes
  O.C.G.A. § 53-4-3 (1982). 1982 Official Code, read from search snippets of two printings. No page image. [surviving-husband] in ga-1982-ocga-53-4-2
  Ga. L. 1985, p. 1258, Section 1 [amended-paragraphs] in ga-1985-ocga-53-4-2
  Code of 1933 § 113-903(1) [spouse-alone-1933] in ga-1863-widow-elects
  Code of 1933 § 113-903(1) [spouse-alone] in ga-1969-widow-takes
  Ga. L. 1985, p. 1258, Section 1 (O.C.G.A. § 53-4-2(1)) [spouse-alone] in ga-1985-ocga-53-4-2
  Ga. L. 1985, p. 1258, Section 1 (O.C.G.A. § 53-4-2(2)) [spouse-and-descendants] in ga-1985-ocga-53-4-2

Georgia only. Not legal advice.
```

## `everyheir route`

Show how the records link each owner of a tract on a date to its first holder, by the shortest route of child and marriage links.

```bash
uv run --frozen everyheir route [--tract TRACT] [--asof YYYY-MM-DD]
```

Reads `data/every-heir.rl` read-only. Without `--asof`, the owners are today's.

- Exit `0` means each owner and their route were printed.
- Exit `2` means there's no such tract in the committed store, or the arguments are bad.
- Exit `3` means a death's date range includes the date (`as_of_unclear`), as in `everyheir holdings`. No owners are printed.
- Exit `4` means the committed store or its family file can't be read, or Relate failed on the store.
- Exit `5` means the date is before the family file's earliest record, as in `everyheir holdings`.

Help from `uv run --frozen everyheir route --help`.

```text
usage: everyheir route [-h] [--tract TRACT] [--asof ASOF]

options:
  -h, --help     show this help message and exit
  --tract TRACT  the tract id
  --asof ASOF    the date for the owners, YYYY-MM-DD (today)
```

Observed exit `0`.

```bash
uv run --frozen everyheir route --asof 2026-12-05
```

Stdout

```text
Every Heir routes. Georgia only. Not legal advice.
the committed store data/every-heir.rl: Reed v. Norman, 157 Ga. 183 (1924)

owners of reed-premises on 2026-12-05, each linked to the first holder jj-reed:
  dj-norman  J. J. Reed, married to Rachel Norman Reed, parent of a son of Rachel Norman Reed by her first marriage
  grandchild-1  J. J. Reed, married to Rachel Norman Reed, parent of Elizabeth Norman Reed, parent of Pranthia Robinson
  grandchild-2  J. J. Reed, married to Rachel Norman Reed, parent of Elizabeth Norman Reed, parent of Fannie Middleton
  grandchild-3  J. J. Reed, married to Rachel Norman Reed, parent of Elizabeth Norman Reed, parent of Ruth Davis
  grandchild-4  J. J. Reed, married to Rachel Norman Reed, parent of Elizabeth Norman Reed, parent of Roland Reed
  grandchild-5  J. J. Reed, married to Rachel Norman Reed, parent of Elizabeth Norman Reed, parent of Norman Reed
  jb-norman  J. J. Reed, married to Rachel Norman Reed, parent of J. B. Norman
  jc-reed  J. J. Reed, parent of J. C. Reed
  shows one shortest route of recorded child and marriage links for each owner. Another route may be as short. It names no legal relationship, and it isn't why anyone holds a share: everyheir holdings shows that.

Georgia only. Not legal advice.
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

## `scripts/aura_proof.sh`

Push the court store to Neo4j or Aura and pull it back, or prove pull alone on a 415.

```bash
bash scripts/aura_proof.sh CREDS_FILE [--log FILE]
```

Reads `data/every-heir.rl`, the env file Aura gives you, `cypher/holdings.cypher` and `facts/FACTS.json`. Leaves the pushed graph on the instance, writes a log to a temp file and deletes its temp copies.

- Exit `0` means the pulled data and the holdings query on it match the committed store.
- Exit `1` means a relate step failed, or the pulled data or its answers differ.
- Exit `2` means the file is missing or has no `NEO4J_URI`, the relate CLI isn't on PATH, or the arguments are invalid.

Not run for this page: it writes to a Neo4j or Aura instance with that instance's own credentials.

Help from `bash scripts/aura_proof.sh --help`.

```text
usage: aura_proof.sh [-h] [--log LOG] creds

Push the court store's data to a Neo4j or Aura instance, pull it back, and
check the answers.

positional arguments:
  creds       the env file Aura gives you to download

options:
  -h, --help  show this help message and exit
  --log LOG   where to write the log (default: a temp file)
```

## `scripts/aura_proof.py`

The steps behind `scripts/aura_proof.sh`: copy, push, pull back and compare.

```bash
uv run --frozen python -I -B scripts/aura_proof.py CREDS_FILE [--log FILE]
```

Reads `data/every-heir.rl`, the env file Aura gives you, `cypher/holdings.cypher` and `facts/FACTS.json`. Leaves the pushed graph on the instance, writes a log to a temp file and deletes its temp copies.

- Exit `0` means the pulled data and the holdings query on it match the committed store.
- Exit `1` means a relate step failed, or the pulled data or its answers differ.
- Exit `2` means the file is missing or has no `NEO4J_URI`, the relate CLI isn't on PATH, or the arguments are invalid.

Not run for this page: it writes to a Neo4j or Aura instance with that instance's own credentials.

Help from `uv run --frozen python -I -B scripts/aura_proof.py --help`.

```text
usage: aura_proof.sh [-h] [--log LOG] creds

Push the court store's data to a Neo4j or Aura instance, pull it back, and
check the answers.

positional arguments:
  creds       the env file Aura gives you to download

options:
  -h, --help  show this help message and exit
  --log LOG   where to write the log (default: a temp file)
```

## `scripts/aura_rebuild.py`

Rebuild the store from the graph exported out of Aura, and check it holds the same data.

```bash
python3 -I scripts/aura_rebuild.py [EXPORT_JSON] [--store PATH]
```

Reads `results/aura-export-2026-12-05.json`, `data/every-heir.rl` read-only and `cypher/holdings.cypher`. Builds the rebuilt store in a temp folder and deletes it.

- Exit `0` means the export, the committed store and the rebuilt store agree.
- Exit `1` means a graph or a holdings row differs, or relate failed.
- Exit `2` means the export doesn't hold one row, or the arguments are invalid.

Observed exit `0`.

```bash
python3 -I scripts/aura_rebuild.py
```

Stdout

```text
PASS: the graph copied out of Aura rebuilds the committed store's data
the Aura export, the committed store and the rebuilt store hold the same 94 nodes and 97 relationships, each property with its value type
holdings on 1920-12-31: 8 rows, the same on both stores
holdings on 1923-01-27: 8 rows, the same on both stores
```

## `scripts/aura_seed.cypher`

The court store's data as one Cypher statement, for Neo4j or Aura when push can't reach.

```bash
Paste the whole file into the Aura Query tool, or run it with cypher-shell
```

Written by `scripts/write_aura_seed.py`. It merges each node on its `id` and each relationship on its endpoints, with no graph type, so a second run changes nothing.

- Exit `0` means every node and relationship was merged.

Not run for this page: it writes to a Neo4j or Aura instance.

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
court families store is current
court ontology is current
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
2 cited source(s) check out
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

The output omits the README match paths and the ledger rows. It shows `<count>` in place of each total. Run the command above to see the full output.

Stdout

```text
WIRED rows: <count> name their test, <count> say why no test can check them
```

## `scripts/data_unchanged.sh`

Check that nothing under `data/` differs from the commit.

```bash
bash scripts/data_unchanged.sh
```

Reads Git status for `data/`. CI runs it after the whole test suite.

- Exit `0` means `data/` matches the commit.
- Exit `1` means a file under `data/` changed, was deleted, or is new.

Observed exit `0`.

```bash
bash scripts/data_unchanged.sh
```

Stdout

```text
PASS: data/ matches the commit
```

## `scripts/e2e_shards_check.py`

Check that every browser-suite shard in a CI run ran its tests and passed.

```bash
uv run --frozen python -I -B scripts/e2e_shards_check.py JOBS_JSON SHARD_COUNT
```

Reads a GitHub Actions run's job list (`gh api .../jobs?filter=latest`). Each shard job must appear once, pass, and pass its browser suite step. public.yml's e2e check runs it.

- Exit `0` means every shard ran its browser suite and passed.
- Exit `1` means a shard is missing, listed twice, did not pass, or skipped its suite.
- Exit `2` means the arguments are invalid.

Not run for this page: it reads a CI run's job list from a file.

## `scripts/facts_freeze.py`

Record the fact values in `facts/FREEZE.json`, and check that they stay the same.

```bash
uv run --frozen python -I -B scripts/facts_freeze.py --record | --check [--root PATH] [--now ISO-8601]
```

With `--record`, writes `facts/FREEZE.json` from the committed `facts/FACTS.json`. With `--check`, reads both, and the `facts/FACTS.json` in Git at the commit `facts/FREEZE.json` names.

- Exit `0` means the values were recorded or match `facts/FREEZE.json`, or it isn't written yet.
- Exit `1` means a value changed, `facts/FREEZE.json` is wrong, or it's missing after the date.
- Exit `2` means the arguments are invalid.

Not run for this page: its answer depends on the date and on `facts/FREEZE.json`.

Help from `uv run --frozen python -I -B scripts/facts_freeze.py --help`.

```text
usage: facts_freeze.py [-h] (--record | --check) [--root ROOT] [--now NOW]

Record the fact values at a commit and check that they stay the same.

    python3 -I scripts/facts_freeze.py --record
    python3 -I scripts/facts_freeze.py --check

Commit facts/FREEZE.json alone next, so it names the commit whose facts it holds.
Checks compare each fact's value and allow changes to its provenance and description.

options:
  -h, --help   show this help message and exit
  --record
  --check
  --root ROOT
  --now NOW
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
usage: fetch_sources.py [-h] [--check] [--only [ONLY ...]]

Fetch the primary sources this project quotes, check their bytes, and write
the extracts.

options:
  -h, --help         show this help message and exit
  --check            compare with origin, write nothing
  --only [ONLY ...]  fetch only these source ids
```

## `scripts/freeze_rules.py`

Record a new rules hash and the reason for changing it.

```bash
uv run --frozen python -I -B scripts/freeze_rules.py "why the rules changed"
```

Writes the new hash and the reason to `rules/current.json` if the rules hash changed. The held-out seal's hash in `rules/frozen.json` never changes.

- Exit `0` means the command saved the new hash in `rules/current.json`, or the hash already matched.
- Exit `2` means the arguments are invalid.

Not run for this page: it can write `rules/current.json`.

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
Every Heir court check. Georgia only. Not legal advice.
rules 71a5502524f1  engine abcba4e7d000  mode: release (only eras with a recorded check)

Bell v. Carter, 138 Ga. 530 (1912), held-out set, predicted before the court's answer file was added
  deaths, under the rule eras:
    mary-a-carter  refused: survivorship_unclear x5
  answers revealed; rerun after the seal
    after the seal: the rules changed since sealing
    after the seal: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1911-09-07 laura-e-carter                    1/6       -   refused         - refused   [the court's own figure] (survivorship_unclear)
    1911-09-07 james-t-carter                    1/6       -   refused         - refused   [the court's own figure] (survivorship_unclear)
  family: refused

Brittain Bros. Co. v. Davis, 174 Ga. 1 (1931), held-out set, predicted before the court's answer file was added
  deaths, under the rule eras:
    jw-davis  refused: election_unknown
  answers revealed; rerun after the seal
    after the seal: the rules changed since sealing
    after the seal: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1927-03-18 mary-h-davis-widow                1/7       -   refused         0 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 jc-davis                          1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 wt-davis-petitioner               1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 davis-daughter-1                  1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 davis-daughter-2                  1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 davis-daughter-3                  1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
    1927-03-18 davis-daughter-4                  1/7       -   refused       1/6 mismatched   [claimed, not decided] (election_unknown)
  family: no decided figures

Frady v. Irvin, 245 Ga. 307 (1980), held-out set, predicted before the court's answer file was added
  deaths, under the rule eras:
    frady-decedent  settled under ga-1969-widow-takes
  answers revealed; rerun after the seal
    after the seal: the rules changed since sealing
    after the seal: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1972-01-01 frady-son                         1/6     1/6   matched       1/4 mismatched   [the court's own figure]
    1972-01-01 frady-widow                       2/3     2/3   matched       1/2 mismatched   [stated in the facts, not decided]
  family: matched

Gigger v. White, 277 Ga. 68 (2003), held-out set, predicted before the court's answer file was added
  deaths, under the rule eras:
    gigger-decedent  settled under ga-1985-ocga-53-4-2
  answers revealed; rerun after the seal
    after the seal: the rules changed since sealing
    after the seal: the engine changed since sealing
    after the seal: the sealed prediction deaths differs from the replay
    after the seal: the sealed prediction holdings_provisional differs from the replay
    after the seal: the sealed prediction holdings_after_last_death differs from the replay
    after the seal: the sealed prediction holdings_after_each_death differs from the replay
  figure                                    court   graph   verdict     equal split
    1990-12-11 gigger-husband                    1/4     1/4   matched         0 mismatched   [stated in the facts, not decided]
    1990-12-11 gigger-son                        1/4     1/4   matched       1/3 mismatched   [stated in the facts, not decided]
    1990-12-11 gigger-daughter-1                 1/4     1/4   matched       1/3 mismatched   [stated in the facts, not decided]
    1990-12-11 gigger-daughter-2                 1/4     1/4   matched       1/3 mismatched   [stated in the facts, not decided]
  family: no decided figures

Hughes v. Heard, 215 Ga. 156 (1959), held-out set, predicted before the court's answer file was added
  deaths, under the rule eras:
    tiskie-lindsey  refused: survivorship_unclear x3
  answers revealed; rerun after the seal
    after the seal: the rules changed since sealing
    after the seal: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1955-02-01 hughes-plaintiff-1                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
    1955-02-01 hughes-plaintiff-2                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
    1955-02-01 hughes-plaintiff-3                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
    1955-02-01 hughes-plaintiff-4                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
    1955-02-01 hughes-plaintiff-5                1/9       -   refused         - refused   [claimed, not decided] (survivorship_unclear)
  family: no decided figures

Jones v. Alexander, 163 Ga. App. 278 (1982), held-out set, predicted before the court's answer file was added
  deaths, under the rule eras:
    mollie-nunnally    settled under ga-1863-widow-elects
    nunnally-daughter  refused: spouse_not_covered, election_unknown
  answers revealed; rerun after the seal
    after the seal: the rules changed since sealing
    after the seal: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1949-12-31 nunnally-daughter                 1/3     1/3   matched       1/7 mismatched   [the court's own figure]
    1952-02-18 nunnally-daughter-husband        1/15       -   refused         0 mismatched   [the court's own figure] (spouse_not_covered, election_unknown)
  family: refused

Payton v. Johnson, 228 Ga. 810 (1972), held-out set, predicted before the court's answer file was added
  deaths, under the rule eras:
    james-payton-sr  refused: survivorship_unclear
  answers revealed; rerun after the seal
    after the seal: the rules changed since sealing
    after the seal: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1949-12-31 rena-payton                       1/3       -   refused         - refused   [the court's own figure] (survivorship_unclear)
  family: refused

Reed v. Norman, 157 Ga. 183 (1924), development set, seen before the held-out freeze (rules/frozen.json)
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

Roach v. Roach, 285 Ga. 389 (2009), held-out set, predicted before the court's answer file was added
  deaths, under the rule eras:
    roach-decedent  settled under ga-ocga-53-2-1
  answers revealed; rerun after the seal
    after the seal: the rules changed since sealing
    after the seal: the engine changed since sealing
  figure                                    court   graph   verdict     equal split
    1998-09-19 roach-child-1                     1/6     1/6   matched       1/6 matched   [the court's own figure]
  family: matched

development set: 1 family; figures a court decided: 9 of 9 matched, 0 mismatched, 0 refused; the equal split matched 0 of 9
  families matched 1, mismatched 0, refused 0, with no decided figure 0; other figures 0; left open by the court 0
Held-out test (engine 552ba1d7, sealed in 2da54fc): 3 of 7 court-decided figures matched, 0 mismatched, 4 refused
  refused figures by reason: survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1
  families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17; left open by the court 0
  recomputed from results/held-out-sealed.json and families/held-out-answers.json; the record is byte for byte the file committed at 2da54fc (git blob edb0e8639bc4)
Rerun with the current engine (after the seal): 8 families; figures a court decided: 3 of 7 matched, 0 mismatched, 4 refused (survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1); the equal split matched 1 of 7
  Same verdict on every court-decided figure as the sealed run: 3 of 7 matched, 0 mismatched, 4 refused.
  families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17; left open by the court 0
  After the seal, the engine (each change is listed in docs/CHANGES-AFTER-SEAL.md) and the rules changed, so the replay's deaths and holdings differ in detail from the sealed prediction. All 7 court-decided verdicts are the same.
  after the seal: the engine changed since sealing; the rules changed since sealing; the sealed prediction deaths differs from the replay; the sealed prediction holdings_after_each_death differs from the replay; the sealed prediction holdings_after_last_death differs from the replay; the sealed prediction holdings_provisional differs from the replay

J. C. Reed's row from the relate CLI, read-only on data/every-heir.rl:
{"owner":"jc-reed","name":"J. C. Reed","num":"5","den":"8","paths":2,"died_unsettled":false}
```

## `scripts/judge_monitor.py`

Check the live page and the README's links the way a judge would open them.

```bash
uv run --frozen python -I -B scripts/judge_monitor.py
```

Reads PAGE_URL, or the README's live demo line, and fetches the page and every README link. The project's own links fail on a temporary redirect, a 401 or a 403. Other sites' links are only noted. After 2026-12-18 it checks nothing.

- Exit `0` means every check passed, or the monitor has retired.
- Exit `1` means the page or one of the project's own links failed.

Not run for this page: it fetches the live page and the README's links.

## `scripts/judge_path_check.py`

Check what the quick start printed against the README.

```bash
uv run --frozen python -I -B scripts/judge_path_check.py OUTPUT_FILE
```

Reads the README and the file holding `bash scripts/judge-demo.sh`'s output. With the relate CLI on PATH, the output must end with the README's last lines.

- Exit `0` means the output holds the README's lines.
- Exit `1` means a README line is missing from the output.
- Exit `2` means the arguments are invalid.

Not run for this page: it reads a quick start's output from a file.

## `scripts/loopback_copy.py`

Copy the graph with relate pull and relate push over loopback HTTP, with no Neo4j.

```bash
uv run --frozen python -I -B scripts/loopback_copy.py
```

Serves a copy of `data/every-heir.rl` read-only on 127.0.0.1, pulls its passed-to subgraph, dry-runs a push into a second local server, pushes, and reads J. C. Reed's share back. Both servers stop before it exits. Needs the relate CLI 1.5.0.

- Exit `0` means every step passed.
- Exit `1` means a step failed, or the relate CLI is missing.
- Exit `2` means the arguments are invalid.

Not run for this page: it starts two local relate servers.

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

## `scripts/mcp_config.py`

Print both MCP server configs with absolute paths for this clone.

```bash
uv run --frozen python -I -B scripts/mcp_config.py
```

Checks that `data/every-heir.rl` exists and prints JSON to stdout.

- Exit `0` means the config was printed.
- Exit `1` means the store file is missing.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/mcp_config.py
```

The output shows `<repo>` in place of the absolute repo path.

Stdout

```text
{
  "mcpServers": {
    "every-heir": {
      "command": "relate",
      "args": [
        "serve",
        "--mcp",
        "stdio",
        "--read-only",
        "--database",
        "<repo>/data/every-heir.rl"
      ],
      "env": {
        "DO_NOT_TRACK": "1"
      }
    },
    "every-heir-entry": {
      "command": "uv",
      "args": [
        "run",
        "--directory",
        "<repo>",
        "everyheir",
        "mcp"
      ],
      "env": {
        "DO_NOT_TRACK": "1"
      }
    }
  }
}
```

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

## `scripts/publish_guard.py`

Check that a public repo carries the hackathon's topics.

```bash
uv run --frozen python -I -B scripts/publish_guard.py
```

Reads REPO_PRIVATE, GITHUB_REPOSITORY and GITHUB_TOKEN. Once the repo is public, it reads the repo's topics from the GitHub API.

- Exit `0` means the repo is private, or public with every required topic.
- Exit `1` means the repo is public without a required topic, or the topics couldn't be read.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/publish_guard.py
```

Stdout

```text
PASS: no REPO_PRIVATE given. CI passes it, and checks topics once public.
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
uv run --frozen python -I -B scripts/relate_footprint.py [ROOT] [--min N] [--list]
```

Reads tracked source files and the README.

- Exit `0` means it found files and met the feature floor.
- Exit `1` means it found too few files or features.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/relate_footprint.py
```

The output shows the first path for each feature in use. It omits line numbers, extra match counts and the file count. The command above shows the counts. Run `uv run --frozen python -I -B scripts/relate_footprint.py --list` to see every path and line number.

Stdout

```text
 1 yes embedded open: src/everyheir/engine.py
 2 yes CLI with JSON output: README.md
 3 yes committed single-file store: cypher/court/court_check.cypher
 4 yes constraints and indexes: cypher/store_constraints.cypher
 5 yes graph types (the ontology, applied): cypher/ontology_apply.cypher
 6 yes multi-hop and quantified paths: cypher/baseline_descendants.cypher
 7 yes path selectors and shortest paths: cypher/guard_add_child.cypher
 8 no  vector search: -
 9 yes full-text search: cypher/quote_text_index.cypher
10 no  hybrid retrieval: -
11 no  geospatial: -
12 yes temporal modelling: cypher/add_person.cypher
13 yes transactions: src/everyheir/engine.py
14 yes EXPLAIN and PROFILE shown to a user: src/everyheir/explain.py
15 yes MCP driven by an agent host: web/src/ui/JudgePage.tsx
16 yes agent skill: docs/try-it.md
17 yes Bolt or HTTP: docs/try-it.md
18 yes pull and push: docs/try-it.md
19 yes WASM in a page: web/src/engine/both-ways.ts
20 no  extensions: -
21 no  markdown vault: -
22 no  Arrow or pandas handoff: -
23 no  read-only follower: -
24 no  safe mode used on purpose: -
16 of 24 capability families on the judged path: 13 in code, 3 only in command lines in the README or docs/try-it.md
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
sha256 30b44884df2b4b47b2ed5e858e7ebb68f8c80d62a5ba4f0526c4ea3e5bc22e70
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

## `scripts/relate_issues.py`

Check the issues I filed on Relate in the docs against the list GitHub printed.

```bash
uv run --frozen python -I -B scripts/relate_issues.py [--check | --live | --write]
```

Reads `docs/relate-issues.json`, `docs/relate-notes.md` and the README. `--live` and `--write` also run `gh issue list`, and `--write` saves `docs/relate-issues.json`.

- Exit `0` means the docs match the saved list, or the list was saved.
- Exit `1` means the docs, the saved list or GitHub disagree.
- Exit `2` means the arguments are invalid.

Help from `uv run --frozen python -I -B scripts/relate_issues.py --help`.

```text
usage: relate_issues.py [-h] [--check | --live | --write]

The issues I filed on Relate, as GitHub lists them, and the docs that count
them.

options:
  -h, --help  show this help message and exit
  --check     check the docs (the default)
  --live      also compare the saved list to GitHub
  --write     read GitHub and save the list
```

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/relate_issues.py
```

Stdout

```text
relate issues: the docs match the 10 issues read on 2026-12-10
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

## `scripts/release_assets.py`

Pack the offline page, pinned Relate stores and Reed v. Norman worksheet for release.

```bash
uv run --frozen python -I -B scripts/release_assets.py --version VERSION --out DIR [--apk APK]
```

Run `npm --prefix web ci`, `npm --prefix web run build` and `npm --prefix web exec -- playwright install chromium` first. For v1.4.0, pass `--version v1.4.0 --out /tmp/every-heir-v1.4.0`. The output folder must be new or empty and outside the repo. The script rejects a missing `web/dist/index.html` or one older than any file under `web/src`. It serves the archived page on loopback, opens `#/worksheet?family=reed-v-norman`, waits for the verified shares, and prints to PDF with Playwright Chromium and the page's print styles. The script needs a host where Chromium can launch. The output has the `.rl` files and their original `data/` lines in `MANIFEST.sha256`. Use `shasum -a 256 -c SHA256SUMS` from the output folder to check the flat release files. A `.sha256` sidecar also checks each file listed there, and one checks `SHA256SUMS`. `--apk` includes an existing APK under its filename. Each output line gives the filename, byte count and SHA-256.

- Exit `0` means the assets and checksums were written.
- Exit `1` means an input or build check failed, or the worksheet or package could not be made.
- Exit `2` means the arguments are invalid.

Help from `uv run --frozen python -I -B scripts/release_assets.py --help`.

```text
usage: release_assets.py [-h] --version VERSION --out OUT [--apk APK]

Pack a fresh web build, pinned Relate stores and the Reed worksheet for
release.

options:
  -h, --help         show this help message and exit
  --version VERSION  release version, such as v1.4.0
  --out OUT          new or empty folder outside the repo
  --apk APK          APK to include using its existing filename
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

The file count varies by checkout. The output shows `<count>` in its place. Run the command above to see the count.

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
committed store data/every-heir.rl: 94 nodes, 97 relationships
copy opened for writing: 94 nodes, 97 relationships
after one CREATE inside the transaction: 95 nodes, 97 relationships
after rollback_transaction: 94 nodes, 97 relationships, no rollback-probe node
data/every-heir.rl SHA-256 unchanged and equal to data/MANIFEST.sha256
```

## `scripts/rules_coverage.py`

Check that each Georgia quote has an engine reference or a written reason.

```bash
uv run --frozen python -I -B scripts/rules_coverage.py [--write]
```

Reads the rules and engine source. Use `--write` to refresh applied entries in `rules/coverage.json` and keep written reasons.

- Exit `0` means all quotes are accounted for.
- Exit `1` means the coverage check failed.
- Exit `2` means the arguments are invalid.

## `scripts/serve_preview.py`

Serve the built page with the headers vercel.json sets, as the Docker preview does.

```bash
uv run --frozen python -I -B scripts/serve_preview.py [--directory DIR] [--bind ADDRESS] [--port PORT]
```

Reads the built page (`web/dist` by default) and `vercel.json`. Writes nothing.

- Exit `2` means the arguments are invalid.

Not run for this page: it serves until it's stopped.

Help from `uv run --frozen python -I -B scripts/serve_preview.py --help`.

```text
usage: serve_preview.py [-h] [--directory DIRECTORY] [--bind BIND]
                        [--port PORT]

Serve the built page for the Docker preview with the headers vercel.json sets.

options:
  -h, --help            show this help message and exit
  --directory DIRECTORY
  --bind BIND
  --port PORT
```

## `scripts/split_check.py`

Settle 1,000 generated families through the graph and compare each with a plain recursive split worked out without it.

```bash
uv run --frozen python -I -B scripts/split_check.py [--write | --check]
```

Reads the rules and the engine's Cypher. Use `--write` to record the result in `results/split-check.json`, or `--check` to compare the run with that record.

- Exit `0` means every family matched, and with `--check` the record is current.
- Exit `1` means a family didn't match, or the record is missing or stale.
- Exit `2` means the arguments are invalid.

Not run for this page: a run settles 1,000 families and takes a few minutes.

Help from `uv run --frozen python -I -B scripts/split_check.py --help`.

```text
usage: split_check.py [-h] [--write | --check]

Settle a pinned set of generated families through the graph and check each
against a plain

options:
  -h, --help  show this help message and exit
  --write     record the result in results/split-check.json
  --check     compare the result with results/split-check.json
```

## `scripts/state_courts.py`

Compare the figures that appellate opinions about land outside Georgia state with predictions sealed before those figures were added to the repo.

```bash
uv run --frozen python -I -B scripts/state_courts.py seal --answers-sha256 HEX | compare [--write] | replay
```

Reads `state-courts/` and the opinions its families quote. `seal` writes `state-courts/sealed.json` and `state-courts/answers.sha256`, and refuses once a seal or `state-courts/answers.json` exists. `compare` and `replay` refuse a family file that differs from the one the seal names, or that the seal doesn't list. `compare --write` writes `state-courts/comparison.json`. `replay` settles the families again on today's engine and writes nothing.

- Exit `0` means the step finished, and `replay` found nothing that differs from the seal.
- Exit `1` means a family, the seal or the answers can't be used, or `replay` found a family file or a prediction that differs from the seal.
- Exit `2` means the arguments are invalid.
- Exit `3` means `replay` found every sealed prediction again, but the engine or rules digest differs from the seal, so it's a rerun, not the sealed run.

Help from `uv run --frozen python -I -B scripts/state_courts.py --help`.

```text
usage: state_courts.py [-h] {seal,compare,replay} ...

positional arguments:
  {seal,compare,replay}
    seal                record the predictions before the answers
    compare             answer the revealed figures from the seal
    replay              check today's engine against the seal

options:
  -h, --help            show this help message and exit
```

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/state_courts.py compare
```

Stdout

```text
Every Heir court check outside Georgia, from the sealed predictions. Not legal advice.
  39e67th-v-bivins NY bivins-lexington-interest 2012-10-01 bivins-son: court 1/1, engine 1/1, matched [decided]
  hogan-v-kelly NY hogan-brooklyn-premises 1996-03-06 hogan-daughter: court 1/1, engine 1/1, matched [narrative]
  lcd-holding-v-powell-allen NY lcd-sterling-place 2017-03-16 lcd-child-deed+lcd-grandson-2007+lcd-grandson: court 1/2, engine 1/2, matched [claim]
  lcd-holding-v-powell-allen NY lcd-sterling-place 2017-04-01 lcd-defendant-1+lcd-defendant-2+lcd-defendant-3: court 1/2, engine 1/2, matched [claim]
  matter-of-woodson NY woodson-strauss-street 2005-08-17 woodson-child-1: court 1/5, engine 1/5, matched [narrative]
  matter-of-woodson NY woodson-strauss-street 2005-08-17 woodson-child-2: court 1/5, engine 1/5, matched [narrative]
  matter-of-woodson NY woodson-strauss-street 2005-08-17 woodson-child-3: court 1/5, engine 1/5, matched [narrative]
  matter-of-woodson NY woodson-strauss-street 2005-08-17 woodson-child-4: court 1/5, engine 1/5, matched [narrative]
  matter-of-woodson NY woodson-strauss-street 2005-08-17 woodson-child-5: court 1/5, engine 1/5, matched [narrative]
1 figure a court decided in 4 families: 1 matched, 0 mismatched, 0 refused; 8 other figures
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
sha256 30b44884df2b4b47b2ed5e858e7ebb68f8c80d62a5ba4f0526c4ea3e5bc22e70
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

## `scripts/verify_served.py`

Check that a deployment serves the expected text and has removed the old text.

```bash
uv run --frozen python -I -B scripts/verify_served.py URL --want STRING [--want STRING ...] --not STRING [--not STRING ...]
```

Use literal strings from the built HTML, JS or CSS for the main commit you expect. The script fetches the HTML and each same-origin script and stylesheet it references, including JS and CSS preload links. It prints the URL for each match. It requires HTTP 200, at least 500 bytes of page HTML and at least one nonempty JS asset. Use the final URL because redirects fail the check. The script writes nothing.

- Exit `0` means every wanted string was found and every forbidden string was absent.
- Exit `1` means a fetch, asset count or string check failed.
- Exit `2` means the arguments are invalid.

Help from `uv run --frozen python -I -B scripts/verify_served.py --help`.

```text
usage: verify_served.py [-h] --want WANT --not FORBIDDEN url

Check literal strings in a served page and its same-origin JS and CSS.

positional arguments:
  url              page URL to fetch

options:
  -h, --help       show this help message and exit
  --want WANT      required literal string
  --not FORBIDDEN  forbidden literal string
```

## `scripts/write_fact_sheet.py`

Write docs/fact-sheet.md: every number, count and named Relate primitive, with its proof.

```bash
uv run --frozen python -I -B scripts/write_fact_sheet.py [--check]
```

Reads `facts/FACTS.json`, `claims/claims.yml`, the README's CLAIMS list and the code. Writes `docs/fact-sheet.md`. With `--check`, writes nothing.

- Exit `0` means the page was written, or with --check it is current.
- Exit `1` means with --check, the page is stale.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/write_fact_sheet.py --check
```

Stdout

```text
docs/fact-sheet.md is current
```

## `scripts/verify.py`

Check the facts and the claims ledger with Python alone.

```bash
uv run --frozen python -I -B scripts/verify.py
```

Works out each fact in `facts/FACTS.json` again, checks `docs/FACTS.md` and the README's results, lookup and store blocks against it, and runs the ledger checks in `scripts/claims_grep.py` on each row of `claims/claims.yml`. It runs none of the tests the rows name. Changes no tracked file.

- Exit `0` means every fact and claim held.
- Exit `1` means a fact or claim failed, or the committed store is missing or changed.
- Exit `2` means the arguments are invalid.

Not run for this page: it prints one line for each published fact and claims row.

## `scripts/write_aura_seed.py`

Build the Aura seed: the court store's data as one Cypher statement.

```bash
uv run --frozen python -I -B scripts/write_aura_seed.py [--check]
```

Reads `data/every-heir.rl` read-only and writes `scripts/aura_seed.cypher`. With `--check`, it compares the file.

- Exit `0` means the seed was written or matched.
- Exit `1` means the seed is stale.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B scripts/write_aura_seed.py --check
```

Stdout

```text
scripts/aura_seed.cypher is current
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
  "output": "development set: 1 family; figures a court decided: 9 of 9 matched, 0 mismatched, 0 refused; the equal split matched 0 of 9\n  families matched 1, mismatched 0, refused 0, with no decided figure 0; other figures 0; left open by the court 0\nHeld-out test (engine 552ba1d7, sealed in 2da54fc): 3 of 7 court-decided figures matched, 0 mismatched, 4 refused\n  refused figures by reason: survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1\n  families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17; left open by the court 0\n  recomputed from results/held-out-sealed.json and families/held-out-answers.json; the record is byte for byte the file committed at 2da54fc (git blob edb0e8639bc4)\nRerun with the current engine (after the seal): 8 families; figures a court decided: 3 of 7 matched, 0 mismatched, 4 refused (survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1); the equal split matched 1 of 7\n  Same verdict on every court-decided figure as the sealed run: 3 of 7 matched, 0 mismatched, 4 refused.\n  families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17; left open by the court 0\n  After the seal, the engine (each change is listed in docs/CHANGES-AFTER-SEAL.md) and the rules changed, so the replay's deaths and holdings differ in detail from the sealed prediction. All 7 court-decided verdicts are the same.\n  after the seal: the engine changed since sealing; the rules changed since sealing; the sealed prediction deaths differs from the replay; the sealed prediction holdings_after_each_death differs from the replay; the sealed prediction holdings_after_last_death differs from the replay; the sealed prediction holdings_provisional differs from the replay\n",
  "cases": [
    {
      "cite": "Bell v. Carter, 138 Ga. 530 (1912)",
      "url": "https://static.case.law/ga/138/cases/0530-01.json",
      "verdict": "refused",
      "figures": [
        {
          "label": "the court's own figure",
          "owners": [
            "Laura E. Carter"
          ],
          "owner_ids": [
            "laura-e-carter"
          ],
          "tract": "carter-152-acres",
          "as_of": "1911-09-07",
          "ambiguous": false,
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
          "owners": [
            "James T. Carter"
          ],
          "owner_ids": [
            "james-t-carter"
          ],
          "tract": "carter-152-acres",
          "as_of": "1911-09-07",
          "ambiguous": false,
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
          "owners": [
            "the widow of J. W. Davis"
          ],
          "owner_ids": [
            "mary-h-davis-widow"
          ],
          "tract": "davis-half-interest",
          "as_of": "1927-03-18",
          "ambiguous": false,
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
          "owners": [
            "a son of J. W. Davis (grantor to the defendant)"
          ],
          "owner_ids": [
            "jc-davis"
          ],
          "tract": "davis-half-interest",
          "as_of": "1927-03-18",
          "ambiguous": false,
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
          "owners": [
            "a son of J. W. Davis (the petitioner)"
          ],
          "owner_ids": [
            "wt-davis-petitioner"
          ],
          "tract": "davis-half-interest",
          "as_of": "1927-03-18",
          "ambiguous": false,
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
          "owners": [
            "a daughter of J. W. Davis (not named, 1 of 4)"
          ],
          "owner_ids": [
            "davis-daughter-1"
          ],
          "tract": "davis-half-interest",
          "as_of": "1927-03-18",
          "ambiguous": false,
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
          "owners": [
            "a daughter of J. W. Davis (not named, 2 of 4)"
          ],
          "owner_ids": [
            "davis-daughter-2"
          ],
          "tract": "davis-half-interest",
          "as_of": "1927-03-18",
          "ambiguous": false,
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
          "owners": [
            "a daughter of J. W. Davis (not named, 3 of 4)"
          ],
          "owner_ids": [
            "davis-daughter-3"
          ],
          "tract": "davis-half-interest",
          "as_of": "1927-03-18",
          "ambiguous": false,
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
          "owners": [
            "a daughter of J. W. Davis (not named, 4 of 4)"
          ],
          "owner_ids": [
            "davis-daughter-4"
          ],
          "tract": "davis-half-interest",
          "as_of": "1927-03-18",
          "ambiguous": false,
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
          "owners": [
            "his son (the appellant who claimed by inheritance)"
          ],
          "owner_ids": [
            "frady-son"
          ],
          "tract": "bertie-green-place",
          "as_of": "1972-01-01",
          "ambiguous": false,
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
          "owners": [
            "his widow"
          ],
          "owner_ids": [
            "frady-widow"
          ],
          "tract": "bertie-green-place",
          "as_of": "1972-01-01",
          "ambiguous": false,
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
          "owners": [
            "her husband (stepfather of her children)"
          ],
          "owner_ids": [
            "gigger-husband"
          ],
          "tract": "dekalb-house-and-land",
          "as_of": "1990-12-11",
          "ambiguous": false,
          "quote": "each of her heirs at law acquired an undivided one-fourth interest in the property.",
          "court": "1/4",
          "graph": "1/4",
          "verdict": "matched",
          "codes": [],
          "equal_split": "0/1",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "stated in the facts, not decided",
          "owners": [
            "a son of the decedent (appellant)"
          ],
          "owner_ids": [
            "gigger-son"
          ],
          "tract": "dekalb-house-and-land",
          "as_of": "1990-12-11",
          "ambiguous": false,
          "quote": "each of her heirs at law acquired an undivided one-fourth interest in the property.",
          "court": "1/4",
          "graph": "1/4",
          "verdict": "matched",
          "codes": [],
          "equal_split": "1/3",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "stated in the facts, not decided",
          "owners": [
            "a daughter of the decedent (appellant, 1 of 2)"
          ],
          "owner_ids": [
            "gigger-daughter-1"
          ],
          "tract": "dekalb-house-and-land",
          "as_of": "1990-12-11",
          "ambiguous": false,
          "quote": "each of her heirs at law acquired an undivided one-fourth interest in the property.",
          "court": "1/4",
          "graph": "1/4",
          "verdict": "matched",
          "codes": [],
          "equal_split": "1/3",
          "equal_split_verdict": "mismatched"
        },
        {
          "label": "stated in the facts, not decided",
          "owners": [
            "a daughter of the decedent (appellant, 2 of 2)"
          ],
          "owner_ids": [
            "gigger-daughter-2"
          ],
          "tract": "dekalb-house-and-land",
          "as_of": "1990-12-11",
          "ambiguous": false,
          "quote": "each of her heirs at law acquired an undivided one-fourth interest in the property.",
          "court": "1/4",
          "graph": "1/4",
          "verdict": "matched",
          "codes": [],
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
          "owners": [
            "a daughter of Tiskie Lindsey (the first-named plaintiff)"
          ],
          "owner_ids": [
            "hughes-plaintiff-1"
          ],
          "tract": "fulton-county-10-acres",
          "as_of": "1955-02-01",
          "ambiguous": false,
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
          "owners": [
            "a child of Tiskie Lindsey (plaintiff, not named, 2 of 5)"
          ],
          "owner_ids": [
            "hughes-plaintiff-2"
          ],
          "tract": "fulton-county-10-acres",
          "as_of": "1955-02-01",
          "ambiguous": false,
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
          "owners": [
            "a child of Tiskie Lindsey (plaintiff, not named, 3 of 5)"
          ],
          "owner_ids": [
            "hughes-plaintiff-3"
          ],
          "tract": "fulton-county-10-acres",
          "as_of": "1955-02-01",
          "ambiguous": false,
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
          "owners": [
            "a child of Tiskie Lindsey (plaintiff, not named, 4 of 5)"
          ],
          "owner_ids": [
            "hughes-plaintiff-4"
          ],
          "tract": "fulton-county-10-acres",
          "as_of": "1955-02-01",
          "ambiguous": false,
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
          "owners": [
            "a child of Tiskie Lindsey (plaintiff, not named, 5 of 5)"
          ],
          "owner_ids": [
            "hughes-plaintiff-5"
          ],
          "tract": "fulton-county-10-acres",
          "as_of": "1955-02-01",
          "ambiguous": false,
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
          "owners": [
            "a daughter of Mollie Nunnally (the wife who died in 1950)"
          ],
          "owner_ids": [
            "nunnally-daughter"
          ],
          "tract": "polk-county-land",
          "as_of": "1949-12-31",
          "ambiguous": false,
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
          "owners": [
            "the husband of that daughter (grantor to B. M. Jones)"
          ],
          "owner_ids": [
            "nunnally-daughter-husband"
          ],
          "tract": "polk-county-land",
          "as_of": "1952-02-18",
          "ambiguous": false,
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
          "owners": [
            "Rena Payton"
          ],
          "owner_ids": [
            "rena-payton"
          ],
          "tract": "bibb-county-farm",
          "as_of": "1949-12-31",
          "ambiguous": false,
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
          "owners": [
            "J. B. Norman"
          ],
          "owner_ids": [
            "jb-norman"
          ],
          "tract": "reed-premises",
          "as_of": "1923-01-27",
          "ambiguous": false,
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
          "owners": [
            "a son of Rachel Norman Reed by her first marriage"
          ],
          "owner_ids": [
            "dj-norman"
          ],
          "tract": "reed-premises",
          "as_of": "1923-01-27",
          "ambiguous": false,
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
          "owners": [
            "Pranthia Robinson"
          ],
          "owner_ids": [
            "grandchild-1"
          ],
          "tract": "reed-premises",
          "as_of": "1923-01-27",
          "ambiguous": false,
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
          "owners": [
            "Fannie Middleton"
          ],
          "owner_ids": [
            "grandchild-2"
          ],
          "tract": "reed-premises",
          "as_of": "1923-01-27",
          "ambiguous": false,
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
          "owners": [
            "Ruth Davis"
          ],
          "owner_ids": [
            "grandchild-3"
          ],
          "tract": "reed-premises",
          "as_of": "1923-01-27",
          "ambiguous": false,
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
          "owners": [
            "Roland Reed"
          ],
          "owner_ids": [
            "grandchild-4"
          ],
          "tract": "reed-premises",
          "as_of": "1923-01-27",
          "ambiguous": false,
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
          "owners": [
            "Norman Reed"
          ],
          "owner_ids": [
            "grandchild-5"
          ],
          "tract": "reed-premises",
          "as_of": "1923-01-27",
          "ambiguous": false,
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
          "owners": [
            "J. C. Reed"
          ],
          "owner_ids": [
            "jc-reed"
          ],
          "tract": "reed-premises",
          "as_of": "1923-01-27",
          "ambiguous": false,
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
          "owners": [
            "J. B. Norman",
            "a son of Rachel Norman Reed by her first marriage",
            "Pranthia Robinson",
            "Fannie Middleton",
            "Ruth Davis",
            "Roland Reed",
            "Norman Reed"
          ],
          "owner_ids": [
            "jb-norman",
            "dj-norman",
            "grandchild-1",
            "grandchild-2",
            "grandchild-3",
            "grandchild-4",
            "grandchild-5"
          ],
          "tract": "reed-premises",
          "as_of": "1923-01-27",
          "ambiguous": false,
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
          "owners": [
            "his son who signed the December 1993 deed"
          ],
          "owner_ids": [
            "roach-child-1"
          ],
          "tract": "floyd-county-tract",
          "as_of": "1998-09-19",
          "ambiguous": true,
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

## `web/scripts/generate-state-checks.py`

Read the Python release checks and write the state rules for the browser.

```bash
uv run --frozen python -I -B web/scripts/generate-state-checks.py [--check]
```

Writes `web/src/engine/state-checks.json`, `state-inputs.json`, `state-release.json` and `state-worked-example.json`. With `--check`, it compares the files.

- Exit `0` means the files were written or matched.
- Exit `1` means a file is stale.
- Exit `2` means the arguments are invalid.

Observed exit `0`.

```bash
uv run --frozen python -I -B web/scripts/generate-state-checks.py --check
```

Stdout was empty.

## `web/scripts/generate-us-map.py`

Build the worked example's state map from the Census state boundaries.

```bash
uv run --frozen python -I -B web/scripts/generate-us-map.py [--check] [--input FILE]
```

Downloads us-atlas 3.0.1, or reads it from `FILE`, and checks its SHA-256. Writes `web/public/us-states.json`. With `--check`, it compares the file.

- Exit `0` means the file was written or matched.
- Exit `1` means the file is stale, or the package couldn't be read or failed its SHA-256 check.
- Exit `2` means the arguments are invalid.

Not run for this page: it downloads the us-atlas package from the npm registry.

## `web/scripts/left-out-lines.py`

Print the CLI's took-nothing lines for each settled court death, for the web's test.

```bash
uv run --frozen python -I -B web/scripts/left-out-lines.py [--check]
```

Prints JSON to stdout. Redirect it to `web/tests/fixtures/left-out.json` to update the fixture. With `--check`, it compares that file.

- Exit `0` means the lines were printed or matched.
- Exit `1` means the fixture is stale.
- Exit `2` means the arguments are invalid.

Help from `uv run --frozen python -I -B web/scripts/left-out-lines.py --help`.

```text
usage: left-out-lines.py [-h] [--check]

Print the CLI's took-nothing lines for every settled court death as JSON.

options:
  -h, --help  show this help message and exit
  --check     fail if the committed fixture differs
```

Observed exit `0`.

```bash
uv run --frozen python -I -B web/scripts/left-out-lines.py --check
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

## `web/scripts/reed-gedcom.py`

Write the web page's sample GEDCOM file from the Reed v. Norman export.

```bash
uv run --frozen python -I -B web/scripts/reed-gedcom.py [--check]
```

Writes `web/src/gedcom/sample/reed-v-norman.ged`. With `--check`, it compares the file.

- Exit `0` means the file was written or matched.
- Exit `1` means the file is stale.
- Exit `2` means the arguments are invalid.

Help from `uv run --frozen python -I -B web/scripts/reed-gedcom.py --help`.

```text
usage: reed-gedcom.py [-h] [--check]

The web page's sample GEDCOM file, made from the Reed v. Norman court family.

options:
  -h, --help  show this help message and exit
  --check     fail if the committed file differs
```

Observed exit `0`.

```bash
uv run --frozen python -I -B web/scripts/reed-gedcom.py --check
```

Stdout was empty.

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
  "sha256": "30b44884df2b4b47b2ed5e858e7ebb68f8c80d62a5ba4f0526c4ea3e5bc22e70",
  "constraints": 100
}
```
