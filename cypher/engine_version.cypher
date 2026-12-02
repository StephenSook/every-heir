// The Relate engine version, read from the store itself, so the page and the phones show the
// version they are actually running against.
CALL dbms.components() YIELD name, versions
WITH name, versions WHERE name = 'Relate'
RETURN versions[0] AS version
