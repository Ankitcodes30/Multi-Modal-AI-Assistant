"""Study Pack Pydantic schema and map-reduce generator."""

from pydantic import BaseModel, Field, field_validator, model_validator

from config import DEFAULT_MODEL
from core.ai_json import generate_validated_json
from core.personas import REPLY_LANGUAGE_NAMES
from core.providers import get_provider
from core.youtube import format_timestamp


class KeyTermItem(BaseModel):
    term: str
    meaning: str

    @field_validator("term", "meaning")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        s = (v or "").strip()
        if not s:
            raise ValueError("Empty key term or meaning.")
        return s


class FlashcardItem(BaseModel):
    front: str
    back: str

    @field_validator("front", "back")
    @classmethod
    def _non_empty(cls, v: str) -> str:
        s = (v or "").strip()
        if not s:
            raise ValueError("Empty flashcard side.")
        return s


class McqItem(BaseModel):
    question: str
    options: list[str]
    answer_index: int
    explanation: str

    @field_validator("question", "explanation")
    @classmethod
    def _non_empty_text(cls, v: str) -> str:
        s = (v or "").strip()
        if not s:
            raise ValueError("Empty question or explanation.")
        return s

    @field_validator("options")
    @classmethod
    def _validate_options(cls, v: list[str]) -> list[str]:
        cleaned = [(o or "").strip() for o in (v or []) if (o or "").strip()]
        if len(cleaned) != 4:
            raise ValueError("Each MCQ must have exactly 4 non-empty options.")
        return cleaned

    @model_validator(mode="after")
    def _check_answer_index(self):
        if self.answer_index < 0 or self.answer_index >= len(self.options):
            raise ValueError("answer_index out of bounds.")
        return self


class TimestampItem(BaseModel):
    seconds: int = Field(ge=0)
    label: str

    @field_validator("label")
    @classmethod
    def _non_empty_label(cls, v: str) -> str:
        s = (v or "").strip()
        if not s:
            raise ValueError("Empty timestamp label.")
        return s


class StudyPackPayload(BaseModel):
    title: str
    summary: list[str]
    key_terms: list[KeyTermItem]
    flashcards: list[FlashcardItem]
    mcqs: list[McqItem]
    timestamps: list[TimestampItem] = []

    @field_validator("title")
    @classmethod
    def _non_empty_title(cls, v: str) -> str:
        s = (v or "").strip()
        if not s:
            raise ValueError("Empty title.")
        return s[:200]

    @field_validator("summary")
    @classmethod
    def _validate_summary(cls, v: list[str]) -> list[str]:
        cleaned = [(s or "").strip() for s in (v or []) if (s or "").strip()]
        if not cleaned:
            raise ValueError("Summary cannot be empty.")
        return cleaned[:8]

    @field_validator("key_terms")
    @classmethod
    def _trim_terms(cls, v: list[KeyTermItem]) -> list[KeyTermItem]:
        if not v:
            raise ValueError("Key terms cannot be empty.")
        return v[:15]

    @field_validator("flashcards")
    @classmethod
    def _trim_cards(cls, v: list[FlashcardItem]) -> list[FlashcardItem]:
        if not v:
            raise ValueError("Flashcards cannot be empty.")
        return v[:15]

    @field_validator("mcqs")
    @classmethod
    def _trim_mcqs(cls, v: list[McqItem]) -> list[McqItem]:
        if not v:
            raise ValueError("MCQs cannot be empty.")
        return v[:10]


def _summarize_chunk(chunk_text: str, gemini_provider) -> str:
    """Summarize one large chunk for map-reduce Study Pack generation."""
    from google.genai import types

    client = gemini_provider._get_client()
    resp = client.models.generate_content(
        model=DEFAULT_MODEL,
        contents=(
            "Summarize the key concepts, definitions, formulas, and important timestamps (if present) "
            "from this study material chunk concisely:\n\n" + chunk_text
        ),
        config=types.GenerateContentConfig(temperature=0.0, http_options={"timeout": 90000}),
    )
    return (getattr(resp, "text", "") or "").strip()


def generate_study_pack_payload(
    raw_text: str,
    is_youtube: bool = False,
    reply_lang: str = "auto",
    gemini_provider=None,
) -> StudyPackPayload:
    """Generate a validated StudyPackPayload, using map-reduce if raw_text exceeds 120k chars."""
    prov = gemini_provider or get_provider("gemini")
    if not prov or not prov.is_available():
        raise ValueError("Gemini API key is not configured.")

    text = (raw_text or "").strip()
    if len(text) < 40:
        raise ValueError("Input text is too short to build a study pack.")

    if len(text) > 120000:
        chunks = [text[i : i + 110000] for i in range(0, len(text), 110000)]
        summaries = [_summarize_chunk(c, prov) for c in chunks[:8]]
        source_material = "\n\n---\n\n".join(s for s in summaries if s)
    else:
        source_material = text

    if reply_lang in REPLY_LANGUAGE_NAMES:
        lang_hint = f"Write all content in clear {REPLY_LANGUAGE_NAMES[reply_lang]}."
    else:
        lang_hint = "Match the language of the source material."

    ts_rule = (
        '"timestamps": [{"seconds": 120, "label": "Topic name"}] (5-10 key section timestamps from [MM:SS|SEC] markers)'
        if is_youtube
        else '"timestamps": []'
    )

    prompt = (
        "Create an exam-focused Study Pack from the material below.\n"
        f"{lang_hint}\n"
        "IMPORTANT:\n"
        "- If the user asks for a study plan or provides a syllabus/topic list, make 'summary' an actionable "
        "phased study plan covering those topics, AND generate 'key_terms', 'flashcards', and 'mcqs' on the "
        "actual subject concepts, formulas, and exam problems from those topics (NEVER ask meta-questions about "
        "the syllabus list itself).\n"
        "Return ONLY valid JSON matching this exact schema:\n"
        "{\n"
        '  "title": "Concise study pack title",\n'
        '  "summary": ["5 to 8 concise bullet points"],\n'
        '  "key_terms": [{"term": "Term", "meaning": "Clear exam-ready definition"}],\n'
        '  "flashcards": [{"front": "Question/prompt", "back": "Concise answer"}],\n'
        '  "mcqs": [{"question": "...", "options": ["A", "B", "C", "D"], "answer_index": 0, "explanation": "..."}],\n'
        f"  {ts_rule}\n"
        "}\n"
        "Counts: 5-8 summary bullets, 8-15 key_terms, 10-15 flashcards, 10 mcqs (each with 4 options, answer_index 0-3).\n\n"
        f"Material:\n{source_material}"
    )

    payload = generate_validated_json(prompt, StudyPackPayload, timeout_seconds=90, gemini_provider=prov)
    if not is_youtube:
        payload.timestamps = []
    return payload


def format_segments_for_pack(segments: list[dict]) -> str:
    """Format YouTube transcript segments with [MM:SS|SEC] markers."""
    return "\n".join(
        f"[{format_timestamp(int(s['start']))}|{int(s['start'])}] {s['text']}"
        for s in segments
        if s.get("text")
    )
