// Remove everything settling wrote: the PASSED_TO shares and the SETTLED_UNDER links. Every
// fact (people, children, marriages, holdings, simultaneous deaths) and every rule and quote
// node stays, so the deaths can be replayed from the facts.
MATCH ()-[r:PASSED_TO|SETTLED_UNDER]->()
DELETE r
