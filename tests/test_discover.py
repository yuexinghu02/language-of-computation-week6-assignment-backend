"""Tests for series, genres and themes, star counts and similar books."""

import sys

import pytest
from sqlalchemy import MetaData, Table, inspect, update

from app.database import Base, SessionLocal, engine
from app.models import Book, BookTag, Tag
from app.series import parse_series
from app.upgrade import upgrade


def add_book(client, title="Book", authors="Author", **extra):
    r = client.post("/books", json={"title": title, "authors": authors, **extra})
    assert r.status_code == 201, r.text
    return r.json()


def tag_books(links: dict[int, list[str]]):
    """links: book id -> tag slugs, strongest first. Slugs starting with t- are themes."""
    with SessionLocal() as db:
        tags = {}
        for slugs in links.values():
            for slug in slugs:
                if slug not in tags:
                    kind = "theme" if slug.startswith("t-") else "genre"
                    tags[slug] = Tag(slug=slug, name=slug.title(), kind=kind)
        db.add_all(tags.values())
        db.flush()
        for book_id, slugs in links.items():
            for weight, slug in enumerate(reversed(slugs), 1):
                db.add(BookTag(book_id=book_id, tag_id=tags[slug].id, weight=weight * 100))
        db.commit()


def set_stars(book_id: int, *stars: int):
    with SessionLocal() as db:
        db.execute(update(Book).where(Book.id == book_id).values(**{f"ratings_{n}": s for n, s in enumerate(stars, 1)}))
        db.commit()


# ---------- Reading the series from a title ----------


@pytest.mark.parametrize(
    "title, expected",
    [
        ("The Hunger Games (The Hunger Games, #1)", ("The Hunger Games", "1", 1.0)),
        ("Passion Unleashed (Demonica #3)", ("Demonica", "3", 3.0)),
        ("Midnight Sun (Twilight, #1.5)", ("Twilight", "1.5", 1.5)),
        ("Harry Potter Boxset (Harry Potter, #1-7)", ("Harry Potter", "1-7", 1.0)),
        ("Mort (Discworld, #4; Death, #1)", ("Discworld", "4", 4.0)),
        ("A Storm of Swords: Blood and Gold (A Song of Ice and Fire, #3: Part 2 of 2)", ("A Song of Ice and Fire", "3", 3.0)),
        ("Night Play (Dark-Hunter #5, Were-Hunter #1)", ("Dark-Hunter", "5", 5.0)),
    ],
)
def test_parse_series(title, expected):
    assert tuple(parse_series(title)) == expected


@pytest.mark.parametrize("title", ["The Great Gatsby", "#GIRLBOSS", "Saga #1", "Dune (Penguin Classics)", ""])
def test_parse_series_none(title):
    assert parse_series(title) is None


# ---------- Series ----------


def test_new_book_gets_its_series(client):
    one = add_book(client, "Mort (Discworld, #4)")
    assert one["series"]["name"] == "Discworld"
    assert one["series_position"] == "4"
    # Different capitals are the same series.
    two = add_book(client, "Reaper Man (discworld, #11)")
    assert two["series"]["id"] == one["series"]["id"]
    assert add_book(client, "The Great Gatsby")["series"] is None


def test_renaming_a_book_updates_its_series(client):
    book = add_book(client, "Mort (Discworld, #4)")
    r = client.patch(f"/books/{book['id']}", json={"title": "Mort"})
    assert r.json()["series"] is None and r.json()["series_position"] is None
    r = client.patch(f"/books/{book['id']}", json={"title": "Mort (Death, #1)"})
    assert r.json()["series"]["name"] == "Death"


def test_series_list_and_detail_in_order(client):
    box = add_book(client, "Box Set (Saga, #1-3)")
    b3 = add_book(client, "Three (Saga, #3)")
    b1 = add_book(client, "One (Saga, #1)")
    half = add_book(client, "Novella (Saga, #1.5)")
    add_book(client, "Solo (Other, #1)")
    sid = b1["series"]["id"]
    in_order = [b1["id"], half["id"], b3["id"], box["id"]]  # box sets last

    page = client.get("/series", params={"sort": "book_count", "descending": True}).json()
    assert page["total"] == 2
    assert page["items"][0] == {"id": sid, "name": "Saga", "book_count": 4}
    assert client.get("/series", params={"min_books": 2}).json()["total"] == 1
    assert client.get("/series", params={"q": "oth"}).json()["items"][0]["name"] == "Other"

    detail = client.get(f"/series/{sid}").json()
    assert [b["id"] for b in detail["books"]] == in_order
    assert detail["books"][0]["on_loan"] is False
    assert client.get("/series/999").status_code == 404

    ids = [b["id"] for b in client.get("/books", params={"series_id": sid, "sort": "series_order"}).json()["items"]]
    assert ids == in_order


def test_next_in_series(client):
    b1 = add_book(client, "One (Saga, #1)")
    add_book(client, "Box Set (Saga, #1-2)")
    b2 = add_book(client, "Two (Saga, #2)")
    solo = add_book(client, "Standalone")
    assert client.get(f"/books/{b1['id']}/next-in-series").json()["id"] == b2["id"]
    r = client.get(f"/books/{b2['id']}/next-in-series")
    assert r.status_code == 404 and "last book in Saga" in r.json()["detail"]
    r = client.get(f"/books/{solo['id']}/next-in-series")
    assert r.status_code == 404 and "not in a series" in r.json()["detail"]


# ---------- Genres and themes ----------


def test_tags_list_and_book_fields(client):
    a, b = add_book(client, "A"), add_book(client, "B")
    tag_books({a["id"]: ["fantasy", "romance", "t-magic"], b["id"]: ["fantasy"]})

    book = client.get(f"/books/{a['id']}").json()
    assert [g["slug"] for g in book["genres"]] == ["fantasy", "romance"]
    assert [t["slug"] for t in book["themes"]] == ["t-magic"]

    tags = client.get("/tags").json()
    assert tags[0] == {"slug": "fantasy", "name": "Fantasy", "kind": "genre", "book_count": 2}
    assert [t["slug"] for t in client.get("/tags", params={"kind": "theme"}).json()] == ["t-magic"]
    assert client.get("/tags/romance").json()["book_count"] == 1
    assert client.get("/tags/nope").status_code == 404


def test_filter_books_by_tags(client):
    a, b, c = add_book(client, "A"), add_book(client, "B"), add_book(client, "C")
    tag_books({a["id"]: ["fantasy", "t-dragons"], b["id"]: ["fantasy"], c["id"]: ["mystery"]})

    def ids(*slugs):
        return [x["id"] for x in client.get("/books", params={"tag": list(slugs)}).json()["items"]]

    assert ids("fantasy") == [a["id"], b["id"]]
    assert ids("fantasy", "t-dragons") == [a["id"]]
    assert ids("mystery", "t-dragons") == []
    r = client.get("/books", params={"tag": "cooking"})
    assert r.status_code == 422 and "Unknown genre or theme: cooking" in r.json()["detail"]


# ---------- Star counts ----------


def test_ratings_breakdown_and_divisive_sort(client):
    calm, divisive, new = add_book(client, "Calm"), add_book(client, "Divisive"), add_book(client, "New")
    set_stars(calm["id"], 10, 10, 30, 50, 100)
    set_stars(divisive["id"], 80, 5, 5, 10, 100)

    breakdown = client.get(f"/books/{divisive['id']}").json()["ratings_breakdown"]
    assert breakdown == {
        "stars_1": 80, "stars_2": 5, "stars_3": 5, "stars_4": 10, "stars_5": 100,
        "total": 200, "one_star_share": 0.4,
    }
    assert client.get(f"/books/{new['id']}").json()["ratings_breakdown"] is None

    items = client.get("/books", params={"sort": "divisive", "descending": True}).json()["items"]
    assert [x["id"] for x in items] == [divisive["id"], calm["id"], new["id"]]


def test_min_ratings_count_filter(client):
    add_book(client, "Few", ratings_count=5)
    many = add_book(client, "Many", ratings_count=5000)
    assert [x["id"] for x in client.get("/books", params={"min_ratings_count": 1000}).json()["items"]] == [many["id"]]


# ---------- Similar books ----------


def test_similar_books(client):
    me = add_book(client, "Me (Saga, #1)", "Ann Writer")
    sequel = add_book(client, "Sequel (Saga, #2)", "Ann Writer")
    close = add_book(client, "Close", "Someone Else")
    partial = add_book(client, "Partial", "Third Person")
    same_author = add_book(client, "Different Topic", "Ann Writer, Illustrator")
    unrelated = add_book(client, "Unrelated", "Nobody")
    tag_books({
        me["id"]: ["fantasy", "romance", "t-magic"],
        sequel["id"]: ["fantasy", "romance", "t-magic"],
        close["id"]: ["fantasy", "romance", "t-magic"],
        partial["id"]: ["fantasy", "horror"],
        same_author["id"]: ["history"],
        unrelated["id"]: ["cooking"],
    })

    out = client.get(f"/books/{me['id']}/similar").json()
    ids = [x["id"] for x in out]
    assert ids[0] == close["id"]
    assert set(ids) == {close["id"], partial["id"], same_author["id"]}
    assert sequel["id"] not in ids  # same series: see /series instead
    assert out[0]["score"] == 1.0 and out[0]["same_author"] is False
    assert {t["slug"] for t in out[0]["shared"]} == {"fantasy", "romance", "t-magic"}
    by_id = {x["id"]: x for x in out}
    assert by_id[same_author["id"]]["same_author"] is True
    assert [t["slug"] for t in by_id[partial["id"]]["shared"]] == ["fantasy"]

    assert len(client.get(f"/books/{me['id']}/similar", params={"limit": 1}).json()) == 1
    assert client.get("/books/999/similar").status_code == 404


def test_similar_books_with_nothing_in_common(client):
    lonely = add_book(client, "Lonely", "Unique Author")
    add_book(client, "Other", "Someone")
    assert client.get(f"/books/{lonely['id']}/similar").json() == []


def test_deleting_a_book_removes_its_tags(client):
    book = add_book(client)
    tag_books({book["id"]: ["fantasy"]})
    assert client.delete(f"/books/{book['id']}").status_code == 204
    assert client.get("/tags/fantasy").json()["book_count"] == 0


# ---------- Upgrading an older database ----------


NEW_COLUMNS = {f"ratings_{n}" for n in range(1, 6)} | {"series_id", "series_position", "series_order"}


def test_upgrade_adds_missing_columns_and_keeps_data(client):
    Base.metadata.drop_all(bind=engine)
    old = MetaData()
    Table("books", old, *[c._copy() for c in Book.__table__.columns if c.name not in NEW_COLUMNS])
    old.create_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(old.tables["books"].insert(), {"id": 1, "title": "Kept (Saga, #1)", "authors": "A", "ratings_count": 0})

    added = upgrade(engine)
    assert set(added) == {f"books.{c}" for c in NEW_COLUMNS}
    columns = {c["name"] for c in inspect(engine).get_columns("books")}
    assert NEW_COLUMNS <= columns
    assert upgrade(engine) == []  # running it again changes nothing
    assert client.get("/books/1").json()["title"] == "Kept (Saga, #1)"


# ---------- Seed script ----------


def test_seed_loads_series_tags_and_stars(client, monkeypatch, capsys):
    from scripts import seed

    monkeypatch.setattr(sys, "argv", ["seed", "--no-samples"])
    seed.main()
    out = capsys.readouterr().out
    assert "Loaded 10014 books" in out
    assert "Found 1685 series covering 4438 books" in out
    assert "Loaded 54 genres and themes, with 34433 links to books" in out

    hp = client.get("/books/2").json()
    assert hp["series"]["name"] == "Harry Potter" and hp["series_position"] == "1"
    assert {"fantasy", "young-adult"} <= {g["slug"] for g in hp["genres"]}
    assert "magic" in {t["slug"] for t in hp["themes"]}
    assert hp["ratings_breakdown"]["stars_5"] > 0
    assert client.get("/books/2/next-in-series").json()["series_position"] == "2"


def test_seed_fills_in_an_older_database(client, monkeypatch, capsys):
    """A database seeded before version 2.1 has books but no star counts, series or tags."""
    from scripts import seed

    monkeypatch.setattr(sys, "argv", ["seed", "--no-samples"])
    seed.main()
    with SessionLocal() as db:
        db.execute(update(Book).values(series_id=None, series_position=None, series_order=None,
                                       **{f"ratings_{n}": None for n in range(1, 6)}))
        for model in (BookTag, Tag):
            db.query(model).delete()
        from app.models import Series
        db.query(Series).delete()
        db.commit()
    capsys.readouterr()

    seed.main()
    out = capsys.readouterr().out
    assert "Added star counts to 10014 books" in out
    assert "Found 1685 series" in out
    assert "Loaded 54 genres and themes" in out

    seed.main()
    out = capsys.readouterr().out
    assert "Books are already loaded." in out
    assert "Series are already loaded." in out
    assert "Genres and themes are already loaded." in out
