# Python conventions

## Version and project tooling

- New projects target Python 3.12. Existing projects follow their declared `requires-python` and deployment runtime.
- Use `uv` to create environments, resolve dependencies, run tools, and maintain `uv.lock` in new projects. Prefer `uv add`/`uv add --dev` over hand-editing resolved dependency pins.
- Declare Ruff, pytest, and mypy configuration in `pyproject.toml`. Avoid overlapping formatters or linters unless the repository has an established reason.
- Pin compatible versions through the project dependency and lock files. Update a dependency only as part of an explicit change, and inspect breaking API changes before adopting a new major version.

## Formatting, names, and types

- Use PEP 8 naming: `snake_case` for modules, functions, methods, and variables; `CapWords` for classes; `UPPER_SNAKE_CASE` for constants.
- Keep functions cohesive and small enough to understand locally. Split by responsibility and boundary, not by an arbitrary line count.
- Add type annotations to every new function and method, including return types. Use precise collection, `TypedDict`, `Protocol`, `Enum`, and dataclass/Pydantic model types where they clarify contracts.
- Represent absence with `None` and an explicit optional type. Avoid ambiguous sentinel values and implicit coercion.
- Prefer immutable value objects for stable domain data when appropriate. Use Pydantic at validation/serialization boundaries, not as a default replacement for every internal type.
- Document public APIs and non-obvious behavior. Comments should explain intent or constraints, not restate the code.
- Run Ruff's configured formatter and linter; fix issues rather than disabling rules broadly. A narrow ignore must include a reason and, when possible, a scope.

## Functions, errors, and dependencies

- Pass dependencies explicitly through constructors or function parameters. Use `Protocol` or small interfaces when doing so improves isolation or testability.
- Avoid module-level mutable state, hidden service locators, import-time network/database connections, and creating clients inside request handlers or graph nodes.
- Use context managers for resource lifetimes. Close async and sync clients in the owning application's lifecycle.
- Raise specific application errors and preserve causes. Do not use bare `except`, return success-shaped values after failures, or expose raw driver exceptions to users.
- Validate external data at ingress. Keep domain invariants close to their domain types or application boundary.

## Async and concurrency

- Use `async def` where a call awaits actual asynchronous I/O. Keep sync utility code sync.
- Do not call blocking clients or `time.sleep` in an event loop. Use async clients, `asyncio.to_thread` for suitable blocking work, or a deliberate worker boundary.
- Do not create unbounded tasks. Set timeouts, cancellation behavior, and concurrency limits for model and service calls.
- Reuse async clients through application lifespan or injected dependencies; do not instantiate a new connection pool for each request or graph node.
- Treat cancellation distinctly from operational failure. Do not convert cancellation into a successful fallback response.

## Tests and checks

- Write pytest tests around observable behavior, boundary conditions, error translation, and serialization contracts.
- Use injected fakes for unit tests; use integration tests for actual PostgreSQL/vector/graph adapters and Docker wiring.
- Avoid asserting private implementation details when public behavior can be asserted instead.
- Keep deterministic tests independent from model-provider calls. Mark and configure any live-service or network-dependent tests explicitly.
- `scripts/check.sh` should run the repository's Ruff, mypy, and pytest commands through `uv` for new projects. Existing projects use their documented checks.
