#!/usr/bin/env python3
"""
pull_db.py -- Pull the tag changes from server.py on the NAS into haddolib.db in the VM.

Runs in the VM, as `make pull`; the Makefile runs `make backup` first, so
nothing is changed unless the backup worked. Steps:

  1. Fetch the entries of tag_log.db not yet pulled (GET /api/tag-log).
  2. Apply them to haddolib.db in the VM, one after another, in one transaction
     (tag_log_core.apply_entries). If one entry does not fit, nothing is
     applied: the report names the entry, so it can be looked into and fixed
     in Excel.
  3. Commit, then tell server.py on the NAS how far the pull got
     (POST /api/tag-log/pulled). Entries written on the NAS during the pull
     have higher numbers; they stay unpulled until the next pull.
  4. Add the applied entries to data/output/pull.log, one line per entry: the
     books whose tags may have to be carried over to a sheet in Excel. The
     shell shows only how many there were. data/output/ is ignored by git,
     because the lines name real books.

Usage:
    make pull
    python tools/pull_db.py --url http://192.168.178.137:8081
"""

import argparse
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

import requests

from haddolib.database import DEFAULT_DB, connect
from haddolib.tag_log_core import BookNotFound, TagsChanged, append_pull_log, apply_entries

# tools/pull_db.py -> .parent = tools/ -> .parent = repo root
REPO_ROOT = Path(__file__).resolve().parent.parent
PULL_LOG = Path("data") / "output" / "pull.log"

NOT_REACHABLE_HINT = "Is the NAS on, and does WireGuard let the home network through?"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Pull the tag changes from server.py on the NAS into haddolib.db in the VM."
    )
    parser.add_argument("--url", required=True, help="server.py on the NAS, e.g. http://192.168.178.137:8081")
    args = parser.parse_args()
    server = args.url.rstrip("/")

    db_path = Path(DEFAULT_DB)
    if not db_path.is_file():
        print(f"[ERROR] haddolib.db in the VM not found: {db_path}", file=sys.stderr)
        sys.exit(1)

    print(f"[INFO] Fetching the entries of tag_log.db not yet pulled from {server} ...")
    try:
        response = requests.get(server + "/api/tag-log", timeout=30)
    except requests.RequestException as error:
        print(f"[ERROR] server.py on the NAS not reachable: {error}", file=sys.stderr)
        print(f"[ERROR] {NOT_REACHABLE_HINT}", file=sys.stderr)
        sys.exit(1)
    if response.status_code != 200:
        print(f"[ERROR] server.py on the NAS refused ({response.status_code}): {response.text}", file=sys.stderr)
        sys.exit(1)

    entries = response.json()
    if not entries:
        print("[INFO] Nothing to pull.")
        return

    # One transaction for all entries: commit only if every entry fits.
    # live: the connection to haddolib.db in the VM.
    with closing(connect(str(db_path))) as live:
        try:
            lines = apply_entries(live, entries)
        except (BookNotFound, TagsChanged) as error:
            live.rollback()
            print(f"[ERROR] {error}", file=sys.stderr)
            print("[ERROR] Nothing applied.", file=sys.stderr)
            sys.exit(1)
        live.commit()

    # The last entry applied, not the last entry in tag_log.db: an entry
    # written after the GET above must stay unpulled.
    up_to = entries[-1]["entry_id"]
    try:
        response = requests.post(server + "/api/tag-log/pulled", json={"up_to": up_to}, timeout=30)
        failure = None if response.status_code == 200 else f"{response.status_code}: {response.text}"
    except requests.RequestException as error:
        failure = str(error)
    if failure:
        # haddolib.db in the VM has the entries now; pulling again would find
        # every book's tags changed and refuse. Marking them by hand is the way out.
        print(
            f"[ERROR] haddolib.db in the VM has the entries up to {up_to}, but server.py on the NAS was not told ({failure}).",
            file=sys.stderr,
        )
        print("[ERROR] Do not pull again.", file=sys.stderr)
        print(f"[ERROR] Open {server}/docs and call POST /api/tag-log/pulled with up_to {up_to}.", file=sys.stderr)
        sys.exit(1)

    count = f"{len(lines)} entr{'y' if len(lines) == 1 else 'ies'}"
    # Local time with its offset, e.g. 2026-12-09T17:02:06+01:00.
    try:
        append_pull_log(REPO_ROOT / PULL_LOG, lines, datetime.now().astimezone())
    except OSError as error:
        # The pull itself worked; only the list could not be written. Show it here instead.
        print(f"[ERROR] Could not write {PULL_LOG.as_posix()}: {error}", file=sys.stderr)
        print(f"[INFO] Pulled {count}:")
        for line in lines:
            print(f"  {line}")
        return
    print(f"[INFO] Pulled {count}, listed in {PULL_LOG.as_posix()}")


if __name__ == "__main__":
    main()
