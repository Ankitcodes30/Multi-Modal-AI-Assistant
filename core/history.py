"""Pure conversation history builder."""

from config import MAX_HISTORY_TURNS, RECENT_IMAGE_TURNS


def build_history(
    messages: list[dict],
    max_turns: int = MAX_HISTORY_TURNS,
    recent_image_turns: int = RECENT_IMAGE_TURNS,
) -> dict:
    """
    Build normalized text history (last `max_turns` turns, up to 2*max_turns messages)
    and determine if a recent image should be re-attached for follow-up context.

    - Only includes complete messages (skips truncated/incomplete assistant turns).
    - Maps roles strictly to 'user' and 'model' (never 'assistant').
    - Replaces image payloads in text history with '[image attached]'.
    """
    complete = [
        m for m in messages
        if not (m.get("role") in ("assistant", "model") and m.get("incomplete"))
    ]

    # Keep last max_turns user+model exchanges (2 messages per turn)
    window = complete[-(max_turns * 2) :]

    # Check if an image appeared in the last `recent_image_turns` turns
    recent_window = window[-(recent_image_turns * 2) :]
    recent_image_b64 = None
    for msg in reversed(recent_window):
        if msg.get("role") == "user" and msg.get("image_b64"):
            recent_image_b64 = msg["image_b64"]
            break

    normalized: list[dict] = []
    for msg in window:
        raw_role = msg.get("role", "user")
        role = "model" if raw_role in ("assistant", "model") else "user"
        text = (msg.get("content") or "").strip()
        if msg.get("has_image") or msg.get("image_b64"):
            prefix = "[image attached]"
            text = f"{prefix} {text}".strip() if text else prefix
        if text:
            normalized.append({"role": role, "content": text})

    return {
        "messages": normalized,
        "recent_image_b64": recent_image_b64,
    }
