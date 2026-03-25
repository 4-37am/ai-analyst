from __future__ import annotations

import json
import os
import urllib.error
import urllib.request


EMBEDDINGS_API_URL = "https://api.openai.com/v1/embeddings"
EMBEDDING_MODEL = os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")


def has_openai_key() -> bool:
    return bool(os.getenv("OPENAI_API_KEY"))


def get_embedding_model() -> str:
    return os.getenv("OPENAI_EMBEDDING_MODEL", EMBEDDING_MODEL)


def embed_texts(texts: list[str], model: str | None = None) -> list[list[float]]:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")

    if not texts:
        return []

    payload: dict[str, object] = {
        "model": model or get_embedding_model(),
        "input": texts,
    }

    dimensions = os.getenv("OPENAI_EMBEDDING_DIMENSIONS")
    if dimensions:
        payload["dimensions"] = int(dimensions)

    request = urllib.request.Request(
        EMBEDDINGS_API_URL,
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
        raise RuntimeError(f"OpenAI Embeddings API error: {exc.code} {details}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error while calling OpenAI Embeddings API: {exc}") from exc

    data = body.get("data", [])
    return [item["embedding"] for item in sorted(data, key=lambda item: item["index"])]
