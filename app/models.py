"""Database tables: books, series, genres and themes, members and loans."""

from datetime import date, datetime

from sqlalchemy import (
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    exists,
    func,
    select,
    text,
)
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

from app.database import Base


class _Timestamps:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class Series(Base):
    __tablename__ = "series"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    # Lower case with single spaces, so "Wheel of Time" and "Wheel of time" are one series.
    key: Mapped[str] = mapped_column(Text, nullable=False, unique=True)


class Tag(Base):
    """A genre (Fantasy, Mystery) or a theme (Magic, War)."""

    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    slug: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False, index=True)  # "genre" or "theme"


class BookTag(Base):
    __tablename__ = "book_tags"

    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), primary_key=True)
    tag_id: Mapped[int] = mapped_column(ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True, index=True)
    # How many Goodreads readers gave the book this genre or theme.
    weight: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    tag: Mapped[Tag] = relationship(lazy="joined", innerjoin=True)


class Book(_Timestamps, Base):
    __tablename__ = "books"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    original_title: Mapped[str | None] = mapped_column(Text)
    authors: Mapped[str] = mapped_column(Text, nullable=False)
    original_publication_year: Mapped[int | None] = mapped_column(Integer)
    # ISBNs are text, never numbers (week 3/4 rules.md, Rule 1).
    isbn: Mapped[str | None] = mapped_column(String(10), index=True)
    isbn13: Mapped[str | None] = mapped_column(String(13), index=True)
    language_code: Mapped[str | None] = mapped_column(String(10))
    average_rating: Mapped[float | None] = mapped_column(Float)
    ratings_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    image_url: Mapped[str | None] = mapped_column(Text)
    # How many Goodreads readers gave 1 to 5 stars. Goodreads counts these over
    # every edition, so they can add up to more than ratings_count.
    ratings_1: Mapped[int | None] = mapped_column(Integer)
    ratings_2: Mapped[int | None] = mapped_column(Integer)
    ratings_3: Mapped[int | None] = mapped_column(Integer)
    ratings_4: Mapped[int | None] = mapped_column(Integer)
    ratings_5: Mapped[int | None] = mapped_column(Integer)
    # Read from the title, e.g. "(Harry Potter, #1)". See app/series.py.
    series_id: Mapped[int | None] = mapped_column(ForeignKey("series.id", ondelete="SET NULL"), index=True)
    series_position: Mapped[str | None] = mapped_column(String(20))  # as written: "1", "0.5", "1-3"
    series_order: Mapped[float | None] = mapped_column(Float)  # for sorting

    series: Mapped[Series | None] = relationship(lazy="joined")
    # Strongest first. Loaded with every book in one extra query per page.
    book_tags: Mapped[list[BookTag]] = relationship(
        lazy="selectin", order_by=BookTag.weight.desc(), cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def genres(self) -> list[Tag]:
        return [bt.tag for bt in self.book_tags if bt.tag.kind == "genre"]

    @property
    def themes(self) -> list[Tag]:
        return [bt.tag for bt in self.book_tags if bt.tag.kind == "theme"]

    @property
    def ratings_breakdown(self) -> dict | None:
        stars = [self.ratings_1, self.ratings_2, self.ratings_3, self.ratings_4, self.ratings_5]
        if any(s is None for s in stars):
            return None
        total = sum(stars)
        return {
            **{f"stars_{n}": s for n, s in enumerate(stars, 1)},
            "total": total,
            "one_star_share": round(stars[0] / total, 4) if total else None,
        }


class Member(_Timestamps, Base):
    __tablename__ = "members"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    # Stored in lower case, so the same address can't be used twice.
    email: Mapped[str] = mapped_column(String(320), nullable=False, unique=True)
    joined_on: Mapped[date] = mapped_column(Date, nullable=False, server_default=func.current_date())


class Loan(_Timestamps, Base):
    __tablename__ = "loans"
    __table_args__ = (
        # A book can have at most one loan that isn't returned yet.
        Index(
            "loans_one_open_loan_per_book",
            "book_id",
            unique=True,
            postgresql_where=text("returned_on IS NULL"),
            sqlite_where=text("returned_on IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Deleting a book or member also deletes its loans. The API only allows
    # that once every loan is returned, so only finished loans are lost.
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), nullable=False, index=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id", ondelete="CASCADE"), nullable=False, index=True)
    loaned_on: Mapped[date] = mapped_column(Date, nullable=False)
    due_on: Mapped[date] = mapped_column(Date, nullable=False)
    returned_on: Mapped[date | None] = mapped_column(Date, index=True)

    # Loaded with every loan, so responses can include the book and member.
    book: Mapped[Book] = relationship(lazy="joined", innerjoin=True)
    member: Mapped[Member] = relationship(lazy="joined", innerjoin=True)

    @property
    def is_overdue(self) -> bool:
        return self.returned_on is None and self.due_on < date.today()


# Worked out by the database each time a book or member is loaded.
Book.on_loan = column_property(
    exists()
    .where(Loan.book_id == Book.id, Loan.returned_on.is_(None))
    # Always search the whole loans table, even inside a query that already selects loans.
    .correlate_except(Loan)
)
# True for box sets, whose position is a range like "1-7". Series lists put them last.
BOX_SET = func.coalesce(Book.series_position.contains("-"), False)

Member.open_loans = column_property(
    select(func.count(Loan.id))
    .where(Loan.member_id == Member.id, Loan.returned_on.is_(None))
    .correlate_except(Loan)
    .scalar_subquery()
)
