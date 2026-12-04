# Parents (`parents-second-degree`)

O.C.G.A. 53-2-1(c)(4):

> Parents of the decedent are in the second degree, and those who survive the decedent shall share the estate equally;

## What the engine does

- The decedent's parents (one CHILD_OF step up). If any parent's survival is unclear, refuse. Otherwise the surviving parents share equally.
- Each parent who takes gets the assumption line "P is treated as not having lost the right to inherit from X by abandoning X as a minor child, which a family has no field to record" (the abandonment bar isn't modeled).

## Families that exercise it

- `remote-parents-both`
- `remote-parents-one`
- `remote-parent-unclear`
- `remote-parent-died-together`
- `remote-era-2022-parent`
- `remote-later-death`
