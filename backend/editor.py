import re
from typing import Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text

from .config import settings
from .db import Job, Preferences, Project, Revision, Sentence, Session, now
from .segment import segment, valid_cut
from .storage import audio_info
from .tts import SpeechError


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class ImportText(Strict):
    text: str = Field(max_length=settings.max_chars, min_length=1)
    splitMode: Literal["sentences", "lines"] = "sentences"


class Edit(Strict):
    version: int = Field(gt=0)
    action: Literal["edit", "add", "delete", "split", "merge", "move"]
    text: str | None = None
    position: int | None = None


class Clip(BaseModel):
    state: str
    error: str | None = None
    assetId: str | None = None
    durationMs: int | None = None
    voiceId: str
    providerId: str
    format: str
    synthesisRate: float


class Line(BaseModel):
    id: str
    position: int
    text: str
    originalText: str | None
    createdAt: str
    updatedAt: str
    audio: Clip | None


class Document(BaseModel):
    title: str
    options: dict
    id: str
    version: int
    originalText: str
    sentences: list[Line]
    activeJob: str | None
    lastSettings: Clip | None


def check(value):
    if not value.strip() or "\x00" in value:
        raise SpeechError("TEXT", 422)


def load(s, pid, version=None):
    if version is not None:
        s.execute(text("BEGIN IMMEDIATE"))
    p = s.get(Project, str(pid))
    if not p or p.deleted_at:
        raise SpeechError("MISSING", 404)
    rev = s.scalar(
        select(Revision).filter_by(project_id=p.id).order_by(Revision.number.desc())
    )
    if not rev or rev.splitter_version not in ("de-1", "lines-1"):
        raise SpeechError("MISSING", 404)
    if version is not None and version != p.version:
        raise SpeechError("STALE", 409)
    rows = list(
        s.scalars(
            select(Sentence).filter_by(revision_id=rev.id).order_by(Sentence.ordinal)
        )
    )
    return p, rev, rows


def active(s, pid):
    return s.scalar(
        select(Job.id).where(
            Job.project_id == pid, Job.state.in_(["queued", "running"])
        )
    )


def projects():
    with Session() as s:
        s.execute(text("BEGIN"))
        rows = s.execute(
            select(Project, Preferences.options)
            .join(Revision)
            .join(Preferences, Preferences.project_id == Project.id)
            .where(
                Revision.number == 1,
                Revision.splitter_version.in_(["de-1", "lines-1"]),
                Project.deleted_at.is_(None),
            )
            .order_by(Project.updated_at.desc())
        )
        result = []
        for p, options in rows:
            _, _, lines = load(s, p.id)
            states = [(audio_info(s, p.id, r) or {}).get("state") for r in lines]
            result.append(
                {
                    "id": p.id,
                    "title": p.title,
                    "createdAt": p.created_at,
                    "updatedAt": p.updated_at,
                    "count": len(lines),
                    "ready": states.count("ready"),
                    "missing": states.count("missing"),
                    "failed": states.count("failed"),
                    "active": bool(active(s, p.id)),
                    "inputMode": (options or {}).get("inputMode", "sentences"),
                }
            )
        return result


def read(pid):
    with Session() as s:
        s.execute(text("BEGIN"))
        p, _, rows = load(s, pid)
        opts = s.scalar(select(Preferences).filter_by(project_id=p.id)).options or {}
        last = s.scalar(
            select(Job).filter_by(project_id=p.id).order_by(Job.created_at.desc())
        )
        return Document(
            title=p.title,
            options=opts,
            id=p.id,
            version=p.version,
            originalText=p.original_text,
            activeJob=active(s, p.id),
            lastSettings=Clip(state="saved", **opts["voice"])
            if opts.get("voice")
            else Clip(state=last.state, **last.settings_json)
            if last
            else None,
            sentences=[
                Line(
                    id=r.stable_id,
                    position=r.ordinal,
                    text=r.text,
                    originalText=r.original_text,
                    createdAt=r.created_at,
                    updatedAt=r.updated_at,
                    audio=Clip(**audio_info(s, p.id, r)) if r.audio else None,
                )
                for r in rows
            ],
        )


def new(value, original=None):
    return Sentence(
        stable_id=str(uuid4()), text=value, original_text=original, updated_at=now()
    )


def save(s, p, rows, splitter_version="de-1"):
    if (
        not rows
        or len(rows) > 500
        or sum(len(r.text) for r in rows) > settings.max_chars
    ):
        raise SpeechError("LIMIT", 422)
    rev = Revision(
        project_id=p.id,
        number=p.version,
        language="de-DE",
        splitter_version=splitter_version,
    )
    s.add(rev)
    s.flush()
    for i, r in enumerate(rows):
        check(r.text)
        if r.ordinal != i:
            r.updated_at = now()
        r.ordinal = i
        r.revision_id = rev.id
        s.add(r)
    p.updated_at = now()


def analyze(data: ImportText):
    check(data.text)
    with Session.begin() as s:
        p = Project(title=data.text.strip()[:80], original_text=data.text)
        s.add(p)
        s.flush()
        s.add(Preferences(project_id=p.id, options={"inputMode": data.splitMode}))
        units = (
            [line for line in re.split(r"\r\n|\r|\n", data.text) if line.strip()]
            if data.splitMode == "lines"
            else segment(data.text)
        )
        save(
            s,
            p,
            [new(t, t) for t in units],
            "lines-1" if data.splitMode == "lines" else "de-1",
        )
    return read(p.id)


def change(pid: UUID, sid: UUID, cmd: Edit):
    with Session.begin() as s:
        p, revision, old = load(s, pid, cmd.version)
        if active(s, p.id):
            raise SpeechError("BUSY", 409)
        rows = [
            Sentence(
                stable_id=r.stable_id,
                original_text=r.original_text,
                text=r.text,
                created_at=r.created_at,
                updated_at=r.updated_at,
                audio=r.audio,
                ordinal=r.ordinal,
            )
            for r in old
        ]
        i = next((i for i, r in enumerate(rows) if r.stable_id == str(sid)), None)
        if i is None:
            raise SpeechError("MISSING", 404)
        row = rows[i]
        action = cmd.action
        pos = cmd.position
        if (cmd.text is not None) != (action in ("edit", "add")) or (
            pos is not None
        ) != (action in ("move", "split")):
            raise SpeechError("EDIT", 422)
        if action == "edit":
            row.text = cmd.text
        elif action == "add":
            rows.insert(i + 1, new(cmd.text))
        elif action == "delete":
            rows.pop(i)
        elif action == "split":
            if not valid_cut(row.text, pos):
                raise SpeechError("EDIT", 422)
            rows.insert(i + 1, new(row.text[pos:]))
            row.text = row.text[:pos]
        elif action == "merge":
            if i + 1 >= len(rows):
                raise SpeechError("EDIT", 422)
            row.text += rows.pop(i + 1).text
        elif action == "move":
            if not 0 <= pos < len(rows):
                raise SpeechError("EDIT", 422)
            rows.insert(pos, rows.pop(i))
        if row.text != old[i].text:
            row.audio = None
            row.updated_at = now()
        p.version += 1
        save(s, p, rows, revision.splitter_version)
    return read(pid)
