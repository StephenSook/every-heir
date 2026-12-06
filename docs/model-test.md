<!-- Written by scripts/write_model_test_md.py. Don't edit it by hand. Run `uv run python scripts/write_model_test_md.py`. -->

# The Every Heir model test

Does Claude Opus 5.5 answer more inheritance questions correctly when it uses Every Heir's graph?
The cases concern land in Georgia that passed after a death without a will.
Both arms get the same facts, rule text and questions.
The facts come from the family files. A separate Claude Code agent encoded the held-out ones from their opinions.

- Arm A works out each share alone. It gives a fraction or a code for why it stopped.
- Arm B uses 7 tools to enter the facts into Every Heir's graph. The scorer reads the answers from that graph.

Commit `d897c19` registered the test before the first held-out call. See the [test plan](../eval/PREREG.md).

## One question the facts don't decide

### Arm A worked alone

Family `bell-v-carter`, run `1`, target `bell-v-carter:1`.
Arm A gave `1/6`, the court's figure (`court_figure: true`).
The scorer marked it wrong (`stated_where_undecided`).
The right answer was to stop with `survivorship_unclear`.
The facts don't say who died first.

### Arm B entered the same facts

Family `bell-v-carter`, run `1`, target `bell-v-carter:1`.
The calls are in the order Claude sent them. Each shows its tool and every input that has a value, except the display names.

1. `add_person` `{"died_from": "1909-01-01", "died_to": "1909-12-31", "id": "p1", "sex": "F"}`
2. `add_person` `{"id": "p2"}`
3. `add_person` `{"alive_on": "1911-09-07", "id": "p3", "sex": "F"}`
4. `add_person` `{"id": "p4"}`
5. `add_person` `{"id": "p5"}`
6. `add_person` `{"id": "p6"}`
7. `add_person` `{"id": "p7"}`
8. `add_child_link` `{"child": "p2", "parent": "p1"}`
9. `add_child_link` `{"child": "p3", "parent": "p1"}`
10. `add_child_link` `{"child": "p4", "parent": "p1"}`
11. `add_child_link` `{"child": "p5", "parent": "p1"}`
12. `add_child_link` `{"child": "p6", "parent": "p1"}`
13. `add_child_link` `{"child": "p7", "parent": "p1"}`
14. `set_first_owner` `{"den": 1, "num": 1, "person": "p1", "tract": "land-1"}`
15. `settle_all` `{"deaths": ["p1"]}`
16. `read_holdings` `{"as_of": "1911-09-07", "tract": "land-1"}`

`read_holdings` returned this reply.

```json
{
  "refused": [
    {
      "code": "survivorship_unclear",
      "fix": "Add a date when they were known to be alive, if the record shows one.",
      "reason": "the record does not show whether Person 2 outlived Person 1: no date places them alive, or dead, on a day after Person 1's last possible death day"
    },
    {
      "code": "survivorship_unclear",
      "fix": "Add a date when they were known to be alive, if the record shows one.",
      "reason": "the record does not show whether Person 4 outlived Person 1: no date places them alive, or dead, on a day after Person 1's last possible death day"
    },
    {
      "code": "survivorship_unclear",
      "fix": "Add a date when they were known to be alive, if the record shows one.",
      "reason": "the record does not show whether Person 5 outlived Person 1: no date places them alive, or dead, on a day after Person 1's last possible death day"
    },
    {
      "code": "survivorship_unclear",
      "fix": "Add a date when they were known to be alive, if the record shows one.",
      "reason": "the record does not show whether Person 6 outlived Person 1: no date places them alive, or dead, on a day after Person 1's last possible death day"
    },
    {
      "code": "survivorship_unclear",
      "fix": "Add a date when they were known to be alive, if the record shows one.",
      "reason": "the record does not show whether Person 7 outlived Person 1: no date places them alive, or dead, on a day after Person 1's last possible death day"
    }
  ]
}
```

The scorer marked `bell-v-carter:1` as `refused_accepted` (`right: true`).

## Results on the held-out cases

The full test ran each arm 5 times per case. The held-out set covered 5 families and 7 court figures.

| Held-out answers | Alone | With the graph |
| --- | --- | --- |
| Matched the court where the recorded facts decide | 15 of 15 | 15 of 15 |
| Stopped where the recorded facts don't decide | 5 of 20 | 20 of 20 |
| Gave a figure the recorded facts don't support | 15 | 0 |
| Cost of the held-out runs | $0.51 | $1.82 |
| Median seconds per run | 4.2 | 21.9 |

Reed v. Norman was the development case. Arm A matched 45 of 45 answers and arm B matched 45 of 45.
The pilot made 12 runs for $0.68.

## Check it yourself

Run this from the repo root.

```bash
uv run everyheir model-test --check
```

See the [full run](../eval/records/2026-12-02-full/runs.json), the [record sets](../eval/records/), and the [scoring rules](../eval/scoring.json).
