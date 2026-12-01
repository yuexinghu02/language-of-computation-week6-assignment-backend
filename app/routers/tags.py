"""Genre and theme endpoints. Use GET /books?tag=<slug> for a genre's books."""

from enum import Enum

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select

from app.models import BookTag, Tag
from app.routers.common import DB
from app.schemas import TagRead

router = APIRouter(prefix="/tags", tags=["genres and themes"])


class TagKind(str, Enum):
    genre = "genre"
    theme = "theme"


def _with_counts():
    return (
        select(Tag, func.count(BookTag.book_id).label("book_count"))
        .outerjoin(BookTag, BookTag.tag_id == Tag.id)
        .group_by(Tag.id)
    )


def _read(tag: Tag, book_count: int) -> TagRead:
    return TagRead(slug=tag.slug, name=tag.name, kind=tag.kind, book_count=book_count)


@router.get("", response_model=list[TagRead])
def list_tags(db: DB, kind: TagKind | None = None) -> list[TagRead]:
    """Every genre and theme, with how many books have it. Most books first."""
    query = _with_counts()
    if kind is not None:
        query = query.where(Tag.kind == kind.value)
    rows = db.execute(query.order_by(func.count(BookTag.book_id).desc(), Tag.name)).all()
    return [_read(tag, n) for tag, n in rows]


@router.get("/{slug}", response_model=TagRead)
def get_tag(slug: str, db: DB) -> TagRead:
    row = db.execute(_with_counts().where(Tag.slug == slug)).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Genre or theme {slug} not found")
    return _read(*row)
