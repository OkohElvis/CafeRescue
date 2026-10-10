import os
from collections.abc import Generator
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")

database_url = make_url(os.getenv("DATABASE_URL", "sqlite:///./lastcall.db"))
if database_url.drivername != "sqlite":
    raise ValueError("LastCall uses SQLite. DATABASE_URL must start with sqlite:///")

if database_url.database and database_url.database != ":memory:":
    database_path = Path(database_url.database)
    if not database_path.is_absolute():
        database_url = database_url.set(database=str(BACKEND_DIR / database_path))

engine = create_engine(database_url, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(bind=engine)


class Base(DeclarativeBase):
    pass


def initialize_database(database_engine: Engine) -> None:
    Base.metadata.create_all(bind=database_engine)
    # Add the optional photo link to existing prototype databases without
    # deleting their listings. New databases already contain this column.
    columns = {column["name"] for column in inspect(database_engine).get_columns("listings")}
    with database_engine.begin() as connection:
        if "photo_id" not in columns:
            connection.execute(text("ALTER TABLE listings ADD COLUMN photo_id VARCHAR(36) REFERENCES photos(id)"))
        if "category" not in columns:
            connection.execute(text("ALTER TABLE listings ADD COLUMN category VARCHAR(80) NOT NULL DEFAULT 'Other'"))
        if "cafe_id" not in columns:
            connection.execute(text("ALTER TABLE listings ADD COLUMN cafe_id VARCHAR(80) NOT NULL DEFAULT 'campus-hub'"))


def get_db() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session
