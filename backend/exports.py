import subprocess
from hashlib import sha256
from uuid import uuid4

import imageio_ffmpeg
from sqlalchemy import select

from .db import Asset, Session
from .editor import active, load
from .recordings import asset_path
from .storage import valid
from .tts import SpeechError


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


def export(pid, version, fmt, gap, sid):
    with Session() as s:
        p, _, rows = load(s, pid)
        if p.version != version:
            raise SpeechError("STALE", 409)
        if active(s, p.id):
            raise SpeechError("BUSY", 409)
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
        key = sha256(repr((fmt, gap, [a.id for a in assets])).encode()).hexdigest()
        hit = s.scalar(
            select(Asset).filter_by(project_id=p.id, kind="export", fingerprint=key)
        )
        if hit and valid(hit, True):
            return hit.id
    if sum(a.frames for a in assets) + 24 * gap * (len(assets) - 1) > 43200000:
        raise SpeechError("LIMIT", 422)
    pcm = bytearray()
    for i, a in enumerate(assets):
        if i:
            pcm.extend(bytes(48 * gap))
        pcm.extend(
            convert(
                asset_path(a.project_id, a.id, a.format).read_bytes(), a.format, "s16le"
            )
        )
        if len(pcm) > 86400000:
            raise SpeechError("LIMIT", 422)
    if fmt == "wav":
        import io
        import wave

        buf = io.BytesIO()
        with wave.open(buf, "wb") as wav:
            wav.setparams((1, 2, 24000, 0, "NONE", ""))
            wav.writeframes(pcm)
        data = buf.getvalue()
    else:
        data = convert(bytes(pcm), "s16le", "mp3")
    aid = str(uuid4())
    with Session.begin() as s:
        p, _, latest = load(s, pid, version)
        current = [
            (r.audio or {}).get("assetId")
            for r in latest
            if not sid or r.stable_id == str(sid)
        ]
        if current != [a.id for a in assets]:
            raise SpeechError("STALE", 409)
        path = asset_path(p.id, aid, fmt)
        tmp = path.with_suffix(".part")
        with tmp.open("xb") as f:
            f.write(data)
        tmp.replace(path)
        s.add(
            Asset(
                id=aid,
                project_id=p.id,
                kind="export",
                fingerprint=key,
                format=fmt,
                frames=len(pcm) // 2,
                bytes=len(data),
                checksum=sha256(data).hexdigest(),
            )
        )
    return aid
