# Children born after the death (`after-born-children`)

O.C.G.A. 53-2-1(b)(1):

> Children of the decedent who are born after the decedent’s death are considered children in being at the decedent’s death, provided they were conceived prior to the decedent’s death, were born within ten months of the decedent’s death, and survived 120 hours or more after birth;

## What the engine does

- A child of the decedent born after the death counts as a child in being at the death when the record shows both of these. The latest possible birth day must be within ten calendar months of the earliest possible death day (the same day number, or the month's last day when that month is shorter). And a day the child was alive, or the child's death day, must be at least six days after that latest birth day, which is 120 hours or more whatever the hours.
- Conception before the death is taken as entered, with the line "C was born after X died and is treated as a child in being at the death, conceived before it, as entered, under O.C.G.A. 53-2-1(b)(1): \"<quote>\" (<source>)".
- Otherwise the death refuses as `posthumous_child`, worded "C was born after X died, and the record does not show the birth within ten months of the death and 120 hours of life after it". Eras that don't quote this rule keep "C was born after X died; not modeled". Only the decedent's own children are covered: a grandchild born after the death is still `born_after`.

## Families that exercise it

- `remote-after-born-within`
- `remote-after-born-outside`
