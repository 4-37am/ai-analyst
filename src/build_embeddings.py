from __future__ import annotations

import json
from pathlib import Path

try:
    from .embeddings import embed_texts, get_embedding_model, has_openai_key
    from .rag import LocalMarkdownRAG
except ImportError:
    from embeddings import embed_texts, get_embedding_model, has_openai_key
    from rag import LocalMarkdownRAG


ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT / "docs"
EMBEDDINGS_PATH = ROOT / "data" / "doc_embeddings.json"
BATCH_SIZE = 16


def batched(items: list[str], batch_size: int) -> list[list[str]]:
    return [items[index : index + batch_size] for index in range(0, len(items), batch_size)]


def main() -> None:
    if not has_openai_key():
        raise SystemExit("OPENAI_API_KEY is not set")

    rag = LocalMarkdownRAG(DOCS_DIR, embeddings_path=EMBEDDINGS_PATH)
    texts = [chunk.text for chunk in rag.chunks]
    chunk_ids = [chunk.chunk_id for chunk in rag.chunks]

    vectors: list[list[float]] = []
    for batch in batched(texts, BATCH_SIZE):
        vectors.extend(embed_texts(batch))

    payload = {
        "model": get_embedding_model(),
        "chunks_hash": rag._current_chunks_hash(),
        "chunks": [
            {"chunk_id": chunk.chunk_id, "source": chunk.source, "text": chunk.text}
            for chunk in rag.chunks
        ],
        "embeddings": {chunk_id: vector for chunk_id, vector in zip(chunk_ids, vectors)},
    }

    EMBEDDINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    EMBEDDINGS_PATH.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    print(f"Saved embeddings for {len(chunk_ids)} chunks to {EMBEDDINGS_PATH}")


if __name__ == "__main__":
    main()
