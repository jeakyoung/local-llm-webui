import uuid

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_ollama import ChatOllama
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from .config import OLLAMA_BASE_URL, OLLAMA_MODEL, OLLAMA_REASONING
from .tools import none, query_db, search_docs

# Add tools here to extend the agent - nothing else in this file needs to
# change, the agent/tools loop below is already wired for tool-calling.
TOOLS: list = [query_db, search_docs, none]

# 1차 프로세스(분류)가 내놓는 카테고리 = 2차 프로세스(툴 사용)에서 쓸 수 있는
# 도구. 맞는 카테고리를 못 찾았을 때도 특수 분기 없이 "none"이라는 도구를
# 호출하는 동일한 흐름을 그대로 탄다.
CATEGORY_TOOLS = {
    "query_db": [query_db],
    "search_docs": [search_docs],
    "none": [none],
}

_model = ChatOllama(
    base_url=OLLAMA_BASE_URL, model=OLLAMA_MODEL, reasoning=OLLAMA_REASONING
)
_model_by_category = {
    category: (_model.bind_tools(tools) if tools else _model)
    for category, tools in CATEGORY_TOOLS.items()
}


class AgentState(MessagesState):
    category: str


def _classify_node(state: AgentState) -> dict:
    """1차 프로세스: 자연어 질문을 category_tools의 키 중 하나로 분류한다."""
    question = state["messages"][-1].content
    prompt = (
        "다음 사용자 질문을 아래 카테고리 중 하나로만 분류해서 "
        "카테고리 이름 한 단어만 답하고 다른 말은 하지 마.\n"
        "- query_db: DB/테이블/상품/가격 등 정형 데이터 조회가 필요한 질문\n"
        "- search_docs: 사내 문서/정책/가이드에서 찾아야 하는 질문\n"
        "- none: 위 둘 다 아닌 일반 대화\n\n"
        "질문: %s" % question
    )
    raw = _model.invoke([HumanMessage(content=prompt)]).content.strip().lower()
    category = next((c for c in CATEGORY_TOOLS if c in raw), "none")

    # classify_node는 LLM이 자율적으로 고른 tool-call이 아니라 그래프가 항상
    # 1번 먼저 실행하는 고정 단계지만, agent/tools 호출과 똑같은
    # AIMessage(tool_calls=...)+ToolMessage 모양으로 남겨서 기존 "Ran N" 표시
    # 로직(main.py의 _tool_blocks_from_messages/_stream_response)을 그대로 재사용한다.
    call_id = uuid.uuid4().hex
    call = AIMessage(
        content="",
        tool_calls=[
            {
                "name": "classify_question",
                "args": {"question": question},
                "id": call_id,
                "type": "tool_call",
            }
        ],
    )
    result = ToolMessage(content=category, name="classify_question", tool_call_id=call_id)
    return {"messages": [call, result], "category": category}


def _call_model(state: AgentState) -> dict:
    """2차 프로세스: 1차에서 정해진 category에 묶인 도구만 사용할 수 있다."""
    category = state.get("category", "none")
    last = state["messages"][-1]

    if category == "none" and isinstance(last, ToolMessage) and last.name == "classify_question":
        # query_db/search_docs와 똑같이 "툴 사용" 단계를 항상 거치도록, 모델의
        # 자율 선택에 맡기지 않고 none을 직접 호출한다 (classify_question과
        # 같은 방식의 강제 호출).
        question = next(
            (m.content for m in reversed(state["messages"]) if isinstance(m, HumanMessage)),
            "",
        )
        call_id = uuid.uuid4().hex
        call = AIMessage(
            content="",
            tool_calls=[
                {"name": "none", "args": {"question": question}, "id": call_id, "type": "tool_call"}
            ],
        )
        return {"messages": [call]}

    bound_model = _model_by_category.get(category, _model)
    response = bound_model.invoke(state["messages"])
    return {"messages": [response]}


def build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("classify", _classify_node)
    graph.add_node("agent", _call_model)
    graph.add_node("tools", ToolNode(TOOLS))
    graph.add_edge(START, "classify")
    graph.add_edge("classify", "agent")
    graph.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    graph.add_edge("tools", "agent")
    return graph.compile()


agent_graph = build_graph()
