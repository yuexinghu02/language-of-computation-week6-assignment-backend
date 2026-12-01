"""Request and response bodies."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app import isbn as isbn_rules


class _ISBNFields(BaseModel):
    """Cleans and checks the isbn and isbn13 fields."""

    @field_validator("isbn", check_fields=False)
    @classmethod
    def check_isbn10(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = isbn_rules.clean(v)
        if not isbn_rules.is_valid_isbn10(v):
            raise ValueError("not a valid ISBN-10")
        return v

    @field_validator("isbn13", check_fields=False)
    @classmethod
    def check_isbn13(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = isbn_rules.clean(v)
        if not isbn_rules.is_valid_isbn13(v):
            raise ValueError("not a valid ISBN-13")
        return v


class BookCreate(_ISBNFields):
    title: str = Field(min_length=1, examples=["The Hunger Games (The Hunger Games, #1)"])
    original_title: str | None = None
    authors: str = Field(min_length=1, examples=["Suzanne Collins"])
    original_publication_year: int | None = Field(default=None, le=2100)
    isbn: str | None = Field(default=None, examples=["0439023483"])
    isbn13: str | None = Field(default=None, examples=["9780439023481"])
    language_code: str | None = Field(default=None, max_length=10, examples=["eng"])
    average_rating: float | None = Field(default=None, ge=0, le=5)
    ratings_count: int = Field(default=0, ge=0)
    image_url: str | None = None

    @model_validator(mode="after")
    def isbns_agree(self) -> "BookCreate":
        check_isbns_agree(self.isbn, self.isbn13)
        return self


class BookUpdate(_ISBNFields):
    """Every field is optional. Only the fields sent are changed."""

    title: str | None = Field(default=None, min_length=1)
    original_title: str | None = None
    authors: str | None = Field(default=None, min_length=1)
    original_publication_year: int | None = Field(default=None, le=2100)
    isbn: str | None = None
    isbn13: str | None = None
    language_code: str | None = Field(default=None, max_length=10)
    average_rating: float | None = Field(default=None, ge=0, le=5)
    ratings_count: int | None = Field(default=None, ge=0)
    image_url: str | None = None


class TagRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    slug: str = Field(examples=["fantasy"])
    name: str = Field(examples=["Fantasy"])


class SeriesRef(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str = Field(examples=["Harry Potter"])


class RatingsBreakdown(BaseModel):
    """How many Goodreads readers gave 1 to 5 stars."""

    stars_1: int
    stars_2: int
    stars_3: int
    stars_4: int
    stars_5: int
    total: int = Field(description="Goodreads counts these over every edition, so this can be more than ratings_count")
    one_star_share: float | None = Field(description="stars_1 / total, from 0 to 1. High means divisive.")


class BookRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    original_title: str | None
    authors: str
    original_publication_year: int | None
    isbn: str | None
    isbn13: str | None
    language_code: str | None
    average_rating: float | None
    ratings_count: int
    image_url: str | None
    on_loan: bool = Field(description="True while the book is lent out and not yet returned")
    series: SeriesRef | None = Field(description="Read from the title, e.g. (Harry Potter, #1)")
    series_position: str | None = Field(description='Place in the series as written: "1", "0.5", or "1-3" for a box set')
    genres: list[TagRef] = Field(description="Strongest first")
    themes: list[TagRef] = Field(description="Strongest first")
    ratings_breakdown: RatingsBreakdown | None
    created_at: datetime
    updated_at: datetime


class SimilarBook(BookRead):
    score: float = Field(description="Higher is more similar")
    shared: list[TagRef] = Field(description="Genres and themes this book shares with the one you asked about")
    same_author: bool


class _Page(BaseModel):
    total: int = Field(description="How many items match, across all pages")
    limit: int
    offset: int


class BookPage(_Page):
    items: list[BookRead]


# ---------- Genres, themes and series ----------


class TagRead(TagRef):
    kind: str = Field(description='"genre" or "theme"', examples=["genre"])
    book_count: int


class SeriesRead(SeriesRef):
    book_count: int


class SeriesPage(_Page):
    items: list[SeriesRead]


class SeriesBook(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    authors: str
    original_publication_year: int | None
    average_rating: float | None
    image_url: str | None
    series_position: str | None
    on_loan: bool


class SeriesDetail(SeriesRead):
    books: list[SeriesBook] = Field(description='In reading order. Box sets ("#1-7") come last.')


# ---------- Members ----------


class _EmailField(BaseModel):
    @field_validator("email", check_fields=False)
    @classmethod
    def lower_case(cls, v: str | None) -> str | None:
        return v.lower() if v else v


class MemberCreate(_EmailField):
    name: str = Field(min_length=1, max_length=200, examples=["Sample Member 9"])
    email: EmailStr = Field(examples=["sample9@example.com"])
    joined_on: date | None = Field(default=None, description="Defaults to today")


class MemberUpdate(_EmailField):
    """Every field is optional. Only the fields sent are changed."""

    name: str | None = Field(default=None, min_length=1, max_length=200)
    email: EmailStr | None = None
    joined_on: date | None = None


class MemberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    joined_on: date
    open_loans: int = Field(description="How many books the member has out right now")
    created_at: datetime
    updated_at: datetime


class MemberPage(_Page):
    items: list[MemberRead]


# ---------- Loans ----------


class BookSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    authors: str
    image_url: str | None


class MemberSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str


class LoanCreate(BaseModel):
    book_id: int
    member_id: int
    loaned_on: date | None = Field(default=None, description="Defaults to today")
    due_on: date | None = Field(default=None, description="Defaults to 14 days after loaned_on")


class LoanUpdate(BaseModel):
    due_on: date = Field(description="New due date, e.g. to renew a loan")


class LoanReturn(BaseModel):
    returned_on: date | None = Field(default=None, description="Defaults to today")


class LoanRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    book_id: int
    member_id: int
    book: BookSummary
    member: MemberSummary
    loaned_on: date
    due_on: date
    returned_on: date | None
    overdue: bool = Field(
        validation_alias="is_overdue",
        description="True if not returned and the due date has passed",
    )
    created_at: datetime
    updated_at: datetime


class LoanPage(_Page):
    items: list[LoanRead]


def check_isbns_agree(isbn10: str | None, isbn13: str | None) -> None:
    """Rule 4: when a book has both ISBNs, they must be the same book."""
    if isbn10 and isbn13 and isbn_rules.isbn10_to_isbn13(isbn10) != isbn13:
        raise ValueError(
            f"isbn {isbn10} and isbn13 {isbn13} are not the same book "
            f"(isbn {isbn10} would be {isbn_rules.isbn10_to_isbn13(isbn10)})"
        )
