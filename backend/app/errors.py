"""Erreurs metier, independantes de FastAPI (traduites en HTTP par les routers)."""
from __future__ import annotations


class ServiceError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def unauthorized(msg: str = "Session absente ou expirée.") -> ServiceError:
    return ServiceError(401, "UNAUTHORIZED", msg)


def forbidden(msg: str = "Rôle non autorisé pour cette action.") -> ServiceError:
    return ServiceError(403, "FORBIDDEN", msg)


def not_found(msg: str = "Introuvable.") -> ServiceError:
    return ServiceError(404, "NOT_FOUND", msg)
