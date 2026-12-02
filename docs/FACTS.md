# Facts

Every number on the README, the page, the write-up and the film comes from this sheet. It's built by `uv run python scripts/make_facts.py` from the repo's own run, and `--check` fails when it's stale.

Last built on top of commit `6f54332b5d20`, on 2026-12-02. MEASURED means the repo's own code computed it from committed files.

| Key | Value | Tag | What it counts | Source |
|---|---|---|---|---|
| `court.development.figures` | 9 | MEASURED | Reed v. Norman decided figures | uv run everyheir check-opinions (the development set) |
| `court.development.matched` | 9 | MEASURED | of those, matched | uv run everyheir check-opinions (the development set) |
| `court.rerun.equal_split_matched` | 1 | MEASURED | court-decided held-out figures an equal split among descendants matches (rerun, not blind) | uv run everyheir check-opinions (the rerun with the current engine, labelled not blind) |
| `court.rerun.figures` | 7 | MEASURED | court-decided held-out figures | uv run everyheir check-opinions (the rerun with the current engine, labelled not blind) |
| `court.sealed.commit` | 2da54fc | MEASURED | the commit that sealed the held-out replay, before the court's answers were added | uv run everyheir check-opinions (the sealed blind result, recomputed from results/held-out-sealed.json) |
| `court.sealed.families` | 8 | MEASURED | held-out Georgia court families | uv run everyheir check-opinions (the sealed blind result, recomputed from results/held-out-sealed.json) |
| `court.sealed.families_matched` | 2 | MEASURED | families matched | uv run everyheir check-opinions (the sealed blind result, recomputed from results/held-out-sealed.json) |
| `court.sealed.families_no_decided_figure` | 3 | MEASURED | families whose opinion decided no figure | uv run everyheir check-opinions (the sealed blind result, recomputed from results/held-out-sealed.json) |
| `court.sealed.families_refused` | 3 | MEASURED | families refused | uv run everyheir check-opinions (the sealed blind result, recomputed from results/held-out-sealed.json) |
| `court.sealed.figures` | 7 | MEASURED | figures a court decided in them | uv run everyheir check-opinions (the sealed blind result, recomputed from results/held-out-sealed.json) |
| `court.sealed.matched` | 3 | MEASURED | of those, the graph matched | uv run everyheir check-opinions (the sealed blind result, recomputed from results/held-out-sealed.json) |
| `court.sealed.matched_claim` | 0 | MEASURED | matches against a figure the heirs claimed and the court upheld | uv run everyheir check-opinions (the sealed blind result, recomputed from results/held-out-sealed.json) |
| `court.sealed.matched_court_own` | 3 | MEASURED | matches against a figure the court itself stated | uv run everyheir check-opinions (the sealed blind result, recomputed from results/held-out-sealed.json) |
| `court.sealed.mismatched` | 0 | MEASURED | the graph got wrong | uv run everyheir check-opinions (the sealed blind result, recomputed from results/held-out-sealed.json) |
| `court.sealed.refused` | 4 | MEASURED | the graph refused, with a reason | uv run everyheir check-opinions (the sealed blind result, recomputed from results/held-out-sealed.json) |
| `court.sealed.refused.election_unknown` | 1 | MEASURED | figures refused as election_unknown | uv run everyheir check-opinions (the sealed blind result, recomputed from results/held-out-sealed.json) |
| `court.sealed.refused.spouse_not_covered` | 1 | MEASURED | figures refused as spouse_not_covered | uv run everyheir check-opinions (the sealed blind result, recomputed from results/held-out-sealed.json) |
| `court.sealed.refused.survivorship_unclear` | 3 | MEASURED | figures refused as survivorship_unclear | uv run everyheir check-opinions (the sealed blind result, recomputed from results/held-out-sealed.json) |
| `families.total` | 9 | MEASURED | families encoded from Georgia court opinions | families/*.json |
| `graph.nodes` | 44 | MEASURED | nodes in the committed store | data/every-heir.rl (relate-db, read-only) |
| `graph.relationship_types` | 7 | MEASURED | relationship types in the committed store | data/every-heir.rl (relate-db, read-only) |
| `graph.relationships` | 49 | MEASURED | relationships in the committed store | data/every-heir.rl (relate-db, read-only) |
| `model_test.full.development.A.right` | 45 | MEASURED | Reed v. Norman (development) answers arm A got right, over all runs (the full run, R = 5, the headline) | uv run everyheir model-test --check (eval/records/2026-12-02-full, the registered command plus --label, because the pilot holds the date's default folder) |
| `model_test.full.development.A.total` | 45 | MEASURED | Reed v. Norman (development) answers arm A was scored on, over all runs (the full run, R = 5, the headline) | uv run everyheir model-test --check (eval/records/2026-12-02-full, the registered command plus --label, because the pilot holds the date's default folder) |
| `model_test.full.development.B.right` | 45 | MEASURED | Reed v. Norman (development) answers arm B got right, over all runs (the full run, R = 5, the headline) | uv run everyheir model-test --check (eval/records/2026-12-02-full, the registered command plus --label, because the pilot holds the date's default folder) |
| `model_test.full.development.B.total` | 45 | MEASURED | Reed v. Norman (development) answers arm B was scored on, over all runs (the full run, R = 5, the headline) | uv run everyheir model-test --check (eval/records/2026-12-02-full, the registered command plus --label, because the pilot holds the date's default folder) |
| `model_test.full.held_out.A.court_figure_stated` | 15 | MEASURED | held-out answers where arm A gave the court's figure though the recorded facts don't decide one, so the right answer was a refusal (the full run, R = 5, the headline) | uv run everyheir model-test --check (eval/records/2026-12-02-full, the registered command plus --label, because the pilot holds the date's default folder) |
| `model_test.full.held_out.A.right` | 20 | MEASURED | held-out answers arm A got right, over all runs (the full run, R = 5, the headline) | uv run everyheir model-test --check (eval/records/2026-12-02-full, the registered command plus --label, because the pilot holds the date's default folder) |
| `model_test.full.held_out.A.total` | 35 | MEASURED | held-out answers arm A was scored on, over all runs (the full run, R = 5, the headline) | uv run everyheir model-test --check (eval/records/2026-12-02-full, the registered command plus --label, because the pilot holds the date's default folder) |
| `model_test.full.held_out.B.entry_errors` | 0 | MEASURED | held-out answers scored wrong because arm B entered a fact that wasn't the one given (the full run, R = 5, the headline) | uv run everyheir model-test --check (eval/records/2026-12-02-full, the registered command plus --label, because the pilot holds the date's default folder) |
| `model_test.full.held_out.B.right` | 35 | MEASURED | held-out answers arm B got right, over all runs (the full run, R = 5, the headline) | uv run everyheir model-test --check (eval/records/2026-12-02-full, the registered command plus --label, because the pilot holds the date's default folder) |
| `model_test.full.held_out.B.total` | 35 | MEASURED | held-out answers arm B was scored on, over all runs (the full run, R = 5, the headline) | uv run everyheir model-test --check (eval/records/2026-12-02-full, the registered command plus --label, because the pilot holds the date's default folder) |
| `model_test.full.infra_errors` | 0 | MEASURED | runs that hit a ceiling or failed, never scored (the full run, R = 5, the headline) | uv run everyheir model-test --check (eval/records/2026-12-02-full, the registered command plus --label, because the pilot holds the date's default folder) |
| `model_test.full.model` | claude-opus-5-5 | MEASURED | the model (the full run, R = 5, the headline) | uv run everyheir model-test --check (eval/records/2026-12-02-full, the registered command plus --label, because the pilot holds the date's default folder) |
| `model_test.full.not_made` | 0 | MEASURED | scheduled runs the cap stopped before they started (the full run, R = 5, the headline) | uv run everyheir model-test --check (eval/records/2026-12-02-full, the registered command plus --label, because the pilot holds the date's default folder) |
| `model_test.full.runs` | 60 | MEASURED | runs (the full run, R = 5, the headline) | uv run everyheir model-test --check (eval/records/2026-12-02-full, the registered command plus --label, because the pilot holds the date's default folder) |
| `model_test.full.runs_per_case` | 5 | MEASURED | runs per case and arm (the full run, R = 5, the headline) | uv run everyheir model-test --check (eval/records/2026-12-02-full, the registered command plus --label, because the pilot holds the date's default folder) |
| `model_test.full.usd` | 3.06 | MEASURED | dollars spent, from each reply's own usage (the full run, R = 5, the headline) | uv run everyheir model-test --check (eval/records/2026-12-02-full, the registered command plus --label, because the pilot holds the date's default folder) |
| `model_test.held_out.families` | 5 | MEASURED | held-out families those figures come from | uv run everyheir model-test --check (eval/scoring.json) |
| `model_test.held_out.targets` | 7 | MEASURED | held-out court figures the model test scores | uv run everyheir model-test --check (eval/scoring.json) |
| `model_test.pilot.development.A.right` | 9 | MEASURED | Reed v. Norman (development) answers arm A got right, over all runs (the pilot, R = 1) | uv run everyheir model-test --check (eval/records/2026-12-02) |
| `model_test.pilot.development.A.total` | 9 | MEASURED | Reed v. Norman (development) answers arm A was scored on, over all runs (the pilot, R = 1) | uv run everyheir model-test --check (eval/records/2026-12-02) |
| `model_test.pilot.development.B.right` | 9 | MEASURED | Reed v. Norman (development) answers arm B got right, over all runs (the pilot, R = 1) | uv run everyheir model-test --check (eval/records/2026-12-02) |
| `model_test.pilot.development.B.total` | 9 | MEASURED | Reed v. Norman (development) answers arm B was scored on, over all runs (the pilot, R = 1) | uv run everyheir model-test --check (eval/records/2026-12-02) |
| `model_test.pilot.held_out.A.court_figure_stated` | 3 | MEASURED | held-out answers where arm A gave the court's figure though the recorded facts don't decide one, so the right answer was a refusal (the pilot, R = 1) | uv run everyheir model-test --check (eval/records/2026-12-02) |
| `model_test.pilot.held_out.A.right` | 4 | MEASURED | held-out answers arm A got right, over all runs (the pilot, R = 1) | uv run everyheir model-test --check (eval/records/2026-12-02) |
| `model_test.pilot.held_out.A.total` | 7 | MEASURED | held-out answers arm A was scored on, over all runs (the pilot, R = 1) | uv run everyheir model-test --check (eval/records/2026-12-02) |
| `model_test.pilot.held_out.B.entry_errors` | 0 | MEASURED | held-out answers scored wrong because arm B entered a fact that wasn't the one given (the pilot, R = 1) | uv run everyheir model-test --check (eval/records/2026-12-02) |
| `model_test.pilot.held_out.B.right` | 7 | MEASURED | held-out answers arm B got right, over all runs (the pilot, R = 1) | uv run everyheir model-test --check (eval/records/2026-12-02) |
| `model_test.pilot.held_out.B.total` | 7 | MEASURED | held-out answers arm B was scored on, over all runs (the pilot, R = 1) | uv run everyheir model-test --check (eval/records/2026-12-02) |
| `model_test.pilot.infra_errors` | 0 | MEASURED | runs that hit a ceiling or failed, never scored (the pilot, R = 1) | uv run everyheir model-test --check (eval/records/2026-12-02) |
| `model_test.pilot.model` | claude-opus-5-5 | MEASURED | the model (the pilot, R = 1) | uv run everyheir model-test --check (eval/records/2026-12-02) |
| `model_test.pilot.not_made` | 0 | MEASURED | scheduled runs the cap stopped before they started (the pilot, R = 1) | uv run everyheir model-test --check (eval/records/2026-12-02) |
| `model_test.pilot.runs` | 12 | MEASURED | runs (the pilot, R = 1) | uv run everyheir model-test --check (eval/records/2026-12-02) |
| `model_test.pilot.runs_per_case` | 1 | MEASURED | runs per case and arm (the pilot, R = 1) | uv run everyheir model-test --check (eval/records/2026-12-02) |
| `model_test.pilot.usd` | 0.68 | MEASURED | dollars spent, from each reply's own usage (the pilot, R = 1) | uv run everyheir model-test --check (eval/records/2026-12-02) |
| `model_test.registration` | d897c19 | MEASURED | the pre-registration commit every model-test record names | uv run everyheir model-test --check (eval/PREREG.md) |
| `reed.court_total` | 3/8 | MEASURED | the plaintiffs' total the court set, which the graph matches | uv run everyheir check-opinions (the development set) |
| `reed.owners` | 8 | MEASURED | owners of the Reed land on 1923-01-27 | data/every-heir.rl (relate-db, read-only), holdings query on 1923-01-27 |
| `reed.smallest_share` | 1/40 | MEASURED | the smallest share of the Reed land | data/every-heir.rl (relate-db, read-only), holdings query on 1923-01-27 |
| `reed.two_line_paths` | 2 | MEASURED | lines of descent behind it | data/every-heir.rl (relate-db, read-only), holdings query on 1923-01-27 |
| `reed.two_line_share` | 5/8 | MEASURED | the share of the one Reed owner whose share comes down two lines | data/every-heir.rl (relate-db, read-only), holdings query on 1923-01-27 |
| `relate.capability_families` | 11 | MEASURED | of the 24 Relate capability families, the ones the judged path uses | uv run python scripts/relate_footprint.py |
| `rules.eras` | 6 | MEASURED | Georgia rule eras in the rules file | rules/georgia.json, read by everyheir.rules.load_rules |
| `rules.eras_checked` | 3 | MEASURED | eras machine-verified against quoted statute text and checked by a person | rules/georgia.json, read by everyheir.rules.load_rules |
