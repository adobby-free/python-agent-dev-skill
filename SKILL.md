---
name: code_style
description: Use for Python coding and reviews, especially Python 3.12 agent, RAG, GraphRAG, semantic layer, FastAPI, PostgreSQL, and Docker Compose projects. When asked for style refactoring, class-based modularization, structure-only cleanup, code_style, or consistent script layouts, use the behavior-preserving code_style workflow and verify output equivalence before committing.
---

# Python development and code style

Use this skill for Python implementation and refactoring work across agent, RAG, GraphRAG, semantic-layer, API, and batch code. Treat the repository as the source of truth: inspect its instructions, layout, dependency declarations and lockfile, and existing code before editing. Preserve conventions that are already established and do not introduce a second way to solve the same concern without a clear need.

The **code_style refactor workflow is a central mode of this skill**. Use it only when the user asks for a structure-only/style refactor or equivalent wording; ordinary feature work follows the normal development workflow and may change behavior as requested. In code_style mode, behavior preservation, output comparison, bug reporting, and module-by-module verification in [code-style-refactor.md](references/code-style-refactor.md) are required. The externally called public entry method goes at the very bottom of its class; all private execution methods go above it in flow order. Do not replace that workflow with generic formatting or linting.

## 1. Discover before changing

1. Read applicable `CLAUDE.md`, `AGENTS.md`, README, `pyproject.toml`, dependency lockfiles, Docker Compose files, scripts, and nearby code.
2. Identify entry points, component boundaries, existing test and check commands, runtime configuration, and the versions actually pinned for libraries.
3. Follow the repository's own conventions when they are coherent. If a rule conflicts with another, use the project's explicit instructions and working code as evidence, then state the choice briefly.
4. Consult current official documentation only when local files and installed-version evidence do not answer a version-specific question or API behavior is uncertain. Check documentation for the pinned version.
5. Make the smallest change that fits the design. Keep unrelated cleanup and behavior changes out of style-only work.

## 2. Project layout

For a new project, use the required layout and create only the directories and entry points the project needs. A component that the project does not use does not need an empty directory or placeholder file. For an existing project, do not move files solely to match the template; preserve its structure unless the user asks for a migration.

Follow [project-structure.md](references/project-structure.md) for the canonical layout, directory responsibilities, and FastAPI, standalone, batch, dbt, scripts, and logs conventions.

## 3. Python and dependencies

- Target Python 3.12 for new projects. Respect an existing project's declared version and compatibility range.
- For a new project, use `uv`, declare dependencies and tool configuration in `pyproject.toml`, and commit the generated lockfile when the project uses one.
- Use Ruff for linting and formatting, pytest for tests, and mypy for static type checking in new projects. Reuse a repository's configured alternatives rather than adding duplicate tooling.
- Add type annotations to functions, methods, public data structures, and dependency boundaries. Keep types useful and honest; do not silence type errors with `Any`, casts, or ignores just to make a check pass.
- Keep async code async end to end at I/O boundaries. Do not block an event loop with synchronous network, database, filesystem, or subprocess work. Use the async client where the repository's pinned dependency supports it; otherwise isolate blocking work appropriately.
- Prefer constructor/function dependency injection for databases, vector stores, graph stores, model clients, clocks, and external services. Avoid hidden global clients and import-time connections. Keep configuration explicit and secrets out of source control.
- Follow [python-conventions.md](references/python-conventions.md) for naming, typing, testing, dependency injection, and checks.

## 4. Agent, retrieval, and semantic layer boundaries

- Use LangGraph for explicit graph orchestration and state transitions; use LangChain integrations where they fit the pinned project stack. Keep graph state and node inputs/outputs typed, nodes focused, and side effects behind injected adapters.
- Keep retrieval, reranking, prompt assembly, and answer generation as separable steps with observable inputs and outputs. Do not bury database access or framework calls inside core domain rules.
- Keep Weaviate, Neo4j, and PostgreSQL access behind infrastructure adapters. Use Weaviate and Neo4j Community as Docker-hosted services when that matches the project deployment. Do not assume one store replaces the other: document which data and query each owns.
- Keep dbt and MetricFlow definitions in the dedicated root `dbt/` project, separate from Python runtime code in `src/semantic/`. Avoid implementing the same metric definition independently in Python and dbt.
- Keep FastAPI routes thin: validate transport input, call an application/service boundary, and map known errors to stable responses. Keep graph execution and blocking work out of route handlers unless deliberately managed by the runtime.
- Treat Docker Compose as the local build/run contract when the repository uses it. Put service configuration, health checks, volumes, and dependency ordering in Compose; keep credentials in environment/secrets configuration, not committed literals.
- See [agent-and-data-stack.md](references/agent-and-data-stack.md) for detailed boundaries.

## 5. Errors and logs

- Define application error types through a central error schema/registry. Each registered error has a stable `code` and `name`, a safe public message, and any transport metadata needed by the application. Do not invent ad hoc public error codes at call sites.
- Separate errors safe to show users from internal diagnostics. API/CLI responses expose only the registered public code/name/message and a correlation identifier; never return traceback, SQL, credentials, provider payloads, or private document text to users.
- When translating an exception, preserve the cause (`raise DomainError(...) from exc`). Do not swallow unexpected exceptions. Catch errors at boundaries where they can be translated, retried, or reported meaningfully.
- Internal failures must be traceable: record exception type, full traceback and chained causes, useful source/operation context, and request/trace or batch-run identifiers. Re-raise or log once at the boundary that owns the failure; avoid duplicate stack traces at every layer.
- By default, write file logs to a `.log` file under `logs/` (for example, `logs/app.log`). Make JSON and human-readable text selectable at runtime through a documented CLI option or environment setting. Use one logging configuration path for both modes and include timestamps, level, logger, message, and correlation fields in either mode.
- Redact secrets and sensitive user data before logging. Do not log authorization headers, passwords, tokens, raw prompts, retrieved documents, or full request bodies by default. Log safe identifiers, counts, timings, and error metadata instead.
- See [errors-and-logging.md](references/errors-and-logging.md) for the schema, response envelope, format selection, and tracing requirements.

## 6. Change and verification workflow

1. Make a focused change that follows the repository's layering and naming.
2. Add or update tests for changed behavior and important error paths. Keep unit tests isolated with injected fakes; use integration tests for actual adapter wiring and service behavior.
3. Run the repository's documented check command, preferably `scripts/check.sh` when present. For a new project, have that script run the configured Ruff, mypy, and pytest checks through `uv`.
4. Report checks that passed, checks that failed, and checks that could not run. Do not claim an unrun check passed.
5. Do not commit or publish unless the user asks.

## 7. Code style refactoring mode

Activate the dedicated workflow when the user asks for “style refactoring,” “class-ify/modularize as classes,” “structure only,” “code_style,” or asks to make a set of scripts follow one common shape. Preserve calculations and externally visible behavior. Follow every step in [code-style-refactor.md](references/code-style-refactor.md), including baseline results, deterministic-run check, one exemplary module, adapter injection, bug log, per-module comparison, and final report. If the user also asks for behavior changes, separate those from the style-only pass and confirm which changes belong in each pass when they cannot be cleanly separated.

For the complete rules, load the relevant reference files linked above. Prefer the section needed for the current task rather than loading every reference for a small change.
