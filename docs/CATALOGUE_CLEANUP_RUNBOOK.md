# Catalogue cleanup — step by step

Removes the retired catalogue rows so the database holds only the 18 live GI
products and the 6 live artisans. Anything carrying an order, payment, refund,
payout, review or craft-passport evidence is **kept** and named in the report.

Read section 0 before running anything. The other sections are in order.

---

## 0. Before you start

**What you are deleting.** Every inactive product and every inactive artisan
profile, plus the user accounts behind them.

A few rows are held back by order lines or audit entries. If those records are
test data — as they are here — add `--purge-history` (section 6b) and they go
too. Without it, the script keeps them and names the reason.

**You can re-seed.** Running `python scripts/seed_real_artisans.py` rebuilds
18 products, 6 artisans and the minimum of 5 from the seed file. That was
tested against a database this cleanup had emptied, so "delete everything and
put it back" is a real option, not a hope.

**What this cannot fix.** `artisan_accounts` has 53 rows against 56
`seller_profiles` rows. That is three profile rows with no account behind
them — a draft, a terminated shop, one test profile — not a broken
relationship. Do not "fix" the difference.

**Time.** The report used to take ~16 minutes because it issued one query per
row. After the fix it is seconds.

---

## 1. Get the current code

```powershell
cd C:\path\to\hunarlink.0
git pull
```

You want commit `33d8acd` or later. Check:

```powershell
git log --oneline -1
```

---

## 2. Connect to TiDB

The script reads `backend\.env`. You need the MySQL settings, not `DATABASE_URL`
— though either works.

Open `backend\.env` and set:

```ini
MYSQL_HOST=gateway01.<region>.prod.aws.tidbcloud.com
MYSQL_PORT=4000
MYSQL_DATABASE=<your database name>
MYSQL_USER=<your username>
MYSQL_PASSWORD=<your password>
MYSQL_SSL_CA=<path to the CA .pem you downloaded from TiDB>
MYSQL_SSL_VERIFY_CERT=true
MYSQL_SSL_VERIFY_IDENTITY=true
```

`MYSQL_SSL_CA` matters on TiDB Cloud. Without it the connection is refused.

Then install what the script needs, once:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell blocks the activate script:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

---

## 3. Confirm you are pointed at the right database

```powershell
python scripts/cleanup_inactive_catalogue.py --keep-users
```

The **first line** prints the host and database:

```
Database: mysql  (mysql+pymysql://user:***@gateway01...:4000/hunarlink)
```

Read it. If it says `Database: sqlite`, you are pointed at a local file, not
TiDB — fix `.env` before going further. (The script prints a warning line in
that case, and it switches to `backend\` itself so it always finds the right
`.env`, whichever folder you launch it from.)

The header should read `products (active) 18`, `profiles (active) 6`.

---

## 4. Save a copy of everything that would be deleted

**Do this before deleting anything.**

```powershell
python scripts/cleanup_inactive_catalogue.py --backup backup-2026-11-27
```

That writes one JSON file per table into `backend\backup-2026-11-27\`, holding
every row the next step would remove. Nothing is deleted by this command.

Expected shape:

```
BACKUP WRITTEN  ...\backend\backup-2026-11-27
  products                           95
  product_variants                   95
  ...
  600-ish row(s) across 9-11 file(s)
```

Copy the folder somewhere outside the repo. It is your undo.

---

## 5. Read the report

```powershell
python scripts/cleanup_inactive_catalogue.py
```

It finishes in seconds now. What to check:

| Line | Expect |
|---|---|
| `products (active)` | `18` |
| `profiles (active)` | `6` |
| `WOULD DELETE` products | ~95 |
| `KEEP (history)` products | `HL-KANI-001`, `HL-KANI-002` |
| `KEEP (history)` profiles | 3, each citing `audit_logs` |
| `KEEP (history)` users | 3 |

**Anything listed as `KEEP (history)` is supposed to stay.** Do not force it.

If a product shows `craft_verification_events` or `craft_claim_evidence` in its
detail column, it will not be deleted — that is the protection working. Those
products carry verifiable authenticity evidence.

---

## 6. Delete

```powershell
python scripts/cleanup_inactive_catalogue.py --commit
```

It prints every table and the number of rows removed, then:

```
All statements ran in one transaction.
```

**If it fails**, nothing was deleted — it rolls back the whole thing. The error
names the table and row. Send that to me rather than retrying with a looser
command.

---

## 6b. If you are deleting the test orders as well

Only if the orders in this database are not real. It empties the commerce
tables for the **whole database** — every order, payment, refund, payout,
review and audit row — not just the ones tied to a retired product.

```powershell
python scripts/cleanup_inactive_catalogue.py --purge-history              # report
python scripts/cleanup_inactive_catalogue.py --purge-history --backup backup-2026-11-27
python scripts/cleanup_inactive_catalogue.py --purge-history --commit
```

The report gains a `HISTORY TO BE DELETED` section naming every table and how
many rows it will lose. Read that section before committing: it is the list of
things that will not exist afterwards.

Re-seed afterwards with:

```powershell
python scripts/seed_real_artisans.py
```

## 7. Verify

```powershell
python scripts/cleanup_inactive_catalogue.py
```

Now expect `products (active) 18` / `products (inactive) 0` and
`profiles (inactive) 0`.

Without `--purge-history`, three profiles still show as inactive — they are
held by `audit_logs` and that is the correct outcome. With it, expect zero.

Then check the storefront and the catalogue still validate:

```powershell
python scripts/verify_catalogue.py
```

`verify_catalogue.py` ends with a fingerprint:

```
DATABASE FINGERPRINT
  [INFO] products: 18 live of 18 rows
  [INFO] artisans: 6 live of 6 rows
```

Then open the site and confirm 18 products on the catalogue page.

Finally, in the TiDB SQL editor, run
`hunarlink-database\sql\19_cleanup_safety.sql` block 5 to confirm orders,
payments, refunds and payouts are all still there.

---

## 8. If something went wrong

Nothing is unrecoverable as long as you did step 4.

The backup files are plain JSON, parent-first. Re-insert them in file order:
`users`, `seller_profiles`, `seller_documents`,
`seller_verification_applications`, `seller_product_listings`,
`product_variants`, `product_images`, `products`, `user_role_assignments`.

Two rows will refuse to come back if they already exist — that is expected.
A row that was only *unlinked* rather than deleted (a kept product whose
`created_by_user_id` was cleared) appears in `products.json` too, so its
insert is skipped and you re-point the author instead.

---

## What not to do

- **Do not** run a hand-written `DELETE FROM products WHERE is_active = 0`.
  It cascades to `craft_passports` and from there to three tables of
  verification evidence, and MySQL will not warn you.
- **Do not** delete the three `KEEP (history)` profiles to make the counts
  line up. They are held by `audit_logs`, and deleting them is what would
  break the account relationship.
- **Do not** re-run `scripts/restore_real_artisans.py --restore`. It puts back
  the retired artisans you just removed.
- **Do not** paste lines that start with `+` or a space from a diff. That is
  what produced the `Set-Location` errors earlier.
