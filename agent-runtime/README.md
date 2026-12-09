# agent-runtime

LangGraph로 만든 최소 ReAct 에이전트. 내부적으로 Ollama(`OLLAMA_BASE_URL`에서 `OLLAMA_MODEL`)를 호출하고, OpenAI 호환 API로 다시 노출한다.

```
Open WebUI --(OpenAI API connection)--> agent-runtime --(ChatOllama)--> Ollama
```

## 엔드포인트

- `GET /v1/models` - 모델 목록 (`OLLAMA_MODEL` + `-agent` 접미사, 예: `qwen3:8b-agent`)
- `POST /v1/chat/completions` - OpenAI 호환 채팅 완성 (스트리밍 포함)

## 그래프 구조

`app/graph.py`의 `TOOLS` 리스트는 비어 있다. 지금은 도구 호출 없이 모델이 바로 응답하지만, `agent -> tools -> agent` 루프는 이미 연결되어 있으므로 도구를 추가하려면 `TOOLS` 리스트에 `@tool`로 정의한 함수만 추가하면 된다. 나머지 그래프/엔드포인트 코드는 변경할 필요가 없다.

## Open WebUI에 연결하기

`docker compose up -d`로 올라간 뒤 Open WebUI 관리자 설정에서:

1. Admin Settings > Connections > OpenAI API > "+"
2. URL: `http://127.0.0.1:38081/v1`
3. API Key: 임의의 문자열(검증하지 않음, 비워두면 거부될 수 있어 `local`처럼 아무 값이나 입력)

저장하면 모델 선택 목록에 기존 `qwen3:8b`(Ollama 직결)와 `qwen3:8b-agent`(이 런타임)가 함께 보인다.

## 로컬 실행(Docker 없이)

```bash
cd agent-runtime
pip install -r requirements.txt
OLLAMA_BASE_URL=http://127.0.0.1:11434 OLLAMA_MODEL=qwen3:8b uvicorn app.main:app --port 38081
```
