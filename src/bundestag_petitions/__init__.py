"""Bundestag ePetitions client library.

Usage::

    from bundestag_petitions import PetitionClient

    with PetitionClient() as client:
        result = client.list_petitions(status=2, page=0)
        for petition in result.items:
            print(petition.title)
"""

from .client import PetitionClient
from .models import (
    ForumThread,
    PaginatedResult,
    PetitionDetail,
    PetitionStatus,
    PetitionSummary,
    ResponseType,
    SortKey,
    UserSettings,
    ViewMode,
)
from ._exceptions import (
    EmptyResultError,
    InvalidResponseError,
    ParseError,
    PetitionError,
    PetitionNotFoundError,
)

__all__ = [
    "PetitionClient",
    "PaginatedResult",
    "PetitionSummary",
    "PetitionDetail",
    "ForumThread",
    "UserSettings",
    "PetitionStatus",
    "ViewMode",
    "SortKey",
    "ResponseType",
    "PetitionError",
    "PetitionNotFoundError",
    "InvalidResponseError",
    "EmptyResultError",
    "ParseError",
]
__version__ = "0.1.0"
