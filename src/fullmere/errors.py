"""What can go wrong, by what the caller can do about it."""
from __future__ import annotations


class FullmereError(Exception):
    """Any error of this library. `status` is the HTTP status, None when the API was not reached."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class RequestError(FullmereError):
    """The request itself is wrong (400): an unknown dataset, a bad date, a missing filter. The message says which."""


class AuthError(FullmereError):
    """No key, or a wrong, revoked or expired one (401)."""


class PlanError(FullmereError):
    """The key works, but its plan does not include this (403)."""


class NotFoundError(FullmereError):
    """There is no such ticker, index or dataset (404)."""


class RateLimitError(FullmereError):
    """The per-minute or the daily limit is used up (429). `retry_after`: seconds until it opens again."""

    def __init__(self, message: str, status: int | None = 429, retry_after: int | None = None):
        super().__init__(message, status)
        self.retry_after = retry_after


class EmbargoWarning(UserWarning):
    """The plan held rows back: the answer starts later than what was asked, or ends before today."""
