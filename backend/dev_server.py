"""Development API entry; shares the release data-volume ownership lock."""

import uvicorn
from alembic import command
from alembic.config import Config

from .launch import instance_lock

if __name__ == "__main__":
    with instance_lock():
        command.upgrade(Config("alembic.ini"), "head")
        uvicorn.run(
            "backend.main:app",
            host="127.0.0.1",
            port=8000,
            access_log=False,
            timeout_graceful_shutdown=15,
        )
