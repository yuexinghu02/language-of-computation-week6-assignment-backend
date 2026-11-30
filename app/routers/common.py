"""Helpers shared by the routers."""

from typing import Annotated

from fastapi import Depends, HTTPException, Query, status
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.database import Base, get_db

DB = Annotated[Session, Depends(get_db)]
Limit = Annotated[int, Query(ge=1, le=100, description="Items per page, 1 to 100")]
Offset = Annotated[int, Query(ge=0, description="How many items to skip")]


def get_or_404[T: Base](db: Session, model: type[T], item_id: int) -> T:
    item = db.get(model, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{model.__name__} {item_id} not found")
    return item


def count(db: Session, query: Select) -> int:
    return db.scalar(select(func.count()).select_from(query.subquery()))


def conflict(message: str) -> HTTPException:
    return HTTPException(status.HTTP_409_CONFLICT, message)


def invalid(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)
