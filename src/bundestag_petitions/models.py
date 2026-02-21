"""Data models and enums for the Bundestag ePetitions client."""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from datetime import datetime
from enum import IntEnum, Enum
from typing import Generic, TypeVar

T = TypeVar("T")


# ── Enums ─────────────────────────────────────────────────────────


class PetitionStatus(IntEnum):
    """Petition lifecycle status (maps to the `status` dot-param value)."""

    SIGNING = 2  # Mitzeichnungsfrist (open for co-signing)
    REVIEW = 3  # In der Prüfung (under review)
    COMPLETED = 4  # Abgeschlossen (completed)


class ViewMode(str, Enum):
    """Listing display format."""

    CARDS = "cards"
    TABLE = "table"


class SortKey(str, Enum):
    """Sort field for petition listings.

    Not all keys are valid for all statuses — use ``available_for()`` to check.
    """

    DEADLINE = "mzfrist_d"  # Mitzeichnungsfrist (status 2 only)
    TOPIC = "thema_d"  # Thema
    NUMBER = "nr_d"  # Petitions-Nr.
    SIGNATURES = "mz_d"  # Mitzeichnungen
    FORUM = "forum_d"  # Forumbeiträge
    COMPLETION_DATE = "abg_d"  # Abschlussdatum (status 4 only)
    VOTUM = "votum_d"  # Votum (status 4 only)

    def available_for(self, status: PetitionStatus | int) -> bool:
        """Check whether this sort key is valid for the given status."""
        status = PetitionStatus(status)
        if self is SortKey.DEADLINE:
            return status is PetitionStatus.SIGNING
        if self in (SortKey.COMPLETION_DATE, SortKey.VOTUM):
            return status is PetitionStatus.COMPLETED
        return True


class ResponseType(str, Enum):
    """Classification of an HTML response from the server."""

    CARDS = "cards"
    TABLE = "table"
    DETAIL = "detail"
    FORUM = "forum"
    ERROR = "error"
    COOKIE_CHECK = "cookie_check"
    EMPTY = "empty"
    FULL_PAGE = "full_page"
    UNKNOWN = "unknown"


# ── Data Models ───────────────────────────────────────────────────


@dataclass(frozen=True, slots=True)
class PetitionSummary:
    """A petition as it appears in card or table listings."""

    petition_id: int
    title: str
    category: str
    detail_url: str
    signature_count: int
    forum_post_count: int
    days_remaining: int | None = None
    signing_period_start: datetime | None = None
    signing_period_end: datetime | None = None


@dataclass(frozen=True, slots=True)
class PetitionDetail:
    """Full petition detail from the detail page."""

    petition_id: int
    title: str
    category: str
    petition_text: str
    reasoning: str | None
    petitioner: str  # "--" if anonymous
    status: str  # raw text, e.g. "in der Mitzeichnung"
    creation_date: str  # DD.MM.YYYY as-is from HTML
    signing_deadline: str | None  # DD.MM.YYYY, absent for some statuses
    signature_count: int
    quorum_reached: bool | None = None


@dataclass(frozen=True, slots=True)
class ForumThread:
    """A forum discussion thread from the comment listing."""

    thread_id: int | None
    author: str
    date: str  # DD.MM.YYYY
    time: str  # HH:MM
    title: str
    thread_url: str
    last_reply_author: str | None = None
    last_reply_date: str | None = None
    reply_count: int = 0


@dataclass(frozen=True, slots=True)
class UserSettings:
    """User display preferences from the JSON endpoint."""

    view: str  # "cards" or "table"
    sort: str  # sort field or empty string
    forum_bez: str  # undocumented, typically empty


@dataclass(frozen=True, slots=True)
class PaginatedResult(Generic[T]):
    """Wrapper for paginated API responses."""

    items: list[T]
    page: int
    batchsize: int
    total_pages: int | None = None
    has_next: bool | None = None
    source_url: str = ""
    raw_html: str | None = field(default=None, repr=False)
