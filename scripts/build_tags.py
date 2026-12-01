"""Builds data/tags.csv and data/book_tags.csv from the goodbooks-10k reader tags.

You only need this to rebuild those two files. The API and the seed script
use the finished CSVs in data/, which are in the repo.

Where the data comes from: the public goodbooks-10k dataset
(https://github.com/zygmuntz/goodbooks-10k) has the tags Goodreads readers put
on the same 10,000 books. Download its tags.csv and book_tags.csv into one
folder, then run from the project folder:

    python -m scripts.build_tags <folder with the two files> <path to week 4 books.db>

The week 4 database links each of our book ids to its Goodreads id.

Reader tags are messy: most are shelves like "to-read" or "owned", and many
genres are spelled several ways ("sci-fi", "scifi", "sf"). So only the tags
listed in GENRES and THEMES below are used, each folded into one clean name.
A book gets a genre or theme only when enough readers agree (see keep()).
"""

import csv
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"

# Clean name -> the reader tags that count towards it.
GENRES = {
    "Fantasy": ["fantasy", "high-fantasy", "epic-fantasy", "urban-fantasy", "dark-fantasy", "ya-fantasy", "young-adult-fantasy"],
    "Science fiction": ["science-fiction", "sci-fi", "scifi", "sf", "space-opera"],
    "Mystery": ["mystery", "mysteries", "detective", "murder-mystery", "mystery-thriller", "mystery-suspense", "mystery-crime", "crime-mystery"],
    "Thriller": ["thriller", "thrillers", "suspense", "suspense-thriller", "crime-thriller", "espionage"],
    "Crime": ["crime", "crime-fiction"],
    "Horror": ["horror"],
    "Romance": ["romance", "contemporary-romance", "historical-romance", "paranormal-romance", "romantic-suspense", "ya-romance", "adult-romance", "romance-contemporary", "romance-paranormal"],
    "Historical fiction": ["historical-fiction", "historical"],
    "Classics": ["classics", "classic", "classic-literature", "classic-fiction", "classic-lit", "modern-classics"],
    "Literary fiction": ["literary-fiction", "literature", "literary"],
    "Contemporary": ["contemporary", "contemporary-fiction", "realistic-fiction"],
    "Young adult": ["young-adult", "ya", "teen", "ya-fiction", "young-adult-fiction", "teen-fiction"],
    "Children's": ["childrens", "children", "children-s", "kids", "children-s-books", "childrens-books", "picture-books", "juvenile", "chapter-books"],
    "Middle grade": ["middle-grade"],
    "Adventure": ["adventure", "action-adventure", "action"],
    "Paranormal": ["paranormal", "supernatural"],
    "Humor": ["humor", "humour", "funny", "comedy", "humorous", "satire"],
    "Chick lit": ["chick-lit", "chicklit"],
    "Magical realism": ["magical-realism"],
    "Graphic novels": ["graphic-novels", "graphic-novel", "comics", "comic", "comics-graphic-novels", "graphic-novels-comics", "comic-books"],
    "Short stories": ["short-stories", "short-story"],
    "Poetry": ["poetry"],
    "Nonfiction": ["non-fiction", "nonfiction"],
    "Biography and memoir": ["biography", "memoir", "memoirs", "autobiography", "biographies", "biography-memoir", "memoir-biography"],
    "History": ["history", "american-history"],
    "Science": ["science"],
    "Philosophy": ["philosophy"],
    "Psychology": ["psychology"],
    "Religion and spirituality": ["religion", "christian", "christianity", "spiritual", "spirituality", "faith"],
    "Self-help": ["self-help", "self-improvement", "personal-development"],
    "Business": ["business"],
    "Politics": ["politics", "political"],
}

THEMES = {
    "Magic": ["magic", "witches"],
    "Dystopia": ["dystopian", "dystopia", "post-apocalyptic", "apocalyptic"],
    "Coming of age": ["coming-of-age"],
    "War": ["war", "military", "wwii"],
    "Vampires": ["vampires", "vampire", "vamps"],
    "Shapeshifters": ["werewolves", "shapeshifters", "shifters"],
    "Dragons": ["dragons"],
    "Fae and fairies": ["fae", "fairies"],
    "Angels and demons": ["angels", "demons"],
    "Ghosts": ["ghosts"],
    "Myths and fairy tales": ["mythology", "fairy-tales"],
    "Time travel": ["time-travel"],
    "Space": ["space"],
    "Survival": ["survival"],
    "Friendship": ["friendship"],
    "Family": ["family"],
    "Love triangle": ["love-triangle"],
    "School and college": ["high-school", "college"],
    "Death and grief": ["death"],
    "LGBTQ+": ["lgbt", "lgbtq"],
    "Feminism": ["feminism"],
    "Gothic": ["gothic"],
}

MAX_GENRES = 5
MAX_THEMES = 5


def slug(name: str) -> str:
    out = "".join(c if c.isalnum() else "-" for c in name.lower().replace("'", "").replace("+", ""))
    return "-".join(part for part in out.split("-") if part)


def keep(weight: int, top: int) -> bool:
    """A genre or theme counts when at least 25 readers, and at least 1% as
    many readers as used the book's most popular tag, chose it."""
    return weight >= 25 and weight >= top * 0.01


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    raw, books_db = Path(sys.argv[1]), Path(sys.argv[2])

    lookup = {}  # reader tag -> (clean name, kind)
    for kind, table in (("genre", GENRES), ("theme", THEMES)):
        for name, tags in table.items():
            for tag in tags:
                lookup[tag] = (name, kind)

    with open(raw / "tags.csv", encoding="utf-8", newline="") as f:
        tag_names = {row["tag_id"]: row["tag_name"] for row in csv.DictReader(f)}

    # Our book ids are week 4's book_key. (Its book_id column repeats for the
    # 14 test books week 4 added, so it can't be used.)
    with sqlite3.connect(books_db) as db:
        our_id = {}
        for goodreads, book_key in db.execute("SELECT goodreads_book_id, book_key FROM books ORDER BY book_key"):
            our_id.setdefault(int(float(goodreads)), int(float(book_key)))

    weights = defaultdict(lambda: defaultdict(int))  # book id -> clean name -> readers
    top = defaultdict(int)  # book id -> readers on its most popular tag
    with open(raw / "book_tags.csv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            book = our_id.get(int(row["goodreads_book_id"]))
            if book is None:
                continue
            readers = max(int(row["count"]), 0)
            top[book] = max(top[book], readers)
            match = lookup.get(tag_names[row["tag_id"]])
            if match:
                weights[book][match] += readers

    links = []
    for book in sorted(weights):
        for kind, limit in (("genre", MAX_GENRES), ("theme", MAX_THEMES)):
            chosen = [(w, name) for (name, k), w in weights[book].items() if k == kind and keep(w, top[book])]
            for w, name in sorted(chosen, reverse=True)[:limit]:
                links.append((book, slug(name), w))

    with open(DATA / "tags.csv", "w", encoding="utf-8", newline="") as f:
        out = csv.writer(f)
        out.writerow(["slug", "name", "kind"])
        for kind, table in (("genre", GENRES), ("theme", THEMES)):
            for name in table:
                out.writerow([slug(name), name, kind])

    with open(DATA / "book_tags.csv", "w", encoding="utf-8", newline="") as f:
        out = csv.writer(f)
        out.writerow(["book_id", "tag", "weight"])
        out.writerows(links)

    tagged = len({book for book, _, _ in links})
    print(f"Wrote {len(links)} genre and theme links for {tagged} books.")


if __name__ == "__main__":
    main()
