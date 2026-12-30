"""Windows release entry point: one API, built UI and owned speech service."""

import asyncio
import os
import socket
import sys
import time
import webbrowser
from contextlib import contextmanager
from pathlib import Path

import httpx
import uvicorn
from alembic import command
from alembic.config import Config

from .config import settings
from .local_engine import OwnedEngine, ensure_engine
from .piper_engine import ensure_piper

PROJECT = Path(__file__).resolve().parent.parent


@contextmanager
def instance_lock():
    """OS releases this byte lock on crashes; the lock file is never deleted."""
    folder = settings.data.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "launcher.lock").open("a+b") as stream:
        stream.seek(0)
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError(
                "EchoSpeak is already running for this data folder. Use its existing window."
            ) from exc
        try:
            if os.fstat(stream.fileno()).st_size == 0:
                stream.write(b"0")
                stream.flush()
            yield
        finally:
            stream.seek(0)
            if sys.platform == "win32":
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(stream, fcntl.LOCK_UN)


async def serve(listener):
    port = listener.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    try:
        command.upgrade(Config(str(PROJECT / "alembic.ini")), "head")
        from .db import engine

        with engine.connect() as conn:
            if conn.exec_driver_sql("PRAGMA quick_check").scalar() != "ok":
                raise RuntimeError("Database integrity check failed")
    except Exception as exc:
        raise RuntimeError(
            "Database startup failed. Stop EchoSpeak, preserve the data folder and follow the backup/restore guide. The database was not reset."
        ) from exc
    owned = OwnedEngine()
    piper_owned = OwnedEngine()
    server = uvicorn.Server(
        uvicorn.Config(
            "backend.main:app",
            host="127.0.0.1",
            port=port,
            access_log=False,
            timeout_graceful_shutdown=15,
        )
    )
    task = asyncio.create_task(server.serve(sockets=[listener]))
    try:
        deadline = time.monotonic() + 30
        while not server.started:
            if task.done():
                await task
                raise RuntimeError("Backend stopped during startup.")
            if time.monotonic() >= deadline:
                raise RuntimeError("Backend startup timed out.")
            await asyncio.sleep(0.1)
        async with httpx.AsyncClient(
            base_url=url, trust_env=False, timeout=5
        ) as client:
            (await client.get("/api/v1/health")).raise_for_status()
            (await client.get("/")).raise_for_status()
        if os.environ.get("ECHOSPEAK_CHECK_ONLY") != "1":
            startup = asyncio.create_task(ensure_engine(str(settings.engine), owned))
            try:
                finished, _ = await asyncio.wait(
                    {startup, task}, return_when=asyncio.FIRST_COMPLETED
                )
                if task in finished and not startup.done():
                    startup.cancel()
                await startup
            except (RuntimeError, OSError) as exc:
                print(f"Speech startup: {exc}", flush=True)
                await owned.close()
                owned = OwnedEngine()
            finally:
                if not startup.done():
                    startup.cancel()
                await asyncio.gather(startup, return_exceptions=True)
            if not task.done():
                try:
                    await ensure_piper(piper_owned)
                except (RuntimeError, OSError) as exc:
                    print(f"Piper startup: {exc}", flush=True)
                    await piper_owned.close()
            if not task.done() and settings.open_browser:
                await asyncio.to_thread(webbrowser.open, url)
            print(
                f"EchoSpeak: {url}. Ctrl+C stops application-owned services.",
                flush=True,
            )
            await task
    finally:
        server.should_exit = True
        try:
            await task
        finally:
            await owned.close()
            await piper_owned.close()


def main(port=8000):
    os.chdir(PROJECT)
    if not (PROJECT / "dist/index.html").is_file():
        raise RuntimeError(
            "Production UI missing. Run npm.cmd ci and npm.cmd run build."
        )
    with instance_lock(), socket.socket() as listener:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            listener.bind(("127.0.0.1", port))
        except OSError as exc:
            raise RuntimeError(
                "Port 8000 is in use. Close the other server; EchoSpeak will not start a duplicate."
            ) from exc
        asyncio.run(serve(listener))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as exc:  # noqa: BLE001 - command boundary reports startup errors
        print(f"EchoSpeak could not start: {exc}", file=sys.stderr)
        sys.exit(1)
