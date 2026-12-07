"""Tests for core.files document extraction and limits."""

import pytest
from config import MAX_FILE_BYTES
from core.files import extract_text_from_file


def test_extract_txt_and_csv():
    assert extract_text_from_file("notes.txt", b"hello world") == "hello world"
    csv_text = extract_text_from_file("data.csv", b"a,b\n1,2\n")
    assert "a, b" in csv_text
    assert "1, 2" in csv_text


def test_reject_unsupported_and_oversized():
    with pytest.raises(ValueError):
        extract_text_from_file("malware.exe", b"1234")
    with pytest.raises(ValueError):
        extract_text_from_file("big.txt", b"a" * (MAX_FILE_BYTES + 1))
