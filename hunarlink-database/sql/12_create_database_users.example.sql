-- =============================================================================
-- HunarLink MySQL 8.4 LTS Least-Privilege Database Users (EXAMPLE ONLY)
-- File: sql/12_create_database_users.example.sql
--
-- WARNING:
--   1. DO NOT RUN THIS FILE AS WRITTEN! Replace every placeholder password
--      with a strong, randomly generated secret stored in your secret manager.
--   2. Restrict host bindings (`'127.0.0.1'` or private VPC CIDR) instead of
--      `'%'` wherever possible.
--   3. Keep application runtime user (`hunarlink_app`) separate from schema
--      migration user (`hunarlink_migrator`) and read-only reporting user
--      (`hunarlink_readonly`).
-- =============================================================================

-- 1. Application runtime user (FastAPI / SQLAlchemy)
--    Granted DML only (no DROP/ALTER/CREATE TABLE).
--    NOTE: MySQL evaluates DB-level privileges additively with table-level
--    privileges. To enforce `SELECT, INSERT` ONLY on `audit_logs` at the
--    privilege layer (in addition to `trg_audit_logs_no_update` and
--    `trg_audit_logs_no_delete`), grant table-level DML rather than `ON hunarlink.*`:
CREATE USER IF NOT EXISTS 'hunarlink_app'@'127.0.0.1'
  IDENTIFIED WITH caching_sha2_password BY 'REPLACE_WITH_STRONG_APP_PASSWORD';

-- Append-only audit table: SELECT + INSERT ONLY (UPDATE/DELETE denied by BOTH grant & triggers)
GRANT SELECT, INSERT ON `hunarlink`.`audit_logs` TO 'hunarlink_app'@'127.0.0.1';
GRANT SELECT, INSERT ON `hunarlink`.`user_login_logs` TO 'hunarlink_app'@'127.0.0.1';

-- Stock & procurement stored procedures
GRANT EXECUTE ON PROCEDURE `hunarlink`.`sp_reserve_warehouse_stock` TO 'hunarlink_app'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE `hunarlink`.`sp_release_stock_reservation` TO 'hunarlink_app'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE `hunarlink`.`sp_consume_stock_reservation` TO 'hunarlink_app'@'127.0.0.1';
GRANT EXECUTE ON PROCEDURE `hunarlink`.`sp_post_goods_receipt_to_dealer_stock` TO 'hunarlink_app'@'127.0.0.1';

-- Operational DML tables (grant SELECT, INSERT, UPDATE, DELETE explicitly per operational table;
-- or in dev-only setups where broad grant is used, never disable triggers in sql/09).
-- Example explicit operational grants (repeat for operational tables, excluding `audit_logs`):
-- GRANT SELECT, INSERT, UPDATE, DELETE ON `hunarlink`.`users` TO 'hunarlink_app'@'127.0.0.1';
-- ... (generated cleanly per table in deployment CI; `audit_logs` always remains SELECT, INSERT only)

-- 2. Migration user (Alembic deployments only; never used by FastAPI runtime)
CREATE USER IF NOT EXISTS 'hunarlink_migrator'@'127.0.0.1'
  IDENTIFIED WITH caching_sha2_password BY 'REPLACE_WITH_STRONG_MIGRATOR_PASSWORD';

GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES, TRIGGER, CREATE VIEW, CREATE ROUTINE, ALTER ROUTINE
  ON `hunarlink`.*
  TO 'hunarlink_migrator'@'127.0.0.1';

-- 3. Read-only analytics / BI / support user (masked views & non-PII catalog ONLY; NEVER `hunarlink.*`)
CREATE USER IF NOT EXISTS 'hunarlink_readonly'@'127.0.0.1'
  IDENTIFIED WITH caching_sha2_password BY 'REPLACE_WITH_STRONG_READONLY_PASSWORD';

GRANT SELECT ON `hunarlink`.`vw_masked_buyers` TO 'hunarlink_readonly'@'127.0.0.1';
GRANT SELECT ON `hunarlink`.`vw_masked_artisans` TO 'hunarlink_readonly'@'127.0.0.1';
GRANT SELECT ON `hunarlink`.`vw_masked_admins` TO 'hunarlink_readonly'@'127.0.0.1';
GRANT SELECT ON `hunarlink`.`vw_masked_wholesale_accounts` TO 'hunarlink_readonly'@'127.0.0.1';
GRANT SELECT ON `hunarlink`.`vw_user_role_activity_summary` TO 'hunarlink_readonly'@'127.0.0.1';
GRANT SELECT ON `hunarlink`.`vw_product_gi_summary` TO 'hunarlink_readonly'@'127.0.0.1';
GRANT SELECT ON `hunarlink`.`vw_warehouse_stock_health` TO 'hunarlink_readonly'@'127.0.0.1';
GRANT SELECT ON `hunarlink`.`vw_dealer_procurement_pipeline` TO 'hunarlink_readonly'@'127.0.0.1';
GRANT SELECT ON `hunarlink`.`vw_payment_reconciliation_overview` TO 'hunarlink_readonly'@'127.0.0.1';
GRANT SELECT ON `hunarlink`.`categories` TO 'hunarlink_readonly'@'127.0.0.1';
GRANT SELECT ON `hunarlink`.`brands` TO 'hunarlink_readonly'@'127.0.0.1';
GRANT SELECT ON `hunarlink`.`products` TO 'hunarlink_readonly'@'127.0.0.1';
GRANT SELECT ON `hunarlink`.`product_variants` TO 'hunarlink_readonly'@'127.0.0.1';

-- Enforce TLS for non-local connections in staging/production:
-- ALTER USER 'hunarlink_app'@'10.0.%' REQUIRE SSL;
-- ALTER USER 'hunarlink_readonly'@'10.0.%' REQUIRE SSL;

FLUSH PRIVILEGES;
