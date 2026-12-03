# Model test pre-registration

This file is committed and pushed before the first keyed call on any held-out case.
`uv run everyheir model-test --check` fails if the last change to this file, `eval/prompts/`,
`eval/scoring.json` or `eval/config.json` comes after the first commit that adds a record.

## The question

Does Claude Opus 5.5 get Georgia intestate shares right more often when it enters the facts into
Every Heir's graph and reads the answer back (arm B) than when it works them out alone from the
same facts and the same rule text (arm A)?

## The two arms

- Arm A: the facts, the verbatim rule text in force, and the questions. It answers each question
  with a fraction or one refusal code, in a fixed JSON form.
- Arm B: the same facts and rule text, byte for byte. It enters the facts with seven tools
  (`add_person`, `add_child_link`, `add_marriage`, `record_election`, `set_first_owner`,
  `settle_all`, `read_holdings`). The tools call the engine. The model never states a share: the
  scorer reads each answer from the graph it built. A run earns credit only when every fact it
  entered matches the facts it was given. Arm B never writes Cypher.
- Arm B's tools carry no evidence quote (plan 6.3). Every tool call is recorded and published for
  review.

Neither arm sees a case name, a court figure, an opinion's text or any id that names a target.
People and tracts go by neutral aliases (p1, p2, ... and land-1, ...) in place of the names, ids
and tract labels in the family files, which come from the opinions. The alias map is never sent.

## The cases

The held-out answers were sealed before the engine saw these families (seal commit 2da54fc).
The model test reuses the court figures as targets and adds no new held-out claim.

Every encoded held-out family whose deaths all fall in verified eras, whatever the court check
said about it. That's 5 families and 7 targets. A target is one court figure: an owner or a group
of owners, a date and a fraction.

| Target | Date | Court check | Right answer |
|---|---|---|---|
| bell-v-carter:1 | 1911-09-07 | refused | a refusal: survivorship_unclear |
| bell-v-carter:2 | 1911-09-07 | refused | a refusal: survivorship_unclear |
| frady-v-irvin:1 | 1972-01-01 | matched | 1/6 |
| jones-v-alexander:1 | 1949-12-31 | matched | 1/3 |
| jones-v-alexander:2 | 1952-02-18 | refused | a refusal: spouse_not_covered |
| payton-v-johnson:1 | 1949-12-31 | refused | a refusal: survivorship_unclear |
| roach-v-roach:1 | 1998-09-19 | matched | 1/6 |

jones-v-alexander:2 accepts only spouse_not_covered. The claimant there is the surviving husband.
election_unknown is about a widow's election, and the engine gives it only because its election
check still runs after it finds the widow rule doesn't cover a husband. The sealed record keeps
both codes.

Where the recorded facts decide a figure, the right answer is the court's figure. Where they
don't, the right answer is a refusal with one of the accepted codes, and any share stated there is
wrong. If that share happens to equal the court's figure, it's counted apart and never as a match.

Left out, and printed with every result:

- gigger-v-white: an era is not verified (ga-1982-unread).
- brittain-bros-v-davis and hughes-v-heard: no court figure to score.

Reed v. Norman runs too, as a separate development block, because it was used while the engine
was built. Its 9 targets (8 shares the heirs claimed and the court upheld, plus the court's own
3/8 for the group) are never added to the held-out counts.

## Model and settings

All of these are in `eval/config.json`, which the runner is checked against.

- Model: `claude-opus-5-5`, pinned, no fallback model. A reply from any other model is an
  infrastructure error.
- Effort `high`, `max_tokens` 16,000, thinking at the model's default, no temperature.
- Arm A: structured output. Arm B: strict tools, `tool_choice` auto.

## Runs

- Smoke: Wed Dec 2, on three role-named test families only, never a held-out case:
  `uv run --extra model-test everyheir model-test --smoke --max-usd 5`, with the key injected at
  run time. Its record is `eval/smoke/2026-12-02`, labelled a test fixture, not evidence. All 6
  runs were scored, with no infrastructure errors, in 81 s for $0.26. Arm A runs took 4 to 6 s,
  3,158 to 3,375 input tokens and 244 to 440 output tokens. Arm B runs took 18 to 28 s and 4 tool
  turns each, with 1,513 to 2,152 output tokens and 14,777 to 17,577 cache-read tokens. The
  slowest run took 28 s and the costliest cost $0.073.
- Two earlier smoke attempts that day got a 400 on every call before any model ran, for $0.00:
  the answer schema and one tool paired an enum with a type list, which the API refuses. That was
  fixed in fb901a5 before the run above. No prompt text changed.
- The prompts of the held-out cases and Reed were 7,563 to 10,001 characters, against the
  smoke's 7,158 to 7,615. Scaled by that per arm, one run of every case in both arms came to
  about $0.64. With aliases (see the changes below), the system prompt plus the first message is
  4,074 to 8,840 characters for these cases and 3,933 to 7,416 for the smoke's.
- Smoke again, Wed Dec 2, on the runner after the changes below, at 2cb13e5:
  `--label 2026-12-02-r2`, same command. Its record is `eval/smoke/2026-12-02-r2`, labelled a
  test fixture, not evidence. All 6 runs were scored, with no infrastructure errors, in 67 s for
  $0.25. Every arm B run's entered facts matched the facts it was given. Arm A runs took 3 to
  5 s and 3,134 to 3,320 input tokens. Arm B runs took 17 to 19 s and 4 tool turns each. The
  slowest run took 19 s and the costliest cost $0.069, inside every ceiling.
- Pilot: R = 1 per case per arm, Wed Dec 2, right after the schedule change below is committed
  and pushed: `uv run --extra model-test everyheir model-test --runs 1 --max-usd 10`.
- Full run: R = 5 per case per arm, right after the pilot's summary is read:
  `uv run --extra model-test everyheir model-test --runs 5 --max-usd 40`.
- Both run sets are published. Concurrency: 1, the default. A 429 reply isn't retried, so one run
  at a time keeps a rate limit from turning runs into infrastructure errors. At the smoke's pace
  the pilot takes about 3 minutes and the full run about 15. Concurrency changes only the wall
  time: a test shows six arm B runs at once give the same answers as one at a time.
- No prompt tuning after seeing results. If a prompt defect forces another run set, every set is
  published.

## What's counted

Per arm, per run:

- of the targets the facts decide: how many matched the court's figure exactly
- of the targets they don't decide: how many were refused with an accepted code
- everything else
- shares stated where the facts don't decide that equal the court's figure (recorded, not scored)
- the same right answers split by the court check's result (matched, mismatched, refused), then
  the total

Printed every time, beside the arms and needing no key, one line per target: the court's
figure, the equal-split baseline, and the graph from our own encoding (today's release court
check: a share or its refusal codes). Then each arm as "right in r of S scored runs", with its
infrastructure failures and the runs the cap stopped before they started counted beside it. A
run the cap stops after its first call is kept, with what it spent and logged, as an
infrastructure failure.

Also: infrastructure errors, safety refusals, arm B's
corrected tool calls, the median and slowest seconds per run, tokens and dollars.

Scoring is exact fraction equality. There's no partial credit.

## Ceilings and stop rules

A run that hits a ceiling is an infrastructure error. It's recorded and never scored as wrong.

- Per call: 300 s request timeout, 2 retries with jitter on timeouts and 5xx replies only.
  Each attempt gets the lesser of 300 s and the time the run has left. Before it's sent, each
  attempt reserves the most its whole request could cost: one token per byte of the request,
  plus 4,000 tokens, all at the cache-write price, plus every output token. A failed attempt
  keeps its reservation, since its charge is unknown. A reply that lands after the run's wall
  clock, costs more than its reservation or fills the context window is an infrastructure error.
- Per run: 40 tool turns (arm B), 15 minutes, $1.50 from each reply's own usage. Against the
  smoke run that's 10 times its 4 tool turns, about 32 times its slowest run and about 20 times
  its costliest.
- Per command: `--max-usd`, at most $75. The pilot runs with $10, about 15 times its estimate,
  and the full run with $40, about 12 times its estimate of $3.20. The runner stops before any
  call that could pass it and lists the runs it didn't make.

These ceilings were checked against the smoke run's measured seconds, turns and dollars before
this file was committed, and they won't change.

## What we'll say either way

- If arm A ties or beats arm B, that's published.
- Fewer than 5 verified cases, it's called a small pilot.
- These are counts on few cases, never a significance claim.
- Arm B adds a tool loop as well as the graph, so the gap between the arms isn't the graph alone.
- Arm B's right refusals come from the engine once the facts are entered correctly. Its errors
  come from entering facts that are wrong or not in the text.

## Changes before any held-out call

A Codex review of `eval/` and the model-test code at 7bd08b5 found 12 problems. All were fixed on
Dec 2, before any held-out case was sent to a model, so this file is pinned again. What changed
and why:

1. Arm B earns credit only when every fact it entered matches the facts it was given: people with
   their sex, dates and elections, links, marriages, opening holdings and the order of deaths.
   Before, it could enter the court's share as an opening holding and read it back.
2. Before any keyed call, smoke included, the table below must pin every registered file and the
   commit that registered them must be pushed. Each record names that commit and those hashes.
   `--check` checks the table even when no record exists, and needs the registration strictly
   before the first record.
3. Both arms get neutral aliases in place of the names, ids and tract labels, which came from the
   opinions and could name a case.
4. Each attempt, retries included, reserves the most its whole request could cost, and a failed
   attempt keeps its reservation. Before, a long reply could take a run past `--max-usd`.
5. Each retry gets the time the run has left. A reply after the wall clock is an infrastructure
   error, and so is a full context window.
6. The client pins the API's address and passes the key itself, so an inherited
   ANTHROPIC_BASE_URL can't send the key anywhere else. Errors are redacted, and every record is
   scanned for a key before it's written.
7. `--check` rebuilds every answer from the run's own reply text or tool log, checks each run's
   model, schema and facts, and needs one row for each scheduled run.
8. A share Relate can't hold is refused, now in the engine itself. An unexpected error is an
   infrastructure error, and a run the cap stops after its first call is kept with its spend and
   log. The table reads "right in r of S scored runs", with infrastructure failures and runs not
   started counted beside it.
9. jones-v-alexander:2 accepts only spouse_not_covered (see the cases above).
10. A court figure stated beside a refusal code is counted from the numeric fields alone.
11. A refused tool call counts as corrected when the same person, link or holding goes in with
    other arguments.

The prompts changed with item 3 and the scoring with item 9, so the hash table below is
regenerated. No ceiling's number changed. The smoke ran again on the changed runner before the
pilot (see Runs).

Later on Dec 2, still before any held-out case was sent to a model, I moved the pilot and the full
run earlier. They were set for Dec 3 and Dec 4. Now each step starts when the one before it
finishes, not on a calendar date. The pilot runs once this change is pushed, and the full run once
the pilot's summary is read. Nothing else changed. The cases, the arms, the prompts, the scoring,
the model, its settings and the ceilings ($10 for the pilot, $40 for the full run, $75 at most for
any command) are the same, and so is the hash table below. A schedule change made before any
held-out call is still a pre-registration, and this commit is the registration the runs name.

## Hashes

SHA-256 of the registered files at this commit. `--check` compares every record's prompt hash, and
each summary's scoring and config hashes, with these files.

| File | SHA-256 |
|---|---|
| eval/scoring.json | 9233734995f2410c7e7497320c3641e4ee269f92f798ab9ed3971fdce8c8049e |
| eval/config.json | f305e1fa7ddfdf37e200ade68ca92de3405c34109c281f2934b6da5c587424d4 |
| eval/prompts/arm-b-tools.json | 9364718202dc77c5378dc7adf6639fa3d76bada1160ea2eef08bb800d885fd69 |
| eval/prompts/bell-v-carter.A.schema.json | fef9d304bcc7a49680d062db02cb06abee7dadb6884b2098194d7df6990e87f9 |
| eval/prompts/bell-v-carter.A.txt | dfe75457d4f742ba6821d7f0e71f422327745c865f6a66b63337bd7ed66aadbb |
| eval/prompts/bell-v-carter.B.txt | e7245ccf71551f0000bb0c443e0817dbaebd0846c37d93cf0822fc957f351704 |
| eval/prompts/frady-v-irvin.A.schema.json | 8d7905f598be94e6ebfdb69b891a6682ae019cb71b9e67e8c57bd35f9be1aac4 |
| eval/prompts/frady-v-irvin.A.txt | 777f8e437413dc487fa13ac880c25e5fedfaa13c26850a4fe7d334be11b71d6d |
| eval/prompts/frady-v-irvin.B.txt | ec845da7664546e18a6a4ecf42c1e1a920bd89e87739a36e996440283c276c06 |
| eval/prompts/jones-v-alexander.A.schema.json | fef9d304bcc7a49680d062db02cb06abee7dadb6884b2098194d7df6990e87f9 |
| eval/prompts/jones-v-alexander.A.txt | 3e76838d5dd1efcf663dc037c7a369ef114d8d3a9f9072295a7f333b31620239 |
| eval/prompts/jones-v-alexander.B.txt | b6f1584c395a6cedab649869e83578173ee42aa9c94e4a39bffce888e45e05c3 |
| eval/prompts/payton-v-johnson.A.schema.json | 8d7905f598be94e6ebfdb69b891a6682ae019cb71b9e67e8c57bd35f9be1aac4 |
| eval/prompts/payton-v-johnson.A.txt | 6c8ed72adddc7f40b9e55745a3ae6fcc3029cd08259149ceabfe2e25f9a3f84d |
| eval/prompts/payton-v-johnson.B.txt | f98eb868743d5cf48a342549a89a72682d5f7ff18f5be0410f5b84f521b281b9 |
| eval/prompts/reed-v-norman.A.schema.json | 2db2196ddefbfbeb766b087a868e7bcf339ac537f4a025400a26dc4e65cc5292 |
| eval/prompts/reed-v-norman.A.txt | 9fdd87b56489905c3094bb59291724767ba5a3795262a40dc9fa3e332bfe4de0 |
| eval/prompts/reed-v-norman.B.txt | 88a5cc863787304062cda9bffdca011b385fb2ce59401ddc64bef547d4b93afc |
| eval/prompts/roach-v-roach.A.schema.json | 8d7905f598be94e6ebfdb69b891a6682ae019cb71b9e67e8c57bd35f9be1aac4 |
| eval/prompts/roach-v-roach.A.txt | a3e1d3634db0b8542240ca42970adf33d04151838e26eb09e4e7110125090c36 |
| eval/prompts/roach-v-roach.B.txt | 0e093e93f32687d453bdbbb4235995d91c86b9ce2a21b3c09a3a4d21c3239c44 |
