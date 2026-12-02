"""Text2Cypher 검색기: 질문을 그래프 질의로 바꿔 실행하고 근거 청크·서브그래프를 돌려준다.

입력: 질문 문자열 `query`, 질의 맥락 `ctx` (QueryContext)
출력: `RetrievalResult` (chunks, subgraph, facts, trace, skipped)
관련 가설·요구사항: 해당 없음

실행 흐름 (진입점 `retrieve`가 아래 순서로 호출한다)
  ① 질의 계획 수립             → `plan` (스키마 캐시: `_plan_schema_cached`)
  ② 컴파일·검증               → `_compile`
  ③ 읽기 전용 실행             → `_run`
  ④ 결과가 없으면 완화 재실행    → `_compile`, `_run` (relax 계획으로 한 번 더)
  ⑤ 행 → 사실(fact) 변환       → `_facts` (보조: `_flatten`, `_show`)
  ⑥ 근거 청크 보강             → `_with_mentions`
  ⑦ 근거 청크 조회             → `_chunk_rows`
  ⑧ 서브그래프 조립            → `_subgraph`
  ⑨ 결과 조립                 → `_result` (⑤~⑧을 차례로 호출)

사용 예:
    retriever = Text2CypherRetriever()
    result = retriever.retrieve("A사가 인수한 회사는?", ctx)
"""

from __future__ import annotations

import json
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any

# 아래에서 쓰는 OntologySchema, QueryContext, TenantGraph, GraphReader, compile_plan, check_cypher,
# relax, TraceStep, RetrievalResult, Fact, Subgraph 등은 실제 코드베이스에서 import한다(예시에서는 생략).


@dataclass(frozen=True, eq=False)
class _Scope:
    """한 번의 검색에서 공유하는 읽기 전용 묶음."""

    schema: OntologySchema
    ctx: QueryContext
    tg: TenantGraph
    reader: GraphReader


@dataclass(frozen=True, eq=False)
class _Compiled:
    """② 컴파일·검증을 통과한 질의."""

    compiled: CompiledPlan
    cypher: str


@dataclass(frozen=True, eq=False)
class _Executed:
    """③ 실행 한 번의 결과."""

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


@dataclass(frozen=True, eq=False)
class _ChunkSet:
    """⑦ 근거 청크의 순서와 조회 결과."""

    ordered: tuple[str, ...]
    rows: tuple[Mapping[str, Any], ...]


class Text2CypherRetriever:
    name = "cypher"

    def __init__(self, *, llm: LLMClient | None = None) -> None:
        # 원본의 `llm or ...`를 그대로 둔다. `is not None`으로 바꾸는 것은 동작 변경 후보라 STYLE.md에 기록만 한다.
        self._llm = llm or get_llm_client()
        self.max_rows = int(get("retrieval", "cypher_max_rows", default=50))
        self.timeout = float(get("retrieval", "cypher_timeout_sec", default=10))

    @staticmethod
    @lru_cache(maxsize=None)
    def _plan_schema_cached(schema_json: str) -> str:
        """① 계획 출력 스키마(JSON 문자열)를 만들어 캐시한다."""
        ...  # 원본 모듈 함수 본문을 그대로 옮긴다. (이 예시에서만 생략. 실제 작업에서는 절대 남기지 않는다)

    def _compile(self, plan: dict[str, Any], scope: _Scope) -> _Compiled:
        """② 계획을 Cypher로 컴파일하고 검증한다."""
        compiled = compile_plan(plan, scope.schema, scope.ctx.tenant_id, max_rows=self.max_rows)
        checked = check_cypher(compiled.cypher, scope.ctx.tenant_id, max_rows=self.max_rows)
        return _Compiled(compiled, checked.cypher)

    def _run(self, stage: str, built: _Compiled, scope: _Scope, since: float, *, with_params: bool) -> _Executed:
        """③ 검증된 Cypher를 읽기 전용으로 실행하고 트레이스를 남긴다. (④ 재실행에도 쓴다)"""
        rows = tuple(
            scope.tg.read(
                built.cypher,
                timeout=self.timeout,
                docs=scope.reader.visible_doc_ids(),
                **built.compiled.params,
            )
        )
        finished = time.perf_counter()
        detail: dict[str, Any] = {"cypher": built.cypher}
        if with_params:  # 원본: 첫 실행 트레이스에만 params가 있다
            detail["params"] = built.compiled.params
        detail["rows"] = len(rows)
        return _Executed(built.compiled, rows, (TraceStep(stage, (finished - since) * 1000, detail),), finished)

    def _facts(self, rows: Sequence[Mapping[str, Any]], compiled: CompiledPlan) -> tuple[_RowFact, ...]:
        """⑤ 각 행을 사실(fact)로 바꾸고 관계에 붙은 청크를 모은다."""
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
        """⑤ 중첩 값을 한 줄로 편다."""
        ...  # 원본 모듈 함수 본문을 그대로 옮긴다. (이 예시에서만 생략)

    @staticmethod
    def _show(value: Any) -> str:
        """⑤ 열 값을 사실 문장용 문자열로 바꾼다."""
        ...  # 원본 모듈 함수 본문을 그대로 옮긴다. (이 예시에서만 생략)

    def _with_mentions(
        self, facts: tuple[_RowFact, ...], reader: GraphReader, node_ids: Sequence[str]
    ) -> tuple[_RowFact, ...]:
        """⑥ 관계 근거가 없는 행(노드만 찾은 질의)은 엔티티 언급 청크를 근거로 쓴다."""
        mention = reader.mention_chunks(list(node_ids[:60]), per_entity=2)
        return tuple(
            fact
            if fact.chunks
            else replace(fact, chunks=tuple(dict.fromkeys(c for i in fact.ids for c in mention.get(i, [])))[:4])
            for fact in facts
        )

    def _chunk_rows(self, facts: tuple[_RowFact, ...], scope: _Scope) -> _ChunkSet:
        """⑦ 사실에 붙은 청크를 순서대로 모아 top_k개만 조회한다."""
        ordered = tuple(dict.fromkeys(c for f in facts for c in f.chunks))
        rows = tuple(scope.reader.chunks(list(ordered[: scope.ctx.top_k])))
        return _ChunkSet(ordered, rows)

    def _subgraph(self, reader: GraphReader, node_ids: Sequence[str]) -> Subgraph:
        """⑧ 찾은 노드와 노드 사이 간선으로 서브그래프를 만든다."""
        nodes = reader.entities(list(node_ids[:60]))
        edges = reader.edges_among([n["id"] for n in nodes])
        return Subgraph(
            nodes=tuple(SubgraphNode(n["id"], n["cls"], n["name"]) for n in nodes),
            edges=tuple(
                SubgraphEdge(e["id"], e["type"], e["source"], e["target"], tuple(e["chunk_ids"])) for e in edges
            ),
        )

    def _result(self, executed: _Executed, trace: tuple[TraceStep, ...], scope: _Scope) -> RetrievalResult:
        """⑨ ⑤~⑧을 원본과 같은 호출 순서로 실행해 RetrievalResult를 조립한다."""
        facts = self._facts(executed.rows, executed.compiled)  # ⑤
        node_ids = tuple(dict.fromkeys(i for f in facts for i in f.ids))
        facts = self._with_mentions(facts, scope.reader, node_ids)  # ⑥
        chunks = self._chunk_rows(facts, scope)  # ⑦
        subgraph = self._subgraph(scope.reader, node_ids)  # ⑧
        evidence = TraceStep(
            "evidence",
            (time.perf_counter() - executed.finished) * 1000,
            {"facts": len(facts), "chunks": len(chunks.rows)},
        )
        total = max(len(chunks.ordered), 1)
        return RetrievalResult(
            retriever=self.name,
            chunks=tuple(
                to_evidence(row, 1.0 - chunks.ordered.index(row["chunk_id"]) / total) for row in chunks.rows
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

    def plan(self, query: str, schema: OntologySchema) -> dict[str, Any]:
        """① LLM으로 질의 계획(JSON)을 만든다. 외부에서도 부르므로 공개 이름을 유지하고 진입점과 함께 맨 아래에 둔다."""
        output_schema = json.loads(self._plan_schema_cached(schema.model_dump_json()))
        return self._llm.complete_json(
            load_text("text2cypher_plan", pack=schema.pack, SCHEMA=prompt_text(schema)),
            load_text("text2cypher_plan_user", QUESTION=query),
            schema=output_schema,
            max_tokens=1024,
        )

    def retrieve(self, query: str, ctx: QueryContext) -> RetrievalResult:
        """진입점(외부 호출용): ①→②→③→④→⑨ 순서로 실행한다."""
        schema = schema_for(ctx)
        tg = TenantGraph(ctx.tenant_id)
        scope = _Scope(schema, ctx, tg, GraphReader(tg, acl_groups=ctx.acl_groups))

        started = time.perf_counter()
        try:
            plan = self.plan(query, schema)  # ①
        except LLMError as e:
            return RetrievalResult(self.name, (), skipped=f"plan_failed: {e.reason}")
        planned = time.perf_counter()
        trace = (TraceStep("plan", (planned - started) * 1000, {"plan": plan}),)
        if not plan.get("answerable"):
            return RetrievalResult(
                self.name, (), trace=trace, skipped=f"unanswerable: {plan.get('reason')}"
            )
        try:
            built = self._compile(plan, scope)  # ②
        except (PlanError, CypherRejected) as e:
            logger.warning("질의 계획 거부: %s", e)
            return RetrievalResult(self.name, (), trace=trace, skipped=f"rejected: {e}")
        executed = self._run("cypher", built, scope, planned, with_params=True)  # ③
        trace += executed.trace

        relaxed = relax(plan) if not executed.rows else None
        if relaxed is not None:  # ④ 관계 이름을 잘못 고르는 경우가 많아 한 번 더 본다. (원본은 try 밖이므로 예외도 그대로 전파)
            built = self._compile(relaxed, scope)
            executed = self._run("cypher_relaxed", built, scope, executed.finished, with_params=False)
            trace += executed.trace
        return self._result(executed, trace, scope)  # ⑨ (내부에서 ⑤~⑧)
