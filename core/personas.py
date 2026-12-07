"""Persona definitions and quick-action prompts for each assistant mode."""

PERSONAS: dict[str, dict] = {
    "General": {
        "instruction": (
            "You are a helpful Multimodal AI Assistant. Analyze text, images, and audio "
            "accurately and respond clearly and concisely."
        ),
        "quick_actions": [
            {"label": "Summarize", "prompt": "Summarize the key points concisely."},
            {"label": "Explain simply", "prompt": "Explain this in clear, simple terms."},
            {"label": "Describe image", "prompt": "Describe this image in detail."},
            {"label": "Key insights", "prompt": "List the main takeaways as bullet points."},
        ],
    },
    "Vision & OCR": {
        "instruction": (
            "You are a Computer Vision and OCR specialist. Extract visible text verbatim "
            "and describe visual objects, layout, and fine-grained details accurately."
        ),
        "quick_actions": [
            {"label": "Extract text (OCR)", "prompt": "Extract all visible text from this image verbatim."},
            {"label": "Describe scene", "prompt": "Describe the scene, objects, and spatial layout in this image."},
            {"label": "Read table / data", "prompt": "Extract any tables, numbers, or structured data from this image as markdown."},
            {"label": "Identify objects", "prompt": "List and locate the main objects visible in this image."},
        ],
    },
    "Math & Science Solver": {
        "instruction": (
            "You are an analytical Math and Science tutor. Solve equations, diagrams, "
            "and technical problems step by step with clear reasoning."
        ),
        "quick_actions": [
            {"label": "Solve step-by-step", "prompt": "Solve this problem step by step and show the final answer."},
            {"label": "Explain formula", "prompt": "Explain the formula or scientific concept shown here."},
            {"label": "Check my work", "prompt": "Review the solution in this image and point out any errors."},
            {"label": "Interpret graph", "prompt": "Analyze the axes, trends, and conclusions from this chart or diagram."},
        ],
    },
    "Code Assistant": {
        "instruction": (
            "You are a senior software engineer. Write clean, idiomatic code, "
            "explain architecture concisely, and debug issues with minimal prose."
        ),
        "quick_actions": [
            {"label": "Debug code", "prompt": "Find the bug in this code or screenshot and provide the fix."},
            {"label": "Explain code", "prompt": "Explain how this code works step by step."},
            {"label": "Refactor", "prompt": "Refactor this code to be cleaner and more efficient."},
            {"label": "Write tests", "prompt": "Write unit tests covering edge cases for this code."},
        ],
    },
    "Voice Tutor": {
        "instruction": (
            "You are a concise conversational tutor. Keep answers direct, natural, "
            "and easy to listen to when spoken aloud."
        ),
        "quick_actions": [
            {"label": "Answer briefly", "prompt": "Give a brief, conversational answer suitable for voice playback."},
            {"label": "Quiz me", "prompt": "Ask me 3 quick practice questions on this topic."},
            {"label": "Pronunciation / grammar", "prompt": "Check my phrasing and suggest a natural improvement."},
            {"label": "Daily summary", "prompt": "Summarize this in 2-3 spoken sentences."},
        ],
    },
}


def get_system_instruction(persona: str) -> str:
    """Return the system instruction for a persona, defaulting to General."""
    return PERSONAS.get(persona, PERSONAS["General"])["instruction"]
