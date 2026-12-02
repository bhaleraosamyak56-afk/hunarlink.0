"""Read-only exact row-count comparison for a local MySQL -> TiDB migration.

Run from the backend directory and active virtual environment:
    python scripts/verify_tidb_migration_counts.py

Local MySQL connection details and password are read from backend/.env. TiDB
password input is hidden. The script only issues SELECT statements and does not
alter either database.
"""
from __future__ import annotations

import sys
from getpass import getpass
from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine, URL

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import Settings


def _prompt(label: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default else ""
    value = input(f"{label}{suffix}: ").strip()
    return value or (default or "")


def _mysql_engine(
    *,
    host: str,
    port: int,
    user: str,
    password: str,
    ca_path: str | None = None,
) -> Engine:
    url = URL.create(
        "mysql+pymysql",
        username=user,
        password=password,
        host=host,
        port=port,
        query={"charset": "utf8mb4"},
    )
    connect_args = {}
    if ca_path:
        connect_args = {
            "ssl_ca": ca_path,
            "ssl_verify_cert": True,
            "ssl_verify_identity": True,
        }
    return create_engine(url, connect_args=connect_args, pool_pre_ping=True)


def _row_counts(connection: Connection, schema: str) -> dict[str, int]:
    names = connection.execute(
        text(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = :schema AND table_type = 'BASE TABLE' "
            "ORDER BY table_name"
        ),
        {"schema": schema},
    ).scalars().all()
    quote = connection.dialect.identifier_preparer.quote_identifier
    quoted_schema = quote(schema)
    counts: dict[str, int] = {}
    for table_name in names:
        statement = f"SELECT COUNT(*) FROM {quoted_schema}.{quote(table_name)}"
        counts[table_name] = int(connection.exec_driver_sql(statement).scalar_one())
    return counts


def _view_count(connection: Connection, schema: str) -> int:
    return int(
        connection.execute(
            text(
                "SELECT COUNT(*) FROM information_schema.tables "
                "WHERE table_schema = :schema AND table_type = 'VIEW'"
            ),
            {"schema": schema},
        ).scalar_one()
    )


def main() -> int:
    print("Read-only migration count check. No database data will be changed.\n")
    source_env = BACKEND_ROOT / ".env.local-backup"
    if not source_env.is_file():
        print("Local source settings file backend/.env.local-backup was not found.")
        return 2
    source = Settings(_env_file=source_env)
    if source.database_url.strip():
        print("Clear DATABASE_URL in backend/.env.local-backup before running this checker.")
        return 2
    if source.mysql_host.strip().lower() not in {"localhost", "127.0.0.1", "::1"}:
        print("backend/.env.local-backup must point to local MySQL for the source comparison.")
        return 2
    if source.mysql_database.strip() != "hunarlink":
        print("MYSQL_DATABASE in backend/.env.local-backup must be the local source schema 'hunarlink'.")
        return 2

    source_password = source.mysql_password.get_secret_value()
    if not source_password:
        source_password = getpass("Local MySQL password (input hidden): ")

    print(
        f"Local source: {source.mysql_host}:{source.mysql_port}/{source.mysql_database} "
        "(settings read from backend/.env)."
    )
    tidb_host = _prompt("TiDB Cloud public endpoint host")
    tidb_user = _prompt("TiDB Cloud username")
    tidb_password = getpass("TiDB Cloud password (input hidden): ")
    default_ca = str(Path.home() / "Downloads" / "tidb-ca.pem")
    ca_path = _prompt("TiDB CA certificate path", default_ca)
    if not Path(ca_path).is_file():
        print("CA certificate path was not found; no comparison was run.")
        return 2

    source_engine = _mysql_engine(
        host=source.mysql_host,
        port=source.mysql_port,
        user=source.mysql_user,
        password=source_password,
    )
    tidb_engine = _mysql_engine(
        host=tidb_host,
        port=4000,
        user=tidb_user,
        password=tidb_password,
        ca_path=ca_path,
    )
    try:
        with source_engine.connect() as source_connection, tidb_engine.connect() as tidb_connection:
            source_transaction = source_connection.begin()
            tidb_transaction = tidb_connection.begin()
            try:
                source_counts = _row_counts(source_connection, source.mysql_database)
                tidb_counts = _row_counts(tidb_connection, "hunarlink")
                source_views = _view_count(source_connection, source.mysql_database)
                tidb_views = _view_count(tidb_connection, "hunarlink")
            finally:
                source_transaction.rollback()
                tidb_transaction.rollback()

        missing_in_target = sorted(source_counts.keys() - tidb_counts.keys())
        extra_in_target = sorted(tidb_counts.keys() - source_counts.keys())
        mismatches = [
            (name, source_counts[name], tidb_counts[name])
            for name in sorted(source_counts.keys() & tidb_counts.keys())
            if source_counts[name] != tidb_counts[name]
        ]

        print(f"Source base tables: {len(source_counts)}; views: {source_views}")
        print(f"TiDB base tables:   {len(tidb_counts)}; views: {tidb_views}")
        print(f"Exact row counts compared: {len(source_counts.keys() & tidb_counts.keys())}")
        if missing_in_target:
            print("Tables missing in TiDB:", ", ".join(missing_in_target))
        if extra_in_target:
            print("Tables only in TiDB:", ", ".join(extra_in_target))
        if mismatches:
            print("Row-count mismatches (table, source, TiDB):")
            for mismatch in mismatches:
                print("  ", mismatch)
        if source_views != tidb_views:
            print("View-count mismatch; review view definitions before cutover.")
        if missing_in_target or extra_in_target or mismatches or source_views != tidb_views:
            print("RESULT: differences found; do not cut over yet.")
            return 1
        print("RESULT: all base-table row counts and view counts match.")
        return 0
    except Exception as exc:
        print(f"Comparison failed ({type(exc).__name__}). Check connection settings and permissions.")
        print("The exception message is omitted to avoid printing connection details.")
        return 2
    finally:
        source_engine.dispose()
        tidb_engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
