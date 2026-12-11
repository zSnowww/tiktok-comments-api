"""Punto de entrada: `python -m tiktok_comments_api.main` o el script instalado."""
from __future__ import annotations

import uvicorn

from .api.app import create_app
from .config import Settings

app = create_app()


def run() -> None:
    settings = Settings.from_env()
    uvicorn.run(app, host=settings.host, port=settings.port, log_level=settings.log_level.lower())


if __name__ == "__main__":
    run()
