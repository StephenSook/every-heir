# Where the data lives

This page lists the stores in `data/` and every source they're built from, with its version, its license and what it gives the graph.

- `data/every-heir.rl` is the committed store: one Relate 1.5.0 file holding Reed v. Norman with every death that passes a share settled. `data/rules-only.rl` holds the ontology, every rule and every quote, and no family.
- `data/court-families.rl` holds every court family in one store, so one query can [ask across them](try-it.md#ask-across-the-court-families).
- Inspect it with `uv run python scripts/store_opens.py data/every-heir.rl`, or with the lines in [Ask the store yourself](../README.md#ask-the-store-yourself).

| Source | Version or date | License | Use in the graph |
| --- | --- | --- | --- |
| Georgia Supreme Court and Court of Appeals opinions, [Caselaw Access Project](https://case.law) bulk JSON | the year in each case's citation | CC0 1.0 | The families in `families/`: people, child links, marriages, deaths and holdings, each fact with a quote from the opinion, plus the court's own figures for the check |
| [Official Code of Georgia Annotated, Title 53](https://unicourt.github.io/cic-code-ga/), releases 85 and 86, from Public.Resource.Org via `unicourt/cic-code-ga` | 2022 | CC0 1.0 | `Quote` nodes for the current Code's rule |
| Official Code of Georgia Annotated, 1982, search snippets of two printings from [Google Books](https://books.google.com) | 1982 | Government edicts | `Quote` nodes for the 1982 era |
| Earlier Codes of Georgia, scans on the [Internet Archive](https://archive.org) | printed 1861, 1867, 1873 and 1933 | Public domain (government edicts) | `Quote` nodes for earlier rule eras |
| Georgia Laws (session laws), [Digital Library of Georgia](https://dlg.usg.edu) text layer | 1968, 1969, 1981 and 1985 | Government edicts | `Quote` nodes for when the rule changed |
| Official Code of Georgia Annotated, 2025 Supplement, Volume 40 (Titles 52 and 53), from [legis.ga.gov](https://www.legis.ga.gov) | 2025 | Government edicts | The check that 53-2-1's text didn't change from the 2021 edition through 2025 |
| HB 327 as signed, from [gov.georgia.gov](https://gov.georgia.gov), and the Legislative Counsel's summaries of the acts passed at the 2023 to 2026 sessions, from [legis.ga.gov](https://www.legis.ga.gov) | 2023 to 2026 | Government edicts | The check that 53-2-1 didn't change after release 86, and `Quote` nodes from HB 327 |

Every source's URL, SHA-256 and the span read from it are in `sources/manifest.json`. The lines a family quotes are in its family file.
Find a readable page for each statute quote and each court opinion in [`sources/pages.json`](../sources/pages.json) (an Internet Archive scan page, a Code section, a session-law record, a Google Books volume or a case.law page).
