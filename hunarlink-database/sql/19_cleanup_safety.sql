-- ============================================================================
-- 19_cleanup_safety.sql
--
-- Run these BEFORE deleting retired products by hand. Each block is one
-- statement, so Ctrl/⌘ + Enter runs it on its own in the TiDB SQL Editor.
--
-- Why this file exists: deleting a product cascades to its craft passport,
-- and the passport in turn cascades to three tables of verification
-- evidence. Nothing points at the product directly, so a check that only
-- looks one level down reports the product as safe to remove when it is
-- not. Block 1 closes that gap.
-- ============================================================================


-- ---------------------------------------------------------------------------
-- BLOCK 1 — Does any retiring product have verification evidence?
--
-- Any row in the result means that product must NOT be deleted: removing it
-- would take the evidence with it through ON DELETE CASCADE.
--
-- Expect zero rows. If you get rows, those products stay.
-- ---------------------------------------------------------------------------
SELECT
    p.sku_root,
    p.name,
    cp.passport_code,
    COALESCE(cl.n, 0) AS claims,
    COALESCE(ev.n, 0) AS evidence_files,
    COALESCE(ve.n, 0) AS verification_events,
    COALESCE(ub.n, 0) AS unboxing_records
FROM products p
JOIN craft_passports cp
    ON cp.product_id = p.id
LEFT JOIN (SELECT passport_id, COUNT(*) n FROM craft_product_claims         GROUP BY passport_id) cl ON cl.passport_id = cp.id
LEFT JOIN (SELECT passport_id, COUNT(*) n FROM craft_claim_evidence         GROUP BY passport_id) ev ON ev.passport_id = cp.id
LEFT JOIN (SELECT passport_id, COUNT(*) n FROM craft_verification_events    GROUP BY passport_id) ve ON ve.passport_id = cp.id
LEFT JOIN (SELECT passport_id, COUNT(*) n FROM craft_unboxing_verifications GROUP BY passport_id) ub ON ub.passport_id = cp.id
WHERE p.is_active = 0
  AND (cl.n > 0 OR ev.n > 0 OR ve.n > 0 OR ub.n > 0)
ORDER BY p.sku_root;


-- ---------------------------------------------------------------------------
-- BLOCK 2 — Which retiring products are genuinely safe to delete?
--
-- These carry no evidence and no order lines. This is the set to delete.
-- ---------------------------------------------------------------------------
SELECT p.sku_root, p.name
FROM products p
WHERE p.is_active = 0
  AND NOT EXISTS (
      SELECT 1 FROM retail_order_items roi WHERE roi.product_id = p.id
  )
  AND NOT EXISTS (
      SELECT 1 FROM craft_verification_events ve
      JOIN craft_passports cp ON cp.id = ve.passport_id
      WHERE cp.product_id = p.id
  )
  AND NOT EXISTS (
      SELECT 1 FROM craft_claim_evidence ce
      JOIN craft_passports cp ON cp.id = ce.passport_id
      WHERE cp.product_id = p.id
  )
  AND NOT EXISTS (
      SELECT 1 FROM craft_unboxing_verifications cu
      JOIN craft_passports cp ON cp.id = cu.passport_id
      WHERE cp.product_id = p.id
  )
ORDER BY p.sku_root;


-- ---------------------------------------------------------------------------
-- BLOCK 3 — The 18 products and 6 artisan profiles that must survive.
--
-- Print this and keep it next to you while deleting. Anything here is a
-- mistake to remove.
-- ---------------------------------------------------------------------------
SELECT p.sku_root, p.name, p.is_active
FROM products p
WHERE p.sku_root REGEXP '^HL-GI-(0[1-9]|1[0-8])$'
ORDER BY p.sku_root;

SELECT sp.store_name, sp.profile_status
FROM seller_profiles sp
WHERE sp.profile_status = 'ACTIVE'
ORDER BY sp.store_name;


-- ---------------------------------------------------------------------------
-- BLOCK 4 — Reconcile the counts before you start.
--
-- artisan_accounts is expected to be 3 lower than the seller_profiles
-- total: three profile rows exist without an account behind them (a draft,
-- a terminated shop, and one test profile). It is not a broken relationship.
-- ---------------------------------------------------------------------------
SELECT
    (SELECT COUNT(*) FROM seller_profiles)                              AS profiles_total,
    (SELECT COUNT(*) FROM seller_profiles WHERE profile_status = 'ACTIVE') AS profiles_active,
    (SELECT COUNT(*) FROM artisan_accounts)                             AS accounts_total,
    (SELECT COUNT(*) FROM seller_profiles sp
      WHERE NOT EXISTS (SELECT 1 FROM artisan_accounts aa WHERE aa.id = sp.user_id)) AS profiles_without_account;


-- ---------------------------------------------------------------------------
-- BLOCK 5 — Verify afterwards. Targets: products 18, artisans 6, and every
-- order, payment, refund and payout row still present.
-- ---------------------------------------------------------------------------
SELECT
    (SELECT COUNT(*) FROM products)                                        AS products_total,
    (SELECT COUNT(*) FROM products WHERE is_active = 1)                    AS products_live,
    (SELECT COUNT(*) FROM seller_profiles WHERE profile_status = 'ACTIVE') AS artisans_live,
    (SELECT COUNT(*) FROM artisan_accounts)                                AS accounts_total,
    (SELECT COUNT(*) FROM craft_passports)                                 AS passports,
    (SELECT COUNT(*) FROM craft_verification_events)                       AS verification_events,
    (SELECT COUNT(*) FROM craft_claim_evidence)                            AS evidence_files,
    (SELECT COUNT(*) FROM retail_orders)                                   AS orders,
    (SELECT COUNT(*) FROM retail_order_items)                              AS order_lines,
    (SELECT COUNT(*) FROM payments)                                        AS payments,
    (SELECT COUNT(*) FROM refunds)                                         AS refunds,
    (SELECT COUNT(*) FROM payouts)                                         AS payouts;
