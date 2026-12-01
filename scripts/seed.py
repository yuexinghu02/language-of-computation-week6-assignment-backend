"""Loads the books with their series, genres and themes, plus a few clearly
fake sample members and loans.

Books: data/books.csv holds the 10,014 books cleaned in week 4, with how
many readers gave each one 1 to 5 stars. Only ISBNs that week 4 marked as ok,
repaired or inferred are kept; rejected ones are left empty.

Series: read from each title, e.g. "(Harry Potter, #1)". See app/series.py.

Genres and themes: data/tags.csv and data/book_tags.csv, built from the
Goodreads reader tags by scripts/build_tags.py.

Members and loans: the assignment has no member data, so this adds 8 made-up
members named "Sample Member 1" to "Sample Member 8", with example.com email
addresses, and 11 loans. Loan dates are worked out from today, so there are
always some returned, some out and some overdue loans to show.

A database made before version 2.1 gets the star counts, series, genres and
themes added. Its members and loans are left alone.

Run from the project folder:

    python -m scripts.seed               load whatever is missing
    python -m scripts.seed --no-samples  no sample members or loans
    python -m scripts.seed --reset       delete everything, then load again
"""

import csv
import sys
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import delete, func, insert, select, text
from sqlalchemy.orm import Session

from app.database import SessionLocal, engine
from app.models import Book, BookTag, Loan, Member, Series, Tag
from app.series import parse_series, series_key
from app.upgrade import upgrade

DATA = Path(__file__).resolve().parent.parent / "data"
CSV_PATH = DATA / "books.csv"
STAR_COLUMNS = [f"ratings_{n}" for n in range(1, 6)]
INT_COLUMNS = {"id", "original_publication_year", "ratings_count", *STAR_COLUMNS}
FLOAT_COLUMNS = {"average_rating"}

SAMPLE_MEMBER_COUNT = 8

# (member number, book number, days ago lent, days ago returned or None)
# Loans last 14 days, so an unreturned loan lent more than 14 days ago is overdue.
SAMPLE_LOANS = [
    (1, 1, 60, 50),     # returned
    (1, 2, 10, None),   # out
    (1, 3, 30, None),   # overdue
    (2, 4, 45, 33),     # returned
    (2, 5, 5, None),    # out
    (3, 6, 20, None),   # overdue
    (3, 1, 40, 30),     # returned (book 1 again, after member 1 returned it)
    (4, 7, 2, None),    # out
    (5, 8, 25, 12),     # returned
    (5, 9, 18, None),   # overdue
    (6, 10, 1, None),   # out
]


def parse(row: dict[str, str]) -> dict:
    out = {}
    for key, value in row.items():
        if value == "":
            out[key] = None
        elif key in INT_COLUMNS:
            out[key] = int(value)
        elif key in FLOAT_COLUMNS:
            out[key] = float(value)
        else:
            out[key] = value
    return out


def read_csv(name: str) -> list[dict[str, str]]:
    with (DATA / name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def has_rows(db: Session, model) -> bool:
    return bool(db.scalar(select(func.count()).select_from(model)))


# Writing thousands of rows one statement at a time takes minutes on
# PostgreSQL, so these send many rows per statement instead. Each batch stays
# well under PostgreSQL's limit of 32,767 values per statement.


def insert_rows(db: Session, table, rows: list[dict]) -> None:
    size = max(1, 10_000 // len(table.columns))
    for start in range(0, len(rows), size):
        db.execute(insert(table).values(rows[start : start + size]))


def update_rows(db: Session, table, rows: list[dict]) -> None:
    """Updates rows by id. Every dict has "id" and the same other keys."""
    if not rows:
        return
    names = [k for k in rows[0] if k != "id"]
    kinds = ["INTEGER"] + [table.c[n].type.compile(dialect=engine.dialect) for n in names]
    sets = ", ".join(f"{n} = v.column{i}" for i, n in enumerate(names, 2))
    size = 10_000 // len(kinds)
    for start in range(0, len(rows), size):
        batch = rows[start : start + size]
        params, values = {}, []
        for r, row in enumerate(batch):
            cells = []
            for c, (name, kind) in enumerate(zip(["id", *names], kinds)):
                params[f"p{r}_{c}"] = row[name]
                cells.append(f"CAST(:p{r}_{c} AS {kind})")
            values.append(f"({', '.join(cells)})")
        db.execute(
            text(f"UPDATE {table.name} SET {sets} FROM (VALUES {', '.join(values)}) AS v WHERE {table.name}.id = v.column1"),
            params,
        )


def load_books(db: Session) -> int:
    rows = [parse(r) for r in read_csv("books.csv")]
    insert_rows(db, Book.__table__, rows)
    # The CSV sets ids itself, so move the id sequence past them.
    if engine.dialect.name == "postgresql":
        db.execute(text("SELECT setval(pg_get_serial_sequence('books', 'id'), (SELECT MAX(id) FROM books))"))
    return len(rows)


def fill_star_counts(db: Session) -> int:
    """For a database made before the star counts existed."""
    existing = set(db.scalars(select(Book.id)))
    rows = [
        {"id": row["id"], **{c: row[c] for c in STAR_COLUMNS}}
        for row in (parse(r) for r in read_csv("books.csv"))
        if row["id"] in existing
    ]
    update_rows(db, Book.__table__, rows)
    return len(rows)


def load_series(db: Session) -> tuple[int, int]:
    """Reads every book's series from its title."""
    found = {}  # series key -> Series
    changes = []
    for book_id, title in db.execute(select(Book.id, Book.title).order_by(Book.id)):
        info = parse_series(title)
        if info is None:
            continue
        key = series_key(info.name)
        if key not in found:
            found[key] = Series(name=info.name, key=key)
        changes.append((book_id, key, info))
    db.add_all(found.values())
    db.flush()  # gives the series their ids
    rows = [
        {"id": book_id, "series_id": found[key].id, "series_position": info.position, "series_order": info.order}
        for book_id, key, info in changes
    ]
    update_rows(db, Book.__table__, rows)
    return len(found), len(rows)


def load_tags(db: Session) -> tuple[int, int]:
    tags = {row["slug"]: Tag(**row) for row in read_csv("tags.csv")}
    db.add_all(tags.values())
    db.flush()
    existing = set(db.scalars(select(Book.id)))
    rows = [
        {"book_id": int(r["book_id"]), "tag_id": tags[r["tag"]].id, "weight": int(r["weight"])}
        for r in read_csv("book_tags.csv")
        if int(r["book_id"]) in existing
    ]
    insert_rows(db, BookTag.__table__, rows)
    return len(tags), len(rows)


def load_samples(db: Session) -> tuple[int, int]:
    today = date.today()
    members = [
        Member(
            name=f"Sample Member {n}",
            email=f"sample{n}@example.com",
            joined_on=today - timedelta(days=30 * (SAMPLE_MEMBER_COUNT - n) + 7),
        )
        for n in range(1, SAMPLE_MEMBER_COUNT + 1)
    ]
    db.add_all(members)
    db.flush()  # gives the members their ids

    # "Book 1" means the first book by id, in case some books were deleted.
    book_ids = db.scalars(select(Book.id).order_by(Book.id).limit(10)).all()
    for member_no, book_no, lent_ago, returned_ago in SAMPLE_LOANS:
        book_id = book_ids[book_no - 1]
        loaned_on = today - timedelta(days=lent_ago)
        db.add(
            Loan(
                member_id=members[member_no - 1].id,
                book_id=book_id,
                loaned_on=loaned_on,
                due_on=loaned_on + timedelta(days=14),
                returned_on=None if returned_ago is None else today - timedelta(days=returned_ago),
            )
        )
    return len(members), len(SAMPLE_LOANS)


def main() -> None:
    reset = "--reset" in sys.argv
    samples = "--no-samples" not in sys.argv
    added = upgrade(engine)
    if added:
        print(f"Added new columns: {', '.join(added)}.")

    with SessionLocal() as db:
        if reset:
            for model in (Loan, Member, BookTag, Book, Series, Tag):
                db.execute(delete(model))

        if not has_rows(db, Book):
            print(f"Loaded {load_books(db)} books.")
        elif not db.scalar(select(func.count()).where(Book.ratings_5.is_not(None))):
            print(f"Books are already loaded. Added star counts to {fill_star_counts(db)} books.")
        else:
            print("Books are already loaded.")

        if has_rows(db, Series):
            print("Series are already loaded.")
        else:
            series_count, book_count = load_series(db)
            print(f"Found {series_count} series covering {book_count} books.")

        if has_rows(db, Tag):
            print("Genres and themes are already loaded.")
        else:
            tag_count, link_count = load_tags(db)
            print(f"Loaded {tag_count} genres and themes, with {link_count} links to books.")

        if samples:
            if has_rows(db, Member) or has_rows(db, Loan):
                print("Members or loans already exist, so no sample members or loans were added.")
            else:
                member_count, loan_count = load_samples(db)
                print(f"Added {member_count} sample members and {loan_count} sample loans.")

        db.commit()


if __name__ == "__main__":
    main()
