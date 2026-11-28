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
