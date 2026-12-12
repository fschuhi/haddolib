# Common tasks

The two drawings `common-tasks-places.svg` and `common-tasks-dev.svg` sit next to this file.

Each step says where you type it:

- **[Mac, haddolib]** -- the Mac terminal, in `~/Projects/haddolib`. **[Mac, haddoapp]** -- the same in `~/Projects/haddoapp`.
- **[VM, haddolib]** -- Git Bash in the VM, in the same `haddolib` folder (the VM sees it through the Parallels share).
- **[VM, Excel]** -- `racks.xlsm` in the VM.

Names as in `GLOSSARY.md`.

## The places

![Mac, VM, NAS and iPhones, with the commands between them](common-tasks-places.svg)

The numbered arrows:

1. `make scan-lookup` [Mac, haddolib]: asks ISBNdb and writes the lookup sheet.
2. `make scan-lookup` [Mac, haddolib] writes the synopses; `cover_download.py` [Mac, haddolib] downloads the covers.
3. By hand [VM, Excel]: the rows of the lookup sheet into an import sheet of `racks.xlsm`.
4. The "import" button [VM, Excel]; also the tag dialog. ("import dry run" writes nothing to `haddolib.db`, only two files to `data/import/`.)
5. `make snapshot` [VM, haddolib]; `make bootstrap` [VM, haddolib] also writes a snapshot, then empties the database.
6. By hand [VM, Excel]: a snapshot into a sheet of `racks.xlsm`.
7. `make sync` [VM, haddolib], its push part (`make push` does only this).
8. `make sync` [VM, haddolib], its pull part (`make pull` does only this).
9. `make copy-media` [Mac, haddolib].
10. `make deploy` [Mac, haddoapp]. Not drawn, to keep the lines apart: `make deploy-server` [Mac, haddolib] copies the files of `server.py` to the NAS (task 4).

The arrows without a number happen by themselves: the iPhones ask nginx, nginx passes `/api/` on to `server.py` on the NAS, and `server.py` on the NAS writes the tags set on the phones to `tag_log.db` on the NAS.

## 1 Add new books

New books on top of the books already in `haddolib.db` in the VM. No `make bootstrap`.

1. [Mac, haddolib] `make scan-lookup ARGS="-i data/input/<name>.xlsx"` -- writes `data/output/<name>_lookup.xlsx` and `data/output/<name>_cover_urls.txt`, and the synopses into `data/synopses/` (existing files are kept).
2. [Mac, haddolib] `.venv/bin/python scripts/cover_download.py -i data/output/<name>_cover_urls.txt -o data/covers/` -- downloads the covers; a cover downloaded before is skipped.
3. [VM, Excel] Copy an earlier import sheet (it brings its buttons and its defined name), and paste the rows of the lookup sheet into it. Every row needs a `room`: the import block is counted in column B, and a row without a `room` cuts the block short.
4. [VM, Excel] Press "import dry run". The message starts with "DRY RUN -- nothing was written:" and shows what the import would do. The rows it would decline are in `data/import/<time>_dry_run_rejected.xlsx`, the rows it would insert in `data/import/<time>_dry_run_inserted.xlsx`. Fix the sheet and press "import dry run" again, until the result is what you want.
5. [VM, Excel] Press "import". The message shows how many books were inserted and declined. If rows were declined, it names `data/import/<time>_rejected.xlsx`: fix the rows there, paste them into an import sheet and press "import" again. The two leading columns `rejected_reason` and `rejected_detail` may come along; the import drops them.
6. [VM, Excel] Press "display books" on each bookshelf sheet, so it shows the new books.
7. [Mac, haddolib] With `docker` open in the Finder: `make copy-media` -- for each folder a line `covers: 12 copied` etc. Comparing takes up to a minute per folder, even when nothing is copied.
8. [VM, haddolib] `make sync` -- ends with `[INFO] Pushed <n> book(s).`
9. On the iPhones: bring haddoapp to the front. It loads the books again by itself.

## 2 Rebuild the database in the VM

Whenever `haddolib.db` in the VM is rebuilt from sheets: a +/- split (two imports, "-" then "+"), or work on the whole snapshot (one import). While you work, the phones show 0 books and cannot set tags, so nothing set on a phone can get lost or clash with the sheets.

1. [VM, haddolib] `make sync` -- brings the last phone tags into `haddolib.db` in the VM.
2. [VM, haddolib] `make bootstrap`, answer `y` -- writes `data/import/<time>_snapshot.xlsx`, then empties `haddolib.db` in the VM. If it refuses because tag changes on the NAS are not yet pulled (a phone set a tag in the meantime), do steps 1 and 2 again: nothing is lost, you have not started on the sheets yet.
3. [VM, haddolib] `make push` -- ends with `[INFO] Pushed 0 book(s).` The phones now show 0 books. A phone that still shows the old list gets "Buch nicht (mehr?) gefunden (404)" when it tries to save tags; nothing is saved.
4. [VM, Excel] Work on the sheets, starting from the snapshot of step 2.
5. [VM, Excel] On each sheet, in order ("-" before "+"): press "import dry run", then "import", as in task 1, steps 4 and 5. One sheet after the other, because the dry run of a sheet compares with what the sheets before it imported.
6. [Mac, haddolib] If there are new covers, photos or synopses: `make copy-media`, as in task 1, step 7.
7. [VM, haddolib] `make sync` -- ends with `[INFO] Pushed <n> book(s).` The phones show the books again the next time haddoapp comes to the front.

## 3 Bring the phone tags to Excel

1. [VM, haddolib] `make sync` -- `[INFO] Nothing to pull.`, or `[INFO] Pulled <n> entries, listed in data/output/pull.log`; then the push.
2. [VM, Excel] Press "display books" on each bookshelf sheet.

If the pull stops with `[ERROR] ... Nothing applied.`, a tag change from a phone does not fit the tags of that book in the VM (the message names the book and the tags). Nothing has been changed, in the VM or on the NAS.

## 4 Deploy new code

**The app:**

1. [Mac, haddoapp] With `docker` open in the Finder: `make deploy` -- ends with `Deployed to /Volumes/docker/haddoapp`.
2. On each iPhone: swipe haddoapp away in the app switcher and open it again (in Safari: pull the page down). Without the swipe, iOS often brings back the old code.

**`server.py` on the NAS:**

1. [Mac, haddolib] With `docker` open in the Finder: `make deploy-server` -- ends with `Copied to ... Rebuild the project in Container Manager.`
2. Container Manager: Projekt -> `haddolib` -> Aktion -> **Bereinigen**.
3. Image -> delete **`haddolib-haddolib-server`** (leave `python` and `nginx` alone).
4. Projekt -> `haddolib` -> Aktion -> **Erstellen**.
5. [Mac] `curl -sS -D - -o /dev/null http://192.168.178.137:8081/api/books` -- the first line is `HTTP/1.1 200 OK`.

## 5 Try the app on the iPhone from the Mac

![make dev and make serve on the Mac](common-tasks-dev.svg)

1. Only when you want the current books: with Excel closed, copy `C:\SQLite\haddolib\haddolib.db` to `haddoapp/data/haddolib-copy.db` (e.g. with Total Commander).
2. [Mac, haddolib] `make serve` -- keep it running.
3. [Mac, haddoapp] In a second terminal: `make dev` -- the browser opens `http://localhost:3000`.
4. On the iPhone, in the home Wi-Fi: open the `Network` address that `make dev` printed and that starts with `192.168.178.`.
5. When done: Ctrl+C in both terminals.

Tags set here go to `tag_log.db` on the Mac, never to the NAS.
