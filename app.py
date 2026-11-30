import streamlit as st
import os
import io
from dotenv import load_dotenv
from PIL import Image
from modules.vision import process_uploaded_image, extract_image_metadata, image_to_bytes
from modules.voice import text_to_speech, read_audio_bytes

# Load environment variables
load_dotenv()
stored_api_key = os.getenv("GEMINI_API_KEY", "")

# ----------------- Page Setup -----------------
st.set_page_config(
    page_title="Multimodal AI Assistant",
    page_icon="⚡",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ----------------- Advanced Custom Styling -----------------
st.markdown("""
<style>
    /* Global Styles */
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
    
    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', sans-serif;
    }
    
    /* Header Container */
    .hero-container {
        background: linear-gradient(135deg, rgba(14, 165, 233, 0.12) 0%, rgba(99, 102, 241, 0.08) 100%);
        border: 1px solid rgba(56, 189, 248, 0.2);
        border-radius: 16px;
        padding: 24px 28px;
        margin-bottom: 24px;
        box-shadow: 0 4px 20px rgba(0, 0, 0, 0.25);
    }
    
    .hero-title {
        font-size: 2.2rem;
        font-weight: 800;
        background: linear-gradient(90deg, #38BDF8 0%, #818CF8 50%, #C084FC 100%);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 6px;
        letter-spacing: -0.5px;
    }
    
    .hero-subtitle {
        color: #94A3B8;
        font-size: 1rem;
        margin-bottom: 16px;
        font-weight: 500;
    }
    
    /* Status Badges */
    .badge-pill {
        display: inline-flex;
        align-items: center;
        gap: 6px;
        padding: 5px 12px;
        margin-right: 8px;
        margin-bottom: 6px;
        border-radius: 20px;
        font-size: 0.82rem;
        font-weight: 600;
        border: 1px solid rgba(255, 255, 255, 0.1);
        background: rgba(15, 23, 42, 0.6);
        color: #E2E8F0;
    }
    
    .badge-pulse {
        display: inline-block;
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background-color: #10B981;
        box-shadow: 0 0 8px #10B981;
    }

    /* Cards */
    .feature-card {
        background: rgba(30, 41, 59, 0.5);
        border: 1px solid rgba(255, 255, 255, 0.08);
        border-radius: 12px;
        padding: 16px;
        transition: transform 0.2s, border-color 0.2s;
    }
    .feature-card:hover {
        border-color: rgba(56, 189, 248, 0.4);
        transform: translateY(-2px);
    }
    
    /* Team Card */
    .team-card {
        background: linear-gradient(180deg, rgba(30, 41, 59, 0.7) 0%, rgba(15, 23, 42, 0.7) 100%);
        border: 1px solid rgba(255, 255, 255, 0.1);
        border-radius: 14px;
        padding: 20px;
        height: 100%;
        border-top: 3px solid #38BDF8;
    }
    
    /* Metric Display */
    .meta-tag {
        background: rgba(56, 189, 248, 0.12);
        color: #38BDF8;
        padding: 4px 8px;
        border-radius: 6px;
        font-size: 0.78rem;
        font-weight: 600;
    }
</style>
""", unsafe_allow_html=True)

# ----------------- Sidebar Control Panel -----------------
with st.sidebar:
    st.markdown("### ⚙️ System Control Center")

    # API Key Input & Auto-Save
    api_key_input = st.text_input(
        "Google Gemini API Key:",
        value=stored_api_key,
        type="password",
        placeholder="AIzaSy...",
        help="Paste your free Gemini API key from https://aistudio.google.com"
    )

    api_key = api_key_input.strip() if api_key_input else stored_api_key

    # Save to .env helper
    if api_key and api_key != stored_api_key:
        with open(".env", "w") as f:
            f.write(f"GEMINI_API_KEY={api_key}\n")
        st.success("✅ API Key securely saved to .env!")

    # Model Selection
    st.markdown("#### 🧠 AI Model Engine")
    selected_model = st.selectbox(
        "AI Model Engine:",
        [
            "gemini-3.5-flash-lite",
            "gemini-3.8-flash",
            "gemini-3.7-flash",
            "gemini-3.1-flash-lite"
        ],
        index=0,
        label_visibility="collapsed",
        help="gemini-3.5-flash-lite gives ultra-fast real-time multimodal responses."
    )

    # Connection Status
    if api_key:
        st.markdown(
            f'<div style="background: rgba(16, 185, 129, 0.15); border: 1px solid rgba(16, 185, 129, 0.3); border-radius: 8px; padding: 10px; margin-bottom: 12px; color: #10B981; font-weight: 600; font-size: 0.88rem;">'
            f'🟢 Connected ({selected_model})'
            f'</div>',
            unsafe_allow_html=True
        )
    else:
        st.markdown(
            '<div style="background: rgba(239, 68, 68, 0.15); border: 1px solid rgba(239, 68, 68, 0.3); border-radius: 8px; padding: 10px; margin-bottom: 12px; color: #EF4444; font-weight: 600; font-size: 0.88rem;">'
            '⚠️ API Key Required — Enter key above'
            '</div>',
            unsafe_allow_html=True
        )

    st.divider()

    # Persona / Mode Selector
    st.markdown("#### 🎭 Operating Persona")
    persona = st.selectbox(
        "Select Assistant Mode:",
        [
            "General Multimodal Assistant",
            "Computer Vision & OCR Inspector",
            "Math & Science Step-by-Step Solver",
            "Code & Software Architect",
            "Friendly Voice Tutor"
        ],
        label_visibility="collapsed"
    )

    system_instructions = {
        "General Multimodal Assistant": "You are a comprehensive Multimodal AI Assistant proficient in analyzing text, images, and voice queries. Provide clear, accurate, and structured answers.",
        "Computer Vision & OCR Inspector": "You are an expert in Computer Vision and OCR. Focus on fine-grained image details, object identification, scene context, spatial relationships, and exact text extraction.",
        "Math & Science Step-by-Step Solver": "You are an analytical tutor. Solve mathematical equations, scientific diagrams, and problem statements step-by-step with clear explanations.",
        "Code & Software Architect": "You are a senior software architect. Provide clean, well-commented code, architecture explanations, and debugging assistance.",
        "Friendly Voice Tutor": "You are an engaging and concise voice tutor. Keep spoken answers crisp, easy to understand, and conversational."
    }

    # Hyperparameters
    with st.expander("🛠️ Advanced Inference Settings"):
        temperature = st.slider("Temperature (Creativity)", 0.0, 1.0, 0.7, 0.05)
        top_p = st.slider("Top-P (Nucleus Sampling)", 0.1, 1.0, 0.95, 0.05)

    st.divider()

    # Global Audio Output Settings
    st.markdown("#### 🔊 Speech Synthesis (TTS)")
    enable_tts = st.toggle("Enable Voice Response", value=True)
    tts_lang = st.selectbox("Spoken Language:", ["en", "hi"], format_func=lambda x: "English" if x == "en" else "Hindi (हिंदी)")

    st.divider()
    if st.button("🧹 Clear Conversation History", use_container_width=True):
        st.session_state.messages = []
        st.rerun()

# ----------------- Hero Banner -----------------
st.markdown("""
<div class="hero-container">
    <div class="hero-title">✨ Multimodal AI Assistant</div>
    <div class="hero-subtitle">Unified Tri-Modal Intelligence: Voice Audio • Computer Vision • Natural Language</div>
    <div>
        <span class="badge-pill"><span class="badge-pulse"></span> Engine: Gemini Multimodal AI</span>
        <span class="badge-pill">👁️ Computer Vision: OpenCV & PIL</span>
        <span class="badge-pill">🎙️ Audio Engine: gTTS & Native Audio</span>
        <span class="badge-pill">🎓 Category E: Innovation Project #246</span>
    </div>
</div>
""", unsafe_allow_html=True)

# ----------------- Navigation Tabs -----------------
tab_chat, tab_vision, tab_team = st.tabs([
    "💬 Multimodal Studio",
    "👁️ Vision & OpenCV Lab",
    "👥 Project & Team Architecture"
])

# ----------------- TAB 1: Multimodal Studio -----------------
with tab_chat:
    # Top Quick Action Bar
    st.markdown("##### ⚡ Quick Action Presets")
    col1, col2, col3, col4 = st.columns(4)
    preset_prompt = None

    with col1:
        if st.button("🔍 Describe Scene", use_container_width=True, help="Detailed visual scene breakdown"):
            preset_prompt = "Describe everything happening in this image in detail, including scene context, objects, colors, and spatial layout."
    with col2:
        if st.button("📄 Smart OCR", use_container_width=True, help="Extract all text from image"):
            preset_prompt = "Extract and transcribe all visible text, numbers, and labels from this image with high precision."
    with col3:
        if st.button("🧮 Solve / Explain", use_container_width=True, help="Analytical problem solver"):
            preset_prompt = "Analyze the diagram, chart, handwritten formula, or technical concept in this image and explain it step by step."
    with col4:
        if st.button("💡 Key Takeaways", use_container_width=True, help="Concise bullet summary"):
            preset_prompt = "Provide a structured 3 to 5 bullet-point executive summary answering this input."

    st.divider()

    # Active Inputs Section (Horizontal layout for Vision & Audio)
    col_input_img, col_input_audio = st.columns([1, 1])

    selected_image = None
    with col_input_img:
        st.markdown("###### 📷 Attach Image (Optional)")
        img_source = st.radio("Image Source:", ["None", "Upload Image", "Live Webcam"], horizontal=True, label_visibility="collapsed")
        
        if img_source == "Upload Image":
            up_file = st.file_uploader("Upload Image", type=["jpg", "jpeg", "png", "webp"], label_visibility="collapsed")
            if up_file:
                selected_image = process_uploaded_image(up_file)
                if selected_image:
                    st.image(selected_image, caption="Active Image Attachment", use_container_width=True)
        elif img_source == "Live Webcam":
            cam_file = st.camera_input("Capture Photo", label_visibility="collapsed")
            if cam_file:
                selected_image = process_uploaded_image(cam_file)
                if selected_image:
                    st.image(selected_image, caption="Webcam Capture", use_container_width=True)

    with col_input_audio:
        st.markdown("###### 🎙️ Record Voice Query (Optional)")
        audio_stream = st.audio_input("Record your voice", label_visibility="collapsed")
        if audio_stream:
            st.success("Audio query captured! Type a prompt or use presets to submit.")

    st.divider()

    # Initialize Chat History
    if "messages" not in st.session_state:
        st.session_state.messages = []

    # Display Chat History
    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
            if "image" in msg and msg["image"]:
                st.image(msg["image"], width=320)
            if "audio_path" in msg and msg["audio_path"] and os.path.exists(msg["audio_path"]):
                st.audio(msg["audio_path"])

    # Chat Bar
    chat_text = st.chat_input("Ask a question, analyze image, or speak your query...")

    # Determine Active Prompt
    final_prompt = None
    if preset_prompt:
        final_prompt = preset_prompt
    elif chat_text:
        final_prompt = chat_text
    elif audio_stream and ("last_audio" not in st.session_state or st.session_state.last_audio != audio_stream):
        st.session_state.last_audio = audio_stream
        final_prompt = "Listen to this audio query and provide a comprehensive answer."

    # Process Inference
    if final_prompt:
        if not api_key:
            st.error("❌ Gemini API Key missing. Please paste your key in the sidebar.")
        else:
            # Append User Message
            user_msg = {"role": "user", "content": final_prompt}
            if selected_image:
                user_msg["image"] = selected_image
            st.session_state.messages.append(user_msg)

            # Display User Message
            with st.chat_message("user"):
                st.markdown(final_prompt)
                if selected_image:
                    st.image(selected_image, width=320)

            # Generate Assistant Response
            with st.chat_message("assistant"):
                with st.spinner("🧠 Multimodal AI is processing..."):
                    try:
                        from google import genai
                        from google.genai import types

                        client = genai.Client(api_key=api_key)

                        # Assemble Payload
                        contents = []
                        if selected_image:
                            contents.append(selected_image)

                        if audio_stream:
                            raw_audio = read_audio_bytes(audio_stream)
                            if raw_audio:
                                contents.append(types.Part.from_bytes(data=raw_audio, mime_type="audio/wav"))

                        contents.append(final_prompt)

                        # Config
                        config = types.GenerateContentConfig(
                            system_instruction=system_instructions.get(persona),
                            temperature=temperature,
                            top_p=top_p
                        )

                        # Generate with selected model (with auto-fallback to flash-lite if busy)
                        try:
                            response = client.models.generate_content(
                                model=selected_model,
                                contents=contents,
                                config=config
                            )
                        except Exception as first_err:
                            # Automatic fallback to ultra-reliable gemini-3.5-flash-lite
                            if selected_model != "gemini-3.5-flash-lite":
                                response = client.models.generate_content(
                                    model="gemini-3.5-flash-lite",
                                    contents=contents,
                                    config=config
                                )
                            else:
                                raise first_err

                        ai_reply = response.text if response.text else "No response generated."
                        st.markdown(ai_reply)

                        # Audio Synthesis
                        audio_path = None
                        if enable_tts and ai_reply:
                            audio_path = text_to_speech(ai_reply, lang=tts_lang)
                            if audio_path and os.path.exists(audio_path):
                                st.audio(audio_path)

                        # Save to State
                        st.session_state.messages.append({
                            "role": "assistant",
                            "content": ai_reply,
                            "audio_path": audio_path
                        })

                    except Exception as e:
                        st.error(f"⚠️ Error: {str(e)}")
                        st.info("Tip: Verify your Gemini API key in the sidebar.")

# ----------------- TAB 2: Vision & OpenCV Lab -----------------
with tab_vision:
    st.markdown("### 🔬 Computer Vision Interactive Lab")
    st.caption("Inspect image properties, apply OpenCV image processing filters, and prepare data for Multimodal reasoning.")

    v_col1, v_col2 = st.columns([1, 1])

    with v_col1:
        st.markdown("##### 1. Select Test Image")
        lab_img_source = st.radio("Source:", ["Sample / Upload", "Webcam"], horizontal=True, key="lab_src")
        
        raw_lab_file = None
        if lab_img_source == "Sample / Upload":
            raw_lab_file = st.file_uploader("Upload an Image to Analyze", type=["jpg", "jpeg", "png", "webp"], key="lab_upload")
        else:
            raw_lab_file = st.camera_input("Take Live Photo", key="lab_camera")

        st.markdown("##### 2. Computer Vision Transformations (OpenCV)")
        cv_edge = st.toggle("Apply OpenCV Canny Edge Detection (100, 200)", value=False)
        cv_gray = st.toggle("Convert to Grayscale", value=False)
        cv_brightness = st.slider("Brightness Adjustment", 0.5, 2.5, 1.0, 0.1)
        cv_contrast = st.slider("Contrast Adjustment", 0.5, 2.5, 1.0, 0.1)

    with v_col2:
        st.markdown("##### 3. Processed Output & Technical Metrics")
        if raw_lab_file:
            processed_lab_img = process_uploaded_image(
                raw_lab_file,
                grayscale=cv_gray,
                edge_detection=cv_edge,
                brightness=cv_brightness,
                contrast=cv_contrast
            )
            if processed_lab_img:
                st.image(processed_lab_img, caption="Processed Image Tensor Preview", use_container_width=True)
                
                # Metadata
                meta = extract_image_metadata(processed_lab_img)
                m_c1, m_c2, m_c3 = st.columns(3)
                m_c1.metric("Dimensions", meta.get("Dimensions", "N/A"))
                m_c2.metric("Resolution", meta.get("Resolution", "N/A"))
                m_c3.metric("Aspect Ratio", meta.get("Aspect Ratio", "N/A"))
        else:
            st.info("👈 Upload an image or capture from webcam on the left to see live OpenCV processing.")

# ----------------- TAB 3: Project & Team Architecture -----------------
with tab_team:
    st.markdown("### 👥 Project Team & Technical Architecture")
    st.caption("College Capstone Evaluation & Viva Defense Matrix (Category E: Project #246)")

    # 4 Team Members Grid
    t1, t2, t3, t4 = st.columns(4)

    with t1:
        st.markdown("""
        <div class="team-card">
            <h4>👨‍💻 Ankit (Lead)</h4>
            <span class="meta-tag">System Architect</span>
            <p style="margin-top: 10px; font-size: 0.88rem; color: #CBD5E1;">
                <b>Ownership:</b> <code>app.py</code><br>
                • Gemini API Orchestration<br>
                • Multimodal Payload Assembly<br>
                • State Management & Security
            </p>
        </div>
        """, unsafe_allow_html=True)

    with t2:
        st.markdown("""
        <div class="team-card">
            <h4>👁️ Member 2</h4>
            <span class="meta-tag">Computer Vision Lead</span>
            <p style="margin-top: 10px; font-size: 0.88rem; color: #CBD5E1;">
                <b>Ownership:</b> <code>modules/vision.py</code><br>
                • OpenCV Canny Edge Detection<br>
                • PIL Preprocessing Pipeline<br>
                • Metadata & Resolution Metrics
            </p>
        </div>
        """, unsafe_allow_html=True)

    with t3:
        st.markdown("""
        <div class="team-card">
            <h4>🎙️ Member 3</h4>
            <span class="meta-tag">Voice & Audio Lead</span>
            <p style="margin-top: 10px; font-size: 0.88rem; color: #CBD5E1;">
                <b>Ownership:</b> <code>modules/voice.py</code><br>
                • gTTS Speech Synthesis Engine<br>
                • Audio Buffer & Byte Streaming<br>
                • Dual Language TTS (EN / HI)
            </p>
        </div>
        """, unsafe_allow_html=True)

    with t4:
        st.markdown("""
        <div class="team-card">
            <h4>🎨 Member 4</h4>
            <span class="meta-tag">UI/UX & QA Lead</span>
            <p style="margin-top: 10px; font-size: 0.88rem; color: #CBD5E1;">
                <b>Ownership:</b> <code>docs/</code> & UI<br>
                • Studio Tabbed Interface<br>
                • Quick Action Presets<br>
                • Viva Report & Testing Suite
            </p>
        </div>
        """, unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("#### 🏛️ System Architecture Flowchart")
    st.code("""
+-----------------------------------------------------------------------------------+
|                           STREAMLIT CLIENT INTERFACE                              |
|  [Text Query]   |   [Webcam / Upload (OpenCV/PIL)]   |   [Mic Audio (Buffer)]     |
+-----------------------------+-------------------------------+---------------------+
                              |                               |
                              +---------------+---------------+
                                              |
                                              v
                              +-------------------------------+
                              |  Multimodal Payload Assembly  |
                              |  (Text + Image + Audio Parts) |
                              +---------------+---------------+
                                              |
                                              v
                              +-------------------------------+
                              |    Google Gemini 2.5 Flash    |
                              |   High-Speed Deep Reasoning   |
                              +---------------+---------------+
                                              |
                              +---------------+---------------+
                              |                               |
                              v                               v
                     [Text Output Stream]           [gTTS Audio Engine]
                              |                               |
                              v                               v
                     Rendered Chat Bubble             Audio Player (MP3)
    """, language="text")
