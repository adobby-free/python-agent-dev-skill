"""check_style.py와 snapshot_compare.py의 자체 테스트."""

from __future__ import annotations

import importlib.util
import json
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "skills" / "code-style-refactor"


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    import sys

    sys.modules[name] = module  # dataclass가 모듈을 찾을 수 있게 한다
    spec.loader.exec_module(module)
    return module


check = load("check_style")
snap = load("snapshot_compare")

GOOD = '''
"""합계 계산기: 숫자를 더한다.

입력: 숫자 목록
출력: 합계
관련 가설·요구사항: 해당 없음

실행 흐름
  ① 검증 → `_validate`
  ② 합산 → `_sum`

사용 예:
    Adder().run([1, 2])
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class _Box:
    values: tuple[int, ...]


class Adder:
    def __init__(self) -> None:
        self.n = 0

    def _validate(self, values):
        """① 입력을 검증한다."""
        return _Box(tuple(values))

    def _sum(self, box):
        """② 합산한다."""
        return sum(box.values)

    def run(self, values):
        """진입점: ①→②."""
        return self._sum(self._validate(values))
'''


def findings(tmp_path: Path, source: str, **kw) -> list:
    p = tmp_path / "m.py"
    p.write_text(textwrap.dedent(source), encoding="utf-8")
    return check.check_file(p, allow_funcs=set(kw.get("allow_funcs", ())), allow_public_records=kw.get("records", False))


def rules(fs) -> set[str]:
    return {f.rule for f in fs if f.level == "error"}


def test_good_module_passes(tmp_path):
    assert findings(tmp_path, GOOD) == []


def test_private_after_public_is_error(tmp_path):
    src = GOOD.replace("    def run(", "    def run2(self):\n        return 1\n\n    def _late(self):\n        \"\"\"② 늦은 메서드.\"\"\"\n\n    def run(")
    assert "R4" in rules(findings(tmp_path, src))


def test_wrong_flow_order_is_error(tmp_path):
    src = GOOD.replace('"""① 입력을 검증한다."""', '"""② 입력을 검증한다."""').replace('"""② 합산한다."""', '"""① 합산한다."""')
    assert "R4" in rules(findings(tmp_path, src))


def test_module_function_and_nested_function(tmp_path):
    src = GOOD + "\n\ndef helper():\n    def inner():\n        return 1\n    return inner\n"
    fs = findings(tmp_path, src)
    assert [f.message for f in fs if "모듈 레벨" in f.message] and [f for f in fs if "중첩" in f.message]
    assert rules(findings(tmp_path, src, allow_funcs=["helper"])) == {"R1"}  # 중첩 함수는 여전히 오류


def test_dataclass_rules(tmp_path):
    src = GOOD.replace("@dataclass(frozen=True)\nclass _Box:\n    values: tuple[int, ...]", "@dataclass\nclass _Box:\n    values: list[int]\n    df: DataFrame")
    fs = findings(tmp_path, src)
    messages = " ".join(f.message for f in fs)
    assert "frozen=True" in messages and "eq=False" in messages and "list/dict/set" in messages


def test_missing_docstring_items(tmp_path):
    src = GOOD.replace("사용 예:", "예시:").replace("출력: 합계\n", "")
    messages = " ".join(f.message for f in findings(tmp_path, src))
    assert "출력" in messages and "사용 예" in messages


def test_method_docstring_must_start_with_number(tmp_path):
    src = GOOD.replace('"""① 입력을 검증한다."""', '"""입력을 검증한다."""')
    assert "R3" in rules(findings(tmp_path, src))


def test_flow_points_to_missing_method(tmp_path):
    src = GOOD.replace("`_sum`", "`_nope`")
    assert any("`_nope`" in f.message for f in findings(tmp_path, src))


def test_two_public_classes_and_public_record(tmp_path):
    src = GOOD + "\n\nclass Other:\n    def run(self):\n        return 1\n"
    assert "R1" in rules(findings(tmp_path, src))
    src2 = GOOD + "\n\n@dataclass(frozen=True)\nclass Result:\n    value: int\n"
    assert "R1" in rules(findings(tmp_path, src2))
    assert rules(findings(tmp_path, src2, records=True)) == set()


def test_placeholder_warning(tmp_path):
    src = GOOD.replace("        return sum(box.values)", "        raise NotImplementedError")
    assert any(f.rule == "R5" for f in findings(tmp_path, src))


def test_nonlocal_is_error(tmp_path):
    src = GOOD + "\n\nclass _X:\n    def f(self):\n        n = 0\n        def g():\n            nonlocal n\n        return g\n"
    assert "R2" in rules(findings(tmp_path, src))


def test_original_fixture_fails_and_example_passes():
    original = check.check_file(ROOT / "evals/fixtures/text2cypher_original.py", allow_funcs=set(), allow_public_records=False)
    assert {"R1", "R3", "R4"} <= rules(original)
    example = check.check_file(ROOT / "references/example_text2cypher.py", allow_funcs=set(), allow_public_records=False)
    assert rules(example) == set() and {f.rule for f in example} == {"R5"}


def test_snapshot_roundtrip(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "a.json").write_text(json.dumps({"b": 1.00000049, "a": [1, 2], "t": "x"}))
    (out / "r.csv").write_text("k,v\n2,0.1234567\n1,0.5\n")
    (out / "p.png").write_bytes(b"\x89PNG")
    base = tmp_path / "base.json"
    assert snap.main(["record", str(out), "--out", str(base), "--omit", "t", "--sort-rows"]) == 0
    (out / "a.json").write_text(json.dumps({"a": [1, 2], "b": 1.0000001, "t": "changed"}))
    (out / "r.csv").write_text("k,v\n1,0.5\n2,0.1234567\n")
    assert snap.main(["compare", str(out), str(base), "--omit", "t", "--sort-rows"]) == 0
    (out / "a.json").write_text(json.dumps({"a": [1, 3], "b": 1.0, "t": "x"}))
    assert snap.main(["compare", str(out), str(base), "--omit", "t", "--sort-rows"]) == 1


def test_snapshot_of_dataclass_ignores_timing():
    import dataclasses

    @dataclasses.dataclass(frozen=True)
    class Step:
        name: str
        elapsed_ms: float

    a = snap.snapshot((Step("plan", 1.2),), omit=frozenset({"elapsed_ms"}))
    b = snap.snapshot((Step("plan", 99.0),), omit=frozenset({"elapsed_ms"}))
    assert a == b == [{"name": "plan"}]
