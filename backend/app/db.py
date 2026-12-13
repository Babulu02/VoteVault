import logging
import time
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import declarative_base, sessionmaker

from app.config import settings

logger = logging.getLogger(__name__)


def normalize_database_url(url: str) -> str:
    """Normalize postgres/postgresql scheme to psycopg2 and ensure sslmode=require."""
    if not url:
        return url
    if url.startswith("postgres://"):
        url = "postgresql+psycopg2://" + url[len("postgres://") :]
    elif url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://") :]
    if url.startswith("postgresql+psycopg2://") or url.startswith("postgresql+psycopg://"):
        parsed = urlparse(url)
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))
        if "sslmode" not in query:
            query["sslmode"] = "require"
        return urlunparse(parsed._replace(query=urlencode(query)))
    return url


def is_sqlite_url(url: str) -> bool:
    return url.startswith("sqlite")


def create_app_engine(url: str | None = None) -> Engine:
    """Create a SQLAlchemy engine tuned for either Neon PostgreSQL or local SQLite."""
    target_url = normalize_database_url(url or settings.database_url)
    if target_url.startswith("sqlite:///"):
        db_path = Path(target_url.replace("sqlite:///", "", 1))
        db_path.parent.mkdir(parents=True, exist_ok=True)

    if is_sqlite_url(target_url):
        return create_engine(
            target_url,
            connect_args={"check_same_thread": False},
            future=True,
        )

    return create_engine(
        target_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        pool_recycle=300,
        connect_args={"connect_timeout": 10},
        future=True,
    )


def warmup_db_with_retry(
    target_engine: Engine | None = None,
    max_attempts: int = 5,
    base_delay: float = 0.5,
) -> None:
    """Run SELECT 1 with exponential backoff to handle Neon compute cold starts."""
    eng = target_engine or engine
    last_exc: Exception | None = None
    for attempt in range(max_attempts):
        try:
            with eng.connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except OperationalError as exc:
            last_exc = exc
            if attempt == max_attempts - 1:
                break
            delay = base_delay * (2**attempt)
            logger.warning(
                "Database connection attempt %d/%d failed (%s); retrying in %.1fs",
                attempt + 1,
                max_attempts,
                type(exc).__name__,
                delay,
            )
            time.sleep(delay)
    if last_exc is not None:
        raise last_exc


engine = create_app_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
