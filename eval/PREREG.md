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
  scorer reads each answer from the graph it built. Arm B never writes Cypher.
- Arm B's tools carry no evidence quote (plan 6.3). Every tool call is recorded and published for
  review.

Neither arm sees a case name, a court figure, an opinion's text or any id that names a target.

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
| jones-v-alexander:2 | 1952-02-18 | refused | a refusal: spouse_not_covered or election_unknown |
| payton-v-johnson:1 | 1949-12-31 | refused | a refusal: survivorship_unclear |
| roach-v-roach:1 | 1998-09-19 | matched | 1/6 |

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
- The prompts of the held-out cases and Reed are 7,563 to 10,001 characters, against the
  smoke's 7,158 to 7,615. Scaled by that per arm, one run of every case in both arms comes to
  about $0.64.
- Pilot: R = 1 per case per arm, Thu Dec 3, after this file is committed and pushed:
  `uv run --extra model-test everyheir model-test --runs 1 --max-usd 10`.
- Full run: R = 5 per case per arm, Fri Dec 4:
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
check: a share or its refusal codes). Then each arm as "right in r of R runs".

Also: infrastructure errors, safety refusals, arm B's
corrected tool calls, the median and slowest seconds per run, tokens and dollars.

Scoring is exact fraction equality. There's no partial credit.

## Ceilings and stop rules

A run that hits a ceiling is an infrastructure error. It's recorded and never scored as wrong.

- Per call: 300 s request timeout, 2 retries with jitter on timeouts and 5xx replies only.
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

## Hashes

SHA-256 of the registered files at this commit. `--check` compares every record's prompt hash, and
each summary's scoring and config hashes, with these files.

| File | SHA-256 |
|---|---|
| eval/scoring.json | 1e6ccbd063c44978a35444ba252d4a02667a07ab658abae545f241bc10d5c2be |
| eval/config.json | 464f22dd5e2c320ab9a7cf7d54d520798930984102e3e547349ebf5d785eee74 |
| eval/prompts/arm-b-tools.json | 9364718202dc77c5378dc7adf6639fa3d76bada1160ea2eef08bb800d885fd69 |
| eval/prompts/bell-v-carter.A.schema.json | fef9d304bcc7a49680d062db02cb06abee7dadb6884b2098194d7df6990e87f9 |
| eval/prompts/bell-v-carter.A.txt | eeaa8ff0bdbf5cd7c36ffec90ff09d5e6c38164803f6e8a0ade517149224b7b7 |
| eval/prompts/bell-v-carter.B.txt | 28b04587e6f6c0e05761c0e36d1f59c498e83de8b8e029962ecd7468a28326d7 |
| eval/prompts/frady-v-irvin.A.schema.json | 8d7905f598be94e6ebfdb69b891a6682ae019cb71b9e67e8c57bd35f9be1aac4 |
| eval/prompts/frady-v-irvin.A.txt | 625c5b7e1adc360b146639adcac7e49dbaa8d7dbcc3488e090c041f6def30087 |
| eval/prompts/frady-v-irvin.B.txt | 934debbfccc7f3ba79d44f4e80332d26900f7adbef77d63e2b32702e9a51a974 |
| eval/prompts/jones-v-alexander.A.schema.json | fef9d304bcc7a49680d062db02cb06abee7dadb6884b2098194d7df6990e87f9 |
| eval/prompts/jones-v-alexander.A.txt | f2b42d77033748711bf656ba5c650904087990b8e341ae2294878a22f99b8c79 |
| eval/prompts/jones-v-alexander.B.txt | 3076513f5ee25b4cded1398b2067ae44819019d72eb1215663dfc70871aea101 |
| eval/prompts/payton-v-johnson.A.schema.json | 8d7905f598be94e6ebfdb69b891a6682ae019cb71b9e67e8c57bd35f9be1aac4 |
| eval/prompts/payton-v-johnson.A.txt | fd8b28f3d0f63b8b18df7c5b2339e8585c843898a7f9c13cd7c80469840502af |
| eval/prompts/payton-v-johnson.B.txt | d476695a9b7e0ded37c09902b4d17314dd4234234b0c3e150d0ee8dba86fb780 |
| eval/prompts/reed-v-norman.A.schema.json | 2db2196ddefbfbeb766b087a868e7bcf339ac537f4a025400a26dc4e65cc5292 |
| eval/prompts/reed-v-norman.A.txt | 0c889ffd3e77020af6e39d49aafbbc7276b158cd807f1b95f747db74844b0a72 |
| eval/prompts/reed-v-norman.B.txt | a4cbe17055dbb9790b57832918703c3a240cfdc17ccb4ffd6c8d525aebf35d51 |
| eval/prompts/roach-v-roach.A.schema.json | 8d7905f598be94e6ebfdb69b891a6682ae019cb71b9e67e8c57bd35f9be1aac4 |
| eval/prompts/roach-v-roach.A.txt | 98289062bb01606ca1bf8c36429788d15dffb4bdae24bc0e99a1e52b3d8ac845 |
| eval/prompts/roach-v-roach.B.txt | d20c22079e8651988f4980a34589ba7bff4f6d080e1a663bc2922c6342071f71 |
