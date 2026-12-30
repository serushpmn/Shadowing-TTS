"""Private loopback-only inference process; imports Piper only in its own venv."""

import io
import json
import logging
import sys
import threading
import wave
from contextlib import asynccontextmanager
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.middleware.trustedhost import TrustedHostMiddleware

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
from backend.http_limits import BodyLimit

FOLDER = PROJECT / "data/piper"
MODEL = FOLDER / "de_DE-thorsten_cc0-medium.onnx"
REVISION = "f452178c9105bdcbd662c219756dc3a177b4f6d5"
VOICE = sha256(("piper-thorsten-cc0:" + REVISION).encode()).hexdigest()[:24]


class SpeechInput(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    text: str = Field(min_length=1, max_length=20000)
    language: Literal["de-DE"]
    voiceId: str
    rate: float = Field(ge=0.5, le=2)

    @field_validator("text")
    @classmethod
    def readable(cls, value):
        if not value.strip() or "\0" in value:
            raise ValueError("Invalid text")
        return value


def create_app(load_voice):
    inference = threading.Lock()

    @asynccontextmanager
    async def lifespan(app):
        app.state.voice, app.state.revision = load_voice()
        yield

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.add_middleware(BodyLimit, limit=1_048_576)

    @app.middleware("http")
    async def private(request: Request, call_next):
        if request.headers.get("origin"):
            return Response(status_code=403)
        if request.method != "GET" and (request.method, request.url.path) != (
            "POST",
            "/speech",
        ):
            return Response(status_code=405)
        if (
            request.method == "POST"
            and request.headers.get("content-type", "").split(";")[0]
            != "application/json"
        ):
            return Response(status_code=415)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        # Default validation responses can echo private submitted text.
        return JSONResponse({"error": "Invalid speech request"}, status_code=422)

    @app.get("/health/ready")
    def ready():
        return {"status": "ok"}

    @app.get("/inventory")
    def inventory():
        return {
            "languages": [{"tag": "de-DE", "label": "German"}],
            "voices": [
                {"id": VOICE, "label": "Thorsten · German (CC0)", "language": "de-DE"}
            ],
            "capabilities": {
                "formats": ["wav"],
                "streaming": False,
                "maxChars": 20000,
                "revision": app.state.revision,
                "synthesisRate": {"min": 0.5, "max": 2, "step": 0.05},
            },
        }

    @app.post("/speech")
    def speak(data: SpeechInput):
        if data.voiceId != VOICE:
            raise HTTPException(409, "Voice unavailable")
        if not inference.acquire(blocking=False):
            raise HTTPException(503, "Speech service busy")
        try:
            from piper_tts import SynthesisConfig

            buf = io.BytesIO()
            with wave.open(buf, "wb") as wav:
                wav.setparams((1, 2, app.state.voice.config.sample_rate, 0, "NONE", ""))
                for chunk in app.state.voice.synthesize(
                    data.text,
                    syn_config=SynthesisConfig(length_scale=1 / data.rate),
                ):
                    wav.writeframesraw(chunk.audio_int16_bytes)
                    if buf.tell() > 86_400_000:
                        raise HTTPException(422, "Audio duration limit exceeded")
            return Response(
                buf.getvalue(),
                media_type="audio/wav",
                headers={"X-EchoSpeak-Voice": VOICE},
            )
        except HTTPException:
            raise
        except Exception as exc:  # noqa: BLE001 - redact private inference inputs
            logging.getLogger("uvicorn.error").error(
                "Piper inference failed: %s", type(exc).__name__
            )
            return JSONResponse({"error": "Speech generation failed"}, status_code=502)
        finally:
            inference.release()

    return app


def load_voice():
    from piper_tts import PiperVoice

    # Pin identity before advertising the voice; a different model must never
    # silently appear under an existing voice/cache revision.
    for path, digest in [
        (MODEL, "3fb6d89734bba7b995e398955722a1aae8ccd237bf64ed67f5256f79300fb62f"),
        (
            MODEL.with_suffix(".onnx.json"),
            "d5909431612ff35daa899ed89c26fffa0de037a64559a9e4aecd80c7fddb9c41",
        ),
    ]:
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise RuntimeError("Piper model integrity check failed; run setup_piper.py")
    config = json.loads(MODEL.with_suffix(".onnx.json").read_text(encoding="utf-8"))
    if config["espeak"]["voice"] != "de" or config["num_speakers"] != 1:
        raise RuntimeError("Unexpected Piper voice configuration")
    logging.getLogger("piper_tts.voice").disabled = True
    return PiperVoice.load(
        str(MODEL)
    ), f"piper-{version('piper-tts')}-ort{version('onnxruntime')}-{REVISION}-adapter1"


api = create_app(load_voice)
