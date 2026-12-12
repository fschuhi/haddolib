# haddolib -- History

(Note: "I" in the following paragraphs refer to the user, "you" to you as the AI model.)

- The resolved-work record: what was built and when (note date, or have the points in roughly reverse-chronological order).
- This is the trophy case -- kept in the repo, **out of the per-session filesdump** (so it no longer rides along every session).
- For _forward_ work see `TODO.md`; for direction see `GOALS.md`; for the architecture as it stands see `README.md`.
- See "Workflow for the Whole Session (CRITICAL)" in `LLM_INSTRUCTIONS.md` for the interplay between `TODO.md` and this file.

---

- **2026-12-12:** "import dry run": the import runs on an in-memory copy of `haddolib.db` in the VM and shows what it would do before anything is written, with the rows it would decline and the rows it would insert in two files. On its first block it found an ISBN error and two books shelved twice.
- **2026-12-12:** A rebuild closes the phones: `make sync`, `make bootstrap`, then `make push` of the empty database. Until the rebuilt database goes out with `make sync`, the phones show 0 books and cannot set tags, and `make bootstrap` can only refuse in the seconds between the first two commands.
- **2026-12-12:** `docs/COMMON_TASKS.md`: what to run, on which machine, for five tasks, with two hand-placed drawings of the places and the commands between them.
- **2026-12-12:** `make copy-media` copies covers, photos and synopses from the Mac to the NAS, shows one count per folder and writes the file names to `data/output/copy-media.log`. The media folders have their names in `GLOSSARY.md`.
- **2026-12-12:** The review by GPT-6.2-Sol, checked against the code: the README's architecture diagram shows `make sync` both ways, section 3.1 says what the app really shows, the example in 5.5 is complete; the haddoapp README says which Vite address to open on the iPhone.
- **2026-12-09:** `make export-books` and `scripts/export_books.py` are gone: haddoapp gets its books only from `server.py`, and nginx no longer needs a rule for `.json`.
- **2026-12-09:** `make sync` says in one line how many tag changes came home. The changes themselves go to `data/output/pull.log`, one line each, and the first ones from the iPhone were there right away.
- **2026-12-09:** One name for each database and server, everywhere: the README, the `Makefile` and `make help`, comments, docstrings and messages follow `GLOSSARY.md`. Where the code still says "live", a comment says that it means `haddolib.db` in the VM.
- **2026-12-08:** Tags from the iPhone, for real: set in haddoapp, stored in `haddolib.db` on the NAS, home on the Excel shelf after one `make sync`, and a change made in Excel back on the phone the same way.
- **2026-12-08:** `GLOSSARY.md`, the same file in both projects: every database and every server, named by its file or program and its place.
- **2026-12-05:** "Bewerbung" comes home: `make pull` brings the tags set on the NAS into the live database, and `make sync` makes the round trip one command, pull then push. Tagged on the NAS, there on the Excel shelf, back on the iPhone.
- **2026-12-05:** Three guards, so that no tag set outside Excel gets lost without a word: the server refuses a push, `make bootstrap` refuses a rebuild, and Excel's tag dialog refuses a save while tag changes wait on the NAS. Each one says what to do. Tried for real: refused, `make sync`, and the tag was there.
- **2026-12-05:** The `Makefile` knows where it runs: `make help` lists only what belongs in this terminal, and a target typed in the wrong one says where it belongs.
- **2026-12-04:** The first tag from outside Excel: "Bewerbung", sent to the server on the NAS, checked against what the app showed, written and logged, and there on the iPhone a moment later. The server now writes tags, by ISBN or photo, never by a number a bootstrap could change.
- **2026-12-04:** One command from the VM to the iPhones: `make push` backs up the live database and sends it to the server on the NAS, which checks it before it takes the old one's place. The first push carried 2,928 books and a freshly changed tag to the phone. On the way, the VM learned to reach the NAS with WireGuard switched on.
- **2026-12-03:** haddoapp on the iPhone reads its books from the database on the NAS: nginx, now part of the `haddolib` project with its config in `nginx/default.conf`, passes `/api/` on to the server, and the containers' logs show every request on its way.
- **2026-11-30:** The first server on the NAS: `haddolib-server` (FastAPI, built and run by Container Manager) answers `/api/books` from its own read-only copy of the database, and the iPhone read the whole library from it, umlauts included once the server said `charset=utf-8`.
- **2026-11-30:** haddolib writes the app's books itself: `make export-books` puts `books.json` into haddoapp, and haddoapp becomes pure JavaScript. The first step towards a database on the NAS, where a small server will hand the same books to our iPhones.
- **2026-11-29:** Scanning resumes, the new way: scan, fill in the scan sheet, one command, and the books are ready for Excel.
- **2026-11-28:** One command from scan to sheet: `make scan-lookup` turns a scan sheet into a lookup sheet that imports as it is, with synopses on the way. Three sheets, three names: scan, lookup, import. The state of each book is in its status fields, nowhere else.
- **2026-11-26:** Synopses: 1,415 of the 2,723 books known to ISBNdb now have one, saved exactly as ISBNdb delivers them, one file per ISBN (`make isbndb-synopsis-isbn13`). The gaps are ISBNdb's, mostly the German books.
- **2026-11-26:** `make bootstrap` takes a snapshot of the old database before it deletes it, so a forgotten `make snapshot` can no longer cost tags.
- **2026-11-25:** One README tells the whole story: the +/- cycle in Excel, what haddoapp and `pdf-annotations` rely on, and what runs on the Mac and what in the VM. The design document has served its purpose.
- **2026-11-25:** haddolib and haddoapp, read together for the first time. haddolib moves into a fresh public repository, without the raw ISBN scans; the full history stays private in `haddolib-old`.
- **2026-11-25:** The dream retires, and the word "prototype" with it: the five tables and one view the library lives in are simply the schema now, `haddolib_default_schema.sql`.
- **2026-11-25:** "Dump" becomes "snapshot": `make snapshot` writes the whole library at one moment, the start of the next +/- cycle in `racks.xlsm`.
- **2026-11-22:** haddoapp begins: the library, read from a copy of this database, on its way to the iPhone. See haddoapp's `HISTORY.md`.
- **2026-11-21:** Coming back to haddolib. The next present is on its way: the app, for Christmas.
- **2026-07-28:** haddolib helps out a sibling: ISBNdb synopses for the PDF library of `pdf-annotations`, one text file per PDF, found by author and year.
- **2026-07-03:** My wife's birthday, and the present: the two of us in front of the big screen, our library in Excel, rack by rack, cover by cover.
- **2026-06-24:** Tags from Excel: add, change and count the tags of a book right on the shelf, written straight into the database.
- **2026-06-24:** The round trip: the whole library goes out to an xlsx that can be imported again (then called the dump, today the snapshot). Corrections are made in Excel, and the database is rebuilt from them. Every field name is unique, so both directions speak the same language.
- **2026-06-23:** All shelves up and running in Excel: the bookshelf shows a box with its covers, and one click moves to the next or previous box. And the database learns to find books by title, author and tags.
- **2026-06-21:** 2,933 books in the database. And the way back: Excel reads the books from the database, a box at a time.
- **2026-06-20:** The import learns to say no, kindly: every row that cannot go in lands in a rejected xlsx, with the reason and the cell that caused it, ready to fix and import again. ISBNs stay text all the way.
- **2026-06-17:** The bridge works: the first books travel from Excel through PyXLL into the real database.
- **2026-06-16:** Excel and Python shake hands: `hello_haddolib`, the first PyXLL function, answers from inside the workbook. The live database gets its bootstrap and its backup.
- **2026-06-15:** The pivot: instead of the dream, five tables and one view, small enough to be ready for the birthday. Not wrong, just too early, so the dream waited. (This small schema was called "the prototype" until 2026-11-25.)
- **2026-06-13:** One project, two worlds: the same repository works on the Mac and in the Windows VM, with one `Makefile` for both.
- **2026-06-10:** The first SQL schema, the "dream": a rich model with editions, copies, spaces and a movement history, designed over the spring. It never held a real book; its design is kept in `haddolib-old`.
- **2026-03-29:** Racks 01 to 14 scanned.
- **2026-02-23:** The covers come home: every cover URL from ISBNdb downloaded into one folder, ready for Excel.
- **2026-02-22:** ISBNdb joins: in spot checks it finds almost all the books Open Library missed, with dimensions and cover URLs. And the first fight with German Excel, which turns ISBNs into numbers and publication dates into calendar dates.
- **2026-02-21:** For the books without a barcode: a local vision model reads title and author from a photo of the cover.
- **2026-02-20:** haddolib begins. Racks 01 to 06 are scanned already; Open Library looks up their ISBNs and finds about two in three.
- **2026-02-16:** Scanning starts with rack 01, days before the first line of code.
