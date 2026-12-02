// A family's people and links in a fixed order: the one read every client shows for the
// parent picker and the worksheet. People by id; child links by parent, then child;
// marriages and simultaneous deaths by the first person, then the second.
RETURN
  COLLECT { MATCH (p:Person)
            RETURN p {.id, .name, .sex, .born_from, .born_to, .died_from, .died_to, .alive_on,
                      .spouse_election}
            ORDER BY p.id } AS people,
  COLLECT { MATCH (c:Person)-[:CHILD_OF]->(p:Person)
            RETURN {child: c.id, parent: p.id}
            ORDER BY p.id, c.id } AS children,
  COLLECT { MATCH (a:Person)-[:MARRIED]->(b:Person)
            RETURN {a: a.id, b: b.id}
            ORDER BY a.id, b.id } AS marriages,
  COLLECT { MATCH (a:Person)-[:DIED_WITH]->(b:Person)
            RETURN {a: a.id, b: b.id}
            ORDER BY a.id, b.id } AS simultaneous
