# haddolib

**Catalogue and curate a shared library of ~3,200 books.**

> ⚠️ **NO PORT FORWARDING -- DANGEROUS.** Neither nginx nor `server.py` on the NAS asks for a password: anyone who reaches port 8080 or 8081 can read the whole catalogue and replace the database (`PUT /api/database`). Never forward these ports in the router. From outside the home network, always connect through a VPN into the home network.

**Which command, on which machine, for which task:** `docs/COMMON_TASKS.md`.

## 1 What haddolib is

The "Magazin" is a basement room lined with IKEA Kallax shelving, holding a library Frank and his wife have built up over many years -- ~3,200 books there, plus ~400 elsewhere in the house. Two house moves and a flood scrambled the old order; haddolib is the tooling behind a systematic effort to catalogue everything and slowly restore a browsable one.

The system follows one philosophy: **human-curated, tool-assisted.** Excel (`racks.xlsm`) is the workbench and the frontend; a local SQLite database is the master record beneath it, reached from Excel through PyXLL. Scripts and the database support the human work -- they don't replace it.

haddolib is **not** a generic library-management system. It is a tool for two people -- at most five, counting close friends and family -- and within that scope it may end up *more* tailored than any off-the-shelf system, because it fits exactly one collection and one workflow. "Fits us exactly" and "no over-engineering" are the same instruction.

## 2 Where it is now

- **Database:** five tables and one view, created from `data/haddolib_default_schema.sql` (`DEFAULT_SCHEMA` in `database.py`).
- **Working in Excel:** the import (crossing 1), the bookshelf view and the read queries, tag management (crossing 2), and the +/- snapshot cycle (section 4).
- **Not built yet:** cover management (crossing 3) and bibliographic editing (crossing 4).
- **Siblings:** haddoapp shows the library on the iPhone, read from `haddolib.db` on the NAS; `pdf-annotations` gets ISBNdb synopses for its PDF library from haddolib's scripts (section 5).
- **Physical track:** scanning is nearly through the Magazin; rack 15 (cookbooks) and ~400 books elsewhere in the house remain. New books go through a scan sheet and `make scan-lookup` (section 5.8).

The record of what was built and when is in `HISTORY.md`; where the project goes next is in `GOALS.md`; concrete open work is in `TODO.md`. The databases and servers of both projects, each named by its file or program and its place, are in `docs/GLOSSARY.md`; the same file is in haddoapp.

## 3 Architecture

Upstream scripts on the Mac feed the Excel workbench; PyXLL "crossings" move data between Excel and the SQLite database in the Windows VM; everything that reads does so through one view.

```mermaid
flowchart TD
    UP["Upstream (Mac): barcode scans + photos<br/>-> scan sheet -> make scan-lookup -> racks.xlsm"]
    X["Excel workbench -- racks.xlsm (the frontend)"]
    UP --> X

    subgraph CR["PyXLL crossings (Windows VM)"]
        C1["1 - Import -- batch, insert-only"]
        C2["2 - Tag management -- dialog"]
        C3["3 - Cover management (not built)"]
        C4["4 - Bib editing (not built)"]
    end
    X --> C1 & C2 & C3 & C4

    subgraph DB["haddolib.db in the VM (SQLite)"]
        T["book, book_revision, cover, tag/book_tag"]
        V["book_current -- the read layer (LEFT JOIN)"]
        T --> V
    end
    C1 --> T
    C2 --> T
    C3 --> T
    C4 --> T
    V --> X
    V -- "snapshot (xlsx)" --> X
    DB -- "make sync (push), to haddolib.db on the NAS" --> APP["haddoapp (iPhone)"]
    APP -- "tags, back with make sync (pull)" --> DB
```

### 3.1 Physical model

Books live in IKEA Kallax units ("racks"), each subdivided into boxes numbered top-to-bottom, left-to-right when facing the rack. Configurations in use: 4x4, 5x5, 3x4, 2x4, 2x5 and 2x2 boxes; about 15 racks and 256 boxes. Racks 1-8 stand freestanding and load from **both sides** -- front and back are separate racks with their own box numbering; the rest stand against walls, front only.

A book's address is stored on its row as `room` / `space_label` / `bin_label` / `position`. "Space" and "bin" are the general terms; in the Magazin a space is a rack and a bin is a box, stored as labels like `rack 03` and `box 07`. In the grid, haddoapp shows only the numbers, e.g. `01 / 03 (7)`; the book page shows the labels as stored. The labels are zero-padded, so a plain text sort is the shelf order; they were generated in Excel when the first import was built from the scanning protocols. `position` is a `REAL`, so a book can be slotted in at 1.5 between 1 and 2.

The upstream scanning pipeline: the barcode scanner types ISBNs into Notepad++. A book without a barcode gets its ISBN typed in from inside the book, a short note to recognise it, or an empty line. The lines are copied into a scan sheet together with the location, and `make scan-lookup` turns it into a lookup sheet for `racks.xlsm` (section 5.8); covers are downloaded into `data/covers/` (`scripts/cover_download.py`). The earlier pipeline is still in the repo: the NETUM scanner's `.txt` files with control barcodes for `||BOX||` (next box), `||PH||` (photo taken, no usable barcode), `||DEL||` and `||END||` (`tools/control_sheet.py` prints the control sheet), the ISBNdb scripts `scripts/isbndb_*.py`, and a local vision model that reads title and author from a cover photo (`scripts/photo_analysis.py`).

### 3.2 Schema -- five tables and one view

One row in `book` is one physical book.

- **`book`** -- identity, inline location, `book_status`, free `book_note`, and `preferred_cover_id`. `book_id` is the key that `book_revision`, `cover` and `book_tag` point at. It stays the same while a book is corrected or moved within one database; a bootstrap and re-import (the +/- cycle, section 4) gives every book a new `book_id`. `isbn13` is nullable and `UNIQUE`: SQLite treats NULLs as all different, so every photo or pre-ISBN book can be NULL, while a real ISBN can't be added twice.
- **`book_revision`** -- append-only bibliographic snapshots, words only (no cover fields). Each row is a complete picture at one moment; the newest wins. A blank field means *empty*, not *unchanged*.
- **`cover`** -- one row per image (`cover_ref`, `cover_source`, `cover_status`), zero to many per book. Which cover to show is `book.preferred_cover_id`; `ON DELETE SET NULL` keeps it from pointing at a deleted cover.
- **`tag` + `book_tag`** -- many-to-many, case-insensitive (`NOCASE` unique index; the first spelling is stored).
- **`book_current`** -- the view everything reads. A `LEFT JOIN` from `book` to its newest revision and to its preferred cover, so a book without a revision or a cover still appears, with NULL in those fields.

### 3.3 The read path

Everything reads `book_current`, never the base tables. `query_core.py` offers two kinds of entry point:

- **`query(conn, name, *params)`** -- a dispatcher over the named statistics and location queries (rooms, spaces, bins, counts by status, source and so on). Excel calls it as `haddo_query(name, ...)`.
- **List queries** -- `books_by_bin`, `books_by_title`, `books_by_author`, `books_by_tags`, `books_by_ids` and `all_books`, each returning `list[dict]`: all `book_current` columns plus a `tags` key (comma-joined, sorted alphabetically). Each orders by `room, space_label, bin_label, position`, so results read in the order the books stand on the shelves. Title and author search is case-insensitive substring search.

The list queries reach Excel as opaque handles (section 5.4). `tag_stats` lists every tag with its count, orphans included; `haddo_tag_stats` returns it as a 2D range.

### 3.4 The write path

Data reaches the database only through PyXLL crossings.

**Crossing 1, the import, is batch-driven and insert-only.** It runs through pure layers:

- `roster.py` maps one sheet row into book / revision / cover / tag parts (`FIELD_MAP`).
- `roster_import.py` writes a row and drives the batch: duplicates are found by `isbn13`, or, for a book without an ISBN, by its photo `cover_ref` among photo books; each row commits on its own, and a row that fails is recorded without stopping the run; an `ImportSummary` counts every outcome.
- `bridge_core.py` parses the block, writes the rejected file and packs the summary string. `run_import_dry_run` runs the same import on an in-memory copy of the database (`database.copy_into_memory`), so `haddolib.db` in the VM stays as it is, and writes the rows the import would insert to a second file (section 5.3).
- `pyxll_bridge.py` is the thin `@xl_macro` shell (`haddo_import`, and `haddo_import_dry_run` for the "import dry run" button); VBA owns the buttons and the message box.

A row is rejected with one of these reason codes: `non_numeric_value` (text in a numeric column, checked before mapping), `invalid_isbn13` (wrong check digit), `duplicate_isbn13`, `duplicate_photo`, `no_key` (neither ISBN nor photo), `status_blank` and `incomplete_location` (a bin without a space, or a space without a room). Each check is a small function; adding one means appending a function and a test.

**Crossing 2, tag management,** is dialog-driven: `tag_core.set_tags` replaces all tags of a book (unknown tags are created); `haddo_set_tags` commits it, and `haddo_refresh_handle` reloads the books behind a handle so the bookshelf shows the change. Before writing, `haddo_set_tags` asks `server.py` on the NAS (`NAS_URL` in `database.py`) for tag changes not yet pulled; if there are any, or `server.py` on the NAS cannot be reached, nothing is written and the bookshelf shows a message ("Tags NOT saved: ..."). The bookshelf refreshes its handle before it opens the tag dialog, so the dialog starts from the tags the database has now, e.g. after a `make sync`.

### 3.5 Pure core, thin PyXLL

All real logic -- `roster`, `roster_import`, `bridge_core`, `query_core`, `tag_core`, `snapshot_core`, `catalog`, `common`, `app_books` -- uses only the standard library and `sqlite3` (plus `openpyxl` for `common.write_xlsx`) and is tested on the Mac. `pyxll_bridge.py` only marshals values and opens and closes a connection per call. So the Windows VM only has to prove that marshalling works, not that logic works.

`server.py` is a second thin shell, for the network: it calls `app_books.read_books` and opens and closes a read-only connection per request, it hands a pushed database to `push_core.replace_database`, and it sets tags through `tag_log_core` (section 5.5).

## 4 The +/- cycle

Corrections to the library are made in Excel, and the database is rebuilt from them. While it is rebuilt, the phones are closed: `haddolib.db` on the NAS is empty, so they show 0 books and cannot set tags, and nothing set on a phone can get lost or clash with the sheets. One cycle, here for books whose `cover_status` is `missing` (step by step, with what each command shows: `docs/COMMON_TASKS.md`, task 2):

1. `make sync` (in the VM) brings the last phone tags into `haddolib.db` in the VM.
2. `make bootstrap` (in the VM) writes the whole library to `data/import/YYYYMMDD_HHMMSS_snapshot.xlsx`, then re-creates an empty database. It asks before deleting the existing one. Before that, it asks `server.py` on the NAS whether tag changes are waiting to be pulled, and refuses if so (see below).
3. `make push` (in the VM) sends the empty database to `server.py` on the NAS: the phones show 0 books, and a tag saved on a phone is refused.
4. Copy the snapshot into a new sheet of `racks.xlsm`.
5. Filter `cover_status <> missing` and copy those rows to a "- missing" sheet: the part that stays as it is.
6. Filter `cover_status = missing` and copy those rows to a "+ missing" sheet: the part to work on.
7. Work on the "+" rows -- here: take a photo, enter its file name in `cover_ref`, set `cover_source` to `own_photo` and `cover_status` to `missing_fixed`.
8. On the "-" sheet, then on the "+" sheet: press "import dry run", fix what it finds, then press "import".
9. `make copy-media` (on the Mac) copies the new photos to the NAS.
10. `make sync` (in the VM) sends the rebuilt database to the NAS; the phones show the books again.

**When `make bootstrap` refuses** because tag changes on the NAS are not yet pulled (a phone set a tag between steps 1 and 2): run steps 1 and 2 again. Nothing is lost, because the sheets are made only from the snapshot of step 2. It also refuses when `server.py` on the NAS cannot be reached.

Each import sheet is a copy of an earlier one, so it already has its buttons and a defined name for the import block:

```
=BEREICH.VERSCHIEBEN('import 3 (+missing)'!$A$1;0;0;ANZAHL2('import 3 (+missing)'!$B$1:$B$5000);ANZAHL2('import 3 (+missing)'!$A$1:$AT$1))
```

The rows are counted in column B, which is `room` in a snapshot: a row with an empty `room` shortens the block, and the rows at the end are left out. `Import.bas` hands the named block to `haddo_import`, or to `haddo_import_dry_run` for the dry run.

Opening a snapshot needs no type settings: it is an xlsx with typed cells, so ISBNs stay text (leading zeros included) and numbers like `height_cm` stay numbers.

Excel prepares the data before it reaches the import: the `STRINGDATUM` lambda in `racks.xlsm` turns a year number into `"2004"`, a date serial into `"YYYY-MM-DD"`, and keeps text as it is; the rack and box labels come from Excel too (section 3.1).

`racks.xlsm` holds every cycle's sheets, so the database could in principle be rebuilt by replaying them in order.

**What does not survive a cycle:** only the preferred cover and the newest revision of each book go into a snapshot; tags without any book disappear; and every book gets a new `book_id`.

## 5 Contracts

These are the boundaries the code relies on.

### 5.1 VBA <-> Python

- VBA orchestrates and owns the UI; Python is stateless and never touches Excel's object model. Data flows VBA -> Python -> VBA.
- The import receives a named range as a 2D structure of raw cell values. `common.as_text` / `as_int` / `as_real` do all the typing; a blank cell becomes `None`, which becomes NULL.
- The import returns one string: `key<TAB>value` lines, which VBA splits into a dictionary. Bulk results (rejected rows) go to a file on disk, whose path is in that string (`rejected_rows_file`). The dry run adds one key, `inserted_rows_file`, and its summary line starts with "DRY RUN -- nothing was written:".
- `racks.xlsm` is the source of truth for the VBA code. `bas/` holds exported copies, kept for reading; they are never edited or imported back.

### 5.2 The import vocabulary

- `roster.FIELD_MAP` maps header strings to columns. Column order is free; a blank header skips the column; an unknown header is reported, never fatal. `tags` is comma-separated.
- Every column name is unique across the whole vocabulary (`book_status`, `cover_status`, `revision_source`, `cover_source`, ...), so no name needs a table prefix.
- A snapshot's columns (`snapshot_core.SNAPSHOT_FIELDS`) are exactly the `FIELD_MAP` keys plus `tags`, so a snapshot can be imported as it is. A check at import time raises an error if the two ever drift apart.

### 5.3 The rejected file

- `data/import/YYYYMMDD_HHMMSS_rejected.xlsx`, one per import run, with typed cells.
- Columns: `rejected_reason` (the reason code, or the error message), `rejected_detail` (the offending cell, for field-level checks), then the original row unchanged.
- It can be fixed and imported again: the import strips a leading `rejected_reason` and `rejected_detail` column.
- An import dry run writes `YYYYMMDD_HHMMSS_dry_run_rejected.xlsx`, the same kind of file, and `YYYYMMDD_HHMMSS_dry_run_inserted.xlsx`: the rows the import would insert, with the original columns only, so it has the shape of an import sheet.
- `data/import/` is git-ignored and must exist; the code does not create it.

### 5.4 Handles

List queries reach Excel as opaque handle strings, `haddo:{session_id}:{kind}:{token}`, kept in a catalog (`catalog.py`). VBA reads them through `haddo_len`, `haddo_get_field` and `haddo_release`, which work for every kind of handle. Handles expire after 600 seconds unused (`haddo_sweep_handles` removes them); the session part makes handles from before a PyXLL reload recognisably stale. `haddo_get_field` names the available fields when asked for an unknown one.

### 5.5 haddoapp

`server.py` sends haddoapp its books at `GET /api/books`: it opens the database read-only and returns the list that `read_books` in `app_books.py` builds. `server.py` on the NAS works on `haddolib.db` on the NAS; `server.py` on the Mac (`make serve`) works on `haddolib-copy.db` (`data/haddolib-copy.db` in haddoapp's folder; haddoapp's README describes how the copy is made). haddoapp itself never reads the database.

`/api/books` sends a list with one object per book, in shelf order (`room`, `space_label`, `bin_label`, `position`, then `book_id`), read from the view `book_current` and the tables `book_tag` and `tag`:

| Field              | Type            | Content                                                                                                 |
| ------------------ | --------------- | ------------------------------------------------------------------------------------------------------- |
| `book_id`          | number          | identity of the book in `haddolib`                                                                      |
| `isbn13`           | string or null  | ISBN-13, if known                                                                                       |
| `title`            | string or null  | from the newest revision; null if the book has none                                                     |
| `authors`          | string or null  | from the newest revision, as stored: older entries comma-separated, newer ones as `Author 1 / Author 2` |
| `publisher`        | string or null  | from the newest revision                                                                                |
| `date_published`   | string or null  | from the newest revision, in mixed forms, e.g. `2020-09` or `2025`                                      |
| `pages`            | number or null  | from the newest revision                                                                                |
| `binding`          | string or null  | from the newest revision                                                                                |
| `language`         | string or null  | from the newest revision; older entries two letters (`de`), newer ones three (`deu`)                    |
| `room`             | string or null  | e.g. `Magazin`                                                                                          |
| `space_label`      | string or null  | e.g. `rack 01`                                                                                          |
| `bin_label`        | string or null  | e.g. `box 01`                                                                                           |
| `position`         | number or null  | order within the box                                                                                    |
| `tags`             | list of strings | sorted by name, ignoring upper/lower case; empty if no tags                                             |
| `cover_file`       | string or null  | path of the cover image, relative to the app (see below)                                                |
| `cover_ref`        | string or null  | as stored: a URL or a photo's file name; with `isbn13`, the key for setting tags                        |
| `synopsis_file`    | string or null  | path of the synopsis, relative to the app, e.g. `synopses/9780000000002.txt`; null if the book has none |
| `book_note`        | string or null  | free note on the book                                                                                   |
| `book_status`      | string or null  | workflow state of the book, e.g. `ready`                                                                |
| `revision_source`  | string or null  | source of the newest revision, e.g. `isbndb`, `manual`                                                  |
| `revision_comment` | string or null  | why the newest revision exists, e.g. `bulk import`                                                      |
| `cover_source`     | string or null  | source of the preferred cover, e.g. `isbndb`, `own_photo`; null if the book has no cover                |
| `cover_status`     | string or null  | workflow state of the preferred cover, e.g. `beautiful`; null if the book has no cover                  |

The workflow fields (`book_status` to `cover_status`) come with their default values; the app decides which values the book page shows.

`cover_file` is made from `cover_ref` of the preferred cover:

- a URL (from ISBNdb) -> `covers/` + the last part of the URL
- anything else (an own photo) -> `photos/` + `cover_ref`, spaces unchanged; the app encodes them
- no cover -> `null`

An invented example:

```json
{
  "book_id": 1,
  "isbn13": "9780000000002",
  "title": "Über Bücher",
  "authors": "Erika Mustermann",
  "publisher": "Musterverlag",
  "date_published": "2020-09",
  "pages": 312,
  "binding": "Taschenbuch",
  "language": "deu",
  "room": "Magazin",
  "space_label": "rack 02",
  "bin_label": "box 01",
  "position": 2.0,
  "tags": ["Mathematik", "Physik"],
  "cover_file": "covers/1234567890.jpg",
  "cover_ref": "https://images.isbndb.com/covers/1234567890.jpg",
  "synopsis_file": "synopses/9780000000002.txt",
  "book_note": "annotated",
  "book_status": "ready",
  "revision_source": "isbndb",
  "revision_comment": "bulk import",
  "cover_source": "isbndb",
  "cover_status": "beautiful"
}
```

`covers/`, `photos/` and `synopses/` are haddolib's `data/covers/` (as `cover_download.py` saves the files), `data/photos/` and `data/synopses/`, linked or mounted into the app's folder.

`server.py` (FastAPI) delivers the same list over the network: `GET /api/books` returns exactly what `read_books` returns. It reads its database and synopses folder from the environment variables `HADDOLIB_DB` and `HADDOLIB_SYNOPSES`, opens the database read-only for each request, and stops at start if either is missing. At start it prints the SQLite version (the schema's `STRICT` tables need 3.37 or newer). `make serve` runs it on the Mac against `haddolib-copy.db`; `/docs` lists the endpoints and lets you try them.

`PUT /api/database` is the receiving end of a push (section 6.2): the request body is the database file itself. `push_core.replace_database` writes it to `haddolib.db.new` next to the database, checks it (the first bytes of a SQLite file, SQLite's quick check, a `book` table) and only then renames it to `haddolib.db`, so a request sees either the old database or the new one, never a mix. The answer is `{"books": N}`; anything that is not a haddolib database is refused with 400, and the old database stays as it was. While `tag_log.db` has entries not yet pulled, a push is refused with 409 ("N tag change(s) not yet pulled: run make sync in the VM terminal."): the pushed database lacks those changes. The check runs under the write lock, so no tag write can slip in between the check and the replacement.

`PUT /api/book-tags` sets a book's tags (the app's way of tagging, from haddoapp's book page). The request names the book by its natural key, as the import does: `isbn13`, or for a book without an ISBN its `cover_ref`; never by `book_id`, which a bootstrap renumbers. It also carries `tags_before`, the tags the app showed, and `tags`, the tags the book should have: `{"isbn13": "9780000000002", "tags_before": ["Physik"], "tags": ["Physik", "Mathematik"]}`. The answer is `{"tags": [...]}`, the tags as stored (an existing tag keeps its first spelling). Refused with 404 if no book has the key, 409 if the book's tags are no longer `tags_before` (someone changed them meanwhile; the app should reload), 400 if a tag name contains a comma. `tag_log_core.set_tags_logged` writes the tags and an entry in `tag_log.db` in one transaction across both files (SQLite `ATTACH`).

`tag_log.db` is a database file of its own next to `haddolib.db`, with one table `tag_log`: `entry_id`, `logged_at` (UTC), `isbn13` or `cover_ref` (the key that found the book), `tags_before`, `tags_after` (comma-separated) and `pulled_at` (empty until a pull has applied the entry). For the pull: `GET /api/tag-log` lists the entries not yet pulled, oldest first, and `POST /api/tag-log/pulled` with `{"up_to": N}` marks the entries up to N as pulled (refused with 400 if N is beyond the last entry, so that no later entry counts as pulled before it exists). The endpoints that write share one lock, so a tag write never lands in a database that a push is replacing.

**Error messages in haddoapp.** The same table is in haddoapp's README ("Error messages"); the two are kept the same. When saving fails, the tag sheet stays open with its ticks, and the message shows in red below its title. When loading the books fails, the message replaces the page, but only while the app has no books yet; otherwise the grid keeps the books it has. The messages are written in haddoapp's `src/saveTags.js` (`STATUS_MESSAGES`) and in `fetchBooks` in its `src/App.jsx`.

Saving tags ("Fertig" in the tag sheet):

| Code      | Who answers     | Reason                                                                                                                            | Message on the phone                                                                                            |
| --------- | --------------- | --------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------- |
| none      | nobody          | the phone reaches no server: airplane mode, guest Wi-Fi, NAS off                                                                  | Keine Verbindung zum Server                                                                                     |
| 409       | `server.py`     | the book's tags changed since the tag sheet opened (another device saved in between)                                              | Die Tags wurden inzwischen geändert, hier sind die aktuellen (409); the ticks start again from the current tags |
| 404       | `server.py`     | no book with this `isbn13` (or `cover_ref`) in the database, e.g. a book the last push did not include                            | Buch nicht (mehr?) gefunden (404)                                                                               |
| 500       | `server.py`     | a bug or an unexpected error in the server, e.g. a database it cannot open                                                        | Server-Fehler (500)                                                                                             |
| 500       | Vite (Mac only) | during development, `make serve` in `haddolib` is not running                                                                     | Server-Fehler (500)                                                                                             |
| 502       | nginx           | nginx is reached, `server.py` is not: stopped, crashed, or restarted at a new address (then restart the container `haddoapp` too) | Server antwortet nicht (502)                                                                                    |
| 504       | nginx           | `server.py` takes the request but does not answer within 60 seconds; it may still store the tags, which a second "Fertig" shows   | Server antwortet nicht schnell genug (504)                                                                      |
| 400       | `server.py`     | a tag name contains a comma; cannot happen from the app, which refuses the comma itself                                           | Unbekannter Fehler (400)                                                                                        |
| 422       | `server.py`     | the request body has the wrong shape; cannot happen from the app                                                                  | Unbekannter Fehler (422)                                                                                        |
| any other | --              | --                                                                                                                                | Unbekannter Fehler (code)                                                                                       |

Loading the books (the grid):

| Code     | Who answers                | Reason   | Message on the phone                       |
| -------- | -------------------------- | -------- | ------------------------------------------ |
| none     | nobody                     | as above | Bücher konnten nicht geladen werden        |
| any code | nginx, `server.py` or Vite | as above | Bücher konnten nicht geladen werden (code) |

A 4xx means `server.py` is running and refuses this one request. A 5xx means something between the phone and the database is broken: 502 and 504 come from nginx, 500 from `server.py` (or from Vite on the Mac).

### 5.6 pdf-annotations

`pdf-annotations` manages a library of PDFs named `(Author[+Author...] YYYY[a]) Title.pdf`. haddolib fetches their synopses from ISBNdb:

- `make pdf-lst-to-queries` turns `data/input/pdfs.lst` (a list of PDF file names) into `data/output/pdfs_query.csv`.
- `make isbndb-synopsis` writes one `<pdf_id>.txt` per PDF into `~/Obsidian/Papers/Collection/Synopses`, where `pdf_id` is the part in parentheses. A file with text is a synopsis (UTF-8 with BOM); an empty file means "looked up, nothing found". Existing files are skipped unless `--force` is given.
- `pdf-annotations` reads that folder (`make fill-synopses` there). The folder and the file format are the whole contract; no code is shared.

### 5.7 Book synopses

`make isbndb-synopsis-isbn13` fetches the synopsis of every book that is known to be on ISBNdb and writes one `<isbn13>.txt` per book into `data/synopses/` (not in git):

- **Input:** a snapshot xlsx, by default the newest `YYYYMMDD_HHMMSS_snapshot.xlsx` in `data/import/` (an Excel lock file like `~$...` is ignored) (`-i FILE` names another one). It takes the rows with `revision_source` = `isbndb` and an `isbn13`. This is the one script that reads a snapshot, not a `.lst` file; the snapshot is the only place where the catalogue's ISBNs and sources are listed together, and `make snapshot` runs in the VM. A new book is therefore picked up after the next snapshot.
- **Calls:** up to 100 ISBNs per bulk call, about one call per second -- some 30 calls for the whole library.
- **Files:** same contract as in section 5.6. A file with text is a synopsis (UTF-8 with BOM); an empty file means "looked up, nothing found"; existing files are skipped unless `--force` is given. The text is stored as ISBNdb returns it.
- **Failure:** a failed call (VPN, quota) stops the run with exit code 1 and writes nothing for that batch, so a failure is never recorded as "nothing found". A rerun carries on.

### 5.8 Scan sheet -> lookup sheet

Three kinds of sheet, one name each. A **scan sheet** is filled in after scanning; it is the input of `make scan-lookup`. A **lookup sheet** is what `make scan-lookup` writes. An **import sheet** is a sheet in `racks.xlsm` with an "import" button (section 4). "Import" always means sheet -> database; moving data between Excel files is "copy". A lookup sheet becomes an import sheet when it is copied into `racks.xlsm`.

`make scan-lookup ARGS="-i data/input/<name>.xlsx"` (`scripts/scan_lookup.py`):

- **Input:** the first sheet of the scan sheet, columns found by name: `room`, `space_label`, `bin_label`, `position`, `isbn`. Empty rows are skipped. Format `isbn` as Text in Excel. In the `isbn` cell, hyphens and spaces are removed; digits only (or 9 digits and `X`) is an ISBN candidate, and an ISBN-10 becomes an ISBN-13; anything else is a note.
- **Calls:** every valid ISBN once, up to 100 per bulk call, about one call per second.
- **Output** in `data/output/`: `<name>_lookup.xlsx` with exactly the snapshot columns, so it imports as it is; `<name>_cover_urls.txt`, one cover URL per line, for `cover_download.py`. Synopses go to `data/synopses/` under the contract of section 5.7; existing files are kept.
- **Failure:** a failed call stops the run with exit code 1 before anything is written. A rerun is cheap, so a wrong ISBN is fixed in the scan sheet and the script run again.

The state of a row is in its status fields only:

| Case | `isbn13` | `book_status` | `revision_source` / `revision_comment` | `cover_ref` / `cover_source` / `cover_status` | `book_note` |
|---|---|---|---|---|---|
| empty, or a note | -- | `no_isbn` | -- | -- | the note, if any |
| invalid ISBN | as scanned | `check_isbn` | -- | -- | -- |
| not on ISBNdb | ISBN-13 | `not_in_isbndb` | -- | -- | -- |
| on ISBNdb, with cover | ISBN-13 | `ready` | `isbndb` / `bulk import` | URL / `isbndb` / `unreviewed` | -- |
| on ISBNdb, no cover | ISBN-13 | `needs_cover` | `isbndb` / `bulk import` | -- | -- |

Book details from ISBNdb: numbers are numbers, a missing value is an empty cell; `authors` are joined with ` / ` (ISBNdb gives some as "Last, First"), `dewey_decimal` with `, `; `edition`, `subtitle` and `subjects` stay empty. The cover URL is ISBNdb's `image`, never `image_original`, whose key expires. A `cover_status` without a `cover_ref` is not stored on import, so "needs a photo" is a `book_status` (`needs_cover`).

After the lookup, in `racks.xlsm`: review the covers, take photos, type in missing details. A row with typed-in book details needs `revision_source` = `manual`. On import, a row without `isbn13` is rejected as `no_key` until a photo is in `cover_ref`, and a `check_isbn` row as `invalid_isbn13`.

## 6 Running

### 6.1 Where things run

| | Mac | Windows VM (Parallels) |
|---|---|---|
| Repository | `~/Projects/haddolib` | the same folder, through the Parallels share |
| Python env | `.venv` | `.venv-win` (adds `pyxll`) |
| Runs | `make test`, all `scripts/` (ISBNdb, VLM, covers, synopses), haddoapp | `racks.xlsm`, PyXLL, `haddolib.db` in the VM, `make bootstrap` / `backup` / `snapshot` |

The `Makefile` works on both sides (Git Bash and GNU Make in the VM).

Every way of seeing or working with the books uses one of three databases: `haddolib.db` in the VM, `haddolib-copy.db` on the Mac (`data/haddolib-copy.db` in haddoapp's folder) and `haddolib.db` on the NAS (`docker/haddolib/db/haddolib.db`):

| Where | What you open | Goes through | Reads |
|---|---|---|---|
| VM | `racks.xlsm` (import, snapshot, tags form) | PyXLL | `haddolib.db` in the VM |
| Mac | `http://localhost:3000`, or `<Mac address>:3000` on the iPhone | Vite (`make dev` in haddoapp) -> `server.py` on the Mac (`make serve`) | `haddolib-copy.db` on the Mac |
| Mac | `http://localhost:8000/docs` | `server.py` on the Mac directly (`make serve`) | `haddolib-copy.db` on the Mac |
| NAS | `192.168.178.137:8080`, the home-screen app | nginx (container `haddoapp`) -> `server.py` on the NAS (container `haddolib-server`) | `haddolib.db` on the NAS |
| NAS | `192.168.178.137:8081/docs` | `server.py` on the NAS directly | `haddolib.db` on the NAS |

`make push` in the VM replaces `haddolib.db` on the NAS with `haddolib.db` from the VM (section 6.2). `haddolib-copy.db` on the Mac is still made by hand.

### 6.2 The database

- `haddolib.db` in the VM is `C:\SQLite\haddolib\haddolib.db`, on the VM's own disk (`DEFAULT_DB` in `database.py`). It is never in git. Where the code says "live" (e.g. the variable `live` in `tools/pull_db.py`), it means this database.
- Every connection is opened through `database.connect`: foreign keys on, rollback journal (`DELETE`), rows readable by column name.
- `make backup` copies it with SQLite's backup API into a timestamped folder under `Y:\Projects\haddolib\bak` and `X:\SQLite-bak\haddolib`.
- Tests use a fresh in-memory database per test (`empty_db` in `tests/conftest.py`).
- **`server.py` on the NAS** (section 5.5) runs in the Docker container `haddolib-server`, built from `Dockerfile` and `compose.yaml` in the repo root. In the shared folder `docker` it uses `haddolib/server/` (the files `make deploy-server` copies there; the project folder in Container Manager), `haddolib/db/` (`haddolib.db` on the NAS) and `haddolib/synopses/`. `db` is mounted read-write, because a push writes there; `synopses` is mounted read-only. `server.py` on the NAS answers on port 8081. `requirements-server.txt` pins its libraries to the versions on the Mac.
- **haddoapp's nginx container** `haddoapp` (port 8080) belongs to the same project, so it reaches `server.py` on the NAS by the container's name, `haddolib-server`. `compose.yaml` gives it read-only mounts: `docker/haddoapp` (the app), `haddolib/covers`, `haddolib/photos` and `haddolib/synopses` inside it, and its config `nginx/default.conf` (from this repo, copied to `server/nginx/` by `make deploy-server`). nginx serves the app's files and passes every request for `/api/` on to `haddolib-server`, so the app reaches `server.py` on the NAS at `http://192.168.178.137:8080/api/...`. `haddolib-server` starts first (`depends_on`), because nginx looks up its name when it starts. Its image `nginx` is downloaded, not built. FastAPI's `/docs` page is not under `/api/` and stays reachable directly on port 8081.
- **Setting up `server.py` on the NAS, the first time:** in `docker/haddolib/`, create the folders `server` and `db`; copy `haddolib.db` from the VM to `db/haddolib.db` (Excel closed, no `-journal` file next to it); `make deploy-server`; in Container Manager, Projekt -> Erstellen, name `haddolib`, path `docker/haddolib/server`, with the existing `compose.yaml`, no Web Station portal. The first build downloads the Python image and the libraries. `server.py` does not start without a database, so this first copy is made by hand; from then on, `make push` replaces it.
- **Rebuilding `server.py` on the NAS after a code change.** The code is copied into the image when it is built. "Neustart" restarts the old image, and "Erstellen" builds only if the project has no image. So, in this order:
  1. `make deploy-server`
  2. Container Manager: Projekt -> `haddolib` -> Aktion -> **Bereinigen** (removes the project's container and network, keeps the image)
  3. Image -> delete **`haddolib-haddolib-server`** (leave `python` and `nginx` alone)
  4. Projekt -> `haddolib` -> Aktion -> **Erstellen** (builds steps 1 to 8, then starts the container)
  5. Check: `curl -sS -D - -o /dev/null http://192.168.178.137:8081/api/books` shows the headers of the answer. The first line is `HTTP/1.1 200 OK`. (`-sS`: no progress bar, but errors are shown; `-D -`: print the headers; `-o /dev/null`: throw the list of books away.)
- **Pushing `haddolib.db` from the VM** (in the VM): `make push` runs `make backup`, copies `haddolib.db` in the VM into memory with SQLite's backup API (Excel may stay open), sends it with `PUT /api/database` to `NAS_URL` and compares the book count `server.py` on the NAS answers with its own. `NAS_URL` is `http://192.168.178.137:8081`, `server.py` on the NAS itself: nginx on port 8080 refuses request bodies over 1 MB, and the database is about 2 MB. The folder `db` is mounted, not built into the image, so a push needs no rebuild; `server.py` reads the new file with the next request.
- **`tag_log.db` on the NAS** (section 5.5) lives in the same folder `db`, created by the first tag write. A push replaces only `haddolib.db`, so the entries survive it and wait there until a pull.
- **Pulling the tag changes** (in the VM): `make pull` runs `make backup`, fetches the entries not yet pulled (`GET /api/tag-log`) and applies them to `haddolib.db` in the VM one after another, in one transaction (`tag_log_core.apply_entries`): each book is found by its natural key, and its tags must be the entry's "tags before". If one entry does not fit, nothing is applied, and the message names the entry, its book, and the tags expected, found and to be set. Then it tells `server.py` on the NAS the last entry it applied (`POST /api/tag-log/pulled`) and adds the applied entries to `data/output/pull.log`, one line per entry, below a line with the time of the pull; the shell shows only how many there were. `data/output/` is ignored by git, because the lines name real books. If that last call fails, the message says so: do not pull again, mark the entries on the `/docs` page of `server.py` on the NAS (`http://192.168.178.137:8081/docs`) instead.
- **Syncing, the daily way** (in the VM): after working in Excel, `make sync` runs `make backup` once, then the pull, then the push -- the push only if the pull worked ("Nothing to pull" counts as worked). So the tags set through `server.py` on the NAS come home first, and then `haddolib.db` from the VM, with them, replaces `haddolib.db` on the NAS.
- **The VM reaches `server.py` on the NAS over HTTP,** never through the share: the NAS shares mounted in the Finder disappear from the VM now and then, and their drive letters change. With WireGuard (Njalla) switched on in the VM, its `AllowedIPs` must leave out the home network `192.168.178.0/24`. Njalla's own line, `0.0.0.0/1, 128.0.0.0/1`, sends every address into the tunnel, the NAS included: a `/1` route is more specific than the normal default route `/0`, so it wins. WireGuard cannot exclude a range, only list ranges, so the line in use lists every IPv4 range except the home network (it has to be computed again if the router ever hands out other addresses):

  ```
  AllowedIPs = 0.0.0.0/1, 128.0.0.0/2, 192.0.0.0/9, 192.128.0.0/11, 192.160.0.0/13, 192.168.0.0/17, 192.168.128.0/19, 192.168.160.0/20, 192.168.176.0/23, 192.168.179.0/24, 192.168.180.0/22, 192.168.184.0/21, 192.168.192.0/18, 192.169.0.0/16, 192.170.0.0/15, 192.172.0.0/14, 192.176.0.0/12, 192.192.0.0/10, 193.0.0.0/8, 194.0.0.0/7, 196.0.0.0/6, 200.0.0.0/5, 208.0.0.0/4, 224.0.0.0/3, ::/1, 8000::/1
  ```

  To see which way a packet to the NAS takes, run `Find-NetRoute -RemoteIPAddress 192.168.178.137` in PowerShell in the VM: `InterfaceAlias` `Ethernet` is right, `wg-njalla` is wrong.

### 6.3 Make targets

- **`make test`** -- the whole test suite (on the Mac; also runs in the VM).
- **`make snapshot`** -- write the whole library to `data/import/YYYYMMDD_HHMMSS_snapshot.xlsx`.
- **`make bootstrap`** -- re-create an empty `haddolib.db` in the VM from the schema; asks before deleting the existing one, and writes a snapshot of it to `data/import/` first (nothing is deleted if that fails).
- **`make backup`** -- back up `haddolib.db` in the VM (see above).
- **`make isbndb-lookup` / `isbndb-search` / `isbndb-query`** -- ISBNdb lookups by ISBN, by free-text list, or one query with all editions.
- **`make photo-analysis`** -- read title and author from cover photos with a local vision model (Ollama).
- **`make pdf-lst-to-queries` / `isbndb-synopsis`** -- the synopses for `pdf-annotations` (section 5.6).
- **`make isbndb-synopsis-isbn13`** -- the synopses of the catalogue's books, from the newest snapshot (section 5.7).
- **`make scan-lookup`** -- scan sheet -> lookup sheet through ISBNdb (section 5.8).
- **`make serve`** -- `server.py` on the Mac at `http://localhost:8000`, against `haddolib-copy.db` (section 5.5).
- **`make deploy-server`** -- copy the files of `server.py` and nginx to `docker/haddolib/server/` on the NAS (section 6.2); then rebuild the project in Container Manager.
- **`make copy-media`** -- on the Mac: copy new or changed covers, photos and synopses to `docker/haddolib/` on the NAS; the shell shows how many per folder, `data/output/copy-media.log` their names.
- **`make push`** -- in the VM: back up `haddolib.db` in the VM, then send it to `server.py` on the NAS (section 6.2).
- **`make pull`** -- in the VM: back up `haddolib.db` in the VM, then apply the tag changes from `tag_log.db` on the NAS to it (section 6.2).
- **`make sync`** -- in the VM, the daily way: back up `haddolib.db` in the VM, pull, then push (section 6.2).
- **`make help`** lists the targets for the terminal it runs in (Mac or VM). A target typed in the other terminal says where it belongs and does nothing: its first prerequisite in the `Makefile` is the guard `vm-only` or `mac-only`.

`scripts/openlibrary_lookup.py` (ISBN lookup through Open Library, the first provider) has no make target.

### 6.4 Known limitation

Title and author search fold case with SQLite's built-in `lower()`, which handles ASCII only: a search for `müller` does not find `Müller`.
