# Nieces and nephews (`nieces-and-nephews`)

O.C.G.A. 53-2-1(c)(5):

> provided, however, that, subject to the provisions of paragraph (1) of subsection (f) of Code Section 53-1-20, if no sibling survives the decedent, the nieces and nephews who survive the decedent shall take the estate in equal shares, with the descendants of any deceased niece or nephew taking, per stirpes, the share that niece or nephew would have taken if in life;

## What the engine does

- Only when siblings exist but none survives, and at least one sibling left a line that survives.
- The split is per capita at the niece and nephew level: each surviving niece or nephew, and each dead one who left a line that survives, is one equal share, whichever sibling they came from. A dead niece's or nephew's share passes down per stirpes.
- Every share rests on this quote. The 53-1-20(f)(1) renunciation proviso isn't modeled (the README's limits say an heir is taken not to have renounced).

## Families that exercise it

- `remote-nieces-per-capita`
- `remote-niece-descendants`
