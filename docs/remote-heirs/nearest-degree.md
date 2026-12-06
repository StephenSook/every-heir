# Nearest degree (`nearest-degree`)

O.C.G.A. 53-2-1(c)(2):

> If the decedent is not survived by a spouse, the heirs shall be those relatives, as provided in this Code section, who are in the nearest degree to the decedent in which there is any survivor;

## What the engine does

- Applies only when the death left no surviving spouse and no line of descent (no child who survived, and no child who died first leaving a descendant who survived). An era quotes this rule or it doesn't: the 1998 and 2022 eras do, and every older era that settles deaths refuses that death as `no_heirs_in_scope` ("no spouse or descendant survived X; other relatives are not covered"). The era before 1863 refuses every death as `unverified_era`, and the 1968 gap era as `rule_date_disputed`.
- In an era that quotes it, the classes below are tried in order, and the first with a taker settles the death. With no relative alive in any class it refuses as `no_heirs_in_scope`, worded "no spouse, descendant or other relative in the record survived X".
- Before anything else, a death whose record reaches past the relative reads refuses as `descent_too_deep` (`cypher/kin_over_bound.cypher`): an ancestor more than 30 CHILD_OF steps up, or a descendant more than 30 steps below an ancestor, by any route, including one that comes back down links it went up. Any route counts, not only the shortest, because a share can pass down a long line of people who died first to someone a short route through a living relative also reaches. So no relative or line is cut off.
- Relatives come from `cypher/remote_kin.cypher`: every person reached by walking CHILD_OF up from the decedent to an ancestor and down again, never down through the decedent, with the same alive or dead statuses as `cypher/descendants.cypher`. A relative known to have died before the decedent isn't held up by a birth range that overlaps the death, since a birth comes before its own death. A day seen alive doesn't place a relative that way: it can contradict the family in too many ways. A relative who died with the decedent follows the era's simultaneous-death rule, as a spouse or child would. When the shares come out the same whichever died first, no simultaneous-death rule is needed.
- In the class being decided, a relative whose survival the record can't show (`survivorship_unclear`), whose birth overlaps the death (`birth_unclear`) or follows it (`born_after`) stops the answer. So does a relative reached by two lines through people who all died first (`two_lines_of_descent`), including a sibling, uncle or aunt who is also the child of a dead one, when a share could reach them: they didn't die first, or someone below them didn't. Lines that pass below a relative who survives don't count, since nobody below a taker takes. Each share's assumptions name the links of the line it passes down. A later class isn't looked at once an earlier one settles or stops.

## Families that exercise it

- `remote-no-relative`
- `remote-older-era-parent`
- `remote-parent-unclear`
- `remote-two-lines`
- `remote-parent-died-together`
- `remote-era-2022-parent`
- `remote-relative-past-the-bound`
- `remote-long-line-31`
- `remote-sighting-before-birth`
- `remote-died-together-same-either-way`
