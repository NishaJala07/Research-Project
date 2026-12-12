"""Persistent SQLite cache for completed repository code searches."""

import hashlib
import json
import sqlite3
import time
from pathlib import Path
from threading import RLock


CACHE_TTL_SECONDS = 600
MAX_SEARCH_ENTRIES = 500
CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache"
DATABASE_PATH = CACHE_DIR / "search_cache.sqlite3"
database_lock = RLock()


def _cache_key(repository, query, retrieval_query, top_k):
    raw_key = json.dumps(
        [
            repository.strip().lower(),
            query.strip(),
            retrieval_query,
            int(top_k),
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def _connect():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(DATABASE_PATH), timeout=30)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS search_results (
            cache_key TEXT PRIMARY KEY,
            repository TEXT NOT NULL,
            payload TEXT NOT NULL,
            created_at REAL NOT NULL
        )
        """
    )
    connection.commit()
    return connection


def load_search_results(repository, query, retrieval_query, top_k):
    key = _cache_key(repository, query, retrieval_query, top_k)
    cutoff = time.time() - CACHE_TTL_SECONDS

    try:
        with database_lock:
            connection = _connect()
            try:
                connection.execute(
                    "DELETE FROM search_results WHERE created_at < ?",
                    (cutoff,),
                )
                row = connection.execute(
                    """
                    SELECT payload
                    FROM search_results
                    WHERE cache_key = ? AND created_at >= ?
                    """,
                    (key, cutoff),
                ).fetchone()
                connection.commit()
            finally:
                connection.close()

        if row is None:
            return None

        return json.loads(row[0])

    except (sqlite3.Error, ValueError, TypeError) as error:
        print("SEARCH SQLITE READ FAILED:", str(error))
        return None


def store_search_results(repository, query, retrieval_query, top_k, results):
    key = _cache_key(repository, query, retrieval_query, top_k)
    now = time.time()

    try:
        payload = json.dumps(results, ensure_ascii=False, default=str)

        with database_lock:
            connection = _connect()
            try:
                connection.execute(
                    """
                    INSERT OR REPLACE INTO search_results (
                        cache_key, repository, payload, created_at
                    )
                    VALUES (?, ?, ?, ?)
                    """,
                    (key, repository.strip().lower(), payload, now),
                )
                connection.execute(
                    "DELETE FROM search_results WHERE created_at < ?",
                    (now - CACHE_TTL_SECONDS,),
                )
                connection.execute(
                    """
                    DELETE FROM search_results
                    WHERE cache_key NOT IN (
                        SELECT cache_key FROM search_results
                        ORDER BY created_at DESC
                        LIMIT ?
                    )
                    """,
                    (MAX_SEARCH_ENTRIES,),
                )
                connection.commit()
            finally:
                connection.close()

        print("SEARCH RESULTS: SAVED TO SQLITE")
        return True

    except (sqlite3.Error, TypeError, ValueError) as error:
        print("SEARCH SQLITE WRITE FAILED:", str(error))

        return False
 

