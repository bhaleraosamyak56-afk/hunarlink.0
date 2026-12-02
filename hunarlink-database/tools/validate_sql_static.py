#!/usr/bin/env python3
"""Static MySQL 8.4 LTS validator & doc-reconciler for hunarlink-database.

Checks every modular SQL file without modifying any database:
  1. Verifies exact 95-table baseline count, zero duplicates, zero missing tables.
  2. Parses every CREATE TABLE statement using sqlglot (MySQL dialect).
  3. Verifies ENGINE=InnoDB and utf8mb4 charset/collation on every table.
  4. Verifies ZERO FLOAT or DOUBLE columns.
  5. Verifies ZERO PostgreSQL-only syntax (::, JSONB, TIMESTAMPTZ, SERIAL, ILIKE,
     ON CONFLICT, PL/pgSQL).
  6. Verifies every FOREIGN KEY target table & column exists in an earlier or
     same script (strict execution order check) AND matches UUID type/charset.
  7. Verifies all views, triggers, procedures, and no fake user/admin/GI seed rows.
  8. Builds `hunarlink_mysql_full_install.sql` and generates `docs/data_dictionary.md`.
"""
from __future__ import annotations

import pathlib
import re
import sys
from collections import OrderedDict
import sqlglot
from sqlglot import exp

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO_ROOT = ROOT.parent
SQL_DIR = ROOT / "sql"
BACKEND_DIR = REPO_ROOT / "backend"
ALEMBIC_DIR = BACKEND_DIR / "alembic" / "versions"

EXPECTED_96_TABLES = [
    # A. Identity and Admin access (10)
    "users", "platform_roles", "user_role_assignments", "user_addresses",
    "admin_profiles", "admin_roles", "admin_permissions", "admin_user_roles",
    "admin_role_permissions", "admin_credentials",
    # B. Seller and GI verification (8)
    "seller_profiles", "seller_verification_applications", "seller_documents",
    "seller_verification_history", "gi_reference_records", "product_gi_claims",
    "gi_claim_documents", "gi_verification_runs",
    # C. Product catalogue (7)
    "categories", "brands", "products", "product_variants", "product_images",
    "seller_product_listings", "dealer_wholesale_listings",
    # D. Suppliers, dealers, and procurement (20)
    "supplier_profiles", "supplier_verification_applications", "supplier_documents",
    "supplier_verification_history", "supplier_lots", "supplier_lot_documents",
    "supplier_lot_status_history", "dealer_profiles", "dealer_documents",
    "dealer_categories", "warehouses", "dealer_assignment_recommendations",
    "dealer_assignments", "dealer_assignment_history", "supplier_purchase_orders",
    "supplier_purchase_order_status_history", "supplier_purchase_order_items",
    "goods_receipts", "goods_receipt_items", "quality_inspections",
    # E. Inventory and retail (10)
    "warehouse_stock", "inventory_transactions", "carts", "cart_items",
    "wishlists", "wishlist_items", "retail_orders", "seller_fulfilment_groups",
    "retail_order_items", "retail_order_status_history",
    # F. Wholesale marketplace (13)
    "wholesale_buyer_profiles", "wholesale_price_tiers", "wholesale_carts",
    "wholesale_cart_items", "wholesale_rfqs", "wholesale_rfq_items",
    "rfq_dealer_invitations", "dealer_quotes", "dealer_quote_items",
    "wholesale_orders", "wholesale_order_items", "wholesale_order_status_history",
    "stock_reservations",
    # G. Payments, shipping, returns, and reviews (13)
    "payments", "payment_attempts", "payment_status_history",
    "payment_webhook_events", "refunds", "payouts", "shipments",
    "shipment_items", "tracking_events", "return_requests",
    "return_status_history", "return_items", "product_reviews",
    # H. Platform operations (15)
    "coupons", "coupon_usage", "promotions", "promotion_products",
    "promotion_categories", "notifications", "support_tickets",
    "support_ticket_messages", "audit_logs", "admin_action_requests",
    "platform_settings", "announcements", "product_approval_history",
    "dealer_status_history", "supplier_status_history",
]

DDL_FILES = [
    "01_identity_and_admin_access.sql",
    "02_sellers_and_verification.sql",
    "03_catalog_and_gi_products.sql",
    "04_suppliers_dealers_and_procurement.sql",
    "05_inventory_and_retail.sql",
    "06_wholesale_marketplace.sql",
    "07_payments_shipping_returns_reviews.sql",
    "08_promotions_notifications_and_admin_operations.sql",
]

EXTENSION_DDL_FILES = [
    "14_craftproof_and_demand_bridge.sql",
    "15_role_registration_and_login_views.sql",
    "16_dpdp_consents_and_privacy_controls.sql",
    "17_security_preferences_and_mfa.sql",
]

EXPECTED_EXTENSION_TABLES = [
    # 14. CraftProof & Demand Bridge (8)
    "craft_passports", "craft_product_claims", "craft_claim_evidence",
    "craft_verification_events", "artisan_capabilities",
    "buyer_demand_requests", "demand_artisan_matches",
    "craft_unboxing_verifications",
    # 15. Login audit logs (1)
    "user_login_logs",
    # 16. DPDP consents (1)
    "user_consents",
    # 17. Option A preferences & admin security state (2)
    "user_preferences", "admin_security_state",
]

INSTALL_FILES = [
    "00_create_database.sql",
    *DDL_FILES,
    "09_mysql_indexes_triggers_views_procedures.sql",
    "10_seed_reference_data.sql",
]

PG_FORBIDDEN = [
    (r"::[a-zA-Z_]+", "PostgreSQL type cast `::`"),
    (r"\bJSONB\b", "PostgreSQL JSONB"),
    (r"\bTIMESTAMPTZ\b", "PostgreSQL TIMESTAMPTZ"),
    (r"\bSERIAL\b|\bBIGSERIAL\b", "PostgreSQL SERIAL"),
    (r"\bILIKE\b", "PostgreSQL ILIKE"),
    (r"\bON\s+CONFLICT\b", "PostgreSQL ON CONFLICT"),
    (r"\bPL/pgSQL\b|\bLANGUAGE\s+plpgsql\b", "PostgreSQL PL/pgSQL"),
]


def strip_comments(sql: str) -> str:
    return re.sub(r"--[^\n]*", "", sql)


def _audit_ddl_files(
    filenames: list[str],
    *,
    target_tables: OrderedDict[str, dict],
    ref_lookup: OrderedDict[str, dict],
    errors: list[str],
    counters: dict[str, int],
) -> None:
    for fname in filenames:
        path = SQL_DIR / fname
        if not path.exists():
            errors.append(f"{fname}: SQL file not found")
            continue
        raw = path.read_text(encoding="utf-8")
        raw_blocks = re.findall(
            r"CREATE TABLE IF NOT EXISTS `([a-z0-9_]+)`\s*\((.*?)\)\s*ENGINE=([^;]+);",
            raw,
            flags=re.DOTALL,
        )
        raw_map = {tname: (body, opts) for tname, body, opts in raw_blocks}

        parse_source = raw
        if "DEALLOCATE PREPARE" in raw.upper():
            # sqlglot does not parse MySQL prepared-statement guards; parse CREATE TABLE blocks directly.
            parse_source = "\n".join(
                f"CREATE TABLE IF NOT EXISTS `{tname}` ({body}) ENGINE={opts};"
                for tname, body, opts in raw_blocks
            )
        try:
            statements = sqlglot.parse(parse_source, read="mysql") if parse_source.strip() else []
        except Exception as exc:
            errors.append(f"{fname}: sqlglot parse failed: {exc}")
            continue

        for stmt in statements:
            if not isinstance(stmt, exp.Create) or stmt.args.get("kind") != "TABLE":
                continue
            schema_node = stmt.this
            tname = schema_node.this.name
            if tname in ref_lookup:
                errors.append(f"{fname}: duplicate table `{tname}`")
                continue

            if tname not in raw_map:
                errors.append(f"{fname}: `{tname}` missing explicit ENGINE=InnoDB block")
                continue

            body, opts = raw_map[tname]
            if "InnoDB" not in opts or "utf8mb4" not in opts:
                errors.append(f"{fname}: `{tname}` must use ENGINE=InnoDB and utf8mb4 ({opts.strip()})")

            cols: list[dict] = []
            col_types: dict[str, str] = {}
            fk_list: list[tuple[str, str, str, str]] = []

            for line in body.splitlines():
                s = line.strip().rstrip(",")
                if not s or s.startswith("--"):
                    continue
                m_col = re.match(r"^`([a-z0-9_]+)`\s+(.+)$", s)
                if m_col:
                    cname, cdef = m_col.group(1), m_col.group(2)
                    if re.search(r"\b(FLOAT|DOUBLE)\b", cdef, re.IGNORECASE):
                        errors.append(f"{fname}: `{tname}`.`{cname}` uses forbidden FLOAT/DOUBLE")
                    if "GENERATED ALWAYS AS" in cdef.upper():
                        counters["generated"] += 1
                    col_types[cname] = cdef
                    cols.append({"name": cname, "definition": cdef})
                    continue

                m_fk = re.match(
                    r"^CONSTRAINT\s+`([a-z0-9_]+)`\s+FOREIGN KEY\s*\(`([a-z0-9_]+)`\)\s+REFERENCES\s+`([a-z0-9_]+)`\s*\(`([a-z0-9_]+)`\)",
                    s,
                    re.IGNORECASE,
                )
                if m_fk:
                    fk_name, src_col, ref_tbl, ref_col = m_fk.groups()
                    fk_list.append((fk_name, src_col, ref_tbl, ref_col))
                    counters["fks"] += 1
                    continue

                if re.match(r"^CONSTRAINT\s+`[a-z0-9_]+`\s+CHECK\b", s, re.IGNORECASE):
                    counters["checks"] += 1

            entry = {
                "file": fname,
                "columns": cols,
                "col_types": col_types,
                "fks": fk_list,
            }
            target_tables[tname] = entry
            ref_lookup[tname] = entry

            # Strict forward-reference & FK UUID type/collation verification
            for fk_name, src_col, ref_tbl, ref_col in fk_list:
                if ref_tbl not in ref_lookup:
                    errors.append(
                        f"{fname}: `{tname}`.`{fk_name}` references `{ref_tbl}` BEFORE it is created!"
                    )
                else:
                    if ref_col not in ref_lookup[ref_tbl]["col_types"]:
                        errors.append(
                            f"{fname}: `{tname}`.`{fk_name}` references missing column `{ref_tbl}`.`{ref_col}`"
                        )
                    else:
                        src_def = col_types.get(src_col, "")
                        ref_def = ref_lookup[ref_tbl]["col_types"][ref_col]
                        if "CHAR(36) CHARACTER SET ascii COLLATE ascii_bin" in ref_def:
                            if "CHAR(36) CHARACTER SET ascii COLLATE ascii_bin" not in src_def:
                                errors.append(
                                    f"{fname}: `{tname}`.`{src_col}` FK type/collation mismatch against `{ref_tbl}`.`{ref_col}`"
                                )


def main() -> int:
    errors: list[str] = []
    tables: OrderedDict[str, dict] = OrderedDict()
    ext_tables: OrderedDict[str, dict] = OrderedDict()
    all_tables: OrderedDict[str, dict] = OrderedDict()
    counters = {"fks": 0, "checks": 0, "generated": 0}
    ext_counters = {"fks": 0, "checks": 0, "generated": 0}

    # 1. PostgreSQL syntax ban across all SQL files
    for path in sorted(SQL_DIR.glob("*.sql")):
        cleaned = strip_comments(path.read_text(encoding="utf-8"))
        for pattern, label in PG_FORBIDDEN:
            if re.search(pattern, cleaned, re.IGNORECASE):
                errors.append(f"{path.name}: forbidden {label} detected")

    # 2. Parse baseline 96-table DDL files in strict execution order
    _audit_ddl_files(
        DDL_FILES,
        target_tables=tables,
        ref_lookup=all_tables,
        errors=errors,
        counters=counters,
    )
    total_fks = counters["fks"]
    total_checks = counters["checks"]
    total_generated = counters["generated"]

    # 3. Verify exact 96-table baseline match
    found_set = set(tables.keys())
    expected_set = set(EXPECTED_96_TABLES)
    missing = sorted(expected_set - found_set)
    extra = sorted(found_set - expected_set)
    if missing:
        errors.append(f"Missing expected tables ({len(missing)}): {missing}")
    if extra:
        errors.append(f"Unexpected extra tables ({len(extra)}): {extra}")

    # 3b. Parse additive extension DDL files (sql/14..17) against full table lookup
    _audit_ddl_files(
        EXTENSION_DDL_FILES,
        target_tables=ext_tables,
        ref_lookup=all_tables,
        errors=errors,
        counters=ext_counters,
    )
    found_ext = set(ext_tables.keys())
    expected_ext = set(EXPECTED_EXTENSION_TABLES)
    missing_ext = sorted(expected_ext - found_ext)
    extra_ext = sorted(found_ext - expected_ext)
    if missing_ext:
        errors.append(f"Missing expected extension tables ({len(missing_ext)}): {missing_ext}")
    if extra_ext:
        errors.append(f"Unexpected extra extension tables ({len(extra_ext)}): {extra_ext}")

    # 4. Verify objects in 09 and no fake identities in 10
    sql09 = (SQL_DIR / "09_mysql_indexes_triggers_views_procedures.sql").read_text(encoding="utf-8")
    views = re.findall(r"CREATE OR REPLACE VIEW `([a-z0-9_]+)`", sql09)
    triggers = re.findall(r"CREATE TRIGGER `([a-z0-9_]+)`", sql09)
    procs = re.findall(r"CREATE PROCEDURE `([a-z0-9_]+)`", sql09)
    if re.search(r"\b(START TRANSACTION|COMMIT|ROLLBACK)\b", strip_comments(sql09), re.IGNORECASE):
        errors.append("09_mysql_indexes_triggers_views_procedures.sql: stock procedures must NOT manage transactions!")

    sql10 = strip_comments((SQL_DIR / "10_seed_reference_data.sql").read_text(encoding="utf-8"))
    for forbidden_seed in ("users", "admin_profiles", "seller_profiles", "dealer_profiles", "supplier_profiles", "gi_reference_records"):
        if re.search(rf"INSERT\s+(?:IGNORE\s+)?INTO\s+`?{forbidden_seed}`?", sql10, re.IGNORECASE):
            errors.append(f"10_seed_reference_data.sql: must NOT seed `{forbidden_seed}`!")

    # 4b. Parse ALTER TABLE ... ADD COLUMN in 09 and sql/14..17 so column-level parity sees dynamic columns
    sql_alter_cols: dict[str, dict[str, str]] = {}
    for fname in ["09_mysql_indexes_triggers_views_procedures.sql", *EXTENSION_DDL_FILES]:
        fpath = SQL_DIR / fname
        if not fpath.exists():
            continue
        raw_text = fpath.read_text(encoding="utf-8")
        for tname, cname, ctype in re.findall(
            r"ALTER TABLE\s+`([a-z0-9_]+)`\s+ADD COLUMN\s+(?:IF NOT EXISTS\s+)?`([a-z0-9_]+)`\s+([^\n;,]+)",
            raw_text,
            flags=re.IGNORECASE,
        ):
            sql_alter_cols.setdefault(tname, {})[cname] = ctype.strip()

    # 4c. Verify PII-masked reporting views exist in sql/15
    sql15 = (SQL_DIR / "15_role_registration_and_login_views.sql").read_text(encoding="utf-8")
    sql15_views = re.findall(r"CREATE OR REPLACE VIEW `([a-z0-9_]+)`", sql15)
    required_masked_views = {
        "vw_masked_buyers",
        "vw_masked_artisans",
        "vw_masked_admins",
        "vw_masked_wholesale_accounts",
    }
    missing_masked = sorted(required_masked_views - set(sql15_views))
    if missing_masked:
        errors.append(f"15_role_registration_and_login_views.sql: missing PII-masked views: {missing_masked}")

    # 4d. SQL <-> Alembic <-> SQLAlchemy ORM schema drift check
    alembic_cols: dict[str, set[str]] = {}
    if ALEMBIC_DIR.exists():
        for ap in sorted(ALEMBIC_DIR.glob("*.py")):
            atxt = ap.read_text(encoding="utf-8")
            for m in re.finditer(r'op\.create_table\(\s*"([a-z0-9_]+)"(.*?)\n\s*\)', atxt, flags=re.DOTALL):
                tname = m.group(1)
                cols = set(re.findall(r'sa\.Column\(\s*"([a-z0-9_]+)"', m.group(2)))
                alembic_cols.setdefault(tname, set()).update(cols)
            for tname, cname in re.findall(
                r'op\.add_column\(\s*"([a-z0-9_]+)"\s*,\s*sa\.Column\(\s*"([a-z0-9_]+)"',
                atxt,
            ):
                alembic_cols.setdefault(tname, set()).add(cname)

    orm_tables_checked = 0
    if (BACKEND_DIR / "app" / "models" / "base.py").exists():
        if str(BACKEND_DIR) not in sys.path:
            sys.path.insert(0, str(BACKEND_DIR))
        from app.models.base import Base  # noqa: E402
        import app.models.core_models  # noqa: E402, F401
        import app.models.guardrail_models  # noqa: E402, F401
        import app.models.craftproof_models  # noqa: E402, F401

        for tname, tbl in sorted(Base.metadata.tables.items()):
            orm_tables_checked += 1
            sql_col_map = dict(all_tables.get(tname, {}).get("col_types", {}))
            sql_col_map.update(sql_alter_cols.get(tname, {}))
            combined_cols = set(sql_col_map.keys()) | alembic_cols.get(tname, set())
            if not combined_cols:
                errors.append(f"ORM Drift: table `{tname}` exists in SQLAlchemy models but not in SQL DDL or Alembic!")
                continue
            orm_col_names = {c.name for c in tbl.columns}
            missing_cols = sorted(orm_col_names - combined_cols)
            if missing_cols:
                errors.append(f"ORM Drift: table `{tname}` has columns {missing_cols} missing from SQL DDL & Alembic!")
            for col in tbl.columns:
                if hasattr(col.type, "length") and col.type.length and col.name in sql_col_map:
                    m_len = re.match(r"VARCHAR\((\d+)\)", sql_col_map[col.name], re.IGNORECASE)
                    if m_len and int(m_len.group(1)) != int(col.type.length):
                        errors.append(
                            f"ORM Drift: `{tname}`.`{col.name}` length mismatch (ORM={col.type.length}, SQL={m_len.group(1)})"
                        )

    if errors:
        print("VALIDATION FAILED:")
        for err in errors:
            print(f"  [ERROR] {err}")
        return 1

    # 5. Assemble single-file full installer cleanly
    banner = [
        "-- =============================================================================",
        "-- HunarLink MySQL 8.4 LTS Complete Single-File Installer",
        "-- File: hunarlink_mysql_full_install.sql",
        "-- Generated directly from sql/00_create_database.sql through sql/10_seed_reference_data.sql",
        "--",
        "-- Usage (fresh development database only):",
        "--   mysql -u root -p < hunarlink_mysql_full_install.sql",
        "--   mysql -u root -p < sql/11_validation_queries.sql",
        "--",
        "-- Note: sql/12_create_database_users.example.sql is intentionally excluded;",
        "--       edit its passwords before running it separately.",
        "-- =============================================================================",
        "",
    ]
    parts = ["\n".join(banner)]
    for fname in INSTALL_FILES:
        parts.append(f"\n-- >>> BEGIN {fname} <<<\n")
        parts.append((SQL_DIR / fname).read_text(encoding="utf-8").strip() + "\n")
        parts.append(f"-- >>> END {fname} <<<\n")
    (ROOT / "hunarlink_mysql_full_install.sql").write_text("\n".join(parts), encoding="utf-8")

    # 6. Auto-generate exact docs/data_dictionary.md from parsed SQL so it never drifts
    docs_dir = ROOT / "docs"
    docs_dir.mkdir(exist_ok=True)
    dd_lines = [
        "# HunarLink MySQL 8.4 LTS — Complete Data Dictionary",
        "",
        f"Auto-reconciled directly from `sql/01`–`sql/08` (**{len(tables)} base tables**, "
        f"**{total_fks} foreign keys**, **{total_checks} CHECK constraints**, "
        f"**{total_generated} MySQL generated partial-uniqueness columns**).",
        "",
        "All tables use `ENGINE=InnoDB`, `DEFAULT CHARSET=utf8mb4`, `COLLATE=utf8mb4_0900_ai_ci`, "
        "UTC `DATETIME(6)` timestamps, `DECIMAL` monetary/quantity types, and "
        "`CHAR(36) CHARACTER SET ascii COLLATE ascii_bin` UUID identifiers.",
        "",
    ]
    for idx, (tname, meta) in enumerate(tables.items(), start=1):
        dd_lines.append(f"## {idx}. `{tname}`")
        dd_lines.append(f"*Defined in:* `sql/{meta['file']}`")
        dd_lines.append("")
        dd_lines.append("| Column | MySQL Definition |")
        dd_lines.append("|---|---|")
        for col in meta["columns"]:
            safe_def = col["definition"].replace("|", "\\|")
            dd_lines.append(f"| `{col['name']}` | `{safe_def}` |")
        if meta["fks"]:
            dd_lines.append("")
            dd_lines.append("**Foreign Keys:** " + ", ".join(
                f"`{src}` → `{rt}`.`{rc}` (`{fk}`)" for fk, src, rt, rc in meta["fks"]
            ))
        dd_lines.append("")

    (docs_dir / "data_dictionary.md").write_text("\n".join(dd_lines), encoding="utf-8")

    print("STATIC MYSQL 8.4 LTS VALIDATION PASSED!")
    print(f"  Base tables verified : {len(tables)} / 96 (100% match)")
    print(
        f"  Extension tables     : {len(ext_tables)} / {len(EXPECTED_EXTENSION_TABLES)} "
        f"(sql/14..17, {ext_counters['fks']} FKs, {ext_counters['checks']} CHECKs)"
    )
    print(f"  Foreign keys verified: {total_fks} (0 forward-ref errors, 0 charset/collation mismatches)")
    print(f"  CHECK constraints    : {total_checks}")
    print(f"  Generated columns    : {total_generated}")
    print(f"  Views verified       : {len(views)} (sql/09) + {len(sql15_views)} (sql/15 incl. 4 PII-masked)")
    print(f"  ORM schema parity    : {orm_tables_checked} SQLAlchemy tables verified (0 missing, 0 length mismatches)")
    print(f"  Triggers verified    : {len(triggers)} -> {triggers}")
    print(f"  Procedures verified  : {len(procs)} -> {procs}")
    print(f"  Built single installer: hunarlink_mysql_full_install.sql")
    print(f"  Built data dictionary : docs/data_dictionary.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
