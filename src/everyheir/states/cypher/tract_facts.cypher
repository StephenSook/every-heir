MATCH (t:Tract {id: $tract})
RETURN t.state AS state, t.homestead_yes AS yes, t.homestead_no AS no
