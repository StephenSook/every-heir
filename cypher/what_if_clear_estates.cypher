// Remove only these estates' derived shares before a hypothetical replay.
MATCH (p:Person)-[r:PASSED_TO|SETTLED_UNDER]->()
WHERE p.id IN $ids
DELETE r
