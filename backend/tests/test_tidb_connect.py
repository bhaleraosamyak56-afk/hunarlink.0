from __future__ import annotations

from app.core.config import Settings
from app.core.database import mysql_tls_connect_args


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
