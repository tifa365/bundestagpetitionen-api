"""Parser unit tests using saved HTML fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

from bundestag_petitions.models import ResponseType
from bundestag_petitions.parsers import (
    classify_response,
    parse_forum_comments,
    parse_pagination,
    parse_petition_cards,
    parse_petition_detail,
    parse_petition_table,
    parse_signature_count,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


# ── Response classifier ──────────────────────────────────────────


class TestClassifyResponse:
    def test_cards(self):
        assert classify_response(_read("cards.html")) is ResponseType.CARDS

    def test_table(self):
        assert classify_response(_read("table.html")) is ResponseType.TABLE

    def test_detail(self):
        assert classify_response(_read("detail.html")) is ResponseType.DETAIL

    def test_forum(self):
        assert classify_response(_read("forum.html")) is ResponseType.FORUM

    def test_error_page(self):
        assert classify_response(_read("error_page.html")) is ResponseType.ERROR

    def test_empty(self):
        assert classify_response("") is ResponseType.EMPTY
        assert classify_response("   \n  ") is ResponseType.EMPTY

    def test_cookie_check(self):
        html = '<html><body>rediraftercookiecheck</body></html>'
        assert classify_response(html) is ResponseType.COOKIE_CHECK


# ── Card parser ───────────────────────────────────────────────────


class TestParseCards:
    @pytest.fixture()
    def items(self):
        return parse_petition_cards(_read("cards.html"))

    def test_count(self, items):
        assert len(items) == 4

    def test_first_petition_id(self, items):
        assert items[0].petition_id == 188085

    def test_first_title(self, items):
        assert "§ 5a GmbHG" in items[0].title

    def test_first_category(self, items):
        assert items[0].category == "Gesellschaftsrecht"

    def test_first_detail_url(self, items):
        assert items[0].detail_url == "/petitionen/_2025/_10/_09/Petition_188085.nc.html"

    def test_first_signatures(self, items):
        assert items[0].signature_count == 13

    def test_first_forum_posts(self, items):
        assert items[0].forum_post_count == 10

    def test_first_days_remaining(self, items):
        assert items[0].days_remaining is not None
        assert items[0].days_remaining >= 0

    def test_timestamps_present(self, items):
        assert items[0].signing_period_start is not None
        assert items[0].signing_period_end is not None

    def test_all_have_ids(self, items):
        for item in items:
            assert item.petition_id > 0

    def test_last_petition(self, items):
        assert items[3].petition_id == 184018
        assert "Alleinerziehende" in items[3].title


# ── Table parser ──────────────────────────────────────────────────


class TestParseTable:
    @pytest.fixture()
    def items(self):
        return parse_petition_table(_read("table.html"))

    def test_count(self, items):
        assert len(items) == 4

    def test_first_petition_id(self, items):
        assert items[0].petition_id == 188085

    def test_first_title(self, items):
        assert "§ 5a GmbHG" in items[0].title

    def test_first_category(self, items):
        assert items[0].category == "Gesellschaftsrecht"

    def test_first_signatures(self, items):
        assert items[0].signature_count == 13

    def test_first_forum_posts(self, items):
        assert items[0].forum_post_count == 10

    def test_timestamps(self, items):
        assert items[0].signing_period_start is not None
        assert items[0].signing_period_end is not None

    def test_days_remaining(self, items):
        assert items[0].days_remaining is not None


# ── Detail parser ─────────────────────────────────────────────────


class TestParseDetail:
    @pytest.fixture()
    def detail(self):
        return parse_petition_detail(_read("detail.html"))

    def test_petition_id(self, detail):
        assert detail.petition_id == 115574

    def test_title(self, detail):
        assert "Krebsvorsorge" in detail.title or "Zahlung" in detail.title

    def test_category(self, detail):
        assert "Krankenversicherung" in detail.category

    def test_petition_text_not_empty(self, detail):
        assert len(detail.petition_text) > 50

    def test_petitioner(self, detail):
        assert detail.petitioner == "--"

    def test_status(self, detail):
        assert detail.status  # non-empty

    def test_creation_date(self, detail):
        assert detail.creation_date == "03.09.2020"

    def test_signing_deadline(self, detail):
        assert detail.signing_deadline == "10.12.2020"

    def test_signature_count(self, detail):
        assert detail.signature_count > 0


# ── Forum parser ──────────────────────────────────────────────────


class TestParseForum:
    @pytest.fixture()
    def items(self):
        return parse_forum_comments(_read("forum.html"))

    def test_count(self, items):
        assert len(items) >= 2

    def test_first_thread_id(self, items):
        assert items[0].thread_id == 710878

    def test_first_author(self, items):
        assert items[0].author == "Si_Su"

    def test_first_date(self, items):
        assert items[0].date == "14.11.2020"

    def test_first_time(self, items):
        assert items[0].time == "19:41"

    def test_first_title(self, items):
        assert "Krebsvorsorge" in items[0].title or "Krankenversicherung" in items[0].title

    def test_first_thread_url(self, items):
        assert "Beitrag_710878" in items[0].thread_url

    def test_first_reply_count(self, items):
        assert items[0].reply_count == 3

    def test_last_reply_author(self, items):
        assert items[0].last_reply_author == "Pory02"

    def test_last_reply_date(self, items):
        assert items[0].last_reply_date is not None
        assert "10.12.2020" in items[0].last_reply_date


# ── Pagination ────────────────────────────────────────────────────


class TestPagination:
    def test_cards_pagination(self):
        total = parse_pagination(_read("cards.html"))
        assert total == 27

    def test_no_pagination(self):
        assert parse_pagination("<div>no pagination</div>") is None


# ── Signature count ───────────────────────────────────────────────


class TestSignatureCount:
    def test_plain_number(self):
        assert parse_signature_count("162") == 162

    def test_whitespace(self):
        assert parse_signature_count("  42  \n") == 42

    def test_empty(self):
        assert parse_signature_count("") == 0
