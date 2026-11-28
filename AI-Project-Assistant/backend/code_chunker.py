
import os
import re


# --------------------------------------------------
# Detect file type and programming language
# --------------------------------------------------
#Something
def detect_file_type(file_path):

    filename = os.path.basename(file_path).lower()
    extension = os.path.splitext(filename)[1]

    file_types = {
        ".py": ("Python", "source_code"),
        ".java": ("Java", "source_code"),
        ".js": ("JavaScript", "source_code"),
        ".jsx": ("JavaScript React", "source_code"),
        ".ts": ("TypeScript", "source_code"),
        ".tsx": ("TypeScript React", "source_code"),
        ".html": ("HTML", "frontend"),
        ".css": ("CSS", "frontend"),
        ".scss": ("SCSS", "frontend"),
        ".json": ("JSON", "configuration"),
        ".xml": ("XML", "configuration"),
        ".yaml": ("YAML", "configuration"),
        ".yml": ("YAML", "configuration"),
        ".toml": ("TOML", "configuration"),
        ".sql": ("SQL", "database"),
        ".csv": ("CSV", "data"),
        ".md": ("Markdown", "documentation"),
        ".txt": ("Text", "documentation"),
        ".sh": ("Shell", "script"),
        ".bat": ("Batch", "script"),
    }

    return file_types.get(extension, ("Unknown", "other"))


# --------------------------------------------------
# Detect the role of a file in the project
# --------------------------------------------------

def detect_file_role(file_path):

    path = file_path.replace("\\", "/").lower()
    filename = os.path.basename(path)

    # Backend entry point
    if filename in ("server.js", "main.py", "manage.py"):
        return "entry_point"

    # Frontend entry points
    if filename in ("app.jsx", "index.jsx", "index.js"):
        return "frontend_entry"

    # Database files
    if (
        "/config/" in path
        and any(word in filename for word in ("database", "db", "mongo"))
    ):
        return "database"

    if filename in (
        "database.js",
        "db.js",
        "connection.js",
        "database.py",
        "db.py",
    ):
        return "database"

    # Configuration files
    if "/config/" in path:
        return "configuration"

    if filename in (
        "package.json",
        "requirements.txt",
        "pom.xml",
        "tsconfig.json",
        "vite.config.js",
    ):
        return "configuration"

    # Backend roles
    if "/routes/" in path or filename.endswith("routes.js"):
        return "route"

    if "/controllers/" in path or filename.endswith("controller.js"):
        return "controller"

    if "/models/" in path or filename.endswith("model.js"):
        return "model"

    if "/middleware/" in path:
        return "middleware"

    if "/services/" in path or "/api/" in path:
        return "api_service"

    # Data files
    if "/data/" in path:
        return "data"

    if filename.endswith((".csv", ".sql")):
        return "data"

    # Scripts
    if "/scripts/" in path:
        return "data_script"

    # Documentation
    if filename.endswith((".md", ".txt", ".rst")):
        return "documentation"

    # Tests
    if (
        "/test/" in path
        or "/tests/" in path
        or filename.startswith("test_")
        or filename.endswith((
            ".test.js",
            ".spec.js",
            ".test.jsx",
            ".spec.jsx"
        ))
    ):
        return "test"

    # Frontend
    if "/components/" in path or "/pages/" in path:
        return "frontend"

    if path.startswith("src/") or "/src/" in path:
        return "frontend"

    return "utility"


# --------------------------------------------------
# Basic text-based chunking
# Used for documentation and fallback files
# --------------------------------------------------

def chunk_text(text, chunk_size=1500, overlap=200):

    if not text:
        return []

    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than zero")

    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be between 0 and chunk_size")

    chunks = []
    start = 0
    text_length = len(text)

    while start < text_length:

        end = min(start + chunk_size, text_length)

        if end < text_length:

            newline_position = text.rfind(
                "\n",
                start + int(chunk_size * 0.8),
                end
            )

            if newline_position > start:
                end = newline_position

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= text_length:
            break

        # Ensure that the next chunk always makes progress
        next_start = end - overlap

        if next_start <= start:
            next_start = end

        start = next_start

    return chunks


# --------------------------------------------------
# Detect programming structures
# --------------------------------------------------

def detect_code_declaration(line, language):

    line = line.strip()

    if not line:
        return None

    # Python: functions and classes
    if language == "Python":

        match = re.match(
            r"(?:async\s+)?def\s+([A-Za-z_]\w*)\s*\(",
            line
        )

        if match:
            return match.group(1)

        match = re.match(
            r"class\s+([A-Za-z_]\w*)",
            line
        )

        if match:
            return match.group(1)

    # JavaScript, TypeScript and React
    elif language in (
        "JavaScript",
        "JavaScript React",
        "TypeScript",
        "TypeScript React"
    ):

        patterns = [
            r"(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+([A-Za-z_$][\w$]*)",
            r"(?:export\s+)?(?:default\s+)?class\s+([A-Za-z_$][\w$]*)",
            r"(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:function\b|\([^)]*\)\s*=>|[A-Za-z_$][\w$]*\s*=>)",
        ]

        for pattern in patterns:

            match = re.match(pattern, line)

            if match:
                return match.group(1)

    # Java: classes, interfaces, enums and methods
    elif language == "Java":

        match = re.match(
            r"(?:public|private|protected|abstract|final|static|\s)*"
            r"(?:class|interface|enum|record)\s+([A-Za-z_]\w*)",
            line
        )

        if match:
            return match.group(1)

        # Approximate method and constructor detection
        match = re.match(
            r"(?:public|private|protected|static|final|abstract|synchronized|\s)+"
            r"[\w<>\[\], ?]+\s+([A-Za-z_]\w*)\s*\([^;]*\)\s*(?:throws\b.*)?\{?\s*$",
            line
        )

        if match and match.group(1) not in (
            "if", "for", "while", "switch", "catch"
        ):
            return match.group(1)

    return None


# --------------------------------------------------
# Code-aware chunking
# Split code into logical functions/classes/components
# --------------------------------------------------

def chunk_code_aware(text, language, chunk_size=1500, overlap=200):

    lines = text.splitlines()

    if not lines:
        return []

    declarations = []

    for index, line in enumerate(lines):

        name = detect_code_declaration(line, language)

        if name:

            declarations.append({
                "line_index": index,
                "name": name
            })

    # If no structures are detected, use normal chunking
    if not declarations:

        return [
            {
                "function_name": "module",
                "content": chunk
            }
            for chunk in chunk_text(text, chunk_size, overlap)
        ]

    blocks = []

    # Preserve imports, comments and other code before first declaration
    first_declaration = declarations[0]["line_index"]

    if first_declaration > 0:

        preamble = "\n".join(lines[:first_declaration]).strip()

        if preamble:

            blocks.append({
                "function_name": "module",
                "content": preamble
            })

    # Create a block for each detected declaration
    for index, declaration in enumerate(declarations):

        start = declaration["line_index"]

        if index + 1 < len(declarations):
            end = declarations[index + 1]["line_index"]
        else:
            end = len(lines)

        block_content = "\n".join(lines[start:end]).strip()

        if block_content:

            blocks.append({
                "function_name": declaration["name"],
                "content": block_content
            })

    # Split unusually large functions into smaller chunks
    final_chunks = []

    for block in blocks:

        pieces = chunk_text(
            block["content"],
            chunk_size,
            overlap
        )

        for piece in pieces:

            final_chunks.append({
                "function_name": block["function_name"],
                "content": piece
            })

    return final_chunks


# --------------------------------------------------
# Chunk all repository files
# --------------------------------------------------

def chunk_repository_files(files):

    all_chunks = []

    # Handle dictionary format:
    # {"src/App.jsx": "file content"}
    if isinstance(files, dict):

        file_items = files.items()

    # Handle list format
    else:

        file_items = []

        for file in files:

            if isinstance(file, dict):

                file_path = file.get("path") or file.get("file_path")
                content = file.get("content", "")

            else:

                file_path = getattr(file, "path", None)
                content = getattr(file, "content", "")

            file_items.append((file_path, content))

    for file_path, content in file_items:

        if (
            not file_path
            or not isinstance(content, str)
            or not content.strip()
        ):
            continue

        language, file_type = detect_file_type(file_path)

        file_role = detect_file_role(file_path)

        extension = os.path.splitext(file_path)[1].lower()

        # Programming language files use code-aware chunking
        if extension in (
            ".py",
            ".java",
            ".js",
            ".jsx",
            ".ts",
            ".tsx"
        ):

            text_chunks = chunk_code_aware(
                content,
                language
            )

        # Other files use normal text chunking
        else:

            text_chunks = [
                {
                    "function_name": "module",
                    "content": chunk
                }
                for chunk in chunk_text(content)
            ]

        for index, chunk in enumerate(text_chunks):

            all_chunks.append({

                "file_path": file_path,

                "chunk_index": index,

                "function_name": chunk["function_name"],

                "content": chunk["content"],

                "language": language,

                "file_type": file_type,

                "file_role": file_role

            })

    return all_chunks
