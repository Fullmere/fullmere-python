"""Fullmere: Brazil's market, economic and public data as pandas DataFrames.

    import fullmere as flm
    flm.prices("PETR4", start="2026-01-01")

The functions of the module use one shared client, whose key comes from the FULLMERE_API_KEY environment variable.
Make a `Fullmere(...)` of your own for another key or address.
"""
from __future__ import annotations

from .client import Fullmere
from .errors import (AuthError, EmbargoWarning, FullmereError, NotFoundError, PlanError, RateLimitError, RequestError)

__version__ = "0.2.0"
_METHODS = ("prices", "latest", "index", "data", "dividends", "calendar", "fundamentals", "search", "datasets", "describe", "get")
__all__ = ["Fullmere", "FullmereError", "AuthError", "PlanError", "NotFoundError", "RateLimitError", "RequestError",
           "EmbargoWarning", *_METHODS]
_shared: Fullmere | None = None


def __getattr__(name: str):
    global _shared
    if name in _METHODS:
        _shared = _shared or Fullmere()
        return getattr(_shared, name)
    raise AttributeError(f"module 'fullmere' has no attribute {name!r}")


def __dir__():
    return sorted([*globals(), *_METHODS])
