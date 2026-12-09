# Week 6 Assignment: Library API

This is my Module 6 assignment for MSAI-5523: the backend for our team's small library application.

It's a REST API for **books**, **members** and **loans**, written in Python with FastAPI. The books are the 10,014 I cleaned in weeks 3 and 4. The data lives in PostgreSQL, which runs in Docker through `docker-compose.yml`.

Since version 2.1, books also have **series** (read from titles like "(Harry Potter, #1)"), **genres and themes** (from Goodreads reader tags), a **1 to 5 star breakdown**, and **similar books**. See [What's new in 2.1](#whats-new-in-21).

The assignment came with no member data, so the database starts with 8 **clearly fake sample members**, "Sample Member 1" to "Sample Member 8" with `@example.com` email addresses. It also has 11 sample loans: some returned, some out and some overdue. They're there so the frontend has something to show, and they can be changed or deleted like any other data.

**Frontend teammates:** open this folder in Claude Code and ask it to "run the backend on localhost by following README.md". The next section is written for Claude, but you can follow it yourself too.

---

## Running the backend on localhost (instructions for Claude)

You're setting this backend up on a frontend developer's Mac or Windows computer, so their frontend can call it at `http://localhost:8000`. Follow the steps in order. Each step says how to check it worked.

### Ground rules

- Run every command from this folder (the one with `docker-compose.yml`).
- **Ask the user before installing anything** (Docker Desktop, Python, Homebrew) or changing system settings. Installing Docker Desktop means accepting Docker's license, and on Windows it needs administrator rights and a restart. The user has to do those parts themselves; give them the exact commands.
- Never run `docker compose down -v` or `python -m scripts.seed --reset` without asking. Both delete the books, members and loans in the database, including any the user added.
- Don't commit `.env`. Git already ignores it.
- Start the API as a background process so it keeps running while you and the user carry on.

### Commands that differ between Mac and Windows

Wherever a step shows `PY`, use the Python inside the project's virtual environment:

| | Mac (zsh or bash) | Windows (PowerShell or Git Bash) |
| --- | --- | --- |
| System Python, to create the venv | `python3` | `py -3`, or `python` if `py` isn't found |
| `PY` (the venv's Python) | `.venv/bin/python` | `.venv/Scripts/python` |
| Calling a URL | `curl` | `curl.exe` in PowerShell (plain `curl` there is a different command); `curl` in Git Bash |

In Windows Command Prompt, write `.venv\Scripts\python` with backslashes. All the other commands below work the same in every shell.

### Step 1: Check the prerequisites

Run:

```
git --version
docker version
```

Also check Python with `python3 --version` on a Mac, or `py -3 --version` (or `python --version`) on Windows.

You need:

- **Python 3.12 or newer.** If it's missing, ask the user to install it from https://www.python.org/downloads/ (or `brew install python` on a Mac). On Windows, if `python` opens the Microsoft Store, Python isn't really installed yet.
- **Docker Desktop with its engine running.** `docker version` must print both a `Client:` section and a `Server:` section.

If `docker version` doesn't work:

| What you see | What it means and what to do |
| --- | --- |
| `docker: command not found` (Mac) or `'docker' is not recognized` (Windows) | Docker Desktop isn't installed. Ask the user to install it from https://www.docker.com/products/docker-desktop/. On a Mac they can also run `brew install --cask docker`. On Windows they can run `winget install -e --id Docker.DockerDesktop`, but first see the WSL row below. |
| Windows: Docker is installed but `docker` isn't found | The terminal was opened before Docker was installed. Ask the user to open a new terminal, or add `C:\Program Files\Docker\Docker\resources\bin` to `PATH` for this session. |
| `Cannot connect to the Docker daemon`, `error during connect`, `The system cannot find the file specified`, or a `500 Internal Server Error` for the `dockerDesktopLinuxEngine` pipe | Docker Desktop isn't running or is still starting. Ask the user to open Docker Desktop and wait until it says the engine is running, then try again. |
| Windows: Docker Desktop says WSL is missing, or virtualization isn't enabled | Docker on Windows needs WSL 2. Ask the user to open **Terminal (Admin)**, run `wsl --install --no-distribution`, and restart Windows. If `Enable-WindowsOptionalFeature` says "requires elevation", the terminal wasn't opened as administrator. |

### Step 2: Create the settings file

```
cp .env.example .env
```

`cp` works in zsh, bash and PowerShell. In Command Prompt, use `copy .env.example .env`. If `.env` already exists, keep it.

Next, check that port 5432 is free. Another PostgreSQL install (Postgres.app, Homebrew or the Windows installer) may already be using it.

- Mac: `lsof -nP -iTCP:5432 -sTCP:LISTEN`
- Windows (PowerShell): `Get-NetTCPConnection -LocalPort 5432 -State Listen`

If either one prints a process that isn't Docker, change `POSTGRES_PORT=5432` to `POSTGRES_PORT=5433` in `.env`. Both Docker and the API read this setting.

### Step 3: Start PostgreSQL in Docker

```
docker compose up -d --wait
docker compose ps
```

The first run downloads the `postgres:17-alpine` image (about 110 MB). `docker compose ps` should show `week6-books-db` as `Up ... (healthy)`.

- `container name "/week6-books-db" is already in use`: another copy of this project already made the container. Ask the user before removing it with `docker rm -f week6-books-db`. The books are in the `pgdata` volume and aren't deleted.
- `port is already allocated`, `address already in use` or `ports are not available`: first wait about 10 seconds and run `docker compose up -d --wait` again. When Docker re-creates the container, the old one sometimes holds the port for a few seconds. If it still fails, something else uses the port: go back to Step 2 and change `POSTGRES_PORT`.

The database only accepts connections from this computer (`127.0.0.1`). The user is `books`, the password is `books` and the database is `books`, unless `.env` says otherwise.

### Step 4: Install the Python packages

Create the virtual environment once, using the system Python from the table above:

```
python3 -m venv .venv
```

On Windows, use `py -3 -m venv .venv` instead. Then install the packages, using the venv's Python:

```
PY -m pip install -r requirements.txt
```

To check it worked, run `PY -c "import fastapi, sqlalchemy, pg8000; print('ok')"`. It should print `ok`.

**Windows only:** if that prints `DLL load failed while importing _row_cy: An Application Control policy has blocked this file`, Smart App Control has blocked SQLAlchemy's compiled speedups. Reinstall SQLAlchemy as pure Python:

- PowerShell: `$env:DISABLE_SQLALCHEMY_CEXT=1; .venv/Scripts/python -m pip install --force-reinstall --no-deps --no-binary sqlalchemy sqlalchemy`
- Git Bash: `DISABLE_SQLALCHEMY_CEXT=1 .venv/Scripts/python -m pip install --force-reinstall --no-deps --no-binary sqlalchemy sqlalchemy`

Then run the check again.

If it prints the same `An Application Control policy has blocked this file` error for any **other** file, such as `_pydantic_core`, there is no pure-Python version to switch to. Skip to "Running the API in Docker instead" below. Don't turn off Smart App Control for the user: once it is off, Windows can't turn it back on without a reset.

### Step 5: Load the books and sample data

```
PY -m scripts.seed
```

This creates the tables and prints:

```
Loaded 10014 books.
Found 1685 series covering 4438 books.
Loaded 54 genres and themes, with 34433 links to books.
Added 8 sample members and 11 sample loans.
```

It takes up to a few minutes on PostgreSQL. It only adds what's missing, so it's safe to run again. If it prints `Books are already loaded.`, `Series are already loaded.`, `Genres and themes are already loaded.` or `no sample members or loans were added`, that data is already there and you can carry on. To load the books without the sample members and loans, add `--no-samples`.

A database set up before version 2.1 gets the new columns, star counts, series, genres and themes added, and prints `Added star counts to 10014 books.`. Its members and loans are left alone.

If it fails with `Connection refused`, PostgreSQL isn't running (go back to Step 3), or `.env` has a different `POSTGRES_PORT` from the one the container was started with. In that case, run `docker compose up -d --wait` again.

### Step 6: Start the API

Run this as a **background** process:

```
PY -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

If the user is also editing the backend, add `--reload` so it restarts when the code changes. If port 8000 is taken (`address already in use` or `error while attempting to bind`), use `--port 8001` and tell the user the new URL.

### Step 7: Check it works

Use `curl.exe` instead of `curl` in Windows PowerShell:

```
curl -s http://localhost:8000/health
curl -s "http://localhost:8000/books?limit=1"
curl -s "http://localhost:8000/loans?status=overdue&limit=1"
```

The first command should print `{"status":"ok","database":"ok"}`. The second should print JSON that starts with `{"total":10014,`. The third should start with `{"total":3,`. Sample loans are dated from the day the seed ran, so this number can grow as more of them pass their due date.

### Step 8: Tell the user

Tell the user:

- The API is at `http://localhost:8000`. Interactive docs, where you can try every endpoint, are at `http://localhost:8000/docs`.
- The frontend should use `http://localhost:8000` as its API base URL, for example `VITE_API_URL=http://localhost:8000` in a Vite project's `.env`.
- Browser requests from any `localhost` or `127.0.0.1` port are already allowed (CORS), so a frontend on port 5173, 3000 or any other port works without changes.

Two less common cases:

- If the frontend is opened from another address (a LAN IP, for example), set `CORS_ORIGIN_REGEX` in `.env` to match it, then restart the API.
- If a Node-based dev proxy or server-side code gets `ECONNREFUSED ::1:8000`, use `http://127.0.0.1:8000` instead of `localhost`.

### Stopping, restarting and updating

- **Stop the API:** stop the background process. If you lost track of it, find the process listening on port 8000: `lsof -nP -iTCP:8000 -sTCP:LISTEN` on a Mac, or `Get-NetTCPConnection -LocalPort 8000 -State Listen` in PowerShell. Then stop it.
- **Stop PostgreSQL:** `docker compose stop`. The data is kept.
- **Start everything again later:** make sure Docker Desktop is running, then `docker compose up -d --wait`, then Step 6. You don't need to repeat Steps 4 and 5.
- **After `git pull`** (the backend owner says an endpoint changed): make sure PostgreSQL is running, run `PY -m pip install -r requirements.txt` and `PY -m scripts.seed` again, then restart the API. The seed and the API add any missing tables and columns, and the seed fills in any missing data. Neither deletes or changes data the user added.
- **Put the original books and sample data back:** `PY -m scripts.seed --reset`. It deletes all books, series, genres, members and loans first, so ask first.

### Running the API in Docker instead

Use this when the API can't run directly on the computer: most often on Windows, when Smart App Control blocks a Python package with `An Application Control policy has blocked this file` (Step 4), even if it worked before. It also skips installing Python altogether. The API then runs in Linux inside Docker, next to the database, and is still at `http://localhost:8000`, so frontends need no changes.

Do Steps 1 to 3 as usual, then skip Steps 4 to 6 and run:

```
docker compose --profile api up -d --build --wait
docker compose --profile api run --rm api python -m scripts.seed
```

The first command builds the API image (about 2 minutes the first time, as it downloads `python:3.14-slim` and the packages) and waits until `/health` answers. `docker compose --profile api ps` should show `week6-books-api` as `Up ... (healthy)`. The second loads the data, exactly like Step 5. Then carry on with Step 7.

- If the API was already running on port 8000 directly on the computer, stop it first.
- To use a different port, set `API_PORT=8001` in `.env` and tell the user the new URL.
- `--reload` isn't used here. After changing the backend's code, or after `git pull`, run the first command again to rebuild, then the seed.
- **Stop:** `docker compose --profile api stop`. **Start again later:** `docker compose --profile api up -d --wait`. Both containers also restart on their own when Docker Desktop starts.

---

## What's new in 2.1

For frontend teammates. Everything here was **added**. No existing endpoint or field changed, so a frontend built for 2.0 keeps working. After `git pull`, follow "After `git pull`" above.

| What | Where | Ideas for a screen |
| --- | --- | --- |
| Genres and themes | `GET /tags`, `GET /tags/{slug}`, `GET /books?tag=fantasy`, `genres` and `themes` on every book | Browse by genre, combine a genre and a theme (`?tag=fantasy&tag=dragons`) |
| Series | `GET /series`, `GET /series/{id}`, `GET /books/{id}/next-in-series`, `series` and `series_position` on every book | A series page in reading order, "Next in the series" on a book |
| Star breakdown | `ratings_breakdown` on every book, `GET /books?sort=divisive&descending=true` | A 1 to 5 star bar chart, a "love it or hate it" list |
| Similar books | `GET /books/{id}/similar` | "If you liked this, try…" |

## API reference

All requests and responses are JSON. Dates look like `"2026-11-30"`. The live docs at `/docs`, and `/openapi.json`, describe the same endpoints and let you try each one.

| Method | Path | What it does | Success |
| --- | --- | --- | --- |
| `GET` | `/health` | Checks that the API can reach the database | `200` |
| **Books** | | | |
| `GET` | `/books` | Lists books, with search, filters, sorting and paging | `200`, a page |
| `GET` | `/books/{id}` | Gets one book | `200`, a book |
| `GET` | `/books/isbn/{isbn}` | Finds books by ISBN-10 or ISBN-13. Hyphens are fine, and an ISBN-10 also finds a book stored with only its ISBN-13. | `200`, a list of books |
| `POST` | `/books` | Adds a book. `title` and `authors` are required. | `201`, the new book |
| `PATCH` | `/books/{id}` | Changes only the fields you send. Send `null` to clear an optional field. | `200`, the updated book |
| `DELETE` | `/books/{id}` | Deletes a book and its returned loans. Refused (`409`) while the book is on loan. | `204`, no body |
| `GET` | `/books/{id}/similar` | Books with the most genres and themes in common, plus a bonus for the same author. Takes `limit` (1 to 50, default 10). | `200`, a list of similar books |
| `GET` | `/books/{id}/next-in-series` | The next book in the same series. `404` if the book isn't in a series or is the last one. | `200`, a book |
| **Series** | | | |
| `GET` | `/series` | Lists series, with search, sorting and paging | `200`, a page |
| `GET` | `/series/{id}` | Gets a series with its books in reading order | `200`, a series |
| **Genres and themes** | | | |
| `GET` | `/tags` | Lists every genre and theme with how many books have it, most books first. Add `?kind=genre` or `?kind=theme` for one kind. | `200`, a list |
| `GET` | `/tags/{slug}` | Gets one genre or theme, e.g. `/tags/fantasy` | `200`, a genre or theme |
| **Members** | | | |
| `GET` | `/members` | Lists members, with search, sorting and paging | `200`, a page |
| `GET` | `/members/{id}` | Gets one member | `200`, a member |
| `POST` | `/members` | Adds a member. `name` and `email` are required. | `201`, the new member |
| `PATCH` | `/members/{id}` | Changes only the fields you send | `200`, the updated member |
| `DELETE` | `/members/{id}` | Deletes a member and their returned loans. Refused (`409`) while they have books out. | `204`, no body |
| **Loans** | | | |
| `GET` | `/loans` | Lists loans, newest first, filtered by status, member or book | `200`, a page |
| `GET` | `/loans/{id}` | Gets one loan | `200`, a loan |
| `POST` | `/loans` | Lends a book to a member. Refused (`409`) if the book is already on loan. | `201`, the new loan |
| `PATCH` | `/loans/{id}` | Changes the due date, e.g. to renew. Only for loans not yet returned. | `200`, the updated loan |
| `POST` | `/loans/{id}/return` | Marks the loan as returned. The body is optional. | `200`, the updated loan |
| `DELETE` | `/loans/{id}` | Deletes a loan entered by mistake. To finish a loan, return it instead. | `204`, no body |

Every list (`GET /books`, `/series`, `/members`, `/loans`) returns a page:

```json
{ "total": 10014, "limit": 20, "offset": 0, "items": [ /* books, members or loans */ ] }
```

`total` counts everything that matches the filters, not just this page. Every list takes `limit` (1 to 100, default 20) and `offset` (how many to skip).

### A book

```json
{
  "id": 1,
  "title": "The Hunger Games (The Hunger Games, #1)",
  "original_title": "The Hunger Games",
  "authors": "Suzanne Collins",
  "original_publication_year": 2008,
  "isbn": "0439023483",
  "isbn13": "9780439023481",
  "language_code": "eng",
  "average_rating": 4.34,
  "ratings_count": 4780653,
  "image_url": "https://images.gr-assets.com/books/1447303603m/2767052.jpg",
  "on_loan": false,
  "series": { "id": 1, "name": "The Hunger Games" },
  "series_position": "1",
  "genres": [
    { "slug": "young-adult", "name": "Young adult" },
    { "slug": "science-fiction", "name": "Science fiction" },
    { "slug": "fantasy", "name": "Fantasy" }
  ],
  "themes": [
    { "slug": "dystopia", "name": "Dystopia" },
    { "slug": "survival", "name": "Survival" }
  ],
  "ratings_breakdown": {
    "stars_1": 66715, "stars_2": 127936, "stars_3": 560092, "stars_4": 1481305, "stars_5": 2706317,
    "total": 4942365, "one_star_share": 0.0135
  },
  "created_at": "2026-11-20T00:20:11.512345Z",
  "updated_at": "2026-11-20T00:20:11.512345Z"
}
```

(Shortened: this book has 5 genres.)

Every field except `id`, `title`, `authors`, `ratings_count`, `on_loan`, `genres`, `themes`, `created_at` and `updated_at` can be `null`. `authors` is one string, with several authors separated by commas. `original_publication_year` can be negative for very old works. `on_loan` is worked out by the API and can't be sent; it changes when the book is lent or returned.

The new fields are worked out by the API and can't be sent:

- **`series` and `series_position`** are read from the title, so changing the title changes them. `series_position` is text as written: `"1"`, `"1.5"` for a novella between books, or `"1-7"` for a box set. A book in two series ("(Discworld, #4; Death, #1)") uses the first. `null` when the title names no series.
- **`genres` and `themes`** come from the tags Goodreads readers gave the book, strongest first, at most 5 of each. Books added through the API have none. 448 of the 10,014 books have none either, because readers didn't agree on any.
- **`ratings_breakdown`** is how many readers gave 1 to 5 stars. Goodreads counted these over every edition, so `total` can be bigger than `ratings_count`. `one_star_share` is `stars_1 / total`; a high value means a divisive book. `null` for books added through the API.

`GET /books` filters, all optional:

| Parameter | Example | What it does |
| --- | --- | --- |
| `q` | `hunger` | Searches the title and original title, ignoring case |
| `author` | `rowling` | Searches the authors, ignoring case |
| `language` | `eng` | Exact language code |
| `min_rating` | `4.2` | Lowest average rating, from 0 to 5 |
| `year_from`, `year_to` | `1990`, `1999` | Range of original publication years |
| `available` | `true` | `true`: only books on the shelf. `false`: only books on loan. |
| `tag` | `fantasy` | Only books with this genre or theme. Repeat it to need all of them: `?tag=fantasy&tag=dragons`. An unknown slug gets `422`. |
| `series_id` | `12` | Only books in this series |
| `min_ratings_count` | `50000` | Only books with at least this many ratings. Useful with `sort=divisive`, to skip books few people read. |
| `sort` | `rating` | `id`, `title`, `rating`, `ratings_count`, `year`, `divisive` (share of 1-star ratings) or `series_order` (place in its series). Default `id`. |
| `descending` | `true` | Sorts from highest to lowest |

Examples:

- `GET /books?author=rowling&available=true&sort=rating&descending=true&limit=5`
- Top fantasy with dragons: `GET /books?tag=fantasy&tag=dragons&sort=rating&descending=true`
- Love it or hate it: `GET /books?min_ratings_count=50000&sort=divisive&descending=true`

### A series

`GET /series` returns a page of `{ "id": 2, "name": "Harry Potter", "book_count": 13 }`. Filters, all optional:

| Parameter | Example | What it does |
| --- | --- | --- |
| `q` | `potter` | Searches the series name, ignoring case |
| `min_books` | `5` | Only series with at least this many books. Default 1. |
| `sort` | `book_count` | `id`, `name` or `book_count`. Default `id`. |
| `descending` | `true` | Sorts from highest to lowest |

`GET /series/{id}` adds the books in reading order:

```json
{
  "id": 2, "name": "Harry Potter", "book_count": 13,
  "books": [
    { "id": 2, "title": "Harry Potter and the Sorcerer's Stone (Harry Potter, #1)", "authors": "J.K. Rowling, Mary GrandPré",
      "original_publication_year": 1997, "average_rating": 4.44, "image_url": "https://...", "series_position": "1", "on_loan": true }
  ]
}
```

Box sets (positions like `"1-7"`) come after the single books, and `next-in-series` skips them. A series can list two editions of the same book with the same position.

### A genre or theme

`GET /tags` returns a list (not a page) of `{ "slug": "fantasy", "name": "Fantasy", "kind": "genre", "book_count": 2802 }`. There are 32 genres and 22 themes. Use the `slug` with `GET /books?tag=` and show the `name`.

### Similar books

`GET /books/{id}/similar` returns a list of books, each with three extra fields:

- `score`: higher is more similar. It's the share of genres and themes the two books have in common (0 to 1), plus 0.3 when the first author is the same.
- `shared`: the genres and themes they have in common, e.g. to show "Also fantasy and dragons".
- `same_author`: `true` when the first author is the same.

Other books in the same series are left out, since they would always come first. Use `GET /series/{id}` or `next-in-series` for those. A book with no genres, themes or other books by its author gets an empty list.

### A member

```json
{
  "id": 1,
  "name": "Sample Member 1",
  "email": "sample1@example.com",
  "joined_on": "2026-04-27",
  "open_loans": 2,
  "created_at": "2026-11-30T15:02:41.118204Z",
  "updated_at": "2026-11-30T15:02:41.118204Z"
}
```

When adding a member, send `name` and `email`. `joined_on` is optional and defaults to today. Emails are stored in lower case and must be unique: a second member with the same email gets `409`. `open_loans` is how many books the member has out right now; the API works it out.

`GET /members` filters, all optional:

| Parameter | Example | What it does |
| --- | --- | --- |
| `q` | `sample` | Searches the name and email, ignoring case |
| `has_open_loans` | `true` | `true`: only members with books out. `false`: only members with none. |
| `sort` | `name` | `id`, `name` or `joined_on`. Default `id`. |
| `descending` | `true` | Sorts from highest to lowest |

### A loan

```json
{
  "id": 3,
  "book_id": 3,
  "member_id": 1,
  "book": { "id": 3, "title": "Twilight (Twilight, #1)", "authors": "Stephenie Meyer", "image_url": "https://..." },
  "member": { "id": 1, "name": "Sample Member 1", "email": "sample1@example.com" },
  "loaned_on": "2026-10-31",
  "due_on": "2026-11-14",
  "returned_on": null,
  "overdue": true,
  "created_at": "2026-11-30T15:02:41.118204Z",
  "updated_at": "2026-11-30T15:02:41.118204Z"
}
```

Each loan includes a short summary of its book and member, so a loans screen doesn't need extra requests. `overdue` is `true` when the loan isn't returned and `due_on` has passed.

- **Lend a book:** `POST /loans` with `{"book_id": 3, "member_id": 1}`. `loaned_on` defaults to today, and `due_on` to 14 days later. Both can be sent, but `loaned_on` can't be in the future and `due_on` can't be before it.
- **Renew:** `PATCH /loans/{id}` with `{"due_on": "2026-12-20"}`.
- **Return:** `POST /loans/{id}/return` with no body, or with `{"returned_on": "2026-11-29"}` to set an earlier date. It can't be in the future or before `loaned_on`.

`GET /loans` filters, all optional:

| Parameter | Example | What it does |
| --- | --- | --- |
| `status` | `overdue` | `all` (default), `open` (not returned), `overdue` (not returned and past due) or `returned` |
| `member_id` | `1` | Only this member's loans. Use it for a member's page. |
| `book_id` | `3` | Only this book's loans. Use it for a book's history. |

Example: `GET /loans?member_id=1&status=open`

### Library rules

- A book can only be on one loan at a time. Lending a book that's out gets `409`, with the current loan's id and due date in the message.
- A loan that's already returned can't be returned again or renewed (`409`).
- A book on loan, or a member with books out, can't be deleted (`409`). Once everything is returned, deleting them also deletes their returned loans.

### Errors

Every error has a `detail`:

- `404`: the book, series, genre, member or loan doesn't exist, e.g. `{"detail": "Member 99 not found"}`.
- `409`: the request breaks a library rule, e.g. `{"detail": "Book 3 is already on loan (loan 3, due 2026-11-14)"}`. Show `detail` to the user as it is.
- `422`: the request was invalid. `detail` is either a string, or a list of problems like `[{"loc": ["body", "isbn"], "msg": "Value error, not a valid ISBN-10", ...}]`. To show the user a message, use `msg` from each item, or `detail` itself when it's a string.

### ISBN checks

When a book is added or changed, the API applies my week 4 ISBN rules:

- Hyphens and spaces are removed, and a lowercase `x` becomes `X` (Rule 5).
- An ISBN-10 must have a correct check digit (Rule 2).
- An ISBN-13 must start with `978` or `979`, must not start with `9790`, and must have a correct check digit (Rule 3).
- If a book has both, they must be the same book (Rule 4).

---

## Running the tests

```
PY -m pytest
```

All 65 tests should pass, in under a minute. They use a throwaway SQLite file, so they don't need Docker and never touch the data in PostgreSQL.

To run them against PostgreSQL instead, create an empty test database once:

```
docker compose exec db psql -U books -d books -c "create database books_test"
```

Then set `TEST_DATABASE_URL=postgresql+pg8000://books:books@localhost:5432/books_test` and run pytest. Never point `TEST_DATABASE_URL` at the `books` database: each test deletes and re-creates the tables.

## What's in this folder

| Path | What it is |
| --- | --- |
| `app/main.py` | Starts the API, with the health check and CORS settings |
| `app/routers/books.py`, `series.py`, `tags.py`, `members.py`, `loans.py` | The endpoints for each part, and the library rules |
| `app/models.py` | The `books`, `series`, `tags`, `book_tags`, `members` and `loans` tables |
| `app/schemas.py` | What the API accepts and returns, and the ISBN checks on input |
| `app/isbn.py` | ISBN-10 and ISBN-13 checks, following Rules 2 to 5 of my week 4 `rules.md` |
| `app/series.py` | Reads a book's series and place in it from its title |
| `app/upgrade.py` | Adds missing tables and columns to a database made by an older version |
| `app/config.py`, `app/database.py` | Settings (read from `.env`) and the database connection |
| `scripts/seed.py` | Loads the books, series, genres and themes, and the sample members and loans |
| `scripts/build_tags.py` | Rebuilds the two tag files below from the Goodreads data. Only needed to change the genre and theme lists. |
| `data/books.csv` | The 10,014 books from week 4's `books.db`, with their 1 to 5 star counts. ISBNs week 4 rejected are left empty. |
| `data/tags.csv`, `data/book_tags.csv` | The 32 genres and 22 themes, and which books have them |
| `tests/` | Pytest tests for the API |
| `docker-compose.yml` | Runs PostgreSQL 17 in Docker, and optionally the API (`--profile api`) |
| `Dockerfile`, `.dockerignore` | Builds the API's Docker image, for "Running the API in Docker instead" |
| `.env.example` | Database name, user, password, port and CORS setting |

## Notes

- The API uses the `pg8000` PostgreSQL driver. It's pure Python, so it installs on every Mac and Windows computer. The more common `psycopg` has no prebuilt version for Windows on ARM.
- By default `docker-compose.yml` only runs the database. The API runs directly on the computer, so `--reload` picks up code changes straight away. The `api` profile runs the API in Docker too, for computers where that doesn't work.
- Genres and themes come from the reader tags in the public [goodbooks-10k](https://github.com/zygmuntz/goodbooks-10k) dataset, which covers the same 10,000 Goodreads books. Most reader tags are shelves like "to-read" or "owned", and many genres are spelled several ways ("sci-fi", "scifi", "sf"). `scripts/build_tags.py` keeps only the tags it lists, folds the spellings into one name, and gives a book a genre or theme only when at least 25 readers, and at least 1% as many as used its most popular tag, chose it.
