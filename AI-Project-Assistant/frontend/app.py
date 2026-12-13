import os
from urllib.parse import urlparse

import requests
import streamlit as st


# --------------------------------------------------
# Configuration
# --------------------------------------------------

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")

st.set_page_config(
    page_title="AI Project Assistant",
    page_icon="AI",
    layout="wide",
    initial_sidebar_state="expanded",
)


# --------------------------------------------------
# Global styling
# --------------------------------------------------

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@500;600;700&display=swap');

    :root {
        --app-bg: #f5f7fb;
        --surface: #ffffff;
        --ink: #172033;
        --muted: #68758b;
        --line: #e7ebf2;
        --accent: #625bf6;
        --accent-soft: #eeedff;
    }

    html, body, [class*="css"] {
        font-family: 'DM Sans', sans-serif;
    }

    .stApp {
        background: var(--app-bg);
        color: var(--ink);
    }

    [data-testid="stHeader"] {
        background: rgba(245, 247, 251, 0.92);
    }

    [data-testid="stSidebar"] {
        background: #111827;
        border-right: 1px solid #263246;
    }

    [data-testid="stSidebar"] * {
        color: #e5eaf3;
    }

    [data-testid="stSidebar"] .stTextInput label,
    [data-testid="stSidebar"] .stRadio label {
        color: #cbd5e1 !important;
    }

    [data-testid="stSidebar"] input {
        background: #1d293b;
        color: #f8fafc;
        border: 1px solid #344258;
    }

    [data-testid="stSidebar"] .stButton button {
        background: #6d65f8;
        color: white;
        border: 0;
        border-radius: 10px;
        font-weight: 600;
    }

    [data-testid="stSidebar"] .stButton button:hover {
        background: #817bff;
        color: white;
        border: 0;
    }

    .brand {
        display: flex;
        align-items: center;
        gap: 12px;
        padding: 8px 0 22px 0;
    }

    .brand-mark {
        display: flex;
        align-items: center;
        justify-content: center;
        width: 42px;
        height: 42px;
        border-radius: 13px;
        background: linear-gradient(135deg, #766eff, #5148d8);
        color: white;
        font-family: 'Space Grotesk', sans-serif;
        font-size: 18px;
        font-weight: 700;
    }

    .brand-name {
        color: #ffffff;
        font-family: 'Space Grotesk', sans-serif;
        font-size: 17px;
        font-weight: 700;
        line-height: 1.2;
    }

    .brand-caption {
        color: #9aa8bd;
        font-size: 11px;
        margin-top: 3px;
    }

    .eyebrow {
        color: var(--accent);
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 1.3px;
        text-transform: uppercase;
        margin-bottom: 8px;
    }

    .page-title {
        color: #172033;
        font-family: 'Space Grotesk', sans-serif;
        font-size: 31px;
        font-weight: 700;
        letter-spacing: -1px;
        line-height: 1.2;
        margin: 0;
    }

    .page-subtitle {
        color: #68758b;
        font-size: 14px;
        margin-top: 8px;
        margin-bottom: 24px;
    }

    .hero {
        background: linear-gradient(120deg, #211d58 0%, #39318e 55%, #655cf3 100%);
        border-radius: 18px;
        padding: 28px 30px;
        color: white;
        margin: 8px 0 24px 0;
        box-shadow: 0 12px 30px rgba(48, 43, 130, 0.14);
    }

    .hero-kicker {
        color: #c9c6ff;
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 1.4px;
        text-transform: uppercase;
    }

    .hero-title {
        color: white;
        font-family: 'Space Grotesk', sans-serif;
        font-size: 25px;
        font-weight: 700;
        margin: 8px 0;
    }

    .hero-copy {
        color: #e2e0ff;
        font-size: 13px;
        max-width: 650px;
        line-height: 1.6;
    }

    .section-heading {
        color: #172033;
        font-family: 'Space Grotesk', sans-serif;
        font-size: 18px;
        font-weight: 700;
        margin: 8px 0 12px 0;
    }

    .feature-card {
        background: white;
        border: 1px solid var(--line);
        border-radius: 15px;
        padding: 18px;
        min-height: 135px;
        box-shadow: 0 3px 12px rgba(25, 38, 66, 0.035);
    }

    .feature-icon {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 34px;
        height: 34px;
        border-radius: 10px;
        background: var(--accent-soft);
        color: var(--accent);
        font-size: 15px;
        font-weight: 700;
        margin-bottom: 12px;
    }

    .feature-title {
        color: #202a3d;
        font-size: 14px;
        font-weight: 700;
        margin-bottom: 5px;
    }

    .feature-copy {
        color: #748096;
        font-size: 12px;
        line-height: 1.5;
    }

    div[data-testid="stMetric"] {
        background: white;
        border: 1px solid var(--line);
        border-radius: 14px;
        padding: 15px 17px;
        box-shadow: 0 3px 12px rgba(25, 38, 66, 0.035);
    }

    div[data-testid="stMetricLabel"] {
        color: #68758b;
    }

    div[data-testid="stMetricValue"] {
        color: #202a3d;
        font-family: 'Space Grotesk', sans-serif;
    }

    .status-pill {
        display: inline-block;
        background: #e8f8ef;
        color: #167545;
        border-radius: 20px;
        padding: 5px 10px;
        font-size: 11px;
        font-weight: 700;
    }

    .empty-state {
        background: white;
        border: 1px dashed #d6dbea;
        border-radius: 16px;
        padding: 30px;
        text-align: center;
        color: #68758b;
    }

    .empty-state-title {
        color: #202a3d;
        font-family: 'Space Grotesk', sans-serif;
        font-size: 18px;
        font-weight: 700;
        margin-bottom: 7px;
    }

    .stButton button, .stDownloadButton button {
        border-radius: 10px;
        font-weight: 600;
    }

    .stChatMessage {
        border: 1px solid #e9edf4;
        border-radius: 14px;
        background: white;
    }

    [data-testid="stChatInput"] {
        border-color: #dfe4ee;
    }

    hr {
        border-color: #e7ebf2;
    }

    footer {
        visibility: hidden;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# --------------------------------------------------
# Session state
# --------------------------------------------------

if "indexed_repository" not in st.session_state:
    st.session_state.indexed_repository = None

if "messages" not in st.session_state:
    st.session_state.messages = []

if "repository_analysis" not in st.session_state:
    st.session_state.repository_analysis = None

if "active_page" not in st.session_state:
    st.session_state.active_page = "Overview"


# --------------------------------------------------
# API helpers (existing backend endpoints)
# --------------------------------------------------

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
        timeout=300,
    )
    response.raise_for_status()
    return response.json()


def ask_project_question(question, repository):
    response = requests.post(
        f"{API_BASE_URL}/search-code",
        json={
            "question": question,
            "repository": repository,
            "top_k": 8,
        },
        timeout=1200,
    )
    response.raise_for_status()
    return response.json()


def render_page_header(eyebrow, title, subtitle):
    st.markdown(
        f"""
        <div class="eyebrow">{eyebrow}</div>
        <h1 class="page-title">{title}</h1>
        <div class="page-subtitle">{subtitle}</div>
        """,
        unsafe_allow_html=True,
    )


def render_sources(sources):
    if sources:
        with st.expander("View source files"):
            for source in sources:
                st.markdown(f"- `{source}`")


# --------------------------------------------------
# Sidebar
# --------------------------------------------------

with st.sidebar:
    st.markdown(
        """
        <div class="brand">
            <div class="brand-mark">AI</div>
            <div>
                <div class="brand-name">Project Assistant</div>
                <div class="brand-caption">Your AI development workspace</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("#### WORKSPACE")

    selected_page = st.radio(
        "Navigation",
        ["Overview", "Project Chat"],
        label_visibility="collapsed",
        index=0 if st.session_state.active_page == "Overview" else 1,
    )
    st.session_state.active_page = selected_page

    st.divider()

    st.markdown("#### REPOSITORY")

    repo_url = st.text_input(
        "GitHub repository URL",
        placeholder="https://github.com/owner/repository",
        help="Paste a public GitHub repository URL to analyze it.",
    )

    if st.button("Analyze repository", use_container_width=True):
        if not repo_url.strip():
            st.error("Enter a GitHub repository URL first.")
        elif not repo_url.startswith(("https://github.com/", "http://github.com/")):
            st.error("Enter a valid GitHub repository URL.")
        else:
            try:
                with st.spinner("Analyzing and indexing repository..."):
                    data = analyze_repository(repo_url)
                    repository_name = (
                        data.get("repository")
                        or extract_repository_name(repo_url)
                    )

                    st.session_state.indexed_repository = repository_name
                    st.session_state.repository_analysis = data
                    st.session_state.messages = []

                st.success("Repository is ready.")
            except requests.exceptions.ConnectionError:
                st.error("Cannot connect to FastAPI. Start the backend first.")
            except requests.exceptions.RequestException as error:
                st.error(f"Repository analysis failed: {error}")
            except Exception as error:
                st.error(f"Unexpected error: {error}")

    if st.session_state.indexed_repository:
        st.divider()
        st.markdown("**ACTIVE PROJECT**")
        st.markdown(
            f'<span class="status-pill">Ready to explore</span>',
            unsafe_allow_html=True,
        )
        st.caption(st.session_state.indexed_repository)
        if st.button("Clear chat history", use_container_width=True):
            st.session_state.messages = []
            st.rerun()
    else:
        st.caption("No repository indexed yet.")


# --------------------------------------------------
# Overview page
# --------------------------------------------------

if st.session_state.active_page == "Overview":
    render_page_header(
        "DEVELOPER WORKSPACE",
        "Project overview",
        "Understand your repository, explore its structure, and ask questions about your code.",
    )

    st.markdown(
        """
        <div class="hero">
            <div class="hero-kicker">AI-powered repository intelligence</div>
            <div class="hero-title">Understand your codebase faster.</div>
            <div class="hero-copy">
                Connect a GitHub repository to analyze its contents, inspect project
                information, and get answers grounded in your source code.
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.session_state.repository_analysis:
        data = st.session_state.repository_analysis

        st.markdown('<div class="section-heading">Repository insights</div>', unsafe_allow_html=True)
        st.caption(f"Active repository: {st.session_state.indexed_repository}")

        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Files downloaded", data.get("files_downloaded", "N/A"))
        with col2:
            st.metric("Total chunks", data.get("total_chunks", "N/A"))
        with col3:
            st.metric("Chunks stored", data.get("chunks_stored", "N/A"))

        st.markdown("")
        left, right = st.columns([1.35, 1])

        with left:
            st.markdown('<div class="section-heading">Project analysis</div>', unsafe_allow_html=True)
            with st.container(border=True):
                project_analysis = data.get("project_analysis", {})
                if project_analysis:
                    st.json(project_analysis)
                else:
                    st.info("No project analysis details were returned.")

        with right:
            st.markdown('<div class="section-heading">Continue exploring</div>', unsafe_allow_html=True)
            with st.container(border=True):
                st.markdown("**Ask questions about your code**")
                st.write("Explore functions, architecture, authentication, databases, and project behaviour.")
                if st.button("Open project chat", type="primary", use_container_width=True):
                    st.session_state.active_page = "Project Chat"
                    st.rerun()
    else:
        st.markdown('<div class="section-heading">What you can do</div>', unsafe_allow_html=True)
        cards = st.columns(3)

        features = [
            ("01", "Analyze a repository", "Index a GitHub project and prepare its code for AI-powered exploration."),
            ("02", "Understand your code", "Ask questions about files, functions, architecture, and implementation."),
            ("03", "Explore with context", "Review answers alongside the source files used to generate them."),
        ]

        for column, feature in zip(cards, features):
            with column:
                st.markdown(
                    f"""
                    <div class="feature-card">
                        <div class="feature-icon">{feature[0]}</div>
                        <div class="feature-title">{feature[1]}</div>
                        <div class="feature-copy">{feature[2]}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        st.markdown("")
        st.info("To begin, paste a GitHub repository URL in the sidebar and select **Analyze repository**.")


# --------------------------------------------------
# Project chat page
# --------------------------------------------------

elif st.session_state.active_page == "Project Chat":
    render_page_header(
        "CODE ASSISTANT",
        "Chat with your project",
        "Ask questions about the indexed repository. Answers are generated using your project code.",
    )

    if not st.session_state.indexed_repository:
        st.markdown(
            """
            <div class="empty-state">
                <div class="empty-state-title">Your workspace is waiting</div>
                Analyze a GitHub repository from the sidebar before starting a conversation.
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        st.markdown(
            f'<span class="status-pill">Connected · {st.session_state.indexed_repository}</span>',
            unsafe_allow_html=True,
        )
        st.markdown("")

        if not st.session_state.messages:
            st.markdown(
                """
                <div class="empty-state">
                    <div class="empty-state-title">What would you like to understand?</div>
                    Ask about the architecture, a specific function, API routes, database logic,
                    authentication, or how different files work together.
                </div>
                """,
                unsafe_allow_html=True,
            )

        for message in st.session_state.messages:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])
                render_sources(message.get("sources", []))

        question = st.chat_input("Ask a question about your repository...")

        if question:
            repository = st.session_state.indexed_repository
            st.session_state.messages.append({
                "role": "user",
                "content": question,
            })

            with st.chat_message("user"):
                st.markdown(question)

            with st.chat_message("assistant"):
                with st.spinner("Searching your code and preparing an answer..."):
                    try:
                        result = ask_project_question(question, repository)
                        answer = result.get("answer", "No answer was generated.")
                        sources = result.get("sources", [])

                        st.markdown(answer)
                        render_sources(sources)

                        st.session_state.messages.append({
                            "role": "assistant",
                            "content": answer,
                            "sources": sources,
                        })
                    except requests.exceptions.ConnectionError:
                        error_message = (
                            "Cannot connect to the backend. Check whether FastAPI is running."
                        )
                        st.error(error_message)
                        st.session_state.messages.append({
                            "role": "assistant",
                            "content": error_message,
                        })
                    except requests.exceptions.RequestException as error:
                        error_message = f"Request failed: {error}"
                        st.error(error_message)
                        st.session_state.messages.append({
                            "role": "assistant",
                            "content": error_message,
                        })
                    except Exception as error:
                        error_message = f"Unexpected error: {error}"
                        st.error(error_message)
                        st.session_state.messages.append({
                            "role": "assistant",
                            "content": error_message,
                        })
