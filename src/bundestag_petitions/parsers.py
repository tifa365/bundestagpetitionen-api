"""HTML parsing functions for Bundestag ePetitions responses.

All functions are pure: HTML string in, dataclass out. No network, no global state.
Uses BeautifulSoup4 with the lxml parser.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

from bs4 import BeautifulSoup, Tag

from .models import (
    ForumThread,
    PaginatedResult,
    PetitionDetail,
    PetitionSummary,
    ResponseType,
)


# ── Helpers ───────────────────────────────────────────────────────


def _text(el: Tag | None) -> str:
    """Get stripped text from an element, or empty string if absent."""
    return el.get_text(strip=True) if el else ""


def _int(text: str, default: int = 0) -> int:
    """Parse an integer from text, stripping dots (German thousands sep) and non-digits."""
    cleaned = text.replace(".", "")  # 1.234 → 1234
    digits = "".join(c for c in cleaned if c.isdigit())
    return int(digits) if digits else default


def _ms_to_datetime(ms_text: str) -> datetime | None:
    """Convert a milliseconds-since-epoch string to a UTC datetime."""
    try:
        return datetime.fromtimestamp(int(ms_text.strip()) / 1000, tz=timezone.utc)
    except (ValueError, TypeError, OverflowError):
        return None


def _soup(html: str) -> BeautifulSoup:
    """Parse HTML, handling both fragments and full pages."""
    return BeautifulSoup(html, "lxml")


# ── Response classification ───────────────────────────────────────


def classify_response(html: str) -> ResponseType:
    """Classify an HTML response by its content.

    Useful for detecting error pages, cookie-check redirects, and
    determining which parser to use.
    """
    stripped = html.strip()
    if not stripped or len(stripped) < 25:
        return ResponseType.EMPTY
    lower = stripped.lower()
    head = lower[:500]
    body = lower[:3000]
    if "rediraftercookiecheck" in head or "jsessionid" in head:
        return ResponseType.COOKIE_CHECK
    if "ungültig" in body or "ung&uuml;ltig" in body:
        return ResponseType.ERROR
    if "fehlerseite" in body:
        return ResponseType.ERROR
    if "teaser-petition" in body and "slick-slide" in body:
        return ResponseType.CARDS
    if "<table" in body and "data-label" in body:
        return ResponseType.TABLE
    if "discussion-branch" in body:
        return ResponseType.FORUM
    if "pet-detail-cwrap" in body or "epetitionen;details;" in body:
        return ResponseType.DETAIL
    if "<!doctype" in head or "<html" in head:
        return ResponseType.FULL_PAGE
    return ResponseType.UNKNOWN


# ── Pagination ────────────────────────────────────────────────────


def _parse_pagination(soup: BeautifulSoup) -> int | None:
    """Extract total page count from pagination buttons.

    Pages are 0-indexed in ``data-page`` attributes.
    Returns total_pages (1-indexed count), or None if no pagination found.
    """
    buttons = soup.select(
        ".ant-pagination button[data-page], "
        ".kommentare-pagination button[data-page]"
    )
    if not buttons:
        return None
    pages: list[int] = []
    for b in buttons:
        val = b.get("data-page")
        if val is not None:
            try:
                pages.append(int(val))
            except ValueError:
                pass
    if not pages:
        return None
    return max(pages) + 1  # 0-indexed → count


# ── Card listing parser ──────────────────────────────────────────


def parse_petition_cards(html: str) -> list[PetitionSummary]:
    """Parse card listing HTML fragment into PetitionSummary objects.

    Selectors:
    - Primary container: ``.teaser.teaser-petition``
    - Title/URL: ``.teaser-petition--text a`` (fallback: ``a.to-petdetails``)
    - Category: ``.teaser--label``
    - Counters: ``.teaser-petition--counter p span`` (signatures, forum, ID)
    - Progress: ``.progress-von``, ``.progress-bis``, ``.overlay-tage``
    """
    soup = _soup(html)
    items: list[PetitionSummary] = []

    for card in soup.select(".teaser.teaser-petition"):
        # Title and URL — primary then fallback
        link = card.select_one(".teaser-petition--text a")
        if link is None:
            link = card.select_one("a.to-petdetails")
        title = _text(link)
        detail_url = (link.get("href") or "") if link else ""

        # Category
        category = _text(
            card.select_one(".teaser--label") or card.select_one("strong")
        )

        # Days remaining
        days_el = card.select_one(".overlay-tage")
        if days_el is None:
            days_el = card.select_one(".overlay span")
        days_remaining = _int(_text(days_el)) if days_el and _text(days_el) else None

        # Timestamps
        start = _ms_to_datetime(_text(card.select_one(".progress-von")))
        end = _ms_to_datetime(_text(card.select_one(".progress-bis")))

        # Counters: order is [signatures, forum posts, ID]
        counters = card.select(".teaser-petition--counter p")
        signature_count = 0
        forum_post_count = 0
        petition_id = 0
        for p in counters:
            span = p.select_one("span")
            val = _int(_text(span)) if span else 0
            p_text = _text(p).lower()
            if "mitzeichnung" in p_text:
                signature_count = val
            elif "forum" in p_text or "beitr" in p_text:
                forum_post_count = val
            elif "id-nr" in p_text:
                petition_id = val

        if petition_id == 0 and detail_url:
            # Fallback: extract ID from URL
            m = re.search(r"Petition_(\d+)", detail_url)
            if m:
                petition_id = int(m.group(1))

        items.append(
            PetitionSummary(
                petition_id=petition_id,
                title=title,
                category=category,
                detail_url=detail_url,
                signature_count=signature_count,
                forum_post_count=forum_post_count,
                days_remaining=days_remaining,
                signing_period_start=start,
                signing_period_end=end,
            )
        )

    return items


# ── Table listing parser ──────────────────────────────────────────


def parse_petition_table(html: str) -> list[PetitionSummary]:
    """Parse table listing HTML fragment into PetitionSummary objects.

    Selectors:
    - Rows: ``tbody tr``
    - Title: ``td[data-label="Titel"] a`` (fallback: ``a.to-petdetails``)
    - Category: ``td[data-label="Titel"] strong``
    - ID: ``td[data-label="Id-Nr."] p``
    - Signatures: ``td[data-label="Mitzeichnungen"] p``
    - Forum: ``td[data-label="Forum"] p``
    - Progress: ``.progress-von``, ``.progress-bis``, ``.overlay span``
    - Deadline text: ``.util-hidden-md p``
    """
    soup = _soup(html)
    items: list[PetitionSummary] = []

    for row in soup.select("tbody tr"):
        # Title and URL
        link = row.select_one('td[data-label="Titel"] a')
        if link is None:
            link = row.select_one("a.to-petdetails")
        title = _text(link)
        detail_url = (link.get("href") or "") if link else ""

        # Category
        category = _text(row.select_one('td[data-label="Titel"] strong'))

        # Petition ID
        id_cell = row.select_one('td[data-label="Id-Nr."] p')
        petition_id = _int(_text(id_cell))

        # Signatures
        sig_cell = row.select_one('td[data-label="Mitzeichnungen"] p')
        signature_count = _int(_text(sig_cell))

        # Forum posts (text like "10 Beiträge")
        forum_cell = row.select_one('td[data-label="Forum"] p')
        forum_post_count = _int(_text(forum_cell))

        # Deadline timestamps
        deadline_cell = row.select_one('td[data-label="Mitzeichnungsfrist"]')
        start = None
        end = None
        days_remaining = None
        if deadline_cell:
            start = _ms_to_datetime(_text(deadline_cell.select_one(".progress-von")))
            end = _ms_to_datetime(_text(deadline_cell.select_one(".progress-bis")))
            days_el = deadline_cell.select_one(".overlay span")
            if days_el and _text(days_el):
                days_remaining = _int(_text(days_el))

        if petition_id == 0 and detail_url:
            m = re.search(r"Petition_(\d+)", detail_url)
            if m:
                petition_id = int(m.group(1))

        items.append(
            PetitionSummary(
                petition_id=petition_id,
                title=title,
                category=category,
                detail_url=detail_url,
                signature_count=signature_count,
                forum_post_count=forum_post_count,
                days_remaining=days_remaining,
                signing_period_start=start,
                signing_period_end=end,
            )
        )

    return items


# ── Detail page parser ────────────────────────────────────────────


def parse_petition_detail(html: str) -> PetitionDetail:
    """Parse a petition detail page into a PetitionDetail object.

    Selectors:
    - Title: ``.headline-wrapper h2`` (fallback: ``h2``)
    - Category: ``.headline-wrapper strong``
    - Text/reasoning: ``.titel-begruedung-container`` children, split by h3 headings
    - Sidebar: ``.article-petition-aside ul.no-style li``
    - Signatures: ``.mzanzahl span`` (fallback: text containing "Online-Mitzeichnungen")
    """
    soup = _soup(html)

    # Title and category
    headline = soup.select_one(".headline-wrapper h2") or soup.select_one("h2")
    title = _text(headline)
    cat_el = soup.select_one(".headline-wrapper strong")
    category = _text(cat_el) if cat_el else ""
    # Strip category prefix from title if present
    if category and title.startswith(category):
        title = title[len(category):].strip().lstrip("–-— ").strip()

    # Petition text and reasoning
    container = soup.select_one(".titel-begruedung-container")
    if container is None:
        container = soup.select_one(".read-more-wrapper")
    petition_text = ""
    reasoning = None
    if container:
        current_section: str | None = None
        text_parts: list[str] = []
        reasoning_parts: list[str] = []
        for child in container.children:
            if isinstance(child, Tag):
                child_text = _text(child)
                if child.name in ("p", "h3") and child.get("class") and "h3" in (child.get("class") or []):
                    # Section header
                    if "Text der Petition" in child_text:
                        current_section = "text"
                    elif "Begründung" in child_text or "Begr" in child_text:
                        current_section = "reasoning"
                    continue
                if child.name == "h3":
                    if "Text der Petition" in child_text:
                        current_section = "text"
                    elif "Begründung" in child_text:
                        current_section = "reasoning"
                    continue
                if current_section == "text" and child_text:
                    text_parts.append(child_text)
                elif current_section == "reasoning" and child_text:
                    reasoning_parts.append(child_text)

        petition_text = "\n\n".join(text_parts)
        reasoning = "\n\n".join(reasoning_parts) or None

    # Sidebar metadata
    petition_id = 0
    petitioner = ""
    status = ""
    creation_date = ""
    signing_deadline = None

    aside = soup.select_one(".article-petition-aside")
    if aside:
        for li in aside.select("ul.no-style li"):
            li_text = _text(li)
            strong = li.select_one("strong")
            strong_text = _text(strong) if strong else ""

            if "Id-Nr" in strong_text:
                petition_id = _int(li_text)
            elif li.select_one("#r_petentname"):
                petitioner = _text(li.select_one("#r_petentname"))
            elif "Status" in strong_text:
                status = li_text.replace(strong_text, "").strip().strip(":").strip()
            elif "Erstellungsdatum" in strong_text:
                creation_date = li_text.replace(strong_text, "").strip().strip(":").strip()
            elif "Mitzeichnungsfrist" in strong_text:
                val = li_text.replace(strong_text, "").strip().strip(":").strip()
                if val:
                    signing_deadline = val

    # Signature count
    sig_el = soup.select_one(".mzanzahl span")
    if sig_el is None:
        sig_el = soup.select_one(".mzanzahl")
    signature_count = _int(_text(sig_el))

    # Quorum
    quorum_reached: bool | None = None
    for li in (aside.select("ul.no-style li") if aside else []):
        if "Quorum" in _text(li):
            li_lower = _text(li).lower()
            if "ja" in li_lower:
                quorum_reached = True
            elif "nein" in li_lower:
                quorum_reached = False
            break

    return PetitionDetail(
        petition_id=petition_id,
        title=title,
        category=category,
        petition_text=petition_text,
        reasoning=reasoning,
        petitioner=petitioner,
        status=status,
        creation_date=creation_date,
        signing_deadline=signing_deadline,
        signature_count=signature_count,
        quorum_reached=quorum_reached,
    )


# ── Forum comments parser ────────────────────────────────────────


def parse_forum_comments(html: str) -> list[ForumThread]:
    """Parse forum comments HTML fragment into ForumThread objects.

    Selectors:
    - Thread container: ``.discussion-branch.module-content-wrap``
    - Author/date: ``.col-md-8 p`` with ``.date`` and ``.time`` spans
    - Title: ``h3 a.startbeitrag-toggle`` (fallback: ``h3 a``)
    - Last reply: ``.col-md-4 .author`` and ``.letzter-beitrag``
    - Reply count: ``.speech-bubble``
    """
    soup = _soup(html)
    items: list[ForumThread] = []

    for branch in soup.select(".discussion-branch.module-content-wrap"):
        # Author and date
        meta_p = branch.select_one(".col-md-8 p")
        author = ""
        post_date = ""
        post_time = ""
        if meta_p:
            # Try structured spans first
            date_span = meta_p.select_one(".date")
            time_span = meta_p.select_one(".time")
            if date_span:
                post_date = _text(date_span)
            if time_span:
                post_time = _text(time_span)
            # Author is the first text node before the spans
            first_text = ""
            for child in meta_p.children:
                if isinstance(child, str) and child.strip():
                    first_text = child.strip()
                    break
                elif isinstance(child, Tag) and child.name != "span":
                    first_text = _text(child)
                    break
            author = first_text.rstrip(" |")

            # Fallback: pipe-separated parsing
            if not author:
                parts = [p.strip() for p in _text(meta_p).split("|")]
                author = parts[0] if parts else ""
                if len(parts) >= 2 and not post_date:
                    date_parts = parts[1].split()
                    post_date = date_parts[0] if date_parts else ""
                    post_time = date_parts[-1] if len(date_parts) > 1 else ""

        # Title and URL
        title_link = branch.select_one("h3 a.startbeitrag-toggle")
        if title_link is None:
            title_link = branch.select_one("h3 a")
        thread_title = _text(title_link)
        thread_url = (title_link.get("href") or "") if title_link else ""

        # Thread ID from URL
        thread_id: int | None = None
        if "Beitrag_" in thread_url:
            m = re.search(r"Beitrag_(\d+)", thread_url)
            if m:
                thread_id = int(m.group(1))
        if thread_id is None:
            # Fallback: from container class like "discussion-710878"
            cls = " ".join(branch.get("class") or [])
            m = re.search(r"discussion-(\d+)", cls)
            if m:
                thread_id = int(m.group(1))

        # Last reply info
        last_col = branch.select_one(".col-md-4")
        last_reply_author: str | None = None
        last_reply_date: str | None = None
        if last_col:
            author_p = last_col.select_one("p.author")
            if author_p:
                # Author text before the pipe span
                for child in author_p.children:
                    if isinstance(child, str) and child.strip():
                        last_reply_author = child.strip().rstrip(" |")
                        break
            last_link = last_col.select_one("a.letzter-beitrag")
            if last_link:
                last_reply_date = _text(last_link).strip()

        # Reply count
        speech = branch.select_one(".speech-bubble")
        reply_count = _int(_text(speech)) if speech else 0

        items.append(
            ForumThread(
                thread_id=thread_id,
                author=author,
                date=post_date,
                time=post_time,
                title=thread_title,
                thread_url=thread_url,
                last_reply_author=last_reply_author,
                last_reply_date=last_reply_date,
                reply_count=reply_count,
            )
        )

    return items


# ── Simple parsers ────────────────────────────────────────────────


def parse_signature_count(html: str) -> int:
    """Parse the plain-text signature count AJAX response."""
    return _int(html.strip())


def parse_pagination(html: str) -> int | None:
    """Extract total page count from any HTML response with pagination."""
    return _parse_pagination(_soup(html))
