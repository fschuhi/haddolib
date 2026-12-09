"""
tag_log_core.py -- Tag writes from outside Excel, each one recorded in tag_log.db.

server.py on the NAS sets a book's tags when the app asks it to. Every such
change is also written to tag_log.db, so that a pull can later apply it to
haddolib.db in the VM. No PyXLL, no FastAPI -- testable on the Mac.

Public entry points:

  connect_with_tag_log(db_path) -- open the database with tag_log.db attached.
  set_tags_logged(conn, isbn13, cover_ref, tags_before, tags, now) -- set a
      book's tags and record the change in tag_log.db.
  unpulled_entries(conn) -- the entries a pull has not applied yet.
  mark_pulled(conn, up_to, now) -- record that a pull applied the entries up
      to entry up_to.
  apply_entries(conn, entries) -- the pull's end, in the VM: apply the entries
      to haddolib.db in the VM, one after another.
  append_pull_log(path, lines, now) -- add the lines of one pull to pull.log.

tag_log.db:
  A database file of its own, tag_log.db, next to the database. A push replaces
  haddolib.db but never touches tag_log.db, so no entry is lost by a push.
  SQLite attaches it to the connection under the name "log" (ATTACH), so one
  transaction covers both files: the tag change and its log entry are committed
  together, or neither is. That needs a rollback journal (DELETE mode) in both
  files; with WAL, SQLite does not promise this.

Finding the book -- by its natural key, as the import does (roster_import.py):
  The app sends the book's isbn13, and its cover_ref for a book without one.
  book_id is not used: a bootstrap and re-import gives every book a new
  book_id, so an app that has not reloaded could send a book_id that now
  belongs to another book. The ISBN and the photo name survive a bootstrap.

  - isbn13 given -> the book with that isbn13 (cover_ref is ignored).
  - no isbn13    -> the book without an isbn13 whose preferred cover has that
                    cover_ref (the photo of the book).

The check before writing:
  The app also sends the tags it showed (tags_before). If the book's tags in
  the database are different, someone else changed them in the meantime, and
  the write is refused (TagsChanged). Compared without regard to order or
  upper/lower case, because tag names match case-insensitively.

The pull, in the VM:
  haddolib.db in the VM has no tag_log.db of its own. The pull fetches the
  entries over HTTP and hands them to apply_entries, which finds each book by
  the same natural key as server.py and makes the same check: the book's tags
  must be the entry's tags_before. So both ends of tag_log.db, server.py on
  the NAS and the pull in the VM, use one lookup and one comparison.

Like tag_core.set_tags, set_tags_logged and mark_pulled never commit -- the caller owns the
transaction, and commits or rolls back both files at once. apply_entries
never commits either: the pull commits all entries at once, or none.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from haddolib.database import connect
from haddolib.roster import split_tags
from haddolib.tag_core import set_tags

TAG_LOG_FILE_NAME = "tag_log.db"

# Created on the first connection, when tag_log.db does not exist yet.
# Tags are stored comma-separated, as everywhere else in haddolib (the import,
# the snapshot): "Mathematik, Physik". pulled_at stays NULL until a pull has
# applied the entry to haddolib.db in the VM.
TAG_LOG_SCHEMA = """
CREATE TABLE IF NOT EXISTS log.tag_log (
    entry_id     INTEGER PRIMARY KEY,
    logged_at    TEXT NOT NULL,
    isbn13       TEXT,
    cover_ref    TEXT,
    tags_before  TEXT NOT NULL,
    tags_after   TEXT NOT NULL,
    pulled_at    TEXT
) STRICT;
"""


class BookNotFound(Exception):
    """No book (or more than one) matches the natural key."""


class TagsChanged(Exception):
    """The book's tags are no longer the tags the app showed."""


def connect_with_tag_log(db_path: Path) -> sqlite3.Connection:
    """Open the database at db_path with tag_log.db next to it attached as "log".

    The connection comes from database.connect, so the connection contract
    applies (foreign keys on, DELETE journal, rows by column name). tag_log.db
    and its table are created if they do not exist yet.
    """
    connection = connect(str(db_path))
    log_path = db_path.with_name(TAG_LOG_FILE_NAME)
    connection.execute("ATTACH DATABASE ? AS log", (str(log_path),))
    # database.connect sets the journal mode of the main file only; the
    # attached file needs it too, for the commit across both files.
    connection.execute("PRAGMA log.journal_mode = DELETE")
    connection.executescript(TAG_LOG_SCHEMA)
    return connection


def set_tags_logged(
    conn: sqlite3.Connection,
    isbn13: str | None,
    cover_ref: str | None,
    tags_before: list[str],
    tags: list[str],
    now: datetime,
) -> list[str]:
    """Set the tags of the book with this natural key, and log the change.

    conn must come from connect_with_tag_log. Returns the book's tags as now
    stored, sorted like the app sorts them: an existing tag keeps its first
    spelling, so "physik" is stored as "Physik" if that tag exists.

    Raises:
      ValueError   -- a tag name contains a comma (tags are stored comma-separated).
      BookNotFound -- no book, or more than one, has this natural key.
      TagsChanged  -- the book's tags are not tags_before.

    Does NOT commit -- the caller owns the transaction.
    """
    for name in tags:
        if "," in name:
            raise ValueError(f"Tag name contains a comma: {name!r}")

    book_id = _find_book_id(conn, isbn13, cover_ref)

    current = _book_tags(conn, book_id)
    if _sorted_tags(current) != _sorted_tags(tags_before):
        raise TagsChanged(f"The book's tags are now: {', '.join(current) or '(none)'}")

    set_tags(conn, book_id, ", ".join(tags))
    stored = _book_tags(conn, book_id)

    # The key as it was used to find the book: isbn13, or else cover_ref.
    conn.execute(
        "INSERT INTO log.tag_log (logged_at, isbn13, cover_ref, tags_before, tags_after) VALUES (?, ?, ?, ?, ?)",
        (
            now.isoformat(timespec="seconds"),
            isbn13 if isbn13 else None,
            None if isbn13 else cover_ref,
            ", ".join(current),
            ", ".join(stored),
        ),
    )
    return stored


def unpulled_entries(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    """The entries a pull has not applied yet (pulled_at empty), oldest first."""
    rows = conn.execute(
        "SELECT entry_id, logged_at, isbn13, cover_ref, tags_before, tags_after "
        "FROM log.tag_log WHERE pulled_at IS NULL ORDER BY entry_id"
    ).fetchall()
    return [dict(row) for row in rows]


def mark_pulled(conn: sqlite3.Connection, up_to: int, now: datetime) -> int:
    """Set pulled_at for the entries up to entry up_to that have none yet.

    Returns how many entries were marked. Raises ValueError if up_to is higher
    than the last entry: entries written later would get those numbers and
    would count as pulled before any pull had seen them.

    Does NOT commit -- the caller owns the transaction.
    """
    last_entry_id = conn.execute("SELECT MAX(entry_id) FROM log.tag_log").fetchone()[0] or 0
    if up_to > last_entry_id:
        raise ValueError(f"tag_log.db ends at entry {last_entry_id}, not {up_to}")
    cursor = conn.execute(
        "UPDATE log.tag_log SET pulled_at = ? WHERE pulled_at IS NULL AND entry_id <= ?",
        (now.isoformat(timespec="seconds"), up_to),
    )
    return cursor.rowcount


def apply_entries(conn: sqlite3.Connection, entries: list[dict[str, Any]]) -> list[str]:
    """Apply entries of tag_log.db to the database at conn, one after another.

    For the pull: conn is haddolib.db in the VM (no tag_log.db attached), entries are
    the entries as unpulled_entries returns them (and GET /api/tag-log sends
    them), oldest first. Each entry finds its book by its natural key, and
    fits if the book's tags are the entry's tags_before at that point, i.e.
    after the entries before it. Then the book gets the entry's tags_after.

    Returns one line per applied entry, for the pull to print: which books
    got which tags, so that they can be carried over to a sheet in Excel.
      Entry 1, logged 2026-12-24T18:00:00: Title (isbn13 ...): Physik -> Physik, Weihnachten

    Raises, with the entry in the message, so that a misfit can be looked
    into before it is fixed in Excel:
      BookNotFound -- no book, or more than one, has the entry's key.
      TagsChanged  -- the book's tags are not the entry's tags_before.

    Does NOT commit -- the caller owns the transaction. After an error the
    caller rolls back, so the entries before the misfit are not applied
    either: all or nothing.
    """
    lines: list[str] = []
    for entry in entries:
        header = f"Entry {entry['entry_id']}, logged {entry['logged_at']}"
        try:
            book_id = _find_book_id(conn, entry["isbn13"], entry["cover_ref"])
        except BookNotFound as error:
            raise BookNotFound(f"{header}: {error}") from error

        key = f"isbn13 {entry['isbn13']}" if entry["isbn13"] else f"cover_ref {entry['cover_ref']}"
        book = f"{header}: {_book_title(conn, book_id)} ({key})"
        before = entry["tags_before"] or "(none)"
        after = entry["tags_after"] or "(none)"

        current = _book_tags(conn, book_id)
        if _sorted_tags(current) != _sorted_tags(split_tags(entry["tags_before"])):
            raise TagsChanged(
                f"{book}\n"
                f"  tags before (expected): {before}\n"
                f"  tags now:               {', '.join(current) or '(none)'}\n"
                f"  tags after (to set):    {after}"
            )

        set_tags(conn, book_id, entry["tags_after"])
        lines.append(f"{book}: {before} -> {after}")
    return lines


def _find_book_id(conn: sqlite3.Connection, isbn13: str | None, cover_ref: str | None) -> int:
    """The book_id for the natural key; raises BookNotFound unless exactly one book matches."""
    if isbn13:
        rows = conn.execute("SELECT book_id FROM book WHERE isbn13 = ?", (isbn13,)).fetchall()
        key = f"isbn13 {isbn13}"
    elif cover_ref:
        rows = conn.execute(
            "SELECT book_id FROM book_current WHERE isbn13 IS NULL AND cover_ref = ?",
            (cover_ref,),
        ).fetchall()
        key = f"cover_ref {cover_ref}"
    else:
        raise BookNotFound("Neither isbn13 nor cover_ref given")

    if len(rows) != 1:
        raise BookNotFound(f"{len(rows)} books with {key}")
    return rows[0]["book_id"]


def _book_tags(conn: sqlite3.Connection, book_id: int) -> list[str]:
    """The book's tags, sorted by name without regard to upper/lower case (as in the app)."""
    rows = conn.execute(
        "SELECT t.name FROM book_tag bt JOIN tag t ON t.tag_id = bt.tag_id "
        "WHERE bt.book_id = ? ORDER BY t.name COLLATE NOCASE",
        (book_id,),
    ).fetchall()
    return [row["name"] for row in rows]


def _book_title(conn: sqlite3.Connection, book_id: int) -> str:
    """The book's title from its newest revision, for a message; "(no title)" if it has none."""
    row = conn.execute("SELECT title FROM book_current WHERE book_id = ?", (book_id,)).fetchone()
    return row["title"] or "(no title)"


def append_pull_log(path: Path, lines: list[str], now: datetime) -> None:
    """Add one pull to pull.log: a line with the time and the number of entries,
    then the lines apply_entries returned, one per entry.

    pull.log is a text file. Each pull goes at its end, so earlier pulls stay
    readable. Its folder is created if it is missing.
      Pull 2026-12-24T18:00:00+01:00, 2 entries:
        Entry 1, logged 2026-12-24T17:00:00+00:00: Title (isbn13 ...): Physik -> Physik, Weihnachten
        Entry 2, ...
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    count = f"{len(lines)} entr{'y' if len(lines) == 1 else 'ies'}"
    with path.open("a", encoding="utf-8") as file:
        file.write(f"Pull {now.isoformat(timespec='seconds')}, {count}:\n")
        for line in lines:
            file.write(f"  {line}\n")


def _sorted_tags(tags: list[str]) -> list[str]:
    """Tags in a form that compares without regard to order and upper/lower case."""
    return sorted(name.strip().casefold() for name in tags)
