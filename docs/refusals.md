# Refusals

The Georgia worksheet has 54 refusal codes. The Python worksheet has 19 additional codes for land outside Georgia.

`scripts/write_refusals_md.py` builds this page from `docs/refusals.json` and `src/everyheir/states/refusals.py`. Not legal advice.

A death is checked in steps. A missing death date, a problem with its rule era, or a family deeper than 30 generations is reported first and alone. The reasons about the heirs show once that is fixed.

## When the app checks its data

| Code | Why | What to do |
| --- | --- | --- |
| `store_not_verified` | The family data that came with the app couldn't be checked against the manifest it shipped with, so the app won't use it. | Delete the app, install it again, and open it. |

## While you enter the family

| Code | Why | What to do |
| --- | --- | --- |
| `already_linked` | This child is already linked to this parent. | Enter each child link once. |
| `bad_date_range` | A date range ends before it starts. | Put the earlier date first. |
| `bad_value` | A value is not in the form the engine takes. | Check this entry's format. |
| `child_born_before_parent` | The child's birth dates end before the parent's begin. | Check both birth dates. |
| `child_not_eligible` | You answered No, so this child isn't counted in the shares. | Remove this child's row to work out the shares without them, or answer Yes if they can inherit from this parent. |
| `cycle` | This link would make a person their own ancestor. | Check which person is the parent. |
| `deaths_ordered` | The dates already show who died first, so the two deaths are not simultaneous. | Remove the simultaneous-death entry, or check the death dates. |
| `duplicate_holding` | This person already holds this tract. | Enter each holding once. |
| `duplicate_person` | A person with this id is already entered. | Use a new id, or edit the person already entered. |
| `facts_frozen` | Shares are already worked out, so this needs to be an edit. | An edit replays every worked-out death. |
| `inheritance_unconfirmed` | This person isn't confirmed as able to inherit from this parent. | Link them only if they're a birth child of this parent, not adopted out, not born outside the marriage without proof, and not the parent's killer. The engine can't check these facts, so it doesn't work out shares through this link. |
| `married_in_line` | This would marry a person to their own ancestor or descendant. | Check the marriage and the parent links in the record. |
| `tract_over_one` | This tract would be held as more than one whole. | Check the shares entered for this tract. |
| `unknown_person` | A link names someone who has not been entered. | Add the person first. |

## When a death is settled

| Code | Why | What to do |
| --- | --- | --- |
| `all_children_predeceased` | Every child died before this person and no spouse survived. The rule for that case, where the nearest relatives take, is not built yet. | Nothing you can add changes this. The engine stops here instead of guessing. |
| `already_settled` | This death's shares are already worked out. | Edit the fact you want to change. The engine replays every death it already worked out. |
| `birth_unclear` | A descendant's birth dates overlap the death, so the record does not show whether they were born before it. | Narrow the birth dates if the record supports it. The engine will not guess. |
| `born_after` | A grandchild, a later descendant or another relative was born after this person died. That case is not built yet, so the engine does not settle this death. | Check the birth date. |
| `chain_too_deep` | A share would pass through more than 30 deaths in a row, more than the engine follows. | Nothing you can add changes this. The engine stops rather than cut a share's path short. |
| `descent_too_deep` | Someone sits more than 30 generations from this person, below them or above them and down, more than the engine follows. | Nothing you can add changes this. The engine stops rather than leave someone out. |
| `election_unknown` | The record does not say whether the widow took dower or a child's part, and this era's rule depends on that choice. | Add the widow's election if the record states it. |
| `era_span` | The death dates cross the start of a new rule, so the engine cannot tell which rule applies. | Narrow the death dates if the record supports it. |
| `no_death_date` | This person has no recorded date of death. | Add a death date or range from the record. |
| `no_era` | No rule has been entered for a death on these dates. | Nothing you can add changes this. This period is not covered yet. |
| `no_heirs_in_scope` | No spouse, descendant or other relative in the record survived. For a death before 1998 the rules here cover only a spouse and descendants. | For a death from 1998 on, add any relative the record shows survived, with the family links to them. For an earlier death nothing you can add changes this. |
| `no_living_descendants` | No descendant is shown living, so the equal-split comparison has no one to split among. | Add a date when they were known to be alive, if the record shows one. |
| `not_person_checked` | This rule's quotes have no recorded check yet, so results do not use it. | Nothing you can add changes this. The rule's quotes have to be checked first. |
| `posthumous_child` | A child was born after this person died. From 1998 on such a child counts when the record shows the birth before the ten-month anniversary of the death and the child alive at least seven days after the birth, the engine's test for 120 hours of life. For an earlier death that case is not built yet. | Check the child's birth date, and add a day the child was known to be alive. |
| `rule_date_disputed` | The start date of this rule is disputed: the 1968 act has no effective date, and Seymour v. Presley (1977) applies the old rule to deaths before July 1, 1969. | Nothing you can add changes this. The engine does not settle deaths in this period. |
| `share_arithmetic_out_of_range` | A share's numbers grew too large to work out exactly. | Nothing you can add changes this. The engine stops rather than round. |
| `share_out_of_bounds` | A worked-out share is not above 0 and at most 1, so the rule's values cannot be right. | Nothing you can add changes this. The rule needs fixing. |
| `shares_count_unsettled` | The law is not settled on whether the spouse counts as one of the shares here, and the two readings give different shares. | Nothing you can add changes this. The engine will not pick a reading. |
| `shares_do_not_sum` | The shares for this death do not add up to exactly 1. | Nothing you can add changes this. This is the engine checking its own work. |
| `simultaneous_death_rule_unread` | No evidence shows who died first, and no rule for deaths in that order has been read for this date. | Nothing you can add changes this. A rule for this period has to be read first. |
| `spouse_born_after` | A spouse's recorded birth comes after this person died, so they can't have been married at the death. The engine does not settle it. | Check the spouse's birth date and the marriage. |
| `spouse_not_covered` | This era's rule covers widows only, and this spouse is not recorded as one. | Check the spouse's sex in the record. |
| `survivorship_unclear` | The record does not show whether someone outlived the person who died. | Add a date when they were known to be alive, if the record shows one. |
| `two_lines_of_descent` | Someone descends from this person, or from the relatives who would inherit, by more than one line. That case is not built yet. | Nothing you can add changes this. This case is not built yet. |
| `two_spouses` | More than one spouse survived. That case is not built yet. | Check the marriages in the record. |
| `unverified_era` | This rule isn't verified yet. Its quotes don't check against their source, or its statute wording hasn't been read. | Nothing you can add changes this. The rule has to check first. |
| `unverified_survivorship_rule` | This survivorship rule's quote does not check against its source. | Nothing you can add changes this. The rule has to check first. |

## When shares are read for a date

| Code | Why | What to do |
| --- | --- | --- |
| `as_of_unclear` | The record gives a range for when a person who held a share died. It does not show whether the share had passed by the date you asked about. | Ask about a date before the range or from its last day onward. |
| `owner_estate_unsettled` | An owner had died by the date you asked about. The shares from that death are still unsettled. | Settle that death before asking for shares on that date. |

## When the shares are checked against a court

| Code | Why | What to do |
| --- | --- | --- |
| `earlier_death_refused` | An earlier death in this family was refused, so this one was not replayed. | Fix the earlier death first. |

## When a model calls a tool

| Code | Why | What to do |
| --- | --- | --- |
| `already_married` | These two people are already entered as married. | Enter each marriage once. |
| `bad_arguments` | The tool's arguments don't match its schema: they aren't a JSON object, a field is missing or extra, or a value doesn't fit. | Use the tool schema from tools/list. |
| `hidden_characters` | The text holds a character that doesn't show, such as a zero-width space, a direction mark or a control character. | Enter the text again with only characters that show. |
| `instruction_like_text` | The text reads like an instruction to a model, not a name, id or date from the facts. | Enter only the name, id or date the facts give. |
| `settle_first` | The deaths are not settled yet, so the graph has no owners to read. | Enter every fact, then settle the deaths once. |
| `text_too_long` | The text is longer than any name, id, tract or date in the facts. | Enter only the name, id or date the facts give. |
| `tool_error` | The tool raised an error it didn't expect, so nothing it was asked to do can be trusted. | Start a new connection and enter the facts again. |
| `unknown_tool` | There is no tool by that name. | Use one of the tools listed. |
| `unknown_tract` | No first owner was entered for this tract, so there's no share of it to read. | Check the tract's id against the tracts you gave a first owner. To add a tract, start a new connection and enter the facts again. |

## Land outside Georgia

- **`al_descendants_unconfirmed`** The record does not establish whether the person who died has surviving issue outside the spouse's line. This decides whether Alabama uses a dollar amount or a fraction. Confirm the spouse's full list of descendants, the parent links and the survival facts.
- **`al_estate_value_required`** Alabama gives the spouse a dollar amount plus part of the balance in this case. The record gives no estate valuation or allocation to this land. Check the estate valuation and distribution with an Alabama probate lawyer.
- **`al_ordinary_shares_unconfirmed`** The record does not establish ordinary outright shares for this Alabama land. Title, a homestead or other allowance, an election, an advancement, or the cap on a spouse's share across states can change what passes. Check the title and estate records for a life estate, property classification or other right or adjustment that affects the land.
- **`al_parents_unconfirmed`** Without surviving issue, an Alabama spouse's share depends on whether a parent survived. Identify every parent eligible to inherit and confirm whether each died first.
- **`fl_descendants_unconfirmed`** Florida gives the spouse different shares depending on which descendants each spouse has. Confirm whether either spouse has descendants who are not the other spouse's descendants.
- **`fl_homestead`** The tract was this person's Florida homestead. Special rules can give a spouse a life estate or a share as a tenant in common. Take the homestead records and any recorded election to a Florida probate lawyer.
- **`fl_homestead_unknown`** The record does not say whether this Florida tract was this person's homestead. Record whether the tract was this person's homestead at death.
- **`ny_estate_value_required`** A New York spouse who survives with issue takes $50,000 and one half of the residue. The record gives no net estate value or allocation to this land. Take the estate valuation and distribution records to a New York probate lawyer.
- **`sc_ordinary_shares_unconfirmed`** The record does not establish ordinary outright shares for this South Carolina land. Title, exempt property, an election or another estate right can change what passes. Check the title and estate records for any life estate, exempt property claim, homestead right, election or other adjustment that affects the land.
- **`state_descendants_incomplete`** The record does not confirm that it includes all of this person's descendants. Confirm the complete list of descendants before working out the shares.
- **`state_era_unavailable`** The state's dated rules do not cover the full range of this death. Check the death date. For an uncovered date, obtain the law in force in that state.
- **`state_heir_class_unmodeled`** The record calls for a class of heirs outside the rules this worksheet covers. Review this state's statute for that class of heirs.
- **`state_special_rights_unresolved`** The record does not establish that the tract passes under the ordinary outright shares. A statutory election, allowance or other special right may change what passes. Check the estate record for any election, life estate, allowance or other right that affects this tract.
- **`state_survivorship_unconfirmed`** The record does not establish survival under this state's rules for these deaths. Check the dates and times of death and the state's survival requirement.
- **`tx_life_estate_possible`** A surviving spouse and descendants can take a life estate and remainder in separate land. Community land follows a different rule. Check the land's classification and any life estate and remainder in the estate record.
- **`tx_ordinary_shares_unconfirmed`** The record does not establish ordinary outright shares for this Texas land. A homestead right, allowance based on property value, advancement, election or other estate right can change what passes. Check the title, appraisement and estate records for rights or adjustments that affect the land.
- **`tx_property_class_required`** A surviving spouse's Texas land share depends on whether the land is community or separate property and may depend on surviving relatives. Check the title and estate records for the land's classification and surviving relatives.
- **`va_descendants_unconfirmed`** The record does not establish whether a qualifying descendant of the person who died is outside the surviving spouse's line. That fact changes the Virginia spouse's share. Confirm the parent links, the spouse's full descendant list and the survival dates.
- **`va_ordinary_shares_unconfirmed`** The record does not establish outright intestate shares for this Virginia land. Title, community property, a family residence right, a life estate, an allowance, an election or an advancement may change what passes. Check the title and estate records for rights or adjustments that affect the land.

## Exit codes of everyheir holdings

Each verdict has its own exit code, so a script can tell them apart.

| Exit | Meaning |
| --- | --- |
| 0 | The command printed the owners (none when the family file records no holding). |
| 1 | A death on or before the date was refused: the record can't settle it. A refused death counts from the first day it could have happened, so this wins over 3. |
| 2 | The family id is unknown, or the arguments are invalid. |
| 3 | A death's date range includes the date (as_of_unclear), so no owners print. |
| 4 | The family file can't be used: it can't be read or doesn't parse, the loader refused it, a fact in it can't be entered, or a share along a path to an owner on the date doesn't fit in 64 bits. A share too small to write when a death settles refuses that death, so it is 1. |
| 5 | The date is before the family file's earliest record. |
