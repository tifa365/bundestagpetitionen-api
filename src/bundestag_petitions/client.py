"""HTTP client for the Bundestag ePetitions platform.

Usage::

    with PetitionClient() as client:
        result = client.list_petitions(status=2, page=0)
        for p in result.items:
            print(p.title, p.signature_count)
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Literal

import httpx

from . import parsers
from ._exceptions import (
    EmptyResultError,
    InvalidResponseError,
    ParseError,
    PetitionNotFoundError,
)
from ._urls import (
    BASE_URL,
    bootstrap_url,
    build_dot_params,
    encode_dot_value,
    forum_comments_url,
    forum_post_url,
    listing_url,
    make_listing_params,
    parse_petition_url,
    petition_detail_url,
    petition_pdf_url,
    search_url,
    signature_count_url,
    user_settings_url,
)
from .models import (
    ForumThread,
    PaginatedResult,
    PetitionDetail,
    PetitionSummary,
    ResponseType,
    UserSettings,
)

logger = logging.getLogger(__name__)

_DEFAULT_UA = "bundestag-petitions/0.1.0 (+https://github.com/)"
_BOOTSTRAP_PATH = "/epet/petuebersicht/mz.nc.html"


class PetitionClient:
    """Client for the Bundestag ePetitions platform (read-only).

    Manages session cookies automatically: on first request, bootstraps a
    session by visiting the overview page. If a cookie-check redirect is
    detected, re-bootstraps once and retries.

    Args:
        base_url: API base URL (default: production).
        timeout: Request timeout in seconds.
        http_client: Optional pre-configured ``httpx.Client`` to use instead
            of creating one internally. If provided, the caller is responsible
            for closing it.
        cookie_jar: Optional path to persist cookies as JSON between runs.
        capture_html: If True, ``PaginatedResult.raw_html`` is populated.
    """

    def __init__(
        self,
        *,
        base_url: str = BASE_URL,
        timeout: float = 30.0,
        http_client: httpx.Client | None = None,
        cookie_jar: Path | str | None = None,
        capture_html: bool = False,
    ) -> None:
        self._base_url = base_url
        self._capture_html = capture_html
        self._cookie_jar = Path(cookie_jar) if cookie_jar else None
        self._bootstrapped = False

        if http_client is not None:
            self._http = http_client
            self._owns_http = False
        else:
            self._http = httpx.Client(
                timeout=timeout,
                follow_redirects=True,
                headers={"User-Agent": _DEFAULT_UA},
            )
            self._owns_http = True

        # Load persisted cookies
        if self._cookie_jar and self._cookie_jar.exists():
            self._load_cookies()

    def close(self) -> None:
        """Close the HTTP session (only if internally created)."""
        if self._cookie_jar:
            self._save_cookies()
        if self._owns_http:
            self._http.close()

    def __enter__(self) -> PetitionClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ── Cookie persistence ────────────────────────────────────────

    def _load_cookies(self) -> None:
        assert self._cookie_jar is not None
        try:
            data = json.loads(self._cookie_jar.read_text())
            for name, value in data.items():
                self._http.cookies.set(name, value)
            self._bootstrapped = True
            logger.debug("Loaded %d cookies from %s", len(data), self._cookie_jar)
        except (json.JSONDecodeError, OSError):
            logger.debug("Could not load cookies from %s", self._cookie_jar)

    def _save_cookies(self) -> None:
        assert self._cookie_jar is not None
        data = {name: value for name, value in self._http.cookies.items()}
        try:
            self._cookie_jar.parent.mkdir(parents=True, exist_ok=True)
            self._cookie_jar.write_text(json.dumps(data))
            logger.debug("Saved %d cookies to %s", len(data), self._cookie_jar)
        except OSError as e:
            logger.warning("Could not save cookies: %s", e)

    # ── Session bootstrap ─────────────────────────────────────────

    def _bootstrap(self) -> None:
        """Establish a session by visiting the overview page."""
        if self._bootstrapped:
            return
        url = bootstrap_url()
        logger.debug("Bootstrapping session via %s", url)
        self._http.get(url)
        self._bootstrapped = True

    # ── Internal request helpers ──────────────────────────────────

    def _get(self, url: str, *, retry_on_cookie_check: bool = True) -> httpx.Response:
        """GET with automatic session bootstrap and cookie-check recovery."""
        self._bootstrap()
        response = self._http.get(url)

        # Check for cookie-check page and retry once
        if retry_on_cookie_check:
            rtype = parsers.classify_response(response.text)
            if rtype is ResponseType.COOKIE_CHECK:
                logger.debug("Cookie-check detected, re-bootstrapping")
                self._bootstrapped = False
                self._bootstrap()
                response = self._http.get(url)

        return response

    def _get_html(self, url: str) -> tuple[str, httpx.Response]:
        """GET returning validated HTML text + response.

        Raises on server errors, error pages, and empty responses.
        """
        response = self._get(url)

        if response.status_code == 500:
            raise PetitionNotFoundError(0)
        if response.status_code >= 400:
            raise InvalidResponseError(url, response.status_code)

        text = response.text
        rtype = parsers.classify_response(text)

        if rtype is ResponseType.ERROR:
            raise InvalidResponseError(url, response.status_code, "Server returned error page")
        if rtype is ResponseType.EMPTY:
            raise EmptyResultError(f"Empty response from {url}")

        return text, response

    # ── Petition Listings ─────────────────────────────────────────

    def list_petitions(
        self,
        *,
        status: Literal[2, 3, 4] = 2,
        page: int = 0,
        batchsize: Literal[4, 8, 10, 12] = 10,
        sort: str | None = None,
        view: Literal["cards", "table"] = "cards",
    ) -> PaginatedResult[PetitionSummary]:
        """List petitions with pagination.

        Args:
            status: Petition status (2=co-signing, 3=review, 4=completed).
            page: Zero-based page number.
            batchsize: Results per page (server whitelist: 4, 8, 10, 12).
            sort: Sort field (e.g. ``"mz_d"``, ``"thema_d"``).
            view: ``"cards"`` or ``"table"``.

        Returns:
            PaginatedResult with PetitionSummary items.
        """
        pairs = make_listing_params(
            status=status, page=page, batchsize=batchsize, sort=sort,
        )
        params = build_dot_params(pairs)
        url = listing_url(status, view, params)
        html, _ = self._get_html(url)

        if view == "cards":
            items = parsers.parse_petition_cards(html)
        else:
            items = parsers.parse_petition_table(html)

        total_pages = parsers.parse_pagination(html)
        has_next = (page + 1 < total_pages) if total_pages is not None else None

        return PaginatedResult(
            items=items,
            page=page,
            batchsize=batchsize,
            total_pages=total_pages,
            has_next=has_next,
            source_url=url,
            raw_html=html if self._capture_html else None,
        )

    # ── Search ────────────────────────────────────────────────────

    def search_petitions(
        self,
        text: str,
        *,
        status: Literal[2, 3] = 2,
        page: int = 0,
        batchsize: Literal[4, 8, 10, 12] = 10,
        sort: str | None = None,
    ) -> PaginatedResult[PetitionSummary]:
        """Search petitions by keyword (card view).

        Only status 2 (co-signing) and 3 (review) supported.
        Dots in search terms are rejected (server limitation).
        """
        encoded_text = encode_dot_value(text)
        pairs = make_listing_params(
            status=status, page=page, batchsize=batchsize, sort=sort,
        )
        pairs.append(("text", encoded_text))
        params = build_dot_params(pairs)
        url = search_url(status, params)
        html, _ = self._get_html(url)

        items = parsers.parse_petition_cards(html)
        total_pages = parsers.parse_pagination(html)
        has_next = (page + 1 < total_pages) if total_pages is not None else None

        return PaginatedResult(
            items=items,
            page=page,
            batchsize=batchsize,
            total_pages=total_pages,
            has_next=has_next,
            source_url=url,
            raw_html=html if self._capture_html else None,
        )

    # ── Petition Detail ───────────────────────────────────────────

    def get_petition(
        self,
        year: int,
        month: int,
        day: int,
        petition_id: int,
    ) -> PetitionDetail:
        """Get full petition details.

        The date must match the petition's actual creation date.

        Raises:
            PetitionNotFoundError: If petition doesn't exist or date is wrong.
        """
        url = petition_detail_url(year, month, day, petition_id)
        try:
            html, _ = self._get_html(url)
        except PetitionNotFoundError:
            raise PetitionNotFoundError(petition_id)
        return parsers.parse_petition_detail(html)

    def get_petition_from_url(self, detail_url: str) -> PetitionDetail:
        """Fetch petition detail from a relative URL (as returned in listings).

        Accepts both ``/petitionen/...`` and ``/content/petitionen/...``.
        """
        parsed = parse_petition_url(detail_url)
        if parsed is None:
            raise ValueError(f"Cannot parse petition URL: {detail_url!r}")
        year, month, day, petition_id = parsed
        return self.get_petition(year, month, day, petition_id)

    def get_signature_count(
        self,
        year: int,
        month: int,
        day: int,
        petition_id: int,
    ) -> int:
        """Get the current co-signature count (lightweight AJAX endpoint)."""
        url = signature_count_url(year, month, day, petition_id)
        response = self._get(url)
        if response.status_code == 500:
            raise PetitionNotFoundError(petition_id)
        return parsers.parse_signature_count(response.text)

    # ── Forum ─────────────────────────────────────────────────────

    def get_forum_comments(
        self,
        year: int,
        month: int,
        day: int,
        petition_id: int,
        page: int = 0,
    ) -> PaginatedResult[ForumThread]:
        """Get forum discussion threads for a petition."""
        url = forum_comments_url(year, month, day, petition_id, page)
        try:
            html, _ = self._get_html(url)
        except PetitionNotFoundError:
            raise PetitionNotFoundError(petition_id)

        items = parsers.parse_forum_comments(html)
        total_pages = parsers.parse_pagination(html)
        has_next = (page + 1 < total_pages) if total_pages is not None else None

        return PaginatedResult(
            items=items,
            page=page,
            batchsize=10,  # forum uses fixed page size
            total_pages=total_pages,
            has_next=has_next,
            source_url=url,
            raw_html=html if self._capture_html else None,
        )

    # ── PDF ───────────────────────────────────────────────────────

    def download_petition_pdf(self, petition_id: int) -> bytes:
        """Download petition as PDF bytes.

        Raises:
            PetitionNotFoundError: If petition ID is invalid (empty response).
        """
        url = petition_pdf_url(petition_id)
        self._bootstrap()
        response = self._http.get(url)
        if len(response.content) == 0:
            raise PetitionNotFoundError(petition_id)
        return response.content

    # ── Settings ──────────────────────────────────────────────────

    def get_user_settings(self, petstatus: int = 2) -> UserSettings:
        """Get default user display settings (JSON endpoint)."""
        url = user_settings_url(petstatus)
        response = self._get(url)
        try:
            data = response.json()
        except (json.JSONDecodeError, ValueError):
            # Server returns text/html content-type but JSON body
            try:
                data = json.loads(response.text)
            except (json.JSONDecodeError, ValueError) as e:
                raise ParseError(f"Cannot parse JSON from {url}: {e}")
        return UserSettings(
            view=data.get("petUebersichtView", "cards"),
            sort=data.get("petUebersichtSort", ""),
            forum_bez=data.get("forumBez", ""),
        )
