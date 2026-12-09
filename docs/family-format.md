# Family file format

A family file holds one court opinion's family: the people, how they are related, when they
died, what the widow elected, and which land they held. The engine replays each death under the
Georgia rule in force that day. `check-opinions` then compares the result with the court's
figures.

One file per opinion, at `families/<id>.json`. `src/everyheir/families.py` checks each key,
id, date and quote below, and that each link names people in the file, when a file loads. If one check fails, the whole file is refused.
A rule about what happens when a death settles is the engine's, and it refuses the death then.
A test keeps this page and the loader's key lists in step.

## The opinion must be in the repo first

Every fact quotes the opinion word for word. Before you write the family file:

1. Add the opinion to `sources/manifest.json` as a whole source. Copy the entry for
   `cap-ga-157-183` (Reed v. Norman) and change `id`, `title`, `url` (the Caselaw Access
   Project static JSON, `https://static.case.law/...json`) and `path`
   (`sources/cap/<reporter>-<volume>-<page>-<short-name>.json`). Keep `"kind": "court-opinion"`,
   `"store": "whole"`, `"span": "opinion"`, `"content_check": "json-casebody"` and the
   `license` line, and leave out `sha256` and `bytes`.
2. Run `uv run python -I scripts/fetch_sources.py`. It downloads the file, checks that it is a
   court opinion, and records its SHA-256 and size.

A quote matches when it appears in the opinion's text (head matter plus opinions) with only
whitespace changed. Copy scan errors as they are, for example "J. 0. Reed" for "J. C. Reed".
Do not fix them, do not join pieces with "...", and do not paraphrase. A quote that is not in
the text fails the load.

## Top level

| Key | Meaning |
|---|---|
| `id` | Lowercase words joined by hyphens. Must match the file name: `reed-v-norman` is `families/reed-v-norman.json`. |
| `title` | The case, for people: `Reed v. Norman (Ga. 1924)`. |
| `set` | `development` or `held-out`. |
| `seen_before_freeze` | `true` if the builder saw this case's figures before the held-out freeze, the rules hash in `rules/frozen.json`. A held-out family must say `false`. |
| `rules_sha256_at_encoding` | SHA-256 of `rules/georgia.json` when you wrote the file (`shasum -a 256 rules/georgia.json`). |
| `encoded_by` | Who wrote the file, by role: `builder session`, `held-out agent`. |
| `opinion` | An object: `source` is the opinion's id in `sources/manifest.json`; `cite` is its citation. |
| `people` | List of people. See below. |
| `children` | Rows with `child`, `parent` (person ids) and `quote`: one row per parent and child link. |
| `marriages` | Rows with `a`, `b` (person ids) and `quote`: marriages that could leave a surviving spouse. |
| `holdings` | Rows with `person`, `tract`, `tract_name`, `share` and `quote`: land held before the first death. `share` is `[numerator, denominator]`, `[1, 1]` for the whole tract. `tract` is an id; `tract_name` is how the opinion names the land. |
| `deaths` | Person ids whose estates are settled, earliest death first. List only estates that held the land. A listed death of someone who held no share then is skipped. |
| `simultaneous_deaths` | Optional. Rows with `people` (two person ids) and `quote`: the opinion's statement that there is no evidence which of the two died first. See Dates. |
| `expected` | The court's figures. Development families only. A held-out family has no `expected` key: its figures stay sealed (see the end of this page). |
| `note` | Optional. Anything a reader needs, in plain words. |

Every row in `people`, `children`, `marriages`, `holdings` and `expected` may also carry a
`note`. Unknown keys fail the load, so a typo cannot drop a fact.

## People

| Key | Meaning |
|---|---|
| `id` | Lowercase words joined by hyphens, unique in the file. |
| `name` | The real name, or a role such as `a son of Rachel Norman Reed by her first marriage`. |
| `named` | `true` for a real name, `false` for a role. |
| `sex` | `F`, `M` or `null`. Give it for every spouse: some eras cover widows only, and the engine refuses a spouse with no sex there (`spouse_not_covered`). |
| `born` | `[from, to]` dates, or `null` when the record does not say. |
| `born_by` | A date by which the record shows the person was born, or `null`. Used only for the naming rule. |
| `died` | `[from, to]` dates, or `null` when the person did not die in the record. |
| `alive_on` | A date the record shows the person alive, or `null`. Say how the record shows it in `note`. |
| `spouse_election` | On the husband's entry: the election his widow made in his estate. `child_part`, `dower`, `none` or `null`. The loader refuses it on anyone whose death isn't listed in `deaths`. |
| `evidence` | Quotes for each fact given, as `{"fact": ["quote", ...]}`. |

**Real names.** A real name is allowed only when the record places the person's birth on or
before 1905-12-31 (`born` or `born_by`) or their death on or before 1945-12-31. Anyone else
gets a role (`named: false`), so no one who could still be alive is named. For a person
entered by role, pick quotes that do not contain their name.

**Evidence.** Each of `sex`, `born`, `born_by`, `died`, `alive_on` and `spouse_election` that is
not `null` needs at least one quote under `evidence`, keyed by the fact's name. One quote may
support several facts.

## Dates

- `born` and `died` take a date at the precision the opinion gives, and cover all of it:
  `"1920-05-03"` is that day, `"1920-05"` is May 1920, `"1920"` is the whole year.
- A range `[from, to]` includes both ends and runs from the first day of `from` to the last
  day of `to`: "1898 or 1899" is `["1898", "1899"]`, the same as
  `["1898-01-01", "1899-12-31"]`. Do not narrow a range past what the text says.
- When the opinion places a death or birth only before or after an event it dates, write
  `{"after": "<date>"}`, `{"before": "<date>"}` or both (the keys `after` and `before`), and
  quote the event in `evidence`. Both bounds leave out the event's own date: `{"before": "1924-03-01"}` ends on 1924-02-29,
  and `{"after": "1920"}` starts on 1921-01-01. A missing side is open (stored as 0001-01-01
  or 9999-12-31), so a death bounded on one side is refused: its range crosses rule eras
  (`era_span`) or reaches past them (`no_era`). A real name needs a birth by 1905 or a death
  by 1945 in the record, and a death with no `before` bound counts as neither.
- `born_by` and `alive_on` are single days, written `YYYY-MM-DD`.
- A death whose range crosses the start of a new rule era is refused as `era_span`: the
  engine does not guess which era's rule applies.
- Survival: the engine counts a person as surviving a death only when the record places them
  alive, or dead, on a day after the latest possible date of that death, by their `died` start
  or their `alive_on` (either one is enough, so an `alive_on` narrows a broad `died` range).
  There is no margin: Georgia's 120-hour clause (O.C.G.A. 53-2-1(b)(1)) is about a child born
  after the death surviving birth, not one death after another. If the dates overlap or fall
  on the same day, the death is refused as `survivorship_unclear`. Give an `alive_on` that the
  record supports, such as the date of the judgment in a suit where the person is a living
  party, and say so in `note`.
- Simultaneous deaths: when the opinion says there is no evidence which of two people died
  first, add a row to `simultaneous_deaths` with that quote. For deaths from 1998-01-01 the
  engine applies O.C.G.A. 53-10-2: in each person's estate the other is treated as dying first,
  so the other takes nothing from it, and the result quotes the statute. The other then
  counts like any heir who died first. No
  older simultaneous-death rule has been read, so before 1998 the death is refused as
  `simultaneous_death_rule_unread`. The loader refuses a pair whose dates already show which
  person died first.
- Adoption is not modeled: every child link is treated as a birth child. Georgia counted
  adopted children as children only from 1969-07-01 (Ga. L. 1969, p. 927), so do not encode
  a family whose opinion says a child was adopted.
- A child whose birth is not recorded is treated as born before the death, and the result
  says so. A child born after a death is refused (`posthumous_child`, `born_after`). A birth
  range that overlaps the death is refused (`birth_unclear`).

## The widow's election

Before July 1, 1969, a widow chose between a child's part of her husband's estate and dower.
The engine needs the record's answer. Put it on the husband's entry, because she makes the
election in his estate; a woman widowed twice makes a separate election in each estate. The
loader refuses `spouse_election` on anyone whose death is not in `deaths`.

| Value | When |
|---|---|
| `child_part` | The record shows she elected a child's part (a filing, a declaration, or a jury finding). |
| `dower` | The record shows she took dower. She has no share of the fee. |
| `none` | The record shows she made no election of a child's part. She has no share of the fee. |
| `null` | The record does not say. The death is refused as `election_unknown`. |

Never fill in `child_part` because it seems likely. An unknown election must stay `null`.

## Expected figures (development families)

Each row is one figure the opinion states.

| Key | Meaning |
|---|---|
| `tract` | The tract id from `holdings`. |
| `as_of` | The date the figure describes, after the deaths it depends on. |
| `owners` | Person ids. With more than one owner, `share` is their total. |
| `share` | `[numerator, denominator]`. |
| `figure_kind` | Who produced the figure. See below. |
| `quote` | The sentence that states the figure, word for word. |
| `death` | Only for `left_open`: the death whose shares the court could not fix. |

| `figure_kind` | Meaning |
|---|---|
| `court` | The court's own figure, in its decision or in an instruction it upheld. |
| `claim_upheld` | A party claimed it, and the judgment for that party was affirmed. |
| `claim` | A party claimed it. The court did not decide it. |
| `narrative` | The court's statement of the facts, not a decision. |
| `left_open` | The court said it could not fix the shares. Give `death`, no `owners` or `share`. |

## What the engine refuses

A refusal is a result, not an error: the engine never guesses. These codes can appear in
`check-opinions` output for a family:

- `no_death_date`, `no_era`, `era_span` (the death range crosses a rule change),
  `unverified_era`, `not_person_checked`, and the name of a gap era's code, such as
  `rule_date_disputed`.
- `survivorship_unclear`, `two_spouses`, `two_lines_of_descent`, `posthumous_child`,
  `born_after`, `birth_unclear`.
- `simultaneous_death_rule_unread` (a simultaneous death before 1998), and
  `unverified_survivorship_rule`.
- `descent_too_deep`: someone in the family sits more than 30 generations below the
  decedent, or, when the engine looks for more distant heirs, more than 30 generations up to an
  ancestor or 30 down from one. The reads follow 30 generations, so the engine refuses the death
  rather than leave someone out.
- `chain_too_deep`: settling the death would pass a share through more than 30 deaths in a
  row from its first holder. The holdings reads follow 30 steps, so the engine refuses the
  death rather than let a read cut a path short.
- `no_heirs_in_scope` (no spouse, descendant or other relative in the record survived. For a
  death before 1998 the rules here cover only a spouse and descendants),
  `all_children_predeceased`.
- `spouse_not_covered` (for example a widower in an era whose rule covers widows only),
  `election_unknown`, `shares_count_unsettled` (the era lists the number of child lines at
  which its "unless the shares exceed" rule reads two ways, and the widow shares),
  `shares_do_not_sum`.

## Held-out families

A held-out family is written by someone the builder never talks to about the case.

1. Write the family file with facts only: `"set": "held-out"`, `"seen_before_freeze": false`,
   and no `expected` key.
2. Put the figures in one answers file outside this repository:
   `{"families": {"<family id>": [<expected rows, in the format above>]}}`.
3. Give the builder only the answers file's SHA-256 and each family file's SHA-256. The
   builder commits them to `families/held-out-answers.sha256` and
   `families/held-out-families.sha256` (one `<sha256>  <file name>` line per family) before
   running `check-opinions`.
4. The builder seals: `everyheir check-opinions --seal --engine <engine sha256>`. It refuses,
   and writes nothing, unless the mode is release, the family files match their committed
   digests, the rules match the held-out freeze in `rules/frozen.json` and every family was
   encoded under them, the engine digest is the one named, and no answers file is present.
   Then it writes the predictions to `results/held-out-sealed.json`, which is committed
   before step 5.
5. The answers file is added to the repository. Its SHA-256 must match the committed hash,
   then the figures are compared. A family counts toward the held-out numbers only if its
   comparison is blind: the engine, rules, mode, family file and predictions all still match
   the sealed record. Otherwise it is labelled "rerun, not blind", kept out of the held-out
   counts, and the sealed record is never rewritten. Development families are counted apart.

`rules/frozen.json` keeps the rules hash the held-out seal used, and it never changes.
Today's rules hash is in `rules/current.json`, with the reason for each change since the
seal, and `check-opinions` checks the rules against that one.

## Start your own family from the rules-only store

`data/rules-only.rl` holds the ontology, every rule era, the survivorship rule and every quote,
and no family. To enter a family that isn't from a court opinion, copy it, open the copy for
writing, and make the calls below in order. Nothing here is a family file, so no quotes are
needed. `vectors/from-empty.json` makes these calls for a family with role names only and
records what each one gives, including 3 calls the engine refuses, then a `settle_all` run that
settles the rest in date order and stops at its first refusal. It's a test fixture, not
evidence.

### What settle needs

Settle can answer only when the store holds these facts. Each one is one field to ask for.

1. The first holder: the person who held the land before the first death.
2. The tract: its name, and the first holder's share of it (`1/1` for the whole tract).
3. The decedent's date of death, as one day or a range.
4. For each heir, survival evidence: a date they were known to be alive after the decedent
   died, or the date they died.
5. For each child link, a yes to the question in Before each child link (required).

Then the links that make someone an heir: each child to each parent, and each marriage that
could leave a surviving spouse, with the spouse's sex. A death before April 8, 1968 with a widow
and a surviving child line also needs her election (see The widow's election). Without it the
death is refused as `election_unknown`. A widow with no descendants takes the whole estate
without one. A death from April 8, 1968 through June 30, 1969 is refused as
`rule_date_disputed`, whatever the family.

### Call order

Each call runs these Cypher files, and the engine can refuse it with these codes. A refused
call leaves the store as it was. Each entry call (steps 1 to 5) checks `settled_count.cypher`
first, because facts can't change once a death is settled (`facts_frozen`). After that, a change
is an edit.

| Step | Call | Cypher files | Refused with |
|---|---|---|---|
| 1 | `add_person`: the decedent, with the death date or range | `add_person.cypher` | `bad_date_range`, `bad_value`, `duplicate_person`, `facts_frozen` |
| 2 | `add_holding`: the first holder and the tract | `count_people.cypher`, `tract_holders.cypher`, `add_holding.cypher` | `bad_value`, `duplicate_holding`, `facts_frozen`, `tract_over_one`, `unknown_person` |
| 3 | `add_person`: each spouse, child and grandchild, with survival evidence | `add_person.cypher` | `bad_date_range`, `bad_value`, `duplicate_person`, `facts_frozen` |
| 4 | `add_marriage`: each marriage | `count_people.cypher`, `guard_add_marriage.cypher`, `loop_path.cypher` on refusal, `add_marriage.cypher` | `bad_value`, `facts_frozen`, `married_in_line`, `unknown_person` |
| 5 | `add_child`: each child to each parent | `guard_add_child.cypher`, `loop_path.cypher` or `married_link_path.cypher` on refusal, `add_child.cypher` | `already_linked`, `child_born_before_parent`, `cycle`, `facts_frozen`, `married_in_line`, `unknown_person` |
| 6 | `settle`: each death, earliest first (deaths with the same date range by name, then id) | the settle reads | any code `docs/refusals.json` lists for settle |
| 7 | `holdings`: the owners of a tract on a date | `holdings.cypher`, `holdings_unclear.cypher`, `held_total.cypher` | none: it reads only |

The holdings read refuses only when a share doesn't fit in 64 bits
(`share_arithmetic_out_of_range`). It also returns the people whose death range in the tract's
chain includes the date, other than the range's last day, and the CLI, the entry tools and the
apps report that as `as_of_unclear`.

The `forget_election` edit clears the widow's election recorded for a death. Only the web page
sends this edit.

### Before each child link (required)

A family has no field for an adoption, a birth outside the marriage, or a child who killed the
parent, and each one can change who inherits. So before every `add_child`, the client asks one
question, yes or no:

> Is <child> a birth child able to inherit from <parent>: not adopted out, not born outside the marriage without proof, not the parent's killer?

If the answer is no, the client doesn't call `add_child` for that link, so no share passes to
the child through that parent. The apps won't save a row answered no. They show `child_not_eligible`,
which says the child isn't counted and to remove the row, or answer yes, to work out the shares.
If the person doesn't know, or doesn't answer, the client stops with `inheritance_unconfirmed`.
Both codes' reasons and fixes are in `docs/refusals.json` (when: entry). The engine never raises
either code. It can't see these facts, so the question is the only check.

The eligibility question's words, "not born outside the marriage without proof", can lead a
family to answer no for a child born outside the marriage who's linked to the mother, though Georgia
lets that child inherit from the mother. That rule, from HB 327 (2025,
effective July 1, 2025), is quoted but isn't applied, and its text for earlier deaths isn't
encoded. It's quoted in the rule era for deaths from July 1, 2022.

A settled death then says what it assumed: one line for each child link a share passes
through, "<child> is treated as a birth child able to inherit from <parent>: not adopted out,
not born outside the marriage without proof, not the parent's killer, as entered." Every
holdings read says "no sale or gift by an heir is recorded, and deeds are not read".

## The page's saved family file

Start your own family on the web page can save the typed family as `every-heir-family.json` and
open it again. It's a different file from the family files above. It holds one person's form,
not an opinion's record, and no Python code reads it. `web/src/ui/family-file.ts` reads and
writes it, and refuses any field this table doesn't name.

| Field | What it holds |
|---|---|
| `format`, `version` | `"every-heir-family"` and `1`. |
| `holder`, `tract`, `share` | The first holder's name, the tract's name, and the share as a fraction such as `1/1`. |
| `death` | The first holder's death: one date, or two dates joined with ` to `. |
| `heirs` | One row per heir: `name`, `evidence` (`alive` or `died`), `day` and, for `died` only, an optional `died_to`. |
| `marriages` | `spouse`, the heir's row number counting from 1, `sex`, `F` or `M`, and an optional `partner`: the row number of the heir the spouse married. |
| `children` | `child` and `parent` each hold an heir row number or `"first-holder"`. `eligible` holds `""`, `"yes"` or `"no"`. |
| `stateLand` | Optional facts for state land. In `people`, `person: 0` refers to the first holder. `born` holds a birth year or date when entered. |
| `electionAnswer` | The widow's election: `""`, `child_part`, `dower` or `none`. |
| `electionFor` | With an answer, the row numbers of the widows it was given for. |

`day` is a `YYYY-MM-DD` date: the day the heir was known to be alive, or the day they died. When
the record gives only a range for a death, `day` is its first day and `died_to` its last, so the
range survives a save and an open. `died_to` is a `YYYY-MM-DD` date on or after `day`. Without
it the death was on `day` exactly, so a file saved before `died_to` existed opens the same. A
`died_to` before `day` refuses the file with "Heir N's death range must start with the earlier
date." A file opens its election answer only when `electionFor` names the first holder's widows as the
family shows them, so an answer never passes to a widow nobody asked about. A file without
`electionFor`, as every file saved before December 4, 2026 is, opens with the election unanswered.
A marriage without `partner` is to the first holder, so a file saved before `partner` existed
opens the same. A `partner` equal to `spouse` refuses the file with "Marriage N needs two
different people." `web/tests/fixtures/family-file-roundtrip.json` is the court example saved this way,
written from the Reed export by `web/tests/fixtures/family-file-roundtrip.py`: Rachel Norman Reed
died in 1920 with the day unknown.
