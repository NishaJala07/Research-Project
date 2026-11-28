
import streamlit as st
import requests
from urllib.parse import urlparse

# -------------------------------
# Configuration
# -------------------------------

API_BASE_URL = "http://127.0.0.1:8000"

st.set_page_config(
    page_title="AI Project Assistant",
    page_icon="🤖",
    layout="wide"
)


# -------------------------------
# Session State
# -------------------------------

if "indexed_repository" not in st.session_state:
    st.session_state.indexed_repository = None

if "messages" not in st.session_state:
    st.session_state.messages = []

if "repository_analysis" not in st.session_state:
    st.session_state.repository_analysis = None


# -------------------------------
# Helper Functions
# -------------------------------

def extract_repository_name(repo_url):
    parsed_url = urlparse(repo_url)
    parts = parsed_url.path.strip("/").split("/")

    if len(parts) >= 2:
        return f"{parts[0]}/{parts[1]}"

    return None


def analyze_repository(repo_url):

    response = requests.post(
        f"{API_BASE_URL}/analyze-repo",
        json={"repo_url": repo_url},
        timeout=300
    )

    response.raise_for_status()
    return response.json()


def ask_project_question(question, repository):

    response = requests.post(
        f"{API_BASE_URL}/search-code",
        json={
            "question": question,
            "repository": repository,
            "top_k": 8
        },
        timeout=1200
    )

    response.raise_for_status()
    return response.json()


# -------------------------------
# Application Header
# -------------------------------

st.title("🤖 AI Project Assistant")

st.write(
    "Understand your GitHub projects using AI. "
    "Ask questions about code, architecture, "
    "authentication, databases and project functionality."
)

st.divider()


# -------------------------------
# Sidebar - Repository Indexing
# -------------------------------

with st.sidebar:

    st.header("📂 Repository")

    repo_url = st.text_input(
        "GitHub Repository URL",
        placeholder="https://github.com/username/repository"
    )

    if st.button("Index Repository", use_container_width=True):

        if not repo_url.strip():
            st.error("Please enter a GitHub repository URL.")

        elif not repo_url.startswith(
            ("https://github.com/", "http://github.com/")
        ):
            st.error("Please enter a valid GitHub repository URL.")

        else:
            try:
                with st.spinner(
                    "Analyzing and indexing repository..."
                ):

                    data = analyze_repository(repo_url)

                    repository_name = (
                        data.get("repository")
                        or extract_repository_name(repo_url)
                    )

                    st.session_state.indexed_repository = (
                        repository_name
                    )

                    st.session_state.repository_analysis = data
                    st.session_state.messages = []

                st.success("Repository indexed successfully!")

            except requests.exceptions.ConnectionError:
                st.error(
                    "Cannot connect to FastAPI. "
                    "Start the backend first."
                )

            except requests.exceptions.RequestException as error:
                st.error(f"Repository indexing failed: {error}")

            except Exception as error:
                st.error(f"Unexpected error: {error}")

    st.divider()

    if st.session_state.indexed_repository:

        st.success("Repository Ready")

        st.write(
            f"**Repository:** "
            f"{st.session_state.indexed_repository}"
        )

    else:
        st.info("Index a repository to start asking questions.")


# -------------------------------
# Repository Analysis
# -------------------------------

if st.session_state.repository_analysis:

    data = st.session_state.repository_analysis

    st.subheader("📊 Repository Analysis")

    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric(
            "Files Downloaded",
            data.get("files_downloaded", "N/A")
        )

    with col2:
        st.metric(
            "Total Chunks",
            data.get("total_chunks", "N/A")
        )

    with col3:
        st.metric(
            "Chunks Stored",
            data.get("chunks_stored", "N/A")
        )

    with st.expander("View Project Analysis"):

        st.json(data.get("project_analysis", {}))

    st.divider()


# -------------------------------
# Chat Interface
# -------------------------------

st.subheader("💬 Ask Your Project")

# Display previous messages
for message in st.session_state.messages:

    with st.chat_message(message["role"]):

        st.markdown(message["content"])

        if message.get("sources"):

            with st.expander("View Source Files"):

                for source in message["sources"]:
                    st.write(f"📄 {source}")


# Question input
question = st.chat_input(
    "Ask something about your project...",
    disabled=not bool(st.session_state.indexed_repository)
)


if question:

    repository = st.session_state.indexed_repository

    # Display user question
    st.session_state.messages.append({
        "role": "user",
        "content": question
    })

    with st.chat_message("user"):
        st.markdown(question)

    # Generate answer
    with st.chat_message("assistant"):

        with st.spinner("Searching project code and generating answer..."):

            try:

                result = ask_project_question(
                    question,
                    repository
                )

                answer = result.get(
                    "answer",
                    "No answer was generated."
                )

                sources = result.get("sources", [])

                st.markdown(answer)

                if sources:

                    with st.expander("View Source Files"):

                        for source in sources:
                            st.write(f"📄 {source}")

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": answer,
                    "sources": sources
                })

            except requests.exceptions.ConnectionError:

                error_message = (
                    "Cannot connect to the backend. "
                    "Please check whether FastAPI is running."
                )

                st.error(error_message)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": error_message
                })

            except requests.exceptions.RequestException as error:

                error_message = f"Request failed: {error}"

                st.error(error_message)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": error_message
                })

            except Exception as error:

                error_message = f"Unexpected error: {error}"

                st.error(error_message)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": error_message
                })
