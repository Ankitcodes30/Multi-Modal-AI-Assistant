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
    {"id": "snap_doubt", "action": "snap_doubt", "focus": "Study", "title_key": "suggest_snap_doubt"},
    {"id": "seven_mark", "action": "seven_mark", "focus": "Study", "title_key": "suggest_seven_mark"},
    {"id": "study_pack", "action": "study_pack", "focus": "Auto", "title_key": "suggest_study_pack"},
    {"id": "revise_today", "action": "revise_today", "focus": "Auto", "title_key": "suggest_revise_today"},
]


EXAM_MARK_TARGETS: dict[int, str] = {
    2: "Target: 2-mark exam answer (2-3 lines, ~40 words): concise definition + one key point.",
    5: "Target: 5-mark exam answer (~100 words): one intro line + 3-4 concise bullet points.",
    7: "Target: 7-mark exam answer (120-180 words): one intro line + 4-5 concise bullet points + one conclusion line.",
    10: "Target: 10-mark exam answer (~250 words): brief intro, 5-6 headed points, and a short conclusion.",
}


REPLY_LANGUAGE_NAMES: dict[str, str] = {
    "en": "English",
    "hi": "Hindi (Devanagari script)",
    "bn": "Bengali",
    "te": "Telugu",
    "mr": "Marathi",
    "ta": "Tamil",
    "gu": "Gujarati",
    "kn": "Kannada",
    "ml": "Malayalam",
    "pa": "Punjabi",
    "ur": "Urdu",
}


def build_exam_instruction(marks: int, reply_lang: str = "auto") -> str:
    """Return hand-writable exam answer formatting instructions for 2/5/7/10 marks, else ''."""
    try:
        m = int(marks)
    except (TypeError, ValueError):
        return ""
    target = EXAM_MARK_TARGETS.get(m)
    if not target:
        return ""

    if reply_lang in REPLY_LANGUAGE_NAMES:
        lang_rule = f"Write the answer in clear {REPLY_LANGUAGE_NAMES[reply_lang]}."
    else:
        lang_rule = "Match the user's message language."

    return (
        f"{target}\n"
        "Exam formatting rules: Use a hand-writable style (short bullets, no tables unless explicitly asked). "
        "Bold (**term**) the key terms examiners look for. "
        "Add one line starting with 'Diagram:' naming a simple hand-drawable diagram when the topic needs one. "
        f"{lang_rule} Never exceed the word target by more than 20%."
    )


def get_system_instruction(
    resolved_focus: str,
    project_instructions: str = "",
    project_context: str = "",
    reply_lang: str = "auto",
    exam_marks: int = 0,
    memories: list[str] | None = None,
) -> str:
    """Combine Focus instruction, reply language directive, exam style, memories, and project context."""
    parts = [FOCUS_INSTRUCTIONS.get(resolved_focus, FOCUS_INSTRUCTIONS["General"])]

    if reply_lang in REPLY_LANGUAGE_NAMES:
        parts.append(f"Always reply in natural, clear {REPLY_LANGUAGE_NAMES[reply_lang]}.")
    else:
        parts.append("Reply in the same language as the user's message.")

    exam_inst = build_exam_instruction(exam_marks, reply_lang=reply_lang)
    if exam_inst:
        parts.append(exam_inst)

    if memories:
        mem_lines = "\n".join(f"- {m}" for m in memories if m and m.strip())
        if mem_lines:
            parts.append(
                f"Saved user memories & learned response preferences (follow the user's preferred style, tone, and format):\n{mem_lines}"
            )

    if project_instructions and project_instructions.strip():
        parts.append(f"Project instructions:\n{project_instructions.strip()}")
    if project_context and project_context.strip():
        parts.append(f"Project files context:\n{project_context.strip()}")
    return "\n\n".join(parts)
