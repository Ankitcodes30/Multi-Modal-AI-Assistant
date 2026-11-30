"""
Vision Module (Assigned to: Member 2)
Responsibility:
- Handle image inputs (File upload / Webcam capture)
- Validate image format and prepare it for Gemini API
- Image preprocessing using Pillow and OpenCV (Resizing, grayscale, contrast adjustments)
- Image metadata extraction for technical evaluation
"""
from PIL import Image, ImageEnhance
import numpy as np
import io

def process_uploaded_image(uploaded_file, grayscale: bool = False, brightness: float = 1.0, contrast: float = 1.0):
    """
    Takes an uploaded file (from st.file_uploader or st.camera_input)
    and applies preprocessing using PIL and returns a clean PIL Image.
    """
    if uploaded_file is None:
        return None
    try:
        # Load image via PIL
        image = Image.open(uploaded_file)
        
        # Ensure image is in RGB format (handles PNG RGBA or grayscale)
        if image.mode != "RGB":
            image = image.convert("RGB")
            
        # Optional Grayscale conversion
        if grayscale:
            image = image.convert("L").convert("RGB")
            
        # Optional Brightness adjustment
        if brightness != 1.0:
            enhancer = ImageEnhance.Brightness(image)
            image = enhancer.enhance(brightness)
            
        # Optional Contrast adjustment
        if contrast != 1.0:
            enhancer = ImageEnhance.Contrast(image)
            image = enhancer.enhance(contrast)

        return image
    except Exception as e:
        print(f"Vision Processing Error: {e}")
        return None

def extract_image_metadata(image: Image.Image) -> dict:
    """
    Extracts image technical properties (dimensions, aspect ratio, color mode)
    demonstrating Computer Vision fundamentals for project viva.
    """
    if image is None:
        return {}
    
    width, height = image.size
    aspect_ratio = f"{round(width / max(height, 1), 2)}:1"
    
    # Calculate approximate image resolution in megapixels
    megapixels = round((width * height) / 1_000_000, 2)
    
    return {
        "Dimensions": f"{width} x {height} px",
        "Aspect Ratio": aspect_ratio,
        "Color Mode": image.mode,
        "Resolution": f"{megapixels} MP"
    }

def image_to_bytes(image: Image.Image) -> bytes:
    """
    Converts a PIL Image to raw JPEG bytes for API payload or downloading.
    """
    img_byte_arr = io.BytesIO()
    image.save(img_byte_arr, format='JPEG', quality=95)
    return img_byte_arr.getvalue()
