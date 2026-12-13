import pytest
from sqlalchemy.exc import OperationalError

from app.db import create_app_engine, is_sqlite_url, normalize_database_url, warmup_db_with_retry


def test_normalize_postgres_url_enforces_sslmode_require():
    raw = "postgres://user:pass@ep-cool-pooler.us-east-2.aws.neon.tech/neondb"
    normalized = normalize_database_url(raw)
    assert normalized.startswith("postgresql+psycopg2://")
    assert "sslmode=require" in normalized

    already = "postgresql://user:pass@ep-cool.us-east-2.aws.neon.tech/neondb?sslmode=verify-full"
    assert normalize_database_url(already) == "postgresql+psycopg2://user:pass@ep-cool.us-east-2.aws.neon.tech/neondb?sslmode=verify-full"

    sqlite_url = "sqlite:///./data/evoting.db"
    assert normalize_database_url(sqlite_url) == sqlite_url
    assert is_sqlite_url(sqlite_url) is True
    assert is_sqlite_url(normalized) is False


def test_create_app_engine_postgres_pool_settings():
    eng = create_app_engine("postgresql://user:pass@ep-cool-pooler.us-east-2.aws.neon.tech/neondb")
    try:
        assert eng.pool._pre_ping is True
        assert eng.pool.size() == 5
        assert eng.pool._max_overflow == 10
        assert eng.pool._recycle == 300
    finally:
        eng.dispose()


def test_warmup_db_with_retry_handles_cold_start(monkeypatch, tmp_path):
    eng = create_app_engine(f"sqlite:///{(tmp_path / 'warmup.db').as_posix()}")
    attempts = {"count": 0}
    sleeps: list[float] = []

    real_connect = eng.connect

    def flaky_connect():
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise OperationalError("SELECT 1", {}, Exception("cold start"))
        return real_connect()

    monkeypatch.setattr(eng, "connect", flaky_connect)
    monkeypatch.setattr("app.db.time.sleep", lambda d: sleeps.append(d))

    warmup_db_with_retry(target_engine=eng, max_attempts=5, base_delay=0.25)
    assert attempts["count"] == 3
    assert sleeps == [0.25, 0.5]
    eng.dispose()


def test_warmup_db_with_retry_raises_after_exhaustion(monkeypatch, tmp_path):
    eng = create_app_engine(f"sqlite:///{(tmp_path / 'warmup_fail.db').as_posix()}")

    def always_fail():
        raise OperationalError("SELECT 1", {}, Exception("unreachable"))

    monkeypatch.setattr(eng, "connect", always_fail)
    monkeypatch.setattr("app.db.time.sleep", lambda _d: None)

    with pytest.raises(OperationalError):
        warmup_db_with_retry(target_engine=eng, max_attempts=3, base_delay=0.1)
    eng.dispose()
