from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request

try:
    from .agent import ask_agent, require_openai_key
except ImportError:
    from agent import ask_agent, require_openai_key


TELEGRAM_API_BASE = "https://api.telegram.org"
POLL_TIMEOUT_SECONDS = 30
RETRY_DELAY_SECONDS = 3
MAX_MESSAGE_LENGTH = 3500


def require_telegram_token() -> str:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is required before starting the Telegram bot.")
    return token


def telegram_request(token: str, method: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    url = f"{TELEGRAM_API_BASE}/bot{token}/{method}"
    data = None
    headers = {}

    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"

    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")

    try:
        with urllib.request.urlopen(request, timeout=POLL_TIMEOUT_SECONDS + 10) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        details = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Telegram API error: {exc.code} {details}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error while calling Telegram API: {exc}") from exc

    if not body.get("ok"):
        raise RuntimeError(f"Telegram API returned an error: {body}")

    return body


def format_response_message(question: str, answer: str, reasoning: str, sql: str, result_preview: str) -> str:
    parts = [f"Question:\n{question}", f"Answer:\n{answer}"]

    if reasoning:
        parts.append(f"Reason:\n{reasoning}")
    if result_preview:
        parts.append(f"Result preview:\n{result_preview}")
    if sql:
        parts.append(f"SQL used:\n{sql}")

    return "\n\n".join(parts)


def split_message(text: str, max_length: int = MAX_MESSAGE_LENGTH) -> list[str]:
    if len(text) <= max_length:
        return [text]

    chunks: list[str] = []
    remaining = text
    while len(remaining) > max_length:
        split_at = remaining.rfind("\n\n", 0, max_length)
        if split_at == -1:
            split_at = remaining.rfind("\n", 0, max_length)
        if split_at == -1:
            split_at = max_length
        chunks.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()
    if remaining:
        chunks.append(remaining)
    return chunks


def send_text_message(token: str, chat_id: int, text: str) -> None:
    for chunk in split_message(text):
        telegram_request(
            token,
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": chunk,
            },
        )


def build_help_message() -> str:
    return (
        "I am an AI analyst and can help find answers about our database, our metrics, and the performance of those metrics.\n\n"
        "Supported question types:\n"
        "- table documentation\n"
        "- metric documentation\n"
        "- metric values from the database\n\n"
        "Examples:\n"
        "- Which table contains payment method data?\n"
        "- How is DAU calculated?\n"
        "- What was GMV by payment method over the last 30 days?"
    )


def handle_message(token: str, chat_id: int, text: str) -> None:
    normalized = text.strip()
    if not normalized:
        send_text_message(token, chat_id, "Please send a non-empty question.")
        return

    if normalized in {"/start", "/help"}:
        send_text_message(token, chat_id, build_help_message())
        return

    response = ask_agent(normalized)
    message = format_response_message(
        question=response.question,
        answer=response.answer,
        reasoning=response.reasoning,
        sql=response.sql,
        result_preview=response.result_preview,
    )
    send_text_message(token, chat_id, message)


def poll_updates(token: str) -> None:
    offset = 0
    while True:
        try:
            query = urllib.parse.urlencode(
                {
                    "timeout": POLL_TIMEOUT_SECONDS,
                    "offset": offset,
                }
            )
            result = telegram_request(token, f"getUpdates?{query}")
            updates = result.get("result", [])

            for update in updates:
                offset = max(offset, int(update["update_id"]) + 1)
                message = update.get("message") or {}
                chat = message.get("chat") or {}
                text = message.get("text")
                chat_id = chat.get("id")

                if text is None or chat_id is None:
                    continue

                handle_message(token, int(chat_id), str(text))
        except Exception as exc:
            print(f"Telegram bot error: {exc}")
            time.sleep(RETRY_DELAY_SECONDS)


def main() -> None:
    require_openai_key()
    token = require_telegram_token()
    print("Telegram bot polling started.")
    poll_updates(token)


if __name__ == "__main__":
    main()
