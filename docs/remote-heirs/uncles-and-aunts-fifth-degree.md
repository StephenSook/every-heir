# Uncles and aunts (`uncles-and-aunts-fifth-degree`)

O.C.G.A. 53-2-1(c)(7):

> Uncles and aunts of the decedent are in the fifth degree, and those who survive the decedent shall share the estate equally, with the children of any deceased uncle or aunt taking, per stirpes, the share that uncle or aunt would have taken if in life;

## What the engine does

- Only when no grandparent survives. Uncles and aunts are the grandparents' children other than the decedent's own parents. Below a dead uncle or aunt, only their children count, not grandchildren, so two lines to an uncle's grandchild don't stop the answer.
- An uncle or aunt, or a dead one's child, whose survival the record can't show stops the answer (`survivorship_unclear`), since that child could take a share.
- If at least one uncle or aunt survives: each surviving uncle or aunt, and each dead one with a child who survives, is one equal share. A dead one's share goes to their surviving children equally.
- Every share rests on this quote.

## Families that exercise it

- `remote-uncles-and-aunts`
- `remote-cousin-unclear`
- `remote-cousins-two-lines-below`
- `remote-uncle-grandchild`
