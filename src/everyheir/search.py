"""Search the law by its own words, through the full-text index quote_text.

Relate's full-text parser reads words separated by spaces, any one of which matches. It refuses
an empty query, parentheses, and an escaped term its analyzer would split into a phrase, and a
one-letter word such as the "s" of "widow's" matches nearly everything. So a person's text is
cut to its runs of letters and digits two or more long, joined by spaces, before it's sent, and
nothing is searched when none are left. The web page and the phones apply the same rule.
"""

from __future__ import annotations

import re
from typing import Any

from everyheir.cypher import query
from everyheir.engine import Graph

WORD = re.compile(r"[^\W_]{2,}")


def terms(text: str) -> str | None:
    """The words to send for `text`, or None when it holds none worth searching."""
    words = WORD.findall(text)
    return " ".join(words) if words else None


def search(graph: Graph, text: str) -> list[dict[str, Any]]:
    """Each quote matching `text`, one row per era or survivorship rule that quotes it."""
    words = terms(text)
    return graph.query(query("search_quotes"), q=words) if words is not None else []
