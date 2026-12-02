-- =============================================================================
-- HunarLink MySQL 8.4 LTS Schema Extension
-- File: sql/17_security_preferences_and_mfa.sql
-- Purpose:
--   1. Move optional buyer profile fields (DOB, gender, avatar, masked UPI)
--      out of browser localStorage into governed SQL storage (`user_preferences`).
--   2. Store admin TOTP 2FA secrets and session token versions for
--      "Log Out Everywhere" (`admin_security_state`).
-- =============================================================================

USE `hunarlink`;

CREATE TABLE IF NOT EXISTS `user_preferences` (
  `id` CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  `user_id` CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  `gender` VARCHAR(32) NULL,
  `dob` VARCHAR(16) NULL,
  `preferred_payment` VARCHAR(64) NULL,
  `preferred_upi_masked` VARCHAR(120) NULL,
  `avatar_color` VARCHAR(16) NULL,
  `avatar_photo_data` LONGTEXT NULL,
  `created_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_user_preferences_user_id` (`user_id`),
  CONSTRAINT `fk_user_preferences_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE ON UPDATE RESTRICT
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE IF NOT EXISTS `admin_security_state` (
  `id` CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  `user_id` CHAR(36) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  `totp_secret` VARCHAR(255) NULL,
  `totp_enabled` TINYINT(1) NOT NULL DEFAULT 0,
  `token_version` INT NOT NULL DEFAULT 1,
  `mfa_enabled_at` DATETIME(6) NULL,
  `updated_at` DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uq_admin_security_state_user_id` (`user_id`),
  CONSTRAINT `fk_admin_security_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`) ON DELETE CASCADE ON UPDATE RESTRICT,
  CONSTRAINT `chk_admin_security_totp_enabled` CHECK (`totp_enabled` IN (0, 1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
