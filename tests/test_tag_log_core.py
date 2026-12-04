"""
Tests for tag_log_core.py, with the invented library from conftest.py (a
database FILE, so that tag_log.db can be created next to it).

Book 1 has isbn13 9780000000002 and the tags Mathematik and Physik; book 2 has
no ISBN, its photo 'rack_01 2026-02-16 21.29.43.jpg' as preferred cover, and
no tags.
"""

from contextlib import closing
from datetime import datetime

import pytest

from haddolib.tag_log_core import (
    BookNotFound,
    TagsChanged,
    connect_with_tag_log,
    mark_pulled,
    set_tags_logged,
    unpulled_entries,
)

NOW = datetime(2026, 12, 24, 18, 0, 0)
PHOTO = "rack_01 2026-02-16 21.29.43.jpg"


def _log_entries(conn) -> list[dict]:
    return [dict(row) for row in conn.execute("SELECT * FROM log.tag_log ORDER BY entry_id")]


def test_set_tags_logged_by_isbn13_writes_tags_and_log_entry(library_path) -> None:
    with closing(connect_with_tag_log(library_path)) as conn:
        # "physik" in lower case: the existing tag keeps its spelling "Physik".
        stored = set_tags_logged(conn, "9780000000002", None, ["Physik", "Mathematik"], ["physik", "Weihnachten"], NOW)
        conn.commit()

        assert stored == ["Physik", "Weihnachten"]
        assert _log_entries(conn) == [
            {
                "entry_id": 1,
                "logged_at": "2026-12-24T18:00:00",
                "isbn13": "9780000000002",
                "cover_ref": None,
                "tags_before": "Mathematik, Physik",
                "tags_after": "Physik, Weihnachten",
                "pulled_at": None,
            }
        ]
    assert library_path.with_name("tag_log.db").exists()


def test_set_tags_logged_finds_a_book_without_isbn_by_its_photo(library_path) -> None:
    with closing(connect_with_tag_log(library_path)) as conn:
        stored = set_tags_logged(conn, None, PHOTO, [], ["Fotobuch"], NOW)
        conn.commit()

        assert stored == ["Fotobuch"]
        entry = _log_entries(conn)[0]
        assert (entry["isbn13"], entry["cover_ref"]) == (None, PHOTO)


def test_set_tags_logged_refuses_when_the_tags_changed_meanwhile(library_path) -> None:
    with closing(connect_with_tag_log(library_path)) as conn:
        with pytest.raises(TagsChanged):
            set_tags_logged(conn, "9780000000002", None, ["Physik"], ["Physik", "Neu"], NOW)
        conn.rollback()

        assert _log_entries(conn) == []
        assert set_tags_logged(conn, "9780000000002", None, ["mathematik", "PHYSIK"], [], NOW) == []


@pytest.mark.parametrize(
    ("isbn13", "cover_ref"),
    [
        pytest.param("9789999999999", None, id="unknown_isbn13"),
        pytest.param(None, "no such photo.jpg", id="unknown_photo"),
        pytest.param(None, None, id="no_key"),
    ],
)
def test_set_tags_logged_refuses_an_unknown_book(library_path, isbn13, cover_ref) -> None:
    with closing(connect_with_tag_log(library_path)) as conn:
        with pytest.raises(BookNotFound):
            set_tags_logged(conn, isbn13, cover_ref, [], ["Neu"], NOW)


def test_set_tags_logged_refuses_a_tag_name_with_a_comma(library_path) -> None:
    with closing(connect_with_tag_log(library_path)) as conn:
        with pytest.raises(ValueError):
            set_tags_logged(conn, None, PHOTO, [], ["Krimi, Klassiker"], NOW)


def test_tag_change_and_log_entry_are_rolled_back_together(library_path) -> None:
    with closing(connect_with_tag_log(library_path)) as conn:
        set_tags_logged(conn, None, PHOTO, [], ["Fotobuch"], NOW)
        conn.rollback()

        assert _log_entries(conn) == []
        assert set_tags_logged(conn, None, PHOTO, [], ["Fotobuch"], NOW) == ["Fotobuch"]


def test_unpulled_entries_until_mark_pulled(library_path) -> None:
    with closing(connect_with_tag_log(library_path)) as conn:
        set_tags_logged(conn, "9780000000002", None, ["Mathematik", "Physik"], ["Physik"], NOW)
        set_tags_logged(conn, None, PHOTO, [], ["Fotobuch"], NOW)
        conn.commit()
        assert [entry["entry_id"] for entry in unpulled_entries(conn)] == [1, 2]

        assert mark_pulled(conn, 1, NOW) == 1
        conn.commit()
        assert [entry["entry_id"] for entry in unpulled_entries(conn)] == [2]
        assert _log_entries(conn)[0]["pulled_at"] == "2026-12-24T18:00:00"

        # Entry 1 is marked already: only entry 2 is counted.
        assert mark_pulled(conn, 2, NOW) == 1
        assert unpulled_entries(conn) == []


def test_mark_pulled_refuses_beyond_the_last_entry(library_path) -> None:
    with closing(connect_with_tag_log(library_path)) as conn:
        with pytest.raises(ValueError):
            mark_pulled(conn, 1, NOW)  # the log is still empty

        set_tags_logged(conn, None, PHOTO, [], ["Fotobuch"], NOW)
        with pytest.raises(ValueError):
            mark_pulled(conn, 2, NOW)
