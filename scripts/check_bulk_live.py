"""Opt-in real-provider bulk check; temporary projects, no managed engine startup."""

import json
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))


def main():
    os.chdir(PROJECT)
    with tempfile.TemporaryDirectory(
        prefix="echo-bulk-live-", ignore_cleanup_errors=True
    ) as folder:
        os.environ["ECHO_DATA"] = folder
        from alembic import command
        from alembic.config import Config
        from fastapi.testclient import TestClient

        command.upgrade(Config("alembic.ini"), "head")
        from backend.db import engine
        from backend.exports import convert
        from backend.main import app
        from backend.speech_api import registry

        try:
            with TestClient(app, base_url="http://127.0.0.1/api/v1/") as client:
                voices = client.get("providers/local/voices?language=de-DE")
                voices.raise_for_status()
                available = voices.json()["items"]
                if not available:
                    raise RuntimeError(
                        "Start a real local German speech service before running this check."
                    )
                voice = available[0]
                token = client.get("session").json()["csrfToken"]
                client.headers["X-CSRF-Token"] = token
                provider = registry.get("local")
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
                        "text": "Guten Morgen!\n\nGrüße aus Köln!\nGuten Morgen!",
                        "splitMode": "lines",
                    },
                )
                response.raise_for_status()
                doc = response.json()
                path = "projects/" + doc["id"]
                response = client.patch(
                    path,
                    json={
                        "bulk": {
                            "repetitions": 3,
                            "pauseMode": "manual",
                            "manualPauseSeconds": 5,
                            "linePauseSeconds": 1,
                            "playbackRate": 1,
                        }
                    },
                )
                response.raise_for_status()
                results = []
                for _ in range(2):
                    response = client.post(
                        path + "/generations",
                        json={
                            "version": doc["version"],
                            "providerId": "local",
                            "voiceId": voice["id"],
                            "synthesisRate": 1,
                            "format": "wav",
                            "force": False,
                        },
                    )
                    response.raise_for_status()
                    info = client.get("jobs/" + response.json()["id"]).json()
                    if info["state"] != "succeeded":
                        raise RuntimeError(
                            "Real generation failed: " + str(info.get("code"))
                        )
                    results.append(calls)
                saved = client.get(path + "/sentences").json()
                asset_ids = [line["audio"]["assetId"] for line in saved["sentences"]]
                if (
                    len(saved["sentences"]) != 3
                    or results != [2, 2]
                    or asset_ids[0] != asset_ids[2]
                ):
                    raise RuntimeError("Bulk audio reuse check failed")
                sizes = []
                for aid in sorted(set(asset_ids)):
                    response = client.get("assets/" + aid)
                    response.raise_for_status()
                    if not response.content.startswith(b"RIFF"):
                        raise RuntimeError("Expected real WAV audio")
                    sizes.append(len(response.content))
                if saved["options"]["bulk"]["repetitions"] != 3:
                    raise RuntimeError("Bulk settings were not persisted")
                response = client.post(
                    path + "/exports",
                    json={
                        "version": saved["version"],
                        "format": "mp3",
                        "gapMs": 0,
                        "bulk": saved["options"]["bulk"],
                    },
                )
                response.raise_for_status()
                mp3 = client.get("assets/" + response.json()["assetId"])
                mp3.raise_for_status()
                decoded_frames = len(convert(mp3.content, "mp3", "s16le")) // 2
                expected_frames = (
                    round(
                        sum(line["audio"]["durationMs"] for line in saved["sentences"])
                        * 24
                        * 3
                    )
                    + 42 * 24000
                )
                if abs(decoded_frames - expected_frames) > 2400 or calls != 2:
                    raise RuntimeError("Real practice MP3 timing or reuse check failed")
                report = {
                    "checkedAt": datetime.now(UTC).isoformat(),
                    "provider": provider.label,
                    "voice": voice["label"],
                    "audioUnits": 3,
                    "uniqueTexts": 2,
                    "inferenceCallsAfterFirstBatch": results[0],
                    "inferenceCallsAfterSecondBatch": results[1],
                    "uniqueAssets": len(set(asset_ids)),
                    "wavBytes": sizes,
                    "settingsPersisted": True,
                    "practiceMp3Bytes": len(mp3.content),
                    "practiceMp3DecodedSeconds": decoded_frames / 24000,
                    "practiceMp3ExpectedSeconds": expected_frames / 24000,
                    "practiceMp3ReusedAudio": calls == 2,
                    "result": "passed",
                    "scope": "Real existing engine; temporary projects; no browser timing or quality assessment.",
                }
                (PROJECT / "docs/bulk-live-check.json").write_text(
                    json.dumps(report, indent=2) + "\n", encoding="utf-8"
                )
                print(json.dumps(report, indent=2))
        finally:
            engine.dispose()


if __name__ == "__main__":
    main()
