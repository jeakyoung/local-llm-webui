import os
import re
import sqlite3

from langchain_core.tools import tool

DB_PATH = os.environ.get("AGENT_DB_PATH", os.path.join(os.path.dirname(__file__), "..", "data", "app.db"))
DOCS_PATH = os.environ.get("AGENT_DOCS_PATH", os.path.join(os.path.dirname(__file__), "..", "data", "docs"))

# Each tool owns its own risk check instead of a graph-wide approval gate.
# query_db's risk level is "read-only, enforced in-tool" today; a future
# tool that writes/deletes is where a real approval step (interrupt()) goes.


def _ensure_seed_db():
    if os.path.exists(DB_PATH):
        return
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, price INTEGER)")
    conn.executemany(
        "INSERT INTO products (name, price) VALUES (?, ?)",
        [("placeholder-widget", 1000), ("placeholder-gadget", 2500), ("placeholder-gizmo", 500)],
    )
    conn.commit()
    conn.close()


@tool
def query_db(sql: str) -> str:
    """로컬 placeholder SQLite DB에 읽기 전용 SQL(SELECT)을 실행한다.
    지금은 데모용 products(id, name, price) 테이블만 있다.
    SELECT가 아닌 문장은 거부된다."""
    if not re.match(r"^\s*select\b", sql, re.IGNORECASE):
        return "오류: SELECT 문만 허용됩니다. (query_db는 읽기 전용 도구입니다)"

    _ensure_seed_db()
    try:
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(sql).fetchall()
        conn.close()
    except sqlite3.Error as exc:
        return "오류: %s" % exc

    if not rows:
        return "결과 없음"
    header = ", ".join(rows[0].keys())
    body = "\n".join(", ".join(str(v) for v in row) for row in rows[:20])
    return header + "\n" + body


@tool
def none(question: str) -> str:
    """query_db/search_docs 어느 카테고리에도 해당하지 않는 일반 대화일 때 쓰는
    자리표시 도구. 실제 조회를 하지 않고, 모델이 도구 없이 직접 답하라는
    신호만 돌려준다."""
    return "해당 카테고리 없음: 도구 호출 없이 직접 답변할 것"


@tool
def search_docs(query: str) -> str:
    """로컬 문서 폴더(data/docs/)에서 query 키워드를 포함한 파일을 찾아
    일치하는 줄 주변 내용을 반환한다. 단순 키워드 검색이며 임베딩 기반
    검색은 아니다."""
    if not os.path.isdir(DOCS_PATH):
        return "검색할 문서가 없습니다 (%s 폴더 없음)" % DOCS_PATH

    matches = []
    for fn in sorted(os.listdir(DOCS_PATH)):
        full = os.path.join(DOCS_PATH, fn)
        if not os.path.isfile(full):
            continue
        with open(full, encoding="utf-8") as f:
            lines = f.readlines()
        hits = [
            "".join(lines[max(0, i - 1):min(len(lines), i + 2)]).strip()
            for i, line in enumerate(lines)
            if query.lower() in line.lower()
        ]
        if hits:
            matches.append("[%s]\n%s" % (fn, "\n...\n".join(hits)))
        if len(matches) >= 5:
            break

    if not matches:
        return "'%s'에 대한 검색 결과 없음" % query
    return "\n\n".join(matches)
