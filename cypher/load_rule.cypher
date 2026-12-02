// One rule era and its verbatim quotes. $verified was computed from the quotes when the rules
// loaded; nothing sets it by hand.
CREATE (r:Rule {id: $id, title: $title, start: date($start), end_before: date($end_before),
                verified: $verified, problems: $problems,
                person_checked: $person_checked, person_problems: $person_problems,
                spouse_mode: $spouse_mode,
                floor_num: $floor_num, floor_den: $floor_den,
                requires_election: $requires_election, applies_to: $applies_to,
                unsettled_line_counts: $unsettled_line_counts, gap_code: $gap_code,
                gap_reason: $gap_reason,
                descendants: $descendants})
WITH r
UNWIND $quotes AS q
CREATE (r)-[:QUOTES {id: q.id}]->(:Quote {id: q.key, text: q.text, url: q.url,
                                          sha256: q.sha256, file: q.file, cite: q.cite,
                                          reading_text: q.reading_text})
