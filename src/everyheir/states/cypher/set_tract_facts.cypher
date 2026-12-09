MATCH (t:Tract {id: $tract})
SET t.state = $state, t.homestead_yes = $yes, t.homestead_no = $no
