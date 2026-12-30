"""Single-process Windows launcher for the built UI and local API."""

import asyncio
import os
import socket
import webbrowser

import httpx
import uvicorn
from alembic import command
from alembic.config import Config

from .config import settings
from .local_engine import ensure_engine


async def serve(listener):
    port = listener.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    command.upgrade(Config("alembic.ini"), "head")
    server = uvicorn.Server(
        uvicorn.Config(
            "backend.main:app", host="127.0.0.1", port=port, access_log=False
        )
    )
    task = asyncio.create_task(server.serve(sockets=[listener]))
    try:
        while not server.started:
            if task.done():
                await task
                raise RuntimeError("The local server could not start.")
            await asyncio.sleep(0.1)
        async with httpx.AsyncClient(base_url=url, trust_env=False) as client:
            (await client.get("/api/v1/health")).raise_for_status()
            (await client.get("/")).raise_for_status()
        print(f"EchoSpeak is ready at {url}", flush=True)
        if os.environ.get("ECHOSPEAK_CHECK_ONLY") == "1":
            return
        await ensure_engine(str(settings.engine))
        await asyncio.to_thread(webbrowser.open, url)
        await task
    finally:
        server.should_exit = True
        await task


if __name__ == "__main__":
    try:
        with socket.socket() as listener:
            try:
                listener.bind(("127.0.0.1", 8000))
            except OSError:
                listener.bind(("127.0.0.1", 0))
            asyncio.run(serve(listener))
    except KeyboardInterrupt:
        pass
