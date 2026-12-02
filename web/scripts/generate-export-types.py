"""Generate the browser's exact wire types from the engine's JSON Schema."""

import argparse
import json
from pathlib import Path

WEB = Path(__file__).resolve().parents[1]
SCHEMA = WEB.parent / "data/export/schema.json"
OUTPUT = WEB / "src/engine/export-types.ts"


def alias(name):
    return "".join(part.capitalize() for part in name.split("_"))


def ts(node, depth=0):
    if "$ref" in node:
        prefix, name = node["$ref"].rsplit("/", 1)
        if prefix != "#/$defs":
            raise ValueError(f"Unsupported schema reference: {node['$ref']}")
        return alias(name)
    if "enum" in node or "const" in node:
        values = node["enum"] if "enum" in node else [node["const"]]
        return " | ".join(json.dumps(value) for value in values)
    if "oneOf" in node:
        return " | ".join(ts(option, depth) for option in node["oneOf"])
    kind = node["type"]
    if isinstance(kind, list):
        return " | ".join(ts({**node, "type": option}, depth) for option in kind)
    if kind == "array":
        return f"Array<{ts(node['items'], depth)}>"
    if kind == "object":
        if "properties" not in node:
            keys = ts(node["propertyNames"], depth)
            values = ts(node["additionalProperties"], depth)
            return f"Record<{keys}, {values}>"
        indent = "  " * depth
        required = node.get("required", [])
        lines = [
            f"{indent}  {name}{'' if name in required else '?'}: {ts(value, depth + 1)};"
            for name, value in node["properties"].items()
        ]
        return "\n".join(["{", *lines, indent + "}"])
    # parseExactJson keeps wire integers exact, including path counts.
    return {
        "integer": "bigint",
        "number": "number",
        "string": "string",
        "boolean": "boolean",
        "null": "null",
    }[kind]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    schema = json.loads(SCHEMA.read_text())
    output = ["// Generated from data/export/schema.json by web/scripts/generate-export-types.py."]
    for name, node in schema["$defs"].items():
        output.append(f"export type {alias(name)} = {ts(node)};")
    output.append(f"export type FamilyExport = {ts(schema)};")
    expected = "\n\n".join(output) + "\n"
    if args.check:
        if OUTPUT.read_text() != expected:
            raise SystemExit("export-types.ts is stale. Run web/scripts/generate-export-types.py.")
    else:
        OUTPUT.write_text(expected)


if __name__ == "__main__":
    main()
