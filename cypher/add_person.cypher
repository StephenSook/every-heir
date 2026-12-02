CREATE (:Person {id: $id, name: $name, born_from: date($born_from), born_to: date($born_to),
                 died_from: date($died_from), died_to: date($died_to),
                 alive_on: date($alive_on), sex: $sex,
                 spouse_election: $spouse_election})
