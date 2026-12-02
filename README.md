# Every Heir

Families who inherited land with no will add each relative and watch the land split: who owns a piece today, how small each piece is, and whose signature it needs.

Work in progress for the Relate by Neo4j Hackathon. Built with Relate 1.5.0.

## Limits

- A family file's facts are not machine-bound to their quotes; the court check and the sealed digests catch edits.
- Adoption is not modeled; every child link is treated as a birth child.
- The descendant and holdings reads follow every path through the family, one row per path. A real family stays small (a test settles all 121 deaths of a six-generation family in under 5 seconds), but a made-up graph full of repeated cousin marriages can grow exponentially.
