-- =============================================================================
-- HunarLink — verify the 18 GI-craft catalogue
-- File: sql/18_verify_gi_catalogue.sql
-- Purpose: read-only checks after running scripts/apply_gi_catalogue.py.
--
-- Paste this whole file into a MySQL/TiDB client (DBeaver, DataGrip, TablePlus,
-- the TiDB Cloud console, or `mysql < 18_verify_gi_catalogue.sql`). It contains
-- only SELECTs — nothing here writes, drops or locks anything.
--
-- Expected result for a healthy database:
--   Q1  1 row    -> active_products 18, active_listings 18, active_artisans 6
--   Q2 18 rows   -> one row per GI craft, listing_count 1 on every row
--   Q3  6 rows   -> the six showcase artisans, active_listings summing to 18
--   Q4  0 rows   -> nothing outside the catalogue is live
--   Q5  0 rows   -> every image is a local asset path or an absolute CDN URL
--   Q6  1 row    -> active 18, inactive > 0 (superseded rows kept, not deleted)
--
-- Q5 checks the *shape* of the path, not that the file exists: SQL cannot see
-- the repo. Use scripts/verify_catalogue.py for the on-disk check.
-- =============================================================================

-- Change this if your database is not named `hunarlink`. If you run a
-- statement without a USE, TiDB reports "No database selected".
USE `hunarlink`;

-- -----------------------------------------------------------------------------
-- Q1. Exactly 18 active products and 18 active listings.
-- -----------------------------------------------------------------------------
SELECT
  (SELECT COUNT(*) FROM `products`
     WHERE `is_active` = 1 AND `approval_status` = 'APPROVED') AS active_products,
  (SELECT COUNT(*) FROM `seller_product_listings`
     WHERE `listing_status` = 'ACTIVE')                        AS active_listings,
  (SELECT COUNT(*) FROM `products`)                            AS products_total,
  (SELECT COUNT(*) FROM `seller_profiles` WHERE `profile_status` = 'ACTIVE') AS active_artisans,
  (SELECT COUNT(*) FROM `seller_profiles`)                     AS artisans_total;

-- -----------------------------------------------------------------------------
-- Q2. The published list, one row per GI craft. Anything missing from this
--     output is missing from the shop; listing_count should be 1 for all 18.
-- -----------------------------------------------------------------------------
SELECT
  p.`sku_root`                                AS sku,
  p.`name`                                    AS gi_craft,
  c.`slug`                                    AS craft_family,
  COUNT(l.`id`)                               AS listing_count,
  p.`gi_status`,
  p.`is_active`
FROM `products` p
JOIN `categories` c ON c.`id` = p.`category_id`
LEFT JOIN `seller_product_listings` l
       ON l.`product_id` = p.`id` AND l.`listing_status` = 'ACTIVE'
WHERE p.`is_active` = 1
GROUP BY p.`id`, p.`sku_root`, p.`name`, c.`slug`, p.`gi_status`, p.`is_active`
ORDER BY p.`sku_root`;

-- -----------------------------------------------------------------------------
-- Q3. The six artisans and how many live pieces each carries (should total 18).
-- -----------------------------------------------------------------------------
SELECT
  sp.`store_name`            AS artisan,
  sp.`craft_specialty`,
  sp.`workshop_district`     AS district,
  sp.`profile_status`,
  sp.`verification_status`,
  COUNT(l.`id`)              AS active_listings
FROM `seller_profiles` sp
LEFT JOIN `seller_product_listings` l
       ON l.`seller_profile_id` = sp.`id` AND l.`listing_status` = 'ACTIVE'
WHERE sp.`profile_status` = 'ACTIVE'
GROUP BY sp.`id`, sp.`store_name`, sp.`craft_specialty`,
         sp.`workshop_district`, sp.`profile_status`, sp.`verification_status`
ORDER BY active_listings DESC;

-- -----------------------------------------------------------------------------
-- Q4. Leakage check: anything still live that is NOT one of the 18 expected
--     SKUs, or an artisan still active outside the six. Both must return 0 rows.
-- -----------------------------------------------------------------------------
SELECT 'product outside catalogue' AS problem, p.`sku_root` AS ref, p.`name` AS detail
FROM `products` p
WHERE p.`is_active` = 1
  AND p.`sku_root` NOT IN (
    'HL-GI-01','HL-GI-02','HL-GI-03','HL-GI-04','HL-GI-05','HL-GI-06',
    'HL-GI-07','HL-GI-08','HL-GI-09','HL-GI-10','HL-GI-11','HL-GI-12',
    'HL-GI-13','HL-GI-14','HL-GI-15','HL-GI-16','HL-GI-17','HL-GI-18'
  )
UNION ALL
SELECT 'listing outside catalogue', l.`seller_sku`, l.`listing_title`
FROM `seller_product_listings` l
WHERE l.`listing_status` = 'ACTIVE'
  AND l.`seller_sku` NOT IN (
    'HL-GI-01','HL-GI-02','HL-GI-03','HL-GI-04','HL-GI-05','HL-GI-06',
    'HL-GI-07','HL-GI-08','HL-GI-09','HL-GI-10','HL-GI-11','HL-GI-12',
    'HL-GI-13','HL-GI-14','HL-GI-15','HL-GI-16','HL-GI-17','HL-GI-18'
  )
UNION ALL
SELECT 'artisan outside showcase six', sp.`store_name`, sp.`profile_status`
FROM `seller_profiles` sp
WHERE sp.`profile_status` = 'ACTIVE'
  AND sp.`store_name` NOT IN (
    'Ustad Nazir Ahmad Bhat Heritage Atelier',
    'Ustadani Ruksana Naqshbandi Heritage Atelier',
    'Ustad Bashir Tarkhan Heritage Atelier',
    'Master Ali Mohammad Heritage Atelier',
    'Ustadani Ruksana Rashid Heritage Atelier',
    'Master Ghulam Qadir Mir Heritage Atelier'
  );

-- -----------------------------------------------------------------------------
-- Q5. Images: every live product should record an image, and it should be a
--     local asset path (so it exists in app/public/) or an absolute CDN URL.
--     Rows here mean a broken <img> somewhere in the shop.
-- -----------------------------------------------------------------------------
SELECT
  p.`sku_root` AS sku,
  p.`name`     AS gi_craft,
  JSON_UNQUOTE(JSON_EXTRACT(p.`attributes_json`, '$.image')) AS image_path,
  CASE
    WHEN JSON_EXTRACT(p.`attributes_json`, '$.image') IS NULL
      THEN 'missing'
    WHEN JSON_UNQUOTE(JSON_EXTRACT(p.`attributes_json`, '$.image')) LIKE 'http%'
      THEN 'absolute URL (cannot check from SQL)'
    WHEN JSON_UNQUOTE(JSON_EXTRACT(p.`attributes_json`, '$.image')) NOT LIKE 'assets/%'
      THEN 'unexpected path'
  END AS problem
FROM `products` p
WHERE p.`is_active` = 1
  AND (
    JSON_EXTRACT(p.`attributes_json`, '$.image') IS NULL
    OR (
      JSON_UNQUOTE(JSON_EXTRACT(p.`attributes_json`, '$.image')) NOT LIKE 'http%'
      AND JSON_UNQUOTE(JSON_EXTRACT(p.`attributes_json`, '$.image')) NOT LIKE 'assets/%'
    )
  );

-- -----------------------------------------------------------------------------
-- Q6. Rollback safety: the superseded catalogue must still be present, merely
--     inactive. If `inactive_products` is 0 right after a prune, something
--     deleted rows that historic orders may point at.
-- -----------------------------------------------------------------------------
SELECT
  SUM(CASE WHEN `is_active` = 1 THEN 1 ELSE 0 END) AS active_products,
  SUM(CASE WHEN `is_active` = 0 THEN 1 ELSE 0 END) AS inactive_products,
  COUNT(*)                                         AS products_total
FROM `products`;


-- -----------------------------------------------------------------------------
-- Q7. Minimum order quantities. Every listing must have one; anything above 1
--     is an artisan who sells in sets. `chk_spl_qty` in the schema requires
--     min >= 1 and max >= min — but TiDB DISCARDS check constraints unless
--     tidb_enable_check_constraint is ON, so verify it here instead.
--     Expect 0 rows: the shop has no impossible quantity pairs.
-- -----------------------------------------------------------------------------
SELECT
  p.`sku_root`                        AS sku,
  p.`name`                            AS gi_craft,
  l.`min_order_qty`,
  l.`max_order_qty`,
  CASE
    WHEN l.`min_order_qty` IS NULL OR l.`min_order_qty` < 1
      THEN 'minimum missing or below 1'
    WHEN l.`max_order_qty` IS NOT NULL AND l.`max_order_qty` < l.`min_order_qty`
      THEN 'maximum below minimum'
  END                                 AS problem
FROM `seller_product_listings` l
JOIN `products` p ON p.`id` = l.`product_id`
WHERE l.`listing_status` = 'ACTIVE'
  AND (
    l.`min_order_qty` IS NULL
    OR l.`min_order_qty` < 1
    OR (l.`max_order_qty` IS NOT NULL AND l.`max_order_qty` < l.`min_order_qty`)
  );

-- Q8. Which crafts are sold in sets? The published catalogue sets a minimum
--     of 5 on every craft, so five `minimum` rows of 5 is the expected result.
SELECT
  p.`sku_root`          AS sku,
  p.`name`              AS gi_craft,
  sp.`store_name`       AS artisan,
  l.`min_order_qty`     AS minimum,
  l.`max_order_qty`     AS maximum,
  l.`selling_price`
FROM `seller_product_listings` l
JOIN `products` p        ON p.`id`  = l.`product_id`
JOIN `seller_profiles` sp ON sp.`id` = l.`seller_profile_id`
WHERE l.`listing_status` = 'ACTIVE'
ORDER BY l.`min_order_qty` DESC, p.`sku_root`;
