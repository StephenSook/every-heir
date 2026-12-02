// Every simultaneous-death rule whose dates cover a whole death range, with the quote that
// states it. The settle applies a rule only when exactly one covers the range; with none, or
// more than one, it refuses (simultaneous_death_rule_unread).
MATCH (s:SurvivorshipRule)-[l:STATED_BY]->(q:Quote)
  WHERE s.start <= date($died_from)
    AND (s.end_before IS NULL OR date($died_to) < s.end_before)
RETURN s.id AS id, s.title AS title, s.start AS start, s.end_before AS end_before,
       s.rule AS rule, s.cite AS cite, s.verified AS verified, s.problems AS problems,
       s.person_checked AS person_checked, s.person_problems AS person_problems,
       {id: l.id, text: q.text, url: q.url, sha256: q.sha256, file: q.file} AS quote
