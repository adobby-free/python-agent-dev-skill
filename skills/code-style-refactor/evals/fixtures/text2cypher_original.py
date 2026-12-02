# 평가용 fixture: 사용자가 붙여넣은 원본 retriever. 보조 함수 본문(_flatten, _show, _plan_schema_cached)은 평가용으로 복원했다.
from functools import lru_cache


@lru_cache(maxsize=None)
def _plan_schema_cached(schema_json: str) -> str:
    return schema_json


def _flatten(values):
    out = []
    for v in values:
        if isinstance(v, (list, tuple)):
            out.extend(v)
        elif v is not None:
            out.append(v)
    return out


def _show(value):
    return str(value)


class Text2CypherRetriever:
    name = "cypher"

    def __init__(self, *, llm=None) -> None:
        self._llm = llm or get_llm_client()
        self.max_rows = int(get("retrieval", "cypher_max_rows", default=50))
        self.timeout = float(get("retrieval", "cypher_timeout_sec", default=10))

    def plan(self, query, schema):
        output_schema = json.loads(_plan_schema_cached(schema.model_dump_json()))
        return self._llm.complete_json(
            load_text("text2cypher_plan", pack=schema.pack, SCHEMA=prompt_text(schema)),
            load_text("text2cypher_plan_user", QUESTION=query),
            schema=output_schema,
            max_tokens=1024,
        )

    def retrieve(self, query, ctx):
        schema = schema_for(ctx)
        tg = TenantGraph(ctx.tenant_id)
        reader = GraphReader(tg, acl_groups=ctx.acl_groups)
        trace = []

        started = time.perf_counter()
        try:
            plan = self.plan(query, schema)
        except LLMError as e:
            return RetrievalResult(self.name, (), skipped=f"plan_failed: {e.reason}")
        planned = time.perf_counter()
        trace.append(TraceStep("plan", (planned - started) * 1000, {"plan": plan}))
        if not plan.get("answerable"):
            return RetrievalResult(
                self.name, (), trace=tuple(trace), skipped=f"unanswerable: {plan.get('reason')}"
            )
        try:
            compiled = compile_plan(plan, schema, ctx.tenant_id, max_rows=self.max_rows)
            checked = check_cypher(compiled.cypher, ctx.tenant_id, max_rows=self.max_rows)
        except (PlanError, CypherRejected) as e:
            logger.warning("질의 계획 거부: %s", e)
            return RetrievalResult(self.name, (), trace=tuple(trace), skipped=f"rejected: {e}")
        rows = tg.read(
            checked.cypher, timeout=self.timeout, docs=reader.visible_doc_ids(), **compiled.params
        )
        executed = time.perf_counter()
        trace.append(
            TraceStep(
                "cypher",
                (executed - planned) * 1000,
                {"cypher": checked.cypher, "params": compiled.params, "rows": len(rows)},
            )
        )
        relaxed = relax(plan) if not rows else None
        if relaxed is not None:
            # 관계 이름을 잘못 고르는 경우가 많다. 결과가 없으면 관계 종류를 풀어 한 번 더 본다.
            compiled = compile_plan(relaxed, schema, ctx.tenant_id, max_rows=self.max_rows)
            checked = check_cypher(compiled.cypher, ctx.tenant_id, max_rows=self.max_rows)
            rows = tg.read(
                checked.cypher,
                timeout=self.timeout,
                docs=reader.visible_doc_ids(),
                **compiled.params,
            )
            trace.append(
                TraceStep(
                    "cypher_relaxed",
                    (time.perf_counter() - executed) * 1000,
                    {"cypher": checked.cypher, "rows": len(rows)},
                )
            )
            executed = time.perf_counter()
        return self._result(rows, compiled, reader, ctx, trace, executed)

    def _result(self, rows, compiled, reader, ctx, trace, started):
        node_ids = []
        facts = []
        row_chunks = []
        for index, row in enumerate(rows):
            ids = _flatten([row.get(f"__id_{v}") for v in compiled.node_vars])
            rels = _flatten([row.get(f"__rel_{i}") for i in range(compiled.path_count)])
            node_ids.extend(ids)
            chunks = list(dict.fromkeys(c for rel in rels for c in rel.get("chunks", [])))
            row_chunks.append(chunks)
            facts.append(
                {
                    "id": f"row{index + 1}",
                    "text": "; ".join(f"{c}={_show(row.get(c))}" for c in compiled.columns),
                    "ids": ids,
                    "chunks": chunks,
                }
            )
        node_ids = list(dict.fromkeys(node_ids))
        # 관계 근거가 없는 행(노드만 찾은 질의)은 엔티티 언급 청크를 근거로 쓴다.
        mention = reader.mention_chunks(node_ids[:60], per_entity=2)
        for fact in facts:
            if not fact["chunks"]:
                fact["chunks"] = list(
                    dict.fromkeys(c for i in fact["ids"] for c in mention.get(i, []))
                )[:4]
        ordered_chunks = list(dict.fromkeys(c for f in facts for c in f["chunks"]))
        chunk_rows = reader.chunks(ordered_chunks[: ctx.top_k])
        nodes = reader.entities(node_ids[:60])
        edges = reader.edges_among([n["id"] for n in nodes])
        trace.append(
            TraceStep(
                "evidence",
                (time.perf_counter() - started) * 1000,
                {"facts": len(facts), "chunks": len(chunk_rows)},
            )
        )
        total = max(len(ordered_chunks), 1)
        return RetrievalResult(
            retriever=self.name,
            chunks=tuple(
                to_evidence(row, 1.0 - ordered_chunks.index(row["chunk_id"]) / total)
                for row in chunk_rows
            ),
            subgraph=Subgraph(
                nodes=tuple(SubgraphNode(n["id"], n["cls"], n["name"]) for n in nodes),
                edges=tuple(
                    SubgraphEdge(
                        e["id"], e["type"], e["source"], e["target"], tuple(e["chunk_ids"])
                    )
                    for e in edges
                ),
            ),
            trace=tuple(trace),
            facts=tuple(
                Fact(
                    id=f["id"],
                    kind="record",
                    text=f["text"],
                    chunk_ids=tuple(f["chunks"][:6]),
                    score=1.0 - i / max(len(facts), 1),
                )
                for i, f in enumerate(facts)
            ),
        )
