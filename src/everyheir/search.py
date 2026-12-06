"""Search the law by its own words, through the full-text index quote_text.

    uv run python -m everyheir.search            # write vectors/search-terms.json
    uv run python -m everyheir.search --check    # exit 1 if the committed file is stale

Relate's full-text parser reads words separated by spaces, any one of which matches. It refuses
an empty query, parentheses, and an escaped term its analyzer would split into a phrase, and a
one-letter word such as the "s" of "widow's" matches nearly everything. It also reads uppercase
AND, OR and NOT as operators: "WIDOW AND" stops it, and "NOT widow" finds nothing. So a person's
text is cut to its runs of letters and digits two or more long, lowercased (the English analyzer
lowercases anyway), joined by spaces, before it's sent, and nothing is searched when none are
left. The web page and the phones apply the same rule.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any

from everyheir import store
from everyheir.cypher import query
from everyheir.engine import Graph
from everyheir.rules import REPO_ROOT, load_rules

WORD = re.compile(r"[^\W_]{2,}")


def terms(text: str) -> str | None:
    """The words to send for `text`, or None when it holds none worth searching."""
    words = WORD.findall(text)
    return " ".join(word.lower() for word in words) if words else None


def search(graph: Graph, text: str) -> list[dict[str, Any]]:
    """Each quote matching `text`, one row per era or survivorship rule that quotes it."""
    words = terms(text)
    return graph.query(query("search_quotes"), q=words) if words is not None else []


def walk(graph: Graph, text: str, as_of: date | str) -> list[dict[str, Any]]:
    """search()'s rows for `text`, each with the shares that cite its line at deaths settled
    under its era, and the owners on `as_of` whose land passed through those shares, from one
    read-only statement on a family store (cypher/questions/law_walk.cypher)."""
    words = terms(text)
    if words is None:
        return []
    return graph.query(query("questions/law_walk"), q=words, as_of=str(as_of))


OUT = REPO_ROOT / "vectors" / "search-terms.json"
# What a person might type: plain words, a hyphenated term, a possessive, marks the parser
# refuses, a field-looking term, operators alone, a single letter, nothing, a word no quote
# holds, an underscore, and accented letters. Those three catch a port whose word rule is ASCII
# \w, which keeps the underscore and drops or splits accented letters. Then operator words in
# capitals, which must go lowercase, and a capital accented letter, which catches a port that
# lowercases ASCII only.
TEXTS = (
    "widow",
    "half-blood",
    "Half Blood",
    "widow's",
    "(widow's)",
    "blood:x",
    "cousins",
    "+ -",
    "a",
    "",
    "telephone",
    "half_blood",
    "née",
    "naïve widow",
    "WIDOW AND",
    "NOT widow",
    "widow OR telephone",
    "NAÏVE WIDOW",
)
NOTE = (
    "The words sent to cypher/search_quotes.cypher for what a person types, and the quotes it"
    " finds on data/every-heir.rl, from src/everyheir/search.py. The page and the phones cut a"
    " person's text the same way and must send the same words."
)


def render() -> str:
    graph = Graph.open(store.STORE)
    try:
        vectors = [
            {
                "text": text,
                "sent": terms(text),
                "found": [{"quote": r["quote"], "era": r["era"]} for r in search(graph, text)],
            }
            for text in TEXTS
        ]
    finally:
        graph.close()
    doc = {"note": NOTE, "rules_sha256": load_rules().sha256, "vectors": vectors}
    return json.dumps(doc, indent=1, ensure_ascii=False) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m everyheir.search")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--check", action="store_true", help="compare, write nothing")
    args = parser.parse_args(argv)
    text = render()
    if args.check:
        current = args.out.is_file() and args.out.read_text(encoding="utf-8") == text
        print(f"{args.out.name} is current" if current else f"{args.out.name} is stale")
        return 0 if current else 1
    args.out.write_text(text, encoding="utf-8")
    print(f"wrote {len(TEXTS)} vectors to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
