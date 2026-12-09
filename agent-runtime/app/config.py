import os

OLLAMA_BASE_URL = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3:8b")

# qwen3 defaults to an extended "thinking" mode that can take minutes even for
# trivial prompts. Off by default here since this runtime has no tools yet to
# justify the extra reasoning time; set OLLAMA_REASONING=true to re-enable it.
OLLAMA_REASONING = os.environ.get("OLLAMA_REASONING", "false").lower() == "true"

# Model id exposed to Open WebUI / the OpenAI-compatible API. Kept distinct
# from OLLAMA_MODEL so the raw Ollama model and this agent show up as two
# separate, simultaneously selectable entries in the WebUI model picker.
AGENT_MODEL_ID = os.environ.get("AGENT_MODEL_ID", f"{OLLAMA_MODEL}-agent")
