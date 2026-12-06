// How the records link each owner of $tract on $as_of to the tract's first holder: the owners
// are holdings.cypher's, and for each one ALL SHORTEST finds the shortest routes over recorded
// CHILD_OF and MARRIED links, either way along each. Equal routes are common (two siblings
// share two parents), so the route shown is the first by the ids along it, and ties counts the
// equally short ones. steps names each link as the graph records it, child of, parent of or
// married to, and never a legal label the engine doesn't model, such as step, half blood or
// adopted. An owner with no recorded link gets no route and 0 ties. Like holdings.cypher, it
// doesn't check for a death whose date range holds $as_of: holdings_unclear.cypher does, and
// `everyheir route` runs it first.
MATCH (:Tract {id: $tract})<-[:HELD]-(g:Person)
MATCH p = (g)-[:PASSED_TO]->{0,30}(o:Person)
WHERE all(e IN relationships(p) WHERE e.died_to <= date($as_of))
  AND NOT EXISTS { MATCH (o)-[e2:PASSED_TO]->() WHERE e2.died_to <= date($as_of) }
WITH DISTINCT g, o
OPTIONAL MATCH route = ALL SHORTEST (g)-[:CHILD_OF|MARRIED]-{0,30}(o)
WITH g, o, route
ORDER BY [n IN nodes(route) | n.id]
WITH g, o, collect(route) AS routes
WITH g, o, size(routes) AS ties, routes[0] AS route
WITH g, o, ties, route, [n IN nodes(route) | coalesce(n.name, n.id)] AS names,
     [i IN range(0, coalesce(length(route), 0) - 1) |
        CASE WHEN type(relationships(route)[i]) = 'MARRIED' THEN 'married to'
             WHEN startNode(relationships(route)[i]) = nodes(route)[i] THEN 'child of'
             ELSE 'parent of' END] AS links
RETURN o.id AS owner, o.name AS name, g.id AS first_holder, ties,
       reduce(s = names[0], i IN range(0, size(links) - 1) |
         s + ', ' + links[i] + ' ' + names[i + 1]) AS steps,
       route
ORDER BY first_holder, owner
