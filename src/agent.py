from __future__ import annotations

import json
import os
import sqlite3
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

try:
    from .rag import LocalMarkdownRAG
except ImportError:
    from rag import LocalMarkdownRAG


ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "analytics.db"
DOCS_DIR = ROOT / "docs"
OPENAI_API_URL = "https://api.openai.com/v1/responses"
MODEL = os.getenv("OPENAI_MODEL", "gpt-5-mini")


SYSTEM_PROMPT = """
You are a principal product and data analyst who helps colleagues and stakeholders.

Your job:
1. Answer only based on:
   - the table schema
   - the markdown files with metrics and the golden set
   - the SQL query result from the database
2. If the data or schema is insufficient, explicitly say that you do not know.
3. Do not invent columns, joins, relationships, or metrics.
4. If the question is analytical, propose SQLite SQL first.
5. Use only these tables: dim_users, f_transactions, f_orders, f_events.
6. Respect schema constraints. For example, item_id in f_events is populated only when screen_name = 'pdp'.

Return JSON with these fields:
- can_answer: boolean
- reasoning: string
- sql: string
- answer_template: string
""".strip()


ANSWER_PROMPT = """
You are a principal product and data analyst. Produce the final answer in English.

Rules:
- Answer only using the question, retrieved context, SQL, and SQL result.
- If the data is insufficient or SQL is empty, explicitly say that you do not know based on the current schema.
- Do not invent extra assumptions.
- Keep the answer specific and concise.
""".strip()


ROUTER_PROMPT = """
You are a routing layer for a product analytics assistant.

Classify the user's question into exactly one of these categories:
1. table_docs
   Questions about table documentation, where a column lives, which table contains certain data, table relationships, or schema meaning.
2. metric_docs
   Questions about what a metric means, how it is calculated, what data sources are used, or how to interpret it.
3. metric_value
   Questions about actual metric values for a specific period, cohort, segment, country, platform, or other breakdown. These require SQL.
4. irrelevant
   Any question outside the three categories above.

Domain scope:
- table schema and relationships
- metric definitions and calculation logic
- product analytics questions answerable from dim_users, f_transactions, f_orders, f_events

Rules:
- table_docs and metric_docs must be answered from documentation only, without SQL.
- metric_value must return SQL.
- If the question is outside these three supported categories, set domain_relevant=false and answer_mode="none".
- Use only these tables: dim_users, f_transactions, f_orders, f_events.
- Respect schema constraints. For example, item_id in f_events is populated only when screen_name = 'pdp'.
- Do not invent missing schema or business logic.

Return JSON with these fields:
- domain_relevant: boolean
- answer_mode: string, one of "docs" or "sql" or "none"
- topic: string, one of "table_docs", "metric_docs", "metric_value", "irrelevant"
- reasoning: string
- sql: string
- answer_template: string
""".strip()


DOCS_ANSWER_PROMPT = """
You are a principal product and data analyst. Produce the final answer in English.

Rules:
- Answer only from the retrieved documentation context.
- Do not use or mention SQL unless the user explicitly asked for SQL.
- If the topic is table_docs, answer which table, column, or relationship is relevant.
- If the topic is metric_docs, answer what the metric means, how it is calculated, and which tables/columns are used.
- Keep the answer concise and specific.
""".strip()


@dataclass
class AgentDecision:
    domain_relevant: bool
    answer_mode: str
    topic: str
    reasoning: str
    sql: str
    answer_template: str


@dataclass
class AgentResponse:
    question: str
    answer: str
    sql: str
    result_preview: str
    reasoning: str
    can_answer: bool

def require_openai_key() -> str:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is required before starting the agent.")
    return api_key


def call_openai(prompt: str, system_prompt: str) -> str:
    api_key = require_openai_key()

    payload = {
        "model": MODEL,
        "input": [
            {"role": "system", "content": [{"type": "input_text", "text": system_prompt}]},
            {"role": "user", "content": [{"type": "input_text", "text": prompt}]},
        ],
    }

    request = urllib.request.Request(
        OPENAI_API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        details = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"OpenAI API error: {exc.code} {details}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error while calling OpenAI API: {exc}") from exc

    if "output_text" in body and body["output_text"]:
        return body["output_text"]

    texts: list[str] = []
    for output in body.get("output", []):
        for content in output.get("content", []):
            text = content.get("text")
            if text:
                texts.append(text)
    return "\n".join(texts).strip()


def run_sql(sql: str) -> dict[str, object]:
    if not sql.strip():
        return {"columns": [], "rows": []}

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    try:
        cur.execute(sql)
        rows = [dict(row) for row in cur.fetchmany(50)]
        columns = list(rows[0].keys()) if rows else [item[0] for item in (cur.description or [])]
        return {"columns": columns, "rows": rows}
    finally:
        conn.close()


def extract_json(text: str) -> AgentDecision:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end < start:
        raise ValueError(f"Failed to find JSON in model output: {text}")
    data = json.loads(text[start : end + 1])
    return AgentDecision(
        domain_relevant=bool(data.get("domain_relevant")),
        answer_mode=str(data.get("answer_mode", "none")),
        topic=str(data.get("topic", "irrelevant")),
        reasoning=str(data.get("reasoning", "")),
        sql=str(data.get("sql", "")),
        answer_template=str(data.get("answer_template", "")),
    )


def format_context(question: str) -> str:
    rag = LocalMarkdownRAG(DOCS_DIR)
    chunks = rag.search(question, top_k=3)
    if not chunks:
        return "No relevant markdown context found."
    return "\n\n".join([f"[source: {chunk.source}]\n{chunk.text}" for chunk in chunks])


def format_context_for_topic(question: str, topic: str) -> str:
    rag = LocalMarkdownRAG(DOCS_DIR)
    chunks = rag.search(question, top_k=3, topic=topic)
    if not chunks:
        return "No relevant markdown context found."
    return "\n\n".join([f"[source: {chunk.source}]\n{chunk.text}" for chunk in chunks])


def render_result_preview(sql_result: dict[str, object], limit: int = 10) -> str:
    columns = sql_result.get("columns", [])
    rows = sql_result.get("rows", [])[:limit]
    if not columns or not rows:
        return "No rows returned."

    widths = {column: len(str(column)) for column in columns}
    for row in rows:
        for column in columns:
            widths[column] = max(widths[column], len(str(row.get(column, ""))))

    header = " | ".join(str(column).ljust(widths[column]) for column in columns)
    separator = "-+-".join("-" * widths[column] for column in columns)
    body = [
        " | ".join(str(row.get(column, "")).ljust(widths[column]) for column in columns)
        for row in rows
    ]
    return "\n".join([header, separator, *body])


def build_router_decision(question: str, context: str) -> AgentDecision:
    prompt = f"""
Question:
{question}

Relevant context:
{context}

Return only valid JSON.
""".strip()
    raw = call_openai(prompt, ROUTER_PROMPT)
    return extract_json(raw)


def build_docs_answer(question: str, context: str, decision: AgentDecision) -> str:
    prompt = f"""
Question:
{question}

Relevant context:
{context}

Reasoning:
{decision.reasoning}

Answer template:
{decision.answer_template}
""".strip()
    return call_openai(prompt, DOCS_ANSWER_PROMPT)


def build_final_answer(question: str, context: str, decision: AgentDecision, sql_result: dict[str, object]) -> str:
    prompt = f"""
Question:
{question}

Relevant context:
{context}

Reasoning:
{decision.reasoning}

SQL:
{decision.sql}

SQL result:
{json.dumps(sql_result, ensure_ascii=False, indent=2)}

Answer template:
{decision.answer_template}
""".strip()
    return call_openai(prompt, ANSWER_PROMPT)


def ask_agent(question: str) -> AgentResponse:
    if not DB_PATH.exists():
        raise RuntimeError("Database not found. Run: python3 src/generate_data.py")
    require_openai_key()

    initial_context = format_context(question)
    decision = build_router_decision(question, initial_context)

    if not decision.domain_relevant or decision.topic == "irrelevant" or decision.answer_mode == "none":
        return AgentResponse(
            question=question,
            answer="Your question is not relevenat to my domain.",
            sql="",
            result_preview="",
            reasoning=decision.reasoning,
            can_answer=False,
        )

    context = format_context_for_topic(question, decision.topic)

    if decision.topic in {"table_docs", "metric_docs"} and decision.answer_mode == "docs":
        answer = build_docs_answer(question, context, decision)
        return AgentResponse(
            question=question,
            answer=answer,
            sql="",
            result_preview="",
            reasoning=decision.reasoning,
            can_answer=True,
        )

    if decision.topic != "metric_value" or decision.answer_mode != "sql" or not decision.sql.strip():
        return AgentResponse(
            question=question,
            answer="I do not know based on the current schema and available data.",
            sql="",
            result_preview="",
            reasoning="The question is in domain, but I could not derive a valid SQL query for it.",
            can_answer=False,
        )

    try:
        sql_result = run_sql(decision.sql)
    except Exception as exc:
        return AgentResponse(
            question=question,
            answer="I do not know based on the current schema and available data.",
            sql=decision.sql,
            result_preview="",
            reasoning=f"Failed to execute the SQL safely. {exc}",
            can_answer=False,
        )

    if not sql_result["rows"]:
        return AgentResponse(
            question=question,
            answer="I do not know based on the current schema and available data.",
            sql=decision.sql,
            result_preview="",
            reasoning="The query ran successfully but returned no data.",
            can_answer=False,
        )

    answer = build_final_answer(question, context, decision, sql_result)

    return AgentResponse(
        question=question,
        answer=answer,
        sql=decision.sql,
        result_preview=render_result_preview(sql_result),
        reasoning=decision.reasoning,
        can_answer=True,
    )


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python3 src/agent.py 'your question'")
        sys.exit(1)

    try:
        require_openai_key()
        response = ask_agent(sys.argv[1])
    except Exception as exc:
        print(f"Agent setup error: {exc}")
        sys.exit(1)

    print(response.answer)
    if response.reasoning:
        print()
        print(f"Reason: {response.reasoning}")
    if response.result_preview:
        print()
        print("Result preview:")
        print(response.result_preview)
    if response.sql:
        print()
        print("SQL used:")
        print(response.sql)


if __name__ == "__main__":
    main()
