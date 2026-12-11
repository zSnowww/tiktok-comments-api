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
    rate_limit_per_minute: int = 6
    rate_limit_global_per_minute: int = 30
    trust_cf_connecting_ip: bool = False
    job_db_path: str = ""
    max_pending_jobs: int = 10
    log_level: str = "INFO"

    @classmethod
    def from_env(cls) -> Settings:
        settings = cls(
            host=os.getenv("HOST", "0.0.0.0"),
            port=_env_int("PORT", 8087),
            api_key=os.getenv("API_KEY", "").strip(),
            ms_token=os.getenv("MS_TOKEN", "").strip(),
            apify_token=os.getenv("APIFY_TOKEN", "").strip(),
            apify_actor=os.getenv("APIFY_ACTOR", "clockworks~tiktok-comments-scraper").strip(),
            tiktok_proxy=os.getenv("TIKTOK_PROXY", "").strip(),
            max_comments_cap=_env_int("MAX_COMMENTS_CAP", 50_000),
            max_concurrent_extractions=_env_int(
                "MAX_CONCURRENT_EXTRACTIONS", 2
            ),
            extraction_timeout_seconds=_env_int(
                "EXTRACTION_TIMEOUT_SECONDS", 1800
            ),
            rate_limit_per_minute=_env_int("RATE_LIMIT_PER_MINUTE", 6),
            rate_limit_global_per_minute=_env_int("RATE_LIMIT_GLOBAL_PER_MINUTE", 30),
            trust_cf_connecting_ip=_env_bool("TRUST_CF_CONNECTING_IP"),
            job_db_path=os.getenv("JOB_DB_PATH", "").strip(),
            max_pending_jobs=_env_int("MAX_PENDING_JOBS", 10),
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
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
        if self.rate_limit_per_minute < 1 or self.rate_limit_global_per_minute < 1:
            raise ValueError("Los límites de solicitudes deben ser >= 1")
        if self.max_pending_jobs < 1:
            raise ValueError("MAX_PENDING_JOBS debe ser >= 1")
