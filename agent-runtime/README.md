# agent-runtime

LangGraph로 만든 로컬 LLM 에이전트 런타임. Ollama를 감싸서 OpenAI 호환 API로
다시 노출하고, 매 질문을 분류 → 해당 카테고리의 도구 실행 2단계로 처리한다.

```
Open WebUI (38080) --OpenAI API Connection--> agent-runtime (38081) --ChatOllama--> Ollama (11434)
```

## 목차

- [요청 처리 흐름](#요청-처리-흐름)
- [그래프 구조](#그래프-구조-appgraphpy)
- [도구](#도구-apptoolspy)
- [화면에 보이는 방식](#화면에-보이는-방식-appmainpy)
- [디렉토리 구성](#디렉토리-구성)
- [설정(환경변수)](#설정환경변수-appconfigpy)
- [엔드포인트](#엔드포인트)
- [Open WebUI 연결](#open-webui-연결)
- [도구 추가하는 법](#도구-추가하는-법)
- [로컬 실행 (Docker 없이)](#로컬-실행-docker-없이)
- [알려진 한계](#알려진-한계)

## 요청 처리 흐름

사용자가 아무 질문이나 입력하면, 내부적으로 항상 2단계를 거친다.

```
사용자 질문
   │
   ▼
① 분류(classify)  — LLM에게 "query_db / search_docs / none 중 뭐냐" 물어봄
   │
   ▼
② 도구 사용(agent → tools)  — 분류된 카테고리에 묶인 도구만 호출 가능
   │
   ▼
최종 답변
```

예시 (실제 로그):

```
Q: "products 테이블에 있는 상품 보여줘"
 1) classify_question(question="...") → "query_db"
 2) query_db(sql="SELECT * FROM products;") → "id, name, price\n1, placeholder-widget, 1000\n..."
 3) 최종 답변: "products 테이블에 있는 상품 정보는 다음과 같습니다: ..."
```

`none` 카테고리(일반 대화)도 예외 분기 없이 "query_db/search_docs와 똑같이
도구를 호출하는 흐름"을 그대로 타도록 만들어져 있다 — 그래서 아무 질문에나
항상 2단계(분류 → 도구)가 보인다.

## 그래프 구조 (`app/graph.py`)

LangGraph `StateGraph`로 아래 순서를 고정한다.

```
START
  │
  ▼
classify  ──────────────────┐
  │                          │  (고정 1회 실행, 조건 분기 없음)
  ▼                          │
agent ◀────────────┐         │
  │                 │        │
  │ tool_calls 있음? │        │
  ├─ 예 ──▶ tools ──┘        │
  │                          │
  └─ 아니오 ──▶ END          │
                             │
(참고: classify 노드도 내부적으로
 AIMessage(tool_calls=...) + ToolMessage
 형태를 만들어 tools 노드 없이 직접
 상태를 갱신한다 — 아래 "classify는
 왜 도구 호출처럼 보이나" 참고)
```

- **`classify`**: 매 요청 맨 처음 무조건 실행되는 고정 단계. 사용자 질문을
  LLM에게 보여주고 `query_db` / `search_docs` / `none` 중 하나로만 답하게
  강제한다 (`_classify_node`).
- **`agent`**: `classify`가 정한 카테고리에 묶인 도구만 쓸 수 있는 모델
  (`_model_by_category`)을 호출한다. 모델이 도구 호출(`tool_calls`)을
  반환하면 `tools_condition`이 `tools` 노드로 보내고, 아니면 `END`로 끝낸다.
  `none` 카테고리일 때는 모델의 자율 판단에 맡기지 않고 `none` 도구를
  **강제로** 한 번 호출하도록 코드가 직접 개입한다 — query_db/search_docs와
  동일한 모양의 흐름을 만들기 위해서다.
- **`tools`**: `ToolNode(TOOLS)` — 실제 모델이 요청한 도구를 실행하고
  결과를 `ToolMessage`로 돌려준 뒤 다시 `agent`로 간다.

### classify는 왜 "도구 호출"처럼 보이나

`classify`는 그래프 분기(conditional edge)가 아니라 **항상 먼저 실행되는
고정 단계**라서 원래는 "도구 호출"이 아니다. 하지만 사용자에게 "어떤
카테고리로 분류됐는지"를 다른 도구 호출들과 똑같은 방식으로 보여주기 위해,
`_classify_node`가 의도적으로 `AIMessage(tool_calls=[{"name":
"classify_question", ...}])` + `ToolMessage(content=category)` 쌍을 직접
만들어서 상태에 끼워 넣는다. 그 결과 `main.py`의 "도구 호출 시각화" 로직이
`classify_question`도 일반 도구 호출과 똑같이 처리해서 노출한다.

## 도구 (`app/tools.py`)

| 도구 | 입력 | 동작 | 위험도 제어 |
|---|---|---|---|
| `query_db` | `sql: str` | 로컬 SQLite(`data/app.db`)에 쿼리 실행 후 결과를 텍스트로 반환 | **`SELECT`로 시작하지 않으면 도구 자체가 거부**한다 (`re.match(r"^\s*select\b", ...)`). `DELETE`/`DROP` 등은 DB에 닿기 전에 막힘 |
| `search_docs` | `query: str` | `data/docs/*` 파일들을 한 줄씩 훑어 `query`가 포함된 줄 주변을 반환 (단순 substring 매칭, 임베딩 검색 아님) | 읽기 전용이라 별도 위험도 제어 없음 |
| `none` | `question: str` | 실제 조회를 하지 않고 "도구 없이 직접 답변할 것"이라는 고정 문자열만 반환 | 부작용 없음 |

**지금은 모두 placeholder 데이터다.** `query_db`는 첫 호출 시
`products(id, name, price)` 테이블을 자동 생성하고 더미 행 3개를 채운다
(`_ensure_seed_db`). `search_docs`는 `data/docs/`의 샘플 문서 2개를 대상으로
한다. 모델이 생성하는 **SQL 자체는 하드코딩이 아니며**, 질문에 따라 실제로
다른 SELECT 문을 만들어낸다 — `query_db` 도구는 그 SQL을 실행하고 SELECT
여부만 검사하는 역할만 한다.

> 도구 각자가 자기 위험도를 판단해서 거부하는 구조다(그래프 전체에 걸린
> 승인 게이트가 아니라 도구 단위 체크). 나중에 쓰기/삭제처럼 실제로 위험한
> 동작을 하는 도구를 추가하게 되면, 그 도구 안에서 LangGraph의
> `interrupt()`를 호출해 사람 승인을 기다리게 하는 것이 자연스러운 확장
> 지점이다.

## 화면에 보이는 방식 (`app/main.py`)

모든 도구 호출(`classify_question` 포함)은 아래처럼 접을 수 있는 블록으로
변환되어 답변 앞에 붙는다 (`_format_tool_block`).

```markdown
<details>
<summary>🔧 query_db(sql='SELECT * FROM products;')</summary>

```
id, name, price
1, placeholder-widget, 1000
...
```
</details>
```

Open WebUI가 마크다운을 렌더링하면 접힌 카드로 보여서, Claude Code의 "Ran N
commands"와 비슷한 느낌을 준다. 비스트리밍(`/v1/chat/completions`,
`stream:false`)과 스트리밍(SSE) 둘 다 같은 포맷으로 노출되며, 스트리밍
쪽은 `stream_mode=["updates", "messages"]`를 같이 구독해서 도구 호출
시점에 블록을, 토큰 생성 시점에 본문을 따로 흘려보낸다(둘이 중복 출력되지
않도록 `messages` 스트림에서 `ToolMessage`는 걸러낸다).

## 디렉토리 구성

```
agent-runtime/
├── Dockerfile
├── requirements.txt       # fastapi, langgraph, langchain-core, langchain-ollama
├── data/
│   ├── app.db             # query_db용 SQLite (최초 실행 시 자동 생성, git에는 안 올라감)
│   └── docs/               # search_docs가 검색할 placeholder 문서들
│       ├── vacation-policy.md
│       └── deployment-checklist.md
└── app/
    ├── config.py           # 환경변수 읽기
    ├── tools.py            # query_db / search_docs / none
    ├── graph.py            # LangGraph StateGraph 정의 (classify → agent ⇄ tools)
    └── main.py             # FastAPI, OpenAI 호환 엔드포인트 + 도구 호출 시각화
```

## 설정(환경변수) (`app/config.py`)

| 변수 | 기본값 | 설명 |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | 호출할 Ollama 주소 |
| `OLLAMA_MODEL` | `qwen3:8b` | 실제로 호출할 Ollama 모델 |
| `OLLAMA_REASONING` | `false` | qwen3류 모델의 "생각하기(thinking)" 모드. 기본 비활성 — 켜두면 단순한 질문에도 응답이 수십 초~수 분 걸릴 수 있음 |
| `AGENT_MODEL_ID` | `{OLLAMA_MODEL}-agent` | Open WebUI 모델 목록에 노출되는 id (예: `qwen3:8b-agent`) — 원본 Ollama 모델과 동시에 선택 가능하도록 접미사를 둠 |
| `AGENT_DB_PATH` | `agent-runtime/data/app.db` | `query_db`가 쓰는 SQLite 경로 |
| `AGENT_DOCS_PATH` | `agent-runtime/data/docs` | `search_docs`가 검색할 문서 폴더 |

## 엔드포인트

- `GET /`, `GET /v1` — 헬스체크 (`{"status": "ok"}`)
- `GET /v1/models` — 모델 목록 (`AGENT_MODEL_ID` 하나만 반환)
- `POST /v1/chat/completions` — OpenAI 호환 채팅 완성. `stream: true`면 SSE로 토큰 단위 응답

## Open WebUI 연결

`docker-compose.yml`은 `OPENAI_API_BASE_URLS`/`OPENAI_API_KEYS` 환경변수로
Open WebUI의 Connections 목록에 이 런타임(`http://127.0.0.1:38081/v1`)을
**새 설치 시 자동으로 시드**해둔다. 즉:

1. `docker compose up -d --build` (또는 `../setup.sh`)
2. Open WebUI(`http://localhost:38080`)에서 최초 1회 관리자 계정 생성(회원가입)
3. 모델 선택 목록에 `qwen3:8b`(Ollama 직결)와 `{OLLAMA_MODEL}-agent`(이 런타임)가 이미 같이 떠 있음

> 이 자동 시드는 Open WebUI의 설정 DB가 **비어있을 때만** 적용된다(기존
> 배포를 덮어쓰지 않음). 이미 떠 있던 인스턴스에 새로 연결을 추가하려면
> Admin Settings → Connections → OpenAI API에서 위 URL을 직접 추가하면 된다.

## 도구 추가하는 법

1. `app/tools.py`에 `@tool` 데코레이터로 함수를 정의 (docstring이 모델에게
   보여주는 설명이 되므로 명확하게 쓸 것)
2. `app/graph.py`의 `TOOLS` 리스트와 `CATEGORY_TOOLS`에 새 카테고리 키로 추가
3. `_classify_node`의 분류 프롬프트에 새 카테고리 설명 한 줄 추가

그래프 구조(`classify → agent ⇄ tools`)나 `main.py`의 엔드포인트/시각화
로직은 건드릴 필요가 없다.

## 로컬 실행 (Docker 없이)

```bash
cd agent-runtime
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
OLLAMA_BASE_URL=http://127.0.0.1:11434 OLLAMA_MODEL=qwen3:8b \
  .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 38081
```

## 알려진 한계

- **단일 에이전트 구조**: Supervisor/Swarm 같은 멀티 에이전트 패턴은 의도적으로
  도입하지 않음 (에이전트 하나도 아직 충분히 다듬지 않은 단계라 과하다고 판단)
- **영구 메모리 없음**: 체크포인터(`MemorySaver`/`SqliteSaver` 등)를 쓰지
  않아서, 매 요청이 Open WebUI가 보내주는 대화 이력에만 의존한다. 대화
  스레드 사이를 넘나드는 장기 기억이나 `interrupt()` 기반 승인 대기 같은
  기능은 체크포인터가 먼저 있어야 가능하다
- **`search_docs`는 단순 키워드 매칭**: 질문 문구와 문서 표현이 다르면
  (예: "연차 정책" vs 문서 속 "연차는...") 결과 품질이 들쭉날쭉할 수 있음
- **데이터가 전부 placeholder**: `products` 테이블과 문서 2개는 동작 확인용
  더미 데이터. 실제 업무 DB/문서로 교체하려면 `AGENT_DB_PATH`/`AGENT_DOCS_PATH`를
  바꾸고 `_ensure_seed_db()`는 제거하면 됨
