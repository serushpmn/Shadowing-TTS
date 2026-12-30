import io
import json
import wave
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.db import Job, Session
from backend.kokoro import KokoroProvider
from backend.main import app
from backend.recordings import submit
from backend.speech_api import registry
from backend.tts import Speech

client = TestClient(app, base_url="http://127.0.0.1")
base = "/api/v1"


@pytest.fixture
def engine(monkeypatch):
    state = {"mode": "ok", "calls": 0}

    def fake(req):
        if state["mode"] == "offline":
            raise httpx.ConnectError("offline")
        if req.url.path == "/tts/generate":
            state["calls"] += 1
            body = json.loads(req.content)
            assert body["device"] == "cpu" and body["voice"] == "dm_martin"
            assert body["text"] == "Grüße!"
            if state["mode"] == "timeout":
                raise httpx.ReadTimeout("deadline")
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wav:
                wav.setparams((1, 2, 24000, 0, "NONE", ""))
                wav.writeframes(b"\x11\x01" * 2400)
            return httpx.Response(
                200,
                headers={
                    "content-type": "audio/wav",
                    "X-KokoroTTS-Voice": "dm_martin",
                    "X-KokoroTTS-Inference-Device": "cpu",
                },
                content=buf.getvalue() if state["mode"] == "ok" else b"broken",
            )
        payload = {
            "/health/ready": {"status": "ok"},
            "/tts/languages": {"languages": {"d": "German"}},
            "/tts/formats": {"formats": {"wav": {}, "mp3": {}}},
            "/tts/speakers": {"speakers": ["dm_martin", "df_victoria"]},
            "/tts/voices": {
                "voices": [
                    {"id": "dm_martin", "name": "Martin", "language": "d"},
                    {"id": "df_victoria", "name": "Victoria", "language": "d"},
                ]
            },
            "/system/settings": {"served_model_families": ["kikiri-german-martin"]},
        }
        return httpx.Response(200, json=payload[req.url.path])

    monkeypatch.setitem(
        registry.providers, "local", KokoroProvider(httpx.MockTransport(fake))
    )
    return state


def post(text="Grüße!", key=None):
    token = client.get(base + "/session").json()["csrfToken"]
    voice = client.get(base + "/providers/local/voices?language=de-DE").json()["items"][
        0
    ]["id"]
    return client.post(
        base + "/generations",
        headers={"X-CSRF-Token": token, "Idempotency-Key": str(key or uuid4())},
        json={
            "providerId": "local",
            "voiceId": voice,
            "language": "de-DE",
            "text": text,
            "format": "wav",
        },
    )


def test_discovery(engine):
    engine["mode"] = "offline"
    assert client.get(base + "/providers/local/health").json()["state"] == "unavailable"
    engine["mode"] = "ok"
    assert client.get(base + "/providers").json()["items"][0]["capabilities"][
        "formats"
    ] == ["wav", "mp3"]
    assert (
        client.get(base + "/providers/local/languages").json()["items"][0]["tag"]
        == "de-DE"
    )
    items = client.get(base + "/providers/local/voices?language=de-DE").json()["items"]
    assert [v["label"] for v in items] == ["Martin"]


def test_persistence(engine):
    assert post("  ").status_code == 422
    key = uuid4()
    res = post(key=key)
    assert res.status_code == 202
    status = client.get(res.headers["location"]).json()
    assert status["state"] == "succeeded"
    path = base + "/assets/" + status["assetId"]
    assert client.get(path).content.startswith(b"RIFF")
    assert client.get(path, headers={"Range": "bytes=0-7"}).status_code == 206
    assert (
        "attachment"
        in client.get(path + "?download=true").headers["content-disposition"]
    )
    assert post(key=key).json()["id"] == status["id"]
    assert engine["calls"] == 1
    assert client.get(base + "/assets/bad").status_code == 422


def test_busy_and_recover_abandoned_job(engine):
    busy, _ = submit(
        Speech(
            text="Test",
            providerId="local",
            language="de-DE",
            voiceId="unavailable",
            format="wav",
        ),
        uuid4(),
    )
    assert post().status_code == 429
    with Session.begin() as s:
        s.get(Job, busy.id).created_at = "2020-01-01T00:00:00+00:00"
    assert client.get(base + "/jobs/" + busy.id).json()["code"] == "INTERRUPTED"
    assert client.get(post().headers["location"]).json()["state"] == "succeeded"


@pytest.mark.parametrize(
    ("mode", "code"), [("timeout", "TIMEOUT"), ("invalid", "AUDIO")]
)
def test_failure_recovery(engine, mode, code):
    engine["mode"] = mode
    assert client.get(post().headers["location"]).json()["code"] == code
    engine["mode"] = "ok"
    assert client.get(post().headers["location"]).json()["state"] == "succeeded"
