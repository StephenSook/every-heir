"""Check that each Georgia quote has an engine reference or a written reason.

Keys follow the graph's era-id/quote-id format, also used for survivorship rules.
An applied row tracks the quote selected by the engine. It makes no claim about
other provisions bundled into the same excerpt.

Each pinned function must have a call site in the engine, outside its own body, so a quote
checked only in dead code isn't counted as applied, by a check or by --write. A call site
doesn't prove the call runs for any one family, so a reviewer of a rules/coverage.json diff
should still read the function names it pins.
"""

from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ENGINE = "everyheir.engine"
# Count at the first coverage audit, including the two survivorship quotes.
MIN_CLAUSES = 74
# These arguments label shares produced by the planner or its local split helpers.
SHARE_QUOTE_ARGS = {"PlannedShare": 2, "equal": 1, "give": 2}


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)


def clause_keys(rules: dict[str, Any]) -> set[str]:
    keys: set[str] = set()
    for rule in [*rules.get("eras", []), *rules.get("survivorship", [])]:
        for quote in rule["quotes"]:
            key = f"{rule['id']}/{quote['id']}"
            if key in keys:
                raise ValueError(f"duplicate quoted clause: {key}")
            keys.add(key)
    if len(keys) < MIN_CLAUSES:
        raise ValueError(f"walked {len(keys)} clauses, below the floor of {MIN_CLAUSES}")
    return keys


def named_values(nodes: list[ast.AST], constants: dict[str, str]) -> set[str]:
    """Read literals and constant names from a quote selector expression."""
    values: set[str] = set()
    for node in nodes:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            values.add(node.value)
        elif isinstance(node, ast.Name) and node.id in constants:
            values.add(constants[node.id])
    return values


def selectors(nodes: list[ast.AST]) -> list[ast.expr]:
    """Find the engine's share citation, rule membership and quote lookup expressions."""
    found: list[ast.expr] = []
    share_aliases: set[str] = set()
    for node in nodes:
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            index = SHARE_QUOTE_ARGS.get(node.func.id)
            if index is not None and index < len(node.args):
                arg = node.args[index]
                found.append(arg)
                if isinstance(arg, ast.Name):
                    share_aliases.add(arg.id)
        elif (
            isinstance(node, ast.Compare)
            and isinstance(node.ops[0], ast.In)
            and ast.unparse(node.comparators[0]) == "{q.id for q in era.quotes}"
        ):
            found.append(node.left)
    for node in nodes:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id in share_aliases for target in node.targets
        ):
            found.append(node.value)
    if any(
        isinstance(node, ast.Assign)
        and ast.unparse(node) == "quotes = {q.id: q for q in era.quotes}"
        for node in nodes
    ):
        found.extend(
            node.args[0]
            for node in nodes
            if isinstance(node, ast.Call) and node.args and ast.unparse(node.func) == "quotes.get"
        )
    return found


def engine_uses(engine_path: Path, rules: dict[str, Any]) -> dict[str, list[str]]:
    tree = ast.parse(engine_path.read_text(encoding="utf-8"), filename=str(engine_path))
    constants: dict[str, str] = {}
    floors: dict[tuple[int, int], str] = {}
    functions: dict[str, ast.FunctionDef] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            functions[node.name] = node
        elif isinstance(node, ast.ClassDef):
            functions.update(
                (f"{node.name}.{part.name}", part)
                for part in node.body
                if isinstance(part, ast.FunctionDef)
            )
        elif isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name):
                if isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                    constants[target.id] = node.value.value
                elif target.id == "FLOOR_QUOTES" and isinstance(node.value, ast.Dict):
                    for key, value in zip(node.value.keys, node.value.values, strict=True):
                        if isinstance(key, ast.Call) and ast.unparse(key.func) == "Fraction":
                            num, den = (int(ast.literal_eval(arg)) for arg in key.args)
                            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                                floors[num, den] = value.value

    uses: dict[str, list[str]] = defaultdict(list)
    # This helper emits the loader's selected evidence.rule.quote with the settlement.
    survivorship_citation = (
        any(
            isinstance(node, ast.Attribute) and ast.unparse(node) == "rule.quote"
            for node in ast.walk(functions["survivorship_lines"])
        )
        if "survivorship_lines" in functions
        else False
    )
    for name, function in sorted(functions.items()):
        nodes = list(ast.walk(function))
        # Only whole expressions in selector slots count. The share selector also uses
        # a local fallback expression to choose between the floor and the child's part.
        ids = named_values(
            [
                leaf
                for expr in selectors(nodes)
                for leaf in (expr.values if isinstance(expr, ast.BoolOp) else [expr])
            ],
            constants,
        )
        reads_floor = "named" in {ast.unparse(expr) for expr in selectors(nodes)} and any(
            isinstance(node, ast.Call) and ast.unparse(node.func) == "FLOOR_QUOTES.get"
            for node in nodes
        )
        for era in rules.get("eras", []):
            if era.get("gap"):
                continue
            spouse = era.get("spouse")
            floor = floors.get(tuple(spouse["floor"])) if reads_floor and spouse else None
            for quote in era["quotes"]:
                if quote["id"] in ids or quote["id"] == floor:
                    uses[f"{era['id']}/{quote['id']}"].append(name)

        calls = {ast.unparse(node.func) for node in nodes if isinstance(node, ast.Call)}
        if survivorship_citation and {"self._survivorship_for", "survivorship_lines"} <= calls:
            for rule in rules.get("survivorship", []):
                if rule.get("rule") == "each_as_if_survived":
                    quote_id = rule["evidence"]["rule"]["quote"]
                    uses[f"{rule['id']}/{quote_id}"].append(name)
    return uses


def _called_name(node: ast.Call) -> str | None:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return None


def uncalled(engine_path: Path, names: set[str]) -> list[str]:
    """The pinned functions with no call site in the engine outside their own body."""
    tree = ast.parse(engine_path.read_text(encoding="utf-8"), filename=str(engine_path))
    bodies: dict[str, ast.AST] = {}
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            bodies[node.name] = node
        elif isinstance(node, ast.ClassDef):
            bodies.update(
                (f"{node.name}.{part.name}", part)
                for part in node.body
                if isinstance(part, ast.FunctionDef)
            )
    found = []
    for name in sorted(names):
        own = {id(node) for node in ast.walk(bodies[name])} if name in bodies else set()
        short = name.rsplit(".", 1)[-1]
        if not any(
            isinstance(node, ast.Call) and id(node) not in own and _called_name(node) == short
            for node in ast.walk(tree)
        ):
            found.append(name)
    return found


def written_reason(entry: Any) -> bool:
    return (
        isinstance(entry, dict)
        and entry.keys() == {"status", "reason"}
        and entry["status"] in ("context", "not_applied")
        and isinstance(entry["reason"], str)
        and bool(entry["reason"].strip())
        and entry["reason"].splitlines() == [entry["reason"]]
    )


def check(root: Path, *, write: bool) -> dict[str, Any]:
    rules = read_json(root / "rules/georgia.json")
    if not isinstance(rules, dict):
        raise ValueError("Georgia rules must be a JSON object")
    keys = clause_keys(rules)
    path = root / "rules/coverage.json"
    entries = read_json(path)
    if not isinstance(entries, dict):
        raise ValueError("coverage must be an object keyed by clause")
    uses = engine_uses(root / "src/everyheir/engine.py", rules)
    errors = [f"{key}: stale coverage entry" for key in sorted(entries.keys() - keys)]
    errors.extend(f"{key}: engine selects a missing clause" for key in sorted(uses.keys() - keys))
    engine_file = "src/everyheir/engine.py"
    pinned = {name for names in uses.values() for name in names}
    errors.extend(
        f"{name}: nothing in {engine_file} calls it, so its quotes aren't applied"
        for name in uncalled(root / engine_file, pinned)
    )
    updated: dict[str, Any] = {}
    for key in sorted(keys):
        entry = entries.get(key)
        if key in uses:
            applied = {
                "status": "applied",
                "uses": [{"module": ENGINE, "function": name} for name in uses[key]],
            }
            if entry == applied or (write and not written_reason(entry)):
                updated[key] = applied
            elif written_reason(entry):
                errors.append(f"{key}: engine now selects this clause, so review its reason")
            else:
                errors.append(f"{key}: expected engine references {applied['uses']}")
        elif written_reason(entry):
            updated[key] = entry
        elif key not in entries:
            errors.append(f"{key}: missing coverage entry")
        else:
            errors.append(
                f"{key}: no engine reference, give a one-line context or not_applied reason"
            )
    if errors:
        raise ValueError("\n".join(errors))
    if write:
        path.write_text(json.dumps(updated, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return updated


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0] if __doc__ else None)
    parser.add_argument("--write", action="store_true", help="refresh applied engine references")
    args = parser.parse_args()
    try:
        entries = check(ROOT, write=args.write)
    except (OSError, ValueError, KeyError, TypeError, SyntaxError) as exc:
        print(exc, file=sys.stderr)
        return 1
    counts = Counter(entry["status"] for entry in entries.values())
    print(
        f"Checked {len(entries)} clauses: {counts['applied']} applied, "
        f"{counts['context']} context, {counts['not_applied']} not_applied."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
