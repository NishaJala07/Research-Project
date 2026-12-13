import os
import time
from urllib.parse import quote, urlparse

import requests
import streamlit as st


# --------------------------------------------------
# Configuration
# --------------------------------------------------

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")

PAGE_OVERVIEW = "Overview"
PAGE_CHAT = "Project chat"

SUGGESTED_QUESTIONS = [
    "What does this project do?",
    "How is the code structured?",
    "Which API routes are defined?",
    "How is the database used?",
]

st.set_page_config(
    page_title="Project Assistant",
    page_icon="💻",
    layout="wide",
    initial_sidebar_state="expanded",
)


# --------------------------------------------------
# Styling
# --------------------------------------------------
# Dark is the default. The palette follows the theme chosen in Streamlit's
# menu (Settings > Theme), so the whole page changes, not just the widgets.

PALETTES = {
    "dark": {
        "--paper": "#1f1e1d",
        "--sidebar": "#181716",
        "--surface": "#2a2927",
        "--ink": "#faf9f5",
        "--muted": "#b0aea5",
        "--line": "#3a3835",
        "--line-strong": "#4a4845",
        "--accent": "#34b3a0",
        "--accent-strong": "#0f766e",
        "--accent-hover": "#0b5f58",
        "--accent-tint": "rgba(52, 179, 160, 0.16)",
        "--code-bg": "#181716",
        "--danger": "#e5645a",
    },
    "light": {
        "--paper": "#faf9f5",
        "--sidebar": "#f0eee6",
        "--surface": "#ffffff",
        "--ink": "#1f1e1d",
        "--muted": "#5e5d59",
        "--line": "#e3e0d5",
        "--line-strong": "#cfccc0",
        "--accent": "#0f766e",
        "--accent-strong": "#0f766e",
        "--accent-hover": "#0b5f58",
        "--accent-tint": "rgba(15, 118, 110, 0.12)",
        "--code-bg": "#f0eee6",
        "--danger": "#b42318",
    },
}


def current_theme():
    """Return 'light' or 'dark'. Falls back to dark when the theme is unknown."""
    try:
        theme_type = st.context.theme.type
    except Exception:
        theme_type = None
    return theme_type if theme_type in PALETTES else "dark"


def inject_palette():
    theme = current_theme()
    variables = " ".join(f"{name}: {value};" for name, value in PALETTES[theme].items())
    st.markdown(
        f"<style>:root {{ {variables} color-scheme: {theme}; }}</style>",
        unsafe_allow_html=True,
    )


inject_palette()

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&family=Source+Serif+4:wght@400;500;600&display=swap');


    /* Fonts: applied to containers and text elements only, so icon fonts keep working */
    [data-testid="stAppViewContainer"],
    [data-testid="stSidebar"],
    .stMarkdown, .stMarkdown p, .stCaption,
    button, input, textarea, label {
        font-family: 'IBM Plex Sans', -apple-system, 'Segoe UI', sans-serif;
    }

    code, pre, .mono {
        font-family: 'IBM Plex Mono', ui-monospace, 'SFMono-Regular', Menlo, monospace;
    }

    .stApp { background: var(--paper); color: var(--ink); }

    [data-testid="stHeader"] { background: transparent; }
    [data-testid="stAppDeployButton"], .stDeployButton { display: none; }
    footer { visibility: hidden; }

    .block-container {
        padding-top: 2.4rem;
        padding-bottom: 3rem;
        max-width: 1100px;
    }

    /* Sidebar */
    [data-testid="stSidebar"] {
        background: var(--sidebar);
        border-right: 1px solid var(--line);
    }

    .brand { display: flex; align-items: center; gap: 12px; padding: 4px 0 18px 0; }
    .brand-mark {
        width: 36px; height: 36px; border-radius: 9px;
        background: var(--accent); color: #fff;
        display: flex; align-items: center; justify-content: center;
        font-weight: 600; font-size: 14px; letter-spacing: 0.3px;
    }
    .brand-name { font-weight: 600; font-size: 15px; color: var(--ink); line-height: 1.25; }
    .brand-caption { font-size: 12px; color: var(--muted); line-height: 1.3; }

    .side-label {
        font-size: 13px; font-weight: 600; color: var(--ink);
        margin: 4px 0 6px 0;
    }

    /* Page header */
    .page-title {
        font-family: 'Source Serif 4', Georgia, serif;
        font-size: 32px; font-weight: 500; letter-spacing: -0.3px;
        color: var(--ink); margin: 0 0 6px 0; line-height: 1.25;
    }
    .page-subtitle {
        font-size: 15px; color: var(--muted); margin: 0 0 22px 0;
        max-width: 640px; line-height: 1.55;
    }

    .section-title {
        font-size: 17px; font-weight: 600; color: var(--ink);
        margin: 22px 0 12px 0;
    }

    /* Repository chip and status */
    .chip {
        display: inline-block; background: var(--accent-tint); color: var(--accent);
        border-radius: 6px; padding: 3px 9px; font-size: 13px; font-weight: 500;
        font-family: 'IBM Plex Mono', ui-monospace, monospace;
        word-break: break-all;
    }
    .status { display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--muted); }
    .dot { width: 8px; height: 8px; border-radius: 50%; display: inline-block; }
    .dot-on { background: #1a9d5a; }
    .dot-off { background: var(--danger); }

    /* Steps (an actual sequence) */
    .step-title { font-weight: 600; font-size: 15px; color: var(--ink); margin-bottom: 4px; }
    .step-copy { font-size: 13.5px; color: var(--muted); line-height: 1.55; }
    .step-index {
        display: inline-flex; align-items: center; justify-content: center;
        width: 24px; height: 24px; border-radius: 50%;
        background: var(--accent-tint); color: var(--accent);
        font-size: 12px; font-weight: 600; margin-bottom: 10px;
    }

    /* Empty state */
    .empty-state {
        background: var(--surface); border: 1px dashed var(--line-strong); border-radius: 12px;
        padding: 28px 24px; text-align: center; margin-bottom: 18px;
    }
    .empty-title { font-weight: 600; font-size: 16px; color: var(--ink); margin-bottom: 6px; }
    .empty-copy { font-size: 14px; color: var(--muted); max-width: 520px; margin: 0 auto; line-height: 1.55; }

    /* Metrics */
    div[data-testid="stMetric"] {
        background: var(--surface); border: 1px solid var(--line);
        border-radius: 10px; padding: 14px 16px;
    }
    div[data-testid="stMetricLabel"] p { color: var(--muted); font-size: 13px; }
    div[data-testid="stMetricValue"] { color: var(--ink); font-weight: 600; }

    /* Bordered containers */
    div[data-testid="stVerticalBlockBorderWrapper"] {
        background: var(--surface); border-color: var(--line); border-radius: 12px;
    }

    /* Tabs */
    button[data-baseweb="tab"] { font-weight: 500; }

    /* Chat */
    .stChatMessage {
        background: var(--surface); border: 1px solid var(--line);
        border-radius: 12px; padding: 14px 16px;
    }
    [data-testid="stChatInput"] { border-radius: 12px; }

    /* Buttons */
    .stButton button, .stDownloadButton button {
        border-radius: 8px; font-weight: 500; border: 1px solid var(--line);
        transition: border-color 0.15s ease, background 0.15s ease;
    }
    .stButton button:hover, .stDownloadButton button:hover {
        border-color: var(--accent); color: var(--accent);
    }
    .stButton button[kind="primary"],
    .stButton button[data-testid="stBaseButton-primary"] {
        background: var(--accent-strong); color: #fff; border-color: var(--accent-strong);
    }
    .stButton button[kind="primary"]:hover,
    .stButton button[data-testid="stBaseButton-primary"]:hover {
        background: var(--accent-hover); border-color: var(--accent-hover); color: #fff;
    }

    .step-card {
        background: var(--surface); border: 1px solid var(--line);
        border-radius: 12px; padding: 20px; min-height: 170px;
    }
    .status-url {
        font-size: 12px; color: var(--muted); margin: 3px 0 0 16px;
        font-family: 'IBM Plex Mono', ui-monospace, monospace;
    }

    /* Theme hardening: keeps widgets on the dark palette even without .streamlit/config.toml */

    [data-testid="stSidebarUserContent"] { padding-top: 0.5rem; }
    [data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: 0.6rem; }

    [data-testid="stMarkdownContainer"] p,
    [data-testid="stMarkdownContainer"] li,
    [data-testid="stMarkdownContainer"] strong,
    [data-testid="stRadio"] label,
    [data-testid="stRadio"] label p,
    [data-testid="stWidgetLabel"] p,
    [data-testid="stExpander"] summary,
    [data-testid="stExpander"] summary p,
    [data-testid="stMetricValue"],
    [data-testid="stMetricValue"] div { color: var(--ink) !important; }

    [data-testid="stCaptionContainer"],
    [data-testid="stCaptionContainer"] p,
    [data-testid="stMetricLabel"] p { color: var(--muted) !important; }

    [data-baseweb="input"], [data-baseweb="base-input"],
    [data-baseweb="textarea"], [data-baseweb="select"] > div {
        background: var(--surface) !important; border-color: var(--line) !important;
    }
    [data-baseweb="input"] input, [data-baseweb="select"] div, textarea {
        color: var(--ink) !important; -webkit-text-fill-color: var(--ink);
    }
    input::placeholder, textarea::placeholder {
        color: var(--muted) !important; -webkit-text-fill-color: var(--muted);
    }
    [data-baseweb="popover"] [role="listbox"], [data-baseweb="menu"] { background: var(--surface) !important; }
    [data-baseweb="popover"] li { color: var(--ink) !important; }

    [data-testid="stBottom"], [data-testid="stBottom"] > div { background: var(--paper) !important; }
    [data-testid="stChatInput"] > div { background: var(--surface); border: 1px solid var(--line); }

    [data-testid="stExpander"] details {
        background: var(--surface); border: 1px solid var(--line); border-radius: 10px;
    }

    button[data-baseweb="tab"] p { color: var(--muted) !important; }
    button[data-baseweb="tab"][aria-selected="true"] p { color: var(--accent) !important; }

    .stButton button, .stDownloadButton button { background: var(--surface); color: var(--ink); }
    code { background: var(--code-bg); color: var(--ink); }

    hr { border-color: var(--line); }

    @media (prefers-reduced-motion: reduce) {
        * { transition: none !important; animation: none !important; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# --------------------------------------------------
# Session state
# --------------------------------------------------
# repositories maps "owner/repo" to:
#   {"url": str, "analysis": dict, "messages": list}

DEFAULTS = {
    "repositories": {},
    "active_repository": None,
    "active_page": PAGE_OVERVIEW,
    "pending_question": None,
}

for key, value in DEFAULTS.items():
    if key not in st.session_state:
        st.session_state[key] = value


def get_active_repository():
    return st.session_state.repositories.get(st.session_state.active_repository)


def go_to_chat():
    st.session_state.active_page = PAGE_CHAT


def switch_repository():
    st.session_state.active_repository = st.session_state.repository_picker


def clear_chat():
    repository = get_active_repository()
    if repository:
        repository["messages"] = []
        st.toast("Chat cleared")


def queue_question(question):
    st.session_state.pending_question = question


# --------------------------------------------------
# Backend helpers
# --------------------------------------------------

@st.cache_data(ttl=15, show_spinner=False)
def backend_is_online():
    try:
        response = requests.get(f"{API_BASE_URL}/openapi.json", timeout=2)
        return response.status_code < 500
    except requests.exceptions.RequestException:
        return False


def normalize_repository_url(raw_url):
    """Return (clean_url, 'owner/repo') for a GitHub URL, or (None, None)."""
    parsed = urlparse(raw_url.strip())

    if parsed.scheme not in ("http", "https"):
        return None, None
    if parsed.netloc.lower() not in ("github.com", "www.github.com"):
        return None, None

    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) < 2:
        return None, None

    owner = parts[0]
    repo = parts[1][:-4] if parts[1].endswith(".git") else parts[1]
    if not owner or not repo:
        return None, None

    return f"https://github.com/{owner}/{repo}", f"{owner}/{repo}"


@st.cache_data(ttl=3600, show_spinner=False)
def analyze_repository_cached(repo_url, nonce=0):
    """Cached for an hour per URL. Pass a new nonce to force a fresh analysis."""
    response = requests.post(
        f"{API_BASE_URL}/analyze-repo",
        json={"repo_url": repo_url},
        timeout=900,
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


def describe_error(error):
    """Turn a request exception into a message that says what to do next."""
    if isinstance(error, requests.exceptions.ConnectionError):
        return f"Can't reach the backend at {API_BASE_URL}. Start the FastAPI server and try again."
    if isinstance(error, requests.exceptions.Timeout):
        return "The backend took too long to respond. Try again, or ask a narrower question."
    if isinstance(error, requests.exceptions.HTTPError) and error.response is not None:
        try:
            detail = error.response.json().get("detail")
        except ValueError:
            detail = None
        status = error.response.status_code
        return f"The backend returned an error ({status}): {detail or error.response.reason}"
    return f"Something went wrong: {error}"


def run_analysis(clean_url, fallback_name, force=False):
    """Analyze a repository and store it. Call inside the sidebar context."""
    try:
        with st.spinner("Analyzing and indexing repository. This can take a few minutes."):
            data = analyze_repository_cached(clean_url, time.time() if force else 0)
    except requests.exceptions.RequestException as error:
        st.error(describe_error(error))
        return
    except Exception as error:
        st.error(f"Unexpected error: {error}")
        return

    name = data.get("repository") or fallback_name
    existing = st.session_state.repositories.get(name)

    st.session_state.repositories[name] = {
        "url": clean_url,
        "analysis": data,
        "messages": existing["messages"] if existing else [],
    }
    st.session_state.active_repository = name
    st.toast(f"{name} is ready")


# --------------------------------------------------
# UI helpers
# --------------------------------------------------

def render_page_header(title, subtitle):
    st.markdown(
        f"""
        <div class="page-title">{title}</div>
        <div class="page-subtitle">{subtitle}</div>
        """,
        unsafe_allow_html=True,
    )


def render_section_title(text):
    st.markdown(f'<div class="section-title">{text}</div>', unsafe_allow_html=True)


def source_link(source, base_url):
    """Build a GitHub URL for a source path returned by the backend."""
    path = str(source).strip()

    if path.startswith(("http://", "https://")):
        return path

    while path.startswith("./"):
        path = path[2:]
    path = path.lstrip("/")

    return f"{base_url}/blob/HEAD/{quote(path, safe='/')}"


def render_sources(sources, base_url):
    if not sources:
        return
    unique_sources = list(dict.fromkeys(sources))
    with st.expander(f"Source files ({len(unique_sources)})"):
        for source in unique_sources:
            st.markdown(f"- [`{source}`]({source_link(source, base_url)})")


def format_label(key):
    return str(key).replace("_", " ").strip().capitalize()


def is_empty(value):
    return value is None or value == "" or value == [] or value == {}


def render_value(value, depth=0):
    """Render nested analysis data as readable text instead of raw JSON."""
    if isinstance(value, dict):
        for key, item in value.items():
            if is_empty(item):
                continue
            label = format_label(key)
            if isinstance(item, (dict, list)):
                st.markdown(f"**{label}**")
                render_value(item, depth + 1)
            else:
                st.markdown(f"**{label}**  \n{item}")
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, (dict, list)):
                render_value(item, depth + 1)
                st.divider()
            else:
                st.markdown(f"- {item}")
    else:
        st.write(value)


def format_count(value):
    return f"{value:,}" if isinstance(value, int) else (value if value is not None else "N/A")


def build_transcript(name, repository):
    lines = [f"# Chat about {name}", ""]
    for message in repository["messages"]:
        speaker = "You" if message["role"] == "user" else "Assistant"
        lines.append(f"**{speaker}**")
        lines.append("")
        lines.append(message["content"])
        sources = message.get("sources") or []
        if sources:
            lines.append("")
            lines.append("Sources:")
            lines.extend(
                f"- [`{source}`]({source_link(source, repository['url'])})"
                for source in dict.fromkeys(sources)
            )
        lines.append("")
    return "\n".join(lines)


# --------------------------------------------------
# Sidebar
# --------------------------------------------------

with st.sidebar:
    st.markdown(
        """
        <div class="brand">
            <div class="brand-mark">PA</div>
            <div>
                <div class="brand-name">Project Assistant</div>
                <div class="brand-caption">Ask questions about any GitHub repository</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.radio(
        "Navigation",
        [PAGE_OVERVIEW, PAGE_CHAT],
        key="active_page",
        label_visibility="collapsed",
    )

    st.divider()

    st.markdown('<div class="side-label">Add a repository</div>', unsafe_allow_html=True)

    repo_url = st.text_input(
        "GitHub repository URL",
        placeholder="https://github.com/owner/repository",
        label_visibility="collapsed",
        help="Paste the URL of a public GitHub repository.",
    )

    if st.button("Analyze repository", type="primary", use_container_width=True):
        clean_url, repository_name = normalize_repository_url(repo_url)

        if not repo_url.strip():
            st.error("Enter a GitHub repository URL first.")
        elif not clean_url:
            st.error("Use a URL like https://github.com/owner/repository.")
        else:
            run_analysis(clean_url, repository_name)

    repositories = st.session_state.repositories

    if repositories:
        names = list(repositories)
        if st.session_state.active_repository not in repositories:
            st.session_state.active_repository = names[-1]

        # Keep the picker in sync when the active repository changes elsewhere
        st.session_state.repository_picker = st.session_state.active_repository

        st.divider()
        st.markdown('<div class="side-label">Repositories</div>', unsafe_allow_html=True)
        st.selectbox(
            "Active repository",
            names,
            key="repository_picker",
            on_change=switch_repository,
            label_visibility="collapsed",
        )

        active = get_active_repository()

        if st.button("Re-analyze", use_container_width=True, help="Ignore the cached result and index the repository again."):
            run_analysis(active["url"], st.session_state.active_repository, force=True)
            st.rerun()

        if active["messages"]:
            st.button("Clear chat", on_click=clear_chat, use_container_width=True)
            st.download_button(
                "Export chat",
                data=build_transcript(st.session_state.active_repository, active),
                file_name="project-chat.md",
                mime="text/markdown",
                use_container_width=True,
            )
    else:
        st.caption("No repository indexed yet.")

    st.divider()
    online = backend_is_online()
    dot_class = "dot-on" if online else "dot-off"
    status_text = "Backend connected" if online else "Backend unreachable"
    st.markdown(
        f'<div class="status"><span class="dot {dot_class}"></span>{status_text}</div>'
        f'<div class="status-url">{API_BASE_URL.split("://", 1)[-1]}</div>',
        unsafe_allow_html=True,
    )


# --------------------------------------------------
# Overview page
# --------------------------------------------------

active_name = st.session_state.active_repository
active_repository = get_active_repository()

if st.session_state.active_page == PAGE_OVERVIEW:
    render_page_header(
        "Project overview",
        "Index a GitHub repository, review what was found, and ask questions answered from the source code.",
    )

    if active_repository:
        data = active_repository["analysis"]

        st.markdown(f'<span class="chip">{active_name}</span>', unsafe_allow_html=True)
        st.markdown("")

        summary_tab, analysis_tab, raw_tab = st.tabs(["Summary", "Analysis", "Raw data"])

        with summary_tab:
            col1, col2, col3 = st.columns(3)
            col1.metric("Files downloaded", format_count(data.get("files_downloaded")))
            col2.metric("Total chunks", format_count(data.get("total_chunks")))
            col3.metric("Chunks stored", format_count(data.get("chunks_stored")))

            render_section_title("Next step")
            with st.container(border=True):
                st.markdown("**Ask about the code**")
                st.write(
                    "Ask about architecture, functions, API routes, authentication, "
                    "or how the database is used."
                )
                st.button(
                    "Open project chat",
                    type="primary",
                    on_click=go_to_chat,
                )

        with analysis_tab:
            with st.container(border=True):
                project_analysis = data.get("project_analysis")
                if project_analysis:
                    render_value(project_analysis)
                else:
                    st.info("The backend returned no project analysis for this repository.")

        with raw_tab:
            st.json(data)
    else:
        render_section_title("How it works")
        steps = [
            ("1", "Add a repository", "Paste a public GitHub URL in the sidebar."),
            ("2", "Analyze it", "Select Analyze repository. The code is downloaded and indexed."),
            ("3", "Ask questions", "Open Project chat and get answers with the source files used."),
        ]
        for column, (index, title, copy) in zip(st.columns(3, gap="medium"), steps):
            with column:
                st.markdown(
                    f"""
                    <div class="step-card">
                        <div class="step-index">{index}</div>
                        <div class="step-title">{title}</div>
                        <div class="step-copy">{copy}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )


# --------------------------------------------------
# Project chat page
# --------------------------------------------------

else:
    render_page_header(
        "Project chat",
        "Answers are generated from the indexed repository, with the source files linked under each reply.",
    )

    if not active_repository:
        st.markdown(
            """
            <div class="empty-state">
                <div class="empty-title">No repository to chat about yet</div>
                <div class="empty-copy">
                    Paste a GitHub URL in the sidebar and select Analyze repository.
                    Once it's indexed, you can ask questions here.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        messages = active_repository["messages"]
        base_url = active_repository["url"]

        st.markdown(f'<span class="chip">{active_name}</span>', unsafe_allow_html=True)
        st.markdown("")

        if not messages:
            st.markdown(
                """
                <div class="empty-state">
                    <div class="empty-title">Ask your first question</div>
                    <div class="empty-copy">
                        Try one of these, or type your own below.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            suggestion_columns = st.columns(2)
            for index, suggestion in enumerate(SUGGESTED_QUESTIONS):
                suggestion_columns[index % 2].button(
                    suggestion,
                    key=f"suggestion_{index}",
                    use_container_width=True,
                    on_click=queue_question,
                    args=(suggestion,),
                )

        for message in messages:
            with st.chat_message(message["role"]):
                if message.get("error"):
                    st.error(message["content"])
                else:
                    st.markdown(message["content"])
                    render_sources(message.get("sources", []), base_url)

        typed_question = st.chat_input(f"Ask a question about {active_name}")
        question = typed_question or st.session_state.pending_question
        st.session_state.pending_question = None

        if question:
            messages.append({"role": "user", "content": question})

            with st.chat_message("user"):
                st.markdown(question)

            with st.chat_message("assistant"):
                with st.spinner("Searching the code and writing an answer..."):
                    try:
                        result = ask_project_question(question, active_name)
                        answer = result.get("answer") or "No answer was generated for this question."
                        sources = result.get("sources", [])

                        st.markdown(answer)
                        render_sources(sources, base_url)

                        messages.append(
                            {"role": "assistant", "content": answer, "sources": sources}
                        )
                    except requests.exceptions.RequestException as error:
                        error_message = describe_error(error)
                        st.error(error_message)
                        messages.append(
                            {"role": "assistant", "content": error_message, "error": True}
                        )
                    except Exception as error:
                        error_message = f"Unexpected error: {error}"
                        st.error(error_message)
                        messages.append(
                            {"role": "assistant", "content": error_message, "error": True}
                        )
