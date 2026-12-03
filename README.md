# local-llm-webui

Ollama + Qwen3 + Open WebUI 로컬 LLM 환경.

## 구성

- **Ollama**: 호스트(WSL/Linux)에 네이티브로 설치되어 GPU를 직접 사용
- **Open WebUI**: Docker 컨테이너로 실행, host 네트워크 모드로 로컬 Ollama(`127.0.0.1:11434`)에 연결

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
