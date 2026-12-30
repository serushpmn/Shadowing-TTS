import asyncio
import io
import json
import sys
import wave
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.piper import PiperProvider
from backend.tts import Speech, SpeechError
from scripts.piper_service import VOICE, create_app


def wav_bytes():
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, 22050, 0, "NONE", ""))
        wav.writeframes(b"\x11\x01" * 2205)
    return buf.getvalue()


def inventory():
    return {
        "languages": [{"tag": "de-DE", "label": "German"}],
        "voices": [{"id": VOICE, "label": "Thorsten", "language": "de-DE"}],
        "capabilities": {
            "revision": "piper-test",
            "formats": ["wav"],
            "maxChars": 20000,
            "synthesisRate": {"min": 0.5, "max": 2, "step": 0.05},
        },
    }


def test_piper_discovery_exact_voice_unicode_rate_and_mp3():
    calls = []

    def fake(req):
        if req.url.path == "/health/ready":
            return httpx.Response(200, json={"status": "ok"})
        if req.url.path == "/inventory":
            return httpx.Response(200, json=inventory())
        payload = json.loads(req.content)
        calls.append(payload)
        return httpx.Response(
            200,
            content=wav_bytes(),
            headers={
                "content-type": "audio/wav",
                "X-EchoSpeak-Voice": payload["voiceId"],
            },
        )

    provider = PiperProvider(httpx.MockTransport(fake))

    async def run():
        assert await provider.health_check()
        assert (await provider.get_capabilities()).formats == ["wav", "mp3"]
        assert (await provider.list_languages())[0].tag == "de-DE"
        assert (await provider.list_voices("de-DE"))[0].id == VOICE
        assert await provider.list_voices("en-US") == []
        req = Speech(
            text="  Grüße 👋 a\u0308\r\n",
            language="de-DE",
            providerId="piper",
            voiceId=VOICE,
            synthesisRate=0.8,
            format="wav",
        )
        assert (await provider.generate_audio(req)).startswith(b"RIFF")
        mp3 = await provider.generate_audio(req.model_copy(update={"format": "mp3"}))
        assert mp3 and not mp3.startswith(b"RIFF")
        with pytest.raises(SpeechError, match="VOICE"):
            await provider.generate_audio(
                req.model_copy(update={"voiceId": "kokoro-voice"})
            )
        with pytest.raises(SpeechError, match="UNSUPPORTED"):
            await provider.generate_audio(req.model_copy(update={"synthesisRate": 3}))
        with pytest.raises(SpeechError, match="UNSUPPORTED"):
            provider.generate_stream(req)

    asyncio.run(run())
    assert len(calls) == 2
    assert calls[0] == {
        "text": "  Grüße 👋 a\u0308\r\n",
        "language": "de-DE",
        "voiceId": VOICE,
        "rate": 0.8,
    }


@pytest.mark.parametrize(
    "mode,code",
    [
        ("offline", "OFFLINE"),
        ("timeout", "TIMEOUT"),
        ("schema", "PROTOCOL"),
        ("wrong-voice", "PROTOCOL"),
        ("audio", "AUDIO"),
    ],
)
def test_piper_failures_do_not_fall_back(mode, code):
    def fake(req):
        if mode == "offline":
            raise httpx.ConnectError("offline")
        if mode == "timeout":
            raise httpx.ReadTimeout("timeout")
        if req.url.path == "/inventory":
            return httpx.Response(200, json={} if mode == "schema" else inventory())
        return httpx.Response(
            200,
            content=b"bad" if mode == "audio" else wav_bytes(),
            headers={
                "content-type": "audio/wav",
                "X-EchoSpeak-Voice": "other" if mode == "wrong-voice" else VOICE,
            },
        )

    req = Speech(
        text="Hallo!", language="de-DE", providerId="piper", voiceId=VOICE, format="wav"
    )
    with pytest.raises(SpeechError, match=code):
        asyncio.run(PiperProvider(httpx.MockTransport(fake)).generate_audio(req))


def test_piper_service_contract_and_privacy(monkeypatch):
    calls = []

    class Voice:
        config = SimpleNamespace(sample_rate=22050)

        def synthesize(self, text, syn_config):
            calls.append((text, syn_config.length_scale))
            yield SimpleNamespace(audio_int16_bytes=b"\x11\x01" * 2205)

    monkeypatch.setitem(
        sys.modules,
        "piper_tts",
        SimpleNamespace(SynthesisConfig=lambda **v: SimpleNamespace(**v)),
    )
    app = create_app(lambda: (Voice(), "fixture-1"))
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert client.get("/health/ready").json() == {"status": "ok"}
        assert client.get("/inventory").json()["voices"][0]["id"] == VOICE
        data = {"text": " Grüße! ", "language": "de-DE", "voiceId": VOICE, "rate": 0.5}
        response = client.post("/speech", json=data)
        assert response.status_code == 200 and response.content.startswith(b"RIFF")
        assert calls == [(" Grüße! ", 2)]
        assert (
            client.post("/speech", json={**data, "voiceId": "wrong"}).status_code == 409
        )
        for invalid in [
            {**data, "rate": "fast"},
            {**data, "path": "C:/"},
            {**data, "text": "\0"},
        ]:
            response = client.post("/speech", json=invalid)
            assert response.status_code == 422 and "Grüße" not in response.text
        assert (
            client.post(
                "/speech", json=data, headers={"origin": "http://evil.example"}
            ).status_code
            == 403
        )
        assert (
            client.get("/inventory", headers={"host": "evil.example"}).status_code
            == 400
        )
    with pytest.raises(ValueError):
        Settings(piper_engine="https://example.com")
