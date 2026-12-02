// One simultaneous-death rule and the quote that states it. $verified and $person_checked were
// computed from the quotes and the person checks when the rules loaded; nothing sets them by hand.
CREATE (s:SurvivorshipRule {id: $id, title: $title, start: date($start),
                            end_before: date($end_before), rule: $rule, cite: $cite,
                            verified: $verified, problems: $problems,
                            person_checked: $person_checked, person_problems: $person_problems})
CREATE (s)-[:STATED_BY {id: $quote.id}]->(:Quote {id: $quote.key, text: $quote.text,
                                               url: $quote.url, sha256: $quote.sha256,
                                               file: $quote.file, cite: $quote.cite,
                                               reading_text: $quote.reading_text})
