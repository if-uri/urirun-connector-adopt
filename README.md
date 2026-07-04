# urirun-connector-adopt

`adopt://` is a discovery connector for turning an existing project into a
controlled URI surface without hand-written boilerplate.

It does not start unknown software by itself. It inspects a project directory,
detects integration groups, and returns a deterministic plan:

- `api` - OpenAPI/Swagger/HTTP API projects
- `cli` - Python console scripts, npm bins and command-line tools
- `library` - reusable Python/JS libraries
- `service` - FastAPI/Flask/Uvicorn/HTTP services
- `docker` - Dockerfile and compose projects
- `desktop-app` - browser, screen, KVM, window or desktop automation surfaces
- `mobile-app` - Android/iOS/React Native/Capacitor/Flutter-style projects
- `browser-js` - browser/page SDKs and frontend automation libraries
- `mcp` - Model Context Protocol servers
- `uri-pack` - existing URI capability packs with `manifest.yaml`

The output is meant for the self-managing urirun loop:

```text
NL intent -> adopt:// inspect/scan -> connector/service plan -> explicit generated flow -> contract check
```

## Routes

```text
adopt://host/project/query/inspect
adopt://host/project/query/plan
adopt://host/projects/query/scan
```

## Examples

Inspect one project:

```bash
urirun-adopt inspect --path ~/github/semcod/imgl
```

Plan generated URI groups and contracts:

```bash
urirun-adopt plan --path ~/github/wronai/ocr
```

Scan a local workspace:

```bash
urirun-adopt scan --roots ~/github/tellmesh --maxDepth 1 --limit 30
```

Use from a registry:

```bash
urirun-adopt bindings > adopt.bindings.json
urirun run adopt://host/project/query/inspect adopt.bindings.json \
  --execute \
  --payload '{"path":"~/github/tellmesh/uriimg2nl"}'
```

Use installed connector entry points directly:

```bash
urirun run adopt://host/project/query/plan \
  --entry-points \
  --execute \
  --payload '{"path":"~/github/wronai/ocr"}'
```

## Usage Patterns

### Adopt an existing URI pack

Use this when a project already ships a `manifest.yaml` with URI routes.

```bash
urirun-adopt inspect --path ~/github/tellmesh/uriimg2nl
urirun-adopt plan --path ~/github/tellmesh/uriimg2nl
```

Expected result:

```text
primaryGroup: uri-pack
routes:
  img2nl://{host}/image/latest/query/targets
  img2nl://{host}/image/latest/command/click
  img2nl://{host}/screen/command/capture-click
```

Next step:

```bash
urirun adopt-pack ~/github/tellmesh/uriimg2nl --out /tmp/uriimg2nl.bindings.json
```

### Wrap an OCR project that can run as CLI, service or Docker

```bash
urirun-adopt plan --path ~/github/wronai/ocr
```

Expected groups:

```text
docker, cli, service, api, library
```

Typical generated URI surface:

```text
cli://host/pdf-ocr-processor/command/run
service://host/pdf-ocr-processor/command/start
service://host/pdf-ocr-processor/query/health
docker://host/pdf-ocr-processor/command/up
api://host/pdf-ocr-processor/query/spec
```

### Wrap a desktop/screenshot/OCR library

```bash
urirun-adopt inspect --path ~/github/semcod/imgl
```

Expected groups:

```text
cli, service, desktop-app, api, library
```

Typical generated URI surface:

```text
cli://host/imgl/command/run
desktop://host/imgl/query/state
desktop://host/imgl/command/action
lib://host/imgl/query/call
```

### Find adoptable projects in a workspace

```bash
urirun-adopt scan --roots ~/github/tellmesh --maxDepth 1 --limit 30
urirun-adopt scan --roots ~/github/wronai --maxDepth 1 --limit 30
urirun-adopt scan --roots ~/github/semcod --maxDepth 1 --limit 30
```

### Scan several roots from Python

```bash
/home/tom/github/if-uri/urirun/venv/bin/python - <<'PY'
from urirun_connector_adopt.core import scan_projects

result = scan_projects(
    [
        "~/github/tellmesh",
        "~/github/wronai",
        "~/github/semcod",
    ],
    maxDepth=1,
    limit=50,
)

for project in result["projects"]:
    print(project["path"], "=>", project["primaryGroup"], project["groups"])
PY
```

### Natural-language flow shape

The chat/NL layer should use `adopt://` as the discovery step, then generate a
specific flow. Example:

```yaml
task:
  id: adopt-local-ocr
  title: Reuse local OCR project through URI
steps:
  - id: inspect
    uri: adopt://host/project/query/inspect
    payload:
      path: ~/github/wronai/ocr
  - id: plan
    uri: adopt://host/project/query/plan
    payload:
      path: ~/github/wronai/ocr
  - id: generate
    uri: connector://host/generated/command/create
    payload:
      source: "${steps.plan.plan}"
```

`adopt://` stops at discovery/plan. The generated connector or service owns
actual execution.
```

## Design Rule

This connector discovers and plans. Execution belongs to generated or existing
domain connectors such as `service://`, `docker://`, `screen://`, `ocr://`,
`imgl://`, `browser://`, `mcp://`, or a specific API connector. That keeps broad
routing under control: adoption finds the surface, contracts verify it, and only
then runtime routes execute.
