# AI Project Assistant

Ask questions about a GitHub repository using code analysis, ChromaDB retrieval, and Gemini.

## Folder structure

```
AI-Project-Assistant
├── backend
│   ├── main.py
│   ├── github_loader.py
│   ├── code_analyzer.py
│   ├── rag_pipeline.py
│   └── llm_service.py
├── frontend
│   └── app.py
├── chroma_db
├── .env
├── requirements.txt
└── README.md
```

## Setup

1. Create a virtual environment and install dependencies:

```bash
pip install -r requirements.txt
```

2. Add keys to `.env`:

- `GEMINI_API_KEY`
- `GITHUB_TOKEN` (optional, recommended for higher GitHub rate limits)

## Run

Start the API from the `backend` folder:

```bash
cd backend
uvicorn main:app --reload
```

Start the Streamlit interface from the project root:

```bash
streamlit run frontend/app.py
```

## Usage

1. Paste a GitHub repository URL in the Streamlit app.
2. Analyze the repository to inspect languages and files.
3. Index the repository into ChromaDB.
4. Ask a question about the project.
