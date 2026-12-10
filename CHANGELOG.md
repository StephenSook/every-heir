# Changelog

One entry per change: what changed, why, and how it was checked.

## 2026-12-02

### Python package with Relate pinned to 1.5.0, and the CI checks

- What: `pyproject.toml` and `uv.lock` (relate-db==1.5.0, pytest, ruff, mypy, hypothesis), the
  `everyheir` package, a test that fails on any other Relate version, and one CI job that runs
  lint, format check, types, tests, the version assert, a no-AI-attribution history check, a
  private-research path guard and a full-history secret scan. `scripts/ci_local.sh` runs the same
  steps locally, each on its own exit code.
- Why: every later change needs the same gate, and the judged path must run on Relate 1.5.0 only.
- Reused earlier code: `scripts/no_ai_trailers.sh`, `scripts/research_leak_guard.sh` and
  `scripts/relate_version_assert.py` come from my own submission kit for this hackathon (type hints
  added to the version assert).
- Checked: `scripts/ci_local.sh` exit 0 (sync, lint, format, types, tests, version, trailers,
  leak guard, gitleaks each exit 0).

### Primary sources, fetched from their origin with a content check

- What: `sources/manifest.json` names each source (URL, license, kind, SHA-256 of the downloaded
  bytes). `scripts/fetch_sources.py` downloads each one, checks it is the expected kind of document
  (never the HTTP status alone), and writes the committed copies: three extracts of O.C.G.A. Title
  53 release 85 (the Chapter 2 editor's note, section 53-2-1, and the Code Commission comment) and
  the Caselaw Access Project JSON of *Reed v. Norman*, 157 Ga. 183 (1924). Both sources are CC0.
- Why: every rule and every court fact in this repo is a verbatim quote, and a quote is only worth
  something if the bytes it is checked against are pinned. Committing the small public-domain
  extracts lets CI grep every quote itself.
- Checked: `fetch_sources.py` exit 0; `fetch_sources.py --check` re-downloads and reports no drift.

### Rule eras that prove themselves from their quotes, and a frozen rules hash

- What: `rules/georgia.json` holds two eras. `ga-ocga-53-2-1` (deaths from 1998-01-01 to
  2022-07-01) carries five verbatim quotes from the committed statute extracts, and every
  parameter the engine uses (start date, spouse mode, the one-third floor, no election, who counts
  as a spouse, per stirpes) names the quote that states it. `ga-before-1998` has no quotes yet, so
  it is unverified and every death in it will be refused. `src/everyheir/quotes.py` finds a quote
  verbatim (whitespace collapsed, nothing else forgiven) after checking the source file's SHA-256
  against the manifest. `src/everyheir/rules.py` computes each era's verified flag from those
  checks every time the rules load; there is no hand-set flag. `rules/frozen.json` records the
  rules hash; a test fails if the rules change without a deliberate re-freeze.
- Why: the council found the prototype marked a rule era verified only for one test. Here an era
  cannot be verified unless its own quotes are in a primary source. A court opinion cannot verify a
  rule, only a statute or session law can.
- Reused earlier code: the normalise-then-find shape of `quotes.py` follows my Curtail project's
  `scripts/verify_backtest_quotes.py`.
- The 2022-07-01 end date is a limit of what was read (Code release 85, dated 2022.07), not a
  change in the law. Later deaths are refused until a later release is checked.
- Checked: `tests/test_rules.py` 10 passed, including the controls: a quote edited from
  "one-third" to "one-fourth" is not found; a parameter its quote does not state, or with no
  evidence, unverifies the era; an edited source file fails its SHA-256 check.

### Each era must quote the line behind every kind of share

- What: `verify_era` now also requires three quote ids in every era that has a spouse rule:
  `spouse-and-descendants`, `spouse-alone` and `children-first-degree`.
- Why: the engine cites one of these on every share it writes. An era missing one would let a
  share go out with no statute line beside it.
- Checked: `tests/test_rules.py` 13 passed; the new test removes each of the three quotes in turn
  and sees the era go unverified.

### Wrap a long test decorator line

- What: `ruff format` on `tests/test_rules.py`.
- Why: the previous commit (08977c3) was pushed with one line over 100 characters, so its lint and
  format checks fail. This commit fixes it forward.
- Checked: full local CI mirror on a clean worktree of this commit exits 0 before the push.

### Settle one death per transaction under the verified rule era, or refuse with a reason

- What: `src/everyheir/engine.py` and the shared Cypher files under `cypher/` (schema, family
  entry, guards, the death context, spouses, descendants, writing shares, re-summing them).
  Each death runs in one Relate transaction: read the era whose dates contain the whole death
  date range, read the spouses and every descendant reached through people who died first,
  split the estate with exact fractions, write `PASSED_TO` edges that each name the statute line
  they rest on, re-sum them in Cypher, and commit only on exactly 1. Dates are ranges
  (`died_from`/`died_to`, `born_from`/`born_to`, `alive_on`), so an uncertain date can refuse
  instead of guessing.
- Refusals (each writes nothing): an unverified era, a death range crossing eras or past the
  last checked Code release, no death date, survivorship the record does not show (including the
  same day and within 120 hours), a posthumous child, a birth range overlapping the death, two
  surviving spouses, a descendant by two lines, no spouse and no surviving line, no spouse and
  every child dead first, a widower where the era covers widows only, an unknown widow's
  election, dower, settling twice, and shares that do not sum to 1. On entry: a cycle (checked
  with `EXISTS { MATCH ANY SHORTEST ... }`), a child born before a parent, a duplicate id (the
  uniqueness constraint is created after the graph type), and a date range written backwards.
- Fixes the two prototype defects named in the council review: an unknown election now refuses
  (the prototype's spouse query let `elected IS NULL` through as a child's part), and an era is
  usable only when its quotes verify.
- Checked: 41 engine, election and property tests pass, with the 14 rules and version tests
  (55 in all). The property test settles 60 random family trees through Relate and compares each
  to a plain recursive split of the generated tree. Six hand mutations (no spouse floor, no
  re-sum after the write, no predeceased filter on descendants, no 120-hour margin for spouses,
  no born-after check, no cycle guard) each turn at least one test red. Two of them survived the
  first round; the tests that kill them were added.

### Who owns the land on a given day

- What: `Graph.add_holding` and `Graph.holdings(tract, as_of)`, with `cypher/holdings.cypher`.
  It follows `PASSED_TO` from each original holder through every death certainly over by the
  date, multiplies the fractions along each path, and adds up paths that end at the same person.
  A person whose death date range contains the date is listed as unclear, an owner who died
  with no settlement is flagged, and the total must equal what was originally held or it raises.
- Why: the point of replaying the deaths in order is the answer on a given day.
- Checked: `tests/test_holdings.py` 5 passed: before any death, after the first, after the
  second, a date inside a death range, and an unsettled death. Full suite 60 passed.

### A green verdict read from GitHub's record for the exact SHA

- What: `scripts/main_green.py <sha> [--runs N]`. It reads the SHA's check-runs and workflow runs
  through `gh api`. Green needs a push-event CI run for that SHA, at least one CI check-run per
  job per expected run (the job names are read from `ci.yml`), and every one completed with
  success. Check-runs from other workflows are ignored.
- Why: a watch command can exit 0 on a failure, a list can return an older commit's run, and an
  empty list of failures also means nothing ran.
- Checked: `tests/test_main_green.py` 7 passed (blank record, short count, failure, in progress,
  PR checks only against a two-run floor, an ignored cron failure, job names from the real
  workflow). Against real commits: 08977c3 (the known red one) exits 1 NOT GREEN; 46dc8ff,
  d8bd600 and e99de08 exit 0 GREEN.

### Pin the CI actions and uv, add `make ci`, and test that the local gate mirrors CI

- What: `actions/checkout` and `astral-sh/setup-uv` pinned to commit SHAs; uv pinned to 0.11.17;
  a `Makefile` whose `ci` target runs `scripts/ci_local.sh`; `tests/test_ci_config.py` checks that
  the local gate runs the same commands as `ci.yml` in the same order, that both scan the full
  history with the same gitleaks arguments, that every job runs on `ubuntu-24.04`, and that every
  action is pinned to a commit.
- Why: a moving runner image or action tag can turn a frozen repo red during judging, and a
  local gate that drifts from CI lets a commit pass here and fail there.
- Minutes: the first two CI runs took 17 s and 18 s of wall time for one job each, so about one
  billed Linux minute per push. The heavy job (browser e2e, judge path) is added when those
  checks exist, and then runs on the batch PR and on main only.
- Checked: 5 passed; four planted violations (`ubuntu-latest`, an unpinned `@v4`, a step dropped
  from the local gate, a CI command changed) each fail one test.

### Widen the leak guard and run every guard's self-test in the suite

- What: `scripts/research_leak_guard.sh` now also fails on raw logs (`*.log`, `*.err`, and
  `*.jsonl` anywhere except `eval/records/`), home-folder paths, email addresses (except the
  reserved `example.` domains), phone numbers, and a mock switch under `src/`, `cypher/` or
  `scripts/`. It skips its own file through a git pathspec. `tests/test_guards.py` runs the
  `--selftest` of the leak guard, the no-attribution check and the version assert, and checks
  that the leak guard walked at least 40 files on this repo.
- Why: a clean secret scan is not a privacy check, and a guard that never fails in front of you
  has not been shown to work. Before this, CI ran the guards but never their self-tests.
- Checked: the leak guard passes on this repo (49 files); its self-test plants eight violations
  (a research folder, a vault reference in the index, a `.log`, a stray `.jsonl`, a home path, an
  email, a phone number, a mock switch) and sees each one reported, while an `example.invalid`
  address and `eval/records/*.jsonl` pass. 4 passed.

### `.env.example` matches the code's real environment reads, both ways

- What: `tests/test_env_parity.py` finds every environment read in shipped code (`os.environ`,
  `os.getenv`, `process.env`, `import.meta.env`) and compares with `.env.example`. A read that is
  not listed fails; a listed key nothing reads fails unless it is named as not built yet with a
  reason (`ANTHROPIC_API_KEY`, for the model test), and that entry fails as stale the moment code
  reads it.
- Why: a template that advertises keys nothing uses, or omits one the code needs, is a claim
  that drifted.
- Checked: 4 passed; three planted violations (an unlisted read, a stale not-built entry, an
  unused key) each fail.

### Quote the start date from the statute itself, O.C.G.A. 53-1-1(b)

- What: the `effective-date` quote of the 53-2-1 era now comes from a new statute-only extract,
  `sources/ocga/r85/53-1-1.txt`, and reads "Except as otherwise provided by law, the provisions
  contained in this chapter and Chapters 2 through 11 of this title shall be effective on
  January 1, 1998; ...". Each quote also carries its subsection cite. The extractor now requires
  every anchor and every cut marker to occur exactly once, can start after a section's heading
  (a catchline is an editor's label, not the law) and can stop before "History.". The 53-2-1
  extract was re-cut that way. `scripts/freeze_rules.py "reason"` re-freezes the rules hash and
  keeps the earlier freeze and its reason on record; the rules were re-frozen with it.
- Why: an independent cross-check against a second copy of the Code found the old quote was an
  editor's note printed in the Code file ("This chapter was effective January 1, 1998, to the
  extent that ..."), not statute text. The other four quotes matched 53-2-1(c)(1), (c)(1), (c)(3)
  and (b)(1) exactly.
- Checked: `fetch_sources.py` re-downloaded the origin (bytes unchanged, SHA-256 d9080f49...) and
  rewrote the extracts; `tests/test_fetch_sources.py` 5 passed (catchline dropped, History cut,
  a missing or repeated anchor fails, a missing or repeated cut marker fails); the era still
  verifies; full local gate exit 0.

### An annotation can never count as statute text

- What: every file in `sources/manifest.json` now names its span: `statute`, `annotation` (an
  editor's note or a Code Commission comment) or `opinion`. A rule era's quote must come from a
  `statute` span or the era is unverified. The manifest loader refuses an unknown span.
- Why: the Code file prints editor's notes beside the law, and one of them had been quoted as
  if it were the law.
- Checked: `tests/test_rules.py` 15 passed. The new tests quote the chapter's editor's note into
  the era and see it go unverified, and check that every source file names a valid span. Full
  local gate exit 0.

### Person checks on a rule era, and a release path that needs them

- What: an era can carry `person_checks`. Each one names who checked, when, how, the words
  behind it (the checker's own, or the delegating person's), which quotes it covers, and a
  SHA-256 of those quotes' id, file and text (each part length-prefixed). An era is
  person-checked only when every quote is covered by a check whose digest still matches. The
  engine's default (release) mode refuses an era that is not person-checked
  (`not_person_checked`). `Graph.new(development=True)` runs a machine-verified era anyway, and
  every settlement now says whether its era was person-checked. `scripts/record_person_check.py`
  records a check.
- Recorded for `ga-ocga-53-2-1`, words verbatim as relayed by the orchestrator session:
  (1) "Claude orchestrator (delegated by Stephen)", delegation words "Do this yourself. Have
  confidence in yourself.", an independent cross-check of all five quotes against a second copy
  of the Code; (2) "Stephen Sookra", words "oh i also read them and they were good", covering
  the four 53-2-1 quotes and not the replacement start-date quote. The rules were re-frozen with
  that reason.
- Why: a machine can prove a quote is in the file. It cannot prove the quote is the right
  sentence for the rule it supports, and agents have fabricated before.
- Checked: 96 passed. New tests: the current era is person-checked; an uncovered quote, a
  digest from other text, or a check missing its date each leave the era unchecked; the digest
  separates ("ab","c") from ("a","bc"); release refuses an unchecked era, development settles it
  and says so. Three mutations (no release gate, no digest comparison, no length prefix) each
  fail tests.

### Widow's election, unsettled share counts and gap eras in the engine

- What: (1) Where an era requires the widow's election, a widow shown to have taken dower, or
  shown to have made no election of a child's part (new election value `none`), takes no share
  of the fee; the descendants take it, and the settlement says the land is subject to her dower
  or that she made no election. An unknown election still refuses (`election_unknown`).
  (2) An era can list `spouse.unsettled_line_counts`: with a sharing spouse and exactly that
  many child lines the engine refuses `shares_count_unsettled`, because "unless the shares
  exceed five" reads two ways there. The list needs its own evidence quote. (3) An era can be a
  `gap` with a code and a reason and no rule: every death in it is refused by that code.
- Why: the statute says a widow who takes dower "has no further interest in the realty", and
  the courts held that without an affirmative election the title vests in the children. The
  legal lane found a disputed 1968/1969 start date and an unsettled counting rule; both must
  refuse by name instead of guessing.
- Checked: 102 passed. New stand-in-era tests for dower, `none`, five lines refused while the
  widow shares, five lines settled when she does not, and a gap refusal; verification tests
  for gap eras and the counts' evidence. Four mutations (no count check, widow always takes, no
  gap refusal, gap without a reason accepted) each fail tests. Full local gate exit 0.

### Family file format, its loader, and Reed v. Norman as the first family

- What: `docs/family-format.md` defines a family file: people, child and marriage links, land
  held, the deaths to settle, and (development families only) the court's figures with who
  produced each one (`court`, `claim_upheld`, `claim`, `narrative`, `left_open`).
  `src/everyheir/families.py` loads it and refuses the whole file on any problem: an unknown
  key, a fact without a quote, a quote not found word for word in the committed opinion, a real
  name for anyone the record does not place as born by 1905 or dead by 1945, a held-out family
  that carries figures or says it was seen, deaths out of order, or a link to someone not
  entered. `families/reed-v-norman.json` encodes Reed v. Norman (1924) from its CAP opinion:
  J. J. Reed's land, Rachel Norman Reed's child's-part election as the jury found it, her
  death in 1920, and the heirs' 1/8, 1/8, 5 x 1/40 and 5/8 claims (upheld) plus the court's own
  3/8 total.
- Why: the check-opinions harness and the held-out agent both need one checked format, and a
  quoted fact can be traced to the line of the opinion it came from.
- Checked: `tests/test_families.py` 18 passed: every committed family loads, nine planted faults
  are each caught, shares must be proper fractions, Reed enters into a Relate graph holding the
  whole tract, Reed's figures add up (singles to 1, plaintiffs to the court's 3/8), and the
  format page names every key and value the loader accepts. A planted wrong quote and a planted
  real name were each refused before the tests were written. Full local gate exit 0.

### Statute text for the pre-1998 eras, from the scanned Codes and session laws

- What: six new sources in `sources/manifest.json`, each downloaded from its origin by
  `scripts/fetch_sources.py`. Internet Archive scan text of the Code of 1863 (printed 1861,
  § 2452 rules 2, 3 and 4), the Revised Code of 1868 (its editor's note dating the 1863 Code,
  marked `annotation`), and the Code of 1933 (§ 113-903 rules 1, 3 and 4). Digital Library of
  Georgia text of Ga. L. 1968 Act No. 1048 (the widow takes a child's part with no election)
  and Ga. L. 1969 Act No. 139 (dower abolished). Seymour v. Presley (1977) from the Caselaw
  Access Project. The fetcher can now cut a plain-text extract between two markers that must
  each occur exactly once, dropping scan "Page 1094" lines. Each source lists its page images
  for the person check.
- Why: the 1863 to 1997 rule eras need the statute's own words, from a file whose bytes can be
  checked again against the origin.
- Checked: the downloads' SHA-256s (bf046a6d..., ff392cee..., ceab5a77...) equal those of the
  legal lane's separate copies, so two fetches agree. Each extract was read: every one holds
  only statute text except the 1868 note, which is marked as annotation. 3 new tests (markers
  in order and exactly once, page lines dropped only when asked); 123 passed; full local gate
  exit 0.

### Georgia rule eras from 1863 to 1997

- What: `rules/georgia.json` now holds, in order:
  - before 1863: unverified, refused;
  - `ga-1863-widow-elects`, January 1, 1863 to April 7, 1968: the widow takes a child's part only if she elected it, never less than one-fifth, and the children take per stirpes. Quoted from both the Code of 1863 and the Code of 1933;
  - `ga-1968-gap`, April 8, 1968 to June 30, 1969: refused as `rule_date_disputed`;
  - `ga-1969-widow-takes`, July 1, 1969 to October 31, 1982: the 1968 act gives the widow a child's part with no election, and the 1969 act abolished dower;
  - November 1982 to 1997: unverified, because the 1982 Official Code wording is unread and the 1985 act covers only deaths that leave a spouse;
  - the 1998 era, unchanged.
  Both widow eras refuse exactly five child lines while the widow shares. A quote can be `use: date`: it may come from an editor's note or an opinion, and may only date an era's start whose `start_basis` is `coverage` or `court` (with a `start_note`). Evidence for a parameter can list one quote per edition, and each must hold. Re-frozen with that reason.
- Why: Reed, Jones, Gibson, Young, Seymour, Mattison and Barnes all turn on deaths between 1898 and 1977.
- Checked: the three new rule eras verify against the committed extracts. None is person-checked, so release mode refuses every death in them (`not_person_checked`) until the orchestrator's cross-check lands. Development mode runs them. 135 passed; new tests cover era lookup by date, the gap refusal, every edition being checked, date quotes kept off rule parameters and off statute-dated starts, and an editor's note still refused as rule text. Four mutations each fail tests. Full local gate exit 0.

### The widow's election goes on the husband's entry

- What: `spouse_election` in a family file now sits on the husband whose death is settled, and
  the loader refuses it on anyone not in `deaths`. `families/reed-v-norman.json` moves Rachel
  Norman Reed's election to J. J. Reed's entry, with its quotes and note.
  `docs/family-format.md` says why.
- Why: the engine reads the election from the estate being settled, and a woman widowed twice
  makes a separate election in each estate. Replaying Reed in development mode showed the
  defect: J. J. Reed's death refused `election_unknown` because the election sat on the widow.
- Checked: new tests: the loader refuses an election on someone whose death is not settled,
  and Reed replays in development mode to every figure in its file (1/8, 1/8, five 1/40s and
  5/8 as claimed and upheld, and the court's 3/8 total). 20 family tests passed; full local
  gate exit 0.

### The court check and the equal-split baseline

- What: `src/everyheir/court_check.py` replays each family twice in fresh Relate graphs:
  under the rule eras, and under a keyless baseline (`Graph.settle_baseline`, an equal split
  among living descendants, no spouse share, not Georgia law, written through the same
  sum-to-one transaction under its own rule node). The first refused death stops every later
  one (`earlier_death_refused`). Each figure an opinion states is compared on its date:
  matched, mismatched, or refused with the refusal's codes (`as_of_unclear` when the date
  falls inside a death's date range). Only the court's own figures and claims that were upheld
  count toward the headline; other claims and statements of fact are kept apart, and so is a
  figure the court left open. Held-out answers are read only when their SHA-256 equals the
  hash committed to `families/held-out-answers.sha256`. A comparison counts as blind only when
  the engine's code digest, the rules hash and the mode match the sealed replay recorded in
  `results/held-out-sealed.json` before the answers arrived. A family file the loader refuses
  is reported with the loader's message and not run.
- Why: build plan core items 3 and 4. They give a number a judge can rerun, beside a baseline
  that shows what the rule eras add.
- Checked: 18 new tests. In development mode Reed matches every decided figure. The equal
  split gives the whole tract to J. C. Reed (the husband's only descendant), so it matches 0 of
  Reed's figures. Release mode refuses Reed as `not_person_checked`. There are tests for a
  stop at the first refusal, the sealed and revealed states, a wrong hash, a missing hash, a
  changed engine, and a refused family file. Eight mutations each fail a test; the seventh
  survived until the `as_of_unclear` test was added. 155 passed; full local gate exit 0.

### `everyheir check-opinions`, with committed results for both modes

- What: `src/everyheir/cli.py` adds `everyheir check-opinions`. It prints each family's deaths
  (the era each was settled under, and whether a person has checked that era, or the refusal
  codes), then each figure: the court's number, the graph's number, the verdict and the equal
  split, labelled with who produced the figure. A summary for each set follows. `--development`
  also runs eras no person has checked yet, and says so. `--write` writes
  `results/check-opinions-release.json` or `results/check-opinions-development.json`. `--seal`
  records the held-out replay, and refuses until the answers hash is committed. Both results
  files are committed, and a test fails if either differs from a fresh run.
- Why: build plan core item 8, a one-command reproduction of the court check.
- Checked: in development mode Reed matches 9 of 9 decided figures; the equal split matches
  0 of 9. In release mode all 9 are refused as `not_person_checked`. 5 new tests: both results
  files equal a fresh run, the printed lines, release refusals, and sealing refused without a
  committed hash (nothing written). Full local gate exit 0.

### Correct the fetcher's note on what CI runs

- What: `scripts/fetch_sources.py` said CI runs `everyheir verify-quotes --check`. That
  command does not exist. The note now says CI runs the test suite, which checks every quote
  and file hash. A new test asserts that every rule era quoting a source verifies against the
  committed files.
- Why: a claim in the repo must match the code that ships.
- Checked: `git grep verify-quotes` finds no other mention. As a positive control, changing
  "one-fifth" to "one-fourth" in the committed 1933 extract makes the new test fail. Full
  local gate exit 0.

### Six more Georgia opinions for the development families

- What: the Caselaw Access Project JSON for Jones v. Federal Land Bank of Columbia (1939),
  Holland v. Atkinson & Peteet (1900), Mattison v. Barbano (1982), Young v. Bozeman (1972),
  Gibson v. Gibson (1935) and Barnes v. Mance (1980). Each was downloaded from
  static.case.law by `scripts/fetch_sources.py`, passed the casebody content check, and has
  its SHA-256 in the manifest.
- Why: these are the development-set cases, seen before the rules froze. Each family file
  must quote its own opinion.
- Checked: the fetch exited 0 and every source in the manifest reported `ok`. Full local gate
  exit 0.

### Share sums stay inside 64-bit integers, and an unrepresentable share is refused by name

- What: `cypher/sum_shares.cypher` and `cypher/holdings.cypher` reduced a sum of fractions
  only at the end, after multiplying every denominator. Relate integers are 64-bit, so a
  spouse and 13 children, or 16 children alone, crashed with `RelateNativeError: integer out
  of range`. Both files now reduce after every step: a sum adds over the gcd of the
  denominators and then reduces; a path product cancels across before multiplying. A share
  that still cannot fit in 64 bits is refused as `share_arithmetic_out_of_range`. Holdings
  raise `ShareRangeError`, and the court check reports that same code.
- Why: Codex review item 7 and the deep-dive overflow report. A crash is not a refusal.
- Checked: new `tests/test_arithmetic.py`:
  - 13 children with a spouse, 16 alone, 20 with a spouse and 40 alone each settle, sum to
    exactly 1, and their holdings match;
  - fifteen generations of 20 lines are refused by name;
  - a path product past 64 bits raises `ShareRangeError`;
  - a cousin marriage gives the shared heir 2/13 over 3 paths.
  `tests/test_properties.py` now draws up to 20 children. On the old Cypher, the property
  test and five arithmetic tests fail. Results files regenerated (engine digest changed).
  Full local gate exit 0.

### The revealed answers file is not read as a family

- What: `family_paths` now skips `families/held-out-answers.json`. Before, the documented
  reveal step made the loader read the answers as a family, record a schema error, and exit 1.
  `everyheir check-opinions` and `main` take a root folder, so the CLI tests run on a
  temporary copy and a real committed hash can sit beside green CI.
- Why: Codex review item 5.
- Checked: written first and failing: the reveal test now asserts no load errors, and a new
  CLI test runs seal and then reveal on a temporary root and expects exit 0 with "blind: yes".
  The sealing-refused test moved to a temporary root. Full local gate exit 0.

### A figure is not matched while an estate in its tract is unsettled

- What: the court check refuses a figure as `owner_estate_unsettled` when an owner of the tract
  on that date is dead and their estate was not replayed. The loader refuses an expected
  figure that lists an owner twice. Each family's `holdings_after_last_death` now carries
  `holdings_provisional`, true when a death was refused or an owner's estate is unsettled. The
  CLI marks those holdings provisional.
- Why: Codex review item 6. Leaving Rachel Norman Reed's death out of the replay let a
  J. C. Reed 1/2 figure read as matched while her estate still held the other half. The
  release report listed `jj-reed` at 1/1 after refusing both deaths, with no warning.
- Checked: three tests written first and failing (matched instead of refused, the duplicate
  owner accepted, no provisional field). They pass now. The release results show
  `holdings_provisional: true`, the development results `false`. Full local gate exit 0.

### The equal-split baseline counts every living descendant

- What: the baseline now reads `cypher/baseline_descendants.cypher`, which walks every
  descendant once, through living people too. Before, it reused the legal read, which only
  descends through people who died first, so a living grandchild under a living parent got
  nothing.
- Why: Codex review item 10. The baseline's own stated rule is an equal split among every
  living descendant.
- Checked: a test written first failed (the living child got 1/1). It now gets 1/2, and the
  grandchild 1/2. The person-reached-two-ways test still gives one share. Reed's baseline count
  is unchanged (0 of 9). Full local gate exit 0.

### Facts are frozen once a death is settled

- What: `add_person`, `add_child`, `add_marriage` and `add_holding` refuse with `facts_frozen`
  once any death in the graph is settled. Before, a child added after a settlement was
  accepted, the death then refused as `already_settled`, and holdings kept the old split. A
  late-found heir now means a new graph that replays every death from the start.
- Why: Codex review item 3.
- Checked: a parametrized test written first failed for all four entry kinds (nothing
  raised). Now each refuses with `facts_frozen`, and the holdings are untouched. Full local
  gate exit 0.

### The green verdict is tied to a branch and to the jobs on that push run

- What: `scripts/main_green.py` counts only a push run on the named branch (`--branch`,
  default `main`), and reads that run's own jobs from GitHub: each job `ci.yml` defines must
  be there and must have succeeded. Before, a green feature-branch push on the same SHA passed
  as main green.
- Why: Codex review item 11.
- Checked: 3 new tests written first, failing on the old signature: a feature-branch push does
  not make main green, a push run missing a job, and a failed job on the push run. Live on
  f1c2e37: `--branch lane/engine-slice1` reports GREEN (exit 0); the default `main` reports
  "no push-event CI run on main" (exit 1). Full local gate exit 0.

### `check-opinions --require-match`, an exit code that can gate a release

- What: `everyheir check-opinions --require-match` exits 1 unless there is at least one
  figure a court decided and every one of them matched. Without the flag the command still
  exits 0 on refusals, because a refusal is a result.
- Why: the Codex review noted that release mode exited 0 while reporting all nine figures
  refused, so its exit code could not serve as a validation gate.
- Checked: a test written first failed (unknown flag). Release with the flag exits 1 and says
  why; development with the flag exits 0 (9 of 9). Full local gate exit 0.

### Every share must be above 0 and at most 1

- What: before writing an estate, the engine refuses with `share_out_of_bounds` if any planned
  share is not above 0 and at most 1. Shares that add up to exactly 1 were the only check before.
- Why: Codex review item 1. A spouse floor of 4/3 gives the spouse 4/3 and one child -1/3. Those
  add up to 1, so the estate was written.
- Checked: a test written first failed: the release path settled the 4/3 and -1/3 split. It now
  refuses by name and the tract stays with the decedent. Full local gate exit 0.

### A person check is bound to the era's rule values, not only its quotes

- What: each person check now records `rule_sha256`, from `rule_digest`: a SHA-256 over every
  era field except prose (title, note, to_reason, start_note) and the checks themselves, plus
  the pinned digest of each quoted source file. A check without it, or whose digest no longer
  matches, does not count. `scripts/record_person_check.py` writes it. The two existing checks on
  `ga-ocga-53-2-1` carry the digest of the era as it stood when they were recorded in 6108259.
  The era and its source digests are byte-identical between that commit and this one. The rules
  are re-frozen with that reason.
- Why: Codex review item 1. The check bound only the quote text, so a spouse floor of 4/3 under
  the same quotes stayed person-checked and the release path used it.
- Checked: three tests written first and failing: a floor of 4/3 still person-checked, a
  re-pinned source file still person-checked, and a check with no rule digest (unknown argument).
  They pass now, and the machine check still passes in the first two, which is the point.
  The recorder run on a scratch copy wrote the same digest. Full local gate exit 0.

### A person id that is not a string is a problem, not a crash

- What: the family loader's person lookup now reports any id that is not a string as "not in
  people". Before, a list in a holding's, child link's, marriage's or death's person field
  raised `TypeError: unhashable type: 'list'` instead of reporting a problem.
- Why: found while writing the duplicate-holding check for Codex review item 2. A family file is
  supposed to be refused with every problem listed, never to crash the loader.
- Checked: a test written first raised the TypeError. It now reports `holdings[0].person`. Full
  local gate exit 0.

### A tract cannot be held twice by one person or more than once over

- What: the family loader refuses a holding row that repeats a person and tract, and any tract
  whose holdings add up to more than 1. `Graph.add_holding` refuses the same two cases as
  `duplicate_holding` and `tract_over_one`, reading the tract's holders from the new
  `cypher/tract_holders.cypher`.
- Why: Codex review item 2. A duplicated Reed holding row loaded, and the replay then reported
  the tract held 2/1.
- Checked: four tests written first and failing (both loader cases accepted, both graph calls
  accepted). They pass now, and a holding that brings the total to exactly 1 is still accepted.
  Full local gate exit 0.
- Not done here: binding each fact to its quote. A changed Reed share under the same quote
  still loads; see the note sent to the orchestrator.

### A held-out comparison is blind only if the seal still holds, with the reason when not

- What: the sealed record now keeps each held-out family file's SHA-256 and, per family, the
  owners of every tract after each settled death (`holdings_after_each_death`). A revealed
  family is blind only when all of these hold, and `not_blind_because` names each one that does
  not: same rules, engine and mode as the sealed run; the revealed answers are the ones whose
  hash was sealed; the family file is byte-identical; the family was encoded under the sealed
  rules; and the replay reproduces every sealed prediction (deaths, equal-split deaths,
  provisional flag, final holdings, holdings after each death). The CLI prints each reason.
- Why: Codex review item 4. A family edited after sealing, a stale `rules_sha256_at_encoding`,
  and answers whose hash differed from the seal's all still read `blind: true`.
- Checked: four tests written first, each failing with `blind` true: Reed's holding halved under
  the same quote after sealing, a family encoded under other rules, answers other than the
  sealed ones, and a sealed prediction that differs from the replay. A fifth test shows an
  untouched seal is blind with no reasons. Full local gate exit 0.

### README: a Limits section

- What: the README gets a Limits section with one line: a family file's facts are not
  machine-bound to their quotes; the court check and the sealed digests catch edits.
- Why: the second half of Codex review item 2 is accepted as a known gap, not fixed. A
  development family edited under the same quote fails its court figures, and a held-out family
  edited after sealing loses blind (b98ea06).
- Checked: both catches have tests:
  `test_a_development_fact_edited_under_the_same_quote_fails_its_court_figures` (added in the
  next commit; when this entry was first written the development catch had only been run by
  hand) and `test_a_held_out_file_edited_after_sealing_is_not_blind`. Full local gate exit 0.

### A test for the development catch named in the README

- What: `test_a_development_fact_edited_under_the_same_quote_fails_its_court_figures` halves
  Reed's holding under the same quote and asserts every decided figure is mismatched. The
  previous entry now says this test came after it.
- Why: the README line and the previous entry said the court check catches such an edit, and
  that had been run by hand only. This pins it.
- Checked: the test passes on the current engine, as expected for a characterisation test. Full
  local gate exit 0.

### An empty quote or an empty evidence phrase never verifies

- What: `check_quote` refuses a quote that is empty after whitespace is collapsed, for rule
  eras and family files alike. `verify_era` refuses an evidence entry whose `says` is empty.
- Why: Codex review item 8 (second half). An empty string is inside every text, so a blank
  quote with a blank evidence phrase verified an era.
- Checked: a test written first failed (the blanked 1969 era verified). It now reports both
  problems. Full local gate exit 0.

### Session-law statute extracts hold only the act's operative sections

- What: `slice_by_text` takes optional `inner_from` and `inner_to` markers, each found exactly
  once inside the act's own slice, so a marker like "Section 1." that recurs across a volume
  can still bound one act. The statute extracts for Ga. L. 1968 Act 1048 and Ga. L. 1969 Act 139
  now run from "Section 1." to the last section, leaving out the bill number, caption, enacting
  clause and approval line. The 1968 approval line is its own annotation extract,
  `act-1048-approved.txt`, and the 1968 gap era's date quote now reads "Approved April 8,
  1968." from it (cite unchanged, p. 1094). Both volumes were downloaded once and matched the
  manifest's SHA-256 before cutting. Rules re-frozen; no rule value changed.
- Why: Codex review item 8 (first half) and cross-check fix 3. The caption "An Act to abolish
  the right of dower" verified as statute text because the whole act was labelled statute.
- Checked: four tests written first and failing (the caption verified; the slicer ignored inner
  markers). They pass now. Every era that verified before still verifies, and Reed still matches
  9 of 9 in development. Full local gate exit 0.

### Survival has no 120-hour margin, and a proof of life narrows a death range

- What: the descendant, spouse and equal-split queries count a person as surviving a death when
  the record shows them alive, or dead, on a day after the decedent's last possible death day,
  by `died` start or `alive_on`, either one. The 5-day margin is gone, and `alive_on` now
  counts even when a broad `died` range is also recorded. Same day or overlapping dates are
  still refused as `survivorship_unclear`, whose reason no longer mentions 120 hours.
  docs/family-format.md says the same.
- Why: Codex review item 9 and the orchestrator's survival fix. The only 120-hour clause in the
  pinned Code (53-2-1(a)(1)) is a child born after the death surviving birth. A child who died
  two days after the parent was refused, and a proof of life was ignored beside a death range.
- Checked: four tests written first and failing (child two days later; child with a 2010 death
  range alive on June 1; the same two for a spouse). They pass now. Same-day and same-day
  proof-of-life cases still refuse. The two tests asserting the 5-day window are replaced by
  these. Reed still matches 9 of 9 in development. Full local gate exit 0.

### O.C.G.A. 53-10-2 as a dated, quoted survivorship rule

- What: rules/georgia.json gets a `survivorship` list beside the eras. Its first rule,
  `ga-ocga-53-10-2`, runs from 1998-01-01 and says each person's property passes as if that
  person survived, when there is no sufficient evidence that they died other than
  simultaneously. Its quote is cut verbatim from the pinned r85 title 53 page (new extract
  `sources/ocga/r85/53-10-2.txt`, from the download that matched the manifest's SHA-256), and its
  start rests on 53-1-1(b), which makes chapters 2 through 11 effective January 1, 1998.
  `verify_survivorship` checks it the way an era is checked, and `RuleBook.survivorship_covering`
  finds the rule for a death. It is machine-verified and not yet person-checked. It is a
  separate list so the 53-2-1 era, and the two checks on it, do not change. Rules re-frozen.
- Why: the orchestrator's survival fix. 53-10-2 replaces the 120-hour window that had no
  source.
- Checked: five tests written first (import failed): the rule loads verified, covers 2010, does
  not cover 1975, awaits a person check, refuses a phrase its quote does not state, and refuses
  a rule the engine does not apply. The 53-2-1 era stays person-checked. The engine does not use
  the rule yet. Full local gate exit 0.

### Simultaneous deaths: 53-10-2 from 1998, refused by name before

- What: a family file can list `simultaneous_deaths`, pairs of people with the opinion's quote
  that there is no evidence which died first. The loader refuses a pair with an unknown or
  undated person, or whose dates already show the order (`deaths_ordered`, shared with the
  engine). `Graph.add_simultaneous_death` records the pair and refuses the same cases. The
  descendant, spouse and equal-split queries mark such a person `simultaneous`, and a
  descendant walk may pass through them. At settlement the engine looks up the survivorship
  rule covering the death:
  - from 1998, O.C.G.A. 53-10-2 treats the other person as dying first, so their line takes by
    representation, and the result carries the quote and its source;
  - before 1998 the death is refused as `simultaneous_death_rule_unread`;
  - an unverified rule refuses as `unverified_survivorship_rule`;
  - on the release path, a rule no person has checked refuses as `not_person_checked`, and a
    development settlement that used one is marked not person-checked.
  The equal-split baseline leaves such a person out and counts their living descendants. Docs
  updated.
- Why: the orchestrator's survival fix. Overlapping or same-day deaths still refuse unless the
  record carries the evidence the statute needs.
- Checked: nine tests, all failing before the change: five engine tests (the 1998 split, the
  release refusal, the 1975 refusal, a spouse, ordered dates), three loader tests, and the
  docs-sync test. A baseline test was written after its Cypher line, so I removed that line,
  watched the test fail with `survivorship_unclear`, and restored it. Same-day deaths with no
  recorded pair still refuse. Reed still matches 9 of 9. Full local gate exit 0.

### CI installs the relate CLI 1.5.0 and both gates check its version

- What: CI downloads `relate-linux-amd64` from the relate v1.5.0 GitHub release, checks it
  against the SHA-256 GitHub publishes for that asset, and puts it on PATH. CI sets
  `DO_NOT_TRACK=1` and `RELATE_TELEMETRY=off`. The version step in CI and in
  scripts/ci_local.sh now also checks the CLI (`--cli relate`). The local CLI was 1.4.0; it is
  now 1.5.0, and its bytes match the digest GitHub publishes for `relate-darwin-arm64`.
- Why: the date-parameter parity test (next commit) runs the same query through Python, the
  CLI's `--param` and the MCP `read_cypher` tool, so CI needs the pinned CLI. The pin rule
  covers the CLI, and nothing checked it before.
- Checked: the version check passes locally for package and CLI, and exits 1 when the CLI path
  does not exist. Full local gate exit 0. The CI step is checked by the first CI run on this
  commit.

### Every date parameter goes through date(), so a string date cannot answer wrong

- What: every shared Cypher file reads its date parameters (`as_of`, `died_from`, `died_to`,
  `born_from`, `born_to`, `alive_on`, `start`, `end_before`) through `date()`, in the reads
  (holdings, holdings_unclear) and the writes (add_person, load_rule). New
  tests/test_wire_parity.py runs the same JSON parameters through Python, the CLI's `--param`
  and MCP `read_cypher` (`relate serve --mcp stdio`) and requires identical rows. A guard sorts
  every parameter in cypher/ into dates or not, so a new parameter fails until placed, and
  fails if a date parameter appears outside `date()` in code.
- Why: deep-dive P0 1. The CLI and MCP carry a date as a JSON string. A string compared with a
  stored date matches nothing, so holdings returned the original holder as sole owner with no
  error, and add_person stored the string. An unparseable date gave the same silent answer.
- Checked: tests written first. 9 surface cases failed (two holdings dates and one
  holdings_unclear date, each through Python with strings, the CLI and MCP), the CLI write
  stored `STRING NOT NULL`, and the guard listed every bare use. The 3 controls with Python
  dates passed before and after. The unparseable-date test was written after the change, so I
  put the old holdings.cypher back, watched it return the decedent as sole owner for "the
  spring of 2012", and restored the new file. Reed still matches 9 of 9. Full local gate exit
  0. The WASM leg is for the page lane.

### Holdings follow at most 30 deaths in a row, and settle refuses the 31st

- What: holdings.cypher and holdings_unclear.cypher walk `PASSED_TO` `{0,30}` instead of
  `{0,}`. New cypher/chain_over_bound.cypher asks whether any holder of any tract now reaches
  someone through 31 steps. Both settle paths (legal and equal-split baseline) ask it after
  writing a death's shares, inside the death's transaction, and refuse the death as
  `chain_too_deep` if so, so nothing is written. The engine's `CHAIN_BOUND = 30` and a test
  keep the two Cypher files and the check at the same number. Docs list the new code.
- Why: deep-dive P0 2. MCP printed an UnboundedVariableLengthPattern notice on every holdings
  read. A plain bound alone would cut a longer chain short and leave its share out of the
  total with no error, so the store is kept inside the bound instead.
- Checked: tests written first. The 31st death in a row settled (legal path, in order and out
  of order) and an MCP read of each holdings case carried the notice; all five failed. A
  30-death chain settling and holdings showing the last heir owning all of it passed before
  and after. The baseline test first used a fixture where every later generation is alive at
  each death, so each estate went to all of them and the path count grew to about 2^30; the
  run hung and was stopped. The fixture now gives each generation a birth date that leaves one
  heir per estate. I removed the baseline call to the check and watched that test fail, then
  restored it. Reed still matches 9 of 9. Full local gate exit 0.

### Every numerator and denominator leaves Cypher as a string

- What: holdings, sum_shares, tract_holders and held_total return `num` and `den` through
  `toString()`. The engine reads them back through `wire_int`, which accepts only a base-10
  string and raises on anything else, so a query that drifts back to bare integers fails
  loudly. A guard requires `toString(...)` on every `AS num` and `AS den` in cypher/ code. The
  int64 bound is unchanged: settle still refuses as `share_arithmetic_out_of_range` and
  holdings still raises `ShareRangeError`.
- Why: deep-dive P0 3. A JavaScript number holds whole numbers exactly only up to 2^53, and
  shares can reach 2^63. Strings let the page parse them to BigInt.
- Checked: tests written first. A holding of 1/(2^53+1) read through Python, the CLI and MCP
  came back as integers, the parity rows now expect strings, and the guard listed the bare
  returns; 14 failed. The engine reading that holding back as the exact fraction passed before
  and after. The `wire_int` unit tests (rejects 1, "1.5", "", "1e3", " 1", None; reads 2^70
  exactly) were written after the function. The cousin-marriage fixture through holdings
  (three paths, 2/13) already existed and still passes. Reed still matches 9 of 9. Full local
  gate exit 0.

### cypher/engine_version.cypher: the store names its Relate version

- What: one read, `CALL dbms.components()` filtered to the Relate component, returning
  `version`. Tests check it returns exactly one row equal to `relate.__version__` (1.5.0), and
  the same row through Python, the CLI and MCP.
- Why: mobile and page lane request R0. Both show the engine version from the store, and every
  statement they run must be a file in cypher/.
- Checked: the three surface tests and the one-row test failed first (no such file) and pass
  now. Full local gate exit 0.

### The 1863 era's start rests on Code section 2, not the reviser's note

- What: era ga-1863-widow-elects drops the Revised Code's "EXPLANATORY NOTE" quote and dates
  its start from section 2 of the Code, quoted in two verbatim parts under evidence `from`:
  "This Code shall take effect on the first day of January," (Revised Code of 1867 section 2,
  second University of Georgia copy, Internet Archive codeofstateofgeo1867clar) and "day of
  January, 1863." (Code of 1873 section 2, which reprints it, codeofstateofgeo00prep). Two new
  manifest sources pin those text layers by SHA-256, each with one extract cut by the repo's
  own slicer. `start_basis` stays `coverage`, because the child's-part rule is older than the
  Code. The start note says which layer each part came from and that neither 1867 layer
  holds the year cleanly ("January^" then "1^^^-" in one, "lS6o" in the other). The note
  stays in the manifest as annotation. Three tests that used it as the example of a date
  quote now use the 1969 era's court date quote, or add the note themselves. Rules re-frozen.
- Why: pre-1998 cross-check fix 2. The note is the reviser's, not statute text. The checker
  read the full sentence on the 1867 page image (printed page 2); no text layer holds it
  whole, so each quote is the clean part of one copy.
- Checked: the new test (era quotes and evidence name the two section 2 quotes, no note, era
  verified, start 1863-01-01) failed first and passes now. The three moved tests pass on the
  old and new data. Reed still matches 9 of 9. Full local gate exit 0.

### Person check recorded on the 1863 era; the release path now settles Reed

- What: a delegated person check covers all eight quotes of ga-1863-widow-elects, bound to
  their text and to the era's rule values. Checked by the orchestrator session under
  Stephen's delegation, his words verbatim ("Do this yourself. Have confidence in
  yourself."). Method: an independent second copy of each quote (report CROSSCHECK-PRE1998,
  kept outside the repo): the Duke copy of the 1861 Code for section 2452(2) to (4), court
  opinions quoting the 1933 Code section 113-903(1), (3) and (4), and the Revised Code page
  image for section 2. The check note lists every difference between these verbatim text-layer
  quotes and the checked wording (line-break hyphens, "Her" for "her", "the." for "the"), all
  meaning-neutral. Rules re-frozen. The 1968 gap and 1969 eras still await a check.
- Why: cross-check fix 4. The report rates W1, D1 and C1 release-ready once the section 2
  fix is in (d5a1c23). This era's quotes all map to quotes the report passed.
- Checked: a test that the era is person-checked on every quote failed first and passes now.
  The older test that every pre-1998 era awaits a check now says only the 1863 era is
  checked. The release run now matches Reed's 9 decided figures out of 9; before it refused
  all of them as not person-checked. Five tests had used Reed on the release path as their
  example of an unchecked era and failed once the check was recorded; they now take the check
  away themselves (a rule book or a copied rules file without it), and a new test says Reed
  matches on release. Full local gate exit 0.

### Person check recorded on O.C.G.A. 53-10-2

- What: scripts/record_person_check.py now finds survivorship rules as well as eras. A
  delegated check covers both quotes of ga-ocga-53-10-2 (the 53-10-2 text and the 53-1-1(b)
  start date), with the orchestrator's words verbatim ("Orchestrator cross-check 2026-12-02:
  the 53-10-2 extract matches FindLaw's O.C.G.A. 53-10-2 (current as of 2024-03-28) word for
  word after whitespace collapse; the start date rests on the 53-1-1(b) quote already checked.
  Delegated check, not read by Stephen.") and Stephen's delegation words verbatim. The rule's
  note now says amendments after 2024-03-28 are not verified. Rules re-frozen.
- Why: the orchestrator's cross-check of 53-10-2 matched (report CROSSCHECK-53-10-2, kept
  outside the repo).
- Checked: tests written first: the rule is person-checked on both quotes with the limit in
  its note, and a recorded simultaneous death from 1998 settles on the release path. Both
  failed before the check. The release refusal test now removes the check itself. Full local
  gate exit 0.

### A shared write that clears settled shares (R1)

- What: cypher/clear_derived.cypher deletes the PASSED_TO shares and SETTLED_UNDER links that
  settling writes, and nothing else. A store holds one family, so this clears that family's
  derived edges. People, children, marriages, holdings, simultaneous deaths, rules and quotes
  all stay, so the deaths can be replayed from the facts.
- Why: mobile lane request R1, so a store-only client can clear and replay after an edit.
- Checked: a test written first (it failed on the missing file) settles a family, clears,
  and asserts no derived edge is left, every node and every fact edge with its properties is
  unchanged, and a replay gives the same shares. Results regenerated for the new engine
  digest. Full local gate exit 0.

### Person check recorded on the 1969 era

- What: a delegated person check covers all five quotes of ga-1969-widow-takes (1969-07-01 to
  1982-11-01), bound to their text and the era's rule values, with Stephen's delegation words
  verbatim. The check note maps each quote to the pre-1998 cross-check report (kept outside
  the repo) and carries the orchestrator's limits verbatim: the start rests on Seymour v.
  Presley's date and the 1969 dower act's default effective date, not the 1968 act's own
  start; the DLG layer drops the act's quotation marks; amendments to Code 113-902 and
  113-903 between 1969 and 1982 were not yet searched. It also says Seymour v. Presley is a
  development case, so a court check of this era on it is development evidence, not
  independent. Rules re-frozen. The 1968 gap era still refuses by name.
- Why: the orchestrator approved the check; the era avoids both reasons the report blocked
  the lane's 1968 to 1985 era (the disputed 1968 start and the unverified 1985 end).
- Checked: a test that the era is person-checked on every quote with the limits in its note
  failed first and passes now, plus a test that a 1975 death settles on release. Two tests
  that used this era as their unchecked example now take the check away themselves. Full
  local gate exit 0.

### Georgia's default effective-date rule and the dower act's approval line, as sources

- What: three new extracts from the Digital Library of Georgia text layer of the official
  session laws, from the two volumes already pinned in the manifest: Ga. L. 1968, pp.
  1364-1365, Act No. 1170, Section 1 (an Act with no effective date that is approved January 1
  to June 30 takes effect July 1); Ga. L. 1969, pp. 7-8, Act No. 1, Section 1 as restated
  (the same rule, in force in March 1969); and the approval line of the 1969 dower act, Ga. L.
  1969, p. 124 ("Approved March 26, 1969."), stored as an annotation span the way the 1968
  act's approval line is. No era quotes them yet.
- Why: the orchestrator approved dating the 1969 era's start from this statute instead of
  from the court opinion alone.
- Checked: each extract was cut with the fetch script's own marker slicing from a copy of
  the volume whose SHA-256 equals the manifest's pinned origin hash, so the bytes match what
  the fetch script writes. Each file's hash equals its manifest entry. The two Section 1 texts
  match the 1982-1997 lane's verified passages word for word, including the 1969 text layer's
  "without out his approval". Full local gate exit 0.

### An approval line in the official session laws may date a statute start

- What: verify_era lets a date quote whose source is a session-law volume (an act's approval
  line) support the era's `from` date when `start_basis` is "statute". Court opinions and
  editors' notes still cannot date a statute start, and no date quote can support a rule
  parameter.
- Why: a default effective-date rule ("approved January 1 to June 30, effective July 1")
  dates an act only together with the act's approval date, and that date is printed in the
  session laws as an approval line, which this repo stores as an annotation span, not statute
  text. Needed to date the 1969 era from statute, as the orchestrator approved.
- Checked: three tests written first, on the 1969 era with the new default-date and approval
  quotes added: the statute start verifies (it failed before with "from: names quote
  dower-approved, a date quote"); a court date in its place is still refused; the approval line
  cannot support spouse.floor. Results regenerated for the new engine digest. Full local gate
  exit 0.

### The 1969 era starts on Georgia's default effective-date rule

- What: ga-1969-widow-takes now has start_basis "statute". Its 1969-07-01 start rests on four
  quotes from the official session laws: Ga. L. 1968, pp. 1364-1365, Section 1 and Ga. L.
  1969, pp. 7-8, Section 1 as restated (an Act with no effective date that is approved January
  1 to June 30 takes effect July 1), the dower act's last section (it repeals conflicting
  laws; there is no effective-date section) and its approval line, "Approved March 26, 1969."
  Seymour v. Presley's date stays as a quote that agrees. The start date did not change. The
  old person check no longer matched the era's quotes and values, so it is replaced by a new
  delegated check on all nine quotes, with the orchestrator's words verbatim and Stephen's
  delegation words verbatim. Its method still says Seymour v. Presley is a development case, so
  a court check of this era on it is development evidence, not independent. Rules re-frozen.
- Why: the orchestrator approved dating the start from statute, which the 1982-1997 lane read
  in the session laws, instead of from the court opinion alone.
- Checked: tests written first: the era's start evidence names the four statute-and-approval
  quotes and the era verifies; the person check covers every quote and holds the
  orchestrator's words. Both failed before the change. The two tests about court-basis starts
  now set that basis themselves. Results regenerated. Full local gate exit 0.

### death_context returns every rule-era field the settle reads (R4, part 1)

- What: the store now holds each era's person_problems and gap_reason, and
  cypher/death_context.cypher returns all seventeen era fields the engine reads (adding
  person_checked, person_problems, gap_code, gap_reason and unsettled_line_counts to the twelve
  it returned) plus the era's quotes (id, text, URL, SHA-256, file).
- Why: mobile lane request R4. A client that reads only the store must see the same era the
  engine settles under; before this, the engine read several of these fields from the Python
  rule book, which a store-only client does not have.
- Checked: a test written first (it failed on the missing quotes) compares death_context's era
  with the rule book field by field for a death in every committed era. A guard scans
  engine.py for every era, spouse-rule and quote attribute it reads and fails if any is missing
  from death_context (with floors so it cannot pass vacuously). A third test reads
  death_context through the relate CLI for every era and through the MCP server for two, and
  requires the same rows as the Python read. Results regenerated. Full local gate exit 0.

### Survivorship rules live in the store (R4, part 2)

- What: every simultaneous-death rule (today O.C.G.A. 53-10-2) is written into the store when
  a graph is created, as its own SurvivorshipRule node: id, title, start and end dates, rule,
  cite, verified, problems, person_checked and person_problems, with a STATED_BY edge to the
  quote that states it (text, URL, SHA-256, file). The graph type declares the node type and
  edge, and a uniqueness constraint on its id is created after the graph type. The new shared
  read cypher/survivorship_rule.cypher returns every rule whose dates cover a death range; the
  settle applies one only when exactly one covers it.
- Why: Codex review item 2, part of R4. A client that reads only the store can now find the
  same simultaneous-death rule, quote and person-check state the engine applies.
- Checked: tests written first (they failed on the missing file): for four death ranges (one
  before 1998, one crossing 1998-01-01, and two after), the store's rows equal the rule book's
  survivorship_covering, field by field, with a floor so the test cannot pass on empty
  results; the same rows come back through the relate CLI; and a guard fails if the engine
  reads a survivorship field the store does not return. Results regenerated. Full local gate
  exit 0.

### Edits after a death has settled (Codex review item 3)

- What: Graph.edit(change) adds a person, a child link or a marriage, or moves a person's
  dates, after deaths have settled, in one transaction. It clears the derived shares, applies
  the change through the same guard as entering it (move_dates gets its own guard: every
  child-parent link and every simultaneous death the person is part of must still hold), and
  replays every death that was settled before the edit, in date order. It commits only if the
  guard passes and each of those deaths settles again. Otherwise it rolls back whole and
  returns the guard's code, or the refused death and its codes. A death that was not settled
  before the edit is not replayed, stays as it was, and is listed. Outside an edit, facts stay
  frozen once a death settles. New shared Cypher: deaths, guard_dates, set_dates.
  vectors/edits.json holds seven hand-worked cases (ten edits) for any client, labelled "Test
  fixtures, not evidence."
- Why: Codex review item 3. Without this an edit either was impossible after a settle or, in a
  client that re-settled by hand, could silently turn a settled death into a refused one.
- Checked: the tests were written first and failed on the missing EditResult. They run every
  vector, checking the result, and for a refused edit that every node and edge in the store
  (derived edges included) is unchanged. Further tests cover an unknown change kind, a
  simultaneous death made ordered by a date move, and facts staying frozen outside an edit. A
  mutation that always commits fails 7 of the 12 tests. Results regenerated. Full local gate
  exit 0.

### The sealed gate: verify the seal, count only blind comparisons (Codex review item 1)

- What: `check-opinions --seal --engine <sha256>` now verifies the seal before it writes
  anything. It refuses unless all of these hold:
  - the mode is release;
  - every held-out family file matches its digest in the new
    families/held-out-families.sha256, and that list names no other file;
  - the rules are the frozen rules in rules/frozen.json, and every family was encoded under
    them;
  - the engine digest is the one the operator names;
  - the answers hash is committed and no answers file is present.

  It then writes the predictions to results/held-out-sealed.json and says to commit it before
  the answers are added. After the reveal, a held-out family counts toward the held-out
  numbers only if its comparison is blind. Otherwise it prints as "rerun, not blind", the JSON
  carries a blind_label, it stays out of the held-out counts, and the summary says how many
  were kept out. Development families stay in their own block, and the sealed record still
  cannot be rewritten once answers exist. docs/family-format.md describes the new steps.
- Why: Codex review item 1. Before this, the held-out summary counted a revealed family
  whether or not its comparison was blind, and sealing checked only the answers hash.
- Checked: tests written first, all failing before the change.
  - A copy of the engine code changed after sealing gives blind false, the reason "the engine
    changed since sealing", and held-out counts of zero with one not blind.
  - A blind held-out family counts 9 of 9 while the development block stays separate.
  - The gate passes when everything matches and names each mismatch: development mode,
    missing digest list, missing or wrong engine digest, an edited family file, other encoding
    rules, rules other than the frozen rules.
  - The CLI writes nothing when the gate refuses, labels a rerun, and refuses to reseal.

  The documented reveal now runs the full gate in release mode. Results regenerated. Full
  local gate exit 0.

### check-opinions prints no score unless the rules are the frozen rules (item 6)

- What: check-opinions compares rules/georgia.json's SHA-256 with rules/frozen.json before it
  prints anything. On a difference it prints both hashes, says no score is printed until the
  rules are re-frozen deliberately, and exits 2. The seal gate uses the same frozen-hash read.
- Why: deep-dive item 6, so a run with edited rules can never print a score that looks like
  it came from the frozen rules.
- Checked: a test written first (it failed: the run printed scores and exited 0) edits a copied
  rules file and requires exit 2, the message, and no score on stdout; after re-freezing the
  copy, the same run matches Reed 9 of 9. The release-gate test helper that removes a person
  check now re-freezes its copy. Results regenerated. Full local gate exit 0.
- Correction to the previous entry: its three CLI tests were written in the same step as the
  CLI wiring, not before it. All three were then shown to fail against the previous cli.py.

### The quote checker is tested on a real OCR error (item 5c)

- What: tests/test_quotes.py pins that a quote is matched against the committed source with
  only whitespace collapsed. Reed v. Norman's CAP text reads "the plaintiffs in this ease"
  where the printed opinion means "case": the quote that keeps "ease" matches; the corrected
  "case" is refused as not found verbatim; changing case or a hyphen is refused too.
- Why: deep-dive item 5(c). A checker that quietly repaired OCR, spelling or case would let a
  quote say something the source file does not.
- Checked: the checker already behaved this way, so the tests passed when written. A mutation
  that lowercases the normaliser fails one test, and one that repairs "ease" to "case" fails
  two. Full local gate exit 0.

### The headline names the reasons for every refusal (item 5d)

- What: the court-check summary counts, for the figures a court decided that were refused,
  how many each refusal code stopped, and prints them in the headline: "0 of 9 matched, 0
  mismatched, 9 refused (not_person_checked: 9)". With no refusal the headline is unchanged. A
  figure stopped because an earlier death was refused counts under that death's own codes,
  not under earlier_death_refused. The results JSON carries the counts as refused_codes.
- Why: deep-dive item 5(d): a refusal is an outcome, so the headline says why, not only how
  many.
- Checked: tests written first: the release run with an unchecked era prints the reasons, and
  the summary and JSON count {"not_person_checked": 9}. Both failed before the change. The
  first draft also counted earlier_death_refused 9 times, which the JSON test caught. A third
  test pins that a run with no refusal prints no reasons. Results regenerated. Full local gate
  exit 0.

### The 1969 era records the completed amendment search, and the rules are re-frozen

- What: ga-1969-widow-takes's note now ends "Amendment search completed 2026-12-02: no act
  1969-07-01 to 1982-10-31 changes the spouse share (AMEND-1969-1982, kept outside the
  repo)." The recorded check words, which say the search had not been done when the check
  was recorded, are unchanged. The rules are re-frozen at b0593d53b97e.
- Why: the orchestrator's legal lane finished the search of all 30 session-law volumes
  1969 to 1982. Two acts amend Code 113-903 by name (Ga. L. 1971, p. 403; Ga. L. 1972,
  p. 880); neither touches a spouse paragraph, and no act names 113-902.
- Checked: a test written first (it failed) requires the note to end with that sentence,
  the check words to equal the recorded words, and the era to stay person-checked. The note
  is outside the rule digest (UNBOUND_ERA_FIELDS), so no person check moved. Results
  regenerated. Full local gate exit 0.

### Adoption is stated as a limit

- What: README Limits gains "Adoption is not modeled; every child link is treated as a birth
  child." docs/family-format.md says the same and tells an encoder not to encode a family
  whose opinion says a child was adopted, since Georgia counted adopted children as children
  only from 1969-07-01 (Ga. L. 1969, p. 927).
- Why: the amendment search found that act. A child link carries only child, parent, quote
  and note, so a family file cannot mark an adoption, and the engine would count an adopted
  child before 1969-07-01 as a child.
- Checked: grep finds no adoption field or code anywhere in src/ or cypher/, and the loader's
  CHILD_KEYS are child, parent, quote and note. Full local gate exit 0.

### Family dates can be a day, month, year, range or event bound (item 5a)

- What: `born` and `died` in a family file now take:
  - a date at the precision the opinion gives (`"1920-05-03"`, `"1920-05"`, `"1920"`),
    covering all of it;
  - a `[from, to]` pair at any of those precisions, from the first day of `from` to the last
    day of `to`;
  - `{"after": ..., "before": ...}` for a death or birth placed only before or after an event
    the opinion dates. Both bounds leave out the event's own date, and a missing side is open
    (0001-01-01 or 9999-12-31).

  The loader, build_graph and the court check share one parser (families.date_range). A
  death range that crosses the start of a rule era is refused as `era_span`: this is the
  DATE_SPANS_ERAS refusal, and it already existed, so the code keeps its name. A one-sided
  bound is refused as `era_span` or `no_era`. docs/family-format.md describes every form.
- Why: deep-dive item 5(a). Opinions date deaths as "in 1920", "1898 or 1899" or "before the
  suit was filed", and the format took only full-day pairs.
- Checked: tests written first, 13 failing before the change.
  - Nine forms parse to the expected first and last days.
  - Ten malformed values are loader problems.
  - Reed written with short dates ("1898" to "1899", "1920", "1902", "1883-03") builds the
    same people and settles each death identically.
  - "1969", after 1920, and before 1924-03-01 are each refused as era_span.
  - A named person whose death has no upper bound fails the long-dead name rule.
  - The format page must name `after` and `before`.

  Results regenerated. Full local gate exit 0.

### The edit path's three reads move into Cypher files (contract R5)

- What: three reads the engine sent as inline strings are now shared files, called through
  query(...):
  - cypher/person_dates.cypher ($id; returns name, born_from, born_to, died_from, died_to,
    alive_on), used by move_dates;
  - cypher/count_people.cypher ($ids; returns n), used by add_marriage's existence check;
  - cypher/settled_count.cypher (returns n), used by the facts-frozen check.

  New tests/test_cypher_files.py checks three things:
  - every file under cypher/ is called by name from the engine, except the two
    client-only reads (engine_version, survivorship_rule), which tests exercise;
  - every name the engine calls has a file;
  - the engine sends no inline Cypher outside add_simultaneous_death, whose read and write
    stay inline and are named as the one exception.
- Why: the mobile lane copies the bundled Cypher byte for byte, and inline reads could not
  be copied.
- Checked: tests written first.
  - The column test failed on the missing files.
  - The inline guard found _check_open, add_marriage and _move_dates before the change.
  - After it, the files return the named columns for a known person, [] for an unknown id,
    n = 2 for two known ids of three, and a settled count of 0 that rises after a settle.

  Results regenerated. Full local gate exit 0.

### death_context returns eras and quotes in a fixed order (contract R5)

- What: death_context.cypher orders the eras a death range touches by start, and each era's
  quotes by id (ORDER BY inside the COLLECT subquery, which relate-db 1.5.0 accepts).
- Why: the mobile lane found the quotes arriving in a different order from the rule book.
  Any output that ever depended on that order would differ between clients.
- Checked: a test written first requires each era's quote ids in ascending order, both as
  Python reads them and through the relate CLI, for every era (at least 3 eras have more than
  one quote). It failed on the old file at ga-1863-widow-elects. A second test pins era start
  order for a death range touching all six eras; it also passed on the old file, because the
  store happened to return that order, so it is a guard rather than a proof. Results
  regenerated. Full local gate exit 0.

### Every Cypher statement the engine runs lives in cypher/

- What: add_simultaneous_death's read and write move into cypher/death_dates.cypher (`$ids`;
  returns id, died_from, died_to, alive_on) and cypher/add_simultaneous_death.cypher (`$a`,
  `$b`; creates DIED_WITH). tests/test_cypher_files.py now allows no inline Cypher at all:
  - no engine method may hand self.query anything but query(<file>);
  - no call anywhere under src/ may hand .query or .execute a string literal.
- Why: the orchestrator approved moving the last inline statements, so every client (Python,
  the relate CLI, MCP, the page and both phones) runs statements from one source.
- Checked: tests written first. The tightened guard failed on add_simultaneous_death, and the
  column test failed on the missing files. The literal-call scan finds both statements in the
  previous engine.py. The engine's simultaneous-death tests still pass. Results regenerated.
  Full local gate exit 0.

### The CHILD_OF walks follow at most 30 generations, and a deeper family is refused by name

- What: descendants.cypher, baseline_descendants.cypher and guard_add_child.cypher now walk
  CHILD_OF with {1,30} instead of an unbounded +. New cypher/descent_over_bound.cypher asks
  whether anyone sits 31 generations below the decedent. Both the legal settle and the
  baseline settle ask it first and refuse the death as descent_too_deep, so no descendant is
  ever cut off silently (engine.DESCENT_BOUND = 30). The entry loop check follows 30
  generations; a longer loop is refused as descent_too_deep when a death in it is settled.
  docs/family-format.md lists the new refusal.
- Why: the orchestrator's bound item. Every variable-length walk now has a stated limit and a
  named refusal past it, as the PASSED_TO walks already did (chain_too_deep).
- Checked: tests written first (they failed: no bound existed).
  - A descendant 30 generations down takes half beside a living child.
  - A 31-generation family is refused as descent_too_deep by settle and by the baseline.
  - A 30-step loop is still refused at entry.
  - Every quantified CHILD_OF walk in cypher/ is {1,30} or {31}, in exactly the four files.
  - Removing the descent check fails two tests, and so does tightening the walk to {1,29}.

  Fixture changes forced by the new bound:
  - The PASSED_TO-bound tests now marry g1 to g0 instead of making g1 g0's child, so a share
    still passes through 31 deaths while no one sits more than 30 generations down.
  - The baseline's 31st-death test becomes a descent test. The baseline gives nothing to a
    spouse, so its shares move only down CHILD_OF lines and meet the descent bound first;
    its chain_too_deep check stays in the code but cannot fire.

  Results regenerated. Full local gate exit 0.

### A six-generation family settles within a stated time, and the path count is a stated limit

- What:
  - tests/test_scale.py builds x and five generations below, three children each. Every
    generation dies a few years after its parent, and the fifth is alive. The test settles
    all 121 deaths in order and reads the holdings: 243 owners at 1/243 each, all within 5
    seconds. It measured about 0.3 seconds locally.
  - README Limits says the descendant and holdings reads follow every path, one row per path:
    a real family stays small, while a made-up graph of repeated cousin marriages can grow
    exponentially.
- Why: the orchestrator's path-explosion item: one docs line and one timing test on a
  real-sized family.
- Checked: the test passed when written, since it pins current behaviour. A positive control
  with the bound set to 0.01 seconds fails it. The README's path claim matches the comments in
  descendants.cypher ("One row per path") and holdings.cypher ("add up the paths"). Full local
  gate exit 0.

### One shared read of a family's people and links (contract R2)

- What: cypher/family.cypher returns one row with four lists, each in a fixed order:
  - people by id, each with id, name, sex, born_from, born_to, died_from, died_to, alive_on
    and spouse_election;
  - child links by parent, then child;
  - marriages by first person, then second;
  - simultaneous deaths by first person, then second.

  It takes no parameters. It is the read every client shows for the parent picker and the
  worksheet. build_graph can now write a family to a store on disk (`path=`).
  test_cypher_files.py lists family as a client read.
- Why: the orchestrator's R2: one source of truth for the people and links a page or phone
  lists.
- Checked: tests written first (they failed: no file, no path option).
  - Reed's read equals its family file: 11 people with every date as the loader parses it,
    every child link and marriage, and no simultaneous pairs.
  - A simultaneous pair appears as written.
  - A Reed store on disk reads the same through the relate CLI.

  Results regenerated. Full local gate exit 0.

### Refusal codes as one machine-readable list (contract R3)

- What: docs/refusals.json lists all 38 refusal codes with `code`, `when` (entry, settle or
  court_check), a plain `reason` and a `fix`, sorted by code, marked "Not legal advice".
  - The codes are not typed by hand. src/everyheir/refusals.py reads engine.py's source for
    every code handed to Reason, Refused or refuse, resolving module constants such as
    OUT_OF_RANGE. It adds each gap era's code from the rule book and the court check's
    earlier_death_refused, and stops with WordingError if a code has no wording or the
    wording names a code the engine cannot raise.
  - scripts/write_refusals.py writes the file; with --check it exits 1 when the file is
    stale.
  - The wording sits outside the engine digest, so fixing a sentence after the seal does not
    change the sealed engine.
- Why: the orchestrator's R3, so the page and both phones show the same words for every
  refusal.
- Checked: tests written first (they failed: no module).
  - An independent scan of engine.py, plus the gap codes and earlier_death_refused, equals
    the list's codes (at least 38, including share_arithmetic_out_of_range).
  - The committed file equals a fresh build, and the writer's --check passes.
  - Every row has a reason, a fix, a known `when`, and no em or en dash.
  - A missing or extra wording entry stops the build.
  - The born_after fix text was corrected after reading the engine: it refuses the whole
    death, so the text says so.

  Full local gate exit 0.

### The schema is now an ontology file applied by Relate (item 4)

- What: ontology/every-heir.yaml (Neo4j ontology graph spec 1.1.0) replaces the hand-written
  graph type and its constraints in cypher/schema.cypher, which is deleted.
  - Graph.new runs cypher/ontology_set.cypher (`CALL db.ontology.set($ontology)`) and
    cypher/ontology_apply.cypher (`CALL db.ontology.apply()`) on relate-db 1.5.0 and keeps the
    apply row as `Graph.applied`: "Every Heir", 96 constraints created, 0 dropped, and only
    aliases and descriptions skipped.
  - The 96 constraints cover seven kinds: node key, node and relationship property existence,
    node and relationship property type, and relationship source and target label.
  - The file declares five labels (the label Rule is kept; other words for it are aliases
    only), nine relationship types and every property the Cypher files read or write,
    including the list-valued `problems`, `person_problems` and `unsettled_line_counts`.
  - A new store gets `relate.yaml` ("version: 1", "preview: [ontology]") before its first open,
    so later opens enable the ontology with no RELATE_PREVIEW variable. A folder with no
    manifest.json counts as new.
  - The ontology file joins the engine digest.
- Why: the orchestrator's item 4. The ontology travels inside the store, so the CLI, MCP and
  the WASM clients enforce the same schema the Python engine applies.
- Checked: tests written first (they failed: no ONTOLOGY in everyheir.cypher, then the
  empty-folder store test failed with "preview feature 'ontology' is not enabled").
  - The apply row, and that the constraint kinds equal the seven above.
  - One refused write per constraint kind, each raising ConstraintValidationFailed.
  - Applying over a node that breaks the ontology is refused and names the element.
  - Every label, type and property the Cypher files use is in the ontology, and the reverse.
    Removing one declared property, or declaring an unused one, failed the test (both tried,
    then restored byte for byte).
  - A store made by Graph.new, in a new or an existing empty folder, opens read-only in a
    fresh `python -I` with RELATE_PREVIEW removed and returns the ontology; a writable copy
    refuses a Person with no name.
  - Editing the ontology file changes the engine digest.
  - The `sex`, MARRIED and Rule descriptions were corrected against the code before commit
    (the engine takes F, M or no value; divorce is not modeled; release needs a person check).
  - Both committed court-check results regenerated (engine digest only).

### The eight held-out opinions, fetched from the Caselaw Access Project

- What: eight entries in sources/manifest.json, copied from the cap-ga-157-183 (Reed v. Norman)
  pattern, and the eight CAP bulk JSON files they name under sources/cap/:
  - Bell v. Carter, 138 Ga. 530 (1912)
  - Brittain Bros. Co. v. Davis, 174 Ga. 1 (1931)
  - Frady v. Irvin, 245 Ga. 307 (1980)
  - Gigger v. White, 277 Ga. 68 (2003)
  - Hughes v. Heard, 215 Ga. 156 (1959)
  - Jones v. Alexander, 163 Ga. App. 278 (1982)
  - Payton v. Johnson, 228 Ga. 810 (1972)
  - Roach v. Roach, 285 Ga. 389 (2009)
- Why: the held-out family files quote these opinions, so the loader needs the pinned bytes
  before the families are added. The entries name opinions only.
- Checked: scripts/fetch_sources.py exit 0.
  - All 24 sources are ok: every download passed its content check, and the 16 existing
    sources show no drift.
  - For all eight new opinions, the recorded SHA-256 and byte count equal the cross-check
    values taken from the same URLs on 2026-12-02. So do the files on disk.
  - The opinion texts were not opened.
  - Full test suite passes.

### The eight held-out family files, one commit each

- What: the eight held-out family files from the sealing agent, copied byte for byte into
  families/. They hold facts only, and each one is committed on its own.
- Why: the held-out court test. Each file is committed before any check-opinions run on it, so
  its facts cannot be tuned to the engine's output. The answers stay sealed by SHA-256 until
  the sealed replay is committed.
- Checked: for each file, its SHA-256 equals the sealing agent's digest list. Its id matches
  its file name, its set is held-out, and its rules_sha256_at_encoding equals the frozen rules
  hash b0593d53b97e. The committed blob was re-hashed after each commit.
  - Bell v. Carter, 138 Ga. 530 (1912)
  - Brittain Bros. Co. v. Davis, 174 Ga. 1 (1931)
  - Frady v. Irvin, 245 Ga. 307 (1980)
  - Gigger v. White, 277 Ga. 68 (2003)
  - Hughes v. Heard, 215 Ga. 156 (1959)
  - Jones v. Alexander, 163 Ga. App. 278 (1982)
  - Payton v. Johnson, 228 Ga. 810 (1972)
  - Roach v. Roach, 285 Ga. 389 (2009)

### The held-out family digests and the sealed answers hash

- What: two files, copied byte for byte from the sealing agent.
  - families/held-out-families.sha256: one "<sha256>  <file name>" line per held-out family.
  - families/held-out-answers.sha256: the hash of held-out-answers.json, which stays absent.
- Why: `check-opinions --seal` refuses unless both are committed and every held-out family
  file matches its listed digest. The answers file can only be revealed against this hash.
- Checked: both files equal the sealing agent's files (cmp). The digest list equals the list
  in the sealing agent's message. The answers hash is bf201ce37e99, unchanged.

### The sealed held-out replay

- What: results/held-out-sealed.json and the refreshed results/check-opinions-release.json, both
  from one release-mode run of
  `everyheir check-opinions --seal --write --engine 552ba1d7edfc...`.
  - The record names rules b0593d53b97e, engine 552ba1d7edfc and answers hash bf201ce37e99.
  - It holds the eight held-out families, each with its file SHA-256 and every predicted
    death and holding.
  - Of the nine held-out deaths, 3 settle and 6 are refused, each with its refusal code.
- Why: the predictions are fixed in git before the answers file is revealed, so the comparison
  that follows is blind.
- Checked:
  - The seal gate passed (exit 0, nothing on stderr). That gate requires all of these:
    no answers file present, the answers hash committed, release mode, no load errors,
    the engine digest equal to the one given, the rules equal to rules/frozen.json, every
    held-out file equal to its listed digest, and every family encoded under the frozen rules.
  - The loader and a release-mode graph build accepted all eight files first.
  - The engine digest was printed just before the run: 552ba1d7...589962.

### Development results with the held-out families

- What: results/check-opinions-development.json regenerated with
  `everyheir check-opinions --development --write`, run after the sealed record was committed.
- Why: the committed results must equal a fresh run, and the held-out families now load. The
  sealed record is release mode only and does not change.
- Checked: the command exited 0 with nothing on stderr. The development summary is unchanged
  at 9 of 9 decided figures matched. Held-out figures stay sealed (0 of 0). Full test suite
  passes (356).

### Held-out answers revealed and compared, blind

- What: families/held-out-answers.json, copied from the sealing agent after the sealed record
  (2da54fc) was on GitHub, and results/check-opinions-release.json from
  `everyheir check-opinions --write` in release mode. The engine digest was printed just
  before the run: 552ba1d7...589962. All eight held-out families compare as blind.
- Result, as printed:
  - held-out set: 8 families; figures a court decided: 3 of 7 matched, 0 mismatched,
    4 refused (survivorship_unclear: 3, election_unknown: 1, spouse_not_covered: 1); the
    equal split matched 1 of 7
  - families matched 2, mismatched 0, refused 3, with no decided figure 3; other figures 17;
    left open by the court 0
  - The refusal counts are per code, not per figure: one figure carries both
    spouse_not_covered and election_unknown.
- Why: the held-out court test. The predictions were committed before the answers existed in
  the repo. Nothing is tuned after this; any later rule or engine change makes a labelled
  rerun, not a blind result.
- Checked: the answers file's SHA-256 equals the committed bf201ce37e99... before use (and cmp
  equals the source). The run exited 0 with nothing on stderr, and every held-out family
  printed "answers revealed; blind".

### Development results after the reveal

- What: results/check-opinions-development.json regenerated with
  `everyheir check-opinions --development --write` after the answers were committed.
- Why: the committed results must equal a fresh run. The sealed record is release mode, so in
  development mode all eight held-out families are labelled "rerun, not blind" and kept out of
  the held-out counts; the release comparison stands as the blind result.
- Checked: exit 0, nothing on stderr. The development set is unchanged at 9 of 9 decided
  figures matched. The held-out line reads 0 families, with "8 rerun, not blind, kept out of
  these counts; the sealed record stands".

### The require-match test after the reveal

- What: test_require_match_fails_while_any_decided_figure_is_not_matched now runs its
  release-versus-development check on a copy holding Reed v. Norman alone. Its last line asserts
  the true post-reveal answer: `everyheir check-opinions --require-match` on the repo exits 1
  with "not every figure a court decided matched".
- Why: the test assumed Reed's were the only decided figures. After the reveal, 4 held-out
  figures a court decided are refused, so exit 1 is the honest result. No engine, rule or CLI
  code changed; nothing in CI runs --require-match.
- Checked: the clean-worktree gate on the reveal commits failed on this one test and pushed
  nothing. The changed test passes, and the full suite passes (356).

### A shape test for the refusal list's `when` field

- What: test_when_is_a_flat_list_of_strings_in_the_committed_file reads docs/refusals.json as
  written. It asserts that every `when` is a flat, sorted, non-empty list of distinct strings
  from entry, settle and court_check.
- Why: the orchestrator asked for a test on the shape. A nested `[["settle"]]` was reported,
  which turned out to be a printing error on the reader's side; the file was flat all along.
- Checked: the committed file passes. Four planted bad rows all fail the check: a nested
  list, a bare string, an unsorted list and an empty list.

### Plainer refusal wording for the page and the phones

- What: refusal wording in src/everyheir/refusals.py, and docs/refusals.json regenerated.
  - Every "Nothing in the family file changes this." now reads "Nothing you can add
    changes this."
  - survivorship_unclear and no_living_descendants say "Add a date when they were known to
    be alive, if the record shows one." instead of naming a field.
  - bad_value says "Check this entry's format."
  - already_settled and facts_frozen use the "worked out" wording, split into reason and fix
    as approved.
  - rule_date_disputed takes its reason from a new GAP_REASONS table in refusals.py instead of
    the rules file's gap_reason. table() refuses gap wording for a code that is not a gap era.
- Why: the orchestrator's wording pass. People type into screens and never see a file, so the
  screen text names no field and no file. Overriding the gap reason in refusals.py leaves
  rules/georgia.json, and so the frozen rules hash, unchanged.
- Checked: tests written first (they failed on the old wording, on "family file" in the fix
  text, and on the missing gap_reasons argument).
  - Every row's reason and fix contains no snake_case field name, no "docs/" and no ".md" or
    ".json".
  - write_refusals.py --check passes, and the full test suite passes (360).
  - The engine digest is 552ba1d7...589962 before and after. refusals.py is outside it, and
    the results files did not change.

### jsonschema in the dev tools

- What: jsonschema and types-jsonschema added to the dev dependency group (uv.lock updated).
- Why: the export's format is a JSON Schema (data/export/schema.json) that the page builds its
  types from, and the export tests validate every committed export against it.
- Checked: `uv add --dev` resolved and installed jsonschema 4.26.0. mypy is strict and clean
  with the stubs. Nothing on the runtime dependency list changed (relate-db==1.5.0 only).

### One export per family, with its schema (E8, part 1)

- What: src/everyheir/export.py, scripts/build_store.py, data/export/schema.json and nine
  exports in data/export/, one per family file.
  - Each export holds the family's facts as the store reads them back (family.cypher and
    tract_holders.cypher). It also holds each death in replay order (settled, era, person
    check, codes, and shares with their quote ids), plus every tract's owners at the end of
    each settled death's date range: the same timeline the court check seals.
  - Numbers are digit strings. The mode is release.
  - It names relate_version, rules_sha256 and engine_sha256, and not the store's hash: a
    Relate .rl is not byte-reproducible, and the export is.
  - `build_store.py --check` rebuilds in a temporary folder and compares the export bytes.
  - test_cypher_files.py: `family` is no longer a client-only read, because the export calls
    it.
- Why: E8. The page's worker replays an export and the phones read it for their first-launch
  check, so the fixture is what the Python producer wrote, never a hand-built shape.
- Checked: tests written first (they failed: no module).
  - The schema is valid draft 2020-12 and every committed export matches it. It refuses an
    extra key (store_sha256) and a number written as an integer.
  - Each committed export equals a fresh build, and two builds give the same bytes.
  - Facts counts equal the store's and the family file's.
  - Expected owners and as-of dates equal the release court check's timeline for all nine
    families, and each death's outcome equals the court check's.
  - Reed ends with J. C. Reed at 5/8 and the Normans at 1/8 each.
  - A planted wrong share made three tests and `--check` fail; restored.
  - The engine digest is 552ba1d7...589962 before and after; no engine or Cypher file changed.

### The committed store and its manifest (E8, part 2)

- What: src/everyheir/store.py, data/every-heir.rl, data/MANIFEST.sha256, tests/test_store.py,
  a README section on rebuilding the data, and build_store.py now writes the store and the
  manifest too.
  - The store holds Reed v. Norman with every death settled in release mode. It is built as a
    folder store by the unchanged Graph.new, which applies the ontology and writes the preview
    opt-in in-band, then copied into one .rl with `relate clone`. engine.py is untouched, so
    the sealed engine digest stays as it was.
  - MANIFEST.sha256 lists the .rl as built, every file in data/export and rules/georgia.json.
  - `--check` compares the exports byte for byte, a rebuilt folder store's node and
    relationship counts, labels and types against the committed .rl, and the manifest
    against the committed files. It never compares the .rl's bytes and needs no relate CLI.
- Why: E8. The page, both phones, the CLI and MCP open one committed store. A Relate 1.5.0 .rl
  is not byte-reproducible (node segment names are random), so the manifest pins the file as
  built and every rebuild check compares content.
- Checked: tests written first (they failed: no module).
  - A read-only open refuses a write and leaves the file's SHA-256 unchanged.
  - A fresh process with no RELATE_PREVIEW opens it with the ontology and 96 constraints.
  - Its holdings at each as-of date equal the Reed export's.
  - A rebuilt folder store has the committed counts. Two .rl builds differ in bytes and hold
    the same counts.
  - Every manifest hash matches its file.
  - A planted wrong store hash in the manifest failed two tests and `--check`; restored.
  - The engine digest is 552ba1d7...589962 before and after.

### The store check compares content, and a build keeps a current store

- What: store.py gains `content` (every node and relationship as sorted JSON lines),
  `holdings` (the owners the store returns at each of the export's as-of dates), `problems`
  and `stage_if_stale`.
  - `build_store.py --check` now compares the committed store's owners at every as-of date with
    the fresh Reed export, and every node and relationship with a rebuilt folder store. It
    used to compare node and relationship counts only. It prints "store is current".
  - A plain build rewrites data/every-heir.rl only when that check fails, staged in the
    temporary folder with everything else, so a build that changes nothing in the store keeps
    its bytes and the hash MANIFEST.sha256 pins.
  - The two comparison reads are inline in store.py, not in cypher/, because every file there
    is part of the sealed engine digest.
- Why: counts miss a changed share or a changed name. Rewriting the .rl on every build would
  change its hash (its bytes are not reproducible) whenever any other committed file changed,
  so the page and the phones would see a new store with nothing new in it.
- Checked: tests written first (three failed: no function).
  - A store built from Reed with the land held at 1/2 has the same counts as the committed one
    and is reported stale by its owners.
  - A rebuild with one person renamed is reported stale by content alone.
  - The committed store is current, staging writes nothing for it, and a missing store is
    staged and then current.
  - `build_store.py` run on the committed tree printed "kept the current data/every-heir.rl";
    the store's SHA-256 stayed a1d7d325...a6e76 and nothing under data/ changed.
  - scripts/ci_local.sh exit 0.
  - Engine digest unchanged.

### Split the export writer so test vectors can share it

- What: export.build now checks the family file and hands off to a new export.document, which
  enters the family, settles its deaths in release mode and writes the export. A caller that
  has checked its family another way (the test vectors) uses document directly.
- Why: the vectors must come from the very code that writes data/export, not a copy of it, so
  the page and the phones test against one format.
- Checked: no change in output. `build_store.py` rewrote all nine exports byte for byte the
  same and kept the store. The export tests pass. Engine digest unchanged.

### Seeded test vectors in the export format (E8, part 3)

- What: src/everyheir/vectors.py, vectors/random.json (500 vectors, seed 20261204),
  tests/test_vectors.py, "test-vector" added to the schema's `set` values, the manifest's
  schema line, and a README paragraph.
  - Each vector is a made-up family named by role: one tract held whole by one person, a
    spouse in about two of three, up to five children (most also the spouse's), and
    grandchildren.
  - Death dates come from the rule book's own era spans, weighted to the person-checked eras.
    Some heirs die later, so a vector can replay several deaths. A few dates are year ranges
    overlapping a death.
  - The expected values are export.document's output in release mode, the same code that
    writes data/export.
  - `python -m everyheir.vectors --check` compares without writing.
- Why: E8 and plan 9.3. The page's worker and both phones replay these and must agree with
  the Python engine, on far more shapes than the nine court families. The file name keeps the
  existing vectors/ folder (vectors/edits.json was there first).
- Checked: tests written first (they failed: no module).
  - The same seed gives the same bytes, and another seed other bytes. The committed file
    equals a fresh build.
  - Every vector matches the export schema and is labelled test data with role names only.
  - Every settled death's shares and every as-of date's owners add up to 1.
  - Coverage: 518 settled deaths across all three checked eras (261, 152, 105), 307 vectors
    with owners, 142 replaying two or more deaths, and ten refusal codes, including
    survivorship_unclear 45, election_unknown 44 and earlier_death_refused 172.
  - Planted errors failed the tests and `--check`: a real-looking name, a changed held share,
    and a changed expected share. The file was restored byte for byte.
  - `build_store.py` kept the store; only the manifest's schema line changed.
  - Engine digest unchanged.

### Every Cypher statement under cypher/, checked across all of src/ (post-seal engine change)

- What: the store comparison reads move from store.py into cypher/store_nodes.cypher and
  cypher/store_relationships.cypher, called by name.
  - test_cypher_files.py's scan now covers every module under src/. Any .query or .execute
    call whose statement is not query(<file>) or statements(<file>) fails: a literal, a
    constant, an f-string or a variable. Graph.query's own pass-through to Relate is the one
    exception.
  - It replaces the two older scans, which covered only engine.py's self.query calls and only
    string literals elsewhere, so store.py's named constants passed them.
  - Engine digest 552ba1d7...589962 becomes 17930a2f...b7bab16, because every file under
    cypher/ is part of it. So results/, data/export/, vectors/random.json and the manifest
    are regenerated.
- Why: the public claim is that every Cypher statement lives in cypher/. The orchestrator
  asked for the reads to move and for the change to be recorded as a post-seal change rather
  than kept out of the digest.
- Checked: the widened scan failed first on store.py lines 122 and 123. A planted set (a
  literal, a constant, an f-string, a variable outside Graph.query) is flagged exactly, and
  query()/statements() calls are not.
  - No result changed. Release and development per-family results are equal apart from the
    blind labels; every held-out family now reads "rerun, not blind: the engine changed since
    sealing".
  - The held-out summary therefore counts 0 blind families and 8 not blind. The sealed blind
    result stays in results/held-out-sealed.json, produced by engine 552ba1d7.
  - Exports and vectors are equal apart from engine_sha256, and the store was kept (content
    current).
  - 416 tests pass; build_store.py --check is current.

### Graph.new takes a .rl path, and refuses a path it cannot use by name (post-seal engine change)

- What: Graph.new(path="x.rl") makes a single-file store.
  - The .rl is made in a private temporary folder beside the target that holds a relate.yaml,
    so Relate stores the ontology preview opt-in in-band. The ontology is applied, the file is
    closed and moved into place. Nothing is left beside it, and no relate CLI is needed.
  - A folder named *.rl is refused with StorePathError ("... is a folder"). So is a path that
    already holds a store of either kind ("... already holds a store"): Graph.new loads the
    rule eras, which an existing store already holds, so it could only ever make a new store
    (a second call failed on the Rule id uniqueness constraint). Graph.open reads an existing
    store.
  - Engine digest 17930a2f...b7bab16 becomes 566c6ec0...56b09a, so results/, data/export/,
    vectors/random.json and the manifest are regenerated.
- Why: since 3dc7dd2, Graph.new made a folder at any path to hold relate.yaml, so a .rl path
  failed with "storage error: ... is a directory; .rl URIs require a file". The mobile lane
  found it; the tests used folder paths only.
- Checked: the failure reproduced on the old engine first. tests/test_graph_paths.py failed
  first (no StorePathError).
  - A new .rl under a missing folder is one file with nothing beside it. A fresh process with
    no RELATE_PREVIEW reads 96 constraints and the person written.
  - Both kinds of existing store and a folder named .rl are refused by name. A folder path
    still makes a folder store.
  - No result changed: only the 11 engine_sha256 lines in results/ and data/export/ and the
    vectors' digests differ. The store was kept. 420 tests pass.

### A log of every engine change after the seal, held by a test

- What: docs/CHANGES-AFTER-SEAL.md names the seal commit (2da54fc), the sealed engine
  (552ba1d7...589962) and rules, and says later commits don't re-run the sealed test as blind:
  any later run is labelled "rerun, not blind".
  - It has one row per post-seal engine commit: the commit, the digest it leaves, what
    changed, and whether it can change a result. Rows today: 3921da0 and 074f217, both no.
  - tests/test_changes_after_seal.py reads `git log 2da54fc..HEAD` over the engine files and
    cypher/. It fails when any such commit has no row, or when the last row's digest is not
    the current engine's. The doc must also name the sealed digest, which equals the one in
    results/held-out-sealed.json and in that file at the seal commit.
  - Only the newest row may say "this commit", and only when HEAD is that engine change, so
    an engine change can carry its own row and the next commit fills in its SHA.
- Why: the orchestrator asked for the post-seal changes to be recorded so the sealed result
  and later reruns can't be confused. A test keeps the log from going stale.
- Checked: tests written first (they failed: no doc).
  - Planted cases in the test (a missing row, a stale digest, a stray "this commit") are each
    named.
  - Dropping the 074f217 row from the real doc failed the test; restored.
  - CI checks out full history (fetch-depth: 0), so the git log works there.

### check-opinions prints the sealed blind result, recomputed, beside the labelled rerun

- What: src/everyheir/sealed.py and two labelled blocks in check-opinions' held-out summary.
  - "Sealed blind result (engine 552ba1d7, commit 2da54fc): 3 of 7 court-decided figures
    matched, 0 mismatched, 4 refused". It is recomputed every run from
    results/held-out-sealed.json and families/held-out-answers.json; no stored tally is read.
    Each figure is answered from the sealed predictions with court_check._share_on's steps (a
    death not settled by then stops it with its codes, a date inside a death's range is
    unclear, an owner who died with an unsettled estate stops it, otherwise the owners'
    shares add up). Verdicts, family verdicts and totals come from court_check's own
    _verdict, family_verdict and summarize.
  - "Rerun with the current engine (not blind)": court_check.summarize over the reruns, with
    their reasons. The old zero-count "held-out set: 0 families" line prints only when blind
    families exist.
  - Before recomputing, the sealed record's git blob id must equal its blob at 2da54fc
    (edb0e863...). Without git history it is checked against that id, pinned. Otherwise the
    command prints "sealed record changed since 2da54fc" and exits 1.
  - The pin applies to this repository's root only, so tests on copied roots keep their own
    sealed records.
  - Outside the engine digest (cli.py, sealed.py), which stays 566c6ec0...56b09a.
- Why: after the post-seal engine changes every held-out family is a labelled rerun, and the
  summary counted none, so the keyless command no longer showed the blind result. The
  orchestrator asked for both blocks, the recomputation, and the seal-commit check.
- Checked: tests written first (they failed: no module).
  - All 24 held-out figures answered from the sealed record equal the reveal's graph answers
    at 0d6fec7 and the current release results: share, verdict and codes.
  - The sealed totals equal the reveal's summary.
  - Both printed blocks equal recomputations.
  - Across all nine families plus first-death-only variants, at the day before, first day,
    last day and day after every death's range, for every owner and all owners together, the
    record's answer equals _share_on on the graph. This covers shares, unsettled-death codes,
    as_of_unclear and owner_estate_unsettled. The share-range code path is not reached by any
    family.
  - Four mutants (dropped codes, dropped sealed states, dropped unclear, dropped estate check)
    each failed a test.
  - A planted edit (one "true" made "false") and an appended newline each stop the command
    with the message and exit 1.
  - The pin equals git's blob at 2da54fc. --development exits 0. scripts/ci_local.sh exit 0.

### scripts/store_opens.py opens the committed store as a reader would and checks it

- What: `uv run python scripts/store_opens.py data/every-heir.rl` (or any .rl with
  `--sha256 HEX`). It removes RELATE_PREVIEW before Relate is imported, then checks, in order:
  - the file exists;
  - its SHA-256 is the one data/MANIFEST.sha256 lists for data/every-heir.rl, or --sha256;
  - it opens read-only and reports Relate 1.5.0, read from the store (engine_version.cypher);
  - the owners it returns on both as-of dates equal data/export/reed-v-norman.json
    (store.holdings);
  - its SHA-256 is unchanged after opening.
  It then prints the owners on 1920-12-31 with the names the store holds, and "Not legal
  advice." Any failure prints the reason and exits 1, with no traceback.
- Why: the planned judge quick-start opens the committed store, so one command shows the
  committed file is the one the manifest pins and still returns the court case's owners with
  no environment set up.
- Checked: tests written first, and they failed (no script).
  - The committed store passes, with RELATE_PREVIEW=ontology set in the caller.
  - A wrong --sha256 fails with "does not match the expected sha256".
  - A store built with a planted half share fails with "holds other owners".
  - A missing path fails with "does not exist" and no traceback.
  - With RELATE_PREVIEW=not-a-feature, which Relate rejects on open, the script still passes.
    With the removal deleted (a mutant), that test fails.
  - ruff, mypy and pytest pass.

### export.settle_in_order keeps each death's Settlement or Refusal

- What: export.replay is split in two. settle_in_order(graph, raw) settles the deaths in the
  file's order and returns (person, Settlement | Refusal | None), where None marks a death not
  replayed because an earlier one was refused. replay builds the same dicts as before from it.
- Why: the coming `everyheir holdings` command prints each settled share's statute line and
  source, and each refusal's messages. The export dicts drop both, and court_check's replay
  is inside the sealed engine digest. export.py is not, so the engine digest stays 566c6ec0.
- Checked: a new test shows settle_in_order and replay name the same deaths in the file's
  order (Jones v. Alexander: a Settlement, then a Refusal). build_store.py --check reports
  every export, the store and the manifest current, and vectors --check reports random.json
  current, so no output changed. ruff, mypy and test_export pass.

### everyheir holdings: who owns each tract of one family on a date

- What: `uv run everyheir holdings --family ID --asof YYYY-MM-DD [--development]`.
  - It replays families/ID.json in release mode (or development), with settle_in_order.
  - Every death that began on or before the date is listed, settled or refused, in the file's
    order. A settled death shows its rule era, each heir's share of that estate tagged with
    its statute line, and the engine's assumptions. A refused death shows each reason's code
    and message. Later deaths are named as "not counted".
  - Each statute line used is printed once, verbatim, with its source URL.
  - Then each tract's owners on the date, with a total, and "Not legal advice."
  - No answer (exit 1, with the reason) when a death by that date is not settled, or when a
    death's date range includes the date (as_of_unclear). Exit 2 for an unknown family (the
    known ones are listed) or a date that does not parse.
  - In development mode a settlement in an era no person has checked is marked "not yet
    person-checked".
- Why: the judge quick-start needs one command that answers "who owns what on this date" for
  any committed family, and shows the statute line and source behind every share.
- Checked: tests written first, and they failed (no command).
  - Reed v. Norman on 1920-12-31: owners equal data/export/reed-v-norman.json. Every settled
    share's row names its quote id, and that quote's text and URL are printed.
  - Before any death: the original holders. On 1910-01-01: the later death is named and not
    counted, and the owners equal the engine's holdings.
  - 1920-06-01, inside Rachel Norman Reed's death range: no answer, as_of_unclear.
  - Bell v. Carter: no answer, with every refusal reason's code and message.
  - Gigger v. White's 1982 era is refused in both modes. No committed family dies in the one
    machine-verified era no person has checked (ga-1968-gap), so the development marker is
    tested on a real settlement with its flag cleared.
  - An unknown family and a bad date are refused by name.
  - Two mutants (the unclear check and the unsettled check removed) each fail a test.
  - The engine digest stays 566c6ec0. The full suite passes (445).

### The sealed block prints the record's blob id, so it reads the same in a shallow clone

- What: the sealed block's last line now ends "the record is byte for byte the file committed
  at 2da54fc (git blob edb0e8639bc4)" instead of naming what the record was checked against.
  The check itself is unchanged: git's blob at 2da54fc when that commit is present, else the
  pinned id, which a test holds equal to git's.
- Why: the submission kit's smoke test runs the README quick start in a `git clone --depth 1`,
  where 2da54fc is missing. The old line then read "checked against the pinned blob id" in
  place of "its git blob", so expected text pasted from a full clone would not match.
- Checked: a test written first failed on exactly that line. It runs check-opinions in the
  repo and in a copy with no git history, and now finds the sealed and rerun blocks identical.
  The full suite passes (446).

### README: setup, the keyless quick start in the kit's JUDGE blocks, and three ways to ask the store

- What: a "Setup and run" section before "Rebuild the data".
  - JUDGE-QUICK-START holds `uv run everyheir check-opinions`. JUDGE-EXPECTED holds the
    sealed blind result line. Both are one fenced line, the form the submission kit's smoke
    test reads.
  - The last nine lines the command prints are pasted below, from a run, and each block is
    explained: Reed v. Norman, the sealed blind test, and the labelled rerun.
  - "Ask the store yourself" prints three lines: `everyheir holdings`, `store_opens.py`, and a
    relate CLI 1.5.0 line that runs cypher/holdings.cypher on data/every-heir.rl read-only,
    with J. C. Reed's row (5/8 by two paths) pasted from its output.
- Why: the judge path needs one keyless command with expected output, and a way to query the
  committed store directly. The relate CLI line was a plan item marked not verified.
- Checked: tests/test_readme.py, written first, failed with no section. It now checks:
  - both JUDGE blocks with the kit's own pattern;
  - the expected line is a line of a fresh check-opinions run, and the pasted lines are its
    exact ending;
  - each of the three printed commands exits 0 under `bash -euo pipefail`, holdings and
    store_opens print what they claim, the relate CLI prints the pasted row, and the store's
    SHA-256 and the data folder's files are unchanged afterward.
  - The relate CLI line was run by hand on the committed store first. A bare date fails
    ("invalid parameter JSON"), so the date is passed as a JSON string.
  - The warm run took 0.3 s on this Mac. Python ">=3.12" is from pyproject.toml. 2da54fc is
    an ancestor of 0d6fec7, the commit that first added families/held-out-answers.json.
  - No em dash, en dash, curly quote, semicolon or listed AI word in the new prose.

### judge-demo.sh: the quick start runs with uv or, without it, a hash-pinned pip venv

- What: scripts/judge-demo.sh is now the README's JUDGE-QUICK-START command.
  - With uv it runs `uv run --frozen everyheir check-opinions`.
  - Without uv it checks for Python 3.12 or later (exit 2 with a reason if not), makes
    .venv-pip with `python3 -m venv`, installs requirements.txt with `--require-hashes`, then
    `pip install --no-deps -e .`, and runs `everyheir check-opinions`. Install output goes to
    stderr. Extra options pass through.
  - requirements.txt is `uv export --frozen --no-dev --no-emit-project --no-header`: relate-db
    1.5.0 with the hashes of all six wheels in uv.lock. .venv-pip is gitignored, and is kept
    apart from uv's .venv because a uv-made venv has no pip.
  - The README says what each branch does, keeps uv as the fast path, and notes that bash and
    Python 3.12 or later are needed.
- Why: judges may not have uv, and the kit's default smoke image has none.
- Checked:
  - tests/test_judge_demo.py: requirements.txt equals a fresh export from uv.lock; with uv the
    script prints the README's expected line; with PATH=/usr/bin:/bin (no uv) and a Python
    that fails the version check, it exits 2 with the reason, prints nothing on stdout and
    makes no venv. Two mutants (a stale requirements line, the version check removed) each
    fail a test.
  - The kit's clean_clone_smoke.sh ran in its own `--inside` mode on the default
    python:3.13-bookworm image (digest ee1a30c3...; no uv in it), with this commit's tree
    cloned at depth 1 from a read-only mount (the repo is private, so its https mode can't
    clone). "README quick start passed" on linux/arm64 and on linux/amd64 (x86_64). This entry
    was added to the commit after the smoke ran.
  - The warm run through the script took 0.3 s on this Mac. test_readme passes with the new
    command.
  - Not pinned: pip fetches the build backend (hatchling>=1.25, from pyproject.toml) for the
    editable install.

### README: the MCP client config, verified by a stdio handshake on the committed store

- What: "Ask the store yourself" gains an MCP client config (`mcpServers.every-heir`: `relate
  serve --mcp stdio --read-only --database data/every-heir.rl`, DO_NOT_TRACK=1). It names the
  two tools, says writes are refused and the store opens read-only, and shows how to ask
  `read_cypher` for the holdings.
- Why: the MCP line was a plan item marked not verified.
- Checked: tests/test_mcp_door.py, written first, failed with no config block. It reads the
  config from the README and starts the server exactly as written, from the repo root:
  - initialize: serverInfo relate-mcp 1.5.0;
  - tools/list: exactly read_cypher and get_schema, both readOnlyHint;
  - read_cypher with cypher/holdings.cypher on reed-premises at 1920-12-31: eight rows,
    J. C. Reed 5/8 by 2 paths, equal to the README's relate CLI line's rows;
  - three writes (CREATE, MATCH ... SET, MATCH ... DETACH DELETE) each come back isError
    ("Only MATCH queries are allowed for read-query"), and later reads find no probe
    property and J. C. Reed still there;
  - the server's log says it "opened the store read-only", and the store's SHA-256 and the
    data folder's files are unchanged.
  - The full suite passes (453). No em dash, en dash, curly quote, semicolon or listed AI word
    in the new prose.

### Model test: the case list and the targets, fixed in eval/scoring.json

- What: `src/everyheir/modeltest/cases.py` picks the families the with/without-graph model test
  runs and the targets each answer is scored against, and writes them to `eval/scoring.json`.
  The list is every held-out family whose deaths all fall in verified eras and that has a court
  figure: bell, frady, jones, payton and roach (matched and refused alike). Brittain and hughes
  are listed apart with "no court figure to score", and gigger with "era not verified:
  ga-1982-unread". Reed v. Norman is a separate development block. A target is one court figure
  (owners, tract, date, fraction), the same ones the court check uses. Its truth comes from the
  sealed blind record: the 3 figures the sealed run decided are scored against the court's share,
  and the 4 it refused are "cannot determine", with the sealed codes as the accepted refusals.
- Why: the plan review (Codex 4) found the model test had no fixed targets and no refusal format.
  These have to be committed before the first keyed call.
- Checked: `tests/test_modeltest_offline.py`, tests written first and seen failing:
  `test_case_list_ignores_court_check_result` patches the court check and the sealed recompute
  to raise and still gets the same list; the targets equal the court check's decided figures;
  the truth equals the sealed verdicts (3 shares, 4 refusals); Reed has 9 targets with J. C. Reed
  at 5/8; the committed scoring file equals a fresh one. A mutant that dropped refused families
  from the list failed 4 tests. ruff, ruff format, mypy clean.

### Model test: the facts text both arms read, with no court figure in it

- What: `src/everyheir/modeltest/facts.py` renders one family as the text both arms read: the
  facts the engine itself takes (people with dates, sex and any widow's election, parent and child
  links, marriages, deaths the record cannot order, the first owners' shares, the order of deaths),
  the verbatim text of every rule era and survivorship rule that covers a death, and the questions
  (t1, t2, ...: what fraction of a tract the named owners held on a date). It leaves out the case
  name, the citation, every opinion quote and note, and the family and target ids. Arm A then gets
  the refusal codes (the engine's settle codes plus the court check's as_of_unclear and
  owner_estate_unsettled, each with its reason). Arm B gets the tool instructions.
  `court_figure_hits` finds a court figure written as a fraction, a decimal, a percent or in words.
- Why: plan 6.3 needs byte-identical facts text in both arms and no court figure in any prompt.
- Checked: tests written first and seen failing: `test_both_arms_get_identical_facts_text` (same
  bytes, same SHA-256, at the start of both prompts); every engine input is in the text and no case
  name, cite or id is; `test_no_prompt_or_tool_reply_contains_a_court_figure` finds no figure in
  either arm's prompt for all 6 cases; its positive control plants 1/6 as "1/6", "1 / 6",
  "one-sixth", "one sixth", "0.167" and "16.7%" in a real prompt and finds each. ruff, ruff format,
  mypy clean.

### Model test: arm B's tools, each a call into the engine

- What: `src/everyheir/modeltest/tools.py` gives arm B seven strict tools (add_person,
  add_child_link, add_marriage, record_election, set_first_owner, settle_all, read_holdings). Each
  entry is checked on a live graph as it is made. settle_all builds the graph from what was entered
  and settles the deaths in the order given with the court check's own replay (the first refused
  death stops every later one). read_holdings reads owners from that graph. Every refusal comes
  back as {code, reason, fix}: the engine's code and message, and the fix from the refusal table
  (plus three tool codes: unknown_tool, settle_first, as_of_unclear). The scorer reads each target
  with the court check's own _share_on on that graph, so the model never states a share. A call
  refused and then made again successfully is counted as a recovery.
- Why: plan 6.3 arm B (model plus graph), and EXTRA-MILE 32 (an agent recovering from a fix-it
  error).
- Checked: tests written first and seen failing. `test_tool_answers_equal_the_engines_from_the_same_facts`
  enters all 6 case families through the tools and gets the court check's own answer for every
  target, read_holdings' reply agrees with it, and no reply but read_holdings holds a court figure
  (read_holdings shows what the graph computed from the entered facts). tools.py names no answers
  file, sealed record or truth field. `test_tools_refuse_with_code_reason_fix` (9 bad calls),
  `test_a_refused_call_can_be_corrected` (child linked before its parent, then fixed: 1 recovery),
  strict schemas with every property required, and no case has a death order the tools cannot
  enter. A mutant that let read_holdings skip unsettled deaths failed the answer test. ruff, ruff
  format, mypy clean.

### Model test: one scorer for both arms

- What: `src/everyheir/modeltest/scoring.py` scores one answer (a share, refusal codes, or
  nothing) against one target. Where the recorded facts decide the target, only the exact
  fraction is right. Where they do not, only a refusal with at least one accepted code is right. A
  share stated there is wrong, and whether it equals the court's figure is recorded beside it.
  `count` gives the three counts the headline prints per arm: matched of the targets the facts
  decide, refused with an accepted reason of the ones they do not, and other, plus the recorded
  "stated the court's figure where the recorded facts don't decide". It also holds arm A's
  structured-output schema (one entry per question: target_id, num, den, refusal_code, all
  required) and reads arm A's reply strictly: a malformed, repeated or missing answer is no answer.
- Why: plan 6.3's checker, with the headline wording the orchestrator set today so that no refusal
  reads as a match and no lucky guess is hidden.
- Checked: tests written first and seen failing: `test_scoring_is_exact_fraction_equality` (2/12
  matches 1/6, 1667/10000 does not), accepted and wrong refusal codes, a stated share where the
  facts do not decide (wrong, court figure recorded), strict reading of arm A (zero or negative
  denominators, a share and a code together, a JSON true as a number, duplicates, missing), the
  schema's enums, and the counts. A mutant that accepted any refusal code failed. ruff, ruff
  format, mypy clean.

### Model test: the runner, its ceilings and the dollar cap

- What: `src/everyheir/modeltest/runner.py` makes one run of one arm on one family, and a batch of
  runs. Every request names claude-opus-5-5 and no fallback, sets effort "high" and max_tokens
  16,000, and sends no temperature and no thinking setting. Arm A asks for the structured answer;
  arm B gives the seven strict tools with tool_choice auto and loops on tool_use, appending each
  reply whole. A run that hits a ceiling is an infrastructure error, recorded and never scored:
  the 300 s request timeout after 2 retries with jitter (timeouts and 5xx only), 40 tool turns, 15
  minutes of wall clock, $1.50 per run from each reply's own usage, a reply naming another model,
  or max_tokens. A safety refusal (stop_reason "refusal") is counted and answers nothing. The
  batch reserves each call's worst-case cost before making it and stops before any call that could
  pass --max-usd, then lists the runs it did not make. Each record keeps the prompt, facts and
  spec SHA-256, tokens, dollars, seconds, tool turns, recoveries, each answer, each score and the
  difference from the truth. `client.py` is the only file that imports the SDK: anthropic 2.14.0,
  pinned in a new optional extra `model-test` (and in the dev group, so mypy checks it). The key
  is read from ANTHROPIC_API_KEY by the SDK and never written anywhere. requirements.txt and the
  keyless quick start are unchanged.
- Why: plan 6.3's request settings, ceilings, no-fallback rule and dollar cap, so the Dec 4 smoke
  and the Dec 5 pilot run on tested code.
- Checked: offline only, with a fake client (no key, no network). The runner tests ran red against
  a missing module, then green: `test_request_names_no_fallback_model`,
  `test_runner_stops_at_max_usd` (12 jobs, $1.00 cap: spent stays under, the rest are listed in
  order), `test_turn_cap_and_timeout_are_errors_not_wrong_answers` (40 turns, 3 attempts on a
  retryable error, 1 on any other, the wall clock, max_tokens), arm A scored against the truth,
  arm B entering Reed through the tools and scored from the graph, a safety refusal, and the retry
  classification on the SDK's own error types (429 and 4xx are not retried). Mutants that dropped
  the budget check, one retry, the turn cap or the model check each failed a test. Full suite 485
  passed. ruff, ruff format, mypy clean.

### Model test: records, the summary, and a keyless check of both

- What: `src/everyheir/modeltest/records.py` writes each batch to
  `eval/records/<label>/runs.json` (one record per run) and `summary.json` (per block, per arm, per
  run: matched of the targets the facts decide, refused with an accepted reason of the ones they
  do not, other, and the recorded "stated the court's figure where the recorded facts don't
  decide"; plus right-in-runs per target, infra errors, safety refusals, recoveries, p50 and
  slowest seconds, dollars and tokens). Held-out and development (Reed) are separate blocks, never
  added. `check` needs no key: it re-scores every recorded answer against `eval/scoring.json` and
  compares the result with summary.json, compares every record's prompt hash with the committed
  prompt file, and checks by git ancestry that the last change to `eval/prompts/`,
  `eval/scoring.json` or `eval/PREREG.md` came before the first commit that adds a record.
  `eval/prompts/` now holds the exact prompt each case sends per arm, arm A's answer schema per
  case, and arm B's tools.
- Why: plan 6.3's output and its machine-checked order (the same idea as gate condition C2).
- Checked: tests ran red against a missing module, then green:
  `test_check_fails_when_records_predate_prereg` builds throwaway repos (records first, a prompt
  changed after the records, no pre-registration at all, and the right order, which passes); the
  committed prompt files equal what the code sends; the summary of a fake two-run batch has 3 of 3,
  4 of 4 and 0 other in run 1 and 0, 0, 7 in run 2, Reed's 9 of 9 in its own block, and the
  re-scored records equal it. Mutants that dropped the ancestry check or counted every answer as
  right each failed a test. ruff, ruff format, mypy clean.

### Model test: a widow's election is stated on the death it belongs to

- What: the engine reads a widow's election from the person who died (`death_context.cypher`
  reads `spouse_election` on the decedent), and the family files record it there. The facts text
  said "Widow's election: she elected..." on that line, and arm B's `record_election` took a
  `person`, so a careful model could fairly enter it on the widow, where the engine never looks,
  and get `election_unknown` for a fact it was given. The line now reads "At this person's death,
  the widow elected to take a child's part." and the tool takes `decedent`, with a description
  that says to give the person who died. `eval/prompts/` is regenerated (Payton and Reed text,
  arm B's tools).
- Why: found while building the smoke families: one entered the election on the widow and the
  engine refused. Both arms must be able to read the fact the way the engine uses it, before
  anything is pre-registered.
- Checked: a new test pins the wording on Payton's decedent line, the absence of the old label,
  and the tool's two fields. It and three tool tests that entered elections ran red, then green
  with the fix. The committed-prompts test failed until the prompt files were regenerated. Full
  suite 489 passed. ruff, ruff format, mypy clean.

### Model test: the `everyheir model-test` command, its gates and the smoke fixtures

- What: `everyheir model-test` (routed from the main CLI) has three modes. `--check` needs no key:
  it re-scores every committed record and compares prompts and order, as before. `--smoke` makes
  one run per arm on three role-named test families in `src/everyheir/modeltest/smoke.py` (a
  widow who elects a child's part, grandchildren taking a parent's share, and a survivorship
  refusal). Their truth is the engine's answer from the same facts, they have no court figure
  (`Target.court` is now optional for them alone), they are labelled "test fixture, not
  evidence", and they are written to `eval/smoke/<label>/`, never `eval/records/`. A plain run
  (`--runs 5 --max-usd 75`) sends the held-out and development cases. Every keyed run needs
  ANTHROPIC_API_KEY (from the shell, or from `.env`, read for that key and ANTHROPIC_MODEL only,
  the shell winning), the pinned model, `--max-usd` above 0 and at most 75 (default 25), and a
  clean tree. A held-out run also needs `eval/PREREG.md` committed, every prompt file equal to
  what the code sends with none extra, and `eval/scoring.json` equal to what the cases give. It
  refuses to overwrite a records folder, scans what it wrote for the key, then prints each run's
  headline, the families not run and why, any runs not made under the cap, and four limits.
  `.env.example` gains `ANTHROPIC_MODEL=claude-opus-5-5`, and the env parity test no longer lists
  the key as unread.
- Why: plan 6.3's command and its preconditions, so the Dec 4 smoke and Dec 5 pilot are one
  command each, and no held-out case can reach a model before the pre-registration is committed.
- Checked: offline with a fake client. New tests ran red, then green: missing key, another
  model, caps of 75.01, 0 and -1; `.env` read for two keys with the shell winning; a dirty tree;
  no held-out call without PREREG; the smoke run on fixtures only, with nothing under
  eval/records; `--check` with no key; a full run writing records and printing the headline,
  then refusing the same label; the CLI route; a prompt changed after registration and a stale
  prompt file each caught; the key caught in a written file. Six mutants (no hard cap, no leak
  scan, `.env` over the shell, smoke into eval/records, no PREREG check, overwriting a label)
  each failed a test. Full suite 499 passed. ruff, ruff format, mypy clean. gitleaks clean on
  the staged change.

### Model test: the court check's three groups printed apart, and the plan's limits

- What: each held-out target now carries the court check's result for its figure (matched,
  mismatched or refused) in `Target.court_check` and in `eval/scoring.json`. It is for the table
  only and never filters the list. Each run's summary row gains `by_court_check`, and the command
  prints the three groups apart, then the total ("court check matched: 3 of 3 right", "court
  check mismatched: none", ...). The printed limits now follow plan 6.3: one model, one run date
  and R runs; Arm B adds a tool loop as well as the graph; the cases are few, so counts and never
  a significance claim; the right answer where the facts decide and where they don't; the list is
  every held-out family in a verified era whatever the court check said; how many were left out
  for an unverified era and with no court figure, by name; Reed apart.
- Why: plan 6.3's Cases row says the table prints the three groups apart, then the total, and its
  limits row lists what must print with the result. Today no held-out figure is mismatched, so
  that group prints "none" rather than vanishing.
- Checked: three new tests ran red, then green: the groups are 3 matched and 4 refused, refused
  exactly where the truth is "cannot determine", none on Reed, and the same in scoring.json; a
  fake right run prints 3 of 3, none, 4 of 4, 7 of 7, and a fake empty run prints 0 of 4 refused;
  every limit line the plan names is in the printed text. Mutants that counted every answer as
  right in a group, or labelled every figure matched, each failed a test. Full suite 502 passed.
  ruff, ruff format, mypy clean.

### Model test: arm B runs agree when made six at a time

- What: a test runs every held-out, development and smoke case through arm B twice, one run at a
  time and then six at once, with a scripted model that enters the true facts through the tools.
  The answers must be identical, and every one must be right.
- Why: the smoke run sets the concurrency for the pilot and the full run, and each arm B run
  fills its own embedded Relate graph in a thread. Concurrency must change only the wall time.
- Checked: passes in about 2 s. A planted defect that made the runs share one graph session
  failed it. Full suite green. ruff, ruff format, mypy clean.

### Model test: the runner's settings pinned in `eval/config.json`

- What: `eval/config.json` holds the runner's settings as the code holds them: the model and no
  fallback, effort, max_tokens, what is not sent (thinking, temperature), each arm's request
  form, every ceiling (request timeout, retries and what they retry, tool turns, wall clock, per
  run dollars, the default and hard `--max-usd`), the prices used for cost, and R for the pilot
  and the full run. `python -m everyheir.modeltest.records` writes it with the prompts. It joins
  the files the order check watches, a held-out run refuses to start unless it equals the code,
  `--check` reports a difference, and each summary records the config's SHA-256 so `--check`
  can tell a run made under other settings.
- Why: plan 6.3 lists `config.json` in the eval folder and says the pre-registration states the
  model, the settings, R and the ceilings, which are set once from the smoke run and then never
  changed. A file the code is checked against makes "never changed" a machine check rather than a
  promise.
- Checked: three tests ran red, then green: the committed file equals the code's settings; a
  changed max_tokens is caught by the check and by the run's preflight; a config change committed
  after the first record fails the order check in a throwaway repo. Mutants that dropped the
  config from the watched files, or never compared it, each failed a test. Full suite 506 passed.
  ruff, ruff format, mypy clean.

### Every quote carries a cite and a reading text, in the store and the export

- What: each quote now has two more fields, made in one place. `cite` is the label
  `rules/georgia.json` already gives the quote, such as "Code of 1863 § 2452(4)" or "O.C.G.A.
  53-2-1(c)(3)". Clients use it as the link text, with the quote's URL as the link target. The
  rules file isn't edited, so its hash and the person checks stand. `reading_text` is the
  verbatim text with each scan line-break hyphen joined by one documented rule in `quotes.py`:
  a letter, a hyphen, one space, then a lowercase letter, so "chil- dren" reads "children".
  Nothing else changes, case included ("Her dower" stays). Each Quote node in the store holds
  both, and each family export gains a `quotes` list: every quote a settled share cites, once,
  by era and quote id, with cite, text, reading text and URL, read back from the store.
  `data/export/schema.json` describes it. The ontology adds both to Quote as must-exist
  strings, so a new graph now creates 100 constraints, not 96. The exports, the store, the manifest, the court-check
  results (engine digest only) and the test vectors are regenerated.
- Why: the web, mobile and MCP clients each show a share's statute line and source. A cite for
  link text and a readable text belong in the data, worked out once, not three times on three
  clients. Asked for by the orchestrator for the client lanes.
- Checked: `tests/test_quote_reading.py` ran red (22), then green. It pins the rule on joined and
  unjoined cases, lists all 12 joins the rule makes across the 26 committed quotes (every one a
  scan break: "chil- dren", "in- herit", "ad- vancements", "representa- tives", "pos- session",
  "advance- ments", "de- ceased"), checks every quote's cite against the rules file, shows the
  quote checker is only ever called with verbatim text and refuses the reading text as a
  positive control, reads both fields back from a fresh store, and checks each export lists every
  cited quote once. Comparing every regenerated file with the last commit, with only the engine
  digest and the new `quotes` list set aside, every one is the same. A row is added to
  `docs/CHANGES-AFTER-SEAL.md`.

### check-opinions lists each refusal code once, with its count

- What: a refused death's line now names each code once, in the order first seen, with a count
  when it repeats: "mary-a-carter  refused: survivorship_unclear x5" instead of the code five
  times. A mix stays readable: "refused: spouse_not_covered, election_unknown".
- Why: the engine gives one refusal per heir it can't place, so a big family printed the same
  code five times on one line. The count says the same thing in a line a person can read.
- Checked: new tests ran red, then green: four code lists, including a mixed one with counts in
  first-seen order, and Bell's real line from a run. The README pastes only the summary lines,
  which don't change, and its equality test stays green. Full suite 533 passed. ruff, mypy clean.

### The build backend is pinned to hatchling 1.33.0

- What: `pyproject.toml`'s `[build-system]` now requires `hatchling==1.33.0` instead of
  `hatchling>=1.25`. 1.33.0 is the version uv built the installed package with (the wheel's
  `Generator` line). `tests/test_build_pin.py` checks the requirement is one exact version and
  that it equals the version that built the installed package.
- Why: `uv.lock` and `requirements.txt` pin every runtime wheel with its hash, but the build
  backend was a floor, so a clone a year from now could build with a hatchling nobody has run.
  The judge script's pip fallback (`pip install --no-deps -e .`) builds in isolation and now
  fetches the same pinned version.
- Checked: the test ran red against the old floor, then green with the pin. Pinning 1.32.0
  instead failed it. `uv lock --check` reports nothing to change, so `uv.lock` and
  `requirements.txt` are unchanged.

### Model test: one line per target, with the keyless rows beside the arms

- What: each target now carries today's release court check's equal-split share and the graph's
  answer (a share, or its refusal codes), and `eval/scoring.json` records both. Under the per-run
  headlines, the command and `--check` print one line per target: the court's figure, the equal
  split and the graph, which need no key, then each arm as "right in r of R runs". For example
  "frady-v-irvin:1 (the court's own figure): court 1/6; equal split ...; graph 1/6; arm A right
  in 4 of 5 runs; arm B right in 5 of 5 runs".
- Why: the orchestrator asked for the court's figure, the equal-split baseline and the graph
  from our own encoding to print every time beside arms A and B, so a reader sees where each arm
  sits against the engine and against the naive split, and for plan 6.3's "r of R runs" per
  target.
- Checked: two tests ran red, then green. Every target's court, equal split, graph and codes
  equal the committed `results/check-opinions-release.json`, used as an independent source. A
  fake two-run batch prints seven held-out lines, Frady's with court 1/6, graph 1/6 and "arm A
  right in 1 of 2 runs", and Bell's with "graph refused (survivorship_unclear)". The full-run
  command test sees the lines in its output. Mutants that showed the equal split as the graph,
  or miscounted the runs, each failed a test. Full suite 536 passed. ruff, ruff format, mypy
  clean.

### main_green.py reads e2e.yml beside ci.yml

- What: `scripts/main_green.py` now reads each workflow in `.github/workflows/` it knows
  (`ci.yml`, and `e2e.yml` once it's committed): its top-level name, its job names and whether
  its `on:` includes push, in block or inline form. Every workflow that runs on push is required:
  a push run on the branch for the SHA, every job a success, and its own check-run floor. A
  workflow that doesn't run on push (e2e.yml while the repo is private runs on
  workflow_dispatch and labelled PRs) is printed as a NOTE to check its jobs on that SHA by name,
  and isn't counted. The header line names the files the floor came from.
- Why: plan 10.3 says the public gate must certify `e2e` and `judge-path` from `e2e.yml`, with a
  floor of the jobs the push run defines. Reading the `on:` block means the floor rises on its
  own when e2e.yml starts running on push after the flip.
- Checked: new tests ran red, then green: name, jobs and push read from block and inline forms,
  a commented-out `# push:` not counted; E2E joining the verdict and floor, a missing E2E push
  run and a failed judge-path job both caught; a workflow not run on push noted, not required;
  e2e.yml read beside ci.yml when present and other files ignored. Mutants that required every
  workflow, treated every workflow as run on push, or ignored a committed e2e.yml each failed a
  test. Run live on 67c6eb4 it gives the same GREEN as before. Full suite 541 passed. ruff, mypy
  clean.

### The store check compares constraints and the ontology, and the store is rebuilt with 100

- What: `scripts/build_store.py --check` (through `store.problems`) now also compares the
  committed store's constraints, name and definition, and its in-band ontology
  (`db.ontology.get()`) with a fresh rebuild from `ontology/every-heir.yaml`. Either
  difference marks the store stale, so a plain build rewrites it. The two reads live in
  `cypher/store_constraints.cypher` and `cypher/store_ontology.cypher`. `data/every-heir.rl`
  is rebuilt and `data/MANIFEST.sha256` re-pins it. The store now reports 100 constraints,
  where the one from 7aad540 reported 96.
- Why: 7aad540 added Quote's `cite` and `reading_text` to the ontology after the store had
  been rebuilt for that change. The store's data had both fields, so the old check, which only
  compared nodes, relationships and owners, called it current and the build kept it, with the
  old ontology inside. The orchestrator measured the same gap independently.
- Checked: a new test builds the store under the ontology minus those two fields, confirms
  its nodes and relationships equal the committed store's and it holds four constraints
  fewer, and requires the check to name the constraint and ontology differences and the
  build to rewrite it. It ran red before the change. Mutants that skipped either comparison
  each failed it. The test of the store's constraint count now reads the count from a fresh
  graph instead of a literal 96. `--check` passes on the rebuilt store. The engine digest
  changed (the new Cypher files), so the results, exports and vectors were regenerated and
  compared with HEAD: all twelve JSON files are the same apart from the digest. Logged in
  docs/CHANGES-AFTER-SEAL.md. Full suite, ruff and mypy clean.

### The 1982 era's refusal names the wording that hasn't been read

- What: a death from November 1982 to 1997 is still refused as `unverified_era`, and the reason
  now reads "rule era ga-1982-unread is not verified: the 1982 O.C.G.A. wording of
  53-4-2(1)-(2) has not been read", where it used to say "no quote from a primary source". The
  text is set in `rules.py` (`UNREAD`, keyed by era id), not in `rules/georgia.json`, so the
  frozen rules file, its hash and its person checks don't change. Any other era with no quotes
  keeps the old problem.
- Why: the orchestrator's 1982 bridge check found the 1933 Code can't be carried into the 1982
  O.C.G.A., because O.C.G.A. 1-1-2 keeps an exception open, so the refusal should name the gap
  rather than read like a missing citation.
- Checked: two tests ran red, then green: the era's problem is exactly that sentence while
  `ga-before-1863` keeps "no quote from a primary source" as a positive control, and
  `holdings --family gigger-v-white --asof 1989-06-30` prints it in both modes. A mutant that
  gave every quote-less era the 1982 sentence failed the control. The engine digest changed
  (rules.py is part of it), so the results, exports, store and vectors were regenerated on top
  of bf7b05d and compared with HEAD: all twelve JSON files are the same apart from the digest.
  The store was rewritten because its Rule node for the era carries the new problem, and it
  still reports the ontology's constraints. Logged in docs/CHANGES-AFTER-SEAL.md.

### A CI test that every usable rule node carries its quote, URL, SHA-256 and person check

- What: `tests/test_rule_nodes.py` reads every rule node a share can be settled under (a
  verified Rule with no gap reason, or a verified SurvivorshipRule) and requires at least one
  quote, an https URL and a SHA-256 on every quote that equals the hash of the committed copy
  it names, and a person check on the node. It runs on a fresh graph and on the committed
  store, and both must list the same nodes. Gap and unverified eras settle nothing, so they're
  left out by name: ga-1968-gap, ga-1982-unread and ga-before-1863.
- Why: item 5(f) from the orchestrator. The parts existed one era at a time in
  `test_rules.py`, and the ontology makes `url` and `sha256` must-exist, but nothing checked
  every usable node in the graph the clients open, or that each hash matches its file.
- Checked: four nodes pass today (ga-1863-widow-elects, ga-1969-widow-takes, ga-ocga-53-2-1,
  ga-ocga-53-10-2) with 24 quotes, all hashing to their files. Eight planted gaps (no quote,
  no or unset person check, empty or http URL, no hash, a wrong hash, a missing file) each
  give exactly one problem naming the node, and a graph built from a book with the 1969
  era's person check taken away fails by name. A mutant that skipped the person check failed
  three tests. ruff and mypy clean.

### unverified_era's screen words cover an era whose wording hasn't been read

- What: the `unverified_era` row in `docs/refusals.json` now reads "This rule isn't verified
  yet. Its quotes don't check against their source, or its statute wording hasn't been read."
  The fix line is unchanged. Arm A's model-test prompts list the refusal codes with these
  words, so the six `eval/prompts/*.A.txt` files were rewritten from the code too.
- Why: the old words ("This rule's quotes do not check against their source.") were wrong for
  ga-1982-unread, which has no quotes at all. The orchestrator gave the new wording.
- Checked: the wording test pins the new reason and fix, and ran red first. The only changed
  line in `docs/refusals.json` and in each prompt is that reason. `refusals.py` isn't part of
  the engine digest, so no result, export or vector changed. No model-test record exists yet
  and `eval/PREREG.md` isn't committed, so the prompts can still change. Full suite, ruff and
  mypy clean.

### A golden table of eight families worked by hand from the statute text

- What: `tests/golden/families.json`, labelled "test fixtures, not evidence", holds eight small
  families with role names only. Five fall under O.C.G.A. 53-2-1 (a death in 2005): a spouse
  and two children (1/3 each), a spouse and four children (the spouse's one-third floor, 1/6 to
  each child), a spouse alone (1), a deceased child's two children taking that child's half
  (1/4 each), and a spouse, a child and a deceased child's three children (1/3, 1/3, 1/9 each).
  Three fall under Code of 1933 § 113-903(3) as enacted in 1968 (a death in 1975): a widow
  and three children (1/4 each), a widow and seven children (1/5, then 4/35 to each child), and
  a widow and five children, where the text gives 1/6 or 1/5 depending on whether the wife
  counts as a share, so the engine must refuse with `shares_count_unsettled`. Each family
  names its era, the quote ids its working rests on, and the working in words.
  `tests/test_golden.py` runs each one through the engine.
- Why: item 5(e) from the orchestrator: a fixed table a reader can check by hand against the
  quoted lines, apart from the engine's own unit tests.
- Checked: every family's quotes are rule quotes of its own era, which is verified and
  person-checked. The engine gives exactly the worked shares under exactly the named era, and
  the one refusal by its code alone. A table-only test checks each family's shares sum to 1
  with no engine. Four mutants each failed a test: a wrong child share, a wrong widow share, the
  wrong era named, and the wrong refusal code. 18 tests pass. ruff and mypy clean.

### Refuse a marriage inside one line, and widen the property tests

- What: `add_marriage` now refuses, with the new entry code `married_in_line`, when one person
  is the other's ancestor or descendant within 30 generations (`cypher/guard_add_marriage.cypher`).
  `add_child` refuses the same when the new link would put the child or their descendants in
  one line with a person the parent or one of the parent's ancestors is married to (a new
  column in `cypher/guard_add_child.cypher`). Cousins aren't in one line, so a cousin marriage
  is still entered and settles. `docs/refusals.json` gains the row: "This would marry a person
  to their own ancestor or descendant." / "Check the marriage and the parent links in the
  record." Item 8: the property tests now generate family trees 4 generations deep with up to
  20 children, a long line of 1 to 31 generations (30 must inherit, 31 must be refused as
  `descent_too_deep`, both pinned as explicit examples), a "settle never raises" property over
  messy families (every era from 1850 to 2021, death date ranges, unknown or overlapping
  survival, a second spouse, links the engine refuses), and a stateful machine that enters facts
  one call at a time and settles at any point, checking after every step that the decedent's
  shares sum to exactly 1, each in (0, 1], and that every refused call leaves the whole graph as
  it was. `tests/conftest.py` adds a `ci` Hypothesis profile (derandomize, no example database),
  loaded when `CI` is set, so CI runs the same examples every time.
- Why: "settle never raises" found a wrong answer on its first run: a person entered as the
  decedent's child and as their spouse was listed twice, 1/2 as spouse and 1/2 as child, in a
  1970 death (53-2-1 does the same). The sum was 1, so no other check caught it. The orchestrator
  approved entry guards scoped to the direct line, with cousin marriages kept legal.
- Checked: `tests/test_married_in_line.py` ran red on all four in-line cases (child then
  marriage, marriage then child, a grandchild in either order, a link entered above the married
  pair) and green on a first-cousin marriage that settles 1/2 to the spouse and 1/2 to their
  child, and on in-law marriages. Every refusal leaves the graph unchanged. The existing
  cousin-marriage test (a child who inherits through three paths) still passes. Four mutants on
  the guards (one direction only, a zero-length line not counted on either side, a one-way
  marriage match) each failed a test. Both guards walk CHILD_OF with the 30-generation bound
  the descent-bound test allows, and that test now lists the new file. With in-line
  marriages turned off, 400 messy families
  found nothing else. The property tests pass with and without `CI=true`. The engine digest
  changed, so results, exports and vectors were regenerated: all equal HEAD apart from the
  digest, and the store kept its content. Logged in docs/CHANGES-AFTER-SEAL.md.

### Add the rules-only store a client starts its own family from

- What: `data/rules-only.rl` holds the ontology, every rule era, the survivorship rule and every
  quote, and no family. `scripts/build_store.py` builds it beside `data/every-heir.rl`,
  `data/MANIFEST.sha256` pins it, and `--check` compares what it holds with a rebuild: every
  node and relationship, every constraint, and its ontology. `Graph.open(path, writable=True)`
  opens a copy for writing (the default stays read-only). `vectors/from-empty.json`, labelled
  "test fixture, not evidence", enters a role-named family one call at a time into a copy of
  the store: the decedent and his death, the first holder and tract, a spouse, a living child,
  a predeceased child and her child, then a marriage between the decedent and his child that
  the engine refuses with `married_in_line`, leaving the store as it was. Then the owners before
  the death, the settlement and the owners after. `uv run python -m everyheir.fromempty` writes
  it, and `--check` compares. `docs/family-format.md` gains "Start your own family from the
  rules-only store": the minimum facts settle needs (first holder, tract and share, the
  decedent's death date or range, each heir's survival evidence), then the call order, with the
  Cypher files each call runs and the codes it can refuse with. The README names the store and
  the vector, and its description of the store check now matches the code.
- Why: R5. The phones and the web page need a store with the rules and no family, the calls to
  make in order, and a pinned example of making them from empty. The web page's "Start your own
  family" form follows the minimum-facts list, one field per fact.
- Checked: `tests/test_rules_only.py` ran red first (no module). It checks the store holds
  exactly the book's rules, survivorship rules and quotes and no other label, that its
  constraint count equals a fresh graph's, that the committed store is current, that a store
  built under an older ontology is reported stale on constraints and ontology, that the
  manifest pins it and equals what the build writes, that `Graph.open` refuses a write unless
  asked and leaves the file's bytes unchanged, that the vector is labelled and role-named with
  one refused step, that it replays on a copy of the committed store with every expect equal,
  and that the committed vector equals a fresh build. Another test reads `engine.py` with `ast`
  and requires the call-order table's Cypher files and refusal codes to equal what each call
  actually runs and raises. A positive control makes a call write and then refuse, and the
  replay records it as changed, so the "unchanged" check can fail. Six mutants each failed a
  test: `Graph.open` always read-only, the constraint comparison removed, a refused step
  recorded as ok, a refused step always recorded as unchanged, the store dropped from the
  manifest, and `married_in_line` dropped from the doc table. The settlement is the hand value
  under 53-2-1: 1/3 each to the spouse, the living child and the predeceased child's child. The
  engine digest changed, so results, exports and vectors were regenerated: all equal HEAD apart
  from the digest, and the Reed store kept its content. Logged in docs/CHANGES-AFTER-SEAL.md.

### Let a "this commit" row stay valid after the engine change that added it

- What: `tests/test_changes_after_seal.py` now resolves a "this commit" row to the commit that
  added it (`git log -S` on the row's start, read at HEAD), and accepts the row on that commit
  and on every later one. Before, it accepted the row only while HEAD was the engine change
  itself. The rest of the rule stays: the row must be the newest, the commit that added it must
  have changed the engine, every other engine commit after the seal needs a row naming it, and
  the newest row's digest must be the engine's. A row not committed yet is accepted too, as
  long as every committed engine change has a row, so the full suite is green before the
  commit as well as after. `docs/CHANGES-AFTER-SEAL.md` says this in one sentence.
- Why: the mobile lane merged the pin 9aa92aa and this test failed there, because its HEAD was
  the merge, not the engine commit (the same failure as 7aad540). It would hit every lane that
  merges any pin.
- Checked: the new tests ran red first (the resolver didn't exist). A temp git repo with a
  lane's commit on top of the row resolves to the commit that added it, not to HEAD, and the
  9aa92aa row read at 9aa92aa resolves to 9aa92aa, while at 3b9c02a (where it's named) it
  resolves to nothing. The unit cases cover the row added by the engine commit, not committed
  yet, a later engine commit with no row, a row added by a commit that didn't change the
  engine, and a "this commit" row that isn't the newest. Four mutants each failed a test: the
  "didn't change the engine" check removed, any pending row covering every commit, the
  "newest row only" check removed, and the resolver returning HEAD.

### Pin the engine on 32 edge cases, settled and refused

- What: `tests/test_edge_cases.py` builds role-named families (test fixtures, not evidence) at
  the engine's edges. Nine settle to an answer the rule quotes fix, each under its named era
  and citing quote ids of that era: the 53-2-1 one-third floor with three and four children,
  the first day of 53-2-1 and the last day of release 85, the first day the widow takes with
  no election (1969-07-01), the first day of the 1863 Code, a 1940 widow who elected a child's
  part and one who took dower (the children take the fee), and six children where the widow
  takes 1/5 under either count. Twenty are refused with a pinned code because the quotes don't
  settle them: one heir through two lines, after-born children, exactly five child lines,
  the disputed April 1968 to June 1969 window, the day before the 1863 Code, the 1982 to 1997
  window (unread wording), the day after release 85, every child predeceased with no spouse,
  an unknown election, a death range across April 8, 1968, two surviving spouses, a surviving
  husband before 1998, and no spouse or descendant. Three tests follow two deaths each:
  simultaneous deaths under 53-10-2, a spouse who dies one day later (she survives, and her
  third passes on), and a child who dies after the parent (title vested at the death).
- Why: an outside list of edge cases, run against the engine, to find any case where it gives
  a fraction the quotes don't support. It found none: every case either gives the quoted
  answer or refuses. Some cases the engine can't see at all (a child born outside marriage, an
  adoption, a slayer, a divorce, a later deed) are reported to the orchestrator, not tested,
  because the family has no field for them.
- Checked: 32 pass. Four engine mutants each failed tests here: the spouse floor removed (4
  failed), a 5-day survival margin for spouses (1), a death on an era's first day sent to the
  era before (5), and a 60-day survival margin for children (1).

### Say what the engine can't see: child links, deeds, and a client question before each link

- What: settle now states one assumption for each child link a share passes through: "<child>
  is treated as a birth child able to inherit from <parent>: not adopted out, not born outside
  the marriage without proof, not the parent's killer, as entered". A child who died first
  with no issue carries no share and gets no line. `Holdings` gains `assumptions`, and every
  holdings read carries "no sale or gift by an heir is recorded, and deeds are not read", which
  the `holdings` command prints under each tract. `docs/refusals.json` gains
  `inheritance_unconfirmed` (when: entry), a code the client raises, never the engine.
  `docs/family-format.md` makes the client step required on the from-empty path: before every
  `add_child`, ask "Is <child> a birth child able to inherit from <parent>: not adopted out,
  not born outside the marriage without proof, not the parent's killer?", and refuse with
  `inheritance_unconfirmed` unless the answer is yes. The minimum-facts list gains that yes as
  its fifth fact. The README's Limits now name a year's support and deeds. No family file
  changed, so the sealed digests didn't move. The seal log names 3f896f5 and adds this row.
- Why: the edge-case sweep found facts with no field in a family (an adoption, a birth outside
  the marriage, a parent's killer, a later deed, a year's support) that change who inherits
  with no refusal and no warning. Court families follow their opinions, but a person filling in
  the "Start your own family" form doesn't. The orchestrator approved both halves: say the
  assumption in every result, and ask before every link.
- Checked: `tests/test_inheritance_assumptions.py` ran red first (no `DEEDS_NOT_READ`). It
  checks the exact link lines for a family with a spouse, a living child, a predeceased child
  with a grandchild and a predeceased child with no issue (links in heir order, the marriage
  line still first, no line for the child with no issue), the deeds line on every holdings
  read and once per tract in the command, the new code in the committed list with when
  "entry", that the engine never raises it and no court result names it, the question in the
  required step, and year's support in Limits. Four mutants each failed a test: links stop at
  the first parent, no deeds line on a read, no deeds line printed, and the code taken out of
  the required step. The engine digest changed, so results, exports and vectors were
  regenerated: all equal HEAD apart from the digest, both stores kept their content, and
  `docs/refusals.json` differs only by the new row.

### Say that the eligibility question over-refuses a mother link

- What: `docs/family-format.md` (in the required step) and the README Limits now say that the
  eligibility question also refuses a child born outside the marriage who's linked to the
  mother, though Georgia lets that child inherit from the mother, and that this rule's text
  isn't encoded yet. No code changed.
- Why: the question asks "not born outside the marriage without proof" for every parent. For a
  mother link that refuses more than the law does. It never gives a wrong fraction, so the
  orchestrator kept the over-refusal and asked for it to be stated.
- Checked: `test_the_mother_link_over_refusal_is_stated_in_both_docs` ran red first, then
  passed. Changing the README line made it fail.

### Put the README on the organizers' template, with a claims check

- What: the README follows the template's headings in order: a first screen with the pitch,
  "Georgia only. A worksheet to bring to a lawyer, not legal advice.", a three-step judge
  itinerary that uses only commands that work today, and what's different. Then `## Use case`,
  `## How it uses Relate` (mode, why this mode, what the graph models, and `### Relate
  primitives` with a table and a CLAIMS block), `## Setup and run` (unchanged quick start),
  `## Where the data lives` (store path, inspect and rebuild commands, a sources table with
  licenses, then the existing Ask the store yourself and Rebuild the data text), `### Where
  this comes from`, `### Related work`, `### Limits` and `### License`. The pitch no longer
  promises a split you can watch or whose signature a piece needs, since neither exists yet.
  `scripts/claims_grep.py` is the submission kit's script, copied in with type annotations
  and its logic unchanged. Five template sections wait for their surface: AI use and earlier
  work, What changed porting to Relate, Run the page without the host, Browser support and
  Phone apps.
- Why: the plan's D9 deliverable. Every primitive the README names has to be found in the
  application code, not only in docs or tests.
- Checked: four new tests in `tests/test_readme.py`. Run on the previous README, all four
  failed. On the new one: the `##` headings are exactly the template's, every template heading
  that's present is in order and only the five held ones are missing, the first screen says
  "not legal advice", `claims_grep.py` finds all 18 literals in `src/` or `cypher/` and its
  self-test passes, and the table's first column names exactly the CLAIMS literals. Four
  mutants each failed a test: two sections swapped, a claim with no code behind it, a claim
  dropped from the block, and the legal line moved off the first screen. Every link in Where
  this comes from and Related work was fetched, and each line was checked against the page.
  196 lines. No dashes, semicolons or curly quotes in the prose.

### Run the page's checks in CI as a second job

- What: `.github/workflows/ci.yml` gains a `web` job beside `checks`, as the web lane wrote it:
  ubuntu-24.04, Node 22.14.0 through a commit-pinned `actions/setup-node`, then `npm --prefix
  web ci`, lint, typecheck, unit tests and build. `scripts/ci_local.sh` runs the same five
  commands after the Python steps and before gitleaks, so the local gate still mirrors CI in
  order. Where Node can't run, `CI_LOCAL_SKIP_WEB=1` makes each web step print NOT RUN instead
  of running, and the summary says CI's web job is their only check. Only steps named web*
  can be skipped, and only with that exact value. `scripts/main_green.py` already takes its
  floor from the jobs in ci.yml, so a commit's verdict now needs both jobs' check-runs and a
  push run holding both jobs, each a success. Its tests read the real workflow's jobs as
  checks and web.
- Why: CI ran only the Python job, so a web regression never failed CI.
- Checked: the new tests in `tests/test_ci_config.py` and `tests/test_main_green.py` ran red
  first. They check that ci.yml has exactly the checks and web jobs, that the web job pins
  Node 22.14.0 and runs its five commands in order, that the local gate runs CI's commands in
  CI's order, that a web step is skipped only with CI_LOCAL_SKIP_WEB=1 and prints NOT RUN
  while a non-web step never is, and that the real CI is green only with both jobs (one job's
  record fails on the floor of 2 and on the missing web job). Five mutants each failed a test:
  the skip widened to every step, a web step dropped from the gate or from ci.yml, Node left
  unpinned, and the floor no longer counting jobs. Node is blocked in my workspace, so the web
  commands weren't run here. The web job's first run on GitHub is their first run.

### Judge each commit by the workflows it was committed with

- What: `scripts/main_green.py` reads ci.yml and e2e.yml as committed at the SHA it judges,
  through `git ls-tree` and `git show <sha>:.github/workflows/<file>`, instead of from the
  working tree. A SHA git can't read and a commit with no ci.yml both raise an error, never an
  empty list of workflows. `workflows()` still reads a folder, for the tests.
- Why: the floor comes from the jobs in ci.yml. Judged from a tree that had gained the web
  job, the commit before it read "1 CI check-runs, floor is 2" and "no job web" though its
  own CI had one job and it passed. A newer tree judging an older commit, or the other way
  round, got the wrong floor.
- Checked: new tests in `tests/test_main_green.py` ran red first. They cover:
  - a throwaway repo where the older commit has one job and the newer one two, judged from
    the newer tree, with the older commit green on one check-run and the newer one failing
    on "floor is 2";
  - an unreadable SHA, a commit with no workflows folder and a commit with only e2e.yml,
    each raising;
  - this repo's own commit before the web job reading as one job, and the one that added it
    as two;
  - `main()` end to end with GitHub faked, passing the older commit and failing the newer
    one from the same tree.

  Five mutants each failed a test: reading HEAD instead of the SHA, an unreadable SHA
  returning no workflows, a missing ci.yml not raising, the error text changed, and `main()`
  calling `workflows()` again. A sixth survived: a guard on a failed `git show` that
  `workflow_info` already covers. I removed that guard. The tests need the full history,
  which CI's checkout fetches (`fetch-depth: 0`).

### Export the rules-only store as JSON, so no build step opens a .rl file

- What: `scripts/build_store.py` now also writes `data/export/rules-only.json`. It uses the
  family export format with no family in it: facts, deaths, quotes and expected are empty,
  `set` and `family_id` are `rules-only`, and it carries `engine_sha256` and `rules_sha256`.
  A new `store` section holds what `data/rules-only.rl` holds, read with the store check's own
  queries: the ontology, every constraint (its internal id left out), every node (labels,
  properties, and dates kept apart since JSON can't tell a date from a string) and every
  relationship (type, the ids at each end, properties). Integers are JSON integers, and the
  writer refuses any value it can't carry exactly (a float or an unsafe integer). The schema
  allows `rules-only` as a set and `store` only on that file, and requires everything else
  there to be empty. `--check` compares the file with a fresh export byte for byte and checks
  that the committed `data/rules-only.rl` holds exactly that content. The manifest pins it.
  The README's Rebuild the data section says so.
- Why: the page's build opened `data/rules-only.rl` with the native Relate Node package, whose
  library needs GLIBC_2.39, and Vercel's build image doesn't have it. With this file the page
  builds its empty graph in the browser, the same way it replays Reed, and no build step loads
  native Relate. The web lane switches to it.
- Checked: `tests/test_rules_only_export.py` ran red first (no file, no functions). It checks
  that the file equals a fresh export, that it matches the schema and holds no family, that
  its store section equals what the committed `.rl` returns when opened read-only (node,
  relationship and constraint counts taken from the store, never written in the test, and the
  `.rl` bytes unchanged), that every relationship end names exactly one node, that dates sit
  apart exactly where the store's own property-type constraints say DATE, that the schema
  refuses a store on a family, a rules-only file without one or with a family's facts, deaths
  or expected, or a float, that the writer refuses a float and 2^53, that no family file takes
  the name, and that the check flags a store that disagrees with the export. Six mutants each
  failed a test: dates left with the properties, floats allowed, the store comparison turned
  off, the schema's else branch and the empty-deaths rule removed, and the build no longer
  writing the file. Both `.rl` files kept their bytes and pins, and every family export came
  out the same. The engine digest didn't change.

### Record why the API refused a model-test call

- What: when a model-test call fails for good, the run's error now names the reply's status
  and the API's own message, cut to 300 characters (`runner.describe`), not just the error's
  class. An error with no status still reads "the API call failed: ValueError".
- Why: the first smoke run made six calls and every one came back as "BadRequestError" with
  nothing else, so there was no way to tell a wrong request from an account that can't be
  billed. It spent $0.00.
- Checked: `test_a_rejected_call_records_the_status_and_the_apis_message` ran red first. It
  uses an error shaped like the SDK's (status code plus message), so it runs without the
  model-test extra, and covers a 400, a 1,000-character message and an error with no status.
  Mutants that drop the message, drop the status or drop the cut each failed it.

### Fail the smoke run when any run gets no usable reply

- What: `everyheir model-test --smoke` lists each distinct run error and exits 1 when any run
  ended as an infrastructure error or wasn't made, saying the smoke is not usable to set the
  ceilings. A smoke where every run was scored still exits 0.
- Why: the first smoke run exited 0 with six refused calls, 0 tokens and $0.00, so the exit
  code read as a measurement that never happened.
- Checked: `test_a_smoke_with_any_failed_run_exits_non_zero` ran red first (it exited 0). A
  fake client refuses every call with a 400, and the test expects exit 1, "infra errors 3",
  the API's message and the not-usable line. The existing smoke test still passes with exit 0
  when every run is scored. Mutants that skip the check, or check only runs not made, failed it.

### Send nullable enums in the form the API accepts

- What: arm A's `refusal_code` and arm B's `add_person.sex` are now
  `{"anyOf": [{"type": "string", "enum": [...]}, {"type": "null"}]}` instead of
  `{"type": ["string", "null"], "enum": [..., null]}`. `eval/prompts/` is regenerated from the
  code (`python -m everyheir.modeltest.records`): the six arm A schemas and arm-b-tools.json
  change only there. Prompt text, eval/config.json and eval/scoring.json are unchanged.
- Why: the smoke run's recorded errors showed the API refusing every request with a 400:
  "output_config.format.schema: Invalid schema: Enum value 'all_children_predeceased' does not
  match declared type '['string', 'null']'" for arm A, and the same for 'F' in tools.0 for
  arm B. No call reached the model and nothing was spent. PREREG isn't committed yet, so
  these files are still allowed to change.
- Checked: `test_no_schema_pairs_an_enum_with_a_type_list` ran red first. It walks every enum
  in the tool schemas, every arm A schema (held-out, development and smoke) and every
  committed prompt file, and checks each has one string type and no null in the enum. It
  also pins the two nullable fields to the anyOf form. Putting back either old form fails
  5 or 6 tests. The arm A schema test now reads the codes from the anyOf.

### Find a finished CI run by the id its check-runs name

- What: `scripts/main_green.py` still lists the SHA's runs with `actions/runs?head_sha=`, and
  now also fetches by id every Actions run that one of the SHA's check-runs names in its
  `details_url` and that the list didn't return (`run_ids`). URLs that aren't GitHub Actions
  runs are ignored, and a run the list already has isn't fetched again.
- Why: on Dec 2 the runs-by-SHA and runs-by-branch lists lagged well over ten minutes behind
  finished runs. `ef784b9` had a completed, green push run on lane/engine-slice1 with both
  jobs, fetchable by id, while the list said it had none, so the verdict stayed "no
  push-event CI run" and failed closed. The check-runs are the source of truth, and they name
  the run.
- Checked: two tests ran red first. `run_ids` reads the ids from Actions URLs only (a
  Socket report and another CI's /runs/ URL don't count), once each. `main()`, with GitHub
  faked so the list is empty but the check-runs name run 5, fetches run 5 and returns 0, and
  doesn't fetch it again when the list has it. Four mutants each failed a test. Live,
  `ef784b9` now reads GREEN: 2 check-runs on a floor of 2.

### Record the model-test smoke run

- What: `eval/smoke/2026-12-02/` holds the smoke run's records, `runs.json` (every run's
  answers, tool calls, tokens, seconds and dollars) and `summary.json`. Every person in its three
  families is named by a role, and the folder is labelled a test fixture, not evidence. No
  held-out case was sent.
- Why: the pre-registration's ceilings, concurrency and dollar caps rest on these numbers, so
  they're published beside it rather than only quoted.
- Checked: run with the key injected in the one command, never echoed or written. All 6 runs
  were scored with no infrastructure errors, in 81 s for $0.26. The command's own leak scan of
  both files passed, and `research_leak_guard` passes over the tree.

### Pre-register the model test

- What: `eval/PREREG.md` is committed before any keyed call on a held-out case. It states the
  question, both arms, the 7 held-out targets and Reed's separate development block, the model
  and settings, what's counted, the ceilings, the smoke run's measured figures, the pilot
  (Thu Dec 3, `--runs 1 --max-usd 10`) and the full run (Fri Dec 4, `--runs 5 --max-usd 40`),
  concurrency 1, and the SHA-256 of every registered file. `records.prereg_hash_rows` writes
  that table: `eval/scoring.json`, `eval/config.json` and every file under `eval/prompts`.
- Why: the plan registers the test before any result exists. The ceilings were checked
  against the smoke run, and they won't change: 40 tool turns against its 4, 15 minutes
  against its slowest 28 s, $1.50 a run against its costliest $0.073. The caps are about 15
  times the pilot's estimate ($0.64) and 12 times the full run's ($3.20).
- Checked: two tests ran red first. One requires the PREREG's table to equal one row per
  registered file with its hash now, so a registered file can't change without failing CI.
  The other reads the smoke's batch time, spend, slowest run, costliest run and tool turns from
  its committed record and finds each in the PREREG. Changing one hash, the batch time or the
  costliest figure in the file each failed a test. No em dashes, en dashes or semicolons.

### Restore the full pitch now that the page is on main

- What: the README's first sentence is the full pitch again: "Families who inherited land with
  no will add each relative and watch the land split: who owns a piece today, how small each
  piece is, and whose signature it needs." The next sentence names Every Heir instead of "It".
- Why: the page that keeps those promises merged to main in 4dc1af7, so the sentence is true
  of the repo now. The README pass had held it back until then.
- Checked: `test_the_pitch_opens_the_readme_and_each_part_is_on_the_page` ran red first. It
  ties each part to the page code: the edit sheet's "Add a person" tab and the own-family
  form's add_person call, the land bar sized by `layoutLandBar` beside the date slider, and
  `SignatureList` with its "Whose signature" label, passed into the land bar. Removing the
  signature list from the land bar, or renaming both of its labels, fails the test. The
  first clause passes the first-clause check.

### Count the Relate capability families the judged path uses

- What: `scripts/relate_footprint.py` greps the judged path (src/, cypher/, ontology/,
  web/src/, scripts/judge-demo.sh, and the README's command lines only) for each of the 24
  capability families in plan 7.2, by the call or statement that uses it, and prints each hit
  as file:line. `--min N` exits 1 below N families. A walk that reads no files fails. Tests
  never count, and a store counts only if the .rl file it names is committed.
- Why: the midpoint audit (plan 11.6) needs the count by grep, not by memory, and the
  write-up names each family with its file.
- Checked: three tests in `tests/test_guards.py` ran red first: a planted `CREATE VECTOR
  INDEX` counts, while a test file, a `VECTOR_NOTE` constant and README prose don't; an
  untracked store doesn't count and a tracked one does; a walk of no files fails; and this
  repo meets its own count. Four mutants each failed a test. On this repo it finds 11 of 24
  over 129 files: families 1 to 7, 12, 13, 15 and 19, the plan's core set.

### Build the fact sheet from a real run, with --check

- What: `scripts/make_facts.py` writes `facts/FACTS.json` and its readable view
  `docs/FACTS.md`: 30 facts, each tagged MEASURED with what it counts and the command or file
  it came from. They cover the sealed blind result (3 of 7 court-decided held-out figures
  matched, 0 mismatched, 4 refused, with each refusal reason), the not-blind rerun's
  equal-split baseline, the development set, the committed store's size, the Reed v. Norman
  figures read from the store (8 owners, smallest share 1/40, 5/8 through two lines, the
  court's 3/8 total), the Relate footprint and the rules file. `--check` fails on a stale or
  hand-edited row, a missing or extra fact, a sheet that doesn't match the JSON, and a build
  commit that isn't HEAD or before it.
- Why: every number on a public surface has to come from one sheet that a fresh run
  reproduces. The model test has no result yet and its smoke run's figures are fixtures, so
  nothing comes from eval/.
- Checked: `tests/test_facts.py` ran red first. The sealed figures equal what
  `everyheir check-opinions` prints, the graph figures equal the store's own counts, and the
  footprint figure equals the script's. Four mutants (no stale check, no sheet check, no
  ancestry check, no extra-fact check) each failed a test.

### Give arm B credit only when it entered the facts as recorded

- What: after an arm B run, `tools.fact_differences` compares what the model entered with the
  registered facts the prompt gave: people with their sex, dates, alive-on day and election,
  child links, marriages, opening holdings and the order of deaths (names don't count). Any
  difference is listed in the run's `fact_differences`, and every target of that run scores
  `facts_not_as_recorded`, never right. The counts carry `entry_errors`, the headline prints
  it, and `--check` re-scores with it. `facts.presented(case)` names the facts both arms get.
- Why: Codex review finding 1. Arm B could enter the court's share as an opening holding,
  settle no death and read the right answer back. An invented or missing child could do the
  same, so every engine input is compared, not only holdings and deaths.
- Checked: three tests ran red first. The gamed Frady run scored `matched` before the fix.
  Eight mutants (holdings, deaths, missing and invented people, links, marriages, a person's
  fields, and the flag in the runner and in the re-score) each failed a test.

### Send both arms neutral aliases, never the opinion's names, ids or tract labels

- What: `facts.presented(case)` gives both arms the family under aliases: people are p1, p2,
  ... with the name "Person n", and tracts are land-1, ... with the name "Tract n". Every engine
  input is kept. `facts.presented_targets` asks the questions in the same aliases, and arm B is
  scored and fact-checked in them. The alias map stays in `facts.py` and is never sent. The tools
  only echo what the model entered. Reed v. Norman gets the same treatment. The registered
  prompts and the PREREG hash rows are regenerated.
- Why: Codex review finding 3. The prompts carried "B. M. Jones", "certain property located in
  Polk County, Georgia" and "the Bertie Green Place". Checking every family showed more: county
  names, acreage, deed years and "the appellant", all text from the opinions that can identify
  the case.
- Checked: a scan of both arms' requests and every tool reply, for every family file name, id,
  tract label, case name and cite, ran red on all six families first. Its planted control turns
  the aliases off and finds the strings Codex found. A third test shows the aliases keep every
  fact: entering the presented facts gives the engine's own answer for every target.

### Gate every keyed run on a pushed registration and a hash table that pins every file

- What: before any keyed call, smoke included, `records.registration` checks that the hash
  table in `eval/PREREG.md` names every registered file (scoring, config, every prompt) with the
  SHA-256 it has now, and nothing else, and that the commit that last changed a registered file
  is on a remote branch. Each record stores that commit and the hashes, in its summary and in
  every run. `--check` validates the hash table even when no record exists, requires the
  registration to come strictly before the first record, and flags a record run under another
  commit or other hashes.
- Why: Codex review finding 2. Preflight and `--check` both passed with "draft, hashes TBD" in
  place of PREREG, `--check` stopped before checking anything when no record existed, and it
  accepted the registration and the first record in the same commit.
- Checked: eight tests ran red first, including the "draft, hashes TBD" substitution, an
  unpushed commit in a throwaway repo (green once pushed to a local bare remote), and a record
  that names another registration commit. Ten mutants each failed a test.

### Reserve each attempt's whole request, keep unknown charges, and give each retry the time left

- What: `runner.request_bound(body)` is the most a request can cost: one token per byte of the
  request as sent, plus 4,000 tokens of API overhead, all at the cache-write price, plus every
  output token. Each attempt, retries included, reserves its own bound against the run's $1.50
  ceiling and the command's cap. A failed attempt keeps its reservation (`Budget.unknown`,
  `Run.usd_unknown`), since its charge is unknown. Each attempt gets the lesser of 300 s and the
  time the run has left, and the clock is checked again after the reply. A reply that costs more
  than its reservation, lands after the wall clock or stops with
  `model_context_window_exceeded` is an infrastructure error. `eval/config.json` and PREREG's
  ceilings section say so, and the hash rows are regenerated.
- Why: Codex review findings 4 and 7. The old reservation was the last input plus 20,000 tokens,
  so a long reply let the next request pass `--max-usd` ($0.743 under $0.73 in Codex's run).
  Three attempts shared one reservation, every retry got the full 300 s (a reply scored at
  905 s), and a full context window scored as a wrong answer.
- Checked: five tests ran red first, including the cap case (spent $0.919 under a $0.73 cap),
  the 905 s reply and the context-window stop. A property test shows the bound covers the
  worst case of every real request. Eleven mutants each failed a test, after one survivor led to
  the property test.

### Pin the API origin and the key's source, redact errors, and scan records before writing

- What: `client.make_client` passes the key from ANTHROPIC_API_KEY and the origin
  `https://api.anthropic.com` to the SDK, checks the client's origin, turns the SDK's tracing
  spans off, and refuses to start when ANTHROPIC_CUSTOM_HEADERS holds headers (`.env.example`
  lists it, empty). `runner.redact` removes
  the key in the environment, and anything shaped like an Anthropic key, from every API error a
  run records. `records.save` scans each record for both before it writes anything, so a hit
  leaves no file on disk. The full run and the smoke both write through it.
- Why: Codex review finding 6. With ANTHROPIC_BASE_URL set, the SDK sent the key to that host. A
  401 that echoed the key put it into the run's error, and the leak scan ran after both files
  were already written.
- Checked: five tests ran red first. Through the real SDK and a mock transport, the request went
  to `test.invalid` before the fix and to `api.anthropic.com` after it. The echoed key and a
  key-shaped string are gone from the error, and a planted key in a full or smoke record leaves
  no folder. Seven of eight mutants failed a test. The survivor passes the key as None, which
  SDK 2.14.0 reads from the same variable first, so it is equivalent today and the explicit
  pass guards an SDK upgrade.

### Rebuild every recorded answer from the run's own reply in `--check`

- What: arm A runs keep their reply text exactly as it came (`reply_text`). `--check` parses it
  again (a safety refusal answers nothing) and replays each arm B tool log through a fresh graph,
  then compares the answers, arm A's parsed output, arm B's fact differences and recovered
  count, and every replayed tool reply with the record. It checks each run's model, output schema
  or tool list, and facts against the code. The summary now says how many runs of which arms
  were scheduled, and `--check` needs exactly one row, made or listed as not made, for each.
- Why: Codex review finding 5. A Frady run with an empty raw answer and two copies of the right
  answer, on another model and schema, passed `--check` and printed "right in 2 of 1 runs".
- Checked: three tests ran red first: Codex's forged arm A run, a duplicated and a missing row,
  and forged arm B answers, fact differences and tool replies. All passed `--check` before the
  fix. Fourteen mutants each failed a test.

### Refuse out-of-range shares, keep every attempted run, count scored runs in the table

- What: `set_first_owner` refuses a share Relate can't hold (num 0 to 2^63-1, den 1 to 2^63-1)
  with `bad_value` before it reaches the graph. Any unexpected error in a run becomes a
  redacted infrastructure error, so the batch goes on and earlier runs are kept. A run the cap
  stops after its first call is kept with what it spent and logged as an infrastructure error;
  only a run stopped before its first call is listed as not started. Arm B keeps its tool log
  and recovered count whatever ends the run. The per-target table now reads "right in r of S
  scored runs (I infrastructure failures, N not started)", and PREREG says so.
- Why: Codex review findings 8 and 9. `den=2**63` raised Relate's OverflowError out of the tool
  and the run, which aborted the batch and lost every earlier run. An infrastructure failure
  printed "right in 0 of 1 runs", and an arm B run that had spent money vanished into not_made.
- Checked: four tests ran red first (the OverflowError, the escaping error, the vanished run,
  the old wording). Twelve mutants each failed a test, after two survivors led to a stronger
  table test with an arm that only has runs not started.

### Accept only spouse_not_covered on the Jones husband figure

- What: `cases.ACCEPTED_ONLY` registers `jones-v-alexander:2` as accepting only
  `spouse_not_covered`. A narrowed set must be some of the codes the sealed record gave, or the
  case list refuses to build. The sealed record keeps both codes. `eval/scoring.json`, the
  PREREG cases table and its hash rows are regenerated, and PREREG says why.
- Why: Codex review finding 10. `election_unknown` alone earned credit there, but it concerns a
  widow's election and the claimant is the surviving husband. The engine gives it only because
  its election check still runs after it finds the widow rule doesn't cover a husband (the
  engine is unchanged).
- Checked: two tests ran red first: the husband figure accepted both codes, and a narrowed code
  the sealed record never gave was not refused. Two mutants each failed a test.

### Count a court figure stated beside a refusal code, from the numeric fields alone

- What: `scoring.stated_shares` reads every share arm A's numeric fields give for each target,
  apart from whether the answer is valid. Each recorded answer keeps them as `stated`, and the
  count of court figures stated where the facts don't decide uses them. An answer that gives a
  share and a refusal code together is still wrong. `--check` rebuilds `stated` from the reply.
- Why: Codex review finding 11. On Bell t1, num 1, den 6 and a refusal code together fit the
  schema. The parser dropped 1/6, so the count of court figures stated missed it.
- Checked: one test ran red first on Codex's Bell reply. Six mutants each failed a test, after
  one survivor led to checking that `--check` rebuilds the same `stated` shares.

### Count a refused tool call as corrected when the same entity goes in, whatever changed

- What: arm B's `recovered` count now matches a refused call to a later success by tool and
  entity (`tools.entity_key`): the person's id, the child and parent, the two spouses in either
  order, the decedent, the person and tract, the settling, or the tract and date read. A
  success for another entity is not a correction.
- Why: Codex review finding 12. A person refused for the date 1971-02-30 and then entered with a
  real date left `recovered` at 0, since it matched only identical arguments.
- Checked: one test ran red first on Codex's case, with controls for a success on another
  person and on another link. Three mutants each failed a test.

### Refuse a holding Relate can't hold in the engine, as bad_value

- What: `Graph.add_holding` refuses a share whose denominator (and so numerator) is past
  2^63 - 1 as `bad_value`, with the graph unchanged, before Relate sees it. The model test's
  `set_first_owner` drops its own range check and gets the engine's refusal. The from-empty
  vector gains the refused step (den 2^63), so the page and both phones replay it. The engine
  digest changes: court-check results, exports, the manifest and the random vectors are
  regenerated with only the digest different, and CHANGES-AFTER-SEAL has the row.
- Why: the mobile builder found `add_holding` raised Relate's raw OverflowError for 2^63 while
  the web refuses it as `bad_value`. Same root as Codex review finding 8, fixed once in the
  engine.
- Checked: three engine tests ran red first with OverflowError. The model-test tool's five
  out-of-range cases still refuse with `bad_value`. Two mutants each failed a test. Every
  regenerated file differs only in the engine digest.

### Refuse a holding for a person never entered, as unknown_person

- What: `Graph.add_holding` checks the holder with `cypher/count_people.cypher` and refuses a
  person who was never entered as `unknown_person`, with the graph unchanged. The from-empty
  vector gains the refused step, so the page and both phones replay it, and
  `docs/family-format.md` lists the code for `add_holding`. The engine digest changes again:
  court-check results, exports, the manifest and the random vectors are regenerated with only
  the digest different, and CHANGES-AFTER-SEAL has the row.
- Why: the mobile builder found `add_holding` for an unknown holder was accepted.
  `add_holding.cypher` created the tract, its match on the person found nobody, and the store
  kept a tract with no holder while the call returned as if it worked. The web refuses it as
  `unknown_person`.
- Checked: one engine test ran red first (no refusal, and the graph gained the tract). A mutant
  that skips the check failed it. The vector test needs `bad_value`, `unknown_person` and
  `married_in_line`, each with the graph unchanged.

### Re-pin the model test after the review's 12 fixes

- What: `eval/PREREG.md` gains "Changes before any held-out call", listing what each of the
  Codex review's 12 findings changed and why, and states the aliases and arm B's fact check
  where the arms are described. The prompt sizes are measured again with aliases. The hash
  table is regenerated from the files as they are now.
- Why: the prompts and the scoring changed, and no held-out case has been sent to a model, so
  the registration is pinned again with the reasons beside it.
- Checked: the hash table equals the files (`--check` and the suite), and no held-out keyed call
  has been made.

### Record the second smoke, on the runner after the review's fixes

- What: `eval/smoke/2026-12-02-r2` is the smoke run again at 2cb13e5 with the sanctioned
  command and a $5 cap. `eval/PREREG.md` states its measured figures beside the first smoke's:
  6 of 6 runs scored, no infrastructure errors, 67 s, $0.25, slowest run 19 s, costliest $0.069,
  4 tool turns per arm B run, and every arm B run's entered facts matched the facts it was given.
- Why: the runner changed in ways the smoke exercises (aliases, per-attempt reservations, the
  fact check, redaction and the write scan), so the orchestrator asked for the smoke again
  before the pilot.
- Checked: two tests ran red first: the figures test, now run for both smokes, and a new test
  that no arm B run in the second smoke lost credit to the fact check. Both read the committed
  record. No held-out case was sent to a model. Spend so far: $0.51 of the $75 cap.

### Move the page's four inline Cypher statements into cypher/

- What: `cypher/clear_spouse_election.cypher`, `cypher/election_eras.cypher`,
  `cypher/load_store_nodes.cypher` and `cypher/load_store_relationships.cypher` hold the four
  statements the page wrote inline in `web/src` (the forget-election edit, the election-era read
  and the two statements that load the rules-only export's store). `election_eras` now orders
  by start date. `tests/test_cypher_files.py` lists them as client-only statements and runs each
  on a real store. `tests/test_wire_parity.py` places their new parameters, `nodes`
  and `relationships`, with the non-date ones: their dates are written through `date()` per row. The engine digest changes: court-check results, exports, the manifest and the
  vectors are regenerated with only the digest different, and CHANGES-AFTER-SEAL has the row.
- Why: plan item 7 says every client runs one shared Cypher source, and the page held four
  statements of its own. Python has no path that runs any of them, so no Python code changes.
- Checked: three tests ran red first (no file) and now pass: the eras read equals the rules'
  election eras on data/rules-only.rl, the edit forgets only that person's election, and loading
  rules-only.json's store section into an empty store reads back the same content. A fourth
  plants a relationship date, which the rules-only store has none of. Nine mutants each failed
  a test.

### Regenerate the iPhone core and edit vectors for the current engine digest

- What: `ios/EveryHeirCore/Tests/Vectors/core-vectors.json` and `edit-vectors.json` are
  regenerated with their own generators after main merged in. Only `engine_sha256` changed in
  each, from a63ae0a6... to 01941973....
- Why: main's iPhone vectors were made at the engine before the add_holding refusals and the
  moved Cypher files, so the iPhone lane's `--check` would fail after the merge.
- Checked: both generators' `--check` pass, the hash vectors already matched, and
  `swift test --package-path ios/EveryHeirCore` ran 20 tests with no failures.

### Add the claims ledger, checked by the claims grep

- What: `claims/claims.yml` has one row per claim the README makes: the surface, its exact
  wording, the technology, a proof literal, the files that must hold it, and WIRED or BLOCKED.
  `scripts/claims_grep.py` now checks it after the CLAIMS block: a WIRED row's wording is on its
  surface and its proof is in one of its named files, a BLOCKED row has a reason and isn't on
  its surface yet, ids are unique, and every literal in the CLAIMS block has a row. Values are
  JSON, so any YAML 1.2 reader agrees with the parser, which refuses anything else. The README
  says the grep checks the ledger, and the selftest gains a ledger case.
- Why: plan step 5. The CLAIMS block proved a literal is somewhere in the code. The ledger ties
  each claim to the exact file that does it, and covers the claims that aren't Relate literals
  (the pins, the sealed commit, the MCP door, the scale test, the worksheet wording).
- Checked: 17 ledger tests ran red first. The repo's ledger has 38 rows, all WIRED, and the
  grep exits 0. Seven mutants of the check each failed a test.

### Write docs/law.md from the rules file, with a --check

- What: `src/everyheir/law.py` and `scripts/write_law.py` write `docs/law.md` from
  `rules/georgia.json`. It has a table of every rule era (dates, what the engine does under it,
  status), then a section per era with its note and every quote word for word with its cite,
  source URL and source file SHA-256, then the 53-10-2 survivorship rule. The words for what
  the engine does follow plan_shares, spouse_takes and the refusal reasons. Every refusal code
  it names is one docs/refusals.json lists. A note's reference to research kept outside the repo
  is left out of the page, and the rules file is untouched. `--check` writes nothing and exits 1
  when the page is stale. The README links it, with a ledger row.
- Why: plan step 5 (the legal detail goes to docs/law.md, off the README's first screen).
- Checked: the law tests ran red first (no module). Eleven tests cover the page being current,
  a stale page failing --check, every quote verbatim with cite, URL and hash, a row and section
  per era, each row's words matching that era's spouse rule, notes without research references,
  refusal codes that exist, "Georgia only" and "not legal advice", and no dashes or semicolons
  in the page's own words. Seven mutants each failed a test.

### Add docs/JUDGES.md, the three-minute judge itinerary

- What: `docs/JUDGES.md` walks a judge through three steps: watch the land split on the page,
  run the keyless quick start from a fresh clone, and ask the committed store with the CLI or
  the `relate` line. Then a table of where each of the Official Rules' five criteria is
  answered. Page links go to https://every-heir.vercel.app, and the README's itinerary links
  the doc. Thirteen claims.yml rows cover its claims, and one more covers the README link.
- Why: plan step 5 (the judge's door, with deep links).
- Checked: ten tests ran red first (no doc). Every page link is a route the page's own e2e
  tests open, every repo link and anchor resolves, every command is one the README runs in its
  tests, the expected line is the README's, the criteria are the rules' five in order with
  their points, and there are no dashes or semicolons outside code. The claims grep exits 0.

### Add the README's phone apps section, each sentence a ledger row

- What: the README's held `### Phone apps` section, in its template slot. It names the iPhone
  app (SwiftUI, Relate Swift package 1.5.0, build 6 in App Review with manual release), the
  Android app (Kotlin, the Relate Android library 1.5.1 built from the relatedb/relate commit that
  merged PR #1108, its signed APK on the v1.0.0 release on December 10), the three phones they
  ran on, and that neither makes a network call, with the guard and the release check behind
  that. Sixteen claims.yml rows prove its seven sentences from docs/mobile.md,
  docs/mobile-test.md, the iOS and Android build files and their guard and release scripts.
  `### Phone apps` is no longer a held heading.
- Why: plan step 5, the phone facts the orchestrator set, from docs/mobile.md and
  docs/mobile-test.md.
- Checked: the heading test and a new test that every sentence in the section is a WIRED README
  row ran red first. A planted unledgered sentence fails the new test. The claims grep exits 0.

### Cite how much heirs' property there is, with a checked source record

- What: the README's use case now quotes, word for word, the sentence from Dobbs and Johnson
  Gaither (2023) that estimates 444,172 heirs' parcels in the U.S., linked to the USDA Forest
  Service Treesearch page. `docs/cited.json`
  records the paper, its page and PDF URLs, the PDF's SHA-256 and size, the quote and where it
  is. `scripts/check_cited.py` checks every record is whole and its quote is in the README in
  quotes beside its link. With `--fetch` it downloads the PDF again and checks the hash, the
  size and that the PDF's text holds the quote. Two claims.yml rows.
- Why: an audit found the use case named the problem without a source.
- Checked: the cited tests ran red first (no script). `check_cited.py --fetch` passed against
  the live PDF on 2026-12-02 (1,633,017 bytes, the quote on page 1). Planted changes to the
  number, the link, a missing field, a bad hash, non-PDF bytes and a wrong number in the PDF
  text each fail. The claims grep exits 0.

### Commit the mutation catalog, its runner and the recorded result

- What: `tests/mutation/mutants.json` holds 109 mutants. They cover the engine's share math and
  refusals, add_holding, four shared Cypher files, the model-test harness, the claims grep and
  the law page writer. Each one names its file, the old and new text, its tests and, where
  needed, a pytest -k selection. `tests/mutation/run.py` runs each selection once on the
  unchanged code first, so a test that already fails can't count as a kill. It then applies
  each mutant, runs its tests and puts every touched file back byte for byte. law.py's mutants
  rewrite docs/law.md first, so the content tests read the mutant's page. Only a pytest failure
  counts as a kill. `--record` writes `tests/mutation/results.json`. A new sums_to_one unit
  test covers a plan short of 1.
- Why: plan step 5. The mutants run during the build lived only in scratch scripts.
- Checked: the catalog tests ran red first (no runner, no record). They check that every
  mutant's old text is in its file exactly once and that no mutant's tests check the engine
  digest. They check that only exit 1 counts as a kill, and that a throwaway tree kills a real
  change, lets a comment change survive and restores the file. They also check that the record
  is for this catalog with every mutant killed. The first full run killed 103 of 110. Five
  engine refusal mutants survived because they ran against test_engine alone, so engine
  mutants now also run test_engine_election and test_edge_cases. One survived because a plan
  short of 1 wasn't tested directly, so there's a new unit test. client-02 (`api_key=None`)
  was dropped as equivalent, because the Anthropic client reads ANTHROPIC_API_KEY itself when
  the key is None. runner-11 now uses the selection that kills it.

### Say Docker is optional in the README's setup line

- What: "There's no key, no account and no Docker." is now "You don't need a key, an account
  or Docker." The old line sat right above the Docker Compose section and read as if there
  were no Docker path.
- Why: README clarity, found while writing the clean-clone gate.
- Checked: the README tests and the claims grep pass. No ledger row quoted the old line.

### Copy the files the page build reads into the Docker web stage

- What: the Dockerfile's web stage now copies `data/MANIFEST.sha256`, `data/every-heir.rl` and
  `web/scripts/`. The page build reads the first two (rules-store.ts imports the manifest, and
  the build-json plugin checks the store against its pin), and `npm run build` runs
  `scripts/size-check.mjs`. `tests/test_dockerfile.py` reads the web code's relative imports,
  the repo-root paths its build-time plugins read and the build script's `node` commands, and
  checks each one is under a COPY of the web stage.
- Why: the clean-clone gate's Docker half failed at `npm run build` on 1e1e5b3. CI builds the
  page from a full checkout, so only the README's `docker compose up --build` broke. The PWA
  plugin's error ("Couldn't find configuration for either precaching or runtime caching")
  hid the first missing file.
- Checked: the new test ran red twice, first on the manifest and size-check script, then on the
  store once it also read build-time paths. `docker build --target web-build` failed before the
  fix and passed after (31 precache entries, the size check within budget).

### Add "Check it yourself with the relate CLI" to the README, run as printed

- What: three lines a judge can paste against `data/every-heir.rl`, each a read-only open. The
  first passes J. C. Reed's id as a parameter and prints both parents. The second prints each
  settled death and its rule era. The third tries to rename J. C. Reed, and the read-only open
  refuses with exit code 6 (`WriteOnReadOnlyAccessDatabase`). The README shows their exact
  output. Three claims.yml rows. relate_footprint.py is unchanged, because none of its 24
  families covers a read-only open or parameters.
- Why: the GraphAcademy "Get Started with Relate" course's read-only, parameterized pattern,
  on the shipped store.
- Checked: the block's tests ran red first (no section). They run every line from the README
  text, compare the output byte for byte, and check the store's SHA-256 and the files beside
  it are unchanged. They check the write exits 6 with WriteOnReadOnlyAccessDatabase, and that
  the same statement exits 0 on a writable copy and changes the name there, so the read-only
  open is the only reason for the refusal. My first draft used `CREATE (:Person {id:
  'nobody'})`. It also exited 6, but only because a constraint rejected it, and that last test
  is what caught it.

### Make the README's refused-write line print the same in CI as in an agent shell

- What: the "Check it yourself with the relate CLI" block's last line now sends both output
  streams to /dev/null (`> /dev/null 2>&1`), so it prints only `refused, exit 6` everywhere. The
  block's tests run each line with only PATH, HOME, TMPDIR and LANG, and look for the error name
  on either stream.
- Why: d5116df went red in CI. relate prints a refused write's error as JSON on stdout in a plain
  shell or CI, but only on stderr when it thinks an agent runs it (`CLAUDECODE` or `AI_AGENT`
  set). My local runs had both set, so the shown output matched only there.
- Checked: with the plain-shell env the test failed locally the same way CI did, then passed
  after the fix. The block also prints exactly what the README shows from `env -i` with only
  PATH and HOME. The full suite ran with `CLAUDECODE` and `AI_AGENT` unset.

### Add data/csv and a "Seed a store from CSV" README block, checked against the engine

- What: `scripts/write_csv.py` writes `data/csv/<family>/` for each of the 9 court families from
  `data/export`: people.csv and tracts.csv as nodes, and held.csv, passed_to.csv (one row per
  share of a settled death), child_of.csv and married.csv as relationships. A file is written
  only when it has rows, since `relate import` refuses one with only a header. `--check` fails
  on any drift. The README's new block builds a store from Reed v. Norman with `relate import`
  in a temp folder and runs `cypher/holdings.cypher` on it. Four claims.yml rows.
- Why: the GraphAcademy course's CSV import step, on our own data. I used `relate import`, not
  LOAD CSV + MERGE, because its typed headers (`num:int`, `died_to:date`) carry exact fractions
  and real dates. The tests below show they arrive the same as the engine's values.
- Checked: the tests ran red first (no script, no files). For each family, the test builds the
  engine's own store with `store.build_folder` and compares owners with the imported store's.
  It compares on the day before each death, the last day each death could have happened, and
  every date the export records, and the engine's answers on the export's dates must equal the
  export's. Reed v. Norman's people, tract and four relationship types (HELD, PASSED_TO,
  CHILD_OF, MARRIED) equal the committed store's, property for property. A planted 1/5 for
  dj-norman's 1/4 moved his 1920 share from 1/8 to 1/10, so the comparison can fail. The README
  block runs as printed, its store lands under TMPDIR, and `git status --ignored` is the same
  before and after. The committed store, the exports, the rules hash and the engine digest
  didn't change. The tests run relate with a plain-shell env, and the full suite ran with
  `CLAUDECODE` and `AI_AGENT` unset, as in CI.

### Move the model test's pilot and full run earlier in the pre-registration

- What: eval/PREREG.md now runs the pilot on Wed Dec 2, right after this change is pushed, and the
  full run right after the pilot's summary is read. Before, they were set for Dec 3 and Dec 4. A
  paragraph in "Changes before any held-out call" says why and that nothing else moved.
- Why: each step now starts when the one before it finishes, instead of waiting on a date.
- Checked: no held-out case has been sent to a model, and eval/ has no records yet. The cases,
  arms, prompts, scoring, model, settings, ceilings and hash table are unchanged, and
  `model-test --check` passes with this commit as the registration commit.

### Test the model test's "no records yet" path on an empty folder, not the repo

- What: three tests in tests/test_modeltest_offline.py point `records.RECORDS` at an empty temp
  folder before running `--check`, instead of reading the repo's eval/records.
- Why: they asserted "No model-test run is recorded yet." against the real repo, so the first real
  record would turn them red with nothing wrong. They test the no-records path, and now they do
  that whatever the repo holds.
- Checked: with the pilot's records in the working tree, all three failed before this change and
  pass after it. The full suite is green.

### Record the model test's pilot run

- What: eval/records/2026-12-02 holds the pilot's 12 runs (R = 1 per case per arm, 6 cases, 2
  arms) and their summary, as `model-test --runs 1 --max-usd 10` wrote them on Dec 2. It spent
  $0.68 of the $10 cap in 178 s, with no infrastructure failures and no run left unmade.
- Why: the pilot the pre-registration at d897c19 schedules.
- Checked: the records name d897c19 as the registration commit. `model-test --check` passes with
  no key, and a new test runs it on every committed record set. That test failed with
  eval/records moved aside and passes with it. Neither record file contains an API key.

### Record the model test's full run

- What: eval/records/2026-12-02-full holds the full run's 60 runs (R = 5 per case per arm, 6
  cases, 2 arms) and their summary. It spent $3.06 of the $40 cap in 894 s, with no
  infrastructure failures, no safety refusals and no run left unmade. The command was the
  registered command plus --label, because the pilot holds the date's default folder:
  `model-test --runs 5 --max-usd 40 --label 2026-12-02-full`. Nothing else differs from the
  registration.
- Why: the full run the pre-registration at d897c19 schedules, started once the pilot's summary
  was read.
- Checked: the records name d897c19 as the registration commit, and `model-test --check` passes
  with no key on both record sets. Neither record file contains an API key.

### Freeze the model test's results into FACTS, the full run beside the pilot

- What: scripts/make_facts.py adds 35 model-test facts, rebuilt from the committed records the way
  `model-test --check` re-scores them, and only once that check passes. For the full run and the
  pilot each: runs, runs per case, dollars, infrastructure errors, runs not made, right and scored
  answers per arm for the held-out set and for Reed v. Norman, arm A's court figures given where
  the recorded facts don't decide one, and arm B's answers lost to a wrongly entered fact. Also the
  registration commit and the held-out target and family counts. The full run is labelled the
  headline and the pilot the pilot. The full run's source says it ran as the registered command
  plus --label, because the pilot holds the date's default folder. A record set the sheet doesn't
  name stops the build.
- Why: the FACTS freeze in the finish plan. Every public number must come from this sheet.
- Checked: the new tests ran red first (no such facts). They match every right and scored count
  against the per-target lines `model-test --check` prints, the court-figure and entry counts
  against its per-run lines, and runs and dollars against runs.json and summary.json. They check
  the labels and the disclosure, and that an unnamed record set fails. `make_facts.py --check`
  passes. Full run: held-out arm A 20 of 35, arm B 35 of 35, Reed v. Norman 45 of 45 for both
  arms, $3.06, no infrastructure errors.

### Show the model test's results on the court check page

- What: `/#/check` showed "Not run yet" under Model test, and the Playwright test required that
  text. The table now reads `web/src/evidence/model-test.json`, which
  `web/scripts/model-test-evidence.py` writes from `facts/FACTS.json` alone. It shows the full
  run, alone and with the graph, for the held-out figures and Reed v. Norman, then one line that
  arm A gave the court's figure on 15 held-out answers where the recorded facts don't decide one,
  then the run count, the spend, the pilot's two held-out scores and the registration commit.
  The Playwright test now reads FACTS and asserts the full-run counts on the page.
- Why: Codex review of PR #14, finding 9. The judge page has to match the committed results.
- Checked: four new pytest tests failed first (no script, no evidence file). They check the
  committed evidence equals the script's output, that every number in it equals its FACTS row
  (32 values across both sets), that a missing fact stops the script with nothing on stdout, and
  that the table reads the evidence file. The web build and the Playwright run aren't run from
  this machine, since node is blocked here.

### Check every family's CSV import against the engine's store, value and stored type

- What: a new test in tests/test_csv_import.py imports each of the 9 families' CSV files and
  builds the same family with the engine. For Person, Tract, HELD, PASSED_TO, CHILD_OF, MARRIED
  and DIED_WITH it compares every property's value and its stored type from relate's
  `valueType()`, so dates must be DATE and share fractions INTEGER. A second test is a planted
  control on Jones v. Alexander: dropping PASSED_TO's died_from column, or moving every died_to
  from 1924-12-31 to 1924-01-01, must make PASSED_TO differ while Person stays equal.
- Why: Codex review of PR #14, finding 4. Both of those changes left every sampled holdings date
  the same, and the property comparison only ran on Reed v. Norman.
- Checked: all 9 families match on every carried label and type. Both planted changes fail the
  comparison.

### Make the README's CSV block stop on a failed temp folder or import

- What: the "Seed a store from CSV" block now chains its lines with `&&` and builds the store at
  `"$dir/reed.rl"`, so a failed `mktemp` or a failed `relate import` stops it under plain bash.
  The README says so in one bullet, and says the import test also compares stored values and
  types. Both bullets have claims rows. The block's test now runs it with plain `bash -c`, not
  `bash -euo pipefail`.
- Why: Codex review of PR #14, finding 5. With `mktemp` failing, plain bash went on to import into
  `/reed.rl`. The test's `-e` hid that.
- Checked: two new tests failed first under plain bash with a logging `relate` shim on PATH. With
  TMPDIR pointing at a missing folder, the block now exits non-zero and never calls relate. With
  the shim failing `import`, it exits 6 after exactly one call, the import. The block still prints
  the 8 rows shown.

### Show the model test as answers the recorded facts support, three numbers per arm

- What: FACTS splits each arm's answers, held-out and Reed v. Norman, the way the scorer already
  counts them. `decided_right` of `decided_total` is where the recorded facts decide the share and
  the arm matched the court. `open_refused` of `open_total` is where they don't, and the arm
  stopped with an accepted reason. `court_figure_stated` (now for both arms) and
  `stated_where_undecided` count figures given where the facts don't decide one. That last count
  comes from `records.outcomes()`, which runs the same scorer as the summaries but stays out of
  summary.json, so the committed records still pass `--check`. Each arm also gets `cost_usd` and
  `p50_seconds`, and `right` and `total` stay. The court check page shows a table, "Answers the
  recorded facts support". In the full run, Claude alone matched 15 of 15, stopped 5 of 20 and
  gave 15 figures the facts don't support. With the graph it was 15 of 15, 20 of 20 and 0. One
  sentence says those 15 were the court's own figure, reached by assuming who died first.
- Why: "20 of 35 against 35 of 35" read as if the graph were more accurate. On the 15 answers that
  made the difference, Claude alone gave the court's figure, and the answer key scores those
  targets as ones the recorded facts can't decide. Three numbers per arm say what each arm did.
  The key names are the ones the docs and the film bind to.
- Checked: the FACTS tests failed first. They read every per-run line `model-test --check` prints
  for the four counts and the court figures given. They also count the figures given where the
  facts don't decide straight from runs.json, without the scorer, and recompute each arm's cost
  and median time from runs.json. They also check `right` = `decided_right` + `open_refused` for
  every arm. The evidence tests check all 94 values against FACTS, and that the page's sentence
  holds (figures given where the facts don't decide equal the court figures given).
  check.e2e.ts asserts each row's two cells exactly. Two mutants whose target text moved into
  `_score_answer` were updated, still killed, and the whole catalog re-recorded. The web build
  and Playwright weren't run here (node is blocked).

### Check where the Dockerfile puts each file the page reads, not only that it copies it

- What: tests/test_dockerfile.py now resolves each `COPY` destination against the web stage's `WORKDIR` and checks that every repo file the page reaches by a relative path lands at `/app/<the same path>`. A later `COPY` of the same file wins, the way Docker applies them.
- Why: a Codex review of PR #14 found the test only checked that each file was copied somewhere. A file copied to the wrong folder passed the test and broke the page in the image.
- Checked: a new test plants two wrong destinations (vercel.json under `/app/web/`, the Cypher folder under `/app/queries/`) and both are caught. It failed first against the old check. The committed Dockerfile passes.

### Stop the mutation runner cleanly: restore on a signal, refuse an empty or unknown selection

- What: tests/mutation/run.py turns SIGTERM, SIGHUP and SIGINT into a normal exit, so the `finally` that puts the mutated file back always runs. `--only` with an id the catalog doesn't have, or a selection that ends up empty, stops with exit 2 before any test runs.
- Why: a Codex review of PR #14 found that a stopped run could leave a mutant in the source tree, and that a typo in `--only` ran nothing and reported success.
- Checked: new tests start the runner on a slow mutant, send each signal and confirm the file is byte for byte what it was. All six new tests failed first. Unknown and empty selections exit 2 with the reason and run no test.

### Name every label and relationship the store holds in the README's graph model line

- What: the README's "What the graph models" line now names `Quote`, `SurvivorshipRule` and `STATED_BY`, and says `DIED_WITH` appears only when a family records no order of death, so the committed store has none.
- Why: the line named `DIED_WITH`, which the committed store doesn't hold, and left out `STATED_BY`, which it does.
- Checked: tests/test_readme_model.py reads every label and relationship type from data/every-heir.rl with the relate CLI and fails on any the line doesn't name, and on any name the ontology doesn't define. It failed first on the old line.

### Say who checked each rule era, instead of "checked by a person"

- What: docs/law.md now names each recorded check that still counts. Every quote of the 1863, 1969, 1998 and simultaneous-death rules was cross-checked by a Claude session Stephen delegated the check to, and for O.C.G.A. 53-2-1 Stephen Sookra also read every quote except the O.C.G.A. 53-1-1(b) one. The FACTS description of `rules.eras_checked` says the same. The table cell reads "Verified, with a recorded check."
- Why: the page and FACTS said "each quote checked by a person" for eras whose only check was the delegated Claude session's.
- Checked: new tests in tests/test_law.py failed first. They read the status line of each checked rule, Stephen's line on 53-2-1, and that a check whose quotes changed since it was recorded isn't named (the same digest test rules.check_people uses). No page or FACTS line says "checked by a person". src/everyheir/rules.py is unchanged, so the engine digest doesn't move.

### Tie each model-test record set to one of the two run commands PREREG registers

- What: `model-test --check` reads the two run commands eval/PREREG.md registers (`--runs 1 --max-usd 10` and `--runs 5 --max-usd 40`). Each record set must have run both arms under one of them, and no command may have two record sets. PREREG is unchanged.
- Why: a Codex review of PR #14 found the check trusted a record set's own `runs_per_case`. A set that ran 2 per case matched its own summary and passed, though no registered command runs 2.
- Checked: tests/test_record_schedule.py failed first. It reads the two commands from PREREG, passes the committed pilot and full run, and catches a set off the registered commands, a second set for one command, and a set that ran only one arm. With the pilot's command taken out of the registration, `records.check` itself reports the pilot's set. The offline tests that build one-arm fake record sets to test re-scoring now leave out the command check's own messages for those sets.

### Bind each model-test record set to the code and data its runs read, by git

- What: `model-test --check` finds the commit that added each record set's runs.json and requires every run input there (src, cypher, rules, families, pyproject.toml and uv.lock) to match the registration commit. A record set no commit holds yet, or one recorded after an input changed, is a problem.
- Why: a Codex review of PR #14 asked for the runner's source to be bound to each record set. Both committed sets already sit in commits whose run inputs match the registration commit d897c19, so git binds them without a new field in the records. Git can't show a file edited but never committed while a run was going. That limit is written in the check's docstring.
- Checked: tests/test_record_inputs.py failed first. It passes the committed sets, and in a throwaway git repo it catches a set recorded after a source change, a set no commit holds yet and an unknown registration commit, and passes a set recorded after a change outside the run inputs.

### Write down the two run commands with labels that don't collide, beside PREREG

- What: eval/RUN-COMMANDS.md gives PREREG's two registered run commands as registered, then the form that runs both on one day: the full run adds `--label 2026-12-02-full`, exactly as the Dec 2 full run did. Each full-run fact in FACTS points to the note. PREREG is unchanged.
- Why: a Codex review of PR #14 found that PREREG's two commands, run on the same day, collide on the records folder. The second stops before any call (src/everyheir/modeltest/command.py checks the folder first), so the full run needed `--label`.
- Checked: tests/test_run_commands.py failed first on the FACTS pointer. It checks that the first block is word for word what PREREG registers, that the second adds only a label, that the labelled folder holds a 5-per-case run with a $40 cap and the date's folder a 1-per-case run with a $10 cap, and that the CLI takes `--label`.

### Judge each model-test record set by the tree it was registered under

- What: `model-test --check` and the FACTS writer now read the rules, the family files and the sealed record from the registration commit's own tree (`git archive` into a temporary folder), and build the case list and the expected prompts from that. eval/PREREG.md and eval/scoring.json are unchanged.
- Why: the check built its case list from the live rules. Once the 1982 to 1997 eras are encoded, gigger-v-white would stop being a family the runs left out, and both committed record sets would fail a check they passed when they were made.
- Checked: tests/test_check_registered.py failed first. In a local clone it breaks one quote in every era, so no era verifies under the live rules. The old check then reports problems and the new one reports none. The tree it reads holds the registration commit's rules byte for byte, and an unknown commit stops the check. `everyheir model-test --check` and `make_facts.py --check` pass on the committed records.

### Check the run inputs at every commit that changed a record set, not only the one that added it

- What: `model-test --check` now walks every commit that changed a file in a record set's folder (adds, rewrites, deletes, re-adds) and compares each one's run inputs with the registration commit's. Each commit whose inputs differ is its own problem, naming the commit.
- Why: review round 2 found the check read only the first commit that added runs.json. A later rewrite from changed code, a summary.json rewrite, or a delete and re-add all passed.
- Checked: three new tests in tests/test_record_inputs.py build each case in a temporary repo and failed first, returning no problem. Both committed record sets still pass, since each folder was changed by one commit only (fdbbbc7, 6f54332).

### Refuse a record set whose files differ from the last commit

- What: `model-test --check` now reports a record set whose folder holds an edit, a staged change, a deletion or an untracked file that HEAD doesn't have, naming each file. If git can't read the folder's state, that's a problem too, not a pass.
- Why: review round 2 found that an uncommitted edit to runs.json was checked as if git had recorded it, so the commit binding said nothing about what was actually read.
- Checked: the new test in tests/test_record_inputs.py edits a committed runs.json, then adds an untracked file, and failed first. The git-failure test was written after the code, so I broke the check by hand and watched it fail before restoring it. Both committed record sets are clean in the working tree.

### Follow a record's files back through renames when checking their run inputs

- What: `model-test --check` follows each committed file in a record set's folder back through renames (`git log --follow`), so a commit that recorded it under another path is checked too. A git failure while reading that history is reported as its own problem, where before it read as "no commit records it yet".
- Why: review round 2 found that a `git mv` made the rename commit the only one the check saw. A record made from changed code under another name, with the code reverted before the move, passed.
- Checked: new tests in tests/test_record_inputs.py move a folder and move a single file, and both failed first, returning no problem. A test that fails git's history read failed first with the old "no commit" message. Both committed record sets still pass.

### Stop model-test --check in a shallow clone, with how to fix it

- What: `model-test --check` asks git whether the clone is shallow before anything else. If it is, the check stops with one problem, "--check needs the full git history, and this clone is shallow: run git fetch --unshallow", and never reads the registration commit's tree. If git can't answer, that's a problem too.
- Why: review round 2 found that in a shallow clone `registered_commit` can return the graft root, and the commits that changed a record set can be cut off, so the check could compare against the wrong tree.
- Checked: tests/test_record_history.py failed first. It makes a real `--depth 1` clone, checks that `check` and `check_at_registration` stop there, and checks that the registration tree is never read. CI checks out with `fetch-depth: 0`, so its run is unaffected.

### Say plainly what model-test --check binds and what git can't show

- What: eval/RUN-COMMANDS.md and the `input_problems` docstring now say what the check reads: the run inputs at every commit that recorded, rewrote or moved a record set, the full history, and record files with no changes git hasn't recorded. They also say what it can't see. A run made on code that was edited and put back before the commit, or never committed, leaves nothing in git, so the check binds the committed inputs, not what ran in memory.
- Why: review round 2 asked for the limit to be stated where --check is described, so nobody reads the binding as more than it is.
- Checked: the new test in tests/test_run_commands.py failed first, then passed with both texts in place. Every behaviour the note names is in records.py: `_record_commits`, `_uncommitted` and `history_problems`.

### List record sets from git, so a deleted runs.json can't hide one

- What: `model-test --check` takes its record sets from every folder under eval/records that the last commit holds a file in, plus any working-tree folder with a runs.json. A folder whose runs.json is gone is still checked. Its uncommitted deletion is named, a committed one reads "the last commit holds no runs.json", and the re-scoring step reports the missing file instead of skipping the folder. Git lists names with `-z` and `core.quotepath=false`.
- Why: review round 3 found that both loops asked the working tree for runs.json. Deleting it and keeping summary.json made the record set silently disappear from the check.
- Checked: two new tests in tests/test_record_inputs.py failed first: an uncommitted then a committed delete of runs.json, and the folder listing. The test helper now writes summary.json too, as real record sets do. Both committed record sets still pass.

### Read record paths unquoted, so a non-ASCII folder keeps its history

- What: the record-set checks list files with `-z` and `core.quotepath=false`, through one helper. A record folder whose name holds non-ASCII letters is followed back through renames like any other, and its changed files are named as written.
- Why: review round 3 found that `git ls-files` quotes non-ASCII paths by default. `git log --follow` then got an escaped string and returned no history, so a commit that recorded the set under its old name went unchecked.
- Checked: the new test in tests/test_record_inputs.py records from changed code, reverts, moves the set to `rés` and adds `é.json`. It failed first, with the history lost and the name quoted. The working-tree git-failure test now fails the new listing helper.

### Walk every merged branch for a record set's commits, and skip merges that only carry records

- What: the commits that changed a record folder are read with `--full-history`, so a side branch a merge brought in is never dropped. A merge that leaves the folder exactly as one of its parents had it is left out. It only carries that parent's records, and that parent's own commits are walked and checked.
- Why: review round 3 found that git's default history drops a side branch when the merge's record files match one parent. A record file written on that branch from other code went unchecked. Skipping merges that carry a parent's records keeps a merge of main into a branch (like a7674da) from being flagged for main's newer code.
- Checked: the new test in tests/test_record_inputs.py failed first. Its side branch writes a file into the record folder from changed code and deletes it before the merge. Guard tests cover a merge that keeps the first parent's records, a merge that brings records in from the side, and an identical record on a side branch. With the skip turned off by hand, the first two went red. In a scratch clone I merged this branch into origin/main (b30621e): the registration still resolves to d897c19 and no record set has a problem.

### Derive the model test's run inputs from a trace of what a run opens

- What: `RUN_INPUTS` now holds the ontology, the sources the rules' quotes are checked against, and the sealed held-out record, besides the package, the Cypher, the rules, the family files and the lockfiles. tests/trace/run_reads.py traces every repository file a run opens in a fresh interpreter, with an audit hook set before the package loads. It does what `everyheir model-test` does: the rules, the preflight, the registration, the case list, and both arms of every case against a scripted client. tests/test_run_inputs.py fails if a traced file isn't covered, or if an entry is never read (the lockfiles excepted, since uv reads them before Python starts).
- Why: review round 3 found the list was written from memory and missed files a run reads. cypher.py loads ontology/every-heir.yaml, the rules check their quotes against sources/, and the case list reads results/held-out-sealed.json.
- Checked: the cover test failed first and named the 30 uncovered files (1 ontology, 1 sealed record, 28 sources). Both committed record sets still pass: none of the new inputs changed between d897c19 and fdbbbc7 or 6f54332. eval/RUN-COMMANDS.md names the new list.

### Build the registered case list with the registration commit's own code and Cypher

- What: `model-test --check` and the FACTS builder get the registered case list from `registered_case_list`. It runs the registration tree's own `case_list` in a fresh interpreter, with that tree's src first on the path, and fails unless the package really came from the tree. The list comes back as JSON with fractions and dates tagged, and is rebuilt into today's types. A field this code can't read stops the check instead of guessing.
- Why: review round 3 found the historical case list was built with this checkout's Cypher, ontology and engine. A Cypher file removed later would break the check on old records, a failure that says nothing about the records.
- Checked: three new tests in tests/test_check_registered.py failed first. With today's cypher/ folder emptied, the in-process build raises FileNotFoundError and the snapshot build returns the same case list as before. A snapshot whose own `case_list` is sabotaged makes the build fail with its message, which proves the snapshot's code ran. `check_at_registration` goes through the new function. Both committed record sets pass and FACTS doesn't change.

### List every refusal code a shipped path can give, and fix three message wordings

- What: `refusals.py` gains `as_of_unclear`, `owner_estate_unsettled`, `settle_first` and `unknown_tool`, the four codes the holdings read, the court check and the model tools could print with no row in `docs/refusals.json`. They sit under two new groups, `holdings` and `model_tool`. The `already_settled` fix is two sentences. Settle's child-link assumption ends with a period on every client (Python, Swift, Kotlin and the web copy), and the not_person_checked message says "has no recorded check that still counts" in place of "is not checked by a person". docs/refusals.json, docs/refusals.md, the exports, vectors, results and FACTS are rebuilt, and docs/CHANGES-AFTER-SEAL.md gains the row for the new engine digest.
- Why: the refusals page promised every code, and the holdings path printed `as_of_unclear` with no reason or fix anywhere. A recorded check can be a delegated cross-check, so the old message claimed a person who may not have looked.
- Checked: the completeness test now collects codes from every refusal call and code tuple in `src/everyheir`, the CLI's printed codes, the model tools' and checks' code tables and the registered arm A schemas. It failed first on the four missing codes, as did the no-semicolon test, the set-wording test, the assumption test and the release-refusal test (7 failed with the old `refusals.py` and `engine.py` put back). The web, iOS and Android readers of `refusals.json` read only code, reason and fix, so the new `when` groups don't reach them.

### Name the line of descent in loop and married-in-line refusals

- What: a refused `add_child` or `add_marriage` now says which line it would break. `cypher/loop_path.cypher` finds the shortest CHILD_OF path between two people, and `cypher/married_link_path.cypher` finds the two parts of a married couple's line that a proposed parent link would join. The message lists each step, for example "'x' would become their own ancestor: 'g1' is a child of 'c1', and 'c1' is a child of 'x'", with "would be" on the proposed link. iOS and Android run the same two files and give the same words, and the edit-vector generator reads them, so the phones are checked against the engine.
- Why: a refusal that names only the two people leaves the reader to find the loop. These paths come from the graph, so the message shows exactly what the record says.
- Checked: the cycle, grandparent-marriage and spouse-line tests failed first on the old message (6 failed with the old `engine.py`). Two added cases cover a spouse at either end of the proposed link (a zero-length part of the line). Each refusal leaves every node and edge as it was. The path queries use the same 30-generation bound and the same two cases as the guards, and `test_descent_bound.py` pins the bounds. `swift test` on EveryHeirCore passed 25 of 25 against the regenerated edit vectors. The new `$pairs` parameter is sorted as a non-date in `test_wire_parity.py`.

### Ask what-if questions in one rolled-back transaction

- What: `Graph.what_if` and `everyheir what-if --family F` answer three questions on a writable graph: both death orders for a DIED_WITH pair with no simultaneous-death rule for its date (`--both-orders PERSON`), what a tract's owners would hold if a living owner died tomorrow (`--dies-tomorrow PERSON --tract T`), and how one death settles under a named rule era (`--death PERSON --era ID`). Each opens one transaction, works through the engine's own fact changes and settle, and always rolls back, even when settle raises. Results are wrapped as hypothetical, the node and relationship counts before, during and after are reported, and a count that differs after the rollback raises. Every CLI line starts with "hypothetical: " and the last says the store was not changed. A named era still has to be verified, and in release mode person-checked. Development mode settles under a verified era no person has checked and marks it.
- Why: a family wants to see both answers when the record can't say who died first, and an owner wants to see a tract's future split, without writing a guess into the store.
- Checked: 21 of the 22 new tests in tests/test_what_if.py failed first (the 22nd checks the registered prompt codes, which don't depend on this). They compare every node, edge and property before and after each question, and check that settle raising mid-question still rolls back. The both-orders question keys on `simultaneous_death_rule_unread`, the code settle gives a pair with no rule for its date, and settle's codes are unchanged. Only `engine_sha256` moved in the court-check results, exports and vectors.

### Show the path behind each owner's share

- What: `cypher/owner_paths.cypher` returns every path of PASSED_TO steps from a tract's original holder to each owner on a date, with the same date test `holdings.cypher` uses to count paths. `Graph.owner_paths(tract, as_of, owner=None)` returns them by owner. `everyheir holdings` prints "via J. J. Reed, then Rachel Norman Reed" under each owner, or "original holder" when no death has moved the share. The README's Bolt example now reads the same Cypher file with parameters.
- Why: a share like 1/4 means little until you see the deaths it came through, and the graph already holds that chain.
- Checked: three holdings tests failed first with the old engine and CLI. On Reed v. Norman's court date, J. C. Reed's two paths come back in order, an owner filter returns only that owner, and each owner's path count equals the `paths` count holdings reports. Before any death, J. J. Reed's line reads "original holder" and the output has no "via J. J. Reed" (failed first on the earlier wording). The new `$owner` parameter is sorted as a non-date in `test_wire_parity.py`.

### Say who took nothing at each death, and why

- What: `cypher/left_out.cypher` lists every spouse, descendant, parent and sibling who got no share at a settled death, with a reason read from the graph: died before this death, treated as dying first under the simultaneous-death rule in force, a closer heir in their line took it, or the spouse and descendants took the estate. A relative the graph can't explain gets `unexplained`. `Graph.left_out(decedent)` returns them, and `everyheir holdings` prints "took nothing: Elizabeth Norman Reed (died before this death, 1902-01-01 to 1902-12-31)" after each death's shares.
- Why: a family reading the shares asks first about the person who isn't on the list. The answer is already in the graph.
- Checked: 8 tests failed first with the old engine and CLI. Every linked Reed relative has a share or an explanation, both simultaneous spouses name O.C.G.A. 53-10-2 from a store reopened read-only, the survivorship reason holds on an open line while another line has a living heir, and no settled death in any family file has an unexplained gap. Reed's holdings output at 5d4a77c is byte-identical to the new output once the "took nothing" lines and the engine digest in the banner are set aside. The simultaneous-death wording says "treated as dying before this death", because the rule works estate by estate (failed first on "dying first").

### Carry each fact's opinion sentence and cite into the exports

- What: every fact in a court family's export (each person, child link, marriage, death pair and holding) now carries the quoted opinion sentence it rests on and the opinion's cite, and each person carries the quoted evidence for each recorded field. `data/export/schema.json` gains the fields and requires them for court families, and `web/src/engine/export-types.ts` is regenerated from it. Loading a family now checks that each opinion's cite equals its source's title in sources/manifest.json, less the ", Caselaw Access Project bulk JSON" ending, that each recorded fact has quoted evidence, and that evidence given for a fact recorded as null still quotes the opinion. Once the family's top-level keys are present, it lists every problem in the family at once.
- Why: an export that names a child link without the sentence that shows it asks the reader to trust it. With the quote and cite in the file, the web page and the phones can show where each fact came from.
- Checked: 17 export tests failed first with the old export, family and quote code. A fresh build of every export validates against the committed schema, and a Reed export with one child link's quote removed fails it. Every fact in every family carries opinion evidence. The schema stays in data/export, where build_store keeps it, and the phones' readers (Android JSONObject, iOS Decodable) ignore keys they don't use. Settle, holdings and the court-check results are unchanged apart from `engine_sha256`.

### Re-score every recorded run with the registration commit's own engine

- What: `model-test --check` now takes everything that depends on the engine from the registration commit. A fresh `python -I` process runs that tree's own case list, prompt files, settings, per-run reply check (arm B's tool calls replayed through a fresh graph) and re-score, through the new `src/everyheir/modeltest/recheck.py`, which imports nothing from the package and calls only functions the registration commit already had. The records go in on stdin, and the answer comes back as JSON. This checkout's code keeps the git checks (history, order, inputs, command) and the comparisons. If the registration commit's code can't run, can't be read, or skips a run, that is a reported problem and the check exits 1. eval/RUN-COMMANDS.md says the whole check runs against the registration commit.
- Why: a later engine change, like a reworded refusal, would fail runs that were right under the code they ran on, which says nothing about the runs. The digest batch is about to change the engine.
- Checked: four new tests in tests/test_check_registered.py failed first. With the survivorship_unclear fix reworded in this checkout, the live check reports 24 "replied otherwise" problems and the registered check passes. A registration tree whose code raises, and one whose recheck skips a run, each give a problem, not a pass. Both committed record sets pass `model-test --check` with no problems, and FACTS doesn't change. Mutant records-26 moved with its line, records-32 removes the skipped-run guard, and the whole catalog was re-recorded: 110 of 110 killed.

### A readable page for every statute quote and every opinion

- What: `sources/pages.json` gives each statute quote in `rules/georgia.json` (26 rule and quote pairs) and each opinion a family file quotes (9) a page a person can open: the Internet Archive scan page (`details/<id>/page/nN`, with the printed page where the scan has one), the Code section's anchor on the Public.Resource.Org page, the Digital Library of Georgia record, or the case.law reader with its plain HTML copy. It also records the five links checked by hand. The README points to it under "Where the data lives". `rules/georgia.json` and `sources/manifest.json` don't change.
- Why: the manifest's URLs are raw downloads (a 3 to 12 MB djvu text file, a bulk JSON), which a judge can't read at the quoted line.
- Checked: tests/test_source_pages.py failed first (the file didn't exist). It checks every quote pair and every family's opinion has exactly one entry, and builds every URL from `sources/manifest.json`. The scan pages came from archive.org's search inside each book, which gives the scan leaf, and each item's `page_numbers.json`, which gives that leaf's page index. Two of them, n2756 and n31, agree with the page links the manifest already held. By hand with the TinyFish fetch tool: the three Code anchors are the headings for 53-2-1, 53-10-2 and 53-1-1, the 1861 Code page loads as that book, and Reed v. Norman's plain HTML copy holds the quoted sentence. The case.law reader is a JavaScript app the fetch tool didn't render, and the other eight opinions' links are built from the same pattern without being opened.

### A troubleshooting section in the README

- What: "Troubleshooting" under "Setup and run" covers five problems, each with what the reader sees and the fix: the relate CLI not found (install it with `scripts/install-relate.sh`), a write refused with exit 6 on the read-only store (expected, with a line that tries it on a copy), `model-test --check` in a shallow clone (`git fetch --unshallow`), Docker Compose without `EVERY_HEIR_BUILD_SHA`, and Python older than 3.12 without uv (`PYTHON=python3.12`). Each claim has a row in `claims/claims.yml`.
- Why: each of these stops a judge with a message and no next step in the README.
- Checked: tests/test_readme_troubleshooting.py failed first (7 tests, no section). Every quoted message is compared with the text the code prints. The tests run each fix where CI can: the read-only write exits 6 and leaves the store's SHA-256 as it was, the copy line writes to a copy in a temp folder, a `git clone --depth 1` of the repo gets the shallow-clone PROBLEM line from `model-test --check` and `git fetch --unshallow` then makes it whole, `docker compose config` fails without the variable and passes with a 40-hex SHA, and judge-demo with no uv and an old Python exits 2 with the quoted line. The copy line uses `mktemp -d "${TMPDIR:-/tmp}/every-heir.XXXXXX"`, the README's own pattern, because macOS `mktemp -d` with no template ignores `TMPDIR`.

### Refuse a holdings date before the family file's earliest record

- What: `everyheir holdings` refuses an as-of date before the earliest born, born_by, died or alive_on date in the family file. It exits 2 with "<date> is before anything this family file records (its earliest date is <date>). Ask for <date> or later." on stderr and nothing on stdout. For Reed v. Norman that date is 1883-03-01, J. C. Reed's birth. A date that's allowed but falls before the first death still answers, now with an `assumed:` line saying the file records who held the land only as of the first death and doesn't date when the holding began. The README's two holdings lines and the AGENTS.md exit-code row say so, with two claims rows. This ports d02728d from the self-audit branch onto today's main, without its changelog text.
- Why: `holdings --asof 1700-01-01` exited 0 and named J. J. Reed as owner, a date with nothing in the record behind it.
- Checked: 13 tests in tests/test_holdings_command.py failed on the parent commit. Before the floor, 1700-01-01 and 1883-02-28 are refused with nothing on stdout. On it, 1883-03-01 answers jj-reed 1/1 with the assumed line. After it, 1890-06-30 keeps its answer and gains the line, and 1920-12-31 has no such line. Every family in `families/` is refused the day before its earliest date, read straight from the file's text, and answers from that date on.

### Say in the README how AI was used, and how to re-run or check the model test

- What: "How I used AI" before "Limits" says which AI tools built and reviewed the code, that each finding was checked against the source, and that no model runs on the core path. "The model test" says it calls Anthropic's API with `claude-opus-5-5`, that a re-run takes your own key in `ANTHROPIC_API_KEY` (in `.env` or the shell) and a registered command from `eval/RUN-COMMANDS.md`, what a keyed run refuses without, and that `uv run everyheir model-test --check` re-scores every published record set with no key. Each line has a claims row.
- Why: a judge reading the README couldn't tell what AI did, or how to check the model test's published numbers without paying for a run.
- Checked: tests/test_readme_ai_use.py failed first on the README tests (no section). The paragraph must equal the approved text. The model id must equal `eval/config.json` and `runner.MODEL`, and no other model id may appear in the README. The parser accepts `--check`, `--runs` and `--max-usd`, the `model-test` extra holds anthropic, and the keyed command is one of the registered lines. `load_env` reads the key from a `.env` file, and with no key the keyed command prints "ANTHROPIC_API_KEY is not set" and returns 2 without making a client. No file under `src/everyheir` outside `modeltest` imports anthropic, and nothing under `scripts/` or `web/src/` names it.

### Stop listing the sealed answers file as a family

- What: `everyheir holdings` builds its list of families with `family_paths()`, which leaves out `families/held-out-answers.json`, and treats `--family held-out-answers` as an unknown family: exit 2 with the usual "no family ... the families are: ..." line, before anything opens the file. The README and the AGENTS.md exit-code row tell the reader to pick an id from the list the command prints, instead of from the `families/` folder, which holds the answers file too.
- Why: the unknown-family message listed held-out-answers as if it were a family, and `--family held-out-answers` got past that check and failed later in the loader with a different message.
- Checked: both new cases in tests/test_holdings_command.py failed on the parent commit: the list held held-out-answers, and the answers file reached the loader. Now an unknown id and held-out-answers both exit 2 with nothing on stdout and the list equal to `family_paths()`, and a stub in place of the loader fails the test if either id reaches it. No other listing of the folder was found in `src/`, `scripts/`, the README, AGENTS.md or docs/JUDGES.md.

### Print Relate's own PROFILE plan for the holdings query

- What: `uv run everyheir explain [--tract TRACT] [--asof YYYY-MM-DD]` runs `PROFILE` on the text of `cypher/holdings.cypher` with the relate CLI, read-only on `data/every-heir.rl`, and prints the row count, the planner and runtime from the plan's own args (`planner relate 1.5.0, runtime relate 1.5.0`), one line per operator with its rows, db hits and time, and the total db hits and elapsed time. Fused operators show "-" and the operator they were fused into. Without the relate CLI it prints judge-demo's install line and exits 2. The README shows the command and a real run's output under "Relate's plan for the holdings query". The command is a use of Relate capability family 14 (EXPLAIN and PROFILE shown to a user), so `scripts/relate_footprint.py` now finds 14 of the 24 families, and docs/relate-notes.md's table and the FACTS sheet say so.
- Why: the README said the holdings query follows each path with Relate, and there was no one-line way for a judge to see Relate's own plan and counters for it.
- Checked: tests/test_explain.py failed first (7 cases, no such command). The tests check the shape, not the times: the first three lines, ProduceResults first with 8 rows, an Expand over PASSED_TO, a fused operator, integer rows and db hits, and a total equal to the sum. The README's pasted output must have the same first lines and the same operators in the same order as a live run. The store's SHA-256 doesn't change. A PATH without relate gives the install line and exit 2, a bad date exits 2, and a missing store passes relate's own error through with exit 1. The relate-db Python package's plan has no planner version, so the command uses the relate CLI, as measured before it was written.

### Serve the model test's entry tools over MCP

- What: `uv run everyheir mcp` is an MCP server over stdio with the model test's seven entry tools (add_person, add_child_link, add_marriage, record_election, set_first_owner, settle_all, read_holdings). Each call goes to `modeltest.tools.Session`, so it runs the same engine the model test's arm B used, on a fresh in-memory graph per connection. It is hand-rolled JSON-RPC with no new dependency: initialize (with the instructions "Georgia only, not legal advice"), ping, tools/list and tools/call. Arguments are checked against each tool's schema before the engine sees them, a bad call comes back as an `isError` result with code `bad_arguments`, and an unexpected exception becomes a `tool_error` result instead of a crash. The README has a client config under "Enter a family with MCP", and AGENTS.md says which tools to call in which order and how to report a refusal.
- Why: the README's MCP door only reads the committed store. An agent had no way to enter a family of its own and have the engine settle it.
- Checked: tests/test_mcp_server.py failed first (8 cases, no `mcp` command). The tests drive the server through its real stdio. tools/list equals `eval/prompts/arm-b-tools.json`. Every arm B run in `eval/records/2026-12-02-full` (30 runs, 505 tool calls), replayed through the server one process per run, gives the recorded reply and the matching `isError`. Every `.rl` file under `data/` has the same SHA-256 before and after. A non-JSON line, a batch, an unknown method, a bad tool name and eight bad argument sets each get the right error, and the server still answers after each. `uv run everyheir mcp` answers initialize and lists the seven tools when started as the README's config starts it.

### Record how each Internet Archive page was found, and hold it to the manifest's own links

- What: each Internet Archive entry in `sources/pages.json` now carries its `scan_leaf`, and the note says how the page was found: archive.org's search inside the book gives the leaf the quote is on, and the item's `page_numbers.json` gives that leaf's page index, the nN in the URL. tests/test_source_pages.py now checks the leaf is a whole number no smaller than the index, and that the link is one of the manifest's own `page_images` links for that book when the manifest lists any. Its docstring no longer says every URL is built from the manifest.
- Why: the review round's Grok pass found the test accepted any page number for an Internet Archive book, so a wrong leaf would pass, while the docstring said each URL was built from the manifest. Three of the four books (1861, 1933 and the second 1867 copy) have their page in the manifest, and the 1873 page (n29, leaf 30) doesn't.
- Checked: the tightened test failed on the previous `pages.json` (no `scan_leaf`). A planted n2755 in place of n2756 for the 1933 Code fails it. The 1873 page rests on the same search-inside and page-numbers lookup as the other three, and wasn't opened by hand.

### Close three holes in the registered re-score

- What: `model-test --check` now reports a run the registration commit's code skipped (a null answer for a family that is in the registered case list). A child process that times out, or answers with something other than an object of run lists and re-scored totals, is a `RegistrationTreeError`, so the check prints PROBLEM and exits 1 instead of a traceback. FACTS publishes each record set's scores from its summary.json, which the check has just confirmed equals the registration commit's own re-score, not from this checkout's scorer.
- Why: review round 1 on the digest batch (Astra) found the skip passed silently, two child failures escaped the problem report, and FACTS could print a number the check never verified.
- Checked: 7 tests failed first with the old records.py and make_facts.py. A fake child answering `[null, []]` now gives a "skipped this run" problem. A timeout and four malformed answers each raise `RegistrationTreeError`. With this checkout's `recompute` patched to return different numbers, FACTS still publishes the registered ones. FACTS is unchanged.

### Five read fixes from review round 1: both orders, open dates, unclear dates, dower

- What: `what-if` both-orders gives the same two scenarios whichever person in the pair you name. A death date with no end to order against is refused with `bad_value` instead of a crash. `owner_paths` refuses `as_of_unclear` on a date inside a death range, as holdings does, and the README says the Bolt example needs a date holdings can answer. A widow who took dower under an era that requires an election shows "took dower, a life interest, in place of a share of the land" instead of "the graph does not explain why". `what-if` marks a dead co-owner whose estate isn't settled the same way `holdings` does.
- Why: review round 1 on the digest batch (Astra) found naming the child gave `bad_value`, `date.min` minus a day raised OverflowError, owner_paths answered on a date holdings refuses, dower read as unexplained, and what-if dropped the unsettled qualifier.
- Checked: 7 tests failed first with the old engine, CLI and left_out.cypher. Exports, vectors and court results regenerate with only the engine digest changed. A new CHANGES-AFTER-SEAL row records the digest.

### Court exports need evidence for every recorded fact, and the phone store refusal is listed

- What: in a court family's export, each person's recorded sex, birth range, death range, alive-on date and widow's election now needs its own opinion evidence in the schema, not just a quote and a cite. `store_not_verified`, the code both phones give when the bundled store's SHA-256 doesn't match its manifest, now has a row in docs/refusals.json and refusals.md with a reason and a fix, under "When the app checks its data". The refusal test reads Swift and Kotlin refusal calls too. A new test runs the browser type generator's `--check`.
- Why: review round 1 on the digest batch (Astra) found the schema didn't tie evidence to recorded fields and the refusal list missed a code the phones ship. Moving the evidence rule into `$defs` then broke the type generator, which reads every def as a type, and CI's web job never runs it.
- Checked: 8 tests failed first with the old schema and refusal list. Removing election evidence, emptying the map, or removing another fact's evidence from Reed's export fails validation. The generator check failed with `KeyError: 'type'` while the rule sat in `$defs` and passes with it inline. export-types.ts gained `born_by?`, which the born-by entry below removes again.

### "If this owner died tomorrow" says plainly that no rule era covers it yet

- What: `everyheir what-if --dies-tomorrow` on a day past the newest rule era, once the earlier deaths in the family's list settle, refuses `no_era` with "no rule era covers deaths after June 2022 yet (the newest, ga-ocga-53-2-1, ends before 2022-07-01), so a death on <day> can't be settled". The month and era come from rules/georgia.json, so the words follow when a later era is read. The engine checks this before it writes the hypothetical death.
- Why: today every "tomorrow" is past the newest era, and the old message only said no era "has been entered" for that day. No README, page, film or write-up advertises this question until the 2022+ era lands.
- Checked: the new engine test and the CLI test failed first. A grep of every tracked doc, the web source and the claims ledger finds "tomorrow" only in this changelog and docs/CHANGES-AFTER-SEAL.md. The later merge with main added docs/commands.md's what-if section, which states the limit. The phones' `no_era` message and the core vectors are unchanged.

### Link the refusals page from the law page

- What: docs/law.md now says every refusal code is on [refusals.md](docs/refusals.md), with [refusals.json](docs/refusals.json) kept as the data link. The sentence is written by `law.render()`, so the page was rebuilt with scripts/write_law.py.
- Why: the refusals page (D6) is the readable list, and the law page linked only the JSON.
- Checked: `write_law.py --check` failed on the old page and passes on the rebuilt one. A new test in tests/test_law.py asserts both links and that both files exist. It failed before the rebuild.

### Name the test behind each claim in claims/claims.yml

- What: every WIRED row in claims/claims.yml now names the test that checks it, as `path::name`, or says in `untested` why no test can. scripts/claims_grep.py fails a row with neither, with both, or whose test file is missing or defines no test of that name. It reads a test by its file's own syntax: Python `def`, Swift `func`, Kotlin `fun`, Playwright `test('...')`, and a ci-local script's `check NAME` line. Its last line counts the two kinds. The README's ledger sentence now says the ledger names the test too. A new test checks the Apache License 2.0 claim against LICENSE and pyproject.toml.
- Why: a proof literal shows the code exists. The test field shows which run would fail if the claim stopped being true.
- Rows: 72 name a test. 8 say why none can: the App Store Connect upload, review state and manual release, the runs on Stephen's own phones, the planned December 10 Android release, the Docker page (CI doesn't run Docker), and check-apk.sh's failing branch, which has no planted control yet. A test pins that list, so a new untested row needs it changed on purpose. One row's test covers part of its sentence: the worksheet e2e checks each owner and statute line, but no web test asserts the "facts still missing" list yet.
- Checked: with the license test not yet written, claims_grep named that row and exited 1. The new tests in tests/test_claims_ledger.py failed 24 times against the old checker, which refuses the field, and all pass now, as does `claims_grep.py --selftest`.

### Put the results the recorded facts support at the top of the README

- What: a block headed "Answers the recorded facts support" now sits under the README's first lines, above the judge itinerary. It shows the sealed blind court check (3 of 7 matched, 0 mismatched, 4 refused), an equal split on the same 7 figures (1 of 7), Reed v. Norman (9 of 9), and the model test on the held-out families alone and with the graph: matched where the facts decide (15 of 15, 15 of 15), stopped where they don't (5 of 20, 20 of 20), figures the facts don't support (15, 0), cost and median seconds. `scripts/write_readme_results.py` writes it between RESULTS markers from facts/FACTS.json, and `--check` fails when the block drifts.
- Why: the README's results sat in the middle of the page, and the model test wasn't on it at all. The three-number wording matches the court check page's table.
- Guards: the sentence saying Claude alone gave the court's own figure because the facts don't say who died first is written only while FACTS says every such figure was the court's, the committed records count the same 15, and eval/scoring.json says each of those targets is undecided only by `survivorship_unclear`. The writer also refuses if the equal split's figures aren't the sealed check's figures, or the graph didn't stop on every undecided answer. Two claims ledger rows name the tests behind the block.
- Checked: `--check` failed on the empty markers and passes on the written block. tests/test_readme_results.py checks the committed block, a stale block, the block's place on the page, that each number follows its fact, each refusal, and a missing fact. claims_grep passes with 74 tested rows.

### Walk through one model test case on docs/model-test.md

- What: docs/model-test.md, written by `scripts/write_model_test_md.py` from the full run's records, eval/scoring.json and facts/FACTS.json. It shows the first held-out answer arm A gave alone where the facts decide nothing (Bell v. Carter, run 1: `1/6`, the court's figure, scored `stated_where_undecided`), then arm B on the same case and run: all 16 tool calls in order, the `read_holdings` reply carrying `survivorship_unclear`, and its `refused_accepted` score. Then the results table, the development case and the pilot, and how to check it.
- Why: the README gives the numbers. This page shows what one wrong answer and one right refusal look like in the records.
- Guards: the writer picks the example the same way every time and refuses if it is not the court's figure scored wrong, if the arm B run for that case and run was not refused with a code eval/scoring.json accepts, or if any table number in FACTS differs from a count over runs.json. `--check` fails when the page drifts.
- Checked: built by Codex from a brief, reviewed here. With the writer moved away, tests/test_model_test_doc.py failed (2 failed, 20 errors). With it, 26 pass, `--check` passes, and the full suite passes (1034). The table matches the README results block, which a test asserts.

### Time a fresh clone's first answer with scripts/time_first_answer.py

- What: `scripts/time_first_answer.py --cache warm|cold` clones the committed HEAD into a temp folder, runs the README's quick start `bash scripts/judge-demo.sh` there, and records the seconds to the first figure row, to the "Sealed blind result" line and to the end. It writes each run and the median to benchmarks/time-to-first-answer.json, keyed by cache mode. Cold runs give uv a new empty package cache.
- Why: D11 asks for a measured time to first answer on a fresh clone. This is the tool that measures it. The record and the FACTS row follow in their own commit.
- Guards: it refuses, and writes nothing, when the repo has uncommitted changes, the clone's HEAD isn't the repo's, the quick start exits non-zero, or either line never appears. The clock starts after the clone. Temp folders are removed.
- Checked: built by Codex from a brief, reviewed here. With the script moved away, tests/test_time_first_answer.py failed to load. With it, 11 pass, including the line matching on the real `check-opinions` output.

### Record how busy the machine was during each first-answer timing

- What: each run in benchmarks/time-to-first-answer.json now carries `load_1m_at_start`, the machine's 1-minute load average when the run started. The medians stay over the three timings only.
- Why: other work on the same machine slows a run. The first real timing ran while other builds were running, so the record says so instead of hiding it.
- Checked: the record test sets a fixed load and asserts it on every run. Against the previous script it failed (2 failed). With the change, 11 pass.

### List every command with its exit codes and real output on docs/commands.md

- What: docs/commands.md, written by `scripts/write_commands_md.py`, has a section for each of the 44 commands: the three `everyheir` subcommands and the `model-test` modes, every file in scripts/ and every file in web/scripts/. Each gives the command line, what it does, what it reads or writes, and what each exit code means. 30 commands that are keyless, offline and read-only (or have a `--check` mode) are run for the page, which shows the exit code and stdout exactly. The rest show their `--help` text where safe and say why they weren't run (an API key, the network, Node, a live deployment, or they write tracked files).
- Why: D8. A judge or a new reader can see what every script does and what a non-zero exit means without opening the code.
- Guards: `--check` reruns every example and fails when any output changes. A test fails when a script or subcommand has no section, or when a listed exit code isn't in that script's source. The leak guard's file count, which differs per checkout, is shown as `<count>` and the page says so.
- Checked: built by Codex from a brief, reviewed here, plus sections for the two scripts that landed after its base (write_model_test_md.py, time_first_answer.py) and a fix to the results writer's summary. With the writer moved away, tests/test_commands_doc.py failed (5 failed). With it, all 8 pass, and the full suite passes (1053).

### Put the measured time to first answer in FACTS, the README and docs/benchmarks.md

- What: benchmarks/time-to-first-answer.json holds the first real timings, taken by `scripts/time_first_answer.py` on fresh clones of `de3ccee`: 3 runs with a warm uv cache (median 1.1 s to the first answer, 1.2 s to the end) and 3 with an empty one (2.6 s, 2.7 s). `scripts/make_facts.py` reads the record into 11 MEASURED rows (`quickstart.*`). `scripts/write_benchmarks_md.py` writes docs/benchmarks.md (each run, its load average, the medians, the model test's median seconds, and how to time it yourself) and a sentence under the README's expected output, both from FACTS, with `--check`. The timer's clean check now lets through exactly its own `--out` file, so a cold run can follow a warm one.
- Why: D11. The quick start's speed is a claim, so it is a measured number with its record in the repo.
- Caveats on the page: one machine (Apple M5 Pro, 48 GB, macOS 27.0), other builds were running (load 14.7 to 18.2 on 15 cores), and the first answer arrives with the whole report because `check-opinions` prints when it finishes. A quiet re-run before submission is an open item.
- Checked: built by Codex from a brief, reviewed here. Without the facts code and the page writer, the new tests failed (8 failed). With them, `make_facts.py --check`, `write_benchmarks_md.py --check` and `write_commands_md.py --check` pass, and the full suite passes (1066).

### Key the first-answer timings by machine, round the README line, and add a GitHub runner timing workflow

- What: every `quickstart` fact is now keyed by machine (`quickstart.mac.*`) and carries the date and the load range of its runs. The README sentence rounds to whole seconds from FACTS ("about 1 s with a warm uv cache and about 3 s with an empty one, measured on an Apple M5 Pro on 2026-12-02") and says "busy" only when every run's load was at least half the machine's CPU count. `scripts/time_first_answer.py` records the CPU count, reads the chip on Linux from /proc/cpuinfo, and takes `--machine NAME`, writing benchmarks/time-to-first-answer-NAME.json for a machine other than the Mac. `.github/workflows/time-first-answer.yml` times 3 cold and 3 warm runs on an ubuntu-24.04 runner and uploads the record as an artifact. It runs only on a push to bench/** or by hand, with `contents: read`, actions pinned by SHA and no secrets.
- Why: the first timings ran on a busy machine. The page and README now say how busy and when, and a second, neutral machine is one push away.
- Checked: built by Codex from a brief, reviewed here (the upload-artifact SHA matches its v4.6.2 tag). With the previous facts builder, page writer and timer and without the workflow, the new tests failed (18 failed). With them, the three writer checks pass and the full suite passes (1080).

### Time the first answer again with the CPU count recorded

- What: benchmarks/time-to-first-answer.json now holds new runs on fresh clones of `4c0df86` (2026-12-03): warm median 1.0 s to the first answer, cold 2.4 s, 3 runs each, with the CPU count (15) and the load at each start (10.4 warm, 11.0 cold). FACTS, docs/benchmarks.md and the README sentence are rebuilt from it. The README now says "about 1 s with a warm uv cache and about 2 s with an empty one, measured on a busy Apple M5 Pro on 2026-12-03".
- Why: the first record had no CPU count, so the writer could not say the machine was busy. Every run's load was at least half the CPU count, so it now says so.
- Note: the cold run had to write to a copy of the record. The timer's clean check lets its own record through only while it is untracked, and the record is now committed. That fix follows in its own commit.
- Checked: `make_facts.py --check`, `write_benchmarks_md.py --check` and `write_commands_md.py --check` pass. The timing, facts, README and commands tests pass.

### Add the GitHub Actions runner's first-answer timing

- What: benchmarks/time-to-first-answer-github-ubuntu-24.04.json is the record the time-first-answer workflow uploaded (run 47044551410, at `081a52f`, 2026-12-03): an ubuntu-24.04 runner with 2 CPUs (AMD EPYC 9V45) and 8 GB, median 2.2 s to the first answer with an empty uv cache and 1.0 s warm, 3 runs each. FACTS gains its `quickstart.github-ubuntu-24.04.*` rows, docs/benchmarks.md its tables, and the README one sentence ("about 2 s cold and about 1 s warm"). docs/commands.md is rebuilt because `relate_footprint.py` prints README line numbers, which moved by one.
- Why: a neutral second machine for the quick start's speed, next to the busy Mac.
- Checked: the three writer checks pass, and the timing, facts, README and commands tests pass. The bench/time-first-answer branch is deleted after this commit.

### Merge main (3d98909) into lane/docs: name the test behind main's new claims, and list explain and mcp

- What: main's 30 new claims rows (the holdings date floor, the source pages, the PROFILE plan, the README troubleshooting and AI-use sections) each now name the existing test that checks them, as the ledger requires since D13. None needed an untested reason. docs/commands.md gains `everyheir explain` and `everyheir mcp`, each with its help text and why it isn't run for the page (explain's timings change every run, mcp waits on stdin). The command guide's two "calls the Anthropic API" lines now say "calls the model's API with a key", since main's AI-use test keeps that name out of scripts/. FACTS is rebuilt by its generator, not merged by hand.
- Checked: claims_grep reports 104 tested rows and 8 untested. Every writer check passes, and the full suite passes (1126).

### Let the first-answer timer run when its own committed record is modified

- What: `scripts/time_first_answer.py` reads `git status -z` entry by entry and lets through the entry for its `--out` file whatever its status, untracked or modified. Any other changed or untracked path still refuses, and both paths of a rename count.
- Why: since the record was committed, a warm run rewrote it, git showed it as modified, and the cold run that followed refused with "source repo has uncommitted changes". The 2026-12-03 cold timing had to write to a copy.
- Checked: built by Codex from a brief, reviewed here. With the previous timer, the new tracked-record test failed (1 failed). With the fix, the timer's 23 tests pass, and so do the commands and benchmarks page tests.

### Print this clone's MCP config with scripts/mcp_config.py

- What: `uv run python scripts/mcp_config.py` prints the two MCP servers the README shows (`every-heir`, the read-only `relate serve`, and `every-heir-entry`, `uv run everyheir mcp`) with this clone's absolute store path and `--directory`, so a client started from any folder works. It exits 1 with a plain message if the store is missing. One README line under the MCP config points at it, and docs/commands.md lists it with this repo's root shown as `<repo>`.
- Why: D17. The README's config uses a relative store path, which only works when the client starts from the repo root.
- Checked: built by Codex from a brief, reviewed here (the README line moved to its own paragraph so "Ask it" still means the server). Without the script, tests/test_mcp_config.py failed (2 failed). With it, the test checks valid JSON, an existing absolute store path, this repo as the uv directory, and every other field equal to the README's config. claims_grep, the commands page check, ruff and mypy pass.

### Say that the local CI script's web checks need Node 22.13 or later

- What: the README sentence on `bash scripts/ci_local.sh` now says its web checks need Node 22.13 or later. tests/test_ci_local_readme.py reads the version from web/README.md's "Run these commands from `web/` with Node ... or later" line and checks the README states the same one, so the two can't drift.
- Why: D18. Only web/README.md said which Node the web checks need.
- Checked: built by Codex from a brief, reviewed here. Against the old README the test failed (1 failed). With the clause, it and tests/test_readme.py pass, and the commands page and claims_grep checks pass.

### Put the git clone line at the top of the quick start

- What: the README's keyless quick start now opens with `git clone https://github.com/StephenSook/every-heir.git && cd every-heir` in its own block, above the one-line JUDGE-QUICK-START block, which stays exactly `bash scripts/judge-demo.sh` for the submission kit's reader. tests/test_quick_start_clone.py checks the clone block sits before that block and that its owner and repo match `git remote get-url origin` when there is one. docs/commands.md is rebuilt because `relate_footprint.py` prints README line numbers, which moved.
- Why: D19. A judge copying the quick start gets the clone too. The URL works once the repo is public, which happens before judging.
- Checked: built by Codex from a brief, reviewed here. Against the old README the test failed (1 failed). With the block, it, tests/test_readme.py and tests/test_commands_doc.py pass, and claims_grep passes.

### Pin the test suite to Python 3.13 with .python-version

- What: `.python-version` at the repo root holds 3.13, so `uv run` uses the same Python as CI (both workflows set `python-version: "3.13"`) and the Dockerfile (`python:3.13-bookworm`). The README's `ci_local.sh` paragraph says the suite runs on 3.13 and why. tests/test_python_pin.py checks the pin, every workflow's `python-version`, the Dockerfile's Python base and the README sentence agree. `requires-python` stays `>=3.12`, since judge-demo.sh's plain-python3 fallback promises 3.12 and doesn't run the docs checks.
- Why: D20. argparse wraps `--help` text differently on 3.12, so docs/commands.md's check failed on a 3.12 environment while passing in CI.
- Checked: built by Codex from a brief, reviewed here. Without the pin the new test failed (1 failed). With it, the test, tests/test_readme.py and tests/test_commands_doc.py pass, `uv run` reports Python 3.13.13, and ruff passes.

### Keep docs/commands.md the same when unrelated files or claims are added

- What: the command guide no longer pastes output that counts the repo's own files. The `relate_footprint.py` block shows the first path for each feature, without line numbers, the "(+N more)" counts or the "walked N files" count, and points at the new `relate_footprint.py --list`, which prints every match with its line number (the default output and exit codes are unchanged). The `claims_grep.py` block shows only its summary line, with `<count>` for each total. Each shortened block says what was left out and how to see it in full. The commands still run in tests/test_commands_doc.py, and each script keeps its own floor.
- Why: D21. Any lane that added a file or a claims row made the page stale, and the web lane hit that twice.
- Checked: built by Codex from a brief, reviewed here. tests/test_commands_doc_stability.py renders the page with and without an unrelated web/src file, and with and without a new claims row. Against the previous writer it failed (3 failed). With the change it passes, and so do tests/test_commands_doc.py and tests/test_readme.py. `write_commands_md.py --check`, relate_footprint, claims_grep, ruff and mypy pass.

### Round 2 read fixes: two pairs, a child whose own estate refuses, no election, a family that won't build

- What: `what-if --both-orders` collects every estate that needs the named person's order of death. Exactly one such pair is replayed whichever member you name, even when that member's own estate refuses for another reason, such as having no heirs. A person who died with both a parent and a child, with no known order for either pair, is refused for both estates instead of getting one pair's answer. A widow whose recorded election is "none" shows "took nothing: Widow (the record shows she made no election of a child's part)" instead of "the graph does not explain why". A family that can't be built, a cycle for example, makes what-if exit 2 with every line marked `hypothetical:`, as the commands page says. The tomorrow cutoff refuses `no_era` if the rule book has no era at all.
- Why: review round 2 (Astra) found both-orders could quietly pick one of two pairs, or return a child's own refusal before checking the parent. It also found that left_out still read "unexplained" for an election of none, an empty rule book raised ValueError, and a family that failed to build left a traceback and exit 1.
- Checked: 5 new tests failed first: the chain and the no-heirs child in test_what_if, the empty rule book, the no-election widow in test_left_out, and the cycle at build. A pair of spouses still gives one pair from either name. Exports, vectors and court results regenerate with only the engine digest changed.

### The registered re-score checks each run's verdict, and FACTS publishes only what was checked

- What: the registration commit's answer must give each run either null or a list of problem strings, and every record set's re-scored totals as an object. Anything else is a `RegistrationTreeError`, which `model-test --check` reports. FACTS reads each record set's runs.json and summary.json before the check, publishes from those reads, and fails if either file changed while the check ran. A registration-tree error during FACTS's own case-list read is a FactsError, not a traceback.
- Why: review round 2 (Astra) found a verdict of `{}` or `""` passed as clean, `0` raised TypeError, and null totals raised TypeError later. It also found FACTS reread summary.json after the check, and that a timeout in its first read escaped as a traceback.
- Checked: five malformed answers and the two FACTS cases failed first. FACTS output is unchanged.

### Drop the court schema's born-by rule, which never fired

- What: the court export schema no longer has a rule for a born-by date or a `born_by` property, because exports never carry that date. A born-by date is checked when the family loads, under the rule for showing a real name. A new test requires every remaining "if this fact is recorded" rule to name a field some committed court export carries.
- Why: review round 2 (Astra) found the rule could never fire: no export has `born_by`, so deleting its evidence still validated. The earlier entry claimed the schema enforced it.
- Checked: the new test failed first on `born_by` with zero exports carrying it. Sex and death range appear in all nine committed court exports, alive-on in eight, election in two, and birth range in one (Reed). The browser types lose `born_by?` again.

### Say exactly when what-if refuses no_era and what store_not_verified means

- What: the commands page says a death tomorrow is refused with `no_era`, and that earlier deaths and the living-owner check come first. The `store_not_verified` row says the bundled data doesn't match the manifest it shipped with, which covers both a missing entry and a different hash. Four earlier entries in this file are narrowed to what the code does.
- Why: review round 2 and 2b (Astra) found Bell's family returns an earlier death's refusal before the cutoff, the phones also refuse when the manifest names no store file, and four changelog claims were broader than the code.
- Checked: refusals.json, refusals.md and commands.md regenerate from their writers and pass their checks.

### Round 3 fixes: two parents who died with their child, and a family of the wrong shape

- What: `what-if --both-orders` counts two people with an unknown order as one pair from either side, and keeps an estate tied to more people as its own entry. Naming a child who died with both parents now refuses both parents' estates. Before, the second parent's refusal was dropped. Family loading refuses a family whose `people`, `children`, `marriages`, `holdings`, `deaths`, `expected` or `simultaneous_deaths` isn't a list, so `what-if` exits 2 with every line marked `hypothetical:` instead of a TypeError.
- Why: review round 3 (Astra) found both. Round 3 was the last review round, so these fixes rest on their tests.
- Checked: both tests failed first, the second at families.py:246 with `TypeError: 'NoneType' object is not iterable`. A pair of spouses and a parent-child pair still replay from either name.

### The re-score must cover every arm that ran, and FACTS reports what it can't read

- What: `model-test --check` reports a record set whose registered re-score has no totals for an arm that ran in a block, instead of comparing nothing for that block or failing with a KeyError. A timeout reading the registration commit is a `RegistrationTreeError`. FACTS reports a record file it can't read as a FactsError after the check has had its say, instead of a FileNotFoundError.
- Why: review round 3 (Astra) found a re-score with no held-out arms passed, deleting the block raised KeyError, and two failures escaped as tracebacks.
- Checked: four tests failed first: the deleted block, the empty block, the `git archive` timeout and a missing summary.json. FACTS output is unchanged.

### A stronger evidence-rule test, and four changelog corrections

- What: the test that every court evidence rule can fire now evaluates each rule's own condition with the JSON Schema validator, with a planted rule no export meets as a control. The `store_not_verified` reason says the bundled data couldn't be checked against its manifest, which also covers a manifest that can't be read. Four earlier entries are corrected: how many exports carry each fact, when the loader lists every problem, what happened to the browser types, and when the tomorrow cutoff answers.
- Why: review round 3 (Astra) found the test only looked for a string in the field, so a rule with a specific value could pass while never firing, and four changelog lines said more than the code does.
- Checked: the planted rule is caught. refusals.json and refusals.md regenerate.

### Fail when a judge-facing page says the Android app is on Google Play

- What: tests/test_no_play_store_claims.py reads the README, AGENTS.md, every docs/*.md, web/index.html, web/src, web/public and the iPhone store text, and fails on "google play", "play store", "play console" or "get it on play", naming each hit as file:line. It also checks that the README's phone-apps paragraph still says the Android app ships as a signed APK on the release, and that the scan read at least 10 files including the README. A planted control in a temp folder proves the scanner reports each form and passes "get it on your phone".
- Why: D22. Google Play's closed-test rule (12 testers for 14 days) rules out a Play listing before judging, so the Android app ships only as the signed APK on the GitHub release.
- Checked: built by Codex from a brief, reviewed here (the pattern narrowed from "get it on" to "get it on play", so ordinary prose doesn't trip it). With the scanner disabled, the planted-control test failed. With it, all three tests pass on the current tree (107 files, no hits).

### Count the from-empty vector's refused calls correctly in the README and family-format

- What: the README and docs/family-format.md said `vectors/from-empty.json` has "one call the engine refuses". It has 3. Both now say so, and tests/test_from_empty_docs.py counts the refused steps in the vector and checks each doc states that number.
- Why: D23 item 4, from the cross-lane audit.
- Checked: built by Codex from a brief, reviewed here. Against the old docs the new test failed for both files. With the fix it passes, and so do tests/test_readme.py and the commands page check.

### Narrow the FACTS header and the README pitch to what they can promise

- What: docs/FACTS.md's header (written by `scripts/make_facts.py`) now says every test and store number comes from the sheet, instead of every number on the README, the page, the write-up and the film. The README's first sentence now ends "and whose signature it may need", and tests/test_readme.py's PITCH matches. FACTS is rebuilt by its generator.
- Why: D23 item 5. The sheet doesn't hold every number on every surface, and the signature list shows who may need to sign, which a lawyer confirms.
- Checked: built by Codex from a brief, reviewed here. With the new pitch and the old PITCH the README test failed, and `make_facts.py --check` failed on the old header. After the change, `make_facts.py --check` passes and so do tests/test_readme.py, tests/test_facts.py and tests/test_readme_results.py. No other judge-facing surface used the old phrase.

### Add SurvivorshipRule and STATED_BY to the AGENTS.md schema

- What: AGENTS.md's schema list now names the `SurvivorshipRule` node and the `STATED_BY` relationship, with their meaning taken from ontology/every-heir.yaml.
- Why: D23 item 6. An agent reading the store met both with no description.
- Checked: built by Codex from a brief, reviewed here. tests/test_agents_md.py passes.

### Fix the two broken links in the law-page changelog entry

- What: the "Link the refusals page from the law page" entry linked `refusals.md` and `refusals.json` relative to the repo root, where neither file is. They now point at docs/refusals.md and docs/refusals.json.
- Why: D23 item 7, from the cross-lane audit.
- Checked: both targets exist (`docs/refusals.md`, `docs/refusals.json`).

### Note the web-only forget_election edit in docs/family-format.md

- What: docs/family-format.md now says the `forget_election` edit clears the widow's election recorded for a death, and that only the web page sends it.
- Why: D23 item 9. The edit kind appears in the web code but nowhere in the format docs.
- Checked: built by Codex from a brief, reviewed here, against its use in web/src.

### Two known limits from review round 3, kept by decision

- What: `what-if --both-orders` refuses a pair when one of its members also died with someone outside any inheritance link, and the refusal names that person, rather than ordering that other death as well. FACTS compares the record files it read before and after `model-test --check`, so it could publish a number the check never saw only if a file changed twice while the check ran.
- Why: review round 3 (Astra) found both. Refusing beats silently ordering an unrelated death, and the second needs a writer racing the check twice. Both are written into docs/CHANGES-AFTER-SEAL.md, whose round-3 row now names its commit, 65f5cff.
- Checked: docs only. The CHANGES test passes with the row resolved.

### Give each Relate issue's state and its fixing PR

- What: docs/relate-notes.md's issue table gains a Status column, and the README's sentence about the seven issues now names the five that are merged upstream with the PR that fixed each (#1131 by PR #1147, #1132 by PR #1149, #1194 by PR #1225, #1195 by PR #1231, #1196 by PR #1224) and the two still open (#1133, #1134). Both say none of the fixes is in a Relate release yet. tests/test_relate_notes.py reads each issue's state from both files and requires them to agree with the states read on 2026-12-03, and a drift test plants a wrong PR number.
- Why: the notes listed only two fixes, the README listed none, and three more were merged upstream this morning. The latest Relate release is v1.5.0, so the pages say "merged upstream", not "in the next release".
- Checked: GitHub's API on 2026-12-03: all five PRs merged by the upstream maintainer, each issue closed two seconds after its PR, #1133 and #1134 open, and every fix's merge commit after both v1.5.0 and 567c793 (the commit the Android library is built from). The new tests pass, and they fail on main's README and notes, which give no states.

### A real agent session over Relate's MCP server

- What: docs/mcp-session-real.md, one unedited session in which Claude Code, run headless with every built-in tool off, answers "Who owns the Reed premises on 1920-12-31 and why? Use only the tools." through the `every-heir` server that `scripts/mcp_config.py` prints (Relate's own `relate serve --mcp`). It calls `get_schema` once and `read_cypher` three times, then gives the eight owners with the statute behind each step. The page carries the date, the CLI version, the model, the prompt, the config, the command, the final answer and the raw stream, with only local home paths shown as `~`, Claude Code's local memory folder among them. tests/test_mcp_session_real.py checks the header (the model, `apiKeySource` none, only the two Relate tools), the tools the page names, that the answer shown is the stream's own final message, that every share in it is the store's holdings on 1920-12-31 and agrees with FACTS, and that no home path is left.
- Why: docs/mcp-session.md is a scripted client with no model. This page shows a model using Relate's MCP server on its own.
- Checked: the first and only run, on my Claude plan with no API key. The new tests pass. They fail on a copy with J. C. Reed's share changed to 3/8, and on a copy with a home path put back.

### Name the hackathon under the README pitch

- What: one line under the pitch, "Built for the Relate by Neo4j Hackathon (Devpost), December 2026."
- Why: the README never named the hackathon it was built for.
- Checked: the README tests pass.

### Say in the README limits which date a fact carries

- What: a Limits bullet. A fact carries the date something was true (a birth or death range, or a day someone was alive), not the date a court, a record or a relative reported it, so the engine answers who held a share on a date, not what anyone knew on that date.
- Why: a reader could take the date you ask about for the date a record learned something. The store has no second date to answer that.
- Checked: data/export/schema.json gives people exactly five date fields, `born_from`, `born_to`, `died_from`, `died_to` and `alive_on`, and nothing records when a fact was reported. The README tests pass.

### Let the source fetcher keep search snippets as a source, and fetch only named sources

- What: scripts/fetch_sources.py understands a `snippets` store. That's search-result text saved once, with each snippet's query, feed URL, fetch time and the SHA-256 of the saved feed. It's never downloaded again. The committed file is the source and must keep the SHA-256 the manifest pins. `--only <id> ...` fetches just the named sources, and an unknown id stops it.
- Why: the 1982 Official Code wording is readable only through Google Books search snippets of two printings. The feed now answers 429, and its pages can't be fetched as one document. Adding the new 1981 and 1985 session-law sources shouldn't re-download all 26 others.
- Checked: two new tests in tests/test_fetch_sources.py failed first. A snippet source passes without any fetch and fails once its file changes. `--only` keeps manifest order and refuses an unknown id.

### Check quotes against saved search snippets, one stretch at a time, and give each source a reading rule

- What: `quotes.py` reads a snippet source file, its saved search snippets split at every "..." where Google Books skips text. A quote must sit inside one stretch of one snippet, so nothing can be stitched across a gap. A manifest source can name a reading rule. The one rule, `google-ocr-spacing`, closes up the spaces Google's OCR prints around punctuation ("( 2 ) If ," reads "(2) If,", "one - fifth" reads "one-fifth"). It changes only spaces, so the reading text equals the quoted text with whitespace removed. `rules.py` passes each quote's source rule to `reading_text`. This moves the engine digest, so the exports, vectors, court-check results and FACTS are rebuilt, with a CHANGES-AFTER-SEAL row.
- Why: the 1982 Official Code's 53-4-2 and 53-4-3 are readable only through search snippets of two printings. The quote checker has to refuse a quote that joins two snippets, and the app shouldn't show OCR spacing as the law's words.
- Checked: five new tests in tests/test_quotes.py failed first: a quote inside one stretch passes, one across a "..." gap or across two snippets fails, the source carries its rule, the rule changes only spaces, an unknown rule is refused, and a quote's reading text follows its source's rule. No committed source names a rule yet, so every quote, share, refusal and court figure came out the same. The rebuilt files differ only in the engine digest and FACTS' build commit.

### Fail CI when a phone vector file is stale against the engine

- What: tests/test_phone_digests.py scans every JSON file under ios/ and android/ for `engine_sha256` and `rules_sha256` and fails on any that the engine and rules no longer have. It also runs `make_core_vectors.py --check` and `make_edit_vectors.py --check`, so a change in content fails too, not only a change of digest. ios/EveryHeirCore/Tests/Vectors/core-vectors.json and edit-vectors.json are regenerated for the engine from the snippet-quote change.
- Why: the phones' tests replay these files, and CI doesn't run the phone tests. After the engine digest moved, both still recorded the old one and nothing went red.
- Checked: the scan failed first, naming both files with their old digest 01941973707a. Regenerating them changed one line each, the digest. Both generator checks pass, and a copy with a zeroed digest makes each one exit 1. The scan must find both files, so it can't pass by finding none.

### Commit the 1982 Official Code's search snippets from two printings as sources

- What: sources/ga-1982-ocga/OBhKAQAAIAAJ.json (the 1982 Official Code of Georgia Annotated, 42 snippets) and mM9JAQAAIAAJ.json (Harrison's 1982 Code of Georgia Annotated, "Code of 1981", 24 snippets). Each holds every saved snippet with its query, feed URL, fetch time and the SHA-256 of the feed answer, plus how it was read and the label "1982 Official Code, read from search snippets of two printings. No page image." Each is its own manifest source, store `snippets`, reading rule `google-ocr-spacing`. The feed answers themselves aren't committed.
- Why: the 1982 wording of 53-4-2 and 53-4-3 survives only in these snippets. Google serves no page of either volume, and the 1981 Code Revision Act doesn't print Title 53.
- Checked: a one-off script rebuilt every snippet from the saved feed XML (parsed, entities decoded, whitespace collapsed). All 66 equal the earlier extraction, and all 66 feed answers match their recorded SHA-256. `fetch_sources.py --check --only` passes for both without a fetch. tests/test_snippet_sources.py failed first with the files stashed. It checks the two files, the label, every snippet's provenance fields, and that the reading rule changes only spaces beyond the line-break join every source already gets. A quote across A's known gap ("representatives [of] deceased") is refused.

### Read the 1982 and 1985 eras of O.C.G.A. 53-4-2

- What: two rule eras replace `ga-1982-unread`. `ga-1982-ocga-53-4-2` covers deaths from 1982-11-01 to 1985-07-01 and quotes the 1982 Official Code from Google Books search snippets of two printings, each quote inside one stretch of both. `ga-1985-ocga-53-4-2` covers 1985-07-01 to 1998-01-01 and quotes Act No. 685 of 1985 from the Digital Library of Georgia. Neither is person-checked yet, so release mode refuses them with `not_person_checked` and development mode settles under them, marked. The husband-with-children quote ends where both printings agree. rules/current.json records the new hash d2e80b88 and why. rules/frozen.json keeps the held-out seal's hash, and every reader-facing sentence about a freeze now names which file it means, with a test. sources/pages.json links each new quote: a session law to its record page, a snippet quote to its volume. The random vectors give an unchecked era weight 1 instead of 2, so 500 vectors still settle at least 300.
- Why: gigger-v-white's death falls in 1989. The court check refused it as unverified because the 1982 wording hadn't been read.
- Checked: gigger-v-white's development prediction was written and committed alone (f4ea245) before any results file compared it. A test checks that the committed results still give that prediction and that the results at f4ea245 didn't settle it. The held-out seal recomputes exactly as at the reveal. Today's engine differs from the reveal only in gigger-v-white's refusal code, which the sealed test lists. eval/scoring.json stays as registered. Today's case list differs from it only in gigger-v-white's left-out reason, a test pins that, and a new keyed run fails closed until it is registered again.

### Record the person checks of the 1982 and 1985 eras

- What: both eras of O.C.G.A. 53-4-2 carry a delegated person check over all ten of their quotes, recorded with scripts/record_person_check.py with the checker's and the delegating person's words as given. Release mode now settles deaths from 1982-11-01 to 1997-12-31. The 1982 era's note says 53-4-3 goes on past its quoted clause, and that the engine refuses every husband in that era. A test checks that no committed share in that era cites `surviving-husband`. rules/current.json records the new hash def3d9c1. gigger-v-white's 1989 death now settles in release under ga-1985-ocga-53-4-2, and its four held-out figures (narrative, none decided by the court) match.
- Why: the person check came back with all 20 quotes exact and every reading supported. It also flagged that the surviving-husband quote is only the first clause of 53-4-3.
- Checked: the seal recomputes exactly as at the reveal. test_sealed lists gigger-v-white as the one family that settles since then: its court figures stay and its verdicts go from refused to matched. The committed prediction differs from today's development result only in the person-checked mark, which a test asserts went from false to true. New edge cases worked from the statute, not from engine output, settle at both era starts, on the last day before 1998, and past each floor: six children in 1983 give the widow 1/5, five in 1990 give her 1/4. Four child lines in 1990 still refuse `shares_count_unsettled`. The README's "not blind" line comes from a fresh release run.

### Merge main into the eras, and name which rules hash each freeze sentence means

- What: the eras branch takes in main through 5757441, including PR #21's read fixes. Every generated file is rebuilt and a CHANGES row records the combined engine. The commands page says scripts/freeze_rules.py writes `rules/current.json` and leaves the held-out seal's hash in `rules/frozen.json` alone, and that check-opinions exits 2 when the rules hash in `rules/current.json` doesn't match. `check-opinions` now prints "seen before the held-out freeze (rules/frozen.json)" in place of "seen before the rules froze".
- Why: main's commands page still said freeze_rules writes `rules/frozen.json`, and the freeze-wording test caught it along with the CLI's own line.
- Checked: the freeze-wording test passes over every doc main added. The commands page regenerates and passes its check.

### Carry 53-2-1 forward to the end of 2026, checked against what changed since

- What: a new era, `ga-ocga-53-2-1-2022`, covers deaths from 2022-07-01 to 2027-01-01 with the 1998 era's values, quoted from Code release 86 (2022.11), the last public release. Its text of 53-1-1, 53-2-1 and 53-10-2 is release 85's byte for byte. A current-text test checks the rest:
  - the Legislative Counsel's tables of Code sections amended at the 2024, 2025 and 2026 sessions list hundreds of sections, but never 53-2-1;
  - the Senate Research Office's 2023 report names no act changing it, and the manifest says plainly it isn't the Legislative Counsel's table, which couldn't be found;
  - HB 327 (2025), as signed, rewrites 53-2-2 to 53-2-5 and adds 53-2-9, and never revises 53-2-1.

  The era's new `coverage` evidence quotes the signed act on each point: its first chapter 2 revision is 53-2-2, it says 53-2-1(b)(1) still applies, and a child born out of wedlock still inherits from the father only with proof. The new era waits for a person check before release mode uses it. A death on or after 2027-01-01 is refused with `no_era`, and the commands page and the what-if tests read that date from the rules file. scripts/fetch_sources.py gains a `pdf-text` store: the repo keeps a PDF's text layer, and the manifest pins both the PDF's SHA-256 at its origin and the text's. The leak guard lets the General Assembly's summaries keep the Legislative Counsel's public phone numbers, and its self-test proves nothing else is exempt.
- Why: the families this is for have deaths in 2025 and 2026, and every death after June 2022 was refused.
- Checked: the era tests failed first on the old rules and manifest. A 2026 death with three children settles 1/3 and 2/9 each in development mode. Release mode refuses it with `not_person_checked` until the person check, and refuses 2027-01-01 with `no_era`. A coverage phrase its quote doesn't state unverifies the era. `fetch_sources.py --check` passes on all six new sources.

### Record the person check of the 2022 to 2026 era

- What: `ga-ocga-53-2-1-2022` carries a delegated person check over all ten of its quotes, recorded with scripts/record_person_check.py with the checker's and the delegating person's words as given. Release mode now settles deaths from 2022-07-01 to 2027-01-01. rules/current.json records the new hash 288d9593.
- Why: the check passed. It found every quote exact, and release 86's text equal to release 85's. It also found the official 2025 Code supplement prints 53-2-1 with annotations only, which closes the 2023 gap the Senate Research Office synopsis left. Pinning that supplement as a source is left for a later commit.
- Checked: new edge cases worked from the statute settle the era's first day (spouse and one child, 1/2 each) and its last (spouse and three children, 1/3 and 2/9 each). 2027-01-01 is still refused with `no_era`. No era is left waiting for a person check.

### Pin the web store evidence to the eras' store, and check it in the Python suite

- What: web/src/evidence/store.json carries the committed store's SHA-256 again. A new Python test checks it against data/every-heir.rl, data/MANIFEST.sha256 and what web/scripts/store-evidence.py prints.
- Why: CI's web job refused to build ("The source store evidence does not match the pinned store") after the eras changed the store. CI's Python job never builds the web app, so nothing local caught it.
- Checked: the new test failed with the old evidence file and passes with the new one.

### Pin the official 2025 Code supplement as a source for the 2022 era

- What: the 2025 Supplement to the Official Code of Georgia Annotated, Volume 40 (Titles 52 and 53), is a `pdf-text` source under sources/legis/. A test shows it prints 53-2-1 with court annotations only and no statute text, so the text didn't change from the 2021 edition through the 2025 session. Positive controls: the sections HB 327 rewrote print their new text and history in the same book. The era's end-date reason names it.
- Why: the person check used this supplement, and it closes the 2023 gap better than the Senate Research Office synopsis.
- Checked: the download matches the person check's copy (445,331 bytes, SHA-256 d9d2be0e...). The test fails when statute text is planted under 53-2-1. The leak guard's exemption folder takes this file because it prints the Code publisher's phone number.

### A PDF source re-extracts its text when the PDF changes

- What: `scripts/fetch_sources.py` writes a PDF source's text again whenever a refresh finds the origin PDF changed, and records the new text's SHA-256 with the new PDF's. `--check` still only reports the change.
- Why: review round 1 on the eras (Astra) found a refresh recorded the new PDF hash but kept the old text, so the next check passed stale statute text.
- Checked: the new test failed first. The text stayed "FIRST STATUTE" after the PDF read "AMENDED STATUTE".

### The browser's quotes from a PDF source carry the text file's hash

- What: the web rule book gives a quote from a `pdf-text` source the SHA-256 of the text file it names (`text_sha256`), as Python does, not the PDF's own hash. A vitest test checks the five HB 327 quotes.
- Why: review round 1 on the eras (Astra) found the browser attached the PDF's hash, so a reader hashing the named file couldn't verify the browser's quote.
- Checked: Node can't run on this machine, so CI's web job runs the new test and the type check.

### The leak guard exempts only the listed General Assembly documents

- What: the phone and email rules skip only the files that sources/manifest.json lists as PDF text sources under sources/legis/, not every text file there. The guard's self-test plants an unlisted sources/legis/contacts.txt and still catches it. The 2023 summary prints the Legislative Counsel office's public email, so that rule shares the exemption.
- Why: review round 1 on the eras (Astra) found any `.txt` dropped in sources/legis/ escaped the phone rule.
- Checked: the guard passes on the repo, and its self-test rejects all eleven planted violations.

### The prediction and seal tests check the values, not only the shape

- What: the gigger-v-white prediction test requires today's prediction file to equal, byte for byte, the file committed at f4ea245. The seal test requires each gigger-v-white figure that now matches to carry a graph share equal to the court's.
- Why: review round 1 on the eras (Astra) found a rewritten prediction or a wrong graph share beside "matched" would both have passed.
- Checked: an edit to the prediction file makes the test fail. Every matched figure in the release results has a graph share equal to the court's.

### The 2022 era checks every row of the Legislative Counsel's tables, 2023 included

- What: the current-text test reads every row of the Legislative Counsel's tables of Code sections amended at the 2023, 2024, 2025 and 2026 sessions. That covers single sections, lists joined by "and" or commas, ranges with "through", and rows that wrap a line. It checks numerically that no row or range covers 53-2-1, and fails if any row is left unread. The official 2023 table replaces the Senate Research Office synopsis as the 2023 source. The 2022 era's reasons name the four tables. The 1998 era's end-date reason says deaths from 2022-07-01 settle under the 2022 era. The 1982 note says adoption isn't modeled: a child link counts as a birth child, and the settlement says so as an assumption.
- Why: review round 1 on the eras (Astra) found the tests counted section numbers anywhere in each document, so they passed with the tables cut out, and the 2023 check rested on a synopsis that named no sections. It also found the two notes described refusals the engine doesn't issue.
- Checked: cutting each 2024 to 2026 summary before its table now leaves zero rows and fails. The positive controls are 53-2-3 and 53-2-9 in 2025, 53-2-27 in 2026 and 53-5-61 in 2023. Every era still verifies and stays person-checked, because only their notes changed. rules/current.json records fe40a5c6.

### Say why a keyed model test run stops today, and where to re-run it from

- What: the README's model test section says a keyed run stops before any model call until the case list is registered again, because the 1982 and 1985 eras changed gigger-v-white's left-out reason. It names the registration commit, `d897c19`, to re-run the registered test from. A test checks that commit against `records.registered_commit`.
- Why: review round 1 on the eras (Astra) found the README's command now exits 2 with no model call.
- Checked: the new test passes and reads the commit from the code.

### Bind the 2022 era's person check to the reports its dates rest on

- What: an era can list `coverage_sources`, the manifest sources its dates rest on. `rules.py` then requires coverage evidence quoting them, and `rule_digest` includes each one's pinned SHA-256. `ga-ocga-53-2-1-2022` lists the four Legislative Counsel tables, the 2025 Code supplement and HB 327. Its person check is re-recorded for the new digest with the same checker, words, method, quotes and date. Only `rule_sha256` differs. A CHANGES row records the engine change.
- Why: review round 1 on the eras (Astra) found the era verified with its coverage evidence removed, and that re-pinning a report it rests on left the person check standing.
- Checked: four tests failed first. Removing the coverage evidence, naming an unknown source, or re-pinning a report now unverifies the era or changes its digest. The era is verified and person-checked again.

### Name renunciation and the exact floor count as limits

- What: the README's limits say the engine assumes no heir renounced their share, though Georgia lets an heir renounce within nine months in most cases (O.C.G.A. 53-1-20, and Act 685 for a spouse from 1985 to 1997). They also say that at the exact count where a spouse's floor might apply (five child lines from 1982 to 1985, four from 1985 to 1997), the engine refuses with `shares_count_unsettled`. Tolbert v. Murrell (1984) and the General Assembly's summary of the 1985 act are named as leads to settle it. The 1985 era's note says the same about renunciation. A test checks both lines and the note.
- Why: review round 1 on the eras (Astra) found the engine settles a spouse's share with no word about renunciation, which Act 685 itself names. The floor refusal stays by decision, because resolving it would void two person checks for a rare case.
- Checked: the limits test passes, and both eras stay verified and person-checked, because only the 1985 note changed. 53-1-20's nine months is read from Code release 86.

### Check the 2022 era's coverage reports at load, and read their tables strictly

- What: `rules.py` checks each file of an era's `coverage_sources` against its manifest pin when the rules load. A missing or edited report unverifies the era, so release mode refuses it. The table test now:
  - joins a section number broken by a space ("48 -7-40.25");
  - reads section numbers with a trailing letter;
  - fails on any word in a row it doesn't read;
  - reads "Code Title N, Chapter M" rows and asserts none covers Title 53 or its Chapter 2.

  The supplement test requires 53-2-1's full heading to lead straight into JUDICIAL DECISIONS. The HB 327 effective-date test reads only the "Act 310; HB 327" entry. A CHANGES row records the engine change.
- Why: review round 2 on the eras (Astra) found:
  - release settled a 2026 death with a coverage report's file missing;
  - the parser dropped a spaced range endpoint and ignored chapter rows;
  - statute text planted under 53-2-1 passed the supplement test;
  - the date test could pass on another act's date.
- Checked: a missing or edited 2026 summary unverifies the era. Planted statute text fails the supplement test. A spaced "53 -2-1 through 53-2-5" covers 53-2-1, and "Code Title 53, Chapter 2" is caught. 48-7-40.27 now reads as covered in 2024.

### A first PDF pin always extracts fresh text

- What: `scripts/fetch_sources.py` writes a PDF source's text whenever no origin hash was pinned before, even over an existing text file.
- Why: review round 2 on the eras (Astra) found an existing extract with no origin pin was kept, so stale text passed the next check.
- Checked: the new test failed first. The text stayed "FIRST STATUTE" under a PDF reading "AMENDED STATUTE".

### The leak guard's index check reads the staged manifest

- What: the guard takes the contact-detail exemption for staged files from the staged manifest, and for files on disk from the working one. Its self-test stages a file with a phone number that only the unstaged manifest lists, and catches it in the index.
- Why: review round 2 on the eras (Astra) found an unstaged manifest edit could exempt staged bytes.
- Checked: the self-test rejects all twelve planted violations, and the guard passes on the repo.

### Three small corrections from review round 2

- What: the README says the keyed run of the registered cases stops before any model call, while a `--smoke` run still calls the model. The web store evidence test finds its checkout from its own path. The prediction pin compares raw bytes.
- Why: review round 2 on the eras (Astra) found the README sentence overbroad, the evidence test could check a sibling checkout through a shared virtual environment, and a CRLF rewrite of the prediction passed.
- Checked: the three tests pass.

### Bind each PDF source's own hash, and re-record the 2022 check with corrected words

- What: a PDF source's origin hash, the signed PDF's own SHA-256, is now part of the rule digest beside its text's, for quotes and coverage sources alike. Only `ga-ocga-53-2-1-2022` uses PDF sources, so only its digest moves. Its person check is re-recorded with the orchestrator's corrected words and method. The checker, delegation words, quotes and date are unchanged.
  - HB 327 names 53-2-1 twice, in the revised 53-2-3(3) and in 53-2-27(b). Neither amends it. The earlier record said once.
  - The method names each quote by id, not by number.
  - The record says the 2023 coverage rests on the supplement, not on the Legislative Counsel table the era now cites.
- Why: review round 2 on the eras (Astra) found that changing only the signed PDF's pinned hash left the check standing, though the check rests on it. It also found the earlier record's statements didn't match the sources.
- Checked: re-pinning either PDF source's origin hash now changes the era's digest, and the 1998 era's digest doesn't move. The recorded words and method equal the orchestrator's text byte for byte.

### Fail closed on a PDF source's pins, and read the tables row by row in full

- What: a PDF source always contributes its origin hash to the rule digest, even blank, and a quote or coverage source whose PDF has no pinned origin unverifies the era. So does a coverage file that's missing, unreadable or off its pin. Each is a named problem, never a crash that stops unrelated queries.
- The table test now:
  - reads "Code section" in any case;
  - joins a row's continuation lines until its bill reference;
  - reads former section numbers after the semicolon ("amended/formerly 43-14-8.1 through 43-14-8.4");
  - keeps letter suffixes, so 53-2-1A isn't read as 53-2-1;
  - stops HB 327's entry at the index heading.

  The era tests read this checkout, not the installed package's. A CHANGES row records the engine change.
- Why: review round 3 on the eras (Astra) found that blanking the six origin hashes rebuilt the old text-only digest, which matched an older check. It also found an unreadable 2026 report crashed a 1920 holdings query, and the parser missed a lowercase row, former numbers and suffixes.
- Checked: a blank origin hash changes the digest from the text-only one and unverifies the era. An unreadable report is a problem, not a crash. Positive controls: 35-8-8 and 43-14-8.3 in 2025. Every person-checked era keeps its digest.

### The fetcher's check refuses an unpinned PDF, and an extraction records its tool

- What: `fetch_sources.py --check` reports a PDF source with no origin hash pinned yet, instead of calling its text ok. An extraction records the pdftotext version beside the new hashes.
- Why: review round 3 on the eras (Astra) found `--check` passed stale text before the first pin, and a refresh left `extracted_with` unset.
- Checked: both new tests failed first. `pdf_tool()` prints "pdftotext 26.04.0 -layout", as the manifest records.

### The leak guard rechecks a file whose exemption the staged manifest drops

- What: when the staged manifest drops a file's contact-detail exemption, the guard checks that file in the index even if the file itself didn't change. The self-test plants that case.
- Why: review round 3 on the eras (Astra) found such a file went unchecked.
- Checked: the self-test rejects all thirteen planted violations.

### Read this checkout in the prediction test and the store evidence script; fix the smoke line

- What: the prediction test and web/scripts/store-evidence.py find their checkout from their own path. The README says a `--smoke` run can still call the model, up to its dollar cap.
- Why: review round 3 on the eras (Astra) found both could read a sibling checkout through a shared virtual environment, and a smoke run at a tiny cap makes no call.
- Checked: the prediction, evidence and guard tests pass.

### Bind PDF pins whatever the store, and fail closed on a bad pin or an unreadable quote

- What: a coverage source always hashes into the rule digest as the pair (text hash, PDF origin hash), whatever its store. An era that quotes a PDF source must name it in coverage_sources. Each of these is a named problem that unverifies the era instead of stopping the whole rule book from loading:
  - a pin that's missing, null or not 64 hex digits;
  - a quoted file that can't be read.

  The table parser reads two ranges on one row ("14-3-704 through 14-3-707 (formerly 14-3-705 through14-3-708)"). The 2026 settlement test passes this checkout's rule book. CHANGES-AFTER-SEAL gets a row and one sentence on the risk that remains.
- Why: review round 4 on the eras (Astra) found:
  - rewriting the six PDF sources as whole files pinned at their text hashes, with the check from 8fc21c9 pasted back, rebuilt that check's digest, and release settled a 2026 death;
  - an unreadable HB 327 text or a null text pin crashed a 1920 query;
  - "pending" passed as an origin pin;
  - the parser dropped the sections inside two ranges on one row;
  - the settlement test could read a sibling checkout's rules.
- Checked:
  - every new test failed first: the exploit restored the old check, PermissionError, TypeError, "pending" verified, two ranges read as four sections, and the helper without the local book;
  - all six coverage sources were already PDFs hashed as pairs, so no era's digest moved and every person check stands as recorded;
  - 14-3-706 in 2023 is a positive control.

### The leak guard rechecks files the last commit exempted

- What: the guard rechecks in the index every file that HEAD's manifest or the working manifest exempted and the staged manifest doesn't. The self-test plants a report whose exemption both manifests dropped, with only its working copy cleaned.
- Why: review round 4 on the eras (Astra) found that report went unchecked, because the guard compared only the two current manifests.
- Checked: the self-test missed the new case before the fix. It now rejects all fourteen planted violations.

### The fetcher tests need no pdftotext binary

- What: the two fetcher tests that stub PDF extraction also stub the extractor's version lookup.
- Why: CI on 12d2585 failed both with "No such file or directory: 'pdftotext'". Review round 4 (Astra) found the same.
- Checked: with PATH limited to /usr/bin:/bin, both failed before the stub and pass after it.

### Say Apple approved iPhone build 6, and tie the APK release to the repository going public

- What: README's phone section now says "Apple approved iPhone build 6 (1.0) on December 3, 2026. The App Store link goes here when the app is live." and "Its signed APK goes on the repo's v1.0.0 release, with its SHA-256 sidecar, when the repository goes public." docs/mobile.md records the approval (App Store Connect read version 1.0 as PENDING_DEVELOPER_RELEASE, manual release) and adds build 8 (1.1) to the build table. claims.yml replaces the three build 6 rows with one approval row, points the two APK rows at the new sentence and adds a sidecar row bound to release-android.sh's sha256-sidecars check. tests/test_claims_ledger.py follows: the untested list names the approval row, and the App Store link line is the one phone sentence besides the full-record line that is not a claim.
- Why: build 6 was approved on December 3 and is no longer in review, and the APK release date now depends on when the repository goes public. Both new lines stay true whichever way version 1.0 is released.
- Checked: App Store Connect's API on 2026-12-03 read version 1.0 as PENDING_DEVELOPER_RELEASE with releaseType MANUAL. `gh release view v1.0.0` finds no release yet. claims_grep, the claims ledger tests and the README tests pass.

### The agent guide runs the unclear-date check before holdings, and the README says the raw line skips it

- What:
  - The AGENTS.md Holdings section now runs `cypher/holdings_unclear.cypher` first, with the same parameters, and reports `as_of_unclear` if it returns a row. It does the same for `read_cypher` over MCP.
  - The README says the raw `relate` line and `read_cypher` with that one query skip the check, and points to `everyheir holdings` for the checked answer.
- Why: the cross-lane audit found the guide sent an agent straight to holdings.cypher. On 1899-06-01 that query prints an owner row for Reed, while `everyheir holdings` refuses because J. J. Reed's death range includes the date.
- Checked: both new tests failed first. The relate CLI printed a row for 1899-06-01, holdings_unclear returned J. J. Reed, and `everyheir holdings` exited 1.

### The CLI says Georgia only, and a held-out case reads "predicted before the court's answers were added"

- What:
  - `everyheir holdings` and `everyheir check-opinions` open with "Georgia only. Not legal advice.", and holdings closes with it.
  - A held-out family's header in check-opinions now reads "held-out set, predicted before the court's answers were added" instead of "not seen before".
  - The sealed result line is unchanged byte for byte. The commands page is regenerated.
- Why: the cross-lane audit found:
  - the CLI never said Georgia only, as the README, the web app and the phones do;
  - "not seen before" sat right above the rerun's "not blind" lines and read as a contradiction.
- Checked: the banner, header and holdings tests failed first. The pinned Reed transcript test still proves every other line is as it was at 5d4a77c.

### The refusal list has rows for the entry server's bad_arguments and tool_error

- What: docs/refusals.json and docs/refusals.md list `bad_arguments` (the tool's arguments don't match its schema) and `tool_error` (the tool stopped on an error it didn't expect), both raised when a model calls a tool. The every-code-has-a-row test now scans the entry server's `_refusal` calls too.
- Why: the cross-lane audit found `everyheir mcp` returned both codes with no row in the list.
- Checked: the scan test failed first with both codes missing. A new test drives the server with bad arguments and with a tool that raises, and matches each fix to its row.

### The court cases table names a held-out case whose deaths settle differently today

- What: the closing line under the README's court cases table says today's engine gives every held-out case the same result on the figures a court decided. It then names each case whose deaths settle differently today, computed from the sealed record and today's replay. Today that's Gigger v. White: refused as `unverified_era` at the seal, settled under `ga-1985-ocga-53-4-2` today, and it has no figure a court decided.
- Why: the cross-lane audit found that "the same result" compared only verdicts, so it hid Gigger's change.
- Checked: the new test failed first. `write_court_families.py --check` passes.

### holdings keys each statute line by its era

- What: `everyheir holdings` lists each statute line the shares rest on once per (era, quote id), shown as `quote-id (era):`. It used to key by quote id alone.
- Why: the cross-lane audit found five quote ids reused across eras with different sources. A family that crosses eras printed only the first era's text and link. children-first-degree, for one, is Code of 1861 text in 1950 and the 1982 O.C.G.A. in 1990.
- Checked: the new test builds a 1950 and 1990 family that settles under ga-1863-widow-elects and ga-1985-ocga-53-4-2, and failed first. The pinned Reed transcript test maps the lines back to their 5d4a77c form and still matches. The commands page is regenerated.

### The README says the MCP entry tools don't ask the eligibility question

- What: the README's MCP section says the entry tools take each child link as the facts state it and don't ask the eligibility question, which the web app and the phone apps ask. The adoption limit now says the question comes "in the web app or a phone app".
- Why: the cross-lane audit found the README said every family you enter yourself answers the question, but `add_child_link` takes only the two ids.
- Checked: the new test failed first. It also checks that add_child_link's schema holds only child and parent.

### The README names the 1982 floor citation as a limit

- What: a README limit line says that when the 1982 to 1985 widow's floor of one-fifth applies, the share cites the child's-part sentence, not the one-fifth clause.
- Why: from the eras' review. The 1985 era's quote already holds its one-fourth clause, but the 1982 era's child's-part quote stops before the one-fifth clause. Changing the citation needs all four engines and their parity vectors at once, so it waits until after build 8.
- Checked: the new test settles six child lines in 1983 to a widow's 1/5 citing spouse-and-descendants without "fifth". It failed first on the missing line, and it fails again once the citation is fixed, so the line comes out with the fix.

### The README shows what-if --dies-tomorrow

- What: a new README section, "If an owner died tomorrow", shows `everyheir what-if --dies-tomorrow` on J. C. Reed with its real output from 2026-12-03. The death goes in inside a transaction that's always rolled back, and the graph counts show it: 67 relationships before, 79 during, 67 after. The record names no heir for him, so it refuses with `no_heirs_in_scope`. A death on or after 2027-01-01, where the newest rule era ends, is refused with `no_era`.
- Why: the orchestrator lifted the hold on describing this once #25 was merged and green.
- Checked: the new test failed first. It runs the command with the CLI's today() frozen to the run date, compares the block byte for byte, and checks the cutoff against the newest era's end in rules/georgia.json. The commands page already reads its cutoff from the rules.

### The what-if section leads with a real settlement, labelled as a hypothetical

- What: the README section is now "Ask what one death would change". It leads with `what-if --death jj-reed --era ga-1969-widow-takes` on Reed, which asks what J. J. Reed's estate would have been if the 1969 rule had applied. It says plainly that the court applied the 1863 rule, so this isn't what happened. It settles 1/2 each to Rachel Norman Reed and J. C. Reed, and the counts show the rollback (67, 70, 67). The dies-tomorrow refusal on J. C. Reed follows, then the 2027-01-01 cutoff.
- Why: a refusal is a weak first example of the feature. Every example stays on real people from the 1924 opinion, as the project's real-data rule requires.
- Checked: the test runs both commands and compares both blocks byte for byte, the dies-tomorrow one with today() frozen to its run date. It requires the hypothetical label. It failed against the README without the section.

### The agent guide names the earliest record, the retry date and the eligibility question

- What: AGENTS.md now covers three things the raw path doesn't check:
  - the queries don't know the family file's earliest record, and `everyheir holdings` exits 2 and names it for an earlier date;
  - after `as_of_unclear`, a retry may use a date before the death's range starts or on or after its last day;
  - before each `add_child_link` the agent asks the eligibility question, and reports `inheritance_unconfirmed` without a yes.
- Why: review round 1 on #32 (Astra) found:
  - the raw queries return J. J. Reed at 1/1 on 1883-02-28, where the CLI exits 2;
  - the old retry advice ruled out the range's last day, which already answers (1899-12-31);
  - the entry steps linked a child with no question, so a 2010 death settled the whole estate to that child.
- Checked: both new tests failed first. They run the CLI on 1899-12-31 (exit 0) and 1883-02-28 (exit 2).

### The README scopes the apps' eligibility question to a family you enter yourself

- What: the README says the web app and the phone apps ask the eligibility question before each child link of a family you enter yourself.
- Why: review round 1 on #32 (Astra) found that the web's Edit family sheet on a court family adds a child with no question, so "before each child link" overstated it. That gap is the web lane's to fix.
- Checked: the README test failed first.

### The check-opinions header says "predicted" only when the seal holds the case

- What: a family's header says "predicted before the court's answers were added" only for a held-out case the sealed record holds. A held-out case whose answers aren't added yet says so. Any other unseen family says "not seen before the held-out freeze (rules/frozen.json)".
- Why: review round 1 on #32 (Astra) found the header credited a prediction to any family with seen_before_freeze false, a development family included. That flag only records when the builder saw the figures.
- Checked: the new test failed first on a development family. It also covers a held-out case with no sealed entry.

### The court table's closing line compares each decided figure and the replay

- What: the closing line compares each figure a court decided, one by one, with the seal. It then names each case whose replay differs from the sealed prediction, with "the same rule eras, different shares" when only the shares moved. `scripts/write_court_families.py` has `closing_line` for this.
- Why: review round 1 on #32 (Astra) found that comparing verdicts missed a changed figure in a family already refused, and comparing death eras missed a share change under the same era.
- Checked: the new test plants both (a Jones v. Alexander figure, a Roach v. Roach share) and failed first. Today the line still names only Gigger v. White.

### The MCP refusal reasons cover what the server says

- What: `bad_arguments` now says the arguments aren't a JSON object, a field is missing or extra, or a value doesn't fit. `tool_error` says the tool raised an error it didn't expect.
- Why: review round 1 on #32 (Astra) found the old reason left out a value that doesn't fit, and the test compared only the fix.
- Checked: the new test probes all four argument problems, and each gets bad_arguments with the listed fix. It failed first.

### The web court page is regenerated, and a Python test keeps it current

- What: web/src/evidence/court.json is regenerated. Gigger v. White's four figures now show 1/4 matched under today's engine instead of `unverified_era`. A new Python test runs web/scripts/court-evidence.py and compares its output with the committed file.
- Why: review round 1 on #32 (Astra) found the page still showed the result from before #25. Only a browser test compared the file.
- Checked: the new test failed first.

### The mixed-era citation test pins each era's own link

- What: the test now checks that each era's statute line carries that era's own link for children-first-degree, not just that the two links differ.
- Why: review round 1 on #32 (Astra) found the test passed with the two links swapped.
- Checked: with the links swapped in cli.py, the new test fails. The old one passed.

### The agent guide stops when the eligibility answer isn't known

- What: AGENTS.md step 2 now handles each answer to the eligibility question:
  - on a yes, the agent links the child;
  - on a no, it leaves the child out and says the shares leave them out;
  - if the person doesn't know, it reports `inheritance_unconfirmed` and stops, without calling settle_all or read_holdings.
- Why: review round 2 on #32 (Astra) found that the guide withheld an unconfirmed link and then settled anyway. With a parent dying in 2010, the confirmed sibling's share changed from 1/2 to 1/1.
- Checked: the test failed first. It also now requires the question before add_child_link: with the link moved first, it fails.

### The court table's closing line compares refusal reasons and only real outcome changes

- What: the per-figure comparison includes a refused figure's reasons. A case is named under "the replay differs" only when its deaths' eras or its shares differ from the sealed prediction. A flag on the equal-split baseline, or a death's person-checked mark, doesn't count.
- Why: review round 2 on #32 (Astra) found:
  - a figure refused for different reasons read as the same result;
  - a baseline-only change was called "the same rule eras, different shares".
- Checked: the test plants a reasons change (Bell v. Carter) and a baseline-only change (Payton v. Johnson), and failed first. The README line didn't change.

### The MCP refusal test checks the reason the server gives

- What: each bad-arguments probe also checks the start of the server's own reason, for example "The tool needs these fields (parent)".
- Why: review round 2 on #32 (Astra) found the test passed with the server's reason swapped.
- Checked: with the missing-field reason swapped for the extra-field one in mcp_server.py, the test fails.

### The court evidence script reads its own checkout

- What: web/scripts/court-evidence.py finds its data from its own path instead of the installed package's.
- Why: review round 2 on #32 (Astra) found its test could read a sibling checkout through a shared virtual environment.
- Checked: the regenerated court.json is byte for byte the committed one, and its test passes.

### The README has a zero-clone holdings line

- What: under "Ask the store yourself", a relate CLI line loads the store and the holdings query straight from the repo's raw GitHub URLs with `--load` and `curl`, so a reader needs no clone. Its output, all eight owners on 1920-12-31, is in the README.
- Why: a judge with only the relate CLI can check J. C. Reed's 5/8 by two paths without cloning.
- Checked: the new test failed first. It runs the same line with the two raw URLs swapped for this checkout's files, compares the output byte for byte, and checks the store is unchanged. The raw URLs answer only once the repo is public, so they're checked live then.

### The zero-clone line fails when its query can't be fetched

- What: the README line fetches the query into a variable first and runs relate only if that worked (`q="$(curl ...)" && relate ... "$q"`). The test swaps only the two URLs, the query's for a `file://` URI, so curl really runs, and it adds a missing-file case. Every path comes from the test's own file.
- Why: review round 1 on #35 (Astra) found:
  - a failed download ran relate on an empty query, which exited 0 with no rows and read as no owners;
  - the test bypassed curl;
  - through a shared virtual environment, the test could read a sibling checkout's README.
- Checked: the missing-file case failed first (exit 0). It now exits non-zero with no output. The success case still prints the README's eight owners byte for byte.

### The court table's closing line compares the holdings themselves

- What: a case is named as differing from the seal only when its deaths' eras differ, or its holdings after each death or after the last differ, with each owner list compared in any order. The provisional flag and the equal-split baseline don't count.
- Why: review round 3 on #32 (Astra) found that a reordered owner list, or only the provisional flag flipping, read as "the same rule eras, different shares", because the line read the replay's reasons rather than the shares.
- Checked: the new test plants both, with the reasons the replay would give, and failed first. A real share change (Roach v. Roach) is still named. The README line didn't change.

### The court evidence script imports this checkout's engine

- What: web/scripts/court-evidence.py puts its own checkout's `src` first on the import path, so its engine and Cypher come from the code beside it.
- Why: review round 3 on #32 (Astra) found that a virtual environment shared with another checkout loaded that checkout's Cypher and engine digest.
- Checked: a new test runs the script's imports and checks that the engine comes from this checkout's src.

### The agent and MCP refusal tests pin the order and the server's own tool_error reply

- What: the AGENTS test requires the eligibility question's step to come before settle_all's step, and "On a yes, call **add_child_link**." The MCP refusal test makes a valid settle_all call raise and checks the whole reply, reason "The tool raised RuntimeError." included.
- Why: review round 3 on #32 (Astra) found both tests passed with the question moved after settling, with "On a yes, skip", and with a wrong tool_error reason.
- Checked: each of those three plants now fails its test.

### The court closing line compares deaths person by person and holdings without dates

- What: the closing line now:
  - compares each death's outcome by the person who died, with refusal codes as a set;
  - compares the holdings after each death and after the last without their dates.
  A changed tract reads "the same deaths, different holdings", which also covers a refusal that became shares. Eras that move between deaths with the same counts read "the same rule eras, applied to different deaths".
- Why: review round 1 on #36 (Astra) found:
  - a one-day date correction read as a share change;
  - eras swapped between two deaths were hidden by the per-era counts;
  - refusal codes in another order read as a change;
  - a refusal that became a share was called a changed fraction.
- Checked: a new test plants all four and failed first. The Payton plant now changes a real baseline row, and a comparator that counts baseline changes fails it. The README line didn't change.

### The AGENTS test reads where the steps sit, not their numbers

- What: the eligibility test compares the positions of the question, "On a yes, call **add_child_link**." and "Call **settle_all**" in the text.
- Why: review round 1 on #36 (Astra) found the test passed with settle_all moved above the question when the typed step numbers were kept.
- Checked: that plant now fails the test.

### The phones ask the eligibility question on the Add a relative sheet too

- What: on both phones, the court family's Add a relative sheet now asks the same question the own-family form and the web ask before a child link: "Is <child> a birth child able to inherit from <parent>: not adopted out, not born outside the marriage without proof, not the parent's killer?", with Yes, No and Unknown. Only Yes adds the child. No, Unknown or no answer shows the inheritance_unconfirmed stop card with the bundled catalogue's reason and fix, and nothing is saved. Changing the parent or loading the preset clears the answer. The sheet's button reads Cancel until a child is added, then Close. The answers carry VoiceOver and TalkBack labels and their selected state. The README sentence now says the phone apps ask before every child link they add, and claims.yml has one row per phone and path, each bound to its check and test. The iPhone review notes answer Yes in steps 2 and 4, and step 4 ends with Cancel.
- Why: the web asks on every add-child path (PR #37), and the phones' court-family sheet added a child no one had confirmed could inherit.
- Checked: on Android, 95 device tests pass and ci-local passes 21 of 21. On the iPhone, 100 unit tests and the eight three-screens UI tests pass. With each phone's check turned off, its eligibility tests fail (Android 2, iPhone 1). claims_grep, the listing check and its controls pass.

### A floor share cites the clause that sets the floor

- What: when a spouse's floor beats a child's part, the share now cites the era's quote that names the floor fraction, if the era quotes that clause apart from its child's-part sentence.
  - `engine.py` adds `FLOOR_QUOTES` and `floor_quote()`. `cypher/death_context.cypher` gives each era the same `floor_quote`, so the web and both phones read it from the store.
  - Only the 1982 era has one today (`one-fifth`). The 1985 era's one-fourth sits inside its spouse-and-descendants sentence, so that share keeps citing it.
  - The README limit line and its flip test are gone. Mutants engine-04 and engine-05 now target the two lines the floor check split into.
  - CHANGES-AFTER-SEAL gets the new engine digest. Every generated file is rebuilt, and the phone core vectors gain two families: a 1983 widow with six child lines and a 1990 spouse with five.
- Why: a 1983 widow's one-fifth share cited the child's-part sentence, which doesn't say one-fifth. A share should show the line it rests on.
- Checked: on main the 1983 widow's share cited spouse-and-descendants, as the old flip test pinned. New tests check the widow's quote, the 1990 spouse's quote, a child's part above the floor, and that Python and the shared Cypher name the same floor quote for every era. Ruff, mypy and pytest (1412) pass. The mutation catalog was re-recorded: 110 of 110 killed.

### The shared own-family vectors check what each share cites

- What: `own-family-vectors.py` adds two families, a 1983 widow with six child lines and a 1990 spouse with five, and records each settled share's quote id. The web's `own-family-generations.test.ts`, the iPhone's `OwnFamilyGenerationTests.swift` and Android's `OwnFamilyGenerationsTest.kt` compare those quotes, and the two phone tests now enter the marriage step.
- Why: the parity vector checked each share's fraction but not the line it cites, so a client could cite the wrong clause and still pass.
- Checked: the generator's `--check` passes in pytest. The web and phone engines don't read `floor_quote` yet, so their tests are meant to fail on this commit, on the widow's quote. CI's web job is the check here. The phone tests run on the simulator and emulator.

### The web cites the floor clause

- What: `settle.ts` reads each era's `floor_quote` from the shared death context. When the floor beats a child's part, the spouse's share cites it, else `spouse-and-descendants`, as `engine.py` does.
- Why: the web had to cite the same line as the Python engine for the 1983 widow.
- Checked: CI's web job runs `own-family-generations.test.ts` on the shared vectors, which failed on the previous commit.

### The iPhone engine cites the floor clause

- What: `SpouseRule` carries `floorQuote`, `StoreRows.swift` reads it from the shared death context, and `Settle.swift` cites it when the floor beats a child's part, else `spouse-and-descendants`. `CoreVectorTests` reads each era row's `floor_quote`.
- Why: the iPhone had to cite the same line as the Python engine for the 1983 widow.
- Checked: `swift test` in `ios/EveryHeirCore` failed first on the 1983 widow's core vector, then passed (38 tests). The app's `OwnFamilyGenerationTests` and ci-local run on the simulator.

### The Android engine cites the floor clause

- What: `SpouseRule` carries `floorQuote`, the app's `StoreRows.kt` reads it from the shared death context, and `Settle.kt` cites it when the floor beats a child's part, else `spouse-and-descendants`. The core test's `VectorJson.kt` reads each era row's `floor_quote`.
- Why: Android had to cite the same line as the Python engine for the 1983 widow.
- Checked: `./gradlew :core:test` failed first on the 1983 widow's core vector, then passed. The app module needs the local relate-android build, so `OwnFamilyGenerationsTest` and ci-local run on the emulator.

### The 1982 floor tests write out the quote they expect

- What: `assert_shares` in `tests/test_eras_1982_1997.py` takes a floor share's expected quote from a map in the test (`FLOOR_QUOTE_BY_ERA`), not from the engine's own `floor_quote()`.
- Why: review round 1 on #40 (Astra) found the June 1985 boundary case still passed with the one-fifth mapping removed, because the expected answer came from the code under test.
- Checked: with the 1/5 mapping removed from `engine.py`, the 1985-06-30 boundary case now fails. With it restored, the file passes.

### The shared Cypher picks the floor quote by the floor's value

- What: `cypher/death_context.cypher` names an era's `floor_quote` when `floor_num * 4 = floor_den` (one-fourth) or `floor_num * 5 = floor_den` (one-fifth), not only when the floor is written 1/4 or 1/5. CHANGES-AFTER-SEAL resolves the previous row to b60c41b and adds the new engine digest. The generated files are rebuilt.
- Why: review round 1 on #40 (Astra) found that a floor written 2/10 named `one-fifth` in Python, which compares the fraction's value, and nothing in the Cypher. The web and both phones would then cite `spouse-and-descendants`. Today's floors are already in lowest terms, so no share or quote moves.
- Checked: a new test loads the 1982 era with its floor written 2/10 and failed first (Cypher `None`, Python `one-fifth`). It now passes. The rebuilt files changed only the engine digest and the build commit. Ruff, mypy and pytest (1413) pass.

### The iPhone review notes follow the screen in the order a reviewer meets it

- What: the App Store review notes now say the date buttons sit below the owner list ("Scroll below the owner list, then tap "Previous death" and "Next death""). In step 6 the spouse sentence comes before "Answer "Yes", then tap "Work out shares"", because the form closes once shares are worked out. A new sentence says what "No" or "Unknown" does: it stops under "Shares stopped" with `inheritance_unconfirmed` and keeps the facts. The privacy answers say China mainland is off and why.
- Why: the build 9 pre-submission audit (Codex, read-only) found the spouse step placed after the form had already closed, and the review notes left out the No and Unknown answers.
- Checked: `check_listing.py` passes with 88 sentences, each with code evidence, and its controls pass. `review-notes.txt` and `STORE-TEXT.md` are regenerated from `listing.json`.

### The mobile docs list the phones' failed reads as a known limit

- What: `docs/mobile.md` has a "Known limits" section. A failed owner read, own-family read or worksheet shows a message with no retry, and a failed launch has no retry either.
- Why: the audit asked for retries on these paths. They are deferred past build 9, so the docs say what a person sees today.
- Checked: each quoted message was matched against the iPhone and Android source.

### Both phones retry launch cleanup once and say what could not be cleared

- What: at launch, each phone removes the working copy of facts entered last time and any worksheet PDFs. A failed removal is now tried once more. If the file is still there, the land screen shows one plain notice (`cleanup-notice`): "Facts entered last time could not be cleared from this phone.", "A worksheet PDF saved last time could not be cleared from this phone.", or both in one sentence. The court family still opens. On the iPhone, if the old working folder can't hold a new copy, the app opens from a separate folder that the next launch clears.
- Why: the iPhone ignored a failed removal with `try?`, so a person could believe their entered facts were gone while they were still on the phone. On Android a failed removal threw and stopped the launch.
- Checked: iPhone, 7 new cleanup unit tests, the 25 FamilySessionTests and the launch UI test pass. With cleanup made silent again, 5 of the 7 fail. Android, 101 device tests pass, including 6 new LaunchCleanupTest tests. With cleanup made silent again, 4 of the 6 fail. On the lane head, ci-local passes 21 of 21 on Android (101 device tests) and 19 of 19 on the iPhone (107 unit tests, 13 UI tests with 1 skipped).

### iPhone build 9 is cut from main and its phone run is in the review notes

- What: `ios/project.yml` sets the build number to 9 (version stays 1.1). `docs/mobile-test.md` records build 9's source on Stephen's iPhone 17 Pro, and the review notes end with "Tested on an iPhone 17 Pro with iOS 27.2.1.", with that record as evidence.
- Why: build 9 carries the eligibility question on both entry paths, the floor citation fix and the launch cleanup notice, and App Review asks which device the build was tested on.
- Checked: the IPA from `cf6a898` passes check-ipa, scan-binary and the upload pre-checks, and its bundled store, rules, manifest and refusals match the repo byte for byte. On the phone, 12 of 12 UI tests pass in one run. On an erased iPhone SE (3rd generation) Simulator with iOS 26.5, the 8 three-screens UI tests pass. `check_listing.py` passes with 89 sentences.

### The review notes name the own-family form's real choices

- What: step 6 of the App Store review notes now says 'Answering "No" instead, or leaving it on "Choose yes or no", stops under "Shares stopped" with inheritance_unconfirmed'. It said "No" or "Unknown", but the own-family form's picker offers "Choose yes or no", "Yes" and "No". "Unknown" is on the Add a relative sheet only.
- Why: a reviewer following step 6 would look for a choice the form does not have. Found while reviewing build 10's eligibility change.
- Checked: `check_listing.py` passes with 89 sentences. The sentence's evidence now includes the picker's labels in `OwnFamilySheet.swift`.

### Python's replay skips a death that held no share

- What: `court_check.replay` and `export.settle_in_order` skip a listed death of someone who held no share then: not a first holder, and given nothing by an earlier death. The web and phone apps already skip it. A refusal still stops every later death. CHANGES-AFTER-SEAL resolves the previous row to 901b4b4 and adds the new engine digest.
- Why: from the cross-lane audit (M1). A childless relative who died before inheriting was settled, refused with no_heirs_in_scope, and that refusal stopped the holder's death in Python while the apps worked it out.
- Checked: the new `tests/test_replay_holders.py` drives both replays (the entry tools' settle_all and the export's settle_in_order) and failed first, then passed. Rebuilt outputs: every release-mode court share, refusal and figure is unchanged. Rachel Norman Reed's baseline death drops out, since she held nothing under the equal split. 5 of 500 random vectors drop a spouse who was given nothing, and in vector-374 the child c1 now settles. Ruff, mypy and pytest (1416) pass.

### A definite No to child eligibility gets its own card

- What: a new entry-time code, `child_not_eligible`. Its reason is "You answered No, so this child isn't counted in the shares." Its fix is "Remove this child's row to work out the shares without them, or answer Yes if they can inherit from this parent." An unknown or missing answer keeps `inheritance_unconfirmed`, unchanged. `docs/family-format.md` now says a No leaves the child out of the shares and the apps won't save that row, while an unknown answer stops the work. docs/refusals.json and refusals.md are regenerated.
- Why: from the cross-lane audit (H4). AGENTS.md said a No leaves the child out, while the format guide and the apps stopped with inheritance_unconfirmed on anything but yes. Now one meaning holds everywhere, and the apps can show No and Unknown as different cards.
- Checked: two new tests (the row's exact text, and the guide's two outcomes) failed first, then passed. The refusal, AGENTS, README and commands tests pass.

### Exports and the shared vectors carry each settled death's assumptions

- What: each settled death in `data/export/*.json` gains `"assumptions"`, the engine's own lines in its order. It's optional in `schema.json`, so the web types don't break. `web/tests/fixtures/own-family-vectors.json` gives every case an `"assumptions"` map keyed by death, like `"quotes"`, and adds `widows_dower_1950`, a widow who took dower: the child takes 1/1 and the death says "the land is subject to her dower". `fromempty`'s entry replay now passes `spouse_election`, which the dower case needs.
- Why: from the cross-lane audit (H2). The web and phone worksheets printed only child-line assumptions. For Reed, Python prints 19 lines the worksheets never showed, such as "birth date is not recorded; treated as born before". The dower qualification was computed by the phone cores and never printed. With Python's lines in the exports and vectors, the clients are held to one list.
- Checked: two new tests (each export's settled deaths equal the engine's assumptions; the vectors hold them and the dower line) failed first, then passed. Rebuilt exports, export types, MANIFEST and random vectors. The export, export-type, vector and own-family tests pass (87).

### A shared vector for the court-example preset, with each death range kept

- What: `own-family-vectors.json` adds `court_example_reed`, built by the generator from the Reed export the way the preset should build it: J. J. Reed, the tract, his spouse and his child, each death with the range the record gives. A new `"unclear"` key maps a date to the people whose death range makes it unclear, read with the shared `holdings_unclear` Cypher. Rachel Norman Reed died in 1920, day unknown, so 1920-06-01 is unclear. On 1921-01-01, J. C. Reed and Rachel hold 1/2 each, and her estate is unsettled because the preset enters no heirs of hers.
- Why: from the cross-lane audit (H1). All three clients' presets entered Rachel's death as 1920-01-01 exactly, so a mid-1920 date read as settled where Python says it's unclear. The vector holds every client to the range.
- Checked: the new test (the range, the unclear date, the owners after it) failed first, then passed. `own-family-vectors.py --check` is current.

### The page's saved family file keeps a death range: died_to

- What: `docs/family-format.md` gains a section on the page's saved file, `every-heir-family.json`. It lists each field `web/src/ui/family-file.ts` reads, plus a new optional `died_to` on an heir who died: `YYYY-MM-DD`, on or after `day`. Without it the death was on `day`, so older files open the same. A `died_to` before `day` refuses with "Heir N's death range must start with the earlier date." The new `web/tests/fixtures/family-file-roundtrip.py` writes `family-file-roundtrip.json` from the Reed export: the court example saved this way, plus one file the page must refuse, with its message.
- Why: from the cross-lane audit (H1). The saved file keeps one date per heir, so a reopened court example lost Rachel Norman Reed's 1920 range. The Python family files already store `died` as `[from, to]` and need no change. The web lane reads `died_to` in family-file.ts and tests against this fixture.
- Checked: three new tests (the generator's --check, the saved range and the refused message, the format section) failed first, then passed.

### The store writer checks the relate CLI version exactly

- What: `store.relate_cli` compares the first line of `relate --version` with "Relate v1.5.0" whole, not as a prefix.
- Why: from the cross-lane audit (L11). "Relate v1.5.0rc1" or "Relate v1.5.01" passed the store writer while the CI guard refused them.
- Checked: the new test (three near-miss versions refused, 1.5.0 accepted) failed without the fix, then passed. The store and AGENTS tests pass.

### An unclear tract prints no owners for any tract

- What: `everyheir holdings` returns no owner lines when any tract's date is unclear. Before, it had already printed the earlier tracts' owners before the as_of_unclear exit 1.
- Why: from the cross-lane audit (L2). AGENTS.md says exit 1 prints no owners. No committed family has two tracts, so only a user's own family file could hit this.
- Checked: the new test (two tracts, the second unclear) failed first, then passed. The holdings command, AGENTS and commands tests pass.

### Two test files wrapped to the lint limit

- What: a 111-character line in `tests/test_inheritance_assumptions.py` is split, and a trailing blank line in `tests/test_own_family_vectors.py` is dropped.
- Why: CI's lint job failed on 89cc996. I had run pytest on those commits but not ruff over the whole tree.
- Checked: `ruff check` and `ruff format --check` over src, tests and scripts pass.

### The web parity tests compare deaths without the new assumption lines

- What: `parity.test.ts`, `parity-settle.test.ts` and `verify.e2e.ts` compare the page's deaths with the exports and random vectors, leaving out `assumptions`. The settle test checks that each recorded settled death has an `assumptions` list.
- Why: CI's web job failed on 89cc996 because Python now records each settled death's assumption lines and the page doesn't work them out yet. The web lane adds them and then compares them.
- Checked: CI's web job is the check (node isn't available locally).

### The mobile docs' counts are recomputed by a test

- What: `docs/mobile.md` now gives the core vectors as 58 deaths in 52 families (28 settle, 30 refuse, 22 refusal codes) with 219 settled shares (209 with a line, 144 through two links or more), the exports as 11 deaths with 6 settled, and the random corpus as 967 deaths (556 settled, 411 refused). `docs/mobile-test.md` gives the iPhone as 1.1 (9) and the test-function counts as 103, 13, 103 and 27. A new test, `tests/test_mobile_doc_counts.py`, recomputes every one of these numbers from the vectors, exports, test sources and build files.
- Why: the audit found these counts stale (M12, L12). The vectors moved with the floor citation and the replay fix, and new tests changed the function counts, but nothing checked the docs.
- Checked: the test fails 5 of 5 on the old docs and passes on the new ones. ruff, ruff format and mypy pass on it.

### The mobile docs list tied-line numbering and the one tract as known limits

- What: `docs/mobile.md` "Known limits" adds two entries. Tied lines of descent can be numbered differently on the phones and the web: both phones keep their walk order for a tie, the web keeps the Cypher query's order, and the shares and arithmetic are the same. The phones show one tract, the one with the lowest id, and every shipped or entered family has one tract.
- Why: the audit (L7, L8) found both. They are deferred as known limits.
- Checked: the iPhone (`Worksheet.lines`) and Android (`FamilyStore` path walk) both sort by step count and keep walk order for ties, `cypher/owner_paths.cypher` orders by owner, length and node ids, both phones pick the tract with the smallest id, and every family in `data/export` has one tract.

### The court-example preset keeps each heir's death range on both phones

- What: "Try the 1899 court death" now carries each heir's recorded death range into the form. Rachel Norman Reed's row reads "between 1920-01-01 and 1920-12-31" and is entered as that range, where both phones used to collapse it to its first day. Typing a new date makes it a single day again.
- Why: the audit (H1) found the preset readers (`CourtExample.swift`, `CourtExample.kt`) kept only `died_from` and the form writers wrote `[day, day]`, so a date inside her range settled as if she had died on 1920-01-01.
- Checked: new tests on both phones build the preset from the bundled Reed export and match the shared vector `court_example_reed` (her range kept, the owners, and 1920-06-01 unclear for her). With the range dropped again, the iPhone test fails on four assertions. Both phones' apps and test targets compile on this commit.

### A definite No to the inheritance question gets its own stop card on both phones

- What: on both phones' own-family form and the court family's Add a relative sheet, a definite No now stops with `child_not_eligible`: "You answered No, so this child isn't counted in the shares." and its fix, read from `docs/refusals.json`. Unknown or no answer still stops with `inheritance_unconfirmed`. The own-family picker keeps the web's "Choose yes or no", "Yes" and "No". Step 6 of the review notes now says what No and an unanswered question each do.
- Why: the audit (H4) asked that No and Unknown no longer share one card. Its meaning now matches the web's `eligibilityRefusal`.
- Checked: new tests on both phones check the No card on both entry paths and that Unknown and unanswered still give `inheritance_unconfirmed`. Android's catalogue test expects 48 codes. With No mapped back to `inheritance_unconfirmed`, 3 Android tests and 2 iPhone tests fail. Android passes 62 of 62 device tests in the eligibility, preset and catalogue classes. The iPhone passes 47 unit tests and 12 UI tests. `check_listing.py` passes with 90 sentences.

### The phone worksheets print the engine's assumption lines, including dower

- What: each step on both phones' worksheets now lists the engine's assumptions for that death, in engine order, with Python's exact text. That includes the dower line ("<widow> took dower, so she has no share of the fee; the land is subject to her dower"). The court worksheet uses the assumptions in the bundled, SHA-checked Reed export.
- Why: the audit (H2) found the phones printed only the child-line assumption, though both cores already compute dower.
- Checked: new tests on both phones compare every shared own-family vector's `assumptions` (nine cases, including `widows_dower_1950`) and the court export's with the worksheet. With the assumptions emptied, 2 tests fail on each phone.

### The phones give each owner the web's living status

- What: both phones' land lists and worksheets now show the web's status for each owner: "Estate unsettled" with "Confirm the estate record and heirs.", "Living on record", or "Living status unknown" with "Confirm whether the owner is living. If deceased, find the death and estate records." Each follow-up sits under its owner.
- Why: the audit (M6) found the phones showed only the estate case, where the web's `ownerStatus` covers all three.
- Checked: new tests on both phones cover all three cases, and the iPhone UI test reads the widow's and the child's rows. With the living-status words changed, 2 Android screen tests and the iPhone follow-up test fail.

### The Android worksheet PDF prints each step's source

- What: the Android PDF now has a "Source: <citation>, <URL>" line under each step that has one, as the iPhone PDF does.
- Why: the audit (M5) found the Android PDF left out the source URL.
- Checked: a new test reads the PDF text for a step with a source. With the line removed, it fails. Android passes 110 of 110 device tests and the iPhone 127 of 127 unit and UI tests with H2, M6 and M5 together.

### AGENTS.md says what the entry tools return and where they stop

- What: AGENTS.md now says that **read_holdings** gives no statute line or source, and points to the section of docs/law.md for each death's era. A new list, "What the entry tools don't do", names four limits and what to do instead:
  - settle_all's refusals sit inside `deaths`;
  - a death that held no share is left out;
  - after a refusal, read_holdings refuses every date from the first day of that death's range;
  - read_holdings doesn't check the earliest record.

  The holdings line now says the engine treats a date inside a death range as unclear even when another fact shows the share hadn't passed. The exit-code line now says relate prints a JSON error with `code` and `retryable` for a query error in `--mode jsonl`, and plain text for a usage error.
- Why: from the cross-lane audit (H3, M2, M3, M4, M9, L3). The entry tools are fixed for the model test, so their limits are written down, not changed.
- Checked: a new test pins the four limits and checks two against the real tools: a refused death inside an ok reply, and a holder reported before their birth. It failed without the AGENTS change. I ran relate 1.5.0 by hand: a syntax error with `--mode jsonl` printed `{"error":{"code":"validation_error",...,"retryable":false}}`, and an unknown flag printed plain text with exit 2. The AGENTS tests pass.

### The format guide and law page match what the engine does

- What, in `docs/family-format.md`:
  - The simultaneous-death line says the other person takes nothing from the estate, and only a decedent's own descendant's line passes on by representation.
  - A pre-1969 widow needs an election only when a child line survives. With no descendants she takes the whole estate without one.
  - The call table says each entry call checks settled_count, and that the holdings read can give as_of_unclear.
  - The loader paragraph says what the loader checks and what the engine refuses at settle, with the spouse-sex and election lines naming who refuses each.
  - The deaths key says a listed death that held no share is skipped.
- What, in `docs/law.md` (from `law.py`): a spouse alone takes the whole estate only where the era's rule covers them, and with every child dead first the refusal is all_children_predeceased if a descendant survives and no_heirs_in_scope if none does.
- Why: from the cross-lane audit (M10, M11, L1, L5, L6). The guides told a reader the wrong outcome in each of these cases.
- Checked: a new law test settles both every-child-dead cases and finds the two codes the page names. The law, guide and refusal tests pass.

### README, JUDGES and relate-notes say what the code does

- What:
  - The judge demo prints a row for each figure the court gave, and a figure can cover several heirs.
  - The page and `everyheir holdings` work a family out in memory.
  - The store holds Reed v. Norman with every death that passes a share settled.
  - The source manifest holds each source's span, and a family file holds the lines it quotes.
  - The store check never compares a rebuilt `.rl` with the committed one by hash.
  - The from-empty vector and the shared own-family vectors are entered into a fresh graph holding the same rules as `data/rules-only.rl` (their notes now say so too).
  - The apps ask the eligibility question before every child link you add, and the court example fills Yes from the record. The claims rows and README tests follow the new wording.
  - JUDGES.md says the page loads every recorded death into a live graph and Edit family works each death out again.
  - relate-notes says the footprint script prints the first hit per family, and every hit with `--list`.
- Why: from the cross-lane audit (M8, L4, L10, L13). Each sentence said more, or other, than the code does.
- Checked: the README, claims-ledger, relate-notes, own-family, rules-only and from-empty tests pass. `fromempty --check` and `own-family-vectors.py --check` are current.

### The web engine checks a death's date before counting descendants

- What: `settle.ts` refuses a death with no date (`no_death_date`) before it runs the descent-depth check (`descent_too_deep`), the order engine.py and both phones use.
- Why: from the cross-lane audit (L9). For an undated person with a line deeper than 30 generations, the web gave descent_too_deep and the others no_death_date.
- Checked: the page settles only people the `deaths` query lists, and that query lists only dated people, so no page path reaches this case and no web test can show the old order. CI's web suite runs unchanged on the new order.

### The family loader refuses a single day not written YYYY-MM-DD

- What: `families.py` refuses an `alive_on` or `born_by` that isn't written `YYYY-MM-DD` before parsing it. CHANGES-AFTER-SEAL resolves the previous row to 73175f9 and adds the new engine digest.
- Why: from the cross-lane audit (L1). The format page and the web and phone forms take `YYYY-MM-DD`, but Python's date parser also read `19230127`, `1923-1-27` and a date with a time.
- Checked: the new test (three such forms refused, the committed Reed file clean) failed first, then passed. Every committed family still loads. The rebuilt outputs changed only the engine digest and build commit.

### A skipped death settles once a settlement gives that person a share

- What: `court_check.settle_listed`, used by both Python replays, holds a listed death of someone with no share yet and settles it as soon as a settlement gives them one, in the file's order. A death that never holds a share is still left out, and the first refusal still stops every death after it. CHANGES-AFTER-SEAL resolves the previous row to 3e6b9a0 and adds the new engine digest.
- Why: review round 1 on #43 (Astra), high. With 73175f9's skip, a child whose death range starts before the parent's death but who is shown alive after it came first in the file, was skipped for good, and kept the share with an unsettled estate. Main gave it to the grandchild.
- Checked: the new test (parent dies 2010-06-01, child dies 2010 to 2012 and is alive 2011-01-01, grandchild alive 2013) failed first, then passed: the grandchild holds 1/1, through both the entry tools and the export replay. No committed family or random vector changes. The replay, court check, export, vector, model-tool, MCP and CLI tests pass (260).

### A left_open figure on a death left out of the replay records no outcome

- What: `court_check.check_figures` gives a `left_open` figure no codes and no settlement when the death it names was left out of the replay, where it used to stop the check with StopIteration. CHANGES-AFTER-SEAL resolves the previous row to 0042741 and adds the new engine digest.
- Why: review round 1 on #43 (Astra). A family could list a death of someone who never held a share and name it in a left_open figure, and the check failed instead of reporting it.
- Checked: the new test (Reed with Elizabeth Norman Reed listed and named in a left_open figure) failed first with StopIteration, then passed. No committed family has such a figure, and the rebuilt outputs changed only the engine digest and build commit.

### A shared vector for a death that waits for its share

- What: `own-family-vectors.json` adds `child_range_starts_first`:
  - The parent dies 2010-06-01, holding the land. The child dies between 2010-01-01 and 2012-12-31 and is alive 2011-01-01. The grandchild is alive 2013.
  - The child comes first in date order holding nothing, waits, settles after the parent, and passes the share to the grandchild (1/1 on 2013-01-01).
  - 2011-06-01 is unclear for the child.

  The generator's settle loop now holds a waiting death the way `court_check.settle_listed` does. No other case changed. The web vector test skips this one case until the web lane's settleAll does the same, and their next batch drops the skip.
- Why: review round 1 on #43 (Astra) found the gap in Python, and the web and phone settle loops share it. The vector holds all four engines to one answer.
- Checked: the new test failed first (no such case), then passed. `own-family-vectors.py --check` is current.

### The phones settle a death that waited for its share

- What: the iPhone's `StoreSettle.settleAll` and Android's `StoreRunner.settleAll` hold the death of someone with no share yet and settle it as soon as a settlement gives them one, in date order. A refusal still stops the rest.
- Why: they skipped such a death for good, which left the share with a dead owner in the `child_range_starts_first` case. The phone form takes one date per heir, so it can't enter that family today, but the court example and later forms can carry ranges.
- Checked: the mobile lane runs the phone device suites and ci-local on this commit for build 10. The Android app module doesn't compile here without their local relate-android build, and the iPhone app wasn't built here.

### Doc fixes from the review of #43

- What:
  - AGENTS.md: a date is unclear from the first day of a death range up to the day before its last. settle_all gives each settled death's era and leaves out only a death that never held a share. After a refusal, every later death is listed as earlier_death_refused. A refused death with no date stops every date.
  - docs/family-format.md: the loader checks keys, ids, dates and quotes, and that links name people in the file. A simultaneous-death partner counts like any heir who died first. The widow's election applies before April 8, 1968, and deaths from then through June 30, 1969 are refused as rule_date_disputed. The holdings read refuses only when a share doesn't fit in 64 bits.
  - JUDGES.md: Edit family works every settled death out again.
  - The court-example vector says it answers the widow's election as the record does, which the preset leaves to the person.
- Two corrections to earlier entries:
  - The strict-date entry above: the same check also covers a court figure's `as_of`, which the format already writes `YYYY-MM-DD`.
  - The web refusal-order entry above: the worker's direct `settle` step can reach an undated person, so a web test can show the order. One follows.
- Why: review round 1 on #43 (Astra) showed each of these sentences to be false or incomplete against the code.
- Checked: the AGENTS, rules-only, guide, round-trip and law tests pass, and the AGENTS limits test pins the new sentences.

### A web test for the order of the date and depth refusals

- What: `own-family.test.ts` enters someone with no death date and a line 31 generations deep, settles them through the worker's `settle` step, and expects `no_death_date`, the code engine.py and the phones give.
- Why: review round 1 on #43 (Astra) showed the worker's direct settle step reaches this case, which the earlier entry said no web path did.
- Checked: CI's web job runs it (node isn't available locally). On the old order the same steps would give descent_too_deep.

### The Docker image ships only committed family and site files, and the preview sends the hosted headers

- What: `.dockerignore` leaves out `web/public/` and `families/` and lets back in exactly the files git tracks there, so a family file someone saves into either folder never enters an image. The new `scripts/serve_preview.py` serves the built page with the standard library and adds every header `vercel.json` sets for each path (Content-Security-Policy, Referrer-Policy, nosniff, the cache headers). The Dockerfile serves with it, not with `python -m http.server`.
- Why: from the privacy audit (P15). A family file in either folder would have shipped with the image, and the Docker preview's engine worker had no response CSP or Referrer-Policy.
- Checked: two new tests failed first, then passed. One holds the `.dockerignore` lists equal to `git ls-files`. The other starts the preview server and checks every vercel.json header on `/index.html`, `/sw.js` and `/assets/app.js`. The image wasn't built here.

### The docs say where an entered family can travel

- What: the README's MCP section and AGENTS.md say that when an AI agent drives the entry tools, every name, date and share goes to the agent's model provider, which may keep the conversation. AGENTS.md tells the agent to say so before taking real names. Both point to the web page or a phone app instead. docs/mcp-session-real.md notes the same for a family entered through MCP. Both say the server keeps each call and reply in memory until the connection ends and writes none of it to disk. The README's store section says CLI output can stay in a recording or a redirected file, and arguments in shell history. The phone network-guard sentence now lists the 23 APIs `ios/scripts/guards.py` scans, and the claims rows follow it.
- Why: from the privacy audit (P3, P11, P12, P14). Heir hunters look for heirs who don't know they own a share, so a family needs to know these routes before typing real relatives.
- Checked: the new `tests/test_privacy_docs.py` pins the sentences and holds the README's API list to the guard's own pattern. All three tests failed without the doc changes. The README, claims-ledger and AGENTS tests pass.

### The commands page lists the preview server

- What: `docs/commands.md` (from `scripts/write_commands_md.py`) gains a section for `scripts/serve_preview.py`: its options, what it reads, and that it serves until stopped.
- Why: every script needs a section, and the new preview server had none. The full gate caught it.
- Checked: the commands page tests pass.

### what-if refuses an unknown person the same way on every question

- What: `Graph.what_if` refuses someone who isn't entered with `unknown_person` for `--death` and `--both-orders`, as it already did for `--dies-tomorrow`. `everyheir what-if` now prints `nobody-here: unknown_person: nobody-here has not been entered` and exits 1. CHANGES-AFTER-SEAL resolves the previous row to e9a90be and adds the new engine digest.
- Why: from a self-audit, verified on main. Those two questions printed only the bare id from a KeyError (`'nobody-here'`) and exited 2.
- Checked: the new test (both questions, with the reed-v-norman family) failed first with `'nobody-here'` and exit 2, then passed. The what-if tests pass (36). The rebuilt outputs changed only the engine digest and build commit.

### The MCP session page shortens its temporary folder path

- What: `docs/mcp-session-real.md` shows the `--mcp-config` file as `[temp folder]/mcp-relate-only.json`, not the local temporary path of the session that ran it. Its opening says local paths are the only change, and names this one.
- Why: a local path from another session sat in a public page. A grep of every tracked file for the session temp path and the home-folder path found no other.
- Checked: the page's local-path test now also refuses `/private/tmp/` and `/tmp/claude-` and checks the note. It failed first, then passed.

### The MCP session page shortens its messaging socket path

- What: the session record in `docs/mcp-session-real.md` shows `"messaging_socket_path":"[local socket]"`, not the local socket path. The page's opening names it with the other shortened local paths.
- Why: asked for with the temp-folder fix. It's a local path in a public page, though it holds nothing personal.
- Checked: the page's local-path test now refuses `/tmp/cc-socks/` and checks the note. It failed first, then passed.

### The preview server serves only the folder, never lists it, and caches like Vercel

- What: `scripts/serve_preview.py` now:
  - refuses a path whose real location is outside the served folder, such as a symlink that leads out;
  - answers a folder request with 404, never a listing;
  - matches header rules on the decoded, normalized path the file is found by, with literal text in a vercel.json source escaped, so `/sw%2Ejs` and `//sw.js` get the service-worker headers and `/swXjs` doesn't;
  - sends Vercel's default `Cache-Control: public, max-age=0, must-revalidate` when no rule sets one;
  - still answers a bad request line, which comes before any path is read.
- Why: review round 1 on #45 (Astra) found each of these, all medium, in the new preview server.
- Checked: the new `tests/test_serve_preview.py`, one test per finding, all failed first, then passed. The Docker tests pass.

### The preview server checks the folder's index, odd bytes and every Vercel pattern form

- What: `scripts/serve_preview.py` now:
  - checks the file it will serve, the folder's index included, against the folder, so a symlinked `index.html` that leads out isn't served;
  - answers a path with a NUL with 404, not a dropped connection;
  - decodes a path with invalid UTF-8 the way the file lookup does, so the 404 still goes out;
  - matches rules across a line break, so an encoded newline doesn't strip the security headers;
  - reads every path-to-regexp form Vercel documents (literal text, a balanced regular-expression group such as `((?!general).*)`, and `:name` with `?`, `*` or `+`), and refuses any other form at load rather than dropping the rule.
- Why: review round 2 on #45 (Astra) found the symlinked index (high) and the other four (medium).
- Checked: three new tests (the symlinked index, the three odd paths keeping CSP and Referrer-Policy on their 404, and the pattern forms with two refused ones) failed first, then passed. The preview and Docker tests pass (15).

### The preview server's last fixes: folders, full URLs, depth and pattern forms

- What: `scripts/serve_preview.py` now:
  - serves a folder's index under either spelling, as Vercel does, where it used to send a 301 that could lead to a 404;
  - finds the same file and headers for a request that names the full URL (`GET http://host/sw.js`);
  - checks containment with `Path.is_relative_to`, which costs the same at any path depth;
  - reads only the two forms vercel.json uses, literal text and a regular expression in parentheses, and refuses any other path-to-regexp form (a `:name` segment, a backslash escape, braces) at load with a message naming this limit, where it used to half-translate some of them.
- Accepted and not changed:
  - a symlink swapped by another process during a request could still be followed, which needs a served folder other processes can write to, and the image's folder isn't one;
  - a request line with a malformed HTTP version gets the standard library's reply without a status line.
- Why: review round 3 on #45 (Astra), the last under the three-round cap. It found no high.
- Checked: three changed or new tests (the pattern forms and their refusals, a folder path with no slash, a full-URL request) failed first, then passed. The preview and Docker tests pass (17).

### Both phones test a death that waits for its share

- What: a new test on each phone (`FromEmptyTests.testChildWhoseDeathRangeStartsFirstSettlesAfterInheriting`, `FromEmptyTest.childWhoseDeathRangeStartsFirstSettlesAfterInheriting`) enters the shared vector `child_range_starts_first` below the form and checks the settled deaths in order, their eras and shares, the owners on 2013-01-01, and that 2011-06-01 is unclear for the child.
- Why: d3's fix to `StoreSettle.settleAll` and `StoreRunner.settleAll` lets a death of someone with no share yet wait and settle once a settlement gives them one. It came with no phone test, and the own-family form cannot enter a death range together with an alive date.
- Checked: both tests pass with the fix. With the fix reverted, both fail, Android with "expected [x, c] but was [x]".

### The form-driven vector tests name the case only the store can enter

- What: both phones' every-vector worksheet tests now skip any shared case where one person has both a death range and an alive date, and assert that the skipped list is exactly `child_range_starts_first`.
- Why: that case arrived with the waiting-death fix. The own-family form takes one date per heir, so it refused the case with `all_children_predeceased`, and both phones' ci-local failed on it. It is checked below the form in the FromEmpty tests instead. Naming it means a new case can't drop out unnoticed.
- Checked: Android `OwnFamilyGenerationsTest` and `OwnFamilyScreenTest` pass 18 of 18, and iPhone `OwnFamilyGenerationTests` 12 of 12.

### The phones say plainly that a family stays on the device, and guard what leaves it

- What, from a heirs' property clinic director's warning about buyers who look for unaware heirs, and d3's privacy audit, on both phones:
  - The "Start your own family" form opens with "Your family stays on this device": "Nothing you type is sent anywhere. Every Heir has no account and stores nothing on a server. What you add stays only on this phone. It's cleared the next time the app starts after being closed." A collapsed "Why this matters" explains the risk and ends "Keep your worksheet private, and share it only with your lawyer."
  - An entered family's worksheet and PDF begin "Private. This lists your family's owners. Share it only with your lawyer." The court family's worksheet, a public 1924 court record, does not.
  - Every phone sentence about clearing now says "It's cleared the next time the app starts after being closed": About, the store description, the review notes and the privacy answers. Cleanup runs only on a cold start.
  - The app-switcher snapshot shows a plain cover, not names and shares: a window cover when the iPhone scene leaves active, and `setRecentsScreenshotEnabled(false)` on Android 13 and later. `FLAG_SECURE` is not used, so screenshots and screen recording still work.
  - Android name and place fields ask the keyboard not to learn (`IME_FLAG_NO_PERSONALIZED_LEARNING`). The docs say an iPhone third-party keyboard with Full Access can see typing.
  - The worksheet PDF is written only when Share or Print is tapped, and deleted when the share sheet finishes or is cancelled.
  - Android's Add a relative sheet no longer restores an unsubmitted relative after process death.
  - A refused or replaced own family's store that can't be deleted is retried once and reported with the launch-cleanup notice.
  - The privacy answers and docs name the iPhone fallback working folder.
- Checked: 15 new tests on the two phones, each written to fail first. Android passes 119 device tests, the iPhone 134 unit and UI tests in the privacy worktree. The preset's "Filled from the 1899 court record" line has its own test tag on Android, and its test reads it there. `check_listing.py` passes with 90 sentences.

### Android keeps a shared worksheet PDF until the app next starts

- What: on Android, the chooser's result no longer deletes the shared PDF. It stays in the app's private cache until the next cold start, which launch cleanup already clears. Only a share sheet that cannot open removes its PDF at once. The iPhone still removes it when the share sheet or print dialog ends. `docs/mobile.md` and the privacy answers say so: "On Android, a worksheet PDF you share stays in the app's private storage until the app next starts."
- Why: the second-model review of build 10 (Codex) found that every chooser result deleted the file. The chooser returns as soon as a target is picked, and its result code does not say whether that app has read the attachment, so a target that reads it later got a missing file.
- Checked: written test-first. `aPickedShareTargetCanStillReadThePdfAfterTheChooserReturns` and `aCancelledChooserLeavesThePdfForTheNextLaunchToClear` failed on the old code (expected 1 PDF, found 0) and pass now, reading the PDF again after the result. `aShareThatCannotOpenRemovesItsPdf` checks the failed-open path. `WorksheetCacheTest` and `FamilyScreensTest` pass 19 of 19.

### A test shows the Android app's own Relate never writes a store anyone else reads

- What: `FamilyStoreCacheTest.storesTheAppWritesStayInItsCacheAndCannotBeShared` opens the court family with the app's Relate (relate-android 1.5.1, unreleased) and, while the store is open, checks that every `.rl` file under the app's data, external files and external cache folders is inside its cache, and that the app's only FileProvider (`cache/worksheets`, for PDFs) refuses a store file.
- Why: a self-audit after another entry's store turned out to be in a snapshot format no released Relate opens. The phones' stores are working copies, cleared at launch. The bundled stores are written by Relate 1.5.0 in the repo and only read by the app (checked against `data/MANIFEST.sha256`), and `allowBackup` is false.
- Checked: the test passes, and it fails if opening writes no store (its non-empty check fired once while the check ran after the store was closed).

### A test checks the switcher cover is wired into each phone app

- What: `tests/test_mobile_privacy_hooks.py` reads the app sources and checks that `EveryHeirApp` attaches `SnapshotPrivacyCover`, that the Android activity calls `setRecentsScreenshotEnabled(false)`, and that no Android source sets `FLAG_SECURE`. A control shows a removed or commented-out hook is caught.
- Why: the second-model review found the iPhone cover's unit test drives the cover on a window of its own, so it would stay green if the cover were taken out of the app.
- Checked: 4 of 4 pass. ruff, ruff format and mypy pass.

### The mobile docs list the Android 12L recents card as a known limit

- What: `docs/mobile.md` "Known limits" and the privacy answers say that on Android 12L and earlier the recent-apps card can show the last screen. Android 13 and later get a blank card, and the iPhone a plain cover. The app does not set `FLAG_SECURE`.
- Why: `setRecentsScreenshotEnabled` exists only from Android 13. `FLAG_SECURE` would also block the screenshots and screen recording the store and the film need, and covering the screen on pause is unreliable on older Android. Accepted by the orchestrator after the second-model review.
- Checked: `check_listing.py` passes, and the doc-count test passes.

### Build 10 is recorded on Stephen's iPhone and named in the review notes

- What: `docs/mobile-test.md` records build 10's source (`919c6b7`) on the iPhone 17 Pro with iOS 27.2.1: 13 of 13 UI tests in one run, read back as 1.1 (10). The review notes' "Tested on an iPhone 17 Pro with iOS 27.2.1." now cites that record.
- Why: build 10 replaces build 9 in App Review, and the notes' device line must name a run of the build being reviewed.
- Checked: `check_listing.py` passes with 90 sentences. A first run doesn't count and is recorded as such: a picture-in-picture video from another app covered the top of the screen. The rerun's screenshots show no overlay.

### The App Store screenshots are retaken from build 10

- What: `1-land.png` now shows each owner's living status, and `4-worksheet.png` the engine's assumption lines under each step. `2-add-a-relative.png` and `3-stop-card.png` came out byte-identical.
- Why: build 10's land list and worksheet changed (M6, H2), and the listing's screenshots must come from the build under review.
- Checked: `make_screenshots.sh` on the lane's iPhone 17 Pro Max Simulator (1320 x 2868), then `check_listing.py` (90 sentences). The court family's worksheet has no "Private." line, as intended.

### The App Store script can replace the build of a version already in review

- What: `ios/scripts/asc_version.py prepare <build> --path B` now also works once version 1.0 has been renamed. A version in review needs `--cancel-submission <id>`. The cancel is the first write, the script then waits at most 40 reads 15 seconds apart for the version to leave WAITING_FOR_REVIEW, and stops with "Nothing else was changed" if it doesn't. Then come the app info check, the build swap (the first version write), the text, the review notes and the screenshots, each read back. With `--replace-screenshots` and matching file names, only the files whose contents changed are replaced, and the set is put back in listing order. A separate `--submit` run creates the review submission, adds the version and submits it, only after every read-back in that run passed. It is refused together with `--cancel-submission`. Release stays MANUAL.
- Why: build 10 replaces build 9 in App Review. The first path B only renamed version 1.0, so its dry run stopped with "version 1.0 was not found". The orchestrator chose the tested script over hand-made API calls.
- Checked: 10 new tests were written first, and all failed on the old script. They cover a version in review needing its submission named, the cancel as the first write and the build swap as the second, a cancel that never lands stopping before any other write, a submission not WAITING_FOR_REVIEW being refused, the dry-run plan, submit after read-backs with release MANUAL, no submit when a read-back fails, submit and cancel refused together, and changed-only screenshots. Two existing screenshot tests now expect changed-only replacement. `tests/test_asc_version.py` passes 53 of 53. ruff, ruff format, mypy (176 files) and pytest (1476) pass.

### The App Store script's cancel, screenshot and submit steps check what they act on

- What: from the second-model review of the release tool (Codex, which said to hold the live run), one fix round in `ios/scripts/asc_version.py`:
  - `--cancel-submission` cancels only a WAITING_FOR_REVIEW iOS submission of this app that holds exactly the version being prepared, checked before the cancel.
  - Screenshot replacement uploads and confirms each new file before deleting the old one, and keeps any current file by name. A failed reservation leaves the old set whole, and a rerun after a failed reorder only reorders.
  - An upload counts only when its `sourceFileChecksum` reads back as the file's MD5.
  - Before `--submit` sends anything, the version is read again (state, release MANUAL, build) and every screenshot must match the files. The submission's items are read back, exactly this version, before `submitted: true`.
  - The version state is read again before each write batch, and the run stops if someone else changed it.
  - A partial submit (version READY_FOR_REVIEW) resumes with its draft submission instead of starting another.
  - Page reads stop at 50 pages or on a repeated next link.
  - A failed availability read in the final survey fails the run. Only a 404 reads as none.
- Why: the review found the cancel could hit the wrong submission, a failed upload could leave the set short, and the submit trusted COMPLETE and ids without reading back checksums or items. Every finding was checked against the source first. The ownership check follows the live API's shape (read-only GETs of the items endpoint and the filtered submission list).
- Checked: 15 new tests were written first and all failed on the old script (one would have looped forever, so it now stops itself after 500 reads). Three existing screenshot tests expect the new upload-then-delete order. `tests/test_asc_version.py` passes 68 of 68. ruff, ruff format, mypy (176 files) and pytest (1491) pass.

### The App Store script's --submit finishes a version Apple shows as PREPARE_FOR_SUBMISSION

- What: `ios/scripts/asc_version.py` accepts a renamed version in PREPARE_FOR_SUBMISSION as well as DEVELOPER_REJECTED, for a prepare and for `--submit`. `--cancel-submission` still refuses both, because neither has a submission to cancel.
- Why: after the build 10 swap, App Store Connect moved version 1.1 to PREPARE_FOR_SUBMISSION, not DEVELOPER_REJECTED. `--submit` refused it, so build 10 was submitted from App Store Connect's own Add for Review and Submit for Review. The next run can finish the job itself.
- Checked: two new tests failed first (a submit from PREPARE_FOR_SUBMISSION, and a cancel refused on it). `tests/test_asc_version.py` passes 70 of 70. ruff, ruff format, mypy (176 files) and pytest (1493) pass. Read-back of the live submission (GET only) on cf039d2: version 1.1 WAITING_FOR_REVIEW with build 10 VALID, release MANUAL, review notes equal to `review-notes.txt`, four screenshots COMPLETE with checksums equal to the committed PNGs, review submission 11c5d58f WAITING_FOR_REVIEW holding only version 1.1.

### The README opens with the live demo link

- What: a line under the title, "Live demo (no install): https://every-heir.vercel.app". The README test pins it as the first paragraph and still reads the pitch right after it.
- Why: until now only docs/JUDGES.md linked the page, so a reader of the README had to install to see it. The try-it path (`bash scripts/judge-demo.sh`) was already in the first screen, so nothing moved to docs/.
- Checked: the README and claims tests pass.

### Each holdings verdict has its own exit code

- What: `everyheir holdings` now exits with one code per verdict:
  - 0: owners printed;
  - 1: a death on or before the date was refused (the record can't settle it);
  - 2: an unknown family id or a bad argument;
  - 3: `as_of_unclear`, a date inside a death range;
  - 4: a family file the loader refused;
  - 5: a date before the family file's earliest record.

  The codes live in one table in `cli.py` (`HOLDINGS_EXITS`). docs/refusals.md lists them in a new section, and docs/commands.md and the AGENTS.md exit table follow.
- Why: from the audit. Exit 2 covered an unknown family, a refused file and a too-early date, and exit 1 covered both a refused death and an unclear date, so a script couldn't tell "the record can't settle this death" from other stops.
- Checked: one test per code. The AGENTS exit probes add 3 and 5, a new test makes the loader refuse and gets 4, and the holdings tests pin 1, 3 and 5. They failed first, then passed. A test checks docs/refusals.md lists every code. The AGENTS, commands, refusals, holdings, README and CLI tests pass (102).

### A test proves the read paths leave the committed stores unchanged

- What: `tests/test_store_untouched.py` hashes `data/every-heir.rl` and `data/rules-only.rl` and lists `data/` before and after each read path: `everyheir holdings`, `everyheir explain`, all three what-if questions and an entry-tool session. A control appends a byte to a copy and the same check catches it.
- Why: from the audit's checks. Every preview, what-if and explain path should leave the committed store byte-identical, and nothing had proved it.
- Checked: all seven pass. This was a check, and no path changed a store.

### One Python-only command re-runs every published claim

- What: `scripts/verify.py` works out each fact in `facts/FACTS.json` again, the way `scripts/make_facts.py` builds them (court check, store, rules, model test records, timing record), and compares it with the committed value. It checks each row of `claims/claims.yml` against its page, its proof file and its test. It prints one PASS or FAIL line for each, then `verify: PASS (0 failed)` or the count that failed, and exits 1 on any failure. It writes nothing. The README's judge itinerary (new step 2), docs/JUDGES.md and docs/commands.md name it.
- Why: from the audit. `scripts/ci_local.sh` needs Node, so a judge couldn't re-run the claims everywhere.
- Checked: `tests/test_verify.py` runs it on the repo (157 facts and 116 claims, all PASS, last line `verify: PASS (0 failed)`) and checks a planted stale fact, an unpublished fact and a broken claim give FAIL lines and `verify: FAIL (3 failed)`. Both failed first (no script). Run with a PATH holding no Node and no `relate` CLI, it still printed `verify: PASS (0 failed)`.

### The README says what Relate decides and what Python decides

- What: a new README section, "What Relate decides, what Python decides", with a five-row table. Each row names a question (who could inherit, which rule applies, how the estate splits, whether the family is possible, who owns what on a date), the Cypher files that answer its part in Relate and the Python functions that answer the rest. One measured sentence follows: without the graph, Claude alone gave a figure on 15 of the 20 held-out answers the recorded facts don't decide, and entering the same facts into the Relate graph it stopped on 20 of 20.
- Why: from the audit. A judge couldn't see at a glance which part Relate carries.
- Checked: two new README tests failed first, then passed. One checks every linked Cypher file exists and every Python name in the table is a `def` in engine.py, families.py or cli.py. The other builds the sentence from facts/FACTS.json (`model_test.full.held_out` A and B), so the numbers can't drift. The README and claims ledger tests pass (44).

### Holdings exit codes: close the gaps a Codex review found

- What: four fixes.
  - A family file that doesn't parse, a fact that can't be entered (a repeated child link) or a share too big to read now exit 4 with a message, instead of crashing with a traceback and exit 1.
  - The exit table says a refused death wins over an unclear date (1 over 3), because it counts from the first day it could have happened. It also says 0 can print no owners when the file records no holding.
  - The README and its ledger row said a too-early date exits 2. Both now say 5, and the row's proof is `EXIT_BEFORE_RECORD = 5`, so the claim fails if the code changes.
  - `web/tests/e2e/asof-unclear.e2e.ts` expected exit 1 for an unclear date and now expects 3. AGENTS.md, docs/refusals.md and docs/commands.md follow.
- Why: the review on 89f8405 ran each input. Bad JSON and a repeated link both exited 1, the code meant for a refused death. The README and ledger still said exit 2, and the claims check passed because its proof was the message text.
- Checked: three new holdings tests (bad JSON, repeated link, share overflow) failed first, then passed. A fourth pins Bell v. Carter on 1909-07-02 at exit 1. The holdings, AGENTS, commands, refusals, README and claims tests pass (119). The e2e spec runs only locally with Node, which is blocked here.

### verify.py: compare whole fact rows and check the pages that print them

- What: five changes.
  - `scripts/verify.py` compares each fact's whole row (value, tag, what it measures, source), not only its value.
  - It checks the README results block (as `write_readme_results.py --check` does), the README sentence on what breaks without the graph, and `docs/FACTS.md` against the sheet, one PASS line each. `relate_sentence` is now the one builder the README test also uses.
  - It puts this checkout's `src/` first on the import path.
  - It writes no bytecode for itself.
  - `make_facts.py` refuses a timing record whose stored median isn't the median of its runs.

  The docs say it "changes no tracked file" instead of "writes nothing", because a child process it starts still caches bytecode in ignored folders.
- Why: the Codex review on 89f8405 showed verify passing with a README number changed from 15 to 99, a fact's unit and source changed, and three warm timing samples changed while their stored median stayed 1.0. It also found that a shared virtual environment could load another checkout's engine.
- Checked: the verify tests cover a row field change, drifted README numbers and the import path. They and a new facts test for the stale median failed first, then passed. The second-machine timing test now gives its copied runs a matching median. verify on the repo prints 157 facts, 3 pages and 116 claims, `verify: PASS (0 failed)`. Accepted, not fixed: verify can't see a ledger row once it's deleted. The deletion shows in git, and the README's CLAIMS literals still need their rows.

### The Relate and Python table says exactly what each side does

- What: four rows of "What Relate decides, what Python decides" now match the code.
  - The heir walk also passes through people who died together with the person and labels a birth after the death.
  - Relate adds the shares up, while Python rolls back unless they make 1, and Python decides whether the spouse takes (`spouse_takes`, from the era and any election).
  - The loop and marriage guards reach 30 links, and a longer loop is refused when a death settles.
  - The statute line belongs to each share that passed at a death, not to an original holder.
- Why: the Codex review on 89f8405 ran each case. A child born the day after the death came back `born_after`. A single 1/2 share passed through the Cypher and was refused by Python. A 31-link loop entered. Reed on 1890-12-31 printed J. J. Reed as original holder with no statute line.
- Checked: the README table tests still find every linked Cypher file and every named Python function, including `spouse_takes` (2 passed).

### The store-untouched test now reaches every read it claims

- What: `tests/test_store_untouched.py` now proves each read path reaches its read.
  - Each command must exit 0 and print a line it prints only after the read: an owner row, the PROFILE header, a hypothetical share.
  - No court family has a living owner with heirs or a death recorded as simultaneous, so `--both-orders` and `--dies-tomorrow` run on two small in-memory graphs, through the same `Graph.what_if` call the command makes. The test checks both orders settle and tomorrow's holdings come back.
  - The entry-tool session adds a surviving child, so `settle_all` settles and `read_holdings` returns that child as owner.
- Why: the Codex review on 89f8405 showed `--both-orders jj-reed` stopping at `bad_value`, `--dies-tomorrow jc-reed` and the entry session stopping at `no_heirs_in_scope`, and `explain` passing with a crash forced in. The old test accepted exit 1 and never read the replies.
- Checked: all six pass, and every path now reaches its read before the hash comparison. The control still shows one changed byte fails the check.

### Lint: sort make_facts imports and make a test zip strict

- What: `scripts/make_facts.py` imports `statistics` in sorted order, and the stale-median test's `zip` passes `strict=True`.
- Why: `ruff check` (I001, B905) failed on the verify.py commit. Its per-file check ran on verify.py and its test only.
- Checked: `uv run ruff check src tests scripts` and `ruff format --check` pass, and the stale-median test still passes.

### verify.py and make_facts.py: close the second review round's gaps

- What: four changes.
  - Fact values and rows compare as JSON in `scripts/verify.py` and in `make_facts.py --check` (`same_value`), so `false` no longer passes for `0`.
  - `make_facts.py` refuses a timing sample or median that isn't a number.
  - verify ignores HTML comments when it looks for the README's Relate sentence.
  - verify checks the sheet's `built_at_commit` (a real commit in this history, as `make_facts.py --check` does) and `built_on` (a real date), and prints one line for them.
- Why: Codex round 2 on 7844d2b passed verify with `B.stated_where_undecided` set to `false`, with three `true` timing samples under a 1.0 median, with the correct sentence kept in a comment beside a wrong visible one, and with `built_on` 2026-02-31 and a commit of forty zeros.
- Checked: five new tests (a boolean fact, a boolean timing sample, `same_value`, a hidden sentence, the build fields) failed first, then passed. The verify and facts tests pass (44), and verify on the repo ends `verify: PASS (0 failed)`.

### Holdings: the last loader crashes exit 4, and the docs say where an overflow lands

- What: five changes.
  - `everyheir holdings` catches a family file it can't read (`OSError`) and a field of the wrong shape the loader's checks don't reach (`TypeError`, `KeyError`, `AttributeError`), and exits 4 with a message.
  - The exit table says 4 covers an owner's share that overflows on the date, while a share too small to write when a death settles refuses that death (1).
  - AGENTS.md's row for 0 says no owners print when the file records no holding.
  - The README table says a child born after the death is refused, since the birth check covers descendants only.
  - The store-untouched test matches J. C. Reed's 5/8 owner row, not an earlier estate row.
- Why: Codex round 2 on 7844d2b ran Reed with `set` as a list (`TypeError`, exit 1), an unreadable file (`PermissionError`, exit 1), and an overflow during settlement (exit 1) beside one at the owner read (exit 4). It also kept the old store test green with the owner read skipped.
- Checked: three new loader tests failed first, then passed. The holdings, store, AGENTS, refusals, commands and README tests pass (99).
- Not fixed here, reported to the orchestrator: a spouse born after the holder died can still take a share, because `cypher/spouses.cypher` has no birth check. It's older than this branch and touches the engine digest and all four clients.
- Left as is, with reasons: a refusal before any output prints no footer, the same as exits 2 and 5. When an entry refusal stops the command, it leaves an in-memory graph open, but the process ends right away.

### Close the third review round's edge cases

- What: five changes.
  - verify drops everything after an unclosed `<!--` when it looks for the README's Relate sentence, as a reader would see it.
  - `make_facts.py` refuses a timing sample or median that is NaN or infinite.
  - `built_at_commit` must be a full 40-character SHA, so a moving name such as `HEAD` can't stand for a build. This applies in `make_facts.py --check` and in verify.
  - `everyheir holdings` exits 4 when it can't list or read the families folder.
  - The exit table says 4 covers a share along a path to an owner that doesn't fit in 64 bits, which can happen partway through adding up the paths even when the final share fits.
- Why: Codex round 3 on 7086dd2, the last round, found each case.
- Checked: five new tests (an unclosed comment, NaN and infinite samples, `HEAD` as the build commit, an unreadable families folder) failed first, then passed. The verify, facts, holdings, AGENTS, refusals and commands tests pass (127). No further review round: three is the cap.

### The share path's receipt names the live engine and all three reads

- What: under "How the graph worked this out", the receipt now reads "Relate 1.5.0 read holdings, paths and unclear dates in this tab: N rows in X ms".
  - The version comes from `liveRelateVersion`, which the page sets from the worker's ready message (`engine_version.cypher` on relate-wasm). It no longer comes from the family export's recorded `relate_version`.
  - The text names all three reads the timer covers, not "this query".
  - `readReceipt` in `path-text.ts` builds the line. PathView no longer takes a `version` prop.
- Why: from the audit's item 7, by the orchestrator's decision. The page already refuses to load when the two versions differ (main.tsx), so the old number was right, but the label said where it came from wrongly.
- Checked: a vitest case in `path-text.test.ts` pins the exact line, and `web/tests/e2e/path.e2e.ts` reads the new wording. Node is blocked in this workspace, so vitest, typecheck and lint run in CI and the e2e spec needs a local run with Node.

### The refusals page says a date or era problem is reported first

- What: docs/refusals.md, through `scripts/write_refusals_md.py`, says a death is checked in steps. A missing death date, a rule-era problem or a family deeper than 30 generations is reported first and alone, and the reasons about the heirs show once that is fixed.
- Why: item 8 of the audit. A death whose date range crosses eras and that also has an unclear heir showed only `era_span`. The orchestrator chose to say so rather than change all four engines.
- Checked: a new refusals test failed first, then passed, and the page's `--check` passes (13 tests).

### Refuse a spouse born after the death (spouse_born_after)

- What:
  - `cypher/spouses.cypher` labels a spouse whose earliest birth day falls after the decedent's last possible death day `born_after`, the rule `descendants.cypher` applies to children. It also returns the spouse's `born_from` and `born_to`.
  - Settle refuses such a death with the new code `spouse_born_after`. The Python engine's message names the spouse and the birth date, for example "his widow was born on 1972-01-01, after the decedent ... died". `web/src/engine/settle.ts` gives the same code, in the same order.
  - `docs/refusals.json` and `docs/refusals.md` carry the wording.
  - `web/tests/fixtures/own-family-vectors.json` gains the case `spouse_born_after`.
  - The random vector generator now and then gives a living spouse a birth the day after the death, drawn last so every earlier draw is unchanged. 12 of the 500 vectors in `vectors/random.json` now refuse this way (vector-004, -048, -079, -112, -183, -208, -215, -279, -284, -369, -426, -496).
  - `fromempty.replay` passes a person's `born` through, so a vector can record one.
  - A new e2e, `web/tests/e2e/spouse-born-after.e2e.ts`, moves Frady v. Irvin's widow's birth to 1972-01-01 in the Edit sheet and expects the refusal.
  - A CHANGES-AFTER-SEAL row records the new engine digest, and the prior pending row is resolved to f863079. The full regen ran, and docs/mobile.md's random counts follow (544 settled, 423 refused, 11 codes).
  - The model test leaves the new code out of the codes it offers (`LATER_CODES`), so the prompts registered in d897c19 stay byte for byte as they were sent.
- Why: the spouse check ignored birth dates, so a spouse born after the holder died counted as any other spouse and could take a share. The web Edit sheet's "Birth" date, family files and the MCP entry tools can all record a spouse's birth, so a judge could reach it. Reed can't show it, because both spouses are recorded parents of J. C. Reed (born 1883), so `child_born_before_parent` refuses the move first.
- Checked:
  - New tests failed first, then passed: the label, the refusal naming the spouse and a date or a range, a spouse born before the death (or with no birth date) still taking, the MCP path, the vector case, the random vectors and the model test's code list.
  - The regen changed only the engine digest in every court result and export, and every share, refusal and court figure is the same.
  - Python refuses the Frady edit with `spouse_born_after`.
  - The e2e and the web parity tests need Node (the parity tests run in CI).
  - Phone store build 10 runs the earlier digest, and no phone screen can enter a spouse's birth. The Swift and Kotlin settle go to the mobile lane.

### The spouse_born_after vector settles a death before the refusal

- What: the case now starts with a death that settles. The first holder leaves the land to child a, then child a dies, and a's spouse was born after that death, so a's death is refused with `spouse_born_after`.
- Why: CI's web job failed on the first shape. The page reads an own family's shares only after at least one death settles ("Settle a family before reading its shares."), and the case's only death was the refused one.
- Checked: the vector test failed on the new shape first, then passed after the regen (`x` gives `a` 1/1, and `a` is refused). The own-family vector tests pass (5). The web test reruns in CI.

### The seal log says the old spouse check ignored birth dates

- What: the CHANGES-AFTER-SEAL row and the spouse_born_after CHANGELOG entry say the old spouse check ignored birth dates, so such a spouse counted as any other spouse. They used to say the spouse took a share.
- Why: the Codex review on b9b2298 ran the 1950 dower case with the widow born in 1951, where the old engine gave the child 1/1 and the widow nothing. Five of the 12 changed random vectors had already refused that death under the old engine.
- Checked: the CHANGES-AFTER-SEAL tests pass. Wording only.

### The entry tools label an election the caller entered

- What: `record_election` takes no source quote, so its reply now carries `entered_by_caller`: "the widow's election at <name>'s death, <election>, is taken as entered, with no source quote". The `settle_all` entry for that death and every `read_holdings` on or after that death carry the same label. MCP gets it too, since the server serves these tools. AGENTS.md tells an agent to pass it on.
- Why: from an audit check. A settled share that rested on an entered election read the same as one resting on the record.
- Checked: a new test failed first, then passed. It covers the reply, the settle entry and a later read, plus a control where a read before the death or a family with no election has no label. The MCP replay of every recorded arm B run still matches the recorded replies once the labels are taken out, and the labels land on exactly the deaths whose runs entered an election. The tool definitions the model test registered are unchanged.

### The Judge page's Ask the graph box clears when the date changes

- What: JudgePage keys `AskGraph` on the family and the date the graph holds (a new `family` field in its ask context), so a change remounts the box and its last result goes.
- Why: from an audit check. On `#/judge`, an `?asof=` change moves the land's date while the page stays open, and the box kept rows read for the old date. A family change already re-rendered the whole tree.
- Checked: a new e2e in `web/tests/e2e/ask.e2e.ts` runs the owners question, moves the date to 1919-12-31 and expects the rows gone, then expects the next question to read the new date. It then switches to Roach v. Roach and expects no Reed row left. It runs with Node after a build, which is blocked in this workspace. CI runs typecheck and lint.

### Each refusal block on the page names the person it is about

- What: the web settle (`settle.ts`) records who each family reason is about: the spouse for `spouse_born_after`, `survivorship_unclear`, `spouse_not_covered` and `election_unknown`, the heir for `survivorship_unclear`, `born_after`, `posthumous_child`, `birth_unclear` and `two_lines_of_descent`, and both names for `two_spouses`. `ReplayRefusal` carries that list beside its codes. The own-family settle passes it on as `refused_about`. The worker adds `about` to each reason block, and the refusal card prints "About <name>" under the code. The codes and their order are unchanged, so parity with the Python engine still compares the same lists.
- Why: item 8b of the audit. Two unclear heirs showed as two identical blocks, and nothing said which heir each one meant.
- Checked: a new vitest case, `web/src/engine/refusal-about.test.ts`, drives the worker with two children last known alive before the death and expects `refused_about` and the two blocks to name First child and Second child, in that order. The Python engine gives the same two codes in the same order for that family. It runs in CI, since Node is blocked here.

### The family form shows every problem and every unconfirmed child at once

- What: two changes to "Work out shares" in the own-family form.
  - It gathers every problem with what was typed (a missing name or tract, the death date, the share) into one message, where it used to stop at the first.
  - Every child link not answered yes gets its own refusal block naming the child, where only the first one used to show.
- Why: item 8c of the audit.
- Checked: a new e2e, `web/tests/e2e/own-family-all-reasons.e2e.ts`, covers three cases. A bad share and a bad date show both messages together. Two unanswered child links show two `inheritance_unconfirmed` blocks, each naming its child. Two heirs last known alive before the death show `survivorship_unclear` blocks naming the spouse and the child. It runs with Node after a build, which is blocked here.

### The entered-election label lives in the MCP server, so the model-test tools stay as registered

- What: the `entered_by_caller` label moved from the tools session into `mcp_server.py` (`_label_entered`). The session gains two read-only helpers, `entered` and `entered_before`. Its replies to `record_election`, `settle_all` and `read_holdings` are back to the ones the model test registered, and MCP still adds the label to the same three replies.
- Why: `model-test --check` replays every recorded arm B tool call with the current tools, and the label made 30 replies differ. AGENTS.md says the entry tools are fixed for the model test.
- Checked: the label tests now go through the MCP server, and a new test shows the session's own replies carry no label. The records check, the MCP replay of every arm B run (labels taken out) and the offline model-test tests pass (132).

### The MCP election label goes only where the election decides something

- What: three changes. The `record_election` reply still always carries `entered_by_caller`. A later result carries it only when the election could decide it:
  - Only when the rule era in force at that death reads an election (`entered_read`), so a 2010 death leaves it off.
  - A `read_holdings` carries it only for a settled death on a path to an owner of that tract (`entered_in_read`, through `owner_paths`), so another tract or an unknown tract leaves it off.
  - A `read_holdings` that a refused death stops now carries the label of that death (`entered_in_stops`), where the refusal used to drop it.
- Why: the Codex review on 12f21ad showed three cases. An election on tract A labelled a read of tract B. A `dower` election labelled a 2010 settlement that gave the same shares without it. A 1950 `child_part` election that left five lines unsettled lost its label on the refused read.
- Checked: three new tests failed first, then passed. They cover the other tract and the unknown tract, the 2010 era, and the 1950 refused read. The MCP replay of every recorded arm B run and the records check still pass (24 with the label tests).

### The Ask the graph box keeps the question when the date changes

- What: `AskGraph` takes a `scope` (the family and date) instead of a remount key. A new scope clears only the last result and drops a reply still on its way for the old one. The typed question and its parameters stay, and an untouched `$as_of` shows the new date. The e2e now switches families the way a person can, by opening Roach v. Roach from the land and coming back to `#/judge`.
- Why: the Codex review on 12f21ad found two problems. The remount erased a hand-written query on a date change. And the family-switch step couldn't pass, because `#/judge` doesn't read `?family=`.
- Checked: the e2e expects the rows gone, the question kept, `$as_of` at the new date, and no Reed row after the family change. It runs with Node after a build, and CI runs typecheck and lint.

### A refusal after a settled death keeps who it is about on the land

- What: the own family's stopped death now carries `about`, the names beside its codes. The land prints each refusal line once, as before, and under it "About <names>" for the people that code is about.
- Why: the Codex review on 12f21ad ran a family where Alex dies, Blair inherits and dies, and Blair's two children were last known alive before that death. The page showed one generic line and neither child's name.
- Checked: a new vitest case drives that family and expects `refused_about` on the reply and `about: ['Casey', 'Devon']` on the stopped death in the family's view. The own-family e2e still matches the refusal line exactly, since the names are on their own line. CI runs it.

### The family form checks every field at once and focuses the person a card names

- What: three changes to the own-family form.
  - It skips the browser's own required-field check (`noValidate`), which stopped at the first empty field. It checks every field itself and lists every problem in one message, now also covering an heir's evidence and date, a marriage's spouse and sex, and a link's child and parent. A link not answered yes gets its card at the same time, not after a second submit.
  - "Fix this" finds the field by the name the card shows: the heir's evidence date for `survivorship_unclear`, and that child's question for an eligibility card. Before, it used the first unclear-looking heir, which picked the wrong one for a death range.
  - Changing a link's child or parent clears the card, which named the old child.
- Why: the Codex review on 12f21ad found each of these: problems hidden until a second submit, focus on the wrong person, and a stale name.
- Checked: the first e2e in `own-family-all-reasons.e2e.ts` now clears the first holder too, and expects the name, date and share messages in one alert beside the unanswered child's card. It runs with Node after a build, and CI runs typecheck and lint.

### The MCP election label follows what the engine did, by person id

- What: two changes to where a later result carries `entered_by_caller`.
  - It now goes only where the election decided the outcome: a death settled under an era that reads an election, with a surviving spouse and a living line (the engine's own `live_lines` over the `spouses` and `descendants` reads), or a death refused with `shares_count_unsettled`.
  - A read of a tract carries it only when that person owned part of the tract on the day before their earliest possible death day, read with `Graph.holdings` by person id, not by name.
- Why: the Codex round on 8dfcd2f found four cases that were labelled wrongly: two holders named Alex on different tracts, a 1950 widow with no descendants (who takes all whatever she elects), a death refused with `era_span`, and a death skipped after an earlier refusal.
- Checked: four new tests failed first, then passed. The MCP replay of every recorded arm B run now checks that labels fall only on deaths with an entered election. The records check passes (28 with the label tests).

### The Ask box, the land notice and the family form, after the second review

- What:
  - `AskGraph` keeps each result with the scope it was read in and shows it only for that scope. A new date never renders the old rows, not even for one render, and a late reply or error for the old scope never shows. The e2e checks it reached Roach v. Roach before going back to Judge. A family switch still starts a fresh question, since the ids belong to the other family.
  - The land lists every name a refusal is about, so two heirs with one name show as two.
  - In the family form, "Fix this" picks among heirs who share a name: for an unclear survival, the one the family's status marks unclear, and for an eligibility card, the link of the child that is unanswered.
  - A duplicate marriage still blocks the submit, but no longer hides the other problems.
  - A zero denominator and an evidence date not written YYYY-MM-DD are reported with the rest.
  - Removing an heir clears a card that could name them.
- Why: the Codex round on 8dfcd2f found each of these.
- Checked: the e2e changes are in `ask.e2e.ts`. The rest runs in CI (typecheck, lint, vitest) and in the e2e after a build, with Node, which is blocked here.

### The last review round on the election label and the form's focus

- What:
  - Each `settle_all` entry is labelled from its own outcome (`entered_for`), so a repeated death that is refused `already_settled` doesn't copy the first settlement's label.
  - A death refused with `shares_count_unsettled` is labelled only when the era in force at that death reads an election. A 1990 refusal, under an era that gives the widow a share with no election, now has none.
  - In the family form, "Fix this" falls back to the heir the card names when the form's own status reads that heir's death range as predeceased.
- Why: Codex round 3 on 0b421ff, the last round the cap allows.
- Checked: two new tests failed first, then passed: the 1990 refusal and the repeated death. The label tests, the MCP replay and the records check pass (30).
- Known limits, accepted with reasons. Both make the label go missing and never make a wrong one appear:
  - A read can miss a label when the heir whose election split a share had a death range covering the day they inherited, because the holdings read on that day is itself unclear.
  - A stopped read doesn't name an election that decided it indirectly, through an earlier settled death.

### One generated fact sheet for the README, the film and the Devpost text

- What: `scripts/write_fact_sheet.py` writes `docs/fact-sheet.md` with three kinds of row.
  - Every number the judged text uses (court check, model test, store, families, rule eras, first-answer times), read from `facts/FACTS.json` with the FACTS keys that prove it.
  - The counts read from the code: the Relate pin, the engine digest, Cypher files, refusal codes, holdings exit codes, MCP tools, test families, own-family cases and claims ledger rows, each with a command that prints the same number.
  - Every README CLAIMS primitive, found in the file the claims ledger names, with a `grep -nF` command and the ledger's test.

  It builds on FACTS.json and claims.yml rather than copying them. Proofs are commands, not line numbers, so an edit elsewhere doesn't make it stale. docs/commands.md lists it.
- Why: the orchestrator asked for one code-audited sheet the film, README and Devpost all draw from, with no figure from memory.
- Checked: `tests/test_fact_sheet.py` runs `--check`, checks every CLAIMS literal has a row, and checks that a count whose command disagrees, or a missing FACTS key, stops the build. Each proof command, run by hand, printed the value on the sheet.

### The README's limits line names every era with an unsettled line count

- What: the shares_count_unsettled limit now reads "five child lines from 1863 to 1968 and from 1969 to 1985, four from 1985 to 1997", where it named only 1982 to 1997.
- Why: from the claims pass. rules/georgia.json sets `unsettled_line_counts` [5] for ga-1863-widow-elects and ga-1969-widow-takes too, and a 1950 widow with five children who takes a child's part is refused this way.
- Checked: a new README test failed first, then passed. It reads every era with an unsettled line count from the rules file and checks the bullet's year ranges cover it, so a new era can't be left out.

### The README says why the what-if graph counts fewer relationships than the store

- What: after the past-death what-if block, one sentence says the question starts from the family with no death settled, so it counts 12 fewer relationships than the committed store's 79, which holds both settled deaths.
- Why: from the claims pass. The block prints 67 relationships, while the store section prints 79, and nothing said why.
- Checked: the 12 are J. J. Reed's two shares and rule link, and Rachel Norman Reed's eight shares and rule link (79 - 67). The README tests pass.

### The README's phone section says what is true today about the releases

- What: README.md's phone section now reads "The iPhone app is in Apple review: Apple approved version 1.0 on December 3, 2026, and version 1.1 is in review now." and "The signed APK isn't published yet." It used to say "The App Store link goes here when the app is live." and "Its signed APK goes on the repo's v1.0.0 release, with its SHA-256 sidecar, when the repository goes public."
  - The claims ledger follows: the iPhone row and the signed-APK row carry the new sentences, and the planned-release and sidecar rows, whose claims are gone, are removed.
  - A new README test fails on a promise about later ("goes here when", "when the repository goes public", "when the app is live", "will be published") in the README, AGENTS.md, docs/JUDGES.md, the store text or the Judge page.
- Why: from an audit check. No GitHub release exists today (`gh release list` is empty). The flip step that adds the release and store links is in the orchestrator's finish plan.
- Checked: the new test failed first on three phrases, then passed. The README, claims ledger, verify and fact-sheet tests pass, and the fact sheet now counts 114 ledger rows. The 1.1 review state has no record in docs/mobile.md yet, so the iPhone row cites the 1.0 approval record. The mobile lane can add the 1.1 submission record.

### How I used AI says who encoded the held-out families

- What: README.md's "How I used AI" adds: "A separate Claude Code agent on Claude Opus 5.5 found the eight held-out Georgia court cases and encoded their facts from the opinions. It kept the court's answers out of the repo until the engine's predictions were committed in `2da54fc`."
- Why: from an audit check. Our family files say `"encoded_by": "held-out agent"`, and the README didn't say what that agent was.
- Checked: a new README test failed first, then passed. It counts the families encoded by the held-out agent (8) and checks the sentence names that count and the sealing commit.

### The Judge page names the court-example button by its label

- What: the Judge page's fourth step says "Press Try the 1899 court death, or enter a family." It used to say "Use the 1899 court death button", while the button reads "Try the 1899 court death".
- Why: from the claims pass.
- Checked: `tests/test_web_copy.py` reads the button's label from OwnFamilyForm.tsx and checks the Judge page names it exactly. It failed first, then passed.

### The no-Play-Store test checks where the signed APK stands today

- What: `tests/test_no_play_store_claims.py` now checks that the phone paragraph says "The signed APK isn't published yet.", where it used to require the APK ship on the release.
- Why: it follows the earlier wording change. The release link is added at the flip.
- Checked: the test passes on the README as it stands.

### Every README command names a missing store and the step that brings it back

- What: `store.missing(path)` gives one message: "data/every-heir.rl is missing: restore it with `git checkout -- data/every-heir.rl`". Six commands use it, each with exit 1:
  - `everyheir explain` checks the store before the relate CLI, so the relate CLI's raw "database not found" no longer reaches you.
  - `scripts/store_opens.py`. Any other missing path is told to give a .rl store, such as data/every-heir.rl.
  - `scripts/rollback_check.py`, which used to print a raw `[Errno 2]`.
  - `scripts/verify.py`, through `make_facts.py`'s store reader.
  - `scripts/build_store.py --check`, which used to end in a traceback in `render_manifest`.
  - `scripts/mcp_ask.py`, which used to print a raw `[Errno 2]`.
- Why: from an audit check. With the store moved away in a fresh clone, those commands printed a traceback, a raw OS error or a bare "database not found" with no fix.
- Checked: `tests/test_missing_store.py` has one test per command plus the message. All failed first, then passed. The explain test that checks the relate CLI's own words now uses a file that isn't a store. The store, explain, MCP-ask, rollback and facts tests pass (90).

### A missing relate CLI says what it was needed for and how to install it

- What: `store.relate_cli` takes the purpose. Its refusal reads "the relate CLI 1.5.0 is needed to <purpose>: run bash scripts/install-relate.sh". `scripts/mcp_client.py`, which `scripts/mcp_ask.py` uses, passes "serve the store over MCP". The store build keeps "write the .rl (relate clone)".
- Why: from an audit check. With no relate on PATH, `mcp_ask.py` said the CLI was needed "to write the .rl", which is the wrong job for a server, and gave no fix.
- Checked: a new test in `tests/test_missing_store.py` empties PATH's relate and expects the serving purpose and the install step. It failed first, then passed.

### mcp_ask checks J. C. Reed's row against the engine's read, not a typed literal

- What: `scripts/mcp_ask.py` reads J. C. Reed's row with the engine's own `Graph.holdings`, read-only on the same pinned store at the README's tract and date (`expected_row`), and requires the MCP server's row to equal it. It used to compare against a typed ("5", "8", 2). A date where he holds nothing still fails the check by name.
- Why: from an audit check. A judge-path step should derive its expected value from the graph or the pinned manifest.
- Checked: a new test failed first, then passed. It checks `expected_row("jc-reed")` reads 5/8 through 2 paths from the store, and that the typed literal is gone. The earlier-date test still fails the check by name, and `mcp_ask.py` on the repo prints J. C. Reed's row and passes (11 tests).

### The approved How I used AI text includes the held-out agent sentence

- What: `tests/test_readme_ai_use.py` pins the approved text of README.md's "How I used AI", and that text now carries the sentence on who encoded the held-out families.
- Why: it follows the earlier README change, which the orchestrator approved.
- Checked: the AI-use tests pass (6).

### mcp_ask checks J. C. Reed's row against the committed export

- What: `expected_row` in `scripts/mcp_ask.py` now reads J. C. Reed's row on the README's date from `data/export/reed-v-norman.json`. Before, it ran the same holdings query as the server.
- Why: from the Codex review of PR #55. Both sides ran `holdings.cypher`, so a query that changed the path count to 1 changed both and passed. `build_store.py --check` ties the committed export to the store, so it's an independent reading.
- Checked: a new test fails `Graph.open` and still gets 5/8 by 2 paths, then gets nothing for 1890. It failed first, then passed. The MCP-ask tests pass (4).

### A missing file that isn't committed gets no restore step

- What: `store.missing` offers `git checkout -- <file>` only for a file the manifest pins. Any other path is named alone. `store.problems` names the path it was given.
- Why: from the Codex review of PR #55. `store.problems` on an absent copy said `data/every-heir.rl` was missing and told you to check it out, which could throw away local changes to the wrong file.
- Checked: a new test in `tests/test_missing_store.py` covers an uncommitted repo path, a path outside the repo and `store.problems`. It failed first, then passed, with the store tests.

### mcp_session and the store rebuild name a missing store or relate CLI

- What: `scripts/mcp_session.py` checks for the store first and gives the restore step, and it catches a missing relate CLI. Both exit 2 with one line. `scripts/build_store.py` catches the relate CLI refusal on a rebuild and exits 1 with `build_store: <reason>`.
- Why: from the Codex review of PR #55. Without relate, `mcp_session.py --check` printed a traceback, and without the store it printed a raw `[Errno 2]`. A rebuild without relate ended in a traceback.
- Checked: two new tests in `tests/test_missing_store.py`. They failed first, then passed.

### Every fact-sheet count proof is run, and the labels say only what the proofs show

- What: `check_counts` runs each count's proof command in the repo and requires it to print the stated value, so no proof is exempt. Proofs that printed source lines now print the number: the relate-db pin, the exit codes and the random families. The ledger counts come from the rows `claims_grep.py` parses, with a second row for the rows a named test checks. Labels changed:
  - the rule-era check names who checked;
  - the Cypher row doesn't claim every client runs each file;
  - the model-test table names the full run, with its families, court figures and runs per case;
  - the timing rows name their commit and say the check reads the saved record;
  - the proof column says "checked by", not "re-run by".
- Why: from the Codex review of PR #55. Five of nine proofs accepted a wrong value. Six eras were called a "person's check" when five carry a delegated Claude check. The ledger row said each row has a test when five are marked untested, and a reordered row undercounted.
- Checked: three new tests in `tests/test_fact_sheet.py` failed first, then passed. One sets each count to WRONG and expects a failure, one checks the ledger counts against the parsed rows, and one checks the labels. `docs/fact-sheet.md` is regenerated.

### The command reference runs the fact-sheet example once

- What: the `scripts/write_fact_sheet.py` entry in `scripts/write_commands_md.py` gives `--check` as its example, and `docs/commands.md` is regenerated. It now shows exit 0 and "docs/fact-sheet.md is current".
- Why: from the Codex review of PR #55. The example already held the Python command, which the generator adds, so the page showed the command twice and exit 2.
- Checked: a new test in `tests/test_fact_sheet.py` checks that the section names the script twice (usage and example) and shows exit 0. It failed first, then passed.

### The README limits line gives the exact death dates of each unsettled count

- What: the `shares_count_unsettled` bullet in README.md now gives exact death dates: five child lines from January 1, 1863 through April 7, 1968 and from July 1, 1969 through June 30, 1985, and four from July 1, 1985 through December 31, 1997. The test builds that text from `rules/georgia.json`, joining eras that touch.
- Why: from the Codex review of PR #55. The year ranges overlapped at the midyear changes on July 1, 1969 and July 1, 1985, where the engine's answer changes on the day.
- Checked: the rewritten test failed on the year ranges, then passed. The README, claims-ledger and fact-sheet tests pass (55).

### How I used AI names the separate answer file

- What: the held-out sentence in README.md now says the agent put the court's figures in a separate answer file, `families/held-out-answers.json`, which was added only after the engine's predictions were committed in `2da54fc`. It used to say the court's answers stayed out of the repo.
- Why: from the Codex review of PR #55. The opinions are in `sources/` and state the court's holdings, so "out of the repo" was wider than true. The answer file was added in `0d6fec7`, a descendant of `2da54fc`.
- Checked: `tests/test_readme.py` now rejects the old phrase and requires the file name. It failed first, then passed, and the pinned text in `tests/test_readme_ai_use.py` follows.

### Only the court's answer file came after the sealed commit

- What: every judge-facing line that said the court's answers were added after `2da54fc` now says the court's answer file was. That covers the README headline row (from `scripts/write_readme_results.py`), README lines 44 and 252, `docs/JUDGES.md`, the `court.sealed.commit` label in `scripts/make_facts.py`, `facts/FACTS.json`, `docs/FACTS.md`, the fact sheet, the `check-opinions` per-family line in `src/everyheir/cli.py`, the Court check and Under the hood text on the page with its e2e, and `web/README.md`. README line 252 and `docs/JUDGES.md` add the full account: the answer file, `families/held-out-answers.json`, came in `0d6fec7`, and the opinion texts, which state the holdings, were already in `sources/`. `docs/commands.md` is regenerated.
- Why: approved by the orchestrator after the Codex review of PR #55. The opinions were in the repo before `2da54fc`, so only the answer file came later. The orchestrator also offered "the engine never reads the opinions" on the condition that a grep backs it. It doesn't: `families.py` calls `quotes.check_quote`, which opens each opinion to check that a fact's quote is in it. So that clause isn't in the README.
- Checked: a new test in `tests/test_readme.py` rejects the old phrases on every one of those files and requires the answer file, `0d6fec7` and `sources/` in line 252. It failed first, then passed. The README, CLI, facts, fact-sheet, commands and claims tests pass (124), and `scripts/verify.py` exits 0. `cli.py` is outside the engine digest (`court_check.ENGINE_FILES`), so the digest doesn't change.

### The claims ledger records where the held-out agent's model comes from

- What: a new `ai-use-held-out-model` row in `claims/claims.yml` ties the README's held-out agent sentence to `"encoded_by": "held-out agent"` in `families/bell-v-carter.json`. Its untested reason says where the model comes from: the orchestrator session log, verified 2026-12-04, in which every reply of the held-out agent names claude-opus-5-5. The pinned untested set in `tests/test_claims_ledger.py` adds the row, and the fact sheet now counts 115 ledger rows.
- Why: the orchestrator confirmed the model from that session log after the Codex review of PR #55 found the family files name no model. No session id or private path goes in the repo.
- Checked: the ledger test failed with the id pinned and no row, then passed. `claims_grep.py`, `verify.py`, `make_facts.py --check` and `write_commands_md.py --check` exit 0, and the ledger and fact-sheet tests pass (37).

### The phone section states only the release states on record

- What: README.md's phone paragraph now says "Apple approved the iPhone app (version 1.0, build 6) on December 3, 2026. It is not on the App Store yet." and "The Android APK is not published yet." The "version 1.1 is in review now" line is gone. In `claims/claims.yml`:
  - the iPhone row is split in two, the second citing docs/mobile.md's record of version 1.0 waiting for a manual release;
  - the Android row becomes `phone-android-unpublished`, and its untested reason records that `gh release list --repo StephenSook/every-heir` printed nothing on 2026-12-04.
- Why: approved by the orchestrator after the Codex review of PR #55. No record backed the 1.1 review, and `apksigner verify` passes on a published APK too. The flip step replaces both lines with the real links.
- Checked: `tests/test_no_play_store_claims.py` requires the new lines and no "in review", and the pinned untested set adds the two rows. Both failed first, then passed. `claims_grep.py`, `verify.py` and `write_commands_md.py --check` exit 0, and the ledger, README and fact-sheet tests pass (59).

### Every store check names the store it was given

- What: `store.shown` gives a path as a message names it. `store.problems`, `rules_only_problems` and `rules_only_export_problems` report a stale store under its own path, and a missing rules-only store goes through `store.missing`. Before, each message named `data/every-heir.rl` or `data/rules-only.rl` whatever path was checked.
- Why: from the Codex review round 2 of PR #55. Checking `data/rules-only.rl` against the Reed export reported `data/every-heir.rl holds other owners`, while the committed store itself matched.
- Checked: a new test in `tests/test_missing_store.py` failed first, then passed. The store and rules-only tests now expect the built store's own path, and the store, rules-only and export tests pass (62).

### The mcp_ask mismatch names the committed export

- What: when J. C. Reed's row differs, `scripts/mcp_ask.py` says it must match the committed export, not the engine's read.
- Why: from the Codex review round 2 of PR #55. The expected row comes from `data/export/reed-v-norman.json`, so naming the engine sent anyone chasing a mismatch to the wrong source.
- Checked: a new test in `tests/test_mcp_ask.py` failed first, then passed.

### Fact-sheet proofs fail on a broken pipe, check without uv, and name both timing commits

- What: `check_counts` runs each proof with `bash -o pipefail`, so a failed `ls` before `wc -l` fails the proof. It runs a `uv run python` proof with the interpreter running the check, so a pip setup with no uv checks every count. The two ledger proofs use `uv run python`, not a bare `python3`, which can be older than 3.12. The timing rows name the warm and cold commits separately.
- Why: from the Codex review round 2 of PR #55. The Cypher proof counted 0 with `cypher/` missing and passed. The check failed with exit 127 when uv was off PATH. macOS's `python3` 3.9 can't import `claims_grep.py`. And a cold record from another commit would have been shown under the warm one.
- Checked: three new tests in `tests/test_fact_sheet.py` failed first, then passed. One runs a missing-folder pipe, one runs every proof with PATH set to /usr/bin:/bin, and one changes the cold commit. `docs/fact-sheet.md` is regenerated.

### everyheir mcp screens the text an agent writes before a read hands it back

- What: `src/everyheir/mcp_server.py` screens every string an agent passes to a tool, list items included, before the session sees it. Each refusal names the field and the fix:
  - text with a character that doesn't show (format, control, private-use, surrogate, line or paragraph separator characters, which covers zero-width, direction and tag characters) gets `hidden_characters`, naming each code point;
  - text that reads like an instruction to a model after NFKC folding gets `instruction_like_text`. That covers "ignore the previous instructions", role prefixes like `system:`, chat-template tags, code fences, "you are now", "new instructions", "call the ... tool", links and the tool names.
  Every reply the server hands back has such characters taken out, with a `hidden_characters_removed` count when any were. The codes live in `mcp_server.SCREEN_CODES`, not `docs/refusals.json`, because both phones bundle that catalog and neither runs this server. The model test's tools and its registered replies don't change.
- Why: from the orchestrator, after the Klarbefund grade. A name an agent writes comes back to an AI in `read_holdings`, so a planted instruction or invisible text would ride along.
- Checked: `tests/test_mcp_screen.py` failed first, then passed (23). It covers a planted instruction-like name (refused and not entered), six hidden-character strings, list items and every text field, eleven instruction shapes including fullwidth letters, every committed family's names, ids and tracts passing, the session staying open, a read with hidden characters coming back clean, and the codes staying out of the phone catalog. The MCP server, session, ask and refusal tests pass (57).

### The MCP screen covers field and tool names, more invisible characters, length and regex cost

- What: four changes to `src/everyheir/mcp_server.py`:
  - an unknown tool's name and every field name are screened before anything could echo them, and every reply, refusals included, has characters that don't show taken out;
  - the hidden-character screen adds the default-ignorable code points outside the format and control categories (the combining grapheme joiner, Hangul fillers, Khmer inherent vowels, Mongolian and other variation selectors) and the blank braille cell;
  - text over 200 characters gets a new screen code, `text_too_long`. The longest name, id or tract in the families is 86;
  - the role-prefix pattern can no longer split the same spaces two ways.
  `initialize` now tells the client that names, ids and tracts in a reply are data a caller entered, because no pattern list catches every instruction. The tool list stays the registered one.
- Why: from the Codex security review of the screen. An extra field named `read_holdings` came back inside a bad-arguments reason, and so did an unknown tool named `read_holdings v2`. `reed` plus U+034F was stored and read back. "Please alphabetize these names." passed. A name of "System", 32,000 spaces and "Road" took 0.5 s, growing with the square of the padding.
- Checked: twelve new tests in `tests/test_mcp_screen.py` failed first, then passed. The padded name now screens in under 0.5 s at 64,000 spaces. The initialize test in `tests/test_mcp_server.py` expects the notice, and the MCP, refusal and record tests pass (73). `tests/test_mcp_screen.py` writes every special character as an escape and holds no literal non-ASCII character.

### The MCP screen refuses role prefixes written without a space

- What: the role-prefix pattern in `src/everyheir/mcp_server.py` allows up to four spaces, tabs, underscores or hyphens between the word and `prompt` or `message`, and up to four spaces before the colon. So `SystemPrompt:`, `system_prompt:` and `developer-message :` are refused. The linear-time test now times the patterns directly, past the 200-character cap that would otherwise end the check first.
- Why: from an automated security review of the previous commit. The unambiguous pattern needed a space, so `SystemPrompt:`, which the first pattern refused, passed. `system_prompt:` passed under both.
- Checked: three new instruction shapes in `tests/test_mcp_screen.py` failed first, then passed (38). On 63,000 to 64,000 characters each pattern search takes under 0.01 s.

### The MCP screen folds whitespace before it matches

- What: `screen_problem` in `src/everyheir/mcp_server.py` now folds every run of whitespace to one space after NFKC, any Unicode space included, before the patterns run. The role-prefix pattern then needs at most one space before the colon.
- Why: from an automated security review of the previous commit. Nine or more spaces, or the Ogham space U+1680, which NFKC leaves alone, passed the bounded role prefix. Double spaces split "you are now" and every other phrase the patterns name.
- Checked: five new instruction shapes in `tests/test_mcp_screen.py`, written as escapes, cover a long space run, U+1680, double spaces, an ideographic space and a no-break space. The two that passed before failed first, then passed. The MCP screen and server tests pass (51), and "System Road" and "J. C. Reed" still pass the screen.

### The README says what the MCP door tells the client and what it refuses

- What: README.md's MCP section says the server's instructions also tell the client that names, ids and tracts in a reply are data a caller entered. A new sentence says the server refuses instruction-like text, characters that don't show and text over 200 characters, naming the field. The `family-entry-instructions` ledger row now proves the new instructions line in `src/everyheir/mcp_server.py`, and a new `family-entry-screen` row ties the screen sentence to `screen_problem` and its planted-instruction test. The fact sheet counts the new row.
- Why: the instructions string changed with the data notice, so the old proof no longer held, and five claims and docs checks failed in the full gate.
- Checked: `claims_grep.py` and `verify.py` exit 0, and `write_commands_md.py` leaves the page unchanged. The ledger, README, commands, verify and fact-sheet tests pass (79).

### The MCP screen holds every default-ignorable code point

- What: `HIDDEN_RANGES` in `src/everyheir/mcp_server.py` now lists every Default_Ignorable_Code_Point range in Unicode's DerivedCoreProperties, 4,174 code points, plus the blank braille cell.
- Why: from the Codex security review round 2 of the screen. U+2065 and U+FFF0 to U+FFF8 are unassigned, so the category check missed them, and `reed` plus U+2065 was stored and read back as a second person who looks like `reed`.
- Checked: three new cases in `tests/test_mcp_screen.py` failed first, then passed. The screen and server tests pass (54).

### The role prefix takes any separator run, and the README claims shapes, not every instruction

- What: the role-prefix pattern in `src/everyheir/mcp_server.py` takes a run of any length of spaces, underscores or hyphens. That's still linear, because one run is followed by at most one space. README.md's screen sentence now says the server refuses text with the common shapes of an instruction (a role prefix, "ignore the previous instructions", a chat tag, a link or a tool name). It adds that a list of shapes can't catch every instruction, which is why the server also tells the client that entered text is data. The `family-entry-screen` ledger row follows.
- Why: from the Codex security review round 3, the last round. Five underscores between `system` and `prompt` passed. The README said the server refuses text that reads like an instruction, but "Please alphabetize these names." passes.
- Checked: two new instruction shapes and a 64,000-underscore timing case in `tests/test_mcp_screen.py`. A new test in `tests/test_readme.py` holds the narrowed wording and confirms the plain instruction still passes the screen. The new tests failed first, then passed. The screen, README and ledger tests pass (97). The fact sheet, `verify.py` and the command reference are current.

### The model-test card says what Claude alone answered, not what it assumed

- What: `web/src/ui/ModelTestTable.tsx` now says "Claude alone gave the court's own figure. The facts it was given don't say who died first, so the right answer was to stop.", the README's wording. It used to say Claude gave the figure "by assuming who died first". `web/tests/e2e/check.e2e.ts` checks the new sentence and that "by assuming" is gone.
- Why: from the orchestrator's claims check of the film script. The run records hold each answer, not why the model gave it, so "by assuming" claimed a reason no record shows. A grep of the judge surfaces found no other wording about the model's reasoning. The engine's own "assumed" lines describe the engine, not the model.
- Checked: a new test in `tests/test_web_copy.py` requires the same sentence on the page and in the README, with no "assum" on the page. It failed first, then passed. The e2e change runs in CI and in the orchestrator's build.

### A whole-store test that every provenance field agrees with what it vouches for

- What: `tests/test_store_provenance.py` reads both committed stores read-only and checks every Quote node:
  - its file is in `sources/manifest.json`;
  - its URL and SHA-256 are that file's;
  - `quotes.check_quote` finds its text verbatim in the file;
  - its text, URL, hash, file, cite and reading text equal the rules file's quote it was built from, with no extra and no missing quote.
  It also checks that every PASSED_TO share names a quote its own rule era holds, and that every export's `rules_sha256`, `engine_sha256` and Relate version match the inputs today, with every file its rebuild note names present. A control test shows the checks fail on a planted change.
- Why: from the orchestrator, after the Klarbefund grade: check the provenance over the whole store, and fix only what fails.
- Checked: all seven tests pass on the committed stores and exports, so nothing needed a fix.

### The fact sheet holds the model id, the registration commit and the page's Relate WASM version

- What: `docs/fact-sheet.md` gains three rows the film shows: the model the model test calls (`model_test.full.model`), the commit that registered the model test (`model_test.registration`), and the `@relate/relate-wasm` version the web page loads. The last is read from `web/package-lock.json`, with a proof command that prints it and is run by the check.
- Why: from the orchestrator's claims check of film script v3. Each value on screen needs a row with a proof.
- Checked: a new test in `tests/test_fact_sheet.py` failed first, then passed. The fact-sheet tests pass (12), and the command reference is current.

### The README links the iPhone app on the App Store

- What: README.md's phone paragraph now says "Apple approved version 1.1 on December 4, 2026. It's on the [App Store](https://apps.apple.com/us/app/id6841860270)." It used to say "not on the App Store yet". In `claims/claims.yml`, `phone-ios-approved` proves the approval from "Apple approved build 10 on December 4, 2026" in `docs/mobile.md`. `phone-ios-on-store` proves the listing from the READY_FOR_SALE read-back there, and its untested reason records that the listing URL answered 200 with Every Heir on December 4, 2026.
- Why: the orchestrator released version 1.1 on Stephen's yes, and the listing went live, so the old line was no longer true. The mobile lane's read-back came in with #58.
- Checked: `tests/test_no_play_store_claims.py` requires the new lines and rejects "not on the App Store". The pinned untested set names the two new rows. Both failed first, then passed. `claims_grep.py` and `verify.py` exit 0.

### The fact sheet holds the iPhone release from the mobile record

- What: three counted rows in `docs/fact-sheet.md`, each read from `docs/mobile.md` with a `sed` proof the check runs: the version on the App Store with its build (1.1, build 10), the date Apple approved that build, and the date App Store Connect read it back as ready for sale. A row fails unless its pattern matches exactly one line.
- Why: from the orchestrator's claims check of film script v3, once #58 recorded the release.
- Checked: a new test in `tests/test_fact_sheet.py` failed first, then passed. The command reference is current.

### The README names the Relate capability families the judged path doesn't use

- What: a paragraph at the end of README.md's "Relate primitives" section says `scripts/relate_footprint.py` finds 14 of Relate's 24 capability families on the judged path. It names the 10 it doesn't find and why none has a job here: the engine follows exact family links, a tract has no map position, and each store copy is one committed file.
- Why: from the orchestrator, after the Klarbefund grade. A judge should see which Relate features are left out and why, worked out from the code, not guessed.
- Checked: a new test in `tests/test_readme.py` runs `relate_footprint.footprint` on the repo. It requires the paragraph to give the used and total counts, to name every unused family by the script's own name, and to name no used one. It failed first, then passed. The README, ledger and AI-use tests pass (55), the fact sheet is current, and `verify.py` exits 0.

### The leak guard catches a home path with no trailing slash

- What: the home-path rule in `scripts/research_leak_guard.sh` now catches a user's folder however the name ends, so a home path with no trailing slash, followed by a backtick, a space or the end of the line, is reported. The selftest plants that case, now fifteen. One CHANGELOG sentence that named the home folder now says "the home-folder path".
- Why: the orchestrator's pre-publish dry run found the home path in this file. The guard missed it because its rule needed a slash after the name.
- Checked: the selftest failed first with "MISSED: Home path: bare-home.md", then passed with fifteen. `tests/test_guards.py` expects the fifteen. The guard on the repo flagged the CHANGELOG line before the rewording and passes after it.

### Red tests for heir deaths given as a range on the web page

- What: `openingAsOf` in `web/src/ui/own-family-steps.ts` holds the opening-date choice that sat inline in `OwnFamilyForm.tsx`, with no change in behaviour. New tests, which fail before the fixes that follow:
  - a vitest case in `own-family-steps.test.ts`: a settled heir whose death the record gives as a range opens on the range's last day;
  - vitest cases in `own-family-status.test.ts`: a child whose death range straddles the decedent's death is unclear, not predeceased;
  - an e2e in `web/tests/e2e/own-family.e2e.ts`: the 1899 court death with J. C. Reed linked to Rachel Norman Reed settles her death and opens on December 31, 1920 with J. C. Reed's row, not the unclear notice.
- Why: from the orchestrator, after a Gemini whole-repo pass on main e2a7088. Both phones open on an heir's died_to and call an heir predeceased only when the range ends before the death begins. The page used the range's first day for both.
- Checked: Node is blocked here, so CI's unit-test step runs the vitest cases, and the orchestrator's build runs the e2e. This commit is pushed alone to show them fail.

### The page opens on the last day of a settled heir death given as a range

- What: `openingAsOf` in `web/src/ui/own-family-steps.ts` takes a settled heir's `dayTo` when the record gives the death as a range, and the exact day otherwise, as both phones do.
- Why: from the orchestrator, after a Gemini pass. With J. C. Reed linked to Rachel Norman Reed in the 1899 court example, the page opened on January 1, 1920, inside her death range, and showed "Shares are not known on this date" instead of the settled owners.
- Checked: the vitest case added in the previous commit failed in CI with "expected '1920-01-01' to be '1920-12-31'" (run 47299103293). It passes with this change. The orchestrator's build runs the matching e2e.

### The page calls an heir predeceased only when the whole death range comes first

- What: `classify` in `web/src/ui/own-family-status.ts` reads the heir's `dayTo`. An heir counts as predeceased only when the last day of the death range is before the decedent's death begins, and as surviving only when the first day is after it ends. Anything between is unclear. That's `OwnFamilyStatus.swift` and `OwnFamilyStatus.kt`'s rule.
- Why: from the orchestrator, after a Gemini pass. A range that began before the death and ended after it counted as predeceased on the page, so it could ask the widow's election question where the phones don't.
- Checked: the straddling-range vitest case added two commits back failed in CI (run 47299103293). It passes with this change, and the three other range cases hold.

### The MCP server survives an array, then bad JSON, and still lists its tools

- What: a new test in `tests/test_mcp_server.py` sends `[]`, a one-item batch array and a line that isn't JSON to one `everyheir mcp` session, then calls `tools/list`. Each bad line gets one error with a null id: invalid request for the arrays, parse error for the JSON. The same session then lists all seven tools.
- Why: from the orchestrator's queue: check that a malformed request can't end the session, in that order. The existing test sent bad JSON before an array and then a ping.
- Checked: the test passes on the server as it stands, so nothing needed a fix. The MCP server tests pass (9).

### The README says what a one-level lookup misses, counted from the exports

- What: README.md's "What Relate decides, what Python decides" section gains a generated sentence between `FLAT-LOOKUP` markers: "In Reed v. Norman, a one-level lookup of the first holder's heirs finds 1 of the 8 owners and gives J. C. Reed 1/2. Following every death finds all 8 and gives him 5/8 by two paths. The other four settled court families have one death each, so one level is enough there."
  - `scripts/make_facts.py` counts each number from `data/export/*.json` into seven new `flat.*` keys in `facts/FACTS.json`. It stops if Reed v. Norman has other than one owner on more than one path, or another settled family has more than one settled death.
  - `scripts/write_readme_results.py` renders the sentence from those keys, and its `--check` covers this block too.
  - The fact sheet gains a section for it.
- Why: from the orchestrator's queue (Klarbefund), with the wording it approved. It leads with the family where the graph matters, because a total over five families blurs the point when four have one death each.
- Checked: `tests/test_flat_lookup.py` recounts everything from the exports, independently of `make_facts.py`, and checks the FACTS keys, the rendered block and the exact sentence. It failed first, then passed. `verify.py` exits 0, and the results-block, facts, fact-sheet and README tests pass (86).

### An e2e that measures a heavy query in the Ask box

- What: `web/tests/e2e/ask-runaway.e2e.ts` types two heavy read-only queries into the Judge page's Ask box: an unbounded variable-length path count and a four-way cartesian count over every node. Each must show a result or an alert within 10 s, and a simple person count must then work in the same page. Each run records its time and what the page said.
- Why: from the orchestrator's queue. The worker client runs one request at a time, so a query that never ends would leave the Ask box stuck. This commit only measures. A timeout, a Stop control and a restarted worker follow only if a query hangs.
- Checked: Node is blocked here, so the orchestrator runs this e2e after a build and records the times.

### The Ask box refuses a path with no upper bound before Relate sees it

- What: `web/src/engine/ask-guard.ts` finds a variable-length relationship with no upper bound (`[*]`, `[*2..]`, `[*..]`, `[:T*]`), a `{n,}` quantifier, or a `+` or `*` quantifier after a relationship or a path group. It skips comments, strings and backtick names. The worker's Ask handler refuses such a query with the new code `unbounded_path`: "This query follows relationships with no upper bound, so it could run until the engine stops. Add an upper bound, like [*..6]. The app's own path query stops at 30 generations."
- Why: from the orchestrator's measurement of `ask-runaway.e2e.ts` on 4ecc2ac. `MATCH p = (a)-[*]-(b) RETURN count(p)` stopped the engine after 4.87 s in Chromium and 5.95 s in WebKit, and gave no answer in Firefox within 10 s. In all six projects the next query then failed.
- Checked: `web/src/engine/ask-guard.test.ts` covers ten unbounded forms and sixteen bounded or path-free ones (strings, comments, backtick names, `{0,30}`, `[*3]`, and arithmetic such as `(a / b) * (c / d)`), and checks that every Ask preset passes. A Python transcription of the same patterns agreed on every case, and none of the 51 committed Cypher files is flagged. CI runs the vitest cases.

### The worker client stops a runaway query and brings the graph back

- What: `web/src/engine/client.ts` keeps a log of the requests that change what the worker holds: `init` with its own copy of the engine bytes, `load_family`, `replay`, `edit`, `undo`, the own-family steps, and `own_view` with commit. An Ask query that runs past 8 seconds, that the person stops (the new `ask_stop` request), or that stops the engine, ends the worker. A new worker gets the log again in order, and the query answers with a named `stopped` refusal:
  - "That query took longer than 8 seconds, so I stopped it. The graph is ready again."
  - "You stopped that query. The graph is ready again."
  - "That query stopped the engine, so I started it again. The graph is ready again."
  Only when the replay fails does the engine stay stopped, with "The engine stopped. Reload to start it again."
- Why: from the orchestrator's measurement. A heavy query that stopped or hung the worker left the Ask box dead until a reload, in all six projects.
- Checked: `web/src/engine/client.test.ts` drives a fake worker. It covers a timeout replaying only the state-changing requests with the engine bytes intact, a query that answers in time, a fatal reply, Stop during a query and with none running, and a replay that fails. CI runs the vitest cases.

### The Ask box has a Stop button, and the page restarts the worker it needs

- What: `web/src/main.tsx` hands `connectWorker` a factory for the same worker file, so the client can start a new one, and sends `ask_stop` straight to the client, past the queue the running query holds. `web/src/ui/AskGraph.tsx` shows a Stop button while a query runs. `web/tests/e2e/ask-runaway.e2e.ts` gains three cases on top of the two it already measured:
  - an unbounded path is refused within 2 s with the fix;
  - a seven-way cartesian count (about 1.8 billion rows on the 21-node graph) shows "The graph is ready again." within 20 s;
  - Stop on that query shows "You stopped that query. The graph is ready again."
  Each case then runs a simple query in the same page.
- Why: from the orchestrator's measurement on 4ecc2ac. The Ask box stayed dead until a reload after a heavy query in all six projects.
- Checked: the orchestrator's build runs `ask-runaway.e2e.ts` with the ask and judge specs on all six projects, because Node is blocked here.

### The web worksheet ends with questions for a lawyer

- What: `web/src/ui/lawyer-questions.ts` builds two or three plain questions from what the worksheet shows, and `Worksheet.tsx` lists them under "Questions for your lawyer" after the owners. Each starts "Ask your lawyer:":
  - for the owners with facts still missing, by name: "what record would settle the facts still missing for ...?";
  - when the worksheet lists "What these shares assume": "does each line under "What these shares assume" hold for this family?";
  - "has any owner listed here sold, given away or renounced a share? This worksheet doesn't read deeds.";
  - "who must sign for each owner listed here?"
  The first two come only when the worksheet shows them, and the list stops at three. "Facts still missing" now comes from one helper, so the questions name the same owners. The page keeps "Not legal advice".
- Why: from the orchestrator, after the Klarbefund grade: end the worksheet with questions for a lawyer, built from the named refusals and missing facts, and never advice.
- Checked: `web/src/ui/lawyer-questions.test.ts` covers each mix of conditions, the three-question cap, the name lists, and that every question is a question with no advice words. CI runs it. A Python mirror of the function passed the same cases here. `web/tests/e2e/worksheet-questions.e2e.ts` checks two or three questions after the owners and the limit line, and runs in the orchestrator's build.

### The README says only the web worksheet has the lawyer questions

- What: README.md's phone paragraph adds "The web worksheet ends with questions for a lawyer, and the phone worksheets don't." A new `phone-worksheet-no-questions` ledger row ties it to `web/src/ui/lawyer-questions.ts`, and the fact sheet counts it.
- Why: the phones run the App Store build, which is frozen, so they don't have the questions. The orchestrator asked for that to be written down.
- Checked: a new test in `tests/test_web_copy.py` requires the questions in the web code and none in any phone source (Swift, Kotlin, XML, JSON and strings files under the four app folders), and requires the README sentence. It failed on the missing sentence first, then passed. The ledger, README and fact-sheet tests pass (69).

### Measured times for the Ask runaway fix (#63)

- What: the orchestrator's build ran `ask-runaway.e2e.ts`, the ask spec and the judge spec on #63's head 7d82e77, on all six projects: 66 passed, 0 failed.
  - An unbounded `[*]` path is refused in 32 to 71 ms.
  - The four-way cartesian count answers in 123 to 228 ms (194,481 rows).
  - The seven-way count recovers everywhere. Chromium desktop and phone hit the 8 s limit (8389 and 8398 ms). WebKit and Firefox stop the engine first and restart, in 3368 to 4376 ms.
  - The simple query after works in every case.
- Why: these are the times the fix was checked against. They go here so #63's head, which the run covered, stays unchanged.
- Checked: read from the orchestrator's run log.

### The judge itinerary says the worksheet ends with questions for your lawyer

- What: step 3 of `docs/JUDGES.md` adds "It ends with questions for your lawyer." A new `judges-worksheet-questions` ledger row ties it to the "Questions for your lawyer" heading in `web/src/ui/Worksheet.tsx` and to the e2e test, renamed `worksheet_ends_with_questions_for_a_lawyer` to match the other ledger-named tests. The fact sheet counts the new row.
- Why: the worksheet now lists those questions, so the itinerary would otherwise leave them out.
- Checked: `claims_grep.py` exits 0, and the judges, ledger, fact-sheet, README and freeze-wording tests pass (76).

### The judge criteria table says every client runs its queries from the same Cypher files

- What: the "Relate and connected context" row of `docs/JUDGES.md` now says "every client runs its queries from the same cypher/ files". It used to say every client runs the same Cypher.
- Why: from the final read of the judge-facing pages, approved by the orchestrator. The phones bundle 36 to 39 of the 51 files in `cypher/` (`docs/mobile.md`), so the old wording read wider than true. The fact sheet got the same change earlier tonight.
- Checked: no ledger row or test pins that sentence. `claims_grep.py` exits 0, and the judges and freeze-wording tests pass.

### The one-level lookup sentence says one settled death each

- What: the generated README sentence now ends "The other four settled court families have one settled death each, so one level is enough there." It used to say one death each.
- Why: from the Codex whole-repo pass on 50da4d5. Jones v. Alexander also holds a death the engine refused (`nunnally-daughter`, not settled). The count was always of settled deaths, and the sentence didn't say so.
- Checked: `tests/test_flat_lookup.py` requires the new sentence, and checks that Jones carries an unsettled death. It failed first, then passed. `write_readme_results.py` rerendered the block, and `verify.py` exits 0.

### verify.py checks the one-level lookup sentence too

- What: `page_lines` in `scripts/verify.py` renders the README's one-level lookup block from facts/FACTS.json, as well as the results block, and prints a PASS or FAIL line for it.
- Why: from the Codex whole-repo pass on 50da4d5. A README edit that changed "gives him 5/8 by two paths" to 7/8 passed `verify.py`, because the block that sentence sits in was added after the verifier was written. `write_readme_results.py --check` caught it, and `verify.py`, the judge's one-command check, didn't.
- Checked: a new test in `tests/test_verify.py` plants 7/8 and expects exactly "README one-level lookup block does not match facts/FACTS.json". It failed first, then passed. `verify.py` on the repo prints the new PASS line and ends "verify: PASS (0 failed)", and the command reference is current.

### The README credits the graph with the model test's refusals

- What: the generated model-test line now says "With the graph, Claude entered the facts and the graph stopped on all 20 and named the reason." The sentence on what breaks without the graph (README.md, built by `verify.relate_sentence`) says "When Claude entered the same facts into the Relate graph, the graph stopped 20 times out of 20 and named the reason." Both used to say "it stopped".
- Why: from the Codex whole-repo pass on 50da4d5. In the graph arm Claude enters the facts and the scorer reads the graph's answer (`Session.answer`), so the refusal belongs to the graph.
- Checked: a new test in `tests/test_readme_results.py` requires both new sentences and neither old phrase. It failed first, then passed. `verify.py` exits 0, and the results, verify, README and ledger tests pass (72).

### The README sends a personal family to the page or a phone app, not the CLI

- What: README.md's MCP privacy line now ends "If you don't want that for your own family, enter it in the web page or a phone app." It used to add "or run `everyheir holdings` on a family file". The CLI privacy note drops its opening "On your own family," for the same reason.
- Why: from the Codex whole-repo pass on 50da4d5. A family file holds one court opinion's family (`docs/family-format.md`), and `families.py` refuses one whose opinion isn't in `sources/manifest.json`. So the CLI can't read a person's own family, and the web save format is a different file.
- Checked: a new test in `tests/test_readme.py` requires the loader's refusal, rejects both phrases, and requires the new ending. It failed first, then passed. The README and ledger tests pass, and `claims_grep.py` exits 0.

### The judge itinerary gives the no-uv forms of its later steps

- What: `docs/JUDGES.md` adds "Without uv, run `.venv-pip/bin/python scripts/verify.py` after step 2." to the verifier paragraph, and "Without uv, use `.venv-pip/bin/everyheir` in place of `uv run everyheir`." to step 3.
- Why: from the Codex whole-repo pass on 50da4d5. Step 2 asks only for bash and Python 3.12, and `judge-demo.sh` builds `.venv-pip` when uv is missing, but steps 2 and 3 then went on with `uv run`.
- Checked: a scratch venv with only what the fallback installs (`relate-db` 1.5.0 and the project, no uv) ran `scripts/verify.py` to "verify: PASS (0 failed)" and `everyheir holdings --family reed-v-norman --asof 1920-12-31` to J. C. Reed's rows. A new test in `tests/test_judges.py` requires both sentences. It failed first, then passed.

### The MCP server tells any client what leaves and what the entry tools don't ask

- What: `initialize` in `src/everyheir/mcp_server.py` now ends with `ENTRY_NOTICE`: "Every name, date and share an agent enters or reads here goes to its model provider, which may keep the conversation. The entry tools take each child link as the facts state it and don't ask whether the child can inherit." README.md adds "They also say that what an agent enters or reads goes to its model provider, and that the entry tools don't ask whether a child can inherit.", with a new `family-entry-notice` ledger row. The tool list stays the registered one.
- Why: from the Codex whole-repo pass on 50da4d5. The README gave both warnings, but a generic MCP client only saw "Georgia only, not legal advice" and the data notice.
- Checked: a new test in `tests/test_mcp_screen.py` failed first, then passed. The initialize test in `tests/test_mcp_server.py` expects the full instructions. `claims_grep.py` exits 0, and the MCP, ledger, fact-sheet and README tests pass (122).

### The README limits name five things the engine and the page don't do yet

- What: five lines added to README.md's Limits:
  - the page keeps an owner whose own death was refused, as an unsettled estate, where `everyheir holdings` refuses the date;
  - a grandchild's share through a child who died first cites the descendants clause, and the representation clause isn't quoted on its own yet;
  - death order is checked against each death's earliest date, not a known-alive day, so the engine can refuse an order the record proves;
  - a what-if settles every earlier recorded death first, so a non-holder's death can stop it;
  - on Windows the quick start needs WSL, because the pip fallback looks for `.venv-pip/bin`.
- Why: from the Codex whole-repo pass on 50da4d5, items 11 and 15 to 18. The orchestrator chose limits lines over engine changes for these, so the engine digest stays the same.
- Checked: a new test in `tests/test_readme.py` checks the code each line rests on (the `DESCENDANTS` tag in `engine.py`, `x.died_from` in `descendants.cypher`, `.venv-pip/bin/python` in `judge-demo.sh`) and requires all five lines. It failed first, then passed. `verify.py` exits 0.

### Own-family vectors with a marriage to an heir, and an heir with no spouse entered

- What: `web/tests/fixtures/own-family-vectors.py` adds four cases, each with the Python engine's own results:
  - `holders_widow`: the first holder's widow and a child, half each;
  - `heirs_widow`: a child inherits, then dies leaving a widow and a child, half each;
  - `both_widows`: after the child dies, 1/2 to the holder's widow and 1/4 each to the child's widow and grandchild;
  - `heir_no_spouse_entered`: a child inherits and dies with no marriage entered, and the grandchild takes all.
  A marriage to an heir is a plain `add_marriage` between the heir and the spouse. The cases keep the shape and call names of every other case. The fact sheet's own-family count reads 15.
- Why: from the orchestrator, after the Codex whole-repo pass on 50da4d5 and the mobile lane's read. Every client's own-family form married each spouse to the first holder and couldn't give an heir a spouse. The page's form gets a "Married to" person next, and these cases are what the page and, later, the phones replay.
- Checked: a new test in `tests/test_own_family_vectors.py` checks the four cases' shape and calls, the heir's marriage, and the owners after the child's death. The generator's `--check` passes, and the fact-sheet and vector tests pass. The phones' local vector tests will fail on the three cases with an heir's marriage or no spouse entered until their form changes. That's the mobile lane's starting red, and GitHub CI runs no phone tests.

### Marry a spouse to the first holder or to any heir on the own-family form

- What: each marriage row on the web's own-family form has a "Married to" picker, the first holder by default or any heir, beside "Surviving spouse". The page sends `add_marriage` with `a` as the person picked, so an heir's widow is married to that heir. The first holder's survival check and widow's-election question count only the first holder's own marriages, and the election field is the fix target only for the first holder's death. A settled heir death with no marriage entered adds "No surviving spouse was entered for <name>. This assumes none survived." to that death on the worksheet. The saved family file keeps an optional `partner` row number, and a file without one is a marriage to the first holder, as every file before this one. `docs/family-format.md` says so.
- Why: from the orchestrator, after the Codex whole-repo pass on 50da4d5. Every "Surviving spouse" row was married to the first holder, so an heir's widow entered there changed the first holder's estate (wrong shares, or a false dower line), and an heir who died leaving a widow settled as if no spouse survived, with nothing said.
- Checked: `web/src/ui/marriages.test.ts` checks the marriage calls, the first holder's own marriages and the worksheet line. `web/src/ui/family-file.test.ts` round-trips `partner` and refuses one outside the list or equal to the spouse. Playwright enters the four new spouse vectors (`holders_widow`, `heirs_widow`, `both_widows`, `heir_no_spouse_entered`) through the form and compares the owners at every death with the Python engine's, checks the worksheet line on an heir with no spouse and not on an heir's widow, and saves and reopens a marriage to an heir. `tests/test_family_file_roundtrip.py` checks the format page. The phones still marry every spouse to the first holder until their form is ported.

### Name each court family's checked export on its worksheet

- What: a court family's worksheet now reads "Export SHA-256" with the digest of that family's export file, the one the build receipt names and the page checked before loading it. It used to read "Source store SHA-256" with the digest of `data/every-heir.rl` for every family. `verifiedAssets` returns the digest it checked, and the page passes it through `FamilyEntry` and `Land` to the worksheet. An own family's worksheet still names the rules export.
- Why: Codex's whole-repo pass on 50da4d5, item 8 of my report. A printed Frady worksheet named Reed's store file (4787b8ea) as its source, while the export the page checked was 7e530c76.
- Checked: the Playwright test `worksheet_names_each_familys_verified_export_digest` hashes `data/export/reed-v-norman.json` and `data/export/frady-v-irvin.json` and finds each digest after "Export SHA-256" on that family's worksheet, with no "Source store" left.

### Say the rule-era question reads only this family's eras on the page

- What: the Ask box's preset "Which Georgia rule eras wait on a widow's election?" now shows a note with its query: "This page holds only the rule eras this family's deaths were settled under. The full store in the repo holds every era." The query box points to the note, and editing the query removes it. Notes live in `presetNotes` in `web/src/ui/AskGraph.tsx`. The README question stays as it is, because on the full store it does list every era.
- Why: Codex's whole-repo pass on 50da4d5, item 9 of my report. The page replays one family and loads only the eras its settled deaths used (`web/src/engine/replay.ts`), so on Frady the question answered "No rows." with nothing saying why. I kept the page's graph as it is instead of loading the whole rule book, because the land, Under the hood and the replay checks all read that graph.
- Checked: Playwright opens Frady's judge page, loads the preset, finds the note as the query box's description, gets "No rows.", and sees the note leave once the query is edited. A vitest checks that every note belongs to a preset.

### Say the Ask box's holdings question doesn't check a death's date range

- What: the preset "Who owns what share of a tract on a date, and by how many paths?" now shows a note with its query: "This query doesn't check for a death whose date range covers the date. The next question does." The next preset is the date-range check, `holdings_unclear.cypher`.
- Why: Codex's whole-repo pass on 50da4d5, item 12 of my report. The land runs `holdings_unclear` beside `holdings` and shows no shares on a date inside a death range. The Ask box runs the raw query, so on such a date it lists shares the land would hold back, with nothing saying so. The README already says the same of its `relate` line.
- Checked: Playwright loads the preset on Reed's judge page and finds the note as the query box's description, checks the next preset is the date-range question, and sees the note leave when that one loads.

### Fix the family file's partner type check and the reopen test

- What: opening a saved family compared the file's `partner` row number with the first holder's id string, which TypeScript refuses (TS2367). It never matched, so it changed nothing at runtime, but the typecheck failed. Saving and opening marriages now go through `savedMarriages` and `openedMarriages` in `web/src/ui/marriages.ts`, where a row without `partner` is the first holder's. The Playwright helper `expectForm` checks the widow's election only where the form asks it, and the new reopen test says its 2001 family asks none.
- Why: the orchestrator's run on 9af67cf. The typecheck exited 2 on `OwnFamilyForm.tsx:238`, and the new reopen test failed on all six projects looking for an election field the form doesn't show when the first holder has no widow.
- Checked: a vitest saves a first holder's marriage and an heir's marriage, round-trips them through the file, opens them back to the same rows, and checks that the first holder's own death still sees only the first holder's widow.

### Start the replay before any recorded death

- What: the land's first year (the year before the first death, the replay's first step) now shows the first holding with "Before any recorded death" in place of a date. The page asks for the day before the earliest recorded death range starts, or December 31 of that year if that's earlier. The owners list reads "Original owners of the tract" and the signature list "Original owners". The slider still reads the first year, and every other year still reads its own date.
- Why: Codex's whole-repo pass on 50da4d5, item 10 of my report. The first year used to ask for December 31. For Reed that's inside J. J. Reed's 1898 to 1899 death range, so the replay opened on "Shares are not known on this date." For Frady it was December 31, 1970, before anything the family file records, where the CLI exits 5. The orchestrator asked for "Before the record". I used the land's existing "Before any recorded death", because Reed's record starts in 1883, so "Before the record" would be false there.
- Checked: Playwright replays Reed and Frady with reduced motion and finds "Before any recorded death", no date, the first year on the slider, the original owners list and the "Original owners" signature caption, then a dated next death. `menu.e2e.ts` checks the replay passes through the start without the unclear headline. `motion.e2e.ts` steps the slider through every year, with no refusal on the first two. The land test that used Home to reach an unclear date now asks for December 31, 1898 directly, which still refuses.

### Fix four marriage-row defects Codex found in the spouse fix

- What: four changes on the own-family form's marriage rows.
  - A widow's election is saved only while a female spouse is married to the first holder, and a file's answer opens only with such a marriage. Before, an answer given for one widow could be saved after her marriage moved to an heir, then reopened and sent for a different widow nobody had asked about.
  - "Married to" lists the first holder and heirs the way the parent picker does, so a first holder and an heir with the same name read "Alex (1)" and "Alex (2)".
  - The duplicate check looks at the two people in a marriage, in either order, not the spouse alone. A widow of two heirs who died one after the other can be entered, and a marriage entered twice in reverse order is refused as one entered twice. A spouse in two marriages must have the same sex in both.
  - Changing or removing a marriage clears a refusal card, so "Fix this" can't point at a field from the old marriage.
- Why: Codex's review of 9af67cf, findings 1, 2, 4 and 6 (findings 3 and 7 were fixed in 5f68e02). Finding 5, a widow's election for an heir's death, stays a known limit.
- Checked: vitests for `repeatedMarriage` and `sexConflict`. Playwright checks the same-name labels, that a saved file drops the election once the widow is married to the child, and that a refusal card leaves when a marriage changes. The duplicate-marriage test reads the new message.

### Keep the Ask results on one line per cell and scroll them sideways

- What: the Ask box's results table keeps each cell on one line and grows to its content, and its box (already focusable, with sideways overflow) scrolls instead. `web/tests/e2e/text-lines.ts` reads the lines the browser draws for an element, character by character.
- Why: the orchestrator's capture stills of 50da4d5 at 390 by 844. The table squeezed into the phone's width and broke ids and headers mid-word ("owne/r", "d/e/n", "dj-/norm/an").
- Checked: Playwright runs the holdings preset on Reed's judge page and finds every header and cell on one line, and at phone width the table box is wider inside than out and ends inside the page.

### Break Under the hood's file paths only after a slash

- What: each file path in Under the hood (`cypher/store_constraints.cypher` and the rest) gets a break chance after each slash, so a path too long for a phone line breaks there first.
- Why: the orchestrator's capture stills of 50da4d5 at 390 by 844. `cypher/store_constraints.cypher` put its last letter on a line of its own.
- Checked: Playwright opens each Under the hood row and reads the lines the browser draws for its path. The text is unchanged, and every line but the last ends with a slash.

### Pin the query plan's sideways scroll on a phone

- What: a Playwright test for the Under the hood query plan at phone width. The plan's box is wider inside than out, scrolls to its last column, ends inside the page, takes keyboard focus, and holds the "DB hits" column. No page code changed: the plan's `<pre>` already scrolls (`overflow: auto`, `tabIndex={0}`).
- Why: the orchestrator's capture stills of 50da4d5 at 390 by 844 show the plan cut at "DB hi". A still can't show a scroll box, and the box scrolls, so this pins the behaviour instead of changing it.
- Checked: the test itself, at the phone project. It skips on desktop, where the plan fits its column.

### Name the own-family marriage limits in the README

- What: two README Limits lines. The page's own-family form asks the widow's election only for the first holder's death, so an heir's death before April 8, 1968 with a widow and a child line is refused as `election_unknown` and named, while the land still opens on the deaths before it. The iPhone and Android apps marry every spouse to the first holder, so only the first holder's spouse belongs there, while the page takes a spouse for any heir.
- Why: the orchestrator approved the first line after the spouse fix (Codex's finding 5 on 9af67cf). The second says what the frozen store builds still do, now that the page differs.
- Checked: `tests/test_readme.py` pins both lines in the Limits section. It also checks that `OwnFamilyForm.tsx` sends `spouse_election` only on the first holder's entry, and that `OwnFamily.swift` and `OwnFamily.kt` still enter each marriage with the first holder.

### Tie the widow's election to the widows it was given for

- What: the own-family form keeps the widow's election with the ids of the first holder's qualifying widows at the moment it was chosen. The answer shows, saves and is sent only while those are still her widows. A file's saved answer is taken as the answer for the widows its family shows when it opens. This replaces the reset that cleared the answer whenever the widow set changed. Also:
  - a refusal card leaves when a spouse's sex changes or anyone is renamed;
  - "Fix this" for `spouse_not_covered` goes to the first holder's own marriage to that spouse.
- Why: Codex's second review, at 7ca398b, found:
  - (high) an answer given for one widow could be saved after she left, reopened, and sent for an earlier wife once a date change made her the widow;
  - (medium) filling in a second marriage row in one order briefly made two widows and erased a valid answer;
  - (medium) a card stayed after the spouse's sex was corrected;
  - (low) "Fix this" could go to a different marriage of the same spouse.
  Codex's other low findings stay as they are: a stored submit message can outlive a fix, and an heir named "Alex (1)" can collide with a numbered label.
- Checked: Playwright checks:
  - the answer survives a second marriage row filled in spouse-first;
  - a file saved after the widow left holds no answer;
  - the reopened family shows "Unknown" once an earlier death makes the earlier wife the widow;
  - a card leaves on a sex change and on a rename.

  The existing election tests (retyped date, a non-qualifying spouse, a changed spouse, a different spouse qualifying) still describe the same behaviour.

### Save whose widow's election a family file holds

- What: a saved family file now names the widows its election answer was given for, as `electionFor` heir row numbers, and opening a file uses the answer only when those are the first holder's widows as the family shows them. A file without `electionFor`, as every file saved before today is, opens with the election unanswered. Also:
  - the first holder's status (her widows, her election question) is blocked only by a duplicate among her own marriages, not by a duplicate among the heirs' marriages;
  - a refusal card leaves when the death date or an heir's survival evidence changes.

  `docs/family-format.md` and the round-trip fixture say the same.
- Why: Codex's third review, at 40ef0b5, found:
  - (high) a file saved by the older page held an answer with no widow named, and opening it took that answer for whoever the widow was now;
  - (medium) an unrelated duplicate marriage blanked the widow set while saving and dropped a correct answer;
  - (low) a date change could leave a card whose "Fix this" pointed at another spouse.
- Checked: a vitest round-trips `electionFor` and refuses a widow outside the heir list or a list with no answer. Playwright checks:
  - the 1899 family opens with "Unknown" when its file has no `electionFor`;
  - the widow's answer stays, and saves, while an heir's marriage is entered twice;
  - a card leaves on a death date change and on an evidence date change.

  `web/tests/fixtures/family-file-roundtrip.py --check` is current, and the 1899 save and reopen test compares with the regenerated fixture.

### Keep an address date as a date, and step the slider on from the replay start

- What: the land shows "Before any recorded death" only when the slider or the replay chose the first year, never when the address names a date that falls on the same day. The arrow keys step from the year the slider shows, so ArrowRight from the start goes to the first death's year. Three tests checked the old first year, an unclear December 31, by pressing Home or stepping down to it. They now find the start there, and `asof_1898_1900_1921_match_cli` asks for December 31, 1898 by address, where it still refuses as `as_of_unclear` as the CLI does.
- Why: the orchestrator's full Playwright run on 40ef0b5, 39 failures from six tests, all from b957ca3.
  - `?family=roach-v-roach&asof=1997-12-31` landed on Roach's start date and lost its date.
  - The arrow keys stepped from the start's earlier date (1897), so ArrowRight asked for 1898, the start again, and the slider and the replay stability test never moved on.
- Checked: `court_family_and_asof_params_work_together` now also checks the land names December 31, 1997. The path and unclear-date tests check the start's label and J. J. Reed's whole share after Home, and the CLI match test still compares 1898, 1900 and 1921 with the engine.

### Check an opened file's election against its widows, and keep it through a blocked save

- What: when a family file opens, its election answer is kept only if the widows `electionFor` names are the opened family's widows. The check runs the first time the first holder's status can be read. While her status can't be read (a date being typed, or one of her marriages entered twice), a save keeps the answer with the widows it was chosen for, as long as each is still an heir.
- Why: Codex's fourth and last review, at 2c8c1f7, found:
  - (high) a hand-edited `electionFor` naming someone who isn't a widow kept the answer, which then applied if that person was later entered as the widow;
  - (medium) saving while one of the first holder's marriages was entered twice wrote a blank answer, so the reopened family refused `election_unknown` after the duplicate was removed.

  This was the last review round under the cap.
- Checked: Playwright opens the 1899 court family with `electionFor` edited to J. C. Reed. It shows "Unknown", and still "Unknown" after he's entered as the first holder's widow. It also saves a family whose earlier wife's marriage is entered twice: the file holds `dower` for heir 2, and the reopened family shows `dower` once the duplicate is removed.

### Say what the open path shows at the replay start

- What: on a desktop, the unclear-date test opens an owner's path, then presses Home. It now expects that path to stay open with "No recorded share on this date." and J. J. Reed holding 1/1, instead of expecting it closed.
- Why: the orchestrator's full Playwright run on 51664f9 failed this one test on the three desktop projects. The old first year was an unclear date, which closes the path. The start isn't unclear, so the path stays, as it does on any date its owner held nothing.
- Checked: the test's desktop branch only. The phone branch, where the path closes on its own, already passed.

### Link the real agent session from the README and the judge guide

- What: README "Ask the store yourself" and step 3 of `docs/JUDGES.md` link `docs/mcp-session-real.md`, the one unedited Claude Code session that had only Relate's two MCP tools on the committed store. Each quotes three lines of its final message unchanged: J. C. Reed's 5/8 row, "The shares add up to 1.", and why J. C. Reed inherits twice. Two claims rows cover the new sentences.
- Why: from the orchestrator, after the Lockout Drill grade. Nothing a judge reads linked the real session, only the scripted one.
- Checked: `tests/test_mcp_session_real.py` checks that both surfaces link the page and that their quoted lines are, in order, lines of the session's final message. `scripts/claims_grep.py` passes on the two new rows.

### Commit a project .mcp.json with both MCP servers

- What: a root `.mcp.json` names Relate's own read-only server on `data/every-heir.rl` (`relate serve --mcp stdio --read-only`, the README's config) and the family-entry server (`uv run everyheir mcp`), both with paths relative to the repo root, no secrets and `DO_NOT_TRACK=1`. The README says Claude Code finds them there. `scripts/mcp_config.py` stays for clients that start elsewhere.
- Why: from the orchestrator, group B. A judge who opens the repo in Claude Code gets the store with no setup.
- Checked: `tests/test_mcp_project_config.py` checks the file names exactly those two servers, that the Relate one equals the README's, that no home path or secret is in it, and that the README line is there. It also starts each server from the repo root as an MCP client does, initializes it and lists its tools: `get_schema` and `read_cypher`, and the seven entry tools. Without the file the three tests fail. From a fresh clone of this commit, both servers started and listed the same tools.

### Say in one table what leaves each surface, and to whom

- What: a README table under Where the data lives, "What leaves this device, and to whom", with a row each for the web page, the iPhone app, the Android app, the MCP servers, the model test and the Docker preview. Each row names the file that checks it:
  - `network.e2e.ts` and the `connect-src 'self'` policy;
  - the phones' network guard;
  - the APK release check;
  - the MCP server's entry notice;
  - the model test's API call;
  - `compose.yaml`'s loopback port.
- Why: from the orchestrator, after the Sottobanco grade. The facts were spread over three README sections.
- Checked: `tests/test_privacy_docs.py` reads the table, checks its six surfaces in order, and checks that each row's file exists and holds the line behind it. The web row was reworded before commit: opening the worksheet fetches the page's own `source-pages.json`, so "nothing after the page is ready" would be false. The row says nothing you enter is sent, which `network.e2e.ts` checks.

### Regenerate the fact sheet for the two real-session claims rows

- What: `docs/fact-sheet.md` counts 122 claims rows, 114 with a named test, after the two rows eded3f4 added.
- Why: eded3f4 added the rows without regenerating the fact sheet, and the full suite caught it (`tests/test_fact_sheet.py`).
- Checked: `scripts/write_fact_sheet.py --check` reports the page current.

### Fail CI when the tests leave data/ changed

- What: `scripts/data_unchanged.sh` fails when anything under `data/` differs from the commit: a changed or deleted tracked file, or a new file git doesn't ignore. CI runs it right after the whole test suite, as "The tests left data/ as committed", and `scripts/ci_local.sh` runs the same step in the same place. `docs/commands.md` documents it.
- Why: from the orchestrator, group B. No test may leave the committed store, the exports or the manifest changed. Before this, nothing would notice one that did.
- Checked: `tests/test_ci_config.py` checks the step comes right after the tests, and runs the script on a scratch repo: it passes clean, fails on a changed file and fails on a new file. On this branch I planted a test that appends a newline to `data/export/schema.json` (not committed). The planted test passed, the script exited 1 naming the file, and after removing the plant it exited 0. The full suite left `data/` as committed.

### Say what no rows from the raw relate line means

- What: the README says an unknown tract id prints nothing from the `relate` holdings line and exits 0, so no rows means no tract has that id. It gives the one line that lists the tract ids.
- Why: from the orchestrator, after the Exhibit Relay grade. A reader who mistypes the tract gets silence and could read it as "nobody owns it".
- Checked: `tests/test_readme.py` pins the sentence and the command. It runs the holdings query with `tract=no-such-tract` through the relate CLI and gets exit 0 with nothing printed, and runs the listing line and gets `reed-premises`.

### Fail CI when the repo is public without the hackathon's topics

- What: `scripts/publish_guard.py` reads the repo's visibility from the CI event (`github.event.repository.private`). While the repo is private, it passes. Once it's public, it reads the repo's topics through the GitHub API with the job's token and fails unless they include `relate` and `relate-neo4j-hackathon`. An empty visibility fails. With no visibility given at all (outside that CI step) it passes and says so. CI runs it after the private-research guard, as does `scripts/ci_local.sh`, and `docs/commands.md` documents it.
- Why: from the orchestrator, after the OpsMem grade. Flipping the repo public is one click, and the required topic is easy to forget at that moment.
- Checked: `tests/test_publish_guard.py` covers a private repo (no API call), every mix of the two topics on a public repo, an unreadable topic list, and an empty visibility. It checks the CI step passes the event's flag and token. Run locally with `REPO_PRIVATE=false` against this repo (no topics yet), it exited 1: "the repo is public without the topics relate, relate-neo4j-hackathon". With `REPO_PRIVATE=true` it exited 0.

### Put the sealed court check's counts one tap from the land

- What: under each court family's answer, the land shows one linked line, "Sealed court check: 3 of 7 court figures matched, 0 wrong, 4 refused", which opens `#/check`. The counts come from `web/src/evidence/court.json`, which `web/scripts/court-evidence.py` writes from the committed results, so the line says nothing the court check page doesn't. A private family shows no chip.
- Why: from the orchestrator, after the Shelter Desk grade. The court check is the project's strongest evidence, and the first screen didn't point to it.
- Checked: a vitest builds the expected line from `court.json` and checks the counts add up. Playwright finds the link on the Reed land with that exact name, follows it to the "Sealed court check" heading, and the chip keeps the phone's 44 px target.

### Check each committed store against the ontology it carries, and its dates against each share

- What: `tests/test_store_conformance.py` reads the ontology each committed store carries (`db.ontology.get()`) with a small reader that refuses any YAML form it doesn't know. It checks every node and relationship of `data/every-heir.rl` and `data/rules-only.rl` against it:
  - one label the ontology names;
  - a relationship type it names, joining the labels it gives;
  - only declared properties, each of its declared type;
  - every required property present;
  - unique keys.

  A second check reads every PASSED_TO in the committed store. Each must name a rule its decedent was settled under and a quote that rule holds, record its decedent's own death window, and pass to someone whose death didn't start by that window's last day, so every path of shares runs forward in time.
- Why: from the orchestrator, group C, after the Causeway grade.
- Checked: both stores pass, with the 10 shares of the committed store read. A copy of the store with five planted breaks of the kinds Relate's own constraints let through got every one named:
  - an undeclared property;
  - an extra label (which also breaks the two relationships at that person);
  - a relationship type the ontology doesn't have;
  - a share citing a quote its rule doesn't hold;
  - a share to someone who died first.

  Relate itself refused a wrong property type, a missing required property, a repeated key and a wrong endpoint label.

### Name an unknown tract in what-if and explain

- What: `everyheir what-if --tract` with a tract the family doesn't hold now exits 2 with "no tract X in FAMILY. Its tracts are: ...". Before, the engine answered "jc-reed must be a living owner of X", which read as if the tract existed. `everyheir explain --tract` with a tract the store doesn't hold now exits 2 with "no tract X in data/every-heir.rl. Its tracts are: reed-premises". Before, it exited 0 with a plan for zero rows. `docs/commands.md` lists the new reason for exit 2.
- Why: from the orchestrator, group C: every CLI command that takes an id must name an unknown one and exit non-zero, never with a traceback. A sweep of every id-taking command found these two short.
- Checked: `tests/test_cli_unknown_ids.py` runs every case and checks its exit code and named message, with no traceback:
  - an unknown family in `holdings` and `what-if`;
  - an unknown person in `--dies-tomorrow` and `--death`;
  - an unknown tract in `what-if` and `explain`;
  - an unknown era.

  The two tract cases failed before the change. Two older tests changed with it: `test_explain_passes_tract_and_date` now uses two real dates instead of an absent tract, and two what-if tests give their fake or real family the tract they name.

### Refuse a marriage entered twice through the MCP entry server

- What: `everyheir mcp` refuses `add_marriage` for two people already entered as married, in either order, with the code `already_married` ("These two people are already entered as married." / "Enter each marriage once."). The code lives in `ENTRY_CODES` beside the screen codes, outside `docs/refusals.json`.
- Why: from the orchestrator, group C. The engine took the second marriage and counted the one widow twice, so the death refused `two_spouses`. It never doubled a share, but it refused a family that settles. The orchestrator chose client guards over an engine change, which would move the sealed engine digest. The MCP tool is the one door a person can reach this through: the web Edit family sheet has no marriage entry, its "Marry a parent" preset sends one fixed pair, and the own-family form refuses a repeated pair itself. A hand-written family file still reaches the engine as written.
- Checked: `tests/test_mcp_repeat_marriage.py` enters a widow's marriage, then the same marriage again and reversed. Both are refused with `already_married`, the death still settles, and the widow and the child hold 1/2 each. Before the change the repeat was accepted. The MCP server tests, the replay of every registered arm B run included, still pass.

### Name the check behind each README verification line

- What: five README lines that said something is checked, pinned or sealed now name the file or command that does it:
  - `everyheir check-opinions`, which `bash scripts/judge-demo.sh` runs;
  - `scripts/relate_version_assert.py`, which fails CI unless the package and the CLI are 1.5.0;
  - `tests/test_readme_questions.py`;
  - `tests/test_csv_import.py`;
  - `results/held-out-sealed.json`.

  The claims row for the CSV sentence follows its new wording.
- Why: from the orchestrator, after the Exhibit Relay grade: every verification word should name what does the checking. The sweep found these five without one. The "How I used AI" sentence about checking each review finding stays as it is, since no file stands behind a review process.
- Checked: `tests/test_readme.py::test_each_verification_line_names_its_check` finds each sentence and the file it names. `scripts/verify.py` and the claims ledger pass.

### Check an Ask result from before an edit doesn't show after it

- What: a Playwright test runs the holdings preset on the judge page (8 rows), adds the late heir on the land (9 owners), and goes back to the judge page. It checks that no result from the old graph shows there, and that a new run gives 9 rows. Undo restoring the land was already checked by `edit.e2e.ts::undo_restores`.
- Why: from the orchestrator, after the Evidence Atlas grade. Every answer on screen must recompute after an edit or be marked stale, never show the old one as current. By the code, the land, path, worksheet and signature list read the new snapshot, and an edit closes the path. The Ask box is the one place with its own result, so it gets the test.
- Checked: Node is blocked on my machine. The orchestrator runs this test.

### Exempt the MCP entry server's own codes from the catalog check by name

- What: `tests/test_refusals.py` takes `mcp_server.ENTRY_CODES` and `mcp_server.SCREEN_CODES` out of the codes it expects in `docs/refusals.json`, and asserts they stay out of it.
- Why: the full suite failed on `already_married`, which the test read as a shipped code missing from the catalog. The entry server's codes stay out of that catalog because both phones bundle it and neither runs the server. The screen codes were only missed by the test's scanner, since they're passed through a variable. Naming the exception makes it a decision the test checks, not something the scanner happens not to see.
- Checked: `tests/test_refusals.py` and `tests/test_mcp_repeat_marriage.py` pass.

### Close the phone-width Ask test the merge left open

- What: `web/tests/e2e/ask.e2e.ts` gets back the `});` that closes "the Ask results keep each cell on one line and scroll sideways on a phone".
- Why: merging main into this branch put two tests that ended with the same line on either side of one conflict, and the resolution kept that line once. The orchestrator's typecheck stopped at line 172 with `'}' expected`, and Playwright with a syntax error, before any test ran.
- Checked: a bracket count of the whole file with strings, comments and regular expressions stripped gives braces 75 and 75, parentheses 255 and 255, and six top-level tests that end at depth 0. No e2e file holds a conflict marker.

### Read each path step from Relate along typed links

- What: two new reads replace the page's TypeScript walk of the share graph.
  - `cypher/owner_path_steps.cypher` gives every path behind holdings step by step along `[:HELD]` and `[:PASSED_TO]{0,30}`, with each step's share, the rule and quote it cites, and its death range.
  - `cypher/path_citations.cypher` gives each rule and quote a share cites, once, along `(:Rule)-[:QUOTES {id}]->(:Quote)`: the rule's title and verified flag, the quote's text, and the SHA-256 of the source file it's quoted from. A citation the store lacks comes back with no text. It also names each decedent whose share has no full death range.
  - `web/src/engine/paths.ts` reads every citation when the reader is made. A replay citing a missing rule or quote, or recording a share with no death range, is refused before the worker drops the graph it has. `web/src/engine/replay.ts` also refuses a holder entered twice for one tract, and the reader refuses a path read twice. The reader builds each owner's path lines from the step rows, checks them against `owner_paths.cypher` (the same owners and paths, in order) and each owner's lines against the holdings row (path count and sum), and throws on a mismatch. It no longer reads every relationship of the store (`store_relationships.cypher`, `MATCH (a)-[r]->(b)`).
  - `store_relationships.cypher` stays, and its header names who still reads it.
  - The README's "What Relate decides" table gains a row for why each owner holds a share. It says the page reads each step from Relate, the Android app attaches steps from the `PASSED_TO` edges and checks the count and sum against Relate's, and the iPhone builds its lines from the settlement plans.
  - The engine digest moved (`docs/CHANGES-AFTER-SEAL.md`), so everything that records it is regenerated. The exports, the manifest, the court results, the vectors and the iOS vectors changed only in their digest. The store files' contents didn't change, so `build_store.py` kept both `.rl` files. FACTS and the fact sheet also record the new build commit, and the fact sheet counts 53 Cypher files where main had 51.
- Why: from the orchestrator, after the walks audit. A Neo4j engineer reading `paths.ts` would see the host walk and the untyped relationship read, on a criterion worth 30 points.
  - Codex round 1 on the first version found the statute fields repeated on every step: a 19-person family read 7.27 MB of step rows in 2.24 seconds. It also found a missing quote that dropped the working graph before failing, and a source test that read a comment. Reading each citation once fixed the first two. Round 2 measured 0.88 seconds on the same family against 0.75 on main.
  - Round 2 found the old reader's other checks missing from the new one. A share with no death range refused the replay before, and refuses it again. A holder entered twice used to pass the replay and fail the next holdings read. It now refuses the replay.
- Checked:
  - `tests/test_owner_path_steps.py` runs both reads on every court family's recorded dates. The step rows are `owner_paths`' rows in order, each owner's steps multiply and add up to the holdings share and path count, and every step's share, rule, quote and death range equal the export's. Every cited rule's title equals the rule book's and its quote text the export's, and no citation names an undated decedent. A planted store citing `missing-quote` gets that citation back with no text. A plain database holding a share with no `died_from` names its decedent. Both reads use typed links only.
  - `web/src/engine/paths-steps.test.ts` runs Reed through the real worker on every recorded date and checks each line against the export, which also shows both reads run in Relate WASM. Three more worker tests load Reed, then a copy that cites `missing-quote`, drops Rachel's `died_from`, or enters the holder twice. Each checks the replay's exact refusal and that the same worker's holdings don't change. Switching to another court family still starts a new worker (`web/src/main.tsx`), which this change doesn't touch. A last test checks the query names `paths.ts` passes.
  - Each regenerated export, result and vector file equals main's once the digest is swapped back.
  - The full Python gate passes.

### Refuse a share split in two, and say where each quote's text comes from

- What:
  - `web/src/engine/replay.ts` refuses a recorded death with two shares to one heir and names the pair.
  - The reader's check for two paths through the same people now says that, instead of blaming the first holder's holding.
  - `cypher/owner_path_steps.cypher`'s header says the page takes each rule's title and source file SHA-256 from `path_citations.cypher`, and the quote text from the family's export (from the store for an edited or typed-in family).
  - That comment moves the engine digest, so the files that record it are regenerated. The exports, court results and vectors changed only in their digest.
  - The previous entry is corrected in three places: when the old code refused a repeated holding, where the Python test takes rule titles from, and which worker keeps serving.
- Why: Codex round 3 on the path steps.
  - Splitting Rachel Norman Reed's 1/4 share to D. J. Norman into two 1/8 shares replayed. The next holdings read then failed and blamed J. J. Reed's holding, which appears once.
  - The header said the quote text came from `path_citations.cypher`. A court family's comes from its export.
  - The entry overstated the parent's behavior and the tests' reach.
- Checked:
  - A fourth worker case in `web/src/engine/paths-steps.test.ts` splits that share and expects the replay refused with `Expected one share from rachel-norman-reed to dj-norman.`, and the same worker's holdings unchanged.
  - No court export repeats an heir within one death.
  - The full Python gate passes.

### Write the command guide from the committed data, not the regen in progress

- What: `docs/commands.md` is written again with `data/` matching the commit. The `scripts/data_unchanged.sh` example now shows exit `0` and its PASS line, not exit `1` with the regen's diffstat.
- Why: CI's `test_page_matches_a_fresh_write_and_check` failed on this branch. I had written the guide while the exports and manifest from the digest regen were still uncommitted, so that one example recorded the dirty tree. `--check` passed locally because the tree was still dirty when it ran.
- Checked: `scripts/data_unchanged.sh` passes, `write_commands_md.py --check` passes, and `tests/test_commands_doc.py` and `tests/test_commands_doc_stability.py` pass, all on the clean tree.

### Put the court chip on the date line on a desktop

- What: `web/src/ui/AnswerHeadline.tsx` takes the court chip and shows it on the date line on a desktop, at the date's size and at least 24 px tall. On a phone it stays on its own line under the answer at the 44 px tap height, after everything it followed before. CSS hides one copy at each width, so a screen reader meets one link. `web/src/ui/Land.tsx` passes the chip in place of drawing it under the headline.
- Why: the chip's own line pushed the desktop path panel down. On all three desktop projects, `path.e2e.ts` "desktop path shows the arithmetic without moving the land bar" found the sum 908.69 px down a 900 px window, on main as well as on the path-steps branch. The orchestrator picked the date line, so the chip still sits on the first screen.
- Checked: a new test in `web/tests/e2e/land.e2e.ts` finds one visible chip link. On a desktop the chip sits inside the date line and is at least 24 px tall. On a phone it sits under the answer and is at least 44 px tall. The path, land, check, phone and motion suites run in the orchestrator's session.

### Give each held-out share in the README its 95% Wilson interval

- What: `scripts/write_readme_results.py` gains `wilson(k, n)`, the 95% Wilson score interval, and writes a range beside each held-out share in the README's results block. That covers the sealed check's matched and mismatched shares, the equal split, and the model test's matched and stopped rows for both arms. A sentence under the model table says the ranges treat every figure and run as independent, which figures from one family and runs of one case aren't, so the true ranges are wider. The Reed development case gets no range, since the engine was built against it.
- Why: from the orchestrator's group D. With 7 court figures and 15 or 20 answers per row, a bare "3 of 7" or "15 of 15" hides how little a small sample shows. The 0 mismatched of 7 still allows a mismatch rate up to 35%.
- Checked: `tests/test_readme_results.py` checks `wilson` against the formula on four known cases, checks that it refuses a count outside its total, and checks each range and the caveat in the written block. The stale-block test, and the drift test in `tests/test_verify.py`, now edit a cell that carries its range. `tests/test_model_test_doc.py` compares the model-test page's counts with the README's after taking the ranges off, since the ranges stay in the README. `--check` passes on the regenerated README.

### Link each person id in an Ask result to that person's paths

- What: on the Judge page, a result cell in Ask the graph that holds exactly one of the family's person ids is a link to `#/owner/<id>?asof=<date>`. That opens the land with that person's paths. The date is the `$as_of` the query ran with, or the graph's own date when the query has none. A value that isn't a date is left out of the link. `web/src/ui/JudgePage.tsx` passes the family's person ids, and names, shares and other cells stay plain text.
- Why: from the orchestrator's group D, slimmed for the freeze. A query's answer names people by id, and the land is where their shares and paths are. Links on the judge page were picked over outlining people on the land, which would have changed what the film shows.
- Checked: `web/src/ui/ask-graph.test.ts` checks `personLink` (the date, an id that needs encoding, a value that isn't a date). A new test in `web/tests/e2e/ask.e2e.ts` opens Reed at 1919 and runs the holdings question. It checks that only the owner column links, one per row, that `jc-reed` links to `#/owner/jc-reed?asof=1919-12-31`, and that the link opens J. C. Reed's paths.

### Restart the worker into the graph it had, refused changes included

- What: `web/src/engine/client.ts` copies each request before reading it, routes, sends and logs that one copy, and keeps for each state-changing request what its first answer said about the worker: taken (its kind), refused with a message, refused with its reason codes, or the own-family step's outcome. When a stopped or runaway Ask query restarts the worker, every logged request must answer the same way again. A request answered differently stops the engine. So does one the stopped engine first answered, since nothing can tell whether it changed the worker before it stopped.
- Why: Codex round 2 on the path steps. The worker refuses a family that cites a missing quote and keeps the graph it has. The client logged the refused replay, saw it refused again on restart, and stopped the engine, so stopping an Ask query after a refused replay needed a reload. Leaving the refused request out of the log wouldn't mirror the worker either, because a refused replay still uses up the family loaded for it. A Codex review of the first version of this fix found four more gaps: a request the stopped engine had answered was replayed and taken, a refusal with reason codes wasn't compared, a caller reusing a request object changed what a restart replayed, and this entry said the failure status names the family. A second review found a request object that read differently when logged and when sent, a test whose stopped worker still answered reads, and no test that a refusal's reasons are compared. A third found a request whose `commit` read differently to the client and the worker, and a request sent from a getter while another was being copied, which waited forever.
- A related edge stays as it is. Switching court families closes the old worker before the new family is checked. Only a broken build, or an export the browser can't fetch, reaches it, and the page then says Did not verify with the family in its address.
- Checked: ten new tests in `web/src/engine/client.test.ts`:
  - A refused replay is refused again on restart, the restarted worker gets both replays, and Ask and holdings answer afterwards.
  - A replay refused the first time but taken on restart stops the engine.
  - A request the stopped engine answered stops recovery even when the new worker would take it. The stopped worker answers every later request with the stop message, and the next query starts the recovery.
  - An edit refused with its reasons is refused again and the graph comes back.
  - The same edit taken on restart stops the engine.
  - A reused request object replays as it was first sent.
  - An edit refused for one reason and refused for another on restart stops the engine.
  - An entry step taken the first time and refused on restart stops the engine.
  - A `commit` that changes between reads reaches the worker and the log the same way, so a restart commits as often as the first worker did.
  - A request sent from a getter while another is being copied is answered, and the outer one is refused, so nothing waits forever.

### Keep the worker running when a data error's ids read like a trap

- What: `web/src/engine/trap.ts` adds `DataError`, for errors this app throws about the family's data or a store answer, and its own `isWasmTrap`, which rules a `DataError` out before it asks the bundle's helper. The worker, the replay, the own-family store, the rules store and the version read all use it. `query()` throws Relate's error text as a `DataError`, `ReplayRefusal` is one, and the path and replay checks whose messages name ids throw one.
- Why: the bundle's `isWasmTrap` matches trap words anywhere in an Error's message. A family whose share cited a quote with the id `unreachable` was refused with a message holding that word, so the worker marked itself stopped and the next holdings read failed. A Codex review of the client fix found it, and the orchestrator asked for it as its own small change.
- Checked: `web/src/engine/trap.test.ts` checks that a `DataError` carrying trap words is never a trap, that a `RuntimeError` or a plain Error with a trap's words still is, and that `query()` throws Relate's error as a `DataError`. A new case in `web/src/engine/paths-steps.test.ts` loads Reed, then a copy citing a quote with the id `unreachable`. It checks that the replay is refused with that quote named and that the same worker's holdings don't change.

### Settle same-day deaths in the same order on every client

- What: `cypher/deaths.cypher` orders deaths with the same date range by name and then id. It ordered them by id alone, and its header now says why.
  - The page's own family, the phones and Python's edit replay all settle in this order. Two people with the same name and the same death range still fall back to their ids, and the header says so.
  - `src/everyheir/fromempty.py` gains `settle_all`, which settles in this order the way an entered family does on the page and the phones: a death of someone with no share yet waits, and the run stops at the first refusal.
  - `vectors/from-empty.json` gains a parent whose land passes to two children who die on the same day, entered with ids that run the other way from their names, and a `settle_all` step. It settles the parent, then stops at child 3, first by name, which leaves no one.
  - The engine digest moved, so everything that records it is regenerated.
- Why: from the mobile lane's Codex pass on #69, through the orchestrator. The page gives entered people random ids and the phones give them `heir-1`, `heir-2` (which also sorts `heir-10` before `heir-2`). So two heirs who die the same day could settle in a different order on the page and on the phones, and between two page sessions. When one of them refuses, the order decides which death the run stops at and the land's date.
- Checked: `tests/test_same_day_order.py`.
  - A parent and child who die the same day refuse `survivorship_unclear` whichever is settled first, and so do spouses.
  - A run in date order stops on that refusal whatever ids the two have.
  - The deaths read gives same-day deaths by name when the ids run the other way.
  - The vector's run stops at the first child by name.
  - No court family has two deaths with the same date range, and the exports, court results, random vectors and iOS vectors changed only in their digest.

### Show each bar label's full names and shares on hover

- What: `planLandLabels` in `web/src/ui/land-layout.ts` returns, with each label, every owner's full name and share it stands for. `web/src/ui/LandBar.tsx` gives the label that text as its title. Nothing on the bar changes: a label too narrow for its owner's name still shows the share alone, and now a hover shows who holds it.
- Why: the orchestrator noticed that the middle 1/8 on the 1920 desktop bar reads only "1/8", because "a son of Rachel Norman Reed by her first marriage" doesn't fit. The bar is hidden from screen readers by design, since the owner list under it names every owner with their share, so the title is for pointer users and adds no accessible name.
- Checked: a test in `web/src/ui/landbar.test.ts` reads Reed in 1920 at 1392 px and 342 px. Every label carries its owners' full names and shares, and a folded label lists each owner it folds. At 1392 px at least one label shows a bare share while its title holds the name.

### List every refusal code, say how same-day deaths settle, and cite the tab's graph counts

- What:
  - `src/everyheir/refusals.py` gives the entry server's four own codes their wording and the `model_tool` group: `already_married`, and the text screen's `hidden_characters`, `instruction_like_text` and `text_too_long`. `src/everyheir/mcp_server.py` reads their wording from the catalog. `docs/refusals.json` and `docs/refusals.md` now list 53 codes, which is every code a caller can get, and the page's check page shows the four under "When a model calls a tool". `tests/test_refusals.py` no longer exempts them by name, and `tests/test_mcp_screen.py` now checks the screen codes are in the catalog with the server's own wording, where it checked they stayed out.
  - `docs/family-format.md` says `vectors/from-empty.json` ends with a `settle_all` run, and that deaths with the same date range settle by name, then id.
  - The README's Limits say the same, and that two people with the same name and the same death range fall back to their ids. Its MCP section says the server refuses a marriage entered twice as `already_married`.
  - `docs/fact-sheet.md` gains a row for the nodes and relationships the page's Under the hood panel counts for Reed in the tab: 21 and 32, read from the line in `web/src/engine/hood.test.ts` that pins them. That's beside the 76 and 79 in `data/every-heir.rl`, so the film can cite whichever it shows.
- Why: the final read of the judge-facing docs after today's merges. `docs/refusals.md` said it listed all 49 codes while the entry server gave four more. `docs/family-format.md` predated the same-day order. The fact-sheet row is from the orchestrator.
- Checked: `tests/test_refusals.py`, `tests/test_fact_sheet.py`, `tests/test_mcp_repeat_marriage.py` and `tests/test_readme.py` pass. The fact sheet's `sed` command prints `21 and 32`. `write_refusals.py`, `write_refusals_md.py` and `write_fact_sheet.py` have each been run again.

### Say an era has a recorded check, not that a person checked it

- What: public text and output no longer say a person checked the rule eras. Stephen read the five 53-2-1 quotes himself, and the other eras' quotes were cross-checked by a Claude session he delegated the check to, as `docs/law.md` says. So:
  - `everyheir`'s mode line reads "release (only eras with a recorded check)", and a settlement's mark reads "no recorded check yet".
  - Each export's note says "only rule eras with a recorded check are used".
  - The `not_person_checked` code's wording reads "This rule's quotes have no recorded check yet". The code itself keeps its name.
  - The README's rule row and `docs/mobile.md` say the same.
  - `tests/test_check_wording.py` fails on "a person has checked" or "person-checked" in any tracked file outside a named allowlist, and on an allowlisted file that no longer holds the phrase.
  - The allowlist holds the ontology, the engine's reason text and the phones' copies of it, which sit inside the engine digest and the committed stores and change in the next engine change. It also holds records kept as they were: the recorded MCP session, the vector family names, the rules hash logs and this changelog.
- Why: the plan audit found the phrase claimed more than the evidence shows.
- Checked: `tests/test_check_wording.py`, plus the CLI tests that pin the mode line and the mark. The exports changed only in their note, the store files didn't change, and the refusal catalog was regenerated.

### Say which of the 14 Relate families the code uses

- What: `scripts/relate_footprint.py` still finds 14 of Relate's 24 capability families on the judged path, and now says that 12 are in the code and 2 are only in the README's command lines: agent skill (`relate skill install`) and Bolt or HTTP (`relate serve --http`). Tests run both of those lines.
  - `facts/FACTS.json` gains `relate.capability_families_in_code`, and the fact sheet a row for it.
  - The README and `docs/relate-notes.md` give the split and name the two.
- Why: the plan audit found the 14 counted two families that only README command lines show.
- Checked: `tests/test_readme.py` and `tests/test_relate_notes.py` build their expected sentence from the footprint's own split. `make_facts.py`, the fact sheet and `verify.py` agree.

### Build the facts on the commit they sit on

- What: `facts/FACTS.json` and `docs/FACTS.md` are built again on the commit before this one, and `docs/commands.md` is written after them.
- Why: the facts were built while the first commit of this change was still being amended, so they named a commit that no longer exists, and `make_facts.py --check` failed. A commit the facts were built on must not be amended afterwards.
- Checked: `make_facts.py --check` and `write_commands_md.py --check` pass.

### Say the page's network check runs before each merge, not in CI

- What: the README's "What leaves this device" table says the web page's check, `web/tests/e2e/network.e2e.ts`, is in the browser suite, which runs before each merge, and that CI doesn't run it yet.
- Why: the plan audit found the row read as if CI ran it, and no CI job runs the browser suite.
- Checked: `tests/test_readme.py` passes, so the paths the table names still exist.

### Keep the model test's registered wording, and the command guide's file count out

- What:
  - `src/everyheir/refusals.py` keeps, in `REGISTERED_WORDING`, the `not_person_checked` reason and fix the model test was registered with. Its prompts (`src/everyheir/modeltest/facts.py`) and tool replies (`tools.py`) use them, so they stay as they were sent, and the catalog uses the new wording.
  - `scripts/write_commands_md.py` drops the footprint's file count where the line now goes on past it.
- Why: changing the code's wording changed the prompts the model test sends, and the registration checks caught it. The footprint's new line ran on past the file count, so the command guide kept a count that changes with the checkout.
- Checked: `tests/test_modeltest_offline.py`, `tests/test_run_inputs.py`, `tests/test_record_schedule.py`, `tests/test_what_if.py`, `tests/test_commands_doc_stability.py`, `tests/test_check_wording.py` and `tests/test_refusals.py` pass.

### Make each Ask person link open the person it names

- What:
  - `personLink` in `web/src/ui/AskGraph.tsx` names the family in the link when it isn't Reed's, the family the page opens on: `#/owner/<id>?family=<family>&asof=<date>`.
  - The link's date is the one the query read, unless the land can't show it. A date after the land's last year becomes that year's December 31, and a line under the results says the links open the land on its last date, where the shares are the same. A date before the land's first year is left out, and so is any date for a family with no recorded death, whose land has no dates. `web/src/ui/Land.tsx` passes the land's years through `web/src/ui/JudgePage.tsx`.
  - `Land.tsx` checks a linked owner against the family on screen, with any edit, where it checked the family as first loaded.
  - `web/src/ui/FamilyEntry.tsx` shows the court family's land for a link to a court owner's paths, even while a family you started is open. That family stays and shows again on the next visit to the land.
- Why: three findings from the Codex review on #72 and #76, checked against the code first.
  - A link from Roach or Frady had no family, so the page fell back to Reed, where that person isn't.
  - A holdings question asked for a date after the record linked to that date while the land stayed on its old one.
  - After Edit family added the late heir, Ask linked them, but the land cleared the selection.
  - A Codex review of the first fix showed that letting the land take any later date left its slider's arrow keys jumping back a century, and a family with no dates still ignored the link, so the link now asks only for dates the land can show. It also found the private-family case.
  - A link opened in the moment an edit is still replying can still lose its selection. That race is open to any link, not only Ask's, and is left as it is.
- Checked:
  - `web/src/ui/ask-graph.test.ts` checks `personLink` with and without a family, and `linkDate` inside, after and before the land's years and for a family with none.
  - Four tests in `web/tests/e2e/ask.e2e.ts`:
    - A Roach link opens Roach's land on that person's paths.
    - A 2026 link opens the land on its last date, and the line under the results names that date.
    - A link to the late heir after Edit family opens their paths.
    - A Roach link opens the court land while a family you started is open, and that family is back on the next visit to the land.

### Try GQL's INSERT on every read-only door

- What: GQL's `INSERT` writes in Relate 1.5.0 the way `CREATE` does, so each read-only door is now tried with it: a node form and a `MATCH ... INSERT` relationship form.
  - `tests/test_gql_insert_refused.py` shows the read-only Python open and the read-only relate CLI refuse both with `WriteOnReadOnlyAccessDatabase` (the CLI exits 6), and the store's SHA-256 stays the same. As a control, both forms change a copy opened for writing, so the refusal is the read-only open's, not a parse error.
  - `scripts/mcp_ask.py` asks the MCP server's `read_cypher` for both and fails unless each is refused. Its SHA-256 check covers them, and its printed lines don't change.
  - The page's Ask box test in `web/src/engine/ask.test.ts` adds both to its list of writes it must refuse with the graph unchanged.
- Why: another entry's "read-only" tool took a GQL `INSERT`. Ours never had it tried.
- Checked: the six tests in `tests/test_gql_insert_refused.py` pass, `scripts/mcp_ask.py` passes with the new probes (`tests/test_mcp_ask.py`), and Relate's subquery check refuses `INSERT` inside `EXISTS` ("writes are not allowed in subquery expressions"), the error the page's guard turns into "This box is read-only".

### Say only where an Ask link opens, and leave private families as they were

- What:
  - The line under Ask's results now says only where the person links open: "The person links open the land on December 31, 1921, its last date." When the query read a date before the land's first year, it says "The land starts in 1898, so the person links open it on the date it shows now."
  - `linkDate` leaves out anything that isn't a real calendar date, such as February 31, as the land would ignore it.
  - `web/src/ui/FamilyEntry.tsx` is back as it was, and so is the page's behavior with a family you started open: a link to a court owner shows your family.
- Why: a second Codex review.
  - The line had also said no later death was recorded, so the shares were the same. Jones v. Alexander records a 1950 death the graph refused to settle.
  - The FamilyEntry change showed the court land for an owner link, but the land's own worksheet and close buttons then went back to your family, which is a mix of the two.
  - How the page moves between a family you started and a court family is the web builder's family-menu work, so this change leaves it alone.
  - A saved link to another court family still closes a family you started, as any link that changes the court family does today.
- Checked: `web/src/ui/ask-graph.test.ts` adds the calendar case. `web/tests/e2e/ask.e2e.ts` pins Reed's link to `1921-12-31`, the line's exact words, the land's date and the slider's top year. A new test follows a Bell v. Carter link, which names the family and no date, to Mary A. Carter's paths. The private-family test is gone with the change it covered.

### Count only the read-only refusal, and probe a copy of the store

- What: `scripts/mcp_ask.py` accepts an `INSERT` as refused only when the answer is the read-only refusal ("Only MATCH queries are allowed", `WriteOnReadOnlyAccessDatabase` or "read-only"). A timeout or another error now fails the check. `tests/test_gql_insert_refused.py` sends each probe to a fresh copy of the committed store and checks the copy's SHA-256, so a door that stopped refusing writes could never change the real file.
- Why: the second Codex review found the check counted any error as a refusal, and the probes ran on `data/every-heir.rl` itself.
- Checked: `tests/test_gql_insert_refused.py` and `tests/test_mcp_ask.py` pass.

### Say what an Ask link asks for, and count only Relate's own refusal

- What:
  - The lines under Ask's results now say what the person links carry, not where the page lands: "The person links ask for December 31, 1921, the land's last date", or "The land starts in 1898, so the person links carry no date".
  - `scripts/mcp_ask.py` counts an `INSERT` as refused only on the MCP server's own refusal, "Only MATCH queries are allowed", which Relate 1.5.0 gives for both forms.
- Why: the third Codex review.
  - With a family you started open, or in a new tab, the page can land somewhere other than the line promised.
  - A date error whose text held the word "read-only" had passed as a refusal.
  - That review also found that a saved link to another court family closes an unsaved family you started. Any link that changes the court family does that today, and Ask only links within the family it reads, so it stays as it is.
- Checked: `tests/test_mcp_ask.py` checks the pattern against the refusal, a date error holding the word read-only, and a timeout. `web/tests/e2e/ask.e2e.ts` pins the new line's words.

### Say a recorded check in the ontology, the engine and the phones too

- What: the rest of the wording, inside the engine digest and the committed stores.
  - `ontology/every-heir.yaml` says a rule era is used in release once its quotes carry a recorded check. `person_checked` reads "Every quote carries a recorded check", and `person_problems` "What no recorded check covers yet". The property names stay.
  - `src/everyheir/engine.py`'s reason text says "no recorded check". `src/everyheir/rules.py`'s check problems say "the check by" and "no recorded check covers quotes".
  - `data/export/rules-only.json`'s note, written by `src/everyheir/export.py`, says a client settles in release only under eras with a recorded check.
  - The phones' copies of the engine's reason text in `android/core/.../Settle.kt` and `ios/EveryHeirCore/.../Settle.swift` say the same. That's strings only, and the mobile lane's re-bundle leaves them alone.
  - The engine digest moved (`docs/CHANGES-AFTER-SEAL.md`), and both store files are rebuilt, because the ontology lives inside them. `data/every-heir.rl`'s SHA-256 changes once, here, and the phones re-pin it in their re-bundle.
  - `tests/test_check_wording.py`'s allowlist now holds only records kept as they were: the recorded MCP session, the vector family names, the rules hash logs, this changelog and the test itself. The refusal code `not_person_checked` keeps its name, and the pattern doesn't match an underscore.
- Why: part B of the plan audit's fix. The ontology and the engine still read as a person checking each era.
- Checked: `tests/test_check_wording.py` passes with the shorter allowlist. No share, refusal code or holding changed: the exports, court results and vectors moved only in their digest, except three places in `rules-only.json` (the ontology's text, its note, and the `ga-1968-gap` era's check problem, now "no recorded check covers quotes") and two messages in `core-vectors.json`.

### Catch the phrase across a line break, and keep only the vector names out

- What:
  - `tests/test_check_wording.py` matches the phrase across a line break, which found one more in `src/everyheir/vectors.py`'s docstring, now reworded.
  - It lets through only the three vector family names the phones key on, and still reads the rest of each vector file.
  - It never opens the sealed court answers.
  - `web/src/evidence/store.json` and Android's `StoreParityTest` pin the rebuilt store's SHA-256.
- Why: a Codex review of the change above. It found the wrapped phrase, a whole-file exemption that would also have hidden a refusal message, the web build's stale store pin and the Android test's stale hash.
- Checked: `tests/test_check_wording.py` (with a wrapped-line case) and `tests/test_web_store_evidence.py` pass.

### Check that verify leaves the store's bytes as it found them

- What: `scripts/verify.py` hashes `data/every-heir.rl` before it works anything out and again at the end. It prints `PASS store data/every-heir.rl stayed <sha256> from start to end`, or fails with both hashes when they differ, or says the store is missing. The README's judge step says so.
- Why: rigor item 1. Verify reopens the store to work the facts out again, and the check proves that run wrote nothing to it.
- Checked: `tests/test_verify.py` covers all three. A store that stays passes and prints its hash. A `collect` that rewrites the store mid-run fails with both hashes, which is the negative control. A missing store fails. Both new tests failed before the change. The full-repo run still ends `verify: PASS (0 failed)`.

### Take --family as an id, never a path

- What: `everyheir holdings` matches `--family` against the family files by name, as `what-if` already did, instead of joining it onto `families/`. Before, `holdings --family ./reed-v-norman` settled Reed's family, because pathlib reads `./x` as `x`. It never left `families/`, but it accepted a path as an id.
- `tests/test_cli_family_paths.py` runs both commands with values that climb out of `families/` (`../facts/FACTS`), encode the climb (`..%2Ffacts%2FFACTS`), take a detour back in (`../families/reed-v-norman`, `./reed-v-norman`), give an absolute path, or name the sealed answers (`held-out-answers`). Each one is refused as an unknown family, exit 2, before any file is opened. The plain id still works.
- Why: rigor item 3. The traversal and encoded-path cases had no test.
- Checked: with the name match swapped back to a path join, 5 of the 14 cases fail. The encoded value names no file, so it is refused either way. With the match in place, all 14 pass, and so do the existing CLI, holdings and what-if tests.

### Put the judging criteria at a glance in the README

- What: the README has a "Judging criteria at a glance" table before the use case. It lists the Official Rules' five criteria with their points, each pointing at the README section or repo file that answers it, the same map `docs/JUDGES.md` gives.
- Why: rigor item 4. A judge reading only the README now meets the map near the top.
- Checked: `tests/test_readme_criteria.py` checks the table comes before the use case, holds the five criteria in order with their points (the list `tests/test_judges.py` pins), and that every anchor is a README heading and every repo link a file. It failed before the table was added. Each pointer's claim is already on the page it points to.

### Refuse an empty name or id at the MCP door, and say when families/ is empty

- What: `everyheir mcp` refuses a person, tract, spouse, child, parent or death id, a name or a tract name that is empty or only whitespace, as `bad_value` naming the field (`id: is empty.`), before the graph sees it. Before, `add_person` took `""` or `"  "` as an id or name, and `set_first_owner` took an empty person and tract. The check lives in `src/everyheir/mcp_server.py`, since the engine and the model test's tools are frozen. The README's MCP section says so.
- `everyheir holdings` on a `families/` folder with no family files says `which holds no family files`, instead of an empty list after "the families are:".
- Why: rigor item 5. The missing-store cases were covered. These empty inputs weren't, and the MCP one got through.
- Checked: `tests/test_mcp_blank_ids.py` covers 12 blank values across six tools, a refused person that is never entered, and an empty death list that still settles. 13 of its 14 tests failed before the change. `tests/test_mcp_server.py` still replays every recorded arm B run unchanged. A new case in `tests/test_cli_family_paths.py` covers the empty folder. The CLI already refused an empty, `null`, `[]` or `{}` family file with a named reason and no traceback.

### Fail a skipped test under CI, and name every skip's reason

- What: `tests/conftest.py` turns a skipped test into a failure when `CI` is set. The failure keeps the reason (`skipped under CI: relate CLI is not on PATH. ...`). CI installs every tool the suite uses, so a skip there is a test that never ran under a green check. Locally a skip stays a skip. The three `pytest.importorskip("anthropic")` calls now give a reason.
- Why: rigor item 6, the optional-tool audit. The suite has 8 skips, each waiting on a tool: uv, the relate CLI, Docker or the anthropic package. CI's last green main run skipped none of them, and this keeps it that way.
- Checked: `tests/test_ci_skips.py` walks every test file and requires a named reason on each `pytest.skip`, `importorskip`, `mark.skip` and `mark.skipif`. It also runs a skipping test in a scratch folder with this conftest: under `CI=true` it fails with the reason, without it it skips. Two of its four tests failed before the change. Every file with a skip passes under `CI=true` locally.

### Offer the store, its SHA-256 and the holdings query on the court check

- What: the page's court check (`#/check`) ends with "Ask the store yourself". It links `data/every-heir.rl` with the SHA-256 that `data/MANIFEST.sha256` pins beside it, links `cypher/holdings.cypher`, and shows the README's relate line that reads them.
  - `web/plugins/build-json.ts` copies both files to `downloads/` beside the page, after its existing check that the store matches its pin. The dev server serves them too.
  - One list, `web/src/ui/download-paths.ts`, feeds both the links and the copies.
  - Workbox never precaches `downloads/`, and `web/scripts/size-check.mjs` counts it as on demand and fails if it is ever precached. The 156 KB store stays out of the offline budget.
- Why: rigor item 6. A judge on the page can take the exact store to the relate CLI and check its hash without cloning.
- Checked: `web/src/ui/store-downloads.test.ts` checks that the shown hash is the manifest's pin and the hash of the committed bytes, and that each download is a committed file. The e2e test in `web/tests/e2e/check.e2e.ts` fetches both downloads from the built page. The store's SHA-256, computed in the browser, must equal the hash shown and the manifest line, the query must be byte for byte `cypher/holdings.cypher`, and the section must pass axe. Node is blocked on this machine, so vitest, the build and the e2e suite run in CI and in the orchestrator's web checks.

### Add the legal design and the practice-of-law note

- What: `docs/LEGAL_DESIGN.md` and `docs/UPL-NOTE.md`, drafts for review dated 2026-12-04, move into the repo on Stephen's go-ahead.
  - `LEGAL_DESIGN.md` lists the rules that keep Every Heir to information, not advice, each with the code that does it and the test that fails if it stops.
  - `UPL-NOTE.md` lines each design choice up with the words of O.C.G.A. 15-19-50 to 15-19-52 and says where the line is closest. It is not a legal opinion.
  - Their substance is unchanged. The note drops one citation of a private planning file, and both say "in this repo" where they said "on origin/main". Every Justia link stays labelled unofficial.
- The README's Georgia line links both.
- Seven rows in `claims/claims.yml` tie the docs' strongest code claims to their code and tests. Those claims are the CLI and MCP disclaimers, the lawyer-question prefix, the privacy notice, `connect-src 'self'`, the open-law refusal and the worksheet's owners line. The fact sheet's ledger count moves from 122 to 129.
- Why: the docs name code and tests as evidence, so they need checks that keep those names from rotting.
- Checked: `tests/test_legal_docs.py` checks that every path the docs cite exists, that every test they name (in either list form) is in the file named, and that every refusal code they cite is in `docs/refusals.json`. It also checks the 53 codes and their split by stage, the sealed 3 of 7, 0 and 4 against `facts/FACTS.json`, that every Justia line says unofficial, and that the README links both. `claims_grep` passes all seven new rows.

### Run the tests in parallel, and give the CI jobs 30 minutes

- What:
  - CI's tests step runs `uv run pytest -n auto`, with `pytest-xdist==3.8.0` added as a pinned dev dependency. `scripts/ci_local.sh` runs the same command, as `tests/test_ci_config.py` requires.
  - The `checks` and `web` jobs' `timeout-minutes` go from 15 to 30.
  - `requirements.txt`, the pip quick start's runtime list, doesn't change.
- Why: main's last four CI runs took 11.5 to 14.5 minutes, and PR #88's checks job was cancelled at exactly 15 minutes with every test passing (run 47415462756). The suite keeps growing.
- Checked:
  - Locally the full suite passes with 4 workers (1769 passed in 212 s) and with 8 (1769 passed in 161 s), against about 440 s on one, and `scripts/data_unchanged.sh` passes after each.
  - `tests/test_ci_config.py` checks both 30-minute caps, the parallel command and the pinned plugin.

### Add the Every Heir skill, and one real session with it

- What:
  - `skills/every-heir/SKILL.md` tells an agent how to say who owns a court family's land on a date. It runs `uv run everyheir holdings --family <id> --asof <date>` and reports every share with its statute line, the rule era and the assumptions it prints, or each refusal word for word. It says Georgia only and not legal advice, never works a share out itself, and never opens the sealed held-out answers.
  - `.claude-plugin/plugin.json` makes the repo a Claude Code plugin, so `claude --plugin-dir .` loads the skill for one session.
  - `docs/skill-session-real.md` is one real headless run with it, like `docs/mcp-session-real.md`:
    - The run was Claude Code 2.1.337 with `claude-sonnet-5-5` on my plan (`apiKeySource: none`), with only the skill and Bash, Bash allowed only `uv run everyheir holdings`, and no MCP server.
    - It asked about Roach v. Roach on 1998-09-13 and Bell v. Carter on 2026-12-04, and answered with Roach's six 1/6 shares and Bell's five `survivorship_unclear` refusals.
    - One extra `ls` call was refused by the permission check and never ran. The page says so.
    - Local paths are shortened, and nothing else changed.
  - The README's agent section links both.
- Why: queue item 8.
- Checked: `tests/test_skill_session_real.py` checks the skill's name, command and held-out rule, and the plugin name. From the raw stream it checks the model, no API key, the tools, no MCP and only built-in plugins beside this one, that the skill came first, and that Bash ran only the two holdings commands. It also checks that the answer shown is the stream's last message, that Roach's shares equal the export's owners on 1998-09-13, that Bell's refusal codes equal the export's, and that no local path is left.

### Copy the graph with relate pull and relate push, over loopback

- What: `scripts/loopback_copy.py` runs a pull and push round trip on this machine, with no Neo4j server. `relate serve --http` speaks the HTTP Query API v2 that both commands use.
  - It serves a copy of `data/every-heir.rl` read-only on 127.0.0.1, and `relate pull` copies its passed-to subgraph into a new store.
  - It serves an empty store writable on 127.0.0.1. `relate push --dry-run` sends nothing, so the target still holds 0 nodes.
  - `relate push` copies the pulled store in, and J. C. Reed's 1/2 from J. J. Reed is read back and compared with the export.
  - Both servers use `--auth none` on 127.0.0.1 only, and both stop before it exits. The committed store is only copied.
- Found on the way: in Relate 1.5.0, `relate push` from `data/every-heir.rl` stops with `a SHOW CONSTRAINTS row is missing list column "properties"`. The ontology's 16 relationship endpoint constraints carry no properties. Pull skips that kind of constraint, so the script pushes the pulled copy. A test pins the failure, so it flips when Relate fixes it.
- The README has a section for it, and `docs/commands.md` an entry.
- `scripts/relate_footprint.py` now finds pull and push in the README's commands, so the README and `docs/relate-notes.md` say 15 of Relate's 24 capability families are used: 12 in the code, and 3 only in README commands a test runs. The fact `relate.capability_families` moves from 14 to 15, and the README no longer gives "nothing to sync" as the reason pull and push go unused.
- Why: queue item 7.
- Checked: `tests/test_loopback_copy.py` runs the round trip. It checks every step's line against the README's block, that the committed store's bytes are unchanged, and that a push from a copy of the store fails with Relate's message. No `relate serve` process is left after the tests.

### Put all nine court families in one store, and ask across them

- What: `data/court-families.rl` holds all nine court families in one Relate store.
  - Built by `src/everyheir/court_store.py`: every family's people, links and holdings go into one graph, then each family's deaths settle in its file's order, as its own export settles them. No person or tract id is shared between two families.
  - `cypher/court/eras_across_families.cypher` asks which rule eras divided an estate across all of them, on how many tracts and how many deaths. The README's new "Ask across the court families" section gives the read-only relate line and what it prints.
  - `scripts/build_store.py` builds and checks the store like the other two: each family's owners at every as-of date against its export, and what it holds against a rebuild. `data/MANIFEST.sha256` pins it as built.
  - `data/every-heir.rl` and `data/rules-only.rl` are untouched.
- The engine digest doesn't move. `court_store.py` and `cypher/court/` sit outside it, since no settlement reads them, so the phones' bundles stay current. `tests/test_ontology.py` now also checks the labels and properties in `cypher/court/`.
- Why: queue item 6. A store holding every family lets one query answer across the court cases.
- Checked: `tests/test_court_store.py` passes.
  - `court_store.enter` makes exactly the graph `families.build_graph` makes, for each of the nine families.
  - The committed store holds all 65 people and every tract, and each family answers the same as its export at every date.
  - The cross-family query returns what the nine exports add up to: per era, the tracts and deaths reached down each family's chain of settled shares. Its rows come in era start order.
  - The README's relate line prints the README's block.
  - `build_store.py --check` reports the new store current.

### Refuse a shared id, and check every family's refusals in the court store

- What:
  - `court_store.build_folder` refuses to start when two families share a person or tract id, naming the id and both families. In one graph a shared tract would merge, and a shared person is refused as `duplicate_person`.
  - The court store's check now compares each family's replayed deaths, refusal codes included, with its export, as well as its owners at every as-of date. A refusal leaves the graph as it was, and four families have no as-of dates, so owners alone couldn't show a skipped refusal.
  - `tests/test_changes_after_seal.py` counts a commit as an engine change by the files the engine digest covers (`cypher/*.cypher`, not folders under `cypher/`). Before, it counted `cypher/court/` too.
- Why: a Codex review of the court store found both gaps by planting a shared tract id and by dropping Brittain's `election_unknown` death from the replay. Both passed the old check. The full gate found the digest mismatch.
- Checked: new tests in `tests/test_court_store.py`.
  - The combined graph settles all nine families exactly as their exports do, refusals included.
  - A rebuild that settles a family differently is named.
  - A shared tract or person id is refused before any store is written.
  - Over the history before this branch, the glob finds the same 17 engine commits as the folder pathspec did.

### Require one export per family, and write no court store that settles a family differently

- What:
  - The court store's check names a family with no export, an export with no family, and an export given twice, as well as a family whose deaths differ. Before, leaving a family's export out skipped its comparison.
  - `court_store.build` compares the build's replayed deaths with the exports before `relate clone`, and writes nothing when they differ. A detected mismatch could still be staged before.
  - `shared_ids` refuses a family id used twice, which would have merged two families' tracts and kept one death list.
- Why: round 2 of the Codex review found all three, each with a planted input.
- Checked: new tests in `tests/test_court_store.py` cover a family whose export is left out (named), a build whose replay differs from an export (refused, with no store written), and a family id used twice (refused before any store is written).

### Refuse an empty court store

- What: `court_store.replay_problems` reports "holds no court family" when it is given no family, so `court_store.build` writes nothing for an empty list instead of a store holding only the rules.
- Why: round 3 of the Codex review found that `replay_problems({}, [], [])` returned no problem.
- Checked: a new test in `tests/test_court_store.py` covers it, and `build` with no families raises before any store is written.

### Watch the judge's links every day through judging

- What: `.github/workflows/judge-monitor.yml` runs `scripts/judge_monitor.py` daily. The live page must open with its title. Every README link to this project's own page, repo, raw files or app listing must answer without a temporary redirect, a 401 or a 403, which is what a login wall or a private repo looks like. A permanent redirect is followed. Other sites' links are reported, never failed, since some refuse CI runners and archive.org answers a 302 to its mirrors. The monitor retires after 2026-12-18.
  - It checks nothing while the repo is private, unless it's started by hand with a `page_url`. A wrong URL must fail, which proves it can.
- Why: the CI-for-public item. A login wall or a private link would otherwise sit unnoticed through judging.
- Checked: `tests/test_judge_monitor.py` covers link extraction, which links are ours, a 301 followed, 302, 401, 403, 404 and a redirect loop, the page title, a wrong URL failing the run, another site's 403 only noted, and retirement. All without the network. One run by hand today failed exactly as expected while the repo is private: the page's 302 to Vercel's login, and 404s on the repo and both raw links.

### Run the browser suite and the judge's path once the repo is public

- What: `.github/workflows/public.yml` has three jobs that run on every push once the repo is public, where Actions minutes are free. Started by hand with `run_public_jobs`, they also run on the private repo, at billed minutes.
  - **e2e** builds the page and runs the Playwright suite in chromium, webkit and firefox.
  - **judge path (no uv)** runs the README's steps in a clean `python:3.13-bookworm` container: the quick start with Python alone, then `verify.py` from `.venv-pip`, with the relate CLI installed for step 3. `scripts/judge_path_check.py` checks that the output holds the README's expected line and ends with its "The last lines it prints" block.
  - **judge path (Windows, uv)** runs the quick start and `verify.py` with uv on `windows-2025`. Line-ending conversion is off, so the pinned hashes see the committed bytes, and output is UTF-8.
- `tests/test_ci_config.py` now allows `windows-2025` in this workflow only, and never a `-latest` image.
- Why: the CI-for-public item. A judge's own clone is the path that has to work.
- Checked: `tests/test_public_workflows.py` checks the three jobs, their gate, the by-hand input, every browser `playwright.config.ts` names, the judge path's order on its clean image, and the Windows settings. `tests/test_judge_path_check.py` covers the checker, and it passed on a real quick start run here. Both workflows parse as YAML. The jobs haven't run on GitHub yet: they wait for the repo to go public.

### Say how to report a security problem

- What: `SECURITY.md` asks for private reports through the repo's Report a vulnerability button, not a public issue. It names what counts (the page, the `everyheir` package and its MCP server, the phone apps) and says a wrong share is a rules bug for an issue. It holds no email address.
- Why: the CI-for-public item. A public repo needs a private way in.
- Checked: `tests/test_public_workflows.py` checks the button's name and that the file holds no address.

### Document the judge scripts in the command guide

- What: `docs/commands.md` has a section for `scripts/judge_monitor.py` and one for `scripts/judge_path_check.py`. Each gives its exit codes and why the guide doesn't run it: one fetches the network, the other reads a file. `tests/test_env_parity.py` names `PAGE_URL` as a variable only the monitor's workflow sets, not one the product reads.
- Why: the full gate found both scripts missing from the guide and `PAGE_URL` missing from `.env.example`.
- Checked: `tests/test_commands_doc.py` and `tests/test_env_parity.py` pass.

### Let the container judge path read its checkout, and call a git failure what it is

- What: two changes.
  - The `judge path (no uv)` job runs in `python:3.13-bookworm` as root, but the checkout belongs to the runner's user. Once `actions/checkout`'s own setting was gone, git refused it ("dubious ownership"). A new step marks `$GITHUB_WORKSPACE` safe before the README's steps run. A judge's own clone is theirs, so this is container setup, not a README step.
  - `scripts/claims_grep.py` `_in_repo` now raises when `git check-ignore` exits with anything other than 0 or 1. Before, git's failure read as "not ignored = no", so every claim printed "surface README.md is not in the repo".
- Why: the first public run of `public.yml` on main (run 47433717560, 38c086c) failed "Verify with Python alone" with 131 such lines. The Windows judge path passed.
- Checked: `tests/test_claims_ledger.py` gains a test that a folder git can't read raises "git check-ignore failed for 'README.md'". It failed before the fix (`DID NOT RAISE`). `tests/test_public_workflows.py` and `tests/test_verify.py` pass.

### Install pdftotext for the public e2e job

- What: `public.yml`'s e2e job installs `poppler-utils` before the browser suite, checks `pdftotext` is on PATH and prints its version. `web/tests/e2e/worksheet.e2e.ts` reads the worksheet PDF's text with it.
- Why: main's first public push run (47434058218) failed the e2e job with 2 failures, both `Error: spawnSync pdftotext ENOENT`. The runner image has no poppler-utils, and the job never ran while the repo was private. The test keeps failing, not skipping, when the tool is missing.
- Checked: `tests/test_public_workflows.py` and `tests/test_ci_config.py` pass. This PR's own public run shows the e2e job.

### Quote the nearest-degree rule in the 1998 and 2022 eras

- What: nine quotes from O.C.G.A. 53-2-1 go into `ga-ocga-53-2-1` (from Code release 85) and `ga-ocga-53-2-1-2022` (from release 86): half-blood (b)(2), nearest-degree (c)(2), parents-second-degree (c)(4), siblings-third-degree and nieces-and-nephews (c)(5), grandparents-fourth-degree (c)(6), uncles-and-aunts-fifth-degree and first-cousins (c)(7), and remote-degrees (c)(8). Each text appears exactly once in its file, and every old quote object is unchanged. `rules/current.json` records the new rules hash.
- Both eras' recorded checks bind the era's digest, so they no longer count until the new checks are recorded in the next commits. Release mode refuses these eras' deaths in between, on this branch only.
- Why: remote heirs need the statute text each share rests on.
- Checked: both eras still verify against their sources. The orchestrator's delegated cross-check of all nine texts passed (exact and once in r85, r86 and an independent r70 copy, with cites confirmed against a numbered copy).

### Record the checks of the nearest-degree quotes

- What: both eras that now quote the nearest-degree rule carry new recorded checks, bound to their new rule digests.
  - Stephen's own check of the nine new quotes, his word relayed verbatim by the orchestrator: "checked".
  - The orchestrator's delegated check of every quote in each era (14 in `ga-ocga-53-2-1`, 19 in `ga-ocga-53-2-1-2022`), under Stephen's delegation words of 2026-12-02.
  - The earlier checks named the old digests, so they no longer counted and are replaced. Git history and `rules/current.json` keep them.
- Why: an era settles in release mode only when a recorded check covers every quote, and adding quotes changed both digests.
- Checked: `load_rules()` reads both eras as verified and checked with no problems. Replayed in release mode, Roach v. Roach, Gigger v. White and Frady v. Irvin settle exactly as their committed exports do.

### Keep the earlier checks as superseded records

- What:
  - The checks the nearest-degree quotes made stale go back into `person_checks`, unchanged except for `"superseded": "2026-12-04"`: the 1998 era's delegated check and Stephen's own read of the 53-2-1(c)(1), (c)(3) and (b)(1) quotes, both of 2026-12-02, and the 2022 era's delegated check of 2026-12-03.
  - `rules.check_people` skips a superseded check, so it neither counts nor blocks, and the rule digest doesn't bind `person_checks`, so the new checks still hold.
  - `docs/law.md`'s status line adds a sentence saying who read or cross-checked which quotes before the quotes changed. The page stays true about Stephen's own reads: four 53-2-1 quotes on 2026-12-02, and the nine nearest-degree quotes on 2026-12-04.
  - Stephen's new check gives the time from the orchestrator's log stamp, about 16:15 EST, with the relay at 16:20 and the record at 16:21.
- Why: the previous commit dropped those checks, and the law page builds its line from checks, so it would have lost his first read.
- Checked: `tests/test_rules.py` shows that a superseded check neither counts nor blocks (dropping them changes nothing, and alone they cover nothing). It also checks that the law page names the earlier reads with their dates. Both eras still read as verified and checked.

### Settle remote heirs by degree, and a child born after the death under the after-born rule

- What: the engine (`src/everyheir/engine.py`, `cypher/remote_kin.cypher`) settles a death that left no surviving spouse and no line of descent, in an era that quotes the nearest-degree rule (the 1998 and 2022 eras), by O.C.G.A. 53-2-1(c). The classes go in order, and each share names its quote:
  - the parents equally (`parents-second-degree`);
  - else the siblings equally, with a dead sibling's descendants taking its share per stirpes (`siblings-third-degree`), or, when no sibling survives, the nieces and nephews in equal shares, with a dead niece's or nephew's descendants per stirpes (`nieces-and-nephews`);
  - else the grandparents equally (`grandparents-fourth-degree`);
  - else the uncles and aunts equally, with only a dead uncle's or aunt's children taking his or her share (`uncles-and-aunts-fifth-degree`), or, when none survives, the first cousins equally (`first-cousins`);
  - else the surviving relatives with the fewest steps up to a common ancestor and down (`remote-degrees`).
  - The half-blood count as the whole-blood, and the line says so and quotes (b)(2). A relative the record can't place, or one reached by two lines, refuses with the existing codes. A relative who died with the decedent follows the simultaneous-death rule.
  - Every CHILD_OF link a share uses, and each parent's not having abandoned the decedent as a minor, is printed as an assumption.
- With no relative at all, the refusal stays `no_heirs_in_scope`, worded "no spouse, descendant or other relative in the record survived" in those two eras. Older eras keep "other relatives are not covered".
- A child born after the death, in an era that quotes `after-born-children`, settles as a child in being at the death when the record shows the birth within ten months of the earliest possible death day and the child alive at least six days after its latest possible birth day (so 120 hours or more, whatever the hours). Conception before the death is taken as entered, and said so. Outside those terms it stays `posthumous_child`, with a message saying what the record doesn't show. Older eras keep "not modeled".
- The settle path's checks and write now sit in one `_finish` that both paths use, unchanged.
- Why: queue item 10, before submit.
- Checked: `tests/test_remote_heirs.py` (19 tests) covers each class, the per stirpes and per capita splits, half-blood, the remote degree, survivorship, two lines, an older era, a spouse still taking alone, and the shares written and read back as holdings. `tests/test_engine.py` covers the after-born terms and the two no-heirs wordings, and the existing engine tests pass unchanged.

### Add the remote heirs vectors and one spec page per rule

- What:
  - `vectors/remote-heirs.json`, written by `python -m everyheir.remote_vectors` (with `--check`), holds 20 made-up families built by hand in the export format, with the Python engine's outcomes in release mode. The page's worker and both phones replay them to prove they settle these deaths the same way. They cover:
    - both parents, one parent, a parent the record can't place;
    - siblings per stirpes, nieces and nephews per capita, a dead niece's descendants, a half-blood sibling;
    - grandparents, uncles and aunts (only a dead one's children take), first cousins;
    - the fewest steps up and down, and a tie at a remote degree;
    - two lines, a parent who died with the decedent, no relative at all;
    - an older era that doesn't quote the rule, the 2022 era;
    - a later death that passes the inherited share by descent;
    - a child born within ten months and alive after, and one born eleven months after.
  - `docs/remote-heirs/` has one page per rule (nearest-degree, parents, siblings, nieces and nephews, half-blood, grandparents, uncles and aunts, first cousins, remote degrees, after-born children). Each holds the quote word for word, exactly what the engine does with it for a port to match, the refusals, and the families that exercise it, plus an index page.
- Why: the web builder ports this to `settle.ts` and the mobile lane to `Settle.kt` and `Settle.swift` for build 12, and each proves parity on these families.
- Checked: `tests/test_remote_vectors.py` checks that the file is a fresh build, every share rule is exercised and so are the refusals, the half-blood, after-born and simultaneous-death lines appear, each page quotes its rule word for word from `rules/georgia.json`, every family a page names exists, every family is named by a page whose rule it settles by, and every vector is marked test data.

### Reword the refusals the nearest-degree rule changed, and keep the model test's prompts as sent

- What:
  - The refusal catalog (`src/everyheir/refusals.py`, written to `docs/refusals.json` and `docs/refusals.md`) now says what four codes mean after this change:
    - `no_heirs_in_scope`: no spouse, descendant or other relative in the record survived, and before 1998 only a spouse and descendants are covered. The fix is to add a surviving relative from 1998 on.
    - `posthumous_child`: from 1998 a child born after the death counts within the quoted terms, and before 1998 it isn't built. The fix is to check the birth date and add a day the child was alive.
    - `born_after` now names other relatives too, and `two_lines_of_descent` names the relatives who would inherit.
  - Still 53 codes.
  - The model test was registered with the old words, so `REGISTERED_WORDING` keeps them for those four codes, as it does for `not_person_checked`.
  - `modeltest/facts.py` leaves the nine new quotes out of the prompts (`LATER_QUOTES`), as `LATER_CODES` does for a later code, so every registered prompt stays byte for byte as sent.
- Why: the catalog said other relatives and posthumous children weren't covered, which is no longer true for the 1998 and 2022 eras.
- Checked: `tests/test_refusals.py`, `tests/test_refusals_page.py`, `tests/test_mcp_server.py` (every recorded arm B run replays unchanged), `tests/test_modeltest_offline.py` (the committed prompts are the ones the code sends) and `tests/test_check_wording.py` pass.

### Fix the remote heirs findings from the first Codex review

- What:
  - **Uncles and aunts:** a dead uncle's or aunt's child whose survival the record can't show now stops the answer (`survivorship_unclear`). Before, the aunt took everything.
  - **Two lines:** they count only through people who all died first, and a sibling, uncle or aunt who is also a dead one's child counts as two lines. So a half-sibling who is also a dead sibling's child is refused instead of taking twice, and two lines below siblings who take don't stop the split. The uncle tree stops at the first cousins, since only they can take there.
  - **After-born children:**
    - A child must live seven days past the latest possible birth day, not six. Six can be 119 hours across a spring clock change.
    - A birth on the ten-month anniversary day refuses, since whether that day is within ten months isn't settled. The edge-case catalog already recorded that.
    - Conception before the death is now an assumption the result names ("a family has no field to record"), not "as entered".
  - **Parents:** the abandonment line is now worded as an assumption too.
  - **Half-blood:** the line says the parent in common is "in the record" and that the share is the same either way.
  - **30-generation bound:** a death whose record reaches past the relative reads refuses as `descent_too_deep` (`cypher/kin_over_bound.cypher`), so no relative at an equal degree is cut off. The catalog reason now says above or below; the model test keeps the registered words.
  - **Store quotes:** a store whose era quotes other text than `rules/georgia.json` is refused (`unverified_era`), for the era a death falls in and for a what-if era (`cypher/what_if_era.cypher` now returns the quotes).
  - **Superseded checks:** each must still name who, when, which known quotes and in whose words, or the era isn't person-checked.
  - **Law page:** it now says which eras settle a death on the nearest relatives, and per era what the engine does.
  - **Vectors:** `vectors/remote-heirs.json` gains 8 families, one per fixed case, and the spec pages name them.
- Why: Codex (gpt-6.2-astra, max effort) found 4 high and 8 medium issues in the remote heirs engine, each reproduced against the code.
  - Two were narrowed. The after-born child keeps settling, on an assumption the result names: refusing it would make the rule unreachable, since a family has no conception field.
  - A collateral relative born after the death still refuses (`born_after`). No quote covers that relative, and one conceived before the death may count.
- Checked:
  - New tests in `tests/test_remote_heirs.py`, `tests/test_engine.py` (the clock change), `tests/test_rules.py`, `tests/test_law.py` and `tests/test_descent_bound.py`. Each failed before the fix.
  - `tests/test_edge_cases.py` was updated: the twin alive later now counts, and the twin who died within four days still refuses.
  - `tests/test_death_context.py` now scans `survivorship_lines` as well.

### Rebuild everything the remote heirs engine digest moves

- What:
  - The engine digest moved from `3f1d0210` to `db240a5b`, and the rules hash to `71a55025`, so everything that records them is rebuilt: the three stores and the manifest, the ten exports, both court results, the random, from-empty and remote heirs vectors, both iOS vector files, the own-family vectors, the web store evidence and rule checks, the MCP session page, and the README's rollback and what-if output.
  - The stores each gain the 18 new quote nodes (nine quotes in each of two eras) and their QUOTES links: 94 nodes and 97 relationships in `data/every-heir.rl`.
  - `sources/pages.json` gains a readable page row for each new quote.
  - `docs/CHANGES-AFTER-SEAL.md` names 85783bf, 7933ff7, d5e63c6 and 2c008be with the digest each leaves.
- Results:
  - No court family's deaths changed: each export differs only in its two digests.
  - The core vector `1998-posthumous-child` now settles, half to each child, under the after-born rule.
  - In `vectors/from-empty.json`, c4's death refuses `survivorship_unclear`, since the record doesn't show the sibling c3 outlived c4.
  - The README's dies-tomorrow example for J. C. Reed (2022 era) now refuses `survivorship_unclear`: the record gives seven of the relatives who'd take no date after his death. `docs/mobile.md` says 29 settle and 31 refuse across 22 codes, with 221 settled shares.
- Checked:
  - The full suite, except the FACTS checks, which the next commit rebuilds.
  - `scripts/build_store.py --check` passes.

### Rebuild FACTS and the command guide for the remote heirs engine

- What: `facts/FACTS.json`, `docs/FACTS.md` and `docs/fact-sheet.md` are rebuilt on 9106b8a: the store now holds 94 nodes and 97 relationships. `docs/commands.md` is written fresh on that tree.
- Checked: `make_facts.py --check`, `write_fact_sheet.py --check`, `write_commands_md.py --check` and `scripts/verify.py` pass.

### Fix the remote heirs findings from the second Codex review

- What:
  - **Status order** (`cypher/descendants.cypher`, `cypher/baseline_descendants.cypher`, `cypher/remote_kin.cypher`): a person known to have died before the decedent, or seen alive on a day before the death, is placed by that fact, not held up as `birth_unclear` by a birth range that overlaps the death. Every client reads these statuses from the same files.
  - **Depth guard** (`cypher/kin_over_bound.cypher`): asks by the shortest route. An ancestor 31 steps up by its shortest route, or a descendant 31 steps below an ancestor in reach. A long route to someone a short one reaches no longer refuses, and a family with many routes to one person stays fast (15 ms at 32 generations of shared parents).
  - **Store quotes:** compared by text too, since a quote's SHA-256 is its source file's. `cypher/what_if_era.cypher` returns the text.
  - **Two lines:** refuse only when a share could reach the relative.
  - **Assumptions:** a share's assumptions name the links of the line it passes down, not the first path the query returned.
  - **After-born:**
    - The ten months count from a day the decedent was known alive when the record has one.
    - The refusal and the assumption line now state the actual test: before the ten-month anniversary, and alive at least seven days after the birth, read on one clock. The decedent's dates are read only when an after-born child exists.
    - A date past the last a date can hold refuses instead of raising.
  - **Superseded checks:** one whose `superseded` isn't a YYYY-MM-DD date, or any check whose `quotes` isn't a list of ids, is a problem, not a crash.
  - **Law page:** says "an earlier era that settles deaths".
- Why:
  - Codex round 2 (gpt-6.2-astra, max effort) reported 13 findings. Ten are fixed here.
  - Its first high finding, the starter store refusing, was the stores at 2c008be before 9106b8a rebuilt them.
  - Its web mismatch is the pending web port.
  - Its time-zone case (born in American Samoa, died in Samoa) is outside the engine's one-clock reading of dates, which the after-born page now states.
- Checked:
  - New tests in `tests/test_remote_heirs.py`, `tests/test_engine.py`, `tests/test_rules.py` and `tests/test_law.py`, each from a Codex reproduction. Each failed before its fix.
  - The depth guard was timed on 12, 20, 31 and 32 generations of shared parents.

### Rebuild the outputs for the second round's engine digest

- What: the engine digest moved to `c84545bc`, so the ten exports, the manifest, both court results, the random and from-empty vectors and both iOS vector files are rebuilt. The three stores are unchanged.
- Results: no court family's deaths changed. `core-vectors.json` changes only the after-born assumption line's wording, and every other file only its digests.
- Checked: the full suite and `scripts/build_store.py --check`, except the FACTS checks, which the next commit rebuilds.

### Rebuild FACTS and the command guide on 40dcdd9

- What: `facts/FACTS.json`, `docs/FACTS.md` and `docs/fact-sheet.md` are rebuilt on 40dcdd9, and `docs/commands.md` is written fresh on that tree.
- Checked: `make_facts.py --check`, `write_fact_sheet.py --check`, `write_commands_md.py --check` and `scripts/verify.py` pass.

### Search the law by its own words with a Relate full-text index

- What:
  - **The index:** every store holds the full-text index `quote_text` over each Quote node's text, from the statutes and the court opinions the rules quote. Relate's English analyzer stems words, so "widow" finds Seymour v. Presley's "widows". `Graph.new` creates it (`cypher/quote_text_index.cypher`).
  - **The query:** `cypher/search_quotes.cypher` takes `$q` and returns `quote`, `era`, `cite` and `source` for each era or survivorship rule that quotes a match, best match first.
  - **Input rule:** `src/everyheir/search.py` cuts a person's text to runs of letters and digits two or more long before it's sent, since Relate's parser refuses an empty query, parentheses and an escaped hyphen, and a lone "s" matches nearly every quote.
  - **Stale check:** `store.indexes` (`cypher/store_indexes.cypher`) makes `scripts/build_store.py --check` find a store without the index stale.
  - **README:** a "Search the law" section with a relate CLI line and its output, a Relate primitives row, and the footprint line at 16 of 24 families (13 in the code).
  - **Claims:** three rows in `claims/claims.yml`.
- Why: full-text search was a Relate primitive this project listed as unused, and the law is the one place a person looks things up by words, not by family links. The web page can add a search box on this query.
- Checked: `tests/test_search_quotes.py`. It failed before the index existed.
  - The index is in every committed store, with the English analyzer.
  - "half-blood" finds O.C.G.A. 53-2-1(b)(2) in the 1998 and 2022 eras, and "widow" finds the Seymour quote in the 1968 and 1969 eras.
  - A word no quote holds finds nothing, and text with parentheses and apostrophes still searches cleanly.
  - A store copy with the index dropped is stale.
  - The README line prints what the README shows.

### Rebuild the outputs for the search engine digest

- What:
  - The three stores now hold the `quote_text` index, and the manifest pins them as built.
  - The engine digest moved to `e8c86e5a`, so the ten exports, both court results, the random, from-empty and remote heirs vectors, both iOS vector files and the web store evidence are rebuilt.
- Results: no share, refusal or holding changed. Every export's deaths and every vector's outcomes are the same, and only digests moved.
- Checked: the full suite and `scripts/build_store.py --check`, except the FACTS checks, which the next commit rebuilds.

### Rebuild FACTS and the command guide on b72f96e

- What: FACTS, the fact sheet and the command guide are rebuilt on b72f96e. `relate.capability_families` is now 16 (13 in code).
- Checked: `make_facts.py --check`, `write_fact_sheet.py --check`, `write_commands_md.py --check` and `scripts/verify.py` pass.

### Read a named-era what-if from one death-context query, and pin it in a vector

- What:
  - `cypher/what_if_death_context.cypher` is `death_context.cypher` with the era chosen by id: the era `everyheir what-if --death X --era E` names. It returns the same fields, so a client settles a named-era question with the same code as a real death. An unknown id gives no era, refused `no_era`.
  - `Graph.what_if` reads the named era from it (`_settle_using` takes the context query to read), in place of `cypher/what_if_era.cypher`, which is removed.
  - `vectors/what-if-era.json`, written by `python -m everyheir.what_if_vectors` (with `--check`), pins the query's row and the Python engine's answer for J. J. Reed's death in Reed v. Norman under three eras:
    - `ga-1969-widow-takes`: Rachel Norman Reed and J. C. Reed take 1/2 each;
    - `ga-1968-gap`: `rule_date_disputed`;
    - `no-such-era`: `no_era`.
- Why: the web page can port a named-era settle mode against one query and one vector.
- Checked:
  - `tests/test_what_if_context.py`: the named era comes back whatever the death date, with the same fields as `death_context`; an unknown id gives none; `what_if` answers from it; the vector file is a fresh build covering a settle, a refusal and an unknown era.
  - `tests/test_what_if.py` and the README what-if blocks pass unchanged.

### Fix the remote heirs findings from the third Codex review

- What:
  - **Depth guard:** `cypher/kin_over_bound.cypher` refuses on any route of 31 steps again. The round-two shortest-route guard let a 31-link line of people who died first go unread when a short route through a living sibling reached the same heir, and gave that sibling everything. Its exact count makes a long route to someone a short one reaches refuse, the safe side.
  - **Status order** (`cypher/descendants.cypher`, `cypher/baseline_descendants.cypher`, `cypher/remote_kin.cypher`): a day alive that comes before the earliest possible birth contradicts the birth range and no longer shows the birth came before the death.
  - **Death together:** when the shares come out the same whichever died first, no simultaneous-death rule is needed and none is cited.
  - **Uncle tree:** only a head's own child counts as a second line, since an uncle's grandchild can't take under (c)(7).
  - **Vectors:** `vectors/remote-heirs.json` gains 5 families, one per fix, and the spec page says each rule.
- Why: Codex round 3 (gpt-6.2-astra, max effort), the last round, found 2 high and 5 medium issues, each reproduced.
  - The two highs were wrong shares and are fixed, with two of the mediums.
  - Three mediums are left as limits, each a refusal, never a wrong share: the path count `remote_kin.cypher` reads grows fast on a family where many generations share the same parents, and a sighting of the decedent or of an after-born child doesn't yet narrow the other's dates.
- Checked: new tests in `tests/test_remote_heirs.py` from the Codex reproductions, each failing before its fix. The round-two depth test now expects the refusal.

### Pin the search word rule in a vector the page can import

- What: `vectors/search-terms.json`, written by `python -m everyheir.search` (with `--check`), lists 11 inputs a person might type, with the words `src/everyheir/search.py` sends and the quotes each finds on `data/every-heir.rl`.
  - "half-blood" sends `half blood` and finds (b)(2) in both eras.
  - "widow's" and "(widow's)" send `widow`.
  - "blood:x" sends `blood`, where raw it reads as a field query that finds nothing.
  - "+ -", "a" and an empty box send nothing.
- Why: the web builder's probe found Relate's parser (Python and WASM alike) refuses an escaped hyphen, quoted phrases, parentheses and the `+` and `-` modifiers, and reads `word:x` as a field. The rule keeps runs of letters and digits two or more long. An apostrophe ends a word, because "widow's" sent whole matches the "s" in nearly every quote.
- Checked: `tests/test_search_quotes.py` checks the vector file is a fresh build, and that "half-blood", "blood:x" and "+ -" search as described.

### Rebuild the outputs for the what-if and third-round engine digest

- What: the engine digest moved to `86ca4f64`, so the ten exports, the manifest, both court results, the random and from-empty vectors and both iOS vector files are rebuilt. The stores are unchanged.
- Results: no share, refusal or holding changed. Every export's deaths and every vector's outcomes are the same, and only digests moved.
- Checked: the full suite and `scripts/build_store.py --check`, except the FACTS checks, which the next commit rebuilds.

### Rebuild FACTS and the command guide on f5fe85e

- What: FACTS, the fact sheet and the command guide are rebuilt on f5fe85e.
- Checked: `make_facts.py --check`, `write_fact_sheet.py --check`, `write_commands_md.py --check` and `scripts/verify.py` pass.

### Try the newest relate-db daily, without gating anything

- What: `.github/workflows/relate-next.yml` runs daily (08:23 UTC) and by hand.
  - It installs the newest relate-db from PyPI over the lock, prints its version, and opens every committed store: `scripts/store_opens.py` on `data/every-heir.rl`, and a read-only node count on each `data/*.rl`.
  - It runs the suite through `.venv/bin/python`, so uv doesn't sync it back to the lock.
  - The job has `continue-on-error`, so it never fails a run. It keeps the pinned relate CLI 1.5.0 (`relate-forward.yml` already tries the newest CLI), and it retires after 2026-12-17 by checking the date itself.
  - The judge path and `scripts/relate_version_assert.py` stay pinned to 1.5.0.
- Why: the organizers said judges use the stable version at judging time unless the README pins one. The README pins 1.5.0, and this shows early whether a newer release, such as one with our upstream fixes, still opens the stores and passes the suite.
- Checked:
  - `tests/test_relate_next_workflow.py` checks the triggers, the offset minute, the retire check on every later step, `continue-on-error`, the install order, the pinned CLI, the suite command, and the store opening.
  - The store-opening step, run as bash receives it, opened all three stores locally (156, 94 and 82 nodes).

### Fix the remote heirs findings from the fourth Codex review

- What:
  - **Status order** (`cypher/descendants.cypher`, `cypher/baseline_descendants.cypher`, `cypher/remote_kin.cypher`): a day seen alive no longer proves a birth came before the death. It still could contradict the family: a child "seen" in 1965, five years before the parent who died was born, took half the estate. A death before the decedent's still places a person, since a birth comes before its own death. A relative whose birth range overlaps the death and who was only seen alive before it is refused (`birth_unclear`) again.
  - **Depth guard:** `cypher/kin_over_bound.cypher` walks down in its own MATCH, as `remote_kin.cypher` does, so a 31-link route that comes back down links the walk up used counts toward the bound.
  - **Vectors:** `vectors/remote-heirs.json`'s death-together family gives the sibling an exact birth, so it still exercises the same-either-way rule.
- Why: Codex round 4, scoped to round three's two high fixes, found one high (a wrong share from a contradictory sighting) and one medium. This is the last review round: the fixes only refuse more.
- Checked: new tests in `tests/test_remote_heirs.py` for the sighting before a parent's birth and the route back down the line, each failing before the fix. The round-two cousin test now expects the refusal for the sighting case.

### Rebuild the outputs for the fourth round's engine digest

- What: the engine digest moved to `a8dcf003`, so the ten exports, the manifest, both court results, the random and from-empty vectors and both iOS vector files are rebuilt.
- Results: no share, refusal or holding changed, and only digests moved.
- Checked: the full suite and `scripts/build_store.py --check`, except the FACTS checks, which the next commit rebuilds.

### Rebuild FACTS and the command guide on 18a64139

- What: FACTS, the fact sheet and the command guide are rebuilt on 18a64139.
- Checked: `make_facts.py --check`, `write_fact_sheet.py --check`, `write_commands_md.py --check` and `scripts/verify.py` pass.

### Keep the page's from-empty test on its own rule until it ports remote heirs

- What: `web/src/engine/own-family.test.ts` replays `vectors/from-empty.json` through the page's worker. On the one step the engine now settles by degree (step 24, `settle_all`, which refuses c4), it expects the page's old code, `no_heirs_in_scope`, instead of the engine's `survivorship_unclear`. Every other step is still expected exactly as the vector has it.
  - The test also checks that the vector itself says `survivorship_unclear` there.
  - A named check, "the page now settles remote heirs: remove PRE_REMOTE_HEIRS", fails once the web port lands, so the pin is removed then.
  - The page itself doesn't change.
- Why: #100's web job (run 47444966778) failed on that step. The page's port of remote heirs is the web lane's next batch, and #100 stays engine-only until then.
- Checked: the vector on main differs from this one only at that step, and only by the refusal code. Node can't run in this workspace, so the web job in CI is the check.

### Name the same parent in a half-blood line whatever the hash seed

- What: when an uncle or aunt shares one parent with each of the decedent's parents, `plan_by_degree` walked those parents as a Python set, so the half-blood line named one parent or the other depending on `PYTHONHASHSEED`. It now walks them in sorted order and names the last, which is how the phones take it. The shares never differed. `vectors/remote-heirs.json` gains the family `remote-half-uncle-both-parents`, and the half-blood spec page says the rule.
- Why: the phone lane's Codex pass reproduced the line naming one parent with seed 1 and the other with seed 0, so the vectors and the phones could disagree on the text.
- Checked: `tests/test_remote_heirs.py` runs the family in three processes with hash seeds 0, 1 and 2 and requires one line naming q. It failed before the fix with two different lines.

### Rebuild the outputs for the half-blood fix's engine digest

- What: the engine digest moved to `3339f051`, so the ten exports, the manifest, both court results, the random and from-empty vectors and both iOS vector files are rebuilt.
- Results: no share, refusal or holding changed, and only digests moved.
- Checked: the full suite and `scripts/build_store.py --check`, except the FACTS checks, which the next commit rebuilds.

### Rebuild FACTS and the command guide on f542be90

- What: FACTS, the fact sheet and the command guide are rebuilt on f542be90.
- Checked: `make_facts.py --check`, `write_fact_sheet.py --check`, `write_commands_md.py --check` and `scripts/verify.py` pass.

### Catch a search port whose word rule is ASCII

- What: `vectors/search-terms.json` gains three inputs, with the words `src/everyheir/search.py` sends for each and the quotes they find:
  - "half_blood" sends `half blood`;
  - "née" sends `née`;
  - "naïve widow" sends `naïve widow` and finds the Seymour quote.
- Why: the word rule is Unicode letters and digits two or more long, with no underscore (`[^\W_]{2,}`). A port written as ASCII `\w{2,}` passed all 11 earlier inputs, but keeps "half_blood" whole and drops or splits accented letters ("née" sends nothing, "année" sends `ann`).
- Checked: `tests/test_search_quotes.py` requires the three inputs, with the words and quotes above, and that an ASCII `\w{2,}` rule sends other words for each of them. The vector file is a fresh build.

### Put the model test with the graph story, add earlier work and porting to the README

- What:
  - **Limits:** the first screen points at them.
  - **Model test:** "The model test" moves up beside J. C. Reed's two paths.
  - **Repetition:** two bullets under "Where Relate runs" that repeated "Why this mode" are cut.
  - **AI use and earlier work:** "How I used AI" becomes the organizers' template heading and moves before the phone apps, as the template orders it. The approved paragraph is unchanged. A second paragraph gives the contest window from the Official Rules, says the repository starts with commit `81dc777` on December 2, 2026 with no history before it, and points at what I didn't write: the packages, the sources and the idea.
  - **Porting:** a short "Port it to another state" section names the rules file, the quote ids the engine keys on, the scripts that fetch sources and record checks, and the court check.
- Why: the rules ask entries to disclose earlier work, and the template has a heading for it. The template's order also keeps Limits near the end, so the first screen links to them.
- Checked:
  - `tests/test_contest_window.py` checks the window against the Official Rules' dates, and that the history has one first commit, the one the README names, dated as it says, with no commit before the window.
  - `tests/test_readme_porting.py` checks every file, function, quote id and script the porting steps name against the code.
  - `tests/test_readme.py` and `tests/test_readme_ai_use.py` follow the renamed section.
  - The full suite, `claims_grep.py` and `verify.py` pass.

### Name the remote heirs limits in the README

- What: three Limits lines, and one widened.
  - A day seen alive doesn't place a birth: a relative whose birth range overlaps the death is refused as `birth_unclear` even when seen alive before it, and a death before the decedent's does place them.
  - A relative born after the death, other than the decedent's own child, is refused as `born_after`.
  - Dates carry no time zone, and the after-born rule counts seven days for 120 hours.
  - The every-path line now covers the relative reads too.
- Why: the Codex reviews of remote heirs left these as limits (each a refusal, never a wrong share), and the README didn't say so.
- Checked: `tests/test_readme.py` checks each line against the code. `descendants.cypher` and `remote_kin.cypher` test a death before the decedent's and no sighting for `birth_unclear`, `_blocked` refuses `born_after`, and `AFTER_BIRTH_DAYS` is 7.

### Say in the UPL note that the phone worksheets ask the same questions

- What: `docs/UPL-NOTE.md`'s "Ask your lawyer" row now says the web worksheet and the phone worksheets end with the same questions for a lawyer, and that the App Store builds up to 1.2 (11) predate them, matching the README line build 12 shipped. It used to say the phone worksheets have no questions.
- Why: build 12 (#102) put the web worksheet's questions on both phone worksheets, and `tests/test_web_copy.py` checks them byte for byte across the three.
- Checked: `tests/test_legal_docs.py` passes, with every path the note names present.

### Guard the facts freeze

- What: `scripts/facts_freeze.py`.
  - `--record` writes `facts/FREEZE.json` from the committed `facts/FACTS.json`: the commit it froze, the key count, every fact's value, and a SHA-256 over those values. It refuses when the working copy differs from HEAD.
  - `--check` fails, naming each key, on a removed, added or changed value. It also fails on fewer keys than recorded or none at all, on a freeze file whose hash or count doesn't match its values, and when the named commit's own `facts/FACTS.json` holds other values or can't be read.
  - Provenance (`built_at_commit`, `built_on`, `note`) and each fact's tag, wording and source never count, so a rebuild that moves only those passes.
  - Before 2026-12-08T15:00Z (10:00 AM ET) a missing freeze file prints "not frozen yet" and passes. From then on it fails.
  - The record step becomes its own "Freeze facts" commit at T7, so the file names its parent.
- Why: after the T7 freeze, any number the README, the film or the Devpost page quotes can't drift without a deliberate re-record that shows up in review.
- How: Codex CLI built it to a written spec, on its own branch, and I reviewed the diff. On top of its 18 tests I added a record and check on a copy of the real 165-value fact sheet, switched bad arguments to exit 2 like the other scripts, and listed the script in `docs/commands.md`. `tests/test_freeze_wording.py` now accepts a freeze sentence that names `facts/FREEZE.json` or the script, since that's the facts freeze and not a rules hash.
- Checked: `tests/test_facts_freeze.py` (19 tests) covers each failure above, the deadline to the second, the record's refusals, and the real repository (not frozen yet before T7).

### Cite the same chain in any entry order

- What: `cypher/remote_kin.cypher` now orders by `up, down, id, ancestor, up_path, down_path`. The old order stopped at the ancestor, so two equally short chains to the same relative through the same ancestor came back in the order the links were entered. Python and the page enter them in different orders, so the "birth child" assumption lines could cite different chains, both real. The shares never differed.
  - `vectors/remote-heirs.json` gains `remote-equal-chains`, whose q links are entered before its p links, so only the sorted path lists pick the chain through p.
  - The remote-degrees spec page says the rule.
- Why: the web lane's port review reproduced it on both engines (links X to Q, X to P, P to A, Q to B, A to G, B to G, U to G).
- Checked: `tests/test_remote_heirs.py` settles that family with its links entered in both orders, and both cite the chain through p. It failed before the fix, citing the chain through q.

### Rebuild the outputs for the chain-order engine digest

- What: the engine digest moved to `7cba63f6`, so the ten exports, the manifest, both court results, the random and from-empty vectors and both iOS vector files are rebuilt.
- Results: no share, refusal or holding changed. `core-vectors.json` gains the `remote-equal-chains` family, and lists `remote_kin` rows in the new order for `remote-two-lines` and `remote-cousins-two-lines-below`: the same rows, sorted. Every other file moved only in its digests.
- Checked: the full suite and `scripts/build_store.py --check`, except the FACTS checks, which the next commit rebuilds.

### Rebuild FACTS and the command guide on 31cc4dc3

- What: FACTS, the fact sheet and the command guide are rebuilt on 31cc4dc3.
- Checked: `make_facts.py --check`, `write_fact_sheet.py --check`, `write_commands_md.py --check` and `scripts/verify.py` pass.

### Count the equal-chains family in docs/mobile.md

- What: `docs/mobile.md` says 35 remote heirs families (36 deaths, 24 settled, owners at 24 dates), and the core vectors 96 deaths in 89 families, 53 settled, with 265 settled shares.
- Checked: `tests/test_mobile_doc_counts.py` recounts each from the files and passes.

### Move the README's deep sections into docs/

- What: the README goes from 810 to 487 lines. Sections move into four new pages with their text unchanged, each replaced by a link:
  - `docs/engine.md`: what Relate decides and what Python decides, the questions the graph answers, the rollback check, and the test-data commands;
  - `docs/try-it.md`: the court-family query, what-if, entering a family with MCP, pull and push over loopback, the holdings plan, the CSV seed, and the deep half of "Ask the store yourself" (no-clone loading, tract ids, the MCP checks, the recorded agent session, the skills, Bolt);
  - `docs/porting.md`: porting to another state;
  - `docs/licenses.md`: the third-party package and font table.
  The README keeps the first screen, every generated block, the template headings and the Relate lines a judge runs, and lists the try-it pages in one place. The relate-notes bullet points at `docs/relate-notes.md` for the issues filed.
- Readers follow the text: 23 tests, 20 claims rows (`surface` only), the page's build-time reader of the questions table (`web/plugins/readme-facts.ts`, with the Dockerfile copying `docs/engine.md`), the judge monitor's link check, and the Relate footprint, which counts command lines in the README and `docs/try-it.md`. Its sentence says so in the README and `docs/relate-notes.md`.
- Why: the README was 810 lines, and judges skim. About 450 is the floor, since the generated blocks, the CLAIMS block and the template must stay in the README and the run-it lines carry the Relate criterion.
- How: Codex CLI moved the text to a written spec, and I reviewed the diff. A line-by-line check finds every old README line in the README or a new page, apart from headings one level down, links given `../` for their new folder, and two lines I replaced on purpose. On review I also gathered the scattered link lines into one list, wrote the relate-notes bullet in the README's first person, and corrected the footprint sentence, which still said "only in README commands".
- Checked: the full suite (1967 passed locally; Codex's sandbox couldn't open loopback sockets or git hardlinks for 16 of them), `claims_grep.py`, `verify.py`, the results, court families, FACTS and fact sheet checks. Node can't run here, so CI's web job and e2e check the page's reader.

### Say at the top that no model works out a share, and gloss the blind test in plain words

- What: a cold read of the first screen found two things that misled.
  - The Claude Opus 5.5 table sat right under the court results, so it read as if a model runs the app. The README now says near the top that no AI model works out a share and that Claude runs only in the optional model test. The model test's table moves into "The model test" section, below the judge itinerary, as its own generated block between `MODEL-RESULTS` markers.
  - "3 matched, 0 mismatched, 4 refused" read as failure. A plain sentence under the court table, written from FACTS, now says the engine answered 3 of 7 and none was wrong, and names why it refused each of the other 4, in the words of `docs/refusals.json`. It also says one figure carries two reasons.
  - Each `court.sealed.refused.<code>` fact now says it counts figures with that code among their reasons. A figure counts under each of its reasons, so the reasons add up to 5 against 4 refusals. Only the wording changes, no value.
- How: `scripts/write_readme_results.py` writes two blocks, the court block with the gloss and the model block. The gloss stops on a refusal code with no plain words, and on reasons that count fewer figures than were refused. `scripts/make_facts.py` rewords the reason facts. "The model test above" becomes "below" in the README and `scripts/verify.py`.
- Tests:
  - the model table sits in its own section below the itinerary, and the top block holds none of it;
  - the no-model line sits above the results, and neither phone app names Anthropic (the engine, scripts and page were already checked). I proved it red by planting `api.anthropic.com` in a Swift file;
  - the gloss's exact words, how it follows the facts, and its two refusals;
  - every plain reason is a code `docs/refusals.json` explains;
  - the reason facts add up to the refusals plus one for each extra reason in the sealed result, and say so. I watched it fail on the old wording first.
  The claims ledger gains `top-no-model-works-out-a-share`.

### Check both README results blocks in verify.py

- What: `scripts/verify.py` re-rendered only the court block after the model table moved into its own block, so a drifted number in the model table would have passed. It now renders both blocks and compares the page to them. The registered-model test counted `claude-opus-5-5` exactly once in "The model test", and the section now names it twice (the table and the API line), so it checks that every model named there is the registered one.
- Checked: `tests/test_verify.py::test_the_pages_fail_when_a_published_number_drifts` changes a cell in the model table and failed until verify read both blocks. Then the full suite.

### Answer five points from a judge's cold read of the README

- What, each from a cold read of the README at e39d04e and checked against the files:
  - The first screen didn't say why 8 held-out cases give 7 figures, or why the model test uses 5. The court block now says 3 of the 8 cases have no figure the court decided, so the 7 figures come from the other 5, and those 5 are the model test's families. `scripts/write_readme_results.py` writes it only while FACTS agrees: the model test's families are the cases minus those with no decided figure, and its targets are the decided figures. A test checks the family names against the sealed recompute and `eval/scoring.json`.
  - The model test's sentence about the 15 read as a contradiction. It now says that in 15 of the 20 runs where the facts don't decide the share, Claude alone still printed a number, and that number matched the court's. The facts it was given don't say who died first, so they support no number. The graph stopped on all 20. The page's model-test card says the same (`web/src/ui/ModelTestTable.tsx`), with `tests/test_web_copy.py` and `web/tests/e2e/check.e2e.ts` following it.
  - The primitives table cut the descendants predicate off partway. It now shows the whole predicate as two literals, one per line of `cypher/descendants.cypher`, because `claims_grep` finds each literal on one source line. A test checks that the two together are the predicate in the file. The ledger gains `primitive-or-exists-died-with`, and the row's purpose now names people who died together.
  - The phone rows in "What leaves this device" now say why nothing leaves. Relate runs inside each app, from the official Relate Swift package 1.5.0 (`ios/project.yml`) or the official relate-android library (`android/app/build.gradle.kts`). A test reads both build files.
  - Trimmed for skimming. The footprint paragraph becomes one sentence and a link. Its list of the 8 unused families and why moves, unchanged, under the table in `docs/relate-notes.md`. The `ci_local` paragraph moves below the keyless quick start.
- Checked: the touched tests and the claims ledger first, then the full gate. Each new test failed before its change.

### Run the browser suite in four shards

- What: `public.yml`'s browser suite runs as `e2e-shard`, a matrix of four jobs (`fail-fast: false`), each running `npm --prefix web run e2e -- --shard=N/4` with its own install, build and servers. Each keeps its failed tests' traces under its own artifact name. A job still named `e2e` needs the shards, runs even when one failed or was cancelled, and passes only when their combined result is `success`. The project list, workers (2) and retries (none) are unchanged.
- Why: the suite ran all eight Playwright projects in one job, 45.7 min of a ~47 min run (run 47488121040). The merge gates read the `e2e` check by name, so it stays one check.
- Checked: `tests/test_public_workflows.py` pins the four shards, the shard run command, the per-shard artifact, and the `e2e` check's `needs`, `if` and success test. With the old workflow, 4 of its tests fail. The PR's own CI run gives each shard's counts and times, and a throwaway branch with one test forced to fail shows `e2e` going red.

### Check each shard from the run's job list in the e2e check

- What: `public.yml`'s `e2e` check reads the run's own job list (`gh api .../jobs?filter=latest`, with `actions: read`) and runs `scripts/e2e_shards_check.py`. Each of the four shard jobs must be listed once, have passed, and have passed its "Browser suite" step. The shards' combined `needs` result is still checked as well.
- Why: Codex's review of the sharding change raised two gaps. GitHub has been reported to cancel a matrix leg that never got a runner while a job that needs it still passed. And the workflow test still passed if a shard was dropped from the matrix or its suite step was skipped. Either way a quarter of the suite could go untested while `e2e` read green. The job list shows each shard on its own.
- Checked: `tests/test_e2e_shards_check.py` covers four green shards (pass), and fails for a cancelled, failed, skipped or missing shard, one listed twice, a shard whose suite step was skipped or is missing, another shard count, and a truncated job list. `tests/test_public_workflows.py` ties the checker's shard count to the matrix and to `--shard=N/4`. With the previous workflow it fails, and with a three-leg matrix it fails too. The full suite passes (2004), and `docs/commands.md` gains the script's section.

### Retry the shard check's job list, and require it to be whole

- What: the `e2e` check fetches the run's job list up to three times, 10 s apart, before failing. `scripts/e2e_shards_check.py` fails a job list with no `total_count`. The workflow test requires the checker step to have no `if:` of its own and the combined-result step to keep `if: always()`. The offline reload in `web/tests/e2e/offline.e2e.ts` keeps the 5 s default wait.
- Why: Codex's second review found no false green, and three low items. One failed API request turned a passing suite red. A job list without `total_count` skipped the completeness check. The workflow test still passed with `if: false` on the checker step. And the 20 s wait also covered a reload in a browser already running, where the cold-start reason doesn't apply.
- Checked: with `if: false` on the checker step the workflow test fails, and with the previous checker the new `total_count` test fails. Full pytest; offline e2e.

### Make main_green.py read every workflow that runs on push to main

- What: `scripts/main_green.py` read only `ci.yml` and `e2e.yml`, and `e2e.yml` is now `public.yml`. So a main SHA could read GREEN while Public's e2e was red or still running. Codex found this while reviewing the e2e sharding PR. The script now:
  - reads every workflow file committed at the SHA, ci.yml first;
  - requires each one whose push trigger covers the branch: today `ci.yml` and `public.yml`, while `time-first-answer.yml` pushes only on `bench/**`;
  - floors each workflow on its jobs as the file defines them. A matrix job counts once per combination, named the way GitHub names its check-run, so the sharded Public (#114) floors at 7: four shards, the `e2e` aggregator and the two judge paths;
  - counts a job with no `name:` under its id. Before, it was skipped, which lowered the floor;
  - stops the verdict on a matrix built with include, exclude or an expression, on a push filtered by path, and on a branch pattern it can't match, rather than guessing a floor.
- Checked: new tests for a green CI and Public, a red Public, a missing Public run, a cancelled shard, a shard with no check-run, matrix counting and naming, unnamed jobs, push branch filters, and the real workflows. The end-to-end test fails once Public's run is red. Live and read-only: f0e12b4 read NOT GREEN while its Public e2e was still running, which the old script read as green. e39d04e read GREEN on all five jobs.

### Close the false greens a review found in main_green.py

- What, from a Codex adversarial review of #115 (round 1). I reproduced all six against the code first.
  1. The hand-written workflow parser missed valid YAML: a block event list with `push`, a branches list at its key's own indent, and `- main # comment`. Each made a required workflow silently not required, and with none left the verdict read GREEN on nothing. Workflow files are now parsed with `yaml.safe_load`. The `on` key is read as `"on"` or as YAML 1.1's `true`, and a file with neither, or both, stops the verdict. A trigger, push key, filter or branch pattern it can't read stops the verdict too, and so does an empty set of required workflows.
  2. Runs were matched by display name, so two files sharing a name shared one run. Each required file now finds its runs by its workflow path, the exact SHA, the push event and the branch.
  3. Any check-run with a matching name counted toward the floor, even one from another workflow. Now:
     - each expected job in a green push run is joined to its own check-run by id, read from the job's `check_run_url`, and each id counts once;
     - slots are distinct push runs (a dispatch run fills none), read from each run's latest attempt;
     - jobs that share a name need that many jobs.
  4. `timing: # comment` dropped an unnamed job, and a quoted second matrix axis shrank the legs. Jobs and legs now come from the parsed YAML. A matrix with include, exclude, an expression, a list or map value, a float, no values, or a name using a key it doesn't list stops the verdict, and so does a job that calls a reusable workflow.
  5. All three API reads stopped at 100 records. Each list is now read page by page. A page without its list or total, a total the pages don't reach, or a page that adds nothing stops the verdict. That last one also ends a read that would otherwise loop.
  6. `--runs 0` or a negative value passed an empty record. The CLI refuses values below 1 (exit 2), and so does the verdict.
- Dependency: PyYAML 6.0.3 joins the dev group only, pinned with hashes in `uv.lock`, and the script uses only `yaml.safe_load`. All 39 locked files come from files.pythonhosted.org, and their sha256 hashes match PyPI's published digests for 6.0.3. `requirements.txt`, the judge's pip path, is unchanged, and `uv export --no-dev` still matches it. A mypy override covers PyYAML's missing type hints.
- Checked: the rewritten tests (68) cover each finding, a red job on a second page, a green 101-job run, and the real workflows. Run against the old script, 51 of them fail. Live and read-only: e39d04e reads GREEN, 5c3eee2 reads NOT GREEN while Public runs, and `--runs 2` on e39d04e finds one push run per workflow, since GitHub's merge commit had no lane push.

### Read workflow file names whole in main_green.py

- What, from a Gemini review of #115 (round 2), confirmed in the code: `git ls-tree --name-only` split on whitespace and C-quoted non-ASCII names. So `deploy ci.yml` broke into tokens, and `café.yml` came back as `"caf\303\251.yml"` and failed the suffix check. Either way a required workflow dropped out and the verdict could read GREEN. The listing is now `git ls-tree -z`, split on NUL, with each entry's mode and type. A `.yml` or `.yaml` entry that isn't a regular file, an entry it can't read, or a file `git show` can't read stops the verdict. Git output is decoded as strict UTF-8.
- Checked: a repo with `deploy ci.yml` and `café.yml` beside ci.yml requires all three. A failing job in either reads NOT GREEN, and so does a missing run of either. A directory named `nested.yml` stops the verdict by name. 70 main_green tests, then the full gate.

### Give the README's first lines one thing to do and say Relate does the sum

- What: right under the live demo link, before the pitch and the results block, the README gives one action, "Open the page and tap J. C. Reed: two lines, 1/2 + 1/8 = 5/8, each with the statute line behind it." Next it says Relate works out that 5/8 itself: the Georgia rule at each death gives that death's split, and `cypher/holdings.cypher` multiplies the fractions along each `PASSED_TO` line and adds the lines up. A cold read of another entry's README showed it reaches one action within five lines. Ours opened with statistics.
- How it's checked:
  - The page's own e2e tests already pin every string in the action. `path.e2e.ts` taps J. C. Reed on the default page and expects line products `1/2` and `1/8` and the sum `1/2 + 1/8 = 5/8`, and `land.e2e.ts` expects two `§ 2452(4)` citation links in that view. A README test checks those assertions are still there.
  - `tests/test_holdings.py` runs holdings.cypher through the engine on Reed v. Norman and gets 5/8 over 2 lines.
  - The pitch test now expects the live demo, the action, the Relate line, then the pitch.
  - Two claims rows join the ledger.
- New guard: `tests/test_export_quotes.py`. Every share in the committed exports (26 across 10 families) cites a clause of the era that settled its death, and the clause fits the share: the spouse line exactly for a spouse, the children line for a descendant. It failed on a planted wrong quote id.

### Say in the README that the worksheet lists papers to gather

- What: one line under Use case: the worksheet lists a death certificate for each death on an owner's path and a marriage record for each share to a spouse, each naming the owners whose paths use it and the Georgia office to ask. The claims ledger row `worksheet-papers-to-gather` ties it to "Papers to gather" in `web/src/ui/PapersToGather.tsx` and to `web/tests/e2e/worksheet-papers.e2e.ts::worksheet_lists_papers_to_gather_with_their_owners`. `docs/fact-sheet.md` counts the new row.
- Why: the worksheet's papers list is new on the web, and each judge-facing claim has a ledger row checked against the code.
- Checked: `scripts/claims_grep.py` passes with the row; `scripts/write_fact_sheet.py --check`.

### Say what a table could do too, and what the graph adds

- What: `docs/engine.md` gains "Could a table do this?", and the README's "How it uses Relate" points at it in one sentence. The section says plainly that a table with recursive SQL can walk a family and list who could inherit, since that's a closure over parent links. Then it names what the graph does here that a table wouldn't do as plainly:
  - J. C. Reed's two paths multiplied and added in `holdings.cypher` along `PASSED_TO`, 1/2 + 1/8 = 5/8;
  - the rule era and quote stored on each `PASSED_TO` edge, so the path is the reason;
  - the `ANY SHORTEST` guards against loops and same-line marriages;
  - each death settled in its own transaction, with a what-if that always rolls back and checks the node and edge counts;
  - the same `cypher/` files run by the page, both phone apps and the CLI.
  It ends with what the graph isn't needed for: Python takes the rule era and applies the statute to each death. A cold read of another entry's README showed it answers "could recursive SQL do this?" honestly, and ours had no such section.
- Checked: `tests/test_why_a_graph.py` pins every claim to the file that does it: the holdings pattern, product and grouping, the edge fields, both guards, the what-if's rollback and count check, the iPhone bundle path, Android's asset copy, the web build's folder, and the engine table's era row. Each test failed before the section existed. The claims ledger gains `why-a-graph-two-paths`.
- Swept the README, every `docs/` page and AGENTS.md for TODO, FIXME, "draft" and agent-to-user phrasing. (Corrected later: the first sweep read nothing. One pattern used `\b`, which `git grep -E` doesn't support, and the other walked no `docs/` file. See "Correct the judge-facing sweep note" below.)

### See J. C. Reed's paths in Neo4j Browser

- What: a "See the paths in Neo4j Browser" section in `docs/try-it.md`, with a 2x screenshot at `docs/img/neo4j-browser-jc-reed.png` and one README link. With the Bolt server already in that file running, it serves Neo4j's own Browser build (`neo4j-browser` 5.26.2 from npm, packed and unpacked in a temporary folder) on 127.0.0.1:8095 and connects with `bolt://127.0.0.1:7687` and no authentication. It then runs `cypher/owner_paths.cypher` for J. C. Reed on 1920-12-31, returning the paths, so Browser draws both lines from the Reed premises.
- Why the local build: the hosted Browser at browser.neo4j.io offers only `bolt+s://`, `neo4j+s://` and `https://`, and `http://browser.neo4j.io` redirects to HTTPS. `relate serve` has no TLS, so the hosted Browser can't reach it. Served from loopback, Browser offers `bolt://`, and Relate's default WebSocket origins already admit loopback with `--auth none`, so the server command is unchanged. Adding `--ws-allow-origin https://browser.neo4j.io` replaces that default and refuses the loopback Browser with a 403.
- Checked: every command was run on a fresh clone of main (21c4471): the Bolt command as written, the npm pack and server line as written, then the steps and the Cypher block in Playwright's Chromium. The screenshot is that run. `npm pack` verified the tarball's sha512 against the registry. `tests/test_browser_door.py` runs the section's query read-only on the committed store and checks its paths match `cypher/owner_paths.cypher` for J. C. Reed, each from the Reed premises over HELD then PASSED_TO. It also pins the Browser line, the steps, the image and the README link. It fails with the query's date set to 1899-12-31 and with a wrong image path.
- Review (Codex, one round, 2 mediums, both fixed): `cd "$(mktemp -d)"` carried on in the current folder when mktemp failed, so npm pack and tar could write into the checkout. The line is now `d="$(mktemp -d)" && cd "$d"`, which stops; a stubbed failing mktemp proved both forms in bash and zsh. The test pinned only the line's start and end, so a wrong tarball name passed. It now pins the whole line and fails on `tar -xzf wrong.tgz`. The fixed line was run again on the fresh clone and served Browser on 127.0.0.1:8095.

### Add relatedb/relate#1329 and check the issue count against GitHub's list

- What: Stephen filed relatedb/relate#1329: the hosted Neo4j Browser can't reach `relate serve` over Bolt, because serve has no TLS but its help lists browser.neo4j.io as a default origin. It joins the table in `docs/relate-notes.md` as open. The counts now read "Five of the eight are merged upstream" in the notes and "the eight issues I filed on Relate" in the README. Before, the count was typed by hand in both places and in the test's issue tuple.
- How: `scripts/relate_issues.py --write` saves what `gh issue list -R relatedb/relate --author StephenSook --state all` prints in `docs/relate-issues.json`. With no argument, the script checks offline:
  - one notes row per listed issue;
  - each row "Open" exactly when GitHub says open, and "Merged upstream" exactly when GitHub closed it as completed;
  - an issue closed for any other reason fails;
  - the count words in the notes and the README.
  `--live` also reads GitHub again and fails when the saved list has drifted. `tests/test_relate_notes.py` now takes its issue list from the saved file, and the map of fixing pull requests must cover exactly those issues.
- Checked: the list was read on 2026-12-05 (8 issues: 5 closed as completed, 3 open). Relate's latest release is still v1.5.0, so "none is in a release yet" stands. New tests fail on a new issue, an issue merged but shown open, one closed as not planned, a stale count word and a drifted live list. They failed before the list was saved. FACTS holds no issue count, so it doesn't change.

### Check the primitives table itself, not a second list of the same literals

- What: the README listed the 21 code literals twice, once in the Relate primitives table and once as a bullet list under it, which `scripts/claims_grep.py` read. The CLAIMS markers now wrap the table, and `read_claims` takes every backticked literal in a body row's first cell, in order. The bullet list is gone. A list block still reads as before, so the self-test and the ledger tests keep working.
- Why: a judge reading the README met the same 21 lines twice in a row.
- Checked: `python3 scripts/claims_grep.py` and `--selftest` pass and still find all 21 literals in application code. `tests/test_claims_ledger.py` gains a table read (a comma inside a literal stays in it) and four refused tables: no divider, a row with no literal, a duplicate and `REPLACE_ME`. `tests/test_readme.py` now checks that the block is the table and that no bullet list follows it.

### Credit the engine with the model test's refusals, and say why Claude's numbers matched

- What: two README sentences said "the graph stopped" on the 20 held-out answers the recorded facts don't decide. The graph alone doesn't refuse: Relate walks the family and Python's settle code turns the missing fact into a refusal (`cc.replay`, which `Session.answer` reads). Both now say "the engine refused all 20 ... and named the missing fact". `verify.relate_sentence` builds the first one and writes "k times out of n" if the counts ever differ. The model test paragraph also read as if Claude was right and marked wrong. It now says the court decided from the whole case, while Claude saw only the recorded facts and never the opinion (eval/PREREG.md: neither arm sees an opinion's text), and counts the 15 of 20 as answers, not runs (4 undecided targets times 5 runs).
- Kept: the sentence the web page's model-test card shares word for word ("Claude alone still printed a number. Each time the number matched the court's ..."), so `tests/test_web_copy.py` still holds. The card's own "the graph stopped" line is web copy and isn't changed here.
- Checked: `scripts/write_readme_results.py --check` and `scripts/verify.py` pass. `tests/test_readme_results.py` pins both new sentences and now fails on "the graph stopped" or "the graph refused" anywhere in the README.

### Lead the court results with one plain sentence, and stop calling the held-out test blind

- What: the first cell of the README's court table held a commit hash, three counts and two intervals, under the name "Sealed blind test". The block now opens with one sentence a judge can repeat: "Checked on 8 Georgia court cases: the engine answered 3 of the 7 court figures and got all 3 right. It refused the other 4 and named the missing fact. It gave no wrong answer." The table holds only counts. Under it come why it refused, then "What was sealed" with the commit and its date, then the intervals.
- Why the name changed: the engine's predictions were committed before the court's answer file was added, but the opinions, which state the figures, were already in `sources/`. "Blind" claimed more than that. The block now says so in those words and calls it the held-out test. The `Sealed blind result` line `everyheir check-opinions` prints is left as it is.
- How: `write_readme_results.py` gains `lead`, which refuses when matched, wrong and refused don't add up to the figures, and words a wrong answer, a single answer and no answer. The sealed sentence is written only while `results/held-out-sealed.json` holds the three hashes it names (engine, rules, answer file). Its date is a new fact, `court.sealed.committed_on`, the author date git shows for `2da54fc` (2026-12-02), so it isn't typed by hand.
- Checked: `make_facts.py --check`, `write_readme_results.py --check` and `verify.py` pass. New tests cover the lead's wording for three other outcomes, a sum that doesn't add up, a missing hash and the block's order, and that the block never says "blind".

### Say the store's size and how many rule eras are checked, from the facts

- What: the README never said how big the committed store is or how many of the Georgia rule eras the engine may use. A new STORE block in "How it uses Relate" says it in one paragraph: 94 nodes and 97 relationships of 7 types, 8 rule eras, 6 of them checked, and that by default a death in either of the other 2 is refused. It names who can make the recorded check, as the fact counts it: my own read, or a cross-check against a second copy by a Claude session I handed the check to.
- How: `write_readme_results.py` writes the block from `graph.nodes`, `graph.relationships`, `graph.relationship_types`, `rules.eras` and `rules.eras_checked`, words one, two or more unchecked eras, and stops when the checked count can't be said or the fact no longer counts both kinds of check. `verify.py` checks it as a page, like the other blocks.
- Checked: `write_readme_results.py --check` and `verify.py` pass. A new test runs `Graph._checked_era` in release mode on each era that isn't both verified and checked (ga-before-1863, ga-1968-gap) and gets a refusal for each, so the "refused" sentence rests on the engine, not on the count alone.

### Say whose list the 24 Relate capability families are, and where the other 3 are found

- What: the README said `scripts/relate_footprint.py` "finds 16 of Relate's 24 capability families", which reads like an official Neo4j list. The 24 are the script's own grouping. The sentence now says so, and names the 3 families found only in command lines (agent skill, Bolt or HTTP, and pull and push). The fact `relate.capability_families_in_code` and the fact sheet said those 3 were "only in README commands". All 3 are in `docs/try-it.md`, so both now say "the README or docs/try-it.md", as the script itself prints.
- Checked: `make_facts.py --check`, `write_fact_sheet.py --check` and `verify.py` pass, with 16 and 13 unchanged. `tests/test_readme.py` builds the sentence from the footprint, names the command-only families from it, and checks each of their hits is in one of those two pages.

### Move the CLI checks and the law search out of the README, into docs/try-it.md

- What: "Check it yourself with the relate CLI" and "Search the law" move, word for word, to the end of `docs/try-it.md`. The README's primitives table and troubleshooting list now link there. Their tests (`tests/test_relate_cli_block.py`, `tests/test_search_quotes.py`) and four claims rows now read `docs/try-it.md`.
- Why: the README was 507 lines, and these two blocks are extra ways in, not the steps a judge runs first. `docs/try-it.md` already holds the other extra ways.
- Checked: both tests still run every line on the committed store and compare the printed output. `claims_grep.py` passes. `relate_footprint.py` still finds 16 of 24, 13 in code, because both pages count as command lines.

### Move the CI notes and the model test's re-run caveat out of the README

- What: the Setup section carried a paragraph on `scripts/ci_local.sh`, Node, the gitleaks pin and the Python pin. It moves word for word to a new `docs/ci.md`, which also names CI's two jobs, and Setup links there in one sentence. The model test's long sentence on the 1982 and 1985 eras (why a keyed run of the registered cases stops before any model call, and the smoke run) moves to a new "Run the registered test today" section in `eval/RUN-COMMANDS.md`, split into short sentences. The README keeps the one step a re-run needs: check out `d897c19` first, with a link to the reason. Its other model test lines merge into two paragraphs.
- Why: Setup should hold only the steps a judge runs, and the re-run sentence didn't read on one pass.
- Checked: `tests/test_ci_local_readme.py` and `tests/test_python_pin.py` read `docs/ci.md`, and the first also checks the README links it. `tests/test_run_commands.py` still finds exactly the two registered blocks. Every claims row on the model test's lines still holds.

### Keep five limits in the README, move the rest to docs/limits.md, and drop a stale one

- What: the README's Limits list had 19 bullets. It keeps the five that matter most when someone tries it: deeds and a year's support (now led by deeds), adoption, the mother-link refusal, renunciation, and running the quick start in WSL on Windows. The other 13 move word for word to a new `docs/limits.md`, which the README links. The bullet "iPhone version 1.1 on the App Store marries every spouse to the first holder" is dropped: version 1.2 (build 11), on the App Store since December 5, 2026, adds "Married to" on each marriage row (`docs/mobile.md`, the 1.2 row and its read-back).
- Checked: the limits tests in `tests/test_readme.py`, `tests/test_eras_1982_1997.py` and `tests/test_inheritance_assumptions.py` read the page each line is on now. A new test checks the README keeps exactly five bullets, links the page, and repeats none of the page's bullets. The two scale claims rows (121 deaths in under 5 seconds) now name `docs/limits.md`.
- Note: open PR #122 also drops the 1.1 line, in the README. Whichever merges second gets a small conflict in the Limits section.

### Open the README on the family's problem, and say plainly what Relate does and what Python does

- What: the README opened on J. C. Reed's 5/8 and `PASSED_TO` before saying who it's for. It now opens: "Your family inherited land in Georgia and nobody left a will. Now every heir owns a piece, and nobody can say who owns how much." The live demo and the J. C. Reed line follow, then what Every Heir lets you do, then "A worksheet to bring to a lawyer, not legal advice." Then one paragraph on the split: Relate's holdings query multiplies the fractions down each line and adds the lines up, and Python reads each death's Georgia rule, works out that split and refuses when the record can't settle it.
- Also in this change:
  - "How it uses Relate" spells the split out: the quantified path, the `date($as_of)` filter, and Euclid's algorithm in a bounded `reduce`, because Relate 1.5.0 has no gcd function.
  - "Where Relate runs" says what each client actually does. All four load their Cypher from `cypher/` and read owners with `holdings.cypher`, but they draw each owner's lines of descent differently: the page with `owner_path_steps.cypher`, Android from the `PASSED_TO` edges in Kotlin, and the iPhone from its settlement plans in Swift. The old line said every client runs its queries on `data/every-heir.rl`, which the page doesn't open.
  - It names each client's Relate build: `relate-db` and the `relate` CLI 1.5.0, `@relate/relate-wasm` 1.5.0, the Relate Swift package 1.5.0, and relate-android 1.5.1 built from the relatedb/relate commit that merged PR #1108 (checked with `gh api repos/relatedb/relate/pulls/1108`: merge commit `567c79367b47`). The old line said "It's pinned to Relate 1.5.0" for all of it, and the privacy table called the Android build "the official relate-android library".
  - The 444,172 figure now says it counts land parcels across the whole U.S., from LightBox parcel records, and isn't a count of families or a Georgia number.
  - The quick start's notes call the `Sealed blind result` line the held-out test and say what "blind" means there.
  - "has no history before it" now reads "no commit in it is dated before the contest opened", which is what `tests/test_contest_window.py` checks.
  - Rebuild the data said `data/MANIFEST.sha256` pins "both" committed `.rl` files. It pins three (`tests/test_readme_surfaces.py` lists them), so it now says "the committed `.rl` files".
  - The Ask the store yourself section sits under Where the data lives again, and Docker Compose follows the quick start.
- Kept as it was: the phone apps paragraph, so open PR #122 can change its App Store line without a conflict there. The README went from 507 lines to 415, with five blocks moved to `docs/`.
- Checked: every README test passes (768). New tests in `tests/test_readme_surfaces.py` pin each sentence about the clients to the code that does it (the loaders, `paths.ts`, `FamilyStore.kt`, `Worksheet.swift`) and each build to its pin (`pyproject.toml`, `web/package.json`, `ios/project.yml`, `android/relate-android.lock`). `tests/test_readme.py` checks the new opening order. The opening sentence passes the first-clause check. `claims_grep.py`, `check_cited.py`, `relate_issues.py`, `write_readme_results.py --check` and `write_court_families.py --check` pass.

### Sum up what leaves each device in one README paragraph, with the table in docs/privacy.md

- What: the README's six-row "What leaves this device, and to whom" table moves word for word to a new `docs/privacy.md`. The README keeps the heading and one paragraph: a family typed into the page stays in the tab, the phones make no network call, MCP sends what an agent enters or reads to that agent's model provider, and a keyed model test run sends public court facts to Anthropic. `docs/LEGAL_DESIGN.md` now points at the table's new page.
- Checked: `tests/test_privacy_docs.py` checks every row against its file on the new page, and a new test checks the README paragraph word for word and that each thing it says is on the page. README: 415 to 408 lines.
### Correct the judge-facing sweep note

- What: the note under "Say what a table could do too" said a sweep found one "draft" hit. That sweep was empty, not clean: `\bdraft\b` matches nothing under `git grep -E`, and a `docs/**/*.md` pathspec walks no file without `:(glob)`. Run again with a file count (37 Markdown files) and a word every page has as a control, it finds:
  - `docs/LEGAL_DESIGN.md` and `docs/UPL-NOTE.md` each open "Draft for review, 2026-12-04", and the README calls the UPL note "a draft for a Georgia lawyer to review". These are legal-status labels, added with the notes in d20ca96, and dropping "draft" would imply a lawyer had reviewed them, so they stay.
  - `docs/mobile.md` lines 599 and 601 use "draft" for an App Store version state.
  - The README and `docs/try-it.md` hold `XXXXXX`, a `mktemp` template.
  None is a TODO, a FIXME or agent-to-user wording.

### Say the App Store has version 1.2, from the record the fact sheet reads

- What: the README's phone apps line said "Apple approved version 1.1 on December 4, 2026." Version 1.2 (build 11) has been on the App Store since December 5, 2026. App Store Connect's read-back in `docs/mobile.md` and the public listing's version history both say so: 1.2 on Sat Dec 05 2026 05:22:52 UTC, after 1.1 on Dec 04. The line now reads "Apple approved version 1.2 on December 5, 2026." The Limits bullet saying the store version marries every spouse to the first holder is gone, because 1.2's release notes add the "Married to" choice.
- How it can't drift: `scripts/write_fact_sheet.py` now has one `app_store_release()`, which gives the version, build, ready-for-sale date and approval date from the newest App Store read-back in `docs/mobile.md`. The fact sheet's three App Store rows use it, with output unchanged. `tests/test_no_play_store_claims.py` builds the README sentence from it, so when the mobile lane records 1.3's read-back the README test fails until the line moves too. A planted later read-back becomes the release in the test. The claims row `phone-ios-approved` names build 11.
- Not claimed: 1.3 being in App Review. That's an App Store Connect state with no public record.

### Say what Relate's size cap does here, delete the CSV seed folder, and say Aura isn't tested

- What, for the overview's "store each graph in one file, set memory limits, and delete it when you're done" and "pull a subgraph from Neo4j":
  - `docs/relate-notes.md` gains "The graph size cap only binds when a statement builds data". Relate 1.5.0 has `--logical-graph-size-limit`. Creating 2,000 nodes in an in-memory store stops at a 20,000-byte cap with `capacity exceeded` and exit 1, and runs at 1 MB. Reading doesn't count: the holdings query on the committed store returns all 8 owners under a 1-byte cap, read-only or with `--load`, and `relate import` of the Reed CSV files runs under a 2,000-byte cap. Every Heir only reads the store with the CLI, and the engine settles through the Python package, which takes no cap, so the project sets none rather than show a flag that does nothing. The note also records that the error reads `used=258 limit=20000`, with the used number below the limit.
  - The CSV seed block in `docs/try-it.md` ends with `rm -rf "$dir"`, so the temp folder it makes is deleted once the store has answered.
  - The loopback copy section says pull and push haven't been run against a hosted Neo4j or Aura database. The same commands take a remote address and credentials (`relate pull --from`, `relate push --to`), but only the loopback round trip is shown and tested.
- Checked: `tests/test_relate_notes.py` runs each cap case against the relate CLI and pins the note's words. `tests/test_csv_import.py` now checks the seed block leaves no folder behind. Both failed before the docs change.

### Send search words lowercase, so AND, OR and NOT are words

- What: Relate's full-text parser reads uppercase AND, OR and NOT as operators, and the search kept a person's capitals. So "WIDOW AND" stopped the parser (`RelateNativeError`, "an operator needs a term after it") and the page said "The search did not run.", and "NOT widow" found nothing instead of widow's 2 quotes. `terms()` in `src/everyheir/search.py` and `web/src/engine/search.ts` now lowercases each word before it's sent, as one rule. The English analyzer lowercases the quotes anyway, so ordinary words match as before.
- Vectors: `vectors/search-terms.json` now has 18 inputs. "Half Blood" now sends `half blood`. The new inputs are "WIDOW AND", "NOT widow", "widow OR telephone" (each finds what "widow" finds) and "NAÏVE WIDOW", which sends `naïve widow` and catches a port that lowercases ASCII only. The phones replay this file, so they match once they lowercase too.
- Other callers: only the engine's `search` (the vectors and the page's worker) builds a full-text query from typed text. The CLI and MCP tools don't, and the Ask box runs the person's own Cypher.
- Checked: engine tests for the sent words, for each search returning widow's rows, and for the vectors. A web unit test and a `law-search.e2e.ts` step ("WIDOW AND" shows "2 matches for widow and." and never "The search did not run."). The engine tests failed before the change. Node can't run here, so CI's web job and e2e run the page side.

### Call the sealed check the "Held-out test", since it isn't blind

- What: `everyheir check-opinions` printed "Sealed blind result". The opinions, which state the court's figures, were in `sources/` before the seal, so "blind" claimed more than the test shows. The CLI now prints "Held-out test (engine 552ba1d7, sealed in 2da54fc): 3 of 7 ...", "Rerun with the current engine (after the seal): ..." and "after the seal: <reasons>", and each revealed case reads "rerun after the seal" or "unchanged since the seal". The README's pasted output and its explanation, docs/JUDGES.md, docs/LEGAL_DESIGN.md, the FACTS source strings, the fact sheet label, the web e2e check and the time-to-first-answer matcher follow. The numbers don't change.
- Kept: `results/check-opinions-*.json` keep `blind`, `blind_label` ("rerun, not blind") and `not_blind_because`, and docs/family-format.md and docs/CHANGES-AFTER-SEAL.md still quote that label. `court_check.py` is part of the engine digest, and changing it would move the digest in 18 files and FACTS before the facts freeze. `eval/scoring.json` and `src/everyheir/modeltest/cases.py` keep "sealed blind record", because `eval/PREREG.md` pins scoring.json by SHA-256 and cases.py writes the same rule text.
- Limits: a sixth README Limits bullet names the quoted clauses the engine doesn't apply: HB 327's three clauses on a child born outside a marriage, and the 1982 husband rule. A death before July 1, 1985 that leaves a husband is refused, since the widow-only spouse rules run until then. A test ties that line to the `not_applied` rows in `rules/coverage.json` and to the era table.
- Rules coverage: each engine function `rules/coverage.json` pins must have a call site in `engine.py` outside its own body, so a quote checked only in dead code fails the check and `--write` instead of counting as applied. The docstring tells a reviewer to still read the pinned names, since a call site doesn't prove the call runs for a given family.
- Checked: the renamed assertions in test_cli, test_sealed, test_readme, test_judges and test_time_first_answer, and the new dead-code test, failed before the change and pass after it. `court-evidence.py` regenerated `web/src/evidence/court.json`. The engine digest is still 7cba63f6.

### Say exactly where the mother-side rule stands

- What: the README Limits and docs/family-format.md said the rule letting a child born outside a marriage inherit from the mother "isn't encoded yet". Its 2022 text (HB 327) is quoted in `rules/georgia.json`, and `rules/coverage.json` marks it `not_applied`. Both now say: "That rule is quoted for deaths from July 1, 2022 (HB 327) but isn't applied, and its text for earlier deaths isn't encoded."
- Checked: `test_the_mother_link_over_refusal_is_stated_in_both_docs` failed on the old wording, then passed. A new test ties the sentence to the rules file (only the era from 2022-07-01 quotes the clause) and to its `not_applied` row.

### Re-time the first answer on a quieter machine

- What: the Mac timing record was from 2026-12-03 at `4c0df86`, with a one-minute load of 10.4 to 11.0 while other work ran. `scripts/time_first_answer.py` ran again on 2026-12-05 at `dd9867f`, once the one- and five-minute load were both under 8. Warm: median 1.5 s to the first answer (runs 1.6, 1.5, 1.1; load 4.3 to 5.0). Cold: median 2.1 s (runs 2.1, 2.4, 2.1; load 5.7 to 6.1). Warm is slower than the 1.0 s from 2026-12-03 and cold is faster than 2.4 s, so the record keeps what was measured.
- Rebuilt: `facts/FACTS.json`, `docs/FACTS.md` and the fact sheet with `make_facts.py` and `write_fact_sheet.py`, and `docs/benchmarks.md` and the README timing block with `write_benchmarks_md.py`. The GitHub Actions record is unchanged.

### Show the README timing to one decimal

- What: `scripts/write_benchmarks_md.py` rounded the first-answer median to whole seconds, so the new 1.5 s warm and 2.1 s cold both read "about 2 s". It now prints the FACTS value to one decimal (half up): "about 1.5 s with a warm uv cache and about 2.1 s with an empty one", and "about 2.2 s cold and about 1.0 s warm" for the GitHub Actions runner.
- Checked: `tests/test_benchmarks_doc.py` expects one decimal (a 0.45 value prints 0.5). It failed before the change (5 tests) and passes after.

### Add a Georgia heirs' property figure beside the national one

- What: the README's only size figure was the national count of 444,172 heirs' parcels. It now adds a Georgia figure from a primary source. A 2017 USDA Forest Service report (Pippin, Jones and Johnson Gaither, e-General Technical Report SRS-225, Treesearch 55263) used the tax appraisal records of five Black Belt counties, Calhoun, Taliaferro, Clay, Dougherty and Telfair: "On average, 19 percent of all parcels were identified as potential heirs property." (page 2). The README names the five counties, so the figure doesn't read as a statewide one.
- Not used: the 2023 national paper's Georgia row (22,779 heirs' parcels, 0.48 percent). The same paper says its "heirs of" label "is rarely used in Georgia", and it found only three heirs' parcels in Taliaferro County.
- Recorded: `docs/cited.json` gets the report's URL, PDF URL, SHA-256 and size. `claims/claims.yml` gets a row. `check_cited.py --fetch` downloaded both PDFs and found each quote in its text.
- Checked: `test_the_georgia_figure_names_its_five_counties` failed before the change and passes after it.

### List relate#1331, the size-cap error that reports used below the limit

- What: relatedb/relate#1331 is filed: a `--logical-graph-size-limit` error reports `used` far below the limit (`used=258 limit=20000`). `scripts/relate_issues.py --write` read 9 issues from GitHub into `docs/relate-issues.json`. docs/relate-notes.md gets the row (Open), its count reads "Five of the nine are merged upstream", and the size-cap section points to the issue. The README says "the nine issues I filed on Relate".
- Checked: `tests/test_relate_notes.py` pins #1331 as open. It and `scripts/relate_issues.py` failed before the docs changed and pass after.

### List relate#1332, the push that stops on the graph type's endpoint constraints

- What: relatedb/relate#1332 is filed: `relate push` stops on a store whose graph type declares which labels a relationship joins, even with `--dry-run`. `scripts/relate_issues.py --write` read 10 issues into `docs/relate-issues.json`. docs/relate-notes.md gets the row (Open), "Five of the ten are merged upstream", and a section on the limit: the store's 8 `RELATIONSHIP_SOURCE_LABEL` and 8 `RELATIONSHIP_TARGET_LABEL` constraints with `properties: null`, the push error, the drop that's refused, and the copy that works because `relate pull` skips them. The README says "the ten issues I filed on Relate".
- Checked: `tests/test_relate_notes.py` pins #1332 as open and runs the section on the committed store: 16 null-property endpoint constraints, and `push --dry-run` exiting 1 with that message. It failed before the docs changed and passes after.

### A script that pushes the court store's data to Aura and checks it on the way back

- What: `scripts/aura_proof.sh CREDS_FILE` (with `scripts/aura_proof.py`) takes the env file Aura gives you to download. Relate 1.5.0 can't push `data/every-heir.rl` as it is: its graph type declares which labels each relationship joins, and push stops on those 16 constraints even with `--dry-run` (relatedb/relate#1332). So the script first copies the store with `relate pull` from a read-only `relate serve` on 127.0.0.1, which skips the endpoint constraints and the full-text index. That's the same data, without the graph type. It then dry-runs the push, pushes, pulls the instance back into a fresh store, and checks the node and relationship counts (94, 97), the holdings query's 8 rows on 1923-01-27, and J. C. Reed at 5/8 by 2 paths (the FACTS values). It exits 1 on any difference.
- Credentials: every line it prints or logs hides the password and the instance host (`<instance>.databases.neo4j.io`). It writes a log and prints where. The temp copies are deleted; the instance keeps the pushed graph.
- Checked: against a local Neo4j 2026.10.2 in Docker with a generated password, it passed, and the password appears in neither the output nor the log. Neo4j 5.26.34 answered the push with HTTP 415. A `relate serve` target stores the pushed dates as strings, so the round-trip holdings found 1 owner, which is why the full round trip needs a real Neo4j. Tests cover the credentials file, the redaction, the comparison and the copy step. The round trip itself is the command, `bash scripts/aura_proof.sh CREDS_FILE`, not a test, since on CI a skipped test fails (tests/conftest.py).

### Prove pull when push can't reach the server, with a seed for Aura

- What: Stephen's Aura instance reports Neo4j "5.27-aura", and relate 1.5.0's push sends Query API v1.2 requests, which Neo4j answers only from 2026.09 on (relatedb/relate#1073, fixed on main after 1.5.0 by PR #1075; the 5.26 fallback is deferred in ADR-0401). So `scripts/aura_proof.sh` tries the push first. On HTTP 415 it prints "push needs the Query API v1.2 (Neo4j 2026.09 or later); this Aura instance reports <version>", reading the version from the server's public discovery document with no credential, and goes on to prove the other direction: it pulls the instance's data back and runs the same checks. The result's first line names what passed, "PASS (push and pull)" or "PASS (pull only)", and pull only never claims a push. An empty instance fails with "load scripts/aura_seed.cypher into it".
- Seed: `scripts/write_aura_seed.py` writes `scripts/aura_seed.cypher` from data/every-heir.rl: one statement, a MERGE on `id` per node and on the endpoints per relationship, each with `SET ... +=`, dates as `date('...')`, ordered by label, id and type, no graph type. `tests/test_aura_seed.py` loads it into an empty store, which gives the committed store's 94 nodes, 97 relationships and typed properties. A second run changes nothing, and the holdings rows on 1920-12-31 and 1923-01-27 are the committed store's. `--check` keeps it current.
- Proven locally in Docker with a generated password, then Docker quit: Neo4j 5.26.34 empty: 415 with "reports 5.26.34", then the empty-instance failure (exit 1). After loading the seed with cypher-shell (94 and 97 counted in Neo4j): PASS (pull only), 8 holdings rows, J. C. Reed 5/8 by 2 paths. Neo4j 2026.10.2 empty: PASS (push and pull), 191 rows pushed. The password appeared in no output or log.

### Record the same Cypher file giving the same answer on Neo4j Aura

- What: on 2026-12-05, `scripts/aura_seed.cypher` (fetched at 59a088cd) went into a Neo4j AuraDB Free instance through its console's Query tool as one statement: "Created 94 nodes, created 97 relationships, set 913 properties, added 94 labels". `CALL dbms.components()` reported Neo4j Kernel `5.27-aura`, enterprise. The shipped `cypher/holdings.cypher`, unchanged, with tract `reed-premises` on 1920-12-31, returned the committed store's 8 owners: J. C. Reed 5/8 by 2 paths, the two Normans 1/8, the five grandchildren 1/40, all `died_unsettled` false. docs/relate-notes.md gets "The same Cypher file on Neo4j Aura" with the version and the rows. The 913 is 819 properties plus each node's `id` set twice.
- Recorded, not run in CI: the claims row `aura-same-cypher-file` says why, and `tests/test_claims_ledger.py` adds it to the rows allowed no test. `tests/test_relate_notes.py::test_the_rows_recorded_on_aura_are_the_committed_stores` holds the recorded owners and shares, Reed's 2 paths and `died_unsettled` to what the committed store gives. The fact sheet's ledger count moves by one.

### Push from a copy in the #1332 test, so it can't race another test for the store's lock

- What: main went red at 3affb7c7 (run 47558321674). `test_push_stops_on_the_graph_types_endpoint_constraints` ran `relate push --dry-run` on `data/every-heir.rl` itself, and push takes the store's writer lock even on a dry run. With another xdist worker holding the store open, it failed with `Error: storage locked`. It now copies the store into `tmp_path` and pushes the copy, and asserts the output has no "storage locked". The read-only SHOW CONSTRAINTS still reads the committed file.
- Checked: with a read-only `relate serve` holding the committed store, the old command fails with that same "storage locked" error, and the fixed test passes. A sweep of tests/ (172 files) found no other push or writable open on a committed store. `test_loopback_copy`, `test_ontology`, `test_gql_insert_refused`, `test_owner_path_steps` and `test_store_conformance` all write to copies.

### Keep the Aura round trip out of pytest, where CI would count its skip as a failure

- What: `test_push_pull_and_compare_against_a_real_neo4j` skipped unless `EVERY_HEIR_NEO4J_ENV` named a Neo4j env file, and on CI a skipped test fails (tests/conftest.py), so #138's checks went red. The guard stays. The round trip moves out of the suite: like the model test's key runs, it's the command `bash scripts/aura_proof.sh CREDS_FILE`, which docs/commands.md already marks as not run because it writes to a remote instance. Its local runs (Neo4j 5.26.34 and 2026.10.2) are in this changelog, and the Aura run in docs/relate-notes.md.
- What it checked moves to a test that needs no server: `main()` with the remote steps replaced, which must hide the password and the instance in what it prints and logs, print where the log is, and delete its temp folder after a pass and after a failure. `tests/test_aura_proof.py` runs with no skip under `CI=true`.

### Who took nothing: leave out the not-yet-born, and name the rule for a parent who died with the decedent

- What: two gaps in `cypher/left_out.cypher`, which the CLI and the web both read (found in Codex's review of the web lane's #139). (1) It didn't check birth dates, so a child added by an edit with a 1922 birth was listed at a 1920 death. Now anyone with `born_from` after the death's `died_to` is left out, the same rule the web's land chart applied on its own. (2) `treated_as_died_before` was given only to a spouse or a descendant, so a parent who died in the same disaster read "the graph does not explain why". Now a parent or sibling who died with the decedent, when no spouse or descendant took, is treated as dying first under the simultaneous-death rule, and the reason names it.
- Digest: the Cypher file is part of the engine digest, so `regen.sh` rebuilt everything that records it (now 0af90040): the exports and manifest, both results files, the vectors, the iPhone core and edit vectors, FACTS and the fact sheet. No court family's shares or reasons changed. Every changed line is the digest or a hash of a file holding it.
- Checked: `tests/test_left_out.py` gets a grandchild born after the death (not listed, while an older grandchild still is) and a father who died with the decedent (`treated_as_died_before`, O.C.G.A. 53-10-2). Both failed before the change: the first listed the newborn, the second said `unexplained`.

### Copy the graph back out of Aura and rebuild the store from it, checked on every run

- What: on 2026-12-05, a read-only export query (`EXPORT_Q`) ran in the Aura instance's Query tool, and its result was saved with the console's "Download JSON". For every node it returns the id, labels and each property with its value type (DATE as ISO strings), and the same for every relationship with its endpoints and type. The file is committed as recorded evidence, `results/aura-export-2026-12-05.json` (SHA-256 dd5bc77f…, public court data only, checked for any host, credential or address before committing). `scripts/aura_rebuild.py` (Python standard library plus the relate CLI, ported from the orchestrator session's rebuild.py) turns it into one CREATE with typed literals in a fresh temp store. Then it checks that the export, the committed store and the rebuilt store hold the same 94 nodes, 97 relationships, labels and typed properties, and that `cypher/holdings.cypher` gives the same rows in the same order on 1920-12-31 and 1923-01-27 (8 each, J. C. Reed 5/8 by 2 paths).
- Docs: docs/relate-notes.md gets "Copied back out of Aura", which says this isn't `relate pull`: pull needs the instance's password, which nobody ran, and `scripts/aura_proof.sh` stays the pull path. The README's "How it uses Relate" gets the line about the same holdings on Aura and the rebuild, with two claims rows, and the commands page gets the script.
- Checked: `tests/test_aura_rebuild.py` rebuilds from the committed export on every CI run. A planted extra property in the export fails it, and so does a rebuild that drops a property. The export's hash must match the one in the notes. All pass under `CI=true`, with no skip. The script was ported before its tests were written; the planted changes are what show the tests can fail.

### A late heir under each dead person: parity vectors for the page's edit

- What: `vectors/late-heirs.json`, written by `python -m everyheir.late_heir_vectors` (with `--check`). For each of the 15 dead people in the 9 court exports, it adds an example child the record doesn't name, the way the page's late-heir edit does: born a year before the death (Feb 29 becomes Feb 28), alive on the latest date in the record, linked with a yes to the eligibility question. The edit runs through `Graph.edit` on the family as the court record leaves it, in release mode. Each vector holds the two changes, the owners on that date before the edit, and the result: refused with its codes and death, or committed with every replayed share, the deaths left unsettled, and the owners after.
- Why: the page's web CI job has no Python, so it needs a committed file to check its late-heir edit against, the way `vectors/edits.json` works for the other edits.
- How the two changes become one edit: `Graph.edit` takes one change, and the page's edit takes both. The child is entered first, linked to nobody. That edit has to commit and leave every settled share as the record has it, or the generator stops. Then the link is the edit whose result is recorded, from the same state the page starts from.
- Result: 6 cases change who owns the land (Elizabeth Norman Reed, J. J. Reed and Rachel Norman Reed in Reed v. Norman, the decedents in Frady v. Irvin and Roach v. Roach, and Mollie Nunnally in Jones v. Alexander). 1 is refused (the decedent in Gigger v. White, `shares_count_unsettled`). 8 commit with the same owners.
- Checked: `tests/test_late_heir_vectors.py` pins the committed file to the generator, one vector per dead person in every export, both outcomes, and the six cases that change owners. It also checks the rule's edges (Feb 29, a parent who might be born after the child, a child already there) and that an unlinked child which changed a share or was refused stops the generator. Three planted changes to the rule each failed a test: Feb 29 left as is, `>=` for the birth check, and `born_from` counted toward the latest date.

### Say what Relate the Android app runs: an unreleased 1.5.1 engine, not 1.5.0

- What: the Android app's engine cell reads "RELATE 1.5.1" (docs/mobile-test.md recorded it on both phones) while the README, the iPhone app and the other clients say Relate 1.5.0, and the film's frame review flagged it. The cell is right. It reads the version from the engine itself (`cypher/engine_version.cypher`, `dbms.components()`). The AAR in `android/relate-android.lock` is built from relatedb/relate main at the PR #1108 merge (`567c7936`), 41 commits after the v1.5.0 tag (`2e1b4ad8`). Upstream commit `ad250ded` on the way moved main to 1.5.1, so the engine in the AAR reports 1.5.1. It isn't a 1.5.0 engine with a 1.5.1 binding. The 41 commits include planner, executor, temporal and storage changes.
- Changed: no app code. The lock file records `base_release`, `base_release_commit`, `commits_after_base_release`, `version_commit` and `engine_version`, with the `gh api` command that re-reads the count. The README's client line and docs/mobile.md's pinned parts now say it's an unreleased build, that its engine reports 1.5.1, that it reads Relate 1.5.0 stores, and that the parity tests give the same results as the Python engine on Relate 1.5.0. docs/mobile.md also had the app versions from before build 13 (1.3 (12) and 1.0.0 (1)). It now says 1.4 (13) and 1.4.0 (2). Seven claims rows, and the fact sheet's row counts follow (157 rows, 146 with a named test).
- Checked: upstream with `gh api` on 2026-12-05. Comparing v1.5.0 with 567c7936 gives 41 ahead and 0 behind. Cargo.toml says 1.5.0 at the tag and 1.5.1 at 567c7936. ad250ded is "chore(release): advance main past v1.5.0 to v1.5.1". `tests/test_relate_android_version.py` keeps the README and docs/mobile.md in step with the lock file. It checks that the cell's text is read from the engine and typed nowhere in the app's Kotlin, and that no doc puts the Android app beside a 1.5.0 engine (with a planted sentence as its control). It also checks that docs/mobile.md names the app versions the build files set. Four of its first eight tests failed before the docs and lock changes. On a phone, `EngineShellTest` already asserts that the engine reports the lock file's version.
- Review: Codex read the diff (2 medium, 4 low, no app code finding). Fixed: the test now pins the cell as rendered (`Screens.kt` uses `snapshot.version`, `FamilyStore.kt` takes every version from `EngineVersion.read`, and `FamilyScreensTest` checks the rendered text), the whole version query, uncommented assertions, a lock key given twice, the upstream values as read, more wrong phrasings in any doc under docs/, and a phone record hidden in an HTML comment. Eleven planted changes, one for each, each failed the test. The claims rows now name the test for each part: the Android cell, the iPhone cell, and each parity test. The fact sheet's Relate pin row now says it's the Python engine's pin. Not fixed: the upstream count and commits can't be checked offline, so the lock file keeps the `gh api` command that re-reads them.

### Law search that walks into the family's shares

- What: `cypher/questions/law_walk.cypher`, one read-only statement on a committed family store. It starts at the full-text index `quote_text`, like `cypher/search_quotes.cypher`, and gives the same lines in the same order. From each line it follows the deaths settled under that rule era (`SETTLED_UNDER`), takes the shares at those deaths that cite that exact line (`PASSED_TO.rule` and `.quote`), and walks the holdings paths to the owners on a date whose land came down through one of those shares. Each owner's fraction is the part of their holding that came through those shares, worked out with `cypher/holdings.cypher`'s arithmetic, line for line. A death counts only when it's certainly over by the date, as in holdings. The query also names everyone in a tract's chain whose death range holds the date (`unclear`, as `cypher/holdings_unclear.cypher` does), and then it names no owners, because it isn't known whether their share had passed.
- Where: `uv run everyheir law-search WORDS [--asof YYYY-MM-DD]` on `data/every-heir.rl` (owners today without `--asof`; exit 3 on a date inside a death range, as `everyheir holdings` does), the relate CLI line in docs/try-it.md "Walk from the law to the owners", and Relate's own MCP server from `.mcp.json` (`read_cypher` with the same file). `search.walk` in `src/everyheir/search.py` sends the same words `search.terms` cuts for law search. The entry MCP server (`everyheir mcp`) is unchanged: its tool list is the registered model test's.
- Why it's in a folder: like `cypher/court/`, it's a question asked of a committed store, not part of settling a death. The engine digest (`court_check.engine_sha256`) covers only `cypher/*.cypher`, so the seal record, the exports, the phone vectors and FACTS don't change, and `data/every-heir.rl` is byte for byte the same. The Android app and the page bundle only the top-level files. The iPhone build copies the whole `cypher/` folder, as it already does `cypher/court/`, and no app code reads the subfolder.
- Result on Reed v. Norman: "wife" finds Code of 1863 § 2452(3) under `ga-1863-widow-elects`. The share citing it is Rachel Norman Reed's 1/2 at J. J. Reed's death. On 2026-12-05 the eight owners hold 1/2 of the land through it between them: 1/8 each to J. B. Norman, J. C. Reed and Rachel's son by her first marriage, and 1/40 to each of the five grandchildren. "children" finds § 2452(4), and its owners are holdings' owners with holdings' fractions, J. C. Reed's 5/8 included, because every path passes a share citing it. 13 other lines say "wife", and no share in this family cites them, so they come back with no shares. On 1920-06-01, inside the year Rachel died, the shares at J. J. Reed's death still show and no owners do.
- Checked: `tests/test_law_walk.py` pins the "wife" and "children" answers and a date between the two deaths. For 23 texts (law search's own 18 plus five), it checks the lines and their order equal `search_quotes.cypher`'s, and that no owner rests on a line for more than holdings gives them. The two reduce expressions must be holdings.cypher's, text for text. The relate CLI, Relate's MCP server and the Python engine must give the same rows, with the store's bytes unchanged, and the docs section runs as printed. Four planted changes to the query each failed a test: dropping the quote match, dropping the date on the shares, changing the arithmetic, and walking every path instead of the paths through the shares.
- Review: Codex read the diff (1 medium, 5 low), and all six were right. Fixed: (1, medium) on a date inside a death range the walk named Rachel as holding 1/2 while `everyheir holdings` refuses that date with `as_of_unclear`. Now the query returns `unclear` and no owners, and the CLI exits 3 with holdings' own words. (2) Words Relate's parser refuses (more than 1024) gave a traceback. Now the CLI says Relate refused the search and exits 2. (3) No test covered the date on the path or a path that passes two cited shares. Now one checks Rachel alone on 1899-12-31, and one runs a copy of the store where Rachel's shares cite the widow's line too: the owners still hold 1/2 between them, so each path counts once. (4) This entry said both phone bundles skip the subfolder; the iPhone build copies all of `cypher/`. (5) The docs said the relate line prints the CLI's order; the CLI moves lines with shares to the top. (6) The docs said no death was settled under the empty lines; the 1863 lines' era settled both deaths, and no share cites them. Each new test failed against a planted change: a path counted once per cited share, owners on an unclear date, and paths with a death not yet over.
- Review, round 2 (Codex, on the fixes: 1 medium, 3 low, all right). Fixed: (1, medium) law search skipped the date check when no share was walked, so "wife" on 1898-06-01, inside J. J. Reed's death range, exited 0, and "telephone" finds no line to read `unclear` from. Now the CLI runs `cypher/holdings_unclear.cypher` for each tract in id order before anything else, as `everyheir holdings` does, and exits 3 whenever a date has no answer. (2) With two tracts it named everyone unclear on either; now it names the first tract's, as holdings does. The query's own `unclear` still covers every tract, so a reader of the raw rows over MCP gets no owners on such a date. (3) A store fault, such as a missing full-text index, exited 2 as if the words were bad. Now only the parser's own refusal exits 2, and anything else exits 4. (4) The two-cited-shares test would have passed with duplicate owner rows. Now it checks each owner appears once.
- Review, round 3 (Codex, the last round: 1 medium, 1 low, both right). Fixed: (1, medium) the date check read the tract ids from the family file while the walk read the store, so a family file naming another tract hid Rachel's unclear date. Now `cypher/questions/store_tracts.cypher` reads the tracts from the store itself, and the family file gives only the court case's cite. (2) No test pinned which tract's people are named. Now a copy of the store with a second tract, `a-tract`, whose holder also died in 1920, must name her and not Rachel. Checking the tracts in reverse order fails it. The cap is three rounds, and round 3 found nothing high, so there's no round 4.
- After the review: the review of the route command (the next entry) found that it skipped holdings' earliest-record check, and law search did too. `everyheir law-search wife --asof 1800-01-01` exited 0 while `everyheir holdings` exits 5. Now it exits 5 with holdings' own message, and a test pins it.

### How the records link each owner to the first holder: a path selector that answers

- What: `cypher/questions/owner_route.cypher`, one read-only statement. It takes a tract's owners on a date the way `cypher/holdings.cypher` does, and for each owner `ANY SHORTEST` finds a shortest route over recorded `CHILD_OF` and `MARRIED` links, either way along each, from the tract's first holder. Until now the path selectors only guarded writes (`cypher/guard_add_child.cypher`, `cypher/guard_add_marriage.cypher`) or checked a relative for `cypher/left_out.cypher`, and none gave a route as the answer. Routes as short as each other are common, since two siblings share two parents, and it shows one of them without counting them: in Relate 1.5.0 counting equal routes costs memory or time that grows with their number, while `ANY SHORTEST` answers at once even for millions. `steps` names each link as the records hold it (child of, parent of, married to), the route itself comes back as a path, and `died_unsettled` marks an owner who died with nothing settling their estate, as holdings does. It looks 30 links out at most: an owner with no route that short gets no route. On a date inside a death's date range it returns no rows, so no reader of the raw rows gets owners the date can't name.
- What it never says: no legal relationship. It doesn't say step, half blood or adopted, which the engine doesn't model, and a route isn't why anyone holds a share. The CLI and the Ask note both say so, and a test checks every word the query can print.
- Where: `uv run everyheir route [--tract TRACT] [--asof YYYY-MM-DD]` on `data/every-heir.rl` (owners today without `--asof`; exit 3 on a date inside a death range, from `cypher/holdings_unclear.cypher`, and 5 before the family file's earliest record, as `everyheir holdings` does). A row in docs/engine.md "Questions the graph answers" makes it the tenth preset in Ask the graph on the page, which draws the first three routes as path diagrams. The relate CLI line is in docs/try-it.md "How each owner is linked to the first holder". It isn't on the worksheet or the owner panel.
- Page: the page's worker now also bundles `cypher/questions/*.cypher`, and a preset names its file by its path under `cypher/` (`questions/owner_route.cypher`). The table's link parser, `loadCypher` and the worker's preset check take that path. The new preset skips the land's unclear-date check the way the holdings preset does, and its note says it isn't why anyone holds a share and that a date inside a death range returns no rows. `cypher/questions/` stays out of the engine digest and the Android bundle, like `cypher/court/`.
- Result on Reed v. Norman, 2026-12-05: J. C. Reed is "J. J. Reed, parent of J. C. Reed". The other seven owners hold through Rachel's estate, and the records link them to J. J. Reed only through his marriage to her: "J. J. Reed, married to Rachel Norman Reed, parent of J. B. Norman", and through Elizabeth Norman Reed to each of her five children. Every one of these routes is the only one that short.
- Checked: `tests/test_owner_route.py` pins all eight routes and the path behind two of them, the owners equal holdings' on four dates, one name before the first death, the words the query can print, a tie (a made-up second marriage on a copy of the store: 2 routes, one of them shown), an owner with no route (on a copy without J. B. Norman's child link), an owner who died unsettled (on a copy without Rachel's shares), no rows inside a death range, an in-memory family with 2^28 equal routes that still answers at once, the relate CLI's rows with the store's bytes unchanged, the CLI's output, and its refusal of an unknown tract, a date inside Rachel's year and a date before the record, and the docs section run as printed. `tests/test_readme_questions.py` runs the new table row on the committed store. On the page, `web/src/engine/ask.test.ts` loads the preset through the worker and runs it on the Reed replay.
- Review: Codex read the diff (3 medium, 5 low), and all eight were right. Fixed: (1, medium) the first version took every shortest route and sorted them to show the first by ids. A family with two people in each of 17 generations has 2^17 equal routes, and gathering them broke Relate's 256 MB value limit with no answer. Now `ANY SHORTEST` gives the route and `COUNT` gives `ties` without building the routes, and a test builds that family. The cost: when routes tie, the page and the CLI may show different ones, and `ties` says so. (2, medium) `everyheir route` skipped holdings' earliest-record check (exit 5), and so did law search, now fixed in both. (3, medium) on a date inside a death range, pressing Run in Ask showed owners the land refuses. Now the query returns no rows on such a date. Low: an owner past 30 links read as having no recorded link (the CLI now says no route of 30 or fewer links), `died_unsettled` was dropped (now returned and printed), `ties` was described as the rest (it counts them all), the page draws three routes, not each, and the left-out check already used `ANY SHORTEST`. Each new test failed against the first version of the query.
- Review, round 2 (Codex, on the fixes: 1 medium, 3 low, all right). Fixed: (1, medium) `COUNT` over `ALL SHORTEST` still broke the 256 MB limit at 2^23 equal routes. Now the count stops at 101 routes inside a `CALL` subquery: `ties` goes up to 100 and `more_ties` says there are more. The test builds the 2^23 family. (2) A family file the date checks can't read raised a traceback; it's now refused with exit 4. (3) An unknown tract with an early date said exit 5; the tract is now checked first (exit 2). (4) The Ask note now says it looks 30 links out.
- Review, round 3 (Codex, the last round: 1 medium, 1 low, both right). (1, medium) `LIMIT 101` capped the rows counted, not the search behind them: 1.74 GiB at 2^23 routes, and no answer within 12 s at 2^25. `SHORTEST 2`, to say only whether another route is as short, kept memory flat but took 10 s at 2^23 and 55 s at 2^25. So the query no longer counts ties at all: it shows one route with `ANY SHORTEST`, and the CLI and the Ask note say another route may be as short. The test builds a 2^28 family, which answers at once. (2) The test header and this entry still described the count; both now describe the route alone. The cap is three rounds, and round 3 found nothing high, so there's no round 4.
### Relate's own cold read of the store in the judge steps, and why the holdings query has no local function

- What: docs/JUDGES.md step 3 gets a third line, `DO_NOT_TRACK=1 relate info --database data/every-heir.rl --json`. It reads the store file's metadata without opening the store, and prints `"node_count":94,"rel_count":97`, then the store's 6 indexes and 100 constraints. docs/try-it.md gets the section "Read the store's counts without opening it" with the line and the start of its real output (run with the relate CLI 1.5.0 on 2026-12-05), because every command in JUDGES.md is one the README or try-it.md runs.
- What: docs/relate-notes.md "No gcd function" gets a paragraph on local functions. Relate 1.5.0 has them behind the `local-callables` preview: with `--preview local-callables` the relate CLI 1.5.0 runs `DEFINE FUNCTION gcd(...)` and returns 6 for 12 and 18, and the committed store refuses it with `preview feature 'local-callables' is not enabled`, since its `relate.yaml` turns on only `ontology`. Euclid stays spelled out because a function would make the holdings file Relate-only: `DEFINE FUNCTION` is a Relate preview clause, and the same file runs as plain Cypher on Neo4j Aura.
- Checked: `tests/test_relate_info_docs.py` runs the line as printed with only what a plain shell has, and checks the output starts with the fields the page shows, the 94 nodes, 97 relationships, the six index names and the 100 constraints, and that the store's bytes and folder are unchanged. `tests/test_relate_notes.py` measures the local function both ways: 6 from the CLI with the preview on, and the refusal from relate-db on the committed store.
- Review: Codex read the diff (1 medium, 3 low, all docs and tests, all right). Fixed: the notes read as if turning the preview on could make a function run on Aura. They now say `DEFINE FUNCTION` is a Relate preview clause, so a function would make the file Relate-only. The tests now pin the preview flag the notes name, require the `relate info` line inside step 3's command block (an HTML comment no longer passes), and pin the sentences that say the line doesn't open the store and that `quote_text` is the full-text index.
### Court opinions as nodes, and the court check in Cypher

- What: data/court-families.rl now holds each family's court opinion as a node. `(:Opinion)-[:CONCERNS]->(:Tract)` names its land, and `(:Opinion)-[:FOUND]->(:Person)` links it to each owner a figure names, with the figure's number, tract, share (`num`, `den`, as the source writes it), date, kind, the opinion's own words and every owner the figure names. Nine opinions, 33 figures, 39 FOUND links. `cypher/court/court_check.cypher` is one read-only statement that puts each figure beside the engine's share for the same owners on the same date, and gives check-opinions' verdict: refused for the first of its three reasons on the figure's date (a death the family's replay took and didn't settle has begun, a death in the figure's tract has a date range holding the date, or an owner of that tract died with nothing settling the estate), otherwise matched when the owners' shares, added up (each path's share with holdings.cypher's product, line for line, and the sum reduced before it multiplies), equal the figure. These are all 33 figures the nine opinions state: 17 match, 16 are refused, and none is wrong. Within them are the 7 figures a court decided in the eight held-out families, the registered held-out test, and they come out as FACTS records it: 3 matched, 4 refused, 0 wrong.
- Where the figures come from: Reed v. Norman's from its own family file. The eight held-out families' from `families/held-out-answers.json`, read through `court_check.load_answers`, which refuses the file unless it matches the SHA-256 committed before the seal. That file was added in commit 0d6fec78 on 2026-12-02 at 05:04 EST, after the hash (e00c0ece, 05:00) and the sealed release run (`results/held-out-sealed.json`, 2da54fc0, 05:01), and the same commit recorded the blind comparison in `results/check-opinions-release.json`. This store uses them only to hold the figures for this check. docs/try-it.md "Check the court's figures in Cypher" says so.
- What stays as it was: the engine never reads the opinions. They're entered after every death is settled, by three files under `cypher/court/` and `src/everyheir/court_store.py`, all outside the engine digest. The store has its own ontology, `ontology/court-families.yaml`: `ontology/every-heir.yaml` with its own id and name, the Opinion node and its two links, written by `scripts/build_store.py` from the engine's file (and checked by its `--check`), so the engine's ontology is untouched. data/every-heir.rl, rules-only.rl, the ten exports and FACTS are byte for byte the same, and only data/court-families.rl and its line in data/MANIFEST.sha256 changed. The court store also gets the constraints its own ontology declares for them.
- Checked: `tests/test_court_opinions.py` checks the court ontology is the engine's plus the opinion, every stored figure against its source row, every one of the 33 verdicts and engine shares, and the kind of each refusal, against `everyheir check-opinions` in release mode, the check is read-only and leaves the store's bytes alone, each path's share is holdings.cypher's product text for text, the engine files never name an opinion, the engine digest is the one every export records, data/every-heir.rl is the committed file and holds no opinion, a figure whose owner the store doesn't hold stops the build, the committed store equals a rebuild, the relate CLI gives the same rows, and the docs section runs as printed. No real figure falls inside a death's date range, so one test builds a store with Reed's first figure moved to 1920-06-01, and both Cypher and check-opinions refuse it with `as_of_unclear`. `tests/test_ontology.py` checks the opinion Cypher against the court ontology and everything else against the engine's. Three planted changes to the check each failed a test: no unsettled-death rule, no date-range rule, and comparing numerators only.
- Review: Codex read the diff (2 medium, 5 low). Fixed: (1, medium) the read refused a figure for any unsettled death on any of the opinion's tracts, while check-opinions refuses only for a death its replay took, and checks the date range and unsettled owners on the figure's own tract. In a family with a second tract whose holder's death isn't listed, the read refused a figure check-opinions matched. Now each Opinion stores the deaths the replay took (`deaths`, the same list the exports record), and the read applies check-opinions' three rules in its order. A test builds Codex's case, and the old read fails it. (2, medium) comparing by cross-multiplying could pass 64-bit integers where Python doesn't; the read now compares the two fractions reduced. Adding many owners' shares can still need a denominator past 2^63, and the query's header says so. Low: a figure on a tract the opinion isn't about passed the build's count (now counted and refused), a share too big for 64-bit integers crashed the build (now refused with a reason), this entry claimed reason parity (the read gives the kind of refusal, not each death's codes, and the test now checks the kind for every figure), and the docs said no other code reads the answers (the model test and the sealed record do). Not changed: the ontology test still can't see properties reached through a path variable such as `e IN relationships(p)`, which was true before this change.
- Review, round 2 (Codex, on the fixes: 2 medium, 2 low, all right). Fixed: (1, medium) a death listed twice settles once and is refused once, and the first entry's SETTLED_UNDER hid the second refusal, so the read matched a figure check-opinions refuses. Each Opinion now stores the deaths the replay refused (`refused_deaths`, from the build's replay records, as the exports record them), and the read checks those, not SETTLED_UNDER. (2, medium) adding owners' shares multiplied the denominators before reducing, so the query stopped on a sum whose answer fits in 64 bits. The sum now cancels the common factor first (Knuth's form), and reduces the total once more at the end. Each path's share is still holdings.cypher's product, text for text. Low: a 5/9 figure against an engine 5/8 now has to be a mismatch, and the tract test now uses another opinion's land, which only the opinion's own tracts reject. Each new test failed against the round 1 read, or against the guard it checks with that guard weakened.
- Review, round 3 (Codex, the last round: 2 medium, both right). (1) Shares written unreduced (seven holders at a/(7a)) carried unreduced totals from one addition to the next and passed 2^63. Each path's share is now reduced before it is added, and a test builds that case. (2) Where 64-bit arithmetic runs out, the read and check-opinions can't agree exactly: check-opinions adds the owners' shares in Python and turns an overflow in one owner's sum into `share_arithmetic_out_of_range`, while a Cypher query can't catch its own overflow, so it stops, or, adding in another order, still answers. The query's header, docs/try-it.md and this entry now say so, in place of a claim that the sum always stays within 64 bits. A test pins that every court and engine share here is written with numbers under 1000. The cap is three rounds, and round 3 found nothing high, so there's no round 4.

### Point judges, agents and the commands page at the three newer questions

- What: docs/JUDGES.md step 3 gets one line, "Try these too", linking the three docs/try-it.md sections that run law search's walk into the shares, the owner route and the court check, each with its command and output. AGENTS.md gets "More questions": which file to run for each, on which store, with which parameters, which columns to read, and the CLI line that prints it. It says not to report a route as a legal relationship or as the reason an owner holds a share, and that the court check runs on `data/court-families.rl`, which the MCP config doesn't serve. Its exit table gets `everyheir law-search` and `everyheir route`, codes 0, 2, 3, 4 and 5. docs/commands.md's check-opinions entry names `cypher/court/court_check.cypher` as the same comparison in Cypher. README.md is not changed here.
- Checked: `tests/test_agents_md.py` runs a probe for each new exit row (exit 4 is probed on a copied store in tests/test_law_walk.py and tests/test_owner_route.py), and a new test checks the "More questions" section against the code: each file exists, its parameters are the ones the section names, each column it names is one the query returns on the store it names, each command is one docs/try-it.md runs, and the court store isn't in the MCP config. `tests/test_judges.py` checks step 3 links all three sections, and the existing link test resolves each anchor. `tests/test_court_opinions.py` checks the commands page names the Cypher check.
- Review: Codex read the diff (2 medium, 4 low, all docs and tests, all right). Fixed:
  - The route steps now say to check an early date with `everyheir route` first, since the raw queries don't know the earliest record.
  - The court section is now "What each opinion states". It says `decided` is true only for court and claim_upheld figures, that a claim or narrative figure isn't a finding, and to report the verdict with the figure's kind. The JUDGES.md link says "every figure the court opinions state".
  - The law-search rows now say what the CLI prints: sources only on lines with shares, and exit 3 even with no line or share.
  - The word rule says runs of two or more letters or digits, in AGENTS.md, the commands page and the CLI's own message.
  - Route exit 0 now allows an owner with no route of 30 links or fewer, and route exit 2 names the date form.
  - The tests now pin each instruction an agent acts on word for word, with the code it rests on, and the JUDGES link texts.

### The page's law search walks on into the family's shares and today's owners

- What: on the Court check page, each line the law search finds now also shows, when a share in the family on screen cites it, which deaths gave which shares by that line, and, for each tract, how many owners hold land through them today by the family record, with their exact total and how many of them died with the estate not worked out. Parts of different tracts are never added together. "Shares and owners" opens two labeled lists: each share of an estate, then each owner's part of the land through this line (J. C. Reed holds 5/8 of Reed's land, and 1/8 of it came through the wife line). The walk is labeled with the family the worker read when the search ran, "· Edited family" included, and the date is read at the press, so a page left open past midnight asks for the new day. A line no share in this family cites shows nothing more. The box opens with "wife", which finds the line J. J. Reed's widow took her half under, so the walk shows without guessing a word. "widow" still finds its two Seymour lines.
- How: two steps, because the page keeps the law's full-text index in its rules store and the family in its replay. The worker searches the rules store as before, then runs the new `cypher/questions/law_shares.cypher` on the replay with each line's era and quote and today's date. Its blocks for the unclear check, the cited shares, the shares and the owners are `cypher/questions/law_walk.cypher`'s, text for text: law_walk.cypher now binds the quote id once (`quote_id`), so both files hold the same four blocks. Each tract's owners are added up exactly in the worker (BigInt, reduced at each step), never across tracts. The worker tracks whether its graph holds an edited family through edits and undo, and returns that family's title with the walk. On a date inside a death range it names no owner, as the land does.
- Film: the law-search take is an add-back, not in the default cut, and its query, "half-blood", finds no line a Reed share cites, so its frames and its assertions stay as they were. The orchestrator approved the screen change.
- Checked: `tests/test_law_walk.py` pins the shared blocks text for text, and that the two steps give law_walk.cypher's rows, line for line, for 21 texts and dates, a date between the deaths and a date inside one. An era or a line the family doesn't hold finds nothing. `web/src/engine/search.test.ts` replays Reed in the worker: "wife" walks on one line, with Rachel's 1/2, the eight owners and the tract's 1/2 total, the reply names the court's family, after an edit it names the edited family and its walk holds the added heir, after undo the court's again, a 1920 date names no owner, and a search with no date stays the rules store's alone. The shared-blocks test compares the four blocks as written, every space and line break included (a planted blank line fails it). `web/tests/e2e/law-search.e2e.ts` presses Search on the pre-filled box and reads both lines, the closed list and its eight owners, and checks "widow" walks nothing and the walk passes axe outside Firefox.

### The judges' guide says what verify.py checks, and that it runs no tests

- What: `docs/JUDGES.md` said `scripts/verify.py` would "re-run every published claim". It works out every fact in `facts/FACTS.json` again and checks `docs/FACTS.md` and the README's results, lookup and store blocks against them, and for each row of `claims/claims.yml` it runs the ledger checks in `scripts/claims_grep.py`: a shipped row's wording is on its page, its proof is in a file it names, and it names a test that exists or says why none can, and a blocked row's wording isn't on its page. It never runs those tests (found in the whole-repo review). The guide now says exactly that, that `uv run pytest` runs the Python tests while the web and phone tests run in their own suites, and that verify.py also fails if the committed store is missing or its bytes change while it runs.
- How: verify.py's docstring, the `docs/commands.md` entry (written by `scripts/write_commands_md.py`, whose exit 1 now also names a missing or changed store) and `tests/test_verify.py`'s docstring say the same. Running every named test from verify.py would need pytest and break its "Python alone" promise.
- Checked: a new test in `tests/test_verify.py` pins the guide's sentences and the absence of the old phrase, then runs verify.py in the test process with every process it starts recorded: it passes and starts no pytest (a planted start fails it). The first review of this change found the draft overstated what each row proves and what `uv run pytest` covers, and that its exit 1 text left out the store check. Those are fixed here.

### Show Relate's query plan when Under the hood opens

- What: "Query plan from Relate" in the Under the hood panel now opens by default, so the PROFILE line, the plan table and "Times change from run to run." show as soon as a judge opens Under the hood, one click instead of two (product gap audit item 13). A user who closes it keeps it closed while the date, an edit or the live counts change.
- How: `web/src/ui/UnderTheHood.tsx` holds the plan's open state in the panel, starting open, and updates it on each toggle, so a refresh that replaces the plan doesn't reopen it. Nothing else on the panel changed.
- Checked: `web/tests/e2e/hood.e2e.ts` reads the plan without a click, closes it, moves the date and adds a late heir, and checks it stays closed; the phone test reads the open plan and scrolls it sideways. Codex wrote the change, which I reviewed.
- Film: the hood take in the web capture script clicks "Query plan from Relate" to open the plan. With the plan open by default that click closes it, so the take must drop that click and frame the plan as soon as Under the hood opens.

### A refusal one statute decides carries that statute's sentence

- What: where one statute decides a refused death, the refusal now carries it. An unknown widow's election carries the 1863 Code's dower sentence ("If the wife elects to take Her dower, she has no farther interest in the realty."), an unsettled share count the clause that counts the shares, and a child born after the death outside the quoted terms O.C.G.A. 53-2-1(b)(1). `engine.REFUSAL_LAW` lists the three codes, the quotes that can hold each statute and a phrase that marks the one sentence the refusal turns on; `engine.refusal_law` finds it in the era's own quote, and `Reason.law` carries the era, the quote and that sentence. Every other code carries none: each is a gap in the record, a case the engine doesn't build, or a rule no source has settled, and quoting a statute there would point at one that doesn't decide it. Nor does a spouse a widow-only rule doesn't cover: the dower sentence decides nothing for a surviving husband.
- How: the export writes `code_quotes` beside a refused death's codes (index-aligned, null where no statute decides the code) and the quotes they name, read from the store with `cypher/quotes_cited.cypher`, in `refusal_quotes`, apart from `quotes`, which still holds only what settled shares cite (the Android store parity test asserts that). Both keys appear only when a refusal carries a law, so Brittain Bros. Co. v. Davis gains them and the other court exports change only in their engine digest. Jones v. Alexander's refused death has a surviving husband under the widow-only 1863 rule, so it carries none. `data/export/schema.json` and the generated `web/src/engine/export-types.ts` describe both. `everyheir holdings` and `everyheir what-if` print the cite, the sentence and the source URL under the code. MCP replies are unchanged: the model test's tool replies are pinned. `docs/CHANGES-AFTER-SEAL.md` has the engine change's row: no share, code or holding changed.
- Checked: `tests/test_refusal_law.py` checks every era: each law is one sentence of the era's own quote that holds the phrase once, every era that can refuse an unknown election or an unsettled count quotes its law, and only the two 53-2-1 eras carry the after-born rule. It settles a 1896 death with a surviving husband, refused `spouse_not_covered` and `election_unknown` with no law on either, a 2012 after-born child (law) and a 1990 one (none), lines `code_quotes` up with a mixed list of codes, reads both court exports, and runs `everyheir holdings` and `everyheir what-if` on Brittain. A fresh Codex review found the dower sentence on Jones's husband; that fix is here. It also flagged that the engine's seven-day test is stricter than 120 hours, but the after-born statute still decides that missing fact and the refusal's own message names the engine's test, so the quote stays. The 1982 Code's quotes are fragments of one sentence, so the export's `sentence` is the whole quote there, and the schema says so. The full suite, ruff, mypy and every generator's check pass.

### What-if on a family typed in the browser

- What: the death cards' "What if?" and the what-if form now work on a family typed in the web page, as they do on a court family: take a death away, move its date, or work it out under another law, on a copy (product gap audit item 14). Before, both were hidden for a typed family, and for a good reason: the worker answered every what-if from the court replay, so lifting the gates alone would have answered from the wrong family.
- How: `OwnFamily` (`web/src/engine/own-family.ts`) gains `whatIf` and `whatIfEra`, which build a new family from the same entry steps with the change applied and settle it, as `Replay.whatIf` and `Replay.whatIfEra` do for a court family (the person a law is tried for settles under that law even before they hold a share, as in `replayEdits`). `what_if` and `what_if_era` requests carry `privateFamily`, and the worker answers a private one only from the typed family's graph and refuses with an error when there is none, never from the court graph. The typed family's own sender passes only those private requests and `rule_eras` through. A death the typed family can't work out reads "estate is not worked out", not "the court record". A what-if runs only on a typed family whose deaths were settled together (the page always settles them that way), since the copy settles every death and would otherwise also settle deaths the family left open. One difference from a court family's what-if, kept on purpose: when the question gives someone a share they didn't hold before and their death is then refused, the typed family's copy stops there and shows the estates after it as not worked out, where the court replay skips a death the record never listed.
- Checked: `web/src/engine/own-family-what-if.test.ts` asks a private what-if with no typed family open and gets the error, not the court answer; for a typed family, moving the holder's death gives exactly the holdings of the same family typed in from scratch with the moved date, the other-law what-if gives those shares with the original dates, removing the death leaves the holder holding 1/1, and the live family's facts, deaths and holdings are unchanged after all three. A family settled one death at a time gets the error instead of a what-if. `web/tests/e2e/own-family.e2e.ts` uses the card and the form on a typed family. Codex wrote the change, which I reviewed; locally the own-family and what-if e2e files ran on every browser project.

### Say plainly that the held-out rerun gives the same verdicts as the sealed run

- What: `bash scripts/judge-demo.sh` now prints one plain line right under the held-out rerun's heading: "Same verdict on every court-decided figure as the sealed run: 3 of 7 matched, 0 mismatched, 4 refused." Before it, the "after the seal" lines came first and read like failures to someone skimming (product gap audit item 11). If any figure's verdict differs, the line says "Different from the sealed run on N court-decided figures" and gives both tallies.
- How: the CLI compares each court-decided figure's verdict, keyed by family, kind, tract, date, owners, death and court share, between the rerun and the sealed result for the same families, so equal counts with two figures that swapped verdicts still read as different, and a family still blind is never counted as a change. The line shows only beside the sealed result, so the development set and a clone without the seal pin print nothing new. The README's "The last lines it prints" block, `docs/commands.md` (written by `scripts/write_commands_md.py`) and `web/src/evidence/court.json` (written by `web/scripts/court-evidence.py`) carry the new line.
- Checked: `tests/test_sealed.py` reads the real line right after the rerun heading and before "after the seal", a changed verdict gives "Different ... on 1 court-decided figure" with both tallies, two figures that trade verdicts give "on 2 court-decided figures" with equal tallies (also when both are for the same owner, tract and date with different court shares), a family left blind is left out of both sides, and a development rerun prints no comparison. `tests/test_cli.py` checks a clone without the seal pin, `tests/test_judge_demo.py` compares the README block with the real output byte for byte, and `tests/test_web_court_evidence.py` compares the web evidence with its script.

### FACTS holds the court graph's counts for every figure

- What: `facts/FACTS.json` gains `court.graph.opinions`, `court.graph.figures`, `court.graph.matched`, `court.graph.refused` and `court.graph.mismatched`: the nine opinions in `data/court-families.rl` state 33 figures (ones a court decided, ones a party claimed, and ones an opinion recounts), the engine's shares match 17, refuse 16 with a reason, and differ from none. The mismatched label says that for a claimed or recounted figure a difference would not be an engine error (from the review). The registered held-out test stays the 7 court-decided figures within them (`court.sealed.*`). A write-up can now draw that sentence from FACTS keys instead of typing the numbers.
- How: `scripts/make_facts.py` opens the court store read-only (relate-db) and runs `cypher/court/court_check.cypher`, the same query the court check section of `docs/try-it.md` prints, and counts its rows and verdicts. It stops on a missing store, an empty result or a verdict it doesn't know. `--check` and `scripts/verify.py` recompute the keys like every other fact.
- Checked: a new test in `tests/test_court_opinions.py` holds the five keys equal to the query's own counts (33, 17, 16, 0 and 9 opinions). `make_facts.py --check` passes on the rebuilt sheet.

### The agent guide says settle_all needs every death

- What: `settle_all` settles only the deaths in its `deaths` list and answers ok for a short list. AGENTS.md never said what goes in that list, and a death left out isn't settled, so `read_holdings` then shows the dead person still holding their share, marked `died_with_estate_unsettled`, with nothing naming the missing death (found in the whole-repo review: a holder who died in 2000, a child in 2001 and a grandchild alive in 2002; `deaths=["h"]` gave the dead child 1/1). Step 6 now says to list every person entered with a death, in the order they died, that nothing tells you if one is missing, and that after a refused death it settles no more, so the order can decide which deaths settle. When the record doesn't show who died first, it says to list deaths by the first day each could have happened and tell the person the order is a guess. The limits list says what a short list does, and the next limit now says a refusal stops every death the tool hasn't reached yet, since a death that waits for a share can settle after one listed later.
- Why docs only: a guard in `everyheir mcp` that refused a short list would change the registered model test. 10 of its 30 recorded arm B runs list fewer deaths than they entered (Reed v. Norman leaves out a child who died before her mother, so never held a share; Payton v. Johnson lists one death, which is refused first), and `tests/test_mcp_server.py::test_mcp_replays_all_arm_b_runs` replays every recorded reply through the server. The tools stay as registered.
- Checked: `tests/test_agents_md.py` pins step 6 and the limit, and runs both claims on the real tools. The short list leaves the dead child holding 1/1, marked unsettled, and every death gives the grandchild 1/1. With two first holders where the second death is refused, listing them in the order they died lets a date between the deaths read, and the reverse order refuses it as `earlier_death_refused`. A child listed before the holder still settles after the holder, because a death that holds no share yet waits for one. (The first review of this change caught an earlier draft saying that listing a death that held no share is always safe: after a refused death it isn't, so that line is gone.)

### The agent guide says the web page answers a refused date differently

- What: on a date `read_holdings` refuses after a refused death, the web page can still show the person whose death was refused holding their share, marked "estate not worked out" (the land bar's owner label, the what-if's tag). `everyheir holdings` and `read_holdings` list no owners for that date. AGENTS.md's limits list now says so, right after the bullet on those refusals, and tells an agent to report the refusal, never an owner the web page shows. The policy came from the web lane. The first review of this change found the draft promised all three surfaces (land bar, worksheet, what-if) in every case, which isn't so: a typed family whose first death is refused stays on the form, Bell v. Carter's land bar names the first holder without share rows, and Jones v. Alexander's date control ends before the refused death. So the guide says "can".
- Checked: a new test in `tests/test_agents_md.py` pins the sentence after the refusals bullet, finds "estate not worked out" in `LandBar.tsx` and `WhatIf.tsx`, and finds the CLI's exit 1 row in the guide's own table.

### Correct an old web changelog line about the sealed record's equal split

- What: `web/CHANGELOG.md`'s entry of 2026-12-03 said "The sealed record itself has baseline_matched 0." The sealed record holds no equal-split comparison at all. `src/everyheir/sealed.py` recomputes it with every figure's equal split marked "not compared", so the summary's `baseline_matched` of 0 counts no comparison, not seven figures the equal split missed. That one line now says so (found in the web lane's judge walk). Nothing else in either changelog changed.
- Checked: `web/src/evidence/court.json` shows the sealed summary's `baseline_matched` 0 beside `decided_total` 7, and `sealed.py` sets "not compared" for each figure's baseline verdict.

### The README names the property test's oracle and how many trees it checks

- What: under the judge itinerary, the README now says that `tests/test_properties.py` makes 60 random family trees, works out each split with a plain recursive walk of the tree in Python, without the graph, and requires the engine's answer to match it exactly. It gives the command, `uv run pytest tests/test_properties.py`, and says CI runs the same 60 trees every time.
- How: the count is the oracle test's own `@settings(max_examples=60)`. A run with the CI profile's statistics showed 60 passing examples (and 8 invalid ones Hypothesis drew and threw away).
- Checked: `tests/test_readme_property_oracle.py` reads `max_examples` from the oracle test's decorator with `ast`, requires the README line with that number in both places, and checks that the oracle compares exact fractions (`assert shares == want`) with a walk (`expected`) that takes only the generated tree.

### The README shows the holdings query's own Cypher

- What: under "How it uses Relate", after the paragraph on how the work splits, the README shows the start and end of `cypher/holdings.cypher` in a fenced `cypher` block: the match from the first holder over `PASSED_TO` up to 30 steps, the filter to deaths certainly over by the date, and the return of each owner's share, paths and unsettled flag. One comment line marks where the fraction arithmetic is left out.
- How: the excerpt is nine lines copied from the file, not retyped.
- Checked: `tests/test_readme_holdings_excerpt.py` finds the one excerpt in that section, requires 6 to 10 lines, and requires each run of lines between elisions to be in the file unchanged, contiguous and in order, with the elision standing for at least one real line. Changing `<=` to `<` in one excerpt line failed it, and restoring the line passed it.

### Show which features each phone app has, and that 1.4 is on the App Store

- What: the README's phone apps section chained sentences about which App Store builds predate which features (product gap audit item 12). It now has a table of six features across the web page, the iPhone app (App Store 1.4) and the Android app (not published), every cell "Yes", then the phone claims in full (one sentence for the nine families, the law search and the will notice, and the existing sentence on the lawyer questions) and one sentence on which App Store version first had them: 1.3 (12) the lawyer questions, 1.4 (13) the nine court families, the law search and the will notice. The iPhone line now says version 1.4 is on the App Store, released December 5, 2026, where it said Apple approved 1.3.
- How: `docs/mobile.md` records Apple's public lookup on 2026-12-06 (version 1.4, `currentVersionReleaseDate` 2026-12-06T02:00:09Z), the source for "1.4 is on the App Store". `scripts/write_fact_sheet.py` reads the App Store version from that lookup line and the build from the builds table, and its two date rows now say they are the last recorded App Store Connect read-back. The claims rows for the phone features keep their ids, proofs and tests and say the sentences under the table.
- Checked: `tests/test_claims_ledger.py` holds every prose sentence in the section to a WIRED claims row and every table cell to "Yes" (a planted "No" fails it). `tests/test_no_play_store_claims.py` and `tests/test_fact_sheet.py` read the 1.4 line and the table header from the lookup record. Codex drafted the change; I reviewed it and put the claims back in full where its draft had shortened them to cell text.

### Public text names other entries as an audit or another entry, not the grading notes' word

- What: 21 older CHANGELOG lines named where a fix came from with the word internal grading notes use for other entries. They now say "an audit", "the audit", "a self-audit", "an audit check" or "another entry", and one says "Our family files" where it meant this repo's. These are the only edits to old CHANGELOG lines, and each keeps its meaning. `scripts/research_leak_guard.sh` blocked a private folder by that word; it now blocks any `<word>-grades` folder (`[a-z]+-grades`), so it blocks the same folder and more without spelling it.
- How: every tracked file was read for the word, with "arrival" left out (a court opinion's "arrival at majority" and the land animation's `arrivals`).
- Checked: `tests/test_no_contest_wording.py` walks every tracked and untracked-but-not-ignored file except the sealed answers, requires more than 1,000 files, and fails on any use; a control proves it finds the word and passes "arrival". With the old guard line put back it failed, and with the new one it passed. The guard passes the tree, still passes its own selftest, and reported a planted `peer-grades/a.md`.

### The review's fixes to batch 2's tests and the iPhone 1.4 claim

- What: `tests/test_no_contest_wording.py` lists files with `git ls-files -z`, so a name git would quote (a non-ASCII one) is read as it is on disk instead of skipped. The `phone-ios-on-store` claims row proves "Version 1.4 is on the App Store" with Apple's 1.4 lookup in `docs/mobile.md`, not the 1.3 read-back. The phone table test in `tests/test_claims_ledger.py` checks the six feature names as well as their cells.
- Checked: a planted `docs/café-probe.md` holding the word failed the wording test, and removing it passed. The claims, phone-store and wording tests pass.

### Say what would settle the rest when a death is refused

- What: when a holdings answer stops at a refused death, `everyheir holdings` now ends with what would settle the rest.
  - Brittain Bros. Co. v. Davis: "To settle the rest, settle the death of J. W. Davis. It is refused for 1 reason, given above. It holds 1 of 1 owners' shares, the whole of davis-half-interest."
  - Jones v. Alexander: "... It is refused for 2 reasons, given above. It holds 1 of 3 owners' shares, 1/3 of polk-county-land."
  - Bell v. Carter: "It is refused for 5 reasons, given above".
  - Every other death the family file lists that is over and unsettled on that date gets "Waiting on the death of <first death>: the estate of <name>, <share>."
  - "Given above" is the death's block, which prints each reason in the engine's own message, naming the people, as before. The line names no code: a test runs all five refused court families and fails on any refusal code in these lines.
  - Under each reason the death's block now prints its fix. An unknown election's fix names the role the record gives the surviving spouse: "Add the widow's election if the record states it." for J. W. Davis, which is the catalog's own sentence, and "Add the husband's election if the record states it." for Jones, where the catalog's would be false. With no recorded sex it says "the spouse's". Every other fix is the catalog's. The export carries these as `fixes`, index for index with the codes.
- Why only the death, its codes and its share: every client stops at the first refused death, so that's the only death whose reasons are known. A count of facts can be wrong either way: once the record shows a widow survived, it needs her election, and one exact death date can answer two reasons. "No fact you can add settles it" was false too: a recorded sex, a sixth surviving child or, from 1998 on, a surviving relative can each settle one. The refusal catalog's sentences are written for any family and can misstate this one: Jones's spouse is a husband, so "the widow took dower" would be wrong. So the line restates no reason and names no code.
- How: `src/everyheir/to_settle.py`.
  - The owners, shares and unsettled flags are `cypher/holdings.cypher`'s rows on the date asked (`Graph.holdings`), so the counts and the waiting owners come from the graph.
  - A death the family file doesn't list is never replayed, so it isn't shown as waiting. It still counts among the owner rows.
  - No line is printed when the refused death holds nothing yet on the date, or when a share there can't be read in 64 bits.
  - The export carries the same as an optional `to_settle`, read once every listed death is over, with the engine's message for each code and the holdings command's lines. It's described in `data/export/schema.json` and the generated `web/src/engine/export-types.ts`. Bell, Brittain, Hughes v. Heard, Jones and Payton v. Johnson gain it.
  - MCP replies are unchanged. The engine digest doesn't change, so no court result or seal row does, and no FACTS count moves.
- Checked: `tests/test_to_settle.py`:
  - runs the holdings command on Brittain (whose message is printed above the line), Jones, Bell and Payton v. Johnson for their lines, and on Reed v. Norman for none;
  - builds a family of two half-holders whose first listed death refuses: the second waits only once its death range has ended, still waits when the replay never returned it, and doesn't wait when the family never lists its death;
  - checks that a refused death holding nothing, or a share too large to read, prints no line and keeps the refusal;
  - reads Brittain's and Jones's exports.
- Reviews and fixes:
  - Codex round 1 found one high and seven medium cases: a share too large to read crashed the line, "needs N facts" could be wrong either way, adding an heir after 1998 was ruled out, waiting owners came from the replay list instead of the graph, and an empty holding gave "0 of 1".
  - Round 2 found "No fact you can add" still false in two more cases, and an owner whose death the file never lists shown waiting.
  - Round 3 found the catalog's sentences misstating Jones's husband and a pre-1998 death whose mother survived.
  - Each now has a test, or the claim is gone.
  - The web lane, matching the page to these lines word for word, found that a name ending in a period (James Payton, Sr.) got a second one. Now it doesn't.

### Every refused death carries the engine's message and fix for each reason

- What: in every export and in the random and remote-heirs vectors, a death the engine refused now carries `messages` and `fixes`, index for index with its codes.
  - `messages` is the engine's own message for each reason, which names the people, for example "the record does not say whether the husband of that daughter (grantor to B. M. Jones) took dower or a child's part".
  - `fixes` is the refusal catalog's fix, except an unknown election's, which names the surviving spouse's role as the record gives it (`to_settle.fixes`).
  - A death the replay never reached (`earlier_death_refused`) carries neither: no engine reason was given for it.
- Why: the web's TypeScript port of the engine has the codes but no message text, so its what-if alert fell back to the catalog and called Jones's surviving husband a widow. With the engine's words in the exports and vectors, the port can be checked against them word for word.
- How: `export.deaths_of` writes both on each refused death. `data/export/schema.json` and the generated `web/src/engine/export-types.ts` describe them. No engine or Cypher file is touched, so the engine digest, the court results, the stores and the FACTS counts are unchanged.
- Checked: `tests/test_refusal_messages.py` walks every export and all 535 random and remote-heirs vectors.
  - Every engine refusal carries both, with lengths equal to its codes, and there are more than 50 of them.
  - Every settled or never-replayed death carries neither, and at least one never-replayed death exists to check.
  - Every fix except an election's is the catalog's.
  - Brittain Bros. Co. v. Davis and Jones v. Alexander carry their exact messages and fixes.
  - The test failed before the export wrote the fields and passes after.
  - A Codex review found the first version passed with two messages swapped and with an "uncle's election". Now each message must hold a phrase only its own code's message holds, and every refused code must have one. Each election fix must name the widow's, husband's or spouse's election, and never the widow's beside `spouse_not_covered`. Both mutations fail it.
  - The review's other two findings are the web side: the browser's replay and its remote-heirs parity test don't yet produce these fields. The web lane's port lands on this branch before it merges.

### Settle 1,000 generated families against a plain recursive split

- What: `src/everyheir/split_check.py` holds the recursive walk the property test used, and `scripts/split_check.py` settles 1,000 families from seed 20261207 through the graph and compares each with the walk.
  - `results/split-check.json` records the seed, the count, the result, and the SHA-256 of the engine and of the walk's module.
  - `scripts/make_facts.py` reads it into `split_check.*` facts and refuses a record either has outgrown.
  - The README's results table has a row for it, written from FACTS.
  - `tests/test_properties.py` imports the walk instead of keeping its own copy.
- Why: the property test's 60 trees ran on every test run, but no number a reader could rerun said how many families the graph had matched.
- Checked:
  - The run matched 1,000 of 1,000: 962 settled with the same 15,510 shares, and 38 refused for the same reason.
  - `tests/test_split_check.py` settles the first 30 families on every run, recounts the record's outcomes without the graph, and catches a walk that gives the spouse a thousandth too little.

### The MCP instructions say which tool to call first and what to tell on a refusal

- What: `everyheir mcp`'s instructions now give the order: enter the facts, call `settle_all` once with every death, then `read_holdings`. When a death is refused, they say to tell the person the missing fact and give no share.
- Also: the README and `docs/try-it.md` name the MCP clients each server was run in, and the ones it wasn't.
- Checked: a test pins the text, checks that every tool it names is in `tools/list`, and checks they appear in the order they're called.

### Run the judge path on macOS too

- What: `public.yml` has a `judge path (macOS, no uv)` job. It runs the README's quick start on a Mac runner with Python 3.13 and no uv on PATH, checks the printed lines, then runs `verify.py`.
- Checked: `tests/test_public_workflows.py` and `tests/test_main_green.py` list the job and check its steps.

### The CLI checks the committed store against its pin before it opens it

- What: `law-search` and `route` refuse a `data/every-heir.rl` whose SHA-256 isn't the one in `data/MANIFEST.sha256`, and say how to restore it (`store.unpinned`).
- Checked: `tests/test_store_pin.py` covers a matching store, changed bytes for both commands, a store with no pin, and the repo's own store.

### Every command refuses an unknown id by name

- `what-if --dies-tomorrow` with a person the family doesn't have now says so. Before, the replay of earlier deaths reported one of their refusals instead.
- `check-opinions --engine` without `--seal` is a usage error. Before, the digest was dropped without a word.
- `scripts/record_person_check.py` refuses an unknown quote id and an empty list. Before, an unknown id stopped it with a KeyError, and an empty list was recorded as a check of no quotes.
- MCP `read_holdings` on a tract no first owner holds is refused as `unknown_tract`. Before, it read back as owned by nobody. The new code is in `docs/refusals.json`.
- Checked: each has a test that failed before its fix. The person-check test runs on a copy of the rules, and a control run with a real id writes to the copy only. The recorded MCP runs never read an unset tract, so their replies are unchanged.

### Guard against contest talk and submission drafts in tracked files

- What: `tests/test_no_contest_wording.py` also fails on placings, prize ranks, talk of what a panel is after, and a submission form's own section headings. It also fails on a file named like a submission draft.
- Left out: `sources/` (quoted law, whose acts use some of these words for their own subjects) and the test's own path.
- Checked: eight planted phrases are found. The engineering wording the repo uses ("wins over 3", "a judge would make") isn't. A planted heading in an untracked file fails the walk.

### Every sameness sentence in the README names what backs it

- What: `tests/test_readme_identity_claims.py` lists each README sentence that says identical, same, matches or byte for byte, outside code and generated blocks. Each one is checked against the committed results or FACTS, the code it describes, or the test that proves it. Prose is labelled prose.
- Checked: 34 sentences are listed. A new one fails until it's listed. With the inputs emptied, every one of the 25 non-prose checks fails.

### Say who encoded the court cases next to their numbers

- What: the README results block, the court table, the fact sheet, the model test page, `docs/JUDGES.md`, `docs/LEGAL_DESIGN.md` and `docs/try-it.md` say a separate Claude Code agent encoded the held-out cases. They say Reed v. Norman was encoded in the session I built the engine in.
  - `scripts/write_readme_results.py` stops if a family file's `encoded_by` says otherwise. It never opens the answer file.
  - `docs/CHANGES-AFTER-SEAL.md` says its review rounds were AI code reviews.
- Also: `docs/JUDGES.md` says five of the eight cases have a decided figure, seven in all.

### Fixes from a cold run of the README and a claims pass over every public page

- Cold run:
  - The no-uv path says which commands to run from `.venv-pip/bin/`.
  - `install-relate.sh` warns when its folder isn't on PATH.
  - Docker has stop and clean-up lines and a note on the expected build warnings.
  - The itinerary gives the full `holdings` form.
  - The demo's two engine ids are explained.
  - The Gigger row shows the sealed result and today's.
- Claims pass:
  - HB 327 is dated 2025, effective July 1, 2025, in the README and `docs/family-format.md`.
  - `law-search`'s help says it searches court lines too.
  - 21 fixes in `docs/` were each checked against code or vectors first: lawyer questions on the phones, CI job lists, axe and project counts, `no_heirs_in_scope` and `descent_too_deep` wording, 53-2-1(b)(1), the from-empty vector's refusal, the phone form's heading, the relate-notes test scope, and more.
  - The README and `docs/privacy.md` name the page's only two browser writes.
  - `.env.example` says which variables are read from the file and which from the shell.
  - Two new Limits bullets: an absent spouse or child, and an owner with no recorded death.
- Checked: `claims_grep.py` passes, and the tests that pin each sentence were updated with it.

### The review's fixes to batch 4

- Codex round 1 on the batch found two high and six medium cases. Each was checked against the code first.
  - The split-check record now pins the rules file and the Relate version. It refuses an impossible matched count, and its settled, shares and refused counts are recounted from the seed. Before, a record could stay current after the rules changed, and a matched of -1 passed.
  - The split check now refuses an heir named twice and a refusal with more than the walk's one reason. Each family's decedent holds a tract, and `holdings.cypher` must read the walk's owners back from the graph after the settle. So a write that stored a share under the wrong heir fails. All 1,000 families still match, and a run takes a few minutes.
  - The MCP instructions now ask the eligibility question before each child link, as AGENTS.md does, and say a refused death is listed in an ok reply's deaths.
  - `unknown_tract` comes only after the session's own answers (settle_all not run, a bad date, a blocked replay), and its fix no longer names a step the frozen session forbids.
  - The README's who-encoded sentence stops unless every family file names a known set and its encoder, and the held-out count matches. It refuses a linked family file, so it can't reach the answer file through a link.
  - The README sameness test counts only top-level tests that assert something. It needs each listed sentence to appear once, and its mutation test calls the checks it mutates.
  - Lows fixed:
    - `what-if --dies-tomorrow` reports an unknown person the way the other modes do (`unknown_person`, exit 1).
    - A quote id given twice is refused.
    - The wording guard catches double spaces and a curly apostrophe.
    - The macOS job checks relate is on PATH before it checks the printed lines.
  - Wording fixed:
    - The split-check facts say which counts are read and which are recounted.
    - The Compose teardown sets the build SHA.
    - A Limits line says each settled death lists the child links it assumed. Another says when the page shows "Living status unknown".
    - The 30-generation limit is described both ways.
    - The CI docs say a hand-started run needs `run_public_jobs`.
    - `.env.example` says the values are read from `.env`.
  - Accepted, not changed: `law-search` and `route` take the earliest date from `families/reed-v-norman.json`, which the store's pin doesn't cover. That check came before this batch, and changing it needs an edited family file.
- Checked: each fix has a test. The record and encoder tests plant the bad input and watch it fail. The split check reran all 1,000 families.
- Codex round 2 on those fixes found six medium cases, each checked against the code and fixed:
  - The split-check record also pins the source files the rules quote. A changed source can make a rule unverified, which the rules hash alone missed.
  - The README's split-check row stops unless every family matched. The row's "the same shares" and "the same reason" counts hold only then.
  - The MCP instructions say a No leaves out that link, so no share passes to the child through that parent. A child with two parents can still inherit through the other.
  - The who-encoded sentence also stops unless the one development case is Reed v. Norman, which it names.
  - The sameness test counts only assertions in a test's own body, never in a nested function that may not run.
  - The Limits line names where the assumed child links appear: `everyheir holdings` and the page's worksheet. The MCP replies don't list them.
  - Also: `tests/test_ci_config.py` allows `macos-15`, the macOS judge path's pinned image.
- Checked: each case has a test that plants it. The split check reran all 1,000 families: 1,000 matched.
- Codex round 3 confirmed the five other fixes. It found AGENTS.md still telling an agent that a No leaves the child out of the shares. AGENTS.md and `docs/family-format.md` now say no share passes to the child through that parent, as the MCP instructions do.

### Open an entered family where the page does, and check a birth range for "Living on record", on both phones

- What: both phones now open an entered family on the latest last day among its settled deaths, the later death on a tie, or the first holder's death when none settled, as the page's `openingAsOf` does. They used to open on the last settled death in `cypher/deaths.cypher` order. When a death range ends after a later-starting death, that date leaves the range unclear and shows no owners. Before showing the family, the form reads the owners on the date it opens on when that date can be answered, as Android and the page already did. The iPhone checked the old date, and skipped the read when that date was unclear. Both phones' "Living on record" now also needs any recorded birth range to end by the date, unless the record has the owner alive on the date itself, as the page's `ownerStatus` has since #151. The two rules are `Opening` in each phone's core (`ios/EveryHeirCore`, `android/core`). New shared fixture: `vectors/opening-and-status.json`, 8 opening cases and 10 living cases, made-up dates, read by both cores and by two web tests (`own-family-steps.test.ts` and `owner-status.test.ts`, which the web lane OK'd).
- Why: a parity audit against the web after 1.4 found both gaps. Neither shows in a shipped family. The opening gap needs a family entered on the phone with an overlapping range. The living gap needs a birth range the phone's own edits can't enter (the engine refuses a child born after the parent's death with `posthumous_child` or `birth_unclear`). Every court family opens on the same death as before.
- Checked: the core tests read every case in the shared file on both phones (5 tests each), and the web tests read the same cases (18 named cases, with floors of 8 and 10 and a check that each case's holder is among its deaths). On each phone, a device test enters the court example with Rachel Norman Reed's 1920 range and J. C. Reed's death on 1920-06-01 inside it, both worked out. It opens on 1920-12-31 with 1/2 to each new heir, the owners the Python engine gives for the same facts. On 1920-06-01 the engine refuses with `as_of_unclear`. A second device test on each phone enters the same family with a first share of 1/9223372036854775807. The form stops with `share_arithmetic_out_of_range`, and the stop names 1920-12-31. The iPhone test failed before the fix, because the iPhone checked 1920-06-01, which is unclear, so it read no owners and showed the family. The iPhone worksheet test reads the birth range from the store's family row. The Android status test gives the birth range to `OwnerStatus.read` directly, and the Android opening test reads the snapshot's opening index, which the view model selects. Planted controls: the old opening rule failed the iPhone device test and both core tests, and dropping the birth check failed both core tests. On the page, taking each settled death's day without comparing, and dropping the birth check, each failed the web test.
- Review: Codex read the diff (1 medium, 4 low). Fixed: (medium) the iPhone checked the owners on the old opening date, so a family whose opening shares overflow was shown. Low: the docs said a range never leaves the opening date unclear, but a stopped death's range still can, on the page too. The fixture named a web test that didn't read it yet. The phone helpers differ from the page's at its edges (no deaths, or an heir settled without the first holder), which the form never produces, and the fixture now says so. This entry overstated what the Android tests prove.
- Review, round 2 (Codex, on the fixes: 3 low, all right). Fixed: the two overflow tests now check the stop names 1920-12-31, since the first holder's date overflows too. The docs and this entry now say the form skips the owner read on an unclear date. The fixture note says which web test reads which cases, and the web test no longer claims its date check covers the death the phones show. Round 2 found nothing medium or worse, so there is no round 3.

### Fail the Android gate when the emulator ran no device test

- What: `android/scripts/ci-local-android.sh` now runs `android/scripts/check-device-results.py` after `connectedDebugAndroidTest`. It reads the JUnit results written after the run started and fails unless they hold one passed test case for each `@Test` function in `android/app/src/androidTest`. Its `--control` runs as a separate check.
- Why: on the 1.5 branch's first gate run, the emulator's package manager refused the app install (`INSTALL_FAILED_UPDATE_INCOMPATIBLE`), no test ran, and Gradle still printed BUILD SUCCESSFUL, so `emulator-tests` read exit 0 over a results file with 0 test cases. The install worked once the emulator had settled, and the rerun ran all 153. An Android gate run before this check could have passed the same way, and its emulator results can't be read back now.
- Checked: on the rerun's results the check reads 153 test cases for 153 `@Test` functions and exits 0. The control passes: a file with no test case, a file with a failure and a file from before the marker each fail, and a matching file passes. ruff, ruff format and mypy pass on the new script.

### Set the phone apps to 1.5 (14) and 1.5.0 (3)

- What: `ios/project.yml` sets the iPhone app to 1.5 (14) and `android/app/build.gradle.kts` sets the Android app to 1.5.0 (3), for the build with the page's opening date and the birth-range check for "Living on record". The App Store What's New for 1.5 says both, each sentence with its evidence in `ios/app-store/listing.json`, and `check_listing.py --write` rewrote STORE-TEXT.md and review-notes.txt from it. docs/mobile.md and docs/mobile-test.md name the new versions.
- Why: 1.4 (13) is live on the App Store. These two fixes ship as 1.5, with 1.4 staying live until 1.5 is approved and released.
- Checked: `check_listing.py` finds 0 problems in 93 sentences. `tests/test_mobile_doc_counts.py` and `tests/test_relate_android_version.py` read the versions from the build files and find them in both docs.
- Also: the README claim that 1.4 (13) was the first App Store build with the nine court families, Search the law and the will notice used `MARKETING_VERSION: "1.4"` in ios/project.yml as its proof, which the bump removed. Its proof is now the 1.4 (13) row of the builds table in docs/mobile.md, the record its untested note already named. `scripts/claims_grep.py` exits 0 and the claims, commands-page, README and verify tests pass.

### Pin the 54th refusal code in the Android catalogue test

- What: `StoreParityTest.bundledRefusalCatalogHasThePinnedStopCopy` now expects 54 entries in the bundled `docs/refusals.json` and checks `unknown_tract`'s reason and fix word for word.
- Why: #201 added `unknown_tract` for the model tools, and the test still pinned 53, so it failed on the emulator once main was merged into the 1.5 branch. GitHub CI runs no device test, so main didn't show it. The phones never raise this code.
- Checked: the Android gate's new results check reported the failure on the merge (152 passed, 1 failed). After this change the device tests run again on the emulator (see the next gate record).

### Move the README's depth into docs, and the final evidence run

- What: the README keeps every template heading, the first screen and every linked anchor. It moves detail into docs, and drops from 8,350 to about 7,000 words.
  - Where Relate runs keeps a 4-row table: each client, its Relate build, the literal that shows how it opens the store, and one code link. The full table and its notes moved to `docs/relate-notes.md#where-relate-runs`.
  - Other ways into the store is one line of links. The detail moved to `docs/try-it.md#other-ways-into-the-store`.
  - Where the data lives keeps two sentences. The source table moved to the new `docs/sources.md`.
  - Rebuild the data keeps one sentence. The detail moved to `docs/engine.md#rebuild-the-data`, which now also names `schema.json` and `data/court-families.rl`.
  - Phone apps keeps its first paragraph and the store links. The table moved to `docs/mobile.md#phone-apps`.
  - The claims rows for each moved sentence now name the doc it lives in. The tests that read those sentences read them there, and the sameness test lists the moved sentences in their new docs.
- Final evidence run, on the merged head: every output was written again and every committed record compared with it, then FACTS was rebuilt. This covered the stores, both check-opinions modes, the vectors, the page's evidence, the rule checks, the MCP session, the refusal pages, the law page and the 1,000-family split check. `everyheir model-test --check` passed on the committed records.
- Checked: `claims_grep.py` exits 0, and `verify.py` passes. A link check found no broken link or anchor in the README and every touched doc. It caught a planted broken anchor and a planted missing file.

### The write-up's eight images, at the paths it links

- What: `docs/devpost/I1.png` to `I8.png`, the eight inline images the project write-up loads from this repo's raw GitHub URLs, which answered 404 before.
  - They're the finished images: screenshots of the live site and the phones, and diagrams, all from the same build as the film.
  - They're added byte for byte as made. Each was checked for private data first: the only names are the Reed v. Norman family's, from the 1924 public opinion.
- Checked: `tests/test_writeup_images.py` checks that each linked path exists, is a 2400-pixel-wide PNG and has its recorded SHA-256, and that the folder holds nothing else.

### Record iPhone 1.5 (14) and its pre-submission audit

- What: docs/mobile.md's builds table gets the 1.5 (14) row (source `77c26704`, archive UUID `BD2980AB`, IPA SHA-256, VALID), and docs/mobile-test.md gets the build 14 pre-submission audit: the binary checks, the iPhone SE and iPad Simulator runs, the unchanged privacy files and screenshots, the What's New, and App Store Connect's read-back of the prepared 1.5 version. It also names the Android 1.5.0 release's APK and AAB hashes from the same commit.
- Open items it records: the Pixel 10 run of 1.5.0 is PENDING until the phone is back on USB. On iPad, the six own-family UI tests can't reach the form's first field in the phone-sized window, though the form works by hand there. That's a follow-up for the tests.
- Checked: `uv run pytest -n auto` passed (2452), including the doc count and link tests.
- Pixel 10 (filled in after the phone was back on USB): `StoreParityTest`, `CourtVerdictTest` and `LawSearchTest` passed 17 of 17, with the device-results check. The phone's own 1.4.0 APK matched its recorded SHA-256 and went back on, then the 1.5.0 release installed over it and read back as 1.5.0 (3), with Reed's 8 owners, Bell v. Carter's stop card and "2 matches for widow.".

### A stop no longer asks for an election its rule era gives no one

- What: Jones v. Alexander's 1950 death is refused because its widow-only rule era doesn't cover the husband, and because no election is recorded. The second reason asked whether the husband "took dower or a child's part", and its fix said "Add the husband's election", which that rule can't use.
  - The sentence now says only a widow chooses dower or a child's part under this rule era, and that spouse is not recorded as one.
  - The fix says no election applies for a husband (`to_settle.NO_ELECTION_FIX`). Where no sex is recorded, the spouse may still be a widow, so the fix asks for her election only if the record shows one (`IF_WIDOW_FIX`).
  - The codes are unchanged, so the sealed comparison and every court verdict stay the same. `docs/CHANGES-AFTER-SEAL.md` has the row for the new engine digest.
- Why: the UX audit found the stop contradicting itself.
- Checked:
  - `tests/test_no_impossible_fix.py` walks every committed export and vector. It fails if a death the rule doesn't cover asks for an election, or if a covered widow isn't asked. It failed on the vectors before they were rebuilt.
  - The to-settle and refusal-message tests pin the new sentence, both fixes, and a husband case.

### Record or forget an election as an edit

- What: `Graph.edit` takes `{"kind": "record_election", "id", "election": "child_part" | "dower"}` and `{"kind": "forget_election", "id"}`.
  - record_election sets the election recorded at that person's death through the new `cypher/set_spouse_election.cypher`. It refuses an unknown person (`unknown_person`), any other value (`bad_value`), and a second election (`bad_value`, forget it first), so an edit never replaces a recorded fact without saying so.
  - forget_election clears it through `cypher/clear_spouse_election.cypher`, which the page already ran and the engine now runs too.
  - The engine digest changes, and `docs/CHANGES-AFTER-SEAL.md` has the row. No court check runs an edit.
- Why: the UX audit found a court family's stop asking for the widow's election with no way to add one. The page's forget_election also had no engine counterpart, so no vector pinned it.
- Checked: `vectors/edits.json` has two new cases on a 1920 widow-elects family:
  - recording on an unknown person, a bad value, then a valid election, a second one, a forget on an unknown person, and a forget;
  - forgetting a settled death's election, which is refused with `election_unknown` and changes nothing.
  The vectors now cover both new kinds.

### Edit, then settle again what the edit unblocked

- What: `everyheir.edit_settle.edit_then_settle(graph, raw, change)` runs `Graph.edit`, and if the edit commits, settles every death the family lists again in the file's order, under `court_check.settle_listed`'s rules.
  - A death whose person holds nothing yet waits, and the first refusal stops the deaths after it.
  - A death the edit's replay already settled keeps that settlement.
  - `Graph.edit`'s own contract is unchanged.
- `vectors/edit-settle.json` (written by `uv run python -m everyheir.edit_settle --write`) pins it on real court families for the page's port. Each case gives the deaths in the export's shape and the holdings after the step:
  - Payton's other adult child known alive settles James Payton, Sr.
  - Brittain's widow's election settles J. W. Davis.
  - Bell with one of five children dated still refuses, with four reasons.
  - Reed has nothing left to settle.
  - An election that isn't one is refused and settles nothing.
- Why: the UX audit found a stopped family still stopped after a person added the fact its card asked for.
- Checked: `tests/test_edit_settle.py` checks:
  - the vectors are current;
  - Payton and Brittain settle;
  - Bell refuses with fresh reasons;
  - a refused edit changes no holding;
  - an already settled death isn't settled again (counted with a wrapped settle);
  - the first refusal stops the deaths after it.

### Keep the registered sentence for an unknown election, and fix only the fix

- What: the unknown-election sentence for a spouse a widow-only rule doesn't cover is back to the wording the model test registered. The fix still says no election applies for a husband, and asks for an election only if the record shows a widow when no sex is recorded.
- Why: the model test's tools are frozen as registered, and they reply with the engine's sentence. The changed sentence made the replay of the recorded runs differ (Jones v. Alexander, arm B, tool call 19), and `everyheir model-test --check` failed. The stop's contradiction was its fix, which `to_settle.fixes` carries outside the frozen tools.
- Also: `tests/test_wire_parity.py` sorts the new `election` parameter of `cypher/set_spouse_election.cypher` into the non-date parameters.
- Checked: `everyheir model-test --check` passes and every arm B run replays. `tests/test_no_impossible_fix.py` still finds no fix asking for an election the rule can't use. `docs/CHANGES-AFTER-SEAL.md` has the row.

### Say what changed after the seal above the reasons the replay differs

- What: `everyheir check-opinions` prints one plain line above the "after the seal:" reasons: "After the seal, the engine and the rules changed, each change listed in docs/CHANGES-AFTER-SEAL.md, so the replay's deaths and holdings differ in detail from the sealed prediction. All 7 court-decided verdicts are the same."
  - It names only the inputs that changed.
  - It prints only when the figure-by-figure comparison finds every court-decided verdict the same.
  - The Check page's last lines (`web/src/evidence/court.json`) carry it.
- Why: the UX audit found the reasons ("the sealed prediction deaths differs from the replay") read like a broken seal.
- Checked: `tests/test_cli.py` pins the line directly above the reasons on the repo, and checks it's absent when there's no sealed run to compare.

### The review's fixes to batch 6

- Codex round 1 found five medium cases, each checked against the code:
  - **Reporting after an edit.** `edit_then_settle` reports a death the edit's replay settled as settled, wherever it falls in the file, since that settlement is committed. Before, a refusal earlier in the file reported it as never replayed while its transfer was in the holdings. Only the deaths the edit left unsettled stop at the first refusal.
  - **Phone fixtures.** The election edit cases moved from `vectors/edits.json` to `vectors/edit-elections.json`. The phone apps read edits.json, offer no election edit, and would have refused the new kinds. The engine's tests read both files.
  - **The after-the-seal line.** It names the engine's change list only for the engine, since `docs/CHANGES-AFTER-SEAL.md` doesn't list rules changes. It says the deaths and holdings differ only when a reason says a prediction does, and that they match otherwise.
  - **Elections that aren't text.** `record_election` refuses a list or an object as `bad_value`, where it raised a TypeError. Its seal row is in `docs/CHANGES-AFTER-SEAL.md`.
  - The page's own fix wording is the web lane's port.
- Also: the README's pasted last lines carry the new line, and `tests/test_sealed.py` counts it.
- Checked:
  - A stand-in graph test reproduces the reporting case.
  - The election vectors include a list value.
  - The phone edit vectors are unchanged except for the engine digest.
  - The full suite passes except the fact sheet and the commands page, which are rebuilt after this commit.
- Codex round 2 found three medium cases in those fixes:
  - A replayed death that the edit left holding nothing no longer gives its heirs a share. Holders are built as settle_listed builds them: first holders, then a replayed settlement's heirs only where that decedent held a share. So an heir with no land waits, and can't block an estate that has some.
  - The after-the-seal line (now `cli.after_the_seal`) counts only the deaths and holdings predictions. A difference in the equal-split baseline alone no longer reads as a change in the deaths or holdings.
  - The edit-elections note and this changelog now say what reads that file: the engine's tests.
- Checked: a stand-in graph test reproduces the redirected death, and three cases pin the line: an engine change, a rules change with only the baseline different, and no input changed.
- Codex round 3, the last round, found two more:
  - Holders now grow until nothing new is added. A single pass in replay order missed a child whose settlement replayed before its parent's. A stand-in test reproduces the case.
  - The election vectors' note claims only what reads the file today.
  It confirmed the after-the-seal fix.

### Link the demo film under the live demo

- What: the README has "Demo video (1:58): https://youtu.be/h_fBL2ACivw" right under the live demo link, and `docs/JUDGES.md` has the same line above its first step. The film is public on YouTube.
- Checked:
  - `tests/test_readme.py` pins the line's place, under the live demo and above the action line, and pins its place in the judges' guide.
  - The daily judge monitor reports a link to another site without failing on it, so a redirect at youtu.be can't turn it red.

### Retire the two Relate canaries before judging

- What: `relate-forward.yml` and `relate-next.yml` each have a `retire` job, with no actions, before the check job, and the check job runs only while it isn't retired.
  - From 2026-12-12T01:00:00Z, the retire job writes "Retired before judging; the app pins Relate 1.5.0." to the job summary and the check job is skipped. That's an hour before the submission deadline (December 11, 6 PM Pacific), longer than either check's timeout.
  - relate-next's own date check, which ran through December 17, is replaced by this one.
  - `judge-monitor.yml` is unchanged and runs through December 18.
- Why: both canaries try the newest Relate (relate-forward also the newest CLI release), so a Relate 1.6.0, or a release with no Linux asset becoming "latest", turns them red. A red scheduled run marks main's head while judges look, after there's no one to act on it. The app and the judge path pin Relate 1.5.0 either way.
  - A gate inside the check job wasn't enough: Actions downloads a job's actions before its first step, so a failed download could still turn a retired run red.
  - A gate at the deadline itself could pass a run that then failed after it.
- Checked: `tests/test_canary_retire.py` runs the gate's own text from the workflow file with a stand-in clock.
  - Before the cutoff it leaves the check running.
  - At and after it, it writes the summary line.
  - Without a stand-in it agrees with the real clock, and a malformed stand-in stops it.
  - It also checks that both workflows carry the same gate, and that each check job needs it and ends before judging starts.
- The retire job can't fail a run itself. It continues on error, and a failed gate leaves its output empty, so the check is skipped.
- Accepted: re-running only a check job by hand after the cutoff reuses the earlier gate's answer, and only a person can do that. Nobody reruns these once judging starts.

### Nine of the ten Relate issues are merged upstream

- What: `docs/relate-issues.json` is read again from GitHub with `scripts/relate_issues.py --write`. Four more of my issues were closed by merged pull requests on 2026-12-08: #1133 by PR #1412, #1134 by PR #1430, #1331 by PR #1419 and #1332 by PR #1416. The table in `docs/relate-notes.md` gives each one its PR, the count reads "Nine of the ten are merged upstream", and `tests/test_relate_notes.py` pins the new states. #1329 is still open.
- Why: the Devpost story says nine of the ten are merged upstream, and it points to these notes.
- Checked:
  - All nine PRs merged after v1.5.0 (2026-12-01), which is still Relate's latest release, and after 567c793 (2026-12-02T04:07Z), the commit the Android library was built from. So "none is in a release yet" and "the builds Every Heir uses came before all nine" still hold.
  - `scripts/relate_issues.py --live` matches GitHub, and `tests/test_relate_notes.py` and `tests/test_relate_issues.py` pass.
  - The old notes against the new list fail the check five ways: four rows still Open and the old count.
- Also: `docs/commands.md` is written again with `scripts/write_commands_md.py`. Its only change is the date in the sample output of `scripts/relate_issues.py`, now 2026-12-08.

### The hosted Neo4j Browser works on loopback

- What: `docs/try-it.md` said the hosted Browser at browser.neo4j.io offers only encrypted connections, so it can't reach `relate serve`. That's only true for `127.0.0.1`. The section now gives the hosted route first: enter `localhost:7687` with `bolt://`, and start the server with `--ws-allow-origin https://browser.neo4j.io`, because with `--auth none` relate serve 1.5.0 accepts Bolt over WebSocket only from loopback pages. The npm build stays as the other route. The #1329 row in `docs/relate-notes.md` says the same, and the summary line names both routes.
- Why: on relatedb/relate#1329 the maintainer showed that http mode works once you enter localhost and allow loopback access. Our reply there and this page had both said it couldn't.
- Checked:
  - By hand on 2026-12-08 in Chrome. With the documented `--auth none` command, the hosted Browser's Bolt connect failed and the server logged `websocket origin rejected: https://browser.neo4j.io`. With `--ws-allow-origin https://browser.neo4j.io` it connected over `bolt://localhost:7687`, and the section's query drew both paths (2 records, 4 nodes, 1 HELD and 3 PASSED_TO).
  - `tests/test_browser_door.py` pins the new command (each option, loopback, no `--host`) and the steps. It fails when `--ws-allow-origin` is removed from the page. The npm command stays pinned whole.

### install-relate.sh keeps a newer relate it finds in the folder

- What: `scripts/install-relate.sh` now checks the folder first. When it already holds a `relate` that isn't the pinned 1.5.0 (a different SHA-256, or a link to nothing), the script stops with exit 4, installs nothing and leaves that file as it was. It prints the version that file reports and the command to install 1.5.0 into another folder instead. The pinned 1.5.0 already in the folder still installs again. The README's install section says a newer relate can stay, and why.
- Why: Relate 1.6.0 came out on 2026-12-08, and Relate's own installer puts `relate` in `~/.local/bin`, the folder this script used by default. A judge who already had 1.6.0 and ran the README's install step would have had their own CLI quietly replaced with 1.5.0. The store opens on 1.6.0 too, so there was nothing to gain from replacing it.
- Checked:
  - By hand with the real relate 1.6.0 macOS binary (its SHA-256 matched the digest on the v1.6.0 release): the script stopped with exit 4 before any download, and the file's hash and `relate --version` were the same after.
  - On a copy of `data/every-heir.rl`, relate 1.6.0 gave the same 8 holdings rows as 1.5.0, and `relate serve --mcp stdio --read-only` 1.6.0 answered `read_cypher` with J. C. Reed's 5/8 and refused a `CREATE`. `relate-forward.yml`, run by hand on 2026-12-08 (run 48080965504), passed with the 1.6.0 CLI and relate-db 1.6.0. `bash scripts/judge-demo.sh` with 1.6.0 first on PATH ended with exit 0 and Reed's 5/8 row.
  - Three new tests in `tests/test_install_relate.py`: a newer relate kept with exit 4 (and a link to nothing kept), the pinned file installed again, and the README section with the script's exit codes. The first and the last failed against the old script, then passed.

### All nine Relate fixes shipped in Relate 1.6.0

- What: `docs/relate-notes.md` said none of the nine merged fixes was in a release yet. It now says all nine shipped in Relate 1.6.0, released on 2026-12-08, that Every Heir stays on 1.5.0 for judging, and that the store opens on 1.6.0 too. The README line that points to the notes adds that nine of the ten are fixed in 1.6.0.
- Why: Relate published v1.6.0 on 2026-12-08 (GitHub release 11:37 UTC, relate-db on PyPI and @relate/relate-wasm on npm about two hours later), so "none is in a release yet" was out of date.
- Checked:
  - GitHub's compare API on 2026-12-08, from each fixing PR's merge commit to the v1.6.0 tag: all nine came back `ahead` with `behind_by` 0, so each fix is in the tag (#1131 PR #1147, #1132 PR #1149, #1133 PR #1412, #1134 PR #1430, #1194 PR #1225, #1195 PR #1231, #1196 PR #1224, #1331 PR #1419, #1332 PR #1416). #1329 is still open.
  - `tests/test_relate_notes.py` now fails on the old sentence and checks the new one in the notes and the README.

### install-relate.sh hashes a relate it finds without running it, and checks again before it installs

- What: the check added above ran the `relate` it found with `--version` to name it in the refusal. It now only hashes that file and tells you the command to see its version. It checks the folder again right before `install`, in case a `relate` turned up during the download. Both SHA-256 tools now read the file from stdin. The README's example output says it's what you see after an install.
- Why: a Codex review of the branch found that a `relate` that hangs on `--version` stalled the script before it could refuse, and that one written into the folder while the script downloaded could still be replaced. It also found that `shasum` prints an escaped digest for a path with a backslash, so the pinned file in such a folder was refused with exit 4. And with 1.6.0 already in `~/.local/bin`, the README's two example commands print `Relate v1.6.0`, not the output shown.
- Checked: `tests/test_install_relate.py` now uses a stand-in `relate` that sleeps 60 seconds and leaves a mark if it starts. The script refused it with exit 4 in under 30 seconds and the mark was never made. The pinned file installs twice into a folder with a backslash in its name.

### The README's install example names the file it runs

- What: the README's install section now says "After it installs, `~/.local/bin/relate --version` prints:", the command its example runs, not a bare `relate --version`.
- Why: a second Codex round on the install fix. A bare `relate` can find a different version earlier on PATH. The same round found one more gap it rated medium: a `relate` written into the folder in the instant between the last check and `install` can still be replaced. That needs Relate's own installer to run at the same moment as this one, so it's accepted, and the script isn't made more complex for it.
- Checked: `tests/test_install_relate.py` reads the README's version block from the new line, and passes.

## 2026-12-08

### The Android APK is a GitHub release

- What: the signed Android APK 1.5.0 is published as the GitHub release `android-1.5.0`, with its `.sha256` beside it, at the commit that last changed `android/` (d9a7aee8). The README's phone apps paragraph links it where it said "The Android APK is not published yet.", the feature table in `docs/mobile.md` heads its Android column with the link, and the claims row is now `phone-android-published`.
- Why: the APK was built, signed and checked on December 7 but never published, so a judge with an Android phone had no way to install it.
- Checked: the release lists `every-heir-1.5.0.apk` at 62,523,355 bytes. Downloaded back from the release, it hashes to 20a679c290d66c883b97b28657125b52d7b3b5805a2748cfe4e5085543536bb0, the archived build's hash, and `aapt2` reads it as `com.stephensookra.everyheir` 1.5.0 (versionCode 3), targetSdk 36. Installed from that downloaded file on a Pixel 10 (Android 17), it opens with "RELATE 1.5.1 / VERIFIED ON THIS PHONE", 8 owners and J. C. Reed 5/8. `tests/test_no_play_store_claims.py` now checks the release link in both places, and `tests/test_claims_ledger.py` passes with the renamed row.
### Florida and New York rule files, from the official statute text

- What: `rules/florida.json` (era `fl-2011`, from October 1, 2011) and `rules/new-york.json` (era `ny-1992`, from September 1, 1992), in the same schema as `rules/georgia.json`. Each era's quotes are word for word from the official text saved under `docs/states/sources/` (Fla. Stat. 732.102, 732.103, 732.104 and 732.401 from leg.state.fl.us, N.Y. EPTL 4-1.1 and 1-2.16 from nysenate.gov), with each file's SHA-256, URL and retrieval date in `docs/states/sources/manifest.json`. `docs/states/STATUTES.md` lists every quote. `src/everyheir/states/rules.py` loads each state's file by its jurisdiction, and the release path refuses an era until a person check covers its quotes.
- Why: families inherit land in more than one state, and land passes under the law of the state where it sits.
- Checked: all 10 Florida quotes and all 6 New York quotes were matched against the live official pages on December 8, 2026, not only against the saved copies. `tests/test_state_rules.py` checks each era's source hashes and dates, and fails on a planted change to a quote or a start date.

### Each state's land settles under its own rule

- What: `src/everyheir/states` settles a family whose land sits in more than one state. Each state gets its own graph with the family's people and only that state's tracts, a death settles once in each state where the person held land, and every share is written with its jurisdiction, rule and statute quote. The same `cypher/holdings.cypher` reads each state's owners. New refusal codes in `docs/refusals.md` (regenerated by `scripts/write_refusals_md.py`) stop a death the record can't settle in that state, such as a Florida homestead, a New York spouse with issue (the spouse's $50,000 depends on the estate's value) and a death before a state's first era. `vectors/states.json` holds 12 hand-worked examples, each named as a worked example, never as a real family.
- Why: a family with Georgia and Florida land can get different shares from the same death, and the page should say so instead of applying Georgia law to Florida land.
- Checked: `tests/test_situs.py` and `tests/test_state_safeguards.py` run all 12 examples. A tract with no state is Georgia, and every Georgia vector, export, court check and judged number stays the same: the full suite passed, and `scripts/data_unchanged.sh` passes.

### everyheir holdings prints each state's owners

- What: `everyheir holdings` reads a family whose holdings name a state, and prints each state's tracts, each death's rule and the statute line behind each share, with a refusal in one state beside owners in another. `--worked-example <id>` opens an example from `vectors/states.json` and `--family-file` reads a sourced family outside the court set. `everyheir what-if` stays Georgia only and says so for land outside Georgia. `docs/states/DESIGN.md` explains the model and what the web page and phones still need.
- Why: the worksheet has to show which state's law each share rests on.
- Checked: `tests/test_what_if.py` adds a check that what-if refuses Florida land, and the holdings and what-if command tests pass. The CLI's what-if and holdings commands both load families through `cli.load_family`, which the existing tests patch.

### Florida and New York rules are checked

- What: `rules/florida.json` (era `fl-2011`, 10 quotes) and `rules/new-york.json` (era `ny-1992`, 6 quotes) each hold a person check by Stephen Sookra dated December 8, 2026, recorded with `scripts/record_person_check.py` and bound to the quotes' text and the era's rule digest. The release path now settles Florida and New York land.
- Why: the release path uses a rule era only after a person check, and both eras' quotes matched the live official pages word for word.
- Checked: `tests/test_situs.py` now takes the check away from a copy of the rule book and confirms release refuses with `not_person_checked`, then confirms the real book no longer stops on it. The worked examples settle with `person_checked` true, and the state tests pass (27).

### Settle North Carolina's outright intestate land shares

- What: the Python worksheet uses the North Carolina land fractions and pools unused descendant shares by generation. It checks the 120-hour survival rule and stops when an election or adjustment may change the land share, or when the next heir class needs parent facts. The rule starts December 1, 2025, when the current elective-life-estate text took effect. Its person check is pending.
- Why: North Carolina separates land from personal property and counts surviving child lines to choose the spouse's land fraction.
- Checked: seven hand-worked examples cover one and two child lines, pooled shares, unresolved rights, the parent class, short survival and a death before the era. Ruff, format, mypy, Georgia rule coverage and the focused tests passed (109 tests).

### North Carolina's rule is checked

- What: `rules/north-carolina.json` (era `nc-2025`, 11 quotes) holds a person check by Stephen Sookra dated December 8, 2026, recorded with `scripts/record_person_check.py` and bound to the quotes' text and the era's rule digest. The release path now settles North Carolina land.
- Why: the release path uses a rule era only after a person check, and every quote matched the live official page word for word.
- Checked: all 11 quotes were matched against ncleg.gov on December 8, 2026 (G.S. 29-16 from its official PDF), and the state tests pass (36).

### Settle South Carolina's outright intestate land shares

- What: the Python worksheet adds one South Carolina era from May 8, 2025. It applies the spouse's statutory fraction and divides descendants' shares from the nearest degree with a surviving heir. Each deceased heir's share stays in that heir's branch. The era awaits a person check.
- Why: South Carolina's current exempt property provision can reach other estate assets. The worksheet requires evidence that the ordinary outright fractions apply, checks 120-hour survival, and stops at heir classes it does not cover.
- Checked: 15 hand-worked examples cover fractions, representation, missing estate or family facts, short survival and the era boundary. The CLI release gate refuses the unchecked era. Ruff, format, mypy, rule coverage, 125 focused tests and the data comparison passed.

### Settle Texas's outright intestate land shares

- What: `rules/texas.json` adds one era from September 1, 2019. The Python worksheet divides the recorded interest among confirmed descendants when no spouse survives. It starts at the nearest degree with a surviving descendant and keeps each deceased heir's share in that heir's branch. The person check is pending.
- Why: Separate and community land can pass differently when a spouse survives. A life estate, homestead right, allowance, advancement or other right can affect the land. The worksheet stops when the recorded facts do not establish ordinary outright shares or 120-hour survival.
- Checked: 20 quotes match 13 SHA-256 pinned official extracts. The 16 hand-worked examples cover shares and refusals. The CLI release gate blocks the unchecked era. Ruff, format, mypy, rule coverage, 142 focused tests and the data comparison passed.

### Settle Virginia's outright intestate land shares

- What: `rules/virginia.json` adds one era from July 1, 2020, the effective date in the official HB 623 history. The worksheet splits the land interest among a surviving spouse and qualifying descendants. It starts the descendant split at the nearest degree with a survivor and keeps each representative share in its own line. The person check is pending.
- Why: A qualifying nonshared descendant changes the spouse's share. The worksheet checks 120-hour survival and stops when the estate record leaves title, an allowance, an election, or another right unresolved.
- Checked: 18 verbatim quotes match 12 SHA-256 pinned extracts from Virginia's official code and bill history. The 22 hand-worked examples cover shares and refusals. The CLI tests verify the statute citations and the release gate.

### Settle Alabama's outright intestate land shares

- What: `rules/alabama.json` adds one era from January 1, 1983, the effective date in Ala. Code § 43-8-8(a). The worksheet settles confirmed outright shares for a spouse, descendants, or both. It divides each deceased heir's part within that heir's line. The person check is pending.
- Why: Alabama's spouse share can depend on surviving parents, shared descendants or estate value. The worksheet checks those facts and the five-day survival evidence. It stops when title or another estate right can change the ordinary shares.
- Checked: 16 verbatim quotes match 11 SHA-256 pinned extracts from the Alabama Legislature. The 21 hand-worked examples cover shares and refusals. The CLI test verifies the release gate. Ruff, format, mypy, rule coverage, 189 focused tests and the data comparison passed.

### South Carolina, Texas, Virginia and Alabama rules are checked

- What: `rules/south-carolina.json` (era `sc-2025`, 17 quotes), `rules/texas.json` (`tx-2019`, 20), `rules/virginia.json` (`va-2020`, 18) and `rules/alabama.json` (`al-1983`, 16) each hold a person check by Stephen Sookra dated December 9, 2026, recorded with `scripts/record_person_check.py` and bound to the quotes' text and the era's rule digest. The release path now settles land in all four states, under the same refusals as before.
- Why: the release path uses a rule era only after a person check, and every quote matched the live official page word for word.
- Checked: all 71 quotes were matched against the live official pages on December 9, 2026: scstatehouse.gov, tcss.legis.texas.gov (the Texas Legislative Council's copy behind statutes.capitol.texas.gov) and capitol.texas.gov, law.lis.virginia.gov, and alaleg.gov (each Alabama section read on the rendered page). The state CLI tests now check that release settles each worked example with the check recorded, and the gate test takes the check away from a copy of the rule book for every state (FL, NY, NC, SC, TX, VA, AL) and confirms release refuses with `not_person_checked`. State tests: 156 passed.

### Settle a Florida spouse's half share when the spouse's grandchild survives

- What: when the couple share a surviving child and the surviving spouse also has a living descendant outside the line of the person who died, Fla. Stat. § 732.102(4) gives the spouse one half. The Python and web engines refused that death with `fl_descendants_unconfirmed` whenever the spouse also had a deceased descendant outside that line, such as the living grandchild's parent. Both engines now settle it under § 732.102(4). With no such descendant confirmed alive, a spouse-only descendant whose status is unknown still stops the death, and so does any unconfirmed descendant of the person who died.
- Why: the ChatGPT Codex GitHub app flagged the loop in `src/everyheir/states/engine.py`. The quoted text of § 732.102(4) in `rules/florida.json` asks for "one or more descendants" of the spouse who are not descendants of the person who died. One confirmed survivor meets it, whatever the status of the others.
- Checked: the new worked example `fl-spouse-grandchild-through-deceased-child` in `vectors/states.json` gives the spouse 1/2 under § 732.102(4) and the shared child 1/2 under § 732.103(1). A new test in `tests/test_state_safeguards.py` settles that family and still refuses it without the grandchild. The web parity test matches Python on all 94 worked examples, with the statute line of each share where the example names one. Ruff, format, mypy and the state tests (124) passed, and so did the web lint, typecheck, unit tests (688), build and the state, Georgia line, worksheet, own-family and judge specs on Chromium at desktop and phone sizes.

### The state land offers the Menu on a phone

- What: `web/src/ui/StateLand.tsx` mounts the Menu while it is on screen, as the court land, the family form and the unknown-family page do. The worked example lists the court families; a typed family lists only itself. Both offer Back to court family, Court check and For judges, and a typed family also offers Change this family.
- Why: below 900 px the header links hide and the Menu stands in for them. The state land never mounted one, so on a phone the Georgia and Florida worked example (step 4 on the For judges page) and a typed family with land outside Georgia had no header way off the page. Found in judge's-eye stills of the live site on December 9, 2026.
- Focus: after a Menu action leaves the state land, the court land's heading takes focus. Choosing Reed v. Norman from the worked example's Menu left focus on nothing (Reed's land is the same view and already mounted, so the router does not move focus); a new test caught it, as a Codex review predicted.
- Checked: the new `web/tests/e2e/state-menu.e2e.ts` failed before the change (no Menu button) and passes on the Chromium, WebKit and Firefox phone projects (27 of 27 with three repeats each). `menu`, `judge`, `phone`, `state-form`, `state-worksheet-land` and `state-estate` e2e pass on Chromium desktop and phone (54 passed), with lint, typecheck and 768 unit tests. App bundle 293,202 of 300,000 bytes.

### The long-task check allows 2 s on CI and keeps 1 s on the laptop

- What: `web/tests/e2e/family-limits.e2e.ts` checks that no main-thread task blocks the page for 2 s or more when `CI` is set, and for 1 s or more otherwise, while a family at every limit opens.
- Why: on the test laptop the longest task is about 0.3 s, but GitHub's shared 4-vCPU runners took 1.1 to 1.3 s for the same family, so the 1 s check failed on CI about half the time (runs 48336341812 and 48349096053 on December 9, 2026) and left a red mark on main. No document claims the 1 s figure. Stephen chose this in chat: keep 1 s locally, 2 s on CI.
- Checked: the test passes locally on Chromium desktop and phone with the 1 s bound; the CI run on this change is the check of the 2 s bound.


## 2026-12-09

### The README and judge guide link the new film

- What: `README.md` and `docs/JUDGES.md` now read "Demo video (1:59): https://youtu.be/9SQATZLBsHo", and `tests/test_readme.py` pins the new line.
- Why: the film was re-cut (v4: the opening split screen, the eight-state map and the 3D graph walk) and published as a new YouTube video, since YouTube can't replace a file. The old video, h_fBL2ACivw, is now private, so its link would be dead for a judge. The Devpost project and the hackathon entry already point at the new video.
- Checked: the new video's oEmbed answers 200 and its public watch page lists a manual English caption track and a length of 119 s; the old video's oEmbed answers 403. The README tests pass.

### A ninth write-up image for the eight states, and the README names where each state's law lives

- What: `docs/devpost/I9.png` (2400 x 1600) shows the live Georgia and Florida worked example, a family made for the calculation, beside a map that lights the eight states the web page covers (US Census shapes, lit from the page's state list), and `tests/test_writeup_images.py` pins its bytes. The README now opens "Your family inherited land and nobody left a will." and says Georgia's rule eras are in `docs/law.md` and the other seven states' quoted statutes in `docs/states/STATUTES.md`, in the intro and the criteria table; `docs/JUDGES.md`'s criteria table says the same.
- Why: the web page settles land in eight states, but none of the write-up's eight images showed it, the README's first line still said Georgia, and both documents pointed every state's law at `docs/law.md`, which holds Georgia's rule book only. Found in a cross-model claims audit of the judge-facing text on December 9, 2026.
- Checked: the capture is a 2x full-page screenshot of https://every-heir.vercel.app/#/?example=ga-fl-shared-child taken on December 9, 2026; the board was built with the gallery's own drawing code, which fails any text under 7:1 contrast. The write-up image, README and judge guide tests pass.

### The README, judge guide and agent guide say exactly what each part does

- What: twelve sentences now match the code. README: on the page, each share passed at a death shows the rule for the state the land sits in; Python settles Georgia deaths on the command line and the page does the same in TypeScript when you enter or edit a family; "Relate and each state's rules" work out a share; the eligibility question's own words ("not born outside the marriage without proof") can lead a family to answer no for a child linked to the mother (same wording in `docs/family-format.md`); a Georgia death before July 1, 1985 that leaves a husband is refused because the engine's spouse rule for those dates covers widows only, while Georgia's 1982 husband rule is quoted but not applied; outside Georgia a death settles only when the record says the descendant list is complete; "Living status unknown" is the Georgia signature list's label. Judge guide: the worked example's shares are named (spouse and child half each in Georgia, the spouse all of Florida); the quick start shows the engine's share or its refusal beside each recorded figure; `verify.py` works the facts out from a fresh court replay, the committed stores and rules, and saved records; every client gets the shares from `cypher/holdings.cypher`; Edit family works the settled deaths out again, then tries the rest and stops at the first refusal. AGENTS.md: the store and the entry tools cover Georgia only (the whole product no longer does).
- Why: a cross-model claims audit on December 9, 2026 found these sentences broader than the code, most of them written before the web page covered eight states. A second Codex pass on this diff corrected four of the first rewrites (the 1982 husband rule, the quick start's refusals, verify.py's sources, Edit family's order).
- Checked: each change against its source: `rules/georgia.json` (every checked era before 1985-07-01 applies to widows only) and `rules/coverage.json` (`ga-1982-ocga-53-4-2/surviving-husband` is `not_applied`), `docs/states/DESIGN.md` (`descendants_complete` stops settlement outside Georgia), `web/src/ui/SignatureList.tsx` (the only use of "Living status unknown"), `scripts/make_facts.py` and `src/everyheir/court_check.py`, `docs/relate-notes.md` (all four clients read holdings.cypher and draw lines differently), `web/src/engine/replay.ts` (`settleAfterEdit`). The tests that pin the old wording follow the new wording.

### A stop card says plainly that the record decides neither answer, and what would

- What: the side-by-side section on a stopped death is titled "Both orders of death" when the record doesn't say who died first, and "Both answers" for a widow's unknown election. Under the title, one line says the record decides neither and names what would: for death order, a court or a paper that shows who outlived whom; for an election, a record of that election, if there is one. The line renders only on a stop with exactly one missing fact (today Payton for death order).
- Why: a family reading two columns of shares needs to know why there are two and what to go find. A Codex review of the first wording found it claimed more than the record shows (a death date alone may not settle order, and a widow may never have recorded a choice), so the line now says only what is known.
- Checked: a worker test on Payton compares both orders' shares with the Python vector and checks the holdings are identical before and after; the browser test checks the title and that the line is visible with the exact text. Lint, typecheck, 769 unit tests and the build exit 0 (app 293,521 of 300,000 bytes); the both-ways browser tests pass on Chromium, Firefox and WebKit.

### The secret scan passes a saved New York court page (#233)

- What: `.gitleaksignore` adds one hand-checked fingerprint, for line 131 of `sources/nyreporter/2022-01447-lcd-holding-v-powell-allen.htm` in `e2decd2`. That line is the court reporter page's own Cloudflare Web Analytics beacon tag (`data-cf-beacon`). It shipped in #233, beside the stop card wording above.
- Why: sources are saved byte for byte, so the page's public analytics tag came with it, and the full-history gitleaks step in CI read it as a generic API key on every branch once the New York court lane pushed the page. #236 was red on it until this line reached main.
- Checked: the flagged value is the analytics tag the page serves to every visitor, not a key. The comment above the fingerprint says what it is and the date it was checked.

### The line-of-descent player lights the PROFILE row that did each step (#236)

- What: tap an owner and open "How the graph worked this out". Under the drawing sits Relate's PROFILE of the holdings query for that tract and date, in the same columns `everyheir explain` prints. As the player moves, one row is lit: the row that reads HELD before the first hop, the Expand row that walks PASSED_TO at each transfer, and the Projection above the EagerAggregation at the sum. The lit row shows its own Rows and DB hits, a "> " marker and `aria-current="step"`, and the live line names it. `playbackPlan` in `web/src/ui/path-playback.ts` matches each role on the operator and the query's exact relationship pattern, and lights nothing unless each role names exactly one row. The plan comes from the read Under the hood already makes, so there is no new query and no engine change.
- Why: the player drew each hop but didn't show which part of Relate's own plan did it.
- Checked: `web/src/ui/path-playback.test.ts` checks J. C. Reed's roles, that the page's real plan gives one row per role with its counts, and that a plan of another shape lights nothing. `web/tests/e2e/path-playback.e2e.ts` checks the lit row before Play, on the first hop and at the sum, on Chromium, Firefox and WebKit. A Codex review found five problems, all fixed, and a planted break of the reopen check made it fail. The PR records lint, typecheck, 771 unit tests and the build at exit 0, with the app at 294,313 of 300,000 bytes.

### Claims rows for the eight states, both answers and Copy link (#235)

- What: `claims/claims.yml` grows from 157 to 183 rows: one per sentence of the README's "Land in more than one state", the eight-state line near the top, the two privacy sentences (the three ways a typed family leaves the tab, and Copy link), and the judges' guide's eight-state line and steps 4 and 5. The new `tests/test_state_claims.py` checks that every sentence of that section has a `states-` row, that the README's, the judges' guide's and the page's state lists equal the engine's eight states in order, that the worked-example command prints the shares and statute links the README names, that "98 lines in all" equals the quotes in the seven state rule files, and that each quote links its own source exactly. Two README sentences changed so each row matches what it points at: the privacy line names save a family file, print the worksheet and Copy link, and the states line says each quote is checked against a saved extract with a record of the live-page check beside its rule, in place of "I checked each line against the state's live official page". `docs/fact-sheet.md` was written again from the ledger.
- Why: a plan audit found no ledger rows for the newest README and judges' guide claims, and the old states sentence said more than the person-check records show.
- Checked: each link check runs on a planted wrong link and catches it. A new e2e test in `web/tests/e2e/own-family.e2e.ts` keeps a widow's dower answer through Change this family and clears it when the spouse in the marriage row changes. It failed with the widow check taken out of `OwnFamilyForm.tsx`. A Codex review of the first push found five problems, all fixed in the second.

### New York asks the estate question before a spouse takes the whole tract (#240)

- What: both engines, `src/everyheir/states/engine.py` and `web/src/engine/state-settle.ts`, let a New York spouse take only when the estate record answer says nothing changes the usual land shares (`special_rights_resolved` is true). With that Yes, the spouse takes 1/1 when no descendant survives, and a spouse with surviving descendants still refuses with `ny_estate_value_required`. A No or no answer refuses with `state_special_rights_unresolved`, "New York spousal disqualification (EPTL 5-1.2)". The form asks the question for New York land, with a line under it naming N.Y. EPTL § 5-1.2. The statute text is saved in `docs/states/sources/ny/ept-5-1.2.txt` with its SHA-256 in the manifest. Changing a marriage's partner, spouse or the spouse's sex, removing the marriage, or removing a married heir clears that answer and both Alabama answers for everyone in the marriage. `vectors/states.json` now has six New York spouse cases, two changed and four new. `rules/new-york.json` is unchanged, so its person check stands.
- Why: the second finding of a whole-repo review of main at `0562a068`. Under EPTL § 5-1.2 a spouse with a final separation judgment against them is disqualified, and both engines gave that spouse the whole tract with no way to record it.
- Checked: the new vectors failed on the old code in Python's `test_situs` and the web's `state-parity`, and pass now. A new e2e test in `web/tests/e2e/state-worksheet-land.e2e.ts` failed on main, where the question wasn't asked, and passes. Codex reviewed it three times. Round 2's fix read a No as a disqualification and could give the children the whole tract, and round 3 made a No refuse again. The PR records pytest (2,638 passed), `verify.py` PASS, check-opinions (9 of 9, held-out 3 matched, 0 wrong, 4 refused), 778 web unit tests and the state e2e specs on three browsers, each at exit 0.

### The GEDCOM import reads real family tree files, with a Reed sample (#238)

- What: "Try a sample GEDCOM file" opens Reed v. Norman as a GEDCOM file in the same review as an imported one. The sample, `web/src/gedcom/sample/reed-v-norman.ged`, is written by `web/scripts/reed-gedcom.py` from `data/export/reed-v-norman.json`. ABT, CAL and EST dates and one-sided dates (AFT, BEF, FROM, TO) no longer stop the file: the open side counts as every day it could be, and a death with no usable date comes through blank and is marked when shares are worked out. Lines no share turns on (church rites, jobs, homes, census rows, IDs, contact details) are left out and named in the notes, while a will, probate, adoption, divorce, annulment, any line the reader doesn't know and a few other records still stop it. The review opens with counts and a list of what the file didn't say. The reader, its review and the sample load as one chunk on the first import, and the service worker precaches that chunk, so a first import works offline.
- Why: the import stopped on the approximate dates and extra records real exports carry, and there was no file to try it with.
- Checked: `tests/test_web_reed_gedcom.py` checks the committed sample is what the script writes today. The PR records the `gedcom`, `offline` and `family-limits` e2e specs on every browser project (98 passed), 818 web unit tests and the build (app 297,128 of 300,000 bytes), each at exit 0. Codex reviewed the parser three times and the whole PR twice, and each fix has a test that failed first.

### The privacy page, the seal log, the phone record and the README's first lines catch up

- What: `docs/privacy.md`'s web row names every way a typed family leaves the tab, save a family file, print the worksheet and Copy link, as the README and the page's own notice do, and its intro no longer says Georgia only. `docs/CHANGES-AFTER-SEAL.md` says the engine digest reads only the `.cypher` files directly in `cypher/`, not the folders under it. `docs/phone-test.md` records the iPhone app's cold launch offline on December 9 (build 1.6 (15), a development build from `lane/fp-ios`, Airplane Mode on and Wi-Fi off), and keeps the page's own cold launch on the iPhone as not verified. The README's pitch paragraph ends with what Relate holds and the sealed Georgia court result, with three claims rows behind it.
- Why: relatedb.ai/projects sorts projects by the first 2,000 characters of each README, and ours didn't name Relate or the court check there. The other three said less or more than the code and the records show. The docstring in `src/everyheir/court_check.py` keeps "every Cypher file" for now, since that file is inside the engine digest and changing it would change every export and test vector that records the digest.
- Checked: a new test in `tests/test_readme.py` builds the court sentence from `facts/FACTS.json` and checks the person, Relate, the court check and the eight states all sit in the first 2,000 characters. It failed with 3 changed to 4 in the README. `engine_sha256` globs `cypher/*.cypher`, as `tests/test_changes_after_seal.py` does. The phone record comes from the test log line of 22:55 EST on December 9.

### The phone lines name Android 1.6.0 and App Store 1.5

- What: the README's Phone apps paragraph links the Android 1.6.0 release (`android-1.6.0`) and says version 1.5 is on the App Store, released December 9, 2026. The README's top line and `docs/LEGAL_DESIGN.md` say the Android app 1.6.0 covers the same eight states as the page, and that on the iPhone, 1.5 on the App Store covers Georgia while 1.6, the eight-state version, is in App Store review. `docs/mobile.md` heads its feature table with App Store 1.5 and APK 1.6.0, and records the 1.5 release and the 1.6 (15) submission. Two claims rows are new and two follow the new lines.
- Why: Android 1.6.0 was released on December 10, 2026, and the iPhone's 1.5 went live on December 9, so the old lines named 1.4 and the 1.5.0 APK.
- Checked: `gh release view android-1.6.0` lists `every-heir-1.6.0.apk` at 62,641,036 bytes and its `.sha256`, and the downloaded APK hashes to 8a479b2603f08901b5ebcb0343c658c124e7cd0ed3a857585ae5f1f0627ec392, as the release notes say (versionCode 4). Apple's public lookup by bundle id read version 1.5 with `currentVersionReleaseDate` 2026-12-09T14:57:52Z. The lookup by app id still served 1.4 from a cache that hour. The 1.6 (15) submission at 1:14 AM ET and its `WAITING_FOR_REVIEW` state are from the release log. The tests that pinned 1.4, build 13 and `android-1.5.0` now pin the new record.

### The iPhone app covers the same eight states (#237)

- What: `ios/EveryHeirCore/Sources/EveryHeirCore/StateSettle.swift` ports the page's `settleState` line for line, with the same checks, splits, refusal codes and quote ids in exact fractions. `StateRules.swift` reads `web/src/engine/state-checks.json`, which the app bundles byte for byte, so no statute text is typed again. `StateWorksheet.swift` gives each state's tracts their own Relate store and settles each death in its own write transaction. A "Land in another state" button opens a State picker, the Georgia and Florida worked example, and the family form with the state questions the page asks, New York's EPTL 5-1.2 question from #240 included. The About sheet says the court families follow Georgia law and only Georgia is checked against court cases. The build is 1.6 (15).
- Why: the page covered eight states and the iPhone covered Georgia only.
- Checked: `StateParityTests` matches all 98 vectors in `vectors/states.json` (owners, shares, refusal codes and quote ids), and a renamed Texas code made exactly one vector fail. `StateLandUITests` runs the worked example and a New York family, and passed on Stephen's iPhone 17 Pro at 1.6 (15). The PR records the full iOS suite (175 unit and 21 UI tests, 1 skipped) and `check_listing.py --final` at exit 0. Codex reviewed it twice, and each fix has a test that failed first.

### The GEDCOM import stops on a marriage after every day an open death could be (#244)

- What: in `web/src/gedcom/parse.ts`, a death with an open first day and a known last one, such as `DEAT DATE BEF 1 JAN 2000`, now checks the marriage date against that last possible day. A marriage that must begin after every day the death could be stops the import with "The family form cannot show when this marriage was in effect."
- Why: a review of #238 found that such a death skipped the marriage check, so `MARR DATE 1 JAN 2001` imported cleanly, and the form keeps no marriage dates, so a later 1999 death could have let that spouse inherit as a widow.
- Checked: the two BEF cases failed on main's code and pass now, and the cases that should import still do. The PR records 828 web unit tests, the build (app 297,418 of 300,000 bytes) and the GEDCOM e2e spec at exit 0.

### The Android app covers the same eight states (#242)

- What: `android/core` ports the page's `state-settle.ts` and `state-worksheet.ts` to Kotlin, with an in-memory family graph that answers the same reads the page's statements answer, the same 30-step bounds and Relate's 64-bit owner sums, so an overflow refuses as `share_arithmetic_out_of_range`. The app bundles the same rule files the page's worker reads and checks `rules-only.json` against `data/MANIFEST.sha256`. "Land in other states" on the land screen lists the eight states and opens the Georgia and Florida worked example and "Your family's land in a state". New York's EPTL 5-1.2 rule from #240 is ported too. The version is 1.6.0 (versionCode 4), released as `android-1.6.0`.
- Why: the Android app covered Georgia land only.
- Checked: `StateParityTest` matches every vector in `vectors/states.json`, and a planted change to the North Carolina spouse share made it fail. `StateLandTest` passed 7 of 7 on a Pixel 10 and `OwnFamilyScreenTest` 8 of 8. The relate-android AAR was rebuilt from source and came out byte for byte the pinned one (SHA-256 `a045cdc3...`). Codex reviewed it three times, each fix test-first.

### A map of the eight covered states on the worked example (#241)

- What: the Georgia and Florida worked example ends with a US map. The eight covered states are filled in, Georgia marked as the state checked against court cases and the other seven as statute-checked. Clicking a covered state opens Start your own family with that state picked (`#/?start=own&state=FL`), and a list of the eight states under the map does the same for the keyboard and screen readers. `web/scripts/generate-us-map.py` writes `web/public/us-states.json` (27,337 bytes) from us-atlas 3.0.1, the Census Bureau's 2017 state boundaries, pinned by SHA-256, and `docs/licenses.md` carries its ISC notice. The map's script, styles and shapes load on demand and are never precached. If the map can't load, the list and the page still work.
- Why: the page covered eight states but showed them only as a list of names.
- Checked: the PR records lint, typecheck, 779 web unit tests, the build (app 295,199 of 300,000 bytes at that time) and the state map, menu, worksheet, judge, form, network, console, CSP and offline browser specs on all six projects (259 passed), each at exit 0. `generate-us-map.py --check` needs the network, so CI doesn't run it.

### A sealed court check for New York land (#243)

- What: four New York Appellate Division opinions, each pinned by SHA-256 in `sources/manifest.json`, with one family file each in `state-courts/families/`. `src/everyheir/states/court.py` and `scripts/state_courts.py` seal the predictions, compare them with the courts' figures and replay them. The seal went in at `c5217702` and the answer file at `eede819b`. The opinions, with their figures, went in before the seal. `state-courts/comparison.json` holds the result: 9 figure rows, all matched, 0 wrong, 0 refused. One is a court's own figure, 6 are narrative and 2 are claims, and 5 of the 9 come from one 2016 sentence about each child's 20% of the estate's net value.
- Why: the page settles New York land, and Georgia was the only state with any court check.
- Checked: `tests/test_state_courts.py` recomputes `comparison.json` from the seal, checks in git that the seal came before the answers and never changed, checks that each owner a figure names holds a share alone, and replays every family on today's engine. The PR records the CI `checks` commands at exit 0 apart from timing tests under load. Codex reviewed the encoding against the opinions, and its four loose-check findings were fixed. No Florida opinion that qualifies was found.

### The README says what the New York court check shows

- What: "Only Georgia is checked against court cases." becomes "Georgia has the full sealed court check, and New York has a smaller one.", followed by a paragraph with the New York result and every caveat: 9 figure rows from 4 opinions matched, 5 of them from one 2016 sentence about each child's 20% of the estate's net value rather than a share of the land, 1 a court's own figure and arguable because the court affirmed on other grounds, 6 narrative rows and 2 claims, three cases (7 of the 9 rows) whose evidence for a complete heir list comes from the figure's own sentence, one session that read each whole opinion, figures included, so the seal shows commit order and not blind encoding, and no qualifying Florida opinion found. The web page's New York card reads "Statute-checked. A smaller court check of four New York opinions is in the repo." and the six other states keep "Statute-checked. No court cases yet." The README says the phone apps don't show the New York check, and `state-courts/README.md` now records the Florida search. `docs/LEGAL_DESIGN.md` says the same.
- Why: #243 made the Georgia-only line untrue, and the New York result needs its caveats beside it, since only one of its nine figures is a court's own.
- Checked: new tests in `tests/test_state_claims.py` read every number from `state-courts/comparison.json`, check the five rows that share one sentence and the tract it is compared with, find in the opinions which matches share a sentence with the evidence for a complete heir list and that the 2018 opinion affirms on another ground, and read the seal and reveal commits from git. Planting a wrong count and a wrong commit made them fail, and so did the first wording planted back after a Codex claims audit corrected it. The New York e2e check failed with the old label put back. App bundle 298,172 of 300,000 bytes.

### Three stale Georgia-only lines in the docs

- What: `docs/porting.md` opens with what the repo covers now: the web page, the command line and the Android app 1.6.0 cover eight states, the court families and the full sealed court check are Georgia's, and a smaller sealed check covers four New York opinions. Its porting steps are unchanged. `docs/mobile.md` describes the iPhone About sheet as the 1.6 (15) text says it, and the fact sheet's intro drops "Georgia only".
- Why: each said the product covered Georgia only, which stopped being true when seven more states went in. The lines left as they are say Georgia only about something that still is: the committed store and the MCP entry tools (AGENTS.md), Georgia's rule book (docs/law.md), the Georgia court-case skill, and the CLI and MCP output that docs/commands.md, docs/try-it.md and docs/LEGAL_DESIGN.md quote.
- Checked: `tests/test_readme_porting.py` still finds every file, function, quote id and script the porting steps name. `write_fact_sheet.py --check` passes on the regenerated sheet.

### A claims audit tightens the New York lines, the map, the judge guide and the fact sheet

- What: the README's New York paragraph says the family files were encoded by a session that read each whole opinion, figures included, so the seal shows the order of the commits and not blind encoding. It says 9 figure rows from 4 opinions matched, that 5 of them come from one 2016 sentence about each child's 20% of the estate's net value compared with 1/5 of the land, and that in three cases (7 of the 9 rows) the evidence for a complete heir list comes from the figure's own sentence. Its phone line now says the phone apps don't show the New York check. The state map's groups read "Full court check" and "Statute-checked (New York also has a smaller court check)". `docs/JUDGES.md` says the quick start replays the Georgia court cases and names the New York command, and `docs/porting.md` says the court families in `families/` are Georgia's. The fact sheet's two App Store rows each name their version and build: the last recorded approval (1.3, build 12, December 5) and the last read-back (1.6, build 15, December 10).
- Why: a Codex claims audit of this branch found six places where the text said more than the record, and each was checked against the source before it changed. The old phone line made a timing claim the commit times don't support.
- Checked: the tests in `tests/test_state_claims.py` pin each New York sentence to `state-courts/comparison.json`, the family files and the opinions, and failed with the old wording planted back. The map unit and e2e tests read the new headings, and the state map and state land e2e specs pass on Chromium, Firefox and WebKit. `write_fact_sheet.py --check` passes, and its tests check that a later line for an older version doesn't replace the newest read-back. `uv run python scripts/state_courts.py compare` exits 0. App bundle 298,173 of 300,000 bytes.

### The New York check's own README says what the seal shows

- What: `state-courts/README.md` no longer says the family files hold facts only or that the figures entered the repo after the seal. It says the family files have no figure fields but two of them offer a figure's own quote as evidence of a complete heir list, and a third quotes from the figure's sentence. It also says the opinions and family files went in before the seal, the answer file with the court's figures went in after it, and so the seal shows the order of the commits, not blind encoding. The test file's docstring says the same. The README's "6 statements the opinions recount" is now "6 rows the opinions recount", and `docs/mobile.md` gives the 1.6 read-back time as 01:14 EST.
- Why: a second review of the claims-audit fixes found these lines still said more than the record. The read-back time was the log's write time, two minutes after the survey ran.
- Checked: the `descendants_complete` quotes in `hogan-v-kelly.json` and `matter-of-woodson.json` equal their figure quotes, and the one in `39e67th-v-bivins.json` is inside its figure's sentence. The release survey log was written at 01:14:29 EST and reads version 1.6, `WAITING_FOR_REVIEW`, release `MANUAL`, build 15. The fact sheet's read-back row is unchanged ("1.6, build 15, December 10, 2026"), and `--check` passes.

### Estate answers are asked again when the facts behind them change (#234)

- What: the own-family form keeps one key over every fact an estate answer rests on: each recorded death and day known alive, every marriage, and every child link with its eligibility answer. When the key changes, every person's usual-shares answer and both Alabama answers are cleared and asked again. Blank rows, names and row order change nothing, and reopening a family file seeds the key from that file, so the next fact change still clears the answers. Florida homestead answers stay, as a marriage or another person's dates don't change them.
- Why: the third finding of a whole-repo review of main at `0562a068`. A North Carolina holder's confirmed Yes stayed after a surviving spouse was added, and the engine then gave the spouse and the child 1/2 each instead of refusing with `state_special_rights_unresolved`.
- Checked: three e2e tests in `web/tests/e2e/state-estate.e2e.ts` (a spouse added after the answer, an empty heir or marriage row added and removed, the same family file reopened) each failed on the code before its fix and pass now, with unit tests for the key in `state-family-fields.test.ts`. Codex reviewed it three times. The PR records web lint, typecheck, 775 unit tests and the build at exit 0, and the state and family e2e specs on three browsers.

### A recorded death an edit makes an heir is settled, in date order (#239)

- What: after an edit or a what-if, the deaths left unsettled are walked in date order, and a recorded death the family file never listed is tried once the edit gives that person a share, under the same rules as a listed death. Python's `edit_settle.py` and the page's `replay.ts` change together. A death the file leaves out although the person held a share in the record stays out: the set of who held a share in the record is taken once, before any edit (`Replay.inRecord` on the page). `engine.py` is not touched, so the engine digest and every export stay as they were.
- Why: the first finding of the whole-repo review. Moving Rachel Norman Reed's death to 1900 left 1/8 in her daughter Elizabeth's unsettled estate, though each of Elizabeth's five children should hold 1/40.
- Checked: `tests/test_edit_settle.py` gains four tests (the Reed case, the left-out holder death, the record deciding left-out deaths whatever edits came before, and a second edit keeping an earlier refusal), and `vectors/edit-settle.json` holds the Reed case and two multi-edit sequences the page replays step by step. Each new test failed before its fix. The e2e tests that pinned the old behavior were updated, and the edit-settle e2e test now waits for both of the stop panel's answers before pressing Edit family. The PR records check-opinions (9 of 9, held-out 3 matched, 0 wrong, 4 refused), split_check 1000 of 1000 and verify PASS, unchanged.

### Copy link keeps a press made the moment it appears (#246)

- What: `web/src/ui/CopyFamilyLink.tsx` runs its reset (cancel a copy on its way, clear the line about an earlier copy) in a `useLayoutEffect`, so it finishes before the browser can hand the new panel a press. Edits and new dates still cancel a copy on its way.
- Why: the reset ran after paint, so a press between the panel appearing and the reset started a copy the reset then cancelled, and no link was written. This was the family-link e2e flake on the phone projects, and a quick user could hit it too.
- Checked: the new e2e test `Copy link pressed the moment it appears after an edit copies the link` presses as soon as the button is in the page. It failed 12 of 12 on the old code across four projects and passes 12 of 12. The two flaky family-link tests passed 60 of 60 each on the phone projects. The app grew 1 byte.

## 2026-12-10

### A GEDCOM import keeps the map's state, the review warns about undated deaths with a marriage, and the holdings line says what Android does

- What: three findings of a whole-repo review of main at `588f856c`, and three more from a review of this change.
  - `web/src/ui/OwnFamilyForm.tsx`: a GEDCOM file names no state, so the family it adds keeps the state the land was in before the import. Before, it reset to Georgia, so a family started from the map's New York link was worked out under Georgia law. The built-in sample is Reed v. Norman, a Georgia case, so it always opens as Georgia. A saved family file or a link with no state land still opens as Georgia too.
  - `web/src/gedcom/parse.ts`: the review's list of what the file did not say has one more line for each person whose death the form asks for and who has a marriage in the file: "The import keeps no marriage or birth dates. The death you enter for (name) must come after each of their marriages and after each spouse was born. If it doesn't, take that marriage out of the form." Files import as before. A first try refused the whole file instead, which missed a `BEF` marriage with a spouse born after the death entered and refused families for marriages off the land's path, so it was taken out.
  - `docs/JUDGES.md`, `README.md` and `docs/relate-notes.md`: every client gets a court family's owners from `holdings.cypher`. For land in other states the page and the iPhone run it on each state's own store, but the Android app's Land in other states screen works its owners out in Kotlin (`FamilyGraph.holdings`). The old line said every client gets who owns what from `holdings.cypher`. Two claims rows pin the new JUDGES sentences. No phone code changed.
- Why: with New York chosen on the map, an imported holder who died in 2020 with a spouse and a child was settled under Georgia law. With the state kept, the sample would then have been settled under New York law and refused with `state_era_unavailable`. A GEDCOM holder with `DEAT Y` and a marriage dated January 1, 2021, given a 2020 death in the form, left the spouse and the child 1/2 each, where the child takes it all. The import keeps no marriage or birth dates, so only the person entering the death can check it.
- Checked: each was reproduced before its fix. The e2e test `an imported GEDCOM keeps the state chosen on the map, and a Georgia family file opens as Georgia` failed with GA where NY was expected. `the sample GEDCOM opens as Georgia after the map chose New York, and settles to the court shares` failed with NY where GA was expected, and now checks the eight court owners. A page probe of the 2021 marriage showed Test Spouse 1/2 and Test Child 1/2. Five parse tests (a 2021 marriage, a `BEF 1 JAN 2023` marriage with a spouse born in 2021, a death line with no date, an approximate death, an undated marriage) failed until the review gave the line, and each file still imports. Dated deaths, an unmarried open death and the sample give no such line. The GEDCOM e2e spec passes on four browsers. `tests/test_readme_surfaces.py` failed on the old README sentence. It now also checks each client's code for the new one (the page's `readHoldings`, the iPhone's `StoreHoldings.owners`, Android's `db.holdings` on a `FamilyGraph`). App bundle 298,603 of 300,000 bytes (main 298,480).

### The docs say both phone apps cover the eight states, now that iPhone 1.6 is on the App Store

- What: Apple approved build 15 and version 1.6 was released on December 10, 2026 at about 4:26 PM ET, on Stephen's go.
  - `README.md` line 13 now says the web page, the command line and both phone apps (iPhone 1.6 and Android 1.6.0) cover land in eight states. The Phone apps paragraph says version 1.6 is on the App Store, released December 10, 2026.
  - `docs/LEGAL_DESIGN.md` line 3 and `docs/porting.md` line 7 name both phone apps. Only the MCP server still covers Georgia alone.
  - `docs/mobile.md` adds a sentence that both phone apps cover land in the eight states the page covers, heads the iPhone column "App Store 1.6", adds build 15 to the upload table (source `eab869b4`, archive UUID `B3AFDA7C`, IPA SHA-256 `5bd9ff0e...`, `processingState` VALID), and records the approval, the release and a read-only survey at 16:28 EST that read version 1.6 as `READY_FOR_DISTRIBUTION`.
  - `claims/claims.yml`: `phone-ios-on-store` now names 1.6. The in-review row is now `phone-ios-eight-states`, a WIRED row whose test is the iPhone state parity test. Two rows back the new `docs/mobile.md` sentence, one per phone.
  - `scripts/write_fact_sheet.py`: `public_app_store_release()` reads the newest "Version X (build N) was released on DATE" line. Apple's public lookup still answered 1.5 that hour, so the lookup is now a check: when it names the released version, its date must agree.
- Why: the README and LEGAL_DESIGN said 1.6 was in review, which stopped being true at the release.
- Checked: the IPA hash was recomputed from the exported file and matches. The upload log and the processing poll give the UUID and VALID. A README with the old 1.5 line fails `test_readme_says_where_the_android_apk_stands`. A planted lookup that dates 1.6 two days late fails with "Apple's lookup dates 1.6". The fact sheet, the claims ledger and the full Python suite pass.

### The notes say all ten Relate issues are fixed upstream

- What: relatedb/relate closed #1329 as completed on 2026-12-10 at 20:57 UTC, after PR #1726 merged on main at 20:56 UTC. That PR fixed the `serve` help text and the API specs. It came after v1.6.0, so no release holds it yet.
  - `docs/relate-issues.json`, rewritten by `scripts/relate_issues.py --write`, now reads #1329 as closed and completed, read on 2026-12-10.
  - `docs/relate-notes.md`: the #1329 row reads "Merged upstream in PR #1726, 2026-12-10", and the summary says all ten are merged upstream, nine shipped in 1.6.0, and the tenth is on main.
  - `README.md` line 158 says all ten are fixed upstream: nine in 1.6.0 and the tenth on main on 2026-12-10.
  - `scripts/relate_issues.py` asks for "All ten are merged upstream." once every issue is merged, in place of "Ten of the ten".
  - `tests/test_relate_issues.py`: the two tests that flipped the first open issue had none left to flip. One now plants an "Open" row for #1329 and the old count sentence, one reopens a merged issue on GitHub's side, and one marks an issue as not planned.
- Why: the notes still said #1329 was open and nine of ten were merged, which stopped being true on December 10.
- Checked: `gh issue view 1329` and `gh pr view 1726` give the states and times above. GitHub's compare API puts PR #1726's merge commit 232 commits ahead of v1.6.0, behind by 0. `scripts/relate_issues.py --live` passes against GitHub. The planted "Open" row and the old count sentence each fail the check.
