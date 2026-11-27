# Production RAG Document Chatbot

> **Portfolio Project 1** — A production-grade Retrieval-Augmented Generation (RAG) API with document ingestion, grounded citations, JWT authentication, guardrails, observability, and a modern single-page web UI.

[![FastAPI](https://img.shields.io/badge/FastAPI-0.136-009688?logo=fastapi)](https://fastapi.tiangolo.com)
[![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python)](https://python.org)
[![Qdrant](https://img.shields.io/badge/Qdrant-Vector_DB-DC143C)](https://qdrant.tech)
[![Groq](https://img.shields.io/badge/Groq-gpt--oss--120b-F55036)](https://groq.com)
[![Gemini](https://img.shields.io/badge/Google_Gemini-Embeddings-4285F4?logo=google)](https://ai.google.dev)

---

## Architecture

```mermaid
flowchart TD
    UI[Frontend SPA] --> |REST| API[FastAPI App]
    API --> Auth[JWT Auth]
    API --> Docs[Document Routes]
    API --> Chat[Chat / RAG Routes]
    API --> Metrics[Observability Routes]

    Docs --> Ingest[Ingestion Service]
    Ingest --> Ext[Text Extractor\nPDF · DOCX · TXT · MD · PPTX]
    Ingest --> Chunk[Token-aware Chunker\n500 tok / 80 overlap]
    Ingest --> Embed[Gemini Embeddings\ngemini-embedding-001]
    Ingest --> VS[Qdrant Vector Store]
    Ingest --> DB[(SQLite)]

    Chat --> Guard_in[Input Guardrails\nInjection · Off-topic]
    Guard_in --> Retrieve[Semantic Retrieval\nTop-K + Similarity Threshold]
    Retrieve --> VS
    Retrieve --> Gen[Groq Generation\nopenai/gpt-oss-120b]
    Gen --> Guard_out[Output Guardrails\nCitation Verification]
    Guard_out --> Resp[ChatAskResponse\nwith Citations + Chunks]

    Metrics --> DB
    Auth --> DB
```

---

## Quickstart (3 commands)

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure environment
cp .env.example .env    # Windows PowerShell: Copy-Item .env.example .env
# then edit LLM_PROVIDER, GROQ_API_KEY, GEMINI_API_KEY (and QDRANT_* for Cloud)

# 3. Start the server
uvicorn app.main:app --reload
```

Open **http://localhost:8000** for the web UI, or **http://localhost:8000/docs** for the Swagger API explorer.

---

## Docker

```bash
docker compose up --build
```

Services:
- `app` — FastAPI on port `8000`. By default it uses embedded Qdrant storage
  (`QDRANT_MODE=local`) persisted in the `rag_qdrant` volume.
- Set `QDRANT_MODE=cloud` plus `QDRANT_URL`/`QDRANT_API_KEY` to use Qdrant Cloud
  instead of the embedded store.

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET`  | `/health` | Service health check |
| `POST` | `/api/auth/signup` | Register a new user |
| `POST` | `/api/auth/login` | Login and get JWT token |
| `GET`  | `/api/auth/me` | Get current user profile |
| `POST` | `/api/documents/upload` | Upload and ingest a document |
| `GET`  | `/api/documents` | List all uploaded documents |
| `DELETE` | `/api/documents/{id}` | Delete a document and its vectors |
| `POST` | `/api/chat/ask` | Ask a question over uploaded documents |
| `GET`  | `/api/metrics/summary` | Aggregated observability metrics |
| `GET`  | `/api/metrics/traces` | Raw request trace records |
| `GET`  | `/docs` | Interactive Swagger UI |

---

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `LLM_PROVIDER` | `groq` | `groq` or `gemini` |
| `GROQ_API_KEY` | *(required when provider=groq)* | Groq API key for generation |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq chat model for generation |
| `GEMINI_API_KEY` | *(required)* | Google Gemini API key (embeddings) |
| `GEMINI_LLM_MODEL` | `gemini-3.8-flash` | Gemini model when `LLM_PROVIDER=gemini` (model availability depends on your API key) |
| `GEMINI_EMBEDDING_MODEL` | `gemini-embedding-001` | Embedding model |
| `QDRANT_MODE` | `local` | `local` or `cloud` |
| `QDRANT_PATH` | `./qdrant_storage` | Local Qdrant storage path |
| `QDRANT_URL` | — | Qdrant Cloud URL |
| `QDRANT_API_KEY` | — | Qdrant Cloud API key |
| `SQLITE_DB_PATH` | `./data/rag_service.db` | SQLite database path |
| `JWT_SECRET_KEY` | *(set in .env)* | JWT signing secret |
| `JWT_EXPIRE_MINUTES` | `1440` | JWT token lifetime |
| `SIMILARITY_THRESHOLD` | `0.35` | Min cosine similarity for retrieval |
| `RETRIEVAL_TOP_K` | `5` | Chunks retrieved per query |
| `CHUNK_SIZE_TOKENS` | `500` | Chunk size for splitting |
| `CHUNK_OVERLAP_TOKENS` | `80` | Overlap between adjacent chunks |
| `RATE_LIMIT_ASK` | `20/minute` | Rate limit for /api/chat/ask |
| `RATE_LIMIT_UPLOAD` | `10/minute` | Rate limit for /api/documents/upload |
| `APP_ENV` | `development` | Environment tag |

---

## Supported File Types

| Extension | Parser |
|-----------|--------|
| `.pdf` | PyMuPDF (text layer only — scanned PDFs are rejected with `400`; OCR is a documented limitation) |
| `.docx` | python-docx |
| `.pptx` | python-pptx |
| `.txt` | UTF-8 / Latin-1 |
| `.md` | Markdown text |

---

## Testing

```bash
python -m pytest -q          # 19 tests, no external API calls (fake embeddings/LLM)
python -m pytest -q --timeout=120   # same, with per-test timeout (pytest-timeout)
```

The suite covers health checks, multi-format extraction and chunking, duplicate
detection, retrieval/grounding with fake services, guardrails, and rate limiting.
It never calls Gemini, Groq, or Qdrant Cloud.

---

## Running the Evaluation

```bash
# No manually started server or manual uploads required:
python evals/run_eval.py
# Outputs: evals/eval_results.json + EVAL.md
```

The harness starts the real application in-process, ingests all five `sample_docs/`
documents into an isolated Qdrant collection, runs all 36 golden questions for both
chunking configurations (500/80 and 800/100), and writes the report.

```bash
python evals/run_eval.py --limit 4 --no-judge   # fast smoke run
python evals/run_eval.py --resume              # finish an interrupted run
GROQ_MODEL=openai/gpt-oss-20b python evals/run_eval.py   # PowerShell: set $env:GROQ_MODEL first
```

Each completed configuration is checkpointed to `evals/eval_results.json`, so a
provider outage or free-tier daily token cap does not discard finished work;
`--resume` reuses the completed configurations and runs only the missing ones.
The report records the generation provider and model that produced the answers.

The committed `EVAL.md` was generated with `GROQ_MODEL=openai/gpt-oss-20b`: the
free-tier daily token budget for the default `openai/gpt-oss-120b` ran out
during the two-configuration run. The harness records the model in the report,
so these numbers are not presented as 120b results.

See [EVAL.md](EVAL.md) for the latest evaluation results.

---

## Project Structure

```
├── app/
│   ├── main.py                  # FastAPI app factory
│   ├── config.py                # Settings (Pydantic)
│   ├── schemas.py               # Request/response models
│   ├── dependencies.py          # Dependency injection
│   ├── guardrails.py            # Input + output guardrails
│   ├── generation.py            # Gemini LLM generation (fallback provider)
│   ├── retrieval.py             # Semantic retrieval
│   ├── ingestion/               # Text extractors
│   ├── routes/
│   │   ├── auth.py              # JWT auth endpoints
│   │   ├── chat.py              # RAG chat endpoint
│   │   ├── documents.py         # Document CRUD
│   │   └── metrics.py           # Observability metrics
│   └── services/
│       ├── auth_service.py      # JWT + bcrypt
│       ├── database.py          # SQLite manager
│       ├── embeddings.py        # Gemini embeddings
│       ├── groq_service.py      # Groq LLM generation (default provider)
│       ├── ingestion_service.py # Upload orchestration
│       ├── rag_service.py       # RAG orchestration + telemetry
│       └── vector_store.py      # Qdrant wrapper
├── frontend/
│   ├── index.html               # SPA entry point
│   ├── style.css                # Dark-mode design
│   └── app.js                   # API client + UI logic
├── evals/
│   ├── golden_qa_dataset.json   # 36-question golden set
│   └── run_eval.py              # Reproducible evaluation harness
├── sample_docs/                 # Sample corporate documents
├── scripts/                     # Deterministic sample-corpus generators
├── tests/                       # Pytest test suite (19 offline tests)
├── notebooks/                   # RAG pipeline testing notebook
├── DESIGN.md                    # Technical design decisions
├── EVAL.md                      # Generated evaluation report
├── AI_USAGE.md                  # AI assistance log
├── DEMO_SCRIPT.md               # 4-minute demo shot list
└── docker-compose.yml           # Docker deployment
```

---

## Bonus Features

| ID | Feature | Status |
|----|---------|--------|
| B1 | JWT Authentication (signup / login / /me) | ✅ |
| B2 | Multi-format ingestion (PDF, DOCX, PPTX, TXT, MD) | ✅ |
| B3 | Observability metrics API (`/api/metrics/*`) | ✅ |
| B4 | Frontend SPA with glassmorphism UI | ✅ |
| B5 | Similarity threshold abstention | ✅ |
| B6 | Input/output guardrails (injection, off-topic) | ✅ |
| B7 | Duplicate detection (SHA-256) | ✅ |
| B8 | Telemetry: latency, tokens, cost tracking | ✅ |

---

## License

MIT © 2026 TechNova AI