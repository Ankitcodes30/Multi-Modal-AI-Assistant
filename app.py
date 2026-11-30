import streamlit as st
import os
import io
from dotenv import load_dotenv
from PIL import Image
from modules.vision import process_uploaded_image, extract_image_metadata, image_to_bytes
from modules.voice import text_to_speech, read_audio_bytes

# Load environment variables
load_dotenv()
default_api_key = os.getenv("GEMINI_API_KEY", "")

# ----------------- Page Setup -----------------
st.set_page_config(
    page_title="Multimodal AI Assistant",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom Styling
st.markdown("""
<style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        color: #1E88E5;
        margin-bottom: 0px;
    }
    .sub-header {
        font-size: 1rem;
        color: #6c757d;
        margin-bottom: 20px;
    }
    .badge-tag {
        display: inline-block;
        padding: 4px 10px;
        margin-right: 8px;
        background-color: #E3F2FD;
        color: #1565C0;
        border-radius: 12px;
        font-size: 0.82rem;
        font-weight: 600;
    }
    .chat-container {
        padding: 10px;
        border-radius: 8px;
    }
</style>
""", unsafe_allow_html=True)

# App Header
st.markdown('<p class="main-header">🤖 Multimodal AI Assistant (Voice + Vision + Text)</p>', unsafe_allow_html=True)
st.markdown("""
<div>
    <span class="badge-tag">Streamlit UI</span>
    <span class="badge-tag">Gemini 2.5 Flash</span>
    <span class="badge-tag">Computer Vision (PIL/OpenCV)</span>
    <span class="badge-tag">Speech Engine (gTTS/Audio)</span>
</div>
<p class="sub-header">Category E: Advanced Innovation Projects - College Capstone System</p>
""", unsafe_allow_html=True)

# ----------------- Sidebar Controls -----------------
with st.sidebar:
    st.header("⚙️ System Control Panel")

    # API Key Configuration
    api_key = st.text_input(
        "Google Gemini API Key:",
        value=default_api_key,
        type="password",
        help="Get your free API key from https://aistudio.google.com"
    )

    if not api_key:
        st.warning("⚠️ Enter Gemini API key to activate assistant.")

    st.divider()

    # Persona / System Instruction
    st.subheader("🎭 Assistant Persona")
    persona = st.selectbox(
        "Select Operating Mode:",
        [
            "General Multimodal Assistant",
            "Computer Vision & OCR Inspector",
            "Math & Science Step-by-Step Solver",
            "Code & Software Architect",
            "Friendly Voice Tutor"
        ]
    )

    system_instructions = {
        "General Multimodal Assistant": "You are a comprehensive Multimodal AI Assistant proficient in analyzing text, images, and voice queries. Provide clear, accurate, and structured answers.",
        "Computer Vision & OCR Inspector": "You are an expert in Computer Vision and OCR. Focus on fine-grained image details, object identification, scene context, spatial relationships, and exact text extraction.",
        "Math & Science Step-by-Step Solver": "You are an analytical tutor. Solve mathematical equations, scientific diagrams, and problem statements step-by-step with clear explanations.",
        "Code & Software Architect": "You are a senior software architect. Provide clean, well-commented code, architecture explanations, and debugging assistance.",
        "Friendly Voice Tutor": "You are an engaging and concise voice tutor. Keep spoken answers crisp, easy to understand, and conversational."
    }

    # Model Hyperparameters
    with st.expander("🛠️ Advanced Model Parameters"):
        temperature = st.slider("Temperature (Creativity)", min_value=0.0, max_value=1.0, value=0.7, step=0.05)
        top_p = st.slider("Top-P (Nucleus Sampling)", min_value=0.1, max_value=1.0, value=0.95, step=0.05)

    st.divider()

    # ----------------- Vision Input -----------------
    st.subheader("📷 Vision Modality")
    vision_mode = st.radio("Choose Image Source:", ["None", "Upload Image", "Live Webcam"])

    selected_image = None
    if vision_mode == "Upload Image":
        uploaded_img_file = st.file_uploader("Upload Image (JPG/PNG/WEBP)", type=["jpg", "jpeg", "png", "webp"])
        if uploaded_img_file:
            # Preprocessing Controls
            with st.expander("Image Preprocessing (OpenCV/PIL)", expanded=False):
                apply_grayscale = st.checkbox("Convert to Grayscale")
                brightness_val = st.slider("Brightness", 0.5, 2.0, 1.0, 0.1)
                contrast_val = st.slider("Contrast", 0.5, 2.0, 1.0, 0.1)

            selected_image = process_uploaded_image(
                uploaded_img_file,
                grayscale=apply_grayscale,
                brightness=brightness_val,
                contrast=contrast_val
            )
            if selected_image:
                st.image(selected_image, caption="Processed Image Preview", use_container_width=True)
                metadata = extract_image_metadata(selected_image)
                st.caption(f"📐 {metadata.get('Dimensions')} | {metadata.get('Resolution')} | {metadata.get('Color Mode')}")

    elif vision_mode == "Live Webcam":
        camera_img_file = st.camera_input("Capture Photo via Webcam")
        if camera_img_file:
            selected_image = process_uploaded_image(camera_img_file)
            if selected_image:
                st.image(selected_image, caption="Webcam Capture Preview", use_container_width=True)
                metadata = extract_image_metadata(selected_image)
                st.caption(f"📐 {metadata.get('Dimensions')} | {metadata.get('Resolution')}")

    st.divider()

    # ----------------- Voice Modality -----------------
    st.subheader("🎙️ Voice Modality")
    
    # Audio Recording via native Streamlit audio input
    st.caption("Record voice question:")
    recorded_audio = st.audio_input("Record Audio")

    enable_tts = st.checkbox("🔊 Voice Response (Text-to-Speech)", value=True)
    tts_lang = st.selectbox("Speech Language:", ["en", "hi"], format_func=lambda x: "English" if x == "en" else "Hindi")

    st.divider()
    if st.button("🧹 Clear Chat History", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

# ----------------- Main Chat State -----------------
if "messages" not in st.session_state:
    st.session_state.messages = []

# Quick Prompt Pills for Viva Demo
st.markdown("**💡 Quick Action Presets:**")
col1, col2, col3, col4 = st.columns(4)
preset_prompt = None

with col1:
    if st.button("🔍 Describe Image Scene", use_container_width=True):
        preset_prompt = "Describe everything happening in this image in detail, including scene, objects, and colors."
with col2:
    if st.button("📄 Extract Text (OCR)", use_container_width=True):
        preset_prompt = "Read and extract all visible text from this image exactly as written."
with col3:
    if st.button("🧮 Solve / Explain Image", use_container_width=True):
        preset_prompt = "Analyze the diagram, chart, or mathematical formula shown in this image and explain step by step."
with col4:
    if st.button("💡 Key Insights Summary", use_container_width=True):
        preset_prompt = "Provide 3 to 5 key bullet-point takeaways from this input."

# Display Previous Conversation History
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if "image" in msg and msg["image"]:
            st.image(msg["image"], width=300)
        if "audio_path" in msg and msg["audio_path"] and os.path.exists(msg["audio_path"]):
            st.audio(msg["audio_path"])

# Chat Input Bar
chat_text = st.chat_input("Type your question or use quick presets / voice input...")

# Determine active trigger
final_prompt = None
audio_input_bytes = None

if preset_prompt:
    final_prompt = preset_prompt
elif chat_text:
    final_prompt = chat_text
elif recorded_audio:
    # If user recorded audio without typing text
    audio_input_bytes = read_audio_bytes(recorded_audio)
    if audio_input_bytes and "last_processed_audio" not in st.session_state:
        st.session_state.last_processed_audio = recorded_audio.name if hasattr(recorded_audio, "name") else "audio_clip"
        final_prompt = "Analyze the provided audio input and respond to the spoken query."

# ----------------- Execution Pipeline -----------------
if final_prompt:
    if not api_key:
        st.error("❌ Please provide a valid Google Gemini API Key in the sidebar.")
    else:
        # Record User Message
        user_msg = {"role": "user", "content": final_prompt}
        if selected_image:
            user_msg["image"] = selected_image
        st.session_state.messages.append(user_msg)

        # Render User Message in UI
        with st.chat_message("user"):
            st.markdown(final_prompt)
            if selected_image:
                st.image(selected_image, width=300)

        # Generate Assistant Response
        with st.chat_message("assistant"):
            with st.spinner("🧠 Multimodal AI is processing..."):
                try:
                    from google import genai
                    from google.genai import types

                    client = genai.Client(api_key=api_key)

                    # Build Multimodal Payload
                    contents = []

                    # 1. Vision payload
                    if selected_image:
                        contents.append(selected_image)

                    # 2. Voice payload (if raw audio bytes present)
                    if recorded_audio:
                        raw_bytes = recorded_audio.getvalue() if hasattr(recorded_audio, "getvalue") else read_audio_bytes(recorded_audio)
                        if raw_bytes:
                            contents.append(
                                types.Part.from_bytes(
                                    data=raw_bytes,
                                    mime_type="audio/wav"
                                )
                            )

                    # 3. Text prompt
                    contents.append(final_prompt)

                    # Model Configuration
                    config = types.GenerateContentConfig(
                        system_instruction=system_instructions.get(persona),
                        temperature=temperature,
                        top_p=top_p
                    )

                    # API Inference Call
                    response = client.models.generate_content(
                        model="gemini-2.5-flash",
                        contents=contents,
                        config=config
                    )

                    ai_reply = response.text if response.text else "No response generated."
                    st.markdown(ai_reply)

                    # Voice Output Synthesis
                    audio_out_path = None
                    if enable_tts and ai_reply:
                        audio_out_path = text_to_speech(ai_reply, lang=tts_lang)
                        if audio_out_path and os.path.exists(audio_out_path):
                            st.audio(audio_out_path, autoplay=False)

                    # Save to conversation state
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": ai_reply,
                        "audio_path": audio_out_path
                    })

                except Exception as e:
                    error_msg = f"⚠️ Inference Error: {str(e)}"
                    st.error(error_msg)
                    st.info("Tip: Verify your Gemini API Key in the sidebar or check your internet connection.")
