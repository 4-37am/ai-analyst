from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

try:
    from .embeddings import embed_texts, get_embedding_model, has_openai_key
except ImportError:
    from embeddings import embed_texts, get_embedding_model, has_openai_key


WORD_RE = re.compile(r"[A-Za-zА-Яа-я0-9_]+")
TOPIC_WEIGHTS: dict[str, tuple[float, float]] = {
    "table_docs": (0.4, 0.6),
    "metric_docs": (0.5, 0.5),
    "metric_value": (0.3, 0.7),
}


@dataclass
class Chunk:
    chunk_id: str
    source: str
    text: str


def tokenize(text: str) -> list[str]:
    return [token.lower() for token in WORD_RE.findall(text)]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


def min_max_normalize(scores: dict[str, float]) -> dict[str, float]:
    if not scores:
        return {}
    values = list(scores.values())
    low = min(values)
    high = max(values)
    if math.isclose(low, high):
        return {key: 1.0 for key in scores}
    return {key: (value - low) / (high - low) for key, value in scores.items()}


class LocalMarkdownRAG:
    def __init__(self, docs_dir: Path, embeddings_path: Path | None = None):
        self.docs_dir = docs_dir
        self.embeddings_path = embeddings_path or docs_dir.parent / "data" / "doc_embeddings.json"
        self.chunks = self._load_chunks()
        self.doc_freq = self._build_doc_freq()
        self.embedding_index = self._load_embedding_index()

    def _load_chunks(self) -> list[Chunk]:
        chunks: list[Chunk] = []
        for path in sorted(self.docs_dir.glob("*.md")):
            text = path.read_text(encoding="utf-8")
            parts = [part.strip() for part in text.split("\n## ") if part.strip()]
            for idx, part in enumerate(parts, start=1):
                chunk_text = part if idx == 1 else "## " + part
                chunks.append(
                    Chunk(
                        chunk_id=f"{path.name}::chunk_{idx}",
                        source=path.name,
                        text=chunk_text,
                    )
                )
        return chunks

    def _build_doc_freq(self) -> Counter[str]:
        doc_freq: Counter[str] = Counter()
        for chunk in self.chunks:
            for token in set(tokenize(chunk.text)):
                doc_freq[token] += 1
        return doc_freq

    def _current_chunks_hash(self) -> str:
        payload = "||".join(f"{chunk.chunk_id}::{chunk.text}" for chunk in self.chunks)
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def _load_embedding_index(self) -> dict[str, object] | None:
        if not self.embeddings_path.exists():
            return None
        try:
            payload = json.loads(self.embeddings_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None

        if payload.get("chunks_hash") != self._current_chunks_hash():
            return None

        embeddings = payload.get("embeddings", {})
        if not isinstance(embeddings, dict):
            return None

        return payload

    def has_semantic_index(self) -> bool:
        return self.embedding_index is not None

    def lexical_search(self, query: str) -> list[tuple[float, Chunk]]:
        query_tokens = tokenize(query)
        if not query_tokens:
            return []

        total_docs = max(len(self.chunks), 1)
        query_counter = Counter(query_tokens)
        scored: list[tuple[float, Chunk]] = []
        for chunk in self.chunks:
            chunk_counter = Counter(tokenize(chunk.text))
            score = 0.0
            for token, qtf in query_counter.items():
                ctf = chunk_counter.get(token, 0)
                if ctf == 0:
                    continue
                idf = math.log((1 + total_docs) / (1 + self.doc_freq[token])) + 1
                score += qtf * ctf * idf
            if score > 0:
                scored.append((score, chunk))
        return scored

    def semantic_scores(self, query: str) -> dict[str, float]:
        if not self.embedding_index or not has_openai_key():
            return {}

        embeddings = self.embedding_index.get("embeddings", {})
        if not embeddings:
            return {}

        query_vector = embed_texts([query], model=self.embedding_index.get("model") or get_embedding_model())[0]
        scores: dict[str, float] = {}
        for chunk in self.chunks:
            vector = embeddings.get(chunk.chunk_id)
            if vector:
                scores[chunk.chunk_id] = cosine_similarity(query_vector, vector)
        return scores

    def search(self, query: str, top_k: int = 4, topic: str | None = None) -> list[Chunk]:
        lexical_pairs = self.lexical_search(query)
        lexical_scores = {chunk.chunk_id: score for score, chunk in lexical_pairs}
        lexical_norm = min_max_normalize(lexical_scores)

        semantic_norm: dict[str, float] = {}
        try:
            semantic_norm = min_max_normalize(self.semantic_scores(query))
        except Exception:
            semantic_norm = {}

        lexical_weight, semantic_weight = TOPIC_WEIGHTS.get(topic or "", (0.25, 0.75))

        scored_chunks: list[tuple[float, Chunk]] = []
        for chunk in self.chunks:
            semantic_score = semantic_norm.get(chunk.chunk_id, 0.0)
            lexical_score = lexical_norm.get(chunk.chunk_id, 0.0)
            if semantic_norm:
                score = semantic_score * semantic_weight + lexical_score * lexical_weight
            else:
                score = lexical_score
            if score > 0:
                scored_chunks.append((score, chunk))

        scored_chunks.sort(key=lambda item: item[0], reverse=True)
        return [chunk for score, chunk in scored_chunks[:top_k] if score > 0]
