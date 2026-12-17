"""Vision processing utilities operating on raw image bytes."""

import io
import cv2
import numpy as np
from PIL import Image, ImageEnhance


def _load_rgb_image(image_bytes: bytes) -> Image.Image:
    """Decode raw bytes into an RGB PIL Image."""
    if not image_bytes:
        raise ValueError("Empty image payload.")
    image = Image.open(io.BytesIO(image_bytes))
    if image.mode != "RGB":
        image = image.convert("RGB")
    return image


def process_image(
    image_bytes: bytes,
    grayscale: bool = False,
    edge_detection: bool = False,
    brightness: float = 1.0,
    contrast: float = 1.0,
    max_dim: int = 1600,
) -> bytes:
    """Apply OpenCV/PIL transforms to raw image bytes and return JPEG bytes."""
    image = _load_rgb_image(image_bytes)
    if max_dim and max(image.size) > max_dim:
        image.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)

    if edge_detection:
        img_np = np.array(image)
        gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
        edges = cv2.Canny(gray, threshold1=100, threshold2=200)
        image = Image.fromarray(cv2.cvtColor(edges, cv2.COLOR_GRAY2RGB))
    elif grayscale:
        image = image.convert("L").convert("RGB")

    if not edge_detection:
        if brightness != 1.0:
            image = ImageEnhance.Brightness(image).enhance(brightness)
        if contrast != 1.0:
            image = ImageEnhance.Contrast(image).enhance(contrast)

    out = io.BytesIO()
    image.save(out, format="JPEG", quality=85)
    return out.getvalue()


def extract_image_metadata(image_bytes: bytes) -> dict:
    """Return dimensions, aspect ratio, color mode, and megapixels for raw image bytes."""
    image = Image.open(io.BytesIO(image_bytes))
    width, height = image.size
    aspect_ratio = f"{round(width / max(height, 1), 2)}:1"
    megapixels = round((width * height) / 1_000_000, 2)
    return {
        "dimensions": f"{width} x {height} px",
        "width": width,
        "height": height,
        "aspect_ratio": aspect_ratio,
        "mode": image.mode,
        "megapixels": f"{megapixels} MP",
    }
