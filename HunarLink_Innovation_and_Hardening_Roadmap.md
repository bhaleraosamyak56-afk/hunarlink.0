# HunarLink — Innovation, Hardening & Differentiation Execution Plan

**Repository:** `bhaleraosamyak56-afk/hunarlink.0`  
**Branch:** `arena/aa9a6a2d-hunarlink-0` (Baseline Commit: `27d7949`, Alembic Head: `0011_align_payment_order_webhook_enums`)  
**Target:** Transform HunarLink from a hardened regional e-commerce marketplace into a defensible, domain-authentic operating system for **escrow-enforced Kashmiri craft provenance**, **multi-artisan B2B cluster fulfillment**, and **rural artisan inclusion**.

---

## 1. Executive Summary & Baseline Snapshot

### Verified Current Baseline (`27d7949`)
- **Backend Test Suite:** `121 / 121` passed locally with `PRAGMA foreign_keys=ON`.
- **MySQL 8.4 CI (`46305429669`):** All 5 checks passing (`GitGuardian`, `frontend-build-and-static-audit`, `backend-security-and-schema`, `playwright-route-and-a11y`, `mysql-84-integration` with `sql/00..17`, `vw_masked_*`, Alembic `0001..0011`, and 72 live MySQL tests).
- **Strongest Existing Assets:**
  1. **10-Layer ASIGS Guardrails** (`backend/app/modules/guardrails/`) preventing seller GI self-approval, magic-byte file spoofing, contraband terms, and inventory overselling.
  2. **CraftProof Unboxing-to-Escrow Lock** (`backend/app/modules/craftproof/`, `backend/app/modules/trust/`) holding `Payout` settlement (`ON_HOLD`) whenever unboxing seal/serial verification fails.
  3. **Demand Bridge Cluster Pooling** (`backend/app/modules/demand_bridge/`) deterministically splitting oversized B2B orders across multiple Kashmiri artisan workshops.

### Critical Innovation & Readiness Gaps to Close
1. **Domain Credibility Contradictions:** `backend/scripts/heritage_catalog_seed.json:233` (`hl-pash-005`) and `hunarsathi-chatbot/knowledge_base.py:14` still contain `"Moonlit Shahtoosh-Grade Pashmina"` (contradicting `content_moderation.py:234`'s *shahtoosh* wildlife ban) and unrealistically low Pashmina prices (`₹1,050–₹1,980`), which signal counterfeit pricing in real-world markets.
2. **One-Sided Custody:** Buyer unboxing verification exists, but sellers lack pre-dispatch parcel weight & GI-seal photo evidence, leaving artisans exposed to fraudulent return/swap claims.
3. **Hardcoded Fair-Craft Estimates:** `build_fair_craft_breakdown()` (`craftproof/service.py:155`) shows category defaults instead of real transaction payout splits, and invisible spinners/embroiderers receive no attribution.
4. **Static Demand Bridge:** Cluster offers can be dispatched, but B2B buyers lack live multi-workshop loom milestone tracking and automatic proportional payout splits.
5. **Onboarding & Security/CI Gaps:** English-only `SellerPage.jsx` / `AuthPage.jsx`, GST-centric seller onboarding, unauthenticated role disclosure in `/api/v1/auth/check-account`, in-memory rate limiters without DB admin lockout, `portal.css` static-import bundling (`243 KB` CSS upfront), and 49 of 121 backend tests not yet running inside MySQL 8.4 CI.

---

## 2. Strategic Positioning & Business Model Shift

| Dimension | Old Positioning (Commoditized) | New Positioning (Defensible Moat) |
|---|---|---|
| **Core Claim** | "0% middleman + QR code GI tag" *(already offered by Indiahandmade & CDI Srinagar)* | **"Escrow-Enforced Physical Custody + Pooled Valley Workshop Capacity"** |
| **Buyer Trust** | Static badges + category estimates | **Two-sided Dispatch-to-Unboxing Seal Lock + Real Rupee Payout Split Ledger** |
| **Artisan Access** | English multi-field Seller Studio + GST expectation | **Non-GST Enrolment ID + 60s Mobile Express Draft + Bilingual Kashmiri/Urdu Prompts** |
| **Revenue Model** | Unclear ("0% free everything") | **0% commission on direct retail crafts**; explicit **4–6% B2B Cluster Coordination & QA Escrow Fee** paid by corporate/hospitality buyers |

---

## 3. Detailed 4-Sprint Implementation Plan

### Sprint A — Authenticity Economics, Seed Hygiene & Security/CI Parity
**Estimated Effort:** `10–14 hours` | **Risk:** Low | **Demo Impact:** High

#### A1. Scrub Seed Contradictions & Unrealistic Pricing
- **Files:**
  - `backend/scripts/heritage_catalog_seed.json`
  - `backend/scripts/seed_real_artisans.py`
  - `hunarsathi-chatbot/knowledge_base.py`
- **Changes:**
  - Rename `hl-pash-005` (`"Moonlit Shahtoosh-Grade Pashmina"`) to a legal, heritage-accurate title (e.g., `"Moonlit Kani-Border Changthangi Pashmina"`), and confirm zero occurrences of `"shahtoosh"` remain outside guardrail blocklists and negative tests.
  - Re-price pure handspun Changthangi Pashmina / Kani shawls to realistic handloom tiers (`₹7,500–₹48,000+`), keeping lower-priced accessories clearly titled as wool blends, stoles, or papier-mâché (`₹500–₹3,500`).
  - Update `hunarsathi-chatbot/knowledge_base.py` price bands and examples to stay 100% consistent with seeded DB values.

#### A2. ASIGS Economic Counterfeit Floor Rule
- **Files:**
  - `backend/app/modules/guardrails/rules/commercial.py`
  - `backend/app/modules/guardrails/repository.py`
  - `backend/app/modules/guardrails/service.py`
- **Implementation:**
  - Add `validate_craft_authenticity_floor(...)`:
    - Inspect normalized category/title (`pashmina`, `kani`, `sozni`, `hand-knotted silk carpet`) and `requested_gi_status`.
    - Enforce deterministic floor thresholds (configurable in `Settings` or DB rule params), e.g.:
      - Pure handspun/handwoven Pashmina shawl (excluding `"blend"`, `"stole"`, `"muffler"`): minimum `₹6,000`.
      - Kani Jamawar shawl: minimum `₹12,000`.
      - Silk-on-silk hand-knotted carpet: minimum `₹15,000`.
    - If `selling_price < floor`:
      - Emit `BLOCK` (`COMM_GI_PRICE_FLOOR_VIOLATION`) if `requested_gi_status` claims GI authenticity (`GI_VERIFIED` / `PENDING_REVIEW` with pure handloom claim).
      - Emit `REVIEW_REQUIRED` (`COMM_BELOW_CRAFT_LABOR_FLOOR`) otherwise so human reviewers stop power-loom dumps without auto-banning genuine discounts/samples.

#### A3. One-Piece = One-GI-Serial Uniqueness Lock (`Alembic 0012`)
- **Files:**
  - `hunarlink-database/sql/14_craftproof_and_demand_bridge.sql` (and parity script if additive)
  - `backend/alembic/versions/0012_add_gi_serial_uniqueness.py`
  - `backend/app/models/craftproof_models.py`
  - `backend/app/modules/craftproof/service.py`
- **Database Schema (`0012`):**
  - Add to `craft_passports`:
    - `gi_serial_number VARCHAR(64) NULL`
    - `active_gi_serial_guard VARCHAR(64) GENERATED ALWAYS AS (IF(is_public = 1, gi_serial_number, NULL)) STORED` (MySQL 8.4) + `UNIQUE KEY uq_craft_passports_active_gi_serial (active_gi_serial_guard)`.
  - Enforce uniqueness in `craftproof/service.py` across SQLite and MySQL (returning HTTP `409 Conflict` if an active listing already holds that GI serial).

#### A4. Security, Build & CI Hardening Quick Wins
- **Role Enumeration Fix (`backend/app/modules/auth/router.py:424`):**
  - In `POST /api/v1/auth/check-account`, never disclose `"This email belongs to an Administrator account"` or reveal specific target portal URLs to unauthenticated callers. Return a generic role-mismatch or standard invalid-login prompt.
- **DB-Backed Admin Lockout (`backend/app/models/core_models.py`, `backend/app/modules/auth/router.py`, `hunarlink-database/sql/17_security_preferences_and_mfa.sql`, `Alembic 0012` or `0013`):**
  - Add `failed_login_attempts INT NOT NULL DEFAULT 0` and `locked_until DATETIME(6) NULL` on `admin_security_state`.
  - Increment on failed password/TOTP checks (lock for 15 minutes after 5 consecutive failures across any worker/IP) and reset to `0` on valid login.
- **Full MySQL 8.4 CI Coverage (`.github/workflows/security-checks.yml`):**
  - Change Step 9 of `mysql-84-integration` to run **all 8 test modules (`pytest backend/tests -v --tb=short`)**, ensuring `test_auth_sync.py`, `test_asigs_guardrails.py`, and `test_phase1_buyer_trust.py` execute on live MySQL 8.4 too.
- **Fix Vite `portal.css` Chunk Splitting (`app/src/pages/`):**
  - Remove redundant static `import '../styles/portal.css'` / `'../../styles/portal.css'` from `AuthPage.jsx`, `OrdersPage.jsx`, `ProfilePage.jsx`, `LoginPage.jsx`, `SellerPage.jsx`, and `AdminPage.jsx` (or load via a tiny shared `usePortalStyles` / lazy wrapper in `App.jsx`) so storefront visitors stop downloading admin/portal CSS upfront.
- **Offline Alembic SQL Guard (`backend/alembic/versions/0003..0008`):**
  - Align `0003`–`0008` with `0010`/`0011` (`offline = context.is_offline_mode(); insp = None if offline else sa.inspect(bind)`) so `alembic upgrade 0001_hunarlink_mysql_baseline:head --sql` generates clean DDL without `MockConnection` errors.

#### Sprint A Acceptance Criteria
- `pytest backend/tests` passes **100%** locally and inside `mysql-84-integration` CI.
- `validate_sql_static.py` passes with 0 mismatches.
- Submitting `"Pure Handspun Pashmina Shawl"` at `₹1,200` is blocked/escalated by ASIGS (`COMM_BELOW_CRAFT_LABOR_FLOOR`).
- Reusing a GI serial across two active `CraftPassport` records returns `409 Conflict`.
- `npm run build:root --prefix app` builds without `[INEFFECTIVE_DYNAMIC_IMPORT]` on `portal.css`.

---

### Sprint B — Two-Sided Dispatch-to-Unboxing Custody Seal & Real Payout Split Ledger
**Estimated Effort:** `18–22 hours` | **Risk:** Medium | **Demo Impact:** Very High

#### B1. Database Schema (`Alembic 0013_add_dispatch_custody_and_contributors.py`)
- **Extend `seller_fulfilment_groups` (`05_inventory_and_retail.sql`, `core_models.py:568`):**
  - `dispatch_seal_serial VARCHAR(64) NULL`
  - `dispatch_weight_grams INT NULL`
  - `dispatch_photo_scan_id CHAR(36) NULL` (`FK -> file_security_scans.id ON DELETE SET NULL`)
  - `dispatched_at DATETIME(6) NULL`
- **Extend `craft_unboxing_verifications` (`14_craftproof_and_demand_bridge.sql`, `craftproof_models.py:233`):**
  - `reported_weight_grams INT NULL`
  - `weight_match_ok TINYINT(1) NULL`
  - `custody_mismatch_reason VARCHAR(500) NULL`
- **Extend `craft_passports` (`14_craftproof_and_demand_bridge.sql`, `craftproof_models.py:39`):**
  - `craft_contributors_json JSON NULL` *(list of `{role, name, district, share_pct}` up to 4 makers: Spinner, Weaver, Embroiderer/Carver, Finisher)*

#### B2. Backend Dispatch Custody & Escrow Release Rules
- **Endpoint (`backend/app/modules/trust/router.py` & `service.py`):**
  - `POST /api/v1/seller/orders/{fulfilment_group_id}/dispatch-custody` (`DIRECT_SELLER` ownership check):
    - Accepts `{ dispatch_seal_serial, dispatch_weight_grams, dispatch_photo_scan_id }`.
    - Validates `dispatch_photo_scan_id` exists, belongs to seller, and passed magic-byte / ClamAV checks (`file_security_scans`).
    - Records dispatch custody proof and advances `fulfilment_status` to `SHIPPED`.
- **Enhanced Unboxing Check (`backend/app/modules/craftproof/service.py:918`):**
  - Cross-check `entered_serial` against `seller_fulfilment_groups.dispatch_seal_serial` (if recorded) AND `CraftPassport.serial_number`, plus optional `reported_weight_grams` tolerance (`±5%`).
  - **Both pass + `seal_intact=True`:** Mark `VERIFIED_AUTHENTIC`, unblock `Payout` for settlement (`payout_status` eligible), and record audit trail.
  - **Mismatch or `seal_intact=False`:** Mark `DISPUTE_HOLD`, place `Payout` on `ON_HOLD` automatically, attach `custody_mismatch_reason`, and expose both **Seller Dispatch Photo** and **Buyer Unboxing Photo** in `GET /api/v1/admin/payouts`.

#### B3. Real Rupee Split Ledger (Replace Hardcoded Fair-Craft Estimates)
- **Backend (`backend/app/modules/trust/service.py`, `backend/app/modules/storefront/router.py`):**
  - Add `compute_order_payout_split(order, fulfilment_group, payout)` returning real DB ledger figures:
    - `gross_paid_inr`
    - `gst_tax_inr`
    - `shipping_insurance_inr`
    - `gateway_fee_inr`
    - `net_artisan_payout_inr`
    - `payout_status` (`ON_HOLD`, `PENDING`, `PROCESSING`, `PAID`) + `payout_reference` / `utr_reference`
- **Frontend (`app/src/pages/PassportPage.jsx`, `app/src/pages/OrdersPage.jsx`, `app/src/pages/portal/SellerPage.jsx`, `app/src/components/craftproof/AdminTrustOpsTab.jsx`):**
  - Seller Orders tab: add **Record Dispatch Custody & Seal** modal (weight, serial, scale photo).
  - Buyer `PassportPage.jsx` & `OrdersPage.jsx`:
    - Display `"Dispatch Custody Verified"` timestamp + weight/serial badge before delivery.
    - Display **Craft Lineage** contributors (Spinner, Weaver, Embroiderer) on `PassportPage.jsx`.
    - Label pre-purchase breakdown `"Estimated Craft Cost Split"` and post-purchase breakdown `"Verified Rupee Payout Ledger"`.
  - Admin `AdminTrustOpsTab.jsx`: render side-by-side **Dispatch Photo vs. Unboxing Photo** dispute comparator above **Hold / Release & Settle**.

#### Sprint B Acceptance Criteria
- Seller cannot move a high-value verified order to `SHIPPED` via the custody endpoint without valid `dispatch_photo_scan_id` and `dispatch_seal_serial`.
- Unboxing with matching serial + intact seal clears payout readiness; tampered seal or mismatched serial places `Payout.payout_status == 'ON_HOLD'` and surfaces both photos to Admin.
- Paid orders show real `Payout` rupee amounts instead of hardcoded estimates.

---

### Sprint C — Demand Bridge Cluster Milestones, Split Settlements & B2B Economics
**Estimated Effort:** `20–25 hours` | **Risk:** Medium | **Demo Impact:** Very High

#### C1. Database Schema (`Alembic 0014_add_demand_cluster_milestones.py`)
- **Create `demand_cluster_milestones` (`hunarlink-database/sql/14_craftproof_and_demand_bridge.sql`):**
  - `id CHAR(36)` PK
  - `demand_match_id CHAR(36)` (`FK -> demand_artisan_matches.id ON DELETE CASCADE`)
  - `stage ENUM('RAW_MATERIAL', 'ON_LOOM', 'FINISHING', 'GI_LAB_QC', 'READY_FOR_DISPATCH')`
  - `units_completed INT NOT NULL DEFAULT 0`
  - `notes VARCHAR(500) NULL`
  - `evidence_scan_id CHAR(36) NULL` (`FK -> file_security_scans.id ON DELETE SET NULL`)
  - `updated_by_user_id CHAR(36)` (`FK -> users.id`)
  - `created_at DATETIME(6)`, `updated_at DATETIME(6)`
- **Extend `wholesale_orders` / `wholesale_rfqs` (`06_wholesale_marketplace.sql`):**
  - Add `coordination_fee_rate DECIMAL(5,4) NOT NULL DEFAULT 0.0500` and `coordination_fee_amount DECIMAL(14,2) NOT NULL DEFAULT 0.00` (transparently billed to B2B corporate buyers, keeping artisan retail commission at `0%`).

#### C2. Backend Cluster Production & Split Payout Engine
- **Files:** `backend/app/modules/demand_bridge/router.py`, `matcher.py`, `backend/app/modules/trust/service.py`
- **Endpoints:**
  - `POST /api/v1/seller/demand-offers/{match_id}/milestones`: Artisan updates stage & completed units (`<= allocated_quantity`).
  - `GET /api/v1/demand-bridge/requests/{request_id}/progress`: Returns live cluster roll-up (`e.g., 78 / 100 units across 3 workshops`, stage breakdown per workshop, anonymized workshop districts).
  - **Proportional Split Settlement (`trust/service.py`):** When a pooled B2B `WholesaleOrder` payment is verified/settled, generate separate `Payout` rows for each accepted cluster `SellerProfile` weighted by `allocated_quantity / total_allocated_quantity * net_artisan_pool`.

#### C3. Frontend B2B & Seller Cluster Views
- **`app/src/components/seller/ClusterOffersPanel.jsx`:** Add milestone stage selector + units completed slider/input + workshop photo upload.
- **`app/src/components/wholesale/DemandBridgePanel.jsx` & `B2BQuotesPanel.jsx`:** Show live **Cluster Loom Progress Bar** + itemized B2B quote breakdown (`Artisan Production Pool` + `5% Cluster QA & Escrow Coordination Fee`).

#### Sprint C Acceptance Criteria
- A 100-unit B2B request splits across ≥2 workshops, each workshop logs milestone units independently, buyer progress rolls up accurately, and settlement creates proportional `Payout` rows for every participating artisan.

---

### Sprint D — Rural Artisan Inclusion (Non-GST Enrolment, Multilingual Studio & Express Drafts)
**Estimated Effort:** `14–18 hours` | **Risk:** Low–Medium | **Demo Impact:** High

#### D1. Non-GST Enrolment ID Path (`Alembic 0015_add_seller_tax_registration_type.py`)
- **Database (`02_sellers_and_verification.sql`, `core_models.py`):**
  - Add `tax_registration_type ENUM('GSTIN', 'ENROLMENT_ID', 'EXEMPT_ARTISAN') NOT NULL DEFAULT 'EXEMPT_ARTISAN'` and `enrolment_id_masked VARCHAR(64) NULL` to `seller_profiles`.
  - Allow artisans without a GSTIN to onboard using a Government Enrolment ID / Artisan Pehchan ID cleanly (scoped to intra-state / exempt thresholds per Indian tax rules).

#### D2. Bilingual Seller Studio (`English` / `اردو` / `کٲشُر` / `हिन्दी`) + Audio Prompts
- **Files:** `app/src/data/sellerLocales.js`, `app/src/pages/portal/SellerPage.jsx`, `app/src/pages/AuthPage.jsx`
- **Implementation:**
  - Static verified translation dictionary covering onboarding fields, verification status labels, pricing hints, and custody instructions.
  - Per-field `"Listen"` button using Web Speech API (with short pre-recorded `.opus`/`.mp3` fallback clips in `app/public/audio/seller/`), zero external ASR/LLM dependency.

#### D3. 60-Second Mobile Express Draft Route (`/seller/quick-add`)
- **Files:** `app/src/pages/portal/QuickAddListingPage.jsx`, `app/src/App.jsx`, `backend/app/modules/storefront/router.py`
- **Implementation:**
  - Mobile-first 4-tap workflow: Guild selector → 2 photos → Title/Voice note → Price → saves listing in `DRAFT` status.
  - Allows artisan or cluster coordinator to complete optional dimensions/GI serial later before submitting to ASIGS `PENDING_APPROVAL`.

---

## 4. Explicitly Rejected Features (Anti-Roadmap)

Do **not** invest sprint time in the following—they fail cost-benefit and technical stress tests:
1. **Blockchain / NFT Craft Passports:** Adds wallet complexity and gas/sync risk while solving nothing beyond what HMAC-SHA256 QR signatures, single-serial DB locks, and escrow holds already guarantee.
2. **Phone-Camera AI "Pashmina Authenticity Scanner":** Standard smartphone optics cannot reliably measure 12–16µm fiber diameter or distinguish high-grade synthetic blends; pitching this invites justified skepticism from craft experts and technical judges.
3. **3D / VR Loom Tours:** High asset production cost with negligible conversion impact.
4. **Live International Customs / CITES Automation & Official WhatsApp Business API Bot (Pre-MVP):** Defer until domestic INR flows, cluster milestones, and real CDI/PTQCC pilot partnerships are proven.

---

## 5. Verification & Release Gate Checklist

Before merging any sprint PR to `main`, verify all gates pass end-to-end:

1. **Database & Migration Parity:**
   ```bash
   /home/user/hunarlink.0/.venv/bin/python hunarlink-database/tools/validate_sql_static.py
   PYTHONPATH=backend /home/user/hunarlink.0/.venv/bin/alembic -c backend/alembic.ini heads
   PYTHONPATH=backend /home/user/hunarlink.0/.venv/bin/alembic -c backend/alembic.ini upgrade 0001_hunarlink_mysql_baseline:head --sql > /dev/null
   ```
2. **Backend Full Suite (SQLite FK-ON + Live MySQL 8.4 CI):**
   ```bash
   /home/user/hunarlink.0/.venv/bin/pytest -v backend/tests
   ```
3. **Frontend Production Build, Media & Static Security Checks:**
   ```bash
   npm run build:root --prefix app
   /home/user/hunarlink.0/.venv/bin/python app/tools/make_variants.py --check
   ```
4. **GitHub Actions Full Pipeline:**
   - `GitGuardian Security Checks`
   - `frontend-build-and-static-audit`
   - `backend-security-and-schema`
   - `playwright-route-and-a11y`
   - `mysql-84-integration` (must execute **all 121 backend tests** against MySQL 8.4 LTS)
