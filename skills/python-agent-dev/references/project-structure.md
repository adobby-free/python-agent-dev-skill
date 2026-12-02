# Project structure

## Required layout for new projects

Create the applicable paths from this layout. The layout and directory responsibilities are required when the project has that component; do not create empty folders, stub modules, or no-op entry points for components it does not use.

```text
project/
├── api.py                         # FastAPI app entry point, when an HTTP API exists
├── standalone.py                  # local/CLI agent entry point, when needed
├── pyproject.toml                 # Python package, dependencies, and tool configuration
├── uv.lock                        # generated dependency lock, when using uv
├── src/
│   ├── agent/                     # graph, nodes, state, prompts, agent application logic
│   ├── infra/                     # database, model, vector, graph, and external adapters
│   ├── core/                      # domain types, configuration contracts, errors, shared rules
│   └── semantic/                  # Python runtime interfaces for semantic/metric access
├── batch/                         # scheduled or one-off batch entry points
├── dbt/                           # independent dbt/MetricFlow project, when used
│   ├── dbt_project.yml
│   ├── models/
│   ├── macros/
│   └── tests/
├── scripts/
│   ├── build.sh
│   ├── run.sh
│   └── check.sh
├── tests/
├── Dockerfile
├── docker-compose.yml
└── logs/                           # runtime output only; normally ignored by Git
```

`srcipts` in the initial outline is treated as the typo `scripts`.

## Responsibilities and imports

- `api.py` wires the FastAPI application and lifespan. Keep it a thin composition root; do not put business rules, graph nodes, or database queries in route functions.
- `standalone.py` wires a local or command-line run. Share application logic with the API rather than duplicating it.
- `src/core/` holds stable domain concepts and contracts. It must not import FastAPI, LangChain, database drivers, or concrete infrastructure clients.
- `src/agent/` owns LangGraph topology, typed state, node behavior, and agent-specific orchestration. It calls application/domain interfaces and injected adapters.
- `src/infra/` implements interfaces for PostgreSQL, Weaviate, Neo4j, model providers, file/object stores, and other external systems. Keep driver-specific code here.
- `src/semantic/` owns Python-side access contracts and query/application integration for metrics. dbt models and MetricFlow configuration stay in the root `dbt/` project.
- `batch/` contains thin batch entry points. Put reusable implementation in `src/` and invoke it from batch commands.
- `scripts/` contains shell entry points for build, run, and checks. Scripts should delegate to `uv` and/or `docker compose`, use clear errors, and avoid duplicating business logic.
- `tests/` mirrors the `src/` boundaries where useful. Keep fast unit tests separate from tests requiring Docker services.
- `logs/` is a runtime destination, not source. Add it to `.gitignore`; do not commit generated logs. Create the directory at runtime if file logging is enabled.

Use `__init__.py` where needed for the chosen package discovery and import strategy. Configure `pyproject.toml` so `uv run` and the application entry points can import the `src/` package consistently; do not rely on ad hoc `sys.path` mutation.

## Entry point and container rules

- Entry point files should parse configuration, construct dependencies, invoke the application, and map top-level failures to the standard error/logging policy.
- `scripts/build.sh` builds the Docker image or Compose services used by the project. `scripts/run.sh` starts the intended local service or command. `scripts/check.sh` runs configured formatting/lint, typing, and test checks. Tailor commands to the actual project and make each script executable.
- Keep the Compose file aligned with real dependencies. When used, declare PostgreSQL, Weaviate, and Neo4j Community as services with persistent volumes and health checks as appropriate. Avoid publishing service ports or mounting data beyond what local development requires.
- Never put credentials directly in Compose, scripts, or examples. Provide `.env.example` with placeholders and make `.env` ignored.
- A component that is not in use should not leave an empty directory. A required script can omit a component-specific operation when that component is absent.
