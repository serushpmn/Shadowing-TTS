from ipaddress import ip_address
from pathlib import Path
from typing import Literal

from pydantic import Field, HttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ECHO_", env_file=".env", extra="ignore"
    )
    data: Path = Path("data")
    engine: HttpUrl = HttpUrl("http://127.0.0.1:7860")
    piper_engine: HttpUrl = HttpUrl("http://127.0.0.1:7861")
    timeout: int = Field(120, ge=1, le=600)
    max_chars: int = Field(20000, ge=1, le=20000)
    engine_mode: Literal["native", "docker", "external"] = "native"
    startup_timeout: int = Field(180, ge=5, le=600)
    cpu_threads: int = Field(2, ge=1, le=32)
    open_browser: bool = True

    @field_validator("engine", "piper_engine")
    @classmethod
    def local(cls, url):
        if url.host != "localhost" and not ip_address(url.host.strip("[]")).is_loopback:
            raise ValueError("Only loopback speech services are permitted")
        return url


settings = Settings()
