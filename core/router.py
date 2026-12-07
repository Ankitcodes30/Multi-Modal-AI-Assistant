"""Pure Focus auto-router."""

import re

MATH_RE = re.compile(
    r"(\\[a-zA-Z]+|\d+\s*[\+\-\*/\^=]\s*\d+|solve|equation|integral|derivative|matrix|theorem|proof|calculate|physics|chemistry|stoichiometry)",
    re.IGNORECASE,
)

CODE_RE = re.compile(
    r"(```|def\s+\w+|class\s+\w+|function\s+\w+|import\s+\w+|const\s+\w+|let\s+\w+|SELECT\s+.+FROM|traceback|exception|stack\s*trace|refactor|debug|regex|sql|python|javascript|typescript)",
    re.IGNORECASE,
)


def route_focus(focus: str, prompt: str = "", has_image: bool = False) -> str:
    """Resolve Focus ('Auto' -> 'Study' | 'Code' | 'Read image' | 'General')."""
    if focus and focus != "Auto":
        return focus
    if has_image:
        return "Read image"
    text = prompt or ""
    if CODE_RE.search(text):
        return "Code"
    if MATH_RE.search(text):
        return "Study"
    return "General"
