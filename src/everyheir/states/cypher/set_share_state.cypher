MATCH (:Person {id: $person})-[s:PASSED_TO]->()
SET s.jurisdiction = $state
