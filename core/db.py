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

        us_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(user_settings)"))}
        if "tts_voice" not in us_cols:
            conn.execute(text("ALTER TABLE user_settings ADD COLUMN tts_voice VARCHAR(20) DEFAULT 'com'"))
        if "tts_speed" not in us_cols:
            conn.execute(text("ALTER TABLE user_settings ADD COLUMN tts_speed FLOAT DEFAULT 1.25"))
        if "tokens_used" not in us_cols:
            conn.execute(text("ALTER TABLE user_settings ADD COLUMN tokens_used INTEGER DEFAULT 0"))
        if "token_limit" not in us_cols:
            conn.execute(text("ALTER TABLE user_settings ADD COLUMN token_limit INTEGER DEFAULT 100000"))

        msg_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(messages)"))}
        if "image_url" not in msg_cols:
            conn.execute(text("ALTER TABLE messages ADD COLUMN image_url TEXT DEFAULT ''"))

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


def get_db():
    """FastAPI dependency yielding a database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
