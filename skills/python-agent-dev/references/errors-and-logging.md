# Error schema and logging

## Central error catalog

Keep application errors in one central module or package under `src/core/` (for example, `src/core/errors.py`). Each error has a stable schema and is registered once. Use an enum or constants for identifiers rather than repeating string literals.

Recommended contract:

```python
@dataclass(frozen=True)
class ErrorDefinition:
    code: str               # stable machine-readable identifier
    name: str               # stable error type/name
    public_message: str     # safe message for the end user
    http_status: int | None
    retryable: bool
```

An application exception refers to a registered definition and may carry safe structured context for logs. Keep the original cause using Python exception chaining. Never make `str(exception)` contain secrets or raw provider/database payloads if it can cross a public boundary.

Example API response shape:

```json
{
  "error": {
    "code": "RETRIEVAL_TIMEOUT",
    "name": "RetrievalTimeoutError",
    "message": "The search took too long. Please try again.",
    "trace_id": "..."
  }
}
```

The catalog is the source of truth for code/name/message/status/retry policy. API handlers and CLI boundaries translate registered errors consistently; they do not invent their own public message or code. Do not send `retryable` to users unless the API contract requires it.

## Error handling boundaries

- Validate input and raise a clear application error at the boundary where invalid data becomes known.
- Translate third-party exceptions to a registered application error at the adapter or application boundary, preserving the original with `raise ... from exc`.
- Retry only registered/transient failures where retry is safe, bounded, and observable. Do not retry validation, authorization, or non-idempotent operations by default.
- At an API boundary, return the registered public response and correlation ID. At a CLI boundary, show a concise public-safe message and the run/trace ID.
- For an unexpected failure, return a generic internal error to users and retain detailed diagnostics in protected logs.
- Avoid logging the same exception stack at each layer. Add context as it crosses boundaries, then log the full exception once at the layer responsible for reporting it.

## Traceable internal diagnostics

Internal error events should include, where available:

- UTC timestamp, severity, logger/module, event name, and deployment/service name.
- Stable error code and error name, plus original exception type.
- Full traceback and chained causes at the reporting boundary.
- Operation/graph name, node or batch step, adapter/service name, and safe identifiers needed to locate the work.
- `request_id`/`trace_id` and, when tracing is configured, `span_id`; batch work should have a `run_id` or job identifier.
- Safe duration, retry attempt, and outcome metadata for external calls.

Preserve correlation IDs across FastAPI requests, LangGraph nodes, async tasks, and adapter calls using request-scoped/context-aware mechanisms. Do not use user-provided raw values as metric labels. Integrate OpenTelemetry spans when the repository already uses it or the user asks for distributed tracing; do not add a tracing dependency solely for a local exception traceback.

## Log output modes

- Centralize logger setup in one module under `src/infra/` or the existing logging package. Application modules should use named loggers and structured fields, not configure handlers themselves.
- Support runtime selection of `json` and `text` output, for example with `--log-format json|text` or a documented `LOG_FORMAT` environment variable. Follow existing project configuration if it already provides a selector.
- JSON mode emits one JSON object per event, suitable for collection and querying. Text mode emits a readable timestamp, level, logger, message, and correlation identifiers. Both modes must retain the same diagnostic meaning.
- By default, write under `logs/` to a `.log` file (for example, `logs/app.log`). Prefer rotating files or another bounded retention policy for long-running containers. Containers may also write to stdout/stderr for platform log collection; do not make file output the only way to observe a container.
- Choose a predictable default mode for the project and document how to switch modes. The user can choose the mode at launch; do not hard-code one format into every module.
- Include exception information using the logging framework's exception/traceback facility. Avoid building tracebacks manually or flattening away chained causes.

## Privacy and security

Never log passwords, API keys, authorization headers, database URLs with credentials, access tokens, raw retrieved documents, full user prompts, or full request/response bodies by default. Redact sensitive values before serialization. If diagnosing a specific data issue requires payload content, obtain explicit direction, scope it narrowly, and keep retention/access controls in mind.
