
import copy
from threading import RLock

from cachetools import TTLCache
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from typing import List
from backend.github_loader import load_github_repository
from backend.code_analyzer import analyze_project
from backend.code_chunker import chunk_repository_files
from backend.vector_store import store_chunks, generate_embeddings
from backend.retriever import search_code
from backend.answer_generator import generate_answer, MODEL_NAME as ANSWER_MODEL_NAME
from backend.answer_cache import find_cached_answer, store_cached_answer
from backend.repository_cache import (
    load_repository_analysis,
    store_repository_analysis,
)
import traceback
import requests

app = FastAPI(
    title="AI Project Assistant",
    description="An AI assistant that understands software projects",
    version="1.0"
)

OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL_NAME = "qwen3:4b"

# Cache completed repository analysis and indexing results for 30 minutes.
repository_analysis_cache = TTLCache(maxsize=20, ttl=1800)
repository_analysis_cache_lock = RLock()


class QuestionRequest(BaseModel):
    question: str
class RepositoryRequest(BaseModel):
    repo_url: str
# -----------------------------------------
# Conversational Memory Model
# -----------------------------------------

class ChatMessage(BaseModel):
    role: str
    content: str

class SearchRequest(BaseModel):
    question: str
    repository: str
    top_k: int = 5
    history: List[ChatMessage] = Field(default_factory=list)

@app.get("/")
def home():
    return {
        "message": "Welcome to AI Project Assistant!"
    }


@app.get("/health")
def health_check():
    return {
        "status": "Backend is running",
        "model": MODEL_NAME
    }


@app.post("/ask")
def ask_question(request: QuestionRequest):

    try:
        response = requests.post(
            OLLAMA_URL,
            json={
                "model": MODEL_NAME,
                "messages": [
                    {
                        "role": "user",
                        "content": request.question
                    }
                ],
                "stream": False
            },
            timeout=600
        )

        response.raise_for_status()

        result = response.json()

        return {
            "question": request.question,
            "answer": result["message"]["content"]
        }

    except requests.exceptions.RequestException as error:
        raise HTTPException(
            status_code=503,
            detail=f"Could not connect to Ollama: {error}"
        )
@app.post("/analyze-repo")
def analyze_repository(request: RepositoryRequest):

    try:
        result = load_github_repository(request.repo_url)

        # Reuse completed analysis when the repository commit has not changed.
        cache_key = (
            result["repository"],
            result["default_branch"],
            result["tree_sha"]
        )

        with repository_analysis_cache_lock:
            cached_analysis = repository_analysis_cache.get(cache_key)

        if cached_analysis is not None:
            print("REPOSITORY ANALYSIS CACHE: HIT (MEMORY)")
            return copy.deepcopy(cached_analysis)

        # Check persistent analysis cache for this exact repository snapshot.
        cached_analysis = load_repository_analysis(
            result["repository"],
            result["default_branch"],
            result["tree_sha"],
        )

        if cached_analysis is not None:
            print("REPOSITORY ANALYSIS CACHE: HIT (SQLITE)")

            with repository_analysis_cache_lock:
                repository_analysis_cache[cache_key] = copy.deepcopy(cached_analysis)

            return cached_analysis

        print("REPOSITORY ANALYSIS CACHE: MISS")

        analysis = analyze_project(result["files"])
        chunks = chunk_repository_files(result["files"])
        stored_count = store_chunks(
            chunks,
             result["repository"]
        )
        response_data = {
            "message": "Repository fetched successfully!",
            "repository": result["repository"],
            "description": result["description"],
            "default_branch": result["default_branch"],
            "total_files_found": result["total_files_found"],
            "files_downloaded": result["files_downloaded"],
            "files_skipped": result["files_skipped"],
            "project_analysis": analysis,
            "total_chunks": len(chunks),
            "chunk_preview": chunks[:3],
            "chunks_stored": stored_count,
            "file_names": list(result["files"].keys())
        }

        with repository_analysis_cache_lock:
            repository_analysis_cache[cache_key] = copy.deepcopy(response_data)

        store_repository_analysis(
            result["repository"],
            result["default_branch"],
            result["tree_sha"],
            response_data,
        )

        return response_data

    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

    except Exception as e:
        print("\n========== REPOSITORY INDEXING ERROR ==========")
        print("Error:", repr(e))
        traceback.print_exc()
        print("================================================")

        raise HTTPException(
            status_code=502,
            detail=str(e)
    )
    

@app.post("/search-code")

@app.post("/search-code")
def search_repository(request: SearchRequest):

    try:
        # STEP 1: Retrieve relevant code chunks using RAG
        results = search_code(
            query=request.question,
            repository=request.repository,
            top_k=request.top_k,
            history=request.history
        )

        # STEP 2: Check whether relevant code was found
        if not results:
            return {
                "question": request.question,
                "repository": request.repository,
                "results_found": 0,
                "answer": (
                    "I could not find relevant code in this repository "
                    "to answer your question. Try re-indexing the repository "
                    "or asking a more specific question."
                ),
                "sources": []
            }

        # STEP 3: Prepare retrieved code as context
        context_parts = []

        for index, chunk in enumerate(results, start=1):

            context_parts.append(
                f"""
                SOURCE {index}
                File: {chunk.get('file_path', 'Unknown')}
                Role: {chunk.get('file_role', 'Unknown')}
                Language: {chunk.get('language', 'Unknown')}
                Code:{chunk.get('content', '')}
                """
                )

        context = "\n\n".join(context_parts)

        # STEP 4: Check the semantic answer cache before calling Ollama.
        # Skip answer caching for conversations because follow-up answers
        # can depend on earlier messages.
        query_embedding = None
        cached_answer = None

        if request.history:
            print("SEMANTIC ANSWER CACHE: BYPASS (conversation history)")
        else:
            try:
                query_embedding = generate_embeddings([request.question])[0]
                cached_answer = find_cached_answer(
                    repository=request.repository,
                    context=context,
                    query_embedding=query_embedding,
                    model_name=ANSWER_MODEL_NAME
                )
            except Exception as cache_error:
                print("SEMANTIC ANSWER CACHE: CHECK FAILED:", str(cache_error))

        if cached_answer:
            print(
                "SEMANTIC ANSWER CACHE: HIT "
                f"(similarity: {cached_answer['similarity']:.4f})"
            )
            answer = cached_answer["answer"]
        else:
            if not request.history:
                print("SEMANTIC ANSWER CACHE: MISS")

            # Generate an answer only when no safe semantic match exists.
            answer = generate_answer(
                question=request.question,
                context=context,
                history=request.history
            )

            # Cache only answers generated without conversation history.
            if query_embedding is not None and not request.history:
                store_cached_answer(
                    repository=request.repository,
                    context=context,
                    query_embedding=query_embedding,
                    model_name=ANSWER_MODEL_NAME,
                    answer=answer
                )

        # STEP 5: Collect source file names
        sources = list(
            dict.fromkeys(
                chunk.get("file_path", "Unknown")
                for chunk in results
            )
        )

        # STEP 6: Return the final response
        return {
            "question": request.question,
            "repository": request.repository,
            "results_found": len(results),
            "answer": answer,
            "sources": sources
        }

    except requests.exceptions.RequestException as error:
        raise HTTPException(
            status_code=503,
            detail=f"Could not generate answer using Ollama: {error}"
        )

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Error while processing question: {str(error)}"
        )
