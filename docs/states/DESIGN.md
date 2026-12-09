# One family, land in different states

1. Each tract has one state. Read a missing state as Georgia.
2. Give each state a graph with the family's people and links, and only that state's tracts.
3. Replay a death in each state where the person held or inherited land. Use the rule in force over the whole death date range.
4. Write each share with its jurisdiction, fraction, rule and statute quote.
5. Run the same holdings query on the tract's graph. A refusal in one state leaves the other states free to answer.

The state where the land sits supplies its inheritance law. This worksheet covers outright shares in land left without a will. It is not legal advice. [Fla. Stat. § 731.1055](https://www.flsenate.gov/Laws/Statutes/2026/731.1055) · [N.Y. EPTL § 3-5.1(b)(1)](https://www.nysenate.gov/legislation/laws/EPT/3-5.1)

## Why separate graphs

The published court checks identify their engine by hashing the Georgia Python files, ontology and top-level Cypher. The Georgia exports include that digest. The original code still builds those graphs. The state-aware loader and engine live in [src/everyheir/states](../../src/everyheir/states/).

Within one state a single death can settle several tracts. A later death enters the replay only after an original holding or an actual transfer gives that person a share in that state. The graph holds no transfer from another state that the holdings query could traverse. This also isolates date checks, path explanations and sums. Each path starts with the tract's original share and multiplies the fractions along its transfers. [Holdings query](../../cypher/holdings.cypher)

The state graphs use Relate 1.5.0 in memory. The engine extends the base ontology before applying its graph type and constraints. Reachability checks use `EXISTS { MATCH ANY SHORTEST ... }`. The graph commits a death only after its shares sum to one. Existing Georgia stores represent Georgia through the default.

## Enter a state fact

A court family file keeps the existing people, links, holdings and death order. The usual opinion-quote checks apply. Use the court's location evidence in the holding's `quote`. The [state-aware family loader](../../src/everyheir/states/families.py) checks the fields below.

| Field | Meaning |
| --- | --- |
| `holdings[].state` | Use `GA`, `FL`, `NY`, `NC`, `SC`, `TX`, `VA` or `AL`. All initial holders of the same tract must give the same state. |
| `holdings[].homestead` | For Florida, map a person's id to whether this tract was **that person's homestead at their death**. Missing means unknown. An answer about the first holder says nothing about a later heir. |
| `holdings[].homestead_evidence` | For each homestead answer in a court file, give a list of verbatim quotes from that opinion. |
| `people[].descendants_complete` | True means the record lists all of this person's lineal descendants, including descendants through a deceased child. An absent or false answer stops settlement outside Georgia. In a court file, cite the opinion under `evidence.descendants_complete`. |
| `people[].special_rights_resolved` | For a North Carolina death with a surviving spouse, true means the estate record establishes that the ordinary intestate land fractions apply. Check the elective share, elective life estate and any equitable distribution award. South Carolina also requires this confirmation for every death the worksheet can settle, even without a surviving spouse. Check title and any estate right that could affect the ordinary outright shares of any South Carolina tract in that estate. Missing or false stops settlement. In a court file, cite the opinion under `evidence.special_rights_resolved`. |
| `people[].alabama_parents_complete` | True means the estate record accounts for every parent eligible to inherit from this person. Enter the links and the parents' life dates. Alabama checks this when a spouse survives without surviving issue. In a court file, cite the opinion under `evidence.alabama_parents_complete`. |
| `people[].alabama_survival_confirmed` | True means the estate record confirms that the spouse, issue and parents relied on as survivors met Alabama's five-day rule. This includes any issue whose survival determines the spouse's share. Enter their life dates too. In a court file, cite the opinion under `evidence.alabama_survival_confirmed`. |

Florida's spouse rule asks about both spouses' descendants. A marriage link alone cannot establish that a child is shared. The engine checks the child links and the recorded completeness of the descendant lists before choosing a spouse-with-descendants clause. A known or possible homestead blocks that death's Florida settlement, including other Florida tracts the person held. Each Florida transfer would otherwise apply the same fraction to all of them.

New York pools the unused shares at each generation. Florida follows each child's branch separately. The examples below include one family where those methods produce different grandchildren's shares.

North Carolina pools the unused shares at each generation. Its spouse's land fraction depends on how many children survived or left surviving descendants. The worksheet stops when the next eligible class depends on parent facts. It treats a known or possible elective life estate or other adjustment to the ordinary spouse's share as unresolved.

South Carolina begins at the nearest degree with a surviving heir. A deceased heir's share goes down that heir's branch. A spouse takes the whole intestate interest without surviving descendants and half with surviving descendants. The other half goes to the descendants. The worksheet stops when the next class requires parent facts or when the record cannot confirm survival or the ordinary outright shares.

Texas divides the recorded land interest among descendants when no spouse survives. It starts with the nearest degree with a surviving descendant. A deceased heir's share stays in that heir's branch. Texas requires `special_rights_resolved: true` even when no spouse survives. The estate record must establish the decedent's outright title and confirm that no homestead right, allowance, advancement, election or other adjustment affects any Texas tract in the estate. The worksheet stops for a surviving spouse, unconfirmed 120-hour survival or an heir class outside the rule.

Virginia gives the surviving spouse all of the recorded land interest if every qualifying descendant of the person who died is also a descendant of the spouse. Otherwise, the spouse takes one third and the descendants share two thirds. The worksheet starts the descendants' split at the nearest degree with a survivor. Each share assigned to a deceased person's line stays in that line. A parent link proves shared descent. To treat a missing link as nonshared descent, the worksheet needs a confirmed full list of the spouse's descendants. It requires `special_rights_resolved: true` for each Virginia death. Check title and any community property, allowance, election, family residence right or advancement that could change the outright land shares.

Alabama splits the land among surviving descendants when no spouse survives. It starts at the nearest degree with a survivor and splits each deceased heir's part within that heir's line. A spouse takes all if the record confirms that no issue or eligible parent survived. The spouse takes half if a surviving descendant of the holder is outside the spouse's confirmed line. The worksheet stops when the spouse's share depends on estate value or the next heir class is outside its scope.

Alabama requires `special_rights_resolved: true` for each estate it settles. The estate record must establish outright title, eligible heirs and ordinary fractions for every Alabama tract. Check whether any life estate, property classification, homestead, allowance, election, advancement or multistate cap affects those shares. The worksheet requires the five-day confirmation because the family dates alone do not establish the count of legal holidays. It also checks that the recorded dates span at least five weekdays.

## Run a worksheet

From the repository root, use an existing family id, a sourced court family file, or a named worked example. The file name of a sourced court family must match its id.

```sh
uv run everyheir holdings --family reed-v-norman --asof 1920-12-31
uv run everyheir holdings --worked-example ga-fl-shared-child --asof 2024-12-31 --development
uv run everyheir holdings --worked-example ny-spouse-and-issue --asof 2024-12-31 --development
uv run everyheir holdings --worked-example sc-branch-representation --asof 2026-12-01 --development
uv run everyheir holdings --worked-example tx-branch-representation --asof 2026-12-01 --development
uv run everyheir holdings --worked-example va-mixed-children --asof 2026-12-01 --development
uv run everyheir holdings --worked-example al-spouse-and-nonshared-issue --asof 2026-12-01 --development
```

Use `--family-file PATH` in place of `--family ID` to read a sourced family outside the court set. Each state report names its tracts, each death's rule, and the statute line and URL behind each share. A mixed-state report can contain owners in one state and a refusal in another. Exit 4 (family or arithmetic error) takes precedence over 1 (unsettled death), then 3 (unclear date), then 0 (owners). A date before the earliest family record is still exit 5.

The [worked examples](../../vectors/states.json) are hand calculations for testing. All statute quotes, source links and retrieval dates are in [Statutes used for the state examples](STATUTES.md). The [refusal catalog](../refusals.md) lists the reason and next step for each stop.

## Release and phase 2

The Florida and New York eras have machine-checked quotes and a person check recorded on December 8, 2026, after each quote matched the live official page word for word. Release uses them. An era with no recorded check is refused on the release path, and development prints the pending check beside each settlement. A recorded check must cover all quotes and bind to the current rule digest. The released Georgia court data and its judge-facing evidence still describe Georgia.

Before porting the worksheet to the web and phones:

- Where will a person enter the state's code and cite the record for each tract?
- How should the form collect homestead status for each later holder and record what is known about each spouse's descendants?
- How should one view show a known share beside a refusal on another tract? Splitting ordinary Florida land from homestead in the same estate needs tract-level transfer scope.
- Which state rules and person-check records will ship inside an offline store? How will clients identify and refresh that version?
