# What Every Heir doesn't do yet

The README's [Limits](../README.md#limits) names the seven that matter most when you try it. These are the rest. Not legal advice.

- In Alabama a parent counts only when entered with a child link. The engine reads parents by those links, so a parent listed only as an heir is treated as not there, and the form says so beside the parents question.
- Outside Georgia, no court case checks the shares yet. Each state's shares are checked against worked examples written from its statutes, in [vectors/states.json](../vectors/states.json).
- A family file's facts aren't machine-bound to their quotes. The court check and the sealed digests in `results/held-out-sealed.json` catch edits.
- At the exact count where a spouse's floor might apply (five child lines for deaths from January 1, 1863 through April 7, 1968 and from July 1, 1969 through June 30, 1985, four child lines for deaths from July 1, 1985 through December 31, 1997), the statute doesn't say whether the spouse's own share counts, so the engine refuses with `shares_count_unsettled`. Tolbert v. Murrell (Supreme Court of Georgia, 1984) and the General Assembly's summary of the 1985 act are leads to settle it.
- A fact carries the date something was true: a birth or death range, or a day someone was alive. No fact carries the date a court, a record or a relative reported it, so the engine answers who held a share on a date, not what anyone knew on that date.
- The descendant, relative and holdings reads follow every path through the family, one row per path. A real family stays small (a test settles all 121 deaths of a six-generation family in under 5 seconds), but a made-up graph full of repeated cousin marriages can grow exponentially.
- The page keeps an owner whose own death was refused, as an unsettled estate, and names the refusal. `everyheir holdings` refuses that date instead.
- A share that passes to a grandchild through a child who died first cites the descendants clause. The representation clause isn't quoted on its own yet.
- Death order is checked against each death's earliest date, not a day someone was known to be alive, so the engine can refuse an order the record proves.
- A day someone was seen alive doesn't place their birth. A relative whose birth range overlaps the death is refused as `birth_unclear` even when they were seen alive before it, because a sighting can contradict the family. A death before the decedent's does place them.
- A relative born after the death, other than the decedent's own child, is refused as `born_after`. No quote covers that case, and one conceived before the death may count.
- Dates carry no time zone, so every date is read on one clock. A child born after the death counts as living 120 hours when a day they were alive is seven or more days after the birth.
- A what-if settles every recorded death before its date first, so the earlier death of someone who never held the land can stop it.
- Deaths with the same date range settle by name, then id. Two people with the same name and the same death range fall back to their ids, which can differ between the page and the phones.
- The own-family forms on the page and in both phone apps ask the widow's election only for the first holder's death. An heir's death before April 8, 1968 that leaves a widow and a child line is refused as `election_unknown` and named, and the land still opens on the deaths before it.
