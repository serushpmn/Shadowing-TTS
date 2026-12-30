import logging
import secrets
from pathlib import Path
from uuid import uuid4

from alembic.config import Config
from alembic.script import ScriptDirectory
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .db import engine
from .editor_api import router as editor_router
from .http_limits import BodyLimit
from .speech_api import router
from .tts import SpeechError, messages

log = logging.getLogger("uvicorn.error")
app = FastAPI(title="EchoSpeak", version="1.0")
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
prefix = "/api/v1"
head = ScriptDirectory.from_config(Config("alembic.ini")).get_current_head()
token = secrets.token_urlsafe(32)


def failure(status, code, message):
    return JSONResponse(
        {
            "error": {
                "code": code,
                "message": message,
                "retryable": status >= 500,
                "requestId": str(uuid4()),
            }
        },
        status_code=status,
    )


@app.middleware("http")
async def guard(request: Request, call_next):
    origin = request.headers.get("origin")
    if origin and origin != f"http://{request.headers.get('host')}":
        return failure(403, "ORIGIN", "Open EchoSpeak locally.")
    if request.method not in ("GET", "HEAD"):
        if (
            request.cookies.get("echo") != token
            or request.headers.get("x-csrf-token") != token
        ):
            return failure(403, "SESSION", "Refresh the page.")
        if request.headers.get("content-type", "").split(";")[0] != "application/json":
            return failure(415, "TYPE", "Expected JSON.")
        size = request.headers.get("content-length", "")
        if not size.isdigit() or len(size) > 7 or int(size) > 1048576:
            return failure(413, "SIZE", "Body length missing or too large.")
    try:
        response = await call_next(request)
    except Exception as exc:  # noqa: BLE001 - final HTTP boundary must redact private text
        response = failure(500, "INTERNAL", "Unexpected server error.")
        log.error("Request failed: %s", type(exc).__name__)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; object-src 'none'"
    )
    log.info("%s %s", request.method, response.status_code)
    return response


@app.exception_handler(RequestValidationError)
async def validation(request, exc):
    return failure(422, "VALIDATION", "Check the submitted fields.")


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return failure(exc.status_code, "HTTP_ERROR", str(exc.detail))


@app.get(prefix + "/session")
def session():
    response = JSONResponse({"csrfToken": token})
    response.set_cookie("echo", token, httponly=True, samesite="strict")
    return response


class Health(BaseModel):
    state: str
    storageReady: bool


@app.get(prefix + "/health", response_model=Health)
def health():
    try:
        with engine.connect() as conn:
            if conn.scalar(text("SELECT version_num FROM alembic_version")) == head:
                conn.execute(text("SELECT id FROM projects LIMIT 1"))
                return Health(state="ready", storageReady=True)
    except SQLAlchemyError as exc:
        log.warning("Storage check failed: %s", type(exc).__name__)
    return failure(503, "STORAGE", "Check database permissions and migrations.")


@app.exception_handler(SpeechError)
async def speech_failure(request, exc):
    return failure(exc.status, exc.code, messages[exc.code])


@app.exception_handler(SQLAlchemyError)
@app.exception_handler(ValidationError)
async def storage_failure(request, exc):
    log.warning("Stored data unavailable: %s", type(exc).__name__)
    return failure(
        503,
        "STORAGE",
        "Stored data could not be read. Preserve your data and follow the backup/restore guide.",
    )


from .library import router as library_router

app.include_router(library_router)
app.include_router(router)
app.include_router(editor_router)
if Path("dist/index.html").exists():
    app.mount("/", StaticFiles(directory="dist", html=True))

# Added last so actual bytes are bounded before the request guard and parser.
app.add_middleware(BodyLimit)
