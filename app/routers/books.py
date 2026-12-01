"""Book endpoints."""

from enum import Enum
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import Float, cast, exists, func, or_, select

from app import isbn as isbn_rules
from app.models import BOX_SET, Book, BookTag, Tag
from app.routers.common import DB, Limit, Offset, conflict, count, get_or_404, invalid
from app.schemas import BookCreate, BookPage, BookRead, BookUpdate, SimilarBook, check_isbns_agree
from app.series import assign_series

router = APIRouter(prefix="/books", tags=["books"])


class BookSort(str, Enum):
    id = "id"
    title = "title"
    rating = "rating"
    ratings_count = "ratings_count"
    year = "year"
    divisive = "divisive"
    series_order = "series_order"


ONE_STAR_SHARE = cast(Book.ratings_1, Float) / func.nullif(
    Book.ratings_1 + Book.ratings_2 + Book.ratings_3 + Book.ratings_4 + Book.ratings_5, 0
)

SORT_COLUMNS = {
    BookSort.id: Book.id,
    BookSort.title: Book.title,
    BookSort.rating: Book.average_rating,
    BookSort.ratings_count: Book.ratings_count,
    BookSort.year: Book.original_publication_year,
    BookSort.divisive: ONE_STAR_SHARE,
    BookSort.series_order: Book.series_order,
}


def first_author(authors: str) -> str:
    return authors.split(",")[0].strip().lower()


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
    tag: Annotated[
        list[str] | None,
        Query(description="Genre or theme slug, e.g. fantasy. Repeat it to need all of them: ?tag=fantasy&tag=dragons"),
    ] = None,
    series_id: int | None = None,
    min_ratings_count: Annotated[int | None, Query(ge=0, description="Only books with at least this many ratings")] = None,
    sort: Annotated[
        BookSort,
        Query(description="divisive: share of 1-star ratings. series_order: place in its series."),
    ] = BookSort.id,
    descending: bool = False,
    limit: Limit = 20,
    offset: Offset = 0,
) -> BookPage:
    """Lists books, with optional search, filters, sorting and paging."""
    query = select(Book)
    for slug in tag or []:
        if db.scalar(select(Tag.id).where(Tag.slug == slug)) is None:
            raise invalid(f"Unknown genre or theme: {slug}. GET /tags lists them.")
        query = query.where(
            exists().where(BookTag.book_id == Book.id, BookTag.tag_id == Tag.id, Tag.slug == slug)
        )
    if series_id is not None:
        query = query.where(Book.series_id == series_id)
    if min_ratings_count is not None:
        query = query.where(Book.ratings_count >= min_ratings_count)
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
    order = [column.desc().nulls_last() if descending else column.asc().nulls_last(), Book.id]
    if sort == BookSort.series_order:
        order.insert(0, BOX_SET)
    items = db.scalars(query.order_by(*order).limit(limit).offset(offset)).all()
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


@router.get("/{book_id}/next-in-series", response_model=BookRead)
def next_in_series(book_id: int, db: DB) -> Book:
    """The next book in the same series, skipping box sets. 404 if the book isn't in a
    series, or is the last one."""
    book = get_or_404(db, Book, book_id)
    if book.series_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Book {book_id} is not in a series")
    following = db.scalar(
        select(Book)
        .where(Book.series_id == book.series_id, Book.series_order > book.series_order, ~BOX_SET)
        .order_by(Book.series_order, Book.id)
        .limit(1)
    )
    if following is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Book {book_id} is the last book in {book.series.name}")
    return following


@router.get("/{book_id}/similar", response_model=list[SimilarBook])
def similar_books(
    book_id: int,
    db: DB,
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
) -> list[SimilarBook]:
    """Books that share the most genres and themes with this one, with a bonus for the same
    author. Other books in the same series are left out: use /series for those."""
    book = get_or_404(db, Book, book_id)
    mine = {bt.tag_id: bt.tag for bt in book.book_tags}
    author = first_author(book.authors)

    shared_count = {}
    if mine:
        rows = db.execute(
            select(BookTag.book_id, func.count())
            .where(BookTag.tag_id.in_(mine), BookTag.book_id != book_id)
            .group_by(BookTag.book_id)
            .order_by(func.count().desc())
            .limit(300)
        )
        shared_count = dict(rows.all())
    by_author = db.scalars(
        select(Book.id).where(Book.authors.ilike(f"{author}%"), Book.id != book_id).limit(50)
    ).all()
    candidates = set(shared_count) | set(by_author)
    if not candidates:
        return []

    books = db.scalars(select(Book).where(Book.id.in_(candidates))).all()
    results = []
    for other in books:
        if book.series_id is not None and other.series_id == book.series_id:
            continue
        theirs = {bt.tag_id for bt in other.book_tags}
        shared = [mine[t] for t in mine if t in theirs]
        union = len(mine) + len(theirs) - len(shared)
        same_author = first_author(other.authors) == author
        score = (len(shared) / union if union else 0) + (0.3 if same_author else 0)
        if score > 0:
            results.append((score, other.ratings_count, other, shared, same_author))

    results.sort(key=lambda r: (r[0], r[1]), reverse=True)
    return [
        SimilarBook(
            **BookRead.model_validate(other).model_dump(),
            score=round(score, 3),
            shared=shared,
            same_author=same_author,
        )
        for score, _, other, shared, same_author in results[:limit]
    ]


@router.post("", response_model=BookRead, status_code=status.HTTP_201_CREATED)
def create_book(body: BookCreate, db: DB) -> Book:
    book = Book(**body.model_dump())
    assign_series(db, book)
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
    if "title" in changes:
        assign_series(db, book)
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
