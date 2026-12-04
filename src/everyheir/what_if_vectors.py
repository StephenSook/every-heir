"""What a named-era what-if question reads and answers, for parity tests: vectors/what-if-era.json.

    uv run python -m everyheir.what_if_vectors            # write vectors/what-if-era.json
    uv run python -m everyheir.what_if_vectors --check    # exit 1 if the committed file is stale

Each vector asks about J. J. Reed's death in Reed v. Norman under an era the court didn't apply,
as `everyheir what-if --family reed-v-norman --death jj-reed --era E` does. It pins the row
cypher/what_if_death_context.cypher returns on the family as entered, with no death settled,
and the Python engine's answer in release mode. The page's worker settles the same question
from the same row and must agree. These are hypotheticals, not what happened, and not legal
advice.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

from everyheir.cypher import query
from everyheir.engine import Settlement
from everyheir.families import build_graph, family_paths, load_family
from everyheir.rules import REPO_ROOT, RuleBook, load_rules

OUT = REPO_ROOT / "vectors" / "what-if-era.json"
FAMILY = "reed-v-norman"
DEATH = "jj-reed"
# A named era that settles, a gap era that refuses, and an id no era has.
ERAS = ("ga-1969-widow-takes", "ga-1968-gap", "no-such-era")
NOTE = (
    "Hypotheticals, not what happened. Each asks how J. J. Reed's estate in Reed v. Norman would"
    " have settled under an era the court didn't apply. The context is what"
    " cypher/what_if_death_context.cypher returns on the family as entered, and the answer is"
    " the Python engine's in release mode. Not legal advice."
)


def _plain(value: Any) -> Any:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def generate(book: RuleBook) -> list[dict[str, Any]]:
    path = next(p for p in family_paths(REPO_ROOT) if p.stem == FAMILY)
    raw = load_family(path, REPO_ROOT)
    out = []
    for era in ERAS:
        graph = build_graph(raw, book)
        try:
            (context,) = graph.query(query("what_if_death_context"), x=DEATH, era=era)
            (scenario,) = graph.what_if(death=DEATH, era=era).scenarios
        finally:
            graph.close()
        if scenario.refusal is not None:
            answer: dict[str, Any] = {
                "settled": False,
                "codes": [r.code for r in scenario.refusal.reasons],
            }
        else:
            (marked,) = scenario.settlements
            estate: Settlement = marked.value
            answer = {
                "settled": True,
                "era": estate.era_id,
                "person_checked": estate.person_checked,
                "shares": [
                    {"heir": s.heir, "num": s.num, "den": s.den, "quote_id": s.quote_id}
                    for s in estate.shares
                ],
            }
        out.append(
            {
                "family": FAMILY,
                "death": DEATH,
                "era": era,
                "context": _plain(context),
                "answer": answer,
            }
        )
    return out


def render(book: RuleBook) -> str:
    doc = {"note": NOTE, "rules_sha256": book.sha256, "vectors": generate(book)}
    return json.dumps(doc, indent=1, ensure_ascii=False, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m everyheir.what_if_vectors")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    args = parser.parse_args(argv)
    text = render(load_rules())
    if args.check:
        current = args.out.is_file() and args.out.read_text(encoding="utf-8") == text
        print(f"{args.out.name} is current" if current else f"{args.out.name} is stale")
        return 0 if current else 1
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(text, encoding="utf-8")
    print(f"wrote {len(ERAS)} vectors to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
