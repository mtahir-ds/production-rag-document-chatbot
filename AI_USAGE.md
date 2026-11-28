# AI_USAGE.md — AI Assistance Log

This document records all significant uses of AI assistance during the development of the Production RAG Document Chatbot, in accordance with the project's transparency requirements.

---

## Summary

| Phase | AI Tool | Purpose |
|-------|---------|---------|
| Project planning | Antigravity (Claude) | Requirement extraction, milestone breakdown |
| M1 — Foundation | Antigravity | FastAPI skeleton, Pydantic settings, logging config |
| M2 — Ingestion | Antigravity | Multi-format extractors, token-aware chunker, Qdrant wrapper |
| M3 — RAG + Guardrails | Antigravity | Retrieval service, Gemini generation, guardrails, pytest suite |
| M4 — Corpus + Eval Dataset | Claude AI (separate session) | Generated 5 sample corporate policy documents + 36 golden QA pairs |
| M5 — Frontend + Observability | Antigravity | Metrics API, JWT auth, SPA frontend (HTML/CSS/JS) |
| M6 — Evaluation | Antigravity | RAGAS-style evaluation script, EVAL.md report |
| M7 — Documentation | Antigravity | README.md, DESIGN.md, Dockerfile, docker-compose.yml |
| M8 — Provider migration + eval harness | OpenCode (DeepSeek V4.1 Flash) | Groq generation service, corpus expansion, checkpoint/resume evaluation, cost tests |
| M9 — Completed run + rubric audit | OpenCode (DeepSeek V4.1 Flash) | Full two-configuration run, provider-quota handling, rubric audit and documentation fixes |

---

## Detailed Log

### M1 — Foundation & Configuration

**What was AI-assisted:**
- FastAPI `create_app()` factory pattern with lifespan context manager
- Pydantic v2 `Settings` class structure and field defaults
- Structured logging with `contextvars`-based request ID propagation
- Initial `schemas.py` Pydantic model layout

**What was human-directed:**
- Decision to use SQLite (not PostgreSQL) for portability
- Rate limit values and JWT lifetime defaults
- Project directory structure

---

### M2 — Document Ingestion Pipeline

**What was AI-assisted:**
- PyMuPDF text-layer extraction with explicit, honest rejection of image-only PDFs (OCR deliberately deferred)
- `python-docx` and `python-pptx` extractors
- `tiktoken`-based token-aware chunking with metadata preservation
- SHA-256 duplicate detection pattern
- Qdrant collection schema and upsert batching logic
- SQLite WAL mode and foreign key pragma setup

**What was human-directed:**
- Choice of 500-token chunk size and 80-token overlap (after reviewing RAGAS literature)
- Decision to store raw files in `uploads/` and use SHA-256 as the deduplication key

---

### M3 — RAG, Generation, and Guardrails

**What was AI-assisted:**
- Grounded generation prompt template (strict document-only grounding)
- `[[chunk_id]]` citation extraction regex
- Output guardrail: hallucinated citation stripping logic
- Input guardrail: injection and jailbreak pattern library
- Off-topic classifier heuristics
- Full pytest suite covering health, ingestion, RAG, guardrails, rate limiting, and the Groq provider's JSON contract

**What was human-directed:**
- Similarity threshold choice (0.35)
- Decision to use `answered=False` as the abstention signal (not an HTTP error code)
- Off-topic category definitions

---

### M4 — Sample Corpus and Golden Dataset

**What was AI-assisted (Claude AI, separate session):**
- Generated 5 realistic corporate policy documents:
  - `hr_policy.pdf` — HR & leave policy
  - `remote_work_policy.docx` — Remote work guidelines
  - `security_policy.txt` — IT security rules
  - `travel_expense_policy.md` — Travel & expense policy
  - `onboarding_guide.pdf` — New hire onboarding guide
- Generated 36-question golden QA dataset (`evals/golden_qa_dataset.json`):
  - 28 answerable questions (including multi-part and paraphrase questions)
  - 8 unanswerable questions (out-of-scope topics)

**Prompt used (provided to Claude):**
> *Generate 5 realistic corporate policy documents for a fictional company "TechNova" covering HR, remote work, IT security, travel expenses, and new hire onboarding. Then generate a golden QA evaluation dataset with 28 answerable and 8 unanswerable questions distributed across all documents, including at least 3 multi-part questions and 3 paraphrase questions.*

**What was human-reviewed:**
- Verified factual consistency across all documents (no contradictions)
- Verified that unanswerable questions truly have no answer in any document
- Spot-checked 10 Q&A pairs against the source text

---

### M5 — Frontend, Observability, and Auth

**What was AI-assisted:**
- `DatabaseManager.get_metrics_summary()` SQL aggregation query
- `AuthService` JWT creation/verification with PyJWT
- `bcrypt` password hashing integration
- Metrics API router and traces endpoint
- Full SPA frontend: dark-mode glassmorphism CSS design system, chat UI with citations panel, chunks drawer, metrics modal, auth modal, drag-and-drop upload

**What was human-directed:**
- UX flow: left sidebar for documents, center for chat, right for chunks
- Decision to use vanilla JS (no framework) for zero build-step deployment

---

### M6 — Evaluation

**What was AI-assisted:**
- Initial RAGAS-style proxy metric implementations and an evaluation runner
- Later replaced (M8) by a reproducible harness that ingests the corpus itself and reports real numbers

**What was human-directed:**
- Decision to use token-overlap proxy metrics instead of a paid LLM judge as the primary signal

---

### M7 — Documentation and Deployment

**What was AI-assisted:**
- Full `README.md` with Mermaid architecture diagram, API table, environment variable table
- `DESIGN.md` technical decisions document
- `Dockerfile` multi-stage build
- `docker-compose.yml` service definitions

**What was human-directed:**
- Reviewing all generated content for technical accuracy before commit

---

### M8 — Provider Migration, Corpus Expansion, and Honest Evaluation (OpenCode)

**Context:** the first evaluation run produced all-zero metrics and a report that
claimed every question was answered correctly. Investigation showed the report was
wrong: only one document had been ingested and every generation call had failed.

**What was AI-assisted:**
- Groq generation provider (`openai/gpt-oss-120b`) behind the same
  `generate_answer(question, chunks)` interface, selectable via `LLM_PROVIDER`
- Rewrite of `evals/run_eval.py` into a reproducible harness: in-process app,
  automatic ingestion of all five sample documents, isolated SQLite and Qdrant
  collections, two chunking configurations, retrieval metrics (Hit Rate@K,
  Recall@K, MRR), answer metrics (faithfulness, token-F1, citation accuracy,
  abstention accuracy), an optional Groq LLM-judge cross-check, and a generated
  `EVAL.md` that lists failures instead of hiding them
- Expansion of the sample corpus with additional realistic sections (HR leave
  administration and exit process, onboarding 30-60-90 plan, remote-work
  communication/offboarding/ergonomics, security acceptable-use/vendor/backup,
  travel international/card/mileage) so retrieval has realistic distractor text
- `notebooks/rag_pipeline_testing.ipynb` end-to-end smoke notebook
- Documentation sync: README/DESIGN/.env.example/docker-compose now describe Groq
  as the default generation provider and no longer claim OCR support

**What was human-directed:**
- Switching generation from Gemini to Groq after repeated model-availability errors
- Keeping Gemini as the embedding provider so existing vectors stay valid
- Requirement that every metric in `EVAL.md` come from an executed run, and that
  the false "all questions answered correctly" claim be removed
- Requirement that the evaluation be reproducible with a single command

---

### M9 — Completed Evaluation Run and Provider-Quota Handling (OpenCode)

**Context:** the first full 36-question run completed configuration A and then
aborted during configuration B when the Groq free-tier daily token budget for
`openai/gpt-oss-120b` was exhausted (`429`, TPD 200,000). Because results were
only written at the very end, the completed configuration was discarded.

**What was AI-assisted:**
- Per-configuration checkpointing of `evals/eval_results.json`, so a completed
  chunking configuration survives an upstream outage, plus `--resume` to reuse
  completed configurations and run only the missing ones
- Recording the generation provider/model in the results and in `EVAL.md`, so the
  report cannot silently conflate measurements from different models
- Latency reporting extended with median and maximum, and explicit flagging of a
  stalled request (one configuration-B request took ~2,154 s because of a client
  retry and a machine/network stall) instead of deleting the sample
- Notebook fix: the Jupyter kernel started in `notebooks/`, so `Settings` did not
  load the repo-root `.env` and every upload failed with `503`; the notebook now
  changes to the repo root before loading configuration
- Repointing `GEMINI_LLM_MODEL` from the retired `gemini-2.0-flash` to
  `gemini-3.8-flash`, with the provider's `503` during verification recorded as
  an untested fallback rather than claimed as working

**What was human-directed:**
- Preference for publishing a complete, honestly labelled run over waiting for
  the default model's daily quota to reset
- Requirement that the report name the model actually used (`openai/gpt-oss-20b`)
  rather than implying it was the default `openai/gpt-oss-120b`
- Requirement that the stalled latency sample be kept and explained, not removed

---

## AI Tools Used

| Tool | Version / Model | Use |
|------|----------------|-----|
| Antigravity (Google DeepMind) | Claude Sonnet (Thinking) | Primary development agent — code generation, testing, documentation |
| Claude AI (Anthropic) | Claude 3.5 Sonnet | Corpus document generation and golden dataset creation (M4 only) |
| OpenCode | DeepSeek V4.1 Flash (free) | M8–M9: Groq provider migration, evaluation harness rewrite, corpus expansion, completed evaluation run, documentation sync |

---

## Configuration, Prompts and Chat History

The brief asks for the prompts, chat history, tools/models and configuration, not
only a summary. These are recorded separately:

- **Chat transcripts:** [`docs/AI_CHAT_HISTORY.md`](docs/AI_CHAT_HISTORY.md) indexes
  the sanitised Antigravity transcript (M1–M7) and the OpenCode transcript
  (M8–M9). The separate Claude AI session used to draft the corpus and golden set
  was not exported; its committed outputs are in `sample_docs/` and
  `evals/golden_qa_dataset.json`.
- **Prompt record:** the transcripts contain the verbatim prompts; the same
  document contains a milestone-by-milestone table of prompt categories.
- **Configuration:** OpenCode ran on `opencode/deepseek-v4.1-flash-free` with a
  Windows PowerShell shell and Python 3.13.6. Antigravity used Claude Sonnet
  (Thinking). No API keys were pasted into prompts; runtime keys stayed in the
  gitignored `.env`.
- **Verification rule:** every claim in this log was checked with
  `python -m pytest -q --timeout=120`, `python evals/run_eval.py`, or the executed
  notebook. No metric or test result in this file is hand-written.

---

## Code Ownership

All generated code was reviewed, understood, and accepted by the developer before commit. No code was blindly copied without comprehension. The developer is responsible for the correctness, security, and fitness-for-purpose of all code in this repository, regardless of its origin.
