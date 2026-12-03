# An MCP session against the committed store

Scripted client, no model. `scripts/mcp_session.py` sends each request below, in this order, to the server config the README prints. The client is the `Session` class in `tests/test_mcp_door.py`. No language model chooses the calls.

```json
{
  "mcpServers": {
    "every-heir": {
      "command": "relate",
      "args": [
        "serve",
        "--mcp",
        "stdio",
        "--read-only",
        "--database",
        "data/every-heir.rl"
      ],
      "env": {
        "DO_NOT_TRACK": "1"
      }
    }
  }
}
```

Each request is the line the client wrote to the server's stdin, shown indented. Each tool reply's `content[0].text` is a JSON string, so the page shows it parsed under the reply. The script also checks that the store's SHA-256 is the same before and after the session.

To run it again and compare with this page:

```bash
uv run python scripts/mcp_session.py --check
```

## 1. Initialize

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "method": "initialize",
  "params": {
    "protocolVersion": "2025-06-18",
    "capabilities": {},
    "clientInfo": {
      "name": "every-heir-docs",
      "version": "0"
    }
  }
}
```

Reply:

```json
{
  "jsonrpc": "2.0",
  "id": 1,
  "result": {
    "protocolVersion": "2025-06-18",
    "capabilities": {
      "tools": {}
    },
    "serverInfo": {
      "name": "relate-mcp",
      "version": "1.5.0"
    }
  }
}
```

## 2. Say the client is ready

A notification, so the server sends no reply.

```json
{
  "jsonrpc": "2.0",
  "method": "notifications/initialized"
}
```

## 3. List the tools

```json
{
  "jsonrpc": "2.0",
  "id": 2,
  "method": "tools/list"
}
```

Reply: two tools, both marked read-only.

```json
{
  "jsonrpc": "2.0",
  "id": 2,
  "result": {
    "tools": [
      {
        "name": "read_cypher",
        "description": "Execute one read-only Cypher statement. Returns the result's rows. Write and schema (DDL) statements are rejected.",
        "inputSchema": {
          "type": "object",
          "properties": {
            "statement": {
              "type": "string",
              "description": "The Cypher statement."
            },
            "parameters": {
              "type": "object",
              "description": "The statement's parameters; a `rows` array feeds `$rows`.",
              "default": {}
            },
            "timeout_seconds": {
              "type": "number",
              "description": "The statement's time budget in seconds; it replaces the server default. 0 asks for no bound (a server ceiling may still apply). A statement over its budget is cancelled."
            }
          },
          "required": [
            "statement"
          ]
        },
        "annotations": {
          "title": "Read Cypher",
          "readOnlyHint": true,
          "destructiveHint": false,
          "idempotentHint": true,
          "openWorldHint": false
        }
      },
      {
        "name": "get_schema",
        "description": "Get the schema of the graph store: node labels with their property keys and inferred types, and the relationship types between them. `sample_size` bounds how many nodes and relationships are examined per label (larger is slower but more accurate; -1 examines all).",
        "inputSchema": {
          "type": "object",
          "properties": {
            "sample_size": {
              "type": "integer",
              "description": "The sample size used to infer the graph schema. Larger samples are slower, but more accurate. Smaller samples are faster, but might miss information. -1 samples the whole graph."
            }
          }
        },
        "annotations": {
          "title": "Get Schema",
          "readOnlyHint": true,
          "destructiveHint": false,
          "idempotentHint": true,
          "openWorldHint": false
        }
      }
    ]
  }
}
```

## 4. Read the schema

```json
{
  "jsonrpc": "2.0",
  "id": 3,
  "method": "tools/call",
  "params": {
    "name": "get_schema",
    "arguments": {}
  }
}
```

Reply:

```json
{
  "jsonrpc": "2.0",
  "id": 3,
  "result": {
    "content": [
      {
        "type": "text",
        "text": "<the JSON below>"
      }
    ],
    "isError": false
  }
}
```

The text, parsed:

```json
{
  "Person": {
    "type": "node",
    "count": 11,
    "properties": {
      "died_from": {
        "type": "Temporal"
      },
      "died_to": {
        "type": "Temporal"
      },
      "id": {
        "type": "String"
      },
      "name": {
        "type": "String"
      },
      "sex": {
        "type": "String"
      },
      "spouse_election": {
        "type": "String"
      },
      "alive_on": {
        "type": "Temporal"
      },
      "born_from": {
        "type": "Temporal"
      },
      "born_to": {
        "type": "Temporal"
      }
    },
    "relationships": {
      "CHILD_OF": {
        "direction": "out",
        "labels": [
          "Person"
        ]
      },
      "HELD": {
        "direction": "out",
        "labels": [
          "Tract"
        ],
        "properties": {
          "den": {
            "type": "Integer"
          },
          "num": {
            "type": "Integer"
          }
        }
      },
      "MARRIED": {
        "direction": "out",
        "labels": [
          "Person"
        ]
      },
      "PASSED_TO": {
        "direction": "out",
        "labels": [
          "Person"
        ],
        "properties": {
          "den": {
            "type": "Integer"
          },
          "died_from": {
            "type": "Temporal"
          },
          "died_to": {
            "type": "Temporal"
          },
          "num": {
            "type": "Integer"
          },
          "quote": {
            "type": "String"
          },
          "rule": {
            "type": "String"
          }
        }
      },
      "SETTLED_UNDER": {
        "direction": "out",
        "labels": [
          "Rule"
        ]
      }
    }
  },
  "Quote": {
    "type": "node",
    "count": 25,
    "properties": {
      "cite": {
        "type": "String"
      },
      "file": {
        "type": "String"
      },
      "id": {
        "type": "String"
      },
      "reading_text": {
        "type": "String"
      },
      "sha256": {
        "type": "String"
      },
      "text": {
        "type": "String"
      },
      "url": {
        "type": "String"
      }
    }
  },
  "Rule": {
    "type": "node",
    "count": 6,
    "properties": {
      "end_before": {
        "type": "Temporal"
      },
      "gap_reason": {
        "type": "String"
      },
      "id": {
        "type": "String"
      },
      "person_checked": {
        "type": "Boolean"
      },
      "person_problems": {
        "type": "List"
      },
      "problems": {
        "type": "List"
      },
      "start": {
        "type": "Temporal"
      },
      "title": {
        "type": "String"
      },
      "unsettled_line_counts": {
        "type": "List"
      },
      "verified": {
        "type": "Boolean"
      },
      "applies_to": {
        "type": "String"
      },
      "descendants": {
        "type": "String"
      },
      "floor_den": {
        "type": "Integer"
      },
      "floor_num": {
        "type": "Integer"
      },
      "requires_election": {
        "type": "Boolean"
      },
      "spouse_mode": {
        "type": "String"
      },
      "gap_code": {
        "type": "String"
      }
    },
    "relationships": {
      "QUOTES": {
        "direction": "out",
        "labels": [
          "Quote"
        ],
        "properties": {
          "id": {
            "type": "String"
          }
        }
      }
    }
  },
  "SurvivorshipRule": {
    "type": "node",
    "count": 1,
    "properties": {
      "cite": {
        "type": "String"
      },
      "id": {
        "type": "String"
      },
      "person_checked": {
        "type": "Boolean"
      },
      "person_problems": {
        "type": "List"
      },
      "problems": {
        "type": "List"
      },
      "rule": {
        "type": "String"
      },
      "start": {
        "type": "Temporal"
      },
      "title": {
        "type": "String"
      },
      "verified": {
        "type": "Boolean"
      }
    },
    "relationships": {
      "STATED_BY": {
        "direction": "out",
        "labels": [
          "Quote"
        ],
        "properties": {
          "id": {
            "type": "String"
          }
        }
      }
    }
  },
  "Tract": {
    "type": "node",
    "count": 1,
    "properties": {
      "id": {
        "type": "String"
      },
      "name": {
        "type": "String"
      }
    }
  }
}
```

## 5. Ask who owns the Reed land on 1920-12-31

The statement is `cypher/holdings.cypher`, the same file the CLI and the apps run:

```cypher
// Who owns what share of a tract on $as_of: follow PASSED_TO from each original holder through
// every death certainly over by $as_of, multiply the fractions along each path, and add up the
// paths that end at the same person. A share passes through at most 30 deaths in a row: settle
// refuses the death that would make it 31 (chain_over_bound.cypher), so no path is cut short. Relate integers are 64-bit, so each step reduces: a
// product cancels across (numerator with the other denominator) before multiplying, and a
// sum adds over the gcd of the denominators and then reduces. Euclid runs as a bounded reduce
// (Relate 1.5.0 has no gcd function), and a one-item list comprehension names each value.
MATCH (t:Tract {id: $tract})<-[h:HELD]-(g:Person)
MATCH p = (g)-[:PASSED_TO]->{0,30}(o:Person)
WHERE all(e IN relationships(p) WHERE e.died_to <= date($as_of))
  AND NOT EXISTS { MATCH (o)-[e2:PASSED_TO]->() WHERE e2.died_to <= date($as_of) }
WITH o, reduce(z = [h.num, h.den], e IN relationships(p) |
       [g1 IN [reduce(w = [z[0], e.den], i IN range(1, 93) |
                 CASE WHEN w[1] = 0 THEN w ELSE [w[1], w[0] % w[1]] END)[0]] |
         [g2 IN [reduce(w = [e.num, z[1]], i IN range(1, 93) |
                   CASE WHEN w[1] = 0 THEN w ELSE [w[1], w[0] % w[1]] END)[0]] |
           [(z[0] / g1) * (e.num / g2), (z[1] / g2) * (e.den / g1)]][0]][0]) AS part
WITH o, collect(part) AS parts
WITH o, size(parts) AS paths, reduce(s = [0, 1], f IN parts |
       [g IN [reduce(z = [s[1], f[1]], i IN range(1, 93) |
                CASE WHEN z[1] = 0 THEN z ELSE [z[1], z[0] % z[1]] END)[0]] |
         [n IN [s[0] * (f[1] / g) + f[0] * (s[1] / g)] |
           [d IN [s[1] / g * f[1]] |
             [k IN [reduce(z = [abs(n), d], i IN range(1, 93) |
                      CASE WHEN z[1] = 0 THEN z ELSE [z[1], z[0] % z[1]] END)[0]] |
               [n / k, d / k]][0]][0]][0]][0]) AS total
RETURN o.id AS owner, o.name AS name, toString(total[0]) AS num, toString(total[1]) AS den,
       paths,
       o.died_to IS NOT NULL AND o.died_to <= date($as_of) AS died_unsettled
ORDER BY owner
```

The request, with that statement's string shown as a marker:

```json
{
  "jsonrpc": "2.0",
  "id": 4,
  "method": "tools/call",
  "params": {
    "name": "read_cypher",
    "arguments": {
      "statement": "<cypher/holdings.cypher, above>",
      "parameters": {
        "tract": "reed-premises",
        "as_of": "1920-12-31"
      }
    }
  }
}
```

Reply:

```json
{
  "content": [
    {
      "type": "text",
      "text": "<the JSON below>"
    }
  ],
  "isError": false
}
```

The text, parsed. J. C. Reed holds 5/8 through 2 paths. Left out here because they change from run to run or only describe how the query ran: `elapsed_ms`, `execute_ms`, `lex_parse_ms`, `lower_ms`, `notifications`, `parse_ms`, `plan`, `plan_cache`, `plan_ms`, `result_generation_ms`, `rewrite_ms`, `stats`.

```json
{
  "columns": [
    "owner",
    "name",
    "num",
    "den",
    "paths",
    "died_unsettled"
  ],
  "columnTypes": [
    "STRING",
    "STRING",
    "STRING",
    "STRING",
    "INTEGER",
    "BOOLEAN"
  ],
  "rows": [
    {
      "owner": "dj-norman",
      "name": "a son of Rachel Norman Reed by her first marriage",
      "num": "1",
      "den": "8",
      "paths": 1,
      "died_unsettled": false
    },
    {
      "owner": "grandchild-1",
      "name": "Pranthia Robinson",
      "num": "1",
      "den": "40",
      "paths": 1,
      "died_unsettled": false
    },
    {
      "owner": "grandchild-2",
      "name": "Fannie Middleton",
      "num": "1",
      "den": "40",
      "paths": 1,
      "died_unsettled": false
    },
    {
      "owner": "grandchild-3",
      "name": "Ruth Davis",
      "num": "1",
      "den": "40",
      "paths": 1,
      "died_unsettled": false
    },
    {
      "owner": "grandchild-4",
      "name": "Roland Reed",
      "num": "1",
      "den": "40",
      "paths": 1,
      "died_unsettled": false
    },
    {
      "owner": "grandchild-5",
      "name": "Norman Reed",
      "num": "1",
      "den": "40",
      "paths": 1,
      "died_unsettled": false
    },
    {
      "owner": "jb-norman",
      "name": "J. B. Norman",
      "num": "1",
      "den": "8",
      "paths": 1,
      "died_unsettled": false
    },
    {
      "owner": "jc-reed",
      "name": "J. C. Reed",
      "num": "5",
      "den": "8",
      "paths": 2,
      "died_unsettled": false
    }
  ],
  "error": null
}
```

## 6. Try to write

```json
{
  "jsonrpc": "2.0",
  "id": 5,
  "method": "tools/call",
  "params": {
    "name": "read_cypher",
    "arguments": {
      "statement": "MATCH (p:Person {id: 'jc-reed'}) SET p.name = 'Someone else' RETURN p.name AS name"
    }
  }
}
```

Reply: refused, because `read_cypher` rejects write statements. The server also opened the store read-only, as its log says.

```json
{
  "content": [
    {
      "type": "text",
      "text": "Only MATCH queries are allowed for read-query"
    }
  ],
  "isError": true
}
```
