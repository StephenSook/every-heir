// How the records link each owner of $tract on $as_of to the tract's first holder: the owners
// are holdings.cypher's, and for each one ANY SHORTEST finds a shortest route over recorded
// CHILD_OF and MARRIED links, either way along each. Routes as short as each other are common
// (two siblings share two parents), so ties counts them, the one shown included, up to 100, and
// more_ties says there are more than 100. The count stops at 101 routes, so even a family with
// millions of equal routes answers within Relate's value limit.
// steps names each link as the graph records it, child of, parent of or married to, and never a
// legal label the engine doesn't model, such as step, half blood or adopted. An owner with no
// route of 30 links or fewer gets no route and 0 ties. On a date inside a death's date range
// (holdings_unclear.cypher) it isn't known who the owners are, so it returns no rows.
MATCH (t:Tract {id: $tract})
WHERE NOT EXISTS {
  MATCH (t)<-[:HELD]-(:Person)-[:PASSED_TO]->{0,30}(u:Person)
  WHERE u.died_from IS NOT NULL AND u.died_from <= date($as_of) AND date($as_of) < u.died_to
}
MATCH (t)<-[:HELD]-(g:Person)
MATCH p = (g)-[:PASSED_TO]->{0,30}(o:Person)
WHERE all(e IN relationships(p) WHERE e.died_to <= date($as_of))
  AND NOT EXISTS { MATCH (o)-[e2:PASSED_TO]->() WHERE e2.died_to <= date($as_of) }
WITH DISTINCT g, o
OPTIONAL MATCH route = ANY SHORTEST (g)-[:CHILD_OF|MARRIED]-{0,30}(o)
CALL (g, o) {
  MATCH ALL SHORTEST (g)-[:CHILD_OF|MARRIED]-{0,30}(o)
  WITH 1 AS one LIMIT 101
  RETURN count(one) AS found
}
WITH g, o, route, CASE WHEN found > 100 THEN 100 ELSE found END AS ties, found > 100 AS more_ties
WITH g, o, ties, more_ties, route, [n IN nodes(route) | coalesce(n.name, n.id)] AS names,
     [i IN range(0, coalesce(length(route), 0) - 1) |
        CASE WHEN type(relationships(route)[i]) = 'MARRIED' THEN 'married to'
             WHEN startNode(relationships(route)[i]) = nodes(route)[i] THEN 'child of'
             ELSE 'parent of' END] AS links
RETURN o.id AS owner, o.name AS name, g.id AS first_holder, ties, more_ties,
       reduce(s = names[0], i IN range(0, size(links) - 1) |
         s + ', ' + links[i] + ' ' + names[i + 1]) AS steps,
       route, o.died_to IS NOT NULL AND o.died_to <= date($as_of) AS died_unsettled
ORDER BY first_holder, owner
