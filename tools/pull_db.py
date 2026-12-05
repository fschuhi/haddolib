#!/usr/bin/env python3
"""
pull_db.py -- Pull the tag changes from the server on the NAS into the live database.

Runs in the VM, as `make pull`; the Makefile runs `make backup` first, so
nothing is changed unless the backup worked. Steps:

  1. Fetch the tag log entries not yet pulled (GET /api/tag-log).
  2. Apply them to the live database, one after another, in one transaction
     (tag_log_core.apply_entries). If one entry does not fit, nothing is
     applied: the report names the entry, so it can be looked into and fixed
     in Excel.
  3. Commit, then tell the server how far the pull got
     (POST /api/tag-log/pulled). Entries written on the NAS during the pull
     have higher numbers; they stay unpulled until the next pull.
  4. List the applied entries: the books whose tags may have to be carried
     over to a sheet in Excel.

Usage:
    make pull
    python tools/pull_db.py --url http://192.168.178.137:8081
"""

import argparse
import sys
from contextlib import closing
from pathlib import Path

import requests

from haddolib.database import DEFAULT_DB, connect
from haddolib.tag_log_core import BookNotFound, TagsChanged, apply_entries

NOT_REACHABLE_HINT = "Is the NAS on, and does WireGuard let the home network through?"


def main() -> None:
    parser = argparse.ArgumentParser(description="Pull the tag changes from the server on the NAS.")
    parser.add_argument("--url", required=True, help="The server, e.g. http://192.168.178.137:8081")
    args = parser.parse_args()
    server = args.url.rstrip("/")

    db_path = Path(DEFAULT_DB)
    if not db_path.is_file():
        print(f"[ERROR] Live database not found: {db_path}", file=sys.stderr)
        sys.exit(1)

    print(f"[INFO] Fetching the tag log from {server} ...")
    try:
        response = requests.get(server + "/api/tag-log", timeout=30)
    except requests.RequestException as error:
        print(f"[ERROR] Server not reachable: {error}", file=sys.stderr)
        print(f"[ERROR] {NOT_REACHABLE_HINT}", file=sys.stderr)
        sys.exit(1)
    if response.status_code != 200:
        print(f"[ERROR] Server refused ({response.status_code}): {response.text}", file=sys.stderr)
        sys.exit(1)

    entries = response.json()
    if not entries:
        print("[INFO] Nothing to pull.")
        return

    # One transaction for all entries: commit only if every entry fits.
    with closing(connect(str(db_path))) as live:
        try:
            lines = apply_entries(live, entries)
        except (BookNotFound, TagsChanged) as error:
            live.rollback()
            print(f"[ERROR] {error}", file=sys.stderr)
            print("[ERROR] Nothing applied.", file=sys.stderr)
            sys.exit(1)
        live.commit()

    # The last entry applied, not the last entry on the server: an entry
    # written after the GET above must stay unpulled.
    up_to = entries[-1]["entry_id"]
    try:
        response = requests.post(server + "/api/tag-log/pulled", json={"up_to": up_to}, timeout=30)
        failure = None if response.status_code == 200 else f"{response.status_code}: {response.text}"
    except requests.RequestException as error:
        failure = str(error)
    if failure:
        # The live database has the entries now; pulling again would find
        # every book's tags changed and refuse. Marking them by hand is the way out.
        print(
            f"[ERROR] The live database has the entries up to {up_to}, but the server was not told ({failure}).",
            file=sys.stderr,
        )
        print("[ERROR] Do not pull again.", file=sys.stderr)
        print(f"[ERROR] Open {server}/docs and call POST /api/tag-log/pulled with up_to {up_to}.", file=sys.stderr)
        sys.exit(1)

    print(f"[INFO] Pulled {len(lines)} entr{'y' if len(lines) == 1 else 'ies'}:")
    for line in lines:
        print(f"  {line}")


if __name__ == "__main__":
    main()
