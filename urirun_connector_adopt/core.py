# Author: Tom Sapletta · https://tom.sapletta.com
# Part of the ifURI solution.

"""Project adoption connector for urirun.

`adopt://` is intentionally a discovery/planning surface. It answers:

* what kind of thing is this project?
* which URI group should control it?
* what runtime/transport/contract should a generated connector or service use?

It does not execute unknown applications. Execution belongs to generated or
existing domain connectors after an explicit contract is attached.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import urirun

from . import _urirun_compat

CONNECTOR_ID = "adopt"
conn = _urirun_compat.connector(CONNECTOR_ID, scheme="adopt")

ROUTE_INSPECT = "adopt://host/project/query/inspect"
ROUTE_PLAN = "adopt://host/project/query/plan"
ROUTE_SCAN = "adopt://host/projects/query/scan"

SKIP_DIRS = {
    ".git",
    ".hg",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "venv",
}

MARKER_FILES = {
    "pyproject.toml",
    "package.json",
    "Dockerfile",
    "docker-compose.yml",
    "docker-compose.yaml",
    "compose.yml",
    "compose.yaml",
    "manifest.yaml",
    "manifest.yml",
    "connector.manifest.json",
    "openapi.json",
    "openapi.yaml",
    "openapi.yml",
    "swagger.json",
    "swagger.yaml",
    "swagger.yml",
    "pubspec.yaml",
    "capacitor.config.ts",
    "capacitor.config.json",
}

GROUP_PROFILES: dict[str, dict[str, Any]] = {
    "api": {
        "scheme": "api",
        "transport": "http",
        "runtime": "remote-or-local-service",
        "contract": "HTTP status/schema check before command routes execute",
    },
    "cli": {
        "scheme": "cli",
        "transport": "process",
        "runtime": "local-command",
        "contract": "exit code, stdout JSON shape and optional artifact existence",
    },
    "library": {
        "scheme": "lib",
        "transport": "local-function-subprocess",
        "runtime": "python-or-js-library",
        "contract": "importable module/function and typed input schema",
    },
    "service": {
        "scheme": "service",
        "transport": "http-or-process",
        "runtime": "long-running-process",
        "contract": "start returns pid/port and health endpoint answers",
    },
    "docker": {
        "scheme": "docker",
        "transport": "docker",
        "runtime": "container-or-compose",
        "contract": "container running, port ready and health check passes",
    },
    "desktop-app": {
        "scheme": "desktop",
        "transport": "kvm-screen-cdp",
        "runtime": "desktop-session",
        "contract": "screenshot/OCR/action result confirms visible state",
    },
    "mobile-app": {
        "scheme": "mobile",
        "transport": "adb-ios-webrtc-http",
        "runtime": "mobile-device-or-browser",
        "contract": "device/session reachable and action-visible state confirms",
    },
    "browser-js": {
        "scheme": "browser",
        "transport": "cdp-js-sdk",
        "runtime": "browser-page",
        "contract": "tab/page state and DOM/action result confirm",
    },
    "mcp": {
        "scheme": "mcp",
        "transport": "stdio-or-http",
        "runtime": "mcp-server",
        "contract": "tools/list responds and selected tool schema validates",
    },
    "uri-pack": {
        "scheme": "uri",
        "transport": "urirun-bindings",
        "runtime": "capability-pack",
        "contract": "manifest adopts and compiled routes dispatch in dry-run",
    },
    "connector": {
        "scheme": "connector",
        "transport": "urirun-bindings",
        "runtime": "urirun-connector",
        "contract": "manifest/bindings compile and smoke routes pass",
    },
}


def _expand_path(path: str | os.PathLike[str]) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(str(path)))).resolve()


def _slug(value: str, fallback: str = "project") -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", str(value).casefold()).strip("-")
    return slug or fallback


def _read_text(path: Path, limit: int = 256_000) -> str:
    try:
        return path.read_text(encoding="utf-8")[:limit]
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="ignore")[:limit]


def _read_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(_read_text(path))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_toml(path: Path) -> dict[str, Any]:
    try:
        import tomllib
    except ModuleNotFoundError:  # pragma: no cover - py<3.11
        import tomli as tomllib  # type: ignore

    try:
        data = tomllib.loads(_read_text(path))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _read_yamlish(path: Path) -> dict[str, Any]:
    text = _read_text(path)
    try:
        import yaml  # type: ignore

        data = yaml.safe_load(text)
        return data if isinstance(data, dict) else {}
    except Exception:  # noqa: BLE001 - PyYAML is optional and manifests are often simple.
        out: dict[str, Any] = {}
        for key in ("id", "name", "scheme"):
            match = re.search(rf"(?m)^\s*{re.escape(key)}\s*:\s*['\"]?([^'\"\n#]+)", text)
            if match:
                out[key] = match.group(1).strip()
        patterns = re.findall(r"(?m)^\s*pattern\s*:\s*['\"]?([^'\"\n#]+)", text)
        if patterns:
            out["uri_patterns"] = [{"pattern": item.strip()} for item in patterns]
        return out


def _strings(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [str(k) for k in value] + [str(v) for v in value.values() if isinstance(v, str)]
    if isinstance(value, (list, tuple, set)):
        return [str(item) for item in value]
    return [str(value)]


def _terms(*values: Any) -> set[str]:
    text = " ".join(item for value in values for item in _strings(value)).casefold()
    return set(re.findall(r"[a-z0-9][a-z0-9._-]{1,}", text))


def _add_group(groups: dict[str, dict[str, Any]], group: str, confidence: int, evidence: str) -> None:
    profile = GROUP_PROFILES[group]
    existing = groups.get(group)
    if existing is None:
        groups[group] = {
            "id": group,
            "confidence": int(confidence),
            "scheme": profile["scheme"],
            "transport": profile["transport"],
            "runtime": profile["runtime"],
            "contract": profile["contract"],
            "evidence": [evidence],
        }
        return
    existing["confidence"] = max(int(existing.get("confidence") or 0), int(confidence))
    if evidence not in existing["evidence"]:
        existing["evidence"].append(evidence)


def _marker_paths(base: Path) -> dict[str, list[str]]:
    markers: dict[str, list[str]] = {}
    for name in MARKER_FILES:
        found = []
        direct = base / name
        if direct.exists():
            found.append(str(direct.relative_to(base)))
        if name in {"manifest.yaml", "manifest.yml", "connector.manifest.json"}:
            for path in sorted(base.glob(f"*/{name}"))[:20]:
                found.append(str(path.relative_to(base)))
        if found:
            markers[name] = found
    for name, pattern in {
        "openapi": "openapi.*",
        "swagger": "swagger.*",
        "compose": "*compose*.yml",
        "compose-yaml": "*compose*.yaml",
    }.items():
        found = [str(path.relative_to(base)) for path in sorted(base.glob(pattern)) if path.is_file()]
        if found:
            markers.setdefault(name, []).extend(found[:20])
    return markers


def _manifest_routes(manifest: dict[str, Any]) -> list[str]:
    routes: set[str] = set()
    for item in manifest.get("routes") or []:
        if isinstance(item, str) and "://" in item:
            routes.add(item)
        elif isinstance(item, dict) and "://" in str(item.get("uri") or ""):
            routes.add(str(item["uri"]))
    for item in manifest.get("uri_patterns") or []:
        if isinstance(item, str) and "://" in item:
            routes.add(item)
        elif isinstance(item, dict) and "://" in str(item.get("pattern") or ""):
            routes.add(str(item["pattern"]))
    return sorted(routes)


def _inspect_pyproject(base: Path, groups: dict[str, dict[str, Any]], meta: dict[str, Any]) -> None:
    pyproject = base / "pyproject.toml"
    if not pyproject.exists():
        return
    data = _read_toml(pyproject)
    project = data.get("project") if isinstance(data.get("project"), dict) else {}
    tool = data.get("tool") if isinstance(data.get("tool"), dict) else {}
    scripts = project.get("scripts") if isinstance(project.get("scripts"), dict) else {}
    entry_points = project.get("entry-points") if isinstance(project.get("entry-points"), dict) else {}
    deps = _strings(project.get("dependencies")) + _strings(project.get("optional-dependencies"))
    names = _terms(project.get("name"), project.get("description"), deps, scripts, entry_points)

    meta["python"] = {
        "name": project.get("name") or base.name,
        "description": project.get("description") or "",
        "scripts": sorted(scripts),
        "entryPointGroups": sorted(entry_points),
        "hasToolUrirun": isinstance(tool.get("urirun"), dict),
    }

    _add_group(groups, "library", 55, "pyproject.toml declares a Python project")
    if scripts:
        _add_group(groups, "cli", 85, f"project.scripts: {', '.join(sorted(scripts)[:8])}")
    if isinstance(tool.get("urirun"), dict):
        _add_group(groups, "uri-pack", 90, "[tool.urirun] can be adopted by urirun adopt-pack")
    if any("mcp" in item for item in names):
        _add_group(groups, "mcp", 85, "Python metadata references MCP")
    if names & {"fastapi", "uvicorn", "flask", "django", "starlette", "serve", "server", "web"}:
        _add_group(groups, "service", 75, "Python metadata contains web/service runtime terms")
        _add_group(groups, "api", 60, "Python service can expose an API surface")
    if names & {"desktop", "screen", "screenshot", "kvm", "rdp", "vnc", "browser", "window", "pyautogui", "mss"}:
        _add_group(groups, "desktop-app", 70, "Python metadata contains desktop/screen automation terms")
    if names & {"mobile", "android", "ios", "adb"}:
        _add_group(groups, "mobile-app", 70, "Python metadata contains mobile/device terms")


def _pj_add_groups(data: dict[str, Any], bins, scripts, names: set, groups: dict) -> None:
    if data.get("main") or data.get("module") or data.get("exports"):
        _add_group(groups, "library", 55, "package.json declares JS module entry points")
    if bins:
        _add_group(groups, "cli", 80, "package.json declares npm bin")
    if scripts:
        _add_group(groups, "cli", 50, f"package.json scripts: {', '.join(sorted(scripts)[:8])}")
    if isinstance(data.get("urirun"), dict):
        _add_group(groups, "uri-pack", 90, "package.json contains urirun adoption metadata")
    if data.get("browser") or names & {"browser", "webextension", "dom", "frontend", "streamware", "playwright", "puppeteer"}:
        _add_group(groups, "browser-js", 75, "package.json contains browser/page automation terms")
    if names & {"electron", "tauri", "desktop", "window", "screen"}:
        _add_group(groups, "desktop-app", 80, "package.json contains desktop app terms")
    if names & {"react-native", "expo", "capacitor", "cordova", "android", "ios", "mobile"}:
        _add_group(groups, "mobile-app", 85, "package.json contains mobile app terms")
    if names & {"fastify", "express", "hono", "server", "serve", "api"}:
        _add_group(groups, "service", 70, "package.json contains service runtime terms")
        _add_group(groups, "api", 60, "JS service can expose an API surface")
    if "mcp" in names:
        _add_group(groups, "mcp", 85, "package.json references MCP")


def _inspect_package_json(base: Path, groups: dict[str, dict[str, Any]], meta: dict[str, Any]) -> None:
    package_json = base / "package.json"
    if not package_json.exists():
        return
    data = _read_json(package_json)
    deps: dict[str, Any] = {}
    for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        if isinstance(data.get(key), dict):
            deps.update(data[key])
    scripts = data.get("scripts") if isinstance(data.get("scripts"), dict) else {}
    bins = data.get("bin") if isinstance(data.get("bin"), (dict, str)) else {}
    names = _terms(data.get("name"), data.get("description"), deps, scripts, data.get("keywords"))
    meta["node"] = {
        "name": data.get("name") or base.name,
        "description": data.get("description") or "",
        "scripts": sorted(scripts),
        "bin": sorted(bins) if isinstance(bins, dict) else ([str(data.get("name") or base.name)] if bins else []),
        "hasUrirun": isinstance(data.get("urirun"), dict),
    }
    _pj_add_groups(data, bins, scripts, names, groups)


def _inspect_files(base: Path, groups: dict[str, dict[str, Any]], meta: dict[str, Any]) -> None:
    markers = _marker_paths(base)
    meta["markers"] = markers

    if any(name in markers for name in ("Dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml", "compose", "compose-yaml")):
        _add_group(groups, "docker", 90, "Dockerfile or compose file present")
        _add_group(groups, "service", 55, "containerized projects usually expose a service lifecycle")
    if any(name in markers for name in ("openapi.json", "openapi.yaml", "openapi.yml", "swagger.json", "swagger.yaml", "swagger.yml", "openapi", "swagger")):
        _add_group(groups, "api", 90, "OpenAPI/Swagger file present")
    if "connector.manifest.json" in markers or base.name.startswith("urirun-connector-"):
        _add_group(groups, "connector", 95, "urirun connector manifest or package name present")
    if any(name in markers for name in ("pubspec.yaml", "capacitor.config.ts", "capacitor.config.json")):
        _add_group(groups, "mobile-app", 80, "mobile app marker file present")
    if (base / "android").is_dir() or (base / "ios").is_dir():
        _add_group(groups, "mobile-app", 85, "android/ios project directory present")

    manifest_paths: list[Path] = []
    for key in ("manifest.yaml", "manifest.yml"):
        for rel in markers.get(key, []):
            manifest_paths.append(base / rel)
    uri_routes: list[str] = []
    uri_schemes: set[str] = set()
    for manifest_path in manifest_paths[:20]:
        manifest = _read_yamlish(manifest_path)
        routes = _manifest_routes(manifest)
        scheme = str(manifest.get("scheme") or "").strip()
        if scheme:
            uri_schemes.add(scheme)
        if routes or scheme:
            _add_group(groups, "uri-pack", 90, f"{manifest_path.relative_to(base)} declares URI capability metadata")
            uri_routes.extend(routes)
    if uri_routes or uri_schemes:
        meta["uriPack"] = {"schemes": sorted(uri_schemes), "routes": sorted(set(uri_routes))[:50]}


def _suggested_uri_surface(project_slug: str, groups: list[dict[str, Any]], target: str, meta: dict[str, Any]) -> list[dict[str, Any]]:
    surface: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(uri: str, kind: str, label: str, group: str) -> None:
        if uri in seen:
            return
        seen.add(uri)
        surface.append({"uri": uri, "kind": kind, "label": label, "group": group})

    uri_pack = meta.get("uriPack") if isinstance(meta.get("uriPack"), dict) else {}
    for route in uri_pack.get("routes") or []:
        add(str(route), "query" if "/query/" in str(route) else "command", "Adopted URI pack route", "uri-pack")

    group_ids = {str(group["id"]) for group in groups}
    if "api" in group_ids:
        add(f"api://{target}/{project_slug}/query/spec", "query", "Read API specification or route map", "api")
        add(f"api://{target}/{project_slug}/command/request", "command", "Call an API endpoint through a declarative route", "api")
    if "cli" in group_ids:
        add(f"cli://{target}/{project_slug}/command/run", "command", "Run an adopted CLI command with a contract", "cli")
    if "library" in group_ids:
        add(f"lib://{target}/{project_slug}/query/call", "query", "Call a pure library function through a local-function adapter", "library")
    if "service" in group_ids:
        add(f"service://{target}/{project_slug}/command/start", "command", "Start the service", "service")
        add(f"service://{target}/{project_slug}/query/health", "query", "Check service health", "service")
        add(f"service://{target}/{project_slug}/command/restart", "command", "Restart or replace the service on the same port", "service")
    if "docker" in group_ids:
        add(f"docker://{target}/{project_slug}/command/up", "command", "Start docker/compose runtime", "docker")
        add(f"docker://{target}/{project_slug}/query/ps", "query", "Inspect docker/compose runtime", "docker")
    if "desktop-app" in group_ids:
        add(f"desktop://{target}/{project_slug}/query/state", "query", "Observe desktop/app state via screen/OCR/CDP", "desktop-app")
        add(f"desktop://{target}/{project_slug}/command/action", "command", "Perform a guarded desktop action", "desktop-app")
    if "mobile-app" in group_ids:
        add(f"mobile://{target}/{project_slug}/query/state", "query", "Observe mobile app/device state", "mobile-app")
        add(f"mobile://{target}/{project_slug}/command/action", "command", "Perform a guarded mobile action", "mobile-app")
    if "browser-js" in group_ids:
        add(f"browser://{target}/{project_slug}/query/page-state", "query", "Read browser/page state", "browser-js")
        add(f"browser://{target}/{project_slug}/command/run-js", "command", "Run a page SDK action", "browser-js")
    if "mcp" in group_ids:
        add(f"mcp://{target}/{project_slug}/query/tools", "query", "List MCP tools", "mcp")
        add(f"mcp://{target}/{project_slug}/command/call", "command", "Call selected MCP tool", "mcp")
    if "connector" in group_ids:
        add(f"connector://{target}/{project_slug}/query/manifest", "query", "Read connector manifest and binding surface", "connector")
        add(f"connector://{target}/{project_slug}/command/verify", "command", "Run connector verification contract", "connector")
    return surface


def _project_name(base: Path, meta: dict[str, Any]) -> str:
    for section in ("python", "node"):
        value = meta.get(section)
        if isinstance(value, dict) and value.get("name"):
            return str(value["name"])
    return base.name


def analyze_project(path: str, target: str = "host") -> dict[str, Any]:
    base = _expand_path(path)
    if not base.exists():
        raise FileNotFoundError(str(base))
    if base.is_file():
        base = base.parent

    groups: dict[str, dict[str, Any]] = {}
    meta: dict[str, Any] = {}
    _inspect_pyproject(base, groups, meta)
    _inspect_package_json(base, groups, meta)
    _inspect_files(base, groups, meta)

    name = _project_name(base, meta)
    project_slug = _slug(name or base.name)
    sorted_groups = sorted(groups.values(), key=lambda item: (-int(item["confidence"]), str(item["id"])))
    uri_surface = _suggested_uri_surface(project_slug, sorted_groups, target, meta)
    primary_group = sorted_groups[0]["id"] if sorted_groups else "unknown"

    return {
        "path": str(base),
        "name": name,
        "slug": project_slug,
        "primaryGroup": primary_group,
        "groups": sorted_groups,
        "metadata": meta,
        "uriSurface": uri_surface,
        "okToGenerate": bool(sorted_groups),
    }


def _plan_next_steps(group_ids: list[str]) -> list[str]:
    steps = [
        "Run connector/service generation from this plan only after selecting the desired groups.",
        "Attach a realization contract before any command route is allowed to execute.",
        "Prefer existing URI packs and connector manifests over wrapping raw commands.",
    ]
    if "uri-pack" in group_ids:
        steps.insert(0, "Use `urirun adopt-pack <path>` for manifest.yaml capability packs.")
    if "api" in group_ids:
        steps.append("For OpenAPI/HTTP APIs, generate a declarative fetch connector with environments in .env.")
    if "docker" in group_ids or "service" in group_ids:
        steps.append("Expose lifecycle as service:// start/stop/restart/health with same-port replace semantics.")
    if "desktop-app" in group_ids or "mobile-app" in group_ids:
        steps.append("Expose observation routes first, then guarded action routes that verify visible state.")
    return steps


def _plan_runtime(groups: list) -> dict[str, Any]:
    valid = [g for g in groups if isinstance(g, dict)]
    return {
        "transportOptions": sorted({str(g["transport"]) for g in valid if g.get("transport")}),
        "runtimeOptions": sorted({str(g["runtime"]) for g in valid if g.get("runtime")}),
    }


def _plan_for_analysis(analysis: dict[str, Any], preferred_scheme: str = "") -> dict[str, Any]:
    project_slug = analysis["slug"]
    groups = analysis.get("groups") or []
    group_ids = [str(group.get("id")) for group in groups if isinstance(group, dict)]
    primary = str(analysis.get("primaryGroup") or "project")
    scheme = _slug(preferred_scheme or (GROUP_PROFILES.get(primary, {}).get("scheme") or project_slug), project_slug)
    return {
        "connector": {
            "package": f"urirun-connector-{project_slug}",
            "scheme": scheme,
            "sourcePath": analysis["path"],
            "primaryGroup": primary,
            "groups": group_ids,
        },
        "routes": analysis.get("uriSurface") or [],
        "contracts": [
            {"group": group["id"], "contract": group["contract"]}
            for group in groups
            if isinstance(group, dict) and group.get("contract")
        ],
        "runtime": _plan_runtime(groups),
        "nextSteps": _plan_next_steps(group_ids),
    }


def _candidate_dirs(root: Path, max_depth: int) -> list[Path]:
    out: list[Path] = []
    if any((root / marker).exists() for marker in MARKER_FILES) or root.name.startswith("urirun-connector-"):
        out.append(root)
    if max_depth <= 0:
        return out
    queue: list[tuple[Path, int]] = [(root, 0)]
    seen = {root.resolve()}
    while queue:
        current, depth = queue.pop(0)
        if depth >= max_depth:
            continue
        try:
            children = sorted(path for path in current.iterdir() if path.is_dir())
        except OSError:
            continue
        for child in children:
            if child.name in SKIP_DIRS or child.name.startswith(".") and child.name not in {".urisys"}:
                continue
            resolved = child.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            if any((child / marker).exists() for marker in MARKER_FILES) or child.name.startswith("urirun-connector-"):
                out.append(child)
            queue.append((child, depth + 1))
    return sorted(set(out))


@conn.handler("project/query/inspect", isolated=True, meta={"label": "Inspect a local project for URI adoption"})
def inspect_project(path: str, target: str = "host") -> dict[str, Any]:
    """Inspect one local project and return capability groups plus suggested URI surface."""
    try:
        analysis = analyze_project(path, target=target)
    except Exception as exc:  # noqa: BLE001 - connector route must return structured JSON.
        return urirun.fail(str(exc), path=path)
    return urirun.ok(project=analysis)


@conn.handler("project/query/plan", isolated=True, meta={"label": "Plan connector/service adoption for a local project"})
def plan_project(path: str, target: str = "host", preferred_scheme: str = "") -> dict[str, Any]:
    """Return the generation plan for one project: connector id, URI groups and contracts."""
    try:
        analysis = analyze_project(path, target=target)
        plan = _plan_for_analysis(analysis, preferred_scheme=preferred_scheme)
    except Exception as exc:  # noqa: BLE001
        return urirun.fail(str(exc), path=path)
    return urirun.ok(project=analysis, plan=plan)


@conn.handler("projects/query/scan", isolated=True, meta={"label": "Scan workspace roots for adoptable projects"})
def scan_projects(roots: list[str] | str, maxDepth: int = 1, limit: int = 50, target: str = "host") -> dict[str, Any]:
    """Scan one or more workspace roots and summarize adoptable projects."""
    root_values = [roots] if isinstance(roots, str) else list(roots or [])
    projects: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    for root_value in root_values:
        root = _expand_path(root_value)
        if not root.exists():
            errors.append({"root": str(root), "error": "root does not exist"})
            continue
        for candidate in _candidate_dirs(root, max(0, int(maxDepth))):
            if len(projects) >= int(limit):
                break
            try:
                analysis = analyze_project(str(candidate), target=target)
            except Exception as exc:  # noqa: BLE001
                errors.append({"root": str(root), "path": str(candidate), "error": str(exc)})
                continue
            if analysis.get("groups"):
                projects.append({
                    "path": analysis["path"],
                    "name": analysis["name"],
                    "slug": analysis["slug"],
                    "primaryGroup": analysis["primaryGroup"],
                    "groups": [group["id"] for group in analysis["groups"]],
                    "routes": [route["uri"] for route in analysis["uriSurface"][:10]],
                })
        if len(projects) >= int(limit):
            break
    return urirun.ok(count=len(projects), projects=projects, errors=errors)


def urirun_bindings() -> dict[str, Any]:
    return conn.bindings()

@conn.handler("adopt://host/doctor/query/report", isolated=True, meta={"label": "Connector readiness report"})
def doctor() -> dict[str, Any]:
    """Return a safe, read-only connector readiness report for CI smoke tests."""
    return {
        "ok": True,
        "connector": CONNECTOR_ID,
        "version": _connector_version(),
        "status": "ready",
    }


def _connector_version() -> str:
    try:
        from importlib.metadata import version

        return version("urirun-connector-adopt")
    except Exception:
        return "0.1.0"


def connector_manifest() -> dict[str, Any]:
    return conn.manifest(_urirun_compat.load_manifest(__package__))


def main(argv: list[str] | None = None) -> int:
    return conn.cli(argv, manifest_prose=_urirun_compat.load_manifest(__package__))


if __name__ == "__main__":
    raise SystemExit(main())
