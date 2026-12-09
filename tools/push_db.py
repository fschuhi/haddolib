#!/usr/bin/env python3
"""
push_db.py -- Push haddolib.db in the VM to server.py on the NAS.

Runs in the VM, as `make push`; the Makefile runs `make backup` first, so
nothing is sent unless the backup worked. Steps:

  1. Copy haddolib.db in the VM into memory with SQLite's backup API. The copy is
     consistent even while Excel has the database open.
  2. Count the books in that copy.
  3. Send the copy's bytes with PUT /api/database. server.py on the NAS checks
     them and puts them in place of haddolib.db on the NAS
     (push_core.replace_database).
  4. Compare the book count server.py on the NAS answers with our own.

Usage:
    make push
    python tools/push_db.py --url http://192.168.178.137:8081

Port 8081 is server.py on the NAS itself. Port 8080 (nginx) would refuse the upload:
nginx accepts request bodies only up to 1 MB unless told otherwise.
"""

import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import requests

from haddolib.app_books import open_read_only
from haddolib.database import DEFAULT_DB


def read_live_database(db_path: Path) -> tuple[bytes, int]:
    """Return the database at db_path as bytes, and its number of books.

    live: haddolib.db in the VM, as the name read_live_database says.

    Both come from the same copy in memory, so the count is the count of
    exactly the bytes that are sent.
    """
    with closing(open_read_only(db_path)) as live, closing(sqlite3.connect(":memory:")) as memory:
        live.backup(memory)
        book_count = memory.execute("SELECT COUNT(*) FROM book").fetchone()[0]
        return memory.serialize(), book_count


def main() -> None:
    parser = argparse.ArgumentParser(description="Push haddolib.db in the VM to server.py on the NAS.")
    parser.add_argument("--url", required=True, help="server.py on the NAS, e.g. http://192.168.178.137:8081")
    args = parser.parse_args()

    db_path = Path(DEFAULT_DB)
    if not db_path.is_file():
        print(f"[ERROR] haddolib.db in the VM not found: {db_path}", file=sys.stderr)
        sys.exit(1)

    data, book_count = read_live_database(db_path)
    print(f"[INFO] haddolib.db in the VM: {db_path} ({book_count} book(s), {len(data)} bytes)")

    endpoint = args.url.rstrip("/") + "/api/database"
    print(f"[INFO] Sending it to {endpoint} ...")
    try:
        response = requests.put(
            endpoint,
            data=data,
            headers={"Content-Type": "application/octet-stream"},
            timeout=120,
        )
    except requests.RequestException as error:
        print(f"[ERROR] server.py on the NAS not reachable: {error}", file=sys.stderr)
        print("[ERROR] Is the NAS on, and does WireGuard let the home network through?", file=sys.stderr)
        sys.exit(1)

    if response.status_code != 200:
        print(
            f"[ERROR] server.py on the NAS refused the push ({response.status_code}): {response.text}", file=sys.stderr
        )
        sys.exit(1)

    pushed_count = response.json()["books"]
    if pushed_count != book_count:
        print(f"[ERROR] Sent {book_count} book(s), but server.py on the NAS counts {pushed_count}", file=sys.stderr)
        sys.exit(1)

    print(f"[INFO] Pushed {book_count} book(s).")


if __name__ == "__main__":
    main()
