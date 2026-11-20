"""ISBN checks, following Rules 2-5 of the week 4 rules.md."""


def clean(value: str) -> str:
    """Remove hyphens and spaces and upper-case a trailing x (Rule 5)."""
    return value.replace("-", "").replace(" ", "").upper()


def is_valid_isbn10(value: str) -> bool:
    """Rule 2: 9 digits, then a digit or X, weighted sum divisible by 11."""
    if len(value) != 10 or not value[:9].isdigit():
        return False
    if not (value[9].isdigit() or value[9] == "X"):
        return False
    digits = [int(c) for c in value[:9]] + [10 if value[9] == "X" else int(value[9])]
    return sum(d * w for d, w in zip(digits, range(10, 0, -1))) % 11 == 0


def is_valid_isbn13(value: str) -> bool:
    """Rule 3: 13 digits, 978/979 prefix but not 9790, weighted sum divisible by 10."""
    if len(value) != 13 or not value.isdigit():
        return False
    if value[:3] not in ("978", "979") or value.startswith("9790"):
        return False
    return sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(value)) % 10 == 0


def isbn10_to_isbn13(isbn10: str) -> str:
    """Rule 4: put 978 in front of the first 9 digits and work out a new check digit."""
    body = "978" + isbn10[:9]
    total = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(body))
    return body + str((10 - total % 10) % 10)
