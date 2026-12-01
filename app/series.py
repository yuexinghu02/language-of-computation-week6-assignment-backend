"""Reads a book's series from its title.

Goodreads titles end with the series in brackets, for example
"The Hunger Games (The Hunger Games, #1)" or "Mort (Discworld, #4; Death, #1)".
When a book is in more than one series, the first one is used.
"""

import re
from typing import NamedTuple

# "(Name, #3)", "(Name #3)", "(Name, #0.5)" or "(Name, #1-3)" at the end of the title.
# Anything after the first number is ignored: "(A Song of Ice and Fire, #3: Part 2 of 2)",
# "(Dark-Hunter #5, Were-Hunter #1)".
_SERIES = re.compile(r"\(([^()]*?)\)\s*$")
_FIRST = re.compile(r"^\s*(?P<name>[^#]+?),?\s*#\s*(?P<label>\d+(?:\.\d+)?(?:\s*-\s*\d+(?:\.\d+)?)?)")


class SeriesInfo(NamedTuple):
    name: str
    position: str  # as written, e.g. "1", "0.5" or "1-3" for a box set
    order: float  # for sorting: the first number in position


def parse_series(title: str) -> SeriesInfo | None:
    found = _SERIES.search(title or "")
    if not found:
        return None
    first = found.group(1).split(";")[0]
    match = _FIRST.match(first)
    if not match:
        return None
    name = match.group("name").strip()
    position = re.sub(r"\s+", "", match.group("label"))
    if not name:
        return None
    return SeriesInfo(name, position, float(position.split("-")[0]))


def series_key(name: str) -> str:
    """Series names that differ only in capitals or spaces are the same series."""
    return " ".join(name.lower().split())


def assign_series(db, book) -> None:
    """Sets a book's series from its title, adding the series if it's new."""
    from sqlalchemy import select

    from app.models import Series

    info = parse_series(book.title)
    if info is None:
        book.series, book.series_position, book.series_order = None, None, None
        return
    series = db.scalar(select(Series).where(Series.key == series_key(info.name)))
    if series is None:
        series = Series(name=info.name, key=series_key(info.name))
        db.add(series)
    book.series, book.series_position, book.series_order = series, info.position, info.order
