"""
tests/test_isbndb_utils.py -- Tests for the ISBNdb selection helpers
(extract_year, select_best_matching_year), the bulk-response helper
(records_by_isbn13) and the unit conversion (dimension_values) in isbndb_utils.py. fetch_by_isbn13() does the network
call and is tested manually.

extract_dimensions() and extract_record() are not yet covered here -- this
file targets only the new year-aware selection logic added this session.

The two-edition fixture below is a trimmed real API response (query: "Dalai
Lama+Thupten Jinpa: The Union of Bliss and Emptiness", no year param), kept
as a genuine specimen rather than a synthetic one: two real editions of the
same book, 21 years apart, neither with a placeholder cover.
"""

import pytest

from haddolib.isbndb_utils import (
    dimension_values,
    extract_year,
    records_by_isbn13,
    select_best_matching_year,
)

# ---------------------------------------------------------------------------
# Fixture: real two-edition API response (year param omitted), trimmed to
# the fields select_best_matching_year() and select_best() actually read.
# ---------------------------------------------------------------------------

_SHAMBHALA_2009 = {
    "title": "The Union of Bliss and Emptiness Teachings on the Practice of Guru Yoga",
    "isbn13": "9781559393218",
    "date_published": "2009-04-16",
    "image": "https://images.isbndb.com/covers/5410213482743.jpg",
}

_SNOW_LION_1988 = {
    "title": "The Union of Bliss and Emptiness: A Commentary on Guru Yoga Practice",
    "isbn13": "9780937938690",
    "date_published": "1988-01-01",
    "image": "https://images.isbndb.com/covers/25910313482521.jpg",
}

_TWO_EDITIONS = [_SHAMBHALA_2009, _SNOW_LION_1988]


# ---------------------------------------------------------------------------
# extract_year()
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "date_published, expected_year",
    [
        ("", ""),
        ("1991", "1991"),
        ("2007-05", "2007"),
        ("2006-05-02", "2006"),
    ],
)
def test_extract_year(date_published, expected_year) -> None:
    assert extract_year(date_published) == expected_year


# ---------------------------------------------------------------------------
# select_best_matching_year()
# ---------------------------------------------------------------------------

def test_select_best_matching_year_finds_match() -> None:
    # Only the Shambhala 2009 edition matches -- it's selected, and
    # year_matched confirms the match rather than a coincidental first-pick.
    record, year_matched = select_best_matching_year(_TWO_EDITIONS, "2009")
    assert record["isbn13"] == "9781559393218"
    assert year_matched == "2009"


def test_select_best_matching_year_falls_back_when_year_absent() -> None:
    # Neither edition is from 1975 -- falls back to select_best() over the
    # full list, which returns the first record (neither cover is a
    # placeholder). year_matched is empty: the pick is not year-backed.
    record, year_matched = select_best_matching_year(_TWO_EDITIONS, "1975")
    assert record["isbn13"] == "9781559393218"
    assert year_matched == ""


def test_select_best_matching_year_empty_records() -> None:
    assert select_best_matching_year([], "2009") == (None, "")


def test_select_best_matching_year_no_year_requested() -> None:
    # A falsy year skips filtering entirely -- same fallback path as the
    # year-absent case above, exercised via the empty-string input that
    # isbndb_synopsis.py would pass when year_searched is unknown.
    record, year_matched = select_best_matching_year(_TWO_EDITIONS, "")
    assert record["isbn13"] == "9781559393218"
    assert year_matched == ""


# ---------------------------------------------------------------------------
# records_by_isbn13()
# ---------------------------------------------------------------------------

def test_records_by_isbn13_keys_by_isbn13() -> None:
    data = {"requested": 2, "data": [_SHAMBHALA_2009, _SNOW_LION_1988]}
    result = records_by_isbn13(data)
    assert list(result) == ["9781559393218", "9780937938690"]
    assert result["9780937938690"] is _SNOW_LION_1988


def test_records_by_isbn13_falls_back_to_isbn() -> None:
    record = {"title": "No isbn13 field", "isbn": "9781559393218"}
    assert records_by_isbn13({"data": [record]}) == {"9781559393218": record}


def test_records_by_isbn13_skips_records_without_isbn() -> None:
    data = {"data": [{"title": "No ISBN at all"}, _SHAMBHALA_2009]}
    assert list(records_by_isbn13(data)) == ["9781559393218"]


def test_records_by_isbn13_without_data_is_empty() -> None:
    # ISBNdb answers a request for unknown books without a 'data' list.
    assert records_by_isbn13({}) == {}
    assert records_by_isbn13({"requested": 1, "data": []}) == {}


# ---------------------------------------------------------------------------
# dimension_values()
# ---------------------------------------------------------------------------

def test_dimension_values_converts_inches_and_pounds() -> None:
    structured = {
        "height": {"value": 7.4803, "unit": "Inches"},
        "length": {"value": 4.92125, "unit": "inches"},
        "width": {"value": 0.51181, "unit": "Inches"},
        "weight": {"value": 2.7337320488, "unit": "Pounds"},
    }
    assert dimension_values(structured) == (19.0, 12.5, 1.3, 1.24)


def test_dimension_values_missing_or_unknown_is_none() -> None:
    structured = {"height": {"value": 3, "unit": "furlong"}}
    assert dimension_values(structured) == (None, None, None, None)
