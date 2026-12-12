""""Repository-aware semantic retrieval for the AI Project Assistant."""

import copy
import hashlib
import re
from threading import RLock
from typing import Any, Dict, List, Optional

from cachetools import TTLCache

from backend.vector_store import collection, generate_embeddings
from backend.search_cache import load_search_results, store_search_results


# Cache completed search results for 10 minutes.
# The cache is in-memory and is cleared when the backend restarts.
search_result_cache = TTLCache(maxsize=500, ttl=600)
search_cache_lock = RLock()


# ---------------------------------------------------------------------
# Question classification and retrieval query expansion
# ---------------------------------------------------------------------


def is_technology_question(question: str) -> bool:
    """Return True when the question asks about the project's tech stack."""
    patterns = (
        r"\btechnolog(?:y|ies)\b",
        r"\bframeworks?\b",
        r"\btech(?:nology)? stack\b",
        r"\blibraries\b",
        r"\bdependencies\b",
        r"\bpackages\b",
        r"\bprogramming languages?\b",
        r"\btools used\b",
        r"\bbuilt with\b",
    )
    q = question.lower()
    return any(re.search(pattern, q) for pattern in patterns)


def is_database_question(question: str) -> bool:
    """Return True when a question asks about database technology or storage."""
    patterns = (
        r"\bdatabase\b",
        r"\bdatabases\b",
        r"\bmongodb\b",
        r"\bmongoose\b",
        r"\bsqlite\b",
        r"\bpostgres(?:ql)?\b",
        r"\bmysql\b",
        r"\bchromadb\b",
        r"\bvector database\b",
        r"\bdata storage\b",
        r"\bwhere .*data .*stor",
    )
    q = question.lower()
    return any(re.search(pattern, q) for pattern in patterns)

def _message_value(message: Any, key: str, default: str = "") -> str:
    if isinstance(message, dict):
        value = message.get(key, default)
    else:
        value = getattr(message, key, default)
    return value if isinstance(value, str) else default


def build_retrieval_query(question: str, history: Optional[list] = None) -> str:
    """Add the last user question for short, referential follow-ups.

    Example: "Which file handles that?" becomes a search query that also
    contains the previous user question about MongoDB connection.
    """
    current = (question or "").strip()
    if not current or not history:
        return current

    referential = re.search(
        r"\b(it|that|this|those|these|there|same|above|which file|what about)\b",
        current,
        flags=re.IGNORECASE,
    )
    is_short = len(current.split()) <= 8
    if not (referential or is_short):
        return current

    previous_user_question = ""
    for message in reversed(history):
        if _message_value(message, "role") == "user":
            previous_user_question = _message_value(message, "content").strip()
            if previous_user_question:
                break

    if not previous_user_question or previous_user_question == current:
        return current

    return f"Previous topic: {previous_user_question}\nFollow-up question: {current}"


def get_relevant_roles(question: str) -> List[str]:
    """Map a question to useful file-role metadata values."""
    q = question.lower()

    if is_technology_question(q):
        return [
            "configuration", "documentation", "entry_point",
            "frontend_entry", "frontend", "database", "route",
            "controller", "model", "middleware", "api_service",
        ]

    if any(word in q for word in (
        "architecture", "overall project", "project structure",
        "how does the project work", "how the project works",
        "frontend and backend", "components work together",
    )):
        return [
            "entry_point", "database", "route", "controller", "model",
            "middleware", "api_service", "frontend_entry", "frontend",
            "configuration",
        ]

    if any(word in q for word in (
        "authentication", "authorization", "login", "register",
        "registration", "jwt", "token", "password", "refresh",
    )):
        return [
            "route", "controller", "middleware", "model",
            "configuration", "api_service",
        ]

    if any(word in q for word in (
        "database", "mongodb", "mongoose", "schema", "collection",
        "store data", "save data",
    )):
        return ["database", "model", "configuration", "controller"]

    if any(word in q for word in (
        "frontend", "react", "component", "page", "user interface",
        "ui", "screen",
    )):
        return ["frontend_entry", "frontend", "api_service", "configuration"]

    if any(word in q for word in (
        "backend", "server", "api", "endpoint", "express",
    )):
        return [
            "entry_point", "route", "controller", "middleware",
            "api_service", "database", "model", "configuration",
        ]

    if any(word in q for word in (
        "mcq", "question bank", "seed", "populate", "insert questions",
        "sample data",
    )):
        return ["data", "data_script", "model", "controller", "route"]

    return []


# ---------------------------------------------------------------------
# Relevance scoring
# ---------------------------------------------------------------------


def _normalize_word(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def calculate_function_priority(question: str, metadata: Dict[str, Any]) -> float:
    """Boost chunks whose function/class name matches the question."""
    question_words = {
        _normalize_word(word)
        for word in re.findall(r"[a-zA-Z_][a-zA-Z0-9_]*", question.lower())
    }

    function_name = metadata.get("function_name", "module") or "module"
    if function_name == "module":
        return 0.0

    # Split camelCase before tokenizing; snake_case is split by the regex.
    normalized_name = re.sub(r"([a-z])([A-Z])", r"\1 \2", function_name)
    function_words = {
        _normalize_word(word)
        for word in re.findall(r"[a-zA-Z0-9]+", normalized_name.lower())
    }

    meaningful_words = {word for word in function_words if len(word) > 2}
    matches = meaningful_words.intersection(question_words)
    return min(0.25, 0.10 * len(matches)) if matches else 0.0


def calculate_file_priority(question: str, metadata: Dict[str, Any]) -> float:
    """Add query-specific priority to semantic distance."""
    q = question.lower()
    file_path = metadata.get("file_path", "").replace("\\\\", "/").lower()
    filename = file_path.rsplit("/", 1)[-1]
    file_type = metadata.get("file_type", "").lower()
    file_role = metadata.get("file_role", "").lower()

    priority = 0.0
    relevant_roles = get_relevant_roles(question)

    if file_role in relevant_roles:
        priority += 0.15

    if "architecture" in q or "project structure" in q:
        architecture_roles = {
            "entry_point", "database", "route", "controller", "model",
            "middleware", "api_service", "frontend_entry", "configuration",
        }
        if file_role in architecture_roles:
            priority += 0.10

    if file_type == "source_code":
        priority += 0.04

    if is_database_question(question):
        database_files = {
            "readme.md", "requirements.txt", "pyproject.toml",
            "package.json", "docker-compose.yml", "dockerfile",
            "vector_store.py", "database.py", "db.py",
            "database.js", "db.js", "connection.js",
        }
        if filename in database_files:
            priority += 0.55
        if file_role == "database":
            priority += 0.35
        if file_role == "configuration":
            priority += 0.15

    if is_technology_question(question):
        manifest_files = {
            "package.json", "requirements.txt", "pyproject.toml",
            "pipfile", "pom.xml", "build.gradle", "build.gradle.kts",
            "cargo.toml", "go.mod", "composer.json", "pubspec.yaml",
            "gemfile", "dockerfile", "docker-compose.yml",
        }
        lock_files = {
            "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
            "poetry.lock", "pipfile.lock", "go.sum", "cargo.lock",
        }

        if filename in manifest_files:
            priority += 0.40
        elif filename in lock_files:
            priority += 0.20

        if filename in {"readme.md", "requirements.txt"}:
            priority += 0.15

        if filename in {
            "main.py", "app.py", "vector_store.py",
            "llm_service.py", "answer_generator.py",
        } or file_path.endswith("/frontend/app.py"):
            priority += 0.32

        if file_role in {"configuration", "documentation"}:
            priority += 0.12

        if file_role == "data_script":
            priority -= 0.20

        if "/src/data/" in f"/{file_path}":
            priority -= 0.20

    # Avoid unrelated data files for non-data questions.
    data_question = any(word in q for word in (
        "data", "mcq", "question", "seed", "populate"
    ))
    if "src/data/" in file_path and not data_question:
        priority -= 0.12

    if file_role == "data_script" and not data_question:
        priority -= 0.08

    if any(word in q for word in (
        "installation", "setup", "how to run", "requirements", "dependencies"
    )) and file_role == "documentation":
        priority += 0.10

    return priority


# ---------------------------------------------------------------------
# ChromaDB search helpers
# ---------------------------------------------------------------------


def run_semantic_search(
    query_embedding: list,
    repository: str,
    top_k: int,
    file_type: Optional[str] = None,
    file_roles: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """Run a ChromaDB query constrained to one repository."""
    conditions = [{"repository": repository}]

    if file_type:
        conditions.append({"file_type": file_type})

    if file_roles:
        conditions.append({"file_role": {"$in": file_roles}})

    where_filter = conditions[0] if len(conditions) == 1 else {"$and": conditions}

    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=max(1, int(top_k)),
        where=where_filter,
        include=["documents", "metadatas", "distances"],
    )

    documents = results.get("documents", [[]])[0] or []
    metadatas = results.get("metadatas", [[]])[0] or []
    distances = results.get("distances", [[]])[0] or []

    retrieved_chunks = []
    for document, metadata, distance in zip(documents, metadatas, distances):
        metadata = metadata or {}
        retrieved_chunks.append({
            "content": document or "",
            "file_path": metadata.get("file_path", ""),
            "chunk_index": metadata.get("chunk_index", 0),
            "function_name": metadata.get("function_name", "module"),
            "language": metadata.get("language", "Unknown"),
            "file_type": metadata.get("file_type", "other"),
            "file_role": metadata.get("file_role", "utility"),
            "distance": float(distance),
            "metadata": metadata,
        })

    return retrieved_chunks


def get_technology_file_chunks(
    repository: str,
    max_chunks: int = 24,
) -> List[Dict[str, Any]]:
    """Fetch indexed manifests, documentation, and key application files."""
    important_files = {
        "package.json", "requirements.txt", "pyproject.toml", "pipfile",
        "pom.xml", "build.gradle", "build.gradle.kts", "cargo.toml",
        "go.mod", "composer.json", "pubspec.yaml", "gemfile",
        "dockerfile", "docker-compose.yml", "readme.md",
        "main.py", "app.py", "vector_store.py", "llm_service.py",
        "answer_generator.py",
    }

    results = collection.get(
        where={"repository": repository},
        include=["documents", "metadatas"],
    )

    documents = results.get("documents", []) or []
    metadatas = results.get("metadatas", []) or []
    chunks_by_file: Dict[str, List[Dict[str, Any]]] = {}

    for document, metadata in zip(documents, metadatas):
        metadata = metadata or {}
        file_path = metadata.get("file_path", "").replace("\\\\", "/")
        normalized_path = file_path.lower()
        filename = normalized_path.rsplit("/", 1)[-1]

        # Include the Streamlit frontend entry point without selecting every app.py.
        is_frontend_entry = normalized_path.endswith("/frontend/app.py")
        if filename not in important_files and not is_frontend_entry:
            continue

        chunk = {
            "content": document or "",
            "file_path": file_path,
            "chunk_index": metadata.get("chunk_index", 0),
            "function_name": metadata.get("function_name", "module"),
            "language": metadata.get("language", "Unknown"),
            "file_type": metadata.get("file_type", "other"),
            "file_role": metadata.get("file_role", "configuration"),
            "distance": 0.0,
            "metadata": metadata,
        }
        chunks_by_file.setdefault(file_path, []).append(chunk)

    # Prefer dependency manifests and project documentation, while also
    # reserving space for the real backend, vector store, and frontend files.
    file_order = (
        "requirements.txt", "pyproject.toml", "package.json",
        "readme.md", "main.py", "vector_store.py",
        "llm_service.py", "answer_generator.py", "app.py",
    )

    def file_rank(path: str) -> tuple:
        normalized = path.lower().replace("\\\\", "/")
        filename = normalized.rsplit("/", 1)[-1]
        if normalized.endswith("/frontend/app.py"):
            return (8, normalized)
        try:
            return (file_order.index(filename), normalized)
        except ValueError:
            return (len(file_order), normalized)

    ordered_files = sorted(chunks_by_file, key=file_rank)
    for file_chunks in chunks_by_file.values():
        file_chunks.sort(key=lambda item: item["chunk_index"])

    # Round-robin chunks across files to preserve evidence diversity.
    selected = []
    chunk_index = 0
    while len(selected) < max_chunks:
        added = False
        for path in ordered_files:
            file_chunks = chunks_by_file[path]
            if chunk_index < len(file_chunks):
                selected.append(file_chunks[chunk_index])
                added = True
                if len(selected) >= max_chunks:
                    break
        if not added:
            break
        chunk_index += 1

    return selected

def get_database_file_chunks(
    repository: str,
    max_chunks: int = 20,
) -> List[Dict[str, Any]]:
    """Fetch indexed files that commonly document or implement database storage."""
    important_files = {
        "readme.md", "requirements.txt", "pyproject.toml",
        "package.json", "docker-compose.yml", "dockerfile",
        "vector_store.py", "database.py", "db.py",
        "database.js", "db.js", "connection.js",
    }

    results = collection.get(
        where={"repository": repository},
        include=["documents", "metadatas"],
    )

    documents = results.get("documents", []) or []
    metadatas = results.get("metadatas", []) or []
    chunks = []

    for document, metadata in zip(documents, metadatas):
        metadata = metadata or {}
        file_path = metadata.get("file_path", "").replace("\\\\", "/")
        filename = file_path.rsplit("/", 1)[-1].lower()
        file_role = metadata.get("file_role", "").lower()

        is_database_named = any(
            term in filename
            for term in ("database", "mongo", "sqlite", "postgres", "mysql", "vector_store")
        )

        if filename not in important_files and file_role != "database" and not is_database_named:
            continue

        chunks.append({
            "content": document or "",
            "file_path": file_path,
            "chunk_index": metadata.get("chunk_index", 0),
            "function_name": metadata.get("function_name", "module"),
            "language": metadata.get("language", "Unknown"),
            "file_type": metadata.get("file_type", "other"),
            "file_role": metadata.get("file_role", "configuration"),
            "distance": 0.0,
            "metadata": metadata,
        })

    chunks.sort(key=lambda item: (
        item["file_path"].lower(),
        item["chunk_index"],
    ))
    return chunks[:max_chunks]


# ---------------------------------------------------------------------
# Main repository search function
# ---------------------------------------------------------------------


def search_code(
    query: str,
    repository: str,
    top_k: int = 10,
    history: Optional[list] = None,
) -> List[Dict[str, Any]]:
    """Retrieve relevant chunks for a repository, including follow-up context."""
    if not query or not repository:
        return []

    try:
        top_k = max(1, min(int(top_k), 30))
    except (TypeError, ValueError):
        top_k = 10

    retrieval_query = build_retrieval_query(query, history)

    # Include the repository, original question, expanded query, and result
    # limit because each can affect retrieval or relevance ranking.
    cache_key = (repository, query.strip(), retrieval_query, top_k)

    with search_cache_lock:
        cached_results = search_result_cache.get(cache_key)

    if cached_results is not None:
        print("SEARCH CACHE: HIT (MEMORY)")
        return copy.deepcopy(cached_results)

    cached_results = load_search_results(
        repository, query, retrieval_query, top_k
    )
    if cached_results is not None:
        print("SEARCH CACHE: HIT (SQLITE)")
        with search_cache_lock:
            search_result_cache[cache_key] = copy.deepcopy(cached_results)
        return copy.deepcopy(cached_results)

    print("SEARCH CACHE: MISS")

    embeddings = generate_embeddings([retrieval_query])
    if not embeddings:
        return []

    query_embedding = embeddings[0]
    total_chunks = collection.count()
    if total_chunks == 0:
        return []

    candidate_count = min(max(top_k * 5, 20), total_chunks)

    # Search all files for general semantic matches.
    all_results = run_semantic_search(
        query_embedding, repository, candidate_count
    )

    # Search source-code chunks separately.
    source_results = run_semantic_search(
        query_embedding, repository, candidate_count,
        file_type="source_code",
    )

    # Search files whose metadata roles fit the question.
    relevant_roles = get_relevant_roles(retrieval_query)
    role_results = []
    if relevant_roles:
        role_results = run_semantic_search(
            query_embedding, repository, candidate_count,
            file_roles=relevant_roles,
        )

    # Dependency manifests are important for technology questions.
    technology_results = []
    if is_technology_question(query):
        technology_results = get_technology_file_chunks(repository)

    # Database questions also need direct access to storage implementations,
    # dependency manifests, and project documentation.
    database_results = []
    if is_database_question(query):
        database_results = get_database_file_chunks(repository)

    # Merge duplicate chunks by file path and chunk index.
    unique_chunks = {}
    for chunk in (
        all_results + source_results + role_results
        + technology_results + database_results
    ):
        key = (chunk["file_path"], chunk["chunk_index"])
        existing = unique_chunks.get(key)
        if existing is None or chunk["distance"] < existing["distance"]:
            unique_chunks[key] = chunk

    merged_results = list(unique_chunks.values())

    # Combine semantic distance with file and function relevance.
    for chunk in merged_results:
        file_priority = calculate_file_priority(query, chunk["metadata"])
        function_priority = calculate_function_priority(query, chunk["metadata"])
        chunk["file_priority"] = file_priority
        chunk["function_priority"] = function_priority
        chunk["priority"] = file_priority + function_priority
        chunk["ranking_score"] = chunk["distance"] - chunk["priority"]

    merged_results.sort(key=lambda item: item["ranking_score"])

    # Avoid returning too many chunks from one file, while allowing
    # package manifests to contribute multiple chunks if required.
    final_results = []
    per_file_limit = 3 if (
        is_technology_question(query) or is_database_question(query)
    ) else 2
    file_chunk_count: Dict[str, int] = {}

    for chunk in merged_results:
        path = chunk["file_path"]
        if file_chunk_count.get(path, 0) >= per_file_limit:
            continue

        final_results.append(chunk)
        file_chunk_count[path] = file_chunk_count.get(path, 0) + 1

        if len(final_results) >= top_k:
            break

    # Store defensive copies in memory and SQLite.
    with search_cache_lock:
        search_result_cache[cache_key] = copy.deepcopy(final_results)

    store_search_results(
        repository, query, retrieval_query, top_k, final_results
    )

    return final_results
"