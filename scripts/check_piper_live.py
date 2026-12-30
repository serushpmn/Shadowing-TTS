"""Opt-in real German provider/API/export check with temporary project data."""

import asyncio
import json
import os
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))


async def check():
    from backend.local_engine import OwnedEngine
    from backend.piper_engine import ensure_piper

    owned = OwnedEngine()
    try:
        await ensure_piper(owned)
        from fastapi.testclient import TestClient

        from backend.exports import convert
        from backend.main import app
        from backend.speech_api import registry

        with TestClient(app, base_url="http://127.0.0.1/api/v1/") as client:
            client.headers["X-CSRF-Token"] = client.get("session").json()["csrfToken"]
            response = client.get("providers/piper/voices?language=de-DE")
            response.raise_for_status()
            voice = response.json()["items"][0]
            caps = client.get("providers/piper/health").json()["capabilities"]
            provider = registry.get("piper")
            original = provider.generate_audio
            calls = 0

            async def counted(req):
                nonlocal calls
                calls += 1
                return await original(req)

            provider.generate_audio = counted
            response = client.post(
                "projects/analyze",
                json={
                    "text": "Guten Morgen!\nGrüße aus Köln!\nGuten Morgen!",
                    "splitMode": "lines",
                },
            )
            response.raise_for_status()
            doc = response.json()
            path = "projects/" + doc["id"]
            settings = {
                "repetitions": 2,
                "pauseMode": "manual",
                "manualPauseSeconds": 1,
                "linePauseSeconds": 0.5,
                "playbackRate": 0.8,
            }
            client.patch(path, json={"bulk": settings}).raise_for_status()
            request = {
                "version": doc["version"],
                "providerId": "piper",
                "voiceId": voice["id"],
                "synthesisRate": 1,
                "format": "wav",
            }
            start = time.monotonic()
            for _ in range(2):
                response = client.post(path + "/generations", json=request)
                response.raise_for_status()
                job = client.get("jobs/" + response.json()["id"]).json()
                if job["state"] != "succeeded":
                    raise RuntimeError(
                        "Piper generation failed: " + str(job.get("code"))
                    )
            elapsed = time.monotonic() - start
            saved = client.get(path + "/sentences").json()
            ids = [row["audio"]["assetId"] for row in saved["sentences"]]
            if calls != 2 or ids[0] != ids[2]:
                raise RuntimeError("Piper clip reuse check failed")
            response = client.post(
                path + "/exports",
                json={
                    "version": doc["version"],
                    "format": "mp3",
                    "gapMs": 0,
                    "bulk": settings,
                },
            )
            response.raise_for_status()
            mp3 = client.get("assets/" + response.json()["assetId"] + "?download=true")
            mp3.raise_for_status()
            seconds = len(convert(mp3.content, "mp3", "s16le")) / 48000
            # Also exercise a direct MP3 recording through the same job/storage API.
            response = client.post(
                "generations",
                json={
                    "text": "Wie geht es dir heute?",
                    "language": "de-DE",
                    "providerId": "piper",
                    "voiceId": voice["id"],
                    "format": "mp3",
                    "synthesisRate": 1.2,
                },
                headers={"Idempotency-Key": str(uuid4())},
            )
            response.raise_for_status()
            recording = client.get("jobs/" + response.json()["id"]).json()
            if recording["state"] != "succeeded":
                raise RuntimeError("Piper MP3 recording failed")
            if not convert(
                client.get("assets/" + recording["assetId"]).content, "mp3", "s16le"
            ):
                raise RuntimeError("Piper MP3 decoding failed")
            report = {
                "checkedAt": datetime.now(UTC).isoformat(),
                "result": "passed",
                "provider": provider.label,
                "voice": voice["label"],
                "revision": caps["revision"],
                "audioUnits": 3,
                "uniqueTexts": 2,
                "inferenceCallsForTwoBatches": 2,
                "uniqueAssets": len(set(ids)),
                "twoBatchesSeconds": round(elapsed, 3),
                "practiceMp3Bytes": len(mp3.content),
                "practiceMp3DecodedSeconds": seconds,
                "directMp3Recording": "passed",
                "kokoroStillRegistered": "local" in registry.providers,
                "scope": "Real Piper/Thorsten; temporary project data; no listening quality ranking.",
            }
            (PROJECT / "docs/piper-live-check.json").write_text(
                json.dumps(report, indent=2) + "\n", encoding="utf-8"
            )
            print(json.dumps(report, indent=2))
    finally:
        await owned.close()


def main():
    os.chdir(PROJECT)
    with tempfile.TemporaryDirectory(
        prefix="echo-piper-check-", ignore_cleanup_errors=True
    ) as folder:
        os.environ["ECHO_DATA"] = folder
        from alembic import command
        from alembic.config import Config

        command.upgrade(Config("alembic.ini"), "head")
        try:
            asyncio.run(check())
        finally:
            from backend.db import engine

            engine.dispose()


if __name__ == "__main__":
    main()
