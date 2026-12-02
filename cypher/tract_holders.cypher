// Who holds a tract before any death is settled, and how much. add_holding reads this to
// refuse a second row for one holder and a total above the whole tract.
MATCH (:Tract {id: $tract})<-[h:HELD]-(p:Person)
RETURN p.id AS person, toString(h.num) AS num, toString(h.den) AS den
