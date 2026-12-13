"""Tests for YouTube Question & Topic Navigator."""

from fastapi.testclient import TestClient
import pytest

from core.youtube import extract_video_id, find_question_timestamps, format_timestamp
import server

CSRF_HEADERS = {"X-Requested-With": "Percepta"}


def test_extract_video_id_formats():
    assert extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert extract_video_id("https://youtu.be/dQw4w9WgXcQ?t=42") == "dQw4w9WgXcQ"
    assert extract_video_id("https://www.youtube.com/live/dQw4w9WgXcQ?feature=share") == "dQw4w9WgXcQ"
    assert extract_video_id("dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    with pytest.raises(ValueError):
        extract_video_id("https://example.com/not-youtube")


def test_format_timestamp():
    assert format_timestamp(65) == "01:05"
    assert format_timestamp(3661) == "1:01:01"


def test_find_question_timestamps_fallback():
    segments = [
        {"start": 10.0, "duration": 4.0, "text": "Welcome to the lecture on arrays."},
        {"start": 185.0, "duration": 5.0, "text": "Now let us solve Question 30 on binary search."},
        {"start": 400.0, "duration": 4.0, "text": "Moving to Question 31."},
    ]
    res = find_question_timestamps(segments, "Question 30", gemini_provider=None)
    assert res["found"] is True
    assert res["matches"][0]["start_seconds"] == 185
    assert res["matches"][0]["timestamp"] == "03:05"


def test_youtube_navigate_endpoint(monkeypatch):
    sample_segments = [
        {"start": 0.0, "duration": 3.0, "text": "Intro"},
        {"start": 120.0, "duration": 5.0, "text": "Question 30 starts here with profit and loss."},
    ]
    monkeypatch.setattr(server, "fetch_transcript", lambda vid: sample_segments)

    class _DummyGemini:
        def is_available(self):
            return False

    monkeypatch.setattr(server, "get_provider", lambda name: _DummyGemini())

    client = TestClient(server.app)
    r = client.post(
        "/api/youtube/navigate",
        json={"url": "https://youtu.be/dQw4w9WgXcQ", "query": "Question 30"},
        headers=CSRF_HEADERS,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["video_id"] == "dQw4w9WgXcQ"
    assert body["found"] is True
    assert body["matches"][0]["start_seconds"] == 120
    assert body["matches"][0]["timestamp"] == "02:00"

    bad = client.post(
        "/api/youtube/navigate",
        json={"url": "https://not-a-yt-link.com", "query": "Q1"},
        headers=CSRF_HEADERS,
    )
    assert bad.status_code == 400
