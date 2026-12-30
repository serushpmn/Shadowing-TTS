import asyncio
import hashlib
import logging
from hashlib import sha256
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from .config import settings
from .db import Asset, Job, Preferences, Sentence, Session, now
from .editor import load
from .recordings import asset_path, fail, failed_audio, persist
from .tts import Format, Speech, SpeechError


class Batch(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    version: int = Field(gt=0)
    providerId: str = Field(min_length=1, max_length=64)
    voiceId: str = Field(min_length=1, max_length=128)
    synthesisRate: float = Field(gt=0)
    format: Format
    sentenceIds: list[UUID] | None = Field(default=None, min_length=1, max_length=500)
    force: bool = False


def queue(pid, req: Batch):
    with Session.begin() as s:
        p, rev, rows = load(s, pid, req.version)
        if s.scalar(select(Job.id).where(Job.state.in_(["queued", "running"]))):
            raise SpeechError("BUSY", 429)
        if req.sentenceIds:
            ids = {str(i) for i in req.sentenceIds}
            rows = [r for r in rows if r.stable_id in ids]
            if len(rows) != len(req.sentenceIds):
                raise SpeechError("EDIT", 422)
        prefs = s.scalar(select(Preferences).filter_by(project_id=p.id))
        prefs.voice_id = req.voiceId
        prefs.provider_id = req.providerId
        prefs.synthesis_rate = req.synthesisRate
        prefs.options = {
            **(prefs.options or {}),
            "voice": req.model_dump(
                include={"voiceId", "providerId", "synthesisRate", "format"}
            ),
        }
        p.updated_at = now()
        job = Job(
            project_id=p.id,
            revision_id=rev.id,
            kind="generation",
            total=len(rows),
            request_key=str(uuid4()),
            request_hash=sha256(req.model_dump_json().encode()).hexdigest(),
            settings_json=req.model_dump(mode="json"),
        )
        s.add(job)
        for r in rows:
            r.audio = {
                **req.model_dump(
                    include={"voiceId", "providerId", "synthesisRate", "format"}
                ),
                "state": "queued",
                "previous": r.audio,
            }
            r.updated_at = now()
        s.flush()
    return job, [r.id for r in rows]


def cached(pid, key):
    with Session() as s:
        for asset in s.scalars(
            select(Asset)
            .filter_by(project_id=pid, fingerprint=key, status="ready")
            .order_by(Asset.created_at.desc())
        ):
            path = asset_path(pid, asset.id, asset.format)
            if (
                path.is_file()
                and path.stat().st_size == asset.bytes
                and checksum(path) == asset.checksum
            ):
                return asset
    return None


def checksum(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def complete(s, job, asset):
    if job.state != "running":
        raise SpeechError("INTERRUPTED")
    r = s.get(Sentence, job.sentence_id)
    r.audio = {
        **{k: v for k, v in r.audio.items() if k != "previous"},
        "state": "ready",
        "assetId": asset.id,
        "durationMs": round(asset.frames / 24),
    }
    r.updated_at = job.heartbeat = now()
    job.completed += 1


def interrupt(jid, code):
    with Session.begin() as s:
        job = s.get(Job, jid)
        fail(job, code)
        for r in s.scalars(select(Sentence).filter_by(revision_id=job.revision_id)):
            if r.audio and r.audio["state"] == "queued" and job.sentence_id:
                r.audio = r.audio.get("previous")
                r.updated_at = now()
            elif r.audio and r.audio["state"] in ("running", "queued"):
                r.audio = failed_audio(r.audio, code)
                r.updated_at = now()


async def execute(jid, ids, req, provider):
    try:
        async with asyncio.timeout(30):
            caps = await provider.get_capabilities()
        for rid in ids:
            with Session.begin() as s:
                job = s.get(Job, jid)
                if job.state not in ("running", "queued"):
                    return
                job.state = "running"
                job.stage = "synthesizing"
                job.started_at = job.started_at or now()
                job.sentence_id = rid
                r = s.get(Sentence, rid)
                r.updated_at = job.heartbeat = now()
                r.audio = {**r.audio, "state": "running"}
                speech = Speech(
                    text=r.text,
                    language="de-DE",
                    **req.model_dump(
                        include={"voiceId", "providerId", "synthesisRate", "format"}
                    ),
                )
            key = sha256(
                ("clip-v1|" + caps.revision + "|" + speech.model_dump_json()).encode()
            ).hexdigest()
            hit = (
                None
                if req.force
                else await asyncio.to_thread(cached, job.project_id, key)
            )
            if hit:
                with Session.begin() as s:
                    complete(s, s.get(Job, jid), hit)
                continue
            async with asyncio.timeout(settings.timeout):
                data = await provider.generate_audio(speech)
            await asyncio.to_thread(persist, job, req.format, data, key, complete)
        with Session.begin() as s:
            job = s.get(Job, jid)
            job.state = "succeeded"
            job.stage = "complete"
            job.finished_at = now()
    except asyncio.CancelledError:
        interrupt(jid, "INTERRUPTED")
        raise
    except SpeechError as exc:
        interrupt(jid, exc.code)
    except TimeoutError:
        interrupt(jid, "TIMEOUT")
    except Exception as exc:  # noqa: BLE001 - record failure without sensitive content
        logging.getLogger("uvicorn.error").error(
            "Clip job failed: %s", type(exc).__name__
        )
        interrupt(jid, "STORAGE" if isinstance(exc, OSError) else "FAILED")
