# Python Agent Development skill

Claude.ai personal skill for Python 3.12 agent, RAG, GraphRAG, semantic-layer, API, and batch development. The repository root is the skill directory, so a clone contains the ready-to-read `SKILL.md` and its `references/` folder. Its `code_style` mode provides a full behavior-preserving structural refactoring workflow.

## Upload to Claude.ai

Upload `python-agent-development.zip` from Claude.ai's Skills settings. The archive has `SKILL.md` at its root and includes the referenced `references/` files. Keep this structure when repackaging so the relative links continue to resolve. After cloning, you can also re-create the archive with `zip -r python-agent-development.zip SKILL.md references`.

## Main defaults

- Python 3.12, `uv`, Ruff, pytest, and mypy for new projects.
- Repository instructions, current code, declared dependencies, and lockfiles take precedence over generic guidance.
- Project layout is required for new projects, but only directories for features the project actually uses are created.
- Central error catalog, distinct public and internal errors, traceable internal diagnostics, and runtime-selectable JSON/text `.log` output.
