import json
from hashlib import sha256

import httpx

from .config import settings
from .tts import Capabilities, Language, Rate, Speech, SpeechError, Voice

# Hangry Labs v1.0 catalog.py. Only advertise served entries.
tags = {
    "a": "en-US",
    "b": "en-GB",
    "j": "ja-JP",
    "z": "zh-CN",
    "e": "es-ES",
    "f": "fr-FR",
    "h": "hi-IN",
    "i": "it-IT",
    "p": "pt-BR",
    "d": "de-DE",
    "v": "vi-VN",
}
families = {
    "dm_martin": "kikiri-german-martin",
    "df_victoria": "kikiri-german-victoria",
}


class KokoroProvider:
    label = "Kokoro"

    def __init__(self, transport=None):
        self.transport = transport

    async def call(self, path, payload=None):
        timeout = settings.timeout if payload else 5
        try:
            async with (
                httpx.AsyncClient(
                    base_url=str(settings.engine),
                    transport=self.transport,
                    trust_env=False,
                    timeout=timeout,
                ) as client,
                client.stream(
                    "POST" if payload else "GET", path, json=payload
                ) as response,
            ):
                if response.status_code != 200:
                    raise SpeechError(
                        "OFFLINE" if response.status_code == 503 else "FAILED", 502
                    )
                buf = bytearray()
                async for block in response.aiter_bytes():
                    buf.extend(block)
                    if len(buf) > (90_000_000 if payload else 2_000_000):
                        raise SpeechError("PROTOCOL")
                if payload:
                    if (
                        response.headers.get("X-KokoroTTS-Voice") != payload["voice"]
                        or response.headers.get("X-KokoroTTS-Inference-Device") != "cpu"
                    ):
                        raise SpeechError("PROTOCOL")
                    expected = {"wav": "audio/wav", "mp3": "audio/mpeg"}[
                        payload["format"]
                    ]
                    if (
                        not buf
                        or response.headers.get("content-type", "").split(";")[0]
                        != expected
                    ):
                        raise SpeechError("AUDIO")
                    return bytes(buf)
                data = json.loads(buf)
                if isinstance(data, dict):
                    return data
        except httpx.TimeoutException as exc:
            raise SpeechError("TIMEOUT", 504) from exc
        except httpx.HTTPError as exc:
            raise SpeechError("OFFLINE", 503) from exc
        except ValueError as exc:
            raise SpeechError("PROTOCOL") from exc
        raise SpeechError("PROTOCOL")

    async def field(self, path, key, kind):
        value = (await self.call(path)).get(key)
        if not isinstance(value, kind):
            raise SpeechError("PROTOCOL")
        return value

    async def health_check(self):
        return await self.field("/health/ready", "status", str) == "ok"

    async def get_capabilities(self):
        formats = await self.field("/tts/formats", "formats", dict)
        available = [f for f in ("wav", "mp3") if f in formats]
        if not available:
            raise SpeechError("UNSUPPORTED")
        return Capabilities(
            formats=available,
            synthesisRate=Rate(min=0.5, max=2, step=0.05),
            maxChars=settings.max_chars,
            revision="native-v1.0-phase6",
        )

    async def list_languages(self):
        values = await self.field("/tts/languages", "languages", dict)
        return [
            Language(tag=tags[k], label=v)
            for k, v in values.items()
            if k in tags and isinstance(v, str)
        ]

    async def inventory(self, language):
        code = next((k for k, v in tags.items() if v == language), None)
        if not code or language not in [l.tag for l in await self.list_languages()]:
            return {}
        speakers = await self.field("/tts/speakers?language=" + code, "speakers", list)
        voices = await self.field("/tts/voices", "voices", list)
        served = (
            await self.field("/system/settings", "served_model_families", list)
            if code == "d"
            else []
        )
        result = {}
        for entry in voices:
            if not isinstance(entry, dict) or not all(
                isinstance(entry.get(k), str) for k in ("id", "name", "language")
            ):
                raise SpeechError("PROTOCOL")
            native = entry["id"]
            if entry["language"] != code or native not in speakers:
                continue
            if code == "d" and (
                native not in families or families[native] not in served
            ):
                continue
            result[native] = Voice(
                id=sha256(native.encode()).hexdigest()[:24],
                label=entry["name"].split()[-1] if code == "d" else entry["name"],
                language=language,
            )
        return result

    async def list_voices(self, language):
        return list((await self.inventory(language)).values())

    async def generate_audio(self, request: Speech):
        caps = await self.get_capabilities()
        if request.format not in caps.formats or not 0.5 <= request.synthesisRate <= 2:
            raise SpeechError("UNSUPPORTED", 422)
        for native, v in (await self.inventory(request.language)).items():
            if v.id == request.voiceId:
                return await self.call(
                    "/tts/generate",
                    {
                        "text": request.text,
                        "voice": native,
                        "speed": request.synthesisRate,
                        "device": "cpu",
                        "format": request.format,
                    },
                )
        raise SpeechError("VOICE", 409)

    def generate_stream(self, request):
        raise SpeechError("UNSUPPORTED", 422)
