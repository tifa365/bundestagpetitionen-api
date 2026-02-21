"""URL builder and parser unit tests."""

from __future__ import annotations

import pytest

from bundestag_petitions._urls import (
    BASE_URL,
    build_dot_params,
    bootstrap_url,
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
from bundestag_petitions.models import PetitionStatus


# ── encode_dot_value ─────────────────────────────────────────────


class TestEncodeDotValue:
    def test_plain_text(self):
        assert encode_dot_value("Frauen") == "Frauen"

    def test_spaces(self):
        assert encode_dot_value("a b") == "a%20b"

    def test_umlauts(self):
        encoded = encode_dot_value("Männer")
        assert "." not in encoded
        assert "M" in encoded

    def test_plus(self):
        assert encode_dot_value("+") == "%2B"

    def test_percent(self):
        assert encode_dot_value("100%") == "100%25"

    def test_slash(self):
        assert encode_dot_value("a/b") == "a%2Fb"

    def test_dot_raises(self):
        with pytest.raises(ValueError, match="Dots"):
            encode_dot_value("v1.0")


# ── build_dot_params ─────────────────────────────────────────────


class TestBuildDotParams:
    def test_single_pair(self):
        assert build_dot_params([("key", "val")]) == "key.val"

    def test_multiple_pairs(self):
        result = build_dot_params([("a", "1"), ("b", "2")])
        assert result == "a.1.b.2"

    def test_duplicate_key_raises(self):
        with pytest.raises(ValueError, match="Duplicate"):
            build_dot_params([("a", "1"), ("a", "2")])

    def test_empty(self):
        assert build_dot_params([]) == ""


# ── make_listing_params ──────────────────────────────────────────


class TestMakeListingParams:
    def test_defaults(self):
        params = make_listing_params(status=2)
        assert ("ssi", "true") in params
        assert ("status", "2") in params
        assert ("page", "0") in params
        assert ("batchsize", "10") in params

    def test_custom_page_and_batchsize(self):
        params = make_listing_params(status=3, page=2, batchsize=12)
        assert ("page", "2") in params
        assert ("batchsize", "12") in params

    def test_with_sort(self):
        params = make_listing_params(status=2, sort="mitzeichnung")
        assert ("sort", "mitzeichnung") in params

    def test_invalid_batchsize_raises(self):
        with pytest.raises(ValueError, match="batchsize"):
            make_listing_params(status=2, batchsize=5)


# ── URL builders ─────────────────────────────────────────────────


class TestListingUrl:
    def test_signing_cards(self):
        url = listing_url(2, "cards", "ssi.true.status.2.page.0.batchsize.10")
        assert url.startswith(BASE_URL)
        assert "mz.nc.content.teaser-petitionen-cards" in url
        assert "$$$" in url
        assert url.endswith(".html")

    def test_completed_table(self):
        url = listing_url(4, "table", "ssi.true.status.4.page.0.batchsize.4")
        assert "mz.nc.abgeschlossen.content.teaser-petitionen-table" in url


class TestSearchUrl:
    def test_signing(self):
        url = search_url(2, "ssi.true.status.2.page.0.batchsize.10")
        assert "suche.content.teaser-petitionen-cards" in url

    def test_review(self):
        url = search_url(3, "ssi.true.status.3.page.0.batchsize.10")
        assert "suche.pruefung.content.teaser-petitionen-cards" in url

    def test_completed_raises(self):
        with pytest.raises(ValueError, match="status 2 or 3"):
            search_url(4, "any")


class TestPetitionDetailUrl:
    def test_format(self):
        url = petition_detail_url(2020, 9, 3, 115574)
        assert url == f"{BASE_URL}/petitionen/_2020/_09/_03/Petition_115574.nc.html"

    def test_zero_padding(self):
        url = petition_detail_url(2025, 1, 5, 188000)
        assert "/_01/_05/" in url


class TestSignatureCountUrl:
    def test_format(self):
        url = signature_count_url(2020, 9, 3, 115574)
        assert "Petition_115574.mzanzahl" in url
        assert "$$$" in url


class TestForumCommentsUrl:
    def test_format(self):
        url = forum_comments_url(2020, 9, 3, 115574, 0)
        assert "forum.kommentare.table" in url
        assert "page.0" in url


class TestForumPostUrl:
    def test_format(self):
        url = forum_post_url(2020, 9, 3, 115574, 710878)
        assert "Beitrag_710878.nc.html" in url


class TestPetitionPdfUrl:
    def test_format(self):
        url = petition_pdf_url(115574)
        assert url == f"{BASE_URL}/epet/petition/pdfdownload?petition=115574"


class TestUserSettingsUrl:
    def test_format(self):
        url = user_settings_url(2)
        assert "jsUpdateUSetting" in url
        assert "petstatus.2" in url


class TestBootstrapUrl:
    def test_format(self):
        url = bootstrap_url()
        assert url == f"{BASE_URL}/epet/petuebersicht/mz.nc.html"


# ── parse_petition_url ───────────────────────────────────────────


class TestParsePetitionUrl:
    def test_standard_path(self):
        url = "/petitionen/_2020/_09/_03/Petition_115574.nc.html"
        assert parse_petition_url(url) == (2020, 9, 3, 115574)

    def test_content_path(self):
        url = "/content/petitionen/_2020/_09/_03/Petition_115574.nc.html"
        assert parse_petition_url(url) == (2020, 9, 3, 115574)

    def test_full_url(self):
        url = f"{BASE_URL}/petitionen/_2025/_10/_09/Petition_188085.nc.html"
        assert parse_petition_url(url) == (2025, 10, 9, 188085)

    def test_percent_encoded_dollars(self):
        url = "/petitionen/_2020/_09/_03/Petition_115574.mzanzahl.%24%24%24.ssi.true.html"
        assert parse_petition_url(url) == (2020, 9, 3, 115574)

    def test_no_match(self):
        assert parse_petition_url("/epet/startseite.html") is None

    def test_garbage(self):
        assert parse_petition_url("not a url at all") is None
