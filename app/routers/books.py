"""Book endpoints."""

from enum import Enum
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import or_, select

from app import isbn as isbn_rules
from app.models import Book
from app.routers.common import DB, Limit, Offset, conflict, count, get_or_404, invalid
from app.schemas import BookCreate, BookPage, BookRead, BookUpdate, check_isbns_agree

router = APIRouter(prefix="/books", tags=["books"])


class BookSort(str, Enum):
    id = "id"
    title = "title"
    rating = "rating"
    ratings_count = "ratings_count"
    year = "year"


SORT_COLUMNS = {
    BookSort.id: Book.id,
    BookSort.title: Book.title,
    BookSort.rating: Book.average_rating,
    BookSort.ratings_count: Book.ratings_count,
    BookSort.year: Book.original_publication_year,
}


@router.get("", response_model=BookPage)
def list_books(
    db: DB,
    q: Annotated[str | None, Query(description="Search in title and original title")] = None,
    author: Annotated[str | None, Query(description="Search in authors")] = None,
    language: Annotated[str | None, Query(description="Exact language code, e.g. eng")] = None,
    min_rating: Annotated[float | None, Query(ge=0, le=5)] = None,
    year_from: int | None = None,
    year_to: int | None = None,
    available: Annotated[
        bool | None, Query(description="true: only books on the shelf. false: only books on loan.")
    ] = None,
    sort: BookSort = BookSort.id,
    descending: bool = False,
    limit: Limit = 20,
    offset: Offset = 0,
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
    if available is not None:
        query = query.where(~Book.on_loan if available else Book.on_loan)

    column = SORT_COLUMNS[sort]
    order = column.desc().nulls_last() if descending else column.asc().nulls_last()
    items = db.scalars(query.order_by(order, Book.id).limit(limit).offset(offset)).all()
    return BookPage(total=count(db, query), limit=limit, offset=offset, items=items)


@router.get("/isbn/{value}", response_model=list[BookRead])
def find_by_isbn(value: str, db: DB) -> list[Book]:
    """Finds books by ISBN-10 or ISBN-13. An ISBN-10 also matches its ISBN-13."""
    value = isbn_rules.clean(value)
    if isbn_rules.is_valid_isbn10(value):
        condition = or_(Book.isbn == value, Book.isbn13 == isbn_rules.isbn10_to_isbn13(value))
    elif isbn_rules.is_valid_isbn13(value):
        condition = Book.isbn13 == value
    else:
        raise invalid(f"{value} is not a valid ISBN-10 or ISBN-13")
    books = db.scalars(select(Book).where(condition).order_by(Book.id)).all()
    if not books:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No book with ISBN {value}")
    return books


@router.get("/{book_id}", response_model=BookRead)
def get_book(book_id: int, db: DB) -> Book:
    return get_or_404(db, Book, book_id)


@router.post("", response_model=BookRead, status_code=status.HTTP_201_CREATED)
def create_book(body: BookCreate, db: DB) -> Book:
    book = Book(**body.model_dump())
    db.add(book)
    db.commit()
    db.refresh(book)
    return book


@router.patch("/{book_id}", response_model=BookRead)
def update_book(book_id: int, body: BookUpdate, db: DB) -> Book:
    """Changes only the fields sent in the body."""
    book = get_or_404(db, Book, book_id)
    changes = body.model_dump(exclude_unset=True)

    for required in ("title", "authors", "ratings_count"):
        if required in changes and changes[required] is None:
            raise invalid(f"{required} cannot be null")
    try:
        check_isbns_agree(changes.get("isbn", book.isbn), changes.get("isbn13", book.isbn13))
    except ValueError as e:
        raise invalid(str(e)) from e

    for field, value in changes.items():
        setattr(book, field, value)
    db.commit()
    db.refresh(book)
    return book


@router.delete("/{book_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_book(book_id: int, db: DB) -> Response:
    """Deletes a book and its returned loans. A book that is on loan can't be deleted."""
    book = get_or_404(db, Book, book_id)
    if book.on_loan:
        raise conflict(f"Book {book_id} is on loan. Return it before deleting the book.")
    db.delete(book)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
