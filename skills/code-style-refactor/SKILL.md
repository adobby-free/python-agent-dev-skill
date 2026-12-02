---
name: code-style-refactor
description: Behavior-preserving "single-class module" restyle for Python. Use whenever the user asks for style refactoring, class-based modularization, structure-only cleanup, "code_style", making scripts share one layout, checking code against the module rules, or placing the public entry method last — in Korean "스타일 리팩터링", "클래스화", "구조만 정리", "모듈당 클래스 하나", "진입점 맨 아래", "docstring 실행 흐름 번호(①②③)", "이 코드 규칙 지켜졌는지 확인". Also use when the user pastes a Python module and asks whether it follows these rules. Do NOT use for feature work, bug fixes, or generic formatting/linting.
---

# Code style refactor: 단일 class 모듈

목표: 새로 읽는 사람이 모듈 하나를 위에서 아래로 읽으면 실행 흐름이 보이게 만든다. 계산과 외부에서 보이는 결과는 바꾸지 않는다. 기능 추가나 버그 수정은 이 작업에 섞지 않는다. 섞이면 따로 처리하자고 알린다.

## 네 가지 규칙 (상세와 경계 사례는 `references/rules.md`)

1. **모듈 하나에 공개 behavior class 하나.** 보조 함수와 중첩 함수는 class 안의 `_이름` 메서드로 옮긴다. 여러 단계 분석은 단계마다 모듈 하나·class 하나로 나누고, 보고서 모듈도 같다.
2. **결과와 중간 묶음은 `@dataclass(frozen=True)`.** pandas/numpy 값을 담으면 `eq=False`. 메서드끼리 바깥 변수(클로저)를 공유하지 않고 묶음을 인자로 넘긴다.
3. **모듈 맨 위 docstring**: 한 줄 목적 → 입력·출력·관련 가설/요구사항 → 실행 흐름 ①②③(각 번호에 메서드 이름) → 사용 예 2~3줄. 메서드 docstring 첫머리에 같은 번호를 붙인다.
4. **정의 순서 = 실행 순서.** `__init__`이 위, private 메서드가 흐름 번호 순으로 그 아래, 외부에서 부르는 공개 진입점(`run()`, `retrieve()` 등)은 **맨 아래**.

## 모드 고르기

- **Lite** (채팅에 코드를 붙여넣은 경우, 저장소가 없을 때): 구조만 고치고 `scripts/check_style.py`로 구조를 검증한다. 출력 동등성은 실행할 수 없으니 "미검증"이라고 분명히 말한다.
- **Full** (Claude Code 등 저장소에서 실행 가능할 때): `references/workflow.md`의 전체 절차를 따른다. 베이스라인 기록, 모듈별 비교, `STYLE.md`, 커밋 단위까지 포함한다.
- 애매하면 Lite로 시작하고, 저장소가 있다고 확인되면 Full로 올린다.

## Lite 절차

1. 코드를 파일로 저장해 `python scripts/check_style.py <파일>`을 먼저 돌려 위반 목록을 얻는다. 실행 환경이 없으면 규칙 4개를 눈으로 점검한다.
2. 아래 "하지 말 것"을 지키며 수정한다. 작업 중 계산이 아닌 것까지 바뀌려 하면 바꾸지 말고 기록한다.
3. 수정본에 `check_style.py`를 다시 돌려 오류 0을 확인한다. 자리표시자 경고(R5)는 아래 규칙대로 처리한다.
4. 아래 "응답 형식"으로 답한다.

## 응답 형식 (Lite)

1. 규칙 점검표: 규칙 1~4마다 통과/위반과 위반 위치 한 줄.
2. 수정한 코드 전체를 코드 블록 하나로.
3. **동작이 달라질 수 있는 지점**: 바뀐 이름, 호출 순서, 예외 처리 범위, 트레이스·로그 내용. 없으면 "없음"이라고 쓴다.
4. 검증 상태: `check_style.py` 결과, 출력 동등성은 미검증임을 명시.

## 하지 말 것

- **자리표시자 금지.** `NotImplementedError`나 `...` 본문을 결과에 남기지 않는다. 옮길 본문이 보이지 않으면 만들어 내지 말고 사용자에게 요청하거나 그 함수는 건드리지 않고 이유를 적는다.
- **공개 이름 변경 금지.** 외부에서 부르는 메서드를 `_`로 숨기려면 호출처를 확인하고 사용자 승인을 받는다. 확인 전에는 공개로 두고 진입점과 함께 맨 아래에 둔다.
- 호출 순서, 부작용, 예외 처리 범위(어느 문장이 `try` 안인지), 트레이스·로그·직렬화 인자를 바꾸지 않는다.
- `x or default`를 `is not None`으로 바꾸는 것처럼 의미가 달라질 수 있는 정리는 하지 않고, 후보로 기록만 한다.
- 버그를 발견하면 고치지 않고 위치·증상·영향을 보고한다.
- "관련 가설·요구사항" 칸에 `(번호 기입)` 같은 자리표시자를 두지 않는다. 저장소 문서에서 찾은 실제 번호를 쓰고, 없으면 `해당 없음`으로 적고 사용자에게 알린다.

## 자료

- `references/rules.md`: 규칙의 경계 사례(공개 record 위치, 공유 헬퍼, 분기 번호, 번호 부족, docstring 언어, 동작 보존 목록).
- `references/workflow.md`: Full 모드 절차, LLM/RAG 코드의 동등성 검증, 어댑터 주입, `gh` 커밋·PR.
- `references/example_text2cypher.py`: 원본과 호출 순서·트레이스·예외 범위가 같은 완성 예시. 스텁(`...`)은 이 예시에서만 허용된다.
- `scripts/check_style.py`: 규칙 R1~R5 검사. `scripts/snapshot_compare.py`: 출력·반환값 정규화 비교. 사용법은 각 파일 상단 docstring.
- `assets/STYLE.md.template`: Full 모드에서 저장소에 두는 기록 양식.
