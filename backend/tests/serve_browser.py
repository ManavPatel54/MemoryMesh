"""Serve a disposable API for the browser suite or a manual walkthrough."""

from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn

from app.config import Settings
from app.main import create_app


if __name__ == "__main__":
    with TemporaryDirectory(prefix="memorymesh-browser-") as directory:
        path = (Path(directory) / "verification.sqlite").as_posix()
        app = create_app(Settings(f"sqlite:///{path}", ("http://127.0.0.1:5174",), ai_mode="mock"))
        uvicorn.run(app, host="127.0.0.1", port=8101)
