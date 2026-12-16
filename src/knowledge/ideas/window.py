"""The publication-date window of an ideas run (#63).

The window is one calendar day: an Article is inside when its publication
date falls on or after the day given by ``--after`` (day.month.year; the
default is 1 January 2026, and the named day itself is included). The
publication date and the arrival email are the values the graph already
stored for the Article — the ideas run never re-parses Markdown and never
reads its own clock: a relative day (``N days ago``) is counted back from
the calendar day written in the stored arrival email, so the resulting day
stays fixed and the same Article does not cross the cutoff overnight.
``unbekannt``, a relative day with no arrival-email day, and every other
value that is neither an absolute day nor ``N days ago`` are no publication
date, and an Article with no publication date stays out of the window.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Mapping

from ..ingestion.markdown_parser import normalize_medium_date

#: The day an omitted --after means: 1 January 2026.
DEFAULT_AFTER = date(2026, 1, 1)

AFTER_FLAG_FORMAT = "%d.%m.%Y"
_AFTER_FLAG_RE = re.compile(r"^\d{1,2}\.\d{1,2}\.\d{4}$")

# "2 days ago", "1 day ago" — anything else that is not an absolute day is
# no publication date.
_RELATIVE_AGO_RE = re.compile(r"^(\d+)\s+days?\s+ago$", re.IGNORECASE)

# The arrival-email day inside the stored `Quelle (E-Mail)` value, e.g.
# "(Mon, 14 Dec 2026 05:10:00 +0000 (UTC))".
_EMAIL_DAY_RE = re.compile(
    r"\b(\d{1,2})\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\s+(\d{4})",
    re.IGNORECASE,
)
_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}

#: Why an Article with no publication date stays out of the window.
UNKNOWN_DATE_REASON = "publication date unknown"


def parse_after_flag(value: str) -> date:
    """The cutoff day named on ``--after``.

    Only the stated form is accepted: day.month.year, and it must be a real
    day. Raises ``RuntimeError`` before any completion, saying that no Ideas
    were written.
    """
    text = (value or "").strip()
    if not _AFTER_FLAG_RE.match(text):
        raise RuntimeError(
            f"Invalid --after value '{value}': expected a day written "
            f"day.month.year, for example 01.02.2026. No Ideas were written."
        )
    day, month, year = (int(part) for part in text.split("."))
    try:
        return date(year, month, day)
    except ValueError:
        raise RuntimeError(
            f"Invalid --after value '{value}': expected a real day written "
            f"day.month.year, for example 01.02.2026. No Ideas were written."
        ) from None


def format_after_flag(day: date) -> str:
    """The cutoff day as the flag spells it: day.month.year."""
    return f"{day.day:02d}.{day.month:02d}.{day.year:04d}"


def before_day_reason(cutoff: date) -> str:
    """Why an Article before the cutoff stays out of the window."""
    return f"published before {format_after_flag(cutoff)}"


def resolve_publication_day(published_at: str, email_digest_subject: str) -> date | None:
    """The calendar day an Article was published, or None when it has none.

    ``published_at`` and ``email_digest_subject`` are the values the graph
    stored for the Article. An absolute day is compared as that day — this
    covers every form the ingestion normalizes ("Dec 7, 2026", "07.12.2026",
    "2026-12-07"). A relative day is counted back from the arrival-email day,
    so the result never moves with the run's clock.
    """
    value = (published_at or "").strip()
    if not value:
        return None
    relative = _RELATIVE_AGO_RE.match(value)
    if relative:
        email_day = _arrival_email_day(email_digest_subject)
        if email_day is None:
            return None
        return email_day - timedelta(days=int(relative.group(1)))
    normalized = normalize_medium_date(value)
    try:
        return date.fromisoformat(normalized)
    except ValueError:
        return None


def _arrival_email_day(email_digest_subject: str) -> date | None:
    """The calendar day the arrival email is dated, or None when absent."""
    text = (email_digest_subject or "").strip()
    if not text:
        return None
    match = _EMAIL_DAY_RE.search(text)
    if not match:
        return None
    month = _MONTHS.get(match.group(2)[:3].lower())
    if month is None:
        return None
    try:
        return date(int(match.group(3)), month, int(match.group(1)))
    except ValueError:
        return None


@dataclass(frozen=True)
class Window:
    """Which Articles the run sends, and why the rest stay out.

    ``included_paths`` are the Articles published on or after the cutoff;
    ``excluded`` holds every other Article with its reason ("published
    before <day>" or "publication date unknown"), sorted by path.
    """

    included_paths: frozenset[str]
    excluded: tuple[tuple[str, str], ...] = ()

    def __bool__(self) -> bool:
        return bool(self.included_paths)


def resolve_window(
    entries: Mapping[str, tuple[str, str]],
    *,
    cutoff: date,
) -> Window:
    """Decide window membership before the Agent payload is built.

    ``entries`` maps each Article path to the stored ``(publication date,
    arrival email)`` pair. An Article whose publication day is the cutoff or
    later is in; an earlier one and one with no publication date are out,
    each with its reason.
    """
    included: set[str] = set()
    excluded: list[tuple[str, str]] = []
    before_reason = before_day_reason(cutoff)
    for path in sorted(entries):
        published_at, email = entries[path]
        day = resolve_publication_day(published_at, email)
        if day is None:
            excluded.append((path, UNKNOWN_DATE_REASON))
        elif day < cutoff:
            excluded.append((path, before_reason))
        else:
            included.add(path)
    return Window(included_paths=frozenset(included), excluded=tuple(excluded))
