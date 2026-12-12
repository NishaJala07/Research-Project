"""Ollama answer generation with repository grounding and chat history."""

import json
import re
from typing import Any, Dict, List, Optional, Sequence

import requests


# ---------------------------------------------------------------------
# Ollama configuration
# ---------------------------------------------------------------------
OLLAMA_URL = "http://localhost:11434/api/chat"
MODEL_NAME = "qwen3:4b-instruct"
NUM_CTX = 4096
NUM_PREDICT = 900
MAX_CONTEXT_CHARS = 6000
MAX_HISTORY_MESSAGES = 6
MAX_HISTORY_CHARS = 1200
REQUEST_TIMEOUT = 600


# ---------------------------------------------------------------------
# Question classification
# ---------------------------------------------------------------------
def detect_question_type(question: str) -> str:
    q = question.lower()
    if re.search(r"technolog|framework|tech stack|librar|dependenc|package", q):
        return "tech"
    if re.search(r"database|mongo|schema|collection|data is stored|\bmodels?\b", q):
        return "database"
    if re.search(r"auth|login|log in|jwt|token|password|sign ?up|register", q):
        return "auth"
    if re.search(r"\b(run|install|setup|set up|start|deploy)\b", q):
        return "setup"
    if re.search(r"structure|folder|architecture|organi[sz]ed|flow|work together", q):
        return "structure"
    return "general"


FORMAT_HINTS = {
    "tech": (
        "Group confirmed technologies under Frontend, Backend, Database, "
        "Authentication, and Tooling where relevant. For each item, explain "
        "its role and cite the exact filename that supports it. List a "
        "technology only when its name is visible in the retrieved excerpts. "
        "Distinguish a declared dependency, documented tool, and technology "
        "verified by source-code usage. Do not infer packages from a filename "
        "or from another project's conventions. If package.json is not among "
        "the retrieved files, do not claim any JavaScript package is declared."
    ),
    "database": (
        "Explain the database connection file, connection method, environment "
        "configuration, models, and data flow only when shown in the files."
    ),
    "auth": (
        "Explain the actual authentication flow: credential validation, token "
        "creation, storage, verification, protected routes, and refresh only "
        "where each step is supported by retrieved files."
    ),
    "setup": (
        "Provide setup steps and exact commands found in the project files. "
        "Do not invent commands, environment variables, or ports."
    ),
    "structure": (
        "Explain the main folders and files, their responsibilities, and the "
        "request or execution flow supported by the retrieved files."
    ),
    "general": (
        "Answer directly with a useful heading, concise paragraphs, and bullets "
        "where helpful. Mention the relevant filenames as evidence."
    ),
}


# ---------------------------------------------------------------------
# Context preparation
# ---------------------------------------------------------------------
def condense_package_json(text: str) -> str:
    """Summarize package manifests without losing dependency names/versions."""
    try:
        package = json.loads(text)
    except (TypeError, json.JSONDecodeError):
        return text

    dependencies = {}
    dependencies.update(package.get("dependencies", {}) or {})
    dependencies.update(package.get("devDependencies", {}) or {})

    lines = [f"name: {package.get('name', '')}"]
    scripts = package.get("scripts", {}) or {}
    if scripts:
        lines.append("scripts: " + ", ".join(scripts.keys()))

    lines.append("dependencies:")
    lines.extend(
        f"- {name}: {version}"
        for name, version in sorted(dependencies.items())
    )
    return "\n".join(lines)


def build_context(context: Any, max_chars: int = MAX_CONTEXT_CHARS) -> str:
    """Format a string, dict, or list of retrieved chunk dictionaries."""
    if context is None:
        return ""

    if isinstance(context, str):
        return context[:max_chars]

    if isinstance(context, dict):
        context = [context]

    if not isinstance(context, (list, tuple)):
        return str(context)[:max_chars]

    if not context:
        return ""

    parts = []
    remaining = max_chars

    for item in context:
        if isinstance(item, dict):
            filename = item.get("file_path", "unknown_file")
            content = item.get("content", "")
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            filename, content = item[0], item[1]
        else:
            filename, content = "unknown_file", str(item)

        content = content if isinstance(content, str) else str(content)
        if str(filename).lower().endswith("package.json"):
            content = condense_package_json(content)

        header = f"=== FILE: {filename} ===\n"
        allowance = max(0, remaining - len(header))
        if allowance <= 0:
            break

        block = header + content[:allowance]
        parts.append(block)
        remaining -= len(block) + 2
        if remaining <= 0:
            break

    return "\n\n".join(parts)[:max_chars]


# ---------------------------------------------------------------------
# Conversation history
# ---------------------------------------------------------------------
def _get_message_field(message: Any, field: str, default: str = "") -> str:
    if isinstance(message, dict):
        value = message.get(field, default)
    else:
        value = getattr(message, field, default)
    return value if isinstance(value, str) else default


def prepare_history_messages(
    history: Optional[Sequence[Any]],
    max_messages: int = MAX_HISTORY_MESSAGES,
) -> List[Dict[str, str]]:
    """Return recent valid user/assistant messages for Ollama."""
    if not history:
        return []

    prepared = []
    for message in history[-max_messages:]:
        role = _get_message_field(message, "role")
        content = _get_message_field(message, "content").strip()
        if role not in {"user", "assistant"} or not content:
            continue
        prepared.append({
            "role": role,
            "content": content[-MAX_HISTORY_CHARS:],
        })

    return prepared


def get_effective_question(question: str, history: Optional[Sequence[Any]]) -> str:
    """Use the previous user question to classify a short follow-up."""
    current = (question or "").strip()
    if not history:
        return current

    is_referential = re.search(
        r"\b(it|that|this|these|those|there|same|above|which file|what about)\b",
        current,
        flags=re.IGNORECASE,
    )
    if not is_referential and len(current.split()) > 8:
        return current

    for message in reversed(history):
        if _get_message_field(message, "role") == "user":
            previous = _get_message_field(message, "content").strip()
            if previous and previous != current:
                return f"{previous}\nFollow-up: {current}"

    return current


# ---------------------------------------------------------------------
# Prompts
# ---------------------------------------------------------------------
SYSTEM_PROMPT = """You are an experienced software engineer helping a beginner understand a codebase.

Use the supplied repository excerpts as your primary evidence.

Rules:
- Answer the latest user question directly.
- Use simple, accurate English and concise Markdown.
- Use real package names, file paths, functions, classes, routes, and models visible in the supplied files.
- Cite supporting filenames inline, for example (`backend/config/database.js`).
- A dependency listed in package.json or requirements.txt is declared; do not claim it is actively used unless source code demonstrates its use.
- For technology-stack questions, list only technologies whose names appear in the supplied excerpts. Do not invent React, Next.js, Express, Mongoose, MongoDB, Node.js, or any other package.
- Do not claim a file was inspected unless its contents appear under a FILE heading in the supplied context.
- If a claim comes only from documentation, label it as documented rather than verified in implementation.
- If the supplied excerpts do not show a detail, say it is not visible in the retrieved files.
- Never invent endpoints, database fields, token expiry periods, or execution steps.
- Do not write analysis, planning, drafts, or commentary about preparing the answer.
- Do not repeat previous answers. Use history only to resolve references in a follow-up question.
- Return only the final answer in Markdown.
"""


def build_user_prompt(question: str, context_text: str, q_type: str) -> str:
    return f"""RETRIEVED PROJECT FILES:

{context_text if context_text else '[No project files were retrieved.]'}

QUESTION CATEGORY: {q_type}

RESPONSE GUIDANCE:
{FORMAT_HINTS[q_type]}

CURRENT QUESTION:
{question}

Write the answer itself. Do not describe what an answer should contain. If the evidence is insufficient, state precisely what is missing.
"""


# ---------------------------------------------------------------------
# Response cleanup and validation
# ---------------------------------------------------------------------
LEAK_MARKERS = (
    "we are given",
    "let's analyze",
    "let me analyze",
    "let's structure",
    "let's write the answer",
    "let me draft",
    "the user asks",
    "the user wants",
    "we must be careful",
    "and end with",
    "word count:",
    "[[answer_start]]",
    "[[answer_end]]",
)


def clean_answer(answer: str) -> str:
    if not isinstance(answer, str):
        return ""

    answer = re.sub(
        r"<think>.*?</think>",
        "",
        answer,
        flags=re.DOTALL | re.IGNORECASE,
    )
    answer = re.sub(
        r"<think>.*$",
        "",
        answer,
        flags=re.DOTALL | re.IGNORECASE,
    )
    answer = re.sub(r"</?think>", "", answer, flags=re.IGNORECASE)
    answer = answer.replace("[[ANSWER_START]]", "").replace("[[ANSWER_END]]", "")
    answer = answer.strip()

    fence = re.match(
        r"^```(?:markdown|md)?\s*\n(.*?)\n```$",
        answer,
        flags=re.DOTALL | re.IGNORECASE,
    )
    if fence:
        answer = fence.group(1).strip()

    heading = re.search(r"^#{1,4}\s+\S.*$", answer, flags=re.MULTILINE)
    if heading and heading.start() > 0:
        prefix = answer[:heading.start()].lower()
        if any(marker in prefix for marker in LEAK_MARKERS):
            answer = answer[heading.start():]

    paragraphs = re.split(r"\n\s*\n", answer)
    kept = []
    for paragraph in paragraphs:
        part = paragraph.strip()
        if not part:
            continue
        first_line = part.splitlines()[0].strip().lower()
        if any(first_line.startswith(marker) for marker in LEAK_MARKERS):
            continue
        kept.append(part)

    return "\n\n".join(kept).strip()


def looks_like_leak(answer: str) -> bool:
    low = answer.lower()
    if any(marker in low for marker in LEAK_MARKERS):
        return True

    opening = low[:400]
    opening_markers = (
        "source 1:", "we need to", "we must", "let me", "let's",
        "i need to", "first, i need to", "now, let's",
    )
    return any(marker in opening for marker in opening_markers)


def is_valid_answer(answer: str) -> bool:
    if not answer or not answer.strip():
        return False
    if len(answer.split()) < 5:
        return False
    if looks_like_leak(answer):
        return False
    return True


# ---------------------------------------------------------------------
# Ollama request
# ---------------------------------------------------------------------
def call_ollama(messages: List[Dict[str, str]]) -> Dict[str, Any]:
    payload = {
        "model": MODEL_NAME,
        "messages": messages,
        "stream": False,
        "keep_alive": "10m",
        "options": {
            "num_ctx": NUM_CTX,
            "num_predict": NUM_PREDICT,
            "temperature": 0.1,
            "repeat_penalty": 1.05,
        },
    }

    # Qwen3 Instruct is non-thinking; no think flag is required.
    response = requests.post(
        OLLAMA_URL,
        json=payload,
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()

    result = response.json()
    if not isinstance(result, dict):
        raise ValueError("Ollama returned an unexpected response format.")
    return result


def get_content(result: Dict[str, Any]) -> str:
    message = result.get("message") or {}
    return message.get("content", "") if isinstance(message, dict) else ""


# ---------------------------------------------------------------------
# Main answer generation function
# ---------------------------------------------------------------------
def generate_answer(
    question: str,
    context: Any,
    history: Optional[Sequence[Any]] = None,
) -> str:
    """Generate one repository-grounded answer with recent conversation context."""
    try:
        context_text = build_context(context)
        if not context_text.strip():
            return (
                "I could not find relevant indexed project files for this question. "
                "Please check that the repository is indexed and try a more specific question."
            )

        effective_question = get_effective_question(question, history)
        question_type = detect_question_type(effective_question)
        history_messages = prepare_history_messages(history)

        messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        messages.extend(history_messages)
        messages.append({
            "role": "user",
            "content": build_user_prompt(
                question=question,
                context_text=context_text,
                q_type=question_type,
            ),
        })

        result = call_ollama(messages)
        answer = clean_answer(get_content(result))
        done_reason = result.get("done_reason")

        # Ollama timing values are reported in nanoseconds.
        print("\n========== ANSWER GENERATION ==========")
        print("Question type:", question_type)
        print("History messages:", len(history_messages))
        print("Context characters:", len(context_text))
        print("Done reason:", done_reason)
        print("Output tokens:", result.get("eval_count"))
        print("Answer length:", len(answer))
        print("Model load seconds:", round(result.get("load_duration", 0) / 1e9, 2))
        print("Prompt processing seconds:", round(result.get("prompt_eval_duration", 0) / 1e9, 2))
        print("Generation seconds:", round(result.get("eval_duration", 0) / 1e9, 2))
        print("Total Ollama seconds:", round(result.get("total_duration", 0) / 1e9, 2))
        print("Answer preview:", answer[:250])
        print("=======================================\n")

        if done_reason == "length":
            print("WARNING: Ollama reached num_predict; the answer may be truncated.")

        if not is_valid_answer(answer):
            return (
                "The model did not produce a clean, complete answer. "
                "Please try again or make the question more specific."
            )

        return answer

    except requests.exceptions.ConnectionError as error:
        raise RuntimeError(
            "Cannot connect to Ollama. Check that Ollama is running and the model is installed."
        ) from error

    except requests.exceptions.Timeout as error:
        raise RuntimeError(
            "The Ollama request timed out. Try a shorter question or smaller retrieved context."
        ) from error

    except requests.exceptions.HTTPError as error:
        details = error.response.text[:500] if error.response is not None else ""
        raise RuntimeError(f"Ollama HTTP error: {error}. {details}") from error

    except requests.exceptions.RequestException as error:
        raise RuntimeError(f"Ollama API request failed: {error}") from error

    except (ValueError, TypeError, KeyError) as error:
        raise RuntimeError(f"Could not process the Ollama response: {error}") from error
