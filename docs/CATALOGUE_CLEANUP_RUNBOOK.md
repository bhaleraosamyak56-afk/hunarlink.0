# Delete retired rows from TiDB

Goal: leave the database holding only the 18 live products and 6 live artisans.
The retired rows are test data, and `seed_real_artisans.py` can rebuild them.

Five commands. Run them in this order, from `backend\`.

---

## 1. Get the code

```powershell
cd C:\path\to\hunarlink.0
git pull
```

Continue only if `543df4c` or later is in the log.

## 2. Confirm the connection

```powershell
cd backend
python scripts/cleanup_inactive_catalogue.py --keep-users
```

The first line must name your TiDB host:

```
Database: mysql  (mysql+pymysql://...@gateway01...:4000/hunarlink)
```

If it says `Database: sqlite`, stop. `backend\.env` is missing the `MYSQL_*`
settings, and nothing you do next would reach TiDB.

Expect `products (active) 18` and `profiles (active) 6`.

## 3. Save a copy

```powershell
python scripts/cleanup_inactive_catalogue.py --purge-history --backup backup-2026-11-27
```

Writes the rows into `backend\backup-2026-11-27\`. Deletes nothing.
Move that folder somewhere outside the repository.

## 4. Delete

```powershell
python scripts/cleanup_inactive_catalogue.py --purge-history --commit
```

One transaction. If it fails, nothing was deleted and the error names the table.

## 5. Re-seed and verify

```powershell
python scripts/seed_real_artisans.py
python scripts/verify_catalogue.py
```

`verify_catalogue.py` should end with:

```
DATABASE FINGERPRINT
  [INFO] products: 18 live of 18 rows
  [INFO] artisans: 6 live of 6 rows
```

Then the site: 18 products on the catalogue page.

---

## If something goes wrong

Section 3 exists for this. The folder holds every deleted row as JSON, parents
first. Re-insert in this order:

`users`, `seller_profiles`, `seller_documents`,
`seller_verification_applications`, `seller_product_listings`,
`product_variants`, `product_images`, `products`, `user_role_assignments`

Files named `history_*.json` are the orders. A row that already exists is
skipped, which is expected.

---

## Rules

- `--purge-history` deletes **every** order, payment, refund, payout, review
  and audit row in the database, not only the ones attached to retired
  products. That is intended here, and it is the only irreversible part.
- Connect with the `MYSQL_*` keys in `backend\.env`. Without `MYSQL_SSL_CA`
  TiDB Cloud refuses the connection.
- Do not run a hand-written `DELETE FROM products WHERE is_active = 0`. It
  cascades to `craft_passports` and from there to verification evidence, and
  MySQL gives no warning.
