"""Document text extraction for PDF, DOCX, TXT, and CSV files."""

import csv
import io
from pathlib import Path
from docx import Document
from pypdf import PdfReader
from config import DOCUMENT_EXTENSIONS, MAX_FILE_BYTES

MAX_EXTRACTED_CHARS = 24000


def extract_text_from_file(filename: str, raw_bytes: bytes) -> str:
    """Extract plain text from PDF, DOCX, TXT, or CSV bytes with size and format checks."""
    if not raw_bytes:
        raise ValueError("Uploaded file is empty.")
    if len(raw_bytes) > MAX_FILE_BYTES:
        raise ValueError("File exceeds the 10 MB limit.")

    ext = Path(filename or "").suffix.lower()
    if ext not in DOCUMENT_EXTENSIONS:
        raise ValueError(f"Unsupported document format: {ext or 'unknown'}.")

    if ext == ".txt":
        text = raw_bytes.decode("utf-8", errors="replace")
    elif ext == ".csv":
        decoded = raw_bytes.decode("utf-8", errors="replace")
        reader = csv.reader(io.StringIO(decoded))
        rows = [", ".join(row) for row in reader]
        text = "\n".join(rows)
    elif ext == ".pdf":
        reader = PdfReader(io.BytesIO(raw_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n\n".join(p.strip() for p in pages if p.strip())
    elif ext == ".docx":
        doc = Document(io.BytesIO(raw_bytes))
        text = "\n".join(p.text for p in doc.paragraphs if p.text.strip())
    else:
        raise ValueError("Unsupported document format.")

    text = text.strip()
    if len(text) > MAX_EXTRACTED_CHARS:
        text = text[:MAX_EXTRACTED_CHARS] + "\n\n[truncated]"
    return text
