// Each opinion and the land it is about.
UNWIND $opinions AS op
UNWIND op.tracts AS tract
MATCH (o:Opinion {id: op.id}), (t:Tract {id: tract})
CREATE (o)-[:CONCERNS]->(t)
