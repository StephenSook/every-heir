// How many SETTLED_UNDER edges exist; facts are frozen once any death is settled.
MATCH ()-[s:SETTLED_UNDER]->()
RETURN count(s) AS n
