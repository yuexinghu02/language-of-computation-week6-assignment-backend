# Week 6 Assignment: Books API

This is my Module 6 assignment for MSAI-5523: the backend for our team's books app.

It's a REST API for the 10,014 books I cleaned in weeks 3 and 4, written in Python with FastAPI. The data lives in PostgreSQL, which runs in Docker through `docker-compose.yml`.

**Frontend teammates:** open this folder in Claude Code and ask it to "run the backend on localhost by following README.md". The next section is written for Claude, but you can follow it yourself too.

---

## Running the backend on localhost (instructions for Claude)

You're setting this backend up on a frontend developer's Mac or Windows computer, so their frontend can call it at `http://localhost:8000`. Follow the steps in order. Each step says how to check it worked.

### Ground rules

- Run every command from this folder (the one with `docker-compose.yml`).
- **Ask the user before installing anything** (Docker Desktop, Python, Homebrew) or changing system settings. Installing Docker Desktop means accepting Docker's license, and on Windows it needs administrator rights and a restart. The user has to do those parts themselves; give them the exact commands.
- Never run `docker compose down -v` or `python -m scripts.seed --reset` without asking. Both delete the books in the database, including any the user added.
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

### Step 5: Load the books

```
PY -m scripts.seed
```

This creates the `books` table and prints `Loaded 10014 books.` If it prints `The books table already has rows`, the books are already loaded and you can carry on.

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
```

The first command should print `{"status":"ok","database":"ok"}`. The second should print JSON that starts with `{"total":10014,`.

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
- **Stop PostgreSQL:** `docker compose stop`. The books are kept.
- **Start everything again later:** make sure Docker Desktop is running, then `docker compose up -d --wait`, then Step 6. You don't need to repeat Steps 4 and 5.
- **After `git pull`:** run `PY -m pip install -r requirements.txt` again, then restart the API. The API creates missing tables but doesn't change existing ones. If an update changes the `books` columns, the database has to be rebuilt. That means `docker compose down -v` and then Step 5, which deletes the user's own added books, so ask first.
- **Put the original 10,014 books back:** `PY -m scripts.seed --reset`. Ask first.

---

## API reference

All requests and responses are JSON. The live docs at `/docs` show the same information and let you try each endpoint.

| Method | Path | What it does | Success |
| --- | --- | --- | --- |
| `GET` | `/health` | Checks that the API can reach the database | `200` |
| `GET` | `/books` | Lists books, with search, filters, sorting and paging | `200`, a page |
| `GET` | `/books/{id}` | Gets one book | `200`, a book |
| `GET` | `/books/isbn/{isbn}` | Finds books by ISBN-10 or ISBN-13. Hyphens are fine, and an ISBN-10 also finds a book stored with only its ISBN-13. | `200`, a list of books |
| `POST` | `/books` | Adds a book. `title` and `authors` are required. | `201`, the new book |
| `PATCH` | `/books/{id}` | Changes only the fields you send. Send `null` to clear an optional field. | `200`, the updated book |
| `DELETE` | `/books/{id}` | Deletes a book | `204`, no body |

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
  "created_at": "2026-11-20T00:20:11.512345Z",
  "updated_at": "2026-11-20T00:20:11.512345Z"
}
```

Every field except `id`, `title`, `authors`, `ratings_count`, `created_at` and `updated_at` can be `null`. `authors` is one string, with several authors separated by commas. `original_publication_year` can be negative for very old works.

### A page from `GET /books`

```json
{ "total": 10014, "limit": 20, "offset": 0, "items": [ /* books */ ] }
```

`total` counts every book that matches the filters, not just this page. All query parameters are optional:

| Parameter | Example | What it does |
| --- | --- | --- |
| `q` | `hunger` | Searches the title and original title, ignoring case |
| `author` | `rowling` | Searches the authors, ignoring case |
| `language` | `eng` | Exact language code |
| `min_rating` | `4.2` | Lowest average rating, from 0 to 5 |
| `year_from`, `year_to` | `1990`, `1999` | Range of original publication years |
| `sort` | `rating` | `id`, `title`, `rating`, `ratings_count` or `year`. Default `id`. |
| `descending` | `true` | Sorts from highest to lowest |
| `limit` | `20` | Books per page, from 1 to 100. Default 20. |
| `offset` | `40` | How many books to skip |

Example: `GET /books?author=rowling&sort=rating&descending=true&limit=5`

### Errors

- `404` means the book doesn't exist: `{"detail": "Book 99999 not found"}`.
- `422` means the request was invalid. `detail` is either a string, or a list of problems like `[{"loc": ["body", "isbn"], "msg": "Value error, not a valid ISBN-10", ...}]`. To show the user a message, use `msg` from each item, or `detail` itself when it's a string.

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

All 21 tests should pass. They use a throwaway SQLite file, so they don't need Docker and never touch the books in PostgreSQL.

To run them against PostgreSQL instead, create an empty test database once:

```
docker compose exec db psql -U books -d books -c "create database books_test"
```

Then set `TEST_DATABASE_URL=postgresql+pg8000://books:books@localhost:5432/books_test` and run pytest. Never point `TEST_DATABASE_URL` at the `books` database: each test deletes and re-creates the tables.

## What's in this folder

| Path | What it is |
| --- | --- |
| `app/main.py` | The API endpoints and CORS settings |
| `app/models.py` | The `books` table |
| `app/schemas.py` | What the API accepts and returns, and the ISBN checks on input |
| `app/isbn.py` | ISBN-10 and ISBN-13 checks, following Rules 2 to 5 of my week 4 `rules.md` |
| `app/config.py`, `app/database.py` | Settings (read from `.env`) and the database connection |
| `scripts/seed.py` | Loads `data/books.csv` into the database |
| `data/books.csv` | The 10,014 books from week 4's `books.db`. ISBNs week 4 rejected are left empty. |
| `tests/` | Pytest tests for the API |
| `docker-compose.yml` | Runs PostgreSQL 17 in Docker |
| `.env.example` | Database name, user, password, port and CORS setting |

## Notes

- The API uses the `pg8000` PostgreSQL driver. It's pure Python, so it installs on every Mac and Windows computer. The more common `psycopg` has no prebuilt version for Windows on ARM.
- `docker-compose.yml` only runs the database. The API runs directly on the computer, so `--reload` picks up code changes straight away.
