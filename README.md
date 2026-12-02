# Python agent skills (v2)

Claude 스킬 두 개를 한 저장소에서 관리한다.

| 스킬 | 용도 |
|---|---|
| `skills/python-agent-dev` | Python 3.12 에이전트·RAG·GraphRAG·시맨틱 레이어·FastAPI 개발 관례 |
| `skills/code-style-refactor` | 동작을 바꾸지 않는 "단일 class 모듈" 구조 리팩터링, 규칙 점검 |

v1(`code_style` 하나에 모두 포함)에서 바뀐 점
- 스킬을 둘로 나눠 일반 Python 작업에는 얇은 스킬만, 스타일 리팩터링 요청에만 두 번째 스킬이 로드된다.
- 규칙을 사람이 읽는 문장에만 두지 않고 `scripts/check_style.py`(AST 검사)로 자동 검사한다. 모듈당 공개 class 1개, 중첩·모듈 함수 금지, frozen dataclass, docstring 번호, 정의 순서, 진입점 맨 아래를 확인한다.
- 리팩터링 전후 비교를 `scripts/snapshot_compare.py`로 한다. 파일 출력뿐 아니라 LLM·RAG처럼 비결정적인 코드의 반환값 스냅샷과 호출 기록 비교 절차를 `workflow.md`에 넣었다.
- Lite(채팅에 코드 붙여넣기)와 Full(저장소 실행) 모드를 나눴다. Lite에서는 출력 동등성을 "미검증"으로 명시한다.
- 예시(`references/example_text2cypher.py`)를 원본과 같은 호출 순서, 트레이스, 예외 범위, 공개 이름으로 고쳤고, 자리표시자 금지 규칙을 넣었다.
- 빠졌던 규칙(다단계 분석·보고서 모듈 분리)과 경계 사례(공개 record 위치, 공유 헬퍼, 분기 번호)를 `references/rules.md`에 추가했다.
- LLM 생성 질의 안전, 검색 평가, fake LLM 테스트, CI, Docker는 `python-agent-dev/references/llm-safety-testing-ci.md`에 추가했다.
- `evals/`에 테스트 프롬프트·트리거 질의·원본 fixture를 넣었다.

## 사용

```bash
make test   # check_style.py, snapshot_compare.py 자체 테스트
make zip    # dist/python-agent-dev.zip, dist/code-style-refactor.zip 생성
python skills/code-style-refactor/scripts/check_style.py src/        # 규칙 검사
```

- **Claude.ai**: Settings의 Skills에서 `dist/*.zip`을 각각 업로드한다. zip 안에 스킬 폴더가 최상위로 들어 있다.
- **Claude Code**: `cp -r skills/* ~/.claude/skills/` 또는 프로젝트의 `.claude/skills/`에 복사한다. Full 모드의 베이스라인 실행, 모듈별 커밋, `gh pr create`는 Claude Code에서 동작한다.

## 알려진 한계
- `check_style.py`는 구조 규칙만 검사한다. 동작 보존은 검사하지 못하므로 `snapshot_compare.py`와 fake 기반 시나리오로 확인한다.
- 호출 순서 검사(R4)는 진입점의 직접 호출만 보는 근사이며 경고로 보고한다.
- 업로드 형식과 Skills 메뉴 이름은 Claude 버전에 따라 다를 수 있으니 실제 업로드로 확인한다.
