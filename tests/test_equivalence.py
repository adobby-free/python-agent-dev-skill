"""예시 리팩터링(references/example_text2cypher.py)이 원본 fixture와 같은 결과·같은 호출 순서를 내는지 확인한다.

가짜 LLM·그래프·리더를 주입해 시나리오별 반환값(시간 제외)과 호출 기록을 비교한다. SKILL의 'LLM·RAG 동등성 검증' 절차를 그대로 따른다.
"""

from __future__ import annotations

import dataclasses
import json
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1] / "skills" / "code-style-refactor"


class LLMError(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class PlanError(Exception):
    pass


class CypherRejected(Exception):
    pass


@dataclass(frozen=True)
class TraceStep:
    name: str
    elapsed_ms: float
    detail: Mapping[str, Any]


@dataclass(frozen=True)
class Fact:
    id: str
    kind: str
    text: str
    chunk_ids: tuple
    score: float


@dataclass(frozen=True)
class SubgraphNode:
    id: str
    cls: str
    name: str


@dataclass(frozen=True)
class SubgraphEdge:
    id: str
    type: str
    source: str
    target: str
    chunk_ids: tuple


@dataclass(frozen=True)
class Subgraph:
    nodes: tuple
    edges: tuple


@dataclass(frozen=True)
class RetrievalResult:
    retriever: str
    chunks: tuple
    subgraph: Any = None
    trace: tuple = ()
    facts: tuple = ()
    skipped: str | None = None


@dataclass
class Scenario:
    plan: dict | Exception
    reads: list  # tg.read 호출마다 돌려줄 행
    relax_to: dict | None = None
    compile_errors: dict = field(default_factory=dict)  # 호출 번호 -> 예외
    top_k: int = 5


def build(source_path: Path, scenario: Scenario, log: list):
    """소스를 가짜 환경에서 실행해 retriever 인스턴스를 돌려준다."""
    calls = {"compile": 0}

    @dataclass
    class Compiled:
        cypher: str
        params: dict
        node_vars: tuple
        path_count: int
        columns: tuple

    class Schema:
        pack = "p"

        def model_dump_json(self):
            return '{"s":1}'

    class LLM:
        def complete_json(self, system, user, schema, max_tokens):
            log.append(("llm", system, user, max_tokens))
            if isinstance(scenario.plan, Exception):
                raise scenario.plan
            return scenario.plan

    class TenantGraph:
        def __init__(self, tenant_id):
            log.append(("tg", tenant_id))
            self.reads = list(scenario.reads)

        def read(self, cypher, timeout, docs, **params):
            log.append(("read", cypher, timeout, tuple(docs), tuple(sorted(params.items()))))
            return self.reads.pop(0)

    class GraphReader:
        def __init__(self, tg, acl_groups):
            log.append(("reader", tuple(acl_groups)))

        def visible_doc_ids(self):
            log.append(("visible",))
            return ["d1", "d2"]

        def mention_chunks(self, ids, per_entity):
            log.append(("mention", tuple(ids), per_entity))
            return {i: [f"m_{i}_{k}" for k in range(3)] for i in ids}

        def chunks(self, ids):
            log.append(("chunks", tuple(ids)))
            return [{"chunk_id": c} for c in ids]

        def entities(self, ids):
            log.append(("entities", tuple(ids)))
            return [{"id": i, "cls": "C", "name": f"n_{i}"} for i in ids]

        def edges_among(self, ids):
            log.append(("edges", tuple(ids)))
            return [{"id": "e1", "type": "T", "source": ids[0], "target": ids[-1], "chunk_ids": ["x"]}] if ids else []

    def compile_plan(plan, schema, tenant, max_rows):
        calls["compile"] += 1
        log.append(("compile", json.dumps(plan, sort_keys=True), tenant, max_rows))
        if calls["compile"] in scenario.compile_errors:
            raise scenario.compile_errors[calls["compile"]]
        return Compiled(f"MATCH {calls['compile']}", {"q": calls["compile"]}, ("a",), 1, ("a", "b"))

    def check_cypher(cypher, tenant, max_rows):
        log.append(("check", cypher, tenant, max_rows))
        if "check" in scenario.compile_errors and calls["compile"] == scenario.compile_errors["check"][0]:
            raise scenario.compile_errors["check"][1]
        return type("Checked", (), {"cypher": cypher})()

    def relax(plan):
        log.append(("relax",))
        return scenario.relax_to

    def to_evidence(row, score):
        return ("ev", row["chunk_id"], round(score, 9))

    ctx = type("Ctx", (), {"tenant_id": "t1", "acl_groups": ("g1",), "top_k": scenario.top_k})()
    env: dict[str, Any] = {
        "json": json, "time": time, "lru_cache": lru_cache, "Mapping": Mapping, "Sequence": Sequence, "Any": Any,
        "LLMError": LLMError, "PlanError": PlanError, "CypherRejected": CypherRejected,
        "TraceStep": TraceStep, "Fact": Fact, "SubgraphNode": SubgraphNode, "SubgraphEdge": SubgraphEdge,
        "Subgraph": Subgraph, "RetrievalResult": RetrievalResult, "TenantGraph": TenantGraph, "GraphReader": GraphReader,
        "compile_plan": compile_plan, "check_cypher": check_cypher, "relax": relax, "to_evidence": to_evidence,
        "schema_for": lambda c: Schema(), "get_llm_client": lambda: LLM(), "get": lambda *a, default=None: default,
        "load_text": lambda name, **kw: f"{name}:{sorted(kw.items())}", "prompt_text": lambda s: "schema",
        "logger": type("L", (), {"warning": staticmethod(lambda *a: log.append(("warn", a[0] % a[1:])))})(),
        "LLMClient": object, "OntologySchema": object, "QueryContext": object, "CompiledPlan": object,
        "GraphReaderT": object, "__name__": "m",
    }
    return source_path, env, ctx


def load_class(path: Path, env: dict, helpers_from: dict | None):
    import sys
    import types

    source = path.read_text(encoding="utf-8")
    if "from __future__ import annotations" not in source:
        source = "from __future__ import annotations\n" + source
    name = f"_eq_{path.stem}_{id(env)}"
    module = types.ModuleType(name)  # dataclass가 문자열 주석을 풀 때 sys.modules에서 모듈을 찾는다
    module.__dict__.update(env)
    module.__dict__["__name__"] = name
    sys.modules[name] = module
    exec(compile(source, str(path), "exec"), module.__dict__)  # noqa: S102 - 테스트 전용
    cls = module.Text2CypherRetriever
    if helpers_from is not None:  # 예시의 생략된 보조 함수 본문을 원본 것으로 채운다
        cls._plan_schema_cached = staticmethod(lru_cache(maxsize=None)(helpers_from["_plan_schema_cached"].__wrapped__))
        cls._flatten = staticmethod(helpers_from["_flatten"])
        cls._show = staticmethod(helpers_from["_show"])
    return cls


def run(path: Path, scenario: Scenario, helpers_from: dict | None = None):
    log: list = []
    path, env, ctx = build(path, scenario, log)
    cls = load_class(path, env, helpers_from)
    retriever = cls(llm=None)
    try:
        result = retriever.retrieve("q", ctx)
        out: Any = dataclasses.asdict(result)
        for step in out["trace"]:
            step["elapsed_ms"] = 0.0
    except Exception as e:  # 예외 종류와 위치도 동등성의 일부다
        out = ("raised", type(e).__name__, str(e))
    return out, log


ORIGINAL = ROOT / "evals/fixtures/text2cypher_original.py"
REFACTORED = ROOT / "references/example_text2cypher.py"

ROW_REL = {"__id_a": ["n1", "n2"], "__rel_0": {"chunks": ["c1", "c2", "c1"]}, "a": 1, "b": "x"}
ROW_NODE_ONLY = {"__id_a": ["n3"], "__rel_0": {"chunks": []}, "a": 2.5, "b": None}
PLAN_OK = {"answerable": True, "q": 1}

SCENARIOS = {
    "정상 행(관계 근거 있음)": Scenario(PLAN_OK, [[ROW_REL, ROW_REL]]),
    "노드만 찾은 행(언급 청크 사용)": Scenario(PLAN_OK, [[ROW_NODE_ONLY, ROW_REL]], top_k=3),
    "0행 → 완화 재실행 성공": Scenario(PLAN_OK, [[], [ROW_NODE_ONLY]], relax_to={"answerable": True, "relaxed": True}),
    "0행이고 완화 불가": Scenario(PLAN_OK, [[]], relax_to=None),
    "답변 불가": Scenario({"answerable": False, "reason": "no schema"}, []),
    "LLM 실패": Scenario(LLMError("timeout"), []),
    "계획 거부(PlanError)": Scenario(PLAN_OK, [], compile_errors={1: PlanError("bad plan")}),
    "검증 거부(CypherRejected)": Scenario(PLAN_OK, [], compile_errors={"check": (1, CypherRejected("write"))}),
    "완화 컴파일 예외는 전파": Scenario(PLAN_OK, [[]], relax_to={"answerable": True}, compile_errors={2: PlanError("relaxed bad")}),
    "행 5개, top_k=2": Scenario(PLAN_OK, [[ROW_REL] * 5], top_k=2),
}


@pytest.mark.parametrize("name", list(SCENARIOS))
def test_same_result_and_same_call_order(name):
    scenario = SCENARIOS[name]
    namespace: dict = {}
    exec(compile(ORIGINAL.read_text(encoding="utf-8").split("class Text2CypherRetriever")[0], "h", "exec"), namespace)
    out_a, log_a = run(ORIGINAL, scenario)
    out_b, log_b = run(REFACTORED, scenario, helpers_from=namespace)
    assert out_b == out_a
    assert log_b == log_a, "외부 호출 순서가 달라졌다"
