"""Tests for SQLite schema migration on legacy databases."""

from sqlalchemy import create_engine, text

import core.db as db_mod


def test_migration_adds_columns_to_old_db(tmp_path, monkeypatch):
    old_db = tmp_path / "legacy.db"
    eng = create_engine(f"sqlite:///{old_db}", connect_args={"check_same_thread": False})
    with eng.begin() as conn:
        conn.execute(text("CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(255), name VARCHAR(120))"))
        conn.execute(text("CREATE TABLE project_files (id INTEGER PRIMARY KEY, project_id INTEGER, filename VARCHAR(255))"))
        conn.execute(text("CREATE TABLE user_settings (id INTEGER PRIMARY KEY, user_id INTEGER, theme VARCHAR(20))"))
        conn.execute(text("CREATE TABLE chats (id VARCHAR(64) PRIMARY KEY, user_id INTEGER, title VARCHAR(200))"))
        conn.execute(text("CREATE TABLE messages (id INTEGER PRIMARY KEY, chat_id VARCHAR(64), role VARCHAR(20), content TEXT)"))

    monkeypatch.setattr(db_mod, "engine", eng)
    monkeypatch.setattr(db_mod, "DATABASE_URL", f"sqlite:///{old_db}")
    db_mod._ensure_sqlite_migrations()

    with eng.connect() as conn:
        us_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(user_settings)"))}
    assert {"exam_marks", "timezone", "plan", "plan_expires_at", "tokens_reset_at", "tokens_used", "token_limit"} <= us_cols
