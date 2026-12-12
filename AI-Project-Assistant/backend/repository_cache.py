"""SQLite persistence for downloaded repositories and repository analysis."""

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from threading import RLock


CACHE_TTL_SECONDS = 1800
MAX_REPOSITORY_ENTRIES = 20
CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache"
DATABASE_PATH = CACHE_DIR / "repository_cache.sqlite3"
database_lock = RLock()


@contextmanager
def _database_connection():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(DATABASE_PATH), timeout=30)

    try:
        with database_lock:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS repository_snapshots (
                    cache_key TEXT PRIMARY KEY,
                    repository TEXT NOT NULL,
                    branch TEXT NOT NULL,
                    tree_sha TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS repository_analyses (
                    cache_key TEXT PRIMARY KEY,
                    repository TEXT NOT NULL,
                    branch TEXT NOT NULL,
                    tree_sha TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
                """
            )
            connection.commit()

        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _cache_key(repository, branch, tree_sha):
    return "|".join(
        (repository.strip().lower(), branch, tree_sha)
    )


def _load(table, repository, branch, tree_sha):
    key = _cache_key(repository, branch, tree_sha)
    cutoff = time.time() - CACHE_TTL_SECONDS

    try:
        with _database_connection() as connection:
            connection.execute(
                f"DELETE FROM {table} WHERE created_at < ?",
                (cutoff,),
            )
            row = connection.execute(
                f"""
                SELECT payload
                FROM {table}
                WHERE cache_key = ? AND created_at >= ?
                """,
                (key, cutoff),
            ).fetchone()

        if row is None:
            return None

        return json.loads(row[0])

    except (sqlite3.Error, ValueError, TypeError) as error:
        print(f"REPOSITORY SQLITE READ FAILED ({table}):", str(error))
        return None


def _store(table, repository, branch, tree_sha, payload):
    key = _cache_key(repository, branch, tree_sha)
    now = time.time()

    try:
        serialized = json.dumps(payload, ensure_ascii=False)

        with _database_connection() as connection:
            connection.execute(
                f"""
                INSERT OR REPLACE INTO {table} (
                    cache_key, repository, branch, tree_sha, payload, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    key,
                    repository.strip().lower(),
                    branch,
                    tree_sha,
                    serialized,
                    now,
                ),
            )

            connection.execute(
                f"DELETE FROM {table} WHERE created_at < ?",
                (now - CACHE_TTL_SECONDS,),
            )
            connection.execute(
                f"""
                DELETE FROM {table}
                WHERE cache_key NOT IN (
                    SELECT cache_key FROM {table}
                    ORDER BY created_at DESC
                    LIMIT ?
                )
                """,
                (MAX_REPOSITORY_ENTRIES,),
            )

        print(f"{table.upper()}: SAVED TO SQLITE")
        return True

    except (sqlite3.Error, TypeError, ValueError) as error:
        print(f"REPOSITORY SQLITE WRITE FAILED ({table}):", str(error))
        return False


def load_repository_snapshot(repository, branch, tree_sha):
    return _load(
        "repository_snapshots",
        repository,
        branch,
        tree_sha,
    )


def store_repository_snapshot(repository, branch, tree_sha, payload):
    return _store(
        "repository_snapshots",
        repository,
        branch,
        tree_sha,
        payload,
    )


def load_repository_analysis(repository, branch, tree_sha):
    return _load(
        "repository_analyses",
        repository,
        branch,
        tree_sha,
    )


def store_repository_analysis(repository, branch, tree_sha, payload):
    return _store(
        "repository_analyses",
        repository,
        branch,
        tree_sha,
        payload,
    )
