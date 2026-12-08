# haddolib -- TODO

(Note: "I" in the following paragraphs refer to the user, "you" to you as the AI model.)

## Charter

- Forward-looking only -- concrete, startable work: tasks specified well enough that next-session-me can begin within ten minutes, plus investigation items, test specs, and scratchpad ideas awaiting promotion or deletion.
- Items are unordered within their theme sections; open questions are marked _Needs investigation_ in the bullet.
- When an item is completed, record its durable outcome in `HISTORY.md` during the same session while the evidence and rationale are fresh, then strike it through in `TODO.md` with a concise handover note.
- Retain struck-through items through the next session because `TODO.md` is included in the standard filesdump while `HISTORY.md` normally is not; at the end of that next session, remove the already-archived items from `TODO.md`. Strategic direction, ordering, and milestones live in `GOALS.md` -- anything that needs a strategy discussion before it is actionable goes there.
- Architecture and contracts live in `README.md`.

---

## Streamlining -- what is left

- **Comments that point at missing docs.** `bridge_core.py` and `pyxll_bridge.py` refer to sections of `BRIDGE_CONTRACT.md`, which is not in the repo. Point them at `README.md` section 5 instead, or drop the reference.
- **`binl` in the test helpers.** `tests/test_bridge_core.py` and `tests/test_roster_import.py` call the bin label `binl` in their row helpers; rename it to `bin_label`.
- **Pyflakes warnings.** f-strings without placeholders in `scripts/isbndb_lookup.py` (line 181), `scripts/isbndb_query.py` (line 138) and `tools/bootstrap_db.py` (lines 106 and 115); an unused variable `b2` in `tests/test_roster_import.py` (line 108).
- **Extract `_SHELF_ORDER`.** The five list queries in `query_core.py` each end with `ORDER BY b.room, b.space_label, b.bin_label, b.position`. Write it once as a module-level constant, like `_TAGS_SUBQUERY`. Related: `app_books.py` (the books for haddoapp) is a second place with a shelf order; it sorts with `book_id` as a last tiebreaker and `query_core.py` does not, so two books with the same (or no) `position` in one box can come out in a different order in Excel and in the app.

---

## Database on the NAS -- tags from the iPhones (before Christmas)

- ~~**Step 4: pull and sync, into the live database.**~~ -- done 2026-12-05: `tag_log_core.apply_entries` applies the entries by natural key, all or nothing; `make pull` lists the applied entries, and if the server cannot be told afterwards, it says how to mark them on `/docs`; `make sync` is backup, pull, push. Guards: the server refuses a push with 409 while entries are unpulled (checked under the write lock); `make bootstrap` refuses before its question, with the way on in its message (README section 4); `haddo_set_tags` answers "Tags NOT saved: ..." when entries are unpulled or the NAS is not reachable, and the bookshelf refreshes its handle before the tag dialog (VBA in `racks.xlsm`). `NAS_URL` is now in `database.py` too (see below). All tried for real on the NAS.
- **Step 5: tag editing on haddoapp's book page.** In haddoapp. Milestone: my wife tags on her iPhone.
- **Rebuild in one step.** Today a code change needs four clicks in Container Manager (README section 6.2). Options: `pull_policy: build` in `compose.yaml`, or SSH on the NAS (off today) for a `make` target. _Needs investigation_
- **Changing `isbn13` or `cover_ref` in Excel.** Both are the natural key: the import finds duplicates by them, and the tag log finds books by them. If a key is changed in Excel while the tag log still holds an entry under the old key, the next pull stops with "0 books with ...". The synopsis files (named by `isbn13`) and the photos (`cover_ref` is the file name) hang on the same keys. Work out the safe order of steps. _Needs investigation_
- ~~**The tag log across a bootstrap.**~~ -- done 2026-12-05: the way on when `make bootstrap` refuses (pull, a new snapshot, carry the tags over, bootstrap, import, push) is in README section 4 and in the refusal message. Trimming the log is its own item below.
- **Names for the databases.** "Live" says nothing about where it is: the live database is in the VM (`C:\SQLite\haddolib\haddolib.db`), while the NAS database is live too, in a way, and haddoapp has a copy on the Mac. Find names that carry the place, then rename in one step; the word "live" appears about 70 times in the README, the `Makefile`, `src/` and `tools/`. Also: is haddoapp's copy (`make export-books`, `make serve`) still needed? _Needs investigation_
- **`NAS_URL` in two places.** The `Makefile` has it for push, pull, sync and bootstrap; `database.py` has it for Excel's tag dialog. Let the tools use `database.NAS_URL` by default and drop it from the `Makefile`.
- **`make dev` / `make server` across the repos.** Each repo's `Makefile` gets the other repo's main target, which only says where it runs: `make dev` in haddolib points to haddoapp, `make serve` in haddoapp points to haddolib.
- **Trim `tag_log.db`?** Pulled entries stay there for good. Harmless so far; decide whether old entries should go one day.

---

## Scanning -- scan sheet -> lookup sheet

- **Covers through `make scan-lookup`.** Let the target also run `cover_download.py` on the cover URL list; a URL downloaded before is skipped, so the two can simply run one after the other. And let the target pick the newest scan sheet in `data/input/` by the timestamp in its name (not the file date), so `ARGS` is not needed. Until then by hand: `python scripts/cover_download.py -i data/output/<name>_cover_urls.txt -o data/covers/`.
- **Retire `isbndb_lookup.py`.** `make scan-lookup` replaces it for scanning. Check what else still uses it (`make isbndb-lookup`, README section 6.3), then remove script and target.
- **Rename "lookup".** The word does not sit well: the lookup sheet, `scan_lookup.py`, `make scan-lookup`, and the older `isbndb_lookup.py`. Find a better name, then rename everywhere in one step.
- **Synopsis scripts: names and input.** `isbndb_synopsis.py` does not say that it is for `pdf-annotations`; `isbndb_synopsis_isbn13.py` silently picks the newest snapshot. `scan_lookup.py` writes synopses with its own small copy of the file rule (`write_synopses`).
- **Spine width from `pages`.** For many new books ISBNdb no longer sends width, length or weight, often only the height. Spine width decides what fits in a box when the Magazin is reorganised. Idea: estimate it from `pages` and `binding` (paper thickness times pages, plus the cover). The books already in the database keep their widths: do not reload them from ISBNdb, that would overwrite the widths with empty values.

---

## Covers

- ISBNdb covers are often missing or wrong. Own photos stand in for some of them, but their quality is poor; better covers from other sources should replace them one by one. The file names of own photos contain the rack number, which can change. Where do sourcing and naming of covers belong, in `haddolib` or in haddoapp? _Needs investigation_
- Naming of covers: "covers" come from ISBNdb, "photos" are mostly own photos of the cover, but more and more images from other providers. Both end up in `cover_file`, "cover" names two things, and "photo" no longer means what it says. Needs a refactoring; no solution yet. _Needs investigation_
- In the Excel sheet, a book whose cover is not a URL shows its photo name instead of the ISBN. That rule breaks once ISBNs come from sources other than ISBNdb (a `haddolib` matter).

---

## Synopses

- **Fill the gaps from other catalogues** (later; the 52% will do for Christmas). The German National Library is a candidate: one synopsis already seen has a `(via https://deposit.dnb.de/...)` source note, which is plain text in the file. Same file contract, so the app does not change.
- **Synopses in the app (haddoapp) -- waits for the book-page fields.** haddoapp first needs its other fields on the book page; that decides where the synopsis goes (a row of the description list, as ISBNdb's own page lays it out, or a block of its own below the cover). The implementation, once that is settled:
  - `src/synopsis.js`: a pure `parseSynopsis(text) -> blocks` (paragraph with plain/bold/italic runs, or bullet list), tested with vitest.
  - What the files contain (tag survey 2026-11-26): `<br>` (994), `<p>`, `<i>`, `<b>`, `<br/>`, `<li>`, `<ul>`, a few `<em>`. Entities: `&quot;`, `&hyphen;`, `&amp;`, `&#160;`, `&#8212;`. Decode numeric entities and a small map of named ones; leave unknown ones as they are.
  - Do not use `innerHTML`. Recognise only the known tags and show everything else as literal text: a few German synopses contain literal angle brackets (`<Augusta Victoria>`, `<<, sagt Lazy. >`, apparently guillemets that were converted), which an HTML parser would swallow as unknown tags. Rendering React elements needs no sanitiser.
  - Loading: `fetch('synopses/' + isbn13 + '.txt', { cache: 'no-cache' })` when the book page opens. Show the text only if the response is OK, has content type `text/plain`, and the text is not empty after `trim()` (nginx answers 404 for a missing file, but the Vite dev server answers 200 with `index.html`). `fetch().text()` should strip the BOM; untested, `trim()` covers it.
  - Dev: symlink `public/synopses` -> `~/Projects/haddolib/data/synopses` (like covers and photos; `make deploy` leaves `public/` out of `dist/`).
  - NAS, as for covers and photos: copy `data/synopses/` to `docker/haddolib/synopses/`, create the empty mount point `docker/haddoapp/synopses/` first (the app folder is mounted read-only), add the third read-only mount `/volume1/docker/haddolib/synopses` -> `/usr/share/nginx/html/synopses`, recreate the container (about 2 minutes).
  - `data/synopses/` goes into `.gitignore`.
- **Synopses through an nginx proxy instead of files** (a fork to revisit, not planned). The app only ever shows one synopsis at a time, so nginx could proxy `/synopsis/<isbn13>` to ISBNdb and add the `Authorization` header: no files, no copying, no mount. Costs: a config file mounted into the container, the app depends on ISBNdb being reachable and on the daily quota, no offline copy, and the German gap stays.
- **`isbndb_synopsis.py` records failures as "nothing found".** It uses `fetch_editions()`, which returns `[]` when a request fails, so a VPN or quota failure becomes a zero-length file that later runs skip. `fetch_by_isbn13()` raises instead. Give `fetch_editions()` the same behaviour and let the script stop, like `isbndb_synopsis_isbn13.py`.
- **`--force` run to count the cases** (optional). The script now counts "returned without a synopsis" and "not returned by ISBNdb" separately, but the first run predates that. A `--force` run is 28 of 5,000 daily calls.

---

## Pending -- import checks

- **Test import.** A second button next to `Import.RunImport`: runs `haddo_import`'s checks on the sheet and writes the `rejected` file to `data/output/`, without changing the database. So the next batch of scanned books (about 500 by mid-December) can be tested while the server and the apps keep working with the current database, and then imported in one go.
- **Duplicate location -- high priority.** Reject a row whose `room` / `space_label` / `bin_label` / `position` is already taken, by a book in the database or by an earlier row of the same import block. Nothing checks this today, and the schema has no unique constraint on the location. The current data has many doubtful `position` values, so first count the duplicates in the database.
- **Remaining validators** (low priority): `invalid_isbn10`, and `isbn_pair_mismatch` (`isbn10_to_isbn13(isbn10) != isbn13`).
- **Import block counted by column B.** The defined name of each import sheet counts its rows in column B (`room`). A row with an empty `room` shortens the block, and the last rows are silently left out. _Needs investigation_ (Excel side): count by a column that is never empty, or check the count against the sheet.
- **Clicking "import" refreshes all bookshelves.** After an import, the bookshelf sheets still show the books from before until "display books" is pressed on each. Let the "import" button go through all bookshelf sheets and press "display books" on each (Excel side).

---

## Pending -- quality / cleanup

- **Two leftovers from the move of `app_books.py`.** Its comment on the folder constants still says the folders "will be" on the NAS (they are mounts there now); the invented example in README section 5.5 has no `synopsis_file` and no `cover_ref`, although the table lists them.
- **Error answers in `/docs`, and their charset.** `/docs` marks the server's 404, 409 and 400 as "Undocumented": the endpoints do not declare them (FastAPI's `responses=`). Declare them, so the page shows every answer an endpoint can give. Error answers also go out as `application/json` without `charset=utf-8` (they bypass `Utf8JSONResponse`), so Safari's raw view would garble an umlaut in a message, e.g. a tag name in a 409.
- **Cut back complexity, especially in the tests.** Many tests check small details, several the same thing twice. Make a plan first, in its own conversation, then trim step by step. The dispatcher echo tests below are one part of it.
- **Canonicalize authors (bulk).** ISBNdb now gives some authors as "Last, First" and others (most English books, some German ones) as "First Last". `scan_lookup.py` joins them with ` / `; older rows use `,` without a space. All books need one name format and one separator, by formula in Excel or by script. Other format changes seen in November 2026: `language` as `deu` instead of `de`, `date_published` as `1990-01-01` instead of `1990`.
- **Trim dispatcher echo tests.** Some tests in `test_query_core.py` re-check, via `query(seeded_db, name, ...)`, values the direct-function tests already check. The dispatcher's own job is routing, the number of parameters, the optional room filter and the unknown-name error; keep one test per kind of call and drop the repeats. Do it as its own step.
- **Umlaut-aware title/author search.** `lower()` and `NOCASE` handle ASCII only, so `müller` does not find `Müller`. Options: load the ICU extension, or keep a folded copy of the column. Visible for a German collection; not urgent.
- **`as_int` truncates floats** (low priority). `as_int` turns `3.9` into `3` instead of rejecting it, and `_check_numeric_types` only catches text cells in numeric columns. Only `pages` uses `as_int`.
- **`isbn10` text prefix.** Apply `ISBN_TEXT_PREFIX` in `extract_record` in `isbndb_utils.py`, so Excel treats ISBN-10 values as text, like `isbn13`. Affects all three ISBNdb lookup scripts.
- **`pyxll.cfg`:** committed or machine-local? It is machine-specific.
- **`lookup_one()` duplication.** `isbndb_search.py`, `isbndb_query.py` and `isbndb_lookup.py` each carry their own POST-with-429-retry copy of the request. `fetch_by_isbn13()` in `isbndb_utils.py` (2026-11-26) is the shared version for a bulk POST; `lookup_batch()` could use it (it would have to handle the exception, where it returns "not found" rows today) and drop its own `BATCH_SIZE`.
- **Status vocabulary.** Write down what the `revision_source` and status values mean and which scripts set them (`isbndb`, `not_in_isbndb`, `needs_manual_edit`, `needs_further_search`, `search_done`, `missing_fixed`, ...). Explained so far by how the counts arise (2,723 ISBNdb books, 67 ISBN not found, 5 with ISBN and own cover but manual bibliographic data, 133 without ISBN or title); 43 `missing_fixed` rows are still unexplained. The values `scan_lookup.py` sets (`no_isbn`, `check_isbn`, `needs_cover`, `unreviewed`, and `manual` for typed-in details) are in README section 5.8.
- **`COVER_PLACEHOLDER` heuristic.** `select_best()` and `is_placeholder()` in `isbndb_utils.py` assume ISBNdb marks a missing cover with one specific placeholder image. It does not: the "missing cover" images look the same but have different names and sizes. `scan_lookup.py` does not use the check; the review of each `unreviewed` cover catches placeholders. Drop the heuristic in the other scripts, or let a year match always win.

---

## Pending -- schema and ids

- **Remove `edition` and `subjects`.** No longer wanted, in the database or in the snapshot sheets of `racks.xlsm`. Touches the schema, `FIELD_MAP`, `SNAPSHOT_FIELDS`, their tests and haddoapp's copy of the schema. The +/- cycle carries the data over: after `make bootstrap`, sheets that still have these columns import, the columns are reported as unknown and ignored. `scan_lookup.py` already leaves both empty.
- **`stable_book_id`.** `book_id` changes with every bootstrap and re-import, so nothing outside the database can refer to a book by it. A second id in the style of `pdf_id` -- author(s) + year + a letter if needed, e.g. `(Haas 2006a)` -- minted once, stored in `book`, carried in the snapshot and the import vocabulary. It can change in rare cases; then a file named after it (e.g. a synopsis) is renamed by hand. Not needed for synopses after all: they are keyed by `isbn13`. Still the way to refer to a book from outside the database, e.g. for books without an ISBN. _Needs investigation:_ books without author or year.
- **`book_revision.source` vs `revision_source`.** The column is called `source` in the table and `revision_source` in the view and the import vocabulary. Renaming the column changes the schema; do it together with `stable_book_id`, if at all.

---

## Pending -- later crossings (dialog-driven; their own sessions)

- **Crossing 3 -- cover management:** dialog *and* batch; the cover workflow. The part my wife enjoys most.
- **Crossing 4 -- bib editing:** a dialog that writes second and later `book_revision` rows. The only path that versions bibliographic data.

---

## Open questions

- **`book_status` vocabulary:** open `TEXT` (e.g. `needs_data / needs_cover / ready`); a `CHECK` could follow once it settles through use.
- **`cover_status` vocabulary:** open `TEXT` (`beautiful / from_thalia / wrong / missing / missing_fixed / ...`); `'unreviewed'` when nothing is supplied.
- **`cover_ref` paths:** relative or absolute file paths, and how a URL maps to a downloaded file -- today the rule lives in `cover_download.py` and in `app_books.py` (README section 5.5).
- **Deleting a cover:** `ON DELETE SET NULL` clears `preferred_cover_id`; should the next cover become preferred automatically? (crossing 3)
- **`book_current` columns:** the view does not show `created_at`, `preferred_cover_id` or `cover_id`. Cover management (crossing 3) will probably need some of them.
- **Whole-block import checks:** a missing required column, a duplicate header, a block with headers but no rows -- none of these is checked as such today.
- **PyXLL integration tests:** the pure-Python suite runs in the VM via `make test`; whether and how to test the PyXLL layer itself is open.
- **Photo file names as keys:** `rack_01 2026-02-16 21.29.43.jpg` is how a photo book is found again on import; is that name stable and unique enough?

---

## Parked / Later

- **The architecture, explained with a network diagram.** What runs where (Mac, VM, NAS, iPhone; Vite, nginx, FastAPI; the database copies) and how requests travel. In a conversation of its own, on the basis of the finished setup.
- **Tag pruning** -- `haddo_prune_tags()` removes tags no book uses, called from VBA with a confirm dialog. Low urgency: unused tags show up in `haddo_tag_stats()` with count 0.
- **Named handles** -- handles are random tokens today, which suits VBA subs. Readable names (`SHELF-01`, ...) only if handles are ever reused from sheet formulas.
- **`.pre-commit-config.yaml`** -- Black and basic linting hooks, at a natural pause.
- **Tests for `extract_dimensions` / `extract_record`.** `select_best`, `extract_year`, `select_best_matching_year` and `dimension_values` are covered in `test_isbndb_utils.py`; `extract_dimensions` (which only formats the numbers of `dimension_values`) and `extract_record` are not.
- **Anthropic SDK** -- add to `requirements.txt` if a Claude API fallback for photo analysis comes.
