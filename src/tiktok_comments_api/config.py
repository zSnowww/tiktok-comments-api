"""Configuración por variables de entorno (12-factor).

Ningún secreto vive en el código: todo llega por entorno y se valida al arrancar.
"""
from __future__ import annotations

import os
from dataclasses import dataclass


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} debe ser un entero, llegó {raw!r}") from exc


@dataclass(frozen=True, slots=True)
class Settings:
    host: str = "0.0.0.0"
    port: int = 8087
    # Si se define, toda ruta (salvo /health) exige el header X-API-Key.
    api_key: str = ""
    # Cookie msToken de tiktok.com: reduce bloqueos anti-bot del motor gratis.
    ms_token: str = ""
    # Respaldo pago (Apify). Sin token, ese provider simplemente no existe.
    apify_token: str = ""
    apify_actor: str = "clockworks~tiktok-comments-scraper"
    # Proxy saliente opcional para el motor gratis: http://user:pass@host:puerto
    tiktok_proxy: str = ""
    # Tope duro de comentarios principales por extracción.
    max_comments_cap: int = 50_000
    # Cuántas extracciones con navegador pueden correr a la vez. Cada una levanta
    # un Chromium: este semáforo es el freno de RAM/CPU y de bloqueos por ritmo.
    max_concurrent_extractions: int = 2
    # Timeout total por extracción (segundos).
    extraction_timeout_seconds: int = 1800
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> Settings:
        settings = cls(
            host=os.getenv("HOST", cls.host),
            port=_env_int("PORT", cls.port),
            api_key=os.getenv("API_KEY", "").strip(),
            ms_token=os.getenv("MS_TOKEN", "").strip(),
            apify_token=os.getenv("APIFY_TOKEN", "").strip(),
            apify_actor=os.getenv("APIFY_ACTOR", cls.apify_actor).strip(),
            tiktok_proxy=os.getenv("TIKTOK_PROXY", "").strip(),
            max_comments_cap=_env_int("MAX_COMMENTS_CAP", cls.max_comments_cap),
            max_concurrent_extractions=_env_int(
                "MAX_CONCURRENT_EXTRACTIONS", cls.max_concurrent_extractions
            ),
            extraction_timeout_seconds=_env_int(
                "EXTRACTION_TIMEOUT_SECONDS", cls.extraction_timeout_seconds
            ),
            log_level=os.getenv("LOG_LEVEL", cls.log_level).upper(),
        )
        settings.validate()
        return settings

    def validate(self) -> None:
        if not (1 <= self.port <= 65535):
            raise ValueError(f"PORT fuera de rango: {self.port}")
        if self.max_comments_cap < 1:
            raise ValueError("MAX_COMMENTS_CAP debe ser >= 1")
        if self.max_concurrent_extractions < 1:
            raise ValueError("MAX_CONCURRENT_EXTRACTIONS debe ser >= 1")
        if self.extraction_timeout_seconds < 10:
            raise ValueError("EXTRACTION_TIMEOUT_SECONDS debe ser >= 10")
