"""Async adapter for the optional, isolated local Piper service."""

import asyncio
import json

import httpx
from pydantic import ValidationError

from .config import settings
from .exports import convert
from .tts import Capabilities, Language, Rate, Speech, SpeechError, Voice


class PiperProvider:
    label = "Piper · Thorsten (German)"

    def __init__(self, transport=None):
        self.transport = transport

    async def call(self, path, payload=None):
        try:
            async with (
                httpx.AsyncClient(
                    base_url=str(settings.piper_engine),
                    transport=self.transport,
                    trust_env=False,
                    timeout=settings.timeout if payload else 3,
                ) as client,
                client.stream(
                    "POST" if payload else "GET", path, json=payload
                ) as response,
            ):
                if response.status_code != 200:
                    code = {409: "VOICE", 422: "UNSUPPORTED", 503: "OFFLINE"}.get(
                        response.status_code, "FAILED"
                    )
                    raise SpeechError(code, response.status_code)
                buf = bytearray()
                async for block in response.aiter_bytes():
                    buf.extend(block)
                    if len(buf) > (90_000_000 if payload else 100_000):
                        raise SpeechError("PROTOCOL")
                if payload:
                    if response.headers.get("X-EchoSpeak-Voice") != payload["voiceId"]:
                        raise SpeechError("PROTOCOL")
                    if response.headers.get("content-type", "").split(";")[
                        0
                    ] != "audio/wav" or not buf.startswith(b"RIFF"):
                        raise SpeechError("AUDIO")
                    return bytes(buf)
                data = json.loads(buf)
                if not isinstance(data, dict):
                    raise SpeechError("PROTOCOL")
                return data
        except httpx.TimeoutException as exc:
            raise SpeechError("TIMEOUT", 504) from exc
        except httpx.HTTPError as exc:
            raise SpeechError("OFFLINE", 503) from exc
        except ValueError as exc:
            raise SpeechError("PROTOCOL") from exc

    async def health_check(self):
        return (await self.call("/health/ready")).get("status") == "ok"

    async def inventory(self):
        data = await self.call("/inventory")
        try:
            caps = Capabilities.model_validate(data["capabilities"])
            voices = [Voice.model_validate(v) for v in data["voices"]]
            languages = [Language.model_validate(v) for v in data["languages"]]
            if (
                not voices
                or not languages
                or caps.formats != ["wav"]
                or caps.synthesisRate != Rate(min=0.5, max=2, step=0.05)
            ):
                raise SpeechError("PROTOCOL")
            if any(v.language not in {l.tag for l in languages} for v in voices):
                raise SpeechError("PROTOCOL")
            caps.maxChars = min(caps.maxChars, settings.max_chars)
            if caps.maxChars < 1:
                raise SpeechError("PROTOCOL")
            return caps, languages, voices
        except (KeyError, TypeError, ValidationError) as exc:
            raise SpeechError("PROTOCOL") from exc

    async def get_capabilities(self):
        caps, _, _ = await self.inventory()
        # MP3 is encoded locally from the returned WAV, using the existing codec.
        return caps.model_copy(update={"formats": ["wav", "mp3"]})

    async def list_languages(self):
        return (await self.inventory())[1]

    async def list_voices(self, language):
        return [v for v in (await self.inventory())[2] if v.language == language]

    async def generate_audio(self, request: Speech):
        caps, _, voices = await self.inventory()
        if not any(
            v.id == request.voiceId and v.language == request.language for v in voices
        ):
            raise SpeechError("VOICE", 409)
        if len(request.text) > caps.maxChars or not 0.5 <= request.synthesisRate <= 2:
            raise SpeechError("UNSUPPORTED", 422)
        data = await self.call(
            "/speech",
            {
                "text": request.text,
                "language": request.language,
                "voiceId": request.voiceId,
                "rate": request.synthesisRate,
            },
        )
        return (
            await asyncio.to_thread(convert, data, "wav", "mp3")
            if request.format == "mp3"
            else data
        )

    def generate_stream(self, request):
        raise SpeechError("UNSUPPORTED", 422)
