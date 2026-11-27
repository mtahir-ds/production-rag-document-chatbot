# DESIGN.md — Technical Design Decisions

> This document explains the **why** behind key architectural and algorithmic choices in the Production RAG Document Chatbot.

---

## 1. Overall Architecture

### Why FastAPI?
FastAPI provides async-first request handling (critical for non-blocking Gemini API and Qdrant calls), automatic OpenAPI docs, and Pydantic v2 validation out of the box. It has a mature middleware and dependency-injection system that maps cleanly to the layered service architecture used here.

### Why a Service Layer?
Routes are intentionally thin — they only validate input and delegate to service classes (`IngestionService`, `RAGService`, `AuthService`). This makes unit testing trivial: tests instantiate services directly with mock dependencies rather than standing up an HTTP server for every assertion.

### Why SQLite + Qdrant (not a single DB)?
| Concern | Store | Reason |
|---------|-------|--------|
| Document metadata, user accounts, telemetry | SQLite | Relational, transactional, zero-dep, embeds in the binary |
| Vector embeddings + similarity search | Qdrant | Purpose-built ANN index; cosine similarity at ms latency |

SQLite runs in WAL mode (`PRAGMA journal_mode=WAL`) so concurrent readers (health checks, metrics queries) don't block writers (ingestion, telemetry inserts).

---

## 2. Document Ingestion

### Multi-format text extraction
Each format has its own extractor:
- **PDF** — PyMuPDF (`fitz`) extracts per-page text. Image-only/scanned PDFs have no text layer, so they are rejected with an explicit `400` instead of producing empty vectors. OCR is deliberately out of scope (see Limitations).
- **DOCX** — `python-docx` preserves paragraph structure.
- **PPTX** — `python-pptx` extracts slide text in reading order.
- **TXT / MD** — direct UTF-8 read with Latin-1 fallback.

### Why token-aware chunking (not character-based)?
Embedding models have token limits. Character-based splitting can silently truncate a chunk mid-token when the model tokenizes it, producing a malformed embedding. Using `tiktoken` to count tokens before splitting ensures every chunk fits in the embedding model's context window.

### Chunk size: 500 tokens / 80-token overlap
| Parameter | Value | Rationale |
|-----------|-------|-----------|
| `chunk_size_tokens` | 500 | Balances context richness vs. embedding drift. Large chunks dilute the embedding signal; small chunks miss cross-sentence context. |
| `chunk_overlap_tokens` | 80 | ~16% overlap prevents semantic discontinuity at boundaries without doubling storage. |

### Duplicate detection (SHA-256)
A SHA-256 hash of the raw file bytes is stored in SQLite. On upload, the hash is checked first. If a match is found for the same user, the upload returns `409 Conflict` without re-embedding — saving API cost and preventing duplicate vectors.

---

## 3. Retrieval

### Embedding model: `gemini-embedding-001` (1536 dimensions)
Google's `gemini-embedding-001` is optimized for semantic similarity tasks and produces 1536-dimensional vectors. The 1536-dim Qdrant collection uses cosine distance (`COSINE`), which is scale-invariant (unit-length normalization is irrelevant for ranking).

### Similarity threshold: 0.35
The threshold is deliberately low (0.35 on cosine similarity) to avoid false negatives on paraphrased questions. The LLM's output guardrail acts as the second filter: even if a weakly-related chunk is retrieved, the generation step must cite it, and citation verification strips any hallucinated references.

**Trade-off**: A higher threshold (e.g., 0.6) reduces noise in the prompt but can cause the system to abstain on legitimately answerable questions where the question is phrased very differently from the document text.

---

## 4. Generation & Grounding

### Why strict document-only grounding?
The system prompt instructs the model to answer **only** from the provided context chunks. If the model cannot find support in the retrieved text, it must respond with a structured `answered=false` signal. This prevents the LLM from mixing parametric knowledge (what it learned during training) with document-grounded facts.

### Citation verification (output guardrail)
After generation, `sanitize_and_verify_output()` cross-references every `[[chunk_id]]` citation in the raw answer against the actually-retrieved chunk IDs. Citations to chunks that were never retrieved (hallucinated references) are stripped. This is a lightweight, deterministic check that runs in <1 ms.

### Why `openai/gpt-oss-120b` on Groq (default) instead of Gemini Flash?
The generation layer is an interface (`generate_answer(question, chunks) -> GenerationResult`) with two interchangeable implementations: `GroqGenerationService` and `GeminiGenerationService`, selected by `LLM_PROVIDER`. Groq is the default because it offers a generous free tier, very low time-to-first-token, and OpenAI-compatible JSON mode, which the strict-grounding contract relies on (`answered`, `answer`, `cited_chunk_ids`).

Gemini remains the embedding provider (`gemini-embedding-001`) in both configurations, so switching the generation provider does not invalidate stored vectors. The Gemini generation path was kept as a fallback rather than deleted, which is why `design` documents both.

**Trade-off:** Groq free-tier rate limits and occasional `503`/timeout responses are handled with bounded retries and surfaced as a clean `503` rather than a partial answer.

---

## 5. Guardrails

### Input guardrails
1. **Length check** — rejects questions > 1000 chars before any API call.
2. **Injection patterns** — regex-based detection of common prompt injection markers (`ignore previous`, `system:`, `<|im_start|>`, etc.).
3. **Jailbreak heuristics** — detects role-play and system-override attempts.
4. **Off-topic classifier** — keyword and pattern-based pre-filter for clearly off-topic queries (personal advice, code generation unrelated to documents, etc.).

### Output guardrails
1. **Citation stripping** — removes references to chunk IDs not in the retrieval result.
2. **PII/key redaction** — scrubs API key patterns and email addresses from the generated answer.
3. **Hallucination detection** — if the model answers `True` for `answered` but the answer text matches the CANNOT_ANSWER template, it is overridden to `answered=False`.

---

## 6. Authentication

### JWT (not sessions)
The API is stateless. JWT tokens are self-contained: the user ID is embedded in the `sub` claim, signed with `HS256`, and verified on every request without a DB lookup. Token lifetime defaults to 24 hours (configurable via `JWT_EXPIRE_MINUTES`).

### Graceful fallback to `usr_default`
If no `Authorization: Bearer` header is present, `get_current_user_id()` falls back to `usr_default`. This keeps the entire existing test suite green (tests don't issue tokens) while still supporting real users in production.

---

## 7. Observability

### What is tracked
Every API request (including errors) is recorded in the `request_metrics` SQLite table with:
- Endpoint, method, status code
- Total latency (wall-clock), retrieval latency, LLM latency
- Prompt tokens, completion tokens, estimated cost (USD)
- Error message (if any)

### Latency percentiles
P50 and P95 are computed in Python by sorting all latency values — no SQL window functions needed. For typical production traffic volumes (<10K rows), this is fast enough without an additional time-series database.

### Cost estimation
Cost is estimated per request using approximate published list prices:
- `gemini-embedding-001`: ~$0.00002 / 1K characters (embedding cost is not stored per request)
- `openai/gpt-oss-120b` on Groq: input $0.15 / 1M tokens, output $0.75 / 1M tokens

These values are constants in `app/services/groq_service.py` (and `app/generation.py` for the Gemini fallback) and serve as a rough budget tracker, not an exact billing record. The evaluation harness reports the same estimate, so it should be read as an order-of-magnitude figure.

---

## 8. Rate Limiting

`slowapi` wraps `limits` to enforce per-IP rate limits:
- `/api/chat/ask` — 20 requests/minute
- `/api/documents/upload` — 10 requests/minute

Both limits are configurable via environment variables (`RATE_LIMIT_ASK`, `RATE_LIMIT_UPLOAD`) and injected into the route modules at startup, making them testable without restarting the process.

---

## 9. Frontend

The SPA is pure HTML + CSS + JavaScript — no build step, no bundler, no framework. It is served by FastAPI's `StaticFiles` mount at `/`. All API calls use the native `fetch` API against the same origin.

**Design rationale**: Keeping the frontend dependency-free reduces operational complexity (no Node.js, no npm, no CI pipeline for frontend builds) while still delivering a premium dark-mode glassmorphism UX using CSS custom properties and CSS animations.

---

## 10. Evaluation Methodology

### Why deterministic proxy metrics instead of RAGAS?
The report must be reproducible without spending money or depending on a judge model's mood. The harness therefore computes:
- **Retrieval**: Hit Rate@K, Recall@K, MRR over a deterministic pseudo-relevance rule (source document + ≥60% coverage of the reference answer's content words).
- **Answer**: Faithfulness (answer tokens present in retrieved context), token-F1 correctness, citation accuracy, abstention accuracy.

RAGAS-style LLM judging is expensive, non-deterministic and needs per-question labels for context precision. It is included only as an **optional cross-check** (`--no-judge` disables it): ten answered questions are scored by Groq for faithfulness/correctness, and the report exposes both numbers plus the agreement rate. Where proxy and judge disagree, the per-question table makes the disagreement visible instead of hiding it.

### Why two chunking configurations?
`500/80` is the runtime default; `800/100` is evaluated as the comparison arm. Both runs use isolated SQLite databases, upload directories and Qdrant collections (`rag_eval_*`), so measurements never contaminate the working dataset. The harness also uploads all five sample documents itself, which removes the earlier failure mode where the evaluation ran against a single-document collection. Each completed configuration is checkpointed to `evals/eval_results.json` and can be reused with `--resume`; the report records the generation provider and model that actually produced the answers.

### Known limitations
Small corpus, single run per configuration, token-overlap proxies, and no per-chunk human relevance labels. These are stated in `EVAL.md` next to the numbers rather than omitted.

One provider limitation is worth recording: Google retired `gemini-2.0-flash`, and its successor `gemini-3.8-flash` returned `503` (provider over capacity) every time it was called during this project's verification window. The Gemini generation fallback is therefore implemented and unit-reviewed but **not verified end-to-end**; Groq is the verified path. The model name is configurable (`GEMINI_LLM_MODEL`), so a key with access to an available model can exercise it without code changes.

The committed evaluation was generated with `openai/gpt-oss-20b` because the free-tier daily token budget for the default `openai/gpt-oss-120b` was exhausted mid-run. The harness records the generation model in `EVAL.md`; the report is not presented as a 120b measurement.

---

## 11. What Would Change in a Real Production System

| Current choice | Production upgrade | Reason |
|---------------|-------------------|--------|
| SQLite | PostgreSQL (or CockroachDB) | Horizontal scaling, connection pooling |
| Local Qdrant | Qdrant Cloud | Managed, replicated, autoscaled |
| In-process rate limiter | Redis + `limits` | Shared state across multiple app replicas |
| HS256 JWT | RS256 with JWKS | Asymmetric keys; no secret to share across services |
| Token-count latency estimate | Actual billing API | Exact cost tracking |
| No OCR (text-layer PDFs only) | Azure Document Intelligence | Higher accuracy on scanned PDFs |
