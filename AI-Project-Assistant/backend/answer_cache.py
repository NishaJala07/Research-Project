"""Semantic answer cache for repository-grounded Q&A."""

import hashlib
import json
import math
from threading import RLock

from cachetools import TTLCache


# Keep successful answers for 30 minutes.
# This cache is in-memory and is cleared when the backend restarts.
semantic_answer_cache = TTLCache(maxsize=500, ttl=1800)
semantic_answer_cache_lock = RLock()

# A high threshold helps avoid reusing answers for questions with different intent.
SIMILARITY_THRESHOLD = 0.92


def _context_hash(context: str) -> str:
    return hashlib.sha256(context.encode("utf-8")).hexdigest()


def _cosine_similarity(first, second) -> float:
    if not first or not second or len(first) != len(second):
        return 0.0

    dot_product = sum(a * b for a, b in zip(first, second))
    first_norm = math.sqrt(sum(a * a for a in first))
    second_norm = math.sqrt(sum(b * b for b in second))

    if first_norm == 0 or second_norm == 0:
        return 0.0

    return dot_product / (first_norm * second_norm)


def find_cached_answer(
    repository: str,
    context: str,
    query_embedding: list,
    model_name: str,
):
    """Find an answer for a similar question with exactly the same evidence."""
    expected_context_hash = _context_hash(context)
    normalized_repository = repository.strip().lower()

    with semantic_answer_cache_lock:
        for entry in semantic_answer_cache.values():
            if entry["repository"] != normalized_repository:
                continue

            if entry["context_hash"] != expected_context_hash:
                continue

            if entry["model_name"] != model_name:
                continue

            similarity = _cosine_similarity(
                query_embedding,
                entry["query_embedding"],
            )

            if similarity >= SIMILARITY_THRESHOLD:
                return {
                    "answer": entry["answer"],
                    "similarity": similarity,
                }

    return None


def store_cached_answer(
    repository: str,
    context: str,
    query_embedding: list,
    model_name: str,
    answer: str,
):
    """Store a generated answer and the embedding of its original question."""
    if not answer or len(answer.split()) < 5:
        return

    if answer.startswith(
        (
            "The model did not produce a clean, complete answer.",
            "I could not find relevant indexed project files",
        )
    ):
        return

    normalized_repository = repository.strip().lower()
    context_fingerprint = _context_hash(context)
    embedding_fingerprint = hashlib.sha256(
        json.dumps(query_embedding, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    cache_key = hashlib.sha256(
        (
            normalized_repository
            + ":"
            + context_fingerprint
            + ":"
            + model_name
            + ":"
            + embedding_fingerprint
        ).encode("utf-8")
    ).hexdigest()

    entry = {
        "repository": normalized_repository,
        "context_hash": context_fingerprint,
        "model_name": model_name,
        "query_embedding": list(query_embedding),
        "answer": answer,
    }

    with semantic_answer_cache_lock:
        semantic_answer_cache[cache_key] = entry
