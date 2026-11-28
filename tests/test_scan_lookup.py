"""
tests/test_scan_lookup.py -- Tests for the pure helpers of scripts/scan_lookup.py
(read_scan_sheet, classify_isbn, book_fields). The script lives outside the
package, so it is loaded by path.

One test per real trap or decision, not one per detail.
"""

import importlib.util
from pathlib import Path

import pytest
from openpyxl import Workbook

from haddolib.snapshot_core import SNAPSHOT_FIELDS

_SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "scan_lookup.py"
_spec = importlib.util.spec_from_file_location("scan_lookup", _SCRIPT)
script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(script)


# ---------------------------------------------------------------------------
# read_scan_sheet()
# ---------------------------------------------------------------------------

def test_read_scan_sheet_finds_columns_by_name_and_skips_empty_rows(tmp_path) -> None:
    wb = Workbook()
    for row in [
        ["isbn", "comment", "position", "bin_label", "space_label", "room"],
        ["9783446195134", "whatever", 1.5, "box 01", "rack 15", "Magazin"],
        [None, None, None, None, None, None],
    ]:
        wb.active.append(row)
    path = tmp_path / "scan.xlsx"
    wb.save(path)
    assert script.read_scan_sheet(path) == [
        {"room": "Magazin", "space_label": "rack 15", "bin_label": "box 01", "position": 1.5,
         "isbn": "9783446195134"},
    ]


def test_read_scan_sheet_missing_column_raises(tmp_path) -> None:
    wb = Workbook()
    wb.active.append(["room", "space_label", "bin_label", "isbn"])
    path = tmp_path / "scan.xlsx"
    wb.save(path)
    with pytest.raises(ValueError, match="position"):
        script.read_scan_sheet(path)


# ---------------------------------------------------------------------------
# classify_isbn()
# ---------------------------------------------------------------------------

def test_classify_empty() -> None:
    assert script.classify_isbn(None) == (script.KIND_EMPTY, None)


def test_classify_isbn13_with_hyphens() -> None:
    assert script.classify_isbn("978-3-446-19513-4") == (script.KIND_VALID, "9783446195134")


def test_classify_isbn10_with_x_becomes_isbn13() -> None:
    assert script.classify_isbn("080442957X") == (script.KIND_VALID, "9780804429573")


def test_classify_isbn_that_excel_stored_as_number() -> None:
    assert script.classify_isbn(9783446195134.0) == (script.KIND_VALID, "9783446195134")


def test_classify_wrong_check_digit_keeps_value_as_scanned() -> None:
    assert script.classify_isbn("978-3-446-19513-5") == (script.KIND_INVALID, "978-3-446-19513-5")


def test_classify_note_is_text() -> None:
    assert script.classify_isbn("Goethe blue linen") == (script.KIND_TEXT, "Goethe blue linen")


# ---------------------------------------------------------------------------
# book_fields()
# ---------------------------------------------------------------------------

# A real ISBNdb record (9783791311067, fetched 2026-11-28), image_original shortened.
_KUNSTSAMMLUNG = {
    "title": "La Kunstsammlung Nordrhein-Westfalen, Düsseldorf",
    "title_long": "La Kunstsammlung Nordrhein-Westfalen, Düsseldorf",
    "isbn": "9783791311067",
    "isbn13": "9783791311067",
    "isbn10": "3791311069",
    "binding": "Paperback",
    "publisher": "Prestel",
    "language": "fra",
    "date_published": "1990-01-01",
    "pages": 125,
    "dimensions_structured": {"height": {"value": 9.45, "unit": "inches"}},
    "image": "https://images.isbndb.com/covers/24471443483537.jpg",
    "image_original": "https://images.isbndb.com/covers/original/24471443483537.jpg?key=...",
    "authors": ["Schmalenbach, Werner"],
    "subjects": ["Kunstsammlung Nordrhein-Westfalen (Düsseldorf, Allemagne)"],
    "other_isbns": [],
    "thema": [{"code": "A", "name": "The Arts", "type": "subject", "main": True}],
    "genres": ["Arts"],
}


def test_book_fields_real_record() -> None:
    assert script.book_fields(_KUNSTSAMMLUNG) == {
        "title":          "La Kunstsammlung Nordrhein-Westfalen, Düsseldorf",
        "title_long":     "La Kunstsammlung Nordrhein-Westfalen, Düsseldorf",
        "subtitle":       None,
        "authors":        "Schmalenbach, Werner",
        "publisher":      "Prestel",
        "date_published": "1990-01-01",
        "edition":        None,
        "pages":          125,
        "binding":        "Paperback",
        "language":       "fra",
        "dimensions":     None,
        "height_cm":      24.0,
        "length_cm":      None,
        "width_cm":       None,
        "weight_kg":      None,
        "subjects":       None,
        "dewey_decimal":  None,
        "isbn10":         "3791311069",
    }


def test_book_fields_are_snapshot_columns() -> None:
    assert set(script.book_fields({})) <= set(SNAPSHOT_FIELDS)


def test_book_fields_authors_with_commas_joined_with_slash() -> None:
    record = {"authors": ["Johnson, Spencer", "Wilson, Larry"]}
    assert script.book_fields(record)["authors"] == "Johnson, Spencer / Wilson, Larry"


def test_book_fields_dewey_with_slashes_joined_with_comma() -> None:
    record = {"dewey_decimal": ["813/.54", "813.54"]}
    assert script.book_fields(record)["dewey_decimal"] == "813/.54, 813.54"


# ---------------------------------------------------------------------------
# main(): the whole run, with a fake ISBNdb
# ---------------------------------------------------------------------------

def _run_main(tmp_path, monkeypatch, fake_fetch) -> Path:
    """Write a scan sheet with one row per case, run main() with fake_fetch as ISBNdb."""
    wb = Workbook()
    for row in [
        ["room", "space_label", "bin_label", "position", "isbn"],
        ["Magazin", "rack 15", "box 01", 1, "9783791311067"],       # on ISBNdb, cover
        ["Magazin", "rack 15", "box 01", 2, "0306406152"],          # on ISBNdb, no cover (ISBN-10)
        ["Magazin", "rack 15", "box 01", 3, "9783446195134"],       # valid, not on ISBNdb
        ["Magazin", "rack 15", "box 01", 4, "978-3-446-19513-5"],   # invalid
        ["Magazin", "rack 15", "box 01", 5, "Goethe blue linen"],   # note
        ["Magazin", "rack 15", "box 01", 6, None],                  # empty
    ]:
        wb.active.append(row)
    scan_path = tmp_path / "rack_15.xlsx"
    wb.save(scan_path)

    monkeypatch.chdir(tmp_path)    # no real .env
    monkeypatch.setenv("ISBNDB_API_KEY", "fake")
    monkeypatch.setattr(script, "fetch_by_isbn13", fake_fetch)
    monkeypatch.setattr("sys.argv", ["scan_lookup.py", "-i", str(scan_path),
                                     "--output-dir", str(tmp_path / "output"),
                                     "--synopses-dir", str(tmp_path / "synopses")])
    script.main()
    return tmp_path


def test_main_writes_lookup_sheet_cover_urls_and_synopses(tmp_path, monkeypatch) -> None:
    def fake_fetch(isbn13s: list[str], api_key: str) -> dict[str, dict]:
        assert isbn13s == ["9783791311067", "9780306406157", "9783446195134"]
        return {
            "9783791311067": {**_KUNSTSAMMLUNG, "synopsis": "Eine Sammlung."},
            "9780306406157": {"title": "No cover here", "isbn10": "0306406152"},
        }

    out = _run_main(tmp_path, monkeypatch, fake_fetch)

    from openpyxl import load_workbook
    sheet = list(load_workbook(out / "output" / "rack_15_lookup.xlsx").active.values)
    header, rows = list(sheet[0]), [dict(zip(sheet[0], r)) for r in sheet[1:]]
    assert header == SNAPSHOT_FIELDS

    columns = ["position", "isbn13", "book_status", "book_note", "revision_source", "cover_ref", "cover_status"]
    assert [tuple(r[c] for c in columns) for r in rows] == [
        (1, "9783791311067", "ready", None, "isbndb", _KUNSTSAMMLUNG["image"], "unreviewed"),
        (2, "9780306406157", "needs_cover", None, "isbndb", None, None),
        (3, "9783446195134", "not_in_isbndb", None, None, None, None),
        (4, "978-3-446-19513-5", "check_isbn", None, None, None, None),
        (5, None, "no_isbn", "Goethe blue linen", None, None, None),
        (6, None, "no_isbn", None, None, None, None),
    ]
    assert all(r["room"] == "Magazin" and r["bin_label"] == "box 01" for r in rows)

    assert (out / "output" / "rack_15_cover_urls.txt").read_text() == _KUNSTSAMMLUNG["image"] + "\n"

    synopses = out / "synopses"
    assert (synopses / "9783791311067.txt").read_text(encoding="utf-8-sig") == "Eine Sammlung."
    assert (synopses / "9780306406157.txt").read_bytes() == b""
    assert (synopses / "9783446195134.txt").read_bytes() == b""


def test_main_failed_isbndb_call_writes_nothing(tmp_path, monkeypatch) -> None:
    import requests

    def failing_fetch(isbn13s: list[str], api_key: str) -> dict[str, dict]:
        raise requests.ConnectionError("VPN down")

    with pytest.raises(SystemExit) as exit_info:
        _run_main(tmp_path, monkeypatch, failing_fetch)
    assert exit_info.value.code == 1
    assert not (tmp_path / "output").exists()
    assert not (tmp_path / "synopses").exists()
