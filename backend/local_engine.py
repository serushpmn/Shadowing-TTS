"""Optional managed Windows speech deployment, separate from the API."""

import asyncio
import os
import socket
import subprocess
from pathlib import Path


async def ensure_engine(url):
    folder = Path("data/engine").resolve()
    if url != "http://127.0.0.1:7860/" or not (folder / "ready").is_file():
        return
    with socket.socket() as sock:
        sock.settimeout(0.3)
        if sock.connect_ex(("127.0.0.1", 7860)) == 0:
            return
    print("Starting local CPU speech service…", flush=True)
    env = {
        **os.environ,
        "HF_HUB_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "LOGURU_AUTOINIT": "False",
        "KOKOROTTS_SETTINGS_PATH": str(folder / "settings.json"),
        "KOKOROTTS_DEVICE": "cpu",
        "KOKOROTTS_SERVED_MODEL_FAMILIES": "kikiri-german-martin,kikiri-german-victoria",
        "OMP_NUM_THREADS": str(min(4, max(1, (os.cpu_count() or 2) - 1))),
        "PATH": str(folder) + os.pathsep + os.environ["PATH"],
    }
    try:
        proc = await asyncio.to_thread(
            subprocess.Popen,
            [
                folder / "env/Scripts/python.exe",
                "-m",
                "uvicorn",
                "--app-dir",
                str(Path("scripts").resolve()),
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
    except OSError:
        print("Speech installation unavailable. Check CPU setup.")
        return
    for _ in range(120):
        if proc.poll() is not None:
            print("Speech service exited. Check CPU setup.")
            return
        await asyncio.sleep(0.5)
        with socket.socket() as sock:
            sock.settimeout(0.2)
            if sock.connect_ex(("127.0.0.1", 7860)) == 0:
                return
    print("Engine still loading. Refresh voices when ready.")
