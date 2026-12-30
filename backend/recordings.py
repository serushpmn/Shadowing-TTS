import asyncio
import logging
import shutil
import subprocess
from datetime import datetime
from hashlib import sha256
from uuid import UUID, uuid4

import imageio_ffmpeg
from sqlalchemy import select, text

from .config import settings
from .db import Asset, Job, Preferences, Project, Revision, Sentence, Session, now, root
from .operations import files
from .tts import Registry, Speech, SpeechError, messages


def asset_path(project_id, asset_id, fmt):
    if fmt not in ("wav", "mp3"):
        raise SpeechError("MISSING", 404)
    path = (
        root
        / "projects"
        / str(UUID(project_id))
        / "audio"
        / (str(UUID(asset_id)) + "." + fmt)
    )
    if path.resolve() != path:
        raise SpeechError("MISSING", 404)
    return path


def persist(job, fmt, data, fingerprint=None, publish=None):
    with files:
        return _persist(job, fmt, data, fingerprint, publish)


def _persist(job, fmt, data, fingerprint=None, publish=None):
    aid = str(uuid4())
    path = asset_path(job.project_id, aid, fmt)
    path.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(path.parent).free < len(data) + 1048576:
        raise SpeechError("STORAGE", 507)
    stage = path.with_suffix(".part")
    try:
        # Force the requested demuxer. Limit decoded output to 30 minutes.
        decoded = subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-v",
                "error",
                "-xerror",
                "-protocol_whitelist",
                "pipe",
                "-f",
                fmt,
                "-i",
                "pipe:0",
                "-t",
                "1801",
                "-ac",
                "1",
                "-ar",
                "24000",
                "-f",
                "s16le",
                "pipe:1",
            ],
            input=data,
            capture_output=True,
            timeout=45,
            check=False,
        )
        frames = len(decoded.stdout) // 2
        if decoded.returncode or not 0 < frames <= 43200000 or not any(decoded.stdout):
            raise SpeechError("AUDIO")
        with stage.open("xb") as f:
            f.write(data)
        stage.replace(path)
        with Session.begin() as s:
            asset = Asset(
                id=aid,
                project_id=job.project_id,
                kind="clip" if fingerprint else "recording",
                fingerprint=fingerprint,
                format=fmt,
                bytes=len(data),
                checksum=sha256(data).hexdigest(),
                frames=frames,
            )
            current = s.get(Job, job.id)
            if not current or current.state != "running":
                raise SpeechError("INTERRUPTED")
            if publish:
                publish(s, current, asset)
                s.add(asset)
                return
            s.add(asset)
            current.settings_json = {**current.settings_json, "assetId": aid}
            current.state = "succeeded"
            current.completed = 1
            current.finished_at = now()
    finally:
        stage.unlink(missing_ok=True)


def submit(req: Speech, key: UUID):
    digest = sha256(req.model_dump_json().encode()).hexdigest()
    with Session.begin() as s:
        s.execute(text("BEGIN IMMEDIATE"))
        previous = s.scalar(select(Job).filter_by(request_key=str(key)))
        if previous:
            if previous.request_hash != digest:
                raise SpeechError("BUSY", 409)
            return previous, False
        if s.scalar(select(Job).where(Job.state.in_(["queued", "running"]))):
            raise SpeechError("BUSY", 429)
        project = Project(title=req.text.strip()[:80], original_text=req.text)
        s.add(project)
        s.flush()
        revision = Revision(
            project_id=project.id,
            number=1,
            language=req.language,
            splitter_version="whole",
        )
        s.add(revision)
        s.flush()
        s.add(Sentence(revision_id=revision.id, ordinal=0, text=req.text))
        s.add(
            Preferences(
                project_id=project.id,
                voice_id=req.voiceId,
                provider_id=req.providerId,
                synthesis_rate=req.synthesisRate,
            )
        )
        job = Job(
            project_id=project.id,
            revision_id=revision.id,
            kind="generation",
            settings_json=req.model_dump(exclude={"text"}),
            total=1,
            request_key=str(key),
            request_hash=digest,
        )
        s.add(job)
        s.flush()
        return job, True


def recover():
    with Session.begin() as s:
        # A stale lease covers process crashes while another local launcher may still run.
        for job in s.scalars(select(Job).where(Job.state.in_(["queued", "running"]))):
            if (
                datetime.fromisoformat(now())
                - datetime.fromisoformat(job.heartbeat or job.created_at)
            ).total_seconds() > settings.timeout + 65:
                fail(job, "INTERRUPTED")
                for row in s.scalars(
                    select(Sentence).filter_by(revision_id=job.revision_id)
                ):
                    if (
                        row.audio
                        and row.audio.get("state") == "queued"
                        and job.sentence_id
                    ):
                        row.audio = row.audio.get("previous")
                        row.updated_at = now()
                    elif row.audio and row.audio.get("state") in ("queued", "running"):
                        row.audio = failed_audio(row.audio, "INTERRUPTED")
                        row.updated_at = now()


def failed_audio(info, code):
    previous = info.get("previous")
    if isinstance(previous, dict) and previous.get("state") == "ready":
        return {**previous, "error": messages[code]}
    return {
        **{k: v for k, v in info.items() if k != "previous"},
        "state": "failed",
        "error": messages[code],
    }


def fail(job, code):
    job.state = "failed"
    job.error_code = code
    job.retryable = code not in ("VOICE", "UNSUPPORTED")
    job.finished_at = now()


async def run_job(job_id, req: Speech, registry: Registry):
    try:
        with Session.begin() as s:
            job = s.get(Job, job_id)
            job.state = "running"
            job.started_at = now()
            job.stage = "synthesizing"
        async with asyncio.timeout(settings.timeout):
            data = await registry.get(req.providerId).generate_audio(req)
        with Session.begin() as s:
            s.get(Job, job_id).stage = "saving"
        await asyncio.to_thread(persist, job, req.format, data)
        return
    except asyncio.CancelledError:
        with Session.begin() as s:
            fail(s.get(Job, job_id), "INTERRUPTED")
        raise
    except SpeechError as exc:
        code = exc.code
    except TimeoutError:
        code = "TIMEOUT"
    except Exception as exc:  # noqa: BLE001 - mark job failed without logging private payloads
        logging.getLogger("uvicorn.error").error(
            "Recording failed: %s", type(exc).__name__
        )
        code = "STORAGE" if isinstance(exc, OSError) else "FAILED"
    with Session.begin() as s:
        fail(s.get(Job, job_id), code)


def describe(job):
    return {
        "id": job.id,
        "projectId": job.project_id,
        "state": job.state,
        "stage": job.stage,
        "completed": job.completed,
        "total": job.total,
        "assetId": job.settings_json.get("assetId"),
        "error": messages.get(job.error_code),
        "code": job.error_code,
        "durationMs": round(
            (
                datetime.fromisoformat(job.finished_at)
                - datetime.fromisoformat(job.started_at)
            ).total_seconds()
            * 1000
        )
        if job.finished_at and job.started_at
        else None,
    }
