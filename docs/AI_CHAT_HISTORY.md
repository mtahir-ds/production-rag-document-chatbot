# AI Chat History and Configuration

The brief asks for the prompts, chat history, tools/models and configuration used
during development. This folder contains the transcripts that were recoverable
from the development environment, plus a record of the configuration and prompt
categories used.

## Transcript files

| File | Scope | Notes |
|------|-------|-------|
| [`ai-history/antigravity-session-2026-11-25.md`](ai-history/antigravity-session-2026-11-25.md) | Antigravity (Claude) session from 2026-11-25 covering M1–M7 | Sanitised export: absolute paths are replaced with `<PATH>`; it records user prompts, assistant messages and tool calls. |
| [`ai-history/opencode-session-2026-11-27.md`](ai-history/opencode-session-2026-11-27.md) | OpenCode session from 2026-11-27 covering M8–M9 and the final audit | Readable export: user prompts, assistant text and tool-call names/arguments. Tool outputs and model reasoning are omitted for size. |

Not included: the separate Claude AI session used to draft the five sample
documents and the golden QA pairs (M4). Its outputs are committed in
`sample_docs/` and `evals/golden_qa_dataset.json`; the transcript itself was not
exported.

## Tools and models

| Tool | Provider / model | Used for |
|------|------------------|----------|
| Antigravity (Google DeepMind) | Claude Sonnet (Thinking) | M1–M7: architecture, ingestion, RAG, guardrails, frontend, tests, first evaluation, documentation |
| Claude AI (Anthropic) | Claude 3.5 Sonnet | M4 only: sample corpus and golden-question drafting |
| OpenCode | `opencode/deepseek-v4.1-flash-free` | M8–M9: Groq migration, evaluation harness, completed run, provider-quota handling, final rubric audit |

No API keys were supplied to any assistant as prompt text. Runtime keys live only
in the local `.env`, which is gitignored. The exported transcripts were scanned
for key patterns and redacted before commit.

## Configuration used during AI-assisted work

- Editor/agent: OpenCode desktop agent; shell tool on Windows PowerShell; Python
  3.13.6 with globally installed dependencies (no project virtualenv).
- Project rules given to the assistant: work in small milestones, stop and report
  after each one; use feature branches and meaningful commits; never commit
  secrets; never claim a test or metric without running it; keep README/DESIGN/
  EVAL in sync with the code.
- Verification commands: `python -m pytest -q --timeout=120` (19 offline tests),
  `python evals/run_eval.py` (real Gemini/Qdrant/Groq run), and
  `python evals/run_eval.py --report-only` (regenerate `EVAL.md` from saved JSON).
- Model settings at evaluation time: generation `openai/gpt-oss-20b` via Groq,
  embeddings `gemini-embedding-001` (1536 dimensions), Qdrant Cloud cosine
  collection, top-K 5, similarity threshold 0.35. The shipped default generation
  model is `openai/gpt-oss-120b`; `EVAL.md` records the substitution honestly.

## Prompt record

The transcripts contain the verbatim prompts. The table below summarises the
prompt categories so a reviewer can find them quickly.

| Milestone | Prompt categories |
|-----------|-------------------|
| M1 | Read the brief and rubric; propose a layered FastAPI structure; create settings, schemas, logging and health checks; verify with pytest. |
| M2 | Implement PDF/DOCX/PPTX/TXT/MD extraction; token-aware chunking; Qdrant storage; duplicate detection; delete isolation. |
| M3 | Implement retrieval, Gemini/Groq generation, strict grounding, citations, refusal, input/output guardrails, and failure-path tests. |
| M4 | Generate a reproducible five-document corpus and a golden set of at least 25 questions with at least 5 unanswerable items. |
| M5 | Build the HTML/CSS/JS frontend with upload, document list, chat, citations and a retrieved-chunks panel; add metrics and JWT auth. |
| M6 | Build a reproducible evaluation harness with hit rate, recall, MRR, faithfulness, correctness, abstention and a judge cross-check. |
| M7 | Write README, DESIGN, EVAL, Dockerfile and compose; check that docs match the code. |
| M8 | Replace Gemini generation with Groq; expand the corpus; make the harness checkpoint and resume; add Groq cost tests. |
| M9 | Finish the two-configuration run under a provider quota limit; report the actual model; audit the project against the brief and rubric and fix documentation gaps. |

## Reproducing the AI-assisted outputs

Every generated artifact is reproducible without an AI session:

```bash
python scripts/create_all_docs.py
python -m pytest -q --timeout=120
python evals/run_eval.py
```

The corpus, tests and evaluation report are committed so a reviewer can compare
the transcript against the final files.
