"""Errores del dominio. La capa HTTP los traduce a códigos de estado."""
from __future__ import annotations


class DomainError(Exception):
    """Base de todo error esperado de la aplicación."""


class InvalidVideoReference(DomainError):
    """La URL/ID recibido no identifica un video de TikTok. -> 400"""


class ProviderUnavailable(DomainError):
    """Un provider no pudo entregar datos (bloqueo, red, sin credenciales)."""


class ExtractionFailed(DomainError):
    """Todos los providers intentados fallaron. -> 502"""

    def __init__(self, failures: dict[str, str]):
        self.failures = failures
        detail = " | ".join(f"{name}: {msg}" for name, msg in failures.items())
        super().__init__(detail or "extracción fallida")


class JobNotFound(DomainError):
    """El job pedido no existe. -> 404"""


class JobCapacityExceeded(DomainError):
    """Ya hay demasiados jobs activos. -> 429"""
