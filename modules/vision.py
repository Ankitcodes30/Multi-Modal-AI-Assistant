"""
Vision Module (Assigned to: Member 2)
Responsibility:
- Handle image inputs (File upload / Webcam capture)
- Validate image format and prepare it for Gemini Multimodal API
- Advanced Computer Vision processing via OpenCV & Pillow (Edge Detection, Grayscale, Contrast, Blur)
- Technical metadata extraction for Viva demonstration
"""
from PIL import Image, ImageEnhance, ImageFilter
import cv2
import numpy as np
import io

def process_uploaded_image(
    uploaded_file,
    grayscale: bool = False,
    edge_detection: bool = False,
    brightness: float = 1.0,
    contrast: float = 1.0
):
    """
    Takes an uploaded file (from st.file_uploader or st.camera_input)
    and applies OpenCV/PIL transformations and returns a clean PIL Image.
    """
    if uploaded_file is None:
        return None
    try:
        # Load image via PIL
        image = Image.open(uploaded_file)
        
        # Ensure image is in RGB format (handles PNG RGBA or palette)
        if image.mode != "RGB":
            image = image.convert("RGB")
            
        # OpenCV Canny Edge Detection (Viva Feature)
        if edge_detection:
            img_np = np.array(image)
            gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
            edges = cv2.Canny(gray, threshold1=100, threshold2=200)
            # Convert back to RGB for PIL & UI rendering
            image = Image.fromarray(cv2.cvtColor(edges, cv2.COLOR_GRAY2RGB))
            
        # Optional Grayscale conversion
        elif grayscale:
            image = image.convert("L").convert("RGB")
            
        # Brightness adjustment
        if brightness != 1.0 and not edge_detection:
            enhancer = ImageEnhance.Brightness(image)
            image = enhancer.enhance(brightness)
            
        # Contrast adjustment
        if contrast != 1.0 and not edge_detection:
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
    megapixels = round((width * height) / 1_000_000, 2)
    
    return {
        "Dimensions": f"{width} × {height} px",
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
