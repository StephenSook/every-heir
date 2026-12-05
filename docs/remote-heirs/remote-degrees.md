# Remote degrees (`remote-degrees`)

O.C.G.A. 53-2-1(c)(8):

> The more remote degrees of kinship shall be determined by counting the number of steps in the chain from the relative to the closest common ancestor of the relative and decedent and the number of steps in the chain from the common ancestor to the decedent. The sum of the steps in the two chains shall be the degree of kinship, and the surviving relatives with the lowest sum shall be in the nearest degree and shall share the estate equally.

## What the engine does

- Only when no earlier class takes. A relative's degree is the fewest steps up from the decedent to a common ancestor plus down from that ancestor to the relative, over every path to them.
- The surviving relatives with the lowest degree share equally. If a relative whose survival is unclear sits at that degree or a lower one, refuse. Unclear relatives at higher degrees don't matter.
- When two equally short chains reach the same relative, the assumption lines cite the one whose list of ids up, then down, sorts first, so every client cites the same chain whatever order the links were entered in.

## Families that exercise it

- `remote-remote-fewest-steps`
- `remote-remote-tie`
- `remote-equal-chains`
