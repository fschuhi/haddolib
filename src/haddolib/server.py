"""
server.py -- The haddolib database, reachable over the network.

A FastAPI app that answers GET /api/books with the books as haddoapp sees
them (app_books.read_books), read from a database opened read-only, and
PUT /api/database, which replaces that database with the one sent by a push
(push_core.replace_database), and PUT /api/book-tags, which sets a book's tags
and records the change in tag_log.db (tag_log_core.set_tags_logged). For the
pull in the VM: GET /api/tag-log lists the entries of tag_log.db not yet pulled, and
POST /api/tag-log/pulled records how far a pull got. server.py on the NAS runs in the Docker container
haddolib-server; server.py on the Mac is run by `make serve`. FastAPI also serves an
interactive page at /docs that lists the endpoints and lets you try them.

Two ways to build the app:

  create_app(db_path, synopses_path) -- for a given database and synopses
      folder. The tests call it with the invented library.
  app_from_environment() -- reads HADDOLIB_DB and HADDOLIB_SYNOPSES and calls
      create_app. uvicorn calls it (its option --factory), so nothing is read
      from the environment when the module is merely imported.

Endpoints are plain `def`, never `async def`: sqlite3 is synchronous, and an
async endpoint waiting for SQLite would block the whole server. FastAPI runs
each request to a plain `def` endpoint in a thread of its own.

The endpoints that write share one lock, so a tag write and a push never
run at the same time: a tag write cannot land in a database that a push is
replacing at that moment, and two pushes cannot write the same .new file.
A push is refused while tag_log.db has entries not yet pulled; checked
under the same lock, so no tag write can slip in between the check and the
replacement.
Reading (GET /api/books, GET /api/tag-log) needs no lock: it sees the old or
the new state.
"""

from __future__ import annotations

import os
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from haddolib.app_books import open_read_only, read_books
from haddolib.push_core import replace_database
from haddolib.tag_log_core import (
    BookNotFound,
    TagsChanged,
    connect_with_tag_log,
    mark_pulled,
    set_tags_logged,
    unpulled_entries,
)


class Utf8JSONResponse(JSONResponse):
    """JSON with "charset=utf-8" in its Content-Type header.

    The body is UTF-8 either way. Without the charset, Safari has to guess the
    encoding when it shows the raw JSON, guesses wrong and garbles every umlaut.
    The app itself is not affected: fetch() always reads JSON as UTF-8.
    """

    media_type = "application/json; charset=utf-8"


class TagsChange(BaseModel):
    """The request body of PUT /api/book-tags.

    The book is given by its natural key, as in api/books: isbn13, or for a
    book without an ISBN its cover_ref. tags_before are the tags the app showed;
    tags are the tags the book should have from now on.
    """

    isbn13: str | None = None
    cover_ref: str | None = None
    tags_before: list[str]
    tags: list[str]


class PulledUpTo(BaseModel):
    """The request body of POST /api/tag-log/pulled: the last entry a pull applied."""

    up_to: int


def create_app(db_path: Path, synopses_path: Path) -> FastAPI:
    """Build the FastAPI app for the database at db_path and the synopses folder.

    Raises FileNotFoundError if either is missing: better a clear message when
    server.py starts than an error on the first request.
    """
    if not db_path.is_file():
        raise FileNotFoundError(f"No database at {db_path}")
    if not synopses_path.is_dir():
        raise FileNotFoundError(f"No synopses folder at {synopses_path}")

    # Printed once at start; on the NAS it shows in Container Manager's log.
    # The schema's STRICT tables need SQLite 3.37 or newer.
    print(
        f"server.py: SQLite {sqlite3.sqlite_version}, "
        f"database {db_path}, synopses {synopses_path}",
        flush=True,
    )

    app = FastAPI(title="haddolib", default_response_class=Utf8JSONResponse)

    # Shared by the endpoints that write (see the module docstring).
    write_lock = threading.Lock()

    @app.get("/api/books")
    def books() -> list[dict[str, Any]]:
        """All books as haddoapp sees them, in shelf order."""
        # One connection per request, closed afterwards, as in pyxll_bridge.py.
        with closing(open_read_only(db_path)) as connection:
            return read_books(connection, synopses_path)

    @app.put("/api/database")
    def database(data: bytes = Body(media_type="application/octet-stream")) -> dict[str, int]:
        """Replace the database with the one sent; answer with its number of books.

        The request body is the database file itself, as raw bytes. A body that
        is not a haddolib database is refused with 400, and the database stays
        as it was. While tag_log.db has entries not yet pulled, the push is
        refused with 409: the pushed database lacks those tag changes, so they
        must come home first (make sync pulls, then pushes).
        """
        try:
            with write_lock:
                # Closed again before the file is replaced.
                with closing(connect_with_tag_log(db_path)) as connection:
                    unpulled = len(unpulled_entries(connection))
                if unpulled:
                    raise HTTPException(
                        status_code=409,
                        detail=f"{unpulled} tag change(s) not yet pulled: run make sync in the VM terminal.",
                    )
                return {"books": replace_database(db_path, data)}
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.put("/api/book-tags")
    def book_tags(change: TagsChange) -> dict[str, list[str]]:
        """Set a book's tags and record the change in tag_log.db.

        Answers with the book's tags as now stored (an existing tag keeps its
        first spelling). Refused with 404 if no book has the natural key, 409 if
        the book's tags are no longer tags_before (the app should reload), 400
        if a tag name contains a comma.
        """
        try:
            with write_lock, closing(connect_with_tag_log(db_path)) as connection:
                # In UTC with its offset, so the time is unambiguous whatever
                # time zone the container runs in.
                now = datetime.now(timezone.utc)
                tags = set_tags_logged(
                    connection, change.isbn13, change.cover_ref, change.tags_before, change.tags, now
                )
                # One commit for both files: the tags and their log entry.
                # Without it (an error above), closing the connection discards both.
                connection.commit()
                return {"tags": tags}
        except BookNotFound as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except TagsChanged as error:
            raise HTTPException(status_code=409, detail=str(error)) from error
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    @app.get("/api/tag-log")
    def tag_log() -> list[dict[str, Any]]:
        """The entries of tag_log.db a pull has not applied yet, oldest first."""
        with closing(connect_with_tag_log(db_path)) as connection:
            return unpulled_entries(connection)

    @app.post("/api/tag-log/pulled")
    def tag_log_pulled(pulled: PulledUpTo) -> dict[str, int]:
        """Record that a pull applied the entries up to entry up_to.

        Answers with the number of entries marked. Refused with 400 if up_to is
        higher than the last entry.
        """
        try:
            with write_lock, closing(connect_with_tag_log(db_path)) as connection:
                marked = mark_pulled(connection, pulled.up_to, datetime.now(timezone.utc))
                connection.commit()
                return {"marked": marked}
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    return app


def app_from_environment() -> FastAPI:
    """Build the FastAPI app from the environment variables HADDOLIB_DB and HADDOLIB_SYNOPSES."""
    missing = [name for name in ("HADDOLIB_DB", "HADDOLIB_SYNOPSES") if not os.environ.get(name)]
    if missing:
        raise RuntimeError(f"Environment variable(s) not set: {', '.join(missing)}")
    return create_app(Path(os.environ["HADDOLIB_DB"]), Path(os.environ["HADDOLIB_SYNOPSES"]))
