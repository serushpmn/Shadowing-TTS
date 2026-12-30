import hashlib
import math
import shutil
import subprocess
from contextlib import contextmanager
from hashlib import sha256
from uuid import uuid4

import imageio_ffmpeg
from sqlalchemy import select

from .db import Asset, Preferences, Session
from .editor import active, load
from .recordings import asset_path
from .storage import valid
from .tts import SpeechError


def practice_pause_frames(text, frames, bulk):
    if bulk.pauseMode == "manual":
        return round(bulk.manualPauseSeconds * 24000)
    estimate = max(len(text.strip().split()) / 2.5, len(text.strip()) / 14)
    seconds = min(120, max(2, frames / 24000 / bulk.playbackRate, estimate) + 0.5)
    return math.floor(seconds * 10 + 0.5) * 2400


def write_silence(stream, frames):
    block = bytes(65536)
    remaining = frames * 2
    while remaining:
        size = min(len(block), remaining)
        stream.write(block[:size])
        remaining -= size


@contextmanager
def staging(pid):
    path = asset_path(pid, str(uuid4()), "wav").with_suffix(".part")
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x+b") as stream:
            yield stream
    finally:
        path.unlink(missing_ok=True)


def transcode(source, output, source_format, target_format, rate=1):
    raw = ["-ar", "24000", "-ac", "1"] if source_format == "s16le" else []
    codec = ["-codec:a", "libmp3lame", "-b:a", "128k"] if target_format == "mp3" else []
    try:
        subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-v",
                "error",
                "-xerror",
                "-protocol_whitelist",
                "pipe",
                "-f",
                source_format,
                *raw,
                "-i",
                "pipe:0",
                *(["-af", f"atempo={rate}"] if rate != 1 else []),
                "-t",
                "1801",
                "-ar",
                "24000",
                "-ac",
                "1",
                *codec,
                "-f",
                target_format,
                "pipe:1",
            ],
            stdin=source,
            stdout=output,
            stderr=subprocess.DEVNULL,
            timeout=90,
            check=True,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        raise SpeechError("AUDIO") from exc


def convert(data, source, output):
    args = ["-ar", "24000", "-ac", "1"] if source == "s16le" else []
    codec = ["-codec:a", "libmp3lame", "-b:a", "128k"] if output == "mp3" else []
    try:
        return subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-v",
                "error",
                "-xerror",
                "-protocol_whitelist",
                "pipe",
                "-f",
                source,
                *args,
                "-i",
                "pipe:0",
                "-t",
                "1801",
                "-ar",
                "24000",
                "-ac",
                "1",
                *codec,
                "-f",
                output,
                "pipe:1",
            ],
            input=data,
            capture_output=True,
            check=True,
            timeout=90,
        ).stdout
    except (subprocess.SubprocessError, OSError) as exc:
        raise SpeechError("AUDIO") from exc


def export(pid, version, fmt, gap, sid, bulk=None):
    with Session() as s:
        p, _, rows = load(s, pid)
        if p.version != version:
            raise SpeechError("STALE", 409)
        if active(s, p.id):
            raise SpeechError("BUSY", 409)
        if bulk:
            preferences = s.scalar(select(Preferences).filter_by(project_id=p.id))
            if (
                sid
                or not preferences
                or (preferences.options or {}).get("inputMode") != "lines"
            ):
                raise SpeechError("EDIT", 422)
        if sid:
            rows = [r for r in rows if r.stable_id == str(sid)]
            if not rows:
                raise SpeechError("MISSING", 404)
        assets = []
        for row in rows:
            a = (
                s.get(Asset, row.audio["assetId"])
                if row.audio and row.audio.get("assetId")
                else None
            )
            if (
                not a
                or a.project_id != p.id
                or a.status != "ready"
                or not valid(a, True)
            ):
                raise SpeechError("INCOMPLETE", 409)
            assets.append(a)
        identity = (fmt, gap, [a.id for a in assets])
        if bulk:
            identity += (
                bulk.model_dump(),
                "practice-before-line-2",
                [row.text for row in rows],
            )
        key = sha256(repr(identity).encode()).hexdigest()
        hit = s.scalar(
            select(Asset).filter_by(project_id=p.id, kind="export", fingerprint=key)
        )
        if hit and valid(hit, True):
            return hit.id
    pauses = (
        [
            practice_pause_frames(row.text, a.frames, bulk)
            for row, a in zip(rows, assets)
        ]
        if bulk
        else []
    )
    lengths = [round(a.frames / bulk.playbackRate) for a in assets] if bulk else []
    total = (
        sum(length * bulk.repetitions for length in lengths)
        + sum(pause * (bulk.repetitions - 1) for pause in pauses)
        + sum(pauses[:-1])
        + round(bulk.linePauseSeconds * 24000) * (len(assets) - 1)
        if bulk
        else sum(a.frames for a in assets) + 24 * gap * (len(assets) - 1)
    )
    if total > 43200000:
        raise SpeechError("EXPORT_LIMIT", 422)
    expected = 2 * total
    # PCM, encoded staging and publication copy coexist until commit.
    from .db import root

    if shutil.disk_usage(root).free < expected * 3 + 1048576:
        raise SpeechError("STORAGE", 507)
    with staging(str(pid)) as pcm, staging(str(pid)) as encoded:
        for i, a in enumerate(assets):
            if bulk:
                # Decode and change tempo once per line, then reuse bounded PCM.
                with staging(str(pid)) as unit:
                    with asset_path(a.project_id, a.id, a.format).open("rb") as source:
                        transcode(source, unit, a.format, "s16le", bulk.playbackRate)
                    for repetition in range(bulk.repetitions):
                        unit.seek(0)
                        remaining = lengths[i] * 2
                        while remaining:
                            block = unit.read(min(65536, remaining))
                            if not block:
                                write_silence(pcm, remaining // 2)
                                break
                            pcm.write(block)
                            remaining -= len(block)
                        if repetition < bulk.repetitions - 1:
                            write_silence(pcm, pauses[i])
                    if i < len(assets) - 1:
                        write_silence(
                            pcm, pauses[i] + round(bulk.linePauseSeconds * 24000)
                        )
                continue
            if i:
                pcm.write(bytes(48 * gap))
            pcm.flush()
            with asset_path(a.project_id, a.id, a.format).open("rb") as source:
                transcode(source, pcm, a.format, "s16le")
            pcm.seek(0, 2)
            if pcm.tell() > 86400000:
                raise SpeechError("LIMIT", 422)
        frames = pcm.tell() // 2
        pcm.seek(0)
        if fmt == "wav":
            import wave

            # Seekable output writes an exact WAV length, unlike a pipe header.
            with wave.open(encoded, "wb") as wav:
                wav.setparams((1, 2, 24000, frames, "NONE", ""))
                while block := pcm.read(65536):
                    wav.writeframesraw(block)
        else:
            transcode(pcm, encoded, "s16le", "mp3")
        encoded.flush()
        size = encoded.seek(0, 2)
        encoded.seek(0)
        digest = hashlib.file_digest(encoded, "sha256").hexdigest()
        encoded.seek(0)
        aid = str(uuid4())
        with Session.begin() as s:
            p, _, latest = load(s, pid, version)
            current = [
                (r.audio or {}).get("assetId")
                for r in latest
                if not sid or r.stable_id == str(sid)
            ]
            if current != [a.id for a in assets] or active(s, p.id):
                raise SpeechError("STALE", 409)
            path = asset_path(p.id, aid, fmt)
            tmp = path.with_suffix(".part")
            try:
                with tmp.open("xb") as target:
                    shutil.copyfileobj(encoded, target, 65536)
                    target.flush()
                tmp.replace(path)
                s.add(
                    Asset(
                        id=aid,
                        project_id=p.id,
                        kind="export",
                        fingerprint=key,
                        format=fmt,
                        frames=frames,
                        bytes=size,
                        checksum=digest,
                    )
                )
            finally:
                tmp.unlink(missing_ok=True)
        return aid
