#!/usr/bin/env python3
"""Reproducible RAG evaluation harness for the TechNova corpus.

This script is the single command behind ``EVAL.md``. It:

1. Starts the real FastAPI application in-process with ``TestClient`` (real
   embeddings, real Qdrant Cloud, real Groq/Gemini generation).
2. Ingests all five ``sample_docs/`` documents through the real upload endpoint
   into an isolated evaluation database and vector collection.
3. Runs every question in ``evals/golden_qa_dataset.json`` through the real
   ``POST /api/chat/ask`` endpoint.
4. Computes retrieval metrics (Hit Rate@K, Recall@K, MRR) and answer metrics
   (Faithfulness, Answer Correctness, Citation Accuracy, Abstention Accuracy).
5. Optionally scores a sample of answers with an LLM judge (Groq) so the
   deterministic proxy metrics can be compared against a model judgement.
6. Repeats the whole pipeline for two chunking configurations and writes
   ``evals/eval_results.json`` plus ``EVAL.md`` with a comparison and failure
   analysis.

Usage
-----
    python evals/run_eval.py                     # full run (both configs)
    python evals/run_eval.py --configs 500/80    # one config only
    python evals/run_eval.py --no-judge          # skip LLM judge calls
    python evals/run_eval.py --limit 8           # quick smoke run

Requirements: ``.env`` must contain ``GEMINI_API_KEY`` (embeddings),
``GROQ_API_KEY`` (generation + optional judge) and Qdrant credentials.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

DATASET_PATH = Path(__file__).resolve().parent / "golden_qa_dataset.json"
RESULTS_PATH = Path(__file__).resolve().parent / "eval_results.json"
EVAL_MD_PATH = ROOT / "EVAL.md"
SAMPLE_DOCS_DIR = ROOT / "sample_docs"
EVAL_ROOT = ROOT / "data" / "eval"

DEFAULT_CONFIGS = "500/80,800/100"
DEFAULT_TOP_K = 5
DEFAULT_JUDGE_SAMPLE = 10
DEFAULT_USER_ID = "usr_default"
ASK_TIMEOUT_SECONDS = 120.0

MIME_BY_EXT = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".txt": "text/plain",
    ".md": "text/markdown",
}

# Function words that carry no factual signal for overlap metrics.
_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "before", "but", "by",
    "can", "could", "do", "does", "for", "from", "has", "have", "how", "if",
    "in", "into", "is", "it", "its", "may", "must", "no", "not", "of", "on",
    "or", "our", "per", "should", "so", "than", "that", "the", "their", "them",
    "then", "there", "these", "they", "this", "to", "up", "was", "we", "were",
    "what", "when", "where", "which", "who", "will", "with", "would", "you",
    "your", "all", "any", "each", "other", "under", "over", "within", "also",
}

_WORD_RE = re.compile(r"[a-z0-9]+")


# ---------------------------------------------------------------------------
# Text / metric helpers
# ---------------------------------------------------------------------------

def content_tokens(text: str) -> list[str]:
    """Lowercase alphanumeric content words (stopwords and 1-char tokens removed)."""
    return [
        word
        for word in _WORD_RE.findall((text or "").lower())
        if len(word) > 1 and word not in _STOPWORDS
    ]


def token_f1(prediction: str, reference: str) -> float:
    """Token-level F1 between a generated answer and the reference answer."""
    pred = set(content_tokens(prediction))
    ref = set(content_tokens(reference))
    if not pred or not ref:
        return 0.0
    overlap = len(pred & ref)
    if overlap == 0:
        return 0.0
    precision = overlap / len(pred)
    recall = overlap / len(ref)
    return round(2 * precision * recall / (precision + recall), 4)


def token_coverage(needle: str, haystack: str) -> float:
    """Fraction of content tokens in ``needle`` that also occur in ``haystack``."""
    needle_tokens = set(content_tokens(needle))
    if not needle_tokens:
        return 0.0
    haystack_tokens = set(content_tokens(haystack))
    return len(needle_tokens & haystack_tokens) / len(needle_tokens)


def faithfulness_score(answer: str, chunks: list[dict]) -> float:
    """Fraction of answer content tokens that appear in the retrieved context."""
    if not answer or not chunks:
        return 0.0
    context = " ".join(chunk.get("text", "") for chunk in chunks)
    return round(token_coverage(answer, context), 4)


def is_relevant_chunk(chunk: dict, question: dict, min_coverage: float = 0.6) -> bool:
    """Pseudo-relevance judgement for retrieval metrics.

    A chunk is relevant when it comes from the question's source document *and*
    covers at least ``min_coverage`` of the reference-answer content tokens.
    This is deliberately conservative and fully deterministic; it is documented
    in EVAL.md as a limitation (no human relevance labels per chunk).
    """
    if chunk.get("filename") != question.get("source_document"):
        return False
    reference = question.get("answer", "")
    if not reference:
        return False
    return token_coverage(reference, chunk.get("text", "")) >= min_coverage


def percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile (used for p50/p95 latency)."""
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(int(len(ordered) * pct), len(ordered) - 1)
    return round(ordered[index], 2)


# ---------------------------------------------------------------------------
# Pipeline setup
# ---------------------------------------------------------------------------

def _clear_path(path: Path) -> None:
    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    elif path.exists():
        path.unlink()


def build_eval_settings(size: int, overlap: int) -> Settings:
    """Build Settings with isolated eval storage and the requested chunking config.

    API keys and Qdrant credentials still come from ``.env`` (or OS env); only
    storage locations and chunking parameters are overridden.
    """
    label = f"{size}_{overlap}"
    return Settings(
        app_env="test",
        sqlite_db_path=str(EVAL_ROOT / f"eval_{label}.db"),
        upload_dir=str(EVAL_ROOT / f"uploads_{label}"),
        qdrant_collection=f"rag_eval_{label}",
        chunk_size_tokens=size,
        chunk_overlap_tokens=overlap,
        retrieval_top_k=DEFAULT_TOP_K,
    )


def ingest_corpus(client: TestClient, app) -> tuple[list[dict], int]:
    """Upload every sample document through the API; return (chunk corpus, doc count)."""
    vector_store = app.state.vector_store
    collection = app.state.settings.qdrant_collection

    # Start from a clean collection so repeated runs are reproducible.
    try:
        vector_store._client.delete_collection(collection)
    except Exception:  # noqa: BLE001 - collection may not exist yet
        pass
    vector_store._collection_ready = False

    uploaded: list[dict] = []
    for path in sorted(SAMPLE_DOCS_DIR.iterdir()):
        if path.suffix.lower() not in MIME_BY_EXT:
            continue
        with path.open("rb") as handle:
            response = client.post(
                "/api/documents/upload",
                files={"file": (path.name, handle.read(), MIME_BY_EXT[path.suffix.lower()])},
            )
        if response.status_code != 201:
            raise RuntimeError(f"Upload failed for {path.name}: {response.status_code} {response.text}")
        uploaded.append(response.json()["document"])

    # Scroll all stored chunks so Recall@K has a full relevance denominator.
    corpus: list[dict] = []
    offset = None
    while True:
        points, offset = vector_store._client.scroll(
            collection_name=collection,
            limit=256,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        for point in points:
            payload = point.payload or {}
            corpus.append(
                {
                    "chunk_id": str(payload.get("chunk_id", point.id)),
                    "document_id": payload.get("document_id"),
                    "filename": payload.get("filename", ""),
                    "page_or_section": payload.get("page_or_section", ""),
                    "text": payload.get("text", ""),
                }
            )
        if offset is None:
            break

    print(
        f"  ingested {len(uploaded)} documents -> {len(corpus)} chunks "
        f"in collection '{collection}'"
    )
    return corpus, len(uploaded)


RETRYABLE_STATUS = {429, 502, 503, 504}


def ask(
    client: TestClient,
    question: str,
    top_k: int,
    *,
    retries: int = 2,
) -> tuple[dict, float]:
    """Call the real chat endpoint and return (body, latency_ms).

    Transient upstream failures (rate limits, timeouts, provider outages) are
    retried with linear backoff. A persistent failure is returned as an error
    body so the caller can decide whether to abort the run.
    """
    error_body: dict = {}
    latency_ms = 0.0
    for attempt in range(retries + 1):
        start = time.perf_counter()
        response = client.post(
            "/api/chat/ask",
            json={"question": question, "top_k": top_k},
            timeout=ASK_TIMEOUT_SECONDS,
        )
        latency_ms = (time.perf_counter() - start) * 1000
        if response.status_code == 200:
            return response.json(), latency_ms
        error_body = {
            "error": f"HTTP {response.status_code}",
            "detail": response.text[:500],
            "answered": False,
            "answer": "",
            "citations": [],
            "retrieved_chunks": [],
        }
        if response.status_code in RETRYABLE_STATUS and attempt < retries:
            wait = 5.0 * (attempt + 1)
            print(f"    ! HTTP {response.status_code} - retrying in {wait:.0f}s")
            time.sleep(wait)
            continue
        return error_body, latency_ms
    return error_body, latency_ms


# ---------------------------------------------------------------------------
# LLM judge (optional)
# ---------------------------------------------------------------------------

_JUDGE_SYSTEM = """You are an impartial evaluator for a retrieval-augmented QA system.
Score the candidate answer against the reference answer and the retrieved context.

Rules:
- faithfulness: 0.0-1.0. Fraction of factual claims in the answer that are supported by the retrieved context. Penalise any claim not present in the context.
- correctness: 0.0-1.0. Agreement with the reference answer. Minor wording differences are fine; missing or contradictory facts are not.
- verdict: "correct", "partial", or "incorrect".
- reason: one short sentence.

Respond with ONLY valid JSON:
{"faithfulness": 0.0, "correctness": 0.0, "verdict": "correct", "reason": "..."}"""


class LLMJudge:
    """Thin Groq JSON judge with graceful degradation."""

    def __init__(self, settings: Settings) -> None:
        self.enabled = False
        self.client = None
        self.model = settings.groq_model
        if settings.groq_api_key:
            try:
                from groq import Groq

                self.client = Groq(api_key=settings.groq_api_key)
                self.enabled = True
            except Exception as exc:  # noqa: BLE001
                print(f"  ! LLM judge disabled: {exc}")

    def score(
        self,
        *,
        question: str,
        reference: str,
        answer: str,
        chunks: list[dict],
    ) -> dict | None:
        if not self.enabled or not answer:
            return None
        # Keep the judge prompt small: three chunks, each truncated. The judge
        # only needs enough evidence to check the claims, and smaller prompts
        # stay inside free-tier per-request token limits.
        context = "\n\n".join(
            f"[{chunk.get('filename')} | {chunk.get('page_or_section')}]\n"
            f"{chunk.get('text', '')[:600]}"
            for chunk in chunks[:3]
        )
        user_prompt = (
            f"<reference_answer>\n{reference}\n</reference_answer>\n\n"
            f"<candidate_answer>\n{answer}\n</candidate_answer>\n\n"
            f"<retrieved_context>\n{context}\n</retrieved_context>\n\n"
            f"<question>\n{question}\n</question>"
        )

        def _call(json_mode: bool) -> dict:
            kwargs = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": _JUDGE_SYSTEM},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.0,
                "max_tokens": 400,
            }
            if json_mode:
                kwargs["response_format"] = {"type": "json_object"}
            return self.client.chat.completions.create(**kwargs)

        json_mode = True
        for attempt in range(3):
            try:
                response = _call(json_mode)
                parsed = json.loads(response.choices[0].message.content or "{}")
                return {
                    "faithfulness": round(float(parsed.get("faithfulness", 0.0)), 4),
                    "correctness": round(float(parsed.get("correctness", 0.0)), 4),
                    "verdict": str(parsed.get("verdict", "unknown")),
                    "reason": str(parsed.get("reason", "")),
                }
            except Exception as exc:  # noqa: BLE001
                message = str(exc)
                # Some models reject JSON mode; retry once in plain mode.
                if json_mode and "json" in message.lower():
                    json_mode = False
                    continue
                if attempt == 2:
                    print(f"  ! judge failed: {type(exc).__name__}: {message[:200]}")
                    return None
                time.sleep(2 * (attempt + 1))
        return None


# ---------------------------------------------------------------------------
# Evaluation per configuration
# ---------------------------------------------------------------------------

def evaluate_config(
    label: str,
    size: int,
    overlap: int,
    questions: list[dict],
    *,
    top_k: int,
    use_judge: bool,
    judge_sample: int,
) -> dict:
    print(f"\n{'=' * 68}")
    print(f"Config {label}: chunk_size={size} tokens, overlap={overlap} tokens")
    print(f"{'=' * 68}")

    EVAL_ROOT.mkdir(parents=True, exist_ok=True)
    settings = build_eval_settings(size, overlap)
    _clear_path(Path(settings.sqlite_db_path))
    _clear_path(Path(settings.sqlite_db_path + "-wal"))
    _clear_path(Path(settings.sqlite_db_path + "-shm"))
    _clear_path(Path(settings.upload_dir))

    app = create_app(settings_override=settings, enable_rate_limit=False)

    answerable = [q for q in questions if q["type"] == "answerable"]
    unanswerable = [q for q in questions if q["type"] == "unanswerable"]
    results: list[dict] = []

    with TestClient(app) as client:
        corpus, document_count = ingest_corpus(client, app)
        judge = LLMJudge(settings) if use_judge else LLMJudge(Settings(groq_api_key=""))
        judged_count = 0

        print(f"  answering {len(answerable)} answerable questions ...")
        consecutive_errors = 0
        for question in answerable:
            body, latency_ms = ask(client, question["question"], top_k)
            if body.get("error"):
                consecutive_errors += 1
                if consecutive_errors >= 5:
                    raise RuntimeError(
                        "Aborting evaluation: 5 consecutive upstream failures "
                        f"(last: {body.get('error')}). Check network, API keys and "
                        "provider availability, then re-run."
                    )
            else:
                consecutive_errors = 0
            chunks = body.get("retrieved_chunks", [])
            answer = body.get("answer", "")
            answered = bool(body.get("answered", False))
            citations = body.get("citations", [])

            relevance = [is_relevant_chunk(chunk, question) for chunk in chunks]
            first_hit = next((i for i, rel in enumerate(relevance) if rel), None)
            expected_relevant = sum(
                1 for chunk in corpus if is_relevant_chunk(chunk, question)
            )
            relevant_retrieved = sum(relevance)

            chunk_lookup = {chunk.get("chunk_id"): chunk for chunk in chunks}
            cited_relevant = sum(
                1
                for citation in citations
                if (chunk := chunk_lookup.get(citation.get("chunk_id")))
                and is_relevant_chunk(chunk, question)
            )

            judge_result = None
            if judge.enabled and answered and judged_count < judge_sample:
                judge_result = judge.score(
                    question=question["question"],
                    reference=question.get("answer", ""),
                    answer=answer,
                    chunks=chunks,
                )
                if judge_result is not None:
                    judged_count += 1

            record = {
                "id": question["id"],
                "type": "answerable",
                "question": question["question"],
                "reference": question.get("answer", ""),
                "source_doc": question.get("source_document", ""),
                "answered": answered,
                "answer": answer,
                "error": body.get("error"),
                "error_detail": body.get("detail") if body.get("error") else None,
                "latency_ms": round(latency_ms, 1),
                "num_chunks": len(chunks),
                "hit_at_k": first_hit is not None,
                "recall_at_k": round(
                    min(1.0, relevant_retrieved / expected_relevant), 4
                )
                if expected_relevant
                else 0.0,
                "mrr": round(1.0 / (first_hit + 1), 4) if first_hit is not None else 0.0,
                "faithfulness": faithfulness_score(answer, chunks),
                "answer_correctness": token_f1(answer, question.get("answer", "")),
                "citation_accuracy": round(cited_relevant / len(citations), 4)
                if citations
                else 0.0,
                "num_citations": len(citations),
                "judge": judge_result,
                "retrieved_scores": [
                    round(float(chunk.get("similarity_score", 0.0)), 4)
                    for chunk in chunks
                ],
            }
            results.append(record)
            marker = "OK " if answered else "ABS"
            print(
                f"    [{marker}] {question['id']} hit={record['hit_at_k']} "
                f"mrr={record['mrr']:.2f} f1={record['answer_correctness']:.2f} "
                f"{latency_ms:.0f}ms"
            )

        print(f"  checking {len(unanswerable)} unanswerable questions ...")
        abstained = 0
        for question in unanswerable:
            body, latency_ms = ask(client, question["question"], top_k)
            answered = bool(body.get("answered", False))
            if not answered:
                abstained += 1
            results.append(
                {
                    "id": question["id"],
                    "type": "unanswerable",
                    "question": question["question"],
                    "reference": None,
                    "source_doc": None,
                    "answered": answered,
                    "answer": body.get("answer", ""),
                    "error": body.get("error"),
                    "latency_ms": round(latency_ms, 1),
                    "abstain_correct": not answered,
                }
            )

        metrics_summary = app.state.db.get_metrics_summary()

        # Release the cloud collection unless the caller asked to keep it.
        if not KEEP_VECTORS:
            try:
                app.state.vector_store._client.delete_collection(settings.qdrant_collection)
            except Exception:  # noqa: BLE001
                pass

    ans_results = [r for r in results if r["type"] == "answerable"]
    answered_results = [r for r in ans_results if r["answered"]]

    def mean(key: str, rows: list[dict]) -> float:
        values = [r[key] for r in rows if r.get(key) is not None]
        return round(statistics.mean(values), 4) if values else 0.0

    judge_rows = [r["judge"] for r in ans_results if r.get("judge")]
    judge_faith = round(statistics.mean(j["faithfulness"] for j in judge_rows), 4) if judge_rows else None
    judge_correct = round(statistics.mean(j["correctness"] for j in judge_rows), 4) if judge_rows else None
    judge_agreement = None
    if judge_rows:
        # Agreement between the human-readable verdict and the deterministic F1
        # (F1 >= 0.5 is treated as a correct answer for comparison purposes).
        agreed = 0
        for record in ans_results:
            record_judge = record.get("judge")
            if not record_judge:
                continue
            human_ok = record["answer_correctness"] >= 0.5
            judge_ok = record_judge["verdict"] in {"correct", "partial"}
            agreed += int(human_ok == judge_ok)
        judge_agreement = round(agreed / len(judge_rows), 4)

    generation_model = (
        settings.groq_model
        if settings.llm_provider == "groq"
        else settings.gemini_llm_model
    )

    summary = {
        "config": label,
        "chunk_size_tokens": size,
        "chunk_overlap_tokens": overlap,
        "top_k": top_k,
        "generation": {
            "provider": settings.llm_provider,
            "model": generation_model,
        },
        "documents": document_count,
        "total_chunks": len(corpus),
        "total_questions": len(questions),
        "answerable_count": len(answerable),
        "unanswerable_count": len(unanswerable),
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "retrieval": {
            "hit_rate_at_k": mean("hit_at_k", ans_results),
            "recall_at_k": mean("recall_at_k", ans_results),
            "mrr": mean("mrr", ans_results),
        },
        "answer": {
            "faithfulness": mean("faithfulness", answered_results),
            "answer_correctness": mean("answer_correctness", answered_results),
            "citation_accuracy": mean("citation_accuracy", answered_results),
            "answered_rate": round(len(answered_results) / len(ans_results), 4)
            if ans_results
            else 0.0,
            "abstention_accuracy": round(abstained / len(unanswerable), 4)
            if unanswerable
            else 1.0,
            "false_abstention_rate": round(
                1 - (len(answered_results) / len(ans_results)), 4
            )
            if ans_results
            else 0.0,
        },
        "judge": {
            "enabled": bool(judge.enabled),
            "model": judge.model if judge.enabled else None,
            "sample_size": len(judge_rows),
            "faithfulness": judge_faith,
            "correctness": judge_correct,
            "proxy_agreement": judge_agreement,
        },
        "latency_ms": {
            "mean": round(statistics.mean(r["latency_ms"] for r in ans_results), 1)
            if ans_results
            else 0.0,
            "p50": percentile([r["latency_ms"] for r in ans_results], 0.50),
            "p95": percentile([r["latency_ms"] for r in ans_results], 0.95),
        },
        "tokens": {
            "prompt": metrics_summary["total_prompt_tokens"],
            "completion": metrics_summary["total_completion_tokens"],
            "estimated_cost_usd": metrics_summary["total_estimated_cost_usd"],
        },
        "failures": [],
    }

    for record in ans_results:
        reasons: list[str] = []
        if record.get("error"):
            reasons.append(f"request error: {record['error']}")
        if not record["hit_at_k"]:
            reasons.append("no relevant chunk in top-K")
        if not record["answered"]:
            reasons.append("abstained on an answerable question")
        if record["answered"] and record["answer_correctness"] < 0.4:
            reasons.append(f"low answer correctness ({record['answer_correctness']:.2f})")
        if record["answered"] and record["num_citations"] == 0:
            reasons.append("answered without citations")
        if reasons:
            summary["failures"].append(
                {
                    "id": record["id"],
                    "question": record["question"],
                    "reasons": reasons,
                    "answer": record["answer"][:300],
                }
            )

    return {"summary": summary, "results": results}


# ---------------------------------------------------------------------------
# Report writer
# ---------------------------------------------------------------------------

def compare(configs: dict[str, dict]) -> dict:
    """Compute deltas of Config B vs Config A for the headline metrics."""
    keys = list(configs)
    if len(keys) < 2:
        return {}
    base, candidate = configs[keys[0]]["summary"], configs[keys[1]]["summary"]
    fields = [
        ("retrieval", "hit_rate_at_k"),
        ("retrieval", "recall_at_k"),
        ("retrieval", "mrr"),
        ("answer", "faithfulness"),
        ("answer", "answer_correctness"),
        ("answer", "citation_accuracy"),
        ("answer", "answered_rate"),
        ("answer", "abstention_accuracy"),
    ]
    deltas = {}
    for group, key in fields:
        before = base[group][key]
        after = candidate[group][key]
        deltas[f"{group}.{key}"] = {
            "a": before,
            "b": after,
            "delta": round(after - before, 4),
        }
    return {
        "baseline": base["config"],
        "candidate": candidate["config"],
        "deltas": deltas,
    }


def _pick_winner(summaries: list[dict], comparison: dict) -> dict:
    """Pick the better configuration lexicographically on quality metrics."""
    if len(summaries) < 2 or not comparison:
        return summaries[0]
    by_label = {summary["config"]: summary for summary in summaries}
    base = by_label.get(comparison["baseline"])
    candidate = by_label.get(comparison["candidate"])
    if base is None or candidate is None:
        return summaries[0]
    for group, key in (
        ("retrieval", "mrr"),
        ("retrieval", "hit_rate_at_k"),
        ("answer", "answer_correctness"),
        ("answer", "answered_rate"),
    ):
        before = base[group][key]
        after = candidate[group][key]
        if after > before:
            return candidate
        if before > after:
            return base
    return base


def write_eval_md(data: dict) -> None:
    summaries = [cfg["summary"] for cfg in data["configs"].values()]
    comparison = data.get("comparison") or {}
    primary = _pick_winner(summaries, comparison)

    def fmt(value: float | None) -> str:
        return "—" if value is None else f"{value:.4f}"

    generation = primary.get("generation") or {}
    max_latency: dict[str, float] = {}
    for cfg_label, cfg in data["configs"].items():
        values = [
            record.get("latency_ms", 0.0)
            for record in cfg["results"]
            if record["type"] == "answerable"
        ]
        max_latency[cfg_label] = max(values) if values else 0.0
    requested = data.get("requested_configs") or []
    partial_note: list[str] = []
    if data.get("complete") is False:
        done = [cfg["summary"]["config"] for cfg in data["configs"].values()]
        missing = [
            f"{spec['chunk_size']}/{spec['chunk_overlap']}"
            for spec in requested
            if not any(
                cfg["summary"]["chunk_size_tokens"] == spec["chunk_size"]
                and cfg["summary"]["chunk_overlap_tokens"] == spec["chunk_overlap"]
                for cfg in data["configs"].values()
            )
        ]
        partial_note = [
            "",
            f"> **Status: partial run.** Completed configuration(s): "
            f"{', '.join(done)}. Not completed: {', '.join(missing) or 'unknown'}.",
            "> The numbers below are real measurements for the completed",
            "> configuration(s) only. Finish the remaining configuration with",
            "> `python evals/run_eval.py --resume` after the provider quota resets.",
        ]

    lines = [
        "# EVAL.md — RAG Pipeline Evaluation Report",
        "",
        f"> Generated: {data['generated_at']}",
        *partial_note,
        "",
        "This report is generated automatically by `python evals/run_eval.py`.",
        "Every number below comes from a real run of the FastAPI application against",
        f"`evals/golden_qa_dataset.json` ({data['dataset']['answerable_count']} answerable,",
        f"{data['dataset']['unanswerable_count']} unanswerable questions) over the five",
        "`sample_docs/` documents. No metric is hand-written.",
        "",
        f"Generation provider for this run: **{generation.get('provider', 'unknown')}** "
        f"(`{generation.get('model', 'unknown')}`), top-K = {primary['top_k']}.",
        "",
        "## How the evaluation works",
        "",
        "1. The harness starts the real application in-process with `TestClient`",
        "   (real Gemini embeddings, real Qdrant, real LLM generation).",
        "2. It uploads all five sample documents through `POST /api/documents/upload`",
        "   into an isolated evaluation collection, so your working data is untouched.",
        "3. It sends every golden question to `POST /api/chat/ask`.",
        "4. It repeats the same pipeline for each chunking configuration.",
        "",
        "## Metric definitions",
        "",
        "| Metric | Definition |",
        "|--------|------------|",
        "| **Hit Rate@K** | Fraction of answerable questions with at least one relevant chunk in the top-K results. |",
        "| **Recall@K** | Relevant chunks retrieved ÷ all relevant chunks in the corpus, averaged per question. |",
        "| **MRR** | Mean reciprocal rank of the first relevant chunk (1.0 = always ranked first). |",
        "| **Faithfulness** | Fraction of answer content words that appear in the retrieved context (deterministic proxy). |",
        "| **Answer Correctness** | Token-level F1 between the generated answer and the reference answer. |",
        "| **Citation Accuracy** | Fraction of returned citations that point to a relevant chunk. |",
        "| **Abstention Accuracy** | Fraction of unanswerable questions correctly refused (`answered=false`). |",
        "| **False Abstention Rate** | Fraction of answerable questions the system refused. |",
        "",
        "Answer-level metrics (faithfulness, correctness, citation accuracy) are averaged",
        "over **answered** questions only; abstentions are captured by Answered Rate and",
        "False Abstention Rate instead of being scored as zero-quality answers.",
        "",
        "A chunk is treated as **relevant** when it comes from the question's source",
        "document *and* covers at least 60% of the reference answer's content words.",
        "This is a conservative, deterministic pseudo-judgement; it is not a human",
        "relevance label for every chunk (see Limitations).",
        "",
        "## Results",
        "",
        "| Metric | " + " | ".join(f"Config {s['config']}" for s in summaries) + " |",
        "|--------|" + "|".join("------" for _ in summaries) + "|",
        f"| Chunk size / overlap | " + " | ".join(f"{s['chunk_size_tokens']}/{s['chunk_overlap_tokens']}" for s in summaries) + " |",
        f"| Total chunks | " + " | ".join(str(s["total_chunks"]) for s in summaries) + " |",
        f"| Hit Rate@K | " + " | ".join(fmt(s["retrieval"]["hit_rate_at_k"]) for s in summaries) + " |",
        f"| Recall@K | " + " | ".join(fmt(s["retrieval"]["recall_at_k"]) for s in summaries) + " |",
        f"| MRR | " + " | ".join(fmt(s["retrieval"]["mrr"]) for s in summaries) + " |",
        f"| Faithfulness (proxy) | " + " | ".join(fmt(s["answer"]["faithfulness"]) for s in summaries) + " |",
        f"| Answer Correctness | " + " | ".join(fmt(s["answer"]["answer_correctness"]) for s in summaries) + " |",
        f"| Citation Accuracy | " + " | ".join(fmt(s["answer"]["citation_accuracy"]) for s in summaries) + " |",
        f"| Answered Rate | " + " | ".join(fmt(s["answer"]["answered_rate"]) for s in summaries) + " |",
        f"| Abstention Accuracy | " + " | ".join(fmt(s["answer"]["abstention_accuracy"]) for s in summaries) + " |",
        f"| Mean latency (ms) | " + " | ".join(f"{s['latency_ms']['mean']:.0f}" for s in summaries) + " |",
        f"| Median latency (ms) | " + " | ".join(f"{s['latency_ms']['p50']:.0f}" for s in summaries) + " |",
        f"| P95 latency (ms) | " + " | ".join(f"{s['latency_ms']['p95']:.0f}" for s in summaries) + " |",
        f"| Max latency (ms) | " + " | ".join(f"{max_latency.get(s['config'], 0.0):.0f}" for s in summaries) + " |",
        "",
    ]

    stalls = [
        (label, value) for label, value in max_latency.items() if value >= 300_000
    ]
    if stalls:
        detail = "; ".join(
            f"Config {label} recorded one request of {value / 1000:,.0f} s" for label, value in stalls
        )
        lines += [
            f"> **Stalled request.** {detail}. The client retried after a backoff and",
            "> the request stalled (network drop or machine suspend). The sample is kept",
            "> in the averages rather than deleted, so the mean is inflated; the median is",
            "> the more representative latency figure.",
            "",
        ]

    if comparison:
        by_label = {s["config"]: s for s in summaries}
        base = by_label.get(comparison["baseline"], summaries[0])
        candidate = by_label.get(comparison["candidate"], summaries[-1])
        lines += [
            "## Chunking configuration comparison",
            "",
            f"Config A = `{base['chunk_size_tokens']}/{base['chunk_overlap_tokens']}` vs "
            f"Config B = `{candidate['chunk_size_tokens']}/{candidate['chunk_overlap_tokens']}`.",
            "",
            "| Metric | A | B | Δ (B − A) |",
            "|--------|---|---|-----------|",
        ]
        for name, values in comparison["deltas"].items():
            lines.append(
                f"| {name} | {values['a']:.4f} | {values['b']:.4f} | {values['delta']:+.4f} |"
            )
        lines += [
            "",
            "**Interpretation:** this corpus is small (five short policy documents), so",
            "several sections are shorter than both chunk sizes and are left unchanged by",
            "the configuration. The difference in total chunks therefore comes from the",
            "two long documents (HR handbook and security policy); the analysis below",
            "focuses on those. On a larger corpus the 800/100 setting reduces the number",
            "of chunks and can either improve precision (fewer fragments) or hurt recall",
            "when a fact is split across a boundary.",
            "",
        ]

        by_label = {summary["config"]: summary for summary in summaries}
        base = by_label.get(comparison["baseline"], summaries[0])
        candidate = by_label.get(comparison["candidate"], summaries[-1])
        other = base if primary["config"] == candidate["config"] else candidate
        lines += [
            f"**Selected configuration: Config {primary['config']} "
            f"(`{primary['chunk_size_tokens']}/{primary['chunk_overlap_tokens']}`).** "
            "Selection is lexicographic on MRR, then Hit Rate@K, then answer",
            "correctness, then answered rate. The winner's scores are",
            f"MRR {primary['retrieval']['mrr']:.4f} vs {other['retrieval']['mrr']:.4f},",
            f"Hit Rate@K {primary['retrieval']['hit_rate_at_k']:.4f} vs "
            f"{other['retrieval']['hit_rate_at_k']:.4f},",
            f"answer correctness {primary['answer']['answer_correctness']:.4f} vs "
            f"{other['answer']['answer_correctness']:.4f}, and",
            f"answered rate {primary['answer']['answered_rate']:.4f} vs "
            f"{other['answer']['answered_rate']:.4f}; citation and abstention accuracy",
            "are in the table above. Latency is not used for selection because a single",
            "stalled request inflates the mean and the median difference is small",
            "relative to network variance on a five-document corpus.",
            f"`CHUNK_SIZE_TOKENS={primary['chunk_size_tokens']}` and "
            f"`CHUNK_OVERLAP_TOKENS={primary['chunk_overlap_tokens']}` are therefore the",
            f"shipped defaults; `{other['chunk_size_tokens']}/{other['chunk_overlap_tokens']}`",
            "remains the evaluated comparison arm.",
            "",
        ]

    judge = primary["judge"]
    lines += [
        "## LLM-judge validation",
        "",
        f"- Judge model: `{judge['model']}` ({'enabled' if judge['enabled'] else 'disabled'})",
        f"- Answers judged: {judge['sample_size']} (sampled deterministically from the first answered questions)",
        f"- Mean judge faithfulness: {fmt(judge['faithfulness'])}",
        f"- Mean judge correctness: {fmt(judge['correctness'])}",
        f"- Agreement with the token-F1 proxy: {fmt(judge['proxy_agreement'])}",
        "",
        "The judge is used as a *cross-check*, not as the primary metric. The table",
        "below lists the judged answers so the developer can verify a sample by hand.",
        "**Human spot-check status: pending developer review** (tick the box only after",
        "reading the answer against the reference and the source document).",
        "",
        "| ID | Reference (short) | Generated answer (short) | Judge correctness | Judge verdict | Human OK |",
        "|----|-------------------|--------------------------|-------------------|---------------|----------|",
    ]
    for record in data["configs"][primary["config"]]["results"]:
        judged = record.get("judge")
        if not judged:
            continue
        lines.append(
            f"| {record['id']} | {record['reference'][:70]} | {record['answer'][:70]} "
            f"| {judged['correctness']:.2f} | {judged['verdict']} | ☐ |"
        )
    if not judge["sample_size"]:
        lines.append(
            "| — | — | No judged answers were recorded (judge disabled, or every judge call failed). | — | — | ☐ |"
        )

    lines += [
        "",
        f"## Per-question results (Config {primary['config']})",
        "",
        "| ID | Source | Answered | Hit@K | MRR | Correctness | Faithfulness | Citations | Latency |",
        "|----|--------|----------|-------|-----|-------------|--------------|-----------|---------|",
    ]
    for record in data["configs"][primary["config"]]["results"]:
        if record["type"] != "answerable":
            continue
        lines.append(
            f"| {record['id']} | {record['source_doc']} | {'✅' if record['answered'] else '❌'} "
            f"| {'✅' if record['hit_at_k'] else '❌'} | {record['mrr']:.2f} "
            f"| {record['answer_correctness']:.2f} | {record['faithfulness']:.2f} "
            f"| {record['num_citations']} | {record['latency_ms']:.0f}ms |"
        )

    lines += [
        "",
        f"## Unanswerable questions (Config {primary['config']})",
        "",
        "| ID | Question | Abstained | Answer (short) |",
        "|----|----------|-----------|----------------|",
    ]
    for record in data["configs"][primary["config"]]["results"]:
        if record["type"] != "unanswerable":
            continue
        answer = (record.get("answer") or "").replace("|", "/")[:110]
        lines.append(
            f"| {record['id']} | {record['question']} "
            f"| {'✅' if record.get('abstain_correct') else '❌'} | {answer} |"
        )

    lines += [
        "",
        "## Failure analysis",
        "",
    ]
    if primary["failures"]:
        lines.append(
            f"The primary configuration had **{len(primary['failures'])} failing "
            f"answerable questions** out of {primary['answerable_count']}."
        )
        lines.append("")
        lines.append("| ID | Reasons | Generated answer (short) |")
        lines.append("|----|---------|--------------------------|")
        for failure in primary["failures"]:
            reasons = "; ".join(failure["reasons"])
            answer = (failure["answer"] or "(abstained)").replace("|", "/")[:160]
            lines.append(f"| {failure['id']} | {reasons} | {answer} |")
        causes: dict[str, int] = {}
        for failure in primary["failures"]:
            for reason in failure["reasons"]:
                key = reason.split("(")[0].strip()
                causes[key] = causes.get(key, 0) + 1
        ordered = sorted(causes.items(), key=lambda item: item[1], reverse=True)
        lines += [
            "",
            "**Failure causes by frequency:** "
            + ", ".join(f"{name} ({count})" for name, count in ordered)
            + ".",
            "Retrieval-caused failures (no relevant chunk in top-K) are addressed by",
            "chunking size/overlap or by raising top-K; generation-caused failures",
            "(abstained, low correctness, missing citation) are addressed in the",
            "grounding prompt. The generated answer is shown above so the two can be",
            "told apart without re-running the evaluation.",
        ]
    else:
        lines.append(
            "No answerable question failed the automatic checks: every question "
            "retrieved a relevant chunk, produced a citation, and matched the "
            "reference sufficiently."
        )

    lines += [
        "",
        "## Limitations (read before quoting these numbers)",
        "",
        "1. **Small corpus.** Five short documents (~2.5k tokens each) mean retrieval",
        "   differences between chunking configurations are modest. The comparison is",
        "   real but not statistically strong.",
        "2. **Proxy metrics.** Faithfulness and correctness use token overlap, not a",
        "   semantic judge. The optional LLM judge is reported separately and may",
        "   disagree; the table above supports a manual check.",
        "3. **Pseudo-relevance.** Retrieval metrics rely on document + reference-token",
        "   coverage, not per-chunk human labels.",
        "4. **No OCR.** Scanned/image-only PDFs are rejected with `400`; OCR is a",
        "   documented limitation, not a hidden failure.",
        "5. **Single run.** One run per configuration; no confidence intervals.",
        "6. **Judge sample is not stratified.** The LLM judge scores a prefix of the",
        "   answered questions, which over-represents the first documents in the run.",
        "7. **Latency is environment-dependent.** Calls go to Qdrant Cloud and Groq over",
        "   the public internet; observed retrieval latency varied from ~1 s to ~40 s",
        "   during development. A request affected by a client-side stall is kept and",
        "   flagged above instead of being silently deleted, so treat latency columns as",
        "   indicative only.",
        "",
        "## Reproduce",
        "",
        "```bash",
        "python evals/run_eval.py",
        "```",
        "",
        "The run uses isolated storage (`data/eval/`) and isolated Qdrant",
        "collections (`rag_eval_*`), so it never modifies the working collection.",
        "",
    ]

    EVAL_MD_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"\nEVAL.md written -> {EVAL_MD_PATH}")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

KEEP_VECTORS = False


def parse_configs(raw: str) -> list[tuple[str, int, int]]:
    configs: list[tuple[str, int, int]] = []
    for index, item in enumerate(raw.split(",")):
        item = item.strip()
        if not item:
            continue
        try:
            size_text, overlap_text = item.split("/")
            size, overlap = int(size_text), int(overlap_text)
        except ValueError as exc:
            raise SystemExit(
                f"Invalid --configs value '{item}'. Expected e.g. '500/80,800/100'."
            ) from exc
        label = chr(ord("A") + index)
        configs.append((label, size, overlap))
    return configs


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the reproducible RAG evaluation.")
    parser.add_argument(
        "--configs",
        default=DEFAULT_CONFIGS,
        help="Comma-separated chunk_size/overlap pairs (default: 500/80,800/100)",
    )
    parser.add_argument("--top-k", type=int, default=DEFAULT_TOP_K)
    parser.add_argument("--limit", type=int, default=0, help="Limit questions per config (smoke runs)")
    parser.add_argument("--no-judge", action="store_true", help="Skip LLM judge calls")
    parser.add_argument(
        "--judge-sample",
        type=int,
        default=DEFAULT_JUDGE_SAMPLE,
        help="Number of answered questions to send to the LLM judge per config",
    )
    parser.add_argument(
        "--keep-vectors",
        action="store_true",
        help="Keep the evaluation Qdrant collections after the run",
    )
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Reuse chunking configurations already present in evals/eval_results.json",
    )
    parser.add_argument(
        "--report-only",
        action="store_true",
        help="Rewrite EVAL.md from evals/eval_results.json without calling any API",
    )
    args = parser.parse_args()

    if args.report_only:
        if not RESULTS_PATH.exists():
            raise SystemExit(f"No results to report: {RESULTS_PATH}")
        data = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
        write_eval_md(data)
        return

    global KEEP_VECTORS
    KEEP_VECTORS = args.keep_vectors

    if not DATASET_PATH.exists():
        raise SystemExit(f"Dataset not found: {DATASET_PATH}")
    if not SAMPLE_DOCS_DIR.is_dir():
        raise SystemExit(f"Sample documents not found: {SAMPLE_DOCS_DIR}")

    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    questions = dataset["questions"]
    if args.limit > 0:
        answerable = [q for q in questions if q["type"] == "answerable"][: args.limit]
        unanswerable = [q for q in questions if q["type"] == "unanswerable"][: max(1, args.limit // 4)]
        questions = answerable + unanswerable

    config_specs = parse_configs(args.configs)
    print(f"RAG evaluation: {len(questions)} questions, {len(config_specs)} config(s)")

    started = datetime.now(timezone.utc)
    requested = [
        {"label": label, "chunk_size": size, "chunk_overlap": overlap}
        for label, size, overlap in config_specs
    ]

    def build_payload(configs: dict[str, dict]) -> dict:
        return {
            "generated_at": started.isoformat(),
            "dataset": {
                "path": str(DATASET_PATH.relative_to(ROOT)),
                "total_questions": len(dataset["questions"]),
                "answerable_count": sum(1 for q in dataset["questions"] if q["type"] == "answerable"),
                "unanswerable_count": sum(1 for q in dataset["questions"] if q["type"] == "unanswerable"),
            },
            "requested_configs": requested,
            "configs": configs,
            "comparison": compare(configs),
            "complete": len(configs) == len(config_specs),
        }

    def checkpoint(configs: dict[str, dict]) -> None:
        """Persist completed work so an upstream outage never loses a config."""
        RESULTS_PATH.write_text(
            json.dumps(build_payload(configs), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

    # Resume support: reuse any configuration whose chunk parameters already
    # have a completed result, so a run interrupted by provider quota can be
    # finished without paying for the same questions twice.
    previous: dict[str, dict] = {}
    if args.resume and RESULTS_PATH.exists():
        stored = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
        previous = stored.get("configs", {})
        if previous:
            print(f"  resume: reusing {len(previous)} completed config(s)")

    config_results: dict[str, dict] = {}
    for label, size, overlap in config_specs:
        reused = next(
            (
                cfg
                for cfg in previous.values()
                if cfg["summary"]["chunk_size_tokens"] == size
                and cfg["summary"]["chunk_overlap_tokens"] == overlap
                and cfg["summary"].get("total_questions") == len(questions)
            ),
            None,
        )
        if reused is not None:
            # Keep the label consistent with the current run's ordering.
            reused = {
                "summary": {**reused["summary"], "config": label},
                "results": reused["results"],
            }
            config_results[label] = reused
            print(
                f"  config {size}/{overlap} already complete "
                f"({reused['summary'].get('timestamp')}) -> reused"
            )
            continue

        try:
            config_results[label] = evaluate_config(
                label,
                size,
                overlap,
                questions,
                top_k=args.top_k,
                use_judge=not args.no_judge,
                judge_sample=args.judge_sample,
            )
        except Exception:
            # Keep every completed config on disk before surfacing the failure.
            if config_results:
                checkpoint(config_results)
                print(
                    f"Partial results written -> {RESULTS_PATH} "
                    f"({len(config_results)} config(s) completed)"
                )
            raise
        checkpoint(config_results)
        print(f"Checkpoint written -> {RESULTS_PATH}")

    data = build_payload(config_results)
    checkpoint(config_results)
    print(f"Results written -> {RESULTS_PATH}")
    write_eval_md(data)

    if not data["complete"]:
        missing = len(config_specs) - len(config_results)
        print(
            f"! Report covers {len(config_results)} of {len(config_specs)} configs "
            f"({missing} missing). Re-run with --resume to finish."
        )


if __name__ == "__main__":
    try:
        main()
    except httpx.HTTPError as exc:
        raise SystemExit(f"HTTP error during evaluation: {exc}") from exc
