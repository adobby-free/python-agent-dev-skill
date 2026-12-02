#!/usr/bin/env python3
"""출력 디렉터리 또는 반환값 스냅샷을 정규화해 리팩터링 전후가 같은지 비교한다. 표준 라이브러리만 쓴다.

입력: 출력 디렉터리(record/compare), JSON 파일 두 개(diff), 또는 파이썬 객체(`snapshot()`)
출력: 파일별 SAME/DIFF/MISSING/NEW와 마지막 `SAME, n files` 또는 `DIFF`. 다르면 종료 코드 1.
정규화: JSON 키 정렬·float 소수 6자리 반올림·--omit 필드 제거, CSV는 --sort-rows일 때만 행 정렬,
        XLSX는 시트·좌표별 값(openpyxl 필요), PNG/HTML/ZIP 등은 목록만 남기고 비교에서 제외한다.

사용 예:
    python snapshot_compare.py record out/ --out baseline.json --omit created_at,elapsed_ms
    python snapshot_compare.py compare out/ baseline.json
    python snapshot_compare.py diff before.json after.json --omit elapsed_ms
"""

from __future__ import annotations

import argparse
import csv
import dataclasses
import hashlib
import io
import json
import sys
from pathlib import Path
from typing import Any

EXCLUDED_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".html", ".zip", ".pdf"}


def snapshot(obj: Any, *, omit: frozenset[str] = frozenset(), ndigits: int = 6) -> Any:
    """dataclass·Mapping·시퀀스·float을 비교 가능한 JSON 값으로 바꾼다. 메모리 반환값 비교에 쓴다."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        obj = {f.name: getattr(obj, f.name) for f in dataclasses.fields(obj)}
    if isinstance(obj, dict) or hasattr(obj, "items"):
        return {str(k): snapshot(v, omit=omit, ndigits=ndigits) for k, v in sorted(obj.items(), key=lambda kv: str(kv[0])) if str(k) not in omit}
    if isinstance(obj, (list, tuple)):
        return [snapshot(v, omit=omit, ndigits=ndigits) for v in obj]
    if isinstance(obj, float):
        return round(obj, ndigits)
    return obj


def _csv_rows(raw: bytes, sort_rows: bool, ndigits: int) -> list[list[str]]:
    rows = [list(r) for r in csv.reader(io.StringIO(raw.decode("utf-8-sig")))]
    norm = [[_round_cell(c, ndigits) for c in r] for r in rows]
    return sorted(norm) if sort_rows else norm


def _round_cell(cell: str, ndigits: int) -> str:
    try:
        return repr(round(float(cell), ndigits)) if "." in cell else cell
    except ValueError:
        return cell


def _xlsx_cells(path: Path, ndigits: int) -> dict[str, Any] | None:
    try:
        import openpyxl  # type: ignore[import-not-found]
    except ImportError:
        return None
    wb = openpyxl.load_workbook(path, data_only=True)
    return {ws.title: {c.coordinate: snapshot(c.value, ndigits=ndigits) for row in ws.iter_rows() for c in row if c.value is not None} for ws in wb.worksheets}


def digest(path: Path, *, omit: frozenset[str], sort_rows: bool, ndigits: int) -> tuple[str, str]:
    """(kind, sha256) 반환. kind가 excluded면 비교 대상이 아니다."""
    suffix = path.suffix.lower()
    if suffix in EXCLUDED_SUFFIXES:
        return "excluded", ""
    raw = path.read_bytes()
    if suffix == ".json":
        payload: Any = snapshot(json.loads(raw), omit=omit, ndigits=ndigits)
        kind = "json"
    elif suffix == ".csv":
        payload, kind = _csv_rows(raw, sort_rows, ndigits), "csv"
    elif suffix in {".xlsx", ".xlsm"}:
        payload = _xlsx_cells(path, ndigits)
        if payload is None:
            return "excluded", ""
        kind = "xlsx"
    else:
        payload, kind = raw.decode("utf-8", errors="replace").replace("\r\n", "\n"), "text"
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return kind, hashlib.sha256(text.encode()).hexdigest()


def scan(root: Path, *, omit: frozenset[str], sort_rows: bool, ndigits: int) -> dict[str, dict[str, str]]:
    return {
        str(p.relative_to(root)): dict(zip(("kind", "hash"), digest(p, omit=omit, sort_rows=sort_rows, ndigits=ndigits)))
        for p in sorted(root.rglob("*")) if p.is_file()
    }


def diff_values(a: Any, b: Any, path: str = "$", out: list[str] | None = None, limit: int = 20) -> list[str]:
    out = [] if out is None else out
    if len(out) >= limit:
        return out
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k not in a or k not in b:
                out.append(f"{path}.{k}: {'없음' if k not in a else '있음'} → {'없음' if k not in b else '있음'}")
            else:
                diff_values(a[k], b[k], f"{path}.{k}", out, limit)
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append(f"{path}: 길이 {len(a)} → {len(b)}")
        for i, (x, y) in enumerate(zip(a, b)):
            diff_values(x, y, f"{path}[{i}]", out, limit)
    elif a != b:
        out.append(f"{path}: {a!r} → {b!r}")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="리팩터링 전후 출력 동등성 비교")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("record", "compare", "diff"):
        sp = sub.add_parser(name)
        sp.add_argument("--omit", default="", help="쉼표로 구분한 제외 필드(예: created_at,elapsed_ms)")
        sp.add_argument("--sort-rows", action="store_true", help="행 순서가 출력 계약이 아닐 때만 CSV 행을 정렬")
        sp.add_argument("--round", type=int, default=6, dest="ndigits")
        if name == "record":
            sp.add_argument("root")
            sp.add_argument("--out", required=True)
        elif name == "compare":
            sp.add_argument("root")
            sp.add_argument("baseline")
        else:
            sp.add_argument("a")
            sp.add_argument("b")
    args = ap.parse_args(argv)
    omit = frozenset(x for x in args.omit.split(",") if x)

    if args.cmd == "diff":
        a = snapshot(json.loads(Path(args.a).read_text(encoding="utf-8")), omit=omit, ndigits=args.ndigits)
        b = snapshot(json.loads(Path(args.b).read_text(encoding="utf-8")), omit=omit, ndigits=args.ndigits)
        diffs = diff_values(a, b)
        print("SAME" if not diffs else "DIFF\n" + "\n".join(diffs))
        return 1 if diffs else 0

    files = scan(Path(args.root), omit=omit, sort_rows=args.sort_rows, ndigits=args.ndigits)
    if args.cmd == "record":
        rules = {"omit": sorted(omit), "sort_rows": args.sort_rows, "round": args.ndigits}
        Path(args.out).write_text(json.dumps({"rules": rules, "files": files}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        compared = sum(v["kind"] != "excluded" for v in files.values())
        print(f"recorded {compared} files ({len(files) - compared} excluded); omitted fields: {sorted(omit) or '없음'}")
        return 0

    base = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
    bfiles: dict[str, dict[str, str]] = base["files"]
    bad = 0
    for rel in sorted(set(files) | set(bfiles)):
        old, new = bfiles.get(rel), files.get(rel)
        if old is None:
            status = "NEW"
        elif new is None:
            status = "MISSING"
        elif new["kind"] == "excluded" or old["kind"] == "excluded":
            status = "EXCLUDED"
        else:
            status = "SAME" if old["hash"] == new["hash"] else "DIFF"
        bad += status in {"NEW", "MISSING", "DIFF"}
        print(f"{status:8} {rel}")
    compared = sum(v["kind"] != "excluded" for v in files.values())
    print(f"SAME, {compared} files" if not bad else f"DIFF ({bad} file(s))")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
