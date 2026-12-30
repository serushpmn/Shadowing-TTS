import asyncio
import os
import shutil
import subprocess
import sys
from threading import Thread
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from backend.http_limits import BodyLimit
from backend.launch import instance_lock
from backend.local_engine import OwnedEngine
from backend.main import app
from backend.operations import file_operation
from backend.recordings import asset_path
from backend.storage import cleanup
from backend.tts import SpeechError


def test_actual_body_limit():
    called = False
    messages = iter(
        [
            {"type": "http.request", "body": b"a" * 8, "more_body": True},
            {"type": "http.request", "body": b"b" * 8, "more_body": False},
        ]
    )
    sent = []

    async def receive():
        return next(messages)

    async def send(message):
        sent.append(message)

    async def downstream(*args):
        nonlocal called
        called = True

    asyncio.run(
        BodyLimit(downstream, limit=10)(
            {"type": "http", "method": "POST"},
            receive,
            send,
        )
    )
    assert not called and sent[0]["status"] == 413


def test_local_boundaries():
    with TestClient(app, base_url="http://127.0.0.1") as client:
        assert (
            client.get("/api/v1/session", headers={"host": "evil.example"}).status_code
            == 400
        )
        assert (
            client.get("/api/v1/session", headers={"origin": "null"}).status_code == 403
        )
        token = client.get("/api/v1/session").json()["csrfToken"]
        headers = {"X-CSRF-Token": token}
        assert (
            client.post(
                "/api/v1/projects/analyze",
                json={"text": "Hi", "path": "C:/"},
                headers=headers,
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/api/v1/projects/analyze", json={"text": "x" * 20001}, headers=headers
            ).status_code
            == 422
        )
        assert client.get("/api/v1/assets/../../.env").status_code == 404
        assert (
            client.get("/api/v1/health").headers["Cross-Origin-Resource-Policy"]
            == "same-origin"
        )
    with pytest.raises((ValueError, SpeechError)):
        asset_path("../outside", str(uuid4()), "wav")


def test_file_gate_blocks_cleanup_during_export():
    result = []

    def attempt():
        try:
            cleanup()
        except SpeechError as exc:
            result.append(exc.code)

    with file_operation():
        thread = Thread(target=attempt)
        thread.start()
        thread.join(timeout=5)
    assert result == ["BUSY"]


def test_instance_lock_released_and_duplicate_rejected():
    code = "from backend.launch import instance_lock\nwith instance_lock(): pass"
    with instance_lock():
        result = subprocess.run(
            [sys.executable, "-c", code], check=False, capture_output=True, timeout=30
        )
        assert result.returncode != 0 and b"already running" in result.stderr
    result = subprocess.run(
        [sys.executable, "-c", code], check=False, capture_output=True, timeout=30
    )
    assert result.returncode == 0


def test_owned_engine_only_stops_captured_process():
    class Process:
        terminated = False

        def poll(self):
            return None

        def terminate(self):
            self.terminated = True

        def wait(self, timeout):
            return 0

    process = Process()
    asyncio.run(OwnedEngine(process=process).close())
    assert process.terminated
    asyncio.run(OwnedEngine().close())


@pytest.mark.skipif(sys.platform != "win32", reason="Windows job ownership")
def test_windows_job_stops_descendants(tmp_path):
    import ctypes
    import time

    from backend.windows_process import start

    marker = tmp_path / "child.pid"
    child_code = "import time; time.sleep(60)"
    code = "import pathlib,subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c',sys.argv[2]]); pathlib.Path(sys.argv[1]).write_text(str(p.pid)); time.sleep(60)"
    process, job = start([sys.executable, "-c", code, str(marker), child_code])
    try:
        deadline = time.monotonic() + 10
        while not marker.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert marker.exists()
        pid = int(marker.read_text())
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        from ctypes import wintypes

        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x100000, False, pid)
        assert handle
        job.close()
        try:
            assert kernel.WaitForSingleObject(handle, 5000) == 0
        finally:
            kernel.CloseHandle(handle)
        process.wait(timeout=5)
    finally:
        job.close()


def test_launcher_smoke(tmp_path):
    result = subprocess.run(
        [sys.executable, "-c", "from backend.launch import main; main(port=0)"],
        check=False,
        env={**os.environ, "ECHO_DATA": str(tmp_path), "ECHOSPEAK_CHECK_ONLY": "1"},
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr


def test_launcher_interrupt_closes_owned_resources(tmp_path):
    marker = tmp_path / "closed"
    code = """
import _thread, pathlib, threading
import backend.launch as launch
class Owned:
    async def close(self):
        pathlib.Path('closed').write_text('closed')
async def start(url, owned):
    threading.Timer(0.5, _thread.interrupt_main).start()
launch.OwnedEngine = Owned
launch.ensure_engine = start
async def optional_piper(owned):
    pass
launch.ensure_piper = optional_piper
try:
    launch.main(port=0)
except KeyboardInterrupt:
    pass
"""
    # main() sets the checkout as cwd; put the marker inside the temporary data root.
    code = code.replace(
        "pathlib.Path('closed')",
        "pathlib.Path(__import__('os').environ['ECHO_TEST_CLOSED'])",
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        check=False,
        env={
            **os.environ,
            "ECHO_DATA": str(tmp_path),
            "ECHO_OPEN_BROWSER": "false",
            "ECHO_TEST_CLOSED": str(marker),
        },
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert marker.read_text() == "closed"


def test_missing_docker_has_recovery_message(monkeypatch):
    import backend.local_engine as deployment
    from backend.config import settings

    async def offline(url):
        return False

    monkeypatch.setattr(deployment, "ready", offline)
    monkeypatch.setattr(deployment.shutil, "which", lambda _: None)
    monkeypatch.setattr(settings, "engine_mode", "docker")
    with pytest.raises(RuntimeError, match="Docker CLI missing"):
        asyncio.run(deployment.ensure_engine("http://127.0.0.1:7860/", OwnedEngine()))


def test_existing_engine_is_never_owned(monkeypatch):
    import backend.local_engine as deployment

    async def ready(url):
        return True

    monkeypatch.setattr(deployment, "ready", ready)
    owned = OwnedEngine()
    asyncio.run(deployment.ensure_engine("http://127.0.0.1:7860/", owned))
    assert owned.process is None and owned.container is None and owned.job is None


@pytest.mark.skipif(sys.platform != "win32", reason="Windows junction test")
def test_audio_junction_rejected(tmp_path):
    from backend.db import root

    project = str(uuid4())
    link = root / "projects" / project / "audio"
    link.parent.mkdir(parents=True)
    target = tmp_path / "outside"
    target.mkdir()
    result = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "New-Item -ItemType Junction -Path $env:ECHO_TEST_LINK -Target $env:ECHO_TEST_TARGET | Out-Null",
        ],
        env={
            **os.environ,
            "ECHO_TEST_LINK": str(link),
            "ECHO_TEST_TARGET": str(target),
        },
        capture_output=True,
        check=False,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    try:
        with pytest.raises(SpeechError):
            asset_path(project, str(uuid4()), "wav")
    finally:
        link.rmdir()


def test_invalid_stored_audio_returns_safe_error():
    from sqlalchemy import select

    from backend.db import Sentence, Session
    from backend.editor import ImportText, analyze

    doc = analyze(ImportText(text="Hallo!"))
    with Session.begin() as s:
        row = s.scalar(
            select(Sentence).where(Sentence.stable_id == doc.sentences[0].id)
        )
        row.audio = {"state": "broken", "private": "private-sentinel"}
    with TestClient(app, base_url="http://127.0.0.1") as client:
        response = client.get("/api/v1/projects/" + doc.id + "/sentences")
        assert response.status_code == 503
        assert "private-sentinel" not in response.text


def test_populated_upgrade_backup_restore(tmp_path):
    folder = tmp_path / "original"
    env = {**os.environ, "ECHO_DATA": str(folder)}
    code = """
from alembic import command
from alembic.config import Config
from sqlalchemy import text
from backend.db import engine
config = Config('alembic.ini')
command.upgrade(config, '0001')
with engine.begin() as conn:
    conn.execute(text("INSERT INTO projects(id,created_at,title,original_text,version,updated_at) VALUES ('upgrade-fixture','2020','Grüße','ÄÖÜ ß',1,'2020')"))
command.upgrade(config, 'head')
command.check(config)
with engine.connect() as conn:
    assert conn.exec_driver_sql('PRAGMA integrity_check').scalar() == 'ok'
    assert not conn.exec_driver_sql('PRAGMA foreign_key_check').all()
    assert conn.exec_driver_sql("SELECT original_text FROM projects").scalar() == 'ÄÖÜ ß'
engine.dispose()
"""
    subprocess.run(
        [sys.executable, "-c", code],
        env=env,
        check=True,
        capture_output=True,
        timeout=60,
    )
    restored = tmp_path / "restored"
    shutil.copytree(folder, restored)
    env["ECHO_DATA"] = str(restored)
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "from backend.db import engine\nwith engine.connect() as c:\n assert c.exec_driver_sql('PRAGMA integrity_check').scalar() == 'ok'\n assert c.exec_driver_sql('SELECT original_text FROM projects').scalar() == 'ÄÖÜ ß'",
        ],
        check=False,
        env=env,
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr


def test_corrupt_database_launcher_preserves_file(tmp_path):
    folder = tmp_path / "corrupt"
    database = folder / "db/echo.sqlite3"
    database.parent.mkdir(parents=True)
    database.write_bytes(b"corrupt database fixture")
    result = subprocess.run(
        [sys.executable, "-c", "from backend.launch import main; main(port=0)"],
        check=False,
        env={**os.environ, "ECHO_DATA": str(folder), "ECHOSPEAK_CHECK_ONLY": "1"},
        capture_output=True,
        timeout=30,
    )
    assert result.returncode != 0
    assert database.read_bytes() == b"corrupt database fixture"
    assert b"Database startup failed" in result.stderr


def test_cancelled_batch_marks_interrupted(monkeypatch):
    from backend.clips import Batch, execute, queue
    from backend.db import Job, Session
    from backend.editor import ImportText, analyze
    from backend.tts import Capabilities

    doc = analyze(ImportText(text="Hallo!"))
    req = Batch(
        version=1, providerId="fixture", voiceId="one", synthesisRate=1, format="wav"
    )
    job, ids = queue(doc.id, req)

    class Provider:
        async def get_capabilities(self):
            return Capabilities(
                formats=["wav"], maxChars=20000, revision="test", synthesisRate=None
            )

        async def generate_audio(self, req):
            raise asyncio.CancelledError()

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(execute(job.id, ids, req, Provider()))
    with Session() as session:
        assert session.get(Job, job.id).error_code == "INTERRUPTED"


def test_failed_regeneration_keeps_previous_audio():
    import io
    import wave

    from backend.clips import Batch, execute, queue
    from backend.editor import ImportText, analyze, read
    from backend.tts import Capabilities

    class Provider:
        failing = False

        async def get_capabilities(self):
            return Capabilities(
                formats=["wav"], maxChars=20000, revision="test", synthesisRate=None
            )

        async def generate_audio(self, req):
            if self.failing:
                raise SpeechError("TIMEOUT")
            buf = io.BytesIO()
            with wave.open(buf, "wb") as stream:
                stream.setparams((1, 2, 24000, 0, "NONE", ""))
                stream.writeframes(b"\x11\x01" * 2400)
            return buf.getvalue()

    provider = Provider()
    doc = analyze(ImportText(text="Hallo!"))
    req = Batch(
        version=1,
        providerId="fixture",
        voiceId="one",
        synthesisRate=1,
        format="wav",
        force=True,
    )
    job, ids = queue(doc.id, req)
    asyncio.run(execute(job.id, ids, req, provider))
    previous = read(doc.id).sentences[0].audio
    assert previous.state == "ready"
    provider.failing = True
    job, ids = queue(doc.id, req)
    asyncio.run(execute(job.id, ids, req, provider))
    restored = read(doc.id).sentences[0].audio
    assert restored.state == "ready" and restored.assetId == previous.assetId
    assert "timed out" in restored.error
