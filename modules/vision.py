"""
Vision Module (Assigned to: Member 2)
Responsibility:
- Handle image inputs (File upload / Camera capture)
- Validate image format and prepare it for Gemini API
"""
from PIL import Image

def process_uploaded_image(uploaded_file):
    """
    Takes an uploaded file (from st.file_uploader or st.camera_input)
    and returns a PIL Image ready for the Multimodal LLM.
    """
    if uploaded_file is not None:
        try:
            image = Image.open(uploaded_file)
            return image
        except Exception as e:
            print(f"Error loading image: {e}")
            return None
    return None
