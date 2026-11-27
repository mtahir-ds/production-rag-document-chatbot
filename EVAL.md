# EVAL.md — RAG Pipeline Evaluation Report

> Generated: 2026-11-27T15:04:40.131699+00:00

This report is generated automatically by `python evals/run_eval.py`.
Every number below comes from a real run of the FastAPI application against
`evals/golden_qa_dataset.json` (28 answerable,
8 unanswerable questions) over the five
`sample_docs/` documents. No metric is hand-written.

Generation provider for this run: **groq** (`openai/gpt-oss-20b`), top-K = 5.

## How the evaluation works

1. The harness starts the real application in-process with `TestClient`
   (real Gemini embeddings, real Qdrant, real LLM generation).
2. It uploads all five sample documents through `POST /api/documents/upload`
   into an isolated evaluation collection, so your working data is untouched.
3. It sends every golden question to `POST /api/chat/ask`.
4. It repeats the same pipeline for each chunking configuration.

## Metric definitions

| Metric | Definition |
|--------|------------|
| **Hit Rate@K** | Fraction of answerable questions with at least one relevant chunk in the top-K results. |
| **Recall@K** | Relevant chunks retrieved ÷ all relevant chunks in the corpus, averaged per question. |
| **MRR** | Mean reciprocal rank of the first relevant chunk (1.0 = always ranked first). |
| **Faithfulness** | Fraction of answer content words that appear in the retrieved context (deterministic proxy). |
| **Answer Correctness** | Token-level F1 between the generated answer and the reference answer. |
| **Citation Accuracy** | Fraction of returned citations that point to a relevant chunk. |
| **Abstention Accuracy** | Fraction of unanswerable questions correctly refused (`answered=false`). |
| **False Abstention Rate** | Fraction of answerable questions the system refused. |

Answer-level metrics (faithfulness, correctness, citation accuracy) are averaged
over **answered** questions only; abstentions are captured by Answered Rate and
False Abstention Rate instead of being scored as zero-quality answers.

A chunk is treated as **relevant** when it comes from the question's source
document *and* covers at least 60% of the reference answer's content words.
This is a conservative, deterministic pseudo-judgement; it is not a human
relevance label for every chunk (see Limitations).

## Results

| Metric | Config A | Config B |
|--------|------|------|
| Chunk size / overlap | 500/80 | 800/100 |
| Total chunks | 25 | 23 |
| Hit Rate@K | 0.9286 | 0.9643 |
| Recall@K | 0.8929 | 0.9464 |
| MRR | 0.7494 | 0.7952 |
| Faithfulness (proxy) | 0.8029 | 0.8024 |
| Answer Correctness | 0.6031 | 0.6040 |
| Citation Accuracy | 1.0000 | 1.0000 |
| Answered Rate | 0.8929 | 0.9643 |
| Abstention Accuracy | 1.0000 | 1.0000 |
| Mean latency (ms) | 13445 | 89834 |
| Median latency (ms) | 11854 | 13848 |
| P95 latency (ms) | 27228 | 34892 |
| Max latency (ms) | 34120 | 2153745 |

> **Stalled request.** Config B recorded one request of 2,154 s. The client retried after a backoff and
> the request stalled (network drop or machine suspend). The sample is kept
> in the averages rather than deleted, so the mean is inflated; the median is
> the more representative latency figure.

## Chunking configuration comparison

Config A = `500/80` vs Config B = `800/100`.

| Metric | A | B | Δ (B − A) |
|--------|---|---|-----------|
| retrieval.hit_rate_at_k | 0.9286 | 0.9643 | +0.0357 |
| retrieval.recall_at_k | 0.8929 | 0.9464 | +0.0535 |
| retrieval.mrr | 0.7494 | 0.7952 | +0.0458 |
| answer.faithfulness | 0.8029 | 0.8024 | -0.0005 |
| answer.answer_correctness | 0.6031 | 0.6040 | +0.0009 |
| answer.citation_accuracy | 1.0000 | 1.0000 | +0.0000 |
| answer.answered_rate | 0.8929 | 0.9643 | +0.0714 |
| answer.abstention_accuracy | 1.0000 | 1.0000 | +0.0000 |

**Interpretation:** this corpus is small (five short policy documents), so
several sections are shorter than both chunk sizes and are left unchanged by
the configuration. The difference in total chunks therefore comes from the
two long documents (HR handbook and security policy); the analysis below
focuses on those. On a larger corpus the 800/100 setting reduces the number
of chunks and can either improve precision (fewer fragments) or hurt recall
when a fact is split across a boundary.

## LLM-judge validation

- Judge model: `openai/gpt-oss-20b` (enabled)
- Answers judged: 4 (sampled deterministically from the first answered questions)
- Mean judge faithfulness: 0.5000
- Mean judge correctness: 1.0000
- Agreement with the token-F1 proxy: 1.0000

The judge is used as a *cross-check*, not as the primary metric. The table
below lists the judged answers so the developer can verify a sample by hand.
**Human spot-check status: pending developer review** (tick the box only after
reading the answer against the reference and the source document).

| ID | Reference (short) | Generated answer (short) | Judge correctness | Judge verdict | Human OK |
|----|-------------------|--------------------------|-------------------|---------------|----------|
| Q01 | Full-time employees receive 21 paid leave days per year. | A full‑time employee receives 21 paid leave days per year [hr_policy.p | 1.00 | correct | ☐ |
| Q02 | TechNova covers 80% of the health insurance premium. Dependent coverag | TechNova covers 80% of the health insurance premium for employees [hr_ | 1.00 | correct | ☐ |
| Q03 | The company contributes 10% of gross salary to the Provident Fund. The | The company contributes 10% of gross salary to the Provident Fund [hr_ | 1.00 | partial | ☐ |
| Q04 | The annual bonus (up to 15% of base salary) is paid in March and requi | The annual bonus is paid in March, and employees must have a performan | 1.00 | correct | ☐ |

## Per-question results (Config A)

| ID | Source | Answered | Hit@K | MRR | Correctness | Faithfulness | Citations | Latency |
|----|--------|----------|-------|-----|-------------|--------------|-----------|---------|
| Q01 | hr_policy.pdf | ✅ | ✅ | 1.00 | 0.64 | 0.77 | 1 | 5885ms |
| Q02 | hr_policy.pdf | ✅ | ✅ | 1.00 | 0.55 | 0.82 | 1 | 4996ms |
| Q03 | hr_policy.pdf | ✅ | ✅ | 1.00 | 0.67 | 0.82 | 1 | 9038ms |
| Q04 | hr_policy.pdf | ✅ | ✅ | 1.00 | 0.54 | 0.71 | 1 | 8636ms |
| Q05 | hr_policy.pdf | ✅ | ✅ | 1.00 | 0.71 | 0.82 | 1 | 15118ms |
| Q06 | hr_policy.pdf | ✅ | ✅ | 0.33 | 0.64 | 0.69 | 1 | 34120ms |
| Q07 | hr_policy.pdf | ❌ | ❌ | 0.00 | 0.00 | 0.00 | 0 | 3428ms |
| Q08 | remote_work_policy.docx | ✅ | ✅ | 0.20 | 0.54 | 0.77 | 1 | 11729ms |
| Q09 | remote_work_policy.docx | ✅ | ✅ | 0.20 | 0.35 | 0.83 | 1 | 19224ms |
| Q10 | remote_work_policy.docx | ✅ | ✅ | 1.00 | 0.58 | 0.93 | 1 | 10493ms |
| Q11 | remote_work_policy.docx | ✅ | ✅ | 0.50 | 0.59 | 0.88 | 1 | 12090ms |
| Q12 | remote_work_policy.docx | ✅ | ✅ | 1.00 | 0.65 | 0.94 | 1 | 8259ms |
| Q13 | security_policy.txt | ✅ | ✅ | 1.00 | 0.40 | 0.77 | 1 | 17657ms |
| Q14 | security_policy.txt | ✅ | ✅ | 1.00 | 0.48 | 0.75 | 1 | 21649ms |
| Q15 | security_policy.txt | ✅ | ✅ | 1.00 | 1.00 | 0.90 | 1 | 13902ms |
| Q16 | security_policy.txt | ✅ | ✅ | 0.50 | 1.00 | 1.00 | 1 | 17655ms |
| Q17 | security_policy.txt | ✅ | ✅ | 0.25 | 0.60 | 0.69 | 1 | 21822ms |
| Q18 | travel_expense_policy.md | ✅ | ✅ | 1.00 | 0.55 | 0.77 | 1 | 5318ms |
| Q19 | travel_expense_policy.md | ✅ | ✅ | 1.00 | 0.56 | 0.69 | 1 | 10129ms |
| Q20 | travel_expense_policy.md | ✅ | ✅ | 0.50 | 0.50 | 0.89 | 1 | 11854ms |
| Q21 | travel_expense_policy.md | ✅ | ✅ | 1.00 | 0.38 | 0.74 | 2 | 7157ms |
| Q22 | hr_policy.pdf | ✅ | ✅ | 1.00 | 0.55 | 0.77 | 1 | 23966ms |
| Q23 | onboarding_guide.pdf | ✅ | ✅ | 1.00 | 0.78 | 0.88 | 1 | 27228ms |
| Q24 | onboarding_guide.pdf | ✅ | ✅ | 1.00 | 0.38 | 0.77 | 1 | 7212ms |
| Q25 | onboarding_guide.pdf | ✅ | ✅ | 1.00 | 0.84 | 0.78 | 1 | 18603ms |
| Q26 | onboarding_guide.pdf | ❌ | ❌ | 0.00 | 0.00 | 0.00 | 0 | 7490ms |
| Q27 | hr_policy.pdf | ❌ | ✅ | 0.50 | 0.27 | 0.45 | 0 | 18351ms |
| Q28 | travel_expense_policy.md | ✅ | ✅ | 1.00 | 0.62 | 0.71 | 1 | 3455ms |

## Unanswerable questions (Config A)

| ID | Question | Abstained | Answer (short) |
|----|----------|-----------|----------------|
| Q29 | What is TechNova's policy on employee stock options or equity grants? | ✅ | The uploaded documents do not contain enough information to answer the question. |
| Q30 | What is the company's official stance on office pets or pet-friendly workplaces? | ✅ | The uploaded documents do not contain enough information to answer the question. |
| Q31 | Does TechNova offer a sabbatical leave program for long-term employees? | ✅ | The uploaded documents do not contain enough information to determine whether TechNova offers a sabbatical lea |
| Q32 | What is TechNova's parental leave policy for adoptive parents? | ✅ | The uploaded documents do not contain enough information to answer this question. |
| Q33 | What is the company cafeteria menu and are meal subsidies provided? | ✅ | The uploaded documents do not contain enough information to answer that question. |
| Q34 | How does TechNova handle disputes between employees through mediation or arbitration? | ✅ | The uploaded documents do not contain enough information to answer the question. |
| Q35 | What is TechNova's policy on using personal AI tools like ChatGPT or Copilot for work tasks? | ✅ | The uploaded documents do not contain enough information to answer the question. |
| Q36 | What is the company's flexi-time or compressed workweek policy? | ✅ | The uploaded documents do not contain enough information to answer that question. |

## Failure analysis

The primary configuration had **6 failing answerable questions** out of 28.

| ID | Reasons | Generated answer (short) |
|----|---------|--------------------------|
| Q07 | no relevant chunk in top-K; abstained on an answerable question | The uploaded documents do not contain enough information to answer this question. |
| Q09 | low answer correctness (0.35) | Friday is the mandatory office day for all TechNova staff [remote_work_policy.docx, Section 1 - Eligibility]. |
| Q21 | low answer correctness (0.38) | The reimbursement rate for using a personal vehicle for business travel is PKR 18 per kilometer [travel_expense_policy.md, Section: 9. Mileage & Local Transport |
| Q24 | low answer correctness (0.38) | A new employee must enroll in health insurance within the first 30 days of joining [onboarding_guide.pdf, Page 1]. |
| Q26 | no relevant chunk in top-K; abstained on an answerable question | The uploaded documents do not contain enough information to answer the question. |
| Q27 | abstained on an answerable question | The uploaded documents do not contain enough information to determine the required notice period for unpaid leave. |

**Failure causes by frequency:** abstained on an answerable question (3), low answer correctness (3), no relevant chunk in top-K (2).
Retrieval-caused failures (no relevant chunk in top-K) are addressed by
chunking size/overlap or by raising top-K; generation-caused failures
(abstained, low correctness, missing citation) are addressed in the
grounding prompt. The generated answer is shown above so the two can be
told apart without re-running the evaluation.

## Limitations (read before quoting these numbers)

1. **Small corpus.** Five short documents (~2.5k tokens each) mean retrieval
   differences between chunking configurations are modest. The comparison is
   real but not statistically strong.
2. **Proxy metrics.** Faithfulness and correctness use token overlap, not a
   semantic judge. The optional LLM judge is reported separately and may
   disagree; the table above supports a manual check.
3. **Pseudo-relevance.** Retrieval metrics rely on document + reference-token
   coverage, not per-chunk human labels.
4. **No OCR.** Scanned/image-only PDFs are rejected with `400`; OCR is a
   documented limitation, not a hidden failure.
5. **Single run.** One run per configuration; no confidence intervals.
6. **Judge sample is not stratified.** The LLM judge scores a prefix of the
   answered questions, which over-represents the first documents in the run.
7. **Latency is environment-dependent.** Calls go to Qdrant Cloud and Groq over
   the public internet; observed retrieval latency varied from ~1 s to ~40 s
   during development. A request affected by a client-side stall is kept and
   flagged above instead of being silently deleted, so treat latency columns as
   indicative only.

## Reproduce

```bash
python evals/run_eval.py
```

The run uses isolated storage (`data/eval/`) and isolated Qdrant
collections (`rag_eval_*`), so it never modifies the working collection.
