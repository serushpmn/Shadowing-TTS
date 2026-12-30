"""Isolated browser fixture server. Never loads a model or user data."""

import io
import os
import sys
import tempfile
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main():
    with tempfile.TemporaryDirectory(prefix="echospeak-qa-") as folder:
        os.environ["ECHO_DATA"] = folder
        os.environ["ECHO_ENGINE_MODE"] = "external"
        import uvicorn
        from alembic import command
        from alembic.config import Config

        command.upgrade(Config("alembic.ini"), "head")
        from backend.main import app
        from backend.speech_api import registry
        from backend.tts import Capabilities, Language, Rate, Voice

        class Fixture:
            label = "QA fixture (simulated)"

            async def health_check(self):
                return True

            async def get_capabilities(self):
                return Capabilities(
                    formats=["wav"],
                    maxChars=20000,
                    revision="qa-only",
                    synthesisRate=Rate(min=0.5, max=2, step=0.05),
                )

            async def list_languages(self):
                return [Language(tag="de-DE", label="German")]

            async def list_voices(self, language):
                return [Voice(id="fixture", label="Fixture", language="de-DE")]

            async def generate_audio(self, req):
                buf = io.BytesIO()
                with wave.open(buf, "wb") as stream:
                    stream.setparams((1, 2, 24000, 0, "NONE", ""))
                    stream.writeframes(b"\x11\x01" * 7200)
                return buf.getvalue()

        class AlternativeFixture(Fixture):
            label = "Piper (simulated)"

            async def list_voices(self, language):
                return [
                    Voice(
                        id="piper-fixture",
                        label="Thorsten (simulated)",
                        language="de-DE",
                    )
                ]

        registry.providers = {"local": Fixture(), "piper": AlternativeFixture()}
        uvicorn.run(app, host="127.0.0.1", port=8011, access_log=False)


if __name__ == "__main__":
    main()
