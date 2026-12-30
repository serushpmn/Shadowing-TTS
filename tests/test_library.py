import io
import subprocess
import sys
import wave
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.db import Session, engine, root
from backend.exports import convert
from backend.main import app
from backend.speech_api import registry
from backend.tts import Capabilities


def audio(n):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as f:
        f.setparams((1, 2, 24000, 0, "NONE", ""))
        f.writeframes(bytes([n, 1]) * 2400)
    return buf.getvalue()


def test_library(monkeypatch):
    class Provider:
        async def get_capabilities(self):
            return Capabilities(
                formats=["wav"], maxChars=1000, revision="1", synthesisRate=None
            )

        async def generate_audio(self, req):
            return audio(1 if req.text.startswith("Hallo") else 2)

    monkeypatch.setitem(registry.providers, "fixture", Provider())
    c = TestClient(app, base_url="http://127.0.0.1/api/v1/")

    def send(path, data, method="POST", code=200):
        token = c.get("session").json()["csrfToken"]
        res = c.request(method, path, json=data, headers={"X-CSRF-Token": token})
        assert res.status_code == code, res.text
        return res.json()

    send("settings", {"practice": {"rate": 0.8}}, "PUT")
    doc = send("projects/analyze", {"text": "Hallo! Wiedersehen."}, code=201)
    path = "projects/" + doc["id"]
    send(path, {"title": "Mein Kurs", "practice": {"plays": 3}}, "PATCH")
    engine.dispose()
    subprocess.run(
        [
            sys.executable,
            "-c",
            """import sys
from backend.library import defaults
from backend.editor import read
assert defaults().practice.rate==0.8
assert read(sys.argv[1]).title=='Mein Kurs'
assert read(sys.argv[1]).options['practice']['plays']==3
""",
            doc["id"],
        ],
        check=True,
    )
    assert c.get("settings").json()["practice"]["rate"] == 0.8

    def read():
        return c.get(path + "/sentences").json()

    assert (
        read()["title"] == "Mein Kurs" and read()["options"]["practice"]["plays"] == 3
    )
    send(
        path + "/generations",
        {
            "version": 1,
            "providerId": "fixture",
            "voiceId": "one",
            "synthesisRate": 1,
            "format": "wav",
        },
        code=202,
    )
    rows = read()["sentences"]

    def export(fmt="wav", version=1, **opts):
        aid = send(
            path + "/exports", {"version": version, "format": fmt, "gapMs": 250, **opts}
        )["assetId"]
        return c.get("assets/" + aid).content

    frames = convert(export(), "wav", "s16le")
    assert len(frames) == 21600 and not any(frames[4800:16800])
    assert len(convert(export("mp3"), "mp3", "s16le")) >= 21600
    assert any(
        item["kind"] == "export" and item["available"]
        for item in c.get("recordings").json()["items"]
    )
    assert len(convert(export(sentenceId=rows[0]["id"]), "wav", "s16le")) == 4800
    send(
        path + "/sentences/" + rows[0]["id"],
        {"action": "move", "position": 1, "version": 1},
        "PATCH",
    )
    assert convert(export(version=2), "wav", "s16le")[0] == 2
    folder = root / "projects" / doc["id"] / "audio"
    orphan = folder / (str(uuid4()) + ".wav")
    orphan.write_bytes(b"old")
    tmp = orphan.with_suffix(".part")
    tmp.write_bytes(b"old")
    send("storage/cleanup", {})
    assert not orphan.exists() and not tmp.exists()
    clip = folder / (rows[0]["audio"]["assetId"] + ".wav")
    clip.unlink()
    assert read()["sentences"][1]["audio"]["state"] == "missing"
    send(path + "/exports", {"version": 2, "format": "wav", "gapMs": 0}, code=409)
    send(path, {}, "DELETE")
    assert c.get(path + "/sentences").status_code == 404
    assert list(folder.iterdir())
    assert c.get("assets/" + rows[1]["audio"]["assetId"]).status_code == 404
    assert any(p["id"] == doc["id"] for p in c.get("trash").json()["items"])
    send(path + "/restore", {})
    assert read()["title"] == "Mein Kurs"
    send(path, {}, "DELETE")
    send("trash/" + doc["id"], {}, "DELETE")
    assert not list(folder.iterdir())
    with Session() as s:
        assert not s.connection().exec_driver_sql("pragma foreign_key_check").all()
