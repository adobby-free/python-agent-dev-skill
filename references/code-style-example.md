# Code style example: Text2Cypher retriever

This example demonstrates the requested ordering: class construction first, private methods above in the documented execution sequence, and the external public `retrieve()` entry point as the final method in the class. Types and project helpers referenced by the example come from the surrounding application; placeholder bodies are illustrative and must be replaced with the existing implementation when refactoring real code.

```python
"""Text2Cypher 검색기: 질문을 그래프 질의로 바꿔 실행하고 근거 청크·서브그래프를 돌려준다.

입력: 질문 문자열 `query`, 질의 맥락 `ctx` (QueryContext)
출력: `RetrievalResult` (chunks, subgraph, facts, trace, skipped)
관련 가설·요구사항: (해당 번호 기입)

실행 흐름 (진입점 `retrieve`가 아래 순서로 호출한다)
  ① 질의 계획 수립           → `_plan`
  ② 컴파일·검증·실행         → `_execute`
  ③ 결과 없으면 완화 재실행   → `_execute` (relax 계획으로 한 번 더)
  ④ 행 → 사실(fact) 변환     → `_facts`
  ⑤ 근거 청크 보강           → `_with_mentions`
  ⑥ 서브그래프 조립          → `_subgraph`
  ⑦ 결과 조립               → `_result` (④~⑥을 차례로 호출)

사용 예:
    retriever = Text2CypherRetriever()
    result = retriever.retrieve("A사가 인수한 회사는?", ctx)
"""

from __future__ import annotations

import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any


@dataclass(frozen=True, eq=False)
class _Scope:
    """한 번의 검색에서 공유하는 읽기 전용 묶음."""

    schema: OntologySchema
    ctx: QueryContext
    tg: TenantGraph
    reader: GraphReader


@dataclass(frozen=True, eq=False)
class _Executed:
    """컴파일·실행 한 단계의 결과."""

    compiled: CompiledPlan
    rows: tuple[Mapping[str, Any], ...]
    trace: tuple[TraceStep, ...]
    finished: float


@dataclass(frozen=True)
class _RowFact:
    """질의 결과 한 행에서 뽑은 사실."""

    id: str
    text: str
    ids: tuple[str, ...]
    chunks: tuple[str, ...]


class Text2CypherRetriever:
    name = "cypher"

    def __init__(self, *, llm: LLMClient | None = None) -> None:
        self._llm = llm or get_llm_client()
        self.max_rows = int(get("retrieval", "cypher_max_rows", default=50))
        self.timeout = float(get("retrieval", "cypher_timeout_sec", default=10))

    def _plan(self, query: str, schema: OntologySchema) -> dict[str, Any]:
        """① LLM으로 질의 계획(JSON)을 만든다."""
        output_schema = json.loads(self._plan_schema_cached(schema.model_dump_json()))
        return self._llm.complete_json(
            load_text("text2cypher_plan", pack=schema.pack, SCHEMA=prompt_text(schema)),
            load_text("text2cypher_plan_user", QUESTION=query),
            schema=output_schema,
            max_tokens=1024,
        )

    @staticmethod
    @lru_cache(maxsize=None)
    def _plan_schema_cached(schema_json: str) -> str:
        """① 계획 출력 스키마를 캐시해서 만든다."""
        raise NotImplementedError  # 기존 모듈 함수 `_plan_schema_cached` 본문을 옮긴다.

    def _execute(self, stage: str, plan: dict[str, Any], scope: _Scope, since: float) -> _Executed:
        """②③ 계획을 Cypher로 컴파일·검증하고 읽기 전용으로 실행한다. (완화 재실행에도 쓴다)"""
        compiled = compile_plan(plan, scope.schema, scope.ctx.tenant_id, max_rows=self.max_rows)
        checked = check_cypher(compiled.cypher, scope.ctx.tenant_id, max_rows=self.max_rows)
        rows = tuple(
            scope.tg.read(
                checked.cypher,
                timeout=self.timeout,
                docs=scope.reader.visible_doc_ids(),
                **compiled.params,
            )
        )
        finished = time.perf_counter()
        step = TraceStep(
            stage,
            (finished - since) * 1000,
            {"cypher": checked.cypher, "params": compiled.params, "rows": len(rows)},
        )
        return _Executed(compiled, rows, (step,), finished)

    def _facts(
        self, rows: Sequence[Mapping[str, Any]], compiled: CompiledPlan
    ) -> tuple[_RowFact, ...]:
        """④ 각 행을 사실(fact)로 바꾸고 관계에 붙은 청크를 모은다."""
        facts = []
        for index, row in enumerate(rows):
            ids = tuple(self._flatten([row.get(f"__id_{v}") for v in compiled.node_vars]))
            rels = self._flatten([row.get(f"__rel_{i}") for i in range(compiled.path_count)])
            chunks = tuple(dict.fromkeys(c for rel in rels for c in rel.get("chunks", [])))
            facts.append(
                _RowFact(
                    id=f"row{index + 1}",
                    text="; ".join(f"{c}={self._show(row.get(c))}" for c in compiled.columns),
                    ids=ids,
                    chunks=chunks,
                )
            )
        return tuple(facts)

    @staticmethod
    def _flatten(values: Sequence[Any]) -> list[Any]:
        """④ 중첩 값을 한 줄로 편다."""
        raise NotImplementedError  # 기존 모듈 함수 `_flatten` 본문을 옮긴다.

    @staticmethod
    def _show(value: Any) -> str:
        """④ 열 값을 사실 문장용 문자열로 바꾼다."""
        raise NotImplementedError  # 기존 모듈 함수 `_show` 본문을 옮긴다.

    def _with_mentions(
        self, facts: tuple[_RowFact, ...], reader: GraphReader, node_ids: Sequence[str]
    ) -> tuple[_RowFact, ...]:
        """⑤ 관계 근거가 없는 행(노드만 찾은 질의)은 엔티티 언급 청크를 근거로 쓴다."""
        mention = reader.mention_chunks(list(node_ids[:60]), per_entity=2)
        return tuple(
            fact
            if fact.chunks
            else replace(
                fact,
                chunks=tuple(dict.fromkeys(c for i in fact.ids for c in mention.get(i, [])))[:4],
            )
            for fact in facts
        )

    def _subgraph(self, reader: GraphReader, node_ids: Sequence[str]) -> Subgraph:
        """⑥ 찾은 노드와 노드 사이 간선으로 서브그래프를 만든다."""
        nodes = reader.entities(list(node_ids[:60]))
        edges = reader.edges_among([n["id"] for n in nodes])
        return Subgraph(
            nodes=tuple(SubgraphNode(n["id"], n["cls"], n["name"]) for n in nodes),
            edges=tuple(
                SubgraphEdge(e["id"], e["type"], e["source"], e["target"], tuple(e["chunk_ids"]))
                for e in edges
            ),
        )

    def _result(
        self, executed: _Executed, trace: tuple[TraceStep, ...], scope: _Scope
    ) -> RetrievalResult:
        """⑦ ④~⑥을 차례로 호출해 근거 청크·사실·서브그래프를 RetrievalResult로 조립한다."""
        reader = scope.reader
        facts = self._facts(executed.rows, executed.compiled)  # ④
        node_ids = tuple(dict.fromkeys(i for f in facts for i in f.ids))
        facts = self._with_mentions(facts, reader, node_ids)  # ⑤
        subgraph = self._subgraph(reader, node_ids)  # ⑥

        ordered_chunks = list(dict.fromkeys(c for f in facts for c in f.chunks))
        chunk_rows = reader.chunks(ordered_chunks[: scope.ctx.top_k])
        evidence = TraceStep(
            "evidence",
            (time.perf_counter() - executed.finished) * 1000,
            {"facts": len(facts), "chunks": len(chunk_rows)},
        )
        total = max(len(ordered_chunks), 1)
        return RetrievalResult(
            retriever=self.name,
            chunks=tuple(
                to_evidence(row, 1.0 - ordered_chunks.index(row["chunk_id"]) / total)
                for row in chunk_rows
            ),
            subgraph=subgraph,
            trace=trace + (evidence,),
            facts=tuple(
                Fact(
                    id=f.id,
                    kind="record",
                    text=f.text,
                    chunk_ids=f.chunks[:6],
                    score=1.0 - i / max(len(facts), 1),
                )
                for i, f in enumerate(facts)
            ),
        )

    def retrieve(self, query: str, ctx: QueryContext) -> RetrievalResult:
        """진입점(외부 호출용): ①→②→③→⑦ 순서로 실행한다."""
        schema = schema_for(ctx)
        tg = TenantGraph(ctx.tenant_id)
        scope = _Scope(schema, ctx, tg, GraphReader(tg, acl_groups=ctx.acl_groups))

        started = time.perf_counter()
        try:
            plan = self._plan(query, schema)  # ①
        except LLMError as e:
            return RetrievalResult(self.name, (), skipped=f"plan_failed: {e.reason}")
        planned = time.perf_counter()
        trace = (TraceStep("plan", (planned - started) * 1000, {"plan": plan}),)
        if not plan.get("answerable"):
            return RetrievalResult(
                self.name, (), trace=trace, skipped=f"unanswerable: {plan.get('reason')}"
            )
        try:
            executed = self._execute("cypher", plan, scope, planned)  # ②
        except (PlanError, CypherRejected) as e:
            logger.warning("질의 계획 거부: %s", e)
            return RetrievalResult(self.name, (), trace=trace, skipped=f"rejected: {e}")
        trace += executed.trace

        relaxed = relax(plan) if not executed.rows else None
        if relaxed is not None:  # ③ 관계 이름을 잘못 고르는 경우가 많아 한 번 더 본다.
            executed = self._execute("cypher_relaxed", relaxed, scope, executed.finished)
            trace += executed.trace
        return self._result(executed, trace, scope)  # ⑦ (내부에서 ④~⑥)
```
