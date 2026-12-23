"""Writes data/openapi.json. All content is made up."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATE = {"type": "string", "format": "date"}
INT0 = {"type": "integer", "minimum": 0}
PAGE = {"page": {"type": "integer", "minimum": 1}, "per_page": {"type": "integer", "minimum": 1, "maximum": 100}}
FILTERS = {
    "country": {"type": "string", "pattern": "^[A-Z]{2}$"},
    "industry": {"type": "string", "enum": ["freight", "software", "health", "retail", "energy", "finance"]},
    "employees_min": INT0, "employees_max": INT0,
    "founded_after": DATE, "updated_since": DATE,
}
ERRORS = {
    "400": ["invalid_parameter"], "401": ["missing_key", "invalid_key", "expired_key"],
    "403": ["plan_feature_required"], "404": ["not_found"], "429": ["rate_limited", "quota_exceeded"],
    "500": ["internal_error"], "503": ["service_unavailable"], "504": ["timeout"],
}
TEXT = {"type": "string"}
# The fields of a response, for the endpoints where the docs promise them.
RESPONSES = {
    "/companies/{company_id}": {"id": TEXT, "name": TEXT, "country": TEXT, "industry": TEXT, "employee_count": {"type": "integer"}, "founded_on": DATE},
    "/exports/{export_id}": {"export_id": TEXT, "state": {"type": "string", "enum": ["running", "ready", "failed"]}, "due_at": TEXT,
                             "rows_expected": {"type": "integer"}, "rows_written": {"type": "integer"}, "download_url": TEXT},
}
# method, path, summary, feature, query params, required params
ENDPOINTS = [
    ("get", "/companies", "List companies", "companies", {**FILTERS, **PAGE, "sort": {"type": "string", "enum": ["id", "name"]}}, []),
    ("get", "/companies/search", "Search companies by name", "companies", {"q": {"type": "string", "minLength": 2}, **PAGE}, ["q"]),
    ("get", "/companies/{company_id}", "Get one company", "companies", {}, []),
    ("get", "/companies/{company_id}/locations", "List addresses", "companies", {}, []),
    ("get", "/companies/{company_id}/financials", "Get yearly financials", "financials", {}, []),
    ("get", "/companies/{company_id}/officers", "List registered roles", "officers", {}, []),
    ("get", "/companies/{company_id}/changes", "List changes to a record", "change_history", PAGE, []),
    ("get", "/industries", "List industry codes", "companies", {}, []),
    ("post", "/exports", "Create a bulk export", "exports", FILTERS, []),
    ("get", "/exports/{export_id}", "Check a bulk export", "exports", {}, []),
    ("get", "/usage", "Get this month's usage", "companies", {}, []),
]


def build() -> dict:
    paths: dict = {}
    for method, path, summary, feature, query, required in ENDPOINTS:
        params = [{"name": n, "in": "query", "required": n in required, "schema": s} for n, s in query.items()]
        for name in ("company_id", "export_id"):
            if "{" + name + "}" in path:
                prefix = "co" if name == "company_id" else "ex"
                params.append({"name": name, "in": "path", "required": True,
                               "schema": {"type": "string", "pattern": f"^{prefix}_[0-9]+$"}})
        ok = "202" if method == "post" else "200"
        responses = {ok: {"description": "Success"}}
        if fields := RESPONSES.get(path):
            responses[ok]["content"] = {"application/json": {"schema": {"type": "object", "required": list(fields) if "company_id" in path else [], "properties": fields}}}
        for status, codes in ERRORS.items():
            responses[status] = {"description": "Error code: " + ", ".join(codes), "x-error-codes": codes}
        paths.setdefault(path, {})[method] = {
            "summary": summary, "operationId": method + path.replace("/", "_").replace("{", "").replace("}", ""),
            "x-feature": feature, "parameters": params, "responses": responses,
        }
    return {
        "openapi": "3.0.3",
        "info": {"title": "Larkfield Data API", "version": "1.0.0", "description": "A fictional API. All data is made up."},
        "servers": [{"url": "https://api.larkfield.example/v1"}],
        "security": [{"ApiKey": []}],
        "components": {"securitySchemes": {"ApiKey": {"type": "apiKey", "in": "header", "name": "X-Api-Key"}}},
        "paths": paths,
    }


def write() -> None:
    (ROOT / "data/openapi.json").write_text(json.dumps(build(), indent=2) + "\n")
