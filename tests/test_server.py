"""Tests for src/haddolib/server.py, with the invented library from conftest.py.

One test per real trap: the server adds nothing to read_books and loses
nothing on the way to JSON, and says the JSON is UTF-8 (without the charset,
Safari garbles umlauts in the raw view); a pushed database is what the books
are read from next, something that is not a database is refused, and so is
a push while a tag change is not yet pulled; a tag
change is what the books show next, and each kind of refusal has its own
status code; the tag log lists a change until a pull says it has applied it;
and it refuses to start without its database.
"""

import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from haddolib.app_books import open_read_only, read_books
from haddolib.server import create_app


def test_api_books_returns_exactly_what_read_books_returns(library_path, synopses_path) -> None:
    client = TestClient(create_app(library_path, synopses_path))

    response = client.get("/api/books")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json; charset=utf-8"
    with closing(open_read_only(library_path)) as connection:
        assert response.json() == read_books(connection, synopses_path)


def test_put_database_replaces_what_api_books_returns(library_path, synopses_path, tmp_path) -> None:
    # A pushed database with one more book than the invented library's three.
    pushed = tmp_path / "pushed.db"
    pushed.write_bytes(library_path.read_bytes())
    with closing(sqlite3.connect(pushed)) as connection:
        connection.execute("INSERT INTO book (book_id, room, created_at) VALUES (4, 'Magazin', '2026-01-01')")
        connection.commit()
    client = TestClient(create_app(library_path, synopses_path))

    response = client.put(
        "/api/database", content=pushed.read_bytes(), headers={"Content-Type": "application/octet-stream"}
    )

    assert response.status_code == 200
    assert response.json() == {"books": 4}
    assert len(client.get("/api/books").json()) == 4


def test_put_database_refuses_what_is_not_a_database(library_path, synopses_path) -> None:
    client = TestClient(create_app(library_path, synopses_path))

    response = client.put(
        "/api/database", content=b"not a database", headers={"Content-Type": "application/octet-stream"}
    )

    assert response.status_code == 400
    assert len(client.get("/api/books").json()) == 3


def test_put_database_refuses_while_a_tag_change_is_not_yet_pulled(library_path, synopses_path, tmp_path) -> None:
    # A pushed database with one more book, as above; the server's own database
    # gets a tag change first, which a push would wipe out.
    pushed = tmp_path / "pushed.db"
    pushed.write_bytes(library_path.read_bytes())
    with closing(sqlite3.connect(pushed)) as connection:
        connection.execute("INSERT INTO book (book_id, room, created_at) VALUES (4, 'Magazin', '2026-01-01')")
        connection.commit()
    client = TestClient(create_app(library_path, synopses_path))
    client.put("/api/book-tags", json={"isbn13": "9780000000002", "tags_before": ["Mathematik", "Physik"], "tags": []})

    def push() -> object:
        return client.put(
            "/api/database", content=pushed.read_bytes(), headers={"Content-Type": "application/octet-stream"}
        )

    refused = push()
    assert refused.status_code == 409
    assert refused.json() == {"detail": "1 tag change(s) not yet pulled: run make sync in the VM terminal."}
    assert len(client.get("/api/books").json()) == 3

    client.post("/api/tag-log/pulled", json={"up_to": 1})
    assert push().json() == {"books": 4}


def test_put_book_tags_changes_what_api_books_returns(library_path, synopses_path) -> None:
    client = TestClient(create_app(library_path, synopses_path))
    change = {"isbn13": "9780000000002", "tags_before": ["Mathematik", "Physik"], "tags": ["physik", "Weihnachten"]}

    response = client.put("/api/book-tags", json=change)

    assert response.status_code == 200
    assert response.json() == {"tags": ["Physik", "Weihnachten"]}
    book = next(book for book in client.get("/api/books").json() if book["book_id"] == 1)
    assert book["tags"] == ["Physik", "Weihnachten"]
    assert library_path.with_name("tag_log.db").exists()


@pytest.mark.parametrize(
    ("change", "status_code"),
    [
        pytest.param({"isbn13": "9789999999999", "tags_before": [], "tags": ["Neu"]}, 404, id="unknown_book"),
        pytest.param({"isbn13": "9780000000002", "tags_before": ["Physik"], "tags": ["Neu"]}, 409, id="tags_changed"),
        pytest.param(
            {"cover_ref": "rack_01 2026-02-16 21.29.43.jpg", "tags_before": [], "tags": ["Krimi, Klassiker"]},
            400,
            id="comma_in_tag",
        ),
    ],
)
def test_put_book_tags_refuses_with_its_status_code(library_path, synopses_path, change, status_code) -> None:
    client = TestClient(create_app(library_path, synopses_path))

    response = client.put("/api/book-tags", json=change)

    assert response.status_code == status_code
    book = next(book for book in client.get("/api/books").json() if book["book_id"] == 1)
    assert book["tags"] == ["Mathematik", "Physik"]


def test_tag_log_lists_a_change_until_it_is_marked_as_pulled(library_path, synopses_path) -> None:
    client = TestClient(create_app(library_path, synopses_path))
    client.put("/api/book-tags", json={"isbn13": "9780000000002", "tags_before": ["Mathematik", "Physik"], "tags": []})

    entries = client.get("/api/tag-log").json()
    assert [(entry["entry_id"], entry["isbn13"], entry["tags_after"]) for entry in entries] == [
        (1, "9780000000002", "")
    ]

    assert client.post("/api/tag-log/pulled", json={"up_to": 1}).json() == {"marked": 1}
    assert client.get("/api/tag-log").json() == []
    assert client.post("/api/tag-log/pulled", json={"up_to": 2}).status_code == 400


def test_create_app_refuses_a_missing_database(tmp_path, synopses_path) -> None:
    with pytest.raises(FileNotFoundError):
        create_app(tmp_path / "missing.db", synopses_path)
