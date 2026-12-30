"""Start optional speech services and retain exact ownership for shutdown."""

import asyncio
import os
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import httpx

from .config import settings

PROJECT = Path(__file__).resolve().parent.parent


async def finish_start(function, *args, **kwargs):
    """Capture ownership even if shutdown arrives while a spawn is in flight."""
    task = asyncio.create_task(asyncio.to_thread(function, *args, **kwargs))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        await task
        raise


async def ready(url):
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=2) as client:
            response = await client.get(url.rstrip("/") + "/health/ready")
            return response.status_code == 200 and response.json().get("status") == "ok"
    except (httpx.HTTPError, ValueError, AttributeError):
        return False


def docker(*args):
    try:
        result = subprocess.run(
            ["docker", *args],
            cwd=PROJECT,
            capture_output=True,
            timeout=60,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RuntimeError(
            "Docker command failed or timed out. Check Docker Desktop."
        ) from exc
    if result.returncode:
        raise RuntimeError(
            "Docker is unavailable or the speech image is missing. See Troubleshooting."
        )
    return result.stdout.decode("utf-8", errors="replace").strip()


@dataclass
class OwnedEngine:
    process: subprocess.Popen | None = None
    container: str | None = None
    job: object | None = None

    def start(self, argv, **kwargs):
        if os.name == "nt":
            from .windows_process import start

            self.process, self.job = start(argv, **kwargs)
        else:
            self.process = subprocess.Popen(argv, **kwargs)

    def start_docker(self):
        docker("compose", "up", "-d", "--no-build", "--pull", "never", "speech")
        self.container = docker("compose", "ps", "-q", "speech")

    async def close(self):
        if self.job:
            self.job.close()
            self.job = None
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                await asyncio.to_thread(self.process.wait, timeout=15)
            except subprocess.TimeoutExpired:
                self.process.kill()
                await asyncio.to_thread(self.process.wait, timeout=5)
        if self.container:
            await asyncio.to_thread(docker, "stop", "--time", "15", self.container)


async def ensure_engine(url, owned):
    if await ready(url):
        return
    if settings.engine_mode == "external":
        raise RuntimeError(
            "Speech service unavailable. Start your configured local service, then refresh voices."
        )
    if url != "http://127.0.0.1:7860/":
        raise RuntimeError(
            "Managed engines require http://127.0.0.1:7860. Use external mode for another loopback address."
        )
    if settings.engine_mode == "docker":
        if not shutil.which("docker"):
            raise RuntimeError(
                "Docker CLI missing. Install Docker Desktop or use the native CPU setup."
            )
        await asyncio.to_thread(docker, "info", "--format", "{{.ServerVersion}}")
        await asyncio.to_thread(docker, "compose", "version")
        ids = await asyncio.to_thread(docker, "compose", "ps", "--all", "-q", "speech")
        if (
            ids
            and await asyncio.to_thread(
                docker, "inspect", "--format", "{{.State.Running}}", ids
            )
            == "true"
        ):
            pass
        else:
            await finish_start(owned.start_docker)
    else:
        folder = PROJECT / "data/engine"
        python = folder / "env/Scripts/python.exe"
        if not (folder / "ready").is_file() or not python.is_file():
            raise RuntimeError(
                "Native speech engine missing. Run scripts/setup-cpu.ps1, then restart."
            )
        env = {
            **os.environ,
            "HF_HUB_OFFLINE": "1",
            "HF_HUB_DISABLE_TELEMETRY": "1",
            "LOGURU_AUTOINIT": "False",
            "KOKOROTTS_SETTINGS_PATH": str(folder / "settings.json"),
            "KOKOROTTS_DEVICE": "cpu",
            "KOKOROTTS_SERVED_MODEL_FAMILIES": "kikiri-german-martin,kikiri-german-victoria",
            "OMP_NUM_THREADS": str(settings.cpu_threads),
            "MKL_NUM_THREADS": str(settings.cpu_threads),
            "PATH": str(folder) + os.pathsep + os.environ.get("PATH", ""),
        }
        await finish_start(
            owned.start,
            [
                str(python),
                "-m",
                "uvicorn",
                "--app-dir",
                str(PROJECT / "scripts"),
                "cpu_service:api",
                "--host",
                "127.0.0.1",
                "--port",
                "7860",
                "--no-access-log",
            ],
            cwd=folder,
            env=env,
        )
    deadline = time.monotonic() + settings.startup_timeout
    while time.monotonic() < deadline:
        if owned.process and owned.process.poll() is not None:
            raise RuntimeError(
                "Speech service exited. Repair the CPU setup; see Troubleshooting."
            )
        if await ready(url):
            return
        await asyncio.sleep(0.5)
    raise RuntimeError(
        "Speech service readiness timed out. Editing and saved audio remain available."
    )
