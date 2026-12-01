"""Brings an existing database up to date with app/models.py.

create_all() adds missing tables but never changes a table that already
exists. Databases made before version 2.1 have a books table without the
star counts and series columns, so this adds any missing column. It never
removes or changes anything, so it's safe to run every time the API starts.
"""

from sqlalchemy import Engine, inspect, text
from sqlalchemy.schema import CreateIndex

from app.database import Base


def upgrade(engine: Engine) -> list[str]:
    """Creates missing tables and columns. Returns the columns it added."""
    Base.metadata.create_all(bind=engine)
    added = []
    inspector = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            existing = {c["name"] for c in inspector.get_columns(table.name)}
            missing = [c for c in table.columns if c.name not in existing]
            for column in missing:
                kind = column.type.compile(dialect=engine.dialect)
                sql = f"ALTER TABLE {table.name} ADD COLUMN {column.name} {kind}"
                for fk in column.foreign_keys:
                    target = fk.column
                    sql += f" REFERENCES {target.table.name}({target.name})"
                    if fk.ondelete:
                        sql += f" ON DELETE {fk.ondelete}"
                conn.execute(text(sql))
                added.append(f"{table.name}.{column.name}")
            if missing:
                have = {i["name"] for i in inspect(conn).get_indexes(table.name)}
                for index in table.indexes:
                    if index.name not in have:
                        conn.execute(CreateIndex(index))
    return added
