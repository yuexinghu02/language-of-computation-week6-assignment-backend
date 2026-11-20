"""Request and response bodies."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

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
    created_at: datetime
    updated_at: datetime


class BookPage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[BookRead]


def check_isbns_agree(isbn10: str | None, isbn13: str | None) -> None:
    """Rule 4: when a book has both ISBNs, they must be the same book."""
    if isbn10 and isbn13 and isbn_rules.isbn10_to_isbn13(isbn10) != isbn13:
        raise ValueError(
            f"isbn {isbn10} and isbn13 {isbn13} are not the same book "
            f"(isbn {isbn10} would be {isbn_rules.isbn10_to_isbn13(isbn10)})"
        )
