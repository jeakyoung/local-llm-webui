import json
import time
import uuid
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from .config import AGENT_MODEL_ID
from .graph import agent_graph

app = FastAPI()

_ROLE_TO_MESSAGE = {
    "system": SystemMessage,
    "user": HumanMessage,
    "assistant": AIMessage,
}


def _to_lc_messages(openai_messages: list[dict]) -> list:
    return [
        _ROLE_TO_MESSAGE.get(m["role"], HumanMessage)(content=m.get("content") or "")
        for m in openai_messages
    ]


def _format_tool_block(name: str, args: dict, result: str) -> str:
    """Collapsed <summary>/<details> block so Open WebUI shows a
    "Ran {tool}" style indicator instead of the tool call being invisible."""
    args_str = ", ".join("%s=%r" % (k, v) for k, v in (args or {}).items())
    return (
        "\n<details>\n"
        "<summary>🔧 %s(%s)</summary>\n\n"
        "```\n%s\n```\n"
        "</details>\n\n" % (name, args_str, result)
    )


def _tool_blocks_from_messages(messages: list) -> str:
    pending = {}
    blocks = []
    for m in messages:
        tool_calls = getattr(m, "tool_calls", None)
        if tool_calls:
            for tc in tool_calls:
                pending[tc["id"]] = {"name": tc["name"], "args": tc["args"]}
        tool_call_id = getattr(m, "tool_call_id", None)
        if tool_call_id and tool_call_id in pending:
            call = pending.pop(tool_call_id)
            blocks.append(_format_tool_block(call["name"], call["args"], m.content))
    return "".join(blocks)


@app.get("/")
@app.get("/v1")
def health():
    return {"status": "ok"}


@app.get("/v1/models")
def list_models():
    return {
        "object": "list",
        "data": [
            {
                "id": AGENT_MODEL_ID,
                "object": "model",
                "created": 0,
                "owned_by": "local-llm-webui",
            }
        ],
    }


@app.post("/v1/chat/completions")
async def chat_completions(request: dict):
    messages = _to_lc_messages(request.get("messages", []))

    if request.get("stream", False):
        return StreamingResponse(
            _stream_response(messages), media_type="text/event-stream"
        )

    result = await agent_graph.ainvoke(
        {"messages": messages}, config={"recursion_limit": 10}
    )
    content = _tool_blocks_from_messages(result["messages"]) + result["messages"][-1].content

    return {
        "id": f"chatcmpl-{uuid.uuid4().hex}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": AGENT_MODEL_ID,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": "stop",
            }
        ],
    }


def _sse_chunk(completion_id: str, created: int, content: str) -> str:
    chunk = {
        "id": completion_id,
        "object": "chat.completion.chunk",
        "created": created,
        "model": AGENT_MODEL_ID,
        "choices": [
            {"index": 0, "delta": {"content": content}, "finish_reason": None}
        ],
    }
    return f"data: {json.dumps(chunk)}\n\n"


async def _stream_response(messages: list) -> AsyncGenerator[str, None]:
    completion_id = f"chatcmpl-{uuid.uuid4().hex}"
    created = int(time.time())
    pending = {}

    async for mode, data in agent_graph.astream(
        {"messages": messages},
        stream_mode=["updates", "messages"],
        config={"recursion_limit": 10},
    ):
        if mode == "updates":
            for node_output in data.values():
                for m in node_output.get("messages", []):
                    tool_calls = getattr(m, "tool_calls", None)
                    if tool_calls:
                        for tc in tool_calls:
                            pending[tc["id"]] = {"name": tc["name"], "args": tc["args"]}
                    tool_call_id = getattr(m, "tool_call_id", None)
                    if tool_call_id and tool_call_id in pending:
                        call = pending.pop(tool_call_id)
                        block = _format_tool_block(call["name"], call["args"], m.content)
                        yield _sse_chunk(completion_id, created, block)
            continue

        token, _metadata = data
        if isinstance(token, ToolMessage):
            continue  # already surfaced via the "updates" branch above
        content = getattr(token, "content", "")
        if not content:
            continue
        yield _sse_chunk(completion_id, created, content)

    final_chunk = {
        "id": completion_id,
        "object": "chat.completion.chunk",
        "created": created,
        "model": AGENT_MODEL_ID,
        "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}],
    }
    yield f"data: {json.dumps(final_chunk)}\n\n"
    yield "data: [DONE]\n\n"
