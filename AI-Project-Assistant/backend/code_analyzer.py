
from collections import Counter
from pathlib import PurePosixPath

import json


LANGUAGE_MAP = {
    ".py": "Python",
    ".java": "Java",
    ".js": "JavaScript",
    ".jsx": "JavaScript (React)",
    ".ts": "TypeScript",
    ".tsx": "TypeScript (React)",
    ".html": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".php": "PHP",
    ".cpp": "C++",
    ".c": "C",
    ".cs": "C#",
    ".go": "Go",
    ".rs": "Rust",
    ".dart": "Dart",
    ".kt": "Kotlin",
    ".swift": "Swift",
    ".sql": "SQL"
}


def analyze_project(files):

    language_count = Counter()
    frameworks = set()
    important_files = []
    directories = set()

    # Analyze file paths
    for path in files:

        file_path = PurePosixPath(path)

        extension = file_path.suffix.lower()

        if extension in LANGUAGE_MAP:
            language_count[LANGUAGE_MAP[extension]] += 1

        if len(file_path.parts) > 1:
            directories.add(file_path.parts[0])

        filename = file_path.name.lower()

        if filename in {
            "package.json",
            "requirements.txt",
            "pom.xml",
            "build.gradle",
            "pubspec.yaml",
            "dockerfile",
            "readme.md"
        }:
            important_files.append(path)

    # Analyze package.json
    for path, content in files.items():

        filename = PurePosixPath(path).name.lower()

        if filename == "package.json":
            try:
                data = json.loads(content)

                dependencies = {
                    **data.get("dependencies", {}),
                    **data.get("devDependencies", {})
                }

                known_frameworks = {
                    "react": "React",
                    "next": "Next.js",
                    "express": "Express.js",
                    "mongoose": "Mongoose",
                    "vue": "Vue.js",
                    "angular": "Angular",
                    "react-native": "React Native"
                }

                for package, framework in known_frameworks.items():
                    if package in dependencies:
                        frameworks.add(framework)

            except (json.JSONDecodeError, TypeError):
                pass

        # Analyze Python dependencies
        if filename == "requirements.txt":
            content_lower = content.lower()

            python_frameworks = {
                "fastapi": "FastAPI",
                "django": "Django",
                "flask": "Flask",
                "streamlit": "Streamlit",
                "pandas": "Pandas",
                "numpy": "NumPy"
            }

            for package, framework in python_frameworks.items():
                if package in content_lower:
                    frameworks.add(framework)

    # Detect project type
    if "React" in frameworks or "Next.js" in frameworks:
        project_type = "JavaScript/React Application"

    elif "Express.js" in frameworks:
        project_type = "Node.js Backend Application"

    elif "FastAPI" in frameworks or "Django" in frameworks:
        project_type = "Python Backend Application"

    elif "React Native" in frameworks:
        project_type = "React Native Mobile Application"

    elif "Spring Boot" in frameworks:
        project_type = "Spring Boot Application"

    else:
        project_type = "General Software Application"

    # Identify possible entry points
    entry_points = []

    entry_names = {
        "main.py",
        "app.py",
        "server.js",
        "index.js",
        "index.jsx",
        "main.java",
        "manage.py",
        "app.js"
    }

    for path in files:
        if PurePosixPath(path).name.lower() in entry_names:
            entry_points.append(path)

    return {
        "project_type": project_type,
        "languages": dict(language_count.most_common()),
        "frameworks": sorted(frameworks),
        "directories": sorted(directories),
        "important_files": important_files,
        "entry_points": entry_points,
        "total_analyzed_files": len(files)
    }
