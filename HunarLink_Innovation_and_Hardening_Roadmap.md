# HunarLink — Revised Innovation, Truth-Gap & Hardening Plan (v2)

**Repository:** `bhaleraosamyak56-afk/hunarlink.0`  
**Branch:** `arena/aa9a6a2d-hunarlink-0` (Baseline Commit: `27d7949`, Alembic Head: `0011_align_payment_order_webhook_enums`)  
**Confirmed Scope:** **Hackathon / Hosted Staging Demo** *(Razorpay Standard Checkout in Test Mode; no third-party real-money transfers or regulated escrow operations)*

---

## 1. Core Decisions Locked In (Post-Audit Revisions)

1. **Payment Architecture — Payout Hold Ledger (Not "Escrow"):**
   - `backend/app/modules/payments/service.py:4-5` and `schemas.py:38` explicitly state HunarLink uses **Razorpay Standard Checkout** (*not escrow, not Razorpay Route split-settlement*).
   - Under India's RBI **Master Direction on Regulation of Payment Aggregators** (Sept 15, 2025), collecting funds into a platform's own bank account and holding/disbursing third-party seller proceeds is regulated PA activity (and PA escrow accounts cannot process COD collections).
   - **Action:** For this **hackathon / hosted staging demo**, strip `"escrow"` from UI, API copy, and docs. Refer to `Payout.payout_status = "ON_HOLD"` honestly as a **Protected Payout Hold Ledger (pending delivery verification)**, and record **Razorpay Route (Linked Accounts + KYC sub-merchants)** as the mandatory production path if live payouts are ever enabled.

2. **Single Commercial Fee Policy — 0% Founding-Artisan Pilot (Retail) + 5% B2B Coordination Fee:**
   - **Current contradiction verified in code:**
     - `payments/service.py:518` (retail) & `:556` (wholesale) hardcode `fee = gross * Decimal("0.05")` (5%).
     - `craftproof/service.py:173` hardcodes `platform_logistics_inr = round(price * 0.08)` (8% display-only figure inside `build_fair_craft_breakdown()`).
     - Meanwhile 11+ places in the UI, `README.md`, `seed_real_artisans.py`, and `hunarsathi-chatbot` claim `"0% / zero middleman cut"` or `"100% direct artisan payout"`.
   - **Action:**
     - Add `retail_platform_fee_rate: Decimal = Decimal("0.0000")` and `wholesale_coordination_fee_rate: Decimal = Decimal("0.0500")` to `backend/app/core/config.py`.
     - Update `payments/service.py:518` to use `settings.retail_platform_fee_rate` (`0%` pilot default) and `:556` to use `settings.wholesale_coordination_fee_rate` (`5%` B2B cluster QA/coordination fee).
     - Update the one test asserting the old 5% retail fee (`backend/tests/test_phase1_buyer_trust.py:233`, `27550.0` → `29000.0`) and add a unit test verifying fee calculation reads from `Settings`.
     - Replace absolute claims (`"100% of net craft value goes to the artisan"`, `"Middleman Cut Saved"` derived from `2.0x–2.6x` hardcoded factors) with honest pilot wording: **"0% platform commission for founding artisans during pilot"** *(gateway, GST, and shipping itemized separately)*.

3. **Catalog Pricing Reality Check (No Downward Re-Pricing):**
   - `backend/scripts/heritage_catalog_seed.json` already prices all **36 Pashmina listings from ₹18,000 to ₹2,00,000** (`hl-pash-005` is **`₹1,78,650`**), matching `app/tools/reprice.py`'s 2026 bands (`₹16,000–₹2,00,000` for Pashmina/Sozni/Kani).
   - **Real bug:** `hunarsathi-chatbot/knowledge_base.py:10-18` and `hunarsathi-chatbot/chatbot.py:328-387` still quote stale **`₹1,050–₹1,980`** Pashmina prices (contradicting both the seeded catalog and `hunarsathi-chatbot/widget.js:134` which shows `₹19,900–₹2,00,000`).
   - **Action:** Keep the catalog's `₹18,000–₹2,00,000` pricing untouched; sync `knowledge_base.py` and `chatbot.py` to match the real DB catalog and remove `"2,400+ geo-verified artisans"` overclaims.

4. **Realistic Effort & Execution Sequence (~90–120 Hours Total):**
   - Pull **Hosted Staging Deployment** and **60-Second Quick-Add + Non-GST Enrolment ID** ahead of heavier B2B features so the working live backend + rural artisan inclusion flows are demonstrable early.

---

## 2. Revised 5-Stage Implementation Roadmap

### Stage 0 — Truth Gaps, Fee Policy & Copy Reconciliation (`8–12 hours`)
**Goal:** Zero contradictions between code, UI copy, chatbot answers, tests, and `README.md`.

1. **Configurable Fee Model (`backend/app/core/config.py`, `backend/app/modules/payments/service.py`, `backend/tests/test_phase1_buyer_trust.py`):**
   - Add `retail_platform_fee_rate` (`0.0000`) and `wholesale_coordination_fee_rate` (`0.0500`) to `Settings`.
   - Use `retail_platform_fee_rate` at `payments/service.py:518` and `wholesale_coordination_fee_rate` at `:556`.
   - Update `backend/tests/test_phase1_buyer_trust.py:233` (`net_payout_amount == 29000.0`) and add a test confirming setting overrides change calculated fees.
2. **Label / Remove Display-Only Estimates (`backend/app/modules/craftproof/service.py`):**
   - Remove or clearly label `platform_logistics_inr` (`8%` at `:173`) as *"Illustrative shipping, insurance & packaging allowance (not a platform fee)"*, and mark `middleman_markup_avoided_inr` (`2.0x–2.6x` factor) as an *"Illustrative retail benchmark"* (or replace both with real payout ledger breakdowns once Stage 3 lands).
3. **Scrub `"escrow"` Overclaims & Align Fee Copy Across All 11+ Surfaces:**
   - Replace `"escrow"` with **"Protected Payout Hold (pending delivery verification)"** in:
     - `backend/app/modules/payments/service.py` / `schemas.py` / `trust/service.py` / `craftproof/service.py`
     - `app/src/components/craftproof/AdminTrustOpsTab.jsx`
     - `app/src/components/seller/SellerTrustPanel.jsx`
     - `app/src/pages/OrdersPage.jsx`
   - Update `"zero middleman cut"` / `"100% goes to the artisan"` copy to **"0% pilot platform commission (founding artisans)"** in:
     - `README.md:4`
     - `app/src/components/Footer.jsx:66,109`
     - `app/src/components/CartDrawer.jsx:213`
     - `app/src/components/sections/MarketplaceSection.jsx:146`
     - `app/src/pages/ArtisanProfilePage.jsx:902`
     - `app/src/pages/PassportPage.jsx:279`
     - `app/src/pages/portal/SellerPage.jsx:99,1052`
     - `app/src/utils/artisans.js:90`
     - `backend/scripts/seed_real_artisans.py:92`
     - `hunarsathi-chatbot/{knowledge_base.py,chatbot.py,widget.js}`
4. **Demo Data Transparency & `README.md` Modernization:**
   - Rewrite `README.md` to match reality (`app/src/state/StoreContext.jsx` is FastAPI + MySQL/SQLite-hydrated, not a `localStorage`-only prototype).
   - Add a clear **Sample / Demo Catalog Notice** on seeded workshops and ratings in `seed_real_artisans.py` and UI headers until replaced with real consented artisan records.

---

### Stage 1 — Trimmed Sprint A: Hygiene, Security Closure, GI Lock & CI Parity (`14–18 hours`)

1. **Scrub `"shahtoosh"` Across All 3 Non-Blocklist Locations + Sync Chatbot Prices:**
   - Rename `hl-pash-005` in `backend/scripts/heritage_catalog_seed.json:233` (`"Moonlit Kani-Border Changthangi Pashmina"` or `"Moonlit Heirloom Ring Pashmina"`, keeping `₹1,78,650`).
   - Remove the `"shahtoosh"` branch in `app/tools/reprice.py:68`.
   - Update `hunarsathi-chatbot/knowledge_base.py` and `hunarsathi-chatbot/chatbot.py` (`local_hunarlink_reply`) to remove `"shahtoosh"`, `"2,400+ verified J&K artisans"`, and stale `₹1,050–₹1,980` prices, matching the real catalog (`₹18,000–₹2,00,000` Pashmina range).
2. **Optional Soft Price-Sanity Flag Only (Drop Hard `BLOCK`):**
   - If added to `backend/app/modules/guardrails/rules/commercial.py`, emit **`REVIEW_REQUIRED` advisory warning only** (`COMM_LOW_CRAFT_PRICE_ADVISORY`) when a full Pashmina/Kani/Carpet listing falls unusually low relative to `app/tools/reprice.py` benchmarks (`₹15,000+` for plain handspun Pashmina). Never auto-`BLOCK`, and do **not** claim price floors prevent counterfeits (high-priced fakes remain the primary consumer harm).
3. **One-Piece = One-GI-Serial Uniqueness Lock (`Alembic 0012`):**
   - Add `gi_serial_number VARCHAR(64) NULL` + `active_gi_serial_guard` generated unique key (`IF(is_public = 1, gi_serial_number, NULL)`) on `craft_passports` (`sql/14_craftproof_and_demand_bridge.sql`, `craftproof_models.py`, `craftproof/service.py`), returning `409 Conflict` if duplicated on an active listing.
4. **Full Closure of `/api/v1/auth/check-account` Enumeration (`auth/router.py`, `schemas.py`, `ClerkBoundary.jsx`):**
   - Strip unauthenticated role-discovery fields (`exists`, `roles`, `is_buyer`, `is_artisan`, `is_admin`, `artisan_verified`, `artisan_verification_status`, `account_role`, and admin role conflict messages) from `/api/v1/auth/check-account`.
   - Enforce all role isolation strictly after verified authentication in `POST /api/v1/auth/sync` (which already validates Clerk RS256 claims and returns `403` on role mismatch), updating `ClerkBoundary.jsx` and `test_auth_sync.py`.
5. **DB-Backed Admin Lockout (`Alembic 0012`, `core_models.py`, `auth/router.py`):**
   - Add `failed_login_attempts INT NOT NULL DEFAULT 0` and `locked_until DATETIME(6) NULL` on `admin_security_state` (`sql/17_security_preferences_and_mfa.sql`). Lock `/api/v1/admin/login` for 15 minutes after 5 failed password/TOTP checks across all workers.
6. **Build & CI Parity Fixes:**
   - Remove static `portal.css` imports across `AuthPage.jsx`, `OrdersPage.jsx`, `ProfilePage.jsx`, `LoginPage.jsx`, `SellerPage.jsx`, and `AdminPage.jsx` so Vite splits CSS cleanly without upfront portal bloat.
   - Add `context.is_offline_mode()` guards to `backend/alembic/versions/0003..0008` so `alembic upgrade 0001_hunarlink_mysql_baseline:head --sql` succeeds cleanly.
   - Expand `.github/workflows/security-checks.yml` Step 9 (`mysql-84-integration`) from 5 files to **all 121 tests (`pytest backend/tests -v --tb=short`)**.

---

### Stage 2 — Hosted Staging Deployment (`10–14 hours`)
**Goal:** Replace the disconnected static GitHub Pages prototype illusion with a live, testable staging stack before building new portal flows.

- Deploy FastAPI backend + MySQL 8.4 LTS + seeded demo dataset (`seed_real_artisans.py`) + `hunarsathi-chatbot` on staging infrastructure.
- Configure `VITE_API_BASE_URL`, strict `CORS_ALLOWED_ORIGINS`, `TRUSTED_HOSTS`, Clerk Test keys, and Razorpay Test Mode credentials on the staging environment.
- Smoke-test full checkout, seller listing, CraftProof QR verification, and Admin ops end-to-end against real MySQL 8.4.

---

### Stage 3 — Pulled Forward: Rural Artisan Inclusion & Express Mobile Listing (`18–24 hours`)
**Goal:** High-impact, low-risk onboarding upgrades pulled ahead of heavy B2B workflows.

1. **60-Second Mobile Express Draft Route (`/seller/quick-add`):**
   - 4-tap mobile form (`Guild` → `2 Photos` → `Title` → `Price`) saving directly into `DRAFT` status via `storefront/router.py`, letting artisans complete GI serials/dimensions later before ASIGS review.
2. **Non-GST Tax Declaration & Enrolment ID (`Alembic 0013`):**
   - Under India's **CBIC Notification No. 34/2023 & 37/2023** (also used by Indiahandmade), unregistered intra-state e-commerce goods suppliers obtain a GST Portal **Enrolment Number / Enrolment ID** using PAN (restricted to intra-state sales under registration thresholds).
   - Add `tax_registration_type ENUM('GSTIN', 'ENROLMENT_ID', 'DECLARED_EXEMPT') NULL DEFAULT NULL` and `enrolment_id_masked VARCHAR(64) NULL` to `seller_profiles` (`sql/02_sellers_and_verification.sql`, `core_models.py`).
   - Leave default **`NULL` (undeclared)**—never assume `EXEMPT_ARTISAN` automatically—and require explicit onboarding declaration plus intra-state scope validation for `ENROLMENT_ID`.
3. **Bilingual Seller Studio (`English` / `اردو` / `کٲشُر` / `हिन्दी`) + Audio Prompts:**
   - Static verified translation dictionary (`app/src/data/sellerLocales.js`) for onboarding fields, verification states, and listing steps with optional Web Speech / pre-recorded `.mp3` field prompts (`app/public/audio/seller/`).

---

### Stage 4 — Sprint B: Two-Sided Dispatch Evidence, Time-Boxed Hold & Real Payout Ledger (`20–26 hours`)
**Goal:** Protect both buyer and artisan symmetrically without enabling buyer griefing.

1. **Database Schema (`Alembic 0014`):**
   - `seller_fulfilment_groups`: `dispatch_seal_serial`, `dispatch_weight_grams`, `dispatch_photo_scan_id` (`FK -> file_security_scans.id ON DELETE SET NULL`), `dispatched_at`.
   - `craft_unboxing_verifications`: `reported_weight_grams`, `dispute_hold_expires_at DATETIME(6) NULL`, `custody_evidence_summary VARCHAR(500)`.
   - `craft_passports`: `craft_contributors_json JSON NULL` (up to 4 makers: Spinner, Weaver, Embroiderer/Carver, Finisher).
2. **Anti-Abuse Rules for Buyer Holds:**
   - **Mandatory Buyer Photo Proof:** Reject `seal_intact=False` or `SERIAL_MISMATCH` dispute holds unless `photo_scan_id` is uploaded and passes security scan.
   - **Soft Evidence Only for Weight:** Log weight delta between dispatch and unboxing for Admin inspection; **do not** auto-freeze payouts on a strict `±5%` weight rule (natural moisture & archival box variance).
   - **Time-Boxed Hold SLA (`dispute_hold_expires_at`, e.g., 7 days):** Prevents indefinite buyer freezes; unreviewed or resolved holds transition cleanly under Admin/SLA workflow.
   - **Side-by-Side Admin Comparator (`AdminTrustOpsTab.jsx`):** Render Seller Dispatch Photo alongside Buyer Unboxing Photo above Hold/Release controls.
3. **Verified Rupee Payout Ledger (`PassportPage.jsx`, `OrdersPage.jsx`):**
   - Replace pre-purchase guesses on paid orders with real DB values (`gross_paid_inr`, `gst_tax_inr`, `shipping_insurance_inr`, `gateway_fee_inr`, `platform_fee_inr` = ₹0 pilot retail, `net_artisan_payout_inr`, `payout_status`).

---

### Stage 5 — Sprint C: Demand Bridge Milestones & B2B Split Ledger (`20–24 hours`)
**Goal:** Live workshop coordination visibility for corporate/hospitality B2B buyers.

- **`demand_cluster_milestones` (`Alembic 0015`):** Stage updates (`RAW_MATERIAL`, `ON_LOOM`, `FINISHING`, `GI_LAB_QC`, `READY_FOR_DISPATCH`), `units_completed`, optional photo scan, rolled up into buyer progress (`GET /api/v1/demand-bridge/requests/{id}/progress`).
- **Explicit B2B Coordination Fee:** Record `coordination_fee_rate` (`0.0500`) and `coordination_fee_amount` on wholesale orders/RFQs, computing proportional `Payout` obligation ledger entries per participating workshop weighted by `allocated_quantity` *(strictly as a ledger in demo mode; routed via Razorpay Route only if upgraded to live production money flows)*.

---

## 3. Explicitly Rejected Features (Anti-Roadmap)

1. **Blockchain / NFT Craft Passports:** Zero practical benefit over HMAC-SHA256 QR signatures + single-serial DB locks + payout holds.
2. **Phone-Camera AI "Pashmina Authenticity Scanner":** Smartphone lenses cannot measure 12–16µm fiber diameter or distinguish high-grade viscose/cashmere blends.
3. **3D / VR Loom Tours:** High asset cost with low buyer utility.
4. **Live Customs / CITES Export Automation & Official WhatsApp Business API Bot:** Deferred until domestic staging flows and real artisan cohorts are proven.

---

## 4. Verification Gates (Required Per Stage)

```bash
/home/user/hunarlink.0/.venv/bin/python hunarlink-database/tools/validate_sql_static.py
PYTHONPATH=backend /home/user/hunarlink.0/.venv/bin/alembic -c backend/alembic.ini heads
PYTHONPATH=backend /home/user/hunarlink.0/.venv/bin/alembic -c backend/alembic.ini upgrade 0001_hunarlink_mysql_baseline:head --sql > /dev/null
/home/user/hunarlink.0/.venv/bin/pytest -v backend/tests
npm run build:root --prefix app
/home/user/hunarlink.0/.venv/bin/python app/tools/make_variants.py --check
```
- **GitHub Actions (`security-checks.yml`):** All 5 jobs green, with `mysql-84-integration` executing all **121+ backend tests** against MySQL 8.4 LTS.
