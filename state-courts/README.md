# Court checks outside Georgia

Each family here comes from one published appellate opinion about land outside Georgia. The family file holds the people, the links between them, the deaths and dates, and the land with its state. Every fact quotes the committed opinion word for word. The family file has no figure fields, but some of its quotes come from a figure's sentence: in `hogan-v-kelly.json` and `matter-of-woodson.json` the quote offered as evidence that the heir list is complete is the same quote a figure comes from, and in `39e67th-v-bivins.json` it comes from the figure's sentence.

The check ran in this order, one commit per step:

1. The facts went in, beside the opinions under `sources/`.
2. The court's figures were written to a file outside the repo, and its SHA-256 was taken.
3. The seal: every family was replayed under the state rules in release mode. `sealed.json` records the engine digest, each state's rule digest, each family file's SHA-256, every death's outcome and every tract's owners after each settled death. It went in with `answers.sha256`, the figures file's SHA-256.
4. The reveal: `answers.json` went in. It is read only when its SHA-256 matches `answers.sha256` and the hash in `sealed.json`. Each figure is answered from the sealed predictions alone, by the same steps the Georgia held-out test uses. `comparison.json` is the result.

The seal shows the order of the commits: the engine, the rules and the predictions were fixed before the answer file with the court's figures went in. The opinions and the family files went in before the seal, and some family files quote a figure's sentence as heir-list evidence. The same session found, read and encoded these opinions, figures included, so the seal doesn't show blind encoding.

Florida has no family here, because no qualifying opinion was found. A qualifying opinion has someone die without a will on or after October 1, 2011, owning Florida land, with the court stating the heirs' fractional shares. The search covered every Florida case in the Caselaw Access Project's So. 3d volumes 90 to 275 (about 2012 to mid-2019) and the Florida courts' own search of written opinions from 2001 to 2026 (about 290 opinions on intestacy and heir terms). CourtListener's API and Google Scholar refused automated access, so the search isn't complete.

A figure's kind follows the Georgia check. `court` is the court's own figure. `claim` is what a party alleged, and `narrative` is a figure stated in the facts. Only `court` and `claim_upheld` count as decided.

```sh
uv run python scripts/state_courts.py compare    # each figure from the seal
uv run python scripts/state_courts.py replay     # does today's engine still agree?
```

`compare` and `replay` both refuse a family file that isn't the one the seal names, including one the seal doesn't list, because the answers read each family's death dates from its file.

`replay` exits 0 when nothing differs from the seal. It exits 1 when a family file or a prediction differs. It exits 3 when every sealed prediction comes out again but the engine or rules digest has changed. That makes it a rerun, not the sealed run.

The engine digest covers every file under `src/everyheir/states/`, this check's own code included. Two later commits changed it, and neither changed a prediction. The merge of main brought another lane's change to `states/engine.py`. The commit that adds this paragraph made `compare` and `replay` check the family files. Since then `replay` exits 3.

`tests/test_state_courts.py` recomputes `comparison.json` from the seal, checks the seal was committed before the answers and never changed, and replays every family on today's engine. This is not legal advice.
