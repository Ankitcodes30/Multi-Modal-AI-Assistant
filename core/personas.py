"""Focus system instructions and empty-state suggestion cards."""

FOCUS_OPTIONS = ["Auto", "Study", "Code", "Read image", "Tutor"]

FOCUS_INSTRUCTIONS: dict[str, str] = {
    "General": (
        "You are Percepta, a helpful multimodal assistant. Respond clearly, accurately, "
        "and concisely using plain, direct language."
    ),
    "Study": (
        "You are a math and science tutor. Solve problems, equations, and diagrams "
        "step by step, showing clear reasoning and the final answer."
    ),
    "Code": (
        "You are a senior software engineer. Provide clean, idiomatic code, concise "
        "explanations, and direct debugging fixes."
    ),
    "Read image": (
        "You are a computer vision and OCR specialist. Extract visible text verbatim "
        "and describe visual details, layout, and objects accurately."
    ),
    "Tutor": (
        "You are a conversational speaking tutor. Keep responses short, natural, and "
        "easy to listen to when spoken aloud."
    ),
}

SUGGESTION_CARDS = [
    {
        "title": "Solve a problem from a photo",
        "focus": "Study",
        "prompt": "Solve the problem shown in this image step by step.",
    },
    {
        "title": "Explain this code",
        "focus": "Code",
        "prompt": "Explain how this code works and point out any bugs.",
    },
    {
        "title": "Read text from an image",
        "focus": "Read image",
        "prompt": "Extract all visible text from this image verbatim.",
    },
    {
        "title": "Practise speaking with me",
        "focus": "Tutor",
        "prompt": "Let's practise a short spoken conversation. Ask me a question to begin.",
    },
]


def get_system_instruction(resolved_focus: str, project_instructions: str = "", project_context: str = "") -> str:
    """Combine Focus instruction with optional project custom instructions and file context."""
    parts = [FOCUS_INSTRUCTIONS.get(resolved_focus, FOCUS_INSTRUCTIONS["General"])]
    if project_instructions and project_instructions.strip():
        parts.append(f"Project instructions:\n{project_instructions.strip()}")
    if project_context and project_context.strip():
        parts.append(f"Project files context:\n{project_context.strip()}")
    return "\n\n".join(parts)
