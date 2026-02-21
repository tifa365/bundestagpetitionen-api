"""URL construction and parsing for the Bundestag ePetitions API.

Handles:
- Dot-separated path parameters (key.value pairs)
- The ``$$$`` Condat CMS separator
- Percent-encoding of search text
- Batchsize whitelist validation
- Canonicalization of ``/content/petitionen/`` vs ``/petitionen/`` paths
"""

from __future__ import annotations

import re
from urllib.parse import quote, unquote

from .models import PetitionStatus

BASE_URL = "https://epetitionen.bundestag.de"
SEPARATOR = "$$$"
VALID_BATCHSIZES = frozenset({4, 8, 10, 12})

# Status → URL path segment for listing endpoints
_STATUS_SEGMENTS: dict[int, str] = {
    PetitionStatus.SIGNING: "mz.nc.content",
    PetitionStatus.REVIEW: "mz.nc.pruefung.content",
    PetitionStatus.COMPLETED: "mz.nc.abgeschlossen.content",
}

# Status → URL path segment for search endpoints
_SEARCH_SEGMENTS: dict[int, str] = {
    PetitionStatus.SIGNING: "suche",
    PetitionStatus.REVIEW: "suche.pruefung",
}

# Regex for parsing petition detail URLs (both path variants)
_PETITION_URL_RE = re.compile(
    r"(?:/content)?/petitionen/"
    r"_(\d{4})/_(\d{2})/_(\d{2})/"
    r"Petition_(\d+)"
)

# ── Dot-param encoding ────────────────────────────────────────────


def encode_dot_value(text: str) -> str:
    """Percent-encode a value for use in dot-separated path parameters.

    Raises ``ValueError`` if the text contains a literal dot (the server
    treats dots as parameter separators with no escape mechanism).
    """
    if "." in text:
        raise ValueError(
            f"Dots in search terms are not supported by the server "
            f"(they split the parameter): {text!r}"
        )
    return quote(text, safe="")


def build_dot_params(
    params: list[tuple[str, str]],
) -> str:
    """Render an ordered list of ``(key, value)`` pairs as a dot-separated string.

    Raises ``ValueError`` on duplicate keys.
    """
    seen: set[str] = set()
    for key, _ in params:
        if key in seen:
            raise ValueError(f"Duplicate dot-param key: {key!r}")
        seen.add(key)
    return ".".join(f"{k}.{v}" for k, v in params)


def make_listing_params(
    *,
    status: int,
    page: int = 0,
    batchsize: int = 10,
    sort: str | None = None,
) -> list[tuple[str, str]]:
    """Build the parameter list for listing/search endpoints."""
    if batchsize not in VALID_BATCHSIZES:
        raise ValueError(
            f"batchsize must be one of {sorted(VALID_BATCHSIZES)}, got {batchsize}"
        )
    pairs: list[tuple[str, str]] = [
        ("ssi", "true"),
        ("status", str(status)),
        ("page", str(page)),
        ("batchsize", str(batchsize)),
    ]
    if sort is not None:
        pairs.append(("sort", sort))
    return pairs


# ── URL builders ──────────────────────────────────────────────────


def listing_url(status: int, view: str, params: str) -> str:
    """Build URL for petition listing endpoints (cards/table)."""
    segment = _STATUS_SEGMENTS[PetitionStatus(status)]
    return (
        f"{BASE_URL}/epet/petuebersicht/"
        f"{segment}.teaser-petitionen-{view}.{SEPARATOR}.{params}.html"
    )


def search_url(status: int, params: str) -> str:
    """Build URL for petition search (card view).

    Only status 2 (signing) and 3 (review) are supported.
    """
    prefix = _SEARCH_SEGMENTS.get(status)
    if prefix is None:
        raise ValueError(f"Search only supports status 2 or 3, got {status}")
    return (
        f"{BASE_URL}/epet/petuebersicht/"
        f"{prefix}.content.teaser-petitionen-cards.{SEPARATOR}.{params}.html"
    )


def petition_detail_url(
    year: int, month: int, day: int, petition_id: int
) -> str:
    return (
        f"{BASE_URL}/petitionen/_{year}/_{month:02d}/_{day:02d}/"
        f"Petition_{petition_id}.nc.html"
    )


def signature_count_url(
    year: int, month: int, day: int, petition_id: int
) -> str:
    return (
        f"{BASE_URL}/petitionen/_{year}/_{month:02d}/_{day:02d}/"
        f"Petition_{petition_id}.mzanzahl.{SEPARATOR}.ssi.true.html"
    )


def forum_comments_url(
    year: int, month: int, day: int, petition_id: int, page: int
) -> str:
    return (
        f"{BASE_URL}/petitionen/_{year}/_{month:02d}/_{day:02d}/"
        f"Petition_{petition_id}/forum.kommentare.table.{SEPARATOR}.page.{page}.html"
    )


def forum_post_url(
    year: int, month: int, day: int, petition_id: int, post_id: int
) -> str:
    return (
        f"{BASE_URL}/petitionen/_{year}/_{month:02d}/_{day:02d}/"
        f"Petition_{petition_id}/forum/Beitrag_{post_id}.nc.html"
    )


def petition_pdf_url(petition_id: int) -> str:
    return f"{BASE_URL}/epet/petition/pdfdownload?petition={petition_id}"


def user_settings_url(petstatus: int) -> str:
    return (
        f"{BASE_URL}/epet/index.jsUpdateUSetting.{SEPARATOR}"
        f".petstatus.{petstatus}.json"
    )


def bootstrap_url() -> str:
    """URL used for initial session/cookie establishment."""
    return f"{BASE_URL}/epet/petuebersicht/mz.nc.html"


# ── URL parsers ───────────────────────────────────────────────────


def parse_petition_url(url: str) -> tuple[int, int, int, int] | None:
    """Extract ``(year, month, day, petition_id)`` from a petition detail URL.

    Accepts both ``/petitionen/...`` and ``/content/petitionen/...`` variants.
    Also normalizes ``%24%24%24`` to ``$$$``.

    Returns ``None`` if the URL doesn't match the expected pattern.
    """
    # Decode percent-encoded dollars before matching
    normalized = unquote(url)
    m = _PETITION_URL_RE.search(normalized)
    if m is None:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
