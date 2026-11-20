"""Books API."""

from contextlib import asynccontextmanager
from enum import Enum
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app import isbn as isbn_rules
from app.config import settings
from app.database import Base, engine, get_db
from app.models import Book
from app.schemas import BookCreate, BookPage, BookRead, BookUpdate, check_isbns_agree


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Books API",
    description="Week 6 assignment: a books API backed by PostgreSQL.",
    version="1.0.0",
    lifespan=lifespan,
)

# Lets a frontend running on its own localhost port call this API from the browser.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=settings.cors_origin_regex,
    allow_methods=["*"],
    allow_headers=["*"],
)

DB = Annotated[Session, Depends(get_db)]


class SortField(str, Enum):
    id = "id"
    title = "title"
    rating = "rating"
    ratings_count = "ratings_count"
    year = "year"


SORT_COLUMNS = {
    SortField.id: Book.id,
    SortField.title: Book.title,
    SortField.rating: Book.average_rating,
    SortField.ratings_count: Book.ratings_count,
    SortField.year: Book.original_publication_year,
}


def get_book_or_404(db: Session, book_id: int) -> Book:
    book = db.get(Book, book_id)
    if book is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Book {book_id} not found")
    return book


@app.get("/health", tags=["health"])
def health(db: DB) -> dict:
    """Checks that the API can reach the database."""
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}


@app.get("/books", response_model=BookPage, tags=["books"])
def list_books(
    db: DB,
    q: Annotated[str | None, Query(description="Search in title and original title")] = None,
    author: Annotated[str | None, Query(description="Search in authors")] = None,
    language: Annotated[str | None, Query(description="Exact language code, e.g. eng")] = None,
    min_rating: Annotated[float | None, Query(ge=0, le=5)] = None,
    year_from: int | None = None,
    year_to: int | None = None,
    sort: SortField = SortField.id,
    descending: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> BookPage:
    """Lists books, with optional search, filters, sorting and paging."""
    query = select(Book)
    if q:
        query = query.where(or_(Book.title.ilike(f"%{q}%"), Book.original_title.ilike(f"%{q}%")))
    if author:
        query = query.where(Book.authors.ilike(f"%{author}%"))
    if language:
        query = query.where(Book.language_code == language)
    if min_rating is not None:
        query = query.where(Book.average_rating >= min_rating)
    if year_from is not None:
        query = query.where(Book.original_publication_year >= year_from)
    if year_to is not None:
        query = query.where(Book.original_publication_year <= year_to)

    total = db.scalar(select(func.count()).select_from(query.subquery()))

    column = SORT_COLUMNS[sort]
    order = column.desc().nulls_last() if descending else column.asc().nulls_last()
    items = db.scalars(query.order_by(order, Book.id).limit(limit).offset(offset)).all()
    return BookPage(total=total, limit=limit, offset=offset, items=items)


@app.get("/books/isbn/{value}", response_model=list[BookRead], tags=["books"])
def find_by_isbn(value: str, db: DB) -> list[Book]:
    """Finds books by ISBN-10 or ISBN-13. An ISBN-10 also matches its ISBN-13."""
    value = isbn_rules.clean(value)
    if isbn_rules.is_valid_isbn10(value):
        condition = or_(Book.isbn == value, Book.isbn13 == isbn_rules.isbn10_to_isbn13(value))
    elif isbn_rules.is_valid_isbn13(value):
        condition = Book.isbn13 == value
    else:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{value} is not a valid ISBN-10 or ISBN-13")
    books = db.scalars(select(Book).where(condition).order_by(Book.id)).all()
    if not books:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No book with ISBN {value}")
    return books


@app.get("/books/{book_id}", response_model=BookRead, tags=["books"])
def get_book(book_id: int, db: DB) -> Book:
    return get_book_or_404(db, book_id)


@app.post("/books", response_model=BookRead, status_code=status.HTTP_201_CREATED, tags=["books"])
def create_book(body: BookCreate, db: DB) -> Book:
    book = Book(**body.model_dump())
    db.add(book)
    db.commit()
    db.refresh(book)
    return book


@app.patch("/books/{book_id}", response_model=BookRead, tags=["books"])
def update_book(book_id: int, body: BookUpdate, db: DB) -> Book:
    """Changes only the fields sent in the body."""
    book = get_book_or_404(db, book_id)
    changes = body.model_dump(exclude_unset=True)

    for required in ("title", "authors", "ratings_count"):
        if required in changes and changes[required] is None:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"{required} cannot be null")
    try:
        check_isbns_agree(changes.get("isbn", book.isbn), changes.get("isbn13", book.isbn13))
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e

    for field, value in changes.items():
        setattr(book, field, value)
    db.commit()
    db.refresh(book)
    return book


@app.delete("/books/{book_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["books"])
def delete_book(book_id: int, db: DB) -> Response:
    db.delete(get_book_or_404(db, book_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
