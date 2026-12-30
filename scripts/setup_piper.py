"""Install the optional German Piper engine without touching app/Kokoro packages."""

import hashlib
import subprocess
import sys
from pathlib import Path

import httpx

PROJECT = Path(__file__).resolve().parent.parent
FOLDER = PROJECT / "data/piper"
REVISION = "f452178c9105bdcbd662c219756dc3a177b4f6d5"
FILES = {
    "de_DE-thorsten_cc0-medium.onnx": "3fb6d89734bba7b995e398955722a1aae8ccd237bf64ed67f5256f79300fb62f",
    "de_DE-thorsten_cc0-medium.onnx.json": "d5909431612ff35daa899ed89c26fffa0de037a64559a9e4aecd80c7fddb9c41",
}


def main():
    FOLDER.mkdir(parents=True, exist_ok=True)
    python = FOLDER / (
        "env312/Scripts/python.exe" if sys.platform == "win32" else "env312/bin/python"
    )
    if not python.is_file():
        # ONNX Runtime has no wheel for the application's Python 3.15 runtime.
        command = ["py", "-3.12"] if sys.platform == "win32" else ["python3.12"]
        subprocess.run([*command, "-m", "venv", str(FOLDER / "env312")], check=True)
    subprocess.run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "piper-tts==1.9.3",
            "fastapi==0.170.2",
            "uvicorn==0.58.0",
        ],
        check=True,
    )
    with httpx.Client(follow_redirects=True, timeout=300, trust_env=False) as client:
        for name, checksum in FILES.items():
            path = FOLDER / name
            if (
                path.is_file()
                and hashlib.sha256(path.read_bytes()).hexdigest() == checksum
            ):
                continue
            url = f"https://huggingface.co/Thorsten-Voice/Piper-Thorsten-CC0/resolve/{REVISION}/onnx/{name}"
            temp = path.with_suffix(path.suffix + ".download")
            try:
                with client.stream("GET", url) as response, temp.open("wb") as stream:
                    response.raise_for_status()
                    size = 0
                    for block in response.iter_bytes():
                        size += len(block)
                        if size > 100_000_000:
                            raise RuntimeError("Unexpected Piper download size")
                        stream.write(block)
                if hashlib.sha256(temp.read_bytes()).hexdigest() != checksum:
                    raise RuntimeError("Piper download checksum mismatch")
                temp.replace(path)
            finally:
                temp.unlink(missing_ok=True)
        # Preserve upstream provenance/license beside the installed weights.
        card = client.get(
            f"https://huggingface.co/Thorsten-Voice/Piper-Thorsten-CC0/raw/{REVISION}/README.md"
        )
        card.raise_for_status()
        (FOLDER / "MODEL_CARD.md").write_text(card.text, encoding="utf-8")
    subprocess.run(
        [
            str(python),
            "-c",
            "from piper_tts import PiperVoice; import sys; PiperVoice.load(sys.argv[1])",
            str(FOLDER / next(iter(FILES))),
        ],
        check=True,
    )
    (FOLDER / "ready").write_text(REVISION, encoding="ascii")
    print("Piper/Thorsten installed. Restart EchoSpeak to enable the Engine selector.")


if __name__ == "__main__":
    main()
