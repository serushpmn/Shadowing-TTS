"""One process owns a data volume; file publishers share this gate."""

from contextlib import contextmanager
from threading import RLock

from .tts import SpeechError

files = RLock()


@contextmanager
def file_operation():
    if not files.acquire(blocking=False):
        raise SpeechError("BUSY", 409)
    try:
        yield
    finally:
        files.release()
