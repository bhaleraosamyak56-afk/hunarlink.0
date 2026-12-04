# HunarLink Backend (`FastAPI` + `SQLAlchemy 2.x` + `Alembic` + `MySQL 8.4 LTS`)

Standalone-ready backend implementing:
1. **ASIGS (Advanced Seller Input Guardrail System)** across all 10 server-side layers for Direct Sellers, Suppliers, Wholesale Dealers, Private Documents, GI vs Non-GI Verification, Commercial Validation, Inventory Isolation, Duplicate Escalation, Ownership/State Machines, and the Admin Guardrail Center.
2. **Razorpay Standard Checkout Payment Gateway** for India (`INR`) Retail and Wholesale orders, with server-side `Decimal` -> integer paise recalculation, HMAC SHA-256 verification, raw-body idempotent webhooks, permissioned full/partial refunds, and strict separation from COD and Supplier-to-Dealer procurement obligations.

> **Important Honesty & Readiness Notice**
> - Automated tests (`pytest`) run against an isolated SQLite in-memory database derived from the MySQL-aligned SQLAlchemy models and a mocked Razorpay client (`FakeRazorpayGateway`).
> - Passing mocked tests proves application logic, validation, signatures, idempotency, and RBAC — it does **not** replace running migrations against a live **MySQL 8.4 LTS** instance or completing end-to-end **Razorpay Test Mode** and **Live Mode** verification with real merchant credentials.
> - Razorpay **Standard Checkout** is **not** escrow and **not** Razorpay Route automated split settlement.

---

## 1. Directory Structure

```text
backend/
├── alembic.ini
├── alembic/
│   ├── env.py
│   └── versions/
│       ├── 0001_hunarlink_mysql_baseline.py   # Anchors the 95-table MySQL baseline
│       └── 0002_add_asigs_guardrail_tables.py # Adds 6 ASIGS guardrail tables
├── app/
│   ├── main.py                                # FastAPI app, CORS allowlist, headers, routers
│   ├── core/
│   │   ├── config.py                          # Pydantic-settings + safe SQLAlchemy URL.create()
│   │   ├── database.py                        # Sync SQLAlchemy 2.x engine + SessionLocal
│   │   ├── auth.py                            # Clerk RS256 JWKS auth + MySQL RBAC lookup
│   │   ├── security.py                        # Correlation IDs, headers, redaction, rate limiter
│   │   └── audit.py                           # Append-only audit_logs writer
│   ├── models/
│   │   ├── base.py                            # UUIDChar (CHAR(36) ascii_bin), UTCDateTime
│   │   ├── core_models.py                     # MySQL 8.4 baseline tables (Modules A–H)
│   │   └── guardrail_models.py                # 6 ASIGS tables
│   ├── integrations/razorpay/
│   │   ├── client.py                          # Official razorpay SDK wrapper + timeouts
│   │   ├── signatures.py                      # Constant-time Checkout & Webhook HMAC SHA-256
│   │   ├── schemas.py                         # Exact Decimal rupees <-> integer paise
│   │   └── exceptions.py                      # Timeout / Gateway / Signature errors
│   └── modules/
│       ├── guardrails/                        # Layers 1–10 + Admin Guardrail Center
│       └── payments/                          # Checkout, Verify, Webhook, Refunds, Admin Ops
├── docs/
│   ├── asigs_guardrails_architecture.md
│   └── payments/                              # 8 Razorpay engineering & go-live docs
├── tests/
│   ├── conftest.py
│   ├── test_asigs_guardrails.py               # 21 ASIGS automated tests
│   └── test_razorpay_payments.py              # 30 Razorpay automated tests
├── .env.example
├── pytest.ini
└── requirements.txt
```

---

## 2. Quick Start (Local Development & Testing)

### Install Dependencies
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
```

### Run Automated Test Suite (51 Tests)
```bash
cd backend
pytest -v
```

### Verify MySQL 8.4 LTS Alembic DDL Offline (No Live DB Needed)
```bash
cd backend
alembic upgrade 0001_hunarlink_mysql_baseline:head --sql
```

### Apply to a Live MySQL 8.4 LTS Database
1. First install the 95-table baseline schema from `../hunarlink-database/hunarlink_mysql_full_install.sql`.
2. Copy `backend/.env.example` to `backend/.env` and set real MySQL, Clerk, and Razorpay **Test Mode** credentials.
3. Stamp the baseline and apply the 6 ASIGS guardrail tables:
```bash
cd backend
alembic stamp 0001_hunarlink_mysql_baseline
alembic upgrade head
```

### Run the FastAPI Server
```bash
cd backend
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

> **The `cd backend` is required.** The repository root also has an `app/` folder,
> but it is the Vite/React frontend source. Running `uvicorn app.main:app` from the
> root resolves `app` to that frontend folder and fails with
> `Error loading ASGI app. Could not import module "app.main"` — a message that
> looks like a missing file but only means "wrong directory". If you must start
> from the root, add `--app-dir backend`:
>
> ```bash
> uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000 --reload
> ```
>
> `backend/.env` is read by absolute path, so settings do not change with the
> directory you launch from, and relative `PRIVATE_STORAGE_DIR` paths resolve
> under `backend/` rather than wherever the shell happened to be.

### TiDB Cloud Connection (Local App, Remote Database)

The SQLAlchemy URL already uses the MySQL wire protocol through PyMySQL. For a TiDB
Cloud cluster, use the connection values from its **Connect → PyMySQL** panel in
`backend/.env`: `MYSQL_HOST`, `MYSQL_PORT=4000`, `MYSQL_USER`, `MYSQL_PASSWORD`, and
`MYSQL_DATABASE`. Download the cluster CA certificate and set `MYSQL_SSL_CA` to its local
path; keep `MYSQL_SSL_VERIFY_CERT=true` and `MYSQL_SSL_VERIFY_IDENTITY=true`. The
application will establish a CA- and hostname-verified TLS connection. Never put these
credentials or certificates in frontend `VITE_*` variables or commit `backend/.env`.
Development-mode schema bootstrap helpers run only against local MySQL or SQLite; they are
skipped for remote MySQL-compatible endpoints such as TiDB Cloud to avoid implicit DDL on a
shared cloud database. Apply schema changes deliberately before cutover.

**Do not point the app at the new cluster until a backup, schema compatibility review,
and data migration are complete.** This repository's MySQL installer contains triggers,
stored procedures, and a FULLTEXT index in `hunarlink-database/sql/09_mysql_indexes_triggers_views_procedures.sql`; TiDB does not support triggers or stored procedures, and FULLTEXT support depends on the TiDB Cloud offering/region. These objects need an explicit replacement/omission plan before import. The existing Alembic baseline is not a turnkey MySQL-to-TiDB schema converter. Test migration on a separate TiDB database, validate row counts and application workflows, then perform the cutover. The read-only `python scripts/verify_tidb_migration_counts.py` helper prompts for both databases' credentials (passwords are hidden) and compares exact row counts for every base table plus view counts; resolve any differences before cutover. TiDB's compatibility catalog also marks MySQL 8.4 as experimental for the DM migration source path on supported versions; verify the target/version and chosen migration tool before relying on it.

---

## 3. Core API Surface (`/api/v1`)

| Domain | Method & Path | Access |
|---|---|---|
| Health | `GET /healthz`, `GET /readyz` | Public (redacted, zero secrets) |
| Seller Guardrails | `POST /api/v1/seller/listings/validate`, `POST /api/v1/seller/listings` | Clerk JWT + `DIRECT_SELLER` |
| Supplier Guardrails | `POST /api/v1/supplier/lots/validate`, `POST /api/v1/supplier/lots`, `GET /api/v1/supplier/lots/{lot_id}` | Clerk JWT + `SUPPLIER` (owner or admin) |
| Dealer Guardrails | `POST /api/v1/dealer/profile/validate`, `POST /api/v1/dealer/wholesale-listings/validate`, `POST /api/v1/dealer/assignments/{id}/respond` | Clerk JWT + `DEALER` |
| Document Security | `POST /api/v1/guardrails/documents/upload`, `GET /api/v1/guardrails/documents/{scan_id}` | Clerk JWT (owner or authorized Admin) |
| GI Verification Gate | `POST /api/v1/guardrails/verification/assess` | Clerk JWT (owner or reviewer; deterministic GI vs Non-GI human review routing) |
| Admin Guardrails | `GET /api/v1/admin/guardrail/cases`, `GET /api/v1/admin/guardrail/cases/{id}`, `POST /api/v1/admin/guardrail/cases/{id}/decision`, `GET /api/v1/admin/guardrail/rules` | Clerk JWT + Admin RBAC (`guardrails.read` / `guardrails.decide`) |
| Razorpay Checkout | `POST /api/v1/payments/razorpay/create-order`, `POST /api/v1/payments/razorpay/verify` | Clerk JWT (order owner) |
| Payment Status | `GET /api/v1/payments/{payment_id}`, `GET /api/v1/orders/{order_scope}/{order_id}/payment-status` | Clerk JWT (payer or Admin) |
| Razorpay Webhook | `POST /api/v1/webhooks/razorpay` | Raw-body HMAC SHA-256 (`RAZORPAY_WEBHOOK_SECRET`) + `x-razorpay-event-id` |
| Refunds | `POST /api/v1/payments/{payment_id}/refund` | Clerk JWT + Admin RBAC (`payments.refund`) |
| Admin Payments | `GET /api/v1/admin/payments`, `GET /api/v1/admin/payments/{id}`, `GET /api/v1/admin/payment-webhooks`, `GET /api/v1/admin/refunds` | Clerk JWT + Admin RBAC (`payments.read`) |
