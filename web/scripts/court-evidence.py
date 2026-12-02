"""Bundle the committed court check for a static site with no Python at build time."""

import json

from everyheir import cli, sealed
from everyheir import court_check as cc
from everyheir.families import family_paths, load_family
from everyheir.rules import REPO_ROOT


def main() -> None:
    root = REPO_ROOT
    problems, _ = sealed.record_problems(root, sealed.PIN)
    if problems:
        raise SystemExit("\n".join(problems))
    blind = sealed.recompute(root)
    report = cc.run(root)
    release = json.loads((root / cc.RESULTS[False]).read_text(encoding="utf-8"))
    if cc.run_json(report) != release or report.load_errors:
        raise SystemExit("The committed release court check does not match the engine.")

    lines = cli.summary_lines(report)
    rerun = next(i for i, line in enumerate(lines) if line.startswith("Rerun with"))
    development = next(i for i, line in enumerate(lines) if line.startswith("development set:"))
    families = {raw["id"]: raw for path in family_paths(root) if (raw := load_family(path, root))}
    manifest = json.loads((root / "sources/manifest.json").read_text(encoding="utf-8"))
    urls = {source["id"]: source["url"] for source in manifest["sources"]}
    cases = []
    for check, snapshot in zip(report.families, release["families"], strict=True):
        cases.append(
            {
                "cite": check.cite,
                "url": urls[families[check.id]["opinion"]["source"]],
                "verdict": check.verdict,
                "figures": [
                    {
                        "label": cc.KIND_LABELS[figure.figure_kind],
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
                    for figure, row in zip(check.figures, snapshot["figures"], strict=True)
                ],
            }
        )
    blocks = [cli.sealed_lines(blind, sealed.PIN), lines[rerun:], lines[development:rerun]]
    print(
        json.dumps(
            {"blocks": [[line.strip() for line in block] for block in blocks], "cases": cases},
            indent=2,
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
