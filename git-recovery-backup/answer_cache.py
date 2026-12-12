"""Semantic answer cache with SQLite persistence."""

import hashlib
import json
import math
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from threading import RLock

from cachetools import TTLCache


# Keep successful answers for 30 minutes, with a maximum of 500 entries.
CACHE_TTL_SECONDS = 1800
MAX_CACHE_ENTRIES = 500

# Store the SQLite database outside source control.
CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache"
DATABASE_PATH = CACHE_DIR / "semantic_answers.sqlite3"

semantic_answer_cache = TTLCache(
    maxsize=MAX_CACHE_ENTRIES,
    ttl=CACHE_TTL_SECONDS,
)
semantic_answer_cache_lock = RLock()

# A high threshold helps avoid reusing answers for questions with different intent.
SIMILARITY_THRESHOLD = 0.92


def _get_connection():
    """Open the SQLite database and ensure its table exists."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        str(DATABASE_PATH),
        timeout=30,
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS semantic_answers (
            cache_key TEXT PRIMARY KEY,
            repository TEXT NOT NULL,
            context_hash TEXT NOT NULL,
            model_name TEXT NOT NULL,
            query_embedding TEXT NOT NULL,
            answer TEXT NOT NULL,
            created_at REAL NOT NULL
        )
        """
    )

    connection.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_semantic_answers_lookup
        ON semantic_answers (repository, context_hash, model_name)
        """
    )

    return connection


@contextmanager
def _database_connection():
    """Commit successful database operations and always close the connection."""
    connection = _get_connection()

    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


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


def _find_similar_entry(entries, query_embedding):
    """Return the closest entry that passes the similarity threshold."""
    best_match = None
    best_similarity = 0.0

    for entry in entries:
        similarity = _cosine_similarity(
            query_embedding,
            entry["query_embedding"],
        )

        if similarity >= SIMILARITY_THRESHOLD and similarity > best_similarity:
            best_similarity = similarity
            best_match = entry

    if best_match is None:
        return None

    return {
        "answer": best_match["answer"],
        "similarity": best_similarity,
    }


def find_cached_answer(
    repository: str,
    context: str,
    query_embedding: list,
    model_name: str,
):
    """Find a similar question with exactly the same repository evidence."""
    expected_context_hash = _context_hash(context)
    normalized_repository = repository.strip().lower()
    now = time.time()
    matching_entries = []

    with semantic_answer_cache_lock:
        # First check the in-memory cache.
        for entry in semantic_answer_cache.values():
            # A restored SQLite entry must keep its original expiry time.
            if now - entry.get("created_at", now) >= CACHE_TTL_SECONDS:
                continue

            if entry["repository"] != normalized_repository:
                continue

            if entry["context_hash"] != expected_context_hash:
                continue

            if entry["model_name"] != model_name:
                continue

            matching_entries.append(entry)

        memory_match = _find_similar_entry(
            matching_entries,
            query_embedding,
        )

        if memory_match:
            return memory_match

        # If memory has no match, look for saved entries in SQLite.
        try:
            with _database_connection() as connection:
                rows = connection.execute(
                    """
                    SELECT cache_key, query_embedding, answer, created_at
                    FROM semantic_answers
                    WHERE repository = ?
                      AND context_hash = ?
                      AND model_name = ?
                      AND created_at >= ?
                    ORDER BY created_at DESC
                    LIMIT ?
                    """,
                    (
                        normalized_repository,
                        expected_context_hash,
                        model_name,
                        now - CACHE_TTL_SECONDS,
                        MAX_CACHE_ENTRIES,
                    ),
                ).fetchall()

            database_entries = []

            for cache_key, embedding_json, answer, created_at in rows:
                entry = {
                    "repository": normalized_repository,
                    "context_hash": expected_context_hash,
                    "model_name": model_name,
                    "query_embedding": json.loads(embedding_json),
                    "answer": answer,
                    "created_at": created_at,
                }

                database_entries.append(entry)
                semantic_answer_cache[cache_key] = entry

            return _find_similar_entry(
                database_entries,
                query_embedding,
            )

        except (sqlite3.Error, ValueError, TypeError) as error:
            print("SEMANTIC ANSWER SQLITE READ FAILED:", str(error))
            return None


def store_cached_answer(
    repository: str,
    context: str,
    query_embedding: list,
    model_name: str,
    answer: str,
):
    """Save a generated answer in memory and persist it in SQLite."""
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
    embedding_json = json.dumps(
        query_embedding,
        separators=(",", ":"),
    )
    embedding_fingerprint = hashlib.sha256(
        embedding_json.encode("utf-8")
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

    created_at = time.time()

    entry = {
        "repository": normalized_repository,
        "context_hash": context_fingerprint,
        "model_name": model_name,
        "query_embedding": list(query_embedding),
        "answer": answer,
        "created_at": created_at,
    }

    with semantic_answer_cache_lock:
        semantic_answer_cache[cache_key] = entry

        try:
            with _database_connection() as connection:
                connection.execute(
                    """
                    INSERT OR REPLACE INTO semantic_answers (
                        cache_key,
                        repository,
                        context_hash,
                        model_name,
                        query_embedding,
                        answer,
                        created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cache_key,
                        normalized_repository,
                        context_fingerprint,
                        model_name,
                        embedding_json,
                        answer,
                        created_at,
                    ),
                )

                # Remove expired entries and keep only the newest 500.
                connection.execute(
                    "DELETE FROM semantic_answers WHERE created_at < ?",
                    (created_at - CACHE_TTL_SECONDS,),
                )
                connection.execute(
                    """
                    DELETE FROM semantic_answers
                    WHERE cache_key NOT IN (
                        SELECT cache_key
                        FROM semantic_answers
                        ORDER BY created_at DESC
                        LIMIT ?
                    )
                    """,
                    (MAX_CACHE_ENTRIES,),
                )

            print("SEMANTIC ANSWER CACHE: SAVED TO SQLITE")

        except sqlite3.Error as error:
            print("SEMANTIC ANSWER SQLITE WRITE FAILED:", str(error))
