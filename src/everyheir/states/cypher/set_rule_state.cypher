MATCH (r:Rule {id: $id})
SET r.jurisdiction = $state
