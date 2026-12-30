"""Optional Piper process ownership, separate from the existing Kokoro lifecycle."""

import asyncio
import time
from pathlib import Path

from .config import settings
from .local_engine import finish_start, ready

PROJECT = Path(__file__).resolve().parent.parent


async def ensure_piper(owned):
    url = str(settings.piper_engine)
    if await ready(url):
        return
    folder = PROJECT / "data/piper"
    if not (folder / "ready").is_file():
        return
    if url != "http://127.0.0.1:7861/":
        raise RuntimeError(
            "Start the configured external Piper service before using it."
        )
    python = folder / "env312/Scripts/python.exe"
    if not python.is_file():
        raise RuntimeError("Piper environment missing. Run scripts/setup_piper.py.")
    await finish_start(
        owned.start,
        [
            str(python),
            "-m",
            "uvicorn",
            "--app-dir",
            str(PROJECT / "scripts"),
            "piper_service:api",
            "--host",
            "127.0.0.1",
            "--port",
            "7861",
            "--no-access-log",
        ],
        cwd=PROJECT,
    )
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if owned.process.poll() is not None:
            raise RuntimeError(
                "Piper startup failed. Run scripts/setup_piper.py to repair it."
            )
        if await ready(url):
            return
        await asyncio.sleep(0.25)
    raise RuntimeError(
        "Piper startup timed out. Kokoro and saved audio remain available."
    )
