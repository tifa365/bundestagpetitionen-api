"""Client unit tests — cookie jar persistence."""

from __future__ import annotations

import json
from pathlib import Path

from bundestag_petitions.client import PetitionClient


class TestCookieJarPersistence:
    def test_save_and_load(self, tmp_path: Path):
        jar = tmp_path / "cookies.json"

        # Create a client, inject a cookie, close (saves)
        c1 = PetitionClient(cookie_jar=jar)
        c1._http.cookies.set("JSESSIONID", "abc123")
        c1._http.cookies.set("SERVERID", "s070047")
        c1.close()

        assert jar.exists()
        data = json.loads(jar.read_text())
        assert data["JSESSIONID"] == "abc123"
        assert data["SERVERID"] == "s070047"

        # Second client loads from the same jar
        c2 = PetitionClient(cookie_jar=jar)
        assert c2._http.cookies.get("JSESSIONID") == "abc123"
        assert c2._http.cookies.get("SERVERID") == "s070047"
        assert c2._bootstrapped is True
        c2.close()

    def test_no_cookie_jar(self):
        c = PetitionClient()
        assert c._cookie_jar is None
        c.close()  # should not error

    def test_missing_jar_file(self, tmp_path: Path):
        jar = tmp_path / "nonexistent.json"
        c = PetitionClient(cookie_jar=jar)
        assert c._bootstrapped is False
        c.close()

    def test_corrupt_jar_file(self, tmp_path: Path):
        jar = tmp_path / "bad.json"
        jar.write_text("not json at all {{{")
        c = PetitionClient(cookie_jar=jar)
        assert c._bootstrapped is False
        c.close()

    def test_creates_parent_dirs(self, tmp_path: Path):
        jar = tmp_path / "sub" / "dir" / "cookies.json"
        c = PetitionClient(cookie_jar=jar)
        c._http.cookies.set("test", "value")
        c.close()
        assert jar.exists()

    def test_context_manager(self, tmp_path: Path):
        jar = tmp_path / "cookies.json"
        with PetitionClient(cookie_jar=jar) as c:
            c._http.cookies.set("foo", "bar")
        # After exiting context manager, cookies should be saved
        assert jar.exists()
        data = json.loads(jar.read_text())
        assert data["foo"] == "bar"
