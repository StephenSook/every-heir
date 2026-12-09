# Ask the Every Heir store

This file is for an agent that reads the committed store and reports a share. To build or test the code, see [README.md](README.md).

## Store

`data/every-heir.rl` is one Relate 1.5.0 file. Open it read-only. The store and the entry tools below cover Georgia only. This is not legal advice.

## Schema

- `Person` records a family member and known life dates.
- `Tract` records a piece of land. Its id identifies it in a query.
- `Rule` records a period when a Georgia inheritance rule was in force.
- `SurvivorshipRule` records a rule for deaths whose order cannot be known, from its start date.
- `Quote` records a statute line and its source.
- `CHILD_OF` goes from a child to a parent. `MARRIED` links spouses.
- `DIED_WITH` links people whose death order is unknown.
- `HELD` goes from an original holder to the land. Its num and den give the original share.
- `PASSED_TO` goes from the person who died to an heir. Its num and den give the share passed.
- `SETTLED_UNDER` links a settled death to its rule. `QUOTES` links a rule to its statute lines.
- `STATED_BY` links a survivorship rule to the statute line that states this survivorship rule.
- In both share relationships, num is the numerator and den is the denominator. Both are exact integers.

## Holdings

First run the text of [cypher/holdings_unclear.cypher](cypher/holdings_unclear.cypher) the same way, with the same parameters.
It returns each person whose death date range includes `as_of`, from its first day up to the day before its last. The engine then treats that date as unclear, even when another fact, such as a day the person was known alive, shows the share hadn't passed yet.
If it returns a row, report `as_of_unclear` with that person's name, ask about a date before that death's range starts or on or after its last day, and don't report the holdings rows.
These queries don't know the family file's earliest record. For a date before it, `everyheir holdings` exits 5 and names the earliest date, so check an early date there first.

Then run the text of [cypher/holdings.cypher](cypher/holdings.cypher) from the repo root.
Set `tract` to a Tract id such as `reed-premises`. Set `as_of` to an ISO date string such as `"1920-12-31"`.

```bash
DO_NOT_TRACK=1 relate --database data/every-heir.rl --read-only --mode jsonl --max-rows 0 --param tract=reed-premises --param 'as_of="1920-12-31"' "$(cat cypher/holdings.cypher)"
```

For MCP, start the client from the repo root with this config.

```json
{
  "mcpServers": {
    "every-heir": {
      "command": "relate",
      "args": ["serve", "--mcp", "stdio", "--read-only", "--database", "data/every-heir.rl"],
      "env": {"DO_NOT_TRACK": "1"}
    }
  }
}
```

Call `read_cypher` with the query text in `statement`: first `cypher/holdings_unclear.cypher`, then `cypher/holdings.cypher`.
Set `parameters` to `{"tract": "reed-premises", "as_of": "1920-12-31"}` for this example.

## Refusals

A refusal means the engine could not work out a share from the record.

## Exit codes

Read the exit code first. For an error in a query, `relate` with `--mode jsonl` also prints a JSON error: check its `code` and `retryable`. A usage error (exit 2) prints plain text only.

| Command | Exit | Meaning | What to do |
| --- | --- | --- | --- |
| `relate` | 0 | Success, even if there are no rows. | Report the rows. Say so if there are none. |
| `relate` | 1 | Fatal error, such as a missing store. | Check the store path and run from the repo root. Do not retry the same command. |
| `relate` | 2 | Usage error. | Fix the flag or argument. Do not retry the same command. |
| `relate` | 6 | Validation error, such as a write, a syntax error or a safe-mode refusal. | Do not retry. This store is read-only. Never send a write. Fix a syntax error before asking again. |
| `relate` | 7 | The query timed out. | Ask a narrower question or set a longer `--timeout`. Retry at most once. |
| `everyheir holdings` | 0 | Owners printed (none when the family file records no holding). | Report the rows. |
| `everyheir holdings` | 1 | No owners are printed. A death on or before the date was refused: the record can't settle it. A refused death counts from the first day it could have happened, so this wins over 3. | Report the refusal code and its fix from [docs/refusals.md](docs/refusals.md). Never guess a share. |
| `everyheir holdings` | 2 | Unknown family id or bad date. | For an unknown family id, use the list the command prints. Use `YYYY-MM-DD` for the date. |
| `everyheir holdings` | 3 | No owners are printed. A death's date range includes the date (`as_of_unclear`). | Ask about a date before that death's range starts or on or after its last day. Never guess a share. |
| `everyheir holdings` | 4 | The family file can't be used: it can't be read or doesn't parse, the loader refused it, a fact in it can't be entered, or a share along a path to an owner on the date doesn't fit in 64 bits. A share too small to write when a death settles refuses that death, so it is 1. | Report the message. Don't retry the same command. |
| `everyheir holdings` | 5 | The date is before the family file's earliest record. | Use the earliest date shown or a later date. |
| `everyheir law-search` | 0 | The lines with shares were printed, each with its source, its shares and its owners, then the other matching lines (none when no line holds the words). | Report the lines and owners. Say so if there are none. |
| `everyheir law-search` | 2 | The text holds no run of two or more letters or digits, Relate refused the words, or the arguments are bad. | Search for plain words, such as `wife`, and give a date as YYYY-MM-DD. |
| `everyheir law-search` | 3 | No owners are printed. A death's date range includes the date (`as_of_unclear`), whether or not a line or share was found. Any shares found still show. | Report any shares, and ask about a date outside that death's range for the owners. |
| `everyheir law-search` | 4 | The committed store or its family file can't be read, or Relate failed on the store. | Report the message. Don't retry the same command. |
| `everyheir law-search` | 5 | The date is before the family file's earliest record. | Use the earliest date shown or a later date. |
| `everyheir route` | 0 | Each owner was printed, with one shortest route to the first holder or a line saying no route of 30 links or fewer exists. | Report each route as written. |
| `everyheir route` | 2 | There's no such tract in the committed store, or the arguments are bad. | Use a tract the message lists, and give a date as YYYY-MM-DD. |
| `everyheir route` | 3 | No owners are printed. A death's date range includes the date (`as_of_unclear`). | Ask about a date outside that death's range. |
| `everyheir route` | 4 | The committed store or its family file can't be read, or Relate failed on the store. | Report the message. Don't retry the same command. |
| `everyheir route` | 5 | The date is before the family file's earliest record. | Use the earliest date shown or a later date. |

For a refusal such as `election_unknown`, report its code, reason and fix as written in [docs/refusals.md](docs/refusals.md). Never guess a share.

## Report a share

Report the fraction the graph returns (`num/den`) with its statute line and source.
The raw rows give the fraction. For the example date, use this command to see the statute lines and sources.

```bash
uv run everyheir holdings --family reed-v-norman --asof 1920-12-31
```

For a family you enter with the entry tools (below), **read_holdings** gives each owner's id, name and share, and whether their own estate is unsettled. It gives no statute line or source. **settle_all** gives each settled death's rule era. Report the statute lines and sources from the section of [docs/law.md](docs/law.md) that starts with that era's id, and say the tools don't name which line each share rests on.

Never compute, adjust or round a share. Never add shares across tracts or dates.
If the graph has no row, say so.

## More questions

Three more read-only questions, each one statement in a file under `cypher/`. Run them the way the holdings query runs above, with the relate CLI or with `read_cypher`.

- **Which shares rest on a statute line.** Run [cypher/questions/law_walk.cypher](cypher/questions/law_walk.cypher) on `data/every-heir.rl` with `q` set to the words to find and `as_of` to a date. Send runs of two or more letters or digits, lowercased and joined by spaces. Each row is one statute line: `shares` lists the shares that cite it at deaths settled under its era, and `owners` lists each owner's part of their holding that came down through those shares. If `unclear` names anyone, report `as_of_unclear` and no owners. `uv run everyheir law-search wife --asof 2026-12-05` prints each line with shares, its source, shares and owners, and lists the other lines.
- **How the records link each owner to the first holder.** Run the unclear check above, and check an early date with `everyheir route` first, since these queries don't know the family file's earliest record. Then run [cypher/questions/owner_route.cypher](cypher/questions/owner_route.cypher) with `tract` and `as_of`. Each row's `steps` is one shortest route of recorded child and marriage links, and another route may be as short. An owner with no route of 30 links or fewer has no `steps`. Report the route as written, never as a legal relationship such as step or half blood, and never as the reason an owner holds a share. `uv run everyheir route --asof 2026-12-05` prints it.
- **What each opinion states.** [cypher/court/court_check.cypher](cypher/court/court_check.cypher) takes no parameters and runs on `data/court-families.rl`, which the MCP config above doesn't serve, so use the relate CLI with `--database data/court-families.rl`. Each row puts one figure an opinion states beside the engine's share for the same owners on the same date, with its verdict: matched, mismatched, or refused with a reason. A row's `decided` is true only for a figure the court decided (`figure_kind` court or claim_upheld). A claim or a narrative figure is what a party claimed or the opinion recounted, not a finding. Report the verdict with the figure's kind.

## Enter a family

Start `uv run everyheir mcp` from the repo root.

Everything you enter and every reply goes to your model provider as part of this conversation, and the provider may keep it. Before the person gives you real relatives' names, tell them so, and say they can enter the family in the web page or a phone app instead. The server keeps every call and its reply in memory until the connection ends, and writes none of it to disk.

1. Call **add_person** for each person.
2. Before each child link, ask the question in [Before each child link](docs/family-format.md#before-each-child-link-required). On a yes, call **add_child_link**. On a no, don't make that link, and say no share passes to the child through that parent. If the person doesn't know, report `inheritance_unconfirmed` and stop. Don't call **settle_all** or **read_holdings**, because that child could change every share. Give its reason and fix from [docs/refusals.md](docs/refusals.md).
3. Call **add_marriage** for each marriage.
4. Call **record_election** for each recorded election. No source quote backs it, so its reply, the **settle_all** entry for that death and every **read_holdings** that rests on it carry an **entered_by_caller** field. Tell the person the election is taken as they entered it.
5. Call **set_first_owner** for each original share.
6. Call **settle_all** once after you enter the facts, with `deaths` set to the id of every person you entered with a death, in the order they died. It settles only the deaths you list, and nothing tells you if one is missing. After a refused death it settles no more, so the order can decide which deaths settle. If the record doesn't show who died first, list them by the first day each death could have happened, and tell the person the order is a guess.
7. Call **read_holdings** with a tract and date.

A refusal in the tool's text reply has the form `{"refused": [{code, reason, fix}]}`.
Report the code, reason and fix as written. Never guess a fact or a share.

### What the entry tools don't do

The entry tools are fixed for the model test, so these limits stay. Work around each one.

- **settle_all** puts each death under `deaths`, with `settled` and `refused`. A refused death doesn't make the whole reply a refusal, so check every death's `refused` list and report it.
- **settle_all** settles only the deaths in its `deaths` list, and answers ok for a short list. A death you leave out isn't settled, so on a date after it **read_holdings** can show that person still holding their share, with **died_with_estate_unsettled** true, and nothing says the death wasn't listed. List every death, in the order they died.
- **settle_all** leaves out a death of someone who never held a share: not a first owner, and given nothing by any settled death. There was nothing to settle. After a refusal, though, it settles no more deaths: each death it hasn't reached comes back as `earlier_death_refused`, whether it held a share or not.
- After a death is refused, **read_holdings** refuses every date from the first day of that death's range, and a refused death with no date stops every date. Ask about an earlier date, or fix the refused death and enter the family again.
- The web page can answer such a date where these tools refuse it: it can show a person whose death was refused still holding their share, marked "estate not worked out". `everyheir holdings` and **read_holdings** list no owners for that date, so report their refusal, never an owner the web page shows.
- **read_holdings** doesn't check the earliest record you entered. Don't ask about a date before the earliest birth, death or day known alive that you entered, because the tool would answer as if the first owner held the land then.
