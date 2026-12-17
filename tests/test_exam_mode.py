"""Tests for Exam Mode instructions and settings persistence."""

from core.personas import build_exam_instruction, get_system_instruction


def test_build_exam_instruction_values():
    assert build_exam_instruction(0) == ""
    assert build_exam_instruction(-5) == ""
    assert build_exam_instruction(99) == ""
    assert build_exam_instruction("bad") == ""

    for marks, expected in [
        (2, "40 words"),
        (5, "100 words"),
        (7, "120-180 words"),
        (10, "250 words"),
    ]:
        inst = build_exam_instruction(marks, reply_lang="en")
        assert expected in inst
        assert "Diagram:" in inst
        assert "20%" in inst
        assert "English" in inst

    hi_inst = build_exam_instruction(7, reply_lang="hi")
    assert "Hindi" in hi_inst


def test_get_system_instruction_includes_exam_marks():
    base = get_system_instruction("Study", exam_marks=0)
    with_exam = get_system_instruction("Study", exam_marks=7)
    assert "Diagram:" not in base
    assert "120-180 words" in with_exam
