"""
server.py -- The haddolib server: the database, reachable over the network.

A FastAPI app that answers GET /api/books with the books as haddoapp sees
them (app_books.read_books), read from a database opened read-only, and
PUT /api/database, which replaces that database with the one sent by a push
(push_core.replace_database). On the NAS it runs in the Docker container
haddolib-server; on the Mac `make serve` runs it. FastAPI also serves an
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
"""

from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from fastapi import Body, FastAPI, HTTPException
from fastapi.responses import JSONResponse

from haddolib.app_books import open_read_only, read_books
from haddolib.push_core import replace_database


class Utf8JSONResponse(JSONResponse):
    """JSON with "charset=utf-8" in its Content-Type header.

    The body is UTF-8 either way. Without the charset, Safari has to guess the
    encoding when it shows the raw JSON, guesses wrong and garbles every umlaut.
    The app itself is not affected: fetch() always reads JSON as UTF-8.
    """

    media_type = "application/json; charset=utf-8"


def create_app(db_path: Path, synopses_path: Path) -> FastAPI:
    """Build the server for the database at db_path and the synopses folder.

    Raises FileNotFoundError if either is missing: better a clear message when
    the server starts than an error on the first request.
    """
    if not db_path.is_file():
        raise FileNotFoundError(f"No database at {db_path}")
    if not synopses_path.is_dir():
        raise FileNotFoundError(f"No synopses folder at {synopses_path}")

    # Printed once at start; on the NAS it shows in Container Manager's log.
    # The schema's STRICT tables need SQLite 3.37 or newer.
    print(
        f"haddolib server: SQLite {sqlite3.sqlite_version}, "
        f"database {db_path}, synopses {synopses_path}",
        flush=True,
    )

    app = FastAPI(title="haddolib", default_response_class=Utf8JSONResponse)

    @app.get("/api/books")
    def books() -> list[dict[str, Any]]:
        """All books as haddoapp sees them, in shelf order (as in books.json)."""
        # One connection per request, closed afterwards, as in pyxll_bridge.py.
        with closing(open_read_only(db_path)) as connection:
            return read_books(connection, synopses_path)

    @app.put("/api/database")
    def database(data: bytes = Body(media_type="application/octet-stream")) -> dict[str, int]:
        """Replace the database with the one sent; answer with its number of books.

        The request body is the database file itself, as raw bytes. A body that
        is not a haddolib database is refused with 400, and the database stays
        as it was.
        """
        try:
            return {"books": replace_database(db_path, data)}
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error

    return app


def app_from_environment() -> FastAPI:
    """Build the server from the environment variables HADDOLIB_DB and HADDOLIB_SYNOPSES."""
    missing = [name for name in ("HADDOLIB_DB", "HADDOLIB_SYNOPSES") if not os.environ.get(name)]
    if missing:
        raise RuntimeError(f"Environment variable(s) not set: {', '.join(missing)}")
    return create_app(Path(os.environ["HADDOLIB_DB"]), Path(os.environ["HADDOLIB_SYNOPSES"]))
