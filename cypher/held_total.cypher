MATCH (:Tract {id: $tract})<-[h:HELD]-(:Person)
RETURN collect([toString(h.num), toString(h.den)]) AS parts
