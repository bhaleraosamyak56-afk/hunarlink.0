from __future__ import annotations

from app.core.config import Settings
from app.core.database import (
    _should_bootstrap_development_schema,
    create_db_engine,
    mysql_tls_connect_args,
)


def test_tidb_cloud_tls_options_verify_certificate_and_identity() -> None:
    settings = Settings(
        _env_file=None,
        mysql_ssl_ca="C:/certs/tidb-ca.pem",
        mysql_ssl_verify_cert=True,
        mysql_ssl_verify_identity=True,
    )

    assert mysql_tls_connect_args(settings) == {
        "ssl_ca": "C:/certs/tidb-ca.pem",
        "ssl_verify_cert": True,
        "ssl_verify_identity": True,
    }


def test_mysql_tls_options_are_omitted_without_ca_file() -> None:
    settings = Settings(_env_file=None)
    assert mysql_tls_connect_args(settings) == {}


def test_remote_mysql_skips_implicit_development_schema_bootstrap() -> None:
    settings = Settings(_env_file=None, mysql_host="tidb.example.com")
    engine = create_db_engine(settings)
    try:
        assert not _should_bootstrap_development_schema(settings, engine)
    finally:
        engine.dispose()


def test_local_development_mysql_keeps_schema_bootstrap_behavior() -> None:
    settings = Settings(_env_file=None, mysql_host="127.0.0.1")
    engine = create_db_engine(settings)
    try:
        assert _should_bootstrap_development_schema(settings, engine)
    finally:
        engine.dispose()


def test_production_never_runs_automatic_schema_bootstrap() -> None:
    settings = Settings(_env_file=None, app_env="production", mysql_host="127.0.0.1")
    engine = create_db_engine(settings)
    try:
        assert not _should_bootstrap_development_schema(settings, engine)
    finally:
        engine.dispose()
