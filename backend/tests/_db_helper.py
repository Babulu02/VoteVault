import os
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker

from app.db import Base, create_app_engine, is_sqlite_url, normalize_database_url

_PG_ENGINE_CACHE: dict[str, Engine] = {}
_PG_SCHEMA_READY: set[str] = set()


def get_test_engine(tmp_path: Path, sqlite_filename: str = "test.db") -> Engine:
    """Return a SQLite engine (default) or a dedicated TEST_DATABASE_URL engine.

    Never touches DATABASE_URL to protect real Neon production/dev data.
    """
    test_url = os.environ.get("TEST_DATABASE_URL", "").strip()
    if not test_url:
        db_url = f"sqlite:///{(tmp_path / sqlite_filename).as_posix()}"
        engine = create_app_engine(db_url)
        Base.metadata.create_all(bind=engine)
        return engine

    normalized_test = normalize_database_url(test_url)
    prod_url = normalize_database_url(os.environ.get("DATABASE_URL", "").strip())
    if prod_url and normalized_test == prod_url and os.environ.get("ALLOW_TEST_DB_OVERWRITE") != "1":
        raise RuntimeError(
            "Refusing to run destructive test setup when TEST_DATABASE_URL equals DATABASE_URL. "
            "Point TEST_DATABASE_URL at a dedicated Neon test branch."
        )

    engine = _PG_ENGINE_CACHE.get(normalized_test)
    if engine is None:
        engine = create_app_engine(normalized_test)
        _PG_ENGINE_CACHE[normalized_test] = engine

    Base.metadata.create_all(bind=engine)

    if not is_sqlite_url(normalized_test):
        table_names = [f'"{t.name}"' for t in reversed(Base.metadata.sorted_tables)]
        if table_names:
            with engine.begin() as conn:
                conn.execute(text(f"TRUNCATE TABLE {', '.join(table_names)} RESTART IDENTITY CASCADE"))

    return engine


def make_test_session_factory(tmp_path: Path, sqlite_filename: str = "test.db"):
    engine = get_test_engine(tmp_path, sqlite_filename)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    return engine, TestingSession, override_get_db
