"""Opt-in real-engine QA with temporary data and explicit resource measurements.

Run with the application Python. Optional psutil lives in .qa-tools, never
in the application requirements. --live also runs all existing live E2E tests.
"""

import argparse
import asyncio
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT))
sys.path.append(str(PROJECT / ".qa-tools/Lib/site-packages"))


async def probe(folder, live):
    import httpx
    import psutil
    import uvicorn
    from alembic import command
    from alembic.config import Config

    from backend.config import settings
    from backend.local_engine import OwnedEngine, ensure_engine

    owned = OwnedEngine()
    peaks = {"apiRssBytes": 0, "engineRssBytes": 0}
    running = True

    def engine_tree():
        if not owned.process:
            return []
        try:
            process = psutil.Process(owned.process.pid)
            return [process, *process.children(recursive=True)]
        except psutil.NoSuchProcess:
            return []

    def engine_cpu():
        return sum(sum(process.cpu_times()[:2]) for process in engine_tree())

    async def monitor():
        while running:
            peaks["apiRssBytes"] = max(
                peaks["apiRssBytes"], psutil.Process().memory_info().rss
            )
            if owned.process:
                try:
                    peaks["engineRssBytes"] = max(
                        peaks["engineRssBytes"],
                        sum(process.memory_info().rss for process in engine_tree()),
                    )
                except psutil.NoSuchProcess:
                    pass
            await asyncio.sleep(0.1)

    watcher = asyncio.create_task(monitor())
    server = None
    task = None
    report = {
        "platform": platform.platform(),
        "python": platform.python_version(),
        "logicalCpus": psutil.cpu_count(),
        "ramBytes": psutil.virtual_memory().total,
        "cpuThreads": settings.cpu_threads,
        "sampleIntervalSeconds": 0.1,
        "scope": "Temporary data; real native CPU engine. No listening-quality assessment.",
        "generations": [],
    }
    try:
        started = time.perf_counter()
        await ensure_engine(str(settings.engine), owned)
        report["engineReadinessSeconds"] = round(time.perf_counter() - started, 3)
        report["ownedEngine"] = owned.process is not None
        cpu_before = engine_cpu() if owned.process else None
        command.upgrade(Config("alembic.ini"), "head")
        from backend.db import Asset, Session
        from backend.main import app

        server = uvicorn.Server(
            uvicorn.Config(
                app, host="127.0.0.1", port=8000, access_log=False, log_level="warning"
            )
        )
        task = asyncio.create_task(server.serve())
        started = time.perf_counter()
        while not server.started:
            if task.done():
                await task
                raise RuntimeError("QA server failed")
            await asyncio.sleep(0.05)
        report["apiReadySeconds"] = round(time.perf_counter() - started, 3)
        async with httpx.AsyncClient(
            base_url="http://127.0.0.1:8000/api/v1/", trust_env=False, timeout=180
        ) as client:

            async def write(path, data):
                from uuid import uuid4

                token = (await client.get("session")).json()["csrfToken"]
                response = await client.post(
                    path,
                    json=data,
                    headers={"X-CSRF-Token": token, "Idempotency-Key": str(uuid4())},
                )
                response.raise_for_status()
                return response.json()

            voices_response = await client.get("providers/local/voices?language=de-DE")
            voices_response.raise_for_status()
            voices = voices_response.json()["items"]
            if not voices:
                raise RuntimeError("No German voice available")
            report["voices"] = [v["label"] for v in voices]
            wall_started = time.perf_counter()
            for voice in voices:
                for repetition in range(2):
                    text = "Guten Morgen! Heute üben wir deutsche Sätze mit klaren Pausen. Grüße aus Köln."
                    started = time.perf_counter()
                    job = await write(
                        "generations",
                        {
                            "text": text,
                            "language": "de-DE",
                            "providerId": "local",
                            "voiceId": voice["id"],
                            "synthesisRate": 1,
                            "format": "wav",
                        },
                    )
                    while job["state"] in ("queued", "running"):
                        await asyncio.sleep(0.2)
                        job = (await client.get("jobs/" + job["id"])).json()
                    elapsed = time.perf_counter() - started
                    if job["state"] != "succeeded":
                        raise RuntimeError("Generation failed: " + str(job.get("code")))
                    with Session() as session:
                        asset = session.get(Asset, job["assetId"])
                        duration = asset.frames / asset.sample_rate
                    report["generations"].append(
                        {
                            "voice": voice["label"],
                            "repetition": repetition + 1,
                            "chars": len(text),
                            "wallSeconds": round(elapsed, 3),
                            "audioSeconds": round(duration, 3),
                            "realTimeFactor": round(elapsed / duration, 3),
                        }
                    )
                    print(
                        "Measured "
                        + voice["label"]
                        + " repetition "
                        + str(repetition + 1),
                        flush=True,
                    )
            report["generationWallSeconds"] = round(
                time.perf_counter() - wall_started, 3
            )
            report["engineCpuSeconds"] = (
                round(engine_cpu() - cpu_before, 3) if owned.process else None
            )
            report["engineCpuPercentOneCore"] = (
                round(
                    100 * report["engineCpuSeconds"] / report["generationWallSeconds"],
                    1,
                )
                if owned.process
                else None
            )
            phrase = (
                "Dies ist ein längerer deutscher Beispielsatz für die tägliche Übung. "
            )
            text = (phrase * 400)[:20000]
            started = time.perf_counter()
            doc = await write("projects/analyze", {"text": text})
            report["largeInput"] = {
                "chars": len(text),
                "sentences": len(doc["sentences"]),
                "analyzeSeconds": round(time.perf_counter() - started, 3),
            }
            started = time.perf_counter()
            for _ in range(100):
                (
                    await client.get("projects/" + doc["id"] + "/sentences")
                ).raise_for_status()
            report["reopen100Seconds"] = round(time.perf_counter() - started, 3)
            report["stagingFilesAfterGeneration"] = len(
                list(Path(folder).rglob("*.part"))
            )
            report["diskBytesAfterGeneration"] = sum(
                p.stat().st_size for p in Path(folder).rglob("*") if p.is_file()
            )
        report["benchmarkPeaks"] = dict(peaks)
        if live:
            result = await asyncio.to_thread(
                subprocess.run,
                [
                    str(PROJECT / "node_modules/.bin/playwright.cmd"),
                    "test",
                    "--project=live",
                ],
                env={**os.environ, "ECHO_TEST_URL": "http://127.0.0.1:8000"},
                check=False,
                timeout=1200,
            )
            report["livePlaywrightExitCode"] = result.returncode
        return report
    finally:
        if server:
            server.should_exit = True
        if task:
            await task
        await owned.close()
        running = False
        await watcher


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--live", action="store_true")
    options = args.parse_args()
    os.chdir(PROJECT)
    with tempfile.TemporaryDirectory(
        prefix="echospeak-live-", ignore_cleanup_errors=True
    ) as folder:
        os.environ["ECHO_DATA"] = folder
        result = asyncio.run(probe(folder, options.live))
        (PROJECT / "docs/phase6-measurements.json").write_text(
            json.dumps(result, indent=2), encoding="utf-8"
        )
        print(json.dumps(result, indent=2), flush=True)
