"""Library API: books, members and loans."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import settings
from app.database import Base, engine
from app.routers import books, loans, members
from app.routers.common import DB


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Creates any missing tables. Existing tables are left as they are.
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="Library API",
    description="Week 6 assignment: books, members and loans, backed by PostgreSQL.",
    version="2.0.0",
    lifespan=lifespan,
)

# Lets a frontend running on its own localhost port call this API from the browser.
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=settings.cors_origin_regex,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(books.router)
app.include_router(members.router)
app.include_router(loans.router)


@app.get("/health", tags=["health"])
def health(db: DB) -> dict:
    """Checks that the API can reach the database."""
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}
