"""Validated bulk practice preferences; audio generation uses the existing port."""

from typing import Literal

from pydantic import Field

from .editor import Strict


class BulkSettings(Strict):
    repetitions: int = Field(default=3, ge=1, le=100)
    pauseMode: Literal["automatic", "manual"] = "automatic"
    manualPauseSeconds: float = Field(default=5, ge=0, le=120)
    linePauseSeconds: float = Field(default=0, ge=0, le=120)
    playbackRate: float = Field(default=1, ge=0.5, le=1.5)
