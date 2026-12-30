from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Column,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings

root = settings.data.resolve()
(root / "db").mkdir(exist_ok=True, parents=True)
engine = create_engine(
    "sqlite:///" + (root / "db" / "echo.sqlite3").as_posix(),
    connect_args={"timeout": 5},
)


@event.listens_for(engine, "connect")
def configure(conn, _):
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA journal_mode=WAL")


Session = sessionmaker(engine, expire_on_commit=False)


def now():
    return datetime.now(UTC).isoformat()


class Base(DeclarativeBase):
    __abstract__ = True
    id = Column(String, primary_key=True, default=lambda: str(uuid4()))
    created_at = Column(String, nullable=False, default=now)


def link(table, optional=False):
    return Column(
        String,
        ForeignKey(table + ".id", ondelete="CASCADE"),
        nullable=optional,
        index=True,
    )


def required(kind, default=None):
    return Column(kind, nullable=False, default=default)


class Defaults(Base):
    __tablename__ = "app_settings"
    values = required(JSON)


class Project(Base):
    __tablename__ = "projects"
    title = required(String)
    original_text = required(String)
    version = required(Integer, 1)
    updated_at = required(String, now)
    deleted_at = Column(String)


class Revision(Base):
    __tablename__ = "revisions"
    project_id = link("projects")
    number = required(Integer)
    language = required(String)
    splitter_version = required(String)
    __table_args__ = (UniqueConstraint("project_id", "number"),)


class Sentence(Base):
    __tablename__ = "sentences"
    revision_id = link("revisions")
    ordinal = required(Integer)
    text = required(String)
    stable_id = Column(String)
    original_text = Column(String)
    updated_at = Column(String)
    audio = Column(JSON)
    __table_args__ = (UniqueConstraint("revision_id", "ordinal"),)


class Preferences(Base):
    __tablename__ = "preferences"
    project_id = link("projects")
    options = Column(JSON)
    provider_id = Column(String)
    voice_id = Column(String)
    synthesis_rate = required(Float, 1)
    playback_rate = required(Float, 1)
    gap_ms = required(Integer, 500)
    plays = required(Integer, 1)
    loop = required(Boolean, False)
    resume_take_id = Column(String, ForeignKey("takes.id", ondelete="SET NULL"))
    resume_frame = required(Integer, 0)
    __table_args__ = (
        UniqueConstraint("project_id"),
        CheckConstraint(
            "gap_ms BETWEEN 0 AND 10000 AND plays BETWEEN 1 AND 10 AND playback_rate BETWEEN 0.5 AND 2 AND synthesis_rate>0"
        ),
    )


class Job(Base):
    __tablename__ = "jobs"
    project_id = link("projects")
    revision_id = link("revisions")
    sentence_id = link("sentences", True)
    source_take_id = Column(
        String, ForeignKey("takes.id", ondelete="SET NULL", use_alter=True)
    )
    kind = required(String)
    settings_json = required(JSON)
    state = required(String, "queued")
    stage = required(String, "validating")
    completed = required(Integer, 0)
    total = required(Integer)
    request_key = required(String)
    request_hash = required(String)
    error_code = Column(String)
    retryable = required(Boolean, False)
    started_at = Column(String)
    heartbeat = Column(String)
    finished_at = Column(String)
    __table_args__ = (
        UniqueConstraint("project_id", "request_key"),
        CheckConstraint("completed BETWEEN 0 AND total"),
        CheckConstraint(
            "state IN ('queued','running','cancelling','cancelled','failed','succeeded')"
        ),
        CheckConstraint("kind IN ('generation','export')"),
    )


class Asset(Base):
    __tablename__ = "assets"
    project_id = link("projects")
    kind = required(String)
    format = required(String)
    fingerprint = Column(String, index=True)
    bytes = required(Integer)
    checksum = required(String)
    frames = required(Integer)
    sample_rate = required(Integer, 24000)
    status = required(String, "ready")
    __table_args__ = (CheckConstraint("bytes>0 AND frames>0"),)


class Take(Base):
    __tablename__ = "takes"
    job_id = link("jobs")
    revision_id = link("revisions")
    master_id = link("assets")
    gap_ms = required(Integer)
    __table_args__ = (UniqueConstraint("job_id"),)


class Item(Base):
    __tablename__ = "take_items"
    take_id = link("takes")
    sentence_id = link("sentences")
    clip_id = link("assets")
    ordinal = required(Integer)
    start_frame = required(Integer)
    end_frame = required(Integer)
    __table_args__ = (
        UniqueConstraint("take_id", "ordinal"),
        UniqueConstraint("take_id", "sentence_id"),
        CheckConstraint("start_frame>=0 AND end_frame>start_frame"),
    )


class Export(Base):
    __tablename__ = "exports"
    job_id = link("jobs")
    take_id = link("takes")
    asset_id = link("assets")
    gap_ms = required(Integer)
    __table_args__ = (UniqueConstraint("job_id"),)
