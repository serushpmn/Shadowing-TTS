from threading import Lock
from typing import Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import Field
from sqlalchemy import select, text

from .bulk import BulkSettings
from .db import Asset, Defaults, Preferences, Project, Session, now
from .editor import Strict, active, load
from .exports import export
from .operations import file_operation
from .recordings import asset_path, recover
from .storage import cleanup, usage, valid
from .tts import Format, SpeechError

router = APIRouter(prefix="/api/v1")
encoding = Lock()


class Practice(Strict):
    rate: float = Field(default=1, ge=0.5, le=1.5)
    plays: int = Field(default=1, ge=1, le=10)
    gap: int = Field(default=1000, ge=0, le=10000, multiple_of=500)
    mode: Literal["end", "single", "loop", "range"] = "end"
    start: int = Field(default=0, ge=0, lt=500)
    end: int = Field(default=499, ge=0, lt=500)


class VoiceSettings(Strict):
    providerId: str = Field(default="", max_length=64)
    voiceId: str = Field(default="", max_length=128)
    synthesisRate: float = Field(default=1, gt=0, le=10)
    format: Format = "wav"


class Settings(VoiceSettings):
    language: str = Field(default="de-DE", min_length=2, max_length=32)
    startup: Literal["editor", "library"] = "editor"
    practice: Practice = Practice()
    silenceMs: int = Field(default=500, ge=0, le=10000)


class Update(Strict):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    voice: VoiceSettings | None = None
    practice: Practice | None = None
    silenceMs: int | None = Field(default=None, ge=0, le=10000)
    bulk: BulkSettings | None = None


class Output(Strict):
    version: int
    format: Format
    gapMs: int = Field(ge=0, le=10000)
    sentenceId: str | None = None
    bulk: BulkSettings | None = None


@router.get("/settings")
def defaults() -> Settings:
    with Session() as s:
        row = s.get(Defaults, "local")
        return Settings(**row.values) if row else Settings()


@router.put("/settings")
def configure(data: Settings) -> Settings:
    with Session.begin() as s:
        s.execute(text("BEGIN IMMEDIATE"))
        row = s.get(Defaults, "local")
        if row:
            row.values = data.model_dump()
        else:
            s.add(Defaults(id="local", values=data.model_dump()))
    return data


@router.get("/storage")
def storage():
    return usage()


@router.get("/recordings")
def recordings():
    with Session() as s:
        rows = s.execute(
            select(Asset, Project.title)
            .join(Project)
            .where(
                Asset.kind.in_(["recording", "export"]), Project.deleted_at.is_(None)
            )
            .order_by(Asset.created_at.desc())
        )
        return {
            "items": [
                {
                    "id": a.id,
                    "title": title,
                    "kind": a.kind,
                    "format": a.format,
                    "createdAt": a.created_at,
                    "duration": a.frames / a.sample_rate,
                    "available": a.status == "ready" and valid(a),
                }
                for a, title in rows
            ]
        }


@router.post("/storage/cleanup")
def clean():
    return cleanup()


@router.patch("/projects/{pid}")
def update(pid: UUID, data: Update):
    with Session.begin() as s:
        s.execute(text("BEGIN IMMEDIATE"))
        p, _, _ = load(s, pid)
        pref = s.scalar(select(Preferences).filter_by(project_id=p.id))
        opts = pref.options or {}
        if data.title is not None:
            if not data.title.strip():
                raise SpeechError("TEXT", 422)
            if data.title != p.title:
                p.title = data.title
                p.updated_at = now()
        if data.voice:
            pref.voice_id = data.voice.voiceId
            pref.provider_id = data.voice.providerId
            pref.synthesis_rate = data.voice.synthesisRate
        if data.practice:
            pref.playback_rate = data.practice.rate
            pref.plays = data.practice.plays
            pref.gap_ms = data.practice.gap
        merged = {**opts, **data.model_dump(exclude_none=True, exclude={"title"})}
        if merged != opts:
            pref.options = merged
            p.updated_at = now()
    return {"saved": True}


@router.delete("/projects/{pid}")
def remove(pid: UUID):
    recover()
    with Session.begin() as s:
        s.execute(text("BEGIN IMMEDIATE"))
        p, _, _ = load(s, pid)
        if active(s, p.id):
            raise SpeechError("BUSY", 409)
        p.deleted_at = now()
    return {"pending": 0}


@router.get("/trash")
def trash():
    with Session() as s:
        return {
            "items": [
                {"id": p.id, "title": p.title, "deletedAt": p.deleted_at}
                for p in s.scalars(
                    select(Project).where(Project.deleted_at.is_not(None))
                )
            ]
        }


@router.post("/projects/{pid}/restore")
def restore(pid: UUID):
    with Session.begin() as s:
        s.execute(text("BEGIN IMMEDIATE"))
        p = s.get(Project, str(pid))
        if not p or not p.deleted_at:
            raise SpeechError("MISSING", 404)
        p.deleted_at = None
        p.updated_at = now()
    return {"restored": True}


@router.delete("/trash/{pid}")
def purge(pid: UUID):
    with file_operation(), Session.begin() as s:
        s.execute(text("BEGIN IMMEDIATE"))
        p = s.get(Project, str(pid))
        if not p or not p.deleted_at:
            raise SpeechError("MISSING", 404)
        paths = [
            asset_path(p.id, a.id, a.format)
            for a in s.scalars(select(Asset).filter_by(project_id=p.id))
        ]
        # Keep the tombstone on failure, so an explicit purge can be retried.
        try:
            for path in paths:
                path.unlink(missing_ok=True)
        except OSError as exc:
            raise SpeechError("STORAGE", 507) from exc
        s.delete(p)
    return {"purged": True}


@router.post("/projects/{pid}/exports")
def render(pid: UUID, data: Output):
    if not encoding.acquire(blocking=False):
        raise SpeechError("BUSY", 429)
    try:
        try:
            sid = UUID(data.sentenceId) if data.sentenceId is not None else None
        except ValueError as exc:
            raise SpeechError("EDIT", 422) from exc
        with file_operation():
            try:
                return {
                    "assetId": export(
                        pid, data.version, data.format, data.gapMs, sid, data.bulk
                    )
                }
            except OSError as exc:
                raise SpeechError("STORAGE", 507) from exc
    finally:
        encoding.release()
