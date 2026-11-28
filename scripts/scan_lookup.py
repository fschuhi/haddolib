#!/usr/bin/env python3
"""
scan_lookup.py -- Turn a scan sheet into a lookup sheet.

A scan sheet is an xlsx with one row per scanned book and the columns room,
space_label, bin_label, position and isbn. The isbn cell holds what was scanned
or typed in Notepad++: an ISBN-13, an ISBN-10, a short text to recognise a book
without a barcode, or nothing.

The script looks up every valid ISBN on ISBNdb (bulk calls of up to 100) and
writes, next to each other in data/output/:

  <name>_lookup.xlsx      -- the lookup sheet: one row per scan row, with the
                             snapshot columns, so it can be imported as it is
  <name>_cover_urls.txt   -- the cover URLs, one per line, for cover_download.py

It also writes the synopsis of every looked-up ISBN to data/synopses/<isbn13>.txt
(UTF-8 with BOM; an empty file means "looked up, nothing found"), unless that
file already exists.

The state of each row is in its status fields; see lookup_row() for the cases.

A failed ISBNdb call (network, VPN, quota) stops the run with exit code 1
before anything is written.

API key is read from the environment variable ISBNDB_API_KEY,
or from a .env file in the current working directory.

Usage:
    python scripts/scan_lookup.py -i data/input/rack_15.xlsx
"""

import argparse
import os
import sys
import time
from collections import Counter
from pathlib import Path

import requests
from dotenv import load_dotenv
from openpyxl import load_workbook

from haddolib.common import as_text, is_valid_isbn10, is_valid_isbn13, isbn10_to_isbn13, write_xlsx
from haddolib.isbndb_utils import BATCH_SIZE, dimension_values, fetch_by_isbn13
from haddolib.snapshot_core import SNAPSHOT_FIELDS

# --- Constants ---

SCAN_COLUMNS = ["room", "space_label", "bin_label", "position", "isbn"]

# The kinds classify_isbn() returns.
KIND_EMPTY = "empty"        # nothing in the cell
KIND_TEXT = "text"          # a note to recognise the book, not an ISBN
KIND_INVALID = "invalid"    # looks like an ISBN, but fails the check digit or the length
KIND_VALID = "valid"        # a valid ISBN-13 or ISBN-10, returned as ISBN-13

# Separators for ISBNdb lists that become one text cell. ISBNdb now gives
# authors as "Last, First", so a comma cannot separate them. Dewey numbers
# contain "/" but never a comma.
AUTHORS_SEPARATOR = " / "
DEWEY_SEPARATOR = ", "

OUTPUT_DIR = Path("data/output")
SYNOPSES_DIR = Path("data/synopses")
BATCH_DELAY_S = 1.1    # Basic plan: 1 call per second; slight margin


# --- Reading the scan sheet ---

def read_scan_sheet(xlsx_path: Path) -> list[dict]:
    """
    Read the first sheet of a scan sheet xlsx and return one dict per book row,
    with the keys of SCAN_COLUMNS, in sheet order.

    Columns are found by header name, so their order does not matter and extra
    columns are ignored. Rows whose five scan columns are all empty are skipped:
    Excel often keeps such rows at the end of a sheet.

    Values: room, space_label and bin_label become text (blank -> None). position
    stays a number if the cell holds one; anything else is kept as text, so a
    wrong value stays visible and the database import rejects it. isbn is the raw
    cell value, for classify_isbn().

    Formulas are read as their last computed values (data_only=True), so a
    location filled in by formula works.

    Raises ValueError if one of the SCAN_COLUMNS is missing from the header row.
    """
    wb = load_workbook(xlsx_path, read_only=True, data_only=True)
    try:
        rows = wb.worksheets[0].iter_rows(values_only=True)
        header = [as_text(h) for h in next(rows, ())]
        missing = [name for name in SCAN_COLUMNS if name not in header]
        if missing:
            raise ValueError(f"{xlsx_path}: column(s) {missing!r} not found in the header row")
        index = {name: header.index(name) for name in SCAN_COLUMNS}

        scan_rows: list[dict] = []
        for row in rows:
            cells = {name: row[i] if i < len(row) else None for name, i in index.items()}
            if all(as_text(value) is None for value in cells.values()):
                continue
            position = cells["position"]
            scan_rows.append({
                "room":        as_text(cells["room"]),
                "space_label": as_text(cells["space_label"]),
                "bin_label":   as_text(cells["bin_label"]),
                "position":    position if isinstance(position, (int, float)) else as_text(position),
                "isbn":        cells["isbn"],
            })
        return scan_rows
    finally:
        wb.close()


# --- Classifying the isbn cell ---

def _is_isbn_candidate(compact: str) -> bool:
    """True if compact is digits only, or 9 digits followed by 'X' (an ISBN-10 check digit)."""
    if compact.isdigit():
        return True
    return len(compact) == 10 and compact[:9].isdigit() and compact[9] == "X"


def classify_isbn(value) -> tuple[str, str | None]:
    """
    Classify one isbn cell of a scan sheet. Returns (kind, value):

      (KIND_EMPTY,   None)     -- the cell is empty or blank
      (KIND_TEXT,    text)     -- a note, e.g. "Goethe blue linen"; goes to book_note
      (KIND_INVALID, scanned)  -- an ISBN candidate that is not a valid ISBN; the
                                  value as scanned (trimmed), for isbn13
      (KIND_VALID,   isbn13)   -- a valid ISBN-13, or a valid ISBN-10 converted to
                                  ISBN-13; hyphens and spaces removed

    An ISBN candidate is what is left after removing hyphens and spaces, if it is
    digits only, or 9 digits followed by X. So a note made only of digits (e.g.
    "1808") counts as a candidate and comes back as invalid, which is easy to
    spot in the lookup sheet.

    A number cell (an ISBN that Excel stored as a number) is turned back into
    its digits: 9783446195134.0 -> "9783446195134". A lost leading zero of an
    ISBN-10 cannot be restored; such a value comes back as invalid.
    """
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = as_text(value)
    if text is None:
        return KIND_EMPTY, None

    compact = text.replace("-", "").replace(" ", "").upper()
    if not _is_isbn_candidate(compact):
        return KIND_TEXT, text
    if is_valid_isbn13(compact):
        return KIND_VALID, compact
    if is_valid_isbn10(compact):
        return KIND_VALID, isbn10_to_isbn13(compact)
    return KIND_INVALID, text


# --- Book details from an ISBNdb record ---

def _joined(value, separator: str) -> str | None:
    """
    A list becomes its non-empty entries joined with separator; a single value
    becomes trimmed text. Nothing left -> None.
    """
    if isinstance(value, list):
        entries = [text for text in (as_text(v) for v in value) if text is not None]
        return separator.join(entries) if entries else None
    return as_text(value)


def _whole_number(value) -> int | None:
    """An int, or a text of digits, becomes an int; anything else -> None."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    text = as_text(value)
    return int(text) if text is not None and text.isdigit() else None


def book_fields(record: dict) -> dict:
    """
    Return the book-detail columns of a lookup sheet row for one ISBNdb record.

    Values are written into xlsx cells as they are, so their type matters:
    numbers are numbers (pages, height_cm, length_cm, width_cm, weight_kg),
    everything else is text, and a missing value is None (an empty cell).

    - authors: joined with AUTHORS_SEPARATOR
    - dewey_decimal: joined with DEWEY_SEPARATOR, if ISBNdb sends it at all
    - subtitle: always None, ISBNdb has no such field
    - edition, subjects: always None; both are to leave the database
    - other fields ISBNdb sends (thema, genres, synopsis, ...) are not read here

    isbn13 and the cover and status columns are not part of the book details;
    the caller sets them.
    """
    height_cm, length_cm, width_cm, weight_kg = dimension_values(record.get("dimensions_structured") or {})
    return {
        "title":          as_text(record.get("title")),
        "title_long":     as_text(record.get("title_long")),
        "subtitle":       None,
        "authors":        _joined(record.get("authors"), AUTHORS_SEPARATOR),
        "publisher":      as_text(record.get("publisher")),
        "date_published": as_text(record.get("date_published")),
        "edition":        None,
        "pages":          _whole_number(record.get("pages")),
        "binding":        as_text(record.get("binding")),
        "language":       as_text(record.get("language")),
        "dimensions":     as_text(record.get("dimensions")),
        "height_cm":      height_cm,
        "length_cm":      length_cm,
        "width_cm":       width_cm,
        "weight_kg":      weight_kg,
        "subjects":       None,
        "dewey_decimal":  _joined(record.get("dewey_decimal"), DEWEY_SEPARATOR),
        "isbn10":         as_text(record.get("isbn10")),
    }


# --- One lookup sheet row ---

def lookup_row(scan_row: dict, records: dict[str, dict]) -> dict:
    """
    Turn one scan row into one lookup sheet row with the SNAPSHOT_FIELDS columns.

    records is ISBNdb's answer, {isbn13: record}, as fetch_by_isbn13() returns it.
    The location columns are copied in every case. The cases:

      isbn empty            -> book_status no_isbn
      isbn is a note        -> book_status no_isbn, the note in book_note
      isbn invalid          -> book_status check_isbn, the value as scanned in isbn13
      valid, not on ISBNdb  -> book_status not_in_isbndb
      on ISBNdb, cover      -> book_status ready, book details, revision isbndb /
                               bulk import, cover URL / isbndb / unreviewed
      on ISBNdb, no cover   -> book_status needs_cover, book details, revision
                               isbndb / bulk import, no cover

    The cover URL is ISBNdb's "image" only. "image_original" carries a key that
    expires, so it is no use as a lasting cover_ref.
    """
    row: dict = {name: None for name in SNAPSHOT_FIELDS}
    for name in ("room", "space_label", "bin_label", "position"):
        row[name] = scan_row[name]

    kind, value = classify_isbn(scan_row["isbn"])
    if kind == KIND_EMPTY:
        row["book_status"] = "no_isbn"
        return row
    if kind == KIND_TEXT:
        row["book_status"] = "no_isbn"
        row["book_note"] = value
        return row

    row["isbn13"] = value
    if kind == KIND_INVALID:
        row["book_status"] = "check_isbn"
        return row

    record = records.get(value)
    if record is None:
        row["book_status"] = "not_in_isbndb"
        return row

    row.update(book_fields(record))
    row["revision_source"] = "isbndb"
    row["revision_comment"] = "bulk import"
    cover_url = as_text(record.get("image"))
    if cover_url is None:
        row["book_status"] = "needs_cover"
        return row
    row["book_status"] = "ready"
    row["cover_ref"] = cover_url
    row["cover_source"] = "isbndb"
    row["cover_status"] = "unreviewed"
    return row


# --- Network and files ---

def fetch_all(isbn13s: list[str], api_key: str) -> dict[str, dict]:
    """
    Fetch ISBNdb records for all isbn13s, BATCH_SIZE per call, one call per
    BATCH_DELAY_S. A failed call raises (see fetch_by_isbn13()).
    """
    records: dict[str, dict] = {}
    batches = [isbn13s[i:i + BATCH_SIZE] for i in range(0, len(isbn13s), BATCH_SIZE)]
    for n, batch in enumerate(batches, start=1):
        print(f"[INFO] ISBNdb call {n}/{len(batches)} ({len(batch)} ISBNs) ...", file=sys.stderr)
        records.update(fetch_by_isbn13(batch, api_key))
        if n < len(batches):
            time.sleep(BATCH_DELAY_S)
    return records


def write_synopses(isbn13s: list[str], records: dict[str, dict], synopses_dir: Path) -> int:
    """
    Write <isbn13>.txt for every looked-up ISBN whose file does not exist yet:
    the synopsis as UTF-8 with BOM, or an empty file if there is none.
    Returns the number of files written.
    """
    synopses_dir.mkdir(parents=True, exist_ok=True)
    written = 0
    for isbn13 in isbn13s:
        path = synopses_dir / f"{isbn13}.txt"
        if path.exists():
            continue
        text = (records.get(isbn13) or {}).get("synopsis") or ""
        if text:
            path.write_text(text, encoding="utf-8-sig")
        else:
            path.write_bytes(b"")
        written += 1
    return written


# --- Main ---

def main() -> None:
    load_dotenv()

    parser = argparse.ArgumentParser(description="Turn a scan sheet into a lookup sheet via ISBNdb.")
    parser.add_argument("-i", "--input", metavar="FILE", type=Path, required=True,
                        help="Scan sheet xlsx (columns room, space_label, bin_label, position, isbn)")
    parser.add_argument("--output-dir", metavar="DIR", type=Path, default=OUTPUT_DIR,
                        help=f"Directory for the lookup sheet and the cover URL list (default: {OUTPUT_DIR})")
    parser.add_argument("--synopses-dir", metavar="DIR", type=Path, default=SYNOPSES_DIR,
                        help=f"Directory for the <isbn13>.txt synopsis files (default: {SYNOPSES_DIR})")
    args = parser.parse_args()

    api_key = os.environ.get("ISBNDB_API_KEY")
    if not api_key:
        print("[ERROR] ISBNDB_API_KEY not set. Add it to .env or the environment.", file=sys.stderr)
        sys.exit(1)

    try:
        scan_rows = read_scan_sheet(args.input)
    except (FileNotFoundError, ValueError) as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)
    print(f"[INFO] {len(scan_rows)} row(s) in {args.input}", file=sys.stderr)

    # Valid ISBNs, in sheet order, each once.
    isbn13s = list(dict.fromkeys(
        value for kind, value in (classify_isbn(r["isbn"]) for r in scan_rows) if kind == KIND_VALID
    ))

    try:
        records = fetch_all(isbn13s, api_key) if isbn13s else {}
    except requests.RequestException as e:
        print(f"[ERROR] ISBNdb call failed: {e}", file=sys.stderr)
        print("[ERROR] Stopped. Nothing was written; run again.", file=sys.stderr)
        sys.exit(1)

    rows = [lookup_row(r, records) for r in scan_rows]

    args.output_dir.mkdir(parents=True, exist_ok=True)
    stem = args.input.stem
    lookup_path = args.output_dir / f"{stem}_lookup.xlsx"
    write_xlsx(rows, lookup_path, SNAPSHOT_FIELDS)

    cover_urls = list(dict.fromkeys(r["cover_ref"] for r in rows if r["cover_ref"]))
    cover_urls_path = args.output_dir / f"{stem}_cover_urls.txt"
    cover_urls_path.write_text("".join(f"{url}\n" for url in cover_urls), encoding="utf-8")

    synopses = write_synopses(isbn13s, records, args.synopses_dir)

    print(f"[INFO] Lookup sheet:   {lookup_path}", file=sys.stderr)
    print(f"[INFO] Cover URL list: {cover_urls_path} ({len(cover_urls)} URLs)", file=sys.stderr)
    print(f"[INFO] Synopses:       {synopses} new file(s) in {args.synopses_dir}", file=sys.stderr)
    for status, count in Counter(r["book_status"] for r in rows).most_common():
        print(f"[INFO]   {status:15} {count}", file=sys.stderr)


if __name__ == "__main__":
    main()
