"""Tests for provider availability, pre-token fallback, and incomplete stream handling."""

from types import SimpleNamespace
from fastapi.testclient import TestClient
from config import PROVIDER_MODELS
from core.providers.gemini import GeminiProvider
import server


class FakeError(Exception):
    def __init__(self, code: int, msg: str = "error"):
        super().__init__(f"{code} {msg}")
        self.code = code


def test_provider_availability_from_env(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-gem")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "")

    assert GeminiProvider().is_available() is True
    assert server.PROVIDERS["anthropic"].is_available() is False
    assert server.PROVIDERS["openai"].is_available() is False


def test_fallback_only_before_first_token():
    calls = []

    class FakeModels:
        def generate_content_stream(self, model, contents, config):
            calls.append(model)
            if model == PROVIDER_MODELS["gemini"][0]:
                raise FakeError(429, "RESOURCE_EXHAUSTED")
            yield SimpleNamespace(text="ok", candidates=[])

    fake_client = SimpleNamespace(models=FakeModels())
    events = list(
        GeminiProvider().stream(
            messages=[{"role": "user", "content": "hi"}],
            attachments={},
            model=PROVIDER_MODELS["gemini"][0],
            client_override=fake_client,
        )
    )
    assert calls == [PROVIDER_MODELS["gemini"][0], PROVIDER_MODELS["gemini"][1]]
    assert events[-1]["event"] == "done"


def test_no_fallback_after_first_token():
    calls = []

    class FakeModels:
        def generate_content_stream(self, model, contents, config):
            calls.append(model)
            yield SimpleNamespace(text="partial", candidates=[])
            raise FakeError(503, "UNAVAILABLE")

    fake_client = SimpleNamespace(models=FakeModels())
    events = list(
        GeminiProvider().stream(
            messages=[{"role": "user", "content": "hi"}],
            attachments={},
            model=PROVIDER_MODELS["gemini"][0],
            client_override=fake_client,
        )
    )
    assert calls == [PROVIDER_MODELS["gemini"][0]]
    assert events[0] == {"event": "token", "text": "partial"}
    assert events[1]["event"] == "error"


def test_stream_without_done_produces_error_event(monkeypatch):
    class BrokenProvider:
        capabilities = {"vision": True, "audio": True, "files": True}

        def is_available(self):
            return True

        def stream(self, **_kwargs):
            yield {"event": "token", "text": "halfway"}
            # Ends without yielding done

    monkeypatch.setitem(server.PROVIDERS, "gemini", BrokenProvider())
    client = TestClient(server.app)
    res = client.post(
        "/api/chat",
        data={"prompt": "hi", "provider": "gemini", "model": "gemini-3.5-flash-lite"},
        headers={"X-Requested-With": "Percepta"},
    )
    assert "event: error" in res.text
