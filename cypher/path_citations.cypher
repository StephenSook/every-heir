// Each rule and quote a share cites, once: the rule's title and whether it is verified, the quote's
// text and the SHA-256 of the source file it is quoted from, along typed links (PASSED_TO, then
// Rule QUOTES Quote). Also each decedent whose share cites it without a full death range. A rule
// or quote the store doesn't hold comes back null, so the page refuses the graph before it can
// show a path that cites it or a step with no death range.
MATCH (d:Person)-[e:PASSED_TO]->(:Person)
WITH e.rule AS rule, e.quote AS quote,
     collect(DISTINCT CASE WHEN e.died_from IS NULL OR e.died_to IS NULL THEN d.id END) AS undated
OPTIONAL MATCH (r:Rule {id: rule})
OPTIONAL MATCH (r)-[:QUOTES {id: quote}]->(q:Quote)
RETURN rule, quote, undated, r.title AS title, r.verified AS verified, q.sha256 AS sha256,
       q.cite AS cite, q.text AS text, q.url AS url, q.reading_text AS reading_text
ORDER BY rule, quote
