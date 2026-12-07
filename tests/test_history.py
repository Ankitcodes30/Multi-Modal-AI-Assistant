"""Tests for core.history pure history builder."""

from core.history import build_history


def test_roles_and_image_placeholder():
    msgs = [
        {"role": "user", "content": "What is this?", "has_image": True, "image_b64": "YWJj"},
        {"role": "assistant", "content": "It is a cat."},
        {"role": "user", "content": "yes"},
    ]
    res = build_history(msgs)
    assert res["messages"] == [
        {"role": "user", "content": "[image attached] What is this?"},
        {"role": "model", "content": "It is a cat."},
        {"role": "user", "content": "yes"},
    ]
    assert res["recent_image_b64"] == "YWJj"


def test_ten_turn_cap_and_skips_incomplete():
    msgs = []
    for i in range(15):
        msgs.append({"role": "user", "content": f"u{i}"})
        msgs.append({"role": "assistant", "content": f"a{i}"})
    msgs.append({"role": "assistant", "content": "partial...", "incomplete": True})

    res = build_history(msgs, max_turns=10)
    assert len(res["messages"]) == 20
    assert res["messages"][0]["content"] == "u5"
    assert res["messages"][-1]["content"] == "a14"
