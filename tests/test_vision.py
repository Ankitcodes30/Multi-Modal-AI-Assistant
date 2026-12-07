"""Tests for core.vision image processing and metadata extraction."""

import io
import numpy as np
import pytest
from PIL import Image
from core.vision import extract_image_metadata, process_image


def _make_sample_image_bytes(width: int = 80, height: int = 40) -> bytes:
    arr = np.zeros((height, width, 3), dtype=np.uint8)
    arr[:, : width // 2] = [255, 255, 255]
    arr[:, width // 2 :] = [20, 20, 20]
    img = Image.fromarray(arr, mode="RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_grayscale_conversion():
    raw = _make_sample_image_bytes()
    out_bytes = process_image(raw, grayscale=True)
    out_img = Image.open(io.BytesIO(out_bytes))
    arr = np.array(out_img)
    # In grayscale converted back to RGB, R == G == B for every pixel
    assert np.allclose(arr[:, :, 0], arr[:, :, 1], atol=2)
    assert np.allclose(arr[:, :, 1], arr[:, :, 2], atol=2)


def test_edge_detection():
    raw = _make_sample_image_bytes()
    out_bytes = process_image(raw, edge_detection=True)
    out_img = Image.open(io.BytesIO(out_bytes))
    arr = np.array(out_img)
    assert out_img.size == (80, 40)
    # Canny output should have high-contrast white edges on the vertical boundary
    assert arr.max() > 150


def test_brightness_and_contrast():
    raw = _make_sample_image_bytes()
    base = np.array(Image.open(io.BytesIO(process_image(raw))))
    brighter = np.array(Image.open(io.BytesIO(process_image(raw, brightness=1.8))))
    higher_contrast = np.array(Image.open(io.BytesIO(process_image(raw, contrast=1.8))))
    assert brighter.mean() > base.mean()
    assert higher_contrast.std() >= base.std()


def test_extract_image_metadata():
    raw = _make_sample_image_bytes(120, 60)
    meta = extract_image_metadata(raw)
    assert meta["dimensions"] == "120 x 60 px"
    assert meta["aspect_ratio"] == "2.0:1"
    assert meta["mode"] == "RGB"
    assert meta["megapixels"] == "0.01 MP"


def test_invalid_image_raises():
    with pytest.raises(Exception):
        process_image(b"not-an-image")
