"""Loads the books, plus a few clearly fake sample members and loans.

Books: data/books.csv holds the 10,014 books cleaned in week 4. Only ISBNs
that week 4 marked as ok, repaired or inferred are kept; rejected ones are
left empty.

Members and loans: the assignment has no member data, so this adds 8 made-up
members named "Sample Member 1" to "Sample Member 8", with example.com email
addresses, and 11 loans. Loan dates are worked out from today, so there are
always some returned, some out and some overdue loans to show.

Run from the project folder:

    python -m scripts.seed               load whatever is missing
    python -m scripts.seed --no-samples  books only, no sample members or loans
    python -m scripts.seed --reset       delete all books, members and loans, then load again
"""

import csv
import sys
from datetime import date, timedelta
from pathlib import Path

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine
from app.models import Book, Loan, Member

CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "books.csv"
INT_COLUMNS = {"id", "original_publication_year", "ratings_count"}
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


def has_rows(db: Session, model) -> bool:
    return bool(db.scalar(select(func.count()).select_from(model)))


def load_books(db: Session) -> int:
    with CSV_PATH.open(encoding="utf-8", newline="") as f:
        rows = [parse(r) for r in csv.DictReader(f)]
    db.execute(Book.__table__.insert(), rows)
    # The CSV sets ids itself, so move the id sequence past them.
    if engine.dialect.name == "postgresql":
        db.execute(text("SELECT setval(pg_get_serial_sequence('books', 'id'), (SELECT MAX(id) FROM books))"))
    return len(rows)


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
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        if reset:
            db.execute(delete(Loan))
            db.execute(delete(Member))
            db.execute(delete(Book))

        if has_rows(db, Book):
            print("Books are already loaded.")
        else:
            print(f"Loaded {load_books(db)} books.")

        if samples:
            if has_rows(db, Member) or has_rows(db, Loan):
                print("Members or loans already exist, so no sample members or loans were added.")
            else:
                member_count, loan_count = load_samples(db)
                print(f"Added {member_count} sample members and {loan_count} sample loans.")

        db.commit()


if __name__ == "__main__":
    main()
