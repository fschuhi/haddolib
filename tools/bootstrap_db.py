#!/usr/bin/env python3
"""
bootstrap_db.py -- Initializes or resets haddolib.db in the VM with the schema (DEFAULT_SCHEMA in database.py).

Before an existing database is deleted, its whole catalogue is written to a
snapshot in data/import/. Changes that exist only in the database (e.g. tags
added in Excel since the last snapshot) would otherwise be lost when the
database is rebuilt from the sheets. If the snapshot cannot be written,
nothing is deleted.

Before anything else, it asks server.py on the NAS for the tag changes not
yet pulled (GET /api/tag-log). The sheets do not have those tags, so the
rebuilt database would lose them: if there are any, or if server.py on the NAS
cannot be reached, it refuses and prints the way on. The check runs once, at the
start; a tag set on the NAS later stays in tag_log.db, and the next pull
reports it if it no longer fits.

Usage:
    make bootstrap
    python tools/bootstrap_db.py --url http://192.168.178.137:8081
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

import requests

from haddolib.database import DEFAULT_DB, DEFAULT_SCHEMA, apply_schema, connect
from haddolib.snapshot_core import write_snapshot

IMPORT_DIR = Path("data/import")

NOT_REACHABLE_HINT = "Is the NAS on, and does WireGuard let the home network through?"

# The way on when tag changes are waiting on the NAS; README section 4.
PULL_FIRST = """\
[ERROR] Your sheets don't have these tags. First:
        1. make pull       -- lists the books whose tags it changed
        2. make snapshot   -- a new snapshot, on a second sheet
        3. carry the pulled tags over to the sheet you work on
        4. make bootstrap
        5. import (the button in Excel)
        6. make push       -- sends haddolib.db in the VM to the NAS"""


def main() -> None:
    parser = argparse.ArgumentParser(description="Initialize or reset haddolib.db in the VM.")
    parser.add_argument("--url", required=True, help="server.py on the NAS, e.g. http://192.168.178.137:8081")
    args = parser.parse_args()
    server = args.url.rstrip("/")

    # Before the question below, so a "yes" is never refused afterwards.
    print(f"[INFO] Asking {server} for tag changes not yet pulled ...")
    try:
        response = requests.get(server + "/api/tag-log", timeout=30)
    except requests.RequestException as error:
        print(f"[ERROR] server.py on the NAS not reachable: {error}", file=sys.stderr)
        print(f"[ERROR] {NOT_REACHABLE_HINT}", file=sys.stderr)
        print("[ERROR] Database NOT deleted.", file=sys.stderr)
        sys.exit(1)
    if response.status_code != 200:
        print(f"[ERROR] server.py on the NAS refused ({response.status_code}): {response.text}", file=sys.stderr)
        print("[ERROR] Database NOT deleted.", file=sys.stderr)
        sys.exit(1)
    unpulled = len(response.json())
    if unpulled:
        print(f"[ERROR] {unpulled} tag change(s) on the NAS not yet pulled. Database NOT deleted.", file=sys.stderr)
        print(PULL_FIRST, file=sys.stderr)
        sys.exit(1)

    db_path = Path(DEFAULT_DB)
    
    print(f"[INFO] Target database: {db_path}")
    
    if db_path.exists():
        print(f"[WARN] Database file already exists: {db_path}")
        ans = input("       Are you sure you want to drop and completely re-create it? (y/N): ")
        if ans.strip().lower() not in ("y", "yes"):
            print("[INFO] Aborted by user.")
            sys.exit(0)
            
        # Safety net: the +/- cycle rebuilds the database from the sheets, so
        # whatever exists only in the database has to be saved first.
        if not IMPORT_DIR.exists():
            print(f"[ERROR] Output directory not found: {IMPORT_DIR}", file=sys.stderr)
            print(f"[ERROR] Create it manually: mkdir -p {IMPORT_DIR}", file=sys.stderr)
            print("[ERROR] Database NOT deleted.", file=sys.stderr)
            sys.exit(1)

        now = datetime.now()
        snapshot_path = IMPORT_DIR / f"{now.strftime('%Y%m%d_%H%M%S')}_snapshot.xlsx"
        try:
            old_conn = connect(str(db_path))
            count = write_snapshot(old_conn, snapshot_path, now)
            old_conn.close()
        except Exception as e:
            print(f"[ERROR] Snapshot failed: {e}", file=sys.stderr)
            print("[ERROR] Database NOT deleted.", file=sys.stderr)
            sys.exit(1)
        print(f"[INFO] Snapshot written: {snapshot_path} ({count} book(s))")

        try:
            db_path.unlink()
            print(f"[INFO] Existing database deleted.")
        except OSError as e:
            print(f"[ERROR] Could not delete existing database: {e}", file=sys.stderr)
            sys.exit(1)

    if not DEFAULT_SCHEMA.exists():
        print(f"[ERROR] Schema file not found: {DEFAULT_SCHEMA}", file=sys.stderr)
        sys.exit(1)

    print(f"[INFO] Ensuring directory structure exists...")
    db_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"[INFO] Connecting and applying schema from {DEFAULT_SCHEMA}...")
    try:
        conn = connect(str(db_path))
        apply_schema(conn)
        conn.close()
    except Exception as e:
        print(f"[ERROR] Failed to apply schema: {e}", file=sys.stderr)
        sys.exit(1)

    print("[INFO] Bootstrap complete. Database is ready.")


if __name__ == "__main__":
    main()