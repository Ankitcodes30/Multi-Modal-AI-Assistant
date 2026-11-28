import streamlit as st
import os
from dotenv import load_dotenv
from PIL import Image
from modules.vision import process_uploaded_image
from modules.voice import text_to_speech

# Load environment variables
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

# Streamlit Page Config
st.set_page_config(
    page_title="Multimodal AI Assistant",
    page_icon="🤖",
    layout="wide"
)

st.title("🤖 Multimodal AI Assistant (Voice + Vision + Text)")
st.caption("College Final Project - Powered by Gemini & Streamlit")

# Sidebar for Setup & Inputs
with st.sidebar:
    st.header("⚙️ Controls & Inputs")
    if not api_key:
        api_key_input = st.text_input("Enter Gemini API Key:", type="password")
        if api_key_input:
            api_key = api_key_input
            st.success("API Key set for this session!")
        else:
            st.warning("Please provide an API Key to start.")

    st.divider()
    st.subheader("📷 Vision Input")
    input_mode = st.radio("Choose Image Source:", ["None", "Upload Image", "Webcam Capture"])
    
    selected_image = None
    if input_mode == "Upload Image":
        uploaded_file = st.file_uploader("Upload an Image", type=["jpg", "jpeg", "png"])
        if uploaded_file:
            selected_image = process_uploaded_image(uploaded_file)
            st.image(selected_image, caption="Uploaded Image", use_container_width=True)
            
    elif input_mode == "Webcam Capture":
        camera_file = st.camera_input("Take a photo")
        if camera_file:
            selected_image = process_uploaded_image(camera_file)
            st.image(selected_image, caption="Captured Image", use_container_width=True)

    st.divider()
    st.subheader("🔊 Audio Settings")
    enable_voice = st.checkbox("Enable Voice Response (TTS)", value=True)

# Chat History in Session State
if "messages" not in st.session_state:
    st.session_state.messages = []

# Display previous chat messages
for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if "audio" in msg and msg["audio"]:
            st.audio(msg["audio"])

# Chat Input Box
user_prompt = st.chat_input("Ask a question about the image or anything else...")

if user_prompt:
    if not api_key:
        st.error("Please enter a valid Gemini API Key in the sidebar.")
    else:
        # Add user message to UI
        st.session_state.messages.append({"role": "user", "content": user_prompt})
        with st.chat_message("user"):
            st.markdown(user_prompt)

        # Generate Response
        with st.chat_message("assistant"):
            with st.spinner("AI is thinking..."):
                try:
                    from google import genai
                    client = genai.Client(api_key=api_key)

                    # Prepare contents (Multimodal: Image + Text)
                    contents = []
                    if selected_image:
                        contents.append(selected_image)
                    contents.append(user_prompt)

                    response = client.models.generate_content(
                        model="gemini-2.5-flash",
                        contents=contents,
                    )
                    ai_reply = response.text
                    st.markdown(ai_reply)

                    # Optional Voice Output
                    audio_path = None
                    if enable_voice:
                        audio_path = text_to_speech(ai_reply)
                        if audio_path:
                            st.audio(audio_path)

                    # Save to state
                    st.session_state.messages.append({
                        "role": "assistant",
                        "content": ai_reply,
                        "audio": audio_path
                    })

                except Exception as e:
                    st.error(f"Error generating response: {e}")
