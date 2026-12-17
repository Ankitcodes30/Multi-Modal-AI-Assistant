"""SQLite database engine, FTS5 search index, and session management."""

from sqlalchemy import create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker
from config import DATABASE_URL

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def init_db() -> None:
    """Create all tables, run lightweight column migrations, and initialize FTS5 index."""
    import core.models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _ensure_sqlite_migrations()


def _ensure_sqlite_migrations() -> None:
    if not DATABASE_URL.startswith("sqlite"):
        return
    with engine.begin() as conn:
        # Lightweight column additions for existing databases
        user_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(users)"))}
        if "google_sub" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN google_sub VARCHAR(255)"))
        if "picture" not in user_cols:
            conn.execute(text("ALTER TABLE users ADD COLUMN picture VARCHAR(512) DEFAULT ''"))

        pf_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(project_files)"))}
        if "user_id" not in pf_cols:
            conn.execute(text("ALTER TABLE project_files ADD COLUMN user_id INTEGER"))

        proj_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(projects)"))}
        if proj_cols and "grounded" not in proj_cols:
            conn.execute(text("ALTER TABLE projects ADD COLUMN grounded BOOLEAN DEFAULT 0"))

        us_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(user_settings)"))}
        if "tts_voice" not in us_cols:
            conn.execute(text("ALTER TABLE user_settings ADD COLUMN tts_voice VARCHAR(20) DEFAULT 'com'"))
        if "tts_speed" not in us_cols:
            conn.execute(text("ALTER TABLE user_settings ADD COLUMN tts_speed FLOAT DEFAULT 1.25"))
        if "tokens_used" not in us_cols:
            conn.execute(text("ALTER TABLE user_settings ADD COLUMN tokens_used INTEGER DEFAULT 0"))
        if "token_limit" not in us_cols:
            conn.execute(text("ALTER TABLE user_settings ADD COLUMN token_limit INTEGER DEFAULT 100000"))
        if "exam_marks" not in us_cols:
            conn.execute(text("ALTER TABLE user_settings ADD COLUMN exam_marks INTEGER DEFAULT 0"))
        if "timezone" not in us_cols:
            conn.execute(text("ALTER TABLE user_settings ADD COLUMN timezone VARCHAR(64) DEFAULT 'Asia/Kolkata'"))
        if "plan" not in us_cols:
            conn.execute(text("ALTER TABLE user_settings ADD COLUMN plan VARCHAR(20) DEFAULT 'free'"))
        if "plan_expires_at" not in us_cols:
            conn.execute(text("ALTER TABLE user_settings ADD COLUMN plan_expires_at DATETIME"))
        if "tokens_reset_at" not in us_cols:
            conn.execute(text("ALTER TABLE user_settings ADD COLUMN tokens_reset_at DATETIME"))

        msg_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(messages)"))}
        if "image_url" not in msg_cols:
            conn.execute(text("ALTER TABLE messages ADD COLUMN image_url TEXT DEFAULT ''"))
        if "attachments_json" not in msg_cols:
            conn.execute(text("ALTER TABLE messages ADD COLUMN attachments_json TEXT DEFAULT '[]'"))

        # FTS5 virtual table for per-user chat title + message content search
        conn.execute(text(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS search_fts USING fts5(
                user_id UNINDEXED,
                chat_id UNINDEXED,
                message_id UNINDEXED,
                title,
                content
            )
            """
        ))
        fts_count = conn.execute(text("SELECT COUNT(*) FROM search_fts")).scalar() or 0
        chat_count = conn.execute(text("SELECT COUNT(*) FROM chats")).scalar() or 0
        if fts_count == 0 and chat_count > 0:
            rebuild_fts_index(conn)

        conn.execute(text(
            """
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                project_id UNINDEXED,
                chunk_id UNINDEXED,
                file_id UNINDEXED,
                filename UNINDEXED,
                content
            )
            """
        ))


def rebuild_fts_index(conn) -> None:
    """Rebuild FTS5 index from existing chats and messages."""
    conn.execute(text("DELETE FROM search_fts"))
    conn.execute(text(
        """
        INSERT INTO search_fts(user_id, chat_id, message_id, title, content)
        SELECT c.user_id, c.id, m.id, COALESCE(c.title, ''), COALESCE(m.content, '')
        FROM messages m
        JOIN chats c ON c.id = m.chat_id
        """
    ))
    conn.execute(text(
        """
        INSERT INTO search_fts(user_id, chat_id, message_id, title, content)
        SELECT c.user_id, c.id, 0, COALESCE(c.title, ''), ''
        FROM chats c
        WHERE NOT EXISTS (SELECT 1 FROM messages m WHERE m.chat_id = c.id)
        """
    ))


def sync_fts_message(db, user_id: int, chat_id: str, message_id: int, title: str, content: str) -> None:
    """Insert or update a message row in FTS5."""
    db.execute(
        text("DELETE FROM search_fts WHERE chat_id = :cid AND message_id = :mid"),
        {"cid": chat_id, "mid": message_id},
    )
    db.execute(
        text(
            "INSERT INTO search_fts(user_id, chat_id, message_id, title, content) "
            "VALUES (:uid, :cid, :mid, :title, :content)"
        ),
        {"uid": user_id, "cid": chat_id, "mid": message_id, "title": title or "", "content": content or ""},
    )


def sync_fts_chat_title(db, chat_id: str, title: str) -> None:
    """Update title across all FTS5 rows for a chat."""
    db.execute(
        text("UPDATE search_fts SET title = :title WHERE chat_id = :cid"),
        {"title": title or "", "cid": chat_id},
    )


def delete_fts_chat(db, chat_id: str) -> None:
    """Remove all FTS5 entries for a deleted chat."""
    db.execute(text("DELETE FROM search_fts WHERE chat_id = :cid"), {"cid": chat_id})


def chunk_text(raw: str, size: int = 800, overlap: int = 100) -> list[str]:
    """Split text into ~800-char chunks with 100-char overlap."""
    clean = (raw or "").strip()
    if not clean:
        return []
    step = max(1, size - overlap)
    chunks: list[str] = []
    for start in range(0, len(clean), step):
        part = clean[start : start + size].strip()
        if part:
            chunks.append(part)
        if start + size >= len(clean):
            break
    return chunks


def index_project_file_chunks(db, project_id: int, file_id: int, filename: str, extracted_text: str) -> int:
    """Chunk a project file and index chunks into ProjectChunk + chunks_fts."""
    from core.models import ProjectChunk

    parts = chunk_text(extracted_text, size=800, overlap=100)
    for idx, part in enumerate(parts):
        ch = ProjectChunk(project_id=project_id, file_id=file_id, ordinal=idx, text=part)
        db.add(ch)
        db.flush()
        db.execute(
            text(
                "INSERT INTO chunks_fts(project_id, chunk_id, file_id, filename, content) "
                "VALUES (:pid, :cid, :fid, :fname, :content)"
            ),
            {"pid": project_id, "cid": ch.id, "fid": file_id, "fname": filename, "content": part},
        )
    db.commit()
    return len(parts)


def delete_project_file_chunks(db, file_id: int) -> None:
    db.execute(text("DELETE FROM chunks_fts WHERE file_id = :fid"), {"fid": file_id})


def retrieve_project_chunks(db, project_id: int, query: str, limit: int = 5) -> list[dict]:
    """Retrieve top chunks for a project using hybrid FTS5 BM25 + TF-IDF cosine similarity."""
    import re
    from core.models import ProjectChunk, ProjectFile

    tokens = re.findall(r"[A-Za-z0-9\u0900-\u097F]+", query or "")
    fts_rows = []
    if tokens:
        fts_query = " OR ".join(f'"{t}"' for t in tokens[:12])
        fts_rows = db.execute(
            text(
                "SELECT chunk_id, file_id, filename, content FROM chunks_fts "
                "WHERE project_id = :pid AND chunks_fts MATCH :q "
                "ORDER BY bm25(chunks_fts) LIMIT :lim"
            ),
            {"pid": project_id, "q": fts_query, "lim": limit},
        ).fetchall()

    results = []
    seen_cids: set[int] = set()
    for r in fts_rows:
        seen_cids.add(r[0])
        results.append({"chunk_id": r[0], "file_id": r[1], "filename": r[2], "text": r[3]})

    # Hybrid TF-IDF cosine similarity fallback/augmentation for semantic & partial matches
    if len(results) < limit and (query or "").strip():
        all_chunks = db.query(ProjectChunk).filter(ProjectChunk.project_id == project_id).all()
        candidates = [c for c in all_chunks if c.id not in seen_cids]
        if candidates:
            try:
                from sklearn.feature_extraction.text import TfidfVectorizer
                from sklearn.metrics.pairwise import cosine_similarity

                vec = TfidfVectorizer(ngram_range=(1, 2), lowercase=True)
                matrix = vec.fit_transform([c.text for c in candidates] + [query])
                sims = cosine_similarity(matrix[-1], matrix[:-1])[0]
                file_map = {
                    f.id: f.filename
                    for f in db.query(ProjectFile).filter(ProjectFile.project_id == project_id).all()
                }
                ranked = sorted(zip(sims, candidates), key=lambda x: -x[0])
                for sim, ch in ranked:
                    if sim <= 0.05:
                        break
                    results.append({
                        "chunk_id": ch.id,
                        "file_id": ch.file_id,
                        "filename": file_map.get(ch.file_id, "notes.txt"),
                        "text": ch.text,
                    })
                    if len(results) >= limit:
                        break
            except Exception:
                pass

    return [
        {
            "id": f"S{i + 1}",
            "chunk_id": r["chunk_id"],
            "file_id": r["file_id"],
            "filename": r["filename"],
            "text": r["text"],
            "snippet": r["text"][:220],
        }
        for i, r in enumerate(results[:limit])
    ]


def get_db():
    """FastAPI dependency yielding a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
