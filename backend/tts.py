from collections.abc import AsyncIterator
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .config import settings

Format = Literal["wav", "mp3"]


class SpeechError(Exception):
    def __init__(self, code: str, status: int = 502):
        self.code = code
        self.status = status
        super().__init__(code)


messages = {
    "INCOMPLETE": "Missing or damaged audio. Generate sentences again before exporting.",
    "EDIT": "Check the selected sentence, order or split position.",
    "TEXT": "Enter nonempty text for each sentence.",
    "LIMIT": "Keep 1–500 sentences within the project character limit.",
    "EXPORT_LIMIT": "Keep the exported audio within 30 minutes. Reduce repetitions, pauses or lines.",
    "STALE": "This project changed. Reload before editing.",
    "OFFLINE": "Speech service unavailable. Start the local engine and retry.",
    "TIMEOUT": "Speech service timed out. Try a shorter passage.",
    "PROTOCOL": "Invalid speech service response.",
    "VOICE": "Voice no longer available. Refresh the voice list.",
    "UNSUPPORTED": "Unsupported speech settings.",
    "AUDIO": "Invalid audio returned by the engine.",
    "FAILED": "Speech generation failed. Please retry.",
    "BUSY": "Another audio operation is in progress. Try again shortly.",
    "INTERRUPTED": "Generation was interrupted. Please retry.",
    "STORAGE": "Recording could not be saved.",
    "MISSING": "Recording or job unavailable.",
}


class Language(BaseModel):
    tag: str
    label: str


class Voice(BaseModel):
    id: str
    label: str
    language: str


class Rate(BaseModel):
    min: float
    max: float
    step: float


class Capabilities(BaseModel):
    formats: list[Format]
    synthesisRate: Rate | None
    maxChars: int
    revision: str
    streaming: bool = False


class Speech(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    text: str = Field(min_length=1, max_length=settings.max_chars)
    language: str = Field(min_length=2, max_length=32)
    providerId: str = Field(min_length=1, max_length=64)
    voiceId: str = Field(min_length=1, max_length=128)
    synthesisRate: float = 1
    format: Format

    @field_validator("text")
    @classmethod
    def validate_text(cls, value):
        if not value.strip() or "\x00" in value:
            raise ValueError("Enter readable text")
        return value


class TTSProvider(Protocol):
    label: str

    async def health_check(self) -> bool: ...
    async def list_languages(self) -> list[Language]: ...
    async def list_voices(self, language: str) -> list[Voice]: ...
    async def get_capabilities(self) -> Capabilities: ...
    async def generate_audio(self, request: Speech) -> bytes: ...
    def generate_stream(self, request: Speech) -> AsyncIterator[bytes]: ...


class ProviderInfo(BaseModel):
    id: str
    label: str
    state: Literal["ready", "unavailable"]
    capabilities: Capabilities | None
    message: str | None = None


class Registry:
    def __init__(self, providers: dict[str, TTSProvider]):
        self.providers = providers

    def get(self, key: str) -> TTSProvider:
        if key not in self.providers:
            raise SpeechError("MISSING", 404)
        return self.providers[key]

    async def inspect(self, key: str) -> ProviderInfo:
        provider = self.get(key)
        try:
            if not await provider.health_check():
                raise SpeechError("OFFLINE", 503)
            return ProviderInfo(
                id=key,
                label=provider.label,
                state="ready",
                capabilities=await provider.get_capabilities(),
            )
        except SpeechError as exc:
            return ProviderInfo(
                id=key,
                label=provider.label,
                state="unavailable",
                capabilities=None,
                message=messages[exc.code],
            )
