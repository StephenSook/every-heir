// Lift the unknown-order fact while testing the two possible orders.
MATCH (:Person {id: $a})-[r:DIED_WITH]-(:Person {id: $b})
DELETE r
