from uuid import UUID

from sqlalchemy import select, text

from .db import Asset, Job, Sentence, Session, root
from .operations import file_operation
from .recordings import asset_path, recover
from .tts import SpeechError


def valid(asset, verify=False):
    path = asset_path(asset.project_id, asset.id, asset.format)
    try:
        if not path.is_file() or path.stat().st_size != asset.bytes:
            return False
        if verify:
            with path.open("rb") as f:
                import hashlib

                return hashlib.file_digest(f, "sha256").hexdigest() == asset.checksum
        return True
    except OSError:
        return False


def audio_info(s, pid, row):
    info = row.audio
    if not info or info.get("state") != "ready":
        return info
    asset = s.get(Asset, info.get("assetId"))
    if (
        not asset
        or asset.project_id != pid
        or asset.status != "ready"
        or not valid(asset)
    ):
        return {
            **info,
            "assetId": None,
            "durationMs": None,
            "state": "missing",
            "error": "Audio missing. Regenerate this sentence.",
        }
    return info


def managed():
    folder = root / "projects"
    if folder.resolve() != folder:
        return
    for path in folder.glob("*/audio/*"):
        try:
            if (
                path.suffix not in (".wav", ".mp3", ".part")
                or not path.is_file()
                or path.resolve() != path
            ):
                continue
            if (
                str(UUID(path.stem)) != path.stem
                or str(UUID(path.parent.parent.name)) != path.parent.parent.name
            ):
                continue
            yield path
        except (ValueError, OSError):
            continue


def usage():
    files = list(managed())
    db = root / "db" / "echo.sqlite3"
    return {
        "audioBytes": sum(f.stat().st_size for f in files if f.exists()),
        "databaseBytes": sum(
            f.stat().st_size for f in db.parent.glob("echo.sqlite3*") if f.is_file()
        ),
        "files": len(files),
        "location": "ECHO_DATA",
        "database": "db/echo.sqlite3",
        "audio": "projects/<project>/audio",
    }


def cleanup():
    with file_operation():
        return _cleanup()


def _cleanup():
    recover()
    count = 0
    with Session.begin() as s:
        s.execute(text("BEGIN IMMEDIATE"))
        if s.scalar(select(Job.id).where(Job.state.in_(["running", "queued"]))):
            raise SpeechError("BUSY", 409)
        protected = set(s.scalars(select(Asset.id)))
        for info in s.scalars(select(Sentence.audio)):
            if info:
                protected.add(info.get("assetId"))
        for f in managed():
            if f.stem not in protected:
                f.unlink(missing_ok=True)
                count += 1
    return {"removed": count}
