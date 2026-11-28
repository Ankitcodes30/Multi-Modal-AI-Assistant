# 🤖 Multimodal AI Assistant (Voice + Vision + Text)

College Capstone / Final Project (Category E - Advanced Innovation Projects)

## 📌 Project Architecture
- **Frontend / UI**: Streamlit
- **Multimodal Engine**: Google Gemini API
- **Vision Processing**: Pillow / OpenCV (`modules/vision.py`)
- **Voice Processing**: SpeechRecognition & gTTS (`modules/voice.py`)

---

## 👥 Team Responsibilities
- **Team Leader (Member 1)**: Core Integration, Git Management, System Architecture (`app.py`)
- **Member 2**: Vision Module, Image/Webcam preprocessing (`modules/vision.py`)
- **Member 3**: Voice Module, STT & TTS pipeline (`modules/voice.py`)
- **Member 4**: UI Customization, Documentation, PPT & Viva Report (`docs/`)

---

## 🚀 Setup Instructions for Teammates

1. **Clone this repository** using GitHub Desktop.
2. **Open folder in VS Code**.
3. **Create a virtual environment**:
   ```bash
   python -m venv venv
   # Activate it (Windows):
   .\venv\Scripts\activate
   ```
4. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```
5. **Set up API Key**:
   - Copy `.env.example` to `.env`
   - Paste your free Gemini API key:
     `GEMINI_API_KEY=your_key_here`
6. **Run the App**:
   ```bash
   streamlit run app.py
   ```
