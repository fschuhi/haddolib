# Glossary

The same file is in `haddoapp` and in `haddolib`, with the same content. A change in one goes into the other.

In prose, a database or a server is named as in the column "In prose": the file or program, plus the place.

## Databases and files

| In prose                      | Full path                                                                      | What it is                                                     |
| ----------------------------- | ------------------------------------------------------------------------------ | -------------------------------------------------------------- |
| `haddolib.db` in the VM       | `C:\SQLite\haddolib\haddolib.db`                                               | Excel's database                                               |
| `haddolib.db` on the NAS      | `docker/haddolib/db/haddolib.db`                                               | the phones' database; replaced by each push                    |
| `haddolib.db.new` on the NAS  | same folder                                                                    | a push on its way, for a moment, then renamed to `haddolib.db` |
| `tag_log.db` on the NAS       | same folder                                                                    | the tag changes from the phones, until pulled                  |
| `haddolib-copy.db` on the Mac | `haddoapp/data/haddolib-copy.db`                                               | a hand copy of `haddolib.db` from the VM, for development      |
| `tag_log.db` on the Mac       | `haddoapp/data/tag_log.db`                                                     | tag changes during development                                 |
| backups                       | `Y:\Projects\haddolib\bak\<time>\`, `X:\SQLite-bak\haddolib\<time>\`           | copies of `haddolib.db` from the VM, from `make backup`        |
| database snapshots            | `data/import/YYYYMMDD_HHMMSS_snapshot.xlsx` in the VM                          | the whole catalogue as a sheet; start of the import cycle      |
| test databases                | in memory (`empty_db`), or `library.db` in a temporary folder (`library_path`) | invented books, only while a test runs                         |

A database snapshot is not a bibliographic snapshot: a bibliographic snapshot is one row of the table `book_revision`, the complete bibliographic data of one book at one moment.

## Media folders

| In prose                                     | Full path                      | What it is                                                                             |
| -------------------------------------------- | ------------------------------ | -------------------------------------------------------------------------------------- |
| media                                        | --                             | covers, photos and synopses together                                                   |
| `covers/` on the Mac                         | `haddolib/data/covers/`        | covers downloaded from ISBNdb; the VM sees the same folder through the Parallels share |
| `photos/` on the Mac                         | `haddolib/data/photos/`        | own photos of covers, and images from other providers                                  |
| `synopses/` on the Mac                       | `haddolib/data/synopses/`      | one `<isbn13>.txt` per book                                                            |
| `covers/`, `photos/`, `synopses/` on the NAS | `docker/haddolib/covers/` etc. | copies made by `make copy-media`; read-only in the containers                          |
| `public/covers/` etc. in haddoapp            | `haddoapp/public/covers/` etc. | links to the folders on the Mac, for `make dev`                                        |

## Servers

| In prose               | Where                         | Port | What it does                                                                     |
| ---------------------- | ----------------------------- | ---- | -------------------------------------------------------------------------------- |
| `server.py` on the NAS | container `haddolib-server`   | 8081 | delivers the books, takes tags and pushes; works on `haddolib.db`                |
| `server.py` on the Mac | `make serve` in `haddolib`    | 8000 | the same program, on `haddolib-copy.db`                                          |
| nginx                  | NAS, container `haddoapp`     | 8080 | delivers the app's files and passes `/api/` to `server.py` on the NAS            |
| Vite                   | Mac, `make dev` in `haddoapp` | 3000 | delivers the app during development and passes `/api/` to `server.py` on the Mac |

`server.py` is written with FastAPI, a library; uvicorn is the program that runs it and listens on the port.
