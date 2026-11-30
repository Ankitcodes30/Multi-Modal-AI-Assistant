# 🎓 Multimodal AI Assistant (Voice + Vision + Text)
## Complete Project Documentation & Viva Defense Guide

---

## 📌 1. Project Overview & Category Details
- **Project Title:** Multimodal AI Assistant (Voice + Vision + Text)
- **Category:** Category E: Advanced Innovation Projects (Code: 246)
- **Domain:** Artificial Intelligence, Natural Language Processing, Computer Vision & Speech Synthesis
- **Core Architecture:** Client-Server Web Architecture with Streamlit Frontend + Gemini Multimodal Engine + OpenCV/PIL Vision Pipeline + gTTS Voice Engine.

---

## 👥 2. Team Member Work Distribution & Viva Role Play

Har member ko viva mein apna hissa explain karna hai. Agar examiner puche *"Aapne is project mein specifically kya kiya?"*, to har member ko ye bolna hai:

```
+-------------------------------------------------------------------------------+
|                       TEAM RESPONSIBILITY BREAKDOWN                           |
+-------------------------------------------------------------------------------+
| Member 1 (Lead): Overall Integration, Gemini API Pipeline & State Management  |
| Member 2:        Vision Pipeline, Image Preprocessing (OpenCV/PIL), Webcam    |
| Member 3:        Voice Engine, Audio Input Processing, Text-to-Speech (gTTS)  |
| Member 4:        UI/UX Design, Session History, Prompt Presets & Evaluation   |
+-------------------------------------------------------------------------------+
```

---

### 👨‍💻 Member 1: Ankit (Team Leader)
* **Title:** System Architect & Backend Integration Lead
* **Primary Ownership:**
  - `app.py` core architecture.
  - Google Gemini API (`google-genai`) integration and Multimodal Payload handling.
  - Temperature, Top-P, and System Instruction parameter tuning.
  - Git repository setup, environment variables (`.env`) security.
* **Viva Questions & Answers:**
  - **Q1: Multimodal AI Assistant traditional chatbot se alag kaise hai?**
    - *Ans:* Traditional chatbots sirf text input aur text output support karte hain. Hamara Multimodal Assistant ek sath text, visual data (images/webcam), aur audio inputs ko ek unified tensor embedding space mein process kar sakta hai aur real-time voice + text output generate karta hai.
  - **Q2: Aapne backend mein kaunsa model aur architecture use kiya?**
    - *Ans:* Humne Google ke `gemini-2.5-flash` model ka use kiya hai via `google-genai` SDK. Iski low latency aur multimodal token processing speed is project ke real-time requirements ke liye ideal hai.
  - **Q3: API security kaise handle ki?**
    - *Ans:* API keys ko hardcode nahi kiya gaya hai. Humne `python-dotenv` ka use karke `.env` file mein rakha hai aur `.gitignore` configure kiya hai taaki sensitive credentials public repo mein leak na hon.

---

### 👨‍💻 Member 2: Vision Lead
* **Title:** Computer Vision & Image Processing Specialist
* **Primary Ownership:**
  - `modules/vision.py` module.
  - Image input handling: File Upload (JPG/PNG/WEBP) aur Live Webcam Capture.
  - Image preprocessing: PIL & OpenCV resizing, aspect ratio preservation, format conversion.
  - Visual reasoning: Object recognition, Scene comprehension, OCR (Optical Character Recognition), aur Visual Math solving.
* **Viva Questions & Answers:**
  - **Q1: Vision module mein input images ko kaise preprocess karte ho?**
    - *Ans:* User chahe webcam se photo le ya local storage se upload kare, hum `Pillow` (PIL) aur `OpenCV` ka use karke image ko validate karte hain, RGB format ensure karte hain, aur dimensions optimize karte hain taaki memory overhead na ho.
  - **Q2: Model image ko kaise samajhta hai?**
    - *Ans:* Image pixels ko Vision Transformer (ViT) patches ya CNN embeddings ke through high-dimensional visual tokens mein convert kiya jata hai, jise LLM ke text tokens ke sath cross-attention layers ke through merge karke answer generate hota hai.
  - **Q3: Agar image blur ya noisy ho to kya hoga?**
    - *Ans:* Humne error handling aur format validation add ki hai jo corrupt images ko reject karti hai aur clean PIL objects hi multimodal pipeline ko pass karti hai.

---

### 👨‍💻 Member 3: Voice Lead
* **Title:** Speech & Audio Processing Specialist
* **Primary Ownership:**
  - `modules/voice.py` module.
  - Voice recording & Audio input handling (Microphone voice prompts).
  - Text-to-Speech (TTS) synthesis using `gTTS` (Google Text-To-Speech).
  - Audio caching and temporary file lifecycle management (`tempfile`).
* **Viva Questions & Answers:**
  - **Q1: Text-to-Speech (TTS) kaise implement kiya?**
    - *Ans:* AI dwara generate kiye gaye text response ko `gTTS` (Google Text-To-Speech) library ko pass kiya jata hai. Ye response ko audio binary stream mein convert karta hai aur temporary MP3 file banakar Streamlit audio player ke through autoplay ya play option deta hai.
  - **Q2: Speech input kaise work karta hai?**
    - *Ans:* Streamlit audio input capture ke through browser mic se user ka audio buffer stream record hota hai, jise temporary audio format mein encode karke multimodal engine ko transcription aur analysis ke liye bheja jata hai.
  - **Q3: Audio processing mein latency kaise optimize ki?**
    - *Ans:* User ko toggle switch diya gaya hai: user jab chahe tabhi audio playback enable kare. Sath hi temporary files ko buffer se efficiently read kiya jata hai taaki disk I/O slow na ho.

---

### 👨‍💻 Member 4: UI/UX & Quality Lead
* **Title:** Frontend Engineering & QA / Evaluation Specialist
* **Primary Ownership:**
  - Streamlit chat interface styling, responsive wide-layout configuration.
  - Chat history session management (`st.session_state`).
  - Quick action preset buttons (OCR extraction, Scene analysis, Object detection, Code explanation).
  - Test case documentation, edge-case testing, and system evaluation metrics.
* **Viva Questions & Answers:**
  - **Q1: Multi-turn conversation history kaise maintain hoti hai?**
    - *Ans:* Streamlit har interaction par re-run hota hai, isliye hum `st.session_state` dictionary ka use karte hain. Chat history, uploaded images, aur audio responses session state mein persist rehte hain taaki context loose na ho.
  - **Q2: Streamlit choose karne ka reason kya tha?**
    - *Ans:* Streamlit purely Python-native framework hai jo reactivity aur component-based state architecture provide karta hai. Isme camera input, audio recording, aur markdown rich formatting bina heavyweight JavaScript dependencies ke securely render ho jate hain.
  - **Q3: Testing mein kya edge cases check kiye?**
    - *Ans:* Humne test kiya:
      1. Khali text input ya bina image ke query.
      2. Invalid image format ya oversize image.
      3. Network timeout jab API unavailable ho.
      4. Large text output ka TTS conversion.

---

## 🛠️ 3. System Architecture Diagram

```
[User Interface (Streamlit Web App)]
   |
   +---> Text Input (st.chat_input / Preset Prompts)
   +---> Vision Input (Webcam / File Upload) ---> [PIL/OpenCV Preprocessing]
   +---> Voice Input (Mic Audio Recording)   ---> [Audio Buffer / STT]
                                                          |
                                                          v
                                      [Multimodal Payload Aggregator]
                                                          |
                                                          v
                                     [Google Gemini Multimodal Engine]
                                                          |
                                                          v
                                        [Generated Response Parser]
                                             |                 |
                                    (Text Stream)       (Audio Stream)
                                             |                 |
                                             v                 v
                                       [Chat UI]     [gTTS Audio Player]
```

---

## 📊 4. Key Performance Highlights for College Demo
1. **Multi-Input Flexibility:** Chahe sirf text pucho, ya photo dikha ke pucho, ya bol kar pucho — system dynamically context switch kar leta hai.
2. **Fast Latency:** Gemini 2.5 Flash lightweight hone ke karan sub-second reasoning speed deta hai.
3. **Zero Heavyweight Hardware Requirement:** Cloud-based multimodal inferencing ki wajah se ye application bina kisi costly GPU ke kisi bhi normal laptop/browser par smoothly chalta hai.
