from collections.abc import Generator
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from .config import get_settings


def _strip_prisma_query(url: str) -> str:
    parts = urlsplit(url)
    if not parts.query:
        return url
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() != "schema"]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def normalize_database_url(url: str) -> str:
    text = str(url or "").strip()
    if text.startswith("postgresql://"):
        text = "postgresql+psycopg://" + text[len("postgresql://") :]
    elif text.startswith("postgres://"):
        text = "postgresql+psycopg://" + text[len("postgres://") :]
    if text.startswith(("postgresql+psycopg://", "postgresql+psycopg2://")):
        return _strip_prisma_query(text)
    return text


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
