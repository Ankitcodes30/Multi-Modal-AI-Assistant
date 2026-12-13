"""YouTube Question & Topic Navigator utilities."""

import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from config import DATA_DIR, DEFAULT_MODEL

YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
QUESTION_NUM_RE = re.compile(r"^(?:question|ques|q|prashn|प्रश्‍न|प्रश्न)?\s*#?\s*(\d{1,3})\s*$", re.IGNORECASE)
_VIDEO_INDEX_CACHE: dict[str, list[dict]] = {}
_TRANSCRIPT_CACHE: dict[str, list[dict]] = {}
YT_CACHE_DIR = DATA_DIR / "yt_cache"


def _load_disk_cache(video_id: str) -> dict:
    try:
        path = YT_CACHE_DIR / f"{video_id}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def _save_disk_cache(video_id: str, **updates) -> None:
    try:
        YT_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path = YT_CACHE_DIR / f"{video_id}.json"
        data = _load_disk_cache(video_id)
        data.update(updates)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def extract_video_id(url: str) -> str:
    """Extract the 11-character YouTube video ID from common YouTube URLs."""
    raw = (url or "").strip()
    if not raw:
        raise ValueError("Please enter a YouTube video URL.")
    if YT_ID_RE.match(raw):
        return raw

    parsed = urlparse(raw)
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]

    vid = ""
    if host == "youtu.be":
        vid = parsed.path.lstrip("/").split("/")[0]
    elif host in ("youtube.com", "m.youtube.com", "music.youtube.com"):
        if parsed.path == "/watch":
            vid = parse_qs(parsed.query).get("v", [""])[0]
        else:
            parts = [p for p in parsed.path.split("/") if p]
            if len(parts) >= 2 and parts[0] in ("embed", "shorts", "live", "v"):
                vid = parts[1]

    if not YT_ID_RE.match(vid):
        raise ValueError("Invalid YouTube URL. Please paste a valid video link.")
    return vid


def format_timestamp(seconds: float) -> str:
    """Format seconds into MM:SS or HH:MM:SS."""
    total = max(0, int(seconds))
    hrs, rem = divmod(total, 3600)
    mins, secs = divmod(rem, 60)
    if hrs:
        return f"{hrs}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def fetch_transcript(video_id: str) -> list[dict]:
    """Fetch transcript segments [{text, start, duration}] for a YouTube video (memory + disk cached)."""
    if video_id in _TRANSCRIPT_CACHE:
        return _TRANSCRIPT_CACHE[video_id]
    disk = _load_disk_cache(video_id)
    if disk.get("transcript"):
        _TRANSCRIPT_CACHE[video_id] = disk["transcript"]
        return disk["transcript"]

    from youtube_transcript_api import YouTubeTranscriptApi

    api = YouTubeTranscriptApi()
    try:
        tlist = api.list(video_id)
        try:
            transcript = tlist.find_transcript(["en", "en-IN", "en-US", "hi"])
        except Exception:
            transcript = next(iter(tlist))
        fetched = transcript.fetch()
    except Exception as exc:
        msg = str(exc)
        if "IpBlocked" in type(exc).__name__ or "blocking requests" in msg.lower():
            raise ValueError("YouTube temporarily rate-limited transcript requests. Please wait a minute and try again.") from exc
        raise ValueError("Could not fetch transcript for this video. Captions may be disabled.") from exc

    segments: list[dict] = []
    for item in fetched:
        text = getattr(item, "text", None) if not isinstance(item, dict) else item.get("text")
        start = getattr(item, "start", None) if not isinstance(item, dict) else item.get("start")
        duration = getattr(item, "duration", 0.0) if not isinstance(item, dict) else item.get("duration", 0.0)
        clean = (text or "").replace("\n", " ").strip()
        if clean and start is not None:
            segments.append({"text": clean, "start": float(start), "duration": float(duration or 0.0)})

    if not segments:
        raise ValueError("Transcript is empty for this video.")
    _TRANSCRIPT_CACHE[video_id] = segments
    _save_disk_cache(video_id, transcript=segments)
    return segments


def _chunk_transcript(segments: list[dict], chunk_chars: int = 150000) -> list[str]:
    """Split full transcript into [MM:SS|SEC] chunks covering 100% of long videos."""
    chunks: list[str] = []
    lines: list[str] = []
    used = 0
    for seg in segments:
        sec = int(seg["start"])
        line = f"[{format_timestamp(sec)}|{sec}] {seg['text']}"
        if lines and used + len(line) + 1 > chunk_chars:
            chunks.append("\n".join(lines))
            lines = []
            used = 0
        lines.append(line)
        used += len(line) + 1
    if lines:
        chunks.append("\n".join(lines))
    return chunks


def _compact_transcript(segments: list[dict], max_chars: int = 180000) -> str:
    """Format transcript segments into compact [MM:SS | SEC] lines within a char budget."""
    chunks = _chunk_transcript(segments, chunk_chars=max_chars)
    return chunks[0] if chunks else ""


def _fallback_keyword_search(segments: list[dict], query: str) -> list[dict]:
    """Simple fallback search over transcript segments when AI is unavailable."""
    q = (query or "").strip().lower()
    tokens = [t for t in re.findall(r"[a-z0-9\u0900-\u097F]+", q) if len(t) > 1]
    num_match = re.search(r"\b(\d+)\b", q)

    scored: list[tuple[int, int, str]] = []
    for seg in segments:
        text_lower = seg["text"].lower()
        score = sum(1 for tok in tokens if tok in text_lower)
        if num_match and re.search(rf"\b(?:q|question|ques|prashn)?\s*{num_match.group(1)}\b", text_lower):
            score += 3
        if score > 0:
            scored.append((score, int(seg["start"]), seg["text"]))

    scored.sort(key=lambda x: (-x[0], x[1]))
    results: list[dict] = []
    seen_buckets: set[int] = set()
    for _score, sec, text in scored:
        bucket = sec // 30
        if bucket in seen_buckets:
            continue
        seen_buckets.add(bucket)
        results.append({
            "start_seconds": sec,
            "timestamp": format_timestamp(sec),
            "label": text[:120],
        })
        if len(results) >= 3:
            break
    return results


def _build_question_index(segments: list[dict], gemini_provider) -> list[dict]:
    """Extract chronological questions [{seq, q, set, start_seconds, label}] across all chunks."""
    from google.genai import types

    chunks = _chunk_transcript(segments, chunk_chars=150000)
    client = gemini_provider._get_client()
    all_items: list[dict] = []
    seq = 1
    current_set = 1
    prev_q = 0

    for idx, chunk_text in enumerate(chunks):
        prompt = (
            "You are analyzing a lecture transcript chunk where each line starts with [MM:SS|SECONDS].\n"
            f"This is chunk {idx + 1} of {len(chunks)}. Previous question was Q{prev_q} in Set {current_set}.\n"
            "List EVERY question/problem solved in this chunk in strict chronological order.\n"
            "RULES:\n"
            "- Record 'q' as the ACTUAL question number on the slide/spoken (e.g., 1..30).\n"
            "- If a new exam shift/paper/set restarts from Question 1 ('शुरू करते हैं सवाल नंबर एक', 'Question 1 again'), "
            "increment 'set' by 1 and restart 'q' from 1!\n"
            "- If the teacher says 'अगला सवाल' / 'next question' without a number, increment 'q' by 1.\n"
            "- Do NOT treat numbers inside a math/reasoning problem as question numbers.\n"
            'Return ONLY a JSON array: [{"set": 1, "q": 1, "start_seconds": 242, "label": "Short topic"}, ...]\n\n'
            f"Transcript:\n{chunk_text}"
        )
        try:
            resp = client.models.generate_content(
                model=DEFAULT_MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.0),
            )
            raw = (getattr(resp, "text", "") or "").strip()
            raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE | re.DOTALL).strip()
            items = json.loads(raw)
        except Exception:
            continue

        for item in items:
            if not isinstance(item, dict) or "q" not in item:
                continue
            q_num = int(item["q"])
            set_num = int(item.get("set") or current_set)
            if set_num < current_set:
                set_num = current_set
            elif q_num < prev_q and prev_q >= 5 and set_num == current_set:
                set_num = current_set + 1
            current_set = set_num
            prev_q = q_num
            all_items.append({
                "seq": seq,
                "set": set_num,
                "q": q_num,
                "start_seconds": max(0, int(float(item.get("start_seconds", 0)))),
                "label": str(item.get("label") or f"Question {q_num}").strip()[:160],
            })
            seq += 1

    return all_items


def find_question_timestamps(
    segments: list[dict],
    query: str,
    gemini_provider=None,
    video_id: str | None = None,
) -> dict:
    """Use Gemini (with chronological index cache + keyword fallback) to locate a question or topic."""
    clean_query = (query or "").strip()
    if not clean_query:
        raise ValueError("Please enter a question number or topic to find.")

    q_match = QUESTION_NUM_RE.match(clean_query)
    if q_match and gemini_provider is not None and gemini_provider.is_available():
        target_q = int(q_match.group(1))
        try:
            index = _VIDEO_INDEX_CACHE.get(video_id) if video_id else None
            if not index and video_id:
                disk = _load_disk_cache(video_id)
                if disk.get("index_v3") and disk.get("index"):
                    index = disk["index"]
                    _VIDEO_INDEX_CACHE[video_id] = index
            if not index:
                index = _build_question_index(segments, gemini_provider)
                if video_id and index:
                    _VIDEO_INDEX_CACHE[video_id] = index
                    _save_disk_cache(video_id, index=index, index_v3=True)

            has_multi_sets = len({item.get("set", 1) for item in index}) > 1
            exact = [item for item in index if item["q"] == target_q]
            if exact:
                matches = []
                for item in exact[:5]:
                    sec = item["start_seconds"]
                    prefix = f"Set {item.get('set', 1)} · Q{target_q}" if has_multi_sets else f"Q{target_q}"
                    matches.append({
                        "start_seconds": sec,
                        "timestamp": format_timestamp(sec),
                        "label": f"{prefix}: {item['label']}",
                    })
                summary = (
                    f"Found {len(exact)} occurrence(s) of Question {target_q} across sets."
                    if has_multi_sets and len(exact) > 1
                    else f"Question {target_q} starts at {matches[0]['timestamp']} ({len(index)} questions indexed)."
                )
                return {"found": True, "matches": matches, "summary": summary}

            seq_match = [item for item in index if item.get("seq") == target_q]
            if seq_match:
                item = seq_match[0]
                sec = item["start_seconds"]
                return {
                    "found": True,
                    "matches": [{
                        "start_seconds": sec,
                        "timestamp": format_timestamp(sec),
                        "label": f"Overall #{target_q} (Set {item.get('set', 1)} · Q{item['q']}): {item['label']}",
                    }],
                    "summary": f"Overall question #{target_q} is Set {item.get('set', 1)} Q{item['q']} at {format_timestamp(sec)}.",
                }
        except Exception:
            pass

    if gemini_provider is not None and gemini_provider.is_available():
        try:
            from google.genai import types

            chunks = _chunk_transcript(segments, chunk_chars=150000)
            client = gemini_provider._get_client()
            collected: list[dict] = []
            summary = ""
            for chunk_text in chunks:
                prompt = (
                    "You are an expert educational video navigator. Below is a YouTube lecture transcript "
                    "where each line starts with [MM:SS|SECONDS].\n"
                    f"User wants to find: \"{clean_query}\"\n\n"
                    "Find the exact starting timestamp(s) where this topic or question is introduced and explained.\n"
                    "Return ONLY valid JSON in this exact format:\n"
                    '{"found": true, "matches": [{"start_seconds": 123, "label": "Short description of what starts here"}], "summary": "One sentence summary"}\n'
                    "Include up to 3 best matches ordered by relevance. If not found in this chunk, set found to false and matches to [].\n\n"
                    f"Transcript:\n{chunk_text}"
                )
                try:
                    resp = client.models.generate_content(
                        model=DEFAULT_MODEL,
                        contents=prompt,
                        config=types.GenerateContentConfig(temperature=0.0),
                    )
                    raw = (getattr(resp, "text", "") or "").strip()
                    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw, flags=re.IGNORECASE | re.DOTALL).strip()
                    data = json.loads(raw)
                    for m in (data.get("matches") or [])[:3]:
                        sec = max(0, int(float(m.get("start_seconds", 0))))
                        collected.append({
                            "start_seconds": sec,
                            "timestamp": format_timestamp(sec),
                            "label": str(m.get("label") or "").strip()[:160],
                        })
                    if not summary and data.get("summary") and data.get("found"):
                        summary = str(data.get("summary")).strip()
                except Exception:
                    continue
                if len(collected) >= 3:
                    break
            if collected:
                return {
                    "found": True,
                    "matches": collected[:3],
                    "summary": summary,
                }
        except Exception:
            pass

    fallback = _fallback_keyword_search(segments, clean_query)
    if fallback:
        return {
            "found": True,
            "matches": fallback,
            "summary": "Matched directly from video transcript.",
        }
    return {
        "found": False,
        "matches": [],
        "summary": "Could not find that question or topic in the available transcript.",
    }
