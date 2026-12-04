# Children born after the death (`after-born-children`)

O.C.G.A. 53-2-1(b)(1):

> Children of the decedent who are born after the decedent’s death are considered children in being at the decedent’s death, provided they were conceived prior to the decedent’s death, were born within ten months of the decedent’s death, and survived 120 hours or more after birth;

## What the engine does

- A child of the decedent born after the death counts as a child in being at the death when the record shows both of these. The latest possible birth day must fall before the ten-month anniversary of the earliest possible death day (the death range's first day, or a later day the decedent was known alive, if the record has one) (the same day number ten months on, or that month's last day when it's shorter). Whether the anniversary day itself is within ten months isn't settled, so a birth on it refuses. And a day the child was alive, or the child's death day, must be at least seven days after that latest birth day. Six days apart can be 119 hours (born at 23:59, seen at 00:01, across a spring clock change), and seven days apart is at least 143 hours whatever the hours. Like every date comparison in the engine, this reads every date on one clock: a family records no time zones.
- A family has no field for conception before the death, so it's assumed, with the line "C was born after X died. The record shows the birth before the ten-month anniversary of the death and C alive at least seven days after the birth, so 120 hours of life with every date on one clock, and conception before the death is assumed, which a family has no field to record. So under O.C.G.A. 53-2-1(b)(1) C is treated as a child in being at the death: \"<quote>\" (<source>)".
- Otherwise the death refuses as `posthumous_child`, worded "C was born after X died, and the record does not show the birth before the ten-month anniversary of the death and a day C was alive at least seven days after the birth, the engine's test for 120 hours of life". Eras that don't quote this rule keep "C was born after X died; not modeled". Only the decedent's own children are covered: a grandchild born after the death is still `born_after`.

## Families that exercise it

- `remote-after-born-within`
- `remote-after-born-outside`
- `remote-after-born-six-days`
- `remote-after-born-seven-days`
- `remote-after-born-on-the-anniversary`
