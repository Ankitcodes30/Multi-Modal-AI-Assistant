"""SQLAlchemy ORM models for Percepta with strict per-user ownership."""

from datetime import date, datetime, timezone
from sqlalchemy import Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship
from core.db import Base


def _utcnow():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    name = Column(String(120), nullable=False)
    password_hash = Column(String(255), nullable=True)
    google_sub = Column(String(255), unique=True, nullable=True, index=True)
    picture = Column(String(512), default="")
    created_at = Column(DateTime, default=_utcnow)

    sessions = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")
    chats = relationship("Chat", back_populates="user", cascade="all, delete-orphan")
    projects = relationship("Project", back_populates="user", cascade="all, delete-orphan")
    uploaded_files = relationship("UploadedFile", back_populates="user", cascade="all, delete-orphan")
    settings = relationship("UserSettings", back_populates="user", uselist=False, cascade="all, delete-orphan")
    doubts = relationship("Doubt", cascade="all, delete-orphan")
    study_packs = relationship("StudyPack", cascade="all, delete-orphan")
    flashcards = relationship("Flashcard", cascade="all, delete-orphan")
    usage_events = relationship("UsageEvent", cascade="all, delete-orphan")
    memories = relationship("Memory", cascade="all, delete-orphan")


class UserSession(Base):
    __tablename__ = "sessions"

    id = Column(String(64), primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    revoked = Column(Boolean, default=False, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=_utcnow)

    user = relationship("User", back_populates="sessions")


class UserSettings(Base):
    __tablename__ = "user_settings"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    theme = Column(String(20), default="dark")
    ui_lang = Column(String(10), default="en")
    reply_lang = Column(String(10), default="auto")
    default_provider = Column(String(30), default="gemini")
    default_model = Column(String(80), default="gemini-3.5-flash-lite")
    default_focus = Column(String(40), default="Auto")
    tts_enabled = Column(Boolean, default=True)
    tts_lang = Column(String(10), default="en")
    tts_voice = Column(String(20), default="com")
    tts_speed = Column(Float, default=1.25)
    tts_autoplay = Column(Boolean, default=False)
    temperature = Column(Float, default=0.7)
    exam_marks = Column(Integer, default=0)
    timezone = Column(String(64), default="Asia/Kolkata")
    plan = Column(String(20), default="free")
    plan_expires_at = Column(DateTime, nullable=True)
    tokens_reset_at = Column(DateTime, nullable=True)
    tokens_used = Column(Integer, default=0)
    token_limit = Column(Integer, default=100000)

    user = relationship("User", back_populates="settings")


class Project(Base):
    __tablename__ = "projects"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(120), nullable=False)
    instructions = Column(Text, default="")
    grounded = Column(Boolean, default=False)
    created_at = Column(DateTime, default=_utcnow)

    user = relationship("User", back_populates="projects")
    files = relationship("ProjectFile", back_populates="project", cascade="all, delete-orphan")
    chunks = relationship("ProjectChunk", back_populates="project", cascade="all, delete-orphan")
    chats = relationship("Chat", back_populates="project")
    members = relationship("ProjectMember", back_populates="project", cascade="all, delete-orphan")


class ProjectMember(Base):
    __tablename__ = "project_members"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), default="read", nullable=False)  # 'read' | 'write'
    created_at = Column(DateTime, default=_utcnow)

    project = relationship("Project", back_populates="members")
    user = relationship("User")


class ProjectFile(Base):
    __tablename__ = "project_files"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    extracted_text = Column(Text, nullable=False)
    created_at = Column(DateTime, default=_utcnow)

    project = relationship("Project", back_populates="files")
    chunks = relationship("ProjectChunk", back_populates="file", cascade="all, delete-orphan")


class ProjectChunk(Base):
    __tablename__ = "project_chunks"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True)
    file_id = Column(Integer, ForeignKey("project_files.id", ondelete="CASCADE"), nullable=False, index=True)
    ordinal = Column(Integer, nullable=False)
    text = Column(Text, nullable=False)

    project = relationship("Project", back_populates="chunks")
    file = relationship("ProjectFile", back_populates="chunks")


class Chat(Base):
    __tablename__ = "chats"

    id = Column(String(64), primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(200), default="New chat")
    pinned = Column(Boolean, default=False)
    focus = Column(String(40), default="Auto")
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    user = relationship("User", back_populates="chats")
    project = relationship("Project", back_populates="chats")
    messages = relationship("Message", back_populates="chat", cascade="all, delete-orphan", order_by="Message.id")


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    chat_id = Column(String(64), ForeignKey("chats.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False)
    content = Column(Text, nullable=False)
    has_image = Column(Boolean, default=False)
    image_url = Column(Text, default="")
    attachments_json = Column(Text, default="[]")
    created_at = Column(DateTime, default=_utcnow)

    chat = relationship("Chat", back_populates="messages")


class UploadedFile(Base):
    __tablename__ = "uploaded_files"

    id = Column(String(64), primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    filename = Column(String(255), nullable=False)
    content_type = Column(String(120), default="application/octet-stream")
    storage_relpath = Column(String(512), nullable=False)
    size_bytes = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=_utcnow)

    user = relationship("User", back_populates="uploaded_files")


class Share(Base):
    __tablename__ = "shares"

    id = Column(String(24), primary_key=True, index=True)
    chat_id = Column(String(64), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    title = Column(String(200), default="Shared chat")
    messages_json = Column(Text, nullable=False)
    revoked = Column(Boolean, default=False)
    created_at = Column(DateTime, default=_utcnow)


class Doubt(Base):
    __tablename__ = "doubts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    chat_id = Column(String(64), nullable=True)
    question_text = Column(Text, nullable=False)
    answer_text = Column(Text, nullable=False)
    subject = Column(String(120), default="General", nullable=False)
    topic = Column(String(160), default="Uncategorised", nullable=False)
    status = Column(String(20), default="open", nullable=False)  # 'open' | 'understood' | 'revisit'
    image_file_id = Column(String(64), nullable=True)
    created_at = Column(DateTime, default=_utcnow)
    last_reviewed_at = Column(DateTime, nullable=True)


class StudyPack(Base):
    __tablename__ = "study_packs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(200), nullable=False)
    source_type = Column(String(20), nullable=False)  # 'youtube' | 'file' | 'text'
    source_ref = Column(String(512), default="", nullable=False)
    payload_json = Column(Text, nullable=False)
    created_at = Column(DateTime, default=_utcnow)

    quiz_attempts = relationship("QuizAttempt", back_populates="pack", cascade="all, delete-orphan")


class QuizAttempt(Base):
    __tablename__ = "quiz_attempts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    pack_id = Column(Integer, ForeignKey("study_packs.id", ondelete="CASCADE"), nullable=False, index=True)
    score = Column(Integer, nullable=False)
    total = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=_utcnow)

    pack = relationship("StudyPack", back_populates="quiz_attempts")


class Flashcard(Base):
    __tablename__ = "flashcards"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    front = Column(Text, nullable=False)
    back = Column(Text, nullable=False)
    subject = Column(String(120), default="General", nullable=False)
    topic = Column(String(160), default="General", nullable=False)
    source = Column(String(20), default="manual", nullable=False)  # 'pack' | 'doubt' | 'manual'
    source_id = Column(Integer, nullable=True)
    ease = Column(Float, default=2.5, nullable=False)
    interval_days = Column(Integer, default=0, nullable=False)
    repetitions = Column(Integer, default=0, nullable=False)
    due_on = Column(Date, default=date.today, nullable=False)
    created_at = Column(DateTime, default=_utcnow)

    reviews = relationship("ReviewLog", back_populates="card", cascade="all, delete-orphan")


class ReviewLog(Base):
    __tablename__ = "review_log"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    card_id = Column(Integer, ForeignKey("flashcards.id", ondelete="CASCADE"), nullable=False, index=True)
    grade = Column(Integer, nullable=False)
    reviewed_at = Column(DateTime, default=_utcnow)

    card = relationship("Flashcard", back_populates="reviews")


class UsageEvent(Base):
    __tablename__ = "usage_events"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    type = Column(String(40), nullable=False)  # 'chat'|'doubt_saved'|'pack_created'|'card_reviewed'|'quiz_completed'
    created_at = Column(DateTime, default=_utcnow)


class Memory(Base):
    __tablename__ = "memories"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)
