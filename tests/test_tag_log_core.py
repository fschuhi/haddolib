"""
Tests for tag_log_core.py, with the invented library from conftest.py (a
database FILE, so that tag_log.db can be created next to it).

Book 1 has isbn13 9780000000002 and the tags Mathematik and Physik; book 2 has
no ISBN, its photo 'rack_01 2026-02-16 21.29.43.jpg' as preferred cover, and
no tags.

For apply_entries (the pull), the invented library stands for haddolib.db in
the VM, and the connection to it is called live, as in tools/pull_db.py; the
entries are written as GET /api/tag-log sends them.
"""

import shutil
from contextlib import closing
from datetime import datetime

import pytest

from haddolib.database import connect
from haddolib.tag_log_core import (
    BookNotFound,
    TagsChanged,
    append_pull_log,
    apply_entries,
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


# ---------------------------------------------------------------------------
# apply_entries -- the pull's end, in the VM
# ---------------------------------------------------------------------------

LOGGED_AT = "2026-12-24T18:00:00"


def _entry(entry_id: int, isbn13: str | None, cover_ref: str | None, tags_before: str, tags_after: str) -> dict:
    """An entry of tag_log.db as GET /api/tag-log sends it."""
    return {
        "entry_id": entry_id,
        "logged_at": LOGGED_AT,
        "isbn13": isbn13,
        "cover_ref": cover_ref,
        "tags_before": tags_before,
        "tags_after": tags_after,
    }


def _tags_of(conn, book_id: int) -> list[str]:
    """The book's tags, sorted as the app sorts them."""
    rows = conn.execute(
        "SELECT t.name FROM book_tag bt JOIN tag t ON t.tag_id = bt.tag_id "
        "WHERE bt.book_id = ? ORDER BY t.name COLLATE NOCASE",
        (book_id,),
    )
    return [row["name"] for row in rows]


def test_apply_entries_brings_a_tag_change_from_the_nas_to_the_live_database(library_path) -> None:
    # Two copies of the invented library: library.db plays haddolib.db on the NAS,
    # live.db plays haddolib.db in the VM.
    live_path = library_path.with_name("live.db")
    shutil.copy(library_path, live_path)

    with closing(connect_with_tag_log(library_path)) as nas:
        set_tags_logged(nas, "9780000000002", None, ["Mathematik", "Physik"], ["Physik", "Weihnachten"], NOW)
        nas.commit()
        entries = unpulled_entries(nas)

    with closing(connect(str(live_path))) as live:
        assert apply_entries(live, entries) == [
            "Entry 1, logged 2026-12-24T18:00:00: Über Bücher (isbn13 9780000000002): "
            "Mathematik, Physik -> Physik, Weihnachten"
        ]
        live.commit()
        assert _tags_of(live, 1) == ["Physik", "Weihnachten"]


def test_apply_entries_finds_a_book_without_isbn_by_its_photo(library_path) -> None:
    with closing(connect(str(library_path))) as live:
        assert apply_entries(live, [_entry(1, None, PHOTO, "", "Fotobuch")]) == [
            f"Entry 1, logged 2026-12-24T18:00:00: Ein Buch ohne ISBN (cover_ref {PHOTO}): (none) -> Fotobuch"
        ]
        assert _tags_of(live, 2) == ["Fotobuch"]


def test_apply_entries_applies_entries_for_one_book_one_after_another(library_path) -> None:
    # Entry 2's tags_before are entry 1's tags_after: it fits only after entry 1.
    entries = [
        _entry(1, "9780000000002", None, "Mathematik, Physik", "Physik"),
        _entry(2, "9780000000002", None, "Physik", "Physik, Weihnachten"),
    ]
    with closing(connect(str(library_path))) as live:
        assert len(apply_entries(live, entries)) == 2
        assert _tags_of(live, 1) == ["Physik", "Weihnachten"]


def test_apply_entries_compares_tags_before_without_order_or_case(library_path) -> None:
    with closing(connect(str(library_path))) as live:
        assert len(apply_entries(live, [_entry(1, "9780000000002", None, "physik, MATHEMATIK", "Physik")])) == 1
        assert _tags_of(live, 1) == ["Physik"]


def test_apply_entries_reports_a_book_whose_tags_changed(library_path) -> None:
    # haddolib.db in the VM has Mathematik and Physik; the entry expected Physik only.
    entry = _entry(7, "9780000000002", None, "Physik", "Physik, Weihnachten")
    with closing(connect(str(library_path))) as live:
        with pytest.raises(TagsChanged) as raised:
            apply_entries(live, [entry])

    assert str(raised.value) == (
        "Entry 7, logged 2026-12-24T18:00:00: Über Bücher (isbn13 9780000000002)\n"
        "  tags before (expected): Physik\n"
        "  tags now:               Mathematik, Physik\n"
        "  tags after (to set):    Physik, Weihnachten"
    )


def test_apply_entries_applies_nothing_once_the_caller_rolls_back(library_path) -> None:
    entries = [
        _entry(1, "9780000000002", None, "Mathematik, Physik", "Physik"),  # fits
        _entry(2, None, PHOTO, "Krimi", "Krimi, Klassiker"),  # book 2 has no tags
    ]
    with closing(connect(str(library_path))) as live:
        with pytest.raises(TagsChanged):
            apply_entries(live, entries)
        live.rollback()

        assert _tags_of(live, 1) == ["Mathematik", "Physik"]
        assert _tags_of(live, 2) == []


def test_apply_entries_reports_an_entry_without_a_book(library_path) -> None:
    with closing(connect(str(library_path))) as live:
        with pytest.raises(BookNotFound) as raised:
            apply_entries(live, [_entry(3, "9789999999999", None, "", "Neu")])

    assert str(raised.value) == "Entry 3, logged 2026-12-24T18:00:00: 0 books with isbn13 9789999999999"


def test_apply_entries_without_entries_changes_nothing(library_path) -> None:
    with closing(connect(str(library_path))) as live:
        assert apply_entries(live, []) == []
        assert _tags_of(live, 1) == ["Mathematik", "Physik"]


def test_append_pull_log_adds_each_pull_at_the_end(tmp_path) -> None:
    # The folder does not exist yet: append_pull_log creates it.
    path = tmp_path / "output" / "pull.log"

    append_pull_log(path, ["Entry 1: Über Bücher: Physik -> Mathematik, Physik"], NOW)
    append_pull_log(path, ["Entry 2: A", "Entry 3: B"], NOW)

    assert path.read_text(encoding="utf-8") == (
        "Pull 2026-12-24T18:00:00, 1 entry:\n"
        "  Entry 1: Über Bücher: Physik -> Mathematik, Physik\n"
        "Pull 2026-12-24T18:00:00, 2 entries:\n"
        "  Entry 2: A\n"
        "  Entry 3: B\n"
    )
