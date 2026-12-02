#!/usr/bin/env python3
"""단일 class 모듈 스타일 규칙(R1~R5)을 AST로 검사한다. 표준 라이브러리만 쓴다.

입력: .py 파일 또는 디렉터리 (여러 개 가능)
출력: `경로:줄: [규칙] 수준 메시지` 목록과 요약 한 줄. 오류가 있으면 종료 코드 1.

규칙
  R1 모듈당 공개 behavior class 1개, 모듈 레벨 함수·중첩 함수 없음
  R2 dataclass는 frozen=True (pandas/numpy 포함 시 eq=False), nonlocal 금지, 가변 필드 경고
  R3 모듈 docstring(목적·입력·출력·흐름 ①②…·사용 예)과 메서드 docstring 번호
  R4 __init__ 먼저, private 메서드는 흐름 번호 순, 공개 진입점은 맨 아래
  R5 NotImplementedError·`...` 같은 자리표시자 본문 경고

사용 예:
    python check_style.py src/retrieval/
    python check_style.py src/a.py --allow-func main --strict
"""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

CIRCLED: dict[str, int] = {}
for _n, _c in enumerate(map(chr, range(0x2460, 0x2474)), 1):  # ①..⑳
    CIRCLED[_c] = _n
for _n, _c in enumerate(map(chr, range(0x3251, 0x3260)), 21):  # ㉑..㉟
    CIRCLED[_c] = _n
for _n, _c in enumerate(map(chr, range(0x32B1, 0x32C0)), 36):  # ㊱..㊿
    CIRCLED[_c] = _n

CIRCLED_CLASS = "[" + "".join(CIRCLED) + "]"
RECORD_BASES = {"Enum", "IntEnum", "StrEnum", "Flag", "Protocol", "TypedDict", "NamedTuple", "BaseModel"}
PANDAS_RE = re.compile(r"DataFrame|Series|ndarray|\bpd\.|\bnp\.")
MUTABLE_RE = re.compile(r"^(list|dict|set|List|Dict|Set|MutableMapping|MutableSequence)\b")
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "build", "dist", "tests"}
FuncDef = ast.FunctionDef | ast.AsyncFunctionDef


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    rule: str
    level: str  # error | warning
    message: str


def leading_numbers(text: str) -> list[int]:
    """docstring 첫머리의 ①②, ④~⑥ 표기를 번호 목록으로 바꾼다."""
    text = text.lstrip()
    nums: list[int] = []
    i = 0
    while i < len(text) and text[i] in CIRCLED:
        nums.append(CIRCLED[text[i]])
        i += 1
    if nums and i + 1 < len(text) and text[i] == "~" and text[i + 1] in CIRCLED:
        nums = list(range(nums[-1], CIRCLED[text[i + 1]] + 1))
    return nums


def _dec_name(node: ast.expr) -> str:
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Attribute):
        return target.attr
    return target.id if isinstance(target, ast.Name) else ""


def dataclass_decorator(cls: ast.ClassDef) -> ast.expr | None:
    return next((d for d in cls.decorator_list if _dec_name(d) == "dataclass"), None)


def dc_flag(dec: ast.expr, flag: str) -> bool | None:
    if isinstance(dec, ast.Call):
        for kw in dec.keywords:
            if kw.arg == flag and isinstance(kw.value, ast.Constant):
                return bool(kw.value.value)
    return None


def is_record(cls: ast.ClassDef) -> bool:
    if dataclass_decorator(cls) is not None or cls.name.endswith(("Error", "Exception")):
        return True
    return any(_dec_name(b) in RECORD_BASES for b in cls.bases)


def methods_of(cls: ast.ClassDef) -> list[FuncDef]:
    return [n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]


def is_dunder(name: str) -> bool:
    return name.startswith("__") and name.endswith("__")


def is_docstring_stmt(node: ast.stmt) -> bool:
    return isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)


class ModuleChecker:
    def __init__(self, path: Path, tree: ast.Module, *, allow_funcs: set[str], allow_public_records: bool):
        self.path = str(path)
        self.tree = tree
        self.allow_funcs = allow_funcs
        self.allow_public_records = allow_public_records
        self.findings: list[Finding] = []

    def add(self, node: ast.AST | None, rule: str, level: str, message: str) -> None:
        line = getattr(node, "lineno", 1) if node is not None else 1
        self.findings.append(Finding(self.path, line, rule, level, message))

    def run(self) -> list[Finding]:
        classes = [n for n in self.tree.body if isinstance(n, ast.ClassDef)]
        behavior = [c for c in classes if not c.name.startswith("_") and not is_record(c)]
        records = [c for c in classes if not c.name.startswith("_") and is_record(c)]
        self._r1(behavior, records)
        for cls in classes:
            self._r2_dataclass(cls)
        for node in ast.walk(self.tree):
            if isinstance(node, ast.Nonlocal):
                self.add(node, "R2", "error", "nonlocal로 상태를 공유하지 말고 frozen 묶음을 인자로 넘긴다")
        if len(behavior) == 1:
            self._class_rules(behavior[0])
        return sorted(self.findings, key=lambda f: (f.line, f.rule))

    # ---- R1 -------------------------------------------------------------
    def _r1(self, behavior: list[ast.ClassDef], records: list[ast.ClassDef]) -> None:
        top_funcs = [n for n in self.tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        for node in top_funcs:
            if node.name not in self.allow_funcs:
                self.add(node, "R1", "error", f"모듈 레벨 함수 `{node.name}` → class 안의 `_{node.name.lstrip('_')}` 메서드로 옮긴다")
        if len(behavior) > 1:
            names = ", ".join(c.name for c in behavior)
            self.add(behavior[1], "R1", "error", f"공개 behavior class가 {len(behavior)}개({names}). 모듈당 1개만 둔다")
        if behavior and records and not self.allow_public_records:
            names = ", ".join(c.name for c in records)
            self.add(records[0], "R1", "error", f"공개 record({names})가 behavior class와 같은 모듈에 있다. types 모듈로 옮기거나 `_` 접두사를 쓴다")
        if not behavior and not records and top_funcs:
            self.add(None, "R1", "error", "공개 class가 없다")
        for outer in ast.walk(self.tree):
            if isinstance(outer, (ast.FunctionDef, ast.AsyncFunctionDef)):
                for inner in self._nested_defs(outer):
                    self.add(inner, "R1", "error", f"중첩 함수 `{inner.name}` → 메서드로 꺼낸다")

    @staticmethod
    def _nested_defs(func: FuncDef) -> list[FuncDef]:
        found: list[FuncDef] = []
        stack = list(ast.iter_child_nodes(func))
        while stack:
            cur = stack.pop()
            if isinstance(cur, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found.append(cur)
                continue
            if isinstance(cur, (ast.ClassDef, ast.Lambda)):
                continue
            stack.extend(ast.iter_child_nodes(cur))
        return found

    # ---- R2 -------------------------------------------------------------
    def _r2_dataclass(self, cls: ast.ClassDef) -> None:
        dec = dataclass_decorator(cls)
        if dec is None:
            return
        if dc_flag(dec, "frozen") is not True:
            self.add(cls, "R2", "error", f"dataclass `{cls.name}`에 frozen=True가 없다")
        annotations = [n for n in cls.body if isinstance(n, ast.AnnAssign)]
        text = " ".join(ast.unparse(a.annotation) for a in annotations)
        if PANDAS_RE.search(text) and dc_flag(dec, "eq") is not False:
            self.add(cls, "R2", "error", f"`{cls.name}`는 pandas/numpy 값을 담으므로 eq=False가 필요하다")
        for a in annotations:
            if MUTABLE_RE.match(ast.unparse(a.annotation)):
                self.add(a, "R2", "warning", "frozen이어도 list/dict/set 필드는 바뀔 수 있다 → tuple/Mapping 사용")

    # ---- class level ----------------------------------------------------
    def _class_rules(self, cls: ast.ClassDef) -> None:
        methods = methods_of(cls)
        flow_numbers = self._r3_module_doc(methods)
        self._r3_method_docs(methods, flow_numbers)
        self._r4_order(cls, methods)
        self._r5_placeholders(methods)

    def _r3_module_doc(self, methods: list[FuncDef]) -> set[int]:
        doc = ast.get_docstring(self.tree, clean=False)
        if not doc or not doc.strip():
            self.add(None, "R3", "error", "모듈 맨 위 docstring이 없다")
            return set()
        lines = [ln for ln in doc.splitlines() if ln.strip()]
        flow_re = re.compile(rf"^\s*({CIRCLED_CLASS}+(?:~{CIRCLED_CLASS}+)?)\s+(.*)$")
        flow_lines = [(i, m) for i, ln in enumerate(lines) if (m := flow_re.match(ln))]
        pos_in = next((i for i, ln in enumerate(lines) if re.search(r"입력|Inputs?", ln)), None)
        pos_out = next((i for i, ln in enumerate(lines) if re.search(r"출력|Outputs?", ln)), None)
        pos_use = next((i for i, ln in enumerate(lines) if re.search(r"사용 예|Usage|Example", ln)), None)
        pos_flow = flow_lines[0][0] if flow_lines else None
        for label, pos in (("입력", pos_in), ("출력", pos_out), ("실행 흐름(①②…)", pos_flow), ("사용 예", pos_use)):
            if pos is None:
                self.add(None, "R3", "error", f"모듈 docstring에 {label}이 없다")
        if pos_in is not None and pos_flow is not None and pos_use is not None and not (pos_in < pos_flow < pos_use):
            self.add(None, "R3", "error", "모듈 docstring 순서가 목적 → 입력/출력 → 흐름 → 사용 예가 아니다")
        if re.search(r"기입|TODO|FIXME", doc):
            self.add(None, "R3", "warning", "docstring에 자리표시자(기입/TODO)가 남아 있다. 실제 번호를 쓰거나 `해당 없음`으로 적는다")
        names = {m.name for m in methods}
        numbers: set[int] = set()
        for _, m in flow_lines:
            numbers.update(leading_numbers(m.group(1)))
            for name in re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", m.group(2)):
                if name not in names:
                    self.add(None, "R3", "error", f"흐름 {m.group(1)}이(가) 가리키는 메서드 `{name}`이 class에 없다")
        return numbers

    def _r3_method_docs(self, methods: list[FuncDef], flow_numbers: set[int]) -> None:
        for m in methods:
            if is_dunder(m.name) or not m.name.startswith("_"):
                continue
            nums = leading_numbers(ast.get_docstring(m, clean=False) or "")
            if not nums:
                self.add(m, "R3", "error", f"private 메서드 `{m.name}`의 docstring이 흐름 번호(①②…)로 시작하지 않는다")
            elif flow_numbers and not set(nums) <= flow_numbers:
                self.add(m, "R3", "error", f"`{m.name}`의 번호가 모듈 docstring 흐름에 없다")

    def _r4_order(self, cls: ast.ClassDef, methods: list[FuncDef]) -> None:
        plain = [m for m in methods if not is_dunder(m.name)]
        init = next((m for m in methods if m.name == "__init__"), None)
        if init is not None and plain and init.lineno > plain[0].lineno:
            self.add(init, "R4", "error", "`__init__`은 다른 메서드보다 위(클래스 상수 바로 아래)에 둔다")
        public = [m for m in plain if not m.name.startswith("_")]
        if not public:
            self.add(cls, "R4", "warning", "공개 진입점이 없다")
            return
        for m in plain:
            if m.name.startswith("_") and m.lineno > public[0].lineno:
                self.add(m, "R4", "error", f"private `{m.name}`이 공개 진입점 `{public[0].name}` 아래에 있다. 진입점은 맨 아래")
        last_num, last_name = 0, ""
        for m in plain:
            if not m.name.startswith("_"):
                continue
            nums = leading_numbers(ast.get_docstring(m, clean=False) or "")
            if not nums:
                continue
            if nums[0] < last_num:
                self.add(m, "R4", "error", f"`{m.name}`(번호 {nums[0]})이 `{last_name}`(번호 {last_num}) 뒤에 있다. 흐름 번호 순으로 정의한다")
            last_num, last_name = max(last_num, nums[-1]), m.name
        self._r4_call_order(plain, public[-1])

    def _r4_call_order(self, plain: list[FuncDef], entry: FuncDef) -> None:
        index = {m.name: i for i, m in enumerate(plain) if m.name.startswith("_")}
        # 안쪽 호출(인자)이 먼저 평가되므로 Call 노드의 끝 위치 순으로 실행 순서를 근사한다.
        calls = [
            n for n in ast.walk(entry)
            if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute)
            and isinstance(n.func.value, ast.Name)
            and n.func.value.id == "self"
            and n.func.attr in index
        ]
        seen: list[str] = []
        for n in sorted(calls, key=lambda n: (n.end_lineno or 0, n.end_col_offset or 0)):
            name = n.func.attr  # type: ignore[attr-defined]
            if name not in seen:
                seen.append(name)
        positions = [index[name] for name in seen]
        if positions != sorted(positions):
            self.add(entry, "R4", "warning", f"`{entry.name}`의 호출 순서({' → '.join(seen)})와 정의 순서가 다르다")

    def _r5_placeholders(self, methods: list[FuncDef]) -> None:
        for m in methods:
            for node in ast.walk(m):
                if isinstance(node, ast.Raise) and node.exc is not None and "NotImplementedError" in ast.unparse(node.exc):
                    self.add(node, "R5", "warning", f"`{m.name}`에 NotImplementedError 자리표시자가 있다. 원본 본문을 옮긴다")
            body = [n for n in m.body if not is_docstring_stmt(n)]
            if body and all(
                isinstance(n, ast.Pass) or (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and n.value.value is Ellipsis)
                for n in body
            ):
                self.add(m, "R5", "warning", f"`{m.name}`의 본문이 비어 있다(pass/...)")


def iter_files(paths: list[str], include_tests: bool) -> list[Path]:
    out: list[Path] = []
    skip = SKIP_DIRS - ({"tests"} if include_tests else set())
    for raw in paths:
        p = Path(raw)
        if p.is_file():
            out.append(p)
            continue
        for f in sorted(p.rglob("*.py")):
            if set(f.relative_to(p).parts[:-1]) & skip:
                continue
            if f.name == "__init__.py" or (not include_tests and (f.name.startswith("test_") or f.name == "conftest.py")):
                continue
            out.append(f)
    return out


def check_file(path: Path, *, allow_funcs: set[str], allow_public_records: bool) -> list[Finding]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError as e:
        return [Finding(str(path), e.lineno or 1, "SYNTAX", "error", f"구문 오류: {e.msg}")]
    return ModuleChecker(path, tree, allow_funcs=allow_funcs, allow_public_records=allow_public_records).run()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="단일 class 모듈 스타일 검사기")
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--allow-func", action="append", default=[], help="허용할 모듈 레벨 함수 이름(예: main)")
    ap.add_argument("--allow-public-records", action="store_true", help="behavior class와 같은 모듈의 공개 record를 허용")
    ap.add_argument("--include-tests", action="store_true")
    ap.add_argument("--strict", action="store_true", help="경고도 실패로 처리")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    files = iter_files(args.paths, args.include_tests)
    findings: list[Finding] = []
    for f in files:
        findings += check_file(f, allow_funcs=set(args.allow_func), allow_public_records=args.allow_public_records)
    errors = sum(f.level == "error" for f in findings)
    warnings = len(findings) - errors
    if args.json:
        print(json.dumps([asdict(f) for f in findings], ensure_ascii=False, indent=2))
    else:
        for f in findings:
            print(f"{f.path}:{f.line}: [{f.rule}] {f.level} {f.message}")
        print(f"{errors} error(s), {warnings} warning(s) in {len(files)} file(s)")
    return 1 if errors or (args.strict and warnings) else 0


if __name__ == "__main__":
    sys.exit(main())
