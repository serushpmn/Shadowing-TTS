from uuid import UUID

from fastapi import APIRouter, BackgroundTasks

from .clips import Batch, execute, queue
from .editor import Document, Edit, ImportText, analyze, change, projects, read
from .recordings import describe, recover
from .speech_api import Status, registry

router = APIRouter(prefix="/api/v1/projects")


@router.get("")
def list_projects():
    recover()
    return {"items": projects()}


@router.post("/analyze", status_code=201)
def create(data: ImportText) -> Document:
    return analyze(data)


@router.get("/{pid}/sentences")
def sentences(pid: UUID) -> Document:
    recover()
    return read(pid)


@router.patch("/{pid}/sentences/{sid}")
def apply_edit(pid: UUID, sid: UUID, cmd: Edit) -> Document:
    recover()
    return change(pid, sid, cmd)


@router.post("/{pid}/generations", status_code=202)
def generate(pid: UUID, request: Batch, tasks: BackgroundTasks) -> Status:
    recover()
    provider = registry.get(request.providerId)
    job, ids = queue(pid, request)
    tasks.add_task(execute, job.id, ids, request, provider)
    return Status(**describe(job))
