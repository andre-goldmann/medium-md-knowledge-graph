"""Timestamps for idea artifacts.

Isolated so tests can pin the clock; the wall clock itself is never logic.
"""

from __future__ import annotations

from datetime import datetime, timezone


def completed_at() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
