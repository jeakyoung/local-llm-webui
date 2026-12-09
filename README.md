# local-llm-webui

Ollama + Qwen3 + Open WebUI 로컬 LLM 환경.

## 구성

- **Ollama**: 호스트(WSL/Linux)에 네이티브로 설치되어 GPU를 직접 사용
- **Open WebUI**: Docker 컨테이너로 실행, host 네트워크 모드로 로컬 Ollama(`127.0.0.1:11434`)에 연결
- **agent-runtime**: LangGraph 기반 에이전트 런타임. Ollama를 감싸서 OpenAI 호환 API(`http://127.0.0.1:38081/v1`)로 노출한다. Open WebUI에 별도 Connection으로 등록하면 기존 Ollama 모델과 나란히 선택할 수 있다. 자세한 내용은 [agent-runtime/README.md](agent-runtime/README.md) 참고.

## 요구사항

- Linux 또는 WSL2 (Ubuntu 계열)
- Docker + Docker Compose
- NVIDIA GPU (선택, 없으면 CPU로 동작하나 느림)

## 설치 및 실행

```bash
git clone https://github.com/jeakyoung/local-llm-webui.git
cd local-llm-webui
./setup.sh
```

기본 모델은 `qwen3:8b`입니다. 다른 모델을 쓰려면:

```bash
./setup.sh qwen3:14b
```

## 접속

```
http://localhost:38080
```

최초 접속 시 관리자 계정을 생성합니다 (로컬 전용, 외부로 전송되지 않음).

## 수동 명령어

```bash
ollama list              # 받은 모델 목록
ollama ps                # 현재 GPU에 로드된 모델
ollama run qwen3:8b      # 터미널에서 직접 대화
docker compose down      # Open WebUI 중지
docker compose up -d     # Open WebUI 재시작
```

## 포트 변경

`docker-compose.yml`의 `PORT` 환경변수를 바꾸면 됩니다.

## 컨텍스트 길이 (num_ctx)

Ollama 기본 컨텍스트 길이는 4096입니다. `tools`/`thinking` 기능이 있는 모델(예: gemma4)은 Open WebUI가 자동으로 수천 토큰의 시스템/도구 프롬프트를 덧붙이기 때문에, 긴 코드/문서를 붙여넣으면 "prompt is longer than context length" 에러가 쉽게 발생합니다.

`setup.sh`는 기본값으로 `OLLAMA_CONTEXT_LENGTH=16384`를 systemd 서비스에 설정합니다. 더 늘리고 싶으면:

```bash
OLLAMA_CONTEXT_LENGTH=32768 ./setup.sh
```

VRAM이 넉넉하지 않다면(8GB 이하) 너무 크게 잡으면 모델 로딩이 느려지거나 일부가 CPU로 오프로드될 수 있습니다.
