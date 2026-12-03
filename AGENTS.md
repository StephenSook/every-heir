# Ask the Every Heir store

This file is for an agent that reads the committed store and reports a share. To build or test the code, see [README.md](README.md).

## Store

`data/every-heir.rl` is one Relate 1.5.0 file. Open it read-only. Every Heir covers Georgia only. This is not legal advice.

## Schema

- `Person` records a family member and known life dates.
- `Tract` records a piece of land. Its id identifies it in a query.
- `Rule` records a period when a Georgia inheritance rule was in force.
- `Quote` records a statute line and its source.
- `CHILD_OF` goes from a child to a parent. `MARRIED` links spouses.
- `DIED_WITH` links people whose death order is unknown.
- `HELD` goes from an original holder to the land. Its num and den give the original share.
- `PASSED_TO` goes from the person who died to an heir. Its num and den give the share passed.
- `SETTLED_UNDER` links a settled death to its rule. `QUOTES` links a rule to its statute lines.
- In both share relationships, num is the numerator and den is the denominator. Both are exact integers.

## Holdings

Run the text of [cypher/holdings.cypher](cypher/holdings.cypher) from the repo root.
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

Call `read_cypher` with the query text in `statement`.
Set `parameters` to `{"tract": "reed-premises", "as_of": "1920-12-31"}` for this example.

## Refusals

When the engine or a row refuses, give the reason as written in [docs/refusals.md](docs/refusals.md). Do not guess a share.

## Report a share

Report the fraction the graph returns (`num/den`) with its statute line and source.
The raw rows give the fraction. For the example date, use this command to see the statute lines and sources.

```bash
uv run everyheir holdings --family reed-v-norman --asof 1920-12-31
```

Never compute, adjust or round a share. Never add shares across tracts or dates.
If the graph has no row, say so.
