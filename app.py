import os
import streamlit as st
from dotenv import load_dotenv
from modules.vision import process_uploaded_image, extract_image_metadata
from modules.voice import text_to_speech, read_audio_bytes

load_dotenv()
stored_api_key = os.getenv("GEMINI_API_KEY", "")

st.set_page_config(
    page_title="Multimodal Assistant",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Clean, minimal dark theme styling (no gradients, no neon, compact single-screen layout)
st.markdown(
    """
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&display=swap');

        html, body, [class*="css"] {
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
        }

        /* Tighten top padding so workspace fits cleanly on one screen */
        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 1rem;
            max-width: 960px;
        }

        /* Hide Streamlit default header decoration & footer */
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}

        /* Minimal page header */
        .app-header {
            display: flex;
            align-items: baseline;
            justify-content: space-between;
            border-bottom: 1px solid rgba(255, 255, 255, 0.08);
            padding-bottom: 0.75rem;
            margin-bottom: 1rem;
        }
        .app-title {
            font-size: 1.35rem;
            font-weight: 600;
            color: #F4F4F5;
            margin: 0;
            letter-spacing: -0.02em;
        }
        .app-status {
            font-size: 0.8rem;
            color: #A1A1AA;
        }

        /* Clean flat buttons for quick prompts */
        .stButton > button {
            border-radius: 8px;
            border: 1px solid rgba(255, 255, 255, 0.1);
            background-color: rgba(255, 255, 255, 0.03);
            color: #E4E4E7;
            font-size: 0.84rem;
            font-weight: 500;
            padding: 0.45rem 0.75rem;
            transition: background-color 0.15s ease, border-color 0.15s ease;
        }
        .stButton > button:hover {
            background-color: rgba(255, 255, 255, 0.08);
            border-color: rgba(255, 255, 255, 0.22);
            color: #FFFFFF;
        }

        /* Compact sidebar spacing */
        [data-testid="stSidebar"] .block-container {
            padding-top: 1.25rem;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

SYSTEM_INSTRUCTIONS = {
    "General": "You are a helpful Multimodal AI Assistant. Analyze text, images, and audio accurately and respond clearly.",
    "Vision & OCR": "You are a Computer Vision and OCR specialist. Extract visible text verbatim and describe visual details accurately.",
    "Math & Science": "You are an analytical tutor. Solve equations, diagrams, and technical problems step by step.",
    "Code": "You are a software engineer. Write clean code, explain logic concisely, and help debug issues.",
    "Voice Tutor": "You are a concise conversational tutor. Keep responses clear and easy to listen to.",
}

# ----------------- Sidebar (All Controls in One Compact Place) -----------------
with st.sidebar:
    st.markdown("#### Controls")

    persona = st.selectbox("Mode", list(SYSTEM_INSTRUCTIONS.keys()), index=0)

    # Vision input
    img_source = st.radio("Image", ["None", "Upload", "Webcam"], horizontal=True)
    selected_image = None

    if img_source == "Upload":
        up_file = st.file_uploader(
            "Upload image",
            type=["jpg", "jpeg", "png", "webp"],
            label_visibility="collapsed",
        )
        if up_file:
            with st.expander("Image adjustments", expanded=False):
                cv_gray = st.checkbox("Grayscale")
                cv_edge = st.checkbox("Edge detection")
                cv_brightness = st.slider("Brightness", 0.5, 2.0, 1.0, 0.1)
                cv_contrast = st.slider("Contrast", 0.5, 2.0, 1.0, 0.1)
            selected_image = process_uploaded_image(
                up_file,
                grayscale=cv_gray,
                edge_detection=cv_edge,
                brightness=cv_brightness,
                contrast=cv_contrast,
            )
            if selected_image:
                st.image(selected_image, width="stretch")
                meta = extract_image_metadata(selected_image)
                st.caption(f"{meta.get('Dimensions')} · {meta.get('Color Mode')}")

    elif img_source == "Webcam":
        cam_file = st.camera_input("Capture", label_visibility="collapsed")
        if cam_file:
            selected_image = process_uploaded_image(cam_file)
            if selected_image:
                st.image(selected_image, width="stretch")

    # Voice input & output
    audio_stream = st.audio_input("Voice input")
    col_tts1, col_tts2 = st.columns([1.2, 1])
    with col_tts1:
        enable_tts = st.toggle("Voice reply", value=True)
    with col_tts2:
        tts_lang = st.selectbox(
            "Language",
            ["en", "hi"],
            format_func=lambda x: "EN" if x == "en" else "HI",
            label_visibility="collapsed",
            disabled=not enable_tts,
        )

    # API & Model settings tucked neatly in expander
    with st.expander("API & Model", expanded=not bool(stored_api_key)):
        api_key_input = st.text_input(
            "Gemini API Key",
            value=stored_api_key,
            type="password",
            placeholder="AIzaSy...",
        )
        api_key = api_key_input.strip() if api_key_input else stored_api_key
        if api_key and api_key != stored_api_key:
            with open(".env", "w") as f:
                f.write(f"GEMINI_API_KEY={api_key}\n")
            st.caption("Saved to .env")

        selected_model = st.selectbox(
            "Model",
            [
                "gemini-3.5-flash-lite",
                "gemini-3.8-flash",
                "gemini-3.7-flash",
                "gemini-3.1-flash-lite",
            ],
            index=0,
        )
        temperature = st.slider("Temperature", 0.0, 1.0, 0.7, 0.05)

    if st.button("Clear chat", width="stretch"):
        st.session_state.messages = []
        st.session_state.pop("last_audio", None)
        st.rerun()

# ----------------- Main Single-Screen Workspace -----------------
status_text = f"Mode: {persona}" if api_key else "API key required"
st.markdown(
    f"""
    <div class="app-header">
        <div class="app-title">Multimodal Assistant</div>
        <div class="app-status">{status_text}</div>
    </div>
    """,
    unsafe_allow_html=True,
)

if "messages" not in st.session_state:
    st.session_state.messages = []

# Show quick prompts only when conversation is empty so screen stays clean
preset_prompt = None
if not st.session_state.messages:
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        if st.button("Describe image", width="stretch"):
            preset_prompt = "Describe this image clearly and concisely."
    with c2:
        if st.button("Extract text (OCR)", width="stretch"):
            preset_prompt = "Extract all visible text from this image accurately."
    with c3:
        if st.button("Solve / Explain", width="stretch"):
            preset_prompt = "Analyze this problem or diagram and explain step by step."
    with c4:
        if st.button("Summarize", width="stretch"):
            preset_prompt = "Summarize the key points concisely."

# Render conversation history
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("image"):
            st.image(msg["image"], width=280)
        if msg.get("audio_path") and os.path.exists(msg["audio_path"]):
            st.audio(msg["audio_path"])

chat_text = st.chat_input("Message Multimodal Assistant...")

final_prompt = None
if preset_prompt:
    final_prompt = preset_prompt
elif chat_text:
    final_prompt = chat_text
elif audio_stream and st.session_state.get("last_audio") != audio_stream:
    st.session_state.last_audio = audio_stream
    final_prompt = "Listen to the audio and respond directly to the query."

if final_prompt:
    if not api_key:
        st.error("Add your Gemini API key in the sidebar under API & Model.")
    else:
        user_msg = {"role": "user", "content": final_prompt}
        if selected_image:
            user_msg["image"] = selected_image
        st.session_state.messages.append(user_msg)

        with st.chat_message("user"):
            st.markdown(final_prompt)
            if selected_image:
                st.image(selected_image, width=280)

        with st.chat_message("assistant"):
            with st.spinner("Thinking..."):
                try:
                    from google import genai
                    from google.genai import types

                    client = genai.Client(api_key=api_key)

                    contents = []
                    if selected_image:
                        contents.append(selected_image)
                    if audio_stream:
                        raw_audio = read_audio_bytes(audio_stream)
                        if raw_audio:
                            contents.append(
                                types.Part.from_bytes(data=raw_audio, mime_type="audio/wav")
                            )
                    contents.append(final_prompt)

                    config = types.GenerateContentConfig(
                        system_instruction=SYSTEM_INSTRUCTIONS.get(persona),
                        temperature=temperature,
                    )

                    try:
                        response = client.models.generate_content(
                            model=selected_model,
                            contents=contents,
                            config=config,
                        )
                    except Exception as first_err:
                        if selected_model != "gemini-3.5-flash-lite":
                            response = client.models.generate_content(
                                model="gemini-3.5-flash-lite",
                                contents=contents,
                                config=config,
                            )
                        else:
                            raise first_err

                    ai_reply = response.text if response.text else "No response generated."
                    st.markdown(ai_reply)

                    audio_path = None
                    if enable_tts and ai_reply:
                        audio_path = text_to_speech(ai_reply, lang=tts_lang)
                        if audio_path and os.path.exists(audio_path):
                            st.audio(audio_path)

                    st.session_state.messages.append(
                        {
                            "role": "assistant",
                            "content": ai_reply,
                            "audio_path": audio_path,
                        }
                    )

                except Exception as e:
                    st.error(f"Error: {str(e)}")
