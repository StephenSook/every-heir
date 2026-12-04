// Search the law by its own words: every quote whose text matches $q in the full-text index
// quote_text (quote_text_index.cypher), one row for each rule era or survivorship rule that
// quotes it, with its cite and its source page. Best match first, then era and quote id.
// $q is words separated by spaces, any one of which matches. Relate's parser refuses an empty
// query, parentheses and an escaped term its analyzer splits, so a client sends only runs of
// letters and digits two or more long (src/everyheir/search.py, terms) and skips the search when
// none are left.
CALL db.index.fulltext.queryNodes('quote_text', $q) YIELD node, score
MATCH (rule)-[l:QUOTES|STATED_BY]->(node)
RETURN l.id AS quote, rule.id AS era, node.cite AS cite, node.url AS source
ORDER BY score DESC, era, quote
