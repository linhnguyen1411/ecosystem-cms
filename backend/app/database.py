from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from .config import get_settings


def normalize_database_url(url: str) -> str:
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    return url


SCHEMAS = {"core": None, "bds": None, "analytics": None}


def build_engine(url: str | None = None):
    database_url = normalize_database_url(url or get_settings().database_url)
    kwargs: dict = {"pool_pre_ping": True, "future": True}
    is_sqlite = database_url.startswith("sqlite")
    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False}
    created = create_engine(database_url, **kwargs)
    if is_sqlite:
        created = created.execution_options(schema_translate_map=SCHEMAS)
    return created


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
