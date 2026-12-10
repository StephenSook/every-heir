# For judges: three minutes

The page covers land in Georgia, Florida, New York, North Carolina, South Carolina, Texas, Virginia and Alabama. A worksheet to bring to a lawyer, not legal advice.

You don't need a key or an account. The page runs the engine in your browser, and the repo runs it on your machine.

Demo video (1:59): https://youtu.be/9SQATZLBsHo

## 1. Watch the land split (about a minute)

1. Open [the land on December 31, 1919](https://every-heir.vercel.app/#/?asof=1919-12-31) and press **Next death**. Each death splits the land under the Georgia rule in force that day.
2. Open [J. C. Reed's two paths](https://every-heir.vercel.app/#/owner/jc-reed?asof=1920-12-31). He holds 5/8 of the land: half of J. J. Reed's estate, and a quarter of Rachel Norman Reed's half.
3. Open [the worksheet](https://every-heir.vercel.app/#/worksheet). It prints each owner's share, the path behind it and the facts still missing. It ends with questions for your lawyer.
4. Open [the Georgia and Florida worked example](https://every-heir.vercel.app/#/?example=ga-fl-shared-child). After one death, the spouse and the child each take half of the Georgia tract and the spouse takes all of the Florida tract, each under its own state's law, with the statute line beside each share.
5. Open [a case the record can't settle](https://every-heir.vercel.app/#/?family=brittain-bros-v-davis). It stops at J. W. Davis's death, names the fact the record is missing, his widow's choice, and shows the shares under each answer.

## 2. Check the result (about a minute)

You need bash and Python 3.12 or later.

```bash
git clone https://github.com/StephenSook/every-heir && cd every-heir
bash scripts/judge-demo.sh
```

It replays the Georgia court cases in `families/` and puts the engine's share, or its refusal, beside each share figure recorded from the opinions, for the same owners on the same date. This is the line to look for:

```text
Held-out test (engine 552ba1d7, sealed in 2da54fc): 3 of 7 court-decided figures matched, 0 mismatched, 4 refused
```

Eight court cases were held out. A separate Claude Code agent found them and encoded their facts from the opinions, and the engine's predictions were committed in `2da54fc`. Five of the eight have a figure the court decided, seven in all, and the other three have none. Only after that was the court's answer file, `families/held-out-answers.json`, added, in `0d6fec7`. The opinion texts, which state the holdings, were already in `sources/`. A refusal means the record can't settle that death, so the engine names the reason instead of guessing. The [court check page](https://every-heir.vercel.app/#/check) shows the sealed check and the last lines of `everyheir check-opinions`. The smaller New York check runs on its own with `uv run python scripts/state_courts.py compare`, as [state-courts/README.md](../state-courts/README.md) says.

To check the facts and the claims ledger with Python alone (no Node, no `relate` CLI), run `uv run python scripts/verify.py`. It works out each fact in `facts/FACTS.json` again from the repo (a fresh court replay, the committed stores and rules, and the saved records for the sealed test, the model test, the 1,000-family check and the timing) and checks `docs/FACTS.md` and the README's results, lookup and store blocks against them. For each row of `claims/claims.yml` it runs the ledger checks in `scripts/claims_grep.py`: a shipped row's wording is on its page, its proof is in a file it names, and it names a test that exists or says why none can, and a blocked row's wording isn't on its page. It runs none of those tests. `uv run pytest` runs the Python ones, and the web and phone tests run in their own suites. It also fails if the committed store is missing or its bytes change while it runs. It prints one PASS line for each and ends with `verify: PASS (0 failed)`. Without uv, run `.venv-pip/bin/python scripts/verify.py` after step 2.

## 3. Ask the store yourself (about a minute)

```bash
uv run everyheir holdings --family reed-v-norman --asof 1920-12-31
DO_NOT_TRACK=1 relate --database data/every-heir.rl --read-only --mode jsonl --max-rows 0 --param tract=reed-premises --param 'as_of="1920-12-31"' "$(cat cypher/holdings.cypher)"
DO_NOT_TRACK=1 relate info --database data/every-heir.rl --json
```

Without uv, use `.venv-pip/bin/everyheir` in place of `uv run everyheir`. The `relate` lines need the relate CLI 1.5.0. The first runs the engine's own holdings query on the committed store, read-only. The `relate info` line reads the store file's counts without opening it: `"node_count":94,"rel_count":97`, then the store's 6 indexes and 100 constraints. To point your own agent at the same store, use the MCP config in [Ask the store yourself](../README.md#ask-the-store-yourself).

Try these too, each with its command and what it prints: [the shares and owners that rest on a statute line](try-it.md#walk-from-the-law-to-the-owners), [how the records link each owner to the first holder](try-it.md#how-each-owner-is-linked-to-the-first-holder), and [every figure the court opinions state beside the engine's share, in Cypher](try-it.md#check-the-courts-figures-in-cypher).

To see an agent do it, read [one real Claude Code session](mcp-session-real.md). It had only Relate's two MCP tools on the committed store. Three lines of its answer, unchanged:

```text
| J. C. Reed | **5/8** | 1/2 | 1/8 |
The shares add up to 1.
J. C. Reed inherits twice because he is a child of both J. J. and Rachel.
```

## Where each criterion is answered

| Criterion | Where to look |
| --- | --- |
| Relate and connected context (30) | Step 3. The committed store is [data/every-heir.rl](../data/every-heir.rl), and every client gets a court family's owners from the same [cypher/holdings.cypher](../cypher/holdings.cypher). The Android app's Land in other states screen is the exception: it works its owners out in Kotlin. The [Relate primitives](../README.md#relate-primitives) table names each primitive and the file that uses it. |
| Functionality and completeness (25) | Steps 1 and 2. The page loads a court family's recorded deaths into a live graph, Edit family works the settled deaths out again in the tab, then tries the rest and stops at the first death the record can't settle, and the quick start checks the shares against the court cases. |
| Usefulness (20) | Step 1. Who owns a piece today, how small it is, and the path and facts behind it, ready to print. |
| Documentation and reproducibility (15) | Step 2, from a fresh clone. [law.md](law.md) has Georgia's rule eras and statute text, [states/STATUTES.md](states/STATUTES.md) the other seven states', and [CHANGES-AFTER-SEAL.md](CHANGES-AFTER-SEAL.md) lists every engine change since the seal. |
| Creativity (10) | Step 1. Each share follows the rule in force on the day of each death, and one owner can hold land through two lines of descent. |
