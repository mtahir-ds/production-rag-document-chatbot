# Demo video

`documind_walkthrough.mp4` — **6:52**, 1440×1020, H.264, 7.0 MB.

This is an **automated, captioned walkthrough** of the running service, not a
narrated screen recording. Every frame is a real capture from the application,
Swagger UI or real command output. The recording was driven with Playwright at a
1440×900 viewport against a clean demo database.

Generation used `openai/gpt-oss-20b` because the free-tier daily token budget for
`openai/gpt-oss-120b` was exhausted during recording. The shipped default remains
`openai/gpt-oss-120b`; the title card and `EVAL.md` state the substitution.

## What it covers

1. Clean start, empty-index question and clean abstention.
2. PDF and DOCX upload through the real ingestion pipeline.
3. Three grounded answers with inline citations and the retrieved-chunks panel
   (chunk text, count and per-chunk similarity scores).
4. An unanswerable question that abstains.
5. Deleting a document, then showing that its content is no longer retrievable.
6. Input guardrails: off-topic, prompt injection and jailbreak.
7. Upload errors: `415`, `409` duplicate and `400` empty PDF.
8. Bonus B1 signup/login, B3 metrics, B5 TXT/MD/PPTX and B6 document guardrails.
9. Swagger UI, including `422` validation for an empty and an over-length question.
10. The measured evaluation, the testing approach and the stated limitations.

## Recording note

The brief asks for a 10–15 minute walkthrough. This captioned version is shorter
and has no spoken explanation. It covers every checklist item, but a narrated
recording following [`../DEMO_SCRIPT.md`](../DEMO_SCRIPT.md) would demonstrate
system understanding more directly for M15. The MP4 is committed so the project
has a working demo even if a narrated re-recording is not possible.
