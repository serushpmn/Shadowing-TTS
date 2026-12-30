import os
import tempfile

from alembic import command
from alembic.config import Config

folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ["ECHO_DATA"] = folder.name
command.upgrade(Config("alembic.ini"), "head")
