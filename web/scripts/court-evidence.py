"""Bundle the committed court check for a static site with no Python at build time."""

import json
import sys
from dataclasses import asdict, replace
from pathlib import Path

# This checkout's engine and Cypher, even through a virtual environment shared with another
# checkout, so the evidence comes from the code beside it.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from everyheir import cli, sealed
from everyheir import court_check as cc
from everyheir.families import family_paths, load_family


def main() -> None:
    # This checkout's data, from the script's own path, not wherever the installed package points.
    root = Path(__file__).resolve().parents[2]
    problems, _ = sealed.record_problems(root, sealed.PIN)
    if problems:
        raise SystemExit("\n".join(problems))
    blind = sealed.recompute(root)
    report = cc.run(root)
    release = json.loads((root / cc.RESULTS[False]).read_text(encoding="utf-8"))
    if cc.run_json(report) != release or report.load_errors:
        raise SystemExit("The committed release court check does not match the engine.")

    reruns = [replace(case, blind=None) for case in report.families if case.blind is False]
    comparison = cc.summarize(reruns, "held-out")
    families = {raw["id"]: raw for path in family_paths(root) if (raw := load_family(path, root))}
    # Each figure's own record, for its note: the held-out answers, or a development family's own.
    answers = json.loads((root / cc.ANSWERS).read_text(encoding="utf-8"))["families"]
    manifest = json.loads((root / "sources/manifest.json").read_text(encoding="utf-8"))
    urls = {source["id"]: source["url"] for source in manifest["sources"]}
    cases = []
    for check, snapshot in zip(report.families, release["families"], strict=True):
        # Each figure names the heirs it is about, as the land names them.
        names = {person["id"]: person["name"] for person in families[check.id]["people"]}
        records = answers.get(check.id) or families[check.id]["expected"]
        for figure, record in zip(check.figures, records, strict=True):
            if record["quote"] != figure.quote or tuple(record["owners"]) != tuple(figure.owners):
                raise SystemExit(f"{check.id}: a figure record does not match the court check.")
        cases.append(
            {
                "cite": check.cite,
                "url": urls[families[check.id]["opinion"]["source"]],
                "verdict": check.verdict,
                "figures": [
                    {
                        "label": cc.KIND_LABELS[figure.figure_kind],
                        "owners": [names[owner] for owner in row["owners"]],
                        "owner_ids": row["owners"],
                        "tract": figure.tract,
                        "as_of": figure.as_of.isoformat() if figure.as_of else None,
                        # The encoder marked this figure's date as uncertain (Roach's 1/6 is
                        # the share the son deeded away in 1993), so the land states it without
                        # "matched".
                        "ambiguous": record.get("note", "").startswith("AMBIGUOUS"),
                        "quote": figure.quote,
                        **{
                            key: row[key]
                            for key in (
                                "court",
                                "graph",
                                "verdict",
                                "codes",
                                "equal_split",
                                "equal_split_verdict",
                            )
                        },
                    }
                    for figure, row, record in zip(
                        check.figures, snapshot["figures"], records, strict=True
                    )
                ],
            }
        )
    print(
        json.dumps(
            {
                "sealed": asdict(blind.summary),
                "equal_split": {
                    "matched": comparison.baseline_matched,
                    "total": comparison.decided_total,
                },
                "development": release["summary"]["development"],
                "output": "\n".join(cli.summary_lines(report, blind, sealed.PIN)) + "\n",
                "cases": cases,
            },
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
