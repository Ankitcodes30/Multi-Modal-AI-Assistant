"""Persistent user memory extraction and management (ChatGPT/Claude-style)."""

from datetime import datetime, timezone
import re
from typing import Literal, Optional

from pydantic import BaseModel
from sqlalchemy.orm import Session

from core.ai_json import generate_validated_json
from core.models import Memory

MEMORY_HINT_RE = re.compile(
    r"\b(remember|forget|memory|memories|my name|i am|i'm|preparing for|studying|college|branch|"
    r"semester|always|prefer|call me|mera naam|yaad rakh|bhool ja|exam|target|hinglish|bullet|"
    r"concise|short|brief|detailed|step by step|tone|style|format|respond|reply)\b",
    re.IGNORECASE,
)


class MemoryOperation(BaseModel):
    action: Literal["add", "update", "delete"]
    id: Optional[int] = None
    content: str = ""


class MemoryOpSchema(BaseModel):
    operations: list[MemoryOperation] = []


def apply_memory_operations(
    db: Session,
    user_id: int,
    operations: list[MemoryOperation],
) -> list[dict]:
    """Apply add/update/delete memory operations for user_id and return change summaries."""
    changes: list[dict] = []
    existing_rows = db.query(Memory).filter(Memory.user_id == user_id).all()
    by_id = {m.id: m for m in existing_rows}
    existing_texts = {(m.content or "").strip().lower() for m in existing_rows}

    for op in operations[:5]:
        text_val = (op.content or "").strip()[:400]
        if op.action == "add" and text_val:
            if text_val.lower() in existing_texts:
                continue
            row = Memory(user_id=user_id, content=text_val)
            db.add(row)
            db.flush()
            existing_texts.add(text_val.lower())
            by_id[row.id] = row
            changes.append({"action": "added", "id": row.id, "content": row.content})
        elif op.action == "update" and op.id in by_id and text_val:
            row = by_id[op.id]
            row.content = text_val
            row.updated_at = datetime.now(timezone.utc)
            changes.append({"action": "updated", "id": row.id, "content": row.content})
        elif op.action == "delete" and op.id in by_id:
            row = by_id.pop(op.id)
            old_text = row.content
            db.delete(row)
            changes.append({"action": "deleted", "id": op.id, "content": old_text})

    if changes:
        db.commit()
    return changes


def extract_and_apply_memories(
    db: Session,
    user_id: int,
    user_prompt: str,
    gemini_provider=None,
) -> list[dict]:
    """Detect user facts/preferences/forget requests and update persistent memories."""
    text = (user_prompt or "").strip()
    if not text or not MEMORY_HINT_RE.search(text):
        return []

    existing = [
        {"id": m.id, "content": m.content}
        for m in db.query(Memory).filter(Memory.user_id == user_id).order_by(Memory.id.asc()).all()
    ]
    prompt = (
        "You manage a user's long-term AI assistant memory (like ChatGPT Memory).\n"
        f"Existing memories: {existing}\n"
        f"Latest user message: \"{text[:800]}\"\n\n"
        "Decide if the user shared a durable personal fact, goal, or response-style preference "
        "(e.g., prefers short bullets, Hinglish, detailed steps, simple language) or asked to update/forget a memory.\n"
        "If nothing should change, return {\"operations\": []}.\n"
        "Only add/update/delete genuinely useful long-term facts (not one-off questions).\n"
        "Return ONLY JSON: {\"operations\": [{\"action\": \"add\"|\"update\"|\"delete\", \"id\": null_or_int, \"content\": \"concise fact\"}]}"
    )
    try:
        res = generate_validated_json(prompt, MemoryOpSchema, timeout_seconds=20, gemini_provider=gemini_provider)
        if not res.operations:
            return []
        return apply_memory_operations(db, user_id, res.operations)
    except Exception:
        return []
