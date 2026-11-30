"""Member endpoints."""

from datetime import date
from enum import Enum
from typing import Annotated

from fastapi import APIRouter, Query, Response, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from app.models import Member
from app.routers.common import DB, Limit, Offset, conflict, count, get_or_404, invalid
from app.schemas import MemberCreate, MemberPage, MemberRead, MemberUpdate

router = APIRouter(prefix="/members", tags=["members"])


class MemberSort(str, Enum):
    id = "id"
    name = "name"
    joined_on = "joined_on"


SORT_COLUMNS = {
    MemberSort.id: Member.id,
    MemberSort.name: Member.name,
    MemberSort.joined_on: Member.joined_on,
}


def _email_taken(email: str) -> Exception:
    return conflict(f"A member with email {email} already exists")


@router.get("", response_model=MemberPage)
def list_members(
    db: DB,
    q: Annotated[str | None, Query(description="Search in name and email")] = None,
    has_open_loans: Annotated[
        bool | None, Query(description="true: only members with books out. false: only members with none.")
    ] = None,
    sort: MemberSort = MemberSort.id,
    descending: bool = False,
    limit: Limit = 20,
    offset: Offset = 0,
) -> MemberPage:
    """Lists members, with optional search, sorting and paging."""
    query = select(Member)
    if q:
        query = query.where(or_(Member.name.ilike(f"%{q}%"), Member.email.ilike(f"%{q}%")))
    if has_open_loans is not None:
        query = query.where(Member.open_loans > 0 if has_open_loans else Member.open_loans == 0)

    column = SORT_COLUMNS[sort]
    order = column.desc() if descending else column.asc()
    items = db.scalars(query.order_by(order, Member.id).limit(limit).offset(offset)).all()
    return MemberPage(total=count(db, query), limit=limit, offset=offset, items=items)


@router.get("/{member_id}", response_model=MemberRead)
def get_member(member_id: int, db: DB) -> Member:
    return get_or_404(db, Member, member_id)


@router.post("", response_model=MemberRead, status_code=status.HTTP_201_CREATED)
def create_member(body: MemberCreate, db: DB) -> Member:
    data = body.model_dump()
    data["joined_on"] = data["joined_on"] or date.today()
    member = Member(**data)
    db.add(member)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _email_taken(body.email)
    db.refresh(member)
    return member


@router.patch("/{member_id}", response_model=MemberRead)
def update_member(member_id: int, body: MemberUpdate, db: DB) -> Member:
    """Changes only the fields sent in the body."""
    member = get_or_404(db, Member, member_id)
    changes = body.model_dump(exclude_unset=True)
    for required in ("name", "email", "joined_on"):
        if required in changes and changes[required] is None:
            raise invalid(f"{required} cannot be null")

    for field, value in changes.items():
        setattr(member, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _email_taken(changes["email"])
    db.refresh(member)
    return member


@router.delete("/{member_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_member(member_id: int, db: DB) -> Response:
    """Deletes a member and their returned loans. A member with books out can't be deleted."""
    member = get_or_404(db, Member, member_id)
    if member.open_loans:
        raise conflict(
            f"Member {member_id} still has {member.open_loans} book(s) out. "
            "Return them before deleting the member."
        )
    db.delete(member)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
