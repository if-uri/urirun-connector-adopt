# Author: Tom Sapletta · https://tom.sapletta.com
# Part of the ifURI solution.
"""Route contracts for the adopt connector — all query routes, no side-effects.

adopt:// is a read-only discovery surface: it inspects projects, proposes adoption
plans and scans workspaces. No command routes, no reversibility needed.
"""
from __future__ import annotations

from urirun_connectors_toolkit.contract_gate import Contract

# ── schema tokens ────────────────────────────────────────────────────────────
#   "str"/"int"/"bool"/"obj"/"list"  — leaf type
#   "?str"                           — optional key
#   [...] / {...}                    — homogeneous list / object

_GROUP_ITEM = {
    "id": "str",
    "confidence": "int",
    "transport": "?str",
    "runtime": "?str",
    "contract": "?str",
}

_PROJECT_ANALYSIS = {
    "path": "str",
    "name": "str",
    "slug": "str",
    "primaryGroup": "str",
    "groups": [_GROUP_ITEM],
    "metadata": "obj",
    "uriSurface": "list",
    "okToGenerate": "bool",
}

_PROJECT_SUMMARY = {
    "path": "str",
    "name": "str",
    "slug": "str",
    "primaryGroup": "str",
    "groups": "list",
    "routes": "list",
}

CONTRACTS: dict[str, Contract] = {
    "project/query/inspect": Contract(
        version="v1",
        effect="query",
        reversible=False,
        inp={"path": "str", "target": "?str"},
        out={"project": _PROJECT_ANALYSIS},
        errors=("precondition-unmet",),
        examples=(
            {
                "payload": {"path": "~/myproject"},
                "result": {
                    "ok": True,
                    "connector": "adopt",
                    "project": {
                        "path": "~/myproject",
                        "name": "myproject",
                        "slug": "myproject",
                        "primaryGroup": "python",
                        "groups": [{"id": "python", "confidence": 90,
                                    "transport": "process", "runtime": "local-command",
                                    "contract": None}],
                        "metadata": {},
                        "uriSurface": [],
                        "okToGenerate": True,
                    },
                },
            },
        ),
    ),
    "project/query/plan": Contract(
        version="v1",
        effect="query",
        reversible=False,
        inp={"path": "str", "target": "?str", "preferred_scheme": "?str"},
        out={
            "project": _PROJECT_ANALYSIS,
            "plan": {
                "connector": "obj",
                "routes": "list",
                "contracts": "list",
                "runtime": "obj",
                "nextSteps": "list",
            },
        },
        errors=("precondition-unmet",),
        examples=(
            {
                "payload": {"path": "~/myproject"},
                "result": {
                    "ok": True,
                    "connector": "adopt",
                    "project": {
                        "path": "~/myproject",
                        "name": "myproject",
                        "slug": "myproject",
                        "primaryGroup": "python",
                        "groups": [],
                        "metadata": {},
                        "uriSurface": [],
                        "okToGenerate": False,
                    },
                    "plan": {
                        "connector": {"package": "urirun-connector-myproject",
                                      "scheme": "myproject", "sourcePath": "~/myproject",
                                      "primaryGroup": "python", "groups": []},
                        "routes": [],
                        "contracts": [],
                        "runtime": {"transportOptions": [], "runtimeOptions": []},
                        "nextSteps": ["Run connector/service generation from this plan only after selecting the desired groups."],
                    },
                },
            },
        ),
    ),
    "projects/query/scan": Contract(
        version="v1",
        effect="query",
        reversible=False,
        inp={"roots": "list", "maxDepth": "?int", "limit": "?int", "target": "?str"},
        out={
            "count": "int",
            "projects": [_PROJECT_SUMMARY],
            "errors": "list",
        },
        errors=(),
        examples=(
            {
                "payload": {"roots": ["~"], "maxDepth": 1},
                "result": {
                    "ok": True,
                    "connector": "adopt",
                    "count": 1,
                    "projects": [
                        {"path": "~/myproject", "name": "myproject",
                         "slug": "myproject", "primaryGroup": "python",
                         "groups": ["python"], "routes": []}
                    ],
                    "errors": [],
                },
            },
        ),
    ),
}
