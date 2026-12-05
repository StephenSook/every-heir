# Siblings (`siblings-third-degree`)

O.C.G.A. 53-2-1(c)(5):

> Siblings of the decedent are in the third degree, and those who survive the decedent shall share the estate equally, with the descendants of any deceased sibling taking, per stirpes, the share that sibling would have taken if in life;

## What the engine does

- Siblings are the other children of either parent (two steps: up one, down one). Their descendants matter only below a sibling who died first, generation by generation, through people who all died before the decedent.
- If at least one sibling survives: split per stirpes at the sibling level. Each surviving sibling, and each dead sibling who left a line that survives, is one equal share; a dead sibling's share passes down that line per stirpes, as a decedent's share passes to grandchildren.
- Every share rests on this quote.

## Families that exercise it

- `remote-siblings-per-stirpes`
- `remote-half-blood-sibling`
- `remote-two-lines`
- `remote-sibling-also-niece`
- `remote-half-siblings-child`
- `remote-long-line-30`
