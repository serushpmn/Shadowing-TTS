from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Header, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .db import Asset, Job, Project, Session
from .kokoro import KokoroProvider
from .piper import PiperProvider
from .recordings import asset_path, describe, recover, run_job, submit
from .storage import valid
from .tts import Language, ProviderInfo, Registry, Speech, SpeechError, Voice

registry = Registry({"local": KokoroProvider(), "piper": PiperProvider()})
router = APIRouter(prefix="/api/v1")


class Status(BaseModel):
    id: str
    projectId: str
    state: str
    stage: str
    completed: int
    total: int
    assetId: str | None
    error: str | None
    code: str | None
    durationMs: int | None


@router.get("/providers")
async def providers() -> dict[str, list[ProviderInfo]]:
    return {"items": [await registry.inspect(k) for k in registry.providers]}


@router.get("/providers/{key}/health")
async def health(key: str) -> ProviderInfo:
    return await registry.inspect(key)


@router.get("/providers/{key}/languages")
async def languages(key: str) -> dict[str, list[Language]]:
    return {"items": await registry.get(key).list_languages()}


@router.get("/providers/{key}/voices")
async def voices(key: str, language: str) -> dict[str, list[Voice]]:
    return {"items": await registry.get(key).list_voices(language)}


@router.post("/generations", status_code=202)
def generate(
    req: Speech,
    tasks: BackgroundTasks,
    response: Response,
    idempotency_key: Annotated[UUID, Header()],
) -> Status:
    registry.get(req.providerId)
    if req.synthesisRate <= 0:
        raise SpeechError("UNSUPPORTED", 422)
    recover()
    job, fresh = submit(req, idempotency_key)
    if fresh:
        tasks.add_task(run_job, job.id, req, registry)
    response.headers["Location"] = "/api/v1/jobs/" + job.id
    return Status(**describe(job))


@router.get("/jobs/{job_id}")
def status(job_id: UUID) -> Status:
    recover()
    with Session() as s:
        job = s.get(Job, str(job_id))
        if not job:
            raise SpeechError("MISSING", 404)
        return Status(**describe(job))


@router.get("/assets/{asset_id}")
def recording(asset_id: UUID, download: bool = False):
    with Session() as s:
        asset = s.get(Asset, str(asset_id))
        project = s.get(Project, asset.project_id) if asset else None
        if (
            not asset
            or asset.status != "ready"
            or not project
            or project.deleted_at
            or not valid(asset)
        ):
            raise SpeechError("MISSING", 404)
        path = asset_path(asset.project_id, asset.id, asset.format)
        if not path.is_file():
            raise SpeechError("MISSING", 404)
        return FileResponse(
            path,
            media_type="audio/mpeg" if asset.format == "mp3" else "audio/wav",
            filename="EchoSpeak-" + path.name if download else None,
        )
