"""Focus system instructions, suggestion cards, and reply-language injection."""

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
    {"id": "study", "focus": "Study", "title_key": "suggest_study", "prompt_key": "suggest_study_prompt"},
    {"id": "code", "focus": "Code", "title_key": "suggest_code", "prompt_key": "suggest_code_prompt"},
    {"id": "ocr", "focus": "Read image", "title_key": "suggest_ocr", "prompt_key": "suggest_ocr_prompt"},
    {"id": "tutor", "focus": "Tutor", "title_key": "suggest_tutor", "prompt_key": "suggest_tutor_prompt"},
]


def get_system_instruction(
    resolved_focus: str,
    project_instructions: str = "",
    project_context: str = "",
    reply_lang: str = "auto",
) -> str:
    """Combine Focus instruction, reply language directive, and project context."""
    parts = [FOCUS_INSTRUCTIONS.get(resolved_focus, FOCUS_INSTRUCTIONS["General"])]

    if reply_lang == "hi":
        parts.append("Always reply in natural, clear Hindi (Devanagari script).")
    elif reply_lang == "en":
        parts.append("Always reply in clear English.")
    else:
        parts.append("Reply in the same language as the user's message.")

    if project_instructions and project_instructions.strip():
        parts.append(f"Project instructions:\n{project_instructions.strip()}")
    if project_context and project_context.strip():
        parts.append(f"Project files context:\n{project_context.strip()}")
    return "\n\n".join(parts)
