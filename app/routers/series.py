"""Series endpoints. A book's series is read from its title, e.g. (Harry Potter, #1)."""

from enum import Enum
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.models import BOX_SET, Book, Series
from app.routers.common import DB, Limit, Offset, count, get_or_404
from app.schemas import SeriesDetail, SeriesPage, SeriesRead

router = APIRouter(prefix="/series", tags=["series"])

BOOK_COUNT = func.count(Book.id).label("book_count")


class SeriesSort(str, Enum):
    id = "id"
    name = "name"
    book_count = "book_count"


@router.get("", response_model=SeriesPage)
def list_series(
    db: DB,
    q: Annotated[str | None, Query(description="Search in the series name")] = None,
    min_books: Annotated[int, Query(ge=1, description="Only series with at least this many books")] = 1,
    sort: SeriesSort = SeriesSort.id,
    descending: bool = False,
    limit: Limit = 20,
    offset: Offset = 0,
) -> SeriesPage:
    query = (
        select(Series, BOOK_COUNT)
        .join(Book, Book.series_id == Series.id)
        .group_by(Series.id)
        .having(func.count(Book.id) >= min_books)
    )
    if q:
        query = query.where(Series.name.ilike(f"%{q}%"))
    column = {SeriesSort.id: Series.id, SeriesSort.name: Series.name, SeriesSort.book_count: func.count(Book.id)}[sort]
    rows = db.execute(
        query.order_by(column.desc() if descending else column.asc(), Series.id).limit(limit).offset(offset)
    ).all()
    items = [SeriesRead(id=s.id, name=s.name, book_count=n) for s, n in rows]
    return SeriesPage(total=count(db, query), limit=limit, offset=offset, items=items)


@router.get("/{series_id}", response_model=SeriesDetail)
def get_series(series_id: int, db: DB) -> SeriesDetail:
    """A series with its books in reading order. Box sets ("#1-7") come last."""
    series = get_or_404(db, Series, series_id)
    books = db.scalars(
        select(Book).where(Book.series_id == series_id).order_by(BOX_SET, Book.series_order, Book.id)
    ).all()
    return SeriesDetail(id=series.id, name=series.name, book_count=len(books), books=books)
