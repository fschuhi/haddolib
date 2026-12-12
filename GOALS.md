# haddolib -- Goals and Roadmap

(Note: "I" in the following paragraphs refer to the user, "you" to you as the AI model.)

**Charter:** This file answers: where is the project going, in what order, and what happens next. It holds the strategic vision, the phased roadmap, and goals that need a strategy discussion before they are actionable. The _Current Session Pointer_ below is the single canonical "where we are / what's next" -- keep it to a few lines, update it, don't grow it; `FIRST_PROMPT.md` sends the reader here first. Concrete, startable work lives in `TODO.md`; the resolved-work record lives in `HISTORY.md` (on the heap, out of the per-session dump); architecture and contracts live in `README.md`.

---

## 📍 Current Session Pointer


**Where we are:** Step 5 of `TODO.md`, _Database on the NAS_, is done (2026-12-08): tags set on the iPhone in haddoapp land in `haddolib.db` on the NAS and come home to Excel with `make sync`. Since 2026-12-12: the "import dry run" button shows what an import would do before it writes; `docs/COMMON_TASKS.md` says which command to run where, with two drawings; `make copy-media` copies the media to the NAS; and during a rebuild the empty database on the NAS closes the phones.

**What's next:**
- **Duplicate location** should be made impossible, because the app will need to conjure a sense of where the books reside, so they need to be unique.
- Before the pause after Christmas: "Survive the hibernation" (below). Then the plan to cut back complexity, in a conversation of its own, and the duplicate-location check. haddoapp has its own pointer and a Christmas deadline.

---

## 🎯 Strategic vision

*(Full version in `README.md` sections 1-2; the one-paragraph reminder here.)*

`haddolib` catalogues a shared library of ~3,200 books in the Magazin (plus ~400 elsewhere). It is **not** a generic library-management system -- a tool for two people (at most five with close friends and family), and within that scope likely *more* tailored than any off-the-shelf system. Two tracks run in parallel: a **physical track** (scanning and pre-curation in `racks.xlsm`) and a **foundation track** (the SQLite master record -- the focus of our working sessions). The longer-term goal is to use the catalogue to gradually reorganise the Magazin so books that belong together move towards each other, recreating the pleasure of browsing a well-organised bookshop.

Data reaches the database through four PyXLL crossings, only the first batch-driven: **import** (insert-only), **tag management**, **cover management** and **bib editing**; the last two are not built yet. haddoapp shows the library on the iPhone, read from `haddolib.db` on the NAS through `server.py` on the NAS. See `README.md` sections 3-5.

> ⚠️ **NO PORT FORWARDING -- DANGEROUS.** Neither nginx nor `server.py` on the NAS asks for a password: anyone who reaches port 8080 or 8081 can read the whole catalogue and replace the database (`PUT /api/database`). Never forward these ports in the router. From outside the home network, always connect through a VPN into the home network.

---

## Needs a strategy discussion

- **Survive the hibernation.** Today the right command depends on what I remember: which terminal (Mac or VM), which of about 25 targets, which database. On 2026-12-05 I ran `make deploy-server` instead of `make push`, and took "live" for the Mac. After weeks away this will not get better. The one page "what do I run when" exists since 2026-12-12: `docs/COMMON_TASKS.md`. Further ideas: fewer commands (`make sync` as the daily one), tools that say what comes next, names that carry the place. Before the pause after Christmas, in a conversation of its own.
- **Help with curation, without sharing the catalogue.** Which books we own says a lot about my wife and me, so the real data stays at home. Ways to still get help with the workbench, the data quality (wrong covers, author spellings, missing ISBNs) and some automation: a local model (Ollama already runs here), or a made-up look-alike workbook to show the workflow. An own conversation.
- **Who is the master: the sheets or the database?** Import is insert-only, so edits made only in the database (the tag dialog) are lost when it is wiped and re-imported. A forgotten `make snapshot` before `make bootstrap` lost six books' tags once; the bootstrap guard now takes the snapshot itself. The "checkpoint" idea: a snapshot sheet (`checkpoint 5`) with its own import range; rebuild from the newest checkpoint plus the +/- parts after it, the older parts are archive. Not settled: it replaces "the database can be rebuilt from the first import", and a snapshot sheet with an import button is a different thing from a +/- part. Related questions: an update-mode import (needs `stable_book_id`), and where the database lives (today: the VM disk, with copies to the Mac and the NAS). The back-channel for tags from the phones is under way (`TODO.md`, _Database on the NAS_). A Postgres on the NAS would not have prevented the tag loss and means rewriting the database layer. An own conversation, together with "Mac first".
- **Leaving ISBNdb.** ISBNdb changes its data without notice (API 2.9.0, November 2026): authors partly as "Last, First", other language codes, dimensions mostly gone, other editions for the same ISBN, subjects replaced by Thema codes. Its dimensions, the spine width above all, matter for deciding what fits in a box. Candidates: Open Library (`scripts/openlibrary_lookup.py` exists) and the German National Library (also for the synopsis gaps). An own conversation.
- **Mac first.** Move as much as possible from the Windows VM to the Mac (`README.md` section 6.1 lists what runs where). Today Excel, PyXLL and `haddolib.db` in the VM need the VM. Longer term: is Excel still the right workbench? An own conversation.

---

## Phase 1 -- Foundation + cataloguing (current)

**Foundation (working sessions):**

- **Streamlining leftovers** -- the small items in `TODO.md`.
- **Cover management (crossing 3)** -- dialog *and* batch; the cover workflow.

**Physical track (Frank, ongoing):**

- **Scan the remainder** -- rack 15 (cookbooks); then ~400 books elsewhere in the house; with a scan sheet and `make scan-lookup` (`README.md` section 5.8).
- **Excel workbench** -- the catalogue curated in `racks.xlsm`, in +/- cycles (`README.md` section 4).

*Books without an ISBN barcode are no special case: a `book` row with `isbn13 = NULL`, the location on the row, the photo as an `own_photo` cover, and a revision when there is bibliographic data. They show in `book_current` like any other book.*

---

## Phase 2 -- Curation (future)

- **Synopses in the app** -- one text file per book, keyed by `isbn13`, shown on haddoapp's book page (data side done, see the pointer; app side planned in `TODO.md`). Books without an ISBN get none until another source or `stable_book_id` helps.
- **Bib editing (crossing 4)** -- the dialog that writes second and later `book_revision` rows.
- **Movement history** -- once books start moving between boxes, record each move (a book taken to another room for reading is not a move). The location columns on `book` would become the first entry.
- **A second copy of a book** -- the schema has one row per physical book and `isbn13` is unique; a second physical copy with the same ISBN needs a change there.
- **LibraryThing export** (optional) -- CSV with rack/box as tags.
