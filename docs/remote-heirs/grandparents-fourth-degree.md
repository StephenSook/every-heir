# Grandparents (`grandparents-fourth-degree`)

O.C.G.A. 53-2-1(c)(6):

> Grandparents of the decedent are in the fourth degree, and those who survive the decedent shall share the estate equally;

## What the engine does

- Only when no parent survives and no sibling line takes. The grandparents are two CHILD_OF steps up. If any grandparent's survival is unclear, refuse. Otherwise the surviving grandparents share equally.

## Families that exercise it

- `remote-grandparents`
