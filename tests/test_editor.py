import io
import wave

from fastapi.testclient import TestClient

from backend.main import app
from backend.speech_api import registry
from backend.tts import Capabilities, SpeechError

client = TestClient(app, base_url="http://127.0.0.1")
url = "/api/v1/projects/"


def write(path, payload, method="POST", code=200):
    token = client.get("/api/v1/session").json()["csrfToken"]
    res = client.request(
        method, url + path, json=payload, headers={"X-CSRF-Token": token}
    )
    assert res.status_code == code, res.text
    return res.json()


def patch(doc, i, action, code=200, **opts):
    return write(
        doc["id"] + "/sentences/" + doc["sentences"][i]["id"],
        dict(version=doc["version"], action=action, **opts),
        "PATCH",
        code,
    )


def test_edit():
    write("analyze", {"text": " "}, code=422)
    text = "Dr. Weiß geht.  Morgen?"
    doc = write("analyze", {"text": text}, code=201)
    uid = doc["sentences"][0]["id"]
    split = patch(doc, 0, "split", position=4)
    patch(doc, 0, "delete", 409)
    merged = patch(split, 0, "merge")
    assert merged["sentences"][0]["text"] == "Dr. Weiß geht.  "
    moved = patch(merged, 0, "move", position=1)
    assert moved["sentences"][1]["id"] == uid
    added = patch(moved, 0, "add", text="Neu!")
    changed = patch(added, 2, "edit", text="Grüße!")
    deleted = patch(changed, 1, "delete")
    assert deleted == client.get(url + doc["id"] + "/sentences").json()
    assert deleted["originalText"] == text
    assert [r["text"] for r in deleted["sentences"]] == ["Morgen?", "Grüße!"]
    assert deleted["sentences"][1]["originalText"] == "Dr. Weiß geht.  "
    patch(deleted, 0, "move", 422, position=10)
    combined = patch(deleted, 0, "edit", text="a\u0308b")
    patch(combined, 0, "split", 422, position=1)


def test_clips(monkeypatch):
    calls = []

    class Provider:
        async def get_capabilities(self):
            return Capabilities(
                formats=["wav"], maxChars=1000, revision="1", synthesisRate=None
            )

        async def generate_audio(self, req):
            calls.append(req.text)
            if len(calls) == 2:
                raise SpeechError("TIMEOUT")
            buf = io.BytesIO()
            with wave.open(buf, "wb") as f:
                f.setparams((1, 2, 24000, 0, "NONE", ""))
                f.writeframes(b"\x11\x01" * 2400)
            return buf.getvalue()

    monkeypatch.setitem(registry.providers, "fixture", Provider())
    doc = write("analyze", {"text": "Guten Tag! Wie geht’s?"}, code=201)
    pid = doc["id"]

    def run(**opts):
        body = {
            "version": doc["version"],
            "providerId": "fixture",
            "voiceId": "one",
            "synthesisRate": 1,
            "format": "wav",
            **opts,
        }
        job = write(pid + "/generations", body, code=202)
        return client.get("/api/v1/jobs/" + job["id"]).json()

    def rows():
        return client.get(url + pid + "/sentences").json()["sentences"]

    assert run()["state"] == "failed"
    first, second = rows()
    assert first["audio"]["state"] == "ready" and second["audio"]["state"] == "failed"
    assert run(sentenceIds=[second["id"]])["completed"] == 1
    assert run()["completed"] == 2 and len(calls) == 3
    assert rows()[0]["audio"] == first["audio"]
    doc = patch(doc, 1, "edit", text="Geht es dir gut?")
    assert rows()[1]["audio"] is None
    assert run()["state"] == "succeeded" and len(calls) == 4
    assert (
        run(sentenceIds=[first["id"]], force=True)["state"] == "succeeded"
        and len(calls) == 5
    )
    assert run(voiceId="two")["completed"] == 2 and len(calls) == 7
