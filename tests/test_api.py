HUNGER_GAMES = {
    "title": "The Hunger Games (The Hunger Games, #1)",
    "original_title": "The Hunger Games",
    "authors": "Suzanne Collins",
    "original_publication_year": 2008,
    "isbn": "0439023483",
    "isbn13": "9780439023481",
    "language_code": "eng",
    "average_rating": 4.34,
    "ratings_count": 4780653,
}

MOCKINGBIRD = {
    "title": "To Kill a Mockingbird",
    "authors": "Harper Lee",
    "original_publication_year": 1960,
    "isbn": "0061120081",
    "language_code": "eng",
    "average_rating": 4.25,
    "ratings_count": 3198671,
}


def create(client, body):
    r = client.post("/books", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_health(client):
    assert client.get("/health").json() == {"status": "ok", "database": "ok"}


def test_cors_allows_local_frontend(client):
    for origin in ("http://localhost:5173", "http://127.0.0.1:3000", "http://localhost"):
        r = client.options(
            "/books",
            headers={"Origin": origin, "Access-Control-Request-Method": "POST"},
        )
        assert r.status_code == 200
        assert r.headers["access-control-allow-origin"] == origin


def test_cors_blocks_other_sites(client):
    r = client.get("/books", headers={"Origin": "https://example.com"})
    assert "access-control-allow-origin" not in r.headers


def test_create_and_get(client):
    book = create(client, HUNGER_GAMES)
    assert book["id"] > 0
    assert book["isbn13"] == "9780439023481"
    r = client.get(f"/books/{book['id']}")
    assert r.status_code == 200
    assert r.json()["title"] == HUNGER_GAMES["title"]


def test_get_missing_book(client):
    assert client.get("/books/999").status_code == 404


def test_create_cleans_hyphens_and_lowercase_x(client):
    book = create(client, {"title": "T", "authors": "A", "isbn": "0-8044-2957-x"})
    assert book["isbn"] == "080442957X"


def test_create_rejects_bad_check_digit(client):
    r = client.post("/books", json={"title": "T", "authors": "A", "isbn": "0439023484"})
    assert r.status_code == 422


def test_create_rejects_ismn(client):
    # 9790 numbers are ISMNs for printed music, not ISBNs (Rule 3).
    r = client.post("/books", json={"title": "T", "authors": "A", "isbn13": "9790260000438"})
    assert r.status_code == 422


def test_create_rejects_isbns_that_disagree(client):
    body = {**HUNGER_GAMES, "isbn13": "9780061120084"}
    r = client.post("/books", json=body)
    assert r.status_code == 422
    assert "not the same book" in r.text


def test_create_requires_title_and_authors(client):
    assert client.post("/books", json={"authors": "A"}).status_code == 422
    assert client.post("/books", json={"title": "T"}).status_code == 422


def test_create_rejects_rating_over_5(client):
    r = client.post("/books", json={"title": "T", "authors": "A", "average_rating": 5.5})
    assert r.status_code == 422


def test_list_search_filter_sort(client):
    create(client, HUNGER_GAMES)
    create(client, MOCKINGBIRD)

    page = client.get("/books").json()
    assert page["total"] == 2
    assert [b["authors"] for b in page["items"]] == ["Suzanne Collins", "Harper Lee"]

    assert client.get("/books", params={"q": "hunger"}).json()["total"] == 1
    assert client.get("/books", params={"author": "LEE"}).json()["items"][0]["title"] == "To Kill a Mockingbird"
    assert client.get("/books", params={"min_rating": 4.3}).json()["total"] == 1
    assert client.get("/books", params={"year_to": 1999}).json()["total"] == 1

    by_year = client.get("/books", params={"sort": "year"}).json()["items"]
    assert [b["original_publication_year"] for b in by_year] == [1960, 2008]
    by_rating = client.get("/books", params={"sort": "rating", "descending": True}).json()["items"]
    assert by_rating[0]["average_rating"] == 4.34


def test_list_paging(client):
    for i in range(5):
        create(client, {"title": f"Book {i}", "authors": "A"})
    page = client.get("/books", params={"limit": 2, "offset": 2}).json()
    assert page["total"] == 5
    assert [b["title"] for b in page["items"]] == ["Book 2", "Book 3"]
    assert client.get("/books", params={"limit": 101}).status_code == 422


def test_find_by_isbn(client):
    book = create(client, HUNGER_GAMES)
    assert client.get("/books/isbn/9780439023481").json()[0]["id"] == book["id"]
    assert client.get("/books/isbn/0-439-02348-3").json()[0]["id"] == book["id"]


def test_find_by_isbn10_matches_isbn13_only_book(client):
    book = create(client, {"title": "T", "authors": "A", "isbn13": "9780439023481"})
    assert client.get("/books/isbn/0439023483").json()[0]["id"] == book["id"]


def test_find_by_isbn_errors(client):
    assert client.get("/books/isbn/12345").status_code == 422
    assert client.get("/books/isbn/0061120081").status_code == 404


def test_patch_changes_only_sent_fields(client):
    book = create(client, HUNGER_GAMES)
    r = client.patch(f"/books/{book['id']}", json={"average_rating": 4.5})
    assert r.status_code == 200
    assert r.json()["average_rating"] == 4.5
    assert r.json()["title"] == HUNGER_GAMES["title"]


def test_patch_checks_isbns_against_stored_values(client):
    book = create(client, HUNGER_GAMES)
    r = client.patch(f"/books/{book['id']}", json={"isbn": "0061120081"})
    assert r.status_code == 422
    r = client.patch(f"/books/{book['id']}", json={"isbn": "0061120081", "isbn13": None})
    assert r.status_code == 200
    assert r.json()["isbn13"] is None


def test_patch_rejects_null_title(client):
    book = create(client, HUNGER_GAMES)
    assert client.patch(f"/books/{book['id']}", json={"title": None}).status_code == 422


def test_patch_missing_book(client):
    assert client.patch("/books/999", json={"title": "X"}).status_code == 404


def test_delete(client):
    book = create(client, HUNGER_GAMES)
    assert client.delete(f"/books/{book['id']}").status_code == 204
    assert client.get(f"/books/{book['id']}").status_code == 404
    assert client.delete(f"/books/{book['id']}").status_code == 404
