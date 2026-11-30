# Week 6 Assignment: Library API

This is my Module 6 assignment for MSAI-5523: the backend for our team's small library application.

It's a REST API for **books**, **members** and **loans**, written in Python with FastAPI. The books are the 10,014 I cleaned in weeks 3 and 4. The data lives in PostgreSQL, which runs in Docker through `docker-compose.yml`.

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

### Step 5: Load the books and sample data

```
PY -m scripts.seed
```

This creates the `books`, `members` and `loans` tables. It prints `Loaded 10014 books.` and `Added 8 sample members and 11 sample loans.`

It only adds what's missing, so it's safe to run again. If it prints `Books are already loaded.` or `no sample members or loans were added`, that data is already there and you can carry on. To load the books without the sample members and loans, add `--no-samples`.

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
- **After `git pull`** (the backend owner says an endpoint changed): run `PY -m pip install -r requirements.txt` and `PY -m scripts.seed` again, then restart the API. The seed only adds what's missing. The API creates missing tables but doesn't change existing ones. If an update changes the columns of an existing table, the database has to be rebuilt: `docker compose down -v` and then Step 5. That deletes everything the user added, so ask first.
- **Put the original books and sample data back:** `PY -m scripts.seed --reset`. It deletes all books, members and loans first, so ask first.

---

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

Every list (`GET /books`, `/members`, `/loans`) returns a page:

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
  "created_at": "2026-11-20T00:20:11.512345Z",
  "updated_at": "2026-11-20T00:20:11.512345Z"
}
```

Every field except `id`, `title`, `authors`, `ratings_count`, `on_loan`, `created_at` and `updated_at` can be `null`. `authors` is one string, with several authors separated by commas. `original_publication_year` can be negative for very old works. `on_loan` is worked out by the API and can't be sent; it changes when the book is lent or returned.

`GET /books` filters, all optional:

| Parameter | Example | What it does |
| --- | --- | --- |
| `q` | `hunger` | Searches the title and original title, ignoring case |
| `author` | `rowling` | Searches the authors, ignoring case |
| `language` | `eng` | Exact language code |
| `min_rating` | `4.2` | Lowest average rating, from 0 to 5 |
| `year_from`, `year_to` | `1990`, `1999` | Range of original publication years |
| `available` | `true` | `true`: only books on the shelf. `false`: only books on loan. |
| `sort` | `rating` | `id`, `title`, `rating`, `ratings_count` or `year`. Default `id`. |
| `descending` | `true` | Sorts from highest to lowest |

Example: `GET /books?author=rowling&available=true&sort=rating&descending=true&limit=5`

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

- `404`: the book, member or loan doesn't exist, e.g. `{"detail": "Member 99 not found"}`.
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

All 39 tests should pass. They use a throwaway SQLite file, so they don't need Docker and never touch the data in PostgreSQL.

To run them against PostgreSQL instead, create an empty test database once:

```
docker compose exec db psql -U books -d books -c "create database books_test"
```

Then set `TEST_DATABASE_URL=postgresql+pg8000://books:books@localhost:5432/books_test` and run pytest. Never point `TEST_DATABASE_URL` at the `books` database: each test deletes and re-creates the tables.

## What's in this folder

| Path | What it is |
| --- | --- |
| `app/main.py` | Starts the API, with the health check and CORS settings |
| `app/routers/books.py`, `members.py`, `loans.py` | The endpoints for each part, and the library rules |
| `app/models.py` | The `books`, `members` and `loans` tables |
| `app/schemas.py` | What the API accepts and returns, and the ISBN checks on input |
| `app/isbn.py` | ISBN-10 and ISBN-13 checks, following Rules 2 to 5 of my week 4 `rules.md` |
| `app/config.py`, `app/database.py` | Settings (read from `.env`) and the database connection |
| `scripts/seed.py` | Loads `data/books.csv` and the sample members and loans into the database |
| `data/books.csv` | The 10,014 books from week 4's `books.db`. ISBNs week 4 rejected are left empty. |
| `tests/` | Pytest tests for the API |
| `docker-compose.yml` | Runs PostgreSQL 17 in Docker |
| `.env.example` | Database name, user, password, port and CORS setting |

## Notes

- The API uses the `pg8000` PostgreSQL driver. It's pure Python, so it installs on every Mac and Windows computer. The more common `psycopg` has no prebuilt version for Windows on ARM.
- `docker-compose.yml` only runs the database. The API runs directly on the computer, so `--reload` picks up code changes straight away.
