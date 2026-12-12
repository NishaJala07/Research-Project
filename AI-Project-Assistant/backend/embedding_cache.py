import json
import sqlite3
import threading
import time
from pathlib import Path


DB_PATH = Path(__file__).resolve().parent.parent / ".cache" / "embedding_cache.sqlite3"
CACHE_TTL = 1800
MAX_ENTRIES = 10000

_lock = threading.RLock()


def _connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(DB_PATH), timeout=30)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS embeddings (
            cache_key TEXT PRIMARY KEY,
            embedding TEXT NOT NULL,
            created_at REAL NOT NULL
        )
    """)
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_embeddings_created_at ON embeddings(created_at)"
    )
    return connection


def load_embedding(cache_key):
    try:
        with _lock:
            with _connect() as connection:
                row = connection.execute(
                    "SELECT embedding, created_at FROM embeddings WHERE cache_key = ?",
                    (cache_key,)
                ).fetchone()

                if row is None:
                    return None

                embedding_json, created_at = row

                if time.time() - created_at > CACHE_TTL:
                    connection.execute(
                        "DELETE FROM embeddings WHERE cache_key = ?",
                        (cache_key,)
                    )
                    return None

                return json.loads(embedding_json)

    except (sqlite3.Error, json.JSONDecodeError, TypeError, ValueError) as error:
        print(f"EMBEDDING SQLITE READ FAILED ({error})")
        return None


def store_embedding(cache_key, embedding):
    try:
        embedding_json = json.dumps(embedding)

        with _lock:
            with _connect() as connection:
                connection.execute(
                    """
                    INSERT OR REPLACE INTO embeddings
                    (cache_key, embedding, created_at)
                    VALUES (?, ?, ?)
                    """,
                    (cache_key, embedding_json, time.time())
                )

                connection.execute(
                    "DELETE FROM embeddings WHERE created_at < ?",
                    (time.time() - CACHE_TTL,)
                )

                connection.execute(
                    """
                    DELETE FROM embeddings
                    WHERE cache_key IN (
                        SELECT cache_key FROM embeddings
                        ORDER BY created_at DESC
                        LIMIT -1 OFFSET ?
                    )
                    """,
                    (MAX_ENTRIES,)
                )

        return True

    except (sqlite3.Error, TypeError, ValueError) as error:
        print(f"EMBEDDING SQLITE WRITE FAILED ({error})")
        return False
