"""Domain errors raised by services and mapped to HTTP responses in one place.

Services never import FastAPI; routers and the exception handler translate
these into JSON responses of the shape ``{"detail": ..., **extra}``.
"""
from typing import Any


class DomainError(Exception):
    status_code: int = 400

    def __init__(self, detail: str, **extra: Any) -> None:
        super().__init__(detail)
        self.detail = detail
        self.extra = extra


class NotFound(DomainError):
    status_code = 404


class PermissionDenied(DomainError):
    status_code = 403


class Conflict(DomainError):
    """The record changed underneath the caller, or the action collides with
    current state (e.g. not enough stock)."""

    status_code = 409


class InsufficientStock(Conflict):
    pass
