"""Application error type rendered as {"error": code, "detail": message}."""

from __future__ import annotations


class AppError(Exception):
    def __init__(self, status: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.code = code
        self.detail = detail
