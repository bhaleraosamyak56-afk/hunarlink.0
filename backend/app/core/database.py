"""Synchronous SQLAlchemy 2.x database session and engine factory."""
from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings


def mysql_tls_connect_args(settings: Settings) -> dict:
    """Return PyMySQL TLS verification options when a CA certificate is configured."""
    ca_path = settings.mysql_ssl_ca.strip()
    if not ca_path:
        return {}
    return {
        "ssl_ca": ca_path,
        "ssl_verify_cert": settings.mysql_ssl_verify_cert,
        "ssl_verify_identity": settings.mysql_ssl_verify_identity,
    }


def _should_bootstrap_development_schema(settings: Settings, engine: Engine) -> bool:
    """Allow automatic dev schema helpers only on local or in-memory databases.

    A development-configured app may still point at a shared TiDB Cloud database.
    Avoid running implicit ALTER/CREATE statements against any remote MySQL endpoint.
    """
    if settings.is_production:
        return False
    if engine.dialect.name == "sqlite":
        return True
    host = (engine.url.host or "").strip().lower()
    return host in {"localhost", "127.0.0.1", "::1"}


def create_db_engine(settings: Settings | None = None) -> Engine:
    cfg = settings or get_settings()
    url = cfg.database_url or cfg.build_mysql_url()
    url_str = str(url)
    is_sqlite = url_str.startswith("sqlite")
    engine_kwargs: dict = {
        "pool_pre_ping": True,
        "future": True,
    }
    if is_sqlite:
        engine_kwargs["connect_args"] = {"check_same_thread": False}
    else:
        engine_kwargs["pool_size"] = cfg.db_pool_size
        engine_kwargs["max_overflow"] = cfg.db_max_overflow
        engine_kwargs["pool_recycle"] = cfg.db_pool_recycle_seconds
        engine_kwargs["pool_timeout"] = cfg.db_pool_timeout_seconds
        ssl_connect_args = mysql_tls_connect_args(cfg)
        if ssl_connect_args:
            engine_kwargs["connect_args"] = ssl_connect_args

    engine = create_engine(url, **engine_kwargs)
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def _enable_sqlite_fks(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return engine


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine, _session_factory
    if _engine is None:
        settings = get_settings()
        _engine = create_db_engine(settings)
        if _should_bootstrap_development_schema(settings, _engine):
            try:
                from app.modules.auth.role_views import ensure_login_tracking_and_views

                ensure_login_tracking_and_views(_engine)
            except Exception:
                pass
        _session_factory = sessionmaker(
            bind=_engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
            class_=Session,
        )
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    if _session_factory is None:
        get_engine()
    assert _session_factory is not None
    return _session_factory


def get_db() -> Generator[Session, None, None]:
    session = get_session_factory()()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
