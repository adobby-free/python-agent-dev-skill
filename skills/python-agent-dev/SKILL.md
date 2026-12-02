---
name: python-agent-dev
description: Python 3.12 development conventions for agent, RAG, GraphRAG, semantic-layer (dbt/MetricFlow), FastAPI, PostgreSQL, Weaviate, Neo4j and Docker Compose projects. Use when writing, extending, reviewing or debugging Python code in these stacks, designing LangGraph/LangChain workflows, adding retrieval or Text2Cypher features, setting up project layout, uv/Ruff/pytest/mypy, error catalogs, or logging. In Korean - "파이썬 에이전트 개발", "RAG/GraphRAG 구현", "에러·로그 구조", "프로젝트 구조 잡아줘". Do NOT use for structure-only restyling or class-based module cleanup; that belongs to the code-style-refactor skill.
---

# Python agent development

저장소가 기준이다. 편집 전에 저장소의 지침, 레이아웃, 의존성 선언과 락파일, 인접 코드를 읽고 이미 있는 관례를 지킨다. 같은 문제를 푸는 두 번째 방법을 이유 없이 들이지 않는다. 사용자가 쓰는 언어로 답하고, 코드 주석과 docstring은 저장소의 기존 언어를 따른다.

구조만 정리하는 리팩터링(스타일 리팩터링, 클래스화, 진입점 위치 정리)은 `code-style-refactor` 스킬로 넘긴다. 이 스킬은 기능 구현과 설계에 쓴다.

## 1. 변경 전에 확인
1. `CLAUDE.md`, `AGENTS.md`, README, `pyproject.toml`, 락파일, Docker Compose, 스크립트, 인접 코드를 읽는다.
2. 진입점, 컴포넌트 경계, 기존 테스트·검사 명령, 런타임 설정, 실제로 고정된 라이브러리 버전을 파악한다.
3. 규칙끼리 충돌하면 프로젝트의 명시 지침과 동작하는 코드를 근거로 고르고 선택을 한 줄로 밝힌다.
4. 로컬 파일과 설치된 버전으로 답이 안 나오는 버전별 API만 공식 문서(고정 버전 기준)로 확인한다.
5. 설계에 맞는 가장 작은 변경을 한다. 관련 없는 정리는 섞지 않는다.

## 2. 프로젝트 레이아웃
새 프로젝트는 `references/project-structure.md`의 레이아웃을 따르되, 쓰는 디렉터리와 진입점만 만든다. 안 쓰는 구성요소의 빈 폴더나 스텁은 만들지 않는다. 기존 프로젝트는 템플릿에 맞추려고 파일을 옮기지 않는다. 마이그레이션 요청이 있을 때만 옮긴다.

## 3. Python과 의존성
- 새 프로젝트는 Python 3.12, `uv`, Ruff, pytest, mypy. 기존 프로젝트는 선언된 버전과 도구를 따른다.
- 함수·메서드·공개 데이터 구조·의존성 경계에 타입을 붙인다. 검사를 통과시키려고 `Any`, 캐스트, ignore를 남발하지 않는다.
- I/O 경계에서는 async를 끝까지 유지한다. 이벤트 루프에서 동기 네트워크·DB·파일·subprocess를 부르지 않는다.
- DB, 벡터 저장소, 그래프 저장소, 모델 클라이언트, 시계, 외부 서비스는 생성자/함수 인자로 주입한다. import 시점 연결과 숨은 전역 클라이언트를 만들지 않는다.
- 세부는 `references/python-conventions.md`.

## 4. 에이전트·검색·시맨틱 레이어 경계
- LangGraph는 명시적 그래프와 상태 전이에 쓴다. 상태와 노드 입출력은 타입으로 좁히고, 부작용은 주입된 어댑터 뒤에 둔다.
- 검색, 재순위화, 프롬프트 조립, 답변 생성은 입출력을 관찰할 수 있게 분리한다.
- Weaviate, Neo4j, PostgreSQL 접근은 인프라 어댑터 뒤에 둔다. 어떤 데이터와 질의를 어느 저장소가 맡는지 문서화한다.
- dbt·MetricFlow 정의는 루트 `dbt/`에, 파이썬 런타임은 `src/semantic/`에 둔다. 같은 지표 정의를 두 곳에 구현하지 않는다.
- FastAPI 라우트는 얇게 유지한다. 입력 검증, 서비스 호출, 알려진 오류의 안정적 응답 매핑만 한다.
- Docker Compose를 쓰는 저장소는 서비스 설정, 헬스체크, 볼륨, 기동 순서를 Compose에 둔다. 자격 증명은 환경/시크릿 설정에 둔다.
- 세부는 `references/agent-and-data-stack.md`. **LLM이 만든 쿼리를 실행하거나, 검색·프롬프트 품질을 테스트·평가하거나, CI·컨테이너를 다룰 때는 `references/llm-safety-testing-ci.md`를 먼저 읽는다.**

## 5. 오류와 로그
- 오류는 중앙 스키마/레지스트리에 등록하고(`code`, `name`, 공개 메시지, 전송 메타데이터), 호출 지점에서 임의의 공개 코드를 만들지 않는다.
- 사용자에게 보이는 오류와 내부 진단을 분리한다. 응답에는 등록된 공개 코드·이름·메시지와 상관관계 ID만 넣고 트레이스백, SQL, 자격 증명, 공급자 페이로드, 비공개 문서 텍스트는 넣지 않는다.
- 예외를 번역할 때 원인을 보존한다(`raise DomainError(...) from exc`). 예상 못 한 예외를 삼키지 않는다. 실패를 소유한 경계에서 한 번만 로그한다.
- 파일 로그는 기본적으로 `logs/` 아래 `.log`, JSON/텍스트는 런타임에 선택할 수 있게 한다. 비밀과 민감 데이터는 기록 전에 가린다.
- 세부는 `references/errors-and-logging.md`.

## 6. 변경과 검증
1. 저장소의 계층과 이름 규칙에 맞춘 집중된 변경을 한다.
2. 바뀐 동작과 중요한 오류 경로의 테스트를 추가/수정한다. 단위 테스트는 주입한 fake로 격리하고, 어댑터 연결은 통합 테스트로 확인한다.
3. 저장소의 검사 명령(`scripts/check.sh`가 있으면 우선)을 실행한다.
4. 통과·실패·못 돌린 검사를 구분해 보고한다. 안 돌린 검사를 통과했다고 말하지 않는다.
5. 사용자가 요청하지 않으면 커밋·배포하지 않는다.
