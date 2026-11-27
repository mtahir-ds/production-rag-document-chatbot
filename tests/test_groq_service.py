"""Offline unit tests for the Groq generation provider (no network calls)."""

import asyncio
import json
from types import SimpleNamespace

import pytest

from app.config import Settings
from app.schemas import RetrievedChunk
from app.services.exceptions import ExternalServiceError
from app.services.groq_service import GroqGenerationService, _build_prompt

MODEL = "openai/gpt-oss-120b"


def _settings(**overrides) -> Settings:
    base = {
        "groq_api_key": "test-key",
        "groq_model": MODEL,
        "llm_provider": "groq",
        "api_max_retries": 0,
        "api_timeout_seconds": 5,
    }
    base.update(overrides)
    return Settings(**base)


def _chunk() -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id="chunk_1",
        document_id="doc_1",
        filename="hr_policy.pdf",
        page_or_section="Page 1",
        chunk_position=0,
        text="Full-time employees receive 21 paid leave days per year.",
        similarity_score=0.87,
    )


class _FakeCompletions:
    def __init__(self, content: str, calls: list[dict]) -> None:
        self._content = content
        self._calls = calls

    def create(self, **kwargs):
        self._calls.append(kwargs)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=self._content))],
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=50),
        )


class _FakeClient:
    def __init__(self, content: str) -> None:
        self.calls: list[dict] = []
        self.chat = SimpleNamespace(completions=_FakeCompletions(content, self.calls))


def _service_with(content: str, **overrides) -> tuple[GroqGenerationService, _FakeClient]:
    service = GroqGenerationService(_settings(**overrides))
    client = _FakeClient(content)
    service._client = client
    return service, client


def test_prompt_contains_chunk_metadata_and_question() -> None:
    prompt = _build_prompt("How much leave?", [_chunk()])

    assert 'chunk_id="chunk_1"' in prompt
    assert 'filename="hr_policy.pdf"' in prompt
    assert 'page_or_section="Page 1"' in prompt
    assert "21 paid leave days" in prompt
    assert "<user_question>\nHow much leave?\n</user_question>" in prompt


def test_groq_parses_grounded_answer_and_computes_cost() -> None:
    payload = {
        "answered": True,
        "answer": "Full-time employees receive 21 days [hr_policy.pdf, Page 1].",
        "cited_chunk_ids": ["chunk_1"],
    }
    service, client = _service_with(json.dumps(payload))

    result = asyncio.run(service.generate_answer(question="How much leave?", chunks=[_chunk()]))

    assert result.answered is True
    assert result.cited_chunk_ids == ["chunk_1"]
    assert result.model_used == MODEL
    assert result.prompt_tokens == 100
    assert result.completion_tokens == 50
    # 100/1M * 0.15 + 50/1M * 0.75 = 0.0000525
    assert result.estimated_cost_usd == pytest.approx(0.0000525)
    assert client.calls[0]["model"] == MODEL
    assert client.calls[0]["response_format"] == {"type": "json_object"}


def test_groq_passes_abstention_through() -> None:
    payload = {"answered": False, "answer": "Not in documents.", "cited_chunk_ids": []}
    service, _ = _service_with(json.dumps(payload))

    result = asyncio.run(service.generate_answer(question="Sabbatical?", chunks=[_chunk()]))

    assert result.answered is False
    assert result.cited_chunk_ids == []


def test_groq_missing_api_key_raises_external_service_error() -> None:
    service = GroqGenerationService(_settings(groq_api_key=""))

    with pytest.raises(ExternalServiceError) as excinfo:
        asyncio.run(service.generate_answer(question="Q?", chunks=[_chunk()]))

    assert "GROQ_API_KEY" in excinfo.value.detail


def test_groq_invalid_json_is_retried_then_fails_cleanly() -> None:
    service, client = _service_with("this is not json", api_max_retries=1)

    with pytest.raises(ExternalServiceError) as excinfo:
        asyncio.run(service.generate_answer(question="Q?", chunks=[_chunk()]))

    assert "temporarily unavailable" in excinfo.value.detail
    assert len(client.calls) == 2  # initial attempt + one retry
