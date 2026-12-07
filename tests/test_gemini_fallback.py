"""Tests for core.gemini MODEL_CHAIN fallback and SSE streaming."""

import json
from types import SimpleNamespace
from core.gemini import MODEL_CHAIN, stream_multimodal_response


class FakeHttpError(Exception):
    def __init__(self, code: int, message: str = "error"):
        super().__init__(f"{code} {message}")
        self.code = code


def _parse_sse(events: list[str]) -> list[tuple[str, dict]]:
    parsed = []
    for frame in events:
        event_name = ""
        data_json = "{}"
        for line in frame.strip().splitlines():
            if line.startswith("event:"):
                event_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_json = line.split(":", 1)[1].strip()
        parsed.append((event_name, json.loads(data_json)))
    return parsed


def test_fallback_on_429_and_503():
    calls = []

    class FakeModels:
        def generate_content_stream(self, model, contents, config):
            calls.append(model)
            if model == MODEL_CHAIN[0]:
                raise FakeHttpError(429, "RESOURCE_EXHAUSTED")
            if model == MODEL_CHAIN[1]:
                raise FakeHttpError(503, "UNAVAILABLE")
            yield SimpleNamespace(text="Hello ")
            yield SimpleNamespace(text="world")

    fake_client = SimpleNamespace(models=FakeModels())
    raw_events = list(
        stream_multimodal_response(
            prompt="Hi",
            preferred_model=MODEL_CHAIN[0],
            client=fake_client,
        )
    )
    events = _parse_sse(raw_events)

    assert calls == [MODEL_CHAIN[0], MODEL_CHAIN[1], MODEL_CHAIN[2]]
    tokens = [d["text"] for e, d in events if e == "token"]
    assert "".join(tokens) == "Hello world"

    meta = [d for e, d in events if e == "meta"][0]
    assert meta["model"] == MODEL_CHAIN[2]
    assert meta["fallback"] is True
    assert events[-1][0] == "done"


def test_all_models_404_returns_friendly_error():
    class FakeModels:
        def generate_content_stream(self, model, contents, config):
            raise FakeHttpError(404, "NOT_FOUND")

    fake_client = SimpleNamespace(models=FakeModels())
    events = _parse_sse(
        list(stream_multimodal_response(prompt="Hi", client=fake_client))
    )
    error_events = [d for e, d in events if e == "error"]
    assert len(error_events) == 1
    assert "unavailable" in error_events[0]["message"].lower()
    assert events[-1][0] == "done"
