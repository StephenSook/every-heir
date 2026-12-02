MATCH (:Tract {id: $tract})<-[h:HELD]-(:Person)
RETURN collect([h.num, h.den]) AS parts
