
import requests
import chromadb
import hashlib

from pathlib import Path
from cachetools import TTLCache
from backend.embedding_cache import load_embedding, store_embedding


# Ollama configuration
OLLAMA_URL = "http://localhost:11434/api/embed"
EMBEDDING_MODEL = "nomic-embed-text"

# Cache embeddings for 30 minutes (up to 10,000 text entries).
# The SQLite cache keeps embeddings available after backend restarts.
embedding_cache = TTLCache(maxsize=10000, ttl=1800)

# Persistent ChromaDB storage
DB_PATH = Path(__file__).resolve().parent.parent / "chroma_db"

client = chromadb.PersistentClient(
    path=str(DB_PATH)
)

# Create or retrieve collection
collection = client.get_or_create_collection(
    name="project_code_chunks",
    metadata={"description": "AI Project Assistant code embeddings"}
)


# Generate embeddings using Ollama, reusing cached results when available.
def generate_embeddings(texts):

    if not texts:
        return []

    results = [None] * len(texts)
    missing_texts = []
    missing_keys = []
    key_indexes = {}
    sqlite_hits = 0

    # Check memory first, then SQLite, and collect unique cache misses.
    for index, text in enumerate(texts):

        cache_key = hashlib.sha256(
            f"{EMBEDDING_MODEL}:{text}".encode("utf-8")
        ).hexdigest()

        if cache_key in embedding_cache:
            results[index] = embedding_cache[cache_key]
            continue

        if cache_key in key_indexes:
            key_indexes[cache_key].append(index)
            continue

        cached_embedding = load_embedding(cache_key)

        if cached_embedding is not None:
            embedding_cache[cache_key] = cached_embedding
            results[index] = cached_embedding
            sqlite_hits += 1
            continue

        key_indexes[cache_key] = [index]
        missing_keys.append(cache_key)
        missing_texts.append(text)

    if sqlite_hits:
        print(f"EMBEDDING CACHE: HIT (SQLITE, {sqlite_hits} entries)")

    if missing_texts:
        print(f"EMBEDDING CACHE: MISS ({len(missing_texts)} entries)")

    # Call Ollama only when at least one embedding is missing.
    if missing_texts:

        response = requests.post(
            OLLAMA_URL,
            json={
                "model": EMBEDDING_MODEL,
                "input": missing_texts
            },
            timeout=300
        )

        response.raise_for_status()

        new_embeddings = response.json()["embeddings"]

        if len(new_embeddings) != len(missing_texts):
            raise ValueError(
                "Ollama returned a different number of embeddings "
                "than the number of input texts."
            )

        # Save new embeddings to both memory and SQLite.
        for cache_key, embedding in zip(missing_keys, new_embeddings):

            embedding_cache[cache_key] = embedding
            store_embedding(cache_key, embedding)

            for index in key_indexes[cache_key]:
                results[index] = embedding

    return results


# Store repository chunks in ChromaDB

def store_chunks(chunks, repository):

    if not chunks:
        return 0

    batch_size = 32

    # STEP 1: Generate all embeddings first.
    # This avoids deleting existing data if embedding generation fails.

    prepared_batches = []

    for start in range(0, len(chunks), batch_size):

        batch = chunks[start:start + batch_size]

        documents = [
            item["content"] for item in batch
        ]

        embeddings = generate_embeddings(documents)

        ids = []
        metadatas = []

        for item in batch:

            unique_text = (
                f"{repository}:"
                f"{item['file_path']}:"
                f"{item['chunk_index']}:"
                f"{item.get('function_name', 'module')}:"
                f"{item['content']}"
            )

            chunk_id = hashlib.sha256(
                unique_text.encode("utf-8")
            ).hexdigest()

            ids.append(chunk_id)

            metadatas.append({
                "repository": repository,
                "file_path": item["file_path"],
                "chunk_index": item["chunk_index"],
                "language": item["language"],
                "file_type": item["file_type"],
                "file_role": item["file_role"],
                "function_name": item.get("function_name", "module")
            })

        prepared_batches.append({
            "ids": ids,
            "documents": documents,
            "embeddings": embeddings,
            "metadatas": metadatas
        })

    # STEP 2: Remove outdated chunks for this repository only.

    collection.delete(
        where={"repository": repository}
    )

    # STEP 3: Store the new chunks.

    stored_count = 0

    for batch in prepared_batches:

        collection.upsert(
            ids=batch["ids"],
            documents=batch["documents"],
            embeddings=batch["embeddings"],
            metadatas=batch["metadatas"]
        )

        stored_count += len(batch["ids"])

    return stored_count
