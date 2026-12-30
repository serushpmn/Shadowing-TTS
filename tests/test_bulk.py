import io
import os
import subprocess
import sys
import wave

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.db import Revision, Session, engine
from backend.exports import convert
from backend.main import app
from backend.speech_api import registry
from backend.tts import Capabilities


@pytest.mark.parametrize("rate", [0.5, 1, 1.5])
def test_bulk_export_sequence_timing_mp3_reuse_and_limits(client, monkeypatch, rate):
    calls = []

    class Provider:
        async def get_capabilities(self):
            return Capabilities(
                formats=["wav"], maxChars=1000, revision="1", synthesisRate=None
            )

        async def generate_audio(self, req):
            calls.append(req.text)
            buf = io.BytesIO()
            with wave.open(buf, "wb") as stream:
                stream.setparams((1, 2, 24000, 0, "NONE", ""))
                stream.writeframes(b"\x11\x01" * 9600)
            return buf.getvalue()

    monkeypatch.setitem(registry.providers, "export-fixture", Provider())
    doc = client.post(
        "projects/analyze", json={"text": "Hallo!\nGrüße!", "splitMode": "lines"}
    ).json()
    path = "projects/" + doc["id"]
    response = client.post(
        path + "/generations",
        json={
            "version": 1,
            "providerId": "export-fixture",
            "voiceId": "one",
            "synthesisRate": 1,
            "format": "wav",
        },
    )
    assert response.status_code == 202
    assert client.get("jobs/" + response.json()["id"]).json()["state"] == "succeeded"
    settings = {
        "repetitions": 2,
        "pauseMode": "manual",
        "manualPauseSeconds": 0.5,
        "linePauseSeconds": 0.25,
        "playbackRate": rate,
    }
    payload = {"version": 1, "format": "wav", "gapMs": 0, "bulk": settings}

    def render(payload):
        response = client.post(path + "/exports", json=payload)
        assert response.status_code == 200, response.text
        aid = response.json()["assetId"]
        audio = client.get("assets/" + aid)
        assert audio.status_code == 200
        return aid, audio.content

    aid, wav = render(payload)
    length = round(9600 / rate)
    with wave.open(io.BytesIO(wav), "rb") as stream:
        assert stream.getnframes() == length * 4 + 42000
        pcm = stream.readframes(stream.getnframes())
    assert pcm[length * 2 : (length + 12000) * 2] == bytes(24000)
    boundary = length * 2 + 12000
    assert pcm[boundary * 2 : (boundary + 18000) * 2] == bytes(36000)
    assert render(payload)[0] == aid
    mp3_id, mp3 = render({**payload, "format": "mp3"})
    decoded = convert(mp3, "mp3", "s16le")
    assert abs(len(decoded) // 2 - (length * 4 + 42000)) < 2304
    assert mp3_id != aid
    assert len(calls) == 2
    assert (
        client.post(path + "/exports", json={**payload, "version": 2}).status_code
        == 409
    )
    assert (
        client.post(
            path + "/exports",
            json={
                **payload,
                "bulk": {**settings, "repetitions": 100, "manualPauseSeconds": 120},
            },
        ).status_code
        == 422
    )
    auto_id, auto_wav = render(
        {**payload, "bulk": {**settings, "pauseMode": "automatic"}}
    )
    assert auto_id != aid
    with wave.open(io.BytesIO(auto_wav), "rb") as stream:
        assert stream.getnframes() == length * 4 + 3 * 60000 + 6000


@pytest.fixture
def client():
    with TestClient(app, base_url="http://127.0.0.1/api/v1/") as client:
        token = client.get("session").json()["csrfToken"]
        client.headers["X-CSRF-Token"] = token
        yield client


def test_line_import_preserves_exact_source_and_units(client):
    text = "\r\n  Dr. Müller kommt. Guten Tag!  \r\n \t\r\nGrüße 👋 a\u0308\rNoch eine Zeile.\n"
    response = client.post(
        "projects/analyze", json={"text": text, "splitMode": "lines"}
    )
    assert response.status_code == 201
    doc = response.json()
    assert doc["originalText"] == text
    assert [s["text"] for s in doc["sentences"]] == [
        "  Dr. Müller kommt. Guten Tag!  ",
        "Grüße 👋 a\u0308",
        "Noch eine Zeile.",
    ]
    assert doc["options"]["inputMode"] == "lines"
    with Session() as session:
        assert (
            session.scalar(
                select(Revision.splitter_version).where(
                    Revision.project_id == doc["id"]
                )
            )
            == "lines-1"
        )
    response = client.patch(
        "projects/" + doc["id"] + "/sentences/" + doc["sentences"][0]["id"],
        json={"version": 1, "action": "edit", "text": "Geändert. Noch ein Satz!"},
    )
    assert response.status_code == 200
    assert len(response.json()["sentences"]) == 3
    with Session() as session:
        assert (
            session.scalar(
                select(Revision.splitter_version).where(
                    Revision.project_id == doc["id"], Revision.number == 2
                )
            )
            == "lines-1"
        )
    assert any(
        p["id"] == doc["id"] and p["inputMode"] == "lines"
        for p in client.get("projects").json()["items"]
    )


@pytest.mark.parametrize("text", ["\r\n \t\r\n", "\x00", "Hallo\n" * 501, "a" * 20001])
def test_invalid_bulk_input_rejected(client, text):
    assert (
        client.post(
            "projects/analyze", json={"text": text, "splitMode": "lines"}
        ).status_code
        == 422
    )


def test_large_bulk_input_at_both_limits(client):
    text = "\n".join(["A" * 39] * 500) + " "
    assert len(text) == 20000
    response = client.post(
        "projects/analyze", json={"text": text, "splitMode": "lines"}
    )
    assert response.status_code == 201
    assert len(response.json()["sentences"]) == 500
    assert response.json()["originalText"] == text


@pytest.mark.parametrize(
    "bulk",
    [
        {"repetitions": 0},
        {"repetitions": 101},
        {"repetitions": 2.5},
        {"repetitions": True},
        {"pauseMode": "unknown"},
        {"manualPauseSeconds": -1},
        {"linePauseSeconds": 121},
        {"playbackRate": "nan"},
        {"playbackRate": 0.1},
    ],
)
def test_bulk_settings_validation(client, bulk):
    doc = client.post(
        "projects/analyze", json={"text": "Hallo", "splitMode": "lines"}
    ).json()
    assert client.patch("projects/" + doc["id"], json={"bulk": bulk}).status_code == 422


def test_generation_reuses_lines_and_settings_survive_restart(client, monkeypatch):
    calls = []

    class Provider:
        async def get_capabilities(self):
            return Capabilities(
                formats=["wav"],
                maxChars=20000,
                revision="bulk-fixture",
                synthesisRate=None,
            )

        async def generate_audio(self, req):
            calls.append(req.text)
            buf = io.BytesIO()
            with wave.open(buf, "wb") as stream:
                stream.setparams((1, 2, 24000, 0, "NONE", ""))
                stream.writeframes(b"\x11\x01" * 2400)
            return buf.getvalue()

    monkeypatch.setitem(registry.providers, "bulk-fixture", Provider())
    doc = client.post(
        "projects/analyze",
        json={
            "text": "Hallo. Noch ein Satz!\n\nHallo. Noch ein Satz!\nGrüße!",
            "splitMode": "lines",
        },
    ).json()
    pid = doc["id"]
    path = "projects/" + pid
    bulk = {
        "repetitions": 30,
        "pauseMode": "manual",
        "manualPauseSeconds": 5.0,
        "linePauseSeconds": 2.0,
        "playbackRate": 0.8,
    }
    assert client.patch(path, json={"bulk": bulk}).status_code == 200
    payload = {
        "version": 1,
        "providerId": "bulk-fixture",
        "voiceId": "one",
        "synthesisRate": 1,
        "format": "wav",
    }
    for _ in range(2):
        response = client.post(path + "/generations", json=payload)
        assert response.status_code == 202
        assert (
            client.get("jobs/" + response.json()["id"]).json()["state"] == "succeeded"
        )
    assert calls == ["Hallo. Noch ein Satz!", "Grüße!"]
    document = client.get(path + "/sentences").json()
    assert (
        document["sentences"][0]["audio"]["assetId"]
        == document["sentences"][1]["audio"]["assetId"]
    )
    assert document["options"]["bulk"] == bulk
    for line in document["sentences"]:
        assert client.get("assets/" + line["audio"]["assetId"]).content.startswith(
            b"RIFF"
        )
    engine.dispose()
    code = "from backend.editor import read; import sys; d=read(sys.argv[1]); assert d.options['bulk']['repetitions']==30; assert d.sentences[0].audio.state=='ready'"
    subprocess.run(
        [sys.executable, "-c", code, pid],
        env=os.environ.copy(),
        check=True,
        capture_output=True,
        timeout=30,
    )
