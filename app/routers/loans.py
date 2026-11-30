"""Loan endpoints: lending books to members and returning them."""

from datetime import date, timedelta
from enum import Enum
from typing import Annotated

from fastapi import APIRouter, Body, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import Book, Loan, Member
from app.routers.common import DB, Limit, Offset, conflict, count, get_or_404, invalid
from app.schemas import LoanCreate, LoanPage, LoanRead, LoanReturn, LoanUpdate

router = APIRouter(prefix="/loans", tags=["loans"])

LOAN_DAYS = 14


class LoanStatus(str, Enum):
    all = "all"
    open = "open"
    overdue = "overdue"
    returned = "returned"


def _already_on_loan(db, book_id: int) -> Exception:
    loan = db.scalar(select(Loan).where(Loan.book_id == book_id, Loan.returned_on.is_(None)))
    detail = f" (loan {loan.id}, due {loan.due_on})" if loan else ""
    return conflict(f"Book {book_id} is already on loan{detail}")


@router.get("", response_model=LoanPage)
def list_loans(
    db: DB,
    # Called "status" in the URL; status_ here so it doesn't hide fastapi.status.
    status_: Annotated[LoanStatus, Query(alias="status")] = LoanStatus.all,
    member_id: int | None = None,
    book_id: int | None = None,
    limit: Limit = 20,
    offset: Offset = 0,
) -> LoanPage:
    """Lists loans, newest first. Filter by status, member or book."""
    query = select(Loan)
    today = date.today()
    if status_ is LoanStatus.open:
        query = query.where(Loan.returned_on.is_(None))
    elif status_ is LoanStatus.overdue:
        query = query.where(Loan.returned_on.is_(None), Loan.due_on < today)
    elif status_ is LoanStatus.returned:
        query = query.where(Loan.returned_on.is_not(None))
    if member_id is not None:
        query = query.where(Loan.member_id == member_id)
    if book_id is not None:
        query = query.where(Loan.book_id == book_id)

    items = db.scalars(
        query.order_by(Loan.loaned_on.desc(), Loan.id.desc()).limit(limit).offset(offset)
    ).all()
    return LoanPage(total=count(db, query), limit=limit, offset=offset, items=items)


@router.get("/{loan_id}", response_model=LoanRead)
def get_loan(loan_id: int, db: DB) -> Loan:
    return get_or_404(db, Loan, loan_id)


@router.post("", response_model=LoanRead, status_code=status.HTTP_201_CREATED)
def create_loan(body: LoanCreate, db: DB) -> Loan:
    """Lends a book to a member. The book must not already be on loan."""
    get_or_404(db, Book, body.book_id)
    get_or_404(db, Member, body.member_id)

    today = date.today()
    loaned_on = body.loaned_on or today
    due_on = body.due_on or loaned_on + timedelta(days=LOAN_DAYS)
    if loaned_on > today:
        raise invalid("loaned_on can't be in the future")
    if due_on < loaned_on:
        raise invalid("due_on can't be before loaned_on")

    loan = Loan(book_id=body.book_id, member_id=body.member_id, loaned_on=loaned_on, due_on=due_on)
    db.add(loan)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise _already_on_loan(db, body.book_id)
    db.refresh(loan)
    return loan


@router.patch("/{loan_id}", response_model=LoanRead)
def update_loan(loan_id: int, body: LoanUpdate, db: DB) -> Loan:
    """Changes the due date of a loan that isn't returned yet, e.g. to renew it."""
    loan = get_or_404(db, Loan, loan_id)
    if loan.returned_on is not None:
        raise conflict(f"Loan {loan_id} was already returned on {loan.returned_on}")
    if body.due_on < loan.loaned_on:
        raise invalid("due_on can't be before loaned_on")
    loan.due_on = body.due_on
    db.commit()
    db.refresh(loan)
    return loan


@router.post("/{loan_id}/return", response_model=LoanRead)
def return_loan(loan_id: int, db: DB, body: LoanReturn | None = Body(default=None)) -> Loan:
    """Marks a loan as returned. The body is optional; returned_on defaults to today."""
    loan = get_or_404(db, Loan, loan_id)
    if loan.returned_on is not None:
        raise conflict(f"Loan {loan_id} was already returned on {loan.returned_on}")
    returned_on = (body.returned_on if body else None) or date.today()
    if returned_on > date.today():
        raise invalid("returned_on can't be in the future")
    if returned_on < loan.loaned_on:
        raise invalid("returned_on can't be before loaned_on")
    loan.returned_on = returned_on
    db.commit()
    db.refresh(loan)
    return loan


@router.delete("/{loan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_loan(loan_id: int, db: DB) -> Response:
    """Deletes a loan record, e.g. one entered by mistake. To finish a loan, return it instead."""
    db.delete(get_or_404(db, Loan, loan_id))
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
