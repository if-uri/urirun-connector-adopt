from __future__ import annotations

import json

import urirun
from urirun import v2
from urirun_connector_adopt import connector_manifest, inspect_project, plan_project, scan_projects, urirun_bindings

ROUTE_INSPECT = "adopt://host/project/query/inspect"
ROUTE_PLAN = "adopt://host/project/query/plan"
ROUTE_SCAN = "adopt://host/projects/query/scan"
ROUTE_DOCTOR = "adopt://host/doctor/query/report"
ALL_ROUTES = {ROUTE_INSPECT, ROUTE_PLAN, ROUTE_SCAN, ROUTE_DOCTOR}


def test_bindings_compile_and_manifest_is_serializable() -> None:
    bindings = urirun_bindings()["bindings"]
    assert set(bindings) == ALL_ROUTES
    registry = v2.compile_registry(urirun_bindings())
    assert {route["uri"] for route in v2.list_routes(registry)} >= ALL_ROUTES

    manifest = connector_manifest()
    assert manifest["id"] == "adopt"
    assert set(manifest["routes"]) == ALL_ROUTES
    json.dumps(manifest)


def test_inspects_python_service_cli_project(tmp_path) -> None:
    (tmp_path / "pyproject.toml").write_text(
        """
[project]
name = "demo-api"
description = "FastAPI MCP desktop screen helper"
dependencies = ["fastapi", "uvicorn", "mss"]

[project.scripts]
demo-api = "demo.cli:main"
demo-mcp = "demo.mcp:main"
""".strip(),
        encoding="utf-8",
    )

    result = inspect_project(str(tmp_path))
    assert result["ok"] is True
    project = result["project"]
    groups = {group["id"] for group in project["groups"]}
    assert {"cli", "service", "api", "library", "desktop-app", "mcp"} <= groups
    assert "cli://host/demo-api/command/run" in {route["uri"] for route in project["uriSurface"]}


def test_inspects_package_json_desktop_mobile_browser_project(tmp_path) -> None:
    (tmp_path / "package.json").write_text(
        json.dumps({
            "name": "page-control",
            "description": "browser automation library",
            "main": "src/index.js",
            "bin": {"page-control": "bin/page-control.js"},
            "dependencies": {
                "electron": "^30.0.0",
                "@capacitor/core": "^6.0.0",
                "playwright": "^1.0.0",
            },
            "scripts": {"start": "node server.js"},
        }),
        encoding="utf-8",
    )

    project = inspect_project(str(tmp_path))["project"]
    groups = {group["id"] for group in project["groups"]}
    assert {"cli", "library", "browser-js", "desktop-app", "mobile-app"} <= groups
    assert "browser://host/page-control/query/page-state" in {route["uri"] for route in project["uriSurface"]}


def test_inspects_uri_pack_manifest_and_docker(tmp_path) -> None:
    (tmp_path / "manifest.yaml").write_text(
        """
id: uriocr
scheme: ocr
uri_patterns:
  - pattern: ocr://{host}/image/query/text
    kind: query
""".strip(),
        encoding="utf-8",
    )
    (tmp_path / "Dockerfile").write_text("FROM python:3.13-slim\n", encoding="utf-8")

    result = plan_project(str(tmp_path))
    assert result["ok"] is True
    groups = {group["id"] for group in result["project"]["groups"]}
    assert {"uri-pack", "docker", "service"} <= groups
    route_uris = {route["uri"] for route in result["plan"]["routes"]}
    assert "ocr://{host}/image/query/text" in route_uris
    assert any(step.startswith("Use `urirun adopt-pack") for step in result["plan"]["nextSteps"])


def test_scan_projects_is_bounded(tmp_path) -> None:
    first = tmp_path / "one"
    second = tmp_path / "two"
    ignored = tmp_path / "node_modules" / "bad"
    first.mkdir()
    second.mkdir()
    ignored.mkdir(parents=True)
    (first / "pyproject.toml").write_text("[project]\nname='one'\n", encoding="utf-8")
    (second / "package.json").write_text('{"name":"two","bin":"cli.js"}', encoding="utf-8")
    (ignored / "pyproject.toml").write_text("[project]\nname='bad'\n", encoding="utf-8")

    result = scan_projects(str(tmp_path), maxDepth=2)
    assert result["ok"] is True
    names = {project["name"] for project in result["projects"]}
    assert names == {"one", "two"}


def test_runtime_executes_inspect_from_compiled_registry(tmp_path) -> None:
    (tmp_path / "Dockerfile").write_text("FROM scratch\n", encoding="utf-8")
    registry = urirun.compile_registry(json.loads(json.dumps(urirun_bindings())))

    env = v2.run(
        ROUTE_INSPECT,
        registry,
        payload={"path": str(tmp_path)},
        mode="execute",
        policy=urirun.policy(allow=["adopt://*"]),
    )

    assert env["ok"] is True
    data = urirun.result_data(env)
    assert data["project"]["primaryGroup"] == "docker"
