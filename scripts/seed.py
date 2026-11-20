"""Loads data/books.csv into the books table.

data/books.csv holds the 10,014 books cleaned in week 4. Only ISBNs that week 4
marked as ok, repaired or inferred are kept; rejected ones are left empty.

Run from the project folder:  python -m scripts.seed
Add --reset to delete every book first.
"""

import csv
import sys
from pathlib import Path

from sqlalchemy import delete, func, select, text

from app.database import Base, SessionLocal, engine
from app.models import Book

CSV_PATH = Path(__file__).resolve().parent.parent / "data" / "books.csv"
INT_COLUMNS = {"id", "original_publication_year", "ratings_count"}
FLOAT_COLUMNS = {"average_rating"}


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


def main() -> None:
    reset = "--reset" in sys.argv
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        if reset:
            db.execute(delete(Book))
        elif db.scalar(select(func.count()).select_from(Book)):
            print("The books table already has rows. Run with --reset to replace them.")
            return

        with CSV_PATH.open(encoding="utf-8", newline="") as f:
            rows = [parse(r) for r in csv.DictReader(f)]
        db.execute(Book.__table__.insert(), rows)

        # The CSV sets ids itself, so move the id sequence past them.
        if engine.dialect.name == "postgresql":
            db.execute(text("SELECT setval(pg_get_serial_sequence('books', 'id'), (SELECT MAX(id) FROM books))"))
        db.commit()

    print(f"Loaded {len(rows)} books.")


if __name__ == "__main__":
    main()
