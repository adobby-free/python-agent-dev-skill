# Code style refactoring: structure only

## Goal and activation

Use this workflow only for behavior-preserving refactors: the goal is for a new reader to follow the complete execution flow from top to bottom through one primary class per module, while calculations and externally visible results remain unchanged. Activate it for requests such as “style refactoring,” “class-based modularization,” “structure only,” “code_style,” or “make this set of scripts follow the same shape.”

Do not use this workflow to implement features or fix bugs. Keep any requested behavior changes in a separate pass. If the scope cannot be separated safely, explain the conflict and ask which outcome takes priority.

## 0. Before changing code

1. List the modules in scope and each module's entry point (command, function, or caller).
2. Record the baseline before editing. Run the current modules and record output files and their comparison hashes/results. Keep the command, environment, input set, and comparison rules with the record.
   - JSON: canonicalize object keys; round numeric values to six decimal places; omit only known generated fields such as creation timestamps, and list every omitted field.
   - CSV: compare rows in sorted order when row order is not a promised output contract. If row order is meaningful, preserve and compare it.
   - XLSX: compare cell values by sheet and coordinates; do not compare workbook metadata or styling unless they are part of the contract.
   - PNG, HTML, and ZIP: list generated files but exclude them from automatic hash equivalence unless the user defines a stable comparison method.
   - Never alter production outputs to make a comparison pass. Comparison normalization is only for the baseline/equivalence check and must not conceal meaningful differences.
3. Run the same code twice with the same inputs to check determinism. If results differ, identify and record the cause before refactoring; do not treat a nondeterministic baseline as a valid exact golden result.
4. Select one representative module as the example. Refactor it first, then document the agreed before/after shape, exceptions, and any project-specific choices in the repository's `STYLE.md` (or its established equivalent). Refactor remaining modules to match that example.

## 1. Target module shape

1. One module has one primary public behavior/orchestration class. Move helper functions, including nested functions, into private methods named with a leading underscore. Keep module-level constants and typed data records at module scope where appropriate; do not create extra public behavior classes without documenting an exception.
2. Use `@dataclass(frozen=True)` for result and intermediate value bundles. If a dataclass contains pandas objects, set `eq=False`. Do not share changing outer-scope/closure state between methods; pass it explicitly through a typed record or method argument.
3. Put a module docstring at the top with these items in order:
   - One-line purpose.
   - Inputs, outputs, and relevant hypothesis/requirements.
   - Numbered execution flow (①②③...), each number naming its method.
   - A 2–3 line usage example.
   Each flow method's docstring starts with its matching number. Use the same numbering in the module flow and method docs.
4. **Put the externally called public entry point (`run()`, `retrieve()`, or equivalent) at the very bottom of the class.** Put its private helper methods (`_name`) above it, ordered top-to-bottom in the execution sequence documented in the module docstring. The file should read as “supporting steps ①②③… → public entry point.” Keep `__init__` near the top of the class after class constants; it is construction/wiring, not the runtime entry point. Do not put helper methods after the public entry point. If a class has multiple externally called public entry points, place them together at the bottom in the order documented and keep all private helpers above them.
5. Move SQL and constants to module-level constants while preserving every character, including whitespace and line breaks. Do not rewrite or reformat SQL during this refactor.

The intended layout is demonstrated in [code-style-example.md](code-style-example.md). It is a structural example; project-specific imports and types are supplied by the real codebase.

## 2. Inject I/O through adapters

The base analysis/application class receives adapters in its constructor. If an adapter is omitted, construct its environment default through the provided context. Use explicit `is not None` checks so a valid falsey fake adapter is not replaced.

```python
class BaseAnalysis:
    def __init__(self, ctx, *, db=None, store=None, inputs=None):
        self._db = db if db is not None else ctx.database()
        self._store = (
            store if store is not None else ctx.output_store(self.out_dir)
        )
        self._inputs = inputs if inputs is not None else ctx.input_store()
```

- DB adapter: read-only `query_df`, `query_dicts`, and `query_rows` methods.
- Output store: `write_json`, `write_text`, `write_frame_csv`, `write_xlsx`, and `upstream` for prior-stage results.
- Input store: `input_path`, `raw_path`, `verify_pins`, and `sha256` or the repository's equivalent input/pin API.
- Do not import database drivers such as `psycopg` or `subprocess` in analysis modules. Wrap external commands in an injected runner adapter.
- Do not write outputs with `open()`, `Path.write_*`, or `DataFrame.to_csv(path)`. Route all output writes through `self._store`.
- Input paths may come from the input adapter and then be passed to `read_text`, `pd.read_csv`, or the existing parser. Keep path resolution and integrity verification in the adapter.
- Tests should be able to inject fake DB/store/input adapters or temporary stores without requiring live infrastructure.

## 3. Behavior that must not change

Keep these identical:

- Calculation logic and result values.
- SQL text and constant values.
- Result-affecting ordering: sort algorithm/`kind`, groupby order, dict key order, iteration order, and tie-breaking.
- Serialization arguments passed to adapters. Preserve `ensure_ascii`, `indent`, `newline`, `index`, `lineterminator`, `allow_nan`, `sort_keys`, `default`, `encoding`, and final newline behavior exactly.
- Human-readable standard-output summary lines.
- Public names used externally: registry names, stage names, output file names, command names, and CLI flags.
- Side effects, invocation order, exception behavior, and retry behavior.

Move serialization behind the store without changing its explicit arguments. For example, a `json.dumps(..., ensure_ascii=False, indent=2) + "\n"` output should map to a store call that explicitly preserves newline, encoding options, and indentation; do not rely on adapter defaults. Likewise preserve the exact `to_csv` options when moving writes into `write_frame_csv`.

## 4. Bugs and exceptions

- If a bug is discovered, do not fix it in the style-only pass. Record it under “Bugs found (not fixed)” in `STYLE.md` with columns: module, location (file/line), symptom, impact, status.
- Record nonconforming modules and the reason in the “Exceptions” section of `STYLE.md`. Examples: a stateless shared rules module deliberately kept as a static utility class, or an original source file another tool must read unchanged.
- If an exception requires shared/common code, CLI, registry, or a dependency change, record it under “Required but untouched common changes.” Keep the requested module-level refactor scoped.

## 5. Verify each module

After each module:

1. Run its normal entry point and verify its success marker (for example, `*_OK`).
2. Re-record outputs and compare only that module's output scope to its baseline. The result must be `SAME` under the recorded comparison rules. Inspect value-level differences when it is not.
   - If it differs, check serialization arguments and ordering first.
   - Never adjust calculations or output values to force a match.
   - If equivalence cannot be established, revert that module's style edits and report why.
3. Run the full project test suite once the scoped modules are refactored. Run syntax/unused-import checks on changed files, such as `ruff check --select E9,F <paths>`, and the repository's documentation checks when configured.
4. Report any check that could not be run. Do not claim equivalence based on a test suite alone; output comparison is required.

## 6. Commit policy

Preserve module-by-module review boundaries: when the user has asked for commits, make one commit per module, stage explicit paths, and include the comparison result in the commit body. Do not push unless the user asks.

Suggested subject:

```text
refactor(<area>): restyle <module> as single-class modules
```

Suggested body line:

```text
golden: SAME, <n> files
```

Follow the repository's commit format if it defines one. If the user has not asked for commits, leave changes uncommitted and include the per-module comparison in the final report.

## 7. Final report

Report:

- Modules changed and (if commits were requested) commit hash for each module.
- Per-module comparison result and number of files compared.
- Bugs found and left unfixed.
- Required common changes left untouched.
- Exceptions recorded and their reasons.
- Full-scope comparison after all modules have been rerun.
