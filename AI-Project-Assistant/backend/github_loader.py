
import os
import base64
import copy
import requests
from threading import RLock

from cachetools import TTLCache
from backend.repository_cache import (
    load_repository_snapshot,
    store_repository_snapshot,
)

from urllib.parse import urlparse, quote


# -----------------------------------------
# GitHub configuration
# -----------------------------------------

GITHUB_API = "https://api.github.com"
GITHUB_RAW = "https://raw.githubusercontent.com"

MAX_FILES = 200
MAX_FILE_SIZE = 200_000
MAX_DATA_FILE_SIZE = 50_000

# Cache downloaded repository contents for 30 minutes.
# A fresh commit SHA check ensures changed repositories are downloaded again.
repository_cache = TTLCache(maxsize=20, ttl=1800)
repository_cache_lock = RLock()

# Optional GitHub token for higher API rate limits
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")


# -----------------------------------------
# Supported file extensions
# -----------------------------------------

SUPPORTED_EXTENSIONS = {
    ".py", ".java", ".js", ".jsx", ".ts", ".tsx",
    ".html", ".css", ".scss", ".json", ".xml",
    ".md", ".txt", ".sql", ".php", ".cpp", ".c",
    ".h", ".cs", ".go", ".rs", ".dart", ".kt",
    ".swift", ".yaml", ".yml", ".toml"
}


# -----------------------------------------
# Ignored directories and files
# -----------------------------------------

IGNORED_DIRS = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "__pycache__",
    "dist",
    "build",
    "chroma_db",
    ".next",
    "coverage"
}

IGNORED_FILES = {
    ".env",
    ".env.local",
    ".env.production",
    "id_rsa",
    "id_ed25519",
    "books-with-covers.json"
}

IGNORED_DATA_DIRS = {
    "data",
    "dataset",
    "datasets"
}


# -----------------------------------------
# HTTP headers
# -----------------------------------------

def get_github_headers():

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "AI-Project-Assistant",
        "X-GitHub-Api-Version": "2022-11-28"
    }

    if GITHUB_TOKEN:
        headers["Authorization"] = f"Bearer {GITHUB_TOKEN}"

    return headers


# -----------------------------------------
# 1. Extract owner and repository name
# -----------------------------------------

def parse_github_url(repo_url):

    parsed = urlparse(repo_url.strip())

    if (
        parsed.scheme != "https"
        or parsed.hostname not in {"github.com", "www.github.com"}
    ):
        raise ValueError(
            "Please provide a valid HTTPS GitHub URL."
        )

    parts = [
        part for part in parsed.path.strip("/").split("/") if part
    ]

    if len(parts) != 2:
        raise ValueError(
            "Use format: https://github.com/owner/repository"
        )

    owner, repo = parts

    if repo.endswith(".git"):
        repo = repo[:-4]

    return owner, repo


# -----------------------------------------
# 2. Check file eligibility
# -----------------------------------------

def should_process_file(path, size):

    parts = path.split("/")
    filename = parts[-1].lower()

    # Ignore files that exceed maximum size
    if size > MAX_FILE_SIZE:
        return False

    # Ignore unnecessary directories
    if any(
        part.lower() in IGNORED_DIRS
        for part in parts
    ):
        return False

    # Ignore sensitive files
    if filename in IGNORED_FILES:
        return False

    if filename.startswith(".env"):
        return False

    if filename.endswith(
        (".pem", ".key", ".p12", ".pfx")
    ):
        return False

    # Ignore large data files in data directories
    extension = (
        "." + filename.rsplit(".", 1)[-1]
        if "." in filename else ""
    )

    if (
        extension in {".json", ".csv"}
        and size > MAX_DATA_FILE_SIZE
        and any(
            part.lower() in IGNORED_DATA_DIRS
            for part in parts[:-1]
        )
    ):
        return False

    # Check supported extensions
    if extension in SUPPORTED_EXTENSIONS:
        return True

    # Support important configuration files
    return filename in {
        "dockerfile",
        "makefile",
        "gitignore",
        "requirements.txt",
        "procfile"
    }


# -----------------------------------------
# 3. Download using raw GitHub URL
# -----------------------------------------

def download_raw_file(owner, repo, branch, path):

    raw_url = (
        f"{GITHUB_RAW}/{owner}/{repo}/"
        f"{quote(branch, safe='/')}/"
        f"{quote(path, safe='/')}"
    )

    headers = {
        "User-Agent": "AI-Project-Assistant",
        "Accept": "*/*"
    }

    # stream=False: read the complete response normally
    response = requests.get(
        raw_url,
        headers=headers,
        timeout=(10, 60),
        stream=False
    )

    response.raise_for_status()

    return response.content


# -----------------------------------------
# 4. Fallback: Download using GitHub API
# -----------------------------------------

def download_using_github_api(
    owner,
    repo,
    branch,
    path,
    headers
):

    encoded_path = quote(path, safe="/")

    api_url = (
        f"{GITHUB_API}/repos/{owner}/{repo}/contents/"
        f"{encoded_path}"
    )

    response = requests.get(
        api_url,
        headers=headers,
        params={"ref": branch},
        timeout=(10, 60)
    )

    response.raise_for_status()

    file_data = response.json()

    if file_data.get("encoding") != "base64":
        raise ValueError(
            "GitHub API did not return base64 file content."
        )

    content = file_data.get("content", "")

    return base64.b64decode(content)


# -----------------------------------------
# 5. Download a file with fallback
# -----------------------------------------

def download_repository_file(
    owner,
    repo,
    branch,
    path,
    headers
):

    try:

        # First attempt: Raw GitHub
        return download_raw_file(
            owner,
            repo,
            branch,
            path
        )

    except requests.exceptions.RequestException as raw_error:

        print(
            f"Raw download failed for {path}. "
            "Trying GitHub API fallback..."
        )

        try:

            # Second attempt: GitHub Contents API
            return download_using_github_api(
                owner,
                repo,
                branch,
                path,
                headers
            )

        except Exception as api_error:

            raise RuntimeError(
                f"Raw download failed: {raw_error}. "
                f"GitHub API fallback failed: {api_error}"
            ) from api_error


# -----------------------------------------
# 6. Load GitHub repository
# -----------------------------------------

def load_github_repository(repo_url):

    owner, repo = parse_github_url(repo_url)

    headers = get_github_headers()

    # Get repository information
    repo_response = requests.get(
        f"{GITHUB_API}/repos/{owner}/{repo}",
        headers=headers,
        timeout=30
    )

    if repo_response.status_code == 404:
        raise ValueError(
            "Repository not found or not publicly accessible."
        )

    repo_response.raise_for_status()

    repo_info = repo_response.json()
    branch = repo_info["default_branch"]

    print(f"Loading repository: {owner}/{repo}")
    print(f"Default branch: {branch}")

    # Get the repository tree once. Its SHA changes when the tree content
    # changes, so it can safely identify the cached repository snapshot.
    tree_url = (
        f"{GITHUB_API}/repos/{owner}/{repo}/git/trees/"
        f"{quote(branch, safe='')}?recursive=1"
    )

    tree_response = requests.get(
        tree_url,
        headers=headers,
        timeout=60
    )

    tree_response.raise_for_status()

    tree_data = tree_response.json()

    if tree_data.get("truncated"):
        raise ValueError(
            "Repository tree is too large or truncated."
        )

    tree_sha = tree_data["sha"]
    cache_key = (owner.lower(), repo.lower(), branch, tree_sha)

    with repository_cache_lock:
        cached_result = repository_cache.get(cache_key)

    if cached_result is not None:
        print("REPOSITORY CACHE: HIT (MEMORY)")
        cached_result = copy.deepcopy(cached_result)
        cached_result["cache_hit"] = True
        return cached_result

    # Check SQLite only after obtaining the latest tree SHA from GitHub.
    # This prevents reuse when the repository has changed.
    cached_result = load_repository_snapshot(
        f"{owner}/{repo}",
        branch,
        tree_sha,
    )

    if cached_result is not None:
        print("REPOSITORY CACHE: HIT (SQLITE)")
        cached_result["cache_hit"] = True

        with repository_cache_lock:
            repository_cache[cache_key] = copy.deepcopy(cached_result)

        return cached_result

    print("REPOSITORY CACHE: MISS")

    files = {}
    skipped = 0
    download_failures = []
    total_files_found = 0

    # Download supported files
    for item in tree_data.get("tree", []):

        if item.get("type") != "blob":
            continue

        total_files_found += 1

        path = item["path"]
        size = item.get("size", 0)

        # Check whether file should be processed
        if not should_process_file(path, size):
            skipped += 1
            continue

        # Stop after maximum number of files
        if len(files) >= MAX_FILES:
            break

        print(f"Downloading: {path}")

        try:

            # Download with fallback
            content_bytes = download_repository_file(
                owner,
                repo,
                branch,
                path,
                headers
            )

            # Enforce actual content size
            if len(content_bytes) > MAX_FILE_SIZE:
                skipped += 1
                continue

            # Decode file content
            content = content_bytes.decode("utf-8-sig")

            # Save file
            files[path] = content

        except UnicodeDecodeError:

            print(f"Skipping non-text file: {path}")
            skipped += 1

        except Exception as error:

            print(f"Skipping failed file: {path}")
            print(f"Reason: {error}")

            skipped += 1

            if len(download_failures) < 10:
                download_failures.append({
                    "file": path,
                    "error": str(error)[:300]
                })

            # Continue downloading the remaining files
            continue

    # Check whether any files were successfully downloaded
    if not files:
        raise ValueError(
            "No supported files could be downloaded "
            "from this repository."
        )

    print("\nRepository loading completed.")
    print(f"Files found: {total_files_found}")
    print(f"Files downloaded: {len(files)}")
    print(f"Files skipped: {skipped}")

    # Return repository details
    result = {
        "repository": f"{owner}/{repo}",
        "description": repo_info.get("description"),
        "default_branch": branch,
        "tree_sha": tree_sha,
        "total_files_found": total_files_found,
        "files_downloaded": len(files),
        "files_skipped": skipped,
        "download_failures": download_failures,
        "files": files,
        "cache_hit": False
    }

    with repository_cache_lock:
        repository_cache[cache_key] = copy.deepcopy(result)

    store_repository_snapshot(
        result["repository"],
        branch,
        tree_sha,
        result,
    )

    return result
