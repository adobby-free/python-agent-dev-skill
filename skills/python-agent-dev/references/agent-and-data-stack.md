# Agent and data stack boundaries

Use the versions in `pyproject.toml` and the lockfile. Framework-specific APIs change; inspect local usage first and consult the official documentation for the pinned version only when necessary.

## LangGraph and LangChain

- Use LangGraph to model multi-step or stateful agent workflows as an explicit graph. Keep state typed, minimal, and limited to data needed by later nodes.
- Keep each node focused on one transition or operation. Node inputs, outputs, retry behavior, and side effects should be understandable without reading the whole graph.
- Put graph construction in a composition/wiring function. Inject model clients, retrieval services, checkpointers, and other dependencies; avoid constructing hidden clients at module import time.
- Use LangChain components where they provide a useful integration or abstraction in the existing stack. Keep application/domain contracts independent of framework-specific objects when practical.
- Make retries, timeouts, human approval, checkpointing, and tool permissions explicit. Avoid retries for non-idempotent side effects unless idempotency is handled.
- Keep prompt templates versioned and test important formatting/structured-output contracts. Do not log raw prompts or user context by default.

## RAG and GraphRAG stores

- Treat ingestion, chunking, embedding, indexing, retrieval, reranking, and answer synthesis as distinguishable responsibilities.
- Define stable document/chunk identifiers and metadata fields. Version embedding model, dimensions, chunking configuration, and index/schema changes where they affect stored data.
- Put Weaviate calls behind a vector-store adapter. For Docker-hosted Weaviate, centralize endpoint, authentication, collection/schema, and client lifecycle configuration.
- Put Neo4j Community calls behind a graph-store adapter. Keep Cypher and graph schema/migration concerns near that adapter, and use parameterized queries.
- Make it explicit which facts/relationships live in Neo4j and which vector representations live in Weaviate. If both are queried, define how identifiers and metadata link results.
- Keep PostgreSQL for relational application state and transactional records unless the project explicitly assigns it a different role. Use parameterized SQL and transaction boundaries.
- Return retrieval provenance (source IDs and safe metadata) to application code so answers can be traced to retrieved evidence. Apply authorization and tenant filters before exposing retrieved data.

## Semantic layer: dbt and MetricFlow

- Keep the dbt project at root `dbt/`, including `dbt_project.yml`, models, macros, tests, and MetricFlow semantic definitions supported by the pinned dbt/MetricFlow versions.
- Treat dbt models and semantic definitions as versioned contracts. Add tests for important keys, relationships, accepted values, and metric assumptions.
- Keep Python code in `src/semantic/` focused on invoking/querying the semantic layer and mapping results to application types. Do not duplicate metric formulas in API or agent code.
- Make warehouse/database target configuration environment-driven. Never commit credentials.
- Use the existing project command for dbt validation and runs; do not assume a particular adapter plugin or CLI extension without checking the lockfile.

## FastAPI and Docker Compose

- Keep FastAPI route functions concerned with HTTP input/output and dependency wiring. Put orchestration in application services and map registered errors centrally.
- Use lifespan hooks for long-lived async clients and close them cleanly. Do not run blocking database or provider calls directly on the event loop.
- Keep request/response models explicit and separate from internal domain types when the boundary has different stability or privacy needs.
- Use Docker Compose for a reproducible local stack when the project needs PostgreSQL, Weaviate, Neo4j Community, or the application container. Add health checks and persistent volumes where needed.
- Keep application and infrastructure configuration outside source code. Provide safe placeholders in `.env.example`, and exclude `.env`, database volumes, and generated logs from Git.
