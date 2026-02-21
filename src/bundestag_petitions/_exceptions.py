"""Custom exceptions for the Bundestag ePetitions client."""

from __future__ import annotations


class PetitionError(Exception):
    """Base exception for all client errors."""


class PetitionNotFoundError(PetitionError):
    """Server returned 500 for a nonexistent petition (or wrong date path)."""

    def __init__(self, petition_id: int) -> None:
        self.petition_id = petition_id
        super().__init__(f"Petition {petition_id} not found (server returned 500)")


class InvalidResponseError(PetitionError):
    """Server returned an error page or unexpected response."""

    def __init__(self, url: str, status_code: int, detail: str = "") -> None:
        self.url = url
        self.status_code = status_code
        msg = f"Invalid response from {url} (HTTP {status_code})"
        if detail:
            msg += f": {detail}"
        super().__init__(msg)


class EmptyResultError(PetitionError):
    """Server returned a whitespace-only body (out-of-range page, missing status)."""


class ParseError(PetitionError):
    """HTML could not be parsed into the expected structure."""

    def __init__(self, message: str, html_snippet: str = "") -> None:
        self.html_snippet = html_snippet
        super().__init__(message)
