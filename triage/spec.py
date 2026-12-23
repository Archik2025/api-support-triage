"""Reads an OpenAPI spec: finds endpoints and checks query parameters."""
import re
from datetime import date

METHODS = ("get", "post", "put", "patch", "delete", "head", "options")


def resolve(spec: dict, node: dict) -> dict:
    """Follows a local $ref, such as #/components/parameters/Page."""
    for _ in range(10):
        ref = node.get("$ref") if isinstance(node, dict) else None
        if not ref:
            return node if isinstance(node, dict) else {}
        if not ref.startswith("#/"):
            return {}
        node = spec
        for part in ref[2:].split("/"):
            node = node.get(part.replace("~1", "/").replace("~0", "~"), {})
    return {}


def normalise(spec: dict, features: dict[str, list[str]] | None = None) -> dict:
    """Any OpenAPI 3 spec in one simple shape: refs followed, shared parameters copied to each endpoint."""
    by_path = {path: name for name, paths in (features or {}).items() for path in paths}
    paths = {}
    for template, item in spec.get("paths", {}).items():
        item = resolve(spec, item)
        shared = [resolve(spec, p) for p in item.get("parameters", [])]
        for method in METHODS:
            if method not in item:
                continue
            op, params = item[method], {}
            for p in [*shared, *(resolve(spec, p) for p in op.get("parameters", []))]:
                if "name" in p and "in" in p:
                    params[p["name"], p["in"]] = {"name": p["name"], "in": p["in"], "required": bool(p.get("required")), "schema": resolve(spec, p.get("schema", {})), "description": p.get("description", "")}
            paths.setdefault(template, {})[method] = {
                "parameters": list(params.values()), "responses": op.get("responses", {}), "summary": op.get("summary", ""), "description": op.get("description", ""),
                "x-feature": by_path.get(template, op.get("x-feature"))}
    return {**spec, "paths": paths}


def find(spec: dict, method: str, path: str) -> tuple[str, dict] | None:
    """Finds the endpoint for a real path. Exact paths win over ones with placeholders."""
    found = []
    for template, ops in spec["paths"].items():
        if method.lower() in ops:
            pattern = "[^/]+".join(re.escape(part) for part in re.split(r"\{[^}]+\}", template))
            if re.fullmatch(pattern, path):
                found.append((template.count("{"), template, ops[method.lower()]))
    return min(found, key=lambda f: f[0])[1:] if found else None


def match_operation(spec: dict, method: str, path: str) -> dict | None:
    hit = find(spec, method, path)
    return hit[1] if hit else None


def match_template(spec: dict, method: str, path: str) -> str | None:
    hit = find(spec, method, path)
    return hit[0] if hit else None


def valid(schema: dict, value: str) -> bool:
    """Is a query value allowed? Anything this code does not understand counts as allowed, so it never accuses wrongly."""
    kind = schema.get("type")
    if kind == "integer":
        if not re.fullmatch(r"-?\d+", value) or not schema.get("minimum", -10**15) <= int(value) <= schema.get("maximum", 10**15):
            return False
    elif schema.get("format") == "date":
        try:
            if not re.fullmatch(r"\d{4}-\d\d-\d\d", value) or not date.fromisoformat(value):
                return False
        except ValueError:
            return False
    elif kind == "boolean" and value.lower() not in ("true", "false"):
        return False
    if kind not in ("integer", "string", "boolean"):
        return True
    if "enum" in schema and value not in map(str, schema["enum"]):
        return False
    try:
        if "pattern" in schema and not re.search(schema["pattern"], value):
            return False
    except re.error:
        return True
    return len(value) >= schema.get("minLength", 0) and len(value) <= schema.get("maxLength", 10**6)


def field_schema(spec: dict, op: dict, field: str) -> tuple[dict, bool] | None:
    """The documented schema of a response field such as data[].name, and whether it is always there."""
    for status, response in op["responses"].items():
        if not str(status).startswith("2"):
            continue
        for content in resolve(spec, response).get("content", {}).values():
            node, required = resolve(spec, content.get("schema", {})), True
            for part in field.replace("[]", ".[]").split("."):
                if part == "[]":
                    node = resolve(spec, node.get("items", {}))
                elif part:
                    required = required and part in node.get("required", [])
                    node = resolve(spec, node.get("properties", {}).get(part, {}))
            if node:
                return node, required
    return None


def bad_params(op: dict, params: dict[str, str]) -> list[str]:
    schemas = {p["name"]: p for p in op["parameters"] if p["in"] == "query"}
    bad = [n for n, p in schemas.items() if p["required"] and n not in params]
    return bad + [n for n, v in params.items() if n not in schemas or not valid(schemas[n]["schema"], v)]
