# AXIOM Control Center: first read-only pilot

## What this increment provides

The Control Center is a separate React/TypeScript/Carbon application backed by a
FastAPI read API. It reads existing public versioned AXIOM records and provides a
repository → official result or measured control → evidence journey.

Official DevSecOps and architecture results retain their own runs and baselines.
Measured L1 controls and their matching assurance are a separate view. Source
timestamps are historical; API load time does not refresh them. The first slice
does not include the consolidated staging overlay.

This is the `public_snapshot` pilot. It has no persistent audit writes, provider
calls, live-event subscription, enterprise identity or protected-data access.
The default exposure is loopback. Do not use this profile to serve private
Workbench state or enterprise audit data. A protected shared deployment requires
the identity, authorization and HTTPS work described in the
[development plan](../planning/AXIOM_Control_Center_Codex_Handover_v0_1.md).

## Local Docker start

Prerequisites: a compatible Linux-container runtime with Docker Compose, build
access to the pinned image and package dependencies, and a checkout containing
the intended public source records.

From the repository root:

```bash
docker compose -f deploy/control-center/compose.yaml config --quiet
docker compose -f deploy/control-center/compose.yaml up --build --wait
```

Open `http://127.0.0.1:8088`. The webserver forwards API requests to the internal API
service. The API has no separately published host port. To choose a different
local web port, set `AXIOM_CONTROL_CENTER_PORT` or use the documented Compose
`--env-file` option with a copy of `deploy/control-center/.env.example`.

Check the running read-only journey:

```bash
python3 deploy/control-center/check_http.py http://127.0.0.1:8088
```

Inspect or stop this isolated installation:

```bash
docker compose -f deploy/control-center/compose.yaml logs --tail 100
docker compose -f deploy/control-center/compose.yaml down
```

The initial images contain an explicit allowlist of application code, schemas and
public data. They do not include the complete Git checkout or local Workbench
state. The images and services use non-root users, read-only filesystems and
temporary writable storage. These controls do not substitute for the future
enterprise access boundary.

The data is fixed at image build time. To use a newer accepted snapshot, update
the source checkout intentionally and rebuild the API image. Restarting the
same image does not fetch new consumer results.

### Source identity in the image

The first API image does not contain Git metadata. It exposes the exact source
hashes but reports `source_revision: null` and does not create commit-pinned Git
links without proof. This is an explicit limitation of the first packaged profile.
It does not claim that the image's data is the latest remote state.

### Verification scope

The dedicated `Control Center` GitHub workflow installs the locked application
dependencies, runs focused tests, builds the frontend and runs the Compose images
on an isolated CI runner. Read the actual workflow result for the exact commit;
the existence of the workflow is not evidence that it passed.

If the local development host lacks Docker, native API/browser checks can still
run. Report the missing container execution separately rather than equating
static configuration checks with a successful deployment.

## Native development

Use Python 3.12 and the Node version declared in the root `.node-version`. The
frontend has its own package and lock; it does not replace the root Workbench
regression package.

Create the API environment and install its locked development dependencies:

```bash
python3 -m venv services/control-center-api/.venv
services/control-center-api/.venv/bin/python -m pip install --require-hashes -r services/control-center-api/requirements-dev.lock
```

Start the API from the repository root:

```bash
PYTHONPATH=services/control-center-api services/control-center-api/.venv/bin/python -m uvicorn axiom_control_center.app:create_app --factory --host 127.0.0.1 --port 8767
```

In a second terminal:

```bash
npm --prefix apps/control-center ci --ignore-scripts
npm --prefix apps/control-center run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` to the local API. The development
server is not a production webserver.

`AXIOM_DATA_ROOT` can select a compatible local public-data bundle for the API.
The API implementation and its imported AXIOM library code still require their
expected schema layout. There is no HTTP parameter for arbitrary filesystem paths
or remote URLs. A bundle path must not be used to expand this pilot into private
data service without the later authorization work.

## API contract

| Method and path | Result |
| --- | --- |
| `GET /api/v1/health` | Readiness for the loaded public snapshot. |
| `GET /api/v1/openapi.json` | Machine-readable application contract. |
| `GET /api/v1/repositories` | Repository summaries with separate official and measured results. |
| `GET /api/v1/repositories/{owner}/{name}` | Selected repository and measured controls. |
| `GET /api/v1/repositories/{owner}/{name}/controls/{control_id}` | Selected stored control, matching assurance and bound evidence metadata. |

There is no write endpoint. Unknown repository/control identifiers return a
not-found response; invalid source data must remain an explicit unavailable/error
state rather than being converted into empty successful results. The OpenAPI JSON
is local; no external Swagger/ReDoc assets are required.

## Focused verification

```bash
PYTHONPATH=services/control-center-api services/control-center-api/.venv/bin/python -m unittest discover -s services/control-center-api/tests -v
npm --prefix apps/control-center test
AXIOM_TEST_PYTHON="$PWD/services/control-center-api/.venv/bin/python" npm --prefix apps/control-center run test:integration
npm --prefix apps/control-center run build
```

The integration check starts its own temporary loopback API and exercises React
DOM interactions against real repository data. It uses jsdom and does not verify
browser layout or visual accessibility. Browser and container execution remain
separate checks.

Run the repository's required pinned validation for the intended change:

```bash
./scripts/bootstrap_validation_env.sh
./scripts/validate_all.sh
```

For documentation, prepare the existing documentation environment and run
`.venv-docs/bin/mkdocs build --strict`. Inspect generated changes and retain only
the intended artifacts. Never update accepted evidence just to make a display
appear current.

## Next increments

1. Add enterprise identity and repository-/object-level authorization before any
   protected shared data is connected.
2. Add persistent audit scope, reviewer assessments, findings, actions and stable
   audit snapshots with PostgreSQL, migration and recovery procedures.
3. Connect actual runtime observations and then server-sent updates; keep observed
   activity separate from official accepted results.
4. Integrate additional Dashboard areas through the same explicit data boundary.

See the [ADR](../planning/control-center-foundation-adr.md),
[source inventory](../planning/control-center-source-inventory.md) and
[handover](../planning/AXIOM_Control_Center_Codex_Handover_v0_1.md).
